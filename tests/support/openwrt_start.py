"""Starts the finished router package on a real OpenWrt system and looks at it from the devices of the home network.

Only for a throw-away Linux machine with Docker, as root:

    openwrt_start.py IMAGE PACKAGE [--disk DISK.img] [--old PACKAGE] [--newer PACKAGE] [--pictures FOLDER]

The workflow openwrt.yml does that. Nothing here reaches a real network:

    phone, TV, printer  --  router with OpenWrt  --  internet (a second container)

The router is a container, or with --disk a virtual machine that starts the official system from its own disk.
The "internet" is made by this file too: name servers, the list of servers signed with a key made here, a web page that
says who has opened it, and a VPN server. It writes down every packet that leaves the router, so a leak cannot hide.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import ipaddress
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[2]
ROUTER, PROVIDER = '198.51.100.2', '198.51.100.1'
ROUTER6, PROVIDER6 = '2001:db8:1::2', '2001:db8:1::1'
VPN = '203.0.113.10'
LISTS, CHECK, SITE, DOH, SITE6 = '198.18.0.20', '198.18.0.30', '198.18.0.80', '1.1.1.1', '2001:2::80'
NAMES = {'raw.githubusercontent.com': LISTS, 'raw.githack.com': LISTS, 'cdn.jsdelivr.net': LISTS, 'cp.cloudflare.com': CHECK,
         'vpn.example.com': VPN}
LAN, LAN6 = '192.168.1', '2001:db8:2:'
#: The devices at home: address, network card, the bridge they hang on. The TV gets its address from the router.
DEVICES = {'phone': (f'{LAN}.50', '02:00:00:00:00:50', 'br-l'), 'tv': (None, '02:00:00:00:00:51', 'br-l'),
           'printer': ('192.168.2.60', '02:00:00:00:00:60', 'br-p')}
#: The own server of the story. The word must never show up anywhere.
SECRET = 'own-secret-word'
OWN_LINK = f'trojan://{SECRET}@{VPN}:443?sni=vpn.example.com#%D0%94%D0%BE%D0%BC%20%F0%9F%87%B3%F0%9F%87%B1'
PACKAGE = 'luci-app-proxy-workbench'


# ---------------------------------------------------------------------------------------------- the internet of the test

def answer_dns(query, log):
    """Every name under example.com is the test page. IPv6 only for names that start with "six"."""
    labels, at = [], 12
    while query[at]:
        labels.append(query[at + 1:at + 1 + query[at]].decode('ascii'))
        at += query[at] + 1
    name, kind = '.'.join(labels).lower(), struct.unpack('!H', query[at + 1:at + 3])[0]
    log(name=name, kind=kind)
    address = NAMES.get(name) or (SITE if name.endswith('.example.com') else None)
    data = b''
    if kind == 1 and address:
        data = socket.inet_aton(address)
    elif kind == 28 and name.startswith('six'):
        data = socket.inet_pton(socket.AF_INET6, SITE6)
    record = b'\xc0\x0c' + struct.pack('!HHIH', kind, 1, 30, len(data)) + data if data else b''
    code = 0x8180 if address else 0x8183
    return query[:2] + struct.pack('!HHHHH', code, 1, bool(record), 0, 0) + query[12:at + 5] + record


def internet(folder):
    lock = threading.Lock()

    def writer(name):
        def log(**line):
            with lock, open(folder / f'{name}.log', 'a', encoding='utf-8') as file:
                file.write(json.dumps(dict(line, at=time.time())) + '\n')
        return log

    pages, doh, dns, wire = map(writer, ('pages', 'doh', 'dns', 'wire'))

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def reply(self, body, status=200, kind='text/plain'):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            if status != 204:
                self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            here = self.server.server_address[0]
            if here in (SITE, SITE6):
                pages(client=self.client_address[0], host=self.headers.get('Host'))
                self.reply(f'you came from {self.client_address[0]}\n'.encode())
            elif here == CHECK:
                if self.path.endswith('/trace'):
                    self.reply(b'fl=1\nloc=NL\ntls=TLSv1.3\n')
                else:
                    self.reply(b'', 204)
            else:
                path = folder / 'www' / self.path.rsplit('/servers/', 1)[-1].lstrip('/')
                self.reply(path.read_bytes() if path.is_file() else b'', 200 if path.is_file() else 404)

        def do_POST(self):
            query = self.rfile.read(int(self.headers['Content-Length']))
            self.reply(answer_dns(query, doh), kind='application/dns-message')

        def log_message(self, *_):
            pass

    class Server6(ThreadingHTTPServer):
        address_family = socket.AF_INET6

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / 'server.pem', folder / 'server.key')
    context.set_alpn_protocols(['http/1.1'])
    for address, port in ((SITE, 80), (SITE6, 80), (LISTS, 443), (CHECK, 443), (DOH, 443)):
        server = (Server6 if ':' in address else ThreadingHTTPServer)((address, port), Handler)
        if port == 443:
            server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=server.serve_forever, daemon=True).start()

    names = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    names.setsockopt(socket.IPPROTO_IP, 15, 1)                  # IP_FREEBIND: the cable is not there yet.
    names.bind((PROVIDER, 53))

    def serve_names():
        while True:
            query, client = names.recvfrom(4096)
            try:
                names.sendto(answer_dns(query, dns), client)
            except OSError:
                pass

    threading.Thread(target=serve_names, daemon=True).start()
    (folder / 'internet-ready').touch()

    while True:                                                 # The cable goes away when the router starts anew.
        try:
            with socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3)) as cable:
                cable.bind(('inet0', 0))
                while True:
                    frame, (_, _, direction, _, _) = cable.recvfrom(65535)
                    if direction != 4:                          # PACKET_OUTGOING is what we send ourselves.
                        line = read_frame(frame)
                        if line:
                            wire(**line)
        except OSError:
            time.sleep(0.05)


def read_frame(frame):
    kind, packet = struct.unpack('!H', frame[12:14])[0], frame[14:]
    if kind == 0x0800:
        proto, rest = packet[9], packet[(packet[0] & 15) * 4:]
        source, target = socket.inet_ntoa(packet[12:16]), socket.inet_ntoa(packet[16:20])
    elif kind == 0x86dd:
        proto, rest = packet[6], packet[40:]
        source, target = (socket.inet_ntop(socket.AF_INET6, packet[at:at + 16]) for at in (8, 24))
    else:
        return None
    answer, port = struct.unpack('!HH', rest[:4]) if proto in (6, 17) and len(rest) >= 4 else (0, 0)
    return {'proto': proto, 'source': source, 'target': target, 'port': port, 'from': answer}


# ------------------------------------------------------------------------------------------------------------ the checks

def run(*command, ok=True, timeout=60, **options):
    done = subprocess.run([str(part) for part in command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          timeout=timeout, check=False, **options)
    if ok and done.returncode:
        raise AssertionError(f'{command}: {done.returncode}\n{done.stdout}')
    return done.stdout


BOOT = r'''#!/bin/sh
# What procd does at the start of a router, without the parts that need the hardware.
for device in wan0 lan0 lan1; do
	while [ ! -e "/sys/class/net/$device" ]; do sleep 1; done
done
mkdir -p /var/run/ubus /var/lock /var/run
/sbin/ubusd &
/sbin/procd &
ubus -t 20 wait_for service
for script in /etc/rc.d/S*; do
	case "${script#/etc/rc.d/S??}" in
		boot|log|sysctl|firewall|network|dnsmasq|rpcd|uhttpd|proxy-workbench-vpn) echo "$script"; "$script" boot ;;
	esac
done
# Docker has put its own file there.
echo 'nameserver 127.0.0.1' > /etc/resolv.conf
touch /tmp/booted
while :; do sleep 1000; done
'''

NETWORK = f'''config interface 'loopback'
	option device 'lo'
	option proto 'static'
	option ipaddr '127.0.0.1'
	option netmask '255.0.0.0'

config device
	option name 'br-lan'
	option type 'bridge'
	list ports '%(lan)s'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '{LAN}.1'
	option netmask '255.255.255.0'
	option ip6addr '{LAN6}:1/64'

config interface 'rooms'
	option device '%(rooms)s'
	option proto 'static'
	option ipaddr '192.168.2.1'
	option netmask '255.255.255.0'

config interface 'wan'
	option device '%(wan)s'
	option proto 'static'
	option ipaddr '{ROUTER}'
	option netmask '255.255.255.0'
	option gateway '{PROVIDER}'
	option dns '{PROVIDER}'

config interface 'wan6'
	option device '%(wan)s'
	option proto 'static'
	option ip6addr '{ROUTER6}/64'
	option ip6gw '{PROVIDER6}'
'''

SYSTEM = '''config system
	option hostname 'OpenWrt'
	option timezone 'UTC'
'''


class Home:
    def __init__(self, image, package, folder):
        self.image, self.package, self.folder = image, package, folder
        self.count = 0

    # ---- making it

    def make_files(self):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.x509.oid import NameOID
        sys.path.insert(0, str(ROOT))
        from proxy_workbench.unblock.nodes import signed_list

        now = datetime.datetime.now(datetime.timezone.utc)

        def certificate(name, key, issuer, issuer_key, *extensions):
            made = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer).public_key(key.public_key())
                    .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                    .not_valid_after(now + datetime.timedelta(days=30)))
            for extension, critical in extensions:
                made = made.add_extension(extension, critical)
            return made.sign(issuer_key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)

        def name(text):
            return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])

        root_key, key = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
        (self.folder / 'root.crt').write_bytes(certificate(name('Test root'), root_key, name('Test root'), root_key,
                                                           (x509.BasicConstraints(ca=True, path_length=None), True)))
        hosts = x509.SubjectAlternativeName([*map(x509.DNSName, NAMES), x509.IPAddress(ipaddress.ip_address(DOH))])
        (self.folder / 'server.pem').write_bytes(certificate(name('Test server'), key, name('Test root'), root_key,
                                                             (x509.BasicConstraints(ca=False, path_length=None), True), (hosts, False)))
        (self.folder / 'server.key').write_bytes(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))

        signer = Ed25519PrivateKey.generate()
        (self.folder / 'list-key.pem').write_bytes(signer.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
        # The first server does not answer, the second one cannot be used by this package.
        body = (f'trojan://test@{VPN}:444?sni=vpn.example.com#DE%20Gone\n'
                f'vless://11111111-2222-3333-4444-555555555555@{VPN}:443?security=tls&type=grpc#DE%20Other\n'
                f'trojan://test@{VPN}:443?sni=vpn.example.com#DE%20Works\n').encode()
        (self.folder / 'www').mkdir()
        (self.folder / 'www/fresh.txt').write_bytes(
            signed_list.head('fresh.txt', body, now.strftime('%Y-%m-%dT%H:%M:%SZ'), signer.sign) + body)
        (self.folder / 'vpn.json').write_text(json.dumps({
            'log': {'level': 'warn'},
            'dns': {'servers': [{'type': 'udp', 'tag': 'names', 'server': PROVIDER}]},
            'inbounds': [{'type': 'trojan', 'listen': VPN, 'listen_port': 443, 'users': [{'password': 'test'}, {'password': SECRET}],
                          'tls': {'enabled': True, 'certificate_path': '/test/server.pem', 'key_path': '/test/server.key'}}],
            'outbounds': [{'type': 'direct', 'inet4_bind_address': VPN}],
            'route': {'default_domain_resolver': 'names'}}))
        (self.folder / 'boot').write_text(BOOT)
        (self.folder / 'boot').chmod(0o755)
        (self.folder / 'system').write_text(SYSTEM)

    def start(self):
        run('modprobe', 'tun')
        run('docker', 'run', '-d', *self.container_options(), '-v', f'{self.folder}:/test:ro', '--name', 'internet', self.image, '/bin/sh', '-c',
            'while :; do sleep 1000; done')
        # Every cable of the home ends at a bridge of this machine. Docker would filter what goes over them.
        run('sh', '-c', 'for f in /proc/sys/net/bridge/bridge-nf-call-*; do [ ! -e "$f" ] || echo 0 > "$f"; done')
        for bridge in ('br-w', 'br-l', 'br-p'):
            run('ip', 'link', 'add', bridge, 'type', 'bridge', 'mcast_snooping', '0')
            run('ip', 'link', 'set', bridge, 'up')
        for name, (_, card, bridge) in DEVICES.items():
            run('ip', 'netns', 'add', name)
            Path(f'/etc/netns/{name}').mkdir(parents=True, exist_ok=True)
            Path(f'/etc/netns/{name}/resolv.conf').write_text(f'nameserver {LAN}.1\n')
            run('ip', '-n', name, 'link', 'set', 'lo', 'up')
            self.cable(f'{name}0', name, bridge, card)
        inet = self.inside('internet')
        self.cable('inet0', inet[2], 'br-w')
        run(*inet, 'ip', 'addr', 'add', f'{PROVIDER}/24', 'dev', 'inet0')
        run(*inet, 'ip', '-6', 'addr', 'add', f'{PROVIDER6}/64', 'dev', 'inet0', 'nodad')
        run(*inet, 'ip', 'link', 'set', 'inet0', 'up')
        run(*inet, 'ip', '-6', 'route', 'add', f'{LAN6}:/64', 'via', ROUTER6)
        for address in (VPN, LISTS, CHECK, SITE, DOH):
            run(*inet, 'ip', 'addr', 'add', f'{address}/32', 'dev', 'lo')
        run(*inet, 'ip', '-6', 'addr', 'add', f'{SITE6}/128', 'dev', 'lo', 'nodad')
        run(*inet, 'ip', 'link', 'set', 'lo', 'up')
        for name, (address, _, _) in DEVICES.items():
            run('ip', '-n', name, 'link', 'set', f'{name}0', 'up')
            if address:
                run('ip', '-n', name, 'addr', 'add', f'{address}/24', 'dev', f'{name}0')
                run('ip', '-n', name, 'route', 'add', 'default', 'via', address.rsplit('.', 1)[0] + '.1')
            assert DEVICES[name][1] in run('ip', '-n', name, 'link', 'show', f'{name}0'), f'{name} has another card'
        for name, last in (('phone', 50), ('tv', 51)):
            # One address for each, so that the pages know them. The router offers others.
            run('ip', 'netns', 'exec', name, 'sysctl', '-qw', f'net.ipv6.conf.{name}0.accept_ra=0')
            run('ip', '-n', name, '-6', 'addr', 'add', f'{LAN6}:{last}/64', 'dev', f'{name}0', 'nodad')
            run('ip', '-n', name, '-6', 'route', 'add', 'default', 'via', f'{LAN6}:1')
        log = open(self.folder / 'internet.out', 'w', encoding='utf-8')
        subprocess.Popen([*inet, sys.executable, __file__, 'internet', str(self.folder)], stdout=log, stderr=log)
        for home in ('phone', 'printer'):
            subprocess.Popen(['ip', 'netns', 'exec', home, sys.executable, '-m', 'http.server', '8000', '--bind', '::', '--directory',
                              str(self.folder / 'www')], stdout=log, stderr=log)
        subprocess.Popen(['ip', 'netns', 'exec', 'printer', sys.executable, __file__, 'printer'], stdout=log, stderr=log)
        self.wait('the internet of the test', lambda: (self.folder / 'internet-ready').exists(), 20)
        self.start_router()

    @staticmethod
    def container_options():
        return ('--privileged', '--network', 'none', '--sysctl', 'net.ipv6.conf.all.disable_ipv6=0',
                '--sysctl', 'net.ipv6.conf.default.disable_ipv6=0',
                # OpenWrt leaves the check of the way back switched off, the machine of the test switches it on.
                '--sysctl', 'net.ipv4.conf.all.rp_filter=0', '--sysctl', 'net.ipv4.conf.default.rp_filter=0')

    @staticmethod
    def cable(end, place, bridge, card=None):
        """From a bridge into a namespace: its name or the number of a process there."""
        run('ip', 'link', 'del', f'h-{end}', ok=False)              # The old cable may still hang there.
        # The address belongs to the birth of the card. Later this machine may have given it one of its own (udev).
        run('ip', 'link', 'add', f'h-{end}', 'type', 'veth', 'peer', 'name', end, *(('address', card) if card else ()))
        run('ip', 'link', 'set', f'h-{end}', 'master', bridge, 'up')
        run('ip', 'link', 'set', end, 'netns', place)

    def inside(self, container):
        pid = run('docker', 'inspect', '-f', '{{.State.Pid}}', container).strip()
        return 'nsenter', '-t', pid, '-n'

    # ---- the router, here as a container

    def start_router(self):
        # A folder in memory for /tmp and /var, so it is empty after every start like on a router.
        run('docker', 'create', *self.container_options(), '-v', f'{self.folder}:/test:ro', '--name', 'router', '--init',
            '--tmpfs', '/tmp:exec,mode=1777', self.image, '/test/boot')
        (self.folder / 'network').write_text(NETWORK % {'wan': 'wan0', 'lan': 'lan0', 'rooms': 'lan1'})
        # A container has no board, and without this file the router gives no addresses to the devices at home.
        (self.folder / 'board').write_text(json.dumps({'model': {'id': 'container', 'name': 'container'}, 'network': {
            'lan': {'device': 'lan0', 'protocol': 'static'}, 'wan': {'device': 'wan0', 'protocol': 'dhcp'}}}))
        for source, target in (('network', '/etc/config/network'), ('system', '/etc/config/system'), ('board', '/etc/board.json'),
                               ('root.crt', '/etc/ssl/certs/test-root.crt')):
            run('docker', 'cp', self.folder / source, f'router:{target}')
        run('docker', 'start', 'router')
        self.plug()

    def plug(self):
        """After every start the router has new, empty sockets, so all cables are plugged in again."""
        router = self.inside('router')[2]
        for end, bridge in (('lan0', 'br-l'), ('lan1', 'br-p'), ('wan0', 'br-w')):
            self.cable(end, router, bridge)
        self.wait('the start of the router', lambda: 'booted' in self.router('ls /tmp'), 60)
        self.names_ready()

    def names_ready(self):
        self.wait('the names of the home', lambda: 'cgi-bin/luci' in run(
            'ip', 'netns', 'exec', 'phone', 'curl', '-sS', '-m', '3', 'http://openwrt.lan/', ok=False), 90)

    def new_start(self):
        run('docker', 'restart', '-t', '1', 'router')
        assert 'state.json' not in self.router('ls /tmp/run/proxy-workbench-vpn 2>&1', ok=False)
        self.plug()

    @staticmethod
    def router(script, ok=True, timeout=60):
        return run('docker', 'exec', 'router', '/bin/sh', '-c', script, ok=ok, timeout=timeout)

    def bring(self, source, target):
        """A file of the test into the router."""
        run('docker', 'exec', '-i', 'router', '/bin/sh', '-c', f'cat > {target}', stdin=open(source, 'rb'))

    def stop_router(self):
        run('docker', 'rm', '-f', 'router', ok=False)

    def own_words(self):
        print(run('docker', 'logs', '--tail', '80', 'router', ok=False))

    # ---- looking at it

    @staticmethod
    def wait(what, ready, seconds):
        began = time.time()
        while time.time() - began < seconds:
            if ready():
                print(f'  {what}: {time.time() - began:.1f} s', flush=True)
                return
            time.sleep(0.3)
        raise AssertionError(f'{what}: not within {seconds} seconds')

    def page(self, name='a', *options, device='phone', seconds=6):
        """Opens the test page. Every time under a new name, so that no memory of names can help."""
        self.count += 1
        return run('ip', 'netns', 'exec', device, 'curl', '-sS', '-m', seconds, *options,
                   f'http://{name}{"-tv" if device == "tv" else ""}{self.count}.example.com/', ok=False)

    def opens(self, client, *options, **more):
        got = self.page(*options, **more)
        assert got == f'you came from {client}\n', f'expected {client}, got: {got}'

    def blocked(self, *options, **more):
        got = self.page(*options, **more)
        assert 'curl:' in got and 'you came' not in got, f'must be blocked: {got}'

    def home_works(self):
        phone = 'ip', 'netns', 'exec', 'phone', 'curl', '-sS', '-m', '6'
        login = run(*phone, f'http://{LAN}.1/cgi-bin/luci/')
        assert 'luci_password' in login, login
        assert 'cgi-bin/luci' in run(*phone, 'http://openwrt.lan/')                      # The router answers names of the home.
        assert 'fresh.txt' in run(*phone, 'http://192.168.2.60:8000/')                    # Another device behind the router.
        assert 'signed' in self.router(f'uclient-fetch -q -T 6 -O - http://{LAN}.50:8000/fresh.txt')

    def status(self):
        return json.loads(self.router('ubus -t 20 call luci.proxy_workbench status'))

    def state(self):
        runtime = self.status()['runtime']
        return runtime['state'], runtime['error']

    def wait_state(self, state, seconds, errors=None):
        seen = []

        def ready():
            now = self.state()
            if not seen or seen[-1] != now:
                seen.append(now)
            return now[0] == state and (errors is None or now[1] in errors)
        try:
            self.wait(f'state {state}', ready, seconds)
        finally:
            print(f'  states: {seen}', flush=True)
        return seen

    def log(self, name, since=0):
        path = self.folder / f'{name}.log'
        lines = map(json.loads, path.read_text().splitlines()) if path.exists() else ()
        return [line for line in lines if line['at'] >= since]

    def nothing_leaked(self, since, *allowed, tv=False, answers=False):
        """All that left the router. The rest is talk between neighbours about their addresses. With `tv` the TV goes directly:
        its pages and names have "-tv" in them, so everything else still counts. With `answers` the opened ports answer."""
        time.sleep(0.5)
        allowed = {(VPN, 443), *allowed, *(((SITE, 80), (SITE6, 80), (PROVIDER, 53)) if tv else ())}
        lines = [line for line in self.log('wire', since) if (line['target'], line['port']) not in allowed
                 and not (answers and line['from'] in (80, 8000, 8080) and line['target'] in (SITE, SITE6))
                 and not (line['proto'] in (0, 58) and line['target'].startswith(('ff02:', 'fe80:', PROVIDER6)))
                 and not line['target'].startswith('224.0.0.')]
        assert not lines, f'left the router: {lines[:20]}'
        pages = [line for line in self.log('pages', since) if line['client'] != VPN and not (tv and '-tv' in line['host'])]
        assert not pages, f'opened around the VPN: {pages[:5]}'
        names = {line['name'] for line in self.log('dns', since)} - set(NAMES)
        names = {name for name in names if not (tv and '-tv' in name)}
        assert not names, f'names of the home asked in the open: {names}'

    def reached(self):
        """Who knocks from the internet: a port that leads to the phone, a port of the router itself, and both over IPv6."""
        inet = self.inside('internet')
        return [word in run(*inet, 'curl', '-sS', '-m', '4', '--interface', source, url, ok=False) for word, source, url in (
            ('fresh.txt', SITE, f'http://{ROUTER}:8080/'), ('cgi-bin/luci', SITE, f'http://{ROUTER}/'),
            ('fresh.txt', SITE6, f'http://[{LAN6}:50]:8000/'), ('cgi-bin/luci', SITE6, f'http://[{ROUTER6}]/'))]

    def lease(self, name, device):
        """The TV asks the router for an address and says its name, as every device does."""
        # Without an address of its own the device has no way back to the router, and Linux would drop the answer.
        run('ip', 'netns', 'exec', device, 'sysctl', '-qw', 'net.ipv4.conf.all.rp_filter=0', f'net.ipv4.conf.{device}0.rp_filter=0')
        address = run('ip', 'netns', 'exec', device, sys.executable, __file__, 'lease', f'{device}0', DEVICES[device][1], name).strip()
        run('ip', '-n', device, '-4', 'addr', 'flush', 'dev', f'{device}0')
        run('ip', '-n', device, 'addr', 'add', f'{address}/24', 'dev', f'{device}0')
        run('ip', '-n', device, 'route', 'replace', 'default', 'via', f'{LAN}.1')

    def call(self, method, **params):
        """The same way as the page in a browser: over HTTP, with a session, and under the rights that it has there."""
        def post(session, *what):
            body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'call', 'params': [session, *what]})
            out = run('ip', 'netns', 'exec', 'phone', 'curl', '-sS', '-m', '40', '--data-binary', '@-', f'http://{LAN}.1/ubus', input=body)
            result = json.loads(out).get('result')
            assert result and result[0] == 0, f'{what[:2]}: {out}'
            return result[1]
        session = post('0' * 32, 'session', 'login', {'username': 'root', 'password': ''})['ubus_rpc_session']
        return post(session, 'luci.proxy_workbench', method, params)

    def rules(self):
        """The firewall without counters, the routing rules and the routes."""
        text = self.router('nft -s -t list ruleset; for f in -4 -6; do ip $f rule; ip $f route show table all | sort; done; '
                           'uci show firewall; uci show network; ip -o link | cut -d: -f2 | cut -d@ -f1')
        # The bridge of the home has a new card in the container after every start, and so a new address of its own.
        return '\n'.join(line.split(' expires')[0].rstrip() for line in text.splitlines() if not line.startswith('local fe80:'))

    def same_rules(self, before):
        import difflib
        now = self.rules()
        assert now == before, '\n'.join(difflib.unified_diff(before.splitlines(), now.splitlines(), 'before', 'after', lineterm=''))

    def vpn_server(self, on):
        if on:
            run('docker', 'exec', '-d', 'internet', '/bin/sh', '-c', 'exec sing-box run -c /test/vpn.json >> /tmp/vpn.log 2>&1')
        else:
            run('docker', 'exec', 'internet', 'killall', '-9', 'sing-box')

    def silence(self, on):
        """The server takes every packet and says nothing, not even that nobody is there."""
        run('docker', 'exec', 'internet', 'nft', 'add table inet silent; add chain inet silent in { type filter hook input priority 0; }; '
            f'add rule inet silent in ip daddr {VPN} tcp dport 443 drop' if on else 'delete table inet silent')

    def connect(self):
        answer = self.call('connect', country='auto', kill_switch=True, core='auto')
        assert answer['ok'] and answer['status']['runtime']['state'] == 'connecting', answer

    def tunnel_works(self):
        assert 'pwb0' in self.router('ip -o link show dev pwb0 up')
        assert 'default dev pwb0' in self.router('ip route show table 105')
        self.opens(VPN)
        self.home_works()

    # ---- the package

    def bring_package(self, package):
        self.bring(package, f'/tmp/{package.name}')

    def put_in(self, package):
        self.bring_package(package)
        if package.suffix == '.ipk':
            print(self.router(f'opkg install /tmp/{package.name}', timeout=120))
        else:
            print(self.router(f'apk add --no-network --allow-untrusted /tmp/{package.name}', timeout=120))
        self.router('ubus -t 20 wait_for luci.proxy_workbench')
        self.bring(self.folder / 'list-key.pem', '/usr/share/proxy-workbench-vpn/keys/test.pem')

    def take_out(self):
        self.router('rm /usr/share/proxy-workbench-vpn/keys/test.pem')
        print(self.router(f'opkg remove {PACKAGE}' if self.package.suffix == '.ipk' else f'apk del --no-network {PACKAGE}', timeout=120))

    def work_of_the_watcher(self, seconds=30):
        """Processor time of the watcher in thousandths of the time that has passed."""
        script = ("""pid=$(ubus call service list '{"name":"proxy-workbench-vpn"}' | jsonfilter -e '@["proxy-workbench-vpn"].instances.watch.pid'); """
                  """awk '{ print $14 + $15 + $16 + $17 }' /proc/$pid/stat""")
        before = int(self.router(script))
        time.sleep(seconds)
        return (int(self.router(script)) - before) * 10 / seconds

    # ---- the story

    def story(self):
        print('Before the package', flush=True)
        self.router("""uci add_list firewall.@zone[0].network=rooms
            uci set firewall.opened=redirect; uci set firewall.opened.src=wan; uci set firewall.opened.dest=lan
            uci set firewall.opened.proto=tcp; uci set firewall.opened.src_dport=8080
            uci set firewall.opened.dest_ip=%s.50; uci set firewall.opened.dest_port=8000
            uci set firewall.login=rule; uci set firewall.login.src=wan; uci set firewall.login.proto=tcp
            uci set firewall.login.dest_port=80; uci set firewall.login.target=ACCEPT
            uci set firewall.six=rule; uci set firewall.six.src=wan; uci set firewall.six.dest=lan; uci set firewall.six.proto=tcp
            uci set firewall.six.family=ipv6; uci set firewall.six.dest_port=8000; uci set firewall.six.target=ACCEPT
            uci commit firewall; /etc/init.d/firewall restart""" % LAN)
        self.lease('living-room-tv', 'tv')
        self.home_works()
        for device in ('phone', 'tv', 'printer'):
            self.opens(ROUTER, device=device)
        self.opens(f'{LAN6}:50', 'six', '-6')
        assert self.reached() == [True] * 4, self.reached()
        self.router('sleep 1')
        before = self.rules()

        if self.old:
            print('The version before this one is connected and gets the update', flush=True)
            self.put_in(self.old)
            self.vpn_server(True)
            self.connect()
            self.wait_state('connected', 120)
            self.router('uci set proxy_workbench_vpn.main.core=sing-box; uci commit proxy_workbench_vpn')
            old_work = self.work_of_the_watcher()
            self.put_in(self.package)
            self.wait_state('connected', 180)
            self.tunnel_works()
            assert self.router('uci get proxy_workbench_vpn.main.core').strip() == 'sing-box'
            assert self.reached() == [False] * 4, 'an update must not open anything by itself'
            time.sleep(20)                                      # Nobody looks at the page any more.
            work = self.work_of_the_watcher()
            print(f'  work of the watcher, thousandths of one processor: {old_work:.1f} before, {work:.1f} now', flush=True)
            assert work <= old_work * 2 + 3, 'the watcher must not load the router'
            self.call('disconnect')
            self.router('uci set proxy_workbench_vpn.main.core=auto; uci commit proxy_workbench_vpn')
            self.vpn_server(False)
            self.same_rules(before)
        else:
            print('Installation', flush=True)
            self.put_in(self.package)
        assert self.status()['enabled'] is False and self.state() == ('disconnected', '')
        self.same_rules(before)
        word = self.router('''ucode -l core=luci.core -e 'core.load_catalog("ru", "/usr/lib/lua/luci/i18n"); '''
                           '''core.change_catalog("ru"); print(core.translate("Connect"))' ''')
        assert word == 'Подключить', word

        print('No server answers: an error, and everything stays as it was', flush=True)
        self.connect()
        self.wait_state('error', 90, ['no_working_server'])
        self.same_rules(before)
        self.opens(ROUTER)

        print('Connection', flush=True)
        self.vpn_server(True)
        self.connect()
        self.wait_state('connected', 90)
        status = self.status()
        assert status['enabled'] and status['firewall'] == 'active' and status['runtime']['server_label'] == 'DE Works', status
        time.sleep(2)
        since = time.time()
        self.tunnel_works()
        for device in ('tv', 'printer'):
            self.opens(VPN, device=device)
        self.blocked('six', '-6')                               # The server has no IPv6, and nothing goes around it.
        self.opens(VPN, 'six')                                  # A name with both kinds of addresses still opens.
        assert self.log('doh', since), 'names must be asked through the tunnel'
        assert self.reached() == [False] * 4, self.reached()
        self.nothing_leaked(since)

        print('The opened ports answer when the owner wants it', flush=True)
        assert status['ports'] == {'open': False, 'count': 3}, status['ports']
        assert self.call('set_options', open_ports=True)['status']['ports']['open'] is True
        self.wait('the opened ports', lambda: self.reached() == [True] * 4, 20)
        self.tunnel_works()
        self.nothing_leaked(since, answers=True)

        print('The TV goes directly, everything else through the VPN', flush=True)
        tv = next(one for one in self.call('devices')['devices'] if one['mac'] == DEVICES['tv'][1])
        assert (tv['name'], tv['home'], tv['direct']) == ('living-room-tv', True, False), tv
        answer = self.call('set_device', mac=tv['mac'], direct=True, name=tv['name'])
        assert answer['ok'] and [one['mac'] for one in answer['devices'] if one['direct']] == [tv['mac']], answer
        self.wait('the TV goes directly', lambda: 'you came from ' + ROUTER in self.page(device='tv', seconds=3), 20)
        time.sleep(1)
        since = time.time()
        self.opens(ROUTER, device='tv')
        self.opens(f'{LAN6}:51', 'six', '-6', device='tv')
        assert self.log('dns', since) and all('-tv' in line['name'] for line in self.log('dns', since))
        assert 'cgi-bin/luci' in run('ip', 'netns', 'exec', 'tv', 'curl', '-sS', '-m', '6', 'http://openwrt.lan/')
        self.tunnel_works()
        self.opens(VPN, device='printer')
        self.blocked('six', '-6')
        self.nothing_leaked(since, tv=True, answers=True)

        print('A new start of the firewall', flush=True)
        self.router('/etc/init.d/firewall restart')
        self.tunnel_works()
        self.opens(ROUTER, device='tv')
        assert self.reached() == [True] * 4, self.reached()
        self.nothing_leaked(since, tv=True, answers=True)

        print('The core is killed and cannot start', flush=True)
        self.router('mv /usr/bin/sing-box /usr/bin/away; killall -9 sing-box')
        time.sleep(0.3)
        assert self.state() == ('reconnecting', 'tunnel_down'), self.state()
        for _ in range(3):
            self.blocked(seconds=3)
        self.blocked('six', '-6', seconds=3)
        self.blocked(device='printer', seconds=3)
        self.opens(ROUTER, device='tv')
        assert self.reached() == [True] * 4, self.reached()
        self.home_works()
        assert self.state() == ('reconnecting', 'tunnel_down'), self.state()
        self.router('mv /usr/bin/away /usr/bin/sing-box')
        self.wait_state('connected', 60)
        self.tunnel_works()
        self.nothing_leaked(since, tv=True, answers=True)

        print('The core is killed and procd starts it again', flush=True)
        self.router('killall -9 sing-box')
        self.wait_state('connected', 60)
        self.wait('page through the tunnel', lambda: 'you came from ' + VPN in self.page(), 30)
        self.tunnel_works()
        self.nothing_leaked(since, tv=True, answers=True)

        for how, away in (('refuses', lambda on: self.vpn_server(not on)), ('is silent', self.silence)):
            print(f'The server {how} while a phone is in use, and comes back', flush=True)
            time.sleep(16)                                      # Nobody has looked at the page for a while.
            with self.busy_phone():
                away(True)
                began = time.time()
                # Without asking for the state: that would count as somebody who looks at the page.
                self.wait('the page knows it', lambda: '"reconnecting"' in self.router('cat /tmp/run/proxy-workbench-vpn/state.json'), 40)
                took = time.time() - began
            assert took < 25, f'{took:.0f} seconds are too long'
            self.blocked(seconds=3)
            self.opens(ROUTER, device='tv')
            away(False)
            self.wait_state('connected', 120)
            self.tunnel_works()
            self.nothing_leaked(since, (VPN, 444), (LISTS, 443), tv=True, answers=True)     # A new search may have begun.

        print('Without the protection the home has internet while the core is down', flush=True)
        self.call('set_options', kill_switch=False)
        self.router('mv /usr/bin/sing-box /usr/bin/away; killall -9 sing-box')
        self.wait('page without the VPN', lambda: 'you came from ' + ROUTER in self.page(seconds=3), 30)
        assert self.state() == ('reconnecting', 'tunnel_down'), self.state()
        self.call('set_options', kill_switch=True)
        self.wait('protection', lambda: 'curl:' in self.page(seconds=3), 30)
        self.router('mv /usr/bin/away /usr/bin/sing-box')
        self.wait_state('connected', 90)
        time.sleep(2)

        print('A new start of the service', flush=True)
        since = time.time()
        with self.busy_phone(), self.open_lines():
            self.router('/etc/init.d/proxy-workbench-vpn restart')
            self.wait_state('connected', 60)
        self.tunnel_works()
        self.nothing_leaked(since, tv=True, answers=True)

        if self.newer:
            print('A newer version of the package while the phone is in use', flush=True)
            since = time.time()
            with self.busy_phone(), self.open_lines():
                self.put_in(self.newer)
                self.wait_state('connected', 120)
            self.tunnel_works()
            self.opens(ROUTER, device='tv')
            self.nothing_leaked(since, (VPN, 444), (LISTS, 443), tv=True, answers=True)

        print('A new start of the router', flush=True)
        since = time.time()
        with self.busy_phone():
            self.new_start()
            self.router('ubus -t 20 wait_for luci.proxy_workbench')
            assert self.state()[0] in ('connecting', 'reconnecting', 'connected'), self.state()
            self.wait_state('connected', 180)
        self.lease('living-room-tv', 'tv')
        self.tunnel_works()
        self.opens(ROUTER, device='tv')
        assert self.reached() == [True] * 4, self.reached()
        self.nothing_leaked(since, (VPN, 444), (LISTS, 443), tv=True, answers=True)

        self.own_server(since)

        print('The TV goes through the VPN again, and the ports are closed', flush=True)
        self.call('set_device', mac=tv['mac'], direct=False, name='')
        self.call('set_options', open_ports=False)
        self.wait('the TV goes through the VPN', lambda: 'you came from ' + VPN in self.page(device='tv', seconds=3), 30)
        since = time.time() + 1
        time.sleep(1)
        self.opens(VPN, device='tv')
        assert self.reached() == [False] * 4, self.reached()
        self.nothing_leaked(since)

        if self.pictures:
            print('The page in a browser', flush=True)
            self.look()

        print('Disconnection', flush=True)
        self.call('disconnect')
        assert self.status()['enabled'] is False and self.state() == ('disconnected', '')
        assert self.call('forget_server')['ok'] is True
        self.same_rules(before)
        self.wait('page without the VPN', lambda: 'you came from ' + ROUTER in self.page(), 20)
        self.opens(f'{LAN6}:50', 'six', '-6')
        assert self.reached() == [True] * 4, self.reached()

        print('Removal while the VPN is on', flush=True)
        self.connect()
        self.wait_state('connected', 90)
        self.tunnel_works()
        self.take_out()
        self.wait('the end of the core', lambda: 'sing-box' not in self.router('ps w'), 10)
        self.same_rules(before)
        self.wait('page without the VPN', lambda: 'you came from ' + ROUTER in self.page(), 20)
        self.home_works()
        left = self.router("find /etc /usr /tmp /www -name '*proxy-workbench*' -o -name '*proxy_workbench*'").split()
        # The package manager keeps settings that the owner has changed, but the VPN is off in them.
        allowed = {'/etc/config/proxy_workbench_vpn', '/tmp/.uci/proxy_workbench_vpn',
                   *(f'/tmp/{package.name}' for package in (self.old, self.package, self.newer) if package)}
        assert set(left) <= allowed, left
        if '/etc/config/proxy_workbench_vpn' in left:
            assert self.router('uci get proxy_workbench_vpn.main.enabled').strip() == '0'

    def own_server(self, since):
        print('An own server: the check beside the VPN that is on, then the change to it', flush=True)
        # Looks at the arguments of all programs again and again. The word itself comes from a file.
        (self.folder / 'word').write_text(SECRET + '\n')
        self.bring(self.folder / 'word', '/etc/word-of-the-test')
        self.router("""(while [ ! -e /tmp/enough ]; do cat /proc/[0-9]*/cmdline 2>/dev/null | tr '\\0' '\\n'; done |
            grep -F -f /etc/word-of-the-test > /tmp/seen) >/dev/null 2>&1 </dev/null &""")
        since = time.time()
        answer = self.call('check_server', links='trojan://x@192.168.1.1:443#Home')
        assert answer['status']['own']['check']['error'] == 'link_home', answer
        answer = self.call('check_server', links=OWN_LINK)
        check = answer['status']['own']['check']
        assert answer['ok'] and check['state'] == 'checking' and check['servers'] == [
            {'name': 'Дом \U0001F1F3\U0001F1F1', 'address': f'{VPN}:443', 'type': 'trojan', 'error': ''}], check
        self.opens(VPN)                                         # The VPN goes on meanwhile.
        self.wait('the answer of the server', lambda: self.status()['own']['check']['state'] == 'works', 60)
        assert self.status()['own']['check']['country'] == 'NL' and self.status()['own']['saved'] is False
        with self.open_lines():
            assert self.call('use_server')['ok'] is True
            self.wait_state('connected', 120)
        status = self.status()
        assert (status['runtime']['source'], status['runtime']['server_label']) == ('own', 'Дом \U0001F1F3\U0001F1F1'), status
        assert status['own']['saved'] is True and status['own']['check'] is None, status
        self.tunnel_works()
        self.opens(ROUTER, device='tv')
        self.nothing_leaked(since, tv=True, answers=True)

        print('The own server goes away: no stranger takes its place', flush=True)
        since = time.time()
        self.vpn_server(False)
        self.wait_state('reconnecting', 180, ['own_no_answer'])
        time.sleep(5)
        self.blocked(seconds=3)
        assert not [line for line in self.log('wire', since) if (line['target'], line['port']) in ((LISTS, 443), (VPN, 444))]
        self.vpn_server(True)
        self.wait_state('connected', 120)
        self.tunnel_works()
        self.nothing_leaked(since, tv=True, answers=True)

        print('The link of the own server is in no list of programs, no log and no open file', flush=True)
        self.router('touch /tmp/enough; sleep 1')
        seen = self.router('cat /tmp/seen')
        assert not seen, f'{len(seen.splitlines())} times in the arguments of a program:\n' + seen.replace(SECRET, '***')
        assert SECRET not in self.router('logread; cat /tmp/run/proxy-workbench-vpn/state.json; proxy-workbench-vpn status') + json.dumps(self.call('status'))
        places = self.router("find /etc /root /tmp /usr /www -type f -exec grep -l -F -f /etc/word-of-the-test {} ';' 2>/dev/null; true")
        places = set(places.split()) - {'/etc/word-of-the-test'}
        assert places == {'/etc/proxy-workbench-vpn/own-server', '/tmp/run/proxy-workbench-vpn/config.json'}, places
        rights = self.router('ls -ln /etc/proxy-workbench-vpn/own-server /tmp/run/proxy-workbench-vpn/config.json')
        assert rights.count('-rw-------') == 2, rights
        self.router('rm -f /tmp/enough /tmp/seen')

    def look(self):
        """The page as people see it: in a browser of a device at home, in English on a computer and in Russian on a phone."""
        pictures = Path(self.pictures)
        pictures.mkdir(parents=True, exist_ok=True)
        self.router("uci set luci.languages.ru='Russian'; uci commit luci")
        print(run('ip', 'netns', 'exec', 'phone', sys.executable, Path(__file__).with_name('openwrt_page.py'), f'http://{LAN}.1', pictures, timeout=300))

    def busy_phone(self):
        return BusyPhone(self)

    @contextlib.contextmanager
    def open_lines(self):
        """Two connections that stay open at home: from the phone to the router and through it to the printer."""
        client = subprocess.Popen(['ip', 'netns', 'exec', 'phone', sys.executable, __file__, 'lines'], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert client.stdout.readline() == 'open\n'
        try:
            yield
        finally:
            said = client.communicate('\n', timeout=30)[0]
        assert said == 'whole\n', f'a connection at home has broken: {said}'

    def trouble(self):
        print(self.router('''cat /tmp/run/proxy-workbench-vpn/state.json; ls -la /tmp/run/proxy-workbench-vpn /etc/rc.d; ps w
            ip neigh; ip -4 rule; ip -4 route show table all; ip -6 rule; ip -6 route show table all; ip addr
            nft list ruleset; cat /tmp/resolv.conf.d/resolv.conf.auto; ubus call service list | grep -A40 proxy-workbench
            logread | tail -n 80''', ok=False))
        print(run('docker', 'exec', 'internet', 'tail', '-n', '30', '/tmp/vpn.log', ok=False))
        # The same by hand and with a loud log.
        print(self.router(f'''/etc/init.d/proxy-workbench-vpn stop; cd /tmp
            /usr/libexec/proxy-workbench-vpn/config-gen.sh sing-box 'trojan://test@{VPN}:443?sni=vpn.example.com#x' 10809 pwbtest 0x100 /tmp/loud.json
            sed -i s/fatal/debug/ /tmp/loud.json; sing-box run -c /tmp/loud.json > /tmp/loud.log 2>&1 &
            sleep 4; url=https://cp.cloudflare.com/generate_204
            uclient-fetch -T 8 -O /dev/null $url; echo "directly: $?"
            http_proxy=http://127.0.0.1:10809 https_proxy=http://127.0.0.1:10809 uclient-fetch -T 8 -O /dev/null $url; echo "through the core: $?"
            tail -n 40 /tmp/loud.log; killall sing-box''', ok=False))
        self.own_words()
        print((self.folder / 'internet.out').read_text()[-4000:])
        for name in ('wire', 'pages', 'dns', 'doh'):
            print(name, *self.log(name)[-15:], sep='\n')


class BusyPhone:
    """Opens pages all the time, so that a gap of a moment is seen too."""

    def __init__(self, home):
        self.home, self.stop = home, threading.Event()

    def __enter__(self):
        def work():
            number = 0
            while not self.stop.is_set():
                number += 1
                for target in (f'http://busy{number}.example.com/', f'http://{SITE}/', f'http://[{SITE6}]/'):
                    run('ip', 'netns', 'exec', 'phone', 'curl', '-s', '-m', '1', target, ok=False)
        self.thread = threading.Thread(target=work)
        self.thread.start()

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()


class Machine(Home):
    """The same home with a virtual machine as its router: the official kernel, start, shutdown and package manager."""

    SSH = ('ip', 'netns', 'exec', 'phone', 'ssh', '-i', '/root/.ssh/router-of-the-test', '-o', 'StrictHostKeyChecking=no',
           '-o', 'UserKnownHostsFile=/dev/null', '-o', 'LogLevel=ERROR', '-o', 'ConnectTimeout=5', f'root@{LAN}.1')

    def start_router(self):
        cards = []
        for number, (tap, bridge) in enumerate((('tap-l', 'br-l'), ('tap-w', 'br-w'), ('tap-p', 'br-p'))):
            run('ip', 'tuntap', 'add', tap, 'mode', 'tap')
            run('ip', 'link', 'set', tap, 'master', bridge, 'up')
            cards += ['-netdev', f'tap,id=n{number},ifname={tap},script=no,downscript=no',
                      '-device', f'virtio-net-pci,netdev=n{number},mac=02:00:00:00:01:0{number}']
        self.console = open(self.folder / 'console', 'wb')
        # Half a gigabyte and one processor, like a router of today.
        self.machine = subprocess.Popen(['qemu-system-x86_64', '-enable-kvm', '-cpu', 'host', '-smp', '1', '-m', '512', '-nographic',
                                         '-drive', f'file={self.disk},format=raw,if=virtio', *cards],
                                        stdin=subprocess.DEVNULL, stdout=self.console, stderr=self.console)
        self.ready()
        self.bring(self.folder / 'root.crt', '/etc/ssl/certs/test-root.crt')
        print(self.router('cat /etc/openwrt_release; uname -a; free; df -h /'))

    def ready(self):
        self.wait('the start of the router', lambda: 'awake' in run(*self.SSH, 'ubus -t 1 wait_for network.interface.lan && echo awake', ok=False), 120)
        self.names_ready()

    def new_start(self):
        mark = self.router('cat /proc/sys/kernel/random/boot_id')
        self.router('sync; reboot')
        self.wait('the end of the old run', lambda: mark not in run(*self.SSH, 'cat /proc/sys/kernel/random/boot_id', ok=False), 60)
        self.ready()
        assert self.router('cat /proc/sys/kernel/random/boot_id') != mark

    def router(self, script, ok=True, timeout=60):
        return run(*self.SSH, script, ok=ok, timeout=timeout, stdin=subprocess.DEVNULL)

    def bring(self, source, target):
        run(*self.SSH, f'cat > {target}', stdin=open(source, 'rb'))

    def bring_package(self, package):
        """With the command of the guide, from a computer at home."""
        run(*self.SSH[:4], 'scp', '-O', *self.SSH[5:-1], package, f'{self.SSH[-1]}:/tmp/')

    def stop_router(self):
        if getattr(self, 'machine', None):
            self.machine.kill()

    def own_words(self):
        print((self.folder / 'console').read_bytes()[-6000:].decode('utf-8', 'replace'))


def ask_for_an_address(device, card, name):
    """The four messages of DHCP, with the name of the device in them."""
    import secrets
    number, hardware = secrets.token_bytes(4), bytes.fromhex(card.replace(':', ''))

    def message(*options):
        head = struct.pack('!BBBB4sHH', 1, 1, 6, 0, number, 0, 0x8000) + bytes(16) + hardware.ljust(16, b'\0') + bytes(192)
        return head + b'\x63\x82\x53\x63' + b''.join(bytes((kind, len(value))) + value for kind, value in options) + b'\xff'

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as link:
        link.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        link.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        link.setsockopt(socket.SOL_SOCKET, 25, device.encode() + b'\0')         # SO_BINDTODEVICE
        link.bind(('', 68))
        link.settimeout(3)

        def talk(*options):
            for _ in range(10):
                link.sendto(message(*options, (12, name.encode()), (55, b'\x01\x03\x06')), ('255.255.255.255', 67))
                with contextlib.suppress(TimeoutError):
                    while True:
                        answer = link.recv(2048)
                        if answer[4:8] == number:
                            return answer
            raise SystemExit('no answer of the router')

        offer = talk((53, b'\x01'))
        address, server = offer[16:20], offer[offer.index(b'\x36\x04', 240) + 2:][:4]
        talk((53, b'\x03'), (50, address), (54, server))
    print(socket.inet_ntoa(address))


def answer_lines():
    """On the printer: everything comes back."""
    with socket.create_server(('', 7007)) as server:
        while True:
            line, _ = server.accept()
            threading.Thread(target=lambda line=line: [line.sendall(part) for part in iter(lambda: line.recv(4096), b'')], daemon=True).start()


def keep_lines_open():
    """On the phone: one connection to the page of the router and one to the printer, both in use all the time."""
    import http.client
    stop = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.readline(), stop.set()), daemon=True).start()
    router = http.client.HTTPConnection(f'{LAN}.1', timeout=8)
    router.connect()
    first = router.sock
    with socket.create_connection((DEVICES['printer'][0], 7007), timeout=8) as printer:
        print('open', flush=True)
        while not stop.is_set():
            router.request('GET', '/index.html')
            router.getresponse().read()
            if router.sock is not first:
                raise SystemExit('the router has closed the line')
            printer.sendall(b'still there?')
            if not printer.recv(4096):
                raise SystemExit('the printer has closed the line')
            time.sleep(0.02)
    print('whole')


def files_for_a_disk(folder, key):
    """What the image builder puts into the official system: the network of this home and a key to log in."""
    for name, text in (('config/network', NETWORK % {'lan': 'eth0', 'wan': 'eth1', 'rooms': 'eth2'}), ('config/system', SYSTEM),
                       ('dropbear/authorized_keys', Path(key).read_text())):
        path = Path(folder, 'etc', name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o600)
        path.parent.chmod(0o700 if 'dropbear' in name else 0o755)


def main():
    if sys.argv[1:2] == ['internet']:
        internet(Path(sys.argv[2]))
        return
    if sys.argv[1:2] == ['lease']:
        ask_for_an_address(*sys.argv[2:5])
        return
    if sys.argv[1:2] == ['files']:
        files_for_a_disk(*sys.argv[2:4])
        return
    if sys.argv[1:2] in (['printer'], ['lines']):
        (answer_lines if sys.argv[1] == 'printer' else keep_lines_open)()
        return
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('image')
    parser.add_argument('package', type=lambda text: Path(text).resolve())
    for name, text in (('disk', 'start the router from this disk in a virtual machine'), ('old', 'the version before, to update from'),
                       ('newer', 'a newer version, to update to')):
        parser.add_argument(f'--{name}', type=lambda text: Path(text).resolve(), help=text)
    parser.add_argument('--pictures', help='a folder for pictures of the page')
    options = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix='openwrt-start-'))
    folder.chmod(0o755)
    home = (Machine if options.disk else Home)(options.image, options.package, folder)
    home.disk, home.old, home.newer, home.pictures = options.disk, options.old, options.newer, options.pictures
    try:
        home.make_files()
        home.start()
        home.story()
        print('Everything holds.')
    except BaseException:
        home.trouble()
        raise
    finally:
        home.stop_router()
        run('docker', 'rm', '-f', 'internet', ok=False)
        for name in DEVICES:
            for pid in run('ip', 'netns', 'pids', name, ok=False).split():
                run('kill', pid, ok=False)
            run('ip', 'netns', 'del', name, ok=False)
            shutil.rmtree(f'/etc/netns/{name}', ignore_errors=True)
        for link in ('br-w', 'br-l', 'br-p', 'tap-l', 'tap-w', 'tap-p'):
            run('ip', 'link', 'del', link, ok=False)
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == '__main__':
    if sys.argv[1:2] != ['files'] and (os.geteuid() or not os.environ.get('GITHUB_ACTIONS')):
        sys.exit('This changes the network of the machine. It runs only on a throw-away machine of GitHub Actions, as root.')
    main()
