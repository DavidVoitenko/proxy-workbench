"""Controlled comparative sampling trials on real PersonalDesk with synthetic transports."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from proxy_workbench.proxies.providers import trial as provider_trial
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


HTTPS_TARGET = 'https://qa.invalid/ready'
HTTP_TARGET = 'http://qa.invalid/plain'
LOGIN = 'synthetic-login'
PASSWORD = 'non-secret-marker'
PROXY_HOST = 'owned.invalid'
NO_LEAK_MARKERS = (HTTPS_TARGET, 'qa.invalid', PROXY_HOST, LOGIN, PASSWORD, 'private-note', '192.0.2.1')


class Clock:
    def __init__(self, now=None):
        self.now = time.time() if now is None else now

    def __call__(self):
        return self.now


class ProviderTrialTest(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)
        self.clock = Clock()
        self.desk.trial.clock = self.clock
        self.desk.trial.monotonic = self.clock
        self.requests = []
        self.replies = []
        self.default_reply = (200, b'ok')
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

        def respond(request):
            self.requests.append(str(request.url))
            if self.replies:
                code, body = self.replies.pop(0)
            else:
                code, body = self.default_reply
            headers = {}
            if isinstance(code, tuple):
                code, headers = code
            return httpx.Response(code, content=body, headers=headers)

        def client(endpoint, address, auth, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))

    def _assert_no_leaks(self, payload):
        text = json.dumps(payload)
        for marker in NO_LEAK_MARKERS:
            self.assertNotIn(marker, text)
        for item in self.desk.handle('list', {})['items']:
            self.assertNotIn(item['id'], text)

    def add_accounts(self, provider, count, storage='session', *, offset=0, expires='', limit_mb=0):
        lines = [
            f'{PROXY_HOST}:{8400 + offset + i}:{LOGIN}{offset + i}:{PASSWORD}'
            for i in range(count)
        ]
        ticket = self.desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        before = {row['id'] for row in self.desk.handle('list', {})['items']}
        result = self.desk.handle('import', dict(
            ticket=ticket,
            storage=storage,
            provider=provider,
            note='private-note',
            expires=expires,
            limit_mb=limit_mb,
        ))
        return [row['id'] for row in result['items'] if row['id'] not in before]

    def save_profile(self, storage='session', *, target=HTTPS_TARGET, name='trial-profile', interval_min=0):
        result = self.desk.handle('profile-save', dict(
            storage=storage,
            name=name,
            target=target,
            expected_status=200,
            interval_min=interval_min,
        ))
        return next(p['id'] for p in result['profiles'] if p['storage'] == storage and p['name'] == name)

    def trial(self, **body):
        res = self.desk.handle('provider-trial', body)
        self._assert_no_leaks(res)
        return res

    def wait_trial(self):
        if self.desk.worker is not None:
            self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        return self.trial(action='status')

    def test_full_lifecycle_equal_sample_interleaved_and_report_compatible(self):
        self.add_accounts('Alpha', 4, offset=0)
        self.add_accounts('Beta', 3, offset=10)
        self.add_accounts('Gamma', 2, offset=20)
        self.add_accounts('Alpha', 2, storage='system', offset=30)
        profile_id = self.save_profile('session')
        self.save_profile('session', target=HTTP_TARGET, name='http-only')

        opts = self.trial(action='options', storage='session')
        self.assertEqual(opts['schema'], 'provider-trial/1')
        self.assertEqual([p['provider'] for p in opts['providers']], ['Alpha', 'Beta', 'Gamma'])
        self.assertEqual(opts['providers'][0], dict(provider='Alpha', total=4, eligible_base=4))
        self.assertEqual(opts['profiles'], [dict(profile_id=profile_id, interval_min=0)])

        preview = self.trial(
            action='preview',
            storage='session',
            providers=['Alpha', 'Beta', 'Gamma'],
            profile_id=profile_id,
            sample=2,
        )
        self.assertTrue(preview['ready'])
        self.assertEqual(preview['max_equal_sample'], 2)
        self.assertEqual(preview['estimates']['total_requests'], 6)
        self.assertEqual(preview['estimates']['requests_per_provider'], 2)
        self.assertEqual(preview['estimates']['max_bytes_per_request'], 262144)
        self.assertEqual(preview['estimates']['max_total_bytes'], 6 * 262144)
        self.assertEqual([row['selected'] for row in preview['per_provider']], [2, 2, 2])
        selected_ids = list(self.desk.trial._pending['selected_ids'])
        self.assertEqual(len(selected_ids), 6)
        self.assertEqual(len(set(selected_ids)), 6)
        # Interleaved order across providers
        self.assertEqual(
            [self.desk.trial._pending['provider_of'][aid] for aid in selected_ids],
            ['Alpha', 'Beta', 'Gamma', 'Alpha', 'Beta', 'Gamma'],
        )

        # Confirm=True required, ticket is single-use
        with self.assertRaisesRegex(PersonalError, 'confirmation_required'):
            self.trial(action='start', ticket=preview['ticket'], confirm=False)

        self.replies = [
            (200, b'alpha-1'),
            (200, b'beta-1'),
            (403, b'gamma-blocked'),
            (200, b'alpha-2'),
            (200, b'beta-2'),
            (200, b'gamma-ok'),
        ]
        started = self.trial(
            action='start',
            ticket=preview['ticket'],
            selection_digest=preview['selection_digest'],
            confirm=True,
        )
        self.assertIn(started['state'], ('running', 'completed'))
        with self.assertRaises(PersonalError) as exc:
            self.trial(action='start', ticket=preview['ticket'], confirm=True)
        self.assertIn(exc.exception.code, ('busy', 'preview_expired'))

        done = self.wait_trial()
        self.assertEqual(done['state'], 'completed')
        self.assertEqual(done['progress']['checked'], 6)
        self.assertEqual(done['progress']['total'], 6)
        self.assertEqual(len(self.requests), 6)
        self.assertEqual(set(self.requests), {HTTPS_TARGET})

        # Ticket cannot be reused after completion
        with self.assertRaisesRegex(PersonalError, 'preview_expired'):
            self.trial(action='start', ticket=preview['ticket'], confirm=True)

        results = done['results']
        self.assertEqual(results['schema'], 'provider-trial-result/1')
        self.assertTrue(results['comparable'])
        self.assertEqual(results['insufficient_cells'], 0)
        by_name = {row['provider']: row for row in results['rows']}
        self.assertEqual(by_name['Alpha']['observations'], 2)
        self.assertEqual(by_name['Alpha']['passed'], 2)
        self.assertEqual(by_name['Beta']['passed'], 2)
        self.assertEqual(by_name['Gamma']['observations'], 2)
        self.assertEqual(by_name['Gamma']['passed'], 1)
        self.assertEqual(by_name['Gamma']['errors']['site'], 1)
        self.assertEqual(results['reliability']['schema'], 'provider-reliability/1')
        self.assertEqual(len(results['reliability']['comparisons']), 3)

        # Standard provider-report and compare see the same observations
        report = self.desk.handle('provider-report', dict(
            providers=['Alpha', 'Beta', 'Gamma'],
            profiles=[profile_id],
            sample=2,
        ))
        self.assertTrue(report['comparable'])
        self.assertEqual([r['passed'] for r in report['rows']], [2, 2, 1])
        self.assertTrue(self.desk.handle('compare', {}))

    def test_input_and_scope_rejections(self):
        self.add_accounts('Alpha', 2, offset=0)
        self.add_accounts('Beta', 2, offset=10)
        https_id = self.save_profile('session', target=HTTPS_TARGET, name='https-ok')
        http_id = self.save_profile('session', target=HTTP_TARGET, name='http-bad')

        bad_requests = [
            ('not-a-dict', 'invalid_request'),
            (dict(action='unknown'), 'invalid_request'),
            (dict(action='options', storage='system'), 'select_storage'),
            (dict(action='options', storage='file'), 'vault_locked'),
            (dict(action='preview', storage='session', providers=['Alpha'], profile_id=https_id, sample=1), 'invalid_providers'),
            (dict(action='preview', storage='session', providers=['Alpha', 'alpha'], profile_id=https_id, sample=1), 'invalid_providers'),
            (dict(action='preview', storage='session', providers=['Alpha', '192.0.2.1'], profile_id=https_id, sample=1), 'invalid_providers'),
            (dict(action='preview', storage='session', providers=['Alpha', 'https://x.invalid'], profile_id=https_id, sample=1), 'invalid_providers'),
            (dict(action='preview', storage='session', providers=['A', 'B', 'C', 'D', 'E', 'F'], profile_id=https_id, sample=1), 'invalid_providers'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id='missing', sample=1), 'invalid_selection'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=http_id, sample=1), 'invalid_target'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=0), 'invalid_sample'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=41), 'invalid_sample'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta', 'A3', 'A4', 'A5'], profile_id=https_id, sample=41), 'invalid_sample'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=True), 'invalid_sample'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=1, max_bytes=0), 'invalid_limits'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=1, target=HTTPS_TARGET), 'invalid_request'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=1, ids=['x']), 'invalid_request'),
            (dict(action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=https_id, sample=1, retry_quarantined=True), 'invalid_request'),
        ]
        for body, code in bad_requests:
            with self.subTest(body=body):
                with self.assertRaisesRegex(PersonalError, code):
                    self.desk.handle('provider-trial', body)

        # Total requests > 200 (5 * 41 = 205 rejected above; 5 * 40 = 200 allowed in sample validation)
        self.assertEqual(self.trial(action='status')['state'], 'idle')

    def test_binding_mutations_refuse_start_without_checking(self):
        a_ids = self.add_accounts('Alpha', 2, offset=0)
        b_ids = self.add_accounts('Beta', 2, offset=10)
        profile_id = self.save_profile('session')

        def make_preview():
            p = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                           profile_id=profile_id, sample=1)
            self.assertTrue(p['ready'])
            return p

        # 1. Expired ticket
        p1 = make_preview()
        self.clock.now += provider_trial.PREVIEW_SECONDS + 1
        with self.assertRaisesRegex(PersonalError, 'preview_expired'):
            self.trial(action='start', ticket=p1['ticket'], confirm=True)

        # 2. Selection digest mismatch
        p2 = make_preview()
        with self.assertRaisesRegex(PersonalError, 'selection_changed'):
            self.trial(action='start', ticket=p2['ticket'], selection_digest='0' * 16, confirm=True)

        # 3. Rotated password -> revision_changed
        p3 = make_preview()
        first_id = self.desk.trial._pending['selected_ids'][0]
        self.desk.handle('rotate', dict(ids=[first_id], password='rotated-password'))
        with self.assertRaisesRegex(PersonalError, 'revision_changed'):
            self.trial(action='start', ticket=p3['ticket'], confirm=True)

        # 4. Renamed provider -> selection_changed
        p4 = make_preview()
        target_id = self.desk.trial._pending['selected_ids'][0]
        self.desk.handle('update', dict(ids=[target_id], provider='Renamed'))
        with self.assertRaisesRegex(PersonalError, 'selection_changed'):
            self.trial(action='start', ticket=p4['ticket'], confirm=True)
        self.desk.handle('update', dict(ids=[target_id], provider='Alpha'))

        # 5. Profile modified (interval_min changes fingerprint while keeping profile_id) -> profile_changed
        p5 = make_preview()
        self.desk.handle('profile-save', dict(
            storage='session',
            name='trial-profile',
            target=HTTPS_TARGET,
            expected_status=200,
            interval_min=15,
        ))
        with self.assertRaisesRegex(PersonalError, 'profile_changed'):
            self.trial(action='start', ticket=p5['ticket'], confirm=True)
        self.desk.handle('profile-save', dict(
            storage='session',
            name='trial-profile',
            target=HTTPS_TARGET,
            expected_status=200,
            interval_min=0,
        ))

        # 5b. Profile deleted -> profile_changed
        p5b = make_preview()
        self.desk.handle('profile-delete', dict(storage='session', id=profile_id, confirm=True))
        with self.assertRaisesRegex(PersonalError, 'profile_changed'):
            self.trial(action='start', ticket=p5b['ticket'], confirm=True)
        self.save_profile('session')

        # 6. Access expired -> revision_changed
        p6 = make_preview()
        exp_id = self.desk.trial._pending['selected_ids'][1]
        self.desk.handle('update', dict(ids=[exp_id], provider='Beta', expires='2000-01-01'))
        with self.assertRaisesRegex(PersonalError, 'revision_changed'):
            self.trial(action='start', ticket=p6['ticket'], confirm=True)
        self.desk.handle('update', dict(ids=[exp_id], provider='Beta', expires=''))
        self.assertEqual(self.requests, [])

    def test_matching_id_in_second_store_invalidates_preview(self):
        selected, = self.add_accounts('Alpha', 1)
        self.add_accounts('Beta', 1, offset=10)
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=self.save_profile(), sample=1)

        # A second temporary store contains another endpoint with the same access ID.
        original = secrets.AccessStore.create

        def duplicate(store, *args, **kwargs):
            return original(store, *args, **kwargs, access_id=selected)

        with patch.object(secrets.AccessStore, 'create', duplicate):
            self.add_accounts('Other', 1, storage='system', offset=20)
        self.assertEqual([i['storage'] for i in self.desk._items() if i['id'] == selected], ['session', 'system'])
        with self.assertRaisesRegex(PersonalError, 'selection_changed'):
            self.trial(action='start', ticket=preview['ticket'], confirm=True)
        self.assertIsNone(self.desk.worker)
        self.assertEqual(self.requests, [])
        self.assertFalse(self.trial(action='status')['has_preview'])

    def test_quarantine_cooldown_denylist_and_occupied_accesses(self):
        a_ids = self.add_accounts('Alpha', 3, offset=0)
        b_ids = self.add_accounts('Beta', 3, offset=10)
        profile_id = self.save_profile('session', interval_min=60)

        # Quarantine a_ids[0] with 3 proxy failures in history
        conn = self.desk._db['session']
        now_wall = time.time()
        with conn:
            for step in range(3):
                personal_history.record(conn, a_ids[0], 1, HTTPS_TARGET, 'proxy_error', None, now_wall - 300 + step)

        # Put a_ids[1] on cooldown for this profile
        with conn:
            personal_history.record(
                conn, a_ids[1], 1, dict(url=HTTPS_TARGET, statuses=[200]), 'passed', 20.0, now_wall - 60,
            )

        # Put b_ids[0] in local denylist
        (self.home / 'denylist.txt').write_text(f'http://{PROXY_HOST}:8410\n', encoding='utf-8')

        # Occupy b_ids[1] with a stub listener
        self.desk.listener = SimpleNamespace(
            access_id=b_ids[1],
            storage='session',
            slots=SimpleNamespace(key='beta'),
            provider_budget=None,
            info=lambda: None,
            total_bytes=lambda: 0,
            accounted_bytes=0,
        )
        self.addCleanup(setattr, self.desk, 'listener', None)

        # Requesting sample=2 is not ready (only 1 eligible per provider)
        not_ready = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                               profile_id=profile_id, sample=2)
        self.assertFalse(not_ready['ready'])
        self.assertEqual(not_ready['reason'], 'insufficient_accesses')
        self.assertEqual(not_ready['max_equal_sample'], 1)
        self.assertIsNone(not_ready['ticket'])
        by_p = {row['provider']: row for row in not_ready['per_provider']}
        self.assertEqual(by_p['Alpha']['skipped']['quarantined'], 1)
        self.assertEqual(by_p['Alpha']['skipped']['cooldown'], 1)
        self.assertEqual(by_p['Beta']['skipped']['denied'], 1)
        self.assertEqual(by_p['Beta']['skipped']['busy'], 1)

        # Requesting sample=1 selects a_ids[2] and b_ids[2]
        ready = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                           profile_id=profile_id, sample=1)
        self.assertTrue(ready['ready'])
        self.assertEqual(set(self.desk.trial._pending['selected_ids']), {a_ids[2], b_ids[2]})

        # If listener connects to a_ids[2] before start -> disconnect_first
        self.desk.listener.access_id = a_ids[2]
        with self.assertRaisesRegex(PersonalError, 'disconnect_first'):
            self.trial(action='start', ticket=ready['ticket'], confirm=True)

    def test_budgets_and_provider_concurrency_limits(self):
        a_ids = self.add_accounts('Alpha', 3, offset=0, limit_mb=1)
        b_ids = self.add_accounts('Beta', 3, offset=10)
        profile_id = self.save_profile('session')

        # Tight max_bytes cap rejects preview
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                       profile_id=profile_id, sample=2, max_bytes=2 * 262144)

        # Per-provider budget exhausted rejects preview and start
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Beta', period='day', limit_bytes=300000, confirm=True,
        ))
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                       profile_id=profile_id, sample=2)

        # Raise provider budget to allow preview for sample=2, then lower before start
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Beta', period='day', limit_bytes=1_000_000, confirm=True,
        ))
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=profile_id, sample=2)
        self.assertTrue(preview['ready'])
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Beta', period='day', limit_bytes=100, confirm=True,
        ))
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.trial(action='start', ticket=preview['ticket'], confirm=True)
        self.desk.handle('provider-budget', dict(
            storage='session', provider='Beta', limit_bytes=None, confirm=True,
        ))

        # Per-access traffic limit skips exhausted account
        conn = self.desk._db['session']
        with conn:
            conn.execute('CREATE TABLE IF NOT EXISTS private_traffic('
                         'id TEXT PRIMARY KEY REFERENCES personal(id) ON DELETE CASCADE, bytes INTEGER NOT NULL)')
            conn.execute('INSERT INTO private_traffic VALUES(?,?)', (a_ids[0], 950_000))
            conn.execute('INSERT INTO private_traffic VALUES(?,?)', (a_ids[1], 950_000))
        with self.assertRaisesRegex(PersonalError, 'budget_exhausted'):
            self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                       profile_id=profile_id, sample=2)
        with conn:
            conn.execute('DELETE FROM private_traffic')

        # Concurrency limit on Alpha=1 respected during trial execution
        self.desk.handle('provider-limits', dict(limits={'Alpha': 1}))
        beta = dict(storage='session', provider='Beta')
        self.desk.handle('provider-budget', dict(beta, period='day', limit_bytes=3 * 262144, confirm=True))
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=profile_id, sample=3)
        by_p = {row['provider']: row for row in preview['per_provider']}
        self.assertEqual(by_p['Alpha']['concurrency_limit'], 1)
        self.assertIsNone(by_p['Beta']['concurrency_limit'])

        active = Counter()
        peaks = Counter()
        names = {aid: 'Alpha' for aid in a_ids} | {aid: 'Beta' for aid in b_ids}

        async def tracked(store, access, endpoint, config, limiter, rules):
            key = names[access.id]
            active[key] += 1
            peaks[key] = max(peaks[key], active[key])
            try:
                await asyncio.sleep(0.02)
                return 'passed', 5.0, None, 'passed', 64, None
            finally:
                active[key] -= 1

        with patch.object(personal_check, 'check_one', tracked):
            self.trial(action='start', ticket=preview['ticket'], confirm=True)
            done = self.wait_trial()
        self.assertEqual(done['state'], 'completed')
        self.assertEqual(peaks['Alpha'], 1)
        # Admission uses the available gateway budget. Check traffic stays separate.
        self.assertEqual(done['results']['rows'][1]['traffic_bytes'], 3 * 64)
        self.assertEqual(self.desk.handle('provider-budget', beta)['budget']['remaining_bytes'], 3 * 262144)
        self.assertTrue(all(i['traffic_bytes'] == 0 for i in self.desk.handle('list', {})['items']))

    def test_stop_and_busy_isolation(self):
        a_ids = self.add_accounts('Alpha', 4, offset=0)
        self.add_accounts('Beta', 4, offset=10)
        profile_id = self.save_profile('session')
        previous = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                              profile_id=profile_id, sample=1)
        previous_id = self.trial(action='start', ticket=previous['ticket'], confirm=True)['trial_id']
        self.assertEqual(self.wait_trial()['state'], 'completed')
        self.clock.now = time.time()

        # Unrelated manual check blocks preview/start with busy, and trial stop cannot cancel it
        manual_entered = threading.Event()
        manual_release = threading.Event()

        async def manual_check(store, access, endpoint, config, limiter, rules):
            manual_entered.set()
            while not manual_release.is_set():
                await asyncio.sleep(0.005)
            return 'passed', 4.0, None, 'passed', 10, None

        with patch.object(personal_check, 'check_one', manual_check):
            self.desk.handle('check', dict(ids=[a_ids[0]], target=HTTPS_TARGET))
            self.assertTrue(manual_entered.wait(3))
            with self.assertRaisesRegex(PersonalError, 'busy'):
                self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                           profile_id=profile_id, sample=2)
            # Trial stop must not stop unrelated manual check
            self.assertEqual(self.trial(action='stop', trial_id=previous_id)['state'], 'completed')
            self.assertFalse(self.desk.stop.is_set())
            manual_release.set()
            self.desk.worker.join(3)

        # Trial stop cancels running trial
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=profile_id, sample=3)
        entered = threading.Event()
        release = threading.Event()

        async def slow_trial(store, access, endpoint, config, limiter, rules):
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.005)
            return 'passed', 4.0, None, 'passed', 10, None

        with patch.object(personal_check, 'check_one', slow_trial):
            started = self.trial(action='start', ticket=preview['ticket'], confirm=True)
            self.assertTrue(entered.wait(3))
            with self.assertRaisesRegex(PersonalError, 'invalid_request'):
                self.trial(action='stop')
            with self.assertRaisesRegex(PersonalError, 'invalid_request'):
                self.trial(action='stop', trial_id=None)
            with self.assertRaisesRegex(PersonalError, 'stale_trial'):
                self.trial(action='stop', trial_id=previous_id)
            self.assertFalse(self.desk.stop.is_set())
            stopping = self.trial(action='stop', trial_id=started['trial_id'])
            self.assertIn(stopping['state'], ('stopping', 'stopped'))
            release.set()
            done = self.wait_trial()
        self.assertEqual(done['state'], 'stopped')

    def test_service_backoff_enforces_retry_cooldown(self):
        self.add_accounts('Alpha', 2, offset=0)
        self.add_accounts('Beta', 2, offset=10)
        profile_id = self.save_profile('session')
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=profile_id, sample=2)
        self.replies = [((429, {'Retry-After': '120'}), b'slow down')]
        self.trial(action='start', ticket=preview['ticket'], confirm=True)
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        # No status poll between completion and the attempt to preview again.
        with self.assertRaisesRegex(PersonalError, 'interval_active'):
            self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                       profile_id=profile_id, sample=2)
        done = self.trial(action='status')
        self.assertEqual(done['progress']['error'], 'target_unavailable')
        self.assertGreater(done['progress']['retry_at'], self.clock())
        self.assertEqual(done['state'], 'failed')
        self.clock.now += 180
        next_preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                                  profile_id=profile_id, sample=2)
        self.assertTrue(next_preview['ready'])

    def test_trial_snapshot_precedes_rotation_deletion_and_first_poll(self):
        first = self.add_accounts('Alpha', 1)
        second = self.add_accounts('Beta', 1, offset=10)
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=self.save_profile(), sample=1)
        self.trial(action='start', ticket=preview['ticket'], confirm=True)
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        end = self.clock()
        self.clock.now += 60
        self.assertFalse(self.desk.handle('rotate', dict(ids=first, password='updated-marker'))['failed'])
        self.assertFalse(self.desk.handle('delete', dict(ids=second))['failed'])
        result = self.trial(action='result')
        self.assertEqual(result['finished_at'], end)
        self.assertEqual(result['state'], 'completed')
        self.assertEqual([row['passed'] for row in result['results']['rows']], [1, 1])

    def test_unmeasured_trial_does_not_absorb_later_manual_check(self):
        first = self.add_accounts('Alpha', 1)
        second = self.add_accounts('Beta', 1, offset=10)
        preview = self.trial(action='preview', storage='session', providers=['Alpha', 'Beta'],
                             profile_id=self.save_profile(), sample=1)
        self.default_reply = ((429, {'Retry-After': '120'}), b'wait')
        started = self.trial(action='start', ticket=preview['ticket'], confirm=True)
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        end = self.clock()
        self.clock.now += 180
        self.default_reply = (200, b'ok')
        self.desk.handle('check', dict(ids=first + second, target=HTTPS_TARGET, expected_status=200))
        self.desk.worker.join(5)
        self.assertEqual(self.desk.outcomes['passed'], 2)
        result = self.trial(action='result')
        self.assertEqual(result['finished_at'], end)
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(result['progress']['checked'], 0)
        self.assertEqual([row['observations'] for row in result['results']['rows']], [0, 0])
        self.assertEqual(self.trial(action='stop', trial_id=started['trial_id']), result)
        self.assertFalse(self.desk.stop.is_set())

    @unittest.skipUnless(file_vault.supported(), 'encrypted file vault is unavailable')
    def test_failed_vault_save_hides_results_before_first_poll(self):
        phrase = 'synthetic file passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        self.add_accounts('Alpha', 1, storage='file')
        self.add_accounts('Beta', 1, storage='file', offset=10)
        preview = self.trial(action='preview', storage='file', providers=['Alpha', 'Beta'],
                             profile_id=self.save_profile('file'), sample=1)
        with patch.object(file_vault.FileVault, 'save', side_effect=OSError('private-note')):
            self.trial(action='start', ticket=preview['ticket'], confirm=True)
            self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        self.assertFalse(self.desk.handle('vault-status', {})['unlocked'])
        self.desk.handle('vault-unlock', dict(password=phrase))
        status = self.trial(action='result')
        self.assertEqual(status['state'], 'vault_locked')
        self.assertIsNone(status['results'])
        self.assertNotIn('Alpha', json.dumps(status))

    @unittest.skipUnless(file_vault.supported(), 'encrypted file vault is unavailable')
    def test_file_vault_trial_and_lock_hides_results(self):
        phrase = 'synthetic file passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        self.add_accounts('Alpha', 2, storage='file', offset=0)
        self.add_accounts('Beta', 2, storage='file', offset=10)
        profile_id = self.save_profile('file')

        preview = self.trial(action='preview', storage='file', providers=['Alpha', 'Beta'],
                             profile_id=profile_id, sample=2)
        self.assertTrue(preview['ready'])
        self.trial(action='start', ticket=preview['ticket'], confirm=True)
        done = self.wait_trial()
        self.assertEqual(done['state'], 'completed')

        # New preview before lock is invalidated on lock + unlock
        self.clock.now = time.time()
        stale = self.trial(action='preview', storage='file', providers=['Alpha', 'Beta'],
                           profile_id=profile_id, sample=2)
        self.assertTrue(stale['ready'])
        self.desk.handle('vault-lock', {})
        locked_status = self.trial(action='status')
        self.assertEqual(locked_status['state'], 'vault_locked')
        self.assertIsNone(locked_status['results'])
        self.assertNotIn('Alpha', json.dumps(locked_status))
        self.assertFalse(locked_status['has_preview'])

        self.desk.handle('vault-unlock', dict(password=phrase))
        self.assertEqual(self.trial(action='status')['state'], 'vault_locked')
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.trial(action='start', ticket=stale['ticket'], confirm=True)

    def test_authenticated_local_route(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = ServerFixture(self.home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: None
        for idx, name in enumerate(('Alpha', 'Beta')):
            text = '\n'.join(f'{PROXY_HOST}:{8500 + idx * 10 + i}:{LOGIN}{idx}{i}:{PASSWORD}' for i in range(2))
            ticket = desk.handle('preview', {'text': text})['ticket']
            desk.handle('import', dict(ticket=ticket, storage='session', provider=name, note='private-note'))
        pid = desk.handle('profile-save', dict(
            storage='session', name='route-https', target=HTTPS_TARGET, expected_status=200, interval_min=0,
        ))['profiles'][0]['id']

        url = '/api/personal/provider-trial'
        with patch.object(desk.sync, 'handle', side_effect=AssertionError('unexpected provider sync')):
            preview_resp = server.client.post(url, json=dict(
                action='preview', storage='session', providers=['Alpha', 'Beta'], profile_id=pid, sample=2,
            ))
            self.assertEqual(preview_resp.status_code, 200)
            preview = preview_resp.json()
            self.assertTrue(preview['ready'])
            self._assert_no_leaks(preview)

            for body, code in ((dict(action='stop'), 'invalid_request'),
                               (dict(action='stop', trial_id='obsolete'), 'stale_trial')):
                response = server.client.post(url, json=body)
                self.assertEqual((response.status_code, response.json()['code']), (409 if code == 'stale_trial' else 400, code))

            bad_resp = server.client.post(url, json=dict(
                action='start', ticket='wrong', confirm=True,
            ))
            self.assertEqual(bad_resp.status_code, 409)
            self.assertEqual(bad_resp.json()['code'], 'preview_expired')

            start_resp = server.client.post(url, json=dict(
                action='start', ticket=preview['ticket'], selection_digest=preview['selection_digest'], confirm=True,
            ))
            self.assertEqual(start_resp.status_code, 200)
            if desk.worker is not None:
                desk.worker.join(5)
            status_resp = server.client.post(url, json={'action': 'result'})
            self.assertEqual(status_resp.status_code, 200)
            payload = status_resp.json()
            self.assertEqual(payload['state'], 'completed')
            self.assertEqual(payload['results']['comparable'], True)
            self._assert_no_leaks(payload)
            stopped = server.client.post(url, json=dict(action='stop', trial_id=payload['trial_id']))
            self.assertEqual(stopped.json(), payload)


if __name__ == '__main__':
    unittest.main()
