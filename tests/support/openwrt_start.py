"""Starts the finished router package on a real OpenWrt system and looks at it from a phone of the home network.

Only for a throw-away Linux machine with Docker, as root: `openwrt_start.py IMAGE PACKAGE.ipk`. The workflow
openwrt.yml does that. Nothing here reaches a real network:

    phone, printer  --  router (container with OpenWrt)  --  internet (a second container)

The "internet" is made by this file too: name servers, the list of servers signed with a key made here, a web page that
says who has opened it, and a VPN server. It writes down every packet that leaves the router, so a leak cannot hide.
"""
from __future__ import annotations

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
    port = struct.unpack('!H', rest[2:4])[0] if proto in (6, 17) and len(rest) >= 4 else 0
    return {'proto': proto, 'source': source, 'target': target, 'port': port}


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
if ! uci get firewall.@zone[0].network | grep -q rooms; then
	uci add_list firewall.@zone[0].network=rooms
	uci commit firewall
fi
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
	list ports 'lan0'

config interface 'lan'
	option device 'br-lan'
	option proto 'static'
	option ipaddr '{LAN}.1'
	option netmask '255.255.255.0'
	option ip6addr '{LAN6}:1/64'

config interface 'rooms'
	option device 'lan1'
	option proto 'static'
	option ipaddr '192.168.2.1'
	option netmask '255.255.255.0'

config interface 'wan'
	option device 'wan0'
	option proto 'static'
	option ipaddr '{ROUTER}'
	option netmask '255.255.255.0'
	option gateway '{PROVIDER}'
	option dns '{PROVIDER}'

