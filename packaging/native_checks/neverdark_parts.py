"""The parts of `neverdark.py`: our own far side, the real program as a process, and somebody who looks from outside.

Three things are written down with the time of one clock, and nothing else decides:

* what a program of this computer meets when it opens a page: the answer comes through our server (`server`), from the
  internet itself (`open`), or there is none (`dark`);
* what the window says at that moment about the way of the browser: `connection`, `closed`, `direct`;
* what was killed, and when.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import ctypes as c
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn as base                       # noqa: E402
from split_tun import LOCAL, _head, Service, require, wait    # noqa: E402

SERVER, OPEN, DARK = 'server', 'open', 'dark'
#: What the window may say while a program meets that.
FITS = {'connection': SERVER, 'closed': DARK, 'direct': OPEN}
PUBLIC = '1.1.1.1'                              # Answers everybody on port 80. Through our server the exit answers for it.
PAGE = f'probe-{base.LABEL}.example.com'        # The question of the program whether a server works. Only the exit knows it.
SHOWN = '203.0.113.7'                           # The address that sites see behind our servers, by the word of the exit.
EVERY = .2


# -- the far side ------------------------------------------------------------

class Exit(Service):
    """The internet behind our servers. It dials nothing: a page on port 80 is answered here with the word of this run."""

    def __init__(self, word, labels):
        super().__init__(None)
        self.word, self.labels, self.asked = word, tuple(labels), []

    def serve(self, sock):
        first, *headers = _head(sock)
        given = [row.partition(':')[2].strip() for row in headers if row.lower().startswith('proxy-authorization:')]
        label = next((name for name in self.labels if given == [
            'Basic ' + base64.b64encode(f'{name}:{self.word}'.encode()).decode('ascii')]), None)
        method, target, _ = first.split(' ')
        if label is None or method != 'CONNECT' or not target.endswith(':80'):
            return sock.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        self.asked.append((time.monotonic(), label, target))
        sock.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
        path = _head(sock)[0].split(' ')[1]
        if target.startswith(PAGE):
            return sock.sendall(b'HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        body = f'ip={SHOWN}\nloc=NL\nwarp=off\n' if path == '/cdn-cgi/trace' else f'{self.word} {label}'
        sock.sendall(f'HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}'.encode())


class Far:
    """One server of the person: the pinned core in a process of its own, at the address of this computer in its network."""

    def __init__(self, binary, work, exit_, label, address, prefix=()):
        self.label, self.address, self._binary, self._prefix = label, address, str(binary), list(prefix)
        self._home, self._child, self.port, password = Path(work) / label, None, base.free_port(), os.urandom(12).hex()
        self._home.mkdir(exist_ok=True)
        self.key = 'ss://' + base64.urlsafe_b64encode(f'aes-256-gcm:{password}'.encode()).decode().rstrip('=') + (
            f'@{address}:{self.port}#{label}')
        self._config = json.dumps({
            'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'log-level': 'warning', 'find-process-mode': 'off',
            'geo-auto-update': False, 'tun': {'enable': False}, 'dns': {'enable': False},
            'profile': {'store-selected': False}, 'listeners': [dict(
                name='in', type='shadowsocks', listen='0.0.0.0', port=self.port, cipher='aes-256-gcm', password=password,
                udp=False)],
            'proxies': [dict(name='exit', type='http', server=LOCAL, port=exit_.port, username=label, password=exit_.word)],
            'rules': ['IN-NAME,in,exit', 'MATCH,REJECT']}).encode()

    def start(self):
        with (self._home / 'core.log').open('ab') as log:
            self._child = subprocess.Popen([*self._prefix, self._binary, '-d', str(self._home), '-f', '-'], cwd=self._home,
                                           env=dict(os.environ, HOME=str(self._home), NO_PROXY='*'), stdin=subprocess.PIPE,
                                           stdout=log, stderr=log)
        with self._child.stdin:
            self._child.stdin.write(self._config)

    def stop(self):
        child, self._child = self._child, None
        if child is not None:
            child.kill()
            child.wait(10)


# -- processes ---------------------------------------------------------------

class _Entry(c.Structure):
    """PROCESSENTRY32W"""
    _fields_ = [('size', c.c_ulong), ('usage', c.c_ulong), ('pid', c.c_ulong), ('heap', c.c_size_t), ('module', c.c_ulong),
                ('threads', c.c_ulong), ('parent', c.c_ulong), ('base', c.c_long), ('flags', c.c_ulong), ('name', c.c_wchar * 260)]


def _windows_line(pid):
    """The command line of a process, without a tool that needs a second for it."""
    kernel, native = c.WinDLL('kernel32'), c.WinDLL('ntdll')
    kernel.OpenProcess.restype = c.c_void_p
    handle = kernel.OpenProcess(0x1000, False, pid)
    if not handle:
        return ''
    try:
        room, used = c.create_string_buffer(1 << 16), c.c_ulong()
        if native.NtQueryInformationProcess(c.c_void_p(handle), 60, room, len(room), c.byref(used)):
            return ''
        size = int.from_bytes(room.raw[:2], 'little')
        start = 2 * c.sizeof(c.c_void_p)
        return room.raw[start:start + size].decode('utf-16-le', 'replace')
    finally:
        kernel.CloseHandle(c.c_void_p(handle))


def table():
    """{pid: (parent, command line)} of this computer."""
    if os.name != 'nt':
        rows = [row.split(None, 2) for row in base.output('ps', '-axww', '-o', 'pid=,ppid=,command=').splitlines()]
        return {int(row[0]): (int(row[1]), row[2]) for row in rows if len(row) == 3}
    kernel, found, entry = c.WinDLL('kernel32'), {}, _Entry(size=c.sizeof(_Entry))
    kernel.CreateToolhelp32Snapshot.restype = c.c_void_p
    shot = c.c_void_p(kernel.CreateToolhelp32Snapshot(2, 0))
    try:
        more = kernel.Process32FirstW(shot, c.byref(entry))
        while more:
            found[entry.pid] = entry.parent, entry.name
            more = kernel.Process32NextW(shot, c.byref(entry))
    finally:
        kernel.CloseHandle(shot)
    return {pid: (parent, f'{name} {_windows_line(pid)}' if re.match(r'python|core|proxy|mihomo', name, re.I) else name)
            for pid, (parent, name) in found.items()}


def _tree(rows, root):
    found, fresh = set(), {root}
    while fresh:
        found |= fresh
        fresh = {pid for pid, (parent, _) in rows.items() if parent in found} - found
    return found - {root}


def sort_out(rows, program):
    """Which process is which part: the core of the local port or of the whole computer, the one that stands by for the proxy
    settings, the administrator's two."""
    found, below = {}, _tree(rows, program) if program else set()
    for pid, (parent, line) in rows.items():
        if re.match(r'(?:/usr/bin/)?(?:sudo|pkexec)\b', line) or 'ps -axww' in line:
            continue
        if 'elevated_host' in line:
            second = 'elevated_host' in rows.get(parent, (0, ''))[1] and not re.match(
                r'(?:/usr/bin/)?(?:sudo|pkexec)\b', rows[parent][1])
            found['second' if second else 'administrator'] = pid
        elif 'proxy-workbench-device' in line:
            found['core'] = pid
        elif 'system_proxy_watch' in line or '--system-proxy-watch' in line:
            found['watcher'] = pid
        elif re.search(r'pwb-wg-[^/\\]+[/\\]core', line) and 'port_guard' not in line and (pid in below or not program):
            found.setdefault('port core', pid)
    return found


