"""Calendar accounting through real group listeners with a synthetic loopback upstream."""
import asyncio
from datetime import datetime, timezone
import json
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_metrics, group_ports
from tests.gateway import test_group_ports as ports


MARCH = int(datetime(2028, 3, 1, tzinfo=timezone.utc).timestamp())
DAY = 86400
CAP = 10_000


class GroupBudgetRestart(unittest.TestCase):
    upstream = ports.GroupPortTests.upstream
    publish = ports.GroupPortTests.publish
    request = ports.GroupPortTests.request
    save = ports.GroupPortTests.save
    action = ports.GroupPortTests.action

    def setUp(self):
        self.now = MARCH - 1
        ports.GroupPortTests.setUp(self)
        self.addCleanup(self.guard.collect_children)
        self.publish([ports.row(self.upstream(b'synthetic reply'))])

    def open(self):
        manager = group_ports.GroupPorts(self.home, clock=lambda: self.now)
        self.addCleanup(manager.close)
        return manager

    def restart(self):
        self.manager.close()
        self.manager = self.open()

    def budget(self):
        return self.manager.status()['groups'][0]['budget']

    def spend(self, group):
        self.assertTrue(self.request(group['port']).endswith(b'synthetic reply'))

    def blocked(self, group):
        self.assertEqual(self.budget()['remaining_bytes'], 0)
        with self.assertRaisesRegex(group_ports.GroupPortError, 'budget_exhausted'):
            self.action(group, 'start')
        self.assertFalse(self.manager._listeners)

    def start_group(self, period):
        # Keep the port bound across save and the first budget checkpoint.
        # Another shard could otherwise claim it before the gateway binds.
        listen = asyncio.start_server
        with socket.socket() as reserved:
            reserved.bind(('127.0.0.1', 0))
            address = reserved.getsockname()
            group = self.save(port=address[1], limit_bytes=CAP, period=period)

            async def accept(handler, host, port, **options):
                self.assertEqual((host, port), address)
                # Match asyncio's Unix default for immediate restarts.
                if sys.platform != 'win32':
                    reserved.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                return await listen(handler, sock=reserved.dup(), **options)

            with patch.object(asyncio, 'start_server', accept):
                self.action(group, 'start')
        return group

    def rollover(self, period):
        group = self.start_group(period)
        self.spend(group)
        self.now = MARCH
        self.spend(group)
        self.action(group, 'stop')
        return group

    def test_daily_restart_rollback_and_metrics_preserve_the_exact_new_balance(self):
        group = self.rollover('day')
        charged = self.budget()['used_bytes']
        self.assertTrue(0 < charged < CAP)
        self.now -= 1
        self.restart()
        self.blocked(group)
        metrics = group_metrics.sample(self.home, now=self.now)
        reading = metrics['groups'][group_metrics.pseudonym(group['id'])]
        self.assertEqual((reading['remaining_bytes'], reading['used_bytes']), (0, charged))
        self.assertNotIn(group['id'], json.dumps(metrics))
        self.assertNotIn('127.0.0.1', self.manager.path.read_text())
        self.now = MARCH
        self.assertEqual(self.budget()['remaining_bytes'], CAP - charged)
        self.action(group, 'start')
        self.now -= 1
        self.assertIn(b'429 Too Many Requests', self.request(group['port']))
        self.now = MARCH
        self.spend(group)
        self.restart()
        self.assertEqual(self.budget()['used_bytes'], 2 * charged)

    def test_monthly_rollback_cannot_reset_through_manual_edits(self):
        group = self.rollover('month')
        charged = self.budget()['used_bytes']
        self.now -= 1
        self.restart()
        for period, limit in [('total', None), ('day', CAP + 100), ('month', CAP + 200)]:
            self.manager.action(dict(action='save', id=group['id'], period=period, limit_bytes=limit))
            self.restart()
            if limit is not None:
                self.blocked(group)
        self.now = MARCH
        self.assertEqual(self.budget()['remaining_bytes'], CAP + 200 - charged)
        self.now += 31 * DAY
        self.assertEqual(self.budget()['remaining_bytes'], CAP + 200)

    def test_stopping_an_idle_listener_after_midnight_does_not_forget_yesterday(self):
        group = self.start_group('day')
        self.spend(group)
        charged = self.budget()['used_bytes']
        self.now = MARCH
        self.assertEqual(self.budget()['remaining_bytes'], CAP)
        self.action(group, 'stop')
        self.restart()
        self.assertEqual(self.budget()['remaining_bytes'], CAP)
        self.now -= 1
        self.assertEqual(self.budget()['remaining_bytes'], CAP - charged)
        self.now = MARCH
        self.action(group, 'start')
        self.now -= 1
        self.assertIn(b'429 Too Many Requests', self.request(group['port']))
        self.restart()
        self.blocked(group)

    def test_interrupted_listener_reserves_both_windows_before_forwarding(self):
        group = self.save(limit_bytes=CAP, period='month')
        self.manager.close()
        # The child inherits offline_network via the offline sitecustomize.
        # Exit before any manager status or shutdown checkpoint.
        child = """
import os, sys
from proxy_workbench.gateway.group_ports import GroupPorts
from tests.gateway.test_group_ports import GroupPortTests
home, key, port, boundary = sys.argv[1:]
now = int(boundary) - 1
manager = GroupPorts(home, clock=lambda: now)
manager.action(dict(action='start', id=key))
for now in (now, now + 1):
    if not GroupPortTests.request(None, int(port)).endswith(b'synthetic reply'):
        raise RuntimeError('fixture relay failed')
os._exit(19)
"""
        result = subprocess.run([sys.executable, '-c', child, str(self.home), group['id'], str(group['port']),
                                 str(MARCH)], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 19, result.stderr)
        self.manager = self.open()
        self.blocked(group)
        self.now = MARCH
        self.assertTrue(self.budget()['unconfirmed'])
        self.blocked(group)
        self.manager.action(dict(action='save', id=group['id'], limit_bytes=CAP + 100))
        self.assertEqual(self.budget()['remaining_bytes'], 100)
        self.now -= 1
        self.restart()
        self.blocked(group)
        self.now = MARCH
        self.assertEqual(self.budget()['remaining_bytes'], 100)

    def test_legacy_config_and_an_expired_reservation_on_edit(self):
        group = self.save(limit_bytes=CAP, period='day')
        doc = json.loads(self.manager.path.read_bytes())
        doc['groups'][0].update(period_start=MARCH - DAY, used_bytes=100)
        doc['reserved'] = [group['id']]
        self.manager.path.write_text(json.dumps(doc))
        self.restart()
        self.blocked(group)
        self.now = MARCH
        self.manager.action(dict(action='save', id=group['id'], limit_bytes=CAP + 1))
        self.assertEqual(self.budget()['remaining_bytes'], CAP + 1)
        self.restart()
        self.now -= 1
        self.blocked(group)

    def test_corrupt_boundaries_are_never_overwritten_or_exposed_to_the_listener(self):
        group = self.rollover('day')
        path = self.manager.path
        doc = json.loads(path.read_bytes())
        for marker in (True, None, -1, 1.5, 'private', MARCH + 1, MARCH + DAY, 10**21):
            with self.subTest(marker=marker):
                doc['groups'][0]['spent_until'] = marker
                path.write_text(json.dumps(doc))
                before = path.read_bytes()
                self.restart()
                with patch.object(group_ports.gateway, 'Background') as start:
                    with self.assertRaisesRegex(group_ports.GroupPortError, 'invalid_config'):
                        self.action(group, 'start')
                    start.assert_not_called()
                self.assertEqual(group_metrics.sample(self.home, now=self.now)['snapshot'], 'corrupt')
                self.assertEqual(path.read_bytes(), before)

    def test_failed_settlement_preserves_both_reservations_until_retry(self):
        group = self.start_group('day')
        self.spend(group)
        self.now = MARCH
        self.spend(group)
        with patch.object(group_ports.desktop, '_write_json', side_effect=OSError):
            with self.assertRaisesRegex(group_ports.GroupPortError, 'storage_failed'):
                self.action(group, 'stop')
        observer = self.open()
        self.assertTrue(observer.status()['groups'][0]['budget']['unconfirmed'])
        self.now -= 1
        self.assertEqual(observer.status()['groups'][0]['budget']['remaining_bytes'], 0)
        self.action(group, 'stop')
        self.restart()
        self.blocked(group)
        self.now = MARCH
        self.assertTrue(0 < self.budget()['remaining_bytes'] < CAP)
