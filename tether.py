"""Local, single-request Connect transport. Profile writes stay on the Qt thread."""
import hashlib
import json
import os
import secrets
import tempfile
import time
from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer
import desktop_app as core


def endpoint(folder):
    path = os.path.normcase(str(Path(folder).resolve()))
    return Path.home() / ".mccalculator" / (hashlib.sha256(path.encode()).hexdigest() + ".json")


def imported(profile, data):
    def name(value):
        if not isinstance(value, str) or not value.strip() or len(value) > 256 or not value.isprintable():
            raise ValueError
        return value.strip()

    def flag(value):
        if type(value) is not bool:
            raise ValueError
        return value

    def part(row):
        amount, unit = row["amount"], row["unit"]
        if type(amount) is not int or not 0 < amount < 2**53 or unit not in ("item", "mB"):
            raise ValueError
        return dict(item=name(row["item"]), amount=amount, unit=unit)

    out = part(data["output"])
    inputs = data["inputs"]
    if not isinstance(inputs, list) or len(inputs) > 1024:
        raise ValueError
    parts = [dict(**part(p), consumed=flag(p["consumed"])) for p in inputs]
    chance = data["chance"]
    if type(chance) not in (int, float) or not 0 < chance <= 100:
        raise ValueError
    recipe = core.Recipe(core.make_id("recipe"), out["item"], out["amount"], out["unit"],
                         name(data["machine"]), parts, None if chance == 100 else chance)
    if core.duplicate_recipe(profile.recipes, recipe):
        return None
    updated = deepcopy(profile)
    updated.recipes.append(recipe)
    if flag(data["preferred"]):
        updated.preferred_routes[recipe.output.lower()] = recipe.id
    if flag(data["base"]):
        key = core.material_key(recipe.output, recipe.output_unit)
        updated.base_materials = sorted(set(updated.base_materials) | {key})
    return updated


def inventory_rows(rows):
    if not isinstance(rows, list) or len(rows) > 100000:
        raise ValueError
    stock, duplicates = {}, set()
    for row in rows:
        if not isinstance(row, list) or len(row) != 5:
            raise ValueError
        name, registry, unit, count, tagged = row
        if (not all(isinstance(s, str) and s.strip() and len(s) <= 1024 for s in (name, registry))
                or unit not in ("item", "mB") or type(tagged) is not bool
                or not isinstance(count, str) or len(count) > 19 or not count.isascii()
                or not count.isdecimal() or not 0 < int(count) < 2**63):
            raise ValueError
        key = core.material_key(name, unit)
        if key in stock or tagged:
            duplicates.add(key)
        stock[key] = int(count)
    for key in duplicates:
        del stock[key]
    return stock


