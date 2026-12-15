"""Static checks of the isolated VM fixture. Never launch a process or bind a port."""
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

from tests.offline_guard import offline_network


RENDERER = Path(__file__).resolve().parents[1] / 'packaging' / 'vm_lab' / 'render.py'


class VmRenderTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        for call in ('socket.socket', 'socket.getaddrinfo', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError('unexpected I/O')))
        self.render = runpy.run_path(str(RENDERER))['render_lab']
        self.secret = '0123456789abcdef' * 2
        self.password = 'fedcba9876543210' * 2

    def files(self):
        with patch('builtins.open', side_effect=AssertionError('unexpected file access')):
            return self.render(self.secret, self.password)

    def test_only_three_in_memory_documents_and_two_variable_values(self):
        files = self.files()
        self.assertEqual(set(files), {'config.json', 'provider-a.json', 'provider-b.json'})
        self.assertEqual(files, self.files())
        changed = self.render('a' * 32, 'b' * 32)
        for name, payload in files.items():
            self.assertIs(type(payload), bytes)
            key, value = ((self.secret, 'a' * 32) if name == 'config.json' else (self.password, 'b' * 32))
            self.assertEqual(payload.count(key.encode()), 1)
            self.assertEqual(payload.replace(key.encode(), value.encode()), changed[name])

    def test_allow_only_the_single_documentation_host(self):
        config = json.loads(self.files()['config.json'])
        self.assertEqual(config['mode'], 'rule')
        self.assertEqual(config['tun'], {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': ['192.0.2.1/32'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        })
        self.assertFalse(config['ipv6'] or config['dns']['enable'] or config['sniffer']['enable'])
        self.assertEqual(config['rules'], [
            'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            'IP-CIDR,192.0.2.1/32,Personal,no-resolve', 'MATCH,REJECT',
        ])

    def test_no_other_listeners_or_remote_provider(self):
        files = self.files()
        config = json.loads(files['config.json'])
        self.assertEqual(set(config), {
            'mode', 'allow-lan', 'bind-address', 'external-controller', 'secret', 'log-level',
            'geo-auto-update', 'profile', 'ipv6', 'dns', 'sniffer', 'tun', 'proxy-providers',
            'proxy-groups', 'rules',
        })
        self.assertEqual(config['bind-address'], '127.0.0.1')
        self.assertEqual(config['external-controller'], '127.0.0.1:19871')
        self.assertEqual(config['secret'], self.secret)
        self.assertFalse(config['allow-lan'] or config['geo-auto-update'] or config['profile']['store-selected'])
        self.assertEqual(config['log-level'], 'silent')
        self.assertEqual(config['proxy-providers'], {
            'Approved': {'type': 'file', 'path': './approved.json', 'health-check': {'enable': False}},
        })
        self.assertEqual(config['proxy-groups'], [{'name': 'Personal', 'type': 'select', 'use': ['Approved']}])
        self.assertNotIn(self.password.encode(), files['config.json'])
        for suffix, port in (('a', 19881), ('b', 19882)):
            payload = files[f'provider-{suffix}.json']
            self.assertNotIn(self.secret.encode(), payload)
            self.assertEqual(json.loads(payload), {'proxies': [{
                'name': 'lab-' + suffix, 'type': 'http', 'server': '127.0.0.1', 'port': port,
                'username': 'fixture', 'password': self.password, 'tls': False,
            }]})

    def test_no_overrides_or_arbitrary_credentials(self):
        for bad in (None, False, 32, b'a' * 32, 'a' * 31, 'a' * 33, 'F' * 32, 'g' * 32,
                    '0' * 32 + '\n', 'PRIVATE\nallow-lan: true', '０' * 32):
            for args in ((bad, self.password), (self.secret, bad)):
                with self.assertRaisesRegex(ValueError, '^invalid_lab_credentials$'):
                    self.render(*args)
        with self.assertRaises(TypeError):
            self.render(self.secret, self.password, destination='192.0.2.2')
