"""Private Shadowsocks links in the existing node-port workflow."""
import base64
import json
import os
import sys
import unittest
from urllib.parse import quote

from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_nodes201 as nodes


_PASSWORD = 'temporary:pass@#%'
_ADDRESS = nodes._SERVER + ':18443'


def sip002(method='aes-256-gcm', password=_PASSWORD):
    token = base64.urlsafe_b64encode(f'{method}:{password}'.encode()).decode().rstrip('=')
    return f'ss://{token}@{_ADDRESS}'


def ss2022(bits=256, size=None):
    key = base64.b64encode(b'\xfb\xff' * ((size or bits // 8) // 2)).decode()
    return f'ss://2022-blake3-aes-{bits}-gcm:{quote(key, safe="")}@{_ADDRESS}/#private', key


class Shadowsocks(unittest.TestCase):
    def test_allowed_methods_and_restricted_client_profiles(self):
        cases = [(sip002(m), m, _PASSWORD) for m in ('aes-128-gcm', 'aes-256-gcm', 'chacha20-ietf-poly1305')]
        for bits in (128, 256):
            link, key = ss2022(bits)
            cases.append((link, f'2022-blake3-aes-{bits}-gcm', key))
        raw = '\n'.join(link for link, _, _ in cases).encode()
        parsed = vpn_nodes.parse(raw)
        self.assertEqual(parsed, vpn_nodes.parse(base64.b64encode(raw)))
        for node, (link, method, secret) in zip(parsed, cases, strict=True):
            self.assertEqual((node.kind, node.method, node.sni), ('ss', method, None))
            self.assertNotIn(secret, repr(node))
            self.assertEqual(node.outbound(), dict(type='ss', name='Personal', server=nodes._SERVER,
                                                   port=18443, udp=False, password=secret, cipher=method))
            for client in ('mihomo', 'sing-box'):
                profile = vpn_nodes.client_profile(node, 'owned.invalid', 15432, client, 'local-only')
                self.assertNotIn(secret, repr(profile))
                data = json.loads(profile.to_bytes())
                if client == 'mihomo':
                    self.assertEqual(data['proxies'], [node.outbound()])
                    self.assertFalse(data['allow-lan'])
                    self.assertEqual(data['rules'], ['NETWORK,UDP,REJECT',
                        'AND,((DOMAIN,owned.invalid),(DST-PORT,443)),Personal', 'MATCH,REJECT'])
                else:
                    self.assertEqual(data['outbounds'], [dict(type='shadowsocks', tag='Personal',
                        server=nodes._SERVER, server_port=18443, network='tcp', password=secret, method=method)])
                    self.assertEqual(data['route']['rules'], [dict(domain=['owned.invalid'], port=443,
                        network='tcp', action='route', outbound='Personal'), dict(action='reject')])

    def test_whole_list_rejected_on_unsafe_or_ambiguous_link(self):
        good = sip002()
        link, key = ss2022()
        invalid = [
            sip002('none'), sip002('aes-256-cfb'), sip002('rc4-md5'), sip002('2022-blake3-aes-256-gcm', key),
            sip002(password='short'), sip002(password='bad\n' + _PASSWORD), sip002(password='x' * 129),
            f'ss://aes-256-gcm:{_PASSWORD}@{_ADDRESS}', f'ss://{_PASSWORD}@{_ADDRESS}',
            good.replace(nodes._SERVER, 'localhost'), good.replace(nodes._SERVER, '127.0.0.1'),
            good.replace('18443', '0'), good.replace('18443', '65536'), good.replace('@', '@@'),
            good + '/?plugin=obfs', good + '?security=tls', good + '/path', good + '\n' + good + '#different',
            ss2022(256, 16)[0], ss2022(128, 32)[0], link.replace('%3D', ''), link.replace('%2B', '%ZZ'),
            link.replace('@', ':extra@'), link.replace('#', '?plugin=example#'),
            nodes._VLESS.replace('security=tls', 'security=none'), nodes._TROJAN.split('?')[0],
        ]
        for value in invalid:
            with self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse((sip002('aes-128-gcm') + '\n' + value).encode())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class PrivateFile(unittest.TestCase):
    # Reuse the private file and simulated core of the TLS regression suite.
    setUp = nodes.Commands.setUp
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach

    def test_consent_credentials_policy_and_refusal(self):
        self.conf.write_text(sip002())
        output = self.home / 'client'
        flags = ['--export-port', '1', '--port', '15432', '--client', 'mihomo', '--output', str(output)]
        plan = self.cli(*flags)
        self.assertEqual(plan['rows'], [dict(row=1, protocol='ss')])
        self.assertNotIn(_PASSWORD, str(plan))
        confirm = ['--confirm', plan['confirm']]
        for approval in ('--confirm-credentials', '--confirm-owner'):
            self.assertEqual(self.cli(*flags, *confirm, approval, expected=2)['code'], 'confirmation_required')
        confirm += ['--confirm-credentials', '--confirm-owner']
        deny = self.home / 'denylist.txt'
        for host in (nodes._SERVER, 'owner.invalid'):
            deny.write_text(host + '\n')
            self.assertEqual(self.cli(*flags, *confirm, expected=2)['code'], 'local_policy')
        deny.write_text('')
        self.probe.assert_not_called()
        self.probe.return_value = dict(result='target_refused', http_status=429)
        self.assertEqual(self.cli(*flags, *confirm, expected=1)['rows'][0]['http_status'], 429)
        self.assertFalse(output.exists())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_distinguishes_aead_and_tls_before_approval(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        self.conf.write_text(sip002() + '\n' + nodes._TROJAN)
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        self.page.goto(self.page.url.split('#')[0] + '#gateway')
        self.page.reload()
        panel = self.page.locator('#node-port')
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        panel.get_by_role('button', name='Review nodes').click()
        rows = panel.locator('tbody tr')
        expect(rows.nth(0)).to_contain_text('Shadowsocks · AEAD')
        expect(rows.nth(1)).to_contain_text('trojan · TLS')
        self.start.assert_not_called()
        panel.get_by_label('I manage these').check()
        panel.get_by_role('button', name='Check all nodes', exact=True).click()
        expect(rows.nth(1)).to_contain_text('HTTP 204')
        expect(rows.nth(0)).to_contain_text('Shadowsocks · AEAD')
        for value in (_PASSWORD, nodes._SERVER, sip002()):
            self.assertNotIn(value, panel.inner_text())
