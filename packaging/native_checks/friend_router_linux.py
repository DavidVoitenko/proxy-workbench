#!/usr/bin/env python3
"""Sharing the internet behind a real router program, on a disposable Linux machine.

Three network namespaces play a home, its router and the internet, so no packet leaves the
machine and its own network stays as it is. The router runs miniupnpd, which most home
routers use: PCP, NAT-PMP, UPnP and the IPv6 firewall are asked by `unblock/portmap.py`, and
`unblock/friend.py` lets a guest in from the other side through the pinned core. After that
`meeting_linux.py` takes the open port away: a home behind two routers, behind the address of
its provider or with IPv6 only is found through a meeting point.

    sudo GITHUB_ACTIONS=true python3 packaging/native_checks/friend_router_linux.py --core DATA

Needs root, iproute2, nftables, openssl, curl and the miniupnpd-nftables package. DATA is a folder
where `python -m proxy_workbench.vpn_distribution` installed the core. The check refuses to
run outside GitHub Actions, stops itself after some minutes and removes everything it added.
"""
from __future__ import annotations

import http.server
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import meeting_linux

LIMIT = 360
MEETING_LIMIT = 1200                        # Some waits there are the time a meeting point keeps a lost home.
HOME, ROUTER, NET = 'pwbhome', 'pwbrouter', 'pwbnet'
# Public addresses, because the code under test looks at them. They exist only in the namespaces.
OUTSIDE, SITE, SHARED = '9.9.9.7', '9.9.9.1', '100.72.1.2'
INSIDE, HOME6, OUTSIDE6, SITE6 = '192.168.77.1', '2606:4700:77::2', '2606:4700:99::7', '2606:4700:99::1'
CHAINS = 'forward_upnp', 'prerouting_upnp', 'postrouting_upnp'
FIREWALL = '''table inet filter {
 chain forward_upnp { }
 chain prerouting_upnp { }
 chain postrouting_upnp { }
 chain forward { type filter hook forward priority 0; policy drop;
  ct state established,related accept; iifname "lan0" accept; jump forward_upnp; }
 chain prerouting { type nat hook prerouting priority -100; jump prerouting_upnp; }
 chain postrouting { type nat hook postrouting priority 100; jump postrouting_upnp;
  oifname "wan0" ip saddr 192.168.77.0/24 masquerade; }
}'''
# The permissions are the ones miniupnpd ships with: no port below 1024.
CONFIG = '''ext_ifname=wan0
listening_ip=lan0
http_port={http}
enable_upnp=yes
enable_pcp_pmp={pcp}
secure_mode=yes
uuid=5f3b6d38-6f0a-4f0e-9d0b-1a2b3c4d5e6f
upnp_table_name=filter
upnp_nat_table_name=filter
upnp_forward_chain=forward_upnp
upnp_nat_chain=prerouting_upnp
upnp_nat_postrouting_chain=postrouting_upnp
allow 1024-65535 0.0.0.0/0 1024-65535
deny 0-65535 0.0.0.0/0 0-65535
'''


def run(*command, check=True, **options):
    result = subprocess.run(command, capture_output=True, text=True, timeout=90, **options)
    if check and result.returncode:
        raise RuntimeError(f'{command[0]} failed: {result.stdout[-1500:]}{result.stderr[-1500:]}')
    return result.stdout


def within(space, *command, **options):
    return run('ip', 'netns', 'exec', space, *command, **options)


def role(space, *args, **options):
    return subprocess.Popen(['ip', 'netns', 'exec', space, sys.executable, str(Path(__file__).resolve()), *args],
                            stdout=subprocess.PIPE, text=True, **options)


