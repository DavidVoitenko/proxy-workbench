"""The page with a file of OpenVPN, with a link that was clicked, and with the switch for such links. The answers come from
the real service with an empty folder, only the connection itself is a stand-in."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from proxy_workbench.desktop import link_handler
from proxy_workbench.unblock.service import service
from tests.unblock.nodes import test_openvpn as files
from tests.unblock.servers import test_unblock_ui as base

LINK = 'vless://11111111-2222-4333-8444-555555555555@198.51.100.7:443?security=tls&sni=a.example#Дім'
REAL = 'openvpn.preview openvpn.add openvpn.cancel link.preview link.add link.cancel'.split()


def upload(name, text):
    return dict(name=name, mimeType='text/plain', buffer=text.encode())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class OpenLinkPage(unittest.TestCase):
    route, last = base.Desktop.route, base.Desktop.last

    def setUp(self):
        base.Desktop.setUp(self)
        self.service = service.Service(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.service.close)
        self.enterContext(mock.patch.object(link_handler, 'WAITING', link_handler.Waiting()))
        self.stub.state.update(
            nodes=[], capabilities=dict(device=True),
            core=dict(installed=True, version='1.0', platform='linux-amd64', download_bytes=0),
            options=dict(allow_public=False, hide_address=False, kill_switch=False, device=False, system_proxy=True, mode='all',
                         country='', shield='one'),
            auto=dict(asked=False, running=False, steps=[], code=None, network=None, installing=False))
        self.stub.state['tools']['links'] = dict(waiting=None)
        for action in REAL:
            self.stub.replies[action] = self.real
        self.stub.replies.update(select=dict(ok=True), start=dict(ok=True))
        self.links = dict(ok=True, supported=True, on=False, stale=False, other=['vmess'], reason='', schemes=['vless', 'vmess', 'ss'])
        self.stub.replies['links.status'] = lambda body: self.links
        self.stub.replies['links.turn'] = lambda body: self.links.update(on=body['on']) or self.links

    def real(self, body):
        reply = self.service.act(body)
        self.stub.state['tools']['links'] = dict(waiting=link_handler.WAITING.look())
        self.stub.state['nodes'] = [base.node(number, id=node.key[:16], name=node.name, kind=node.kind, server=node.server, port=node.port)
                                    for number, node in enumerate(self.service.store.nodes(enabled=None), 1)]
        return reply

    def until(self, condition, timeout=20):
        deadline = time.monotonic() + timeout
        while not self.page.evaluate(condition):
            self.assertLess(time.monotonic(), deadline, condition)
            self.page.wait_for_timeout(100)

    def wait_action(self, action, count=1):
        deadline = time.monotonic() + 20
        while self.stub.actions().count(action) < count:
            self.assertLess(time.monotonic(), deadline, f'{action}; got {self.stub.actions()}')
            self.page.wait_for_timeout(100)

    def open(self, place='', lang='en'):
        self.page.goto('about:blank')
        self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}'); }} catch {{}}")
        self.page.goto(self.url + (f'?ob={place}' if place else '') + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")

    def shot(self, name):
        if folder := os.environ.get('PROXY_WORKBENCH_TEST_SHOTS'):
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=str(Path(folder) / f'{name}.png'), full_page=True)

    def test_a_file_that_asks_for_a_login(self):
        from playwright.sync_api import expect
        for lang, title, ask in (('en', 'I have a .conf or .ovpn file', 'name and a password'), ('ru', 'Есть файл .conf или .ovpn', 'имя и пароль')):
            with self.subTest(lang):
                self.stub.calls.clear()
                self.open(lang=lang)
                expect(self.page.locator('#ob-home-conf')).to_have_text(title)
                self.page.locator('#ob-home-conf').click()
                self.shot(f'ovpn-empty-{lang}')
                text = files.LOGIN + files.block('tls-crypt', files.STATIC) + 'verify-x509-name x name\nroute 10.0.0.0 255.0.0.0\n'
                self.page.locator('#ob-wg-conf-file').set_input_files([upload('Office.ovpn', text)])
                card = self.page.locator('#ob-ovpn')
                for part in ('Office', 'vpn.example.com:1194', 'OpenVPN + UDP', ask):
                    expect(card).to_contain_text(part)
                expect(self.page.locator('#ob-ovpn-notes li')).to_have_count(2)
                expect(self.page.locator('#ob-ovpn-user')).to_be_focused()
                expect(self.page.locator('#ob-wg-conf-drop')).to_be_hidden()
                expect(self.page.locator('#ob-ovpn-key-box')).to_be_hidden()
                self.shot(f'ovpn-login-{lang}')
                self.page.locator('#ob-ovpn-add').click()
                expect(self.page.locator('#ob-wg-conf-message .ob-bad')).to_be_visible()
                self.assertNotIn('openvpn.add', self.stub.actions())
                self.page.locator('#ob-ovpn-user').fill('me')
                self.page.locator('#ob-ovpn-password').fill('secret ' + lang)
                self.assertNotIn(files.STATIC.split('\n')[1], self.page.content())
                self.page.locator('#ob-ovpn-add').click()
                expect(card).to_be_hidden()
                expect(self.page.locator('#ob-wg-conf-message .ob-good')).to_be_visible()
                self.assertEqual(self.page.locator('#ob-ovpn-password').input_value(), '')
                self.assertNotIn('start', self.stub.actions())
        self.assertEqual({node.options['password'] for node in self.service.store.nodes()}, {'secret en', 'secret ru'})

    def test_files_beside_it_and_a_locked_key(self):
        from playwright.sync_api import expect
        self.open()
        self.page.locator('#ob-home-conf').click()
        main = upload('uni.ovpn', files.HEAD + 'ca ca.crt\ncert me.crt\nkey me.key\n')
        self.page.locator('#ob-wg-conf-file').set_input_files([main])
        expect(self.page.locator('#ob-wg-conf-message')).to_contain_text('.crt')
        self.page.locator('#ob-wg-conf-file').set_input_files([
            upload('ca.crt', files.CA), main, upload('me.crt', files.CERT), upload('me.key', files.private(files.KEY, b'word'))])
        self.page.locator('#ob-ovpn-key').fill('wrong')
        self.page.keyboard.press('Enter')
        expect(self.page.locator('#ob-wg-conf-message .ob-bad')).to_contain_text('password does not open')
        self.page.locator('#ob-ovpn-key').fill('word')
        self.page.keyboard.press('Enter')
        self.wait_action('start')
        self.assertEqual(self.last('select')['id'], self.service.store.nodes()[0].key[:16])
        self.assertEqual(self.last('start')['strategy'], 'manual')

    def test_a_file_with_several_places_connects_to_the_one_that_answers(self):
        self.stub.replies['servers.first'] = lambda body: dict(ok=True, id=body['ids'][-1])
        self.open()
        self.page.locator('#ob-home-conf').click()
        text = files.FILE.replace('remote vpn.example.com 1194\n', 'remote one.example 1194\nremote one.example 443 tcp\n')
        self.page.locator('#ob-wg-conf-file').set_input_files([upload('two.ovpn', text)])
        self.page.locator('#ob-ovpn-connect').click()
        self.wait_action('start')
        places = {node.port: node.key[:16] for node in self.service.store.nodes()}
        self.assertEqual(self.last('servers.first')['ids'], [places[1194], places[443]])
        self.assertEqual(self.last('select')['id'], places[443])
        # A core that cannot be asked does not stand in the way: the connection then says what is wrong.
        self.stub.replies['servers.first'] = dict(ok=False, code='core_missing')
        self.stub.calls.clear()
        self.open('wg-conf')
        self.page.locator('#ob-wg-conf-file').set_input_files([upload('two.ovpn', text)])
        self.page.locator('#ob-ovpn-connect').click()
        self.wait_action('start')
        self.assertEqual(self.last('select')['id'], places[1194])

    def test_files_that_are_refused(self):
        from playwright.sync_api import expect
        self.open()
        self.page.locator('#ob-home-conf').click()
        message = self.page.locator('#ob-wg-conf-message')
        for line, words in (('up /bin/x', 'start programs'), ('dev tap', 'dev tun'), ('fragment 1300', 'fragment'), ('zzz 1', 'does not know')):
            self.page.locator('#ob-wg-conf-file').set_input_files([upload('a.ovpn', files.FILE + line + '\n')])
            expect(message).to_contain_text(words)
            expect(self.page.locator('#ob-ovpn')).to_be_hidden()
            expect(self.page.locator('#ob-wg-conf-drop')).to_be_visible()
        # A file dropped onto the card goes the same way, and a file of WireGuard still goes its own.
        self.page.evaluate("""text => { const data = new DataTransfer(); data.items.add(new File([text], 'b.ovpn'));
            document.querySelector('#ob-wg-conf-drop').dispatchEvent(new DragEvent('drop', {dataTransfer: data, bubbles: true, cancelable: true})); }""",
                           files.FILE)
        expect(self.page.locator('#ob-ovpn')).to_contain_text('vpn.example.com:1194')
        self.stub.replies['wireguard.preview'] = dict(ok=True, confirm='t', kind='wireguard', skipped=[], servers=[
            dict(name='x', server='192.0.2.1', port=1, address='192.0.2.1:1', country=None, amnezia=False, duplicate=False)])
        self.stub.replies['wireguard.cancel'] = dict(ok=True)
        self.page.locator('#ob-wg-conf-file').set_input_files([upload('c.conf', '[Interface]')])
        expect(self.page.locator('#ob-wg-conf-preview')).to_contain_text('192.0.2.1:1')
        expect(self.page.locator('#ob-ovpn')).to_be_hidden()
        self.wait_action('openvpn.cancel')

    def test_a_clicked_link_asks_and_does_nothing_else(self):
        from playwright.sync_api import expect
        link_handler.WAITING.put(LINK, told=True)
        self.stub.state['tools']['links'] = dict(waiting=link_handler.WAITING.look())
        self.open('open-link')
        card = self.page.locator('#ob-open-link')
        for part in ('Дім', '198.51.100.7:443', 'VLESS', 'Nothing is added until you choose'):
            expect(card).to_contain_text(part)
        self.assertNotIn('11111111', self.page.content())
        self.shot('link-question')
        self.assertEqual((list(self.service.store.nodes()), 'start' in self.stub.actions()), ([], False))
        self.page.locator('#ob-open-link-no').click()
        self.wait_action('link.cancel')
        self.until("document.querySelector('#ob-panel').open === false")
        self.assertEqual(list(self.service.store.nodes()), [])
        # A link that has started the program itself: its first page goes to the question on its own.
        link_handler.WAITING.put(LINK, told=False)
        self.stub.state['tools']['links'] = dict(waiting=link_handler.WAITING.look())
        self.open()
        expect(card).to_contain_text('198.51.100.7:443')
        self.page.locator('#ob-open-link-connect').click()
        self.wait_action('start')
        self.assertEqual(self.last('select')['id'], self.service.store.nodes()[0].key[:16])

    def test_the_button_names_a_download_that_it_starts(self):
        from playwright.sync_api import expect
        self.stub.state['core'].update(installed=False, download_bytes=25_000_000)
        link_handler.WAITING.put(LINK, told=True)
        self.stub.state['tools']['links'] = dict(waiting=link_handler.WAITING.look())
        self.open('open-link')
        expect(self.page.locator('#ob-open-link-connect')).to_contain_text('Add and connect')
        expect(self.page.locator('#ob-open-link-connect')).to_contain_text('MB')

    def test_a_link_that_is_gone(self):
        from playwright.sync_api import expect
        self.open('open-link')
        expect(self.page.locator('#ob-open-link-message')).to_contain_text('no link here any more')
        self.page.wait_for_timeout(2500)
        self.assertEqual(self.stub.actions().count('link.preview'), 1)

    def test_expired_link_confirmation_and_beside_file_types(self):
        from playwright.sync_api import expect
        link_handler.WAITING.put(LINK, told=True)
        self.stub.state['tools']['links'] = dict(waiting=link_handler.WAITING.look())
        self.open('open-link')
        expect(self.page.locator('#ob-open-link-box')).to_be_visible()
        self.stub.replies['link.add'] = dict(ok=False, code='confirm_expired')
        self.page.locator('#ob-open-link-add').click()
        expect(self.page.locator('#ob-open-link-box')).to_be_hidden()
        expect(self.page.locator('#ob-open-link-message')).to_contain_text('no link here any more')
        accept = self.page.locator('#ob-wg-conf-file').get_attribute('accept') or ''
        self.assertIn('.auth', accept)
        self.assertIn('.ta', accept)

    def test_the_switch(self):
        from playwright.sync_api import expect
        for lang, other in (('ru', 'Эти ссылки уже открываются в другой программе'), ('en', 'already open in another app')):
            self.links['on'] = False
            self.open('links', lang)
            switch, card = self.page.locator('#ob-links-switch'), self.page.locator('#ob-links')
            expect(card).to_contain_text(other)
            expect(switch).to_have_attribute('aria-checked', 'false')
            expect(self.page.locator('#ob-links-kinds')).to_contain_text('\u2066vless:// ss://\u2069')         # In Arabic "ss://" is not torn.
            self.shot(f'links-{lang}')
            switch.click()
            expect(switch).to_have_attribute('aria-checked', 'true')
            self.assertIs(self.last('links.turn')['on'], True)
        self.links.update(supported=False, on=False, reason='portable', other=[])
        self.open('links')
        expect(self.page.locator('#ob-links-state')).to_contain_text('portable copy')
        expect(self.page.locator('#ob-links-switch')).to_be_disabled()
        self.open('ways')
        self.page.locator('#ob-links-open').click()
        expect(self.page.locator('#ob-links')).to_be_visible()


if __name__ == '__main__':
    unittest.main()