def never_ran(pid):
    """Whether Windows has created this process and nobody has let it begin.

    A program that is killed in the middle of starting another one leaves it like that: the last step of the start is its
    own. Such a process has done nothing and never will.
    """
    if os.name != 'nt':
        return False
    kernel, times = c.WinDLL('kernel32'), (c.c_uint64 * 4)()
    kernel.OpenProcess.restype = c.c_void_p
    handle = c.c_void_p(kernel.OpenProcess(0x1000, False, pid))
    if not handle:
        return True                             # It is gone.
    try:
        kernel.GetProcessTimes(handle, *(c.byref(times, 8 * place) for place in range(4)))
        return times[2] + times[3] == 0         # Of the processor, in the system and outside of it.
    finally:
        kernel.CloseHandle(handle)


def _as_root(*argv):
    return list(argv) if os.name == 'nt' or os.geteuid() == 0 else ['/usr/bin/sudo', '-n', *argv]


def kill(*pids):
    """At one moment, like a power cut: no process gets the time to clean up after another one."""
    if os.name == 'nt':
        for pid in pids:
            with suppress(OSError):
                os.kill(pid, signal.SIGTERM)    # TerminateProcess
    elif pids:
        subprocess.run(_as_root('/bin/kill', '-KILL', *map(str, pids)), stderr=subprocess.DEVNULL, timeout=10)


