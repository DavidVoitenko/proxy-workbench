"""One local saved comparison, one selected list for delivery."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.own.search import match_batch as private_match_batch
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.jobs import test_saved222 as fixture
from tests.support.web_support import ServerFixture
from tests.support.workbench_support import store_profile


class SavedComparison(unittest.TestCase):
    _job_runner = None
    setUp = fixture.SavedSearch.setUp

    def batch(self, groups, **changes):
        request = dict(action='saved_batch', collection_id=self.group, profile_id='personal',
                       profile_revision=1, groups=groups)
        return collection_find.handler(self, dict(request, **changes))

    def test_one_snapshot_no_worker_and_same_order_as_single_searches(self):
        before = self.conn.execute('PRAGMA data_version').fetchone()
        groups = [dict(want=2, countries='DE,NL'), dict(want=3, countries='nl', max_latency_ms=40.5),
                  dict(want=2, protocol='socks5'), dict(want=1, min_valid_seconds=900),
                  dict(want=4, max_items=4), dict(want=4), dict(want=1), dict(want=2, countries='DE')]
        with patch.object(private_match_batch, 'read', wraps=private_match_batch.read) as reader, \
                patch.object(jobrunner, 'notify_queued') as notify:
            result = self.batch(groups)
            self.assertTrue(result['ok'], result)
            reader.assert_called_once()
            self.assertEqual((result['requests'], result['bytes'], result['cached_only']), (0, 0, True))
            self.assertGreater(result['as_of'], 0)
            for group, row in zip(groups, result['groups'], strict=True):
                single = collection_find.handler(self, dict(action='saved', collection_id=self.group,
                                                           profile_id='personal', profile_revision=1, **group))
                self.assertEqual(row['sort'], 'latency')
                self.assertNotIn('as_of', row)
                for key in ('items', 'found', 'eligible', 'missing', 'countries', 'min_valid_seconds'):
                    self.assertEqual(row[key], single[key])
            notify.assert_not_called()
        self.assertEqual(self.batch(groups[:1])['groups'], result['groups'][:1])
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone(), before)

    def test_closed_schema_and_entire_batch_refused(self):
        first = dict(want=500, countries='DE,NL')
        with patch.object(private_match_batch, 'read') as reader:
            for groups in ([], [first] * 9, [first, dict(want=501)], [first, None],
                           [first, dict(want=2, max_items=1)], [first, dict(want=True)],
                           [first, dict(want=1, max_latency_ms=0)], [first, dict(want=1, min_valid_seconds=-1)],
                           [first, dict(want=1, confirm=True)], [first, dict(want=1, profile_id='personal')],
                           [first, dict(want=1, collection_id=self.group)]):
                self.assertEqual(self.batch(groups), dict(ok=False, code='invalid'))
            self.assertEqual(self.batch([first, dict(want=1, countries='ZZ')]), dict(ok=False, code='countries'))
            self.assertEqual(self.batch([first, dict(first, countries='nl,de')]),
                             dict(ok=False, code='duplicateFilter'))
            for field in ('confirm', 'workers', 'max_requests', 'job_id', 'want'):
                self.assertEqual(self.batch([first], **{field: 1}), dict(ok=False, code='invalid'))
            reader.assert_not_called()
        self.assertFalse(self.batch([first], collection_id=db.PUBLIC_COLLECTION_ID)['ok'])
        self.assertFalse(self.batch([first], profile_revision=2)['ok'])
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='personal'")
        self.assertEqual(self.batch([first]), dict(ok=False, code='changed'))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_comparison_expiry_selection_export_and_context_changes(self):
        from playwright.sync_api import expect, sync_playwright
        store_profile(self.conn, 'second', dict(targets=[dict(url='https://service.invalid/other')]))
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
        profile = panel.locator('#find-desk-profile')
        profile.select_option('0')
        mode = panel.locator('#find-desk-savedOnly')
        add = panel.get_by_role('button', name='Add filter')
        run = panel.locator('#find-desk-start')
        result = panel.locator('textarea')
        options = panel.get_by_role('radio')
        expect(add).to_be_hidden()
        mode.check()
        panel.locator('#find-desk-countries').fill('DE')
        panel.locator('#find-desk-want').fill('2')
        panel.locator('#find-desk-minValidSeconds').fill('550')
        add.click()
        extra = panel.get_by_role('group', name='Filter 2')
        expect(extra.get_by_label('Endpoint countries')).to_have_value('DE')
        run.click()
        expect(panel.get_by_role('status')).to_contain_text('identical')
        extra.get_by_label('Endpoint countries').fill('NL')
        extra.get_by_label('Remaining validity').fill('0')
        extra.get_by_label('Max latency').fill('40.5')
        run.click()
        expect(options).to_have_count(2)
        expect(options.first).to_have_accessible_name(re.compile(r'Filter 1.*Found 1 of 2.*Still needed 1.*DE.*550'))
        expect(options.last).to_have_accessible_name(re.compile(r'Filter 2.*Found 1 of 2.*NL.*40\.5'))
        page.set_viewport_size(dict(width=375, height=800))
        for box in (extra, panel.get_by_role('radiogroup')):
            self.assertTrue(box.evaluate('e => e.scrollWidth <= e.clientWidth + 1'))
        expect(result).to_have_value(re.compile(re.escape(self.addresses[3])))
        original = requests.copy()
        options.first.press('ArrowDown')
        expect(options.last).to_be_checked()
        expect(result).to_have_value(re.compile(re.escape(self.addresses[2])))
        page.clock.fast_forward(65000)
        expect(options.first).to_have_accessible_name(re.compile('Found 0 of 2.*Still needed 2'))
        self.assertEqual(requests, original)
        options.first.check()
        expect(result).to_be_hidden()
        options.last.check()
        run.click()
        expect(options.last).to_be_checked()
        expect(result).to_have_value(re.compile(re.escape(self.addresses[2])))
        copy = panel.get_by_role('button', name='Copy', exact=True)
        copy.click()
        expect(run).to_be_enabled()
        self.assertEqual(page.evaluate('window.copied'), self.addresses[2] + '\n')
        with page.expect_download() as download:
            panel.locator('#find-desk-saveJson').click()
        report = json.loads(Path(download.value.path()).read_text())
        self.assertNotIn('groups', report)
        self.assertEqual(report['countries'], ['NL'])
        self.assertEqual(report['max_latency_ms'], 40.5)
        self.assertEqual([row['proxy'] for row in report['items']], [self.addresses[2]])
        with page.expect_download() as download:
            panel.locator('#find-desk-saveText').click()
        self.assertEqual(Path(download.value.path()).read_text(), self.addresses[2] + '\n')
        self.assertEqual(requests[-4:], [original[-1]] * 4)
        page.evaluate('window.copied = null')
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?",
                          (db.endpoint_id(self.addresses[2]),))
        copy.click()
        expect(result).to_be_hidden()
        self.assertIsNone(page.evaluate('window.copied'))
        expect(options.last).to_be_checked()
        extra.get_by_label('Max latency').fill('')
        expect(options).to_have_count(0)
        run.click()
        expect(options).to_have_count(2)
        panel.locator('summary').first.click()
        expect(result).to_have_value('')
        panel.locator('summary').first.click()
        expect(options).to_have_count(0)
        expect(extra).to_be_visible()
        run.click()
        expect(options).to_have_count(2)
        profile.select_option('1')
        expect(options).to_have_count(0)
        expect(extra).to_have_count(0)
        expect(result).to_have_value('')
        for _ in range(7):
            add.click()
        expect(add).to_be_disabled()
        extra.get_by_label('Working addresses needed').fill('1000')
        self.assertFalse(panel.locator('#find-desk-want').evaluate('e => e.checkValidity()'))
        panel.get_by_role('button', name='Remove filter 2').click()
        self.assertTrue(panel.locator('#find-desk-want').evaluate('e => e.checkValidity()'))
        expect(add).to_be_enabled()
        mode.uncheck()
        expect(add).to_be_hidden()
        expect(extra).to_have_count(0)
        expect(panel.locator('#find-desk-permission')).not_to_be_checked()
        self.assertEqual({r['action'] for r in requests}, {'options', 'saved_batch'})
        self.assertFalse(errors)
