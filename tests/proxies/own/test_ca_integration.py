"""One controlled TLS service behind a loopback CONNECT fixture, no real proxy or user data."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.base import branding
from proxy_workbench.network.corporate import ca as corporate_ca, check as corporate_check
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history as personal_history
from proxy_workbench.proxies.checks import engine
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


def service_cert(root):
    # Both names match. The HTTPS proxy must still fail with the target-only CA.
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'site.test')]))
            .issuer_name(root[0].subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('site.test'), x509.DNSName('proxy.test')]),
                           critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root[1].public_key()), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))
    return cert.sign(root[1], hashes.SHA256()), key


class QuietHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Target(QuietHandler):
    def do_GET(self):
        self.server.requests.append((self.path, self.headers))
        if self.path == '/redirect':
            self.send_response(302)
            self.send_header('Location', 'https://other.test/forbidden')
        else:
            self.send_response(200)
        self.end_headers()
        self.wfile.write(b'private fixture body')


class Connect(QuietHandler):
    def do_CONNECT(self):
        self.server.tunnels.append((self.path, self.headers))
        self.send_response_only(200)
        self.end_headers()
        # The fixture *is* the controlled HTTPS service. Never dial the requested host.
        try:
            with self.server.tls.wrap_socket(self.connection, server_side=True) as local:
                Target(local, self.client_address, self.server)
        except ssl.SSLError:
            pass  # client rejected the synthetic server certificate


class CorporateCheckTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / 'company.pem'
        root = issue('Temporary operator CA')
        leaf = service_cert(root)
        self.file.write_bytes(pem(root))
        self.pin = hashlib.sha256(self.file.read_bytes()).hexdigest()
        cert, key = self.home / 'site.pem', self.home / 'site.key'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(cert, key)
        # Keep the application policy intact. Override only proxy DNS for the fixture.
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.enterContext(patch.object(personal_history, 'record', side_effect=AssertionError('unexpected history')))
        self.origin = 'https://site.test:8443'
        self.target = self.origin + '/health'
        self.proxy = 'http://proxy.test:8080'

    def serve(self, https=False):
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Connect))
        server.tls = self.tls
        server.requests, server.tunnels = [], []
        if https:
            server.socket = self.tls.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        self.proxy = f'{"https" if https else "http"}://proxy.test:{server.server_port}'
        return server

    def cli(self, **overrides):
        inputs = dict(data=str(self.home), pem=str(self.file), confirm_sha256=self.pin,
                      origin=self.origin, target=self.target, proxy=self.proxy)
        inputs.update(overrides)
        argv = [arg for key, value in inputs.items() for arg in ('--' + key.replace('_', '-'), value)]
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = corporate_check.main(argv)
        report = json.loads(out.getvalue())
        self.assertEqual(err.getvalue(), '')
        self.assertEqual(status, int(not report['ok']))
        for value in (str(self.home), self.pin, 'site.test', 'proxy.test', 'private fixture body', 'private-value'):
            self.assertNotIn(value, out.getvalue())
        return report

    def test_scoped_https_via_connect_and_no_history(self):
        server = self.serve()
        before = {path: path.read_bytes() for path in self.home.iterdir()}
        report = self.cli()
        self.assertEqual(report['code'], 'passed', report)
        self.assertEqual(report['status'], 200)
        self.assertRegex(report['profile_id'], r'^manual-ca-v1:[0-9a-f]{64}$')
        self.assertNotEqual(report['profile_id'], personal_history.profile_id(self.target))
        self.assertEqual(len(server.tunnels), 1)
        self.assertEqual(server.tunnels[0][0], 'site.test:8443')
        self.assertEqual(len(server.requests), 1)
        path, headers = server.requests[0]
        self.assertEqual(path, '/health')
        self.assertEqual(headers['Host'], 'site.test:8443')
        for key, value in branding.merge_headers(branding.DEFAULT_REQUEST_PROFILE).items():
            self.assertEqual(headers[key], value)
        for key in ('Authorization', 'Proxy-Authorization', 'Cookie'):
            self.assertNotIn(key, headers)
            self.assertNotIn(key, server.tunnels[0][1])
        self.assertEqual(before, {path: path.read_bytes() for path in self.home.iterdir()})
        self.assertNotEqual(self.cli(target=self.origin + '/other')['profile_id'], report['profile_id'])
        self.file.write_bytes(self.file.read_bytes() + b'\n')
        new_pin = corporate_ca.preview(self.file)['sha256']
        self.assertNotEqual(self.cli(confirm_sha256=new_pin)['profile_id'], report['profile_id'])

    def test_proxy_never_receives_target_trust(self):
        server = self.serve(https=True)
        report = self.cli()
        self.assertEqual(report['code'], 'proxy_tls_failed')
        self.assertEqual(server.tunnels, [])
        self.assertEqual(server.requests, [])

    def test_wrong_hostname_and_foreign_ca_fail_before_get(self):
        server = self.serve()
        report = self.cli(origin='https://wrong.test', target='https://wrong.test/health')
        self.assertEqual(report['code'], 'target_tls_failed')
        self.file.write_bytes(pem(issue('Unrelated operator CA')))
        report = self.cli(confirm_sha256=corporate_ca.preview(self.file)['sha256'])
        self.assertEqual(report['code'], 'target_tls_failed')
        self.assertEqual(len(server.tunnels), 2)
        self.assertEqual(server.requests, [])

    def test_no_redirect_followed(self):
        server = self.serve()
        report = self.cli(target=self.origin + '/redirect')
        self.assertEqual((report['code'], report['status']), ('redirect_refused', 302))
        self.assertEqual(len(server.tunnels), 1)
        self.assertEqual([path for path, _ in server.requests], ['/redirect'])

    def test_ordinary_transport_keeps_default_verification(self):
        server = self.serve()
        self.assertTrue(self.cli()['ok'])

        async def ordinary():
            config = personal_check.check_config(self.target)
            endpoint = personal.parse_entry(self.proxy).endpoint

            def make_client(proxy, settings):
                return personal_check.private_client(endpoint, '127.0.0.1', None, settings)
            return await engine.request_once(self.proxy, config['targets'][0], config, None, client_factory=make_client)

        self.assertFalse(asyncio.run(ordinary())['ok'])
        self.assertEqual(len(server.tunnels), 2)
        self.assertEqual(len(server.requests), 1)

    def test_origin_consent_and_no_credentials_before_network(self):
        with patch.object(engine, 'request_once', side_effect=AssertionError('unexpected request')):
            for changes, code in (
                    (dict(origin='https://site.test'), 'origin_mismatch'),
                    (dict(origin='https://site.test.evil:8443'), 'origin_mismatch'),
                    (dict(origin=self.origin + '/path'), 'invalid_origin'),
                    (dict(origin='https://*.test:8443'), 'invalid_origin'),
                    (dict(target='http://site.test:8443/health'), 'invalid_target'),
                    (dict(target='https://private-value@site.test:8443/'), 'invalid_target'),
                    (dict(target=self.target + '?token=private-value'), 'invalid_target'),
                    (dict(target=self.target + '#fragment'), 'invalid_target'),
                    (dict(target=self.origin + '/a/../health'), 'invalid_target'),
                    (dict(proxy='http://user:private-value@proxy.test:8080'), 'proxy_credentials_forbidden'),
                    (dict(confirm_sha256='0' * 64), 'pem_pin_mismatch')):
                with self.subTest(code=code):
                    self.assertEqual(self.cli(**changes)['code'], code)
            self.resolve.assert_not_called()

    def test_denylist_before_and_after_resolution(self):
        file = self.home / 'denylist.txt'
        file.write_text(self.proxy, encoding='utf-8')
        self.assertEqual(self.cli()['code'], 'local_denied')
        self.resolve.assert_not_called()
        file.write_text('127.0.0.1', encoding='utf-8')
        self.assertEqual(self.cli()['code'], 'local_denied')
        self.resolve.assert_awaited_once()

    def test_transport_refuses_misbound_requests(self):
        endpoint = personal.parse_entry(self.proxy).endpoint
        config = personal_check.check_config(self.target)
        context = corporate_ca.build_context(self.file, self.pin)

        async def restricted():
            async with personal_check.private_client(endpoint, '127.0.0.1', None, config,
                                                      target_context=context, target_url=self.target) as client:
                for url, options in ((self.origin + '/other', {}), ('https://unrelated.test/', {}),
                                     (self.target, dict(headers={'Host': 'other.test'})),
                                     (self.target, dict(extensions={'sni_hostname': 'other.test'}))):
                    with self.assertRaisesRegex(ValueError, 'unexpected_target'):
                        await client.get(url, **options)
        asyncio.run(restricted())
        with self.assertRaisesRegex(ValueError, 'invalid_target_tls'):
            personal_check.private_client(endpoint, '127.0.0.1', None, config,
                                          target_context=context, target_url='http://site.test/')
