"""TrustTunnel, ShadowQUIC and Sudoku through the real core on 127.0.0.1: its own servers answer its own clients."""
import base64
from pathlib import Path
import subprocess
import unittest
from unittest import mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from proxy_workbench.unblock.nodes import links, options, profile
from proxy_workbench.unblock.nodes.options import certificate_pin
from proxy_workbench.vpn.distribution import resolve_pinned
from . import test_unblock_profile as lab
from .test_modern_live import DATA, LOCAL, Loopback
from .test_openvpn import trust

RAW = serialization.Encoding.Raw


def curve():
    """(private, public) as the second Sudoku writes them."""
    key = X25519PrivateKey.generate()
    pair = (key.private_bytes(RAW, serialization.PrivateFormat.Raw, serialization.NoEncryption()),
            key.public_key().public_bytes(RAW, serialization.PublicFormat.Raw))
    return [base64.urlsafe_b64encode(item).decode().rstrip('=') for item in pair]


@unittest.skipUnless(DATA, 'requires PROXY_WORKBENCH_TEST_CORE_DATA')
class Newest(Loopback):
    def through(self, node, listener, datagrams=True):
        """One core is the server, and the document of a connection with this node is the client."""
        core, site = str(resolve_pinned(Path(DATA))[0]), self.add(lab.Server('inside'))
        server = {'log-level': 'silent', 'mode': 'rule', 'rules': ['MATCH,DIRECT'],
                  'listeners': [{'name': 'door', 'listen': LOCAL, 'port': node.port, **listener}]}
        self.launch(core, '-d', str(self.root), '-f', self.write(server))
        document = profile.build([node], profile.Options(direct_private=False), mixed_port=self.port)
        folder = self.root / 'client'
        folder.mkdir()
        (folder / 'config.yaml').write_bytes(profile.encode(document))
        self.launch(core, '-d', str(folder), '-f', str(folder / 'config.yaml'))
        self.until(lambda: self.get(LOCAL, site.port) is not None)
        self.assertTrue(self.get(LOCAL, site.port).startswith('inside'))
        self.assertGreater(site.served, 0)
        if datagrams:
            found, port = self.sink()
            self.until(lambda: self.datagram(LOCAL, port) or self.heard(found))

    @staticmethod
    def heard(sock):
        try:
            return sock.recv(100) == b'hello'
        except OSError:
            return False

    def pem(self):
        pem = self.certificate()
        return {'certificate': pem, 'private-key': (self.root / 'k.pem').read_text()}, certificate_pin(pem), pem

    def test_trusttunnel_from_a_link(self):
        for protocol in (1, 2):
            with self.subTest(protocol):
                self.port = self.free_port()
                keys, _, _ = self.pem()
                der = subprocess.run(['openssl', 'x509', '-in', 'c.pem', '-outform', 'DER'], cwd=self.root, check=True,
                                     capture_output=True).stdout
                node = links.parse_link(trust((1, 's.example'), (2, f'{LOCAL}:{self.free_port()}'), (5, 'me'), (6, 'pass:word'),
                                              (8, der), (9, bytes([protocol]))))
                with mock.patch.object(self, 'root', self.root / str(protocol)):
                    self.root.mkdir()
                    self.through(node, {'type': 'trusttunnel', 'users': [{'username': 'me', 'password': 'pass:word'}],
                                        'network': ['tcp', 'udp'], **keys})

    def test_shadowquic(self):
        node = options.make(dict(type='shadowquic', server=LOCAL, port=self.free_port(), username='me', password='word',
                                 sni='s.example'))
        # Who does not know the password is sent on to this address. Nobody answers there.
        self.through(node, {'type': 'shadowquic', 'users': [{'username': 'me', 'password': 'word'}],
                            'jls-upstream': {'addr': f'{LOCAL}:{self.free_port()}', 'sni': 's.example'}})

    def test_the_first_sudoku(self):
        key = '11111111-2222-4333-8444-555555555555'
        for number, (mask, mode) in enumerate((({'disable': True}, 'prefer_entropy'), ({'mode': 'ws'}, 'prefer_ascii'),
                                               ({}, 'up_ascii_down_entropy'))):
            with self.subTest(mask):
                self.port = self.free_port()
                node = options.make({'type': 'sudoku', 'server': LOCAL, 'port': self.free_port(), 'key': key, 'table-type': mode,
                                     'padding-rate': '0.1', 'httpmask': mask, 'enable-pure-downlink': False})
                with mock.patch.object(self, 'root', self.root / f's{number}'):
                    self.root.mkdir()
                    self.through(node, {'type': 'sudoku', 'key': key, 'table-type': mode, 'enable-pure-downlink': False,
                                        'aead-method': 'chacha20-poly1305', **({'httpmask': mask} if mask else {})})

    def test_the_second_sudoku(self):
        private, public = curve()
        made = self.core_says('generate', 'sudoku-v2-user')
        node = options.make({'type': 'sudoku', 'server': LOCAL, 'port': self.free_port(), 'key': made['PrivateKey'], 'server-key': public})
        self.through(node, {'type': 'sudoku', 'key': private, 'users': [{'key': made['Credential']}]})

    def core_says(self, *words):
        text = subprocess.run([str(resolve_pinned(Path(DATA))[0]), *words], capture_output=True, text=True, timeout=30, check=True).stdout
        return {name.strip(): value.strip() for name, _, value in (line.partition(':') for line in text.split('\n')) if value}

    def test_a_wrong_password_opens_nothing(self):
        keys, pin, _ = self.pem()
        node = options.make({'type': 'trusttunnel', 'server': LOCAL, 'port': self.free_port(), 'username': 'me', 'password': 'other',
                             'sni': 's.example', 'fingerprint': pin})
        with self.assertRaises(AssertionError), mock.patch.object(
                self, 'until', lambda check, seconds=8: Loopback.until(self, check, 8)):
            self.through(node, {'type': 'trusttunnel', 'users': [{'username': 'me', 'password': 'word'}], **keys}, datagrams=False)


if __name__ == '__main__':
    unittest.main()
