#!/usr/bin/env python3
"""Calls, video and games through five real servers, on a disposable Linux machine.

A small internet of network namespaces: one with the sites and the STUN servers, one for each VPN server, one for the
person and one for a friend. Each VPN server is the pinned core, and its cable has a speed, a delay and a loss that are
set here. So the numbers of the program can be compared with the truth, and it is the whole program that runs: the
service, the session, the core and the datagrams through it. Nothing leaves the machine.

    sudo GITHUB_ACTIONS=true python3 packaging/native_checks/calls_linux.py --core DATA

Needs root, iproute2, iptables, ethtool and openssl. With `--go TEST_BINARY` the core of the Android app chooses among the same
servers: TEST_BINARY is that of native/android-vpn/engine with the file that `--phone-test` prints. With `--chromium` a
browser talks through the VPN with a browser at the friend. DATA is a folder where
`python -m proxy_workbench.vpn_distribution` installed the core. The check refuses to run outside GitHub Actions.
"""
from __future__ import annotations

import argparse
import base64
from collections import defaultdict
from contextlib import suppress
import http.server
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

LIMIT = 1500
NET, ME, FRIEND = 'pwbcnet', 'pwbcme', 'pwbcfriend'
SITE, MINE, THEIRS = '9.9.9.1', '9.9.9.100', '9.9.9.50'
#: The resolvers that the core asks. All names lead to `SITE`.
RESOLVERS = '1.1.1.1', '8.8.8.8', '9.9.9.9'
PORT, SECRET = 8388, 'only-for-this-check'
#: kbit/s, one way in ms, loss of datagrams in one direction in percent, whether datagrams pass at all, whether
#: somebody from outside may begin. `near` answers first, so everybody gets it who wants nothing special.
SERVERS = dict(
    near=dict(ip='9.9.9.11', rate=1000, delay=2, loss=0, udp=False, opened=True),
    wide=dict(ip='9.9.9.12', rate=30000, delay=20, loss=30, udp=True, opened=True),
    calm=dict(ip='9.9.9.13', rate=8000, delay=15, loss=0, udp=True, opened=True),
    far=dict(ip='9.9.9.14', rate=8000, delay=40, loss=0, udp=True, opened=True),
    shut=dict(ip='9.9.9.15', rate=8000, delay=30, loss=0, udp=True, opened=False),
    # Ten questions see a loss as small as this one only now and then, so it takes no part where the best one is chosen.
    lossy=dict(ip='9.9.9.16', rate=8000, delay=20, loss=5, udp=True, opened=True))
CHOICE = 'near', 'wide', 'calm', 'far', 'shut'
EXPECTED = dict(video='wide', calls='calm', games='calm')


def run(*command, check=True, **options):
    result = subprocess.run(command, capture_output=True, text=True, timeout=120, **options)
    if check and result.returncode:
        raise RuntimeError(f'{" ".join(command)[:200]} failed: {result.stdout[-1500:]}{result.stderr[-1500:]}')
    return result.stdout


def role(space, *args, **options):
    return subprocess.Popen(['ip', 'netns', 'exec', space, sys.executable, str(Path(__file__).resolve()), *args], **options)


def say(text):
    print(f'{time.strftime("%H:%M:%S")} {text}', file=sys.stderr, flush=True)


def require(found, text, *more):
    if not found:
        raise AssertionError(f'{text}: {more}')


# ---------------------------------------------------------------- the small internet

def spaces():
    return NET, ME, FRIEND, *(f'pwbc{name}' for name in SERVERS)


def shape(space, peer, rate, delay):
    """The same in both directions of one cable. A queue of half a second, as in a usual router."""
    limit = str(max(40, int(rate * 1000 / 8 / 1500 * .5)))
    for where, card in ((space, 'eth0'), (NET, peer)):
        run('ip', 'netns', 'exec', where, 'tc', 'qdisc', 'replace', 'dev', card, 'root', 'netem',
            'delay', f'{delay}ms', 'rate', f'{rate}kbit', 'limit', limit)


