"""One-time invite in an isolated Chrome profile against the real loopback TLS share."""
import json
import os
import unittest

from tests.proxies.own import test_country_export_flow134 as countries
from tests.vpn import test_subscription_client151 as fixture


class Invitation(unittest.TestCase):
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    record = fixture.SubscriptionClient.record
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    setUp = fixture.SubscriptionClient.setUp

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_explicit_download_from_checked_android_invitation(self):
        from playwright.sync_api import sync_playwright, expect
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block', accept_downloads=True,
                                     is_mobile=True, has_touch=True, viewport={'width': 390, 'height': 850})
        self.addCleanup(context.close)
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/') else r.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        page.clock.install()
        page.add_init_script("""{
          const revoke = URL.revokeObjectURL;
          window.released = 0;
          URL.revokeObjectURL = url => { revoke(url); window.released++; };
        }""")
        errors, downloads, requests = [], [], []
        page.on('pageerror', lambda e: errors.append(type(e).__name__))
        page.on('download', lambda d: downloads.append(d.suggested_filename))
        page.on('request', lambda r: requests.append(r) if '/sub/' in r.url else None)
        section = page.locator('#startup')
        button = page.locator('#download')

        def check(**settings):
            issued = self.post('invite', **dict(self.options, **settings), confirm_share=True)
            # Reuse the same tab, after expiry and while a previous claim is live.
            previous = len(requests)
            page.goto(issued['invitation'])
            expect(page.locator('#claim')).to_be_enabled()
            expect(page.locator('#claim')).to_be_visible()
            expect(page.locator('#actions')).to_be_hidden()
            self.assertTrue(page.url == self.tls.origin + '/invite')
            self.assertEqual(len(requests), previous)
            page.locator('#claim').click()
            expect(page.locator('#check')).to_be_visible()
            expect(section).to_be_hidden()
            page.locator('#check').click()
            expect(page.locator('#status')).to_have_text('The subscription profile is available.')
            return issued['grant']['id']

        key = check(include_credentials=True, confirm_credentials=True)
        expect(section).to_be_visible()
        page.select_option('#platform', 'ios')
        expect(section).to_be_hidden()
        page.select_option('#platform', 'android')
        page.select_option('#client', 'manual')
        expect(section).to_be_hidden()
        page.select_option('#client', 'clash')
        section.locator('summary').click()
        expect(section).to_contain_text('cached exits may still work')
        button.evaluate('(button) => button.click()')
        page.once('dialog', lambda d: d.dismiss())
        button.click()
        self.assertEqual(len(requests), 1)
        self.assertNotIn('x-pwb-mihomo-profile', requests[0].headers)
        self.assertFalse(downloads)

        page.select_option('#language', 'ru')
        expect(section).to_contain_text('секретная ссылка')
        dialogs = []
        page.once('dialog', lambda d: (dialogs.append(d.message), d.accept()))
        with page.expect_download() as downloaded:
            button.click()
        self.assertIn('Отзыв остановит обновления', dialogs[0])
        self.assertEqual(len(requests), 2)
        request = requests[-1]
        self.assertEqual(request.method, 'GET')
        for field in ('x-pwb-invite-check', 'x-pwb-mihomo-profile'):
            self.assertEqual(request.headers[field], '1')
        self.assertNotIn('referer', request.headers)
        self.assertEqual(downloads, ['pwb-device.yaml'])
        self.assertTrue(downloaded.value.url.startswith('blob:'))
        file = downloaded.value.path().read_bytes()
        profile = json.loads(file)
        self.assertNotIn('proxies', profile)
        self.assertNotIn(b'fixture-password-', file)
        self.assertTrue(profile['proxy-providers']['Approved']['url'] == request.url)
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'waiting')
        self.assertTrue(page.url == self.tls.origin + '/invite')
        self.assertFalse(any(value in page.content() for value in ('pwg_', 'inv_', 'blob:')))
        self.assertIsNone(page.evaluate('history.state'))
        page.clock.fast_forward(1100)
        self.assertEqual(page.evaluate('released'), 1)

        # A plain Clash response can carry passwords. Refuse it even with valid metadata.
        def drop_header(route):
            headers = dict(route.request.headers)
            del headers['x-pwb-mihomo-profile']
            route.continue_(headers=headers)

        page.route('**/sub/*', drop_header, times=1)
        page.once('dialog', lambda d: d.accept())
        button.click()
        expect(page.locator('#fileStatus')).to_contain_text('Не удалось скачать')
        self.assertEqual(downloads, ['pwb-device.yaml'])
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'waiting')
        page.clock.fast_forward(60001)
        expect(section).to_be_hidden()
        expect(page.locator('#actions')).to_be_hidden()
        expect(page.locator('#fileStatus')).to_be_empty()

        for settings in ({'country_routes': countries.ROUTES}, {'format': 'sing-box'}):
            check(**settings)
            expect(section).to_be_hidden()
        self.assertFalse(errors)
