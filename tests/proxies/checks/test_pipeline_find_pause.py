"""Find-N summaries stay consistent across parallel replies and pause/resume."""
import asyncio
import unittest

from proxy_workbench.proxies.checks import pipeline as pl
from tests.proxies.checks import test_pipeline_support as support


class FindPauseTests(unittest.IsolatedAsyncioTestCase):
    async def test_parallel_exit_goal_preserves_each_run_summary(self):
        first, second, third, fourth, pending = pl.synthetic_endpoints(5)
        endpoints = (first, second, third, fourth, pending)
        calls, stops, goals = [], [], []
        pair_started = {first: asyncio.Event(), third: asyncio.Event()}

        async def basic(item, *, stage, limit):
            calls.append(item.endpoint)
            stops.append(engine.stopped())
            if item.endpoint in pair_started:
                await pair_started[item.endpoint].wait()
            elif item.endpoint == second:
                pair_started[first].set()
                engine.control.pause()
            elif item.endpoint == fourth:
                pair_started[third].set()
            # Both late replies share the first exit, including the reply
            # that arrives after the fourth endpoint satisfies the goal.
            exit_ip = '203.0.113.2' if item.endpoint == fourth else '203.0.113.1'
            return pl.StageOutcome(stage, True, requests=1, exit_ip=exit_ip)

        engine = pl.Pipeline(support.config(
            [pl.fixture_source('local', endpoints)], pl.Runners(basic=basic),
            find=pl.FindPolicy(2, 'exit'), budgets=pl.Budgets(max_inflight=2),
            on_want_reached=lambda: goals.append(engine.progress().met)))
        paused = await asyncio.wait_for(engine.run(), 2)
        self.assertEqual((paused.reason, paused.find.met, paused.counters.passed_endpoints), ('paused', 1, 2))
        earlier = paused.to_public()

        engine.control.resume()
        resumed = await asyncio.wait_for(engine.run(), 2)
        self.assertEqual((resumed.reason, resumed.find.met, resumed.counters.passed_endpoints),
                         ('want_reached', 2, 4))
        self.assertEqual(resumed.remaining, (pending,))
        reached = resumed.to_public()
        repeated = await asyncio.wait_for(engine.run(), 2)
        self.assertEqual((repeated.find.met, repeated.metrics.measured, repeated.counters.requests), (2, 0, 0))
        self.assertEqual(calls, list(endpoints[:-1]))
        self.assertEqual(goals, [2])
        self.assertEqual(stops, [(None, None, None)] * 4)
        self.assertEqual(engine.stopped(), ('want_reached',) * 3)
        self.assertEqual(paused.to_public(), earlier)
        self.assertEqual(resumed.to_public(), reached)

    async def test_late_goal_supersedes_pause_detail_together_with_reason(self):
        first, second, pending = pl.synthetic_endpoints(3)
        released = asyncio.Event()

        async def basic(item, *, stage, limit):
            if item.endpoint == first:
                await released.wait()
            else:
                engine.control.pause()
                released.set()
            return pl.StageOutcome(stage, True, requests=1)

        engine = pl.Pipeline(support.config(
            [pl.fixture_source('local', [first, second, pending])], pl.Runners(basic=basic),
            find=pl.FindPolicy(2, 'endpoint'), budgets=pl.Budgets(max_inflight=2)))
        result = await asyncio.wait_for(engine.run(), 2)
        self.assertEqual((result.reason, result.find.met, result.remaining), ('want_reached', 2, (pending,)))
        self.assertEqual(engine.stopped(), ('want_reached',) * 3)
