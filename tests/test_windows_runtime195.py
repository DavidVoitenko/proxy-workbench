"""Contract of the native Windows job. Does not launch Windows binaries on this host."""
from contextlib import redirect_stdout
import ctypes
from ctypes import wintypes
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import verify_windows_runtime as runtime


class NativeDelivery(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(runtime.build, 'require_windows'))
        self.enterContext(patch.object(runtime.update_preflight, '_windows_x64_available', return_value=True))
        self.target = self.enterContext(patch.object(runtime.vpn_distribution, '_target'))
        self.target.return_value = 'windows-arm64'
        self.pe = self.enterContext(patch.object(runtime.build, 'check_subsystems'))
        self.console = self.enterContext(patch.object(runtime.build, 'verify_portable_cli'))
        self.console.return_value = dict(core_target='windows-arm64', desktop_mode='x64-emulated')
        self.desktop = self.enterContext(patch.object(runtime.build, 'verify_launch'))
        self.native = self.enterContext(patch.object(runtime, '_tests'))
        self.shell = self.enterContext(patch.object(runtime.ctypes, 'WinDLL', create=True))
        self.shell.return_value.GetShellWindow.return_value = 0
        self.launch = self.enterContext(patch.object(subprocess, 'run'))
        self.report = dict(local_checks_match=False, interface='missing', ipv4='uncompared',
                           ownership_verified=False, protection_verified=False)
        self.launch.return_value = subprocess.CompletedProcess([], 1, stdout=json.dumps(self.report).encode())
        self.enterContext(patch.dict(runtime.os.environ, GITHUB_STEP_SUMMARY=''))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))
        self.args = ['--dist', str(self.home), '--expected-core', 'windows-arm64']

    @unittest.skipIf(sys.version_info < (3, 13), 'runtime requires Python 3.13 or later')
    def test_headless_host_never_claims_tray_or_tunnel(self):
        runtime.main(self.args)
        self.assertIn('Tray unverified', self.out.getvalue())
        self.assertIn('VPN core not launched', self.out.getvalue())
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[0][1:], ['vpn-policy', 'windows-status'])
        self.native.assert_called_once_with(*runtime.NATIVE)
        self.desktop.assert_called_once()
        self.assertRaises(runtime.build.BuildError, runtime._tray, True)

    @unittest.skipIf(sys.version_info < (3, 13), 'runtime requires Python 3.13 or later')
    def test_mismatched_host_or_frozen_target_prevents_launch(self):
        self.assertRaises(runtime.build.BuildError, runtime.main, [*self.args[:-1], 'windows-amd64'])
        self.pe.assert_not_called()
        self.console.return_value = dict(core_target='windows-amd64')
        self.assertRaises(runtime.build.BuildError, runtime.main, self.args)
        self.desktop.assert_not_called()
        self.launch.assert_not_called()

    def test_broken_frozen_command_or_false_claim_fails(self):
        for stdout in (b'', b'{}', json.dumps(dict(self.report, protection_verified=True)).encode()):
            self.launch.return_value = subprocess.CompletedProcess([], 1, stdout=stdout)
            self.assertRaises(runtime.build.BuildError, runtime._frozen_routes, self.home / 'fixture.exe')

    def test_interactive_worker_must_confirm_shutdown(self):
        self.shell.return_value.GetShellWindow.return_value = 1
        self.launch.return_value = Mock(stdout=b'partial')
        self.assertRaises(runtime.build.BuildError, runtime._tray, False)
        self.launch.return_value = Mock(stdout=b'WINDOWS_TRAY_PASS\r\n')
        self.assertIn('passed', runtime._tray(True))

    def _run_tray_probe(self, required, *, hwnd=101, icon=202, add_result=1, last_error=0):
        class NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [
                ('cbSize', wintypes.DWORD),
                ('hWnd', wintypes.HWND),
                ('uID', wintypes.UINT),
                ('uFlags', wintypes.UINT),
                ('hIcon', wintypes.HICON),
            ]

        fake_win32 = types.SimpleNamespace(
            NOTIFYICONDATAW=NOTIFYICONDATAW, NIM_ADD=0, NIM_DELETE=2, NIF_ICON=2,
        )
        fake_util = types.SimpleNamespace(win32=fake_win32)
        fake_pystray = types.SimpleNamespace(_util=fake_util)
        user32, shell32 = Mock(), Mock()
        user32.GetShellWindow.return_value = 1
        user32.CreateWindowExW.return_value = hwnd
        user32.LoadIconW.return_value = icon
        shell32.Shell_NotifyIconW.return_value = add_result
        failure = subprocess.CalledProcessError(1, ['verify_tray_windows.py'])
        self.launch.side_effect = failure
        self.shell.reset_mock()
        self.shell.side_effect = lambda name, **kw: {'user32.dll': user32, 'shell32.dll': shell32}[name]
        modules = {'pystray': fake_pystray, 'pystray._util': fake_util, 'pystray._util.win32': fake_win32}
        with patch.dict(sys.modules, modules), \
                patch.object(runtime.ctypes, 'set_last_error', create=True) as set_err, \
                patch.object(runtime.ctypes, 'get_last_error', return_value=last_error, create=True):
            try:
                runtime._tray(required)
            except Exception as caught:
                return caught, failure, fake_win32, user32, shell32, set_err
        self.fail('runtime._tray unexpectedly succeeded after smoke failure')

    def test_tray_failure_reports_shell_rejection_and_cleans_window(self):
        for required in (False, True):
            with self.subTest(required=required):
                caught, failure, win32, user32, shell32, set_err = self._run_tray_probe(
                    required, add_result=0, last_error=0x80004005,
                )
                self.assertIsInstance(caught, runtime.build.BuildError)
                self.assertIn('0x80004005', str(caught))
                self.assertIs(caught.__cause__, failure)
                self.assertEqual(self.shell.call_args_list, [
                    call('user32.dll', winmode=0x800),
                    call('user32.dll', winmode=0x800, use_last_error=True),
                    call('shell32.dll', winmode=0x800, use_last_error=True),
                ])
                user32.CreateWindowExW.assert_called_once_with(
                    0, 'STATIC', 'pwb-tray-probe', 0, 0, 0, 0, 0, None, None, None, None,
                )
                user32.LoadIconW.assert_called_once_with(None, 32512)
                set_err.assert_called_once_with(0)
                self.assertEqual(shell32.Shell_NotifyIconW.call_count, 1)
                code, ptr = shell32.Shell_NotifyIconW.call_args.args
                payload = ptr._obj
                self.assertEqual(code, win32.NIM_ADD)
                self.assertEqual(payload.cbSize, ctypes.sizeof(win32.NOTIFYICONDATAW))
                self.assertEqual((payload.hWnd, payload.uID, payload.uFlags, payload.hIcon),
                                 (101, 1, win32.NIF_ICON, 202))
                user32.DestroyWindow.assert_called_once_with(101)

    def test_tray_failure_when_shell_accepts_probe_keeps_smoke_error(self):
        for required in (False, True):
            with self.subTest(required=required):
                caught, failure, win32, user32, shell32, set_err = self._run_tray_probe(required, add_result=1)
                self.assertIs(caught, failure)
                set_err.assert_called_once_with(0)
                self.assertEqual([c.args[0] for c in shell32.Shell_NotifyIconW.call_args_list],
                                 [win32.NIM_ADD, win32.NIM_DELETE])
                for c in shell32.Shell_NotifyIconW.call_args_list:
                    payload = c.args[1]._obj
                    self.assertEqual(payload.cbSize, ctypes.sizeof(win32.NOTIFYICONDATAW))
                    self.assertEqual((payload.hWnd, payload.uID, payload.uFlags, payload.hIcon),
                                     (101, 1, win32.NIF_ICON, 202))
                user32.DestroyWindow.assert_called_once_with(101)

    def test_tray_failure_probe_setup_errors_keep_smoke_error(self):
        caught, failure, _, user32, shell32, _ = self._run_tray_probe(False, hwnd=0)
        self.assertIs(caught, failure)
        shell32.Shell_NotifyIconW.assert_not_called()
        user32.DestroyWindow.assert_not_called()

        caught, failure, _, user32, shell32, _ = self._run_tray_probe(False, hwnd=101, icon=0)
        self.assertIs(caught, failure)
        shell32.Shell_NotifyIconW.assert_not_called()
        user32.DestroyWindow.assert_called_once_with(101)
