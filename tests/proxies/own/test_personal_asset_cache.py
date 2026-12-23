"""One real private listener and a non-forwarding loopback HTTP responder."""
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
import json
import socket
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.proxies.own import (
    desk as personal, blocklist as personal_blocklist, check as personal_check, gateway as personal_gateway,
)
from proxy_workbench.base import route_policy
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_personal_gateway_limits as fixture
from tests.proxies.own.test_provider_limits import PASSED
from tests.support.web_support import ServerFixture


ORIGIN = 'http://static.invalid'
EMPTY = dict(hits=0, entries=0, bytes=0, misses=0)


class PrivateCacheTests(unittest.TestCase):
    # The fixture wraps every test in offline_network, runs an in-memory
    # personal check and pins the sole synthetic upstream to 127.0.0.1.
    setUp = fixture.ListenerLimits.setUp
    add = fixture.ListenerLimits.add
    check = fixture.ListenerLimits.check
    wait = fixture.ListenerLimits.wait

    def connect(self, **options):
        info = self.desk.handle('connect', dict(ids=[self.access], confirm=True, **options))['listener']
        self.listener = self.desk.listener
        self.gateway = self.listener.gateway
        return info

    def counters(self):
        return self.desk.handle('listener-status', {})['listener']['asset_cache']

    def send(self, path='/logo.png', *, host='static.invalid', extra=b''):
        client = self.enterContext(socket.create_connection(('127.0.0.1', self.listener.port), timeout=3))
        client.sendall(f'GET http://{host}{path} HTTP/1.1\r\nHost: {host}\r\n'.encode() + extra + b'\r\n')
        return client

    def upstream_request(self):
        upstream = self.enterContext(self.upstream.accept()[0])
        upstream.settimeout(3)
        data = b''
        while not data.endswith(b'\r\n\r\n'):
            part = upstream.recv(4096)
            self.assertTrue(part)
            data += part
        self.assertIn(b'Proxy-Authorization: Basic ', data)
        return upstream

    def reply(self, upstream, body=b'public-asset', headers=b''):
        with upstream:
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nCache-Control: public, max-age=60\r\n'
                             b'Connection: close\r\nContent-Length: %d\r\n' % len(body) + headers + b'\r\n' + body)

    def read(self, client, code=200):
        with client:
            response = bytearray()
            while chunk := client.recv(4096):
                response.extend(chunk)
        self.assertTrue(response.startswith(b'HTTP/1.1 %d ' % code), response[:64])
        return bytes(response).partition(b'\r\n\r\n')[2]

    def forward(self, body=b'public-asset', headers=b'', **kwargs):
        client = self.send(**kwargs)
        self.reply(self.upstream_request(), body, headers)
        self.assertEqual(self.read(client), body)
        self.wait(active=0)

    def warm(self):
        self.assertEqual(self.connect(asset_cache_origins=[ORIGIN])['asset_cache'], EMPTY)
        self.forward()
        self.assertEqual(self.counters()['entries'], 1)

    def test_explicit_warm_hit_is_local_and_never_crosses_listeners(self):
        self.assertNotIn('asset_cache', self.connect())
        self.forward()
        self.forward(body=b'new')
        self.desk.handle('disconnect', {})
        self.warm()
        previous = self.gateway.asset_cache.config.owner_session
        charged = self.listener.total_bytes()
        count = self.resolve.await_count
        with patch.object(self.gateway.pool, 'reserve', side_effect=AssertionError('unexpected upstream')):
            self.assertEqual(self.read(self.send()), b'public-asset')
        self.assertEqual((self.listener.total_bytes(), self.resolve.await_count), (charged, count))
        snapshot = self.counters()
        self.assertEqual(set(snapshot), set(EMPTY))
        self.assertEqual((snapshot['hits'], snapshot['entries'], snapshot['misses']), (1, 1, 1))
        self.assertGreater(snapshot['bytes'], 0)
        info = json.dumps(self.listener.info())
        for marker in ('static.invalid', '/logo.png', 'public-asset', 'private.invalid', 'private-password', previous):
            self.assertNotIn(marker, info)
        self.desk.handle('disconnect', {})
        self.assertEqual(self.connect(asset_cache_origins=[ORIGIN])['asset_cache'], EMPTY)
        self.assertNotEqual(self.gateway.asset_cache.config.owner_session, previous)
        self.forward(body=b'new-listener')

    def test_bad_origins_fail_before_start_or_reservation(self):
        for value in (None, [], ORIGIN, {}, [False], [ORIGIN, 'http://STATIC.invalid:80'],
                      [f'http://s{i}.invalid' for i in range(9)],
                      *([v] for v in ('http://', 'https://static.invalid', ORIGIN + '/', ORIGIN + '/p',
                                       ORIGIN + '?x', ORIGIN + '#x', 'http://user:pw@static.invalid',
                                       'http://*.invalid', 'http://тест.invalid', ORIGIN + '\n', ORIGIN + ':0'))):
            with self.subTest(value=value), self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.connect(asset_cache_origins=value)
            self.assertIsNone(self.desk.listener)
        self.resolve.assert_not_awaited()
        self.assertFalse(self.desk._db['session'].execute(
            "SELECT name FROM sqlite_master WHERE name='private_gateway_usage'").fetchone())

    def test_sensitive_requests_never_join_or_reuse_an_entry(self):
        self.warm()
        for header in (b'Authorization: Bearer synthetic-token\r\n', b'Cookie: synthetic=value\r\n'):
            first = self.send(extra=header)
            one = self.upstream_request()
            second = self.send(extra=header)
            two = self.upstream_request()
            self.reply(one, b'first-private')
            self.reply(two, b'second-private')
            self.assertEqual(self.read(first), b'first-private')
            self.assertEqual(self.read(second), b'second-private')
        self.forward(host='child.static.invalid')
        self.forward(host='static.invalid:8080')
        self.forward(path='/logo.png?key=private')
        self.forward(path='/other.png', headers=b'Set-Cookie: synthetic=value\r\n')
        self.assertEqual(self.counters()['entries'], 1)
        self.assertEqual(self.read(self.send()), b'public-asset')

    def test_ambiguous_identity_across_open_stores_is_not_pinned(self):
        shadow = self.desk._db['system'] = personal._connect(':memory:')
        self.desk._db['session'].backup(shadow)
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.connect(asset_cache_origins=[ORIGIN])
        self.assertIsNone(self.desk.listener)
        self.resolve.assert_not_awaited()

    def test_desktop_api_never_echoes_cache_configuration(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        self.desk = server.app.personal
        self.desk._factory = lambda: None
        self.access = self.add('Example', 'login')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.check(self.access)
            self.desk.worker.join(3)
        endpoint = '/api/personal/connect'
        body = dict(ids=[self.access], confirm=True, asset_cache_origins=[ORIGIN])
        rejected = server.client.post(endpoint, json=dict(body, asset_cache_origins=[ORIGIN + '/key']))
        self.assertEqual((rejected.status_code, rejected.json()['code']), (400, 'invalid_request'))
        response = server.client.post(endpoint, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['listener']['asset_cache'], EMPTY)
        self.listener = self.desk.listener
        self.forward()
        self.assertEqual(self.read(self.send()), b'public-asset')
        status = server.client.post('/api/personal/listener-status', json={})
        self.assertEqual(status.json()['listener']['asset_cache']['hits'], 1)
        for marker in ('static.invalid', 'owner_session', 'pinned_upstream', 'private-password'):
            self.assertNotIn(marker, rejected.text + response.text + status.text)

    def test_vault_read_does_not_block_loop_or_bypass_a_policy_change(self):
        self.warm()
        entered, release = threading.Event(), threading.Event()
        original = self.gateway.vault.get

        def delayed(ref):
            entered.set()
            release.wait(5)
            return original(ref)

        with patch.object(self.gateway.vault, 'get', delayed):
            waiting = self.send()
            try:
                self.assertTrue(entered.wait(2))
                with socket.create_connection(('127.0.0.1', self.listener.port), timeout=2) as client:
                    client.sendall(b'GET /status HTTP/1.1\r\n\r\n')
                    self.assertIn(b' 200 ', client.recv(128))
                self.gateway.pool.route_policy = route_policy.Policy(dict(schema=1, rules=[]))
            finally:
                release.set()
            self.read(waiting, 403)
        self.assertEqual(self.counters()['hits'], 0)

    def test_vault_lock_revision_and_expiry_prevent_hits(self):
        self.warm()
        vault, access = self.gateway.vault, self.gateway.access
        payload = vault.get(access.secret_ref)
        vault.lock()
        self.read(self.send(), 502)
        self.assertEqual(self.counters()['entries'], 0)
        vault.unlock()
        self.forward()
        with patch.object(vault, 'get', return_value=replace(payload, revision=payload.revision + 1)):
            self.read(self.send(), 502)
        self.assertEqual(self.counters()['entries'], 0)
        self.forward()
        self.gateway.expires = date.today() - timedelta(days=1)
        self.read(self.send(), 502)
        self.assertEqual(self.counters()['hits'], 0)
        self.assertEqual(self.resolve.await_count, 3)

    def test_denylist_reloaded_including_numeric_upstream_rules(self):
        self.warm()
        path = self.home / 'denylist.txt'
        path.write_text(self.gateway.endpoint.canonical + '\n')
        self.read(self.send(), 502)
        path.write_text('')
        self.forward(body=b'new')
        path.write_text('127.0.0.1\n')
        self.read(self.send(), 502)
        self.assertEqual(self.counters()['entries'], 0)
        self.assertEqual(self.counters()['hits'], 0)

    def test_domain_and_route_filters_precede_cache(self):
        self.warm()
        self.gateway._media_filter = personal_gateway.MediaFilter([])
        self.read(self.send(), 403)
        self.gateway._media_filter = None
        self.gateway.pool.route_policy = route_policy.Policy(dict(schema=1, rules=[]))
        self.read(self.send(), 403)
        self.gateway.pool.route_policy = None
        self.gateway._domain_blocklist = personal_blocklist.DomainBlocklistFilter(
            domain_blocklist.Blocklist(block=['static.invalid']))
        self.read(self.send(), 403)
        self.assertEqual(self.counters()['hits'], 0)
        self.assertEqual(self.resolve.await_count, 1)

    def test_revocation_while_waiting_for_a_shared_response(self):
        self.connect(asset_cache_origins=[ORIGIN])
        first = self.send()
        upstream = self.upstream_request()
        waiting = threading.Event()
        original = self.gateway.asset_cache.wait_for_inflight

        async def signal(inflight):
            waiting.set()
            return await original(inflight)

        with patch.object(self.gateway.asset_cache, 'wait_for_inflight', signal):
            second = self.send()
            self.assertTrue(waiting.wait(2))
            self.gateway.vault.lock()
            self.reply(upstream)
            self.assertEqual(self.read(first), b'public-asset')
            self.read(second, 502)
        self.assertEqual(self.counters()['entries'], 0)
        self.assertEqual(self.resolve.await_count, 1)

    def test_exhausted_provider_budget_refuses_warm_response(self):
        self.desk.handle('provider-budget', dict(storage='session', provider='Alpha West',
                                                period='day', limit_bytes=1024, confirm=True))
        self.warm()
        with self.send('/other') as client, self.upstream_request() as upstream:
            self.reply(upstream, b'X' * 2000)
            self.assertLess(len(self.read(client)), 2000)
        self.wait(active=0)
        self.assertTrue(self.listener.info()['provider_budget']['exhausted'])
        self.read(self.send(), 429)
        self.assertEqual(self.counters()['hits'], 0)