class Tether(QObject):
    inventory_ready = Signal(str)
    patterns_ready = Signal(str)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self.accept)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.indicate)
        self.path = self.token = None
        self.bridge = None
        self.last = 0
        self.source = self.pending = self.snapshot = None
        self.kind = "inventory"
        self.patterns = None
        self.timeout = QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(lambda: self.invalidate("ME request timed out"))

    def invalidate(self, reason="ME link changed"):
        self.snapshot = None
        self.patterns = None
        self.timeout.stop()
        self.pending = None
        self.inventory_ready.emit(reason)
        self.patterns_ready.emit(reason)

    def fetch(self, kind="inventory"):
        if not self.source or time.monotonic() - self.last >= 5:
            self.invalidate("Right-click an online Bridge in single-player")
            return
        if self.pending and self.kind != kind:
            signal = self.patterns_ready if kind == "patterns" else self.inventory_ready
            signal.emit("Another ME request is in progress")
        elif not self.pending:
            self.kind = kind
            self.pending = secrets.token_hex(16)
            self.timeout.start(8000)

    def stop(self):
        self.source = None
        self.invalidate()
        self.bridge = None
        self.timer.stop()
        self.server.close()
        self.token = None
        self.last = 0
        if self.path:
            try:
                if self.path.read_bytes() == self.record:
                    self.path.unlink()
            except OSError:
                pass
            self.path = None

    def bind(self, folder):
        self.stop()
        self.window.live.setText("")
        if not folder:
            return
        try:
            path = endpoint(folder)
            path.parent.mkdir(mode=0o700, exist_ok=True)
            if not self.server.listen(QHostAddress.LocalHost, 0):
                raise OSError(self.server.errorString())
            self.token = secrets.token_hex(32)
            self.record = json.dumps(dict(port=self.server.serverPort(), token=self.token)).encode()
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                f.write(self.record)
            os.replace(f.name, path)
            self.path = path
            self.timer.start(1000)
            self.indicate()
        except OSError:
            self.stop()
            self.window.live.setText("Connect unavailable")

    def indicate(self):
        live = self.last and time.monotonic() - self.last < 5
        if not live and self.source:
            self.source = None
            self.invalidate("Connect offline")
        label = "Connect: live" if live else "Connect: offline"
        if live and self.bridge:
            label += f" | ME: {self.bridge}"
        self.window.live.setText(label)
        self.window.live.setStyleSheet("color:#68c47c" if live else "color:#e9a323")

    def accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            sock.setReadBufferSize(16 * 1024**2 + 1)
            sock.disconnected.connect(sock.deleteLater)
            sock.readyRead.connect(lambda s=sock: self.read(s))
            QTimer.singleShot(5000, sock, sock.abort)
            self.read(sock)

    def read(self, sock):
        if sock.bytesAvailable() > (16 * 1024**2 if self.pending else 262144):
            sock.abort()
            return
        if not sock.canReadLine() or sock.property("done"):
            return
        sock.setProperty("done", True)
        try:
            line = bytes(sock.readLine())
            msg = json.loads(line)
            if len(line) > 262144 and msg["action"] not in ("inventory", "patterns"):
                raise ValueError
            if not self.token or msg["token"] != self.token or msg["protocol"] != 1:
                sock.abort()
                return
            reply = self.handle(msg)
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            reply = "Invalid recipe"
        except (OSError, core.SaveError):
            reply = "Save failed. Check desktop"
        response = {"result": reply, "profile": self.window.profile.name}
        if reply == "live" and self.pending:
            response[self.kind] = self.pending
            response["source"] = self.source
        sock.write((json.dumps(response) + "\n").encode())
        sock.disconnectFromHost()

    def handle(self, msg):
        if msg["action"] == "ping":
            status = msg.get("bridge")
            self.bridge = status if status in ("Online", "Starting", "No power", "Disconnected", "AE2 unavailable") else None
            source = msg.get("source") if self.bridge == "Online" else None
            if not isinstance(source, str) or not 1 <= len(source) <= 64:
                source = None
            if self.source != source or time.monotonic() - self.last >= 5:
                self.source = source
                self.invalidate()
            self.last = time.monotonic()
            self.indicate()
            return "live"
        if msg["action"] in ("inventory", "patterns"):
            data = msg["snapshot"]
            if (not self.pending or msg["action"] != self.kind or msg.get("source") != self.source
                    or msg.get("bridge") != "Online" or data[self.kind] != self.pending
                    or time.monotonic() - self.last >= 5):
                return "Expired request"
            if self.kind == "patterns":
                rows = data.get("rows")
                if not isinstance(rows, list) or len(rows) > 20000:
                    self.invalidate("Patterns unavailable or invalid")
                    return "Invalid patterns"
                self.pending = None
                self.timeout.stop()
                self.patterns = rows
                self.patterns_ready.emit("")
                return "received"
            try:
                stock = inventory_rows(data.get("rows"))
            except ValueError:
                self.invalidate("Inventory unavailable or invalid")
                return "Invalid inventory"
            self.pending = None
            self.timeout.stop()
            self.snapshot = (data["rows"], stock, time.strftime("%H:%M:%S"))
            self.inventory_ready.emit("")
            return "received"
        if msg["action"] != "save" or not self.last or time.monotonic() - self.last > 5:
            return "Offline. Approve again"
        w = self.window
        if not w.can_receive(self.path):
            return "Desktop busy or link changed"
        updated = imported(w.profile, msg["recipe"])
        if updated is None:
            return "Recipe already exists"
        core.save_profile(updated)
        w.profiles[w.profile_index] = w.profile = updated
        w.refresh()
        w.status.setText("Saved from MCCalc Remote")
        return "Saved"
