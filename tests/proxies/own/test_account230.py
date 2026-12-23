"""Whole-list retries via Desktop, a temporary encrypted file and offline HTTP."""
from dataclasses import replace
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from tests.proxies.own import test_provider228 as recovery, test_providerfirst213 as timers
from tests.proxies.providers import test_provider_lists as cheap
from tests.proxies.own import test_proxyseller as seller


class FileListRetry(unittest.TestCase):
    setUp = recovery.EncryptedRefresh.setUp
    open_desk = recovery.EncryptedRefresh.open_desk
    restart = recovery.EncryptedRefresh.restart
    failure = recovery.EncryptedRefresh.failure

    def respond(self, request):
        self.assertNotIn('if-none-match', request.headers)
        self.assertNotIn('range', request.headers)
        if self.source == 'proxyseller':
            return recovery.EncryptedRefresh.respond(self, request)
        self.assertEqual(request.method, 'GET')
        self.assertEqual(str(request.url), provider_lists.CHEAP_LIST)
        self.assertEqual(request.headers['X-Api-Key'], cheap.KEY)
        self.assertEqual(request.headers['X-Api-Secret'], cheap.SECRET)
        self.assertNotIn('cookie', request.headers)
        self.requests.append('cheap')
        reply = self.replies.pop(0)
        return reply() if callable(reply) else reply

    def call(self, action, **params):
        result = recovery.EncryptedRefresh.call(self, action, **params)
        for marker in (cheap.KEY, cheap.SECRET, cheap.LOGIN, cheap.PASSWORD, seller.LOGIN):
            self.assertNotIn(marker, str(result))
        return result

    def connect(self, **schedule):
        self.source = 'proxycheap'
        self.replies.append(httpx.Response(200, json=[cheap.cheap(1)], headers={'ETag': '"synthetic-etag"'}))
        preview = self.call('preview', key=cheap.KEY, secret=cheap.SECRET)
        self.call('connect', ticket=preview['ticket'], confirm=True, **schedule)
        self.requests.clear()
        self.original = self.desk.handle('list', {})['items']

    def pending(self):
        return self.desk._db['file'].execute('SELECT proof FROM provider_list_retry WHERE source=?',
                                             (self.source,)).fetchone()

    def test_429_survives_restart_and_requires_review_of_reused_id_without_etag(self):
        self.connect()
        self.desk.handle('update', dict(ids=[self.original[0]['id']], provider='fixture', limit_mb=2))
        conn = self.desk._db['file']
        for table, field, value in [('private_traffic', 'bytes', 175), ('private_holds', 'ceiling', 2000000)]:
            conn.execute(f'CREATE TABLE IF NOT EXISTS {table}(id TEXT PRIMARY KEY REFERENCES personal(id) '
                         f'ON DELETE CASCADE, {field} INTEGER NOT NULL)')
            conn.execute(f'INSERT INTO {table} VALUES(?,?)', (self.original[0]['id'], value))
        self.original = self.desk.handle('list', {})['items']
        self.failure('provider_rate', httpx.Response(429, headers={'Retry-After': '3'}))
        proof, = self.pending()
        self.assertEqual(len(proof), 32)
        raw = (self.home / 'personal.pwv').read_bytes()
        for marker in (cheap.KEY, cheap.SECRET, cheap.LOGIN, cheap.PASSWORD, 'synthetic-etag'):
            self.assertNotIn(marker.encode(), raw + proof + conn.serialize())
        self.restart()
        self.now += 3599
        self.failure('provider_rate')
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 1)
        self.assertEqual(len(self.requests), 1)
        self.now += 1
        changed = [cheap.cheap(1, password='new-synthetic-value')]
        self.replies.append(httpx.Response(200, json=changed))
        plan = self.call('refresh')
        self.assertEqual(plan['review_counts']['password_only'], 1)
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.restart()
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('apply', ticket=plan['ticket'], confirm=True)
        self.replies.append(httpx.Response(200, json=changed))
        plan = self.call('refresh')
        self.assertEqual(self.call('apply', ticket=plan['ticket'], confirm=True)['changed'], 1)
        self.assertIsNone(self.pending())
        entry, = self.desk.handle('list', {})['items']
        self.assertEqual((entry['traffic_bytes'], entry['reserved_bytes'], entry['limit_mb']), (175, 2000000, 2))
        self.assertTrue(entry['over_limit'])
        self.assertEqual(len(self.requests), 3)

    def test_seller_503_shorter_than_schedule_then_automatic_addition(self):
        recovery.EncryptedRefresh.connect(self, 'proxyseller', automatic=True, interval_minutes=15)
        self.failure('provider_rate', httpx.Response(503, headers={'Retry-After': '121'}))
        self.restart()
        self.assertEqual(self.call('status')['next_sync'], self.now + 900)
        self.now += 120
        self.failure('provider_rate')
        self.now += 1
        self.assertNotIn('rate_limited_until', self.call('status'))
        timers.DecodoRecovery.tick(self)
        self.assertEqual(len(self.requests), 1)
        self.now += 779
        self.replies.append(httpx.Response(200, json=seller.account(seller.record(1), seller.record(2))))
        timers.DecodoRecovery.tick(self)
        self.assertEqual(self.call('status')['count'], 2)
        self.assertEqual(len(self.requests), 2)
        self.assertIsNone(self.pending())

    def test_schedule_and_second_account_do_not_supersede_retry_or_approve_a_stale_change(self):
        self.connect()
        self.failure('provider_rate', httpx.Response(503, headers={'Retry-After': '70'}))
        proof, = self.pending()
        self.call('configure', confirm=True, interval_minutes=15)
        recovery.EncryptedRefresh.connect(self, 'proxyseller')
        self.failure('provider_rate', httpx.Response(429))
        self.restart()
        self.source = 'proxycheap'
        self.assertEqual(self.pending()[0], proof)
        self.now += 70
        self.replies.append(httpx.Response(200, json=[cheap.cheap(1, protocol='HTTPS')]))
        plan = self.call('refresh')
        self.assertEqual(plan['review_counts']['parameters_only'], 1)
        self.desk.handle('update', dict(ids=[self.original[0]['id']], note='keep-this-edit'))
        before = self.desk.handle('list', {})['items']
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.call('apply', ticket=plan['ticket'], confirm=True)
        self.assertEqual(self.desk.handle('list', {})['items'], before)
        self.replies.append(httpx.Response(200, json=[cheap.cheap(1)]))
        self.assertEqual(self.call('refresh')['unchanged'], 1)
        self.assertIsNone(self.pending())
        self.source = 'proxyseller'
        self.assertIsNotNone(self.pending())
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 3530)

    def test_partial_or_stale_response_cannot_clear_a_retry(self):
        self.connect(automatic=True, interval_minutes=15)
        self.failure('provider_rate', httpx.Response(503, headers={'Retry-After': '1000'}))
        self.restart()
        self.now += 1000
        changed = [cheap.cheap(1, login='synthetic-change')]
        for reply in (httpx.Response(200, json=changed, headers={'Link': '<next>; rel=next'}),
                      httpx.Response(304), httpx.Response(412),
                      httpx.Response(200, json=[cheap.cheap(1, password='echo-' + cheap.SECRET)])):
            self.failure('provider_format', reply)
        self.failure('provider_unavailable', httpx.Response(503))
        self.failure('provider_limit', httpx.Response(200, headers={'Content-Length': '4194305'}))
        self.restart()
        self.now += 900
        self.replies.append(httpx.Response(200, json=changed))
        timers.DecodoRecovery.tick(self)
        self.assertEqual(self.call('status')['error'], 'provider_reduced')
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertIsNotNone(self.pending())
        self.call('disconnect', confirm=True)
        self.assertIsNone(self.pending())

    def test_key_rotation_while_receiving_429_cannot_authorize_a_retry(self):
        recovery.EncryptedRefresh.connect(self, 'proxyseller')

        def rotate():
            ref, = self.desk._db['file'].execute('SELECT ref FROM provider_account').fetchone()
            vault = self.desk._file
            vault.stage(ref, replace(vault.get(ref), revision=2))
            vault.mark_ready(ref)
            return httpx.Response(429, headers={'Retry-After': '5000'})

        self.failure('provider_rate', rotate)
        self.restart()
        self.now += 4999
        self.failure('provider_rate')
        self.now += 1
        self.failure('provider_conflict')
        self.assertEqual(len(self.requests), 1)
        self.assertIsNone(self.pending())

    def test_corrupt_proof_and_changed_managed_revision_stop_before_get(self):
        self.connect()
        for edit in ('UPDATE provider_list_retry SET proof=zeroblob(32)',
                     'UPDATE personal SET revision=revision+1'):
            self.failure('provider_rate', httpx.Response(429))
            self.desk._db['file'].execute(edit)
            self.restart()
            self.original = self.desk.handle('list', {})['items']
            self.now += 3600
            before = len(self.requests)
            self.failure('provider_conflict')
            self.assertEqual(len(self.requests), before)
            self.assertIsNone(self.pending())
