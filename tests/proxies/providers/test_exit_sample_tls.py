"""Targeted HTTPS-over-CONNECT integration tests for proxy_workbench.proxies.providers.exit_sample."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import ssl
import tempfile
import threading
import unittest

from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from proxy_workbench.proxies.providers import exit_sample
from proxy_workbench.proxies.checks.geography import geoip
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key

ECHO_URL = 'https://echo.example.test/ip'
# Synthetic response data only. parse_echo deliberately rejects TEST-NET addresses.
IP_A, IP_B = '5.9.1.10', '9.9.9.20'
DBIP_CSV = '5.9.1.0,5.9.1.255,DE\n9.9.9.0,9.9.9.255,NL\n'
AUDIT_KEYS = {'schema', 'as_of', 'period', 'terms', 'observations', 'coverage',
              'verdicts', 'unconfirmed', 'sessions', 'repetition', 'countries', 'limits'}


def _leaf_cert(root, hostname='echo.example.test'):
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, hostname)]))
            .issuer_name(root[0].subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
            .add_extension(x509.ExtendedKeyUsage([x509.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(root[1].public_key()), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))
    return cert.sign(root[1], hashes.SHA256()), key


class FakeClock:
    def __init__(self, start=1_700_000_000.0):
        self.now, self.mono, self.sleeps = start, 1000.0, []

    def time(self): return self.now
    def monotonic(self): return self.mono

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds
        self.mono += seconds


class _QuietHandler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    log_message = lambda *args: None


class _EchoHandler(_QuietHandler):
    def do_GET(self):
        with self.server.lock:
            self.server.requests.append((self.path, dict(self.headers)))
            status, body = self.server.answers.pop(0)
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True


class _ConnectHandler(_QuietHandler):
    def do_CONNECT(self):
        self.close_connection = True
        with self.server.lock:
            self.server.tunnels.append((self.path, dict(self.headers)))
        self.send_response_only(200)
        self.end_headers()
        # Local TLS termination inside the test process; never dials any remote host.
        try:
            with self.server.tls.wrap_socket(self.connection, server_side=True) as local:
                _EchoHandler(local, self.client_address, self.server)
        except (OSError, ssl.SSLError):
            pass


class ExitSampleTLSTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('Test Exit Sample CA')
        leaf = _leaf_cert(root, 'echo.example.test')
        self.ca = self.home / 'ca.pem'
        self.ca.write_bytes(pem(root))
        cert, key = self.home / 'echo.pem', self.home / 'echo.key'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.load_cert_chain(cert, key)
        self.db = self.home / 'dbip.csv'
        self.db.write_text(DBIP_CSV, encoding='utf-8')

    def _serve(self, answers):
        server = ThreadingHTTPServer(('127.0.0.1', 0), _ConnectHandler)
        server.daemon_threads = True
        server.tls, server.answers = self.tls, list(answers)
        server.requests, server.tunnels, server.lock = [], [], threading.Lock()
        worker = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        return server

    def _run(self, port, *, echo_url=ECHO_URL, confirm='echo.example.test', cafile=None, samples=3):
        clock = FakeClock()
        out, err = io.StringIO(), io.StringIO()
        argv = ['--port', str(port), '--echo-url', echo_url, '--samples', str(samples),
                '--cafile', str(cafile or self.ca), '--confirm-owner', confirm, '--country-db', str(self.db)]
        with redirect_stdout(out), redirect_stderr(err):
            code = exit_sample.main(argv, sleep=clock.sleep, monotonic=clock.monotonic, now=clock.time)
        return code, out.getvalue(), err.getvalue(), clock

    def _assert_no_leaks(self, text):
        text = text.replace(geoip.ATTRIBUTION, '')
        for secret in (IP_A, IP_B, '5.9.1', '9.9.9', 'echo.example.test', 'wrong.example.test',
                       'https://', '/ip', str(self.home), self.ca.name, self.db.name):
            self.assertNotIn(secret, text)

    def test_three_samples_over_real_tls_connect_builds_exit_audit_without_leaks(self):
        answers = [(200, b'{"ip":"5.9.1.10"}'), (200, b'{"ip":"9.9.9.20"}'),
                   (200, b'{"ip":"5.9.1.10"}')]
        server = self._serve(answers)
        code, raw, err, clock = self._run(server.server_port)
        self.assertEqual((code, err), (0, ''))
        self.assertEqual([path for path, _ in server.tunnels], ['echo.example.test:443'] * 3)
        self.assertEqual([path for path, _ in server.requests], ['/ip'] * 3)
        doc = json.loads(raw)
        self.assertTrue(AUDIT_KEYS.issubset(doc))
        self.assertEqual((doc['schema'], doc['repetition']['unique_exits'],
                          doc['repetition']['repeated_assignments'], doc['countries']['observations']),
                         ('exit-audit/1', 2, 1, {'DE': 2, 'NL': 1}))
        self._assert_no_leaks(raw)
        self.assertEqual(clock.sleeps, [20, 20])

    def test_http_429_on_second_request_stops_with_exit_code_1_and_stop_code(self):
        answers = [(200, b'{"ip":"5.9.1.10"}'), (429, b'{"error":"rate_limited"}'),
                   (200, b'{"ip":"9.9.9.20"}')]
        server = self._serve(answers)
        code, raw, err, _ = self._run(server.server_port)
        self.assertEqual((code, err), (1, ''))
        self.assertEqual((len(server.tunnels), len(server.requests)), (2, 2))
        doc = json.loads(raw)
        self.assertEqual((doc['schema'], doc['sample']['stop_code'],
                          doc['repetition']['unique_exits'], doc['countries']['observations']),
                         ('exit-audit/1', 'http_429', 1, {'DE': 1}))
        self._assert_no_leaks(raw)

    def test_tls_untrusted_ca_and_hostname_mismatch_fail_before_get(self):
        other_ca = self.home / 'other-ca.pem'
        other_ca.write_bytes(pem(issue('Unrelated CA')))
        for kwargs in (dict(cafile=other_ca),
                       dict(echo_url='https://wrong.example.test/ip', confirm='wrong.example.test')):
            with self.subTest(kwargs=kwargs):
                server = self._serve([(200, b'{"ip":"5.9.1.10"}')])
                code, raw, err, _ = self._run(server.server_port, **kwargs)
                self.assertNotEqual(code, 0)
                self.assertEqual((len(server.tunnels), server.requests), (1, []))
                self._assert_no_leaks(raw + err)


if __name__ == '__main__':
    unittest.main()
