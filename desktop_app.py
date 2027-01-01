import json
import hashlib
import zipfile
import os
import multiprocessing
from concurrent.futures import Future, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from plan_cache import PlanCache, digest
import shutil
import tempfile
from copy import deepcopy
import math
from fractions import Fraction
from graphlib import CycleError
import re
import sys
import heapq
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
PROFILE_ROOT = ROOT / "profile"
APP_VERSION = "0.17.1"
# Bump only when calculation semantics or the stored plan format change.
CACHE_VERSION = "0.16.1"
CONNECT_VERSION = "0.9.0"
CONNECT_JAR = f"MCCalculatorConnect-1.20.1-forge-{CONNECT_VERSION}.jar"
CONNECT_SHA256 = "a4e309de58e341575b3d7ead9a254d12d14f53e5519d0f2a9257146d6b260b09"
LOGO_PATHS = [
    ROOT / "assets" / "logo.png",
    ROOT / "logo.png",
    ROOT / "assets" / "logo.gif",
    ROOT / "logo.gif",
]


UNIT_OPTIONS = ("item", "B", "mB")
FLUID_UNITS = {"B", "mB"}


def make_id(prefix):
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"


def safe_name(value):
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(value or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).rstrip(".")
    return (cleaned or "unnamed")[:80]


def amount_text(value):
    rounded = round(float(value), 4)
    if rounded.is_integer():
        return str(int(rounded))
    return f"{rounded:g}"


def compact_amount_text(value):
    number = float(value)
    absolute = abs(number)
    units = [
        (1_000_000_000_000, "T"),
        (1_000_000_000, "B"),
        (1_000_000, "M"),
        (1_000, "k"),
    ]

    for threshold, suffix in units:
        if absolute >= threshold:
            scaled = number / threshold
            return f"{scaled:.3f}".rstrip("0").rstrip(".") + suffix

    return amount_text(number)


def normalize_unit(unit):
    return unit if unit in UNIT_OPTIONS else "item"


def unit_multiplier(unit):
    return {"B": 1000, "mB": 1}.get(normalize_unit(unit), 1)


def unit_kind(unit):
    return "fluid" if normalize_unit(unit) in FLUID_UNITS else "item"


def to_base_amount(amount, unit):
    return Fraction(str(amount)) * unit_multiplier(unit)


def format_amount_with_unit(amount, unit):
    unit = normalize_unit(unit)
    if unit == "item":
        return compact_amount_text(amount)
    if unit in FLUID_UNITS:
        base = float(amount)
        if abs(base) >= 1000:
            return f"{compact_amount_text(base / 1000)}B"
        return f"{amount_text(base)}mB"
    return compact_amount_text(amount)


def recipe_amount_text(amount, unit):
    unit = normalize_unit(unit)
    if unit == "item":
        return amount_text(amount)
    return f"{amount_text(amount)}{unit}"


def format_ticks(ticks):
    ticks = int(math.ceil(float(ticks)))
    seconds = ticks / 20
    if seconds < 60:
        return f"{amount_text(seconds)}s"
    minutes = int(seconds // 60)
    remaining_seconds = int(seconds % 60)
    if minutes < 60:
        return f"{minutes}m {remaining_seconds}s"
    hours = minutes // 60
    remaining_minutes = minutes % 60
    return f"{hours}h {remaining_minutes}m {remaining_seconds}s"


@dataclass
class Recipe:
    id: str
    output: str
    output_amount: float
    output_unit: str = "item"
    machine: str = ""
    inputs: list = field(default_factory=list)
    chance: float | None = None

    def __post_init__(self):
        if self.chance is not None and not 0 < self.chance <= 100:
            raise ValueError("Output chance must be greater than 0% and at most 100%.")

    @classmethod
    def from_dict(cls, data):
        return cls(
            id=str(data.get("id") or make_id("recipe")),
            output=str(data.get("output") or "").strip(),
            output_amount=float(data.get("outputAmount") or data.get("output_amount") or 1),
            output_unit=normalize_unit(data.get("outputUnit") or data.get("output_unit") or "item"),
            machine=str(data.get("machine") or "").strip(),
            chance=float(data["outputChance"]) if "outputChance" in data else None,
            inputs=[
                {
                    "item": str(item.get("item") or "").strip(),
                    "amount": float(item.get("amount") or 0),
                    "unit": normalize_unit(item.get("unit") or "item"),
                    "consumed": item.get("consumed", True) is not False,
                }
                for item in data.get("inputs", [])
                if item.get("item") and float(item.get("amount") or 0) > 0
            ],
        )

    def to_dict(self):
        return {
            "id": self.id,
            "output": self.output,
            "outputAmount": self.output_amount,
            "outputUnit": self.output_unit,
            **({"outputChance": self.chance} if self.chance is not None else {}),
            "machine": self.machine,
            "inputs": self.inputs,
        }

    def label(self):
        machine = self.machine or "Recipe"
        inputs = ", ".join(
            f"{recipe_amount_text(item['amount'], item.get('unit', 'item'))} {item['item']}{' (kept)' if item.get('consumed', True) is False else ''}"
            for item in self.inputs
        )
        chance = f" ({self.chance:g}%)" if self.chance is not None else ""
        return f"{machine}: {self.output} x{recipe_amount_text(self.output_amount, self.output_unit)}{chance} from {inputs or 'nothing'}"

    def output_base_amount(self):
        return to_base_amount(self.output_amount, self.output_unit)

    def attempts(self, successes):
        if self.chance is None or self.chance == 100:
            return successes
        return math.ceil(successes * 100 / Fraction(str(self.chance)))


@dataclass
class Profile:
    id: str
    name: str
    recipes: list = field(default_factory=list)
    preferred_routes: dict = field(default_factory=dict)
    base_materials: list = field(default_factory=list)
    machines: dict = field(default_factory=dict)
    directory: Path = None
    snapshot: dict = field(default_factory=dict, repr=False)
    problems: list = field(default_factory=list)
    has_saved_id: bool = False


def material_key(item, unit="item"):
    return f"{item.lower()}::{unit_kind(unit)}"


def recipe_signature(recipe):
    totals = {}
    for part in recipe.inputs:
        unit = part.get("unit", "item")
        key = (material_key(part["item"].strip(), unit), part.get("consumed", True))
        totals[key] = totals.get(key, 0) + to_base_amount(part["amount"], unit)
    return (material_key(recipe.output.strip(), recipe.output_unit),
            recipe.output_base_amount(), recipe.machine.strip().lower(),
            100 if recipe.chance is None else recipe.chance, totals)


def duplicate_recipe(recipes, candidate):
    signature = recipe_signature(candidate)
    return next((r for r in recipes if r.id != candidate.id
                 and r.output.strip().lower() == candidate.output.strip().lower()
                 and recipe_signature(r) == signature), None)


def material_label(key):
    item, _sep, kind = key.partition("::")
    return f"{item} ({kind or 'item'})"


def read_json_file(path):
    data = path.read_bytes()
    last_error = None
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252"):
        try:
            return json.loads(data.decode(encoding))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            last_error = error
        try:
            text = data.decode(encoding, errors="ignore")
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                return json.loads(text[start : end + 1])
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            last_error = error
    raise ValueError(f"Could not read JSON from {path}: {last_error}")


def profile_files(directory):
    return {p.name: p.read_bytes() for p in directory.iterdir() if p.suffix.lower() == ".json"}


def load_profiles():
    PROFILE_ROOT.mkdir(exist_ok=True)
    # A crash between the two directory moves leaves the original here.
    recovery = PROFILE_ROOT.parent / "profile-backups" / "pending"
    if recovery.exists():
        for target in recovery.iterdir():
            for original in target.iterdir():
                if (PROFILE_ROOT / target.name).exists():
                    original.rename(recovery.parent / (make_id("save") + "-" + original.name))
                elif not (PROFILE_ROOT / original.name).exists():
                    original.rename(PROFILE_ROOT / original.name)
    profiles = []

    for directory in sorted(PROFILE_ROOT.iterdir()):
        if not directory.is_dir():
            continue

        profile = Profile(id=make_id("profile"), name=directory.name, directory=directory)
        try:
            profile.snapshot = profile_files(directory)
        except OSError as error:
            profile.problems.append(str(error))
        metadata = {}
        metadata_path = directory / "profile.json"
        if metadata_path.exists():
            try:
                metadata = read_json_file(metadata_path)
                if not isinstance(metadata, dict):
                    raise ValueError("Invalid metadata")
                for key, kind in (("machines", dict), ("preferredRoutes", dict), ("baseMaterials", list), ("name", str)):
                    if key in metadata and not isinstance(metadata[key], kind):
                        raise ValueError(f"Invalid {key}")
                profile.id = metadata.get("id") or profile.id
                profile.has_saved_id = bool(metadata.get("id"))
                profile.name = metadata.get("name") or profile.name
                profile.preferred_routes = metadata.get("preferredRoutes") or {}
                profile.base_materials = metadata.get("baseMaterials") or []
                profile.machines = metadata.get("machines") or {}
            except (OSError, ValueError) as error:
                metadata = {}
                profile.problems.append(f"profile.json: {error}")

        for path in sorted(directory.glob("*.json")):
            if path.name == "profile.json":
                continue
            try:
                data = read_json_file(path)
                recipe = Recipe.from_dict(data)
                if len(recipe.inputs) != len(data.get("inputs", [])):
                    raise ValueError("Invalid ingredients")
            except (OSError, ValueError, TypeError, AttributeError) as error:
                profile.problems.append(f"{path.name}: {error}")
                continue
            if recipe.output and recipe.output_amount > 0:
                profile.recipes.append(recipe)
            else:
                profile.problems.append(f"Invalid recipe: {path.name}")

        if len({r.id for r in profile.recipes}) != len(profile.recipes):
            profile.problems.append("Duplicate recipe IDs")
        if metadata.get("recipeCount", len(profile.recipes)) != len(profile.recipes):
            profile.problems.append("Recipe count differs from profile.json")
        if profile.recipes or metadata_path.exists() or profile.problems:
            profiles.append(profile)

    if profiles:
        return profiles

    return [Profile(id=make_id("profile"), name="Default Modpack")]


class SaveError(Exception):
    pass


def save_profile(profile):
    try:
        write_profile(profile)
    except (OSError, ValueError, TypeError) as error:
        raise SaveError(str(error)) from error


def write_profile(profile):
    PROFILE_ROOT.mkdir(exist_ok=True)
    old = profile.directory
    if profile.problems:
        raise ValueError("Profile is read-only:\n" + "\n".join(profile.problems))
    name = safe_name(profile.name)
    if not profile.name.strip() or name.endswith((" ", ".")) or Path(name).is_reserved():
        raise ValueError("Choose a valid profile name.")
    directory = PROFILE_ROOT / name
    if directory.exists() and directory != old:
        raise ValueError(f"Profile folder already exists: {name}")
    if old and profile_files(old) != profile.snapshot:
        raise ValueError("Files changed outside the app. Restart before saving.")

    metadata = {
        "id": profile.id,
        "name": profile.name,
        "recipeCount": len(profile.recipes),
        "preferredRoutes": profile.preferred_routes,
        "baseMaterials": profile.base_materials,
        "machines": profile.machines,
        "savedAt": datetime.now(timezone.utc).isoformat(),
    }
    files = {"profile.json": metadata}
    ids = set()
    names = set()
    for recipe in profile.recipes:
        file_name = f"{safe_name(recipe.output)}-{safe_name(recipe.id)}.json"
        if recipe.id in ids or file_name.casefold() in names:
            raise ValueError(f"Duplicate recipe ID or filename: {recipe.output}")
        ids.add(recipe.id)
        names.add(file_name.casefold())
        files[file_name] = recipe.to_dict()

    backup = PROFILE_ROOT.parent / "profile-backups"
    pending = backup / "pending" / name
    pending.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=backup) as work:
        stage = Path(work) / "new"
        stage.mkdir()
        if old:
            for path in old.iterdir():
                if path.name not in profile.snapshot:
                    if path.is_dir():
                        shutil.copytree(path, stage / path.name)
                    else:
                        shutil.copy2(path, stage / path.name)
        for filename, data in files.items():
            path = stage / filename
            path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
            if read_json_file(path) != data:
                raise ValueError(f"Failed to verify {filename}")
        snapshot = profile_files(stage)
        if old:
            if profile_files(old) != profile.snapshot:
                raise ValueError("Profile changed during save. Restart before saving.")
            previous = pending / old.name
            old.rename(previous)
        try:
            stage.rename(directory)
        except OSError:
            if old:
                previous.rename(old)
            raise
        profile.directory = directory
        profile.has_saved_id = True
        profile.snapshot = snapshot
        if old:
            try:
                previous.rename(backup / (make_id("save") + "-" + old.name))
            except OSError:
                # The new version is live. Startup will archive the pending copy.
                pass


