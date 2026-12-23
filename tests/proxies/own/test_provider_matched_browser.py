"""Provider sample selection with synthetic saved checks only."""
from datetime import datetime, timezone
import json
import os
import shutil
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_matrix_ui as matrix


@unittest.skipUnless(shutil.which('node'), 'node is required')
class MatchedResponseTests(unittest.TestCase):
    run_js = matrix.ProviderMatrixTests.run_js

    def test_change_during_request_and_missing_match_data(self):
        self.run_js("""
answer([row('A'), row('B')]);
await button('Compare by sample size').click();
toggle(0); toggle(1); toggle(2);
const mode = byTag('select')[0];
assert.equal(mode.value, 'latest');
const build = button('Build report');
let finish;
responses.push(() => new Promise(resolve => {finish = resolve;}));
const loading = build.click();
assert.ok(!('matched' in calls[1][1]));
mode.value = 'matched';
mode.events.change();
assert.equal(build.disabled, false);
const rows = ['A','B'].map(provider => row(provider, {errors:{}, latency_ms:{}}));
const plain = {schema:'provider-report/1', sample:100, providers:['A','B'],
  profiles:[{profile_id:'a'.repeat(24)}], totals:rows, rows, comparable:true};
finish(plain);
await loading;
assert.equal(button('Save HTML'), undefined);
assert.doesNotMatch(root.textContent, /Could not load comparison data/);
responses.push(async () => plain);
await build.click();
assert.equal(calls[2][1].matched, true);
assert.match(root.textContent, /Could not load comparison data/);
assert.equal(button('Save report as JSON'), undefined);
""")


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class MatchedProviderBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_equal_samples_disjoint_period_and_private_downloads(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        start = int(time.time()) - 120
        shared = 'https://203.0.113.77/private-path'
        separate = 'https://other.invalid/private-path'
        for provider, times, offset in [('Alpha', [0, 10, 12, 15, 20, 40], 50), ('Beta', [10, 20], 70)]:
            ticket = desk.handle('preview', dict(text=f'http://{provider}.invalid:8123'))['ticket']
            saved = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))
            item, = [entry for entry in saved['items'] if entry['provider'] == provider]
            for delta in times + [offset]:
                status = {12: 'dns_error', 15: 'blocked'}.get(delta, 'passed')
                self.assertTrue(personal_history.record(
                    desk._db['session'], item['id'], item['revision'], separate if delta == offset else shared,
                    status, 10, start + delta, traffic_bytes=500))

        area = self.page.locator('#provider-comparison')
        self.button(area, 'Compare by sample size').click()
        for name in ('Alpha', 'Beta'):
            area.get_by_role('checkbox', name=name, exact=True).check()
        area.get_by_role('checkbox', name=personal_history.profile_id(shared)).check()
        sample = area.get_by_label('Checks per pair, N (1–500)')
        sample.fill('3')
        mode = area.get_by_role('combobox', name='Sample selection')
        expect(mode).to_have_value('latest')
        mode.select_option('matched')
        build = self.button(area, 'Build report')
        with self.page.expect_response('**/api/personal/provider-report') as response:
            build.click()
        self.assertIs(response.value.request.post_data_json['matched'], True)
        expect(area).to_contain_text('Profiles below N · 1 / 1')
        expect(area).to_contain_text('Checks per provider · 2 / 3')
        expect(area).to_contain_text('Too few checks in the shared period')
        expect(area).not_to_contain_text('Unequal samples possible')

        def metric(name):
            return area.get_by_role('row').filter(has=self.page.get_by_role(
                'rowheader', name=name, exact=True)).get_by_role('cell')

        expect(metric('Conclusive checks in 7 days')).to_have_text(['5', '2'])
        expect(metric('Inconclusive checks excluded in 7 days')).to_have_text(['1', '0'])
        expect(metric('Conclusive checks in the shared period')).to_have_text(['3', '2'])
        expect(metric('Success rate')).to_have_text(['50%', '100%'])
        self.page.on('dialog', lambda dialog: dialog.accept())

        def download(button, extension):
            with self.page.expect_download() as downloading:
                self.button(area, button).click()
            self.assertEqual(downloading.value.suggested_filename, 'provider-report.' + extension)
            raw = downloading.value.path().read_text(encoding='utf-8')
            for marker in ('203.0.113.77', 'private-path', 'alpha.invalid', 'beta.invalid', '<script', '<input'):
                self.assertNotIn(marker, raw)
            return raw

        html = download('Save HTML', 'html')
        self.assertIn('Checks per provider · 2 / 3', html)
        self.assertIn('Shared period (UTC)', html)
        for delta in (10, 20):
            self.assertIn(datetime.fromtimestamp(start + delta, timezone.utc).strftime('%Y-%m-%d %H:%M:%S'), html)
        self.assertEqual(json.loads(download('Save report as JSON', 'json')), response.value.json())
        sample.fill('2')
        build.click()
        expect(area).to_contain_text('All pairs reached N checks.')
        expect(area).to_contain_text('Checks per provider · 2 / 2')
        mode.select_option('latest')
        expect(area.locator('table')).to_have_count(0)
        for name in ('Save HTML', 'Save report as JSON'):
            expect(self.button(area, name)).to_have_count(0)
        sample.fill('3')
        with self.page.expect_request('**/api/personal/provider-report') as request:
            build.click()
        self.assertNotIn('matched', request.value.post_data_json)
        expect(area).to_contain_text('Unequal samples possible')
        mode.select_option('matched')
        area.get_by_role('checkbox', name=personal_history.profile_id(shared)).uncheck()
        area.get_by_role('checkbox', name=personal_history.profile_id(separate)).check()
        build.click()
        expect(area).to_contain_text('No comparable data.')
        expect(area).to_contain_text('The providers’ check periods do not overlap.')
        expect(metric('Success rate')).to_have_text(['—', '—'])
        self.assertIn('No comparable data.', download('Save HTML', 'html'))
        data = json.loads(download('Save report as JSON', 'json'))
        self.assertEqual(data['profiles'][0]['matching']['reason'], 'periods_disjoint')
        self.assertEqual([row['checks'] for row in data['rows']], [0, 0])
