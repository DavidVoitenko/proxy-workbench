"""Contract of the native Windows job. Does not launch Windows binaries on this host."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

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
