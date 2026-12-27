"""Loopback Desktop end to end, synthetic signed catalog and PE, inert OS boundary."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__ as entry
from proxy_workbench.desktop.updates import desktop_restart as restart
from proxy_workbench.desktop.updates import desktop_windows as win
from proxy_workbench.delivery import update_preflight as check
from tests.desktop.updates import test_installed182 as installed
from tests.delivery.test_sign_update import VERSION, pe


class Restart(unittest.TestCase):
    restart = installed.Installation.restart
    platform = 'win32'

    def setUp(self):
        case = self.case = installed.windows.Installer()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        self.new = pe() + b'new GUI'
        self.gui = hashlib.sha256(self.new).hexdigest()
        case.report[-2:] = [name.ljust(60) for name in case.report[-2:]]      # As Inno Setup writes them.
        case.report.append(('Proxy Workbench GUI SHA256 ' + self.gui).ljust(120))
        self.finish = case.shutdown()
        self.spawn = self.enterContext(patch.object(restart, '_spawn'))
        self.identity = self.enterContext(patch.object(restart, 'ordinary_user'))
        self.api = Mock()
        self.api.CreatePipe.return_value = (66, 77)
        self.api.WriteFile.side_effect = lambda handle, raw: (len(raw), 0)
        self.api.WaitForSingleObject.return_value = 0
        self.api.GetExitCodeProcess.return_value = 0
        self.api.DuplicateHandle.side_effect = lambda parent, h, *args: h
        self.enterContext(patch.dict(sys.modules, _winapi=self.api))
        self.kernel = Mock()
        self.kernel.CreateEventW.return_value = 88
        self.kernel.GetFileType.return_value = 3
        ctypes_module = restart.c

        class _RestartCtypes:
            def __init__(self, kernel):
                self.WinDLL = Mock(return_value=kernel)

            def __getattr__(self, name):
                return getattr(ctypes_module, name)

        self.enterContext(patch.object(restart, 'c', _RestartCtypes(self.kernel)))
        case.launch.side_effect = lambda package, *, watch: watch(99) or True
        self.enterContext(patch.object(restart, '_launcher', return_value=123))
        self.enterContext(patch.object(restart, 'desktop', case.desktop))
        self.enterContext(patch.object(restart, 'sys', win.sys))

    def install(self):
        case = self.case
        self.assertEqual(self.finish(), 0, case.prompt.call_args_list)
        self.assertEqual(self.finish(), 1)
        self.copy = case.point().with_suffix('') / case.host.name
        self.spawn.assert_called_once_with(self.copy, '--windows-update-watch', PWB_UPDATE_PIPE='66')
        self.spawn.reset_mock()
        _, raw = self.api.WriteFile.call_args.args
        self.assertNotIn(case.password, raw.decode())
        self.assertNotIn(str(case.home), raw.decode())
        self.assertEqual(json.loads(raw)['gui'], self.gui)
        self.api.ReadFile.return_value = raw, 0
        self.enterContext(patch.object(restart, '_image', side_effect=[self.copy, case.host, case.package]))
        win.sys.executable = str(self.copy)
        case.report.append(installed.windows.native.CERT)

        def wait(handle, timeout):
            self.assertEqual((handle, timeout), (99, 0xffffffff))
            self.assertFalse(case.held)
            self.kernel.SetEvent.assert_called_once()
            case.host.write_bytes(self.new)
            return 0

        self.api.WaitForSingleObject.side_effect = wait

    def watch(self):
        with patch.object(entry, 'sys', platform='win32', frozen=True), \
                patch.dict(os.environ, PWB_UPDATE_PIPE='66'):
            result = entry.main(['--windows-update-watch'])
            self.assertEqual(entry.main(['--windows-update-watch']), 2)
            return result

    def test_exact_installed_app_and_verified_next_start(self):
        import ctypes

        self.assertIsNot(getattr(ctypes, 'WinDLL', None), restart.c.WinDLL)
        case = self.case
        self.install()

        workspace = restart.install.transfer._stopped_source_guard
        held = []

        @contextmanager
        def track(data):
            with workspace(data) as lock:
                held.append(True)
                try:
                    yield lock
                finally:
                    held.pop()

        def started(path, *args):
            self.assertFalse(held)
            self.assertTrue({path, case.package, case.point(), self.copy} <= case.held)

        self.enterContext(patch.object(restart.install.transfer, '_stopped_source_guard', track))
        self.spawn.side_effect = started
        self.assertEqual(self.watch(), 0, case.prompt.call_args_list)
        self.assertTrue(case.prompt.call_args.kwargs['confirm'])
        for value in (VERSION, self.gui, str(case.host), case.report[0].lower()):
            self.assertIn(value, case.prompt.call_args.args[0])
        self.spawn.assert_called_once_with(case.host, '--data', str(case.home))
        self.assertEqual(case.commands[-2], [str(case.tool), 'verify', '/pa', str(case.host)])
        self.assertEqual(case.run.call_args.kwargs['env']['PWB_INSTALLED'], str(case.host))
        win.sys.executable = str(case.host)
        case.report = case.report[:1]
        self.restart(VERSION, 'installed')

    def test_cancel_final_prompt(self):
        self.install()
        self.case.prompt.return_value = False
        self.assertEqual(self.watch(), 0)
        self.assertTrue(self.case.prompt.call_args.kwargs['confirm'])
        self.spawn.assert_not_called()

    def test_setup_cancel_or_error(self):
        self.install()
        self.api.GetExitCodeProcess.return_value = 2
        self.assertEqual(self.watch(), 1)
        self.assertIn('windows_setup_cancelled_or_failed', self.case.prompt.call_args.args[0])
        self.spawn.assert_not_called()

    def test_wrong_version(self):
        self.install()
        self.case.report[4] = '9.9.9'
        self.assertEqual(self.watch(), 1)
        self.assertIn('windows_product_mismatch', self.case.prompt.call_args.args[0])
        self.spawn.assert_not_called()

    def test_other_signed_gui(self):
        self.install()
        self.new += b'another build'
        self.assertEqual(self.watch(), 1)
        self.assertIn('artifact_mismatch', self.case.prompt.call_args.args[0])
        self.spawn.assert_not_called()

    def test_signing_identity(self):
        self.install()
        self.case.report[-1] = 'CA' * 32
        self.assertEqual(self.watch(), 1)
        self.assertIn('windows_signature_failed', self.case.prompt.call_args.args[0])
        self.spawn.assert_not_called()

    def test_recovery_damage(self):
        self.install()
        self.case.point().write_bytes(b'damaged')
        self.assertEqual(self.watch(), 1)
        self.assertIn('recovery_changed', self.case.prompt.call_args.args[0])
        self.spawn.assert_not_called()

    def test_elevation(self):
        self.identity.side_effect = check.Refusal('ordinary_user_required')
        self.assertEqual(self.finish(), 1)
        self.case.launch.assert_not_called()
        self.spawn.assert_not_called()

    def test_unrelated_parent(self):
        self.install()
        self.case.host.write_bytes(pe() + b'unrelated parent')
        self.assertEqual(self.watch(), 1)
        self.api.ReadFile.assert_not_called()
        self.spawn.assert_not_called()

    def test_launch_error(self):
        self.install()
        self.spawn.side_effect = OSError('private operating system detail')
        self.assertEqual(self.watch(), 1)
        self.spawn.assert_called_once()
        self.assertNotIn('private operating system detail', self.case.prompt.call_args.args[0])


class InstallerContract(unittest.TestCase):
    def test_only_watched_setup_gets_the_visible_handoff_switch(self):
        library = Mock()
        library.CoInitializeEx.return_value = 0
        system = PureWindowsPath(r'C:\Windows\System32')
        package = PureWindowsPath(r'C:\Data\updates\setup.exe')

        def execute(ptr):
            request = ptr._obj
            self.assertEqual((request.lpVerb, request.lpParameters, request.nShow), ('open', '/PWBUPDATE=1', 1))
            self.assertEqual(request.lpFile, str(package))
            request.hProcess = 123
            return True

        seen = []
        library.ShellExecuteExW.side_effect = execute
        with patch.object(restart.c, 'WinDLL', create=True, return_value=library), \
                patch.object(win.vpn_local_routes, '_windows_directory', return_value=system):
            self.assertTrue(restart.install._launch(package, watch=seen.append))
        self.assertEqual(seen, [123])
        library.CloseHandle.assert_called_once()

    def test_inno_binds_the_payload_and_leaves_restart_to_desktop(self):
        script = (Path(__file__).resolve().parents[3] / 'packaging/windows-installer.iss').read_text()
        self.assertIn('VersionInfoDescription=Proxy Workbench GUI SHA256 {#GetSHA256OfFile(', script)
        self.assertIn('VersionInfoProductTextVersion={#ProductVersion}', script)
        self.assertIn('RestartApplications=no', script)
        self.assertIn('postinstall skipifsilent; Check: OrdinaryInstall', script)
        self.assertNotRegex(script.split('[Code]', 1)[1], r'(?m)^\s*;')
        self.assertIn("ExpandConstant('{param:PWBUPDATE|0}') <> '1'", script)
