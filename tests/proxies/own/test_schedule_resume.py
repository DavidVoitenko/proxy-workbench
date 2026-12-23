"""Private scheduling after long deferrals, without real clocks, power probes or checks."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import schedule as runtime
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_schedule import Clock, FakeDesk, FileVaultStub, PROFILE


class ResumeSchedule(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.power = self.enterContext(patch('proxy_workbench.proxies.jobs.eco.recommendation',
                                             return_value={'on_battery': True}))
        self.wall = Clock()
        self.elapsed = Clock()
        self.desk = FakeDesk()
        self.schedule = self.new_schedule()

    def new_schedule(self):
        schedule = runtime.Schedule(self.desk, clock=self.wall, monotonic=self.elapsed, background=False)
        self.addCleanup(schedule.close)
        schedule.eco = True
        return schedule

    def create(self, key, *, minutes=15, storage='session'):
        self.desk.add(key, storage=storage)
        return self.schedule.action(dict(action='create', confirm=True, storage=storage,
                                         profile_id=PROFILE, ids=[key], interval_min=minutes))['created']

    def tick(self, seconds=0, *, step=0):
        self.wall.now += seconds + step
        self.elapsed.now += seconds
        return self.schedule.action({'action': 'run-due'})

    def finish(self, task):
        self.desk.finish()
        self.assertEqual(self.tick()['finished'], task)

    def test_short_mains_windows_do_not_starve_earlier_deadlines(self):
        late = self.create('late', minutes=30)
        early = self.create('early')
        middle = self.create('middle', minutes=20)
        due_at = [p['next_at'] for p in self.schedule.action({'action': 'list'})['plans']]
        started = []
        for _ in range(3):
            self.power.return_value = {'on_battery': True}
            state = self.tick(86400)
            self.assertIsNone(state['started'])
            if not started:
                self.assertEqual([p['next_at'] for p in state['plans']], due_at)
            self.power.return_value = {'on_battery': False}
            task = self.tick(60)['started']
            started.append(task)
            self.finish(task)
        self.assertEqual(started, [early, middle, late])
        self.assertEqual(len(self.desk.checks()), 3)

    def test_forward_clock_jump_cannot_skip_spacing_or_replay_a_finished_plan_first(self):
        a, b = self.create('a'), self.create('b')
        self.power.return_value = {'on_battery': False}
        self.assertEqual(self.tick(900)['started'], a)
        self.finish(a)
        waiting = self.tick(1, step=3 * 86400)
        self.assertIsNone(waiting['started'])
        self.assertEqual(waiting['plans'][1]['backoff_until'], self.wall.now + 59)
        self.assertIsNone(self.tick(58)['started'])
        self.assertEqual(self.tick(1)['started'], b)
        self.finish(b)
        self.assertEqual(self.tick(60)['started'], a)
        self.finish(a)
        self.assertIsNone(self.tick(60)['started'])
        self.assertEqual(len(self.desk.checks()), 3)

    def test_staggered_battery_deferrals_share_a_single_power_read_and_recheck_the_profile(self):
        self.create('first')
        self.tick(10)
        file_id = self.create('file', storage='file')
        self.tick(10)
        self.create('last')
        for elapsed in (880, 10, 10):
            result = self.tick(elapsed)
            self.assertIsNone(result['started'])
        self.power.assert_called_once_with()
        self.assertEqual({p['backoff_until'] for p in result['plans']}, {self.wall.now + 40})
        self.desk.profiles[0]['spec']['contains'] = 'edited during sleep'
        self.power.return_value = {'on_battery': False}
        self.assertEqual(self.tick(40)['plans'][0]['reason'], 'profile_changed')
        self.assertEqual(self.tick(1)['started'], file_id)
        self.assertEqual([c['ids'] for c in self.desk.checks()], [['file']])

    def test_queue_busy_after_validation_defers_every_overdue_plan(self):
        self.create('later', minutes=30)
        earlier = self.create('earlier')
        self.power.return_value = {'on_battery': False}
        self.desk.refuse = 'busy'  # sync owns the queue despite no active check
        deferred = self.tick(86400)
        self.assertIsNone(deferred['started'])
        self.assertEqual({p['backoff_until'] for p in deferred['plans']}, {self.wall.now + runtime.BUSY_RETRY})
        before = list(self.desk.calls)
        self.desk.refuse = None
        self.assertIsNone(self.tick(runtime.BUSY_RETRY - 1)['started'])
        self.assertEqual(self.desk.calls, before)
        self.assertEqual(self.tick(1)['started'], earlier)

    def test_delete_on_forward_clock_step_cannot_release_an_immediate_follow_up(self):
        a, b = self.create('running'), self.create('waiting')
        self.power.return_value = {'on_battery': False}
        self.assertEqual(self.tick(900)['started'], a)
        self.schedule.action({'action': 'delete', 'id': a})
        self.assertIsNone(self.tick(step=86400)['started'])
        self.assertEqual(self.tick(60)['started'], b)

    def test_process_restart_keeps_plans_ephemeral_and_relocked_entries_out_of_queue(self):
        self.create('before', storage='file')
        self.assertIsNone(self.tick(2 * 86400)['started'])
        self.schedule.close()
        self.schedule = self.new_schedule()
        self.assertEqual(self.tick(86400)['plans'], [])
        self.create('after', storage='file')
        self.tick(900)
        self.desk._file = FileVaultStub()
        self.power.return_value = {'on_battery': False}
        result = self.tick(60)
        self.assertEqual(result['plans'][0]['reason'], 'vault_locked')
        self.assertNotIn('ids', result['plans'][0])
        self.assertFalse(self.desk.checks())

    def test_calendar_correction_during_a_battery_wait_cannot_move_the_retry_to_tomorrow(self):
        plan = self.create('first')
        original = self.tick(900)['plans'][0]['next_at']
        self.assertIsNone(self.tick(10, step=86400)['started'])
        self.power.return_value = {'on_battery': False}
        corrected = self.tick(10, step=-86400)
        self.assertEqual(corrected['plans'][0]['next_at'], original)
        self.assertEqual(corrected['plans'][0]['backoff_until'], self.wall.now + 40)
        self.assertEqual(self.tick(40)['started'], plan)
        self.assertEqual(self.power.call_count, 2)
