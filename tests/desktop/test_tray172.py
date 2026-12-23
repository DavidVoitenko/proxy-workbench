"""Simulate pystray's Windows messages and Explorer without loading Windows DLLs."""
import ctypes as ct
from pathlib import Path
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import platform_tray as pt, tray_settings, tray_windows


class Data(ct.Structure):
    _fields_ = [('cbSize', ct.c_uint), ('hWnd', ct.c_void_p), ('uID', ct.c_uint),
                ('uFlags', ct.c_uint), ('uCallbackMessage', ct.c_uint),
                ('hIcon', ct.c_void_p), ('szTip', ct.c_wchar * 128)]


win32 = SimpleNamespace(NIM_ADD=0, NIM_MODIFY=1, NIM_DELETE=2, NOTIFYICONDATAW=Data)


class Explorer:
    def __init__(self):
        self.online = False
        self.icons = {}
        self.Shell_NotifyIconW = Mock(side_effect=self.notify)

    def notify(self, code, pointer):
        data = pointer._obj
        key = data.hWnd, data.uID
        if not self.online:
            return False
        if code == win32.NIM_DELETE:
            return self.icons.pop(key, None) is not None
        if (code == win32.NIM_ADD) == (key in self.icons):
            return False
        entry = self.icons.setdefault(key, {})
        for flag, attr in [(1, 'uCallbackMessage'), (2, 'hIcon'), (4, 'szTip')]:
            if data.uFlags & flag:
                entry[attr] = getattr(data, attr)
        return True

    def restart(self):
        self.icons.clear()
        self.online = False


class Icon:
    __module__ = 'pystray._win32'
    _hwnd = 42

    def __init__(self, name, icon, title, menu):
        self.image, self.text, self.menu = icon, title, menu
        self.done = threading.Event()

    def run(self, setup):
        self.update_menu()
        setup(self)
        self.done.wait(5)
        self._message(win32.NIM_DELETE)

    def stop(self):
        self.done.set()

    def update_menu(self):
        self.entries = {item.text: item for item in self.menu()}

    def taskbar_created(self):
        self._message(win32.NIM_ADD, 7, uCallbackMessage=1234, hIcon=self.image, szTip=self.text)

    def set_icon(self, value):
        self.image = value
        self._message(win32.NIM_MODIFY, 2, hIcon=value)

    def set_title(self, value):
        self.text = value
        self._message(win32.NIM_MODIFY, 4, szTip=value)

    icon = property(lambda self: self.image, set_icon)
    title = property(lambda self: self.text, set_title)
    visible = property(lambda self: True, lambda self, value: self.taskbar_created())


