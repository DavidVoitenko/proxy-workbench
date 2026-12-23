"""A confirmed corporate root must work alone before a live TLS bundle is written."""
from contextlib import redirect_stderr
import io
import socket
import ssl
import subprocess
import sys
import unittest
from unittest.mock import patch

from cryptography import x509

from proxy_workbench.network.corporate import ca as corporate_ca, chain
from tests.network.corporate import test_corporate_chain_live as fixture
from tests.base.test_corporate_bundle import FILES
from tests.network.corporate.test_corporate_ca import pem
from tests.network.corporate.test_corporate_chain import cert_sha256, make_cert, sha256_bytes


@unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
class LiveBundleTests(unittest.TestCase):
    serve = fixture.LiveCorporateChainTests.serve
    arguments = fixture.LiveCorporateChainTests.arguments
    report = fixture.LiveCorporateChainTests.report
    cli = fixture.LiveCorporateChainTests.cli

    def setUp(self):
        fixture.LiveCorporateChainTests.setUp(self)
        self.other = make_cert('PrivateMarker Other')
        self.ca.write_bytes((pem(self.other) + pem(self.root) + pem(self.issuer)).replace(b'\n', b'\r\n'))
        self.pin = sha256_bytes(pem(self.root))
        self.target = self.home / 'approved-bundle'

    def options(self, server):
        return [*self.arguments(server), '--confirm-sha256', self.pin, '--bundle-dir', str(self.target)]

    def test_public_cli_exports_one_canonical_local_root_only(self):
        server = self.serve()
        preview = self.cli(self.arguments(server))
        self.assertEqual(preview['root_pem_sha256'], self.pin)
        self.assertFalse(preview['confirmed'])
        self.assertEqual(preview['ca_sha256'], sha256_bytes(self.ca.read_bytes()))
        self.assertFalse(self.target.exists())
        confirmed = self.cli([*self.arguments(server), '--confirm-sha256', self.pin.upper()])
        self.assertTrue(confirmed['confirmed'])
        self.assertFalse(self.target.exists())
        process = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain',
                                  *self.options(server)], capture_output=True, text=True, timeout=20)
        self.assertEqual(process.stderr, '')
        report = self.report(process.stdout)
        self.assertEqual((process.returncode, report['code']), (0, 'bundle_created'))
        self.assertTrue(report['confirmed'])
        self.assertEqual(report['bundle_certificate_count'], 1)
        self.assertEqual(report['ca_certificate_count'], 3)
        self.assertEqual(report['ca_bundle_sha256'], self.pin)
        self.assertEqual(report['ca_sha256'], self.pin)
        self.assertEqual(report['source_ca_sha256'], preview['ca_sha256'])
        self.assertEqual(report['anchor_sha256'], cert_sha256(self.root))
        self.assertEqual(set(report['files']), FILES)
        self.assertEqual({p.name for p in self.target.iterdir()}, FILES)
        exported = self.target / 'company-ca.pem'
        self.assertEqual(exported.read_bytes(), pem(self.root))
        self.assertEqual(corporate_ca.preview(exported)['sha256'], self.pin)
        self.assertEqual(server.received, [b'', b'', b''])
        with patch.object(socket, 'create_connection', side_effect=AssertionError('unexpected network')):
            self.assertEqual(self.cli(self.options(server))['code'], 'bundle_exists')
        self.assertEqual(exported.read_bytes(), pem(self.root))

    def test_bad_pins_and_paths_rejected_before_connection(self):
        args = self.arguments(self.serve())
        with patch.object(socket, 'create_connection', side_effect=AssertionError('unexpected network')):
            for pin in ('bad', cert_sha256(self.root), sha256_bytes(self.ca.read_bytes()),
                        sha256_bytes(pem(self.leaf)), sha256_bytes(pem(self.issuer))):
                result = self.cli([*args, '--confirm-sha256', pin, '--bundle-dir', str(self.target)])
                self.assertIn(result['code'], ('pem_pin_required', 'pem_pin_mismatch'))
            for path in ('relative', '//invalid/share', str(self.home / '..' / 'escape')):
                result = self.cli([*args, '--confirm-sha256', self.pin, '--bundle-dir', path])
                self.assertEqual(result['code'], 'local_bundle_required')
            for extra in (['--bundle-dir', str(self.target)],
                          ['--confirm-sha256', self.pin, '--confirm-sha256', self.pin],
                          ['--confirm-sha256', self.pin, '--bundle-dir', 'a', '--bundle-dir', 'b']):
                with self.assertRaises(SystemExit) as exc, redirect_stderr(io.StringIO()):
                    chain.main([*args, *extra])
                self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.target.exists())

    def test_wrong_name_wrong_root_missing_intermediate_and_ambiguity_do_not_export(self):
        wrong = make_cert('PrivateMarker Leaf', self.issuer, is_ca=False, san=[x509.DNSName('other.test')])
        self.assertEqual(self.cli(self.options(self.serve(leaf=wrong)))['code'], 'hostname_mismatch')
        self.assertEqual(self.cli(self.options(self.serve(send_issuer=False)))['code'], 'tls_certificate_rejected')
        server = self.serve(send_root=True)
        args = self.options(server)
        self.assertEqual(self.cli([*args, '--ca', str(self.ca)])['code'], 'ambiguous_ca_match')
        args[args.index(self.pin)] = sha256_bytes(pem(self.other))
        self.assertEqual(self.cli(args)['code'], 'tls_certificate_rejected')
        with patch.object(ssl.SSLSocket, 'get_verified_chain', return_value=[]):
            self.assertEqual(self.cli(self.options(server))['code'], 'tls_chain_unavailable')
        self.assertFalse(self.target.exists())

    def test_staged_bytes_cannot_be_replaced_by_peer_or_path_change(self):
        server = self.serve()
        read = chain._live_chains

        def swap(tls):
            self.ca.write_bytes(pem(self.other))
            return read(tls)

        with patch.object(chain, '_live_chains', side_effect=swap):
            report = self.cli(self.options(server))
        self.assertEqual(report['code'], 'bundle_created')
        self.assertEqual((self.target / 'company-ca.pem').read_bytes(), pem(self.root))
        self.assertEqual(self.ca.read_bytes(), pem(self.other))
