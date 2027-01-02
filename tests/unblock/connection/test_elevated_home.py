"""Unit tests for HomeGatewayJournal, elevated_home forwarders, helper hook, and CI script guards."""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from proxy_workbench.network.recovery import HomeGatewayJournal
from proxy_workbench.unblock.connection import elevated_home
from proxy_workbench.unblock.nodes.model import UnblockError


ROOT = Path(__file__).resolve().parents[3]


class JournalTests(unittest.TestCase):
    def test_record_read_update_restore_and_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'journal.json'
            journal = HomeGatewayJournal(path, scope='home-gateway')
            self.assertFalse(journal.needs_recovery())
            journal.record_before({
                'platform': 'macos',
                'scope': 'home-gateway',
                'pid': 1234,
                'interface': 'en0',
                'tun_interface': 'utun2',
                'lan_host': '192.168.1.10',
                'lan_network': '192.168.1.0/24',
                'devices': ['192.168.1.50'],
                'previous': {'ip_forwarding': 0, 'pf_anchor': elevated_home.MAC_ANCHOR, 'pf_token': None},
            })
            self.assertTrue(journal.needs_recovery())
            journal.mark_active(pf_token='98765')
            rec = journal.read()
            self.assertEqual(rec['previous']['pf_token'], '98765')
            restored = []
            self.assertTrue(journal.restore(restored.append))
            self.assertEqual(len(restored), 1)
            self.assertFalse(journal.needs_recovery())
            self.assertFalse(path.exists())

    def test_rejects_tampered_or_injection_journal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'journal.json'
            journal = HomeGatewayJournal(path, scope='home-gateway')
            path.write_text('{"version":1,"platform":"macos","scope":"home-gateway","active":true,"pid":1,'
                            '"started_at":1,"interface":"en0; rm -rf /","tun_interface":"utun0",'
                            '"lan_host":"192.168.1.10","lan_network":"192.168.1.0/24","devices":["192.168.1.20"],'
                            '"previous":{"ip_forwarding":0}}')
            self.assertIsNone(journal.read())
            self.assertFalse(journal.needs_recovery())
            # Reject non-finite started_at (NaN / Infinity).
            path.write_text('{"version":1,"platform":"macos","scope":"home-gateway","active":true,"pid":1,'
                            '"started_at":NaN,"interface":"en0","tun_interface":"utun0",'
                            '"lan_host":"192.168.1.10","lan_network":"192.168.1.0/24","devices":["192.168.1.20"],'
                            '"previous":{"ip_forwarding":0}}')
            self.assertIsNone(journal.read())
            self.assertFalse(journal.needs_recovery())
            path.write_text('{"version":1,"platform":"macos","scope":"home-gateway","active":true,"pid":1,'
                            '"started_at":Infinity,"interface":"en0","tun_interface":"utun0",'
                            '"lan_host":"192.168.1.10","lan_network":"192.168.1.0/24","devices":["192.168.1.20"],'
                            '"previous":{"ip_forwarding":0}}')
            self.assertIsNone(journal.read())


