"""Priority items share the bounded pipeline queue and its pause/resume ledger."""
import asyncio
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import pipeline as pl
from tests.proxies.checks import test_pipeline_support as support


FIRST, FRESH, LAST, EXTRA = [f'http://{name}.invalid:8080' for name in ('top', 'fresh', 'old', 'extra')]
# Supply the reverse of the desired order. The decayed weights at time 1000
# are 0.05 for LAST, about 0.37 for FRESH and 0.5 for FIRST.
FRESH_PRIOR = pl.PriorItem(FRESH, checked_at=990, value=.4)
PRIORS = (pl.PriorItem(LAST, checked_at=800, value=.2),
          FRESH_PRIOR,
          pl.PriorItem(FIRST, checked_at=900, value=1))


class PriorQueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.calls = []
        self.reads = []

    def pipeline(self, *, capacity, want=0, entries=PRIORS, source=(FRESH, EXTRA, FIRST, LAST), on_result=None):
        async def measure(item, *, stage, limit):
            self.calls.append(item.endpoint)
            return pl.StageOutcome(stage, True, requests=1)

        clock = support.FakeClock(start=1000)
        priors = pl.PriorIndex(entries, now=clock.time(), max_age_s=30, halflife_s=100)
        cfg = support.config(
            [support.chunk_source('fixture', source, calls=self.reads)], pl.Runners(basic=measure),
            normalize=lambda token: token, priors=priors, find=pl.FindPolicy(want, 'endpoint'),
            budgets=pl.Budgets(max_inflight=1, max_queue_items=capacity, max_results_pending=1),
            on_result=on_result)
        return pl.Pipeline(cfg, clock=clock)

    async def test_stream_drains_more_priors_than_slots_before_the_ordinary_source(self):
        engine = self.pipeline(capacity=1)

        async def drain():
            return [item async for item in engine.stream()]

        results = await asyncio.wait_for(drain(), timeout=2)
        self.assertEqual([item.endpoint for item in results], [FIRST, FRESH, LAST, EXTRA])
        self.assertEqual([item.endpoint for item in results if item.carried], [FRESH])
        self.assertEqual(self.calls, [FIRST, LAST, EXTRA])
        summary = engine.last_result
        self.assertEqual((summary.state, summary.remaining), ('complete', ()))
        self.assertEqual((summary.counters.duplicates, summary.counters.requests), (3, 3))
        self.assertLessEqual(summary.metrics.queue_high_water, 1)

    async def test_carried_prior_is_finished_even_without_a_probe(self):
        engine = self.pipeline(capacity=4, entries=[FRESH_PRIOR], source=[FRESH])
        result = await asyncio.wait_for(engine.run(), timeout=2)
        self.assertEqual(self.calls, [])
        self.assertEqual((result.counters.carried, result.counters.requests), (1, 0))
        self.assertEqual(result.remaining, ())
        self.assertEqual(engine.ledger.finished, {FRESH})
        self.assertEqual(result.reason, 'items_exhausted')

    async def test_resume_neither_remeasures_nor_recounts_finished_priors(self):
        for capacity in (8, 1):
            with self.subTest(capacity=capacity):
                self.calls.clear()
                await self.check_resume(capacity)

    async def check_resume(self, capacity):
        delivered = []

        def pause_after_two(item):
            delivered.append(item.endpoint)
            if len(delivered) == 2:
                engine.control.pause()

        engine = self.pipeline(capacity=capacity, want=10, on_result=pause_after_two)
        paused = await asyncio.wait_for(engine.run(), timeout=2)
        self.assertEqual((paused.state, paused.find.met), ('paused', 2))
        self.assertEqual(delivered, [FIRST, FRESH])
        engine.control.resume()
        resumed = await asyncio.wait_for(engine.run(), timeout=2)
        self.assertEqual(self.calls, [FIRST, LAST, EXTRA])
        self.assertEqual(delivered, [FIRST, FRESH, LAST, EXTRA])
        self.assertEqual((resumed.find.met, resumed.counters.carried), (4, 1))
        self.assertEqual((resumed.state, resumed.remaining), ('complete', ()))

    async def test_first_prior_meets_goal_without_opening_the_source(self):
        engine = self.pipeline(capacity=1, want=1)
        result = await asyncio.wait_for(engine.run(), timeout=2)
        self.assertEqual((result.reason, result.find.met), ('want_reached', 1))
        self.assertEqual(self.calls, [FIRST])
        self.assertEqual(self.reads, [])
        self.assertNotIn(FIRST, result.remaining)
