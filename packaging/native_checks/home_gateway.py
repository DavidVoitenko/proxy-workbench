"""A TV or a console behind this computer, with real rights and a second device, on a disposable GitHub machine.

    sudo -E python packaging/native_checks/home_gateway.py                    # macOS
    python packaging/native_checks/home_gateway.py                            # Windows, already elevated

The second device is in `second_device`: for the system it is a neighbour at the other end of a cable. It gets four
numbers as a person would type them and knows nothing about a VPN. The product's own `Session` leads this machine through
a server on 127.0.0.1, which answers by itself at an address that nobody has here. So an answer proves the whole way.

First the way is opened without the protection, and the watcher of the real card has to see the packets that leave past
the VPN. Without this step its later silence would prove nothing. Then come pages, TCP, UDP and DNS of the named device,
another device that nobody has named, a core that crashes, the end in order, a killed application and a killed
administrator's process. After each of them the settings of the network are compared with those from before.

The same device then uses the gateway for pages only, which needs no rights at all.
"""
from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack, contextmanager, suppress
import faulthandler
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import select
import socket
import socketserver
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

import device_vpn as whole                                          # noqa: E402
import second_device as second                                      # noqa: E402
import split_tun                                                    # noqa: E402
from split_tun import CheckFailed, disposable, require, wait        # noqa: E402

PLATFORMS = ('darwin', 'win32')
LIMIT = 2700                            # A call of PowerShell takes many seconds on a machine with ARM.
LABEL, SERVICE, TARGET = whole.LABEL, whole.SERVICE, whole.TARGET
ANSWER = secrets.token_hex(12).encode() + b'\n\n'
say = whole.say


# ---------------------------------------------------------------- the server

class _Talk(socketserver.BaseRequestHandler):
    def handle(self):
        with suppress(OSError, EOFError, struct.error):
            self.server.talk(self.request)