def freeze(pids, on=True):
    """What a sleeping computer does to a process, as far as the process can tell."""
    if os.name == 'nt':
        kernel, native = c.WinDLL('kernel32'), c.WinDLL('ntdll')
        kernel.OpenProcess.restype = c.c_void_p
        for pid in pids:
            if handle := kernel.OpenProcess(0x0800, False, pid):
                (native.NtSuspendProcess if on else native.NtResumeProcess)(c.c_void_p(handle))
                kernel.CloseHandle(c.c_void_p(handle))
    elif pids:
        subprocess.run(_as_root('/bin/kill', '-STOP' if on else '-CONT', *map(str, pids)), stderr=subprocess.DEVNULL, timeout=10)


def unplug(seconds):
    """The network card is gone for so long. The process that turns it off is also the one that turns it on again."""
    if sys.platform == 'darwin':
        card = re.search(r'interface: (\S+)', base.output('/sbin/route', '-n', 'get', 'default'))[1]
        command = _as_root('/bin/sh', '-c', f'/sbin/ifconfig {card} down; sleep {seconds}; /sbin/ifconfig {card} up')
    elif sys.platform == 'win32':
        command = ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                   '$card = (Get-NetAdapter -Physical | Where-Object Status -eq Up | Select-Object -First 1); '
                   f'$card | Disable-NetAdapter -Confirm:$false; Start-Sleep {seconds}; $card | Enable-NetAdapter -Confirm:$false']
    else:
        raise NotImplementedError
    subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=seconds + 60, check=True)


# -- the program -------------------------------------------------------------

def program(data, world):
    """The application from this folder, started like the installed one. Three things are of this check: the page that
    tells whether a server works, the door that names the address of a server, and the question of the system, which a
    machine without a person can only answer with the rights it has already.
    """
    import httpx
    from proxy_workbench.unblock.connection import elevated, runtime
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.service import auto, service
    begin, door = service.Service.__init__, auto._door

    def started(self, *args, **more):
        begin(self, *args, **more)
        self.extra.setdefault('test_url', world['test_url'])

    async def asked(host, proxy, allow_warp):
        if proxy is None:
            return await door(host, proxy, allow_warp)
        with suppress(httpx.HTTPError, OSError, ValueError):
            async with httpx.AsyncClient(proxy=proxy, timeout=5, trust_env=False) as client:
                reply = await client.get(f'http://{host}/cdn-cgi/trace')
            if f'ip={SHOWN}\n' in reply.text:
                found = auto.Address(SHOWN)
                found.country = 'NL'
                return (found,)
        return None

    def told(self, name, node=None, **extra):
        print(time.strftime('%H:%M:%S'), name, node.name if node else '', extra or '', flush=True)
        return event(self, name, node, **extra)

    def launched(self, *args):
        try:
            return launch(self, *args)
        except UnblockError as exc:
            print(time.strftime('%H:%M:%S'), 'not launched:', exc.code, exc.detail, flush=True)
            raise

    event, launch = runtime.Session._event, runtime.Session._launch
    runtime.Session._event, runtime.Session._launch = told, launched        # For the log of the run only.
    service.Service.__init__, auto._door = started, asked
    if os.name != 'nt' and os.geteuid():
        elevated.available = lambda: dict(platform=elevated.PLATFORM, how='pkexec')
        elevated._pkexec = lambda: world['ask']
    from proxy_workbench.desktop.commands import main
    return main(['--data', str(data), '--no-browser', '--no-api', '--no-gateway', '--no-tray'])


