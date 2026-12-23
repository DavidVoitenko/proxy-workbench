"""One real private listener and a non-forwarding loopback upstream."""
import asyncio
from datetime import date, timedelta
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check, gateway as personal_gateway
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_limits import Checks, PASSED, TARGET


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
        previous = {item['id'] for item in self.desk.handle('list', {})['items']}
        port = self.upstream.getsockname()[1]
        entry = f'http://{login}:private-password@private.invalid:{port}'
        ticket = self.desk.handle('preview', dict(text=entry))['ticket']
        result = self.desk.handle('import', dict(ticket=ticket, storage=storage, provider=provider))
        return next(row['id'] for row in result['items'] if row['id'] not in previous)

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

    def wait_for_blocked_check(self):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with self.desk.lock:
                queue = self.desk._check_queue
                if queue and queue.blocked_since is not None:
                    return
            time.sleep(.01)
        self.fail('No check waiting for the listener')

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

    def test_queued_fin_with_or_without_unread_request_body_never_dials(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        for verb, body in ((b'GET', b''), (b'GET', b'abcd'), (b'POST', b'abcd')):
            with self.subTest(verb=verb, body_size=len(body)):
                with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as sock:
                    sock.sendall(verb + b' http://service.invalid/blocked HTTP/1.1\r\n'
                                 b'Host: service.invalid\r\nContent-Length: %d\r\n\r\n' % len(body) + body)
                    self.wait(queued=1)
                    sock.shutdown(socket.SHUT_WR)
                    self.wait(queued=0, active=1, timed_out=0)
                    self.assertIn(b' 502 ', sock.recv(4096))
        self.finish(incoming, first)
        last = self.client(2)
        self.finish(self.upstream_request(2), last)
        self.wait(active=0)
        self.assertEqual(self.resolve.await_count, 2)

    def test_paused_reads_do_not_hide_a_disconnect_behind_a_large_queued_body(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as sock:
            size = 2 * personal_gateway.gateway.MAX_HEAD + 1
            sock.sendall(b'POST http://service.invalid/blocked HTTP/1.1\r\n'
                         b'Host: service.invalid\r\nContent-Length: %d\r\n\r\n' % size)
            self.wait(queued=1)
            sock.sendall(b'x' * size)
            self.wait(queued=0, active=1, timed_out=0)
        self.finish(incoming, first)
        self.wait(active=0)
        self.assertEqual(self.resolve.await_count, 1)

    def test_disconnect_cancels_active_and_waiting_clients(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        second = self.client(2)
        self.wait(queued=1)
        self.assertIsNone(self.desk.handle('disconnect', {})['listener'])
        self.assertFalse(self.listener.thread.is_alive())
        self.wait(active=0, queued=0)
        self.assertEqual(self.resolve.await_count, 1)
        for client in (first, second, incoming):
            self.assertEqual(client.recv(1024), b'')
        self.assertFalse(self.listener.gateway.tasks)
        self.assertFalse(self.listener.gateway.pool.active)

    def test_disconnect_when_queue_wakes_before_listener_shutdown(self):
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        waiting = self.client(2)
        self.wait(active=1, queued=1)
        # Hold disconnect between closing admission and cancelling the loop's
        # handlers. Both a waking waiter and a late request can see this state.
        self.listener.slots.close()
        self.assertEqual(waiting.recv(1024), b'')
        self.assertEqual(self.client(3).recv(1024), b'')
        self.wait(active=1, queued=0, timed_out=0)
        self.assertIsNone(self.desk.handle('disconnect', {})['listener'])
        self.wait(active=0, queued=0, timed_out=0)
        self.assertEqual(self.resolve.await_count, 1)
        self.assertEqual(first.recv(1024), b'')
        self.assertEqual(incoming.recv(1024), b'')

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

    def test_busy_gateway_skips_remaining_checks_once_and_allows_next_plan(self):
        others = [self.add('Alpha West', user) for user in ('other', 'third')]
        beta = self.add('Beta', 'beta')
        self.connect(1)
        first = self.client(1)
        incoming = self.upstream_request(1)
        schedule = self.desk.schedule
        schedule.background = False
        now = 10000
        schedule.clock = lambda: now
        profile = self.desk.handle('profile-save', dict(storage='session', target=TARGET, name='test'))['profiles'][0]
        plan = self.desk.handle('schedule', dict(action='create', confirm=True, storage='session', ids=others,
                                                profile_id=profile['id'], interval_min=15))['created']
        now += 900
        with patch.object(personal, 'CHECK_SLOT_TIMEOUT', .15), patch.object(
                personal_check, 'check_one', return_value=PASSED) as check:
            self.assertEqual(schedule.action({'action': 'run-due'})['started'], plan)
            self.desk.worker.join(3)
            self.assertFalse(self.desk.running)
            self.assertEqual(schedule.action({'action': 'run-due'})['finished'], plan)
            summary = schedule.action({'action': 'list'})['plans'][0]['last']
            self.assertEqual((summary['checked'], summary['failed'], summary['skipped']), (0, 0, 2))
            state = self.desk.handle('list', {})
            self.assertEqual(state['progress'], dict(checked=0, total=0, skipped=2, gateway_wait_skipped=2))
            self.assertTrue(all(item['checked_at'] is None for item in state['items'] if item['id'] in others))
            check.assert_not_called()
            self.check(beta)
            self.desk.worker.join(3)
            self.assertEqual(self.desk.progress['checked'], 1)
        self.finish(incoming, first)

    def test_active_check_of_same_provider_keeps_queue_alive_beyond_gateway_wait(self):
        others = [self.add('Alpha West', user) for user in ('other', 'third')]
        self.connect(2)
        first = self.client(1)
        incoming = self.upstream_request(1)
        checks = Checks(dict.fromkeys(others, 'alpha'), 1)
        with patch.object(personal, 'CHECK_SLOT_TIMEOUT', .1), patch.object(personal_check, 'check_one', checks):
            self.check(*others)
            self.assertTrue(checks.ready.wait(3))
            try:
                time.sleep(.25)
                self.assertEqual(self.desk.handle('provider-limits', {})['queued'], {'Alpha West': 1})
            finally:
                checks.release.set()
            self.desk.worker.join(3)
        self.assertEqual(checks.calls, others)
        self.assertEqual(self.desk.progress, dict(checked=2, total=2, skipped=0))
        self.finish(incoming, first)

    def test_check_expiry_during_gateway_wait_is_rechecked_before_vault_access(self):
        class Calendar(date):
            current = date(2030, 1, 1)

            @classmethod
            def today(cls):
                return cls.current

        with patch.object(personal, 'date', Calendar):
            other = self.add('Alpha West', 'other')
            self.desk.handle('update', dict(ids=[other], provider='Alpha West', expires=Calendar.current.isoformat()))
            self.connect(1)
            first = self.client(1)
            incoming = self.upstream_request(1)
            with patch.object(self.desk, '_store', wraps=self.desk._store) as store, patch.object(
                    personal_check, 'check_one', return_value=PASSED) as check:
                self.check(other)
                self.wait_for_blocked_check()
                Calendar.current += timedelta(days=1)
                self.finish(incoming, first)
                self.desk.worker.join(3)
                store.assert_not_called()
                check.assert_not_called()
            self.wait(active=0, checks=0)
            self.assertEqual(self.desk.progress, dict(checked=0, total=0, skipped=1, expired_skipped=1))
            self.assertFalse(self.desk.outcomes)

    def test_disconnect_releases_waiting_checks_even_with_a_stale_gate(self):
        other = self.add('Alpha West', 'other')
        self.connect(1)
        self.client(1)
        self.upstream_request(1)
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(other)
            self.wait_for_blocked_check()
            self.listener.slots.set_limit(0)
            self.desk.handle('disconnect', {})
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        self.assertEqual(self.desk.progress, dict(checked=1, total=1, skipped=0))

    @unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
    def test_expired_file_label_no_longer_blocks_session_checks_after_damaged_limits(self):
        other = self.add('alpha west', 'other')
        beta = self.add('Beta', 'beta')
        self.desk.handle('vault-create', dict(password=PASSWORD, confirm=True))
        self.add('Alpha West', 'file-entry', 'file')
        self.limit(2, 'file')
        self.connect(3)
        conn = self.desk._db['file']
        conn.execute('UPDATE private_provider_limits SET ceiling=0')
        with patch.object(personal_check, 'check_one', return_value=PASSED) as check:
            self.check(beta)
            self.desk.worker.join(3)
            self.wait(limit=0)
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_limits'):
                self.check(other)
            self.assertEqual(check.await_count, 1)
            conn.execute("UPDATE personal SET expires='2000-01-01'")
            self.check(other)
            self.desk.worker.join(3)
            self.assertEqual(check.await_count, 2)
            self.wait(limit=3, checks=0)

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


class BusyRejectionShutdown(unittest.TestCase):
    def test_reject_busy_is_bounded_and_cancelled_immediately_on_shutdown(self):
        class Pool:
            def __init__(self):
                self.stats = dict(connections=0, rejected=0)

        class Transport:
            def __init__(self):
                self.aborted = False

            def abort(self):
                self.aborted = True

        class Writer:
            def __init__(self):
                self.transport = Transport()
                self.written = bytearray()
                self.eof = asyncio.Event()
                self.closing = False

            def is_closing(self):
                return self.closing

            def write(self, data):
                self.written.extend(data)

            async def drain(self):
                await asyncio.sleep(0)

            def can_write_eof(self):
                return True

            def write_eof(self):
                self.eof.set()

            def close(self):
                self.closing = True

            async def wait_closed(self):
                return None

        class Reader:
            def __init__(self):
                self.started = asyncio.Event()
                self.never = asyncio.Event()

            async def read(self, size):
                self.started.set()
                await self.never.wait()
                return b''

        async def scenario():
            gw = personal_gateway.gateway.Gateway(Pool(), max_clients=1, idle_timeout=1.0, drain_timeout=0.5)
            release = asyncio.Event()
            holder = asyncio.create_task(release.wait())
            gw.tasks.add(holder)
            reader, writer = Reader(), Writer()
            extra_reader, extra_writer = Reader(), Writer()
            reject_task = asyncio.create_task(gw.handle(reader, writer))
            await asyncio.wait_for(reader.started.wait(), 1.0)
            self.assertTrue(bytes(writer.written).startswith(b'HTTP/1.1 503 Service Unavailable\r\n'))
            self.assertTrue(writer.eof.is_set())
            self.assertEqual(gw._rejecting, {reject_task})
            self.assertEqual(gw.tasks, {holder})
            await gw.handle(extra_reader, extra_writer)
            self.assertTrue(extra_writer.transport.aborted)
            self.assertEqual(bytes(extra_writer.written), b'')
            self.assertEqual(gw._rejecting, {reject_task})
            shutdown_task = asyncio.create_task(gw.shutdown(grace=1.0))
            done, _ = await asyncio.wait({reject_task}, timeout=0.2)
            self.assertEqual(done, {reject_task})
            self.assertTrue(reject_task.cancelled())
            self.assertTrue(writer.transport.aborted)
            self.assertFalse(gw._rejecting)
            gw.tasks.discard(holder)
            release.set()
            await holder
            report = await asyncio.wait_for(shutdown_task, 1.0)
            self.assertEqual(report, dict(drained=1, forced=0, closed_sessions=0))
            self.assertEqual(gw.pool.stats, dict(connections=2, rejected=2))

        asyncio.run(scenario())
