"""Opt-in loopback integration of the four Python client helpers. See docs/automation/clients.md."""
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch

from proxy_workbench.gateway import client_adapters as clients, server as gateway
from tests.support.gateway_support import write_export
from tests.support.offline_guard import offline_network


TARGET = 'http://workbench.invalid/local-only'


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append((self.path == TARGET, self.headers.get('Proxy-Authorization') is None))
        body = b'<html><title>ok-fixture</title></html>'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def exercise_clients():
    from playwright.sync_api import sync_playwright
    import scrapy
    from scrapy.crawler import CrawlerProcess

    with ExitStack() as stack:
        home = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        server = ThreadingHTTPServer(('127.0.0.1', 0), Fixture)
        server.calls = []
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        stack.callback(server.server_close)
        stack.callback(thread.join, 2)
        stack.callback(server.shutdown)
        write_export(home, [f'http://127.0.0.1:{server.server_port}'])
        runner = gateway.Background(home, host='127.0.0.1', port=0, token='local-fixture')
        stack.callback(runner.close)
        stack.enter_context(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_PORT=str(runner.port),
                                       PROXY_WORKBENCH_GATEWAY_TOKEN='local-fixture'))
        with clients.requests_session() as session:
            assert 'ok-fixture' in session.get(TARGET, timeout=4).text
        with clients.httpx_client() as client:
            assert 'ok-fixture' in client.get(TARGET, timeout=4).text
        with sync_playwright() as pw:
            browser = clients.launch_chromium(pw, channel='chrome')
            try:
                page = browser.new_page()
                page.route('**/*', lambda route: route.continue_() if route.request.url == TARGET else route.abort())
                response = page.goto(TARGET, timeout=8000)
                assert response.status == 200 and page.title() == 'ok-fixture'
            finally:
                browser.close()

        observed = []

        class Probe(scrapy.Spider):
            name = 'local'
            start_urls = [TARGET]

            def parse(self, response):
                observed.append(response.css('title::text').get())

        process = CrawlerProcess(settings={
            'TELNETCONSOLE_ENABLED': False, 'LOG_LEVEL': 'ERROR', 'DOWNLOAD_TIMEOUT': 5,
            'DOWNLOADER_MIDDLEWARES': {'proxy_workbench.gateway.client_adapters.ScrapyGatewayMiddleware': 760},
        })
        process.crawl(Probe)
        process.start(install_signal_handlers=False)
        assert observed == ['ok-fixture']
        assert sum(match for match, _ in server.calls) == 4 and all(clean for _, clean in server.calls)
        print('HTTPX, Requests, Chrome and Scrapy delivered the fixture once each without gateway credentials.')


if __name__ == '__main__':
    with offline_network() as problems:
        exercise_clients()
        assert not problems, problems
