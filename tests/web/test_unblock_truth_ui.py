"""The main page says only what was measured, in both languages and on both sizes. `PW_PICTURES` saves them."""
from __future__ import annotations

import itertools
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from tests.unblock.servers import test_unblock_ui as base
from tests.support import web_support
from tests.support.offline_guard import offline_network


SERVER = dict(id='aaaaaaaaaaaaaaaa', name='Mine', kind='vless', source='personal', enabled=True, country='DE',
              last=dict(ok=True, latency_ms=90, code=None, at=1), subscription=None, group=None, checks=[])
OTHER = dict(SERVER, id='bbbbbbbbbbbbbbbb', name='Second')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TruthPage(unittest.TestCase):
    shown = None
    route, last = base.Desktop.route, base.Desktop.last

    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url, self.stub = f'http://127.0.0.1:{self.server.server.server_port}/', base.Stub()
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        # Without its movements the page is a still picture, and a busy computer draws it in time.
        context = chrome.new_context(locale='en-US', service_workers='block', reduced_motion='reduce')
        self.addCleanup(context.close)
        context.route('**/*', self.route)
        self.page, failures = context.new_page(), []
        self.page.set_default_timeout(40000)
        self.page.on('pageerror', lambda error: failures.append(str(error)))
        self.addCleanup(self.assertEqual, failures, [])

    def until(self, condition, limit=40):
        end = time.monotonic() + limit
        while not self.page.evaluate(condition):
            self.assertLess(time.monotonic(), end, condition)
            self.page.wait_for_timeout(100)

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
        if self.shown != lang:
            self.page.goto('about:blank')
            self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}'); }} catch {{}}")
            self.page.goto(self.url + '#unblock')
            self.shown = lang
        else:                                   # What a return to the tab does: the page asks for the state again.
            asked = len(self.stub.calls)
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            while not any(call['action'] == 'state' for call in self.stub.calls[asked:]):
                self.page.wait_for_timeout(50)
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.page.wait_for_timeout(400)
        if folder := os.environ.get('PW_PICTURES'):
            self.page.wait_for_timeout(900)
            self.page.screenshot(path=str(Path(folder) / f'{name}.{lang}.{width}.png'))
        wide = self.page.evaluate('document.documentElement.scrollWidth - innerWidth')
        self.assertLessEqual(wide, 0, name)

    def sent(self, action, times=1):
        end = time.monotonic() + 40
        while self.stub.actions().count(action) < times:
            self.assertLess(time.monotonic(), end, action)
            self.page.wait_for_timeout(100)
        return self.last(action)

    def text(self, ident):
        found = self.page.locator('#ob-' + ident)
        return found.inner_text().strip() if found.is_visible() else None

    def calls(self):
        """Games and calls are told in the panel "Speed and cleanliness", which the start page only opens."""
        self.assertTrue(self.page.locator('#ob-check #ob-calls').count(), 'nothing of it stands on the start page')
        found = self.page.locator('#ob-calls').evaluate("item => item.hidden ? '' : [...item.children].filter(part => !part.hidden).map(part => part.textContent).join(' ')")
        return ' '.join(found.split()) or None

    CLOSED = dict(phase='blocked', sites='closed', address_hidden=None, way=None, current=None, since=None, kill_switch=True)

    def test_pictures(self):
        """Every new state, Russian and English, wide and narrow."""
        cases = dict(
            calls=dict(session=dict(device=True), truth=dict(calls='blocked')),
            unknown=dict(session=dict(address_hidden=None, device=True), truth=dict(calls='unknown', address='unknown')),
            past=dict(options=dict(hide_address=True), truth=dict(calls='pass')),
            partly=dict(options=dict(device=True), truth=dict(partly=True)),
            workvpn=dict(truth=dict(other_vpn=True)),
            past_server=dict(truth=dict(calls='blocked')),
            press=dict(session=self.CLOSED | dict(code='device_lost'), options=dict(hide_address=True),
                       truth=dict(sealed=True, goes_on=False)),
            exposed=dict(session=self.CLOSED | dict(sites='direct', code='nothing_worked', system_proxy=False),
                         auto=dict(code='nothing_worked'), options=dict(hide_address=True), truth=dict(sealed=True, goes_on=True)),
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
        for whole, calls, said in ((True, 'pass', 'Games and calls: they work'), (True, 'unknown', None),        # Nothing found out is no news.
                                   (False, 'pass', 'Games and calls: they work once you turn on “Entire computer”'),
                                   (False, 'blocked', 'Games and calls: this server would not let them through Another server'),
                                   (False, 'unknown', None), (True, None, None)):
            self.show('calls', session=dict(device=whole), truth=dict(calls=calls))
            self.assertEqual(self.calls(), said)
        self.show('calls', session=dict(device=True, strategy='manual'), truth=dict(calls='blocked'))
        self.assertNotIn('Another server', self.calls(), 'the person has chosen this one server')
        self.show('calls', session=dict(device=True), truth=dict(calls='blocked'))
        self.assertIn('they do not get through', self.calls())
        self.page.locator('#ob-check-open').click()
        self.stub.replies['calls.server'] = lambda body: self.stub.job('calls.server', lambda: None, code='no_calls_server')
        self.page.locator('#ob-calls-other').click()
        self.until("document.querySelector('#ob-calls-state').textContent.includes('none of the working servers')")
        self.assertTrue(self.page.locator('#ob-calls-other').is_hidden())

    def test_a_closed_internet_can_be_opened(self):
        self.show('sealed', session=self.CLOSED | dict(code='nothing_worked'), auto=dict(code='nothing_worked'),
                  options=dict(hide_address=True), truth=dict(sealed=True))
        self.assertIn('your address must stay hidden', self.text('note'))
        self.page.locator('#ob-open-anyway').click()
        self.sent('stop')

    def test_what_is_open_is_never_called_closed(self):
        for name, session, truth, said, button in (
                ('exposed', dict(sites='direct', code='nothing_worked', system_proxy=False), dict(goes_on=True), 'see your own address', 'Disconnect'),
                ('press', dict(code='device_lost'), dict(goes_on=False), 'Connect again', 'Disconnect: sites will see your address'),
                ('own', dict(code='no_working_node'), dict(goes_on=True), 'As soon as it answers', 'Disconnect: sites will see your address')):
            self.show(name, session=self.CLOSED | session, options=dict(hide_address=True), truth=dict(sealed=True) | truth,
                      auto=dict(code='nothing_worked') if name == 'exposed' else {})
            self.assertIn(said, self.text('note'))
            self.assertEqual('The internet is closed' in self.page.locator('#ob-hero').inner_text(), name != 'exposed')
            self.assertEqual(self.text('open-anyway'), button)

    def test_the_clock_has_its_button(self):
        self.show('clock', session=dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None,
                                        since=None, code='nothing_worked', reason='clock_wrong'), auto=dict(code='nothing_worked'), nodes=())
        self.assertIn('The date or the time on this computer is wrong', self.text('note'))
        self.page.locator('#ob-again').click()
        self.sent('clock.open')
        self.show('clock_set', session=dict(device=True))       # The search has gone on by itself.
        self.assertNotIn('The date or the time', self.page.locator('#page-unblock').inner_text())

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
        kill.check()                            # An own wish outlives a tick that comes and goes.
        hide.check()
        hide.uncheck()
        self.assertTrue(kill.is_checked())
        kill.uncheck()
        hide.check()
        self.page.locator('#ob-routes-save').click()
        sent = self.sent('start')
        self.assertTrue(sent['hide_address'])
        self.assertFalse(sent.get('kill_switch'), 'only the wish of the person is saved')
        self.stub.state['options']['hide_address'] = True
        self.page.goto(self.url + '?ob=ways/routes#unblock')
        self.page.reload()
        self.until("document.querySelector('#ob-hide')?.checked")
        for _ in range(2):                      # The page asks for the state again and again.
            asked = len(self.stub.calls)
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            for _ in range(200):
                if any(call['action'] == 'state' for call in self.stub.calls[asked:]):
                    break
                self.page.wait_for_timeout(50)
            self.page.wait_for_timeout(200)
        self.assertTrue(kill.is_checked() and kill.is_disabled())

    def test_the_other_vpn_offers_only_the_browser(self):
        self.show('stopped', session=dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None,
                                          since=None, code=None), options=dict(device=True))
        self.stub.replies['start'] = lambda body: dict(ok=False, code='other_vpn') if body['device'] else dict(ok=True)
        self.page.locator('#ob-connect').click()
        self.page.get_by_role('button', name='Connect the browser only').click()
        self.sent('start', 2)
        self.assertEqual((self.last('start')['device'], self.last('start')['system_proxy']), (False, True))
        self.assertNotIn('save_options', self.stub.actions(), 'the choice is the answer of the person')

    def test_torrents_take_nothing_less_than_the_whole_computer(self):
        off = dict(running=False, phase='stopped', sites='direct', address_hidden=None, current=None, port=None, since=None, code=None)
        self.show('torrents', session=off, options=dict(allow_public=True), nodes=(dict(SERVER, source='public'),))
        self.page.goto(self.url + '?ob=ways/torrents#unblock')
        self.until("document.querySelector('#ob-torrents-add')?.checkVisibility()")
        self.assertTrue(self.page.locator('#ob-torrents-run').is_hidden(), 'a server of a stranger does not fit')
        self.stub.state['nodes'] = [dict(SERVER)]
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        self.until("document.querySelector('#ob-torrents-run').checkVisibility()")
        if folder := os.environ.get('PW_PICTURES'):
            self.page.screenshot(path=str(Path(folder) / 'torrents.png'))
        self.stub.replies['start'] = lambda body: dict(ok=False, code='device_refused')
        self.page.locator('#ob-torrents-run').click()
        self.until("document.querySelector('#page-unblock').textContent.includes('they would show your address')")
        sent = self.last('start')
        self.assertEqual([sent[name] for name in ('device', 'kill_switch', 'hide_address', 'allow_public', 'remember')],
                         [True, True, True, False, False])
        self.assertNotIn('save_options', self.stub.actions())
        self.assertEqual(self.page.get_by_role('button', name='Connect the browser only').count(), 0)
        self.stub.replies['start'] = lambda body: dict(ok=False, code='other_vpn')
        self.page.goto(self.url + '?ob=ways/torrents#unblock')
        self.until("document.querySelector('#ob-torrents-run')?.checkVisibility()")
        self.page.locator('#ob-torrents-run').click()
        self.until("document.querySelector('#page-unblock').textContent.includes('another VPN is on. Turn it off')")
        self.assertEqual(self.page.get_by_role('button', name='Connect the browser only').count(), 0)


if __name__ == '__main__':
    unittest.main()
