"""Synthetic route exports only. Nothing reads the live network, processes or OS commands."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import i18n
from proxy_workbench.vpn import conflicts as vc
from tests.support.offline_guard import offline_network


# Names chosen so that a name-based detector would be wrong in both directions.
PRIVATE = ('wg-private', 'tun-private', 'lan-private', 'eth-private', 'utun-private', 'en-private',
           '192.0.2.', '198.51.100.', '203.0.113.', '10.8.0.', '10.66.', '2001:db8', 'fe80::',
           'a0:b1:c2', 'proxy.invalid', 'Intel(R)', 'secret-value')

LINUX_CONFLICT = """\
default via 192.0.2.1 dev lan-private proto dhcp metric 100
0.0.0.0/1 dev eth-private scope link
128.0.0.0/1 dev eth-private scope link
198.51.100.7 via 192.0.2.1 dev lan-private
192.0.2.0/24 dev lan-private proto kernel scope link src 192.0.2.10
10.8.0.0/24 dev eth-private proto kernel scope link src 10.8.0.2
# ipv6
default via fe80::1 dev lan-private proto ra metric 1024 expires 1790sec pref medium
2001:db8:1::/64 dev lan-private proto ra metric 256 pref medium
fe80::/64 dev lan-private proto kernel metric 256 pref medium
"""

LINUX_CLEAN = """\
# ipv4
default via 192.0.2.1 dev wg-private proto dhcp metric 100
192.0.2.0/24 dev wg-private proto kernel scope link src 192.0.2.10
# ipv6
default via fe80::1 dev wg-private proto ra metric 1024 pref medium
2001:db8:1::/64 dev wg-private proto ra metric 256 pref medium
"""

MACOS = """\
Routing tables

Internet:
Destination        Gateway            Flags               Netif Expire
default            192.0.2.1          UGScg          en-private
default            link#22            UCSIg        utun-private
default            192.0.2.1          UGScIg         en-private
0/1                10.8.0.1           UGScg        utun-private
127                127.0.0.1          UCS                   lo0
128.0/1            10.8.0.1           UGSc         utun-private
192.0.2            link#6             UCS            en-private      !
192.0.2.1          a0:b1:c2:d3:e4:f5  UHLWIir        en-private   1191
224.0.0/4          link#6             UmCS           en-private      !
255.255.255.255/32 link#6             UCS            en-private      !

Internet6:
Destination                             Gateway                                 Flags               Netif Expire
default                                 fe80::%utun-private                     UGcIg        utun-private
default                                 fe80::1%en-private                      UGcg           en-private
::1                                     ::1                                     UHL                   lo0
2001:db8:1::/64                         link#6                                  UC             en-private
fe80::%lo0/64                           fe80::1%lo0                             UcI                   lo0
ff00::/8                                ::1                                     UmCI                  lo0
"""

ROUTE_PRINT = """\
===========================================================================
Список интерфейсов
 12...00 15 5d 01 02 03 ......Intel(R) Ethernet secret-value
  1...........................Software Loopback Interface 1
===========================================================================

IPv4 таблица маршрута
===========================================================================
Активные маршруты:
Сетевой адрес           Маска сети      Адрес шлюза       Интерфейс  Метрика
          0.0.0.0          0.0.0.0      192.0.2.1      192.0.2.10     25
          0.0.0.0          0.0.0.0         On-link       10.8.0.2      25
        127.0.0.0        255.0.0.0         On-link         127.0.0.1    331
        192.0.2.0    255.255.255.0         On-link       192.0.2.10    281
        10.8.0.0     255.255.255.0         On-link         10.8.0.2    281
        10.8.0.0     255.255.255.0         On-link       192.0.2.10    281
===========================================================================
Постоянные маршруты:
  Сетевой адрес            Маска    Адрес шлюза      Метрика
          0.0.0.0          0.0.0.0      192.0.2.1        1
===========================================================================

IPv6 таблица маршрута
===========================================================================
Активные маршруты:
 Метрика   Сетевой адрес            Шлюз
  1    331 ::1/128                  On-link
 12    281 ::/0                     fe80::1
 12    281 2001:db8:1:2:3:4:5:6/128
                                    On-link
===========================================================================
Постоянные маршруты:
 12    281 ::/0                     fe80::2