def network():
    for space in spaces():
        run('ip', 'netns', 'add', space)
        run('ip', '-n', space, 'link', 'set', 'lo', 'up')
        folder = Path('/etc/netns', space)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'resolv.conf').write_text(f'nameserver {SITE}\n')
    run('ip', '-n', NET, 'link', 'add', 'br0', 'type', 'bridge')
    run('ip', '-n', NET, 'link', 'set', 'br0', 'up')
    run('ip', '-n', NET, 'address', 'add', SITE + '/24', 'dev', 'br0')
    for address in (*RESOLVERS, '149.154.167.51'):          # The last one is the address of Telegram that the program asks.
        run('ip', '-n', NET, 'address', 'add', address + '/32', 'dev', 'br0')
    run('ip', 'netns', 'exec', NET, 'sysctl', '-qw', 'net.ipv4.ip_forward=1', 'net.ipv4.conf.all.send_redirects=0',
        'net.ipv4.conf.br0.send_redirects=0')
    for space, address in ((ME, MINE), (FRIEND, THEIRS), *((f'pwbc{name}', row['ip']) for name, row in SERVERS.items())):
        peer = 'v-' + space[4:]
        run('ip', '-n', NET, 'link', 'add', peer, 'type', 'veth', 'peer', 'name', 'eth0', 'netns', space)
        run('ip', '-n', NET, 'link', 'set', peer, 'master', 'br0', 'up')
        run('ip', '-n', space, 'link', 'set', 'eth0', 'up')
        for where, card in ((space, 'eth0'), (NET, peer)):      # Packets as on a real cable, and not 64 KB at once.
            run('ip', 'netns', 'exec', where, 'ethtool', '-K', card, 'tso', 'off', 'gso', 'off', 'gro', 'off')
        # The person is behind a router, as at home. Else the friend would be a neighbour, and those are never asked through a VPN.
        run('ip', '-n', space, 'address', 'add', address + ('/32' if space == ME else '/24'), 'dev', 'eth0')
        if space == ME:
            run('ip', '-n', space, 'route', 'add', SITE, 'dev', 'eth0')
        run('ip', '-n', space, 'route', 'add', 'default', 'via', SITE)
    for name, row in SERVERS.items():
        space = f'pwbc{name}'
        shape(space, 'v-' + space[4:], row['rate'], row['delay'])
        def rule(*words):
            run('ip', 'netns', 'exec', space, 'iptables', '-A', *words)
        # The server itself may always ask for names.
        rule('INPUT', '-p', 'udp', '--sport', '53', '-j', 'ACCEPT')
        rule('OUTPUT', '-p', 'udp', '--dport', '53', '-j', 'ACCEPT')
        if not row['udp']:
            rule('INPUT', '-p', 'udp', '-j', 'DROP')
            rule('OUTPUT', '-p', 'udp', '-j', 'DROP')
        if row['loss']:
            # Only what travels between the person and this server, so the loss of one direction is the number above.
            chance = '-m', 'statistic', '--mode', 'random', '--probability', str(row['loss'] / 100), '-j', 'DROP'
            rule('INPUT', '-p', 'udp', '--dport', str(PORT), *chance)
            # Not where it is sent: a program is told of that, and the core would end the whole talk.
            run('ip', 'netns', 'exec', ME, 'iptables', '-A', 'INPUT', '-p', 'udp', '-s', row['ip'], '--sport', str(PORT), *chance)
        if not row['opened']:
            # As behind a strict firewall: whoever was not asked first gets nothing in, and no way leads back to itself.
            rule('INPUT', '-i', 'lo', '-p', 'udp', '-j', 'DROP')
            rule('INPUT', '-p', 'udp', '!', '--dport', str(PORT), '-m', 'conntrack', '--ctstate', 'NEW', '-j', 'DROP')


def names():
    """Every name that the program may ask in this check."""
    from proxy_workbench.proxies.checks import ai_services
    from proxy_workbench.unblock.diagnosis.blocked_sites import SITES, SPARE
    from proxy_workbench.unblock.service.one_site.fit_more import CALL_APPS
    found = {*SITES, *SPARE, 'speed.cloudflare.com', 'cachefly.cachefly.net', 'www.cloudflare.com', 'www.gstatic.com',
             *(host for spec in CALL_APPS for host, *_ in spec.signal_targets)}
    for site in ai_services.expand('ai'):
        found.update(ai_services.hosts(site))
    return sorted(name for name in found if not name[-1].isdigit())


