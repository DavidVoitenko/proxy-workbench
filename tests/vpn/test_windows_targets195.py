"""Windows device exports only. The optional Darwin core checks syntax without starting a tunnel."""

import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.clients.profile_review import approved_default
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture
from tests.vpn.test_vpn_two_hop185 import add

ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'
SERVER, RESOLVER = '93.184.216.34', '93.184.216.35'
DNS = '2001:db8::53'
TARGETS = ['93.184.216.36', '93.184.216.37']
PASSWORD = 'windows-export-fixture'
CONSENT = {'default': 'confirm_default_route', 'split': 'confirm_routes'}


def assert_windows_file(test, mode, filename, raw):
    test.assertEqual(filename, f'windows-personal-{mode}-tun.yaml')
    doc = json.loads(raw)
    test.assertFalse({'secret', 'external-controller', 'mixed-port', 'authentication', 'proxy-providers'} & doc.keys())
    test.assertFalse(doc['allow-lan'])
    proxy, = doc['proxies']
    test.assertEqual((proxy['server'], proxy['password']), (SERVER, PASSWORD))
    tun, dns = doc['tun'], doc['dns']
    test.assertTrue(tun['enable'] and tun['auto-route'] and dns['enable'])
    test.assertEqual(tun['device'], 'pwbtun0')
    test.assertIs(tun['strict-route'], mode == 'default')
    test.assertEqual(dns['fallback'], [])
    test.assertFalse(dns['use-system-hosts'])
    if mode == 'default':
        upstream = f'https://{RESOLVER}/dns-query#Personal'
        test.assertEqual(tun['dns-mode'], 'hijack')
        test.assertEqual(tun['dns-hijack'], ['any:53', 'tcp://any:53'])
        test.assertNotIn('route-address', tun)
        test.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
                                        'DST-PORT,53,REJECT', 'NETWORK,TCP,Personal', 'MATCH,REJECT'])
        test.assertEqual(approved_default(raw, target='windows')[1], RESOLVER)
    else:
        upstream = f'tls://{RESOLVER}:853'
        test.assertEqual(tun['dns-mode'], 'disabled')
        test.assertEqual(tun['dns-hijack'], [f'udp://[{DNS}]:53'])
        test.assertEqual(tun['route-address'], [f'{DNS}/128', *(f'{ip}/32' for ip in TARGETS)])
        test.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
                                        *(f'IP-CIDR,{ip}/32,Personal,no-resolve' for ip in TARGETS), 'MATCH,REJECT'])
        with test.assertRaises(VpnError):
            approved_default(raw, target='windows')
    for key in ('nameserver', 'direct-nameserver', 'default-nameserver', 'proxy-server-nameserver'):
        test.assertEqual(dns[key], [upstream])
    for target in ('linux', 'macos'):
        with test.assertRaises(VpnError):
            approved_default(raw, target=target)


