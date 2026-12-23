"""One real Results tab with a controlled scan process and offline row transport."""
from contextlib import closing
import json
import os
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_web_row_actions as actions
from tests.support.offline_guard import offline_network


QUEUE = '/api/results/recheck-queue'


class ScanProcess:
    """Hold the desktop's real completion thread until the test finishes the scan."""

    def __init__(self):
        self.finished = threading.Event()

    def poll(self):
        return 0 if self.finished.is_set() else None

    def wait(self, timeout=None):
        if not self.finished.wait(timeout):
            raise AssertionError('Scan fixture was not released')
        return 0


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DeferredRechecksBrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        # Use the same signed rows, temporary database and mock transport as
        # the HTTP tests. The browser never has access to a real clipboard.
        actions.RowActions.setUp(self)
        self.app = self.server.app
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.scan = ScanProcess()
        self.probing, self.release = threading.Event(), threading.Event()
        self.pointer = self.home / 'exports' / 'current.json'
        self.publication = self.pointer.read_bytes()
        self.initial = self.measurements()
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.base = base
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async value => {
                if (value.includes('@')) throw new Error('unexpected credentials');
                window.fixtureCopy = value;
            }}
        });""")
        self.page = context.new_page()
        self.page.set_default_timeout(15000)
        errors = []
        self.page.on('pageerror', lambda error: errors.append(type(error).__name__))
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(self.finish)

    def fake_client(self, proxy, config):
        self.probing.set()
        if not self.release.wait(30):
            raise AssertionError('Row probe not released')
        return actions.RowActions.fake_client(self, proxy, config)

    def measurements(self):
        return dict(self.conn.execute('SELECT proxy,payload FROM results'))

    def start(self, action):
        from playwright.sync_api import expect
        settings = dict(gui.defaults(), proxies=actions.A, use_sources=False,
                        targets=self.config['targets'], attempts=1)
        with patch.object(gui.subprocess, 'Popen', return_value=self.scan):
            response = self.client.post('/api/start', json=dict(action=action, settings=settings))
        self.assertEqual(response.status_code, 200)
        self.assertIs(self.app.process, self.scan)
        self.assertTrue(self.app.running())
        self.page.goto(self.base + '#results')
        self.status = self.page.locator('#row-recheck-status')
        self.cancel = self.page.locator('#row-recheck-cancel')
        self.row = self.page.locator('#result-rows tr').filter(has_text=actions.A.partition('://')[2])
        self.other = self.page.locator('#result-rows tr').filter(has_text=actions.B.partition('://')[2])
        self.check = self.row.locator('[data-row-action=recheck]')
        self.ratio = self.row.locator('[data-col=col-uptime]')
        expect(self.page.locator('#stop')).to_be_enabled(timeout=15000)
        expect(self.check).to_be_visible(timeout=15000)
        expect(self.ratio).to_have_text('2/2')
        self.other.locator('.proxy-select-box').check()

    def finish(self):
        self.scan.finished.set()
        self.release.set()
        if self.app._wait_thread:
            self.app._wait_thread.join(20)
            self.assertFalse(self.app._wait_thread.is_alive())

    def click(self, button, route):
        with self.page.expect_response(lambda r: r.url.endswith(route)) as event:
            button.click()
        response = event.value
        self.assertEqual((response.request.method, response.status), ('POST', 200))
        return response

    def queue(self):
        from playwright.sync_api import expect
        response = self.click(self.check, QUEUE)
        body = response.request.post_data_json
        self.assertEqual(body['proxies'], [actions.A])
        self.assertEqual((body['job'], body['op'], body['scope']), (self.app.job['id'], 'recheck', 'selected'))
        self.assertTrue(body['detail_token'] and body['scope_digest'])
        self.assertEqual(response.json()['waiting'], 1)
        expect(self.status).to_contain_text('Waiting for the current scan to finish · 1')
        expect(self.cancel).to_be_visible()
        expect(self.other.locator('.proxy-select-box')).to_be_checked()
        self.assertFalse(self.probing.is_set())
        self.assertEqual(self.measurements(), self.initial)

    def test_running_scan_waits_updates_one_row_and_can_recheck_again_immediately(self):
        from playwright.sync_api import expect
        self.start('run')
        self.queue()
        self.queue()  # Double submission keeps a single entry.
        self.scan.finished.set()
        try:
            self.assertTrue(self.probing.wait(15))
            expect(self.status).to_have_text('Checking', timeout=15000)
            expect(self.cancel).to_be_hidden()
            self.assertEqual(self.measurements(), self.initial)
        finally:
            self.finish()
        expect(self.status).to_have_text('Rechecks completed: 1. Skipped: 0.', timeout=15000)
        expect(self.ratio).to_have_text('3/3', timeout=15000)
        expected = [(actions.A, target['url']) for target in self.config['targets']]
        self.assertEqual(self.calls, expected)
        self.assertFalse(self.app.running())
        response = self.click(self.check, actions.ROUTE)
        self.assertTrue(response.json()['stored'])
        self.assertEqual(response.request.post_data_json['proxies'], [actions.A])
        expect(self.ratio).to_have_text('4/4', timeout=15000)
        self.assertEqual(self.calls, expected * 2)
        final = self.measurements()
        for proxy in (actions.B, actions.V6):
            self.assertEqual(final[proxy], self.initial[proxy])
        self.assertEqual(json.loads(final[actions.A])['history']['checks'], 4)
        self.assertEqual(self.pointer.read_bytes(), self.publication)
        expect(self.page.locator('#page-results')).to_be_visible()

    def test_resumed_scan_cancel_then_copy_and_undo_denylist_on_same_tab(self):
        from playwright.sync_api import expect
        self.start('scan')
        self.queue()
        response = self.click(self.cancel, QUEUE)
        self.assertEqual(response.request.post_data_json, dict(op='cancel', job=self.app.job['id']))
        expect(self.status).to_contain_text('Rechecks completed: 0. Skipped: 1.')
        expect(self.cancel).to_be_hidden()
        self.assertTrue(self.app.running())
        self.finish()
        self.assertFalse(self.app.running())
        self.assertFalse(self.probing.is_set())
        # Wait for the post-scan table before using its signed row actions.
        expect(self.page.locator('#stop')).to_be_disabled(timeout=15000)
        expect(self.page.locator('#result-table')).to_have_attribute('aria-busy', 'false', timeout=15000)
        for fmt, expected in (('uri', actions.A), ('hostport', actions.A.partition('://')[2])):
            self.click(self.row.locator(f'[data-copy-proxy={fmt}]'), actions.ROUTE)
            self.page.wait_for_function('value => window.fixtureCopy === value', arg=expected)
        uri = json.dumps(actions.A)
        settings = {'curl': '--proxy ' + uri,
                    'Requests': 'proxies={"http": ' + uri + ', "https": ' + uri + '}',
                    'HTTPX': 'proxy=' + uri, 'Playwright': 'proxy={"server": ' + uri + '}',
                    'Scrapy': 'meta={"proxy": ' + uri + '}'}
        for client, text in settings.items():
            box = self.row.locator('[data-client-select]')
            with self.page.expect_response(lambda r: r.url.endswith(actions.ROUTE)) as reply:
                box.select_option(client)
            self.assertEqual(reply.value.request.post_data_json['format'], 'uri')
            self.page.wait_for_function('value => window.fixtureCopy === value', arg=text)
            expect(box).to_have_value('')
        self.page.once('dialog', lambda dialog: dialog.accept())
        deny = self.click(self.row.locator('[data-row-action=denylist]'), actions.ROUTE)
        self.assertEqual(deny.json()['added'], [actions.A])
        rules = self.home / 'denylist.txt'
        self.assertEqual(rules.read_text(), actions.A)
        preview = self.click(self.page.locator('#history-undo-last'), '/api/history/undo-preview')
        self.assertTrue(preview.json()['allowed'])
        undone = self.click(self.page.locator('#activity-confirm'), '/api/history/undo')
        self.assertEqual(undone.json()['undone'], deny.json()['history']['id'])
        expect(self.page.locator('#activity-dialog')).to_be_hidden()
        self.assertEqual(rules.read_text(), '')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.measurements(), self.initial)
        self.assertEqual(self.pointer.read_bytes(), self.publication)
        expect(self.page.locator('#page-results')).to_be_visible()
