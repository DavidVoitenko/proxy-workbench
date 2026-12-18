"""Exercise Windows login and tray recovery in a disposable Explorer session."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, nullcontext
import ctypes as ct
from ctypes import wintypes as wt
import errno
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch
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


class NotificationArea:
    """One icon in a service session. The HWND, HICON and HMENU remain real."""

    def __init__(self, win32):
        self.w = win32
        self.online = True
        self.key = None
        self.fields = {}
        self.lock = threading.Lock()

    def __call__(self, code, pointer):
        w = self.w
        data = ct.cast(pointer, ct.POINTER(w.NOTIFYICONDATAW)).contents
        key = data.hWnd, data.uID
        with self.lock:
            if not self.online:
                return False
            if code == w.NIM_ADD:
                if self.key is not None or not data.hWnd:
                    return False
                self.key = key
            elif self.key != key:
                return False
            elif code == w.NIM_DELETE:
                self.fields.clear()
                self.key = None
                return True
            elif code != w.NIM_MODIFY:
                return False
            for flag, attr in ((w.NIF_ICON, 'hIcon'), (w.NIF_TIP, 'szTip'),
                               (w.NIF_MESSAGE, 'uCallbackMessage')):
                if data.uFlags & flag:
                    self.fields[attr] = getattr(data, attr)
            return True

    def matches(self, icon):
        with self.lock:
            return (self.key == (icon._hwnd, ct.c_uint(id(icon)).value)
                    and bool(icon._icon_handle)
                    and self.fields == dict(hIcon=icon._icon_handle, szTip=icon.title,
                                            uCallbackMessage=self.w.WM_NOTIFY))


class NativeTray:
    """Read the actual HMENU. Only the test icon's HWND receives messages."""

    def __init__(self, area):
        from pystray import Icon
        from pystray._util import win32
        self.win32 = win32
        self.area = area
        self.icon, = Icon._HWND_TO_ICON.values()
        self.hwnd = self.icon._hwnd
        self.data = win32.NOTIFYICONDATAW(cbSize=ct.sizeof(win32.NOTIFYICONDATAW),
                                          hWnd=self.hwnd, uID=id(self.icon))
        self.info = ct.WinDLL('user32.dll', winmode=0x800).GetMenuItemInfoW
        self.info.argtypes = [wt.HMENU, wt.UINT, wt.BOOL, win32.LPMENUITEMINFO]
        self.info.restype = wt.BOOL

    def shell(self, code):
        # An idempotent update tests membership, including icons in overflow.
        if self.area:
            # Membership probes must not repair the simulated tooltip.
            return self.area(code, ct.byref(self.data))
        if code == self.win32.NIM_MODIFY:
            self.data.uFlags = self.win32.NIF_TIP
            self.data.szTip = self.icon.title
        return bool(self.win32.Shell_NotifyIcon(code, ct.byref(self.data)))

    def post(self, message, wparam=0, lparam=0):
        require(self.win32.PostMessage(self.hwnd, message, wparam, lparam), 'PostMessageW failed')

    def recover(self, status, *, broadcast=True):
        w = self.win32
        require(self.shell(w.NIM_DELETE), 'Explorer did not contain the test icon')
        if not broadcast:
            # Keep the gateway and title unchanged. Only the normal tray poll
            # can detect that the shell has forgotten this icon.
            wait('lost icon without TaskbarCreated', lambda: self.shell(w.NIM_MODIFY))
            return
        # A concurrent status poll can already have re-added the icon. The
        # directed notification must work for that duplicate case as well.
        if self.area:
            self.area.online = False
        self.post(w.WM_TASKBARCREATED)
        if self.area:
            def lost():
                tray = status('status')['tray']
                return not tray['running'] and tray['issue'] == 'explorer'
            wait('missing Explorer diagnostic', lost)
            self.area.online = True
        wait('Explorer did not accept the restored icon', lambda: self.shell(w.NIM_MODIFY))

    def menu(self, state):
        """Map action names to native command IDs after pystray has caught up."""
        w = self.win32
        handle = self.icon._menu_handle
        if not handle:
            return None
        hmenu, callbacks = handle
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
                require(item.wID == pos + 1, 'invalid native command ID')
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


