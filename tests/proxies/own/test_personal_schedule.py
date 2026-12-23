"""Repeat plans for private accesses. The desk and the network are fully replaced."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check, schedule as personal_schedule
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network


PROFILE = 'a' * 24
OTHER = 'b' * 24
SPEC = dict(target='https://qa.invalid/health', expected_status=200, interval_min=0)
NAME = 'secret-profile-name'
PROXY = 'http://owned.invalid:8412'


class FileVaultStub:
    """Any object identity; a new one stands for a re-unlocked file."""


class FakeDesk:
    """Only the public handle() surface the schedule is allowed to use."""

    def __init__(self):
        self.items = {}
        self.profiles = [dict(storage='session', id=PROFILE, name=NAME, spec=dict(SPEC)),
                         dict(storage='file', id=PROFILE, name=NAME, spec=dict(SPEC))]
        self.calls = []
        self.running = False
        self.progress = {}
        self.refuse = None
        self.outcome = 'passed'
        self.error = None
        self.stamp = 1000.0
        self._file = FileVaultStub()
        self.lock = threading.RLock()

    def add(self, key, storage='session', status='unchecked', revision=1):
        self.items[key] = dict(id=key, storage=storage, status=status, revision=revision, proxy=PROXY,
                               provider='Provider', note='private-note', checked_at=None)

    def handle(self, action, body):
        with self.lock:
            self.calls.append((action, json.loads(json.dumps(body))))
            if action == 'list':
                visible = [dict(i) for i in self.items.values()
                           if i['storage'] != 'file' or self._file is not None]
                profiles = [dict(p, spec=dict(p['spec'])) for p in self.profiles
                            if p['storage'] != 'file' or self._file is not None]
                return dict(items=visible, profiles=profiles, running=self.running,
                            progress=dict(self.progress), file_unlocked=self._file is not None)
            if action == 'stop':
                self.running = False
                return {}
            if action == 'check':
                if self.running:
                    raise PersonalError('busy')
                if self.refuse:
                    raise PersonalError(self.refuse)
                self.running = True
                self.stamp += 1
                for key in body['ids']:
                    self.items[key].update(status=self.outcome, checked_at=self.stamp)
                self.progress = dict(checked=len(body['ids']), total=len(body['ids']), skipped=0)
                self.outcomes = {self.outcome: len(body['ids'])}
                if self.error:
                    self.progress['error'] = self.error
                return dict(started=True)
            raise AssertionError(action)

    def finish(self):
        with self.lock:
            self.running = False

    def checks(self):
        return [body for action, body in self.calls if action == 'check']


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.desk = FakeDesk()
        self.desk.add('acc-1')
        self.desk.add('acc-2')
        self.desk.add('acc-3')
        self.clock = Clock()
        self.plan = personal_schedule.Schedule(self.desk, clock=self.clock, background=False)
        self.addCleanup(self.plan.close)

    def create(self, ids=('acc-1', 'acc-2'), **extra):
        body = dict(action='create', confirm=True, ids=list(ids), storage='session',
                    profile_id=PROFILE, interval_min=30)
        body.update(extra)
        return self.plan.action(body)

    def due(self):
        return self.plan.action({'action': 'run-due'})

    def advance(self, minutes):
        self.clock.now += minutes * 60

    def run_once(self):
        started = self.due()['started']
        self.desk.finish()
        finished = self.due()['finished']
        return started, finished

    def test_creation_requires_explicit_confirmed_valid_selection(self):
        cases = [
            (dict(confirm=False), 'confirmation_required'),
            (dict(confirm='true'), 'confirmation_required'),
            (dict(storage='system'), 'select_storage'),
            (dict(interval_min=14), 'invalid_interval'),
            (dict(interval_min=10081), 'invalid_interval'),
            (dict(interval_min=True), 'invalid_interval'),
            (dict(interval_min=30.0), 'invalid_interval'),
            (dict(ids=[]), 'invalid_selection'),
            (dict(ids=['acc-1', 'acc-1']), 'invalid_selection'),
            (dict(ids=['acc-1', 'missing']), 'invalid_selection'),
            (dict(ids='acc-1'), 'invalid_selection'),
            (dict(profile_id=OTHER), 'invalid_selection'),
            (dict(profile_id='../x'), 'invalid_selection'),
            (dict(all=True), 'invalid_request'),
        ]
        for extra, code in cases:
            with self.subTest(extra=extra):
                with self.assertRaises(PersonalError) as caught:
                    self.create(**extra)
                self.assertEqual(caught.exception.code, code)
        self.desk.items['acc-3']['status'] = 'expired'
        with self.assertRaisesRegex(PersonalError, 'invalid_selection'):
            self.create(ids=['acc-3'])
        self.desk.add('in-file', storage='file')
        with self.assertRaisesRegex(PersonalError, 'invalid_selection'):
            self.create(ids=['acc-1', 'in-file'])
        self.desk.profiles[0]['spec']['interval_min'] = 60
        with self.assertRaisesRegex(PersonalError, 'invalid_interval'):
            self.create()
        self.assertEqual(self.plan.action({'action': 'list'})['plans'], [])
        self.assertEqual(self.desk.checks(), [])

    def test_runs_only_selected_ids_through_desk_check_after_interval(self):
        created = self.create()
        self.assertIn('created', created)
        with self.assertRaisesRegex(PersonalError, 'plan_exists'):
            self.create(ids=['acc-2', 'acc-1'])
        self.assertEqual(self.due()['started'], None, 'no run before the first interval')
        self.advance(30)
        started, finished = self.run_once()
        self.assertEqual(started, created['created'])
        self.assertEqual(finished, started)
        self.assertEqual(self.desk.checks(), [dict(SPEC, ids=['acc-1', 'acc-2'])])
        self.assertNotIn('retry_quarantined', self.desk.checks()[0])
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual(row['last']['checked'], 2)
        self.assertEqual(row['last']['passed'], 2)
        self.assertEqual(row['next_at'], self.clock.now + 30 * 60)
        self.advance(29)
        self.assertEqual(self.due()['started'], None)
        self.advance(1)
        self.assertIsNotNone(self.due()['started'])
        self.assertEqual(len(self.desk.checks()), 2)

    def test_in_flight_run_waits_for_the_desk(self):
        self.create()
        self.advance(30)
        self.assertIsNotNone(self.due()['started'])
        self.advance(60)
        result = self.due()
        self.assertEqual((result['started'], result['finished']), (None, None))
        self.assertTrue(result['plans'][0]['running'])
        self.assertEqual(len(self.desk.checks()), 1)

    def test_service_refusal_keeps_growing_backoff(self):
        self.create()
        self.desk.error = 'target_unavailable'  # what a 429 or 503 becomes in the desk
        self.advance(30)
        self.run_once()
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual(row['state'], 'active')
        self.assertEqual(row['failures'], 1)
        self.assertEqual(row['backoff_until'], self.clock.now + 60 * 60)
        self.advance(30)
        self.assertEqual(self.due()['started'], None, 'backoff outlasts the interval')
        self.advance(30)
        self.run_once()
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual(row['backoff_until'], self.clock.now + 120 * 60)
        self.desk.error = None
        self.advance(120)
        self.run_once()
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((row['failures'], row['backoff_until']), (0, None))
        self.assertEqual(len(self.desk.checks()), 3)

    def test_busy_cooldown_and_listener_refusals_are_not_bypassed(self):
        self.create()
        self.advance(30)
        self.desk.refuse = 'busy'
        self.assertEqual(self.due()['started'], None)
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual(row['backoff_until'], self.clock.now + personal_schedule.BUSY_RETRY)
        self.assertEqual(self.due()['started'], None)
        self.desk.refuse = 'interval_active'
        self.advance(5)
        self.assertEqual(self.due()['started'], None)
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((row['state'], row['last']['outcome']), ('active', 'interval_active'))
        self.assertEqual(row['next_at'], self.clock.now + 30 * 60)
        self.desk.refuse = 'invalid_target'
        self.advance(30)
        self.due()
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((row['state'], row['reason']), ('paused', 'profile_changed'))

    def test_changed_revision_profile_or_selection_pauses_without_check(self):
        for change, reason in (
                (lambda: self.desk.items['acc-1'].update(revision=2), 'revision_changed'),
                (lambda: self.desk.items.pop('acc-2'), 'selection_changed'),
                (lambda: self.desk.profiles[0]['spec'].update(contains='other'), 'profile_changed'),
                (lambda: self.desk.profiles.pop(0), 'profile_changed'),
                (lambda: self.desk.items['acc-1'].update(status='auth_failed'), 'auth_failed')):
            with self.subTest(reason=reason):
                self.setUp()
                self.create()
                change()
                self.advance(30)
                self.assertEqual(self.due()['started'], None)
                row = self.plan.action({'action': 'list'})['plans'][0]
                self.assertEqual((row['state'], row['reason']), ('paused', reason))
                self.assertNotIn('ids', row)
                self.assertEqual(self.desk.checks(), [])
                self.advance(10080)
                self.due()
                self.assertEqual(self.desk.checks(), [], 'paused plans never resume on their own')

    def test_revoked_login_during_run_pauses(self):
        self.create()
        self.desk.outcome = 'auth_failed'
        self.advance(30)
        self.run_once()
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((row['state'], row['reason']), ('paused', 'auth_failed'))
        self.desk.outcome = 'passed'
        self.desk.items['acc-1']['status'] = 'passed'
        self.advance(600)
        self.due()
        self.assertEqual(len(self.desk.checks()), 1)

    def test_file_relock_never_resumes_automatically(self):
        self.desk.add('in-file', storage='file')
        self.desk._file = None
        with self.assertRaisesRegex(PersonalError, 'vault_locked'):
            self.create(ids=['in-file'], storage='file')
        self.desk._file = FileVaultStub()
        self.create(ids=['in-file'], storage='file')
        listed = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual(listed['ids'], ['in-file'])
        self.desk._file = None  # locked
        listed = self.plan.action({'action': 'list'})['plans'][0]
        self.assertNotIn('ids', listed)
        self.assertNotIn('profile_id', listed)
        self.desk._file = FileVaultStub()  # unlocked again by the user
        self.advance(30)
        self.assertEqual(self.due()['started'], None)
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((row['state'], row['reason']), ('paused', 'vault_locked'))
        self.assertEqual(self.desk.checks(), [])

    def test_locked_vault_reported_by_run_pauses(self):
        self.create()
        self.desk.error = 'vault_locked'
        self.advance(30)
        self.run_once()
        row = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((row['state'], row['reason']), ('paused', 'vault_locked'))

    def test_wake_from_sleep_runs_each_plan_once_and_spaced(self):
        self.create(ids=['acc-1'])
        self.create(ids=['acc-2'])
        self.create(ids=['acc-3'])
        self.advance(7 * 24 * 60)  # a week of sleep
        started, _ = self.run_once()
        self.assertIsNotNone(started)
        self.assertEqual(self.due()['started'], None, 'a gap follows every run')
        self.clock.now += personal_schedule.MIN_GAP
        self.run_once()
        self.clock.now += personal_schedule.MIN_GAP
        self.run_once()
        self.clock.now += personal_schedule.MIN_GAP
        self.assertEqual(self.due()['started'], None)
        self.assertEqual(sorted(b['ids'][0] for b in self.desk.checks()), ['acc-1', 'acc-2', 'acc-3'])

    def test_status_reveals_no_names_addresses_or_targets(self):
        self.create()
        self.advance(30)
        self.run_once()
        text = json.dumps(self.plan.action({'action': 'list'}))
        for marker in (NAME, 'owned.invalid', 'qa.invalid', 'Provider', 'private-note', '/health'):
            self.assertNotIn(marker, text)

    def test_delete_stops_only_its_own_run(self):
        created = self.create()['created']
        with self.assertRaisesRegex(PersonalError, 'invalid_selection'):
            self.plan.action({'action': 'delete', 'id': 'unknown'})
        self.plan.action({'action': 'delete', 'id': created})
        self.assertNotIn(('stop', {}), self.desk.calls)
        created = self.create()['created']
        self.advance(30)
        self.due()
        self.assertEqual(self.plan.action({'action': 'delete', 'id': created})['plans'], [])
        self.assertIn(('stop', {}), self.desk.calls)

    def test_bad_requests_and_close(self):
        for payload in (None, [], {'action': 'start'}, {'action': 'list', 'ids': []},
                        {'action': 'run-due', 'force': True}):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(PersonalError, 'invalid_request'):
                    self.plan.action(payload)
        self.plan.close()
        with self.assertRaisesRegex(PersonalError, 'unavailable'):
            self.plan.action({'action': 'list'})


class ThreadTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(offline_network())
        self.desk = FakeDesk()
        self.desk.add('acc-1')

    def threads(self):
        return [t for t in threading.enumerate() if t.name == 'personal-schedule']

    def wait(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(.01)
        return False

    def test_one_thread_only_while_active_plans_exist(self):
        clock = Clock()
        plan = personal_schedule.Schedule(self.desk, clock=clock)
        self.addCleanup(plan.close)
        plan.action({'action': 'list'})
        self.assertEqual(self.threads(), [], 'no autostart without plans')
        created = plan.action(dict(action='create', confirm=True, ids=['acc-1'], storage='session',
                                   profile_id=PROFILE, interval_min=15))['created']
        self.assertEqual(len(self.threads()), 1)
        plan.action({'action': 'list'})
        self.assertEqual(len(self.threads()), 1)
        clock.now += 15 * 60
        with patch.object(personal_schedule, 'POLL_RUNNING', .01):
            plan.wake.set()
            self.assertTrue(self.wait(lambda: self.desk.checks()))
            self.desk.finish()
            self.assertTrue(self.wait(lambda: plan.action({'action': 'list'})['plans'][0]['last']))
        self.assertEqual(len(self.desk.checks()), 1)
        plan.action({'action': 'delete', 'id': created})
        self.assertTrue(self.wait(lambda: not self.threads()))
        plan.close()
        self.assertEqual(self.threads(), [])

    def test_close_joins_the_thread(self):
        plan = personal_schedule.Schedule(self.desk, clock=Clock())
        plan.action(dict(action='create', confirm=True, ids=['acc-1'], storage='session',
                         profile_id=PROFILE, interval_min=15))
        self.assertEqual(len(self.threads()), 1)
        plan.close()
        self.assertEqual(self.threads(), [])
        self.assertEqual(self.desk.checks(), [])


class RealDeskTest(unittest.TestCase):
    """The real desk performs the check; its proxy client is a mock transport."""

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(offline_network())
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.replies, self.requests = [], []
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'))

        def respond(request):
            self.requests.append(str(request.url))
            return httpx.Response(self.replies.pop(0), content=b'ok')

        def client(endpoint, address, auth, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        self.enterContext(patch.object(personal_check, 'private_client', side_effect=client))
        self.offset = 0.0
        self.plan = personal_schedule.Schedule(self.desk, clock=lambda: time.time() + self.offset,
                                               background=False)
        self.addCleanup(self.plan.close)

    def add(self, storage, login):
        ticket = self.desk.handle('preview', dict(text=f'owned.invalid:8412:{login}:private-marker'))['ticket']
        result = self.desk.handle('import', dict(ticket=ticket, storage=storage, provider='Mine'))
        return next(x['id'] for x in result['items'] if x['storage'] == storage)

    def profile(self, storage):
        result = self.desk.handle('profile-save', dict(name='health', storage=storage, target=SPEC['target'],
                                                        expected_status=200, interval_min=0))
        return next(p['id'] for p in result['profiles'] if p['storage'] == storage)

    def run_plan(self):
        self.offset += 15 * 60 + personal_schedule.MIN_GAP
        result = self.plan.action({'action': 'run-due'})
        if result['started'] and self.desk.worker:
            self.desk.worker.join(5)
        return result['started'], self.plan.action({'action': 'run-due'})['finished']

    def test_session_plan_checks_through_the_desk(self):
        key = self.add('session', 'one')
        self.add('session', 'two')  # never widened into the plan
        task = self.profile('session')
        self.plan.action(dict(action='create', confirm=True, ids=[key], storage='session',
                              profile_id=task, interval_min=15))
        self.replies.append(200)
        started, finished = self.run_plan()
        self.assertEqual(started, finished)
        self.assertEqual(self.requests, [SPEC['target']])
        row = next(i for i in self.desk.handle('list', {})['items'] if i['id'] == key)
        self.assertEqual(row['status'], 'passed')
        self.assertEqual(row['history']['sites'][0]['profile_id'], task)
        self.replies.append(429)
        self.run_plan()
        listed = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual(listed['last']['error'], 'target_unavailable')
        self.assertEqual(listed['failures'], 1)
        self.assertNotIn('private-marker', json.dumps(listed))
        started, _ = self.run_plan()
        self.assertIsNone(started, 'service backoff is kept')
        self.assertEqual(len(self.requests), 2)
        ticket = self.desk.handle('rotate', dict(ids=[key], password='new-private-marker'))
        self.assertEqual(ticket['changed'], [key])
        self.offset += 7 * 86400
        self.assertIsNone(self.run_plan()[0])
        listed = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((listed['state'], listed['reason']), ('paused', 'revision_changed'))
        self.assertEqual(len(self.requests), 2)

    @unittest.skipUnless(file_vault.supported(), 'encrypted file vault is unavailable')
    def test_file_lock_and_unlock_keeps_plan_paused(self):
        phrase = 'synthetic file passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        key = self.add('file', 'one')
        task = self.profile('file')
        self.plan.action(dict(action='create', confirm=True, ids=[key], storage='file',
                              profile_id=task, interval_min=15))
        self.replies.append(200)
        self.assertIsNotNone(self.run_plan()[0])
        self.desk.handle('vault-lock', {})
        self.assertNotIn('ids', self.plan.action({'action': 'list'})['plans'][0])
        self.desk.handle('vault-unlock', dict(password=phrase))
        self.assertIsNone(self.run_plan()[0])
        listed = self.plan.action({'action': 'list'})['plans'][0]
        self.assertEqual((listed['state'], listed['reason']), ('paused', 'vault_locked'))
        self.assertEqual(len(self.requests), 1)


if __name__ == '__main__':
    unittest.main()
