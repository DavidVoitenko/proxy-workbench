"""Verified private service reports through the live Desktop, group and local TLS origin."""
import json
import os
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_ports
from tests.sites import test_receipt221 as delivery, test_retention203 as sessions


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX signing keys')
class EndpointFeedback(unittest.TestCase):
    request = sessions.PrivateDelivery.request
    cli = sessions.PrivateDelivery.cli

    def start(self, enabled='1', address='1'):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_ROUTE_FEEDBACK=enabled,
                                     PROXY_WORKBENCH_FETCH_EXIT_IP=address))
        delivery.DeliveryEndpoint.start(self)
        self.enterContext(patch.object(group_ports, 'time', self.clock))

    def connect(self, host):
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as sock:
            sock.sendall(f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n'.encode('ascii'))
            with sock.makefile('rb') as response:
                return int(response.readline().split()[1])

    def test_exact_upstream_and_service_peer_without_a_second_get(self):
        self.start()
        result = self.request(200, **self.record, remember_exit_ip=True)
        pair = delivery._pair(result)
        self.assertNotIn('2001:db8', str(result).lower())
        self.assertNotIn('2001:db8', repr(self.desktop.app.owner_fetch._receipts).lower())
        self.assertNotIn('exit_ip', self.request(200, **pair, include_upstream=True))
        self.assertNotIn('upstream', self.request(200, **pair, include_exit_ip=True))
        exact = self.request(200, **pair, include_upstream=True, include_exit_ip=True)
        self.assertEqual(exact['upstream']['port'], self.server.server_port)
        self.assertEqual(exact['exit_ip'], '2001:db8::2')
        self.assertEqual(exact['exit_ip_source'], 'response_header:x-workbench-client-ip')
        self.assertEqual(len(self.server.requests), 1)
        self.request(400, **pair, include_exit_ip=1)
        self.request(400, **self.body, remember_exit_ip=True)
        next_result = self.request(200, **self.record, **pair)
        self.request(403, **pair, include_exit_ip=True)
        self.request(409, **delivery._pair(next_result), include_exit_ip=True)
        self.server.addresses *= 2
        bad = self.request(200, **self.record, remember_exit_ip=True)
        self.request(409, **delivery._pair(bad), include_exit_ip=True)
        self.assertEqual(len(self.server.requests), 3)

    def test_hold_only_observed_pair_on_all_group_ports_without_retry(self):
        self.start()
        result = self.request(200, **self.record)
        report = dict(**delivery._pair(result), feedback='refused', pause_upstream=True)
        self.request(400, **report, host='other.example.test')
        self.request(400, **dict(report, pause_upstream=1))
        self.request(403, **dict(report, delivery_id='0'*32))
        self.assertEqual(self.request(200, **report),
                         dict(paused=True, scope='endpoint_service', retry_after=900))
        self.request(403, **report)
        self.request(429, **self.body)
        self.assertEqual(self.connect('echo.example.test'), 403)
        self.assertEqual(self.connect('ECHO.EXAMPLE.TEST.'), 403)
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as sock:
            with sock.makefile('rb') as response:
                sock.sendall(bytes((5, 1, 0)))
                self.assertEqual(response.read(2), bytes((5, 0)))
                host = b'echo.example.test'
                sock.sendall(bytes((5, 1, 0, 3, len(host))) + host + (443).to_bytes(2, 'big'))
                self.assertEqual(response.read(2), bytes((5, 2)))
        self.assertFalse(self.manager._service_holds.blocked('http://127.0.0.1:1', 'echo.example.test', 443))
        self.assertEqual(len(self.server.tunnels), 1)
        self.assertEqual(self.connect('sibling.example.test'), 200)
        self.assertEqual(len(self.server.requests), 1)
        for action in ('stop', 'start'):
            self.manager.action(dict(action=action, id=self.group))
        self.listener = self.manager.fetch_binding(self.group).listener
        self.clock.now += 899
        self.assertEqual(self.connect('echo.example.test'), 403)
        self.clock.now += 1
        self.assertEqual(self.connect('echo.example.test'), 200)
        self.assertEqual(len(self.server.tunnels), 3)

    def test_owner_http_headers_and_consumable_report_match_actual_tunnel(self):
        self.start()
        settings = dict(self.body, request_receipt=True, route_headers=True, include_exit_ip=True)
        self.request(400, **dict(settings, request_receipt=False))
        self.request(400, **dict(settings, route_headers=1))
        route = '/api/fetch'
        reply = self.desktop.client.post(route, json=settings)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers['x-workbench-upstream'], f'http://127.0.0.1:{self.server.server_port}')
        self.assertEqual(reply.headers['x-workbench-exit-ip'], '2001:db8::2')
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        self.assertNotIn('observed_proxy', reply.json())
        for _, headers in self.server.requests + self.server.tunnels:
            self.assertTrue({'x-workbench-upstream', 'x-workbench-exit-ip'}.isdisjoint(k.lower() for k in headers))
        report = dict(receipt=reply.json()['receipt'], feedback='refused', pause_upstream=True)
        self.request(400, **report, url=self.target)
        self.request(200, **report)
        self.request(403, **report)
        self.assertEqual(self.connect('echo.example.test'), 403)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(len(self.server.tunnels), 1)

    def test_missing_or_ambiguous_address_never_fills_headers(self):
        self.start()
        route = '/api/fetch'
        body = dict(self.body, request_receipt=True)
        ordinary = self.desktop.client.post(route, json=body)
        self.assertNotIn('x-workbench-upstream', ordinary.headers)
        self.assertNotIn('x-workbench-exit-ip', ordinary.headers)
        self.request(409, receipt=ordinary.json()['receipt'], feedback='refused', pause_upstream=True)
        with patch.object(self.listener, 'tunnel_endpoint', return_value='http://private:secret@localhost:23'):
            rejected = self.desktop.client.post(route, json=dict(body, route_headers=True, include_exit_ip=True))
        self.assertNotIn('x-workbench-upstream', rejected.headers)
        self.assertNotIn('x-workbench-exit-ip', rejected.headers)
        self.assertNotIn('secret@', rejected.text)
        self.server.addresses *= 2
        ambiguous = self.desktop.client.post(route, json=dict(body, route_headers=True, include_exit_ip=True))
        self.assertIn('x-workbench-upstream', ambiguous.headers)
        self.assertNotIn('x-workbench-exit-ip', ambiguous.headers)
        self.server.status = 403
        refusal = self.desktop.client.post(route, json=dict(body, route_headers=True))
        self.assertNotIn('x-workbench-upstream', refusal.headers)
        self.assertNotIn('x-workbench-exit-ip', refusal.headers)
        self.assertEqual(refusal.json()['status'], 403)

    def test_permission_and_stale_route(self):
        self.start('0', '0')
        self.request(403, **self.record, remember_exit_ip=True)
        result = self.request(200, **self.record)
        pair = delivery._pair(result)
        self.request(403, **pair, feedback='refused', pause_upstream=True)
        self.request(403, **pair, include_exit_ip=True)
        self.assertEqual(len(self.server.tunnels), 1)

    def test_replaced_listener_cannot_authorize_a_hold(self):
        self.start()
        pair = delivery._pair(self.request(200, **self.record))
        for action in ('stop', 'start'):
            self.manager.action(dict(action=action, id=self.group))
        self.request(409, **pair, feedback='refused', pause_upstream=True)
        self.listener = self.manager.fetch_binding(self.group).listener
        self.assertEqual(self.connect('echo.example.test'), 200)

    def test_idle_desktop_retires_sensitive_receipts_without_another_request(self):
        from proxy_workbench.sites import owner_fetch

        self.start()
        owner = self.desktop.app.owner_fetch
        with patch.object(owner_fetch, '_RECEIPT_TTL', .25), patch('threading.Timer', side_effect=AssertionError):
            self.request(200, **self.record, remember_exit_ip=True)
            self.assertTrue(owner._receipts)
            self.clock.now += 1
            deadline = time.monotonic() + 4
            while owner._receipts and time.monotonic() < deadline:
                time.sleep(.025)
            self.assertFalse(owner._receipts)
        self.assertEqual(len(self.server.tunnels), 1)

    def test_cli_lookup_and_report_never_write_an_address(self):
        self.start()
        doc = self.home / 'a.har'
        self.cli(0, *self.get, '--output', doc, '--save-session', self.a, '--remember-exit-ip')
        args = ['--session-file', self.a]
        result = self.cli(0, *args, '--include-upstream', '--include-exit-ip')
        self.assertEqual((result['upstream']['port'], result['exit_ip']), (self.server.server_port, '2001:db8::2'))
        self.assertNotIn('exit_ip', self.cli(0, *args))
        self.cli(2, *args, '--report-refused', '--include-upstream')
        self.cli(2, *args, '--report-refused', '--report-unavailable')
        self.assertEqual(self.cli(0, *args, '--report-refused')['scope'], 'endpoint_service')
        self.cli(2, *args, '--include-exit-ip')
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(set(json.loads(self.a.read_text())), {'client_session', 'delivery_id'})
        for f in (doc, self.a):
            self.assertNotIn('2001:db8', f.read_text().lower())
            self.assertNotIn('127.0.0.1', f.read_text())