@contextmanager
def owner_session(url):
    import httpx

    require(urlsplit(url).hostname == '127.0.0.1', 'non-loopback interface')
    headers = {'Origin': url.rstrip('/'), 'Sec-Fetch-Site': 'same-origin',
               'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty', 'X-Workbench-Request': 'gui'}
    with httpx.Client(base_url=url, trust_env=False, headers=headers, timeout=10) as client:
        require(b'Proxy Workbench' in client.get('/').raise_for_status().content, 'missing GUI')
        session = client.post('/api/session').raise_for_status().json()['session']
        client.headers['X-Workbench-Session'] = session
        yield client


def settings(url, enabled):
    with owner_session(url) as client:
        view = client.post('/api/tray-settings', json={'action': 'status'}).raise_for_status().json()
        require(view['ok'] and view['enabled'] and view['status'] == 'running' and view['watch']
                and view['autostart'] and view['gateway'] is enabled and not view['override'],
                'wrong tray or login state in Help')


@contextmanager
def simulated_proxy(home):
    """Keep the Windows adapter, journal and watch protocol. Substitute both OS views."""
    from proxy_workbench import personal_check, system_proxy as sp, system_proxy_runtime as runtime
    from proxy_workbench import system_proxy_watch as watch
    from tests.offline_guard import offline_network
    from tests.test_provider_limits import PASSED
    from tests.test_sysrestore199 import _native
    from tests.test_system_proxy_watch150 import _command

    def spawn():
        # This fixture disables the platform bindings in the child before
        # entering the ordinary watch command. It expects home / 'journal'.
        command = _command('watch', home, sp.Windows, 'stop')
        command.insert(1, '-B')
        return subprocess.Popen(command, cwd=ROOT,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, bufsize=0, close_fds=True)

    original = {'ProxyServer': 'office.invalid:8080'}  # ProxyEnable deliberately absent
    with offline_network() as attempts, _native(sp.Windows, original, original) as (operations, api), \
            patch.object(runtime, 'native', return_value=(sp.Windows, operations)), \
            patch.object(runtime, 'default_dir', return_value=home / 'journal'), \
            patch.object(watch, '_spawn', spawn), patch.object(personal_check, 'check_one', return_value=PASSED), \
            patch.dict(os.environ, PROXY_WORKBENCH_SYSTEM_PROXY='1'):
        yield api
        attempts.collect_children()
        require(not attempts, 'external network access attempted')


