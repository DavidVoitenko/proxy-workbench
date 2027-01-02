#!/usr/bin/env python3
"""Calls, video and games through five real servers, on a disposable Linux machine.

A small internet of network namespaces: one with the sites and the STUN servers, one for each VPN server, one for the
person and one for a friend. Each VPN server is the pinned core, and its cable has a speed, a delay and a loss that are
set here. So the numbers of the program can be compared with the truth, and it is the whole program that runs: the
service, the session, the core and the datagrams through it. Nothing leaves the machine.

    sudo GITHUB_ACTIONS=true python3 packaging/native_checks/calls_linux.py --core DATA --out report.json

Needs root, iproute2, nftables and openssl. With `--go TEST_BINARY` the core of the Android app chooses among the same
servers. With `--chromium` a browser talks through the VPN with a browser at the friend. DATA is a folder where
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
    near=dict(ip='9.9.9.11', rate=1000, delay=4, loss=0, udp=False, opened=True),
    wide=dict(ip='9.9.9.12', rate=30000, delay=12, loss=5, udp=True, opened=True),
    calm=dict(ip='9.9.9.13', rate=8000, delay=8, loss=0, udp=True, opened=True),
    far=dict(ip='9.9.9.14', rate=8000, delay=45, loss=0, udp=True, opened=True),
    shut=dict(ip='9.9.9.15', rate=8000, delay=20, loss=0, udp=True, opened=False))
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
    for address in RESOLVERS:
        run('ip', '-n', NET, 'address', 'add', address + '/32', 'dev', 'br0')
    for space, address in ((ME, MINE), (FRIEND, THEIRS), *((f'pwbc{name}', row['ip']) for name, row in SERVERS.items())):
        peer = 'v-' + space[4:]
        run('ip', '-n', NET, 'link', 'add', peer, 'type', 'veth', 'peer', 'name', 'eth0', 'netns', space)
        run('ip', '-n', NET, 'link', 'set', peer, 'master', 'br0', 'up')
        run('ip', '-n', space, 'link', 'set', 'eth0', 'up')
        run('ip', '-n', space, 'address', 'add', address + '/24', 'dev', 'eth0')
        run('ip', '-n', space, 'route', 'add', 'default', 'via', SITE)
    for name, row in SERVERS.items():
        space = f'pwbc{name}'
        shape(space, 'v-' + space[4:], row['rate'], row['delay'])
        rules = []
        if not row['udp']:
            rules += ['add rule inet t in iifname "eth0" meta l4proto udp drop', 'add rule inet t out oifname "eth0" meta l4proto udp drop']
        if row['loss']:
            # Only what travels between the person and this server, so the loss of one direction is the number above.
            rules += [f'add rule inet t in udp dport {PORT} numgen random mod 1000 < {row["loss"] * 10} drop',
                      f'add rule inet t out udp sport {PORT} numgen random mod 1000 < {row["loss"] * 10} drop']
        if not row['opened']:
            # As behind a strict firewall: whoever was not asked first gets nothing in, also from this machine itself.
            rules += [f'add rule inet t in meta l4proto udp udp dport != {PORT} ct state new drop']
        script = ['add table inet t', 'add chain inet t in { type filter hook input priority 0; }',
                  'add chain inet t out { type filter hook output priority 0; }', *rules]
        run('ip', 'netns', 'exec', space, 'nft', '-f', '-', input='\n'.join(script) + '\n')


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
    run('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=pwb calls check',
        '-keyout', str(folder / 'ca.key'), '-out', str(authority), '-addext', 'basicConstraints=critical,CA:TRUE')
    run('openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=site', '-keyout', str(key), '-out', str(folder / 'site.csr'))
    known = [*(f'DNS:{name}' for name in names()), *(f'IP:{address}' for address in (SITE, *RESOLVERS))]
    (folder / 'more').write_text('subjectAltName=' + ','.join(known) + '\nbasicConstraints=CA:FALSE\n')
    run('openssl', 'x509', '-req', '-in', str(folder / 'site.csr'), '-CA', str(authority), '-CAkey', str(folder / 'ca.key'),
        '-CAcreateserial', '-days', '2', '-extfile', str(folder / 'more'), '-out', str(folder / 'site.pem'))
    shutil.copy(authority, '/usr/local/share/ca-certificates/pwb-calls-check.crt')
    run('update-ca-certificates')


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

    def __init__(self, folder, core, log, names=tuple(SERVERS)):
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
    from proxy_workbench.unblock.service import test_call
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
    from proxy_workbench.unblock.service.test_call import own_line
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
    person = Person(folder, core, log)
    try:
        person.connect()
        found = check_guests(person)
        say(json.dumps(found))
        return found
    finally:
        person.close()


PARTS = dict(guests=part_guests)


# ---------------------------------------------------------------- the whole

def main():
    roles = {'--site': site, '--client': client}
    if sys.argv[1:] and sys.argv[1] in roles:
        return roles[sys.argv[1]](*sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__.partition('\n')[0])
    parser.add_argument('--core', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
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
        for part in options.only or PARTS:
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
        options.out.write_text(json.dumps(dict(passed=sorted(report), failed=sorted(failed), found=report), indent=1) + '\n')
    print(json.dumps(report, indent=1))
    if failed:
        raise SystemExit(f'failed: {", ".join(failed)}')


if __name__ == '__main__':
    main()
