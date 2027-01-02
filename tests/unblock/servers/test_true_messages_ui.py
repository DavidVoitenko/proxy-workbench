# SPDX-License-Identifier: GPL-3.0-only
"""A message has to be true for every cause behind it, and it names the next step."""
import os
from pathlib import Path
import re
import unittest

from tests.unblock.servers import test_unblock_ui as ui

ROOT = Path(__file__).resolve().parents[3]


class Causes(unittest.TestCase):
    """The table of the page itself: which code of the service gets which words."""

    @classmethod
    def setUpClass(cls):
        script = (ROOT / 'proxy_workbench/ui/unblock.js').read_text(encoding='utf-8')
        cls.table = re.search(r'const groups = \{(.+?)\n  \};', script, re.S)[1]
        cls.found = [(code, name) for name, texts in re.findall(r"(\w+): ((?:'[^']*'(?: \+\s*)?)+)", cls.table)
                     for code in ' '.join(re.findall(r"'([^']*)'", texts)).split()]

    def test_no_code_has_two_messages(self):
        # A Map keeps the last one in silence, and the other message never appears.
        names = [code for code, _ in self.found]
        self.assertEqual(sorted({code for code in names if names.count(code) > 1}), [])

    def test_different_causes_do_not_share_a_message_that_is_wrong_for_one_of_them(self):
        where = dict(self.found)
        for code, other in (
                ('download_failed', 'core_failed'), ('recovery_pending', 'system_proxy_failed'), ('tor_running', 'tor_missing'),
                ('tor_not_running', 'tor_missing'), ('openssh_required', 'ssh_auth_failed'), ('host_key_changed', 'ssh_auth_failed'),
                ('ssh_unavailable', 'ssh_auth_failed'), ('no_router', 'carrier_nat'), ('store_busy', 'storage_failed'),
                ('destination_exists', 'storage_failed'), ('wizard_file_newer', 'storage_failed'), ('vault_locked', 'own_proxies_unavailable'),
                ('not_found', 'no_keys'), ('local_only', 'unsupported_type'), ('key_passphrase_required', 'unsupported_type')):
            with self.subTest(code=code):
                self.assertIn(code, where)
                self.assertNotEqual(where[code], where[other])

    def test_a_country_without_a_server_and_a_lost_key_have_words(self):
        from proxy_workbench.unblock.service.jobs import CODES
        where = dict(self.found)
        for code in ('no_server_there', 'no_exit_in_country', 'vault_key_lost', 'unsupported_platform', 'no_subscription', 'cdn_edge_not_verified',
                     'warp_invalid_response', 'warp_storage', 'psiphon_storage', 'transport_failed'):
            with self.subTest(code=code):
                self.assertIn(code, CODES)
                self.assertIn(code, where)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Words(unittest.TestCase):
    setUp, route, until, last = ui.Desktop.setUp, ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def home(self, lang='en', **state):
        self.stub.state.update(auto=dict(asked=True, running=False, steps=[], code=None, network=None, installing=False), options=dict(allow_public=True), **state)
        self.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}')")
        self.page.goto(self.url + '#unblock')
        self.until("document.querySelector('#page-unblock').classList.contains('ob-ready')")

    def test_each_cause_says_its_own_truth(self):
        from playwright.sync_api import expect
        self.home('ru', nodes=[ui.node(1, last=ui.passed(20))])
        message = self.page.locator('#ob-main-message')
        for reply, words, button in (
                (dict(code='no_server_there'), 'В этой стране сейчас нет работающего сервера', 'Сменить страну'),
                (dict(code='recovery_pending'), 'Сначала верните их', 'Вернуть интернет после VPN'),
                (dict(code='system_proxy_failed', reason='recovery_pending'), 'Сначала верните их', 'Вернуть интернет после VPN'),
                (dict(code='port_map_failed', reason='no_home_network'), 'Этот компьютер не в домашней сети', ''),
                (dict(code='port_map_failed', reason='no_router'), 'Роутер не открыл вход', 'Свой безопасный VPN'),
                (dict(code='tor_running'), 'Tor уже запущен', 'Tor'),
                (dict(code='store_locked', reason='store_busy'), 'сейчас меняет другая копия программы', ''),
                (dict(code='storage_failed', reason='store_newer'), 'более новая версия программы', ''),
                (dict(code='vault_key_lost'), 'больше нет ключа от замка', 'Замок для ключей'),
                (dict(code='own_silent'), 'Ваш сервер не отвечает', 'Другой сервер')):
            with self.subTest(reply=reply):
                self.stub.replies['start'] = dict(ok=False, **reply)
                self.stub.replies['auto.start'] = dict(ok=False, **reply)
                self.page.reload()
                self.until("document.querySelector('#page-unblock').classList.contains('ob-ready')")
                self.page.locator('#ob-connect').click()
                expect(message).to_contain_text(words)
                if button:
                    expect(message.get_by_role('button', name=button, exact=True)).to_have_count(1)

    def test_a_download_that_broke_off_offers_the_file_and_nothing_that_cannot_help(self):
        from playwright.sync_api import expect
        self.page.set_viewport_size(dict(width=1366, height=768))
        self.home('ru')
        self.stub.state['core'].update(installed=False)
        self.stub.state['auto'].update(code='download_failed')
        self.page.reload()
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('То, что уже пришло, сохранено')
        for name in ('helps', 'tile-country', 'home-own'):
            expect(self.page.locator('#ob-' + name)).to_be_hidden()
        expect(self.page.locator('#ob-again')).to_be_visible()
        if folder := os.environ.get('SHOTS'):
            self.page.screenshot(path=folder + '/download-failed.png')
        message.get_by_role('button', name='Взять из файла', exact=True).click()
        expect(self.page.locator('#ob-core-file-input')).to_be_visible()
        expect(self.page.locator('#ob-core-file-input')).to_be_focused()

    def go(self, place, lang='en', **state):
        self.home(lang, **state)
        self.page.goto(f'{self.url}?ob={place}#unblock')
        self.until("document.querySelector('#page-unblock').classList.contains('ob-ready')")

    def test_a_second_server_is_used_with_one_press_while_the_first_one_works(self):
        from playwright.sync_api import expect
        self.stub.connected()
        self.go('more-keys', nodes=[ui.node(1, name='Friend', last=ui.passed(20))])
        self.page.locator('#ob-text').fill('hy2://secret@203.0.113.7:443')
        self.page.locator('#ob-add button[type=submit]').click()
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('Servers added: 1')
        expect(message.get_by_role('button', name='My servers', exact=True)).to_be_visible()
        message.get_by_role('button', name='Use it now', exact=True).click()
        expect(message).to_be_empty()
        self.assertEqual(self.last('select')['id'], 'n2')

    def test_the_code_for_the_phone_is_the_one_of_the_server_just_set_up(self):
        from playwright.sync_api import expect
        self.stub.replies['server.install'] = lambda body: self.stub.job('server.install', lambda: self.stub.state['nodes'].append(
            ui.node(700, name='My server')), dict(nodes=1, ids=['n700'], ports=[], outside=None))
        self.go('own', nodes=[ui.node(1, name='Friend', last=ui.passed(20))])
        own = self.page.locator('#ob-own')
        for name, value in dict(host='203.0.113.9', identity='~/.ssh/id_ed25519').items():
            own.locator('#ob-own-' + name).fill(value)
        own.locator('#ob-own-host').press('Enter')
        own.locator('#ob-own-install').click()
        own.locator('#ob-own-message').get_by_role('button', name='Show the code to a phone').click()
        expect(self.page.locator('#ob-phone-key')).to_have_value('n700')

    def test_a_key_of_your_own_is_named_on_the_page_about_the_rented_server(self):
        from playwright.sync_api import expect
        self.go('buy')
        self.page.locator('#ob-buy details', has=self.page.locator('#ob-buy-run')).last.evaluate('fold => { fold.open = true; }')
        self.page.locator('#ob-buy-host').fill('203.0.113.9')
        self.page.locator('#ob-buy-run').click()
        self.page.locator('#ob-buy-message').get_by_role('button', name='I already have an SSH key').click()
        expect(self.page.locator('#ob-own-identity')).to_be_focused()
        expect(self.page.locator('#ob-own-host')).to_have_value('203.0.113.9')

    def test_what_one_kind_of_server_said_goes_away_with_it(self):
        from playwright.sync_api import expect
        self.stub.replies['server.status'] = dict(ok=False, code='plan_not_found')
        self.go('own')
        self.page.locator('#ob-own-status').click()
        expect(self.page.locator('#ob-own-message')).to_contain_text('has not set this server up yet')
        self.page.locator('#ob-own-variant').select_option('strong')
        expect(self.page.locator('#ob-own-message')).to_be_empty()

    def test_the_field_for_an_own_server_is_not_only_for_a_seller(self):
        from playwright.sync_api import expect
        for lang, words, kind in (('en', 'server link', 'Hysteria 2'), ('ru', 'ссылку сервера', 'Hysteria 2')):
            self.go('more-keys', lang)
            expect(self.page.locator('#ob-add label').first).to_contain_text(words)
            self.page.locator('#ob-own-else > summary').click()
            expect(self.page.locator('#ob-own-else')).to_contain_text(kind)


if __name__ == '__main__':
    unittest.main()