class WindowsApproval(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        account = add(self.desk, 'Office', SERVER, password=PASSWORD)
        self.base = dict(selection=[account], confirm=True, upstream_ip=RESOLVER, target='windows')
        self.enterContext(patch.object(vpn_distribution, 'resolve_pinned',
                                       return_value=(Path('/local'), 'a' * 64, 'v1.19.35')))
        self.check = self.enterContext(patch.object(vpn_core.Mihomo, 'check', return_value=vpn_core.CheckStatus.OK))

    def post(self, body, expected=200):
        response = self.client.post(fixture.URL, json=body)
        self.assertEqual(response.status_code, expected, response.json().get('code'))
        if expected != 200 or body.get('step') != 'save':
            for marker in (PASSWORD, '93.184.', DNS, '"content"', '"filename"'):
                self.assertNotIn(marker, response.text)
        else:
            self.assertIn('no-store', response.headers['Cache-Control'])
        return response.json()

    def request(self, mode):
        body = dict(self.base, action=f'{mode}-tun-export', step='review')
        if mode == 'split':
            body.update(dns_ip=DNS, targets=TARGETS)
        return body

    def save(self, mode, token):
        return self.request(mode) | {'step': 'save', 'token': token, CONSENT[mode]: True, 'confirm_credentials': True}

    def test_only_checked_windows_profile_can_be_saved_once(self):
        for mode in CONSENT:
            with self.subTest(mode=mode):
                review = self.post(self.request(mode))
                self.assertEqual(set(review), {'token', 'credentials', 'expires_in'})
                self.assertTrue(review['credentials'])
                options = self.check.call_args.kwargs
                if mode == 'default':
                    self.assertEqual(options, dict(target='windows', default_resolver=RESOLVER))
                else:
                    self.assertEqual(options, dict(target='windows', split_file=True,
                                                   tun_dns=vpn_core.TunDns(RESOLVER, DNS, tuple(TARGETS))))
                save = self.save(mode, review['token'])
                result = self.post(save)
                assert_windows_file(self, mode, result['filename'], result['content'].encode())
                self.post(save, 409)

    def test_token_binds_platform_scope_and_addresses_even_on_failed_save(self):
        for mode, other in [('default', 'split'), ('split', 'default')]:
            changes = [dict(target='linux'), dict(target='macos'), dict(upstream_ip='93.184.216.38')]
            if mode == 'split':
                changes.extend([dict(dns_ip='192.0.2.53'), dict(targets=TARGETS[:1])])
            for change in changes:
                with self.subTest(mode=mode, changed=list(change)):
                    save = self.save(mode, self.post(self.request(mode))['token'])
                    self.post(save | change, 409)
                    self.post(save, 409)
            token = self.post(self.request(mode))['token']
            self.post(self.save(other, token), 409)
            for target in ('linux', 'macos'):
                token = self.post(self.request(mode) | {'target': target})['token']
                self.post(self.save(mode, token), 409)

    def test_separate_permissions_and_successful_check_required(self):
        for mode, consent in CONSENT.items():
            body = self.request(mode)
            self.post(body | {'confirm': False}, 400)
            for flag in (consent, 'confirm_credentials'):
                save = self.save(mode, self.post(body)['token'])
                self.post(save | {flag: False}, 400)
                self.post(save, 409)
        self.check.return_value = vpn_core.CheckStatus.INVALID_CONFIG
        for mode in CONSENT:
            self.assertNotIn('token', self.post(self.request(mode), 400))


@unittest.skipUnless(sys.platform == 'darwin' and os.getenv(ARCHIVE) and
                     os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome and pinned macOS core')
class WindowsDesktop(unittest.TestCase):
    def test_default_route(self):
        self.download('default', 'Check and save default route profile', 'DNS interception')

    def test_selected_routes(self):
        self.download('split', 'Check and save TUN profile', 'does not select a system DNS server')

    def download(self, mode, label, warning):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        vpn_distribution.install(self.home, archive=Path(os.environ[ARCHIVE]))
        add(self.server.app.personal, 'Office', SERVER, password=PASSWORD)
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='Office').check()
        area = panel.locator(f'#vpn-{mode}-tun')
        area.locator('summary').click()
        if mode == 'default':
            area.get_by_role('textbox').fill(RESOLVER)
        else:
            area.get_by_label('DNS address to capture').fill(DNS)
            area.get_by_label('DNS over TLS server').fill(RESOLVER)
            area.get_by_label('Destination IPv4 addresses').fill('\n'.join(TARGETS))
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        check = button(area, label)
        trust.check()
        expect(check).to_be_enabled()
        area.get_by_role('combobox').select_option('windows')
        expect(area).to_contain_text(warning)
        expect(trust).not_to_be_checked()
        expect(check).to_be_disabled()
        prompts, steps = [], []

        def observe(request):
            if request.url.endswith(fixture.URL) and request.method == 'POST':
                body = request.post_data_json
                if body['action'].endswith('-tun-export'):
                    steps.append((body['action'], body['target'], body['step']))

        def accept(dialog):
            prompts.append(dialog.message)
            dialog.accept()

        self.page.on('request', observe)
        trust.check()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        check.click()
        expect(trust).not_to_be_checked()
        review = (f'{mode}-tun-export', 'windows', 'review')
        self.assertEqual(steps, [review])
        trust.check()
        self.page.on('dialog', accept)
        with self.page.expect_download(timeout=13000) as downloaded:
            check.click()
        expect(trust).not_to_be_checked()
        self.assertEqual(steps, [review, review, (f'{mode}-tun-export', 'windows', 'save')])
        self.assertEqual(len(prompts), 2)
        for marker in ('Windows profile', warning, RESOLVER):
            self.assertIn(marker, prompts[0])
        if mode == 'split':
            for marker in (DNS, *TARGETS):
                self.assertIn(marker, prompts[0])
        self.assertIn('passwords', prompts[1])
        self.assertNotIn(PASSWORD, ''.join(prompts))
        file = downloaded.value
        assert_windows_file(self, mode, file.suggested_filename, file.path().read_bytes())
        status = self.server.client.post(fixture.URL, json={'action': 'status'}).json()
        self.assertFalse(status['running'] or status['tunnel'])
