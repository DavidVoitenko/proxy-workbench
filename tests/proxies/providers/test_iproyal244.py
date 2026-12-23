"""One read-only Residential recovery inside the current Desktop action."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import ssl
import threading
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import iproyal_residential as service, lists as provider_lists
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.proxies.own import test_royal241 as seed


TAG = '"first-revision"'


def document(n, total=2, **fields):
    return seed.page(seed.row(n, **fields), number=n, total=total, size=1)


def tagged(n=1, total=2, tag=TAG, **headers):
    return httpx.Response(200, json=document(n, total), headers={'ETag': tag, **headers})


def unchanged(tag=TAG, **headers):
    return httpx.Response(304, headers={'ETag': tag, **headers})


class Recovery(unittest.TestCase):
    setUp = seed.Adapter.setUp
    open_desk = seed.Adapter.open_desk
    call = seed.Adapter.call
    connect = seed.Adapter.connect

    def respond(self, request):
        if not self.calls:
            self.conditions = []
        self.conditions.append(request.headers.get('if-none-match'))
        self.assertNotIn('range', request.headers)
        return seed.Adapter.respond(self, request)

    def failed(self, code, *replies):
        old = self.desk.listing()['items']
        self.calls.clear()
        self.pages.extend(replies)
        with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
            self.call('refresh')
        self.assertFalse(self.pages)
        self.assertEqual(self.desk.listing()['items'], old)

    def test_all_prefix_pages_checked_after_tail_and_review_still_required(self):
        self.connect()
        old = self.desk.listing()['items']
        self.calls.clear()
        second = '"second-revision"'
        self.pages.extend([
            httpx.Response(200, json=document(1, 4, password=seed.SECRET + 'new'), headers={'etag': TAG}),
            tagged(2, 4, second), httpx.ReadTimeout('fixture'), document(3, 4, traffic_available=0),
            document(4, 4), unchanged(), unchanged(second)])
        review = self.call('refresh')
        self.assertEqual(self.calls, [1, 2, 3, 3, 4, 1, 2])
        self.assertEqual(self.conditions, [None] * 5 + [TAG, second])
        self.assertEqual(review['residential'], {'count': 3, 'empty': 1})
        self.assertEqual(review['review_counts']['password_only'], 1)
        self.assertEqual(old, self.desk.listing()['items'])
        self.assertEqual(self.call('apply', confirm=True, ticket=review['ticket'])['count'], 3)

    def test_absent_unsafe_or_incomplete_validators_never_authorize_retry(self):
        self.connect()
        for first in (document(1), tagged(tag='W/"weak"'), tagged(**{'cache-control': 'no-store'}),
                      tagged(vary='*'), *(tagged(tag=f'"{s}"') for s in
                                          (seed.TOKEN, seed.NAME + '1', seed.SECRET + '1', seed.HASH + '1'))):
            self.failed('provider_unavailable', first, httpx.ReadError('fixture'))
            self.assertEqual(self.calls, [1, 2])
        self.failed('provider_unavailable', tagged(total=3), document(2, 3), httpx.ReadError('fixture'))
        self.assertEqual(self.calls, [1, 2, 3])
        self.failed('provider_format', tagged(tag=f'"{seed.SECRET}2"'), httpx.ReadError('fixture'), document(2))
        self.assertEqual(self.conditions, [None] * 3)

    def test_changed_partial_or_unconfirmed_prefix_rejects_the_entire_result(self):
        self.connect()
        for response in (tagged(tag='"changed"'), httpx.Response(412), httpx.Response(304), unchanged('"other"'),
                         unchanged('W/' + TAG), unchanged(**{'content-length': '4'}),
                         unchanged(**{'content-range': 'bytes 0-4/7'}), unchanged(**{'cache-control': 'no-store'}),
                         httpx.Response(304, headers={'ETag': TAG}, content=b'not empty')):
            self.failed('provider_format', tagged(), httpx.ReadError('fixture'), document(2), response)
            self.assertEqual(self.conditions, [None, None, None, TAG])
        self.pages.append(seed.page(seed.row(1)))
        self.assertEqual(self.call('refresh')['unchanged'], 1)
        self.assertIsNone(self.conditions[-1])

    def test_rate_auth_and_invalid_rows_end_recovery(self):
        self.connect()
        self.failed('provider_key', tagged(), httpx.ReadError('fixture'), httpx.Response(401))
        self.failed('provider_format', tagged(), httpx.ReadError('fixture'), document(2, hash=seed.HASH + '1'))
        self.failed('provider_rate', tagged(), httpx.ReadError('fixture'), document(2),
                    httpx.Response(503, headers={'Retry-After': '3601'}))
        self.assertEqual(self.calls, [1, 2, 2, 1])
        self.failed('provider_rate')
        self.assertFalse(self.calls)

    def test_auth_failure_is_final_even_if_the_response_fails_to_close(self):
        class Denied(httpx.SyncByteStream):
            def close(self):
                raise httpx.ReadError('fixture')

        self.connect()
        self.failed('provider_key', tagged(), httpx.Response(401, stream=Denied()))
        self.assertEqual(self.calls, [1, 2])

    def test_cancellation_before_retry_never_sends_another_request(self):
        self.pages.extend([tagged(), httpx.ReadError('fixture')])
        with self.assertRaisesRegex(personal.PersonalError, '^unavailable$'):
            service.residential(service.credentials(seed.TOKEN, 'http'), cancelled=lambda: len(self.calls) == 2,
                                transport=httpx.MockTransport(self.respond))
        self.assertEqual(self.calls, [1, 2])

    def test_retry_shares_request_and_byte_limits(self):
        class Torn(httpx.SyncByteStream):
            def __iter__(self):
                yield b' ' * (provider_lists._LIMIT - len(tagged().content) - 1)
                raise httpx.ReadError('fixture')

        self.connect()
        self.failed('provider_unavailable', tagged(), httpx.ReadError('fixture'), httpx.ReadError('fixture'))
        self.assertEqual(self.calls, [1, 2, 2])
        self.failed('provider_unavailable', tagged(total=50), httpx.ReadError('fixture'))
        self.assertEqual(self.calls, [1, 2])
        self.failed('provider_limit', tagged(), httpx.Response(200, stream=Torn()), document(2))
        self.assertEqual(self.calls, [1, 2, 2])

    def test_real_loopback_https_discards_torn_body_and_cookies(self):
        ca = tls.issue('Local test issuer')
        leaf = tls._leaf_cert(ca, 'localhost')
        path = self.home / 'local.pem'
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
                calls.append((self.path, self.headers.get('If-None-Match'), self.headers.get('Cookie'),
                              self.headers.get('Authorization') == 'Bearer ' + seed.TOKEN))
                n = 1 if len(calls) in (1, 4) else 2
                raw = json.dumps(document(n)).encode()
                self.send_response(304 if len(calls) == 4 else 200)
                self.send_header('ETag', TAG if n == 1 else '"tail"')
                self.send_header('Set-Cookie', 'local=private')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if len(calls) < 4:
                    self.wfile.write(raw[:-7] if len(calls) == 2 else raw)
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
                    raise AssertionError('unexpected URL')
                request.url = request.url.copy_with(host='localhost', port=server.server_port)
                return super().handle_request(request)

        self.desk.sync.transport = Wire(verify=trust, trust_env=False)
        preview = self.call('preview', key=seed.TOKEN, protocol='socks5')
        self.assertFalse(self.desk.listing()['items'])
        self.assertEqual(self.call('connect', ticket=preview['ticket'], confirm=True)['count'], 2)
        self.assertEqual(calls, [(f'/v1/residential-subusers?page={n}&per_page=20', tag, None, True)
                                 for n, tag in [(1, None), (2, None), (2, None), (1, TAG)]])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
class Browser(unittest.TestCase):
    setUp = seed.Browser.setUp
    respond = Recovery.respond

    def test_preview_recovers_but_waits_for_connect(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        desk.sync.transport = httpx.MockTransport(self.respond)
        self.calls = []
        self.pages = [tagged(), httpx.ReadError('fixture'), document(2, traffic_available=0), unchanged()]
        panel = self.page.locator('#personal-providers')
        panel.get_by_role('button', name='Providers · Webshare').click()
        panel.locator('select:has(option[value=iproyalresi])').select_option('iproyalresi')
        panel.get_by_label('IPRoyal Residential API token').fill(seed.TOKEN)
        panel.get_by_label('Protocol for imported sub-users').select_option('http')
        panel.get_by_role('button', name='Preview list').click()
        expect(panel).to_contain_text('Without traffic · 1')
        self.assertFalse(desk.listing()['items'])
        panel.get_by_role('button', name='Connect and import').click()
        expect(panel.get_by_role('button', name='Refresh IPRoyal Residential')).to_be_visible()
        self.assertEqual(len(desk.listing()['items']), 1)
        seed.redacted(self, panel.inner_text())
        self.assertEqual(self.calls, [1, 2, 2, 1])
        self.assertEqual(self.conditions, [None, None, None, TAG])
