"""A home without an open port, on a disposable Linux machine. A part of `friend_router_linux.py`.

Six network namespaces play a home, its router, the provider in front of it, the internet, and a traveller behind a
router of his own. Every router drops what nobody inside has asked for, as an ordinary one does. The meeting point is the
pinned core itself, so no packet leaves the machine and the public meeting point has nothing to do with it.
"""
from __future__ import annotations

import http.server
import ipaddress
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

SPACES = NET, CARRIER, HOME_ROUTER, HOME, AWAY_ROUTER, AWAY = (
    'pwbmnet', 'pwbmcarrier', 'pwbmhrouter', 'pwbmhome', 'pwbmarouter', 'pwbmaway')
# Public addresses, because the code under test looks at them. They exist only in the namespaces.
FIRST, SECOND, OUTSIDE, LATER, AWAY_OUTSIDE = '9.9.9.1', '8.20.30.1', '9.9.9.7', '9.9.9.8', '8.20.30.7'
FIRST6, SECOND6, HOME6, AWAY6 = '2606:4700:99::1', '2606:4700:88::1', '2606:4700:77::2', '2606:4700:66::2'
TOKEN = 'a-key-of-this-check'
FIREWALL = '''table inet filter {{
 chain forward_upnp {{ }}
 chain prerouting_upnp {{ }}
 chain postrouting_upnp {{ }}
 chain input {{ type filter hook input priority 0; policy drop; ct state established,related accept;
  iifname "lan0" accept; iifname "lo" accept; meta l4proto ipv6-icmp accept; }}
 chain forward {{ type filter hook forward priority 0; policy drop; ct state established,related accept;
  iifname "lan0" accept; jump forward_upnp; }}
 chain prerouting {{ type nat hook prerouting priority -100; jump prerouting_upnp; }}
 chain post {{ type nat hook postrouting priority 100; jump postrouting_upnp; oifname "wan0" ip saddr {inside} masquerade {ports}; }}
}}'''
#: Another port for every destination: what some providers and mobile networks do.
RANDOM = 'fully-random'


def run(*command, check=True, **options):
    result = subprocess.run(command, capture_output=True, text=True, timeout=90, **options)
    if check and result.returncode:
        raise RuntimeError(f'{command} failed: {result.stdout[-1500:]}{result.stderr[-1500:]}')
    return result.stdout


def within(space, *command, **options):
    return run('ip', 'netns', 'exec', space, *command, **options)


def _wire(outer, near, address, inner, far, inside, six=()):
    run('ip', '-n', outer, 'link', 'add', near, 'type', 'veth', 'peer', 'name', far, 'netns', inner)
    for space, name, value, value6 in ((outer, near, address, six[:1]), (inner, far, inside, six[1:])):
        run('ip', '-n', space, 'link', 'set', name, 'up')
        if value:
            run('ip', '-n', space, 'address', 'add', value, 'dev', name)
        for item in value6:
            run('ip', '-n', space, 'address', 'add', item, 'dev', name, 'nodad')


def _way_out(space, four=None, six=None):
    for family, address in (('-4', four), ('-6', six)):
        if address:
            run('ip', '-n', space, family, 'route', 'replace', 'default', 'via', address)


def _router(space, inside, ports=''):
    within(space, 'sysctl', '-qw', 'net.ipv4.ip_forward=1', 'net.ipv6.conf.all.forwarding=1')
    within(space, 'nft', '-f', '-', input=FIREWALL.format(inside=inside, ports=ports))


def remove():
    for space in SPACES:
        for number in run('ip', 'netns', 'pids', space, check=False).split():
            os.kill(int(number), signal.SIGKILL)
        run('ip', 'netns', 'del', space, check=False)
        shutil.rmtree(Path('/etc/netns', space), ignore_errors=True)


