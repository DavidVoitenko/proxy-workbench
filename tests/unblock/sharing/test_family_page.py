"""The members of a shared server on a phone or tablet, and finds that a phone gives to a computer. Loopback only."""
import asyncio
import base64
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import ssl
import threading
from unittest import mock
import unittest

from proxy_workbench.gateway import lan
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service.tools import Tool
from proxy_workbench.unblock.sharing import family_lan, family_page, family_words, friend, share_page
from tests.support import web_support
from tests.unblock.service import test_unblock_service as fixture
from tests.unblock.sharing.test_family import item

ROOT = Path(__file__).resolve().parents[3]
PLACE = '127.0.0.1', lan.Interface('en0', '127.0.0.0/24', (1,))


class Members(fixture.Case):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(family_lan, '_place', return_value=PLACE))
        self.enterContext(mock.patch.object(lan, 'interfaces', return_value=dict([PLACE])))
        self.sharing = self.service.friend()
        self.guest = self.sharing.add_guest('Grandma', friend.Limits(mb_per_day=500, days=10, devices=1, mbit=7))
        self.sharing.settings = friend.Settings()

    def run_sharing(self):
        self.sharing._stack = object()          # Stands in for the router and the core, which are not started here.
        self.addCleanup(setattr, self.sharing, '_stack', None)

        async def close():
            pass
        self.service.tools['sharing'] = Tool(self.sharing.state, close)
        self.addCleanup(self.service.tools.pop, 'sharing', None)

    def ask(self, page, method, path, body=None):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        host = page['address'].removeprefix('https://')
        line = http.client.HTTPSConnection(host, context=context, timeout=10)
        try:
            line.request(method, path, body and json.dumps(body), {'Content-Type': 'application/json'} if body else {})
            reply = line.getresponse()
            data = reply.read()
            return reply.status, json.loads(data) if reply.getheader('Content-Type') == 'application/json' and data else data
        finally:
            line.close()

    def test_one_device_sees_changes_and_takes_back_limits(self):
        self.assertEqual(self.act('family.members', consent=True)['code'], 'not_running')
        self.run_sharing()
        self.assertFalse(self.act('family.members')['ok'])
        self.assertNotIn('members', self.service.tools)
        page = self.ok('family.members', consent=True)
        self.addCleanup(self.act, 'family.members_stop')
        self.assertTrue(page['url'].startswith(page['address'] + '/#') and '<svg' in page['qr_svg'])
        state = json.dumps(self.ok('state'))
        self.assertNotIn(page['code'], state)
        for path in ('/', '/page.css', '/page.js'):
            status, body = self.ask(page, 'GET', path)
            self.assertEqual(status, 200)
            self.assertNotIn(b'Grandma', body)          # The page itself holds nothing private.
        self.assertEqual(self.ask(page, 'GET', '/f/x/0/y')[0], 404)
        retry = 'r' * 24
        self.assertEqual(self.ask(page, 'POST', '/open', dict(code='WRONG-WRONG', retry=retry)), (403, {'code': 'wrong_code'}))
        status, seen = self.ask(page, 'POST', '/open', dict(code=page['code'], retry=retry))
        self.assertEqual(status, 200)
        row, = seen['guests']
        self.assertEqual((row['name'], row['limits'], row['undo']), ('Grandma', dict(mb=500, days=10, devices=1), False))
        self.assertNotRegex(json.dumps(seen), r'://|uuid|password|address')
        self.assertEqual(self.ask(page, 'POST', '/open', dict(code=page['code'], retry='x' * 24))[1], {'code': 'already_used'})
        before = dict(self.sharing.guests[self.guest])
        change = dict(token=seen['token'], guest=self.guest, mb='900', days='30', devices='2')
        for wrong in (dict(token='x' * 32), dict(mb='-1'), dict(mb='9' * 9), dict(days='0'), dict(guest='nobody')):
            self.assertEqual(self.ask(page, 'POST', '/limits', {**change, **wrong})[0], 403)
        self.assertEqual(self.sharing.guests[self.guest], before)
        changed = self.ask(page, 'POST', '/limits', change)[1]['guests'][0]
        self.assertEqual((changed['limits'], changed['undo']), (dict(mb=900, days=30, devices=2), True))
        self.assertEqual(self.sharing.guests[self.guest]['limits'].mbit, 7)     # The speed is not on the page.
        back = self.ask(page, 'POST', '/undo', dict(token=seen['token'], guest=self.guest))[1]['guests'][0]
        self.assertEqual((back['limits'], back['expires'], back['undo']), (row['limits'], row['expires'], False))
        self.assertEqual(self.ask(page, 'POST', '/undo', dict(token=seen['token'], guest=self.guest))[1], {'code': 'nothing_to_restore'})
        self.assertEqual(self.ask(page, 'POST', '/done', dict(token=seen['token']))[1], {'closed': True})

    def test_it_ends_with_a_press_and_with_the_shared_internet(self):
        self.run_sharing()
        page = self.ok('family.members', consent=True)
        self.ok('family.members_stop')
        self.assertNotIn('members', self.service.tools)
        with self.assertRaises(OSError):
            self.ask(page, 'GET', '/')
        self.ok('family.members', consent=True)
        tool = self.service.tools['members']
        self.assertTrue(tool.view()['running'])
        del self.service.tools['sharing']
        tool.refresh()
        for _ in range(100):
            if 'members' not in self.service.tools:
                break
            threading.Event().wait(.05)
        self.assertNotIn('members', self.service.tools)

    def test_a_page_of_keys_still_needs_something_to_give(self):
        with self.assertRaises(UnblockError):
            share_page.SharePage(host='127.0.0.1', network='127.0.0.0/24')

    def test_actions_are_registered_by_service_actions(self):
        import subprocess
        import sys
        code = ("import proxy_workbench.unblock.service.actions; "
                "from proxy_workbench.unblock.service.jobs import ACTIONS; "
                "assert 'family.members' in ACTIONS and 'family.members_stop' in ACTIONS")
        subprocess.run([sys.executable, '-c', code], check=True, cwd=ROOT)

    def test_page_never_stays_open_past_fifteen_minutes(self):
        self.run_sharing()
        now = [1000.0]
        page = family_page.MembersPage(self.sharing, host='127.0.0.1', network='127.0.0.0/24', clock=lambda: now[0])
        page.start()
        self.addCleanup(page.close)
        now[0] += family_page.MINUTES * 60 - 10
        seen = page._open(page.code, 'r' * 24, '127.0.0.1')
        self.assertLessEqual(page.status()['seconds'], 10)
        now[0] += 11
        with self.assertRaises(UnblockError) as caught:
            page.members(seen['token'], '127.0.0.1')
        self.assertEqual(caught.exception.code, 'expired')

    def test_limits_and_undo_refuse_when_sharing_stopped(self):
        self.run_sharing()
        page = self.ok('family.members', consent=True)
        self.addCleanup(self.act, 'family.members_stop')
        status, seen = self.ask(page, 'POST', '/open', dict(code=page['code'], retry='r' * 24))
        self.assertEqual(status, 200)
        before = dict(self.sharing.guests[self.guest])
        self.sharing._stack = None
        self.assertEqual(self.ask(page, 'POST', '/limits', dict(token=seen['token'], guest=self.guest,
                                                                mb='900', days='30', devices='2')),
                         (403, {'code': 'not_running'}))
        self.assertEqual(self.ask(page, 'POST', '/undo', dict(token=seen['token'], guest=self.guest)),
                         (403, {'code': 'not_running'}))
        self.assertEqual(self.sharing.guests[self.guest], before)


