"""The personal server: keys, files, cover checks, a simulated install and a live core.

The installer runs its real remote program against a temporary tree. Only the
system tools (ssh, systemctl, ufw, useradd) are small scripts that keep state.
"""
import ast
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import gzip
import hashlib
import http.client
import http.server
import ipaddress
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import AsyncMock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.unblock.servers import server, install as server_install
from proxy_workbench.unblock.nodes.model import UnblockError


LIVE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
COVER, DOMAIN = 'cover.example.org', 'mine.example.net'


def plan(**options):
    return server.create_plan(options.pop('address', '203.0.113.9'), **{'cover': COVER, 'now': 1.797e9, **options})


def secrets_of(value):
    found = [value.private_key, value.obfs_password, value.certificate_key]
    for user in value.users:
        found += [user.uuid, user.short_id, user.password]
    return found + ([value.ws_path] if value.ws_path else [])


def free_port(kind=socket.SOCK_STREAM):
    with socket.socket(type=kind) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def serve(case, body, context=None, posts=None, gate=None, address='127.0.0.1'):
    """A local web server that gives `body` to every GET until the test ends."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if gate:
                gate.wait(5)
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            posts.append(self.path)
            self.send_error(404)

        def log_message(self, *_):
            pass

    class Server(http.server.ThreadingHTTPServer):
        address_family = socket.AF_INET6 if ':' in address else socket.AF_INET

    site = Server((address, 0), Handler)
    site.handle_error = lambda *_: None                 # refused clients leave in the middle
    if context:
        site.socket = context.wrap_socket(site.socket, server_side=True, do_handshake_on_connect=False)
    case.addCleanup(site.server_close)
    case.addCleanup(site.shutdown)
    threading.Thread(target=site.serve_forever, kwargs=dict(poll_interval=0.05), daemon=True).start()
    return site.server_port


def resolver(case, records):
    """A DNS server on 127.0.0.1. `records` maps a name to its addresses, any other name has none."""
    sock = socket.socket(type=socket.SOCK_DGRAM)
    case.addCleanup(sock.close)
    sock.bind(('127.0.0.1', 0))

    def run():
        with suppress(OSError):
            while True:
                query, sender = sock.recvfrom(2048)
                labels, at = [], 12
                while query[at]:
                    labels.append(query[at + 1:at + 1 + query[at]].decode())
                    at += query[at] + 1
                kind = query[at + 2]                    # 1 is A, 28 is AAAA
                found = [ip for ip in records.get('.'.join(labels), ()) if (':' in ip) == (kind == 28)]
                answer = query[:2] + b'\x81\x80\0\1' + struct.pack('!HHH', len(found), 0, 0) + query[12:at + 5]
                for ip in found:
                    raw = ipaddress.ip_address(ip).packed
                    answer += b'\xc0\x0c' + struct.pack('!HHIH', kind, 1, 60, len(raw)) + raw
                sock.sendto(answer, sender)
    threading.Thread(target=run, daemon=True).start()
    return sock.getsockname()[1]


def config(value):
    return json.loads(server.render_server(value)['config.yaml'])


class Codes(unittest.TestCase):
    def refused(self, code, call, *args, **kwargs):
        with self.assertRaises(UnblockError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception


class Curve(unittest.TestCase):
    def test_rfc7748(self):
        one = server.x25519(bytes.fromhex('a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4'),
                            bytes.fromhex('e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c'))
        self.assertEqual(one.hex(), 'c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552')
        nine = (9).to_bytes(32, 'little')
        self.assertEqual(server.x25519(nine, nine).hex(),
                         '422c8e7a6227d7bca1350b3e2bb7279f7897b87bb6854b783c60e80311ae3079')
        alice = bytes.fromhex('77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a')
        bob = bytes.fromhex('5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb')
        self.assertEqual(server.x25519(alice).hex(),
                         '8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a')
        for mine, theirs in ((alice, bob), (bob, alice)):
            self.assertEqual(server.x25519(mine, server.x25519(theirs)).hex(),
                             '4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742')

    def test_agrees_with_openssl(self):
        for _ in range(8):
            raw = os.urandom(32)
            expected = X25519PrivateKey.from_private_bytes(raw).public_key().public_bytes_raw()
            self.assertEqual(server.x25519(raw), expected)
        with self.assertRaises(ValueError):
            server.x25519(bytes(31))


class Plans(Codes):
    def test_new_plan_is_unique_and_complete(self):
        one, two = plan(users=3, domain=DOMAIN), plan(users=3, domain=DOMAIN)
        self.assertFalse(set(secrets_of(one)) & set(secrets_of(two)))
        self.assertEqual(len(set(secrets_of(one))), 3 + 3 * 3 + 1)
        self.assertEqual([user.name for user in one.users], ['user-1', 'user-2', 'user-3'])
        self.assertEqual((one.port, one.hysteria_port, one.cdn_port), (443, 443, 8443))
        self.assertEqual(plan(port=8443, domain=DOMAIN).cdn_port, 2053)
        self.assertEqual([u.name for u in plan(users=['Анна', ' my  phone ']).users], ['Анна', 'my phone'])
        self.assertIsNone(plan(hysteria=False).hysteria_port)
        raw = base64.urlsafe_b64decode(one.private_key + '=')
        self.assertEqual((raw[0] & 7, raw[31] >> 6), (0, 1))

    def test_bad_input(self):
        for code, options in (
            ('invalid_server', dict(address='a b')), ('invalid_port', dict(port=0)),
            ('invalid_cover', dict(cover='203.0.113.1')), ('invalid_cover', dict(cover='localhost')),
            ('invalid_cover', dict(cover=DOMAIN, domain=DOMAIN)), ('invalid_user', dict(users=0)),
            ('invalid_user', dict(users=65)), ('invalid_user', dict(users=['a', 'a'])),
            ('invalid_user', dict(users=['a\n'*20])), ('port_conflict', dict(domain=DOMAIN, cdn_port=443)),
            ('invalid_domain', dict(domain='1.2.3.4')), ('invalid_domain', dict(cdn_port=8443)),
            ('invalid_cdn_sources', dict(domain=DOMAIN, cdn_sources=('10.0.0.1/8; drop',))),
        ):
            with self.subTest(options=options):
                self.refused(code, plan, **options)

    def test_secrets_stay_out_of_text(self):
        value = plan(users=2, domain=DOMAIN)
        shown = repr(value) + str(value) + json.dumps(value.public()) + repr(value.users[0])
        shown += repr(server_install.Access('203.0.113.9', 'root', '/key', KEY))
        for secret in secrets_of(value):
            self.assertNotIn(secret, shown)

    def test_storage(self):
        value = plan(users=2, domain=DOMAIN)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, 'servers', 'one.json')
            server.save_plan(path, plan())
            server.save_plan(path, value)
            with patch.object(server.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
                server.save_plan(path, plan())
            self.assertEqual(server.load_plan(path), value)
            self.assertEqual(os.listdir(path.parent), ['one.json'])
            if os.name == 'posix':
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.refused('plan_not_found', server.load_plan, Path(temp, 'none'))
            stored = value.to_dict()
            for change in (dict(schema=2), dict(cover='bad name'), dict(ws_path='/x" }'), dict(port='443'),
                           dict(users=[]), dict(extra=1), dict(private_key='AAAA'), dict(cdn_sources=['x']),
                           dict(users=[dict(stored['users'][0], short_id='zz')]), dict(cdn_port=None)):
                path.write_text(json.dumps(dict(stored, **change)))
                with self.subTest(change=change):
                    error = self.refused('invalid_plan', server.load_plan, path)
                    self.assertIsNone(error.detail)

    def test_users(self):
        one = plan()
        two = server.add_user(server.add_user(one), 'Анна')
        self.assertEqual([u.name for u in two.users], ['user-1', 'user-2', 'Анна'])
        self.assertEqual(two.users[0], one.users[0])
        self.refused('user_exists', server.add_user, two, 'Анна')
        left = server.remove_user(two, 'user-1')
        gone = one.users[0]
        rendered = b''.join(server.render_server(left).values()).decode()
        for secret in (gone.uuid, gone.short_id, gone.password):
            self.assertNotIn(secret, rendered)
        self.assertEqual(left.private_key, one.private_key)
        self.refused('user_not_found', server.remove_user, left, 'user-1')
        self.refused('last_user', server.remove_user, one, 'user-1')
        self.refused('too_many_users', server.add_user, plan(users=64), 'more')

    def test_rotate_replaces_every_secret(self):
        old = plan(users=2, domain=DOMAIN)
        for _ in range(8):
            new = server.rotate(old)
            self.assertFalse(set(secrets_of(old)) & set(secrets_of(new)))
            self.assertNotEqual(new.port, old.port)
            self.assertNotEqual(new.port, new.cdn_port)
            self.assertEqual(new.hysteria_port, new.port)
        self.assertEqual((new.cover, new.domain, new.rotation), (COVER, DOMAIN, 1))
        self.assertEqual([u.name for u in new.users], [u.name for u in old.users])
        self.assertEqual(server.rotate(old, port=9443).port, 9443)
        self.refused('port_conflict', server.rotate, old, port=8443)


class Rendering(unittest.TestCase):
    def test_listeners(self):
        value = plan(users=2, domain=DOMAIN)
        rendered = config(value)
        reality, hysteria, cdn = rendered['listeners']
        self.assertEqual((reality['type'], reality['port'], reality['listen']), ('vless', 443, '0.0.0.0'))
        self.assertEqual(reality['reality-config'], {
            'dest': f'{COVER}:443', 'proxy': 'DIRECT', 'private-key': value.private_key,
            'short-id': [u.short_id for u in value.users], 'server-names': [COVER],
            'max-time-difference': 120_000_000})
        self.assertNotIn('', reality['reality-config']['short-id'])
        self.assertEqual({u['flow'] for u in reality['users']}, {'xtls-rprx-vision'})
        self.assertEqual((hysteria['obfs'], hysteria['masquerade']), ('salamander', f'https://{COVER}'))
        self.assertEqual(hysteria['users'], {u.name: u.password for u in value.users})
        self.assertEqual((cdn['ws-path'], cdn['port']), (value.ws_path, 8443))
        self.assertTrue(all('flow' not in u for u in cdn['users']))
        self.assertEqual(config(plan(address='2001:db8::1'))['listeners'][0]['listen'], '::')
        self.assertEqual(len(config(plan(hysteria=False))['listeners']), 1)

    def test_nothing_else_is_reachable(self):
        rendered = config(plan(domain=DOMAIN))
        self.assertEqual(set(rendered), {'mode', 'allow-lan', 'ipv6', 'log-level', 'find-process-mode',
                                         'geo-auto-update', 'profile', 'dns', 'listeners', 'rules'})
        # A resolver of the server's own, without an open port. `LiveCore` proves what the filter does.
        self.assertNotIn('listen', rendered['dns'])
        self.assertEqual(rendered['dns']['nameserver'], ['system'])
        self.assertEqual(rendered['rules'][-1], 'MATCH,DIRECT')
        for network in ('127.0.0.0/8', '169.254.0.0/16', '10.0.0.0/8', '168.63.129.16/32', '::1/128', 'fc00::/7'):
            self.assertIn(f'IP-CIDR{"6" * (":" in network)},{network},REJECT', rendered['rules'])
            self.assertIn(network, rendered['dns']['fallback-filter']['ipcidr'])

    def test_unit(self):
        unit = server.render_server(plan())['proxy-workbench-server.service'].decode()
        for line in ('User=pwb-server', 'AmbientCapabilities=CAP_NET_BIND_SERVICE',
                     'CapabilityBoundingSet=CAP_NET_BIND_SERVICE', 'NoNewPrivileges=yes', 'ProtectSystem=strict'):
            self.assertIn(line + '\n', unit)
        self.assertIn(f'/mihomo-{server.core_version()} -d /var/lib/proxy-workbench-server '
                      '-f /etc/proxy-workbench-server/config.yaml\n', unit)

    def test_firewall_opens_only_needed_ports(self):
        rules = json.loads(server.render_server(plan(port=8443, hysteria=False))['firewall.json'])
        limits = rules.pop('chains'), rules.pop('table')
        self.assertEqual(rules, dict(
            ufw=['allow 8443/tcp'], iptables=['-p tcp -m tcp --dport 8443'], ip6tables=['-p tcp -m tcp --dport 8443'],
            nft={family: ['tcp dport 8443 accept'] for family in ('ip', 'ip6', 'inet')}))
        self.assertNotIn('INPUT', json.dumps(limits))       # nothing to narrow without a CDN
        sources = ('192.0.2.0/24', '198.51.100.7/32', '2001:db8::/32')
        files = server.render_server(plan(domain=DOMAIN, cdn_sources=sources))
        rules = json.loads(files['firewall.json'])
        self.assertEqual(rules['ufw'], [
            'allow 443/tcp', 'allow 443/udp', 'allow from 192.0.2.0/24 to any port 8443 proto tcp',
            'allow from 198.51.100.7 to any port 8443 proto tcp',
            'allow from 2001:db8::/32 to any port 8443 proto tcp'])
        self.assertEqual(rules['iptables'][2:], [
            f'-s {network} -p tcp -m tcp --dport 8443' for network in sources[:2]])
        self.assertEqual(rules['ip6tables'][2:], ['-s 2001:db8::/32 -p tcp -m tcp --dport 8443'])
        table = files['nftables.conf'].decode()
        self.assertEqual(table, rules['table'])
        self.assertIn('policy accept;', table)
        self.assertRegex(table, r'ip6 daddr \{[^}]+\} drop comment "proxy-workbench-server [0-9a-f]{12}"\n')
        self.assertNotIn('443 accept\n\t\ttcp dport 443', table)

    def test_limits_of_the_service(self):
        """The same limits for nftables and for iptables. Both were loaded into real kernels by hand."""
        rules = json.loads(server.render_server(plan(domain=DOMAIN, cdn_sources=('192.0.2.0/24',)))['firewall.json'])
        incoming, outgoing = rules['table'].split('\tchain ')[1:]
        self.assertEqual(incoming.splitlines()[2:5], [
            '\t\tiifname "lo" accept', '\t\tip saddr { 192.0.2.0/24 } tcp dport 8443 accept',
            '\t\ttcp dport 8443 drop'])
        self.assertEqual(outgoing.splitlines()[2:4], ['\t\tudp dport 53 accept', '\t\ttcp dport 53 accept'])
        name = rules['chains']['iptables'][0][3:-4]
        for tool, family, networks in (('iptables', 'ip', ('10.0.0.0/8', '127.0.0.0/8', '169.254.0.0/16')),
                                       ('ip6tables', 'ip6', ('::1/128', 'fc00::/7'))):
            line = next(row for row in outgoing.splitlines() if f' {family} daddr' in row)
            self.assertTrue(line.startswith(f'\t\tmeta skuid "pwb-server" ct direction original {family} daddr {{ '))
            chain = rules['chains'][tool]
            for network in networks:
                self.assertRegex(line, r'[{,] ' + re.escape(network) + '[, ]')
                self.assertIn(f'-A {name}-out -d {network} -j DROP', chain)
            self.assertIn(f'-A {name}-out -p udp -m udp --dport 53 -j RETURN', chain)
            jump = f'-I OUTPUT -m owner --uid-owner pwb-server -m conntrack --ctdir ORIGINAL -j {name}-out'
            self.assertIn(jump, chain)
            allowed = [f'-A {name}-in -s 192.0.2.0/24 -j RETURN'] if tool == 'iptables' else []
            self.assertEqual(chain[-3 - len(allowed):], [f'-N {name}-in', *allowed, f'-A {name}-in -j DROP',
                             f'-I INPUT ! -i lo -p tcp -m tcp --dport 8443 -j {name}-in'])

    def test_clients_match_the_server(self):
        value = plan(users=['a', 'b'], domain=DOMAIN)
        reality, hysteria, cdn = config(value)['listeners']
        nodes = server.client_nodes(value, 'b')
        self.assertEqual([node.kind for node in nodes], ['vless', 'hysteria2', 'vless'])
        first, second, third = (node.options for node in nodes)
        self.assertEqual(first['uuid'], reality['users'][1]['uuid'])
        self.assertEqual(first['reality-opts']['short-id'], reality['reality-config']['short-id'][1])
        private = base64.urlsafe_b64decode(value.private_key + '=')
        public = X25519PrivateKey.from_private_bytes(private).public_key().public_bytes_raw()
        self.assertEqual(first['reality-opts']['public-key'], base64.urlsafe_b64encode(public).decode().rstrip('='))
        self.assertEqual(second['password'], hysteria['users']['b'])
        digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert(hysteria['certificate'])).hexdigest()
        self.assertEqual(second['fingerprint'], digest)
        self.assertNotIn('skip-cert-verify', second)
        self.assertEqual((third['server'], third['ws-opts']['path']), (DOMAIN, cdn['ws-path']))
        self.assertEqual(len({node.name for node in server.client_nodes(value)}), 6)
        with self.assertRaises(UnblockError):
            server.client_nodes(value, 'c')


class Site:
    """A TLS site on 127.0.0.1, with the faults a bad cover can have."""

    def __init__(self, folder, name=COVER, *, protocols=('h2', 'http/1.1'), head='200 OK', version=None, curve=None):
        self.head, self.requests = head, []
        certificate, key = server._certificate(name, time.time())
        self.cafile = str(Path(folder, f'{os.urandom(4).hex()}.pem'))
        Path(self.cafile).write_text(certificate + key)
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(self.cafile)
        self.context.set_alpn_protocols(list(protocols))
        if version:
            self.context.maximum_version = version
        if curve:
            self.context.set_ecdh_curve(curve)

    async def _answer(self, reader, writer):
        with suppress(OSError, EOFError, ValueError):
            self.requests.append(await reader.readuntil(b'\r\n\r\n'))
            writer.write(f'HTTP/1.1 {self.head}\r\nContent-Length: 5\r\nConnection: close\r\n\r\ncover'.encode())
            await writer.drain()
        writer.close()

    async def __aenter__(self):
        self.server = await asyncio.start_server(self._answer, '127.0.0.1', 0, ssl=self.context)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *_):
        self.server.close()


class CoverSites(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(logging.getLogger('asyncio'), 'disabled', True))

    async def check(self, site, name=COVER):
        async with site:
            return await server.check_cover(name, address='127.0.0.1', port=site.port, cafile=site.cafile, timeout=3)

    async def test_good_cover(self):
        site = Site(self.folder)
        found = await self.check(site)
        self.assertEqual(found, server.Cover(COVER, tls13=True, x25519=True, http2=True, certificate=True))
        self.assertIn(f'Host: {COVER}\r\n'.encode(), site.requests[-1])

    async def test_each_fault_has_its_own_name(self):
        for code, options in (
            ('tls13', dict(version=ssl.TLSVersion.TLSv1_2)), ('x25519', dict(curve='prime256v1')),
            ('http2', dict(protocols=('http/1.1',))),
            ('redirect', dict(head='301 Moved\r\nLocation: https://www.example.org/')),
            ('certificate', dict(name='other.example.org')),
        ):
            with self.subTest(code=code):
                found = await self.check(Site(self.folder, **options))
                self.assertEqual((found.ok, found.problems), (False, (code,)))
                self.assertEqual(found.redirect, 'www.example.org' if code == 'redirect' else None)

    async def test_same_name_redirect_and_shared_cdn(self):
        for place in (f'https://{COVER}/en', '/en'):
            self.assertTrue((await self.check(Site(self.folder, head=f'302 Found\r\nLocation: {place}'))).ok)
        found = await self.check(Site(self.folder, head='200 OK\r\nServer: cloudflare'))
        self.assertEqual((found.ok, found.warnings), (True, ('shared_cdn',)))

    async def test_unreachable(self):
        found = await server.check_cover(COVER, address='127.0.0.1', port=free_port(), timeout=1)
        self.assertEqual(found.problems, ('unreachable',))

    async def test_outside_view(self):
        value = plan()
        async with Site(self.folder) as site, Site(self.folder) as other:
            options = dict(address='127.0.0.1', cover_address='127.0.0.1', cover_port=site.port, cafile=site.cafile)
            found = await server.verify_outside(value, port=site.port, **options)
            self.assertEqual(found, dict(ok=True, cover=True, foreign_name=True, code=None))
            # A server with a certificate of its own gives itself away.
            found = await server.verify_outside(value, port=other.port, **options)
            self.assertEqual((found['ok'], found['code']), (False, 'cover_mismatch'))
            found = await server.verify_outside(value, port=free_port(), **options)
            self.assertEqual(found['code'], 'port_closed')
            # Trusted for the cover's name, yet not the cover's own certificate.
            options['cafile'] = other.cafile
            found = await server.verify_outside(value, port=other.port, **options)
            self.assertEqual((found['cover'], found['foreign_name'], found['code']),
                             (True, False, 'foreign_name_mismatch'))


KEY = Ed25519PrivateKey.generate().public_key().public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH).decode()


class Firewall(unittest.TestCase):
    """The program that runs on the server, with answers copied from the real tools' formats."""

    def setUp(self):
        self.root = self.enterContext(tempfile.TemporaryDirectory())
        self.space = dict(ROOT=self.root, PATH='', MARK=server.SERVICE, TABLE=server.TABLE)
        exec(server.FIREWALL_PROGRAM, self.space)
        self.answers = {}
        self.space['tool'] = self.tool
        self.rules = json.loads(server.render_server(
            plan(hysteria=False, domain=DOMAIN, cdn_sources=('192.0.2.0/24',)))['firewall.json'])

    def tool(self, *args, data=None):
        text = self.answers.get(' '.join(args))
        return None if text is None else subprocess.CompletedProcess(args, 0, text)

    def lines(self, rules=None):
        return self.space['firewall_text'](self.rules if rules is None else rules)

    def test_ufw_adds_and_removes_only_its_own(self):
        self.answers = {'ufw status': 'Status: active\n', 'ufw show added': (
            "Added user rules (see 'ufw status' for running firewall):\nufw allow 22/tcp\n"
            "ufw allow 443/tcp comment 'my site'\nufw allow 9443/tcp comment 'proxy-workbench-server'\n")}
        self.assertEqual(self.lines(), [
            'ufw allow from 192.0.2.0/24 to any port 8443 proto tcp comment proxy-workbench-server',
            'ufw --force delete allow 9443/tcp'])
        self.assertEqual(self.lines(self.space['NOTHING']), ['ufw --force delete allow 9443/tcp'])

    def test_ufw_without_ipv6(self):
        self.answers = {'ufw status': 'Status: active\n', 'ufw show added': (
            "ufw allow from 2001:db8::/32 to any port 8443 proto tcp comment 'proxy-workbench-server'\n")}
        rules = dict(self.rules, ufw=['allow from 2400:cb00::/32 to any port 8443 proto tcp'])
        Path(self.root, 'etc/default').mkdir(parents=True)
        for value, count in (('yes', 2), ('no', 0)):
            Path(self.root, 'etc/default/ufw').write_text(f'# IPV6=no\nIPV6={value}\nIPT_SYSCTL=/etc/ufw/sysctl.conf\n')
            self.assertEqual(len(self.lines(rules)), count)

    def test_iptables_only_when_closed(self):
        end = ' -m comment --comment proxy-workbench-server -j ACCEPT'
        self.answers = {'iptables -w -S INPUT': '-P INPUT ACCEPT\n-A INPUT -p tcp -m tcp --dport 22 -j ACCEPT\n'}
        self.assertEqual(self.lines(), [])
        # The default of Oracle Cloud images.
        self.answers['iptables -w -S INPUT'] += '-A INPUT -j REJECT --reject-with icmp-host-prohibited\n'
        added = ['-p tcp -m tcp --dport 443', '-s 192.0.2.0/24 -p tcp -m tcp --dport 8443']
        self.assertEqual(self.lines(), [f'iptables -w -I INPUT {rule}{end}' for rule in added])
        self.answers['iptables -w -S INPUT'] = '-P INPUT DROP\n' + ''.join(f'-A INPUT {r}{end}\n' for r in added)
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.lines(self.space['NOTHING']), [f'iptables -w -D INPUT {rule}{end}' for rule in added])

    def test_nftables(self):
        def chain(table, name='input', policy='drop', family='inet'):
            return dict(chain=dict(family=family, table=table, name=name, type='filter', hook='input', policy=policy))

        def rule(table, comment, handle):
            return dict(rule=dict(family='inet', table=table, chain='input', handle=handle, comment=comment, expr=[]))

        listing = [chain('filter'), chain('open', policy='accept'), chain('filter', 'INPUT', family='ip')]
        self.answers = {'nft -j list ruleset': json.dumps(dict(nftables=listing))}
        lines = self.lines()
        accept = [line for line in lines if line.startswith('nft insert')]
        self.assertRegex(accept[0], r'^nft insert rule inet filter input tcp dport 443 accept comment "[\w -]+"$')
        self.assertIn('ip saddr { 192.0.2.0/24 } tcp dport 8443 accept', accept[1])
        self.assertEqual(len(accept), 2)
        self.assertIn('nft table inet proxy_workbench_server {', lines)
        # The second run finds its rules by their comments and changes nothing.
        comments = [line.split('"')[1] for line in accept]
        mark = re.search('comment "([^"]+)"', self.rules['table'])[1]
        listing += [dict(table=dict(family='inet', name=server.TABLE)), rule('filter', comments[0], 5),
                    rule('filter', comments[1], 6), rule(server.TABLE, mark, 7)]
        self.answers = {'nft -j list ruleset': json.dumps(dict(nftables=listing))}
        self.assertEqual(self.lines(), [])
        self.assertEqual(self.lines(self.space['NOTHING']), [
            'nft delete rule inet filter input handle 5', 'nft delete rule inet filter input handle 6',
            'nft delete table inet proxy_workbench_server'])

    def test_chains_on_a_server_without_nftables(self):
        wanted = self.rules['chains']['iptables']
        opened = '-P INPUT ACCEPT\n-P OUTPUT ACCEPT\n'
        self.answers = {'iptables -w -S': opened, 'iptables -w -S INPUT': opened}
        self.assertEqual(self.lines(), ['iptables ' + row for row in wanted])
        (command, batch), = self.space['firewall_commands'](self.rules)
        self.assertEqual(command, ['iptables-restore', '-w', '--noflush'])
        self.assertEqual(batch, '\n'.join(['*filter', *wanted, 'COMMIT', '']))
        # As `iptables -S` prints them: chains first, then the rules, with a numeric account.
        loaded = ''.join(row + '\n' for row in sorted(wanted, key=lambda row: not row.startswith('-N')))
        loaded = opened + loaded.replace('-I ', '-A ').replace('pwb-server', '998')
        self.answers['iptables -w -S'] = loaded
        self.assertEqual(self.lines(), [])
        # A lost jump leaves a chain that limits nothing.
        self.answers['iptables -w -S'] = loaded.replace('-A INPUT', '-A FORWARD')
        self.assertEqual(self.lines()[-len(wanted):], ['iptables ' + row for row in wanted])
        self.answers['iptables -w -S'] = loaded
        removed = self.lines(self.space['NOTHING'])
        name = wanted[0][3:-4]
        self.assertEqual(sorted(removed), sorted([
            f'iptables -D OUTPUT -m owner --uid-owner 998 -m conntrack --ctdir ORIGINAL -j {name}-out',
            f'iptables -D INPUT ! -i lo -p tcp -m tcp --dport 8443 -j {name}-in',
            *(f'iptables -{flag} {name}-{end}' for flag in 'FX' for end in ('in', 'out'))]))
        self.assertTrue(max(i for i, row in enumerate(removed) if ' -D ' in row)
                        < min(i for i, row in enumerate(removed) if ' -X ' in row))
        # nftables does the same work, so the chains go away once it is there.
        self.answers['nft -j list ruleset'] = '{"nftables": []}'
        self.assertEqual(sum(row.startswith('iptables') for row in self.lines()), len(removed))

    def test_nftables_final_reject_counts_as_closed(self):
        base = dict(chain=dict(family='inet', table='f', name='in', type='filter', hook='input', policy='accept'))
        for expr, count in (([dict(counter=dict(packets=1, bytes=1)), dict(reject=dict(type='icmpx'))], 2),
                            ([dict(match={}), dict(drop=None)], 0)):
            rule = dict(rule=dict(family='inet', table='f', chain='in', handle=3, expr=expr))
            self.answers = {'nft -j list ruleset': json.dumps(dict(nftables=[base, rule]))}
            self.assertEqual(sum(line.startswith('nft insert') for line in self.lines()), count)


