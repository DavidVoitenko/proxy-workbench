"""Saved Desktop results obey the remaining lifetime on screen and on delivery."""
from contextlib import closing
from datetime import datetime, timezone
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.jobs import test_saved222 as fixture
from tests.support.web_support import ServerFixture


class RemainingLifetime(unittest.TestCase):
    _job_runner = None
    setUp = fixture.SavedSearch.setUp
    read = fixture.SavedSearch.read

    def test_strict_integer_threshold_before_ranking(self):
        before = self.conn.execute('PRAGMA data_version').fetchone()
        for value in (True, False, -1, 86401, None, '5', 1.5, 3.0, float('nan'), float('inf')):
            self.assertEqual(self.read(min_valid_seconds=value), dict(ok=False, code='invalid'))
        self.assertFalse(self.read(action='start', confirm=True, min_valid_seconds=0)['ok'])
        now = self.conn.execute('SELECT max(valid_until) FROM results').fetchone()[0] - 600
        with patch('time.time', return_value=now), patch.object(jobrunner, 'notify_queued') as notify:
            self.assertEqual(self.read()['items'], self.read(min_valid_seconds=0)['items'])
            self.assertEqual(self.read(min_valid_seconds=86400)['found'], 0)
            result = self.read(want=1, min_valid_seconds=598, max_latency_ms=240)
            self.assertEqual([row['proxy'] for row in result['items']], self.addresses[:1])
            self.assertEqual((result['min_valid_seconds'], result['requests']), (598, 0))
            self.assertEqual(self.read(min_valid_seconds=598, max_latency_ms=40.5)['found'], 0)
            notify.assert_not_called()
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone(), before)

    def deadline(self, index, seconds):
        until = time.time() + seconds
        self.conn.execute("UPDATE results SET valid_until=?, payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (until, until, self.addresses[index]))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_open_panel_expiry_replacement_revocation_and_late_reply(self):
        from playwright.sync_api import expect, sync_playwright
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        server = self.enterContext(closing(ServerFixture(self.data)))
        base = f'http://127.0.0.1:{server.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async text => {window.copied = text;}}
        });""")
        page = context.new_page()
        page.clock.install()
        page.set_default_timeout(10000)
        requests, errors = [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('request', lambda req: requests.append(req.post_data_json)
                if req.url == base + 'api/collection-find' else None)
        page.goto(base)
        panel = page.locator('#collection-find')
        panel.locator('summary').first.click()
        page.locator('#find-desk-profile').select_option('0')
        mode = page.locator('#find-desk-savedOnly')
        run = page.locator('#find-desk-start')
        output = panel.locator('textarea')
        progress = panel.locator('progress')
        minimum = page.locator('#find-desk-minValidSeconds')
        copy = panel.get_by_role('button', name='Copy', exact=True)
        expect(minimum).to_be_hidden()
        mode.check()
        expect(minimum).to_have_value('0')
        for value in ('-1', '1.5', '86401'):
            minimum.fill(value)
            self.assertFalse(minimum.evaluate('input => input.checkValidity()'))
        minimum.fill('60')
        page.locator('#find-desk-want').fill('2')
        page.locator('#find-desk-maxLatency').fill('250')
        self.deadline(3, 120)
        self.deadline(2, 330)
        run.click()
        expect(progress).to_have_attribute('value', '2')
        self.assertIn(self.addresses[3], output.input_value())
        original = requests.copy()
        page.clock.fast_forward(80000)
        expect(progress).to_have_attribute('value', '1')
        self.assertNotIn(self.addresses[3], output.input_value())
        self.assertIn(self.addresses[2], output.input_value())
        self.assertEqual(requests, original)
        # Reflect the same expiry in the server's clock and ask for replacements.
        self.deadline(3, 40)
        run.click()
        expect(progress).to_have_attribute('value', '2')
        self.assertIn(self.addresses[0], output.input_value())
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('a',?,'basic',1)",
                          (db.endpoint_id(self.addresses[2]),))
        self.assertFalse(output.evaluate("""list => {
            list.select();
            return list.dispatchEvent(new ClipboardEvent('copy', {cancelable:true}));
        }"""))
        expect(progress).to_have_attribute('value', '1')
        self.assertIsNone(page.evaluate('window.copied'))
        self.assertNotIn(self.addresses[2], output.input_value())
        copy.click()
        expect(run).to_be_enabled()
        self.assertEqual(page.evaluate('window.copied'), self.addresses[0] + '\n')
        page.evaluate('window.copied = null')

        # Jump past expiry while sending a copy request, without firing timers.
        def delayed(route):
            page.clock.set_system_time(datetime.fromtimestamp(time.time() + 700, tz=timezone.utc))
            route.continue_()

        page.route('**/api/collection-find', delayed, times=1)
        copy.click()
        expect(run).to_be_enabled()
        expect(progress).to_have_attribute('value', '0')
        expect(output).to_have_value('')
        expect(output).to_be_hidden()
        self.assertIsNone(page.evaluate('window.copied'))
        self.assertEqual({r['action'] for r in requests}, {'options', 'saved'})
        for request in requests:
            if request['action'] == 'saved':
                self.assertEqual((request['min_valid_seconds'], request['max_latency_ms']), (60, 250))
                self.assertNotIn('confirm', request)
        mode.uncheck()
        expect(minimum).to_be_hidden()
        expect(page.locator('#find-desk-permission')).not_to_be_checked()
        self.assertFalse(errors)
