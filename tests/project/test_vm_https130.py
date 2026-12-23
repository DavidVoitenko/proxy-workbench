"""HTTPS guest image inputs and serial evidence. No TLS services on the host."""
from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import NONCE, PREFIX, SCRIPT, capture, console

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare, render


HTTPS = (
    b'arch aarch64', b'kernel 7.3.9-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'experiment tun_https_check', b'baseline_routes captured', b'baseline_dns captured',
    b'baseline_fds 4', b'baseline_listeners none', b'baseline_procs clean', b'baseline_direct unreachable',
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 48', b'tx_start 48', b'rx_a 322', b'tx_a 423', b'marker_before matched',
    b'if_after_before 107', b'pid_after_before 43702', b'controller_before verified',
    b'rx_auth_deny_start 322', b'tx_auth_deny_start 423', b'rx_auth_deny_end 486', b'tx_auth_deny_end 746',
    b'certificate_alert fatal', b'rejected_payload 0',
    b'if_after_foreign 107', b'pid_after_foreign 43702', b'controller_foreign verified',
    b'rx_provider 486', b'tx_provider 746', b'rx_b 760', b'tx_b 1121', b'marker_restore matched',
    b'if_after_restore 107', b'pid_after_restore 43702', b'controller_restore verified',
    b'core_exit clean', b'tun_removed 1', b'procs_after clean', b'listeners_after none',
    b'routes_restored 1', b'dns_restored 1', b'fds_after 4', b'direct_after unreachable',
    b'cleanup 1', b'done 1',
)


class HttpsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    @unittest.skipUnless(importlib.util.find_spec('cryptography'), 'optional TLS fixture dependency')
    def test_only_the_trusted_signature_validates_for_same_loopback_identity(self):
        from cryptography import x509
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        from vm_lab import https_fixture

        config = render.render_lab('a' * 32, 'b' * 32)['config.json']
        files = https_fixture.documents(config, 'b' * 32)
        provider, = json.loads(files['provider-https.json'])['proxies']
        self.assertIs(provider['tls'], True)
        self.assertIs(provider['skip-cert-verify'], False)
        self.assertEqual((provider['server'], provider['port']), ('127.0.0.1', 19890))
        self.assertEqual(json.loads(files['config.json'])['certificate']['custom-certifactes'],
                         [files['test-ca.pem'].decode()])
        self.assertEqual([k for k, v in files.items() if b'PRIVATE KEY' in v], ['leaf.key'])
        leaf = load_pem_private_key(files['leaf.key'], password=None)
        ca, valid, foreign = [x509.load_pem_x509_certificate(files[name + '.pem'])
                              for name in ('test-ca', 'valid', 'foreign')]
        self.assertEqual(valid.subject, foreign.subject)
        self.assertNotEqual(valid.issuer, foreign.issuer)
        for cert in (valid, foreign):
            self.assertEqual(cert.public_key().public_numbers(), leaf.public_key().public_numbers())
            names = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            self.assertEqual([str(ip) for ip in names.get_values_for_type(x509.IPAddress)], ['127.0.0.1'])
        ca.public_key().verify(valid.signature, valid.tbs_certificate_bytes, ec.ECDSA(valid.signature_hash_algorithm))
        with self.assertRaises(InvalidSignature):
            ca.public_key().verify(foreign.signature, foreign.tbs_certificate_bytes,
                                   ec.ECDSA(foreign.signature_hash_algorithm))

    def test_modes_are_exclusive(self):
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(None, None, None, https_check=Path('fixture.iso'), pool_check=True)
        self.assertFalse(console.verify_console(capture(HTTPS), NONCE, pool_check=True,
                                                https_check=True)['experiment_complete'])

    def test_cli_and_redaction(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'serial'
        for status, raw in (
            (0, capture(HTTPS, b'\r\n')),
            (1, capture(HTTPS).replace(b'if_after_foreign 107', b'if_after_foreign 108')),
            (1, capture(HTTPS).replace(b'pid_after_restore 43702', b'pid_after_restore 10')),
            (2, capture(HTTPS) + PREFIX + b'fail PRIVATE\n'),
        ):
            path.write_bytes(raw)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(console.main(['--https-check', '--nonce', NONCE, str(path)]), status)
            report = json.loads(output.getvalue())
            self.assertIs(report['https_check_verified'], status == 0)
            for marker in ('PRIVATE', '43702', NONCE, 'PWBTEST', '127.0.0.1', 'exit-'):
                self.assertNotIn(marker, output.getvalue())
            if status == 0:
                self.assertEqual(report['markers_delivered'], 2)
                self.assertEqual(report['rejected_payload_bytes'], 0)
                self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (712, 1073))
                self.assertTrue(report['foreign_issuer_rejected'] and report['cleanup_confirmed'])

    def test_timeout_missing_or_contradictory_evidence_fails(self):
        def reject(raw):
            self.assertFalse(console.verify_console(raw, NONCE, https_check=True)['experiment_complete'])

        raw = capture(HTTPS)
        reject(capture())
        reject(raw.replace(NONCE.encode(), b'0' * 32, 1))
        self.assertFalse(console.verify_console(raw, NONCE)['experiment_complete'])
        for index in range(len(HTTPS)):
            reject(capture(HTTPS[:index] + HTTPS[index + 1:]))
            reject(capture(HTTPS[:index + 1] + HTTPS[index:]))
        for old, new in ((b'certificate_alert fatal', b'certificate_alert timeout'),
                         (b'rejected_payload 0', b'rejected_payload 1'), (b'fds_after 4', b'fds_after 5'),
                         (b'tx_auth_deny_end 746', b'tx_auth_deny_end 423'),
                         (b'rx_b 760', b'rx_b 487'), (b'core_exit clean', b'core_exit killed'),
                         (b'marker_restore matched', b'marker_restore absent')):
            reject(raw.replace(old, new))