class Exit(socketserver.ThreadingTCPServer):
    """A SOCKS5 server that answers for every address itself, over TCP and UDP. It dials nothing."""

    daemon_threads = allow_reuse_address = True

    def __init__(self, authority, everybody=False, address='127.0.0.1'):
        super().__init__((address, 0), _Talk)
        self.port, self.tls, self.root = self.server_address[1], authority.server, authority.root_pem
        self.password = None if everybody else secrets.token_hex(12)
        self.pages, self.packets, self.others = [], [], []          # Other programs of this machine talk as well.
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @staticmethod
    def _exactly(sock, size):
        data = b''
        while len(data) < size:
            part = sock.recv(size - len(data))
            if not part:
                raise EOFError
            data += part
        return data

    @staticmethod
    def _place(data):
        """(host, port, the rest) of an address as SOCKS5 writes it."""
        if data[0] == 3:
            end = 2 + data[1]
            host = data[2:end].decode()
        else:
            end = {1: 5, 4: 17}[data[0]]
            host = socket.inet_ntop(socket.AF_INET if data[0] == 1 else socket.AF_INET6, data[1:end])
        return host, int.from_bytes(data[end:end + 2], 'big'), data[end + 2:]

    def talk(self, sock):
        sock.settimeout(30)
        _, count = self._exactly(sock, 2)
        offered = self._exactly(sock, count)
        if self.password is None:
            sock.sendall(b'\5\0')
        elif 2 not in offered:
            return sock.sendall(b'\5\xff')
        else:
            sock.sendall(b'\5\2')
            user = self._exactly(sock, self._exactly(sock, 2)[1])
            password = self._exactly(sock, self._exactly(sock, 1)[0])
            if (user, password) != (b'tester', self.password.encode()):
                return sock.sendall(b'\1\1')
            sock.sendall(b'\1\0')
        head = self._exactly(sock, 4)
        rest = {1: 6, 4: 18}.get(head[3])
        if rest is None:
            size = self._exactly(sock, 1)
            place = head[3:] + size + self._exactly(sock, size[0] + 2)
        else:
            place = head[3:] + self._exactly(sock, rest)
        host, port, _ = self._place(place)
        if head[1] == 3:
            return self._carry(sock)
        sock.sendall(b'\5\0\0\1' + bytes(6))
        if port == 443:
            sock = self.tls.wrap_socket(sock, server_side=True)
        asked = b''
        while b'\r\n\r\n' not in asked:
            part = sock.recv(4096)
            if not part:
                return None
            asked += part
        if b' /generate_204 ' in asked:
            return sock.sendall(b'HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        (self.pages if host in (SERVICE, TARGET) else self.others).append((host, port))
        sock.sendall(b'HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n' + ANSWER)
        if port == 443:
            sock.unwrap()
        return None

    def _carry(self, sock):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as carrier:
            here = self.server_address[0]
            carrier.bind((here, 0))
            sock.sendall(b'\5\0\0\1' + socket.inet_aton(here) + struct.pack('!H', carrier.getsockname()[1]))
            while True:
                ready = select.select([carrier, sock], [], [], 30)[0]
                if sock in ready or not ready:
                    return
                with suppress(ConnectionError):
                    data, sender = carrier.recvfrom(65535)
                    host, port, body = self._place(data[3:])
                    if host in (SERVICE, TARGET):
                        self.packets.append((host, port))
                    carrier.sendto(data[:len(data) - len(body)] + b'back:' + body, sender)


# ---------------------------------------------------------------- what leaves by the real card

class Watcher:
    """The packets of our device on the real card. `seen` ends the recording and returns their number."""

    def __init__(self):
        self._tool, self._file, self.note = None, Path(tempfile.gettempdir()) / f'{LABEL}.etl', ''

    def __enter__(self):
        if sys.platform == 'darwin':
            self._tool = subprocess.Popen(
                ['/usr/sbin/tcpdump', '-n', '-l', '--immediate-mode', '-i', _real(), f'host {TARGET} or net {second.NETWORK}'],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        else:
            self._command('filter', 'remove')
            self._command('filter', 'add', 'target', '-i', TARGET)
            self._command('filter', 'add', 'device', '-i', second.NAMED)
            self._command('filter', 'add', 'other', '-i', second.OTHER)
            self._command('start', '--capture', '--comp', 'nics', '--pkt-size', '128', '--file-name', str(self._file))
        time.sleep(2)
        return self

    @staticmethod
    def _command(*words):
        text = whole.output(str(Path(os.environ['SystemRoot']) / 'System32' / 'pktmon.exe'), *words, seconds=60)
        return text

    def seen(self):
        time.sleep(1)
        if sys.platform == 'darwin':
            require(self._tool.poll() is None, 'capture_stopped')
            self._tool.terminate()
            rows = self._tool.stdout.read().decode('utf-8', 'replace').splitlines()
            self._tool.wait(10)
            self._tool.stdout.close()
        else:
            said = self._command('stop')
            found = self._file.with_suffix('.txt')
            said += self._command('etl2txt', str(self._file), '--out', str(found))
            raw = found.read_bytes() if found.exists() else b''
            text = raw.decode('utf-16' if raw[:2] == b'\xff\xfe' else 'utf-8', 'replace')
            self.note = f'{said}\n{_real_hardware()}\n{text[:6000]}'
            # Our own adapter is a card as well. Only what the real one sends has its Ethernet address in front.
            mac = _real_hardware()
            rows = [row for row in text.splitlines() if mac in row.upper()]
        return [row.strip() for row in rows if TARGET in row or second.NAMED in row or second.OTHER in row]

    def __exit__(self, *_):
        if self._tool is not None and self._tool.poll() is None:
            self._tool.kill()
            self._tool.wait(10)
        if sys.platform == 'win32':
            self._command('stop')


def _real():
    return re.search(r'^default\s+\S+\s+\S+\s+(en\d+)', whole.output('/usr/sbin/netstat', '-rn', '-f', 'inet'), re.M)[1]


def _real_hardware():
    return whole.powershell("(Get-NetAdapter -Physical | Where-Object Status -eq Up | Select-Object -First 1).MacAddress").strip()


# ---------------------------------------------------------------- the settings of this computer

def observe():
    seen = whole.observe()
    if sys.platform == 'darwin':
        seen.update(forwarding=whole.output('/usr/sbin/sysctl', '-n', 'net.inet.ip.forwarding').strip(),
                    forwarding6=whole.output('/usr/sbin/sysctl', '-n', 'net.inet6.ip6.forwarding').strip(),
                    home=_anchor(), status=re.findall(r'Status: (\w+)', whole.output('/sbin/pfctl', '-s', 'info')),
                    main=_rows(whole.output('/sbin/pfctl', '-s', 'rules')),
                    tokens=whole.output('/sbin/pfctl', '-s', 'References').count('pfctl'))
    else:
        from proxy_workbench.unblock.connection import elevated_home_windows as system
        seen.update(closing=system.is_shut(), forwarding=whole.powershell(
            'Get-NetIPInterface -AddressFamily IPv4 | Sort-Object ifIndex | ForEach-Object { "$($_.InterfaceAlias) $($_.Forwarding)" }'))
    return seen


def _rows(text):
    return [row for row in text.splitlines() if row.startswith(('pass', 'block', 'anchor', 'nat', 'rdr', 'scrub', 'dummynet'))]


def _anchor():
    from proxy_workbench.unblock.connection import elevated_home
    return _rows(whole.output('/sbin/pfctl', '-a', elevated_home.Mac._ANCHOR, '-s', 'rules'))


def restored(before, code):
    seen = {}

    def ready():
        seen.update(now=observe(), left=whole.processes())
        return seen['now'] == before and not seen['left']

    try:
        wait(ready, code, 40, .5)
    except CheckFailed as exc:
        changed = {key: (before.get(key), value) for key, value in seen['now'].items() if before.get(key) != value}
        exc.detail = json.dumps(dict(changed=changed, left=seen['left']), indent=1)
        raise


# ---------------------------------------------------------------- the checks

def online(device, exit_, note):
    """DNS, pages by name and by address over HTTP and HTTPS, and UDP. Every answer comes from the exit."""
    pages, packets = len(exit_.pages), len(exit_.packets)
    address = device.find(SERVICE)
    require(whole.inside(address), 'dns_of_the_device', f'{note}: {address}')
    require(device.page(SERVICE, address) == ANSWER, 'page_by_name', note)
    require(device.page(TARGET, TARGET) == ANSWER, 'page_by_address', note)
    require(device.sealed(SERVICE, exit_.root, address) == ANSWER, 'sealed_page', note)
    word = LABEL.encode() + b' ' + secrets.token_hex(4).encode()
    require(device.ask(TARGET, 4433, word) == b'back:' + word, 'udp_of_the_device', note)
    require(exit_.pages[pages:] == [(SERVICE, 80), (TARGET, 80), (SERVICE, 443)], 'another_way', str(exit_.pages[pages:]))
    require((TARGET, 4433) in exit_.packets[packets:], 'udp_past_the_server', note)
    say(f'{note}: DNS, HTTP, HTTPS and UDP of the second device go through the VPN')


def offline(device, exit_, note, seconds=3):
    """The device gets nothing at all, and the exit hears nothing of it."""
    pages, packets = len(exit_.pages), len(exit_.packets)
    require(device.find(SERVICE, seconds) is None, 'dns_although_closed', note)
    require(device.ask(TARGET, 4433, LABEL.encode(), seconds) is None, 'udp_although_closed', note)
    require(device.page(TARGET, TARGET, seconds) is None, 'page_although_closed', note)
    require((len(exit_.pages), len(exit_.packets)) == (pages, packets), 'exit_heard_it', note)
    say(f'{note}: nothing')


def ask(found, op, **fields):
    from proxy_workbench.unblock.nodes.model import UnblockError
    try:
        return found._device.request(op, **fields)
    except UnblockError as exc:
        raise CheckFailed('request_refused', f'{op}: {exc.code} {exc.detail}') from None


def open_home(found, *devices):
    answer = ask(found, 'home.open', host=second.OWN, devices=list(devices or (second.NAMED,)))
    require(answer.get('open') is True, 'not_open', str(answer))


def refused(found, code, **fields):
    from proxy_workbench.unblock.nodes.model import UnblockError
    try:
        answer = found._device.request('home.open', **fields)
    except UnblockError as exc:
        require(exc.code == code, 'wrong_refusal', f'{fields}: {exc.code}')
    else:
        raise CheckFailed('not_refused', f'{fields}: {answer}')


@contextmanager
def unprotected():
    """What somebody gets who only lets the system pass packets on. The control for the watcher."""
    if sys.platform == 'darwin':
        whole.output('/usr/sbin/sysctl', '-w', 'net.inet.ip.forwarding=1')
    else:
        from proxy_workbench.unblock.connection import elevated_home_windows as system
        own = system.number('pwbhome0')
        system.forward(own, True)
    try:
        yield
    finally:
        if sys.platform == 'darwin':
            whole.output('/usr/sbin/sysctl', '-w', 'net.inet.ip.forwarding=0')
        else:
            system.forward(own, False)


def check_watcher(named):
    with Watcher() as watcher, unprotected():
        for number in range(5):
            named.shout(TARGET, 4433, LABEL.encode() + b' control')
            time.sleep(.2)
        rows = watcher.seen()
    require(rows, 'watcher_is_blind', watcher.note)
    say(f'without the protection {len(rows)} packets leave past the VPN, and the watcher sees them')


@contextmanager
def noise(device, after):
    """Packets without a pause from before the step until some seconds after it: the shortest hole would let one out."""
    over = threading.Event()

    def talk():
        while not over.wait(.02):
            device.shout(TARGET, 4433, LABEL.encode() + b' noise')
            device.shout(TARGET, 53, LABEL.encode() + b' noise', 50001)

    thread = threading.Thread(target=talk, daemon=True)
    thread.start()
    time.sleep(.5)
    try:
        yield
        time.sleep(after)
    finally:
        over.set()
        thread.join()


def check_everything(data, rows, exit_, named, other, before, kill_switch):
    note = 'kill switch' if kill_switch else 'ordinary'
    with Watcher() as watcher, whole.session(data, kill_switch=kill_switch) as found:
        whole.begin(found, rows)
        offline(named, exit_, f'{note}, before the gateway', 2)
        for code, fields in (('invalid_device', dict(host=second.OWN, devices=[second.OWN])),
                             ('invalid_device', dict(host=second.OWN, devices=['192.168.212.20'])),
                             ('invalid_device', dict(host=second.OWN, devices=[])),
                             ('invalid_device', dict(host=second.OWN, devices=['192.168.211.20 } pass all'])),
                             ('not_a_home_address', dict(host='192.168.250.1', devices=[second.NAMED])),
                             ('not_a_home_address', dict(host='198.18.0.1', devices=['198.18.0.9']))):
            refused(found, code, **fields)
        open_home(found)
        online(named, exit_, note)
        offline(other, exit_, f'{note}, a device that nobody has named', 2)
        whole.reaches_outside()
        require((whole.PUBLIC[0], 80) in exit_.others, 'computer_past_the_vpn', str(exit_.others))
        say('the computer itself is still behind the VPN')

        with noise(named, 6):
            whole.kill(whole.core_pid())
            say('the core was killed while the device talks')
        # The application looks every two seconds, and an adapter that is just leaving can still have the old number.
        def back():
            if found.state()['state'] != 'on':
                return False
            try:
                if not ask(found, 'home.look')['known']:
                    open_home(found)
            except CheckFailed:                 # Between two cores nobody can open it.
                return False
            return whole.inside(named.find(SERVICE, 1.5) or '127.0.0.1')

        wait(back, 'never_opened_again', 40, .5)
        online(named, exit_, f'{note}, after a crash of the core')

        ask(found, 'home.close')
        offline(named, exit_, f'{note}, after the end of the gateway', 2)
        require(not _still_passes(), 'forwarding_left')
        open_home(found, second.NAMED, second.OTHER)
        online(other, exit_, f'{note}, two devices')
        with noise(named, 5):
            found.stop()
        left = watcher.seen()
    require(not left, 'packets_past_the_vpn', '\n'.join(left[:20]))
    restored(before, 'not_restored_after_stop')
    say(f'{note}: no packet of the device left past the VPN, and every setting is back')


def _still_passes():
    if sys.platform == 'darwin':
        return whole.output('/usr/sbin/sysctl', '-n', 'net.inet.ip.forwarding').strip() != '0'
    from proxy_workbench.unblock.connection import elevated_home_windows as system
    return system.forwards(system.number('pwbhome0'))


def check_killed(data, rows, exit_, named, before, who):
    """The application or the administrator's process is gone in one moment, without any chance to clean up."""
    with Watcher() as watcher:
        child = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--application', json.dumps(dict(
            data=str(data), port=exit_.port, password=exit_.password))], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            require(child.stdout.readline().strip() == b'open', 'application_did_not_open')
            online(named, exit_, f'before the {who} is killed')
            with noise(named, 8):
                if who == 'application':
                    child.kill()
                else:
                    for row in whole.processes():
                        if 'elevated_host' in row:
                            with suppress(OSError):
                                whole.kill(int(row.split()[0]))
                            if sys.platform == 'darwin':
                                break               # The first process. The second one has to put everything back.
            left = watcher.seen()
        finally:
            child.kill()
            child.wait(10)
            child.stdout.close()
            child.stdin.close()
    require(not left, 'packets_after_a_kill', '\n'.join(left[:20]))
    say(f'the {who} was killed: no packet of the device left past the VPN')
    if sys.platform == 'win32' and who != 'application':
        from proxy_workbench.unblock.connection import elevated_home_windows as system
        require(system.is_shut(), 'hole_after_a_kill')
        offline(named, exit_, 'Windows after the kill', 2)
        with whole.session(data, kill_switch=False) as found:       # The next start puts back what the killed one left.
            whole.begin(found, rows)
            require(not system.is_shut() and not _still_passes(), 'next_start_did_not_repair')
    restored(before, f'not_restored_after_the_killed_{who}')
    say('every setting is back')


