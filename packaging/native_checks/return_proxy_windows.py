"""End the finished program and its watching process in one moment, as a power cut does, and sign in again.

The program connects to a server of our own on this machine and points Windows at itself. Then every process of it is
stopped at once, so nobody can give the settings back. The settings must still show the closed port, which is what people
see after a power cut. The saved line in RunOnce is then started exactly as Windows does it: taken out first, started then.

    python packaging/native_checks/return_proxy_windows.py FOLDER      a folder with the finished programs
    python packaging/native_checks/return_proxy_windows.py             the sources

A machine of GitHub cannot be switched off and on in the middle of a job, so the sign-in itself is not a real one. The
last part gives the line to runonce.exe, the part of Windows that does this at a sign-in.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import ctypes as c
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from split_tun import ROOT, Machine, disposable, finish, require, wait, windows_tool  # noqa: E402
from system_proxy_windows import Windows  # noqa: E402

ONCE = r'HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce'
NAME = 'ProxyWorkbenchReturnProxy'


def stored():
    """The line as Windows has it. reg.exe would spoil the letters of other languages on the way."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ONCE.partition('\\')[2]) as key:
            line, kind = winreg.QueryValueEx(key, NAME)
    except FileNotFoundError:
        return None
    require(kind == winreg.REG_SZ, 'line_unreadable')
    return line


def take_out():
    subprocess.run([windows_tool('reg.exe'), 'delete', ONCE, '/v', NAME, '/f'], check=True, capture_output=True, timeout=30)


def family(names, home):
    """Every process of the program and its component, by the folder of its file."""
    script = ('Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId)|$($_.ExecutablePath)|$($_.CommandLine)" }')
    shell = str(Path(windows_tool('WindowsPowerShell')) / 'v1.0' / 'powershell.exe')
    done = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command', script], capture_output=True, timeout=60)
    found = []
    for row in done.stdout.decode('utf-8', 'replace').splitlines():
        pid, _, rest = row.partition('|')
        path, _, line = rest.partition('|')
        ours = any(str(name).casefold() in path.casefold() for name in names)
        if pid.isdecimal() and int(pid) != os.getpid() and (ours or str(home).casefold() in line.casefold()):
            found.append(int(pid))
    return found


def power_cut(pids):
    """Stop all of them first. A process that ends alone would be seen by another one, which gives the settings back."""
    kernel, native = c.WinDLL('kernel32', use_last_error=True), c.WinDLL('ntdll')
    kernel.OpenProcess.restype = c.c_void_p
    handles = [c.c_void_p(kernel.OpenProcess(0x1F0FFF, False, pid)) for pid in pids]
    require(all(handle.value for handle in handles), 'process_not_opened')
    for handle in handles:
        native.NtSuspendProcess(handle)
    for handle in handles:
        kernel.TerminateProcess(handle, 1)
    for handle in handles:
        kernel.WaitForSingleObject(handle, 20000)
        kernel.CloseHandle(handle)


class Program:
    """The finished program in a home folder of its own."""

    def __init__(self, folder, home, own):
        from ci_windows import environment
        self.folder, self.home, self.own = folder, home, own
        self.env = environment(home)
        self.data = home / 'Local' / 'proxy-workbench'
        self.command = ([str(folder / 'proxy-workbench-cli.exe')] if folder else [sys.executable, '-m', 'proxy_workbench'])
        self.cwd = str(home if folder else ROOT)
        if not folder:
            self.env['PROXY_WORKBENCH_DATA'] = str(self.data)
        self.names = [folder or home, self.data]

    def ask(self, *arguments, data=b'', codes=(0,)):
        done = subprocess.run([*self.command, 'unblock', '--data', str(self.data), *arguments], input=data, env=self.env,
                              cwd=self.cwd, capture_output=True, timeout=240)
        require(done.returncode in codes, 'command_failed', f'{arguments}: {done.returncode} '
                + (done.stdout + done.stderr)[-1500:].decode('utf-8', 'replace'))
        return done.stdout.decode('utf-8', 'replace')

    @contextmanager
    def connected(self, system):
        log = self.home / 'up.log'
        with log.open('wb') as output:
            process = subprocess.Popen([*self.command, 'unblock', '--data', str(self.data), 'up', '--install', '--system-proxy',
                                        '--mode', 'all'], env=self.env, cwd=self.cwd, stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT)
        try:
            def on():
                require(process.poll() is None, 'did_not_connect', log.read_text(encoding='utf-8', errors='replace')[-2000:])
                return system.active()
            port = wait(on, 'proxy_not_on', 180, .5)['HTTP'][1]
            wait(lambda: stored(), 'line_missing', 10)
            yield port
        finally:
            if process.poll() is None:
                power_cut(family(self.names, self.home))
            process.wait(20)

    def journal(self):
        return self.home / '.proxy-workbench' / 'system-proxy' / 'system-proxy-recovery.json'

    def sign_in(self, code):
        line = stored()
        require(line, 'line_missing')
        if self.folder:
            require(line.startswith(('"' if ' ' in str(self.folder) else '') + str(self.folder / 'proxy-workbench-gui.exe')),
                    'wrong_program', line)
        require('--return-proxy' in line and str(self.data) in line and len(line) <= 260, 'wrong_line', line)
        take_out()
        done = subprocess.run(line, cwd=windows_tool(''), env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=120)
        require(done.returncode == code, 'line_failed', f'{done.returncode}: {line}')
        require(stored() is None, 'line_came_back')
        wait(lambda: not family(self.names, self.home), 'program_left_running', 20)


