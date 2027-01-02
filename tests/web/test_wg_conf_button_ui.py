"""Browser tests for the "I have a .conf or .ovpn file" button on the Internet tab."""
from __future__ import annotations

import base64
import os
from pathlib import Path
import tempfile
import time
import unittest

from tests.unblock.servers import test_unblock_ui as base

PRIV_KEY = base64.b64encode(bytes(range(1, 33))).decode()
PUB_KEY = base64.b64encode(bytes(range(33, 65))).decode()
PSK_KEY = base64.b64encode(bytes(range(65, 97))).decode()

WG_CONF = f"""[Interface]
PrivateKey = {PRIV_KEY}
Address = 10.7.0.2/32
DNS = 1.1.1.1

[Peer]
PublicKey = {PUB_KEY}
PresharedKey = {PSK_KEY}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = 198.51.100.10:51820
"""


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WireGuardConfButtonTests(unittest.TestCase):
    route, last = base.Desktop.route, base.Desktop.last

    def setUp(self):
        base.Desktop.setUp(self)
        self.stub.state.update(
            nodes=[],
            capabilities=dict(device=True),
            core=dict(installed=True, version='1.0', platform='linux-amd64', download_bytes=0),
            options=dict(allow_public=False, hide_address=False, kill_switch=False, device=False,
                         system_proxy=True, mode='all', country='', shield='one'),
            auto=dict(asked=False, running=False, steps=[], code=None, network=None, installing=False),
        )
        self.stub.replies['wireguard.preview'] = lambda body: dict(
            ok=True,
            confirm='tok-1',
            kind='wireguard',
            servers=[dict(
                name='home-nl',
                server='198.51.100.10',
                port=51820,
                address='198.51.100.10:51820',
                country='NL',
                amnezia=False,
                duplicate=False,
            )],
            skipped=[],
        )
        def add_reply(body):
            if not any(n['id'] == 'wg00000000000001' for n in self.stub.state['nodes']):
                self.stub.state['nodes'].append(
                    base.node(1, id='wg00000000000001', name='home-nl', kind='wireguard',
                              server='198.51.100.10', port=51820, source='personal', country='NL')
                )
            return dict(ok=True, added=1, duplicates=0, ids=['wg00000000000001'])
        self.stub.replies['wireguard.add'] = add_reply
        self.stub.replies['wireguard.cancel'] = dict(ok=True)
        self.stub.replies['select'] = dict(ok=True)
        self.stub.replies['start'] = dict(ok=True)

    def until(self, condition, timeout=30):
        deadline = time.monotonic() + timeout
        while not self.page.evaluate(condition):
            self.assertLess(time.monotonic(), deadline, condition)
            self.page.wait_for_timeout(100)

    def wait_action(self, action, timeout=30):
        deadline = time.monotonic() + timeout
        while action not in self.stub.actions():
            self.assertLess(time.monotonic(), deadline, f'waiting for {action}; got {self.stub.actions()}')
            self.page.wait_for_timeout(100)

    def _open_lang(self, lang='en'):
        self.page.goto('about:blank')
        self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}'); }} catch {{}}")
        self.page.goto(self.url + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.page.locator('#ob-home-conf').wait_for(state='visible')

    def test_choose_file_preview_and_connect_en_and_ru(self):
        from playwright.sync_api import expect
        for lang, btn_text, country_word in (('en', 'I have a .conf or .ovpn file', 'Netherlands'), ('ru', 'Есть файл .conf или .ovpn', 'Нидерланды')):
            with self.subTest(lang=lang):
                self.stub.calls.clear()
                self._open_lang(lang)
                btn = self.page.locator('#ob-home-conf')
                expect(btn).to_have_text(btn_text)
                btn.click()
                expect(self.page.locator('#ob-wg-conf')).to_be_visible()

                with tempfile.NamedTemporaryFile('w', suffix='.conf', delete=False, encoding='utf-8') as f:
                    f.write(WG_CONF)
                    path = Path(f.name)
                try:
                    self.page.locator('#ob-wg-conf-file').set_input_files(str(path))
                finally:
                    path.unlink(missing_ok=True)

                preview = self.page.locator('#ob-wg-conf-preview')
                expect(preview).to_be_visible()
                expect(preview).to_contain_text(country_word)
                expect(preview).to_contain_text('198.51.100.10:51820')
                expect(preview).to_contain_text('WireGuard')
                # Keys must never appear anywhere in the DOM.
                html = self.page.content()
                for secret in (PRIV_KEY, PUB_KEY, PSK_KEY):
                    self.assertNotIn(secret, html)
                # Preview alone must not save or start.
                self.assertIn('wireguard.preview', self.stub.actions())
                self.assertNotIn('wireguard.add', self.stub.actions())
                self.assertNotIn('start', self.stub.actions())

                # Connecting uses add -> select -> start.
                self.page.locator('#ob-wg-conf-connect').click()
                self.until("document.querySelector('#ob-panel').open === false")
                self.wait_action('start')
                actions = self.stub.actions()
                self.assertIn('wireguard.add', actions)
                self.assertIn('select', actions)
                self.assertEqual(self.last('select')['id'], 'wg00000000000001')
                self.assertIn('start', actions)
                self.assertEqual(self.last('start')['country'], '')
                self.assertEqual(self.last('start')['strategy'], 'manual')

    def test_drag_and_drop_and_add_only(self):
        from playwright.sync_api import expect
        self._open_lang('ru')
        self.page.locator('#ob-home-conf').click()
        self.page.evaluate("""text => {
            const dt = new DataTransfer();
            dt.items.add(new File([text], 'berlin.conf', {type: 'text/plain'}));
            const drop = document.querySelector('#ob-wg-conf-drop');
            drop.dispatchEvent(new DragEvent('dragover', {bubbles: true, cancelable: true, dataTransfer: dt}));
            drop.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
        }""", WG_CONF)
        preview = self.page.locator('#ob-wg-conf-preview')
        expect(preview).to_be_visible()
        expect(preview).to_contain_text('198.51.100.10:51820')
        self.page.locator('#ob-wg-conf-add-only').click()
        expect(self.page.locator('#ob-wg-conf-message')).to_contain_text('1')
        self.assertIn('wireguard.add', self.stub.actions())
        self.assertNotIn('start', self.stub.actions())

    def test_errors_are_explained_in_plain_words_without_keys(self):
        from playwright.sync_api import expect
        self._open_lang('ru')
        self.page.locator('#ob-home-conf').click()

        # Wrong extension rejected on client.
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'notes.txt', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        msg = self.page.locator('#ob-wg-conf-message')
        expect(msg).to_contain_text('.conf')
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_hidden()

        # Empty file rejected on client.
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'empty.conf', 'mimeType': 'text/plain', 'buffer': b''}
        )
        expect(msg).to_contain_text('пуст')

        # Multiple files dropped on the drop zone rejected on client.
        self.page.evaluate("""text => {
            const dt = new DataTransfer();
            dt.items.add(new File([text], 'a.conf', {type: 'text/plain'}));
            dt.items.add(new File([text], 'b.conf', {type: 'text/plain'}));
            const drop = document.querySelector('#ob-wg-conf-drop');
            drop.dispatchEvent(new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: dt}));
        }""", WG_CONF)
        expect(msg).to_contain_text('только один')

        # Backend validation error codes show plain Russian words.
        for code, expected in (
            ('wg_missing_peer', '[Peer]'),
            ('invalid_private_key', 'PrivateKey'),
            ('wg_missing_endpoint', 'Endpoint'),
        ):
            self.stub.replies['wireguard.preview'] = dict(ok=False, code=code)
            self.page.locator('#ob-wg-conf-file').set_input_files(
                {'name': 'broken.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
            )
            expect(msg).to_contain_text(expected)
            for secret in (PRIV_KEY, PUB_KEY, PSK_KEY):
                self.assertNotIn(secret, self.page.content())

    def test_shield_on_does_not_call_select_on_connect(self):
        from playwright.sync_api import expect
        self.stub.state['options']['shield'] = 'two'
        self._open_lang('en')
        self.page.locator('#ob-home-conf').click()
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'server.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_visible()
        self.page.locator('#ob-wg-conf-connect').click()
        self.until("document.querySelector('#ob-panel').open === false")
        self.wait_action('start')
        actions = self.stub.actions()
        self.assertIn('wireguard.add', actions)
        self.assertNotIn('select', actions)
        self.assertIn('start', actions)

    def test_while_two_servers_protect_the_button_says_that_it_only_adds(self):
        from playwright.sync_api import expect
        self.stub.state['options']['shield'] = 'two'
        self.stub.state['nodes'] = [dict(id='n1', name='Mine', kind='vless', server='192.0.2.1', port=443, transport='tcp', security='reality',
                                         sni=None, source='personal', subscription=None, enabled=True, last=None)]
        self.stub.connected()
        self._open_lang('en')
        self.page.locator('#ob-home-conf').click()
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'server.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        button = self.page.locator('#ob-wg-conf-connect')
        expect(button).to_have_text('Add')
        expect(self.page.locator('#ob-wg-conf-add-only')).to_be_hidden()
        button.click()
        self.wait_action('wireguard.add')
        expect(self.page.locator('#ob-wg-conf-message')).to_contain_text('added')
        self.assertFalse({'start', 'select'} & set(self.stub.actions()))

    def test_unknown_country_is_shown_honestly(self):
        from playwright.sync_api import expect
        self.stub.replies['wireguard.preview'] = dict(
            ok=True,
            confirm='tok-2',
            kind='wireguard',
            servers=[dict(
                name='my-node',
                server='198.51.100.10',
                port=51820,
                address='198.51.100.10:51820',
                country=None,
                amnezia=False,
                duplicate=False,
            )],
            skipped=[],
        )
        self._open_lang('ru')
        self.page.locator('#ob-home-conf').click()
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'my-node.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        expect(self.page.locator('#ob-wg-conf-preview')).to_contain_text('Не определена без сети')

    def test_button_hides_when_service_stops_answering(self):
        from playwright.sync_api import expect
        self._open_lang('ru')
        expect(self.page.locator('#ob-home-conf')).to_be_visible()
        self.stub.replies['state'] = dict(ok=False, code='unavailable')
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(self.page.locator('#ob-home-conf')).to_be_hidden()

    def test_utf16_le_conf_file_decodes_and_connects(self):
        from playwright.sync_api import expect
        self._open_lang('ru')
        self.page.locator('#ob-home-conf').click()
        raw_utf16 = ('\ufeff' + WG_CONF).encode('utf-16-le')
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'windows.conf', 'mimeType': 'text/plain', 'buffer': raw_utf16}
        )
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_visible()
        # Drop zone is hidden during preview so primary actions stay front and center.
        expect(self.page.locator('#ob-wg-conf-drop')).to_be_hidden()
        preview_call = self.last('wireguard.preview')
        self.assertIn('[Interface]', preview_call['text'])
        self.assertIn('[Peer]', preview_call['text'])
        self.assertNotIn('\x00', preview_call['text'])

    def test_multi_peer_selects_first_and_switches_running_session(self):
        from playwright.sync_api import expect
        self.stub.replies['wireguard.preview'] = dict(
            ok=True,
            confirm='tok-multi',
            kind='wireguard',
            servers=[
                dict(name='peer-1', server='198.51.100.11', port=51820, address='198.51.100.11:51820',
                     country='NL', amnezia=False, duplicate=False),
                dict(name='peer-2', server='203.0.113.22', port=51822, address='203.0.113.22:51822',
                     country='DE', amnezia=False, duplicate=False),
            ],
            skipped=[],
        )
        self.stub.replies['wireguard.add'] = dict(
            ok=True, added=2, duplicates=0, ids=['wg00000000000001', 'wg00000000000002']
        )
        self.stub.state['nodes'] = [
            base.node(1, id='wg00000000000001', name='peer-1', kind='wireguard', server='198.51.100.11', port=51820, source='personal', country='NL'),
            base.node(2, id='wg00000000000002', name='peer-2', kind='wireguard', server='203.0.113.22', port=51822, source='personal', country='DE'),
        ]
        self.stub.state['session'].update(running=True, phase='connected', way='key', sites='connection',
                                          port=17890, current=dict(id='old', name='Old', country='FR', source='personal'))
        self._open_lang('en')
        self.page.locator('#ob-home-conf').click()
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'multi.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        expect(self.page.locator('#ob-wg-conf-preview')).to_contain_text('Servers in file: 2')
        self.page.locator('#ob-wg-conf-connect').click()
        self.until("document.querySelector('#ob-panel').open === false")
        self.wait_action('start')
        self.assertEqual(self.last('select')['id'], 'wg00000000000001')
        self.assertEqual(self.last('start')['strategy'], 'manual')
        self.assertEqual(self.last('start')['country'], '')

    def test_expired_confirm_clears_preview_and_restores_drop_zone(self):
        from playwright.sync_api import expect
        self._open_lang('ru')
        self.page.locator('#ob-home-conf').click()
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'server.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_visible()
        self.stub.replies['wireguard.add'] = dict(ok=False, code='confirm_expired')
        self.page.locator('#ob-wg-conf-connect').click()
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_hidden()
        expect(self.page.locator('#ob-wg-conf-drop')).to_be_visible()
        expect(self.page.locator('#ob-wg-conf-message')).to_be_visible()

    def test_not_conf_exit_link_close_clears_and_hint_mentions_owner(self):
        from playwright.sync_api import expect
        self._open_lang('ru')
        self.page.locator('#ob-home-conf').click()
        expect(self.page.locator('#ob-wg-conf')).to_contain_text('Владелец этого сервера увидит, какие сайты вы открываете')

        # wg_not_conf offers a 1-click button to paste a key/proxy link.
        self.stub.replies['wireguard.preview'] = dict(ok=False, code='wg_not_conf')
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'notes.conf', 'mimeType': 'text/plain', 'buffer': b'vless://example'}
        )
        msg = self.page.locator('#ob-wg-conf-message')
        expect(msg).to_contain_text('[Interface]')
        exit_btn = msg.get_by_role('button', name='У меня есть свой прокси')
        expect(exit_btn).to_be_visible()
        exit_btn.click()
        expect(self.page.locator('#ob-more-keys')).to_be_visible()

        # Re-open, load valid preview, close dialog, reopen: stale preview must be gone.
        self.page.keyboard.press('Escape')
        self.until("document.querySelector('#ob-panel').open === false")
        self.stub.replies['wireguard.preview'] = dict(
            ok=True, confirm='tok-close', kind='wireguard',
            servers=[dict(name='home-nl', server='198.51.100.10', port=51820,
                          address='198.51.100.10:51820', country='NL', amnezia=False, duplicate=False)],
            skipped=[],
        )
        self.page.locator('#ob-home-conf').click()
        self.page.locator('#ob-wg-conf-file').set_input_files(
            {'name': 'home-nl.conf', 'mimeType': 'text/plain', 'buffer': WG_CONF.encode()}
        )
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_visible()
        self.page.keyboard.press('Escape')
        self.until("document.querySelector('#ob-panel').open === false")
        self.wait_action('wireguard.cancel')
        self.assertEqual(self.last('wireguard.cancel').get('confirm'), 'tok-close')
        self.page.locator('#ob-home-conf').click()
        expect(self.page.locator('#ob-wg-conf-preview')).to_be_hidden()
        expect(self.page.locator('#ob-wg-conf-drop')).to_be_visible()


if __name__ == '__main__':
    unittest.main()