def certificates(folder):
    """An authority that this machine trusts for the time of the check, and one certificate for all names."""
    authority, key = folder / 'ca.pem', folder / 'key.pem'
    run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-days', '2', '-subj', '/CN=pwb calls check',
        '-keyout', str(folder / 'ca.key'), '-out', str(authority), '-addext', 'basicConstraints=critical,CA:TRUE',
        '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
    run('openssl', 'req', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-subj', '/CN=site', '-keyout', str(key), '-out', str(folder / 'site.csr'))
    known = [*(f'DNS:{name}' for name in names()), *(f'IP:{address}' for address in (SITE, *RESOLVERS))]
    # Newer versions of Python accept nothing less than that.
    (folder / 'more').write_text('subjectAltName=' + ','.join(known) + '\nbasicConstraints=critical,CA:FALSE\nsubjectKeyIdentifier=hash\n'
                                 'authorityKeyIdentifier=keyid\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n')
    run('openssl', 'x509', '-req', '-in', str(folder / 'site.csr'), '-CA', str(authority), '-CAkey', str(folder / 'ca.key'),
        '-CAcreateserial', '-days', '2', '-extfile', str(folder / 'more'), '-out', str(folder / 'site.pem'))
    shutil.copy(authority, '/usr/local/share/ca-certificates/pwb-calls-check.crt')
    run('update-ca-certificates')
    import certifi                          # The program believes the known authorities alone when it looks for a forger.
    with open(certifi.where(), 'a') as known:
        known.write('\n' + authority.read_text())


def answer_name(question):
    """Every name of the small internet is at the same address. Nothing has an IPv6 address."""
    end = 12
    while question[end]:
        end += question[end] + 1
    asked = question[12:end + 5]
    kind, = struct.unpack('!H', question[end + 1:end + 3])
    found = b'\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4' + socket.inet_aton(SITE) if kind == 1 else b''
    return question[:2] + b'\x81\x80\0\1' + struct.pack('!H', bool(found)) + b'\0\0\0\0' + asked + found


def site(folder, log):
    """The sites, the resolvers and the STUN servers of this internet. Each question is noted with who has asked."""
    lock, notes = threading.Lock(), open(log, 'a', buffering=1)

    def note(**row):
        with lock:
            notes.write(json.dumps(dict(at=round(time.time(), 2), **row)) + '\n')

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *_):
            pass

        def told(self, status, kind, body, **more):
            self.send_response(status)
            for name, value in {'Content-Type': kind, 'Content-Length': str(len(body)), **more}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def stream(self, size, kbps=None, status=200):
            self.send_response(status)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(size))
            self.end_headers()
            sent, began = 0, time.monotonic()
            try:
                while sent < size:
                    part = min(4096 if kbps else 32768, size - sent)
                    self.wfile.write(b'x' * part)
                    sent += part
                    if kbps and (ahead := sent * 8 / kbps / 1000 - (time.monotonic() - began)) > 0:
                        time.sleep(ahead)
            except OSError:
                self.close_connection = True
            note(kind='load', ip=self.client_address[0], path=self.path[:40], sent=sent, whole=sent == size)

        def do_GET(self):
            path, _, query = self.path.partition('?')
            values = dict(part.partition('=')[::2] for part in query.split('&'))
            if path == '/generate_204':
                return self.told(204, 'text/plain', b'')
            if path == '/cdn-cgi/trace':
                return self.told(200, 'text/plain', f'ip={self.client_address[0]}\nloc=DE\nwarp=off\n'.encode())
            if path == '/dns-query':
                text = values.get('dns', '')
                return self.told(200, 'application/dns-message', answer_name(base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))))
            if path == '/__down':
                return self.stream(int(values['bytes']))
            if path == '/50mb.test':
                first, _, last = self.headers.get('Range', 'bytes=0-49999999').partition('=')[2].partition('-')
                return self.stream(int(last) - int(first) + 1, status=206)
            if path == '/file':                     # What a person downloads, `kbps` when the site itself is slow.
                return self.stream(int(values['bytes']), int(values['kbps']) if 'kbps' in values else None)
            return self.told(200, 'text/html', b'<!doctype html><title>A site</title><p>Hello')

        def do_HEAD(self):
            self.send_response(200)
            self.send_header('Content-Length', '0')
            self.end_headers()

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
            if self.path.startswith('/dns-query'):
                return self.told(200, 'application/dns-message', answer_name(body))
            self.told(404, 'text/plain', b'')

    class Server(http.server.ThreadingHTTPServer):
        daemon_threads, request_queue_size = True, 128

        def handle_error(self, *_):
            pass

    class Secure(Server):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)

        def get_request(self):
            sock, address = super().get_request()
            return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), address

    def stun(address, port):
        from proxy_workbench.unblock.ways import stun as words
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as line:
            line.bind((address, port))
            while True:
                data, client = line.recvfrom(2048)
                with suppress(Exception):
                    asked = words.decode(data)
                    if (asked.method, asked.kind) == (words.BINDING, words.REQUEST):
                        note(kind='stun', ip=client[0], port=client[1])
                        line.sendto(words.encode(words.BINDING, words.SUCCESS, [
                            (words.ATTR_MAPPED_ADDRESS, words.encode_address(*client, asked.transaction))],
                            transaction=asked.transaction), client)

    class Names(socketserver.BaseRequestHandler):
        def handle(self):
            data, line = self.request
            line.sendto(answer_name(data), self.client_address)

    Secure.context.load_cert_chain(Path(folder) / 'site.pem', Path(folder) / 'key.pem')
    workers = [Server(('0.0.0.0', 80), Handler).serve_forever, Secure(('0.0.0.0', 443), Handler).serve_forever]
    socketserver.ThreadingUDPServer.allow_reuse_address = True
    workers += [socketserver.ThreadingUDPServer((address, 53), Names).serve_forever for address in (SITE, *RESOLVERS)]
    for number in (3478, 19302):
        workers.append(lambda number=number: stun(SITE, number))
    for work in workers:
        threading.Thread(target=work, daemon=True).start()
    print('ready', flush=True)
    signal.pause()


def server_config():
    """The pinned core as a VPN server. It sends what it gets to the small internet."""
    return json.dumps({
        'mode': 'rule', 'allow-lan': True, 'ipv6': False, 'log-level': 'warning', 'find-process-mode': 'off',
        'geo-auto-update': False, 'tun': {'enable': False}, 'profile': {'store-selected': False},
        'dns': {'enable': True, 'ipv6': False, 'nameserver': [SITE], 'default-nameserver': [SITE]},
        'listeners': [dict(name='ss', type='shadowsocks', listen='0.0.0.0', port=PORT, cipher='aes-256-gcm', password=SECRET, udp=True)],
        'rules': ['MATCH,DIRECT']}).encode()


def links():
    account = base64.urlsafe_b64encode(f'aes-256-gcm:{SECRET}'.encode()).decode().rstrip('=')
    return {name: f'ss://{account}@{row["ip"]}:{PORT}#{name}' for name, row in SERVERS.items()}


class Notes:
    """What the sites have seen since `mark`."""

    def __init__(self, path):
        self.path, self.names = Path(path), {row['ip']: name for name, row in SERVERS.items()} | {MINE: 'me', THEIRS: 'friend'}
        self.mark()

    def mark(self):
        self.at = self.path.stat().st_size if self.path.exists() else 0

    def rows(self, kind):
        with open(self.path) as stream:
            stream.seek(self.at)
            return [row for row in map(json.loads, stream.read().splitlines()) if row['kind'] == kind]

    def loads(self, path='/__down'):
        found = defaultdict(int)
        for row in self.rows('load'):
            if row['path'].startswith(path):
                found[self.names.get(row['ip'], row['ip'])] += row['sent']
        return dict(found)

    def asked(self):
        found = defaultdict(int)
        for row in self.rows('stun'):
            found[self.names.get(row['ip'], row['ip'])] += 1
        return dict(found)


# ---------------------------------------------------------------- the computer of the person

