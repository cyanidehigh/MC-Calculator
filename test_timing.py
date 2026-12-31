import unittest
from unittest.mock import patch
import random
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
    def test_periodic_supply_matches_individual_events(self):
        from collections import Counter
        for streams, batch, slots, duration in [
            ([([(-7, 5, 1, 100003)], 2, 0)], 9, 1, 5),
            ([([(-12, 1200, 1, 100001)], 2, 0)], 1, 1, 5),
            ([([(-3, 1, 1, 100001)], 4, 0), ([(-8, 5, 1, 15000)], 9, 0)], 16, 64, 20),
        ]:
            needed = sum(n * s * u for r, u, _ in streams for _, _, s, n in r)
            args = streams, needed, batch, slots, duration
            runs = app._periodic_supply(*args)
            self.assertLess(len(runs), 256)
            expected, actual = Counter(), Counter()
            for t, count in app._latest_starts(*args, None):
                expected[t] += count
            for back, count in app._requests(runs, 1, 0):
                actual[-back] += count
            self.assertEqual(expected, actual)

    def test_periodic_supply_rejects_conflicting_slots(self):
        streams = [([(-2, 8, 1, 100001)], 2, 0)]
        self.assertIsNone(app._periodic_supply(streams, 200002, 1, 1, 5))

    def test_parallel_shared_supplier(self):
        recipes = [recipe("Target", part("A"), part("B")),
                   recipe("A", part("Plate")), recipe("B", part("Plate", 2)),
                   recipe("Plate", part("Ore"), batch=4)]
        recipes[1].chance = 75
        plan = app.build_best_plan("Target", 100001, app.group_recipes(recipes))
        settings = lambda m: (3, 5)
        serial = app.schedule_plan(plan, settings)
        with patch.object(app, "worker_limit", return_value=2):
            self.assertEqual(app.schedule_plan(plan, settings, workers=2), serial)
            with patch.object(app, "ProcessPoolExecutor", side_effect=OSError):
                self.assertEqual(app.schedule_plan(plan, settings, workers=2), serial)

    def test_small_jobs_skip_pool(self):
        plan = app.build_best_plan("Target", 1, app.group_recipes([recipe("Target")]))
        with patch.object(app, "ProcessPoolExecutor", side_effect=AssertionError):
            app.schedule_plan(plan, lambda m: (1, 5), workers=4)

    def test_large_source_windows_match_individual_events(self):
        staggered = app._Parallel([(-2 - i, 20, 1, 1701) for i in range(17)])
        for incoming in [([([(-3, 1, 1, 12001)], 4, 0)]),
                         [(staggered, 1, 0), ([(-2, 1, 1, 2432)], 1, 0)]]:
            needed = sum(size * n * u for runs, u, _ in incoming for _, _, size, n in runs)
            for batch, slots in [(20, 1), (8, 1), (3, 17)]:
                args = incoming, needed, batch, slots, 5, None
                events = list(app._latest_starts(*args))
                self.assertEqual(app._source_window(*args), (events[-1][0], events[0][0] + 5))

    def test_compressed_lanes_match_individual_events(self):
        from collections import Counter
        for method, slots, volume, n in [(app._saturated, 17, 4, 12001),
                                          (app._continuous_runs, 17, 25000, 3),
                                          (app._busy_tail, 1, 2, 12001)]:
            args = [([(-2, 1, 1, n)], volume, 0)], n * volume, 1, slots, 20
            runs = method(*args) if method is app._saturated else method(*args, None)
            expected, actual = Counter(), Counter()
            for t, count in app._latest_starts(*args, None):
                expected[t] += count
            for back, count in app._requests(runs, 1, 0):
                actual[-back] += count
            self.assertEqual(expected, actual)

    def test_intermediate_chance_shared_batches(self):
        drop = recipe("Drop", part("Ore"), part("Tool", consumed=False), batch=3)
        drop.chance = 25
        result = schedule([drop, recipe("Target", part("Drop"))], [10, 1], 4)
        self.assertEqual(result["total_ticks"], 81)
        self.assertEqual(next(r["crafts"] for r in result["rows"] if r["item"] == "Drop"), 8)
        drop.chance = 60
        self.assertEqual(schedule([drop, recipe("Target", part("Drop"))], [10, 1], 4)["total_ticks"], 41)

    def test_chance_route_cost(self):
        drop = recipe("Drop", part("Ore"), route="rare")
        drop.chance = 12.5
        fixed = recipe("Drop", part("Ore", 5), route="fixed")
        group = app.group_recipes([drop, fixed])
        self.assertEqual(app.build_best_plan("Drop", 1, group)["cost"], 5)
        self.assertEqual(app.build_best_plan("Drop", 1, group, preferred_routes={"drop": "rare"})["cost"], 8)

    def test_compressed_runs_match_event_scheduler(self):
        rng = random.Random(72)
        def expand(runs):
            return [start - i * gap for start, gap, size, length in runs
                    for i in range(length) for _ in range(size)]

        for _ in range(300):
            slots, duration = rng.randint(1, 8), rng.randint(1, 15)
            batch = rng.randint(1, 4)
            used = rng.choice([1, batch, batch * slots, batch * slots * 2])
            repeats = rng.randint(4, 50)
            incoming = [([(-10, rng.randint(1, 8), 1, repeats)], used, 0)]
            extra = rng.randint(0, 10)
            if extra:
                incoming.append(([(-1, rng.randint(1, 6), 1, extra)], 2, 0))
            args = (incoming, repeats * used + extra * 2, batch, slots, duration, None)
            reference = [t for t, count in app._latest_starts(*args) for _ in range(count)]
            self.assertEqual(expand(app._supply_runs(*args)), reference, args)

    def test_fractional_units_and_ticks(self):
        recipes = [recipe("Oil", batch=0.125, unit="B"),
                   recipe("Target", part("Oil", 62.5, "mB"))]
        self.assertEqual(schedule(recipes, [2.5, 0.25], 4)["total_ticks"], 5.5)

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