def application(text):
    """The product in a process of its own, which can be killed."""
    from proxy_workbench.unblock.connection import runtime
    given = json.loads(text)
    found = runtime.Session(Path(given['data']), kill_switch=False)
    found.start(nodes(given['port'], given['password']), whole.options())
    open_home(found)
    print('open', flush=True)
    sys.stdin.read()
    return 0


def nodes(port, password):
    from proxy_workbench.unblock.nodes.model import Node
    return [Node.build(dict(type='socks5', server='127.0.0.1', port=port, username='tester', password=password,
                            udp=True), 'own')]


# -- the card itself

class Card:
    """The real service with its real list of servers, asked as the page asks it. Two things are told to it: which of the
    networks of this machine is the home, and that the test address for a server is the one of our exit."""

    def __init__(self, stack, data, exit_):
        from dataclasses import replace
        from unittest import mock
        from proxy_workbench.gateway import lan
        from proxy_workbench.unblock.service import connection
        from proxy_workbench.unblock.service.service import Service
        from proxy_workbench.vpn.home import manager
        choose = connection.Connection.options
        stack.enter_context(mock.patch.object(connection.Connection, 'options', lambda *args, **more: replace(
            choose(*args, **more), test_url=whole.TEST_URL, bypass_addresses=('198.51.100.77',))))
        stack.enter_context(mock.patch.object(
            manager, 'homes', lambda: [(second.OWN, card)] if (card := lan.interfaces().get(second.OWN)) else []))
        stack.enter_context(mock.patch.object(manager.handoff_page, 'network_state', lambda *_: dict(kind='unknown', reasons=[])))
        self.service = Service(data)
        stack.callback(self.service.close)
        self.ask('add', text=f'socks5://tester:{exit_.password}@{exit_.server_address[0]}:{exit_.port}?udp=1#own')

    def ask(self, action, **fields):
        reply = self.service.act(dict(fields, action=action))
        require(reply.get('ok'), 'service_refused', f'{action}: {reply}')
        if 'job' in reply:
            wait(lambda: self.service.jobs.get(reply['job']).state != 'running', 'job_never_ended', 90, .2)
            row = self.service.jobs.get(reply['job']).public()
            require(row['state'] == 'done', 'job_failed', str(row))
            return row['result'] or {}
        return reply

    def until(self, check, code, seconds=60):
        def ready():
            self.seen = self.ask('home_gateway.status')
            return check(self.seen)
        try:
            wait(ready, code, seconds, .5)
        except CheckFailed as exc:
            exc.detail = f'{self.seen}\n{self.service.state().get("session")}'
            raise

    def connect(self, **more):
        self.ask('start', device=True, system_proxy=False, auto=False, **more)
        self.until(lambda seen: seen['captured'] and self.service.connection.steady(), 'service_not_connected')


