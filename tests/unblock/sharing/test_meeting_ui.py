"""The way without an open port in Chrome, against a stub. No router, no meeting point and no core."""
from __future__ import annotations

import os
from pathlib import Path
import unittest

from proxy_workbench.unblock.sharing import share
from tests.unblock.servers import test_unblock_ui as base


SHOTS = os.environ.get('PROXY_WORKBENCH_MEETING_SHOTS')
NETWORK = dict(ok=True, state='no', why='shared', router=True, opens=False, ipv6=False, address='9.9.9.7', computer='192.168.7.5', port=8443)
LINK = 'hysteria2+realm://public@realm.hy2.io/h0123456789abcdef0123456789abcdef?auth=x#Home'
POINT = dict(host='realm.hy2.io', own=False, silent=False)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class MeetingTests(unittest.TestCase):
    setUp, route, until, last, home, open = (getattr(base.Desktop, name) for name in ('setUp', 'route', 'until', 'last', 'home', 'open'))

    def shot(self, name):
        if SHOTS:
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=str(Path(SHOTS) / f'{name}.png'))

    def fits(self):
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

    def section(self, name):
        """The way a person goes: the list of all ways, and in it the button."""
        if not self.page.locator('#ob-ways').is_visible():
            self.page.locator('#ob-home-ways').click()
        row = self.page.locator(f'#ob-ways [data-ob-open={name}]').first
        if not row.is_visible():
            self.page.locator('#ob-experts > summary').click()
        row.click()
        return self.page.locator('#ob-' + name)

    def begin(self, language, size):
        self.context.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{language}')")
        self.page.set_viewport_size(dict(zip(('width', 'height'), size)))
        self.home()

    def way_home(self, language='en', size=(1280, 900)):
        from playwright.sync_api import expect
        tools = self.stub.state['tools']
        tools['homeexit'] = dict(running=False, waiting=False)
        phone = dict(id='g1', name='Phone', online=False, used=0, seen=None, away=False, outdated=False)

        def start(body):
            self.assertTrue(body['agree'])
            tools['homeexit'] = dict(running=True, waiting=False, phase='running', online=0, vpn=False, only_ipv6=False, by_hand=False,
                                     autostart=False, used=0, away=False, devices=[phone], meeting=POINT, asks=False, hidden=True)
            return dict(ok=True, code=dict(device='g1', name='Phone', link=LINK, invite=LINK, qr_svg=share.qr_svg(LINK)))
        self.stub.replies.update({
            'homeexit.saved': dict(ok=True, devices=[], forwarded=False, autostart=False, host=None, meeting=dict(on=False, own=''), asks=False),
            'homeexit.check': NETWORK, 'homeexit.meeting': dict(ok=True, state='meeting_random', host='realm.hy2.io', own=False, only_ipv6=False),
            'homeexit.preview': dict(ok=True, confirm='token', router=[], computer=['50000/udp'], devices=['Phone'], meeting='realm.hy2.io', open=True),
            'homeexit.start': start, 'homeexit.answer': dict(ok=True)})
        self.begin(language, size)
        area = self.section('homeexit')
        box = area.locator('#ob-homeexit-meeting')
        expect(box).to_be_hidden()
        area.locator('#ob-homeexit-check').click()
        expect(box).to_be_visible()
        expect(box).to_contain_text('realm.hy2.io')
        expect(area.locator('#ob-homeexit-form')).to_be_hidden()
        self.assertNotIn('homeexit.meeting', self.stub.actions())
        self.fits()
        self.shot(f'{language}-{size[0]}-1-offer')
        check, said = box.locator('button'), box.locator('[role=status]')
        check.click()
        expect(said).to_be_visible()
        expect(area.locator('#ob-homeexit-form')).to_be_hidden()
        self.stub.replies['homeexit.meeting'] = dict(ok=True, state='ready', host='realm.hy2.io', own=False, only_ipv6=False)
        box.locator('summary').click()
        box.locator('input[type=text]').fill('meet.example.org')
        expect(said).to_be_hidden()                 # Another meeting point is another question.
        box.locator('input[type=password]').fill('key')
        check.click()
        expect(area.locator('#ob-homeexit-form')).to_be_visible()
        self.assertEqual(self.last('homeexit.meeting')['address'], 'meet.example.org')
        expect(area.locator('#ob-homeexit-host-box')).to_be_hidden()
        area.locator('#ob-homeexit-name').fill('Phone')
        self.shot(f'{language}-{size[0]}-2-ready')
        area.locator('#ob-homeexit-form [type=submit]').click()
        question = area.locator('#ob-homeexit-open')
        expect(question).to_be_visible()
        self.assertEqual(question.locator('li').count(), 3)
        expect(area.locator('#ob-homeexit-leave')).to_be_in_viewport()      # The answer is not below the edge of the page.
        self.fits()
        self.shot(f'{language}-{size[0]}-3-question')
        area.locator('#ob-homeexit-leave').click()
        expect(question).to_be_hidden()
        self.assertNotIn('homeexit.start', self.stub.actions())
        area.locator('#ob-homeexit-form [type=submit]').click()
        area.locator('#ob-homeexit-start').click()
        expect(area.locator('#ob-homeexit-code img')).to_be_visible()
        expect(area.locator('#ob-homeexit-notes')).to_contain_text('realm.hy2.io')
        self.fits()
        self.shot(f'{language}-{size[0]}-4-on')
        # The protection came later: the window asks, and the answer is a button.
        tools['homeexit'].update(asks=True)
        ask = area.locator('#ob-homeexit-question')
        expect(ask).to_be_visible(timeout=15_000)
        self.shot(f'{language}-{size[0]}-5-later')
        ask.locator('button').first.click()
        self.assertEqual(self.last('homeexit.answer')['open'], True)

    def test_the_way_home_without_a_port(self):
        self.way_home()

    def test_the_way_home_in_russian_on_a_narrow_page(self):
        self.way_home('ru', (375, 812))

    def test_a_search_that_found_nothing_does_not_speak_about_guests(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'].append(base.node(1))
        self.stub.connected()
        self.stub.state['options'].update(hide_address=True)
        self.home()
        self.until("document.querySelector('#ob-hero').dataset.phase === 'connected'")
        self.stub.state['session'].update(running=False, phase='stopped', current=None, port=None)
        self.stub.state['events'] += [dict(at=1790000400, code='nothing_worked', name=None), dict(at=1790000401, code='address_open', name=None)]
        said = self.page.locator('#ob-main-message')
        expect(said).to_be_visible(timeout=15_000)
        self.assertNotIn('guests', said.inner_text())

    def test_sharing_and_a_home_that_does_not_answer(self):
        from playwright.sync_api import expect
        way = dict(ok=True, on=False, own='', next=None, open=False)

        def look(body):
            way['next'] = dict(host='realm.hy2.io', own=False)
            return dict(ok=True, state='ready', host='realm.hy2.io', own=False, only_ipv6=False)

        def back(body):
            way['next'] = None
            return dict(ok=True)
        self.stub.state['nodes'].append(base.node(1, id='a' * 16, name='Home', kind='hysteria2', server='realm.hy2.io'))
        self.stub.replies.update({
            'sharing.preview': dict(ok=False, code='carrier_nat'), 'sharing.way': lambda body: dict(way), 'sharing.meeting': look,
            'sharing.router': back, 'family.homes': dict(ok=True, homes=['a' * 16]),
            'family.why': dict(ok=True, state='home_away', host='realm.hy2.io')})
        self.begin('en', (1280, 900))
        area = self.section('help')
        area.locator('#ob-help-preview').click()
        # The refusal of the router leads to the other way.
        area.locator('#ob-help-message button', has_text='meeting point').click()
        box = area.locator('#ob-help-meeting-box')
        expect(box).to_be_visible()
        box.locator('button').click()
        expect(area.locator('#ob-help-meeting-next')).to_contain_text('realm.hy2.io')
        self.fits()
        self.shot('en-1280-6-sharing')
        # The review names the one who learns both addresses, also when the folded part is closed the next time.
        self.stub.replies['sharing.preview'] = dict(ok=True, confirm='token', ports=['50000/udp'], router=[], computer=['50000/udp'], sees=[], blocked=[],
                                                    meeting='realm.hy2.io', warnings=['you_answer_for_guests', 'guests_see_address'])
        area.locator('#ob-help-preview').click()
        expect(area.locator('#ob-help-ports')).to_contain_text('realm.hy2.io')
        expect(area.locator('#ob-help-ports')).to_contain_text('50000/udp')
        expect(area.locator('#ob-help-warnings')).to_contain_text('Your guests and the sites they open will see it')
        self.shot('en-1280-8-review')
        area.locator('#ob-help-meeting-back').click()
        expect(area.locator('#ob-help-meeting-back')).to_be_hidden()
        self.page.keyboard.press('Escape')
        family = self.section('family')
        homes = family.locator('#ob-family-homes')
        expect(homes).to_be_visible()
        homes.locator('summary').click()
        homes.locator('button').click()
        expect(homes.locator('#ob-family-because')).to_contain_text('The home is not at the meeting point')
        self.assertEqual(self.last('family.why')['id'], 'a' * 16)
        self.fits()
        self.shot('en-1280-7-why')


if __name__ == '__main__':
    unittest.main()
