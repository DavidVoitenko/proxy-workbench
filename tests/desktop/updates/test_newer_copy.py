"""The new version lies beside the old one: the start at login and the running copy. Everything in a temporary folder."""
import contextlib
import io
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import autostart, host as desktop
from proxy_workbench.desktop.updates import newer_copy
from tests.desktop.test_windows_login195 import RunKey

OLD, NEW = '4.7.0', '4.8.0'


class Folder(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp' if os.name == 'posix' else None))).resolve()
        self.home = self.root / 'home'
        self.home.mkdir()
        self.data = self.root / 'Мои данные'
        self.enterContext(patch.dict(os.environ, {'HOME': str(self.home), 'USERPROFILE': str(self.home), desktop.DATA_ENV: str(self.data)}))
        for name in ('XDG_CONFIG_HOME', 'APPIMAGE', desktop.CACHE_ENV, desktop.LOGS_ENV, desktop.PORTABLE_ENV):
            os.environ.pop(name, None)
        self.enterContext(patch.object(desktop, 'frozen', return_value=True))
        self.layout = desktop.resolve_layout()

    def platform(self, name):
        self.runtime = SimpleNamespace(platform=name, frozen=True, argv=[], executable='', stderr=io.StringIO())
        self.enterContext(patch.object(desktop, 'sys', self.runtime))

    def forget_the_number(self):
        """Up to 4.7.0 nobody wrote down which version had made the entry."""
        saved = desktop.read_preferences(self.layout)['autostart']
        saved.pop('version', None)
        desktop.update_preferences(self.layout, autostart=saved)

    def follow(self, version=NEW):
        return newer_copy.follow_login(self.data, version=version)


@unittest.skipUnless(os.name == 'posix', 'desktop entries')
class AppImage(Folder):
    def setUp(self):
        super().setUp()
        self.platform('linux')
        self.path = self.home / '.config/autostart/proxy-workbench.desktop'

    def image(self, version):
        file = self.root / f'proxy-workbench-{version}-linux-x86_64.AppImage'
        file.touch()
        os.environ['APPIMAGE'] = str(file)
        return file

    def test_the_login_follows_to_a_newer_file_and_keeps_the_choice_of_the_rotating_proxy(self):
        old = self.image(OLD)
        self.assertTrue(desktop.enable_autostart(self.layout, gateway=True).enabled)
        self.forget_the_number()
        new = self.image(NEW)
        self.assertFalse(desktop.autostart_status(self.layout).supported)       # What the person saw until now.
        self.assertTrue(self.follow())
        self.assertIn(str(new), self.path.read_text('utf-8'))
        self.assertNotIn(str(old), self.path.read_text('utf-8'))
        saved = desktop.read_preferences(self.layout)['autostart']
        self.assertEqual((saved['enabled'], saved['gateway'], saved['command'][0]), (True, True, str(new)))
        self.assertTrue(desktop.autostart_status(self.layout).enabled)
        self.assertFalse(self.follow())

    def test_it_also_follows_when_the_old_file_was_deleted_even_back_to_an_older_version(self):
        self.image(NEW)
        desktop.enable_autostart(self.layout)
        Path(os.environ['APPIMAGE']).unlink()
        old = self.image(OLD)
        self.assertTrue(self.follow(OLD))
        self.assertIn(str(old), self.path.read_text('utf-8'))

    def test_an_older_copy_that_is_only_opened_takes_nothing(self):
        new = self.image(NEW)
        with patch.object(autostart, 'PRODUCT_VERSION', NEW):
            desktop.enable_autostart(self.layout)
        before = self.path.read_bytes()
        self.image(OLD)
        self.assertFalse(self.follow(OLD))
        self.image('4.8.0-copy')
        self.assertFalse(self.follow(NEW))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn(str(new), before.decode('utf-8'))

    def test_what_somebody_has_changed_or_switched_off_stays(self):
        self.image(OLD)
        desktop.enable_autostart(self.layout)
        self.forget_the_number()
        text = self.path.read_text('utf-8')
        self.image(NEW)
        for changed in (text.replace('--background', '--background --lan'), text + 'Hidden=true\n',
                        text.replace('enabled=true', 'enabled=false')):
            self.path.write_text(changed, 'utf-8')
            self.assertFalse(self.follow())
            self.assertEqual(self.path.read_text('utf-8'), changed)
        self.path.unlink()
        self.assertFalse(self.follow())
        self.assertFalse(self.path.exists())

    def test_whoever_has_no_start_at_login_gets_none(self):
        self.image(NEW)
        self.assertFalse(self.follow())
        desktop.enable_autostart(self.layout)
        desktop.disable_autostart(self.layout)
        self.image('4.9.0')
        self.assertFalse(self.follow('4.9.0'))
        self.assertFalse(self.path.exists())

    def test_a_failure_leaves_the_old_entry(self):
        self.image(OLD)
        desktop.enable_autostart(self.layout)
        self.forget_the_number()
        before = self.path.read_bytes()
        self.image(NEW)
        with patch.object(desktop, 'enable_autostart', side_effect=OSError(28, 'full')), self.assertRaises(OSError):
            self.follow()
        self.assertEqual(self.path.read_bytes(), before)

    def test_a_disk_that_is_not_connected_now_proves_nothing(self):
        self.assertFalse(newer_copy._gone('/media/me/stick/proxy-workbench.AppImage'))
        self.assertFalse(newer_copy._gone('/mnt/disk/proxy-workbench.AppImage'))
        self.assertTrue(newer_copy._gone(str(self.root / 'nothing.AppImage')))


class Windows(Folder):
    def setUp(self):
        super().setUp()
        self.platform('win32')
        self.reg = RunKey()
        self.enterContext(patch.dict(sys.modules, winreg=self.reg))

    def copy(self, folder, *, installed=False):
        place = self.root / folder
        place.mkdir(exist_ok=True)
        for name in ('proxy-workbench-gui.exe', 'proxy-workbench-cli.exe', *(['unins000.exe'] if installed else [])):
            (place / name).touch()
        self.runtime.executable = str(place / 'proxy-workbench-gui.exe')
        return place

    def line(self, place):
        return subprocess.list2cmdline([str(place / 'proxy-workbench-gui.exe'), '--background', '--data', str(self.data)])

    def test_the_login_follows_to_a_newer_zip(self):
        self.copy('Proxy Workbench 4.7.0')
        desktop.enable_autostart(self.layout, gateway=True, tray_enabled=True)
        self.forget_the_number()
        new = self.copy('Proxy Workbench 4.8.0')
        self.assertTrue(self.follow())
        self.assertEqual(self.reg.value, (self.line(new), self.reg.REG_SZ))
        prefs = desktop.read_preferences(self.layout)
        self.assertEqual((prefs['autostart']['gateway'], prefs['autostart']['version']), (True, autostart.PRODUCT_VERSION))
        self.assertTrue(desktop.autostart_status(self.layout).enabled)

    def test_a_zip_that_somebody_tries_does_not_take_the_place_of_the_installed_program(self):
        self.copy('Programs', installed=True)
        desktop.enable_autostart(self.layout)
        self.forget_the_number()
        before = self.reg.value
        self.copy('Downloads')
        self.assertFalse(self.follow())
        self.assertEqual(self.reg.value, before)

    def test_off_in_the_task_manager_stays_off(self):
        self.copy('one')
        desktop.enable_autostart(self.layout)
        self.forget_the_number()
        self.reg.approved = bytes([3]) + bytes(11)
        before = self.reg.value
        self.copy('two')
        self.assertFalse(self.follow())
        self.assertEqual((self.reg.value, self.reg.approved), (before, bytes([3]) + bytes(11)))

    def test_an_entry_of_a_deleted_folder_can_be_turned_on_and_off_again(self):
        """It said that another installation owns the login item, and only the registry editor helped."""
        old = self.copy('old one')
        desktop.enable_autostart(self.layout)
        for file in old.iterdir():
            file.unlink()
        self.copy('new one')
        status = desktop.autostart_status(self.layout)
        self.assertEqual((status.supported, status.enabled), (True, False))
        self.assertTrue(desktop.enable_autostart(self.layout).enabled)
        desktop.disable_autostart(self.layout)
        self.assertIsNone(self.reg.value)
        for line in (r'Z:\no such disk\other.exe --background', f'"{self.root}/gone/other.exe" --background',
                     f'"{self.root}/gone/proxy-workbench-gui.exe" --lan'):
            self.reg.value = (line, self.reg.REG_SZ)
            self.assertFalse(desktop.autostart_status(self.layout).supported, line)


@unittest.skipUnless(os.name == 'posix', 'LaunchAgent files')
class Mac(Folder):
    def setUp(self):
        super().setUp()
        self.platform('darwin')
        self.path = self.home / 'Library/LaunchAgents/com.proxy-workbench.desktop.plist'

    def app(self, folder):
        program = self.home / folder / 'Proxy Workbench.app/Contents/MacOS/Proxy Workbench'
        program.parent.mkdir(parents=True, exist_ok=True)
        program.touch()
        self.runtime.executable = str(program)
        return program

    def test_the_login_follows_to_the_applications_folder(self):
        self.app('Downloads')
        self.assertTrue(desktop.enable_autostart(self.layout).enabled)
        self.forget_the_number()
        new = self.app('Applications')
        self.assertTrue(self.follow())
        self.assertEqual(plistlib.loads(self.path.read_bytes())['ProgramArguments'][0], str(new))
        self.assertTrue(desktop.autostart_status(self.layout).enabled)

    def test_the_menu_understands_what_the_page_has_switched_on(self):
        """The page sets the folder in the environment, so its entry names it. The menu knew only the usual folder."""
        self.app('Applications')
        desktop.enable_autostart(self.layout)
        usual = desktop.Layout(self.data, self.data, self.data, 'per-user', self.data, '')
        self.assertTrue(desktop.autostart_status(usual).enabled)
        self.assertFalse(desktop.disable_autostart(usual).enabled)
        other = desktop.Layout(self.root / 'x', self.data, self.data, 'per-user', self.data, '')
        desktop.enable_autostart(self.layout)
        self.assertFalse(desktop.autostart_status(other).supported)


class OlderCopyIsRunning(Folder):
    def setUp(self):
        super().setUp()
        self.platform('linux')
        desktop.ensure_layout(self.layout)
        self.first = desktop.InstanceLock(self.layout)
        self.assertTrue(self.first.acquire())
        self.addCleanup(self.first.release)
        self.enterContext(patch.object(desktop, 'START_WAIT_S', .1))
        self.enterContext(patch.object(desktop, 'ControlServer'))
        desktop.ControlServer.return_value.start.return_value = 'test'

    def running(self, version):
        self.first.publish(desktop.Instance(os.getpid(), 'test', 'token', url='http://127.0.0.1:1/', version=version))

    def second(self, *argv):
        host = desktop.DesktopHost(self.layout, list(argv))
        host.open_interface = Mock()
        self.addCleanup(host.lock.release)
        return host

    def asked(self, host, answer=None):
        def send(control, token, request, **_):
            if request['action'] == 'quit' and answer is None:
                self.first.release()
                return dict(ok=True, bye=True)
            return answer or dict(ok=True)
        with patch.object(desktop, 'control_request', side_effect=send) as sent, contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(host.claim())
            return host.forward(), [call.args[2]['action'] for call in sent.call_args_list], sent

    def test_it_ends_and_the_newer_one_takes_its_place(self):
        self.running('4.3.0')
        result, actions, sent = self.asked(self.second())
        self.assertEqual((result, actions), (-1, ['quit']))
        self.assertEqual(sent.call_args.args[2]['reason'], newer_copy.REASON)
        self.assertEqual(desktop.read_instance(self.layout).version, newer_copy.PRODUCT_VERSION)

    def test_the_same_or_a_newer_one_only_shows_its_page(self):
        for version in (newer_copy.PRODUCT_VERSION, '99.0.0', ''):
            self.running(version)
            self.assertEqual(self.asked(self.second())[:2], (0, ['activate']), version)

    def test_a_start_at_login_ends_nobody(self):
        self.running('4.3.0')
        self.assertEqual(self.asked(self.second('--background'))[:2], (0, ['activate']))

    def test_one_that_answers_too_late_has_still_been_asked(self):
        """A busy computer: the old copy ends, and its answer does not come within five seconds."""
        self.running('4.3.0')

        def send(control, token, request, **_):
            self.first.release()
            return dict(ok=False, error='TimeoutError: timed out')
        host = self.second()
        with patch.object(desktop, 'control_request', side_effect=send), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(host.claim())
            self.assertEqual(host.forward(), -1)
        host.lock.release()
        self.assertTrue(self.first.acquire())
        self.running('4.3.0')
        with patch.object(desktop, 'control_request', side_effect=send), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(desktop.main(['--data', str(self.data), '--quit']), 0)      # So does the setup of Windows.

    def test_one_that_does_not_answer_keeps_its_place(self):
        self.running('4.3.0')
        result, actions, _ = self.asked(self.second(), dict(ok=False, error='closing'))
        self.assertEqual(actions[0], 'quit')
        self.assertGreaterEqual(result, 0)


if __name__ == '__main__':
    unittest.main()
