"""Private named targets over one fixed IPv6 tunnel. Only local test sockets."""
import asyncio
import ipaddress
import json
import os
import shutil
import ssl
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import (
    desk as personal, check as personal_check, history as personal_history, profiles as personal_profiles,
)
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.web import test_personal_ui as ui


IP = '2606:4700:ffff::1234'
URL = 'https://echo.example.test:8443/ip'


def spec(url=URL, address=IP):
    return dict(target=url, ipv6_pin=dict(address=address, confirm_owned=dict(target=url, address=address)))


class NamedIPv6(unittest.TestCase):
    _serve = echo.ExitSampleTLSTests._serve

    def setUp(self):
        echo.ExitSampleTLSTests.setUp(self)
        self.sni = []
        self.tls.set_servername_callback(lambda sock, host, context: self.sni.append(host))
        self.enterContext(patch.object(personal_check.engine, 'TLS', ssl.create_default_context(cafile=self.ca)))
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)

    def access(self, port, scheme='http'):
        plan = self.desk.handle('preview', dict(text=f'{scheme}://proxy.invalid:{port}'))
        row, = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session'))['items']
        self.key = row['id']

    def check(self, **fields):
        self.desk.handle('check', dict(ids=[self.key], **fields))
        self.desk.worker.join(5)
        view = self.desk.handle('list', {})
        self.assertFalse(view['running'])
        return view['items'][0]['history']['sites'][0]

    def test_domain_tls_host_and_revocation_after_failed_check(self):
        server = self._serve([(200, b'5.9.1.10'), (200, b'5.9.1.10')])
        self.access(server.server_port)
        task = personal_profiles.validate(spec())[0]

        def skipped():
            return self.desk.handle('export', dict(ids=[self.key], profile_id=task, target_family=6))['skipped']

        for _ in range(2):
            site = self.check(**spec(), exit_lookup=True)
            self.assertEqual((site['target_family'], site['exit_family']), (6, 4))
            self.assertEqual(site['origin'], 'https://echo.example.test:8443')
            self.assertEqual(site['profile_id'], task)
            self.assertEqual(skipped(), 0)
        self.assertEqual(site['ipv6']['target_7d'], 2)
        self.assertTrue(personal_history.matches_ipv6(site, 'two_24h', time.time(), target=True, exit_required=False))
        self.assertEqual(self.sni, ['echo.example.test'] * 2)
        for path, headers in server.requests:
            self.assertEqual((path, headers['Host']), ('/ip', 'echo.example.test:8443'))
            self.assertNotIn('Proxy-Authorization', headers)
        with patch.object(personal_check.engine, 'TLS', ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.assertIsNone(self.check(**spec())['target_family'])
        self.assertEqual(skipped(), 1)
        self.assertIsNone(self.check(**spec('https://wrong.example.test/ip'))['target_family'])
        self.assertEqual(self.sni[-1], 'wrong.example.test')
        self.assertEqual(len(server.requests), 2)
        self.assertEqual([(path, headers['Host']) for path, headers in server.tunnels],
                         [(f'[{IP}]:8443',) * 2] * 3 + [(f'[{IP}]:443',) * 2])
        self.assertNotIn(IP, json.dumps(self.desk.handle('list', {})) + '\n'.join(self.desk._db['session'].iterdump()))

    def test_transport_refuses_different_url_host_method_or_sni(self):
        server = self._serve([])
        endpoint = personal.parse_entry(f'http://proxy.invalid:{server.server_port}').endpoint
        config = personal_profiles.validate(spec())[1]

        async def run():
            async with personal_check.private_client(endpoint, '127.0.0.1', None, config) as client:
                for url, options in ((URL + '/other', {}), (URL.replace('8443', '443'), {}),
                                     (URL.replace('echo.', 'other.'), {}), (URL.replace('https:', 'http:'), {}),
                                     (URL, dict(headers={'Host': 'other.test'})),
                                     (URL, dict(extensions={'sni_hostname': 'other.test'})),
                                     (URL, dict(extensions={'target': b'/other'}))):
                    with self.assertRaisesRegex(ValueError, 'unexpected_target'):
                        await client.get(url, **options)
                with self.assertRaisesRegex(ValueError, 'unexpected_target'):
                    await client.post(URL)

        asyncio.run(run())
        self.assertFalse(server.tunnels)

    def test_https_proxy_and_socks5_send_only_literal_destination(self):
        async def run(scheme):
            wire = []

            async def accept(reader, writer):
                try:
                    if scheme == 'https':
                        wire.append(await reader.readuntil(b'\r\n\r\n'))
                        writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                    else:
                        wire.append(await reader.readexactly(3))
                        writer.write(b'\x05\x00')
                        wire.append(await reader.readexactly(22))
                        writer.write(b'\x05\x00\x00\x01' + bytes(6))
                    await writer.drain()
                    await writer.start_tls(self.tls)
                    wire.append(await reader.readuntil(b'\r\n\r\n'))
                    writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok')
                    await writer.drain()
                finally:
                    writer.close()

            async with await asyncio.start_server(accept, '127.0.0.1', 0,
                                                  ssl=self.tls if scheme == 'https' else None) as server:
                port = server.sockets[0].getsockname()[1]
                endpoint = personal.parse_entry(f'{scheme}://echo.example.test:{port}').endpoint
                config = personal_profiles.validate(spec())[1]
                async with personal_check.private_client(endpoint, '127.0.0.1', None, config) as client:
                    self.assertEqual((await client.get(URL)).text, 'ok')
            if scheme == 'https':
                self.assertTrue(wire[0].startswith(f'CONNECT [{IP}]:8443 HTTP/1.1\r\n'.encode()))
                self.assertNotIn(b'echo.example.test', wire[0])
            else:
                self.assertEqual(wire[:2], [b'\x05\x01\x00',
                                 b'\x05\x01\x00\x04' + ipaddress.ip_address(IP).packed + (8443).to_bytes(2, 'big')])
            self.assertIn(b'\r\nHost: echo.example.test:8443\r\n', wire[-1])

        for scheme in ('https', 'socks5', 'socks5h'):
            with self.subTest(scheme=scheme):
                asyncio.run(run(scheme))
        self.assertEqual(self.sni, ['echo.example.test'] * 4)

    def test_consent_exact_target_and_public_ipv6_only(self):
        server = self._serve([])
        self.access(server.server_port)
        cases = [dict(spec(), target=URL + '2'), dict(spec(), ipv6_pin=None),
                 dict(spec(), ipv6_pin=dict(address=IP, confirm_owned=True)),
                 dict(spec(), ipv6_pin=dict(spec()['ipv6_pin'], address=IP[:-1] + 'a')),
                 dict(spec(), ipv6_pin=dict(spec()['ipv6_pin'], fallback=True)),
                 dict(spec(), headers={'Host': 'other.invalid'}), dict(spec(), method='HEAD'),
                 dict(spec(), reference_pair={})]
        cases += [spec(address=ip) for ip in ('::1', '::', '2001:db8::1', 'fc00::1', 'ff02::1', 'fe80::1',
                                               '2002:0101:0101::', '::ffff:5.9.1.10', IP + '%0',
                                               '64:ff9b::1', '5.9.1.10', '[::1]', [IP], 1, None)]
        cases += [spec(url) for url in ('http://echo.example.test/ip', 'https://localhost/ip',
                                        'https://u@echo.example.test/', 'https://test.local/',
                                        'https://[2606:4700:ffff::1234]/', 'https://5.9.1.10/ip',
                                        'https://test.example/a/../ip', 'https://test.example/ip#x')]
        for invalid in cases:
            with self.subTest(invalid=invalid):
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('check', dict(invalid, ids=[self.key]))
                with self.assertRaises(personal.PersonalError):
                    self.desk.handle('profile-save', dict(invalid, name='test', storage='session'))
        self.assertEqual(server.tunnels, [])
        self.assertEqual(self.desk.handle('list', {})['profiles'], [])

    def test_profile_identity_and_ambiguous_retry(self):
        self.access(8123)
        profile, = self.desk.handle('profile-save', dict(spec(), name='fixed', storage='session'))['profiles']
        self.assertEqual(profile['spec'], spec())
        task, config, _ = personal_profiles.validate(profile['spec'])
        self.assertEqual(task, profile['id'])
        for fields in (dict(target=URL), spec(address=IP[:-1] + 'a'), spec(URL + '2'),
                       dict(spec(), expected_status=200)):
            self.assertNotEqual(personal_profiles.validate(fields)[0], task)
        self.assertEqual(personal_profiles.validate(spec(address=ipaddress.ip_address(IP).exploded))[0], task)
        conn = self.desk._db['session']
        at = time.time()
        for status, expected in (('passed', 6), ('unknown', None)):
            personal_history.record(conn, self.key, 1, config['targets'][0], status, 1, at)
            site, = personal_history.summary(conn)[self.key]['sites']
            self.assertEqual((site['target_family'], site['origin']), (expected, 'https://echo.example.test:8443'))
        v4 = 'https://11.22.33.44:8443/ip'
        self.desk.handle('profile-save', dict(target=v4, name='v4', storage='session'))
        personal_history.record(conn, self.key, 1, v4, 'passed', 1, at)
        report = self.desk.handle('family-report', dict(ids=[self.key], expected_accesses=[['session', 1]],
                                  window='24h', ipv4_profile=personal_history.profile_id(v4), ipv6_profile=task))
        self.assertEqual(report['counts'], dict(uncertain=1))
        self.assertNotIn(IP, json.dumps(report))
        remaining = self.desk.handle('profile-delete', dict(storage='session', id=task, confirm=True))['profiles']
        self.assertEqual([p['id'] for p in remaining], [personal_history.profile_id(v4)])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_form_requires_new_confirmation_and_clears_address(self):
        ui.PersonalBrowserTest.run_js(self, r"""
answer(data);
await click('My proxies');
const pin = root.tree.find(el => el.id === 'personal-ipv6-pin');
const ip = root.tree.find(el => el.id === 'personal-ipv6-address');
const url = byType('url').find(el => el.placeholder === 'https://example.org/');
url.value = 'https://echo.example.test/ip';
url.events.input();
select(pin);
ip.value = '2606:4700:ffff::1234';
await click(uiLabel('personal.checkAllNow'));
assert.equal(calls.length, 1);
url.value += '2';
url.events.input();
assert.equal(ip.value, '');
accepted = true;
await click(uiLabel('personal.checkAllNow'));
assert.equal(calls.length, 1);
ip.value = '2606:4700:ffff::4567';
answer({started:true});
await click(uiLabel('personal.checkAllNow'));
assert.deepEqual(calls.at(-1),['/api/personal/check',{ids:['a','b'], target:url.value,
  ipv6_pin:{address:ip.value,confirm_owned:{target:url.value,address:ip.value}}}]);
""")

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_saved_profile_and_filter_over_loopback_tls(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        server = self._serve([(200, b'ok')])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port)
        area = self.page.locator('#personal-proxies')

        def click(text):
            PersonalBrowser.button(area, text).click()

        click('My proxies')
        target = area.get_by_label('Site to check', exact=True)
        enable = area.locator('#personal-ipv6-pin')
        ip = area.locator('#personal-ipv6-address')
        target.fill(URL)
        enable.check()
        ip.fill(IP)
        self.page.once('dialog', lambda d: d.dismiss())
        click('Check all now')
        self.assertFalse(server.tunnels)
        target.fill(URL + '2')
        expect(ip).to_be_empty()
        target.fill(URL)
        ip.fill(IP)
        prompts = []
        self.page.on('dialog', lambda d: (prompts.append(d.message), d.accept()))
        profiles = area.get_by_text('Checks and profiles', exact=True)
        profiles.click()
        area.get_by_label('Profile name', exact=True).fill('owned')
        click('Save check profile')
        expect(area).to_contain_text('Save check profile ✓')
        enable.uncheck()
        profiles.click()
        click('Load profile')
        expect(ip).to_have_value(IP)
        click('Check all now')
        expect(area).to_contain_text('Target reached over IPv6')
        self.assertEqual(len(prompts), 2)
        self.assertTrue(all(IP in p and URL in p for p in prompts))
        entry, = self.desk.handle('list', {})['profiles']
        area.get_by_label('Filter by a successful profile').select_option(entry['id'])
        click('Confirmed IPv6 target')
        expect(area.locator('tbody')).to_contain_text('Target reached over IPv6')
        self.assertEqual(len(server.tunnels), 1)
