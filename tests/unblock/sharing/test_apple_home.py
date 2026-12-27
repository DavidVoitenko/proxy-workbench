"""One private download, then an ordinary home proxy with the chosen fallback policy."""
import contextlib
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import plistlib
import shutil
import subprocess
import threading
import unittest
from unittest import mock
from urllib.parse import urlsplit

from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import devices, jobs
from proxy_workbench.unblock.sharing import apple, apple_actions, handoff_page, ios_profile, share, share_home, share_page
from tests.unblock.service import test_unblock_service as base
from tests.unblock.sharing import test_unblock_share as pages, test_unblock_share_home as home


WIFI = dict(ssid='Дом & <2>', password='example-test-123')
PAC = 'http://192.168.1.5:8888/wifi0_' + 'a' * 32 + '.pac'


def ike():
    return ios_profile.ikev2_profile('vpn.example.org', username='test', password='example-pass', always=False).decode()


class ProfileTests(unittest.TestCase):
    def test_apple_wifi_schema_and_replacement(self):
        for direct in (False, True):
            body = apple.wifi_profile(**WIFI, pac_url=PAC, direct=direct)
            doc = plistlib.loads(body)
            self.assertEqual('Configuration', doc['PayloadType'])
            network, = doc['PayloadContent']
            self.assertEqual('com.apple.wifi.managed', network['PayloadType'])
            self.assertEqual((WIFI['ssid'], WIFI['password'], 'WPA2'),
                             (network['SSID_STR'], network['Password'], network['EncryptionType']))
            self.assertEqual(('Auto', PAC), (network['ProxyType'], network['ProxyPACURL']))
            self.assertIs(direct, network['ProxyPACFallbackAllowed'])
            changed = plistlib.loads(apple.wifi_profile(WIFI['ssid'], 'different', PAC))
            self.assertEqual(doc['PayloadUUID'], changed['PayloadUUID'])
            if shutil.which('plutil'):
                subprocess.run(['plutil', '-lint', '-'], input=body, capture_output=True, check=True, timeout=10)

    def test_limits_and_home_address(self):
        for changes in (dict(ssid='я' * 17), dict(ssid=''), dict(password='abc'), dict(password='б' * 32),
                        dict(password='invalid\nvalue'), dict(direct=1), dict(pac_url=PAC.replace('192.168.1.5', '8.8.8.8')),
                        dict(pac_url=PAC + '?extra'), dict(pac_url=PAC.replace('http:', 'file:'))):
            with self.assertRaises(UnblockError):
                apple.wifi_profile(**(dict(WIFI, pac_url=PAC) | changes))

    def test_only_removable_ikev2_exports(self):
        self.assertEqual(plistlib.loads(ike().encode()), plistlib.loads(apple.ikev2_file(ike()).content))
        for bad in (None, '', '<plist>', '<!ENTITY x>', 'a' * (apple.MAX_PROFILE + 1),
                    '<?xml version="1.0" encoding="unknown"?><plist/>', '<plist><key>x</key></plist>',
                    apple.wifi_profile(**WIFI, pac_url=PAC).decode(), ike().replace('<string>IKEv2', '<string>Other'),
                    ike().replace('<dict>', '<dict><key>PayloadRemovalDisallowed</key><true/>', 1)):
            with self.assertRaisesRegex(UnblockError, 'invalid_profile'):
                apple.ikev2_file(bad)

    def test_a_claim_is_final_even_when_the_download_breaks(self):
        page = apple.ProfilePage(apple.ikev2_file(ike()), **home.HERE).start()
        self.addCleanup(page.close)
        path = urlsplit(page.url).path
        self.assertEqual((None, None), page._fetch(path, '192.168.1.2', True))
        self.assertTrue(page._fetch(path, '127.0.0.1', True)[0])
        self.assertEqual((None, None), page._fetch(path, '127.0.0.1', True))
        page._sent(path, False)
        self.assertTrue(page.wait(5))
        self.assertEqual('expired', page.status()['state'])

    def test_cancel_does_not_hide_a_completed_write(self):
        page = apple.ProfilePage(apple.ikev2_file(ike()), **home.HERE).start()
        self.addCleanup(page.close)
        path = urlsplit(page.url).path
        self.assertTrue(page._fetch(path, '127.0.0.1', True)[0])
        page.close()
        page._sent(path, True)
        self.assertEqual('delivered', page.status()['state'])

    def test_expiry_erases_the_file_and_the_factory(self):
        now = 0
        page = apple.ProfilePage(apple.ikev2_file(ike()), clock=lambda: now, prepare=mock.Mock(), **home.HERE).start()
        self.addCleanup(page.close)
        now = 301
        self.assertTrue(page.wait(5))
        page.close()
        self.assertFalse(page._files)
        self.assertIsNone(page._prepare)


