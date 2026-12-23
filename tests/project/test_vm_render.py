"""Static guest checks and a pipe-only test of its SOCKS5 byte exchange."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import SHELL_FIXTURE_TIMEOUT


RENDERER = Path(__file__).resolve().parents[2] / 'packaging' / 'vm_lab' / 'render.py'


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

    def test_only_fixed_in_memory_documents_and_two_variable_values(self):
        files = self.files()
        self.assertEqual(set(files), {'config.json', 'provider-a.json', 'provider-b.json',
                                      'provider-socks-bad.json', 'provider-socks-good.json'})
        self.assertEqual(files, self.files())
        changed = self.render('a' * 32, 'b' * 32)
        for name, payload in files.items():
            self.assertIs(type(payload), bytes)
            key, value = ((self.secret, 'a' * 32) if name == 'config.json' else (self.password, 'b' * 32))
            if name == 'provider-socks-bad.json':
                key, value = '0' + key[1:], '0' + value[1:]
            self.assertEqual(payload.count(key.encode()), 1)
            self.assertEqual(payload.replace(key.encode(), value.encode()), changed[name])

    def test_allow_only_the_single_documentation_host(self):
        config = json.loads(self.files()['config.json'])
        self.assertEqual(config['mode'], 'rule')
        self.assertEqual(config['tun'], {
            'enable': True, 'device': 'pwbtest0', 'stack': 'gvisor',
            'auto-route': True, 'route-address': ['192.0.2.1/32', '2001:db8::1/128'],
            'inet6-address': ['fd00:7777::1/126'],
            'auto-detect-interface': False, 'auto-redirect': False, 'dns-hijack': [],
        })
        self.assertTrue(config['ipv6'])
        self.assertFalse(config['dns']['enable'] or config['sniffer']['enable'])
        self.assertEqual(config['rules'], [
            'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
            'IP-CIDR6,2001:db8::1/128,REJECT,no-resolve',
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
        self.assertEqual(config['external-controller'], '127.0.0.1:0')
        self.assertEqual(config['secret'], self.secret)
        self.assertFalse(config['allow-lan'] or config['geo-auto-update'] or config['profile']['store-selected'])
        self.assertEqual(config['log-level'], 'info')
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
        for suffix, password in (('good', self.password), ('bad', '0' + self.password[1:])):
            self.assertEqual(json.loads(files[f'provider-socks-{suffix}.json']), {'proxies': [{
                'name': 'lab-socks-' + suffix, 'type': 'socks5', 'server': '127.0.0.1', 'port': 19883,
                'username': 'fixture', 'password': password, 'udp': False,
            }]})

    def test_no_overrides_or_arbitrary_credentials(self):
        for bad in (None, False, 32, b'a' * 32, 'a' * 31, 'a' * 33, 'F' * 32, 'g' * 32,
                    '0' * 32 + '\n', 'PRIVATE\nallow-lan: true', '０' * 32):
            for args in ((bad, self.password), (self.secret, bad)):
                with self.assertRaisesRegex(ValueError, '^invalid_lab_credentials$'):
                    self.render(*args)
        with self.assertRaises(TypeError):
            self.render(self.secret, self.password, destination='192.0.2.2')

    def test_guest_payloads_are_framed_dns_and_reserved_version_udp(self):
        with patch.object(sys, 'path', [str(RENDERER.parents[1]), *sys.path]):
            from vm_lab import prepare
        probes = prepare.probe_payloads()
        self.assertEqual(set(probes), {'udp_dns', 'tcp_dns', 'udp_443'})
        question = bytes.fromhex('5057 0100 0001 0000 0000 0000') + b'\x03pwb\x07invalid\0\0\x01\0\x01'
        self.assertEqual(probes['udp_dns'], question)
        self.assertEqual(probes['tcp_dns'], len(question).to_bytes(2, 'big') + question)
        packet = probes['udp_443']
        self.assertEqual(len(packet), 1200)
        self.assertEqual(packet[:5], bytes.fromhex('c0 0a0a0a0a'))
        self.assertEqual(packet[5:23], b'\x08pwb-test\x08vm-probe')
        self.assertFalse(any(packet[23:]))

    def test_negative_checks_share_the_one_shot_positive_control(self):
        script = RENDERER.with_name('guest-init').read_text(encoding='ascii')
        deliver = script.split('deliver() {', 1)[1].split('\n}', 1)[0]
        self.assertEqual(deliver.count('respond '), 1)
        ordered = ['respond "$1" "$2" &', 'probe udp_dns UDP 53', 'probe udp_443 UDP 443',
                   'probe tcp_dns TCP 53', 'probe tcp_v6 TCP 80 v6', '192.0.2.1 80 >receipt', 'wait "$fixture"']
        offsets = [deliver.index(item) for item in ordered]
        self.assertEqual(offsets, sorted(offsets))
        probe = script.split('probe() {', 1)[1].split('\n}', 1)[0]
        self.assertEqual(probe.count('listening || fail'), 2)
        self.assertIn('ip -6 route replace 2001:db8::1/128 dev pwbtest0 || fail', probe)
        self.assertIn('ip -6 route get 2001:db8::1', probe)
        self.assertIn('nc -n -w 1 2001:db8::1 80', probe)
        self.assertIn('rejected "$2" "$3" "$family" && fail stale_verdict', probe)
        self.assertIn('[ "$end_tx" -gt "$start_tx" ] || fail', probe)
        self.assertIn('rejected "$2" "$3" "$family" || fail', probe)
        self.assertIn('[ ! -s probe_reply ] || fail', probe)
        self.assertIn(f'0100007F:{19882:04X} ', script)
        self.assertNotIn('cat private.log', script)
        after = script.split('deliver C 19882\n', 1)[1]
        self.assertEqual([line for line in after.splitlines() if line.startswith('note ')][:6],
                         ['note udp_dns_reject 1', 'note udp_443_reject 1', 'note tcp_dns_reject 1',
                          'note provider_attempts 0', 'note ipv6 rejected', 'note delivered 3'])
        self.assertIn('note delivered 3\nsocks_control bad b\nnote socks_bad_password rejected\n'
                      'socks_control good socks-bad\nnote socks_auth accepted\nnote socks_delivered 1\n', after)
        self.assertIn('nc -n -l -w 8 -s 127.0.0.1 -p 19883', script)
        self.assertIn('[ "$after" -gt "$before" ] || fail socks_no_tun', script)


@unittest.skipUnless(os.name == 'posix', 'guest parser requires a POSIX shell')
class SocksExchangeTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        with patch.object(sys, 'path', [str(RENDERER.parents[1]), *sys.path]):
            from vm_lab import prepare
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        password = '0' * 32
        for name, value in prepare.socks_frames(password).items():
            (self.home / name).write_bytes(value)
        self.files = prepare.render_lab('2' * 32, password)
        # Extract just the two stream functions. No init, server, core or network.
        script = RENDERER.with_name('guest-init').read_text(encoding='ascii')
        self.fragment = script[script.index('read_hex() {'):script.index('socks_serve() {')]
        self.assertNotIn('nc ', self.fragment)
        self.assertNotIn('/run/', self.fragment)
        self.connect = bytes.fromhex('05 01 00 01 c0 00 02 01 00 50')
        self.request = b'GET /D HTTP/1.1\r\nHost: 192.0.2.1\r\n\r\n'

    def auth(self, case):
        entry, = json.loads(self.files[f'provider-socks-{case}.json'])['proxies']
        user, password = entry['username'].encode(), entry['password'].encode()
        return bytes([1, len(user)]) + user + bytes([len(password)]) + password

    def exchange(self, data, status):
        result = subprocess.run(['/bin/sh', '-c', self.fragment + '\nsocks_exchange\n'],
                                cwd=self.home, input=data, capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT,
                                env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
        self.assertEqual(result.returncode, status)
        self.assertEqual(result.stderr, b'')
        return result.stdout

    def test_password_method_is_mandatory_and_correct_login_delivers_one_marker(self):
        reply = bytes.fromhex('05 02 01 00 05 00 00 01 7f 00 00 01 4d ab')
        marker = b'HTTP/1.1 200 OK\r\nContent-Length: 1\r\nConnection: close\r\n\r\nD'
        for hello in ('050102', '05020002', '05020200'):
            wire = bytes.fromhex(hello) + self.auth('good') + self.connect + self.request
            self.assertEqual(self.exchange(wire, 0), reply + marker)
        self.assertEqual(self.exchange(bytes.fromhex('050100'), 11), bytes.fromhex('05 ff'))

    def test_only_the_deliberately_wrong_password_counts_as_the_negative_control(self):
        auth = self.auth('good')
        bad = self.auth('bad')
        self.assertEqual(sum(a != b for a, b in zip(auth, bad, strict=True)), 1)
        self.assertEqual(auth[:10], bad[:10])
        for frame, status in ((bad, 13), (auth.replace(b'fixture', b'invalid'), 14),
                              (auth[:-1], 14), (auth[:-1] + b'f', 14)):
            self.assertEqual(self.exchange(bytes.fromhex('050102') + frame, status),
                             bytes.fromhex('05 02 01 01'))

    def test_other_addresses_ports_and_commands_cannot_get_a_marker(self):
        prefix = bytes.fromhex('050102') + self.auth('good')
        for index, value in ((1, 3), (3, 4), (7, 2), (9, 53)):
            command = bytearray(self.connect)
            command[index] = value
            self.assertEqual(self.exchange(prefix + command + self.request, 15), bytes.fromhex('05 02 01 00'))
        self.assertNotIn(b'200 OK', self.exchange(prefix + self.connect + self.request.replace(b'/D', b'/X'), 16))
