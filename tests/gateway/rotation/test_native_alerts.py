"""Native desktop notifications of pool alerts, with fake adapters only.

No test here starts a real process or shows a real notification: the single
process call of :mod:`native_alerts` is replaced, and any other attempt to
start a process fails the test.
"""
import base64
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.gateway.rotation import native_alerts as native, pool_alerts as alerts
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW
from tests.gateway.rotation import test_pool_alerts as base


FAKE_PROGRAM = '/fake/system/notifier'
BELOW = dict(event='alert', state='below', previous='healthy', available=1, minimum=5,
             since=int(NOW), at=int(NOW))


def _forbidden(*args, **kwargs):
    raise AssertionError('a real process was started')


class Recorder:
    """Stands in for ``subprocess.run``: records the call, returns a chosen status."""

    def __init__(self, *codes):
        self.calls, self.codes = [], list(codes)

    def __call__(self, argv, **options):
        self.calls.append((argv, options))
        code = self.codes.pop(0) if self.codes else 0
        if isinstance(code, BaseException):
            raise code
        return SimpleNamespace(returncode=code)


class NoProcesses(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        for name in ('run', 'Popen', 'call', 'check_call', 'check_output'):
            self.enterContext(patch.object(subprocess, name, _forbidden))
        self.enterContext(patch.object(native, '_run', _forbidden))


class AdapterTests(NoProcesses):
    def test_exact_arguments_per_platform(self):
        title, text = 'Proxy Workbench: few addresses', '1 addresses available'
        mac = native.command('darwin', '/usr/bin/osascript', title, text)
        self.assertEqual(mac, ['/usr/bin/osascript',
                               '-e', 'on run argv',
                               '-e', 'display notification (item 2 of argv) with title (item 1 of argv)',
                               '-e', 'end run', title, text])
        linux = native.command('linux', '/usr/bin/notify-send', title, text)
        self.assertEqual(linux, ['/usr/bin/notify-send', '--app-name=Proxy Workbench', '--', title, text])
        self.assertEqual(native.command('linux2', '/usr/bin/notify-send', title, text), linux)
        windows = native.command('win32', r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe',
                                 title, text)
        self.assertEqual(windows[:-1], [r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe',
                                        '-NoProfile', '-NonInteractive', '-WindowStyle', 'Hidden',
                                        '-EncodedCommand'])
        script = base64.b64decode(windows[-1]).decode('utf-16-le')
        encode = lambda value: base64.b64encode(value.encode('utf-8')).decode('ascii')  # noqa: E731
        self.assertEqual(script, native.WINDOWS_SCRIPT.replace('{title}', encode(title))
                         .replace('{text}', encode(text)))
        with self.assertRaises(ValueError):
            native.command('freebsd', '/x', title, text)

    def test_hostile_text_stays_data(self):
        hostile = '"; do shell script "touch /tmp/x" --\'); Remove-Item C:\\ #\n\x07$(id)`id`'
        mac = native.command('darwin', '/usr/bin/osascript', hostile, hostile)
        # The script lines are fixed; the data is only ever a separate argv item.
        self.assertEqual(mac[1:7], ['-e', native.MAC_SCRIPT[0], '-e', native.MAC_SCRIPT[1], '-e', native.MAC_SCRIPT[2]])
        self.assertEqual(len(mac), 9)
        self.assertNotIn('\n', mac[7])
        self.assertNotIn('\x07', mac[7])
        linux = native.command('linux', '/usr/bin/notify-send', '--help', '-u critical')
        self.assertEqual(linux[2:], ['--', '--help', '-u critical'])
        windows = native.command('win32', 'powershell.exe', hostile, hostile)
        script = base64.b64decode(windows[-1]).decode('utf-16-le')
        self.assertNotIn('Remove-Item', script)
        self.assertNotIn('$(id)', script)
        self.assertEqual(len(native.command('darwin', 'o', 'x' * 5000, 'y')[-2]), 200)

    def test_show_passes_safe_options_and_reports_status(self):
        recorder = Recorder(0, 1, subprocess.TimeoutExpired('x', 15), OSError(), FileNotFoundError())
        with patch.object(native, '_run', recorder):
            self.assertTrue(native.show('/usr/bin/osascript', 'T', 'M', platform='darwin'))
            self.assertFalse(native.show('/usr/bin/notify-send', 'T', 'M', platform='linux'))
            self.assertFalse(native.show('/usr/bin/notify-send', 'T', 'M', platform='linux'))
            self.assertFalse(native.show('/usr/bin/osascript', 'T', 'M', platform='darwin'))
            self.assertFalse(native.show('powershell.exe', 'T', 'M', platform='win32'))
            self.assertFalse(native.show('/x', 'T', 'M', platform='sunos5'))
        self.assertEqual(len(recorder.calls), 5)
        for argv, options in recorder.calls:
            self.assertIsInstance(argv, list)
            self.assertIs(options['shell'], False)
            self.assertEqual(options['timeout'], native.TIMEOUT_SECONDS)
            self.assertIs(options['check'], False)
            for stream in ('stdin', 'stdout', 'stderr'):
                self.assertEqual(options[stream], subprocess.DEVNULL)
            self.assertNotIn('env', options)
        self.assertEqual(recorder.calls[-1][1]['creationflags'], 0x08000000)
        self.assertNotIn('creationflags', recorder.calls[0][1])

    def test_executable_uses_fixed_paths_only(self):
        seen = []

        def exists(path):
            seen.append(path)
            return path == '/bin/notify-send'

        with patch.dict('os.environ', {'PATH': '/tmp/evil'}):
            self.assertEqual(native.executable('linux', exists), '/bin/notify-send')
            self.assertIsNone(native.executable('darwin', exists))
            self.assertIsNone(native.executable('cygwin', exists))
        self.assertEqual(seen, ['/usr/bin/notify-send', '/bin/notify-send', '/usr/bin/osascript'])
        with patch.dict('os.environ', {'SystemRoot': r'D:\Win'}):
            self.assertEqual(native.executable('win32', lambda path: True),
                             r'D:\Win\System32\WindowsPowerShell\v1.0\powershell.exe')

    def test_messages_hold_only_states_and_counts(self):
        bodies = [BELOW, dict(BELOW, event='reminder', previous='below'),
                  dict(BELOW, state='unavailable', available=None), dict(BELOW, state='corrupt', available=None),
                  dict(BELOW, event='recovered', state='healthy', previous='below', available=7),
                  dict(event='dropped', count=3, at=int(NOW)),
                  dict(event='missed', count=1, total=2, at=int(NOW))]
        for lang in ('en', 'ru'):
            texts = [native.message(body, lang) for body in bodies]
            self.assertEqual(len({title for title, _ in texts}), 6)  # alert and reminder share a title
            for title, text in texts:
                self.assertTrue(title.startswith('Proxy Workbench: '))
                for marker in ('203.0.113.', 'http', '/', base.SECRET):
                    self.assertNotIn(marker, title + text)
        self.assertIn('1', native.message(BELOW, 'en')[1])
        self.assertIn('5', native.message(BELOW, 'en')[1])
        self.assertTrue(native.message(bodies[1], 'en')[1].startswith('Reminder. '))
        self.assertIn('3', native.message(bodies[-2], 'ru')[1])


class PoolNotifyTests(base.PoolAlertsTests):
    """The ``--notify`` channel on top of the existing pool alert fixtures."""

    def setUp(self):
        super().setUp()
        for name in ('run', 'Popen', 'call', 'check_call', 'check_output'):
            self.enterContext(patch.object(subprocess, name, _forbidden))
        self.shown = Recorder()
        self.enterContext(patch.object(native, '_run', self.shown))
        self.enterContext(patch.object(native, 'executable', lambda platform=None: FAKE_PROGRAM))
        self.enterContext(patch.object(native.i18n, 'LANG', 'en'))

    def titles(self):
        titles = []
        for argv, _ in self.shown.calls:
            if argv[-2] == '-EncodedCommand':
                script = base64.b64decode(argv[-1], validate=True).decode('utf-16-le')
                title = re.search(r"^\$t = .*FromBase64String\('([^']+)'\)", script, re.M)
                self.assertIsNotNone(title)
                titles.append(base64.b64decode(title[1], validate=True).decode('utf-8'))
            else:
                titles.append(argv[-2])
        return titles

    def test_threshold_crossing_recovery_and_dedup(self):
        self.publish(10, 10, 600)
        self.assertEqual(self.results('--notify'), ['first_run', 'status', 'baseline'])
        self.assertEqual(self.shown.calls, [])
        self.now = NOW + 11
        self.assertEqual(self.results('--notify'), ['status', 'alert', 'notified'])
        self.now = NOW + 20
        self.assertEqual(self.results('--notify'), ['status'])  # same state: nothing new
        self.publish(600, 600, 600)
        self.now = NOW + 30
        self.assertEqual(self.results('--notify'), ['status', 'recovered', 'notified'])
        self.assertEqual(self.titles(), ['Proxy Workbench: few addresses', 'Proxy Workbench: pool recovered'])
        argv, options = self.shown.calls[0]
        self.assertEqual(argv[0], FAKE_PROGRAM)
        self.assertIs(options['shell'], False)
        self.assertEqual(self.saved()[alerts.NATIVE], [])
        self.assertEqual(self.calls, [])  # no webhook without --send

    def test_adapter_failure_keeps_the_event_and_retries_in_order(self):
        self.publish(10, 10, 600)
        self.cli('--notify')
        self.now = NOW + 11
        self.shown.codes = [1]
        run = self.cli('--notify', status=1)
        self.assertEqual(run[-1], dict(result='notify_failed', event='alert', attempt=1, retry_in=30))
        [item] = self.saved()[alerts.NATIVE]
        self.assertEqual((item['body']['event'], item['attempts']), ('alert', 1))
        self.now = NOW + 20  # retry not due yet; the queued alert also stands in for a reminder
        self.assertEqual(self.results('--notify', status=1), ['status'])
        self.assertEqual(len(self.shown.calls), 1)
        self.now = NOW + 41
        self.shown.codes = [subprocess.TimeoutExpired('x', 15)]
        self.assertEqual(self.cli('--notify', status=1)[-1]['retry_in'], 60)
        self.publish(600, 600, 600)
        self.now = NOW + 101
        self.assertEqual(self.results('--notify'), ['status', 'recovered', 'notified', 'notified'])
        self.assertEqual(self.titles()[-2:], ['Proxy Workbench: few addresses', 'Proxy Workbench: pool recovered'])

    def test_raising_adapter_and_interrupt_do_not_lose_the_event(self):
        self.publish(10, 10, 600)
        self.cli('--notify')
        self.now = NOW + 11
        with patch.object(native, 'show', side_effect=RuntimeError(base.SECRET)):
            self.assertEqual(self.cli('--notify', status=1)[-1]['result'], 'notify_failed')
        self.assertEqual(len(self.saved()[alerts.NATIVE]), 1)
        self.now = NOW + 50
        with patch.object(alerts, 'notify', side_effect=KeyboardInterrupt):
            self.cli('--notify', status=130)
        self.assertEqual(len(self.saved()[alerts.NATIVE]), 1)
        self.assertEqual(self.results('--notify'), ['status', 'notified'])

    def test_reminder_is_suppressed_while_an_alert_waits(self):
        self.publish(10)
        self.shown.codes = [1]
        self.cli('--notify', status=1)
        self.now = NOW + 3600
        self.shown.codes = [1]
        self.assertEqual(self.results('--notify', status=1), ['status', 'notify_failed'])
        self.assertEqual([item['body']['event'] for item in self.saved()[alerts.NATIVE]], ['alert'])
        self.now = NOW + 3600 * 3
        self.assertEqual(self.results('--notify'), ['status', 'notified'])
        self.now = NOW + 3600 * 4
        self.assertEqual(self.results('--notify'), ['status', 'reminder', 'notified'])

    def test_overflow_becomes_one_dropped_notification(self):
        self.publish(10)
        self.shown.codes = [1]
        self.cli('--notify', status=1)
        for step in range(1, 20):
            # Alternate between two unhealthy states; every change is an alert.
            self.now = NOW + step
            if step % 2:
                (self.root / exportsvc.POINTER_NAME).rename(self.home / 'away.json')
            else:
                (self.home / 'away.json').rename(self.root / exportsvc.POINTER_NAME)
            self.cli('--notify', status=1)
        queue = self.saved()[alerts.NATIVE]
        self.assertEqual(len(queue), alerts.MAX_PENDING)
        self.assertEqual(queue[0]['body'], dict(event='dropped', count=5, at=int(NOW)))
        self.assertEqual(queue[0]['attempts'], 1)  # keeps the failed head's retry schedule
        self.now = NOW + 4000
        run = self.cli('--notify')
        self.assertEqual(run[1], dict(result='notified', event='dropped', count=5))
        self.assertEqual(len(run), 1 + alerts.MAX_PENDING)
        self.assertEqual(self.titles()[1], 'Proxy Workbench: notifications dropped')
        self.assertEqual(self.saved()[alerts.NATIVE], [])

    def test_dry_run_prints_and_never_shows_or_writes(self):
        self.publish(10, 10, 600)
        self.cli('--notify')
        before = (self.home / alerts.STATE_FILE).read_bytes()
        self.now = NOW + 11
        run = self.cli('--notify', '--dry-run')
        self.assertEqual(run[1:], [dict(result='alert', state='below', previous='healthy', available=1, minimum=2),
                                   dict(result='notify_preview', event='alert',
                                        title='Proxy Workbench: few addresses',
                                        text=native.message(dict(BELOW, available=1, minimum=2,
                                                                 since=int(NOW + 11), at=int(NOW + 11)),
                                                            'en')[1])])
        self.assertEqual(self.shown.calls, [])
        self.assertEqual((self.home / alerts.STATE_FILE).read_bytes(), before)
        # Without a write the same alert is still pending for a real run.
        self.assertEqual(self.results('--notify'), ['status', 'alert', 'notified'])
        for options in (('--dry-run',), ('--dry-run', '--notify', '--send')):
            error = io.StringIO()
            with redirect_stderr(error), self.assertRaises(SystemExit) as raised:
                alerts.main(['--data', str(self.home), '--min', '2', *options])
            self.assertEqual(raised.exception.code, 2)

    def test_send_and_notify_share_events(self):
        self.publish(10, 10, 600)
        self.cli('--send', '--notify')
        self.now = NOW + 11
        self.assertEqual(self.results('--send', '--notify'), ['status', 'alert', 'delivered', 'notified'])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(len(self.shown.calls), 1)

    def test_missing_system_program_fails_closed(self):
        self.publish(10)
        with patch.object(native, 'executable', lambda platform=None: None):
            self.assertEqual(self.cli('--notify', status=2), [dict(result='notify_unavailable')])
            self.assertEqual(self.cli('--notify', '--dry-run', status=2), [dict(result='notify_unavailable')])
        self.assertFalse((self.home / alerts.STATE_FILE).exists())

    def schedule_db(self):
        from proxy_workbench.proxies.checks import engine as proxytool
        conn = self.enterContext(proxytool.Workbench(self.home)).conn
        conn.executemany('INSERT INTO schedules(id,enabled,paused) VALUES(?,?,?)',
                         [('private-morning', 1, 0), ('private-evening', 1, 0), ('private-night', 0, 0),
                          ('private-resting', 1, 1)])
        conn.commit()
        counter = iter(range(1, 10**6))

        def append(schedule, state, missed=0):
            conn.execute('INSERT INTO schedule_run(id,schedule_id,started_at,state,missed) VALUES(?,?,?,?,?)',
                         (f'private-run-{next(counter)}', schedule, 1.0, state, missed))
            conn.commit()

        return append

    def test_missed_schedule_runs_raise_once_on_every_channel(self):
        self.publish(600, 600, 600)
        append = self.schedule_db()
        for state in ('failed', 'skipped'):
            append('private-morning', state)
        # Misses that happened before the monitor ever looked are a quiet baseline.
        self.assertEqual(self.results('--notify', '--send'), ['first_run', 'status', 'baseline'])
        self.assertEqual(len(self.saved()[alerts.SCHEDULES]), 1)
        append('private-evening', 'failed')
        self.assertEqual(self.results('--notify', '--send'), ['status'])
        append('private-evening', 'running')  # unfinished runs are passed over
        append('private-evening', 'timed_out')
        self.now = NOW + 5
        run = self.cli('--notify', '--send')
        self.assertEqual([line['result'] for line in run], ['status', 'missed', 'delivered', 'notified'])
        self.assertEqual(run[1], dict(result='missed', count=1, total=2))
        self.assertEqual(run[3], dict(result='notified', event='missed', count=1))
        self.assertEqual(self.calls[0][2], dict(event='missed', count=1, total=2, at=int(NOW + 5)))
        self.assertEqual(self.titles(), ['Proxy Workbench: missed schedule runs'])
        append('private-evening', 'failed')  # still missing: deduplicated
        for state in ('failed', 'failed'):
            append('private-night', state)  # disabled schedules never count
            append('private-resting', state)  # nor paused ones
        self.assertEqual(self.results('--notify', '--send'), ['status'])
        append('private-evening', 'succeeded')
        self.assertEqual(self.results('--notify', '--send'), ['status'])
        self.assertEqual(len(self.saved()[alerts.SCHEDULES]), 1)
        append('private-evening', 'queued', 3)  # one wake-up merged three missed slots
        self.assertEqual(self.results('--notify', '--send'), ['status', 'missed', 'delivered', 'notified'])
        with patch.object(alerts.sqlite3, 'connect', side_effect=alerts.sqlite3.OperationalError('x')):
            self.assertEqual(self.results('--notify', '--send'), ['status'])
        self.assertEqual(len(self.saved()[alerts.SCHEDULES]), 2)
        raw = (self.home / alerts.STATE_FILE).read_text()
        self.assertNotIn('private', raw)
        self.assertNotIn('private', json.dumps([call[2] for call in self.calls]))
        self.assertNotIn('private', json.dumps([argv for argv, _ in self.shown.calls]))

    def test_missed_schedule_reader_is_read_only(self):
        self.assertIsNone(alerts.missed_schedules(self.home))  # no database
        append = self.schedule_db()
        append('private-morning', 'failed', 2)
        database = self.home / alerts.DATABASE
        before = database.stat().st_mtime_ns, database.read_bytes()
        [ref] = alerts.missed_schedules(self.home)
        self.assertRegex(ref, '^[0-9a-f]{24}$')
        self.assertEqual((database.stat().st_mtime_ns, database.read_bytes()), before)
        link = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (link / alerts.DATABASE).symlink_to(database)
        self.assertIsNone(alerts.missed_schedules(link))

    def test_state_validation_and_old_files(self):
        self.publish(600, 600, 600)
        self.cli()
        self.assertNotIn(alerts.NATIVE, self.saved())  # files without --notify keep the old shape
        self.assertEqual(self.results('--notify'), ['status'])
        state = self.saved()
        self.assertEqual(state[alerts.NATIVE], [])
        item = dict(body=BELOW, attempts=0, next_at=int(NOW))
        dropped_item = dict(body=dict(event='dropped', count=2, at=int(NOW)), attempts=0, next_at=int(NOW))
        self.assertTrue(alerts._valid_state(dict(state, native=[dropped_item, item])))
        for bad in ([item, dropped_item], [dict(item, body=dict(BELOW, path='/x'))], [dict(item, attempts=-1)],
                    [item] * 17, {}, [dict(dropped_item, body=dict(dropped_item['body'], count=1))]):
            with self.subTest(bad=bad):
                self.assertFalse(alerts._valid_state(dict(state, native=bad)))
        missed = dict(event='missed', count=1, total=1, at=int(NOW))
        queued = dict(key='a' * 64, body=missed, attempts=0, next_at=int(NOW))
        self.assertTrue(alerts._valid_state(dict(state, schedules=['0' * 24, 'f' * 24], pending=[queued],
                                                 native=[dict(body=missed, attempts=0, next_at=int(NOW))])))
        for bad in (dict(schedules=['f' * 24, '0' * 24]), dict(schedules=['0' * 24] * 2),
                    dict(schedules=['private-morning']), dict(schedules=None),
                    dict(pending=[dict(queued, body=dict(missed, count=2))]),
                    dict(pending=[dict(queued, body=dict(missed, name='x'))]), dict(extra=1)):
            with self.subTest(bad=bad):
                self.assertFalse(alerts._valid_state(dict(state, **bad)))


# Do not run the inherited webhook tests a second time.
for _name in [name for name in vars(base.PoolAlertsTests) if name.startswith('test_')]:
    setattr(PoolNotifyTests, _name, None)


if __name__ == '__main__':
    unittest.main()