class Person:
    """The program as the window uses it: requests to the service, and nothing else unless a check says so."""

    def __init__(self, folder, core, log, names=CHOICE):
        from proxy_workbench.unblock.service import service
        self.home = Path(tempfile.mkdtemp(dir=folder))
        shutil.copytree(Path(core), self.home, dirs_exist_ok=True, symlinks=True)
        self.service, self.notes = service.Service(self.home), Notes(log)
        self.act('add', text='\n'.join(links()[name] for name in names))

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        require(reply.get('ok'), f'{action} was refused', reply)
        return reply

    def view(self):
        return self.act('state')

    def wait(self, what, seconds, text):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if found := what():
                return found
            time.sleep(.2)
        view = self.view()
        raise AssertionError(f'{text}: {json.dumps(dict(session=view["session"], events=view.get("events", [])[-8:]))[:3000]}')

    def connect(self, **wishes):
        self.act('start', mode='all', system_proxy=False, hide_address=False, **wishes)
        self.wait(lambda: self.view()['session']['phase'] == 'connected', 60, 'not connected')
        return self.server()

    def begin_with(self, name):
        """Who answers first is a matter of milliseconds. From here on the choice is automatic again."""
        self.connect()
        ident = next(row['id'] for row in self.view()['nodes'] if row['name'] == name)
        self.wait(lambda: self.session.prefer({ident: 1}) or self.server() == name, 30, f'{name} is not in use')
        self.session.prefer({})
        time.sleep(4)                           # The first questions of the program about this server are over.

    def server(self):
        return (self.view()['session']['current'] or {}).get('name')

    def job(self, action, seconds=90, **fields):
        ident = self.act(action, **fields)['job']

        def over():
            row = next((row for row in self.view()['jobs'] if row['id'] == ident), None)
            return row if row and row['state'] != 'running' else None
        return self.wait(over, seconds, f'{action} does not end')

    def close(self):
        self.service.close()

    @property
    def session(self):
        return self.service.connection.session

    @property
    def port(self):
        return self.session.port


def who(port, login=None, line=None):
    """Behind which server the STUN server sees this datagram, by the address that it tells."""
    from proxy_workbench.unblock.service.quality import test_call
    try:
        stream, line, relay = test_call._open_socks_udp(port, login=login, line=line)
    except OSError as exc:
        return f'refused: {exc}'
    with stream, line:
        found = test_call.discover_reflexive(line, relay)
    return {row['ip']: name for name, row in SERVERS.items()}.get(found[0], found[0]) if found else None


def check_guests(person):
    """Whether a datagram beside the connection leaves through the server that it is meant for."""
    session, by_login, by_line = person.session, {}, {}
    nodes = [node for node in session._live]

    def visit(ask, lines=None):
        """The program itself may look at a server at the same moment. Then the visit is repeated, as everywhere."""
        for _ in range(5):
            if session.beside([(node,) for node in nodes], ask, lines):
                return
            time.sleep(3)
        raise AssertionError('the visits were ended')

    def ask(rows):
        for way, port, user, password in rows:
            by_login[way[0].name] = who(port, (user, password))
        return True
    visit(ask)
    from proxy_workbench.unblock.service.quality.test_call import own_line
    lines = {node.key: own_line() for node in nodes}

    def ask_by_line(rows):
        for way, port, user, password in rows:
            by_line[way[0].name] = who(port, (user, password), lines[way[0].key])
        return True
    visit(ask_by_line, lines)
    return dict(current=person.server(), by_login=by_login, by_line=by_line)


def client(folder, core, log, out, part):
    """One part of the check, inside of the namespace of the person."""
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('the part takes too long')))
    signal.alarm(600)
    result = PARTS[part](folder, core, log)
    Path(out).write_text(json.dumps(result))


def part_guests(folder, core, log):
    """A datagram to a candidate leaves through the candidate, not through the server in use."""
    person = Person(folder, core, log)
    try:
        person.connect()
        found = check_guests(person)
        say(json.dumps(found))
        expected = {name: name if SERVERS[name]['udp'] else None for name in CHOICE}
        # So few questions may all be lost where a third of them is.
        require({**found['by_line'], 'wide': found['by_line']['wide'] or 'wide'} == expected, 'a datagram has left through another server', found)
        return found
    finally:
        person.close()


def part_apps(folder, core, log):
    """The check of the apps for calls finds the server that lets calls through, when the one in use does not."""
    person = Person(folder, core, log, ('near', 'calm'))
    try:
        person.begin_with('near')
        row = person.job('calls.check')
        found = dict(state=row['state'], code=row['code'], **{key: (row['result'] or {}).get(key) for key in ('ok', 'suggested', 'apps')})
        say(json.dumps(found))
        require(row['state'] == 'done' and not found['ok'] and (found['suggested'] or {}).get('name') == 'calm', 'no other server was found', found)
        moved = person.job('calls.check', switch=True)
        require(moved['state'] == 'done' and person.server() == 'calm', 'not switched', moved, person.server())
        return found
    finally:
        person.close()


