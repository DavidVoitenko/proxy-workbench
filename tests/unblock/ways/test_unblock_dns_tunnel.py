"""DNS tunnel module: a fake client program and resolvers on 127.0.0.1 only."""
import asyncio
import base64
import contextlib
from datetime import datetime, timedelta, timezone
import hashlib
import http.server
import ipaddress
import json
import os
from pathlib import Path
import signal
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.unblock.ways import dns_tunnel as t
from proxy_workbench.unblock.nodes.model import Node, UnblockError


ROOT = Path(__file__).resolve().parents[3]
KEY = '0123456789abcdef' * 4
DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')

# Takes the arguments of dnstt-client. The "resolver" of -udp is the TCP service to relay to.
FAKE = r'''#!{python} -IS
import json, os, socket, stat, sys, threading, time
here = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
log = os.path.join(here, 'launches')
number = len(open(log).readlines()) if os.path.exists(log) else 0
key = args[args.index('-pubkey-file') + 1]
with open(log, 'a') as out:
    out.write(json.dumps(dict(args=args, pid=os.getpid(), env=dict(os.environ), cwd=os.getcwd(), key=open(key).read(),
                              mode=stat.S_IMODE(os.stat(key).st_mode))) + '\n')
modes = json.load(open(os.path.join(here, 'modes')))
mode = modes[min(number, len(modes) - 1)]
def say(text):
    sys.stderr.write('2026/12/22 10:00:00 ' + text + '\n')
    sys.stderr.flush()
if mode.startswith('exit:'):
    say(mode[5:])
    sys.exit(1)
if mode == 'hang':
    time.sleep(60)
if mode == 'mutate':
    with open(os.path.abspath(__file__), 'a') as own:
        own.write('#')
host, port = args[-1].rsplit(':', 1)
server = socket.create_server((host, int(port)))
if mode != 'quiet':
    say('effective MTU 134')
if mode.startswith('late:'):    # works, writes one more line and stops
    server.accept()
    say(mode[5:])
    time.sleep(.1)
    sys.exit(1)
if mode.startswith('dead:'):    # writes the line and stays
    say(mode[5:])
def pump(a, b):
    try:
        while data := a.recv(65536):
            b.sendall(data)
        b.shutdown(socket.SHUT_WR)
    except OSError:
        pass
def handle(client):
    target = args[1].rsplit(':', 1)
    try:
        far = socket.create_connection((target[0], int(target[1])))
    except OSError:
        return client.close()
    threading.Thread(target=pump, args=(client, far), daemon=True).start()
    pump(far, client)
    client.close()
    far.close()
while True:
    client = server.accept()[0]
    if mode == 'deaf':
        say('handle: session 12345678 opening stream: io: read/write on closed pipe')
        client.close()
    else:
        threading.Thread(target=handle, args=(client,), daemon=True).start()
'''


def settings(**changes):
    values = dict(domain='t.example.com', public_key=KEY, resolver='127.0.0.1:9', transport='udp',
                  target_kind='socks', binary=str(ROOT / 'dnstt-client'), sha256='a' * 64)
    return t.Settings(**dict(values, **changes))


def refused(port):
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(('127.0.0.1', port)) != 0


def eventually(check, seconds=40):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():
            return True
        time.sleep(.02)
    return False


class Codes(unittest.TestCase):
    @contextlib.contextmanager
    def code(self, expected):
        with self.assertRaises(UnblockError) as caught:
            yield
        self.assertEqual(caught.exception.code, expected)
        self.assertIsNone(caught.exception.detail)


class SettingsTest(Codes):
    def test_values_become_the_exact_client_arguments(self):
        for transport, given, expected in (
                ('udp', '9.9.9.9', '9.9.9.9:53'), ('udp', '2001:db8::1', '[2001:db8::1]:53'),
                ('udp', '[2001:DB8::1]:5353', '[2001:db8::1]:5353'), ('dot', 'DNS.example', 'dns.example:853'),
                ('dot', 'dns.example:8853', 'dns.example:8853'),
                ('doh', 'https://1.1.1.1', 'https://1.1.1.1/dns-query'),
                ('doh', 'https://DoH.example:443/a/B?c=D', 'https://doh.example/a/B?c=D'),
                ('doh', 'https://doh.example:8443/q{?dns}', 'https://doh.example:8443/q')):
            with self.subTest(given=given):
                made = settings(domain=' T.Example.com. ', transport=transport, resolver=given, sha256='A' * 64,
                                public_key=KEY.upper() + '\n')
                self.assertEqual(t.command(made, '/opt/dnstt-client', '/private/server.pub', 7000), [
                    '/opt/dnstt-client', '-' + transport, expected, '-pubkey-file', '/private/server.pub',
                    't.example.com', '127.0.0.1:7000'])
                self.assertEqual((made.public_key, made.sha256), (KEY, 'a' * 64))
        made = settings(transport='dot', resolver='1.1.1.1', utls='none')
        self.assertEqual(t.command(made, 'b', 'k', 1)[3:], ['-pubkey-file', 'k', '-utls', 'none', 't.example.com',
                                                            '127.0.0.1:1'])
        self.assertEqual(t.Resolver('doh', 'https://[2001:db8::1]:8443/q').endpoint, ('2001:db8::1', 8443))

    def test_bad_values(self):
        for changes, code in (
                (dict(domain='1.2.3.4'), 'invalid_domain'), (dict(domain='localhost'), 'invalid_domain'),
                (dict(domain='-doh.example.com'), 'invalid_server'),
                (dict(domain='a' * 60 + '.' + 'b' * 40 + '.example.com'), 'domain_too_long'),
                (dict(public_key=KEY[:-1]), 'invalid_public_key'), (dict(public_key=None), 'invalid_public_key'),
                (dict(sha256='x' * 64), 'invalid_sha256'), (dict(binary='dnstt-client'), 'invalid_binary'),
                (dict(binary=None), 'invalid_binary'), (dict(transport='tcp'), 'invalid_resolver'),
                (dict(resolver='1.1.1.1:0'), 'invalid_resolver'), (dict(resolver='a b'), 'invalid_resolver'),
                (dict(resolver='-dot'), 'invalid_resolver'), (dict(resolver=None), 'invalid_resolver'),
                (dict(transport='doh', resolver='http://1.1.1.1/dns-query'), 'invalid_resolver'),
                (dict(transport='doh', resolver='https://user:pw@dns.example/q'), 'invalid_resolver'),
                (dict(transport='doh', resolver='https://dns.example/q#x'), 'invalid_resolver'),
                (dict(transport='doh', resolver='https://dns.example:99999/'), 'invalid_resolver'),
                (dict(utls='none -udp 1.1.1.1'), 'invalid_utls'), (dict(target_kind='tun'), 'invalid_target'),
                (dict(target_kind='ssh'), 'account_required'), (dict(target_kind='node'), 'account_required')):
            with self.subTest(changes=changes), self.code(code):
                settings(**changes)

    def test_nothing_that_grants_access_is_shown(self):
        login = Node.build({'type': 'socks5', 'server': '10.0.0.1', 'port': 1, 'username': 'anna', 'password': 'pw-1'})
        made = settings(transport='doh', resolver='https://dns.example/personal-id', upstream=login)
        shown = repr(made) + json.dumps(made.public()) + repr(t.Resolver('doh', 'https://dns.example/personal-id'))
        for secret in (KEY, 'personal-id', 'example.com', 'anna', 'pw-1', str(ROOT)):
            self.assertNotIn(secret, shown)
        self.assertEqual(made.public(), dict(transport='doh', resolver='dns.example', target='socks', login=True))

    def test_payload_matches_dnstt_client(self):
        # dnsNameCapacity() of dnstt-client minus the framing it logs as "effective MTU".
        self.assertEqual(t.payload_per_query('t.example.com'), 134)
        self.assertEqual(t.estimate('t.example.com')['payload_per_query'], 134)
        self.assertEqual(t.estimate(size=1_000_000)['seconds'], (16.0, 266.7))


