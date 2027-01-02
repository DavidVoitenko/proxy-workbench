"""The resource gate uses synthetic counts and a virtual clock."""
from contextlib import closing, contextmanager, nullcontext, redirect_stdout
import io
import json
import os
from pathlib import Path
import runpy
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[2]
soak = runpy.run_path(str(ROOT / 'packaging/soak_resources.py'))
BASE = dict(rss_kib=10000, threads=7, files=20)


class Resources(unittest.TestCase):
    def test_the_hour_of_a_night_is_opt_in_the_week_is_not_and_manual_runs_remain(self):
        text = (ROOT / '.github/workflows/soak.yml').read_text('utf-8')
        self.assertIn("if: inputs.what == 'hour' || github.event.schedule == '41 2 * * *' && vars.PWB_SOAK == 'enabled'", text)
        for what in ('day', 'update'):
            self.assertIn(f"    if: inputs.what == '{what}' || github.event.schedule == '11 4 * * 6'\n", text)
        self.assertIn('default: hour', text)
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


class DesktopWeek(unittest.TestCase):
    def test_two_recoveries_and_interrupted_run_close_the_session_and_window(self):
        from tests.support import soak_week
        from tests.support.offline_guard import offline_network

        before = set(threading.enumerate())
        with offline_network() as attempts, tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            with self.assertRaises(InterruptedError), soak_week.desktop(home) as (cycle, idle):
                self.assertEqual([cycle(), cycle()], [180, 360])
                self.assertTrue(all(value > 0 for value in soak_week.sizes(home).values()))
                self.assertGreaterEqual(idle(), 0)
                raise InterruptedError()
            self.assertFalse([t.name for t in set(threading.enumerate()) - before
                              if t.name.startswith(('desktop-control', 'unblock-'))])
            self.assertFalse(attempts)

    def test_linux_descriptors_include_sockets_but_exclude_the_scanner(self):
        sample = soak['snapshot']
        entries = [Mock() for _ in range(4)]
        for entry, mode in zip(entries, (stat.S_IFDIR, stat.S_IFREG, stat.S_IFSOCK)):
            entry.stat.return_value.st_mode = mode
        entries[-1].stat.side_effect = FileNotFoundError
        with patch.dict(sample.__globals__, counters=lambda: (1024, 3)), \
                patch.object(soak['os'], 'scandir', return_value=nullcontext(entries)):
            self.assertEqual(sample(count_sockets=True), dict(rss_kib=1024, threads=3, files=2, sockets=1))

    def test_linux_children_include_workers_and_reject_corrupt_or_unbounded_lists(self):
        count = soak['linux_children']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ('1', '2'):
                (root / name).mkdir()
                (root / name / 'children').write_bytes(b'123 456 ' if name == '1' else b'789 ')
            scan = soak['os'].scandir
            with patch.object(soak['os'], 'scandir', lambda path: scan(root)):
                self.assertEqual(count(), 3)
                for bad in (b'1 -2', b' ' * 65537):
                    (root / '2' / 'children').write_bytes(bad)
                    with self.assertRaises(ValueError):
                        count()

    def test_process_counts_native_sockets_and_children(self):
        sample = soak['process_snapshot']
        soak['warm_up']()
        for _ in range(2):
            before = sample()
            # Windows counts a socket only when it has an address.
            with socket.create_server(('127.0.0.1', 0)) as sock, subprocess.Popen(
                    [sys.executable, '-B', '-c', 'import sys; sys.stdin.buffer.read(1)'], stdin=subprocess.PIPE) as child:
                try:
                    opened = sample()
                    self.assertGreaterEqual(sock.fileno(), 0)
                    self.assertEqual(opened['sockets'], before['sockets'] + 1)
                    self.assertEqual(opened['children'], before['children'] + 1)
                    self.assertGreaterEqual(opened['files'], before['files'] + 2)
                finally:
                    child.communicate(timeout=10)
            closed = sample()
        for field in ('sockets', 'children', 'files'):
            self.assertEqual(closed[field], before[field])
        release = threading.Event()
        waiting = threading.Thread(target=release.wait)
        waiting.start()
        try:
            self.assertEqual(sample()['threads'], before['threads'] + 1)
        finally:
            release.set()
            waiting.join()
        kept = bytearray(os.urandom(1) * (32 << 20))
        self.assertGreater(sample()['rss_kib'], before['rss_kib'] + (24 << 10))
        del kept

    def test_an_unknown_system_is_refused(self):
        with patch.object(sys, 'platform', 'plan9'), self.assertRaises(OSError):
            soak['process_snapshot']()

    def test_windows_files_bounds_handle_query_buffer_before_allocation(self):
        import ctypes
        allocated = []

        class FakeC:
            c_size_t = ctypes.c_size_t
            c_int = int
            c_void_p = object
            c_ulong = int
            Structure = ctypes.Structure

            @staticmethod
            def sizeof(_):
                return 8

            @staticmethod
            def POINTER(t):
                return t

            @staticmethod
            def byref(obj):
                return obj

            @staticmethod
            def create_string_buffer(size):
                allocated.append(size)
                if size > 1 << 24:
                    raise MemoryError(f'buffer too large: {size}')
                return bytearray(size)

            @staticmethod
            def WinDLL(_):
                def query(_handle, _info, _buf, _size, needed):
                    needed.value = 1 << 26
                    return 0xC0000004
                return Mock(NtQueryInformationProcess=query)

        class FakeW:
            HANDLE = lambda v: v
            DWORD = ctypes.c_uint32
            ULONG = lambda: Mock(value=0)

        fake_msvcrt = Mock(get_osfhandle=lambda fd: 1)
        with patch.dict(sys.modules, {'msvcrt': fake_msvcrt}), self.assertRaises(OSError):
            soak['windows_files'](FakeC, FakeW)
        self.assertTrue(all(size <= 1 << 24 for size in allocated), allocated)

    def test_gate_checks_each_resource_and_teardown_independently(self):
        check = soak['week_growth']
        proc = dict(BASE, sockets=1, children=0)
        row = dict(proc, traced_bytes=200, database_bytes=320000, list_bytes=540,
                   journal_bytes=100, idle_cpu_percent=0.1)
        rows = [dict(row, journal_bytes=500000 if i % 2 else 100) for i in range(8)]
        self.assertEqual(check(rows, proc, proc), {})
        with self.assertRaises(ValueError):
            check(rows[:-1], proc, proc)
        for field in row:
            change = 1 if field in ('sockets', 'children', 'files', 'threads') else 1000000
            rising = [dict(item, **{field: item[field] + i * change}) for i, item in enumerate(rows)]
            self.assertEqual(set(check(rising, proc, proc)), {field})
            if change == 1:
                after = dict(proc, **{field: proc[field] + 1})
                self.assertEqual(check(rows, proc, after), {'unclosed_' + field: 1})

    def test_week_samples_the_exact_clock_and_reports_leaks_with_a_nonzero_exit(self):
        from tests.support import soak_week

        week = soak['week']
        proc = dict(BASE, sockets=1, children=0)
        sizes = dict(database_bytes=320000, list_bytes=540, journal_bytes=100)
        homes = []

        @contextmanager
        def desktop(home):
            homes.append(home)
            yield iter(range(180, 604801, 180)).__next__, lambda: 0.1

        for leaked in (0, 1):
            output = io.StringIO()
            snapshots = iter([proc] * 9 + [dict(proc, children=leaked)])
            with patch.object(soak_week, 'desktop', desktop), patch.object(soak_week, 'sizes', lambda home: sizes), \
                    patch.dict(week.__globals__, process_snapshot=snapshots.__next__, gc=Mock()), redirect_stdout(output):
                self.assertEqual(week(), leaked)
            *samples, summary = map(json.loads, output.getvalue().splitlines())
            self.assertEqual([r['virtual_seconds'] for r in samples[1:]], [86400 * i for i in range(1, 8)])
            self.assertEqual(samples[-1]['cycles'], 3360)
            self.assertEqual(bool(summary['failures']), bool(leaked))
            self.assertFalse(homes[-1].exists())