def part_purposes(folder, core, log):
    """Each purpose gets its server, the numbers are those of the cables, and the choice stays when the server dies."""
    person, found = Person(folder, core, log), {}
    try:
        person.begin_with('near')
        found['everything'] = person.server()
        person.notes.mark()
        time.sleep(5)
        require(not person.notes.loads() and person.view()['truth']['purpose']['matched'] is None, 'somebody was measured without a choice')
        names = {row['id']: row['name'] for row in person.view()['nodes']}
        for purpose, expected in EXPECTED.items():
            person.notes.mark()
            row = person.job('purpose.apply', purpose=purpose)
            require(row['state'] == 'done', f'{purpose} has failed', row)
            numbers = {names[ident]: value for ident, value in row['result']['metrics'].items()}
            found[purpose] = dict(server=person.server(), matched=row['result']['matched'], numbers=numbers,
                                  loaded=person.notes.loads(), asked=person.notes.asked())
            say(f'{purpose}: {json.dumps(found[purpose])}')
            require(person.server() == expected, f'{purpose} got another server', found[purpose])
            told = person.view()['truth']['purpose']
            require(told['matched'] is True and told['purpose'] == purpose, 'the page says something else', told)
        speeds = {name: value['kbps'] for name, value in found['video']['numbers'].items()}
        require(all(speeds[name] <= 1.1 * SERVERS[name]['rate'] for name in CHOICE), 'faster than its cable', speeds)
        require(600 <= speeds['near'] <= 1100, 'the slow one is measured wrong', speeds)
        require(max(found['video']['loaded'].values()) <= 1_000_000, 'more than a megabyte', found['video'])
        for name, value in found['calls']['numbers'].items():
            there_and_back = 4 * SERVERS[name]['delay']
            require(there_and_back <= value['udp_ms'] <= there_and_back + 25, f'the delay of {name} is wrong', value)
        require('near' not in found['calls']['numbers'] or not found['calls']['numbers']['near']['udp_ms'], 'a closed one answers', found)
        # The server of the calls dies. The next one that fits takes over, not the one that is the quickest to answer.
        person.act('purpose.apply', purpose='calls')
        person.wait(lambda: not person.view()['truth']['purpose']['busy'] and person.server() == 'calm', 40, 'calls do not go to calm')
        dead('calm', True)
        began = time.monotonic()
        found['after_the_end'] = after = {}
        while person.server() not in ('shut', 'far'):       # Anybody is better than nobody, but only for a moment.
            after.setdefault(str(person.server()), round(time.monotonic() - began, 1))
            require(time.monotonic() - began < 30, 'a server without calls has taken over', after)
            time.sleep(.1)
        after[person.server()] = round(time.monotonic() - began, 1)
        say(f'after the end of calm: {json.dumps(after)}')
        heir = person.server()
        dead('calm', False)
        session = person.session
        session._sweep_now = True               # What a change of the network does: all servers are asked again.
        session._kick.set()
        time.sleep(8)
        require(person.server() == heir, 'the traffic has jumped back', person.server())
        # Another connection with the saved choice: nobody presses anything.
        person.act('stop')
        person.wait(lambda: person.view()['session']['phase'] == 'stopped', 30, 'not stopped')
        person.connect()
        person.wait(lambda: person.server() == 'calm' and person.view()['truth']['purpose']['matched'], 60, 'the next connection has forgotten it')
        found['next_connection'] = person.server()
        person.act('purpose.set', purpose='everything')
        require(person.view()['truth']['purpose']['matched'] is None, 'it is not forgotten')
        return found
    finally:
        dead('calm', False)
        person.close()


def dead(name, wanted):
    """Nothing gets into a server any more, as after a power cut."""
    run('ip', 'netns', 'exec', f'pwbc{name}', 'iptables', '-P', 'INPUT', 'DROP' if wanted else 'ACCEPT')
    run('ip', 'netns', 'exec', f'pwbc{name}', 'iptables', *(('-I', 'INPUT', '1') if wanted else ('-D', 'INPUT')), '-j', 'DROP', check=wanted)


def line_bytes():
    """What has passed the cable of the person, both ways, with everything that the protocols add."""
    row, = json.loads(run('ip', '-j', '-s', 'link', 'show', 'eth0'))
    return row['stats64']['rx']['bytes'] + row['stats64']['tx']['bytes']


def part_trial(folder, core, log):
    """Ten seconds of voice against cables with known numbers."""
    def ways(*names):
        return sum(SERVERS[name]['delay'] for name in names)
    cases = dict(
        # The servers that the person has; who is in use; what has to come out; one way in ms; loss of one way in percent.
        alone=(('calm',), 'calm', dict(verdict='clean', mode='one_server', closed=False), 2 * ways('calm'), 0),
        two=(('calm', 'far'), 'calm', dict(verdict='clean', mode='two_servers', closed=False), 2 * ways('calm', 'far'), 0),
        lossy=(('lossy', 'far'), 'lossy', dict(verdict='rough', mode='two_servers', closed=False), 2 * ways('lossy', 'far'), 5),
        bad_second=(('calm', 'lossy'), 'calm', dict(verdict='clean', mode='one_server', closed=False), 2 * ways('calm'), 0),
        shut=(('shut',), 'shut', dict(verdict='clean', mode='short', closed=True), 2 * ways('shut'), 0),
        shut_second=(('calm', 'shut'), 'calm', dict(verdict='clean', mode='two_servers', closed=False), 2 * ways('calm', 'shut'), 0),
        no_datagrams=(('near',), 'near', dict(verdict='broken', mode='short', closed=False), None, 100))
    found, wrong = {}, []
    for case, (names, server, expected, delay, loss) in cases.items():
        person = Person(folder, core, log, names)
        try:
            person.begin_with(server)
            person.notes.mark()
            before = line_bytes()
            row = person.job('calls.trial')
            require(row['state'] == 'done', f'{case} has failed', row)
            result = dict(row['result'], line=line_bytes() - before, asked=person.notes.asked())
            found[case] = result
            say(f'{case}: {json.dumps(result)}')
            if any(result[name] != value for name, value in expected.items()):
                wrong.append((case, 'another answer', expected))
            if delay is not None and not delay <= result['delay_ms'] <= delay + 12:
                wrong.append((case, 'another delay', delay))
            if not loss - 2.5 <= result['loss_pct'] <= loss + 2.5:
                wrong.append((case, 'another loss', loss))
            if result['line'] > 1_200_000:
                wrong.append((case, 'too much traffic', result['line']))
            if result['real_call_tried'] is not False or person.view()['truth']['test_call']['verdict'] != result['verdict']:
                wrong.append((case, 'the page says something else', None))
            # One question for each channel. Only the short check asks twenty more.
            if sum(result['asked'].values()) > (24 if result['mode'] == 'short' else 4):
                wrong.append((case, 'too many questions to others', result['asked']))
        finally:
            person.close()
    require(not wrong, 'the trial call is wrong', wrong)
    return found


