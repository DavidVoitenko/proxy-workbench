"""Sign-out, restart and shutdown of Windows, and starts after a double click that go no further."""
import contextlib
import ctypes
import io
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import startup_help
from proxy_workbench.desktop import commands, host as desktop
from proxy_workbench.desktop.updates import portable_profile
from proxy_workbench.network import session_end_windows as session, system_proxy as sp, system_proxy_runtime as runtime
from tests.network import test_system_proxy as model

QUERY, END = 0x11, 0x16


class Settings(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'owner' / 'system-proxy'
        self.system = model.FakeOperations(sp.Windows)
        self.before = self.system.state
        choice = SimpleNamespace(port=model.PORT, personal=True, probe=lambda port: model.HEALTHY)
        self.enterContext(patch.object(runtime, 'select', return_value=choice))
        self.manager = runtime.Manager(None, self.folder, sp.Windows, self.system)
        self.addCleanup(self.manager.close)
        self.end = session.SessionEnd()

    def connect(self):
        offer = self.manager.action(dict(action='prepare', allow_public=False))
        self.manager.action(dict(action='start', confirm=True, allow_public=False, review=offer['review']))
        until = time.monotonic() + 5
        while self.manager.status()['state'] != 'active':
            self.assertLess(time.monotonic(), until, self.manager.status())
            time.sleep(.01)

    def test_the_proxy_is_back_before_windows_gets_its_answer(self):
        self.connect()
        self.assertNotEqual(self.system.state, self.before)
        self.assertEqual(self.end.heard(QUERY, True), 1)
        self.assertEqual(self.end.heard(END, False), 0)     # Another program has stopped the shutdown.
        self.assertIsNone(self.end.heard(0x12, True))
        self.assertEqual(self.manager.status()['state'], 'active')
        self.assertEqual(self.end.heard(END, True), 0)
        self.assertEqual(self.system.state, self.before)
        self.assertFalse(self.manager.switch.journal.exists())
        with self.assertRaises(sp.ProxyError):              # The supervisor of the connection cannot take it again.
            self.manager.action(dict(action='prepare', allow_public=False))

    def test_leave_closes_idle_and_starting_managers_too(self):
        idle_folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'idle' / 'system-proxy'
        idle = runtime.Manager(None, idle_folder, sp.Windows, model.FakeOperations(sp.Windows))
        self.addCleanup(idle.close)
        starting_folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'starting' / 'system-proxy'
        starting = runtime.Manager(None, starting_folder, sp.Windows, model.FakeOperations(sp.Windows))
        self.addCleanup(starting.close)
        entered, release = threading.Event(), threading.Event()
        original_work = starting._work

        def delayed_work(choice, reviewed):
            entered.set()
            release.wait(2)
            original_work(choice, reviewed)

        with patch.object(starting, '_work', side_effect=delayed_work):
            offer = starting.action(dict(action='prepare', allow_public=False))
            starting.action(dict(action='start', confirm=True, allow_public=False, review=offer['review']))
            self.assertTrue(entered.wait(2))
            self.connect()
            self.assertEqual(self.end.heard(END, True), 0)
            release.set()
            until = time.monotonic() + 5
            while starting.status()['state'] in ('starting', 'stopping') and time.monotonic() < until:
                time.sleep(.01)
        self.assertEqual(self.system.state, self.before)
        for mgr in (self.manager, idle, starting):
            with self.assertRaises(sp.ProxyError):
                mgr.action(dict(action='prepare', allow_public=False))

    def test_the_ordinary_exit_gets_the_rest_of_the_time_even_after_a_failure(self):
        left = []
        self.enterContext(patch.object(runtime, 'leave', side_effect=OSError))
        self.enterContext(patch.object(self.end, '_run'))
        self.end.watch(left.append)
        self.end.watch()                                    # The switch of the proxy asks for the same window.
        self.assertEqual(self.end.heard(END, True), 0)
        self.assertEqual(len(left), 1)
        self.assertTrue(.5 <= left[0] <= session.SECONDS)

    def test_a_switch_on_windows_opens_the_window(self):
        self.enterContext(patch.object(session.SESSION, 'watch'))
        self.enterContext(patch.object(runtime, 'sys', SimpleNamespace(platform='win32')))
        self.connect()
        session.SESSION.watch.assert_called_once_with()


class Window(unittest.TestCase):
    def test_windows_can_ask_it_before_the_launcher_ends_the_program(self):
        user, kernel, asked, kept = Mock(), Mock(), [], []
        user.CreateWindowExW.return_value = 7
        user.DefWindowProcW.return_value = 40

        def register(pointer):
            kept.append(pointer._obj)
            return 1

        def message(pointer, window, first, last):
            receive = kept[0].procedure
            asked.extend((receive(7, QUERY, 0, 0), receive(7, END, 0, 0), receive(7, 0x1C, 0, 0), receive(7, END, 1, 0)))
            return 0

        user.RegisterClassW.side_effect, user.GetMessageW.side_effect = register, message
        for name, value in (('WinDLL', lambda name, **_: user if name.startswith('user32') else kernel),
                            ('WINFUNCTYPE', getattr(ctypes, 'WINFUNCTYPE', ctypes.CFUNCTYPE))):
            self.enterContext(patch.object(session.c, name, value, create=True))
        kernel.GetModuleHandleW.return_value = 3
        end = session.SessionEnd()
        with patch.object(end, 'leave') as leave:
            end._listen()
        self.assertEqual(asked, [1, 0, 40, 0])
        leave.assert_called_once_with()
        # No parent: a window for messages only is not told about the end of the session.
        self.assertEqual(user.CreateWindowExW.call_args.args[8], None)
        kernel.SetProcessShutdownParameters.assert_called_once_with(0x3FF, 0)
        user.ShutdownBlockReasonCreate.assert_called_once()
        user.ShutdownBlockReasonDestroy.assert_called_once_with(7)

    def test_existing_window_class_is_reused(self):
        user, kernel = Mock(), Mock()
        user.RegisterClassW.return_value = 0
        user.CreateWindowExW.return_value = 9
        user.GetMessageW.return_value = 0
        kernel.GetModuleHandleW.return_value = 3
        for name, value in (('WinDLL', lambda name, **_: user if name.startswith('user32') else kernel),
                            ('WINFUNCTYPE', getattr(ctypes, 'WINFUNCTYPE', ctypes.CFUNCTYPE)),
                            ('get_last_error', lambda: 1410)):
            self.enterContext(patch.object(session.c, name, value, create=True))
        end = session.SessionEnd()
        end._listen()
        user.CreateWindowExW.assert_called_once()
        kernel.SetProcessShutdownParameters.assert_called_once_with(0x3FF, 0)


class Host(unittest.TestCase):
    def test_the_host_leaves_the_ordinary_way_and_waits_for_its_own_end(self):
        released, reasons = threading.Event(), []
        fake = SimpleNamespace(quit=lambda reason: (reasons.append(reason), released.set()), _released=released)
        desktop.DesktopHost.session_over(fake, 3)
        self.assertEqual(reasons, ['session'])
        stuck = SimpleNamespace(quit=lambda reason: None, _released=threading.Event())
        began = time.monotonic()
        desktop.DesktopHost.session_over(stuck, .1)
        self.assertLess(time.monotonic() - began, 3)

    def test_the_host_on_windows_listens_from_its_start(self):
        observer = self.enterContext(patch.object(desktop, 'PlatformObserver'))
        self.enterContext(patch.object(desktop, 'sys', SimpleNamespace(platform='win32')))
        watch = self.enterContext(patch.object(session.SESSION, 'watch'))
        fake = Mock(platform='win32', tray_requested=False, platform_state=dict(network=[]))
        desktop.DesktopHost.start_platform(fake)
        observer.return_value.start.assert_called_once_with()
        watch.assert_called_once_with(fake.session_over)

    def test_session_over_before_adopt_still_shuts_down_server(self):
        fake = SimpleNamespace(
            _quitting=False, _quit_lock=threading.Lock(), quit_reason='',
            updater=None, tray=None, server=None, app=None, url='', instance=None,
            observer=None, platform='win32', layout=SimpleNamespace(portable=True),
            platform_state=dict(network=[], network_state=''),
            connected_clients=lambda: dict(clients=0),
        )
        server = Mock(app=None, server_port=8787)
        with (patch.object(desktop, 'journal'),
              patch.object(desktop, '_shutdown') as shutdown,
              contextlib.redirect_stdout(io.StringIO())):
            self.assertTrue(desktop.DesktopHost.quit(fake, 'session'))
            self.assertTrue(fake._quitting)
            shutdown.assert_not_called()
            desktop.DesktopHost.adopt(fake, server)
            deadline = time.monotonic() + 2
            while not shutdown.called and time.monotonic() < deadline:
                time.sleep(.01)
            shutdown.assert_called_once_with(server)


class DoubleClick(unittest.TestCase):
    """The windowed program has no console. A refusal that is only printed looks like a program that does nothing."""

    def setUp(self):
        self.show = self.enterContext(patch.object(startup_help, 'show_native', return_value=True))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def test_a_folder_that_cannot_be_written_is_named_in_a_window(self):
        for name, value in (('resolve_layout', Mock()), ('ensure_layout', Mock(side_effect=desktop.LayoutError('C:\\Папка')))):
            self.enterContext(patch.object(desktop, name, value))
        self.enterContext(patch('proxy_workbench.base.vault.disable_core_dumps'))
        self.enterContext(patch.object(sys, 'stderr', None))
        self.assertEqual(commands.main([]), 2)
        self.show.assert_called_once_with(startup_help.title(), 'C:\\Папка')
        self.assertEqual(commands.main(['--background']), 2)      # Nobody waits for the start at login.
        self.show.assert_called_once()

    def test_a_running_copy_that_does_not_answer_is_said_in_a_window(self):
        fake = SimpleNamespace(layout=None, background=False, argv=[])
        self.enterContext(patch.object(desktop, 'interface_holder', return_value=True))
        self.enterContext(patch.object(desktop, 'published_url', return_value=''))
        with patch.object(sys, 'stderr', None):
            self.assertEqual(desktop.DesktopHost.defer_to_interface(fake), 2)
        self.show.assert_called_once_with(startup_help.title(), desktop.unverified_gui())
        with contextlib.redirect_stderr(io.StringIO()) as printed:
            self.assertEqual(desktop.DesktopHost.defer_to_interface(fake), 2)
        self.assertIn('Proxy Workbench', printed.getvalue())
        self.show.assert_called_once()                            # A terminal has the text already.

    @unittest.skipIf(os.name == 'nt' or not hasattr(os, 'geteuid') or os.geteuid() == 0, 'file modes of a person')
    def test_a_file_of_another_owner_is_no_running_copy(self):
        layout = desktop.resolve_layout({desktop.DATA_ENV: str(self.root / 'data')})
        desktop.ensure_layout(layout)
        host = desktop.DesktopHost(layout, ['--no-browser'], tray=False)
        host.lock.path.touch(0o400)                               # As a start with sudo leaves it: not ours to write.
        self.assertFalse(host.claim())
        begun = time.monotonic()
        with contextlib.redirect_stderr(io.StringIO()) as printed:
            self.assertEqual(host.forward(), 2)
        self.assertLess(time.monotonic() - begun, 5)              # Nobody can make room, so nobody is waited for.
        self.assertIn(str(host.lock.path), printed.getvalue())
        self.assertNotIn(desktop.unverified_gui(), printed.getvalue())
        host.lock.path.chmod(0o600)
        self.assertTrue(host.claim())
        self.assertFalse(host.lock.denied)
        host.release()

    def test_a_program_opened_inside_the_zip_asks_first(self):
        temporary, home = self.root / 'Temp', self.root / 'Программа'
        inside = temporary / 'Temp1_proxy-workbench.zip'
        for folder in (inside, home):
            folder.mkdir(parents=True)
        self.enterContext(patch.object(portable_profile.tempfile, 'gettempdir', return_value=str(temporary)))
        self.enterContext(patch.object(sys, 'stderr', None))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop('PWB_STARTED_BY_UPDATE', None)
        ask = self.enterContext(patch.object(portable_profile, '_open_there', return_value=False))

        def start(folder, argv=(), name='proxy-workbench-gui.exe'):
            with (patch.object(sys, 'executable', str(folder / name)),
                  patch.object(portable_profile.desktop, 'portable_root', return_value=folder)):
                return portable_profile.prepare_windows(list(argv))

        self.assertEqual(start(inside), 2)
        ask.assert_called_once_with()
        ask.return_value = True
        self.assertIsNone(start(inside))
        ask.reset_mock()
        self.assertIsNone(start(home))
        self.assertIsNone(start(inside, ['--no-browser']))
        self.assertIsNone(start(inside, name='python.exe'))
        (inside / 'proxy-workbench-cli.exe').touch()              # The whole ZIP lies there.
        self.assertIsNone(start(inside))
        ask.assert_not_called()

    def test_broken_stderr_still_shows_native_alert(self):
        closed = io.StringIO()
        closed.close()
        with (patch.object(sys, 'stderr', closed),
              patch.object(startup_help, 'has_console', return_value=False)):
            startup_help.tell('problem')
        self.show.assert_called_once_with(startup_help.title(), 'problem')

    def test_a_program_opened_inside_the_zip_asks_only_once_after_confirm(self):
        temporary = self.root / 'Temp'
        inside = temporary / 'Temp1_proxy-workbench.zip'
        inside.mkdir(parents=True)
        self.enterContext(patch.object(portable_profile, '_archive_confirmed', False))
        self.enterContext(patch.object(portable_profile.tempfile, 'gettempdir', return_value=str(temporary)))
        self.enterContext(patch.object(sys, 'stderr', None))
        self.enterContext(patch.dict(os.environ))
        os.environ.pop('PWB_STARTED_BY_UPDATE', None)
        ask = self.enterContext(patch.object(portable_profile, '_open_there', return_value=True))
        with (patch.object(sys, 'executable', str(inside / 'proxy-workbench-gui.exe')),
              patch.object(portable_profile.desktop, 'portable_root', return_value=inside)):
            self.assertIsNone(portable_profile.prepare_windows([]))
            self.assertIsNone(portable_profile.prepare_windows([]))
        ask.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
