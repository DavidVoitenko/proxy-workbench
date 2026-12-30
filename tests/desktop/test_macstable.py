"""Desktop on Mac with a private home folder. No launchctl or live settings."""
import os
import plistlib
import subprocess
import sys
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


    def test_login_item_of_a_moved_or_deleted_copy_can_be_turned_on_and_off_again(self):
        old = self.home / 'Downloads/Proxy Workbench.app/Contents/MacOS/Proxy Workbench'
        old.parent.mkdir(parents=True)
        old.touch()
        for again in (True, False):
            old.touch()
            self.args['executable'] = old
            self.toggle(True)
            self.args['executable'] = self.program
            self.assertFalse(self.status().supported)           # The other copy is still there.
            old.unlink()
            status = self.status()
            self.assertTrue(status.supported)
            self.assertFalse(status.enabled)
            self.assertEqual(self.toggle(again).enabled, again)
            self.assertEqual(self.path.exists(), again)
            if again:
                self.assertEqual(plistlib.loads(self.path.read_bytes())['ProgramArguments'][0], str(self.program))
                self.toggle(False)

    def test_a_disk_that_is_not_connected_does_not_make_its_login_item_ours(self):
        self.toggle(True)
        data = plistlib.loads(self.path.read_bytes())
        for program in ('/Volumes/Disk that is away/Proxy Workbench', 'relative/Proxy Workbench'):
            self.path.write_bytes(plistlib.dumps(dict(data, ProgramArguments=[program, '--background'])))
            self.assertFalse(self.status().supported)

    def test_customized_plist_or_lowercase_volumes_is_not_treated_as_gone(self):
        self.toggle(True)
        data = plistlib.loads(self.path.read_bytes())
        missing = str(self.home / 'Gone/Proxy Workbench.app/Contents/MacOS/Proxy Workbench')
        cases = (
            dict(data, ProgramArguments=[missing, '--background'], KeepAlive=True),
            dict(data, ProgramArguments=[missing, '--background'], RunAtLoad=False),
            dict(data, ProgramArguments=['/volumes/Disk that is away/Proxy Workbench', '--background']),
        )
        for case in cases:
            with self.subTest(case=case):
                self.path.write_bytes(plistlib.dumps(case))
                self.assertFalse(self.status().supported)


