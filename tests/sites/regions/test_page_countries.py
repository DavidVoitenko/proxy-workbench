"""Real loopback proxies and desktop routes. No external DNS, sites or messages."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import contextlib
from contextlib import closing, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import tempfile
import socket
import threading
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit

from proxy_workbench import __main__ as program
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs.schedule_runtime import ScheduleRuntime
from proxy_workbench.sites.regions import page_countries as pages, page_watch
from tests.gateway.test_gateway import row
from tests.proxies.checks import test_cert_forgery as certificates
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = 'http://shop.example/'
PIN = '8.8.8.8'
SIX = '2606:4700::6810:84e5'
ADDRESSES = pages.sources._source_addresses
SHOP = b"""<html lang="fr"><title>Shop &amp; Co</title>
<script type="application/ld+json">{"@graph":[{"@type":"Product",
"offers":[{"@type":"Offer","price":23.50,"priceCurrency":"EUR"}]}]}</script>
<meta property="product:price:amount" content="9">
<meta property="product:price:currency" content="USD">10 USD</html>"""


class Shop(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        self.server.requests.append((self.headers['Host'], self.path))
        self.send_error(502)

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
        self.enterContext(patch.object(pages.sources, '_source_addresses', return_value=(None, None, 80, [PIN])))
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

    def test_a_table_never_starts_a_formula(self):
        self.assertIn("'=2+2", pages.table([dict.fromkeys(pages.FIELDS, '=2+2')]))

    def resolved(self, *addresses):
        async def compare(url, proxies):
            answer = [(10 if ':' in address else 2, 1, 6, '', (address, 80)) for address in addresses]
            with patch.object(asyncio.get_running_loop(), 'getaddrinfo', AsyncMock(return_value=answer)):
                return (await pages.compare(url, ['DE'], {'DE': proxies}))[0]
        return lambda url, *proxies: asyncio.run(compare(url, list(proxies)))

    def test_a_site_with_ipv6_is_asked_over_ipv4_and_an_address_alone_gets_its_brackets(self):
        server, proxy = self.shop()
        socks = 'socks4://' + proxy.partition('//')[2]
        with patch.object(pages.sources, '_source_addresses', ADDRESSES):
            both, six = self.resolved(SIX, PIN), self.resolved(SIX)
            self.assertEqual(both(URL, proxy)['reason'], 'open')
            both('https://shop.example/', proxy)
            self.assertEqual(six(URL, proxy)['reason'], 'open')
            six('https://shop.example/', proxy)
            self.assertEqual(six(URL, socks)['reason'], 'missing')
        self.assertEqual([path for _, path in server.requests],
                         [f'http://{PIN}/', f'{PIN}:443', f'http://[{SIX}]/', f'[{SIX}]:443'])
        self.assertEqual([server.requests[0][0], server.requests[2][0]], ['shop.example'] * 2)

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

    def test_proxies_without_a_country_are_asked_where_they_stand(self):
        exports = self.home / 'exports'
        exports.mkdir()
        entries = [row(f'http://8.8.8.{n}:8080', country='FR' if n == 1 else None) for n in range(1, 6)]
        (exports / 'ranked.json').write_text(json.dumps(entries), encoding='utf-8')
        self.enterContext(patch.dict(pages._places, clear=True))
        places, asked = {'2': 'JP', '3': 'JP', '4': 'DE'}, []

        async def where(proxy):
            asked.append(proxy)
            return places.get(proxy[len('http://8.8.8.')], '')
        with patch.object(pages, '_where', where):
            result = page_watch.action(self.home, dict(action='list'))
            self.assertEqual(result['countries'], ['JP', 'DE', 'FR'])
            self.assertEqual(sorted(asked), [f'http://8.8.8.{n}:8080' for n in (2, 3, 4, 5)])
            asked.clear()
            self.assertEqual(page_watch.action(self.home, dict(action='list'))['countries'], ['JP', 'DE', 'FR'])
            self.assertEqual(asked, [], 'an answer counts for a while')
            pages._places.clear()                       # The command line begins anew each time.
            self.assertEqual(list(pages.available(self.home, ['fr'])), ['FR'])
            self.assertEqual(asked, [], 'what is needed is known')
            self.assertEqual(len(pages.available(self.home, ['JP'])['JP']), 2)

    def public_proxies(self, count):
        proxies = [f'http://8.8.8.{n}:8080' for n in range(1, count + 1)]
        rows = {proxy: row(proxy) for proxy in proxies}
        pool = self.enterContext(patch.object(pages, 'Pool')).return_value
        pool.refresh.return_value = proxies
        pool.row_for.side_effect = rows.get
        self.enterContext(patch.dict(pages._places, clear=True))
        self.enterContext(patch.dict(pages._last, clear=True))
        return proxies, rows

    def test_two_lists_share_one_poll_even_when_more_proxies_are_waiting(self):
        proxies, _ = self.public_proxies(61)
        started, second = threading.Event(), threading.Event()
        lock, asked = pages._placing, []

        class ObservedLock:
            def __enter__(self):
                lock.acquire()

            def __exit__(self, *args):
                lock.release()
                if started.is_set():
                    second.set()

        async def where(proxy):
            asked.append(proxy)
            started.set()
            self.assertTrue(second.wait(5))
            return 'FR'

        with (patch.object(pages, '_placing', ObservedLock()), patch.object(pages, '_where', where),
              ThreadPoolExecutor(1) as worker):
            first = worker.submit(page_watch.action, self.home, dict(action='list'))
            self.assertTrue(started.wait(5))
            result = page_watch.action(self.home, dict(action='list'))
            self.assertEqual(result['countries'], ['FR'])
            self.assertEqual(first.result(), result)
        self.assertCountEqual(asked, proxies[:60])

    def test_hourly_search_moves_on_and_stops_at_the_requested_country_or_an_outage(self):
        proxies, _ = self.public_proxies(180)
        clock = self.enterContext(patch.object(pages, 'time'))
        clock.monotonic.return_value = 100
        where = self.enterContext(patch.object(pages, '_where', return_value=''))
        self.assertEqual(pages.available(self.home), {})
        self.assertEqual(where.await_count, 10)
        self.assertFalse(pages._places)
        where.reset_mock()                      # Ten dead proxies at the start look the same. The next ones get their turn.
        self.assertEqual(pages.available(self.home), {})
        self.assertCountEqual([c.args[0] for c in where.await_args_list], proxies[10:20])
        pages._last.clear()

        known = 'AU BE CA DE EE FR GB IT JP NL'.split()
        answers = dict(zip(proxies, known))
        answers[proxies[10]] = ''
        answers[proxies[120]] = 'PT'
        where.reset_mock()
        where.side_effect = lambda proxy: answers.get(proxy, 'US')
        self.assertNotIn('PT', pages.available(self.home, ['pt']))
        self.assertCountEqual([c.args[0] for c in where.await_args_list], proxies[:60])
        self.assertEqual(pages._places[proxies[10]], (700, ''))
        clock.monotonic.return_value += 3601
        where.reset_mock()
        pool = pages.available(self.home, ['fr', 'pt'])
        self.assertIn('FR', pool)
        self.assertNotIn('PT', pool)
        self.assertCountEqual([c.args[0] for c in where.await_args_list], proxies[60:120])
        clock.monotonic.return_value += 3601
        where.reset_mock()
        pool = pages.available(self.home, ['us', 'pt'])
        self.assertEqual(pool['PT'], [proxies[120]])
        self.assertLessEqual(where.await_count, 10)
        self.assertTrue(all(c.args[0] in proxies[120:] for c in where.await_args_list))

    def test_a_socks_proxy_that_talks_nonsense_does_not_end_the_comparison(self):
        def serve(reply):
            with server, contextlib.suppress(OSError):
                while True:
                    with server.accept()[0] as line:
                        line.recv(64)
                        line.sendall(reply)
        self.enterContext(patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'))
        for reply in (b'', b'\xff\xff', b'HTTP/1.1 400 Bad Request\r\n\r\n'):
            server = socket.create_server(('127.0.0.1', 0))
            proxy = 'socks5://127.0.0.1:%s' % server.getsockname()[1]
            thread = threading.Thread(target=serve, args=(reply,), daemon=True)
            thread.start()
            with self.subTest(reply=reply):
                self.assertEqual(asyncio.run(pages._where(proxy)), '')
                self.assertEqual(asyncio.run(pages._country('FR', [proxy], URL, PIN))['reason'], 'failed')

    def test_first_valid_country_wins(self):
        proxies, rows = self.public_proxies(4)
        for proxy, code in zip(proxies, ['ZZ', 'invalid', 'de', 'ZZ']):
            rows[proxy].update(exit_country=code, country='fr' if proxy != proxies[0] else None)
        for proxy in proxies[1:3]:
            pages._places[proxy] = (float('inf'), 'JP')
        with patch.object(pages, '_where', return_value='IT') as where:
            self.assertEqual(pages.available(self.home), dict(IT=[proxies[0]], JP=[proxies[1]],
                                                             DE=[proxies[2]], FR=[proxies[3]]))
            where.assert_awaited_once_with(proxies[0])

    def test_the_answer_about_the_country(self):
        def ask(text, status=200, error=None):
            def reply(request):
                if error:
                    raise error
                return pages.httpx.Response(status, text=text)
            client = pages.httpx.AsyncClient(transport=pages.httpx.MockTransport(reply))
            with patch.object(pages.probe_transport, 'proxy_client', return_value=client):
                return asyncio.run(pages._where('http://8.8.8.8:80'))
        self.assertEqual(ask('fl=1\nip=8.8.8.8\nloc=JP\ntls=TLSv1.3\n'), 'JP')
        for text, status in (('loc=XX\n', 200), ('<html>loc=JP</html>', 200), ('loc=JP\n', 403), ('loc=JP\n' + 'a' * 9000, 200)):
            self.assertEqual(ask(text, status), '', text[:20])
        self.assertEqual(ask('', error=pages.httpx.ConnectError('forged')), '')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_the_page_with_proxies_compares_watches_exports_and_removes(self):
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
        for width, language, advanced in [(1280, 'en', 'no'), (390, 'ru', 'no'), (1280, 'ru', 'yes')]:
            page = chrome.new_page(viewport=dict(width=width, height=850), service_workers='block')
            page.add_init_script(f"localStorage.setItem('proxy-workbench-lang','{language}');"
                                 f"localStorage.setItem('proxy-workbench-advanced-v1','{advanced}')")
            page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
            page.set_default_timeout(12000)
            page.goto(base + '#results')
            # In every view it stands on the page itself, above the list and outside of all folds and sheets.
            page.wait_for_function("""() => { const panel = document.getElementById('page-countries');
                return document.documentElement.dataset.shellLayout && panel.checkVisibility() && !panel.parentElement.closest('details, dialog')
                    && panel.getBoundingClientRect().bottom < innerHeight; }""")
            page.locator('#page-countries > summary').click()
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

    def test_a_name_that_is_not_found_is_said_as_such(self):
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)
        with (patch.object(pages, 'collection', return_value={'FR': ['http://8.8.8.8:80']}),
              patch.object(pages.sources, '_source_addresses', side_effect=pages.sources.SourceFetchError('SOURCE_DNS_ERROR'))):
            reply = fixture.client.post('/api/page-from-countries', json=dict(action='check', url=URL))
        self.assertEqual((reply.status_code, reply.json()['code']), (400, 'lookup'))

    def test_watch_uses_calendar_keeps_history_and_tells_a_new_price_once(self):
        _, proxy = self.shop()
        self.enterContext(patch.object(pages, 'collection', return_value={'FR': [proxy]}))
        send = self.enterContext(patch.object(page_watch, '_send', return_value=True))
        channels = list(page_watch.CHANNELS)
        answer = page_watch.action(self.home, dict(action='watch', url=URL, channels=channels))
        ident = answer['id']
        self.assertNotIn('state', answer)
        clock = ScheduleRuntime(self.home)
        self.assertNotIn('page_due', clock.tick())
        page_watch.run_due(self.home)
        send.assert_not_called()

        def due(page=None):
            with closing(db.connect(self.home)) as conn:
                conn.execute('UPDATE page_watch SET due=0')
            self.assertTrue(clock.tick()['page_due'])
            with patch(__name__ + '.SHOP', page or SHOP):
                page_watch.run_due(self.home)
        due()
        cheaper = SHOP.replace(b'23.50', b'20.80')
        due(cheaper)
        send.assert_not_called()                    # One answer can come from a proxy that stands elsewhere.
        due(cheaper)
        self.assertCountEqual([c.args[0] for c in send.call_args_list], channels)
        self.assertEqual(send.call_args.args[1]['countries'], ['FR'])
        self.assertNotIn(URL, str(send.call_args_list))
        due(cheaper)
        self.assertEqual(send.call_count, 3)
        due(b'<title>Login</title>')
        due(b'<title>Login</title>')
        self.assertEqual(send.call_count, 6)
        result = page_watch.action(self.home, dict(action='history', id=ident))
        self.assertEqual([x['rows'][0]['price'] for x in result['history']],
                         ['', '', *['20.80 EUR'] * 3, '23.50 EUR', '23.50 EUR'])
        self.assertEqual([x['changes'] for x in result['history']], [['FR'], [], [], ['FR'], [], [], []])
        self.assertNotIn('state', str(result))
        self.assertEqual(page_watch.action(self.home, dict(action='stop', id=ident))['watches'], [])

    def watching(self, *countries, url=URL):
        """A saved watch whose next checks give the rows that a test names."""
        def rows(answers):
            return [dict(dict.fromkeys(pages.FIELDS, ''), country=country, status=answer[2] if len(answer) > 2 else 200,
                         reason=answer[0], opened=answer[0] == 'open', price=answer[1])
                    for country, answer in zip(countries, answers)]
        pool = self.enterContext(patch.object(pages, 'collection', return_value={c: ['http://8.8.8.8:80'] for c in countries}))
        send = self.enterContext(patch.object(page_watch, '_send', return_value=True))
        measure = self.enterContext(patch.object(page_watch, '_measure'))
        measure.return_value = rows([('open', '20 EUR')] * len(countries))
        page_watch.action(self.home, dict(action='watch', url=url, countries=list(countries)))

        def due(*answers, error=None):
            measure.side_effect, measure.return_value = error, rows(answers)
            send.reset_mock()
            with closing(db.connect(self.home)) as conn:
                conn.execute('UPDATE page_watch SET due=0')
            page_watch.run_due(self.home)
            return [call.args[1]['countries'] for call in send.call_args_list]
        return due, pool

    def test_a_watch_is_silent_about_our_own_proxies_and_connection(self):
        due, _ = self.watching('FR')
        good = ('open', '20 EUR')
        for _ in range(2):                          # Asleep, no proxies, dead ones, and back again.
            self.assertEqual(due(error=ValueError('lookup')), [])
            for reason in ('missing', 'failed', 'timeout', 'certificate', 'proxy'):
                self.assertEqual(due((reason, '')), [])
                self.assertEqual(due((reason, '')), [])
            for status in (429, 502, 503):          # Over HTTP the proxy itself can say so.
                self.assertEqual([due(('http', '', status)), due(('http', '', status))], [[], []])
            self.assertEqual(due(good), [])
        # Two proxies of one country that see two different pages.
        for _ in range(3):
            self.assertEqual([due(('open', '22 USD')), due(good), due(('captcha', '')), due(good)], [[], [], [], []])
        self.assertEqual([due(('open', '20,00 €')), due(('open', '20,00 €'))], [[], []])      # Written in another way.
        # A failure between two equal answers does not hide a real change.
        self.assertEqual([due(('open', '19 EUR')), due(('failed', '')), due(('open', '19 EUR'))], [[], [], [['FR']]])

    def test_the_site_itself_answers_inside_of_https(self):
        due, _ = self.watching('FR', url='https://shop.example/')
        self.assertEqual([due(('http', '', 503)), due(('captcha', '', 403)), due(('http', '', 503))], [[], [['FR']], []])

    def test_one_new_price_is_told_once_although_the_countries_notice_it_at_different_hours(self):
        due, _ = self.watching('DE', 'FR')
        old, new, dead, shut = ('open', '20 EUR'), ('open', '18 EUR'), ('failed', ''), ('http', '', 404)
        self.assertEqual([due(new, dead), due(new, dead)], [[], [['DE']]])
        self.assertEqual([due(new, new), due(new, new), due(new, new)], [[], [], []])
        history = page_watch.action(self.home, dict(action='history', id=1))['history']
        self.assertEqual([sample['changes'] for sample in history[:5]], [[], ['FR'], [], ['DE'], []])
        # Back to the old price and down again is news again. Where a page opens is told for each country.
        self.assertEqual([due(old, old), due(old, old), due(new, new), due(new, new)], [[], [['DE', 'FR']], [], [['DE', 'FR']]])
        self.assertEqual([due(shut, new), due(shut, new), due(shut, shut), due(shut, shut)], [[], [['DE']], [], [['FR']]])

    def test_hours_without_an_answer_leave_the_history_of_prices_alone(self):
        due, pool = self.watching('FR')
        for _ in range(100):
            due(('missing', ''))
        history = page_watch.action(self.home, dict(action='history', id=1))['history']
        self.assertEqual([sample['rows'][0]['reason'] for sample in history], ['missing', 'open'])
        self.assertFalse(page_watch.action(self.home, dict(action='list'))['watches'][0]['waiting'])
        pool.return_value = {'DE': ['http://8.8.8.8:80']}
        self.assertTrue(page_watch.action(self.home, dict(action='list'))['watches'][0]['waiting'])


class CertificateCheck(unittest.TestCase):
    def test_forgery_is_rejected_before_fetch_and_https_uses_original_name(self):
        self.addCleanup(certificates.CertForgeryTests.doClassCleanups)
        certificates.CertForgeryTests.setUpClass()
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
        # The brackets of an IPv6 address do not reach the check of the name in the certificate.
        with patch.object(certificates, 'TARGET_HOST', f'[{SIX}]'):
            result = asyncio.run(pages._country('FR', [good], 'https://target.test/', SIX))
        self.assertEqual(result['price'], '23.50 EUR', result)
