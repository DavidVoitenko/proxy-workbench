"""Run an already verified x64 Desktop on a disposable Windows test host."""
from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_windows as build
from proxy_workbench.delivery import update_preflight
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.windows import port as vpn_port_windows

NATIVE = (
    'tests.desktop.test_windows_login195.WindowsLogin.test_windows_runs_the_exact_generated_line_with_a_local_argv_probe',
    'tests.vpn.windows.test_port_windows_native195.WindowsLoopback',
    'tests.vpn.windows.test_vpn_windows_status.NativeWindowsStatus',
    'tests.proxies.export.test_windows_archive195.WindowsWatch.test_native_second_process_observes_renewal_and_loss_of_lock',
)


def _tests(*names):
    suite = unittest.defaultTestLoader.loadTestsFromNames(names)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful() or result.skipped or result.testsRun < len(names):
        raise build.BuildError('Windows native checks were incomplete or failed')


def _frozen_routes(cli):
    """The CLI must contain the IP Helper module even on a host without a tunnel."""
    with tempfile.TemporaryDirectory(prefix='pwb-win-routes-') as name:
        home = Path(name).resolve()
        result = subprocess.run([str(cli), 'vpn-policy', 'windows-status'], cwd=home,
                                env=build.child_environment(home), stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=90)
    try:
        report = json.loads(result.stdout)
    except ValueError:
        raise build.BuildError('Windows CLI returned no route report') from None
    if (result.returncode not in (0, 1, 2) or not isinstance(report, dict)
            or report.get('interface') not in ('missing', 'inactive', 'up', 'changed')
            or report.get('ipv4') not in ('adapter', 'other', 'no_route', 'uncompared', 'changed')
            or report.get('ownership_verified') is not False or report.get('protection_verified') is not False
            or report.get('local_checks_match') is not (result.returncode == 0)):
        raise build.BuildError('Frozen Windows CLI could not inspect local routes')


def _probe_shell():
    from pystray._util import win32

    user32 = ctypes.WinDLL('user32.dll', winmode=0x800, use_last_error=True)
    shell32 = ctypes.WinDLL('shell32.dll', winmode=0x800, use_last_error=True)
    user32.CreateWindowExW.argtypes = [
        wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.LoadIconW.argtypes, user32.LoadIconW.restype = [wintypes.HINSTANCE, ctypes.c_void_p], wintypes.HICON
    user32.DestroyWindow.argtypes, user32.DestroyWindow.restype = [wintypes.HWND], wintypes.BOOL
    shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(win32.NOTIFYICONDATAW)]
    shell32.Shell_NotifyIconW.restype = wintypes.BOOL
    hwnd = user32.CreateWindowExW(0, 'STATIC', 'pwb-tray-probe', 0, 0, 0, 0, 0, None, None, None, None)
    if not hwnd:
        return None
    added = False
    try:
        icon = user32.LoadIconW(None, 32512)
        if not icon:
            return None
        data = win32.NOTIFYICONDATAW(cbSize=ctypes.sizeof(win32.NOTIFYICONDATAW),
                                     hWnd=hwnd, uID=1, uFlags=win32.NIF_ICON, hIcon=icon)
        if hasattr(ctypes, 'set_last_error'):
            ctypes.set_last_error(0)
        added = bool(shell32.Shell_NotifyIconW(win32.NIM_ADD, ctypes.byref(data)))
        if added:
            return None
        return f"0x{(ctypes.get_last_error() if hasattr(ctypes, 'get_last_error') else 0) & 0xffffffff:08x}"
    finally:
        try:
            if added:
                shell32.Shell_NotifyIconW(win32.NIM_DELETE, ctypes.byref(data))
        finally:
            user32.DestroyWindow(hwnd)


