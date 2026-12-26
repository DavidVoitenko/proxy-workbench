"""Offline tests for page_views (idea-62: page, ads, search, human checks, robots.txt)."""
import asyncio
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench import __main__ as program
from proxy_workbench.sites.regions import page_countries as pages, page_views, page_watch
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = 'http://shop.example/'
PIN = '8.8.8.8'

SHOP_WITH_ADS = (
    b'<html lang="en"><head><title>Widget Store</title></head>'
    b'<body><main><h1>Widget Store</h1><p>Welcome to our online shop selling quality tools.</p>'
    b'<div class="ad-banner">Buy Super Deal 50% off</div>'
    b'<a rel="sponsored" href="http://sponsor.example/">Sponsored offer</a>'
    b'<script src="https://ads.example/adsbygoogle.js"></script>'
    b'</main></body></html>'
)
FULL_SHOP_WITH_COMMENT_CAPTCHA = (
    b'<html><title>Real Shop</title><body><main>'
    + (b'Great product description with plenty of readable content. ' * 15)
    + b'<div class="g-recaptcha"></div><input type="text" name="comment"></main></body></html>'
)
CHALLENGE_PAGE = (
    b'<html><title>Just a moment...</title><body>'
    b'<div class="cf-turnstile"></div>Verify you are human</body></html>'
)
SEARCH_HTML = (
    b'<html><title>Search</title><body>'
    b'<div class="result--ad"><a class="result__a" href="https://ads.example/p">Sponsored Tool</a></div>'
    b'<div class="result"><a class="result__a" href="https://other.example/">Other Site</a></div>'
    b'<div class="result"><a class="result__a" href="https://shop.example/item">Widget Store</a></div>'
    b'</body></html>'
)


