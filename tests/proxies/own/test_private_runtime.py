"""Private schedule transitions with synthetic time, power and desk jobs."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import schedule as runtime
from proxy_workbench.proxies.own.desk import PersonalError
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_personal_schedule import Clock, FakeDesk, FileVaultStub, PROFILE


class PrivateRuntimeTest(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.power = self.enterContext(patch('proxy_workbench.proxies.jobs.eco.recommendation',
                                             return_value={'on_battery': False}))
        self.clock = Clock()
        self.desk = FakeDesk()
        self.schedule = runtime.Schedule(self.desk, clock=self.clock, background=False)
        self.addCleanup(self.schedule.close)

    def tearDown(self):
        self.assertEqual(self.guard, [])

    def create(self, key, storage='session'):
        self.desk.add(key, storage=storage)
        return self.schedule.action(dict(action='create', confirm=True, storage=storage,
                                         profile_id=PROFILE, ids=[key], interval_min=15))['created']

    def tick(self, seconds=0):
        self.clock.now += seconds
        return self.schedule.action({'action': 'run-due'})

    def test_clock_restoration_does_not_skip_gap_or_service_backoff(self):
        first, second = self.create('one'), self.create('two')
        self.desk.error = 'network_down'
        self.assertEqual(self.tick(900)['started'], first)
        self.assertIsNone(self.tick(2700)['finished'])  # a long check is still running
        last_seen = self.clock.now
        self.desk.finish()
        result = self.tick(-3600)
        self.assertEqual(result['finished'], first)
        self.assertEqual(result['plans'][0]['backoff_until'], last_seen + 1800)
        self.assertIsNone(self.tick(3600)['started'])
        self.desk.error = None
        self.assertEqual(self.tick(runtime.MIN_GAP)['started'], second)
        self.desk.finish()
        self.tick()
        self.schedule.action(dict(action='delete', id=second))
        self.assertIsNone(self.tick(1800 - runtime.MIN_GAP - 1)['started'])
        self.assertEqual(self.tick(1)['started'], first)

    def test_delete_on_clock_rollback_keeps_gap_and_stops_only_its_worker(self):
        first, second = self.create('one'), self.create('two')
        self.desk.worker = object()
        self.assertEqual(self.tick(900)['started'], first)
        self.clock.now -= 3600
        self.schedule.action(dict(action='delete', id=first))
        self.assertEqual(self.desk.calls[-1], ('stop', {}))
        self.assertIsNone(self.tick(3600)['started'])
        self.assertEqual(self.tick(runtime.MIN_GAP)['started'], second)
        self.desk.worker = object()  # a later manual check
        self.schedule.action(dict(action='delete', id=second))
        self.schedule.close()
        self.assertTrue(self.desk.running)
        self.assertEqual(self.desk.calls.count(('stop', {})), 1)
        with self.assertRaisesRegex(PersonalError, 'unavailable'):
            self.tick(900)

    def test_late_result_cannot_restore_deadlines_after_vault_relock(self):
        task = self.create('file-key', 'file')
        self.assertEqual(self.tick(900)['started'], task)
        self.desk.finish()
        self.desk._file = FileVaultStub()
        paused = self.schedule.action({'action': 'list'})['plans'][0]
        self.assertEqual(paused['reason'], 'vault_locked')
        row = self.tick()['plans'][0]
        self.assertEqual(row['last']['passed'], 1)
        self.assertEqual((row['state'], row['reason']), ('paused', 'vault_locked'))
        self.assertEqual((row['next_at'], row['backoff_until']), (None, None))
        self.assertNotIn('ids', row)
        self.assertIsNone(self.tick(7 * 86400)['started'])
        self.assertEqual(len(self.desk.checks()), 1)

    def test_long_manual_job_defers_all_due_plans_without_listing_or_probing(self):
        first, second = self.create('one'), self.create('two')
        self.schedule.eco = True
        self.desk.running = True
        self.desk.calls.clear()
        for elapsed in (900, runtime.BUSY_RETRY, 2 * 86400):
            result = self.tick(elapsed)
            self.assertIsNone(result['started'])
            self.assertEqual([p['backoff_until'] for p in result['plans']],
                             [self.clock.now + runtime.BUSY_RETRY] * 2)
        self.assertEqual(self.desk.calls, [])
        self.power.assert_not_called()
        self.desk.finish()
        self.assertIsNone(self.tick(runtime.BUSY_RETRY - 1)['started'])
        self.assertEqual(self.tick(1)['started'], first)
        self.desk.finish()
        self.tick()
        self.assertEqual(self.tick(runtime.MIN_GAP)['started'], second)
        self.assertEqual(len(self.desk.checks()), 2)

    def test_sleep_battery_and_profile_edit_before_mains_returns(self):
        self.create('one')
        self.create('two', 'file')
        self.schedule.eco = True
        self.power.return_value = {'on_battery': True}
        self.assertIsNone(self.tick(7 * 86400)['started'])
        self.assertIsNone(self.tick(59)['started'])
        self.power.assert_called_once_with()
        self.desk.profiles[0]['spec']['contains'] = 'edited'
        self.desk._file = FileVaultStub()
        self.power.return_value = {'on_battery': False}
        result = self.tick(1)
        self.assertEqual([p['reason'] for p in result['plans']], ['profile_changed', 'vault_locked'])
        self.assertIsNone(self.tick(86400)['started'])
        self.assertEqual(self.desk.checks(), [])

    def test_eco_probe_exception_defers_once_and_unknown_power_allows_one_run(self):
        task = self.create('one')
        self.schedule.eco = True
        self.power.side_effect = [OSError('synthetic power failure'), {'on_battery': None}]
        with self.assertLogs(runtime.log, level='WARNING') as logs:
            result = self.tick(900)
        self.assertNotIn('synthetic power failure', str(logs.output))
        self.assertEqual(result['plans'][0]['state'], 'active')
        self.assertIsNone(result['started'])
        self.assertIsNone(self.tick(59)['started'])
        self.assertEqual(self.desk.checks(), [])
        self.assertEqual(self.tick(1)['started'], task)
        self.assertEqual(self.power.call_count, 2)

    def test_enabling_eco_during_a_run_does_not_interrupt_or_reset_backoff(self):
        task = self.create('one')
        self.desk.error = 'target_unavailable'
        self.assertEqual(self.tick(900)['started'], task)
        self.schedule.eco = True
        self.power.return_value = {'on_battery': True}
        self.assertIsNone(self.tick(3600)['finished'])
        self.desk.finish()
        self.assertEqual(self.tick()['finished'], task)
        self.assertIsNone(self.tick(1799)['started'])
        self.power.assert_not_called()
        self.assertIsNone(self.tick(1)['started'])
        self.schedule.eco = False
        self.assertIsNone(self.tick(59)['started'])
        self.assertEqual(self.tick(1)['started'], task)
        self.power.assert_called_once_with()
        self.assertEqual(len(self.desk.checks()), 2)
