"""Switch the current user's real Windows proxy on a disposable GitHub machine and take it back.

Runs desktop sessions of Proxy Workbench against the real registry and WinINet.
The registry and "Automatically detect settings" are read separately, the route
is asked for in a fresh process, and a WinINet client in another process has to
reach the local gateway. The sessions start with detection on, as Windows sets
it, and off. They end normally, by TerminateProcess while active, at a sign-out
of Windows, right after the registry commit before WinINet was told, and after
that but before detection was turned off, and by an edit from outside.
"""
from __future__ import annotations

from contextlib import suppress
import ctypes as c
import json
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import LOCAL, require  # noqa: E402
from system_proxy_macos import MARKER, SITE, die, main  # noqa: E402

_SETTINGS = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
_NAMES = ('ProxyEnable', 'ProxyServer', 'ProxyOverride')
_DETECT = 'AutoDetect'              # both the flag of the connection and the registry entry beside it
_PER_CONNECTION, _FLAGS, _FLAGS_UI = 75, 1, 10
_DIRECT, _PROXY, _DETECTING = 1, 2, 8


def parse_route(flags, server):
    """WinINet's manual proxy as scheme -> (host, port). Flag 2 means that it is on."""
    if not flags & 2 or not server:
        return {}
    routes = dict(re.findall(r'(https?)=([^;\s]+)', server)) or dict.fromkeys(('http', 'https'), server)
    return {scheme.upper(): (address.rpartition(':')[0], int(address.rpartition(':')[2]))
            for scheme, address in routes.items()}


def _connection(code, number=0):
    from proxy_workbench.network import system_proxy_windows as win
    items = (win._Option * 1)()
    items[0].code, items[0].value.number = code, number
    return win._Native(), items, win._Options(c.sizeof(win._Options), None, 1, 0, items)


def end_session(*processes, leaves=False):
    """Send what Windows sends at sign-out, restart and shutdown, and wait for the answers like Windows.

    With `leaves` the program may already be gone instead of answering the last message.
    """
    from ctypes import wintypes as w
    from proxy_workbench.network.session_end_windows import WINDOW
    user, window, owner = c.WinDLL('user32', use_last_error=True), None, w.DWORD()
    user.FindWindowExW.argtypes, user.FindWindowExW.restype = [w.HWND, w.HWND, w.LPCWSTR, w.LPCWSTR], w.HWND
    user.GetWindowThreadProcessId.argtypes = [w.HWND, c.POINTER(w.DWORD)]
    user.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT, c.POINTER(c.c_size_t)]
    user.SendMessageTimeoutW.restype = c.c_ssize_t
    deadline = time.monotonic() + 5.0
    while True:
        window = None
        while window := user.FindWindowExW(None, window, WINDOW, None):
            user.GetWindowThreadProcessId(window, c.byref(owner))
            if owner.value in processes:
                break
        if window or time.monotonic() >= deadline:
            break
        time.sleep(0.05)
    require(window, 'nobody_listens_for_the_sign_out', str(processes))
    for message, sure, expected in ((0x11, 0, 1), (0x16, 1, 0)):        # WM_QUERYENDSESSION, WM_ENDSESSION
        answer = c.c_size_t()
        sent = user.SendMessageTimeoutW(window, message, sure, 0x80000000, 2, 5000, c.byref(answer))
        require(sent and answer.value == expected or leaves and sure, 'sign_out_not_answered',
                f'{message:#x}: {answer.value}, error {c.get_last_error()}')


def _flags():
    """What Internet Options shows for the LAN connection."""
    native, items, options = _connection(_FLAGS_UI)
    size = c.c_ulong(options.size)
    require(native.get_option(None, _PER_CONNECTION, c.byref(options), c.byref(size)), 'connection_unreadable')
    return items[0].value.number


def _set_flags(flags):
    """The same call that Internet Options makes."""
    native, _, options = _connection(_FLAGS, flags)
    require(native.set_option(None, _PER_CONNECTION, c.byref(options), options.size), 'connection_not_set')


