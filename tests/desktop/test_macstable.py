"""Desktop on Mac with a private home folder. No launchctl or live settings."""
import os
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import self_install


@unittest.skipUnless(os.name == 'posix', 'LaunchAgent files')
class Login(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.layout = desktop.resolve_layout({desktop.DATA_ENV: str(self.home / 'Мои данные')})
        self.program = self.home / 'Applications/Proxy Workbench.app/Contents/MacOS/Proxy Workbench'
        self.args = {'platform': 'darwin', 'environ': {'HOME': str(self.home)}, 'executable': self.program}
        self.enterContext(patch.object(desktop, 'frozen', return_value=True))
        self.path = desktop.autostart_path(platform='darwin', environ=self.args['environ'])

    def status(self):
        return desktop.autostart_status(self.layout, **self.args)

    def toggle(self, on):
        return desktop.set_autostart(self.layout, on, **self.args)

    def test_explicit_enable_uses_current_profile_then_disable(self):
        self.assertFalse(self.status().enabled)
        self.assertFalse(self.path.exists())
        self.assertTrue(self.toggle(True).enabled)
        settings = plistlib.loads(self.path.read_bytes())
        self.assertEqual(settings['ProgramArguments'], [str(self.program), '--background', '--data', str(self.layout.data)])
        self.assertTrue(settings['RunAtLoad'])
        self.assertFalse(settings['KeepAlive'])
        self.assertFalse(self.toggle(False).enabled)
        self.assertFalse(self.path.exists())

    def test_previous_login_is_recognized_foreign_or_broken_item_survives(self):
        self.toggle(True)
        data = plistlib.loads(self.path.read_bytes())
        data['ProgramArguments'] = [str(self.program), '--background']
        self.path.write_bytes(plistlib.dumps(data))
        self.assertTrue(self.status().enabled)
        for raw in [plistlib.dumps(dict(data, ProgramArguments=['/some/other/app'])),
                    plistlib.dumps(dict(data, Label='other')), b'<plist>', b'x' * 65537]:
            self.path.write_bytes(raw)
            self.assertFalse(self.status().supported)
            for value in (True, False):
                with self.assertRaises(desktop.DesktopError):
                    self.toggle(value)
                self.assertEqual(self.path.read_bytes(), raw)

    def test_link_does_not_authorize_replacing_or_removing_a_file(self):
        self.path.parent.mkdir(parents=True)
        self.path.symlink_to(self.home / 'missing')
        self.assertFalse(self.status().supported)
        for value in (True, False):
            with self.assertRaises(desktop.DesktopError):
                self.toggle(value)
        self.assertTrue(self.path.is_symlink())

    def test_failed_preference_write_restores_both_directions(self):
        for enabled in (False, True):
            if enabled:
                self.toggle(True)
            with patch.object(desktop, 'save_preferences', side_effect=OSError), self.assertRaises(OSError):
                self.toggle(not enabled)
            self.assertEqual(self.path.exists(), enabled)

    def test_quarantined_login_is_not_reported_as_running_and_can_be_recreated(self):
        from proxy_workbench.desktop import macos_login
        self.toggle(True)
        with patch.object(macos_login, '_quarantined', return_value=True):
            status = self.status()
            self.assertTrue(status.supported)
            self.assertFalse(status.enabled)
            with self.assertRaises(desktop.DesktopError):
                self.toggle(True)
        self.assertTrue(self.toggle(True).enabled)
        self.toggle(False)
        self.assertFalse(self.path.exists())

    def test_translocated_copy_is_not_registered(self):
        for parent in (self.home / 'AppTranslocation/some', Path('/Volumes/Proxy Workbench')):
            self.args['executable'] = parent / 'Proxy Workbench.app/Contents/MacOS/Proxy Workbench'
            with self.assertRaises(desktop.DesktopError):
                self.toggle(True)
            self.assertFalse(self.path.exists())


class Update(unittest.TestCase):
    def test_update_uses_native_archive_even_under_rosetta(self):
        from proxy_workbench.vpn.wireguard import port_guard
        with patch.object(desktop, 'frozen', return_value=True), patch.object(desktop, 'macos_bundle',
                return_value=Path('/Applications/Proxy Workbench.app')), patch.object(self_install.sys, 'platform', 'darwin'), \
                patch.object(self_install.os, 'uname', create=True) as uname, patch.object(port_guard, 'mac_translation') as translated:
            uname.return_value.machine = 'x86_64'
            for answer, arch in [(True, 'arm64'), (False, 'x86_64')]:
                translated.return_value = answer
                self.assertEqual(self_install.detect().suffix, f'macos-{arch}.dmg')


class StatusItem(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.layout = desktop.Layout(self.home, self.home, self.home, 'test', self.home, '')
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))

    def test_idle_uses_events_and_only_an_authenticated_helper_can_wait(self):
        import json
        from unittest.mock import MagicMock

        from proxy_workbench.desktop import control
        host = desktop.DesktopHost(self.layout, platform='darwin')
        host.status = lambda: {'ok': True}
        for platform, correct in [('darwin', True), ('darwin', False), ('linux', True)]:
            server = control.ControlServer(self.layout, host.handle, platform=platform)
            client = MagicMock()
            request = {'action': 'hello', 'menu_bar': True, 'token': server.token if correct else ''}
            client.recv.side_effect = [json.dumps(request).encode() + b'\n', b'']
            server._session(client)
            waits = [item.args[0] for item in client.settimeout.call_args_list]
            self.assertEqual(None in waits, correct and platform == 'darwin')
            self.assertIsNone(getattr(server, '_menu_socket', None))
        source = desktop.TRAY_HELPER_SOURCE
        self.assertNotIn('repeats: true', source)
        self.assertIn('menuWillOpen', source)
        self.assertIn('makeFileSystemObjectSource', source)
        self.assertIn('makeProcessSource', source)

    @unittest.skipUnless(os.name == 'posix', 'Unix control channel')
    def test_idle_socket_and_blocking_listener_stop_together(self):
        import json
        import socket
        host = desktop.DesktopHost(self.layout, platform='darwin')
        host.status = lambda: {'ok': True}
        server = desktop.ControlServer(self.layout, host.handle, platform='darwin')
        self.assertTrue(server.start())
        try:
            with socket.socket(socket.AF_UNIX) as client:
                client.settimeout(4)
                client.connect(str(server.socket_path))
                request = {'action': 'hello', 'menu_bar': True, 'token': server.token}
                client.sendall(json.dumps(request).encode() + b'\n')
                with client.makefile('rb') as reply:
                    self.assertTrue(json.loads(reply.readline(1024))['menu_bar'])
                    self.assertIsNone(server._socket.gettimeout())
                    server.stop()
                    self.assertFalse(server._thread.is_alive())
                    self.assertEqual(reply.read(1), b'')
        finally:
            server.stop()

    def test_address_change_uses_one_sample_and_repeats_are_silent(self):
        from unittest.mock import Mock
        changed = Mock()
        observer = desktop.PlatformObserver(Mock(), Mock(), changed, platform='darwin', initial_network=())
        with patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.3',)):
            observer._platform_event('address', {})
            observer._platform_event('address', {})
        changed.assert_called_once_with(previous=(), current=('192.0.2.3',), source='address')

    def test_ready_report_from_an_old_process_is_ignored(self):
        from unittest.mock import Mock
        tray = desktop.Tray(self.layout, '', '')
        tray.process = Mock(pid=31)
        tray.process.poll.return_value = None
        tray.log_path.write_text('ready {"pid":30,"status_item":true}\nready {"pid":31,"status_item":true}\n')
        tray._await_ready(2)
        self.assertEqual(tray.ready['pid'], 31)

    def test_route_timer_stands_down_until_helper_exits(self):
        from unittest.mock import Mock
        observer = desktop.PlatformObserver(Mock(), Mock(), Mock(), platform='darwin')
        observer.menu_observing(True)
        with patch.object(observer, '_poll') as poll, patch.object(observer._condition, 'wait') as wait:
            def wake(timeout):
                if timeout is None:
                    observer.menu_observing(False)
                    return True
                self.assertEqual(timeout, observer.poll_s)
                return False
            wait.side_effect = wake
            poll.side_effect = observer._stop.set
            observer._loop()
            self.assertEqual(wait.call_count, 2)
            poll.assert_called_once_with()

    def test_missing_command_cannot_authorize_sending_a_signal_to_a_reused_pid(self):
        from proxy_workbench.desktop import tray
        with patch.object(tray.subprocess, 'run', side_effect=OSError), patch.object(tray.os, 'kill', side_effect=OSError) as kill:
            self.assertFalse(tray.stop_process(42))
            kill.assert_not_called()


