"""Default-route IPv6 needs measured capability, local review and fresh owner consent."""
from __future__ import annotations

import json
import os
from pathlib import Path
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history, profiles as personal_profiles
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.clients import profile_review as vpn_profile_review
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.vpn import test_default_tun193 as default, test_linux_guard193 as firewall
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own.test_ipv6gateway208 import SPEC
from tests.vpn.test_vpn_two_hop185 import add


def observe(desk, row, *, exit_family=6, target=True, at=None):
    """Record a synthetic response with the actual personal history format."""
    db = desk._db[row['storage']]
    if at is None:
        previous = db.execute('SELECT checked_at FROM personal WHERE id=?', (row['id'],)).fetchone()[0]
        at = time.time()
        deadline = time.monotonic() + 1.0
        while previous is not None and at <= previous:
            if time.monotonic() >= deadline:
                raise AssertionError('clock did not advance past previous observation')
            time.sleep(0.001)
            at = time.time()
    check = personal_profiles.validate(SPEC)[1]['targets'][0] if target else 'https://other.invalid/health'
    assert personal_history.record(db, row['id'], row['revision'], check, 'passed', 8, at, family=exit_family)
    db.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=8 WHERE id=?", (at, row['id']))
    return at


def verify(doc):
    assert doc['dns']['ipv6'] is True
    assert doc['dns']['fake-ip-range6'] == 'fdfe:dcba:9876::1/64'
    assert doc['dns']['fallback'] == []
    assert doc['dns']['nameserver'] == [f'https://{default.DNS}/dns-query#Personal']
    assert doc['rules'] == ['NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
                            'AND,((NETWORK,TCP),(IP-CIDR6,2000::/3,no-resolve)),Personal',
                            'IP-CIDR6,::/0,REJECT,no-resolve', 'NETWORK,TCP,Personal', 'MATCH,REJECT']
    assert doc['tun']['auto-route'] and doc['tun']['strict-route']
    assert not {'external-controller', 'mixed-port', 'secret'} & doc.keys()


def exit_for_test():
    return parse_exit('https://user:first-secret@93.184.216.34:8443', source=Source.OWNER_APPROVED)


