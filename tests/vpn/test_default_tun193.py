"""The default route is a separate, one-use decision. No live host TUN."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture
from tests.vpn.test_vpn_two_hop185 import add

SERVER = '93.184.216.34'
DNS = '93.184.216.35'


def assert_profile(test, doc):
    test.assertEqual(doc['mode'], 'rule')
    test.assertFalse(doc['allow-lan'])
    test.assertFalse({'secret', 'mixed-port', 'authentication', 'external-controller', 'proxy-providers'} & doc.keys())
    test.assertTrue(doc['tun']['auto-route'] and doc['tun']['strict-route'])
    test.assertNotIn('route-address', doc['tun'])
    test.assertNotIn('route-exclude-address', doc['tun'])
    test.assertEqual(doc['tun']['dns-hijack'], ['any:53', 'tcp://any:53'])
    test.assertEqual(doc['dns']['enhanced-mode'], 'fake-ip')
    test.assertEqual(doc['dns']['fallback'], [])
    test.assertFalse(doc['dns']['ipv6'])
    for k in ('nameserver', 'direct-nameserver', 'default-nameserver', 'proxy-server-nameserver'):
        test.assertEqual(doc['dns'][k], ['https://' + DNS + '/dns-query#Personal'])
    proxy, = doc['proxies']
    test.assertTrue(proxy['tls'])
    test.assertFalse(proxy['skip-cert-verify'])
    test.assertEqual(proxy['password'], 'first-secret')
    test.assertEqual(doc['proxy-groups'], [{'name':'Personal', 'type':'select', 'proxies':[proxy['name']]}])
    test.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve', 'DST-PORT,53,REJECT',
                                    'NETWORK,TCP,Personal', 'MATCH,REJECT'])


class PersonalTun(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        self.first = add(self.desk, 'Office', SERVER, password='first-secret')
        self.body = dict(action='default-tun-export', selection=[self.first], confirm=True,
                         step='review', upstream_ip=DNS)
        self.pin = self.enterContext(patch.object(vpn_distribution, 'resolve_pinned',
                                                   return_value=('local', 'a' * 64, 'v1.19.35')))
        self.check = self.enterContext(patch.object(vpn_core.Mihomo, 'check', return_value=vpn_core.CheckStatus.OK))

    def request(self, body, status=200):
        response = self.client.post(fixture.URL, json=body)
        self.assertEqual(response.status_code, status, response.json().get('code'))
        if status != 200 or body.get('step') != 'save':
            for field in ('93.184', 'first-secret', '"content"', '"proxies"', 'dns-query'):
                self.assertNotIn(field, response.text)
        else:
            self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json()

    def confirm(self):
        proof = self.request(self.body)
        self.assertTrue(proof['credentials'])
        return dict(self.body, step='save', confirm_credentials=True, confirm_default_route=True, token=proof['token'])

    def test_exact_bytes_and_no_scope_confusion(self):
        payload = self.confirm()
        self.assertEqual(self.check.call_args.kwargs, {'default_resolver': DNS})
        rendered = vpn_core.default_route_document(self.check.call_args.args[0], DNS)
        output = self.request(payload)
        self.assertEqual(output['filename'], 'personal-default-tun.yaml')
        self.assertEqual(output['content'].encode(), rendered.to_bytes())
        assert_profile(self, json.loads(output['content']))
        self.request(payload, 409)
        self.assertFalse(self.request({'action': 'status'})['tunnel'])
        split = self.body | dict(action='split-tun-export', dns_ip='192.0.2.53', targets=['93.184.216.36'])
        token = self.request(split)['token']
        self.request(payload | dict(token=token), 409)
        self.request(self.confirm() | dict(confirm_default_route=False), 400)
        self.request(self.confirm() | dict(confirm_credentials=False), 400)

    def test_changed_approval_or_resolver_never_exports(self):
        self.request(self.confirm() | dict(upstream_ip='93.184.216.36'), 409)
        pending = self.confirm()
        self.pin.return_value = ('different', 'b' * 64, 'v1.19.36')
        self.request(pending, 409)
        pending = self.confirm()
        (self.home / 'denylist.txt').write_text(DNS)
        self.request(pending, 400)

    def test_invalid_inputs_cannot_reach_checker(self):
        for addr in [SERVER, '127.0.0.1', '::1', '0.0.0.0', '192.168.10.1', 'dns.invalid', '8.8.8.8#DIRECT', None, []]:
            self.request(self.body | dict(upstream_ip=addr), 400)
        for scheme in ['http', 'socks5']:
            row = add(self.desk, scheme, '93.184.216.38', scheme=scheme)
            self.request(self.body | dict(selection=[row]), 400)
        self.request(self.body | dict(targets=[]), 400)
        self.check.assert_not_called()
        self.check.return_value = vpn_core.CheckStatus.INVALID_CONFIG
        self.request(self.body, 400)

    def test_raw_import_does_not_establish_trust(self):
        item = parse_exit('https://' + SERVER + ':8443', source=Source.IMPORT)
        with self.assertRaises(VpnError):
            vpn_core.default_route_document([item], DNS)


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1' and
                     os.getenv('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'), 'requires Chrome and pinned local core')
class DefaultRouteDesktop(unittest.TestCase):
    def test_explicit_consent_then_export(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        vpn_distribution.install(self.home, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        add(self.server.app.personal, 'Office', SERVER, password='first-secret')
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='Office').check()
        area = panel.locator('#vpn-default-tun')
        area.locator('summary').click()
        area.get_by_role('textbox').fill(DNS)
        check = button(area, 'Check and save default route profile')
        expect(check).to_be_disabled()
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        trust.check()
        self.page.once('dialog', lambda d: d.dismiss())
        check.click()
        expect(trust).not_to_be_checked()
        trust.check()
        prompts = []

        def accept(dialog):
            prompts.append(dialog.message)
            dialog.accept()
        self.page.on('dialog', accept)
        with self.page.expect_download(timeout=13000) as downloaded:
            check.click()
        self.assertEqual(len(prompts), 2)
        self.assertIn('default route', prompts[0])
        self.assertIn(DNS, prompts[0])
        self.assertIn('passwords', prompts[1])
        self.assertEqual(downloaded.value.suggested_filename, 'personal-default-tun.yaml')
        assert_profile(self, json.loads(downloaded.value.path().read_bytes()))
        expect(trust).not_to_be_checked()
