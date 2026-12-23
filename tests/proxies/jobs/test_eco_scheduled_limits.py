"""Launch-time limits for the desktop calendar and private repeat plans."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import eco, runner as jobrunner, schedule_runtime, schedule as scheduler
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.proxies.jobs.test_eco_schedule import BATTERY, MAINS
from tests.proxies.checks.test_workbench import config
from tests.support.web_support import ServerFixture


class ScheduledLimits(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.power = self.enterContext(patch.object(scheduler, 'read_system_signal', return_value=MAINS))
        self.enterContext(patch.object(eco, '_cpu_count', return_value=2))
        self.slots = self.enterContext(patch.object(eco, '_fd_slots', return_value=32))
        self.enterContext(patch.object(proxytool, 'open_fd_budget', return_value=4096))
        self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False
        self.runtime = schedule_runtime.runtime_for(self.home)
        self.addCleanup(setattr, self.runtime, 'eco', False)
        self.toggle(True)

    def toggle(self, enabled):
        reply = self.server.client.post('/api/eco', json=dict(enabled=enabled))
        reply.raise_for_status()
        self.assertIs(reply.json()['enabled'], enabled)

    def calendar(self, *, workers=None, action='check'):
        (self.home / 'gui-targets.json').write_text(json.dumps(dict(config(), attempts=1)), encoding='utf-8')
        workbench = self.enterContext(proxytool.Workbench(self.home))
        endpoint = db.upsert_endpoint(workbench.conn, 'http://192.0.2.10:8080')
        db.add_member(workbench.conn, db.PUBLIC_COLLECTION_ID, endpoint, origin='import')
        engine = scheduler.Scheduler(workbench.schedules(), power_reader=lambda: MAINS)
        engine.add(dict(id='daily', interval_minutes=1, action=action, catch_up=True,
                        budgets=dict(concurrency=workers, requests=20, seconds=30)))
        workbench.schedules().save_state('daily', scheduler.ScheduleState(
            activated_at=time.time() - 1800, last_run_at=time.time() - 610))
        return workbench, scheduler.Scheduler(workbench.schedules(), power_reader=lambda: MAINS)

    def test_calendar_wake_waits_for_mains_and_limits_reach_the_real_scan(self):
        workbench, _ = self.calendar()
        self.power.return_value = BATTERY
        self.assertEqual(self.runtime.tick(woke=True)['submitted'], [])
        self.power.return_value = MAINS
        self.slots.return_value = 3
        job_id, = self.runtime.tick(woke=True)['submitted']
        self.assertEqual(self.runtime.tick()['submitted'], [])
        job = workbench.jobs().job(job_id)
        self.assertEqual(dict(job.scope.budgets), dict(workers=3, rate=3, max_requests=20,
                                                       max_seconds=30, max_bytes=None))
        self.assertIsNone(workbench.schedules().load_specs()[0].budgets.concurrency)
        run, = workbench.schedules().recent_runs('daily')
        self.assertEqual(run['reason'], scheduler.REASON_COALESCED_SLEEP)
        payload = json.loads(run['counters_json'])
        self.assertIsNone(payload['budgets']['concurrency'])
        self.assertNotIn('launch_rate', payload)
        self.toggle(False)  # the queued job keeps its own launch limits

        def client(proxy, config):
            return httpx.AsyncClient(transport=httpx.MockTransport(
                lambda req: httpx.Response(200, content=b'healthy')), trust_env=False)

        with patch.object(proxytool, 'proxy_client', client), patch.object(proxytool, 'normalize', proxytool.normalize_custom):
            report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['state'], 'succeeded', report)
        self.assertEqual(report['result']['rate'], 3)
        self.assertLessEqual(report['result']['workers'], 3)
        self.assertEqual(report['result']['passed'], 1)

    def test_pending_recheck_waits_on_battery_and_keeps_strict_owner_limit(self):
        workbench, engine = self.calendar(workers=12, action='recheck')
        engine.mark_wake()
        request, = engine.tick().run_requests
        self.power.return_value = BATTERY
        self.assertEqual(self.runtime.tick()['submitted'], [])
        self.assertEqual(workbench.schedules().recent_runs('daily')[0]['state'], 'requested')
        spec = engine.get('daily')
        workbench.schedules().save_spec(replace(spec, budgets=replace(spec.budgets, concurrency=1)))
        self.power.return_value = scheduler.PowerSignal.unknown()
        job_id, = self.runtime.tick()['submitted']
        job = workbench.jobs().job(job_id)
        self.assertEqual(job.kind, 'recheck')
        self.assertEqual(job.scope.filters['schedule_run_id'], request.run_id)
        self.assertEqual((job.scope.budgets['workers'], job.scope.budgets['rate']), (1, 1))

    def test_manual_run_on_battery_uses_owner_limits(self):
        workbench, engine = self.calendar(workers=21)
        engine.run_now('daily')
        self.power.return_value = BATTERY
        job_id, = self.runtime.tick()['submitted']
        budget = workbench.jobs().job(job_id).scope.budgets
        self.assertEqual(budget['workers'], 21)
        self.assertNotIn('rate', budget)

    def test_calendar_halves_owner_workers_but_leaves_source_collection_alone(self):
        workbench, engine = self.calendar(workers=15)
        engine.add(dict(id='feeds', interval_minutes=1, action='source', budgets=dict(concurrency=12)))
        workbench.schedules().save_state('feeds', scheduler.ScheduleState(activated_at=time.time() - 70))
        submitted = self.runtime.tick(woke=True)['submitted']
        jobs = {job.kind: job.scope.budgets for job in map(workbench.jobs().job, submitted)}
        self.assertEqual((jobs['check']['workers'], jobs['check']['rate']), (7, 7))
        self.assertEqual(jobs['collect']['workers'], 12)
        self.assertNotIn('rate', jobs['collect'])

    def test_eco_off_leaves_calendar_unchanged(self):
        workbench, _ = self.calendar(workers=15)
        self.toggle(False)
        job_id, = self.runtime.tick(woke=True)['submitted']
        budget = workbench.jobs().job(job_id).scope.budgets
        self.assertEqual(budget['workers'], 15)
        self.assertNotIn('rate', budget)

    def test_private_timer_caps_real_workers_without_affecting_manual_checks(self):
        desk = self.desk
        now = time.time()
        desk.schedule.clock = lambda: now
        target = 'https://service.invalid/ok'
        text = '\n'.join(f'owner.invalid:{8100+i}' for i in range(8))
        ticket = desk.handle('preview', dict(text=text))['ticket']
        rows = desk.handle('import', dict(ticket=ticket, storage='session', provider='Local'))['items']
        ids = [row['id'] for row in rows]
        profile, = desk.handle('profile-save', dict(storage='session', name='Test', target=target))['profiles']
        plan = desk.handle('schedule', dict(action='create', confirm=True, storage='session',
                                            profile_id=profile['id'], interval_min=15, ids=ids))
        active = 0
        observations = []

        async def probe(store, access, endpoint, config, limiter, rules):
            nonlocal active
            active += 1
            observations.append((active, limiter.interval))
            await asyncio.sleep(0)
            active -= 1
            return 'passed', 1, None, 'passed', 1, None

        def finish(workers, rate):
            desk.worker.join(5)
            self.assertFalse(desk.running)
            self.assertEqual(desk.progress['checked'], len(ids))
            self.assertEqual(max(n for n, _ in observations), workers)
            self.assertEqual({delay for _, delay in observations}, {1 / rate})
            observations.clear()

        def due():
            return desk.schedule.action({'action': 'run-due'})

        with patch.object(personal_check, 'check_one', probe):
            self.power.return_value = BATTERY
            now += 86400
            self.assertIsNone(due()['started'])
            self.assertFalse(observations)
            self.power.return_value = MAINS
            now += 60
            self.assertEqual(due()['started'], plan['created'])
            finish(4, 4)
            self.assertEqual(due()['finished'], plan['created'])
            desk.handle('check', dict(ids=ids, target=target))
            finish(8, 10)
            desk.handle('provider-limits', dict(storage='session', limits={'Local': 1}))
            now += 900
            self.slots.return_value = 2
            self.assertEqual(due()['started'], plan['created'])
            finish(1, 2)
