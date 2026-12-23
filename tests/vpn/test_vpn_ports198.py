"""Loopback acceptance of the VPN gateway and supervised core with disposable credentials."""
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.controller import Peer
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_vpn_private_port194 as private
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_two_hop185 import add


LOCAL = '127.0.0.1'
CONNECT = '/api/personal/connect'
ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'


def pair(client):
    with client.makefile('rb') as wire:
        return wire.read(2)


def socks_auth(client, password):
    client.sendall(b'\x05\x02\x00\x02')
    if pair(client) != b'\x05\x02':
        raise AssertionError('SOCKS5 password method required')
    client.sendall(b'\x01\x09workbench' + bytes([len(password)]) + password.encode('ascii'))
    return pair(client)


class Gateway(unittest.TestCase):
    setUp = private.Protected.setUp
    send = private.Protected.send
    connect = private.Protected.connect
    stop = private.Protected.stop

    def legacy(self, **options):
        request = dict(ids=[self.access['id']], confirm=True, **options)
        self.assertEqual(self.client.post(CONNECT, json=request).status_code, 200)
        return self.desk.listener

    def test_replace_only_the_reviewed_listener_after_validating_selection(self):
        old = self.legacy()
        review = self.send(dict(action='status'))['replace_port']
        self.assertRegex(review, r'^[0-9a-f]{32}$')
        self.send(self.start, 409)
        for key in [True, None, '123']:
            self.send(dict(self.start, replace_port=key), 400)
        request = dict(self.start, replace_port=review)
        self.send(dict(request, selection=[dict(self.access, revision=999)]), 400)
        self.assertIs(self.desk.listener, old)
        self.assertEqual(self.client.post('/api/personal/disconnect', json={}).status_code, 200)
        self.send(request, 409)
        second = self.legacy()
        self.send(request, 409)
        self.assertIs(self.desk.listener, second)
        review = self.send(dict(action='status'))['replace_port']
        current = self.connect(dict(port=second.port))
        current.sendall(b'\x05\x01\x00')
        self.assertEqual(pair(current), b'\x05\x00')
        info = self.send(dict(self.start, replace_port=review))
        self.assertFalse(second.thread.is_alive())
        self.assertEqual(current.recv(1), b'')
        if second.port != info['port']:
            with self.assertRaises(OSError):
                self.connect(dict(port=second.port))
        self.assertNotIn('replace_port', self.send(dict(action='status')))
        self.send(dict(self.start, replace_port=review), 409)
        conflicting = self.client.post(CONNECT, json=dict(ids=[self.access['id']], confirm=True))
        self.assertEqual(conflicting.status_code, 400)
        self.assertEqual(self.desk.listener.port, info['port'])
        self.stop(info)
        self.assertIsNone(self.legacy().token)

    def test_no_automatic_downgrade_on_failure_or_implicit_loss_of_filters(self):
        self.legacy()
        review = self.send(dict(action='status'))['replace_port']
        with patch.object(self.desk, '_open_listener', side_effect=personal.PersonalError('busy')):
            self.send(dict(self.start, replace_port=review), 409)
        self.assertIsNone(self.desk.listener)
        filtered = self.legacy(save_traffic=True, media_domains=['video.invalid'])
        self.assertNotIn('replace_port', self.send(dict(action='status')))
        self.send(dict(self.start, replace_port=review), 409)
        self.assertIs(self.desk.listener, filtered)

    def test_a_failed_protection_check_cannot_leave_the_new_listener_running(self):
        start = self.desk._open_listener
        created = []

        def lost_binding(*args, **kwargs):
            start(*args, **kwargs)
            created.append(self.desk.listener)
            self.desk.listener.protected_binding = None

        with patch.object(self.desk, '_open_listener', side_effect=lost_binding):
            self.send(self.start, 409)
        self.assertIsNone(self.desk.listener)
        self.assertFalse(created[0].thread.is_alive())

    def test_rotated_socks_password_udp_refusal_tcp_and_http_forwarding(self):
        previous = self.send(self.start)
        self.stop(previous)
        info = self.send(self.start)
        self.assertEqual(socks_auth(self.connect(info), previous['password']), b'\x01\x01')
        udp = self.connect(info)
        self.assertEqual(socks_auth(udp, info['password']), b'\x01\x00')
        udp.sendall(b'\x05\x03\x00\x01' + bytes(6))
        self.assertEqual(pair(udp), b'\x05\x07')
        tcp = self.connect(info)
        self.assertEqual(socks_auth(tcp, info['password']), b'\x01\x00')
        tcp.sendall(b'\x05\x01\x00\x03\x0csite.invalid\x01\xbb')
        with self.upstream.accept()[0] as upstream:
            self.check_headers(upstream, b'CONNECT site.invalid:443', info)
            upstream.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            self.assertEqual(pair(tcp), b'\x05\x00')
            tcp.sendall(b'tcp')
            self.assertEqual(upstream.recv(3), b'tcp')

        http = self.connect(info)
        http.sendall(b'GET http://site.invalid/a HTTP/1.1\r\nHost: site.invalid\r\nProxy-Authorization: '
                     + private.basic(info['password']) + b'\r\n\r\n')
        with self.upstream.accept()[0] as upstream:
            self.check_headers(upstream, b'GET http://site.invalid/a', info)
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n')
            self.assertIn(b' 200 ', http.recv(4096))
        self.stop(info)

    def check_headers(self, upstream, method, info):
        upstream.settimeout(3)
        with upstream.makefile('rb') as wire:
            self.assertTrue(wire.readline().startswith(method))
            headers = []
            while line := wire.readline():
                if line == b'\r\n':
                    break
                headers.append(line)
            self.assertEqual(line, b'\r\n')
            captured = b''.join(headers)
            self.assertIn(private.basic('private-password', 'user'), captured)
            self.assertNotIn(private.basic(info['password']), captured)
            self.assertNotIn(info['password'].encode(), captured)


