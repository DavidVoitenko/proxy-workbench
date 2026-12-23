"""Match a private delivery to the live TCP tunnel of the signed GET."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import socket
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.sites import owner_fetch_har, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_retention203 as sessions, test_web_bot_https as wire
from tests.support.gateway_support import write_export
from tests.sites.test_owner_fetch_gui import ROUTE


def _pair(result):
    return dict(client_session=result['client_session'], delivery_id=result['delivery']['delivery_id'])


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class DeliveryEndpoint(unittest.TestCase):
    request = sessions.PrivateDelivery.request

    def start(self, setting='1'):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_UPSTREAM=setting))
        sessions.PrivateDelivery.setUp(self)
        self.manager = self.desktop.app.groups()
        self.group = self.body['group']
        self.listener = self.manager.fetch_binding(self.group).listener

    def assert_endpoint(self, result, port):
        owner_fetch_har.check_layout(result['recording'])
        lookup = dict(_pair(result), include_upstream=True)
        endpoint = f'http://127.0.0.1:{port}'
        expected = dict(endpoint_id=db.endpoint_id(endpoint), protocol='http', host='127.0.0.1', port=port)
        self.assertEqual(self.request(200, **lookup), dict(result['delivery'], upstream=expected))
        self.assertEqual(self.request(200, client_session=result['client_session']), result['delivery'])
        for marker in ('upstream', '127.0.0.1', expected['endpoint_id'], self.capability):
            self.assertNotIn(marker, json.dumps(result))

    def test_authenticated_lookup_matches_one_delivery_and_expires(self):
        self.start()
        first = self.request(200, **self.record)
        self.assert_endpoint(first, self.server.server_port)
        pair = _pair(first)
        lookup = dict(pair, include_upstream=True)
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as client:
            self.assertEqual(client.post(ROUTE, json=lookup).status_code, 403)
            auth = {'X-Workbench-Fetch-Token': self.capability}
            result = client.post(ROUTE, json=lookup, headers=auth)
            self.assertEqual(result.status_code, 200)
            self.assertEqual(result.json()['upstream']['port'], self.server.server_port)
            self.assertNotIn(self.capability, result.text)
        for invalid in (False, 1, 'true', None):
            self.request(400, **pair, include_upstream=invalid)
        self.request(400, **lookup, feedback='unavailable')
        self.request(400, **lookup, upstream='user:secret@host')
        self.request(400, **lookup, **self.record)
        self.request(400, client_session=pair['client_session'], include_upstream=True)
        self.assertEqual(len(self.server.requests), 1)
        second = self.request(200, **self.record, **pair)
        self.request(403, **lookup)
        self.manager.action(dict(action='stop', id=self.group))
        self.assert_endpoint(second, self.server.server_port)
        self.clock.now += 120
        self.request(403, **_pair(second), include_upstream=True)
        self.assertEqual(len(self.server.requests), 2)

    def test_opt_in_is_read_at_startup(self):
        self.start('true')
        os.environ['PROXY_WORKBENCH_FETCH_UPSTREAM'] = '1'
        with patch.object(self.listener, 'tunnel_endpoint', side_effect=AssertionError('no observation')):
            first = self.request(200, **self.record)
        self.request(403, **_pair(first), include_upstream=True)
        self.assertEqual(len(self.server.requests), 1)

    def test_missing_or_unsafe_evidence_and_refusal(self):
        self.start()
        for value in (None, 'http://user:secret@host.test:80', 'http://host.test:80/?secret'):
            with patch.object(self.listener, 'tunnel_endpoint', return_value=value):
                result = self.request(200, **self.record)
            self.request(409, **_pair(result), include_upstream=True)
            self.assertNotIn('secret', repr((self.desktop.app.owner_fetch._receipts, result)))
        self.server.status = 429
        refused = self.request(200, **self.record, **_pair(result))
        self.assertEqual(set(refused), {'log'})
        self.request(403, **_pair(result), include_upstream=True)
        self.request(429, **self.record)
        self.assertEqual(len(self.server.tunnels), 4)
        self.assertEqual(len(self.server.requests), 4)

    def test_simultaneous_tunnels_same_port_and_destination(self):
        self.start()
        servers = [self.server]
        for _ in range(2):
            other = tls.ExitSampleTLSTests._serve(self, [])
            other.status, other.addresses = self.server.status, self.server.addresses
            other.truncated, other.delay = False, None
            servers.append(other)
        write_export(self.home / 'desktop', [f'http://127.0.0.1:{s.server_port}' for s in servers],
                     generation='.generation-bbbbbbbb', country='DE')
        self.listener.gateway.pool.refresh()
        entered, release = threading.Event(), threading.Event()
        original = self.listener.tunnel_endpoint

        def competing_tunnel():
            sock = self.enterContext(socket.create_connection(('127.0.0.1', self.listener.port), timeout=3))
            sock.sendall(b'CONNECT echo.example.test:443 HTTP/1.1\r\nHost: echo.example.test:443\r\n\r\n')
            with sock.makefile('rb') as response:
                self.assertIn(b' 200 ', response.readline())

        def pending(*args):
            entered.set()
            if not release.wait(4):
                raise AssertionError('other tunnel never opened')
            return original(*args)

        # The signed request is neither the oldest nor the most recent relay.
        competing_tunnel()
        earlier, = [s for s in servers if s.tunnels]
        with patch.object(self.listener, 'tunnel_endpoint', side_effect=pending), ThreadPoolExecutor(1) as executor:
            future = executor.submit(self.request, 200, **self.record)
            try:
                self.assertTrue(entered.wait(4))
                actual, = [s for s in servers if s.tunnels and s is not earlier]
                competing_tunnel()
                self.assertEqual([len(s.tunnels) for s in servers], [1, 1, 1])
            finally:
                release.set()
            result = future.result(timeout=5)
        self.assert_endpoint(result, actual.server_port)
        self.assertEqual(sum(len(s.requests) for s in servers), 1)
        (path, headers), = actual.requests
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertTrue(verifier.verify('GET', wire.ORIGIN + path, list(headers.items())))
        for text in ('upstream', result['client_session'], result['delivery']['delivery_id'], self.capability):
            self.assertNotIn(text, repr((actual.tunnels, actual.requests)))