def check_card(data, authority, named, other, before):
    # A server on 127.0.0.1 would be a helper program for the service, so this one has the address of the real card.
    exit_ = Exit(authority, address=whole.source(TARGET))
    with Watcher() as watcher, ExitStack() as stack:
        stack.callback(exit_.shutdown)
        card = Card(stack, data, exit_)
        wish = dict(devices=[second.NAMED], mode='everything')
        require(card.ask('home_gateway.start', **wish)['issues'] == [dict(code='vpn_needed')], 'started_without_a_vpn')
        card.connect()
        say('the service is connected')
        found = [row['address'] for row in card.ask('home_gateway.discover')['devices']]
        say(f'found at home: {found}')
        require(second.NAMED in found or sys.platform == 'win32', 'neighbour_not_found')     # A cable of Wintun has no neighbours.
        reply = card.ask('home_gateway.start', **wish)
        require(reply['started'], 'card_did_not_start', str(reply))
        row, = card.ask('home_gateway.status')['devices']
        require((row['address'], row['mask'], row['gateway']) == (second.NAMED, '255.255.255.0', second.OWN)
                and row['seen'] is None, 'wrong_numbers', str(row))
        online(second.Device(named._all, row['address'], row['dns']), exit_, 'the card, with the numbers that it shows')
        card.until(lambda seen: seen['devices'][0]['seen'] is not None, 'never_seen', 30)
        offline(other, exit_, 'the card, a device that nobody has chosen', 2)
        card.ask('stop')
        card.until(lambda seen: seen['reason'] == 'vpn_needed', 'says_nothing_about_the_vpn')
        offline(named, exit_, 'the card without the VPN', 2)
        card.connect()
        card.until(lambda seen: seen['open'], 'did_not_come_back')
        online(named, exit_, 'the card, after the VPN has come back')
        card.ask('save_options', hide_address=True)
        card.until(lambda seen: seen['reason'] == 'protected', 'protection_does_not_win')
        offline(named, exit_, 'the card with a hidden address', 2)
        card.ask('save_options', hide_address=False)
        card.until(lambda seen: seen['open'], 'did_not_come_back_after_the_protection')
        card.ask('home_gateway.stop')
        offline(named, exit_, 'the card after "Put everything back"', 2)
        require(not _still_passes(), 'forwarding_left')
        left = watcher.seen()
    require(not left, 'packets_past_the_card', '\n'.join(left[:20]))
    restored(before, 'not_restored_after_the_card')
    say('the card: every state is told, no packet left past the VPN, and every setting is back')


