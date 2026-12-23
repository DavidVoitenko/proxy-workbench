"""Public calendar admission using synthetic observation history and an offline transport."""
from functools import partial
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs, schedule_runtime, schedule as scheduler
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import public_quarantine
from tests.support.offline_guard import offline_network
from tests.proxies.checks.test_result_stability import AUTH, REFUSED, PASS
from tests.proxies.checks.test_workbench import config
from tests.support.workbench_support import add_candidate, store_profile


NOW = 1_800_000_000
A, B, C = (f'http://192.0.2.{i}:8080' for i in range(1, 4))
PROFILE = 'scheduled-fixture'
PUBLIC = db.PUBLIC_COLLECTION_ID


class ScheduleQuarantine(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = NOW
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.enterContext(patch.object(scheduler, 'Scheduler', partial(scheduler.Scheduler, clock=lambda: self.now)))
        def job_store(workbench):
            return workbench._store('jobs', lambda: jobs.JobStore(workbench.conn, clock=lambda: self.now))

        self.enterContext(patch.object(proxytool.Workbench, 'jobs', job_store))
        self.enterContext(patch.object(scheduler, 'read_system_signal', scheduler.PowerSignal.unknown))
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.config = dict(config(), attempts=1, timeout=5, request_profile_digest='network-a')  # a busy machine needs more than 0.3 s
        store_profile(self.conn, PROFILE, self.config)
        (self.home / 'last-profile.txt').write_text(PROFILE, encoding='utf-8')
        self.clock = scheduler.Scheduler(self.workbench.schedules(), power_reader=scheduler.PowerSignal.unknown)
        self.calls = []
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))

    def client(self, proxy, settings):
        def answer(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def history(self, proxy, samples=(AUTH, REFUSED, REFUSED), *, last=NOW, **scope):
        endpoint = add_candidate(self.conn, proxy)
        for index, sample in enumerate(samples):
            at = last - (len(samples) - index - 1)
            row = dict(proxy=proxy, endpoint_id=endpoint, collection_id=PUBLIC, profile_id=PROFILE,
                       profile_revision=1, network_id='network-a', access_id=db.PUBLIC_ACCESS_ID,
                       access_revision=1, checked_at=at, samples=[sample], history=dict(last_ok=at if sample['ok'] else None))
            row.update(scope)
            proxytool.record_observation(self.conn, row, job_id=None, endpoint_id=endpoint,
                                         access=proxytool.PUBLIC_ACCESS, profile=row['profile_id'],
                                         profile_revision=row['profile_revision'])
        self.conn.commit()

    def schedule(self, name='repeat', **fields):
        self.clock.add(dict(id=name, interval_minutes=1, **fields))
        self.workbench.schedules().save_state(name, scheduler.ScheduleState(activated_at=self.now - 60))

    def tick(self):
        dispatch = schedule_runtime.ScheduleRuntime(self.home).tick()
        self.assertEqual(dispatch['failed'], [])
        key, = dispatch['submitted']
        return self.workbench.jobs().job(key)

    def execute(self, job):
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['job_id'], job.id)
        self.assertNotEqual(report['state'], 'failed', report)
        return report

    def counters(self, job):
        row = self.conn.execute('SELECT counters_json FROM schedule_run WHERE id=?',
                                (job.scope.filters['schedule_run_id'],)).fetchone()
        return json.loads(row[0])

    def queued(self, job):
        return [item.endpoint_id for item in self.workbench.jobs().items(job.id)]

    def test_calendar_skips_only_confirmed_failures_and_readmits_at_exact_deadline(self):
        self.history(A)
        self.history(B, (REFUSED, REFUSED))
        self.history(C, (dict(ok=False, status=403, target=0, attempt=1, error='HTTP_403'),) * 3)
        self.schedule(action='recheck', budgets=dict(concurrency=1, requests=5))
        job = self.tick()
        self.assertEqual(self.queued(job), sorted(map(db.endpoint_id, (B, C))))
        self.assertEqual(job.scope.budgets['workers'], 1)
        self.assertEqual(job.scope.filters['quarantine_skipped'], 1)
        self.assertEqual(job.scope.filters['quarantine_until'], NOW + public_quarantine.INITIAL_DELAY)
        self.assertEqual(schedule_runtime.ScheduleRuntime(self.home).tick()['submitted'], [])
        report = self.execute(job)
        self.assertEqual(report['state'], 'succeeded')
        self.assertEqual((report['result']['checked'], report['result']['scope_candidates']), (2, 2))
        self.assertCountEqual(self.calls, [B, C])
        self.assertEqual(self.counters(job)['quarantine_skipped'], 1)
        self.assertNotIn(A, json.dumps(self.counters(job)))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                           (PUBLIC,)).fetchone()[0], 3)
        self.now = NOW + public_quarantine.INITIAL_DELAY - 60
        self.assertNotIn(db.endpoint_id(A), self.queued(self.tick()))
        self.now += 60
        self.assertIn(db.endpoint_id(A), self.queued(self.tick()))

    def test_all_deferred_preserves_publication_and_job_identity_across_restart(self):
        self.history(A)
        pointer = self.home / 'exports' / 'current.json'
        pointer.parent.mkdir()
        pointer.write_bytes(b'{"generation":"previous"}')
        self.schedule()
        job = self.tick()
        self.assertEqual(self.queued(job), [])
        payload = self.counters(job)
        occurrence = scheduler.RunRequest(schedule_id='repeat', run_id=payload['run_id'], reason=payload['reason'],
                                          scheduled_for=payload['scheduled_for'], requested_at=payload['requested_at'])
        add_candidate(self.conn, B)
        self.conn.commit()
        self.now += public_quarantine.INITIAL_DELAY
        replay = jobrunner.submit_schedule(self.home, occurrence)
        self.assertEqual(replay.id, job.id)
        with patch.object(proxytool, 'scan') as scan, patch.object(proxytool, 'export') as export:
            report = self.execute(job)
            scan.assert_not_called()
            export.assert_not_called()
        self.assertEqual(pointer.read_bytes(), b'{"generation":"previous"}')
        self.assertEqual(report['state'], 'partial')
        self.assertEqual(report['result']['stop_reason'], 'E_PUBLIC_QUARANTINE')
        self.assertEqual(self.counters(job)['usage'], dict(requests=0, bytes=0, seconds=0))
        self.assertEqual(self.counters(job)['quarantine_skipped'], 1)
        self.assertEqual(self.workbench.jobs().checkpoint(job.id, 'execution')['state']['checked'], 0)
        self.assertEqual(self.calls, [])

    def test_empty_collection_does_not_expand_after_submission(self):
        pointer = self.home / 'exports' / 'current.json'
        pointer.parent.mkdir()
        pointer.write_bytes(b'{"generation":"previous"}')
        self.schedule()
        job = self.tick()
        add_candidate(self.conn, A)
        self.conn.commit()
        with patch.object(proxytool, 'scan') as scan, patch.object(proxytool, 'export') as export:
            report = self.execute(job)
            scan.assert_not_called()
            export.assert_not_called()
        self.assertEqual(report['state'], 'partial')
        self.assertEqual(report['result']['stop_reason'], 'E_STATE_NO_OBSERVATION')
        self.assertEqual(self.counters(job)['quarantine_skipped'], 0)
        self.assertEqual(self.counters(job)['usage'], dict(requests=0, bytes=0, seconds=0))
        ledger = self.workbench.schedules().load_state('repeat').counters
        self.assertEqual((ledger.requests, ledger.bytes, ledger.seconds), (0, 0, 0))
        self.assertEqual(pointer.read_bytes(), b'{"generation":"previous"}')
        self.assertEqual(self.calls, [])

    def test_third_failure_after_submission_skips_without_inflating_checked(self):
        self.history(A, (REFUSED, AUTH), last=self.now - 2)
        self.history(B, (PASS,))
        self.schedule(action='check')
        job = self.tick()
        self.assertEqual(len(self.queued(job)), 2)
        self.history(A, (REFUSED,))
        report = self.execute(job)
        self.assertEqual(self.calls, [B])
        self.assertEqual(report['result']['quarantine_skipped'], 1)
        self.assertEqual(self.counters(job)['quarantine_skipped'], 1)
        self.assertEqual((report['result']['scope_candidates'], report['result']['checked']), (1, 1))
        blocked, = self.workbench.jobs().items(job.id, state='blocked')
        self.assertEqual((blocked.endpoint_id, blocked.error_code, blocked.observation_id),
                         (db.endpoint_id(A), 'E_PUBLIC_QUARANTINE', None))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations WHERE job_id=?',
                                           (job.id,)).fetchone()[0], 1)

    def test_resume_rechecks_current_history_without_replacing_queue(self):
        self.history(A, (REFUSED, REFUSED), last=self.now - 2)
        self.schedule()
        job = self.tick()
        store = self.workbench.jobs()
        store.start(job.id)
        store.pause(job.id)
        self.history(A, (AUTH,))
        store.resume(job.id)
        self.assertEqual(self.execute(job)['result']['stop_reason'], 'E_PUBLIC_QUARANTINE')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.counters(job)['quarantine_skipped'], 1)

    def test_removed_remaining_member_is_blocked_without_publishing_or_charging_it(self):
        self.history(A)
        self.history(B, (REFUSED,))
        self.schedule()
        job = self.tick()
        self.conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                          (PUBLIC, db.endpoint_id(B)))
        self.conn.commit()
        report = self.execute(job)
        self.assertEqual(report['state'], 'partial')
        self.assertEqual(report['result']['checked'], 0)
        self.assertEqual(self.counters(job)['quarantine_skipped'], 1)
        item, = self.workbench.jobs().items(job.id)
        self.assertEqual((item.state, item.error_code), ('blocked', jobs.CODE_OBSOLETE_MEMBERSHIP))
        self.assertEqual(self.calls, [])
        self.assertFalse((self.home / 'exports' / 'current.json').exists())

    def test_mixed_submission_and_late_deferrals_are_counted_once(self):
        self.history(A)
        self.history(B, (AUTH, AUTH), last=self.now - 1)
        self.history(C, (PASS,))
        self.schedule()
        job = self.tick()
        self.now += 1
        self.history(B, (REFUSED,), last=self.now)
        report = self.execute(job)
        self.assertEqual(report['state'], 'succeeded')
        self.assertEqual(self.calls, [C])
        self.assertEqual(report['result']['checked'], 1)
        self.assertEqual(self.counters(job)['quarantine_skipped'], 2)
        self.assertEqual(self.counters(job)['quarantine_until'], NOW + public_quarantine.INITIAL_DELAY)
        self.assertEqual(self.workbench.jobs().checkpoint(job.id, 'execution')['state']['quarantine_skipped'], 2)

    def test_manual_schedule_and_direct_check_still_use_all_rows(self):
        self.history(A)
        self.clock.add(dict(id='manual', interval_minutes=5))
        request = self.clock.run_now('manual')
        job = jobrunner.submit_schedule(self.home, request)
        self.assertNotIn('quarantine_skipped', job.scope.filters)
        self.now += 1
        direct = self.workbench.jobs().submit('check', jobs.Scope(PUBLIC, PROFILE, 1),
                                             jobrunner.queue_items(self.workbench, PUBLIC))
        self.assertGreater(direct.created_at, job.created_at)
        with patch.object(public_quarantine, 'deferred_until', side_effect=AssertionError):
            for expected in (direct, job):
                self.assertEqual(self.execute(expected)['state'], 'succeeded')
        self.assertEqual(self.calls, [A, A])

    def test_other_network_profile_revision_collection_and_intervening_pass_are_isolated(self):
        for index, mismatch in enumerate((dict(network_id='network-b'), dict(profile_id='other'),
                                          dict(profile_revision=2), dict(collection_id='other')), 1):
            self.history(f'http://192.0.2.{index}:8080', **mismatch)
        self.history('http://192.0.2.5:8080', (AUTH, AUTH, AUTH, PASS, REFUSED))
        self.schedule()
        job = self.tick()
        self.assertEqual(job.scope.filters['quarantine_skipped'], 0)
        self.assertEqual(len(self.queued(job)), 5)
