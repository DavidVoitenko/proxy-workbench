"""Give the settings of the computer back before Windows signs the person out, restarts or turns off.

Windows simply ends a program that has no window then. The system proxy would go on pointing at a port that is no longer
there, and after the next start no browser would be online until the application is opened again. The hidden window here
is asked first, and Windows waits some seconds until it has answered.

The launcher of a packed program has such a window too. It ends the application one second after it has heard of the end
of the session, so this process asks Windows to be told before it. The watching process of the proxy hears of it later
as well and still helps when the time here was not enough.
"""
from __future__ import annotations

from contextlib import suppress
import ctypes as c
from ctypes import wintypes as w
import threading
import time

from proxy_workbench.base.i18n import tr


WINDOW = 'ProxyWorkbenchSessionEnd'
THREAD = 'windows-session-end'
#: Windows calls a program stuck after five seconds and offers to end it.
SECONDS = 4.0
_SYSTEM32 = 0x800
_FIRST = 0x3FF                      # The highest level that is not kept for the system. Others have 0x280.
_QUERY, _END = 0x0011, 0x0016       # WM_QUERYENDSESSION, WM_ENDSESSION


class SessionEnd:
    """One window for the whole process, from the first call of `watch` until the process ends."""

    def __init__(self):
        self._lock, self._thread, self._then = threading.Lock(), None, None

    def watch(self, then=None):
        """`then` gets the seconds that are left once the settings are back, for the ordinary exit."""
        with self._lock:
            self._then = then or self._then
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name=THREAD, daemon=True)
                self._thread.start()

    def heard(self, message, sure):
        """The answer to a message of Windows, or None when it is not about the session."""
        if message == _QUERY:
            return 1                # Never in the way. Another program can still stop it, so nothing changes yet.
        if message != _END:
            return None
        if sure:
            self.leave()
        return 0                    # From here on Windows may end the process at any moment.

    def leave(self):
        from . import system_proxy_runtime
        end = time.monotonic() + SECONDS
        with suppress(Exception):
            system_proxy_runtime.leave()
        if self._then is not None:
            with suppress(Exception):
                self._then(max(.5, end - time.monotonic()))

    def _run(self):
        with suppress(OSError, AttributeError, ValueError):     # Without the window everything else works as before.
            self._listen()

    def _listen(self):
        user = c.WinDLL('user32.dll', use_last_error=True, winmode=_SYSTEM32)
        kernel = c.WinDLL('kernel32.dll', use_last_error=True, winmode=_SYSTEM32)
        arguments = w.HWND, w.UINT, w.WPARAM, w.LPARAM
        procedure = c.WINFUNCTYPE(c.c_ssize_t, *arguments)

        class Class(c.Structure):
            """WNDCLASSW"""
            _fields_ = [('style', w.UINT), ('procedure', procedure), ('class_extra', c.c_int),
                        ('window_extra', c.c_int), ('instance', w.HINSTANCE), ('icon', w.HANDLE),
                        ('cursor', w.HANDLE), ('background', w.HANDLE), ('menu', w.LPCWSTR), ('name', w.LPCWSTR)]

        user.DefWindowProcW.argtypes, user.DefWindowProcW.restype = arguments, c.c_ssize_t
        user.RegisterClassW.argtypes, user.RegisterClassW.restype = [c.POINTER(Class)], w.ATOM
        user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, *(c.c_int,) * 4, w.HWND, w.HMENU,
                                         w.HINSTANCE, c.c_void_p]
        user.CreateWindowExW.restype = w.HWND
        user.ShutdownBlockReasonCreate.argtypes = [w.HWND, w.LPCWSTR]
        user.ShutdownBlockReasonDestroy.argtypes = [w.HWND]
        user.GetMessageW.argtypes, user.GetMessageW.restype = [c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT], c.c_int
        user.DispatchMessageW.argtypes, user.DispatchMessageW.restype = [c.POINTER(w.MSG)], c.c_ssize_t
        kernel.GetModuleHandleW.argtypes, kernel.GetModuleHandleW.restype = [w.LPCWSTR], w.HMODULE
        kernel.SetProcessShutdownParameters.argtypes = [w.DWORD, w.DWORD]
        reason = tr('Возвращает настройки интернета', 'Giving your internet settings back')

        def receive(window, message, first, second):
            if message == _QUERY:
                user.ShutdownBlockReasonCreate(window, reason)      # What Windows shows if it takes longer.
            elif message == _END and not first:
                user.ShutdownBlockReasonDestroy(window)
            answer = self.heard(message, bool(first))
            return user.DefWindowProcW(window, message, first, second) if answer is None else answer

        instance = kernel.GetModuleHandleW(None)
        entry = Class(procedure=procedure(receive), instance=instance, name=WINDOW)
        if not user.RegisterClassW(c.byref(entry)):
            error = c.get_last_error()
            if error != 1410:       # ERROR_CLASS_ALREADY_EXISTS
                raise c.WinError(error)
        # An ordinary window that is never shown. One for messages only would not be asked.
        if not user.CreateWindowExW(0, WINDOW, WINDOW, 0, 0, 0, 0, 0, None, None, instance, None):
            raise c.WinError(c.get_last_error())
        kernel.SetProcessShutdownParameters(_FIRST, 0)
        message = w.MSG()
        while user.GetMessageW(c.byref(message), None, 0, 0) > 0:
            user.DispatchMessageW(c.byref(message))


SESSION = SessionEnd()
