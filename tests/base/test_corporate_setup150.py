"""Public corporate-setup CLI and a per-process client, entirely on loopback."""
import json
import os
import shutil
import ssl
import subprocess
import sys
import threading
import unittest
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes

from proxy_workbench.base.local_network import LocalHTTPServer
from tests.network.corporate import test_corporate_chain_live as live
from tests.base.test_corporate_bundle import FILES
from tests.network.corporate.test_corporate_ca import Handler, pem, private_key
from tests.network.corporate.test_corporate_chain import cert_sha256, make_cert, sha256_bytes

# Preserve the test runner's guard and replace only the external CA source.
# If Python skips this hook, the CLI sees SSL_CERT_FILE and refuses to probe.
_SETUP_HOOK = """
import os, runpy, ssl
_guard_state = runpy.run_path(os.environ['OFFLINE_GUARD'])
def load_test_roots(context, purpose):
    assert purpose == ssl.Purpose.SERVER_AUTH
    context.load_verify_locations(cafile=roots)
ssl.SSLContext.load_default_certs = load_test_roots
roots = os.environ.pop('SSL_CERT_FILE')
"""

_CLIENT = """
import http.client, os, ssl, sys
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
if 'SSL_CERT_FILE' in os.environ:
    context.load_verify_locations(cafile=os.environ['SSL_CERT_FILE'])
client = http.client.HTTPSConnection('127.0.0.1', int(sys.argv[1]), context=context, timeout=5)
try:
    client.request('GET', '/check')
    response = client.getresponse()
    print(response.status, response.read().decode('ascii'))
except ssl.SSLCertVerificationError:
    print('rejected')
    sys.exit(1)
finally:
    client.close()
"""


class _Service(Handler):
    def parse_request(self):
        self.server.requests.append(self.raw_requestline)
        return super().parse_request()


