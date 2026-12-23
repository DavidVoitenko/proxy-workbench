"""Private invite checks in Chrome against a disposable loopback TLS listener."""
import json
import os
import secrets
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import server as vpn_subscription
from tests.vpn import test_subscription_client151 as fixture


class Recipient(unittest.TestCase):
    setUp = fixture.SubscriptionClient.setUp
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    record = fixture.SubscriptionClient.record
    compose = fixture.SubscriptionClient.compose

    def issue(self, kind):
        return self.post('invite', **dict(self.options, format=kind, include_credentials=True,
                                          confirm_credentials=True), confirm_share=True)

    def test_interrupted_claim_keeps_first_snapshot_and_one_retry(self):
        issued = self.issue('clash')
        key = issued['grant']['id']
        headers = {'Origin': self.tls.origin}
        body = dict(ticket=issued['invitation'].split('#')[1], retry_key=secrets.token_hex(32))

        def claim():
            return self.remote.post('/claim', headers=headers, json=body)

        first = claim().json()
        self.assertEqual(self.preview.subscriptions.status()['served'][0]['grant']['uses'], 0)
        self.compose(key, 0, [1], 1)
        self.assertTrue(claim().json() == first)
        self.assertIsNone(self.preview.share._claims[key].snapshot)
        self.assertEqual(claim().status_code, 404)
        self.assertEqual(self.remote.get(first['url'], headers={'X-PWB-Invite-Check': '1'}).status_code, 409)
        # The imported subscription can still refresh under the live owner policy.
        updated = self.remote.get(first['url'])
        self.assertEqual(len(updated.json()['proxies']), 1)
        self.assertTrue(updated.headers['etag'] != first['snapshot']['profile'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_checked_bytes_only_and_cancellation(self):
        from playwright.sync_api import sync_playwright, expect
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', is_mobile=True, has_touch=True, service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/') else r.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        check, handoff, copy = (page.locator('#' + name) for name in ('check', 'open', 'copy'))
        errors, downloads = [], []
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        page.on('download', lambda d: downloads.append(d.suggested_filename))

        def locked():
            expect(handoff).to_be_disabled()
            expect(copy).to_be_disabled()
            expect(page.locator('#startup')).to_be_hidden()

        def activate(kind):
            issued = self.issue(kind)
            page.goto(issued['invitation'])
            with page.expect_response('**/invite/received') as received, page.expect_response('**/claim') as claim:
                page.locator('#claim').click()
            self.assertEqual(received.value.status, 204)
            key = issued['grant']['id']
            self.assertIsNone(self.preview.share._claims[key].snapshot)
            locked()
            return key, claim.value.json()

        key, claim = activate('clash')
        handler = self.preview.share._server.RequestHandlerClass
        original = handler._reply
        mode = 'normal'

        def substitute(request, status, body=b'', mime=None, **options):
            if status == 200 and mode != 'normal':
                if mode == 'oversized':
                    body = b'x' * (1024 * 1024 + 1)
                elif mode == 'truncated':
                    request.close_connection = request._reply_started = True
                    request.send_response_only(200)
                    request.send_header('Content-Length', str(len(body)))
                    request.send_header('Content-Type', mime)
                    request.send_header('ETag', options['tag'])
                    request.send_header('Connection', 'close')
                    request.end_headers()
                    request.wfile.write(body[:5])
                    return False
                elif mode == 'missing':
                    options['tag'] = None
                else:
                    body = b' ' + body[1:]
                    if mode == 'retagged':
                        token = request.path.rsplit('/', 1)[-1]
                        options['tag'] = vpn_subscription._entity_tag(token, 'clash', body)
            return original(request, status, body, mime, **options)

        self.enterContext(patch.object(handler, '_reply', substitute))
        check.click()
        expect(handoff).to_be_enabled()
        expect(copy).to_be_enabled()
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'waiting')
        private = ['pwg_', 'inv_', 'fixture-password-', 'fixture-login-',
                   *[tag.strip('"') for tag in claim['snapshot'].values()]]
        self.assertFalse(any(value in page.content() + json.dumps(self.post('status')) for value in private))
        self.assertTrue(page.evaluate('!history.state && !localStorage.length && !sessionStorage.length'))
        mode = 'altered'
        page.locator('#startup summary').click()
        page.once('dialog', lambda d: d.accept())
        page.locator('#download').click()
        expect(page.locator('#fileStatus')).to_contain_text('Could not download')
        for mode in ('altered', 'retagged', 'truncated', 'missing', 'oversized'):
            with self.subTest(case=mode):
                with page.expect_response('**/sub/*') as response:
                    check.click()
                self.assertEqual(response.value.request.headers.get('x-pwb-invite-check'), '1')
                expect(check).to_be_enabled()
                expect(page.locator('#status')).to_contain_text('Could not verify')
                locked()

        mode = 'normal'
        check.click()
        expect(handoff).to_be_enabled()
        self.compose(key, 0, [1], 1)
        page.select_option('#language', 'ru')
        check.click()
        expect(page.locator('#status')).to_contain_text('Не удалось сверить')
        locked()
        key, _ = activate('sing-box')
        check.click()
        expect(handoff).to_be_enabled()
        expect(handoff).to_have_text('Open in sing-box')
        # A late response cannot restore the cleared handoff or a previous success.
        pending = []
        page.route('**/sub/*', lambda route: pending.append(route), times=1)
        with page.expect_request('**/sub/*'):
            check.click()
        locked()
        page.locator('#clear').click()
        pending[0].abort()
        expect(page.locator('#actions')).to_be_hidden()
        expect(page.locator('#status')).to_contain_text('cleared')
        locked()
        self.assertFalse(downloads or errors)
