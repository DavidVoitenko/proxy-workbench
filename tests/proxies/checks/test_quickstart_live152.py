"""Desktop Quick start with the production CLI and loopback HTTP responders."""
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
import time

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.test_quick_start_browser import QuickStartFixture


class QuickStartLive(QuickStartFixture):
    def listener(self, number):
        case = self

        class Reply(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def parse_request(self):
                valid = super().parse_request()
                case.requests.append((number, self.command, getattr(self, 'path', None)))
                return valid

            def do_GET(self):
                # Never forward anything. Listener zero is the target itself:
                # any direct request there is an error, even if it fails.
                ok = number and (self.path == case.target + '/full' or
                                 self.path == case.target + '/short' and number <= 3)
                self.send_response(200 if ok else 404)
                self.send_header('Content-Length', '0')
                self.end_headers()

        server = self.enterContext(HTTPServer(('127.0.0.1', 0), Reply))
        thread = Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return f'http://127.0.0.1:{server.server_port}'

    def setUp(self):
        super().setUp()
        self.requests = []
        self.target = self.listener(0)
        self.endpoints = {i: self.listener(i) for i in range(1, 25)}
        # The public collector excludes private IPs. Use the supported personal
        # list and local input, without a previous job, profile or observation.
        self.collection = self.app.create_collection({'name': 'Local'})['collection']
        rows = list(self.endpoints.values())
        result = self.app.add_collection_members(dict(collection=self.collection, proxies=rows))
        self.assertEqual(result['added'], len(rows))
        self.app.save(dict(gui.defaults(), collection=self.collection, use_sources=False,
                           proxies='\n'.join(rows)))
        self.saved = self.home / 'gui-settings.json'
        self.original = self.saved.read_bytes()
        self.browser_calls = []
        self.page.on('request', lambda request: self.browser_calls.append(request.url))

    def search(self, path, count, started):
        from playwright.sync_api import expect
        url = self.target + path
        address = self.page.locator('#quick-url')
        address.click()
        address.fill(url)
        with self.page.expect_response(self.base + 'api/start') as response:
            self.run_button.click()
        self.assertEqual(response.value.status, 200)
        body = response.value.request.post_data_json
        self.assertTrue(body['quick_start'])
        self.assertFalse(body['settings']['use_sources'])
        self.assertEqual(body['settings']['collection'], self.collection)
        args = self.app.process.args
        self.assertIn('--no-sources', args)
        self.assertIn('--cancel-on-goal', args)
        self.assertNotIn('--allow-private-endpoints', args)
        message = f'Found {count} / 20'
        if count < 20:
            message += ' · Try more countries or sources, or keep these results.'
        expect(self.status).to_have_text(message, timeout=30000)
        expect(self.rows).to_be_visible(timeout=15000)
        elapsed = time.monotonic() - started
        self.app._wait_thread.join(30)
        self.assertEqual(self.app.job.get('exit_code'), 0, (self.home / 'gui-run.log').read_text())
        shown = self.rows.input_value().splitlines()
        self.assertEqual(len(shown), count)
        self.assertEqual(len(set(shown)), count)
        published = proxytool.export_file(self.home / 'exports', 'proxies.txt')
        self.assertEqual(published.read_text().splitlines(), shown)
        self.page.locator('#quick-copy').click()
        expect(self.page.locator('#pw-toaster .pw-toast-msg').last).to_have_text('Copied')
        self.assertEqual(self.page.evaluate('window.copied'), '\n'.join(shown))
        self.assertEqual(self.saved.read_bytes(), self.original)
        self.assertEqual(self.browser_calls.count(self.base + 'api/start'), 1)
        self.assertEqual(self.browser_calls.count(self.base + 'api/download/proxies.txt'), 1)
        self.assertTrue(all(call.startswith(self.base) for call in self.browser_calls))
        # One request per tested listener. No direct availability check,
        # no second fetch for Copy, and no reuse of the previous result.
        checked = {i for i, _, _ in self.requests}
        self.assertLessEqual(checked, self.endpoints.keys())
        self.assertCountEqual(self.requests, [(i, 'GET', url) for i in checked])
        self.assertLessEqual(set(shown), {self.endpoints[i] for i in checked})
        print(f'Quick start {path}  {count}/20 in {elapsed:.2f}s, {len(checked)} HTTP requests')
        self.assertLess(elapsed, 180)
        return shown

    def test_find_and_copy_then_shortfall(self):
        from playwright.sync_api import expect
        started = time.monotonic()
        self.open(asked=False)          # Its settings are saved: somebody has worked here already.
        self.goal.click()
        self.page.keyboard.press('m')
        expect(self.goal).to_have_value('site')
        self.search('/full', 20, started)
        clicks = self.page.evaluate('window.clicks')
        self.assertEqual(clicks, ['quick-goal', 'quick-url', 'quick-run', 'quick-copy'])
        # Count a mouse selection in the native picker in place of the M key.
        self.assertLessEqual(len(clicks) + 1, 5)
        self.requests.clear()
        self.browser_calls.clear()
        shown = self.search('/short', 3, time.monotonic())
        self.assertEqual(len(self.requests), len(self.endpoints))
        self.assertCountEqual(shown, list(self.endpoints.values())[:3])