def proxy_session(home, state, native, request, ready, api):
    """Exercise reviewed activation and gateway loss via the same desktop owner."""
    from proxy_workbench import platform_tray, system_proxy as sp
    from tests.test_system_proxy_windows136 import encode

    original = api.values.copy()
    journal = home / 'journal' / 'system-proxy-recovery.json'
    require(not journal.exists() and not api.events and state['system_proxy']['state'] == 'off',
            'login changed the system proxy')

    def shown(phase, running=True):
        current = ready()
        if (current and current['system_proxy']['state'] == phase
                and current['gateway']['running'] is running
                and current['tray']['indicator'] == current['indicator']
                and native.icon.title == platform_tray.tray_title(current) and native.menu(current)
                and (not native.area or native.area.matches(native.icon))):
            return current

    with owner_session(state['url']) as client:
        def personal(action, **body):
            return client.post('/api/personal/' + action, json=body).raise_for_status().json()

        def proxy(action, **body):
            return client.post('/api/system-proxy', json=dict(action=action, **body)).raise_for_status().json()

        ticket = personal('preview', text='http://demo:synthetic@private.invalid:8080')['ticket']
        access = personal('import', ticket=ticket, storage='session')['items'][0]['id']
        personal('check', ids=[access], target='https://service.invalid/ready')
        wait('private check did not finish', lambda: not personal('list')['running'])

        def activate():
            listener = personal('connect', ids=[access], confirm=True)['listener']
            port = urlsplit(listener['url']).port
            offer = proxy('prepare', allow_public=False)
            require(offer['port'] == port and api.values == original and not journal.exists(),
                    'review changed settings or selected another port')
            proxy('start', allow_public=False, review=offer['review'], confirm=True)
            active = wait('system proxy missing from tray', lambda: shown('active'))
            expected = original | {k: encode(v) for k, v in sp.Windows.target(port).items()}
            require(active['system_proxy'] == dict(state='active', port=port, personal=True)
                    and not active['gateway']['controllable'] and not request('gateway-pause')['ok']
                    and 'system-proxy-stop' in native.menu(active) and 'Proxy · ' in native.icon.title
                    and api.values == api.live == expected and journal.is_file(),
                    'wrong active proxy or gateway controls')

        activate()
        native.recover(request)
        wait('active proxy lost on taskbar recreation', lambda: shown('active'))
        personal('disconnect')
        lost = wait('missing proxy loss diagnostic', lambda: shown('error'))
        require(proxy('status')['code'] == 'gateway_unavailable' and 'Proxy!' in native.icon.title
                and api.values == api.live == original and api.events == ['commit', 39, 37] * 2
                and not journal.exists() and (home / 'exit-0').is_file(), 'incomplete proxy restoration')
        require(lost['gateway']['controllable'], 'gateway controls blocked after exact restoration')
        native.choose(lost, 'gateway-pause')
        paused = wait('cannot pause after proxy loss', lambda: shown('error', False))
        closed('127.0.0.1', int(state['gateway']['address'].rsplit(':', 1)[1]))
        native.choose(paused, 'gateway-resume')
        resumed = wait('cannot resume after proxy loss', lambda: shown('error'))
        require(resumed['gateway']['address'] == state['gateway']['address'] and api.values == api.live == original
                and not journal.exists(), 'resuming the local gateway changed the proxy')
        # A foreign WinINet change must block both a stale click and recovery.
        activate()
        foreign = dict(api.values, ProxyServer=encode('other.invalid:8080'))
        api.live = foreign.copy()
        personal('disconnect')
        blocked = wait('missing proxy recovery warning', lambda: shown('recovery'))
        require(not blocked['gateway']['controllable'] and not request('gateway-pause')['ok']
                and 'system-proxy-stop' not in native.menu(blocked)
                and proxy('inspect') == dict(plan='blocked', code='settings_changed')
                and api.live == foreign and api.events.count('commit') == 3 and journal.is_file(),
                'conflicting settings were not protected')
        # Simulate the other program releasing its route. Require a new review.
        api.live = api.values.copy()
        review = proxy('inspect')
        require(review['plan'] == 'restore' and journal.is_file(), 'missing guarded restore offer')
        proxy('recover', review=review['review'], confirm=True)
        restored = wait('proxy recovery did not finish', lambda: shown('off'))
        require(restored['gateway']['controllable'] and restored['autostart']['enabled']
                and api.values == api.live == original
                and api.events == ['commit', 39, 37] * 4 and not journal.exists(), 'incomplete confirmed recovery')
        return restored


def exercise(home, enabled, simulated, simulate_proxy=False):
    """Run inside the login interpreter. Keep all test substitutions here."""
    sys.path.insert(0, str(ROOT))
    with simulated_proxy(home) if simulate_proxy and enabled else nullcontext() as api:
        _exercise(home, enabled, simulated, api)


