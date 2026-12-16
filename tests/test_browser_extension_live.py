"""Opt-in extension checks with disposable profiles. See docs/browser-extension.md."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import shutil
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
        if self.server.requests is not None and '/pwb-' not in self.path:
            self.send_response(204)  # Ignore unrelated Firefox requests such as favicons.
            self.end_headers()
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(f'{self.server.server_port} {self.path}'.encode())
        if self.server.requests is not None:
            self.server.requests.put((self.server.server_port, self.headers['Host'], self.path))

    def log_message(self, *args):
        pass


@contextmanager
def listener(requests=None):
    with ThreadingHTTPServer(('127.0.0.1', 0), LoopbackHandler) as server:
        server.requests = requests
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

    def export_groups(self, first, second):
        from proxy_workbench import browser_groups, group_ports

        rows = [dict(id=f'{port:016d}', name=f'Test {country}', country=country, port=port,
                     protocol='http', max_latency=0, tag='', pool_id='', selection=None,
                     limit_bytes=None, used_bytes=0, period='total', period_start=None)
                for country, port in [('DE', first), ('PL', second)]]
        (self.root / group_ports.CONFIG).write_text(json.dumps(dict(schema=1, groups=rows)), encoding='utf-8')
        groups = self.root / 'groups.json'
        ids = [row['id'] for row in rows]
        plan = browser_groups.preview(self.root, ids)
        browser_groups.export(self.root, ids, confirm=plan['confirm'], out=groups)
        return groups

    @unittest.skipUnless(os.getenv('PWB_EXTENSION_CHROMIUM'), 'set PWB_EXTENSION_CHROMIUM to a test executable')
    def test_chromium_routes(self):
        from playwright.sync_api import expect, sync_playwright

        folder = self.package('chrome')
        origin, first, second = [self.enterContext(listener()) for _ in range(3)]
        groups = self.export_groups(first, second)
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
    def test_firefox_routes(self):
        folder = self.package('firefox')
        requests = queue.Queue()
        origin, first, second = [self.enterContext(listener(requests)) for _ in range(3)]
        groups = self.export_groups(first, second)
        instrumented = shutil.copytree(folder, self.root / 'instrumented')
        manifest_path = instrumented / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        manifest['background']['scripts'].append('test.js')
        manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
        (instrumented / 'test.js').write_text(
            f'const originPort = {origin}, groupsText = {json.dumps(groups.read_text(encoding="utf-8"))};\n'
            + FIREFOX_TEST, encoding='utf-8')

        def verify_request(phase, via=None):
            name = '127.0.0.1' if phase.startswith('local-') else 'route.test'
            host = f'{name}:{origin}'
            target = f'/pwb-{phase}'
            try:
                received = requests.get(timeout=15)
            except queue.Empty:
                self.fail(f'No Firefox request for {phase}')
            self.assertEqual(received, (via or origin, host, f'http://{host}{target}' if via else target))
            print(phase, 'received by', received[0], 'proxy' if via else 'direct', received[2])

        prefs = {
            'marionette.port': 0, 'network.dns.forceResolve': '127.0.0.1', 'network.trr.mode': 5,
            'network.proxy.type': 0, 'network.captive-portal-service.enabled': False,
            'network.connectivity-service.enabled': False, 'browser.shell.checkDefaultBrowser': False,
            'browser.aboutwelcome.enabled': False, 'browser.newtabpage.enabled': False,
            'network.prefetch-next': False, 'network.dns.disablePrefetch': True,
            'datareporting.healthreport.uploadEnabled': False, 'network.http.speculative-parallel-limit': 0,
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
                    addon = command(4, 'Addon:Install', path=str(instrumented), temporary=True,
                                    allowPrivateBrowsing=True)
                    verify_request('before')
                    for country, via in [('PL', second), ('DE', first)]:
                        verify_request(country, via)
                        verify_request(f'local-{country}')
                        verify_request(f'off-{country}')
                    verify_request('cleared')
                    command(5, 'Addon:Uninstall', id=addon['value'])
                    command(6, 'WebDriver:Navigate', url=f'http://route.test:{origin}/pwb-uninstalled')
                    verify_request('uninstalled')
                    command(7, 'Marionette:Quit', flags=['eForceQuit'])
                browser.wait(timeout=15)
            finally:
                if browser.poll() is None:
                    browser.kill()


# This extra background script is only present in the disposable test copy.
# Run the shipped popup in its own document without navigating WebDriver to it.
FIREFOX_TEST = r"""
(async () => {
  const panel = document.createElement("iframe");
  panel.src = browser.runtime.getURL("popup.html");
  document.body.append(panel);
  const el = id => panel.contentDocument.getElementById(id);
  const wait = async (label, check) => {
    const end = Date.now() + 5000;
    while (!check()) {
      if (Date.now() > end) throw new Error(label);
      await new Promise(resolve => setTimeout(resolve, 50));
    }
  };
  const probe = async (phase, host = "route.test") => {
    const url = "http://" + host + ":" + originPort + "/pwb-" + phase;
    // tabs.get() can report "complete" for the blank page before navigation starts.
    const tab = await browser.tabs.create({url: "about:blank", active: false});
    let loading = false, complete = false;
    const updated = (id, change) => {
      if (id !== tab.id) return;
      if (change.status === "loading") loading = true;
      if (loading && change.status === "complete") complete = true;
    };
    browser.tabs.onUpdated.addListener(updated);
    try {
      await browser.tabs.update(tab.id, {url});
      await wait(phase, () => complete);
    } finally {
      browser.tabs.onUpdated.removeListener(updated);
      await browser.tabs.remove(tab.id);
    }
  };
  try {
    await wait("initial", () => el("country-select")?.options.length === 1);
    const files = new DataTransfer();
    files.items.add(new File([groupsText], "groups.json", {type:"application/json"}));
    el("import-input").files = files.files;
    el("import-input").dispatchEvent(new Event("change"));
    await wait("import", () => !el("toggle-btn").disabled);
    await wait("initial-group", () => el("group-select").options.length === 2);
    await probe("before");
    for (const {country, port} of JSON.parse(groupsText).groups.reverse()) {
      el("country-select").value = country;
      el("country-select").dispatchEvent(new Event("change"));
      await wait("country", () => el("endpoint-value").textContent.includes(":" + port + " "));
      el("toggle-btn").click();
      await wait("connect", () => el("status-badge").textContent === "Подключено" && el("group-select").disabled);
      await probe(country);
      await probe("local-" + country, "127.0.0.1");
      el("toggle-btn").click();
      await wait("disconnect", () => el("status-badge").textContent === "Отключено" && !el("group-select").disabled);
      await probe("off-" + country);
    }
    el("clear-btn").click();
    await wait("clear", () => el("toggle-btn").disabled && el("endpoint-value").textContent === "Не выбран");
    await browser.tabs.create({url: "http://route.test:" + originPort + "/pwb-cleared", active: false});
  } catch (error) {
    await probe("error-" + encodeURIComponent(error.message), "127.0.0.1");
  }
})();
"""