config interface 'wan6'
	option device 'wan0'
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
            'inbounds': [{'type': 'trojan', 'listen': VPN, 'listen_port': 443, 'users': [{'password': 'test'}],
                          'tls': {'enabled': True, 'certificate_path': '/test/server.pem', 'key_path': '/test/server.key'}}],
            'outbounds': [{'type': 'direct', 'inet4_bind_address': VPN}],
            'route': {'default_domain_resolver': 'names'}}))
        (self.folder / 'boot').write_text(BOOT)
        (self.folder / 'boot').chmod(0o755)
        (self.folder / 'network').write_text(NETWORK)
        (self.folder / 'system').write_text(SYSTEM)

    def start(self):
        run('modprobe', 'tun')
        common = ('docker', 'run', '-d', '--privileged', '--network', 'none', '--sysctl', 'net.ipv6.conf.all.disable_ipv6=0',
                  '--sysctl', 'net.ipv6.conf.default.disable_ipv6=0',
                  # OpenWrt leaves the check of the way back switched off, the machine of the test switches it on.
                  '--sysctl', 'net.ipv4.conf.all.rp_filter=0', '--sysctl', 'net.ipv4.conf.default.rp_filter=0',
                  '-v', f'{self.folder}:/test:ro')
        run(*common, '--name', 'internet', self.image, '/bin/sh', '-c', 'while :; do sleep 1000; done')
        # A folder in memory for /tmp and /var, so it is empty after every start like on a router.
        run('docker', 'create', *common[3:], '--name', 'router', '--init', '--tmpfs', '/tmp:exec,mode=1777',
            '-v', f'{self.package}:/mnt/{self.package.name}:ro', self.image, '/test/boot')
        for source, target in (('network', '/etc/config/network'), ('system', '/etc/config/system'),
                               ('root.crt', '/etc/ssl/certs/test-root.crt')):
            run('docker', 'cp', self.folder / source, f'router:{target}')
        for name in ('phone', 'printer'):
            run('ip', 'netns', 'add', name)
            Path(f'/etc/netns/{name}').mkdir(parents=True, exist_ok=True)
            Path(f'/etc/netns/{name}/resolv.conf').write_text(f'nameserver {LAN}.1\n')
            run('ip', '-n', name, 'link', 'set', 'lo', 'up')
        inet = self.inside('internet')
        for address in (VPN, LISTS, CHECK, SITE, DOH):
            run(*inet, 'ip', 'addr', 'add', f'{address}/32', 'dev', 'lo')
        run(*inet, 'ip', '-6', 'addr', 'add', f'{SITE6}/128', 'dev', 'lo', 'nodad')
        run(*inet, 'ip', 'link', 'set', 'lo', 'up')
        log = open(self.folder / 'internet.out', 'w', encoding='utf-8')
        subprocess.Popen([*inet, sys.executable, __file__, 'internet', str(self.folder)], stdout=log, stderr=log)
        for home in ('phone', 'printer'):
            subprocess.Popen(['ip', 'netns', 'exec', home, sys.executable, '-m', 'http.server', '8000', '--directory',
                              str(self.folder / 'www')], stdout=log, stderr=log)
        self.wait('the internet of the test', lambda: (self.folder / 'internet-ready').exists(), 20)
        run('docker', 'start', 'router')
        self.cables()

    def inside(self, container):
        pid = run('docker', 'inspect', '-f', '{{.State.Pid}}', container).strip()
        return 'nsenter', '-t', pid, '-n'

    def cables(self):
        """After every start the router has new, empty sockets, so all cables are plugged in again."""
        router, inet = self.inside('router')[2], self.inside('internet')[2]
        for ours, far, place in (('wan0', 'inet0', inet), ('lan0', 'phone0', 'phone'), ('lan1', 'printer0', 'printer')):
            run('nsenter', *(('-t', place, '-n') if place.isdigit() else (f'--net=/run/netns/{place}',)),
                'ip', 'link', 'del', far, ok=False)                # The old cable may still hang there.
            run('ip', 'link', 'add', ours, 'type', 'veth', 'peer', 'name', far)
            run('ip', 'link', 'set', far, 'netns', place)
        inet = self.inside('internet')
        run(*inet, 'ip', 'addr', 'add', f'{PROVIDER}/24', 'dev', 'inet0')
        run(*inet, 'ip', '-6', 'addr', 'add', f'{PROVIDER6}/64', 'dev', 'inet0', 'nodad')
        run(*inet, 'ip', 'link', 'set', 'inet0', 'up')
        run(*inet, 'ip', '-6', 'route', 'add', f'{LAN6}:/64', 'via', ROUTER6)
        for name, address, gateway in (('phone', f'{LAN}.50', f'{LAN}.1'), ('printer', '192.168.2.60', '192.168.2.1')):
            run('ip', '-n', name, 'addr', 'add', f'{address}/24', 'dev', f'{name}0')
            run('ip', '-n', name, 'link', 'set', f'{name}0', 'up')
            run('ip', '-n', name, 'route', 'add', 'default', 'via', gateway)
        run('ip', '-n', 'phone', '-6', 'addr', 'add', f'{LAN6}:50/64', 'dev', 'phone0', 'nodad')
        run('ip', '-n', 'phone', '-6', 'route', 'add', 'default', 'via', f'{LAN6}:1')
        for ours in ('wan0', 'lan0', 'lan1'):
            run('ip', 'link', 'set', ours, 'netns', router)
        self.wait('the start of the router', lambda: 'booted' in self.router('ls /tmp'), 60)
        self.wait('the names of the home', lambda: 'cgi-bin/luci' in run(
            'ip', 'netns', 'exec', 'phone', 'curl', '-sS', '-m', '3', 'http://openwrt.lan/', ok=False), 60)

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

    @staticmethod
    def router(script, ok=True, timeout=60):
        return run('docker', 'exec', 'router', '/bin/sh', '-c', script, ok=ok, timeout=timeout)

    def page(self, name='a', *options, device='phone', seconds=6):
        """Opens the test page. Every time under a new name, so that no memory of names can help."""
        self.count += 1
        return run('ip', 'netns', 'exec', device, 'curl', '-sS', '-m', seconds, *options,
                   f'http://{name}{self.count}.example.com/', ok=False)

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

    def nothing_leaked(self, since, *allowed):
        """All that left the router. The rest is talk between neighbours about their addresses."""
        time.sleep(0.5)
        allowed = {(VPN, 443), *allowed}
        lines = [line for line in self.log('wire', since) if (line['target'], line['port']) not in allowed
                 and not (line['proto'] in (0, 58) and line['target'].startswith(('ff02:', 'fe80:', PROVIDER6)))
                 and not line['target'].startswith('224.0.0.')]
        assert not lines, f'left the router: {lines[:20]}'
        pages = [line for line in self.log('pages', since) if line['client'] != VPN]
        assert not pages, f'opened around the VPN: {pages[:5]}'

    def rules(self):
        """The firewall without counters, the routing rules and the routes."""
        text = self.router('nft -s -t list ruleset; for f in -4 -6; do ip $f rule; ip $f route show table all | sort; done; '
                           'uci show firewall; uci show network; ip -o link | cut -d: -f2 | cut -d@ -f1')
        return '\n'.join(line.split(' expires')[0].rstrip() for line in text.splitlines())

    def same_rules(self, before):
        import difflib
        now = self.rules()
        assert now == before, '\n'.join(difflib.unified_diff(before.splitlines(), now.splitlines(), 'before', 'after', lineterm=''))

    def vpn_server(self, on):
        if on:
            run('docker', 'exec', '-d', 'internet', '/bin/sh', '-c', 'exec sing-box run -c /test/vpn.json >> /tmp/vpn.log 2>&1')
        else:
            run('docker', 'exec', 'internet', 'killall', '-9', 'sing-box')

    def connect(self):
        answer = json.loads(self.router('''ubus -t 20 call luci.proxy_workbench connect '{"country":"auto","kill_switch":true,"core":"auto"}' '''))
        assert answer['ok'] and answer['status']['runtime']['state'] == 'connecting', answer

    def tunnel_works(self):
        assert 'pwb0' in self.router('ip -o link show dev pwb0 up')
        assert 'default dev pwb0' in self.router('ip route show table 105')
        self.opens(VPN)
        self.home_works()

    # ---- the story

    def story(self):
        print('Before the package', flush=True)
        self.home_works()
        self.opens(ROUTER)
        self.opens(f'{LAN6}:50', 'six', '-6')
        self.router('sleep 1')
        before = self.rules()

        print('Installation', flush=True)
        print(self.router(f'opkg install /mnt/{self.package.name}'))
        self.router('cp /test/list-key.pem /usr/share/proxy-workbench-vpn/keys/test.pem')
        self.router('ubus -t 20 wait_for luci.proxy_workbench')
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
        self.opens(VPN, device='printer')
        self.blocked('six', '-6')                               # The server has no IPv6, and nothing goes around it.
        self.opens(VPN, 'six')                                  # A name with both kinds of addresses still opens.
        assert self.log('doh', since) and not self.log('dns', since), 'names must be asked through the tunnel'
        self.nothing_leaked(since)

        print('A new start of the firewall', flush=True)
        self.router('/etc/init.d/firewall restart')
        self.tunnel_works()
        self.nothing_leaked(since)

        print('The core is killed and cannot start', flush=True)
        self.router('mv /usr/bin/sing-box /usr/bin/away; killall -9 sing-box')
        time.sleep(0.3)
        assert self.state() == ('reconnecting', 'tunnel_down'), self.state()
        for _ in range(3):
            self.blocked(seconds=3)
        self.blocked('six', '-6', seconds=3)
        self.home_works_without_names()
        assert self.state() == ('reconnecting', 'tunnel_down'), self.state()
        self.router('mv /usr/bin/away /usr/bin/sing-box')
        self.wait_state('connected', 60)
        self.tunnel_works()
        self.nothing_leaked(since)

        print('The core is killed and procd starts it again', flush=True)
        self.router('killall -9 sing-box')
        self.wait_state('connected', 60)
        self.wait('page through the tunnel', lambda: 'you came from ' + VPN in self.page(), 30)
        self.tunnel_works()
        self.nothing_leaked(since)

        print('The server goes away and comes back', flush=True)
        self.vpn_server(False)
        self.wait_state('reconnecting', 120, ['no_traffic'])
        self.blocked(seconds=3)
        self.vpn_server(True)
        self.wait_state('connected', 120)
        self.tunnel_works()
        self.nothing_leaked(since, (VPN, 444), (LISTS, 443), (PROVIDER, 53))    # A new search may have begun.

        print('Without the protection the home has internet while the core is down', flush=True)
        self.router('''ubus -t 20 call luci.proxy_workbench set_options '{"kill_switch":false}' ''')
        self.router('mv /usr/bin/sing-box /usr/bin/away; killall -9 sing-box')
        self.wait('page without the VPN', lambda: 'you came from ' + ROUTER in self.page(seconds=3), 30)
        assert self.state() == ('reconnecting', 'tunnel_down'), self.state()
        self.router('''ubus -t 20 call luci.proxy_workbench set_options '{"kill_switch":true}' ''')
        self.wait('protection', lambda: 'curl:' in self.page(seconds=3), 30)
        self.router('mv /usr/bin/away /usr/bin/sing-box')
        self.wait_state('connected', 90)
        time.sleep(2)

        print('A new start of the service', flush=True)
        since = time.time()
        with self.busy_phone():
            self.router('/etc/init.d/proxy-workbench-vpn restart')
            self.wait_state('connected', 60)
        self.tunnel_works()
        self.nothing_leaked(since)

        print('A new start of the router', flush=True)
        since = time.time()
        with self.busy_phone():
            run('docker', 'restart', '-t', '1', 'router')
            assert 'state.json' not in self.router('ls /tmp/run/proxy-workbench-vpn 2>&1', ok=False)
            self.cables()
            self.router('ubus -t 20 wait_for luci.proxy_workbench')
            assert self.state()[0] in ('connecting', 'reconnecting', 'connected'), self.state()
            self.wait_state('connected', 180)
        self.tunnel_works()
        self.nothing_leaked(since, (VPN, 444), (LISTS, 443), (PROVIDER, 53))
        asked = {line['name'] for line in self.log('dns', since)} - set(NAMES)
        assert not asked, f'names of the home asked in the open: {asked}'

        print('Disconnection', flush=True)
        self.router('ubus -t 20 call luci.proxy_workbench disconnect')
        assert self.status()['enabled'] is False and self.state() == ('disconnected', '')
        self.same_rules(before)
        self.wait('page without the VPN', lambda: 'you came from ' + ROUTER in self.page(), 20)
        self.opens(f'{LAN6}:50', 'six', '-6')

        print('Removal while the VPN is on', flush=True)
        self.connect()
        self.wait_state('connected', 90)
        self.tunnel_works()
        self.router('rm /usr/share/proxy-workbench-vpn/keys/test.pem')
        print(self.router(f'opkg remove {PACKAGE}'))
        self.wait('the end of the core', lambda: 'sing-box' not in self.router('ps w'), 10)
        self.same_rules(before)
        self.wait('page without the VPN', lambda: 'you came from ' + ROUTER in self.page(), 20)
        self.home_works()
        left = self.router("find /etc /usr /tmp /www -name '*proxy-workbench*' -o -name '*proxy_workbench*'").split()
        # opkg keeps settings that the owner has changed, but the VPN is off in them.
        assert set(left) <= {'/etc/config/proxy_workbench_vpn', '/tmp/.uci/proxy_workbench_vpn'}, left
        assert self.router('uci get proxy_workbench_vpn.main.enabled').strip() == '0'

    def home_works_without_names(self):
        """While nothing may leave, the names of the internet do not work, all that is at home does."""
        self.home_works()

    def busy_phone(self):
        return BusyPhone(self)

    def trouble(self):
        print(self.router('''cat /tmp/run/proxy-workbench-vpn/state.json; ls -la /tmp/run/proxy-workbench-vpn /etc/rc.d; ps w
            ip -4 rule; ip -4 route show table all; ip -6 rule; ip -6 route show table all; ip addr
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
        for name in ('router', 'internet'):
            print(run('docker', 'logs', '--tail', '80', name, ok=False))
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


def main():
    if sys.argv[1:2] == ['internet']:
        internet(Path(sys.argv[2]))
        return
    image, package = sys.argv[1], Path(sys.argv[2]).resolve()
    folder = Path(tempfile.mkdtemp(prefix='openwrt-start-'))
    folder.chmod(0o755)
    home = Home(image, package, folder)
    try:
        home.make_files()
        home.start()
        home.story()
        print('Everything holds.')
    except BaseException:
        home.trouble()
        raise
    finally:
        run('docker', 'rm', '-f', 'router', 'internet', ok=False)
        for name in ('phone', 'printer'):
            for pid in run('ip', 'netns', 'pids', name, ok=False).split():
                run('kill', pid, ok=False)
            run('ip', 'netns', 'del', name, ok=False)
            shutil.rmtree(f'/etc/netns/{name}', ignore_errors=True)
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == '__main__':
    if os.geteuid() or not os.environ.get('GITHUB_ACTIONS'):
        sys.exit('This changes the network of the machine. It runs only on a throw-away machine of GitHub Actions, as root.')
    main()
