"""Private TCP outcomes through the normal desk and a non-forwarding loopback peer."""
import asyncio
import errno
import json
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.own import test_personal_gateway_limits as fixture
from tests.proxies.own.test_provider_limits import PASSED
from tests.support.web_support import ServerFixture


class PrivateOutcomes(unittest.TestCase):
    setUp = fixture.ListenerLimits.setUp
    add = fixture.ListenerLimits.add
    check = fixture.ListenerLimits.check
    limit = fixture.ListenerLimits.limit
    connect = fixture.ListenerLimits.connect
    client = fixture.ListenerLimits.client
    wait = fixture.ListenerLimits.wait
    upstream_request = fixture.ListenerLimits.upstream_request
    finish = fixture.ListenerLimits.finish

    def start(self, limit=3, *, socks=False):
        if socks:
            entry = f'socks5h://user:private-password@private.invalid:{self.upstream.getsockname()[1]}'
            ticket = self.desk.handle('preview', dict(text=entry))['ticket']
            rows = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Alpha West'))['items']
            self.access = next(row['id'] for row in rows if row['id'] != self.access)
            with patch.object(personal_check, 'check_one', return_value=PASSED):
                self.check(self.access)
                self.desk.worker.join(3)
        self.desk.handle('update', dict(ids=[self.access], provider='Alpha West', limit_mb=1))
        self.connect(limit)
        self.port = self.listener.gateway
        self.pool = self.port.pool
        self.key = self.port.endpoint.canonical

    def tunnel(self):
        client = self.enterContext(socket.create_connection(('127.0.0.1', self.listener.port), timeout=3))
        client.sendall(b'CONNECT site.invalid:443 HTTP/1.1\r\nHost: site.invalid:443\r\n\r\n')
        return client

    def accept(self, *, socks=False):
        peer = self.enterContext(self.upstream.accept()[0])
        peer.settimeout(3)
        wire = self.enterContext(peer.makefile('rb'))
        if socks:
            self.assertEqual(wire.read(3), b'\x05\x01\x02')
            peer.sendall(b'\x05\x02')
            self.assertEqual(wire.read(1), b'\x01')
            for _ in range(2):
                size = wire.read(1)[0]
                self.assertEqual(len(wire.read(size)), size)
        else:
            self.assertTrue(wire.readline().startswith(b'CONNECT site.invalid:443 '))
            while line := wire.readline():
                if line == b'\r\n':
                    break
            self.assertEqual(line, b'\r\n')
        return peer, wire

    def quality(self, **expected):
        self.wait(active=0, checks=0, queued=0)
        self.assertFalse(self.pool.active)
        self.assertFalse(self.port.traffic_budget._active)
        snapshot = self.port.traffic_snapshot(include_proxies=True)
        self.assertEqual(snapshot['proxies'], [])
        for marker in ('private.invalid', 'site.invalid', 'private-password', 'secret-marker'):
            self.assertNotIn(marker, json.dumps(snapshot))
        for window in ('last_5m', 'last_60m'):
            row = snapshot['quality'][window]
            self.assertEqual({field: row[field] for field in expected}, expected)
        self.assertTrue(self.port._traffic.billing_counts()['verified'])
        self.assertEqual(snapshot['total']['bytes_up'] + snapshot['total']['bytes_down'],
                         snapshot['budget']['used_bytes'])
        return snapshot

    def test_interleaved_connect_refusals_do_not_mix_causes_or_reset_a_real_streak(self):
        self.start(4)
        clients, peers = [], []
        for _ in range(4):
            clients.append(self.tunnel())
            peers.append(self.accept()[0])
        last = self.tunnel()
        self.wait(active=4, queued=1)
        for index, code in ((2, 407), (0, 429), (3, 503), (1, 403)):
            peers[index].sendall(f'HTTP/1.1 {code} secret-marker\r\n\r\n'.encode())
            reply = clients[index].recv(4096)
            self.assertIn(b' 502 ', reply)
            self.assertNotIn(b'secret-marker', reply)
        self.accept()[0].sendall(b'HTTP/1.1 503 unavailable\r\n\r\n')
        self.assertIn(b' 502 ', last.recv(4096))
        stats = self.quality(connection=1, unknown=4, failed_attempts=1, destination=0)
        self.assertEqual(stats['total'], dict(requests=5, errors=5, bytes_up=0, bytes_down=0))
        server = ServerFixture(self.home)
        self.addCleanup(server.close)
        with patch.object(server.app, 'personal', self.desk):
            response = server.client.get('/api/gateway/traffic')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['private']['quality'], stats['quality'])
        self.assertNotIn('secret-marker', response.text)
        self.assertEqual(self.pool.failures, {self.key: 1})
        self.assertEqual(self.pool.available(), [self.key])
        for _ in range(2):
            client = self.tunnel()
            self.accept()[0].sendall(b'HTTP/1.1 407 rejected\r\n\r\n')
            self.assertIn(b' 502 ', client.recv(4096))
        self.assertEqual(self.pool.available(), [])
        self.assertIn(b' 502 ', self.tunnel().recv(4096))
        self.quality(connection=3, unknown=4, stopped=1, failed_attempts=3)
        self.assertEqual(self.resolve.await_count, 7)
        history = self.desk.handle('list', {})['items'][0]['history']
        self.assertEqual((history['score'], history['failure_streak']), (100, 0))

    def test_lost_route_dns_timeout_and_queued_fin_release_the_shared_limit(self):
        self.start(1)
        active = self.client(1)
        peer = self.upstream_request(1)
        cancelled = self.tunnel()
        self.wait(queued=1)
        cancelled.shutdown(socket.SHUT_WR)
        self.assertIn(b' 502 ', cancelled.recv(4096))
        self.wait(queued=0, active=1)
        self.finish(peer, active)
        self.wait(active=0)
        self.resolve.side_effect = [socket.gaierror('secret-marker'), TimeoutError(), '127.0.0.1', '127.0.0.1']
        with patch.object(asyncio, 'open_connection', side_effect=[
                OSError(errno.ENETUNREACH, 'secret-marker'), ConnectionRefusedError()]) as dial:
            for _ in range(4):
                self.assertIn(b' 502 ', self.tunnel().recv(4096))
            self.assertEqual(dial.await_count, 2)
        self.quality(ok=1, stopped=1, connection=1, unknown=3, failed_attempts=1)
        self.assertEqual(self.pool.failures, {self.key: 1})
        self.assertTrue(self.listener.slots.take_check())
        self.listener.slots.release_check()

    def test_cancelled_lookup_releases_pool_provider_and_budget_before_next_request(self):
        self.start(1)
        self.resolve.side_effect = [asyncio.CancelledError(), '127.0.0.1']
        self.assertEqual(self.tunnel().recv(4096), b'')
        self.quality(stopped=1, connection=0, failed_attempts=0)
        client = self.client(2)
        self.finish(self.upstream_request(2), client)
        self.quality(stopped=1, ok=1, failed_attempts=0)

    def test_plain_http_status_and_incomplete_challenge_keep_the_previous_streak(self):
        self.start()
        for number, code in enumerate((407, 403, 503)):
            client = self.client(number)
            peer = self.upstream_request(number)
            peer.sendall(f'HTTP/1.1 {code} refused\r\nContent-Length: 0\r\n\r\n'.encode())
            peer.close()
            self.assertIn(f' {code} '.encode(), client.recv(4096))
        client = self.client(4)
        peer = self.upstream_request(4)
        peer.sendall(b'HTTP/1.1 407 Proxy')
        peer.close()
        client.recv(4096)
        client = self.tunnel()
        self.accept()[0].sendall(b'HTTP/1.1 +407 invalid\r\n\r\n')
        self.assertIn(b' 502 ', client.recv(4096))
        self.quality(connection=1, unknown=2, destination=2, failed_attempts=0)
        self.assertEqual(self.pool.failures, {self.key: 1})

    def test_silent_established_tunnel_preserves_usage_and_does_not_rest_access(self):
        self.start()
        for _ in range(3):
            client = self.tunnel()
            peer, wire = self.accept()
            peer.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            self.assertIn(b' 200 ', client.recv(4096))
            client.sendall(b'ping')
            client.shutdown(socket.SHUT_WR)
            self.assertEqual(wire.read(), b'ping')
            peer.shutdown(socket.SHUT_WR)
            self.assertEqual(client.recv(4096), b'')
        self.quality(unknown=3, connection=0, failed_attempts=0)
        self.assertEqual(self.port._traffic.billing_counts()['failed_bytes'], 12)
        self.assertEqual(self.pool.available(), [self.key])

    def test_socks_target_refusal_and_http_407_after_auth_are_not_proxy_rejections(self):
        self.start(socks=True)
        for mode in ('auth', 'target', 'site'):
            client = self.client(1) if mode == 'site' else self.tunnel()
            peer, wire = self.accept(socks=True)
            if mode == 'auth':
                peer.sendall(b'\x01\x01')
            else:
                peer.sendall(b'\x01\x00')
                self.assertEqual(wire.read(4), b'\x05\x01\x00\x03')
                wire.read(wire.read(1)[0] + 2)
                peer.sendall(b'\x05' + (b'\x05' if mode == 'target' else b'\x00') + b'\x00\x01' + bytes(6))
                if mode == 'site':
                    self.assertTrue(wire.readline().startswith(b'GET /1 '))
                    peer.sendall(b'HTTP/1.1 407 site\r\nContent-Length: 0\r\n\r\n')
                    peer.shutdown(socket.SHUT_WR)
            self.assertIn(b' 407 ' if mode == 'site' else b' 502 ', client.recv(4096))
        self.quality(connection=1, destination=2, failed_attempts=1)
        self.assertEqual(self.pool.failures, {self.key: 1})
        self.assertEqual(self.pool.report(self.key)['target_failed'], 2)