VLESS = {'type': 'vless', 'server': 'exit.example.net', 'port': 443, 'uuid': '11111111-2222-3333-4444-555555555555',
         'tls': True, 'udp': True}


class NodeTest(Codes):
    def node(self, options, kind='node', port=7000):
        return t.to_node(port, settings(target_kind=kind, upstream=Node.build(options, 'Mine'))).options

    def test_plain_socks_and_ssh(self):
        plain = t.to_node(7000, settings())
        self.assertEqual(plain.options, {'type': 'socks5', 'server': '127.0.0.1', 'port': 7000, 'udp': False})
        socks = {'type': 'socks5', 'server': '10.0.0.1', 'port': 8000, 'username': 'u', 'password': 'p', 'udp': True}
        self.assertEqual(self.node(socks, 'socks'), dict(socks, server='127.0.0.1', port=7000, udp=False))
        ssh = {'type': 'ssh', 'server': 'exit.example.net', 'port': 22, 'username': 'u', 'private-key': 'k',
               'host-key': ['ssh-ed25519 AAAA'], 'ip-version': 'ipv6', 'tfo': True}
        self.assertEqual(self.node(ssh, 'ssh'), {
            'type': 'ssh', 'server': '127.0.0.1', 'port': 7000, 'username': 'u', 'private-key': 'k',
            'host-key': ['ssh-ed25519 AAAA'], 'udp': False})

    def test_tls_name_and_http_host_survive_the_new_address(self):
        self.assertEqual(self.node(VLESS), dict(VLESS, server='127.0.0.1', port=7000, servername='exit.example.net'))
        self.assertEqual(self.node(dict(VLESS, servername='front.example'))['servername'], 'front.example')
        ws = self.node(dict(VLESS, network='ws', **{'ws-opts': {'path': '/x'}}))
        self.assertEqual((ws['servername'], ws['ws-opts']),
                         ('exit.example.net', {'path': '/x', 'headers': {'Host': 'exit.example.net'}}))
        ws = self.node(dict(VLESS, network='ws', **{'ws-opts': {'headers': {'host': 'cdn.example'}}}))
        self.assertEqual((ws['servername'], ws['ws-opts']), ('cdn.example', {'headers': {'host': 'cdn.example'}}))
        trojan = {'type': 'trojan', 'server': 'exit.example.net', 'port': 443, 'password': 'p', 'network': 'ws',
                  'ws-opts': {'headers': {'Host': 'cdn.example'}}}
        self.assertEqual(self.node(trojan)['sni'], 'exit.example.net')
        web = self.node(dict(VLESS, tls=False, network='http'))
        self.assertEqual(web['http-opts'], {'headers': {'Host': ['exit.example.net']}})
        self.assertNotIn('servername', web)
        # Mihomo reads only `servername` here, so a name given as `sni` has to be moved there.
        self.assertEqual(self.node(dict(VLESS, sni='front.example'))['servername'], 'front.example')

    def test_transports_without_tls_do_not_announce_the_local_address(self):
        bare = dict(VLESS, tls=False)
        for options, field, expected in (
                (dict(bare, type='vmess', network='ws'), 'ws-opts', {'headers': {'Host': 'exit.example.net'}}),
                (dict(bare, network='ws', **{'ws-opts': {'path': '/x', 'headers': None}}), 'ws-opts',
                 {'path': '/x', 'headers': {'Host': 'exit.example.net'}}),
                (dict(bare, network='xhttp'), 'xhttp-opts', {'host': 'exit.example.net'}),
                (dict(bare, network='xhttp', server='2001:db8::1'), 'xhttp-opts', {'host': '[2001:db8::1]'}),
                (dict(bare, network='xhttp', **{'xhttp-opts': {'host': 'cdn.example'}}), 'xhttp-opts',
                 {'host': 'cdn.example'}),
                (dict(bare, network='xhttp', **{'xhttp-opts': {'download-settings': 'text'}}), 'xhttp-opts',
                 {'host': 'exit.example.net', 'download-settings': {}}),
                (dict(bare, network='grpc'), 'servername', 'exit.example.net')):
            with self.subTest(options=options):
                if options.get('xhttp-opts', {}).get('download-settings') == 'text':
                    # New imports refuse this shape. A legacy node still needs the same tunnel repair.
                    with self.assertRaisesRegex(UnblockError, 'invalid_field'):
                        Node.build(options, 'Mine')
                    repaired = t.to_node(7000, settings(target_kind='node', upstream=Node('Mine', options)))
                    self.assertEqual(repaired.options[field], expected)
                else:
                    self.assertEqual(self.node(options)[field], expected)

    def test_separate_downloads_stay_in_the_tunnel(self):
        def split(**leg):
            return dict(VLESS, network='xhttp', **{'xhttp-opts': {'download-settings': leg}})
        made = self.node(split(server='Exit.example.net', port=443, path='/down'))
        self.assertEqual(made['xhttp-opts'], {'host': 'exit.example.net', 'download-settings': {'path': '/down'}})
        for leg, code in ((dict(server='far.example'), 'invalid_upstream'), (dict(port=8443), 'invalid_upstream'),
                          (dict(alpn=['h3']), 'tcp_node_required')):
            with self.subTest(leg=leg), self.code(code):
                self.node(split(**leg))

    def test_udp_stays_only_where_it_travels_inside_tcp(self):
        ss = {'type': 'ss', 'server': '10.0.0.1', 'port': 1, 'cipher': 'aes-128-gcm', 'password': 'p', 'udp': True}
        self.assertFalse(self.node(ss)['udp'])
        self.assertTrue(self.node(dict(ss, **{'udp-over-tcp': True}))['udp'])
        self.assertTrue(self.node(VLESS)['udp'])

    def test_nodes_that_cannot_travel_through_a_tcp_tunnel(self):
        for options, kind, code in (
                ({'type': 'hysteria2', 'server': 'a.b', 'port': 1, 'password': 'p'}, 'node', 'tcp_node_required'),
                ({'type': 'tuic', 'server': 'a.b', 'port': 1}, 'node', 'tcp_node_required'),
                ({'type': 'wireguard', 'server': 'a.b', 'port': 1}, 'node', 'tcp_node_required'),
                (dict(VLESS, network='xhttp', alpn=['h3']), 'node', 'tcp_node_required'),
                (dict(VLESS, type='vmess', network='kcp'), 'node', 'tcp_node_required'),
                (dict(VLESS, type='vmess', network='mkcp'), 'node', 'tcp_node_required'),
                ({'type': 'ss', 'server': 'a.b', 'port': 1, 'cipher': 'aes-128-gcm', 'password': 'p',
                  'plugin': 'kcptun', 'plugin-opts': {'key': 'k'}}, 'node', 'tcp_node_required'),
                (VLESS, 'ssh', 'invalid_upstream'), (VLESS, 'socks', 'invalid_upstream'),
                ({'type': 'socks5', 'server': 'a.b', 'port': 1, 'tls': True}, 'socks', 'invalid_upstream')):
            with self.subTest(options=options, kind=kind), self.code(code):
                self.node(options, kind)
        with self.code('invalid_port'):
            t.to_node(0, settings())