def network():
    for space in (HOME, ROUTER, NET):
        run('ip', 'netns', 'add', space)
        run('ip', '-n', space, 'link', 'set', 'lo', 'up')
    for near, space, addresses in (('lan0', HOME, ('192.168.77.2/24', HOME6 + '/64')),
                                   ('wan0', NET, (SITE + '/24', SITE6 + '/64'))):
        run('ip', '-n', ROUTER, 'link', 'add', near, 'type', 'veth', 'peer', 'name', 'eth0', 'netns', space)
        run('ip', '-n', ROUTER, 'link', 'set', near, 'up')
        run('ip', '-n', space, 'link', 'set', 'eth0', 'up')
        for address in addresses:
            run('ip', '-n', space, 'address', 'add', address, 'dev', 'eth0', *(['nodad'] if ':' in address else []))
    run('ip', '-n', ROUTER, 'address', 'add', INSIDE + '/24', 'dev', 'lan0')
    run('ip', '-n', ROUTER, 'address', 'add', '2606:4700:77::1/64', 'dev', 'lan0', 'nodad')
    outside(OUTSIDE)
    within(ROUTER, 'sysctl', '-qw', 'net.ipv4.ip_forward=1', 'net.ipv6.conf.all.forwarding=1')
    within(ROUTER, 'nft', '-f', '-', input=FIREWALL)
    run('ip', '-n', HOME, 'route', 'add', 'default', 'via', INSIDE)
    # As in a real home, the IPv6 router is known by its link-local address.
    for _ in range(50):
        found = [row for row in run('ip', '-n', ROUTER, '-6', '-o', 'address', 'show', 'dev', 'lan0').split()
                 if row.startswith('fe80')]
        if found:
            break
        time.sleep(.1)
    run('ip', '-n', HOME, '-6', 'route', 'add', 'default', 'via', found[0].partition('/')[0], 'dev', 'eth0')
    run('ip', '-n', NET, '-6', 'route', 'add', '2606:4700:77::/64', 'via', OUTSIDE6)
    for space in (HOME, NET):               # `ip netns exec` shows these instead of the files in /etc.
        folder = Path('/etc/netns', space)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'hosts').write_text(f'127.0.0.1 localhost\n{SITE} cover.example site.example\n')
        (folder / 'resolv.conf').write_text('nameserver 127.0.0.1\n')


def outside(address):
    """What the provider gave to the router."""
    run('ip', '-n', ROUTER, 'address', 'flush', 'dev', 'wan0', 'scope', 'global')
    run('ip', '-n', ROUTER, 'address', 'add', address + '/24', 'dev', 'wan0')
    run('ip', '-n', ROUTER, 'address', 'add', OUTSIDE6 + '/64', 'dev', 'wan0', 'nodad')


class Router:
    """miniupnpd in the router's namespace. A new start forgets every rule."""

    def __init__(self, folder, space=ROUTER):
        self.folder, self.child, self.space = Path(folder), None, space

    def start(self, port=5000, pcp=True):
        self.stop()
        (self.folder / 'conf').write_text(CONFIG.format(http=port, pcp='yes' if pcp else 'no'))
        with open(self.folder / 'log', 'w') as log:
            self.child = subprocess.Popen(['ip', 'netns', 'exec', self.space, 'miniupnpd', '-d', '-f',
                                           str(self.folder / 'conf')], stdout=log, stderr=log)
        for _ in range(100):
            if f':{port} ' in within(self.space, 'ss', '-ltnH'):
                return
            time.sleep(.1)
        raise AssertionError('miniupnpd did not start: ' + (self.folder / 'log').read_text()[-800:])

    def stop(self):
        if self.child is not None:
            self.child.kill()               # Not politely: a power cut.
            self.child.wait()
            for chain in CHAINS:
                within(self.space, 'nft', 'flush', 'chain', 'inet', 'filter', chain)

    @staticmethod
    def rules():
        return sum(line.count('dnat') + (' accept' in line) for chain in CHAINS[:2]
                   for line in within(ROUTER, 'nft', 'list', 'chain', 'inet', 'filter', chain).splitlines())


def reach(rule, address=OUTSIDE):
    """What comes back from the internet side of one open port."""
    child = role(NET, '--probe', rule.protocol, address, str(rule.external_port))
    return child.communicate(timeout=30)[0].strip()


def probe(protocol, address, port):
    with socket.socket(socket.AF_INET6 if ':' in address else socket.AF_INET,
                       socket.SOCK_DGRAM if protocol == 'udp' else socket.SOCK_STREAM) as sock:
        sock.settimeout(3)
        try:
            sock.connect((address, int(port)))
            sock.send(b'hello')
            print(sock.recv(100).decode())
        except OSError:
            print('closed')


def echo(kind):
    """The person's computer answers on both protocols and both address families."""
    sock = socket.socket(socket.AF_INET6, kind)
    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    sock.bind(('::', 8443))
    if kind == socket.SOCK_STREAM:
        sock.listen()
    while True:
        try:
            if kind == socket.SOCK_DGRAM:
                data, peer = sock.recvfrom(100)
                sock.sendto(b'home ' + data, peer)
            else:
                with sock.accept()[0] as peer:
                    peer.sendall(b'home ' + peer.recv(100))
        except OSError:
            continue


