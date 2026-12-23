"""Authenticated local CONNECT through TLS, using synthetic SSPI and test keys only."""
import base64
import ctypes as c
from contextlib import redirect_stderr
import io
import socket
import socketserver
import unittest

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_sspi as sspi
from tests.network.corporate import test_corporate201 as cli


CONTINUE = 0x90312
PEER = b'Synthetic-Server-1\x00\xff'
FINAL = b'Synthetic-Server-2\xff'
SECOND = b'Synthetic-Client-2'
NEXT = cli.CHALLENGE.replace(b'Negotiate', b'Negotiate ' + base64.b64encode(PEER))
OK = cli.SUCCESS.replace(b'X-Private:', b'Proxy-Authenticate: Negotiate ' + base64.b64encode(FINAL) +
                          b'\r\nX-Private:')


class _Exchange(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(3)
        proxy = self.server
        try:
            with proxy.context.wrap_socket(self.request, server_side=True) as sock, sock.makefile('rb') as stream:
                for reply in proxy.steps:
                    request = cli.read_head(stream)
                    if not request:
                        return
                    proxy.requests.append(request)
                    sock.sendall(reply)
                proxy.relay = stream.read(6)
                if proxy.relay:
                    sock.sendall(proxy.relay)
        except OSError:
            pass


class KerberosExchange(unittest.TestCase):
    serving = cli.CorporateKerberos.serving
    request = cli.CorporateKerberos.request

    def setUp(self):
        cli.CorporateKerberos.setUp(self)
        self.server.RequestHandlerClass = _Exchange
        self.server.relay = b''
        self.server.steps = [cli.CHALLENGE, OK]
        self.pac = self.file.read_bytes()
        self.args.append('--require-kerberos-mutual')
        self.inputs = []
        self.steps = [(CONTINUE, cli.TOKEN, 0), (0, b'', 2)]
        self.dll.InitializeSecurityContextW.side_effect = self.initialize

    def initialize(self, *args):
        def buffer(address):
            return c.cast(address, c.POINTER(sspi._Descriptor)).contents.buffers[0]

        peer = buffer(args[6]) if args[6] else None
        self.inputs.append((args[1] and c.addressof(args[1]._obj), args[2], args[3],
                            c.string_at(peer.data, peer.size) if peer else None))
        status, token, attrs = self.steps.pop(0)
        output = buffer(args[9])
        c.memmove(output.data, token, len(token))
        output.size = len(token)
        c.cast(args[10], c.POINTER(c.c_uint32))[0] = attrs
        return status

    def check_exchange(self, tokens, incoming, flags=0x802):
        self.resolve.assert_called_once()
        self.dll.AcquireCredentialsHandleW.assert_called_once()
        self.assertEqual(self.dll.AcquireCredentialsHandleW.call_args.args[:7],
                         (None, 'Kerberos', 2, None, None, None, None))
        self.dll.DeleteSecurityContext.assert_called_once()
        self.dll.FreeCredentialsHandle.assert_called_once()
        handle = c.addressof(self.dll.DeleteSecurityContext.call_args.args[0]._obj)
        self.assertEqual(self.inputs, [(handle if blob else None, 'HTTP/' + cli.PROXY, flags, blob)
                                       for blob in incoming])
        head = f'CONNECT {cli.OWNER}:443 HTTP/1.1\r\nHost: {cli.OWNER}:443\r\n'.encode()
        self.assertEqual(self.server.requests, [head + b'\r\n'] + [
            head + b'Proxy-Authorization: Negotiate ' + base64.b64encode(token) + b'\r\n\r\n'
            for token in tokens])

    def rejected(self):
        # Each denial gets a fresh port. Three denials trigger the private pool's cooldown.
        self.file.write_bytes(self.pac)
        with self.serving(), socket.create_connection(self.local, timeout=3) as client:
            client.sendall(f'CONNECT {cli.OWNER}:443 HTTP/1.1\r\nHost: {cli.OWNER}:443\r\n'.encode() +
                           b'Proxy-Authorization: Basic ' + self.local_auth + b'\r\n\r\n')
            with client.makefile('rb') as stream:
                response = stream.read()
        self.assertTrue(response.startswith(b'HTTP/1.1 502 '), response)
        self.assertEqual(response.split(b'\r\n\r\n')[1], b'kerberos_mutual_not_verified')
        for token in (PEER, FINAL, cli.TOKEN, SECOND):
            self.assertNotIn(base64.b64encode(token), response)

    def test_strict_final_server_token_before_relay(self):
        with self.serving():
            client = self.request(b'200')
            client.sendall(b'marker')
            self.assertEqual(client.recv(6), b'marker')
            self.assertEqual(self.server.relay, b'marker')
        self.check_exchange([cli.TOKEN], [None, FINAL])

    def test_continuation_on_407_reuses_socket_context_and_spn(self):
        self.server.steps = [cli.CHALLENGE, NEXT, OK]
        self.steps.insert(1, (CONTINUE, SECOND, 0))
        with self.serving():
            client = self.request(b'200')
            client.sendall(b'marker')
            self.assertEqual(client.recv(6), b'marker')
        self.check_exchange([cli.TOKEN, SECOND], [None, PEER, FINAL])

    def test_automatic_continuation_with_final_client_token(self):
        self.args.pop()
        self.server.steps = [cli.CHALLENGE, NEXT, cli.SUCCESS]
        self.steps[-1] = (0, SECOND, 0)
        with self.serving():
            self.request(b'200').close()
        self.check_exchange([cli.TOKEN, SECOND], [None, PEER], flags=0x800)

    def test_no_downgrade_redirect_malformed_input_or_early_success(self):
        replies = [cli.SUCCESS, cli.CHALLENGE, cli.CHALLENGE.replace(b'Negotiate', b'NTLM'),
                   NEXT.replace(b'407', b'302'), NEXT.replace(b'Negotiate', b'Negotiate %%'),
                   NEXT.replace(b'Negotiate', b'NTLM\r\nProxy-Authenticate: Negotiate'),
                   NEXT.replace(b'Content-Length:', b'Connection: close\r\nContent-Length:'),
                   NEXT.replace(b'Content-Length:', b'Content-Length: 3\r\nContent-Length:'),
                   NEXT.replace(base64.b64encode(PEER), base64.b64encode(b'NTLMSSP\0fake')),
                   OK.replace(b'X-Private', b'WWW-Authenticate')]
        self.steps = [(CONTINUE, cli.TOKEN, 0)] * len(replies)
        for reply in replies:
            self.server.steps = [cli.CHALLENGE, reply]
            self.rejected()
        self.assertEqual(len(self.inputs), len(replies))
        self.assertEqual(len(self.server.requests), 2 * len(replies))
        self.assertEqual(self.resolve.call_count, len(replies))
        self.assertEqual(self.dll.DeleteSecurityContext.call_count, len(replies))
        self.assertEqual(self.dll.FreeCredentialsHandle.call_count, len(replies))

    def test_no_token_sent_after_200_or_unverified_mutual_auth(self):
        for result in ((0, b'', 0), (0, SECOND, 2), (CONTINUE, SECOND, 0), (-1, b'', 0)):
            self.steps = [(CONTINUE, cli.TOKEN, 0), result]
            self.rejected()
        self.assertEqual(len(self.inputs), 8)
        self.assertEqual(len(self.server.requests), 8)
        self.assertFalse(self.server.relay)

    def test_no_retry_after_round_limit(self):
        self.steps = [(CONTINUE, cli.TOKEN, 0)] * 4
        self.server.steps = [cli.CHALLENGE, NEXT, NEXT, NEXT]
        self.rejected()
        self.check_exchange([cli.TOKEN] * 3, [None, PEER, PEER])

    def test_mutual_flag_cannot_open_another_login_path(self):
        args = ['pac-review', '--pac', str(self.file), '--url', 'https://' + cli.OWNER + '/',
                '--require-kerberos-mutual']
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            __main__.main(args)
        self.loader.assert_not_called()
        self.resolve.assert_not_called()