def group_recipes(recipes):
    grouped = {}
    for recipe in recipes:
        grouped.setdefault(recipe.output.lower(), []).append(recipe)
    return grouped


def empty_plan():
    return {
        "raw": {},
        "surplus": {},
        "crafts": {},
        "tasks": [],
        "root_tasks": [],
        "warnings": [],
        "choices": [],
        "choice_ids": [],
        "chain": [],
        "cost": 0,
    }


def add_raw(plan, item, amount, unit="item"):
    unit = normalize_unit(unit)
    key = f"{item.lower()}::{unit_kind(unit)}"
    existing = plan["raw"].setdefault(key, {"item": item, "amount": 0, "unit": unit})
    existing["amount"] += amount
    if unit_kind(unit) == "fluid":
        existing["unit"] = "mB"


def add_craft(plan, recipe, crafts):
    existing = plan["crafts"].setdefault(recipe.id, {
        "chance": recipe.chance,
        "recipe_id": recipe.id,
        "unit": recipe.output_unit,
        "item": recipe.output,
        "machine": recipe.machine,
        "recipe": recipe.label(),
        "amount": 0,
    })
    existing["amount"] += crafts


def inspect_instance(folder):
    """Read CurseForge metadata and conventional active mod filenames only."""
    root = Path(folder)
    if root.name.lower() == "mods" and not (root / "minecraftinstance.json").is_file():
        root = root.parent
    metadata = root / "minecraftinstance.json"
    if not metadata.is_file() or not (root / "mods").is_dir():
        raise ValueError("Select a CurseForge instance containing minecraftinstance.json and a mods folder.")
    try:
        data = json.loads(metadata.read_text(encoding="utf-8-sig"))
        game = data["gameVersion"]
        loader = data["baseModLoader"]["name"]
        if not all(isinstance(v, str) and v.strip() for v in (game, loader)):
            raise ValueError
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError("Cannot identify Minecraft and loader versions in minecraftinstance.json.") from error

    jars = sorted(f.stem for f in (root / "mods").iterdir()
                  if f.suffix.lower() == ".jar" and f.is_file())

    def versions(pattern):
        matches = [m[1] for jar in jars if (m := re.fullmatch(pattern, jar, re.I))]
        if not matches:
            return "Not detected"
        return ("Multiple: " if len(matches) > 1 else "") + ", ".join(matches)

    prefix = re.escape(game)
    target = (game, loader.lower().split("-")[0]) in {
        ("1.12.2", "forge"), ("1.20.1", "forge"), ("1.21.1", "neoforge")}
    return {
        "Instance": root.name, "Folder": str(root), "Minecraft": game, "Loader": loader,
        "JEI": versions(rf"jei[-_](?:{prefix}[-_])?(?:(?:neo)?forge-|fabric-)?([0-9].*)"),
        "AE2": versions(r"appliedenergistics2-(?:(?:neo)?forge-|fabric-)?((?:rv|[0-9]).*)"),
        "Platform": "Planned target" if target else "Outside current targets",
    }


def install_target(folder):
    details = inspect_instance(folder)
    loader = re.fullmatch(r"forge-47\.(\d+)\.(\d+)", details["Loader"], re.I)
    if (details["Minecraft"] != "1.20.1" or not loader
            or tuple(map(int, loader.groups())) < (4, 29)):
        raise ValueError(f"Connect {CONNECT_VERSION} requires Minecraft 1.20.1 and Forge 47.4.29 or later in the 47 series.")
    root = Path(details["Folder"]).resolve()
    mods = root / "mods"
    if mods.resolve() != mods:
        raise ValueError("The mods folder redirects outside the selected folder.")
    return mods / CONNECT_JAR


def installed_connect(target):
    existing = None
    # Check mod IDs too: users and launchers can rename the distributed JAR.
    for jar in target.parent.iterdir():
        if jar.suffix.lower() != ".jar":
            continue
        found = jar.name.lower().startswith("mccalculatorconnect")
        if not found:
            try:
                with zipfile.ZipFile(jar) as archive:
                    try:
                        with archive.open("META-INF/mods.toml") as metadata:
                            found = bool(re.search(rb"""(?im)^\s*modId\s*=\s*["']mccalculatorconnect["']""",
                                                   metadata.read(262144).split(b"[[dependencies.")[0]))
                    except KeyError:
                        continue
            except zipfile.BadZipFile as error:
                raise ValueError(f"Cannot check {jar.name}. No changes made.") from error
        if found:
            if existing:
                raise ValueError("Multiple Connect JARs detected. Resolve these manually before continuing.")
            existing = jar
    return existing


def connect_snapshot(target):
    jar = installed_connect(target)
    if jar is None:
        return None
    if jar.is_symlink() or not jar.is_file():
        raise ValueError("Cannot manage a linked or invalid Connect file.")
    checksum = hashlib.sha256(jar.read_bytes()).hexdigest()
    # Only manage known releases. A filename alone cannot authorise removal.
    known = {
        "f43d0d25844314b78f45ae9fc951dd0529917a9d7382f8fa29fae39b87fa2cf4": "0.1.0",
        "d7730b4815446951e3e63042778eea888536671112afa2b9f36f93e81c675243": "0.1.1",
        "4bfddb77e76fc99302012377f119c8ce14c640363ab1b227d5d466f12bc87bbf": "0.1.1",
        "62f2cf3efcacfe28409b54191db4077089eb4f63cbe32c4a9df8c77e52e4d4e8": "0.2.0",
        "90b7308901deb52db765f312ffea6333ab07f9d69a8bb7f2c1d99478cdfc94db": "0.3.0",
        "21d2f4e488ab4aae291978c179d7aecd6f75767574300b73702be36a68bcf64d": "0.4.0",
        "229808928d54aef7bb662c034ab896c0b28306a4bd112c29ef450596ff724a82": "0.4.1",
        "468ce3e75ca4794018344990df84a6039d98c9e5af82e6c26d4837c56d840959": "0.4.2",
        "71a1e5eeb37e2d3dae8e661f7b39e84ca35d6dcda8c903df6b1aedbb0c969fa7": "0.5.0",
        "950f6b147198a2adc7ac951eded28abd77cc86bb62d6a960eba11ee72fdf4dc4": "0.6.0",
        "8fef9eb97722f09ee937b43d3bd6d3c71372f24ff857115d4f5e7971b2c60db6": "0.7.0",
        "9ce12d65e429ed49ab9a2c58312e2055eea2419de4685f0c643cce1b98155ac3": "0.8.0",
        CONNECT_SHA256: CONNECT_VERSION,
    }
    if checksum not in known:
        raise ValueError(f"Unrecognised Connect build: {jar.name}. Manage this file manually.")
    return jar, known[checksum], checksum


