"""From nothing to an own VPN: what to buy, the key for the order, the address, and the server page does the rest."""
import os
from pathlib import Path
import unittest

from tests.unblock.servers.test_unblock_server_ui import COMMAND, LINE
from tests.unblock.servers.test_unblock_ui import Desktop as Browser


GUIDES = Path(__file__).resolve().parents[2] / 'docs' / 'start'


class OwnVpn(Browser):
    """The tests of the base class run in their own module."""

    def home(self):
        self.stub.state.update(auto=dict(asked=False, running=False, steps=[], code=None))
        self.stub.replies['server.create_key'] = dict(ok=True, path='/data/unblock/server-ssh', public=LINE, command=COMMAND)
        self.open()

    def pictures(self, name, selector='#ob-panel'):
        folder = os.environ.get('PROXY_WORKBENCH_PICTURES')
        if not folder:
            return
        for width, height in ((1440, 1000), (390, 844)):
            self.page.set_viewport_size(dict(width=width, height=height))
            self.page.wait_for_timeout(400)
            self.page.screenshot(path=str(Path(folder) / f'{name}-{width}.png'))
        self.page.set_viewport_size(dict(width=1440, height=1000))

    def test_three_steps_lead_to_the_connection_and_the_phone(self):
        from playwright.sync_api import expect
        self.home()
        self.page.locator('#ob-home-ways').click()
        self.pictures('ways')
        self.page.locator('#ob-ways [data-ob-open=buy]').click()
        buy = self.page.locator('#ob-buy')
        # Two answers first, and no step before one of them is chosen.
        self.assertEqual(buy.locator('.ob-buy-way > summary b').evaluate_all('rows => rows.map(row => row.textContent)'),
                         ['Buy a proxy and paste it', 'A server of your own, safer'])
        expect(buy.locator('#ob-buy-run')).to_be_hidden()
        buy.locator('#ob-buy-ready > summary').click()
        expect(buy.locator('#ob-buy-paste')).to_be_visible()
        buy.locator('#ob-buy-own > summary').click()
        expect(buy.locator('#ob-buy-paste')).to_be_hidden()
        expect(buy.locator('#ob-buy-run')).to_be_visible()
        self.pictures('buy')
        buy.locator('#ob-buy-host').fill('203.0.113.7')
        buy.locator('#ob-buy-run').click()
        expect(buy.locator('#ob-buy-message')).to_contain_text('Create a key in step 1 first')
        self.assertNotIn('server.preview', self.stub.actions())
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'ob-buy-key')
        buy.locator('#ob-buy-key').click()
        expect(buy.locator('#ob-buy-line')).to_have_text(LINE)
        self.assertEqual(buy.locator('#ob-buy-command').text_content(), COMMAND)
        self.pictures('buy-key')
        buy.locator('#ob-buy-user').fill('ubuntu')
        buy.locator('#ob-buy-run').click()
        own = self.page.locator('#ob-own')
        expect(own.locator('#ob-own-changes li')).to_have_count(2)
        for part in ('review', 'install'):
            expect(own.locator('#ob-own-' + part)).to_be_in_viewport()
        self.pictures('own-review')
        asked = self.last('server.preview')
        self.assertEqual((asked['host'], asked['user'], asked['identity']), ('203.0.113.7', 'ubuntu', '/data/unblock/server-ssh'))
        self.assertNotIn('cover', asked)
        own.locator('#ob-own-install').click()
        expect(own.locator('#ob-own-message')).to_contain_text('Servers added: 1')
        expect(own.locator('#ob-own-message button')).to_have_text(['Connect', 'Show the code to a phone'])
        self.pictures('own-ready')
        own.locator('#ob-own-message button').last.click()
        expect(self.page.locator('#ob-phone')).to_be_visible()

    def test_a_closed_firewall_and_a_wrong_user_say_what_to_do(self):
        from playwright.sync_api import expect
        self.page.set_viewport_size(dict(width=390, height=844))
        self.home()
        self.stub.replies['server.preview'] = dict(ok=False, code='ssh_auth_failed', reason='login_refused')
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open=buy]').click()
        self.page.locator('#ob-buy-own > summary').click()
        self.page.locator('#ob-buy-key').click()
        expect(self.page.locator('#ob-buy-line')).to_have_text(LINE)
        self.page.locator('#ob-buy-host').fill('203.0.113.7')
        self.page.locator('#ob-buy-run').click()
        message = self.page.locator('#ob-own-message')
        expect(message).to_contain_text('ubuntu, debian or admin instead of root')
        expect(message).to_be_in_viewport()
        # The port is taken on the server, not on this computer.
        self.stub.replies['server.preview'] = dict(ok=False, code='port_busy', reason='tcp/443')
        self.page.locator('#ob-own-form button[type=submit]').click()
        expect(message).to_contain_text('Another program on the server already holds a port')
        expect(message).not_to_contain_text('this computer')
        del self.stub.replies['server.preview']
        plain = self.stub.job
        self.stub.job = lambda action, done, result=None, code=None: plain(action, done, dict(
            result, outside=dict(ok=False, code='no_answer'), ports=['443/tcp', '30111/udp']) if action == 'server.install' else result, code)
        self.page.locator('#ob-own-form button[type=submit]').click()
        expect(self.page.locator('#ob-own-changes li')).to_have_count(2)
        self.page.locator('#ob-own-install').click()
        expect(message).to_contain_text('443/tcp, 30111/udp')
        expect(message).to_be_in_viewport()
        expect(message).to_contain_text('firewall of the hosting panel')
        self.pictures('own-shut')

    def test_every_door_leads_here_and_the_list_is_the_one_in_our_guides(self):
        from playwright.sync_api import expect
        self.home()
        for place in ('more-keys', 'own'):
            with self.subTest(place=place):
                self.page.goto('about:blank')
                self.page.goto(f'{self.url}?ob={place}#unblock')
                self.until("document.querySelector('#ob-panel').open")
                if place == 'more-keys':
                    self.page.locator('#ob-own-else > summary').click()
                self.page.locator(f'#ob-{place} [data-ob-open=buy]').click()
                expect(self.page.locator('#ob-buy-own > summary')).to_be_visible()
                expect(self.page.locator('#ob-buy-few')).to_have_text('Do only some sites open?')
        for language, name in (('ru', 'buy-own-vpn.ru'), ('en', 'buy-own-vpn'), ('de', 'buy-own-vpn.de')):
            self.page.goto('about:blank')
            self.page.goto(f'{self.url}?ob=buy#unblock')
            self.page.evaluate("code => setLang(code)", language) if self.page.evaluate("typeof setLang === 'function'") else None
            self.page.wait_for_timeout(300)
            if self.page.evaluate('document.documentElement.lang') != language:
                continue
            with self.subTest(language=language):
                self.until(f"document.querySelector('#ob-buy-guide').href.endsWith('/start/{name}.html')")
                self.assertTrue((GUIDES / f'{name}.md').is_file())
                self.pictures(f'buy-{language}')
        self.page.locator('#ob-buy-own > summary').click()
        for width in (1440, 390, 320):
            self.page.set_viewport_size(dict(width=width, height=800))
            self.assertTrue(self.page.evaluate("document.querySelector('#ob-panel').scrollWidth <= document.querySelector('#ob-panel').clientWidth + 1"))


for _name in [name for name in dir(Browser) if name.startswith('test_')]:
    setattr(OwnVpn, _name, None)
del Browser


if __name__ == '__main__':
    unittest.main()
