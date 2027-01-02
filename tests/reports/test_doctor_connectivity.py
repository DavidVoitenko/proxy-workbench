"""One fixed opt-in probe. Synthetic DNS and TLS service on loopback only."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import socket
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.reports import doctor_connectivity as probe
from tests.support.offline_guard import offline_network


HOST = 'www.google.com'
SECRET = 'doctor-fixture-private-marker'
REQUEST = b'GET /generate_204 HTTP/1.1\r\nHost: www.google.com\r\nConnection: close\r\n\r\n'
OK = b'HTTP/1.1 204 No Content\r\n\r\n'


class DoctorConnectivity(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / SECRET
        self.keylog = self.home / 'tls.log'
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data),
                                     SSLKEYLOGFILE=str(self.keylog), PROXY_WORKBENCH_API_TOKEN=SECRET,
                                     HTTPS_PROXY=f'http://user:{SECRET}@proxy.invalid:8123',
                                     ALL_PROXY='http://proxy.invalid:8123', NO_PROXY=''))

    def cli(self, *args, text=False):
        command = ['doctor', '--api-port', '0', '--gateway-port', '0', *args]
        if not text:
            command.append('--json')
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = entry.main(command)
        self.assertEqual(err.getvalue(), '')
        for marker in (SECRET, 'proxy.invalid', 'Traceback', str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        if text:
            return code, out.getvalue()
        report = json.loads(out.getvalue())
        self.assertEqual(code, int(not report['ok']))
        return report

    def internet(self):
        report = self.cli('--check-internet')
        self.assertIs(report['internet_checked'], True)
        item, = [c for c in report['checks'] if c['name'] == 'internet']
        if not item['ok']:
            self.assertFalse(report['ok'])
            self.assertTrue(item['action'])
        self.assertEqual(item['params']['host'], HOST)
        return item

    def test_default_lookup_and_abbreviation_are_never_consent(self):
        with patch.object(probe, 'check', side_effect=AssertionError('unexpected request')):
            report = self.cli()
            self.assertFalse(report['internet_checked'])
            self.assertNotIn('internet', [item['name'] for item in report['checks']])
            self.assertFalse(self.cli('--explain', 'DNS_ERROR', '--check-internet')['internet_checked'])
            for code in ('INTERNET_DNS', 'INTERNET_TLS', 'INTERNET_CONNECT', 'INTERNET_TIMEOUT', 'INTERNET_RESPONSE'):
                lookup = self.cli('--explain', code)
                self.assertEqual((lookup['code'], lookup['internet_checked']), (code, False))
                self.assertTrue(lookup['action'])
            for option in ('--check', '--check-i', '--check-internet=1'):
                with self.subTest(option=option), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                    entry.main(['doctor', option])
                self.assertEqual(exc.exception.code, 2)

    def test_fixed_errors_are_safe_and_preserve_local_results(self):
        for error, code in ((socket.gaierror(SECRET), 'INTERNET_DNS'), (TimeoutError(SECRET), 'INTERNET_TIMEOUT'),
                            (ssl.SSLCertVerificationError(SECRET), 'INTERNET_TLS'),
                            (ConnectionRefusedError(SECRET), 'INTERNET_CONNECT')):
            with self.subTest(code=code), patch.object(probe, '_probe', side_effect=error) as attempt:
                item = self.internet()
                attempt.assert_called_once_with()
                self.assertEqual(item['code'], code)
                self.assertIsNone(item['params']['status'])
                self.assertFalse(item['ok'])
                self.assertNotIn('no internet', item['action'].lower())
        with patch.object(probe, '_probe', return_value=(503, False)):
            code, text = self.cli('--check-internet', text=True)
            self.assertEqual(code, 1)
            self.assertIn('[INTERNET_RESPONSE]', text)
            self.assertIn('HTTP 503', text)
            self.assertIn('api_port', text)

    def test_nonpublic_dns_answers_never_open_a_socket(self):
        for address in ('127.0.0.1', '169.254.169.254', '10.0.0.1', '224.0.0.1', '::1', 'fe80::1'):
            rows = [(socket.AF_INET6 if ':' in address else socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443))]
            with self.subTest(address=address), patch.object(socket, 'getaddrinfo', return_value=rows) as resolve, \
                    patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')):
                self.assertEqual(probe.check().code, 'INTERNET_DNS')
                resolve.assert_called_once_with(HOST, 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)

    def test_stalled_system_resolver_has_a_deadline_and_cannot_dial_late(self):
        release = threading.Event()
        returned = threading.Event()

        def hang(*args, **kwargs):
            release.wait(3)
            returned.set()
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.8.8', 443))]

        with patch.object(socket, 'getaddrinfo', side_effect=hang), patch.object(probe, 'TIMEOUT', .1), \
                patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')):
            start = time.monotonic()
            try:
                self.assertEqual(probe.check().code, 'INTERNET_TIMEOUT')
                self.assertLess(time.monotonic() - start, 2)
            finally:
                release.set()
            self.assertTrue(returned.wait(2))

    def test_malformed_redirect_oversized_and_nonempty_replies(self):
        for payload, status in ((b'', None), (b'garbage\r\n\r\n', None),
                                (b'HTTP/1.1 204 OK\r\nBroken\r\n\r\n', 204),
                                (b'HTTP/1.1 204 OK\r\nContent-Length: 1\r\n\r\n', 204),
                                (b'HTTP/1.1 204 OK\r\nTransfer-Encoding: chunked\r\n\r\n', 204),
                                (b'HTTP/1.1 302 Moved\r\nLocation: https://other.invalid/\r\n\r\n', 302),
                                (b'HTTP/1.1 200 Login\r\n\r\n' + b'x' * 100000, 200),
                                (b'HTTP/1.1 204 OK\r\nX-Long: ' + b'x' * 100000, None), (OK + b'x', 204)):
            class Stream(io.BytesIO):
                def settimeout(self, seconds):
                    pass

                def recv(self, size):
                    return self.read(size)

            with self.subTest(status=status, size=len(payload)), Stream(payload) as stream:
                self.assertEqual(probe._response(stream, time.monotonic() + 1), (status, False))
                self.assertLessEqual(stream.tell(), probe.MAX_HEAD + 1)

    def test_early_entrypoint_without_network_packages_or_ambient_tls_keylog(self):
        script = """
