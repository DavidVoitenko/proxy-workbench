"""Private checks to recorded provider decisions. No relay leaves loopback."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.vpn import pool_update as vpn_pool_update
from proxy_workbench.vpn.controller import UpdateStatus
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.personal import PersonalPool
from tests.support.offline_guard import offline_network


class LocalReply(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.requests.append(self.path)
        self.send_response(self.server.code)
        self.send_header('Content-Length', '2')
        self.end_headers()
        self.wfile.write(b'OK')


class RecordingController:
    def __init__(self, exits):
        self.exits = tuple(exits)
        self.ids = tuple(sorted(item.id for item in exits))
        self.writes = []

    def verify_provider(self, exits):
        return self.exits == tuple(exits)

    def replace(self, exits):
        self.exits = tuple(exits)
        self.ids = tuple(sorted(item.id for item in exits))
        self.writes.append(self.ids)
        return UpdateStatus.APPLIED


class PersonalWatchTests(unittest.TestCase):
    def peer(self):
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), LocalReply))
        server.requests = []
        server.code = 200
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.first, self.second = self.peer(), self.peer()
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        text = f'http://first.invalid:{self.first.server_port}\nhttp://second.invalid:{self.second.server_port}'
        ticket = self.desk.handle('preview', {'text': text})['ticket']
        rows = self.desk.handle('import', dict(ticket=ticket, storage='session'))['items']
        self.keys = [row['id'] for row in rows]
        result = self.check(self.keys)
        self.assertEqual(result['progress']['checked'], 2)
        self.assertEqual([row['status'] for row in result['items']], ['passed', 'passed'])
        self.pool = PersonalPool(self.desk)
        self.pool.approve([{k: row[k] for k in ('id', 'revision', 'storage')} for row in rows], confirm=True)
        self.exits = self.pool.resolve()
        self.controller = RecordingController(self.exits)
        self.stopped = threading.Event()

    def check(self, ids):
        result = self.desk.handle('check', dict(ids=ids, target='http://probe.invalid/health'))
        self.assertTrue(result['started'])
        self.desk.worker.join(8)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        return view

    def latest(self, status, evidence):
        view = self.check(self.keys[:1])
        self.assertEqual(view['progress']['checked'], 1)
        item = next(row for row in view['items'] if row['id'] == self.keys[0])
        site, = item['history']['sites']
        self.assertEqual((item['status'], site['status']), (status, evidence))
        self.assertEqual(site['checked_at'], item['checked_at'])
        self.assertEqual(self.second.requests, ['http://probe.invalid/health'])
        return item

    def watch(self, *, interval=.1):
        watch = vpn_pool_update.PoolSupervisor(self.pool, self.controller, stop_session=self.stopped.set,
                                               interval=interval)
        self.addCleanup(watch.close)
        watch.start()
        self.assertEqual(watch.status()['members'], 2)
        self.assertEqual(self.controller.writes, [])
        return watch

    def test_close_releases_the_watch_even_with_a_long_timer(self):
        watch = self.watch(interval=60)
        self.assertEqual(len(self.desk._pool_wakes), 1)
        self.desk.close()
        self.assertTrue(self.stopped.wait(3))
        self.assertEqual(watch.status()['state'], 'stopped')
        self.assertFalse(self.desk._pool_wakes)

    def test_automatic_narrowing_after_refused_connection(self):
        # The periodic fallback cannot fire during the five-second wait.
        # This result must come from the normal post-commit notification.
        watch = self.watch(interval=60)
        self.first.shutdown()
        self.first.server_close()
        item = self.latest('failed', 'proxy_error')
        self.assertTrue(vpn_pool_update._can_remove(item, time.time()))
        self.assertEqual(item['history']['failure_streak'], 1)
        self.assertEqual(self.first.requests, ['http://probe.invalid/health'])
        # The observer must notice the committed check without a manual refresh.
        until = time.monotonic() + 5
        while not watch.status()['updates'] and time.monotonic() < until:
            time.sleep(.02)
        self.assertEqual(self.controller.writes, [(self.exits[1].id,)])
        self.assertEqual(self.pool.resolve(), self.exits[1:])
        self.assertEqual([len(keys) for keys in self.desk._pool_wakes.values()], [1])
        self.assertEqual(watch.status()['members'], 1)
        self.assertEqual(watch.status()['updates'], 1)
        self.assertFalse(self.stopped.is_set())
        self.assertNotIn('.invalid', json.dumps(watch.status()))

    def assert_service_stop(self, code, status, evidence):
        watch = self.watch()
        self.first.code = code
        item = self.latest(status, evidence)
        self.assertFalse(vpn_pool_update._can_remove(item, time.time()))
        self.assertEqual(item['history']['failure_streak'], 0)
        watch.changed()
        self.assertTrue(self.stopped.wait(5))
        self.assertEqual(watch.status(), dict(state='stopped', reason='pool_stop_required',
                                              members=0, updates=0))
        self.assertEqual(self.first.requests, ['http://probe.invalid/health'] * 2)
        self.assertEqual(self.controller.writes, [])
        with self.assertRaisesRegex(VpnError, 'approval_required'):
            self.pool.resolve()

    def test_same_failed_status_without_connection_evidence_cannot_remove_an_exit(self):
        self.assert_service_stop(500, 'failed', 'service_error')

    def test_service_refusal_stops_without_an_alternate_exit(self):
        self.assert_service_stop(403, 'blocked', 'blocked')

    def test_service_pause_preserves_previous_measurement(self):
        before = self.desk.handle('list', {})['items']
        for code in (429, 503):
            self.first.code = code
            view = self.check(self.keys[:1])
            self.assertEqual(view['progress']['error'], 'target_unavailable')
            self.assertEqual(view['progress']['checked'], 0)
            for original, row in zip(before, view['items'], strict=True):
                for key in ('id', 'status', 'checked_at', 'history'):
                    self.assertEqual(original[key], row[key])
