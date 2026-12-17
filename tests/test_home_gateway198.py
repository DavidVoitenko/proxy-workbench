"""Private LAN gateway generation, approval boundaries and read-only status."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__, vpn_linux_firewall as firewall, vpn_linux_status as status
from tests import test_linux_guard193 as manual


_BASE = ('--systemd', 'arm64', '--always-on', '--confirm-network-loss')
_CLIENT = '192.168.65.10@02:05:04:03:02:01'
_SECOND = '192.168.65.11@02:05:04:03:02:02'
_HOME = ('--home-link', 'homewan0', '--home-address', '192.168.65.1/24',
         '--confirm-home', '--home-client', _CLIENT)


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class HomeGateway(unittest.TestCase):
    setUp = manual.Guard.setUp
    cli = manual.Guard.cli

    def test_exact_client_list_and_separate_grant(self):
        opts = (*_BASE, *_HOME, '--home-client', _SECOND)
        plan = self.cli(*opts)
        self.assertEqual((plan['scope'], plan['devices']), ('linux_home_gateway', 2))
        self.assertFalse(plan['applied'] or plan['written'] or self.target.exists())
        self.assertEqual(plan['other_forwarding'], 'blocked')
        self.assertNotIn(_CLIENT, str(plan))
        for index, value in ((-1, '192.168.65.12@02:05:04:03:02:02'), (-1, '192.168.65.11@02:05:04:03:02:03'),
                             (opts.index('homewan0'), 'lan0'), (opts.index('192.168.65.1/24'), '192.168.65.2/24')):
            changed = list(opts)
            changed[index] = value
            self.assertEqual(self.cli(*changed, '--confirm', plan['confirmation'], success=False)['error'], 'plan_changed')
        self.assertFalse(self.target.exists())
        self.assertTrue(self.cli(*opts, '--confirm', plan['confirmation'])['written'])
        files = {f.name: f.read_bytes() for f in self.target.iterdir()}
        self.assertEqual({name:hashlib.sha256(raw).hexdigest() for name, raw in files.items()}, plan['sha256'])
        self.assertNotIn(b'private-marker', b''.join(files.values()))
        self.assertIn(b'Wants=proxy-workbench-home.service', files['proxy-workbench-tun.service'])
        home = files['proxy-workbench-home.service']
        self.assertIn(b'BindsTo=proxy-workbench-tun.service proxy-workbench-guard.service', home)
        self.assertIn(b'/proc/sys/net/ipv4/ip_forward', home)
        self.assertIn(b'home-ready.py stop', home)
        self.assertIn(plan['sha256']['home-ready.py'].encode(), files['home.sha256'])
        compile(files['home-ready.py'], 'home-ready.py', 'exec')
        table, lines = firewall._approved_rules(files['enable.nft'].decode(), files['remove.nft'].decode())
        self.assertEqual(table, plan['table'])
        self.assertIn('type filter hook forward priority 0; policy drop;', lines)
        self.assertIn('iifname "homewan0" counter drop', lines)
        for peer in (_CLIENT, _SECOND):
            ip, mac = peer.split('@')
            prefix = f'iifname "homewan0" oifname "pwbtun0" ether saddr {mac} ip saddr {ip}'
            self.assertEqual([x.removeprefix(prefix) for x in lines if x.startswith(prefix)],
                             [' meta l4proto 6 counter accept', ' udp dport 53 counter accept'])
        self.assertFalse(any('masquerade' in line or 'policy accept' in line and 'forward' in line for line in lines))
        self.assertIn(hashlib.sha256('\n'.join(lines).encode()).hexdigest().encode(), files['home-ready.py'])

    def test_malformed_or_broad_routes_never_publish(self):
        for args in (_HOME, _HOME[:-3] + _HOME[-2:] + _BASE, (*_BASE, '--confirm-home'),
                     (*_BASE, *_HOME, '--home-client', _CLIENT), (*_BASE, *_HOME, '--home-client', _SECOND[:-2] + '01')):
            self.cli(*args, success=False)
        for value in ('lo', 'all', 'default', 'pwbtun0', 'wg0', 'a;b', 'a.b', 'a/b', 'bridge\n', 'x' * 16):
            self.cli(*_BASE, '--home-link', value, *_HOME[2:], success=False)
        for value in ('192.168.65.1', '192.168.65.0/24', '192.168.65.1/16', '93.184.216.1/24', '::1/128'):
            self.cli(*_BASE, *_HOME[:3], value, *_HOME[4:], success=False)
        for value in ('192.168.65.10', '192.168.65.1@02:05:04:03:02:01', '192.168.65.255@02:05:04:03:02:01',
                      '192.168.67.9@02:05:04:03:02:01', '192.168.65.10@00:00:00:00:00:00',
                      '192.168.65.10@ff:ff:ff:ff:ff:ff', _CLIENT + ' accept'):
            self.cli(*_BASE, *_HOME[:-1], value, success=False)
        self.assertFalse(self.target.exists())

    def test_full_selection_fits_and_tampering_is_not_verified(self):
        clients = [f'10.25.0.{i}@02:01:02:03:04:{i:02x}' for i in range(2, 19)]
        with self.assertRaises(ValueError):
            firewall.home_selection('lan1', '10.25.0.1/24', clients)
        options = [*_BASE, '--confirm-home', '--home-link', 'lan1', '--home-address', '10.25.0.1/24']
        for client in clients[:-1]:
            options += ['--home-client', client]
        plan = self.cli(*options)
        self.cli(*options, '--confirm', plan['confirmation'])
        text, remove = [(self.target / n).read_text() for n in ('enable.nft', 'remove.nft')]
        self.assertLess(len(text), 16384)
        self.assertEqual(firewall._approved_rules(text, remove)[0], plan['table'])
        for altered in (text.replace('policy drop', 'policy accept'), text.replace('udp dport 53', 'udp dport 443'),
                        text.replace('ether saddr 02:01:02:03:04:02 ', ''), text + 'accept\n'):
            with self.assertRaises(ValueError):
                firewall._approved_rules(altered, remove)


class HomeStatus(unittest.TestCase):
    def test_local_check_needs_both_baseline_and_home_unit(self):
        fake = SimpleNamespace(platform='linux', argv=[])
        user = SimpleNamespace(geteuid=lambda:1000, getuid=lambda:1000, getegid=lambda:1000, getgid=lambda:1000)
        with patch.object(status, 'sys', fake), patch.object(status, 'os', user):
            for ready, service, code in ((True, 'active', 0), (False, 'active', 1),
                                         (True, 'failed', 1), (True, 'unknown', 2)):
                out = io.StringIO()
                with (patch.object(status, '_snapshot', return_value=dict(ready=ready)),
                      patch.object(status, '_unit', return_value=(service,None)) as read, redirect_stdout(out)):
                    self.assertEqual(__main__.main(['vpn-policy','linux-status','--home']), code)
                read.assert_called_once_with(status._HOME)
                self.assertEqual(json.loads(out.getvalue()), dict(ready=code==0, home_unit=service))
