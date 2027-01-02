"""The first page with the pause, the server from before, the silent server of a game and the offer of an icon."""
from __future__ import annotations

import os
from pathlib import Path
import re
import tempfile
import time
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed


SOURCE = (web_support.ROOT / 'frontend' / 'app' / 'desk-controls.js').read_text(encoding='utf-8')


class Source(unittest.TestCase):
    def test_no_html_sinks_and_every_part_has_its_place(self):
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write'):
            self.assertNotIn(sink, SOURCE)
        page = (web_support.ROOT / 'proxy_workbench' / 'ui' / 'index.html').read_text(encoding='utf-8')
        script = (web_support.ROOT / 'proxy_workbench' / 'ui' / 'unblock.js').read_text(encoding='utf-8')
        app = (web_support.ROOT / 'proxy_workbench' / 'ui' / 'app.js').read_text(encoding='utf-8')
        cards = re.findall(r"'(create\w+)'", re.search(r'cards\.push\(desk, (.*?)\)\.filter', script, re.S)[1])
        self.assertEqual(cards, ['createStayAllowed', 'createSiteDoctor', 'createHealthPage', 'createPurposePage', 'createHomeGateway', 'createOpenKit',
                                 'createUsual', 'createSessionEnd'])
        for name in (*cards, 'createDeskControls'):
            self.assertIn(f'\nfunction {name}(kit)', app, 'the page leaves out a card that it does not find')
        for part, slot in (('stay-allowed', 'stay-allowed'), ('site-doctor', 'sites'), ('health', 'health'), ('purpose', 'purpose'),
                           ('home-gateway', 'home-gateway'), ('open-kit', 'open-kit'), ('desk-controls', 'desk')):
            self.assertEqual(page.count(f'data-ob-part="{part}"'), 1, part)
            self.assertEqual(page.count(f'id="ob-slot-{slot}"'), 1, slot)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DeskControls(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub, self.external = Stub(), []
        self.tray = dict(ok=True, supported=True, enabled=False, override=False, status='off', autostart=True, watch=False,
                         login_supported=True, gateway=False)
        self.tray_calls, self.tray_after = [], ['starting', 'running']
        self.addCleanup(self.assertEqual, self.external, [])
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        self.connected()
        playwright = self.enterContext(sync_playwright())
        self.browser = playwright.chromium.launch(headless=True, args=['--disable-gpu', '--disable-background-networking', '--disable-sync'])
        self.addCleanup(self.browser.close)
        self.page = self.new_page()

    def new_page(self, width=1440, height=900, locale='en-US'):
        page = self.browser.new_page(locale=locale, service_workers='block', viewport=dict(width=width, height=height))
        page.set_default_timeout(8000)
        page.route('**/*', self.route)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(page.close)
        return page

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            self.external.append(request.url)
            return route.abort()
        if request.url == self.url + 'api/unblock':
            return route.fulfill(json=self.stub.handle(request.post_data_json))
        if request.url == self.url + 'api/tray-settings':
            return route.fulfill(json=self.settings(request.post_data_json))
        return route.continue_()

    def settings(self, body):
        self.tray_calls.append(body)
        if body['action'] == 'save':
            self.tray['enabled'] = body['enabled']
        if self.tray['enabled'] and self.tray_after:
            self.tray['status'] = self.tray_after.pop(0)
        return dict(self.tray)

    def connected(self, **session):
        self.stub.state.update(
            auto=dict(asked=True, running=False, steps=[], code=None), capabilities=dict(device=True), truth=dict(sealed=False),
            nodes=[node(1, name='One', country='DE', country_checked=True, last=passed(40)),
                   node(2, name='Two', country='NL', country_checked=True, last=passed(60))],
            options=dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True, allow_public=True,
                         hide_address=False, device=False, shield='one', country=''),
            pause=dict(kind=None, until=None, can=True, asks=False), previous=None, recent=[], game=dict(silent=None))
        self.stub.state['session'] = {**dict(
            running=True, phase='connected', way='key', mode='all', strategy='auto', sites='connection', device=False, system_proxy=True,
            address_hidden=True, since=int(time.time()) - 120, port=17890, up=1, down=2, selected=None,
            current=dict(id='n1', name='One', latency_ms=40, source='personal', tool=None)), **session}

    def rest(self, minutes=15):
        self.stub.state['pause'] = dict(kind='pause', until=int(time.time()) + minutes * 60, can=True, asks=False)
        self.stub.state['session'].update(phase='paused', sites='direct', way=None, address_hidden=None)

    def open(self, place='', page=None):
        (page or self.page).goto(self.url + place + '#unblock')
        (page or self.page).locator('#ob-connect').wait_for()

    def sent(self, action):
        return [{key: value for key, value in call.items() if key != 'action'} for call in self.stub.calls if call['action'] == action]

    def test_a_pause_shows_its_end_and_the_large_button_ends_it(self):
        from playwright.sync_api import expect
        self.stub.replies['pause.start'] = lambda body: (self.rest(body['minutes']), dict(ok=True))[1]
        self.stub.replies['pause.resume'] = lambda body: (self.connected(), dict(ok=True))[1]
        for width, height in ((1440, 900), (390, 844)):
            with self.subTest(width=width):
                self.connected()
                page = self.new_page(width, height)
                self.open(page=page)
                page.locator('#ob-pause-open').click()
                expect(page.locator('#ob-panel-title')).to_have_text('Pause')
                expect(page.locator('#ob-pause')).to_contain_text('see your own address')
                page.locator('#ob-pause-times [data-minutes="15"]').click()
                expect(page.locator('#ob-panel')).to_be_hidden()
                until = page.evaluate("stamp => new Date(stamp * 1000).toLocaleTimeString('en', {hour: '2-digit', minute: '2-digit'})", self.stub.state['pause']['until'])
                expect(page.locator('#ob-headline')).to_have_text('Paused until ' + until)
                expect(page.locator('#ob-note')).to_contain_text('see your address')
                expect(page.locator('#ob-connect-word')).to_have_text('Turn on now')
                self.assertEqual(page.locator('#ob-connect').get_attribute('aria-label'), 'Turn on now')
                expect(page.locator('#ob-shield')).to_be_hidden()
                expect(page.locator('#ob-open-anyway')).to_have_text('Disconnect')
                self.assertFalse(page.evaluate('document.documentElement.scrollWidth > innerWidth'))
                page.locator('#ob-connect').click()
                expect(page.locator('#ob-headline')).to_have_text('You are connected')
                expect(page.locator('#ob-connect-word')).to_have_text('Disconnect')
        self.assertEqual(self.sent('pause.start'), [dict(minutes=15)] * 2)
        self.assertEqual(len(self.sent('pause.resume')), 2)
        self.assertEqual(self.sent('stop'), [])

    def test_disconnect_during_a_pause(self):
        from playwright.sync_api import expect
        self.rest()
        self.open()
        self.page.locator('#ob-open-anyway').click()
        expect(self.page.locator('#ob-connect-word')).to_have_text('Connect')
        self.assertEqual(self.sent('stop'), [{}])

    def test_protection_asks_first_and_no_changes_nothing(self):
        from playwright.sync_api import expect
        self.stub.state['pause']['asks'] = True
        self.stub.replies['pause.start'] = lambda body: (self.rest(body['minutes']), dict(ok=True))[1] if body.get('agree') else dict(
            ok=False, code='shows_address')
        self.open('?ob=pause')
        self.page.locator('#ob-pause-times [data-minutes="5"]').click()
        expect(self.page.locator('#ob-pause-ask')).to_contain_text('sites will see the address of this computer')
        expect(self.page.locator('#ob-pause-no')).to_be_focused()
        self.page.locator('#ob-pause-no').click()
        expect(self.page.locator('#ob-pause-ask')).to_be_hidden()
        expect(self.page.locator('#ob-pause-times [data-minutes="5"]')).to_be_focused()
        self.assertEqual(self.sent('pause.start'), [])
        self.page.locator('#ob-pause-times [data-minutes="60"]').click()
        self.page.locator('#ob-pause-yes').click()
        expect(self.page.locator('#ob-headline')).to_contain_text('Paused until')
        self.assertEqual(self.sent('pause.start'), [dict(minutes=60, agree=True)])

    def test_a_reason_instead_of_buttons_that_do_nothing(self):
        from playwright.sync_api import expect
        why, times = self.page.locator('#ob-pause-why'), self.page.locator('#ob-pause-times')
        self.connected(phase='stopped', running=False, current=None, way=None)
        self.stub.state['pause'].update(can=False, shared=False)
        self.open('?ob=pause')                  # The tools lead here too.
        expect(why).to_have_text('Connect first.')
        expect(times).to_be_hidden()
        expect(self.page.locator('#ob-pause-off')).to_be_hidden()
        self.connected()
        self.stub.state['pause'].update(can=False, shared=True)
        self.page.reload()                      # Without a connection the page asks seldom.
        expect(why).to_contain_text('Other devices are online through this connection')
        expect(times).to_be_hidden()
        self.stub.state['pause'].update(can=True, shared=False)
        expect(times).to_be_visible()
        expect(why).to_be_hidden()
        self.stub.state['tools']['wifi'] = dict(running=True)
        expect(why).to_contain_text('do without it during the pause')
        expect(times).to_be_visible()

    def test_the_menu_next_to_the_clock_leads_to_the_question(self):
        from playwright.sync_api import expect
        self.stub.state['pause']['asks'] = True
        self.open('?ob=pause-60')
        expect(self.page.locator('#ob-pause-ask')).to_be_visible()
        self.assertEqual(self.sent('pause.start'), [], 'an address in a link starts nothing by itself')
        self.page.locator('#ob-pause-yes').click()
        expect(self.page.locator('#ob-panel')).to_be_hidden()
        self.assertEqual(self.sent('pause.start'), [dict(minutes=60, agree=True)])

    def test_a_link_alone_never_opens_the_address(self):
        """A page of a stranger can open this address in the browser. Without a press nothing may happen."""
        from playwright.sync_api import expect
        self.open('?ob=pause-60')
        expect(self.page.locator('#ob-pause-times')).to_be_visible()
        self.page.wait_for_timeout(500)
        self.assertEqual(self.sent('pause.start'), [])

    def test_off_in_an_hour_and_back(self):
        from playwright.sync_api import expect
        later = dict(kind='off', until=int(time.time()) + 3600, can=True, asks=False)
        self.stub.replies['pause.later'] = lambda body: (self.stub.state.update(pause=later), dict(ok=True))[1]
        self.stub.replies['pause.cancel'] = lambda body: (self.stub.state.update(pause=dict(later, kind=None, until=None)), dict(ok=True))[1]
        self.open('?ob=pause')
        self.page.locator('#ob-pause-off').click()
        expect(self.page.locator('#ob-pause-off')).to_have_text('Cancel auto turn off')
        expect(self.page.locator('#ob-pause-off-at')).to_contain_text('Turns off at')
        self.page.locator('#ob-close').click()
        expect(self.page.locator('#ob-pause-soon')).to_contain_text('Turns off at')
        expect(self.page.locator('#ob-headline')).to_have_text('You are connected')
        self.page.locator('#ob-pause-open').click()
        self.page.locator('#ob-pause-off').click()
        expect(self.page.locator('#ob-pause-off')).to_have_text('Turn off in an hour')

    def test_the_server_from_before(self):
        from playwright.sync_api import expect
        self.open()
        expect(self.page.locator('#ob-pause-open')).to_be_visible()
        expect(self.page.locator('#ob-previous')).to_be_hidden()
        self.stub.state['previous'] = dict(id='n2', own=False, name=None, country='NL', left=100)
        expect(self.page.locator('#ob-previous')).to_contain_text('Return to the previous server')
        expect(self.page.locator('#ob-previous')).to_contain_text('Netherlands')
        self.stub.replies['countries.back'] = lambda body: (self.stub.state.update(previous=None), dict(ok=False, code='node_unavailable'))[1]
        self.page.locator('#ob-previous').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('The connection stays as it was')
        expect(self.page.locator('#ob-previous')).to_be_hidden()
        self.stub.state['previous'] = dict(id='n2', own=True, name='Two', country='NL', left=100)
        expect(self.page.locator('#ob-previous-name')).to_contain_text('Two')
        self.stub.replies['countries.back'] = lambda body: (self.stub.state.update(previous=None), dict(ok=True, id='n2', latency_ms=5))[1]
        self.page.locator('#ob-previous').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('You are back on the previous server')

    def test_a_silent_server_of_a_game_gives_its_reason_and_three_ways(self):
        from playwright.sync_api import expect
        for width, height in ((1440, 900), (390, 844)):
            with self.subTest(width=width):
                self.connected(phase='blocked', sites='closed', current=None, way=None, address_hidden=None)
                silent = dict(id='n1', name='One', at=1, waiting=False)
                self.stub.state['game'], self.stub.state['pause']['can'] = dict(silent=silent), False
                page = self.new_page(width, height)
                self.open(page=page)
                expect(page.locator('#ob-silent')).to_contain_text('One')
                expect(page.locator('#ob-silent')).to_contain_text('Protection is still on')
                expect(page.locator('#ob-silent button:visible')).to_have_count(3)
                expect(page.locator('#ob-headline')).to_have_text('The internet is closed')
                for other in ('#ob-again', '#ob-helps', '#ob-open-anyway', '#ob-pause-open'):
                    expect(page.locator(other)).to_be_hidden()
                self.stub.replies['game.answer'] = lambda body, silent=silent: (silent.update(waiting=body['choice'] == 'wait'), dict(ok=True))[1]
                page.locator('#ob-silent-wait').click()
                expect(page.locator('#ob-silent')).to_contain_text('Waiting for')
                expect(page.locator('#ob-silent button:visible')).to_have_count(2)
                self.stub.replies['game.answer'] = lambda body: (self.connected(), dict(ok=True))[1]
                page.locator('#ob-silent-switch').click()
                expect(page.locator('#ob-silent')).to_be_hidden()
                expect(page.locator('#ob-headline')).to_have_text('You are connected')
        self.assertEqual([call['choice'] for call in self.sent('game.answer')], ['wait', 'switch'] * 2)

    def test_a_server_that_goes_silent_during_a_pause_is_told_afterwards(self):
        from playwright.sync_api import expect
        self.stub.state['game'] = dict(silent=dict(id='n1', name='One', at=1, waiting=False))
        self.rest()
        self.open()
        expect(self.page.locator('#ob-headline')).to_contain_text('Paused until')
        expect(self.page.locator('#ob-silent')).to_be_hidden()          # It says that the protection is still on.
        expect(self.page.locator('#ob-open-anyway')).to_have_text('Disconnect')
        self.stub.state['pause'].update(kind=None, until=None, can=False)
        self.stub.state['session'].update(phase='blocked', sites='closed')
        expect(self.page.locator('#ob-silent')).to_contain_text('Protection is still on')

    def test_the_icon_is_offered_once_and_appears_only_after_a_press(self):
        from playwright.sync_api import expect
        self.open()
        offer = self.page.locator('#ob-tray-offer')
        expect(offer).to_contain_text('An icon next to the clock shows whether the VPN is on')
        self.page.wait_for_timeout(600)
        self.assertEqual([call['action'] for call in self.tray_calls], ['status'], 'nothing is switched on in silence')
        self.page.locator('#ob-tray-offer-yes').click()
        expect(offer).to_contain_text('The icon is next to the clock')
        self.assertEqual(self.tray_calls[1], dict(action='save', enabled=True, autostart=True, gateway=False, confirmed=True),
                         'the start with the computer stays as it was')
        expect(self.page.locator('#ob-tray-offer-yes')).to_be_hidden()
        self.page.reload()
        self.page.locator('#ob-pause-open').wait_for()
        self.page.wait_for_timeout(400)
        expect(offer).to_be_hidden()

    def test_who_has_closed_the_offer_is_not_asked_again(self):
        from playwright.sync_api import expect
        self.open()
        self.page.locator('#ob-tray-offer-close').click()
        expect(self.page.locator('#ob-tray-offer')).to_be_hidden()
        self.page.reload()
        self.page.locator('#ob-pause-open').wait_for()
        self.page.wait_for_timeout(400)
        expect(self.page.locator('#ob-tray-offer')).to_be_hidden()
        self.assertNotIn('save', [call['action'] for call in self.tray_calls])

    def test_a_panel_that_refuses_the_icon_is_named(self):
        from playwright.sync_api import expect
        self.tray_after = ['starting', 'backend']
        self.open()
        self.page.locator('#ob-tray-offer-yes').click()
        expect(self.page.locator('#ob-tray-offer')).to_contain_text('The icon did not appear')
        expect(self.page.locator('#ob-tray-offer')).to_contain_text('AppIndicator')

    def test_no_offer_without_a_connection_on_a_mac_or_when_the_icon_is_there(self):
        from playwright.sync_api import expect
        for change, session in ((dict(supported=False), {}), (dict(enabled=True, status='running'), {}),
                                ({}, dict(phase='stopped', running=False, current=None))):
            with self.subTest(change=change, session=session):
                self.tray = {**dict(ok=True, supported=True, enabled=False, status='off', autostart=False, gateway=False), **change}
                self.tray_after = []
                self.connected(**session)
                page = self.new_page()
                self.open(page=page)
                page.wait_for_timeout(700)
                expect(page.locator('#ob-tray-offer')).to_be_hidden()

    def test_the_last_countries_lead_the_list_and_can_be_erased(self):
        from playwright.sync_api import expect
        self.stub.state['recent'] = ['SE', 'NL']
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='NL', count=3, own=0, working=2, latency_ms=50)], usual=['SE', 'FR'],
                                              chosen='', read_at=None, unnamed=0, due=False, read_asks=False, order='speed', banned=0, reading=False)
        self.stub.replies['countries.forget'] = lambda body: (self.stub.state.update(recent=[]), dict(ok=True))[1]
        self.open('?ob=countries')
        expect(self.page.locator('#ob-country-lists')).to_contain_text('Last countries')
        self.page.get_by_text('Clear the last countries').click()
        expect(self.page.locator('#ob-country-lists')).not_to_contain_text('Last countries')
        self.assertEqual(self.sent('countries.forget'), [{}])


if __name__ == '__main__':
    unittest.main()
