"""Lifecycle tests for PlatformTray's Windows fallback StatusWindow."""
import sys
import threading
import types
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop, platform_tray, tray_windows
from tests.support.module_aliases import aliases
from tests.desktop.test_platform_tray import FakeBackend, wait_for
from tests.desktop.test_wintray203 import Icon, LocalTray, VERIFY, WIN
from tests.desktop.test_wintray321 import fake_pystray


def load_icon(backend, path):
    backend._images = {state: object() for state in ('idle', 'gateway', 'checking', 'error')}
    return backend._images['idle']


def make_window_class(*, hwnd=12345, block_update=None, instances=None):
    class FakeStatusWindow:
        def __init__(self, dispatch):
            self.dispatch = dispatch
            self.hwnd = hwnd
            self.updates = []
            self.close_calls = 0
            self.closed = threading.Event()
            if instances is not None:
                instances.append(self)

        def update(self, title, items):
            self.updates.append((title, items))
            if block_update is not None:
                block_update(self)

        def close(self):
            self.close_calls += 1
            self.closed.set()

    return FakeStatusWindow


def window_module(cls):
    module = types.ModuleType('proxy_workbench.desktop.windows_status_window')
    module.StatusWindow = cls
    return {'proxy_workbench.desktop.windows_status_window': module}


class WindowsFallbackTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(aliases(fake_pystray()))
        self.enterContext(patch.object(platform_tray.PystrayBackend, 'load_icon', load_icon))
        self.enterContext(patch.object(desktop, 'journal'))
        self.enterContext(patch.object(tray_windows, '_RETRY_SECONDS', ()))

    def test_timeout_opens_fallback_updates_after_command_and_closes_on_recovery(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        instances = []
        self.enterContext(patch.dict(sys.modules, window_module(make_window_class(instances=instances))))
        actions = []
        state = dict(ok=True, headline='Waiting', indicator='idle',
                     menu=[dict(label='Open', action='activate'),
                           dict(label='Resume', action='resume')])

        def request(_addr, _token, body):
            action = body.get('action')
            actions.append(action)
            if action == 'resume':
                state.update(headline='Active', indicator='gateway',
                             menu=[dict(label='Open', action='activate'),
                                   dict(label='Pause', action='pause')])
            return dict(state)

        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32',
                                          request=request, poll_s=60, ready_timeout=0.1)
        self.addCleanup(tray.stop)
        area.online = False

        status = tray.start(wait_s=2)
        self.assertEqual(status['issue'], 'explorer')
        self.assertFalse(status['running'])
        self.assertIs(status['ready'].get('status_item'), False)
        self.assertTrue(status['windows_controls'])
        self.assertEqual(len(instances), 1)
        window = instances[0]
        self.assertEqual(window.dispatch, tray.dispatch)
        self.assertTrue(window.updates)
        self.assertIn('Waiting', window.updates[-1][0])
        self.assertNotIn('activate', actions)

        icon = tray.backend._icon
        original_hwnd = icon._hwnd
        with patch.object(icon, 'update_menu', wraps=icon.update_menu) as update_menu:
            window.dispatch('resume').join(timeout=2)
            update_menu.assert_called()

        self.assertEqual(icon._hwnd, original_hwnd)
        self.assertIn('Active', icon.title)
        self.assertIs(icon.icon, tray.backend._images['gateway'])
        self.assertIn('Active', window.updates[-1][0])
        self.assertEqual([item['label'] for item in window.updates[-1][1]], ['Open', 'Pause'])
        self.assertEqual(tray.status()['issue'], 'explorer')
        self.assertFalse(tray.status()['running'])
        self.assertTrue(tray.status()['windows_controls'])
        self.assertNotIn('activate', actions)

        area.online = True
        tray.request_refresh()
        self.assertTrue(wait_for(lambda: tray.status()['running'] and area.matches(icon), timeout=1))
        self.assertGreaterEqual(window.close_calls, 1)
        self.assertFalse(tray.status()['windows_controls'])
        self.assertEqual(tray.status()['indicator'], 'gateway')
        self.assertEqual(icon._hwnd, original_hwnd)

        tray.stop()
        tray._poller.join(timeout=1)
        self.assertFalse(tray._poller.is_alive())
        self.assertIsNone(area.key)
        self.assertFalse(Icon._HWND_TO_ICON)

    def test_lost_icon_opens_fallback_and_quit_closes_window(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        instances = []
        self.enterContext(patch.dict(sys.modules, window_module(make_window_class(instances=instances))))
        state = dict(ok=True, headline='Ready', indicator='idle',
                     menu=[dict(label='Quit', action='quit')])

        def request(_addr, _token, body):
            if body.get('action') == 'quit':
                return dict(state, bye=True)
            return dict(state)

        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32',
                                          request=request, poll_s=60, ready_timeout=0.5)
        self.addCleanup(tray.stop)
        area.online = True

        status = tray.start(wait_s=2)
        self.assertTrue(status['running'])
        self.assertFalse(status['windows_controls'])
        self.assertEqual(instances, [])

        shell = LocalTray(area)
        self.assertTrue(shell.shell(WIN.NIM_DELETE))
        area.online = False
        tray.request_refresh()
        self.assertTrue(wait_for(lambda: tray.status()['issue'] == 'explorer'
                                 and tray.status()['windows_controls'], timeout=1))
        status = tray.status()
        self.assertFalse(status['running'])
        self.assertIs(status['ready'].get('status_item'), False)
        self.assertEqual(len(instances), 1)
        window = instances[0]

        window.dispatch('quit').join(timeout=2)
        self.assertTrue(wait_for(lambda: window.close_calls >= 1, timeout=1))
        self.assertFalse(tray.status()['windows_controls'])
        tray._poller.join(timeout=1)
        self.assertFalse(tray._poller.is_alive())
        self.assertFalse(Icon._HWND_TO_ICON)

    def test_zero_hwnd_is_not_reported_as_windows_controls(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        instances = []
        self.enterContext(patch.dict(sys.modules, window_module(make_window_class(hwnd=0, instances=instances))))
        state = dict(ok=True, menu=[dict(label='Quit', action='quit')])
        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32',
                                          request=lambda *_: state, poll_s=60, ready_timeout=0.1)
        self.addCleanup(tray.stop)
        area.online = False

        status = tray.start(wait_s=2)
        self.assertEqual(status['issue'], 'explorer')
        self.assertFalse(status['running'])
        self.assertIs(status['ready'].get('status_item'), False)
        self.assertFalse(status['windows_controls'])
        self.assertEqual(len(instances), 1)
        self.assertTrue(instances[0].updates)

    def test_monitor_error_closes_window(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        instances = []
        self.enterContext(patch.dict(sys.modules, window_module(make_window_class(instances=instances))))
        state = dict(ok=True, menu=[dict(label='Quit', action='quit')])
        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32',
                                          request=lambda *_: state, poll_s=60, ready_timeout=0.1)
        self.addCleanup(tray.stop)
        area.online = False

        self.assertTrue(tray.start(wait_s=2)['windows_controls'])
        window = instances[0]
        with patch.object(tray.backend, 'check_registration', side_effect=RuntimeError('monitor boom')):
            tray.request_refresh()
            tray._poller.join(timeout=1)

        self.assertFalse(tray._poller.is_alive())
        self.assertGreaterEqual(window.close_calls, 1)
        self.assertFalse(tray.status()['windows_controls'])
        self.assertIn('monitor boom', tray.reason)

    def test_stop_during_blocked_update_does_not_deadlock(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        entered = threading.Event()
        instances = []

        def block_update(window):
            entered.set()
            window.closed.wait(timeout=2)

        self.enterContext(patch.dict(
            sys.modules, window_module(make_window_class(block_update=block_update, instances=instances))))
        state = dict(ok=True, menu=[dict(label='Quit', action='quit')])
        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32',
                                          request=lambda *_: state, poll_s=60, ready_timeout=0.05)
        self.addCleanup(tray.stop)
        area.online = False

        tray.start(wait_s=0)
        self.assertTrue(entered.wait(timeout=2))
        tray.stop(timeout=2)
        tray._poller.join(timeout=2)
        self.assertFalse(tray._poller.is_alive())
        self.assertEqual(len(instances), 1)
        self.assertTrue(instances[0].closed.is_set())
        self.assertGreaterEqual(instances[0].close_calls, 1)
        self.assertFalse(tray.status()['windows_controls'])

    def test_no_fallback_when_disabled_other_os_or_non_windows_backend(self):
        instances = []
        self.enterContext(patch.dict(sys.modules, window_module(make_window_class(instances=instances))))
        state = dict(ok=True, menu=[dict(label='Quit', action='quit')])

        disabled = platform_tray.PlatformTray(
            None, 'fake', '', options=platform_tray.TrayOptions(requested=True, disabled=True),
            platform='win32', request=lambda *_: state, ready_timeout=0.05)
        disabled.start(wait_s=0.5)
        disabled.stop()

        for os_name in ('linux', 'darwin'):
            backend = FakeBackend(confirm=False)
            backend.registered = False
            tray = platform_tray.PlatformTray(None, 'fake', '', platform=os_name, backend=backend,
                                              request=lambda *_: state, poll_s=60, ready_timeout=0.05)
            tray.start(wait_s=0.5)
            tray.stop()

        fake_win = FakeBackend(confirm=False)
        fake_win.registered = False
        fake_win._windows = object()
        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32', backend=fake_win,
                                          request=lambda *_: state, poll_s=60, ready_timeout=0.05)
        tray.start(wait_s=0.5)
        tray.stop()

        non_win32 = types.ModuleType('pystray')

        class DummyIcon:
            HAS_MENU = True

            def __init__(self, name, icon, title, menu):
                self.title = title
                self.icon = icon
                self.visible = False
                self._appindicator = types.SimpleNamespace(connect=lambda *args, **kwargs: None)
                self._done = threading.Event()

            def run(self, setup=None):
                if setup is not None:
                    setup(self)
                self._done.wait(timeout=2)

            def update_menu(self):
                pass

            def stop(self):
                self._done.set()

        def dummy_menu(build):
            return build

        dummy_menu.SEPARATOR = object()
        DummyIcon.__module__ = 'pystray._dummy'
        non_win32.Icon = DummyIcon
        non_win32.Menu = dummy_menu
        non_win32.MenuItem = lambda *args, **kwargs: None
        real_no_windows = platform_tray.PystrayBackend('win32')
        real_no_windows._pystray = non_win32
        real_no_windows.probe = lambda: ''
        real_no_windows.load_icon = lambda path: object()
        real_no_windows.registered = False
        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32', backend=real_no_windows,
                                          request=lambda *_: state, poll_s=60, ready_timeout=0.05)
        tray.start(wait_s=0.5)
        tray.stop()

        self.assertEqual(instances, [])


if __name__ == '__main__':
    unittest.main()