def bundled_connect():
    source = ROOT / "companion-mods" / CONNECT_JAR
    if not source.is_file():
        raise ValueError(f"Missing bundled installer: companion-mods/{CONNECT_JAR}")
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != CONNECT_SHA256:
        raise ValueError("The bundled Connect JAR failed verification. No files were changed.")
    return data


def manage_connect(folder, target, snapshot, action):
    if action not in ("Update", "Uninstall") or not snapshot:
        raise ValueError("Select an installed Connect release.")
    if install_target(folder) != target or connect_snapshot(target) != snapshot:
        raise ValueError("The installation changed. Check the linked instance and try again.")
    old, version, checksum = snapshot
    if action == "Update":
        if not can_update(version):
            raise ValueError("No newer bundled release is available.")
        bundled_connect()
    backup = Path(tempfile.mkdtemp(prefix="MCCalc-backup-", dir=target.parent.parent)) / old.name
    old.rename(backup)
    try:
        if hashlib.sha256(backup.read_bytes()).hexdigest() != checksum:
            raise ValueError("The installed file changed.")
        if action == "Update":
            install_connect(folder, target)
    except Exception:
        if old.exists():
            raise ValueError(f"Cannot restore automatically. Backup: {backup}")
        backup.rename(old)
        raise
    return backup


def can_update(version):
    return tuple(map(int, version.split("."))) < tuple(map(int, CONNECT_VERSION.split(".")))


def install_connect(folder, target):
    if install_target(folder) != target:
        raise ValueError("The linked instance changed. Reopen the connection and try again.")
    existing = installed_connect(target)
    if existing:
        raise ValueError(f"Connect already detected: {existing.name}\nNo files were changed.")
    data = bundled_connect()
    # Publish only a complete file, without replacing an existing destination.
    with tempfile.TemporaryDirectory(dir=target.parent) as stage:
        pending = Path(stage) / "connect.pending"
        pending.write_bytes(data)
        if os.name == "nt":
            pending.rename(target)
        else:
            os.link(pending, target)


def profile_cache(profile):
    return PlanCache(PROFILE_ROOT.parent, profile.id, CACHE_VERSION)


def reachable_materials(profile, grouped, item, unit):
    # Include every reachable alternative and even absent outputs. A new
    # supplier can change the winner without touching the old winning path.
    pending = [(item, unit)]
    reachable = {}
    while pending:
        name, u = pending.pop()
        key = material_key(name, u)
        if key in reachable:
            continue
        base = key in profile.base_materials
        routes = []
        reachable[key] = [base, profile.preferred_routes.get(name.lower()), routes]
        if not base:
            for r in grouped.get(name.lower(), []):
                if unit_kind(r.output_unit) == unit_kind(u):
                    machine = r.machine or "Recipe"
                    routes.append([vars(r), profile.machines.get(machine), profile.machines.get(machine.lower())])
                    pending.extend((p["item"], p.get("unit", "item")) for p in r.inputs)
    return reachable


def calculate_profile(profile, item, amount, unit="item", cancel=None, workers=None, stock=None, preview=None):
    grouped = group_recipes(profile.recipes)
    if stock is not None:
        # Live inventory and stock-dependent schedules never enter the disk cache.
        return build_best_plan(item, amount, grouped, unit, profile.preferred_routes,
                               profile.base_materials, profile.machines, cancel, None,
                               worker_limit() if workers is None else workers, stock)
    reachable = reachable_materials(profile, grouped, item, unit)
    fingerprint = digest([CACHE_VERSION, "plan", item, amount, unit, reachable])
    with profile_cache(profile) as cache:
        plan = cache.get(fingerprint)
        if plan is None:
            plan = build_best_plan(item, amount, grouped, unit, profile.preferred_routes,
                                   profile.base_materials, profile.machines, cancel, cache,
                                   worker_limit() if workers is None else workers, preview=preview)
            if plan and not plan["optimisation"]["cancelled"] and not (cancel and cancel.is_set()):
                cache.put(fingerprint, plan)
        return plan


class LivePlan:
    """One immutable profile revision and target. Used by one worker at a time."""
    def __init__(self, profile, item, amount, unit):
        self.profile = profile
        self.target = item, amount, unit
        self.grouped = group_recipes(profile.recipes)
        self.signature = self.fingerprint(profile)
        self.blueprint_key = digest([CACHE_VERSION, "live routes", self.target, self.signature])
        self.baseline = self.previous = self.stock = None
        self.materials = {}
        self.windows = {}
        self.recipes = None
        self.force = False

    def fingerprint(self, profile):
        item, _, unit = self.target
        return digest(reachable_materials(profile, group_recipes(profile.recipes), item, unit))

    def compile(self, ids):
        # Topologically order the complete route, even where today's stock
        # covers an intermediate. Later withdrawals must restore those steps.
        item, _, unit = self.target
        self.root = material_key(item, unit)
        self.names = {self.root: (item, unit)}
        self.parts, self.labels = {}, {}
        recipes, edges = {}, {}
        pending = [self.root]
        while pending:
            key = pending.pop()
            name, u = self.names[key]
            candidates = [r for r in self.grouped.get(name.lower(), [])
                          if material_key(r.output, r.output_unit) == key]
            edges[key] = []
            if not candidates or key in self.profile.base_materials:
                continue
            recipe = next((r for r in candidates if r.id == ids.get(key)), None)
            if recipe is None:
                raise ValueError(f"Missing blueprint recipe for {name}")
            recipes[key] = recipe
            if len(candidates) > 1:
                preferred = self.profile.preferred_routes.get(name.lower())
                self.labels[key] = "Desired" if recipe.id == preferred else "Blueprint"
            self.parts[recipe.id] = _ingredients(recipe)
            for child, child_unit, child_key, *_ in self.parts[recipe.id]:
                edges[key].append(child_key)
                if child_key not in self.names:
                    self.names[child_key] = child, child_unit
                    pending.append(child_key)
        from graphlib import TopologicalSorter
        self.order = list(reversed(tuple(TopologicalSorter(edges).static_order())))
        self.recipes = recipes

    def apply(self, stock):
        plan, missing = _apply_demands(self.root, self.target[1], self.order, self.names,
                                       self.recipes, self.labels, self.profile.base_materials,
                                       stock, lambda r: self.parts[r.id], self)
        plan["optimisation"] = dict(cancelled=False, checked=0, pruned=0, missing=missing,
                                    unknown_time=False)
        plan["blueprint"] = True
        return plan, missing

    def schedule(self, plan, cancel, workers):
        schedule = schedule_plan(plan, lambda m: machine_settings(self.profile.machines, m),
                                 cancel, self, workers)
        if schedule is None or cancel.is_set():
            return False
        plan["schedule"] = schedule
        plan["optimisation"]["unknown_time"] = bool(schedule["unknown"])
        return True

    def material(self, recipe, needed, compute):
        key = recipe.id, needed
        if key not in self.materials:
            if len(self.materials) >= 8000:
                self.materials.clear()
            self.materials[key] = compute()
        return self.materials[key]

    def get(self, key):
        return self.windows.get(key)

    def put(self, key, value):
        if len(self.windows) >= 512:
            self.windows.clear()
        if not value[2] or len(value[2]) < 1024:
            self.windows[key] = value

    def update(self, inventory, cancel, workers, preview=None):
        item, amount, unit = self.target
        if self.recipes is None:
            with profile_cache(self.profile) as cache:
                ids = cache.get(self.blueprint_key)
            if self.force:
                chosen = build_best_plan(item, amount, self.grouped, unit, self.profile.preferred_routes,
                                         self.profile.base_materials, self.profile.machines, cancel,
                                         self, workers, inventory, capture_routes=ids or {})
                if not chosen or cancel.is_set():
                    return None
                ids = chosen["routes"]
            if not ids:
                baseline = calculate_profile(self.profile, item, amount, unit, cancel, workers)
                if not baseline or cancel.is_set():
                    return None
                ids = {task["key"]: task["id"] for task in baseline["tasks"]}
                self.baseline = baseline
            self.compile(ids)
            if self.force:
                with profile_cache(self.profile) as cache:
                    cache.put(self.blueprint_key, ids)
                self.force = False

        stock = {k: inventory[k] for k in self.names if k in inventory}
        if self.previous is not None:
            if stock == self.stock:
                return self.previous
            demand = self.previous["demand"]
            if all(min(q, stock.get(k, 0)) == min(q, self.stock.get(k, 0)) for k, q in demand.items()):
                return self.record(dict(self.previous), stock)

        plan, _ = self.apply(stock)
        if preview and not cancel.is_set():
            pending = dict(plan, schedule=dict(processes=[], rows=[], unknown=[], total_ticks=0),
                           provisional=True)
            preview(self.with_progress(pending, stock))
        if self.baseline is None:
            baseline, _ = self.apply({})
            if not self.schedule(baseline, cancel, workers):
                return None
            self.baseline = baseline
        if not stock:
            plan["schedule"] = self.baseline["schedule"]
        elif not self.schedule(plan, cancel, workers):
            return None
        return self.record(plan, stock)

    def record(self, plan, stock):
        self.with_progress(plan, stock)
        plan["baseline"] = self.baseline["schedule"]
        self.previous, self.stock = plan, stock
        return plan

    def with_progress(self, plan, stock):
        progress = []
        demand = plan["demand"].copy()
        for entry in plan["chain"]:
            if entry["type"] == "reusable":
                continue
            name, u = entry["item"], entry["unit"]
            key = material_key(name, u)
            if key not in demand:
                continue
            required = demand.pop(key)
            available = stock.get(key, 0)
            progress.append((name, u, required, available, max(0, required - available)))
        plan["progress"] = progress
        return plan


