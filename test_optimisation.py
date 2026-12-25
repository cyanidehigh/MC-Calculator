import unittest
from threading import Event

import desktop_app as app
from test_surplus import part, recipe


def optimise(*recipes, amount=1, **settings):
    return app.build_best_plan("Target", amount, app.group_recipes(recipes),
                               base_materials=["ore::item"], **settings)


class OptimisationTests(unittest.TestCase):
    def test_shared_supplier_beats_locally_cheapest_route(self):
        plan = optimise(
            recipe("Target", part("Plate"), part("Wire")),
            recipe("Plate", part("Ore", 4), route="direct"),
            recipe("Plate", part("Ingot", 6), route="shared"),
            recipe("Wire", part("Ingot", 4)),
            recipe("Ingot", part("Ore", 5), batch=10))
        self.assertEqual(plan["cost"], 5)
        self.assertIn("shared", plan["crafts"])
        self.assertFalse(plan["surplus"])

    def test_missing_input_loses_unless_preferred(self):
        routes = [recipe("Target", part("Gap"), route="gap"),
                  recipe("Target", part("Ore", 100), route="complete")]
        self.assertIn("complete", optimise(*routes)["crafts"])
        plan = optimise(*routes, preferred_routes={"target": "gap"})
        self.assertEqual(plan["optimisation"]["missing"], 1)
        self.assertEqual(plan["chain"][-1]["type"], "missing")
        self.assertIn("gap", plan["crafts"])

    def test_unavoidable_gap_does_not_hide_avoidable_one(self):
        plan = optimise(recipe("Target", part("Gap"), part("A")),
                        recipe("A", part("Another"), route="bad"),
                        recipe("A", part("Ore", 20), route="good"))
        self.assertEqual(plan["optimisation"]["missing"], 1)
        self.assertIn("good", plan["crafts"])

    def test_no_mixing_and_surplus_before_crafts(self):
        plan = optimise(recipe("Target", part("Ore", 5), batch=6, route="six"),
                        recipe("Target", part("Ore", 4), batch=4, route="four"), amount=10)
        self.assertEqual(plan["cost"], 10)
        self.assertEqual(set(plan["crafts"]), {"six"})
        plan = optimise(recipe("Target", part("Ore", 2), batch=3, route="extra"),
                        recipe("Target", part("Ore"), route="exact"), amount=2)
        self.assertIn("exact", plan["crafts"])

    def test_crafts_before_time_then_parallel_time(self):
        quick = recipe("Target", part("Ore"), route="quick")
        slow = recipe("Target", part("Ore", 2), batch=2, route="slow")
        slow.machine = "Slow"
        settings = {"Slow": {"ticksPerCraft": 10},
                    "Press": {"ticksPerCraft": 6, "simultaneousCrafts": 2}}
        self.assertIn("slow", optimise(quick, slow, amount=2, machines=settings)["crafts"])
        slow.output_amount = slow.inputs[0]["amount"] = 1
        slow.machine = "Slow"
        settings["Slow"]["ticksPerCraft"] = 5
        self.assertIn("quick", optimise(slow, quick, amount=2, machines=settings)["crafts"])

    def test_cancel_before_first_result(self):
        stop = Event()
        stop.set()
        self.assertIsNone(optimise(recipe("Target"), cancel=stop))

    def test_cancel_after_first_plan(self):
        class StopAfterFirst:
            calls = 0

            def is_set(self):
                self.calls += 1
                return self.calls > 2

        plan = optimise(recipe("Target", part("Ore", 5), route="first"),
                        recipe("Target", part("Ore"), route="second"), cancel=StopAfterFirst())
        self.assertTrue(plan["optimisation"]["cancelled"])
        self.assertEqual(plan["cost"], 5)
