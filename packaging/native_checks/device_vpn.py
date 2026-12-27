"""The whole computer through the VPN, with real rights, on a disposable GitHub machine.

    sudo -E python packaging/native_checks/device_vpn.py       # Linux and macOS
    python packaging/native_checks/device_vpn.py               # Windows, already elevated

The product's own `Session` starts its administrator's process and the pinned core, exactly as the
application does after the question of the system. A second core on 127.0.0.1 is the VPN server. Behind it
answers a service at an address that nobody has here, so a reply proves the whole way: program, system
route, adapter, node, exit. Programs in this check know nothing about a proxy. With a list of sites the rest
has to reach the real internet, so the connections of the core and of the local bypass leave past the adapter.

A server of a stranger carries the computer once as well: a page without encryption has to end at the application,
through the adapter and the firewall, and the server may not see it.

Then the application, the administrator's process and the core are killed, and each time the network has to
be as it was. With the kill switch the machine loses GitHub for less than a minute. A separate process ends
everything after a time limit, whatever happens to this one.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
from collections import deque
from contextlib import ExitStack, contextmanager, nullcontext, suppress
import faulthandler
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import split_tun                        # noqa: E402
from split_tun import CheckFailed, disposable, require, wait    # noqa: E402

PLATFORMS = ('darwin', 'linux', 'win32')
LIMIT = 600
LOCAL = '127.0.0.1'
LABEL = 'pwb-' + secrets.token_hex(6)   # Looked for in every packet that leaves the machine.
SERVICE, PROBE = f'{LABEL}.example.com', f'probe-{LABEL}.example.com'
TARGET, TARGET6 = '93.184.216.35', '2606:2800:220:1:248:1893:25c8:1946'
NAT64 = '64:ff9b::5db8:d823'            # The same address as a network without IPv4 writes it.
PUBLIC = '1.1.1.1', 'one.one.one.one'   # Answers everybody on port 80, by address and by name.
TEST_URL = f'http://{PROBE}/generate_204'
ANCHOR = 'com.apple/proxy-workbench-device'


def say(text):
    print(f'{time.strftime("%H:%M:%S")} {text}', file=sys.stderr, flush=True)


def output(*argv, seconds=20):
    with suppress(OSError, subprocess.SubprocessError):
        return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=seconds).stdout.decode('utf-8', 'replace')
    return ''


# ---------------------------------------------------------------- the server side

class Exit(split_tun.Service):
    """An HTTP proxy that answers for the test service itself. It dials nothing."""

    def __init__(self, tls, labels):
        super().__init__(tls)
        self.logins = {label: secrets.token_hex(16) for label in labels}
        self.refused, self.targets = [], []

    def serve(self, sock):
        first, *headers = split_tun._head(sock)
        given = [row.partition(':')[2].strip() for row in headers if row.lower().startswith('proxy-authorization:')]
        label = next((name for name, password in self.logins.items() if given == [
            'Basic ' + base64.b64encode(f'{name}:{password}'.encode()).decode('ascii')]), None)
        method, target, _ = first.split(' ')
        if label and method == 'CONNECT' and target in (f'{SERVICE}:443', f'{TARGET}:443', f'{PROBE}:80'):
            sock.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
            if target.endswith(':443'):
                self.targets.append(target)
                return self.reply(sock, label)
            split_tun._head(sock)
            return sock.sendall(b'HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        self.refused.append(target)
        sock.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')


def free_port():
    with socket.socket() as probe:
        probe.bind((LOCAL, 0))
        return probe.getsockname()[1]


class Server:
    """The pinned core as a VPN server on 127.0.0.1."""

    def __init__(self, binary, exit_, work, name='server'):
        self._binary, self._home, self._child = str(binary), Path(work) / name, None
        self._home.mkdir()
        self.ports, self.password = {kind: free_port() for kind in ('ss', 'socks5')}, secrets.token_hex(16)
        listeners = [
            dict(name='ss', type='shadowsocks', listen=LOCAL, port=self.ports['ss'], cipher='aes-256-gcm',
                 password=self.password, udp=False),
            dict(name='socks5', type='socks', listen=LOCAL, port=self.ports['socks5'], udp=False,
                 users=[dict(username='tester', password=self.password)])]
        self._config = json.dumps({
            'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'log-level': 'warning', 'find-process-mode': 'off',
            'geo-auto-update': False, 'tun': {'enable': False}, 'dns': {'enable': False},
            'profile': {'store-selected': False}, 'listeners': listeners,
            'proxies': [dict(name='via-' + label, type='http', server=LOCAL, port=exit_.port, username=label,
                             password=exit_.logins[label]) for label in self.ports],
            'rules': [*(f'IN-NAME,{label},via-{label}' for label in self.ports), 'MATCH,REJECT']}).encode()

    def start(self):
        env = dict(os.environ, HOME=str(self._home), NO_PROXY='*')
        with (self._home / 'core.log').open('ab') as log:
            self._child = subprocess.Popen([self._binary, '-d', str(self._home), '-f', '-'], cwd=self._home, env=env,
                                           stdin=subprocess.PIPE, stdout=log, stderr=log)
        with self._child.stdin:
            self._child.stdin.write(self._config)
        wait(lambda: all(self._open(port) for port in self.ports.values()), 'test_server_unavailable')

    @staticmethod
    def _open(port):
        with suppress(OSError), socket.create_connection((LOCAL, port), 1):
            return True
        return False

    def stop(self):
        child, self._child = self._child, None
        if child is not None:
            child.kill()
            child.wait(10)

    def log(self):
        return (self._home / 'core.log').read_text(encoding='utf-8', errors='replace')[-2000:]


class Helper(Server):
    """A program like Tor: a local port, and its own connections go to the internet as those of any program."""

    def __init__(self, binary, exit_, work):
        super().__init__(binary, exit_, work, 'helper')
        rules = [f'DOMAIN,{PROBE},via-ss', 'MATCH,DIRECT']      # The address of the test exists only at the exit.
        self._config = json.dumps(dict(json.loads(self._config), rules=rules)).encode()


# ---------------------------------------------------------------- what the machine looks like

def powershell(script):
    from system_dns import powershell as run
    return run(script)


def source(address):
    """The address of this machine that a program would use. Sends nothing."""
    family = socket.AF_INET6 if ':' in address else socket.AF_INET
    with suppress(OSError), socket.socket(family, socket.SOCK_DGRAM) as probe:
        probe.connect((address, 9))
        return probe.getsockname()[0].partition('%')[0]
    return None


def observe():
    """Routes, DNS, adapters and filters: everything that has to come back."""
    seen = dict(source4=source(TARGET), source6=source(TARGET6))
    if sys.platform == 'darwin':
        seen.update(links=output('/sbin/ifconfig', '-l').split(), resolvers=split_tun.resolvers(),
                    defaults=split_tun.default_routes(), filters=anchor(),
                    dns_keys=output('/bin/sh', '-c', 'echo list | /usr/sbin/scutil').count('sing-tun'))
    elif sys.platform == 'linux':
        seen.update(links=sorted(os.listdir('/sys/class/net')), rules4=output('ip', '-4', 'rule'),
                    rules6=output('ip', '-6', 'rule'), routes4=output('ip', '-4', 'route'),
                    resolvers=output('resolvectl', 'dns'), domains=output('resolvectl', 'domain'),
                    filters='proxy-workbench' in output('nft', 'list', 'tables'))
    else:
        seen.update(
            links=powershell('(Get-NetAdapter -IncludeHidden | Sort-Object Name).Name -join ","'),
            defaults=split_tun.default_routes(),
            resolvers=powershell('Get-DnsClientServerAddress | Sort-Object InterfaceIndex, AddressFamily | '
                                 'ForEach-Object { "$($_.InterfaceIndex) $($_.AddressFamily) $($_.ServerAddresses)" }'))
    return seen


def anchor():
    return [row for row in output('/sbin/pfctl', '-a', ANCHOR, '-s', 'rules').splitlines()
            if row.startswith(('pass', 'block'))]


def processes():
    """The administrator's part of the product that still runs, as rows of the process list."""
    if sys.platform == 'win32':
        rows = powershell('Get-CimInstance Win32_Process | ForEach-Object { "$($_.ProcessId) $($_.ExecutablePath) '
                          '$($_.CommandLine)" }').splitlines()
    else:
        rows = output('ps', '-axww', '-o', 'pid=,command=').splitlines()
    return [row.strip() for row in rows if ('proxy-workbench-device' in row or 'elevated_host' in row)
            and 'Get-CimInstance' not in row]


