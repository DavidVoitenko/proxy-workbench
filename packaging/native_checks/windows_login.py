"""Check the real Run key and the standard-user USB flow on a disposable Windows machine.

The hosted runner is an administrator, so both checks also run as a temporary
standard account with its own profile. The account, its profile and its files
are removed at the end, even if this process is stopped. No sign-in is
simulated: the stored command is started from the registry value instead.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes as c
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import (
    ROOT, CheckFailed, Machine, disposable, finish, require, run_tests, wait, windows_tool,
)

USB_TESTS = ('tests.vpn.devices.test_android_usb_windows180.NativeWindows',)
RUN_KEY = r'HKCU\Software\Microsoft\Windows\CurrentVersion\Run'
_REMOVE = 'import pathlib, shutil, sys\nif pathlib.Path(sys.argv[1]).exists(): shutil.rmtree(sys.argv[1])'
_UNSET = ('import contextlib, sys, winreg\nwith contextlib.suppress(FileNotFoundError):\n'
          '    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sys.argv[1], 0, winreg.KEY_SET_VALUE) as key:\n'
          '        winreg.DeleteValue(key, sys.argv[2])')
_DWORD = c.c_uint32  # wintypes.DWORD is wider on other systems, where the layout is tested
_LOGON_WITH_PROFILE, _CREATE_NO_WINDOW, _USE_HANDLES = 1, 0x08000000, 0x100


# ---------------------------------------------------------------- a temporary standard account

class _Startup(c.Structure):
    """STARTUPINFOW."""
    _fields_ = [('size', _DWORD), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR), ('title', w.LPWSTR),
                ('window', _DWORD * 7), ('flags', _DWORD), ('show', c.c_uint16), ('extra_size', c.c_uint16),
                ('extra', c.c_void_p), ('stdin', w.HANDLE), ('stdout', w.HANDLE), ('stderr', w.HANDLE)]


class _Process(c.Structure):
    """PROCESS_INFORMATION."""
    _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('pid', _DWORD), ('tid', _DWORD)]


class _User(c.Structure):
    """USER_INFO_1."""
    _fields_ = [('name', w.LPWSTR), ('password', w.LPWSTR), ('age', _DWORD), ('privilege', _DWORD),
                ('home', w.LPWSTR), ('comment', w.LPWSTR), ('flags', _DWORD), ('script', w.LPWSTR)]


class Account:
    """The password crosses pipes only. It is never an argument, a file or a line of the log."""

    def __init__(self):
        # Eight characters keep the 8.3 name equal to the long one. The user
        # name also has to pass the ssh-port rules.
        self.name = 'pwb' + secrets.token_hex(3)[:5]
        self.password = 'Aa1-' + secrets.token_hex(5)
        self.sid = None

    def __repr__(self):
        return 'Account()'


def _library(name):
    return c.WinDLL(name, use_last_error=True)


def _lookup(advapi, name):
    sid, size = c.create_string_buffer(68), _DWORD(68)
    domain, length, kind = c.create_unicode_buffer(256), _DWORD(256), _DWORD()
    require(advapi.LookupAccountNameW(None, name, sid, c.byref(size), domain, c.byref(length), c.byref(kind)),
            'account_unknown')
    return sid


def account_sid(name):
    advapi, kernel = _library('advapi32'), _library('kernel32')
    text = w.LPWSTR()
    require(advapi.ConvertSidToStringSidW(_lookup(advapi, name), c.byref(text)), 'account_unknown')
    try:
        value = text.value
    finally:
        kernel.LocalFree(text)
    require(re.fullmatch(r'S-1-5-21(?:-[0-9]+){4}', value), 'account_unknown')
    return value


def add_account(name, password):
    """What `net user /add` does, without the password in the process list: an account in the group Users."""
    advapi, kernel, network = _library('advapi32'), _library('kernel32'), _library('netapi32')
    # USER_PRIV_USER with UF_SCRIPT, UF_NORMAL_ACCOUNT and UF_DONT_EXPIRE_PASSWD.
    user = _User(name=name, password=password, privilege=1, flags=0x10201)
    code = network.NetUserAdd(None, 1, c.byref(user), None)
    require(code == 0, 'account_refused', f'NetUserAdd returned {code}')
    # The group has another name under another display language.
    users, group, size = c.c_void_p(), c.create_unicode_buffer(256), _DWORD(256)
    domain, length, kind = c.create_unicode_buffer(256), _DWORD(256), _DWORD()
    require(advapi.ConvertStringSidToSidW('S-1-5-32-545', c.byref(users)), 'group_unknown')
    try:
        require(advapi.LookupAccountSidW(None, users, group, c.byref(size), domain, c.byref(length),
                                         c.byref(kind)), 'group_unknown')
    finally:
        kernel.LocalFree(users)
    sid = _lookup(advapi, name)
    member = c.c_void_p(c.addressof(sid))  # LOCALGROUP_MEMBERS_INFO_0
    code = network.NetLocalGroupAddMembers(None, group, 0, c.byref(member), 1)
    require(code in (0, 1378), 'group_refused', f'NetLocalGroupAddMembers returned {code}')  # already a member


def delete_profile(name, sid, password):
    """Release only this check's account after sshd and the account's processes have stopped."""
    require(re.fullmatch('pwb[0-9a-f]{5}', name) and account_sid(name) == sid, 'wrong_account')
    userenv = _library('userenv')
    if userenv.DeleteProfileW(c.c_wchar_p(sid), None, None):
        return 0
    error = c.get_last_error()
    if error in (2, 3):
        return 0
    if error == 32:
        # Windows OpenSSH can leave a profile reference after a forwarding-only logon.
        import winreg
        handle = w.HANDLE()
        if _library('advapi32').LogonUserW(name, '.', password, 2, 0, c.byref(handle)):
            try:
                with winreg.OpenKey(winreg.HKEY_USERS, sid, 0, winreg.KEY_ALL_ACCESS) as hive:
                    userenv.UnloadUserProfile.argtypes = [w.HANDLE, w.HANDLE]
                    if userenv.UnloadUserProfile(handle, int(hive)):
                        hive.Detach()   # UnloadUserProfile closed the handle.
                    else:
                        print('UnloadUserProfile:', c.get_last_error(), file=sys.stderr)
            finally:
                _library('kernel32').CloseHandle(handle)
    print('DeleteProfileW:', error, file=sys.stderr)
    return 1  # Only DeleteProfileW or an already absent profile completes the guard's retry.


def create_account(machine):
    account = Account()
    machine.change('account', [sys.executable, '-B', str(Path(__file__).resolve()), '--add-account', account.name],
                   [[windows_tool('net.exe'), 'user', account.name, '/delete']], stdin=account.password, attempts=5)
    account.sid = account_sid(account.name)
    # Windows unloads the profile a moment after the last process of the account.
    machine.change('profile', [], [[sys.executable, '-B', str(Path(__file__).resolve()), '--delete-profile',
                                    account.name, account.sid]], undo_stdin=account.password, attempts=20)
    return account


def grant(path, *entries, reset=True):
    """Replace the access list. Fixed SIDs work under every display language."""
    command = [windows_tool('icacls.exe'), str(path)]
    if reset:
        command += ['/inheritance:r', '/grant:r']
    else:
        command += ['/grant']
    done = subprocess.run([*command, *entries], capture_output=True, timeout=60)
    require(done.returncode == 0, 'access_list_failed', done.stdout[-300:].decode('utf-8', 'replace'))


def stage(machine, account):
    """A copy of the checkout that the standard account can read, and one folder it can write."""
    folder = Path(windows_tool('')).parents[1] / ('pwb-check-' + secrets.token_hex(4))
    machine.change('folder', [sys.executable, '-c', 'import os, sys; os.mkdir(sys.argv[1])', str(folder)],
                   [[sys.executable, '-c', _REMOVE, str(folder)]], attempts=20)
    grant(folder, '*S-1-5-18:(OI)(CI)F', '*S-1-5-32-544:(OI)(CI)F', f'*{account.sid}:(OI)(CI)RX')
    (folder / 'out').mkdir()
    grant(folder / 'out', f'*{account.sid}:(OI)(CI)M', reset=False)
    for name in ('proxy_workbench', 'tests', 'packaging'):
        shutil.copytree(ROOT / name, folder / 'src' / name, ignore=shutil.ignore_patterns('__pycache__'))
    # Undone first. If this process is lost, the account's own processes would
    # keep its folder and its profile in use. A filter without a match is not an error.
    machine.change('processes', [], [[windows_tool('taskkill.exe'), '/f', '/fi', f'USERNAME eq {account.name}']],
                   attempts=3)
    return folder


def _inheritable(stream):
    import msvcrt
    handle = msvcrt.get_osfhandle(stream.fileno())
    os.set_handle_inheritable(handle, True)
    return handle


@contextmanager
def window_access(sid):
    """Let the account load user32 on this desktop. Both access lists return to their exact text.

    The documentation leaves this to the caller. Without it the first library
    that needs a window station can fail to load in the other user's process.
    """
    advapi, kernel, user = _library('advapi32'), _library('kernel32'), _library('user32')
    user.GetProcessWindowStation.restype = user.GetThreadDesktop.restype = w.HANDLE
    user.GetThreadDesktop.argtypes = [_DWORD]
    information = _DWORD(4)  # DACL_SECURITY_INFORMATION

    def read(handle):
        raw, size, text = c.create_string_buffer(65536), _DWORD(), w.LPWSTR()
        require(user.GetUserObjectSecurity(handle, c.byref(information), raw, len(raw), c.byref(size))
                and advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(raw, 1, 4, c.byref(text), None),
                'window_access_failed')
        try:
            return text.value
        finally:
            kernel.LocalFree(text)

    def write(handle, text):
        descriptor = c.c_void_p()
        require(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, c.byref(descriptor), None),
                'window_access_failed')
        try:
            require(user.SetUserObjectSecurity(handle, c.byref(information), descriptor), 'window_access_failed')
        finally:
            kernel.LocalFree(descriptor)

    saved = []
    try:
        # WINSTA_ALL_ACCESS and DESKTOP_ALL_ACCESS with the standard rights.
        for handle, rights in ((user.GetProcessWindowStation(), 0xf037f),
                               (user.GetThreadDesktop(kernel.GetCurrentThreadId()), 0xf01ff)):
            handle = w.HANDLE(handle)
            before = read(handle)
            write(handle, f'{before}(A;;{rights:#x};;;{sid})')
            saved.append((handle, before))
        yield
    finally:
        for handle, before in saved:
            write(handle, before)


def run_as(account, argv, cwd, log, seconds, *, inheritable=_inheritable):
    """CreateProcessWithLogonW: an interactive logon in this session, with the account's own environment."""
    advapi, kernel = _library('advapi32'), _library('kernel32')
    create = advapi.CreateProcessWithLogonW
    create.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, _DWORD, w.LPCWSTR, w.LPWSTR, _DWORD, w.LPVOID,
                       w.LPCWSTR, c.POINTER(_Startup), c.POINTER(_Process)]
    create.restype = w.BOOL
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, _DWORD]
    kernel.WaitForSingleObject.restype = _DWORD
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, c.POINTER(_DWORD)]
    kernel.TerminateProcess.argtypes = [w.HANDLE, _DWORD]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    line = subprocess.list2cmdline(argv)
    require(len(line) < 1024, 'command_too_long')  # the limit of this function, not of Windows
    with open(os.devnull, 'rb') as empty, open(log, 'wb') as output:
        written = inheritable(output)
        startup = _Startup(size=c.sizeof(_Startup), flags=_USE_HANDLES, stdin=inheritable(empty),
                           stdout=written, stderr=written)
        process = _Process()
        created = create(account.name, '.', account.password, _LOGON_WITH_PROFILE, None,
                         c.create_unicode_buffer(line), _CREATE_NO_WINDOW, None, str(cwd),
                         c.byref(startup), c.byref(process))
        require(created, 'logon_failed', f'Windows error {c.get_last_error() if sys.platform == "win32" else 0}')
    try:
        if kernel.WaitForSingleObject(process.process, int(seconds * 1000)):
            # The child put itself into a kill-on-close job, so its own children end with it.
            kernel.TerminateProcess(process.process, 1)
            kernel.WaitForSingleObject(process.process, 10000)
            raise CheckFailed('standard_user_timeout')
        code = _DWORD()
        require(kernel.GetExitCodeProcess(process.process, c.byref(code)), 'exit_code_unknown')
        return code.value
    finally:
        kernel.CloseHandle(process.thread)
        kernel.CloseHandle(process.process)


