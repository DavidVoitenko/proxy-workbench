"""Loopback relays with inert destinations. The synthetic upstream never forwards."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import socketserver
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import gateway as personal_gateway
from proxy_workbench.base import route_policy
from proxy_workbench.base.traffic_budget import TrafficBudget
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network


HOST = '127.0.0.1'
FIELDS = {'id', 'transport', 'host', 'port', 'duration_ms', 'bytes_up', 'bytes_down', 'rule', 'exit'}


class Sink(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(4)
        try:
            head = self.rfile.readline()
            while self.rfile.readline() not in (b'', b'\r\n'):
                pass
            if head.startswith(b'CONNECT refused.invalid:'):
                self.wfile.write(b'HTTP/1.1 502 Bad Gateway\r\n\r\n')
                return
            if head.startswith(b'CONNECT '):
                self.wfile.write(b'HTTP/1.1 200 OK\r\n\r\n')
            else:
                self.wfile.write(b'HTTP/1.1 200 OK\r\nContent-Length: 8\r\n\r\nA')
            while block := self.rfile.read1(1024):
                self.wfile.write(block)
        except OSError:
            pass


class LiveConnections(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        sink = self.enterContext(socketserver.ThreadingTCPServer((HOST, 0), Sink))
        worker = threading.Thread(target=sink.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(sink.shutdown)
        self.port = sink.server_address[1]
        self.proxy = f'http://{HOST}:{self.port}'
        write_export(self.home, [self.proxy])

    def start(self, **options):
        listener = gateway.Background(self.home, port=0, **options)
        self.addCleanup(listener.close)
        return listener

    def request(self, listener, payload):
        sock = self.enterContext(socket.create_connection((HOST, listener.port), timeout=3))
        sock.sendall(payload)
        return sock, self.enterContext(sock.makefile('rb'))

    def tunnel(self, listener, authority='Example.INVALID.:443'):
        sock, reader = self.request(listener, f'CONNECT {authority} HTTP/1.1\r\n\r\n'.encode())
        self.assertIn(b' 200 ', reader.readline())
        self.assertEqual(reader.readline(), b'\r\n')
        sock.sendall(b'hello')
        self.assertEqual(reader.read(5), b'hello')
        return sock, reader

    def test_client_lookup_is_explicit_local_and_never_part_of_status(self):
        listener = self.start(max_per_proxy=2)
        first, _ = self.tunnel(listener)
        other, _ = self.tunnel(listener, 'second.invalid:443')
        a, b = listener.live_connections()
        pair = first.getsockname(), first.getpeername()
        second = other.getsockname(), other.getpeername()
        with patch('proxy_workbench.gateway.local_client_app.resolve_clients', return_value={pair: 'ExampleApp'}) as read:
            self.assertTrue(all(set(row) == FIELDS for row in listener.live_connections()))
            read.assert_not_called()
            left, right = listener.live_connections(applications=True)
            read.assert_called_once_with([pair, second])
            self.assertEqual((left['id'], left['application']), (a['id'], 'ExampleApp'))
            self.assertEqual((right['id'], set(right)), (b['id'], FIELDS))
            self.assertNotIn('ExampleApp', json.dumps(listener.gateway.state()))
            self.assertNotIn('ExampleApp', json.dumps(listener.live_connections()))
            self.assertTrue(listener.close_connection(left['id']))
            self.assertFalse(listener.close_connection(left['id']))
        with patch('proxy_workbench.gateway.local_client_app.resolve_clients', side_effect=OSError):
            row, = listener.live_connections(applications=True)
            self.assertEqual((row['id'], set(row)), (b['id'], FIELDS))

    def test_app_lookup_does_not_block_relay_or_relabel_a_replacement(self):
        listener = self.start(max_per_proxy=2)
        self.tunnel(listener)
        active, release = threading.Event(), threading.Event()

        def slow(pairs):
            active.set()
            self.assertTrue(release.wait(3))
            return {pairs[0]: 'OldApp'}

        with patch('proxy_workbench.gateway.local_client_app.resolve_clients', side_effect=slow), ThreadPoolExecutor(1) as pool:
            original, = listener.live_connections()
            result = pool.submit(listener.live_connections, applications=True)
            try:
                self.assertTrue(active.wait(2))
                self.assertTrue(listener.close_connection(original['id']))
                self.tunnel(listener, 'new.invalid:443')
            finally:
                release.set()
            replacement, = result.result(3)
            self.assertEqual(replacement['host'], 'new.invalid')
            self.assertNotIn('application', replacement)
            self.assertNotEqual(original['id'], replacement['id'])

    def test_selective_close_race_preserves_other_client_slots_stats_and_budget(self):
        budget = TrafficBudget(1000)
        listener = self.start(max_per_proxy=2, traffic_budget=budget)
        _, first = self.tunnel(listener)
        other, second = self.tunnel(listener, 'second.invalid:8443')
        a, b = listener.live_connections()
        self.assertEqual(set(a), FIELDS)
        self.assertEqual([a['transport'], a['host'], a['port'], a['rule'], a['exit']],
                         ['connect', 'example.invalid', 443, None, self.proxy])
        self.assertEqual((a['bytes_up'], a['bytes_down']), (5, 5))
        self.assertNotEqual(a['id'], b['id'])
        self.assertRegex(a['id'], '^[0-9a-f]{32}$')
        a['host'] = 'edited'
        self.assertEqual(listener.live_connections()[0]['host'], 'example.invalid')
        for bad in (None, '', [], 'x' * 32, a['id'] + '0'):
            self.assertFalse(listener.close_connection(bad))
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(listener.close_connection, [a['id']] * 2))
        self.assertCountEqual(results, [True, False])
        self.assertEqual(first.read(), b'')
        self.assertEqual(listener.gateway.pool.active_for(self.proxy), 1)
        other.sendall(b'abc')
        self.assertEqual(second.read(3), b'abc')
        row, = listener.live_connections()
        self.assertEqual((row['id'], row['bytes_up'], row['bytes_down']), (b['id'], 8, 8))
        self.assertGreaterEqual(row['duration_ms'], b['duration_ms'])
        self.assertTrue(listener.close_connection(b['id']))
        self.assertFalse(listener.live_connections())
        self.assertFalse(listener.gateway.pool.active)
        self.assertFalse(budget._active)
        self.assertEqual(budget.remaining_bytes, 974)
        snap = listener.gateway.traffic_snapshot(include_proxies=True)
        self.assertEqual(snap['total'], dict(requests=2, errors=0, bytes_up=13, bytes_down=13))
        self.assertEqual([item['outcome'] for item in snap['recent']], ['stopped', 'stopped'])
        self.assertNotIn('invalid', json.dumps(snap))

    def test_forward_sanitizes_destination_and_never_adds_live_data_to_status_or_metrics(self):
        listener = self.start()
        # Credentials in the target are refused before contacting an upstream.
        # The refusal must not echo them or create a live connection.
        _, rejected = self.request(listener,
            b'GET http://secret@fake.invalid:8080/private HTTP/1.1\r\nHost: hidden.invalid\r\n\r\n')
        refusal = rejected.read()
        self.assertIn(b' 400 ', refusal)
        self.assertNotIn(b'secret', refusal)
        self.assertNotIn(b'fake.invalid', refusal)
        self.assertFalse(listener.live_connections())
        for authority, expected in [('MiXeD.invalid:8080', 'mixed.invalid'), ('ExAmPle.invalid.:8080', 'example.invalid')]:
            payload = (f'GET http://{authority}/secret?private=1 HTTP/1.1\r\n'
                       'Host: hidden.invalid\r\nX-Marker: secret-header\r\n\r\n').encode()
            _, reader = self.request(listener, payload)
            self.assertIn(b' 200 ', reader.readline())
            row, = listener.live_connections()
            self.assertEqual(set(row), FIELDS)
            self.assertEqual((row['host'], row['port'], row['transport']), (expected, 8080, 'http'))
            for marker in ('secret', 'private=', 'hidden.invalid', 'fake.invalid'):
                self.assertNotIn(marker, json.dumps(row))
            public = json.dumps(listener.state()) + json.dumps(listener.gateway.traffic_snapshot())
            for path in ('/status', '/metrics'):
                _, response = self.request(listener, f'GET {path} HTTP/1.1\r\n\r\n'.encode())
                public += response.read().decode()
            self.assertNotIn('invalid', public.lower())
            self.assertNotIn(row['id'], public)
            self.assertTrue(listener.close_connection(row['id']))

    def test_listener_restart_cannot_reuse_an_old_id(self):
        old = self.start()
        self.tunnel(old)
        previous, = old.live_connections()
        old.close()
        self.assertEqual(old.live_connections(), [])
        self.assertFalse(old.close_connection(previous['id']))
        self.assertFalse(old.gateway._live)
        new = self.start()
        self.tunnel(new)
        self.assertFalse(new.close_connection(previous['id']))
        current, = new.live_connections()
        self.assertNotEqual(current['id'], previous['id'])
        self.assertTrue(new.close_connection(current['id']))

    def test_refused_handshake_and_session_cap_leave_no_live_destination(self):
        listener = self.start(max_session=.3)
        _, refused = self.request(listener, b'CONNECT refused.invalid:443 HTTP/1.1\r\n\r\n')
        self.assertIn(b' 502 ', refused.read())
        self.assertEqual(listener.live_connections(), [])
        self.assertFalse(listener.gateway.pool.active)
        _, reader = self.tunnel(listener)
        current, = listener.live_connections()
        self.assertEqual(reader.read(), b'')
        self.assertFalse(listener.close_connection(current['id']))
        self.assertEqual(listener.live_connections(), [])
        self.assertFalse(listener.gateway.pool.active)
        self.assertEqual(listener.gateway.traffic_snapshot()['recent'][0]['outcome'], 'stopped')

    def test_only_canonical_endpoints_and_valid_hosts_are_revealed(self):
        self.assertEqual(gateway._relay_exit('socks5://[2001:0db8::1]:8080'), 'socks5://[2001:db8::1]:8080')
        for authority in ('user:secret@host.test', 'host.test/path', 'host.test?secret',
                          'host.test#secret', 'bad\nname', 'bad%40name', '127.1'):
            self.assertIsNone(gateway._relay_exit('http://' + authority + ':8080'))
            self.assertIsNone(gateway._relay_destination('http', authority, 80, None)['host'])

    def test_late_timeout_cannot_cancel_after_control_returns(self):
        listener = self.start()
        self.tunnel(listener)
        entry, = listener.live_connections()
        stalled, release = threading.Event(), threading.Event()

        def hold():
            stalled.set()
            release.wait(3)

        listener.loop.call_soon_threadsafe(hold)
        try:
            self.assertTrue(stalled.wait(1))
            with patch.object(gateway, 'LIVE_CONTROL_TIMEOUT', .05):
                with self.assertRaises(TimeoutError):
                    listener.close_connection(entry['id'])
        finally:
            release.set()
        self.assertEqual(listener.live_connections()[0]['id'], entry['id'])
        self.assertTrue(listener.close_connection(entry['id']))

    def test_early_result_timeout_marks_cancelled_before_cancel(self):
        listener = self.start()
        self.tunnel(listener)
        entry, = listener.live_connections()
        stalled, release, futures = threading.Event(), threading.Event(), []
        real_submit = gateway.asyncio.run_coroutine_threadsafe

        def fail(timeout=None):
            raise TimeoutError

        def cancel():
            release.set()
            try:
                futures[0].result(2)
            except TimeoutError:
                pass
            return False

        def early_timeout(coro, loop):
            futures.append(real_submit(coro, loop))
            return SimpleNamespace(result=fail, cancel=cancel)

        listener.loop.call_soon_threadsafe(lambda: (stalled.set(), release.wait(3)))
        try:
            self.assertTrue(stalled.wait(1))
            with patch.object(gateway.asyncio, 'run_coroutine_threadsafe', side_effect=early_timeout):
                with self.assertRaises(TimeoutError):
                    listener.close_connection(entry['id'])
        finally:
            release.set()
        self.assertTrue(futures[0].done())
        self.assertIsInstance(futures[0].exception(0), TimeoutError)
        self.assertEqual(listener.live_connections()[0]['id'], entry['id'])
        self.assertTrue(listener.close_connection(entry['id']))

    def test_private_exit_hidden_and_provider_slot_reusable(self):
        endpoint = SimpleNamespace(canonical=f'http://provider.invalid:{self.port}', scheme='http', port=self.port)
        listener = personal_gateway.PersonalListener(self.home, endpoint, SimpleNamespace(id='synthetic'),
                                                    object(), None, provider_limit=1)
        self.addCleanup(listener.close)
        with patch.object(personal_gateway.personal_check, 'resolve_address', return_value=HOST), \
                patch.object(listener.gateway, '_read_access', return_value=None):
            for _ in range(2):
                self.tunnel(listener, 'target.invalid:443')
                row, = listener.live_connections()
                self.assertIsNone(row['exit'])
                self.assertNotIn('provider', json.dumps(row))
                self.assertTrue(listener.close_connection(row['id']))
                self.assertFalse(listener.gateway.pool.active)
                self.assertEqual(listener.slots._clients, 0)

    def test_socks_and_group_rule_types(self):
        policy = route_policy.Policy(dict(schema=1, rules=[
            dict(match=pattern, action='allow') for pattern in ('a.domain.invalid', '*.domain.invalid', '2001:db8::/32')]))

        class Group(gateway.Pool):
            route_policy = policy

        listener = self.start(pool_factory=Group, max_per_proxy=1)
        for authority, expected in [('a.domain.invalid:443', 'exact'), ('b.domain.invalid:443', 'suffix')]:
            self.tunnel(listener, authority)
            row, = listener.live_connections()
            self.assertEqual(row['rule'], expected)
            self.assertTrue(listener.close_connection(row['id']))
        address = socket.inet_pton(socket.AF_INET6, '2001:db8::5')
        sock, reader = self.request(listener, b'\x05\x01\x00\x05\x01\x00\x04' + address + b'\x01\xbb')
        self.assertEqual(reader.read(12), b'\x05\x00\x05\x00\x00\x01' + bytes(6))
        sock.sendall(b'test')
        self.assertEqual(reader.read(4), b'test')
        row, = listener.live_connections()
        self.assertEqual((row['transport'], row['host'], row['rule']), ('socks5', '2001:db8::5', 'cidr'))
        sock.shutdown(socket.SHUT_WR)
        self.assertEqual(reader.read(), b'')
        self.assertEqual(listener.live_connections(), [])
        self.assertFalse(listener.gateway.pool.active)
        self.assertFalse(listener.close_connection(row['id']))
        self.tunnel(listener, 'a.domain.invalid:443')
        replacement, = listener.live_connections()
        self.assertNotEqual(replacement['id'], row['id'])
        self.assertTrue(listener.close_connection(replacement['id']))
