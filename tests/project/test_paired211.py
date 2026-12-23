"""Stop a stalled private transfer without navigating away from the HTTPS invite."""
from contextlib import contextmanager
import json
import os
from threading import Event
import unittest
from unittest.mock import patch

from tests.vpn.sharing import test_recipient207 as fixture


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class StalledInvite(unittest.TestCase):
    start = fixture.Recipient.start
    grant = fixture.Recipient.grant
    post = fixture.Recipient.post
    record = fixture.Recipient.record
    issue = fixture.Recipient.issue

    def setUp(self):
        from playwright.sync_api import sync_playwright
        fixture.Recipient.setUp(self)
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        self.context = chrome.new_context(locale='ru-RU', is_mobile=True, has_touch=True, service_workers='block',
                                          viewport={'width': 390, 'height': 850})
        self.addCleanup(self.context.close)
        self.context.set_default_timeout(6000)
        self.context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/') else r.abort())
        self.page = self.context.new_page()
        self.page.clock.install()
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(type(e).__name__))

    @contextmanager
    def stalled_body(self, claim=False):
        """Keep the original headers and socket open until the browser has stopped waiting."""
        handler = self.preview.share._server.RequestHandlerClass
        name = '_send' if claim else '_reply'
        original = getattr(handler, name)
        release = Event()
        bodies = []

        def stall(request, status, body=b'', mime=None, **options):
            if status != 200 or not request.path.startswith('/claim' if claim else '/sub/'):
                return original(request, status, body, mime, **options)
            write = request.wfile.write

            def partial(data):
                if data != body:
                    return write(data)
                bodies.append(body)
                write(data[:3])
                if not release.wait(10):
                    raise TimeoutError
                return 3 + write(data[3:])

            with patch.object(request.wfile, 'write', partial):
                return original(request, status, body, mime, **options)

        with patch.object(handler, name, stall):
            try:
                yield bodies
            finally:
                release.set()

    def test_stalled_claim_is_recovered_only_in_original_tab_and_check_restarts(self):
        from playwright.sync_api import expect
        issued = self.issue('sing-box')
        key = issued['grant']['id']
        page = self.page
        claims = []
        page.on('request', lambda r: claims.append(r.post_data_json) if r.url.endswith('/claim') else None)
        page.goto(issued['invitation'])
        page.select_option('#platform', 'ios')
        stop = page.locator('#stopWait')
        with self.stalled_body(claim=True) as bodies:
            with page.expect_response('**/claim'):
                page.locator('#claim').click()
            page.clock.fast_forward(9000)
            page.get_by_role('button', name='Остановить ожидание').click()
            expect(page.locator('#claim')).to_have_text('Повторить активацию')
            expect(page.locator('#status')).to_contain_text('Сервер уже мог принять')
            expect(page.locator('#actions')).to_be_hidden()
            expect(stop).to_be_hidden()
            self.assertEqual(len(claims), 1)
            grant = self.preview.share._claims[key]
        first = json.loads(bodies[0])
        other = self.context.new_page()
        other.goto(issued['invitation'])
        with other.expect_response('**/claim') as refused:
            other.locator('#claim').click()
        self.assertEqual(refused.value.status, 404)
        expect(other.locator('#setup')).to_be_hidden()
        expect(other.locator('#actions')).to_be_hidden()
        page.bring_to_front()
        page.select_option('#language', 'en')
        with page.expect_response('**/claim') as recovered:
            page.get_by_role('button', name='Retry activation').click()
        self.assertTrue(recovered.value.json() == first)
        self.assertEqual(len(claims), 2)
        self.assertTrue(claims[0] == claims[1])
        self.assertIs(grant, self.preview.share._claims[key])
        self.assertFalse(any(value in page.content() for value in (*claims[0].values(), first['url'])))
        self.assertTrue(page.evaluate('!history.state && !localStorage.length && !sessionStorage.length'))
        with self.stalled_body():
            with page.expect_response('**/sub/*'):
                page.locator('#check').click()
            page.get_by_role('button', name='Stop waiting').click()
            expect(page.locator('#status')).to_contain_text('Check stopped')
            expect(page.locator('#copy')).to_be_disabled()
            expect(page.locator('#open')).to_be_disabled()
        with page.expect_response('**/sub/*') as checked:
            page.locator('#check').click()
        self.assertTrue(checked.value.url == first['url'])
        expect(page.locator('#open')).to_be_enabled()
        expect(page.locator('#open')).to_have_text('Open in sing-box')
        page.clock.fast_forward(51001)
        expect(page.locator('#actions')).to_be_hidden()
        self.assertFalse(self.errors)

    def test_stopped_android_file_requires_a_new_confirmed_download(self):
        from playwright.sync_api import expect
        page = self.page
        downloads = []
        page.on('download', lambda d: downloads.append(d.suggested_filename))
        page.goto(self.issue('clash')['invitation'])
        page.select_option('#platform', 'android')
        page.locator('#claim').click()
        page.locator('#check').click()
        page.locator('#startup summary').click()
        with self.stalled_body():
            page.once('dialog', lambda d: d.accept())
            with page.expect_response('**/sub/*'):
                page.locator('#download').click()
            page.locator('#stopWait').click()
            expect(page.locator('#fileStatus')).to_contain_text('Загрузка остановлена')
            expect(page.locator('#download')).to_be_enabled()
        page.once('dialog', lambda d: d.dismiss())
        page.locator('#download').click()
        self.assertFalse(downloads)
        page.once('dialog', lambda d: d.accept())
        with page.expect_download() as downloaded:
            page.locator('#download').click()
        self.assertEqual(downloads, ['pwb-device.yaml'])
        self.assertIn('proxy-providers', json.loads(downloaded.value.path().read_bytes()))
        self.assertFalse(self.errors)

    def test_stop_before_headers_does_not_restart_the_activation_clock(self):
        from playwright.sync_api import expect
        page = self.page
        page.goto(self.issue('sing-box')['invitation'])
        held = []
        page.route('**/claim', lambda route: held.append(route), times=1)
        with page.expect_request('**/claim'):
            page.locator('#claim').click()
        page.clock.fast_forward(20000)
        page.locator('#stopWait').click()
        expect(page.locator('#claim')).to_have_text('Повторить активацию')
        held[0].abort()
        page.clock.fast_forward(10001)
        expect(page.locator('#setup')).to_be_hidden()
        expect(page.locator('#actions')).to_be_hidden()
        expect(page.locator('#stopWait')).to_be_hidden()
        expect(page.locator('#status')).to_contain_text('отозвать прежний доступ')
        self.assertFalse(self.errors)
