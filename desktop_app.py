import json
import shutil
import tempfile
from copy import deepcopy
import math
from fractions import Fraction
from graphlib import CycleError, TopologicalSorter
import re
import sys
import heapq
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROFILE_ROOT = ROOT / "profile"
APP_VERSION = "0.8.0"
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


def material_key(item, unit="item"):
    return f"{item.lower()}::{unit_kind(unit)}"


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


def build_best_plan(item, amount, recipes_by_output, unit="item", preferred_routes=None,
                    base_materials=None, machines=None, cancel=None):
    preferred_routes = preferred_routes or {}
    base_materials = set(base_materials or [])
    root = material_key(item, unit)
    amount = Fraction(str(amount))
    options = {}
    alternatives = set()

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
        graph = TopologicalSorter()
        materials = {}
        recipes = {}
        undecided = []
        pending = [(item, unit)]
        while pending:
            name, u = pending.pop()
            key = material_key(name, u)
            if key in materials:
                continue
            materials[key] = (name, u)
            graph.add(key)
            candidates = routes(name, u)
            if not candidates:
                continue
            if len(candidates) > 1 and key not in selected:
                undecided.append(key)
                continue
            recipe = selected.get(key, candidates[0])
            recipes[key] = recipe
            for part in recipe.inputs:
                child = (part["item"], normalize_unit(part.get("unit")))
                graph.add(material_key(*child), key)
                pending.append(child)
        return list(graph.static_order()), materials, recipes, undecided

    def time_score(candidate_plan):
        if "schedule" not in candidate_plan:
            schedule = schedule_plan(candidate_plan, lambda m: machine_settings(machines or {}, m), cancel)
            if schedule is None:
                raise InterruptedError
            candidate_plan["schedule"] = schedule
        schedule = candidate_plan["schedule"]
        unknown = bool(schedule["unknown"])
        return unknown, 0 if unknown else schedule["total_ticks"]

    best = score = None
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
        plan = empty_plan()
        tasks = {}
        missing = 0
        for key in order:
            name, u = materials[key]
            needed = demand[key]
            if key not in recipes:
                if key in undecided:
                    continue
                add_raw(plan, name, needed, u)
                kind = "raw" if key in base_materials else "missing"
                missing += int(kind == "missing")
                plan["chain"].append(dict(item=name, amount=needed, unit=u, type=kind))
                continue
            recipe = recipes[key]
            if key in alternatives:
                source = "Desired" if len(options[key]) == 1 else "Selected"
                plan["choices"].append(f"{source} route: {recipe.label()}")
                plan["choice_ids"].append(recipe.id)
            batch = recipe.output_base_amount()
            successes = math.ceil(needed / batch)
            crafts = recipe.attempts(successes)
            add_craft(plan, recipe, crafts)
            produced = successes * batch
            plan["chain"].append(dict(item=name, amount=produced, unit=u, type="crafted",
                                      crafts=crafts, machine=recipe.machine))
            if produced > needed:
                plan["surplus"][key] = dict(item=recipe.output, amount=produced - needed,
                                            unit=recipe.output_unit)
            dependencies = set()
            for part in recipe.inputs:
                part_unit = normalize_unit(part.get("unit"))
                child = material_key(part["item"], part_unit)
                quantity = to_base_amount(part["amount"], part_unit)
                if part.get("consumed", True):
                    quantity *= crafts
                else:
                    plan["chain"].append(dict(item=part["item"], amount=quantity,
                                              unit=part_unit, type="reusable"))
                demand[child] = demand.get(child, 0) + quantity
                dependencies.add(child)
            tasks[key] = dict(id=recipe.id, recipe_id=recipe.id, item=recipe.output,
                              machine=recipe.machine or "Recipe", crafts=crafts,
                              key=key, needed=needed, batch=batch, inputs=recipe.inputs, chance=recipe.chance,
                              depends_on=dependencies)


        plan["cost"] = sum(row["amount"] for row in plan["raw"].values())
        if undecided:
            bound = plan["cost"]
            for key in undecided:
                # Direct leaf costs are additive even for shared raw inputs.
                def leaf_cost(recipe):
                    runs = recipe.attempts(math.ceil(demand[key] / recipe.output_base_amount()))
                    return sum(to_base_amount(p["amount"], p.get("unit"))
                               * (runs if p.get("consumed", True) else 1)
                               for p in recipe.inputs
                               if not routes(p["item"], p.get("unit", "item")))
                bound += min(map(leaf_cost, options[key]))
            if score and (missing, bound) > score[:2]:
                pruned += 1
                continue
            key = undecided[0]
            stack.extend({**selected, key: r} for r in reversed(options[key]))
            continue

        checked += 1
        for task in tasks.values():
            task["depends_on"] = sorted(tasks[k]["id"] for k in task["depends_on"] if k in tasks)
            plan["tasks"].append(task)
        if root in tasks:
            plan["root_tasks"] = [tasks[root]["id"]]
        candidate = (missing, plan["cost"],
                     sum(row["amount"] for row in plan["surplus"].values()),
                     sum(task["crafts"] for task in tasks.values()))
        # Time is the last tie-breaker. Don't schedule every provisional winner.
        if score is None or candidate < score:
            best, score = plan, candidate
            timing_incomplete = False
        elif candidate == score:
            try:
                previous = time_score(best)
                current = time_score(plan)
            except InterruptedError:
                stack.append(selected)
                break
            timing_incomplete |= previous[0] or current[0]
            if current < previous:
                best = plan

    if best is None:
        if stack:
            return None
        raise ValueError(f"No acyclic route for {item}. Check preferred routes or mark a cycle input as a base material.")
    try:
        timing_incomplete |= time_score(best)[0]
    except InterruptedError:
        return None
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

