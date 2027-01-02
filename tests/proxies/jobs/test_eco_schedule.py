"""Desktop eco mode holds calendar firings on battery and catches up once."""
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, schedule_runtime, schedule as s
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


BATTERY = s.PowerSignal(on_battery=True, battery_percent=80, battery_supported=True, source='test')
MAINS = s.PowerSignal(on_battery=False, battery_percent=80, battery_supported=True, source='test')
T0 = 1_800_000_000.0


class Clock:
    def __init__(self, now=T0):
        self.now = now

    def __call__(self):
        return self.now


def interval(**extra):
    return dict(dict(id='s1', interval_minutes=10), **extra)


class EcoPolicyTests(unittest.TestCase):
    def test_eco_only_tightens_the_battery_rule(self):
        tightened = s.eco_power_policy(s.PowerPolicy())
        self.assertEqual(tightened.on_battery, s.POWER_PAUSE)
        below = s.PowerPolicy(on_battery=s.POWER_BELOW_PERCENT, battery_min_percent=20,
                              metered=s.POWER_CHEAP_ONLY, unknown_metered=s.UNKNOWN_AS_UNMETERED)
        self.assertEqual(s.eco_power_policy(below),
                         s.PowerPolicy(on_battery=s.POWER_PAUSE, battery_min_percent=20,
                                       metered=s.POWER_CHEAP_ONLY, unknown_metered=s.UNKNOWN_AS_UNMETERED))
        strict = s.PowerPolicy(on_battery=s.POWER_PAUSE, metered=s.POWER_PAUSE)
        self.assertIs(s.eco_power_policy(strict), strict)
        # An unknown power source is no restriction, with or without eco mode.
        self.assertFalse(s.power_decision(tightened, s.PowerSignal.unknown()).restricted)
        self.assertTrue(s.power_decision(tightened, BATTERY).restricted)


class EcoSchedulerTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.signal = MAINS
        self.clock = Clock()
        self.store = s.InMemoryScheduleStore()

    def engine(self, eco=True):
        return s.Scheduler(self.store, clock=self.clock, power_reader=lambda: self.signal, eco=eco)

    def start(self, spec, eco=True):
        engine = self.engine(eco)
        engine.add(spec)
        engine.tick()  # activation is the origin of the grid
        return engine

    def test_battery_holds_firings_without_touching_owner_state_then_one_catch_up(self):
        engine = self.start(interval())
        before = engine.state('s1').to_dict()
        self.signal = BATTERY
        for minutes in (10, 20, 30, 40):
            self.clock.now = T0 + minutes * 60
            report = engine.tick()
            self.assertEqual(report.run_requests, ())
            decision = report.decisions[0]
            self.assertEqual((decision.reason, decision.get('eco')), (s.REASON_PAUSED_BATTERY, True))
        self.assertEqual(engine.state('s1').to_dict(), before)
        self.assertEqual(self.store.states['s1'].to_dict(), before)
        self.assertEqual(self.store.runs.get('s1', []), [])
        self.assertEqual(list(engine.notifier.sent), [])
        self.assertEqual(engine.list()[0], s.ScheduleSpec.from_dict(interval()))

        self.signal = MAINS
        self.clock.now = T0 + 45 * 60
        report = engine.tick()
        self.assertEqual(len(report.run_requests), 1)
        run = report.run_requests[0]
        self.assertEqual((run.reason, run.coalesced, run.missed, run.scheduled_for),
                         (s.REASON_COALESCED, True, 3, self.clock.now))
        self.assertEqual(engine.state('s1').next_run_at, self.clock.now + 600)
        self.clock.now += 60
        self.assertEqual(engine.tick().run_requests, ())
        self.assertEqual(len(self.store.runs['s1']), 1)

    def test_eco_merges_a_catch_up_backlog_into_one_run(self):
        spec = interval(catch_up=True, max_catch_up=3)
        self.start(spec, eco=False)
        self.clock.now = T0 + 35 * 60
        replay = self.engine(eco=False).tick()
        self.assertEqual(len(replay.run_requests), 3)

        self.store = s.InMemoryScheduleStore()
        self.clock.now = T0
        engine = self.start(spec)
        self.clock.now = T0 + 35 * 60
        merged = engine.tick().run_requests
        self.assertEqual([(run.coalesced, run.missed) for run in merged], [(True, 2)])

    def test_wake_with_eco_is_one_run_after_sleep(self):
        engine = self.start(interval(catch_up=True, max_catch_up=5))
        engine.mark_wake()
        self.clock.now = T0 + 3600
        runs = engine.tick().run_requests
        self.assertEqual([(run.reason, run.missed) for run in runs], [(s.REASON_COALESCED_SLEEP, 5)])

    def test_owner_pause_and_strict_owner_policy_are_kept(self):
        engine = self.start(interval())
        engine.pause('s1')
        self.signal = BATTERY
        self.clock.now = T0 + 1200
        engine.tick()
        self.signal = MAINS
        self.clock.now = T0 + 1800
        decision = engine.tick().decisions[0]
        self.assertEqual(decision.reason, s.REASON_PAUSED_USER)
        self.assertTrue(engine.state('s1').paused)

        self.store = s.InMemoryScheduleStore()
        self.clock.now = T0
        strict = interval(power=dict(on_battery=s.POWER_PAUSE))
        engine = self.start(strict)
        self.signal = BATTERY
        self.clock.now = T0 + 600
        decision = engine.tick().decisions[0]
        # The owner's own rule keeps its persisted pause and its notification.
        self.assertIsNone(decision.get('eco'))
        self.assertEqual((engine.state('s1').paused, engine.state('s1').pause_reason),
                         (True, s.REASON_PAUSED_BATTERY))
        self.assertEqual([item.code for item in engine.notifier.sent], [s.NOTIFY_POWER])
        # Turning eco off does not lift the owner's rule.
        self.clock.now = T0 + 1200
        self.assertEqual(self.engine(eco=False).tick().decisions[0].reason, s.REASON_PAUSED_BATTERY)

    def test_without_eco_nothing_changes(self):
        engine = self.start(interval(), eco=False)
        self.signal = BATTERY
        self.clock.now = T0 + 600
        runs = engine.tick().run_requests
        self.assertEqual([(run.reason, run.coalesced) for run in runs], [(s.REASON_DUE, False)])
        self.assertEqual(engine.report()['schedules'][0]['power']['restricted'], False)
        self.assertTrue(self.engine(eco=True).report()['schedules'][0]['power']['restricted'])

    def test_manual_run_follows_the_owner_policy(self):
        engine = self.start(interval())
        self.signal = BATTERY
        self.clock.now = T0 + 60
        run = engine.run_now('s1')
        self.assertIsNotNone(run)
        self.assertEqual(run.reason, s.REASON_MANUAL)


