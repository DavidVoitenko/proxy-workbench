"""One real private listener and a non-forwarding loopback upstream."""
from datetime import date, timedelta
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import file_vault, personal, personal_check, personal_gateway
from tests.offline_guard import offline_network
from tests.test_provider_limits import Checks, PASSED, TARGET


PASSWORD = 'only a synthetic test passphrase'


class ListenerLimits(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(3)
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.access = self.add('Ａlpha  West', 'user')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)

    def add(self, provider, login, storage='session'):
        port = self.upstream.getsockname()[1]
        entry = f'http://{login}:private-password@private.invalid:{port}'
        ticket = self.desk.handle('preview', dict(text=entry))['ticket']
        result = self.desk.handle('import', dict(ticket=ticket, storage=storage, provider=provider))
        return next(row['id'] for row in result['items'] if row['provider'] == provider and row['storage'] == storage)

    def check(self, *ids):
        self.desk.handle('check', dict(ids=list(ids), target=TARGET))

    def limit(self, number, storage='session'):
        limits = {'alpha west': number} if number else {}
        self.desk.handle('provider-limits', dict(storage=storage, limits=limits))

    def connect(self, limit=None):
        if limit:
            self.limit(limit)
        result = self.desk.handle('connect', dict(ids=[self.access], confirm=True))
        self.listener = self.desk.listener
        self.assertEqual(self.listener.info(), result['listener'])
        self.assertEqual((self.listener.gateway.max_clients, self.listener.gateway.pool.max_per_proxy), (24, 16))

    def client(self, number):
        sock = self.enterContext(socket.create_connection(('127.0.0.1', self.listener.port), timeout=3))
        sock.sendall(f'GET http://service.invalid/{number} HTTP/1.1\r\nHost: service.invalid\r\n\r\n'.encode())
        return sock

    def upstream_request(self, number):
        sock = self.enterContext(self.upstream.accept()[0])
        sock.settimeout(3)
        data = b''
        while not data.endswith(b'\r\n\r\n'):
            part = sock.recv(4096)
            self.assertTrue(part)
            data += part
        self.assertTrue(data.startswith(f'GET http://service.invalid/{number} HTTP/1.1\r\n'.encode()))
        return sock

    def finish(self, upstream, client):
        upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
        upstream.close()
        self.assertIn(b' 200 ', client.recv(4096))

    def wait(self, **expected):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            info = self.listener.info()['provider_queue']
            if expected.items() <= info.items():
                return info
            time.sleep(.01)
        self.fail(f'Expected {expected}, got {info}')

    def test_fifo_holds_until_relay_ends_and_reports_only_counts(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        second = self.client(2)
        self.wait(queued=1)
        third = self.client(3)
        info = self.wait(queued=2)
        self.assertEqual(info, dict(limit=1, active=1, checks=0, queued=2, limited=True, timed_out=0))
        self.assertEqual(self.resolve.await_count, 1)
        self.finish(incoming, first)
        self.finish(self.upstream_request(2), second)
        self.finish(self.upstream_request(3), third)
        self.wait(active=0, queued=0, limited=False)

    def test_cancelled_peer_and_timeout_do_not_dial_or_leak_slots(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        cancelled = self.client(2)
        self.wait(queued=1)
        cancelled.close()
        self.wait(queued=0)
        with patch.object(personal_gateway, 'QUEUE_TIMEOUT', .15):
            waiting = self.client(3)
            self.assertIn(b' 502 ', waiting.recv(4096))
        self.wait(active=1, queued=0, timed_out=1)
        self.assertEqual(self.resolve.await_count, 1)
        self.finish(incoming, first)
        fourth = self.client(4)
        self.finish(self.upstream_request(4), fourth)
        self.wait(active=0)

    def test_expired_while_waiting_does_not_open_a_tunnel(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        waiting = self.client(2)
        self.wait(queued=1)
        self.listener.gateway.expires = date.today() - timedelta(days=1)
        self.finish(incoming, first)
        self.assertIn(b' 502 ', waiting.recv(4096))
        self.assertEqual(self.resolve.await_count, 1)
        self.wait(active=0, queued=0)

    def test_disconnect_cancels_active_and_waiting_clients(self):
        self.connect(1)
        first = self.client(1)
        self.upstream_request(1)
        second = self.client(2)
        self.wait(queued=1)
        self.assertIsNone(self.desk.handle('disconnect', {})['listener'])
        self.assertFalse(self.listener.thread.is_alive())
        self.wait(active=0, queued=0)
        self.assertEqual(self.resolve.await_count, 1)
        for client in (first, second):
            self.assertEqual(client.recv(1024), b'')

    def test_waiters_count_toward_existing_client_ceiling(self):
        self.connect(1)
        self.client(1)
        self.upstream_request(1)
        for number in range(2, 25):
            self.client(number)
        self.wait(active=1, queued=23)
        self.assertIn(b' 503 ', self.client(25).recv(4096))
        self.assertEqual(self.resolve.await_count, 1)
        self.desk.handle('disconnect', {})
        self.wait(active=0, queued=0)

    def test_no_limit_and_live_limit_changes_preserve_existing_clients(self):
        self.connect()
        one = self.client(1)
        a = self.upstream_request(1)
        two = self.client(2)
        b = self.upstream_request(2)
        self.wait(active=2, limit=None, queued=0)
        self.limit(1)
        third = self.client(3)
        self.wait(active=2, limit=1, queued=1)
        self.finish(a, one)
        self.wait(active=1, queued=1)
        self.limit(None)
        self.finish(self.upstream_request(3), third)
        self.finish(b, two)
        self.wait(active=0, limit=None)

    def test_shared_slots_allow_other_providers_and_cancel_pending_checks(self):
        other = self.add('alpha west', 'other')
        beta = self.add('Beta', 'beta')
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        checks = Checks({other: 'alpha', beta: 'beta'}, 1)
        with patch.object(personal_check, 'check_one', checks):
            self.check(other, beta)
            self.assertTrue(checks.ready.wait(3))
            self.assertEqual(checks.calls, [beta])
            report = self.desk.handle('provider-limits', {})
            self.assertEqual(report['limited'], ['Alpha West'])
            self.desk.handle('stop', {})
            self.desk.worker.join(3)
            self.assertFalse(self.desk.running)
            self.assertEqual(checks.calls, [beta])
            checks.ready.clear()
            checks.expected = 2
            self.check(other)
            self.finish(incoming, first)
            self.assertTrue(checks.ready.wait(3))
            next_client = self.client(2)
            self.wait(active=0, checks=1, queued=1)
            self.assertEqual(self.resolve.await_count, 1)
            checks.release.set()
            self.desk.worker.join(3)
            self.finish(self.upstream_request(2), next_client)
        self.wait(active=0, checks=0, queued=0)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_saved_and_session_limits_apply_across_normalized_names(self):
        self.desk.handle('vault-create', dict(password=PASSWORD, confirm=True))
        self.add('Alpha West', 'file-entry', 'file')
        self.limit(2, 'file')
        self.limit(5)
        self.connect()
        self.wait(limit=2)
        self.limit(1)
        self.wait(limit=1)
        self.limit(None)
        self.wait(limit=2)
        self.desk.handle('vault-lock', {})
        self.wait(limit=None)
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        self.wait(limit=2)
        self.desk.handle('disconnect', {})
        self.desk._db['file'].execute('UPDATE private_provider_limits SET ceiling=0')
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_limits'):
            self.connect()