def ports(router, folder):
    from proxy_workbench.unblock.servers import portmap

    now = [time.time()]
    for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
        threading.Thread(target=echo, args=(kind,), daemon=True).start()

    def make(*skipped):
        made = portmap.PortMap(Path(folder, 'ports.json'), timeout=6, clock=lambda: now[0])
        for name in skipped:                # So that each protocol of the router is used, not only the first.
            setattr(made, name, lambda *args, **options: None)
        return made
    wanted = [('tcp', 8443, 443), ('udp', 8443, 443)]
    assert portmap.default_gateways()[4] == INSIDE and portmap.ipv6_address() == HOME6
    for method, skipped in (('pcp', ()), ('nat-pmp', ('_pcp',)), ('upnp', ('_pcp', '_pmp'))):
        router.start()
        opened = make(*skipped)
        result = opened.open(wanted)
        assert {rule.method for rule in result.mappings} == {method} and result.address == OUTSIDE, result
        assert [reach(rule) for rule in opened.mappings] == ['home hello'] * 2, 'the port is closed: ' + method
        before = [rule.external_port for rule in opened.mappings]
        router.start(port=5999)             # A restart: no rules and another control address.
        assert [reach(rule) for rule in opened.mappings] == ['closed'] * 2
        now[0] += 301
        assert opened.renewal_due and opened.renew() == [], 'the port or the address changed'
        assert [reach(rule) for rule in opened.mappings] == ['home hello'] * 2, 'not opened again: ' + method
        assert [rule.external_port for rule in opened.mappings] == before
        if method == 'upnp':                # The application is killed, and the next start cleans up.
            assert make().recover() == 2
        else:
            assert opened.close() == (), 'the router did not confirm: ' + method
        assert [reach(rule) for rule in (opened.mappings or result.mappings)] == ['closed'] * 2
        assert router.rules() == 0 and json.loads(Path(folder, 'ports.json').read_text()) == [], method
    outside(SHARED)
    for method, skipped in (('pcp', ()), ('pinhole', ('_pcp', '_pmp'))):
        router.start()
        opened = make(*skipped)
        result = opened.open(wanted)
        assert result.notes == ('carrier_nat',) and result.address == HOME6, result
        assert [(rule.method, rule.confirmed) for rule in result.mappings] == [(method, True)] * 2, result
        assert [reach(rule, HOME6) for rule in result.mappings] == ['home hello'] * 2, 'IPv6 is closed: ' + method
        router.start(port=5999)
        assert [reach(rule, HOME6) for rule in result.mappings] == ['closed'] * 2
        assert opened.renew() == [] and [reach(rule, HOME6) for rule in result.mappings] == ['home hello'] * 2
        assert opened.close() == () and router.rules() == 0, method
        assert [reach(rule, HOME6) for rule in result.mappings] == ['closed'] * 2
    outside(OUTSIDE)


def site():
    """The internet: a TLS 1.3 site to stand behind and a page that says who asks."""
    with tempfile.TemporaryDirectory() as folder:
        run('openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes',
            '-keyout', f'{folder}/key', '-out', f'{folder}/cert', '-days', '2', '-subj', '/CN=cover.example',
            '-addext', 'subjectAltName=DNS:cover.example')
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_3
        context.load_cert_chain(f'{folder}/cert', f'{folder}/key')
    context.set_alpn_protocols(['h2', 'http/1.1'])
    listener = socket.create_server((SITE, 443))

    def serve(peer):
        try:
            with context.wrap_socket(peer, server_side=True) as secure:
                while secure.recv(4096):
                    pass
        except OSError:
            pass

    def listen():
        while True:
            threading.Thread(target=serve, args=(listener.accept()[0],), daemon=True).start()
    threading.Thread(target=listen, daemon=True).start()

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.client_address[0].encode())

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer((SITE, 80), Page)
    print('ready', flush=True)
    server.serve_forever()


