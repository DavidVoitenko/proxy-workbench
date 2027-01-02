"""Compact native Windows fallback control window for Proxy Workbench."""

from __future__ import annotations

import ctypes as ct
import sys
import threading

__all__ = ['WINDOW_CLASS', 'ID_ACTIVATE', 'ID_GATEWAY', 'ID_AUTOSTART', 'ID_QUIT', 'ID_INTERNET', 'StatusWindow']
WINDOW_CLASS = 'ProxyWorkbenchStatusWindow'
ID_ACTIVATE, ID_GATEWAY, ID_AUTOSTART, ID_QUIT, ID_INTERNET = 101, 102, 103, 104, 105
_SLOTS = (
    (ID_ACTIVATE, ('activate',), 'Open Proxy Workbench'),
    # The first of these that the menu offers: during a pause "Turn on now" stands above "Disconnect".
    (ID_INTERNET, ('open-internet-start', 'open-internet-resume', 'open-internet-stop'), 'Internet'),
    (ID_GATEWAY, ('gateway-pause', 'gateway-resume'), 'Local gateway'),
    (ID_AUTOSTART, ('autostart',), 'Autostart'),
    (ID_QUIT, ('quit',), 'Quit'),
)
_ALLOWED = {cid: frozenset(actions) for cid, actions, _ in _SLOTS}
_ACTION_TO_ID = {action: cid for cid, actions, _ in _SLOTS for action in actions}
_STYLE = 0x00C00000 | 0x00080000 | 0x00020000 | 0x02000000  # CAPTION | SYSMENU | MINIMIZEBOX | CLIPCHILDREN
WS_CHILD, WS_VISIBLE, WS_TABSTOP, WS_EX_APPWINDOW = 0x40000000, 0x10000000, 0x00010000, 0x00040000
BS_PUSHBUTTON, BS_DEFPUSHBUTTON, BN_CLICKED = 0, 1, 0
SW_MINIMIZE, SW_SHOWMINNOACTIVE, CW_USEDEFAULT = 6, 7, -0x80000000
WM_DESTROY, WM_SETFOCUS, WM_CLOSE, WM_SETFONT, WM_COMMAND = 0x0002, 0x0007, 0x0010, 0x0030, 0x0111
WM_APP_UPDATE, WM_APP_CLOSE = 0x8001, 0x8002
COLOR_BTNFACE, DEFAULT_GUI_FONT, IDC_ARROW, IDI_APPLICATION, ERROR_CLASS_ALREADY_EXISTS, TITLE_MAX = (
    15,
    17,
    32512,
    32512,
    1410,
    127,
)
_CLIENT_W, _PAD, _BTN_H, _BTN_GAP = 320, 16, 32, 10
_CLIENT_H = _PAD * 2 + _BTN_H * len(_SLOTS) + _BTN_GAP * (len(_SLOTS) - 1)
_PTR_MASK = (1 << (ct.sizeof(ct.c_void_p) * 8)) - 1
_DARK, WM_CTLCOLORBTN, DWMWA_USE_IMMERSIVE_DARK_MODE = 0x00120C08, 0x0135, 20     # #080c12 as a COLORREF
_WIN32, _CLASS_REFS, _CLASS_LOCK, _WINDOWS = None, 0, threading.Lock(), {}


def _clean_text(value, fallback=''):
    return (
        str('' if value is None else value)
        .replace('\x00', ' ')
        .replace('\r', ' ')
        .replace('\n', ' ')
        .strip()[:TITLE_MAX]
        or fallback
    )


def _slots_from_items(items):
    slots, seen = {cid: (default, '', False) for cid, _, default in _SLOTS}, set()
    for item in items or ():
        if not isinstance(item, dict) or item.get('separator'):
            continue
        action = str(item.get('action') or '')
        cid = _ACTION_TO_ID.get(action)
        if cid is None:
            continue
        enabled = bool(item.get('enabled', False)) and action in _ALLOWED[cid]
        if cid not in seen or (enabled and not slots[cid][2]):
            slots[cid] = (_clean_text(item.get('label'), slots[cid][0]), action, enabled)
            seen.add(cid)
    return slots