class EcoRuntimeTests(unittest.TestCase):
    """The shared runtime the desktop job runner and wake handler tick."""

    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.signal = MAINS
        self.enterContext(patch.object(s, 'read_system_signal', side_effect=lambda: self.signal))
        self.submitted = []

        def submit(data, run, db_path=None):
            self.submitted.append(run)
            return SimpleNamespace(id=f'job-{len(self.submitted)}', state='queued')

        self.enterContext(patch.object(jobrunner, 'submit_schedule', side_effect=submit))
        self.runtime = schedule_runtime.ScheduleRuntime(self.home)

    def seed(self, **extra):
        connection, _ = db.open_db(self.runtime.db_path)
        try:
            store = s.SqliteScheduleStore(connection)
            engine = s.Scheduler(store, power_reader=lambda: MAINS)
            engine.add(interval(interval_minutes=1, **extra))
            now = time.time()
            store.save_state('s1', s.ScheduleState(last_run_at=now - 10 * 60 - 30, activated_at=now - 3600))
        finally:
            connection.close()

    def rows(self):
        connection, _ = db.open_db(self.runtime.db_path)
        try:
            runs = connection.execute('SELECT state, missed FROM schedule_run').fetchall()
            state = s.SqliteScheduleStore(connection).load_state('s1')
        finally:
            connection.close()
        return runs, state

    def test_eco_runtime_waits_for_mains_and_then_submits_once(self):
        self.seed(catch_up=True, max_catch_up=5)
        _, before = self.rows()
        self.runtime.eco = True
        self.signal = BATTERY
        report = self.runtime.tick()
        self.assertEqual((report['eco'], report['run_requests'], report['submitted']), (True, 0, []))
        runs, state = self.rows()
        self.assertEqual(runs, [])
        self.assertEqual((state.paused, state.last_run_at), (False, before.last_run_at))

        self.signal = MAINS
        report = self.runtime.tick()
        self.assertEqual((report['run_requests'], report['submitted']), (1, ['job-1']))
        self.assertEqual([(run.coalesced, run.missed) for run in self.submitted], [(True, 9)])
        self.assertEqual(self.runtime.tick()['submitted'], [])
        self.assertEqual(len(self.rows()[0]), 1)

    def test_runs_from_a_clock_that_was_ahead_do_not_cancel_the_next_ones(self):
        self.seed()
        connection, _ = db.open_db(self.runtime.db_path)
        try:
            later = time.time() + 365 * 24 * 3600
            s.SqliteScheduleStore(connection).append_run(
                's1', s.RunRequest('s1', 'from-next-year', 'due', later, later), run_state='done')
        finally:
            connection.close()
        report = self.runtime.tick()
        self.assertEqual((report['submitted'], report['skipped']), (['job-1'], []))

    def test_headless_runtime_without_eco_keeps_its_behaviour(self):
        self.seed(catch_up=True, max_catch_up=5)
        self.signal = BATTERY
        report = self.runtime.tick()
        self.assertFalse(report['eco'])
        self.assertEqual(len(report['submitted']), 5)


class EcoWiringTests(unittest.TestCase):
    def test_desktop_switch_reaches_the_shared_runtime_only_for_this_session(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(s, 'read_system_signal', return_value=MAINS))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        runtime = schedule_runtime.runtime_for(home)
        self.addCleanup(setattr, runtime, 'eco', False)
        self.assertFalse(runtime.eco)
        server.client.post('/api/eco', json={}).raise_for_status()
        self.assertFalse(runtime.eco)
        server.client.post('/api/eco', json={'enabled': True}).raise_for_status()
        self.assertTrue(runtime.eco)
        self.assertTrue(server.client.get('/api/schedules').json()['eco'])
        server.client.post('/api/eco', json={'enabled': False}).raise_for_status()
        self.assertFalse(runtime.eco)
        self.assertFalse(server.client.get('/api/schedules').json()['eco'])


if __name__ == '__main__':
    unittest.main()
