"""A real Scrapy spider with a loopback CONNECT gateway and ephemeral HTTPS origin."""
import asyncio
from importlib.util import find_spec
import ssl
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import client_adapters as clients
from proxy_workbench.sites import web_bot_auth, web_bot_keys
from tests.sites import test_web_bot_https as fixture


def _reply(handler):
    server = handler.server
    server.requests.append((handler.command, handler.path, dict(handler.headers)))
    robots = handler.path == '/robots.txt'
    status, body = server.policy if robots else server.page
    handler.send_response(status)
    handler.send_header('Content-Type', 'text/plain' if robots else 'text/html; charset=utf-8')
    handler.send_header('Set-Cookie', 'secret=value')
    if status == 302:
        handler.send_header('Location', 'https://other.example.test/blocked')
    if status == 429:
        handler.send_header('Retry-After', '3600')
    handler.send_header('Content-Length', str(len(body)))
    handler.send_header('Connection', 'close')
    handler.end_headers()
    if handler.command != 'HEAD':
        handler.wfile.write(body)


@unittest.skipUnless(find_spec('scrapy'), 'optional Scrapy dependency')
class SignedScrapyTests(unittest.TestCase):
    def setUp(self):
        import scrapy
        from scrapy.crawler import Crawler
        from scrapy.exceptions import IgnoreRequest

        fixture.WebBotHTTPS.setUp(self)
        self.ignore = IgnoreRequest
        self.enterContext(patch.object(fixture.tls_fixture._EchoHandler, 'do_GET', _reply))
        self.enterContext(patch.object(fixture.tls_fixture._EchoHandler, 'do_HEAD', _reply, create=True))
        self.enterContext(patch('certifi.where', return_value=str(self.ca)))
        self.server.policy = 200, b'User-agent: *\nDisallow: /private\n'
        self.server.page = 200, b'<title>signed</title>'
        self.verifier = web_bot_auth.Verifier(web_bot_keys.directory(self.private), agent=fixture.AGENT,
                                              origin=fixture.ORIGIN)
        self.settings = {
            'TWISTED_REACTOR_ENABLED': False,
            'TELNETCONSOLE_ENABLED': False,
            'ROBOTSTXT_OBEY': True,
            'USER_AGENT': 'FixtureBot/1.0',
            'DEFAULT_REQUEST_HEADERS': {'Authorization': 'forbidden', 'Cookie': 'secret', 'X-Test': 'private'},
            'DOWNLOAD_TIMEOUT': 3,
        }
        self.crawler = Crawler(scrapy.Spider, self.settings)
        self.crawler.spider = scrapy.Spider.from_crawler(self.crawler, name='test')
        self.url = fixture.ORIGIN + fixture.PATH
        self.options = dict(signer=self.signer, port=self.server.server_port)

    def fetch(self, url=None, **options):
        return asyncio.run(clients.signed_scrapy_fetch(self.crawler, url or self.url, **{**self.options, **options}))

    def assert_exchange(self, method):
        robots, signed = self.server.requests
        self.assertEqual(robots[:2], ('GET', '/robots.txt'))
        self.assertEqual(signed[:2], (method, fixture.PATH))
        self.assertEqual(len(self.server.tunnels), 2)
        for _, fields in self.server.status_requests + self.server.tunnels:
            self.assertTrue(fixture.SIGNATURE_HEADERS.isdisjoint(map(str.lower, fields)))
            self.assertEqual(fields['Proxy-Authorization'], fixture.PROXY_AUTH)
        self.assertTrue(fixture.SIGNATURE_HEADERS.isdisjoint(map(str.lower, robots[2])))
        for _, _, fields in (robots, signed):
            self.assertEqual(fields['User-Agent'], 'FixtureBot/1.0')
            self.assertTrue({'authorization', 'cookie', 'proxy-authorization', 'x-test'}.isdisjoint(
                map(str.lower, fields)))
        self.assertTrue(self.verifier.verify(method, self.url, signed[2]))

    def test_async_spider_start_and_verified_tls_get(self):
        import scrapy
        from scrapy.crawler import AsyncCrawlerRunner

        seen, workers = [], []
        options, url = self.options, self.url
        original = clients.httpx_client

        def client(**kwargs):
            workers.append(threading.get_ident())
            return original(**kwargs)

        class Probe(scrapy.Spider):
            name = 'signed-probe'
            allowed_domains = ['example.test']

            async def start(self):
                page = await clients.signed_scrapy_fetch(self.crawler, url, **options)
                seen.append((page.status, page.css('title::text').get(), page.request, page.headers.get('Set-Cookie')))
                yield {'status': page.status}

        async def run():
            await AsyncCrawlerRunner(self.settings).crawl(Probe)

        with patch.object(clients, 'httpx_client', side_effect=client):
            asyncio.run(run())
        self.assertEqual(seen, [(200, 'signed', None, None)])
        self.assertEqual(len(workers), 2)
        self.assertNotIn(threading.get_ident(), workers)
        self.assert_exchange('GET')

    def test_head_redirect_and_rate_limit_are_terminal(self):
        for method, status, header in [('HEAD', 302, 'Location'), ('GET', 429, 'Retry-After')]:
            self.server.requests.clear()
            self.server.tunnels.clear()
            self.server.page = status, b'limited'
            response = self.fetch(method=method)
            self.assertEqual(response.status, status)
            self.assertIn(header, response.headers)
            self.assertIsNone(response.request)
            self.assert_exchange(method)

    def test_denial_and_incomplete_policy_never_sign(self):
        self.crawler.settings.set('ROBOTSTXT_OBEY', False)
        self.crawler.settings.set('ROBOTSTXT_USER_AGENT', 'PolicyAgent')
        for status, body in [(200, b'User-agent: FixtureBot\nDisallow: /check\n'),
                             (200, b'User-agent: PolicyAgent\nDisallow: /check\n'),
                             (200, b'\xff'), (302, b''), (403, b''), (429, b''), (500, b'')]:
            self.server.requests.clear()
            self.server.policy = status, body
            with patch.object(self.signer, 'headers', side_effect=AssertionError), self.assertRaises(self.ignore):
                self.fetch()
            self.assertEqual([row[1] for row in self.server.requests], ['/robots.txt'])

    def test_crawl_delay_and_download_limit(self):
        self.crawler.settings.set('DOWNLOAD_DELAY', 2)
        self.crawler.settings.set('DOWNLOAD_MAXSIZE', 128)
        self.server.policy = 200, b'User-agent: *\nCrawl-delay: 5\n'
        self.server.page = 200, b'x' * 129
        with patch('scrapy.utils.asyncio.sleep') as pause:
            with self.assertRaisesRegex(self.ignore, 'size limit'):
                self.fetch()
        pause.assert_awaited_once_with(5)
        self.assert_exchange('GET')
        self.server.requests.clear()
        self.server.policy = 200, b' ' * 129
        with self.assertRaisesRegex(self.ignore, 'size limit'):
            self.fetch()
        self.assertEqual([row[1] for row in self.server.requests], ['/robots.txt'])

    def test_incompatible_requests_fail_before_readiness_check(self):
        for args in ({'url': 'https://other.test/x'}, {'url': 'http://echo.example.test/a'},
                     {'url': fixture.ORIGIN + '/a/../secret'}, {'url': fixture.ORIGIN + '/robots.txt'},
                     {'url': self.url + '#x'}, {'method': 'POST'}, {'signer': None}):
            with self.assertRaises(web_bot_auth.AuthError):
                self.fetch(**args)
        self.crawler.spider.allowed_domains = ['other.test']
        with self.assertRaises(self.ignore):
            self.fetch()
        self.assertFalse(self.server.status_requests)
        self.assertFalse(self.server.tunnels)

    def test_bad_tls_gateway_and_signing_errors_never_fall_back(self):
        with patch.object(ssl, 'create_default_context', return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            with self.assertRaises(self.ignore):
                self.fetch()
        self.assertFalse(self.server.requests)
        with self.assertRaises(clients.GatewayError):
            self.fetch(port=0)
        self.assertFalse(self.server.requests)
        with patch.object(self.signer, 'headers', side_effect=web_bot_auth.AuthError('invalid_clock')):
            with self.assertRaisesRegex(web_bot_auth.AuthError, 'invalid_clock'):
                self.fetch()
        self.assertEqual([row[1] for row in self.server.requests], ['/robots.txt'])
