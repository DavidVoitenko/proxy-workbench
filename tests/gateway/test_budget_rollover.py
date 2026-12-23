"""Calendar boundaries in metered group listeners, with no sockets or database."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_ports
from proxy_workbench.gateway.stats import CountedWriter, GatewayStats
from proxy_workbench.base.traffic_budget import TrafficLimit
from tests.support.offline_guard import offline_network


MIDNIGHT = int(datetime(2028, 3, 1, tzinfo=timezone.utc).timestamp())


class Listener:
    def __init__(self, data, *, pool_factory, traffic_budget, **kwargs):
        self.gateway = SimpleNamespace(pool=pool_factory(), traffic_budget=traffic_budget)
        self.closed = False
        self.thread = SimpleNamespace(is_alive=lambda: not self.closed)

    def close(self):
        self.closed = True


class GroupRollover(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = MIDNIGHT - 1
        self.enterContext(patch.object(group_ports.gateway, 'Background', Listener))
        pool = SimpleNamespace(default_binding=None, route_policy=None, refresh=lambda: 1,
                               lock=threading.RLock(), available=lambda **_: [1], quarantined=0,
                               _quarantine_state='not_applicable', _quarantine_checked_at=None)
        self.enterContext(patch.object(group_ports.GroupPorts, '_pool', return_value=pool))
        self.enterContext(patch.object(group_ports.GroupPorts, '_pool_ids', return_value=[]))
        self.manager = self.open()

    def open(self):
        manager = group_ports.GroupPorts(self.home, clock=lambda: self.now)
        self.addCleanup(manager.close)
        return manager

    def start(self, period='day', port=9001):
        group = self.manager.action(dict(action='save', name='Test', port=port, limit_bytes=100,
                                         period=period))['groups'][-1]
        identifier = group['id']
        self.manager.action(dict(action='start', id=identifier))
        return identifier, self.manager._listeners[identifier].gateway.traffic_budget

    def recovered(self):
        return self.open().status()['groups'][0]['budget']

    @staticmethod
    async def send(budget, payload):
        transfer = budget.attach()
        try:
            return transfer.write(io.BytesIO(), payload)
        finally:
            transfer.close()

    def test_existing_tunnel_reserves_month_before_first_write_without_polling(self):
        identifier, budget = self.start('month')

        async def cross():
            transfer = budget.attach()
            self.addCleanup(transfer.close)
            stats = GatewayStats()
            exchange = stats.begin('tunnel')
            up = CountedWriter(io.BytesIO(), exchange, 'bytes_up', transfer)
            down = CountedWriter(io.BytesIO(), exchange, 'bytes_down', transfer)
            up.write(b'x' * 87)
            self.now = MIDNIGHT
            down.write(b'y' * 61)
            self.assertTrue(self.recovered()['exhausted'])
            with self.assertRaises(TrafficLimit):
                up.write(b'x' * 80)
            self.assertEqual((up.writer.tell(), down.writer.tell()), (87 + 39, 61))
            transfer.close()

        asyncio.run(cross())
        self.manager.action(dict(action='stop', id=identifier))
        self.assertEqual(self.recovered()['used_bytes'], 100)

    def test_polling_or_stopping_an_idle_port_does_not_spend_the_new_day(self):
        identifier, budget = self.start()
        asyncio.run(self.send(budget, b'previous'))
        self.now = MIDNIGHT
        self.assertEqual(self.manager.status()['groups'][0]['budget']['remaining_bytes'], 100)
        self.assertEqual(self.recovered()['remaining_bytes'], 100)
        self.manager.action(dict(action='stop', id=identifier))
        self.assertEqual(self.recovered()['remaining_bytes'], 100)

    def test_storage_failure_at_rollover_blocks_writes_until_reserved(self):
        identifier, budget = self.start()
        self.now = MIDNIGHT
        sink = io.BytesIO()

        async def fail():
            transfer = budget.attach()
            try:
                with self.assertRaises(TrafficLimit):
                    transfer.write(sink, b'lost')
            finally:
                transfer.close()

        with patch.object(group_ports.desktop, '_write_json', side_effect=OSError):
            asyncio.run(fail())
        self.assertEqual(sink.tell(), 0)
        self.assertEqual(self.recovered()['remaining_bytes'], 100)
        asyncio.run(self.send(budget, b'test'))
        self.assertTrue(self.recovered()['exhausted'])
        self.manager.action(dict(action='stop', id=identifier))
        self.assertEqual(self.recovered()['used_bytes'], 4)

    def test_edits_preserve_current_usage_but_do_not_revive_expired_usage(self):
        identifier, budget = self.start()
        asyncio.run(self.send(budget, b'x' * 70))
        self.manager.action(dict(action='stop', id=identifier))
        for period, limit in [('total', None), ('month', 40), ('day', 110)]:
            self.manager.action(dict(action='save', id=identifier, period=period, limit_bytes=limit))
        self.assertEqual(self.recovered()['remaining_bytes'], 40)
        self.now = MIDNIGHT
        self.manager.action(dict(action='save', id=identifier, period='total'))
        self.assertEqual(self.recovered()['remaining_bytes'], 110)

    def test_editing_a_crashed_session_cannot_shrink_or_enlarge_its_original_reservation(self):
        identifier, budget = self.start()
        asyncio.run(self.send(budget, b'x' * 70))
        recovered = self.open()
        for limit in (30, None, 130):
            recovered.action(dict(action='save', id=identifier, limit_bytes=limit))
        self.assertEqual(self.recovered()['remaining_bytes'], 30)
        self.now = MIDNIGHT
        self.assertEqual(self.recovered()['remaining_bytes'], 130)

    def test_failed_stop_keeps_reservation_and_can_be_retried(self):
        identifier, budget = self.start()
        asyncio.run(self.send(budget, b'x' * 37))
        self.manager.status()
        with patch.object(group_ports.desktop, '_write_json', side_effect=OSError):
            with self.assertRaisesRegex(group_ports.GroupPortError, 'storage_failed'):
                self.manager.action(dict(action='stop', id=identifier))
        self.assertTrue(self.recovered()['exhausted'])
        self.manager.action(dict(action='stop', id=identifier))
        self.assertEqual(self.recovered()['remaining_bytes'], 63)

    def test_failed_initial_reservation_does_not_open_or_block_the_listener(self):
        group = self.manager.action(dict(action='save', name='Test', port=9001, limit_bytes=100))['groups'][0]
        request = dict(action='start', id=group['id'])
        with patch.object(group_ports.desktop, '_write_json', side_effect=OSError), \
                patch.object(group_ports.gateway, 'Background') as start:
            with self.assertRaisesRegex(group_ports.GroupPortError, 'storage_failed'):
                self.manager.action(request)
            start.assert_not_called()
        self.assertEqual(self.recovered()['remaining_bytes'], 100)
        self.assertTrue(self.manager.action(request)['groups'][0]['running'])

    def test_restart_after_failed_stop_settles_the_previous_session_first(self):
        identifier, budget = self.start()
        asyncio.run(self.send(budget, b'x' * 37))
        with patch.object(group_ports.desktop, '_write_json', side_effect=OSError):
            with self.assertRaisesRegex(group_ports.GroupPortError, 'storage_failed'):
                self.manager.action(dict(action='stop', id=identifier))
        restarted = self.manager.action(dict(action='start', id=identifier))['groups'][0]
        self.assertEqual(restarted['budget']['remaining_bytes'], 63)
        self.assertIsNot(self.manager._listeners[identifier].gateway.traffic_budget, budget)

    def test_late_status_cannot_overwrite_a_newer_reservation(self):
        identifier, budget = self.start()
        asyncio.run(self.send(budget, b'before'))
        snapshot = budget.snapshot

        def cross_midnight():
            previous = snapshot()
            self.now = MIDNIGHT
            asyncio.run(self.send(budget, b'after'))
            return previous

        with patch.object(budget, 'snapshot', side_effect=cross_midnight):
            self.manager.status()
        self.assertTrue(self.recovered()['exhausted'])
        self.manager.action(dict(action='stop', id=identifier))
        self.assertEqual(self.recovered()['used_bytes'], len(b'after'))

    def test_clock_rollback_and_multiple_skipped_days_do_not_duplicate_spending(self):
        identifier, budget = self.start()
        self.now = MIDNIGHT + 3 * 86400
        asyncio.run(self.send(budget, b'x' * 45))
        self.now -= 86400
        asyncio.run(self.send(budget, b'x' * 35))
        self.manager.action(dict(action='stop', id=identifier))
        self.assertEqual(self.recovered()['remaining_bytes'], 20)
        self.now = MIDNIGHT + 4 * 86400
        self.assertEqual(self.recovered()['remaining_bytes'], 100)

    def test_parallel_connections_reserve_once_per_group_and_do_not_lose_other_groups(self):
        first, one = self.start()
        second, two = self.start('month', 9002)
        barrier = threading.Barrier(6)
        self.now = MIDNIGHT

        async def write(budget):
            transfer = budget.attach()
            sink = io.BytesIO()
            try:
                barrier.wait(timeout=5)
                for _ in range(40):
                    transfer.write(sink, b'x')
            except TrafficLimit:
                pass
            finally:
                transfer.close()
            return sink.tell()

        with patch.object(group_ports.desktop, '_write_json', wraps=group_ports.desktop._write_json) as save:
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(lambda value: asyncio.run(write(value)), [one, two] * 3))
            self.assertEqual(save.call_count, 2)
        self.assertEqual([sum(results[i::2]) for i in range(2)], [100, 100])
        saved = json.loads(self.manager.path.read_text())
        self.assertCountEqual(saved['reserved'], [first, second])
        self.assertEqual([row['period_start'] for row in saved['groups']], [MIDNIGHT, MIDNIGHT])
        self.assertTrue(all(row['budget']['exhausted'] for row in self.open().status()['groups']))
