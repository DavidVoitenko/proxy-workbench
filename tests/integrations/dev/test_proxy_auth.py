"""HTTP 407 NTLM/Negotiate diagnosis without prompting for or storing passwords."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import socket
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n
from proxy_workbench.integrations.dev import proxy_auth


class _ReplyProxy:
    def __init__(self, response_bytes):
        self.response_bytes = response_bytes
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        self.sock.settimeout(0.1)
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                try:
                    conn.recv(4096)
                    conn.sendall(self.response_bytes)
                except OSError:
                    pass

    def close(self):
        self._stop.set()
        self.sock.close()
        self.thread.join(timeout=2)


class ProxyAuthTests(unittest.TestCase):
    def setUp(self):
        self._old_lang = i18n.LANG
        i18n.LANG = 'en'
        self.addCleanup(setattr, i18n, 'LANG', self._old_lang)

    def _serve(self, raw):
        srv = _ReplyProxy(raw)
        self.addCleanup(srv.close)
        return srv.port

    def test_detects_ntlm_negotiate_ntlmssp_basic_and_ok(self):
        ntlm_blob = base64.b64encode(b'NTLMSSP\x00\x02\x00\x00\x00').decode('ascii')
        cases = (
            (b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: NTLM\r\n\r\n',
             'windows_ntlm', True, ('ntlm',)),
            (b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Negotiate\r\nProxy-Authenticate: NTLM\r\n\r\n',
             'windows_negotiate_ntlm', True, ('negotiate', 'ntlm')),
            (f'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Negotiate {ntlm_blob}\r\n\r\n'.encode(),
             'windows_negotiate_ntlm', True, ('negotiate', 'ntlm')),
            (b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Negotiate\r\n\r\n',
             'windows_negotiate', True, ('negotiate',)),
            (b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic realm="corp"\r\n\r\n',
             'basic', False, ('basic',)),
            (b'HTTP/1.1 200 Connection Established\r\n\r\n',
             'no_auth', False, ()),
        )
        for raw, kind, win_acct, schemes in cases:
            with self.subTest(kind=kind, schemes=schemes):
                port = self._serve(raw)
                result = proxy_auth.probe_proxy(f'http://127.0.0.1:{port}', timeout=2.0)
                self.assertEqual(result.kind, kind)
                self.assertEqual(result.windows_account, win_acct)
                self.assertEqual(result.schemes, schemes)
                if win_acct:
                    self.assertIn('never asks for or stores', result.summary)

    def test_refuses_credentials_in_url_without_echoing_secret(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = entry.main(['tools', 'check-proxy', '--proxy', 'http://alice:super-secret-pw@127.0.0.1:8080'])
        self.assertEqual(code, 1)
        self.assertNotIn('super-secret-pw', out.getvalue())
        self.assertNotIn('alice', out.getvalue())
        self.assertIn('never asks for or stores', out.getvalue())

    def test_cli_json_and_oversized_response_rejected(self):
        port = self._serve(b'HTTP/1.1 407 Proxy Auth\r\nProxy-Authenticate: Negotiate\r\n\r\n')
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = entry.main(['tools', 'check-proxy', '--proxy', f'http://127.0.0.1:{port}', '--json'])
        self.assertEqual(code, 0, out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data['kind'], 'windows_negotiate')
        self.assertTrue(data['windows_account'])

        big_port = self._serve(b'HTTP/1.1 407 Auth\r\nX-Pad: ' + b'A' * (proxy_auth.MAX_HEAD_BYTES + 1024) + b'\r\n\r\n')
        with self.assertRaises(proxy_auth.ProxyAuthError):
            proxy_auth.probe_proxy(f'http://127.0.0.1:{big_port}', timeout=2.0)

        bad_port = self._serve(b'NOT-HTTP\r\n\r\n')
        with self.assertRaises(proxy_auth.ProxyAuthError):
            proxy_auth.probe_proxy(f'http://127.0.0.1:{bad_port}', timeout=2.0)

    def test_auth_parameters_do_not_trigger_false_windows_account(self):
        cases = (
            'Basic realm="Corporate NTLM Proxy"',
            'Basic realm="Use NTLM, Negotiate or Basic"',
            'Digest realm="Kerberos gateway", nonce="abc", qop="auth"',
            'Basic realm=NTLM',
        )
        for header in cases:
            with self.subTest(header=header):
                result = proxy_auth.inspect_407(407, [header])
                self.assertFalse(result.windows_account, result)
                self.assertNotIn('ntlm', result.schemes)
                self.assertNotIn('negotiate', result.schemes)
                self.assertNotIn('kerberos', result.schemes)

        mixed = proxy_auth.inspect_407(407, ['Basic realm="corp", Negotiate'])
        self.assertTrue(mixed.windows_account)
        self.assertEqual(mixed.kind, 'windows_negotiate')
        self.assertEqual(mixed.schemes, ('basic', 'negotiate'))

        negotiate_step = proxy_auth.inspect_407(407, ['Negotiate, NTLM'])
        self.assertEqual(negotiate_step.kind, 'windows_negotiate_ntlm')
        self.assertEqual(negotiate_step.schemes, ('negotiate', 'ntlm'))

        ntlm_blob = base64.b64encode(b'NTLMSSP\x00\x02\x00\x00\x00').decode('ascii')
        quoted_then_blob = proxy_auth.inspect_407(407, [f'Basic realm="corp, a=b", Negotiate {ntlm_blob}'])
        self.assertEqual(quoted_then_blob.kind, 'windows_negotiate_ntlm')
        self.assertEqual(quoted_then_blob.schemes, ('basic', 'negotiate', 'ntlm'))

    def test_kerberos_guidance_does_not_claim_passwordless_local_port(self):
        result = proxy_auth.inspect_407(407, ['Negotiate'])
        joined = ' '.join(result.steps).lower()
        self.assertNotIn('passwordless local port', joined)
        self.assertNotIn('порт без пароля', joined)
        self.assertIn('local_key', joined)

    def test_malformed_proxy_url_and_truncated_reply_are_refused(self):
        with self.subTest('address'), self.assertRaises(proxy_auth.ProxyAuthError):
            proxy_auth.validate_proxy_url('http://[invalid:8080')
        port = self._serve(b'HTTP/1.1 200 OK\r\nX-Header: incomplete')
        with self.subTest('incomplete'), self.assertRaises(proxy_auth.ProxyAuthError):
            proxy_auth.probe_proxy(f'http://127.0.0.1:{port}', timeout=2.0)

    def test_probe_rejects_bool_timeout(self):
        port = self._serve(b'HTTP/1.1 200 OK\r\n\r\n')
        with self.assertRaises(proxy_auth.ProxyAuthError):
            proxy_auth.probe_proxy(f'http://127.0.0.1:{port}', timeout=True)

    def test_probe_enforces_total_deadline(self):
        # Drip one byte faster than per-recv timeout; total deadline must stop it.
        stop = threading.Event()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(('127.0.0.1', 0))
        srv.listen(1)
        drip_port = srv.getsockname()[1]

        def serve_drip():
            try:
                conn, _ = srv.accept()
                with conn:
                    conn.recv(4096)
                    for byte in b'HTTP/1.1 407 Auth\r\n\r\n':
                        if stop.is_set():
                            break
                        conn.sendall(bytes([byte]))
                        stop.wait(0.25)
            except OSError:
                pass
            finally:
                srv.close()

        worker = threading.Thread(target=serve_drip, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(stop.set)
        started = time.monotonic()
        with self.assertRaises((TimeoutError, OSError, proxy_auth.ProxyAuthError)):
            proxy_auth.probe_proxy(f'http://127.0.0.1:{drip_port}', timeout=0.6)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.5, f'probe did not enforce total deadline: {elapsed:.2f}s')

    def test_probe_accepts_large_valid_head_with_body_in_same_chunk(self):
        head = b'HTTP/1.1 407 Auth\r\nProxy-Authenticate: NTLM\r\nX-Pad: ' + b'A' * (proxy_auth.MAX_HEAD_BYTES - 100) + b'\r\n\r\n'
        self.assertLessEqual(len(head), proxy_auth.MAX_HEAD_BYTES)
        body = b'B' * 2048
        # Deliver chunks aligned so the final recv(4096) carries head end plus body past MAX_HEAD_BYTES.
        chunks = [head[:100], head[100:4196], head[4196:8292], head[8292:12388], head[12388:] + body[:150]]
        self.assertGreater(sum(len(c) for c in chunks), proxy_auth.MAX_HEAD_BYTES)

        class _FakeConn:
            def __init__(self, items):
                self._items = list(items)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def sendall(self, data):
                pass
            def settimeout(self, timeout):
                pass
            def recv(self, size):
                return self._items.pop(0) if self._items else b''

        with patch.object(proxy_auth.socket, 'create_connection', return_value=_FakeConn(chunks)):
            result = proxy_auth.probe_proxy('http://127.0.0.1:8080', timeout=2.0)
        self.assertEqual(result.kind, 'windows_ntlm')


if __name__ == '__main__':
    unittest.main()
