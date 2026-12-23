"""Exercise the installed wheel's five client recipes and private Chrome/Playwright buttons.

Run with an isolated Python containing the optional clients. See docs/automation/clients.md.
The two upstream fixtures terminate all requests locally. Neither forwards traffic.
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.metadata as metadata
import io
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
LOCAL = '127.0.0.1'
ISOLATE = ['--disable-background-networking', '--disable-component-update', '--disable-sync',
           '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-quic',
           '--password-store=basic', '--use-mock-keychain', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def listen(stack, handler):
    server = stack.enter_context(ThreadingHTTPServer((LOCAL, 0), handler))
    server.calls = []
    thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
    thread.start()
    stack.callback(thread.join, 2)
    stack.callback(server.shutdown)
    return server


class PasswordFixture(BaseHTTPRequestHandler):
    """Only serve our one synthetic page after an RFC 1929 handshake."""

    def handle(self):
        self.connection.settimeout(4)
        read = self.rfile.read
        greeting = read(2)
        if len(greeting) != 2 or greeting[0] != 5 or 2 not in read(greeting[1]):
            return
        self.wfile.write(b'\x05\x02')
        if read(len(self.server.auth)) != self.server.auth:
            self.wfile.write(b'\x01\x01')
            return
        self.wfile.write(b'\x01\x00')
        if read(4) != b'\x05\x01\x00\x03':
            return
        length = int.from_bytes(read(1), 'big')
        destination = read(length + 2)
        # Background connections also terminate here. Only the exact fixture
        # destination has an HTTP handler. No request can leave loopback.
        self.wfile.write(b'\x05\x00\x00\x01' + bytes(6))
        if destination == self.server.destination:
            super().handle()
        elif self.rfile.read1(8192).startswith(b'\x16'):
            # Reject background TLS with a fatal handshake_failure alert. An
            # empty close instead would count as a broken upstream connection.
            self.wfile.write(b'\x15\x03\x03\x00\x02\x02\x28')
        else:
            self.wfile.write(b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')

    def do_GET(self):
        if self.path != self.server.target.path or self.headers.get('Host') != self.server.target.netloc:
            self.send_error(404)
            return
        self.server.calls.append(not any(name in self.headers for name in ('Authorization', 'Proxy-Authorization')))
        body = b'<html><head><title>ok-private</title><link rel="icon" href="data:,"></head></html>'
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def copy(page, button):
    page.evaluate('window.copiedRecipe = null')
    button.click()
    page.wait_for_function('typeof window.copiedRecipe === "string"')
    return page.evaluate('window.copiedRecipe')


def read_examples(page):
    # Compare every clipboard value with the reviewed examples before running
    # those examples from the checkout. Never execute arbitrary clipboard data.
    docs = (ROOT / 'docs' / 'automation/clients.md').read_text(encoding='utf-8')
    examples = re.findall(r'```python\n(.*?)\n```', docs, re.S)
    cards = page.locator('#client-examples details')
    cards.first.wait_for()
    check(cards.count() == len(examples) == 5, 'Expected exactly five matching client recipes')
    for index, code in enumerate(examples):
        card = cards.nth(index)
        card.locator('summary').click()
        steps = card.locator('ol li').all_inner_texts()
        check(3 <= len(steps) <= 7 and all(steps), 'Missing recipe steps')
        hints = card.locator('p').all_inner_texts()
        check(len(hints) >= 2 and all(hints), 'Missing expected result or troubleshooting')
        check(card.locator('code').inner_text() == code and copy(page, card.get_by_role('button')) == code,
              f'Recipe {index + 1} differs from docs/automation/clients.md')
    return examples


def private_gateway(stack, page, pw, app, chrome, home, target):
    from playwright.sync_api import expect
    from proxy_workbench.proxies.own import check as personal_check

    upstream = listen(stack, PasswordFixture)
    upstream.target = urlsplit(target)
    host = upstream.target.hostname.encode('ascii')
    upstream.destination = host + (upstream.target.port or 80).to_bytes(2, 'big')
    user, password = b'fixture', secrets.token_hex(16).encode()
    upstream.auth = b'\x01' + bytes([len(user)]) + user + bytes([len(password)]) + password

    async def resolve(endpoint):
        check((endpoint.host, endpoint.port) == ('upstream.invalid', upstream.server_port), 'Unexpected endpoint')
        return LOCAL

    stack.enter_context(patch.object(personal_check, 'resolve_address', resolve))
    page.locator('[data-tab="sources"]').click()
    panel = page.locator('#personal-proxies')

    def button(name):
        return panel.get_by_role('button', name=name, exact=True)

    button('Add my proxies').click()
    entry = b'socks5h://' + user + b':' + password + f'@upstream.invalid:{upstream.server_port}'.encode()
    panel.locator('input[type=file]').set_input_files(dict(name='fixture.txt', mimeType='text/plain', buffer=entry))
    panel.get_by_label('Password storage').select_option('session')
    button('Import valid lines').click()
    expect(panel.get_by_role('status')).to_contain_text('Added 1')
    button('My proxies').click()
    panel.get_by_label('Site to check', exact=True).fill(target)
    panel.locator('tbody input[type=checkbox]').check()
    button('Check selected').click()
    expect(button('Start private gateway')).to_be_enabled(timeout=12000)
    check(upstream.calls == [True], 'Private check did not reach the password fixture exactly once')
    page.once('dialog', lambda dialog: dialog.accept())
    button('Start private gateway').click()
    chrome_flag = copy(page, button('Chrome'))
    playwright_arg = copy(page, button('Playwright'))
    listener = app.personal.listener
    check(not listener.lan and {s.getsockname()[0] for s in listener.server.sockets} == {LOCAL},
          'Private listener is not loopback-only')
    url = f'http://{LOCAL}:{listener.port}'
    check(chrome_flag == '--proxy-server=' + url and playwright_arg == 'proxy={"server": "' + url + '"}',
          'Incorrect private gateway clipboard values')

    # Start Chrome directly, independently of Playwright and its proxy option.
    result = subprocess.run([chrome, '--headless', '--dump-dom', '--user-data-dir=' + str(home / 'chrome'),
                             *ISOLATE, chrome_flag, target], capture_output=True, timeout=30, check=True)
    check(b'<title>ok-private</title>' in result.stdout and upstream.calls == [True] * 2,
          'Chrome did not retrieve the private fixture exactly once')
    options = json.loads(playwright_arg.removeprefix('proxy='))
    with closing(pw.chromium.launch(channel='chrome', args=ISOLATE, proxy=options)) as browser:
        probe = browser.new_page(service_workers='block')
        probe.route('**/*', lambda route: route.continue_() if route.request.url == target else route.abort())
        response = probe.goto(target, timeout=10000)
        check(response.status == 200 and probe.title() == 'ok-private' and upstream.calls == [True] * 3,
              'Playwright did not retrieve the private fixture exactly once')
    button('Stop private gateway').click()
    expect(button('Chrome')).to_have_count(0)
    check(app.personal.listener is None and not listener.thread.is_alive(), 'Private listener still running')
    print('4.4 passed. Chrome and Playwright used the two UI settings and authenticated SOCKS5h fixture.')


def verify_ui(home, chrome):
    from playwright.sync_api import sync_playwright
    from tests.support.local_clients import TARGET
    from tests.support.web_support import ServerFixture

    with ExitStack() as stack:
        fixture = stack.enter_context(closing(ServerFixture(home / 'desktop')))
        fixture.app.personal._factory = lambda: None
        fixture.app.personal.schedule.background = False
        url = f'http://{LOCAL}:{fixture.server.server_port}/'
        pw = stack.enter_context(sync_playwright())
        ui = pw.chromium.launch(channel='chrome', args=[*ISOLATE, '--no-proxy-server'])
        browser = stack.enter_context(closing(ui))
        context = stack.enter_context(closing(browser.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        context.add_init_script('''Object.defineProperty(navigator, "clipboard",
            {value: {writeText: async text => {window.copiedRecipe = text;}}});''')
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(url + '#help')
        print('UI Chrome', browser.version)
        examples = read_examples(page)
        private_gateway(stack, page, pw, fixture.app, chrome, home, TARGET)
        return examples


def run_example(code, **settings):
    output = io.StringIO()
    with redirect_stdout(output):
        exec(compile(code, 'docs/automation/clients.md', 'exec'), settings)
    return output.getvalue().strip(), settings


def verify_clients(home, examples, use_chrome):
    import scrapy
    from scrapy.crawler import CrawlerProcess
    from proxy_workbench.gateway import server as gateway
    from tests.support.local_clients import Fixture, TARGET, write_export

    with ExitStack() as stack:
        upstream = listen(stack, Fixture)
        write_export(home, [f'http://{LOCAL}:{upstream.server_port}'])
        password = secrets.token_hex(16)
        runner = stack.enter_context(closing(gateway.Background(home, host=LOCAL, port=0, token=password)))
        stack.enter_context(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_PORT=str(runner.port),
                                       PROXY_WORKBENCH_GATEWAY_TOKEN=password))
        check(run_example(examples[0])[0] == '1', 'Unexpected pool size')
        print('1. Pool check passed')
        check(run_example(examples[1])[0] == f'http://{LOCAL}:{runner.port}', 'Wrong Requests proxy')
        print('2. Requests passed')
        check(run_example(examples[2])[0] == 'HTTPX ready', 'HTTPX failed')
        print('3. HTTPX passed')
        browser = examples[3]
        if use_chrome:
            browser = browser.replace('launch_chromium(pw)', 'launch_chromium(pw, channel="chrome")')
        version = run_example(browser)[0]
        check(re.fullmatch(r'[0-9]+(?:\.[0-9]+)+', version), 'Browser version missing')
        print('4. Playwright passed with', 'Chrome (documented alternative)' if use_chrome else 'Chromium', version)

        observed = []

        class Spider(scrapy.Spider):
            name = 'recipe'
            start_urls = [TARGET]

            def parse(self, response):
                observed.append(response.css('title::text').get())

        old = {'scrapy.downloadermiddlewares.retry.RetryMiddleware': None}
        _, settings = run_example(examples[4], DOWNLOADER_MIDDLEWARES=old.copy())
        middleware = settings['DOWNLOADER_MIDDLEWARES']
        check(old.items() <= middleware.items(), 'Existing middleware settings lost')
        process = CrawlerProcess(settings={'TELNETCONSOLE_ENABLED': False, 'LOG_ENABLED': False,
                                           'DOWNLOAD_TIMEOUT': 5, 'DOWNLOADER_MIDDLEWARES': middleware})
        before = runner.gateway.traffic_snapshot()['total']['requests']
        start = len(upstream.calls)
        process.crawl(Spider)
        process.start(install_signal_handlers=False)
        after = runner.gateway.traffic_snapshot()['total']['requests']
        check(observed == ['ok-fixture'] and after == before + 1 and upstream.calls[start:] == [(True, True)],
              'Scrapy did not deliver the fixture exactly once through the gateway')
        check(all(clean for _, clean in upstream.calls), 'Gateway password header leaked')
        print('5. Scrapy passed with one gateway request and no forwarded authentication header')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installed', type=Path, help='Directory populated by pip install --target')
    parser.add_argument('--chrome', type=Path, required=True, help='Installed Chrome executable for the CLI check')
    parser.add_argument('--recipe-chrome', action='store_true', help='Use the documented Chrome variant of recipe 4')
    args = parser.parse_args()
    if args.installed:
        sys.path.insert(0, str(args.installed.resolve()))
    import proxy_workbench
    package = Path(proxy_workbench.__file__).resolve().parent
    check(package != ROOT / 'proxy_workbench' and (not args.installed or package.parent == args.installed.resolve()),
          'Expected the installed wheel and found a source checkout or another installation')
    check((package.parent / f'proxy_workbench-{metadata.version("proxy-workbench")}.dist-info/WHEEL').is_file(),
          'Wheel metadata missing')
    # Import the checkout fixtures only after resolving the installed package.
    sys.path.insert(0, str(ROOT))
    from tests.support.offline_guard import offline_network
    for name in ('proxy-workbench', 'requests', 'httpx', 'scrapy', 'playwright'):
        print(name, metadata.version(name))
    with offline_network() as problems, tempfile.TemporaryDirectory() as folder:
        home = Path(folder)
        examples = verify_ui(home, args.chrome.resolve())
        verify_clients(home / 'pool', examples, args.recipe_chrome)
        problems.collect_children()
        check(not problems, 'Unexpected non-loopback network attempt')
    print('9.3 partial. Four verbatim recipes and one Chrome variant passed. Bundled Chromium was not tested.'
          if args.recipe_chrome else '9.3 execution passed with all five verbatim recipes.')


if __name__ == '__main__':
    main()
