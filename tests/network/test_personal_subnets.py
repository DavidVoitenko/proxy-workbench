"""Private inventory through the desktop API and real selection controls."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network import facts as network_facts, overlap as network_overlap
from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support
from tests.support.offline_guard import offline_network


def seed(case):
    facts = case.home / 'networks.csv'
    facts.write_text('network,asn,as_name,network_type,as_type\n192.0.2.0/24,AS64496,Fixture,isp,isp\n'
                     '2001:db8::/64,AS64497,Example,hosting,hosting\n', encoding='utf-8')
    case.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME: str(facts)}))
    case.addCleanup(network_facts._cached.cache_clear)
    desk = case.server.app.personal
    desk._factory = lambda: None
    profiles = [
        ('Alpha', '192.0.2.10', 'passed'), ('Beta', '192.0.2.11', 'proxy_error'),
        ('Alpha', '[2001:db8::10]', 'passed'), ('Alpha', '[2001:db8::11]', 'passed'),
        ('Beta', 'unknown.invalid', 'passed'),
    ]
    for provider, host, status in profiles:
        proxy = f'http://{host}:8080'
        ticket = desk.handle('preview', {'text': f'http://test:marker-pass@{host}:8080'})['ticket']
        result = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))
        entry, = [e for e in result['items'] if e['proxy'] == proxy]
        conn = desk._db['session']
        with desk.lock, conn:
            now = time.time()
            case.assertTrue(personal_history.record(conn, entry['id'], 1, 'https://owner.invalid', status, 5, now))
            conn.execute('UPDATE personal SET checked_at=?,status=? WHERE id=?', (now, status, entry['id']))


class PrivateSubnets(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        seed(self)

    def test_inventory_is_opt_in_authenticated_and_not_a_public_report(self):
        url = '/api/personal/network-inventory'
        post = self.server.client.post
        self.assertNotEqual(post(url, json={}, headers={'X-Workbench-Token':''}).status_code, 200)
        for obj in ({'path':'nope'}, {'ids':[]}, {'limit':True}, []):
            self.assertEqual(post(url, json=obj).status_code, 400)
        ordinary = post('/api/personal/list', json={}).json()['items']
        self.assertTrue(all('network' not in row for row in ordinary))
        response = post(url, json={})
        self.assertEqual(response.status_code, 200, response.text[:100])
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertNotIn('marker-pass', response.text)
        data = response.json()
        self.assertTrue(data['network_inventory'])
        current = data['items']
        self.assertEqual([x['id'] for x in current], [x['id'] for x in ordinary])
        for item, previous in zip(current, ordinary):
            details = item.pop('network')
            self.assertEqual(set(details), {'prefix','asn','passed','checks','shared'})
            self.assertEqual(item['proxy'], previous['proxy'])
            if '192.0.2.' in item['proxy']:
                self.assertEqual(details, dict(prefix='192.0.2.0/24', asn=64496, passed=1, checks=2, shared=True))
            elif '2001:db8' in item['proxy']:
                self.assertEqual(details, dict(prefix='2001:db8::/64', asn=64497, passed=2, checks=2, shared=False))
            else:
                self.assertIsNone(details['prefix'])
        for invalid in [dict(rows=[],truncated=True), dict(rows=[],truncated=False)]:
            with patch.object(network_overlap,'inventory',return_value=invalid):
                self.assertNotEqual(post(url, json={}).status_code, 200)
        for obj in ({}, {'outcomes':True}):
            aggregate = post('/api/personal/networks', json=obj)
            self.assertEqual(aggregate.status_code, 200)
            for marker in ('192.0.2.', '2001:db8', 'unknown.invalid', 'marker-pass'):
                self.assertNotIn(marker, aggregate.text)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SubnetBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_filter_caps_both_families_and_limits_the_download(self):
        from playwright.sync_api import expect
        seed(self)
        area = self.page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        rows = area.locator('tbody tr')
        expect(rows).to_have_count(5)
        expect(area).not_to_contain_text('192.0.2.0/24')
        toggle = self.button(area, 'Subnets and ASNs')
        toggle.click()
        expect(area).to_contain_text('Different providers share a subnet.')
        expect(rows.filter(has_text='192.0.2.0/24')).to_have_count(2)
        expect(rows.filter(has_text='AS64496').first).to_contain_text('50% (1/2)')
        expect(rows.filter(has_text='AS64497').first).to_contain_text('100% (2/2)')
        area.get_by_role('checkbox', name='All', exact=True).check()
        limit = area.get_by_label('Limit per subnet', exact=True)
        limit.fill('-1')
        limit.press('Enter')
        expect(rows).to_have_count(5)
        limit.fill('1')
        limit.press('Enter')
        expect(rows).to_have_count(2)
        expect(area).to_contain_text('Showing 2 of 5')
        expect(area).not_to_contain_text('unknown.invalid')
        expect(self.button(area,'Export')).to_be_disabled()
        area.get_by_role('checkbox', name='All', exact=True).check()
        self.button(area,'Export').click()
        with self.page.expect_download() as downloaded:
            self.button(area,'Download file').click()
        text = downloaded.value.path().read_text()
        self.assertEqual(text.count('192.0.2.'), 1)
        self.assertEqual(text.count('2001:db8:'), 1)
        self.assertNotIn('unknown.invalid', text)
        self.assertNotIn('marker-pass', text)
        limit.fill('0')
        self.button(area,'Apply').click()
        expect(rows).to_have_count(5)
        toggle.click()
        expect(area).not_to_contain_text('192.0.2.0/24')
        expect(self.button(area,'Export')).to_be_disabled()
