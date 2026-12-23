"""Only the private GUI sees active destinations. No listener is opened here."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_ports
from tests.support.gateway_support import export_row
from tests.support.offline_guard import offline_network


RAW = 'a' * 32
HOST = 'private-destination.invalid'


class Background:
    """Every listener deliberately reuses the same internal identifier."""

    def __init__(self, data, *, pool_factory, traffic_budget, **kwargs):
        self.gateway = SimpleNamespace(pool=pool_factory(), traffic_budget=traffic_budget)
        self.running = True
        self.thread = SimpleNamespace(is_alive=lambda: self.running)
        self.rows = [dict(id=RAW, transport='http', host=HOST, port=443,
                          duration_ms=13, bytes_up=42, bytes_down=15, internal='not-for-the-view')]
        self.closed_ids = []

    def live_connections(self):
        return list(self.rows)

    def close_connection(self, identifier):
        self.closed_ids.append(identifier)
        if self.rows and self.rows[0]['id'] == identifier:
            self.rows.clear()
            return True
        return False

    def close(self):
        self.running = False


class GroupConnections(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(group_ports.gateway, 'Background', Background))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        exports = home / 'exports'
        exports.mkdir()
        (exports / 'ranked.json').write_text(json.dumps([export_row('http://192.0.2.1:8000')]))
        (exports / 'status.json').write_text('{}')
        self.groups = group_ports.GroupPorts(home)
        self.addCleanup(self.groups.close)
        self.first = self.create('First', 8901)
        self.second = self.create('Second', 8902)
        self.action(self.first, 'start')

    def create(self, name, port):
        return self.groups.action(dict(action='save', name=name, port=port, limit_bytes=4096))['groups'][-1]['id']

    def action(self, identifier, action):
        return self.groups.action(dict(action=action, id=identifier))

    def handle(self, identifier):
        row, = self.groups.live_connections(identifier)
        return row['id']

    def test_menu_and_private_snapshot_are_read_only_and_separate_from_status(self):
        before = self.groups.path.read_bytes()
        with patch.object(group_ports._GroupPool, 'refresh', side_effect=AssertionError('refresh')), \
                patch.object(self.groups, '_checkpoint', side_effect=AssertionError('checkpoint')):
            self.assertEqual(self.groups.active_groups(), [dict(id=self.first, name='First', port=8901)])
            self.assertEqual(self.groups.live_connections(self.second), [])
            row, = self.groups.live_connections(self.first)
            token = row['id']
            self.assertRegex(token, r'^[0-9a-f]{32}$')
            self.assertNotEqual(token, RAW)
            self.assertEqual(row, dict(id=token, transport='http', host=HOST, port=443,
                                       duration_ms=13, bytes_up=42, bytes_down=15))
            self.assertEqual(self.handle(self.first), token)
        self.assertEqual(self.groups.path.read_bytes(), before)
        public = json.dumps(self.groups.status()) + self.groups.path.read_text()
        for value in (HOST, RAW, token):
            self.assertNotIn(value, public)

    def test_cross_group_guesses_and_replays_never_reach_the_other_listener(self):
        self.action(self.second, 'start')
        first, second = self.handle(self.first), self.handle(self.second)
        self.assertNotEqual(first, second)
        for key in (None, '', [], self.second, 'b' * 16):
            self.assertFalse(self.groups.close_connection(key, first))
        for value in (RAW, second, first + '\n', None, [], 42):
            self.assertFalse(self.groups.close_connection(self.first, value))
        self.assertTrue(self.groups.close_connection(self.first, first))
        self.assertFalse(self.groups.close_connection(self.first, first))
        self.assertEqual(self.groups._listeners[self.first].closed_ids, [RAW])
        self.assertEqual(self.groups._listeners[self.second].closed_ids, [])
        self.assertTrue(self.groups.close_connection(self.second, second))

    def test_stop_restart_delete_and_closed_manager_invalidate_old_handles(self):
        old = self.handle(self.first)
        self.action(self.first, 'stop')
        self.assertEqual(self.groups.active_groups(), [])
        self.assertFalse(self.groups.close_connection(self.first, old))
        self.action(self.first, 'start')
        fresh = self.handle(self.first)
        self.assertNotEqual(fresh, old)
        self.assertFalse(self.groups.close_connection(self.first, old))
        self.assertEqual(self.groups._listeners[self.first].closed_ids, [])
        self.action(self.first, 'stop')
        self.action(self.first, 'delete')
        other = self.create('Same port', 8901)
        self.action(other, 'start')
        current = self.handle(other)
        self.assertEqual(self.groups.live_connections(self.first), [])
        self.assertFalse(self.groups.close_connection(self.first, fresh))
        self.assertFalse(self.groups.close_connection(other, fresh))
        self.groups.close()
        self.assertEqual(self.groups.active_groups(), [])
        self.assertEqual(self.groups.live_connections(other), [])
        self.assertFalse(self.groups.close_connection(other, current))

    def test_late_snapshot_cannot_replace_the_new_listener_view(self):
        listener = self.groups._listeners[self.first]
        entered, release = threading.Event(), threading.Event()

        def wait():
            entered.set()
            release.wait(5)
            return list(listener.rows)

        with patch.object(listener, 'live_connections', wait), ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(self.groups.live_connections, self.first)
            try:
                self.assertTrue(entered.wait(2))
                self.action(self.first, 'stop')
                self.action(self.first, 'start')
                current = self.handle(self.first)
            finally:
                release.set()
            self.assertEqual(result.result(timeout=2), [])
        self.assertTrue(self.groups.close_connection(self.first, current))

    def test_disappearance_timeout_and_dead_listener_fail_closed(self):
        listener = self.groups._listeners[self.first]
        token = self.handle(self.first)
        row = listener.rows.pop()
        self.assertEqual(self.groups.live_connections(self.first), [])
        listener.rows.append(row)
        fresh = self.handle(self.first)
        self.assertNotEqual(token, fresh)
        self.assertFalse(self.groups.close_connection(self.first, token))
        with patch.object(listener, 'close_connection', side_effect=TimeoutError(HOST)):
            with self.assertRaises(TimeoutError) as caught:
                self.groups.close_connection(self.first, fresh)
            self.assertNotIn(HOST, str(caught.exception))
        self.assertFalse(self.groups.close_connection(self.first, fresh))
        with patch.object(listener, 'live_connections', side_effect=TimeoutError(HOST)):
            with self.assertRaises(TimeoutError) as caught:
                self.groups.live_connections(self.first)
            self.assertNotIn(HOST, str(caught.exception))
        token = self.handle(self.first)
        listener.running = False
        self.assertFalse(self.groups.close_connection(self.first, token))
        self.assertEqual(self.groups.active_groups(), [])
        self.assertEqual(self.groups.live_connections(self.first), [])