class ElevatedHomeTests(unittest.TestCase):
    REQ = dict(
        interface='en0',
        tun_interface='utun2',
        lan_host='192.168.1.10',
        lan_network='192.168.1.0/24',
        devices=['192.168.1.50'],
    )

    def test_validation_rejects_virtual_public_and_bad_names(self):
        ok = elevated_home.validate_request(self.REQ, platform='macos')
        self.assertEqual(ok['devices'], ('192.168.1.50',))
        for bad in (
            dict(self.REQ, interface='utun0'),
            dict(self.REQ, interface='en0; id'),
            dict(self.REQ, tun_interface='eth0'),
            dict(self.REQ, lan_host='8.8.8.8'),
            dict(self.REQ, devices=['192.168.1.10']),
            dict(self.REQ, devices=['192.168.2.50']),
            dict(self.REQ, devices=[]),
        ):
            with self.subTest(bad=bad), self.assertRaises(UnblockError):
                elevated_home.validate_request(bad, platform='macos')

    def test_mac_forwarder_lifecycle_fail_closed_and_crash_recovery(self):
        calls = []

        def fake_run(argv, *, text=None, timeout=10):
            calls.append((argv, text))
            if argv[:2] == ['/usr/sbin/sysctl', '-n']:
                return 0, '0\n'
            if argv == ['/sbin/pfctl', '-E']:
                return 0, 'Token : 424242\n'
            return 0, ''

        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / 'mac-journal.json'
            journal = HomeGatewayJournal(jpath, scope='home-gateway')
            fwd = elevated_home.MacHomeForwarder(journal, runner=fake_run)
            req = elevated_home.validate_request(self.REQ, platform='macos')
            res = fwd.start(req)
            self.assertTrue(res['active'])
            self.assertTrue(journal.needs_recovery())
            # On macOS/BSD PF, nat rules MUST precede filter (block/pass) rules.
            on_rules = fwd.pf_rules(req, vpn_up=True)
            self.assertLess(on_rules.index('nat on '), on_rules.index('block drop '))
            self.assertIn('block drop out quick on ! utun2 inet from 192.168.1.0/24 to ! 192.168.1.0/24', on_rules)
            # Fail closed on VPN drop
            fwd.set_vpn_up(False)
            down_rules = calls[-1][1]
            self.assertIn('block drop', down_rules)
            self.assertNotIn('pass in', down_rules)
            self.assertNotIn('nat on ', down_rules)
            # Simulated crash: new forwarder instance reads the persisted journal and restores everything
            restarted = elevated_home.MacHomeForwarder(HomeGatewayJournal(jpath, scope='home-gateway'), runner=fake_run)
            self.assertTrue(restarted.recover())
            self.assertFalse(journal.needs_recovery())
            flat = [argv for argv, _ in calls]
            self.assertIn(['/sbin/pfctl', '-X', '424242'], flat)
            self.assertIn(['/usr/sbin/sysctl', '-w', 'net.inet.ip.forwarding=0'], flat)

    def test_failed_restore_preserves_journal_on_all_platforms(self):
        with tempfile.TemporaryDirectory() as tmp:
            # macOS
            mac_j = HomeGatewayJournal(Path(tmp) / 'mac.json', scope='home-gateway')
            mac_j.record_before({
                'platform': 'macos', 'scope': 'home-gateway', 'pid': 1, 'interface': 'en0',
                'tun_interface': 'utun0', 'lan_host': '192.168.1.10', 'lan_network': '192.168.1.0/24',
                'devices': ['192.168.1.50'], 'previous': {'ip_forwarding': 0, 'pf_anchor': elevated_home.MAC_ANCHOR},
            })
            with self.assertRaises(UnblockError):
                elevated_home.MacHomeForwarder(mac_j, runner=lambda *a, **k: (1, 'denied')).recover()
            self.assertTrue(mac_j.needs_recovery())

            # Windows
            win_j = HomeGatewayJournal(Path(tmp) / 'win.json', scope='home-gateway')
            win_j.record_before({
                'platform': 'windows', 'scope': 'home-gateway', 'pid': 1, 'interface': 'Ethernet',
                'tun_interface': 'pwbopen0', 'lan_host': '192.168.1.10', 'lan_network': '192.168.1.0/24',
                'devices': ['192.168.1.50'], 'previous': {'interface_forwarding': {'Ethernet': 'Disabled'}},
            })
            with self.assertRaises(UnblockError):
                elevated_home.WindowsHomeForwarder(win_j, runner=lambda *a, **k: (1, 'denied')).recover()
            self.assertTrue(win_j.needs_recovery())

            # Linux
            lin_j = HomeGatewayJournal(Path(tmp) / 'lin.json', scope='home-gateway')
            lin_j.record_before({
                'platform': 'linux', 'scope': 'home-gateway', 'pid': 1, 'interface': 'eth0',
                'tun_interface': 'pwbopen0', 'lan_host': '192.168.1.10', 'lan_network': '192.168.1.0/24',
                'devices': ['192.168.1.50'], 'previous': {'ip_forwarding': 0, 'nft_table': elevated_home.LINUX_NFT_TABLE},
            })
            with self.assertRaises(UnblockError):
                elevated_home.LinuxHomeForwarder(lin_j, runner=lambda *a, **k: (1, 'denied')).recover()
            self.assertTrue(lin_j.needs_recovery())

    def test_windows_forwarder_rules_and_restore(self):
        cmds = []
        envs = []

        def fake_run(argv, *, text=None, timeout=10, env=None):
            cmds.append(argv[-1])
            envs.append(env)
            if 'Get-NetIPInterface' in argv[-1]:
                return 0, 'Disabled\n'
            return 0, ''

        with tempfile.TemporaryDirectory() as tmp:
            journal = HomeGatewayJournal(Path(tmp) / 'win-journal.json', scope='home-gateway')
            fwd = elevated_home.WindowsHomeForwarder(journal, runner=fake_run)
            req = elevated_home.validate_request(dict(self.REQ, tun_interface='pwbopen0'), platform='windows')
            with mock.patch.dict(os.environ, {'PSModulePath': 'C:\\PowerShell7\\Modules'}, clear=False):
                fwd.start(req)
            self.assertTrue(journal.needs_recovery())
            # BlockOther must use complement ranges so it never overrides AllowNamed.
            self.assertIn('AllowNamed', cmds[-1])
            self.assertIn('BlockOther', cmds[-1])
            self.assertIn('192.168.1.0-192.168.1.49', cmds[-1])
            self.assertIn('192.168.1.51-192.168.1.255', cmds[-1])
            self.assertNotIn("-RemoteAddress '192.168.1.0/24'", cmds[-1])
            # PSModulePath must be stripped for Windows PowerShell 5.1.
            self.assertFalse(any(k.upper() == 'PSMODULEPATH' for k in (envs[-1] or {})))
            fwd.set_vpn_up(False)
            self.assertIn('BlockAll', cmds[-1])
            self.assertNotIn('AllowNamed', cmds[-1])
            fwd.stop()
            self.assertFalse(journal.needs_recovery())
            self.assertIn('Remove-NetNat', cmds[-1])
            self.assertIn('-Forwarding Disabled -ErrorAction Stop', cmds[-1])

    def test_linux_forwarder_rules_and_restore(self):
        calls = []

        def fake_run(argv, *, text=None, timeout=10):
            calls.append((argv, text))
            if argv[:2] == ['/usr/sbin/sysctl', '-n']:
                return 0, '0\n'
            return 0, ''

        with tempfile.TemporaryDirectory() as tmp:
            journal = HomeGatewayJournal(Path(tmp) / 'lin-journal.json', scope='home-gateway')
            fwd = elevated_home.LinuxHomeForwarder(journal, runner=fake_run)
            req = elevated_home.validate_request(dict(self.REQ, tun_interface='pwbopen0'), platform='linux')
            with mock.patch('proxy_workbench.unblock.connection.elevated_home.Path.read_text', return_value='0\n'):
                fwd.start(req)
            self.assertTrue(journal.needs_recovery())
            # Must drop any non-named/spoofed source IP on iface, not only ip saddr {net}.
            self.assertIn('iifname "en0" drop', calls[-2][1])
            self.assertNotIn('iifname "en0" ip saddr 192.168.1.0/24 drop', calls[-2][1])
            fwd.set_vpn_up(False)
            self.assertNotIn('masquerade', calls[-1][1])
            fwd.stop()
            self.assertFalse(journal.needs_recovery())

    def test_register_hook_gates_start_when_unreleased(self):
        registry = {}
        with tempfile.TemporaryDirectory() as tmp:
            ext = elevated_home.register(registry, folder=tmp, runner=lambda *a, **k: (0, '0\n'))
            self.assertEqual(set(registry), set(elevated_home.OPERATIONS))
            st = registry['home.status']({})
            self.assertFalse(st['released'])
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop('PROXY_WORKBENCH_HOME_EVERYTHING_TRIAL', None)
                with self.assertRaises(UnblockError):
                    registry['home.start'](self.REQ)
            ext.close()

    def test_native_check_scripts_parse_and_refuse_outside_ci(self):
        for rel in ('packaging/native_checks/home_gateway.py', 'packaging/native_checks/nearby_linux.py'):
            script = ROOT / rel
            ast.parse(script.read_text(encoding='utf-8'))
            env = {k: v for k, v in os.environ.items() if k not in ('GITHUB_ACTIONS', 'RUNNER_ENVIRONMENT')}
            done = subprocess.run([sys.executable, '-B', str(script)], env=env, capture_output=True, text=True, timeout=15)
            self.assertEqual(done.returncode, 2, done.stderr)


if __name__ == '__main__':
    unittest.main()
