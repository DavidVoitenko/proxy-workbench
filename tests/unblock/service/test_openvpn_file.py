"""An OpenVPN file and a clicked link through the page of the program: a preview, a question, and only then a server."""
import base64
import http.client
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.desktop import link_handler
from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.service import service
from proxy_workbench.web import app as gui
from tests.unblock.nodes import test_openvpn as files

LINK = 'vless://11111111-2222-4333-8444-555555555555@198.51.100.7:443?security=none#My server'


class Page(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.server = gui.make_server(self.data)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.app = self.server.app
        self.app._unblock = self.panel = service.Panel(SimpleNamespace(server=self.server, app=self.app, _quitting=False))
        self.panel.service.manager = runtime._Manager(None, self.data / 'proxy', None, None)
        self.enterContext(mock.patch.object(link_handler, 'WAITING', link_handler.Waiting()))

        def finish():
            self.server.shutdown()
            thread.join(5)
            self.app.close()
            self.server.server_close()
        self.addCleanup(finish)
        self.headers = {
            'Content-Type': 'application/json', 'Origin': f'http://127.0.0.1:{self.server.server_port}',
            'X-Workbench-Request': 'gui', 'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty'}
        self.headers['X-Workbench-Session'] = self.send(None, path='/api/session')['session']

    def send(self, action, path='/api/unblock', **fields):
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=20)
        try:
            conn.request('POST', path, json.dumps({'action': action, **fields} if action else {}), self.headers)
            return json.loads(conn.getresponse().read())
        finally:
            conn.close()

    def finished(self, action, **fields):
        ident, end = self.send(action, **fields)['job'], time.monotonic() + 20
        while time.monotonic() < end:
            row = next(row for row in self.send('state')['jobs'] if row['id'] == ident)
            if row['state'] != 'running':
                return row['result']
            time.sleep(.02)
        raise AssertionError(action)

    def nodes(self):
        return [*self.panel.service.store.nodes(enabled=None)]

    def test_a_file_is_shown_without_keys_and_saved_after_the_answer(self):
        text = files.LOGIN + files.block('tls-crypt', files.STATIC) + 'verify-x509-name x name\n'
        shown = self.send('openvpn.preview', text=text, name='C:\\Users\\me\\Office.ovpn')
        self.assertEqual((shown['ok'], shown['login'], shown['key_password'], shown['notes']), (True, True, False, ['name_not_checked']))
        self.assertEqual({key: shown['servers'][0][key] for key in ('name', 'address', 'method', 'duplicate')}, dict(
            name='Office', address='vpn.example.com:1194', method='OpenVPN + UDP', duplicate=False))
        self.assertNotIn(files.STATIC.split('\n')[1], json.dumps(shown))
        self.assertEqual(self.nodes(), [])
        # An empty password is a question, not a failure, and the file is still there.
        again = self.send('openvpn.add', confirm=shown['confirm'], username='me', password='')
        self.assertEqual((again['added'], again['again']), (0, 'ovpn_login'))
        self.assertFalse(self.send('openvpn.add', confirm=shown['confirm'], username='me', password='x')['ok'])
        done = self.send('openvpn.add', confirm=again['confirm'], username='me', password='pass word')
        self.assertEqual((done['added'], len(done['ids'])), (1, 1))
        node, = self.nodes()
        self.assertEqual((node.kind, node.name, node.options['password']), ('openvpn', 'Office', 'pass word'))
        state = json.dumps(self.send('state'))
        self.assertNotIn('pass word', state)
        self.assertNotIn(self.panel.service.connection.view()['phase'], ('connected', 'starting'))

    def test_a_locked_key_and_files_beside_it(self):
        text = files.HEAD + 'ca ca.crt\ncert me.crt\nkey me.key\n'
        answer = self.send('openvpn.preview', text=text, name='uni.ovpn')
        self.assertEqual((answer['code'], answer['reason']), ('ovpn_files', 'ca'))
        beside = {'ca.crt': files.CA, 'me.crt': files.CERT, 'me.key': files.private(files.KEY, b'word')}
        shown = self.send('openvpn.preview', text=text, name='uni.ovpn', files=beside)
        self.assertTrue(shown['key_password'])
        wrong = self.send('openvpn.add', confirm=shown['confirm'], key_password='other')
        self.assertEqual(wrong['again'], 'ovpn_key_password')
        self.assertEqual(self.send('openvpn.add', confirm=wrong['confirm'], key_password='word')['added'], 1)
        self.assertEqual(self.send('openvpn.preview', text=text, files={'x.exe': 'a'})['code'], 'ovpn_beside')
        shown = self.send('openvpn.preview', text=files.FILE, name='uni.ovpn')
        done = self.send('openvpn.add', confirm=shown['confirm'])
        self.assertEqual((done['added'], done['duplicates']), (0, 1))       # The same server, however its key was kept.
        self.assertTrue(self.send('openvpn.preview', text=files.FILE)['servers'][0]['duplicate'])

    def test_every_refusal_has_a_code_of_its_own(self):
        for line, code, reason in (('up x', 'ovpn_script', None), ('dev tap', 'ovpn_tap', None), ('secret x', 'ovpn_static_key', None),
                                   ('fragment 1300', 'ovpn_setting', 'fragment')):
            answer = self.send('openvpn.preview', text=files.FILE + line + '\n', name='a.ovpn')
            self.assertEqual((answer['ok'], answer['code'], answer.get('reason')), (False, code, reason))
        self.assertEqual(self.send('openvpn.preview', text='')['code'], 'empty_file')
        shown = self.send('openvpn.preview', text=files.FILE, name='a.ovpn')
        self.send('openvpn.preview', text='bad')            # A new file takes the place of the one before, also a wrong one.
        self.assertEqual(self.send('openvpn.add', confirm=shown['confirm'])['code'], 'confirm_expired')
        self.assertEqual(self.nodes(), [])

    def test_of_several_places_the_one_that_answers_is_taken(self):
        text = files.FILE.replace('remote vpn.example.com 1194\n', 'remote one.example 1194\nremote one.example 443 tcp\nremote two.example 443 tcp\n')
        shown = self.send('openvpn.preview', text=text, name='a.ovpn')
        ids = self.send('openvpn.add', confirm=shown['confirm'])['ids']
        self.assertEqual(len(ids), 3)
        for answers, chosen in (((False, True, True), 1), ((False, False, False), 0)):
            asked = []

            def check(_data, nodes, *, want, on_result, timeout, cancelled, **_options):
                for node, ok in zip(nodes, answers, strict=True):
                    asked.append((node.server, node.port))
                    on_result(controller.Result(node, 5) if ok else controller.Result(node, code='timeout'))
                    if ok and want == 1:
                        break
            with mock.patch.object(controller, 'check', check):
                self.assertEqual(self.finished('servers.first', ids=ids)['id'], ids[chosen])
            self.assertEqual(asked[0], ('one.example', 1194))           # In the order of the file, and no more than needed.
            self.assertEqual(len(asked), 2 if chosen else 3)
        with mock.patch.object(controller, 'check', side_effect=AssertionError('there is nothing to choose')):
            self.assertEqual(self.finished('servers.first', ids=ids[1:2])['id'], ids[1])
        self.assertEqual(self.send('servers.first', ids=[123])['code'], 'invalid_request')

    def test_a_pasted_file_that_needs_an_answer_says_so(self):
        self.assertEqual(self.send('add', text=files.FILE)['added'], 1)
        self.assertEqual(self.send('add', text=files.LOGIN)['code'], 'ovpn_login')
        self.assertEqual(self.send('add', text=files.FILE + 'up x\n')['code'], 'ovpn_script')

    def test_a_clicked_link_is_a_question(self):
        self.assertIsNone(self.send('state')['tools']['links']['waiting'])
        self.assertEqual(self.send('link.preview')['code'], 'link_gone')
        link_handler.WAITING.put(LINK, told=False)
        state = self.send('state')
        self.assertEqual(state['tools']['links']['waiting'], dict(id=1, open=True))
        self.assertNotIn('198.51.100.7', json.dumps(state))
        shown = self.send('link.preview')
        self.assertEqual((shown['count'], shown['servers'][0]['name'], shown['servers'][0]['address']),
                         (1, 'My server', '198.51.100.7:443'))
        self.assertNotIn('11111111', json.dumps(shown))
        self.assertEqual((self.nodes(), self.send('link.preview')['code']), ([], 'link_gone'))
        self.assertEqual(self.send('link.add', confirm=shown['confirm'])['added'], 1)
        self.assertEqual(self.nodes()[0].server, '198.51.100.7')
        for bad, code in (('trojan://a.example:443', 'invalid_credentials'), ('vpn://AAAA', 'invalid_link')):
            link_handler.WAITING.put(bad, told=True)
            self.assertEqual(self.send('link.preview')['code'], code)
        link_handler.WAITING.put(LINK, told=True)
        shown = self.send('link.preview')
        self.send('link.cancel', confirm=shown['confirm'])
        self.assertEqual(self.send('link.add', confirm=shown['confirm'])['code'], 'confirm_expired')

    def test_the_switch(self):
        now = self.send('links.status')
        self.assertEqual((now['ok'], now['on'], now['schemes'][:2]), (True, False, ['vless', 'vmess']))
        with mock.patch.object(link_handler, 'turn') as turn, mock.patch(
                'proxy_workbench.unblock.service.incoming.open_link._layout', return_value='here'), \
                mock.patch.object(link_handler, 'status', return_value=dict(on=True)):
            self.assertTrue(self.send('links.turn', on=True)['on'])
            turn.side_effect = OSError
            self.assertEqual(self.send('links.turn', on=False)['code'], 'links_not_changed')
        turn.assert_called_with('here', False)

    def test_layout_prefers_host_layout_and_resolves_symlinked_data(self):
        from proxy_workbench.desktop import host as desktop
        from proxy_workbench.unblock.service.incoming import open_link
        host_layout = SimpleNamespace(data=self.data)
        old_host = self.panel.host
        self.panel.host = SimpleNamespace(layout=host_layout)
        try:
            self.assertIs(open_link._layout(self.panel.service), host_layout)
        finally:
            self.panel.host = old_host
        alias = self.data.parent / (self.data.name + '-link')
        alias.symlink_to(self.data)
        self.addCleanup(alias.unlink)
        resolved = desktop.Layout(self.data, self.data, self.data, 'per-user', self.data, '')
        fake_service = SimpleNamespace(application=self.app, data=alias)
        with mock.patch.object(desktop, 'resolve_layout', return_value=resolved):
            self.assertIs(open_link._layout(fake_service), resolved)

    def test_static_file_input_and_walkthrough_guards(self):
        root = Path(__file__).resolve().parents[3]
        index = (root / 'proxy_workbench/ui/index.html').read_text(encoding='utf-8')
        self.assertIn('id="ob-wg-conf-file" class="ob-sr" accept=".conf,.ovpn,.crt,.cer,.pem,.key,.ca,.txt,.auth,.ta" multiple', index)
        game_js = (root / 'frontend/app/game-ui.js').read_text(encoding='utf-8')
        self.assertIn("const tile = $('ob-ways-game');", game_js)
        self.assertIn('if (tile) tile.hidden = !supported;', game_js)
        home_exit_js = (root / 'frontend/app/home-exit.js').read_text(encoding='utf-8')
        self.assertIn('const point = home.meeting?.host ? home.meeting : null', home_exit_js)
        self.assertIn('tools().homeexit?.meeting?.host', home_exit_js)
        family_js = (root / 'frontend/app/family.js').read_text(encoding='utf-8')
        self.assertIn('const point = meeting?.host ? meeting : null;', family_js)


if __name__ == '__main__':
    unittest.main()
