"""Run the Windows tray acceptance path locally without Win32 or a user Run key."""
import importlib.util
from functools import partial
import os
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import webbrowser

from proxy_workbench.desktop import host as desktop, platform_tray, tray_windows
from proxy_workbench.gateway import server as gateway
from proxy_workbench.base import i18n
from tests.desktop import test_tray172 as fakes
from tests.support.module_aliases import aliases
from tests.support.offline_guard import offline_network


VERIFY = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'packaging/verify_tray_windows.py'))
WIN = SimpleNamespace(**vars(fakes.win32), NIF_MESSAGE=1, NIF_ICON=2, NIF_TIP=4,
                      WM_NOTIFY=1234, WM_TASKBARCREATED=100, WM_LBUTTONUP=101)


class Icon(fakes.Icon):
    __module__ = 'pystray._win32'
    _HWND_TO_ICON = {}
    _icon_handle = property(lambda self: id(self.image))

    def run(self, setup):
        self._HWND_TO_ICON[self._hwnd] = self
        try:
            self.update_menu()
            setup(self)
            self.done.wait(60)
            self._message(WIN.NIM_DELETE)
        finally:
            del self._HWND_TO_ICON[self._hwnd]

    def taskbar_created(self):
        self._message(WIN.NIM_ADD, 7, uCallbackMessage=WIN.WM_NOTIFY,
                      hIcon=self._icon_handle, szTip=self.text)

    @fakes.Icon.icon.setter
    def icon(self, value):
        self.image = value
        self._message(WIN.NIM_MODIFY, WIN.NIF_ICON, hIcon=self._icon_handle)


class LocalTray(VERIFY['NativeTray']):
    def __init__(self, area):
        self.area, self.win32 = area, WIN
        self.icon, = Icon._HWND_TO_ICON.values()
        self.data = WIN.NOTIFYICONDATAW(hWnd=self.icon._hwnd, uID=id(self.icon))

    def post(self, message, wparam=0, lparam=0):
        if message == WIN.WM_TASKBARCREATED:
            self.icon.taskbar_created()
        elif message == WIN.WM_NOTIFY and lparam == WIN.WM_LBUTTONUP:
            item, = (item for item in self.icon.entries.values() if item.default)
            item.action(self.icon, item)
        else:
            raise AssertionError('unexpected message')

    def menu(self, state):
        result = {}
        for entry in state['menu']:
            if entry.get('action') and entry.get('enabled', True):
                item = self.icon.entries.get(entry['label'])
                if not item or not item.enabled:
                    return None
                result[entry['action']] = lambda icon, item=item: item.action(icon, item)
        return result


class WindowsTrayAcceptance(unittest.TestCase):
    def test_change_after_last_timer_recovers_even_without_another_broadcast(self):
        area = VERIFY['NotificationArea'](WIN)
        area.online = False
        icon = Icon('test', object(), 'Idle', None)
        with aliases({'pystray._util': SimpleNamespace(win32=WIN)}), \
                patch.object(tray_windows, '_notify_icon', return_value=area), \
                patch.object(tray_windows, '_RETRY_SECONDS', ()):
            registration = tray_windows.WindowsRegistration(icon)
            status = []
            registration.observe(status.append)
            icon.taskbar_created()
            icon.title = 'Gateway'
            self.assertFalse(status[-1])
            area.online = True
            icon.icon = object()
            self.assertTrue(status[-1])
            self.assertTrue(area.matches(icon))
            registration.close()
            icon._message(WIN.NIM_DELETE)
            icon.title = 'Late reply'
            self.assertIsNone(area.key)

    def test_login_control_http_and_shutdown_with_private_shell(self):
        if not importlib.util.find_spec('PIL'):
            def images(backend, path):
                backend._images = {state: SimpleNamespace(tobytes=lambda key=state: key.encode())
                                   for state in ('idle', 'gateway', 'error')}
                return backend._images['idle']

            self.enterContext(patch.object(platform_tray.PystrayBackend, 'load_icon', images))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.enterContext(patch.object(platform_tray, 'PlatformTray',
                                       partial(platform_tray.PlatformTray, poll_s=0.25)))

        def menu(build):
            return build
        menu.SEPARATOR = SimpleNamespace(text='-', default=False)
        module = SimpleNamespace(Icon=Icon, Menu=menu, MenuItem=lambda text, action, **opts:
                                 SimpleNamespace(text=text, action=action, **opts))

        def launch(path, run_name):
            self.assertEqual((path, run_name), (desktop.LOGIN_SCRIPT, '__main__'))
            raise SystemExit(desktop.main())

        worker = VERIFY['exercise']
        runtime = SimpleNamespace(**vars(sys))
        runtime.path = sys.path.copy()
        runtime.platform = 'win32'
        runtime.executable = str(Path('/py').absolute())
        # The worker replaces the registry for its whole process. Here the next tests need the real one again.
        modules = {'pystray': module, 'pystray._util': SimpleNamespace(win32=WIN), 'winreg': VERIFY['MemoryRun']()}
        platform.uname()                            # It reads the registry once, and that has to be the real one.
        with offline_network() as attempts, patch.object(desktop, 'sys', runtime), \
                patch.object(desktop, 'LOGIN_SCRIPT', str(Path('/desktop.py').absolute())), \
                patch.object(desktop.PlatformObserver, 'start'), patch.object(desktop, 'network_fingerprint', return_value=()), \
                patch.object(webbrowser, 'open'), patch.object(gateway, 'DEFAULT_PORT', 0), \
                patch.object(tray_windows, '_notify_icon'), aliases(modules), \
                patch.dict(worker.__globals__, NativeTray=LocalTray, sys=runtime, runpy=SimpleNamespace(run_path=launch)):
            for enabled in (False, True):
                with self.subTest(gateway=enabled), tempfile.TemporaryDirectory() as name:
                    home = Path(name).resolve()
                    with patch.dict(os.environ, VERIFY['profile'](home), clear=True):
                        # The recovery watcher intentionally rejects a POSIX root session.
                        proxy = enabled and (os.name == 'nt' or os.geteuid() != 0)
                        line = VERIFY['login_command'](home, enabled, True, simulate_proxy=proxy)
                        runtime.argv = [desktop.LOGIN_SCRIPT, '--background', '--data', str(home / 'Data Folder')]
                        self.assertTrue(line.endswith(' ' + subprocess.list2cmdline(runtime.argv)))
                        worker(home, enabled, True, simulate_proxy=proxy)
                        self.assertTrue((home / 'passed').exists())
                        self.assertFalse(Icon._HWND_TO_ICON)
            self.assertEqual(list(attempts), [])
