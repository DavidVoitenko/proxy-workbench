"""The resource gate uses synthetic counts and a virtual clock."""
from contextlib import redirect_stdout
from contextlib import closing
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
soak = runpy.run_path(str(ROOT / 'packaging/soak_resources.py'))
BASE = dict(rss_kib=10000, threads=7, files=20)


class Resources(unittest.TestCase):
    def test_scheduled_hour_is_opt_in_and_manual_runs_remain_available(self):
        text = (ROOT / '.github/workflows/soak.yml').read_text('utf-8')
        self.assertIn("if: github.event_name == 'workflow_dispatch' || vars.PWB_SOAK == 'enabled'", text)
        self.assertIn('permissions:\n  contents: read', text)
        self.assertNotIn('secrets.', text)

    def test_counts_only_the_running_process_and_closes_the_directory(self):
        with tempfile.TemporaryDirectory() as home:
            for name in ('0', '1', '2', 'scanner'):
                (Path(home) / name).touch()
            status = io.BytesIO(b'VmRSS: 5120 kB\nThreads: 8\n')
            directory = soak['os'].scandir(home)
            with closing(directory), patch('builtins.open', return_value=status) as read, \
                    patch.object(soak['os'], 'scandir', return_value=directory) as scan:
                self.assertEqual(soak['snapshot'](), dict(rss_kib=5120, threads=8, files=3))
                read.assert_called_once_with('/proc/self/status', 'rb')
                scan.assert_called_once_with('/proc/self/fd')
                self.assertTrue(status.closed)

    def test_strict_process_numbers(self):
        parse = soak['parse_status']
        raw = b'Name:\tpython\nVmHWM:\t 900000 kB\nVmRSS:\t  10240 kB\nThreads:\t13\n'
        self.assertEqual(parse(raw), (10240, 13))
        for value in (b'-1 kB', b'0 kB', b'+1 kB', b'1.0 kB', b'1 MB', b'2', b'2 kB extra', b'1' * 13 + b' kB'):
            with self.assertRaises(ValueError):
                parse(raw.replace(b'10240 kB', value))
        for value in (raw * 2, raw + b' ' * 65536, b'', raw.replace(b'13', b'1e9'), raw.replace(b'VmRSS', b'RssAnon')):
            with self.assertRaises(ValueError):
                parse(value)

    def test_rising_medians_fail_independently_and_one_time_allocations_pass(self):
        check = soak['growth']
        for field in BASE:
            def rows(delta):
                return [{**BASE, field: BASE[field] + delta(i)} for i in range(60)]
            self.assertEqual(set(check(rows(lambda i: i * 512))), {field})
            self.assertEqual(check(rows(lambda i: 30000 * (i >= 30 or i == 23))), {})
            self.assertEqual(check(rows(lambda i: 50000 * (i < 9 or i == 59))), {})
        for series in ([BASE] * 59, [dict(BASE, threads=True)] * 60):
            with self.assertRaises(ValueError):
                check(series)

    def test_minute_samples_and_hour_exit_status_without_sleeping(self):
        main = soak['main']
        now = [0]
        stop = Mock()

        def advance(seconds):
            now[0] += seconds
            return False

        stop.wait.side_effect = advance
        with patch.dict(main.__globals__, snapshot=lambda: dict(BASE, files=now[0]), time=Mock(
                monotonic=lambda: now[0], process_time=lambda: 0)), redirect_stdout(io.StringIO()):
            rows = soak['sample'](stop, 0)
            self.assertEqual([row['files'] for row in rows], list(range(60, 3601, 60)))
        for series, expected in ((rows, 1), ([BASE] * 60, 0)):
            with patch.dict(main.__globals__, snapshot=lambda: BASE, sample=lambda *_: series), \
                    patch.object(soak['soak_api'], 'exercise') as exercise, redirect_stdout(io.StringIO()):
                self.assertEqual(main(), expected)
                self.assertEqual(exercise.call_args.args[1], 3600)
                self.assertFalse(exercise.call_args.args[0].exists())
