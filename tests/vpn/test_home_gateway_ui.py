"""Playwright Chrome UI test for the desktop home gateway card and network printer hint."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome UI test')
class HomeGatewayUiTests(unittest.TestCase):
    route = ui.Desktop.route
    open = ui.Desktop.open
    until = ui.Desktop.until
    home = ui.Desktop.home
    way = ui.Desktop.way

    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.folder)
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = os.environ.get('PROXY_WORKBENCH_TEST_CHROME_PATH')
        args = ['--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']
        if chrome:
            args.extend(['--single-process', '--disable-gpu'])
        self.browser = playwright.chromium.launch(
            channel=None if chrome else 'chrome', executable_path=chrome, headless=True, args=args,
        )
        self.addCleanup(self.browser.close)
        self.context = self.browser.new_context(viewport={'width': 1440, 'height': 900}, locale='en-US')
        self.addCleanup(self.context.close)
        self.stub = ui.Stub()
        self.errors = []
        self.context.route('**/*', self.route)
        self.page = self.context.new_page()
        self.page.on('pageerror', lambda err: self.errors.append(str(err)))
        self.addCleanup(lambda: self.assertEqual(self.errors, []))

    def test_gateway_card_refusals_four_numbers_seen_and_restore(self):
        from playwright.sync_api import expect

        self.stub.state['nodes'] = [ui.node(1, name='HomeBox', last=ui.passed(20))]
        self.stub.replies['home_gateway.status'] = lambda _b: dict(
            ok=True, running=False, mode=None, host='192.168.1.10', network='192.168.1.0/24',
            subnet_mask='255.255.255.0', prefix_length=24, devices=[], numbers=[], last_seen={},
            own_servers=[dict(id='a' * 16, name='HomeBox', kind='vless', port=19101)],
            issues=[], everything_supported=False, everything_reason='trial_pending',
            needs_restore=False, tv_note=False,
        )
        self.stub.replies['home_gateway.discover'] = lambda _b: dict(
            ok=True, host='192.168.1.10', network='192.168.1.0/24',
            devices=[dict(address='192.168.1.60', kind='tv', label='AirPlay')],
            own_servers=[dict(id='a' * 16, name='HomeBox', kind='vless', port=19101)],
            issues=[dict(code='port_taken', ports=[53, 80])],
            everything_supported=False,
        )
        started = {'on': False, 'tv_note': False}

        def start_reply(body):
            if not body.get('ipv4_confirmed'):
                return dict(ok=True, started=False, refused=True, issues=[dict(code='ipv4_confirm_required')])
            started['on'] = True
            return dict(ok=True, started=True, refused=False, issues=[], host='192.168.1.10', port=19101,
                        numbers=[dict(device_ip='192.168.1.60', subnet_mask='255.255.255.0',
                                      prefix_length=24, gateway='192.168.1.10', dns='192.168.1.10')])

        def status_reply(_b):
            return dict(
                ok=True, running=started['on'], mode='web' if started['on'] else None,
                host='192.168.1.10', network='192.168.1.0/24', subnet_mask='255.255.255.0', prefix_length=24,
                devices=['192.168.1.60'] if started['on'] else [],
                numbers=[dict(device_ip='192.168.1.60', subnet_mask='255.255.255.0',
                              gateway='192.168.1.10', dns='192.168.1.10')] if started['on'] else [],
                last_seen={'192.168.1.60': 7} if started['on'] else {},
                own_servers=[dict(id='a' * 16, name='HomeBox', kind='vless', port=19101)],
                issues=[], everything_supported=False, everything_reason='trial_pending',
                needs_restore=False, tv_note=started['tv_note'],
            )

        def stop_reply(_b):
            started['on'] = False
            started['tv_note'] = True
            return dict(ok=True, stopped=True, restored=True, tv_note=True)

        self.stub.replies['home_gateway.start'] = start_reply
        self.stub.replies['home_gateway.stop'] = stop_reply

        self.home()
        self.way('phone')
        area = self.page.locator('#ob-phone')
        area.get_by_role('button', name='TV and console').click()
        area.locator('#ob-tv-gateway').click()
        step = area.locator('#ob-tv-gateway-step')
        expect(step).to_be_visible()
        expect(step).to_contain_text('No real TV or console')
        expect(step.locator('#ob-homegw-mode-note')).to_contain_text('not released on this system')

        step.locator('#ob-homegw-find').click()
        expect(step.locator('#ob-homegw-refusals')).to_contain_text('Ports 53, 80')
        step.locator('#ob-homegw-device').select_option('192.168.1.60')

        step.locator('#ob-homegw-start').click()
        expect(step.locator('#ob-homegw-refusals')).to_contain_text('IPv6')

        self.stub.replies['home_gateway.status'] = status_reply
        step.locator('#ob-homegw-ipv4-ok').check()
        step.locator('#ob-homegw-start').click()
        expect(step.locator('#ob-homegw-n-ip')).to_have_text('192.168.1.60')
        expect(step.locator('#ob-homegw-n-mask')).to_have_text('255.255.255.0')
        expect(step.locator('#ob-homegw-n-gw')).to_have_text('192.168.1.10')
        expect(step.locator('#ob-homegw-n-dns')).to_have_text('192.168.1.10')
        expect(step.locator('#ob-homegw-seen')).to_contain_text('7 s ago')

        step.locator('#ob-homegw-restore').click()
        expect(step.locator('#ob-homegw-tv-note')).to_be_visible()
        expect(step.locator('#ob-homegw-tv-note')).to_contain_text('Automatic')

    def test_needs_restore_hides_empty_numbers_and_retranslates_refusals(self):
        from playwright.sync_api import expect

        self.stub.state['nodes'] = [ui.node(1, name='HomeBox', last=ui.passed(20))]
        self.stub.replies['home_gateway.status'] = lambda _b: dict(
            ok=True, running=False, mode=None, host='192.168.1.10', network='192.168.1.0/24',
            subnet_mask='255.255.255.0', prefix_length=24, devices=[], numbers=[], last_seen={},
            own_servers=[dict(id='a' * 16, name='HomeBox', kind='vless', port=19101)],
            issues=[dict(code='port_taken', ports=[53, 80])],
            everything_supported=False, everything_reason='trial_pending',
            needs_restore=True, tv_note=False,
        )
        self.home()
        self.way('phone')
        area = self.page.locator('#ob-phone')
        area.get_by_role('button', name='TV and console').click()
        area.locator('#ob-tv-gateway').click()
        step = area.locator('#ob-tv-gateway-step')
        expect(step.locator('#ob-homegw-restore')).to_be_visible()
        expect(step.locator('#ob-homegw-numbers-wrap')).to_be_hidden()
        expect(step.locator('#ob-homegw-device option').first).to_have_text('Choose a device…')
        expect(step.locator('#ob-homegw-refusals')).to_contain_text('Ports 53, 80')

    def test_network_printer_hint_appears_with_one_button_and_opens_nearby(self):
        from playwright.sync_api import expect

        state = {'mode': 'normal', 'show': True}
        self.stub.replies['nearby.status'] = lambda _b: dict(
            ok=True, mode=state['mode'], printer_hint=dict(show=state['show'], mode=state['mode'], can_open=True),
        )
        self.stub.replies['nearby.check'] = lambda _b: dict(
            ok=True, reason='found', count=1, kinds=['printer'], blockers=['vpn_routes'], can_fix=True,
            confirm='tok-123',
        )

        def change_reply(body):
            state['mode'] = body['choice']
            state['show'] = False
            return dict(ok=True, reason=body['choice'])

        self.stub.replies['nearby.change'] = change_reply
        self.home()
        hint = self.page.locator('#ob-nearby-printer-hint')
        expect(hint).to_be_visible()
        expect(hint).to_contain_text('network printer')
        btn = hint.get_by_role('button', name='Allow home printer')
        expect(btn).to_be_visible()
        btn.click()
        expect(self.page.locator('#ob-nearby')).to_be_visible()
        expect(hint).to_be_hidden()
        self.assertIn('nearby.check', self.stub.actions())
        self.assertIn('nearby.change', self.stub.actions())


if __name__ == '__main__':
    unittest.main()
