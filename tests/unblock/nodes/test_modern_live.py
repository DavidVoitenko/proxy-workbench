"""Loopback traffic through the new outbound fields. No TUN, system DNS or system proxy."""
from __future__ import annotations

import json
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import quote

from proxy_workbench.unblock.nodes import formats, profile, profile_singbox
from proxy_workbench.unblock.nodes.links import parse_link, to_link
from proxy_workbench.unblock.nodes.options import certificate_pin
from proxy_workbench.unblock.ways import tls_hello
from proxy_workbench.vpn.distribution import resolve_pinned
from . import test_unblock_profile as lab
from .test_modern import KEY


LOCAL = '127.0.0.1'
SING = os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX')
DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


class Loopback(lab.Live):
    def setUp(self):
        super().setUp()
        self.root = Path(self.folder)
        self.port = self.free_port()

    def certificate(self):
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
                        '-keyout', 'k.pem', '-out', 'c.pem', '-subj', '/CN=s.example',
                        '-addext', 'subjectAltName=DNS:s.example', '-addext', 'extendedKeyUsage=serverAuth'],
                       cwd=self.root, timeout=15, check=True, capture_output=True)
        return (self.root / 'c.pem').read_text()

    def write(self, config):
        path = self.root / 'test.json'
        path.write_text(json.dumps(config))
        return str(path)

    def mihomo(self, raw, *servers):
        outbound = parse_link(to_link(parse_link(raw))).outbound('client')
        door = dict(type='socks', listen=LOCAL, port=self.port, name='door', proxy='client')
        config = {'log-level': 'silent', 'proxies': [outbound], 'listeners': [door, *servers], 'rules': ['MATCH,REJECT']}
        self.launch(str(resolve_pinned(Path(DATA))[0]), '-d', str(self.root), '-f', self.write(config))


