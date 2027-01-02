# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks from the first-time user walkthrough on the Internet tab."""
from __future__ import annotations

import os
from pathlib import Path
import unittest

from tests.unblock.servers import test_unblock_ui as ui

ROOT = Path(__file__).resolve().parents[2]


class WalkNewStaticTests(unittest.TestCase):
    def test_generic_error_does_not_point_to_hidden_details(self):
        for code, bad in (('en', 'open the details'), ('ru', 'откройте подробности')):
            text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
            line = next(row for row in text.splitlines() if "'workspace.unblock.err.generic':" in row)
            self.assertNotIn(bad, line)

    def test_checked_ago_uses_non_breaking_space_before_unit(self):
        for code in ('en', 'ru'):
            text = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
            for key in ('agoMin', 'agoHour', 'agoDay'):
                line = next(row for row in text.splitlines() if f"'workspace.unblock.places.{key}':" in row)
                self.assertIn('{count}\\u00a0', line)

    def test_routes_hints_do_not_contradict_browser_scope(self):
        en = (ROOT / 'frontend' / 'app' / 'en.mjs').read_text(encoding='utf-8')
        ru = (ROOT / 'frontend' / 'app' / 'ru.mjs').read_text(encoding='utf-8')
        self.assertIn("'workspace.unblock.routes.allHint': \"All sites you open.\"", en)
        self.assertIn("'workspace.unblock.routes.allHint': \"Все сайты, которые вы открываете.\"", ru)
        for text, bad in ((en, 'Each site will see your address.'), (ru, 'Каждый сайт увидит ваш адрес.')):
            for key in ('exceptHint', 'blockedHint'):
                line = next(row for row in text.splitlines() if f"'workspace.unblock.routes.{key}':" in row)
                self.assertNotIn(bad, line)

    def test_pause_later_block_and_mobile_scope_link_css(self):
        css = (ROOT / 'proxy_workbench' / 'ui' / 'style.css').read_text(encoding='utf-8')
        self.assertIn('.ob-pause-later', css)
        self.assertIn('#page-unblock :is(.ob-scope .ob-link, #ob-tray-offer-yes) { display: flex; width: fit-content; align-items: center; min-height: 44px; }', css)
        self.assertIn('#ob-site-doctor .ob-sd-sites .ob-sd-row > .button { flex: 1 1 100%; }', css)
        self.assertIn('width: fit-content;', css)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WalkNewBrowserTests(unittest.TestCase):
    route, until, last = ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def setUp(self):
        ui.Desktop.setUp(self)
        self.stub.state.update(
            auto=dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False),
            truth=dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False),
            capabilities=dict(device=True),
            options=dict(country='', must_open=[], device=False, allow_public=True, system_proxy=True, hide_address=False, kill_switch=False),
            pause=dict(kind=None, until=None, can=True, asks=False),
        )

    def show(self, query='', lang='ru'):
        self.page.add_init_script(f"if (location.protocol !== 'about:') localStorage.setItem('proxy-workbench-lang', '{lang}')")
        self.page.goto('about:blank')
        self.page.goto(self.url + query + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")

    def test_device_refused_hides_unrelated_network_helps(self):
        from playwright.sync_api import expect
        self.stub.state['auto']['code'] = 'device_refused'
        self.show()
        expect(self.page.locator('#ob-helps')).to_be_hidden()

    def test_pause_sheet_separates_turn_off_hint(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [ui.node(1, name='Alpha', country='NL', country_checked=True, last=ui.passed(42))]
        self.stub.connected()
        self.stub.state['session'].update(way='public', address_hidden=True, device=False, sites='connection', system_proxy=True, system_proxy_wanted=True)
        self.show('?ob=pause', lang='ru')
        expect(self.page.locator('#ob-pause-later')).to_be_visible()
        expect(self.page.locator('#ob-pause-off-hint')).to_have_text('Или просто выключить VPN через час:')
        expect(self.page.locator('#ob-pause-off')).to_have_text('Отключить через час')


if __name__ == '__main__':
    unittest.main()
