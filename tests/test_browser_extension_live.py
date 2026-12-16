"""Opt-in extension checks with disposable profiles. See docs/browser-extension.md."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import zipfile

from tests.test_browser_extension import builder


class LoopbackHandler(BaseHTTPRequestHandler):
    """Distinguish a direct GET from a proxy GET. Never forward anything."""

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(f'{self.server.server_port} {self.path}'.encode())

    def log_message(self, *args):
        pass


@contextmanager
def listener():
    with ThreadingHTTPServer(('127.0.0.1', 0), LoopbackHandler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.1})
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def marionette_message(stream):
    # Firefox's built-in local WebDriver transport uses byte-counted JSON.
    size = bytearray()
    while (c := stream.read(1)) != b':':
        if not c.isdigit() or len(size) > 6:
            raise ValueError('Invalid Marionette frame')
        size.extend(c)
    return json.loads(stream.read(int(size)))


class BrowserExtensionLive(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.profile = self.root / 'profile'
        self.profile.mkdir()

    def package(self, target):
        result = builder.build_extension(target, out_dir=self.root / 'dist', unpack=True)
        item, = result['artifacts']
        verification = builder.verify_archive(item['zip'], target=target, expected_sha256=item['sha256'])
        self.assertTrue(verification['ok'], verification)
        print(target, 'SHA-256', verification['sha256'])
        folder = Path(item['unpacked_dir'])
        with zipfile.ZipFile(item['zip']) as archive:
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()},
                             {name: archive.read(name) for name in archive.namelist()})
        return folder

    @unittest.skipUnless(os.getenv('PWB_EXTENSION_CHROMIUM'), 'set PWB_EXTENSION_CHROMIUM to a test executable')
    def test_chromium_routes(self):
        from playwright.sync_api import expect, sync_playwright
        from proxy_workbench import browser_groups, group_ports

        folder = self.package('chrome')
        origin, first, second = [self.enterContext(listener()) for _ in range(3)]
        rows = [dict(id=f'{port:016d}', name=f'Test {country}', country=country, port=port,
                     protocol='http', max_latency=0, tag='', pool_id='', selection=None,
                     limit_bytes=None, used_bytes=0, period='total', period_start=None)
                for country, port in [('DE', first), ('PL', second)]]
        (self.root / group_ports.CONFIG).write_text(json.dumps(dict(schema=1, groups=rows)), encoding='utf-8')
        groups = self.root / 'groups.json'
        ids = [row['id'] for row in rows]
        plan = browser_groups.preview(self.root, ids)
        browser_groups.export(self.root, ids, confirm=plan['confirm'], out=groups)
        playwright = self.enterContext(sync_playwright())
        context = playwright.chromium.launch_persistent_context(
            self.profile, executable_path=os.environ['PWB_EXTENSION_CHROMIUM'],
            chromium_sandbox=True, ignore_default_args=True, args=[
                '--headless', '--enable-automation', '--remote-debugging-pipe', '--use-mock-keychain',
                '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-component-update',
                '--disable-background-networking', '--no-proxy-server',
                '--host-resolver-rules=MAP *.test 127.0.0.1, MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1',
                f'--user-data-dir={self.profile}', f'--load-extension={folder}',
                f'--disable-extensions-except={folder}', 'about:blank',
            ])
        self.addCleanup(context.close)
        print('Chromium', context.browser.version)
        popup = context.new_page()
        popup.goto('chrome://extensions/')
        item = popup.locator('extensions-item').filter(has_text='Proxy Workbench Local Port')
        extension_id = item.get_attribute('id', timeout=15000)
        url = f'chrome-extension://{extension_id}/popup.html'
        popup.goto(url)
        field = popup.locator
        endpoint, toggle, badge = field('#endpoint-value'), field('#toggle-btn'), field('#status-badge')
        expect(field('#country-select option')).to_have_count(1)
        field('#import-input').set_input_files(groups)
        expect(endpoint).to_contain_text(str(first))
        broken = self.root / 'broken.json'
        broken.write_bytes(groups.read_bytes().replace(b'Local', b'\xffocal'))
        field('#import-input').set_input_files(broken)
        expect(field('#feedback')).to_contain_text('UTF-8')
        expect(field('#group-select option').first).to_contain_text(f'Local {first}')

        def probe(host='route.test', via=None):
            page = context.new_page()
            try:
                address = f'http://{host}:{origin}/check'
                page.goto(address, timeout=10000)
                expected = f'{via} {address}' if via else f'{origin} /check'
                expect(page.locator('body')).to_have_text(expected)
                print(host, 'received by', via or origin, 'proxy' if via else 'direct')
            finally:
                page.close()

        probe()
        for country, port in [('PL', second), ('DE', first)]:
            field('#country-select').select_option(country)
            expect(endpoint).to_contain_text(str(port))
            toggle.click()
            expect(badge).to_have_text('Подключено')
            expect(field('#group-select')).to_be_disabled()
            probe(via=port)
            probe('127.0.0.1')
            toggle.click()
            expect(badge).to_have_text('Отключено')
            probe()

        field('summary').first.click()
        field('#mode-select').select_option('sites')
        field('#site-list').fill(f'route.test {second}')
        field('#duration-select').select_option('5')
        popup.once('dialog', lambda dialog: dialog.accept())
        field('#save-settings').click()
        expect(endpoint).to_have_text('По назначениям сайтов')
        popup.once('dialog', lambda dialog: dialog.accept())
        toggle.click()
        expect(badge).to_have_text('Подключено')
        popup.reload()
        expect(field('#session-remaining')).to_be_visible()
        alarm, = popup.evaluate('chrome.alarms.getAll()')
        self.assertEqual(alarm['name'], 'pwb_session_end_v1')
        probe(via=second)
        probe('other.test')
        if os.getenv('PWB_EXTENSION_WAIT_EXPIRY') == '1':
            popup.close()
            time.sleep(310)
            probe()  # Verify background release before opening the UI.
            popup = context.new_page()
            popup.goto(url)
            field = popup.locator
            expect(field('#clear-btn')).to_be_enabled()
        else:
            toggle.click()
        expect(field('#status-badge')).to_have_text('Отключено')
        self.assertEqual(popup.evaluate('chrome.alarms.getAll()'), [])
        field('summary').last.click()
        with popup.expect_download() as downloaded:
            field('#export-settings').click()
        settings = self.root / 'settings.json'
        downloaded.value.save_as(settings)
        self.assertEqual(json.loads(settings.read_text(encoding='utf-8'))['mode'], 'sites')
        field('#clear-btn').click()
        expect(field('#endpoint-value')).to_have_text('Не выбран')
        expect(field('#toggle-btn')).to_be_disabled()
        field('#settings-file').set_input_files(settings)
        expect(field('#settings-diff')).to_contain_text('route.test')
        field('#confirm-scope').check()
        field('#confirm-settings').check()
        field('#apply-settings').click()
        expect(field('#endpoint-value')).to_have_text('По назначениям сайтов')
        expect(field('#status-badge')).to_have_text('Отключено')
        field('#undo-settings').click()
        field('#confirm-settings').check()
        field('#apply-settings').click()
        expect(field('#endpoint-value')).to_have_text('Не выбран')
        expect(field('#toggle-btn')).to_be_disabled()

    @unittest.skipUnless(os.getenv('PWB_EXTENSION_FIREFOX'), 'set PWB_EXTENSION_FIREFOX to a test executable')
    def test_firefox_temporary_install(self):
        folder = self.package('firefox')
        prefs = {
            'marionette.port': 0, 'network.dns.forceResolve': '127.0.0.1', 'network.trr.mode': 5,
            'network.proxy.type': 0, 'network.captive-portal-service.enabled': False,
            'network.connectivity-service.enabled': False, 'browser.shell.checkDefaultBrowser': False,
            'browser.aboutwelcome.enabled': False, 'browser.newtabpage.enabled': False,
            'network.prefetch-next': False, 'network.dns.disablePrefetch': True,
        }
        (self.profile / 'user.js').write_text(''.join(
            f'user_pref("{key}", {json.dumps(value)});\n' for key, value in prefs.items()), encoding='utf-8')
        with subprocess.Popen([os.environ['PWB_EXTENSION_FIREFOX'], '-no-remote', '-headless',
                               '-marionette', '-profile', str(self.profile), 'about:blank']) as browser:
            try:
                port = self.profile / 'MarionetteActivePort'
                deadline = time.monotonic() + 30
                while not (port.is_file() and port.read_text().strip()):
                    if browser.poll() is not None or time.monotonic() >= deadline:
                        self.fail('Firefox did not open its temporary WebDriver session')
                    time.sleep(0.1)
                address = ('127.0.0.1', int(port.read_text()))
                with socket.create_connection(address, timeout=30) as conn, conn.makefile('rb') as stream:
                    self.assertEqual(marionette_message(stream)['applicationType'], 'gecko')

                    def command(number, name, **params):
                        request = json.dumps([0, number, name, params]).encode()
                        conn.sendall(str(len(request)).encode() + b':' + request)
                        kind, reply, error, result = marionette_message(stream)
                        self.assertEqual((kind, reply, error), (1, number, None))
                        return result

                    session = command(1, 'WebDriver:NewSession')
                    self.assertTrue(self.profile.samefile(session['capabilities']['moz:profile']))
                    print('Firefox', session['capabilities']['browserVersion'])
                    addon = command(2, 'Addon:Install', path=str(folder), temporary=True)
                    self.assertEqual(addon['value'], 'local-port@proxy-workbench.local')
                    command(3, 'Addon:Uninstall', id=addon['value'])
                    command(4, 'Marionette:Quit', flags=['eForceQuit'])
                browser.wait(timeout=15)
            finally:
                if browser.poll() is None:
                    browser.kill()
