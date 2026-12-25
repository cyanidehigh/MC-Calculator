import unittest

import desktop_app as app
from test_surplus import part, recipe


class SearchTests(unittest.TestCase):
    def test_ranked_substrings(self):
        names = ["Cast Iron", "Iron Plate", "Iron", "Iron Dust", "Tin"]
        self.assertEqual(app.suggestions(names, "IRON"),
                         ["Iron", "Iron Dust", "Iron Plate", "Cast Iron"])

    def test_reverse_lookup_includes_reusable_inputs(self):
        r = recipe("Plate", part("Cast", consumed=False))
        self.assertTrue(app.matches_recipe(r, "cast", {"Inputs", "Outputs"}))
        self.assertFalse(app.matches_recipe(r, "cast", {"Outputs"}))
        self.assertTrue(app.matches_recipe(r, "ress", {"Machine"}))

    def test_missing_materials_are_profile_local_and_unit_aware(self):
        p = app.Profile("p", "Pack", recipes=[
            recipe("Alloy", part("Oil", 1, "B"), part("oil", 15, "mB"),
                   part("Oil"), part("Copper"), part("Sand")),
            recipe("Copper"), recipe("Oil")], base_materials=["sand::item"])
        names, units, missing = app.material_catalog(p)
        self.assertEqual(len(names), 4)
        self.assertEqual(units["oil"], {"item", "B", "mB"})
        self.assertEqual(missing, {"oil::fluid": ("Oil", "B")})
        p.recipes.append(recipe("Oil", unit="mB", route="fluid"))
        self.assertFalse(app.material_catalog(p)[2])
        self.assertFalse(app.material_catalog(app.Profile("other", "Other"))[0])