def build(certificate, *, home='', away='', carrier=None, double=False, six=False):
    """`carrier`: the provider keeps the home behind an address of its own. `double`: one more router at home instead."""
    remove()
    for space in SPACES:
        run('ip', 'netns', 'add', space)
        run('ip', '-n', space, 'link', 'set', 'lo', 'up')
        within(space, 'sysctl', '-qw', f'net.ipv6.conf.all.disable_ipv6={0 if six else 1}')
        folder = Path('/etc/netns', space)      # `ip netns exec` shows these instead of the files in /etc.
        (folder / 'ssl/certs').mkdir(parents=True)
        shutil.copy(certificate, folder / 'ssl/certs/ca-certificates.crt')
        (folder / 'hosts').write_text('127.0.0.1 localhost\n::1 localhost\n')
        (folder / 'resolv.conf').write_text(f'nameserver {FIRST6 if six else FIRST}\n')
    within(NET, 'sysctl', '-qw', 'net.ipv4.ip_forward=1', 'net.ipv6.conf.all.forwarding=1')
    if six:
        # The provider gives no IPv4 at all, neither here nor there. A firewall is left, no translation.
        _wire(NET, 'h0', None, HOME_ROUTER, 'wan0', None, (FIRST6 + '/64', '2606:4700:99::7/64'))
        _wire(NET, 'g0', None, AWAY_ROUTER, 'wan0', None, (SECOND6 + '/64', '2606:4700:88::7/64'))
        _wire(HOME_ROUTER, 'lan0', None, HOME, 'eth0', None, ('2606:4700:77::1/64', HOME6 + '/64'))
        _wire(AWAY_ROUTER, 'lan0', None, AWAY, 'eth0', None, ('2606:4700:66::1/64', AWAY6 + '/64'))
        _way_out(HOME_ROUTER, six=FIRST6)
        _way_out(AWAY_ROUTER, six=SECOND6)
        run('ip', '-n', NET, '-6', 'route', 'add', '2606:4700:77::/64', 'via', '2606:4700:99::7')
        run('ip', '-n', NET, '-6', 'route', 'add', '2606:4700:66::/64', 'via', '2606:4700:88::7')
        _way_out(HOME, six='2606:4700:77::1')
        _way_out(AWAY, six='2606:4700:66::1')
    else:
        if carrier is None and not double:
            _wire(NET, 'h0', FIRST + '/24', HOME_ROUTER, 'wan0', OUTSIDE + '/24')
            _way_out(HOME_ROUTER, FIRST)
        else:
            inner = ('192.168.5.1', '192.168.5.2', '24', '192.168.5.0/24') if double else (
                '100.64.0.1', '100.64.0.2', '10', '100.64.0.0/10')
            _wire(NET, 'h0', FIRST + '/24', CARRIER, 'wan0', OUTSIDE + '/24')
            _wire(CARRIER, 'lan0', f'{inner[0]}/{inner[2]}', HOME_ROUTER, 'wan0', f'{inner[1]}/{inner[2]}')
            _way_out(CARRIER, FIRST)
            _way_out(HOME_ROUTER, inner[0])
            _router(CARRIER, inner[3], carrier or '')
        _wire(NET, 'g0', SECOND + '/24', AWAY_ROUTER, 'wan0', AWAY_OUTSIDE + '/24')
        _way_out(AWAY_ROUTER, SECOND)
        _wire(HOME_ROUTER, 'lan0', '192.168.77.1/24', HOME, 'eth0', '192.168.77.2/24')
        _wire(AWAY_ROUTER, 'lan0', '192.168.88.1/24', AWAY, 'eth0', '192.168.88.2/24')
        _way_out(HOME, '192.168.77.1')
        _way_out(AWAY, '192.168.88.1')
    _router(HOME_ROUTER, '192.168.77.0/24', home)
    _router(AWAY_ROUTER, '192.168.88.0/24', away)


def other_address(*, carrier):
    """The provider gives the home another address, as it does at night."""
    space = CARRIER if carrier else HOME_ROUTER
    run('ip', '-n', space, 'address', 'flush', 'dev', 'wan0')
    run('ip', '-n', space, 'address', 'add', LATER + '/24', 'dev', 'wan0')
    _way_out(space, FIRST)


# The roles, each in a process of its own ----------------------------------------------

