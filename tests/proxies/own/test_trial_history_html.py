"""Private multi-profile HTML for 2,000 synthetic saved observations in a local browser."""
import json
import os
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.checks import test_personal_browser as base
from tests.proxies.own import test_trial_html_browser as trial


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TrialHistoryHTML(unittest.TestCase):
    setUp = base.PersonalBrowser.setUp
    button = staticmethod(base.PersonalBrowser.button)

    def test_equal_500_check_pairs_with_two_private_profiles_no_targets_or_timestamps(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        sites = ('https://first.invalid/secret', 'https://other.invalid/private')
        keys = [personal_history.profile_id(url) for url in sites]
        labels = ('VendorAlpha', 'VendorBeta')
        epoch = int(time.time()) - 3600
        ids = []
        for j, name in enumerate(labels):
            lines = '\n'.join(f'http://sample-{j}-{i}.invalid:8000' for i in range(10))
            ticket = desk.handle('preview', {'text': lines})['ticket']
            stored = desk.handle('import', dict(ticket=ticket, storage='session', provider=name))
            rows = [item for item in stored['items'] if item['provider'] == name]
            self.assertEqual(len(rows), 10)
            conn = desk._db['session']
            with desk.lock, conn:
                for i, item in enumerate(rows):
                    key = item['id']
                    ids.append(key)
                    events = []
                    for n in range(50):
                        for index, profile in enumerate(keys):
                            stamp = epoch + n * 20 + i * 2 + index
                            status = 'passed' if not (index and j and n % 2) else 'proxy_timeout'
                            events.append([stamp, sites[index].rsplit('/', 1)[0], profile, status,
                                           20+j, None, 1000, None])
                    conn.execute(personal_history._HISTORY)
                    conn.execute('INSERT INTO personal_history VALUES(?,1,?,NULL,0,NULL,?)',
                                 (key, epoch, json.dumps(events, separators=(',', ':'))))
        area = self.page.locator('#provider-comparison')
        self.button(area, 'Compare by sample size').click()
        for name in (*labels, *keys):
            area.get_by_role('checkbox', name=name).check()
        sample = area.get_by_label('Checks per pair, N (1–500)')
        sample.fill('500')
        area.get_by_role('combobox', name='Sample selection').select_option('matched')
        for label in labels:
            area.get_by_label(label + ' · USD per GB (optional)', exact=True).fill('2')
        with self.page.expect_response('**/api/personal/provider-report') as response:
            self.button(area, 'Build report').click()
        result = response.value.json()
        self.assertEqual([r['observations'] for r in result['rows']], [500]*4)
        self.assertCountEqual([r['passed'] for r in result['rows']], [500, 500, 500, 250])
        with self.page.expect_download() as downloaded:
            self.button(area, 'Save anonymized HTML').click()
        self.assertEqual(downloaded.value.suggested_filename, 'provider-report-anonymous.html')
        raw = downloaded.value.path().read_text(encoding='utf-8')
        for word in (*ids, *keys, *labels, '.invalid', 'secret', 'private-path', str(epoch), 'Shared period (UTC)'):
            self.assertNotIn(word, raw)
        dom = self.page.evaluate(trial.READ_REPORT, raw)
        self.assertIsNone(dom['unsafe'])
        self.assertFalse(dom['handlers'])
        self.assertEqual(len(dom['tables']), 3)
        for table in dom['tables']:
            self.assertEqual(table[0][1:], ['provider-1', 'provider-2'])
            self.assertIn('Est. cost, USD', [row[0] for row in table])
        self.assertIn('profile-1', raw)
        self.assertIn('profile-2', raw)
        self.assertIn('50%', raw)
        self.assertIn('250 / 500', raw)
        sample.fill('490')
        expect(self.button(area, 'Save anonymized HTML')).to_have_count(0)
        self.assertFalse(desk.running)
