"""How long the connection is interrupted while the program replaces itself with a new version.

    python packaging/measure_update_break.py --out break.json

The update is the real one: download from a local copy of a release, checksum, backup, exchange of the file, start of
the new process and its word that it is there. The proxy core and the servers are fixtures on loopback, so no server
is asked and nothing on this computer is changed. Three cases:

    kept         the switch "keep the connection" is on, the new version takes the running core over
    rolled_back  the same, but the new version does not start and the old one returns
    usual        the switch is off: the connection ends with the old program and the new one connects again
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, suppress
import http.server
import json
import os
from pathlib import Path
import platform
import secrets
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

CASES = ('kept', 'rolled_back', 'usual')
# Seconds. A connection that is handed over goes on, so there only the clock of a busy computer is allowed for.
LIMITS = dict(kept=1.0, rolled_back=1.0, usual=30.0)
EVERY = .01
SERVER = '198.51.100.10'


class Watch:
    """One connection that stays open and is used all the time, and new ones next to it."""

    def __init__(self, port):
        self.port, self.stop, self.gaps, self.cuts = port, threading.Event(), dict(open=0.0, new=0.0), 0
        self.threads = [threading.Thread(target=run, daemon=True) for run in (self.open, self.new)]
        for thread in self.threads:
            thread.start()

    def connect(self, path):
        link = socket.create_connection(('127.0.0.1', self.port), timeout=5)
        try:
            link.sendall(f'GET {path} HTTP/1.1\r\nHost: x\r\n\r\n'.encode())
            if b' 200 ' not in link.recv(4096):
                raise ConnectionError('no answer')
            return link
        except BaseException:
            link.close()
            raise

    def follow(self, name, step):
        last = time.monotonic()
        while not self.stop.is_set():
            with suppress(OSError):
                step()
                now = time.monotonic()
                self.gaps[name] = max(self.gaps[name], now - last)
                last = now
            time.sleep(EVERY)
        self.gaps[name] = max(self.gaps[name], time.monotonic() - last)     # One that never came back.

    def open(self):
        link = None

        def step():
            nonlocal link
            if link is None:
                link = self.connect('/hold')
            try:
                link.sendall(b'x')
                if not link.recv(64):
                    raise ConnectionError('cut')
            except OSError:
                self.cuts += 1
                link.close()
                link = None
                raise

        self.follow('open', step)
        if link is not None:
            link.close()

    def new(self):
        self.follow('new', lambda: self.connect('/').close())

    def close(self):
        self.stop.set()
        for thread in self.threads:
            thread.join(20)


class Watcher:
    """The same in a process of its own: the work of the update must not delay the clock that measures it."""

    def __init__(self, port):
        self.process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--watch', str(port)],
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        if self.process.stdout.readline() != 'ready\n':
            raise RuntimeError('the watcher has not started')

    def close(self):
        """The longest pauses and how often the open connection was cut."""
        if self.process is not None:
            process, self.process = self.process, None
            self.result = json.loads(process.communicate('', timeout=60)[0])
        return self.result


def watch(port):
    watching = Watch(port)
    time.sleep(.5)
    print('ready', flush=True)
    sys.stdin.read()
    watching.close()
    print(json.dumps(dict(gaps=watching.gaps, cuts=watching.cuts)))
    return 0


def child(data, version, case, port, ready, leave):
    """What the installed file starts: the page, then the connection of before or a new one, then the word."""
    from proxy_workbench.desktop.updates import handover
    from proxy_workbench.unblock.connection import runtime
    from proxy_workbench.unblock.nodes.profile import Options
    from proxy_workbench.web import app
    from tests.unblock.connection.test_connection_handover_noupd import TransferableFakeCores, _node
    if case == 'broken':
        return 3
    data = Path(data)
    page = app.make_server(data, 0, defer_updates=True)
    timing = runtime.Timing(tick=.1, probe=1.0, timeout=1.0)
    if case == 'usual':
        cores = TransferableFakeCores(data.parent, {SERVER: 10})
        session = runtime.Session(data, port=int(port), kill_switch=True, timing=timing, cores=lambda: cores,
                                  route=lambda: ('198.51.100.1',), transferable=True)
        session.start([_node()], Options())
    else:
        pending = handover.prepare_receive(data, version=version, timing=timing)
        if pending is None:
            return 4
        session = pending.session
        pending.confirm()
    token = json.loads((data / 'self-update.json').read_text('utf-8'))['installed']

    class Word(http.server.BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(200)
            self.send_header('X-Workbench-Version', version)
            self.send_header('X-Workbench-Update', (token or {}).get('token', ''))
            self.end_headers()

        def log_message(self, *args):
            pass

    with socketserver.TCPServer(('127.0.0.1', 0), Word) as server:
        (data / 'gui-address.json').write_text(json.dumps(dict(port=server.server_address[1])), 'utf-8')
        Path(ready).write_text(str(session._core.pid), 'utf-8')
        server.timeout = .1
        end = time.monotonic() + 120
        while not Path(leave).exists() and time.monotonic() < end:
            server.handle_request()
    session.stop()
    page.app.close()
    page.server_close()
    return 0


def measure(case, folder, *, program_mb, history_mb):
    from proxy_workbench.base.storage import db
    from proxy_workbench.desktop.updates import self_install, self_update
    from proxy_workbench.unblock.connection import runtime
    from proxy_workbench.unblock.nodes.profile import Options
    from tests.desktop.updates.test_self_update import NEW, OLD, GitHub, script
    from tests.unblock.connection.test_connection_handover_noupd import FAST, TransferableFakeCores, _node

    data, program = folder / 'data', folder / 'Workbench.AppImage'
    data.mkdir(mode=0o700)
    db.migrate(data / db.DB_FILENAME)
    with closing(db.connect(data)) as conn, conn:
        for n in range(history_mb):
            conn.execute('INSERT INTO profiles (id, config) VALUES (?,?)', (f'history-{n}', json.dumps('x' * 2 ** 20)))
    program.write_bytes(script(OLD))
    program.chmod(0o755)
    place = self_install.Installation('appimage', program, 'linux-x86_64.AppImage')
    ready, leave, started = folder / 'ready', folder / 'leave', []
    environment = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (str(ROOT), os.environ.get('PYTHONPATH')))))

    def version():
        return program.read_bytes()[:200].split(b'Workbench ')[1][:5].decode()

    def start(_place, _arguments, _environment):
        what = 'broken' if case == 'rolled_back' and version() == NEW else case
        started.append(subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), '--child', str(data), version(), what, str(session.port), str(ready),
             str(leave)], env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL))
        return started[-1]

    with ExitStack() as stack:
        github = GitHub({place.file(NEW): script(NEW) + secrets.token_bytes(2 ** 20) * program_mb})
        stack.callback(github.close)
        updater = self_update.SelfUpdate(data, folder / 'cache', place=place, source=github.release(), current=OLD,
                                         leave=lambda: True, start=start)
        stack.callback(updater.close)
        updater.action(dict(action='self-keep-connection', enabled=case != 'usual'))
        updater.look()
        cores = TransferableFakeCores(folder, {SERVER: 10})
        session = runtime.Session(data, kill_switch=True, timing=FAST, cores=lambda: cores,
                                  route=lambda: ('198.51.100.1',), transferable=True)
        stack.callback(session.stop)
        session.start([_node()], Options())
        core = session._core.pid

        def end():
            leave.touch()
            for process in started:
                with suppress(subprocess.TimeoutExpired):
                    process.wait(20)
                if process.poll() is None:
                    process.kill()

        stack.callback(end)
        watcher = Watcher(session.port)
        stack.callback(watcher.close)
        time.sleep(1)
        before = time.monotonic()
        updater.install()
        if not updater.hold():
            raise RuntimeError('there is nothing to install')
        if case == 'usual':
            session.stop()
        else:
            lease = session.prepare_handover()
            session.stop()
            updater.attach_handover(lease)
        updater.finish()
        took = time.monotonic() - before
        until = time.monotonic() + 60
        while not ready.exists() and time.monotonic() < until:
            time.sleep(.05)
        time.sleep(1)                       # New connections have to work now, and the open one has to go on.
        seen = watcher.close()
        if version() != (OLD if case == 'rolled_back' else NEW) or not ready.exists():
            raise RuntimeError('the update has not come to its end')
        same = int(ready.read_text('utf-8')) == core
        return dict(case=case, open_gap_s=round(seen['gaps']['open'], 3), new_gap_s=round(seen['gaps']['new'], 3),
                    cuts=seen['cuts'], same_core=same, update_s=round(took, 2))


def judge(rows):
    found = []
    for row in rows:
        gap = max(row['open_gap_s'], row['new_gap_s'])
        if gap > LIMITS[row['case']]:
            found.append(f'{row["case"]}: {gap:.2f} s without a connection, the limit is {LIMITS[row["case"]]:g} s')
        if row['case'] != 'usual' and (row['cuts'] or not row['same_core']):
            found.append(f'{row["case"]}: an open connection was cut')
    return found


def table(rows, found):
    names = dict(kept='The connection is handed over', rolled_back='The new version does not start, the old one returns',
                 usual='The usual update: disconnect and connect again')
    lines = [f'## The break during an update, {platform.system()} {platform.machine()}', '',
             '| Update | Longest pause of an open connection, s | Longest time without a new connection, s | Cut | Whole update, s |',
             '| --- | ---: | ---: | ---: | ---: |']
    for case in CASES:
        some = [row for row in rows if row['case'] == case]
        if some:
            worst = {key: max(row[key] for row in some) for key in ('open_gap_s', 'new_gap_s', 'cuts', 'update_s')}
            lines.append(f'| {names[case]} | {worst["open_gap_s"]:.3f} | {worst["new_gap_s"]:.3f} | {worst["cuts"]} | '
                         f'{worst["update_s"]:.2f} |')
    return '\n'.join([*lines, '', 'The worst of all repetitions.', '', *(f'- **{row}**' for row in found), ''])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path)
    parser.add_argument('--repeat', type=int, default=3)
    parser.add_argument('--program-mb', type=int, default=80)
    parser.add_argument('--history-mb', type=int, default=50)
    parser.add_argument('--child', nargs=6, help=argparse.SUPPRESS)
    parser.add_argument('--watch', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.watch:
        return watch(args.watch)
    if args.child:
        from tests.support.offline_guard import offline_network
        with offline_network():
            return child(*args.child)
    if os.name == 'nt':
        raise SystemExit('a running core cannot be handed over on Windows')
    from proxy_workbench.desktop.updates import self_update
    from tests.support.offline_guard import offline_network
    rows = []
    with offline_network() as attempts, patch.object(self_update, 'COMES_UP', 60):
        for _ in range(args.repeat):
            for case in CASES:
                with tempfile.TemporaryDirectory() as folder:
                    rows.append(measure(case, Path(folder).resolve(), program_mb=args.program_mb, history_mb=args.history_mb))
                print(json.dumps(rows[-1]), flush=True)
        attempts.collect_children()
        if attempts:
            raise RuntimeError('external network attempt')
    found = judge(rows)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(dict(system=platform.platform(), rows=rows, found=found), indent=1), 'utf-8')
        args.out.with_suffix('.md').write_text(table(rows, found), 'utf-8')
    print(table(rows, found))
    return int(bool(found))


if __name__ == '__main__':
    raise SystemExit(main())
