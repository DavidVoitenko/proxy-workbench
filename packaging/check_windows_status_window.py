"""Inspect and click this process's Windows status controls."""

from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as wt
import os
import sys

WINDOW_CLASS = 'ProxyWorkbenchStatusWindow'
CONTROLS = (
    (101, ('activate',)),
    (102, ('gateway-pause', 'gateway-resume')),
    (103, ('autostart',)),
    (104, ('quit',)),
)
ACTIONS = {act for _, allowed in CONTROLS for act in allowed}
BM_CLICK, SMTO_ABORTIFHUNG, CLICK_TIMEOUT_MS = 0x00F5, 0x0002, 5000


class StatusControls:
    """Verify and invoke ProxyWorkbenchStatusWindow controls in this PID."""

    def __init__(self):
        if sys.platform != 'win32':
            raise RuntimeError('StatusControls requires Windows')
        self._u = ct.WinDLL('user32.dll', use_last_error=True, winmode=0x800)
        self._enum_proc = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
        h, u, lp, i = wt.HWND, wt.UINT, wt.LPWSTR, ct.c_int
        for name, args, res in (
            ('EnumWindows', [self._enum_proc, wt.LPARAM], wt.BOOL),
            ('GetDlgItem', [h, i], h),
            ('GetWindowThreadProcessId', [h, ct.POINTER(wt.DWORD)], wt.DWORD),
            ('GetClassNameW', [h, lp, i], i),
            ('GetWindowTextLengthW', [h], i),
            ('GetWindowTextW', [h, lp, i], i),
            ('IsWindowVisible', [h], wt.BOOL),
            ('IsWindowEnabled', [h], wt.BOOL),
            ('SendMessageTimeoutW', [h, u, wt.WPARAM, wt.LPARAM, u, u, ct.POINTER(ct.c_size_t)], wt.LPARAM),
        ):
            fn = getattr(self._u, name)
            fn.argtypes, fn.restype = args, res
        self._pid_value = os.getpid()

    def _pid(self, hwnd):
        pid = wt.DWORD()
        return pid.value if hwnd and self._u.GetWindowThreadProcessId(hwnd, ct.byref(pid)) else 0

    def _class_name(self, hwnd):
        buf = ct.create_unicode_buffer(256)
        return buf.value if self._u.GetClassNameW(hwnd, buf, len(buf)) else ''

    def _text(self, hwnd):
        buf = ct.create_unicode_buffer(max(self._u.GetWindowTextLengthW(hwnd), 0) + 1)
        self._u.GetWindowTextW(hwnd, buf, len(buf))
        return buf.value

    def _windows(self):
        found = []

        @self._enum_proc
        def collect(hwnd, _lparam):
            if hwnd and self._pid(hwnd) == self._pid_value and self._class_name(hwnd) == WINDOW_CLASS:
                found.append(hwnd)
            return True

        ct.set_last_error(0)
        if not self._u.EnumWindows(collect, 0):
            raise RuntimeError(f'EnumWindows failed (error {ct.get_last_error()})')
        return found

    def _control_ok(self, hwnd, cid, btn, label, enabled):
        return (
            bool(btn)
            and self._pid(hwnd) == self._pid_value
            and self._pid(btn) == self._pid_value
            and self._class_name(hwnd) == WINDOW_CLASS
            and self._u.GetDlgItem(hwnd, cid) == btn
            and self._class_name(btn).upper() == 'BUTTON'
            and bool(self._u.IsWindowVisible(hwnd))
            and bool(self._u.IsWindowEnabled(hwnd))
            and bool(self._u.IsWindowVisible(btn))
            and bool(self._u.IsWindowEnabled(btn)) is enabled
            and self._text(btn) == label
        )

    def _resolve(self, state):
        tray, menu = (state.get('tray'), state.get('menu')) if isinstance(state, dict) else (None, None)
        if (
            not isinstance(tray, dict)
            or tray.get('windows_controls') is not True
            or tray.get('issue') != 'explorer'
            or tray.get('running') is not False
            or not isinstance(menu, list)
        ):
            return None
        entries = {}
        for item in menu:
            if isinstance(item, dict) and not item.get('separator') and (act := item.get('action')) in ACTIONS:
                if act in entries or not isinstance(item.get('label'), str):
                    return None
                entries[act] = (item['label'], bool(item.get('enabled', True)))
        hwnds = self._windows()
        if len(hwnds) != 1 or not self._u.IsWindowVisible(hwnds[0]) or not self._u.IsWindowEnabled(hwnds[0]):
            return None
        from proxy_workbench.desktop import platform_tray

        hwnd, out = hwnds[0], {}
        if self._text(hwnd) != platform_tray.tray_title(state):
            return None
        for cid, allowed in CONTROLS:
            hits = [act for act in allowed if act in entries]
            if len(hits) != 1:
                return None
            label, enabled = entries[hits[0]]
            btn = self._u.GetDlgItem(hwnd, cid)
            if not self._control_ok(hwnd, cid, btn, label, enabled):
                return None
            out[hits[0]] = (hwnd, cid, btn, label, enabled)
        return out

    def matches(self, state) -> bool:
        return self._resolve(state) is not None

    def gone(self) -> bool:
        return not self._windows()

    def choose(self, state, action):
        controls = self._resolve(state)
        if not controls or action not in controls:
            raise RuntimeError(f'status control unavailable: {action}')
        hwnd, cid, btn, label, enabled = controls[action]
        if not enabled or not self._control_ok(hwnd, cid, btn, label, True):
            raise RuntimeError(f'status control disabled or changed: {action}')
        res = ct.c_size_t()
        ct.set_last_error(0)
        if not self._u.SendMessageTimeoutW(
            btn, BM_CLICK, 0, 0, SMTO_ABORTIFHUNG, CLICK_TIMEOUT_MS, ct.byref(res)
        ):
            raise RuntimeError(f'SendMessageTimeoutW failed for {action} (error {ct.get_last_error()})')
