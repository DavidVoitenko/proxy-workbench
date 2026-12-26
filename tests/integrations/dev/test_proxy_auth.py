"""HTTP 407 NTLM/Negotiate diagnosis without prompting for or storing passwords."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import socket
import threading
import unittest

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


if __name__ == '__main__':
    unittest.main()
