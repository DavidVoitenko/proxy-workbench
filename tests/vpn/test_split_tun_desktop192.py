"""One reviewed device profile. No TUN activation and no external destinations contacted."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture
from tests.vpn.test_vpn_two_hop185 import add


class SplitExport(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        first = add(self.desk, 'Office', '93.184.216.34', password='split-test-password')
        self.body = dict(action='split-tun-export', selection=[first], confirm=True, step='review',
                         dns_ip='2001:db8::53', upstream_ip='9.9.9.9', targets=['93.184.216.35'])
        self.enterContext(patch.object(vpn_distribution, 'resolve_pinned',
                                       return_value=('local', 'a' * 64, 'v1.19.35')))
        self.check = self.enterContext(patch.object(vpn_core.Mihomo, 'check', return_value=vpn_core.CheckStatus.OK))

    def post(self, payload, expected=200):
        response = self.client.post(fixture.URL, json=payload)
        self.assertEqual(response.status_code, expected, response.json().get('code'))
        if expected != 200 or payload.get('step') != 'save':
            for marker in ('split-test-password', '93.184.', '9.9.', '2001:', '"content"'):
                self.assertNotIn(marker, response.text)
        else:
            self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json()

    def reviewed(self):
        result = self.post(self.body)
        self.assertTrue(result['credentials'])
        self.assertEqual(result['expires_in'], 120)
        return dict(self.body, step='save', token=result['token'], confirm_routes=True, confirm_credentials=True)

    def test_exact_pinned_file_and_one_use(self):
        for dns, pin in [('2001:db8::53', '2001:db8::53/128'), ('192.0.2.53', '192.0.2.53/32')]:
            self.body['dns_ip'] = dns
            request = self.reviewed()
            self.assertTrue(self.check.call_args.kwargs['split_file'])
            checked = vpn_core.split_document(self.check.call_args.args[0],
                                              self.check.call_args.kwargs['tun_dns']).to_bytes()
            response = self.post(request)
            self.assertEqual(checked, response['content'].encode())
            doc = json.loads(checked)
            self.assertEqual(doc['tun']['route-address'], [pin, '93.184.216.35/32'])
            self.assertEqual(doc['proxies'][0]['password'], 'split-test-password')
            self.assertEqual(doc['rules'][-1], 'MATCH,REJECT')
            self.assertFalse({'secret', 'external-controller', 'authentication', 'mixed-port'} & doc.keys())
            self.post(request, 409)

    def test_revocation_and_exact_review(self):
        for change in (dict(confirm_credentials=False), dict(confirm_routes=False), dict(dns_ip='192.0.2.53'),
                       dict(upstream_ip='8.8.8.8'), dict(targets=['93.184.216.38']), dict(token='0' * 64)):
            request = self.reviewed()
            self.post(request | change, 400 if next(iter(change)).startswith('confirm_') else 409)
            self.post(request, 409)
        request = self.reviewed()
        self.desk._db['session'].execute("UPDATE personal SET status='failed'")
        self.post(request, 400)

    def test_invalid_or_denied_routes_and_unverified_core(self):
        for address in ('localhost', '127.0.0.1', '10.0.0.1', '93.184.216.34', '9.9.9.9', None, True, {}):
            self.post(self.body | {'targets': [address]}, 400)
        self.post(self.body | {'upstream_ip': '127.0.0.1'}, 400)
        self.post(self.body | {'targets': []}, 400)
        self.post(self.body | {'selection': self.body['selection'] * 2}, 400)
        self.check.assert_not_called()
        self.check.return_value = vpn_core.CheckStatus.INVALID_CONFIG
        self.post(self.body, 400)
        self.check.return_value = vpn_core.CheckStatus.OK
        pending = self.reviewed()
        (self.home / 'denylist.txt').write_text('93.184.216.35')
        self.post(pending, 400)

    def test_expiry_during_core_check(self):
        def changed(*args, **kwargs):
            self.desk._db['session'].execute("UPDATE personal SET checked_at=checked_at-1")
            return vpn_core.CheckStatus.OK
        self.check.side_effect = changed
        self.post(self.body, 409)


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1' and
                     os.getenv('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'), 'requires Chrome and pinned local core')
class SplitDesktop(unittest.TestCase):
    def test_check_and_download_without_launch(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        vpn_distribution.install(self.home, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        add(self.server.app.personal, 'Office', '93.184.216.34', password='local-only-test')
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='Office').check()
        area = panel.locator('#vpn-split-tun')
        area.locator('summary').click()
        area.get_by_label('DNS address to capture').fill('2001:db8::53')
        area.get_by_label('DNS over TLS server').fill('9.9.9.9')
        area.get_by_label('Destination IPv4 addresses').fill('93.184.216.35\n93.184.216.36')
        check = button(area, 'Check and save TUN profile')
        expect(check).to_be_disabled()
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        trust.check()
        prompts = []

        def accept(dialog):
            prompts.append(dialog.message)
            dialog.accept()
        self.page.on('dialog', accept)
        with self.page.expect_download(timeout=12000) as downloaded:
            check.click()
        self.assertEqual(len(prompts), 2)
        self.assertIn('2001:db8::53', prompts[0])
        self.assertIn('93.184.216.36', prompts[0])
        self.assertIn('passwords', prompts[1])
        self.assertEqual(downloaded.value.suggested_filename, 'personal-split-tun.yaml')
        doc = json.loads(downloaded.value.path().read_bytes())
        self.assertEqual(doc['tun']['route-address'], ['2001:db8::53/128', '93.184.216.35/32', '93.184.216.36/32'])
        self.assertEqual(doc['dns']['nameserver'], ['tls://9.9.9.9:853'])
        self.assertEqual(doc['proxies'][0]['password'], 'local-only-test')
        self.assertNotIn('secret', doc)
        expect(trust).not_to_be_checked()
        self.assertFalse(self.server.client.post(fixture.URL, json={'action': 'status'}).json()['tunnel'])