@unittest.skipUnless(hasattr(ssl.SSLSocket, 'get_verified_chain'), 'requires Python 3.13+')
class CorporateSetupTests(unittest.TestCase):
    def start_service(self):
        live.LiveCorporateChainTests.setUp(self)
        self.other = make_cert('PrivateMarker Other')
        self.ca.write_bytes(pem(self.other) + pem(self.root))
        self.pin = sha256_bytes(pem(self.root))
        self.target = self.home / 'task-ca'
        cert, key = self.home / 'service.pem', self.home / 'service.key'
        cert.write_bytes(pem(self.leaf) + pem(self.issuer))
        key.write_bytes(private_key(self.leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        context.num_tickets = 0
        self.server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Service))
        self.server.requests = []
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(self.server.shutdown)

        offline = Path(__file__).resolve().parents[1] / 'fixtures' / 'offline'
        self.env = {name: os.environ[name] for name in (
            'PATH', 'SYSTEMROOT', 'WORKBENCH_TEST_OFFLINE_CASE', 'WORKBENCH_TEST_OFFLINE_LOG'
        ) if name in os.environ}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), PYTHONPATH=str(offline),
                        PYTHONNOUSERSITE='1', TMPDIR=str(self.home), TEMP=str(self.home), TMP=str(self.home))
        self.cli_env = self.env

    def setUp(self):
        self.start_service()
        offline = Path(self.env['PYTHONPATH'])
        hook = self.home / 'setup-hook'
        hook.mkdir()
        (hook / 'sitecustomize.py').write_text(_SETUP_HOOK, encoding='utf-8')
        self.cli_env = dict(self.env, PYTHONPATH=str(hook), OFFLINE_GUARD=str(offline / 'sitecustomize.py'),
                            SSL_CERT_FILE=str(self.ca))

    def cli(self, *args, status=0, code='matched', **env):
        proc = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'corporate-setup',
             '--origin', f'https://127.0.0.1:{self.server.server_port}', '--confirm-owner', '127.0.0.1', *args],
            cwd=Path(__file__).resolve().parents[2], env={**self.cli_env, **env},
            capture_output=True, text=True, timeout=15, check=False,
        )
        self.assertEqual(self.server.requests, [])
        self.assertEqual(proc.returncode, status, (proc.stdout, proc.stderr))
        for marker in ('privatemarker', '127.0.0.1', 'begin certificate', 'private key', str(self.home).lower()):
            self.assertNotIn(marker, (proc.stdout + proc.stderr).lower())
        if status == 2:
            self.assertEqual(proc.stdout, '')
            self.assertIn('usage:', proc.stderr)
            return
        self.assertEqual(proc.stderr, '')
        report = json.loads(proc.stdout)
        self.assertEqual(report['mode'], 'live_system_tls')
        self.assertEqual(report['code'], code)
        self.assertIs(report['ok'], status == 0)
        self.assertFalse(report['external_trust_policies_checked'])
        self.assertFalse(report['interception_proven'])
        self.assertFalse(report['corporate_ca_proven'])
        return report

    def test_preview_export_and_release_client(self):
        preview = self.cli()
        self.assertEqual(preview['system_root_count'], 2)
        self.assertEqual(preview['verified_chain_sha256'], list(map(cert_sha256, (self.leaf, self.issuer, self.root))))
        self.assertEqual(preview['anchor_sha256'], cert_sha256(self.root))
        self.assertEqual(preview['root_pem_sha256'], self.pin)
        self.assertIsNone(preview['leaf_matches_expected'])
        self.assertFalse(preview['confirmed'])
        pins = ['--root-sha256', cert_sha256(self.root), '--confirm-sha256', self.pin,
                '--expected-leaf-sha256', cert_sha256(self.leaf)]
        confirmed = self.cli(*pins)
        self.assertTrue(confirmed['confirmed'])
        self.assertTrue(confirmed['leaf_matches_expected'])
        self.assertFalse(self.target.exists())
        report = self.cli(*pins, '--bundle-dir', str(self.target), code='bundle_created')
        self.assertEqual(report['ca_sha256'], self.pin)
        self.assertEqual(set(report['files']), FILES)
        self.assertEqual({file.name for file in self.target.iterdir()}, FILES)
        self.cli(*pins, '--bundle-dir', str(self.target), status=1, code='bundle_exists')

        bundle = shutil.copytree(self.target, self.home / 'client copy')
        self.assertEqual((bundle / 'company-ca.pem').read_bytes(), pem(self.root))
        settings = dict(line.split('=', 1) for line in (bundle / 'session.env').read_text().splitlines())
        self.assertEqual(settings['SSL_CERT_FILE'], './company-ca.pem')
        for phase in ('before', 'scoped', 'after'):
            with self.subTest(phase=phase):
                env = self.env.copy()
                if phase == 'scoped':
                    env['SSL_CERT_FILE'] = settings['SSL_CERT_FILE']
                proc = subprocess.run([sys.executable, '-B', '-c', _CLIENT, str(self.server.server_port)],
                                      cwd=bundle, env=env, capture_output=True, text=True, timeout=15, check=False)
                self.assertEqual(proc.stderr, '')
                expected = (0, '200 local-fixture') if phase == 'scoped' else (1, 'rejected')
                self.assertEqual((proc.returncode, proc.stdout.strip()), expected)
        self.assertEqual(self.server.requests, [b'GET /check HTTP/1.1\r\n'])

    def test_refusals_never_publish(self):
        target = ['--bundle-dir', str(self.target)]
        root = ['--root-sha256', cert_sha256(self.root)]
        pin = ['--confirm-sha256', self.pin]
        self.cli(*target, *root, status=2)
        self.cli(*target, *pin, status=2)
        self.cli(*target, *root, *pin, status=1, code='system_roots_overridden', SSL_CERT_DIR=str(self.home))
        self.cli(*target, *pin, '--root-sha256', cert_sha256(self.other), status=1, code='root_fingerprint_mismatch')
        self.cli(*target, *root, '--confirm-sha256', sha256_bytes(pem(self.other)), status=1, code='pem_pin_mismatch')
        changed = self.cli(*target, *root, *pin, '--expected-leaf-sha256', cert_sha256(self.issuer),
                           status=1, code='unexpected_leaf')
        self.assertEqual(changed['leaf_sha256'], cert_sha256(self.leaf))
        self.assertFalse(changed['leaf_matches_expected'])
        self.assertFalse(changed['confirmed'])
        self.assertFalse(self.target.exists())

    def test_ambiguous_reissued_root(self):
        # A second valid certificate for the same key can also verify the issuer.
        original, key = self.root
        builder = (x509.CertificateBuilder().subject_name(original.subject).issuer_name(original.subject)
                   .public_key(key.public_key()).serial_number(x509.random_serial_number())
                   .not_valid_before(original.not_valid_before_utc).not_valid_after(original.not_valid_after_utc))
        for ext in original.extensions:
            builder = builder.add_extension(ext.value, ext.critical)
        reissued = builder.sign(key, hashes.SHA256()), key
        self.ca.write_bytes(pem(self.root) + pem(reissued))
        report = self.cli(status=1, code='ambiguous_ca_match')
        self.assertEqual(report['matched_count'], 2)
        self.assertFalse(self.target.exists())