class Words(unittest.TestCase):
    def test_the_copies_say_what_the_interface_says(self):
        tool = run_path(str(ROOT / 'packaging' / 'family_words.py'))
        old = [path.name for path, text in tool['outputs']().items() if path.read_text(encoding='utf-8') != text]
        self.assertFalse(old, 'Run python packaging/family_words.py --write')

    def test_every_word_of_the_page_exists_in_24_languages(self):
        used = set(re.findall(r'\bsay\.(\w+)', family_page._SCRIPT)) | {'mb', 'days', 'devices'}
        self.assertEqual(len(family_words.WORDS), 24)
        for language, words in family_words.WORDS.items():
            self.assertEqual(set(words), used, language)

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_script_is_valid(self):
        web_support.node_ok('new Function(' + json.dumps(family_page._SCRIPT) + ');')

    def test_code_input_is_ltr_and_empty_state_and_done_cleanup_exist(self):
        self.assertIn('id="code" dir="ltr"', family_page._PAGE)
        self.assertIn('min(17rem, 100%)', family_page._STYLE)
        self.assertIn('say.empty', family_page._SCRIPT)
        self.assertIn("memory.remove('code')", family_page._SCRIPT)


class FromPhone(fixture.Case):
    """`FamilyFinds.java` cannot run here, so a small server repeats what its page answers."""

    KEY, PATH = b'k' * 16, 'abcdefgh2345'

    def setUp(self):
        super().setUp()
        self.service.network = lambda: 'test'
        self.enterContext(mock.patch.object(family_lan, '_place', return_value=PLACE))
        self.enterContext(mock.patch.object(lan, 'interfaces', return_value=dict([PLACE])))
        self.enterContext(mock.patch.object(share_page, '_is_home', side_effect=lambda host: host == PLACE[0]))
        self.service.private.set(options=dict(allow_public=True))
        self.nodes = [item(public=True), item('second.example.org', True)]

    def serve(self, nodes, key=KEY):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        rows = [node.outbound() for node in nodes]
        nonce = os.urandom(12)
        body = nonce + AESGCM(key).encrypt(nonce, json.dumps(dict(pwbpool=2, nodes=rows, public=list(range(len(rows))))).encode(),
                                           b'proxy-workbench/finds/v2')
        path, taken = f'/{self.PATH}/finds.bin', []

        class Page(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_GET(self):
                good = self.path == path and not taken
                taken.append(self.path)
                self.send_response(200 if good else 404)
                self.send_header('Content-Length', str(len(body) if good else 0))
                self.send_header('Connection', 'close')
                self.end_headers()
                if good:
                    self.wfile.write(body)
        server = ThreadingHTTPServer((PLACE[0], 0), Page)
        threading.Thread(target=server.serve_forever, args=(.05,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        data = bytes([127, 0, 0, 1]) + server.server_port.to_bytes(2, 'big') + self.PATH.encode() + self.KEY
        return 'PW2-' + base64.urlsafe_b64encode(data).decode().rstrip('=')

    def test_a_computer_takes_the_finds_of_a_phone_once_with_a_review_and_a_way_back(self):
        code = self.serve(self.nodes)
        self.assertEqual(len(code), 50)
        self.assertFalse(self.act('family.receive', code=code)['ok'])
        shown = self.ok('family.receive', code=code, consent=True)
        self.assertTrue(shown['public'])
        self.assertEqual([row['server'] for row in shown['servers']], [node.server for node in self.nodes])
        self.assertFalse(self.service.store.nodes())
        applied = self.ok('family.apply', confirm=shown['confirm'])
        self.assertEqual({node.source for node in self.service.store.nodes()}, {'public'})
        self.ok('family.undo', confirm=applied['undo'])
        self.assertFalse(self.service.store.nodes())
        self.assertEqual(self.act('family.receive', code=code, consent=True)['code'], 'wrong_code')

    def test_what_a_computer_cannot_use_is_left_out_or_refused(self):
        self.assertEqual(self.act('family.receive', code=self.serve(self.nodes, b'x' * 16), consent=True)['code'], 'invalid_reply')
        home = self.nodes[0].replace(server='192.168.1.1')
        shown = self.ok('family.receive', code=self.serve([home, self.nodes[1]]), consent=True)
        self.assertEqual([row['server'] for row in shown['servers']], ['second.example.org'])
        self.assertEqual(self.act('family.receive', code=self.serve([home]), consent=True)['code'], 'nothing_to_share')

    def test_protection_and_the_code_come_before_any_connection(self):
        code = self.serve(self.nodes)
        with mock.patch.object(asyncio, 'open_connection') as connect:
            for wrong in ('PW2-', 'PW2-' + 'A' * 46, code[:-4]):
                self.assertFalse(self.act('family.receive', code=wrong, consent=True)['ok'])
            for option in ({'kill_switch': True}, {'shield': 'sealed'}):
                self.service.private.set(options=dict(allow_public=True, **option))
                self.assertEqual(self.act('family.receive', code=code, consent=True)['code'], 'shield_on')
            self.service.private.set(options=dict(allow_public=False))
            self.assertEqual(self.act('family.receive', code=code, consent=True)['code'], 'public_nodes_need_consent')
            connect.assert_not_called()

    def test_both_sides_name_the_same_format(self):
        java = (ROOT / 'native/android-vpn/src/servers/FamilyFinds.java').read_text(encoding='utf-8')
        for part in ('"proxy-workbench/finds/v2"', 'PW1-[A-Za-z0-9_-]{66}|PW2-[A-Za-z0-9_-]{46}', '"finds.bin"', '"/open HTTP/1.0'):
            self.assertIn(part.strip('"') if part.startswith('"/') else part, java)
        self.assertIn(f'MOST = {family_lan.MAX_FINDS};', java)
        self.assertIn(f'LIMIT_MS = {family_lan.MINUTES} * 60_000L', java)


if __name__ == '__main__':
    unittest.main()