def guest(data, link):
    """The guest's application on the internet side: which addresses answer through the link."""
    from proxy_workbench.unblock.nodes import links
    from proxy_workbench.unblock.connection.controller import Core, Cores

    answers = {}
    with Cores(data) as cores:
        core = Core(cores)
        try:
            core.controller.load(json.dumps({
                'mode': 'rule', 'log-level': 'silent', 'bind-address': '127.0.0.1', 'allow-lan': False,
                'proxies': [links.parse_link(link).outbound('Friend')], 'rules': ['MATCH,Friend']}).encode())
            core.listen(7890)
            for name in ('site.example', INSIDE + ':5000', OUTSIDE + ':5000'):
                answers[name] = run('curl', '-s', '-m', '15', '-x', 'socks5h://127.0.0.1:7890', f'http://{name}/',
                                    check=False)
        finally:
            core.close()
    print(json.dumps(answers))


def sharing(router, folder, data):
    from proxy_workbench.unblock.sharing import friend
    from proxy_workbench.unblock.servers import portmap

    router.start()
    now = [0]
    ports = portmap.PortMap(Path(folder, 'ports.json'), timeout=6, clock=lambda: time.time() + now[0])
    service = friend.Sharing(data, ports=ports)

    def visit(links):
        return [json.loads(role(NET, '--guest', str(data), link).communicate(timeout=90)[0]) for link in links]
    try:
        offer = service.preview(friend.Settings(cover='cover.example', guests=('One', 'Two')))
        one, two = service.start(offer['confirm'])['invites']
        # The site sees the home, and the router's own pages stay closed from both sides.
        expected = [{'site.example': OUTSIDE, INSIDE + ':5000': '', OUTSIDE + ':5000': ''}] * 2
        assert visit(one['links']) == expected, 'the guest did not get through'
        router.start(port=5999)
        now[0] = 301
        for _ in range(150):
            if router.rules() == 4:
                break
            time.sleep(.2)
        assert visit(one['links']) == expected, 'the guest did not come back after a restart of the router'
        service.revoke(one['guest'])
        assert not any(visit(one['links'])[0].values()), 'a removed guest still gets through'
        assert visit(two['links']) == expected, 'the other guest was removed too'
        assert all(row['used_total'] > 0 for row in service.state()['guests'])
    finally:
        service.stop()
    assert router.rules() == 0 and not run('pgrep', '-x', 'mihomo.*', check=False), 'something stayed'


def expired(*_):
    raise TimeoutError('the check took too long')


def home(data):
    """Everything the person's computer does."""
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(LIMIT)
    with tempfile.TemporaryDirectory() as folder:
        router, internet = Router(folder), role(NET, '--site')
        try:
            assert internet.stdout.readline() == 'ready\n'
            ports(router, folder)
            sharing(router, folder, Path(data))
        except BaseException:
            print((Path(folder) / 'log').read_text()[-3000:], file=sys.stderr)
            raise
        finally:
            router.stop()
            internet.kill()
            internet.wait()


def main():
    roles = {'--home': home, '--site': site, '--probe': probe, '--guest': guest, **meeting_linux.ROLES}
    if sys.argv[1:] and sys.argv[1] in roles:
        return roles[sys.argv[1]](*sys.argv[2:])
    if os.environ.get('GITHUB_ACTIONS') != 'true':
        raise SystemExit('This check changes the network. It runs only on a disposable GitHub Actions machine.')
    if not sys.platform.startswith('linux') or os.geteuid():
        raise SystemExit('Run it as root on Linux.')
    if len(sys.argv) != 3 or sys.argv[1] != '--core':
        raise SystemExit('Name the data folder of the core: --core DATA')
    made = not Path('/etc/netns').exists()
    try:
        network()
        code = subprocess.run(['ip', 'netns', 'exec', HOME, sys.executable, str(Path(__file__).resolve()), '--home',
                               str(Path(sys.argv[2]).resolve())], timeout=LIMIT + 60).returncode
    finally:
        for space in (HOME, ROUTER, NET):
            for number in run('ip', 'netns', 'pids', space, check=False).split():
                os.kill(int(number), signal.SIGKILL)
            run('ip', 'netns', 'del', space, check=False)
            shutil.rmtree(Path('/etc/netns', space), ignore_errors=True)
    if code:
        raise SystemExit(code)
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(MEETING_LIMIT)
    try:
        with tempfile.TemporaryDirectory() as folder:
            found = meeting_linux.check(Path(__file__).resolve(), Path(sys.argv[2]).resolve(),
                                        lambda space: Router(folder, space))
    finally:
        signal.alarm(0)
        if made:
            shutil.rmtree('/etc/netns', ignore_errors=True)
    print(json.dumps(dict(passed=['ports', 'sharing', 'meeting'], meeting=found), indent=1))


if __name__ == '__main__':
    main()