@unittest.skipUnless(os.name == 'posix', 'DMG staging directory')
class DiskImage(unittest.TestCase):
    def test_help_is_available_before_first_launch(self):
        from tests.desktop.test_macos_release import build
        seen = []

        def run(command):
            if command[0] == 'hdiutil':
                folder = Path(command[command.index('-srcfolder') + 1])
                self.assertEqual(os.readlink(folder / 'Applications'), '/Applications')
                help_text = (folder / 'Open - Как открыть.txt').read_text('utf-8')
                for page in ('download-warnings.html', 'download-warnings.ru.html'):
                    self.assertIn(page, help_text)
                seen.append(True)

        with tempfile.TemporaryDirectory() as root, patch.object(build, 'run', run):
            build.make_dmg(Path(root) / 'Proxy Workbench.app', Path(root) / 'test.dmg')
        self.assertEqual(seen, [True])

    def test_incompatible_build_inputs_are_named_before_packaging(self):
        from tests.desktop.test_macos_release import build
        for name, hint in [('Python.framework/Versions/3.14/Python', 'python.org'),
                           ('playwright/driver/node', 'Playwright'), ('libssl.3.dylib', 'intel_cryptography.py')]:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as root:
                contents = Path(root) / 'Contents'
                binary = contents / 'Frameworks' / name
                binary.parent.mkdir(parents=True)
                binary.write_bytes(b'newer')
                (contents / 'Info.plist').write_bytes(plistlib.dumps({'LSMinimumSystemVersion': '11.0'}))
                def minimum(data):
                    return (26, 0, 0) if data == b'newer' else None

                with patch.object(build, 'oldest_system', minimum), self.assertRaisesRegex(build.BuildError, hint):
                    build.verify_system(Path(root))
