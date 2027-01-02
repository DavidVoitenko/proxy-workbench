# SPDX-License-Identifier: GPL-3.0-only
"""The first page after a connection, and after a search that has found nothing."""
import os
import time
import unittest

from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SessionEnd(unittest.TestCase):
    route, until, last = ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def setUp(self):
        ui.Desktop.setUp(self)
        self.auto = dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False)
        self.stub.state.update(auto=self.auto, truth=dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False), options=dict(allow_public=True),
                               nodes=[ui.node(1, last=ui.passed(20))])
        self.ended = None
        self.stub.replies['session.last'] = self.answer

    def answer(self, body):
        if body.get('forget'):
            self.ended = None
        return dict(ok=True, last=self.ended)

    def open(self, lang='en'):
        self.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}')")
        self.page.goto(self.url + '#unblock')
        self.until("document.querySelector('#page-unblock').classList.contains('ob-ready')")

    def test_after_a_disconnection_the_page_says_how_long_it_was(self):
        from playwright.sync_api import expect
        self.stub.connected()
        self.open('ru')
        card = self.page.locator('#ob-ended')
        expect(card).to_be_hidden()
        self.ended = dict(seconds=4320, bytes=340_000_000, country='NL', at=int(time.time()))
        self.page.locator('#ob-connect').click()
        expect(card).to_be_visible(timeout=15000)
        expect(card.locator('b')).to_have_text('1\u00a0ч 12\u00a0мин в сети через VPN')
        expect(card.locator('small')).to_contain_text('Нидерланды')
        expect(card.locator('small')).to_contain_text('340')
        card.get_by_role('button', name='Рассказать другу').click()
        expect(self.page.locator('#gh-about')).to_be_visible()
        self.page.keyboard.press('Escape')
        card.get_by_role('button', name='Скрыть').click()
        expect(card).to_be_hidden()
        self.assertEqual(self.last('session.last'), dict(action='session.last', forget=True))

    def test_without_a_last_connection_there_is_no_line(self):
        from playwright.sync_api import expect
        self.open()
        self.until('true')
        self.page.wait_for_timeout(600)
        expect(self.page.locator('#ob-ended')).to_be_hidden()
        self.assertLessEqual(self.stub.actions().count('session.last'), 2)

    def test_after_an_hour_the_line_goes_by_itself(self):
        from playwright.sync_api import expect
        self.ended = dict(seconds=4320, bytes=340_000_000, country='NL', at=int(time.time()) - 3590)
        self.page.clock.install()
        self.open()
        expect(self.page.locator('#ob-ended')).to_be_visible()
        self.page.clock.run_for(20000)
        expect(self.page.locator('#ob-ended')).to_be_hidden()

    def trouble(self, **reply):
        self.auto.update(code='nothing_worked')
        self.stub.replies['lists.robots'] = dict(ok=True, **reply)
        self.open()
        return self.page.locator('#ob-robots')

    def test_when_the_servers_work_elsewhere_the_page_says_so(self):
        from playwright.sync_api import expect
        line = self.trouble(at=int(time.time()) - 7200, count=87, recent=True)
        expect(line).to_have_text('The servers themselves work: 87 or more answered our robot 2 hours ago. So this network is probably in the way.')
        expect(self.page.locator('#ob-help-network')).to_be_visible()                # The step that helps stands below.

    def test_an_old_list_is_called_old(self):
        from playwright.sync_api import expect
        expect(self.trouble(at=int(time.time()) - 90000, count=87, recent=False)).to_contain_text('Connect to another network for a minute')

    def test_another_reason_keeps_its_own_words(self):
        from playwright.sync_api import expect
        self.stub.state['session']['reason'] = 'clock_wrong'
        line = self.trouble(at=int(time.time()) - 7200, count=87, recent=True)
        self.page.wait_for_timeout(800)
        expect(line).to_be_hidden()
        self.assertNotIn('lists.robots', self.stub.actions())


if __name__ == '__main__':
    unittest.main()
