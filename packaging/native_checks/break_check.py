"""The whole application, real faults: a break that is tried out, programs past the VPN and the self-check.

    sudo -E python packaging/native_checks/break_check.py       # Linux and macOS, on a disposable GitHub machine
    python packaging/native_checks/break_check.py               # Windows, already elevated

The service of the application runs with its pinned core and, for the whole computer, with its administrator's process. A
second core on the address of this machine is the VPN server. Behind it nobody has a real internet, so whatever gets an
answer from outside went past the VPN.

A break: with the whole computer and its lock nothing may go out, without them the check has to find the leak. Something else
counts at the same time: the packets on the real network card. Then the application is killed in the middle of a break, and
the machine has to be as before. Two programs talk, one through the VPN and one past it: only the second one may be named.
At last one fault after the other is made on this computer, and each time the self-check has to name that one.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager, suppress
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
for folder in (str(ROOT), str(Path(__file__).resolve().parent)):
    if folder not in sys.path:
        sys.path.insert(0, folder)

import device_vpn                                                   # noqa: E402
import split_tun                                                    # noqa: E402
from device_vpn import observe, output, powershell, processes, restored, say, source     # noqa: E402
from split_tun import CheckFailed, disposable, require, wait        # noqa: E402

PLATFORMS = ('darwin', 'linux', 'win32')
TEST = 'http://probe.example.com/generate_204'
SLOW = 'slow.example.com'
LIMIT = 900


# ---------------------------------------------------------------- the server side

class World(split_tun.Service):
    """What is behind the VPN server: it lets every connection come and answers itself. It dials nothing."""

    def __init__(self):
        super().__init__(None)
        self.targets = []

    def serve(self, sock):
        first, *_ = split_tun._head(sock)
        method, target, _ = first.split(' ')
        self.targets.append(target)
        sock.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
        if method != 'CONNECT' or not target.endswith(':80'):
            return
        head = split_tun._head(sock)
        if '/generate_204' in head[0]:
            return sock.sendall(b'HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        sock.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\n')
        for _ in range(900 if target.startswith(SLOW) else 1):
            sock.sendall(b'from the other side of the VPN\n')
            time.sleep(.1)


class Server(device_vpn.Server):
    """The pinned core as a VPN server on the address of this machine, as a server at home would stand there."""

    def __init__(self, binary, world, work, address):
        self._binary, self._home, self._child = str(binary), Path(work) / 'server', None
        self._home.mkdir()
        self.address, self.password = address, secrets.token_hex(16)
        with socket.socket() as probe:
            probe.bind((address, 0))
            self.ports = dict(ss=probe.getsockname()[1])
        self._config = json.dumps({
            'mode': 'rule', 'allow-lan': True, 'ipv6': False, 'log-level': 'warning', 'find-process-mode': 'off', 'geo-auto-update': False,
            'tun': {'enable': False}, 'dns': {'enable': False}, 'profile': {'store-selected': False},
            'listeners': [dict(name='ss', type='shadowsocks', listen=address, port=self.ports['ss'], cipher='aes-256-gcm',
                               password=self.password, udp=False)],
            'proxies': [dict(name='world', type='http', server='127.0.0.1', port=world.port)], 'rules': ['MATCH,world']}).encode()

    def _open(self, port):
        with suppress(OSError), socket.create_connection((self.address, port), 1):
            return True
        return False

    def link(self):
        import base64
        account = base64.urlsafe_b64encode(f'aes-256-gcm:{self.password}'.encode()).decode().rstrip('=')
        return f'ss://{account}@{self.address}:{self.ports["ss"]}#Home'


# ---------------------------------------------------------------- packets on the real card

class Counter:
    """Counts on the real network card what the check asks for: the site by its address, and questions for names."""

    SITES, NAMES = (b'\x01\x01\x01\x01', bytes.fromhex('260647004700') + bytes(8) + b'\x11\x11'), b'\x06github\x02io'
    others = frozenset()                        # Whatever else has left meanwhile, for the log: (protocol, address, port).
    senders = frozenset()                       # And which programs speak to the address of our questions on another port.

    def __enter__(self):
        self.sites = self.names = 0
        self._stop = threading.Event()
        if sys.platform == 'linux':
            self._sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.ntohs(3))
            self._sock.settimeout(.2)
            self._work = self._linux
        elif sys.platform == 'darwin':
            card = re.search(r'interface: (\S+)', output('/sbin/route', '-n', 'get', 'default'))[1]
            self._tool = subprocess.Popen(['/usr/sbin/tcpdump', '-n', '-l', '--immediate-mode', '-i', card, '-s', '0',
                                           'host 1.1.1.1 or host 2606:4700:4700::1111 or port 53'],
                                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self._work = self._mac
        else:
            self._file = Path(tempfile.mkdtemp()) / 'packets.etl'
            for words in (('stop',), ('filter', 'remove'), ('filter', 'add', 'site', '-i', '1.1.1.1'), ('filter', 'add', 'names', '-p', '53')):
                output('pktmon', *words)
            self._told = output('pktmon', 'start', '--capture', '--pkt-size', '0', '--file-name', str(self._file))
            time.sleep(1)
            return self
        self._thread = threading.Thread(target=self._work, daemon=True)
        self._thread.start()
        if sys.platform == 'linux':
            threading.Thread(target=self._who, daemon=True).start()
        time.sleep(1.5)
        return self

    def __init__(self, address):
        self._address = address

    def _who(self):
        while not self._stop.is_set():
            for row in output('ss', '-tnpH', 'dst', '1.1.1.1').splitlines():
                self.senders |= {(port, name) for port in re.findall(r' 1\.1\.1\.1:(\d+) ', row) for name in re.findall(r'\(\("([^"]+)"', row)}
            time.sleep(.2)

    def _linux(self):
        while not self._stop.is_set():
            with suppress(TimeoutError):
                data, (link, _, kind, *_) = self._sock.recvfrom(65535)
                if kind == 4 and link not in ('lo', 'pwbopen0', '') and len(data) > 44:     # 4 is outgoing.
                    four = data[0] >> 4 == 4
                    start, proto, to = ((data[0] & 15) * 4, data[9], data[16:20]) if four else (40, data[6], data[24:40])
                    port = int.from_bytes(data[start + 2:start + 4], 'big')
                    if proto == 6 and port == 80 and to in self.SITES:
                        self.sites += 1
                    elif proto == 17 and port == 53 and self.NAMES in data.lower():
                        self.names += 1
                    elif (known := ipaddress.ip_address(to)).is_global:
                        self.others |= {(proto, str(known), port)}

    def _mac(self):
        for row in self._tool.stdout:
            text = row.decode('utf-8', 'replace').lower()
            self.sites += '> 1.1.1.1.80' in text or '> 2606:4700:4700::1111.80' in text
            self.names += '.github.io' in text and '?' in text

    def __exit__(self, *_):
        time.sleep(1)
        self._stop.set()
        if sys.platform == 'win32':
            self._told += output('pktmon', 'stop', seconds=60)
            text = self._file.with_suffix('.txt')
            self._told += output('pktmon', 'etl2txt', str(self._file), '--out', str(text), '--verbose', '3', seconds=60)
            # It sees every card, the one of the VPN too. Only packets with the address of the real one have left.
            raw = text.read_bytes() if text.exists() else b''
            rows = raw.decode('utf-16' if raw[:2] == b'\xff\xfe' else 'utf-8', 'replace').lower().splitlines()
            require(rows, 'packets_were_not_read', self._told[-3000:])
            seen = [(rows[index - 1], row) for index, row in enumerate(rows) if re.search(r'\b' + re.escape(self._address) + r'\.\d+ > ', row)]
            left = [row for about, row in seen if 'drop' not in about + row]
            self.sites = sum('> 1.1.1.1.80:' in row for row in left)
            self.names = sum('.github.io' in row for row in left)
            say(f'{len(rows)} lines, {len(seen)} with {self._address}, {len(left)} not dropped')
            for about, row in [pair for pair in seen if '.github.io' in pair[1] or '> 1.1.1.1.80:' in pair[1]][:8]:
                say(f'  {about.strip()[:260]} || {row.strip()[:200]}')
            output('pktmon', 'filter', 'remove')
            return
        if sys.platform == 'darwin':
            self._tool.kill()
            self._tool.wait(5)
        self._thread.join(3)


# ---------------------------------------------------------------- the application

@contextmanager
def application(data):
    from proxy_workbench.unblock.service.service import Service
    found = Service(Path(data), extra=dict(test_url=TEST)).open()
    try:
        yield found
    finally:
        found.close()


def act(found, action, **fields):
    reply = found.act(dict(action=action, **fields))
    require(reply.get('ok'), f'refused_{action}', str(reply))
    return reply


def connect(found, **options):
    act(found, 'start', system_proxy=False, **options)

    def ready():
        session = act(found, 'state')['session']
        return session['phase'] == 'connected' and session
    try:
        session = wait(ready, 'never_connected', 60, .3)
    except CheckFailed as exc:
        state = act(found, 'state')
        exc.detail = json.dumps(dict(session=state['session'], events=state['events'][-10:], core=found.connection.session
                                     and found.connection.session.state()['events'][-15:]), default=str)
        raise
    require(session['device'] == bool(options.get('device')), 'wrong_reach', str(session))
    return session


def disconnect(found, before):
    act(found, 'stop')
    wait(lambda: act(found, 'state')['session']['phase'] == 'stopped', 'never_stopped', 40, .3)
    restored(before, 'not_restored_after_stop')


def through(port):
    """Whether a program that uses the connection gets something from behind the server."""
    with suppress(OSError), socket.create_connection(('127.0.0.1', port), 5) as sock:
        sock.sendall(b'GET http://www.example.com/ HTTP/1.1\r\nHost: www.example.com\r\nConnection: close\r\n\r\n')
        data = b''
        while part := sock.recv(4096):
            data += part
        return b'other side of the VPN' in data
    return False


def check_break(found, before, world):
    """Three ways to be connected, and what the break says about each. Returns what was counted."""
    told = {}
    for name, options, status, fixes, leaks in (
            ('locked', dict(device=True), 'closed', [], False),
            ('whole', dict(device=True, kill_switch=False), 'later', ['kill_switch'], False),
            ('browser', dict(device=False, kill_switch=False), 'leaked', ['device', 'kill_switch'], True)):
        say(f'break: {name}')
        session = connect(found, **options)
        require(through(session['port']), 'no_way_through_the_server', name)
        nodes, began = found.connection.session.live(), time.monotonic()
        reached = len(world.targets)
        with Counter(before['source4']) as counter:
            result = act(found, 'check.break', confirm=True)
        say(f'{result} sites={counter.sites} names={counter.names} others={sorted(counter.others)} senders={sorted(counter.senders)} in {time.monotonic() - began:.1f} s')
        told[name] = dict(status=result['status'], channels=result['channels'], fixes=result['fixes'], sites=counter.sites, names=counter.names,
                          restored=result['restored'])
        require((result['status'], result['fixes']) == (status, fixes), f'wrong_answer_{name}', json.dumps(told[name]))
        require(result['restored'] and through(session['port']), 'connection_not_back', name)
        require(found.connection.session.live() == nodes, 'servers_changed')
        require(8 <= result['seconds'] <= 20, 'wrong_time', str(result['seconds']))
        require(bool(counter.sites) == leaks and (leaks or not counter.names), f'the_card_says_otherwise_{name}', json.dumps(told[name]))
        require('1.1.1.1:80' not in world.targets[reached:], 'the_question_went_through_the_server')
        disconnect(found, before)
    return told


def check_crash(data, before):
    """The application is killed while the way to the server is broken."""
    child = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--application', str(data)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE)
    try:
        line = child.stdout.readline().decode().strip()
        require(line == 'broken', 'no_break_to_kill', line)
        require(processes(), 'nothing_runs')
    finally:
        child.kill()
        child.wait(10)
        child.stdout.close()
    restored(before, 'not_restored_after_a_crash')
    require(device_vpn.reaches_outside(), 'network_lost_after_a_crash')
    say('killed in the middle of a break, everything is back')
    return True


def doomed(data):
    """The application of `check_crash`. It is never closed."""
    from proxy_workbench.unblock.service.checkup import breaking
    from proxy_workbench.unblock.service.service import Service
    found = Service(Path(data), extra=dict(test_url=TEST)).open()
    connect(found, device=True)
    hole = breaking.Hole(found.connection.session, 60).start()
    print('broken' if hole.open else 'whole', flush=True)
    time.sleep(120)


@contextmanager
def talking(argv):
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        require(child.poll() is None, 'program_has_ended', str(argv))
        yield child
    finally:
        child.kill()
        child.wait(10)


def named(found):
    rows = act(found, 'outside.check')
    return rows, {re.sub(r'[\d.]+$', '', row['name'].lower()): row for row in rows['programs']}


def check_programs(found, before):
    """curl asks through the VPN, Python goes past it, and only Python may be named."""
    curl = shutil.which('curl')
    direct = ('import socket,time;socks=[socket.create_connection(("1.1.1.1",443),10)];print("on",flush=True);time.sleep(300)')
    session = connect(found, device=False)
    with talking([curl, '-s', '-N', '-x', f'http://127.0.0.1:{session["port"]}', f'http://{SLOW}/']), \
            talking([sys.executable, '-I', '-S', '-c', direct]) as other:
        rows, names = named(found)
        say(f'past the VPN: {sorted(names)}')
        require('python' in names and 'curl' not in names, 'wrong_programs', str(sorted(names)))
        path = names['python']['path']
        require('1.1.1.1' not in json.dumps(rows), 'addresses_are_told')
        everybody = sorted(names)
    require(other.returncode is not None, 'program_still_runs')
    disconnect(found, before)
    session = connect(found, device=True)
    slow = ('import socket,time;s=socket.create_connection(("' + SLOW + '",80),10);'
            's.sendall(b"GET / HTTP/1.1\\r\\nHost: ' + SLOW + '\\r\\n\\r\\n");\nwhile s.recv(99): pass')
    with talking([curl, '-s', '-N', f'http://{SLOW}/']), talking([sys.executable, '-I', '-S', '-c', slow]):
        _, names = named(found)
        say(f'past the VPN of the whole computer: {sorted(names)}')
        require(not {'python', 'curl'} & names.keys(), 'named_although_inside', str(sorted(names)))
    from proxy_workbench.unblock.service.rules import told_apart
    rule = None
    if told_apart():
        act(found, 'save_options', direct_apps=[path])
        time.sleep(3)
        with talking([curl, '-s', '-N', f'http://{SLOW}/']), talking([sys.executable, '-I', '-S', '-c', direct]):
            _, names = named(found)
            say(f'with a rule: { {name: row["rule"] for name, row in names.items()} }')
            require('curl' not in names and 'core' not in names and names.get('python', {}).get('rule') == 'remove', 'rule_not_seen', str(names))
            rule = 'remove'
        act(found, 'save_options', direct_apps=[])
    disconnect(found, before)
    return dict(browser=everybody, whole=[], rule=rule)


# ---------------------------------------------------------------- one fault after the other

@contextmanager
def another_time(days):
    """The clock of the machine is wrong for a moment. The time that has passed meanwhile is added again."""
    began, real = time.monotonic(), time.time()

    def put(moment):
        text = time.gmtime(moment)
        if sys.platform == 'win32':
            powershell(f"Set-Date -Date ([DateTimeOffset]::FromUnixTimeSeconds({int(moment)}).LocalDateTime) | Out-Null")
        elif sys.platform == 'darwin':
            output('/bin/date', '-u', time.strftime('%m%d%H%M%Y.%S', text))
        else:
            output('timedatectl', 'set-ntp', 'false')
            output('date', '-u', '-s', '@' + str(int(moment)))
    put(real + days * 86400)
    try:
        require(abs(time.time() - real - days * 86400) < 120, 'clock_not_changed')
        yield
    finally:
        put(real + time.monotonic() - began)
        if sys.platform == 'linux':
            output('timedatectl', 'set-ntp', 'true')


@contextmanager
def no_way_out():
    """The way out of this machine is taken away for some seconds, as if the cable was pulled."""
    if sys.platform == 'linux':
        ways = [(family, row) for family in ('-4', '-6') for row in output('ip', family, 'route', 'show', 'default').splitlines() if row]
        for family, row in ways:
            output('ip', family, 'route', 'del', *row.split())
    elif sys.platform == 'darwin':
        ways = [('', re.search(r'gateway: (\S+)', output('/sbin/route', '-n', 'get', 'default'))[1])]
        output('/sbin/route', '-n', 'delete', 'default')
        six = re.search(r'gateway: (\S+)', output('/sbin/route', '-n', 'get', '-inet6', 'default'))
        if six:
            ways.append(('-inet6', six[1]))
            output('/sbin/route', '-n', 'delete', '-inet6', 'default')
    else:
        ways = re.findall(r'(?m)^\s+0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+(?:\.\d+){3})\s', output('route', 'print', '-4', '0.0.0.0'))[:1]
        # Somebody else gives it back as well, if this process cannot any more.
        back = f'route add 0.0.0.0 mask 0.0.0.0 {ways[0]} & ipconfig /renew' if ways else 'ipconfig /renew'
        subprocess.Popen(f'cmd /c "ping -n 40 127.0.0.1 >nul & {back}"', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS)
        say(output('route', 'delete', '0.0.0.0', 'mask', '0.0.0.0').strip())
    try:
        require(ways and source('1.1.1.1') is None, 'way_out_is_still_there', str(source('1.1.1.1')))
        yield
    finally:
        for way in ways:
            if sys.platform == 'linux':
                output('ip', way[0], 'route', 'add', *way[1].split())
            elif sys.platform == 'darwin':
                output('/sbin/route', '-n', 'add', *filter(None, [way[0]]), 'default', way[1])
            else:
                say(output('route', 'add', '0.0.0.0', 'mask', '0.0.0.0', way).strip())
                if not device_vpn.reaches_outside():
                    output('ipconfig', '/renew', seconds=60)
        wait(lambda: device_vpn.reaches_outside(), 'way_out_not_back', 60, 1)


@contextmanager
def small_disk(work):
    """A disk of its own with a few megabytes."""
    if sys.platform == 'linux':
        place = Path(work) / 'small'
        place.mkdir()
        output('mount', '-t', 'tmpfs', '-o', 'size=12m', 'tmpfs', str(place))
        undo = lambda: output('umount', str(place))
    elif sys.platform == 'darwin':
        image = Path(work) / 'small.dmg'
        output('/usr/bin/hdiutil', 'create', '-size', '16m', '-fs', 'HFS+', '-volname', 'pwbsmall', str(image), seconds=60)
        output('/usr/bin/hdiutil', 'attach', '-nobrowse', str(image), seconds=60)
        place = Path('/Volumes/pwbsmall')
        undo = lambda: output('/usr/bin/hdiutil', 'detach', '-force', str(place), seconds=60)
    else:
        image, script = Path(work) / 'small.vhd', Path(work) / 'disk.txt'
        script.write_text(f'create vdisk file="{image}" maximum=24 type=fixed\nselect vdisk file="{image}"\nattach vdisk\n'
                          'create partition primary\nformat fs=ntfs quick label=pwbsmall\nassign letter=Q\n')
        say(output('diskpart', '/s', str(script), seconds=90)[-400:])
        place = Path('Q:/')
        undo = lambda: (script.write_text(f'select vdisk file="{image}"\ndetach vdisk\n'), output('diskpart', '/s', str(script), seconds=60))
    try:
        wait(lambda: place.exists() and shutil.disk_usage(place).total < 30 << 20, 'no_small_disk', 20)
        yield place / 'data'
    finally:
        undo()


def first(found, **fields):
    reply = act(found, 'health.check', **fields)
    row = reply['first'] or dict(item=None, code=None, action=None)
    say(f'self-check: {row["item"]} {row["code"]} -> {row["action"]}   ' + ' '.join(f'{item["item"]}={item["code"]}' for item in reply['rows']))
    require(re.fullmatch(r'(?:[ -~]+\n)+', reply['report']) and not re.search(r'\d+\.\d+\.\d+\.\d+|://|[\\/]', reply['report']), 'report_tells_too_much',
            reply['report'])
    return row['item'], row['code'], row['action']


def check_faults(found, data, work, server, before):
    """Each fault is real, and the self-check has to begin with it."""
    from proxy_workbench.delivery import fallback_sources
    told = {}

    def expect(name, *wanted, **fields):
        told[name] = first(found, **fields)
        require(told[name] == wanted, f'wrong_first_{name}', str(told[name]))
    expect('healthy', None, None, None)
    with no_way_out():
        time.sleep(1)
        expect('no_network', 'internet', 'no_network', 'again')
    time.sleep(2)
    with another_time(40):
        expect('wrong_clock', 'clock', 'wrong', 'open_clock')
    say('another VPN')
    with device_vpn.session(data, kill_switch=False) as other:
        from proxy_workbench.unblock.nodes import profile
        other.start([entry.node for entry, _ in found.entries()], profile.Options(tun=True, test_url=TEST))
        expect('another_vpn', 'other_vpn', 'active', 'open_repair')
    restored(before, 'not_restored_after_the_other_vpn')
    act(found, 'save_options', allow_public=True)
    from proxy_workbench.unblock.nodes.model import Node
    found.store.save_public([Node.build(dict(type='ss', server='93.184.216.40', port=443, cipher='aes-256-gcm', password='x'), 'Free', 'public')])
    fallback_sources.record_list_source(found.data, 'https://raw.githubusercontent.com/example/list/main/list.txt', verified='tls',
                                        list_id='example', at=int(time.time()) - 9 * 86400)
    said = fallback_sources.diagnostic_snapshot(found.data)['lists']
    say(f'lists: {said}')
    expect('old_lists', 'lists', 'stale', 'refresh_lists')
    act(found, 'save_options', allow_public=False)
    from proxy_workbench.unblock.service.service import Service
    with small_disk(work) as place:
        full = Service(place, extra=dict(test_url=TEST)).open()
        try:
            act(full, 'add', text=server.link())
            (place / 'ballast').write_bytes(bytes(max(0, shutil.disk_usage(place).free - (3 << 20))))
            told['no_space'] = next((row['level'], row['code'], row['action']) for row in act(full, 'health.check')['rows'] if row['item'] == 'disk_space')
            require(told['no_space'] == ('problem', 'critical', 'open_storage'), 'wrong_answer_no_space', str(told['no_space']))
        finally:
            full.close()
    connect(found, device=False)
    expect('connected', None, None, None)
    server.stop()
    wait(lambda: act(found, 'state')['session']['phase'] != 'connected', 'dead_server_not_noticed', 60, .5)
    expect('dead_server', 'core', 'silent', 'open_keys')
    act(found, 'stop')
    server.start()
    held = Path(data) / 'vpn-core'
    away = held.with_name('vpn-core-away')
    held.rename(away)
    try:
        expect('no_core', 'core', 'missing', 'start_connection')
    finally:
        away.rename(held)
    return told


# ---------------------------------------------------------------- the whole

def rescue(pid, seconds):
    """A process of its own. After the limit it ends the check and takes back what is left."""
    time.sleep(seconds)
    with suppress(OSError):
        device_vpn.kill(pid)
    time.sleep(20)
    for row in processes():
        with suppress(OSError, ValueError):
            device_vpn.kill(int(row.split()[0]))
    return 0


def run(archive):
    from proxy_workbench.unblock.connection import elevated
    require(elevated.administrator(), 'administrator_required')
    with tempfile.TemporaryDirectory(prefix='pwb-break-', ignore_cleanup_errors=True) as work, ExitStack() as stack:
        data, (binary, _, version) = split_tun.prepare_core(work, archive)
        before = observe()
        require(device_vpn.reaches_outside(), 'machine_without_network')
        address = before['source4']
        world = stack.enter_context(World())
        server = Server(binary, world, work, address)
        stack.callback(server.stop)
        server.start()
        flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS) if sys.platform == 'win32' else dict(
            start_new_session=True)
        guard = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), '--rescue', str(os.getpid())], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **flags)
        stack.callback(guard.kill)
        report = dict(ok=True, platform=elevated.PLATFORM, version=version)
        try:
            with application(data) as found:
                act(found, 'add', text=server.link())
                report['breaks'] = check_break(found, before, world)
                report['programs'] = check_programs(found, before)
                report['faults'] = check_faults(found, data, work, server, before)
            report['crash'] = check_crash(data, before)
        except CheckFailed as exc:
            exc.detail += '\nso far: ' + json.dumps(report, default=str) + '\nserver: ' + server.log()
            raise
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--archive', type=Path, help='pinned Mihomo archive instead of the GitHub download')
    parser.add_argument('--rescue', type=int, help=argparse.SUPPRESS)
    parser.add_argument('--application', help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.rescue or args.application:
        try:
            disposable(PLATFORMS)
        except CheckFailed:
            return 2
        return rescue(args.rescue, LIMIT) if args.rescue else doomed(args.application)

    def action():
        disposable(PLATFORMS)
        return run(args.archive)
    return split_tun.finish('A break, programs past the VPN and the self-check', action)


if __name__ == '__main__':
    raise SystemExit(main())
