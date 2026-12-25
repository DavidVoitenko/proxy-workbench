"""Real loopback proxies and desktop routes. No external DNS, sites or messages."""
import asyncio
from contextlib import closing, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit

from proxy_workbench import __main__ as program
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs.schedule_runtime import ScheduleRuntime
from proxy_workbench.sites.regions import page_countries as pages, page_data, page_watch
from tests.gateway.test_gateway import row
from tests.proxies.checks import test_cert_forgery as certificates
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = 'http://shop.example/'
PIN = '8.8.8.8'
SHOP = b"""<html lang="fr"><title>Shop &amp; Co</title>
<script type="application/ld+json">{"@graph":[{"@type":"Product",
"offers":[{"@type":"Offer","price":23.50,"priceCurrency":"EUR"}]}]}</script>
<meta property="product:price:amount" content="9">
<meta property="product:price:currency" content="USD">10 USD</html>"""


class Shop(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        self.server.requests.append((self.headers['Host'], self.path))
        if path == '/slow':
            self.server.expire()
            self.server.release.wait()
            return
        if path == '/redirect':
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1/')
            self.end_headers()
            return
        data = {'/': SHOP, '/text': b'<title>Tea</title>Price: $12.30',
                '/captcha': b'<title>Verify you are human</title>$5', '/login': b'<input type=password>$15',
                '/proxy': b'<title>Proxy Error</title> $100', '/large': b'x' * (pages.MAX_BYTES + 1)}[path]
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass


class PageChecks(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def shop(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Shop)
        server.requests = []
        server.release = threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)
        self.enterContext(patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'))
        self.enterContext(patch.object(pages.sources, '_validate_source_destination', return_value=(None, None, 80, PIN)))
        return server, 'http://127.0.0.1:%s' % server.server_port

    def test_static_shop_and_interstitials(self):
        server, proxy = self.shop()
        for path, reason in [('', 'open'), ('text', 'open'), ('captcha', 'captcha'), ('login', 'login'),
                             ('proxy', 'proxy'), ('large', 'large'), ('redirect', 'redirect')]:
            with self.subTest(path=path):
                result, = asyncio.run(pages.compare(URL + path, ['DE'], {'DE': [proxy]}))
                self.assertEqual(result['reason'], reason)
                self.assertEqual(result['opened'], reason == 'open')
                self.assertEqual(result['price'], {'': '23.50 EUR', 'text': '$12.30'}.get(path, ''))
                if not path:
                    self.assertEqual((result['language'], result['title']), ('fr', 'Shop & Co'))
                elif reason != 'open':
                    self.assertFalse(result['title'])
        self.assertEqual(len(server.requests), 7)
        self.assertEqual(server.requests[0], ('shop.example', 'http://8.8.8.8/'))

    def test_slow_page_deadline_starts_after_request_arrives(self):
        server, proxy = self.shop()

        async def check():
            loop = asyncio.get_running_loop()
            deadline = asyncio.timeout(None)
            server.expire = lambda: loop.call_soon_threadsafe(deadline.reschedule, loop.time())
            with patch.object(pages, 'asyncio', wraps=asyncio) as clock:
                clock.timeout.return_value = deadline
                return await pages._country('FR', [proxy], URL + 'slow', PIN)

        self.assertEqual(asyncio.run(check())['reason'], 'timeout')

    def test_address_guards(self):
        for url in ('file:///tmp/x', 'http://user@shop.example/', 'http://localhost/',
                    'http://127.1/', 'https://169.254.169.254/', 'http://[::1]/', 'http://router.lan/'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                pages.address(url)

        async def mixed():
            with patch.object(asyncio.get_running_loop(), 'getaddrinfo', AsyncMock(return_value=[
                    (2, 1, 0, '', (PIN, 80)), (2, 1, 0, '', ('10.0.0.1', 80))])):
                await pages.compare(URL, ['FR'], {'FR': ['http://8.8.8.8:8080']})
        with self.assertRaises(ValueError):
            asyncio.run(mixed())

    def test_dimensions_and_prices(self):
        for html, price in [
                ('<span itemprop="price">45.00</span><meta itemprop="priceCurrency" content="JPY">', '45.00 JPY'),
                ('<meta property="og:price:amount" content="21"><meta property="og:price:currency" content="PLN">Book', '21 PLN'),
                ('<script>document.write("$8")</script>Book 10', ''),
                ('Delivery $5.00, product $9.00', ''), ('Цена 1 540,70 ₽', '1 540,70 ₽')]:
            self.assertEqual(page_data.extract(html)['price'], price)
        self.assertIn("'=2+2", pages.table([dict.fromkeys(pages.FIELDS, '=2+2')]))

    def test_available_countries_and_three_attempts(self):
        exports = self.home / 'exports'
        exports.mkdir()
        entries = [row(f'http://8.8.8.{n}:8080', country=c) for n, c in enumerate(
            'AU BE CA DE EE FR GB IT JP NL PT US US'.split(), 1)]
        entries.append(dict(row('http://8.8.4.4:80', country='BR'), valid_until=1))
        (exports / 'ranked.json').write_text(json.dumps(entries), encoding='utf-8')
        result = page_watch.action(self.home, dict(action='list'))
        self.assertEqual(len(result['defaults']), 10)
        self.assertEqual(result['defaults'][0], 'US')
        self.assertNotIn('BR', result['countries'])
        with patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='forged') as attempts:
            result = asyncio.run(pages._country('US', ['a', 'b', 'c', 'd'], URL, PIN))
            self.assertEqual((result['reason'], attempts.await_count), ('certificate', 3))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_tools_compare_watch_export_and_remove(self):
        from playwright.sync_api import sync_playwright, expect
        _, proxy = self.shop()
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)
        self.enterContext(patch.object(pages, 'collection', return_value={'FR': [proxy]}))
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
        self.addCleanup(chrome.close)
        base = f'http://127.0.0.1:{fixture.server.server_port}/'
        for width, language in [(1280, 'en'), (390, 'ru')]:
            page = chrome.new_page(viewport=dict(width=width, height=850), service_workers='block')
            page.add_init_script(f"localStorage.setItem('proxy-workbench-lang','{language}')")
            page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
            page.set_default_timeout(12000)
            page.goto(base + '#tools')
            page.locator('#tools-groups [data-tool=pageCountries]').click()
            page.locator('#page-address').fill(URL)
            page.locator('#page-watch').check()
            page.locator('#page-run').click()
            expect(page.locator('#page-rows')).to_contain_text('23.50 EUR', timeout=12000)
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
            for ext in ('csv', 'json'):
                with page.expect_download() as save:
                    page.locator('#page-' + ext).click()
                self.assertIn('23.50 EUR', save.value.path().read_text(encoding='utf-8'))
            page.locator('#page-watches button').first.click()
            expect(page.locator('#page-history')).to_contain_text('23.50 EUR')
            page.once('dialog', lambda dialog: dialog.accept())
            page.locator('#page-watches button').last.click()
            expect(page.locator('#page-watches')).to_be_empty()
            page.close()

    def test_local_api_and_command(self):
        _, proxy = self.shop()
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)
        route = '/api/page-from-countries'
        with patch.object(pages, 'collection', return_value={'FR': [proxy]}):
            client = fixture.client
            self.assertEqual(client.post(route, json=dict(action='list')).json()['defaults'], ['FR'])
            self.assertEqual(client.post(route, json=dict(action='check', url='file:///abc')).status_code, 400)
            self.assertEqual(client.post(route + '?x', json=dict(action='list')).status_code, 400)
            self.assertEqual(client.post(route, json=dict(action='list', extra=True)).status_code, 400)
            result = client.post(route, json=dict(action='check', url=URL)).json()
            self.assertIn('23.50 EUR', result['csv'])
            with redirect_stdout(io.StringIO()) as out:
                code = program.main(['page-from-countries', '--url', URL, '--data', str(self.home), '--format', 'csv'])
            self.assertEqual(code, 0)
            self.assertIn('23.50 EUR', out.getvalue())
            client.headers.clear()
            self.assertIn(client.post(route, json=dict(action='list')).status_code, (401, 403))

    def test_watch_uses_calendar_keeps_history_and_notifies_only_on_change(self):
        _, proxy = self.shop()
        self.enterContext(patch.object(pages, 'collection', return_value={'FR': [proxy]}))
        send = self.enterContext(patch.object(page_watch, '_send', return_value=True))
        channels = list(page_watch.CHANNELS)
        answer = page_watch.action(self.home, dict(action='watch', url=URL, channels=channels))
        ident = answer['id']
        clock = ScheduleRuntime(self.home)
        self.assertNotIn('page_due', clock.tick())
        page_watch.run_due(self.home)
        send.assert_not_called()
        def due():
            with closing(db.connect(self.home)) as conn:
                conn.execute('UPDATE page_watch SET due=0')
            self.assertTrue(clock.tick()['page_due'])
            page_watch.run_due(self.home)
        due()
        send.assert_not_called()
        with patch(__name__ + '.SHOP', SHOP.replace(b'23.50', b'20.80')):
            due()
        self.assertCountEqual([c.args[0] for c in send.call_args_list], channels)
        self.assertNotIn(URL, str(send.call_args_list))
        with patch(__name__ + '.SHOP', b'<title>Login</title>'):
            due()
        self.assertEqual(send.call_count, 6)
        result = page_watch.action(self.home, dict(action='history', id=ident))
        self.assertEqual([x['rows'][0]['price'] for x in result['history']], ['', '20.80 EUR', '23.50 EUR', '23.50 EUR'])
        self.assertEqual(result['changes'], ['FR'])
        self.assertEqual(page_watch.action(self.home, dict(action='stop', id=ident))['watches'], [])


class CertificateCheck(unittest.TestCase):
    def test_forgery_is_rejected_before_fetch_and_https_uses_original_name(self):
        fixture = certificates.CertForgeryTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        forged, bad = fixture.start_proxy(mode='self_signed')
        _, good = fixture.start_proxy(target_routes={'/': SHOP})
        with patch.object(certificates, 'TARGET_HOST', PIN):
            result = asyncio.run(pages._country('FR', [bad, good], 'https://target.test/', PIN))
        self.assertEqual(result['attempts'], 2)
        self.assertEqual(result['price'], '23.50 EUR', result)
        self.assertEqual(list(forged.extra_hits.values()), [2])
        self.assertEqual(forged.extra_bytes, [])