def core_pid():
    found = [row for row in processes() if 'proxy-workbench-device' in row and 'elevated_host' not in row]
    require(len(found) == 1, 'core_not_found', '\n'.join(processes()))
    return int(found[0].split()[0])


def kill(pid):
    os.kill(pid, getattr(signal, 'SIGKILL', signal.SIGTERM))    # Windows ends a process at once with either.


def restored(before, code):
    """Nothing of the product runs, and the network is what it was."""
    seen = {}

    def ready():
        seen.update(now=observe(), left=processes())
        return seen['now'] == before and not seen['left']

    try:
        wait(ready, code, 40, .5)
    except CheckFailed as exc:
        exc.detail = json.dumps(dict(before=before, **seen), indent=1)
        raise


def reaches_outside(address=PUBLIC[0], seconds=4, past=None):
    """Whether a program gets an answer from the internet itself. The test exit gives none."""
    with suppress(OSError), socket.socket() as sock:
        sock.settimeout(seconds)
        if past is not None:
            past(sock)
        sock.connect((address, 80))
        sock.sendall(b'GET / HTTP/1.0\r\nHost: 1.1.1.1\r\n\r\n')
        return bool(sock.recv(16))
    return False


# ---------------------------------------------------------------- packets on the real card

class Sniffer:
    """Every packet on the real network card. Windows has nothing suitable built in, so there it sees nothing."""

    def __init__(self):
        self.leaks, self._stop, self._tool = deque(maxlen=20), threading.Event(), None
        self.active = sys.platform != 'win32'

    def __enter__(self):
        if sys.platform == 'linux':
            self._sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.ntohs(3))
            self._sock.settimeout(.2)
            self._thread = threading.Thread(target=self._linux, daemon=True)
        elif sys.platform == 'darwin':
            link = re.search(r'interface: (\S+)', output('/sbin/route', '-n', 'get', TARGET))[1]
            self._tool = subprocess.Popen(['/usr/sbin/tcpdump', '-n', '-l', '--immediate-mode', '-i', link, '-s', '0',
                                           f'host {TARGET} or host {TARGET6} or port 53'],
                                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self._thread = threading.Thread(target=self._mac, daemon=True)
        if self.active:
            self._thread.start()
            time.sleep(1.5)
        return self

    def _linux(self):
        wanted = [LABEL.encode(), ipaddress.ip_address(TARGET).packed, ipaddress.ip_address(TARGET6).packed]
        while not self._stop.is_set():
            with suppress(TimeoutError):
                data, (link, _, kind, hardware, *_) = self._sock.recvfrom(65535)
                # A packet that went into the adapter just before its end: the card has no name any more, but its type
                # came with the packet, and no real card is of this one (ARPHRD_NONE).
                gone = not link and hardware == 65534
                if kind == 4 and link not in ('lo', 'pwbopen0') and not gone and (
                        wanted[0] in data.lower() or any(item in data for item in wanted[1:])):
                    self.leaks.append(f'{link or hardware} {data[:60].hex()}')      # 4 is outgoing.

    def _mac(self):
        for row in self._tool.stdout:
            text = row.decode('utf-8', 'replace')
            if LABEL in text.lower() or TARGET in text or TARGET6 in text:
                self.leaks.append(text.strip())

    def check(self, code):
        if not self.active:
            return
        time.sleep(.5)
        require(self._thread.is_alive(), 'capture_stopped', code)
        require(not self.leaks, code, '\n'.join(self.leaks.copy()))

    def __exit__(self, *_):
        self._stop.set()
        if self._tool is not None:
            self._tool.kill()
            self._tool.wait(5)
        if self.active:
            self._thread.join(3)
            if self._tool is not None:
                self._tool.stdout.close()
            else:
                self._sock.close()


# ---------------------------------------------------------------- programs that ignore every proxy

def reply(host, exit_, root, label):
    """One verified HTTPS answer through a node, by name or by address."""
    problem = ''
    for _ in range(4):
        path, before = '/' + secrets.token_hex(12), len(exit_.seen)
        try:
            with socket.create_connection((host, 443), timeout=8) as sock:
                status, body = split_tun.fetch(sock, SERVICE, root, path)
        except OSError as exc:
            problem = repr(exc)
            time.sleep(.5)
            continue
        require(status.startswith('HTTP/1.1 200') and body == exit_.answer(path), 'wrong_answer', status)
        require(exit_.seen[before:] == [(label, path)], 'wrong_node', str(exit_.seen[before:]))
        return
    raise CheckFailed('no_answer', f'{host}: {problem}')


def ask_the_system(name):
    with suppress(OSError):
        return socket.gethostbyname(name)


def first_address(name):
    """A missing OS reply must fail the current scenario before the job's watchdog intervenes."""
    answer = []
    worker = threading.Thread(target=lambda: answer.append(ask_the_system(name)), daemon=True)
    worker.start()
    worker.join(5)
    return answer[0] if answer else None


def lookup(server, name, seconds=5):
    """One DNS question to a chosen server, as a program with a resolver of its own asks. Returns an address."""
    body = struct.pack('!6H', 7, 0x0100, 1, 0, 0, 0) + b''.join(
        bytes([len(part)]) + part.encode() for part in name.split('.')) + b'\0' + struct.pack('!2H', 1, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(seconds)
        sock.sendto(body, (server, 53))
        answer = sock.recv(2048)
    require(answer[:2] == body[:2] and struct.unpack('!H', answer[6:8])[0], 'dns_without_answer')
    return socket.inet_ntoa(answer[-4:])


def inside(address):
    return address is not None and ipaddress.ip_address(address) in ipaddress.ip_network('198.18.0.0/15')


# ---------------------------------------------------------------- the check

def options(**more):
    from proxy_workbench.unblock.nodes import profile
    # The nodes are on this computer, and `profile` asks for the way past the adapter that they do not need here.
    return profile.Options(tun=True, test_url=TEST_URL, bypass_addresses=('198.51.100.77',), **more)


def through_the_named(found, exit_, root):
    """The traffic uses the server that the program names. Right after a start it may still settle on another one."""
    for _ in range(5):
        name = found.state()['current']['name']
        try:
            return reply(TARGET, exit_, root, name)
        except CheckFailed as exc:
            now = found.state()['current']
            if exc.code != 'wrong_node' or now and now['name'] == name:
                raise
    raise CheckFailed('server_never_settles')


def nodes(server, exit_):
    from proxy_workbench.unblock.nodes.model import Node
    account = dict(server=LOCAL, udp=True)
    return [
        Node.build(dict(account, type='ss', port=server.ports['ss'], cipher='aes-256-gcm',
                        password=server.password), 'ss'),
        Node.build(dict(account, type='socks5', port=server.ports['socks5'], username='tester',
                        password=server.password), 'socks5'),
        Node.build(dict(type='http', server=LOCAL, port=exit_.port, username='http',
                        password=exit_.logins['http']), 'http')]


@contextmanager
def session(data, **more):
    from proxy_workbench.unblock.connection import runtime
    events = []

    def happened(row):
        events.append((row['event'], row.get('code')))
        say(' '.join(('  ', row['event'], row.get('name') or '', row.get('code') or '')).rstrip())

    found = runtime.Session(data, on_event=happened, **more)
    try:
        yield found
    except CheckFailed as exc:
        exc.detail += '\n' + json.dumps(dict(state={key: value for key, value in found.state().items()
                                                    if key in ('state', 'code', 'device', 'restarts')}, events=events,
                                             processes=processes(), machine=observe()), indent=1)
        raise
    finally:
        found.stop()


def diagnose(data, rows, **more):
    """The product keeps the core silent. Start the same document with a log, for the output of this job only."""
    from proxy_workbench.vpn import distribution as vpn_distribution
    from proxy_workbench.unblock.connection import elevated, elevated_host, runtime
    from dataclasses import asdict, replace
    chosen = asdict(replace(options(**more), platform=elevated.PLATFORM))
    port = free_port()
    config, _ = elevated_host.configuration(dict(
        nodes=[dict(name=row.name, options=row.options, source=row.source) for row in rows],
        options=chosen, port=port, listen=port, password=None))
    config['log-level'] = 'debug'
    with tempfile.TemporaryDirectory() as home:
        child = subprocess.Popen([str(vpn_distribution.resolve_pinned(data)[0]), '-d', home, '-f', '-'], cwd=home,
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        ending = threading.Timer(8, child.terminate)
        ending.start()
        text = child.communicate(runtime.Session('unused')._builder().encode(config))[0]
        ending.cancel()
    return text[-6000:].decode('utf-8', 'replace')


def begin(found, rows, **more):
    from proxy_workbench.unblock.nodes.model import UnblockError
    say('starting')
    started = time.monotonic()
    try:
        state = found.start(rows, options(**more))
    except UnblockError as exc:
        detail = f'{exc.code} {exc.detail}'
        with suppress(Exception):
            detail += '\n' + diagnose(found.data, rows, **more)
        raise CheckFailed('start_failed', detail) from None
    require((state['state'], state['device']) == ('on', 'on'), 'not_connected', json.dumps(
        {key: state[key] for key in ('state', 'code', 'device', 'nodes', 'events')}, default=str))
    say(f'connected in {(time.monotonic() - started) * 1000:.1f} ms')
    return state


def check_strangers():
    """Another user of this computer must not reach the core or its controller, which asks nobody for a password."""
    if sys.platform == 'win32':
        return                          # `elevated_windows.Host.open` refuses any other access list by itself.
    from proxy_workbench.unblock.connection import elevated_host
    folder = elevated_host.Posix()._place()
    require(list(folder.glob('run-*/control')), 'controller_not_found', str(folder))
    for place in (folder, *folder.glob('*'), *folder.glob('run-*/control')):
        done = subprocess.run(['/bin/ls', '-d', f'{place}/.' if place.is_dir() else str(place)], user='nobody', cwd='/',
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        require(done.returncode, 'administrator_folder_is_open', str(place))


def check_connection(data, rows, exit_, root, before, sniffer):
    """Connect, reach the service by name and by address through every node, look for leaks and leave."""
    from proxy_workbench.unblock.connection import elevated
    require(not elevated.other_vpn(), 'machine_already_has_a_vpn')
    with session(data, kill_switch=False) as found:
        begin(found, rows)
        say('connected')
        check_strangers()
        require(inside(source(TARGET)), 'traffic_not_captured', str(source(TARGET)))
        for address in (TARGET6, NAT64):
            six = source(address)       # None is a machine that has no IPv6 at all.
            require(six is None or six.startswith('fdfe:dcba:9876:'), 'ipv6_not_captured', f'{address} {six}')
        near = before['source4'].rpartition('.')[0] + '.1'
        require(source(near) == before['source4'], 'local_network_captured', f'{near} {source(near)}')
        for node in rows:
            found.select(node.name)
            reply(TARGET, exit_, root, node.name)
            reply(SERVICE, exit_, root, node.name)
        require(f'{SERVICE}:443' in exit_.targets, 'name_not_sent_to_the_exit')
        say('three kinds of nodes answer')
        # The system resolver and a program that asks a public server: both answers come from the adapter.
        for ask in (lambda: socket.gethostbyname('a.' + SERVICE), lambda: lookup('8.8.8.8', 'b.' + SERVICE),
                    lambda: lookup('9.9.9.9', 'c.' + SERVICE)):
            address = ask()
            require(inside(address), 'dns_past_the_vpn', address)
        with suppress(OSError), socket.create_connection((TARGET6, 80), timeout=4) as sock:
            sock.sendall(b'GET / HTTP/1.0\r\n\r\n')
            require(not sock.recv(16), 'ipv6_leaks')
        # An HTTP proxy cannot carry it. The core leads a whole socket the way of its first packet, so the second
        # attempt begins with an address that belongs to a local network.
        for first in (None, '172.31.254.253'):
            with suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                for address in filter(None, (first, TARGET, TARGET, TARGET)):
                    sock.sendto(b'near' if address == first else LABEL.encode(), (address, 4433))
                    time.sleep(.2)
        if sys.platform == 'linux':     # A program that asks the router over the card itself, as systemd-resolved does.
            for past in (elevated.outside, bound_to_the_card):
                with suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    past(sock)
                    sock.sendto(LABEL.encode(), (near, 53))
        require(not reaches_outside(), 'traffic_past_the_exit')
        sniffer.check('packets_past_the_vpn')
        say('no leaks')
        require(elevated.other_vpn(), 'own_adapter_not_recognized')
        require(reaches_outside(past=elevated.outside), 'bypass_does_not_leave')
        say('the bypass leaves past the adapter')
        state = found.reload(rows[:1], options())
        require(state['state'] == 'on', 'reload_failed', str(state['code']))
        reply(TARGET, exit_, root, rows[0].name)
    restored(before, 'not_restored_after_stop')
    require(reaches_outside(), 'network_lost_after_stop')
    say('stopped, everything is back')


@contextmanager
def beside(helper):
    """A helper of the application in this process, on a loop of its own as there. Gives its port."""
    loop = asyncio.new_event_loop()
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()

    def run(call):
        return asyncio.run_coroutine_threadsafe(call, loop).result(20)

    try:
        try:
            yield run(helper.start())
        finally:
            run(helper.close())
    finally:
        loop.call_soon_threadsafe(loop.stop)
        thread.join(5)


def local_bypass():
    """The helper that opens sites without a server."""
    from proxy_workbench.unblock.ways import desync
    return beside(desync.Proxy())


def page(host):
    """What a browser gets that opens a page without encryption and knows nothing about a proxy."""
    found = b''
    with suppress(OSError), socket.create_connection((host, 80), timeout=8) as sock:
        sock.sendall(f'GET /private HTTP/1.1\r\nHost: {host}\r\nUpgrade-Insecure-Requests: 1\r\n\r\n'.encode())
        while part := sock.recv(4096):
            found += part
    return found


def check_stopped_pages(data, rows, server, exit_, root, before, sniffer):
    """A stranger's server carries the computer. A page without encryption ends at the application, and the end of the
    server opens nothing."""
    from unittest.mock import patch
    from proxy_workbench.unblock.connection import pins, plain_gate, runtime
    from proxy_workbench.unblock.nodes.model import Node
    stranger, gate = Node.build(rows[0].options, rows[0].name, 'public'), plain_gate.Gate()
    # The app never takes a stranger's server that stands on this very computer. The one of this check does.
    require(pins.look([stranger]) == [], 'local_stranger_accepted')
    with (patch.object(pins, '_literals_ok', lambda node: True), beside(gate) as port,
          session(data, kill_switch=True, timing=runtime.Timing(probe=2, rescan=(2,))) as found):
        begin(found, [stranger], allow_public=True, plain_port=port)
        reply(SERVICE, exit_, root, stranger.name)
        refused = len(exit_.refused)
        for host in (SERVICE, TARGET):
            answer = page(host)
            require(answer.startswith(b'HTTP/1.1 403 ') and f'https://{host}/private'.encode() in answer,
                    'page_not_stopped', f'{host} {answer[:200]}')
        require([*gate.pages] == [SERVICE, TARGET], 'page_not_noted', str([*gate.pages]))
        # The system asks for names of its own at any moment, and those questions travel encrypted. Only a page counts.
        seen = [target for target in exit_.refused[refused:] if target.endswith(':80') or target.startswith((SERVICE, TARGET))]
        require(seen == [], 'stranger_has_seen_a_page', str(exit_.refused[refused:]))
        server.stop()
        wait(lambda: found.state()['state'] == 'no_node', 'dead_server_not_noticed', 40)
        require(not reaches_outside(), 'leak_without_the_stranger')
        sniffer.check('packets_of_a_stopped_page')
        server.start()
        wait(lambda: found.state()['state'] == 'on', 'server_not_found_again', 40)
    restored(before, 'not_restored_after_stopped_pages')
    require(reaches_outside(), 'network_lost_after_stopped_pages')
    say('pages without encryption end at the application, everything is back')


def check_lists(data, rows, exit_, root, before, sniffer):
    """One site through the server, everything else as without a VPN: from the core itself, then from the bypass."""
    for name, helper in (('core', nullcontext()), ('bypass', local_bypass())):
        try:
            with helper as port, session(data, kill_switch=True) as found:
                begin(found, rows[:1], mode='blocked', domains=(SERVICE,), desync_port=port)
                # The previous scenario may have cached SERVICE. The first question after node_found must be fresh.
                address = first_address(f'{name}.{SERVICE}')
                require(inside(address), f'first_dns_past_the_vpn_{name}', str(address))
                reply(SERVICE, exit_, root, rows[0].name)
                for address in PUBLIC:
                    require(inside(source(TARGET)), 'traffic_not_captured')
                    wait(lambda: reaches_outside(address), f'direct_site_closed_{name}', 20)
        finally:
            sniffer.check(f'packets_of_lists_{name}')
        restored(before, 'not_restored_after_lists')
        say(f'one site through the server, the others past it through the {name}')


def bound_to_the_card(sock):
    """Every program may do that on Linux."""
    from proxy_workbench.unblock.connection import elevated
    card = elevated._linux_link(socket.AF_INET, elevated._source(socket.AF_INET, ('192.0.2.1', 9)))
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, card.encode() + b'\0')


def check_insistent_programs(sniffer, seconds):
    """A program that chooses the real card itself gets nothing either."""
    from proxy_workbench.unblock.connection import elevated
    for past in (elevated.outside, *([bound_to_the_card] if sys.platform == 'linux' else ())):
        require(not reaches_outside(seconds=seconds, past=past), 'leak_of_an_insistent_program')
        with suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            past(sock)
            sock.sendto(LABEL.encode(), (TARGET, 4433))
    sniffer.check('packets_of_an_insistent_program')


@contextmanager
def names_like_networkmanager():
    """On a desktop NetworkManager lets systemd-resolved ask the servers of the real card about every name."""
    card = re.search(r'^default via \S+ dev (\S+)', output('ip', 'route'), re.M) if sys.platform == 'linux' else None
    before = output('resolvectl', 'domain', card[1]) if card else ''
    if before:
        output('resolvectl', 'domain', card[1], '~.')
    try:
        yield
    finally:
        if before:
            output('resolvectl', 'domain', card[1], *(before.partition(': ')[2].split() or ['']))


@contextmanager
def pushed_routes():
    """Routes that a router hands out (DHCP option 121) to see the traffic of somebody with a VPN: TunnelVision.

    They are narrower than those of any adapter. Here they lead where the default route leads too, so the machine
    notices nothing. macOS and Windows close the way by a filter that does not look at routes.
    """
    if sys.platform != 'linux':
        yield False
        return
    added = []
    try:
        for family, networks in (('-4', ('0.0.0.0/1', '128.0.0.0/1', '1.1.1.0/24', TARGET + '/32')),
                                 ('-6', ('2000::/3', TARGET6 + '/128'))):
            way = re.search(r'^default (via \S+ dev \S+)', output('ip', family, 'route'), re.M)
            for network in networks if way else ():
                added.append((family, network))
                done = output('ip', family, 'route', 'add', network, *way[1].split())
                require(not done, 'route_not_added', done)
        require(added, 'machine_without_a_router')
        yield True
    finally:
        for family, network in added:
            output('ip', family, 'route', 'del', network)


def check_pushed_routes(data, rows, exit_, root, sniffer):
    """The kill switch keeps the traffic in the adapter whatever routes the network hands out."""
    before = observe()
    with session(data, kill_switch=True) as found:
        begin(found, rows[:1])
        for address in (TARGET, PUBLIC[0], *([TARGET6] if before['source6'] else ())):
            seen = source(address)
            require(inside(seen) or str(seen).startswith('fdfe:'), 'pushed_route_leads_past_the_vpn',
                    f'{address} {seen}')
        reply(TARGET, exit_, root, rows[0].name)
        reply(SERVICE, exit_, root, rows[0].name)
        for address in (TARGET, TARGET6):
            with suppress(OSError), socket.socket(socket.AF_INET6 if ':' in address else socket.AF_INET,
                                                  socket.SOCK_DGRAM) as sock:
                sock.sendto(LABEL.encode(), (address, 4433))
        require(not reaches_outside(), 'leak_over_a_pushed_route')
        sniffer.check('packets_over_a_pushed_route')
        # Without the kill switch these routes win. That shows that the check above has checked something.
        found.kill_switch = False
        require(found.reload(rows[:1], options())['state'] == 'on', 'reload_failed')
        require(source(PUBLIC[0]) == before['source4'], 'pushed_route_without_effect', str(source(PUBLIC[0])))
    restored(before, 'not_restored_after_pushed_routes')
    say('routes of the router lead nowhere')


def check_kill_switch(data, rows, server, exit_, root, before, sniffer):
    """Nothing leaves without a core and without a working server. A normal end opens the network."""
    from proxy_workbench.unblock.connection import runtime
    timing = runtime.Timing(probe=2, rescan=(2,), restart=(6, 6))
    with session(data, kill_switch=True, timing=timing) as found:
        begin(found, rows[:2])
        through_the_named(found, exit_, root)
        require(not reaches_outside(), 'traffic_past_the_exit')
        check_insistent_programs(sniffer, 2)
        kill(core_pid())
        end, tries = time.monotonic() + 5, 0
        # The resolver of the system tries again and again, longer than this loop lasts.
        for number in range(4):
            threading.Thread(target=ask_the_system, args=(f'{number}.{SERVICE}',), daemon=True).start()
        check_insistent_programs(sniffer, .5)
        while time.monotonic() < end:
            require(not reaches_outside(seconds=1), 'leak_without_a_core')
            with suppress(OSError):
                socket.create_connection((TARGET, 443), timeout=.5).close()
            with suppress(OSError, CheckFailed):
                lookup('8.8.8.8', f'{tries}.{SERVICE}', .2)
            tries += 1
            time.sleep(.01)
        sniffer.check('packets_without_a_core')
        say(f'no core for a moment, {tries} attempts, nothing left')
        wait(lambda: found.state()['restarts'] == 1 and found.state()['state'] == 'on', 'core_did_not_return', 40)
        through_the_named(found, exit_, root)
        server.stop()
        wait(lambda: found.state()['state'] == 'no_node', 'dead_server_not_noticed', 40)
        require(not reaches_outside(), 'leak_without_a_server')
        sniffer.check('packets_without_a_server')
        say('no server, nothing left')
        server.start()
        wait(lambda: found.state()['state'] == 'on', 'server_not_found_again', 40)
    restored(before, 'not_restored_after_kill_switch')
    require(reaches_outside(), 'network_lost_after_kill_switch')


def check_way_in(data, rows, before):
    """The kill switch of a server that is reached over the internet: the named port answers, and only answers."""
    import way_in_linux as away
    with away.somebody_away() as pairs:
        for here, there in pairs:
            with away.listener(here) as port:
                require(away.comes_in(here, port), 'way_in_without_a_vpn', here)
                with session(data, kill_switch=True) as found:
                    begin(found, rows[:1])
                    require(not away.comes_in(here, port), 'way_in_was_not_closed', here)   # Or this check proves nothing.
                    state = found.reload(rows[:1], options(answer_ports=(str(port),)))
                    require(state['state'] == 'on', 'reload_failed', str(state['code']))
                    require(away.comes_in(here, port), 'administrator_locked_out', output('nft', 'list', 'ruleset')[-3000:])
                    require(not reaches_outside(), 'traffic_past_the_exit')
                    kill(core_pid())
                    require(away.comes_in(here, port), 'administrator_locked_out_without_a_core', here)
            with session(data, kill_switch=True) as found:      # The port is free now, and a program takes it.
                begin(found, rows[:1], answer_ports=(str(port),))
                require(not away.goes_out(here, there, port), 'connection_begins_at_the_open_port', here)
    restored(before, 'not_restored_after_way_in')
    say('the way in stays open, and nothing else')


def check_local_helper(data, binary, exit_, before, work):
    """The only server is a program of this computer. Its own connections must not come back to it for ever."""
    from proxy_workbench.unblock.connection import elevated
    from proxy_workbench.unblock.nodes.model import Node
    if not elevated.sees_programs():
        return say('this system does not tell programs apart, so helpers stay out')
    helper = Helper(binary, exit_, work)
    helper.start()
    try:
        node = Node.build(dict(type='socks5', server=LOCAL, port=helper.ports['socks5'], username='tester',
                               password=helper.password, udp=False), 'helper')
        with session(data, kill_switch=True) as found:
            begin(found, [node], local_apps=(os.path.realpath(binary),))
            require(inside(source(PUBLIC[0])), 'traffic_not_captured')
            wait(reaches_outside, 'helper_without_a_way_out', 20)
        restored(before, 'not_restored_after_helper')
    except CheckFailed as exc:
        exc.detail += '\nhelper: ' + helper.log()
        raise
    finally:
        helper.stop()
    say('a local helper carries the traffic of the computer')


def check_killed_application(data, rows, before):
    message = json.dumps(dict(data=str(data), nodes=[dict(options=row.options, name=row.name) for row in rows]))
    child = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--application', TEST_URL],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        child.stdin.write(message.encode() + b'\n')
        child.stdin.flush()
        line = child.stdout.readline().decode().strip()
        require(line == 'on', 'application_not_connected', line)
        require(inside(source(TARGET)) and processes(), 'traffic_not_captured')
    finally:
        child.kill()
        child.wait(10)
        child.stdin.close()
        child.stdout.close()
    restored(before, 'not_restored_after_killed_application')
    say('killed application, everything is back')


def check_killed_administrator(data, rows, before):
    with session(data, kill_switch=True) as found:
        begin(found, rows)
        question = found._device._question
        if sys.platform == 'win32':
            from proxy_workbench.unblock.connection import elevated_windows
            pid = elevated_windows._dll('kernel32').GetProcessId(question._process)
        else:
            pid = question._child.pid
        kill(pid)
        wait(lambda: found.state()['state'] == 'off', 'session_did_not_end', 30)
        require(found.state()['code'] == 'device_lost', 'wrong_end', str(found.state()['code']))
        restored(before, 'not_restored_after_killed_administrator')
    require(reaches_outside(), 'network_lost_after_killed_administrator')
    say('killed administrator process, everything is back')


def check_other_account():
    """An ordinary user of Windows types the password of an administrator. Then two accounts talk to each other.

    A temporary account plays the application, and this one starts the administrator's process of the product.
    """
    import windows_login as login
    from proxy_workbench.unblock.connection import elevated, elevated_host
    say('starting as an ordinary user')
    token, ended = secrets.token_hex(32), []
    with split_tun.Machine() as machine:
        account = login.create_account(machine)
        folder = login.stage(machine, account)
        place = folder / 'out' / 'endpoint'

        def administrator():
            wait(place.exists, 'ordinary_user_did_not_start', 90)
            command = elevated._command(elevated_host.PROTOCOL, place.read_text(), account.sid,
                                        hashlib.sha256(token.encode()).hexdigest())
            ended.append(subprocess.run(command, timeout=90).returncode)

        thread = threading.Thread(target=administrator, daemon=True)
        thread.start()
        try:
            login.run_child(account, folder, Path(__file__).name, dict(token=token), 150)
        except CheckFailed as exc:
            thread.join(10)
            exc.detail += f'\nadministrator: {ended}'
            raise
        thread.join(60)
    require(ended == [4], 'administrator_ended_otherwise', str(ended))      # No core has come before the end.
    say('an ordinary user and an administrator with another account understand each other')


def as_user(request):
    """The application of `check_other_account`."""
    from proxy_workbench.unblock.connection import elevated_host, elevated_windows as windows
    require(not windows.administrator(), 'ordinary_user_required')
    listener = windows.Listener('proxy-workbench-' + secrets.token_hex(16))
    fresh = Path(request['result']).with_name('endpoint.new')
    fresh.write_text(listener.endpoint)
    fresh.replace(fresh.with_name('endpoint'))
    wait(lambda: listener.accept(.5), 'administrator_did_not_come', 90)
    channel = listener.channel(elevated_host.MAX_ANSWER)
    channel.send(dict(token=request['token']))
    answer = channel.receive(60)
    channel.close()
    require(answer == dict(open=elevated_host.PROTOCOL), 'wrong_greeting', str(answer))
    return dict(ok=True)


def application(test_url):
    """The application that is going to be killed."""
    global TEST_URL
    from proxy_workbench.unblock.connection import runtime
    from proxy_workbench.unblock.nodes.model import Node, UnblockError
    TEST_URL = test_url
    message = json.loads(sys.stdin.readline())
    found = runtime.Session(message['data'], kill_switch=True)
    try:
        state = found.start([Node.build(row['options'], row['name']) for row in message['nodes']], options())
        print(state['state'] if state['device'] == 'on' else state['device'], flush=True)
    except UnblockError as exc:
        print(exc.code, flush=True)
    time.sleep(LIMIT)


# ---------------------------------------------------------------- the time limit

def check_linux_rules(parent_namespace):
    """Exercise real iproute2 and netfilter only inside the disposable runner's new network namespace."""
    disposable(('linux',))
    here = os.stat('/proc/self/ns/net').st_ino
    require(here not in (parent_namespace, os.stat('/proc/1/ns/net').st_ino), 'network_namespace_required')
    from proxy_workbench.unblock.connection import elevated_linux as linux
    from proxy_workbench.unblock.connection.elevated_linux import Wall
    from proxy_workbench.unblock.nodes.model import UnblockError

    def command(*args):
        return subprocess.run(args, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=10).stdout

    command('ip', 'link', 'set', 'lo', 'up')
    for family in ('-4', '-6'):
        for number in ('8700', '8750', '8999', '9001'):
            command('ip', family, 'rule', 'add', 'pref', number, 'lookup', '99', 'proto', '4')
        command('ip', family, 'route', 'add', 'blackhole', 'default', 'table', '2022')
    # Ubuntu images with only iptables-nft still have the real nf_tables kernel API.
    foreign = linux.Filter()
    foreign._name = name = 'proxy-workbench-device'
    with foreign._open() as sock:
        foreign._send(sock, (0, 0x600, [linux._pack(1, name)]),
                      (3, 0x400, [linux._pack(1, name), linux._pack(3, 'other')]),
                      (6, 0xC00, linux._rule_in(name, 'other', [], linux.ACCEPT)))
    for tool in ('iptables', 'ip6tables'):
        command(tool, '-w', '3', '-A', 'OUTPUT', '-o', 'lo', '-j', 'ACCEPT')

    def snapshot():
        with foreign._open() as sock:
            handle = foreign._lookup(sock)
        return [command('ip', family, '-N', '-d', 'rule', 'show') for family in ('-4', '-6')] + [
            command('ip', family, 'route', 'show', 'table', '2022') for family in ('-4', '-6')] + [
            command('iptables', '-S'), command('ip6tables', '-S'), handle,
            command('nft', '-s', 'list', 'ruleset') if shutil.which('nft') else None]

    before = snapshot()

    def restored(code):
        try:
            wait(lambda: snapshot() == before, code, seconds=3)
        except CheckFailed:
            for name, old, new in zip(('rules4', 'rules6', 'table4', 'table6', 'filter4', 'filter6',
                                       'handle', 'nft'), before, snapshot()):
                if old != new:
                    say(f'{name}: {str(old)[:1600]} -> {str(new)[:3000]}')
            raise

    with tempfile.TemporaryDirectory() as folder:
        wall = Wall(Path(folder))
        wall.clear()
        tun = {}
        wall.prepare(tun)
        require(tun['iproute2-table-index'] != 2022 and tun['iproute2-rule-index'] > 9001, 'routing_collision')
        wall.build(('198.51.100.7/32',), True, None)
        current = snapshot()
        for family in range(2):
            for row in before[family].splitlines():
                require(row in current[family].splitlines(), 'lost_rule', repr(row))
        require(current[2:7] == before[2:7], 'wrong_firewall_or_table')
        with wall._filter._open() as sock:
            require(wall._filter._lookup(sock) != before[6], 'missing_private_table')
        wall.build((), False, None)
        wall.clear()
        restored('linux_rules_not_restored')

        class Broken(Wall):
            def _ip(self, family, verb, *args):
                if family == 6 and verb == 'add' and 'fwmark' in args:
                    return 2, 'interrupted'
                return super()._ip(family, verb, *args)

        try:
            Broken(Path(folder)).build((), False, None)
        except UnblockError as exc:
            require('ipv6 rule' in str(exc.detail), 'wrong_failure')
        else:
            raise CheckFailed('missed_failure')
        restored('linux_partial_rollback')

        child = os.fork()
        if not child:
            try:
                Wall(Path(folder)).build((), False, None)
            except (UnblockError, OSError):
                os._exit(1)
            os._exit(0)               # No close, like a killed administrator.
        require(os.waitpid(child, 0)[1] == 0 and snapshot()[0] != before[0], 'no_abandoned_rules')
        watcher = Wall(Path(folder))
        require(watcher.recover(), 'linux_missing_receipt')
        watcher.clear()
        restored('linux_watchdog_cleanup')
    return 0


def rescue(pid, seconds):
    """A process of its own. After the limit it ends the check and takes back what is left."""
    time.sleep(seconds)
    with suppress(OSError):
        kill(pid)
    time.sleep(20)                      # The administrator's process sees the end of the application by itself.
    for row in processes():
        with suppress(OSError, ValueError):
            kill(int(row.split()[0]))
    if sys.platform == 'darwin':
        output('/sbin/pfctl', '-a', ANCHOR, '-F', 'rules')
    elif sys.platform == 'linux':
        from proxy_workbench.unblock.connection import elevated_host, elevated_linux
        wall = elevated_linux.Wall(elevated_host.Posix()._place())
        if wall.recover():
            wall.clear()
    return 0


@contextmanager
def limited(seconds):
    flags = (dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS)
             if sys.platform == 'win32' else dict(start_new_session=True))
    child = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--rescue', str(os.getpid()),
                              '--limit', str(seconds)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, **flags)
    try:
        yield
    finally:
        child.kill()
        child.wait(10)


def run(archive=None):
    from proxy_workbench.unblock.connection import elevated
    faulthandler.dump_traceback_later(150, repeat=True)     # Where it hangs, if it does.
    require(elevated.administrator(), 'administrator_required')
    require(elevated.available() == dict(platform=elevated.PLATFORM, how='direct'), 'wrong_way')
    if sys.platform == 'linux':
        disposable(('linux',))
        subprocess.run(['unshare', '--net', '--', sys.executable, '-B', str(Path(__file__).resolve()),
                        '--linux-rules', str(os.stat('/proc/self/ns/net').st_ino)], check=True, timeout=60)
        say('foreign Linux rules and routes preserved in a private network namespace')
    with tempfile.TemporaryDirectory(prefix='pwb-device-check-') as work, ExitStack() as stack:
        data, (binary, _, version) = split_tun.prepare_core(work, archive)
        authority = split_tun.Authority(work, (SERVICE,))
        stack.enter_context(names_like_networkmanager())
        before = observe()
        require(reaches_outside(), 'machine_without_network')
        exit_ = stack.enter_context(Exit(authority.server, ('ss', 'socks5', 'http')))
        server = Server(binary, exit_, work)
        stack.callback(server.stop)
        server.start()
        rows = nodes(server, exit_)
        stack.enter_context(limited(LIMIT))
        sniffer = stack.enter_context(Sniffer())
        try:
            check_connection(data, rows, exit_, authority.root, before, sniffer)
            sniffer.check('packets_after_connection')
            check_lists(data, rows, exit_, authority.root, before, sniffer)
            check_stopped_pages(data, rows, server, exit_, authority.root, before, sniffer)
            sniffer.check('packets_after_stopped_pages')
            check_local_helper(data, binary, exit_, before, work)
            sniffer.check('packets_of_local_helper')
            check_killed_application(data, rows, before)
            sniffer.check('packets_of_killed_application')
            check_killed_administrator(data, rows, before)
            sniffer.check('packets_of_killed_administrator')
            if sys.platform == 'linux':
                check_way_in(data, rows, before)
                sniffer.check('packets_of_way_in')
            with pushed_routes() as pushed:
                if pushed:
                    check_pushed_routes(data, rows, exit_, authority.root, sniffer)
                    sniffer.check('packets_after_pushed_routes')
                check_kill_switch(data, rows, server, exit_, authority.root, observe(), sniffer)
                sniffer.check('packets_after_kill_switch')
            restored(before, 'not_restored_at_the_end')
            if sys.platform == 'win32':
                check_other_account()
        except CheckFailed as exc:
            exc.detail += '\nserver: ' + server.log()
            raise
    return dict(ok=True, platform=elevated.PLATFORM, version=version, nodes=[row.kind for row in rows],
                packets='watched' if sniffer.active else 'not watched', restored=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    parser.add_argument('--limit', type=int, default=LIMIT, help=argparse.SUPPRESS)
    parser.add_argument('--rescue', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--application', help=argparse.SUPPRESS)
    parser.add_argument('--as-user', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--linux-rules', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.linux_rules is not None:
        return check_linux_rules(args.linux_rules)
    if args.as_user:
        import windows_login
        return windows_login.child_main(args.as_user, as_user)
    if args.rescue or args.application:
        try:
            disposable(PLATFORMS)
        except CheckFailed:
            return 2
        return rescue(args.rescue, args.limit) if args.rescue else application(args.application)

    def action():
        disposable(PLATFORMS)
        return run(args.archive)

    return split_tun.finish('Whole computer through the VPN', action)


if __name__ == '__main__':
    raise SystemExit(main())
