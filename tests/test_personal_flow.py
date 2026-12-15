"""Exercise private checks from the authenticated browser API without a public connection."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import personal_check
from tests.web_support import ServerFixture


SITE = 'https://qa.invalid/health'
HOST = 'owned.invalid:8412'


class AccountFlow(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.replies, self.calls = [], []
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

        def respond(request):
            self.calls.append(str(request.url))
            answer = self.replies.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return httpx.Response(answer, content=b'status-ok')

        def client(endpoint, address, auth, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))

    def api(self, action, code=200, **body):
        response = self.server.client.post('/api/personal/' + action, json=body)
        self.assertEqual(response.status_code, code, response.text[:128])
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertNotIn('private-marker', response.text)
        return response.json()

    def add(self, provider='Example', login='one', storage='session', limit=0):
        ticket = self.api('preview', text=f'{HOST}:{login}:private-marker')['ticket']
        result = self.api('import', ticket=ticket, storage=storage, provider=provider, limit_mb=limit)
        return next(x['id'] for x in result['items'] if x['provider'] == provider and x['storage'] == storage)

    def check(self, key, answer, target=SITE, **rules):
        self.replies.append(answer)
        result = self.api('check', ids=[key], target=target, **rules)
        self.assertTrue(result['started'])
        self.desk.worker.join(3)
        data = self.api('list')
        self.assertFalse(data['running'])
        self.assertFalse(self.replies)
        self.assertEqual(data['progress']['checked'], 1, data['progress'])
        return next(row for row in data['items'] if row['id'] == key)

    def test_profile_rate_scope_stability_and_comparison(self):
        first = self.add('First')
        second = self.add('Second', login='two')
        spec = dict(target=SITE, expected_status=201, contains='status-ok', interval_min=30)
        saved = self.api('profile-save', name='health', storage='session', **spec)['profiles'][0]
        self.assertEqual(saved['spec'], spec)
        result = self.check(first, 201, **spec)
        self.assertEqual(result['history']['sites'][0]['profile_id'], saved['id'])
        self.assertEqual(self.api('check', code=400, ids=[first], **spec)['code'], 'interval_active')
        self.assertEqual(len(self.calls), 1)
        self.check(first, 204, target=SITE + '/other', interval_min=30)
        self.check(second, 403, **spec)
        pairs = self.api('compare')['providers']
        measured = [row for row in pairs if row['profile_id'] == saved['id']]
        self.assertEqual({row['provider']:row['success_rate'] for row in measured}, {'First':1,'Second':0})
        self.assertEqual(next(row['traffic_bytes'] for row in measured if row['provider']=='First'),9)
        self.assertNotIn('/health', json.dumps(pairs))
        self.assertNotIn('status-ok', json.dumps(pairs))
        for _ in range(3):
            result = self.check(first, 201, expected_status=201, contains='status-ok')
        self.assertTrue(result['history']['stable'])
        self.assertEqual(result['history']['recent_passed'], 5)
        self.assertEqual(self.api('export', ids=[first,second], stable_only=True)['skipped'], 1)
        self.assertEqual(self.api('export', ids=[first,second], profile_id=saved['id'])['content'],
                         'http://' + HOST + '\n')
        self.api('profile-delete', storage='session', id=saved['id'], confirm=True)
        self.assertEqual(self.api('list')['profiles'], [])
        self.assertTrue(self.api('compare')['providers'])
        self.assertFalse(self.desk.path.exists())

    def test_quarantine_requires_manual_retry_and_does_not_count_site_errors(self):
        key = self.add()
        for status in (403, 502, 403):
            result = self.check(key, status)
        self.assertEqual(result['history']['failure_streak'], 0)
        self.assertIsNone(result['history']['score'])
        for _ in range(3):
            result = self.check(key, 407)
        self.assertTrue(result['history']['quarantined'])
        self.assertEqual(self.api('check', code=400, ids=[key], target=SITE)['code'], 'interval_active')
        self.assertEqual(len(self.calls), 6)
        success = self.check(key, 200, retry_quarantined=True)
        self.assertFalse(success['history']['quarantined'])
        self.assertEqual(success['history']['score'], 25)
        self.api('rotate', ids=[key], password='replacement-test')
        history = self.api('list')['items'][0]['history']
        self.assertIsNone(history['score'])
        self.assertEqual(history['sites'], [])

    def test_saved_encrypted_profiles_disappear_at_lock_and_return_after_unlock(self):
        password = 'test-secret-phrase-001'
        self.api('vault-create', password=password, confirm=True)
        profile = self.api('profile-save', storage='file', name='QA', target=SITE, contains='ready')['profiles'][0]
        self.api('vault-lock')
        self.assertFalse(self.api('list')['profiles'])
        self.assertNotIn(b'qa.invalid', (self.home/'personal.pwv').read_bytes())
        self.api('vault-unlock', password=password)
        self.assertEqual(self.api('list')['profiles'], [profile])
        for url in (SITE+'?token=private-marker', 'http://user:private-marker@qa.invalid/', 'http://127.0.0.1/'):
            self.api('profile-save', code=400, storage='file', name='QA', target=url)
        self.assertFalse(self.calls)

    def test_quota_is_applied_before_first_connection_and_refuses_exhausted_restart(self):
        key = self.add(limit=1)
        self.check(key, 200)
        result = self.api('connect', ids=[key], confirm=True)
        self.assertEqual(result['listener']['budget']['remaining_bytes'], 1_000_000)
        self.api('disconnect')
        self.desk._db['session'].execute('UPDATE private_traffic SET bytes=1000000 WHERE id=?',(key,))
        self.assertTrue(self.api('list')['items'][0]['over_limit'])
        self.assertEqual(self.api('connect', code=400, ids=[key], confirm=True)['code'], 'budget_exhausted')
        self.assertIsNone(self.desk.listener)
