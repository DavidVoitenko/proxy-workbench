"""Local private results in the Desktop search form, including revalidation on export."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import add_candidate, store_profile, store_result


class SavedSearch(unittest.TestCase):
    _job_runner = None

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.conn = self.enterContext(proxytool.Workbench(self.data)).conn
        self.group = db.create_collection(self.conn, 'Local')
        store_profile(self.conn, 'personal', dict(targets=[dict(url='https://service.invalid/ready')]))
        self.addresses = [f'http://192.0.2.{i}:8080' for i in range(1, 6)]
        now = time.time()
        for i, (address, latency) in enumerate(zip(self.addresses, (240, None, 40.5, 0, 12))):
            endpoint = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
            row = dict(endpoint_id=endpoint, checked_at=now-10, valid_until=now+600-i, check_passed=i != 4,
                       min_target_reliability=1.0, latency_ms=latency)
            store_result(self.conn, ('personal', address, row), collection_id=self.group)
            self.conn.execute("INSERT INTO candidate_meta(proxy,country) VALUES (?,?)",
                              (address, 'DE' if i == 3 else 'NL'))
        self.payload = dict(action='saved', collection_id=self.group, profile_id='personal',
                            profile_revision=1, want=5, max_items=5, protocol='http', countries='NL, DE')

    def read(self, **changes):
        return collection_find.handler(self, dict(self.payload, **changes))

    def test_no_worker_or_writes_and_filter_before_limit(self):
        before = self.conn.execute('PRAGMA data_version').fetchone()[0]
        with patch.object(jobrunner, 'notify_queued') as notify:
            result = self.read()
            self.assertTrue(result['ok'], result)
            self.assertEqual([row['proxy'] for row in result['items']], [self.addresses[i] for i in (3, 2, 0, 1)])
            self.assertNotIn('latency_ms', result['items'][-1])
            self.assertEqual((result['requests'], result['missing'], result['cached_only']), (0, 1, True))
            filtered = self.read(max_latency_ms=40.5)
            self.assertEqual([row['latency_ms'] for row in filtered['items']], [0, 40.5])
            self.assertEqual(self.read(want=1, countries='nl')['items'], filtered['items'][1:])
            self.assertEqual(self.read(max_latency_ms=20, countries='NL')['items'], [])
            self.assertEqual(self.read(protocol='socks5')['items'], [])
            notify.assert_not_called()
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone()[0], before)

    def test_strict_modes_and_current_access(self):
        for value in (True, 0, -1, '1', 600001, None, float('nan'), float('inf')):
            self.assertFalse(self.read(max_latency_ms=value)['ok'])
        for option in (dict(confirm=True), dict(workers=1), dict(job_id='anything'), dict(sort='other'),
                       dict(action='start', confirm=True, max_latency_ms=1), dict(profile_revision=2),
                       dict(collection_id=db.PUBLIC_COLLECTION_ID), dict(want=6)):
            self.assertFalse(self.read(**option)['ok'])
        self.assertEqual(self.read(max_latency_ms=1)['found'], 1)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(self.addresses[3]),))
        self.assertEqual(self.read(max_latency_ms=1)['items'], [])
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='personal'")
        self.assertEqual(self.read(), dict(ok=False, code='changed'))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_desktop_saved_export_and_return_to_active_search(self):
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
        page.set_default_timeout(10000)
        requests, errors = [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('request', lambda req: requests.append(req.post_data_json)
                if req.url == base + 'api/collection-find' else None)
        page.goto(base)
        page.locator('#collection-find summary').first.click()
        page.locator('#find-desk-profile').select_option('0')
        mode = page.locator('#find-desk-savedOnly')
        run = page.locator('#find-desk-start')
        output = page.locator('#collection-find textarea')
        permission = page.locator('#find-desk-permission')
        limit = page.locator('#find-desk-maxLatency')
        expect(run).to_be_disabled()
        mode.check()
        expect(permission).to_be_hidden()
        expect(page.locator('#find-desk-deadline')).to_be_hidden()
        page.locator('#find-desk-want').fill('2')
        limit.fill('40.5')
        run.click()
        expect(output).to_have_value(re.compile('40.5 ms.*valid until'))
        self.assertEqual(requests[-1]['action'], 'saved')
        self.assertNotIn('confirm', requests[-1])
        self.assertNotIn('deadline', requests[-1])
        page.locator('#collection-find').get_by_role('button', name='Copy', exact=True).click()
        expect(run).to_be_enabled()
        self.assertEqual(page.evaluate('window.copied'), self.addresses[3] + '\n' + self.addresses[2] + '\n')
        page.locator('#collection-find summary').first.click()
        expect(output).to_have_value('')
        page.locator('#collection-find summary').first.click()
        expect(output).to_be_hidden()
        limit.fill('0')
        self.assertFalse(limit.evaluate('input => input.checkValidity()'))
        limit.fill('')
        run.click()
        expect(output).to_be_visible()
        self.assertNotIn('max_latency_ms', requests[-1])
        limit.fill('50')
        expect(output).to_have_value('')
        run.click()
        expect(output).to_be_visible()
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[3]),))
        downloads = []
        page.on('download', lambda item: downloads.append(item))
        export = page.locator('#find-desk-saveJson')
        export.click()
        expect(output).not_to_have_value(re.compile(re.escape(self.addresses[3])))
        self.assertFalse(downloads)
        with page.expect_download() as pending:
            export.click()
        report = json.loads(Path(pending.value.path()).read_text(encoding='utf-8'))
        self.assertEqual([row['proxy'] for row in report['items']], [self.addresses[2]])
        self.assertEqual(report['max_latency_ms'], 50)
        self.assertEqual({r['action'] for r in requests}, {'options', 'saved'})
        server.app._job_runner = jobrunner.runner_for(self.data)
        mode.uncheck()
        expect(output).to_have_value('')
        expect(limit).to_be_hidden()
        expect(permission).not_to_be_checked()
        permission.check()
        run.click()
        expect(page.locator('#find-desk-stop')).to_be_visible()
        start, = [r for r in requests if r['action'] == 'start']
        self.assertNotIn('max_latency_ms', start)
        self.assertNotIn('sort', start)
        self.assertFalse(errors)