class Program:
    """The application as a process of its own, as the person has it, and the words of its window."""

    def __init__(self, data, world, log, prefix=()):
        self.data, self.world, self.log, self.prefix, self.child = Path(data), world, Path(log), list(prefix), None
        self._session = None

    def begin(self, seconds=60):
        """Start it and wait until its window would answer. Returns the seconds."""
        started = time.monotonic()
        self._session = None
        with self.log.open('ab') as log:
            self.child = subprocess.Popen(
                [*self.prefix, sys.executable, '-B', str(ROOT / 'packaging/native_checks/neverdark.py'), '--program', str(self.data),
                 '--world', json.dumps(self.world)], cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                **(dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else dict(start_new_session=True)))
        wait(lambda: self.child.poll() is not None or self.state(), 'window_does_not_answer', seconds)
        require(self.child.poll() is None, 'program_ended_at_once', self.tail())
        return time.monotonic() - started

    def _post(self, path, payload=None, seconds=30):
        """What the open page of the application sends, with the head lines that a browser adds by itself."""
        import http.client
        with suppress(OSError, ValueError, KeyError, http.client.HTTPException):
            port = json.loads((self.data / 'gui-address.json').read_text('utf-8'))['port']
            link = http.client.HTTPConnection(LOCAL, port, timeout=seconds)
            try:
                link.request('POST', path, json.dumps(payload or {}), {
                    'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty',
                    'X-Workbench-Request': 'gui', 'Origin': f'http://{LOCAL}:{port}', 'Content-Type': 'application/json',
                    **({'X-Workbench-Session': self._session} if self._session and payload else {})})
                answer = link.getresponse()
                return answer.status, json.loads(answer.read())
            finally:
                link.close()
        return None, None

    def _send(self, payload, seconds=30):
        for _ in range(2):
            if not self._session:
                status, found = self._post('/api/session', seconds=seconds)
                self._session = found.get('session') if status == 200 else None
            status, found = self._post('/api/unblock', payload, seconds)
            if status != 403:
                return found if type(found) is dict and 'ok' in found else None
            self._session = None                # Of the run before.
        return None

    def ask(self, action, **fields):
        reply = self._send(dict(action=action, **fields))
        require(reply and reply['ok'], 'refused', f'{action}: {reply}')
        return reply

    def state(self):
        """Everything that the window shows, or None while nobody answers."""
        reply = self._send(dict(action='state'), 5)
        return reply if reply and reply['ok'] else None

    def view(self):
        state = self.state()
        return state and state['session']

    def pid(self):
        return self.child.pid if self.child is not None and self.child.poll() is None else None

    def parts(self):
        return dict({'program': self.pid()} if self.pid() else {}, **sort_out(table(), self.pid()))

    def quit(self):
        """The ordinary end."""
        if self.pid() is None:
            return
        with suppress(OSError):
            self.child.send_signal(signal.CTRL_BREAK_EVENT if os.name == 'nt' else signal.SIGTERM)
            try:
                self.child.wait(30)
            except subprocess.TimeoutExpired:
                self.child.kill()
        self.child.wait(10)

    def tail(self, size=3000):
        with suppress(OSError):
            return self.log.read_bytes()[-size:].decode('utf-8', 'replace')
        return ''


# -- who looks from outside --------------------------------------------------

def system_proxy():
    """Where the system sends a browser now: (address, port), or None for the direct way."""
    import urllib.request
    if sys.platform == 'darwin':
        found = urllib.request.getproxies_macosx_sysconf().get('http')
    elif sys.platform == 'win32':
        found = urllib.request.getproxies_registry().get('http')
    else:
        rows = dict(re.findall(r"^org\.gnome\.system\.proxy(\S*? \S+) '?(.*?)'?$", base.output(
            'gsettings', 'list-recursively', 'org.gnome.system.proxy', seconds=5), re.M))
        found = f"http://{rows['.http host']}:{rows['.http port']}" if rows.get(' mode') == 'manual' else None
    match = re.fullmatch(r'(?:https?://)?([^/:]+):(\d+)/?', found or '')
    return (match[1], int(match[2])) if match else None


def look(word, proxy=None, seconds=2.0, public=PUBLIC):
    """Open one page as a program does, and say who has answered."""
    found = b''
    with suppress(OSError), socket.create_connection(proxy or (public, 80), timeout=seconds) as sock:
        sock.settimeout(seconds)
        if proxy is not None:
            sock.sendall(f'CONNECT {public}:80 HTTP/1.1\r\nHost: {public}:80\r\n\r\n'.encode())
            while not found.endswith(b'\r\n\r\n') and (part := sock.recv(4096)):
                found += part
            if b' 200 ' not in found.split(b'\r\n', 1)[0]:
                return DARK
            found = b''
        sock.sendall(f'GET / HTTP/1.1\r\nHost: {public}\r\nUser-Agent: {base.LABEL}\r\nConnection: close\r\n\r\n'.encode())
        with suppress(OSError):
            while len(found) < 65536 and (part := sock.recv(4096)):
                found += part
    return SERVER if word.encode() in found else OPEN if found else DARK