def _load_win32():
    global _WIN32
    with _CLASS_LOCK:
        if _WIN32 is not None:
            return _WIN32
        ptr, wp, lp, u, i, d, atom, wcs = (
            ct.c_void_p,
            ct.c_size_t,
            ct.c_ssize_t,
            ct.c_uint,
            ct.c_int,
            ct.c_uint32,
            ct.c_uint16,
            ct.c_wchar_p,
        )
        wndproc_t = ct.WINFUNCTYPE(lp, ptr, u, wp, lp)
        POINT = type('POINT', (ct.Structure,), {'_fields_': [('x', ct.c_int32), ('y', ct.c_int32)]})
        RECT = type(
            'RECT',
            (ct.Structure,),
            {
                '_fields_': [
                    ('left', ct.c_int32),
                    ('top', ct.c_int32),
                    ('right', ct.c_int32),
                    ('bottom', ct.c_int32),
                ]
            },
        )
        MSG = type(
            'MSG',
            (ct.Structure,),
            {
                '_fields_': [
                    ('hwnd', ptr),
                    ('message', u),
                    ('wParam', wp),
                    ('lParam', lp),
                    ('time', d),
                    ('pt', POINT),
                ]
            },
        )
        WNDCLASSEXW = type(
            'WNDCLASSEXW',
            (ct.Structure,),
            {
                '_fields_': [
                    ('cbSize', u),
                    ('style', u),
                    ('lpfnWndProc', wndproc_t),
                    ('cbClsExtra', i),
                    ('cbWndExtra', i),
                    ('hInstance', ptr),
                    ('hIcon', ptr),
                    ('hCursor', ptr),
                    ('hbrBackground', ptr),
                    ('lpszMenuName', wcs),
                    ('lpszClassName', wcs),
                    ('hIconSm', ptr),
                ]
            },
        )
        u32 = ct.WinDLL('user32.dll', winmode=0x800, use_last_error=True)
        k32, g32 = (
            ct.WinDLL('kernel32.dll', winmode=0x800, use_last_error=True),
            ct.WinDLL('gdi32.dll', winmode=0x800),
        )
        for fn, args, res in (
            (k32.GetModuleHandleW, [wcs], ptr),
            (g32.GetStockObject, [i], ptr),
            (g32.CreateSolidBrush, [d], ptr),
            (u32.RegisterClassExW, [ct.POINTER(WNDCLASSEXW)], atom),
            (u32.UnregisterClassW, [wcs, ptr], i),
            (u32.LoadCursorW, [ptr, ptr], ptr),
            (u32.LoadIconW, [ptr, ptr], ptr),
            (u32.AdjustWindowRectEx, [ct.POINTER(RECT), d, i, d], i),
            (u32.CreateWindowExW, [d, wcs, wcs, d, i, i, i, i, ptr, ptr, ptr, ptr], ptr),
            (u32.DestroyWindow, [ptr], i),
            (u32.ShowWindow, [ptr, i], i),
            (u32.SetWindowTextW, [ptr, wcs], i),
            (u32.EnableWindow, [ptr, i], i),
            (u32.IsWindow, [ptr], i),
            (u32.IsWindowEnabled, [ptr], i),
            (u32.GetParent, [ptr], ptr),
            (u32.GetDlgCtrlID, [ptr], i),
            (u32.SetFocus, [ptr], ptr),
            (u32.SendMessageW, [ptr, u, wp, lp], lp),
            (u32.PostMessageW, [ptr, u, wp, lp], i),
            (u32.PostQuitMessage, [i], None),
            (u32.GetMessageW, [ct.POINTER(MSG), ptr, u, u], i),
            (u32.IsDialogMessageW, [ptr, ct.POINTER(MSG)], i),
            (u32.TranslateMessage, [ct.POINTER(MSG)], i),
            (u32.DispatchMessageW, [ct.POINTER(MSG)], lp),
            (u32.DefWindowProcW, [ptr, u, wp, lp], lp),
        ):
            fn.argtypes, fn.restype = args, res

        @wndproc_t
        def wndproc(hwnd, msg, wparam, lparam):
            owner = _WINDOWS.get(int(hwnd or 0))
            return (
                owner._on_message(int(hwnd or 0), msg, wparam, lparam)
                if owner is not None
                else u32.DefWindowProcW(hwnd, msg, wparam, lparam)
            )

        _WIN32 = type(
            '_W32',
            (),
            dict(u32=u32, k32=k32, g32=g32, RECT=RECT, MSG=MSG, WNDCLASSEXW=WNDCLASSEXW, wndproc=wndproc,
                 brush=int(g32.CreateSolidBrush(_DARK) or 0)),
        )()
        return _WIN32


