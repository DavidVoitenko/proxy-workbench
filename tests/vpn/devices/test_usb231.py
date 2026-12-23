"""Check the owner's service through a paired mobile session, entirely on loopback."""
import base64
from contextlib import redirect_stdout
import hmac
import io
import json
import secrets
import socket
import ssl
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.devices import android_usb
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert


class USBSession(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.listener = self.enterContext(socket.socket())
        self.listener.settimeout(20)
        self.listener.bind(('127.0.0.1', 0))
        self.listener.listen(1)
        self.args = ['trusted-networks', 'android-usb', '--port', str(self.listener.getsockname()[1]),
                     '--host', 'owned.example.com', '--address', '8.8.8.8', '--password-stdin']
        self.key = secrets.token_urlsafe(32)
        self.sent = []
        self.errors = []

    def run_cli(self, args, code):
        out = io.StringIO()
        with redirect_stdout(out), patch('sys.stdin', io.StringIO(self.key + '\n')):
            self.assertEqual(__main__.main(args), code, out.getvalue())
        for private in (self.key, '8.8.8.8', 'owned.example.com', 'PRIVATE'):
            self.assertNotIn(private, out.getvalue())
        return json.loads(out.getvalue())

    def peer(self, status, context):
        def headers(conn):
            data = b''
            while not data.endswith(b'\r\n\r\n'):
                more = conn.recv(4096)
                if not more:
                    break
                data += more
            self.sent.append(data)
            return data

        try:
            conn, _ = self.listener.accept()
            with conn:
                conn.settimeout(5)
                request = headers(conn)
                nonce = request.split(b'WorkbenchUSB ')[1].split(b'\r')[0]
                server = secrets.token_urlsafe(32).encode()

                def mac(role):
                    message = (b'workbench-usb-v1\n' + role + b'\nowned.example.com\n8.8.8.8\n443\n' +
                               nonce + b'\n' + server)
                    return base64.urlsafe_b64encode(hmac.digest(self.key.encode(), message, 'sha256')).rstrip(b'=')

                signed = mac(b'phone') if status else mac(b'computer')
                conn.sendall(b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: WorkbenchUSB ' +
                             server + b'.' + signed + b'\r\nContent-Length: 0\r\n\r\n')
                second = headers(conn)
                if not status:
                    self.assertEqual(second, b'')
                    return
                self.assertEqual(second, request.replace(nonce, mac(b'computer')))
                conn.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                with context.wrap_socket(conn, server_side=True) as secure:
                    self.assertEqual(headers(secure), b'HEAD / HTTP/1.1\r\nHost: owned.example.com\r\nConnection: close\r\n\r\n')
                    secure.sendall(b'HTTP/1.1 ' + str(status).encode() + b' Test\r\nLocation: /PRIVATE\r\n'
                                   b'Set-Cookie: value=PRIVATE\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        except Exception as error:
            self.errors.append(error)

    def exchange(self, status):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('USB test')
        leaf = _leaf_cert(root, 'owned.example.com')
        (home / 'cert').write_bytes(pem(leaf))
        (home / 'key').write_bytes(private_key(leaf))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(home / 'cert', home / 'key')
        seen = []
        tls.set_servername_callback(lambda conn, name, context: seen.append(name))
        local = ssl.create_default_context(cadata=pem(root).decode())
        thread = threading.Thread(target=self.peer, args=(status, tls), daemon=True)
        thread.start()
        with patch.object(android_usb.ssl, 'create_default_context', return_value=local):
            result = self.run_cli(self.args + ['--confirm-owned-service'], 0 if status == 204 else 1 if status else 3)
        thread.join(6)
        self.assertFalse(thread.is_alive())
        if self.errors:
            raise self.errors[0]
        for secret in (self.key.encode(), base64.b64encode(('workbench:' + self.key).encode()), b'8.8.8.8'):
            self.assertNotIn(secret, b''.join(self.sent))
        self.assertEqual(seen, ['owned.example.com'] if status else [])
        return result

    def test_foreign_forward_cannot_get_a_response_or_password(self):
        self.assertEqual(self.exchange(None)['reason'], 'usb_pairing_failed')

    def test_real_local_tls_and_one_head(self):
        self.assertEqual(self.exchange(204)['status'], 204)

    def test_redirect_stays_local_and_is_not_followed(self):
        self.assertEqual(self.exchange(302)['outcome'], 'http_error')
        self.assertEqual(len(self.sent), 3)

    def test_refuse_without_consent_and_before_any_connection(self):
        with patch.object(android_usb.asyncio, 'open_connection', side_effect=AssertionError):
            self.assertEqual(self.run_cli(self.args, 3)['reason'], 'confirmation_required')
            for address in ('127.0.0.1', '192.168.1.2', '169.254.169.254', '::1'):
                args = [address if arg == '8.8.8.8' else arg for arg in self.args]
                self.assertEqual(self.run_cli(args + ['--confirm-owned-service'], 3)['reason'], 'invalid_mobile_service')
