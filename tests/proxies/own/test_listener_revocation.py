"""Real loopback tests for runtime grant revocation on dedicated PersonalListener."""
import asyncio
from contextlib import closing
import json
import os
from pathlib import Path
import select
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import usage as device_usage
from proxy_workbench.gateway import listener_usage
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.vpn.sharing.grants import GrantStore
from proxy_workbench.vpn.personal import PersonalPool
from tests.support.offline_guard import offline_network


def _recv_until(sock, marker):
    data = bytearray()
    while marker not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


def _read_all_closed(sock, timeout=3.0):
    sock.settimeout(timeout)
    chunks = bytearray()
    try:
        while chunk := sock.recv(4096):
            chunks.extend(chunk)
    except OSError:
        pass
    return bytes(chunks)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class ListenerRevocationTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen(16)
        self.upstream.settimeout(3)
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        port = self.upstream.getsockname()[1]
        text = '\n'.join(f'http://{name}:private-pass@private.invalid:{port}' for name in ('alice', 'bob'))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        data = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Synthetic', limit_mb=1))
        self.ids = [row['id'] for row in data['items']]
        with patch.object(personal_check, 'check_one', return_value=('passed', 4, None, 'passed', 12, None)):
            self.desk.handle('check', dict(ids=self.ids, target='https://service.invalid/ready'))
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        self.grants = GrantStore(self.home)
        self.usage = device_usage.DeviceUsageStore(self.home)
        self.device = self.issue_grant(self.ids[:1])

    def issue_grant(self, ids, *, ttl=3600, limit=None):
        candidates = PersonalPool(self.desk).candidates()
        selection = [{k: row[k] for k in ('id', 'revision', 'storage')} for row in candidates if row['id'] in ids]
        issued = self.grants.issue(selection, available=candidates, ttl=ttl, confirm=True)
        grant_id = issued.grant['id']
        self.usage.set_policy(grant_id, limit_bytes=limit, confirm=True)
        return grant_id

    def connect_listener(self, device=None, *, access_id=None, **options):
        body = dict(ids=[access_id or self.ids[0]], confirm=True, device_id=device or self.device, **options)
        return self.desk.handle('connect', body)['listener']

    def wait_until(self, predicate, timeout=2.5, message='condition timed out'):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.02)
        self.fail(message)

    def assert_listener_rejects_new_clients(self, port):
        for socks in (False, True):
            try:
                with socket.create_connection(('127.0.0.1', port), timeout=1.5) as client:
                    if socks:
                        client.sendall(b'\x05\x01\x00')
                    else:
                        client.sendall(b'GET http://service.invalid/blocked HTTP/1.1\r\nHost: service.invalid\r\n\r\n')
                    reply = _read_all_closed(client, timeout=1.5)
                    self.assertFalse(reply.startswith(b'HTTP/1.1 200 '), reply)
                    self.assertNotEqual(reply[:2], b'\x05\x00')
            except OSError:
                pass

    def open_streaming_http(self, port, path='/stream'):
        client = self.enterContext(socket.create_connection(('127.0.0.1', port), timeout=3))
        client.settimeout(3)
        client.sendall(f'GET http://service.invalid{path} HTTP/1.1\r\nHost: service.invalid\r\n\r\n'.encode())
        upstream = self.enterContext(self.upstream.accept()[0])
        upstream.settimeout(3)
        req = _recv_until(upstream, b'\r\n\r\n')
        self.assertIn(path.encode(), req)
        upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\nchunk-1;')
        head_and_first = _recv_until(client, b'chunk-1;')
        self.assertIn(b'chunk-1;', head_and_first)
        return client, upstream

    def test_cancelled_waiter_cannot_hide_a_late_revocation_from_open_relays(self):
        self.connect_listener()
        listener = self.desk.listener
        client, _ = self.open_streaming_http(listener.port)
        gateway = listener.gateway
        guard = gateway._grant_guard
        started = threading.Event()
        release = threading.Event()
        original = guard.verify_sync

        def delayed(*args):
            started.set()
            release.wait(2)
            return original(*args)

        with patch.object(guard, 'verify_sync', side_effect=delayed):
            pending = asyncio.run_coroutine_threadsafe(gateway._check_grant(fresh=True), listener.loop)
            try:
                self.assertTrue(started.wait(1))
                pending.cancel()
                self.grants.revoke(self.device)
            finally:
                release.set()
            self.wait_until(lambda: listener.revoked)
            self.wait_until(lambda: not listener.server.is_serving(),
                            message='revoked port remained open after the waiting caller was cancelled')
            client.settimeout(1)
            try:
                self.assertEqual(client.recv(1), b'')
            except ConnectionResetError:
                pass
            self.assert_listener_rejects_new_clients(listener.port)

    def test_revoke_interrupts_live_transfer_without_ui_poll_and_settles_once_with_retry(self):
        before_grants = self.grants.status()
        self.connect_listener()
        listener = self.desk.listener
        port = listener.port

        client, upstream = self.open_streaming_http(port)
        t0 = time.monotonic()
        self.grants.revoke(self.device)

        # Wait without any UI/status poll: active transfer must stop within 2.5s.
        rest = _read_all_closed(client, timeout=2.5)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 2.5)
        self.assertEqual(rest, b'')
        self.assertEqual(_read_all_closed(upstream, timeout=1.0), b'')
        self.wait_until(lambda: listener.revoked, timeout=1.0, message='guard did not latch revoked')

        self.assertTrue(listener.info().get('device_revoked'))
        self.assert_listener_rejects_new_clients(port)

        # Issuing a brand-new grant must NOT revive the revoked listener or allow a new connect yet.
        new_device = self.issue_grant(self.ids[:1])
        self.assertTrue(listener.revoked)
        self.assert_listener_rejects_new_clients(port)
        with self.assertRaisesRegex(personal.PersonalError, '^confirmation_required$'):
            self.connect_listener(new_device)

        # First disconnect fails settling device usage -> blocks new connect, retry settles once without double-count.
        with patch.object(device_usage.DeviceUsageStore, 'end_session', side_effect=OSError('transient')):
            with self.assertRaisesRegex(personal.PersonalError, '^device_usage_unavailable$'):
                self.desk.handle('disconnect', {})
        self.assertFalse(listener.thread.is_alive())
        with self.assertRaisesRegex(personal.PersonalError, '^device_usage_unavailable$'):
            self.connect_listener(new_device)

        result = self.desk.handle('disconnect', {})
        self.desk.handle('disconnect', {})  # Idempotent extra disconnect.
        row, = self.usage.sessions()
        self.assertEqual((row['state'], row['source_kind'], row['device_id']), ('settled', 'local_gateway', self.device))
        self.assertTrue(row['verified'])
        self.assertGreater(row['total_bytes'], 0)
        self.assertEqual(row['total_bytes'], listener.total_bytes())
        self.assertEqual(row['total_bytes'], sum(item['traffic_bytes'] for item in result['items']))
        self.assertEqual(self.usage.check_access(self.device)['accounted_bytes'], row['total_bytes'])
        self.assertEqual(sum(g['uses'] for g in self.grants.status()['grants']),
                         sum(g['uses'] for g in before_grants['grants']))

        public = json.dumps([row, self.usage.journal(), self.usage.summary()])
        for marker in ('private.invalid', 'service.invalid', 'alice', 'private-pass', 'Synthetic', '127.0.0.1'):
            self.assertNotIn(marker, public)

        # Old revoked grant remains denied; new grant opens cleanly.
        with self.assertRaisesRegex(personal.PersonalError, '^device_denied$'):
            self.connect_listener(self.device)
        info = self.connect_listener(new_device)
        self.assertNotIn('device_revoked', info)
        c2, u2 = self.open_streaming_http(self.desk.listener.port, '/after')
        u2.sendall(b'done')
        u2.close()
        self.assertEqual(_read_all_closed(c2), b'done')
        self.desk.handle('disconnect', {})

    def test_grant_expiry_and_binding_replacement_interrupt_active_tunnel(self):
        # 1. Wall-clock expiry interrupts an active CONNECT tunnel without UI polling.
        self.connect_listener()
        listener = self.desk.listener
        port = listener.port

        client = self.enterContext(socket.create_connection(('127.0.0.1', port), timeout=3))
        client.settimeout(3)
        client.sendall(b'CONNECT tunnel.invalid:443 HTTP/1.1\r\nHost: tunnel.invalid:443\r\n\r\n')
        upstream = self.enterContext(self.upstream.accept()[0])
        upstream.settimeout(3)
        self.assertIn(b'CONNECT tunnel.invalid:443', _recv_until(upstream, b'\r\n\r\n'))
        upstream.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
        self.assertIn(b'200 Connection established', _recv_until(client, b'\r\n\r\n'))

        client.sendall(b'ping')
        self.assertEqual(upstream.recv(4), b'ping')
        upstream.sendall(b'pong')
        self.assertEqual(client.recv(4), b'pong')

        grants_db = self.home / 'vpn-grants' / 'grants.sqlite3'
        t0 = time.monotonic()
        with closing(sqlite3.connect(grants_db)) as conn:
            conn.execute('UPDATE grants SET expires_at=? WHERE id=?', (time.time() + 0.15, self.device))
            conn.commit()

        self.assertEqual(_read_all_closed(client, timeout=2.5), b'')
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertEqual(_read_all_closed(upstream, timeout=1.0), b'')
        self.wait_until(lambda: listener.revoked, timeout=1.0)

        # Pushing expires_at forward again cannot revive the latched listener.
        with closing(sqlite3.connect(grants_db)) as conn:
            conn.execute('UPDATE grants SET expires_at=? WHERE id=?', (time.time() + 3600, self.device))
            conn.commit()
        self.assertTrue(listener.revoked)
        self.assert_listener_rejects_new_clients(port)
        self.desk.handle('disconnect', {})

        # 2. Binding replacement in grants.sqlite3 interrupts active streaming transfer.
        dev2 = self.issue_grant(self.ids[:1])
        self.connect_listener(dev2)
        listener2 = self.desk.listener
        c2, u2 = self.open_streaming_http(listener2.port, '/rebind')

        other_row = json.dumps([[self.ids[1], 1, 'session', '0' * 64]])
        t1 = time.monotonic()
        with closing(sqlite3.connect(grants_db)) as conn:
            conn.execute('UPDATE grants SET selection=? WHERE id=?', (other_row, dev2))
            conn.commit()

        self.assertEqual(_read_all_closed(c2, timeout=2.5), b'')
        self.assertLess(time.monotonic() - t1, 2.5)
        self.assertEqual(_read_all_closed(u2, timeout=1.0), b'')
        self.wait_until(lambda: listener2.revoked, timeout=1.0)
        self.desk.handle('disconnect', {})

    def _send_cache_request(self, port, path='/logo.png'):
        sock = self.enterContext(socket.create_connection(('127.0.0.1', port), timeout=3))
        sock.sendall(f'GET http://static.invalid{path} HTTP/1.1\r\nHost: static.invalid\r\n\r\n'.encode())
        return sock

    def _warm_cache_hit(self, port):
        c1 = self._send_cache_request(port)
        with self.upstream.accept()[0] as u1:
            u1.settimeout(3)
            _recv_until(u1, b'\r\n\r\n')
            body = b'public-asset'
            u1.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nCache-Control: public, max-age=60\r\n'
                       b'Connection: close\r\nContent-Length: %d\r\n\r\n%s' % (len(body), body))
        self.assertTrue(_read_all_closed(c1).endswith(b'\r\n\r\npublic-asset'))
        # Wait briefly for leader capture to commit before hitting cache.
        self.wait_until(lambda: self.desk.listener.info()['asset_cache']['entries'] == 1, timeout=1.5)
        c2 = self._send_cache_request(port)
        self.assertTrue(_read_all_closed(c2).endswith(b'\r\n\r\npublic-asset'))
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_cache_hit_and_offline_replay_refused_immediately_on_revocation(self):
        # 1. Policy suspension refuses immediate cache hit before periodic poll and blocks enter_replay.
        self.connect_listener(asset_cache_origins=['http://static.invalid'])
        listener = self.desk.listener
        self._warm_cache_hit(listener.port)

        self.usage.revoke_device(self.device, suspend=True, confirm=True)
        # Immediate request before periodic monitor ticks: must not serve cached asset.
        try:
            resp = _read_all_closed(self._send_cache_request(listener.port), timeout=2.0)
            self.assertNotIn(b'public-asset', resp)
            self.assertFalse(resp.startswith(b'HTTP/1.1 200 '), resp)
        except OSError:
            pass
        self.assertTrue(listener.revoked)
        self.assertEqual(listener.info()['asset_cache']['entries'], 0)
        self.assertFalse(self.desk.handle('asset-replay', dict(
            binding=listener.info()['asset_replay']['binding'], confirm=True))['entered'])
        self.issue_grant(self.ids[:1])
        self.assertTrue(listener.revoked)
        self.desk.handle('disconnect', {})

        # 2. Revoking grant refuses immediate offline replay hit with zero upstream dials.
        dev2 = self.issue_grant(self.ids[:1])
        info = self.connect_listener(dev2, asset_cache_origins=['http://static.invalid'])
        listener2 = self.desk.listener
        self._warm_cache_hit(listener2.port)
        self.wait_until(lambda: not listener2.gateway.tasks, timeout=1.5)
        entered = self.desk.handle('asset-replay', dict(
            binding=info['asset_replay']['binding'], confirm=True))['entered']
        self.assertTrue(entered)
        self.assertTrue(_read_all_closed(self._send_cache_request(listener2.port)).endswith(b'\r\n\r\npublic-asset'))

        self.grants.revoke(dev2)
        try:
            resp2 = _read_all_closed(self._send_cache_request(listener2.port), timeout=2.0)
            self.assertNotIn(b'public-asset', resp2)
            self.assertFalse(resp2.startswith(b'HTTP/1.1 200 '), resp2)
        except OSError:
            pass
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])
        self.assertTrue(listener2.revoked)
        self.desk.handle('disconnect', {})
        self.assertEqual(len(self.usage.sessions(device_id=dev2, state='settled')), 1)

    def test_verification_loss_timeout_nonblocking_loop_ordinary_listener_and_no_thread_leaks(self):
        baseline_threads = {t.ident for t in threading.enumerate()}

        # 1. Blocked verification check must NOT block the event loop and must time out -> revoke + clean disconnect.
        entered = threading.Event()
        release = threading.Event()
        self.connect_listener()
        listener = self.desk.listener
        guard = listener.gateway._grant_guard
        original_verify = guard.verify_sync

        def blocked_verify(access=None, vault=None):
            entered.set()
            release.wait(5)
            return original_verify(access, vault)

        try:
            with patch.object(guard, 'verify_sync', side_effect=blocked_verify):
                self.assertTrue(entered.wait(timeout=2.0))
                # Event loop must stay responsive while verify_sync is blocked in executor thread.
                with socket.create_connection(('127.0.0.1', listener.port), timeout=1.0) as status_sock:
                    status_sock.sendall(b'GET /status HTTP/1.1\r\nHost: localhost\r\n\r\n')
                    self.assertTrue(_read_all_closed(status_sock, timeout=1.0).startswith(b'HTTP/1.1 200 '))
                # Wait for REVOKE_CHECK_TIMEOUT (1.5s) to latch revocation.
                self.wait_until(lambda: listener.revoked, timeout=2.5, message='timed-out check did not revoke')
                t_disc = time.monotonic()
                self.desk.handle('disconnect', {})
                self.assertLess(time.monotonic() - t_disc, 2.0)
        finally:
            release.set()

        # 2. Loss of grants store file interrupts active transfer and cannot be healed by recreating file.
        dev2 = self.issue_grant(self.ids[:1])
        self.connect_listener(dev2)
        listener2 = self.desk.listener
        c2, u2 = self.open_streaming_http(listener2.port, '/unlinked')
        grants_db = self.home / 'vpn-grants' / 'grants.sqlite3'
        t0 = time.monotonic()
        grants_db.unlink()
        self.assertEqual(_read_all_closed(c2, timeout=2.5), b'')
        self.assertLess(time.monotonic() - t0, 2.5)
        self.assertEqual(_read_all_closed(u2, timeout=1.0), b'')
        self.wait_until(lambda: listener2.revoked, timeout=1.0)
        GrantStore(self.home)  # Recreating empty store cannot un-revoke.
        self.assertTrue(listener2.revoked)
        self.desk.handle('disconnect', {})

        # 3. Ordinary listener without device_id is unaffected.
        ordinary_info = self.desk.handle('connect', dict(ids=self.ids[:1], confirm=True))['listener']
        ordinary = self.desk.listener
        self.assertIsNone(ordinary.gateway._grant_guard)
        self.assertIsNone(ordinary.gateway._grant_watcher)
        self.assertNotIn('device_revoked', ordinary_info)
        c3, u3 = self.open_streaming_http(ordinary.port, '/ordinary')
        u3.sendall(b'ok')
        u3.close()
        self.assertEqual(_read_all_closed(c3), b'ok')
        self.desk.handle('disconnect', {})

        self.wait_until(
            lambda: {t.ident for t in threading.enumerate()} <= baseline_threads,
            timeout=2.0,
            message=f'leaked threads: {[t.name for t in threading.enumerate() if t.ident not in baseline_threads]}',
        )


if __name__ == '__main__':
    unittest.main()
