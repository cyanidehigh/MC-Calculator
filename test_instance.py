import json
import tempfile
import unittest
from pathlib import Path

from desktop_app import inspect_instance


class InstanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.mods = self.root / "mods"
        self.mods.mkdir()
        self.meta = self.root / "minecraftinstance.json"
        self.meta.write_text(json.dumps({"gameVersion": "1.12.2",
                                         "baseModLoader": {"name": "forge-14.23.5.2860"}}))

    def test_mods_folder_and_disabled_files(self):
        (self.mods / "jei_1.12.2-4.15.0.293.jar").touch()
        (self.mods / "appliedenergistics2-1.jar.disabled").touch()
        (self.mods / "ae2stuff-1.jar").touch()
        result = inspect_instance(self.mods)
        self.assertEqual(result, inspect_instance(self.root))
        self.assertEqual(result["JEI"], "4.15.0.293")
        self.assertEqual(result["AE2"], "Not detected")

    def test_invalid_instance(self):
        for data in ("{", "{}", "null"):
            self.meta.write_text(data)
            with self.assertRaises(ValueError):
                inspect_instance(self.root)
        self.meta.unlink()
        with self.assertRaises(ValueError):
            inspect_instance(self.root)