def said(state):
    """What the window says: where a browser goes now, the phase and the reason. While it says that the settings are still on
    their way back, it says nothing else about the way.
    """
    if state is None:
        return None, None, None
    view = state['session']
    if state.get('recovery') or state.get('restoring') and view['phase'] == 'stopped':
        return None, 'restoring' if state.get('restoring') else 'recovery', view['code']
    return view['sites'], view['phase'], view['code']


class Watch:
    """Opens a page all the time and writes down who has answered, and next to it what the window says."""

    def __init__(self, word, program, browser, public=PUBLIC, every=EVERY):
        self.word, self.program, self.browser, self.public, self.every = word, program, browser, public, every
        self.pages, self.claims, self._stop, self.calm = [], [], threading.Event(), 0
        self._pool = ThreadPoolExecutor(12, thread_name_prefix='page')
        self._threads = [threading.Thread(target=run, daemon=True) for run in (self._pages, self._claims)]

    def __enter__(self):
        for thread in self._threads:
            thread.start()
        return self

    def __exit__(self, *_):
        self._stop.set()
        for thread in self._threads:
            thread.join(10)
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _page(self):
        asked = time.monotonic()
        try:
            proxy = system_proxy() if self.browser else None
            way = look(self.word, proxy, public=self.public)
        except Exception:                       # Nobody reads the result of a pool, so this would be a silent gap.
            return traceback.print_exc()
        self.pages.append((asked, time.monotonic(), way, proxy))

    def _pages(self):
        while not self._stop.wait(self.every):
            if self._pool._work_queue.qsize() < 2:
                self._pool.submit(self._page)

    def _claims(self):
        while not self._stop.wait(self.every):
            asked, state = time.monotonic(), self.program.state()
            self.claims.append((asked, time.monotonic(), *said(state)))

    def now(self, count=3):
        """What the last pages have met, when all of them have met the same. Else None."""
        last = {row[2] for row in sorted(self.pages)[-count:]}
        return last.pop() if len(last) == 1 else None

    def since(self, at):
        return sorted(row for row in self.pages if row[0] >= at)


# -- what follows from it ----------------------------------------------------

def back_after(pages, since):
    """Seconds from `since` until pages open again for good, by whichever way. None when they do not."""
    rows = sorted(row for row in pages if row[0] >= since)
    dark = [row[0] for row in rows if row[2] == DARK]
    if not dark:
        return 0.0 if rows else None
    good = [row[0] for row in rows if row[0] > dark[-1]]
    return good[0] - since if good else None


def leaks(pages, spans, edge=.3):
    """The pages that the internet itself has answered inside of these spans, in which nothing may go past the server."""
    return [row for row in pages if row[2] == OPEN and any(begin + edge <= row[0] and row[1] <= end for begin, end in spans)]


def promised(claims, until):
    """From the first word of the window that nothing goes past the server, to `until`."""
    first = next((row[1] for row in claims if row[2] in ('closed', 'connection')), None)
    return [(first, until)] if first is not None and first < until else []


def untrue(pages, claims, edge=.5):
    """The longest time for which the window said one thing and pages met another: (seconds, its word, the truth).

    A page without an answer takes two seconds to find that out, so only the time counts in which the word stood there.
    """
    worst, began = (0.0, None, None), {}
    for asked, seen, way, *_ in sorted(pages):
        near = [row for row in claims if row[1] >= asked - edge and row[0] <= seen + edge]
        said = {word: [row for row in near if row[2] == word] for word in {row[2] for row in near}}
        wrong = said if said and None not in said and way not in map(FITS.get, said) else {}
        began = {word: began.get(word, max(asked, rows[0][0])) for word, rows in wrong.items()}
        for word, rows in wrong.items():
            if min(seen, rows[-1][1]) - began[word] > worst[0]:
                worst = min(seen, rows[-1][1]) - began[word], word, way
    return worst


def no_network(claims, begin, end):
    """The claims without "sites open directly" for a time in which there is no network at all: nothing opens then, and the
    window says that as well. What it says about the connection counts."""
    return [(asked, seen, None if sites == 'direct' and begin <= asked <= end else sites, *rest)
            for asked, seen, sites, *rest in claims]


def spans_of(pages):
    """The story in short: each way with its seconds, for the log."""
    rows, text = sorted(pages), []
    for index, row in enumerate(rows):
        if not index or row[2] != rows[index - 1][2]:
            text.append([row[2], row[0]])
    ends = [row[1] for row in text[1:]] + [rows[-1][0] if rows else 0]
    return ' '.join(f'{way}:{end - begin:.1f}' for (way, begin), end in zip(text, ends))