# -- pages only, without any rights

def check_pages(authority, neighbours, before):
    """`vpn.home.desktop` as an ordinary program: ports 53, 80 and 443 for one device, and nobody else.

    The exit takes the place of the fixed port of an own server, which is a local door without a password too.
    """
    exit_ = Exit(authority, everybody=True)
    command = [sys.executable, '-B', str(Path(__file__).resolve()), '--pages', str(exit_.port)]
    user = os.environ.get('SUDO_USER')
    if sys.platform == 'darwin':
        require(user and user != 'root', 'ordinary_user_required')
        command = ['/usr/bin/sudo', '-u', user, '-E', *command]
    if sys.platform == 'win32':                 # The image has a web server, and a person is asked to close such a program.
        from proxy_workbench.vpn.home import discovery
        taken = discovery.check_ports_free(second.OWN)
        say(f'ports of other programs: {taken}')
        require(not taken['needs_rights'], 'wrong_reason', str(taken))
        whole.powershell('Stop-Service -Name W3SVC, WAS, W3LOGSVC, IISADMIN -Force -ErrorAction SilentlyContinue; '
                         'net stop http /y 2>&1 | Out-Null')
        say(f'after they have ended: {discovery.check_ports_free(second.OWN)}')
        before.update(observe())
    with Watcher() as watcher:
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            require(child.stdout.readline().strip() == b'open', 'pages_did_not_open')
            named = second.Device(neighbours, second.NAMED, second.OWN)
            other = second.Device(neighbours, second.OTHER, second.OWN)
            if sys.platform == 'win32' and named.find(SERVICE, 3) is None:
                say('the firewall of Windows keeps the device out until a person allows incoming connections')
                # Where nobody sees the question, Windows 11 writes a refusal down by itself. A yes takes its place.
                program = Path(sys.executable).resolve()
                whole.powershell(f"Get-NetFirewallApplicationFilter -Program '{program}' -ErrorAction SilentlyContinue | "
                                 "Get-NetFirewallRule | Where-Object Action -eq Block | Remove-NetFirewallRule; "
                                 f"New-NetFirewallRule -DisplayName '{LABEL}' -Direction Inbound -Action Allow "
                                 f"-Program '{program}' | Out-Null")
                wait(lambda: named.find(SERVICE, 3), 'not_let_in_after_a_yes', 60)
            require(named.find(SERVICE) == second.OWN, 'pages_dns')
            require(named.page(SERVICE, second.OWN) == ANSWER, 'pages_http')
            require(named.find(SERVICE) == second.OWN, 'pages_dns')
            require(named.sealed(SERVICE, exit_.root, second.OWN) == ANSWER, 'pages_https')
            require(named.ask(TARGET, 4433, LABEL.encode(), 2) is None, 'pages_pass_udp')
            require(other.find(SERVICE, 2) is None and other.page(SERVICE, second.OWN, 2) is None, 'pages_for_everybody')
            left = watcher.seen()
        finally:
            child.kill()
            child.wait(10)
            child.stdout.close()
            child.stdin.close()
            exit_.shutdown()
            if sys.platform == 'win32':
                whole.powershell(f"Remove-NetFirewallRule -DisplayName '{LABEL}' -ErrorAction SilentlyContinue")
    require(exit_.pages == [(SERVICE, 80), (SERVICE, 443)], 'pages_another_way', str(exit_.pages))
    require(not left, 'packets_past_the_pages', '\n'.join(left[:20]))
    restored(before, 'not_restored_after_pages')
    say('pages only, without rights: DNS, HTTP and HTTPS of the named device, nothing else and nobody else')