def _ingredients(recipe):
    parts = []
    for part in recipe.inputs:
        name = part["item"]
        unit = normalize_unit(part.get("unit"))
        qty = to_base_amount(part["amount"], unit)
        parts.append((name, unit, material_key(name, unit),
                      int(qty) if qty.denominator == 1 else qty, part.get("consumed", True)))
    return parts


def _apply_demands(root, amount, order, materials, recipes, labels, base_materials, stock, ingredients, cache):
    demand = {root: amount}
    plan = empty_plan()
    tasks = {}
    missing = 0
    for key in order:
        name, u = materials[key]
        needed = demand.get(key, 0)
        stored = min(needed, stock.get(key, 0))
        if stored:
            plan["chain"].append(dict(item=name, amount=stored, unit=u, type="stored"))
            needed -= stored
        if not needed:
            continue
        if key not in recipes:
            add_raw(plan, name, needed, u)
            kind = "raw" if key in base_materials else "missing"
            missing += int(kind == "missing")
            plan["chain"].append(dict(item=name, amount=needed, unit=u, type=kind))
            continue
        recipe = recipes[key]
        if key in labels:
            source = labels[key]
            plan["choices"].append(f"{source} route: {recipe.label()}")
            plan["choice_ids"].append(recipe.id)
        def requirements():
            batch = recipe.output_base_amount()
            successes = math.ceil(needed / batch)
            crafts = recipe.attempts(successes)
            parts = [(name, u, child, qty * crafts if consumed else qty, consumed)
                     for name, u, child, qty, consumed in ingredients(recipe)]
            return batch, successes * batch, crafts, parts

        batch, produced, crafts, parts = (cache.material(recipe, needed, requirements)
                                         if cache else requirements())
        add_craft(plan, recipe, crafts)
        plan["chain"].append(dict(item=name, amount=produced, unit=u, type="crafted",
                                  crafts=crafts, machine=recipe.machine))
        if produced > needed:
            plan["surplus"][key] = dict(item=recipe.output, amount=produced - needed,
                                        unit=recipe.output_unit)
        dependencies = set()
        for part_name, part_unit, child, quantity, consumed in parts:
            if not consumed:
                plan["chain"].append(dict(item=part_name, amount=quantity,
                                          unit=part_unit, type="reusable"))
            demand[child] = demand.get(child, 0) + quantity
            dependencies.add(child)
        tasks[key] = dict(id=recipe.id, recipe_id=recipe.id, item=recipe.output,
                          machine=recipe.machine or "Recipe", crafts=crafts,
                          key=key, needed=needed, batch=batch, inputs=recipe.inputs, chance=recipe.chance,
                          stored=stored, depends_on=dependencies)


    plan["cost"] = sum(row["amount"] for row in plan["raw"].values())
    plan["demand"] = demand


    for task in tasks.values():
        task["depends_on"] = sorted(tasks[k]["id"] for k in task["depends_on"] if k in tasks)
        plan["tasks"].append(task)
    if root in tasks:
        plan["root_tasks"] = [tasks[root]["id"]]
    return plan, missing


def build_best_plan(item, amount, recipes_by_output, unit="item", preferred_routes=None,
                    base_materials=None, machines=None, cancel=None, cache=None, workers=1, stock=None,
                    preview=None, capture_routes=None):
    preferred_routes = preferred_routes or {}
    base_materials = set(base_materials or [])
    root = material_key(item, unit)
    stock = stock or {}
    amount = Fraction(str(amount))
    options = {}
    alternatives = set()
    prepared = {}

    def ingredients(recipe):
        if recipe.id not in prepared:
            prepared[recipe.id] = _ingredients(recipe)
        return prepared[recipe.id]

    def routes(name, u):
        key = material_key(name, u)
        if key not in options:
            candidates = [r for r in recipes_by_output.get(name.lower(), [])
                          if unit_kind(r.output_unit) == unit_kind(u) and key not in base_materials]
            if len(candidates) > 1:
                alternatives.add(key)
            preferred = preferred_routes.get(name.lower())
            options[key] = [r for r in candidates if r.id == preferred] or candidates
        return options[key]

    def expand(selected):
        # Only follow selected edges. A cycle in a rejected alternative must
        # never turn a valid supplier into a raw input.
        edges = {}
        degree = {root: 0}
        materials = {}
        recipes = {}
        undecided = []
        pending = [(item, unit, root)]
        while pending:
            name, u, key = pending.pop()
            if key in materials:
                continue
            materials[key] = (name, u)
            if capture_routes is None and key == root and stock.get(key, 0) >= amount:
                continue
            candidates = options[key] if key in options else routes(name, u)
            if not candidates:
                continue
            if len(candidates) > 1 and key not in selected:
                undecided.append(key)
                continue
            recipe = selected.get(key, candidates[0])
            recipes[key] = recipe
            edges[key] = ingredients(recipe)
            for child_name, child_unit, child, _, _ in edges[key]:
                degree[child] = degree.get(child, 0) + 1
                pending.append((child_name, child_unit, child))
        # Preserve insertion order within each topological level, including
        # repeated inputs, without allocating a sorter node per branch.
        order = [key for key, count in degree.items() if not count]
        for key in order:
            for _, _, child, _, _ in edges.get(key, ()):
                degree[child] -= 1
                if not degree[child]:
                    order.append(child)
        if len(order) != len(degree):
            raise CycleError
        return order, materials, recipes, undecided

    def time_score(candidate_plan):
        if "schedule" not in candidate_plan:
            schedule = schedule_plan(candidate_plan, lambda m: machine_settings(machines or {}, m), cancel, cache, workers)
            if schedule is None:
                raise InterruptedError
            candidate_plan["schedule"] = schedule
        schedule = candidate_plan["schedule"]
        unknown = bool(schedule["unknown"])
        return unknown, 0 if unknown else schedule["total_ticks"]

    best = score = None
    partials = {}
    leaf_costs = {}
    ties = []
    projected = {}

    def missing_inputs(recipe, needed, path):
        # Follow deterministic subchains until the next choice. A branch
        # always needs at least these missing materials, even with shared stock.
        identity = recipe.id, needed
        if identity in projected:
            return projected[identity]
        if recipe.id in path:
            return set()
        runs = recipe.attempts(math.ceil(needed / recipe.output_base_amount()))
        result = set()
        for name, u, child, qty, consumed in ingredients(recipe):
            count = (qty * runs if consumed else qty) - stock.get(child, 0)
            if count <= 0 or child in base_materials:
                continue
            choices = routes(name, u)
            if not choices:
                result.add(child)
            elif len(choices) == 1:
                result.update(missing_inputs(choices[0], count, path | {recipe.id}))
        projected[identity] = result
        return result
    timing_incomplete = False
    checked = pruned = 0
    stack = [{}]
    while stack:
        if cancel is not None and cancel.is_set():
            break
        selected = stack.pop()
        try:
            order, materials, recipes, undecided = expand(selected)
        except CycleError:
            pruned += 1
            continue

        # Unresolved suppliers contribute zero until chosen. Adding positive
        # demand cannot reduce committed raw use, but CAN consume surplus.
        demand = {root: amount}
        if undecided:
            missing = bound = 0
            absent = set()
            for key in order:
                needed = demand.get(key, 0) - stock.get(key, 0)
                if needed <= 0:
                    continue
                if key not in recipes:
                    if key not in undecided:
                        bound += needed
                        missing += key not in base_materials
                        if key not in base_materials:
                            absent.add(key)
                    continue
                recipe = recipes[key]
                identity = recipe.id, needed
                if identity not in partials:
                    runs = recipe.attempts(math.ceil(needed / recipe.output_base_amount()))
                    partials[identity] = [(child, qty * runs if consumed else qty)
                                          for _, _, child, qty, consumed in ingredients(recipe)]
                for child, qty in partials[identity]:
                    demand[child] = demand.get(child, 0) + qty
            # A later branch may add demand for a currently covered supplier.
            # Only branch on suppliers that already have unmet demand.
            active = [k for k in undecided if demand.get(k, 0) > stock.get(k, 0)]
            branch = None
            reserved = absent.copy()
            for key in active:
                identity = key, demand[key] - stock.get(key, 0)
                if identity not in leaf_costs:
                    costs = []
                    for index, recipe in enumerate(options[key]):
                        runs = recipe.attempts(math.ceil(identity[1] / recipe.output_base_amount()))
                        # Giving each branch the full stock underestimates shared
                        # costs, keeping this bound safe for pruning.
                        leaves = [(child, (qty * runs if consumed else qty) - stock.get(child, 0))
                                  for name, u, child, qty, consumed in ingredients(recipe)
                                  if not routes(name, u)]
                        costs.append((missing_inputs(recipe, identity[1], set()),
                                      sum(max(0, q) for _, q in leaves), index))
                    expands = any(routes(name, u) for r in options[key]
                                  for name, u, *_ in ingredients(r))
                    leaf_costs[identity] = min(c[1] for c in costs), costs, expands
                minimum, costs, expands = leaf_costs[identity]
                # Count only disjoint groups of missing inputs across branches.
                missing += min(len(keys - reserved) for keys, _, _ in costs)
                for keys, _, _ in costs:
                    reserved.update(keys)
                costs = sorted((len(keys - absent), cost, i) for keys, cost, i in costs)
                bound += minimum
                # Visit the most discriminating decisions first. This is only
                # search order: never add potentially shared missing items twice.
                priority = (costs[0][0], expands, costs[-1][0] - costs[0][0], costs[-1][1] - minimum)
                if branch is None or priority > branch[0]:
                    branch = priority, key, costs
            if score and (missing, bound) > score[:2]:
                pruned += 1
                continue
            if active:
                _, key, costs = branch
                if len(active) == 1:
                    costs.sort(key=lambda row: row[2])
                stack.extend({**selected, key: options[key][i]} for _, _, i in reversed(costs))
                continue
        labels = {key: "Desired" if len(options[key]) == 1 else "Selected" for key in alternatives}
        plan, missing = _apply_demands(root, amount, order, materials, recipes, labels, base_materials,
                                        stock, ingredients, cache)
        if capture_routes is not None:
            plan["routes"] = {k: r.id for k, r in recipes.items()}
        checked += 1
        candidate = (missing, plan["cost"],
                     sum(row["amount"] for row in plan["surplus"].values()),
                     sum(task["crafts"] for task in plan["tasks"]))
        # Time is the last tie-breaker. Don't schedule every provisional winner.
        if score is None or candidate < score:
            best, score = plan, candidate
            ties.clear()
            timing_incomplete = False
        elif candidate == score:
            ties.append(plan)
            # Bound memory for packs with many equivalent machine choices.
            if len(ties) >= 16:
                try:
                    for tied in ties:
                        previous, current = time_score(best), time_score(tied)
                        timing_incomplete |= previous[0] or current[0]
                        if current < previous:
                            best = tied
                except InterruptedError:
                    return None
                ties.clear()

    if best is None:
        if stack:
            return None
        raise ValueError(f"No acyclic route for {item}. Check preferred routes or mark a cycle input as a base material.")
    if preview:
        preview(best)
    try:
        timing_incomplete |= time_score(best)[0]
        for plan in ties:
            current = time_score(plan)
            timing_incomplete |= current[0]
            if current < time_score(best):
                best = plan
    except InterruptedError:
        return None
    if capture_routes is not None and not stack:
        # A stock-covered branch might not have selected a supplier. Complete
        # it from the existing blueprint, backtracking only to avoid cycles.
        chosen = {k: next(r for r in options[k] if r.id == rid) for k, rid in best["routes"].items()}
        remaining = [chosen]
        while remaining:
            if cancel is not None and cancel.is_set():
                return None
            selected = remaining.pop()
            try:
                _, _, recipes, unresolved = expand(selected)
            except CycleError:
                continue
            if not unresolved:
                best["routes"] = {k: r.id for k, r in recipes.items()}
                break
            key = unresolved[0]
            choices = sorted(options[key], key=lambda r: r.id != capture_routes.get(key))
            remaining.extend({**selected, key: r} for r in reversed(choices))
        else:
            raise ValueError("Cannot complete the selected routes without a cycle.")
    best["optimisation"] = dict(cancelled=bool(stack), checked=checked, pruned=pruned,
                                missing=score[0], unknown_time=timing_incomplete)
    return best


