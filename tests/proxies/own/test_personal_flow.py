"""Exercise private checks from the authenticated browser API without a public connection."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check
from tests.support.web_support import ServerFixture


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

    def api(self, operation, code=200, **body):
        response = self.server.client.post('/api/personal/' + operation, json=body)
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

    def test_scheduled_check_has_its_own_result_and_never_stops_a_later_manual_check(self):
        key = self.add()
        profile = self.api('profile-save', name='daily', storage='session', target=SITE)['profiles'][0]
        schedule = self.desk.schedule
        schedule.background = False
        # The real desk stores checked_at as a Unix timestamp. Advance the
        # scheduler from the same epoch so this is not a clock-rollback test.
        now = time.time()
        schedule.clock = lambda: now
        plan = dict(action='create', confirm=True, storage='session', ids=[key],
                    profile_id=profile['id'], interval_min=15)
        first = self.api('schedule', **plan)['created']
        self.api('schedule', code=400, action='run-due')
        self.assertNotIn(SITE, repr(schedule.plans))
        self.assertFalse(self.calls)
        now += 900
        with patch('proxy_workbench.proxies.jobs.eco.recommendation', return_value={'on_battery': True}):
            self.assertTrue(self.server.client.post('/api/eco', json={'enabled': True}).json()['enabled'])
            self.assertIsNone(schedule.action({'action':'run-due'})['started'])
            self.assertFalse(self.calls)
        now += 60
        with patch('proxy_workbench.proxies.jobs.eco.recommendation', return_value={'on_battery': False}):
            self.replies.append(200)
            self.assertEqual(schedule.action({'action':'run-due'})['started'], first)
            self.desk.worker.join(3)
            self.replies.append(429)
            self.api('check', ids=[key], target=SITE)
            self.desk.worker.join(3)
            self.assertEqual(self.api('list')['progress']['error'], 'target_unavailable')
            finished = schedule.action({'action':'run-due'})['plans'][0]
            self.assertEqual(finished['last']['passed'], 1)
            self.assertIsNone(finished['last']['error'])
            self.assertEqual(finished['failures'], 0)
            now += 900
            self.replies.append(200)
            self.assertEqual(schedule.action({'action':'run-due'})['started'], first)
            self.desk.worker.join(3)
        # A manual worker has replaced the scheduled worker before the next tick.
        with patch.object(self.desk, 'worker') as manual:
            manual.is_alive.return_value = True
            self.assertEqual(self.api('schedule', action='delete', id=first)['plans'], [])
            self.assertFalse(self.desk.stop.is_set())

    def test_ordinary_exports_logs_diagnostics_and_backups_exclude_credentials(self):
        from contextlib import closing, redirect_stderr, redirect_stdout
        from io import StringIO
        import logging
        import sqlite3
        from proxy_workbench.base.storage import db
        from proxy_workbench.base import diagnostics, file_vault, secrets

        db.migrate(self.home / db.DB_FILENAME)
        self.enterContext(patch.object(diagnostics, 'local_environment', return_value={'platform':'synthetic'}))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('unexpected probe')))
        memory = secrets.MemoryVault()
        self.desk._factory = lambda: memory
        log = StringIO()
        handler = logging.StreamHandler(log)
        root = logging.getLogger()
        self.addCleanup(root.setLevel, root.level)
        root.setLevel(logging.INFO)
        root.addHandler(handler)
        self.addCleanup(root.removeHandler, handler)
        self.enterContext(redirect_stderr(log))
        self.enterContext(redirect_stdout(log))
        markers = ['mockVaultUnlockWord09876', 'mockProxySecretXYZ0234', 'mockProxySecretXYZ1234',
                   'mockProxySecretXYZ2234', 'mockRotatedSecretXYZ983']

        def clean(blob):
            self.assertFalse(any(m.encode(enc) in blob for m in markers for enc in ('utf-8','utf-16le','utf-16be')))

        def record(response):
            response.read()
            clean(response.content)

        client = self.server.client
        client.event_hooks['response'].append(record)
        self.api('vault-create', password=markers[0], confirm=True)
        ids = []
        for i, storage in enumerate(('file', 'system', 'session')):
            ticket = self.api('preview', text=f'owned{i}.invalid:8080:user{i}:{markers[i+1]}')['ticket']
            items = self.api('import', ticket=ticket, storage=storage)['items']
            ids.append(next(x['id'] for x in items if x['storage'] == storage))
        for i, code in enumerate((200, 407, 200)):
            self.assertEqual(self.check(ids[i], code)['status'], 'passed' if code == 200 else 'auth_failed')
        self.api('rotate', ids=[ids[1]], password=markers[-1])
        self.assertEqual(self.check(ids[1], 200)['status'], 'passed')
        self.api('vault-lock')
        self.api('vault-unlock', password=markers[0])
        self.assertEqual(self.check(ids[0], 200)['status'], 'passed')
        self.assertEqual([memory.get(ref).password == markers[-1] for ref in memory.refs()], [True])
        self.api('export', ids=ids, include_credentials=True, code=400)
        for fmt in ('txt', 'clash', 'sing-box'):
            exported = self.api('export', ids=ids, format=fmt)
            self.assertEqual(exported['skipped'], 0)
            for i in range(3):
                self.assertIn(f'owned{i}.invalid', exported['content'])
            clean(exported['content'].encode())

        def post(path, **body):
            return client.post('/api/' + path, json=body).raise_for_status().json()

        post('settings/export', **client.get('/api/settings').raise_for_status().json())
        self.assertIn('log', client.get('/api/state').raise_for_status().json())
        client.get('/api/diagnostics').raise_for_status()
        preview = post('diagnostics/bundle', action='preview')
        post('diagnostics/bundle', action='save', text=preview['text'], name='synthetic.json')
        self.assertTrue(post('maintenance/backup')['verified'])
        self.assertTrue((self.home / file_vault.FILENAME).is_file())
        self.assertEqual(set(self.desk._db), {'session','file','system'})
        for conn in self.desk._db.values():
            clean('\n'.join(conn.iterdump()).encode())
        self.assertIn('POST', log.getvalue())
        clean(log.getvalue().encode())
        if os.name == 'nt':
            # SQLite and the vault hold mandatory byte-range locks on Windows.
            # The live stores have been checked above. Inspect the closed files.
            self.server.app.close()
        for path in self.home.rglob('*'):
            if path.is_file():
                raw = path.read_bytes()
                clean(raw)
                if raw.startswith(b'SQLite format'):
                    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as conn:
                        clean('\n'.join(conn.iterdump()).encode())

    def test_reopening_vault_does_not_expose_schedule_selection(self):
        schedule = self.desk.schedule
        schedule.background = False
        phrase = 'test-secret-phrase-001'
        self.api('vault-create', password=phrase, confirm=True)
        key = self.add(storage='file')
        profile = self.api('profile-save', name='QA', storage='file', target=SITE, contains='private-word')['profiles'][0]
        self.api('schedule', action='create', confirm=True, storage='file', ids=[key],
                 profile_id=profile['id'], interval_min=15)
        self.api('vault-lock')
        self.api('vault-unlock', password=phrase)
        after = self.api('schedule', action='list')['plans'][0]
        self.assertEqual(after['reason'], 'vault_locked')
        self.assertNotIn('ids', after)
        self.assertNotIn('profile_id', after)
        for marker in ('private-word', SITE):
            self.assertNotIn(marker, repr(schedule.plans))
        self.assertFalse(self.calls)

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

    def test_observed_ip_family_is_optional_and_independent_of_the_country_database(self):
        key = self.add()
        address = '2606:4700:4700::1111'
        calls = []

        def fake(request):
            calls.append(request.url)
            return httpx.Response(200, json={'ip':address})

        with patch.object(personal_check, 'private_client', return_value=httpx.AsyncClient(
                transport=httpx.MockTransport(fake), trust_env=False)):
            self.api('check', ids=[key], target=SITE, exit_lookup=True)
            self.desk.worker.join(3)
        row = self.api('list')['items'][0]
        self.assertEqual(len(calls), 1)
        self.assertIsNone(row['country'])
        self.assertEqual(row['history']['exit_family'], 6)
        self.assertNotIn(address, json.dumps(row))
        self.assertEqual(self.api('export', ids=[key], exit_family=4)['skipped'], 1)
        self.assertEqual(self.api('export', ids=[key], exit_family=6)['skipped'], 0)
        self.assertIsNone(self.check(key, 200)['history']['exit_family'])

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

    def test_interrupted_listener_saves_only_new_bytes_at_each_shutdown_attempt(self):
        key = self.add(limit=1)
        self.check(key, 200)
        self.api('connect', ids=[key], confirm=True)
        listener = self.desk.listener
        conn = self.desk._db['session']
        with patch.object(listener, 'close', return_value=None), patch.object(listener, 'total_bytes', return_value=512):
            self.api('disconnect', code=409)
            self.api('disconnect', code=409)
            self.assertEqual(conn.execute('SELECT bytes FROM private_traffic').fetchone()[0], 512)
            self.assertEqual(self.api('list')['items'][0]['traffic_bytes'], 512)
            self.assertEqual(conn.execute('SELECT ceiling FROM private_holds').fetchone()[0], 1000000)
        with patch.object(listener, 'total_bytes', return_value=600):
            stopped = self.api('disconnect')
        self.assertEqual(stopped['items'][0]['traffic_bytes'], 600)
        self.assertIsNone(conn.execute('SELECT ceiling FROM private_holds').fetchone())

    def test_open_encrypted_budget_reserves_remaining_bytes_before_serving(self):
        from proxy_workbench.proxies.own.desk import PersonalDesk, PersonalError
        password = 'unpublished-test-fixture'
        self.api('vault-create', password=password, confirm=True)
        key = self.add(storage='file', limit=1)
        self.check(key, 200)
        self.api('connect', ids=[key], confirm=True)
        with tempfile.TemporaryDirectory() as restored:
            path = self.desk.path.with_name('personal.pwv')
            Path(restored, path.name).write_bytes(path.read_bytes())
            copy = PersonalDesk(restored, system_vault_factory=lambda:None)
            try:
                copy.handle('vault-unlock', {'password':password})
                record = copy.handle('list', {})['items'][0]
                self.assertEqual(record['reserved_bytes'], 1000000)
                self.assertEqual(record['traffic_bytes'], 0)
                with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
                    copy.handle('connect', dict(ids=[key], confirm=True))
            finally:
                copy.close()
        self.api('disconnect')
        self.api('vault-lock')
        self.api('vault-unlock', password=password)
        self.assertNotIn('reserved_bytes', self.api('list')['items'][0])
