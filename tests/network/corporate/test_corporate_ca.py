"""Ephemeral public CA fixtures and real HTTPS handshakes on loopback only."""
from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import ipaddress
import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.network.corporate import ca
from proxy_workbench.base import tls
from tests.support.offline_guard import offline_network


def issue(name, issuer=None, *, is_ca=True, signing=True, start=-1, end=2, limit=None):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, name)])
    issuer_name, signer = (issuer[0].subject, issuer[1]) if issuer else (subject, key)
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer_name)
            .serial_number(x509.random_serial_number()).public_key(key.public_key())
            .not_valid_before(now + timedelta(days=start)).not_valid_after(now + timedelta(days=end))
            .add_extension(x509.BasicConstraints(ca=is_ca, path_length=limit), critical=True)
            .add_extension(x509.KeyUsage(True, False, False, False, False, is_ca and signing,
                                         is_ca, False, False), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False))
    if not is_ca:
        cert = (cert.add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),
                               critical=False))
    return cert.sign(signer, hashes.SHA256()), key


def pem(pair):
    return pair[0].public_bytes(serialization.Encoding.PEM)


def private_key(pair):
    return pair[1].private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption())


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'local-fixture')

    def log_message(self, *args):
        pass


class CorporateCATests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / 'ca.pem'
        self.root = issue('Temporary root', limit=1)
        self.intermediate = issue('Temporary issuer', self.root, limit=0)
        self.leaf = issue('Temporary service', self.intermediate, is_ca=False)
        self.file.write_bytes(pem(self.root))
        self.pin = hashlib.sha256(self.file.read_bytes()).hexdigest()
        self.profile = {'path': str(self.file), 'sha256': self.pin}

    def serve(self, *, send_intermediate=True):
        chain, key = self.home / 'chain.pem', self.home / 'server.key'
        chain.write_bytes(pem(self.leaf) + (pem(self.intermediate) if send_intermediate else b''))
        key.write_bytes(private_key(self.leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain, key)
        server = self.enterContext(HTTPServer(('127.0.0.1', 0), Handler))
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        self.port = server.server_port
        self.url = f'https://127.0.0.1:{self.port}/'

    def fetch(self, context, host='127.0.0.1'):
        with closing(http.client.HTTPSConnection(host, self.port, context=context, timeout=3)) as client:
            client.request('GET', '/')
            return client.getresponse().read()

    def test_only_selected_https_profile_trusts_test_server(self):
        self.serve()
        ordinary = tls.default_context()
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.fetch(ordinary)
        self.assertIsNone(ca.context_for_url(self.url, None))
        selected = ca.context_for_url(self.url, self.profile)
        self.assertTrue(selected.check_hostname)
        self.assertEqual(selected.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(self.fetch(selected), b'local-fixture')
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.fetch(selected, host='localhost')
        self.file.write_bytes(pem(issue('Unrelated root')))
        unrelated = ca.build_context(self.file, ca.preview(self.file)['sha256'])
        for context in (unrelated, ordinary, tls.default_context()):
            with self.assertRaises(ssl.SSLCertVerificationError):
                self.fetch(context)

    def test_intermediate_must_chain_to_a_root(self):
        self.serve(send_intermediate=False)
        with self.assertRaises(ssl.SSLCertVerificationError):
            self.fetch(ca.build_context(self.file, self.pin))
        self.file.write_bytes(pem(self.intermediate))
        with self.assertRaisesRegex(ca.CorporateCAError, 'invalid_ca_chain'):
            ca.preview(self.file)
        self.file.write_bytes(pem(self.intermediate) + pem(self.root))
        report = ca.preview(self.file)
        self.assertEqual(report['count'], 2)
        context = ca.build_context(self.file, report['sha256'])
        self.assertFalse(context.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN)
        self.assertEqual(self.fetch(context), b'local-fixture')

    def test_invalid_certificates_and_unrelated_material(self):
        restricted = issue('Restricted root', limit=0)
        for raw, code in (
                (pem(issue('Expired', start=-3, end=-1)), 'certificate_outside_validity'),
                (pem(issue('Future', start=1)), 'certificate_outside_validity'),
                (pem(self.leaf), 'ca_required'),
                (pem(issue('Not allowed', signing=False)), 'ca_signing_not_allowed'),
                (pem(self.root) + pem(self.root).replace(b'\n', b'\r\n'), 'duplicate_certificate'),
                (pem(self.root) + pem(issue('Temporary root')), 'ambiguous_issuer'),
                (pem(self.intermediate) + pem(issue('Temporary root')), 'invalid_ca_chain'),
                (pem(restricted) + pem(issue('Forbidden issuer', restricted)), 'invalid_ca_chain'),
                (pem(self.root) + private_key(self.root), 'certificates_only'),
                (b'comment\n' + pem(self.root), 'certificates_only'),
                (pem(self.root) + b'garbage', 'certificates_only'),
                (pem(self.root) * (ca.MAX_CERTIFICATES + 1), 'too_many_certificates'),
                (b'-----BEGIN CERTIFICATE-----\nbm90LWRlcg==\n-----END CERTIFICATE-----', 'invalid_certificate'),
                (b'x' * (ca.MAX_PEM_BYTES + 1), 'pem_too_large')):
            with self.subTest(code=code):
                self.file.write_bytes(raw)
                with self.assertRaisesRegex(ca.CorporateCAError, code):
                    ca.preview(self.file)

    def test_reject_untrusted_paths_and_symlinks(self):
        for path in ('relative.pem', self.home, self.home / 'missing.pem', None):
            with self.subTest(path=path), self.assertRaises(ca.CorporateCAError):
                ca.preview(path)
        with patch.object(Path, 'lstat', side_effect=AssertionError('unexpected filesystem access')):
            with self.assertRaisesRegex(ca.CorporateCAError, 'local_pem_required'):
                ca.preview('//example.invalid/share/a.pem')
        link = self.home / 'link.pem'
        try:
            link.symlink_to(self.file)
        except OSError:
            self.skipTest('requires symlink support')
        with self.assertRaisesRegex(ca.CorporateCAError, 'local_pem_required'):
            ca.preview(link)

    def test_no_implicit_trust_or_pin_refresh(self):
        with patch.object(ca.tls, 'default_context', side_effect=AssertionError('unexpected trust change')):
            report = ca.preview(self.file)
            self.assertEqual(report['sha256'], self.pin)
            self.assertEqual(report['certificates'][0]['sha256'], self.root[0].fingerprint(hashes.SHA256()).hex())
            self.assertIsNone(ca.context_for_url('http://localhost/', self.profile))
            for bad in (None, '', False, 'zz' * 32):
                with self.assertRaisesRegex(ca.CorporateCAError, 'pem_pin_required'):
                    ca.build_context(self.file, bad)
            for profile in ({}, dict(self.profile, verify=False), False):
                with self.assertRaisesRegex(ca.CorporateCAError, 'invalid_ca_profile'):
                    ca.context_for_url('https://localhost/', profile)
            for url in ('file:///other', 'https://', 'https://localhost:bad', 'https://user@localhost'):
                with self.assertRaisesRegex(ca.CorporateCAError, 'invalid_ca_url'):
                    ca.context_for_url(url, self.profile)
            self.file.write_bytes(pem(self.root) + b'\n')
            with self.assertRaisesRegex(ca.CorporateCAError, 'pem_pin_mismatch'):
                ca.context_for_url('https://localhost/', self.profile)

    def test_no_second_open_of_pem_after_pin_check(self):
        self.serve()
        create_context = tls.default_context

        def change_path():
            self.file.write_bytes(pem(issue('Replacement root')))
            return create_context()

        with patch.object(ca.tls, 'default_context', side_effect=change_path):
            self.assertEqual(self.fetch(ca.build_context(self.file, self.pin)), b'local-fixture')
        with self.assertRaisesRegex(ca.CorporateCAError, 'pem_pin_mismatch'):
            ca.build_context(self.file, self.pin)

    def test_command_preview_and_confirm_are_offline_and_do_not_persist(self):
        before = self.file.read_bytes()
        for args, code, status in (([], 'preview', 0), (['--confirm-sha256', self.pin.upper()], 'confirmed', 0),
                                   (['--confirm-sha256', '00' * 32], 'pem_pin_mismatch', 1)):
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(ca.main(['--pem', str(self.file), *args]), status)
            self.assertNotIn(str(self.home), out.getvalue())
            self.assertNotIn('BEGIN CERTIFICATE', out.getvalue())
            self.assertEqual(json.loads(out.getvalue())['code'], code)
        self.assertEqual(list(self.home.iterdir()), [self.file])
        self.assertEqual(self.file.read_bytes(), before)
