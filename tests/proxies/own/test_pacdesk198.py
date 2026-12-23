"""Desktop PAC exceptions with synthetic DNS, an encrypted fixture and loopback sockets."""
import asyncio
import os
import select
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.own import test_pac_port188 as desktop
from tests.network.corporate.test_pac196 import DIRECT, PROXIED, PUBLIC, answer


SECOND = 'files.owned.example'


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DesktopDirect(unittest.TestCase):
    free_port = staticmethod(desktop.DesktopPAC.free_port)
    write = desktop.DesktopPAC.write
    post = desktop.DesktopPAC.post  # also checks redaction on every response

    def setUp(self):
        desktop.DesktopPAC.setUp(self)
        self.pin = self.write(f'if (host === "{DIRECT}" || host === "{SECOND}") return "DIRECT";\n'
                              f'return "PROXY {self.proxy}";')
        self.request.update(confirm_sha256=self.pin, confirm_owned_host=[DIRECT, PROXIED, SECOND])
        self.preview = dict(self.request, pac_direct_positions=[1, 3])
        self.rules = self.data / 'denylist.txt'

    def approve(self):
        reply = self.post(self.preview)
        self.assertFalse(reply['applied'])
        self.assertEqual(reply['rows'], [dict(position=i, rule_line=line, action='allow', route=route)
                                         for i, line, route in [(1, 2, 'direct'), (2, 3, 'proxy'), (3, 2, 'direct')]])
        self.assertNotIn('owned.example', repr(self.desk._pac_review))
        return dict(self.request, action='start', review=reply['review'], confirm=True, confirm_pac=True,
                    pac_confirm_direct_positions=[1, 3])

    def test_explicit_and_exact_offline_consent(self):
        with (patch.object(self.desk, '_open_listener') as start,
              patch.object(personal_check, 'resolve_address') as proxy_dns,
              patch.object(asyncio.BaseEventLoop, 'getaddrinfo') as dns):
            self.post(self.request, 400)
            for value in (None, True, 1, '1', [], [1], [1, 2, 3], [1, 1], [True, 3], [1, 3.0],
                          [0, 3], [1, 4], [3, 1], [{}]):
                self.post(dict(self.preview, pac_direct_positions=value), 400)
                self.post(dict(self.approve(), pac_confirm_direct_positions=value), 400)
            missing = self.approve()
            missing.pop('pac_confirm_direct_positions')
            self.post(missing, 400)
            self.post(dict(self.approve(), confirm_owned_host=[SECOND, PROXIED, DIRECT]), 400)
            self.post(dict(self.approve(), pac_direct_positions=[1, 3]), 400)
            self.post(self.approve(), 400, route='connect')
            for rule in (f'return "PROXY {self.proxy}; DIRECT";', 'return "DIRECT";',
                         'if (url === "x") return "DIRECT"; return "DIRECT";'):
                self.post(dict(self.preview, confirm_sha256=self.write(rule)), 400)
            dns.assert_not_called()
            proxy_dns.assert_not_called()
            start.assert_not_called()

    def test_denylist_bound_to_review(self):
        with patch.object(self.desk, '_open_listener') as start:
            approval = self.approve()
            self.rules.write_text(PUBLIC + '\n')
            self.assertEqual(self.post(approval, 409)['code'], 'preview_expired')
            self.rules.write_text('')
            self.post(approval, 400)
            approval = self.approve()
            self.rules.write_text(f'https://{DIRECT}:443\n')
            for body in (approval, self.preview):
                self.assertEqual(self.post(body, 400)['code'], 'blocked')
            start.assert_not_called()

    def open(self):
        active = self.post(self.approve())['active']
        self.assertEqual(active['direct_count'], 2)
        self.assertEqual(self.post(dict(action='status'))['active']['direct_count'], 2)
        self.address = ('127.0.0.1', int(active['url'].rsplit(':', 1)[1]))

    def connect(self, name, status):
        client = self.enterContext(socket.create_connection(self.address, timeout=3))
        client.sendall(f'CONNECT {name}:443 HTTP/1.1\r\nHost: {name}\r\n\r\n'.encode())
        self.assertTrue(client.recv(1024).startswith(f'HTTP/1.1 {status}'.encode()))
        return client

    def test_direct_uses_only_pinned_address_and_revokes_live_tunnel(self):
        self.open()
        listener = self.desk.listener
        service = self.enterContext(socket.socket())
        service.bind(('127.0.0.1', 0))
        service.listen()
        service.settimeout(3)
        dial = asyncio.open_connection

        async def local(ip, port, **kwargs):
            self.assertEqual((ip, port), (PUBLIC, 443))
            return await dial(*service.getsockname(), **kwargs)

        with (patch.object(asyncio.BaseEventLoop, 'getaddrinfo', return_value=[answer(PUBLIC)]) as dns,
              patch.object(asyncio, 'open_connection', side_effect=local),
              patch.object(personal_check, 'resolve_address') as proxy_dns):
            self.connect('other.owned.example', 403)
            dns.assert_not_called()
            client = self.connect(DIRECT, 200)
            peer = self.enterContext(service.accept()[0])
            peer.settimeout(3)
            client.sendall(b'marker')
            self.assertEqual(peer.recv(1024), b'marker')  # no proxy handshake or credentials
            dns.assert_awaited_once_with(DIRECT + '.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
            proxy_dns.assert_not_called()
            self.rules.write_text(PUBLIC + '\n')
            for sock in (client, peer):
                try:
                    self.assertEqual(sock.recv(1), b'')
                except ConnectionResetError:
                    pass
            listener.thread.join(4)
            self.assertFalse(listener.thread.is_alive())

    def test_neither_route_falls_back(self):
        self.open()
        with (patch.object(asyncio.BaseEventLoop, 'getaddrinfo') as dns,
              patch.object(asyncio, 'open_connection', side_effect=ConnectionRefusedError) as dial,
              patch.object(personal_check, 'resolve_address', side_effect=OSError) as proxy_dns):
            dns.return_value = [answer(PUBLIC), answer('127.0.0.1')]
            self.connect(DIRECT, 502)
            dial.assert_not_called()
            dns.return_value = [answer(PUBLIC)]
            self.connect(DIRECT, 502)
            dial.assert_awaited_once()
            proxy_dns.assert_not_called()
            dns.reset_mock()
            self.connect(PROXIED, 502)
            dns.assert_not_called()
            proxy_dns.assert_awaited_once()
            self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_requires_each_direct_name_and_clears_review(self):
        from playwright.sync_api import expect, sync_playwright
        url = f'http://127.0.0.1:{self.web.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(url + '#gateway')
        panel = page.locator('#corporate-pac')
        panel.get_by_role('button', name='Check port and accounts').click()
        panel.get_by_role('combobox').select_option(index=1)
        panel.get_by_label('Approved PAC SHA-256').fill(self.pin)
        panel.get_by_label('Your DNS names').fill('\n'.join(self.request['confirm_owned_host']))
        panel.get_by_role('checkbox', name='Specify DIRECT exceptions').check()
        exceptions = panel.get_by_label('Repeat only the names approved for DIRECT')
        exceptions.fill('other.owned.example')
        panel.get_by_role('button', name='Review offline').click()
        expect(panel.get_by_role('status')).to_contain_text('Check the file')
        exceptions.fill(SECOND + '\n' + DIRECT)
        panel.get_by_role('button', name='Review offline').click()
        expect(panel.locator('li strong')).to_have_text(['DIRECT', 'PROXY', 'DIRECT'])
        expect(panel).to_contain_text('system DNS')
        expect(panel).to_contain_text('public IP')
        start = panel.get_by_role('button', name='Open CONNECT port')
        panel.get_by_role('checkbox', name='I control these names').check()
        first = panel.get_by_role('checkbox', name=DIRECT)
        first.check()
        expect(start).to_be_disabled()
        panel.get_by_role('checkbox', name=SECOND).check()
        expect(start).to_be_enabled()
        first.uncheck()
        expect(start).to_be_disabled()
        first.check()
        start.click()
        expect(panel).to_contain_text('http://127.0.0.1:')
        self.assertEqual(self.post(dict(action='status'))['active']['direct_count'], 2)
        expect(panel).to_contain_text('Names using DIRECT · 2')
        expect(panel).not_to_contain_text('owned.example')
        panel.get_by_role('button', name='Close this port').click()
        expect(panel).to_contain_text('Port closed.')
        self.assertIsNone(self.desk.listener)
