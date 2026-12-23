"""Anonymous purchase review using two controlled local classification files."""
from datetime import datetime, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.network import facts as network_facts
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers import test_purchase_network as purchases
from tests.support.web_support import datetime_input


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class CrosscheckBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_compare_two_network_files_disagree_duplicate_and_missing(self):
        from playwright.sync_api import expect

        first = self.home / 'Private-first.csv'
        second = self.home / 'Private-second.csv'
        first.write_text(purchases.DATA)
        second.write_text(purchases.DATA.replace('hosting,hosting', 'mobile,isp'))
        self.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME: str(first),
                                                  'PROXY_WORKBENCH_PURCHASE_NETWORK_FACTS': str(second)}))
        self.addCleanup(network_facts._cached.cache_clear)
        desk = self.server.app.personal
        lines = ['http://Private-Login:Private-Password@192.0.2.5:8080', 'http://192.0.2.161:8080',
                 'https://203.0.113.1:8080']
        ticket = desk.handle('preview', dict(text='\n'.join(lines)))['ticket']
        saved = desk.handle('import', dict(ticket=ticket, storage='session', provider='Private-Supplier'))
        self.assertEqual(saved['added'], 3)
        area = self.page.locator('#provider-comparison')
        self.button(area, 'Review a purchase').click()
        area.get_by_label('Added through (UTC)', exact=True).fill(
            datetime_input(datetime.now(timezone.utc) + timedelta(hours=1)))
        network = area.locator('select[name=network_type]')
        network.select_option('residential')
        details = area.locator('[role=region] tbody tr')
        save = self.button(area, 'Save report as JSON')
        build = self.button(area, 'Build report')
        build.click()
        expect(details).to_have_count(3)
        for text in ('Databases agree', 'Databases disagree', 'Insufficient evidence'):
            expect(details.filter(has_text=text)).to_have_count(1)
        with self.page.expect_download() as downloading:
            save.click()
        raw = downloading.value.path().read_text()
        report = json.loads(raw)
        self.assertEqual(report['network']['crosscheck'], dict(state='ready', agreed=1, disputed=1, unknown=1))
        for marker in ('Private-', '192.0.2.', '203.0.113.', str(self.home), *[r['id'] for r in saved['items']]):
            self.assertNotIn(marker, raw)
        second.write_text(purchases.DATA)
        build.click()
        expect(area).to_contain_text('Both network databases contain the same data')
        expect(details.filter(has_text='Insufficient evidence')).to_have_count(3)
        second.write_text('broken')
        build.click()
        expect(area).to_contain_text('The two local databases could not be compared')
        expect(details.filter(has_text='Insufficient evidence')).to_have_count(3)
        network.select_option('mobile')
        expect(details).to_have_count(0)
        expect(save).to_have_count(0)
