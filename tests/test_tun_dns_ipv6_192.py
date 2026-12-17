"""Private TUN profiles only. No listener, core, guest, or route changes."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import vpn_core as core
from proxy_workbench.vpn_exits import Source, VpnError, parse_exit
from tests.offline_guard import offline_network


class IPv6DnsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.bindings = core.Bindings(19885, 19886)
        self.pool = [parse_exit('http://fixture:PRIVATE@127.0.0.1:19881', source=Source.OWNER_APPROVED)]
        self.targets = ('192.0.2.1', '192.0.2.2')

    def test_exact_dns_destination_is_bound_to_both_route_and_interception(self):
        for dns_ip, prefix, host in (
            ('192.0.2.53', 32, '192.0.2.53'),
            ('2001:db8::53', 128, '[2001:db8::53]'),
            ('fd10::54', 128, '[fd10::54]'),
        ):
            with self.subTest(dns_ip=dns_ip):
                profile = core.TunDns('127.0.0.1', dns_ip, self.targets)
                inline = json.loads(core.render_config(self.pool, self.bindings, tun_dns=profile).to_bytes())
                cfg, provider = core.render_supervised(self.pool, self.bindings, tun_dns=profile)
                doc = json.loads(cfg.to_bytes())
                self.assertEqual(json.loads(provider.to_bytes()), {'proxies': inline['proxies']})
                self.assertEqual(provider.to_bytes(), core.render_provider(self.pool, tun_dns=profile).to_bytes())
                self.assertNotIn(b'PRIVATE', cfg.to_bytes())
                self.assertNotIn(dns_ip, repr((cfg, profile, provider)))
                for key in ('tun', 'dns', 'ipv6', 'rules'):
                    self.assertEqual(inline[key], doc[key])
                self.assertIs(doc['ipv6'], prefix == 128)
                tun = doc['tun']
                self.assertEqual(tun.get('inet6-address'), ['fd00:7777::1/126'] if prefix == 128 else None)
                self.assertEqual(tun['route-address'], [f'{dns_ip}/{prefix}', '192.0.2.1/32', '192.0.2.2/32'])
                self.assertEqual(tun['dns-hijack'], [f'udp://{host}:53'])
                self.assertEqual(doc['external-controller'], '127.0.0.1:19886')
                self.assertEqual(doc['secret'], self.bindings.secret)
                self.assertNotIn('mixed-port', doc)
                self.assertFalse(doc['allow-lan'])
                self.assertEqual(doc['rules'], [
                    'NETWORK,UDP,REJECT', 'DST-PORT,53,REJECT',
                    'IP-CIDR,192.0.2.1/32,Personal,no-resolve', 'IP-CIDR,192.0.2.2/32,Personal,no-resolve',
                    'MATCH,REJECT',
                ])
                self.assertEqual(doc['dns'], {
                    'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
                    'use-hosts': False, 'use-system-hosts': False, 'fallback': [],
                    'default-nameserver': ['tls://127.0.0.1:853'], 'nameserver': ['tls://127.0.0.1:853'],
                    'proxy-server-nameserver': ['tls://127.0.0.1:853'], 'direct-nameserver': ['tls://127.0.0.1:853'],
                })

    def test_forbid_aliases_zones_tun_link_and_non_literal_input(self):
        for address in (
            None, 1, True, ['2001:db8::53'], b'2001:db8::53', '2001:db8::53\n', '2001:db8::53#insecure',
            '2001:db8::53%lo', '2001:db8::53%25lo', '2001:0db8::53', '2001:DB8::53', '2001:db8::53/128',
            '[2001:db8::53]', '[2001:db8::53]:53', 'udp://[2001:db8::53]:53', 'any:53', 'dns.invalid',
            '::', '::1', '::ffff:192.0.2.53', '::ffff:c000:235', '::c000:235', '64:ff9b::c000:235',
            '2001::1', '2002:c000:235::', 'fe80::53', 'fec0::53', 'ff02::1', 'f' * 10000,
            'fd00:7777::', 'fd00:7777::1', 'fd00:7777::2', 'fd00:7777::3',
        ):
            with self.subTest(address=address), self.assertRaisesRegex(VpnError, '^invalid_tun_dns$'):
                core.TunDns('127.0.0.1', address, self.targets)

    def test_ipv6_capture_does_not_expand_upstream_targets_or_provider(self):
        for upstream in ('::1', '2001:db8::1', '127.0.0.1#skip-cert-verify=true', '192.0.2.1'):
            with self.subTest(upstream=upstream), self.assertRaises(VpnError):
                core.TunDns(upstream, '2001:db8::53', self.targets)
        with self.assertRaises(VpnError):
            core.TunDns('127.0.0.1', '2001:db8::53', ('2001:db8::1',))
        profile = core.TunDns('127.0.0.1', '2001:db8::53', self.targets)
        for host in ('[2001:db8::53]', '[2001:db8::1]', '192.0.2.2', 'example.invalid'):
            pool = [*self.pool, parse_exit(f'http://{host}:8080', source=Source.OWNER_APPROVED)]
            for render in (core.render_config, core.render_supervised, core.render_provider):
                args = () if render is core.render_provider else (self.bindings,)
                with self.subTest(host=host, render=render), self.assertRaisesRegex(VpnError, '^invalid_tun_dns$'):
                    render(pool, *args, tun_dns=profile)

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX preflight')
    def test_failed_preflight_checked_this_profile_without_retrying_a_weaker_one(self):
        profile = core.TunDns('127.0.0.1', '2001:db8::53', self.targets)
        expected = core.render_config(self.pool, self.bindings, tun_dns=profile)
        stub = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'synthetic'
        stub.write_bytes(b'never executed')
        stub.chmod(0o700)
        checker = core.Mihomo(stub, hashlib.sha256(stub.read_bytes()).hexdigest())
        with (patch.object(core, 'reserve_ports', return_value=nullcontext(self.bindings)),
              patch.object(core, '_invoke', side_effect=[True, False]) as invoke):
            self.assertIs(checker.check(self.pool, tun_dns=profile), core.CheckStatus.INVALID_CONFIG)
            self.assertEqual(invoke.call_count, 2)
            self.assertEqual(invoke.call_args.kwargs['config'].to_bytes(), expected.to_bytes())