===========================================================================
"""


def envelope(routes, **extra):
    document = dict(version=1, os='linux', routes=routes)
    document.update(extra)
    return document


def linux(text):
    return dict(format='linux-ip', text=text)


def codes(report):
    return {finding['code']: finding for finding in report['findings']}


class VpnConflicts(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def check(self, report, verdict=None):
        """Every report is free of names, addresses and paths, in JSON and as text."""
        if verdict:
            self.assertEqual(report['verdict'], verdict, report)
        self.assertIn(report['verdict'], vc.VERDICTS)
        for shown in (json.dumps(report, ensure_ascii=False), vc.render(report)):
            for private in (*PRIVATE, str(self.tmp)):
                self.assertNotIn(private, shown)
        for finding in report.get('findings', ()):
            self.assertIn(finding['basis'], ('evidence', 'assumption', 'missing'))
            self.assertIn(finding['severity'], ('conflict', 'warning', 'info'))
            self.assertTrue(finding['summary'] and finding['advice'])
        return report

    def test_linux_export_with_foreign_full_tunnel_and_no_side_effects(self):
        with patch.object(socket, 'socket', side_effect=AssertionError('socket')), \
                patch.object(subprocess, 'Popen', side_effect=AssertionError('process')), \
                patch.object(os, 'open', side_effect=AssertionError('file')):
            report = self.check(vc.analyze_bytes(LINUX_CONFLICT.encode()), 'conflict_signal')
        found = codes(report)
        self.assertEqual(found['ipv4_split_default']['basis'], 'evidence')
        self.assertEqual(found['ipv4_split_default']['severity'], 'conflict')
        self.assertEqual(found['ipv4_tunnel_like_capture']['basis'], 'assumption')
        self.assertEqual(found['ipv4_pinned_host_routes']['count'], 1)
        self.assertEqual(found['plan_missing']['basis'], 'missing')
        self.assertEqual(found['ipv6_plan_unknown']['basis'], 'assumption')
        self.assertIn('system_proxy_missing', found)
        self.assertFalse(report['complete'])
        self.assertIs(report['adapter_names_used'], False)
        self.assertEqual((report['counts']['ipv4_routes'], report['counts']['ipv6_routes']), (6, 3))

    def test_clean_plan_has_no_conflict_and_a_vpn_like_name_is_not_evidence(self):
        document = envelope(linux(LINUX_CLEAN), system_proxy=dict(format='none'),
                            plan=dict(full_tunnel=True, ipv6='tunnel', prefixes=['10.66.0.0/24'],
                                      ports=dict(port=0, api_port=8765, gateway_port=8899)))
        report = self.check(vc.analyze(document), 'no_conflict_observed')
        self.assertEqual(report['findings'], [])
        self.assertIs(report['complete'], True)
        self.assertEqual(report['ports_checked'], 'requested_only')

    def test_owner_declarations_override_structure_but_names_never_do(self):
        text = 'default dev wg-private scope link\n192.0.2.0/24 dev lan-private scope link\n# ipv6\n'
        found = codes(self.check(vc.analyze(envelope(linux(text)))))
        self.assertEqual(found['ipv4_tunnel_like_capture']['basis'], 'assumption')
        declared = envelope(linux(text), interfaces={'wg-private': 'tunnel', 'lan-private': 'tunnel',
                                                     'unused-private': 'tunnel'})
        report = self.check(vc.analyze(declared))
        found = codes(report)
        self.assertEqual(found['ipv4_declared_tunnel_capture']['basis'], 'evidence')
        self.assertNotIn('ipv4_tunnel_like_capture', found)
        self.assertEqual(found['ipv4_declared_split_tunnel']['count'], 1)
        self.assertEqual(report['counts']['declared_unmatched'], 1)
        physical = envelope(linux(text), interfaces={'wg-private': 'physical'})
        found = codes(self.check(vc.analyze(physical)))
        self.assertFalse({'ipv4_tunnel_like_capture', 'ipv4_declared_tunnel_capture'} & found.keys())

    def test_competing_tunnels_two_defaults_and_metric_tie(self):
        text = ('0.0.0.0/1 dev tun-private\n128.0.0.0/1 dev tun-private\n'
                '0.0.0.0/1 dev wg-private\n128.0.0.0/1 dev wg-private\n'
                'default via 192.0.2.1 dev lan-private metric 50\n'
                'default via 198.51.100.1 dev eth-private metric 50\n'
                '0.0.0.0/1 dev en-private\n')
        found = codes(self.check(vc.analyze_bytes(text.encode()), 'conflict_signal'))
        self.assertEqual(found['ipv4_competing_tunnel_defaults']['count'], 2)
        self.assertEqual(found['ipv4_split_default']['count'], 2)
        self.assertEqual(found['ipv4_half_split']['count'], 1)
        self.assertEqual(found['ipv4_multiple_defaults']['count'], 2)
        self.assertEqual(found['ipv4_default_metric_tie']['count'], 2)
        self.assertEqual(found['ipv6_routes_missing']['basis'], 'missing')
        partial = 'default via 192.0.2.1 dev lan-private\ndefault via 198.51.100.1 dev eth-private\n'
        found = codes(self.check(vc.analyze_bytes(partial.encode())))
        self.assertEqual(found['ipv4_default_metric_unknown']['basis'], 'missing')

    def test_duplicate_overlapping_and_planned_prefixes(self):
        text = ('default via 192.0.2.1 dev lan-private metric 10\n'
                '10.66.0.0/16 dev lan-private scope link\n'
                '10.66.5.0/24 dev tun-private scope link\n'
                '192.0.2.0/24 dev lan-private scope link\n'
                '192.0.2.0/24 dev tun-private scope link\n'
                '# ipv6\n'
                'default via fe80::1 dev lan-private metric 1024\n')
        plan = dict(full_tunnel=False, ipv6='leave', prefixes=['10.66.9.0/24', '10.99.0.0/24', 'fd00:1::/64'])
        found = codes(self.check(vc.analyze(envelope(linux(text), plan=plan,
                                                     system_proxy=dict(format='none')))))
        self.assertEqual(found['ipv4_duplicate_prefixes']['count'], 1)
        self.assertEqual(found['ipv4_overlapping_prefixes']['count'], 1)
        self.assertEqual(found['ipv4_planned_prefix_overlap']['count'], 1)
        self.assertEqual(found['ipv4_planned_prefix_overlap']['severity'], 'conflict')
        # Without a full tunnel an IPv6 bypass is the chosen behaviour.
        self.assertNotIn('ipv6_bypass_planned', found)

    def test_ipv6_split_global_capture_and_bypass_plan(self):
        text = ('# ipv4\ndefault via 192.0.2.1 dev lan-private\n# ipv6\n'
                'default via fe80::1 dev lan-private\n'
                '::/1 dev tun-private\n8000::/1 dev tun-private\n2000::/3 dev wg-private\n')
        plan = dict(full_tunnel=True, ipv6='leave')
        found = codes(self.check(vc.analyze(envelope(linux(text), plan=plan)), 'conflict_signal'))
        self.assertEqual(found['ipv6_split_default']['count'], 1)
        self.assertEqual(found['ipv6_tunnel_like_capture']['count'], 2)
        self.assertEqual(found['ipv6_competing_tunnel_defaults']['count'], 2)
        self.assertEqual(found['ipv6_bypass_planned']['basis'], 'evidence')
        blocked = dict(full_tunnel=True, ipv6='block')
        text = '# ipv4\ndefault via 192.0.2.1 dev lan-private\n# ipv6\ndefault via fe80::1 dev lan-private\n'
        found = codes(self.check(vc.analyze(envelope(linux(text), plan=blocked))))
        self.assertFalse({'ipv6_bypass_planned', 'ipv6_plan_unknown'} & found.keys())

    def test_linux_blocking_policy_tables_and_multipath(self):
        text = ('unreachable default metric 4278198272\n'
                'default dev wg-private table 51820\n'
                'default proto static metric 100\n'
                '\tnexthop via 192.0.2.1 dev lan-private weight 1\n'
                '\tnexthop via 198.51.100.1 dev eth-private weight 1 onlink\n'
                'local 192.0.2.10 dev lan-private table local proto kernel scope host src 192.0.2.10\n'
                'broadcast 192.0.2.255 dev lan-private table local proto kernel scope link\n')
        report = self.check(vc.analyze_bytes(text.encode()))
        found = codes(report)
        self.assertEqual(found['ipv4_blocking_default']['count'], 1)
        self.assertEqual(found['ipv4_policy_table_default']['basis'], 'assumption')
        self.assertEqual(found['ipv4_policy_rules_missing']['basis'], 'missing')
        self.assertEqual(found['ipv4_multiple_defaults']['count'], 2)
        self.assertEqual(report['counts']['ignored_routes'], 4)

    def test_linux_json_raw_and_envelope(self):
        v4 = [dict(dst='default', gateway='192.0.2.1', dev='lan-private', protocol='dhcp', metric=100, flags=[]),
              dict(dst='0.0.0.0/1', dev='tun-private', scope='link', flags=[]),
              dict(dst='128.0.0.0/1', dev='tun-private', scope='link', flags=[]),
              dict(dst='192.0.2.0/24', dev='lan-private', prefsrc='192.0.2.10', flags=[])]
        v6 = [dict(dst='default', dev='tun-private', metric=1, flags=[]),
              dict(dst='2001:db8:1::/64', dev='lan-private', metric=256, flags=[])]
        found = codes(self.check(vc.analyze_bytes(json.dumps(v4).encode())))
        self.assertIn('ipv4_split_default', found)
        report = self.check(vc.analyze(envelope(dict(format='linux-ip-json', ipv4=v4, ipv6=v6))))
        self.assertEqual(report['counts']['ipv6_routes'], 2)
        self.assertEqual(codes(report)['ipv6_tunnel_like_capture']['count'], 1)
        # A raw `ip -j -6 route` array is recognised by its literals.
        self.assertEqual(self.check(vc.analyze_bytes(json.dumps(v6).encode()))['counts']['ipv6_routes'], 2)

    def test_macos_netstat_scoped_routes_are_not_primary(self):
        report = self.check(vc.analyze_bytes(MACOS.encode()), 'conflict_signal')
        found = codes(report)
        self.assertEqual(found['ipv4_split_default']['count'], 1)
        self.assertNotIn('ipv4_multiple_defaults', found)
        self.assertNotIn('ipv6_multiple_defaults', found)
        self.assertNotIn('ipv4_duplicate_prefixes', found)
        self.assertEqual(report['os'], 'macos')
        legacy = ('Routing tables\n\nInternet:\nDestination Gateway Flags Refs Use Netif Expire\n'
                  'default 192.0.2.1 UGSc 12 0 en-private\n10/8 10.8.0.1 UGSc 0 0 utun-private\n')
        report = self.check(vc.analyze_bytes(legacy.encode()))
        self.assertEqual(report['counts']['ipv4_routes'], 2)

    def test_windows_route_print_localized_wrapped_and_persistent(self):
        report = self.check(vc.analyze_bytes(ROUTE_PRINT.encode('utf-8')), 'conflict_signal')
        found = codes(report)
        self.assertEqual(report['format'], 'windows-route-print')
        self.assertEqual(found['ipv4_tunnel_like_capture']['count'], 1)
        self.assertEqual(found['ipv4_default_metric_tie']['count'], 2)
        self.assertEqual(found['ipv4_duplicate_prefixes']['count'], 1)
        self.assertEqual(report['counts']['ipv6_routes'], 3)  # Persistent copy skipped.
        # A cp866 console export keeps working; names stay opaque.
        self.check(vc.analyze_bytes(ROUTE_PRINT.encode('cp866')), 'conflict_signal')

    def test_windows_netroute_json_utf16_store_and_metrics(self):
        items = [dict(DestinationPrefix='0.0.0.0/0', NextHop='192.0.2.1', InterfaceIndex=12,
                      InterfaceAlias='Ethernet secret-value', RouteMetric=0, InterfaceMetric=25,
                      AddressFamily=2, Store=1),
                 dict(DestinationPrefix='0.0.0.0/0', NextHop='0.0.0.0', InterfaceIndex=40,
                      InterfaceAlias='wg-private', RouteMetric=0, InterfaceMetric=5, Store=1),
                 dict(DestinationPrefix='0.0.0.0/0', NextHop='192.0.2.1', InterfaceIndex=12,
                      RouteMetric=0, Store=0),
                 dict(DestinationPrefix='::/0', NextHop='fe80::1', InterfaceIndex=12, RouteMetric=256,
                      InterfaceMetric=25, Store=1)]
        raw = json.dumps(items).encode('utf-16')
        report = self.check(vc.analyze_bytes(raw), 'conflict_signal')
        found = codes(report)
        self.assertEqual(report['format'], 'windows-netroute-json')
        self.assertEqual(found['ipv4_tunnel_like_capture']['count'], 1)
        self.assertNotIn('ipv4_default_metric_tie', found)
        declared = dict(version=1, os='windows', interfaces={'40': 'tunnel'},
                        routes=dict(format='windows-netroute-json', items=items))
        self.assertIn('ipv4_declared_tunnel_capture', codes(self.check(vc.analyze(declared))))

    def test_system_proxy_forms(self):
        plan = dict(full_tunnel=True, ipv6='tunnel', ports=dict(port=0, api_port=8765, gateway_port=8899))
        scutil = ('<dictionary> {\n  ExceptionsList : <array> {\n    0 : *.local\n  }\n'
                  '  HTTPEnable : 1\n  HTTPPort : 7890\n  HTTPProxy : 127.0.0.1\n'
                  '  HTTPSEnable : 1\n  HTTPSPort : 8899\n  HTTPSProxy : 127.0.0.1\n'
                  '  ProxyAutoConfigEnable : 0\n  SOCKSEnable : 0\n}\n')
        found = codes(self.check(vc.analyze(envelope(linux(LINUX_CLEAN), plan=plan, system_proxy=dict(
            format='macos-scutil', text=scutil)))))
        self.assertEqual(found['system_proxy_local_other']['basis'], 'assumption')
        self.assertEqual(found['system_proxy_workbench_port']['severity'], 'info')
        reg = ('\nHKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings\n'
               '    User Agent    REG_SZ    Mozilla/4.0\n'
               '    ProxyEnable    REG_DWORD    0x1\n'
               '    ProxyServer    REG_SZ    http=proxy.invalid:3128;socks=127.0.0.1:8765\n'
               '    ProxyOverride    REG_SZ\n'
               '    AutoConfigURL    REG_SZ    http://proxy.invalid/secret-value.pac\n'
               '\nHKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings\\5.0\n')
        found = codes(self.check(vc.analyze(envelope(linux(LINUX_CLEAN), plan=plan, system_proxy=dict(
            format='windows-reg', text=reg))), 'conflict_signal'))
        self.assertEqual(found['system_proxy_remote']['count'], 1)
        self.assertEqual(found['system_proxy_port_clash']['severity'], 'conflict')
        self.assertIn('system_proxy_auto', found)
        gsettings = ("org.gnome.system.proxy mode 'manual'\n"
                     "org.gnome.system.proxy.http host 'localhost'\n"
                     "org.gnome.system.proxy.http port 8899\n"
                     "org.gnome.system.proxy.http authentication-password 'secret-value'\n"
                     "org.gnome.system.proxy.ftp host ''\n"
                     "org.gnome.system.proxy.socks host ''\n"
                     "org.gnome.system.proxy.socks port 0\n")
        report = self.check(vc.analyze(envelope(linux(LINUX_CLEAN), plan=plan, system_proxy=dict(
            format='linux-gsettings', text=gsettings))), 'no_conflict_observed')
        self.assertEqual(list(codes(report)), ['system_proxy_workbench_port'])
        records = dict(format='records', entries=[dict(kind='pac', enabled=True),
                                                  dict(kind='http', enabled=False)])
        found = codes(self.check(vc.analyze(envelope(linux(LINUX_CLEAN), plan=plan, system_proxy=records))))
        self.assertEqual(set(found), {'system_proxy_auto'})
        broken = dict(format='records', entries=[dict(kind='http', enabled=True, host='127.0.0.1')])
        self.assertEqual(vc.analyze(envelope(linux(LINUX_CLEAN), system_proxy=broken))['reason'],
                         'invalid_system_proxy')

    def test_local_ports_with_and_without_saved_settings(self):
        plan = dict(full_tunnel=True, ipv6='tunnel', ports=dict(port=8765, api_port=8765, gateway_port=8899))
        document = envelope(linux(LINUX_CLEAN), plan=plan, system_proxy=dict(format='none'))
        found = codes(self.check(vc.analyze(document), 'conflict_signal'))
        self.assertEqual(found['local_port_duplicate']['count'], 1)
        data = self.tmp / 'data-private'
        data.mkdir()
        (data / 'group-ports.json').write_text(json.dumps(dict(schema=1, groups=[dict(port=8899)])),
                                               encoding='utf-8')
        plan['ports'] = dict(port=0, api_port=8765, gateway_port=8899)
        report = self.check(vc.analyze(document, data_dir=data), 'conflict_signal')
        self.assertEqual(codes(report)['saved_port_conflict']['count'], 1)
        self.assertEqual(report['ports_checked'], 'with_saved_settings')
        self.assertEqual(report['port_sources']['groups'], 'ok')

    def test_strict_forms_reject_without_echoing_input(self):
        cases = [
            (b'{"version":1,"os":"linux","routes":{"format":[]}}','unknown_format',None),
            (b'{"version":1,"os":[],"routes":{"format":"records"}}','invalid_document',None),
            (b'default via 192.0.2.1 dev lan-private secret-value x\n', 'unknown_route_field', 1),
            (b'default via 192.0.2.1 dev lan-private\ndefault via fe80::1 dev lan-private\n',
             'mixed_families_need_headers', None),
            (b'# ipv4\n2001:db8::/32 dev lan-private\n', 'family_mismatch', 2),
            (b'10.66.0.1/16 dev lan-private\n', 'invalid_destination', 1),
            (b'\tnexthop via 192.0.2.1 dev lan-private\n', 'orphan_nexthop', 1),
            (b'Internet:\ndefault 192.0.2.1 UGSc en-private\n', 'netstat_row_outside_section', 2),
            (b'{"version": 1, "version": 1}', 'invalid_json', None),
            (b'[]', 'unknown_format', None),
            (b'', 'no_routes', None),
            (b'\x00secret-value', 'invalid_encoding', None),
            (b'x' * (vc.MAX_BYTES + 1), 'invalid_size', None),
        ]
        for raw, reason, line in cases:
            with self.subTest(reason=reason):
                report = self.check(vc.analyze_bytes(raw), 'invalid_input')
                self.assertEqual((report['reason'], report['line']), (reason, line))
        mismatch = dict(version=1, os='macos', routes=linux(LINUX_CLEAN))
        self.assertEqual(vc.analyze(mismatch)['reason'], 'os_format_mismatch')
        extra = envelope(linux(LINUX_CLEAN), hostname='secret-value')
        self.assertEqual(vc.analyze(extra)['reason'], 'invalid_document')
        bad_plan = envelope(linux(LINUX_CLEAN), plan=dict(full_tunnel=True, prefixes=['127.0.0.0/8']))
        self.assertEqual(vc.analyze(bad_plan)['reason'], 'invalid_plan')

    def test_module_has_no_live_collection_paths(self):
        source = Path(vc.__file__).read_text(encoding='utf-8')
        for forbidden in ('import subprocess', 'import socket', 'psutil', 'os.system', 'popen', 'getifaddrs',
                          'os.environ', 'netifaces'):
            self.assertNotIn(forbidden, source)

    def test_russian_render(self):
        with patch.object(i18n, 'LANG', 'ru'):
            text = vc.render(vc.analyze_bytes(LINUX_CONFLICT.encode()))
        self.assertIn('предположение', text)
        self.assertIn('Имена адаптеров не считаются доказательством VPN', text)

    def cli(self, *arguments):
        env = dict(os.environ, PROXY_WORKBENCH_LANG='en')
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.vpn_conflicts', *arguments],
                             capture_output=True, timeout=20, env=env,
                             cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(run.stderr, b'')
        text = run.stdout.decode('utf-8')
        for private in (*PRIVATE, str(self.tmp), 'export-private'):
            self.assertNotIn(private, text)
        return run.returncode, text

    def test_cli_summary_json_exit_codes_and_link_refusal(self):
        export = self.tmp / 'export-private.txt'
        export.write_text(LINUX_CONFLICT, encoding='utf-8')
        code, text = self.cli(str(export))
        self.assertEqual(code, vc.EXIT_CODES['conflict_signal'])
        self.assertIn('ipv4_split_default', text)
        self.assertIn('[conflict][evidence]', text)
        clean = self.tmp / 'clean-export-private.json'
        clean.write_text(json.dumps(envelope(linux(LINUX_CLEAN), system_proxy=dict(format='none'), plan=dict(
            full_tunnel=True, ipv6='block'))), encoding='utf-8')
        code, text = self.cli(str(clean), '--json')
        self.assertEqual((code, json.loads(text)['verdict']), (0, 'no_conflict_observed'))
        code, text = self.cli(str(export), '--format', 'macos-netstat', '--json')
        self.assertEqual((code, json.loads(text)['reason']), (3, 'netstat_row_outside_section'))
        if hasattr(os, 'symlink'):
            link = self.tmp / 'link-export-private.txt'
            link.symlink_to(export)
            code, text = self.cli(str(link), '--json')
            self.assertEqual((code, json.loads(text)['reason']), (3, 'not_a_regular_file'))
        code, text = self.cli(str(self.tmp / 'missing-export-private'), '--json')
        self.assertEqual((code, json.loads(text)['reason']), (3, 'file_missing'))


if __name__ == '__main__':
    unittest.main()
