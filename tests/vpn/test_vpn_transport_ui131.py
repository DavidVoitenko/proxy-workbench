"""Loopback Chrome exercise with a synthetic owner selection and stub delivery API."""
import os
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.proxies.checks import test_personal_browser as browser


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TransportPanelTests(unittest.TestCase):
    def test_format_markers_follow_the_selection_and_warn_before_delivery(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        calls = []
        exits = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in (
            'socks5h://private-node.invalid:1080', 'https://192.0.2.1:8443')]
        candidates = [dict(id='acc_' + str(i) * 24, storage='session', revision=1, provider=name)
                      for i, name in enumerate(('Alpha', 'Beta'))]

        def respond(route):
            body = route.request.post_data_json
            calls.append(body['action'])
            if body['action'] == 'status':
                return route.fulfill(json=dict(core=dict(ok=False), candidates=candidates,
                                               devices=dict(served=[], listening=False)))
            if body['action'] == 'formats':
                group = [item for candidate, item in zip(candidates, exits)
                         if any(choice['id'] == candidate['id'] for choice in body['selection'])]
                return route.fulfill(json=vpn_devices.compatibility(group, include_credentials=False))
            route.abort()

        self.page.route('**/api/personal/vpn-preview', respond)
        button(panel, 'VPN setup').click()
        alpha = panel.get_by_role('checkbox', name='Alpha')
        beta = panel.get_by_role('checkbox', name='Beta')
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        display = panel.locator('.vpn-transport')
        output = panel.get_by_label('Device profile format')
        lost = 'This format changes SOCKS5h to SOCKS5.'
        kept = 'The SOCKS5h scheme is preserved.'
        names = 'Proxies with a hostname'
        unknown = 'This format check does not test DNS, TLS or HTTP CONNECT.'
        alpha.check()
        trust.check()
        button(panel, 'Check export formats').click()
        expect(display).to_contain_text(lost)
        expect(display).to_contain_text(names + ' · 1')
        expect(display).to_contain_text(unknown)
        expect(display).not_to_contain_text('private-node')
        for kind in ('links', 'base64', 'clash', 'sing-box'):
            output.select_option(kind)
            preserved = kind in ('links', 'base64')
            expect(display).to_contain_text(kept if preserved else lost)
            expect(display).not_to_contain_text(lost if preserved else kept)
            expect(display).to_contain_text(unknown)
        dialogs = []

        def decline(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.on('dialog', decline)
        trust.check()
        for name in ('Save device profile', 'Create local subscription'):
            button(panel, name).click()
            self.assertIn(lost, dialogs[-1])
        self.assertEqual(len(dialogs), 2)
        output.select_option('links')
        button(panel, 'Save device profile').click()
        self.assertNotIn(lost, dialogs[-1])
        alpha.uncheck()
        expect(display).to_be_empty()
        beta.check()
        trust.check()
        button(panel, 'Check export formats').click()
        expect(display).to_have_text(unknown)
        self.assertEqual(calls, ['status', 'formats', 'formats'])

    def test_direct_delivery_uses_status_schemes_without_an_extra_request(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        desk = self.server.app.personal
        for scheme in ('http', 'socks5h'):
            ticket = desk.handle('preview', dict(text=f'{scheme}://private-{scheme}.invalid:8123'))['ticket']
            rows = desk.handle('import', dict(ticket=ticket, storage='session', provider=scheme))['items']
            row = next(item for item in rows if item['provider'] == scheme)
            conn, stamp = desk._db['session'], time.time()
            self.assertTrue(personal_history.record(conn, row['id'], row['revision'],
                                                    'https://service.invalid/ready', 'passed', 10., stamp))
            conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?",
                         (stamp, row['id']))

        calls, dialogs = [], []
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        url = '/api/personal/vpn-preview'
        self.page.on('request', lambda req: calls.append(req.post_data_json['action']) if req.url.endswith(url) else None)
        with self.page.expect_response(lambda response: response.url.endswith(url)) as pending:
            button(panel, 'VPN setup').click()
        status = pending.value.json()
        self.assertCountEqual([row['scheme'] for row in status['candidates']], ['http', 'socks5h'])
        self.assertNotIn('.invalid', pending.value.text())
        http = panel.get_by_role('checkbox', name='http')
        remote = panel.get_by_role('checkbox', name='socks5h')
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        display = panel.locator('.vpn-transport')
        output = panel.get_by_label('Device profile format')
        lost = 'This format changes SOCKS5h to SOCKS5.'

        def decline(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.on('dialog', decline)
        http.check()
        trust.check()
        button(panel, 'Save device profile').click()
        self.assertNotIn(lost, dialogs[-1])
        remote.check()
        expect(trust).not_to_be_checked()
        expect(display).to_contain_text(lost)
        trust.check()
        for kind in ('sing-box', 'clash', 'links', 'base64'):
            output.select_option(kind)
            for name in ('Save device profile', 'Create local subscription'):
                button(panel, name).click()
                self.assertEqual(lost in dialogs[-1], kind in ('sing-box', 'clash'))
        output.select_option('clash')
        remote.uncheck()
        expect(display).to_be_empty()
        trust.check()
        button(panel, 'Create local subscription').click()
        self.assertNotIn(lost, dialogs[-1])
        remote.check()
        expect(display).to_contain_text(lost)
        button(panel, 'Refresh').click()
        expect(display).to_be_empty()
        expect(remote).not_to_be_checked()
        # A wake check runs independently while the user reviews a profile.
        # Neither the format switches nor cancelled approvals may send a request.
        self.assertEqual([call for call in calls if call != 'wake-status'], ['status', 'status'])
        self.assertEqual(len(dialogs), 10)
