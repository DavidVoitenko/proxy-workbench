"""Runner CLI against an ephemeral, allowlisted cache on IPv4 loopback."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import socket
import threading
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.integrations.test_oci_cache140 import LayoutFixture
from tests.integrations.test_oci_fleet168 import HOST, runner
from tests.integrations.test_oci_tags147 import listening


def fingerprint(pair):
    return pair[0].fingerprint(hashes.SHA256()).hex()


class RunnerTests(LayoutFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, SSLKEYLOGFILE=''))
        self.add(self.one)
        self.ref = 'ci/team/base@' + self.one['digest']
        self.server_root, self.client_root = issue('server root'), issue('runner root')
        self.ca, self.clients = self.base / 'server.crt', self.base / 'runners.crt'
        self.ca.write_bytes(pem(self.server_root))
        self.clients.write_bytes(pem(self.client_root))
        self.leaf = runner(self.client_root, 'approved')
        cert, key = self.save(self.leaf, 'client')
        self.options = dict(private_host=HOST, port=5443, server_ca=self.ca,
                            server_ca_sha256=fingerprint(self.server_root),
                            tls_cert=cert, tls_key=key, allow=self.ref)

    def save(self, pair, name):
        cert, key = self.base / (name + '.cert'), self.base / (name + '.key')
        cert.write_bytes(pem(pair))
        key.write_bytes(private_key(pair))
        key.chmod(0o600)
        return cert, key

    def listen(self, *extra):
        cert, key = self.save(issue('cache', self.server_root, is_ca=False), 'cache')
        server = self.enterContext(oci.server(
            self.cache, [self.ref, *extra], private_bind=HOST, tls_cert=cert, tls_key=key,
            client_ca=self.clients, clients=[HOST + '=sha256:' + fingerprint(self.leaf)]))
        self.options['port'] = server.server_port
        self.enterContext(listening(server))

    def check_cli(self, *extra, code=None, **changes):
        args = ['oci-cache', 'runner-check']
        for key, value in (self.options | changes).items():
            args.extend(['--' + key.replace('_', '-'), str(value)])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if code == 'invalid_arguments':
                with self.assertRaises(SystemExit) as exc:
                    __main__.main(args + list(extra))
                self.assertEqual(exc.exception.code, 2)
                self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code=code))
                self.assertEqual(out.getvalue(), '')
                return
            status = __main__.main(args + list(extra))
        self.assertEqual(err.getvalue(), '')
        for value in (str(self.base), 'never-echo', 'PRIVATE KEY', fingerprint(self.leaf)):
            self.assertNotIn(value, out.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual(status, 0 if code is None else 1, result)
        self.assertIs(result['ok'], code is None)
        self.assertIn(result.get('code'), code if isinstance(code, tuple) else (code,), result)
        return result

    def test_exact_routes_headers_manifest_and_index(self):
        digest = self.index(self.one, self.two)
        index_ref = 'ci/team/base@' + digest
        self.cli('add', '--layout', self.layout, '--name', 'ci/team/base', '--digest', digest)
        self.listen(index_ref)
        before = {p: p.read_bytes() for p in self.cache.iterdir()}
        seen = []
        original = oci._Reader._headers

        def capture(handler, *args):
            seen.append((handler.command, handler.path, handler.headers))
            original(handler, *args)

        with (patch.object(oci._Reader, '_headers', capture),
              patch.object(socket, 'getaddrinfo', side_effect=AssertionError),
              patch.dict(os.environ, HTTPS_PROXY='http://never-echo.invalid', NO_PROXY='')):
            result = self.check_cli(max_bytes=self.one['size'])
            self.assertEqual(result, dict(ok=True, bytes=self.one['size'], digest=self.one['digest'],
                                          media_type=oci.MANIFEST))
            self.assertEqual(self.check_cli(allow=index_ref)['media_type'], oci.INDEX)
        self.assertEqual([(m, p) for m, p, _ in seen], [
            ('HEAD', '/v2/'), ('GET', '/v2/ci/team/base/manifests/' + self.one['digest']),
            ('HEAD', '/v2/'), ('GET', '/v2/ci/team/base/manifests/' + digest)])
        for _, _, headers in seen:
            self.assertEqual(headers['Host'], f"{HOST}:{self.options['port']}")
            self.assertEqual(headers['Accept-Encoding'], 'identity')
            self.assertFalse(any(h in headers for h in ('Authorization', 'Proxy-Authorization', 'Cookie')))
        self.assertEqual(before, {p: p.read_bytes() for p in self.cache.iterdir()})

    def test_local_rejections_before_socket(self):
        with patch.object(socket.socket, 'connect', side_effect=AssertionError):
            for host in ('localhost', '*', '10.0.0.0/8', '127.0.0.2', '169.254.1.1', '192.0.2.1', '::1',
                         'https://127.0.0.1:5443', '10.20.0.1?never-echo'):
                self.check_cli(private_host=host, code='private_ipv4_required')
            for ref in ('ci/team/base:latest', self.ref + '?never-echo', '../base@' + self.one['digest']):
                self.check_cli(allow=ref, code='invalid_reference')
            for options in (dict(max_bytes=0), dict(max_bytes=oci.MAX_JSON + 1), dict(timeout=121)):
                self.check_cli(code='invalid_runner_limits', **options)
            for port in (0, 443, 65536):
                self.check_cli(port=port, code='invalid_port')
            for option in ('--allow', '--private-host', '--server-ca', '--bearer-prompt', '--upstream'):
                self.check_cli(option, 'never-echo', code='invalid_arguments')
            self.check_cli(server_ca_sha256='0' * 64, code='server_ca_pin_mismatch')
            self.check_cli(server_ca_sha256='never-echo', code='invalid_server_ca_pin')
            with patch.dict(os.environ, SSLKEYLOGFILE=str(self.base / 'never-echo')):
                self.check_cli(code='tls_key_logging_enabled')
                self.assertFalse((self.base / 'never-echo').exists())
            if os.name == 'posix':
                self.options['tls_key'].chmod(0o644)
                self.check_cli(code='invalid_fleet_tls')
                self.options['tls_key'].chmod(0o600)
            self.ca.write_bytes(pem(self.server_root) + pem(self.client_root))
            self.check_cli(code='invalid_fleet_tls')

    def test_untrusted_server_and_unlisted_runner_stop_at_api(self):
        self.listen()
        with patch.dict(os.environ, SSL_CERT_FILE=str(self.ca)):
            result = self.check_cli(server_ca=self.clients, server_ca_sha256=fingerprint(self.client_root),
                                    code='server_certificate_refused')
            self.assertEqual(result['stage'], 'api')
        cert, key = self.save(runner(self.client_root, 'unlisted'), 'unlisted')
        # A dropped peer can surface as a TLS EOF or a connection reset.
        result = self.check_cli(tls_cert=cert, tls_key=key, code=('runner_connection_failed', 'runner_tls_failed'))
        self.assertEqual(result['stage'], 'api')

    def test_manifest_missing_corrupt_or_over_budget(self):
        self.listen()
        self.assertEqual(self.check_cli(max_bytes=self.one['size'] - 1, code='byte_limit')['stage'], 'manifest')
        self.check_cli(allow='ci/team/base@' + self.two['digest'], code='manifest_unavailable')
        (self.cache / self.one['digest'][7:]).write_bytes(b'x' * self.one['size'])
        self.check_cli(code='cache_http_error')

    def test_no_follow_no_challenge_and_invalid_manifest_responses(self):
        self.listen()
        attempts = []

        def respond(handler):
            attempts.append(handler.path)
            handler.send_response_only(status)
            handler.send_header('Docker-Distribution-Api-Version', 'registry/2.0')
            handler.send_header('Docker-Content-Digest', self.one['digest'])
            handler.send_header('Content-Type', oci.MANIFEST)
            handler.send_header('Content-Length', '10')
            if extra:
                handler.send_header(*extra)
            handler.end_headers()
            handler.wfile.write(b'never-echo')

        with patch.object(oci._Reader, 'do_GET', respond):
            for status, extra, code in (
                    (307, ('Location', 'https://never-echo.invalid/'), 'redirect_refused'),
                    (401, ('WWW-Authenticate', 'Bearer realm="never-echo"'), 'runner_refused'),
                    (200, ('Content-Length', '10'), 'invalid_length'),
                    (200, ('Transfer-Encoding', 'chunked'), 'invalid_cache_response'),
                    (200, ('Content-Encoding', 'gzip'), 'invalid_cache_response'),
                    (200, ('Docker-Content-Digest', self.two['digest']), 'digest_mismatch'),
                    (200, None, 'digest_mismatch')):
                attempts.clear()
                self.assertEqual(self.check_cli(code=code)['stage'], 'manifest')
                self.assertEqual(attempts, ['/v2/ci/team/base/manifests/' + self.one['digest']])

    def test_stalled_api_does_not_reach_manifest(self):
        self.listen()
        release = threading.Event()
        with patch.object(oci._Reader, 'do_HEAD', lambda handler: release.wait(4)):
            try:
                self.assertEqual(self.check_cli(timeout=1, code='runner_timeout')['stage'], 'api')
            finally:
                release.set()
