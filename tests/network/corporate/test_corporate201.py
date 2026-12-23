"""Kerberos PAC port through the public command, loopback TLS and fake secur32 only."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import ctypes
import hashlib
import io
import json
from pathlib import Path
import socket
import socketserver
import ssl
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from cryptography import x509

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_kerberos as port, pac_sspi as sspi
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import pem, private_key
from tests.network.corporate.test_corporate_chain import make_cert


PROXY = 'proxy.corp.example'
OWNER = 'app.team.example'
TOKEN = b'synthetic kerberos output'
AUTH = b'Proxy-Authorization: Negotiate ' + base64.b64encode(TOKEN)
CHALLENGE = (b'HTTP/1.1 407 Proxy Authentication Required\r\n'
             b'Proxy-Authenticate: Negotiate\r\nContent-Length: 3\r\n\r\n407')
SUCCESS = b'HTTP/1.1 200 OK\r\nX-Private: proxy-only\r\n\r\n'


def read_head(stream):
    lines = []
    while line := stream.readline():
        lines.append(line)
        if line == b'\r\n':
            break
    return b''.join(lines)


class _Proxy(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        server = self.server
        try:
            with server.context.wrap_socket(self.request, server_side=True) as sock, sock.makefile('rb') as stream:
                server.requests.append(read_head(stream))
                sock.sendall(server.challenge)
                second = read_head(stream)
                if second:
                    server.requests.append(second)
                    sock.sendall(server.reply)
                    server.relay = stream.read(6)
                    sock.sendall(server.relay)
        except OSError:
            pass


class CorporateKerberos(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.file = self.data / 'proxy.pac'
        ca = make_cert('Synthetic Test Root', limit=0)
        leaf = make_cert('Synthetic Test Leaf', ca, is_ca=False, san=[x509.DNSName(PROXY)])
        cert, key = self.data / 'proxy.pem', self.data / 'proxy.key'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.server = self.enterContext(socketserver.TCPServer(('127.0.0.1', 0), _Proxy))
        self.server.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server.context.load_cert_chain(cert, key)
        self.server.challenge, self.server.reply, self.server.requests = CHALLENGE, SUCCESS, []
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(self.server.shutdown)
        context = ssl.create_default_context(cadata=pem(ca).decode())
        self.trust = self.enterContext(patch.object(port.tls, 'default_context', return_value=context))
        self.resolve = self.enterContext(patch.object(port.personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.dll = Mock()
        self.dll.AcquireCredentialsHandleW.return_value = 0

        def initialize(*args):
            buffer = ctypes.cast(args[9], ctypes.POINTER(sspi._Descriptor)).contents.buffers[0]
            ctypes.memmove(buffer.data, TOKEN, len(TOKEN))
            buffer.size = len(TOKEN)
            return 0

        self.dll.InitializeSecurityContextW.side_effect = initialize
        self.loader = self.enterContext(patch.object(sspi, 'load', return_value=self.dll))
        self.address = f'{PROXY}:{self.server.server_address[1]}'
        self.file.write_text('function FindProxyForURL(url, host) { if (host === "' + OWNER +
                             '") return "HTTPS ' + self.address + '"; }', encoding='ascii')
        self.args = ['pac-review', '--serve-kerberos', str(self.data), '--pac', str(self.file),
                     '--confirm-sha256', hashlib.sha256(self.file.read_bytes()).hexdigest(),
                     '--approved-proxy', 'https://' + self.address, '--confirm-owned-host', OWNER,
                     '--confirm-kerberos-spn', 'HTTP/' + PROXY, '--seconds', '8']

    @contextmanager
    def serving(self):
        ready = threading.Event()

        class Output(io.StringIO):
            def flush(self):
                if 'local_key' in self.getvalue():
                    ready.set()

        with redirect_stdout(Output()) as out, redirect_stderr(io.StringIO()) as err, ThreadPoolExecutor(1) as pool:
            result = pool.submit(__main__.main, self.args)
            try:
                if not ready.wait(3):
                    self.fail((result.result(timeout=1), err.getvalue(), out.getvalue()))
                data = json.loads(out.getvalue())
                self.local = ('127.0.0.1', urlsplit(data['address']).port)
                self.local_auth = base64.b64encode((data['local_user'] + ':' + data['local_key']).encode())
                yield
            finally:
                self.file.write_bytes(b'changed')
            self.assertEqual(result.result(timeout=4), 1)
            self.assertEqual(json.loads(out.getvalue().split('\n', 1)[1])['code'], 'pac_changed')
            self.assertEqual(err.getvalue(), '')
            for secret in (PROXY, OWNER, TOKEN.decode(), base64.b64encode(TOKEN).decode()):
                self.assertNotIn(secret, out.getvalue())

    def request(self, status, *, host=OWNER, auth=True):
        client = self.enterContext(socket.create_connection(self.local, timeout=3))
        prefix = f'CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n'.encode()
        key = b'Proxy-Authorization: Basic ' + self.local_auth + b'\r\n' if auth else b''
        client.sendall(prefix + key + b'Authorization: client-only\r\n\r\n')
        response = client.recv(4096)
        self.assertTrue(response.startswith(b'HTTP/1.1 ' + status), response)
        self.assertNotIn(b'proxy-only', response)
        self.assertNotIn(AUTH, response)
        return client

    def test_command_pinned_handshake_private_relay_and_revocation(self):
        with self.serving():
            self.request(b'407', auth=False)
            self.request(b'403', host='other.team.example')
            self.resolve.assert_not_called()
            client = self.request(b'200')
            client.sendall(b'marker')
            self.assertEqual(client.recv(6), b'marker')
            self.assertEqual(self.server.relay, b'marker')
            prefix = f'CONNECT {OWNER}:443 HTTP/1.1\r\nHost: {OWNER}:443\r\n'.encode()
            self.assertEqual(self.server.requests, [prefix + b'\r\n', prefix + AUTH + b'\r\n\r\n'])
            self.assertEqual(self.dll.AcquireCredentialsHandleW.call_args.args[:7],
                             (None, 'Kerberos', 2, None, None, None, None))
            self.assertEqual(self.dll.InitializeSecurityContextW.call_args.args[1:8],
                             (None, 'HTTP/' + PROXY, 0x800, 0, 0x10, None, 0))
            self.dll.DeleteSecurityContext.assert_called_once()
            self.dll.FreeCredentialsHandle.assert_called_once()
        self.assertEqual(client.recv(1), b'')

    def test_wrong_trust_no_sspi(self):
        self.trust.return_value = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with self.serving():
            self.request(b'502')
        self.dll.AcquireCredentialsHandleW.assert_not_called()
        self.assertEqual(self.server.requests, [])

    def test_no_ntlm_or_site_challenge(self):
        with self.serving():
            for value in (b'NTLM', b'Negotiate unrequested'):
                self.server.challenge = CHALLENGE.replace(b'Negotiate', value)
                self.request(b'502')
            self.server.challenge = CHALLENGE.replace(b'407', b'401')
            self.request(b'502')
        self.dll.AcquireCredentialsHandleW.assert_not_called()
        self.assertEqual(len(self.server.requests), 3)

    def test_only_one_authenticated_attempt(self):
        self.server.reply = CHALLENGE
        with self.serving():
            self.request(b'502')
        self.dll.InitializeSecurityContextW.assert_called_once()
        self.assertEqual(len(self.server.requests), 2)

    def test_continuation_is_discarded(self):
        self.dll.InitializeSecurityContextW.side_effect = None
        self.dll.InitializeSecurityContextW.return_value = 0x90312
        with self.serving():
            self.request(b'502')
        self.dll.DeleteSecurityContext.assert_called_once()
        self.dll.FreeCredentialsHandle.assert_called_once()
        self.assertEqual(len(self.server.requests), 1)

    def test_pins_and_platform_before_any_connection(self):
        for index, value, code in ((6, '0'*64, 'pac_pin_mismatch'),
                                   (8, 'http://' + self.address, 'kerberos_proxy_mismatch'),
                                   (12, 'HTTP/unapproved.example', 'kerberos_proxy_mismatch')):
            args = self.args.copy()
            args[index] = value
            with redirect_stdout(io.StringIO()) as out:
                self.assertEqual(__main__.main(args), 1)
            self.assertEqual(json.loads(out.getvalue())['code'], code)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            __main__.main(self.args[:-4])
        self.loader.assert_not_called()
        self.loader.side_effect = OSError('private-message')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(__main__.main(self.args), 1)
        self.assertEqual(json.loads(out.getvalue())['code'], 'windows_sspi_required')
        self.assertNotIn('private-message', out.getvalue())
        self.resolve.assert_not_called()

    def test_change_during_sspi_discards_the_response(self):
        initialize = self.dll.InitializeSecurityContextW.side_effect

        def change(*args):
            self.file.write_bytes(b'changed')
            return initialize(*args)

        self.dll.InitializeSecurityContextW.side_effect = change
        with self.serving():
            client = self.enterContext(socket.create_connection(self.local, timeout=3))
            client.sendall(f'CONNECT {OWNER}:443 HTTP/1.1\r\nHost: {OWNER}:443\r\n'.encode() +
                           b'Proxy-Authorization: Basic ' + self.local_auth + b'\r\n\r\n')
            self.assertNotIn(b'200', client.recv(4096))
        self.dll.InitializeSecurityContextW.assert_called_once()
        self.assertEqual(len(self.server.requests), 1)