import contextlib, io, json, sys
for name in ('httpx', 'keyring', 'certifi', 'socksio', 'cryptography'):
    sys.modules[name] = None
from proxy_workbench import __main__
with contextlib.redirect_stdout(io.StringIO()) as out:
    assert __main__.main(['doctor', '--api-port', '0', '--gateway-port', '0', '--json']) == 1
report = json.loads(out.getvalue())
assert report['internet_checked'] is False
assert 'proxy_workbench.base.tls' not in sys.modules and 'proxy_workbench.reports.doctor_connectivity' not in sys.modules
from proxy_workbench.reports import doctor_connectivity as probe
context = probe._context()
assert context.check_hostname and context.verify_mode == probe.ssl.CERT_REQUIRED
assert not getattr(context, 'keylog_filename', None)
probe._probe = lambda: (204, True)
status = __main__.main(['doctor', '--check-internet', '--api-port', '0', '--gateway-port', '0', '--json'])
assert 'proxy_workbench.proxies.checks.engine' not in sys.modules
raise SystemExit(status)
"""
        result = subprocess.run([sys.executable, '-c', script], capture_output=True, timeout=15, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stderr, '')
        report = json.loads(result.stdout)
        self.assertIn('certifi', [c['name'] for c in report['checks'] if c['code'] == 'DEPENDENCY_MISSING'])
        self.assertTrue(report['internet_checked'])
        self.assertTrue(report['checks'][-1]['ok'])
        self.assertFalse(self.keylog.exists())
        self.assertFalse(self.data.exists())

    def test_one_verified_https_request_with_no_proxy_cookie_or_state(self):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from tests.network.corporate.test_corporate_ca import issue, pem, private_key

        root = issue('Synthetic doctor test root')
        key = ec.generate_private_key(ec.SECP256R1())
        now = datetime.now(timezone.utc)
        leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, HOST)]))
                .issuer_name(root[0].subject).public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=1))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
                .sign(root[1], hashes.SHA256()))
        cert = self.home / 'ephemeral.crt'
        secret = self.home / 'ephemeral.key'
        cert.write_bytes(pem((leaf, key)))
        secret.write_bytes(private_key((leaf, key)))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, secret)
        received = []

        class Service(socketserver.BaseRequestHandler):
            def handle(self):
                try:
                    with tls.wrap_socket(self.request, server_side=True) as stream:
                        stream.settimeout(2)
                        head = b''
                        while not head.endswith(b'\r\n\r\n'):
                            part = stream.recv(1024)
                            if not part:
                                return
                            head += part
                        received.append(head)
                        stream.sendall(self.server.reply)
                except ssl.SSLError:
                    pass

        server = self.enterContext(socketserver.TCPServer(('127.0.0.1', 0), Service))
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        server.reply = OK
        self.enterContext(patch.object(probe, '_resolve', return_value=(socket.AF_INET, server.server_address)))
        self.assertEqual(self.internet()['code'], 'INTERNET_TLS')
        self.assertEqual(received, [])
        client = probe._context()
        client.load_verify_locations(cadata=pem(root).decode())
        self.enterContext(patch.object(probe, '_context', return_value=client))
        item = self.internet()
        self.assertEqual((item['ok'], item['code'], item['params']['status']), (True, None, 204))
        self.assertEqual(received, [REQUEST])
        server.reply = (b'HTTP/1.1 302 Moved\r\nSet-Cookie: x=secret\r\nLocation: https://other.invalid/'
                        + SECRET.encode() + b'\r\n\r\n')
        item = self.internet()
        self.assertEqual((item['ok'], item['code'], item['params']['status']), (False, 'INTERNET_RESPONSE', 302))
        self.assertEqual(received, [REQUEST, REQUEST])
        self.assertFalse(self.keylog.exists())

    def test_the_two_english_sentences_of_the_advice_stay_apart(self):
        with patch('proxy_workbench.base.i18n.LANG', 'en'):
            _, _, action = probe.advice('INTERNET_DNS')
        self.assertIn('. One service', action)
