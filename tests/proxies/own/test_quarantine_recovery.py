"""Private schedule recovery through the desktop API and an in-memory transport."""
from contextlib import closing
import errno
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


NOW = 1_800_000_000
INTERVAL = 900
TARGET = 'https://qa.invalid/health'


class Recovery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.clock = self.enterContext(patch.object(time, 'time', return_value=NOW))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(home)))
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.schedule = self.desk.schedule
        self.schedule.clock = self.clock
        self.schedule.monotonic = self.clock
        self.schedule.background = False
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))
        self.enterContext(patch.object(personal_check, 'private_client', side_effect=self.client))
        self.calls = []
        self.reply = 200
        self.headers = {}
        self.profile = self.api('profile-save', storage='session', name='QA', target=TARGET,
                                interval_min=0)['profiles'][0]['id']

    def client(self, endpoint, address, auth, config):
        async def respond(request):
            self.calls.append((auth[0], str(request.url)))
            if self.reply == 'refused':
                trace = request.extensions['trace']
                await trace('connection.connect_tcp.started', dict(host=address, port=endpoint.port))
                await trace('connection.connect_tcp.failed', dict(exception=ConnectionRefusedError()))
                raise httpx.ConnectError('synthetic refusal')
            return httpx.Response(self.reply, headers=self.headers, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

    def api(self, operation, code=200, **body):
        response = self.server.client.post('/api/personal/' + operation, json=body)
        self.assertEqual(response.status_code, code, response.text[:128])
        self.assertNotIn('private-marker', response.text)
        return response.json()

    def add(self, login):
        ticket = self.api('preview', text=f'owned.invalid:8412:{login}:private-marker')['ticket']
        data = self.api('import', ticket=ticket, storage='session', provider='Mine', note=login, limit_mb=1)
        return next(x['id'] for x in data['items'] if x['note'] == login)

    def create(self, *ids, **changes):
        request = dict(action='create', confirm=True, ids=list(ids), storage='session',
                       profile_id=self.profile, interval_min=15)
        request.update(changes)
        return self.api('schedule', **request)['created']

    def wait(self):
        self.desk.worker.join(3)
        self.assertFalse(self.desk.running)

    def history(self, key):
        return next(x['history'] for x in self.api('list')['items'] if x['id'] == key)

    def quarantine(self, key, end=NOW + 3, reply='refused'):
        self.reply = reply
        for offset in (2, 1, 0):
            self.clock.return_value = end - offset
            self.api('check', ids=[key], target=TARGET)
            self.wait()
            self.assertEqual(self.history(key)['quarantined'], offset == 0)
        self.reply = 200

    def tick(self, at, expected=None):
        self.clock.return_value = at
        data = self.schedule.action({'action': 'run-due'})
        self.assertEqual(data['started'], expected)
        if expected is not None:
            self.wait()
            data = self.schedule.action({'action': 'run-due'})
            self.assertEqual(data['finished'], expected)
        return data['plans']

    def test_explicit_schedule_only_and_recovery_restores_normal_frequency(self):
        key = self.add('one')
        self.quarantine(key)
        self.calls.clear()
        self.api('schedule', 400, action='run-due')
        self.api('schedule', 400, action='create', confirm=False, ids=[key], storage='session',
                 profile_id=self.profile, interval_min=15)
        self.assertEqual(self.tick(NOW + 3), [])
        plan = self.create(key)
        self.api('check', 400, ids=[key], target=TARGET)
        for n in (1, 2, 3):
            self.tick(NOW + 3 + n*INTERVAL)
        due = NOW + 3 + 4*INTERVAL
        self.tick(due - 1)
        self.assertEqual(self.calls, [])
        self.tick(due, plan)
        self.assertFalse(self.history(key)['quarantined'])
        self.tick(due + INTERVAL, plan)
        self.api('schedule', action='delete', id=plan)
        self.tick(due + 10*INTERVAL)
        self.assertEqual(self.calls, [('one', TARGET)] * 2)

    def test_mixed_selection_excludes_early_over_budget_and_unselected_logins(self):
        a, b, good, capped, outside = [self.add(login) for login in ('a', 'b', 'good', 'cap', 'outside')]
        self.quarantine(a)
        self.quarantine(capped, end=NOW + 6)
        self.quarantine(outside, end=NOW + 9)
        plan = self.create(a, b, good, capped)
        self.quarantine(b, end=NOW + 100)
        self.api('provider-limits', limits={'Mine': 1})
        conn = self.desk._db['session']
        conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY, ceiling INTEGER NOT NULL)')
        conn.execute('INSERT INTO private_holds VALUES(?,1000000)', (capped,))
        self.calls.clear()
        self.reply = 'refused'
        row, = self.tick(NOW + 9 + 4*INTERVAL, plan)
        self.assertEqual(self.calls, [('a', TARGET), ('good', TARGET)])
        self.assertEqual((row['last']['checked'], row['last']['skipped']), (2, 2))
        self.assertEqual(self.history(a)['failure_streak'], 4)
        self.calls.clear()
        self.reply = 200
        self.tick(NOW + 9 + 5*INTERVAL, plan)
        self.assertEqual(self.calls, [('b', TARGET), ('good', TARGET)])
        self.assertTrue(self.history(a)['quarantined'])
        self.assertTrue(self.history(capped)['quarantined'])
        self.assertFalse(self.history(b)['quarantined'])

    def test_existing_half_hour_plan_enters_quarantine_and_waits_two_hours(self):
        key = self.add('one')
        plan = self.create(key, interval_min=30)
        self.reply = 'refused'
        for n in (1, 2, 3):
            self.tick(NOW + n * 1800, plan)
        self.assertTrue(self.history(key)['quarantined'])
        self.reply = 200
        for n in (4, 5, 6):
            self.tick(NOW + n * 1800)
        self.assertEqual(len(self.calls), 3)
        self.tick(NOW + 7 * 1800, plan)
        self.assertEqual(len(self.calls), 4)
        self.assertFalse(self.history(key)['quarantined'])

    def test_site_block_is_not_retried_and_login_rejection_pauses(self):
        a, b = self.add('a'), self.add('b')
        self.quarantine(a)
        self.quarantine(b, end=NOW + 6, reply=407)
        first = self.create(a)
        second = self.create(b)
        self.calls.clear()
        self.reply = 403
        due = NOW + 6 + 4*INTERVAL
        self.tick(due, first)
        plans = self.tick(due + 60)
        self.assertEqual(next(p['reason'] for p in plans if p['id'] == second), 'auth_failed')
        self.assertTrue(self.history(a)['quarantined'])
        self.tick(due + 8*INTERVAL)
        self.assertEqual(self.calls, [('a', TARGET)])

    def test_service_retry_after_and_overlapping_plans(self):
        key = self.add('one')
        self.quarantine(key)
        first = self.create(key)
        other = self.api('profile-save', storage='session', name='Other', target=TARGET + '/other')
        profile = next(p['id'] for p in other['profiles'] if p['name'] == 'Other')
        self.create(key, profile_id=profile)
        self.calls.clear()
        due = NOW + 3 + 4*INTERVAL
        self.headers = {'Retry-After': '7200'}
        self.reply = 429
        row = self.tick(due, first)[0]
        self.assertEqual(row['last']['error'], 'target_unavailable')
        self.assertEqual(row['backoff_until'], due + 7200)
        self.tick(due + 60)
        self.tick(due + 4*INTERVAL)
        self.tick(due + 7200 - 1)
        self.assertEqual(self.calls, [('one', TARGET)])
        self.reply = 503
        row = self.tick(due + 7200, first)[0]
        self.assertEqual(row['backoff_until'], due + 14400)
        self.assertTrue(self.history(key)['quarantined'])
        self.assertEqual(self.calls, [('one', TARGET)] * 2)

    def test_offline_deferral_uses_slow_cadence_and_expiration_pauses(self):
        key = self.add('one')
        self.quarantine(key)
        plan = self.create(key)
        due = NOW + 3 + 4*INTERVAL
        self.calls.clear()
        self.resolve.reset_mock()
        self.resolve.side_effect = OSError(errno.ENETDOWN, 'offline')
        row, = self.tick(due, plan)
        self.assertEqual(row['last']['error'], 'network_down')
        self.tick(due + 2*INTERVAL)
        self.resolve.assert_awaited_once()
        self.api('update', ids=[key], provider='Mine', expires='2000-01-01')
        row, = self.tick(due + 4*INTERVAL)
        self.assertEqual((row['state'], row['reason']), ('paused', 'revision_changed'))
        self.assertEqual(self.calls, [])
