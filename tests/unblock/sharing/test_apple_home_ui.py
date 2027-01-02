"""Chrome against the shipped desktop window with an offline service and synthetic inputs."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from proxy_workbench.unblock.sharing import apple_actions
from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class AppleWindow(unittest.TestCase):
    route = ui.Desktop.route
    open = ui.Desktop.open
    until = ui.Desktop.until
    home = ui.Desktop.home
    way = ui.Desktop.way

    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.folder)
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = os.environ.get('PROXY_WORKBENCH_TEST_CHROME_PATH')
        args = ['--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        if chrome:
            args.extend(['--single-process', '--disable-gpu'])  # No Mach port registration in a sandbox.
        self.browser = playwright.chromium.launch(channel=None if chrome else 'chrome', executable_path=chrome,
                                                  headless=True, args=args)
        self.addCleanup(self.browser.close)

    def test_desktop(self):
        self.picker(1440, 'en')

    def test_narrow(self):
        self.picker(390, 'ru')

    def picker(self, width, lang):
        from playwright.sync_api import expect
        result = dict(ok=True, **apple_actions.apple_options(mock.Mock(folder=self.folder)))
        with self.browser.new_context(locale=lang, viewport=dict(width=width, height=890),
                                      service_workers='block') as context:
            self.stub = ui.Stub()
            self.stub.replies['share.apple'] = dict(result, devices=['Tablet'] if lang == 'ru' else [])
            reply = dict(ok=True, delivery='sample', address='https://127.0.0.1:8000',
                         qr_svg=ui.QR, seconds=300, fingerprint='1a' * 32)
            self.stub.replies['share.apple_wifi'] = self.stub.replies['share.apple_ikev2'] = reply
            context.route('**/*', self.route)
            context.add_init_script(f"if (location.hostname === '127.0.0.1') localStorage.setItem('proxy-workbench-lang','{lang}')")
            context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
                value: {writeText: async value => { window.fixtureCopy = value; }}});""")
            self.page = context.new_page()
            self.page.set_default_timeout(10000)
            failures = []
            self.page.on('pageerror', lambda error: failures.append(str(error)))
            self.home()
            self.way('phone')
            self.assertNotIn('share.apple', self.stub.actions())
            self.page.locator('#ob-phone-os-ios').click()
            box = self.page.locator('#ob-apple')
            expect(box).to_be_visible()
            road = self.page.locator('#ob-road-ios')
            expect(road.locator('#ob-apple')).to_have_count(1)
            expect(road.locator('#ob-apple-manual')).to_be_visible()
            for method in ('free', 'wifi'):
                expect(road.locator('#ob-ios-' + method)).to_be_hidden()
            road.locator('#ob-apple-manual').click()
            for method in ('free', 'wifi'):
                expect(road.locator('#ob-ios-' + method)).to_be_visible()
            expect(box.locator('#ob-apple-copy')).to_be_enabled()
            expect(self.page.locator('#ob-phone-os-ios')).to_contain_text(
                'iPhone и Apple TV' if lang == 'ru' else 'iPhone and Apple TV')
            self.assertNotIn('share.apple_wifi', self.stub.actions())
            if lang == 'ru':
                expect(box.locator('#ob-apple-device')).to_have_value('Tablet')
                box.locator('#ob-apple-own button').click()
                expect(box.locator('#ob-apple-private img')).to_be_visible()
                self.assertIn(dict(action='share.apple_ikev2', device='Tablet'), self.stub.calls)
                self.stub.replies['share.apple_close'] = dict(ok=False, code='timeout')
                box.locator('#ob-apple-cancel').click()
                expect(box.locator('#ob-apple-status')).to_contain_text('Не удалось отменить')
                self.stub.replies['share.apple_close'] = dict(ok=True, state='closed')
                box.locator('#ob-apple-cancel').click()
                expect(box.locator('#ob-apple-status')).to_have_text('Выдача отменена.')
            else:
                box.locator('[data-apple=own]').click()
                upload = box.locator('#ob-apple-file')
                expect(upload).to_be_visible()
                upload.set_input_files(dict(name='sample.mobileconfig', mimeType='application/xml', buffer=b'<plist/>'))
                box.locator('#ob-apple-own button').click()
                expect(box.locator('#ob-apple-private img')).to_be_visible()
                self.assertIn(dict(action='share.apple_ikev2', profile='<plist/>'), self.stub.calls)
                self.stub.state['tools']['apple'] = dict(delivery='sample', running=False, state='delivered')
                expect(box.locator('#ob-apple-status')).to_contain_text('Profile sent')
                expect(box.locator('#ob-apple-private img')).to_have_count(0)
                self.stub.state['tools'].pop('apple')
            box.locator('[data-apple=auto]').click()
            qr = box.locator('#ob-apple-public img')
            expect(qr).to_be_visible()
            self.assertTrue(qr.evaluate('image => image.complete && image.naturalWidth > 0'))
            box.locator('#ob-apple-copy').click()
            self.assertEqual(result['url'], self.page.evaluate('window.fixtureCopy'))
            suffix = '.ru.html' if lang == 'ru' else '.html'
            for link, guide in [('guide', 'apple-tv'), ('shortcuts', 'iphone-auto-vpn')]:
                expect(box.locator('#ob-apple-' + link)).to_have_attribute(
                    'href', 'https://proxyworkbench.com/start/' + guide + suffix)
            self.assert_fits(box, width)
            box.locator('[data-apple=wifi]').click()
            expect(qr).to_be_hidden()
            self.assert_fits(box, width)
            expect(box.locator('#ob-apple-direct')).not_to_be_checked()
            box.locator('#ob-apple-ssid').fill('Example')
            password = box.locator('#ob-apple-password')
            password.fill('sample-wifi')
            box.locator('#ob-apple-wifi button').click()
            expect(box.locator('#ob-apple-private img')).to_be_visible()
            self.assert_fits(box, width)
            expect(password).to_have_value('')
            self.assertFalse(next(body['direct'] for body in self.stub.calls if body['action'] == 'share.apple_wifi'))
            with self.page.expect_response(lambda response: response.url == self.url + 'api/unblock' and
                                           response.request.post_data_json['action'] == 'share.apple_close'):
                self.page.locator('#ob-phone-os-tv').click()
            expect(box.locator('#ob-apple-private img')).to_have_count(0)
            expect(qr).to_have_count(0)
            expect(box.locator('#ob-apple-device option')).to_have_count(0)
            self.assertEqual([], self.stub.refused)
            self.assertFalse({'start', 'auto.start', 'share.wifi', 'share.find'} & set(self.stub.actions()))
            self.assertEqual([], failures)

    def assert_fits(self, box, width):
        self.assertTrue(box.evaluate('node => node.scrollWidth <= node.clientWidth + 1'))
        self.assertLessEqual(box.bounding_box()['x'] + box.bounding_box()['width'], width + 1)
