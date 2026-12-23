"""Public schedule CLI, a fixed clock, and a disposable local workspace."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import i18n
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.jobs import schedule as scheduler
from tests.support.offline_guard import offline_network


def instant(utc):
    return datetime.fromisoformat(utc + '+00:00').timestamp()


class ScheduleCLI(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / 'workspace'
        self.now = instant('2026-03-28T20:17:00')

    def cli(self, *args, lang='en', expect=0):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(i18n, 'LANG', lang), patch('time.time', return_value=self.now), \
                redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['schedule', *args, '--data', str(self.data)])
        self.assertEqual(code, expect, (args, out.getvalue(), err.getvalue()))
        if expect:
            self.assertFalse(out.getvalue())
            return err.getvalue()
        self.assertNotRegex(err.getvalue(), r'(?m)^(?:Ошибка|Error|Traceback|E_)')
        return out.getvalue()

    def result(self, *args):
        return json.loads(self.cli(*args, '--json'))

    def test_validate_both_commands_without_storing_bad_specs(self):
        for action in ('add', 'preview'):
            for flag, value in (('--window', '01:75-03:00'), ('--window', '7:5-12:00'),
                                ('--window', '02:00-24:00'), ('--window', '01:00-01:00'),
                                ('--window', ''), ('--timezone', 'Mars/Unknown'), ('--timezone', ''),
                                ('--interval', 'nan'), ('--interval', '1e-300'), ('--interval', '1441'),
                                ('--budget-requests', '-1'), ('--budget-bytes', '-1')):
                with self.subTest(action=action, flag=flag, value=value):
                    err = self.cli(action, '--name', 's', flag, value, expect=2)
                    self.assertIn('E_VALIDATION_FIELD', err)
                    self.assertNotIn('Database error', err)
                    self.assertNotRegex(err, '[а-яА-Я]')
        self.assertEqual(self.result('list'), [])
        self.assertEqual(proxytool.parse_window('9:05-23:59').start, 545)
        self.assertIn('неизвестная зона', self.cli('preview', '--timezone', 'Mars/X', lang='ru', expect=2))

    def test_preview_has_no_workspace_and_distinguishes_both_passes_of_the_fold(self):
        self.now = instant('2026-10-24T23:30:00')
        with patch.object(proxytool, 'Workbench', side_effect=AssertionError('workspace opened')):
            result = self.result('preview', '--interval', '60', '--timezone', 'Europe/Berlin', '--limit', '3')
            self.assertEqual([r['local'] for r in result['runs']], [
                '2026-10-25T02:30:00+02:00', '2026-10-25T02:30:00+01:00', '2026-10-25T03:30:00+01:00'])
            self.assertEqual(result['next_at'], self.now + 3600)
            self.assertTrue(result['preview'])
            self.assertEqual(len(self.result('preview')['runs']), 5)
            self.assertEqual(len(self.result('preview', '--limit', '100')['runs']), 100)
            for bad in ('-1', '101'):
                self.assertIn('E_VALIDATION_FIELD', self.cli('preview', '--limit', bad, expect=2))
        self.assertFalse(self.data.exists())

    def test_closed_window_uses_the_grid_and_the_future_offset(self):
        options = ('--name', 'morning', '--interval', '60', '--timezone', 'Europe/Berlin',
                   '--window', '09:00-11:00')
        result = self.result('preview', *options, '--limit', '3')
        self.assertEqual(result['reason'], 'window_closed')
        self.assertEqual([r['local'] for r in result['runs']], [
            '2026-03-29T09:17:00+02:00', '2026-03-29T10:17:00+02:00', '2026-03-30T09:17:00+02:00'])
        self.assertIn(result['next_local'], self.cli('add', *options))
        self.now += 600
        following = self.result('next', '--name', 'morning')
        self.assertEqual(following['next_at'], result['next_at'])
        self.assertIn(result['next_local'], self.cli('next', 'morning', lang='ru'))
        self.assertIn('every 60 min (Europe/Berlin) enabled', self.cli('list'))
        self.assertIn('каждые 60 мин', self.cli('list', lang='ru'))

    def test_nonexistent_window_then_no_matching_slot(self):
        self.now = instant('2026-03-28T23:00:00')
        result = self.result('preview', '--timezone', 'Europe/Berlin', '--interval', '30',
                             '--window', '02:00-02:30', '--limit', '1')
        self.assertEqual(result['next_local'], '2026-03-30T02:00:00+02:00')
        self.now = instant('2026-03-28T22:17:00')
        gap = self.result('preview', '--timezone', 'Europe/Berlin', '--interval', '10',
                          '--window', '02:15-02:50', '--limit', '1')
        self.assertEqual(gap['next_local'], '2026-03-30T02:17:00+02:00')
        result = self.result('add', 'none', '--interval', '1440', '--window', '08:00-09:00')
        self.assertIsNone(result['next_at'])
        self.assertEqual(result['reason'], 'no_slot_in_window')
        self.assertIn('No run found', self.cli('next', 'none'))

    def test_due_now_never_writes_a_run_and_drafts_ignore_existing_state(self):
        added = self.result('add', 'sample', '--interval', '20')
        self.assertEqual(added['next_at'], self.now + 1200)
        self.now += 1200
        self.assertEqual(self.result('next', 'sample')['next_at'], self.now)
        self.cli('disable', 'sample')
        self.assertIn('disabled', self.cli('list'))
        self.assertIn('выкл', self.cli('list', lang='ru'))
        draft = self.result('preview', '--name', 'sample', '--interval', '10')
        self.assertEqual(draft['next_at'], self.now + 600)
        disabled = self.result('next', 'sample')
        self.assertEqual(disabled['reason'], 'disabled')
        self.assertIsNone(disabled['next_at'])
        self.assertNotIn('None', self.cli('next', 'sample'))
        with proxytool.Workbench(self.data) as wb:
            self.assertEqual(wb.schedules().recent_runs('sample'), [])
            self.assertEqual(wb.schedules().load_specs()[0].interval_minutes, 20)

    def test_paused_state_beats_even_a_cached_next_run(self):
        self.cli('add', 'test')
        with proxytool.Workbench(self.data) as wb:
            store = wb.schedules()
            state = store.load_state('test')
            state.next_run_at = self.now + 123
            state.paused, state.pause_reason = True, scheduler.REASON_PAUSED_USER
            store.save_state('test', state)
        result = self.result('next', 'test')
        self.assertIsNone(result['next_at'])
        self.assertEqual(result['reason'], 'paused_user')
        self.assertIn('paused', self.cli('next', 'test'))

    def test_quiet_hours_use_real_engine_resume_and_leave_state_untouched(self):
        with proxytool.Workbench(self.data) as wb:
            spec = scheduler.ScheduleSpec(id='q', interval_minutes=30,
                                          quiet_hours=(scheduler.Window.parse('20:30-22:00'),))
            wb.schedules().save_spec(spec)
            wb.schedules().save_state('q', scheduler.ScheduleState(activated_at=self.now))
        result = self.result('next', 'q')
        self.assertEqual(result['next_at'], instant('2026-03-28T22:00:00'))
        with proxytool.Workbench(self.data) as wb:
            self.assertFalse(wb.schedules().load_state('q').paused)
            self.assertEqual(wb.schedules().recent_runs('q'), [])

    def test_unactivated_interval_only_reports_a_conditional_estimate(self):
        with proxytool.Workbench(self.data) as wb:
            wb.schedules().save_spec(scheduler.ScheduleSpec(id='pending', interval_minutes=15))
        result = self.result('next', 'pending')
        self.assertEqual(result['assumed_activation_at'], self.now)
        self.assertEqual(result['next_at'], self.now + 900)
        self.assertIn('assumes activation now', self.cli('next', 'pending'))
        with proxytool.Workbench(self.data) as wb:
            self.assertIsNone(wb.schedules().load_state('pending').activated_at)

    def test_stored_slots_and_power_policy(self):
        with proxytool.Workbench(self.data) as wb:
            spec = scheduler.ScheduleSpec(id='slot', kind='slots', slots=(scheduler.Slot.parse('22:01'),),
                                          power=scheduler.PowerPolicy(on_battery=scheduler.POWER_PAUSE))
            wb.schedules().save_spec(spec)
        self.assertIn('slot 22:01 (UTC)', self.cli('list'))
        battery = scheduler.PowerSignal(battery_supported=True, on_battery=True)
        with patch.object(scheduler, 'read_system_signal', return_value=battery):
            self.assertEqual(self.result('next', 'slot')['reason'], 'paused_battery')
        with patch.object(scheduler, 'read_system_signal', scheduler.PowerSignal.unknown):
            self.assertEqual(self.result('next', 'slot')['next_local'], '2026-03-28T22:01:00+00:00')

    def test_zero_and_spent_budgets_do_not_promise_a_run(self):
        for option in ('--budget-requests', '--budget-bytes'):
            empty = self.result('preview', option, '0')
            self.assertEqual(empty['runs'], [])
            self.assertIsNone(empty['next_at'])
            self.assertIsNone(empty['budget_reset_at'])
            self.assertEqual(empty['reason'], 'budget_denied')
        self.cli('add', 'small', '--budget-requests', '2')
        with proxytool.Workbench(self.data) as wb:
            engine = scheduler.Scheduler(wb.schedules(), power_reader=scheduler.PowerSignal.unknown)
            ledger = engine.ledger('small', now=self.now)
            ledger.counters.requests = 2
            wb.schedules().save_state('small', engine.state('small'))
        spent = self.result('next', 'small')
        self.assertIsNone(spent['next_at'])
        self.assertEqual(spent['budget_reset_at'], instant('2026-03-29T00:00:00'))
        self.assertIn('Budget resets', self.cli('next', 'small'))
        self.now = spent['budget_reset_at']
        self.assertEqual(self.result('next', 'small')['next_at'], self.now)
        with proxytool.Workbench(self.data) as wb:
            self.assertEqual(wb.schedules().load_state('small').counters.requests, 2)