def pages(port):
    from proxy_workbench.vpn.home import desktop

    async def work():
        gateway = desktop.Gateway(desktop.Home(second.OWN, (second.NAMED,), port))
        await gateway.open()
        print('open', flush=True)
        await asyncio.to_thread(sys.stdin.read)
        await gateway.close()

    asyncio.run(work())
    return 0


# ---------------------------------------------------------------- all of it

def wintun(binary, work):
    """The signed library inside the pinned core, by the digests that `native/windows-tun` has for it."""
    sys.path[:0] = [str(ROOT / 'native' / 'windows-tun'), str(ROOT / 'packaging')]
    import preflight
    raw = Path(binary).read_bytes()
    for start, size, digest in preflight._WINTUN.values():
        if hashlib.sha256(raw[start:start + size]).hexdigest() == digest:
            place = Path(work) / 'wintun.dll'
            place.write_bytes(raw[start:start + size])
            return place
    raise CheckFailed('wintun_not_found')


def run(only=None):
    from proxy_workbench.unblock.connection import elevated, elevated_home
    faulthandler.dump_traceback_later(200, repeat=True)
    require(elevated.administrator(), 'administrator_required')
    require(elevated_home.supported(), 'unsupported_platform')
    with tempfile.TemporaryDirectory(prefix='pwb-home-check-', ignore_cleanup_errors=True) as work, ExitStack() as stack:
        data, (binary, _, version) = split_tun.prepare_core(work, None)
        authority = split_tun.Authority(work, (SERVICE,))
        stack.enter_context(whole.limited(LIMIT))
        exit_ = Exit(authority)
        stack.callback(exit_.shutdown)
        cable = second.cable(wintun(binary, work) if sys.platform == 'win32' else None)
        neighbours = second.Neighbours(cable)
        stack.callback(neighbours.close)
        before = observe()
        require(before['forwarding'].count('1' if sys.platform == 'darwin' else 'pwbhome0 Enabled') == 0, 'already_passing')
        named, other = (second.Device(neighbours, address) for address in (second.NAMED, second.OTHER))
        rows = nodes(exit_.port, exit_.password)
        check_watcher(named)
        restored(before, 'control_left_something')
        if only in (None, 'everything'):
            check_everything(data, rows, exit_, named, other, before, False)
            check_everything(data, rows, exit_, named, other, before, True)
            check_killed(data, rows, exit_, named, before, 'application')
            check_killed(data, rows, exit_, named, before, 'administrator')
        if only in (None, 'card'):
            check_card(data, authority, named, other, before)
        if only in (None, 'pages'):
            check_pages(authority, neighbours, before)
    return dict(ok=True, platform=elevated.PLATFORM, version=version, second_device=type(cable).__name__, restored=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--only', choices=('everything', 'card', 'pages'), help='one part instead of all three')
    parser.add_argument('--application', help=argparse.SUPPRESS)
    parser.add_argument('--pages', type=int, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.application or args.pages:
        try:
            disposable(PLATFORMS)
        except CheckFailed:
            return 2
        return application(args.application) if args.application else pages(args.pages)

    def action():
        disposable(PLATFORMS)
        return run(args.only)

    return split_tun.finish('A second device through this computer', action)


if __name__ == '__main__':
    raise SystemExit(main())
