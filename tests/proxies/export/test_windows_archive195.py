"""One real loopback listener. Simulate only the Windows file APIs on POSIX."""
import json
import os
from pathlib import PureWindowsPath
import stat
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import events_live as live, events_live_windows as win
from proxy_workbench.proxies.export import events_local as local
from proxy_workbench.gateway import group_ports
from tests.proxies.export import test_private_export184 as private


class WindowsChecks(unittest.TestCase):
    def test_require_python_313_and_fixed_disk_before_reading_anything(self):
        with patch.object(win, 'sys', SimpleNamespace(version_info=(3, 12))):
            self.assertRaises(ValueError, win._kernel)
        kernel = SimpleNamespace(GetDriveTypeW=lambda anchor: 3 if anchor == 'C:\\' else 4)
        with (patch.object(win, '_kernel', return_value=kernel),
              patch.object(win, 'Path', PureWindowsPath),
              patch.object(PureWindowsPath, 'absolute', lambda path: path, create=True),
              patch.object(os.path, 'isreserved', lambda name: ':' in name, create=True)):
            win.check_local(r'C:\data')
            for path in (r'Z:relative', r'Z:\data', r'\\server\share\data', r'C:\data:stream', r'\\?\C:\data'):
                with self.subTest(path=path):
                    self.assertRaises(ValueError, win.check_local, path)

    def test_only_lock_violation_proves_writer(self):
        files = object.__new__(win.WindowsFiles)
        flags = []
        files.kernel = SimpleNamespace(LockFileEx=lambda h, mode, *args: flags.append(mode))
        with (patch.object(win.c, 'get_last_error', return_value=33, create=True) as error,
              patch.object(win.c, 'WinError', OSError, create=True)):
            self.assertFalse(files._lock(1, writer=False))
            self.assertRaises(OSError, files._lock, 1, writer=True)
            error.return_value = 5
            self.assertRaises(OSError, files._lock, 1, writer=False)
        self.assertEqual(flags, [1, 3, 1])


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'owner-only directories unavailable')
class WindowsWatch(unittest.TestCase):
    cli = private.PrivateWatchTests.cli
    approve = private.PrivateWatchTests.approve
    action = private.PrivateWatchTests.action
    advance = private.PrivateWatchTests.advance
    test_restart_and_modes = private.PrivateWatchTests.test_missing_lease_restart_and_modes

    def setUp(self):
        if os.name == 'posix':
            self.simulate_windows()
        private.PrivateWatchTests.setUp(self)
        self.lease = self.manager._archive_leases[self.key]
        self.assertIsInstance(self.lease.windows, win.WindowsFiles)

    def simulate_windows(self):
        import fcntl

        writers = {}

        def opened(files, path, *, writer):
            if writer:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
                writers[fd] = path
                return fd
            return os.open(path, os.O_RDONLY | os.O_NOFOLLOW)

        def close(fd):
            path = writers.pop(fd, None)
            if path and path.exists() and os.path.samestat(path.lstat(), os.fstat(fd)):
                path.unlink()
            os.close(fd)

        def lock(handle, flags, reserved, low, high, offset):
            self.assertEqual((flags, reserved, low, high), (3 if handle.value in writers else 1, 0, 1, 0))
            try:
                mode = fcntl.LOCK_EX if flags == 3 else fcntl.LOCK_SH
                fcntl.flock(handle.value, mode | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                return False

        def initialize(files):
            files.descriptor = 'owner-only'
            files.kernel = SimpleNamespace(LockFileEx=lock, GetSystemTimePreciseAsFileTime=lambda dest: None,
                                           SetFileTime=lambda handle, *args: os.utime(handle.value) is None)

        host = SimpleNamespace(**vars(os))
        host.name, host.close = 'nt', close
        for module in (live, local, win, group_ports):
            self.enterContext(patch.object(module, 'os', host))
        self.enterContext(patch.object(group_ports, 'sys', SimpleNamespace(version_info=(3, 13))))
        self.enterContext(patch.object(local, 'sys', SimpleNamespace(version_info=(3, 13))))
        self.enterContext(patch.dict(sys.modules, {'msvcrt': SimpleNamespace(get_osfhandle=lambda fd: fd)}))
        self.enterContext(patch.object(win.c, 'get_last_error', return_value=33, create=True))
        self.enterContext(patch.object(win, 'check_local'))
        self.enterContext(patch.object(win.WindowsFiles, '__init__', initialize))
        self.enterContext(patch.object(win.WindowsFiles, '_open', opened))
        self.enterContext(patch.object(win.WindowsFiles, '_security', return_value='owner-only'))

    def test_consent_snapshots_and_revocation(self):
        plan, = self.cli()
        self.assertEqual([entry['host'] for entry in plan['entries']], ['127.0.0.1'] * 2)
        results = self.cli(*self.approve())
        self.assertEqual([row['result'] for row in results], ['local_snapshot'] * 3 + ['local_expired'])
        for folder in self.target.glob('snapshot-*'):
            self.assertEqual(json.loads((folder / 'proxies.json').read_bytes()), plan['entries'])
            self.assertFalse((folder / '.git').exists())
        self.target = self.home / 'revoke'
        self.now = 1800000000
        self.clock.sleep.side_effect = lambda step: (self.advance(step), (self.target / 'approval.json').unlink())
        results = self.cli(*self.approve(), code=2)
        self.assertEqual([row['result'] for row in results], ['local_snapshot', 'local_state_error'])

    def test_private_owner_stale_and_future_pulse(self):
        self.approve()
        with self.lease.lock, patch.object(win.WindowsFiles, '_security', return_value='other owner'):
            self.cli(code=2)
        stamp = self.lease.path.lstat().st_mtime
        for now in (stamp - 1, stamp + 7):
            with patch.object(live, 'time', SimpleNamespace(time=lambda: now)):
                self.cli(code=2)
        self.assertFalse(self.target.exists())

    def test_duplicate_and_unlocked_probes_are_not_writers(self):
        files = self.lease.windows
        prefix = self.lease.path.name.rpartition('-')[0] + '-'
        duplicate, path = files.create(self.manager.data, prefix)
        try:
            self.cli(code=2)
        finally:
            live.os.close(duplicate)
        self.assertFalse(path.exists())
        with patch.object(files, '_lock', return_value=True):
            unlocked, path = files.create(self.manager.data, prefix)
        try:
            self.action('stop')
            with self.assertRaises(ValueError), files.probe(path, path.lstat()):
                self.fail('accepted an unlocked file')
            self.cli(code=2)
        finally:
            live.os.close(unlocked)

    @unittest.skipUnless(os.name == 'posix', 'simulate replacement even when Windows denies delete sharing')
    def test_changed_name_reparse_and_hardlink_fail_without_touching_replacement(self):
        path = self.lease.path
        before = path.lstat()
        fake = SimpleNamespace(st_mode=before.st_mode, st_nlink=1,
                               st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        with self.lease.lock, patch.object(win.os, 'fstat', return_value=fake):
            self.cli(code=2)
        other = self.home / 'other'
        with self.lease.lock:
            os.link(path, other)
            self.cli(code=2)
            other.unlink()
            path.rename(other)
            path.touch(mode=0o600)
            os.utime(path, (100, 100))
        self.lease._pulse()
        self.assertIsNone(self.lease.fd)
        self.assertEqual(path.stat().st_mtime, 100)
        self.cli(code=2)

    @unittest.skipUnless(os.name == 'nt', 'native cross-process Windows file lock')
    def test_native_second_process_observes_renewal_and_loss_of_lock(self):
        path = self.lease.path
        before = os.fstat(self.lease.fd).st_mtime_ns
        deadline = time.monotonic() + 5
        while os.fstat(self.lease.fd).st_mtime_ns <= before and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertGreater(os.fstat(self.lease.fd).st_mtime_ns, before)
        command = [sys.executable, '-B', '-m', 'proxy_workbench.export_events', '--data', str(self.data),
                   '--archive', str(self.target), '--watch-local', '--local-port', str(self.port),
                   '--interval', '15', '--local-until', str(int(time.time()) + 600)]

        def child(args, expected):
            with subprocess.Popen(args, stdout=subprocess.PIPE) as proc:
                try:
                    output, _ = proc.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    raise
                self.assertEqual(proc.returncode, expected, output)
                return json.loads(output)

        preview = child(command, 0)
        self.assertEqual(preview['result'], 'local_watch_preview')
        self.action('stop')
        self.assertFalse(path.exists())
        self.action('start')
        failure = child([*command, '--confirm-local', preview['confirmation']], 2)
        self.assertEqual(failure['result'], 'local_state_error')
        self.assertFalse(self.target.exists())
