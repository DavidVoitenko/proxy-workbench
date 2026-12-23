"""Offline synthetic tests for corporate-chain --system-roots discovery and bundle confirmation."""
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import http.client
from http.server import HTTPServer
import io
import ipaddress
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.network.corporate import ca, chain, roots
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import Handler, pem, private_key
from tests.network.corporate.test_corporate_chain import cert_sha256, make_cert, sha256_bytes


def synthetic_store_factory(certs_or_pems):
    """Build a purely synthetic SSLContext factory without touching any OS trust store."""
    payload = b''.join(
        item if isinstance(item, bytes) else pem(item)
        for item in certs_or_pems
    )

    def _factory():
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        if payload:
            ctx.load_verify_locations(cadata=payload.decode('ascii'))
        return ctx

    return _factory


class _RawCertStore:
    def __init__(self, raw_certs):
        self._raw_certs = raw_certs

    def get_ca_certs(self, binary_form=False):
        assert binary_form is True
        return self._raw_certs


class CorporateRootsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, SSLKEYLOGFILE=''))
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

        self.root_other = make_cert('PrivateMarker Other Root', limit=1)
        self.root_corp = make_cert('PrivateMarker Corp Root', limit=1)
        self.inter_corp = make_cert('PrivateMarker Corp Issuer', self.root_corp, limit=0)
        self.leaf_corp = make_cert(
            'service.private-marker.test',
            self.inter_corp,
            is_ca=False,
            san=[
                x509.DNSName('service.private-marker.test'),
                x509.IPAddress(ipaddress.ip_address('127.0.0.1')),
            ],
        )

        self.chain_path = self.home / 'private-marker-chain.pem'
        self.chain_path.write_bytes(pem(self.leaf_corp) + pem(self.inter_corp))

        self.ca_corp_path = self.home / 'ca-corp.pem'
        self.ca_corp_path.write_bytes(pem(self.root_corp))

        self.store_factory = synthetic_store_factory([self.root_other, self.root_corp, self.root_corp])

    def run_cli(self, *argv, factory=None):
        ctx_factory = self.store_factory if factory is None else factory
        with (
            patch.object(ssl, 'create_default_context', side_effect=ctx_factory),
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            status = chain.main(list(argv))
        self.assertEqual(err.getvalue(), '')
        output = out.getvalue()
        for forbidden in (
            str(self.home),
            'PrivateMarker',
            'private-marker',
            'BEGIN CERTIFICATE',
            'PRIVATE KEY',
        ):
            self.assertNotIn(forbidden, output)
        return status, json.loads(output)

    def test_system_roots_discovery_confirmed_bundle_and_loopback_https(self):
        status, report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--system-roots',
        )
        self.assertEqual(status, 0)
        expected_pem_sha = sha256_bytes(pem(self.root_corp))
        self.assertEqual(report['ok'], True)
        self.assertEqual(report['code'], 'matched')
        self.assertEqual(report['trust_scope'], 'python_default_tls_context_only')
        self.assertIs(report['external_trust_policies_checked'], False)
        self.assertIs(report['interception_proven'], False)
        self.assertIs(report['corporate_ca_proven'], False)
        self.assertEqual(report['chain_provenance'], 'matches_system_root')
        self.assertEqual(report['ca_sha256'], expected_pem_sha)
        self.assertEqual(report['ca_bundle_sha256'], expected_pem_sha)
        self.assertEqual(report['anchor_sha256'], cert_sha256(self.root_corp))
        self.assertEqual(report['leaf_sha256'], cert_sha256(self.leaf_corp))
        self.assertEqual(report['ca_certificate_count'], 1)
        self.assertEqual(report['verified_chain_length'], 3)
        self.assertEqual(report['presented_chain_length'], 2)
        self.assertEqual(report['system_root_count'], 2)
        self.assertIs(report['corporate_ca_compatible'], True)
        self.assertIs(report['confirmed'], False)

        # Confirmation without --bundle-dir verifies uppercase pin and writes nothing.
        status_confirm, confirmed = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', '127.0.0.1',
            '--system-roots',
            '--confirm-sha256', report['ca_sha256'].upper(),
        )
        self.assertEqual(status_confirm, 0)
        self.assertEqual(confirmed['code'], 'matched')
        self.assertIs(confirmed['confirmed'], True)
        self.assertNotIn('files', confirmed)

        # Confirmed --bundle-dir publishes via corporate_bundle and interoperates with corporate_ca/loopback HTTPS.
        bundle_dir = self.home / 'bundle'
        status_bundle, bundle_report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--system-roots',
            '--confirm-sha256', report['ca_sha256'],
            '--bundle-dir', str(bundle_dir),
        )
        self.assertEqual(status_bundle, 0)
        self.assertEqual(bundle_report['code'], 'bundle_created')
        self.assertIs(bundle_report['confirmed'], True)
        self.assertEqual(
            bundle_report['files'],
            ['Dockerfile.example', 'README.md', 'company-ca.pem', 'compose.example.yaml', 'session.env'],
        )
        company_pem = bundle_dir / 'company-ca.pem'
        self.assertEqual(sha256_bytes(company_pem.read_bytes()), report['ca_sha256'])
        self.assertEqual(ca.preview(company_pem)['sha256'], report['ca_sha256'])

        status_ca, ca_report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', '127.0.0.1',
            '--ca', str(company_pem),
        )
        self.assertEqual((status_ca, ca_report['ok'], ca_report['ca_sha256']), (0, True, report['ca_sha256']))

        key_path = self.home / 'leaf.key'
        key_path.write_bytes(private_key(self.leaf_corp))
        server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_ctx.load_cert_chain(self.chain_path, key_path)
        server = self.enterContext(HTTPServer(('127.0.0.1', 0), Handler))
        server.socket = server_ctx.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)

        with patch.object(ca.tls, 'default_context', side_effect=synthetic_store_factory([self.root_other])):
            client_ctx = ca.build_context(company_pem, report['ca_sha256'])
        with closing(http.client.HTTPSConnection('127.0.0.1', server.server_port, context=client_ctx, timeout=3)) as conn:
            conn.request('GET', '/')
            self.assertEqual(conn.getresponse().read(), b'local-fixture')

        other_ctx = synthetic_store_factory([self.root_other])()
        with self.assertRaises(ssl.SSLCertVerificationError):
            with closing(http.client.HTTPSConnection('127.0.0.1', server.server_port, context=other_ctx, timeout=3)) as conn:
                conn.request('GET', '/')

    def test_presented_root_is_never_an_anchor_and_store_intermediate_is_not_promoted(self):
        target = self.home / 'rejected'
        self.chain_path.write_bytes(pem(self.leaf_corp) + pem(self.inter_corp) + pem(self.root_corp))
        for store, pin_pair, reason in (
            ([self.root_other], self.root_corp, 'untrusted_issuer'),
            ([self.inter_corp], self.inter_corp, 'invalid_ca_chain'),
        ):
            with self.subTest(reason=reason):
                status, report = self.run_cli(
                    '--chain', str(self.chain_path), '--host', '127.0.0.1', '--system-roots',
                    '--confirm-sha256', sha256_bytes(pem(pin_pair)), '--bundle-dir', str(target),
                    factory=synthetic_store_factory(store),
                )
                self.assertEqual((status, report['code']), (1, reason))
                self.assertFalse(target.exists())

    def test_root_constraints_block_export_even_with_exact_pin(self):
        target = self.home / 'rejected'
        root, key = self.root_corp

        def reissue(extension, critical=False):
            builder = (
                x509.CertificateBuilder().subject_name(root.subject).issuer_name(root.subject)
                .serial_number(x509.random_serial_number()).public_key(root.public_key())
                .not_valid_before(root.not_valid_before_utc).not_valid_after(root.not_valid_after_utc)
            )
            for ext in root.extensions:
                if ext.oid != extension.oid:
                    builder = builder.add_extension(ext.value, ext.critical)
            return builder.add_extension(extension, critical).sign(key, hashes.SHA256()), key

        scenarios = (
            (x509.BasicConstraints(True, 0), True, 'path_length_exceeded'),
            (x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.CLIENT_AUTH]), False, 'purpose_mismatch'),
            (x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE]), False, 'purpose_mismatch'),
            (x509.NameConstraints([x509.DNSName('other.test')], None), True, 'name_constraints_violation'),
            (x509.NameConstraints(None, [x509.DNSName('private-marker.test')]), True, 'name_constraints_violation'),
            (x509.NameConstraints(None, [x509.IPAddress(ipaddress.ip_network('127.0.0.0/8'))]),
             True, 'name_constraints_violation'),
            (x509.NameConstraints([x509.RFC822Name('other.test')], None), True, 'unsupported_verification'),
            (x509.PolicyConstraints(0, None), False, 'unsupported_verification'),
            (x509.InhibitAnyPolicy(0), False, 'unsupported_verification'),
            (x509.UnrecognizedExtension(x509.ObjectIdentifier('1.2.3.4.5'), b'opaque'),
             True, 'unsupported_critical_extension'),
        )
        for extension, critical, reason in scenarios:
            with self.subTest(extension=extension):
                candidate = reissue(extension, critical)
                status, report = self.run_cli(
                    '--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                    '--system-roots', '--confirm-sha256', sha256_bytes(pem(candidate)),
                    '--bundle-dir', str(target), factory=synthetic_store_factory([candidate]),
                )
                self.assertEqual((status, report['code']), (1, reason))
                self.assertFalse(target.exists())

        # Same DN and key, different DER. The pin must never break a tie.
        other = reissue(x509.BasicConstraints(True, 2), True)
        status, report = self.run_cli(
            '--chain', str(self.chain_path), '--host', '127.0.0.1', '--system-roots',
            '--confirm-sha256', sha256_bytes(pem(self.root_corp)), '--bundle-dir', str(target),
            factory=synthetic_store_factory([other, self.root_corp]),
        )
        self.assertEqual((status, report['code']), (1, 'ambiguous_ca_match'))
        self.assertFalse(target.exists())

    def test_irrelevant_roots_filtered_and_duplicate_der_deduplicated(self):
        raw = [pair[0].public_bytes(serialization.Encoding.DER)
               for pair in (self.root_corp, self.root_other, self.root_corp)]
        with patch.object(ca, '_validate', wraps=ca._validate) as validate:
            status, report = self.run_cli(
                '--chain', str(self.chain_path), '--host', '127.0.0.1', '--system-roots',
                factory=lambda: _RawCertStore(raw),
            )
        self.assertEqual((status, report['system_root_count']), (0, 2))
        validate.assert_called_once_with([self.root_corp[0]])
        raw.append(b'PrivateMarker invalid DER')
        self.assertEqual(self.run_cli(
            '--chain', str(self.chain_path), '--host', '127.0.0.1', '--system-roots',
            factory=lambda: _RawCertStore(raw),
        ), (1, {'ok': False, 'code': 'invalid_certificate'}))

    def test_bundle_dir_requires_exact_confirm_sha256_and_safe_path(self):
        expected_sha = sha256_bytes(pem(self.root_corp))
        target = self.home / 'unused-bundle'

        for extra, code in (
            (('--bundle-dir', str(target)), 'pem_pin_required'),
            (('--confirm-sha256', 'not-a-pin', '--bundle-dir', str(target)), 'pem_pin_required'),
            (('--confirm-sha256', '0' * 64, '--bundle-dir', str(target)), 'pem_pin_mismatch'),
            (('--confirm-sha256', cert_sha256(self.root_corp), '--bundle-dir', str(target)), 'pem_pin_mismatch'),
        ):
            status, report = self.run_cli(
                '--chain', str(self.chain_path),
                '--host', 'service.private-marker.test',
                '--system-roots',
                *extra,
            )
            self.assertEqual((status, report), (1, {'ok': False, 'code': code}))
            self.assertFalse(target.exists())

        existing = self.home / 'existing'
        existing.mkdir()
        status, exists_report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--system-roots',
            '--confirm-sha256', expected_sha,
            '--bundle-dir', str(existing),
        )
        self.assertEqual((status, exists_report), (1, {'ok': False, 'code': 'bundle_exists'}))

        for bad_dir in ('relative-bundle', str(self.home / '..' / 'escape')):
            status, bad_report = self.run_cli(
                '--chain', str(self.chain_path),
                '--host', 'service.private-marker.test',
                '--system-roots',
                '--confirm-sha256', expected_sha,
                '--bundle-dir', bad_dir,
            )
            self.assertEqual((status, bad_report), (1, {'ok': False, 'code': 'local_bundle_required'}))

        with patch.object(Path, 'lstat', side_effect=AssertionError('unexpected filesystem access')):
            self.assertEqual(
                self._call_bundle_syntax_fail('//example.invalid/share/bundle', expected_sha),
                (1, {'ok': False, 'code': 'local_bundle_required'}),
            )

        real_dir = self.home / 'real-dir'
        real_dir.mkdir()
        link_dir = self.home / 'link-dir'
        try:
            link_dir.symlink_to(real_dir, target_is_directory=True)
        except OSError:
            self.skipTest('requires symlink support')
        status, link_report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--system-roots',
            '--confirm-sha256', expected_sha,
            '--bundle-dir', str(link_dir / 'bundle'),
        )
        self.assertEqual((status, link_report), (1, {'ok': False, 'code': 'local_bundle_required'}))

        # --ca mode rejects --confirm-sha256 / --bundle-dir without consulting ssl.create_default_context.
        for flag_args in (
            ('--confirm-sha256', expected_sha),
            ('--bundle-dir', str(target)),
        ):
            status, ca_flag_report = self.run_cli(
                '--chain', str(self.chain_path),
                '--host', 'service.private-marker.test',
                '--ca', str(self.ca_corp_path),
                *flag_args,
                factory=AssertionError('unexpected system root access'),
            )
            self.assertEqual((status, ca_flag_report), (1, {'ok': False, 'code': 'system_roots_required'}))

    def _call_bundle_syntax_fail(self, bad_dir, expected_sha):
        with (
            patch.object(ssl, 'create_default_context', side_effect=self.store_factory),
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            status = chain.main([
                '--chain', str(self.chain_path),
                '--host', 'service.private-marker.test',
                '--system-roots',
                '--confirm-sha256', expected_sha,
                '--bundle-dir', bad_dir,
            ])
        self.assertEqual(err.getvalue(), '')
        return status, json.loads(out.getvalue())

    def test_strict_verification_rejects_expired_mismatch_forged_and_partial_chains(self):
        exp_leaf = make_cert('s.test', self.inter_corp, is_ca=False, start=-5, end=-1, san=[x509.DNSName('s.test')])
        fut_leaf = make_cert('s.test', self.inter_corp, is_ca=False, start=2, end=5, san=[x509.DNSName('s.test')])
        exp_inter = make_cert('Exp Inter', self.root_corp, start=-5, end=-1, limit=0)
        leaf_exp_inter = make_cert('s.test', exp_inter, is_ca=False, san=[x509.DNSName('s.test')])
        leaf_no_san = make_cert('s.test', self.inter_corp, is_ca=False, san=None)
        leaf_client_eku = make_cert('s.test', self.inter_corp, is_ca=False, eku='client', san=[x509.DNSName('s.test')])
        leaf_is_ca = make_cert('s.test', self.inter_corp, is_ca=True, san=[x509.DNSName('s.test')])
        root_pl0 = make_cert('PL0 Root', limit=0)
        inter_pl1 = make_cert('PL1 Inter', root_pl0, limit=0)
        leaf_pl = make_cert('s.test', inter_pl1, is_ca=False, san=[x509.DNSName('s.test')])
        nc_inter = make_cert(
            'NC Inter',
            self.root_corp,
            limit=0,
            name_constraints=x509.NameConstraints(permitted_subtrees=[x509.DNSName('corp.test')],
                                                  excluded_subtrees=None),
        )
        leaf_nc_bad = make_cert('evil.test', nc_inter, is_ca=False, san=[x509.DNSName('evil.test')])
        crit_leaf = make_cert('crit.test', self.inter_corp, is_ca=False, san=[x509.DNSName('crit.test')],
                              critical_oid='1.2.3.4.5.6.7')

        same_dn_wrong_root = make_cert('PrivateMarker Corp Root', limit=1)
        wrong_leaf_from_root = make_cert(
            'service.private-marker.test',
            same_dn_wrong_root,
            is_ca=False,
            san=[x509.DNSName('service.private-marker.test')],
        )
        forged_leaf = make_cert(
            'service.private-marker.test',
            self.root_other,
            is_ca=False,
            issuer_override=self.inter_corp[0].subject,
            san=[x509.DNSName('service.private-marker.test')],
        )
        self_leaf = make_cert('self.test', None, is_ca=False, san=[x509.DNSName('self.test')])

        test_chain = self.home / 'diag-chain.pem'
        pl_store = synthetic_store_factory([root_pl0])
        scenarios = [
            (pem(self.leaf_corp) + pem(self.inter_corp), 'wrong.private-marker.test', None, 'hostname_mismatch'),
            (pem(exp_leaf) + pem(self.inter_corp), 's.test', None, 'certificate_expired'),
            (pem(fut_leaf) + pem(self.inter_corp), 's.test', None, 'certificate_not_yet_valid'),
            (pem(leaf_exp_inter) + pem(exp_inter), 's.test', None, 'intermediate_expired'),
            (pem(leaf_no_san) + pem(self.inter_corp), 's.test', None, 'missing_san'),
            (pem(leaf_client_eku) + pem(self.inter_corp), 's.test', None, 'purpose_mismatch'),
            (pem(leaf_is_ca) + pem(self.inter_corp), 's.test', None, 'leaf_is_ca'),
            (pem(leaf_pl) + pem(inter_pl1), 's.test', pl_store, 'path_length_exceeded'),
            (pem(leaf_nc_bad) + pem(nc_inter), 'evil.test', None, 'name_constraints_violation'),
            (pem(crit_leaf) + pem(self.inter_corp), 'crit.test', None, 'unsupported_critical_extension'),
            (pem(wrong_leaf_from_root), 'service.private-marker.test', None, 'signature_mismatch'),
            (pem(forged_leaf) + pem(self.inter_corp), 'service.private-marker.test', None, 'signature_mismatch'),
            (pem(self.leaf_corp), 'service.private-marker.test', None, 'missing_intermediate_or_untrusted_issuer'),
            (pem(self_leaf), 'self.test', None, 'untrusted_issuer'),
            (pem(self.leaf_corp), 'service.private-marker.test', synthetic_store_factory([self.inter_corp]),
             'invalid_ca_chain'),
        ]
        unused_dir = self.home / 'never-created'
        expected_sha = sha256_bytes(pem(self.root_corp))
        for raw, host, custom_factory, expected in scenarios:
            with self.subTest(expected=expected, host=host):
                test_chain.write_bytes(raw)
                status, report = self.run_cli(
                    '--chain', str(test_chain),
                    '--host', host,
                    '--system-roots',
                    '--confirm-sha256', expected_sha,
                    '--bundle-dir', str(unused_dir),
                    factory=custom_factory,
                )
                self.assertEqual((status, report['ok'], report['code']), (1, False, expected))
                self.assertIs(report['interception_proven'], False)
                self.assertIs(report['corporate_ca_proven'], False)
                self.assertFalse(unused_dir.exists())

        # Mixed [wrong_key_same_dn, real_key_same_dn] matches the real root cleanly.
        direct_leaf = make_cert('service.private-marker.test', self.root_corp, is_ca=False,
                                san=[x509.DNSName('service.private-marker.test')])
        test_chain.write_bytes(pem(direct_leaf))
        status, matched = self.run_cli(
            '--chain', str(test_chain),
            '--host', 'service.private-marker.test',
            '--system-roots',
            factory=synthetic_store_factory([same_dn_wrong_root, self.root_corp]),
        )
        self.assertEqual((status, matched['ok'], matched['ca_sha256']), (0, True, expected_sha))

        # Expired root in store: unrelated expired root does not shadow untrusted_issuer;
        # matching expired root reports ca_outside_validity; mixed [expired, valid] selects valid.
        exp_root = make_cert('Expired Root', start=-5, end=-1, limit=1)
        leaf_exp_root = make_cert('exp.test', exp_root, is_ca=False, san=[x509.DNSName('exp.test')])
        test_chain.write_bytes(pem(self_leaf))
        status, unrelated_exp = self.run_cli(
            '--chain', str(test_chain), '--host', 'self.test', '--system-roots',
            factory=synthetic_store_factory([exp_root, self.root_other]),
        )
        self.assertEqual((status, unrelated_exp['code']), (1, 'untrusted_issuer'))

        test_chain.write_bytes(pem(leaf_exp_root))
        status, matching_exp = self.run_cli(
            '--chain', str(test_chain), '--host', 'exp.test', '--system-roots',
            factory=synthetic_store_factory([exp_root]),
        )
        self.assertEqual((status, matching_exp['code']), (1, 'ca_outside_validity'))

        status, mixed_valid = self.run_cli(
            '--chain', str(self.chain_path), '--host', 'service.private-marker.test', '--system-roots',
            factory=synthetic_store_factory([exp_root, self.root_corp]),
        )
        self.assertEqual((status, mixed_valid['ok'], mixed_valid['ca_sha256']), (0, True, expected_sha))

    def test_ambiguity_unsupported_algorithm_empty_store_and_bad_inputs(self):
        root_a = make_cert('Cross Root A', limit=1)
        root_b = make_cert('Cross Root B', limit=1)
        cross_key = ec.generate_private_key(ec.SECP256R1())
        now = datetime.now(timezone.utc)
        cross_subj = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'Cross Inter')])

        def build_cross_inter(issuer_pair):
            return (
                x509.CertificateBuilder()
                .subject_name(cross_subj)
                .issuer_name(issuer_pair[0].subject)
                .serial_number(x509.random_serial_number())
                .public_key(cross_key.public_key())
                .not_valid_before(now - timedelta(days=1))
                .not_valid_after(now + timedelta(days=2))
                .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                .add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False),
                               critical=True)
                .add_extension(x509.SubjectKeyIdentifier.from_public_key(cross_key.public_key()), critical=False)
                .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_pair[1].public_key()),
                               critical=False)
                .sign(issuer_pair[1], hashes.SHA256())
            ), cross_key

        inter_a = build_cross_inter(root_a)
        inter_b = build_cross_inter(root_b)
        cross_leaf = make_cert('cross.test', inter_a, is_ca=False, san=[x509.DNSName('cross.test')])
        cross_chain = self.home / 'cross-chain.pem'
        cross_chain.write_bytes(pem(cross_leaf) + pem(inter_a) + pem(inter_b))
        ambig_bundle = self.home / 'ambig-bundle'
        status, ambig_report = self.run_cli(
            '--chain', str(cross_chain),
            '--host', 'cross.test',
            '--system-roots',
            '--confirm-sha256', sha256_bytes(pem(root_a)),
            '--bundle-dir', str(ambig_bundle),
            factory=synthetic_store_factory([root_a, root_b]),
        )
        self.assertEqual((status, ambig_report['ok'], ambig_report['code']), (1, False, 'ambiguous_ca_match'))
        self.assertEqual(ambig_report['matched_count'], 2)
        self.assertEqual(ambig_report['chain_provenance'], 'ambiguous_system_root_match')
        self.assertFalse(ambig_bundle.exists())

        ed_root = make_cert('PrivateMarker Corp Root', key_type='ed25519', limit=1)
        status, ed_report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--system-roots',
            factory=synthetic_store_factory([self.root_corp, ed_root]),
        )
        self.assertEqual((status, ed_report), (1, {'ok': False, 'code': 'unsupported_verification'}))

        with patch.object(x509, 'verification', None):
            status, no_api = self.run_cli(
                '--chain', str(self.chain_path),
                '--host', 'service.private-marker.test',
                '--system-roots',
            )
            self.assertEqual((status, no_api), (1, {'ok': False, 'code': 'unsupported_verification'}))

        self.assertEqual(
            self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                         '--system-roots', factory=lambda: _RawCertStore([])),
            (1, {'ok': False, 'code': 'system_roots_empty'}),
        )

        def broken_factory():
            raise ssl.SSLError('store failure')

        self.assertEqual(
            self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                         '--system-roots', factory=broken_factory),
            (1, {'ok': False, 'code': 'system_roots_unavailable'}),
        )

        with patch.object(roots, 'MAX_SYSTEM_ROOTS', 1):
            self.assertEqual(
                self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                             '--system-roots'),
                (1, {'ok': False, 'code': 'too_many_system_roots'}),
            )

        secret_chain = self.home / 'secret-chain.pem'
        secret_chain.write_bytes(pem(self.leaf_corp) + private_key(self.leaf_corp))
        self.assertEqual(
            self.run_cli('--chain', str(secret_chain), '--host', 'service.private-marker.test', '--system-roots'),
            (1, {'ok': False, 'code': 'private_key_forbidden'}),
        )
        self.assertEqual(
            self.run_cli('--chain', str(self.chain_path), '--host', 'https://bad.test', '--system-roots'),
            (1, {'ok': False, 'code': 'invalid_host'}),
        )

    @unittest.skipIf(sys.platform == 'win32', 'SSL_CERT_FILE does not isolate the Windows root store')
    def test_cli_subprocess_with_synthetic_ssl_cert_file_and_mutual_exclusion(self):
        parser = chain._parser()
        options = {opt for action in parser._actions for opt in action.option_strings}
        self.assertEqual(
            options,
            {'-h', '--help', '--chain', '--host', '--ca', '--system-roots', '--confirm-sha256', '--bundle-dir'},
        )
        self.assertFalse(parser.allow_abbrev)

        synthetic_roots_pem = self.home / 'synthetic-roots.pem'
        synthetic_roots_pem.write_bytes(pem(self.root_other) + pem(self.root_corp))
        empty_cert_dir = self.home / 'empty-certs'
        empty_cert_dir.mkdir()

        env = {key: value for key, value in os.environ.items() if not key.startswith('PROXY_WORKBENCH_')}
        env['SSL_CERT_FILE'] = str(synthetic_roots_pem)
        env['SSL_CERT_DIR'] = str(empty_cert_dir)
        keylog = self.home / 'unused-keylog'
        env['SSLKEYLOGFILE'] = str(keylog)

        proc_ok = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain',
             '--chain', str(self.chain_path), '--host', 'service.private-marker.test', '--system-roots'],
            env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(proc_ok.returncode, 0)
        self.assertFalse(keylog.exists())
        self.assertEqual(proc_ok.stderr, '')
        self.assertNotIn('private-marker', proc_ok.stdout)
        self.assertNotIn('BEGIN CERTIFICATE', proc_ok.stdout)
        discovered = json.loads(proc_ok.stdout)
        self.assertEqual(discovered['code'], 'matched')
        self.assertEqual(discovered['system_root_count'], 2)
        self.assertEqual(discovered['ca_sha256'], sha256_bytes(pem(self.root_corp)))

        sub_bundle = self.home / 'sub-bundle'
        proc_bundle = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain',
             '--chain', str(self.chain_path), '--host', 'service.private-marker.test',
             '--system-roots', '--confirm-sha256', discovered['ca_sha256'],
             '--bundle-dir', str(sub_bundle)],
            env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(proc_bundle.returncode, 0)
        self.assertEqual(json.loads(proc_bundle.stdout)['code'], 'bundle_created')
        self.assertEqual(sha256_bytes((sub_bundle / 'company-ca.pem').read_bytes()), discovered['ca_sha256'])

        for bad_args in (
            ['--chain', str(self.chain_path), '--host', 'service.private-marker.test',
             '--ca', str(self.ca_corp_path), '--system-roots'],
            ['--chain', str(self.chain_path), '--host', 'service.private-marker.test'],
            ['--chain', str(self.chain_path), '--host', 'service.private-marker.test',
             '--system-roots', '--unknown-flag=secret-private-marker-value'],
        ):
            proc_bad = subprocess.run(
                [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain', *bad_args],
                env=env, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(proc_bad.returncode, 2)
            self.assertNotIn('secret-private-marker-value', proc_bad.stdout + proc_bad.stderr)

        proc_help = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain', '--help'],
            env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(proc_help.returncode, 0)
        for flag in ('--system-roots', '--confirm-sha256', '--bundle-dir'):
            self.assertIn(flag, proc_help.stdout)


if __name__ == '__main__':
    unittest.main()
