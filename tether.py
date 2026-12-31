"""Local, single-request Connect transport. Profile writes stay on the Qt thread."""
import hashlib
import json
import os
import secrets
import tempfile
import time
from copy import deepcopy
from pathlib import Path
from PySide6.QtCore import QObject, QTimer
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


class Tether(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self.accept)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.indicate)
        self.path = self.token = None
        self.last = 0

    def stop(self):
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
        self.window.live.setText("Connect: live" if live else "Connect: offline")
        self.window.live.setStyleSheet("color:#68c47c" if live else "color:#e9a323")

    def accept(self):
        while self.server.hasPendingConnections():
            sock = self.server.nextPendingConnection()
            sock.setReadBufferSize(262145)
            sock.disconnected.connect(sock.deleteLater)
            sock.readyRead.connect(lambda s=sock: self.read(s))
            QTimer.singleShot(5000, sock, sock.abort)
            self.read(sock)

    def read(self, sock):
        if sock.bytesAvailable() > 262144:
            sock.abort()
            return
        if not sock.canReadLine() or sock.property("done"):
            return
        sock.setProperty("done", True)
        try:
            msg = json.loads(bytes(sock.readLine()))
            if not self.token or msg["token"] != self.token or msg["protocol"] != 1:
                sock.abort()
                return
            reply = self.handle(msg)
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            reply = "Invalid recipe"
        except (OSError, core.SaveError):
            reply = "Save failed. Check desktop"
        sock.write((json.dumps({"result": reply, "profile": self.window.profile.name}) + "\n").encode())
        sock.disconnectFromHost()

    def handle(self, msg):
        if msg["action"] == "ping":
            self.last = time.monotonic()
            self.indicate()
            return "live"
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