def _acquire_class(w32):
    global _CLASS_REFS
    hinst = w32.k32.GetModuleHandleW(None)
    with _CLASS_LOCK:
        if _CLASS_REFS == 0:
            icon = w32.u32.LoadIconW(None, ct.c_void_p(IDI_APPLICATION))
            wc = w32.WNDCLASSEXW(
                cbSize=ct.sizeof(w32.WNDCLASSEXW),
                lpfnWndProc=w32.wndproc,
                hInstance=hinst,
                hIcon=icon,
                hCursor=w32.u32.LoadCursorW(None, ct.c_void_p(IDC_ARROW)),
                hbrBackground=ct.c_void_p(w32.brush or COLOR_BTNFACE + 1),
                lpszClassName=WINDOW_CLASS,
                hIconSm=icon,
            )
            if (
                not w32.u32.RegisterClassExW(ct.byref(wc))
                and (err := ct.get_last_error()) != ERROR_CLASS_ALREADY_EXISTS
            ):
                raise OSError(err, 'RegisterClassExW failed')
        _CLASS_REFS += 1
    return hinst


def _release_class(w32, hinst):
    global _CLASS_REFS
    with _CLASS_LOCK:
        if _CLASS_REFS > 0:
            _CLASS_REFS -= 1
            if _CLASS_REFS == 0:
                w32.u32.UnregisterClassW(WINDOW_CLASS, hinst)


