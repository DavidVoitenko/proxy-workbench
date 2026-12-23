"""Offline synthetic tests for HTTPS chain diagnosis against corporate CAs."""
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import http.client
from http.server import HTTPServer
import io
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.x509 import verification

from proxy_workbench.network.corporate import ca, chain
from proxy_workbench.base import tls
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import Handler, pem, private_key


def make_cert(
    cn,
    issuer=None,
    *,
    is_ca=True,
    signing=True,
    start=-1,
    end=2,
    limit=None,
    san=None,
    eku='server',
    key_usage=True,
    leaf_cert_sign=False,
    name_constraints=None,
    issuer_override=None,
    critical_oid=None,
    key_type='ec',
):
    if key_type == 'ed25519':
        key = ed25519.Ed25519PrivateKey.generate()
    else:
        key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, cn)])
    if issuer_override is not None:
        issuer_name = issuer_override
        signer = issuer[1]
    elif issuer is not None:
        issuer_name = issuer[0].subject
        signer = issuer[1]
    else:
        issuer_name = subject
        signer = key

    now = datetime.now(timezone.utc)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer_name)
        .serial_number(x509.random_serial_number())
        .public_key(key.public_key())
        .not_valid_before(now + timedelta(days=start))
        .not_valid_after(now + timedelta(days=end))
        .add_extension(x509.BasicConstraints(ca=is_ca, path_length=limit), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()), critical=False)
    )
    if key_usage:
        builder = builder.add_extension(
            x509.KeyUsage(
                digital_signature=not is_ca,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=(is_ca and signing) or leaf_cert_sign,
                crl_sign=is_ca,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
    if name_constraints is not None:
        builder = builder.add_extension(name_constraints, critical=True)
    if eku == 'server':
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
    elif eku == 'client':
        builder = builder.add_extension(
            x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.CLIENT_AUTH]),
            critical=False,
        )
    if san is not None:
        builder = builder.add_extension(x509.SubjectAlternativeName(san), critical=False)
    if critical_oid is not None:
        builder = builder.add_extension(
            x509.UnrecognizedExtension(x509.ObjectIdentifier(critical_oid), b'opaque'),
            critical=True,
        )
    digest = None if isinstance(signer, ed25519.Ed25519PrivateKey) else hashes.SHA256()
    return builder.sign(signer, digest), key


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def cert_sha256(pair):
    return pair[0].fingerprint(hashes.SHA256()).hex()