def _exercise(home, enabled, simulated, api):
    from proxy_workbench import desktop, gateway, platform_tray, tray_windows
    import pystray
    from pystray._util import win32

    require(pystray.Icon.__module__ == 'pystray._win32', 'requires pystray Win32')
    registry = MemoryRun()
    sys.modules['winreg'] = registry
    area = NotificationArea(win32) if simulated else None
    if area:
        tray_windows._notify_icon = lambda w: area
    opened = []
    webbrowser.open = opened.append
    gateway.DEFAULT_PORT = 0  # OS-assigned loopback port, never a shared service
    layout = desktop.resolve_layout({desktop.DATA_ENV: str(home / 'Data Folder')})
    login = desktop.read_preferences(layout)['autostart']
    require(login['gateway'] is enabled and login['command'] == [sys.executable, *sys.argv],
            'Windows did not preserve the saved login arguments')
    registry.line = subprocess.list2cmdline(login['command'])
    result = []

    def launch():
        try:
            runpy.run_path(sys.argv[0], run_name='__main__')
        except SystemExit as exc:
            result.append(exc.code)

    thread = threading.Thread(target=launch, daemon=True)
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
            require(tray['starting'] or tray['issue'] == 'explorer', tray['reason'] or 'tray failed to start')
            return None
        require(tray['ready']['status_item'] and tray['ready']['backend_module'] == 'pystray._win32',
                'unconfirmed Windows backend')
        return state

    def gateway_state(running):
        state = ready()
        indicator = 'gateway' if running else 'idle'
        if (state and state['gateway']['running'] is running and state['gateway']['controllable']
                and state['indicator'] == state['tray']['indicator'] == indicator
                and native.icon.title == platform_tray.tray_title(state) and native.menu(state)
                and (area is None or area.matches(native.icon))):
            require(not state['gateway']['lan'], 'LAN gateway active')
            return state

    try:
        wait('quiet login did not start Desktop and tray', ready)
        native = NativeTray(area)
        state = wait('wrong initial gateway or icon', lambda: gateway_state(enabled))
        settings(state['url'], enabled)
        require(not opened, 'quiet login tried to open a browser')
        owner = desktop.read_instance(layout)
        listener = state['gateway'].get('address')
        # Enter Desktop again with a fresh host and lock handle. A failed
        # forward must not start another GUI or listener in this test session.
        with patch.object(desktop.DesktopHost, 'start_platform',
                          side_effect=RuntimeError('duplicate Desktop owner')):
            require(desktop.main(sys.argv[1:]) == 0 and not opened, 'duplicate login was not quiet')
            require(desktop.main(['--data', str(layout.data)]) == 0 and opened == [state['url']],
                    'second launch did not open the existing GUI once')
        opened.clear()
        native.recover(request, broadcast=False)
        state = wait('unchanged tray did not recover', lambda: gateway_state(enabled))
        require(desktop.read_instance(layout) == owner and state['gateway'].get('address') == listener
                and list(pystray.Icon._HWND_TO_ICON.values()) == [native.icon],
                'Desktop, gateway or tray changed after relaunch or recovery')
        if not enabled:
            idle_pixels = native.icon.icon.tobytes()
            native.choose(state, 'gateway-resume')
            state = wait('gateway did not start', lambda: gateway_state(True))
            require(native.icon.icon.tobytes() != idle_pixels, 'gateway icon unchanged')
        host, port = state['gateway']['address'].rsplit(':', 1)
        require(host == '127.0.0.1', 'unexpected gateway host')
        with socket.create_connection((host, int(port)), timeout=3):
            pass
        active_pixels = native.icon.icon.tobytes()
        native.recover(request)
        state = wait('gateway status lost after TaskbarCreated', lambda: gateway_state(True))
        native.choose(state, 'activate')
        wait('left click did not request the GUI', lambda: opened == [state['url']])
        settings(opened[0], enabled)
        if api is not None:
            state = proxy_session(home, state, native, request, ready, api)
        native.choose(state, 'gateway-pause')
        state = wait('gateway did not pause', lambda: gateway_state(False))
        require(native.icon.icon.tobytes() != active_pixels, 'idle icon unchanged')
        closed(host, int(port))
        native.choose(state, 'autostart')
        wait('login command still present', lambda: registry.line is None)
        state = wait('login still enabled', lambda: (s := ready()) and not s['autostart']['enabled'] and s)
        require(not desktop.read_preferences(layout)['autostart']['gateway'], 'login gateway still enabled')
        # Quit with a live listener, so that pausing cannot mask a shutdown leak.
        native.choose(state, 'gateway-resume')
        state = wait('gateway did not resume', lambda: gateway_state(True))
        host, port = state['gateway']['address'].rsplit(':', 1)
        require(host == '127.0.0.1' and native.icon.icon.tobytes() == active_pixels,
                'wrong resumed gateway or icon')
        with socket.create_connection((host, int(port)), timeout=3):
            pass
        native.choose(state, 'quit')
        thread.join(20)
        require(result in ([0], [None]) and not desktop.read_instance(layout), 'unclean Desktop exit')
        require(not pystray.Icon._HWND_TO_ICON and not native.shell(native.win32.NIM_MODIFY),
                'tray remained after quit')
        require(area is None or area.key is None, 'registered icon leaked')
        closed(host, int(port))
        closed('127.0.0.1', urlsplit(state['url']).port)
        (home / 'passed').touch()
    finally:
        if thread.is_alive():
            request('quit')
            thread.join(10)


