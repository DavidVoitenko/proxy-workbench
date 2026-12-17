"""Exercise Windows login and tray recovery in a disposable Explorer session."""
from __future__ import annotations

import argparse
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
import webbrowser

ROOT = Path(__file__).resolve().parents[1]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait(message, probe, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = probe()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError(message)


class MemoryRun:
    """The worker has no access to the user's Run key through winreg."""

    HKEY_CURRENT_USER, KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ = 1, 1, 2, 1
    line = None

    def OpenKey(self, root, path, *args):
        require(root == self.HKEY_CURRENT_USER and path == r'Software\Microsoft\Windows\CurrentVersion\Run',
                'unexpected registry key')
        return self

    CreateKeyEx = OpenKey

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.Close()

    def Close(self):
        pass

    def QueryValueEx(self, key, name):
        require(key is self and name == 'ProxyWorkbench', 'unexpected login item')
        if self.line is None:
            raise FileNotFoundError
        return self.line, self.REG_SZ

    def SetValueEx(self, key, name, reserved, kind, value):
        require(key is self and name == 'ProxyWorkbench' and kind == self.REG_SZ, 'unexpected Run value')
        self.line = value

    def DeleteValue(self, key, name):
        self.QueryValueEx(key, name)
        self.line = None


def profile(home):
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('PROXY_WORKBENCH_', 'PYSTRAY_', 'PYTHON', 'XDG_'))}
    for key, path in dict(HOME=home, USERPROFILE=home, APPDATA=home / 'Roaming',
                          LOCALAPPDATA=home / 'Local', TEMP=home / 'Temp',
                          TMP=home / 'Temp', TMPDIR=home / 'Temp').items():
        path.mkdir(exist_ok=True)
        env[key] = str(path)
    env.update(HOMEDRIVE=home.drive, HOMEPATH=str(home)[len(home.drive):],
               PROXY_WORKBENCH_LANG='en', PROXY_WORKBENCH_SYSTEM_PROXY='0',
               PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
    return env


class NativeTray:
    """Read the actual HMENU. Only the test icon's HWND receives messages."""

    def __init__(self):
        from pystray import Icon
        from pystray._util import win32
        self.win32 = win32
        self.icon, = Icon._HWND_TO_ICON.values()
        self.hwnd = self.icon._hwnd
        self.data = win32.NOTIFYICONDATAW(cbSize=ct.sizeof(win32.NOTIFYICONDATAW),
                                          hWnd=self.hwnd, uID=id(self.icon))
        self.info = ct.WinDLL('user32.dll', winmode=0x800).GetMenuItemInfoW
        self.info.argtypes = [wt.HMENU, wt.UINT, wt.BOOL, win32.LPMENUITEMINFO]
        self.info.restype = wt.BOOL

    def shell(self, code):
        # An idempotent update tests membership, including icons in overflow.
        if code == self.win32.NIM_MODIFY:
            self.data.uFlags = self.win32.NIF_TIP
            self.data.szTip = self.icon.title
        return bool(self.win32.Shell_NotifyIcon(code, ct.byref(self.data)))

    def post(self, message, wparam=0, lparam=0):
        require(self.win32.PostMessage(self.hwnd, message, wparam, lparam), 'PostMessageW failed')

    def recover(self):
        w = self.win32
        require(self.shell(w.NIM_DELETE), 'Explorer did not contain the test icon')
        require(not self.shell(w.NIM_MODIFY), 'test icon was not removed')
        self.post(w.WM_TASKBARCREATED)
        wait('Explorer did not accept the restored icon', lambda: self.shell(w.NIM_MODIFY))

    def menu(self, state):
        """Map action names to native command IDs after pystray has caught up."""
        w = self.win32
        hmenu, callbacks = self.icon._menu_handle
        if len(callbacks) != len(state['menu']):
            return None
        actions = {}
        for pos, entry in enumerate(state['menu']):
            if entry.get('separator'):
                continue
            buf = ct.create_unicode_buffer(1024)
            item = w.MENUITEMINFO(cbSize=ct.sizeof(w.MENUITEMINFO),
                                  fMask=w.MIIM_ID | w.MIIM_STRING | w.MIIM_STATE,
                                  dwTypeData=ct.cast(buf, wt.LPCWSTR), cch=len(buf))
            action = entry.get('action')
            if (not self.info(hmenu, pos, True, ct.byref(item)) or buf.value != entry['label']
                    or bool(item.fState & w.MFS_DISABLED) == bool(action and entry.get('enabled', True))
                    or bool(item.fState & w.MFS_DEFAULT) != (action == 'activate')
                    or bool(item.fState & w.MFS_CHECKED) != bool(entry.get('checked'))):
                return None
            if action and entry.get('enabled', True):
                require(1 <= item.wID <= len(callbacks), 'invalid native command ID')
                actions[action] = callbacks[item.wID - 1]
        return actions

    def choose(self, state, action):
        actions = wait('native menu did not reflect Desktop status', lambda: self.menu(state))
        require(action in actions, f'menu action unavailable: {action}')
        if action == 'activate':
            self.post(self.win32.WM_NOTIFY, self.data.uID, self.win32.WM_LBUTTONUP)
        else:
            # pystray uses TPM_RETURNCMD. Dispatch the selected command exactly
            # as _on_notify does, without moving the pointer or taking focus.
            actions[action](self.icon)


def settings(url, enabled):
    import httpx

    require(urlsplit(url).hostname == '127.0.0.1', 'non-loopback interface')
    headers = {'Origin': url.rstrip('/'), 'Sec-Fetch-Site': 'same-origin',
               'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui'}
    with httpx.Client(base_url=url, trust_env=False, headers=headers, timeout=10) as client:
        require(b'Proxy Workbench' in client.get('/').raise_for_status().content, 'missing GUI')
        session = client.post('/api/session').raise_for_status().json()['session']
        client.headers['X-Workbench-Session'] = session
        view = client.post('/api/tray-settings', json={'action': 'status'}).raise_for_status().json()
        require(view['ok'] and view['enabled'] and view['status'] == 'running' and view['watch']
                and view['autostart'] and view['gateway'] is enabled and not view['override'],
                'wrong tray or login state in Help')


def exercise(home, enabled):
    sys.path.insert(0, str(ROOT))
    from proxy_workbench import desktop, gateway, platform_tray
    import pystray

    require(pystray.Icon.__module__ == 'pystray._win32', 'requires pystray Win32')
    registry = MemoryRun()
    sys.modules['winreg'] = registry
    opened = []
    webbrowser.open = opened.append
    gateway.DEFAULT_PORT = 0  # OS-assigned loopback port, never a shared service
    layout = desktop.resolve_layout({desktop.DATA_ENV: str(home / 'Data Folder')})
    desktop.ensure_layout(layout)
    platform_tray.remember(layout, True)
    entry = desktop.enable_autostart(layout, gateway=enabled)
    require(entry.enabled and registry.line == subprocess.list2cmdline(entry.command)
            and entry.command[:2] == (str(desktop._windows_programs(sys.executable)[0]), str(Path(desktop.__file__).resolve()))
            and entry.command[2:] == ('--background', '--data', str(layout.data)),
            'incorrect Windows login command')
    result = []
    thread = threading.Thread(target=lambda: result.append(desktop.main(entry.command[2:])), daemon=True)
    thread.start()

    def request(action):
        instance = desktop.read_instance(layout)
        if not instance:
            return {}
        require(instance.pid == os.getpid() and instance.control.startswith('tcp://127.0.0.1:'),
                'unexpected desktop instance')
        return desktop.control_request(instance.control, instance.token, dict(action=action))

    def ready():
        require(thread.is_alive(), 'Desktop exited unexpectedly')
        state = request('status')
        if not state.get('url'):
            return None
        tray = state['tray']
        if not tray['running']:
            require(tray['starting'], tray['reason'] or 'tray failed to start')
            return None
        require(tray['ready']['status_item'] and tray['ready']['backend_module'] == 'pystray._win32',
                'unconfirmed Windows backend')
        return state

    def gateway_state(running):
        state = ready()
        indicator = 'gateway' if running else 'idle'
        if (state and state['gateway']['running'] is running and state['gateway']['controllable']
                and state['indicator'] == state['tray']['indicator'] == indicator
                and native.icon.title == platform_tray.tray_title(state) and native.menu(state)):
            require(not state['gateway']['lan'], 'LAN gateway active')
            return state

    try:
        wait('quiet login did not start Desktop and tray', ready)
        native = NativeTray()
        state = wait('wrong initial gateway or icon', lambda: gateway_state(enabled))
        settings(state['url'], enabled)
        require(not opened, 'quiet login tried to open a browser')
        if not enabled:
            idle_pixels = native.icon.icon.tobytes()
            native.choose(state, 'gateway-resume')
            state = wait('gateway did not start', lambda: gateway_state(True))
            require(native.icon.icon.tobytes() != idle_pixels, 'gateway icon unchanged')
        host, port = state['gateway']['address'].rsplit(':', 1)
        require(host == '127.0.0.1', 'unexpected gateway host')
        with socket.create_connection((host, int(port)), timeout=3):
            pass
        native.recover()
        state = wait('gateway status lost after TaskbarCreated', lambda: gateway_state(True))
        native.choose(state, 'activate')
        wait('left click did not request the GUI', lambda: opened == [state['url']])
        settings(opened[0], enabled)
        native.choose(state, 'gateway-pause')
        state = wait('gateway did not pause', lambda: gateway_state(False))
        with socket.socket() as sock:
            sock.settimeout(2)
            require(sock.connect_ex((host, int(port))) != 0, 'gateway still listening')
        native.choose(state, 'autostart')
        wait('login command still present', lambda: registry.line is None)
        state = wait('login still enabled', lambda: (s := ready()) and not s['autostart']['enabled'] and s)
        native.choose(state, 'quit')
        thread.join(20)
        require(result in ([0], [None]) and not desktop.read_instance(layout), 'unclean Desktop exit')
        require(not pystray.Icon._HWND_TO_ICON and not native.shell(native.win32.NIM_MODIFY),
                'tray remained after quit')
        print(f'Windows login gateway={enabled}, HMENU, TaskbarCreated, HTTP, pause and quit passed')
    finally:
        if thread.is_alive():
            request('quit')
            thread.join(10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=int, default=120, help='timeout per login in seconds (default 120)')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('requires a disposable Windows user session with Explorer')
    shell_window = ct.WinDLL('user32.dll', winmode=0x800).GetShellWindow
    shell_window.restype = wt.HWND
    if not shell_window():
        parser.error('requires a disposable Windows user session with Explorer')
    if args.timeout <= 0:
        parser.error('timeout must be positive')
    # Fresh Python processes keep winreg, browser interception and application
    # state private to one login. The parent owns cleanup even on timeout.
    for enabled in (False, True):
        with tempfile.TemporaryDirectory(prefix='pwb-tray-') as tmp:
            home = Path(tmp).resolve()
            subprocess.run([sys.executable, '-I', '-B', '-c',
                            "import runpy, sys, pathlib; runpy.run_path(sys.argv[1])['exercise']"
                            "(pathlib.Path.cwd(), sys.argv[2] == '1')",
                            str(Path(__file__).resolve()), str(int(enabled))],
                           cwd=home, env=profile(home), timeout=args.timeout, check=True)
    print('WINDOWS_TRAY_PASS')


if __name__ == '__main__':
    main()
