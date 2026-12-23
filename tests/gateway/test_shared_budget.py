"""Public relay operations with simulated UTC time and no real listeners."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import io
from pathlib import Path
import tempfile
import threading
import unittest

from proxy_workbench.gateway.stats import CountedWriter, GatewayStats
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit, usage_after_edit
from tests.support.offline_guard import offline_network


MARCH = int(datetime(2028, 3, 1, tzinfo=timezone.utc).timestamp())


class SharedBudgetTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'held'
        self.now = MARCH - 1

    def clock(self):
        return self.now

    def test_slow_save_crosses_another_boundary_with_waiting_clients(self):
        for period, step in (('day', 86400), ('month', 31 * 86400)):
            with self.subTest(period=period):
                self.now = MARCH - 1
                saved = []

                def reserve(start):
                    saved.append(start)
                    self.path.write_text(str(start))
                    self.now = MARCH + step

                budget = TrafficBudget(10, period=period, clock=self.clock, reserve_period=reserve)
                self.now = MARCH
                barrier = threading.Barrier(4)

                async def client():
                    transfer = budget.attach()
                    sink = io.BytesIO()
                    try:
                        barrier.wait(timeout=5)
                        transfer.write(sink, b'123456789')
                    except TrafficLimit:
                        pass
                    finally:
                        transfer.close()
                    return sink.tell()

                with ThreadPoolExecutor(max_workers=4) as threads:
                    counts = list(threads.map(lambda _: asyncio.run(client()), range(4)))
                self.assertEqual(sorted(counts), [0, 0, 1, 9])
                self.assertEqual(saved, [MARCH, MARCH + step])
                self.assertEqual(self.path.read_text(), str(MARCH + step))
                self.assertEqual(budget.snapshot()['used_bytes'], sum(counts))

    def test_refused_save_and_clock_correction_do_not_replace_a_newer_hold(self):
        calls = []

        def reserve(start):
            calls.append(start)
            if len(calls) == 1:
                return False
            self.path.write_text(str(start))
            self.now -= 1

        budget = TrafficBudget(10, used_bytes=4, period='month', clock=self.clock, reserve_period=reserve)

        async def send():
            transfer = budget.attach()
            sink = io.BytesIO()
            try:
                self.now = MARCH
                for _ in range(3):
                    with self.assertRaises(TrafficLimit):
                        transfer.write(sink, b'1234')
                self.assertEqual(sink.tell(), 0)
                self.assertEqual(calls, [MARCH, MARCH])
                self.assertEqual(self.path.read_text(), str(MARCH))
                self.now = MARCH
                self.assertEqual(transfer.write(sink, b'1234'), 4)
                self.assertEqual((len(calls), budget.remaining_bytes), (2, 6))
            finally:
                transfer.close()

        asyncio.run(send())

    def test_status_only_and_calendar_edit_cannot_erase_usage_after_clock_rollback(self):
        for period, other in (('day', 'month'), ('month', 'day')):
            self.now = MARCH - 1
            budget = TrafficBudget(10, used_bytes=9, period=period, clock=self.clock)
            self.now = MARCH
            self.assertEqual(budget.snapshot()['remaining_bytes'], 10)
            self.now -= 1
            self.assertEqual(budget.remaining_bytes, 1)
            used, start = usage_after_edit(9, period, MARCH, other, self.now)
            self.now = MARCH
            recovered = TrafficBudget(10, used_bytes=used, period=other, period_start=start, clock=self.clock)
            self.assertEqual(recovered.remaining_bytes, 1)

    def test_a_charged_window_cannot_borrow_the_next_balance_during_rollback(self):
        async def send():
            budget = TrafficBudget(10, used_bytes=9, period='month', clock=self.clock)
            transfer = budget.attach()
            sink = io.BytesIO()
            try:
                self.now = MARCH
                self.assertEqual(transfer.write(sink, b'new'), 3)
                for self.now in (MARCH - 1, float('nan'), float('inf'), True):
                    with self.assertRaises(TrafficLimit):
                        transfer.write(sink, b'bad')
                self.now = MARCH + 1
                self.assertEqual(transfer.write(sink, b'ok'), 2)
                self.assertEqual(sink.getvalue(), b'newok')
                self.assertEqual(budget.remaining_bytes, 5)
            finally:
                transfer.close()

        asyncio.run(send())

    def test_wide_buffers_are_charged_by_byte_and_old_transfer_cannot_cancel_its_successor(self):
        async def send(payload):
            budget = TrafficBudget(5, period='day', clock=self.clock)
            sink = io.BytesIO()
            old = budget.attach()
            stats = GatewayStats()
            writer = CountedWriter(sink, stats.begin('tunnel'), 'bytes_down', old)
            with self.assertRaises(TrafficLimit):
                writer.write(payload)
            self.assertEqual(stats.snapshot()['total']['bytes_down'], 5)
            self.assertEqual(sink.getvalue(), bytes(range(5)))
            self.assertTrue(budget.exhausted)
            old.close()
            self.now = MARCH
            current = budget.attach()
            try:
                # The previous window queued a cancellation on this event loop.
                await asyncio.sleep(0)
                with self.assertRaises(TrafficLimit):
                    old.write(sink, b'bad')
                old.close()
                self.assertEqual(current.write(sink, b'new'), 3)
                self.assertEqual(budget.remaining_bytes, 2)
            finally:
                current.close()

        for payload in (memoryview(bytes(range(20))).cast('I'), memoryview(bytes(range(12))).cast('B', (3, 4))):
            self.now = MARCH - 1
            asyncio.run(send(payload))
