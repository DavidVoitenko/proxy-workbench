"""Synthetic two-page sub-user list over a real loopback TLS socket."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import ssl
import threading
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import iproyal_residential as service
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_royal241 as seed


class TLS(unittest.TestCase):
    setUp = seed.Adapter.setUp
    open_desk = seed.Adapter.open_desk
    call = seed.Adapter.call
    respond = seed.Adapter.respond

    def test_receives_two_full_pages_and_fails_closed_on_a_torn_refresh(self):
        ca = tls.issue('Private test issuer')
        leaf = tls._leaf_cert(ca, 'localhost')
        path = self.home / 'test.pem'
        path.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)
        trust = ssl.create_default_context(cadata=tls.pem(ca).decode())
        calls = []

        class Reply(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                calls.append((self.path, self.headers.get('Cookie'), self.headers.get('Authorization') ==
                              'Bearer ' + seed.TOKEN))
                number = 1 if len(calls) % 2 else 2
                doc = seed.page(seed.row(number), total=2, number=number, size=1,
                                links={'next': 'https://unused.invalid/secret'})
                data = json.dumps(doc).encode()
                self.send_response(200)
                self.send_header('Set-Cookie', 'local=private')
                self.send_header('Content-Length', str(len(data)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(data if len(calls) < 4 else data[:-8])
                self.close_connection = True

        server = ThreadingHTTPServer(('127.0.0.1', 0), Reply)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        class Wire(httpx.HTTPTransport):
            def handle_request(self, request):
                if str(request.url).split('?')[0] != service.LIST:
                    raise AssertionError('wrong origin')
                request.url = request.url.copy_with(host='localhost', port=server.server_port)
                return super().handle_request(request)

        self.desk.sync.transport = Wire(verify=trust, trust_env=False)
        preview = self.call('preview', key=seed.TOKEN, protocol='http')
        self.assertEqual(preview['added'], 2)
        self.assertEqual(self.call('connect', ticket=preview['ticket'], confirm=True)['count'], 2)
        old = self.desk.listing()['items']
        self.desk.sync.transport = Wire(verify=trust, trust_env=False)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.assertEqual(old, self.desk.listing()['items'])
        self.assertEqual(calls, [(f'/v1/residential-subusers?page={n}&per_page=20', None, True)
                                 for n in (1, 2, 1, 2)])