def run_child(account, folder, script, fields, seconds):
    """Start one of these scripts as the account and read the small report that it leaves."""
    request, log, result = folder / 'request.json', folder / 'child.log', folder / 'out' / 'result.json'
    environment = {name: os.environ[name] for name in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT')}
    environment.update(PYTHONDONTWRITEBYTECODE='1', PYTHON_KEYRING_BACKEND='keyring.backends.null.Keyring')
    request.write_text(json.dumps(dict(fields, environment=environment, sid=account.sid, seconds=seconds,
                                       result=str(result))), encoding='utf-8')
    argv = [sys.executable, '-B', str(folder / 'src' / 'packaging' / 'native_checks' / script),
            '--as-user', str(request)]
    try:
        with window_access(account.sid):
            code = run_as(account, argv, folder / 'src', log, seconds + 20)
    finally:
        request.unlink()
        print(log.read_bytes()[-20000:].decode('utf-8', 'replace') if log.exists() else '', file=sys.stderr)
    try:
        report = json.loads(result.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        raise CheckFailed('standard_user_report_missing', f'exit code {code:#x}') from None
    require(report.get('ok') is True, report.get('code', 'standard_user_failed'), f'exit code {code:#x}')
    return report


def child_main(path, action):
    """The account's side: prove the ordinary logon first, then run the action and leave a report."""
    request = json.loads(Path(path).read_text(encoding='utf-8'))
    os.environ.update(request['environment'])
    disposable(('win32',))
    from proxy_workbench.vpn.ssh import port_windows as ssh_port_windows
    from proxy_workbench.vpn.exits import VpnError

    stop = threading.Timer(request['seconds'], os._exit, (3,))
    stop.daemon = True
    stop.start()
    try:
        advapi, kernel = _library('advapi32'), _library('kernel32')
        ssh_port_windows._own_children(kernel)
        require(ssh_port_windows._user(advapi, kernel) == request['sid'], 'wrong_account')
        report = action(request)
    except CheckFailed as exc:
        report = dict(ok=False, code=exc.code)
        print(exc.detail, file=sys.stderr)  # never fails on a narrow code page
    except VpnError as exc:
        report = dict(ok=False, code=exc.code)
    except Exception:
        traceback.print_exc()
        report = dict(ok=False, code='unexpected_error')
    finally:
        stop.cancel()  # run_as() also ends a process that hangs later
    Path(request['result']).write_text(json.dumps(report), encoding='utf-8')
    return 0 if report['ok'] else 1


# ---------------------------------------------------------------- the Run key

def stored():
    """Read the value with reg.exe, independently of the application's own winreg code."""
    done = subprocess.run([windows_tool('reg.exe'), 'query', RUN_KEY, '/v', 'ProxyWorkbench'],
                          capture_output=True, timeout=30)
    if done.returncode:
        return None
    match = re.search(r'^\s+ProxyWorkbench\s+(REG_\w+)\s+(.*?)\s*$',
                      done.stdout.decode('mbcs' if os.name == 'nt' else 'utf-8', 'replace'), re.M)
    require(match, 'run_key_unreadable')
    return match.group(1, 2)


def start_stored(line, layout, gateway):
    """Do what Windows does after sign-in: start the stored line, without a console or a browser."""
    from proxy_workbench.desktop import host as desktop

    child = subprocess.Popen(line, cwd=windows_tool(''), stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def ask(instance, action):
        return desktop.control_request(instance.control, instance.token, dict(action=action, reason='command'))

    def ready():
        require(child.poll() is None, 'login_command_exited', str(child.returncode))
        instance = desktop.read_instance(layout)
        state = ask(instance, 'status') if instance and instance.url else {}
        if state.get('url') and state['gateway']['running'] is gateway:
            return instance, state

    try:
        instance, state = wait(ready, 'login_command_not_ready', 90, .25)
        require(state['autostart']['enabled'] is True and state['gateway']['lan'] is False
                and state['url'].startswith('http://127.0.0.1:'), 'login_state_wrong')
        require(ask(instance, 'quit').get('bye') is True, 'quit_refused')
        try:
            child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            raise CheckFailed('login_command_still_running') from None
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)


def task_manager(desktop, layout):
    """The switch of Windows for our entry, as Task Manager leaves it. The application says so and can turn it back."""
    import winreg
    from proxy_workbench.desktop.autostart import WINDOWS_APPROVED_KEY
    for first, enabled in ((2, True), (3, False)):
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, WINDOWS_APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, 'ProxyWorkbench', 0, winreg.REG_BINARY, bytes([first]) + bytes(11))
        require(desktop.autostart_status(layout).enabled is enabled, 'task_manager_ignored')
    require(desktop.enable_autostart(layout).enabled, 'task_manager_still_refuses')


def run_key(folder, *, launch):
    """Write, read, start, protect a foreign value and delete, all in the real registry."""
    import winreg
    from proxy_workbench.desktop import host as desktop

    require(stored() is None, 'login_item_exists')
    layout = desktop.resolve_layout({desktop.DATA_ENV: str(folder / 'Data Folder')})
    require(not layout.portable and desktop.autostart_status(layout).supported
            and not desktop.autostart_status(layout).enabled, 'login_status_wrong')
    line = subprocess.list2cmdline(desktop.autostart_command(layout=layout))
    starts = 0
    for gateway in (False, True) if launch else (False,):
        desktop.enable_autostart(layout, gateway=gateway)
        require(stored() == ('REG_SZ', line), 'run_key_not_written')
        require(desktop.autostart_status(layout).enabled, 'login_status_wrong')
        if launch:
            start_stored(stored()[1], layout, gateway)
            starts += 1
    task_manager(desktop, layout)

    def write(value):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY.partition('\\')[2], 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, 'ProxyWorkbench', 0, winreg.REG_SZ, value)

    foreign = 'C:\\pwb-other\\app.exe --background'
    write(foreign)
    for enabled in (True, False):
        try:
            desktop.set_autostart(layout, enabled)
        except desktop.DesktopError:
            continue
        raise CheckFailed('foreign_value_changed')
    require(stored() == ('REG_SZ', foreign), 'foreign_value_changed')
    write(line)
    desktop.disable_autostart(layout)
    require(stored() is None and not desktop.autostart_status(layout).enabled, 'run_key_not_removed')
    return dict(write=True, read=True, delete=True, foreign_value='kept', starts=starts)


