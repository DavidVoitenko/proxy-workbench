"""The lasting helper of the whole-computer VPN, with the real system, on a disposable GitHub machine.

    python packaging/native_checks/stay_allowed.py [--program FILE]

`--program` is the finished program: the one inside the .app, the AppImage or the .exe. Without it this checkout is
installed with the Python of the system, which works on Linux only.

On macOS and Linux it runs as the ordinary user of the machine. On Windows a temporary account without rights plays the
person. In place of the window of the system `sudo`, or the administrator of the machine, starts the same command. Nobody
can press that window on a hosted machine, and it is the one that the program has always used.

One yes, then sessions without a question; another account and a changed core are refused; the files cannot be changed by
the person; the program and the helper are killed, and each time the network has to be as it was; an update asks once;
removing leaves nothing. The VPN server and the page behind it are on this machine, see `device_vpn`.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, suppress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn as device                 # noqa: E402
import split_tun                            # noqa: E402
from split_tun import CheckFailed, disposable, require, wait    # noqa: E402

WINDOWS = sys.platform == 'win32'
LIMIT = 1500 if sys.platform == 'win32' else 900
MARKS = ('proxy-workbench-device', 'proxy-workbench-helper', 'org.proxyworkbench.helper', 'elevated_host')
_WORD = re.compile(r'[\w.:/\\ -]{1,200}')
say = device.say


# ---------------------------------------------------------------- what needs rights

class Administrator:
    """Everything here that an ordinary account cannot do or see."""

    def __init__(self, program):
        self.program, self._children = program, {}

    def _sudo(self, *words):
        return [*words] if WINDOWS else ['sudo', '-n', *words]

    def output(self, *words):
        with suppress(OSError, subprocess.SubprocessError):
            return subprocess.run(self._sudo(*words), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=40).stdout.decode('utf-8', 'replace')
        return ''

    def observe(self):
        """The network as `device_vpn` compares it. Filters are shown to the administrator only."""
        if WINDOWS:
            return SEEN()
        before = device.output
        device.output = lambda *words, seconds=20: self.output(*words)
        try:
            return SEEN()
        finally:
            device.output = before

    def processes(self):
        if WINDOWS:
            rows = device.powershell('Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId) $($_.ExecutablePath) '
                                     '$($_.CommandLine)" }').splitlines()
        else:
            rows = self.output('ps', '-axww', '-o', 'pid=,command=').splitlines()
        return [row.strip() for row in rows if any(mark in row for mark in MARKS)
                and not re.search(r'Get-CimInstance|sudo -n|stay_allowed\.py|ps -axww', row)]

    def kill(self, pid):
        if WINDOWS:
            return self.output('taskkill.exe', '/F', '/PID', str(int(pid)))
        return self.output('kill', '-KILL', str(int(pid)))

    def files(self):
        """Every place where something of the helper could stay."""
        if WINDOWS:
            import winreg
            found = sorted(item.name for item in Path(os.environ['ProgramFiles']).iterdir())
            with suppress(OSError), winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Services\ProxyWorkbenchHelper'):
                found.append('service')
            return found
        places = ('/Library/PrivilegedHelperTools', '/Library/LaunchDaemons') if sys.platform == 'darwin' else (
            '/opt', '/etc/systemd/system', '/etc/systemd/system/sockets.target.wants')
        found = [f'{place}/{name}' for place in places for name in self.output('ls', '-A', place).split('\n') if name]
        run = '/private/var/run' if sys.platform == 'darwin' else '/run'
        found += [name for name in self.output('ls', '-A', run).split() if 'workbench' in name]
        if sys.platform == 'darwin':                # What launchd remembers about a name, also when nothing of it is left.
            found += [' '.join(row.split()) for row in self.output('launchctl', 'print-disabled', 'system').splitlines() if 'workbench' in row]
        listed = self.output('launchctl', 'list') if sys.platform == 'darwin' else self.output(
            'systemctl', 'list-units', '--all', '--plain', '--no-legend')
        return sorted(found + [row.split()[-1 if sys.platform == 'darwin' else 0] for row in listed.splitlines()
                               if 'workbench' in row])

    def ask(self, words):
        """The press on "Yes" in the window of the system: the command runs with rights. Returns its number."""
        require(all(type(word) is str and _WORD.fullmatch(word) for word in words), 'wrong_words', str(words))
        number = str(len(self._children))
        env = None if WINDOWS else {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C'}
        self._children[number] = subprocess.Popen(
            self._sudo(*self.program, *words), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=env)
        return number

    def ended(self, number):
        return self._children[number].poll()

    def touch_record(self, **changes):
        """Another version in the record of the helper, as after an update of the program."""
        from proxy_workbench.unblock.connection import elevated_helper
        path = elevated_helper.place().folder / elevated_helper.RECORD
        if WINDOWS:
            path.write_text(json.dumps(dict(json.loads(path.read_text()), **changes)))
        else:
            text = json.dumps(dict(json.loads(path.read_text()), **changes))
            subprocess.run(['sudo', '-n', 'tee', str(path)], input=text.encode(), stdout=subprocess.DEVNULL, check=True)
        return True

    def close_opt(self):
        """The images of GitHub let everybody write to /opt. Tells whether it was so."""
        if sys.platform != 'linux' or not os.stat('/opt').st_mode & 0o022:
            return False
        self.output('chmod', '755', '/opt')
        return True

    def lose(self):
        """A part of the helper disappears, as with a cleaning program."""
        if WINDOWS:
            return self.output('sc.exe', 'delete', 'ProxyWorkbenchHelper')
        from proxy_workbench.unblock.connection import elevated_helper
        return self.output('rm', str(elevated_helper.place().places[0]))

    def restart(self):
        """What a restart of the computer does to launchd and systemd, without one: only files on the disk count."""
        if sys.platform == 'darwin':
            label = 'org.proxyworkbench.helper'
            self.output('launchctl', 'bootout', f'system/{label}')
            time.sleep(1)
            return self.output('launchctl', 'bootstrap', 'system', f'/Library/LaunchDaemons/{label}.plist')
        if sys.platform == 'linux':
            self.output('systemctl', 'stop', 'proxy-workbench-helper.socket')
            self.output('systemctl', 'daemon-reexec')
            return self.output('systemctl', 'restart', 'sockets.target')
        return None


class Shell:
    """One Windows PowerShell for all looks at the machine. On a slow one each start takes longer than the look itself."""

    def __init__(self):
        env = {name: value for name, value in os.environ.items() if name.upper() != 'PSMODULEPATH'}
        self._child = subprocess.Popen(['powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', '-'], env=env,
                                       stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self._number = 0

    def run(self, script, ok=True):
        require('\n' not in script, 'one_line_required')
        self._number += 1
        mark = f'pwb-end-{self._number}'
        self._child.stdin.write(f'{script}\n\nWrite-Output "{mark}"\n\n'.encode())
        self._child.stdin.flush()
        rows = []
        while True:
            row = self._child.stdout.readline()
            require(row, 'powershell_ended')
            text = row.decode('utf-8', 'replace').rstrip('\r\n')
            if text == mark:
                return '\n'.join(rows) + '\n'
            rows.append(text)


SEEN = device.observe
_ASKED = ('observe', 'processes', 'kill', 'files', 'ask', 'ended', 'touch_record', 'lose', 'restart', 'close_opt')


class Desk:
    """Requests of the account without rights to the administrator of the machine, as files in a folder of this check."""

    def __init__(self, folder, administrator=None):
        self.folder, self.administrator, self._number, self._stop = Path(folder), administrator, 0, threading.Event()

    @staticmethod
    def _read_json(path, seconds=5.0):
        """Retry transient Windows sharing/permission errors briefly right after atomic replace."""
        end = time.monotonic() + seconds
        while True:
            try:
                return json.loads(path.read_text())
            except (PermissionError, FileNotFoundError, ValueError):
                if time.monotonic() > end:
                    raise
                time.sleep(.05)

    def __getattr__(self, name):
        if name not in _ASKED:
            raise AttributeError(name)

        def call(*values, **fields):
            self._number += 1
            place, answer = self.folder / f'ask-{self._number}', self.folder / f'answer-{self._number}.json'
            place.with_suffix('.new').write_text(json.dumps([name, values, fields]))
            place.with_suffix('.new').replace(place.with_suffix('.json'))
            try:
                wait(answer.exists, 'administrator_silent', 90, .02)
            except CheckFailed as exc:
                entries = sorted(p.name for p in self.folder.iterdir()) if self.folder.exists() else []
                raise CheckFailed(exc.code, f'ask-{self._number} {name} {values!r} {fields!r}; out={entries}') from exc
            good, value = self._read_json(answer)
            require(good, 'administrator_failed', f'{name}: {value}')
            return value
        return call

    def serve(self):
        number = 1
        while not self._stop.is_set():
            place = self.folder / f'ask-{number}.json'
            if not place.exists():
                time.sleep(.02)
                continue
            try:
                name, values, fields = self._read_json(place)
                require(name in _ASKED, 'wrong_request')
                answer = True, getattr(self.administrator, name)(*values, **fields)
            except Exception as exc:
                import traceback
                traceback.print_exc(file=sys.stderr)
                answer = False, f'{type(exc).__name__}: {exc}'
            fresh = self.folder / f'answer-{number}.new'
            with suppress(OSError):
                fresh.write_text(json.dumps(answer))
                fresh.replace(fresh.with_suffix('.json'))
            number += 1

    def close(self):
        self._stop.set()


# ---------------------------------------------------------------- the person

class Person:
    """The application of an ordinary account, with the real modules of the product."""

    def __init__(self, administrator):
        from proxy_workbench.unblock.connection import elevated, elevated_helper, elevated_host
        self.administrator, self.questions = administrator, []
        self.elevated, self.helper, self.host = elevated, elevated_helper, elevated_host
        place = elevated_helper.place()
        for target, name, value in (
                (elevated, '_command', lambda *rest: list(rest)), (elevated, '_ask', self._ask),
                (elevated, 'available', lambda: dict(platform=elevated.PLATFORM, how='window')),
                (type(place), 'problem', lambda here: None),        # This process runs from a checkout.
                (device, 'observe', administrator.observe), (device, 'processes', administrator.processes),
                (device, 'kill', administrator.kill)):
            mock.patch.object(target, name, value).start()

    def _ask(self, command, _how):
        number = self.administrator.ask(command)
        self.questions.append(command[0])

        def poll():
            code = self.administrator.ended(number)
            question.detail = f'exit {code}'
            return None if code is None else 'device_failed'
        question = SimpleNamespace(passed=True, detail=None, poll=poll, owns=lambda _peer: True, cancel=int, finish=int)
        return question

    def state(self):
        return self.helper.state()['state']


def restored(before, code):
    """Like that of `device_vpn`, with time for a machine where each look takes long."""
    seen, end = {}, time.monotonic() + (150 if WINDOWS else 40)
    while True:
        seen.update(now=device.observe(), left=device.processes())
        if seen['now'] == before and not seen['left']:
            return
        if time.monotonic() > end:
            raise CheckFailed(code, json.dumps(dict(before=before, **seen), indent=1))
        time.sleep(.5)


def refused(code, call, *values, **fields):
    from proxy_workbench.unblock.nodes.model import UnblockError
    try:
        call(*values, **fields)
    except UnblockError as exc:
        require(exc.code == code, 'refused_otherwise', f'{exc.code} {exc.detail} instead of {code}')
        return
    raise CheckFailed('not_refused', code)


def check_files(person):
    """Nothing of the helper can be changed, replaced or joined by the account."""
    here = person.helper.place()
    rows = [here.folder, *here.folder.rglob('*'), here.folder.parent, *getattr(here, 'places', ())]
    require(len(rows) > 4, 'helper_files_missing')
    for path in rows:
        if path.is_symlink():
            continue
        for name, change in (('write', lambda: path.open('ab').close()), ('create', lambda: (path / 'x').mkdir()),
                             ('rename', lambda: path.rename(path.with_name(path.name + 'x'))), ('mode', lambda: path.chmod(0o777))):
            if name == 'write' and path.is_dir() or name == 'create' and not path.is_dir() or path == here.folder.parent and name != 'create':
                continue
            try:
                change()
            except OSError:
                continue
            raise CheckFailed('helper_file_can_be_changed', f'{name} {path}')
    for path in here.folder.rglob('*.exe' if WINDOWS else '*'):
        with suppress(OSError):
            path.unlink()
            raise CheckFailed('helper_file_can_be_deleted', str(path))
    say(f'{len(rows)} files and folders, none can be changed')


def check_door(person):
    """Only three words open it, and another account gets nothing."""
    here, word = person.helper.place(), person.host.PROTOCOL
    for message in (dict(helper=word, do='stay'), dict(helper=word, do='session', path='/etc/passwd'), dict(token='x' * 64),
                    dict(op='start'), b'core'):
        channel = here.knock()
        try:
            channel.send(message)
            try:
                answer = channel.receive(60)
            except EOFError:
                continue
            raise CheckFailed('helper_answers_a_wrong_word', f'{message} {answer}')
        finally:
            channel.close()
    wait(lambda: not device.processes(), 'helper_goes_on', 40, .5)
    if not WINDOWS:
        probe = ('import socket, sys\ns = socket.socket(socket.AF_UNIX)\ns.settimeout(30)\n'
                 'try: s.connect(sys.argv[1])\nexcept PermissionError: sys.exit(7)\n'
                 f's.sendall(bytes(3) + bytes([32]) + {json.dumps(dict(helper=word, do="look"), separators=(",", ":")).encode()!r})\n'
                 'try: sys.exit(8 if s.recv(64) else 9)\nexcept ConnectionResetError: sys.exit(9)')
        require(len(json.dumps(dict(helper=word, do='look'), separators=(',', ':'))) < 256, 'wrong_probe')
        size = len(json.dumps(dict(helper=word, do='look'), separators=(',', ':')))
        probe = probe.replace('bytes([32])', f'bytes([{size}])')
        for user, expected in (('nobody', (7,)), ('root', (9,)), (None, (8,))):
            done = subprocess.run([*(['sudo', '-n', '-u', user] if user else []), '/usr/bin/python3', '-c', probe, str(here.socket)],
                                  cwd='/', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=60)
            require(done.returncode in expected, 'wrong_account_is_served' if user else 'own_account_is_refused',
                    f'{user} {done.returncode} {done.stderr[-500:]}')
        say('another account does not even get in, and the number of the account is compared again')
    require(person.helper.answers(), 'helper_silent')
    wait(lambda: not device.processes(), 'helper_goes_on', 40, .5)


def check_session(person, data, rows, exit_, root, before):
    """The whole computer without a question, closed when the core is gone, and everything back afterwards."""
    asked = len(person.questions)
    with device.session(data, kill_switch=True) as found:
        device.begin(found, rows)
        require(device.inside(device.source(device.TARGET)), 'traffic_not_captured')
        for node in rows:
            found.select(node.name)
            device.reply(device.TARGET, exit_, root, node.name)
            device.reply(device.SERVICE, exit_, root, node.name)
        address = device.first_address('first.' + device.SERVICE)
        require(device.inside(address), 'dns_past_the_vpn', str(address))
        require(not device.reaches_outside(), 'traffic_past_the_exit')
        request = found._device.request
        for word in ('stay', 'leave', 'shell', 'install', 'look'):
            refused('invalid_request', request, word, path='/tmp/x', command='id')
        for path, body in (('/configs?force=true', dict(path='/etc/passwd')), ('/configs', dict(payload='{}'))):
            refused('not_allowed', request, 'call', run=1, method='PUT', path=path, body=body)
        with mock.patch.object(person.elevated, 'other_vpn', lambda: False):     # It would notice our own adapter first.
            refused('device_busy', person.elevated.Device(data).__enter__)
        refused('device_busy', person.helper.forget)
        device.reply(device.TARGET, exit_, root, found.state()['current']['name'])
        device.kill(device.core_pid())
        require(not device.reaches_outside(seconds=2), 'leak_without_a_core')
        wait(lambda: found.state()['restarts'] and found.state()['state'] == 'on', 'core_did_not_return', 40)
    restored(before, 'not_restored_after_stop')
    require(device.reaches_outside(), 'network_lost_after_stop')
    require(len(person.questions) == asked, 'question_in_spite_of_the_helper', str(person.questions))


def check_changed_core(person, data, before):
    from proxy_workbench.vpn import distribution
    binary, digest, version = distribution.resolve_pinned(data)
    with tempfile.TemporaryDirectory() as folder:
        other = Path(folder).resolve() / Path(binary).name
        raw = bytearray(Path(binary).read_bytes())
        raw[-1] ^= 1
        other.write_bytes(raw)
        other.chmod(0o700)
        with mock.patch.object(distribution, 'resolve_pinned', lambda _data: (other, digest, version)):
            refused('binary_mismatch', person.elevated.Device(data).__enter__)
    restored(before, 'not_restored_after_a_changed_core')
    say('a core with one changed byte does not run')


def check_killed_helper(person, data, rows, before):
    with device.session(data, kill_switch=True) as found:
        device.begin(found, rows)
        helpers = [row for row in device.processes() if 'proxy-workbench-device' not in row]
        require(helpers, 'helper_process_not_found', '\n'.join(device.processes()))
        # The second process on macOS and Linux has the same name. It is the younger one and has to stay alive.
        pids = sorted(int(row.split()[0]) for row in helpers)
        parent = pids if WINDOWS else pids[:1] if len(pids) < 3 else pids[:-1]
        say(f'killing {parent} of {pids}')
        for pid in parent:
            device.kill(pid)
        wait(lambda: found.state()['state'] == 'off', 'session_did_not_end', 40)
        require(found.state()['code'] == 'device_lost', 'wrong_end', str(found.state()['code']))
        restored(before, 'not_restored_after_killed_helper')
    require(device.reaches_outside(), 'network_lost_after_killed_helper')
    say('killed helper, everything is back')


def check_killed_application(data, rows, before, folder):
    """Another process of the same account connects through the helper and is killed."""
    message = json.dumps(dict(data=str(data), nodes=[dict(options=row.options, name=row.name) for row in rows]))
    child = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--application', device.TEST_URL],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=folder)
    try:
        child.stdin.write(message.encode() + b'\n')
        child.stdin.flush()
        line = child.stdout.readline().decode().strip()
        require(line == 'on', 'application_not_connected', line)
        require(device.inside(device.source(device.TARGET)) and device.processes(), 'traffic_not_captured')
    finally:
        child.kill()
        child.wait(10)
        child.stdin.close()
        child.stdout.close()
    restored(before, 'not_restored_after_killed_application')
    say('killed application, everything is back')


def application(test_url):
    """The application that is going to be killed. It may not ask: nobody would answer."""
    from proxy_workbench.unblock.connection import elevated, elevated_helper
    mock.patch.object(elevated, 'available', lambda: dict(platform=elevated.PLATFORM, how='window')).start()
    mock.patch.object(type(elevated_helper.place()), 'problem', lambda here: None).start()
    mock.patch.object(elevated, '_ask', lambda *_: sys.exit('question')).start()
    return device.application(test_url)


def _leftover_details(person, files):
    """Describe exactly what remains on disk or in the service manager when cleanup fails."""
    now_files = person.administrator.files()
    diff = sorted(set(now_files) ^ set(files))
    contents = {}
    roots = ([Path(os.environ['ProgramFiles'])] if WINDOWS else
             [Path('/Library/PrivilegedHelperTools')] if sys.platform == 'darwin' else [Path('/opt')])
    for root in roots:
        with suppress(OSError):
            for entry in root.iterdir():
                if 'workbench' in entry.name.lower():
                    if entry.is_dir():
                        with suppress(OSError):
                            contents[str(entry)] = sorted(str(p.relative_to(entry)) for p in entry.rglob('*'))[:40]
                    else:
                        contents[str(entry)] = 'file'
    return json.dumps(dict(state=person.state(), diff=diff, contents=contents, processes=device.processes()), indent=1)


def check_end(person, before, files, code):
    """Nothing of the helper is left anywhere."""
    try:
        wait(lambda: person.state() == 'absent' and person.administrator.files() == files, code, 30, .5)
    except CheckFailed as exc:
        raise CheckFailed(code, _leftover_details(person, files)) from exc
    restored(before, code)


def check_undo(command, folder):
    """"Remove everything" and the uninstaller of Windows run this command of the finished program."""
    data = ['--data', str(Path(folder) / 'nothing')]
    if command[0].endswith('.AppImage'):            # A portable copy keeps its data beside itself, in a folder of its own.
        private = Path(folder) / 'portable'
        private.mkdir(mode=0o700)
        command, data = [shutil.copy2(command[0], private)], []
    done = subprocess.run([*command, 'unblock', 'undo', '--yes', '--json', *data], cwd=folder,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    text = done.stdout.decode('utf-8', 'replace')
    try:
        rows = {row['step']: row['state'] for row in json.loads(text.strip().splitlines()[-1])['steps']}
    except (ValueError, IndexError, KeyError):
        raise CheckFailed('undo_without_an_answer', f'{done.returncode} {text[-800:]} {done.stderr[-1500:]}') from None
    require(rows.get('helper') == 'done', 'undo_left_the_helper', str(rows))


def scenario(administrator, command, archive=None):
    """Everything that the account without rights does, from the first yes to the end."""
    from proxy_workbench.unblock.nodes.model import UnblockError
    person = Person(administrator)
    helper = person.helper
    with tempfile.TemporaryDirectory(prefix='pwb-stay-') as work, ExitStack() as stack:
        data, (binary, _, version) = split_tun.prepare_core(work, archive)
        authority = split_tun.Authority(work, (device.SERVICE,))
        before, files = device.observe(), administrator.files()
        require(device.reaches_outside(), 'machine_without_network')
        exit_ = stack.enter_context(device.Exit(authority.server, ('ss', 'socks5', 'http')))
        server = device.Server(binary, exit_, work)
        stack.callback(server.stop)
        server.start()
        rows = device.nodes(server, exit_)
        stack.enter_context(device.limited(LIMIT))
        try:
            require(person.state() == 'absent', 'machine_has_a_helper')
            with device.session(data, kill_switch=False) as found:      # Whoever says no: as before, and nothing stays.
                device.begin(found, rows[:1])
            restored(before, 'not_restored_after_a_question')
            require((person.questions, administrator.files()) == ([person.host.PROTOCOL], files), 'something_was_installed')
            say('without the permission it asks and leaves nothing')

            if sys.platform == 'linux' and os.stat('/opt').st_mode & 0o022:
                refused('helper_folder_unavailable', helper.allow)
                require(administrator.files() == files, 'refused_attempt_left_something')
                administrator.close_opt()
                person.questions.pop()
                say('a folder that everybody can write to is refused')
            started = time.monotonic()
            helper.allow()
            say(f'installed in {time.monotonic() - started:.1f} s')
            require((helper.state(), person.questions[1:]) == (dict(state='ready', works=True), ['stay']), 'not_installed',
                    f'{helper.state()} {person.questions}')
            wait(lambda: not device.processes(), 'helper_runs_without_a_session', 40, .5)
            check_files(person)
            check_door(person)
            for _ in range(2):
                check_session(person, data, rows, exit_, authority.root, before)
            say('two sessions without a question')
            check_changed_core(person, data, before)
            check_killed_application(data, rows, before, work)
            check_killed_helper(person, data, rows, before)
            administrator.restart()
            wait(lambda: person.state() == 'ready', 'helper_gone_after_a_restart', 30, .5)
            check_session(person, data, rows[:1], exit_, authority.root, before)
            say('ready again after a restart of the service manager')

            administrator.touch_record(version='1.0.0')
            require(helper.state() == dict(state='old', works=True), 'old_version_not_noticed')
            asked = len(person.questions)
            with device.session(data, kill_switch=False) as found:      # Nobody in front of it: the old one works.
                found.quiet = lambda: True
                device.begin(found, rows[:1])
            restored(before, 'not_restored_after_an_old_helper')
            require(len(person.questions) == asked, 'question_for_an_empty_chair')
            with device.session(data, kill_switch=False) as found:
                device.begin(found, rows[:1])
            restored(before, 'not_restored_after_a_renewal')
            require((person.questions[asked:], person.state()) == (['stay'], 'ready'), 'not_renewed', str(person.questions))
            say('an update of the program asks once')

            asked, early = len(person.questions), helper.place().knock()
            try:
                helper.forget()                     # While another program of the account waits with an open connection.
                require(len(person.questions) == asked, 'question_for_giving_back')
                answer = None
                with suppress(EOFError, TimeoutError):
                    early.send(dict(helper=person.host.PROTOCOL, do=helper.SESSION))
                    answer = early.receive(30)
                require(answer is None or 'fatal' in answer, 'session_after_the_permission_was_taken_back', str(answer))
                say(f'who has connected before gets nothing any more: {answer}')
            finally:
                early.close()
            check_end(person, before, files, 'helper_left_something')
            say('taken away without a question, nothing is left')

            helper.allow()
            administrator.lose()
            wait(lambda: person.state() == 'broken', 'loss_not_noticed', 30, .5)
            helper.forget()
            require(person.questions[-2:] == ['stay', 'leave'], 'wrong_questions', str(person.questions))
            check_end(person, before, files, 'broken_helper_left_something')
            say('a broken one goes too, with a question')

            with device.session(data, kill_switch=False) as found:      # The page offers it when the first session still runs.
                device.begin(found, rows[:1])
                helper.allow()
                require((person.state(), found.state()['state'], person.questions[-2:]) == ('ready', 'on', [person.host.PROTOCOL, 'stay']),
                        'not_installed_beside_a_session', f'{person.state()} {found.state()["state"]} {person.questions}')
                refused('device_busy', helper.forget)
                device.reply(device.TARGET, exit_, authority.root, rows[0].name)
            restored(before, 'not_restored_after_an_installation_beside_a_session')
            say('it can be allowed while the whole computer is connected')
            check_undo(command, work)
            check_end(person, before, files, 'undo_left_something')
            say('the finished program removes it with its own command')
        except UnblockError as exc:
            raise CheckFailed('refused_' + exc.code, f'{exc.detail}\nquestions: {person.questions}\nfiles: '
                              f'{sorted(set(administrator.files()) ^ set(files))}\n' + '\n'.join(administrator.processes())) from exc
        except CheckFailed as exc:
            exc.detail += f'\nquestions: {person.questions}\nfiles: {sorted(set(administrator.files()) ^ set(files))}\nserver: {server.log()}'
            raise
        finally:
            with suppress(Exception):
                if person.state() != 'absent':
                    helper.forget()
    return dict(ok=True, platform=person.elevated.PLATFORM, version=version, questions=len(person.questions), restored=True)


# ---------------------------------------------------------------- Windows

def as_user(request):
    """The account without rights."""
    if request.get('stranger'):
        return stranger()
    from proxy_workbench.unblock.connection import elevated_windows as windows
    require(not windows.administrator(), 'ordinary_user_required')
    return scenario(Desk(Path(request['result']).parent), [str(Path(request['folder']) / request['cli'])])


def stranger():
    """A third account: it may neither start the service nor open the pipe that waits for the first one."""
    import ctypes
    from proxy_workbench.unblock.connection import elevated_helper_windows as service, elevated_windows as windows
    for rights in (0x10, 0x20, 2, 0x10000, 0x40000):        # Start, stop, change, delete, other rights.
        try:
            with service._service(rights):
                raise CheckFailed('stranger_reaches_the_service', hex(rights))
        except OSError as exc:
            require(exc.winerror == 5, 'wrong_refusal', str(exc))

    def knock():
        handle = windows._dll('kernel32').CreateFileW(rf'\\.\pipe\{service.PIPE}', service._TALK, 0, None, 3, 0x40110000, None)
        error = ctypes.get_last_error()
        require(handle in (None, windows._BAD), 'stranger_opens_the_pipe')
        return error == 5                       # 2: the service is just starting and has no pipe yet.
    wait(knock, 'pipe_not_found', 60)
    return dict(ok=True)


def on_windows(program, archive):
    """The administrator of the machine: gives the account its "Yes" and looks at what it cannot see."""
    import windows_login as login
    device.powershell = Shell().run
    administrator = Administrator([str(program), '--wireguard-guard', 'device'])
    with split_tun.Machine() as machine:
        account = login.create_account(machine)
        folder = login.stage(machine, account)
        cli = program.with_name('proxy-workbench-cli.exe')
        shutil.copyfile(cli, folder / cli.name)
        desk = Desk(folder / 'out', administrator)
        thread = threading.Thread(target=desk.serve, daemon=True)
        thread.start()
        try:
            report = login.run_child(account, folder, Path(__file__).name, dict(folder=str(folder), cli=cli.name), LIMIT)
        finally:
            desk.close()
            thread.join(10)
    return dict(report, stranger=check_stranger(administrator))


def check_stranger(administrator):
    """The helper belongs to this very account, and a fresh account without rights tries to use it."""
    import windows_login as login
    from proxy_workbench.unblock.connection import elevated_helper as helper, elevated_helper_windows as service, elevated_windows as windows
    person = Person(administrator)
    helper.allow()
    try:
        require(windows.closed_folder(helper.place().folder, service._FOLDER), 'folder_is_open')
        with split_tun.Machine() as machine:
            account = login.create_account(machine)
            folder = login.stage(machine, account)
            stop = threading.Event()

            def awake():
                while not stop.is_set():            # The pipe waits half a minute for its account.
                    with suppress(Exception):
                        helper.place()._wake()
                    stop.wait(2)
            thread = threading.Thread(target=awake, daemon=True)
            thread.start()
            try:
                login.run_child(account, folder, Path(__file__).name, dict(stranger=True), 120)
            finally:
                stop.set()
                thread.join(10)
    finally:
        wait(lambda: not device.processes(), 'helper_goes_on', 60, .5)
        helper.forget()
    try:
        wait(lambda: person.state() == 'absent', 'helper_left_something', 30, .5)
    except CheckFailed as exc:
        raise CheckFailed('helper_left_something', _leftover_details(person, [])) from exc
    return 'refused'


# ---------------------------------------------------------------- start

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--program', type=Path, help='the finished program instead of this checkout')
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    for name in ('--application', '--rescue', '--limit'):
        parser.add_argument(name, help=argparse.SUPPRESS)
    parser.add_argument('--as-user', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.as_user:
        import windows_login
        return windows_login.child_main(args.as_user, as_user)
    if args.application:
        try:
            disposable(device.PLATFORMS)
        except CheckFailed:
            return 2
        return application(args.application)

    def action():
        disposable(device.PLATFORMS)
        program = args.program and args.program.resolve(strict=True)
        if WINDOWS:
            require(program, 'program_required')
            return on_windows(program, args.archive)
        require(os.geteuid(), 'ordinary_user_required')
        require(subprocess.run(['sudo', '-n', 'true']).returncode == 0, 'sudo_without_a_password_required')
        from proxy_workbench.unblock.connection import elevated, elevated_helper
        if program:
            words, command = [str(program), '--wireguard-guard', 'device'], [str(program)]
        else:
            require(elevated_helper._system_python(), 'python_of_the_system_required', sys.executable)
            words, command = elevated._command(), [sys.executable, '-B', '-m', 'proxy_workbench']
            os.environ['PYTHONPATH'] = str(ROOT)
        return scenario(Administrator(words), command, args.archive)

    return split_tun.finish('The lasting helper of the whole-computer VPN', action)


if __name__ == '__main__':
    raise SystemExit(main())
