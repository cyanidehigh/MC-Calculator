import unittest
from itertools import product

import desktop_app as app
from test_surplus import part, recipe


def schedule(recipes, times, amount=1, slots=None):
    machines = {}
    for r, ticks in zip(recipes, times):
        r.machine = r.id
        machines[r.id] = {"ticksPerCraft": ticks, "simultaneousCrafts": (slots or {}).get(r.id, 1)}
    return app.build_best_plan("Target", amount, app.group_recipes(recipes), machines=machines)["schedule"]


def earliest_shared_finish(times, slots, batch, needs):
    # Independent tick-by-tick oracle: try every legal allocation of a
    # shared producer's output to two consumers, including idle slots.
    total = ((sum(needs) + batch - 1) // batch, *needs)
    states = {(total, ((), (), ()), 0)}
    tick = 0
    while states:
        following = set()
        for remaining, busy, stock in states:
            if not any(remaining) and not any(busy):
                return tick
            choices = [range(min(left, cap - len(active)) + 1)
                       for left, cap, active in zip(remaining, slots, busy)]
            for counts in product(*choices):
                if sum(counts[1:]) > stock or not (any(counts) or any(busy)):
                    continue
                running = [active + (time,) * count for active, time, count in zip(busy, times, counts)]
                after = tuple(tuple(t - 1 for t in jobs if t > 1) for jobs in running)
                left = tuple(x - y for x, y in zip(remaining, counts))
                available = stock - sum(counts[1:]) + running[0].count(1) * batch
                following.add((left, after, available))
        states = following
        tick += 1


class TimingTests(unittest.TestCase):
    def test_pipeline(self):
        recipes = [recipe("Ingot"), recipe("Plate", part("Ingot")), recipe("Target", part("Plate"))]
        for count in (1, 100, 10**9):
            result = schedule(recipes, [100, 60, 40], count)
            self.assertEqual(result["total_ticks"], count * 100 + 100)

    def test_shared_supply_against_forward_simulator(self):
        for times, slots, batch in product(((2, 1, 3), (1, 3, 2), (3, 2, 1)),
                                            ((1, 1, 1), (2, 1, 2), (1, 2, 1)), (1, 2)):
            recipes = [recipe("Bar", batch=batch), recipe("A", part("Bar")),
                       recipe("B", part("Bar")), recipe("Target", part("A", 2), part("B", 2))]
            result = schedule(recipes, [*times, 1], slots=dict(zip(("Bar", "A", "B"), slots)))
            expected = earliest_shared_finish(times, slots, batch, (2, 2)) + 1
            self.assertEqual(result["total_ticks"], expected, (times, slots, batch))

    def test_reusable_and_fluid(self):
        recipes = [recipe("Mould"), recipe("Water", batch=0.5, unit="B"),
                   recipe("Target", part("Mould", consumed=False), part("Water", 250, "mB"))]
        result = schedule(recipes, [7, 5, 2], 4, {"Target": 2})
        self.assertEqual(result["total_ticks"], 12)

    def test_wait_for_all_inputs(self):
        recipes = [recipe("A"), recipe("B"), recipe("Target", part("A", 2), part("B"))]
        self.assertEqual(schedule(recipes, [5, 12, 3], 2)["total_ticks"], 27)

    def test_pipeline_breaks_route_tie(self):
        recipes = [recipe("Target", part("A"), route="slow"),
                   recipe("Target", part("B"), route="fast"), recipe("A"), recipe("B")]
        result = schedule(recipes, [1, 6, 10, 6], 10)
        self.assertEqual(result["total_ticks"], 66)
        self.assertIn("fast", [r["machine"] for r in result["rows"]])

    def test_unknown_time_is_not_instant(self):
        result = schedule([recipe("A"), recipe("Target", part("A"))], [0, 10])
        self.assertEqual(result["unknown"], ["A"])
        self.assertTrue(all(row["unknown"] for row in result["rows"]))
