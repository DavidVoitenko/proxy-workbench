"""Saved local Desktop searches, shared rating boundaries and delivery checks."""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.results import quality, result_stability
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.results import test_private_stable160 as fixture
from tests.support.web_support import ServerFixture


class DesktopStable(unittest.TestCase):
    member = fixture.StableSaved.member
    add = fixture.StableSaved.add
    save = fixture.StableSaved.save
    poll = fixture.StableSaved.poll
    _job_runner = None

    def setUp(self):
        fixture.StableSaved.setUp(self)
        self.data = self.home
        self.now = int(time.time())
        self.short = self.add(11000, 'DE', 1)
        self.save(self.short, '++++')
        self.fast = self.add(11001, 'DE', 2)
        self.save(self.fast, oldest=self.now - fixture.WEEK + 60)
        self.slow = self.add(11002, 'DE', 3)
        self.save(self.slow, '+++++', age=quality.DAY - 180)
        self.add(11003, 'DE', 4, check_passed=False)
        self.conn.commit()
        self.stable = dict(countries='DE', want=3, stable_only=True)

    def read(self, **args):
        with patch('time.time', return_value=self.now):
            return collection_find.handler(self, dict(dict(action='saved', collection_id=self.group, **self.profile),
                                                      **args))

    def test_single_matches_api_and_batch_projection_only_for_stable_groups(self):
        original = self.conn.execute('PRAGMA data_version').fetchone()
        ordinary = dict(self.stable, stable_only=False)
        groups = [ordinary, self.stable, dict(self.stable, max_items=3), dict(self.stable, max_latency_ms=2),
                  dict(self.stable, want=1), dict(self.stable, countries='FR'), dict(self.stable, min_valid_seconds=600),
                  dict(self.stable, want=2, max_items=2)]
        with patch.object(jobrunner, 'notify_queued') as notify:
            single = self.read(**self.stable)
            with patch.object(quality, '_observation', wraps=quality._observation) as decode:
                batch = self.read(action='saved_batch', groups=groups)
                self.assertEqual(decode.call_count, 14)
            notify.assert_not_called()
        self.assertTrue(batch['ok'], batch)
        self.assertEqual((batch['as_of'], batch['requests'], batch['bytes']), (self.now, 0, 0))
        self.assertEqual([g['found'] for g in batch['groups']], [3, 2, 2, 1, 1, 0, 0, 1])
        self.assertEqual(batch['groups'][1]['items'], single['items'])
        self.assertEqual(single['excluded'], dict(measurement=1, stability=1))
        self.assertEqual(single['history_until'], self.now + 60)
        self.assertEqual(single['items'][0]['stability'], dict(passed=4, checks=5, latest=self.now-10,
                                                              oldest=self.now-fixture.WEEK+60, until=self.now+60))
        self.assertEqual(single['items'][1]['stability']['until'], self.now + 180)
        self.assertNotIn('private-marker', json.dumps(batch))
        self.assertNotIn('samples', json.dumps(single))
        self.assertNotIn('stability', json.dumps(batch['groups'][0]))
        self.assertNotIn('excluded', batch['groups'][4])
        api = self.poll(**self.stable, sort='latency').json()
        self.assertEqual([{k: v for k, v in i.items() if k != 'stability'} for i in single['items']], api['items'])
        self.assertNotIn('history_until', api)
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone(), original)
        self.now += 60
        self.assertEqual([i['proxy'] for i in self.read(**self.stable)['items']], [self.slow])
        self.now += 120
        self.assertEqual(self.read(**self.stable)['found'], 0)

    def test_strict_modes_and_empty_group_with_an_aging_failure(self):
        with patch.object(result_stability.PrivateRatings, '_records', side_effect=AssertionError('history')):
            for value in (1, 0, 'true', [], None):
                invalid = dict(self.stable, stable_only=value)
                self.assertEqual(self.read(**invalid), dict(ok=False, code='invalid'))
                self.assertEqual(self.read(action='saved_batch', groups=[self.stable, invalid]),
                                 dict(ok=False, code='invalid'))
            self.assertFalse(self.read(action='start', confirm=True, **self.stable)['ok'])
            self.assertFalse(self.read(action='saved_batch', stable_only=True, groups=[self.stable])['ok'])
            self.assertEqual(self.read(action='saved_batch', groups=[self.stable]*2)['code'], 'duplicateFilter')
            self.assertEqual(self.read(**dict(self.stable, stable_only=False))['found'], 3)
        new = self.add(11004, 'NL', 7)
        self.save(new, '++++--', oldest=self.now - fixture.WEEK + 5)
        query = dict(self.stable, countries='NL')
        result = self.read(**query)
        self.assertEqual((result['history_until'], result['items']), (self.now + 5, []))
        self.now += 5
        self.assertEqual(self.read(**query)['items'][0]['proxy'], new)
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(new),))
        self.conn.commit()
        self.assertEqual(self.read(**query)['items'], [])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_single_comparison_copy_download_stale_history_and_access_change(self):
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
        page.clock.install(time=datetime.fromtimestamp(self.now, tz=timezone.utc))
        requests, errors, downloads = [], [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('download', lambda item: downloads.append(item))
        page.on('request', lambda req: requests.append(req.post_data_json)
                if req.url == base + 'api/collection-find' else None)
        page.goto(base)
        panel = page.locator('#collection-find')
        panel.locator('summary').first.click()
        panel.locator('#find-desk-profile').select_option('0')
        mode = panel.locator('#find-desk-savedOnly')
        stable = panel.locator('#find-desk-stableOnly')
        run = panel.locator('#find-desk-start')
        result = panel.locator('textarea')
        copy = panel.get_by_role('button', name='Copy', exact=True)
        expect(stable).to_be_hidden()
        mode.check()
        stable.check()
        expect(panel.locator('#find-desk-stability')).to_contain_text('80%')
        panel.locator('#find-desk-countries').fill('DE')
        panel.locator('#find-desk-want').fill('3')
        run.click()
        expect(result).to_have_value(re.compile('4/5 passed.*reassess at'))
        expect(panel).to_contain_text('insufficient history or stability 1')
        self.assertTrue(requests[-1]['stable_only'])
        copy.click()
        expect(run).to_be_enabled()
        self.assertEqual(page.evaluate('window.copied'), self.fast + '\n' + self.slow + '\n')
        page.evaluate('window.copied = null')
        panel.locator('#find-desk-addFilter').click()
        expect(result).to_have_value('')
        second = panel.get_by_role('group', name='Filter 2').get_by_label('Stable only')
        expect(second).to_be_checked()
        second.uncheck()
        run.click()
        choices = panel.get_by_role('radio')
        expect(choices.first).to_have_accessible_name(re.compile('Found 2 of 3.*Stable only'))
        expect(choices.last).to_have_accessible_name(re.compile('Found 3 of 3'))
        query = requests[-1]
        self.assertTrue(query['groups'][0]['stable_only'])
        self.assertNotIn('stable_only', query['groups'][1])
        with page.expect_download() as download:
            panel.locator('#find-desk-saveJson').click()
        report = json.loads(Path(download.value.path()).read_text())
        self.assertNotIn('groups', report)
        self.assertLess(report['as_of'], report['history_until'])
        self.assertEqual(report['items'][0]['stability']['until'], self.now + 60)
        before = requests.copy()
        page.clock.fast_forward(65000)
        expect(choices.first).to_have_accessible_name(re.compile('Found 1 of 3'))
        expect(choices.last).to_have_accessible_name(re.compile('Found 3 of 3'))
        expect(result).not_to_have_value(re.compile(re.escape(self.fast)))
        choices.last.check()
        expect(result).to_have_value(re.compile(re.escape(self.short)))
        choices.first.check()
        self.assertEqual(requests, before)
        self.conn.execute('DELETE FROM observations WHERE endpoint_id=?', (db.endpoint_id(self.fast),))
        self.conn.commit()
        with page.expect_download() as download:
            panel.locator('#find-desk-saveText').click()
        self.assertEqual(Path(download.value.path()).read_text(), self.slow + '\n')
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(self.slow),))
        self.conn.commit()
        result.evaluate("""list => {list.select(); list.dispatchEvent(new ClipboardEvent('copy', {cancelable:true}));}""")
        expect(result).to_be_hidden()
        self.assertIsNone(page.evaluate('window.copied'))
        self.assertEqual(len(downloads), 2)
        self.assertEqual(requests[-3:], [query] * 3)
        # The measurement still has ten minutes left, but the history ages
        # past its own strict boundary while the download is being prepared.
        self.conn.execute("DELETE FROM accesses WHERE id='x'")
        self.conn.commit()
        run.click()
        expect(result).to_be_visible()

        def delayed(route):
            page.clock.set_system_time(datetime.fromtimestamp(self.now + 180, tz=timezone.utc))
            route.continue_()

        page.route('**/api/collection-find', delayed, times=1)
        panel.locator('#find-desk-saveJson').click()
        expect(run).to_be_enabled()
        expect(result).to_be_hidden()
        self.assertEqual(len(downloads), 2)
        mode.uncheck()
        expect(stable).not_to_be_checked()
        expect(stable).to_be_hidden()
        self.assertEqual({r['action'] for r in requests}, {'options', 'saved', 'saved_batch'})
        self.assertFalse(errors)
