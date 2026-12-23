"""Confirm and retry registration on pystray 0.19.5's existing Win32 window."""
from __future__ import annotations

import ctypes as ct
import threading

_RETRY_SECONDS = (0.5, 1, 2, 4, 6)


def _notify_icon(win32):
    notify = ct.WinDLL('shell32.dll', winmode=0x800).Shell_NotifyIconW
    notify.argtypes = [ct.c_uint, ct.POINTER(win32.NOTIFYICONDATAW)]
    notify.restype = ct.c_int
    return notify


class WindowsRegistration:
    """Keep the original HWND, callback message and menu across Explorer restarts.

    pystray already calls _show on TaskbarCreated. Its _message discards
    Shell_NotifyIconW's result. Replace just that method on this one icon,
    keeping pystray in charge of the window, image handles and event loop.
    """

    def __init__(self, icon):
        from pystray._util import win32

        self._win32 = win32
        self._notify = _notify_icon(win32)
        self._icon = icon
        self._changed = None
        self._lock = threading.RLock()
        self._closed = False
        self._registered = False
        self._timer = None
        self._fields = {}
        self._flags = 0
        self._attempt = 0
        icon._message = self._message

    def observe(self, changed):
        # The first NIM_ADD runs before pystray sets visible. Wait until it
        # can receive a new title/image before announcing readiness.
        with self._lock:
            if not self._closed:
                self._changed = changed
                changed(self._registered)

    def _send(self, code, flags=0, **fields):
        data = self._win32.NOTIFYICONDATAW(
            cbSize=ct.sizeof(self._win32.NOTIFYICONDATAW), hWnd=self._icon._hwnd,
            uID=id(self._icon), uFlags=flags, **fields)
        return bool(self._notify(code, ct.byref(data)))

    def _cancel(self):
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _register(self):
        win32 = self._win32
        # A duplicate broadcast or a delayed shell reply can leave the
        # original icon in place. Update it first using the same HWND + ID.
        success = (self._send(win32.NIM_MODIFY, self._flags, **self._fields)
                   or self._send(win32.NIM_ADD, self._flags, **self._fields))
        self._registered = success
        if success:
            self._cancel()
        elif self._timer is None and self._attempt < len(_RETRY_SECONDS):
            delay = _RETRY_SECONDS[self._attempt]
            self._attempt += 1
            self._timer = threading.Timer(delay, self._retry)
            self._timer.daemon = True
            self._timer.start()
        if self._changed is not None:
            self._changed(success)

    def _retry(self):
        with self._lock:
            if self._closed or self._timer is not threading.current_thread():
                return
            self._timer = None
            self._register()

    def check_registration(self):
        """Recover even if Explorer missed TaskbarCreated and the GUI is idle."""
        with self._lock:
            if self._closed or not self._fields or self._timer is not None:
                return
            if self._registered:
                # Check membership without replacing the image or the menu.
                if self._send(self._win32.NIM_MODIFY, self._win32.NIF_TIP,
                              szTip=self._fields['szTip']):
                    return
                self._attempt = 0
            # After the fast retries run out, make a single attempt per poll.
            self._register()

    def _message(self, code, flags=0, **fields):
        win32 = self._win32
        with self._lock:
            if code == win32.NIM_DELETE:
                self._cancel()
                self._registered = False
                self._fields.clear()
                self._send(code)
            elif self._closed:
                return
            elif code == win32.NIM_ADD:
                self._flags, self._fields = flags, fields
                if self._timer is None:
                    self._attempt = 0
                self._register()
            elif code == win32.NIM_MODIFY:
                # A changed image releases the previous HICON. Keep only
                # current registration fields, never replay a balloon.
                updates = {k: v for k, v in fields.items() if k in self._fields}
                self._fields.update(updates)
                if self._registered and not self._send(code, flags, **fields):
                    self._attempt = 0
                    self._register()
                elif not self._registered and updates and self._timer is None:
                    # Explorer can miss its broadcast during a long restart.
                    # A new title or image gets one try with the complete
                    # current icon, without restarting an exhausted timer loop.
                    self._register()
            else:
                self._send(code, flags, **fields)

    def close(self):
        with self._lock:
            self._closed = True
            self._cancel()