# ---------------------------------------------------------------- entry points

def as_user(request):
    from proxy_workbench.vpn.wireguard import port_windows as wireguard_port_windows
    from proxy_workbench.vpn.exits import VpnError

    with tempfile.TemporaryDirectory(prefix='pwb-') as home:
        keys = run_key(Path(home).resolve(), launch=True)
    print('Run key: ' + json.dumps(keys), file=sys.stderr)
    try:
        wireguard_port_windows._identity()
    except VpnError:
        # Elevation is already excluded, so the runner itself works in the service session.
        raise CheckFailed('interactive_session_required') from None
    return dict(ok=True, run_key=keys, usb_tests=run_tests(USB_TESTS))


def run():
    disposable(('win32',))
    require(sys.version_info >= (3, 13), 'python_313_required')
    with tempfile.TemporaryDirectory(prefix='pwb-') as home, Machine() as machine:
        require(stored() is None, 'login_item_exists')
        machine.change('login_item', [], [[sys.executable, '-c', _UNSET, RUN_KEY.partition('\\')[2], 'ProxyWorkbench']])
        own = run_key(Path(home).resolve(), launch=False)
        machine.ask('forget', label='login_item')
        account = create_account(machine)
        folder = stage(machine, account)
        report = run_child(account, folder, Path(__file__).name, {}, 480)
    return dict(ok=True, platform='windows', current_user=own, standard_user=report['run_key'],
                usb_tests=report['usb_tests'], restored=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--as-user', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--add-account', metavar='NAME', help=argparse.SUPPRESS)
    parser.add_argument('--delete-profile', nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.delete_profile:
        disposable(('win32',))
        return delete_profile(*args.delete_profile, sys.stdin.read(64))
    if args.as_user:
        return child_main(args.as_user, as_user)
    if args.add_account:
        try:
            disposable(('win32',))
            add_account(args.add_account, sys.stdin.read())
        except CheckFailed as exc:
            print(exc.code, exc.detail)
            return 1
        return 0
    return finish('Windows login item and standard user', run)


if __name__ == '__main__':
    raise SystemExit(main())
