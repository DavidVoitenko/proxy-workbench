"""Windows tray recovery when Explorer loses an unchanged icon at login."""
import ctypes as ct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop, platform_tray, tray_windows
from tests.desktop.test_platform_tray import wait_for
from tests.support.module_aliases import aliases
from tests.desktop.test_wintray203 import Icon, LocalTray, VERIFY, WIN


def fake_pystray():
    def menu(build):
        return build
    menu.SEPARATOR = SimpleNamespace(text='-', default=False)
    return {'pystray': SimpleNamespace(Icon=Icon, Menu=menu, MenuItem=lambda text, action, **opts:
                                      SimpleNamespace(text=text, action=action, **opts)),
            'pystray._util': SimpleNamespace(win32=WIN)}


def load_icon(backend, path):
    backend._images = dict(idle=object(), gateway=object())
    return backend._images['idle']


class MissingBroadcast(unittest.TestCase):
    def setUp(self):
        self.enterContext(aliases(fake_pystray()))
        self.enterContext(patch.object(platform_tray.PystrayBackend, 'load_icon', load_icon))

    def test_idle_icon_and_late_login_recover_on_poll_without_a_broadcast(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        self.enterContext(patch.object(desktop, 'journal'))
        self.enterContext(patch.object(tray_windows, '_RETRY_SECONDS', ()))
        state = dict(ok=True, menu=[dict(label='Open', action='activate')])
        tray = platform_tray.PlatformTray(None, 'fake', '', platform='win32',
                                          request=lambda *_: state, poll_s=60, ready_timeout=0.1)
        self.addCleanup(tray.stop)
        area.online = False
        self.assertEqual(tray.start(wait_s=2)['issue'], 'explorer')
        icon = tray.backend._icon
        area.online = True
        tray.request_refresh()
        self.assertTrue(wait_for(lambda: tray.status()['running'] and area.matches(icon), timeout=1))
        for indicator in ('idle', 'gateway'):
            with self.subTest(indicator=indicator):
                state.update(indicator=indicator)
                tray.refresh()
                self.assertTrue(area.matches(icon))
                shell = LocalTray(area)
                self.assertTrue(shell.shell(WIN.NIM_DELETE))
                area.online = False
                tray.request_refresh()
                self.assertTrue(wait_for(lambda: tray.status()['issue'] == 'explorer', timeout=1))
                area.online = True
                tray.request_refresh()
                self.assertTrue(wait_for(lambda: tray.status()['running'] and area.matches(icon), timeout=1))
                self.assertEqual(tray.status()['indicator'], indicator)
        tray.stop()
        tray.request_refresh()
        tray._poller.join(timeout=1)
        self.assertFalse(tray._poller.is_alive())
        self.assertIsNone(area.key)
        self.assertFalse(Icon._HWND_TO_ICON)

    def test_poll_respects_pending_retry_and_close(self):
        area = VERIFY['NotificationArea'](WIN)
        self.enterContext(patch.object(tray_windows, '_notify_icon', return_value=area))
        self.enterContext(patch.object(tray_windows, '_RETRY_SECONDS', (60,)))
        icon = Icon('test', object(), 'Idle', None)
        registration = tray_windows.WindowsRegistration(icon)
        self.addCleanup(registration.close)
        icon.taskbar_created()
        self.assertTrue(area.matches(icon))
        data = WIN.NOTIFYICONDATAW(hWnd=icon._hwnd, uID=id(icon))
        self.assertTrue(area(WIN.NIM_DELETE, ct.byref(data)))
        area.online = False
        registration.check_registration()
        pending = registration._timer
        self.assertTrue(pending.is_alive())
        area.online = True
        registration.check_registration()
        self.assertIs(registration._timer, pending)
        self.assertIsNone(area.key)
        registration.close()
        pending.join(timeout=1)
        self.assertFalse(pending.is_alive())
        registration.check_registration()
        icon.taskbar_created()
        self.assertIsNone(area.key)
