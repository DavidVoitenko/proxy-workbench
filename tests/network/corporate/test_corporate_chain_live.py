"""One loopback-only corporate TLS service. No application request is allowed."""
from contextlib import redirect_stderr, redirect_stdout
import io
import ipaddress
import json
from pathlib import Path
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from proxy_workbench.network.corporate import chain
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import pem, private_key
from tests.network.corporate.test_corporate_chain import cert_sha256, make_cert


class _TLSProbe(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        try:
            with self.server.context.wrap_socket(self.request, server_side=True) as tls:
                self.server.received.append(tls.recv(1))
        except ssl.SSLError:
            self.server.rejections += 1
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return


class LiveCorporateChainTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = make_cert('PrivateMarker Root', limit=1)
        self.issuer = make_cert('PrivateMarker Issuer', self.root, limit=0)
        self.leaf = make_cert('PrivateMarker Leaf', self.issuer, is_ca=False,
                              san=[x509.IPAddress(ipaddress.ip_address('127.0.0.1'))])
        self.ca = self.home / 'private-marker.pem'
        self.ca.write_bytes(pem(self.root))

    def serve(self, *, leaf=None, send_issuer=True, send_root=False):
        cert = self.home / 'service.pem'
        key = self.home / 'service.key'
        leaf = leaf or self.leaf
        cert.write_bytes(pem(leaf) + (pem(self.issuer) if send_issuer else b'') +
                         (pem(self.root) if send_root else b''))
        key.write_bytes(private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        context.num_tickets = 0
        server = self.enterContext(socketserver.TCPServer(('127.0.0.1', 0), _TLSProbe))
        server.context, server.received, server.rejections = context, [], 0
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        return server

    def arguments(self, server):
        return ['live', '--origin', f'https://127.0.0.1:{server.server_address[1]}',
                '--confirm-owner', '127.0.0.1', '--ca', str(self.ca)]

    def report(self, raw):
        for marker in ('private-marker', 'privatemarker', '127.0.0.1', 'begin certificate',
                       'private key', str(self.home).lower()):
            self.assertNotIn(marker, raw.lower())
        result = json.loads(raw)
        self.assertEqual(result['mode'], 'live_tls')
        self.assertFalse(result['interception_proven'])
        self.assertFalse(result['corporate_ca_proven'])
        return result

    def cli(self, argv):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err, \
                patch.object(ssl, 'create_default_context', side_effect=AssertionError('unexpected default trust')):
            status = chain.main(argv)
        self.assertEqual(err.getvalue(), '')
        report = self.report(out.getvalue())
        self.assertEqual(status, 0 if report['ok'] else 1)
        return report

    def test_exact_consent_and_compatible_ca_before_dns(self):
        options = ['live', '--origin', 'https://127.0.0.1', '--confirm-owner', '127.0.0.1',
                   '--ca', str(self.ca)]
        with patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')), \
                patch.object(socket, 'create_connection', side_effect=AssertionError('unexpected network')):
            self.assertEqual(self.cli([*options[:4], 'other.test', *options[5:]])['code'],
                             'ownership_confirmation_required')
            for invalid in ('http://127.0.0.1', 'https://127.1', 'https://user@127.0.0.1',
                            'https://127.0.0.1/path', 'https://127.0.0.1?query', 'https://127.0.0.1#part',
                            'https://127.0.0.1:0', 'https://127.0.0.1:0443'):
                with self.subTest(invalid=invalid):
                    self.assertEqual(self.cli([*options[:2], invalid, *options[3:]])['code'], 'invalid_origin')
            for bad_args in (options[:3] + options[5:], [*options, '--system-roots'],
                             [*options, '--origin', 'https://127.0.0.1:8080'],
                             [*options, '--confirm-owner', '127.0.0.1'],
                             [*options, '--bundle-dir', str(self.home)], [*options, '--chain', str(self.ca)]):
                with self.assertRaises(SystemExit) as exc, redirect_stderr(io.StringIO()) as err:
                    chain.main(bad_args)
                self.assertEqual(exc.exception.code, 2)
                self.assertNotIn(str(self.home), err.getvalue())
            with patch.object(ssl.SSLSocket, 'get_verified_chain', None, create=True):
                self.assertEqual(self.cli(options)['code'], 'unsupported_verification')
            if hasattr(ssl.SSLSocket, 'get_verified_chain'):
                self.ca.write_bytes(pem(self.issuer))
                self.assertEqual(self.cli(options)['code'], 'invalid_ca_chain')

    @unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
    def test_real_cli_verified_chain_sends_no_http_and_writes_no_files(self):
        server = self.serve()
        before = set(self.home.iterdir())
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain',
                               *self.arguments(server)], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.stderr, '')
        report = self.report(proc.stdout)
        self.assertEqual((proc.returncode, report['code']), (0, 'matched'))
        self.assertEqual(report['trust_scope'], 'supplied_private_ca_only')
        self.assertEqual(report['leaf_sha256'], cert_sha256(self.leaf))
        self.assertEqual(report['anchor_sha256'], cert_sha256(self.root))
        self.assertEqual((report['presented_chain_length'], report['verified_chain_length']), (2, 3))
        self.assertEqual(server.received, [b''])
        self.assertEqual(before, set(self.home.iterdir()))

    @unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
    def test_wrong_name_untrusted_peer_and_ambiguous_authorities(self):
        wrong = make_cert('PrivateMarker Leaf', self.issuer, is_ca=False, san=[x509.DNSName('other.test')])
        self.assertEqual(self.cli(self.arguments(self.serve(leaf=wrong)))['code'], 'hostname_mismatch')
        args = self.arguments(self.serve(send_root=True))
        self.assertEqual(self.cli([*args, '--ca', str(self.ca)])['code'], 'ambiguous_ca_match')
        self.ca.write_bytes(pem(make_cert('PrivateMarker Other')))
        self.assertEqual(self.cli(args)['code'], 'tls_certificate_rejected')

    @unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
    def test_missing_and_inconsistent_live_evidence(self):
        args = self.arguments(self.serve())
        raw = [pair[0].public_bytes(serialization.Encoding.DER) for pair in (self.leaf, self.issuer, self.root)]
        for field, value, code in (
            ('get_unverified_chain', [], 'tls_chain_unavailable'),
            ('get_unverified_chain', [raw[0], raw[0]], 'tls_chain_unavailable'),
            ('get_verified_chain', [raw[0]], 'tls_chain_inconsistent'),
            ('get_verified_chain', [raw[0], raw[-1]], 'tls_chain_inconsistent'),
            ('get_unverified_chain', raw[1:], 'tls_chain_inconsistent'),
            ('get_unverified_chain', [raw[0], b'malformed'], 'invalid_certificate'),
        ):
            with self.subTest(field=field, code=code), patch.object(ssl.SSLSocket, field, return_value=value):
                report = self.cli(args)
                self.assertEqual(report['code'], code)
                self.assertFalse(report['ok'])

    @unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
    def test_ca_snapshot_survives_file_change_after_handshake(self):
        args = self.arguments(self.serve(send_issuer=False))
        self.ca.write_bytes(pem(self.root) + pem(self.issuer))
        read = chain._live_chains

        def replace_file(tls):
            self.ca.write_bytes(pem(make_cert('PrivateMarker Other')))
            return read(tls)

        with patch.object(chain, '_live_chains', side_effect=replace_file):
            report = self.cli(args)
        self.assertEqual(report['code'], 'matched')
        self.assertTrue(report['used_ca_intermediates'])
        self.assertEqual(report['anchor_sha256'], cert_sha256(self.root))
