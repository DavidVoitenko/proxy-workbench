"""Recovery through the private desktop actions with synthetic provider replies."""
from dataclasses import replace
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from tests.proxies.own import test_decodo196 as decodo, test_providerfirst213 as recovery, test_proxyseller as seller
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_restart171 import PHRASE
from tests.proxies.own.test_providerfirst213 import CATALOG, TAG, USERS, catalog, users


class EncryptedRefresh(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.now = 1800000000
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.requests, self.replies = [], []
        self.open_desk()
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.sync.transport = httpx.MockTransport(self.respond)

    def restart(self):
        self.desk.close()
        self.open_desk()
        self.desk.handle('vault-unlock', dict(password=PHRASE))

    def respond(self, request):
        self.assertEqual(request.method, 'GET')
        self.assertNotIn('cookie', request.headers)
        if self.source == 'decodo':
            path = request.url.path
            self.assertIn(path, (USERS, CATALOG))
            self.assertEqual(str(request.url), 'https://api.decodo.com' + path)
            self.assertEqual(request.headers.get('authorization'), decodo.KEY if path == USERS else None)
        else:
            path = 'seller'
            self.assertEqual(str(request.url), provider_lists.SELLER_BASE + seller.KEY + '/proxy/list')
            self.assertNotIn('authorization', request.headers)
        self.requests.append((path, request.headers.get('if-none-match')))
        reply = self.replies.pop(0)
        return reply() if callable(reply) else reply

    def call(self, action, **params):
        reply = self.desk.handle('provider-' + action, dict(source=self.source, storage='file', **params))
        for marker in (decodo.KEY, decodo.LOGIN, decodo.PASSWORD, TAG, seller.KEY, seller.PASSWORD):
            self.assertNotIn(marker, str(reply))
        return reply

    def connect(self, source='decodo', **schedule):
        self.source = source
        if source == 'decodo':
            self.replies.extend([users(1), catalog()])
            form = decodo.FORM
        else:
            self.replies.append(httpx.Response(200, json=seller.account(seller.record(1))))
            form = dict(key=seller.KEY)
        self.call('connect', ticket=self.call('preview', **form)['ticket'], confirm=True, **schedule)
        self.requests.clear()
        self.original = self.desk.handle('list', {})['items']

    def failure(self, code, *replies):
        self.replies.extend(replies)
        with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
            self.call('refresh')
        self.assertFalse(self.replies)
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        if self.source == 'decodo':
            self.assertEqual(self.call('status')['usage_gb']['used'], 1)

    def interrupt(self, **headers):
        self.failure('provider_unavailable', users(2, **headers), httpx.Response(503))

    def test_restart_waits_then_rechecks_gateway_before_authenticated_read(self):
        self.connect(automatic=True, interval_minutes=15)
        self.failure('provider_rate', users(2, ETag=TAG), httpx.Response(503, headers={'Retry-After': '1210'}))
        sealed, = self.desk._db['file'].execute('SELECT sealed FROM provider_decodo_gateway').fetchone()
        for marker in (decodo.KEY, decodo.LOGIN, decodo.PASSWORD, TAG):
            self.assertNotIn(marker.encode(), sealed + (self.home / 'personal.pwv').read_bytes())
        self.restart()
        self.now += 1209
        self.failure('provider_rate')
        self.now += 1
        self.replies.extend([catalog(), httpx.Response(304, headers={'ETag': TAG})])
        recovery.DecodoRecovery.tick(self)
        self.assertEqual(self.requests, [(USERS, None), (CATALOG, None), (CATALOG, None), (USERS, TAG)])
        self.assertEqual(self.call('status')['usage_gb']['used'], 2)
        self.restart()
        self.replies.extend([users(3), catalog()])
        self.assertEqual(self.call('refresh')['usage_gb']['used'], 3)
        self.assertEqual(self.requests[-2:], [(USERS, None), (CATALOG, None)])

    def test_rejected_tag_is_revoked_before_rate_limited_fallback(self):
        self.connect()
        self.interrupt(ETag=TAG)
        self.restart()
        self.failure('provider_rate', catalog(), httpx.Response(412), httpx.Response(429))
        self.assertEqual(self.requests[-2:], [(USERS, TAG), (USERS, None)])
        self.restart()
        self.failure('provider_rate')
        self.now += 3600
        self.replies.extend([catalog(), users(4)])
        self.assertEqual(self.call('refresh')['usage_gb']['used'], 4)
        self.assertEqual(self.requests[-2:], [(CATALOG, None), (USERS, None)])

    def test_ambiguous_304_never_commits_the_old_reading_or_retries_twice(self):
        self.connect()
        for headers in ({'Content-Length': '1'}, {'Content-Encoding': 'gzip'}, {'Content-Range': 'bytes 0-2/4'}):
            self.interrupt(ETag=TAG)
            self.failure('provider_format', catalog(), httpx.Response(304, headers={'ETag': TAG, **headers}),
                         httpx.Response(304, headers={'ETag': TAG}))
            self.assertEqual(self.requests[-2:], [(USERS, TAG), (USERS, None)])
        self.interrupt(ETag=TAG)
        self.failure('decodo_exhausted', catalog(), httpx.Response(412), users(10))

    def test_interrupted_replacement_body_cannot_revive_old_tag(self):
        def broken():
            yield b'['
            raise httpx.ReadError(decodo.KEY)

        self.connect()
        self.interrupt(ETag=TAG)
        self.failure('provider_unavailable', catalog(), httpx.Response(200, content=broken()))
        self.restart()
        self.replies.extend([catalog(), users(3)])
        self.assertEqual(self.call('refresh')['usage_gb']['used'], 3)
        self.assertEqual(self.requests[-2:], [(CATALOG, None), (USERS, None)])

    def test_corrupt_or_rebound_checkpoint_stops_before_get(self):
        self.connect()
        for cause in ('corrupt', 'access'):
            self.interrupt(ETag=TAG)
            conn = self.desk._db['file']
            if cause == 'corrupt':
                conn.execute('UPDATE provider_decodo_gateway SET sealed=zeroblob(30)')
            else:
                conn.execute('UPDATE personal SET revision=revision+1')
                conn.execute('UPDATE accesses SET access_revision=access_revision+1')
                self.original = self.desk.handle('list', {})['items']
            self.restart()
            before = len(self.requests)
            self.failure('provider_conflict')
            self.assertEqual(len(self.requests), before)

    def test_changed_key_revision_during_gateway_read_prevents_authenticated_retry(self):
        def rotate():
            ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
            vault = self.desk._file
            vault.stage(ref, replace(vault.get(ref), revision=2))
            vault.mark_ready(ref)
            return catalog()

        self.connect()
        self.interrupt(ETag=TAG)
        self.failure('provider_conflict', rotate)
        self.assertEqual(self.requests, [(USERS, None), (CATALOG, None), (CATALOG, None)])

    def test_seller_additions_only_can_still_refresh_on_schedule(self):
        self.connect('proxyseller', automatic=True)
        self.now += 3600
        self.replies.append(httpx.Response(200, json=seller.account(seller.record(1), seller.record(2))))
        recovery.DecodoRecovery.tick(self)
        self.assertEqual(self.requests, [('seller', None)])
        self.assertEqual(len(self.desk.handle('list', {})['items']), 2)
        self.assertFalse(self.call('status').get('error'))

    def test_seller_partial_or_stale_response_cannot_replace_a_reused_id(self):
        self.connect('proxyseller', automatic=True)
        changed = seller.account(seller.record(1, password='synthetic-replacement'))
        for reply in (httpx.Response(304), httpx.Response(200, json=changed, headers={'Link': '<next>'}),
                      httpx.Response(200, json=dict(changed, has_more=True))):
            self.failure('provider_format', reply)
        self.now += 3600
        self.replies.append(httpx.Response(200, json=changed))
        recovery.DecodoRecovery.tick(self)
        self.assertEqual(self.call('status')['error'], 'provider_reduced')
        self.failure('provider_rate', httpx.Response(429))
        self.restart()
        self.failure('provider_rate')
        self.now += 3600
        self.replies.append(httpx.Response(200, json=changed))
        plan = self.call('refresh')
        self.assertTrue(plan['review'])
        self.assertEqual((plan['changed'], plan['removed']), (1, 0))
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertEqual(self.call('apply', ticket=plan['ticket'], confirm=True)['changed'], 1)
        self.assertNotEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertEqual(self.requests, [('seller', None)] * 6)
