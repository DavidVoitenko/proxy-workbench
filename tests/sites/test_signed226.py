"""A second pinned listener for the owner's single signed GET, entirely on loopback."""
import asyncio
import base64
from functools import partial
import os
import ssl
import threading
import unittest
from unittest.mock import Mock, patch

import httpcore
import httpx

from proxy_workbench.gateway import client_adapters as clients
from proxy_workbench.sites import owner_fetch, web_bot_auth
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.gateway_support import write_export
from tests.gateway.test_group_network_lab import _free_port
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_directhar199 as pair, test_fetch_recovery170 as recovery
from tests.sites import test_owner_fetch_pause131 as pause, test_web_bot_https as wire


class BackupServer(LocalHTTPServer):
    @property
    def answers(self):
        return self.all_responses.answers


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class SignedFailover(unittest.TestCase):
    post = pair.CompareGroups.post
    fail_connect = recovery.FetchRecovery.fail_connect

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FAILOVER='1',
                                     PROXY_WORKBENCH_FETCH_FEEDBACK='1', PROXY_WORKBENCH_FETCH_EXIT_TAG='1'))
        pair.CompareGroups.setUp(self)
        # Two independent loopback upstreams serve the same synthetic page.
        other = self.backup = self.enterContext(BackupServer(('127.0.0.1', 0), wire._Gateway))
        other.tls, other.lock = self.server.tls, self.server.lock
        other.status_requests, other.tunnels, other.requests = [], self.server.tunnels, self.server.requests
        other.all_responses = self.server
        thread = threading.Thread(target=other.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(other.shutdown)
        self.endpoints = [f'http://127.0.0.1:{s.server_port}' for s in (self.server, other)]
        write_export(self.home/'desktop', self.endpoints, country='DE', generation='.generation-bbbbbbbb')
        self.configure([self.endpoints[0]], [self.endpoints[1]])
        self.primary = self.manager.fetch_binding(self.body['group'])
        self.options = dict(retries=2, failover_group=self.other, preset='health')
        self.first, self.second = ('127.0.0.1', self.primary.port), ('127.0.0.1', self.port)
        self.secondary = self.manager.fetch_binding(self.other, country='DE')

    def configure(self, first, second):
        groups = self.body['group'], self.other
        for group in groups:
            self.manager.action(dict(action='stop', id=group))
        for group, rows in zip(groups, (first, second)):
            self.manager.action(dict(action='save', id=group, members=rows))
        for group in groups:
            self.manager.action(dict(action='start', id=group))

    def test_distinct_upstreams_and_exit_report_with_a_local_tcp_refusal(self):
        # Let the OS refuse one connection to a closed loopback port that it
        # does not hand out by itself. A port bound without a listener is no
        # substitute: macOS leaves it unanswered for 8 seconds, the whole
        # deadline of a fetch. No HTTP, TCP or TLS responses are fabricated.
        closed = _free_port()
        original = httpcore.AnyIOBackend.connect_tcp
        seen, calls = [], []
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        expected = self.directory['keys'][0]['kid']
        target = self.target

        class Echo(tls._QuietHandler):
            def do_GET(self):
                peer = self.connection.getpeername()[0]
                key = verifier.verify('GET', target, list(self.headers.items()))
                seen.append((self.server.server_port, self.path, peer, key))
                self.send_response(200)
                self.send_header('X-Workbench-Client-IP', peer)
                self.send_header('Content-Type', 'text/plain')
                self.send_header('Content-Length', '5')
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(b'ready')

        async def unavailable(backend, host, port, **kwargs):
            calls.append((host, port))
            actual = closed if (host, port) == self.first else port
            return await original(backend, host, actual, **kwargs)

        with patch.object(tls, '_EchoHandler', Echo):
            baseline = self.post(**self.options, include_exit_ip=True).json()
            with patch.object(httpcore.AnyIOBackend, 'connect_tcp', unavailable):
                response = self.post(**self.options, include_exit_ip=True)
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(calls, [self.first, self.second])
        self.assertFalse(baseline['failover_used'])
        self.assertTrue(result['failover_used'])
        self.assertEqual((baseline['attempts'], result['attempts']), (1, 2))
        self.assertEqual(len(self.server.tunnels), 2)
        self.assertEqual(seen, [(s.server_port, '/ready', '127.0.0.1', expected) for s in (self.server, self.backup)])
        for answer in (baseline, result):
            self.assertEqual(answer['status'], 200)
            self.assertEqual(answer['exit_ip'], '127.0.0.1')
            self.assertEqual(answer['headers']['content-type'], 'text/plain')
            self.assertEqual(base64.b64decode(answer['body_base64']), b'ready')

    def test_unrestricted_or_overlapping_selections_cannot_supply_failover(self):
        for members in (None, self.endpoints):
            self.configure([self.endpoints[0]], members)
            reply = self.post(**self.options)
            self.assertEqual(reply.json()['code'], 'group_changed')
            self.assertFalse(self.server.tunnels)

    def test_scoped_post_uses_one_tunnel_and_one_signed_get(self):
        calls = self.fail_connect()
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as client:
            body = dict(self.body, **self.options, include_exit_ip=True)
            self.assertEqual(client.post('/api/fetch', json=body).status_code, 403)
            auth = {'X-Workbench-Fetch-Token': self.capability}
            with patch.object(self.manager, 'fetch_binding', wraps=self.manager.fetch_binding) as lookup:
                reply = client.post('/api/fetch', headers=auth, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        result = reply.json()
        self.assertEqual((result['status'], result['attempts'], result['exit_ip']), (200, 2, '192.0.2.77'))
        self.assertIs(result['failover_used'], True)
        self.assertEqual(calls, [self.first, self.second])
        self.assertEqual([(c.args[0], c.kwargs['country']) for c in lookup.call_args_list],
                         [(self.body['group'], 'DE'), (self.other, 'DE')] * 2)
        self.assertEqual([path for path, _ in self.server.tunnels], ['echo.example.test:443'])
        (path, fields), = self.server.requests
        self.assertEqual(path, '/ready')
        self.assertEqual(httpx.Headers(fields)['X-Workbench-Marker'], 'probe-a')
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertEqual(verifier.verify('GET', self.target, list(fields.items())), self.directory['keys'][0]['kid'])
        for secret in (self.body['group'], self.other, self.primary.route_binding, self.secondary.route_binding,
                       self.capability):
            self.assertNotIn(secret, reply.text + repr((self.server.requests, self.server.tunnels)))

    def test_opt_in_and_incompatible_requests(self):
        def attempt(**changes):
            return self.post(**{**self.options, **changes})

        for value in (True, None, [], 'not-an-id'):
            self.assertEqual(attempt(failover_group=value).status_code, 400)
        for fields in (dict(retries=0), dict(retries=3), dict(record_har=True), dict(compare_group=self.other),
                       dict(save_session=True), dict(fixture_sha256='f' * 64), dict(repeat_scope='0' * 64)):
            self.assertEqual(attempt(**fields).status_code, 400)
        for fields in (dict(failover_group=self.body['group']), dict(group=self.other),
                       dict(failover_group='f' * 16), dict(url=self.target + '/other')):
            self.assertEqual(attempt(**fields).status_code, 403)
        for setting in (dict(PROXY_WORKBENCH_FETCH_FAILOVER=''), dict(PROXY_WORKBENCH_FETCH_FAILOVER='yes'),
                        dict(PROXY_WORKBENCH_FETCH_COMPARE_GROUP='')):
            with patch.dict(os.environ, setting), patch.object(
                    self.desktop.app, 'owner_fetch', owner_fetch.OwnerFetch.configured(self.home / 'desktop')):
                self.assertEqual(attempt().status_code, 403)
        self.assertEqual(attempt(country='FR').status_code, 409)
        self.manager.action(dict(action='stop', id=self.other))
        self.assertEqual(attempt().status_code, 409)
        self.assertFalse(self.server.tunnels)
        calls = self.fail_connect()
        result = self.post(retries=1).json()
        self.assertEqual((result['status'], result['attempts']), (200, 2))
        self.assertNotIn('failover_used', result)
        self.assertEqual(calls, [self.first, self.first])

    def test_shared_budget_and_no_switch_back(self):
        calls = self.fail_connect(3)
        self.assertEqual(self.post(**self.options).json(),
                         dict(code='fetch_failed', attempts=3, failover_used=True))
        self.assertEqual(calls, [self.first, self.second, self.second])
        self.assertFalse(self.server.tunnels)

    def test_approval_revoked_between_attempts(self):
        calls = self.fail_connect(on_failure=lambda: setattr(self.service, '_compare_group', None))
        self.assertEqual(self.post(**self.options).json(), dict(code='scope_refused', attempts=1, failover_used=False))
        self.assertEqual(calls, [self.first])
        self.assertFalse(self.server.tunnels)

    def test_second_listener_replaced_between_attempts(self):
        def replace():
            for action in ('stop', 'start'):
                self.manager.action(dict(action=action, id=self.other))

        calls = self.fail_connect(on_failure=replace)
        self.assertEqual(self.post(**self.options).json(), dict(code='group_changed', attempts=1, failover_used=False))
        self.assertEqual(calls, [self.first])
        self.assertFalse(self.server.tunnels)

    def test_readiness_ambiguous_transport_tls_and_connect_refusal_are_terminal(self):
        calls = self.fail_connect(0)
        with patch.object(clients._Gateway, 'available', side_effect=clients.GatewayError('offline', 'private')):
            self.assertEqual(self.post(**self.options).json(), dict(code='fetch_failed', attempts=0, failover_used=False))
        failure = dict(code='fetch_failed', attempts=1, failover_used=False)
        with patch.object(httpx.AsyncClient, 'send', side_effect=httpx.ConnectError('private')) as send:
            self.assertEqual(self.post(**self.options).json(), failure)
            send.assert_awaited_once()
        with patch.object(ssl, 'create_default_context', return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.assertEqual(self.post(**self.options).json(), failure)

        def refuse(handler):
            handler.server.tunnels.append((handler.path, {}))
            handler.send_error(403)
        with patch.object(wire._Gateway, 'do_CONNECT', refuse):
            self.assertEqual(self.post(**self.options).json(), failure)
        self.assertEqual(calls, [self.first, self.first])
        self.assertEqual(len(self.server.tunnels), 2)
        self.assertFalse(self.server.requests)

    def test_site_refusal_and_uncertain_get_never_retry(self):
        calls = self.fail_connect(0)
        self.server.answers = [(0, b''), (403, b'private'), (500, b'private'), (503, b'private')]
        self.assertEqual(self.post(**self.options).json(), dict(code='fetch_failed', attempts=1, failover_used=False))
        for status in (403, 500, 503):
            reply = self.post(**self.options)
            self.assertEqual(reply.json(), dict(status=status, attempts=1, failover_used=False,
                                                 headers={}, body_base64='', bytes=0))
        self.assertIn('Retry-After', reply.headers)
        self.assertEqual(self.post(**self.options).status_code, 429)
        self.assertEqual(calls, [self.first] * 4)
        self.assertEqual(len(self.server.tunnels), 4)
        self.assertEqual(len(self.server.requests), 4)

    def test_refusal_on_secondary_pauses_both(self):
        calls = self.fail_connect()
        self.server.answers = [(429, b'private')]
        reply = self.post(**self.options, request_receipt=True)
        self.assertEqual(reply.json(), dict(status=429, attempts=2, failover_used=True, headers={}, body_base64='', bytes=0))
        for options in ({}, self.options):
            self.assertEqual(self.post(**options).status_code, 429)
        self.assertEqual(calls, [self.first, self.second])
        self.assertEqual(len(self.server.requests), 1)

    def test_receipt_tag_interruptions_and_longer_listener_pause_follow_actual_route(self):
        clock = self.enterContext(patch.object(owner_fetch, 'time', pause._Clock()))
        self.server.answers = [(200, b'primary'), (200, b'truncated')] + [(200, b'ok')] * 4
        primary = self.post(**self.options, request_receipt=True).json()
        self.assertIs(primary['failover_used'], False)
        original = httpcore.AnyIOBackend.connect_tcp
        calls = []

        async def fail_primary(backend, host, port, **kwargs):
            calls.append((host, port))
            if port == self.primary.port:
                raise httpcore.ConnectError('synthetic failure')
            return await original(backend, host, port, **kwargs)

        for index in range(4):
            calls.clear()
            with patch.object(httpcore.AnyIOBackend, 'connect_tcp', fail_primary):
                result = self.post(**self.options, request_receipt=True).json()
            self.assertEqual(calls, [self.first, self.second])
            self.assertIs(result['failover_used'], True)
            if index == 0:
                self.assertNotIn('receipt', result)
                continue
            self.assertNotEqual(primary['exit_tag'], result['exit_tag'])
            report = dict(receipt=result['receipt'], feedback='incomplete', diagnostics=True)
            diagnostics = self.desktop.client.post('/api/fetch', json=report).json()['diagnostics']
            self.assertEqual(diagnostics['exit_tag'], result['exit_tag'])
            self.assertEqual(diagnostics['reports']['incomplete'], index)
            self.assertEqual(diagnostics['interrupted_reads'], 1)
            blocked = self.post(**self.options)
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.headers['Retry-After'], '900' if index == 3 else '300')
            clock.now += 300
        self.assertEqual(self.post(**self.options).headers['Retry-After'], '600')
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(len(self.server.requests), 6)

    def test_new_listener_pause_and_expired_deadline_stop_before_switch(self):
        route = owner_fetch._route(wire.ORIGIN, self.secondary)
        clock = self.enterContext(patch.object(owner_fetch, 'time', pause._Clock()))
        calls = self.fail_connect(2, on_failure=lambda: self.service._listener_pauses.update({route: clock.now + 95}))
        blocked = self.post(**self.options)
        self.assertEqual(blocked.headers['Retry-After'], '95')
        self.assertEqual(blocked.json(), dict(code='service_pause', attempts=1, failover_used=False))
        self.service._listener_pauses.clear()
        fetch = partial(owner_fetch.fetch, timeout=.5)
        slow = Mock(wraps=asyncio)
        slow.sleep = lambda _: asyncio.sleep(2)
        with patch.object(owner_fetch, 'asyncio', slow), patch.object(owner_fetch, 'fetch', fetch):
            self.assertEqual(self.post(**self.options).json(), dict(code='timeout', attempts=1, failover_used=False))
        self.assertEqual(calls, [self.first] * 2)
        self.assertFalse(self.server.tunnels)
