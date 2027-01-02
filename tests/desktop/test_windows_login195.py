"""Desktop login with an in-memory HKCU and a temporary profile only."""
import contextlib
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as launcher
from proxy_workbench.desktop import host as desktop, platform_tray, tray_settings
from proxy_workbench.unblock.service import undo
from proxy_workbench.web import app as gui


class RunKey:
    HKEY_CURRENT_USER = object()
    KEY_QUERY_VALUE, KEY_SET_VALUE = 1, 2
    REG_SZ, REG_EXPAND_SZ, REG_BINARY = 1, 2, 3
    APPROVED = 16
    APPROVED_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'

    def __init__(self):
        self.value = self.approved = None       # Our entry, and the switch of Task Manager for it.
        self.writes = []

    def OpenKey(self, root, name, reserved, access):
        assert root is self.HKEY_CURRENT_USER
        if name == self.APPROVED_KEY:
            if self.approved is None:
                raise FileNotFoundError
            return contextlib.nullcontext(access | self.APPROVED)
        if name.startswith('Software\\Classes\\') and access == self.KEY_QUERY_VALUE:     # Who opens links of servers: nobody here.
            raise FileNotFoundError
        assert name == r'Software\Microsoft\Windows\CurrentVersion\Run'
        return contextlib.nullcontext(access)

    def CreateKeyEx(self, root, name, reserved, access):
        if name == self.APPROVED_KEY:
            return contextlib.nullcontext(access | self.APPROVED)
        return self.OpenKey(root, name, reserved, access)

    def QueryValueEx(self, key, name):
        assert key & self.KEY_QUERY_VALUE and name == 'ProxyWorkbench'
        if key & self.APPROVED:
            return self.approved, self.REG_BINARY
        if self.value is None:
            raise FileNotFoundError
        return self.value

    def SetValueEx(self, key, name, reserved, kind, value):
        assert key & self.KEY_SET_VALUE and name == 'ProxyWorkbench'
        if key & self.APPROVED:
            assert kind == self.REG_BINARY
            self.approved = value
            return
        self.value = (value, kind)
        self.writes.append(self.value)

    def DeleteValue(self, key, name):
        assert key & self.KEY_SET_VALUE and name == 'ProxyWorkbench'
        if key & self.APPROVED:
            self.approved = None
            return
        self.value = None
        self.writes.append(None)