TOOLS = {
    # Remembers the mark of the last table it was given.
    'nft': r'''
[ -f "$C/nft" ] || exit 1
case "$*" in
"-j list ruleset") cat "$C/nft";;
"-f -") mark=$(sed -n 's/.*comment "\([^"]*\)".*/\1/p')
  [ -n "$mark" ] && mark="{\"table\": {\"name\": \"proxy_workbench_server\"}}, {\"rule\": {
    \"family\": \"inet\", \"table\": \"proxy_workbench_server\", \"chain\": \"output\", \"comment\": \"$mark\"}}"
  printf '{"nftables": [%s]}' "$mark" > "$C/nft";;
esac''',
    'id': '[ -f "$C/account" ] && exec /usr/bin/id "$1"',
    'useradd': 'touch "$C/account"',
    'userdel': 'rm "$C/account"',
    'runuser': 'shift 3; exec "$@"',
    'sudo': 'shift; exec "$@"',
    'ufw': r'''
[ "$1" = status ] && { [ -f "$C/ufw" ] && echo "Status: active" || echo "Status: inactive"; exit; }
[ "$1" = show ] && { sed 's/^/ufw /' "$C/ufw"; exit; }
if [ "$2" = delete ]; then shift 2
  grep -vxF "$* comment 'proxy-workbench-server'" "$C/ufw" > "$C/ufw.new"; mv "$C/ufw.new" "$C/ufw"
else echo "$*" | sed "s/ comment \(.*\)/ comment '\1'/" >> "$C/ufw"; fi''',
    'systemctl': r'''
idle() { rm -rf "$R/proc/4242"; cp "$C/tcp" "$C/udp" "$R/proc/net/"
  printf 'MainPID=0\nActiveState=%s\n' "$1" > "$C/show"; }
case "$1" in
show) cat "$C/show"; [ -f "$C/enabled" ] && echo UnitFileState=enabled; echo NRestarts=0;;
enable) touch "$C/enabled";;
disable) rm -f "$C/enabled"; idle inactive;; stop) idle inactive;;
restart) idle activating
  [ -s "$C/broken" ] && grep -qFe "$(cat "$C/broken")" "$R/etc/proxy-workbench-server/config.yaml" && exit 0
  mkdir -p "$R/proc/4242/fd"
  awk '/"type": "vless"/{t="tcp"} /"type": "hysteria2"/{t="udp"} /"port": [0-9]/{gsub(/[^0-9]/,""); print t, $0}' \
    "$R/etc/proxy-workbench-server/config.yaml" | while read kind port; do
      [ $kind = tcp ] && state=0A || state=07
      printf '1: 00000000:%04X 00000000:0000 %s 0:0 00:0 0 0 0 9%s 1\n' $port $state $port >> "$R/proc/net/$kind"
      ln -s "socket:[9$port]" "$R/proc/4242/fd/$kind$port"
  done
  printf 'MainPID=4242\nActiveState=active\n' > "$C/show";;
esac''',
}
CORE = 'while [ -f "$C/hold" ]; do sleep 0.02; done; grep -qFe "$(cat "$C/reject")" "$5" && exit 1; [ -s "$5" ]'