class PlanTest(Codes):
    def test_records_launch_line_and_redirect(self):
        with patch('subprocess.Popen', side_effect=AssertionError('the plan must not run anything')):
            plan = t.server_plan('T.example.com', '8.8.4.4', target_kind='socks', target_port=1080, mtu=512)
        self.assertEqual(plan.records, (('A', 'tns.example.com', '8.8.4.4'),
                                        ('NS', 't.example.com', 'tns.example.com.')))
        unit = plan.files['/etc/systemd/system/dnstt-server.service'].splitlines()
        self.assertIn('ExecStart=/usr/local/bin/dnstt-server -udp :5300 -mtu 512 '
                      '-privkey-file /etc/dnstt-server/server.key t.example.com 127.0.0.1:1080', unit)
        self.assertIn('User=dnstt-server', unit)
        self.assertIn('Requires=dnstt-server-redirect.service', unit)
        for line in ('NoNewPrivileges=yes', 'ProtectHome=yes', 'LockPersonality=yes', 'CapabilityBoundingSet=', '[Install]'):
            self.assertEqual(unit.count(line), 1, line)
        # Debian's nftables.service starts and reloads with `flush ruleset`.
        redirect = plan.files['/etc/systemd/system/dnstt-server-redirect.service'].splitlines()
        for line in ('PartOf=nftables.service', 'After=nftables.service', 'ReloadPropagatedFrom=nftables.service',
                     'ExecReload=/usr/sbin/nft -f /etc/dnstt-server/redirect.nft'):
            self.assertIn(line, redirect)
        # A fresh server has no package lists yet, and the client for Windows has to be called .exe.
        self.assertIn('apt-get update && apt-get install -y nftables', plan.setup[0])
        self.assertTrue(any('GOOS=windows' in line and '-o dnstt-client.exe ' in line for line in plan.build))
        self.assertIn('iifname != "lo" fib daddr type local udp dport 53 redirect to :5300',
                      plan.files['/etc/dnstt-server/redirect.nft'])
        make = '/usr/local/bin/dnstt-server -gen-key -privkey-file /etc/dnstt-server/server.key ' \
               '-pubkey-file /etc/dnstt-server/server.pub'
        self.assertIn(f'test -s /etc/dnstt-server/server.key || {make}', plan.setup)
        text = plan.text()
        for part in (*plan.build, *plan.setup, *plan.enable, *plan.remove, 't.example.com. 3600 IN NS tns.example.com.',
                     *plan.files, *unit):
            self.assertIn(part, text)

    def test_other_names_and_addresses(self):
        self.assertEqual(t.server_plan('tns.example.com', '2606:4700::1').records,
                         (('AAAA', 'tns1.example.com', '2606:4700::1'), ('NS', 'tns.example.com', 'tns1.example.com.')))
        self.assertEqual(t.server_plan('t.example.com', '8.8.4.4').target, '127.0.0.1:22')
        for args, options, code in (
                (('example.com', '8.8.4.4'), {}, 'subdomain_required'), (('t.example.com', '10.0.0.1'), {}, 'invalid_address'),
                (('t.example.com', '127.0.0.1'), {}, 'invalid_address'), (('t.example.com', 'host'), {}, 'invalid_address'),
                (('t.example.com', None), {}, 'invalid_address'), (('t.example.com', '8.8.4.4'), dict(mtu=1500), 'invalid_mtu'),
                (('t.example.com', '8.8.4.4'), dict(target_kind='x'), 'invalid_target'),
                (('t.example.com; id', '8.8.4.4'), {}, 'invalid_server')):
            with self.subTest(args=args), self.code(code):
                t.server_plan(*args, **options)

    @unittest.skipUnless(os.path.exists('/bin/sh'), 'POSIX shell')
    def test_commands_are_valid_shell(self):
        plan = t.server_plan('t.example.com', '8.8.4.4')
        script = '\n'.join([*plan.build, *plan.setup, *plan.enable, *plan.remove])
        subprocess.run(['/bin/sh', '-n'], input=script.encode(), check=True, timeout=5)


# Resolvers ------------------------------------------------------------------

def _labels(data):
    at, labels = 12, []
    while size := data[at]:
        labels.append(data[at + 1:at + 1 + size])
        at += size + 1
    return labels, at + 1


class Zone:
    """Answers like dnstt-server v1.20260501.0 behind a resolver with one configurable fault."""

    def __init__(self, fault=None, delay=0):
        self.fault, self.delay, self.names, self.kinds, self.pending = fault, delay, [], [], set()

    def answer(self, query):
        labels, end = _labels(query)
        kind = int.from_bytes(query[end:end + 2], 'big')
        self.names.append(end - 12)
        self.kinds.append(kind)
        if self.fault == 'no_txt' and kind == 16 or self.fault == 'drop_long' and end - 12 > 100:
            return None
        if self.fault == 'truncate' or self.fault == 'truncate_some' and len(self.names) % 2:
            return query[:2] + struct.pack('!5H', 0x8380, 1, 0, 0, 0) + query[12:end + 4]
        rcode, rdata = 3, b''
        # The answer needs EDNS(0) with at least the server's -mtu, here 1232.
        _, opt, size, _, _ = struct.unpack('!BHHIH', query[end + 4:])
        if (opt, query[10:12]) != (41, b'\0\1') or size < 1232:
            rcode = 1
        elif kind == 16 and labels[-3:] == [b't', b'example', b'com']:
            text = b''.join(labels[:-3]).upper()
            if len(base64.b32decode(text + b'=' * (-len(text) % 8))) >= 8:
                rcode, rdata = 0, b'\0'
        if self.fault == 'servfail':
            rcode = 2
        if self.fault == 'refuse_long' and end - 12 > 100:
            rcode = 5
        if self.fault == 'no_server' and rcode == 0:
            rcode = 3
        if self.fault == 'wildcard':
            rcode, rdata = 0, b'\x05hello'
        count = 1 if rcode == 0 else 0
        head = query[:2] + struct.pack('!5H', 0x8180 | rcode, 1, count, 0, 0) + query[12:end + 4]
        return head + (b'\xc0\x0c' + struct.pack('!HHIH', 16, 1, 60, len(rdata)) + rdata if count else b'')


class UdpZone(asyncio.DatagramProtocol):
    def __init__(self, zone):
        self.zone = zone

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        reply = self.zone.answer(data)
        if reply and self.zone.fault == 'forged':
            # An injected answer arrives first, with a wrong ID and then for a wrong name.
            self.transport.sendto(bytes((reply[0] ^ 1,)) + reply[1:], addr)
            self.transport.sendto(reply[:13] + b'#' + reply[14:], addr)
            self.transport.sendto(b'\0', addr)
        if reply:
            task = asyncio.get_running_loop().create_task(self.later(reply, addr))
            self.zone.pending.add(task)
            task.add_done_callback(self.zone.pending.discard)

    async def later(self, reply, addr):
        # Never early. A timer of asyncio may fire one step of its clock too soon, 15.6 ms on Windows.
        due = time.perf_counter() + self.zone.delay
        while (left := due - time.perf_counter()) > 0:
            await asyncio.sleep(left)
        self.transport.sendto(reply, addr)


