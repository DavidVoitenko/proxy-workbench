"""Authenticated Desktop refresh after a truncated loopback HTTPS response."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import ssl
import threading
import unittest

import httpx

from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_oxy246 as oxy
from tests.proxies.providers.test_oxy_resume157 import DATA, FIRST, FULL, RANGE, TAG, TORN, encode


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    setUp = oxy.browser.PersonalBrowser.setUp

    def test_encrypted_refresh_reads_only_suffix_and_waits_for_apply(self):
        from playwright.sync_api import expect

        ca = tls.issue('Loopback only')
        leaf = tls._leaf_cert(ca, 'localhost')
        path = self.home / 'fixture.pem'
        path.write_bytes(tls.pem(leaf) + tls.private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(path)
        trust = ssl.create_default_context(cadata=tls.pem(ca).decode())
        calls = []
        documents = [encode(oxy.index()), encode([oxy.row()]), encode(oxy.index(3)), DATA,
                     encode(oxy.index(3)), DATA]

        class Reply(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                accepted = (self.headers.get('Host') == 'api.oxylabs.io'
                            and self.headers.get('Authorization') == oxy.BASIC
                            and not any(k in self.headers for k in ('Cookie', 'Referer', 'Proxy-Authorization')))
                calls.append((self.path if accepted else 'bad', (self.headers.get('Range'), self.headers.get('If-Range'))))
                data = documents.pop(0)
                offset = FIRST if len(calls) == 6 else 0
                self.send_response(206 if offset else 200)
                self.send_header('Set-Cookie', 'private=ignored; Path=/')
                self.send_header('Content-Length', str(len(data) - offset))
                self.send_header('ETag', TAG if data == DATA else '"index"')
                self.send_header('Accept-Ranges', 'bytes')
                if offset:
                    self.send_header('Content-Range', f'bytes {offset}-{len(data) - 1}/{len(data)}')
                self.end_headers()
                self.wfile.write(data[offset:TORN if len(calls) == 4 else None])

        server = ThreadingHTTPServer(('127.0.0.1', 0), Reply)
        server.socket = context.wrap_socket(server.socket, server_side=True)
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        class Wire(httpx.HTTPTransport):
            def handle_request(self, request):
                if str(request.url) not in ['https://api.oxylabs.io' + path for path in oxy.PATHS]:
                    raise AssertionError('wrong destination')
                request.url = request.url.copy_with(host='localhost', port=server.server_port)
                return super().handle_request(request)

        wire = Wire(verify=trust, trust_env=False)
        self.addCleanup(wire.close)
        desk = self.server.app.personal
        desk.sync.transport = wire

        def post(action, code=200, **args):
            response = self.server.client.post('/api/personal/' + action, json=args)
            self.assertEqual(response.status_code, code)
            oxy.private(self, response.text)
            return response.json()

        post('vault-create', password=oxy.PHRASE, confirm=True)
        account = dict(source='oxylabs', storage='file')
        preview = post('provider-preview', **account, **oxy.FORM)
        post('provider-connect', **account, ticket=preview['ticket'], confirm=True)
        self.assertEqual(post('provider-refresh', 400, **account)['code'], 'provider_unavailable')
        post('vault-lock')
        post('vault-unlock', password=oxy.PHRASE)
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=oxylabs])').select_option('oxylabs')
        panel.locator('select:has(option[value=file])').select_option('file')
        panel.get_by_role('button', name='Refresh Oxylabs').click()
        expect(panel).to_contain_text('added 2')
        oxy.private(self, self.page.content())
        self.assertEqual(len(desk.listing()['items']), 1)
        self.page.once('dialog', lambda dialog: dialog.accept())
        panel.get_by_role('button', name='Apply changes').click()
        expect(panel).to_contain_text('Managed entries 3')
        self.assertEqual(len(desk.listing()['items']), 3)
        self.assertEqual(calls, list(zip(oxy.PATHS * 3, [FULL] * 5 + [RANGE], strict=True)))
