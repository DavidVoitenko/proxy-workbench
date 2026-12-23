"""Private per-entry classification and removal after an inconclusive echo."""
import gzip
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.checks import test_personal_browser as base
from tests.proxies.own import test_trial_exit_quality as sample


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ExitLabelsBrowser(unittest.TestCase):
    setUp = base.PersonalBrowser.setUp
    button = staticmethod(base.PersonalBrowser.button)

    def test_only_the_last_verified_exit_is_classified_without_disclosing_its_ip(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        countries = geoip.default_path(self.home)
        countries.parent.mkdir(exist_ok=True)
        countries.write_bytes(gzip.compress(sample.IP + b',' + sample.IP + b',DE\n'))
        csv, deny = self.home/'private-network.csv', self.home/'private-entries.txt'
        csv.write_text(sample.DATA)
        deny.write_text(sample.LIST)
        self.enterContext(patch.dict(os.environ, {sample.NETWORK:str(csv), sample.DENYLIST:str(deny)}))
        self.addCleanup(network_facts._cached.cache_clear)
        token = desk.handle('preview', {'text':'http://192.0.2.1:8080'})['ticket']
        row, = desk.handle('import', {'ticket':token,'storage':'session'})['items']
        calls = []

        def observe(data):
            def echo(request):
                calls.append(request.method)
                return httpx.Response(200, content=data)
            with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
                    patch.object(personal_check, 'private_client', return_value=httpx.AsyncClient(
                        transport=httpx.MockTransport(echo), trust_env=False)):
                desk.handle('check', dict(ids=[row['id']], target='https://owner.invalid/ip', exit_lookup=True))
                desk.worker.join(5)
                self.assertFalse(desk.running)
            return desk.handle('list', {})['items'][0]

        area = self.page.locator('#personal-proxies')
        info = observe(sample.IP)
        self.button(area, 'My proxies').click()
        item = area.locator('tbody tr').filter(has_text='192.0.2.1')
        expect(item).to_contain_text('DE · IPv4')
        expect(item).to_contain_text('Network type · Mobile')
        expect(item).to_contain_text('Local denylist matches')
        self.assertNotIn('Hosting', item.inner_text())
        for marker in (sample.IP.decode(), csv.name, deny.name, 'Private-Company'):
            self.assertNotIn(marker, json.dumps(info) + area.inner_html())
        vpn = self.page.locator('#vpn-preview')
        with self.page.expect_response('**/api/personal/vpn-preview') as response:
            self.button(vpn, 'VPN setup').click()
        payload = response.value.json()
        self.assertEqual(payload['candidates'][0]['exit_quality'], dict(network='mobile', denylist='listed'))
        self.assertNotIn(sample.IP.decode(), json.dumps(payload))
        expect(vpn).to_contain_text('Network type · Mobile')
        expect(vpn).to_contain_text('Local denylist matches')
        expect(vpn).to_contain_text('last observed exit')
        self.assertFalse(payload['tunnel'])
        self.button(area, 'Close').click()
        self.assertNotIn('exit_quality', observe(b'not an address')['history'])
        self.button(area, 'My proxies').click()
        expect(item).to_be_visible()
        expect(item).not_to_contain_text('Network type · Mobile')
        expect(item).not_to_contain_text('Local denylist matches')
        self.assertEqual(calls, ['GET', 'GET'])
