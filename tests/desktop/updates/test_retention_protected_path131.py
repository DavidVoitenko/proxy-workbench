"""Use the same archived synthetic dataset for the protected CLI and desktop paths."""
from contextlib import closing
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.history import test_history_job_partition as fixture
from tests.support.web_support import ServerFixture


class ProtectedHistoryPaths(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.HistoryJobPartitionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        with closing(db.connect(case.path)) as conn:
            self.removable = case._measure(conn, case.now - 200 * fixture.DAY, fixture.A, None)[1]
            self.kept = case._measure(conn, case.now - 200 * fixture.DAY, fixture.LIVE, None)[1]
            conn.commit()
        self.before = self.ids()

    def ids(self):
        with closing(db.connect(self.case.path)) as conn:
            return {row[0] for row in conn.execute('SELECT id FROM observations')}

    def test_backup_command(self):
        def call(*args, invalid=False):
            r = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'backup', 'retention',
                                '--data', str(self.case.home), '--json', '--protect-history',
                                '--retention-hours', '168', *args], capture_output=True, timeout=30, text=True)
            self.assertNotIn('Traceback', r.stderr + r.stdout)
            self.assertEqual(r.returncode == 0, not invalid, (r.stderr + r.stdout)[:380])
            return None if invalid else json.loads(r.stdout)
        call('--target', 'results', '--apply', invalid=True)
        preview = call()
        self.assertTrue(preview['protect_history'])
        self.assertEqual(preview['total_rows'], 1)
        self.assertEqual(self.ids(), self.before)
        self.assertEqual(call('--apply')['deleted'], {'observations': 1})
        self.assertEqual(self.before - self.ids(), {self.removable})

    def test_http_refuses_bad_scope_and_requires_preview(self):
        path = '/api/maintenance/retention'
        with patch.object(version_notice.VersionNotice, 'start'), closing(ServerFixture(self.case.home)) as server:
            for body in (dict(protect_history=1), dict(protect_history=True, include=['results']),
                         dict(protect_history=True, expired_only=False)):
                self.assertEqual(server.client.post(path + '-preview', json=body).status_code, 400)
            self.assertEqual(server.client.post(path, json=dict(protect_history=True, keep_newest=1)).status_code, 400)
            self.assertEqual(self.before, self.ids())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_checkbox_preview_invalidation_and_apply(self):
        from playwright.sync_api import sync_playwright, expect
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        server = self.enterContext(closing(ServerFixture(self.case.home)))
        url = f'http://127.0.0.1:{server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(12000)
        page.goto(url + '#help')
        protect = page.locator('#retention-protect')
        protect.check()
        expect(page.locator('#retention-expired')).to_be_disabled()
        apply = page.locator('#retention-apply')
        for turn in range(2):
            with page.expect_response('**/api/maintenance/retention-preview') as res:
                page.locator('#retention-preview').click()
            self.assertEqual(res.value.status, 200, res.value.text()[:240])
            self.assertEqual(res.value.json()['total_rows'], 1)
            self.assertTrue(res.value.json()['protect_history'])
            expect(apply).to_be_enabled()
            if turn == 0:
                protect.uncheck()
                expect(apply).to_be_disabled()
                protect.check()
        self.assertEqual(self.before, self.ids())
        with page.expect_response('**/api/maintenance/retention') as res:
            apply.click()
        self.assertEqual(res.value.status, 200, res.value.text()[:240])
        self.assertEqual(res.value.json()['deleted'], {'observations': 1})
        self.assertEqual(self.before - self.ids(), {self.removable})
