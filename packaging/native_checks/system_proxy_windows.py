"""Switch the current user's real Windows proxy on a disposable GitHub machine and take it back.

Runs desktop sessions of Proxy Workbench against the real registry and WinINet.
The registry is read separately, the route is asked for in a fresh process, and
a WinINet client in another process has to reach the local gateway. The sessions
end normally, by TerminateProcess while active and right after the registry
commit, before WinINet was told, and by an edit from outside.
"""
from __future__ import annotations

from contextlib import suppress
import ctypes as c
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import LOCAL, require  # noqa: E402
from system_proxy_macos import MARKER, SITE, die, main  # noqa: E402

_SETTINGS = r'Software\Microsoft\Windows\CurrentVersion\Internet Settings'
_NAMES = ('ProxyEnable', 'ProxyServer', 'ProxyOverride')
_PER_CONNECTION, _FLAGS, _FLAGS_UI = 75, 1, 10
_DIRECT = 1


def parse_route(flags, server):
    """WinINet's manual proxy as scheme -> (host, port). Flag 2 means that it is on."""
    if not flags & 2 or not server:
        return {}
    routes = dict(re.findall(r'(https?)=([^;\s]+)', server)) or dict.fromkeys(('http', 'https'), server)
    return {scheme.upper(): (address.rpartition(':')[0], int(address.rpartition(':')[2]))
            for scheme, address in routes.items()}


class Windows:
    title = 'System proxy on Windows'
    platform = 'win32'
    interruptions = ('unannounced',)
    command = [sys.executable, '-B', str(Path(__file__).resolve())]

    @staticmethod
    def saved():
        import winreg
        state = {}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SETTINGS) as key:
            for name in _NAMES:
                try:
                    state[name] = list(winreg.QueryValueEx(key, name))
                except FileNotFoundError:
                    state[name] = None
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
        """Turn off automatic detection. The app leaves a connection that uses it alone.

        Windows turns it on for every new connection. A profile that never opened
        a WinINet connection has no connection settings, and gets plain ones.
        """
        found = flags, detect = json.loads(self._child('connection', ''))
        if flags != _DIRECT or detect:
            back = json.dumps([flags or _DIRECT, detect])
            machine.change('connection', None, [[*self.command, '--part', 'connection', back]], attempts=3)
            self._child('connection', json.dumps([_DIRECT, None if detect is None else 0]))
        return dict(connection_found=found)

    @staticmethod
    def variants(original, port):
        def manual(enabled, server):
            return dict(original, ProxyEnable=[enabled, 4], ProxyServer=[server, 1])

        return (('as found', original),
                ('off with an address', manual(0, 'http=old.invalid:3128;https=old.invalid:3128')),
                ('on', manual(1, f'{LOCAL}:{port}')))

    @staticmethod
    def edited(mine, port):
        return dict(mine, ProxyServer=[f'http={LOCAL}:{port};https={LOCAL}:{port}', 1])

    @staticmethod
    def interrupt(mode):
        from proxy_workbench.system_proxy_windows import _Native
        if mode == 'unannounced':
            # The commit is one registry transaction, so this is the only gap.
            _Native.notify = lambda self: die()

    @staticmethod
    def extra(port):
        return {}

    @classmethod
    def part(cls, name, value):
        return {'look': cls._look, 'put': cls._put, 'fetch': cls._fetch,
                'connection': cls._connection}[name](value)

    @staticmethod
    def _look(_):
        from proxy_workbench.system_proxy_windows import _Native
        with _Native().transaction(write=False) as transaction:
            print(json.dumps(transaction.lan()))
        return 0

    @staticmethod
    def _put(value):
        from proxy_workbench.system_proxy_windows import _Native
        import winreg
        state = json.loads(value)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SETTINGS, 0, winreg.KEY_SET_VALUE) as key:
            for name in _NAMES:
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
        from proxy_workbench import system_proxy_windows as win
        import winreg

        def saved(path, name):
            with suppress(FileNotFoundError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]

        native, items = win._Native(), (win._Option * 1)()
        options = win._Options(c.sizeof(win._Options), None, 1, 0, items)
        if not value:
            flags = 0
            if saved(_SETTINGS + r'\Connections', 'DefaultConnectionSettings') is not None:
                items[0].code, size = _FLAGS_UI, c.c_ulong(options.size)
                require(native.get_option(None, _PER_CONNECTION, c.byref(options), c.byref(size)),
                        'connection_unreadable')
                flags = items[0].value.number
            print(json.dumps([flags, saved(_SETTINGS, 'AutoDetect')]))
            return 0
        # The same call that Internet Options makes.
        flags, detect = json.loads(value)
        items[0].code, items[0].value.number = _FLAGS, flags
        require(native.set_option(None, _PER_CONNECTION, c.byref(options), options.size), 'connection_not_set')
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _SETTINGS, 0, winreg.KEY_SET_VALUE) as key:
            if detect is not None:
                winreg.SetValueEx(key, 'AutoDetect', 0, winreg.REG_DWORD, detect)
            else:
                with suppress(FileNotFoundError):
                    winreg.DeleteValue(key, 'AutoDetect')
        native.notify()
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