class DesktopIPv6(unittest.TestCase):
    setUp = default.PersonalTun.setUp
    request = default.PersonalTun.request

    def v6(self, target='linux'):
        return dict(self.body, ipv6_tcp=True, target=target)

    def approved(self, target='linux'):
        body = self.v6(target)
        review = self.request(body)
        self.assertTrue(review['credentials'])
        return dict(body, step='save', token=review['token'], confirm_default_route=True,
                    confirm_ipv6=True, confirm_credentials=True)

    def test_latest_item_must_prove_both_ends(self):
        for proof in (None, dict(exit_family=4), dict(target=False)):
            if proof is not None:
                observe(self.desk, self.first, **proof)
            self.assertNotIn('verified_ipv6', self.request({'action': 'status'})['candidates'][0])
            self.request(self.v6(), 409)
        self.check.assert_not_called()
        stamp = observe(self.desk, self.first)
        self.assertTrue(self.request({'action': 'status'})['candidates'][0]['verified_ipv6'])
        observe(self.desk, self.first, at=stamp, target=False)
        self.request(self.v6(), 409)
        self.check.assert_not_called()

    def test_tampering_and_completed_checks_invalidate_consent(self):
        observe(self.desk, self.first)
        for setting in (False, None, 1, [], 'true'):
            self.request(dict(self.body, ipv6_tcp=setting), 400)
        self.request(dict(self.v6(), action='split-tun-export', targets=['93.184.216.36'], dns_ip='192.0.2.53'), 400)
        for key in ('confirm_ipv6', 'confirm_default_route', 'confirm_credentials'):
            approval = self.approved()
            self.request({**approval, key: False}, 400)
            self.request(approval, 409)
        approval = self.approved()
        observe(self.desk, self.first, exit_family=4)
        self.request(approval, 409)
        observe(self.desk, self.first)
        approval = self.approved()
        for key in ('ipv6_tcp', 'confirm_ipv6'):
            approval.pop(key)
        self.request(approval, 409)
        base = default.PersonalTun.confirm(self)
        self.request(dict(base, confirm_ipv6=True, ipv6_tcp=True), 409)
        self.request(dict(self.approved(), target='macos'), 409)

    def test_expired_review_and_changed_positive_evidence(self):
        observe(self.desk, self.first)
        approval = self.approved()
        preview = self.server.app.vpn_preview
        _, key, proof = preview._split_review
        preview._split_review = (time.monotonic() - 1, key, proof)
        self.request(approval, 409)
        approval = self.approved()
        observe(self.desk, self.first)
        self.request(approval, 409)
        self.request(self.approved())

    def test_each_os_uses_its_own_exact_profile(self):
        observe(self.desk, self.first)
        for target in ('linux', 'macos', 'windows'):
            with self.subTest(target=target):
                response = self.request(self.approved(target))
                self.assertTrue(self.check.call_args.kwargs['ipv6_tcp'])
                verify(json.loads(response['content']))
                raw = response['content'].encode()
                expected = vpn_core.default_route_document([exit_for_test().confirmed(ipv6=True)],
                                                          default.DNS, target=target, ipv6_tcp=True)
                self.assertEqual(raw, expected.to_bytes())
                item, address = vpn_profile_review.approved_default(raw, target=target, ipv6_tcp=True)
                self.assertIsNone(item.ipv6)
                self.assertEqual(address, default.DNS)
                with self.assertRaises(VpnError):
                    vpn_profile_review.approved_default(raw, target=target)
                for changed in (raw.replace(b'2000::/3', b'::/0'), raw.replace(b'UDP,REJECT', b'UDP,Personal'),
                                raw.replace(b'fdfe:dcba:9876', b'fd00:1111:2222')):
                    with self.assertRaises(VpnError):
                        vpn_profile_review.approved_default(changed, target=target, ipv6_tcp=True)

    def test_missing_or_untrusted_capability_cannot_widen_the_default(self):
        for capability in (None, False):
            with self.assertRaises(VpnError):
                vpn_core.default_route_document([exit_for_test().confirmed(ipv6=capability)], default.DNS,
                                                ipv6_tcp=True)
        untrusted = parse_exit('https://93.184.216.34:8443', source=Source.IMPORT).confirmed(ipv6=True)
        with self.assertRaises(VpnError):
            vpn_core.default_route_document([untrusted], default.DNS, ipv6_tcp=True)
        raw = vpn_core.default_route_document([exit_for_test().confirmed(ipv6=True)], default.DNS).to_bytes()
        default.assert_profile(self, json.loads(raw))


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class GuardReview(unittest.TestCase):
    setUp = firewall.Guard.setUp
    cli = firewall.Guard.cli

    def test_guard_does_not_open_an_ipv6_uplink(self):
        old = self.cli('--systemd', 'arm64')
        self.cli('--confirm-ipv6', success=False)
        raw = vpn_core.default_route_document([exit_for_test().confirmed(ipv6=True)], default.DNS,
                                              ipv6_tcp=True).to_bytes()
        self.input.write_bytes(raw)
        self.cli(success=False)
        args = ['--systemd', 'arm64', '--confirm-ipv6']
        self.cli(*args, '--confirm', old['confirmation'], success=False)
        preview = self.cli(*args)
        self.assertEqual(preview['ipv6_tcp'], 'via_approved_https')
        self.assertFalse(preview['direct_ipv6'])
        self.assertNotEqual(old['confirmation'], preview['confirmation'])
        self.assertEqual(old['sha256']['enable.nft'], preview['sha256']['enable.nft'])
        done = self.cli(*args, '--confirm', preview['confirmation'])
        self.assertTrue(done['written'])
        rules = (self.target / 'enable.nft').read_text()
        self.assertNotIn('ip6 daddr', rules)
        self.assertIn('policy drop', rules)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1' and
                     os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'), 'requires Chrome and a local core')
class Browser(unittest.TestCase):
    def test_checked_profile_and_consent_follow_the_selected_access(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        vpn_distribution.install(self.home, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        desk = self.server.app.personal
        good = add(desk, 'Office', default.SERVER, password='first-secret')
        add(desk, 'Other', '93.184.216.37')
        observe(desk, good)
        panel = self.page.locator('#vpn-preview')
        browser.PersonalBrowser.button(panel, 'VPN setup').click()
        office = panel.get_by_role('checkbox', name='Office')
        area = panel.locator('#vpn-default-tun')
        area.locator('summary').click()
        area.get_by_role('textbox').fill(default.DNS)
        ipv6 = area.get_by_label('Allow IPv6 TCP through this HTTPS proxy')
        expect(ipv6).to_be_disabled()
        office.check()
        expect(ipv6).to_be_enabled()
        ipv6.check()
        area.get_by_role('combobox').select_option('windows')
        expect(ipv6).not_to_be_checked()
        area.get_by_role('combobox').select_option('linux')
        ipv6.check()
        office.uncheck()
        expect(ipv6).to_be_disabled()
        expect(ipv6).not_to_be_checked()
        office.check()
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        trust.check()
        ipv6.check()
        expect(trust).not_to_be_checked()
        trust.check()
        prompts = []

        def accept(dialog):
            prompts.append(dialog.message)
            dialog.accept()

        self.page.on('dialog', accept)
        with self.page.expect_download(timeout=18000) as downloaded:
            browser.PersonalBrowser.button(area, 'Check and save default route profile').click()
        self.assertIn('No direct IPv6 fallback', prompts[0])
        self.assertIn('passwords', prompts[1])
        self.assertEqual(len(prompts), 2)
        self.assertEqual(downloaded.value.suggested_filename, 'personal-default-tun.yaml')
        raw = downloaded.value.path().read_bytes()
        verify(json.loads(raw))
        self.assertEqual(raw, vpn_core.default_route_document(
            [exit_for_test().confirmed(ipv6=True)], default.DNS, ipv6_tcp=True).to_bytes())
        expect(trust).not_to_be_checked()
