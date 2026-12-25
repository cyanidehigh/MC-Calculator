import unittest
from types import SimpleNamespace

import desktop_app as app


def part(item, amount=1, unit="item", consumed=True):
    return dict(item=item, amount=amount, unit=unit, consumed=consumed)


def recipe(name, *inputs, batch=1, unit="item", route=None):
    return app.Recipe(route or name, name, batch, unit, "Press", list(inputs))


class SurplusTests(unittest.TestCase):
    def setUp(self):
        self.routes = [
            recipe("Target", part("A"), part("B")),
            recipe("A", part("Plate", 5)),
            recipe("B", part("Intermediate")),
            recipe("Intermediate", part("plate", 3)),
            recipe("Plate", part("Ore", 2), part("Mould", consumed=False), batch=4),
        ]

    def plan(self, **settings):
        return app.build_best_plan("Target", 1, app.group_recipes(self.routes), **settings)

    def test_shared_batches_and_timing(self):
        plan = self.plan()
        self.assertEqual(plan["crafts"]["Plate"]["amount"], 2)
        self.assertEqual(plan["raw"]["ore::item"]["amount"], 4)
        self.assertEqual(plan["raw"]["mould::item"]["amount"], 1)
        self.assertFalse(plan["surplus"])
        machine = SimpleNamespace(machine_setting=lambda _: (1, 10))
        schedule = app.CalculatorApp.build_time_schedule(machine, plan)
        starts = {row["item"]: row["start"] for row in schedule["rows"]}
        self.assertEqual(starts["A"], 20)
        self.assertEqual(starts["Intermediate"], 20)
        self.assertEqual(schedule["total_ticks"], 50)
        self.routes[0].inputs.reverse()
        self.assertEqual(self.plan()["raw"], plan["raw"])

    def test_surplus_resets_and_includes_final_output(self):
        self.routes[0].output_amount = 3
        self.routes[1].inputs = [part("Plate", 2)]
        for _ in range(2):
            plan = self.plan()
            self.assertEqual(plan["surplus"]["plate::item"]["amount"], 3)
            self.assertEqual(plan["surplus"]["target::item"]["amount"], 2)
            self.assertEqual(plan["crafts"]["Plate"]["amount"], 2)

    def test_fluid_and_item_are_independent(self):
        self.routes = [
            recipe("Target", part("Water", 0.3, "B"), part("Water", 400, "mB"), part("Water")),
            recipe("Water", part("Ice"), batch=0.25, unit="B"),
        ]
        plan = self.plan()
        self.assertEqual(plan["raw"]["water::item"]["amount"], 1)
        self.assertEqual(plan["raw"]["ice::item"]["amount"], 3)
        self.assertEqual(plan["surplus"]["water::fluid"]["amount"], 50)

    def test_route_uses_total_demand_and_rejects_unused_inputs(self):
        self.routes.append(recipe("Plate", part("Scrap", 3), batch=10, route="bulk"))
        plan = self.plan()
        self.assertEqual(set(plan["raw"]), {"scrap::item"})
        self.assertEqual(plan["surplus"]["plate::item"]["amount"], 2)
        preferred = self.plan(preferred_routes={"plate": "Plate"})
        self.assertNotIn("bulk", preferred["crafts"])
        self.assertFalse(preferred["surplus"])
        base = self.plan(base_materials=["plate::item"])
        self.assertEqual(base["raw"]["plate::item"]["amount"], 8)

    def test_circular_input_stops(self):
        self.routes = [recipe("Target", part("A")), recipe("A", part("Target"))]
        with self.assertRaisesRegex(ValueError, "No acyclic route"):
            self.plan()
        self.routes.append(recipe("A", part("Ore"), route="valid"))
        self.assertIn("valid", self.plan()["crafts"])