def script(path, body, base):
    """A logging shell script that finds its tree from the path it was started by."""
    text = (f'#!/bin/sh\nR="${{0%{base}}}"; C="$R/control"; N="${{0##*/}}"; echo "${{N%%-v*}} $*" >> "$C/log"\n'
            f'{body}\n')
    path.write_text(text)
    path.chmod(0o755)
    return text


class OnWindows(unittest.TestCase):
    def test_ssh_gets_the_variables_it_needs_and_no_others(self):
        with patch.object(sys, 'platform', 'win32'), \
                patch.dict(os.environ, SystemRoot=r'D:\Windows', ProgramData=r'D:\Data', SECRET='x'):
            self.assertEqual(server_install._spawn_options(Path('folder'))['env'],
                             {'SystemRoot': r'D:\Windows', 'ProgramData': r'D:\Data'})

    def test_rights_of_a_key_that_ssh_accepts(self):
        from proxy_workbench.vpn.ssh import port_windows
        sid = 'S-1-5-21-1-2-3-1001'
        for rights, own, dedicated in (
                # As ssh-keygen of Windows writes it, and as a file copied into the folder of the account has them.
                (f'O:{sid}D:P(A;;FA;;;BA)(A;;FA;;;SY)(A;;0x1301bf;;;{sid})', True, False),
                (f'O:BAD:AI(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FA;;;{sid})', True, False),
                (f'O:{sid}D:P(A;;FA;;;{sid})', True, True),
                (f'O:{sid}D:P(A;;FA;;;{sid})(A;;FR;;;WD)', False, False),
                (f'O:{sid}D:AI(A;ID;FA;;;{sid})(A;ID;0x1200a9;;;BU)', False, False),
                (f'O:S-1-5-21-1-2-3-1002D:P(A;;FA;;;{sid})', False, False),
                (f'O:{sid}D:NO_ACCESS_CONTROL', False, False), (f'O:{sid}D:', False, False)):
            with self.subTest(rights=rights):
                self.assertEqual((port_windows._trusted(rights, sid), port_windows._private(rights, sid)), (own, dedicated))

    @unittest.skipUnless(sys.platform == 'win32', 'ssh-keygen.exe of Windows')
    def test_a_key_of_ssh_keygen_is_accepted_until_others_can_read_it(self):
        # The guide asks for exactly this key.
        from proxy_workbench.vpn.ssh import port_windows
        sid = subprocess.run(['whoami', '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True,
                             check=True).stdout.strip().rpartition(',')[2].strip('"')
        with tempfile.TemporaryDirectory() as folder, patch.object(port_windows, '_user', lambda *_: sid):
            path = Path(folder).resolve() / 'id_ed25519'
            subprocess.run([server_install._binary('ssh-keygen'), '-q', '-t', 'ed25519', '-N', '', '-f', str(path)],
                           stdin=subprocess.DEVNULL, check=True, timeout=60)
            self.assertEqual(server_install._identity(str(path)), path.as_posix())
            subprocess.run(['icacls', str(path), '/grant', '*S-1-1-0:R'], capture_output=True, check=True)
            with self.assertRaises(UnblockError) as caught:
                server_install._identity(str(path))
            self.assertEqual(caught.exception.code, 'private_identity_required')

    @unittest.skipUnless(sys.platform == 'win32', 'ssh.exe of Windows')
    def test_the_real_ssh_reaches_a_server(self):
        # Without ProgramData it ends at once with code 255 and no word, before it connects.
        with socket.create_server(('127.0.0.1', 0)) as listener, tempfile.TemporaryDirectory() as folder:
            listener.settimeout(20)
            ssh = subprocess.Popen(
                [server_install._binary('ssh'), '-F', 'none', '-o', 'BatchMode=yes', '-l', 'root',
                 '-p', str(listener.getsockname()[1]), '127.0.0.1'],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **server_install._spawn_options(Path(folder)))
            try:
                peer, _ = listener.accept()
                with peer:
                    peer.settimeout(20)
                    self.assertEqual(peer.recv(8), b'SSH-2.0-')
            finally:
                ssh.kill()
                ssh.wait()


@unittest.skipUnless(os.name == 'posix', 'POSIX scripts')
class Installing(Codes):
    @classmethod
    def setUpClass(cls):
        # Shared between the tests: macOS scans each new program at its first start.
        cls.shared = Path(cls.enterClassContext(tempfile.TemporaryDirectory())).resolve()
        for name, body in TOOLS.items():
            script(cls.shared / name, body, '/bin/*')
        cls.core = script(cls.shared / 'core', CORE, '/usr/local/lib/*').encode()
        cls.fake_ssh(cls, 'for last; do :; done\ncommand=$(printf %s "$last" | sed "s#/usr/bin/python3#$PYTHON#")\n'
                          'PATH="$R/bin:/usr/bin:/bin" exec sh -c "$command"\n')

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.control, self.ssh = self.root / 'control', self.root / 'bin/ssh'
        (self.root / 'bin').symlink_to(self.shared)
        for name in 'control etc/systemd/system usr/local/lib var/lib proc/net run/systemd/system'.split():
            (self.root / name).mkdir(parents=True)
        (self.root / 'etc/os-release').write_text('ID=ubuntu\nID_LIKE=debian\nVERSION_ID="24.04"\n')
        (self.root / 'proc/cpuinfo').write_text('flags\t\t: fpu avx2 bmi1 bmi2 f16c fma movbe\n')
        for name in ('tcp', 'udp'):
            (self.control / name).write_text('sl local rem st\n')
            shutil.copy(self.control / name, self.root / 'proc/net' / name)
        (self.control / 'show').write_text('MainPID=0\nActiveState=inactive\n')
        (self.control / 'reject').write_text('never-in-a-config')
        (self.control / 'nft').write_text('')
        self.archive = self.root / 'mihomo-linux-amd64-v9.9.9.gz'
        self.archive.write_bytes(gzip.compress(self.core, mtime=0))
        sizes = [(len(raw), hashlib.sha256(raw).hexdigest()) for raw in (self.archive.read_bytes(), self.core)]
        pin = vpn_distribution._Pin('linux-amd64', 'v9.9.9', self.archive.name, *sizes[0], None, *sizes[1])
        self.enterContext(patch.object(vpn_distribution, '_pins', lambda target: {'v9.9.9': pin}))
        self.enterContext(patch.dict(server_install._REMOTE, dict(
            ROOT=str(self.root), PATH=f'{self.root}/bin:/usr/bin:/bin', PLATFORM=sys.platform, MACHINE='x86_64',
            UID=os.getuid(), START_SECONDS=0.5)))
        self.enterContext(patch.object(server_install, '_binary', lambda name: str(self.root / 'bin' / name)))
        self.identity = self.root / 'identity'
        self.identity.write_bytes(Ed25519PrivateKey.generate().private_bytes(
            Encoding.PEM, PrivateFormat.OpenSSH, NoEncryption()))
        self.identity.chmod(0o600)
        self.access = server_install.Access('203.0.113.9', 'root', str(self.identity), KEY)
        self.plan = plan(users=2)

    def fake_ssh(self, body):
        path = self.shared / 'ssh'
        path.write_text(f'#!/bin/sh\nR="${{0%/bin/*}}"; PYTHON="{sys.executable}"\n'
                        f'printf "%s\\0" "$0" "$@" >> "$R/argv"; env > "$R/environment"\n{body}')
        path.chmod(0o755)

    def replace_ssh(self, body):
        self.addCleanup((self.shared / 'ssh').write_text, (self.shared / 'ssh').read_text())
        self.fake_ssh(body)

    def log(self):
        path = self.control / 'log'
        return path.read_text().splitlines() if path.exists() else []

    def ran(self, *names):
        return [line for line in self.log() if line.startswith(names) and not line.startswith('systemctl show')]

    def tree(self):
        """Every installed file with its bytes and mode, without the simulation's own state."""
        found = {}
        for base in ('etc', 'usr', 'var'):
            for path in sorted((self.root / base).rglob('*')):
                info = path.lstat()
                body = path.read_bytes() if path.is_file() else None
                found[str(path.relative_to(self.root))] = stat.S_IMODE(info.st_mode), body
        return found

    def preview(self, value=None, access=None):
        return asyncio.run(server_install.preview(access or self.access, value or self.plan))

    def install(self, value=None, access=None, review=None, **options):
        value, access = value or self.plan, access or self.access
        options = {'confirm': None, 'archive': self.archive, 'verify': False, **options}

        async def work():
            if confirm := options.pop('confirm'):
                return await server_install.install(access, value, confirm=confirm, **options)
            # Reuse the reading made a moment ago. Tests with `confirm` make a second one.
            found = review or await server_install.preview(access, value)
            with patch.object(server_install, 'preview', AsyncMock(return_value=found)):
                return await server_install.install(access, value, confirm=found.confirm, **options)
        return asyncio.run(work())

    def test_preview_lists_everything_and_changes_nothing(self):
        before = self.tree()
        review = self.preview()
        programs, settings = '/usr/local/lib/proxy-workbench-server/', '/etc/proxy-workbench-server/'
        files, limits = [[row for row in review.changes if ('command' in row) == flag] for flag in (False, True)]
        self.assertEqual([(row['action'], row.get('path') or row.get('name')) for row in files], [
            ('create_user', 'pwb-server'), ('install_core', programs + 'mihomo-v9.9.9'),
            ('create', settings + 'config.yaml'), ('create', settings + 'firewall.json'),
            ('create', programs + 'firewall.py'), ('create', '/etc/systemd/system/proxy-workbench-server.service'),
            ('enable_service', 'proxy-workbench-server'), ('start_service', 'proxy-workbench-server')])
        self.assertEqual(files[-1]['ports'], ['tcp/443', 'udp/443'])
        self.assertEqual(files[0]['record'], settings + 'installed.json')
        self.assertIn('nft table inet proxy_workbench_server {', [row['command'] for row in limits])
        self.assertEqual((review.target, review.system['id']), ('linux-amd64', 'ubuntu'))
        self.assertEqual(self.tree(), before)
        self.assertEqual(self.ran('systemctl', 'useradd'), [])
        self.assertRegex(review.host_fingerprint, r'^SHA256:[\w+/]{43}$')

    def test_install_is_idempotent_and_private(self):
        steps = []
        done = self.install(on_progress=lambda *row: steps.append(row[0]))
        self.assertEqual((done['state'], done['version'], done['warnings']), ('installed', 'v9.9.9', []))
        self.assertEqual(list(dict.fromkeys(steps)), ['upload', 'account', 'core', 'check', 'backup', 'files', 'start'])
        tree = self.tree()
        self.assertEqual(tree['etc/proxy-workbench-server/config.yaml'],
                         (0o600, server.render_server(self.plan)['config.yaml']))
        for name, mode in (('etc/proxy-workbench-server/firewall.json', 0o600), ('etc/proxy-workbench-server', 0o711),
                           ('var/lib/proxy-workbench-server', 0o700)):
            self.assertEqual(tree[name][0], mode)
        self.assertEqual(tree['usr/local/lib/proxy-workbench-server/mihomo-v9.9.9'],
                         (0o755, gzip.decompress(self.archive.read_bytes())))
        self.assertFalse([name for name in tree if name.endswith(('.new', '.candidate'))])
        core = f'{self.root}/usr/local/lib/proxy-workbench-server/mihomo-v9.9.9'
        self.assertIn(f'runuser -u pwb-server -- {core} -t -d {self.root}/var/lib/proxy-workbench-server '
                      f'-f {self.root}/etc/proxy-workbench-server/config.yaml.candidate', self.log())
        # The check precedes the first change to the service.
        order = [line.split()[0] + ' ' + line.split()[1] for line in self.ran('mihomo', 'systemctl')]
        self.assertEqual(order, ['mihomo -t', 'systemctl daemon-reload', 'systemctl enable', 'systemctl restart'])
        review = self.preview()
        self.assertEqual(review.changes, ())
        self.assertEqual(self.install(review=review)['state'], 'unchanged')
        self.assertEqual(self.tree(), tree)
        self.assertEqual(len(self.ran('systemctl restart')), 1)
        found = asyncio.run(server_install.status(self.access, self.plan))
        self.assertEqual(found, dict(installed=True, version='v9.9.9', active=True, enabled=True, restarts=0,
                                     backups=0, current=True, listening=True, busy=[], firewall=True))
        self.assertFalse(asyncio.run(server_install.status(self.access, server.add_user(self.plan)))['current'])
        # No program on either side received a secret as an argument.
        seen = (self.root / 'argv').read_text() + '\n'.join(self.log())
        for secret in secrets_of(self.plan):
            self.assertNotIn(secret, seen)

    def test_exact_ssh_command(self):
        access = server_install.Access('203.0.113.9', 'ubuntu', str(self.identity), KEY + ' comment', port=2222)
        self.preview(access=access)
        argv = (self.root / 'argv').read_text().split('\0')[:-1]
        names = {line.partition('=')[0] for line in (self.root / 'environment').read_text().splitlines()}
        hosts = argv[argv.index('GlobalKnownHostsFile=/dev/null') + 2].partition('=')[2]
        expected = [str(self.ssh), '-F', '/dev/null', '-T', '-a', '-x']
        for option in (
                'BatchMode=yes ConnectTimeout=5 ConnectionAttempts=2 IdentityAgent=none IdentitiesOnly=yes '
                'StrictHostKeyChecking=yes HostKeyAlgorithms=ssh-ed25519 PreferredAuthentications=publickey '
                f'UpdateHostKeys=no GlobalKnownHostsFile=/dev/null UserKnownHostsFile={hosts} '
                'ExitOnForwardFailure=yes ServerAliveInterval=10 ServerAliveCountMax=2').split():
            expected += ['-o', option]
        size = len(server_install._program())
        expected += ['-i', str(self.identity), '-l', 'ubuntu', '-p', '2222', '203.0.113.9',
                     'exec env LC_ALL=C sudo -n /usr/bin/python3 -I -u -c '
                     f"'import sys;exec(sys.stdin.buffer.read({size}))'"]
        self.assertEqual(argv, expected)
        self.assertFalse(Path(hosts).exists())
        self.assertLessEqual({n for n in names if n[0] != '_'}, {'HOME', 'PATH', 'LC_ALL', 'PWD', 'SHLVL'})
        self.assertTrue(self.ran('sudo'))
        with tempfile.TemporaryDirectory() as temp:
            server_install._command(access, Path(temp).resolve(), 1)
            self.assertEqual(Path(temp, 'known_hosts').read_text(), f'[203.0.113.9]:2222 {KEY}\n')

    def test_update_keeps_a_backup_and_a_rejected_config_changes_nothing(self):
        self.install()
        tree, changed = self.tree(), server.add_user(self.plan, 'phone')
        review = self.preview(changed)
        self.assertEqual([row['action'] for row in review.changes], ['backup', 'replace', 'restart_service'])
        (self.control / 'reject').write_text('"phone"')
        self.refused('config_rejected', self.install, changed, review=review)
        self.assertEqual(self.tree(), tree)
        self.assertEqual(len(self.ran('systemctl restart')), 1)
        (self.control / 'reject').write_text('never-in-a-config')
        self.assertEqual(self.install(changed, review=review)['state'], 'installed')
        saved, = (self.root / 'etc/proxy-workbench-server/backup').glob('*Z/config.yaml')
        self.assertEqual(saved.read_bytes(), server.render_server(self.plan)['config.yaml'])
        self.assertEqual([stat.S_IMODE(path.stat().st_mode) for path in (saved, saved.parent)], [0o600, 0o700])

    def test_failed_start_returns_the_previous_files(self):
        (self.control / 'ufw').write_text('allow 22/tcp\n')
        self.install()
        # The rules are complete before the service starts.
        order = self.ran('ufw allow', 'systemctl restart')
        self.assertEqual([line.split()[0] for line in order], ['ufw', 'ufw', 'systemctl'])
        good, rules = self.tree(), (self.control / 'ufw').read_text()
        self.assertEqual(rules.count("comment 'proxy-workbench-server'"), 2)
        moved = server.rotate(self.plan, port=8443)
        (self.control / 'broken').write_text(moved.private_key)
        review = self.preview(moved)
        self.assertEqual(self.refused('start_failed', self.install, moved, review=review).detail, 'restored')
        self.assertEqual({name: value for name, value in self.tree().items() if '/backup' not in name}, good)
        self.assertEqual((self.control / 'ufw').read_text(), rules)
        found = asyncio.run(server_install.status(self.access, self.plan))
        self.assertEqual((found['active'], found['current'], found['listening']), (True, True, True))
        (self.control / 'broken').write_text('')
        self.install(moved, review=review)
        self.assertEqual((self.control / 'ufw').read_text(), 'allow 22/tcp\n' + ''.join(
            f"allow 8443/{kind} comment 'proxy-workbench-server'\n" for kind in ('tcp', 'udp')))

    def test_failed_first_install_leaves_nothing(self):
        before = self.tree()
        (self.control / 'broken').write_text('listeners')
        self.assertEqual(self.refused('start_failed', self.install).detail, 'removed')
        self.assertEqual(self.tree(), before)
        self.assertFalse(any((self.control / name).exists() for name in ('account', 'enabled')))

    def test_changed_server_or_core_is_refused(self):
        review = self.preview()
        self.refused('review_changed', self.install, confirm='0' * 64)
        target = self.root / 'etc/systemd/system/proxy-workbench-server.service'
        target.write_text('[Unit]\n')
        self.refused('review_changed', self.install, confirm=review.confirm)
        target.unlink()
        before, real = self.tree(), server_install._remote

        async def meddle(access, request, **options):
            if request['action'] == 'apply':
                target.write_text('[Unit]\n')
            return await real(access, request, **options)

        with patch.object(server_install, '_remote', meddle):
            self.refused('review_changed', self.install, review=review)
        target.unlink()
        # Another program took the port after the review.
        sockets = self.root / 'proc/net/udp'
        free = sockets.read_text()
        sockets.write_text(free + '1: 00000000:01BB 00000000:0000 07 0:0 00:0 0 0 0 777 1\n')
        self.assertEqual(self.refused('port_busy', self.install, review=review).detail, 'udp/443')
        sockets.write_text(free)
        self.assertEqual(self.tree(), before)
        with patch.object(server_install, '_archive', lambda *_: self.archive.read_bytes()[:-1] + b'x'):
            self.refused('core_mismatch', self.install, review=review)
        self.assertEqual(self.tree(), before)
        self.archive.write_bytes(b'other')
        self.assertEqual(self.refused('archive_mismatch', self.install, review=review).detail, self.archive.name)

    def test_server_downloads_the_pinned_core(self):
        port = serve(self, self.archive.read_bytes())
        cores = server_install._cores()
        self.assertEqual(cores['linux-amd64']['url'], 'https://github.com/MetaCubeX/mihomo/releases/download/v9.9.9/'
                                                      + self.archive.name)
        cores['linux-amd64']['url'] = f'http://127.0.0.1:{port}/core.gz'
        steps, size = [], self.archive.stat().st_size
        with patch.object(server_install, '_cores', lambda: cores):
            done = self.install(archive=None, on_progress=lambda *row: steps.append(row))
        self.assertEqual(done['state'], 'installed')
        self.assertIn(('core', 0, size), steps)

    def test_endless_download_ends(self):
        listener = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(listener.close)

        def drip():
            with suppress(OSError):
                while True:
                    with listener.accept()[0] as client:
                        client.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 1000\r\n\r\n')
                        while not time.sleep(0.1):
                            client.sendall(b'x')

        threading.Thread(target=drip, daemon=True).start()
        before, cores = self.tree(), server_install._cores()
        cores['linux-amd64']['url'] = f'http://127.0.0.1:{listener.getsockname()[1]}/core.gz'
        with (patch.object(server_install, '_cores', lambda: cores),
              patch.dict(server_install._REMOTE, DOWNLOAD_SECONDS=0.3)):
            self.refused('core_download_failed', self.install, archive=None, timeout=10)
        self.assertEqual(self.tree(), before)

    def test_lost_connection(self):
        """Before the first change it stops the installation. After that the change is finished."""
        before, gate = self.tree(), threading.Event()
        cores, sent, real = server_install._cores(), [], server_install._remote
        cores['linux-amd64']['url'] = f'http://127.0.0.1:{serve(self, self.archive.read_bytes(), gate=gate)}/core.gz'
        self.enterContext(patch.object(server_install, '_cores', lambda: cores))

        async def catch(access, request, **options):
            if request['action'] == 'apply':
                sent.append(request)
                raise UnblockError('caught')
            return await real(access, request, **options)

        with patch.object(server_install, '_remote', catch):
            self.refused('caught', self.install, archive=None)
        program = server_install._program()
        code = f'import sys;exec(sys.stdin.buffer.read({len(program)}))'
        hold = self.control / 'hold'
        for last in ('core', 'check', 'backup'):
            hold.touch()
            with subprocess.Popen([sys.executable, '-I', '-u', '-c', code], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as worker:
                worker.stdin.write(program + json.dumps(sent[0]).encode() + b'\n')
                worker.stdin.close()
                while (step := json.loads(worker.stdout.readline()).get('step')) != last:
                    if step == 'check':
                        hold.unlink()
                worker.stdout.close()
                gate.set()
                hold.unlink(missing_ok=True)
                worker.wait(10)
            if last != 'backup':
                self.assertEqual(self.tree(), before)
                self.assertFalse((self.control / 'account').exists())
                self.assertEqual(self.ran('systemctl enable', 'systemctl restart'), [])
        self.assertEqual(self.preview().changes, ())

    def test_taken_port_and_old_processor(self):
        (self.root / 'proc/net/tcp').write_text(
            'sl local rem st\n1: 00000000:01BB 00000000:0000 0A 0:0 00:0 0 0 0 777 1\n')
        self.assertEqual(self.refused('port_busy', self.preview).detail, 'tcp/443')
        (self.root / 'proc/cpuinfo').write_text('flags\t\t: fpu sse4_2\n')
        self.assertEqual(self.preview(plan(port=8443)).target, 'linux-amd64-compatible')
        (self.root / 'etc/os-release').write_text('ID=fedora\n')
        self.assertEqual(self.refused('debian_or_ubuntu_required', self.preview).detail, 'fedora')

    def test_server_without_any_firewall_tool(self):
        (self.control / 'nft').unlink()
        review = self.preview(plan(domain=DOMAIN))
        self.assertEqual(review.warnings, ('private_networks_open', 'cdn_port_open'))
        self.assertEqual([row for row in review.changes if row['action'] == 'firewall'], [])

    def test_uninstall_removes_only_its_own(self):
        (self.control / 'ufw').write_text('allow 22/tcp\n')
        before = self.tree()
        self.install()
        self.install(server.add_user(self.plan))
        notes = self.root / 'etc/proxy-workbench-server/notes.txt'
        notes.write_text('mine')
        done = asyncio.run(server_install.uninstall(self.access))
        self.assertEqual(done, dict(state='removed', left=['/etc/proxy-workbench-server']))
        self.assertEqual(notes.read_text(), 'mine')
        shutil.rmtree(notes.parent)
        self.assertEqual(self.tree(), before)
        self.assertEqual((self.control / 'ufw').read_text(), 'allow 22/tcp\n')
        self.assertIn('userdel pwb-server', self.log())
        self.assertEqual(asyncio.run(server_install.uninstall(self.access)), dict(state='absent', left=[]))

    def test_interrupted_transfer_and_second_installer(self):
        import fcntl

        before = self.tree()
        program = server_install._program()
        request = dict(action='apply', blob=1000, files=[], before={}, ports=[], firewall={})
        code = f'import sys;exec(sys.stdin.buffer.read({len(program)}))'
        result = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, timeout=10,
                                input=program + json.dumps(request).encode() + b'\n' + b'x' * 10)
        self.assertEqual(json.loads(result.stdout), dict(error='transfer_incomplete', detail=None))
        with open(self.root / 'run/proxy-workbench-server.lock', 'w') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.refused('busy', self.install)
        self.assertEqual(self.tree(), before)

    def test_ssh_failures_have_codes_without_the_message(self):
        name = 'sudo: unable to resolve host pwb: Name or service not known'
        for code, status, *lines in (
            ('host_key_mismatch', 255, 'Host key verification failed.'),
            ('login_refused', 255, 'Authorized users only!', 'root@203.0.113.9: Permission denied (publickey).'),
            ('sudo_without_password_required', 1, name, 'sudo: a password is required'),
            ('python_required', 127, 'sh: 1: /usr/bin/python3: not found'),
            ('python_required', 1, 'sudo: /usr/bin/python3: command not found'),
            ('ssh_unavailable', 255, 'ssh: connect to host 203.0.113.9 port 22: Connection refused'),
            ('ssh_unavailable', 255, name),
        ):
            with self.subTest(code=code, lines=lines):
                # The banner arrives on its own, before the reason.
                text = 'sleep 0.05; '.join(f"echo '{line}' >&2; " for line in lines)
                self.replace_ssh(f'{text}exit {status}\n')
                self.assertIsNone(self.refused(code, self.preview).detail)
        self.replace_ssh("cat > /dev/null; echo '{\"step\": \"start\", \"done\": 1}'\n")
        self.refused('connection_lost', self.preview)
        self.replace_ssh("cat > /dev/null; echo 'Welcome!'; echo '{\"error\": \"Bad Code!\"}'\n")
        self.refused('invalid_answer', self.preview)
        self.identity.chmod(0o644)
        self.refused('private_identity_required', self.preview)
        self.refused('invalid_host_key', server_install.Access, '203.0.113.9', 'root', '/key', 'ssh-rsa AAAA')
        self.refused('invalid_login', server_install.Access, '203.0.113.9', '-oProxyCommand=x', '/key', KEY)

    def test_timeout_and_cancel_end_the_process(self):
        self.replace_ssh('echo $$ > "$R/pid"; exec sleep 30\n')
        request = dict(action='status', ports=[])

        async def cancel():
            task = asyncio.create_task(server_install._remote(self.access, request))
            while not (pid := self.root / 'pid').exists() or not pid.read_text():
                await asyncio.sleep(0.02)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaises(ProcessLookupError):
                os.kill(int(pid.read_text()), 0)

        asyncio.run(cancel())
        self.refused('server_timeout', lambda: asyncio.run(
            server_install._remote(self.access, request, timeout=0.3)))

    def test_host_key_scan(self):
        scan = self.shared / 'ssh-keyscan'
        script(scan, f'echo "# 203.0.113.9:22 SSH-2.0"; echo "203.0.113.9 {KEY}"', '/bin/*')
        found = asyncio.run(server_install.scan_host_key('203.0.113.9'))
        self.assertEqual(found, dict(host_key=KEY, fingerprint=self.access.fingerprint))
        self.assertEqual(self.log()[-1], 'ssh-keyscan -t ed25519 -T 10 -p 22 203.0.113.9')
        script(scan, 'exit 1', '/bin/*')
        self.refused('ssh_unavailable', lambda: asyncio.run(server_install.scan_host_key('203.0.113.9')))

    def test_remote_program_fits_old_python(self):
        # Debian 11 has Python 3.9.
        for raw in (server_install._program(), server_install._files(self.plan)[2][1]):
            ast.parse(raw.decode('ascii'), feature_version=(3, 8))


@unittest.skipUnless(LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveCore(unittest.TestCase):
    """The rendered files in the pinned Mihomo, as server and as client, on 127.0.0.1."""

    def setUp(self):
        self.core = vpn_distribution.resolve_pinned(Path(LIVE))[0]
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def start(self, name, value, ports):
        folder = self.folder / name
        folder.mkdir()
        (folder / 'config.yaml').write_text(json.dumps(value))
        command = [str(self.core), '-d', str(folder), '-f', str(folder / 'config.yaml')]
        self.assertEqual(subprocess.run([*command, '-t'], stdout=subprocess.DEVNULL, timeout=10).returncode, 0)
        process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait, 5)
        self.addCleanup(process.terminate)
        until = time.monotonic() + 8
        for port in ports:
            while True:
                with suppress(OSError), socket.create_connection(('127.0.0.1', port), 0.2):
                    break
                self.assertLess(time.monotonic(), until, name)
                self.assertIsNone(process.poll(), name)
                time.sleep(0.03)

    @staticmethod
    def fetch(proxy, target, name='127.0.0.1', *, timeout=3):
        """The body through a local proxy port, or None when the way is closed."""
        connection = http.client.HTTPConnection('127.0.0.1', proxy, timeout=timeout)
        try:
            connection.request('GET', f'http://{name}:{target}/')
            answer = connection.getresponse()
            return answer.read() if answer.status == 200 else None
        except (OSError, http.client.HTTPException):
            return None
        finally:
            connection.close()

    def test_every_input_and_every_stranger(self):
        site, posts = Site(self.folder), []
        cover, origin = serve(self, b'', site.context), serve(self, b'origin')
        mask = serve(self, b'', Site(self.folder, protocols=('http/1.1',)).context, posts)
        private, private6 = serve(self, b'private'), serve(self, b'private', address='::1')
        value = plan(address='127.0.0.1', users=['a', 'b'], domain=DOMAIN, port=free_port(),
                     hysteria_port=free_port(socket.SOCK_DGRAM), cdn_port=free_port())
        gone = server.add_user(value, 'gone').users[-1]
        rendered = config(value)
        for listener in rendered['listeners']:
            listener['listen'] = '127.0.0.1'
        rendered['listeners'][0]['reality-config']['dest'] = f'127.0.0.1:{cover}'
        rendered['listeners'][1]['masquerade'] = f'https://127.0.0.1:{mask}'
        # 127.0.0.1 with these ports plays the internet, ::1 a private network.
        rendered['rules'][:0] = [f'AND,((IP-CIDR,127.0.0.1/32),(DST-PORT,{port})),DIRECT'
                                 for port in (origin, mask, private6)]
        rendered['dns']['fallback-filter']['ipcidr'].remove('127.0.0.0/8')
        rendered['dns']['nameserver'] = ['127.0.0.1:%d' % resolver(self, {
            'site.example': ['127.0.0.1'], 'inner.example': ['::1'], 'both.example': ['127.0.0.1', '::1']})]
        self.start('server', rendered, [value.port, value.cdn_port])

        reality, hysteria, cdn = server.client_nodes(value, 'b')
        cdn = cdn.replace(server='127.0.0.1', skip_cert_verify=True)        # the CDN's edge is absent
        short = dict(reality.options['reality-opts'])
        nodes = dict(
            reality=reality, hysteria=hysteria, cdn=cdn,
            no_uuid=reality.replace(uuid=gone.uuid),
            no_short_id=reality.replace(reality_opts=dict(short, **{'short-id': gone.short_id})),
            no_password=hysteria.replace(password=gone.password),
            no_pin=hysteria.replace(fingerprint='0' * 64),
            no_path=cdn.replace(ws_opts={'path': '/', 'headers': {'Host': DOMAIN}}))
        ports = {name: free_port() for name in nodes}
        self.start('client', {
            'mode': 'rule', 'log-level': 'silent', 'geo-auto-update': False, 'rules': ['MATCH,REJECT'],
            'proxies': [node.outbound(name) for name, node in nodes.items()],
            'listeners': [dict(name=f'in-{name}', type='mixed', listen='127.0.0.1', port=port, proxy=name)
                          for name, port in ports.items()]}, ports.values())
        routes = [(name, origin) for name in ports] + [(name, private) for name in ('reality', 'hysteria', 'cdn')]
        routes += [('reality', origin, 'site.example'), ('reality', private6, '[::1]'),
                   # The rules see 127.0.0.1 here, and a second DNS answer would lead to ::1.
                   ('reality', private6, 'inner.example'), ('reality', private6, 'both.example')]
        # The core opens its ports a moment before it lets connections through.
        until = time.monotonic() + 8
        while self.fetch(ports['reality'], origin) != b'origin' and time.monotonic() < until:
            time.sleep(0.05)
        works = [target == origin and not name.startswith('no_') for name, target, *_ in routes]
        with ThreadPoolExecutor(len(routes)) as pool:
            bodies = pool.map(lambda route, open_: self.fetch(ports[route[0]], *route[1:], timeout=9 if open_ else 3),
                              routes, works)
        for (name, target, *host), open_, body in zip(routes, works, bodies):
            with self.subTest(node=name, host=host, target=target):
                self.assertEqual(body, b'origin' if open_ else None)
        # Someone who knows the obfuscation but has no account talks to the cover site.
        self.assertIn('/auth', posts)

        options = dict(cover_address='127.0.0.1', cover_port=cover, cafile=site.cafile)
        self.assertTrue(asyncio.run(server.verify_outside(value, **options))['foreign_name'])
        with (socket.create_connection(('127.0.0.1', value.port), 3) as raw,
              server._context(['http/1.1'], cafile=site.cafile).wrap_socket(raw, server_hostname=COVER) as visit):
            visit.sendall(f'GET / HTTP/1.1\r\nHost: {COVER}\r\nConnection: close\r\n\r\n'.encode())
            self.assertTrue(visit.recv(4096).startswith(b'HTTP/1.0 200'))
        with socket.socket(type=socket.SOCK_DGRAM) as probe:
            probe.settimeout(0.2)
            # QUIC packets with an unknown version. An open QUIC server must answer each one.
            for _ in range(12):
                probe.sendto(b'\xc0\x1a\x2a\x3a\x4a\x08' + os.urandom(8) + b'\x08' + bytes(1200),
                             ('127.0.0.1', value.hysteria_port))
            answers = []
            with suppress(TimeoutError):
                while True:
                    answers.append(probe.recv(2048))
        # Behind the obfuscation one in twenty decodes to something QUIC answers, in noise.
        self.assertLess(len(answers), 7)
        self.assertFalse([raw for raw in answers if raw[1:5] == bytes(4)])


if __name__ == '__main__':
    unittest.main()
