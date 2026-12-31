import unittest
from dataclasses import replace

import desktop_app as app
from test_surplus import part, recipe


class DuplicateTests(unittest.TestCase):
    def test_equivalent_quantities_and_distinct_alternatives(self):
        original = recipe("Steam", part("Water", 1, "B"), part("Tank", consumed=False), unit="B")
        candidate = replace(original, id="other", output="steam", output_unit="mB",
                            output_amount=1000, chance=100, machine="press",
                            inputs=[part("Tank", consumed=False), part("Water", 500, "mB"),
                                    part("water", 0.5, "B")])
        self.assertIs(app.duplicate_recipe([original], candidate), original)
        self.assertIsNone(app.duplicate_recipe([], candidate))
        for change in [dict(output="Gas"), dict(output_unit="item"), dict(output_amount=999),
                       dict(machine="Boiler"), dict(chance=99.5),
                       dict(inputs=[part("Tank"), part("Water", 1, "B")]),
                       dict(inputs=[part("Tank", consumed=False), part("Water", 999, "mB")])]:
            with self.subTest(change=change):
                self.assertIsNone(app.duplicate_recipe([original], replace(candidate, **change)))