class TrayRecovery(unittest.TestCase):
    def setUp(self):
        self.shell = Explorer()
        self.enterContext(patch.object(ct, 'WinDLL', return_value=self.shell, create=True))
        pystray = SimpleNamespace(Icon=Icon, Menu=lambda build: build,
                                  MenuItem=lambda text, action, **kw: SimpleNamespace(
                                      text=text, action=action, **kw))
        self.enterContext(patch.dict(sys.modules, {
            'pystray': pystray, 'pystray._util': SimpleNamespace(win32=win32)}))
        self.enterContext(patch.object(pt.desktop, 'journal'))
        self.enterContext(patch.object(pt, 'resolve_icon', return_value=Path('fake.ico')))
        self.timers = []

        def timer(delay, callback):
            task = Mock(delay=delay, fire=callback)
            self.timers.append(task)
            return task

        self.clock = SimpleNamespace(Timer=timer, RLock=threading.RLock,
                                     current_thread=lambda: self.timers[-1])
        self.enterContext(patch.object(tray_windows, 'threading', self.clock))
        self.requests = []
        self.state = dict(ok=True, headline='Idle', menu=[dict(label='Open', action='activate')])

        def request(address, token, body):
            self.requests.append(body['action'])
            return self.state

        backend = pt.PystrayBackend('win32')
        backend.load_icon = lambda path: 10
        backend._images = dict(idle=10, gateway=20)
        self.tray = pt.PlatformTray(None, 'mock', '', platform='win32', backend=backend,
                                    request=request, poll_s=60, ready_timeout=0.1)
        self.addCleanup(self.tray.stop)

    def test_login_then_restart_and_click(self):
        initial = self.tray.start(wait_s=2)
        self.assertFalse(initial['running'])
        self.assertIn('Windows', initial['reason'])
        host = SimpleNamespace(platform='win32', tray_requested=True)
        self.assertEqual(tray_settings._diagnostic(host, initial), 'explorer')
        self.assertFalse(initial['ready']['status_item'])
        self.assertEqual(len(self.timers), 1)
        self.shell.online = True
        self.timers[-1].fire()
        self.assertTrue(self.tray.status()['running'])
        icon = self.tray.backend._icon
        self.shell.restart()
        icon.taskbar_created()
        icon.taskbar_created()
        self.assertFalse(self.tray.status()['running'])
        self.assertEqual(len(self.timers), 2)
        self.state.update(indicator='gateway', headline='Online', menu=[
            dict(label='Open', action='activate'), dict(label='Pause', action='pause')])
        self.tray.refresh()
        self.shell.online = True
        self.timers[-1].fire()
        icon.taskbar_created()
        self.assertEqual(list(self.shell.icons.values()), [
            dict(uCallbackMessage=1234, hIcon=20, szTip='Proxy Workbench — Online')])
        self.assertTrue(self.tray.status()['running'])
        self.assertEqual(tray_settings._diagnostic(host, self.tray.status()), 'running')
        self.assertTrue(icon.entries['Open'].default)
        with patch.object(self.tray.backend, '_dispatch', wraps=self.tray.perform):
            icon.entries['Pause'].action(icon, icon.entries['Pause'])
        self.assertEqual(self.requests[-1], 'pause')
        self.tray.stop()
        self.assertFalse(self.shell.icons)
        self.assertFalse(self.tray._thread.is_alive())

    def test_all_indicators_survive_a_directed_taskbar_notification(self):
        self.tray.backend._images.update(checking=30, error=40)
        self.shell.online = True
        self.assertTrue(self.tray.start(wait_s=2)['running'])
        for indicator, handle in [('gateway', 20), ('checking', 30), ('error', 40), ('idle', 10)]:
            with self.subTest(indicator=indicator):
                self.state.update(indicator=indicator, headline=indicator)
                self.tray.refresh()
                self.shell.icons.clear()
                self.tray.backend._icon.taskbar_created()
                self.assertEqual(self.tray.status()['indicator'], indicator)
                self.assertEqual(list(self.shell.icons.values()), [
                    dict(uCallbackMessage=1234, hIcon=handle, szTip='Proxy Workbench — ' + indicator)])

    def test_tooltip_uses_utf16_capacity_and_never_splits_a_surrogate_pair(self):
        text = pt.tray_title(dict(headline='a' + '🟢' * 90))
        self.assertTrue(text.endswith('🟢…'))
        self.assertLessEqual(len(text.encode('utf-16-le')), pt.TITLE_MAX * 2)
        self.assertNotIn('�', text)

    def test_exhaustion_late_broadcast_and_stop_with_pending_retry(self):
        self.tray.start(wait_s=2)
        for delay in tray_windows._RETRY_SECONDS:
            self.assertEqual(self.timers[-1].delay, delay)
            self.assertGreater(delay, 0)
            self.timers[-1].fire()
        self.assertEqual(len(self.timers), len(tray_windows._RETRY_SECONDS))
        self.assertFalse(self.tray.status()['running'])
        self.shell.online = True
        self.tray.backend._icon.taskbar_created()
        self.assertTrue(self.tray.status()['running'])
        self.shell.restart()
        self.tray.backend._icon.taskbar_created()
        pending = self.timers[-1]
        self.tray.stop()
        pending.cancel.assert_called_once()
        count = self.shell.Shell_NotifyIconW.call_count
        self.shell.online = True
        pending.fire()
        self.assertEqual(self.shell.Shell_NotifyIconW.call_count, count)
        self.assertFalse(self.shell.icons)