class Core(unittest.TestCase):
    def test_fresh_mixed_and_control_credentials_and_no_mixed_in_tun(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        exit_ = parse_exit('http://fixture:test@127.0.0.1:8080', source=Source.OWNER_APPROVED)
        tun = vpn_core.TunDns('192.0.2.1', '192.0.2.2', ('192.0.2.3',))
        with vpn_core.reserve_ports() as first, vpn_core.reserve_ports() as second:
            self.assertEqual(len({first.password, first.secret, second.password, second.secret}), 4)
            self.assertEqual(len({first.mixed_port, first.control_port, second.mixed_port, second.control_port}), 4)
            for ports in (first, second):
                for dns in (None, tun):
                    cfg, _ = vpn_core.render_supervised([exit_], ports, tun_dns=dns)
                    doc = json.loads(cfg.to_bytes())
                    self.assertFalse(doc['allow-lan'])
                    self.assertEqual(doc['bind-address'], LOCAL)
                    self.assertEqual(doc['external-controller'], f'{LOCAL}:{ports.control_port}')
                    self.assertEqual(doc['secret'], ports.secret)
                    self.assertEqual(doc['rules'][0], 'NETWORK,UDP,REJECT')
                    if dns:
                        self.assertNotIn('mixed-port', doc)
                        self.assertNotIn('authentication', doc)
                    else:
                        self.assertEqual(doc['mixed-port'], ports.mixed_port)
                        self.assertEqual(doc['authentication'], ['workbench:' + ports.password])

    @unittest.skipUnless(sys.platform == 'darwin' and os.getenv(ARCHIVE), 'requires pinned macOS Mihomo archive')
    def test_sandboxed_core_challenges_api_http_and_socks(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            import vpn_core_lab as lab
            from vpn_relay_fixture import Fixture

        # The existing lab proves socket ownership, anonymous API refusal,
        # Bearer success, HTTP 407 and authenticated HTTP transfer.
        exercise = Fixture.exercise
        previous = None

        def verify(relays, controller, ports, owns):
            nonlocal previous
            if previous:
                self.assertEqual(len({previous.password, previous.secret, ports.password, ports.secret}), 4)
                with closing(HTTPConnection(LOCAL, ports.control_port, timeout=4)) as api:
                    api.connect()
                    self.assertTrue(owns(Peer(api.sock.getsockname()[1], ports.control_port)))
                    api.request('GET', '/version', headers={'Authorization': 'Bearer ' + previous.secret})
                    with api.getresponse() as reply:
                        self.assertEqual(reply.status, 401)
            for password in (None, previous.password if previous else 'invalid', ports.password):
                with socket.create_connection((LOCAL, ports.mixed_port), timeout=4) as client:
                    self.assertTrue(owns(Peer(client.getsockname()[1], ports.mixed_port)))
                    if password is None:
                        client.sendall(b'\x05\x01\x00')
                        # The pinned core demands a password even if only
                        # anonymous auth was offered. It must not select 00.
                        self.assertIn(pair(client), (b'\x05\x02', b'\x05\xff'))
                    else:
                        reply = socks_auth(client, password)
                        self.assertEqual(len(reply), 2)
                        self.assertEqual(reply[0], 1)
                        self.assertEqual(reply[1] == 0, password == ports.password)
            previous = ports
            return exercise(relays, controller, ports, owns)

        with patch.object(Fixture, 'exercise', verify):
            for _ in range(2):
                result = lab.run(Path(os.environ[ARCHIVE]), relay_test=True)
                self.assertTrue(result['ok'] and result['auth_challenge'] and result['child_stopped'])
                self.assertEqual(result['delivered'], 2)


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_from_my_proxies_to_vpn_setup_cancel_or_confirm(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        add(desk, 'Office', '93.184.216.34', password='synthetic')
        area = self.page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        area.locator('tbody input[type=checkbox]').first.check()
        self.page.once('dialog', lambda d: d.accept())
        with self.page.expect_response('**/api/personal/connect'):
            self.button(area, 'Start private gateway').click()
        old = desk.listener
        self.assertIsNone(old.token)
        panel = self.page.locator('#vpn-preview')
        self.button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='Office').check()
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        start = self.button(panel, 'Open password-protected port')
        dialogs = []

        def confirm(dialog):
            dialogs.append(dialog.message)
            if len(dialogs) == 2:
                dialog.dismiss()
            else:
                dialog.accept()

        self.page.on('dialog', confirm)
        trust.check()
        start.click()
        self.assertIn('Stop the current personal gateway', dialogs[-1])
        self.assertIs(desk.listener, old)
        trust.check()
        start.click()
        box = panel.locator('#vpn-local-port')
        self.button(box, 'Show temporary password').click()
        password = box.locator('code').nth(1).text_content()
        self.assertFalse(old.thread.is_alive())
        self.assertEqual(len(password), 32)
        expect(area).to_contain_text('Password-protected local port')
        expect(self.button(area, 'PAC')).to_have_count(0)
        self.assertNotIn(password, area.inner_html())
        with socket.create_connection((LOCAL, desk.listener.port), timeout=3) as client:
            self.assertEqual(socks_auth(client, password), b'\x01\x00')
        self.button(box, 'Close protected port').click()
        expect(box).to_be_empty()
        expect(self.button(area, 'Start private gateway')).to_be_visible()
        self.assertIsNone(desk.listener)
