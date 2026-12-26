"""Personal router imports are offline. All secrets here are disposable test data."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock
from urllib.parse import quote
import uuid

from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.sharing import share
from proxy_workbench.vpn import home_router
from proxy_workbench.vpn.wireguard import profile as wg


def sample():
    private, public = (base64.b64encode(os.urandom(32)).decode() for _ in range(2))
    return (f'[Interface]\nPrivateKey = {private}\nAddress = 10.2.0.2/32\nDNS = 10.2.0.1\n'
            f'[Peer]\nPublicKey = {public}\nEndpoint = vpn.example.org:51820\nAllowedIPs = 0.0.0.0/0\n'
            'PersistentKeepalive = 25\n# never copy me\n')


class Router(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch('proxy_workbench.base.i18n.LANG', 'en'))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / 'input'
        self.conf = sample()
        self.link = f'vless://{uuid.uuid4()}@vpn.example.org:443?security=tls&type=tcp&sni=vpn.example.org'
        self.write(self.conf)

    def write(self, text):
        self.source.write_text(text, encoding='utf-8')
        self.source.chmod(0o600)

    def run_cli(self, target, expected, flag='--own-server'):
        folder = self.root / target
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output), mock.patch('socket.getaddrinfo', side_effect=AssertionError):
            result = home_router.main([flag, target, str(self.source), str(folder)])
        self.assertEqual(result, expected)
        self.assert_private(output.getvalue())
        return folder

    def assert_private(self, text):
        for value in (wg.parse(self.conf).private_key, self.link.split('@')[0][8:], 'vpn.example.org', str(self.source)):
            self.assertFalse(value in text)

    @unittest.skipUnless(os.name == 'posix', 'Requires owner-only POSIX permissions')
    def test_import_and_undo_for_each_router(self):
        for target, instruction in [('openwrt', 'ifdown pwhome'), ('keenetic', 'Other connections'),
                                    ('mikrotik', 'wg-import config-file=home.conf'), ('asus-merlin', 'VPN Client'),
                                    ('gl-inet', 'WireGuard Client'), ('fritzbox', 'Permit Access')]:
            with self.subTest(target=target):
                folder = self.run_cli(target, 0)
                self.assertEqual(stat.S_IMODE(folder.stat().st_mode), 0o700)
                for name in ('home.conf', 'steps.txt'):
                    self.assertEqual(stat.S_IMODE((folder / name).stat().st_mode), 0o600)
                steps = (folder / 'steps.txt').read_text(encoding='utf-8')
                self.assert_private(steps)
                self.assertIn(instruction, steps)
                self.assertIn('backup', steps)
                self.assertIn('Undo', steps)
                body = (folder / 'home.conf').read_bytes()
                self.assertEqual(wg.parse(body), wg.parse(self.conf))
                self.assertFalse(b'never copy me' in body)
                self.run_cli(target, 1)
                self.assertTrue((folder / 'home.conf').read_bytes() == body)

    def test_router_export_from_the_app_keeps_its_ipv6_guard(self):
        profile = wg.parse(self.conf)
        node = Node.build({'type': 'wireguard', 'server': profile.endpoint_host, 'port': profile.endpoint_port,
                           'ip': '10.2.0.2', 'private-key': profile.private_key, 'public-key': profile.public_key})
        body = share.export([node], 'router-wireguard').file.content
        result = wg.parse(home_router._wireguard(body))
        self.assertEqual(result, wg.parse(body))
        self.assertIn('::/0', result.allowed_ips)

    def test_legacy_numeric_endpoints_cannot_point_back_to_the_router(self):
        for host in ('0x7f000001', '0x0', '127.0x1'):
            with self.subTest(host=host):
                with self.assertRaises(ValueError):
                    home_router._wireguard(self.conf.replace('vpn.example.org', host).encode())
                with self.assertRaises(ValueError):
                    home_router._openclash(self.link.replace('vpn.example.org', host).encode())

    def test_dual_stack_ipv6_endpoint_and_preshared_key(self):
        private, public, psk = (base64.b64encode(os.urandom(32)).decode() for _ in range(3))
        conf = (f'[Interface]\nPrivateKey = {private}\nAddress = 10.2.0.2/32, fd00::2/128\nDNS = 10.2.0.1, fd00::1\nMTU = 1280\n'
                f'[Peer]\nPublicKey = {public}\nPresharedKey = {psk}\nEndpoint = [2001:db8::1]:51820\n'
                'AllowedIPs = 0.0.0.0/0, ::/0\nPersistentKeepalive = 25\n')
        result = home_router._wireguard(conf.encode('ascii'))
        self.assertEqual(wg.parse(result), wg.parse(conf))
        self.assertIn(b'Endpoint = [2001:db8::1]:51820', result)
        self.assertIn(f'PresharedKey = {psk}'.encode('ascii'), result)

    @unittest.skipUnless(os.name == 'posix', 'Requires owner-only POSIX permissions')
    def test_one_verified_vless_node_only_for_openclash(self):
        self.write(self.link + '#private-label')
        for target in ('keenetic', 'mikrotik', 'asus-merlin', 'gl-inet', 'fritzbox'):
            self.assertFalse(self.run_cli(target, 1).exists())
        folder = self.run_cli('openwrt', 0)
        path = folder / 'home.yaml'
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        config = json.loads(path.read_bytes())
        self.assertEqual([node['type'] for node in config['proxies']], ['vless'])
        self.assertTrue(config['proxies'][0]['tls'])
        self.assertFalse(config['allow-lan'])
        self.assertFalse('private-label' in path.read_text(encoding='utf-8'))
        self.assertIn('REJECT', next(g for g in config['proxy-groups'] if g['name'] == profile.OPEN)['proxies'])
        self.assertTrue(all('DIRECT' not in group['proxies'] for group in config['proxy-groups']))
        with mock.patch('proxy_workbench.base.i18n.LANG', 'ru'):
            self.assertIn('Вернуть как было', home_router._guide('openwrt', True))
        self.assertIn('OpenClash', (folder / 'steps.txt').read_text(encoding='utf-8'))

    @unittest.skipUnless(os.name == 'posix', 'Requires owner-only POSIX permissions')
    def test_vless_reality_accepted_only_for_openwrt(self):
        pbk = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('=')
        reality = f'vless://{uuid.uuid4()}@vpn.example.org:443?security=reality&type=tcp&sni=example.com&pbk={pbk}&sid=01ab'
        self.write(reality)
        for target in ('keenetic', 'mikrotik', 'asus-merlin', 'gl-inet', 'fritzbox'):
            self.assertFalse(self.run_cli(target, 1).exists())
        folder = self.run_cli('openwrt', 0)
        config = json.loads((folder / 'home.yaml').read_bytes())
        self.assertEqual([node['type'] for node in config['proxies']], ['vless'])
        self.assertIn('reality-opts', config['proxies'][0])
        self.assertFalse(config['allow-lan'])

    def test_no_implicit_consent_or_unknown_router(self):
        self.assertFalse(self.run_cli('openwrt', 2, '--public').exists())
        self.assertFalse(self.run_cli('other', 2).exists())
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            self.assertEqual(home_router.main(['--help']), 0)
        self.assertEqual(list(self.root.iterdir()), [self.source])
        if os.name != 'posix':
            self.assertFalse(self.run_cli('openwrt', 1).exists())

    def test_reject_bad_profiles_before_making_a_folder(self):
        for text in (self.conf + 'PostUp = unsafe\n', self.conf.replace('0.0.0.0/0', '10.0.0.0/8'),
                     self.conf.replace('0.0.0.0/0', '1.2.3.4/0'), self.conf.replace('10.2.0.1', '::1'),
                     self.conf.replace('10.2.0.2/32', '10.2.0.2/32, fd00::2/128'),
                     self.conf.replace('0.0.0.0/0', '0.0.0.0/0, 2001:db8::/32'),
                     self.conf.replace('0.0.0.0/0', '0.0.0.0/0, ::/0').replace('DNS = 10.2.0.1', 'MTU = 1200'),
                     self.conf + 'x' * wg.MAX_CONF_BYTES, self.link + '&allowInsecure=1',
                     self.link.replace('vpn.example.org', '127.0.0.1'),
                     self.link.replace('tls', 'none'), self.link + '\n' + self.link, 'https://vpn.example.org/list'):
            self.write(text)
            self.assertFalse(self.run_cli('openwrt', 1).exists())

    @unittest.skipUnless(os.name == 'posix', 'Requires POSIX mode bits and symbolic links')
    def test_public_and_linked_inputs_are_rejected(self):
        self.source.chmod(0o644)
        self.assertFalse(self.run_cli('openwrt', 1).exists())
        self.source.chmod(0o600)
        path = self.source.rename(self.root / 'real')
        self.source.symlink_to(path)
        self.assertFalse(self.run_cli('openwrt', 1).exists())

    @unittest.skipUnless(os.name == 'posix', 'Requires owner-only POSIX permissions')
    def test_rejects_unsafe_xhttp_download_trailing_dot_localhost_and_extra_links(self):
        uid = str(uuid.uuid4())
        base = f'vless://{uid}@vpn.example.org:443?security=tls&type=tcp'
        bad_links = (
            f'vless://{uid}@localhost.:443?security=tls&type=tcp',
            f'vless://{uid}@sub.localhost.:443?security=tls&type=tcp',
            f'{base}&x= vless://{uid}@127.0.0.1:1080?security=none&type=tcp',
            f'{base}&x=vless://{uid}@127.0.0.1:1080?security=none&type=tcp',
        )
        bad_extras = (
            {'downloadSettings': {'address': 'vpn.example.org', 'port': 443, 'security': 'tls',
                                  'tlsSettings': {'allowInsecure': True}}},
            {'downloadSettings': {'address': 'vpn.example.org', 'port': 80, 'security': 'none'}},
            {'downloadSettings': {'address': '127.0.0.1', 'port': 443, 'security': 'tls'}},
            {'downloadSettings': {'address': 'localhost.', 'port': 443, 'security': 'tls'}},
        )
        for text in (*bad_links, *(
            f'vless://{uid}@vpn.example.org:443?security=tls&type=xhttp&sni=vpn.example.org'
            f'&extra={quote(json.dumps(extra), safe="")}' for extra in bad_extras
        )):
            with self.subTest(text=text):
                self.write(text)
                self.assertFalse(self.run_cli('openwrt', 1).exists())
        good_extra = {'downloadSettings': {'address': 'vpn.example.org', 'port': 443, 'security': 'tls',
                                           'tlsSettings': {'serverName': 'vpn.example.org'}}}
        self.write(f'vless://{uid}@vpn.example.org:443?security=tls&type=xhttp&sni=vpn.example.org'
                   f'&extra={quote(json.dumps(good_extra), safe="")}')
        folder = self.run_cli('openwrt', 0)
        self.assertTrue((folder / 'home.yaml').exists())

    @unittest.skipUnless(os.name == 'posix', 'Requires owner-only POSIX permissions')
    def test_export_cleans_up_folder_on_write_failure(self):
        real_publish = home_router.publish_private_file
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError('disk full')
            return real_publish(*args, **kwargs)

        with mock.patch.object(home_router, 'publish_private_file', side_effect=fail_second):
            self.assertFalse(self.run_cli('openwrt', 1).exists())
        self.assertTrue((self.run_cli('openwrt', 0) / 'home.conf').exists())

    @unittest.skipUnless(os.name == 'posix', 'Requires owner-only POSIX permissions')
    def test_wireguard_rejects_local_and_unspecified_endpoints_but_allows_lan(self):
        for index, endpoint in enumerate((
                '127.0.0.1:51820', '127.10.20.30:51820', '0.0.0.0:51820', '[::1]:51820', '[::]:51820',
                '[::ffff:127.0.0.1]:51820', 'localhost:51820', 'localhost.:51820', 'sub.localhost.:51820')):
            with self.subTest(endpoint=endpoint):
                self.write(self.conf.replace('vpn.example.org:51820', endpoint))
                folder = self.root / f'rejected-{index}'
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output), mock.patch('socket.getaddrinfo', side_effect=AssertionError):
                    result = home_router.main(['--own-server', 'openwrt', str(self.source), str(folder)])
                self.assertEqual(result, 1)
                self.assertFalse(folder.exists())
                self.assertIn('Endpoint points to the router itself or nowhere', output.getvalue())
                self.assert_private(output.getvalue())
        for endpoint in ('192.168.1.10:51820', '10.0.0.5:51820', '[fd00::1]:51820'):
            with self.subTest(endpoint=endpoint):
                self.write(self.conf.replace('vpn.example.org:51820', endpoint))
                folder = self.run_cli('openwrt', 0)
                self.assertIn(f'Endpoint = {endpoint}'.encode('ascii'), (folder / 'home.conf').read_bytes())
                (folder / 'home.conf').unlink()
                (folder / 'steps.txt').unlink()
                folder.rmdir()
