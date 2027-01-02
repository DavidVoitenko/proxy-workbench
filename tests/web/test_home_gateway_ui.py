"""The card "Any TV or console through this computer" in a real Chrome. `PW_PICTURES` saves its states."""
from __future__ import annotations

import os
import unittest

from tests.web import test_unblock_truth_ui as truth

SERVER = dict(id='a' * 16, name='HomeBox')
IDLE = dict(ok=True, on=False, mode=None, open=False, reason='', devices=[], server=None, everything=True, web=True,
            captured=True, protected=False, strangers=False, servers=[SERVER], saved={})
TV = dict(address='192.168.1.60', mask='255.255.255.0', gateway='192.168.1.10', dns='1.1.1.1', seen=None)
RUNS = dict(IDLE, on=True, mode='everything', open=True, devices=[TV])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class HomeGatewayPage(unittest.TestCase):
    shown = None
    route, last, setUp = truth.TruthPage.route, truth.TruthPage.last, truth.TruthPage.setUp
    until, sent, text = truth.TruthPage.until, truth.TruthPage.sent, truth.TruthPage.text

    def open(self, status, name='home', lang='en', width=1440):
        self.status = dict(status)
        self.stub.replies['home_gateway.status'] = lambda body: dict(self.status)
        self.live()
        truth.TruthPage.show(self, name, lang=lang, width=width)
        if self.page.locator('#ob-tv-gateway-step').is_hidden():
            self.page.evaluate("document.querySelector('[data-ob-open=\"phone\"]').click()")
            self.page.locator('#ob-phone-os-tv').click()
            self.page.locator('#ob-tv-gateway').click()
        self.until("document.querySelector('#ob-homegw-form').hidden !== document.querySelector('#ob-homegw-on').hidden"
                   " || !document.querySelector('#ob-homegw-linux').hidden")

    def live(self):
        if self.status['on']:
            self.stub.state['tools']['home_gateway'] = dict(
                {key: value for key, value in self.status.items() if key != 'ok'}, running=True)
        else:
            self.stub.state['tools'].pop('home_gateway', None)

    def job(self, action, result, **status):
        def done():
            self.status.update(status)
            self.live()
        self.stub.replies[action] = lambda body: self.stub.job(action, done, result)

    def press(self, name):
        self.page.locator('#ob-homegw-' + name).click()
        self.page.wait_for_timeout(200)

    def settled(self, action, times=1):
        fields = self.sent(action, times)
        self.until("!document.querySelector('#ob-homegw-find').disabled")
        self.page.wait_for_timeout(200)
        return fields

    def test_nothing_is_searched_or_started_by_opening(self):
        self.open(IDLE)
        self.page.wait_for_timeout(2500)
        self.assertEqual([name for name in self.stub.actions() if name.startswith('home_gateway.') and name != 'home_gateway.status'], [])
        self.assertIsNone(self.text('homegw-issues'))
        self.assertIsNone(self.text('homegw-numbers'))

    def test_find_choose_and_type_four_numbers(self):
        self.open(IDLE)
        self.press('start')
        self.until("document.querySelector('#ob-homegw-message').textContent")
        self.assertNotIn('home_gateway.start', self.stub.actions())
        self.job('home_gateway.discover', dict(devices=[dict(address='192.168.1.60', kind='screen', label=''),
                                                        dict(address='192.168.1.70', kind='device', label='')], issues=[]))
        self.press('find')
        self.settled('home_gateway.discover')
        self.assertIn('192.168.1.60 · TV or console', self.text('homegw-found'))
        self.page.locator('#ob-homegw-found input').first.check()
        self.job('home_gateway.start', dict(started=True, issues=[]), **{key: RUNS[key] for key in ('on', 'mode', 'open', 'devices')})
        self.press('start')
        self.assertEqual(self.settled('home_gateway.start'), dict(
            action='home_gateway.start', devices=['192.168.1.60'], mode='everything', ipv6_off=False, accept_strangers=False))
        self.assertEqual([self.text('homegw-n-' + name) for name in ('address', 'mask', 'gateway', 'dns')],
                         ['192.168.1.60', '255.255.255.0', '192.168.1.10', '1.1.1.1'])
        size = "parseFloat(getComputedStyle(document.querySelector('#ob-homegw-n-mask')).fontSize)"
        self.assertGreaterEqual(self.page.evaluate(size), 26)       # Read on a sofa, typed with a gamepad.
        self.assertIn('Waiting for the device', self.text('homegw-state'))
        self.assertIsNone(self.text('homegw-form'))
        # The same picture a moment later: the device is there, then the VPN is gone.
        self.status['devices'] = [dict(TV, seen=7)]
        self.live()
        self.until("document.querySelector('#ob-homegw-state').textContent.includes('7 s ago')")
        # Whoever comes back to the page finds it at the top and gets to the same place with one press.
        self.assertIsNone(self.text('homegw-now'))
        self.page.locator('#ob-phone-os-android').click()
        self.until("!document.querySelector('#ob-homegw-now').hidden")
        self.assertIn('7 s ago', self.text('homegw-now'))
        self.page.locator('#ob-homegw-now').click()
        self.assertEqual(self.text('homegw-n-gateway'), '192.168.1.10')
        self.status.update(open=False, reason='vpn_needed')
        self.live()
        self.until("document.querySelector('#ob-homegw-state').textContent.includes('has no internet')")
        self.job('home_gateway.stop', dict(stopped=True), on=False, open=False, reason='', devices=[])
        self.press('stop')
        self.settled('home_gateway.stop')
        self.assertIn('back to automatic', self.text('homegw-after'))
        self.assertIsNotNone(self.text('homegw-form'))

    def test_each_refusal_has_its_words_and_its_way_out(self):
        self.open(dict(IDLE, saved=dict(mode='everything', devices=['192.168.1.60'])))
        for number, (issues, words, box) in enumerate((
                ([dict(code='vpn_needed')], 'First turn on the VPN', 'vpn'),
                ([dict(code='stranger_server')], 'belong to strangers', 'agree-box'),
                ([dict(code='ipv6_enabled'), dict(code='protected')], 'leads past the VPN', 'ipv6-box'),
                ([dict(code='no_server')], 'your own server', 'add'),
                ([dict(code='port_taken', ports=[53, 443])], '53, 443', None),
                ([dict(code='foreign_wifi', reasons=['open_wifi'])], 'This Wi-Fi', None)), 1):
            self.job('home_gateway.start', dict(started=False, issues=issues))
            self.press('start')
            self.settled('home_gateway.start', number)
            self.assertIn(words, self.text('homegw-issues'))
            for name in ('vpn', 'agree-box', 'ipv6-box', 'add'):
                with self.subTest(issues=issues, name=name):
                    self.assertEqual(self.page.locator('#ob-homegw-' + name).is_visible(), name == box)
        self.job('home_gateway.start', dict(started=False, issues=[dict(code='stranger_server')]))
        self.press('start')
        self.settled('home_gateway.start', 7)
        self.page.locator('#ob-homegw-agree').check()
        self.press('start')
        self.assertTrue(self.settled('home_gateway.start', 8)['accept_strangers'])

    def test_pages_only_asks_for_an_own_server_and_says_why_it_ended(self):
        self.open(dict(IDLE, saved=dict(mode='web', devices=['192.168.1.60'], server=SERVER['id'])))
        self.assertTrue(self.page.locator('[name="ob-homegw-mode"][value="web"]').is_checked())
        self.job('home_gateway.start', dict(started=True, issues=[]), on=True, mode='web', open=True,
                 devices=[dict(TV, dns='192.168.1.10')])
        self.press('start')
        self.assertEqual(self.settled('home_gateway.start')['server'], SERVER['id'])
        self.assertEqual(self.text('homegw-n-dns'), '192.168.1.10')
        self.status.update(on=False, open=False, reason='server_gone', devices=[])
        self.live()
        self.until("!document.querySelector('#ob-homegw-form').hidden")
        self.until("document.querySelector('#ob-homegw-issues').textContent.includes('has stopped answering')")
        self.assertIn('back to automatic', self.text('homegw-after'))

    def test_the_page_goes_on_looking_while_only_sites_are_passed_on(self):
        """Nothing else is connected then, and the line "Waiting for the device" stayed for ever."""
        self.status = dict(RUNS, mode='web')
        self.stub.state['session'].update(running=False, phase='stopped')
        self.open(self.status)
        self.stub.state['session'].update(running=False, phase='stopped')
        self.until("document.querySelector('#ob-homegw-state').textContent.includes('Waiting')")
        self.page.wait_for_timeout(3000)
        self.status['devices'] = [dict(TV, seen=3)]
        self.live()
        self.until("document.querySelector('#ob-homegw-state').textContent.includes('3 s ago')")

    def test_what_goes_past_the_vpn_is_told(self):
        self.open(dict(RUNS, devices=[dict(TV, past=True)]))
        self.assertIn('everything goes past the VPN', self.text('homegw-state'))
        self.assertIsNone(self.text('homegw-ipv6-now'))
        self.status['ipv6'] = True
        self.live()
        self.until("!document.querySelector('#ob-homegw-ipv6-now').hidden")
        self.assertIn('IPv6', self.text('homegw-ipv6-now'))
        self.job('home_gateway.stop', dict(stopped=True, passing=True), on=False, open=False, reason='', devices=[])
        self.press('stop')
        self.settled('home_gateway.stop')
        self.assertIn('goes past the VPN now', self.text('homegw-after'))

    def test_a_service_that_does_not_answer_is_not_asked_without_a_pause(self):
        for action, opens in (('home_gateway.status', lambda: self.page.locator('#ob-tv-gateway').click()), ('nearby.status', None)):
            with self.subTest(action):
                self.stub.replies[action] = lambda body: dict(ok=False, code='request_failed')
                self.stub.calls.clear()
                truth.TruthPage.show(self, 'silent', session=dict(device=opens is None, since=7))
                if opens:
                    self.page.evaluate("document.querySelector('[data-ob-open=\"phone\"]').click()")
                    self.page.locator('#ob-phone-os-tv').click()
                    opens()
                self.sent(action)
                self.page.wait_for_timeout(2500)
                if action == 'home_gateway.status':
                    self.assertEqual(self.stub.actions().count(action), 1)
                    self.page.locator('#ob-tv-gateway').click()
                    self.page.wait_for_timeout(400)
                    self.assertEqual(self.stub.actions().count(action), 1)
                else:
                    self.assertLessEqual(self.stub.actions().count(action), 2)
                del self.stub.replies[action]

    def test_guide_link_matches_platform(self):
        self.open(IDLE, lang='en')
        self.assertTrue(self.page.locator('#ob-homegw-guide').get_attribute('href').endswith('/start/tv-through-computer.html'))
        self.open(IDLE, lang='ru')
        self.assertTrue(self.page.locator('#ob-homegw-guide').get_attribute('href').endswith('/start/tv-through-computer.ru.html'))
        self.open(dict(IDLE, everything=False, web=False), lang='en')
        self.assertTrue(self.page.locator('#ob-homegw-guide').get_attribute('href').endswith('/start/home-gateway.html'))

    def test_consents_are_cleared_and_not_sent_silently(self):
        self.open(dict(IDLE, saved=dict(mode='everything', devices=['192.168.1.60'])))
        self.job('home_gateway.start', dict(started=False, issues=[dict(code='stranger_server'), dict(code='ipv6_enabled')]))
        self.press('start')
        self.settled('home_gateway.start', 1)
        self.page.locator('#ob-homegw-agree').check()
        self.page.locator('#ob-homegw-ipv6').check()
        self.job('home_gateway.start', dict(started=True, issues=[]), **{key: RUNS[key] for key in ('on', 'mode', 'open', 'devices')})
        self.press('start')
        first = self.settled('home_gateway.start', 2)
        self.assertTrue(first['accept_strangers'])
        self.assertTrue(first['ipv6_off'])
        self.job('home_gateway.stop', dict(stopped=True), on=False, open=False, reason='', devices=[])
        self.press('stop')
        self.settled('home_gateway.stop', 1)
        self.assertFalse(self.page.locator('#ob-homegw-agree').is_checked())
        self.assertFalse(self.page.locator('#ob-homegw-ipv6').is_checked())
        self.job('home_gateway.start', dict(started=False, issues=[dict(code='vpn_needed')]))
        self.press('start')
        second = self.settled('home_gateway.start', 3)
        self.assertFalse(second['accept_strangers'])
        self.assertFalse(second['ipv6_off'])
        self.job('home_gateway.start', dict(started=False, issues=[dict(code='stranger_server'), dict(code='ipv6_enabled')]))
        self.press('start')
        self.settled('home_gateway.start', 4)
        self.page.locator('#ob-homegw-agree').check()
        self.page.locator('#ob-homegw-ipv6').check()
        self.page.locator('[name="ob-homegw-mode"][value="web"]').check()
        self.assertFalse(self.page.locator('#ob-homegw-agree').is_checked())
        self.assertFalse(self.page.locator('#ob-homegw-ipv6').is_checked())

    def test_stale_printer_reply_does_not_reshow_tile(self):
        import threading
        release = threading.Event()
        calls = 0

        def reply(body):
            nonlocal calls
            calls += 1
            if calls == 1:
                release.wait(5)
                return dict(ok=True, mode='closed', printer=True)
            return dict(ok=True, mode='normal', printer=False)

        self.stub.replies['nearby.status'] = reply
        tile = self.page.locator('#ob-home-printer')
        truth.TruthPage.show(self, 'stale-printer', session=dict(device=True, since=10))
        self.sent('nearby.status')
        self.page.evaluate("document.querySelector('[data-ob-open=\"nearby\"]').click()")
        self.page.keyboard.press('Escape')
        self.page.wait_for_timeout(150)
        release.set()
        self.page.wait_for_timeout(400)
        self.assertTrue(tile.is_hidden())
        del self.stub.replies['nearby.status']

    def test_a_system_that_cannot_says_where_to_go(self):
        self.open(dict(IDLE, everything=False, web=False))
        self.assertIn('separate home gateway', self.text('homegw-linux'))
        self.assertIsNone(self.text('homegw-form'))
        self.assertTrue(self.page.locator('#ob-homegw-guide').get_attribute('href').endswith('/start/home-gateway.html'))

    def test_a_printer_at_home_has_one_tile_while_the_local_access_is_closed(self):
        said = dict(ok=True, mode='normal', printer=False)
        self.stub.replies['nearby.status'] = lambda body: dict(said)
        self.stub.replies['nearby.change'] = lambda body: said.update(mode=body['choice'], printer=False) or dict(ok=True, reason=body['choice'])
        tile = self.page.locator('#ob-home-printer')
        truth.TruthPage.show(self, 'printer', session=dict(device=False))
        self.page.wait_for_timeout(2500)
        self.assertNotIn('nearby.status', self.stub.actions())              # Without the whole computer nobody asks.
        truth.TruthPage.show(self, 'printer', session=dict(device=True, since=5))
        self.sent('nearby.status')
        self.page.wait_for_timeout(300)
        self.assertTrue(tile.is_hidden())
        said.update(mode='closed', printer=True)
        truth.TruthPage.show(self, 'printer', session=dict(device=True, since=6))
        tile.wait_for(state='visible')
        self.assertIn('Local access is closed', tile.inner_text())
        tile.click()
        self.page.on('dialog', lambda dialog: dialog.accept())
        back = self.page.locator('#ob-nearby-normal')
        back.wait_for(state='visible')
        back.click()
        self.assertEqual(self.sent('nearby.change')['choice'], 'normal')
        self.page.keyboard.press('Escape')
        self.until("document.querySelector('#ob-home-printer').hidden")
        self.assertNotIn('nearby.check', self.stub.actions())

    def test_pictures(self):
        """Every state, Russian and Arabic, wide and narrow, light and dark."""
        folder = os.environ.get('PW_PICTURES')
        if not folder:
            self.skipTest('PW_PICTURES names no folder')
        os.environ.pop('PW_PICTURES')
        self.addCleanup(os.environ.__setitem__, 'PW_PICTURES', folder)
        found = [dict(address='192.168.1.60', kind='screen', label=''), dict(address='192.168.1.61', kind='tv', label='Android TV'),
                 dict(address='192.168.1.70', kind='device', label='')]
        for lang in ('ru', 'ar'):
            for width in (1280, 390):
                for theme in ('light', 'dark'):
                    self.page.emulate_media(color_scheme=theme)
                    self.shown = None
                    self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-theme', '{theme}'); }} catch {{}}")
                    self.stub.calls.clear()
                    self.open(dict(IDLE, saved=dict(mode='everything', devices=['192.168.1.60'])), lang=lang, width=width)
                    self.job('home_gateway.discover', dict(devices=found, issues=[]))
                    self.press('find')
                    self.settled('home_gateway.discover')
                    self.job('home_gateway.start', dict(started=False, issues=[dict(code='stranger_server'), dict(code='ipv6_enabled')]))
                    self.press('start')
                    self.settled('home_gateway.start')
                    self.picture(folder, 'form', lang, width, theme)
                    self.status.update({key: RUNS[key] for key in ('on', 'mode', 'open')}, devices=[dict(TV, seen=4), dict(TV, address='192.168.1.61', seen=130)])
                    self.live()
                    self.until("!document.querySelector('#ob-homegw-on').hidden")
                    self.picture(folder, 'on', lang, width, theme)

    def picture(self, folder, name, lang, width, theme):
        self.page.wait_for_timeout(500)
        wide = self.page.evaluate('document.documentElement.scrollWidth - innerWidth')
        self.assertLessEqual(wide, 0, (name, lang, width))
        self.assertNotIn('workspace.unblock', self.page.locator('#ob-tv-gateway-step').inner_text())
        self.page.locator('#ob-tv-gateway-step').screenshot(path=f'{folder}/{name}.{lang}.{width}.{theme}.png')


if __name__ == '__main__':
    unittest.main()