class Download(threading.Thread):
    """A download of the person through the port of the program. Counts its bytes and notices an end."""

    def __init__(self, port, size=400_000_000, kbps=None):
        super().__init__(daemon=True)
        self.query = f'/file?bytes={size}' + (f'&kbps={kbps}' if kbps else '')
        self.port, self.size, self.got, self.ended, self.stopped = port, size, 0, None, False
        self.start()

    def run(self):
        try:
            with socket.create_connection(('127.0.0.1', self.port), 20) as sock:
                sock.sendall(b'CONNECT www.gstatic.com:80 HTTP/1.1\r\nHost: www.gstatic.com:80\r\n\r\n')
                head = b''
                while b'\r\n\r\n' not in head:
                    head += sock.recv(1)
                sock.sendall(f'GET {self.query} HTTP/1.1\r\nHost: www.gstatic.com\r\n\r\n'.encode())
                while not self.stopped and (part := sock.recv(65536)):
                    self.got += len(part)
        except OSError as exc:
            self.ended = repr(exc)
        else:
            self.ended = 'stopped' if self.stopped else 'closed'

    def rate(self, seconds):
        before = self.got
        time.sleep(seconds)
        return (self.got - before) * 8 // seconds // 1000


def offered(person):
    return person.view()['truth']['faster']


def part_faster(folder, core, log):
    """A slow server: one offer, and the download goes on. A slow line, or a site that is slow: no offer."""
    found = {}
    person = Person(folder, core, log, ('near', 'wide', 'calm'))
    try:
        person.begin_with('near')
        person.notes.mark()
        load, began = Download(person.port), time.monotonic()
        offer = person.wait(lambda: offered(person), 90, 'no offer on a slow server')
        found['slow_server'] = row = dict(offer=offer, seconds=round(time.monotonic() - began, 1), measured=person.notes.loads())
        say(json.dumps(row))
        require(offer['name'] == 'wide' and offer['current_kbps'] <= 1100 and offer['spare_kbps'] >= 4000, 'a wrong offer', offer)
        require(all(size <= 512_000 for size in row['measured'].values()) and sum(row['measured'].values()) <= 2_048_000,
                'too much was loaded', row)
        row['rate_afterwards'] = load.rate(25)
        require(load.ended is None and row['rate_afterwards'] > 600, 'the download has suffered', row, load.ended)
        require(person.notes.loads() == row['measured'] and person.server() == 'near', 'it was measured or changed again', person.notes.loads())
        person.act('faster.dismiss')
        require(offered(person) is None, 'it does not go away')
        row['after_no'] = load.rate(30)
        require(offered(person) is None and person.notes.loads() == row['measured'], 'it has come again')
        load.stopped = True
    finally:
        person.close()

    person = Person(folder, core, log, ('near', 'wide', 'calm'))
    try:
        person.begin_with('near')
        load = Download(person.port)
        person.wait(lambda: offered(person), 90, 'no offer on a slow server')
        require(person.job('faster.switch')['state'] == 'done' and person.server() == 'wide', 'not switched', person.server())
        quick = Download(person.port)
        # What was open goes on through the old server. Nobody loses a download that is half done.
        found['taken'] = dict(rate=quick.rate(5), old_download=load.rate(15))
        require(load.ended is None and found['taken']['old_download'] > 400, 'the old download was cut', found, load.ended)
        session = person.session
        session._sweep_now = True
        session._kick.set()
        time.sleep(8)
        require(person.server() == 'wide' and found['taken']['rate'] > 4000 and quick.ended is None, 'the quick one is lost again',
                person.server(), found)
        quick.stopped = True
        say(json.dumps(found['taken']))
    finally:
        person.close()

    person = Person(folder, core, log, ('calm', 'wide'))
    try:
        person.begin_with('calm')
        shape(ME, 'v-' + ME[4:], 1000, 1)       # The line of the person is the slow one.
        person.notes.mark()
        load = Download(person.port)
        found['slow_line'] = dict(rate=load.rate(60), measured=person.notes.loads(), offer=offered(person))
        say(json.dumps(found['slow_line']))
        require(found['slow_line']['measured'] and offered(person) is None, 'the line of the person is taken for a slow server', found)
        load.stopped = True
    finally:
        for space, card in ((ME, 'eth0'), (NET, 'v-' + ME[4:])):
            run('ip', 'netns', 'exec', space, 'tc', 'qdisc', 'del', 'dev', card, 'root', check=False)
        person.close()

    person = Person(folder, core, log, ('calm', 'wide'))
    try:
        person.begin_with('calm')
        person.notes.mark()
        load = Download(person.port, kbps=1200)
        found['slow_site'] = dict(rate=load.rate(60), measured=person.notes.loads(), offer=offered(person))
        say(json.dumps(found['slow_site']))
        require(found['slow_site']['measured'] and offered(person) is None, 'a slow site is taken for a slow server', found)
        load.stopped = True
    finally:
        person.close()
    return found


