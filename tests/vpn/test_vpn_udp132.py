"""UDP evidence belongs to a selected exit, independent of the exported rule."""
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from proxy_workbench.vpn.personal import PersonalPool
from tests.proxies.checks import test_personal_browser as browser
from tests.support.offline_guard import offline_network


URIS = ('socks5://tested.invalid:1080', 'socks5h://other.invalid:1080', 'http://web.invalid:8080')


class UdpReports(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]

    def test_udp_checks_are_independent_of_protocol_and_profile(self):
        raw = vpn_devices.compatibility(self.pool, include_credentials=False)
        self.assertEqual(raw['transport']['udp_checks'], ['untested'] * 3)
        passed, failed, untested = self.pool
        measured = [passed.confirmed(udp=True), failed.confirmed(udp=False), untested]
        report = vpn_devices.compatibility(measured[::-1], include_credentials=False)
        self.assertEqual(report['transport']['udp_checks'], ['untested', 'failed', 'passed'])
        self.assertEqual(report['transport']['udp_policy'], {'sing-box': 'blocked', 'clash': 'blocked',
                                                            'links': 'unspecified', 'base64': 'unspecified'})
        self.assertEqual(report['udp'], 'unknown')
        self.assertFalse(report['device_tested'])
        self.assertNotIn('.invalid', json.dumps(report))
        for item in measured:
            self.assertNotIn(item.id, json.dumps(report))
        for kind in ('clash', 'sing-box'):
            profile = json.loads(vpn_devices.RENDERERS[kind](measured).to_bytes())
            if kind == 'clash':
                self.assertEqual(profile['rules'][0], 'NETWORK,UDP,REJECT')
            else:
                self.assertEqual(profile['route']['rules'], [dict(network='udp', action='reject')])
        with self.assertRaisesRegex(VpnError, 'approval_expired'):
            vpn_devices.compatibility(measured, include_credentials=False, recheck=lambda: self.pool)

    def test_missing_udp_rule_is_a_refusal_and_never_reported_as_blocked(self):
        for kind in ('clash', 'sing-box'):
            original = vpn_devices.RENDERERS[kind]

            def no_rule(exits, **options):
                data = json.loads(original(exits, **options).to_bytes())
                if kind == 'clash':
                    data['rules'].pop(0)
                else:
                    data['route']['rules'].clear()
                return vpn_core._encode(data)

            with self.subTest(kind=kind), patch.dict(vpn_devices.RENDERERS, {kind: no_rule}):
                report = vpn_devices.compatibility(self.pool, include_credentials=False)
                self.assertEqual(report['transport']['udp_policy'][kind], 'refused')
                self.assertEqual(report['formats'][kind]['refusal'], 'render_mismatch')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class UdpBrowser(unittest.TestCase):
    def test_selection_format_changes_and_direct_delivery_confirmations(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        desk = self.server.app.personal
        for uri, provider in zip(URIS, ('Alpha', 'Beta', 'Other')):
            ticket = desk.handle('preview', dict(text=uri))['ticket']
            rows = desk.handle('import', dict(ticket=ticket, storage='session', provider=provider))['items']
            row = next(item for item in rows if item['provider'] == provider)
            conn, stamp = desk._db['session'], time.time()
            self.assertTrue(personal_history.record(conn, row['id'], row['revision'],
                                                    'https://service.invalid/ready', 'passed', 10., stamp))
            conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?",
                         (stamp, row['id']))

        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        alpha = panel.get_by_role('checkbox', name='Alpha')
        beta = panel.get_by_role('checkbox', name='Beta')
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        display = panel.locator('.vpn-udp')
        output = panel.get_by_label('Device profile format')
        blocked = 'This profile blocks UDP.'
        unknown = 'UDP support on the device is untested.'
        untested = 'Exits without a UDP test'
        passed = 'Exits that passed the UDP test'
        failed = 'Exits that failed the UDP test'
        expect(display).to_be_empty()
        alpha.check()
        beta.check()
        expect(display).to_contain_text(untested + ' · 2')
        expect(display).to_contain_text(blocked)
        dialogs = []

        def decline(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.on('dialog', decline)
        trust.check()
        for kind in ('sing-box', 'clash', 'links', 'base64'):
            output.select_option(kind)
            warning = blocked if kind in ('sing-box', 'clash') else unknown
            expect(display).to_contain_text(warning)
            for name in ('Save device profile', 'Create local subscription'):
                button(panel, name).click()
                self.assertIn(warning, dialogs[-1])
                self.assertIn('Games and calls', dialogs[-1])
        self.assertEqual(len(dialogs), 8)
        original = PersonalPool.resolve

        def measured(pool):
            # Synthetic observations for the two exact objects returned by
            # the real approval path. No network test or device is involved.
            return [item.confirmed(udp=item.entry.endpoint.host == 'tested.invalid') for item in original(pool)]

        with patch.object(PersonalPool, 'resolve', measured):
            button(panel, 'Check export formats').click()
            expect(display).to_contain_text(passed + ' · 1')
            expect(display).to_contain_text(failed + ' · 1')
        expect(display).to_contain_text(unknown)
        output.select_option('clash')
        expect(display).to_contain_text(blocked)
        expect(display).not_to_contain_text('tested.invalid')
        alpha.uncheck()
        expect(display).to_contain_text(untested + ' · 1')
        expect(display).not_to_contain_text(passed)
        expect(display).not_to_contain_text(failed)
        beta.uncheck()
        expect(display).to_be_empty()