def _stun(address):
    sock = socket.socket(socket.AF_INET6 if ':' in address else socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((address, 3478))
    while True:
        data, peer = sock.recvfrom(1500)
        if len(data) >= 20 and data[:2] == b'\0\1':
            raw = ipaddress.ip_address(peer[0]).packed
            mask = b'\x21\x12\xa4\x42' + data[8:20]
            body = struct.pack('!BBH', 0, 1 if len(raw) == 4 else 2, peer[1] ^ 0x2112) + bytes(
                a ^ b for a, b in zip(raw, mask))
            sock.sendto(b'\1\1' + struct.pack('!H', len(body) + 4) + data[4:20]
                        + struct.pack('!HH', 0x20, len(body)) + body, peer)


def _names(first, second):
    """A name server, because the core asks one and does not read /etc/hosts by itself."""
    from proxy_workbench.unblock.sharing import friend

    # With a port of the router the home stands behind the usual site. Here the meeting point plays it too: it speaks TLS 1.3.
    known = {friend.COVERS[0]: first, 'stun2.example.org': second,
             **{name + '.example.org': first for name in ('meet', 'stun1', 'site')}}
    sock = socket.socket(socket.AF_INET6 if ':' in first else socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((first, 53))
    while True:
        data, peer = sock.recvfrom(1500)
        labels, at = [], 12
        while data[at]:
            labels.append(data[at + 1:at + 1 + data[at]].decode().lower())
            at += 1 + data[at]
        question, (kind,) = data[12:at + 5], struct.unpack_from('!H', data, at + 1)
        found = known.get('.'.join(labels))
        raw = ipaddress.ip_address(found).packed if found and kind == (28 if ':' in found else 1) else b''
        sock.sendto(data[:2] + b'\x81\x80' + struct.pack('!4H', 1, bool(raw), 0, 0) + question + (
            b'\xc0\x0c' + struct.pack('!HHIH', kind, 1, 60, len(raw)) + raw if raw else b''), peer)


class _Page(http.server.BaseHTTPRequestHandler):
    """Says who asks."""

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(self.client_address[0].encode())
        if self.path == '/slow':                # Long enough for the home to see its device: it looks every two seconds.
            self.wfile.flush()
            time.sleep(5)

    def do_HEAD(self):
        """The program of a guest asks like this whether a server works."""
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


class _Site(http.server.ThreadingHTTPServer):
    def __init__(self, address):
        self.address_family = socket.AF_INET6 if ':' in address else socket.AF_INET
        super().__init__((address, 80), _Page)


def internet(data, folder, six):
    """Names, two STUN servers, a page, and the meeting point: the same core, listening with its own part for that."""
    from proxy_workbench.unblock.sharing import friend

    addresses = (FIRST6, SECOND6) if six == 'six' else (FIRST, SECOND)
    for address in addresses:
        threading.Thread(target=_stun, args=(address,), daemon=True).start()
    threading.Thread(target=_names, args=addresses, daemon=True).start()
    core = friend._start_core(Path(data))
    try:
        core.load(json.dumps({'mode': 'rule', 'log-level': 'silent', 'ipv6': True, 'rules': ['MATCH,REJECT'], 'listeners': [{
            'name': 'meeting', 'type': 'hysteria2-realm', 'listen': '::' if six == 'six' else '0.0.0.0', 'port': 443,
            'token': TOKEN, 'certificate': Path(folder, 'cert').read_text(),
            'private-key': Path(folder, 'key').read_text()}]}).encode())
        site = _Site(addresses[0])
        print('ready', flush=True)
        site.serve_forever()
    finally:
        core.close()


def point():
    from proxy_workbench.unblock.sharing import meeting
    return meeting.Point('https://meet.example.org', TOKEN, stun=('stun1.example.org:3478', 'stun2.example.org:3478'))


def home(data, store):
    """The computer at home. It does what its standard input says, one JSON line for each answer."""
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.servers import portmap
    from proxy_workbench.unblock.sharing import friend, home_exit, meeting

    friend.STUN = ('stun1.example.org', 3478)
    service = home_exit.HomeExit(Path(store), core=lambda _: friend._start_core(Path(data)),
                                 ports=portmap.PortMap(timeout=1, stun=friend.STUN))
    where = point()
    for line in sys.stdin:
        name, *rest = line.split()
        begun = time.monotonic()
        try:
            if name == 'look':
                found = home_exit.look(portmap.PortMap(stun=friend.STUN, timeout=1))
                answer = dict(state=found['state'], why=found['why'], meeting=meeting.look(where)['state'])
            elif name in ('port', 'start'):     # A port of the router is always tried first.
                shown = service.terms(name='Phone', point=where if name == 'start' else None, autostart=True)
                service.start(shown['confirm'])
                ident = service.view()['devices'][0]['id']      # A device that is known already keeps its key and gets another link.
                answer = dict(guest=ident, link=service.invite(ident)['link'])
            elif name == 'add':
                ident = service.add_guest('Laptop')
                answer = dict(guest=ident, link=service.invite(ident)['link'])
            elif name == 'remove':
                service.revoke(rest[0])
                answer = {}
            elif name == 'kill':                # The core dies. Nothing says goodbye to the meeting point.
                os.kill(service._core.pid, signal.SIGKILL)
                answer = {}
            elif name == 'state':
                view = service.view()
                answer = dict(phase=view['phase'], meeting=view['meeting'], away=view['away'], outdated=[
                    row['outdated'] for row in view['devices']], events=[row['code'] for row in service.state()['events']])
            else:
                met = service.meets
                service.stop()
                answer = dict(left=meeting.knock(where) if met else None)
        except UnblockError as exc:
            answer = dict(code=exc.code)
        print(json.dumps(dict(answer, seconds=round(time.monotonic() - begun, 1))), flush=True)


def traveller(data, link, seconds, path):
    """The guest's core: how long until the page opens, and who the page thinks he is."""
    from proxy_workbench.unblock.connection.controller import Core, Cores
    from proxy_workbench.unblock.nodes import links

    node, begun, answer = links.parse_link(link), time.monotonic(), ''
    with Cores(data) as cores:
        core = Core(cores)
        try:
            core.controller.load(json.dumps({
                'mode': 'rule', 'log-level': 'silent', 'ipv6': True, 'bind-address': '127.0.0.1', 'allow-lan': False,
                'proxies': [node.outbound('Home')], 'rules': ['MATCH,Home']}).encode())
            core.listen(7890)
            while not answer and time.monotonic() - begun < float(seconds):
                answer = run('curl', '-s', '-m', '12', '-x', 'socks5h://127.0.0.1:7890', 'http://site.example.org/' + path, check=False)
                time.sleep(.2)
        finally:
            core.close()
    print(json.dumps(dict(seen=answer, seconds=round(time.monotonic() - begun, 1))))


def program(data, link):
    """The same guest with our own program instead of a bare core: its document, its names, its check of the server and its port."""
    from proxy_workbench.unblock.connection.runtime import Session
    from proxy_workbench.unblock.nodes import links
    from proxy_workbench.unblock.nodes.profile import Options

    names, page = Path('/etc/resolv.conf').read_text().split()[1], 'http://site.example.org/'
    session, begun, seen = Session(Path(data), kill_switch=True, transferable=False), time.monotonic(), ''
    try:
        state = session.start([links.parse_link(link)], Options(test_url=page, direct_dns=(names,)))
        if state['state'] == 'on':
            seen = run('curl', '-s', '-m', '12', '-x', f'socks5h://127.0.0.1:{state["port"]}', page, check=False)
    finally:
        session.stop()
    print(json.dumps(dict(seen=seen, state=state['state'], code=state['code'], seconds=round(time.monotonic() - begun, 1))))


def reason(link):
    """What the guest's own program says about his network and the home."""
    from proxy_workbench.unblock.nodes import links
    from proxy_workbench.unblock.sharing import meeting
    print(json.dumps(meeting.why(links.parse_link(link))))


ROLES = {'--meeting-net': internet, '--meeting-home': home, '--meeting-traveller': traveller, '--meeting-program': program,
         '--meeting-why': reason}


# The check ----------------------------------------------------------------------------

class Stage:
    """One set of networks with everybody in place."""

    def __init__(self, script, data, folder, router=None, **network):
        self.script, self.data, self.folder, self.network, self.router = script, str(data), folder, network, router

    def role(self, space, name, *args, **options):
        env = dict(os.environ, SSL_CERT_FILE=f'{self.folder}/cert')
        return subprocess.Popen(['ip', 'netns', 'exec', space, sys.executable, '-B', str(self.script), name, *map(str, args)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env, **options)

    def __enter__(self):
        build(f'{self.folder}/cert', **self.network)
        self.net = self.role(NET, '--meeting-net', self.data, self.folder, 'six' if self.network.get('six') else 'four')
        assert self.net.stdout.readline() == 'ready\n', 'the internet of the check did not start'
        if self.router is not None:
            self.router.start()
        store = tempfile.mkdtemp(dir=self.folder)
        self.home = self.role(HOME, '--meeting-home', self.data, store)
        return self

    def __exit__(self, *_):
        for child in (self.home, self.net):
            child.kill()
            child.wait()
        if self.router is not None:
            self.router.stop()
        remove()

    def tell(self, *words):
        self.home.stdin.write(' '.join(words) + '\n')
        self.home.stdin.flush()
        return json.loads(self.home.stdout.readline())

    def visit(self, link, seconds=40, path='', space=AWAY):
        return json.loads(self.role(space, '--meeting-traveller', self.data, link, seconds, path).communicate(timeout=seconds + 60)[0])

    def connect(self, link):
        return json.loads(self.role(AWAY, '--meeting-program', self.data, link).communicate(timeout=120)[0])

    def why(self, link, space=AWAY):
        return json.loads(self.role(space, '--meeting-why', link).communicate(timeout=60)[0])


def check(script, data, router):
    """All of it. `router`: a program for UPnP and its relatives in the router of the home. Returns what was measured."""
    found, folder = {}, tempfile.mkdtemp()
    run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes', '-keyout',
        f'{folder}/key', '-out', f'{folder}/cert', '-days', '2', '-subj', '/CN=meet.example.org', '-addext',
        'subjectAltName=DNS:meet.example.org')
    try:
        for name, network, verdict in (
                ('an ordinary router', {}, ('ready', None)), ('two routers', dict(double=True), ('no', 'behind')),
                ('one address for many homes', dict(carrier=''), ('no', 'behind')),
                ('only IPv6', dict(six=True), ('ipv6', 'none'))):
            with Stage(script, data, folder, router(HOME_ROUTER), **network) as stage:
                expected = HOME6 if network.get('six') else OUTSIDE
                looked = stage.tell('look')
                assert ((looked['state'], looked['why']), looked['meeting']) == (verdict, 'ready'), (name, looked)
                first = stage.tell('port')
                if verdict[0] == 'no':
                    assert first.get('code') == 'carrier_nat', (name, first)
                else:
                    assert stage.visit(first['link'])['seen'] == expected, (name, first, stage.tell('state'))
                    stage.tell('stop')
                    assert not stage.visit(first['link'], 5)['seen'], (name, 'the port stayed open')
                first = stage.tell('start')
                assert 'link' in first, (name, first)
                met = stage.visit(first['link'])
                assert met['seen'] == expected, (name, met, stage.tell('state'))
                own = stage.connect(first['link'])
                assert own['seen'] == expected, (name, 'the program of the guest did not get in', own, stage.tell('state'))
                found[name] = dict(start=first['seconds'], page=met['seconds'], program=own['seconds'])
                print(name, found[name], flush=True)
                if name != 'only IPv6':
                    laptop = stage.tell('add')
                    assert stage.visit(laptop['link'])['seen'] == expected, (name, 'the second device did not get in')
                    stage.tell('remove', first['guest'])
                    assert not stage.visit(first['link'], 15)['seen'], (name, 'a removed device still gets in')
                    assert stage.visit(laptop['link'])['seen'] == expected, (name, 'the other device was removed too')
                    other_address(carrier=bool(network))
                    again = stage.visit(laptop['link'], 300)
                    assert again['seen'] == LATER, (name, 'the home was not found at its new address', again, stage.tell('state'))
                    found[name]['after another address'] = again['seconds']
                    print(name, found[name], flush=True)
                    assert stage.visit(laptop['link'], path='slow')['seen'] == LATER, name
                    state = stage.tell('state')
                    assert state['outdated'] == [False] and state['away'], state
                    first = laptop
                if name == 'an ordinary router':
                    # Somebody tries it at home: this router, like many others, lets nobody out and in again.
                    begun, told = time.monotonic(), []
                    while not told or told[-1][1] != 'same_address' and told[-1][0] < 60:
                        told.append((round(time.monotonic() - begun, 1), stage.why(first['link'], HOME)['state']))
                    print('asked at home after another address:', told, stage.tell('state')['events'], flush=True)
                    assert told[-1][1] == 'same_address', (name, told)
                    assert not stage.visit(first['link'], 15, space=HOME)['seen'], (name, 'the router turned somebody around after all')
                    assert stage.why(first['link'])['state'] == 'ready', (name, stage.why(first['link']))
                    stage.tell('kill')
                    again = stage.visit(first['link'], 200)
                    assert again['seen'] == LATER, ('the home did not come back after a crash', again, stage.tell('state'))
                    found[name]['after a crash of the core'] = again['seconds']
                assert stage.tell('stop')['left'] == 'gone', (name, 'the meeting point still knows the home')
                assert not stage.visit(first['link'], 10)['seen'], (name, 'the home is closed and somebody got in')
                assert stage.why(first['link'])['state'] == 'home_away', (name, stage.why(first['link']))
        with Stage(script, data, folder, home=RANDOM, away=RANDOM) as stage:
            looked, started = stage.tell('look'), stage.tell('start')
            assert (looked['meeting'], started.get('code')) == ('meeting_random',) * 2, (looked, started)
            assert stage.tell('state')['phase'] == 'stopped'
        with Stage(script, data, folder, away=RANDOM) as stage:
            first = stage.tell('start')
            assert not stage.visit(first['link'], 25)['seen'], 'these two networks were not expected to meet'
            told = stage.why(first['link'])
            assert told['state'] == 'meeting_random', told
            stage.tell('stop')
        found['networks that cannot meet'] = 'refused'
        return found
    finally:
        remove()
        shutil.rmtree(folder, ignore_errors=True)
