"""One fixed listener ceiling on top of a calendar and an access budget."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import io
import threading
import unittest

from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit


class SessionCeiling(unittest.TestCase):
    def test_calendar_reset_keeps_device_and_account_counters_across_loops(self):
        now = 86400 - 1
        reserved = []
        budget = TrafficBudget(100, period='day', used_bytes=20, clock=lambda: now,
                               reserve_period=reserved.append, total_budget=TrafficBudget(240, used_bytes=10))
        budget.pin_session_limit(130)
        barrier = threading.Barrier(4)

        async def write():
            stream = io.BytesIO()
            transfer = budget.attach()
            try:
                barrier.wait(timeout=5)
                try:
                    transfer.write(stream, b'x' * 40)
                except TrafficLimit:
                    pass
                return stream.tell()
            finally:
                transfer.close()

        with ThreadPoolExecutor(max_workers=4) as threads:
            for now, expected in ((86399, 80), (86400, 50), (172800, 0)):
                self.assertEqual(sum(threads.map(lambda _: asyncio.run(write()), range(4))), expected)
        self.assertEqual(reserved, [86400])
        self.assertEqual(budget.checkpoint()['used_bytes'], 50)
        self.assertEqual(budget.snapshot(period_only=True)['remaining_bytes'], 100)
        self.assertEqual(budget.total_snapshot()['remaining_bytes'], 100)
        self.assertEqual(budget.session_snapshot()['used_bytes'], 130)
        self.assertTrue(budget.snapshot()['exhausted'])
        self.assertTrue(budget.exhausted)
        with self.assertRaises(ValueError):
            budget.pin_session_limit(200)

    def test_invalid_or_late_session_ceiling_and_failed_write_never_add_bytes(self):
        budget = TrafficBudget(1000, total_budget=TrafficBudget(3))
        for bad in (True, False, None, -1, 1.5, '1'):
            with self.assertRaises(ValueError):
                budget.pin_session_limit(bad)
        self.assertIsNone(budget.session_snapshot())
        budget.pin_session_limit(10)

        async def write():
            transfer = budget.attach()
            try:
                sink = io.BytesIO()
                sink.close()
                with self.assertRaises(ValueError):
                    transfer.write(sink, b'failed')
                self.assertEqual(budget.session_snapshot()['remaining_bytes'], 10)
                self.assertEqual(transfer.write(io.BytesIO(), b'abcdef'), 3)
            finally:
                transfer.close()

        asyncio.run(write())
        self.assertTrue(budget.total_snapshot()['exhausted'])
        self.assertEqual(budget.session_snapshot()['remaining_bytes'], 7)
        self.assertEqual(budget.checkpoint()['used_bytes'], 3)
