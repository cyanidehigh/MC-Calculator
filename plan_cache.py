"""Disposable per-profile calculation data. Never deserialize executable objects."""
import hashlib
import json
import sqlite3
import zlib
from fractions import Fraction


def encode(value):
    if isinstance(value, Fraction):
        return {"$fraction": str(value)}
    raise TypeError(type(value))


def decode(obj):
    if set(obj) == {"$fraction"} and isinstance(obj["$fraction"], str):
        return Fraction(obj["$fraction"])
    return obj


def pack(value):
    return json.dumps(value, default=encode, separators=(",", ":")).encode()


def digest(value):
    return hashlib.sha256(pack(value)).hexdigest()


class PlanCache:
    def __init__(self, root, profile_id, version):
        self.path = root / "calculation-cache" / (digest(profile_id) + ".sqlite")
        self.version = version
        self.db = None
        self.memo = {}

    def __enter__(self):
        try:
            self.path.parent.mkdir(exist_ok=True)
            self.db = sqlite3.connect(self.path, timeout=0.2)
            self.db.execute("CREATE TABLE IF NOT EXISTS entries (key TEXT PRIMARY KEY, data BLOB)")
        except (OSError, sqlite3.Error):
            self.close()
        return self

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    def __exit__(self, exc, *_):
        try:
            if self.db is not None and exc is None:
                self.db.execute("DELETE FROM entries WHERE rowid IN "
                                "(SELECT rowid FROM entries ORDER BY rowid DESC LIMIT -1 OFFSET 8000)")
                self.db.commit()
        except sqlite3.Error:
            pass
        finally:
            self.close()

    def clear(self):
        self.path.unlink(missing_ok=True)

    def get(self, key):
        if self.db is None:
            return None
        try:
            row = self.db.execute("SELECT data FROM entries WHERE key=?", (key,)).fetchone()
            if row:
                return json.loads(zlib.decompress(row[0]), object_hook=decode)
        except (sqlite3.Error, ValueError, TypeError, zlib.error, ZeroDivisionError):
            return None

    def put(self, key, value):
        if self.db is not None:
            try:
                self.db.execute("INSERT OR REPLACE INTO entries VALUES (?,?)",
                                (key, zlib.compress(pack(value), 1)))
            except sqlite3.Error:
                pass

    def material(self, recipe, needed, compute):
        identity = (recipe.id, needed)
        if identity not in self.memo:
            key = digest([self.version, "material", vars(recipe), needed])
            result = self.get(key)
            if result is None:
                result = compute()
                self.put(key, result)
            self.memo[identity] = result
        return self.memo[identity]