PHONE = r'''
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"testing"

	"github.com/metacubex/mihomo/adapter"
	C "github.com/metacubex/mihomo/constant"
)

// The core of the phone chooses among the same servers as the program on the computer.
func TestCallsProof(t *testing.T) {
	text, err := os.ReadFile(os.Getenv("PWB_CALLS"))
	if err != nil {
		t.Skip("only for packaging/native_checks/calls_linux.py")
	}
	var servers []map[string]any
	if err := json.Unmarshal(text, &servers); err != nil {
		t.Fatal(err)
	}
	stunServers = []string{"9.9.9.1:3478", "9.9.9.1:19302"}
	proxies, order := map[int]C.Proxy{}, []int{}
	for at, server := range servers {
		proxy, err := adapter.ParseProxy(server)
		if err != nil {
			t.Fatal(err)
		}
		proxies[at], order = proxy, append(order, at)
	}
	for _, task := range []string{"video", "calls", "games"} {
		list, kbps, udp, spread, loss, matched := openRequest{Task: task}.evaluateTask(context.Background(), proxies, order, nil)
		numbers := map[string]any{}
		for at, server := range servers {
			numbers[server["name"].(string)] = map[string]int{"kbps": kbps[at], "udp_ms": udp[at], "spread_ms": spread[at], "loss_pct": loss[at]}
		}
		found, _ := json.Marshal(map[string]any{"task": task, "best": servers[list[0]]["name"], "matched": matched, "numbers": numbers})
		fmt.Println("CHOICE " + string(found))
	}
}
'''


def part_phone(folder, core, log):
    """The core of the Android app, in the same small internet."""
    servers = [dict(name=name, type='ss', server=row['ip'], port=PORT, cipher='aes-256-gcm', password=SECRET, udp=True)
               for name, row in SERVERS.items() if name in CHOICE]
    path = Path(folder) / 'servers.json'
    path.write_text(json.dumps(servers))
    told = run(os.environ['PWB_PHONE'], '-test.run', '^TestCallsProof$', '-test.v', env={**os.environ, 'PWB_CALLS': str(path)})
    found = {row['task']: row for row in (json.loads(line.partition('CHOICE ')[2]) for line in told.splitlines() if 'CHOICE ' in line)}
    say(json.dumps(found))
    require({task: row['best'] for task, row in found.items()} == EXPECTED and all(row['matched'] for row in found.values()),
            'the phone chooses others', found)
    return found


PAGE = '''async side => {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    window.pc = new RTCPeerConnection();
    stream.getTracks().forEach(track => pc.addTrack(track, stream));
    pc.ontrack = event => { window.heard = new Audio(); heard.srcObject = event.streams[0]; heard.play(); };
    window.ready = async () => {
        if (pc.iceGatheringState !== 'complete') await new Promise(done => pc.addEventListener('icegatheringstatechange', () => pc.iceGatheringState === 'complete' && done()));
        return pc.localDescription.sdp;
    };
    window.numbers = async () => {
        const rows = [...(await pc.getStats()).values()], pair = rows.find(row => row.type === 'candidate-pair' && row.nominated && row.state === 'succeeded');
        const sound = rows.find(row => row.type === 'inbound-rtp' && row.kind === 'audio') || {};
        return {state: pc.connectionState, got: sound.packetsReceived || 0, lost: sound.packetsLost || 0, jitter_ms: Math.round((sound.jitter || 0) * 1000),
                energy: sound.totalAudioEnergy || 0, round_ms: Math.round((pair?.currentRoundTripTime || 0) * 1000),
                address: rows.find(row => row.id === pair?.remoteCandidateId)?.address};
    };
}'''


