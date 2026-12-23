"""Delay setup and overlap requests with no sockets or external addresses."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import pipeline, engine
from tests.support.offline_guard import offline_network


TARGET = dict(method='GET', url='https://service.invalid/ok', statuses=[200],
              contains='ok', headers={}, sha256=None)
CONFIG = dict(timeout=4, max_bytes=1024, anonymity=dict(judge_url='https://judge.invalid/test'))


class DispatchTiming(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.ready = asyncio.Event()
        self.release = asyncio.Event()
        self.arrived = asyncio.Event()
        self.finish = asyncio.Event()
        self.starts = []
        self.prepared = []
        self.closed = []
        self.rate = engine.Rate(20, targets=[TARGET])
        self.enterContext(patch.object(engine, 'proxy_client', self.client))

    @asynccontextmanager
    async def client(self, name, config):
        self.prepared.append(name)
        try:
            if name == 'slow':
                self.ready.set()
                await self.release.wait()

            async def handle(request):
                self.starts.append((name, time.perf_counter()))
                self.arrived.set()
                if name == 'held':
                    await self.finish.wait()
                return httpx.Response(200, content=b'ok')

            async with httpx.AsyncClient(transport=httpx.MockTransport(handle),trust_env=False) as local:
                if name.startswith('hook'):
                    async def prepare(request):
                        self.ready.set()
                        await self.release.wait()
                    local.event_hooks['request'].append(prepare)
                yield local
        finally:
            self.closed.append(name)

    async def call(self, name, judge=False):
        if judge:
            return await engine.judge_proxy(name,CONFIG,self.rate,set())
        return await engine.request_once(name,TARGET,CONFIG,self.rate)

    async def test_setup_stall_cannot_spend_the_interval_or_block_peers(self):
        for judge in (False, True):
            with self.subTest(judge=judge):
                self.set_events()
                slow = asyncio.create_task(self.call('slow', judge))
                try:
                    async with asyncio.timeout(5):
                        await self.ready.wait()
                        first = await self.call('peer')
                        self.assertTrue(first['ok'])
                        self.release.set()
                        await slow
                        self.assertEqual([name for name, _ in self.starts], ['peer','slow'])
                        self.assertGreaterEqual(self.starts[1][1]-self.starts[0][1], .045, self.starts)
                finally:
                    self.release.set()
                    if not slow.done():
                        slow.cancel()
                    await asyncio.gather(slow, return_exceptions=True)

    def set_events(self):
        self.ready.clear()
        self.release.clear()
        self.starts.clear()

    async def test_cancellation_and_stop_before_dispatch_leave_the_budget_available(self):
        for action in ('cancel','cooldown','goal'):
            with self.subTest(action=action):
                self.set_events()
                self.rate = engine.Rate(20, targets=[TARGET])
                gate = pipeline.ResourceGate(pipeline.Budgets(max_bytes=8,max_requests=1),pipeline.SystemClock())
                slot = await gate.acquire(requests=1)
                budget = pipeline.RequestBudget(gate,slot)
                budget.before_request = self.rate.check
                with budget, self.subTest(stage='setup'):
                    async with asyncio.timeout(5):
                        task = asyncio.create_task(self.call('slow'))
                        await self.ready.wait()
                        if action == 'cancel':
                            task.cancel()
                        elif action == 'cooldown':
                            with self.assertRaises(engine.MeasurementDeferred):
                                self.rate.defer(TARGET,429,{'Retry-After':'60'})
                        else:
                            self.rate.want_reached()
                        self.release.set()
                        with self.assertRaises(asyncio.CancelledError if action == 'cancel' else engine.MeasurementDeferred):
                            await task
                        self.assertEqual(self.starts, [])
                        self.assertEqual((budget.requests, budget.bytes), (0,0))
                        self.assertEqual(gate.remaining_bytes(),8)
                await gate.release(replace(slot, requests=0))
                self.assertEqual((gate.snapshot().requests,gate.snapshot().inflight),(0,0))
        self.assertCountEqual(self.prepared,self.closed)

    async def test_async_request_setup_cannot_bunch_dispatches(self):
        async with asyncio.timeout(5):
            delayed = asyncio.create_task(self.call('hook'))
            try:
                await self.ready.wait()
                self.assertTrue((await self.call('peer'))['ok'])
            finally:
                self.release.set()
                await delayed
        self.assertEqual([name for name, _ in self.starts], ['peer','hook'])
        self.assertGreaterEqual(self.starts[1][1]-self.starts[0][1],.045,self.starts)

    async def test_cooldown_during_a_request_hook_cannot_charge_the_last_request(self):
        gate = pipeline.ResourceGate(pipeline.Budgets(max_bytes=8,max_requests=1),pipeline.SystemClock())
        slot = await gate.acquire(requests=1)
        budget = pipeline.RequestBudget(gate,slot)
        budget.before_request = self.rate.check
        with budget:
            async with asyncio.timeout(5):
                delayed = asyncio.create_task(self.call('hook'))
                await self.ready.wait()
                with self.assertRaises(engine.MeasurementDeferred):
                    self.rate.defer(TARGET,429,{'Retry-After':'60'})
                self.release.set()
                with self.assertRaises(engine.MeasurementDeferred):
                    await delayed
                self.assertEqual(self.starts, [])
                self.assertEqual((budget.requests, budget.bytes), (0,0))
                self.assertIsNotNone(budget.exhausted)
        await gate.release(replace(slot, requests=0))
        self.assertEqual((gate.snapshot().requests,gate.snapshot().inflight),(0,0))

    async def test_response_wait_is_not_part_of_the_start_lock(self):
        async with asyncio.timeout(5):
            first = asyncio.create_task(self.call('held'))
            try:
                await self.arrived.wait()
                self.assertTrue((await self.call('peer'))['ok'])
                self.assertFalse(first.done())
                self.assertGreaterEqual(self.starts[1][1]-self.starts[0][1],.045)
            finally:
                self.finish.set()
                await first
