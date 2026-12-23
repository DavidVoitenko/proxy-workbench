"""Client refusal reports using a single explicitly approved loopback delivery."""
import asyncio
import hashlib
from importlib.util import find_spec
import os
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import client_adapters as clients
from proxy_workbench.sites import owner_fetch_cli
from tests.gateway import test_feedback227 as feedback


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX socket and private file checks')
class Adapters(unittest.TestCase):
    start = feedback.EndpointFeedback.start
    connect = feedback.EndpointFeedback.connect

    def setUp(self):
        self.start()
        self.port = self.desktop.server.server_port
        self.url = f'http://127.0.0.1:{self.port}/api/fetch'
        self.body = dict(self.body, request_receipt=True, route_headers=True, include_exit_ip=True)
        self.args = dict(header_file=self.home/'fetch.header', port=self.port,
                         refusal_sha256=hashlib.sha256(b'OK').hexdigest())

    def check(self, result):
        self.assertEqual(result, {'reported': True, 'retry_after': 900})
        self.assertEqual(self.connect('echo.example.test'), 403)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(len(self.server.tunnels), 1)

    @unittest.skipUnless(find_spec('playwright'), 'optional Playwright')
    def test_real_playwright_api_response_and_single_use(self):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            context = playwright.request.new_context()
            try:
                response = context.post(self.url, data=self.body, headers={'X-Workbench-Fetch-Token': self.capability},
                                        max_redirects=0, max_retries=0)
                self.assertEqual(response.status, 200)
                self.assertIn('x-workbench-upstream', response.headers)
                with patch.object(owner_fetch_cli, '_post', side_effect=AssertionError):
                    opts = dict(self.args, refusal_sha256='a'*64)
                    self.assertEqual(clients.report_playwright_refusal(response, **opts), {'reported': False})
                self.check(clients.report_playwright_refusal(response, **self.args))
                with self.assertRaises(clients.GatewayError) as err:
                    clients.report_playwright_refusal(response, **self.args)
                self.assertNotIn(self.capability, str(err.exception))
            finally:
                context.dispose()

    @unittest.skipUnless(find_spec('scrapy'), 'optional Scrapy')
    def test_one_real_spider_callback_stops_the_approved_route(self):
        import scrapy
        from scrapy.crawler import AsyncCrawlerRunner

        url, body, capability, options = self.url, self.body, self.capability, self.args
        reports = []

        class Probe(scrapy.Spider):
            name = 'local-service-health'
            allowed_domains = ['127.0.0.1']

            async def start(self):
                yield scrapy.http.JsonRequest(url, data=body,
                    headers={'X-Workbench-Fetch-Token': capability},
                    meta={'dont_retry': True, 'dont_redirect': True}, callback=self.observe)

            async def observe(self, response):
                reports.append(await clients.report_scrapy_refusal(response, **options))

        async def run():
            runner = AsyncCrawlerRunner({'TWISTED_REACTOR_ENABLED': False, 'TELNETCONSOLE_ENABLED': False,
                                         'COOKIES_ENABLED': False, 'HTTPPROXY_ENABLED': False,
                                         'DOWNLOAD_TIMEOUT': 5, 'LOG_ENABLED': False})
            await runner.crawl(Probe)

        asyncio.run(run())
        self.assertEqual(len(reports), 1)
        self.check(reports[0])

    @unittest.skipUnless(find_spec('scrapy'), 'optional Scrapy')
    def test_scrapy_checks_exact_body_and_destination_before_loading_the_capability(self):
        from scrapy.http import Response

        reply = self.desktop.client.post('/api/fetch', json=self.body)
        self.assertEqual(reply.status_code, 200)
        response = Response(url=str(reply.url), status=reply.status_code, body=reply.content)
        with patch.object(owner_fetch_cli, '_header_token', side_effect=AssertionError):
            for item in (response.replace(url=self.url + '?test'), response.replace(status=302),
                         response.replace(body=b'{}'), response.replace(url='https://owner.invalid/api/fetch')):
                with self.assertRaises(clients.GatewayError):
                    asyncio.run(clients.report_scrapy_refusal(item, **self.args))
            opts = dict(self.args, refusal_sha256='a'*64)
            self.assertEqual(asyncio.run(clients.report_scrapy_refusal(response, **opts)), {'reported': False})
        self.check(asyncio.run(clients.report_scrapy_refusal(response, **self.args)))