def _darken(hwnd, buttons=()):
    """The frame and the buttons in the dark look of the system. An older Windows keeps its own."""
    try:
        yes = ct.c_int(1)
        ct.WinDLL('dwmapi.dll', winmode=0x800).DwmSetWindowAttribute(
            ct.c_void_p(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE, ct.byref(yes), ct.sizeof(yes))
        theme = ct.WinDLL('uxtheme.dll', winmode=0x800).SetWindowTheme
        for button in buttons:
            theme(ct.c_void_p(button), ct.c_wchar_p('DarkMode_Explorer'), None)
    except (OSError, AttributeError):
        pass


class StatusWindow:
    """Native Win32 fallback window displaying the fixed tray actions."""

    def __init__(self, dispatch):
        if not callable(dispatch):
            raise TypeError('dispatch must be callable')
        self._dispatch, self._lock, self._ready = dispatch, threading.Lock(), threading.Event()
        self._hwnd, self._buttons, self._title, self._slots = 0, {}, 'Proxy Workbench', _slots_from_items(())
        self._thread, self._closed, self._w32 = None, False, None

    @property
    def hwnd(self) -> int:
        with self._lock:
            return int(self._hwnd)

    def update(self, title, items):
        clean_title, slots, start = _clean_text(title, 'Proxy Workbench'), _slots_from_items(items), None
        with self._lock:
            if self._closed:
                return
            self._title, self._slots = clean_title, slots
            if self._thread is None and sys.platform == 'win32' and hasattr(ct, 'WinDLL'):
                self._ready.clear()
                start = self._thread = threading.Thread(target=self._run, name='pw-status-window', daemon=True)
            hwnd, w32 = self._hwnd, self._w32
        if start is not None:
            start.start()
            self._ready.wait(timeout=5.0)
        elif hwnd and w32 is not None:
            w32.u32.PostMessageW(hwnd, WM_APP_UPDATE, 0, 0)

    def close(self, timeout=5.0):
        cur = threading.current_thread()
        with self._lock:
            self._closed = True
            thread, hwnd, w32 = self._thread, self._hwnd, self._w32
        if thread is not None and hwnd == 0 and thread is not cur:
            self._ready.wait(timeout=timeout)
            with self._lock:
                hwnd, w32 = self._hwnd, self._w32
        if hwnd and w32 is not None:
            w32.u32.PostMessageW(hwnd, WM_APP_CLOSE, 0, 0)
        if thread is not None and thread is not cur:
            thread.join(timeout=timeout)
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._hwnd, self._thread = 0, None
                self._buttons.clear()

    def _run(self):
        w32 = hinst = None
        acquired, hwnd = False, 0
        try:
            w32 = _load_win32()
            hinst, acquired = _acquire_class(w32), True
            rect = w32.RECT(0, 0, _CLIENT_W, _CLIENT_H)
            w32.u32.AdjustWindowRectEx(ct.byref(rect), _STYLE, 0, WS_EX_APPWINDOW)
            hwnd = int(
                w32.u32.CreateWindowExW(
                    WS_EX_APPWINDOW,
                    WINDOW_CLASS,
                    'Proxy Workbench',
                    _STYLE,
                    CW_USEDEFAULT,
                    CW_USEDEFAULT,
                    rect.right - rect.left,
                    rect.bottom - rect.top,
                    None,
                    None,
                    hinst,
                    None,
                )
                or 0
            )
            if not hwnd:
                raise OSError(ct.get_last_error(), 'CreateWindowExW failed')
            font, buttons = int(w32.g32.GetStockObject(DEFAULT_GUI_FONT) or 0), {}
            for idx, (cid, _, default) in enumerate(_SLOTS):
                bstyle = (
                    WS_CHILD
                    | WS_VISIBLE
                    | WS_TABSTOP
                    | (BS_DEFPUSHBUTTON if cid == ID_ACTIVATE else BS_PUSHBUTTON)
                )
                btn = int(
                    w32.u32.CreateWindowExW(
                        0,
                        'BUTTON',
                        default,
                        bstyle,
                        _PAD,
                        _PAD + idx * (_BTN_H + _BTN_GAP),
                        _CLIENT_W - _PAD * 2,
                        _BTN_H,
                        hwnd,
                        ct.c_void_p(cid),
                        hinst,
                        None,
                    )
                    or 0
                )
                if not btn:
                    raise OSError(ct.get_last_error(), 'CreateWindowExW BUTTON failed')
                if font:
                    w32.u32.SendMessageW(btn, WM_SETFONT, font, 1)
                buttons[cid] = btn
            _darken(hwnd, buttons.values())
            _WINDOWS[hwnd] = self
            with self._lock:
                self._w32, self._buttons, self._hwnd, closed = w32, buttons, hwnd, self._closed
            if closed:
                return
            self._apply_state(hwnd)
            w32.u32.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)
            self._ready.set()
            msg = w32.MSG()
            while w32.u32.GetMessageW(ct.byref(msg), None, 0, 0) > 0:
                if not w32.u32.IsDialogMessageW(hwnd, ct.byref(msg)):
                    w32.u32.TranslateMessage(ct.byref(msg))
                    w32.u32.DispatchMessageW(ct.byref(msg))
        finally:
            if hwnd:
                _WINDOWS.pop(hwnd, None)
                if w32 is not None and w32.u32.IsWindow(hwnd):
                    w32.u32.DestroyWindow(hwnd)
            with self._lock:
                self._hwnd = 0
                self._buttons.clear()
                if self._thread is threading.current_thread():
                    self._thread = None
            if acquired and w32 is not None:
                _release_class(w32, hinst)
            self._ready.set()

    def _apply_state(self, hwnd):
        with self._lock:
            w32, title, slots, buttons = self._w32, self._title, dict(self._slots), dict(self._buttons)
        if w32 is None or not hwnd or not w32.u32.IsWindow(hwnd):
            return
        w32.u32.SetWindowTextW(hwnd, title)
        for cid, _, _ in _SLOTS:
            btn, (label, _, enabled) = buttons.get(cid), slots[cid]
            if btn and w32.u32.IsWindow(btn):
                w32.u32.SetWindowTextW(btn, label)
                w32.u32.EnableWindow(btn, int(enabled))

    def _focus_first_enabled(self):
        with self._lock:
            w32, slots, buttons = self._w32, dict(self._slots), dict(self._buttons)
        for cid, _, _ in _SLOTS:
            btn = buttons.get(cid)
            if w32 is not None and btn and slots[cid][2] and w32.u32.IsWindowEnabled(btn):
                w32.u32.SetFocus(btn)
                return

    def _on_command(self, hwnd, wparam, lparam):
        cid, src = wparam & 0xFFFF, int(lparam) & _PTR_MASK
        if ((wparam >> 16) & 0xFFFF) != BN_CLICKED or cid not in _ALLOWED or not src:
            return 0
        with self._lock:
            if self._closed or hwnd != self._hwnd or self._buttons.get(cid) != src:
                return 0
            w32, (_, action, enabled) = self._w32, self._slots[cid]
        if w32 is None or not enabled or action not in _ALLOWED[cid]:
            return 0
        u32 = w32.u32
        if (
            u32.IsWindow(src)
            and u32.IsWindowEnabled(src)
            and int(u32.GetParent(src) or 0) == hwnd
            and u32.GetDlgCtrlID(src) == cid
        ):
            self._dispatch(action)
        return 0

    def _on_message(self, hwnd, msg, wparam, lparam):
        w32 = self._w32
        if msg == WM_APP_UPDATE:
            self._apply_state(hwnd)
            return 0
        if msg == WM_APP_CLOSE and w32 is not None:
            w32.u32.DestroyWindow(hwnd)
            return 0
        if msg == WM_CLOSE and w32 is not None:
            w32.u32.ShowWindow(hwnd, SW_MINIMIZE)
            return 0
        if msg == WM_COMMAND:
            return self._on_command(hwnd, wparam, lparam)
        if msg == WM_CTLCOLORBTN and w32 is not None and w32.brush:
            return w32.brush            # The corners around a button.
        if msg == WM_SETFOCUS:
            self._focus_first_enabled()
            return 0
        if msg == WM_DESTROY and w32 is not None:
            w32.u32.PostQuitMessage(0)
            return 0
        return w32.u32.DefWindowProcW(hwnd, msg, wparam, lparam) if w32 is not None else 0