def machine_settings(machines, machine):
    setting = machines.get(machine) or machines.get(machine.lower()) or {}
    simultaneous = int(float(setting.get("simultaneousCrafts", setting.get("count", 1)) or 1))
    ticks = setting.get("ticksPerCraft", "")
    if ticks == "" and setting.get("secondsPerCraft", "") != "":
        ticks = Fraction(str(setting["secondsPerCraft"])) * 20
    ticks = Fraction(str(ticks or 0))
    return max(1, simultaneous), max(0, ticks)

class _Parallel(list):
    """Independent, potentially overlapping arithmetic runs."""


def _requests(runs, consumed, kept):
    def stream(last, spacing, count, repeats):
        quantity = count * consumed
        for index in range(repeats):
            yield index * spacing - last, quantity
    if consumed:
        if isinstance(runs, _Parallel):
            yield from heapq.merge(*(stream(*r) for r in runs))
        else:
            for run in runs:
                yield from stream(*run)
    if kept:
        yield max((n - 1) * step - start for start, step, _, n in runs), kept


def _compress(events):
    runs = []
    for when, count in events:
        if runs:
            last, spacing, size, repeats = runs[-1]
            if count == size and (repeats == 1 or last - when == spacing * repeats):
                runs[-1] = (last, last - when if repeats == 1 else spacing,
                            count, repeats + 1)
                continue
        runs.append((when, 0, count, 1))
    return runs


def _integer_demands(incoming, needed, batch):
    # Convert fractional amounts to a common exact subunit once per supplier.
    scale = math.lcm(needed.denominator, batch.denominator,
                     *(v.denominator for _, used, kept in incoming for v in (used, kept)))
    return ([(runs, int(used * scale), int(kept * scale)) for runs, used, kept in incoming],
            int(needed * scale), int(batch * scale))


def _attempt_deadlines(requests, needed, batch, chance, cancel):
    # Work back from cumulative demand so shared drops and fractional
    # expected attempts are rounded only once across all consumers.
    rate = Fraction(str(chance)) / 100
    num, den = rate.numerator, rate.denominator
    def attempts(quantity):
        successes = (quantity + batch - 1) // batch
        return (successes * den + num - 1) // num

    remaining = attempts(needed)
    streams = (_requests(*request) for request in requests)
    for index, (back, quantity) in enumerate(heapq.merge(*streams)):
        if index % 1024 == 1023 and cancel is not None and cancel.is_set():
            raise InterruptedError
        # Stock serves the earliest deadlines; consume only the unmet tail.
        needed = max(0, needed - quantity)
        earlier = attempts(needed)
        if remaining > earlier:
            yield back, remaining - earlier
        remaining = earlier
        if not remaining:
            break


def _latest_starts(requests, needed, batch, slots, duration, cancel, deadlines=None):
    # Work on a negative timeline ending at tick zero. The latest deadline
    # gets the latest available slots; reserve enough batches for all earlier requests.
    busy = []
    free = slots
    remaining = (needed + batch - 1) // batch
    events = 0
    horizon = 0
    if deadlines is None:
        deadlines = heapq.merge(*(_requests(*request) for request in requests))
    for negative_due, quantity in deadlines:
        events += 1
        if events % 1024 == 0 and cancel is not None and cancel.is_set():
            raise InterruptedError
        due = min(-negative_due, horizon)
        needed -= quantity
        earlier = (needed + batch - 1) // batch
        pending = remaining - earlier
        remaining = earlier
        while pending:
            events += 1
            if events % 1024 == 0 and cancel is not None and cancel.is_set():
                raise InterruptedError
            if not free:
                due = min(due, -busy[0][0])
            horizon = due
            while busy and -busy[0][0] >= due:
                free += heapq.heappop(busy)[1]
            count = min(pending, free)
            free -= count
            pending -= count
            start = due - duration
            heapq.heappush(busy, (-start, count))
            yield start, count