class DeliveryTests(base.Case):
    def setUp(self):
        super().setUp()
        self.enterContext(mock.patch.object(share_page, 'addresses', return_value=[dict(home.HERE, name='lo')]))
        self.enterContext(mock.patch.object(share_home, 'PORTS', (0,)))
        self.pages = []

    def offer(self, action='share.apple_wifi', **data):
        def capture(page):
            self.pages.append(page)
            return '<svg />'
        with mock.patch.object(apple.ProfilePage, 'qr_svg', capture):
            result = self.ok(action, **(dict(WIFI, **data) if action.endswith('wifi') else data))
        page = self.pages[-1]
        self.assertEqual(page.delivery, result['delivery'])
        for text in (WIFI['password'], 'example-pass', page.url):
            self.assertNotIn(text, json.dumps([result, self.ok('state')]))
        return page, urlsplit(page.url).path

    def request(self, page, path, method='GET'):
        return pages.PageTests.call(self, page, method, path)

    def claim(self, page, path):
        status, headers, body = self.request(page, path)
        self.assertEqual(200, status)
        self.assertEqual(ios_profile.MIME, headers['Content-Type'])
        self.assertEqual('no-store', headers['Cache-Control'])
        self.assertNotIn('Content-Disposition', headers)
        self.assertTrue(page.wait(5))
        self.assertEqual('delivered', page.status()['state'])
        self.assertEqual((None, None), page._fetch(path, '127.0.0.1', True))
        return plistlib.loads(body)['PayloadContent'][0]

    def pac(self, url):
        parts = urlsplit(url)
        with contextlib.closing(http.client.HTTPConnection(parts.hostname, parts.port, timeout=5)) as client:
            client.request('GET', parts.path)
            response = client.getresponse()
            return response.status, response.read()

    def test_opening_the_card_is_offline_and_changes_nothing(self):
        with mock.patch.object(share_page, 'addresses', side_effect=AssertionError):
            result = self.ok('share.apple')
        self.assertTrue(result['url'].endswith('/servers/iphone.json'))
        self.assertEqual(share.qr_svg(share.deeplink('sing-box', result['url'])), result['qr_svg'])
        self.assertFalse(self.service.tools)
        self.assertFalse(self.service.private.get('phone_public'))

    def test_cancel_replace_and_no_listener_until_get(self):
        self.connect()
        first, _ = self.offer()
        page, path = self.offer()
        self.assertTrue(first.wait(5))
        self.ok('share.apple_close', delivery=first.delivery)
        self.assertEqual(404, self.request(page, path + 'x')[0])
        self.assertEqual(b'', self.request(page, path, 'HEAD')[2])
        self.assertNotIn('wifi', self.service.tools)
        self.ok('share.apple_close', delivery=page.delivery)
        self.assertTrue(page.wait(5))
        self.assertIsNone(page._prepare)
        self.assertFalse(self.service.private.get('home'))
        self.assertNotIn('apple', self.service.tools)

    def test_cancel_during_network_check_does_not_start_wifi(self):
        from proxy_workbench.unblock.service import files
        self.connect()
        page, path = self.offer()
        entered, resume = threading.Event(), threading.Event()
        place = files._place(False)

        def recheck(*args):
            entered.set()
            self.assertTrue(resume.wait(10))
            return place

        with mock.patch.object(files, '_place', recheck), ThreadPoolExecutor(1) as pool:
            claim = pool.submit(page._fetch, path, '127.0.0.1', True)
            try:
                self.assertTrue(entered.wait(5))
                self.ok('share.apple_close', delivery=page.delivery)
            finally:
                resume.set()
            self.assertEqual((None, None), claim.result(timeout=5))
        self.assertNotIn('wifi', self.service.tools)
        self.assertFalse(self.service.private.get('home'))

    def test_cancel_after_download_tells_the_window_it_was_received(self):
        page, path = self.offer('share.apple_ikev2', profile=ike())
        self.claim(page, path)
        result = self.ok('share.apple_close', delivery=page.delivery)
        self.assertEqual('delivered', result['state'])
        self.assertNotIn('apple', self.service.tools)

    def test_interrupted_transfer_neither_pairs_nor_replaces_a_working_profile(self):
        self.connect()

        def interrupt():
            page, path = self.offer(direct=True)
            self.assertTrue(page._fetch(path, '127.0.0.1', True)[0])
            page._sent(path, False)
            self.assertTrue(page.wait(5))
            self.assertEqual('expired', page.status()['state'])

        interrupt()
        self.assertNotIn('wifi', self.service.tools)
        self.assertFalse(self.service.private.get('home'))
        current = self.claim(*self.offer())['ProxyPACURL']
        interrupt()
        status, body = self.pac(current)
        self.assertEqual(200, status)
        self.assertNotIn(b'DIRECT', body)

    def test_wifi_https_to_pac_then_off(self):
        self.connect()
        with self.assertNoLogs('proxy_workbench.unblock', 'WARNING'):
            network = self.claim(*self.offer())
        self.assertEqual(WIFI['password'], network['Password'])
        self.assertNotIn(WIFI['password'], json.dumps(self.service.private.get('home')))
        url = network['ProxyPACURL']
        status, body = self.pac(url)
        self.assertEqual(200, status)
        self.assertIn(b'PROXY 127.0.0.1:', body)
        self.assertNotIn(b'DIRECT', body)
        self.assertEqual(404, self.pac(url + '.json')[0])
        self.ok('share.wifi_stop')
        self.assertNotIn('wifi', self.service.tools)
        self.assertNotIn('codes', self.service.private.get('home'))
        with self.assertRaises(OSError):
            self.pac(url)

    def test_fallback_requires_a_choice_and_yields_to_protection(self):
        self.connect()
        network = self.claim(*self.offer(direct=True))
        self.assertIs(network['ProxyPACFallbackAllowed'], True)
        url = network['ProxyPACURL']
        self.assertIn(b'; DIRECT', self.pac(url)[1])
        for option in (dict(kill_switch=True), dict(hide_address=True), dict(shield='two'), dict(shield='sealed'),
                       dict(shield='double'), dict(shield='tor')):
            with mock.patch.object(self.service.promise, 'options', return_value=dict(
                    dict(kill_switch=False, hide_address=False, shield='one'), **option)):
                self.service.connection.look()  # A stronger rule can pause the active session.
                status, body = self.pac(url)
                self.assertEqual(200, status)
                self.assertIn(b'PROXY ', body)
                self.assertNotIn(b'DIRECT', body)
                self.assertEqual('shield_on', self.act('share.apple_wifi', **WIFI, direct=True)['code'])
            self.service.connection.look()
        self.phase('connected')
        network = self.claim(*self.offer())
        self.assertEqual(404, self.pac(url)[0])
        self.assertNotIn(b'DIRECT', self.pac(network['ProxyPACURL'])[1])

    def test_restored_profile_keeps_the_choice_and_still_obeys_protection(self):
        self.connect()
        for direct in (True, False):
            with self.subTest(direct=direct):
                self.service.connection.look()
                self.phase('connected')
                url = self.claim(*self.offer(direct=direct))['ProxyPACURL']
                self.service.loop.run(self.service.drop('wifi'), 5)
                self.service.loop.run(devices.come_back(self.service), 5)
                base.until(lambda: self.service.tools['wifi'].proxy.open, 10)
                status, body = self.pac(url)
                self.assertEqual(status, 200)
                self.assertEqual(b'; DIRECT' in body, direct)
                with mock.patch.object(self.service.promise, 'options', return_value=dict(
                        kill_switch=True, hide_address=True, shield='one')):
                    self.assertNotIn(b'DIRECT', self.pac(url)[1])
                # The watcher may have paused the session under the temporary protection.
                self.service.connection.look()
                self.phase('connected')

    def test_home_and_connection_are_checked_again_at_claim(self):
        self.assertEqual('not_running', self.act('share.apple_wifi', **WIFI)['code'])
        self.connect()
        self.assertEqual('invalid_request', self.act('share.apple_wifi', **WIFI, direct='true')['code'])
        page, path = self.offer()
        with mock.patch.object(handoff_page, 'network_state', return_value=dict(kind='public', reasons=['open_wifi'])):
            self.assertEqual(404, self.request(page, path)[0])
            self.assertEqual('public_network', self.act('share.apple_wifi', **WIFI)['code'])
        self.assertNotIn('wifi', self.service.tools)
        page, path = self.offer(direct=True)
        with mock.patch.object(apple_actions, '_direct_allowed', return_value=False):
            self.assertEqual(404, self.request(page, path)[0])
        self.assertNotIn('wifi', self.service.tools)

    def test_optional_ikev2_action_and_file_without_the_module(self):
        self.assertEqual('IKEv2', self.claim(*self.offer('share.apple_ikev2', profile=ike()))['VPNType'])
        devices = lambda service: dict(devices=[dict(name='Tablet', platform='ipad')])
        profile = mock.Mock(return_value=dict(file=dict(content=ike())))
        actions = {'ikev2.devices': jobs.Action('ikev2.devices', devices, {}),
                   'ikev2.profile': jobs.Action('ikev2.profile', profile, dict(device=str, always=bool, all_traffic=bool))}
        with mock.patch.dict(jobs.ACTIONS, actions):
            self.assertEqual(['Tablet'], self.ok('share.apple')['devices'])
            network = self.claim(*self.offer('share.apple_ikev2', device='Tablet'))
            profile.assert_called_once_with(self.service, device='Tablet', always=False, all_traffic=True)
            self.assertEqual('IKEv2', network['VPNType'])
        self.assertNotIn('wifi', self.service.tools)


class ManagedProxyTests(home.Case):
    async def test_only_the_paired_device_and_a_full_upstream(self):
        proxy = await share_home.WifiProxy(lambda: (1, False), **home.HERE).start()
        self.addAsyncCleanup(proxy.close)
        code = 'wifi0_' + 'a' * 32
        proxy.admit_profile(code, '127.0.0.2')
        self.assertEqual(404, (await self.get(proxy.port, '/' + code + '.pac'))[0])
        proxy.admit_profile('wifi0_' + 'b' * 32, '127.0.0.1')
        self.assertEqual(503, (await self.get(proxy.port, 'http://example.org/'))[0])
        self.assertIn(b'DIRECT', proxy.pac())  # Existing manual settings keep their old behaviour.