def certificate(folder):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key, now = ec.generate_private_key(ec.SECP256R1()), datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'test')])
    made = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(1).not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(key, hashes.SHA256()))
    path = Path(folder) / 'cert.pem'
    path.write_bytes(made.public_bytes(serialization.Encoding.PEM) + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return path


class ProbeTest(unittest.IsolatedAsyncioTestCase, Codes):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder, path = folder.name, certificate(folder.name)
        cls.server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        cls.server_tls.load_cert_chain(path)
        cls.client_tls = ssl.create_default_context(cafile=str(path))

    async def udp(self, fault=None, delay=0):
        zone = Zone(fault, delay)
        transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: UdpZone(zone), local_addr=('127.0.0.1', 0))
        self.addCleanup(transport.close)
        return zone, ('udp', '127.0.0.1:%d' % transport.get_extra_info('sockname')[1])

    async def tls(self, handler):
        async def safe(reader, writer):
            with contextlib.suppress(OSError, asyncio.IncompleteReadError):
                await handler(reader, writer)
            writer.close()
        server = await asyncio.start_server(safe, '127.0.0.1', 0, ssl=self.server_tls)
        self.addCleanup(server.close)
        return server.sockets[0].getsockname()[1]

    async def dot(self, zone):
        async def handler(reader, writer):
            while True:
                reply = zone.answer(await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big')))
                writer.write(struct.pack('!H', len(reply)) + reply)
        return 'dot', f'127.0.0.1:{await self.tls(handler)}'

    async def doh(self, zone, status='200 OK', heads=None):
        async def handler(reader, writer):
            while True:
                head = (await reader.readuntil(b'\r\n\r\n')).lower()
                if heads is not None:
                    heads.append(head)
                size = int(head.split(b'content-length: ')[1].split(b'\r\n')[0])
                reply = zone.answer(await reader.readexactly(size))
                writer.write(f'HTTP/1.1 {status}\r\nContent-Type: application/dns-message\r\n'
                             f'Content-Length: {len(reply)}\r\n\r\n'.encode() + reply)
        return 'doh', f'https://127.0.0.1:{await self.tls(handler)}/dns-query'

    async def probe(self, *candidates, **options):
        options = dict(dict(timeout=.4, rounds=2, context=self.client_tls), **options)
        return await t.probe_resolvers('t.example.com', candidates, **options)

    async def test_every_transport_reaches_the_server_with_a_full_length_name(self):
        zones, heads = [Zone(), Zone()], []
        udp, address = await self.udp()
        found = await self.probe(address, await self.dot(zones[0]), await self.doh(zones[1], heads=heads), timeout=2)
        self.assertEqual({row.resolver.transport for row in found}, {'udp', 'dot', 'doh'})
        for row in found:
            self.assertEqual((row.code, row.alive, row.txt, row.long_names, row.tunnel, row.usable),
                             ('ok', True, True, True, True, True), row)
            self.assertGreater(row.latency, 0)
        for zone in (udp, *zones):
            # 255 octets is the RFC 1035 limit. Base32 groups leave at most a few unused.
            self.assertLessEqual(max(zone.names), 255)
            self.assertGreater(max(zone.names), 248)
            self.assertEqual((len(zone.names), set(zone.kinds)), (3, {16}))
        self.assertTrue(heads[0].startswith(b'post /dns-query http/1.1\r\n'))
        self.assertIn(b'\r\ncontent-type: application/dns-message\r\n', heads[0])

    async def test_what_a_filter_breaks_is_named(self):
        expected = {
            'forged': ('ok', True, True, True, True), 'no_server': ('no_tunnel_server', True, True, True, False),
            'wildcard': ('no_tunnel_server', True, True, True, False),
            'refuse_long': ('long_names_blocked', True, True, False, False),
            'drop_long': ('long_names_blocked', True, True, False, False),
            'no_txt': ('txt_blocked', True, False, False, False),
            'truncate': ('truncated', True, False, False, False), 'truncate_some': ('ok', True, True, True, True),
            'servfail': ('zone_unreachable', True, False, False, False)}
        made = {fault: await self.udp(fault) for fault in expected}
        found = {row.resolver.address: row for row in await self.probe(*(address for _, address in made.values()))}
        for fault, wanted in expected.items():
            row = found[made[fault][1][1]]
            with self.subTest(fault=fault):
                self.assertEqual((row.code, row.alive, row.txt, row.long_names, row.tunnel), wanted)

    async def test_dead_resolvers_and_broken_tls(self):
        asyncio.get_running_loop().set_exception_handler(lambda *_: None)   # rejected handshakes
        port = t._reserve(0)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as silent:
            silent.bind(('127.0.0.1', 0))
            doh = await self.doh(Zone())
            rows = await self.probe(('udp', '127.0.0.1:%d' % silent.getsockname()[1]))
            rows += await self.probe(('dot', f'127.0.0.1:{port}'), ('doh', f'https://127.0.0.1:{port}/'),
                                     await self.doh(Zone(), '403 Forbidden'), timeout=4)
            async def hang_up(reader, writer):
                await reader.readuntil(b'\r\n\r\n')
            rows += await self.probe(('doh', f'https://127.0.0.1:{await self.tls(hang_up)}/'), timeout=4)
            strict = ssl.create_default_context()
            rows += await self.probe(doh, await self.dot(Zone()), context=strict, timeout=4)
        self.assertEqual(sorted((row.resolver.transport, row.code) for row in rows), [
            ('doh', 'http1_refused'), ('doh', 'http_refused'), ('doh', 'tls'), ('doh', 'unreachable'), ('dot', 'tls'),
            ('dot', 'unreachable'), ('udp', 'timeout')])
        self.assertFalse(any(row.alive or row.usable for row in rows))

    async def test_a_later_failure_does_not_hide_what_already_worked(self):
        asyncio.get_running_loop().set_exception_handler(lambda *_: None)

        def dot(broken):
            # Handles one connection, answers the first query and then does what `broken` says.
            zone = Zone()

            async def handler(reader, writer):
                while True:
                    query = await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big'))
                    reply = zone.answer(query)
                    if broken == 'long' and len(query) > 200:
                        return
                    if broken == 'half' and len(zone.names) == 2:
                        writer.write(struct.pack('!H', len(reply)) + reply[:20])
                        continue
                    writer.write(struct.pack('!H', len(reply)) + reply)
                    if broken == 'every':
                        return
            return handler

        async def doh(reader, writer):
            while True:
                head = (await reader.readuntil(b'\r\n\r\n')).lower()
                query = await reader.readexactly(int(head.split(b'content-length: ')[1].split(b'\r\n')[0]))
                if len(query) > 200:
                    return
                reply = Zone().answer(query)
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n'
                             b'Content-Length: %d\r\n\r\n' % len(reply) + reply)
        for kind, handler, code in (('dot', dot('every'), 'ok'), ('dot', dot('half'), 'ok'),
                                    ('dot', dot('long'), 'long_names_blocked'), ('doh', doh, 'long_names_blocked')):
            port = await self.tls(handler)
            row, = await self.probe((kind, f'127.0.0.1:{port}' if kind == 'dot' else f'https://127.0.0.1:{port}/'),
                                    timeout=1, rounds=3)
            with self.subTest(kind=kind, code=code):
                self.assertEqual((row.code, row.alive, row.txt), (code, True, True))
                self.assertGreater(row.latency, 0)

    async def test_dot_never_announces_http(self):
        import httpx
        seen, zone = [], Zone()
        self.server_tls.set_alpn_protocols(['http/1.1', 'dot'])
        self.addCleanup(self.server_tls.set_alpn_protocols, [])

        async def dot(reader, writer):
            seen.append(writer.get_extra_info('ssl_object').selected_alpn_protocol())
            while True:
                reply = zone.answer(await reader.readexactly(int.from_bytes(await reader.readexactly(2), 'big')))
                writer.write(struct.pack('!H', len(reply)) + reply)
        path = str(Path(self.folder) / 'cert.pem')
        with patch.object(httpx, 'create_ssl_context', lambda **_: ssl.create_default_context(cafile=path)):
            rows = await self.probe(await self.doh(Zone()), ('dot', f'127.0.0.1:{await self.tls(dot)}'),
                                    context=None, timeout=2, parallel=1)
        self.assertEqual([row.code for row in rows], ['ok', 'ok'])
        self.assertEqual(seen, [None])

    async def test_a_silent_server_costs_one_timeout(self):
        with socket.create_server(('127.0.0.1', 0)) as silent:
            begun = time.monotonic()
            row, = await self.probe(('dot', '127.0.0.1:%d' % silent.getsockname()[1]), timeout=.3, rounds=16)
        self.assertEqual((row.code, row.alive), ('timeout', False))
        self.assertLess(time.monotonic() - begun, 3)    # sixteen rounds would take six seconds

    async def test_order_is_working_first_and_then_fastest(self):
        slow, fast = (await self.udp(delay=.08))[1], (await self.udp())[1]
        blocked, dead = (await self.udp('refuse_long'))[1], (await self.udp('servfail'))[1]
        rows = await self.probe(dead, blocked, slow, fast, fast, timeout=1)
        self.assertEqual([row.resolver.address for row in rows], [fast[1], slow[1], blocked[1], dead[1]])
        self.assertGreaterEqual(rows[1].latency, .08)
        self.assertEqual(rows[1].public()['ms'], round(rows[1].latency * 1000))

    async def test_the_fastest_is_found_with_a_coarse_clock(self):
        # On Windows before Python 3.13 time.monotonic() has steps of 15.6 ms, more than a good resolver takes.
        real = time.monotonic
        with patch.object(time, 'monotonic', lambda: real() * 64 // 1 / 64):
            near, far = (await self.udp())[1], (await self.udp(delay=.01))[1]
            found = {row.resolver.address: row.latency for row in await self.probe(far, near, timeout=1)}
        self.assertGreater(found[near[1]], 0)
        self.assertGreaterEqual(found[far[1]], .01)
        known = {'127.0.0.1:1': .004, '127.0.0.1:2': None, '127.0.0.1:3': 0.0, '127.0.0.1:4': .002}

        async def measure(resolver, *_):
            return t.Probe(resolver, 'ok', True, True, True, True, known[resolver.address])
        with patch.object(t, '_measure', measure):
            rows = await self.probe(*(('udp', address) for address in known))
        self.assertEqual([row.latency for row in rows], [0.0, .002, .004, None])    # 0.0 is a time as well

    async def test_limits_and_system_resolvers(self):
        for options in (dict(rounds=0), dict(parallel=0), dict(timeout=0)):
            with self.subTest(options=options), self.code('invalid_probe'):
                await self.probe(('udp', '127.0.0.1'), **options)
        with self.code('domain_too_long'):
            await t.probe_resolvers('.'.join(['a' * 60] * 3), [('udp', '127.0.0.1')])
        with tempfile.TemporaryDirectory() as folder, patch.object(t, 'os', SimpleNamespace(name='posix')):
            path = Path(folder) / 'resolv.conf'
            path.write_text('# nameserver 1.1.1.1\nnameserver 192.168.1.1\nnameserver fe80::1%en0\n'
                            'search lan\nnameserver 2001:db8::1\nnameserver 192.168.1.1\nnameserver broken\n')
            found = t.system_resolvers((str(path), str(path) + '.missing'))
        self.assertEqual([(r.transport, r.address) for r in found], [('udp', '192.168.1.1:53'), ('udp', '[2001:db8::1]:53')])
        for resolver in t.system_resolvers():       # whatever this computer has, read for real
            self.assertEqual((resolver.transport, resolver.endpoint[1]), ('udp', 53))

    def test_windows_keeps_the_resolvers_in_the_registry(self):
        # An address typed by hand uses commas, DHCP writes spaces, and most adapters have neither value.
        adapters = {'{1}': {'NameServer': '', 'DhcpNameServer': '192.168.1.1 192.168.1.2'}, '{2}': {},
                    '{3}': {'NameServer': '9.9.9.9,192.168.1.1', 'DhcpNameServer': '10.0.0.1'}}

        def read(key, name):
            if name not in key:
                raise FileNotFoundError(2, name)
            return key[name], 1

        def opened(parent, name):
            return contextlib.nullcontext(parent[name])
        root = r'SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces'
        registry = SimpleNamespace(
            HKEY_LOCAL_MACHINE={root: adapters}, OpenKey=opened, EnumKey=lambda key, index: list(key)[index],
            QueryInfoKey=lambda key: (len(key), 0, 0), QueryValueEx=read)
        with patch.dict(sys.modules, winreg=registry), patch.object(t, 'os', SimpleNamespace(name='nt')):
            found = t.system_resolvers()
        self.assertEqual([item.address for item in found],
                         ['192.168.1.1:53', '192.168.1.2:53', '9.9.9.9:53', '10.0.0.1:53'])


# Client process ---------------------------------------------------------------

class TunnelTest(unittest.IsolatedAsyncioTestCase, Codes):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.binary = self.folder / ('dnstt-client.exe' if os.name == 'nt' else 'dnstt-client')
        self.binary.write_text(FAKE.replace('{python}', sys.executable), encoding='utf-8', newline='\n')
        self.binary.chmod(0o700)
        self.temp = self.folder / 'temp'
        self.temp.mkdir()
        self.enterContext(patch.object(tempfile, 'tempdir', str(self.temp)))
        if os.name == 'nt':             # Windows cannot start a script by itself
            real = t.command
            self.enterContext(patch.object(t, 'command', lambda *args: [sys.executable, *real(*args)]))
        self.echo = None

    async def asyncSetUp(self):
        async def echo(reader, writer):
            while data := await reader.read(65536):
                writer.write(data[::-1])
            writer.close()
        self.echo = await asyncio.start_server(echo, '127.0.0.1', 0)
        self.addAsyncCleanup(self.echo.wait_closed)
        self.addCleanup(self.echo.close)

    def modes(self, *modes):
        (self.folder / 'modes').write_text(json.dumps(modes))

    def launches(self):
        path = self.folder / 'launches'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def tunnel(self, *modes, sha256=None, **options):
        self.modes(*modes)
        made = settings(binary=self.binary, sha256=sha256 or t.binary_sha256(self.binary),
                        resolver='127.0.0.1:%d' % self.echo.sockets[0].getsockname()[1])
        tunnel = t.Tunnel(made, **dict(dict(delays=(.05,), ready_timeout=8), **options))
        self.addAsyncCleanup(tunnel.close)
        return tunnel

    async def roundtrip(self, port, data=b'one way, then back'):
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        writer.write(data)
        writer.write_eof()
        try:
            return await asyncio.wait_for(reader.read(), 5) == data[::-1]
        finally:
            writer.close()

    async def until(self, check, seconds=40):
        async with asyncio.timeout(seconds):
            while not check():
                await asyncio.sleep(.02)

    def assertGone(self, port):
        self.assertTrue(eventually(lambda: refused(port)), 'the client outlived its owner')
        self.assertEqual(list(self.temp.iterdir()), [])

    async def test_life_of_a_tunnel(self):
        tunnel = self.tunnel('ok')
        self.assertEqual(tunnel.state(), dict(state='stopped', port=None, restarts=0, error=None))
        with patch.dict(os.environ, {'HTTPS_PROXY': 'http://127.0.0.1:1', 'PRIVATE_TOKEN': 'x'}):
            port = await tunnel.start()
        self.assertEqual(tunnel.state(), dict(state='ready', port=port, restarts=0, error=None))
        self.assertTrue(await self.roundtrip(port))
        with self.code('already_running'):
            await tunnel.start()
        launch, = self.launches()
        self.assertEqual(launch['args'][-2:], ['t.example.com', f'127.0.0.1:{port}'])
        self.assertNotIn(KEY, ' '.join(launch['args']))
        self.assertEqual(launch['key'], KEY)
        self.assertEqual(Path(launch['env']['HOME']).resolve(), Path(launch['cwd']).resolve())
        self.assertFalse({'HTTPS_PROXY', 'PRIVATE_TOKEN', 'PATH'} & launch['env'].keys())
        if os.name != 'nt':
            self.assertEqual(launch['mode'], 0o600)
        self.assertEqual(list(Path(launch['cwd']).iterdir()), [], 'the key file is not needed any more')
        await tunnel.close()
        self.assertGone(port)
        self.assertEqual(tunnel.state()['state'], 'stopped')
        await tunnel.close()
        self.assertNotEqual(await tunnel.start(), None)

    async def test_an_unverified_program_never_runs(self):
        tunnel = self.tunnel('ok', sha256='0' * 64)
        with self.code('binary_mismatch'):
            await tunnel.start()
        self.assertEqual((tunnel.state()['state'], tunnel.state()['error']), ('failed', 'binary_mismatch'))
        self.assertEqual(hashlib.sha256(self.binary.read_bytes()).hexdigest(), t.binary_sha256(self.binary))
        if os.name != 'nt':
            for mode, code in ((0o702, 'unsafe_binary'), (0o600, 'binary_not_executable')):
                self.binary.chmod(mode)
                with self.code(code):
                    await self.tunnel('ok', sha256='0' * 64).start()
        empty = self.folder / 'empty.exe'
        empty.touch(mode=0o700)
        for place in (empty, *(['/dev/null'] if os.name != 'nt' else ())):
            with self.code('invalid_binary'):
                t.binary_sha256(place)
        # Windows has no mode for programs. It starts only `.exe` itself and gives `.cmd` to an interpreter.
        script = self.folder / 'client.cmd'
        script.write_text('echo', encoding='utf-8')
        script.chmod(0o700)
        with patch.object(t, 'os', SimpleNamespace(**{**vars(os), 'name': 'nt'})), self.code('binary_not_executable'):
            t.binary_sha256(script)
        self.binary.unlink()
        with self.code('binary_missing'):
            await tunnel.start()
        self.assertEqual(self.launches(), [])

    async def test_replacement_during_the_launch_is_noticed(self):
        tunnel = self.tunnel('mutate')
        with self.code('binary_changed'):
            await tunnel.start()
        self.assertGone(tunnel.state()['port'])
        # The new content no longer matches either, so a restart cannot bring it back.
        with self.code('binary_mismatch'):
            await tunnel.start()
        self.assertEqual(len(self.launches()), 1)

    async def test_failed_starts_have_a_reason_and_leave_nothing(self):
        for text, code in (('x509: certificate signed by unknown authority for t.example.com', 'resolver_certificate'),
                           ('dial tcp 10.1.1.1:853: connect: connection refused', 'resolver_unreachable'),
                           ('flag provided but not defined: -dot', 'unsupported_binary'),
                           ('parsing -utls: unknown TLS fingerprint "Firefox_1"', 'invalid_utls'),
                           ('dial tcp: lookup pubkey.example: no such host', 'resolver_unreachable'),
                           ('dial tcp 10.1.1.1:853: connectex: A connection attempt failed', 'resolver_unreachable'),
                           ('something new', 'tunnel_exited')):
            with self.subTest(text=text), self.code(code):
                await self.tunnel('exit:' + text).start()
        (self.folder / 'launches').unlink()
        tunnel = self.tunnel('hang', ready_timeout=1.2)
        with self.code('tunnel_not_ready'):
            await tunnel.start()
        self.assertEqual(len(self.launches()), 1)
        self.assertEqual(list(self.temp.iterdir()), [])

    async def test_a_foreign_listener_is_never_taken_for_the_client(self):
        busy = self.echo.sockets[0].getsockname()[1]
        with self.code('port_in_use'):
            await self.tunnel('ok', port=busy).start()
        self.assertEqual(self.launches(), [])
        # The same port lost in a race after the check: it answers, but our client has exited.
        with patch.object(t, '_reserve', lambda number: number), self.code('port_in_use'):
            await self.tunnel('exit:opening local listener: address already in use', port=busy, settle=5).start()

    async def test_unknown_log_format_needs_a_surviving_client(self):
        begun = time.monotonic()
        port = await self.tunnel('quiet', settle=.3).start()
        self.assertGreaterEqual(time.monotonic() - begun, .3)
        self.assertTrue(await self.roundtrip(port))

    async def test_restart_keeps_the_port_and_pauses_grow(self):
        tunnel = self.tunnel('ok', 'exit:a', 'exit:b', 'exit:c', 'ok', delays=(.03, .05, .07))
        pauses, real = [], t._first

        async def first(*waits, timeout=None):
            if timeout in (.03, .07) or timeout == .05 and waits[0].__qualname__ == 'Event.wait':
                pauses.append(timeout)
            return await real(*waits, timeout=timeout)
        port = await tunnel.start()
        with patch.object(t, '_first', first):
            os.kill(self.launches()[0]['pid'], signal.SIGTERM if os.name == 'nt' else signal.SIGKILL)
            await self.until(lambda: tunnel.state()['restarts'] == 1)
            self.assertEqual(tunnel.state()['error'], 'tunnel_exited')
            await self.until(lambda: tunnel.state()['state'] == 'ready')
        self.assertEqual(pauses, [.03, .05, .07, .07])
        self.assertEqual(tunnel.state(), dict(state='ready', port=port, restarts=4, error=None))
        self.assertTrue(await self.roundtrip(port))
        self.assertEqual(len(self.launches()), 5)

    async def test_a_dead_session_and_an_explicit_restart(self):
        tunnel = self.tunnel('deaf', 'ok')
        port = await tunnel.start()     # the readiness check itself opens the first dead stream
        await self.until(lambda: tunnel.state()['restarts'] == 1)
        await self.until(lambda: tunnel.state()['state'] == 'ready')
        self.assertTrue(await self.roundtrip(port))
        tunnel._delays = (60,)          # an explicit restart does not wait
        tunnel.restart()
        await self.until(lambda: len(self.launches()) == 3 and tunnel.state()['state'] == 'ready')
        self.assertTrue(await self.roundtrip(port))

    async def test_a_dead_udp_socket_is_replaced(self):
        # Printed by dnstt-client on Windows after an ICMP refusal. It never reads that socket again.
        tunnel = self.tunnel('dead:recvLoop: read udp [::]:50000: wsarecvfrom: forcibly closed', 'ok')
        port = await tunnel.start()
        await self.until(lambda: tunnel.state()['restarts'] == 1 and tunnel.state()['state'] == 'ready')
        self.assertTrue(await self.roundtrip(port))

    async def test_a_line_from_a_working_client_is_not_why_it_stopped(self):
        tunnel = self.tunnel('late:sendLoop: Post "https://a.example/?x=cannot read pubkey": connection refused', 'ok',
                             delays=(.3,))
        port = await tunnel.start()
        await self.until(lambda: tunnel.state()['restarts'] == 1)
        self.assertEqual((tunnel.state()['state'], tunnel.state()['error']), ('restarting', 'tunnel_exited'))
        await self.until(lambda: tunnel.state()['state'] == 'ready')
        self.assertTrue(await self.roundtrip(port))

    async def test_close_during_a_start_ends_both(self):
        for turns in (0, 1, 2):         # before the first step of the launch and right after it
            tunnel = self.tunnel('hang')
            task = asyncio.create_task(tunnel.start())
            for _ in range(turns):
                await asyncio.sleep(0)
            if turns == 2:
                await self.until(self.launches)
            await tunnel.close()
            if turns:
                with self.subTest(turns=turns), self.code('tunnel_closed'):
                    await asyncio.wait_for(task, 5)
                self.assertEqual((tunnel.state()['state'], tunnel.state()['error']), ('stopped', None))
                self.assertEqual(list(self.temp.iterdir()), [])
            else:                       # nothing had begun, so there was nothing to close
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def test_an_unforeseen_error_reaches_the_caller(self):
        async def unable(*args, **options):
            raise NotImplementedError   # what a Windows selector loop does
        tunnel = self.tunnel('ok')
        with patch.object(asyncio, 'create_subprocess_exec', unable), self.code('tunnel_start_failed'):
            await asyncio.wait_for(tunnel.start(), 5)
        self.assertEqual((tunnel.state()['state'], tunnel.state()['error']), ('failed', 'tunnel_start_failed'))
        self.assertEqual(list(self.temp.iterdir()), [])

    async def test_every_close_waits_until_nothing_is_left(self):
        launch, cleanup = asyncio.create_subprocess_exec, t._Child.stop
        made, stopping = [], asyncio.Event()

        async def record(*args, **options):
            made.append(await launch(*args, **options))
            return made[-1]

        async def stop(child):
            stopping.set()
            await asyncio.sleep(.05)    # a second cancellation would end it here
            await cleanup(child)
        with patch.object(asyncio, 'create_subprocess_exec', record), patch.object(t._Child, 'stop', stop):
            tunnel = self.tunnel('ok')
            port = await tunnel.start()
            impatient, first = (asyncio.create_task(tunnel.close()) for _ in range(2))
            await stopping.wait()       # the cleanup is under way when the last one comes
            impatient.cancel()
            await tunnel.close()
            self.assertGone(port)
            self.assertEqual([item.returncode for item in made if item.returncode is None], [])
            await first
            self.assertTrue(made)
            self.assertEqual(tunnel.state()['state'], 'stopped')
            # A close() that began before it does not end the next run.
            port = await tunnel.start()
            self.assertTrue(await self.roundtrip(port))

    async def test_a_connection_to_itself_is_not_a_listener(self):
        # Linux does this when the chosen source port equals the free port being asked.
        async def itself(name, port):
            return Mock(), Mock(**{'get_extra_info.return_value': (name, port)})
        with patch.object(asyncio, 'open_connection', itself):
            self.assertFalse(await t._accepts(7000))
        self.assertTrue(await t._accepts(self.echo.sockets[0].getsockname()[1]))
        self.assertFalse(await t._accepts(t._reserve(0)))

    async def test_a_changed_program_stops_the_restarts(self):
        tunnel = self.tunnel('ok')
        port = await tunnel.start()
        with self.binary.open('a') as out:
            out.write('#')
        tunnel.restart()
        await self.until(lambda: tunnel.state()['state'] == 'failed')
        self.assertEqual(tunnel.state()['error'], 'binary_mismatch')
        self.assertGone(port)
        self.assertEqual(len(self.launches()), 1)

    async def test_cancelled_start_kills_the_client(self):
        tunnel = self.tunnel('hang')
        task = asyncio.create_task(tunnel.start())
        await self.until(lambda: len(self.launches()) == 1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(list(self.temp.iterdir()), [])
        if os.name != 'nt':
            pid = self.launches()[0]['pid']
            with self.assertRaises(ProcessLookupError):
                for _ in range(100):
                    os.kill(pid, 0)
                    await asyncio.sleep(.02)

    async def test_the_client_dies_with_a_crashed_owner(self):
        made = self.tunnel('ok').settings
        code = ('import asyncio, json, os, sys\n'
                'from proxy_workbench.unblock.ways import dns_tunnel as t\n'
                'values = json.loads(sys.argv[1])\n'
                'if os.name == "nt":\n'
                '    real = t.command\n'
                '    t.command = lambda *args: [sys.executable, *real(*args)]\n'
                'async def main():\n'
                '    print(await t.Tunnel(t.Settings(**values)).start(), flush=True)\n'
                '    sys.stdin.readline()\n'
                '    os._exit(1)\n'
                'asyncio.run(main())\n')
        values = {name: getattr(made, name) for name in ('domain', 'public_key', 'resolver', 'transport',
                                                         'target_kind', 'binary', 'sha256')}
        with subprocess.Popen([sys.executable, '-c', code, json.dumps(values)], cwd=ROOT, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, env=dict(os.environ, TMPDIR=str(self.temp), TEMP=str(self.temp),
                                                               TMP=str(self.temp))) as owner:
            port = int(await asyncio.to_thread(owner.stdout.readline))
            self.assertTrue(await self.roundtrip(port))
            owner.stdin.write(b'\n')
            owner.stdin.flush()
            await asyncio.to_thread(owner.wait, 5)
        gone = await asyncio.to_thread(eventually, lambda: refused(port))
        if not gone:                    # do not leave it behind for the failure being reported
            os.kill(self.launches()[0]['pid'], signal.SIGTERM)
        self.assertTrue(gone, 'orphaned client')


class WindowsJobTest(Codes):
    """The calls that tie the client to this process, against a recorded kernel."""

    def job(self, assigned=1, exited=None):
        calls = []

        class Kernel:
            def CreateJobObjectW(self, *args):
                return 41

            def SetInformationJobObject(self, job, kind, limits, size):
                calls.append(('limit', job, kind, limits._obj.flags))
                return 1

            def CloseHandle(self, handle):
                calls.append(('close', handle))
                return 1
        kernel, client = Kernel(), Mock(_handle=77, **{'poll.return_value': exited})
        kernel.AssignProcessToJobObject = Mock(side_effect=lambda *args: calls.append(('assign', *args)) or assigned)
        process = Mock()
        process._transport.get_extra_info = {'subprocess': client}.get
        from proxy_workbench.vpn.wireguard import port_job as wireguard_port_job
        with patch.object(wireguard_port_job, '_kernel', lambda: kernel):
            return t._windows_job(process), calls

    def test_the_job_kills_on_close(self):
        close, calls = self.job()
        self.assertEqual(calls, [('limit', 41, 9, 0x2000), ('assign', 41, 77)])
        close()
        self.assertEqual(calls[-1], ('close', 41))

    def test_a_client_outside_the_job_is_not_used(self):
        with self.code('tunnel_start_failed'):
            self.job(assigned=0)
        close, calls = self.job(assigned=0, exited=1)   # its own log has the reason
        self.assertIsNone(close)
        self.assertEqual(calls[-1], ('close', 41))


@unittest.skipUnless(DATA, 'needs a verified core in PROXY_WORKBENCH_TEST_CORE_DATA')
class LiveCoreTest(TunnelTest):
    """The real Mihomo dials the node through the fake client, local addresses only."""

    def setUp(self):
        super().setUp()
        from proxy_workbench.vpn.distribution import resolve_pinned
        self.core = str(resolve_pinned(Path(DATA))[0])

    def config(self, value):
        path = self.folder / 'config.json'
        path.write_text(json.dumps(value))
        return [self.core, '-d', str(self.folder), '-f', str(path)]

    async def test_core_reaches_the_service_through_the_tunnel(self):
        class Page(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header('Content-Length', '4')
                self.end_headers()
                self.wfile.write(b'open')

            def log_message(self, *args):
                pass
        page = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Page)
        threading.Thread(target=page.serve_forever, daemon=True).start()
        self.addCleanup(page.server_close)
        self.addCleanup(page.shutdown)
        mixed, socks = t._reserve(0), t._reserve(0)
        login = Node.build({'type': 'socks5', 'server': '10.9.9.9', 'port': 1, 'username': 'u', 'password': 'p'})
        self.modes('ok')
        tunnel = t.Tunnel(settings(binary=self.binary, sha256=t.binary_sha256(self.binary), upstream=login,
                                   resolver=f'127.0.0.1:{socks}'), delays=(.05,))
        self.addAsyncCleanup(tunnel.close)
        node = t.to_node(await tunnel.start(), tunnel.settings)
        command = self.config({
            'mixed-port': mixed, 'bind-address': '127.0.0.1', 'allow-lan': False, 'log-level': 'silent',
            'dns': {'enable': False}, 'proxies': [node.outbound('dns')], 'rules': ['MATCH,dns'],
            'listeners': [{'name': 'far', 'type': 'socks', 'listen': '127.0.0.1', 'port': socks, 'proxy': 'DIRECT',
                           'users': [{'username': 'u', 'password': 'p'}]}]})
        core = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(core.wait, 5)
        self.addCleanup(core.kill)
        await self.until(lambda: not refused(mixed) and not refused(socks), 10)

        async def fetch():
            reader, writer = await asyncio.open_connection('127.0.0.1', mixed)
            here = f'127.0.0.1:{page.server_port}'
            writer.write(f'GET http://{here}/ HTTP/1.1\r\nHost: {here}\r\nConnection: close\r\n\r\n'.encode())
            try:
                return await asyncio.wait_for(reader.read(), 6)
            finally:
                writer.close()
        async with asyncio.timeout(8):  # the core opens its ports a moment before it accepts work
            while not (await fetch()).endswith(b'\r\n\r\nopen'):
                await asyncio.sleep(.05)
        # The answer really came through the client: it dies, and the same node works again later.
        os.kill(self.launches()[0]['pid'], signal.SIGTERM if os.name == 'nt' else signal.SIGKILL)
        await self.until(lambda: tunnel.state()['restarts'] == 1 and tunnel.state()['state'] == 'ready')
        self.assertTrue((answer := await fetch()).endswith(b'\r\n\r\nopen'), answer)
        await tunnel.close()
        self.assertFalse((await fetch()).endswith(b'open'))

    def derived(self):
        """Every kind of node, as the core gets it."""
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        key = ed25519.Ed25519PrivateKey.generate()
        private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.OpenSSH,
                                    serialization.NoEncryption()).decode()
        public = key.public_key().public_bytes(serialization.Encoding.OpenSSH,
                                               serialization.PublicFormat.OpenSSH).decode()
        far = {'server': 'exit.example.net', 'port': 443}
        yield t.to_node(7000, settings()).outbound('plain')
        for number, options in enumerate((
                dict(far, type='ssh', username='u', **{'private-key': private, 'host-key': [public]}),
                VLESS, dict(VLESS, network='ws', **{'ws-opts': {'path': '/x'}}), dict(VLESS, tls=False, network='http'),
                dict(VLESS, tls=False, network='grpc'),
                dict(far, type='trojan', password='p'), dict(far, type='anytls', password='p'),
                dict(far, type='ss', cipher='aes-128-gcm', password='p', udp=True),
                dict(far, type='vmess', uuid=VLESS['uuid'], alterId=0, cipher='auto', tls=True),
                dict(far, type='http', tls=True))):
            made = settings(target_kind='node', upstream=Node.build(options))
            yield t.to_node(7000, made).outbound(f'n{number}')

    async def test_core_accepts_derived_nodes_and_names_the_real_server(self):
        bare, kinds = dict(VLESS, tls=False, alpn=['http/1.1']), {}    # so that headers can be read
        for name, options in (('ws', dict(bare, type='vmess', alterId=0, cipher='auto', network='ws')),
                              ('http', dict(bare, network='http')), ('xhttp', dict(bare, network='xhttp')),
                              ('split', dict(bare, network='xhttp', **{'xhttp-opts': {
                                  'mode': 'packet-up', 'download-settings': {'server': 'exit.example.net', 'port': 443}}}))):
            heads = []

            async def take(reader, writer, heads=heads):
                with contextlib.suppress(OSError, asyncio.IncompleteReadError):
                    heads.append((await reader.readuntil(b'\r\n\r\n')).lower())
                writer.close()
            end = await asyncio.start_server(take, '127.0.0.1', 0)
            self.addCleanup(end.close)
            node = t.to_node(end.sockets[0].getsockname()[1], settings(target_kind='node', upstream=Node.build(options)))
            kinds[name] = node, t._reserve(0), heads
        log = self.folder / 'core.log'
        with log.open('wb') as out:
            core = subprocess.Popen(self.config({
                'log-level': 'error', 'dns': {'enable': False}, 'rules': ['MATCH,REJECT'],
                'proxies': [*self.derived(), *(node.outbound(name) for name, (node, _, _) in kinds.items())],
                'listeners': [{'name': f'in-{name}', 'type': 'mixed', 'listen': '127.0.0.1', 'port': port, 'proxy': name}
                              for name, (_, port, _) in kinds.items()]}), stdout=out, stderr=out)
        self.addCleanup(core.wait, 5)
        self.addCleanup(core.kill)
        await self.until(lambda: core.poll() is not None or not any(refused(port) for _, port, _ in kinds.values()), 10)
        self.assertIsNone(core.poll(), log.read_bytes()[-600:])
        for name, (_, port, heads) in kinds.items():
            # With split downloads both directions have to arrive here.
            wanted = {b'get', b'post'} if name == 'split' else {b'post'} if name == 'xhttp' else {b'get'}
            async with asyncio.timeout(8):  # the core opens its ports a moment before it accepts work
                while wanted - {head.split()[0] for head in heads}:
                    _, writer = await asyncio.open_connection('127.0.0.1', port)
                    writer.write(b'CONNECT far.example:443 HTTP/1.1\r\nHost: far.example:443\r\n\r\nhello')
                    for _ in range(20):
                        await asyncio.sleep(.02)
                        if not wanted - {head.split()[0] for head in heads}:
                            break
                    writer.close()
            for head in heads:
                with self.subTest(name=name, head=head):
                    self.assertIn(b'\r\nhost: exit.example.net\r\n', head)
                    self.assertNotIn(b'127.0.0.1', head)


# Only the live scenarios belong to the subclass.
for _name in [name for name in dir(TunnelTest) if name.startswith('test_')]:
    setattr(LiveCoreTest, _name, None)


if __name__ == '__main__':
    unittest.main()