def _busy_tail(incoming, needed, batch, slots, duration, cancel):
    # After a short exact prefix, test whether the remaining jobs can all
    # run back-to-back. At each checkpoint the jobs already released must
    # suffice to keep the supplier busy until the next checkpoint.
    if slots != 1 or needed < batch * 10000 or any(k for _, _, k in incoming):
        return None
    streams = [(-t, g, s * u, n) for runs, u, _ in incoming for t, g, s, n in runs]
    if len(streams) > 512:
        return None
    last = max(t + g * (n - 1) for t, g, _, n in streams)
    free = 0
    waves = []
    remaining = (needed + batch - 1) // batch
    events = heapq.merge(*(_requests(*req) for req in incoming))
    for index, (back, qty) in enumerate(events):
        if index % 1024 == 0 and cancel is not None and cancel.is_set():
            raise InterruptedError
        needed -= qty
        earlier = (needed + batch - 1) // batch
        count = remaining - earlier
        remaining = earlier
        if count:
            if back > free or not waves:
                free = back
                waves.append((-free - duration, duration, 1, count))
            else:
                t, _, _, n = waves[-1]
                waves[-1] = (t, duration, 1, n + count)
            free += count * duration
        if waves and free >= last:
            break
        if index >= 8191 and index % 8192 == 8191:
            horizon = free
            for _ in range(512):
                outstanding = sum(q * (n - min(n, max(0, (horizon - start) // gap + 1)
                                               if gap else n * int(start <= horizon)))
                                  for start, gap, q, n in streams)
                next_free = free + (remaining - (outstanding + batch - 1) // batch) * duration
                if next_free <= horizon:
                    break
                horizon = next_free
                if horizon >= last:
                    break
            if waves and horizon >= last:
                break
            if index >= 32767:
                return None
    t, _, _, n = waves[-1]
    waves[-1] = (t, duration, 1, n + remaining)
    return waves


def _saturated(incoming, needed, batch, slots, duration):
    # A single sustained stream can prove every lane stays occupied. For a
    # prefix of k waves, at least floor(k * volume / batch) crafts are due.
    # Other streams can only increase that lower bound.
    if any(kept for _, _, kept in incoming) or sum(len(r) for r, _, _ in incoming) > 512:
        return None
    streams = [(start, gap, size * used, n) for runs, used, _ in incoming
               for start, gap, size, n in runs]
    latest = max(t for t, _, _, _ in streams)
    earliest = min(t - gap * (n - 1) for t, gap, _, n in streams)
    if len(streams) == 2 and slots <= 256:
        (start, gap, volume, n), (tail, _, partial, count) = streams
        if (count == 1 and tail == start - gap * n and partial <= volume
                and volume % batch == 0 and math.ceil(Fraction(slots * batch, volume)) * gap <= duration):
            # The earliest wave may be partly covered by stock. Give each
            # lane its exact first deadline and repeat until demand is met.
            last_wave = (partial + batch - 1) // batch
            per_wave = volume // batch
            total = n * per_wave + last_wave
            return _Parallel((start - (lane // per_wave) * gap - duration, duration, 1,
                              1 + (total - lane - 1) // slots)
                             for lane in range(min(slots, total)))
    if len(streams) == 1 and slots <= 256:
        start, gap, volume, n = streams[0]
        # If the next rotation's deadlines advance by at most one craft
        # duration, every lane repeats from its first assigned deadline.
        if volume % batch == 0 and math.ceil(Fraction(slots * batch, volume)) * gap <= duration:
            count = volume // batch
            return _Parallel((start - (lane // count) * gap - duration, duration, 1,
                              1 + (count * n - lane - 1) // slots)
                             for lane in range(min(slots, count * n)))
    for start, gap, volume, n in streams:
        if (start == latest and start - gap * (n - 1) == earliest
                and volume >= batch * slots and volume // (batch * slots) * duration >= gap):
            waves, spare = divmod((needed + batch - 1) // batch, slots)
            runs = [(latest - duration, duration, slots, waves)]
            if spare:
                runs.append((latest - duration * (waves + 1), 0, spare, 1))
            return runs


def _source_window(incoming, needed, batch, slots, duration, cancel):
    # No crafted inputs: only the endpoints matter. Each deadline imposes
    # a bound for the entire cumulative demand due by that time.
    if (not any(k for _, _, k in incoming)
            and sum(len(r) for r, _, _ in incoming) <= 256
            and sum(n for r, _, _ in incoming for _, _, _, n in r) > 10000):
        runs = [(-t, g, s * u, n) for r, u, _ in incoming for t, g, s, n in r]
        def demand(x):
            return sum(q * (n if x <= t else max(0, n - (x - t + g - 1) // g) if g else 0)
                       for t, g, q, n in runs)

        low = min(t for t, _, _, _ in runs)
        high = max(t + g * (n - 1) for t, g, _, n in runs)
        left, right = low, high
        threshold = (needed - 1) // batch * batch
        while left < right:
            mid = (left + right + 1) // 2
            if demand(mid) > threshold:
                left = mid
            else:
                right = mid - 1
        capacity = batch * slots
        if len(runs) == 1:
            t, gap, q, n = runs[0]
            # Each cycle shifts all bounds by the same amount, so the
            # maximum occurs in either the first or last cycle.
            period = capacity // math.gcd(q, capacity)
            if period <= 10000:
                offset = max(0, n - period) if gap * capacity > q * duration else 0
                best = max(t + i * gap + ((n - i) * q + capacity - 1) // capacity * duration
                           for i in range(offset, min(n, offset + period)))
                return -best, -left
        # Between stream endpoints, shifting by a common period removes a
        # fixed whole number of waves. Only the first or last cycle can win.
        bounds = sorted({x for t, g, _, n in runs for x in (t, t + g * (n - 1) + 1)})
        best = high + duration
        budget = 25000
        for a, end in zip(bounds, bounds[1:]):
            active = [(g, q) for t, g, q, n in runs if g and t <= a <= t + g * (n - 1)]
            period = math.lcm(*(g for g, _ in active))
            volume = sum(period // g * q for g, q in active)
            factor = capacity // math.gcd(volume, capacity)
            period *= factor
            budget -= min(period, end - a)
            if budget < 0:
                break
            if period * capacity > volume * factor * duration:
                a = max(a, end - period)
            for x in range(a, min(end, a + period)):
                best = max(best, x + (demand(x) + capacity - 1) // capacity * duration)
        else:
            return -best, -left
        intervals = [(low, high)]
        while intervals:
            if cancel is not None and cancel.is_set():
                return None
            a, b = intervals.pop()
            work = ((demand(a) + capacity - 1) // capacity) * duration
            best = max(best, a + work)
            # Demand never increases, so even the far endpoint with the
            # near endpoint's workload cannot improve a dominated interval.
            if b + work > best:
                mid = (a + b) // 2
                intervals.extend([(a, mid), (mid + 1, b)])
        return -best, -left
    first = finish = None
    streams = (_requests(*request) for request in incoming)
    for index, (back, quantity) in enumerate(heapq.merge(*streams)):
        if index % 1024 == 1023 and cancel is not None and cancel.is_set():
            return None
        crafts = (needed + batch - 1) // batch
        bound = -back - ((crafts + slots - 1) // slots) * duration
        first = bound if first is None else min(first, bound)
        needed -= quantity
        if finish is None and (needed + batch - 1) // batch < crafts:
            finish = -back
    return first, finish


def _continuous_runs(incoming, needed, batch, slots, duration, cancel):
    # Reserve whole rotations of equally fast slots at once. For staggered
    # slots keep each lane's exact phase, not an averaged throughput.
    if slots > 256 or needed < 10000 * batch:
        return None
    streams = (_requests(*request) for request in incoming)
    remaining = (needed + batch - 1) // batch
    free = [0] * slots
    lanes = [[] for _ in free]
    cursor = 0
    for index, (back, quantity) in enumerate(heapq.merge(*streams)):
        if index % 1024 == 0 and cancel is not None and cancel.is_set():
            raise InterruptedError
        needed -= quantity
        earlier = (needed + batch - 1) // batch
        count = remaining - earlier
        remaining = earlier
        for offset in range(min(count, slots)):
            lane = (cursor + offset) % slots
            waves = 1 + (count - offset - 1) // slots
            when = max(back, free[lane])
            free[lane] = when + duration * waves
            runs = lanes[lane]
            if runs and when == runs[-1][0] + runs[-1][1] * duration:
                runs[-1][1] += waves
            else:
                runs.append([when, waves])
        cursor = (cursor + count) % slots
    combined = {}
    for lane in lanes:
        for when, waves in lane:
            key = (-when - duration, waves)
            combined[key] = combined.get(key, 0) + 1
    if len(combined) > 256:
        return None
    if slots == 1:
        return [(-when - duration, duration, 1, n) for when, n in lanes[0]]
    return _Parallel((start, duration, size, waves) for (start, waves), size in combined.items())


def _periodic_supply(incoming, needed, batch, slots, duration):
    # Split at changes in the active streams. Within a segment the demand
    # pattern repeats once both the deadlines and batch remainder line up.
    if any(k for _, _, k in incoming) or sum(len(r) for r, _, _ in incoming) > 24:
        return None
    streams = [(-t, g or 1, s * u, n) for r, u, _ in incoming for t, g, s, n in r]
    if sum(n for _, _, _, n in streams) < 100000 or any(not g and n > 1
            for r, _, _ in incoming for _, g, _, n in r):
        return None
    # An upper bound on demand in ANY duration-wide half-open window.
    # Cumulative batch rounding adds at most the ceiling of that demand.
    uncongested = sum(min(n, (duration + g - 1) // g) * q
                      for _, g, q, n in streams) <= slots * batch
    boundaries = sorted({x for t, g, _, n in streams for x in (t, t + g * n)})
    runs = _Parallel()
    for a, b in zip(boundaries, boundaries[1:]):
        active = [(t, g, q) for t, g, q, n in streams if t <= a < t + g * n]
        if not active:
            continue
        period = math.lcm(*(g for _, g, _ in active))
        volume = sum(period // g * q for _, g, q in active)
        period *= batch // math.gcd(volume, batch)
        if sum(1 + min(period, b - a) // g for _, g, _ in active) > 2048:
            return None
        cycles, tail = divmod(b - a, period)
        for length, repeats in ((period, cycles), (tail, 1)):
            if not length or not repeats:
                continue
            events = {}
            for t, g, q in active:
                for back in range(a + (t - a) % g, a + length, g):
                    events[back] = events.get(back, 0) + q
            if not uncongested and repeats > 1 and duration > period:
                return None
            initial = needed
            for back, qty in sorted(events.items()):
                count = (needed + batch - 1) // batch
                needed -= qty
                count -= (needed + batch - 1) // batch
                if count > slots * 64 or (count and back + (count - 1) // slots * duration >= a + length):
                    return None
                for i in range(0, count, slots):
                    runs.append((-back - (1 + i // slots) * duration, period,
                                 min(slots, count - i), repeats))
            needed -= (initial - needed) * (repeats - 1)
            a += length * repeats
            if len(runs) > (4096 if uncongested else 256):
                return None
    if uncongested:
        return runs
    # The proposed starts are latest possible for each deadline separately.
    # Accept only if every rotation fits, including across segment joins.
    for t, gap, _, n in runs:
        for when in (t, t - gap * (n - 1)):
            occupied = 0
            for start, step, size, count in runs:
                lo = max(0, (start - when + step - 1) // step)
                hi = min(count, (start - when + duration - 1) // step + 1)
                occupied += max(0, hi - lo) * size
            if occupied > slots:
                return None
    return runs


def _supply_runs(incoming, needed, batch, slots, duration, cancel):
    # Split off an isolated, regular stream at the early end of the timeline.
    # Check the join for slot conflicts before using the compressed run.
    longest = max(range(len(incoming)), key=lambda i: incoming[i][0][-1][3])
    runs, used, kept = incoming[longest]
    last, spacing, size, repeats = runs[-1]
    volume = used * size
    if any(isinstance(stream, _Parallel) and len(stream) > 1 for stream, _, _ in incoming):
        return _compress(_latest_starts(incoming, needed, batch, slots, duration, cancel))
    if sum(run[3] for stream, _, _ in incoming for run in stream) < 100000:
        compressed = _continuous_runs(incoming, needed, batch, slots, duration, cancel)
        if compressed:
            return compressed
    if kept or not volume or repeats < 2 or not spacing:
        return _compress(_latest_starts(incoming, needed, batch, slots, duration, cancel))

    prefix = incoming[:longest] + incoming[longest + 1:]
    if len(runs) > 1:
        prefix.append((runs[:-1], used, 0))
    # Keep overlapping deadlines in the ordinary event scheduler.
    skip = 0
    for other, _, _ in prefix:
        end, step, _, n = other[-1]
        skip = max(skip, (last - end + step * (n - 1)) // spacing + 1)
    if skip >= repeats:
        return _compress(_latest_starts(incoming, needed, batch, slots, duration, cancel))
    if skip:
        prefix.append(([(last, spacing, size, skip)], used, 0))
    n = repeats - skip
    due = last - skip * spacing
    if volume % (slots * batch) == 0 and spacing <= duration * (volume // (slots * batch)):
        # Back-to-back full waves: downstream demand keeps every slot busy.
        tail = (due - duration, duration, slots, n * (volume // (slots * batch)))
    elif batch % volume == 0 and (batch // volume) * spacing * slots >= duration:
        # Several identical requests share each batch. Anchor the grouping
        # at the earliest request, leaving surplus at the latest deadline.
        per_batch = batch // volume
        offset = (n - 1) % per_batch
        tail = (due - offset * spacing - duration, spacing * per_batch, 1,
                (n + per_batch - 1) // per_batch)
    else:
        return _compress(_latest_starts(incoming, needed, batch, slots, duration, cancel))
    if not prefix:
        return [tail]
    # Retain cumulative demand for exact batch rounding at the split.
    events = _compress(_latest_starts(prefix, needed, batch, slots, duration, cancel))
    if events:
        end, step, _, count = events[-1]
        earliest = end - step * (count - 1)
        # Only starts within one craft duration of the join can overlap.
        # At each proposed finish, count reserved slots from later jobs.
        for i in range(tail[3]):
            finish = tail[0] + duration - i * tail[1]
            if finish <= earliest:
                break
            occupied = min(i, (duration - 1) // tail[1]) * tail[2]
            for start, gap, size, length in reversed(events):
                if start - gap * (length - 1) >= finish:
                    break
                overlap = length if not gap else min(length, (finish - 1 - start + gap * (length - 1)) // gap + 1)
                occupied += size * overlap
            if occupied + tail[2] > slots:
                return _compress(_latest_starts(incoming, needed, batch, slots, duration, cancel))
    return events + [tail]


def worker_limit():
    available = getattr(os, "process_cpu_count", os.cpu_count)() or 1
    if hasattr(os, "sched_getaffinity"):
        available = min(available, len(os.sched_getaffinity(0)))
    return max(1, min(4, available // 2))


def _init_worker(stop):
    global _stop
    _stop = stop


def _worker(args):
    return _machine_window(*args, _stop)


class _Dense:
    def __init__(self, times, sizes):
        self.times, self.sizes = times, sizes

    def __len__(self):
        return len(self.times)

    def __iter__(self):
        return ((-int(t), 0, int(q), 1) for t, q in zip(self.times, self.sizes))

    def __getitem__(self, i):
        return -int(self.times[i]), 0, int(self.sizes[i]), 1


def _array_runs(incoming, needed, batch, slots, duration, chance, crafts, cancel):
    # For large irregular streams compute the same backwards deadlines in
    # bulk. Keep this optional and bound both memory and signed arithmetic.
    if not 50000 <= crafts <= 3000000 or slots > 256:
        return None
    count = sum(len(runs) if isinstance(runs, _Dense) else sum(n for _, _, _, n in runs)
                for runs, _, _ in incoming)
    if count > 3500000 or count < 10000:
        return None
    rate = Fraction(str(chance or 100)) / 100
    if max(needed, batch, crafts * rate.numerator, rate.denominator, duration * crafts) >= 2**60:
        return None
    try:
        import numpy as np
    except ImportError:
        return None
    times = np.empty(count + len(incoming), dtype=np.int64)
    amounts = np.empty_like(times)
    pos = 0
    total = 0
    for runs, used, kept in incoming:
        total += kept
        if total >= 2**60:
            return None
        if isinstance(runs, _Dense):
            total += int(runs.sizes.sum()) * used
            if total >= 2**60 or runs.times[-1] >= 2**60:
                return None
            if used:
                times[pos:pos+len(runs)] = runs.times
                amounts[pos:pos+len(runs)] = runs.sizes * used
                pos += len(runs)
            if kept:
                times[pos], amounts[pos] = runs.times[-1], kept
                pos += 1
            continue
        for t, gap, size, n in runs:
            total += size * used * n
            if -t + gap * n >= 2**60 or total >= 2**60:
                return None
            if used:
                times[pos:pos+n] = np.arange(n, dtype=np.int64) * gap - t
                amounts[pos:pos+n] = size * used
                pos += n
        if kept:
            times[pos] = max(-t + gap * (n-1) for t, gap, _, n in runs)
            amounts[pos] = kept
            pos += 1
    if total < needed:
        return None
    order = times[:pos].argsort(kind="stable")
    cumulative = amounts[order].cumsum()
    del amounts
    if cancel is not None and cancel.is_set():
        raise InterruptedError
    # The jth attempt from the front is due when the first j-1 attempts
    # no longer cover demand. Search cumulative requests in reverse order.
    thresholds = np.arange(crafts-1, -1, -1, dtype=np.int64)
    thresholds *= rate.numerator
    thresholds //= rate.denominator
    thresholds *= -batch
    thresholds += needed
    starts = times[order[np.searchsorted(cumulative, thresholds)]]
    del times, cumulative, order, thresholds
    # Identical slots: start[i] = max(deadline[i], start[i-slots]) + duration.
    offsets = np.arange(1, (crafts + slots - 1)//slots + 1, dtype=np.int64) * duration
    for lane in range(min(slots, crafts)):
        values = starts[lane::slots]
        shift = offsets[:len(values)]
        values += duration
        values -= shift
        np.maximum.accumulate(values, out=values)
        values += shift
    unique, sizes = np.unique(starts, return_counts=True)
    if len(unique) == 1:
        return [(-int(unique[0]), 0, crafts, 1)]
    gaps = np.diff(unique)
    cuts = np.flatnonzero((sizes[1:] != sizes[:-1]) | (gaps != np.append(gaps[1:], gaps[-1]))) + 1
    if len(cuts) > 100000:
        # Preserve dense streams as compact numeric arrays for the next supplier.
        return _Dense(unique, sizes)
    result = []
    start = 0
    for end in [*cuts.tolist(), len(unique)]:
        result.append((-int(unique[start]), int(gaps[start]) if end-start > 1 else 0,
                       int(sizes[start]), end-start))
        start = end
    return result


def _uncovered_requests(incoming, needed):
    # Work backwards: keep exactly the latest 'needed' units. Find the
    # boundary in compressed streams rather than visiting every craft.
    streams = []
    for runs, used, kept in incoming:
        if used:
            streams.extend((-t, gap, size * used, n) for t, gap, size, n in runs)
        if kept:
            streams.append((max((n - 1) * g - t for t, g, _, n in runs), 0, kept, 1))

    def before(t, start, gap, n):
        if t <= start:
            return 0
        return min(n, (t - start + gap - 1) // gap) if gap else n

    lo = min(t for t, _, _, _ in streams)
    hi = max(t + g * (n - 1) for t, g, _, n in streams)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        total = sum(before(mid, t, g, n) * q for t, g, q, n in streams)
        if total < needed:
            lo = mid
        else:
            hi = mid - 1
    result = []
    for t, g, q, n in streams:
        count = before(lo, t, g, n)
        if count:
            result.append(([(-t, g, q, count)], 1, 0))
            needed -= count * q
    if len(result) == 1:
        t, g, q, n = result[0][0][0]
        if needed == q and -lo == t - g * n:
            return [([(t, g, q, n + 1)], 1, 0)]
    result.append(([(-lo, 0, needed, 1)], 1, 0))
    return result


def _machine_window(task, slots, duration, incoming, unknown, cancel):
    runs = None
    crafts = task["crafts"]
    groups = (crafts + slots - 1) // slots
    if not incoming or unknown:
        runs = []
        if crafts >= slots:
            runs.append((-duration, duration, slots, crafts // slots))
        if crafts % slots:
            runs.append((-groups * duration, 0, crafts % slots, 1))
    else:
        incoming, needed, batch = _integer_demands(incoming, task["needed"], task["batch"])
        try:
            fast = _array_runs(incoming, needed, batch, slots, duration, task.get("chance"), crafts, cancel)
        except InterruptedError:
            return None
        if fast is not None:
            return fast[-1][0] - fast[-1][1] * (fast[-1][3]-1), fast[0][0] + duration, fast if task["depends_on"] else None
        incoming = [(list(r) if isinstance(r, _Dense) else r, u, k) for r, u, k in incoming]
        if task.get("stored"):
            incoming = _uncovered_requests(incoming, needed)
        consumer, used, kept = incoming[0]
        last, spacing, size, repeats = consumer[0]
        if task.get("chance") is not None and task["chance"] < 100:
            deadlines = _attempt_deadlines(incoming, needed, batch, task.get("chance") or 100, cancel)
            try:
                runs = _compress(_latest_starts(incoming, crafts, 1, slots, duration, cancel, deadlines))
            except InterruptedError:
                return None
        elif (continuous := _saturated(incoming, needed, batch, slots, duration)):
            runs = continuous
        elif (len(incoming) == len(consumer) == 1 and not kept
                and used * size == slots * batch):
            # One wave feeds exactly one downstream wave.
            runs = [(last - duration, max(duration, spacing), slots, repeats)]
        elif task["depends_on"] and (periodic := _periodic_supply(incoming, needed, batch, slots, duration)):
            runs = periodic
        elif task["depends_on"] and slots == 1 and needed >= 10000 * batch:
            try:
                runs = _busy_tail(incoming, needed, batch, slots, duration, cancel)
                if not runs:
                    runs = _supply_runs(incoming, needed, batch, slots, duration, cancel)
            except InterruptedError:
                return None
        elif not task["depends_on"]:
            window = _source_window(incoming, needed, batch, slots, duration, cancel)
            if window is None:
                return None
            first, finish = window
        else:
            try:
                runs = _supply_runs(incoming, needed, batch, slots, duration, cancel)
            except InterruptedError:
                return None
    if runs:
        first = min(t - gap * (n - 1) for t, gap, _, n in runs)
        finish = max(r[0] for r in runs) + duration
    return first, finish, runs if task["depends_on"] else None


def schedule_plan(plan, machine_setting, cancel=None, cache=None, workers=1):
    limit = min(workers, worker_limit())
    if limit > 1 and sum(t["crafts"] >= 100000 for t in plan["tasks"]) >= 2:
        ctx = multiprocessing.get_context("spawn")
        try:
            stop = ctx.Event()
            with ProcessPoolExecutor(limit, mp_context=ctx, initializer=_init_worker,
                                     initargs=(stop,)) as pool:
                try:
                    return _schedule(plan, machine_setting, cancel, cache, pool)
                finally:
                    stop.set()
        except (BrokenProcessPool, OSError):
            pass
    return _schedule(plan, machine_setting, cancel, cache, None)


def _schedule(plan, machine_setting, cancel, cache, pool):
    # The planner emits consumers before suppliers. Each consumer's latest
    # feasible starts are deadlines for its suppliers. With equal durations
    # per process and dedicated slots, moving any start earlier can only
    # tighten upstream constraints, so this gives the minimum makespan.
    tasks = plan["tasks"]
    settings = {t["id"]: machine_setting(t["machine"]) for t in tasks}
    tick_scale = math.lcm(*(Fraction(str(ticks)).denominator for _, ticks in settings.values()))
    unknown = {t["machine"] for t in tasks if settings[t["id"]][1] <= 0}
    requests = {}
    parent_keys = {}
    rows = []
    pending = {}
    parents = {}
    for task in tasks:
        for supplier in task["depends_on"]:
            parents.setdefault(supplier, []).append(task["id"])

    def collect(task_id):
        if task_id not in pending:
            return True
        task, result, signature, saved = pending.pop(task_id)
        if isinstance(result, Future):
            while not result.done():
                if cancel is not None and cancel.is_set():
                    return False
                wait([result], timeout=0.05)
            result = result.result()
        if result is None:
            return False
        first, finish, runs = result
        crafts = task["crafts"]
        if cache and not unknown and not saved and not isinstance(runs, _Dense):
            cache.put(signature, [first, finish, runs if task["depends_on"] else None,
                                  bool(task["depends_on"]) and isinstance(runs, _Parallel)])
        first, finish = Fraction(first, tick_scale), Fraction(finish, tick_scale)
        rows.append(dict(item=task["item"], machine=task["machine"], crafts=crafts, recipe_id=task["id"],
                         start=first, finish=finish, duration=finish - first,
                         unknown=bool(unknown)))
        if unknown or not task["depends_on"]:
            return True
        amounts = {}
        for part in task["inputs"]:
            unit = part.get("unit", "item")
            key = material_key(part["item"], unit)
            pair = amounts.setdefault(key, [0, 0])
            pair[0 if part.get("consumed", True) else 1] += to_base_amount(part["amount"], unit)
        for key, (consumed, kept) in amounts.items():
            if cache:
                parent_keys.setdefault(key, []).append([signature, consumed, kept])
            if key in suppliers:
                requests.setdefault(key, []).append((runs, consumed, kept))

        return True

    # Resolve consumer futures in original order, only when their supplier
    # needs the combined demand. SQLite and plan assembly stay in the parent.
    suppliers = {t["key"] for t in tasks}
    for task in tasks:
        if pool and cancel is not None and cancel.is_set():
            return None
        if not all(collect(parent) for parent in parents.get(task["id"], [])):
            return None
        signature = None
        slots, duration = settings[task["id"]]
        duration = int(Fraction(str(duration)) * tick_scale)
        crafts = task["crafts"]
        incoming = requests.pop(task["key"], [])
        runs = None
        saved = None
        if cache and not unknown:
            # Parent signatures represent the complete deadline streams,
            # including every consumer of a shared supplier.
            signature = digest([CACHE_VERSION, "schedule", tick_scale, slots, duration,
                                task["key"], crafts, task["needed"], task["batch"],
                                task.get("chance"), bool(task["depends_on"]),
                                parent_keys.pop(task["key"], [])])
            saved = cache.get(signature)
        if saved:
            first, finish, runs, parallel = saved
            if parallel:
                runs = _Parallel(runs)
            result = first, finish, runs
        else:
            args = (task, slots, duration, incoming, bool(unknown))
            if (pool and incoming and not unknown and crafts >= 100000
                    and sum(len(r) for r, _, _ in incoming) < 10000):
                result = pool.submit(_worker, args)
            else:
                result = _machine_window(*args, cancel)
        pending[task["id"]] = task, result, signature, saved
    if not all(collect(key) for key in list(pending)):
        return None
    order = {task["id"]: i for i, task in enumerate(tasks)}
    rows.sort(key=lambda row: order[row["recipe_id"]])

    total = -min((r["start"] for r in rows), default=0)
    processes = []
    for row in rows:
        row["start"] += total
        row["finish"] += total
        processes.append(dict(process=f"{row['item']} ({row['machine']})", crafts=row["crafts"], recipe_id=row["recipe_id"],
                              ticks=row["finish"], unknown=row["unknown"]))
    processes.sort(key=lambda p: (p["ticks"], p["process"].lower()))
    return dict(rows=rows, processes=processes, total_ticks=total, unknown=sorted(unknown))


def suggestions(values, text):
    query = text.strip().casefold()
    return sorted((v for v in values if query in v.casefold()),
                  key=lambda v: (v.casefold() != query, not v.casefold().startswith(query), v.casefold()))


def material_catalog(profile):
    names, units, inputs = {}, {}, {}
    outputs = set(profile.base_materials)

    def remember(name, unit):
        names.setdefault(name.lower(), name)
        units.setdefault(name.lower(), set()).add(unit)

    for recipe in profile.recipes:
        remember(recipe.output, recipe.output_unit)
        outputs.add(material_key(recipe.output, recipe.output_unit))
    for recipe in profile.recipes:
        for part in recipe.inputs:
            name, unit = part["item"], normalize_unit(part.get("unit"))
            remember(name, unit)
            key = material_key(name, unit)
            if key not in outputs:
                inputs.setdefault(key, (name, unit))
    for key in profile.base_materials:
        name, _, kind = key.rpartition("::")
        if name and name not in names:
            remember(name, "mB" if kind == "fluid" else "item")
    return names, units, inputs


def matches_recipe(recipe, query, fields):
    if not query:
        return True
    return (("Outputs" in fields and query in recipe.output.casefold())
            or ("Machine" in fields and query in recipe.machine.casefold())
            or ("Inputs" in fields and any(query in p["item"].casefold() for p in recipe.inputs)))


if __name__ == "__main__":
    multiprocessing.freeze_support()
    # Qt and spawned processes must import the same picklable module.
    from qt_ui import run
    sys.exit(run())
