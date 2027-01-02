# SPDX-License-Identifier: GPL-3.0-only
"""What a person meets where the parts of different authors stand on one page."""
import os
from pathlib import Path
import re
from runpy import run_path
import unittest

from tests.unblock.servers import test_unblock_ui as ui

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'proxy_workbench' / 'ui'


class Together(unittest.TestCase):
    def test_the_layers_of_the_style_keep_their_order(self):
        """An important rule wins in the layer that is named first, so one early `@layer tools` turned the repairs of every page off."""
        style = re.sub(r'/\*.*?\*/', '', (UI / 'style.css').read_text('utf-8'), flags=re.S)
        order = []
        for names in re.findall(r'@layer\s+([\w\s,-]+?)\s*[{;]', style):
            order += [name for name in re.split(r'\s*,\s*', names) if name not in order]
        self.assertEqual(order, ['morning', 'night', 'shell-motion', 'workspace-shell', 'tools'])

    def test_the_ending_of_a_file_keeps_its_dot_in_front(self):
        """Without a mark the dot belongs to the line from right to left, and the screen shows `conf.`"""
        read = run_path(str(ROOT / 'packaging/locale_coverage.py'))['read_pack']
        for code in ('ar', 'fa', 'ur'):
            pack = read(UI / 'i18n' / f'{code}.js', code)
            pack = pack if isinstance(pack, dict) else pack[0]
            # `choose` became "Choose a VPN file" when OpenVPN support was added.
            for key in ('link', 'hint', 'drop', 'err.ext', 'err.manyFiles'):
                with self.subTest(code=code, key=key):
                    self.assertRegex(pack['workspace.unblock.wgConf.' + key], '\u200e\\.conf')
            for key in ('link', 'hint', 'drop', 'err.ext'):
                with self.subTest(code=code, key=key, ext='.ovpn'):
                    self.assertRegex(pack['workspace.unblock.wgConf.' + key], '\u200e\\.ovpn')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Screens(unittest.TestCase):
    route, until, last = ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def setUp(self):
        ui.Desktop.setUp(self)
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False)
        self.stub.state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False)
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.state['game'] = dict(enabled=False, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
                                       minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False), invite=dict(running=False, peers=[]))

    def show(self, name, lang='en'):
        self.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}'); localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
        self.page.goto(self.url + (f'?ob={name}#unblock' if name else '#unblock'))
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")

    def test_a_silent_server_in_a_game_does_not_cover_the_list_of_countries(self):
        """The part for games opened itself at every answer of the service, above the sheet that the person had opened."""
        from playwright.sync_api import expect
        self.stub.state['game'].update(enabled=True, active=True, silent=dict(name='Oslo', waiting=False))
        self.stub.replies['countries'] = dict(ok=True, order='speed', reading=False, due=False, read_at=1790000000, read_asks=False, unnamed=0, banned=0, usual=[],
                                              countries=[dict(country='NL', count=12, working=3, own=0, latency_ms=90)])
        self.show('countries')
        expect(self.page.locator('#ob-countries')).to_be_visible()
        self.page.wait_for_timeout(300)
        expect(self.page.locator('#ob-game')).to_be_hidden()
        self.show('game')
        expect(self.page.locator('#ob-game-silent-text')).to_contain_text('Oslo')

    def test_right_to_left_time_lists_and_addresses_are_read_as_they_are(self):
        self.stub.state['nodes'] = [ui.node(1, last=ui.passed(20))]
        self.stub.connected()
        self.show('tripkit', 'ar')
        css = 'id => { const css = getComputedStyle(document.querySelector(id)); return [css.direction, css.backgroundPositionX]; }'
        self.assertEqual(self.page.evaluate(css, '#ob-timer')[0], 'ltr')               # 05:01, not 10:50
        self.assertEqual(self.page.evaluate(css, '#ob-tripkit-country')[1], '13px')     # The arrow stood on the words.
        self.page.goto(self.url + '#results')
        self.assertEqual(self.page.evaluate(css, '#result-protocol')[1], '13px')
        self.page.goto(self.url + '#help')
        self.page.locator('#self-fallback-box > summary').click()
        self.assertEqual(self.page.evaluate(css, '#self-fallback-mirror')[0], 'ltr')    # https://…, not …//:https

    def test_open_access_to_the_home_computer_is_told_once(self):
        from playwright.sync_api import expect
        access = self.stub.state['tools']['homepc'] = dict(
            enabled=True, running=True, stopped_by_protection=False, host_tunnel_ip='10.66.0.1', listen_port=51820, protection_conflicts=[],
            counts=dict(pending=0, active=1, revoked=0, expired=0, connected=1),
            peers=[dict(peer_id='pr_0123456789abcdef', label='Trip Laptop', preset='single', ports=[dict(protocol='tcp', port=22)], full_tunnel=False,
                        state='active', peer_ip='10.66.0.2', created_at=1800000000, invite_expires_at=1800000900, expires_at=1800086400,
                        claimed_at=1800000100, ended_at=None, nat=dict(mode='relay_needed'), connected=True, live_connections=1, last_seen=None)])
        self.stub.replies['homepc.status'] = dict(ok=True, **access)
        self.show('homepc')
        expect(self.page.locator('#ob-homepc-list')).to_contain_text('Trip Laptop')
        expect(self.page.locator('#ob-homepc-status')).to_contain_text('connected now: 1')
        expect(self.page.locator('#ob-homepc-summary')).to_be_hidden()

    def test_the_travel_kit_names_the_country(self):
        from playwright.sync_api import expect
        self.stub.replies['tripkit.plan'] = lambda data: dict(ok=True, country='DE', format='zip', language='en', include_iphone=True, total_bytes=10, download_bytes=0,
                                                              exact=True, verification='sha256', items=[])
        self.stub.replies['tripkit.build'] = dict(ok=True, path='/data/trip.zip', format='zip', country='DE', size=10, servers=4, country_servers=2, memo='', password='', verified=True)
        self.show('tripkit')
        self.page.locator('#ob-tripkit-country').select_option('DE')
        self.page.locator('#ob-tripkit-preview').click()
        self.page.locator('#ob-tripkit-build').click()
        expect(self.page.locator('#ob-tripkit-result')).to_contain_text('2 for Germany')

    def test_the_search_shows_one_place_once(self):
        self.show('', 'ru')
        self.page.keyboard.press('Control+k')
        self.page.locator('#tool-finder-query').fill('набор перед поездкой')
        self.assertEqual(self.page.locator('#tool-finder-results button > span:first-child').all_inner_texts(), ['Набор перед поездкой'])

    def test_the_chosen_country_is_readable_above_the_list(self):
        """In a window of 1280 the field for one more country left no room for the country that was chosen."""
        self.show('', 'ru')
        self.page.evaluate("openProxiesForCountry('DE')")
        self.until("document.querySelector('#result-country-chips .country-chip') !== null")
        room, chip = self.page.evaluate("['#result-country-chips', '#result-country-chips .country-chip'].map(id => document.querySelector(id).getBoundingClientRect().width)")
        self.assertGreaterEqual(room, chip)


if __name__ == '__main__':
    unittest.main()