def closed(port):
    import socket
    with socket.socket() as probe:
        probe.settimeout(3)
        return probe.connect_ex(('127.0.0.1', port)) != 0


def by_windows(program, system, before):
    """The same through the part of Windows that works on these keys at a sign-in. Its behaviour is only reported."""
    for option in ('/AlternateShellStartup', '/Explorer'):
        process = subprocess.Popen([windows_tool('runonce.exe'), option], env=program.env, cwd=windows_tool(''))
        try:
            end = time.monotonic() + 45
            while time.monotonic() < end:
                if stored() is None and system.saved() == before:
                    return option
                time.sleep(1)
        finally:
            if process.poll() is None:
                process.kill()
    return 'did not start the line here'


def on_a_stick(folder, home, env):
    """The same program with the mark of a portable copy. Its line may open no window about the profile and make no folders."""
    from proxy_workbench.desktop import host
    copy = home / 'Kit'
    shutil.copytree(folder, copy)
    host.portable_marker(copy).write_text(json.dumps(dict(
        schema=1, product='proxy-workbench', data='data', cache='cache', logs='logs')), encoding='utf-8')
    before = sorted(path.name for path in copy.iterdir())
    try:
        done = subprocess.run([copy / 'proxy-workbench-gui.exe', '--return-proxy', '--data', str(home / 'Elsewhere')], env=env,
                              cwd=windows_tool(''), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=60)
    except subprocess.TimeoutExpired:
        require(False, 'window_at_the_sign_in')
    require(done.returncode == 0, 'line_failed', str(done.returncode))
    require(sorted(path.name for path in copy.iterdir()) == before, 'profile_touched')
    return True


def check(folder):
    from release_start import server
    disposable(('win32',))
    system, notes = Windows(), {}
    require(stored() is None, 'line_exists')
    # The name with a space and other letters is a part of the check.
    with (server() as own, Machine() as machine,
          tempfile.TemporaryDirectory(prefix='pwb-', ignore_cleanup_errors=True) as temp):
        original = system.saved()
        machine.change('system_proxy', None, system.undo(original), attempts=3)
        notes.update(system.prepare(machine))
        require(not system.active(), 'proxy_already_on')
        before = system.saved()
        home = Path(temp).resolve() / 'Имя Name'
        program = Program(folder, home, own)
        program.ask('add', data=own.key('127.0.0.1').encode())

        if folder:
            notes['portable_copy'] = on_a_stick(folder, home, program.env)
        with program.connected(system):
            program.ask('down')
            wait(lambda: system.saved() == before and stored() is None, 'line_left_after_disconnect', 60)
        require(not program.journal().exists(), 'record_left')

        with program.connected(system) as port:
            mine = system.active()
            power_cut(family(program.names, home))
        require(closed(port) and system.active() == mine and stored(), 'no_power_cut')     # What a person finds.
        program.sign_in(0)
        require(system.saved() == before and not system.active() and not program.journal().exists(), 'not_given_back')

        with program.connected(system):
            power_cut(family(program.names, home))
        foreign = dict(system.saved(), ProxyEnable=[1, 4], ProxyServer=['other.invalid:8080', 1])
        system.put(foreign)
        program.sign_in(1)
        require(system.saved() == foreign, 'foreign_proxy_changed')
        system.put(before)
        program.ask('undo', '--yes')
        require(system.saved() == before and not program.journal().exists(), 'record_left')

        with program.connected(system):
            power_cut(family(program.names, home))
        notes['runonce_exe'] = by_windows(program, system, before)
        if stored():
            program.sign_in(0)
        require(system.saved() == before, 'not_given_back')
        program.ask('undo', '--everything', '--yes')
        require(not program.data.exists() and stored() is None, 'something_left')
        system.put(original)
        wait(lambda: system.saved() == original, 'original_not_restored')
    return dict(ok=True, program=str(folder or 'sources'), after_disconnect=True, after_power_cut=True, foreign_kept=True, **notes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    parser.add_argument('folder', nargs='?', type=Path)
    args = parser.parse_args(argv)
    return finish('Proxy settings after a power cut', lambda: check(args.folder and args.folder.resolve()))


if __name__ == '__main__':
    raise SystemExit(main())