def _requests(runs, consumed, kept):
    if consumed:
        for last, spacing, count, repeats in runs:
            quantity = count * consumed
            for index in range(repeats):
                yield index * spacing - last, quantity
    if kept:
        last, spacing, _, repeats = runs[-1]
        yield (repeats - 1) * spacing - last, kept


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
    def attempts(quantity):
        successes = (quantity + batch - 1) // batch
        return (successes * rate.denominator + rate.numerator - 1) // rate.numerator

    remaining = attempts(needed)
    streams = (_requests(*request) for request in requests)
    for index, (back, quantity) in enumerate(heapq.merge(*streams)):
        if index % 1024 == 1023 and cancel is not None and cancel.is_set():
            raise InterruptedError
        needed -= quantity
        earlier = attempts(needed)
        if remaining > earlier:
            yield back, remaining - earlier
        remaining = earlier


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


def _source_window(incoming, needed, batch, slots, duration, cancel):
    # No crafted inputs: only the endpoints matter. Each deadline imposes
    # a bound for the entire cumulative demand due by that time.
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


def _supply_runs(incoming, needed, batch, slots, duration, cancel):
    # Split off an isolated, regular stream at the early end of the timeline.
    # Check the join for slot conflicts before using the compressed run.
    longest = max(range(len(incoming)), key=lambda i: incoming[i][0][-1][3])
    runs, used, kept = incoming[longest]
    last, spacing, size, repeats = runs[-1]
    volume = used * size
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


def schedule_plan(plan, machine_setting, cancel=None):
    # The planner emits consumers before suppliers. Each consumer's latest
    # feasible starts are deadlines for its suppliers. With equal durations
    # per process and dedicated slots, moving any start earlier can only
    # tighten upstream constraints, so this gives the minimum makespan.
    tasks = plan["tasks"]
    settings = {t["id"]: machine_setting(t["machine"]) for t in tasks}
    tick_scale = math.lcm(*(Fraction(str(ticks)).denominator for _, ticks in settings.values()))
    unknown = {t["machine"] for t in tasks if settings[t["id"]][1] <= 0}
    requests = {}
    rows = []
    for task in tasks:
        slots, duration = settings[task["id"]]
        duration = int(Fraction(str(duration)) * tick_scale)
        crafts = task["crafts"]
        groups = (crafts + slots - 1) // slots
        incoming = requests.pop(task["key"], [])
        runs = None
        if not incoming or unknown:
            runs = []
            if crafts >= slots:
                runs.append((-duration, duration, slots, crafts // slots))
            if crafts % slots:
                runs.append((-groups * duration, 0, crafts % slots, 1))
        else:
            incoming, needed, batch = _integer_demands(incoming, task["needed"], task["batch"])
            consumer, used, kept = incoming[0]
            last, spacing, size, repeats = consumer[0]
            if task.get("chance") is not None and task["chance"] < 100:
                deadlines = _attempt_deadlines(incoming, needed, batch, task["chance"], cancel)
                try:
                    runs = _compress(_latest_starts(incoming, crafts, 1, slots, duration, cancel, deadlines))
                except InterruptedError:
                    return None
            elif (len(incoming) == len(consumer) == 1 and not kept
                    and used * size == slots * batch):
                # One wave feeds exactly one downstream wave.
                runs = [(last - duration, max(duration, spacing), slots, repeats)]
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
            last, spacing, _, repeats = runs[-1]
            first = last - spacing * (repeats - 1)
            finish = runs[0][0] + duration
        first, finish = Fraction(first, tick_scale), Fraction(finish, tick_scale)
        rows.append(dict(item=task["item"], machine=task["machine"], crafts=crafts, recipe_id=task["id"],
                         start=first, finish=finish, duration=finish - first,
                         unknown=bool(unknown)))
        if unknown or not task["depends_on"]:
            continue
        amounts = {}
        for part in task["inputs"]:
            unit = part.get("unit", "item")
            key = material_key(part["item"], unit)
            pair = amounts.setdefault(key, [0, 0])
            pair[0 if part.get("consumed", True) else 1] += to_base_amount(part["amount"], unit)
        for key, (consumed, kept) in amounts.items():
            requests.setdefault(key, []).append((runs, consumed, kept))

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
    sys.modules["desktop_app"] = sys.modules[__name__]
    from qt_ui import run
    sys.exit(run())