class _ViewsServer(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        parsed = urlsplit(self.path)
        host = (self.headers.get('Host') or '').split(':')[0]
        path = parsed.path
        self.server.requests.append((host, path, parsed.query))
        if path == '/robots.txt':
            data = self.server.robots.get(host, b'User-agent: *\nAllow: /\n')
            code = self.server.robots_status.get(host, 200)
            self.send_response(code)
            self.send_header('Content-Type', 'text/plain')
            if code == 429:
                self.send_header('Retry-After', '60')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if host == 'search.example':
            code, hdrs, data = self.server.search_reply
        else:
            code, hdrs, data = self.server.page_reply.get(path, (200, {}, SHOP_WITH_ADS))
        self.send_response(code)
        self.send_header('Content-Type', 'text/html')
        for k, v in hdrs.items():
            self.send_header(k, v)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class PageViewsTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def server(self):
        srv = ThreadingHTTPServer(('127.0.0.1', 0), _ViewsServer)
        srv.requests = []
        srv.robots = {}
        srv.robots_status = {}
        srv.page_reply = {}
        srv.search_reply = (200, {}, SEARCH_HTML)
        t = threading.Thread(target=srv.serve_forever, args=(0.02,), daemon=True)
        t.start()
        self.addCleanup(srv.server_close)
        self.addCleanup(t.join)
        self.addCleanup(srv.shutdown)
        self.enterContext(patch.object(pages.probe_transport, 'check_cert_forgery_status', return_value='checked'))
        self.enterContext(patch.object(pages.sources, '_source_addresses', return_value=(None, None, 80, [PIN])))
        return srv, f'http://127.0.0.1:{srv.server_port}'

    def test_extract_ads_snippet_and_false_positive_guard(self):
        res = page_views.extract_ads_and_snippet(SHOP_WITH_ADS.decode(), status=200)
        self.assertTrue(res['opened'])
        self.assertFalse(res['human_check'])
        self.assertGreaterEqual(res['ad_count'], 2)
        self.assertIn('Buy Super Deal 50% off', res['ad_samples'])
        self.assertIn('Widget Store', res['snippet'])

        guarded = page_views.extract_ads_and_snippet(FULL_SHOP_WITH_COMMENT_CAPTCHA.decode(), status=200)
        self.assertTrue(guarded['opened'])
        self.assertFalse(guarded['human_check'])

        chal = page_views.extract_ads_and_snippet(CHALLENGE_PAGE.decode(), status=403,
                                                  headers={'cf-mitigated': 'challenge'})
        self.assertFalse(chal['opened'])
        self.assertTrue(chal['human_check'])
        self.assertEqual(chal['challenge_vendor'], 'Cloudflare')
        self.assertEqual(chal['challenge_kind'], 'header')

        limited = page_views.extract_ads_and_snippet('<html><title>Busy</title></html>', status=429)
        self.assertTrue(limited['human_check'])
        self.assertEqual(limited['challenge_kind'], 'rate_limit')

    def test_extract_search_and_target_validation(self):
        parsed = page_views.extract_search(SEARCH_HTML.decode(), status=200, target_host='shop.example')
        self.assertTrue(parsed['opened'])
        self.assertEqual(len(parsed['results']), 2)
        self.assertEqual(len(parsed['ads']), 1)
        self.assertEqual(parsed['target_rank'], 2)

        self.assertEqual(page_views.search_target('tea', 'duckduckgo'), 'https://duckduckgo.com/html/?q=tea')
        self.assertEqual(page_views.search_target('tea', 'bing'), 'https://www.bing.com/search?q=tea')
        self.assertEqual(page_views.search_target('tea', 'google'), 'https://www.google.com/search?q=tea')
        with self.assertRaises(ValueError):
            page_views.search_target('tea', 'unknown')
        with self.assertRaises(ValueError):
            page_views.search_target('tea', custom_url='http://127.0.0.1/?q={q}')

    def test_compare_views_side_by_side_and_robots_respect(self):
        srv, proxy = self.server()
        result = asyncio.run(page_views.compare_views(
            URL, ['DE'], {'DE': [proxy]},
            search_url='http://search.example/search?q={q}',
            search_query='widget',
            respect_robots=True,
        ))
        row = result['rows'][0]
        self.assertTrue(row['opened'])
        self.assertGreaterEqual(row['ad_count'], 2)
        self.assertEqual(row['search']['target_rank'], 2)
        self.assertEqual(len(row['search']['ads']), 1)
        self.assertIn('widget', result['search_url'])
        self.assertEqual(result['summary']['opened_count'], 1)
        self.assertIn('country,opened', result['csv'])

        # robots.txt Disallow stops request before hitting the page.
        srv.requests.clear()
        srv.robots['shop.example'] = b'User-agent: *\nDisallow: /\n'
        blocked = asyncio.run(page_views.compare_views(URL, ['FR'], {'FR': [proxy]}, respect_robots=True))
        self.assertEqual(blocked['rows'][0]['reason'], 'robots')
        self.assertEqual(blocked['summary']['robots_blocked'], ['FR'])
        self.assertFalse(any(path == '/' for _, path, _ in srv.requests))

        # 429 on robots.txt triggers rate_limited without hitting page.
        srv.requests.clear()
        srv.robots_status['shop.example'] = 429
        limited = asyncio.run(page_views.compare_views(URL, ['JP'], {'JP': [proxy]}, respect_robots=True))
        self.assertEqual(limited['rows'][0]['reason'], 'rate_limited')
        self.assertFalse(any(path == '/' for _, path, _ in srv.requests))

    def test_robots_gate_crawl_delay_and_cache(self):
        slept = []
        now = [100.0]

        async def fake_sleep(s):
            slept.append(s)
            now[0] += s

        gate = page_views.RobotsGate(clock=lambda: now[0], wall=lambda: 1000.0, sleep=fake_sleep)
        calls = []

        async def fake_fetch(proxy, url, pin):
            calls.append(url)
            return 200, {}, b'User-agent: *\nCrawl-delay: 2\nAllow: /\n'

        with patch.object(gate, '_fetch_robots_text', fake_fetch):
            self.assertEqual(asyncio.run(gate.check('p', URL, PIN)), (True, 'ok'))
            self.assertEqual(asyncio.run(gate.check('p', URL + 'item', PIN)), (True, 'ok'))
        self.assertEqual(len(calls), 1)
        self.assertEqual(slept, [2.0])

    def test_csv_neutralizes_formulas(self):
        csv_text = page_views.views_csv([dict(country='DE', snippet='=SUM(1,2)', ad_samples=['+123'])])
        self.assertIn("'=SUM(1,2)", csv_text)
        self.assertIn("'+123", csv_text)

    def test_api_and_cli_compare(self):
        _, proxy = self.server()
        fixture = ServerFixture(self.home)
        self.addCleanup(fixture.close)
        with patch.object(pages, 'collection', return_value={'DE': [proxy]}):
            reply = fixture.client.post('/api/page-from-countries', json=dict(
                action='compare', url=URL, search_url='http://search.example/s?q={q}', search_query='widget',
            ))
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['rows'][0]['search']['target_rank'], 2)
            with redirect_stdout(io.StringIO()) as out:
                code = program.main(['page-from-countries', '--url', URL, '--data', str(self.home), '--ads'])
            self.assertEqual(code, 0)
            data = json.loads(out.getvalue())
            self.assertGreaterEqual(data['rows'][0]['ad_count'], 2)
            # Original check action still returns original payload without ad_count.
            legacy = fixture.client.post('/api/page-from-countries', json=dict(action='check', url=URL)).json()
            self.assertNotIn('ad_count', legacy['rows'][0])


if __name__ == '__main__':
    unittest.main()