def part_chromium(folder, core, log):
    """Two browsers with an artificial microphone talk. One is on this computer behind the VPN, the other one at the friend.

    What a real call gets has to agree with what the trial call has said about the same server.
    """
    from playwright.sync_api import sync_playwright
    chrome, found = shutil.which('google-chrome') or shutil.which('chromium'), {}
    require(chrome, 'there is no browser')
    far = Path(folder) / 'browser-of-the-friend'
    far.write_text(f'#!/bin/sh\nexec ip netns exec {FRIEND} {chrome} "$@"\n')
    far.chmod(0o755)
    for address in (MINE, *(SERVERS[name]['ip'] for name in ('calm', 'lossy'))):
        run('ip', 'netns', 'exec', FRIEND, 'iptables', '-A', 'INPUT', '-p', 'udp', '-s', address)

    def reached():
        """Datagrams at the friend by who has sent them. The browser itself does not tell the address of the other side."""
        rows = [line.split() for line in run('ip', 'netns', 'exec', FRIEND, 'iptables', '-nvxL', 'INPUT').splitlines()[2:]]
        return {next(part for part in row if part.startswith('9.9.9.')): int(row[0]) for row in rows}
    for name, loss in (('calm', 0), ('lossy', 5)):
        before, person = reached(), Person(folder, core, log, (name,))
        try:
            person.connect(device=True)
            time.sleep(4)
            trial = person.job('calls.trial')['result']
            with sync_playwright() as play:
                def browser(path):
                    opened = play.chromium.launch(executable_path=str(path), headless=True, args=[
                        '--no-sandbox', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream',
                        '--disable-features=WebRtcHideLocalIpsWithMdns', '--autoplay-policy=no-user-gesture-required'])
                    page = opened.new_context(ignore_https_errors=True).new_page()
                    page.goto('https://www.gstatic.com/')
                    page.evaluate(PAGE)
                    return opened, page
                (one, here), (two, there) = browser(chrome), browser(far)
                here.evaluate('async () => pc.setLocalDescription(await pc.createOffer())')
                there.evaluate('''async sdp => { await pc.setRemoteDescription({type: 'offer', sdp}); await pc.setLocalDescription(await pc.createAnswer()); }''',
                               here.evaluate('ready()'))
                here.evaluate('''sdp => pc.setRemoteDescription({type: 'answer', sdp})''', there.evaluate('ready()'))
                for _ in range(100):
                    if here.evaluate('pc.connectionState') == there.evaluate('pc.connectionState') == 'connected':
                        break
                    here.wait_for_timeout(200)
                here.wait_for_timeout(15000)
                row = dict(here=here.evaluate('numbers()'), there=there.evaluate('numbers()'),
                           trial={key: trial[key] for key in ('verdict', 'mode', 'loss_pct', 'delay_ms', 'jitter_ms')})
                one.close()
                two.close()
            row['reached'] = {address: number - before[address] for address, number in reached().items()}
            found[name] = row
            say(f'{name}: {json.dumps(row)}')
            # The voice comes from the server. Straight from this computer come at most the first questions of the browser.
            require(row['reached'][SERVERS[name]['ip']] > 400 and row['reached'][MINE] < 100, 'the voice has gone past the server', row)
            for side in ('here', 'there'):
                heard = row[side]
                share = 100 * heard['lost'] / max(1, heard['got'] + heard['lost'])
                require(heard['state'] == 'connected' and heard['got'] > 400 and heard['energy'] > 0, 'nothing is heard', row)
                require(loss - 3 <= share <= loss + 3, 'the real call has lost something else', share, row)
            require(trial['verdict'] == ('clean' if not loss else 'rough'), 'the trial call says something else', row)
        finally:
            person.close()
    return found


PARTS = dict(chromium=part_chromium, guests=part_guests, apps=part_apps, purposes=part_purposes, trial=part_trial, faster=part_faster, phone=part_phone)


# ---------------------------------------------------------------- the whole

def main():
    roles = {'--site': site, '--client': client}
    if sys.argv[1:] and sys.argv[1] in roles:
        return roles[sys.argv[1]](*sys.argv[2:])
    if sys.argv[1:] == ['--phone-test']:        # For `go test -c`, which takes only files of its own folder.
        return print(PHONE)
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--core', type=Path, required=True)
    parser.add_argument('--out', type=Path, help='a file for all numbers')
    parser.add_argument('--go', type=Path, help='the test binary of native/android-vpn/engine')
    parser.add_argument('--chromium', action='store_true')
    parser.add_argument('--only', action='append', choices=sorted(PARTS))
    options = parser.parse_args()
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check changes the network. It runs only on a disposable GitHub Actions machine.')
    if not sys.platform.startswith('linux') or os.geteuid():
        raise SystemExit('Run it as root on Linux.')
    from proxy_workbench.vpn import distribution
    binary = distribution.resolve(options.core.resolve())
    children, report, failed = [], {}, {}
    folder = Path(tempfile.mkdtemp(prefix='pwb-calls-'))
    try:
        certificates(folder)
        network()
        log = folder / 'site.log'
        internet = role(NET, '--site', str(folder), str(log), stdout=subprocess.PIPE, text=True)
        children.append(internet)
        require(internet.stdout.readline() == 'ready\n', 'the sites did not start')
        for name in SERVERS:
            home = folder / f'server-{name}'
            home.mkdir()
            child = subprocess.Popen(['ip', 'netns', 'exec', f'pwbc{name}', str(binary), '-d', str(home), '-f', '-'],
                                     stdin=subprocess.PIPE, stdout=open(home / 'log', 'w'), stderr=subprocess.STDOUT)
            child.stdin.write(server_config())
            child.stdin.close()
            children.append(child)
        for name in SERVERS:
            for _ in range(100):
                if f':{PORT} ' in run('ip', 'netns', 'exec', f'pwbc{name}', 'ss', '-ltnH'):
                    break
                time.sleep(.1)
            else:
                raise AssertionError(f'{name} did not start: ' + (folder / f'server-{name}' / 'log').read_text()[-800:])
        if options.go:
            os.environ['PWB_PHONE'] = str(options.go.resolve())
        for part in options.only or [name for name in PARTS if dict(phone=options.go, chromium=options.chromium).get(name, True)]:
            say(f'--- {part}')
            out, began = folder / f'{part}.json', time.monotonic()
            code = role(ME, '--client', str(folder), str(options.core.resolve()), str(log), str(out), part).wait(LIMIT)
            if code or not out.exists():
                failed[part] = code
            else:
                report[part] = json.loads(out.read_text())
            say(f'--- {part}: {"failed" if part in failed else "passed"} in {time.monotonic() - began:.0f} s')
    finally:
        for child in children:
            child.kill()
        for space in spaces():
            for number in run('ip', 'netns', 'pids', space, check=False).split():
                with suppress(OSError):
                    os.kill(int(number), signal.SIGKILL)
            run('ip', 'netns', 'del', space, check=False)
            shutil.rmtree(Path('/etc/netns', space), ignore_errors=True)
        if options.out:
            options.out.write_text(json.dumps(dict(passed=sorted(report), failed=sorted(failed), found=report), indent=1) + '\n')
    print(json.dumps(report, indent=1))
    if failed:
        raise SystemExit(f'failed: {", ".join(failed)}')


if __name__ == '__main__':
    main()