class WindowsLogin(unittest.TestCase):
    def setUp(self):
        # Keep the entire Run line short even on a host with a long TMPDIR.
        tmp = tempfile.TemporaryDirectory(dir='/tmp' if os.name == 'posix' else None)
        self.root = Path(self.enterContext(tmp)).resolve()
        self.reg = RunKey()
        self.enterContext(patch.dict(sys.modules, winreg=self.reg))
        self.runtime = SimpleNamespace(platform='win32', frozen=False, argv=[], stderr=io.StringIO())
        self.enterContext(patch.object(desktop, 'sys', self.runtime))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.script = self.root / 'Код 入口' / 'desktop.py'
        self.enterContext(patch.object(desktop, 'LOGIN_SCRIPT', str(self.script)))
        self.program = self.root / 'My Python' / 'python.exe'
        self.windowed = self.program.with_name('pythonw.exe')
        self.program.parent.mkdir()
        self.program.touch()
        self.windowed.touch()
        self.runtime.executable = str(self.program)
        self.data = self.root / 'Профиль A & B 🐾'
        self.layout = desktop.resolve_layout({desktop.DATA_ENV: str(self.data)})
        self.path = desktop.preferences_path(self.layout)
        self.enterContext(patch.dict(os.environ, {desktop.DATA_ENV: str(self.root / 'other')}))
        for key in (desktop.CACHE_ENV, desktop.LOGS_ENV, desktop.PORTABLE_ENV):
            os.environ.pop(key, None)

    def test_explicit_choice_then_quiet_source_login_and_foreground_reopen(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            for args in ([], ['yes'], ['on', 'off']):
                self.assertEqual(desktop.main(['--data', str(self.data), '--autostart', *args]), 2)
            self.assertFalse(self.reg.writes)
            self.assertEqual(desktop.main(['--data', str(self.data), '--autostart', 'on']), 0)
        expected = [str(self.windowed), str(self.script), '--background', '--data', str(self.data)]
        self.assertEqual(json.loads(output.getvalue().encode('ascii'))['command'], expected)
        self.assertEqual(self.reg.value, (subprocess.list2cmdline(expected), self.reg.REG_SZ))
        self.runtime.executable = str(self.windowed)
        self.assertEqual(desktop.read_preferences(self.layout)['autostart']['command'], expected)
        with patch.object(desktop, 'ControlServer'), patch.object(desktop.DesktopHost, 'start_platform'), \
                patch.object(desktop.DesktopHost, 'announce_migration'), patch.object(gui, 'main', return_value=0) as run:
            desktop.ControlServer.return_value.start.return_value = 'test'
            self.assertEqual(desktop.main(expected[2:]), 0)
            run.assert_called_once_with(['--data', str(self.data), '--no-browser', '--no-api', '--no-gateway'])

        first = desktop.InstanceLock(self.layout)
        self.assertTrue(first.acquire())
        try:
            self.assertIsNotNone(first.publish(desktop.Instance(123, 'test', 'token')))
            with patch.object(desktop, 'control_request', return_value=dict(ok=True)) as send, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(desktop.main(expected[2:]), 0)
                self.assertIs(send.call_args.args[2]['open_browser'], False)
                self.assertEqual(desktop.main(['--data', str(self.data)]), 0)
                self.assertIs(send.call_args.args[2]['open_browser'], True)
        finally:
            first.release()
        self.assertIsNone(desktop.read_instance(self.layout))

    def test_installed_cli_and_gui_share_login_and_local_gateway_consent(self):
        self.runtime.frozen = True
        cli = self.root / 'proxy-workbench-cli.exe'
        app = self.root / 'proxy-workbench-gui.exe'
        cli.touch()
        app.touch()
        self.runtime.executable = str(cli)
        status = desktop.enable_autostart(self.layout, gateway=True, tray_enabled=True)
        self.assertEqual(status.command, (str(app), '--background', '--data', str(self.data)))
        self.assertEqual(launcher.resolve(status.command[1:])[0], 'desktop')
        self.runtime.executable = str(app)
        self.assertTrue(desktop.autostart_status(self.layout).enabled)
        host = desktop.DesktopHost(self.layout, ['--background'])
        self.assertEqual(host.gui_arguments(), ['--no-browser', '--no-api', '--gateway-host', '127.0.0.1'])
        self.assertTrue(host.platform_options.requested)
        self.assertEqual(len(self.reg.writes), 1)
        self.reg.value = ('someone else', self.reg.REG_SZ)
        self.assertIn('--no-gateway', host.gui_arguments())

    def test_an_entry_switched_off_in_task_manager_is_off_and_comes_back_with_the_choice_here(self):
        desktop.enable_autostart(self.layout)
        self.assertTrue(desktop.autostart_status(self.layout).enabled)
        self.reg.approved = bytes([2]) + bytes(11)                  # Seen by Windows and allowed.
        self.assertTrue(desktop.autostart_status(self.layout).enabled)
        self.reg.approved = bytes([3, 0, 0, 0]) + bytes(range(8))   # Off, and since when.
        status = desktop.autostart_status(self.layout)
        self.assertEqual((status.supported, status.enabled, status.refused), (True, False, True))
        service = SimpleNamespace(application=None, data=None)
        with patch.object(undo, '_layout', return_value=self.layout):
            self.assertEqual(undo._login_now(service), ('on', None))    # The removal still takes the entry out.
        writes = len(self.reg.writes)
        self.assertTrue(desktop.enable_autostart(self.layout).enabled)
        self.assertIsNone(self.reg.approved)
        self.assertEqual(len(self.reg.writes), writes)              # The entry itself was right all the time.
        self.reg.approved = bytes([3]) + bytes(11)
        self.assertFalse(desktop.disable_autostart(self.layout).enabled)
        self.assertIsNone(self.reg.value)
        self.assertIsNone(self.reg.approved)
        self.assertFalse(desktop.autostart_status(self.layout).refused)

    def test_task_manager_allow_failure_and_save_failure_roll_back_cleanly(self):
        desktop.enable_autostart(self.layout)
        disabled = bytes([3, 0, 0, 0]) + bytes(range(8))
        self.reg.approved = disabled
        desktop.update_preferences(self.layout, autostart=dict(enabled=False, platform='win32'))
        original_prefs = self.path.read_bytes()
        original_run = self.reg.value
        with patch.object(self.reg, 'DeleteValue', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                desktop.enable_autostart(self.layout)
        self.assertEqual(self.reg.approved, disabled)
        self.assertEqual(self.reg.value, original_run)
        self.assertEqual(self.path.read_bytes(), original_prefs)

        with patch.object(desktop, 'save_preferences', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                desktop.enable_autostart(self.layout)
        self.assertEqual(self.reg.approved, disabled)
        self.assertEqual(self.reg.value, original_run)
        self.assertEqual(self.path.read_bytes(), original_prefs)

    def test_foreign_command_type_profile_or_late_replacement_is_preserved(self):
        line = subprocess.list2cmdline(desktop.autostart_command(layout=self.layout))
        for item in ((line, self.reg.REG_EXPAND_SZ), (line + ' --lan', self.reg.REG_SZ),
                     (line.replace('Профиль', 'Other'), self.reg.REG_SZ)):
            self.reg.value = item
            self.assertFalse(desktop.autostart_status(self.layout).supported)
            for enabled in (True, False):
                with self.assertRaises(desktop.DesktopError):
                    desktop.set_autostart(self.layout, enabled)
            self.assertEqual(self.reg.value, item)
        self.reg.value = None
        with patch.object(self.reg, 'CreateKeyEx', side_effect=self.take_over):
            with self.assertRaises(desktop.DesktopError):
                desktop.enable_autostart(self.layout)
        self.assertFalse(self.reg.writes)
        self.assertFalse(self.path.exists())

    def take_over(self, *args):
        self.reg.value = ('other', self.reg.REG_SZ)
        return self.reg.OpenKey(*args)

    def test_portable_and_denied_registry_leave_the_profile_untouched(self):
        host = desktop.DesktopHost(self.layout)
        self.assertFalse(host.handle({'action': 'autostart', 'enabled': 'false'})['ok'])
        portable = replace(self.layout, mode='portable')
        with patch.object(self.reg, 'OpenKey', side_effect=AssertionError):
            self.assertFalse(desktop.autostart_status(portable).supported)
            with self.assertRaises(desktop.DesktopError):
                desktop.enable_autostart(portable)
        with patch.object(self.reg, 'SetValueEx', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                desktop.enable_autostart(self.layout)
        self.assertFalse(self.path.exists())
        self.assertFalse(self.reg.writes)

    def _tray_app(self):
        os.environ.pop(platform_tray.TRAY_ENV, None)
        self.tray = self.enterContext(patch.object(platform_tray, 'PlatformTray')).return_value
        self.tray.status.return_value = dict(running=True)
        host = desktop.DesktopHost(self.layout)
        host.app = SimpleNamespace(data=self.data, _desktop_host=host)
        return host.app

    def test_help_apply_saves_login_and_tray_once_then_syncs_the_tray(self):
        desktop.update_preferences(self.layout, platform_tray={'icon': 'saved.ico'})
        app = self._tray_app()
        for enabled in (True, False):
            with self.subTest(enabled=enabled), patch.object(
                    desktop, 'save_preferences', wraps=desktop.save_preferences) as save:
                result = tray_settings.handler(app, dict(action='save', confirmed=True, enabled=enabled,
                                                         autostart=enabled, gateway=enabled))
                self.assertTrue(result['ok'])
                save.assert_called_once()
                self.assertIs(self.reg.value is not None, enabled)
                for field in ('enabled', 'autostart', 'gateway'):
                    self.assertIs(result[field], enabled)
                prefs = desktop.read_preferences(self.layout)
                self.assertIs(prefs['autostart']['enabled'], enabled)
                self.assertIs(prefs['autostart']['gateway'], enabled)
                self.assertIs(prefs['platform_tray']['enabled'], enabled)
                self.assertEqual(prefs['platform_tray']['icon'], 'saved.ico')
                self.assertIs(app._desktop_host.tray, self.tray if enabled else None)
        self.tray.start.assert_called_once_with()
        self.tray.stop.assert_called_once_with()

    def test_help_apply_failure_restores_run_and_preserves_both_choices(self):
        # Opposite settings ensure Apply forwards the tray choice independently of login.
        desktop.update_preferences(self.layout, platform_tray={'enabled': True})
        app = self._tray_app()
        command = subprocess.list2cmdline(desktop.autostart_command(layout=self.layout))
        login = (command, self.reg.REG_SZ)
        for enabled in (True, False):
            if not enabled:
                desktop.enable_autostart(self.layout, gateway=True, tray_enabled=False)
            with self.subTest(enabled=enabled):
                previous = self.reg.value
                original = self.path.read_bytes()
                self.reg.writes.clear()
                with patch.object(desktop, 'save_preferences', side_effect=PermissionError) as save:
                    result = tray_settings.handler(app, dict(action='save', confirmed=True, enabled=not enabled,
                                                             autostart=enabled, gateway=False))
                self.assertEqual(result, dict(ok=False, code='save_failed'))
                save.assert_called_once()
                self.assertIs(save.call_args.args[1]['platform_tray']['enabled'], not enabled)
                self.assertEqual(self.reg.writes, [login if enabled else None, previous])
                self.assertEqual(self.reg.value, previous)
                self.assertEqual(self.path.read_bytes(), original)
                status = tray_settings.handler(app, dict(action='status'))
                self.assertIs(status['autostart'], not enabled)
                self.assertIs(status['gateway'], not enabled)
                self.assertIs(status['enabled'], enabled)
        self.tray.start.assert_not_called()
        self.tray.stop.assert_not_called()

    def test_failed_preferences_write_restores_exact_legacy_value_or_absence(self):
        desktop.update_preferences(self.layout, custom={'preserve': True}, platform_tray={'icon': 'saved.ico'})
        original = self.path.read_bytes()
        tail = ['--background', '--data', str(self.data)]
        old = (subprocess.list2cmdline([str(self.program), str(self.script), *tail]), self.reg.REG_SZ)
        for enabled, previous in ((True, None), (True, old), (False, old)):
            self.reg.value = previous
            with patch.object(os, 'replace', side_effect=PermissionError), self.assertRaises(PermissionError):
                desktop.set_autostart(self.layout, enabled, tray_enabled=True)
            self.assertEqual(self.path.read_bytes(), original)
            self.assertEqual(self.reg.value, previous)
        desktop.enable_autostart(self.layout, tray_enabled=True)
        self.assertEqual(desktop.read_preferences(self.layout)['platform_tray']['icon'], 'saved.ico')
        desktop.disable_autostart(self.layout, tray_enabled=False)
        self.assertFalse(desktop.read_preferences(self.layout)['platform_tray']['enabled'])
        self.assertIsNone(self.reg.value)

    def test_failed_save_does_not_restore_over_an_external_edit(self):
        def replace(*_):
            self.reg.value = ('other', self.reg.REG_SZ)
            raise PermissionError
        with patch.object(os, 'replace', side_effect=replace), self.assertRaises(PermissionError):
            desktop.enable_autostart(self.layout)
        self.assertEqual(self.reg.value, ('other', self.reg.REG_SZ))
        self.assertFalse(self.path.exists())

    def test_failed_rollback_is_reported_and_status_reflects_run(self):
        with patch.object(desktop, 'save_preferences', side_effect=PermissionError), \
                patch.object(self.reg, 'DeleteValue', side_effect=PermissionError), \
                self.assertRaises(desktop.DesktopError):
            desktop.enable_autostart(self.layout, gateway=True)
        self.assertTrue(desktop.autostart_status(self.layout).enabled)
        self.assertFalse(self.path.exists())
        self.assertIn('--no-gateway', desktop.DesktopHost(self.layout, ['--background']).gui_arguments())

    def test_gateway_only_save_leaves_run_alone_even_on_failure(self):
        desktop.enable_autostart(self.layout)
        original = self.path.read_bytes()
        with patch.object(os, 'replace', side_effect=PermissionError), self.assertRaises(PermissionError):
            desktop.enable_autostart(self.layout, gateway=True, tray_enabled=True)
        self.assertEqual(self.path.read_bytes(), original)
        desktop.enable_autostart(self.layout, gateway=True, tray_enabled=True)
        self.assertTrue(desktop.read_preferences(self.layout)['autostart']['gateway'])
        self.assertEqual(len(self.reg.writes), 1)

    def test_utf16_limit_and_invalid_preferences_fail_before_mutation(self):
        line = subprocess.list2cmdline(desktop.autostart_command(layout=self.layout))
        extra = '🐾' * ((260 - len(line)) // 2 + 1)
        with patch.object(desktop, 'LOGIN_SCRIPT', str(self.script) + extra):
            with self.assertRaises(desktop.DesktopError):
                desktop.enable_autostart(self.layout)
        self.data.mkdir()
        self.path.write_bytes(b'{')
        with self.assertRaises(desktop.DesktopError):
            desktop.enable_autostart(self.layout)
        self.assertEqual(self.path.read_bytes(), b'{')
        self.assertFalse(self.reg.writes)

    @unittest.skipUnless(os.name == 'nt', 'Windows process command-line parsing')
    def test_windows_runs_the_exact_generated_line_with_a_local_argv_probe(self):
        # The child only echoes argv. No application, login item or network.
        self.runtime.executable = sys.executable
        self.script.parent.mkdir()
        self.script.write_text('import sys, json, pathlib\n'
                               'pathlib.Path("args.json").write_text(json.dumps(sys.argv))\n', encoding='utf-8')
        desktop.enable_autostart(self.layout)
        subprocess.run(self.reg.value[0], cwd=self.root, timeout=20, check=True)
        self.assertEqual(json.loads((self.root / 'args.json').read_text()),
                         [str(self.script), '--background', '--data', str(self.data)])
