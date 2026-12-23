"""Ephemeral subscription certificates. TLS is exercised over memory BIOs, never a LAN bind."""
from datetime import datetime, timedelta, timezone
import ipaddress
import os
from pathlib import Path
import pickle
import ssl
import tempfile
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.vpn.sharing import share_tls as share
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


HOST = '192.168.40.2'
CLIENTS = '192.168.40.3/32'
PREFIX = 'PROXY_WORKBENCH_SHARE_'


def _material(directory, host=HOST, *, start=-1, end=2, dns_only=False):
    root, signer = issue('Temporary subscription CA')
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.DNSName(host) if dns_only else x509.IPAddress(ipaddress.IPv4Address(host))
    now = datetime.now(timezone.utc)
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, host)]))
            .issuer_name(root.subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now + timedelta(days=start)).not_valid_after(now + timedelta(days=end))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([name]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False)
            .sign(signer, hashes.SHA256()))
    cert, secret = Path(directory) / 'fixture-leaf.pem', Path(directory) / 'fixture-secret.pem'
    cert.write_bytes(pem((leaf, key)))
    with os.fdopen(os.open(secret, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), 'wb') as stream:
        stream.write(private_key((leaf, key)))
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.load_verify_locations(cadata=pem((root, signer)).decode('ascii'))
    return cert, secret, client


def make_settings(directory, host=HOST, clients=CLIENTS, port=8443):
    cert, secret, client = _material(directory, host)
    return share.Settings(host=host, port=port, clients=clients, cert=cert, key=secret), client


@unittest.skipUnless(os.name == 'posix' and os.path.isdir('/dev/fd'), 'requires secure descriptor paths')
class ShareTLS(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cert, self.secret, self.client = _material(self.home)
        self.enterContext(patch.dict(os.environ, {PREFIX + name: '' for name in share._NAMES}))
        self.env = {PREFIX + k: str(v) for k, v in dict(HOST=HOST, CLIENTS=CLIENTS, PORT=8443,
                                                       CERT=self.cert, KEY=self.secret).items()}

    def settings(self, **overrides):
        with patch.dict(os.environ, {**self.env, **{PREFIX + k: str(v) for k, v in overrides.items()}}):
            return share.load_settings()

    def refused(self, fn, **overrides):
        with self.assertRaises(VpnError) as caught:
            fn(**overrides)
        self.assertEqual(str(caught.exception), 'invalid_share_settings')
        self.assertIsNone(caught.exception.__context__)

    def test_strict_settings_and_peer_scope(self):
        self.assertIsNone(share.load_settings())
        for field in share._NAMES:
            self.refused(self.settings, **{field: ''})
        for field, values in (
                ('HOST', ('0.0.0.0', '127.0.0.1', '::1', '192.168.040.2', 'localhost', '8.8.8.8')),
                ('CLIENTS', ('192.168.40.0/23', '192.168.41.0/24', HOST, '192.168.40.3/24',
                             '0.0.0.0/0', '::/0', '192.168.40.3/32,192.168.40.4/32')),
                ('PORT', ('0', '443', '1023', '65536', '08443', '8443 ', '8443.0', '+8443')),
                ('KEY', ('relative.key', 'https://private.invalid/key', self.home)),
                ('CERT', ('relative.pem', self.home))):
            for value in values:
                with self.subTest(field=field, value=value):
                    self.refused(self.settings, **{field: value})
        settings = self.settings()
        self.assertEqual(settings.origin, 'https://192.168.40.2:8443')
        self.assertTrue(settings.allows('192.168.40.3'))
        for peer in ('127.0.0.1', '192.168.40.4', '::ffff:192.168.40.3', '192.168.40.3 ', 1, None):
            self.assertFalse(settings.allows(peer))
        self.assertTrue(self.settings(CLIENTS='192.168.40.0/24', PORT=65535).allows('192.168.40.250'))
        self.assertNotIn(HOST, repr(settings))
        self.assertNotIn(self.secret.name, repr(settings))
        with self.assertRaises(TypeError):
            pickle.dumps(settings)

    def test_tls_handshake_without_a_socket(self):
        settings = self.settings(PORT=1024)
        context = settings.context()
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        client = self.client.wrap_bio(incoming, outgoing, server_hostname=HOST)
        server = context.wrap_bio(outgoing, incoming, server_side=True)
        for _ in range(10):
            for peer in (client, server):
                try:
                    peer.do_handshake()
                except ssl.SSLWantReadError:
                    pass
            if client.version() and server.version():
                break
        self.assertIn(client.version(), ('TLSv1.2', 'TLSv1.3'))
        client.write(b'fixture')
        self.assertEqual(server.read(), b'fixture')

    def test_invalid_certificates_permissions_and_replacement(self):
        self.refused(self.settings, HOST='192.168.40.5')
        self.secret.chmod(0o644)
        self.refused(self.settings)
        self.secret.chmod(0o600)
        link = self.home / 'link.pem'
        link.symlink_to(self.secret)
        self.refused(self.settings, KEY=link)
        for kwargs in (dict(start=-2, end=-1), dict(start=1, end=2), dict(dns_only=True)):
            _material(self.home, **kwargs)
            self.refused(self.settings)
        _material(self.home)
        settings = self.settings()
        self.secret.write_bytes(private_key(issue('Another key')))
        self.refused(self.settings)
        self.refused(settings.context)
        _material(self.home)
        settings = self.settings()
        replacement = self.home / 'other'
        replacement.mkdir()
        cert, key, _ = _material(replacement)
        cert.replace(self.cert)
        key.replace(self.secret)
        self.refused(settings.context)
        self.assertIsInstance(self.settings().context(), ssl.SSLContext)

    def test_owner_hardlink_and_file_swap_during_loading(self):
        with patch.object(os, 'geteuid', return_value=os.geteuid() + 1):
            self.refused(self.settings)
        swapped = self.home / 'replacement.pem'
        swapped.write_bytes(self.cert.read_bytes())
        load = ssl.SSLContext.load_cert_chain

        def change_path(context, *args, **kwargs):
            swapped.replace(self.cert)
            return load(context, *args, **kwargs)

        with patch.object(ssl.SSLContext, 'load_cert_chain', change_path):
            self.refused(self.settings)
        (self.home / 'second-key-link').hardlink_to(self.secret)
        self.refused(self.settings)
