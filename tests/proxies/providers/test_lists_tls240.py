"""Exercise real truncated HTTPS replies on loopback, with temporary provider identities."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ssl
import threading
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from tests.proxies.providers import test_exit_sample_tls as tls, test_sync240 as saved
from tests.proxies.own import test_provider228 as accounts


class Wire(httpx.BaseTransport):
    def __init__(self, url, context, port):
        self.original, self.port = url, port
        self.http = httpx.HTTPTransport(verify=context, trust_env=False, retries=0)

    def handle_request(self, request):
        assert str(request.url) == self.original
        request.url = request.url.copy_with(host='localhost', port=self.port)
        return self.http.handle_request(request)


class LiveLists(unittest.TestCase):
    setUp = saved.ResumeList.setUp
    open_desk = saved.ResumeList.open_desk
    respond = saved.ResumeList.respond
    restart = saved.ResumeList.restart
    call = saved.ResumeList.call
    connect = saved.ResumeList.connect
    private = saved.ResumeList.private

    def test_provider_suffixes_over_real_https_after_restart(self):
        ca = tls.issue('Local fixture only')
        leaf = tls._leaf_cert(ca, 'localhost')
        path = self.home / 'provider.pem'
        path.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_tls.load_cert_chain(path)
        trust = ssl.create_default_context(cadata=tls.pem(ca).decode())
        history = []

        class Reply(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                offset = 0 if 'range' not in self.headers else int(self.headers['range'][6:-1])
                history.append((self.headers.get('range'), self.headers.get('if-range')))
                self.send_response(206 if offset else 200)
                self.send_header('Accept-Ranges', 'bytes')
                self.send_header('ETag', saved.TAG)
                self.send_header('Content-Length', str(len(data) - offset))
                if offset:
                    self.send_header('Content-Range', f'bytes {offset}-{len(data)-1}/{len(data)}')
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(data[offset:cut if not offset else None])
                self.close_connection = True

        server = ThreadingHTTPServer(('127.0.0.1', 0), Reply)
        server.socket = server_tls.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for label, url, data, cut in (
            ('proxycheap', provider_lists.CHEAP_LIST, saved.CHEAP, saved.CUT),
            ('proxyseller', provider_lists.SELLER_BASE + saved.seller.KEY + '/proxy/list', saved.SELLER, 255),
        ):
            with self.subTest(provider=label):
                history.clear()
                if label == 'proxycheap':
                    self.connect()
                else:
                    self.restart()
                    accounts.EncryptedRefresh.connect(self, label)
                for i in range(2):
                    wire = Wire(url, trust, server.server_port)
                    self.desk.sync.transport = wire
                    self.addCleanup(wire.http.close)
                    if i == 0:
                        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
                            self.call('refresh')
                        self.private()
                        self.restart()
                        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
                    else:
                        reply = self.call('refresh')
                        if 'ticket' in reply:
                            reply = self.call('apply', ticket=reply['ticket'], confirm=True)
                        self.assertEqual(reply['count'], 2)
                self.assertEqual(history, [(None, None), (f'bytes={cut}-', saved.TAG)])
                self.private()