@unittest.skipUnless(DATA, 'requires PROXY_WORKBENCH_TEST_CORE_DATA')
class Mihomo(Loopback):
    def reality_groups(self, flag):
        # A successful connection alone cannot tell whether the optional group was offered.
        with socket.create_server((LOCAL, 0)) as listener:
            listener.settimeout(8)
            self.mihomo(f'vless://u@{LOCAL}:{listener.getsockname()[1]}?security=reality&pbk={KEY}'
                        '&sni=s.example&fp=chrome' + flag)

            def request():
                client = self.add(socket.create_connection((LOCAL, self.port), 3))
                # An early TCP accept can close before the core serves SOCKS.
                client.sendall(b'\5\1\0')
                if client.recv(1) != b'\5' or client.recv(1) != b'\0':
                    client.close()
                    return False
                client.sendall(b'\5\1\0' + lab.pack_address(LOCAL, 80))
                return True

            self.until(request, seconds=8)
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(5)
                data = bytearray()
                while tls_hello.missing(data):
                    chunk = peer.recv(8192)
                    self.assertTrue(chunk)
                    data.extend(chunk)
                    self.assertLessEqual(len(data), 2 * tls_hello.MAX_HELLO)
        hello = tls_hello.parse(data)
        self.assertEqual(hello.sni, 's.example')
        reader = tls_hello._Reader(hello.message, 4 + 2 + 32, len(hello.message))
        for size in (1, 2, 1):
            reader.block(size)
        extensions = reader.block(2)
        while extensions:
            kind, body = extensions.number(2), extensions.block(2)
            if kind == 51:  # TLS 1.3 key_share
                groups, shares = {}, body.block(2)
                while shares:
                    group, key = shares.number(2), shares.block(2)
                    groups[group] = key.end - key.pos
                return groups
        self.fail('missing key_share')

    def test_reality_default_hello(self):
        self.assertNotIn(4588, self.reality_groups(''))

    def test_reality_hybrid_hello(self):
        self.assertEqual(self.reality_groups('&supportX25519MLKEM768=1').get(4588), 1216)

    @unittest.skipUnless(shutil.which('openssl'), 'requires openssl')
    def test_gecko_changes_destination_port(self):
        # Like port forwarding at a server, give a single QUIC session many public ports.
        def bind():
            sock = self.add(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            sock.bind((LOCAL, 0))
            return sock

        sockets = [bind() for _ in range(20)]
        upstream = bind()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as reserved:
            reserved.bind((LOCAL, 0))
            peer = reserved.getsockname()
        stop, changed = threading.Event(), threading.Event()

        def forward():
            active = client = None
            while not stop.is_set():
                for sock in select.select([*sockets, upstream], [], [], .1)[0]:
                    message, addr = sock.recvfrom(65536)
                    if sock is upstream:
                        if addr == peer and client:
                            active.sendto(message, client)
                    else:
                        if client == addr and active is not sock:
                            changed.set()
                        active, client = sock, addr
                        upstream.sendto(message, peer)

        thread = threading.Thread(target=forward, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(stop.set)
        pin = certificate_pin(self.certificate())
        ports = ','.join(str(sock.getsockname()[1]) for sock in sockets)
        server = dict(type='hysteria2', name='hy2', listen=LOCAL, port=peer[1], users={'u': 'p'}, proxy='DIRECT',
                      certificate='c.pem', obfs='gecko', **{'private-key': 'k.pem', 'obfs-password': 'outer'})
        target = self.add(lab.Server('hopped'))
        self.mihomo(f'hy2://p@{LOCAL}:1?sni=s.example&pinSHA256={pin}&mport={ports}&hop-interval=5-6'
                    '&obfs=gecko&obfs-password=outer', server)
        self.until(lambda: self.get(LOCAL, target.port) == 'hopped ', seconds=10)
        self.until(lambda: changed.wait(.25) or self.get(LOCAL, target.port) and changed.is_set(), seconds=35)
        self.assertEqual(self.get(LOCAL, target.port), 'hopped ')


@unittest.skipUnless(DATA and shutil.which('go'), 'requires PROXY_WORKBENCH_TEST_CORE_DATA and the Android Go toolchain')
class AmneziaWG(Loopback):
    @classmethod
    def setUpClass(cls):
        project = Path(__file__).resolve().parents[3] / 'native/android-vpn/engine'
        folder = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.peer = folder / ('peer.test.exe' if os.name == 'nt' else 'peer.test')
        # Use the engine's module pins and loopback bind, without its Unix-only Android process.
        peer = Path(__file__).resolve().parent / 'testdata/modern_peer_test.go'
        sources = [shutil.copy(source, folder) for source in (peer, project / 'loop_bind_test.go')]
        subprocess.run(['go', 'test', '-c', '-p=1', '-mod=readonly', '-tags', 'with_gvisor',
                        '-o', cls.peer, *sources], cwd=project, check=True, timeout=180,
                       env=dict(os.environ, GOPROXY='off', GOTOOLCHAIN='local', CGO_ENABLED='0'))

    def through(self, version, settings):
        peer = subprocess.Popen([self.peer, '-test.run=^TestModernPeer$', '-test.timeout=30s'],
                                env=dict(os.environ, PWB_TEST_AWG=version), stdin=subprocess.PIPE, stdout=subprocess.PIPE)

        def finish():
            peer.stdin.close()
            try:
                peer.wait(5)
            except subprocess.TimeoutExpired:
                peer.kill()
                peer.wait(5)
                raise
            finally:
                peer.stdout.close()

        self.addCleanup(finish)
        port, private, public = json.loads(peer.stdout.readline(1024))
        self.mihomo(f'awg://{quote(private, safe="")}@{LOCAL}:{port}?publickey={quote(public)}'
                    f'&address=10.7.0.2&s1=25&s2=30&{settings}')
        self.until(lambda: self.get('10.7.0.1', 8080) == 'inside', seconds=12)

    def test_awg_15(self):
        self.through('1.5', 'h1=100&h2=300&h3=500&h4=700&j1=%3Cb%200x01%3E&itime=5')

    def test_awg_20(self):
        self.through('2', 's3=15&s4=8&h1=100-200&h2=300-400&h3=500-600&h4=700-800&i1=%3Cr%2016%3E')


@unittest.skipUnless(SING and shutil.which('openssl'), 'requires PROXY_WORKBENCH_TEST_SING_BOX and openssl')
class SingBox114(Loopback):
    def setUp(self):
        super().setUp()
        version = subprocess.run([SING, 'version'], timeout=5, capture_output=True, text=True, check=True)
        if 'version 1.14.' not in version.stdout:
            self.skipTest('requires sing-box 1.14')

    def test_profile(self):
        nodes = formats.parse('\n'.join((
            'naive+https://u:p@a.example:443?sni=s.example',
            'naive+quic://u:p@a.example:443?sni=s.example',
            'hy2://p@a.example:443?mport=443,8443-8444&hop-interval=15-30&obfs=gecko'
            '&obfs-password=o&obfs-min-packet-size=600&obfs-max-packet-size=1100'
            '&ech=cover.example%2Bhttps%3A%2F%2F1.1.1.1%2Fdns-query'))).nodes
        result = profile_singbox.build(nodes, profile.Options(), target_114=True)
        self.assertEqual(result.skipped, ())
        subprocess.run([SING, 'check', '-c', self.write(result.config)], capture_output=True, check=True, timeout=10)

    def naive(self, protocol):
        cert = self.certificate()
        target = self.add(lab.Server('naive'))
        port = self.free_port()
        raw = f'naive+{protocol}://u:p@a.example:{port}?sni=s.example'
        node = parse_link(to_link(parse_link(raw)))
        config = profile_singbox.build([node], profile.Options(), target_114=True).config
        outbound = next(out for out in config['outbounds'] if out['type'] == 'naive')
        # A phone profile intentionally excludes loopback. Substitute the fixture address and trust only here.
        outbound['server'] = LOCAL
        outbound['tls']['certificate'] = cert
        server = dict(type='naive', tag='peer', listen=LOCAL, listen_port=port,
                      network='udp' if protocol == 'quic' else 'tcp', users=[dict(username='u', password='p')],
                      tls=dict(enabled=True, certificate_path='c.pem', key_path='k.pem'))
        doc = dict(inbounds=[dict(type='socks', listen=LOCAL, listen_port=self.port), server],
                   outbounds=[outbound, dict(type='direct', tag='back')],
                   route=dict(rules=[dict(inbound='peer', outbound='back')], final=outbound['tag']))
        self.launch(SING, 'run', '-D', str(self.root), '-c', self.write(doc))
        self.until(lambda: self.get(LOCAL, target.port) == 'naive ', seconds=12)

    def test_naive_https(self):
        self.naive('https')

    def test_naive_quic(self):
        self.naive('quic')
