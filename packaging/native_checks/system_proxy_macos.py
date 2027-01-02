"""Switch the real macOS system proxy on a disposable GitHub machine and take it back.

Runs desktop sessions of Proxy Workbench with a small local gateway. Every result
is read with Apple's own networksetup and scutil and confirmed by a separate
client. The sessions end normally, by SIGKILL while active, by SIGKILL between and
during the two writes, and by an edit from outside. The last part repeats the
change as one commit with a granted right, as after the system password window.

The other system proxy check reuses the gateway and the sessions from this file.
"""
from __future__ import annotations

import argparse
from contextlib import suppress
import json
import os
from pathlib import Path
import re
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))

from split_tun import LOCAL, Machine, disposable, finish, require, wait  # noqa: E402

LIMIT = 420
MARKER = 'proxy-workbench-native-check'
SITE = 'proxy-workbench.invalid'
_NETWORKSETUP = '/usr/sbin/networksetup'
_OPTIONS = {'HTTP': 'webproxy', 'HTTPS': 'securewebproxy'}
_HEAD = 65536


# ---------------------------------------------------------------- shared by both platforms

class _Request(socketserver.BaseRequestHandler):
    def handle(self):
        data = b''
        with suppress(OSError):
            self.request.settimeout(20)
            while b'\r\n\r\n' not in data and len(data) < _HEAD:
                part = self.request.recv(4096)
                if not part:
                    return
                data += part
            method, target = data.split(b' ', 2)[:2]
            target = target.decode('ascii', 'replace')
            self.server.seen.append((method.decode('ascii', 'replace'), target))
            if method != b'CONNECT':
                status, body = ('200 OK', MARKER) if SITE in target else ('502 Bad Gateway', '')
                self.request.sendall(f'HTTP/1.1 {status}\r\nContent-Length: {len(body)}\r\n'
                                     f'Connection: close\r\n\r\n{body}'.encode('ascii'))
            elif SITE in target:
                self.request.sendall(b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n')
            else:
                # The job itself may use the system proxy. Keep its connections working.
                host, _, port = target.rpartition(':')
                with socket.create_connection((host.strip('[]'), int(port)), 10) as upstream:
                    self.request.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                    self._relay(upstream)

    def _relay(self, upstream):
        def copy(source, target):
            with suppress(OSError):
                while part := source.recv(_HEAD):
                    target.sendall(part)
            with suppress(OSError):
                target.shutdown(socket.SHUT_WR)

        for side in (self.request, upstream):
            side.settimeout(120)
        back = threading.Thread(target=copy, args=(upstream, self.request), daemon=True)
        back.start()
        copy(self.request, upstream)
        back.join()


class Gateway(socketserver.ThreadingTCPServer):
    """An HTTP proxy that answers for one test name and passes other HTTPS connections on."""
    daemon_threads = True
    address = (LOCAL, 0)

    def __init__(self):
        super().__init__(self.address, _Request)
        self.seen = []
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def __exit__(self, *exc):
        # Stop the selector before closing the socket on Windows.
        self.shutdown()
        super().__exit__(*exc)


class Owner:
    """The desktop process under test, with a private home and one session."""

    def __init__(self, system, home, port, mode):
        self.journal = Path(home) / '.proxy-workbench' / 'system-proxy' / 'system-proxy-recovery.json'
        self.states = []
        self.child = subprocess.Popen([*system.command, '--owner', str(port), '--mode', mode],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding='utf-8',
                                      env=dict(os.environ, HOME=str(home), USERPROFILE=str(home)))
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        for line in self.child.stdout:
            self.states.append(json.loads(line))

    def reaches(self, state, code='', *, seconds=30):
        wait(lambda: self.states and self.states[-1]['state'] == state or self.child.poll() is not None,
             f'session_not_{state}', seconds)
        self.reader.join(0.5)
        require(self.states and (self.states[-1]['state'], self.states[-1]['code']) == (state, code),
                f'session_not_{state}', json.dumps(self.states))

    def stop(self):
        self.child.stdin.write('stop\n')
        self.child.stdin.flush()

    def close(self):
        with suppress(OSError):
            self.child.kill()
        self.child.wait(10)
        self.reader.join(5)
        with suppress(OSError):
            self.child.stdin.close()
        self.child.stdout.close()


def run_owner(system, port, mode):
    """One real desktop session. Only the choice of a gateway is replaced."""
    from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime

    gateway = sp.Gateway('native-check', LOCAL, port, 1, True, False)
    runtime.select = lambda app, allow_public=False: SimpleNamespace(
        port=port, personal=True, probe=lambda _: gateway)
    system.interrupt(mode)
    manager = runtime.Manager(None, runtime.default_dir(), *runtime.native())
    if mode == 'recover':
        plan = manager.action(dict(action='inspect'))
        require(plan['plan'] == 'restore', 'recovery_not_offered', json.dumps(plan.get('code')))
        manager.action(dict(action='recover', confirm=True, review=plan['review']))
    else:
        offer = manager.action(dict(action='prepare', allow_public=False))
        manager.action(dict(action='start', confirm=True, allow_public=False, review=offer['review']))

    def listen():
        sys.stdin.readline()
        manager.action(dict(action='stop'))

    threading.Thread(target=listen, daemon=True).start()
    last = None
    while True:
        status = {key: manager.status()[key] for key in ('state', 'code')}
        if status != last:
            print(json.dumps(status), flush=True)
            last = status
        if status['state'] in ('off', 'error', 'recovery'):
            return 0
        time.sleep(0.05)


def die():
    """No cleanup of any kind, like Force Quit or End task."""
    os.kill(os.getpid(), signal.SIGTERM if os.name == 'nt' else signal.SIGKILL)
    time.sleep(10)


def _restored(system, owner, before, mode):
    wait(lambda: (system.saved(), system.active()) == before and not owner.journal.exists(),
         f'not_restored_after_{mode}', 40)


def session(system, folder, gateway, mode):
    before = system.saved(), system.active()
    with tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as home:
        owner = Owner(system, home, gateway.port, mode)
        try:
            if mode in ('stop', 'kill', *system.farewells):
                owner.reaches('active')
                wait(lambda: system.active() == dict.fromkeys(('HTTP', 'HTTPS'), (LOCAL, gateway.port)),
                     'route_not_active')
                gateway.seen.clear()
                system.fetch()
                require(('CONNECT', SITE + ':443') in gateway.seen, 'https_not_through_gateway', str(gateway.seen))
                if mode == 'stop':
                    owner.stop()
                    owner.reaches('off')
                else:
                    if mode != 'kill':
                        # The system ends the process right after its answer, and its watcher a moment later.
                        system.say_goodbye(owner.child.pid)
                        require(not owner.journal.exists(), 'answered_before_the_settings_were_back')
                    owner.child.kill()
            else:
                wait(lambda: owner.child.poll() is not None, 'owner_did_not_die', 30)
                require(not any(row['state'] == 'active' for row in owner.states), 'interrupted_too_late')
            _restored(system, owner, before, mode)
        finally:
            owner.close()


def conflict(system, folder, gateway, other):
    """An edit from outside ends the session and survives. Recovery needs a new approval."""
    before = system.saved(), system.active()
    with tempfile.TemporaryDirectory(dir=folder, ignore_cleanup_errors=True) as home:
        owner = Owner(system, home, gateway.port, 'conflict')
        try:
            owner.reaches('active')
            mine = system.saved()
            foreign = system.edited(mine, other.port)
            system.put(foreign)
            owner.reaches('recovery', 'settings_changed')
        finally:
            owner.close()
        require(system.saved() == foreign and owner.journal.exists(), 'foreign_edit_lost')
        system.put(mine)
        again = Owner(system, home, gateway.port, 'recover')
        try:
            again.reaches('off')
            _restored(system, again, before, 'recovery')
        finally:
            again.close()


def run(system):
    with Machine(limit=LIMIT) as machine, Gateway() as gateway, Gateway() as other, \
            tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        original = system.saved()
        # The guard process puts the original back even if this one disappears.
        machine.change('system_proxy', None, system.undo(original), attempts=3)
        notes, sessions = system.prepare(machine), []
        require(not system.active(), 'proxy_already_on')
        for name, state in system.variants(original, other.port):
            system.put(state)
            wait(lambda: system.saved() == state, 'preparation_failed')
            for mode in ('stop', 'kill', *system.farewells, *system.interruptions):
                session(system, folder, gateway, mode)
                sessions.append(f'{name}: {mode}')
                print('ok: ' + sessions[-1], file=sys.stderr, flush=True)
        conflict(system, folder, gateway, other)
        notes.update(system.extra(gateway.port))
        system.put(original)
        wait(lambda: system.saved() == original and not system.active(), 'original_not_restored')
        return dict(ok=True, sessions=sessions, conflict=True, **notes)


def main(system, argv=None):
    parser = argparse.ArgumentParser(description=system.title, allow_abbrev=False)
    parser.add_argument('--owner', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--mode', help=argparse.SUPPRESS)
    parser.add_argument('--part', nargs=2, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.owner is None and args.part is None:
        def action():
            disposable((system.platform,))
            return run(system())
        return finish(system.title, action)
    # Every helper process changes settings too, so it repeats the check.
    disposable((system.platform,))
    if args.part:
        return system.part(*args.part)
    return run_owner(system, args.owner, args.mode)


# ---------------------------------------------------------------- macOS

def _tool(*command, check=True):
    done = subprocess.run(command, capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
    require(not check or done.returncode == 0, 'system_tool_failed', f'{command[:2]}: {done.stdout}{done.stderr}')
    return done


def service_name(route, listing):
    """The service of the default route, from `route -n get default` and `-listnetworkserviceorder`."""
    interface = re.search(r'interface: (\S+)', route)
    require(interface, 'no_default_route')
    found = re.findall(r'^\(\d+\) (.+)\n\(Hardware Port: .*, Device: (\S*)\)$', listing, re.M)
    names = [name for name, device in found if device == interface[1]]
    require(len(names) == 1, 'ambiguous_service', listing)
    return names[0]


def parse_saved(text):
    rows = dict(re.findall(r'^(Enabled|Server|Port): ?(.*)$', text, re.M))
    return rows['Enabled'] == 'Yes', rows['Server'], int(rows['Port'])


def parse_active(text):
    top = dict(re.findall(r'^  (\w+) : (.*)$', text, re.M))
    return {scheme: (top[scheme + 'Proxy'], int(top[scheme + 'Port'])) for scheme in _OPTIONS
            if top.get(scheme + 'Enable') == '1'}


class MacOS:
    title = 'System proxy on macOS'
    platform = 'darwin'
    interruptions = ('between', 'during')
    farewells = ()
    command = [sys.executable, '-B', str(Path(__file__).resolve())]

    def __init__(self):
        require(os.geteuid() != 0, 'ordinary_user_required')
        self.service = service_name(_tool('/sbin/route', '-n', 'get', 'default').stdout,
                                    _tool(_NETWORKSETUP, '-listnetworkserviceorder').stdout)

    def saved(self):
        return {scheme: parse_saved(_tool(_NETWORKSETUP, '-get' + option, self.service).stdout)
                for scheme, option in _OPTIONS.items()}

    @staticmethod
    def active():
        return parse_active(_tool('/usr/sbin/scutil', '--proxy').stdout)

    def undo(self, state):
        commands = []
        for scheme, (enabled, host, port) in state.items():
            option = '-set' + _OPTIONS[scheme]
            commands.append([_NETWORKSETUP, option, self.service, host or 'Empty', str(port)])
            if not enabled:
                commands.append([_NETWORKSETUP, option + 'state', self.service, 'off'])
        return commands

    def put(self, state):
        for command in self.undo(state):
            _tool(*command)

    def prepare(self, machine):
        """An account that is not an administrator gets status 14, and nothing changes."""
        before = self.saved()
        done = _tool('/usr/bin/sudo', '-n', '-u', 'nobody', _NETWORKSETUP, '-setwebproxy', self.service,
                     LOCAL, '9', check=False)
        require(done.returncode == 14 and self.saved() == before, 'ordinary_account_not_refused',
                f'{done.returncode} {done.stdout}')
        return dict(refused_status=14)

    @staticmethod
    def variants(original, port):
        return (('as found', original),
                ('one on, one off with an address', {'HTTP': (False, 'old.invalid', 3128),
                                                     'HTTPS': (True, LOCAL, port)}))

    @staticmethod
    def edited(mine, port):
        return dict(mine, HTTPS=(True, LOCAL, port))

    @staticmethod
    def interrupt(mode):
        from proxy_workbench.network.system_proxy_networksetup import NetworkSetup
        write = NetworkSetup._run

        def between(self, command, guard):
            write(self, command, guard)
            die()

        def during(self, command, guard):
            # networksetup keeps running after this process is gone.
            threading.Timer(0.02, die).start()
            write(self, command, guard)
            time.sleep(10)

        if mode in ('between', 'during'):
            NetworkSetup._run = between if mode == 'between' else during

    @staticmethod
    def fetch():
        """Python asks SystemConfiguration for the proxy, like any other native client."""
        code = ('import urllib.request as u\n'
                f'print(u.urlopen("http://{SITE}/", timeout=10).read().decode())\n'
                f'try: u.urlopen("https://{SITE}/", timeout=10)\n'
                'except OSError: pass\n')
        env = {key: value for key, value in os.environ.items() if not key.lower().endswith('_proxy')}
        done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=40, env=env)
        require(done.stdout.strip() == MARKER, 'http_not_through_gateway', done.stderr[-600:])

    def extra(self, port):
        """root satisfies the same authorization rule as an administrator's password."""
        before = self.saved(), self.active()
        flags = [f'{name}={os.environ[name]}' for name in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT')]
        done = _tool('/usr/bin/sudo', '-n', '/usr/bin/env', *flags, *self.command, '--part', 'authorized', str(port),
                     check=False)
        require(done.returncode == 0, 'authorized_change_failed', done.stdout + done.stderr[-1500:])
        wait(lambda: (self.saved(), self.active()) == before, 'not_restored_after_authorized')
        return dict(authorized=True)

    @classmethod
    def part(cls, name, port):
        from proxy_workbench.network import system_proxy as sp, system_proxy_macos as mac
        with tempfile.TemporaryDirectory() as folder:
            refuse = Path(folder) / 'refuse'
            refuse.write_text(f'#!/bin/sh\n[ "$1" = -listnetworkserviceorder ] && exec {_NETWORKSETUP} "$1"\n'
                              'exit 14\n', encoding='ascii')
            refuse.chmod(0o700)
            operations = mac.Operations(folder)
            operations.writer.tool = str(refuse)
            before, target = operations.read(), sp.MacOS.target(int(port))
            require(operations.compare_exchange(before, target), 'authorized_write_refused')
            route = dict.fromkeys(_OPTIONS, (LOCAL, int(port)))
            try:
                wait(lambda: cls.active() == route, 'authorized_route_not_active')
                require(operations.read().fields == target, 'authorized_write_lost')
            finally:
                require(operations.restore_exchange(operations.read(), before.fields), 'authorized_restore_failed')
            require(operations.read() == before, 'authorized_restore_lost')
        return 0


if __name__ == '__main__':
    raise SystemExit(main(MacOS))
