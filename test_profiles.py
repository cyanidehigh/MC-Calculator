import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import desktop_app as app


class ProfileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        swap = patch.object(app, "PROFILE_ROOT", self.root / "profile")
        swap.start()
        self.addCleanup(swap.stop)
        self.profile = app.Profile("p", "Pack", [app.Recipe("r", "Iron", 1)])
        app.save_profile(self.profile)
        self.folder = self.profile.directory

    def test_rename_and_delete_recipe(self):
        (self.folder / "notes.txt").write_text("keep")
        self.profile.name = "New"
        self.profile.recipes.clear()
        app.save_profile(self.profile)
        self.assertFalse(self.folder.exists())
        self.assertEqual(app.load_profiles(), [self.profile])
        self.assertTrue((self.profile.directory / "notes.txt").exists())
        self.assertTrue(list(self.root.glob("profile-backups/save-*/Iron-r.json")))

    def test_rollback(self):
        rename = Path.rename
        def interrupt(path, target):
            if path.name == "new":
                raise OSError("Simulated failed switch")
            return rename(path, target)
        self.profile.recipes.clear()
        with patch.object(Path, "rename", interrupt), self.assertRaises(app.SaveError):
            app.save_profile(self.profile)
        self.assertEqual(app.profile_files(self.folder), self.profile.snapshot)

    def test_startup_recovery(self):
        pending = self.root / "profile-backups/pending/Pack/Pack"
        self.folder.rename(pending)
        self.assertEqual(app.load_profiles(), [self.profile])

    def test_external_change_and_bad_json(self):
        recipe = self.folder / "Iron-r.json"
        recipe.write_text("{")
        for profile in (self.profile, app.load_profiles()[0]):
            with self.assertRaises(app.SaveError):
                app.save_profile(profile)
        self.assertEqual(recipe.read_text(), "{")

    def test_collision(self):
        with self.assertRaises(app.SaveError):
            app.save_profile(app.Profile("other", "Pack"))
        self.assertEqual(app.profile_files(self.folder), self.profile.snapshot)


if __name__ == "__main__":
    unittest.main()