class Icon(unittest.TestCase):
    """A second click on the running application, and Quit in the Dock."""

    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.host = desktop.DesktopHost(desktop.Layout(folder, folder, folder, 'per-user', folder, ''), platform='darwin')
        self.host.server, self.host.url = object(), 'http://127.0.0.1:8790/'
        self.opened = self.enterContext(patch('webbrowser.open'))
        self.started = self.enterContext(patch.object(desktop.subprocess, 'Popen'))
        self.enterContext(patch.object(desktop, '_shutdown'))

    def test_a_second_click_opens_the_page_again(self):
        self.host.reopened()
        self.opened.assert_called_once_with(self.host.url)
        self.started.assert_not_called()

    def test_a_click_during_the_end_starts_the_application_anew_but_not_after_a_removal(self):
        bundle = Path('/Applications/Proxy Workbench.app')
        with patch.object(desktop, 'macos_bundle', return_value=bundle), \
                patch.dict(os.environ, {desktop.DATA_ENV: '/somewhere'}):
            self.host.quit('erase')
            self.host.reopened()
            self.started.assert_not_called()
            self.host.quit_reason = 'menu'
            self.host.reopened()
        self.assertEqual(self.started.call_args.args[0], ['/usr/bin/open', '-n', str(bundle)])
        self.assertNotIn(desktop.DATA_ENV, self.started.call_args.kwargs['env'])
        self.opened.assert_not_called()

    def test_the_dock_and_a_logout_quit_in_the_usual_order(self):
        self.host.quit_by_system()
        self.assertTrue(self.host._quitting)
        self.assertEqual(self.host.quit_reason, 'system')

    @unittest.skipUnless(os.name == 'posix', 'signals')
    def test_quit_during_the_start_waits_for_the_next_safe_moment(self):
        self.host.server = None
        with patch.object(desktop.signal, 'getsignal', return_value=desktop.signal.SIG_DFL), \
                patch.object(desktop.os, 'kill') as kill:
            self.host.quit_by_system()
        self.assertTrue(self.host._quitting)
        self.assertEqual(self.host.quit_reason, 'system')
        kill.assert_not_called()

        self.host._quitting = False
        self.host.quit_reason = ''
        with patch.object(desktop.signal, 'getsignal', return_value=lambda *_: None), \
                patch.object(desktop.os, 'kill') as kill:
            self.host.quit_by_system()
        self.assertTrue(self.host._quitting)
        self.assertEqual(self.host.quit_reason, 'system')
        kill.assert_called_once_with(os.getpid(), desktop.signal.SIGTERM)

    def test_a_click_during_background_start_opens_the_page_once_ready(self):
        from types import SimpleNamespace
        bg_host = desktop.DesktopHost(self.host.layout, argv=('--background',), platform='darwin')
        bg_host.reopened()
        self.opened.assert_not_called()
        server = SimpleNamespace(app=None, server_port=8791)
        bg_host.adopt(server)
        self.opened.assert_called_once_with('http://127.0.0.1:8791/')

        self.opened.reset_mock()
        bg_host2 = desktop.DesktopHost(self.host.layout, argv=('--background',), platform='darwin')
        bg_host2.reopened()
        bg_host2._quitting = True
        with patch.object(desktop.signal, 'getsignal', return_value=desktop.signal.SIG_DFL):
            bg_host2.adopt(server)
        self.opened.assert_not_called()

    def test_only_a_packaged_application_listens(self):
        from unittest.mock import Mock

        from proxy_workbench.desktop import macos_events
        self.host.tray_requested = False
        with patch.object(desktop, 'PlatformObserver', Mock()), patch.object(desktop.sys, 'platform', 'darwin'), \
                patch.object(macos_events, 'listen') as listen:
            for frozen, bundle in ((False, None), (True, None), (True, Path('/Applications/Proxy Workbench.app'))):
                listen.assert_not_called()
                with patch.object(desktop, 'frozen', return_value=frozen), \
                        patch.object(desktop, 'macos_bundle', return_value=bundle):
                    self.host.start_platform()
        listen.assert_called_once_with({'reopen': self.host.reopened, 'quit': self.host.quit_by_system, 'link': self.host.link_clicked})


@unittest.skipUnless(sys.platform == 'darwin', 'Apple events')
class AppleEvents(unittest.TestCase):
    def test_real_events_of_the_system_arrive(self):
        # The process sends them to itself, so macOS asks nobody for permission and no other program takes part.
        done = subprocess.run([sys.executable, '-c', SENDER], capture_output=True, text=True, timeout=60,
                              cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(done.stdout.split(), ['reopen', 'reopen', 'quit', LINK], done.stderr[-1500:])


LINK = 'vless://11111111-2222-4333-8444-555555555555@192.0.2.1:443#Дом'
SENDER = f'LINK = {LINK!r}' + '''
import ctypes as c, os, queue
from proxy_workbench.desktop import macos_events as events
seen = queue.Queue()
assert events.listen({name: seen.put if name == 'link' else (lambda name=name: seen.put(name)) for name in events.EVENTS})
services = c.CDLL(events._SERVICES)
number = lambda text: c.c_uint32(int.from_bytes(text, 'big'))
for name in ('reopen', 'reopen', 'quit', 'link'):
    pid, target, event, reply = c.c_int32(os.getpid()), *(c.create_string_buffer(32) for _ in range(3))
    assert not services.AECreateDesc(number(b'kpid'), c.byref(pid), c.c_long(4), target)
    kind, ident = events.EVENTS[name]
    assert not services.AECreateAppleEvent(c.c_uint32(kind), c.c_uint32(ident), target, c.c_int16(-1), c.c_int32(0), event)
    if name == 'link':
        text = LINK.encode()
        assert not services.AEPutParamPtr(event, number(b'----'), number(b'utf8'), text, c.c_long(len(text)))
    assert not services.AESendMessage(event, reply, c.c_int32(1), c.c_long(-1))
    print(seen.get(timeout=20), flush=True)
'''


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
                # Apple took the menu way away in macOS 15, and the older systems have no Done button.
                for words in ('macOS 15 or later: click Done', 'macOS 11 to 14: click Cancel', 'удерживая Control'):
                    self.assertIn(words, help_text)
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