def closed(host, port):
    with socket.socket() as sock:
        sock.settimeout(3)
        require(sock.connect_ex((host, port)) == errno.ECONNREFUSED, 'listener did not refuse the connection')


def login_command(home, enabled, simulated, simulate_proxy=False):
    """Wrap the generated source command with an explicit, process-local test driver."""
    from proxy_workbench import desktop

    registry = MemoryRun()
    with patch.dict(sys.modules, winreg=registry):
        layout = desktop.resolve_layout({desktop.DATA_ENV: str(home / 'Data Folder')})
        desktop.ensure_layout(layout)
        entry = desktop.enable_autostart(layout, platform='win32', gateway=enabled, tray_enabled=True)
    program = str(desktop._windows_programs(sys.executable)[0])
    require(entry.enabled and registry.line == subprocess.list2cmdline(entry.command)
            and entry.command == (program, str(Path(desktop.__file__).resolve()),
                                  '--background', '--data', str(layout.data)),
            'incorrect Windows login command')
    # Preserve the executable and the complete quoted argument tail. Windows
    # parses both. -c installs the in-memory Run key before desktop.py runs.
    driver = ("import pathlib, runpy, sys; sys.argv.pop(0); "
              f"runpy.run_path({str(Path(__file__).resolve())!r})['exercise']"
              f"(pathlib.Path.cwd(), {enabled}, {simulated}, {simulate_proxy})")
    prefix = subprocess.list2cmdline([program])
    return subprocess.list2cmdline([program, '-I', '-B', '-c', driver]) + registry.line[len(prefix):]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--timeout', type=int, default=120, help='timeout per login in seconds (default 120)')
    parser.add_argument('--simulate-shell', action='store_true',
                        help='test Win32 without Explorer using a private notification area')
    parser.add_argument('--simulate-proxy', action='store_true',
                        help='also test personal gateway loss with an in-memory registry and WinINet')
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('requires a disposable Windows user session with Explorer')
    shell_window = ct.WinDLL('user32.dll', winmode=0x800).GetShellWindow
    shell_window.restype = wt.HWND
    if not args.simulate_shell and not shell_window():
        parser.error('requires a disposable Windows user session with Explorer')
    if args.timeout <= 0:
        parser.error('timeout must be positive')
    # Fresh Python processes keep winreg, browser interception and application
    # state private to one login. The parent owns cleanup even on timeout.
    sys.path.insert(0, str(ROOT))
    for enabled in (False, True):
        with tempfile.TemporaryDirectory(prefix='pwb-tray-') as tmp:
            home = Path(tmp).resolve()
            env = profile(home)
            with patch.dict(os.environ, env, clear=True):
                command = login_command(home, enabled, args.simulate_shell, args.simulate_proxy)
            # pythonw has no console. Explicit handles preserve worker failures.
            with (home / 'worker.log').open('w+b') as log:
                worker = subprocess.run(command, cwd=home, env=env, timeout=args.timeout,
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
                if worker.returncode:
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors='replace') or 'login worker failed')
            require((home / 'passed').is_file(), 'worker exited without verifying shutdown')
            print(f'Windows login gateway={enabled}, relaunch, HMENU, recovery with and without '
                  'TaskbarCreated, HTTP, pause and quit passed')
            if args.simulate_proxy and enabled:
                print('WINDOWS_TRAY_SIMULATED_PROXY_PASS')
    print('WINDOWS_TRAY_SIMULATED_SHELL_PASS' if args.simulate_shell else 'WINDOWS_TRAY_PASS')


if __name__ == '__main__':
    main()
