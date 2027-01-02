"""Desktop LAN consent with OS fixtures and real loopback-only sockets."""
import asyncio
import ctypes as ct
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.desktop import host as desktop
from proxy_workbench.gateway import server as gateway, lan as gateway_lan
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


LOCAL = '127.0.0.1'
WIRED = ('10.1.0.3', 'Ethernet', 16, (1, 'fixture-wired'))
WIFI = ('192.168.11.7', 'Wi-Fi', 24, (2, 'fixture-wireless'))
MOVED = ('192.168.11.8', *WIFI[1:])
PROVIDER = '_windows' if sys.platform == 'win32' else '_posix'
POSIX = gateway_lan._posix      # The fixture replaces it.
ROUTE = '/api/gateway/lan'


class LanAcceptance(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.rows = self.enterContext(patch.object(gateway_lan, PROVIDER, return_value=[WIRED, WIFI]))
        self.binds = []
        listen = asyncio.start_server

        async def loopback(handler, interface, port, **kwargs):
            self.binds.append(interface)
            return await listen(handler, LOCAL, port, **kwargs)

        self.enterContext(patch.object(gateway.asyncio, 'start_server', loopback))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture = self.enterContext(closing(ServerFixture(home)))
        self.app, self.client = fixture.app, fixture.client
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.app.gateway_bind = dict(host=LOCAL, port=0)
        self.client.post('/api/gateway/start', json={}).raise_for_status()
        self.port = self.app.gateway.port

    def preview(self):
        response = self.client.post(ROUTE + '/preview', json={})
        response.raise_for_status()
        self.assertNotIn('fixture-', response.text)
        self.assertEqual(response.json()['port'], self.port)
        return response.json()['interfaces']

    def test_ambiguous_ip_is_excluded_even_when_one_name_cannot_be_shown(self):
        for name in ('', 'bad\nname', 'x' * 129):
            duplicate = (WIFI[0], name, 24, (3, 'fixture-other'))
            for pair in ((duplicate, WIFI), (WIFI, duplicate)):
                with self.subTest(name=name, first=pair[0][1]):
                    self.rows.return_value = [WIRED, *pair]
                    self.assertEqual([item['address'] for item in self.preview()], [WIRED[0]])

    def test_an_adapter_with_an_unknown_prefix_hides_only_itself(self):
        self.rows.return_value = [('10.9.0.2', 'Tunnel', 255, (4, 'fixture-tunnel')), WIRED]
        self.assertEqual([item['address'] for item in self.preview()], [WIRED[0]])

    @unittest.skipIf(sys.platform == 'win32', 'getifaddrs')
    def test_an_adapter_that_just_went_away_hides_only_itself(self):
        class Node(ct.Structure):
            pass

        Node._fields_ = [('next', ct.POINTER(Node)), ('name', ct.c_char_p), ('flags', ct.c_uint),
                         ('addr', ct.c_void_p), ('mask', ct.c_void_p)]
        kept, rows = [], None
        for name, host in ((b'eth1', '192.168.11.7'), (b'eth0', '10.1.0.3')):
            family = bytes((16, socket.AF_INET)) if sys.platform == 'darwin' else socket.AF_INET.to_bytes(2, sys.byteorder)
            pair = [ct.create_string_buffer(family + bytes(2) + socket.inet_aton(text)) for text in (host, '255.255.255.0')]
            rows = ct.pointer(Node(rows, name, 0x41, *(ct.addressof(item) for item in pair)))
            kept += [*pair, rows]

        def list_adapters(head):
            ct.cast(head, ct.POINTER(ct.POINTER(Node)))[0] = rows
            return 0

        def index(name):
            if name == 'eth0':
                raise OSError('no such device')
            return 2

        libc = SimpleNamespace(getifaddrs=Mock(side_effect=list_adapters), freeifaddrs=Mock())
        with patch.object(gateway_lan.ct, 'CDLL', return_value=libc), \
                patch.object(gateway_lan, '_mac_routes', return_value=()), \
                patch.object(gateway_lan.socket, 'if_nametoindex', index):
            self.assertEqual([row[0] for row in POSIX()], ['192.168.11.7'])

    def test_changed_selection_or_scope_cannot_replace_the_local_listener(self):
        local = self.app.gateway
        for change in ('address', 'adapter', 'subnet', 'marker'):
            with self.subTest(change=change):
                self.rows.return_value = [WIRED, WIFI]
                first, second = self.preview()
                grant = dict(enabled=True, address=second['address'], confirmation=second['confirmation'])
                if change == 'address':
                    grant['address'] = first['address']
                elif change == 'adapter':
                    self.rows.return_value = [WIRED, (WIFI[0], 'Other', *WIFI[2:])]
                elif change == 'subnet':
                    self.rows.return_value = [WIRED, (*WIFI[:2], 25, WIFI[3])]
                else:
                    self.rows.return_value = [WIRED, (*WIFI[:3], (2, 'fixture-rejoined'))]
                self.assertEqual(self.client.post(ROUTE, json=grant).status_code, 400)
                self.assertIs(self.app.gateway, local)
        self.assertEqual(self.binds, [LOCAL])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_choose_cancel_approve_network_reset_and_choose_again(self):
        from playwright.sync_api import expect, sync_playwright

        base = str(self.client.base_url).rstrip('/') + '/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(12000)
        errors = []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        self.addCleanup(self.assertEqual, errors, [])
        page.goto(base + '#gateway')
        toggle = page.locator('#gateway-lan-toggle')
        status = page.locator('#gateway-lan-status')
        address = page.locator('#gateway-address')
        picker = page.get_by_role('dialog', name='Choose the network and adapter you want to share on')
        expect(toggle).to_have_text('Allow LAN access')
        expect(address).to_have_text(f'{LOCAL}:{self.port}')

        def choose(row, approve):
            toggle.click()
            expect(picker).to_be_visible()
            expect(picker).to_contain_text(f'Ethernet · 10.1.0.0/16 · {WIRED[0]}:{self.port}')
            label = f'Wi-Fi · 192.168.11.0/24 · {row[0]}:{self.port}'
            prompts = []

            def answer(dialog):
                prompts.append(dialog.message)
                dialog.accept() if approve else dialog.dismiss()

            page.once('dialog', answer)
            with page.expect_response(lambda r: r.url.endswith(ROUTE)) as event:
                picker.get_by_role('button', name=label, exact=True).click()
            self.assertEqual(event.value.status, 200)
            self.assertEqual(len(prompts), 1)
            self.assertIn(label, prompts[0])
            self.assertIn('trusted network', prompts[0])
            self.assertIn('without encryption', prompts[0])
            expect(toggle).to_be_enabled()
            self.assertIsNone(self.app._gateway_preview)
            return event.value.request.post_data_json

        self.assertFalse(choose(WIFI, False)['enabled'])
        self.assertEqual(self.binds, [LOCAL])
        approval = choose(WIFI, True)
        expect(toggle).to_have_attribute('aria-checked', 'true')
        expect(address).to_have_text(f'{WIFI[0]}:{self.port}')
        expect(status).to_contain_text(f'{WIFI[0]}:{self.port}')
        lan = self.app.gateway
        self.assertEqual(lan.listen_host, WIFI[0])
        self.assertEqual([s.getsockname() for s in lan.server.sockets], [(LOCAL, self.port)])
        with httpx.Client(trust_env=False, timeout=3) as client:
            self.assertEqual(client.get(f'http://{LOCAL}:{self.port}/status').status_code, 407)

        host = SimpleNamespace(app=self.app, layout=None, _network_reports=1,
                               platform_state={'network': [WIFI[0]]})

        def move(before, after):
            # Run the Desktop callback on its own thread, outside Playwright's loop.
            with self.app.mutex, patch.object(desktop, 'journal'):
                self.rows.return_value = [WIRED, after]
                desktop.DesktopHost.on_network(host, previous=[before[0]], current=[after[0]])

        events = self.enterContext(ThreadPoolExecutor(max_workers=1))
        events.submit(move, WIFI, MOVED).result(timeout=8)
        expect(toggle).to_have_text('Allow again')
        expect(toggle).to_have_attribute('aria-checked', 'false')
        expect(status).to_contain_text('LAN access was closed')
        expect(address).to_have_text(f'{LOCAL}:{self.port}')
        self.assertTrue(lan._closed)
        self.assertEqual(self.client.post(ROUTE, json=approval).status_code, 400)
        self.assertEqual(self.binds, [LOCAL, WIFI[0], LOCAL])

        choose(MOVED, True)
        expect(address).to_have_text(f'{MOVED[0]}:{self.port}')
        toggle.click()
        expect(toggle).to_have_text('Allow LAN access')
        expect(address).to_have_text(f'{LOCAL}:{self.port}')
        self.assertEqual(self.binds, [LOCAL, WIFI[0], LOCAL, MOVED[0], LOCAL])

        # Desktop can restart on the very same port during an open review.
        toggle.click()
        expect(picker).to_be_visible()
        events.submit(move, MOVED, WIFI).result(timeout=8)
        expect(page.locator('#page-gateway')).to_contain_text('after a network change.')      # Below the switch it is about.
        expect(picker).to_have_count(0)
        expect(toggle).to_be_enabled()
        self.assertFalse(self.app.gateway.lan)