class CorporateChainTests(unittest.TestCase):
    def setUp(self):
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

        self.ca_other_path = self.home / 'ca-other.pem'
        self.ca_other_path.write_bytes(pem(self.root_other))

        self.ca_corp_path = self.home / 'ca-corp.pem'
        self.ca_corp_path.write_bytes(pem(self.root_corp).replace(b'\n', b'\r\n'))

        self.ca_third_path = self.home / 'ca-third.pem'
        self.ca_third_path.write_bytes(pem(make_cert('PrivateMarker Third Root', limit=1)))

    def run_cli(self, *argv):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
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

    def test_matches_single_ca_and_interoperates_with_bundle_and_loopback_https(self):
        with (
            patch.object(ssl, 'create_default_context', side_effect=AssertionError('unexpected OS trust')),
            patch.object(ca.tls, 'default_context', side_effect=AssertionError('unexpected tls context')),
            patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')),
        ):
            status, report = self.run_cli(
                '--chain', str(self.chain_path),
                '--host', 'service.private-marker.test',
                '--ca', str(self.ca_other_path),
                '--ca', str(self.ca_corp_path),
                '--ca', str(self.ca_third_path),
            )
        self.assertEqual(status, 0)
        preview = ca.preview(self.ca_corp_path)
        self.assertEqual(report['ok'], True)
        self.assertEqual(report['code'], 'matched')
        self.assertEqual(report['trust_scope'], 'supplied_private_ca_only')
        self.assertIs(report['interception_proven'], False)
        self.assertEqual(report['chain_provenance'], 'matches_supplied_ca')
        self.assertEqual(report['ca_index'], 1)
        self.assertEqual(report['ca_sha256'], preview['sha256'])
        self.assertEqual(report['anchor_sha256'], cert_sha256(self.root_corp))
        self.assertEqual(report['leaf_sha256'], cert_sha256(self.leaf_corp))
        self.assertEqual(report['verified_chain_length'], 3)
        self.assertEqual(report['presented_chain_length'], 2)
        self.assertIs(report['corporate_ca_compatible'], True)
        self.assertIs(report['used_ca_intermediates'], False)

        # Compatibility with corporate_bundle and real loopback HTTPS verification.
        bundle_dir = self.home / 'bundle'
        bundle_report = ca.create_bundle(self.ca_corp_path, report['ca_sha256'], bundle_dir)
        self.assertEqual(bundle_report['ca_sha256'], report['ca_bundle_sha256'])

        status_bundle, report_bundle = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', '127.0.0.1',
            '--ca', str(bundle_dir / 'company-ca.pem'),
        )
        self.assertEqual(status_bundle, 0)
        self.assertEqual(report_bundle['ca_sha256'], report['ca_bundle_sha256'])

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

        client_ctx = ca.build_context(self.ca_corp_path, report['ca_sha256'])
        with closing(http.client.HTTPSConnection('127.0.0.1', server.server_port, context=client_ctx, timeout=3)) as conn:
            conn.request('GET', '/')
            self.assertEqual(conn.getresponse().read(), b'local-fixture')
        with self.assertRaises(ssl.SSLCertVerificationError):
            with closing(http.client.HTTPSConnection('127.0.0.1', server.server_port, context=tls.default_context(),
                                                     timeout=3)) as conn:
                conn.request('GET', '/')

    def test_ca_bundle_with_intermediate_vs_missing_intermediate_and_partial_chain(self):
        leaf_only = self.home / 'leaf-only.pem'
        leaf_only.write_bytes(pem(self.leaf_corp))
        ca_with_inter = self.home / 'ca-full.pem'
        ca_with_inter.write_bytes(pem(self.inter_corp) + pem(self.root_corp))
        ca_inter_only = self.home / 'ca-inter-only.pem'
        ca_inter_only.write_bytes(pem(self.inter_corp))

        # Missing intermediate when CA PEM only has root.
        status, miss = self.run_cli('--chain', str(leaf_only), '--host', 'service.private-marker.test',
                                    '--ca', str(self.ca_corp_path))
        self.assertEqual((status, miss['ok'], miss['code']), (1, False, 'missing_intermediate_or_untrusted_issuer'))

        # Succeeds when CA PEM includes both intermediate and root.
        status, full = self.run_cli('--chain', str(leaf_only), '--host', 'service.private-marker.test',
                                    '--ca', str(ca_with_inter))
        self.assertEqual((status, full['ok'], full['code']), (0, True, 'matched'))
        self.assertIs(full['used_ca_intermediates'], True)

        # Intermediate-only CA PEM is rejected by corporate_ca policy (no partial-chain promotion).
        status, partial = self.run_cli('--chain', str(leaf_only), '--host', 'service.private-marker.test',
                                       '--ca', str(ca_inter_only))
        self.assertEqual((status, partial['ok'], partial['code']), (1, False, 'invalid_ca_chain'))
        self.assertIs(partial['candidates'][0]['corporate_ca_compatible'], False)

        # Server sending root too in --chain still verifies cleanly against matching root CA.
        chain_with_root = self.home / 'chain-with-root.pem'
        chain_with_root.write_bytes(pem(self.leaf_corp) + pem(self.inter_corp) + pem(self.root_corp))
        status, with_root = self.run_cli('--chain', str(chain_with_root), '--host', 'service.private-marker.test',
                                         '--ca', str(self.ca_corp_path))
        self.assertEqual((status, with_root['ok'], with_root['code']), (0, True, 'matched'))

    def test_wrong_key_with_identical_dn_representation(self):
        same_dn_wrong_root = make_cert('PrivateMarker Corp Root', limit=1)
        ca_wrong_key = self.home / 'ca-wrong-key.pem'
        ca_wrong_key.write_bytes(pem(same_dn_wrong_root))

        # Leaf signed directly by wrong root key with exact same DN as self.root_corp.
        wrong_leaf_from_root = make_cert(
            'service.private-marker.test',
            same_dn_wrong_root,
            is_ca=False,
            san=[x509.DNSName('service.private-marker.test')],
        )
        chain_wrong_root = self.home / 'chain-wrong-root.pem'
        chain_wrong_root.write_bytes(pem(wrong_leaf_from_root))

        status, wrong_only = self.run_cli(
            '--chain', str(chain_wrong_root),
            '--host', 'service.private-marker.test',
            '--ca', str(self.ca_corp_path),
        )
        self.assertEqual((status, wrong_only['ok'], wrong_only['code']), (1, False, 'signature_mismatch'))

        # Presented chain uses real root, list has [wrong_key_same_dn, real_key_same_dn].
        direct_leaf = make_cert(
            'service.private-marker.test',
            self.root_corp,
            is_ca=False,
            san=[x509.DNSName('service.private-marker.test')],
        )
        direct_chain = self.home / 'direct-chain.pem'
        direct_chain.write_bytes(pem(direct_leaf))
        status, matched = self.run_cli(
            '--chain', str(direct_chain),
            '--host', 'service.private-marker.test',
            '--ca', str(ca_wrong_key),
            '--ca', str(self.ca_corp_path),
        )
        self.assertEqual((status, matched['ok'], matched['code']), (0, True, 'matched'))
        self.assertEqual(matched['ca_index'], 1)
        self.assertEqual(matched['ca_sha256'], sha256_bytes(self.ca_corp_path.read_bytes()))
        self.assertEqual(matched['anchor_sha256'], cert_sha256(self.root_corp))
        self.assertNotEqual(matched['ca_sha256'], sha256_bytes(ca_wrong_key.read_bytes()))

        # Forged leaf claiming intermediate's DN signed by an unrelated key.
        forged_leaf = make_cert(
            'service.private-marker.test',
            self.root_other,
            is_ca=False,
            issuer_override=self.inter_corp[0].subject,
            san=[x509.DNSName('service.private-marker.test')],
        )
        forged_chain = self.home / 'forged-chain.pem'
        forged_chain.write_bytes(pem(forged_leaf) + pem(self.inter_corp))
        status, forged = self.run_cli(
            '--chain', str(forged_chain),
            '--host', 'service.private-marker.test',
            '--ca', str(self.ca_corp_path),
        )
        self.assertEqual((status, forged['ok'], forged['code']), (1, False, 'signature_mismatch'))

    def test_diagnostic_reasons_for_dates_names_purpose_and_constraints(self):
        exp_leaf = make_cert('s.test', self.inter_corp, is_ca=False, start=-5, end=-1, san=[x509.DNSName('s.test')])
        fut_leaf = make_cert('s.test', self.inter_corp, is_ca=False, start=2, end=5, san=[x509.DNSName('s.test')])
        exp_inter = make_cert('Exp Inter', self.root_corp, start=-5, end=-1, limit=0)
        fut_inter = make_cert('Fut Inter', self.root_corp, start=2, end=5, limit=0)
        leaf_exp_inter = make_cert('s.test', exp_inter, is_ca=False, san=[x509.DNSName('s.test')])
        leaf_fut_inter = make_cert('s.test', fut_inter, is_ca=False, san=[x509.DNSName('s.test')])
        leaf_no_san = make_cert('s.test', self.inter_corp, is_ca=False, san=None)
        leaf_client_eku = make_cert('s.test', self.inter_corp, is_ca=False, eku='client', san=[x509.DNSName('s.test')])
        leaf_cert_sign = make_cert('s.test', self.inter_corp, is_ca=False, leaf_cert_sign=True,
                                   san=[x509.DNSName('s.test')])
        leaf_is_ca = make_cert('s.test', self.inter_corp, is_ca=True, san=[x509.DNSName('s.test')])
        inter_not_ca = make_cert('NotCA Inter', self.root_corp, is_ca=False, san=[x509.DNSName('i.test')])
        leaf_from_not_ca = make_cert('s.test', inter_not_ca, is_ca=False, san=[x509.DNSName('s.test')])
        inter_no_kcs = make_cert('NoKCS Inter', self.root_corp, signing=False, limit=0)
        leaf_from_no_kcs = make_cert('s.test', inter_no_kcs, is_ca=False, san=[x509.DNSName('s.test')])
        inter_client_eku = make_cert('Client Inter', self.root_corp, eku='client', limit=0)
        leaf_from_client_inter = make_cert('s.test', inter_client_eku, is_ca=False, san=[x509.DNSName('s.test')])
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
        leaf_nc_ok = make_cert('app.corp.test', nc_inter, is_ca=False, san=[x509.DNSName('app.corp.test')])
        leaf_nc_bad = make_cert('evil.test', nc_inter, is_ca=False, san=[x509.DNSName('evil.test')])

        ca_pl0 = self.home / 'ca-pl0.pem'
        ca_pl0.write_bytes(pem(root_pl0))
        test_chain = self.home / 'diag-chain.pem'

        scenarios = [
            (pem(self.leaf_corp) + pem(self.inter_corp), 'wrong.private-marker.test', self.ca_corp_path, 'hostname_mismatch'),
            (pem(self.leaf_corp) + pem(self.inter_corp), '127.0.0.2', self.ca_corp_path, 'hostname_mismatch'),
            (pem(exp_leaf) + pem(self.inter_corp), 's.test', self.ca_corp_path, 'certificate_expired'),
            (pem(fut_leaf) + pem(self.inter_corp), 's.test', self.ca_corp_path, 'certificate_not_yet_valid'),
            (pem(leaf_exp_inter) + pem(exp_inter), 's.test', self.ca_corp_path, 'intermediate_expired'),
            (pem(leaf_fut_inter) + pem(fut_inter), 's.test', self.ca_corp_path, 'intermediate_not_yet_valid'),
            (pem(leaf_no_san) + pem(self.inter_corp), 's.test', self.ca_corp_path, 'missing_san'),
            (pem(leaf_client_eku) + pem(self.inter_corp), 's.test', self.ca_corp_path, 'purpose_mismatch'),
            (pem(leaf_cert_sign) + pem(self.inter_corp), 's.test', self.ca_corp_path, 'purpose_mismatch'),
            (pem(leaf_from_client_inter) + pem(inter_client_eku), 's.test', self.ca_corp_path, 'purpose_mismatch'),
            (pem(leaf_is_ca) + pem(self.inter_corp), 's.test', self.ca_corp_path, 'leaf_is_ca'),
            (pem(leaf_from_not_ca) + pem(inter_not_ca), 's.test', self.ca_corp_path, 'intermediate_not_ca'),
            (pem(leaf_from_no_kcs) + pem(inter_no_kcs), 's.test', self.ca_corp_path, 'intermediate_signing_not_allowed'),
            (pem(leaf_pl) + pem(inter_pl1), 's.test', ca_pl0, 'path_length_exceeded'),
            (pem(leaf_nc_bad) + pem(nc_inter), 'evil.test', self.ca_corp_path, 'name_constraints_violation'),
            (pem(self.leaf_corp) + pem(self.inter_corp), 'service.private-marker.test', self.ca_other_path,
             'missing_intermediate_or_untrusted_issuer'),
            (pem(self.leaf_corp) + pem(self.inter_corp) + pem(self.root_corp), 'service.private-marker.test',
             self.ca_other_path, 'untrusted_issuer'),
        ]
        for raw, host, ca_path, expected in scenarios:
            with self.subTest(expected=expected, host=host):
                test_chain.write_bytes(raw)
                status, report = self.run_cli('--chain', str(test_chain), '--host', host, '--ca', str(ca_path))
                self.assertEqual((status, report['ok'], report['code']), (1, False, expected))
                self.assertIs(report['interception_proven'], False)
                self.assertEqual(report['chain_provenance'], 'unverified_against_supplied_ca')

        # Permitted NameConstraints, wildcard, case-insensitive DNS, and IPv6 pass.
        test_chain.write_bytes(pem(leaf_nc_ok) + pem(nc_inter))
        self.assertEqual(self.run_cli('--chain', str(test_chain), '--host', 'APP.CORP.TEST',
                                      '--ca', str(self.ca_corp_path))[0], 0)

        wild_leaf = make_cert('*.wild.test', self.inter_corp, is_ca=False, san=[x509.DNSName('*.wild.test')])
        test_chain.write_bytes(pem(wild_leaf) + pem(self.inter_corp))
        self.assertEqual(self.run_cli('--chain', str(test_chain), '--host', 'a.wild.test',
                                      '--ca', str(self.ca_corp_path))[0], 0)
        self.assertEqual(self.run_cli('--chain', str(test_chain), '--host', 'a.b.wild.test',
                                      '--ca', str(self.ca_corp_path))[1]['code'], 'hostname_mismatch')

        v6_leaf = make_cert('::1', self.inter_corp, is_ca=False, san=[x509.IPAddress(ipaddress.ip_address('::1'))])
        test_chain.write_bytes(pem(v6_leaf) + pem(self.inter_corp))
        self.assertEqual(self.run_cli('--chain', str(test_chain), '--host', '::1',
                                      '--ca', str(self.ca_corp_path))[0], 0)

        # Self-signed leaf against unrelated CA reports untrusted_issuer and never claims interception.
        self_leaf = make_cert('self.test', None, is_ca=False, san=[x509.DNSName('self.test')])
        test_chain.write_bytes(pem(self_leaf))
        status, self_report = self.run_cli('--chain', str(test_chain), '--host', 'self.test',
                                           '--ca', str(self.ca_corp_path))
        self.assertEqual((status, self_report['code']), (1, 'untrusted_issuer'))
        self.assertIs(self_report['interception_proven'], False)

    def test_expired_ca_and_non_ca_candidate_diagnostics(self):
        exp_ca = self.home / 'ca-expired.pem'
        exp_ca.write_bytes(pem(make_cert('Expired Root', start=-5, end=-1, limit=1)))
        non_ca = self.home / 'non-ca.pem'
        non_ca.write_bytes(pem(self.leaf_corp))
        no_kcs_ca = self.home / 'ca-no-kcs.pem'
        no_kcs_ca.write_bytes(pem(make_cert('NoKCS Root', signing=False, limit=1)))

        for ca_path, expected in ((exp_ca, 'ca_outside_validity'),
                                  (non_ca, 'ca_required'),
                                  (no_kcs_ca, 'ca_signing_not_allowed')):
            status, report = self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                                          '--ca', str(ca_path))
            self.assertEqual((status, report['ok'], report['code']), (1, False, expected))
            self.assertIs(report['candidates'][0]['corporate_ca_compatible'], False)

        # Mixed list: expired old CA + valid matching CA -> selects the valid matching CA.
        status, report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--ca', str(exp_ca),
            '--ca', str(self.ca_corp_path),
        )
        self.assertEqual((status, report['ok'], report['ca_index']), (0, True, 1))

    def test_ambiguous_match_and_unsupported_verification_fail_closed(self):
        # Duplicate matching CA across two --ca flags.
        ca_dup = self.home / 'ca-dup.pem'
        ca_dup.write_bytes(pem(self.root_corp))
        status, dup_report = self.run_cli(
            '--chain', str(self.chain_path),
            '--host', 'service.private-marker.test',
            '--ca', str(self.ca_corp_path),
            '--ca', str(ca_dup),
        )
        self.assertEqual((status, dup_report['ok'], dup_report['code']), (1, False, 'ambiguous_ca_match'))
        self.assertEqual(dup_report['chain_provenance'], 'ambiguous_supplied_ca_match')

        # Cross-signed intermediate in one CA PEM with two distinct roots.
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
        ca_both = self.home / 'ca-both.pem'
        ca_both.write_bytes(pem(root_a) + pem(root_b))
        status, cross_report = self.run_cli('--chain', str(cross_chain), '--host', 'cross.test',
                                            '--ca', str(ca_both))
        self.assertEqual((status, cross_report['ok'], cross_report['code']), (1, False, 'ambiguous_ca_match'))

        # Unsupported critical extension on leaf.
        crit_leaf = make_cert('crit.test', self.inter_corp, is_ca=False, san=[x509.DNSName('crit.test')],
                              critical_oid='1.2.3.4.5.6.7')
        crit_chain = self.home / 'crit-chain.pem'
        crit_chain.write_bytes(pem(crit_leaf) + pem(self.inter_corp))
        status, crit_report = self.run_cli('--chain', str(crit_chain), '--host', 'crit.test',
                                           '--ca', str(self.ca_corp_path))
        self.assertEqual((status, crit_report['ok'], crit_report['code']), (1, False, 'unsupported_critical_extension'))

        # Unsupported Ed25519 key algorithm fails closed both on its own chain and when paired with a matching CA.
        ed_root = make_cert('PrivateMarker Corp Root', key_type='ed25519', limit=1)
        ed_leaf = make_cert('service.private-marker.test', ed_root, is_ca=False, key_type='ed25519',
                            san=[x509.DNSName('service.private-marker.test')])
        ca_ed = self.home / 'ca-ed.pem'
        ca_ed.write_bytes(pem(ed_root))
        ed_chain = self.home / 'ed-chain.pem'
        ed_chain.write_bytes(pem(ed_leaf))
        for chain_arg, ca_args in (
            (ed_chain, [ca_ed]),
            (self.chain_path, [self.ca_corp_path, ca_ed]),
        ):
            status, ed_report = self.run_cli(
                '--chain', str(chain_arg),
                '--host', 'service.private-marker.test',
                *[item for path in ca_args for item in ('--ca', str(path))],
            )
            self.assertEqual((status, ed_report['ok'], ed_report['code']), (1, False, 'unsupported_verification'))

        with patch.object(x509, 'verification', None):
            status, no_api = self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                                          '--ca', str(self.ca_corp_path))
            self.assertEqual((status, no_api['ok'], no_api['code']), (1, False, 'unsupported_verification'))

    def test_rejects_secrets_extra_data_untrusted_paths_and_bad_inputs(self):
        secret_chain = self.home / 'secret-chain.pem'
        secret_chain.write_bytes(pem(self.leaf_corp) + private_key(self.leaf_corp))
        self.assertEqual(self.run_cli('--chain', str(secret_chain), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'private_key_forbidden'}))

        # A private key in a second CA file must abort fail-closed even if the first CA matches.
        secret_ca = self.home / 'secret-ca.pem'
        secret_ca.write_bytes(pem(self.root_other) + private_key(self.root_other))
        self.assertEqual(self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path), '--ca', str(secret_ca)),
                         (1, {'ok': False, 'code': 'private_key_forbidden'}))

        garbage = self.home / 'garbage.pem'
        garbage.write_bytes(b'# PrivateMarker secret=token\n' + pem(self.leaf_corp))
        self.assertEqual(self.run_cli('--chain', str(garbage), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'certificates_only'}))

        dup_certs = self.home / 'dup-certs.pem'
        dup_certs.write_bytes(pem(self.leaf_corp) + pem(self.leaf_corp))
        self.assertEqual(self.run_cli('--chain', str(dup_certs), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'duplicate_certificate'}))

        ambig_ca = self.home / 'ambig-ca.pem'
        ambig_ca.write_bytes(pem(self.root_corp) + pem(make_cert('PrivateMarker Corp Root', limit=1)))
        self.assertEqual(self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                                      '--ca', str(ambig_ca)),
                         (1, {'ok': False, 'code': 'ambiguous_issuer'}))

        bad_der = self.home / 'bad-der.pem'
        bad_der.write_bytes(b'-----BEGIN CERTIFICATE-----\nbm90LWRlcg==\n-----END CERTIFICATE-----')
        self.assertEqual(self.run_cli('--chain', str(bad_der), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'invalid_certificate'}))

        oversized = self.home / 'oversized.pem'
        oversized.write_bytes(b'x' * (chain.MAX_PEM_BYTES + 1))
        self.assertEqual(self.run_cli('--chain', str(oversized), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'pem_too_large'}))

        too_many = self.home / 'too-many.pem'
        too_many.write_bytes(pem(self.leaf_corp) * (chain.MAX_CERTIFICATES + 1))
        self.assertEqual(self.run_cli('--chain', str(too_many), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'too_many_certificates'}))

        too_many_ca_args = []
        for _ in range(chain.MAX_CA_FILES + 1):
            too_many_ca_args.extend(['--ca', str(self.ca_corp_path)])
        self.assertEqual(self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                                      *too_many_ca_args),
                         (1, {'ok': False, 'code': 'too_many_ca_files'}))

        for bad_host in ('', 'https://service.test', 'service.test:8443', '[127.0.0.1]', 'service.test.', '*.test'):
            self.assertEqual(self.run_cli('--chain', str(self.chain_path), '--host', bad_host,
                                          '--ca', str(self.ca_corp_path)),
                             (1, {'ok': False, 'code': 'invalid_host'}))

        empty = self.home / 'empty.pem'
        empty.write_bytes(b'')
        for bad_path, expected in (('relative.pem', 'local_pem_required'),
                                   (str(self.home), 'local_pem_required'),
                                   (str(empty), 'local_pem_required'),
                                   (str(self.home / 'missing.pem'), 'pem_unavailable')):
            self.assertEqual(self.run_cli('--chain', bad_path, '--host', 'service.private-marker.test',
                                          '--ca', str(self.ca_corp_path)),
                             (1, {'ok': False, 'code': expected}))

        with patch.object(Path, 'lstat', side_effect=AssertionError('unexpected filesystem access')):
            self.assertEqual(self.run_cli('--chain', '//example.invalid/share/a.pem',
                                          '--host', 'service.private-marker.test', '--ca', str(self.ca_corp_path)),
                             (1, {'ok': False, 'code': 'local_pem_required'}))

        # Symlink file and symlinked parent directory are both refused.
        link_file = self.home / 'link.pem'
        real_dir = self.home / 'real-dir'
        real_dir.mkdir()
        link_dir = self.home / 'link-dir'
        try:
            link_file.symlink_to(self.chain_path)
            link_dir.symlink_to(real_dir, target_is_directory=True)
        except OSError:
            self.skipTest('requires symlink support')
        self.assertEqual(self.run_cli('--chain', str(link_file), '--host', 'service.private-marker.test',
                                      '--ca', str(self.ca_corp_path)),
                         (1, {'ok': False, 'code': 'local_pem_required'}))
        inside_real = real_dir / 'ca.pem'
        inside_real.write_bytes(pem(self.root_corp))
        self.assertEqual(self.run_cli('--chain', str(self.chain_path), '--host', 'service.private-marker.test',
                                      '--ca', str(link_dir / 'ca.pem')),
                         (1, {'ok': False, 'code': 'local_pem_required'}))

    def test_ordinary_cli_subprocess_parser_and_redacted_errors(self):
        parser = chain._parser()
        options = {opt for action in parser._actions for opt in action.option_strings}
        self.assertEqual(options, {'-h', '--help', '--chain', '--host', '--ca', '--system-roots',
                                   '--confirm-sha256', '--bundle-dir'})
        self.assertFalse(parser.allow_abbrev)

        before = sorted(p.name for p in self.home.iterdir())
        env = {key: value for key, value in os.environ.items() if not key.startswith('PROXY_WORKBENCH_')}

        ok_proc = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain',
             '--chain', str(self.chain_path), '--host', 'service.private-marker.test',
             '--ca', str(self.ca_other_path), '--ca', str(self.ca_corp_path)],
            env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(ok_proc.returncode, 0)
        self.assertEqual(ok_proc.stderr, '')
        self.assertNotIn('private-marker', ok_proc.stdout)
        self.assertEqual(json.loads(ok_proc.stdout)['code'], 'matched')

        bad_proc = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain',
             '--chain', str(self.chain_path), '--host', 'service.private-marker.test',
             '--ca', str(self.ca_corp_path), '--unknown-flag=secret-private-marker-value'],
            env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(bad_proc.returncode, 2)
        self.assertNotIn('secret-private-marker-value', bad_proc.stdout + bad_proc.stderr)

        help_proc = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-chain', '--help'],
            env=env, capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(help_proc.returncode, 0)
        self.assertIn('--chain', help_proc.stdout)
        self.assertEqual(sorted(p.name for p in self.home.iterdir()), before)


if __name__ == '__main__':
    unittest.main()
