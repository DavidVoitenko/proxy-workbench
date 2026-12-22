"""The main page says only what was measured, in both languages and on both sizes. `PW_PICTURES` saves them."""
from __future__ import annotations

import itertools
import os
from pathlib import Path
import time
import unittest

from tests import test_unblock_ui as base


SERVER = dict(id='aaaaaaaaaaaaaaaa', name='Mine', kind='vless', source='personal', enabled=True, country='DE',
              last=dict(ok=True, latency_ms=90, code=None, at=1), subscription=None, group=None, checks=[])
OTHER = dict(SERVER, id='bbbbbbbbbbbbbbbb', name='Second')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TruthPage(unittest.TestCase):
    shown = None
    setUp, route, open, until, section, last = (getattr(base.Desktop, name) for name in (
        'setUp', 'route', 'open', 'until', 'section', 'last'))

    def show(self, name, *, session=None, auto=None, truth=None, options=None, lang='en', width=1440, nodes=(SERVER, OTHER)):
        state = self.stub.state
        state['nodes'] = [dict(item) for item in nodes]
        state['capabilities'] = dict(device=True)
        state['options'] = dict(allow_public=False, hide_address=False, kill_switch=False, device=False, system_proxy=True,
                                mode='all', country='') | (options or {})
        state['auto'] = dict(asked=True, running=False, steps=[], code=None, network=None, installing=False,
                             address_open=False) | (auto or {})
        state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False) | (truth or {})
        state['session'] = dict(
            running=True, phase='connected', mode='all', strategy='auto', code=None, reason=None, way='key', sites='connection',
            address_hidden=True, checks=[], device=False, domains=[], direct_domains=[], port=41234, system_proxy=True,
            system_proxy_wanted=True, system_proxy_holder=None, kill_switch=False, up=1000, down=2000,
            since=int(time.time()) - 65, stopping=False, selected=None,
            current=dict(id=SERVER['id'], name='Mine', latency_ms=90, tool=None, source='personal', country='DE')) | (session or {})
        self.page.set_viewport_size(dict(width=width, height=1000 if width > 500 else 844))
        if self.shown != lang:                  # The page asks for the state by itself, so one load for a language is enough.
            self.page.goto('about:blank')
            self.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}')")
            self.page.goto(self.url + '#unblock')
            self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
            self.shown = lang
        asked = len(self.stub.calls)
        while not any(call['action'] == 'state' for call in self.stub.calls[asked + 1:]):
            self.page.wait_for_timeout(50)
        self.page.wait_for_timeout(400)
        if folder := os.environ.get('PW_PICTURES'):
            self.page.wait_for_timeout(900)
            self.page.screenshot(path=str(Path(folder) / f'{name}.{lang}.{width}.png'))
        wide = self.page.evaluate('document.documentElement.scrollWidth - innerWidth')
        self.assertLessEqual(wide, 0, name)

    def text(self, ident):
        found = self.page.locator('#ob-' + ident)
        return found.inner_text().strip() if found.is_visible() else None

    CLOSED = dict(phase='blocked', sites='closed', address_hidden=None, way=None, current=None, since=None, kill_switch=True)

    def test_pictures(self):
        """Every new state, Russian and English, wide and narrow."""
        cases = dict(
            calls=dict(session=dict(device=True), truth=dict(calls='blocked')),
            unknown=dict(session=dict(address_hidden=None, device=True), truth=dict(calls='unknown', address='unknown')),
            past=dict(options=dict(hide_address=True), truth=dict(calls='pass')),
            partly=dict(options=dict(device=True), truth=dict(partly=True)),
            workvpn=dict(truth=dict(other_vpn=True)),
            sealed=dict(session=self.CLOSED | dict(code='nothing_worked'), auto=dict(code='nothing_worked'),
                        options=dict(hide_address=True), truth=dict(sealed=True)),
            clock=dict(session=dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None,
                                    system_proxy=False, system_proxy_wanted=False, since=None, code='nothing_worked',
                                    reason='clock_wrong'), auto=dict(code='nothing_worked'), nodes=()))
        for lang, (name, case) in itertools.product(('en', 'ru'), cases.items()):
            for width in (1440, 390):
                with self.subTest(name, lang=lang, width=width):
                    self.show(name, lang=lang, width=width, **case)
                    self.assertNotIn('workspace.unblock', self.page.locator('#page-unblock').inner_text())

    def test_hidden_is_said_only_after_a_look(self):
        nowhere = dict(id='c' * 16, name='Mine', latency_ms=90, tool=None, source='personal')
        for truth, seen, whole, said in (
                ('checking', None, True, 'Checking whether sites see your address…'),
                ('unknown', None, True, 'Could not find out whether sites see your address'),
                (None, True, True, 'Your address is hidden'), (None, True, False, 'Sites in the browser do not see your address'),
                (None, False, True, 'Sites see your own address'), (None, None, True, None)):
            self.show('shield', session=dict(address_hidden=seen, device=whole, current=nowhere), truth=dict(address=truth), nodes=())
            self.assertEqual(self.text('address-state'), said)

    def test_games_and_calls(self):
        for whole, calls, said in ((True, 'pass', 'Games and calls: they work'), (True, 'unknown', 'Games and calls: could not find out'),
                                   (False, 'pass', 'Games and calls: they work once you turn on “Entire computer”'),
                                   (False, 'unknown', None), (True, None, None)):
            self.show('calls', session=dict(device=whole), truth=dict(calls=calls))
            self.assertEqual(self.text('calls'), said)
        self.show('calls', session=dict(device=True), truth=dict(calls='blocked'))
        self.assertIn('they do not get through', self.text('calls'))
        self.stub.replies['calls.server'] = lambda body: self.stub.job('calls.server', lambda: None, code='no_calls_server')
        self.page.locator('#ob-calls-other').click()
        self.until("document.querySelector('#ob-calls-state').textContent.includes('none of the working servers')")
        self.assertTrue(self.page.locator('#ob-calls-other').is_hidden())

    def test_a_closed_internet_can_be_opened(self):
        self.show('sealed', session=self.CLOSED | dict(code='nothing_worked'), auto=dict(code='nothing_worked'),
                  options=dict(hide_address=True), truth=dict(sealed=True))
        self.assertIn('your address must stay hidden', self.text('note'))
        self.page.locator('#ob-open-anyway').click()
        self.until("true")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('stop')['action'], 'stop')

    def test_the_clock_has_its_button(self):
        self.show('clock', session=dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None,
                                        since=None, code='nothing_worked', reason='clock_wrong'), auto=dict(code='nothing_worked'), nodes=())
        self.assertIn('The date or the time on this computer is wrong', self.text('note'))
        self.page.locator('#ob-again').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('clock.open')['action'], 'clock.open')

    def test_hiding_the_address_includes_staying_offline(self):
        self.show('routes')
        self.page.goto(self.url + '?ob=ways/routes#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        kill, hide = self.page.locator('#ob-kill'), self.page.locator('#ob-hide')
        self.page.wait_for_timeout(300)
        self.assertFalse(kill.is_checked())
        hide.check()
        self.assertTrue(kill.is_checked() and kill.is_disabled())
        if folder := os.environ.get('PW_PICTURES'):
            hide.scroll_into_view_if_needed()
            self.page.screenshot(path=str(Path(folder) / 'routes.png'))
        hide.uncheck()
        self.assertFalse(kill.is_checked() or kill.is_disabled())
        hide.check()
        self.page.locator('#ob-routes-save').click()
        self.page.wait_for_timeout(400)
        sent = self.last('start')
        self.assertEqual((sent['hide_address'], sent['kill_switch']), (True, False), 'only the wish of the person is saved')

    def test_the_other_vpn_offers_only_the_browser(self):
        self.show('stopped', session=dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None,
                                          since=None, code=None), options=dict(device=True))
        self.stub.replies['start'] = lambda body: dict(ok=False, code='other_vpn') if body['device'] else dict(ok=True)
        self.page.locator('#ob-connect').click()
        self.page.get_by_role('button', name='Connect the browser only').click()
        self.page.wait_for_timeout(300)
        self.assertEqual((self.last('start')['device'], self.last('start')['system_proxy']), (False, True))
        self.assertNotIn('save_options', self.stub.actions(), 'the choice is the answer of the person')

    def test_torrents_take_nothing_less_than_the_whole_computer(self):
        off = dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None, since=None, code=None)
        self.show('torrents', session=off, options=dict(allow_public=True), nodes=(dict(SERVER, source='public'),))
        self.page.goto(self.url + '?ob=ways/torrents#unblock')
        self.until("document.querySelector('#ob-torrents-add')?.checkVisibility()")
        self.assertTrue(self.page.locator('#ob-torrents-run').is_hidden(), 'a server of a stranger does not fit')
        self.stub.state['nodes'] = [dict(SERVER)]
        self.until("document.querySelector('#ob-torrents-run').checkVisibility()")
        if folder := os.environ.get('PW_PICTURES'):
            self.page.screenshot(path=str(Path(folder) / 'torrents.png'))
        self.stub.replies['start'] = lambda body: dict(ok=False, code='device_refused')
        self.page.locator('#ob-torrents-run').click()
        self.until("document.querySelector('#page-unblock').textContent.includes('torrents would show your address')")
        sent = self.last('start')
        self.assertEqual([sent[name] for name in ('device', 'kill_switch', 'hide_address', 'allow_public', 'remember')],
                         [True, True, True, False, False])
        self.assertNotIn('save_options', self.stub.actions())
        self.assertEqual(self.page.get_by_role('button', name='Connect the browser only').count(), 0)


if __name__ == '__main__':
    unittest.main()
