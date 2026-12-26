import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

import desktop_app as app
from test_surplus import recipe, part


class CacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = patch.object(app, "PROFILE_ROOT", Path(tmp.name) / "profile")
        root.start()
        self.addCleanup(root.stop)
        self.p = app.Profile("a", "Pack", [
            recipe("Panel", part("A"), part("B")),
            recipe("A", part("Plate", 3)),
            recipe("B", part("Plate", 2)),
            recipe("Plate", part("Ore"), batch=4),
        ], machines={"Press": {"ticksPerCraft": 5}})

    def check(self, amount=7):
        p = self.p
        expected = app.build_best_plan("Panel", amount, app.group_recipes(p.recipes),
                                       "item", p.preferred_routes, p.base_materials, p.machines)
        self.assertEqual(app.calculate_profile(p, "Panel", amount), expected)
        return expected

    def test_persistence_and_unrelated_edits(self):
        plan = self.check()
        self.p.recipes.append(recipe("Glass", part("Sand")))
        with patch.object(app, "build_best_plan", side_effect=AssertionError):
            self.assertEqual(app.calculate_profile(self.p, "Panel", 7), plan)
        cache = app.profile_cache(self.p)
        self.p.id = "b"
        self.check()
        cache.clear()
        self.assertFalse(cache.path.exists())
        self.assertTrue(app.profile_cache(self.p).path.exists())

    def test_changes_match_uncached(self):
        p = self.p
        self.check()
        p.recipes[1].inputs[0]["amount"] = 5
        self.check()
        p.recipes.append(recipe("Ore", part("Stone")))
        self.check()
        p.recipes.append(recipe("Plate", part("Dust"), route="other", batch=24))
        self.check()
        p.preferred_routes["plate"] = "Plate"
        self.check()
        p.recipes[3].chance = 27.5
        self.check()
        p.machines["Press"]["simultaneousCrafts"] = 3
        self.check()
        p.base_materials.append(app.material_key("Plate"))
        self.check()
        self.check(25)

    def test_reuses_unaffected_schedules(self):
        self.check()
        self.p.recipes[3].inputs[0]["amount"] = 2
        with patch.object(app, "_integer_demands", side_effect=AssertionError):
            app.calculate_profile(self.p, "Panel", 7)

    def test_cancelled_or_damaged_cache(self):
        stop = Event()
        stop.set()
        self.assertIsNone(app.calculate_profile(self.p, "Panel", 7, cancel=stop))
        self.check()
        app.profile_cache(self.p).path.write_bytes(b"invalid")
        self.check()
