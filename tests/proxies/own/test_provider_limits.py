"""Private check admission with in-memory stores and a controlled, offline transport."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.base import secrets
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


TARGET = 'https://service.invalid/ready'
PASSED = ('passed', 4, None, 'passed', 12, None)


class Checks:
    """Hold the first wave until the test has inspected the running queue."""

    def __init__(self, names, expected):
        self.names = names
        self.expected = expected
        self.calls = []
        self.ready = threading.Event()
        self.release = threading.Event()
        self.current = Counter()
        self.peaks = Counter()
        self.peak = 0

    async def __call__(self, store, access, endpoint, config, limiter, rules):
        key = self.names[access.id]
        self.calls.append(access.id)
        self.current[key] += 1
        self.peaks[key] = max(self.peaks[key], self.current[key])
        self.peak = max(self.peak, sum(self.current.values()))
        if len(self.calls) >= self.expected:
            self.ready.set()
        try:
            while not self.release.is_set():
                await asyncio.sleep(.005)
            await asyncio.sleep(0)
            return PASSED
        finally:
            self.current[key] -= 1


class ProviderLimits(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)
        self.names = {}

    def add(self, provider, count, storage='session', group=None):
        start = len(self.names)
        text = '\n'.join(f'host-{i}.invalid:8123' for i in range(start, start + count))
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        data = self.desk.handle('import', dict(ticket=ticket, storage=storage, provider=provider, note='private-note'))
        ids = [row['id'] for row in data['items'] if row['id'] not in self.names]
        self.assertEqual(len(ids), count)
        self.names.update(dict.fromkeys(ids, group or provider))
        return ids

    def limits(self, **body):
        return self.desk.handle('provider-limits', body)

    def start(self, ids):
        self.assertTrue(self.desk.handle('check', dict(ids=ids, target=TARGET))['started'])

    def finish(self):
        self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        status = self.limits()
        self.assertEqual((status['active'], status['queued'], status['limited']), ({}, {}, []))

    def test_round_robin_skips_saturated_providers_and_keeps_global_ceiling(self):
        a, b, c = self.add('Alpha', 6), self.add('Beta', 6), self.add('Gamma', 9)
        self.limits(limits={'Alpha': 2, 'Beta': 1})
        checks = Checks(self.names, 8)
        with patch.object(personal_check, 'check_one', checks):
            self.start(a + b + c)
            self.assertTrue(checks.ready.wait(3))
            self.assertEqual(checks.calls, [a[0], b[0], c[0], a[1], *c[1:5]])
            status = self.limits()
            self.assertEqual(status['global_limit'], 8)
            self.assertEqual(status['active'], {'Alpha': 2, 'Beta': 1, 'Gamma': 5})
            self.assertEqual(status['queued'], {'Alpha': 4, 'Beta': 5, 'Gamma': 4})
            self.assertEqual(status['limited'], ['Alpha', 'Beta'])
            with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                self.limits(limits={})
            with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                self.start(a)
            checks.release.set()
            self.finish()
        self.assertEqual(checks.peak, 8)
        self.assertEqual(checks.peaks['Alpha'], 2)
        self.assertEqual(checks.peaks['Beta'], 1)
        for group in (a, b, c):
            self.assertEqual([key for key in checks.calls if key in group], group)
        self.assertEqual(self.desk.progress['checked'], 21)

    def test_case_spacing_and_unicode_variants_share_a_limit_across_stores(self):
        self.desk._db['system'] = personal._connect(':memory:')
        ids = self.add('Alpha West', 2, group='a') + self.add('alpha   west', 3, 'system', group='a')
        ids += self.add('Ａlpha West', 2, group='a')
        status = self.limits(limits={'ALPHA WEST': 2})
        self.assertEqual(status['providers'], ['Alpha West'])
        self.assertEqual(status['limits'], {'Alpha West': 2})
        checks = Checks(self.names, 2)
        with patch.object(personal_check, 'check_one', checks):
            self.start(ids)
            self.assertTrue(checks.ready.wait(3))
            self.assertEqual(self.limits()['queued'], {'Alpha West': 5})
            checks.release.set()
            self.finish()
        self.assertEqual(checks.peaks, {'a': 2})
        self.assertEqual(checks.calls, ids)

    def test_stop_cancels_active_and_never_opens_waiting_entries_or_changes_prior_results(self):
        ids = self.add('Alpha', 7) + self.add('Beta', 6)
        self.limits(limits={'Alpha': 1, 'Beta': 1})
        checks = Checks(self.names, 2)
        with patch.object(personal_check, 'check_one', checks):
            self.start(ids)
            self.assertTrue(checks.ready.wait(3))
            self.desk.handle('stop', {})
            self.finish()
            self.assertEqual(checks.calls, [ids[0], ids[7]])
            self.assertEqual(sum(checks.current.values()), 0)
            self.assertEqual(self.desk.progress['checked'], 0)
            self.assertTrue(all(i['status'] == 'unchecked' for i in self.desk.handle('list', {})['items']))
            checks.release.set()
            self.limits(limits={})
            self.start(ids)
            self.finish()
        self.assertEqual(checks.calls[2:], ids)
        self.assertEqual(checks.peak, 8)

    def test_service_backoff_still_halts_enrollment_and_transport_failure_releases_slots(self):
        ids = self.add('Alpha', 5)
        self.limits(limits={'Alpha': 1})
        calls = []

        async def backoff(store, access, endpoint, config, limiter, rules):
            calls.append(access.id)
            limiter.backoff = {'stop_reason': 'RATE_LIMITED'}
            return 'target_unavailable', None, None, 'target_unavailable', 0, None

        with patch.object(personal_check, 'check_one', backoff):
            self.start(ids)
            self.finish()
        self.assertEqual(calls, ids[:1])
        self.assertEqual(self.desk.progress['error'], 'target_unavailable')
        with patch.object(personal_check, 'check_one', side_effect=RuntimeError('private-note')):
            self.start(ids)
            self.finish()
        self.assertEqual(self.desk.progress['error'], 'unavailable')
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.start(ids)
            self.finish()
        self.assertEqual(self.desk.progress['checked'], len(ids))

    def test_schedule_uses_the_same_limits_and_deletion_cancels_waiters(self):
        ids = self.add('Alpha', 6)
        self.limits(limits={'Alpha': 1})
        schedule = self.desk.schedule
        schedule.background = False
        now = 10000
        schedule.clock = lambda: now
        profile = self.desk.handle('profile-save', dict(storage='session', target=TARGET, name='test'))['profiles'][0]
        task = self.desk.handle('schedule', dict(action='create', confirm=True, storage='session', ids=ids,
                                                 profile_id=profile['id'], interval_min=15))['created']
        now += 900
        checks = Checks(self.names, 1)
        with patch.object(personal_check, 'check_one', checks):
            self.assertEqual(schedule.action({'action': 'run-due'})['started'], task)
            self.assertTrue(checks.ready.wait(3))
            self.assertEqual(self.limits()['queued'], {'Alpha': 5})
            self.desk.handle('schedule', dict(action='delete', id=task))
            self.finish()
        self.assertEqual(checks.calls, ids[:1])
        self.assertEqual(sum(checks.current.values()), 0)

    def test_replacement_is_atomic_and_rejects_unknown_unsafe_duplicate_or_wrongly_typed_names(self):
        self.add('Alpha', 1)
        self.add('Beta', 1)
        self.add('', 1)
        self.add('192.0.2.1', 1)
        self.assertEqual(self.limits()['providers'], ['Alpha', 'Beta'])
        self.limits(limits={'Alpha': 8, 'Beta': 1})
        self.assertEqual(self.limits(limits={'Alpha': 3})['limits'], {'Alpha': 3})
        bad = [None, [], {'Alpha': 1, 'alpha': 3}, {'Beta': 1, 'missing': 2},
               {'': 1}, {'Alpha\n': 2}, {'192.0.2.1': 2}, {1: 1}, {str(i): 1 for i in range(1001)}]
        bad.extend({'Alpha': n} for n in (False, True, 0, 9, -1, 1.0, '3', None))
        for value in bad:
            with self.subTest(value=value), self.assertRaises(personal.PersonalError):
                self.limits(limits=value)
            self.assertEqual(self.limits()['limits'], {'Alpha': 3})
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
            self.limits(limits={}, other='bad')
        with patch.object(self.desk.sync, 'busy', True), self.assertRaisesRegex(personal.PersonalError, 'busy'):
            self.limits(limits={})
        self.assertFalse(list(self.home.iterdir()))
        self.desk.close()
        with self.assertRaisesRegex(personal.PersonalError, 'unavailable'):
            self.limits()
        other = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(other.close)
        self.assertEqual(other.handle('provider-limits', {})['limits'], {})

    def test_limits_cannot_be_assigned_to_an_expired_or_removed_provider(self):
        expired = self.add('Expired', 1)
        removed = self.add('Removed', 1)
        self.limits(limits={'Expired': 2, 'Removed': 1})
        self.desk.handle('update', dict(ids=expired, provider='Expired', expires='2000-01-01'))
        self.desk.handle('delete', dict(ids=removed))
        self.assertEqual(self.limits()['providers'], [])
        self.assertEqual(self.limits()['limits'], {})
        for name in ('Expired', 'Removed'):
            with self.assertRaisesRegex(personal.PersonalError, 'unknown_provider'):
                self.limits(limits={name: 1})

    def test_failed_worker_launch_does_not_leave_a_visible_queue(self):
        ids = self.add('Alpha', 4)
        self.limits(limits={'Alpha': 1})
        with patch.object(threading.Thread, 'start', side_effect=RuntimeError('failed')):
            with self.assertRaisesRegex(personal.PersonalError, 'unavailable'):
                self.start(ids)
        self.assertEqual(self.limits()['queued'], {})
        self.assertFalse(self.desk.running)
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            self.start(ids)
            self.finish()
        self.assertEqual(self.desk.progress['checked'], 4)

    def test_authenticated_local_route_returns_counts_only_and_preserves_report_dispatch(self):
        with patch.object(version_notice.VersionNotice, 'start'):
            server = ServerFixture(self.home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: None
        ticket = desk.handle('preview', {'text': 'owned.invalid:8400'})['ticket']
        desk.handle('import', dict(ticket=ticket, storage='session', provider='Alpha', note='private-note'))
        url = '/api/personal/provider-limits'
        with patch.object(desk.sync, 'handle', side_effect=AssertionError('unexpected provider sync')):
            response = server.client.post(url, json={'limits': {'Alpha': 2}})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            self.assertEqual(response.json(), dict(providers=['Alpha'], limits={'Alpha': 2}, global_limit=8,
                                                   running=False, active={}, queued={}, limited=[]))
            for invalid in ('{"limits":{"Alpha":1,"Alpha":2}}', '{"limits":{"Alpha":true}}', '{"unexpected":1}'):
                self.assertEqual(server.client.post(url, content=invalid).status_code, 400)
            self.assertEqual(server.client.post(url, json={'limits': {'private-note': 3}}).json()['code'],
                             'unknown_provider')
            current = server.client.post(url, json={}).json()
            self.assertNotIn('private-note', json.dumps(current))
            self.assertEqual(current, response.json())
            request = dict(providers=['Alpha', 'Beta'], profiles=['0' * 24], sample=1)
            report = server.client.post('/api/personal/provider-report', json=request)
            self.assertEqual(report.json()['schema'], 'provider-report/1')
