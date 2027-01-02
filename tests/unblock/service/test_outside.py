"""Tests for read-once detection of programs going past the VPN (service/outside.py)."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.unblock.service import outside
from proxy_workbench.unblock.service.service import Service


class ClassifierTests(unittest.TestCase):
    def test_two_programs_one_vpn_one_direct_names_only_second(self):
        samples = [
            # Program A goes through the local VPN proxy port (127.0.0.1:10808)
            outside.ConnectionSample(100, 'BrowserVPN', '/usr/bin/browser-vpn', '127.0.0.1', 51000, '127.0.0.1', 10808),
            # Program B goes directly to a public IP
            outside.ConnectionSample(200, 'DirectApp', '/usr/bin/direct-app', '192.0.2.5', 52000, '93.184.216.34', 443),
            # Own process (must be excluded)
            outside.ConnectionSample(os.getpid(), 'python', '/usr/bin/python', '192.0.2.5', 53000, '1.1.1.1', 443),
            # Private LAN / fake-IP / loopback (must be excluded)
            outside.ConnectionSample(300, 'LanApp', '/usr/bin/lan-app', '192.168.1.10', 54000, '192.168.1.1', 80),
            outside.ConnectionSample(301, 'FakeIpApp', '/usr/bin/fake-app', '198.18.0.1', 54001, '198.18.0.99', 443),
        ]
        rows = outside.classify_outside(
            samples,
            own_pids={os.getpid()},
            proxy_port=10808,
            device=False,
        )
        self.assertEqual([r['name'] for r in rows], ['DirectApp'])
        # Privacy: no remote IP or port anywhere in returned dict
        blob = repr(rows)
        self.assertNotIn('93.184.216.34', blob)
        self.assertNotIn('443', blob)
        self.assertEqual(set(rows[0].keys()), {'name', 'path', 'can_rule', 'in_direct_rules'})

    def test_whole_computer_skips_tun_sockets_and_respects_rules(self):
        samples = [
            outside.ConnectionSample(101, 'TunApp', '/usr/bin/tun-app', '198.18.0.1', 40000, '8.8.8.8', 443),
            outside.ConnectionSample(102, 'BypassApp', '/usr/bin/bypass-app', '192.168.1.20', 40001, '8.8.8.8', 443),
        ]
        rows = outside.classify_outside(
            samples,
            own_pids=set(),
            proxy_port=None,
            device=True,
            tun_ips=frozenset({'198.18.0.1'}),
            apps_mode='direct',
            direct_apps=('/usr/bin/bypass-app',),
        )
        self.assertEqual([r['name'] for r in rows], ['BypassApp'])
        self.assertTrue(rows[0]['in_direct_rules'])


class ParserTests(unittest.TestCase):
    def test_parse_proc_net_ipv4(self):
        text = (
            '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n'
            '   0: 0100007F:2A38 0100007F:C350 01 00000000:00000000 00:00000000 00000000  1000        0 12345 1\n'
            '   1: 0A0000C0:C351 22D8B85D:01BB 01 00000000:00000000 00:00000000 00000000  1000        0 67890 1\n'
            '   2: 00000000:0050 00000000:0000 0A 00000000:00000000 00:00000000 00000000  1000        0 11111 1\n'
        )
        rows = outside.parse_proc_net(text, ipv6=False, proto='tcp')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][0], 12345)
        self.assertEqual(rows[0][1], '127.0.0.1')
        self.assertEqual(rows[1][0], 67890)
        self.assertEqual(rows[1][3], '93.184.216.34')
        self.assertEqual(rows[1][4], 443)

    def test_parse_lsof(self):
        sample = (
            'p4242\n'
            'ccurl\n'
            'n192.168.1.5:55000->93.184.216.34:443\n'
            'n127.0.0.1:55001->127.0.0.1:10808\n'
        )
        rows = outside.parse_lsof(sample, path_lookup=lambda pid: '/usr/bin/curl')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].pid, 4242)
        self.assertEqual(rows[0].name, 'curl')
        self.assertEqual(rows[0].path, '/usr/bin/curl')
        self.assertEqual(rows[0].remote_ip, '93.184.216.34')
        self.assertEqual(rows[1].remote_port, 10808)

    def test_parse_lsof_unescapes_and_normalizes_macos_app_bundle(self):
        sample = (
            'p777\n'
            'cGoogle\\x20Chrome\n'
            'n192.168.1.5:55000->93.184.216.34:443\n'
        )
        rows = outside.parse_lsof(
            sample,
            path_lookup=lambda pid: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].name, 'Google Chrome')
        self.assertEqual(rows[0].path, '/Applications/Google Chrome.app')
        classified = outside.classify_outside(rows, own_pids=set(), proxy_port=10808, device=False)
        self.assertEqual(classified[0]['name'], 'Google Chrome')
        self.assertEqual(classified[0]['path'], '/Applications/Google Chrome.app')


class OutsideActionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.service = Service(Path(self.tmp.name))
        self.service.open()

    def tearDown(self):
        self.service.close()
        self.tmp.cleanup()

    def test_action_stores_nothing_and_returns_names_only(self):
        before = set(os.listdir(self.service.folder))
        fake_samples = [
            outside.ConnectionSample(500, 'ChatApp', '/Applications/ChatApp.app', '192.0.2.5', 50000, '93.184.216.34', 443),
        ]
        with patch('proxy_workbench.unblock.service.outside.read_account_connections', return_value=(fake_samples, False, '')):
            reply = self.service.act({'action': 'outside.check'})
        self.assertTrue(reply['ok'], reply)
        self.assertEqual(reply['count'], 1)
        self.assertEqual(reply['apps_mode'], 'direct')
        self.assertEqual(reply['programs'][0]['name'], 'ChatApp')
        self.assertNotIn('93.184.216.34', repr(reply))
        after = set(os.listdir(self.service.folder))
        self.assertEqual(before, after)

    def test_own_pids_includes_core_and_tool_pids(self):
        from types import SimpleNamespace

        async def noop_close():
            pass

        self.service.connection.session = SimpleNamespace(_core=SimpleNamespace(process=SimpleNamespace(pid=43210)))
        self.service.tools['helper'] = SimpleNamespace(_process=SimpleNamespace(pid=54321), node=None, close=noop_close)
        pids = outside._own_pids(self.service)
        self.assertIn(os.getpid(), pids)
        self.assertIn(43210, pids)
        self.assertIn(54321, pids)

    def test_macos_restricted_reports_honestly(self):
        with patch('proxy_workbench.unblock.connection.elevated.sees_programs', return_value=False):
            samples, limited, reason = outside._read_macos()
        self.assertEqual(samples, [])
        self.assertTrue(limited)
        self.assertEqual(reason, 'macos_restricted')


if __name__ == '__main__':
    unittest.main()