class Windows:
    title = 'System proxy on Windows'
    platform = 'win32'
    interruptions = ('unannounced', 'announced')
    farewells = ('sign-out',)
    say_goodbye = staticmethod(end_session)
    command = [sys.executable, '-B', str(Path(__file__).resolve())]

    @staticmethod
    def saved():
        """The registry values with their types, and whether WinINet detects settings automatically."""
        import winreg
        state = {'detects': bool(_flags() & _DETECTING)}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SETTINGS) as key:
            for name in (*_NAMES, _DETECT):
                try:
                    state[name] = list(winreg.QueryValueEx(key, name))
                except FileNotFoundError:
                    state[name] = None
        if state['detects'] and state[_DETECT] == [1, winreg.REG_DWORD]:
            state[_DETECT] = None       # Windows may add the entry that only repeats the flag.
        return state

    def _child(self, *part):
        done = subprocess.run([*self.command, '--part', *part], capture_output=True, text=True, timeout=40)
        require(done.returncode == 0, part[0] + '_failed', done.stdout + done.stderr[-1500:])
        return done.stdout

    def active(self):
        # A running process may keep an older route. A new one shows what applications get.
        return parse_route(*json.loads(self._child('look', '')))

    def undo(self, state):
        return [[*self.command, '--part', 'put', json.dumps(state)]]

    def put(self, state):
        self._child('put', json.dumps(state))

    def fetch(self):
        require(self._child('fetch', '').strip() == MARKER, 'http_not_through_gateway')

    def prepare(self, machine):
        """Report how the connection was found. A profile that never opened a WinINet connection has
        no connection settings. The app leaves it alone, so it gets the usual ones of Windows."""
        found = flags, detect = json.loads(self._child('connection', ''))
        if not flags:
            back = json.dumps([_DIRECT, detect])
            machine.change('connection', None, [[*self.command, '--part', 'connection', back]], attempts=3)
            self._child('connection', json.dumps([_DIRECT | _DETECTING, detect]))
        return dict(connection_found=found)

    @staticmethod
    def variants(original, port):
        def manual(detects, enabled, server):
            return dict(original, detects=detects, AutoDetect=None,
                        ProxyEnable=[enabled, 4], ProxyServer=[server, 1])

        old = 'http=old.invalid:3128;https=old.invalid:3128'
        return (('as found', original),
                ('off with an address, detection on', manual(True, 0, old)),
                ('off with an address, detection off', manual(False, 0, old)),
                ('off with IPv6, detection on', manual(True, 0, '[2001:0DB8::5]:3128')),
                ('on, detection on', manual(True, 1, f'{LOCAL}:{port}')))

    @staticmethod
    def edited(mine, port):
        return dict(mine, ProxyServer=[f'http={LOCAL}:{port};https={LOCAL}:{port}', 1])

    @staticmethod
    def interrupt(mode):
        from proxy_workbench.network.system_proxy_windows import _Native
        notify = _Native.notify
        if mode == 'unannounced':
            _Native.notify = lambda self: die()
        elif mode == 'announced':
            # With detection on, it is still on here and has to be off a moment later.
            _Native.notify = lambda self: (notify(self), die())

    @staticmethod
    def extra(port):
        """A session that is not interrupted turns detection off. Seen by WinINet and by the saved entry."""
        from proxy_workbench.network import system_proxy as sp, system_proxy_windows as win
        def entry():
            with win._Native().transaction(write=False) as transaction:
                return transaction.read(_DETECT) is not None

        def left(expected):
            found = operations.remains(before.fields, port)[1]
            require(found == expected, 'leftover_not_recognized', f'{found} instead of {expected}')

        operations, target = win.Operations(), sp.Windows.target(port)
        before, entries = operations.read(), [entry()]
        require(_DETECT in before.fields, 'detection_not_on_for_the_last_part', json.dumps(before.fields))
        require(operations.compare_exchange(before, target), 'detection_write_refused')
        try:
            during = Windows.saved()
            entries.append(entry())
            left('active')
            require(not during['detects'] and during[_DETECT] in (None, [0, 4]), 'detection_still_on',
                    json.dumps(during))
        finally:
            require(operations.compare_exchange(operations.read(), before.fields), 'detection_not_restored')
        require(sp.Windows.same(operations.read().fields, before.fields), 'detection_lost')
        left('none')
        # Not documented, so the report tells whether Windows keeps the registry entry by itself.
        return dict(detection=True, detection_entry=[*entries, entry()])

    @classmethod
    def part(cls, name, value):
        return {'look': cls._look, 'put': cls._put, 'fetch': cls._fetch,
                'connection': cls._connection}[name](value)

    @staticmethod
    def _look(_):
        from proxy_workbench.network.system_proxy_windows import _Native
        with _Native().transaction(write=False) as transaction:
            print(json.dumps(transaction.lan()))
        return 0

    @staticmethod
    def _put(value):
        from proxy_workbench.network.system_proxy_windows import _Native
        import winreg
        state = json.loads(value)
        # The flag first: this call may rewrite the values below.
        enabled = state['ProxyEnable'] is not None and state['ProxyEnable'][0]
        _set_flags(_DIRECT | (_PROXY if enabled else 0) | (_DETECTING if state['detects'] else 0))
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SETTINGS, 0, winreg.KEY_SET_VALUE) as key:
            for name in (*_NAMES, _DETECT):
                if state[name] is not None:
                    data, kind = state[name]
                    winreg.SetValueEx(key, name, 0, kind, data)
                    continue
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
        _Native().notify()
        return 0

    @staticmethod
    def _connection(value):
        """Print or set the flags of the default connection and the separate AutoDetect value."""
        from proxy_workbench.network.system_proxy_windows import _Native
        import winreg

        def saved(path, name):
            with suppress(FileNotFoundError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]

        if not value:
            known = saved(_SETTINGS + r'\Connections', 'DefaultConnectionSettings') is not None
            print(json.dumps([_flags() if known else 0, saved(_SETTINGS, _DETECT)]))
            return 0
        flags, detect = json.loads(value)
        _set_flags(flags)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SETTINGS, 0, winreg.KEY_SET_VALUE) as key:
            if detect is not None:
                winreg.SetValueEx(key, _DETECT, 0, winreg.REG_DWORD, detect)
            else:
                with suppress(FileNotFoundError):
                    winreg.DeleteValue(key, _DETECT)
        _Native().notify()
        return 0

    @staticmethod
    def _fetch(_):
        """A plain WinINet client with the user's own settings."""
        from ctypes import wintypes as w
        inet = c.WinDLL('wininet', use_last_error=True)
        inet.InternetOpenW.argtypes = [w.LPCWSTR, w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD]
        inet.InternetOpenUrlW.argtypes = [c.c_void_p, w.LPCWSTR, w.LPCWSTR, w.DWORD, w.DWORD, c.c_void_p]
        inet.InternetReadFile.argtypes = [c.c_void_p, c.c_void_p, w.DWORD, c.c_void_p]
        inet.InternetOpenW.restype = inet.InternetOpenUrlW.restype = c.c_void_p
        session = inet.InternetOpenW('proxy-workbench-native-check', 0, None, None, 0)  # PRECONFIG
        require(session, 'wininet_unavailable', str(c.get_last_error()))
        fresh = 0x80000000 | 0x04000000  # RELOAD, NO_CACHE_WRITE
        reply = inet.InternetOpenUrlW(session, f'http://{SITE}/', None, 0, fresh, None)
        require(reply, 'wininet_request_failed', str(c.get_last_error()))
        data, size = c.create_string_buffer(256), w.DWORD()
        require(inet.InternetReadFile(reply, data, len(data), c.byref(size)), 'wininet_read_failed',
                str(c.get_last_error()))
        print(data.raw[:size.value].decode('ascii', 'replace'))
        # The gateway refuses this one. The check only looks for its CONNECT request.
        inet.InternetOpenUrlW(session, f'https://{SITE}/', None, 0, fresh, None)
        return 0


if __name__ == '__main__':
    raise SystemExit(main(Windows))