def _tray(required, *, verify_window=False):
    get_shell = ctypes.WinDLL('user32.dll', winmode=0x800).GetShellWindow
    get_shell.restype = wintypes.HWND
    if not get_shell():
        if required or verify_window:
            raise build.BuildError('The interactive tray check requires an Explorer desktop')
        print('::warning::Windows tray unverified. No interactive Explorer shell.')
        return 'unverified (no interactive Explorer shell)'
    try:
        result = subprocess.run([sys.executable, '-B', str(HERE / 'verify_tray_windows.py')],
                                stdout=subprocess.PIPE, timeout=270, check=True)
    except subprocess.CalledProcessError as exc:
        error = _probe_shell()
        # Missing controls, a broken app or an ordinary test error must fail.
        # Only a confirmed Explorer refusal on the hosted ARM desktop can
        # start the separate, real-window acceptance test.
        if (verify_window and not required and error == '0x80004005' and exc.returncode == 78
                and (exc.stdout or b'').splitlines() == [b'WINDOWS_EXPLORER_REFUSED']):
            result = subprocess.run([sys.executable, '-B', str(HERE / 'verify_tray_windows.py'),
                                     '--status-window'], stdout=subprocess.PIPE, timeout=270, check=True)
            lines = result.stdout.splitlines()
            if (not lines or lines[-1] != b'WINDOWS_STATUS_WINDOW_PASS' or b'WINDOWS_TRAY_PASS' in lines
                    or _probe_shell() != error):
                raise build.BuildError('Windows controls or the shell refusal could not be verified') from exc
            print('::warning::Explorer rejected the independent icon (0x80004005). '
                  'Tray unverified. Native window controls passed both login modes.')
            return 'unverified (Explorer 0x80004005). Native status window passed both login modes.'
        if error is not None:
            raise build.BuildError(f'Windows notification area rejected a minimal Win32 icon ({error})') from exc
        raise
    if b'WINDOWS_TRAY_PASS' not in result.stdout.splitlines():
        raise build.BuildError('No confirmation of Windows tray shutdown')
    return 'passed with Explorer and simulated login registry'


def _offline_core(archive):
    # Explicit offline lab only. No fetching, user database or system routes.
    with tempfile.TemporaryDirectory(prefix='pwb-native-') as name:
        data = Path(name).resolve()
        vpn_distribution.install(data, archive=archive)
        with patch.dict(os.environ, PWB_WINDOWS_PREFLIGHT_DATA=str(data)):
            _tests('tests.vpn.windows.test_vpn_core_windows195.InstalledWindowsCheck')
        report = vpn_port_windows.check(data)
        if not all(report.get(k) is True for k in ('ok', 'controller', 'socks5', 'child_stopped')):
            raise build.BuildError('Windows core authentication or shutdown was incomplete')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--dist', type=Path, required=True, help='verified Windows distribution folder')
    parser.add_argument('--expected-core', choices=('windows-amd64', 'windows-arm64'), required=True)
    controls = parser.add_mutually_exclusive_group()
    controls.add_argument('--verify-window-on-shell-error', action='store_true',
                          help='require native controls on Windows ARM64 when Explorer rejects independent icons')
    controls.add_argument('--require-tray', action='store_true', help='fail if no interactive shell is available')
    parser.add_argument('--core-archive', type=Path, help='offline lab only, pinned archive on a local disk')
    args = parser.parse_args(argv)
    if args.verify_window_on_shell_error and args.expected_core != 'windows-arm64':
        parser.error('the alternative controls check is for Windows ARM64 only')
    build.require_windows()
    if sys.version_info < (3, 13):
        parser.error('Python 3.13 or newer required')
    if vpn_distribution._target() != args.expected_core or not update_preflight._windows_x64_available():
        raise build.BuildError('Wrong Windows host or x64 Desktop unsupported')
    folder = args.dist.resolve(strict=True)
    build.check_subsystems(folder / build.GUI_EXE, folder / build.CLI_EXE)
    launch = build.verify_portable_cli(folder / build.CLI_EXE)
    if launch['core_target'] != args.expected_core:
        raise build.BuildError('Frozen CLI reported a different VPN architecture')
    _frozen_routes(folder / build.CLI_EXE)
    build.verify_launch(folder / build.GUI_EXE)
    with patch.dict(os.environ, PWB_WINDOWS_NATIVE_TEST='1'):
        _tests(*NATIVE)
    tray = _tray(args.require_tray, verify_window=args.verify_window_on_shell_error)
    if args.core_archive:
        _offline_core(args.core_archive)
    core = 'offline syntax and local authentication passed' if args.core_archive else 'not launched'
    summary = (f"### Windows runtime on {args.expected_core}\n\n"
               f"- Desktop {launch['desktop_mode']}, portable CLI, login arguments, loopback, archive lock and IP Helper passed\n"
               f"- Tray {tray}\n- VPN core {core}\n- System TUN and real sign-in remain unverified\n")
    print(summary)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as output:
            output.write(summary)


if __name__ == '__main__':
    main()
