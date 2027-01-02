"""Profiles for Mihomo and sing-box.

The live part starts the real programs against servers on 127.0.0.1 only. It needs
PROXY_WORKBENCH_TEST_CORE_DATA, a data folder with an installed core, and for the phone
profile PROXY_WORKBENCH_TEST_SING_BOX, the path of a sing-box 1.12 or newer.
"""
from contextlib import suppress
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from proxy_workbench.unblock.nodes import profile, profile_singbox
from proxy_workbench.unblock.nodes.model import CLOSED, FIELDS, IMPORT_FIELDS, Node, UnblockError
from proxy_workbench.unblock.nodes.profile import Options, build, encode
from proxy_workbench.vpn.distribution import resolve_pinned


UUID = 'b831381d-6324-4d53-ad4f-8cda48b30811'
REALITY = 'UuMBgl7MXTPx9inmQp2UC7Jcnwc6XYbwDNebonM-FCc'
WG_KEY = 'yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk='


def node(kind, name='', server='a.example', port=443, source='personal', **options):
    given = {'vless': {'uuid': UUID}, 'vmess': {'uuid': UUID, 'cipher': 'auto', 'alterId': 0},
             'trojan': {'password': 'secret'}, 'ss': {'cipher': 'aes-128-gcm', 'password': 'secret'},
             'hysteria': {'auth-str': 'secret', 'up': '50', 'down': '100', 'udp': True},
             'hysteria2': {'password': 'secret'}, 'tuic': {'uuid': UUID, 'password': 'secret'},
             'ssr': {'cipher': 'aes-256-cfb', 'password': 'secret', 'obfs': 'plain', 'protocol': 'origin'},
             'snell': {'psk': 'a long secret', 'version': 4},
             'mieru': {'username': 'u', 'password': 'secret', 'transport': 'TCP'},
             'wireguard': {'ip': '10.0.0.2', 'private-key': WG_KEY, 'public-key': WG_KEY},
             'anytls': {'password': 'secret'}}.get(kind, {})
    given = dict(given, **{key.replace('_', '-'): value for key, value in options.items()})
    return Node.build(dict(type=kind, server=server, port=port, **given), name or kind, source)


def reality(name='reality', **more):
    return node('vless', name, tls=True, servername='allowed.example', flow='xtls-rprx-vision',
                client_fingerprint='chrome', reality_opts={'public-key': REALITY, 'short-id': 'ab'}, **more)


def make(nodes, options=None, **more):
    options = options or Options()
    if options.lan:                             # Nobody opens the port to other devices without one, see `lan_password`.
        more.setdefault('password', 'twelve-signs')
    return build(nodes, options, mixed_port=7890, **more)


def refusal(call, *args, **more):
    """The closed code and its detail."""
    try:
        call(*args, **more)
    except UnblockError as exc:
        return exc.code, exc.detail
    raise AssertionError('accepted')


def by_name(config):
    return {proxy['name']: proxy for proxy in config['proxies'] + config['proxy-groups']}


# -- a small model of the core's rule matching ------------------------------
def split(text):
    """Split '(A,1),(NOT,((B,2)))' into its top-level brackets."""
    depth, start, parts = 0, 0, []
    for index, char in enumerate(text):
        depth += (char == '(') - (char == ')')
        if char == '(' and depth == 1:
            start = index + 1
        elif char == ')' and not depth:
            parts.append(text[start:index])
    return parts


def matches(config, rule, packet):
    kind, _, rest = rule.partition(',')
    if kind in ('AND', 'OR', 'NOT'):
        found = [matches(config, item, packet) for item in split(rest[1:-1])]
        return all(found) if kind == 'AND' else any(found) if kind == 'OR' else not found[0]
    value, address = rest.split(',')[0], None
    with suppress(ValueError):
        address = ipaddress.ip_address(packet['host'])
    if kind == 'RULE-SET':
        entry = config['rule-providers'][value]
        if entry['behavior'] == 'domain':
            host = packet['host']
            return address is None and any(('.' + host).endswith(item[1:]) if item[0] == '+' else host.endswith(item)
                                           if item[0] == '.' else host == item for item in entry['payload'])
        if entry['behavior'] == 'classical':
            return any(re.search(item.partition(',')[2], packet['app']) if item.startswith('PROCESS-PATH-REGEX,') else
                       packet['app'] == item.partition(',')[2] for item in entry['payload'])
        assert rest.endswith('no-resolve')
        return address is not None and any(address in ipaddress.ip_network(item) for item in entry['payload'])
    if kind in ('IP-CIDR', 'IP-CIDR6'):
        assert 'no-resolve' in rest
        return address is not None and address in ipaddress.ip_network(value)
    return {'MATCH': lambda: True, 'DST-PORT': lambda: str(packet['port']) in value.split('/'),
            'NETWORK': lambda: packet['network'] == value.lower(), 'IN-TYPE': lambda: packet['way_in'] in value.split('/'),
            'SRC-IP-CIDR': lambda: ipaddress.ip_address(packet['source']) in ipaddress.ip_network(value)}[kind]()


def send(config, host, port=443, network='tcp', *, app='browser', source='127.0.0.1', tunnel_udp=True, way_in='TUN'):
    """Where the core sends one packet. UDP skips an outbound that cannot carry it."""
    packet = dict(host=host, port=port, network=network, app=app, source=source, way_in=way_in)
    for rule in config['rules']:
        tail = ',no-resolve' if rule.endswith(',no-resolve') else ''
        condition, _, target = rule.removesuffix(tail).rpartition(',')
        carried = network == 'tcp' or target != 'Desync' and (target != 'Open' or tunnel_udp)
        if matches(config, condition + tail, packet) and carried:
            return target
    return 'DIRECT'


class OptionsTest(unittest.TestCase):
    def test_lists_become_tuples_and_a_bare_string_is_an_error(self):
        self.assertEqual(Options(domains=['a.example']).domains, ('a.example',))
        self.assertEqual(Options(desync_port='1081').desync_port, 1081)
        for name in ('domains', 'dns', 'chain', 'apps'):
            self.assertEqual(refusal(Options, **{name: 'a.example'}), ('invalid_option', name))

    def test_wrong_values_have_a_closed_code(self):
        for code, wrong in (
                ('invalid_option', dict(strategy='best', mode='some', platform='plan9', interval=0, tolerance=70000,
                                        tun=1, fragment='x')),
                ('invalid_port', dict(desync_port=0)), ('invalid_test_url', dict(test_url='ftp://a.example')),
                ('invalid_test_url', dict(test_url='https://user@a.example/')), ('invalid_dns', dict(dns=())),
                ('invalid_dns', dict(dns=('8.8.8.8',))), ('invalid_dns', dict(dns=('system',))),
                # Go refuses these addresses, so the core would not start at all.
                ('invalid_dns', dict(dns=('https://1.1.1.1/%zz',), direct_dns=('fe80::1%en0',))),
                ('invalid_test_url', dict(test_url='https://a.example/%zz')),
                ('invalid_dns', dict(dns=('https://1.1.1.1/dns-query#DIRECT',), direct_dns=('udp://a.example',))),
                ('invalid_domain', dict(domains=('ok.example', 'not a name'))),
                # An IPv6 address may name a network card after `%`, and the name may be any text. It must not
                # reach the rules of the core or of the firewall.
                ('invalid_domain', dict(domains=('fe80::1%en0',), direct_domains=('http://[fe80::1%25en0]/',),
                                        bypass_addresses=('fe80::1%} no state\npass out quick all\n#',))),
                ('invalid_country', dict(direct_countries=('Russia',))), ('invalid_app', dict(apps=('a,DIRECT',))),
                ('invalid_address', dict(bypass_addresses=('a.example',)))):
            for name, value in wrong.items():
                self.assertEqual(refusal(Options, **{name: value})[0], code, name)

    def test_pasted_targets(self):
        names, networks = profile.targets((
            'Example.org', 'https://sub.example.org/a?b=1', '*.wild.example', 'port.example:8443/x', 'пример.рф',
            '# note', '', '91.108.4.7/22', '203.0.113.9', 'http://[2001:db8::1]:80/', 'example.org'))
        self.assertEqual(names, ('example.org', 'sub.example.org', 'wild.example', 'port.example',
                                 'xn--e1afmkfd.xn--p1ai'))
        self.assertEqual(networks, ('91.108.4.0/22', '203.0.113.9/32', '2001:db8::1/128'))
        self.assertEqual(refusal(profile.targets, ('a.example', '', 'b..example')), ('invalid_domain', 3))
        self.assertEqual(profile.country_names(('ru', 'DE')), ('ru', 'su', 'xn--p1ai', 'de'))
        self.assertEqual('рф'.encode('idna'), b'xn--p1ai')


class MihomoTest(unittest.TestCase):
    def code(self, nodes, options=None, **more):
        return refusal(make, nodes, options, **more)[0]

    def test_groups_follow_the_strategy(self):
        pool = [reality(), node('trojan')]
        for strategy, kind in (('auto', 'url-test'), ('fallback', 'fallback'), ('balance', 'load-balance')):
            found = by_name(make(pool, Options(strategy=strategy, interval=60, tolerance=7)))
            auto = found['Auto']
            self.assertEqual((auto['type'], auto['proxies']), (kind, ['reality', 'trojan']))
            self.assertEqual(found['Open']['proxies'], ['Auto', 'reality', 'trojan'])
            # Without these a dead node is only noticed at the next interval, or never.
            self.assertEqual((auto['lazy'], auto['interval'], auto['max-failed-times'], auto['timeout']),
                             (False, 60, 2, 8000))
            self.assertEqual(auto['expected-status'], '204')
            self.assertEqual(auto.get('tolerance'), 7 if strategy == 'auto' else None)
        manual = make(pool, Options(strategy='manual'))
        self.assertEqual([(group['name'], group['proxies']) for group in manual['proxy-groups']],
                         [('Open', ['reality', 'trojan'])])
        self.assertNotIn('expected-status', by_name(make(pool, Options(test_url='http://a.example/')))['Auto'])

    def test_sealed_and_duplicate_wireguard_keys_omit_auto_group(self):
        first = node('trojan', 'First', '198.51.100.1', 443)
        second = node('trojan', 'Second', '198.51.100.2', 443)
        wg1 = node('wireguard', 'WG1', '162.159.192.1', 2408, private_key=WG_KEY)
        wg2 = node('wireguard', 'WG2', '162.159.192.2', 2408, private_key=WG_KEY)
        # Single sealed pair: Open (select) only, no Auto group.
        one = make([first, wg1], Options(strategy='fallback', pairs=[f'{first.key[:16]}:{wg1.key[:16]}']))
        self.assertEqual([(g['name'], g['type']) for g in one['proxy-groups']], [('Open', 'select')])
        self.assertEqual(one['proxy-groups'][0]['proxies'], ['WG1'])
        # Three/multiple sealed pairs: Open (select) only, no interval / max-failed-times / lazy.
        many = make([first, second, wg1, wg2], Options(
            strategy='fallback', pairs=[f'{first.key[:16]}:{wg1.key[:16]}', f'{second.key[:16]}:{wg2.key[:16]}']))
        self.assertEqual([(g['name'], g['type'], g['proxies']) for g in many['proxy-groups']],
                         [('Open', 'select', ['WG1', 'WG2'])])
        for group in many['proxy-groups']:
            for forbidden in ('interval', 'lazy', 'max-failed-times', 'url'):
                self.assertNotIn(forbidden, group)
        # Duplicate WireGuard keys even without pairs omit Auto group.
        dup = make([wg1, wg2], Options(strategy='auto'))
        self.assertEqual([(g['name'], g['type']) for g in dup['proxy-groups']], [('Open', 'select')])
        # Ordinary double (non-WireGuard) pairs keep Auto group.
        exit1 = node('trojan', 'Exit1', '203.0.113.1', 443)
        exit2 = node('trojan', 'Exit2', '203.0.113.2', 443)
        double = make([first, second, exit1, exit2], Options(
            strategy='fallback', pairs=[f'{first.key[:16]}:{exit1.key[:16]}', f'{second.key[:16]}:{exit2.key[:16]}']))
        self.assertEqual({g['name']: g['type'] for g in double['proxy-groups']}, {'Open': 'select', 'Auto': 'fallback'})

    def test_names_never_collide_with_the_groups_or_the_core(self):
        pool = [node('ss', name, port=number) for number, name in enumerate(
            ('Open', 'Auto', 'DIRECT', 'Open (2)', 'same', 'same', 'x' * 128, 'x' * 128), 1)]
        names = [item.name for item in profile.named(pool)]
        self.assertEqual(names[:6], ['Open (3)', 'Auto (2)', 'DIRECT (2)', 'Open (2)', 'same', 'same (2)'])
        self.assertEqual((len(set(names)), set(names) & profile.RESERVED), (8, set()))
        self.assertEqual([(proxy['name'], proxy['port']) for proxy in make(pool)['proxies']],
                         [(name, number) for number, name in enumerate(names, 1)])

    def test_udp_is_on_unless_the_node_cannot_carry_it(self):
        pool = [node('vless'), node('ss'), node('trojan', udp=False), node('socks5'), node('http'), node('ssh'),
                node('ss', 'plugin', port=1, plugin='obfs', plugin_opts={'mode': 'tls', 'host': 'x.example'}),
                node('ssr'), node('snell'), node('mieru'), node('snell', 'old snell', version=2)]
        found = by_name(make(pool))
        self.assertEqual([found[name].get('udp') for name in
                          ('vless', 'ss', 'trojan', 'socks5', 'http', 'ssh', 'plugin')],
                         [True, True, False, None, None, None, None])
        self.assertEqual([found[name].get('udp') for name in ('ssr', 'snell', 'mieru', 'old snell')],
                         [True, True, True, None])      # the core stops when Snell 1 or 2 is asked for UDP
        found = by_name(make([node('trojan', skip_cert_verify=True), node('anytls')]))
        self.assertIs(found['trojan']['skip-cert-verify'], True)
        self.assertNotIn('skip-cert-verify', found['anytls'])
        # A WebSocket cannot run over h2, and for Trojan the core would offer it.
        for network, expected in (('ws', None), ('tcp', ['h2', 'http/1.1'])):
            found = by_name(make([node('trojan', alpn=['h2', 'http/1.1'], network=network)]))['trojan']
            self.assertEqual(found.get('alpn'), expected)

    def test_everything_goes_through_the_tunnel_except_local_networks(self):
        config = make([reality()], Options(direct_domains=('ignored.example',)))
        for host in ('site.example', 'ignored.example', '93.184.216.34'):
            self.assertEqual([send(config, host), send(config, host, network='udp')], ['Open', 'Open'])
            # The core sends UDP directly when no rule accepts it.
            self.assertEqual(send(config, host, network='udp', tunnel_udp=False), 'REJECT')
        for host in ('localhost', 'a.localhost', '127.0.0.1', '192.168.1.1', 'nas.lan', 'fe80::1', '224.0.0.251'):
            self.assertEqual(send(config, host, 80), 'DIRECT')
            # The later datagrams of the same socket would follow it past the tunnel.
            for tunnel_udp in (True, False):
                self.assertEqual(send(config, host, 5000, 'udp', tunnel_udp=tunnel_udp), 'REJECT')
        self.assertEqual(send(config, '2001:4860:4860::8888'), 'REJECT')
        self.assertEqual(send(make([reality()], Options(ipv6=True)), '2001:4860:4860::8888'), 'Open')
        private = make([reality()], Options(direct_private=False))
        self.assertEqual([send(private, host) for host in ('10.1.2.3', 'nas.lan', '127.0.0.1')],
                         ['Open', 'Open', 'DIRECT'])

    def test_only_blocked_sites_use_the_tunnel(self):
        options = Options(mode='blocked', domains=('blocked.example', '91.108.4.0/22'), apps=('Messenger.exe',),
                          direct_domains=('cdn.blocked.example',))
        config = make([reality()], options)
        for host in ('blocked.example', 'www.blocked.example', '91.108.5.5'):
            self.assertEqual(send(config, host), 'Open')
            self.assertEqual(send(config, host, network='udp', tunnel_udp=False), 'REJECT')
        self.assertEqual(send(config, 'x.example', app='Messenger.exe'), 'Open')
        for host in ('notblocked.example', 'cdn.blocked.example', '8.8.4.4', '192.168.1.1'):
            self.assertEqual(send(config, host), 'DIRECT')
            self.assertEqual(send(config, host, network='udp'), 'DIRECT')
        for empty in ((), ('# only a note', ' ')):
            self.assertEqual(self.code([reality()], Options(mode='blocked', domains=empty)), 'domains_required')
        self.assertEqual(config['find-process-mode'], 'strict')
        # A name seen in the handshake decides, but the program still reaches the address it asked for.
        self.assertEqual((config['sniffer']['enable'], config['sniffer']['override-destination']), (True, False))
        self.assertEqual(make([reality()])['find-process-mode'], 'off')

    def test_the_local_bypass_takes_the_rest(self):
        options = Options(mode='blocked', domains=('blocked.example',), desync_port=1081)
        config = make([reality()], options)
        self.assertEqual(by_name(config)['Desync'],
                         {'name': 'Desync', 'type': 'socks5', 'server': '127.0.0.1', 'port': 1081, 'udp': False})
        self.assertEqual([send(config, 'blocked.example'), send(config, 'x.example'), send(config, '192.168.1.1')],
                         ['Open', 'Desync', 'DIRECT'])
        self.assertEqual([send(config, 'x.example', port, 'udp') for port in (443, 3478)], ['REJECT', 'DIRECT'])
        self.assertEqual(by_name(make([], options))['Open']['proxies'], ['Desync'])
        self.assertEqual(self.code([]), 'no_nodes')

    def test_everything_except_the_list(self):
        options = Options(mode='except', direct_domains=('bank.example', '198.51.100.0/24'), direct_countries=('RU',),
                          direct_apps=('Game.exe',), domains=('blocked.ru',))
        config = make([reality()], options)
        for host in ('bank.example', 'www.bank.example', '198.51.100.7', 'site.ru', 'a.xn--p1ai'):
            self.assertEqual(send(config, host), 'DIRECT')
        self.assertEqual(send(config, 'x.example', app='Game.exe'), 'DIRECT')
        for host in ('x.example', 'blocked.ru', 'www.blocked.ru', '93.184.216.34'):
            self.assertEqual(send(config, host), 'Open')
            self.assertEqual(send(config, host, network='udp', tunnel_udp=False), 'REJECT')
        self.assertFalse([rule for rule in config['rules'] if rule.startswith('GEOIP')])
        located = make([reality()], Options(mode='except', direct_countries=('ru',), geoip=True))
        self.assertIn('GEOIP,RU,DIRECT', located['rules'])
        # Datagrams can be refused altogether or only for HTTP/3.
        self.assertEqual(send(make([reality()], Options(udp=False)), 'x.example', 5000, 'udp'), 'REJECT')
        quic = make([reality()], Options(block_quic=True))
        self.assertEqual([send(quic, 'x.example', port, 'udp') for port in (443, 5000)], ['REJECT', 'Open'])
        self.assertEqual(send(quic, 'x.example'), 'Open')

    def test_programs_without_the_vpn_in_every_mode(self):
        bank, game, bundle = r'C:\Program Files\Bank (x86)\bank.exe', '/usr/games/chess', '/Applications/My App.app'
        for more in (dict(mode='all'), dict(mode='except', direct_domains=('d.example',)), dict(
                mode='blocked', domains=('x.example',)), dict(mode='all', tun=True)):
            config = make([reality()], Options(direct_apps=(bank, game, bundle), **more))
            for app in (bank, game, bundle + '/Contents/MacOS/My App', bundle + '/Contents/Helpers/one'):
                self.assertEqual([send(config, 'x.example', app=app, network=kind) for kind in ('tcp', 'udp')],
                                 ['DIRECT'] * 2, (more, app))
            for app in ('browser', bank + '2', bundle + 'x/y', '/usr/games/chess2'):
                self.assertEqual(send(config, 'x.example', app=app), 'Open', (more, app))
            self.assertEqual(config['find-process-mode'], 'strict')
        self.assertEqual(send(make([reality()], Options(domains=('x.example',), direct_domains=('d.example',))), 'd.example'), 'Open')

    def test_only_listed_programs_go_through_the_vpn(self):
        browser = r'C:\Program Files\Browser\browser.exe'
        helper = '/Applications/My Browser.app'
        core_helper = '/opt/proxy-workbench/helper'
        options = Options(mode='blocked', apps=(browser, helper), tun=True, platform='windows',
                          local_apps=(core_helper,), bypass_addresses=('198.51.100.5/32',),
                          near_dns=('192.168.1.1',), block_quic=True)
        config = make([reality()], options)
        sealed = profile.sealed(config)
        self.assertEqual(config['find-process-mode'], 'strict')
        self.assertTrue(config['tun']['auto-detect-interface'])
        # Listed program and helper inside the same .app bundle use the VPN; sibling names do not.
        for app in (browser, helper + '/Contents/MacOS/My Browser', helper + '/Contents/Helpers/child'):
            self.assertEqual(send(sealed, 'site.example', 443, 'tcp', app=app), 'Open', app)
            self.assertEqual(send(sealed, 'site.example', 5000, 'udp', app=app), 'Open', app)
            # When the tunnel cannot carry UDP or fails, listed programs are REJECTed, never DIRECT.
            self.assertEqual(send(sealed, 'site.example', 5000, 'udp', app=app, tunnel_udp=False), 'REJECT', app)
            # Raw DNS port 53, IPv6 (when off), and QUIC (when blocked) are blocked only for listed programs.
            self.assertEqual(send(sealed, '1.1.1.1', 53, 'udp', app=app), 'REJECT', app)
            self.assertEqual(send(sealed, '2001:4860:4860::8888', 443, 'tcp', app=app), 'REJECT', app)
            self.assertEqual(send(sealed, 'site.example', 443, 'udp', app=app), 'REJECT', app)
        # Other programs (including core helpers and bypass addresses) go directly including DNS/IPv6/QUIC.
        for app in ('bank.exe', 'game.exe', browser + '2', helper + 'x/y'):
            self.assertEqual(send(sealed, 'bank.example', 443, 'tcp', app=app), 'DIRECT', app)
            self.assertEqual(send(sealed, '1.1.1.1', 53, 'udp', app=app), 'DIRECT', app)
            self.assertEqual(send(sealed, '2001:4860:4860::8888', 443, 'tcp', app=app), 'DIRECT', app)
            self.assertEqual(send(sealed, 'game.example', 443, 'udp', app=app), 'DIRECT', app)
        # A web page can make the browser send to a near address first, and the core keeps that way for the whole socket.
        with_exceptions = make([reality()], Options(mode='blocked', apps=(browser,), direct_domains=('own.example',), tun=True))
        for config in (sealed, with_exceptions):
            for near in ('10.1.2.3', 'nas.lan', '127.0.0.1'):
                self.assertEqual(send(config, near, 5000, 'udp', app=browser), 'REJECT', near)
                self.assertEqual(send(config, near, 5000, 'udp', app='game.exe'), 'DIRECT', near)
                self.assertEqual(send(config, near, 80, 'tcp', app=browser), 'DIRECT', near)
        self.assertEqual([send(with_exceptions, 'own.example', 5000, kind, app=browser) for kind in ('tcp', 'udp')], ['DIRECT', 'REJECT'])
        # What enters by our port wants the VPN: our own look at what sites see would else find the address of the person.
        for way in ('HTTP', 'HTTPS', 'SOCKS'):
            self.assertEqual(send(sealed, 'site.example', app='python', way_in=way), 'Open', way)
            self.assertEqual(send(sealed, '10.1.2.3', 5000, 'udp', app='python', way_in=way), 'REJECT', way)
        # Own helper and bypass addresses always stay direct.
        self.assertEqual(send(sealed, 'site.example', 443, 'tcp', app=core_helper), 'DIRECT')
        self.assertEqual(send(sealed, '198.51.100.5', 443, 'tcp', app=browser), 'DIRECT')
        # DNS keeps nameserver on #Open, direct-nameserver and proxy-server-nameserver direct, and NCSI direct.
        dns = config['dns']
        self.assertTrue(all(item.endswith('#Open') for item in dns['nameserver']))
        self.assertFalse(any('#Open' in item for item in dns['direct-nameserver']))
        self.assertFalse(any('#Open' in item for item in dns['proxy-server-nameserver']))
        self.assertEqual(dns['nameserver-policy']['dns.msftncsi.com,www.msftncsi.com,www.msftconnecttest.com'],
                         dns['direct-nameserver'])
        self.assertTrue(dns['direct-nameserver-follow-policy'])
        # Kill switch: even when Open is switched to REJECT, the profile has RULE-SET,tunnel-apps,REJECT before MATCH,DIRECT.
        rules = config['rules']
        self.assertLess(rules.index('RULE-SET,tunnel-apps,Open'), rules.index('RULE-SET,tunnel-apps,REJECT'))
        self.assertLess(rules.index('RULE-SET,tunnel-apps,REJECT'), rules.index('MATCH,DIRECT'))
        # Empty list must be refused.
        self.assertEqual(self.code([reality()], Options(mode='blocked', apps=(), tun=True)), 'domains_required')
        # Global udp=False is also scoped to tunnel-apps only.
        no_udp = make([reality()], Options(mode='blocked', apps=(browser,), tun=True, udp=False))
        self.assertEqual(send(no_udp, 'site.example', 5000, 'udp', app=browser), 'REJECT')
        self.assertEqual(send(no_udp, 'game.example', 5000, 'udp', app='game.exe'), 'DIRECT')

    def test_ads_go_nowhere_and_needed_sites_are_never_ads(self):
        ads = ('+.ads.example', 'only.example', '.below.example', '+.needed.example', '+.local')
        for more in (dict(mode='all'), dict(mode='except', direct_domains=('ads.example',)), dict(
                mode='blocked', domains=('needed.example', 'ads.example')), dict(mode='all', tun=True), dict(
                mode='blocked', domains=('x.example',), desync_port=1081)):
            config = make([reality()], Options(refused_domains=ads, needed_domains=('needed.example',), direct_apps=('/bin/a',), **more))
            for host in ('ads.example', 'a.b.ads.example', 'only.example', 'a.below.example'):
                for app in ('browser', '/bin/a'):
                    self.assertEqual([send(config, host, app=app, network=kind) for kind in ('tcp', 'udp')], ['REJECT'] * 2, (more, host))
            for host in ('needed.example', 'www.needed.example', 'x.only.example', 'below.example', 'badads.example', 'x.example'):
                self.assertNotEqual(send(config, host), 'REJECT', (more, host))
            self.assertEqual(send(config, 'printer.local'), 'DIRECT')       # The home network comes first.
            self.assertTrue(config['sniffer']['enable'])
        self.assertEqual(send(make([reality()], Options(refused_domains=ads)), 'needed.example'), 'REJECT')
        for wrong in ('a b.example', 'x.example,DIRECT', 'Ä.example', '*.a.example', 'a.example\nb', '', '-', 'x' * 300):
            self.assertEqual(refusal(Options, refused_domains=('ok.example', wrong))[0], 'invalid_domain', wrong)
        self.assertEqual(refusal(Options, refused_domains=('a.example',) * (profile.MAX_TARGETS + 1))[0], 'too_many_domains')

    def test_public_nodes_need_consent_and_do_not_carry_plain_http(self):
        public = node('vless', 'public', tls=True, source='public')
        self.assertEqual(self.code([reality(), public]), 'public_nodes_need_consent')
        config = make([reality(), public], Options(allow_public=True, tun=True))
        self.assertEqual([send(config, 'x.example', port) for port in (80, 443)], ['REJECT', 'Open'])
        self.assertEqual(send(config, '192.168.1.1', 80), 'DIRECT')
        blocked = make([public], Options(allow_public=True, mode='blocked', domains=('b.example',)))
        self.assertEqual([send(blocked, host, 80) for host in ('b.example', 'x.example')], ['REJECT', 'DIRECT'])
        for nodes, options in (([public], Options(allow_public=True, allow_plain_http=True)),
                               ([reality()], Options(allow_public=True))):
            self.assertEqual(send(make(nodes, options), 'x.example', 80), 'Open')

    def test_a_personal_encrypted_exit_hides_http_from_a_public_entry(self):
        public = node('vless', 'public', tls=True, source='public')
        for last, expected in ((node('trojan'), 'Open'), (node('ss'), 'Open'), (node('http', 'plain'), 'REJECT'),
                               (node('trojan', skip_cert_verify=True), 'REJECT'), (node('tuic'), 'Open'),
                               (node('mieru'), 'Open'), (node('snell'), 'Open'), (node('ssr'), 'Open'),
                               (node('ssr', cipher='none'), 'REJECT'),
                               (node('snell', version=6, mode='unsafe-raw'), 'REJECT'),
                               (node('tuic', disable_sni=True), 'REJECT')):
            config = make([public, last], Options(allow_public=True, chain=(public.key, last.key)))
            self.assertEqual(send(config, 'x.example', 80), expected)
        config = make([public, node('ss')], Options(allow_public=True, chain=(node('ss').key, public.key)))
        self.assertEqual(send(config, 'x.example', 80), 'REJECT')

    def test_chain_order(self):
        relay, middle, last = node('socks5', 'relay', '127.0.0.1', 1080), node('trojan'), reality()
        config = make([last, node('ss', 'unused'), middle, relay],
                      Options(chain=(relay.key, middle.public()['id'], last.key)))
        found = by_name(config)
        self.assertEqual([(proxy['name'], proxy.get('dialer-proxy')) for proxy in config['proxies']],
                         [('relay', None), ('trojan', 'relay'), ('reality', 'trojan')])
        self.assertEqual([found[name]['proxies'] for name in ('Open', 'Auto')], [['Auto', 'reality'], ['reality']])

    def test_wrong_chains(self):
        pool = [node('socks5', 'relay', '127.0.0.1', 1080), node('trojan'), reality(), node('hysteria2'),
                node('http'), node('wireguard')]
        relay, entry, last, quic, plain, tunnel = [item.key for item in pool]
        for code, chain in (('chain_too_short', (entry,)), ('chain_repeats', (entry, last, entry)),
                            ('chain_repeats', (entry, entry[:16])), ('chain_unknown_node', (entry, 'f' * 64)),
                            ('chain_unknown_node', (entry, '')), ('chain_local_not_first', (entry, relay)),
                            ('chain_needs_udp', (relay, quic)), ('chain_needs_udp', (plain, tunnel))):
            self.assertEqual(self.code(pool, Options(chain=chain)), code)
        make(pool, Options(chain=(entry, quic, tunnel)))
        first, carrier = node('socks5', 'relay', '127.0.0.1', 1080), node('hysteria')
        for last in self.over_udp():
            with self.subTest(last.name):
                self.assertEqual(self.code([first, last], Options(chain=(first.key, last.key))), 'chain_needs_udp')
                if last.key != carrier.key:
                    make([carrier, last], Options(chain=(carrier.key, last.key)))
        make([first, node('mieru')], Options(chain=(first.key, node('mieru').key)))

    @staticmethod
    def over_udp():
        return [node('hysteria'), node('hysteria2'), node('tuic'), node('wireguard'), node('mieru', transport='UDP'),
                node('vmess', 'mkcp', tls=True, network='mkcp'),
                node('vless', 'h3', tls=True, network='xhttp', alpn=['h3']),
                node('vless', 'h3 download', tls=True, network='xhttp',
                     xhttp_opts={'path': '/', 'download-settings': {'alpn': ['h3']}})]

    def test_a_node_that_points_back_to_this_program_is_refused(self):
        for server, port, options, more in (
                ('127.0.0.1', 7890, None, {}), ('0.0.0.0', 7890, None, {}),
                ('::1', 9090, None, {'control_port': 9090, 'secret': 's'}),
                ('localhost', 1081, Options(mode='blocked', desync_port=1081), {})):
            self.assertEqual(self.code([node('socks5', '', server, port)], options, **more), 'node_loops_back')
        make([node('socks5', server='127.0.0.1', port=1080), node('socks5', 'other', '192.0.2.1', 7890)])

    def test_the_node_handshake_can_go_through_the_local_bypass(self):
        pool = [node('trojan'), reality(), node('hysteria2'), node('vless', 'open')]
        found = by_name(make(pool, Options(fragment='record', desync_port=1081)))
        self.assertEqual([found[item.name].get('dialer-proxy') for item in pool], ['Desync', None, None, None])
        self.assertEqual(self.code(pool, Options(fragment='tcp')), 'fragment_needs_desync')
        # The splitter carries TCP only: through it these nodes would never connect.
        found = make(self.over_udp(), Options(fragment='record', desync_port=1081))['proxies'][:-1]
        self.assertEqual({proxy['name']: proxy.get('dialer-proxy') for proxy in found},
                         {item.name: None for item in self.over_udp()})
        chained = by_name(make(pool, Options(fragment='tcp', desync_port=1081, chain=(pool[0].key, pool[1].key))))
        self.assertEqual([chained[name]['dialer-proxy'] for name in ('trojan', 'reality')], ['Desync', 'trojan'])

    @staticmethod
    def refused_dns(*values):
        return sum(refusal(Options, near_dns=(value,))[0] == 'invalid_dns' for value in values)

    def test_dns_does_not_leave_the_tunnel(self):
        dns = make([reality()])['dns']
        outside = [f'https://{address}:443/dns-query' for address in ('1.1.1.1', '8.8.8.8', '9.9.9.9')]
        self.assertEqual((dns['enhanced-mode'], dns['ipv6'], dns['direct-nameserver']), ('fake-ip', False, ['system']))
        self.assertEqual(dns['nameserver'], [item + '#Open' for item in outside])
        self.assertEqual(dns['proxy-server-nameserver'], outside)
        named = make([reality()], Options(dns=('https://dns.example/abc', 'tls://1.0.0.1'), tun=True))['dns']
        self.assertEqual(named['nameserver'], ['https://dns.example:443/abc#Open', 'tls://1.0.0.1:853#Open'])
        # A resolver known by name is found with a numeric one, never with the core's built-in servers.
        self.assertEqual(named['default-nameserver'], ['tls://1.0.0.1:853'])
        # The system resolver may point into the TUN.
        self.assertEqual(named['direct-nameserver'], ['https://dns.example:443/abc', 'tls://1.0.0.1:853'])
        # Where the encrypted ones are closed, that of the network answers for direct sites and for local names only.
        near = make([reality()], Options(tun=True, near_dns=('192.168.1.1', 'fd00::1')))['dns']
        self.assertEqual(near['direct-nameserver'], [*outside, 'udp://192.168.1.1:53', 'udp://[fd00::1]:53'])
        self.assertEqual(list(near['nameserver-policy'].values()), [['udp://192.168.1.1:53', 'udp://[fd00::1]:53']])
        self.assertEqual((near['nameserver'], near['proxy-server-nameserver']), ([item + '#Open' for item in outside], outside))
        self.assertEqual(make([reality()], Options(near_dns=('192.168.1.1',)))['dns'], dns)
        self.assertEqual(self.refused_dns('system', 'tcp://1.1.1.1', 'https://1.1.1.1/dns-query', 'a.example'), 4)
        chosen = make([reality()], Options(direct_dns=('9.9.9.9', 'system'), dns_upstream_via_proxy=False))['dns']
        for name in ('direct-nameserver', 'proxy-server-nameserver'):
            self.assertEqual(chosen[name], ['udp://9.9.9.9:53', 'system'])
        self.assertFalse([item for item in chosen['nameserver'] if '#' in item])

    def test_a_wireguard_node_asks_dns_through_itself(self):
        # Through the group it could never pass its first test: the kill switch keeps the group closed until then.
        own = node('wireguard', 'own', dns=['10.0.0.1'], remote_dns_resolve=True)
        ignored = node('wireguard', 'ignored', dns=['10.0.0.1'])        # The core does not read this list alone.
        found = by_name(make([node('wireguard'), own, ignored, node('trojan')],
                             Options(dns=('https://dns.example/q', 'tls://1.0.0.1'))))
        for name, expected in (('wireguard', ['tls://1.0.0.1:853']), ('ignored', ['tls://1.0.0.1:853']),
                               ('own', ['10.0.0.1'])):
            self.assertEqual((found[name]['remote-dns-resolve'], found[name]['dns']), (True, expected))
        self.assertNotIn('dns', found['trojan'])
        named = by_name(make([node('wireguard')], Options(dns=('https://dns.example/q',))))['wireguard']
        self.assertEqual(named['dns'], list(profile.DEFAULT_DNS))       # A name would need one more resolver.

    def test_tun(self):
        self.assertEqual(make([reality()])['tun'], {'enable': False})
        for system, device, mode in (('linux', 'pwbopen0', None), ('windows', 'pwbopen0', 'hijack'),
                                       ('macos', None, 'native'), (None, None, None)):
            config = make([reality()], Options(tun=True, platform=system))
            tun = config['tun']
            self.assertEqual((tun.get('device'), tun.get('dns-mode')), (device, mode))
            for key in ('enable', 'auto-route', 'strict-route', 'auto-detect-interface', 'disable-icmp-forwarding'):
                self.assertIs(tun[key], True, key)
            self.assertEqual(tun['dns-hijack'], ['any:53', 'tcp://any:53'])
            # The core leaves NAT64 outside on macOS only. The list for IPv4 has to stay its own.
            routes = [ipaddress.ip_network(item) for item in tun.get('route-address', ())]
            self.assertEqual(any(ipaddress.ip_address('64:ff9b::808:808') in item for item in routes), system == 'macos')
            self.assertEqual({item.version for item in routes}, {6} if system == 'macos' else set())
            self.assertEqual(sum(item.num_addresses for item in ipaddress.collapse_addresses(routes)),
                             2 ** 128 - 2 ** 120 + 2 ** 96 if system == 'macos' else 0)
            # IPv6 is off, so it has to be captured and refused rather than left to the system.
            self.assertTrue(config['ipv6'] and tun['inet6-address'])
            self.assertEqual(send(config, '2001:4860:4860::8888'), 'REJECT')
            self.assertEqual(send(config, '192.168.1.1', 53, 'udp'), 'REJECT')

    def test_the_closed_state_exists_for_the_whole_computer_too(self):
        # It is no program on this computer whose connections could come back, although its address is a local one.
        for platform in ('linux', 'windows'):
            config = profile.build([CLOSED], profile.Options(tun=True, platform=platform), mixed_port=7890)
            self.assertEqual([row['port'] for row in config['proxies']], [1])
            self.assertEqual(config['rules'][-1], 'MATCH,REJECT')

    def test_local_helpers_do_not_re_enter_the_tun(self):
        local = node('socks5', server='127.0.0.1', port=1080)
        self.assertEqual(self.code([local], Options(tun=True)), 'local_helper_needs_bypass')
        # The bypass of this application binds its connections to the network card, see `elevated.outside`.
        self.assertEqual(make([reality()], Options(tun=True, desync_port=1081))['tun']['enable'], True)
        config = make([local], Options(tun=True, local_apps=('dnstt', '/opt/helper app/python')))
        payload = config['rule-providers']['helpers-apps']['payload']
        self.assertEqual(payload, ['PROCESS-NAME,dnstt', 'PROCESS-PATH,/opt/helper app/python'])
        self.assertEqual(send(config, 'x.example', app='dnstt'), 'DIRECT')
        by_address = make([local], Options(tun=True, bypass_addresses=('192.0.2.53',)))
        self.assertEqual(by_address['tun']['route-exclude-address'], ['192.0.2.53/32'])
        self.assertEqual(send(by_address, '192.0.2.53', 53, 'udp'), 'DIRECT')

    def test_captured_and_sealed(self):
        config = make([reality()], Options(tun=True, bypass_addresses=('192.0.2.53',)))
        before = config['tun']
        captured = profile.captured(config)['tun']
        self.assertEqual(captured['route-exclude-address'], ['192.0.2.53/32', *profile.ROUTE_PROBES])
        self.assertEqual(before['route-exclude-address'], ['192.0.2.53/32'])
        self.assertTrue(captured['inet6-address'])
        self.assertEqual(profile.captured(make([reality()], Options(tun=True)), ipv6=False)['tun']['inet6-address'], [])
        self.assertEqual(profile.captured(make([reality()]))['tun'], {'enable': False})
        group = profile.sealed(config)['proxy-groups'][0]
        self.assertEqual((group['name'], group['proxies'][-1]), ('Open', 'REJECT'))
        with self.assertRaises(UnblockError):
            profile.sealed({'mode': 'rule', 'proxy-groups': [{'name': 'Open', 'proxies': ['DIRECT']}]})

    def test_listeners(self):
        config = make([reality()], control_port=9090, secret='control', password='pass')
        for name, value in {'mixed-port': 7890, 'bind-address': '127.0.0.1', 'allow-lan': False, 'secret': 'control',
                            'external-controller': '127.0.0.1:9090', 'authentication': ['workbench:pass']}.items():
            self.assertEqual(config[name], value)
        self.assertEqual(build([reality()], Options(), mixed_port='7890')['mixed-port'], 7890)
        for more in ({}, {'control_port': 9, 'secret': ''}):
            self.assertNotIn('external-controller', make([reality()], **more))
        for more, code in (({'control_port': 9090}, 'control_secret_required'), ({'password': ''}, 'invalid_secret'),
                           ({'control_port': 7890, 'secret': 's'}, 'invalid_port'),
                           ({'password': 'a\nb'}, 'invalid_secret')):
            self.assertEqual(self.code([reality()], **more), code)

    def test_other_devices_do_not_reach_local_services(self):
        config = make([reality()], Options(lan=True))
        self.assertEqual((config['allow-lan'], config['bind-address'], config['skip-auth-prefixes']),
                         (True, '*', ['127.0.0.0/8', '::1/128']))
        self.assertTrue('192.168.0.0/16' in config['lan-allowed-ips'] and '0.0.0.0/0' not in config['lan-allowed-ips'])
        for host in ('127.0.0.1', '::1', '0.0.0.0'):
            self.assertEqual(send(config, host, 9090, source='192.168.1.50'), 'REJECT')
        self.assertEqual(send(config, '127.0.0.1', 9090), 'DIRECT')
        self.assertEqual(send(config, 'x.example', source='192.168.1.50'), 'Open')

    def test_names_from_other_devices_never_go_out_directly(self):
        # Any of them may resolve to 127.0.0.1, and the core asks again after a rule has seen the answer.
        lists = dict(domains=('b.example', '198.51.100.0/24'), direct_domains=('bank.example', '192.0.2.0/24'))
        local = node('socks5', 'relay', '127.0.0.1', 1080)
        for options in (Options(lan=True, mode='blocked', **lists), Options(lan=True, mode='except', **lists),
                        Options(lan=True, mode='except', direct_countries=('RU',), geoip=True),
                        Options(lan=True, mode='blocked', desync_port=1081, **lists), Options(lan=True),
                        Options(lan=True, mode='blocked', tun=True, local_apps=('x',), **lists)):
            config = make([reality(), local], options)
            for host in ('b.example', 'rebind.example', 'www.bank.example', 'evil.ru', '127.1'):
                for network in ('tcp', 'udp'):
                    self.assertEqual(send(config, host, 9090, network, source='192.168.1.50'), 'Open')
                self.assertEqual(send(config, host, 9090, 'udp', source='192.168.1.50', tunnel_udp=False), 'REJECT')
            for host in ('printer.local', 'nas.lan', '127.0.0.1', '::1'):
                self.assertEqual(send(config, host, 9090, source='192.168.1.50'), 'REJECT', host)
            self.assertEqual(send(config, 'printer.local'), 'DIRECT')
            self.assertEqual(send(config, '192.168.1.1', source='192.168.1.50'), 'DIRECT')
        # The programs of this computer keep the lists, those that come through the TUN too.
        for source in ('127.0.0.1', '198.18.0.1', 'fdfe:dcba:9876::1'):
            self.assertEqual([send(config, host, source=source) for host in ('b.example', 'x.example', 'bank.example')],
                             ['Open', 'DIRECT', 'DIRECT'])
        public = node('trojan', source='public')
        config = make([public], Options(lan=True, mode='blocked', allow_public=True, **lists))
        self.assertEqual([send(config, 'x.example', port, source='10.0.0.9') for port in (80, 443)], ['REJECT', 'Open'])
        # Without a node there is no other way for such a name than a direct one.
        self.assertEqual(self.code([], Options(lan=True, mode='blocked', desync_port=1081)), 'no_nodes')

    def test_encoding_is_valid_for_yaml_and_keeps_text(self):
        config = make([node('trojan', '\U0001f1e9\U0001f1ea Берлин', password='a\x85\x7f\u2028\ufffe"\\\t')])
        content = encode(config)
        self.assertEqual(json.loads(content), config)
        self.assertIn('\U0001f1e9\U0001f1ea Берлин'.encode(), content)
        self.assertFalse(re.search('[\x00-\x09\x0b-\x1f\x7f-\x9f\u2028\ufffe]', content.decode()))
        self.assertEqual(refusal(encode, {'x': '\ud800'}), ('invalid_field', None))


# -- sing-box ---------------------------------------------------------------
DIAL = 'type tag detour tcp_fast_open tcp_multi_path domain_resolver '
SERVER = DIAL + 'server server_port '
V2RAY = SERVER + 'network tls multiplex transport '
#: Fields of option/*.go in sing-box 1.12.0 that a profile may use. A typo fails here.
SING = {name: set(fields.split()) for name, fields in {
    'vless': V2RAY + 'uuid flow packet_encoding', 'trojan': V2RAY + 'password',
    'vmess': V2RAY + 'uuid security alter_id global_padding authenticated_length packet_encoding',
    'shadowsocks': SERVER + 'network method password plugin plugin_opts udp_over_tcp multiplex',
    'shadowtls': SERVER + 'version password tls',
    'hysteria2': SERVER + 'network password server_ports hop_interval up_mbps down_mbps obfs tls',
    'tuic': SERVER + 'network uuid password congestion_control udp_relay_mode zero_rtt_handshake heartbeat tls',
    'anytls': SERVER + 'password idle_session_check_interval idle_session_timeout min_idle_session tls',
    'ssh': SERVER + 'user password private_key private_key_passphrase host_key host_key_algorithms',
    'socks': SERVER + 'network version username password', 'http': SERVER + 'username password headers tls',
    'wireguard': DIAL + 'address private_key mtu peers', 'direct': DIAL,
    'selector': 'type tag outbounds default interrupt_exist_connections',
    'urltest': 'type tag outbounds url interval tolerance idle_timeout interrupt_exist_connections'}.items()}
SING_TLS = set('enabled disable_sni server_name insecure alpn fragment record_fragment ech utls reality'.split())
SING_TRANSPORT = {'http': 'host path method headers', 'grpc': 'service_name', 'httpupgrade': 'host path headers',
                  'ws': 'path headers max_early_data early_data_header_name'}


class SingBoxTest(unittest.TestCase):
    def render(self, nodes, options=None):
        rendered = profile_singbox.build(nodes, options or Options())
        config, tags = rendered.config, {}
        for item in config['outbounds'] + config.get('endpoints', []):
            self.assertNotIn(item['tag'], tags)
            tags[item['tag']] = item
            self.assertFalse(item.keys() - SING[item['type']], item['type'])
            self.assertFalse(item.get('tls', {}).keys() - SING_TLS)
            if transport := item.get('transport'):
                self.assertFalse(transport.keys() - {'type'} - set(SING_TRANSPORT[transport['type']].split()))
        for item in tags.values():
            for name in [*item.get('outbounds', ()), *([item['detour']] if 'detour' in item else [])]:
                self.assertIn(name, tags)
        for rule in config['route']['rules']:
            self.assertTrue(rule.keys() & {'action', 'outbound'})
            self.assertIn(rule.get('outbound', 'DIRECT'), tags)
        self.assertIn(config['route']['final'], tags)
        servers = {server['tag'] for server in config['dns']['servers']}
        self.assertTrue({rule.get('server', 'dns-open') for rule in config['dns']['rules']} <= servers)
        json.dumps(config, allow_nan=False)
        return config, tags, rendered.skipped

    def one(self, item, options=None):
        _, tags, skipped = self.render([item], options)
        self.assertEqual(skipped, ())
        return {key: value for key, value in tags[item.name].items() if key not in ('type', 'tag')}

    def test_reality(self):
        self.assertEqual(self.one(reality()), {
            'server': 'a.example', 'server_port': 443, 'uuid': UUID, 'flow': 'xtls-rprx-vision',
            'tls': {'enabled': True, 'server_name': 'allowed.example',
                    'reality': {'enabled': True, 'public_key': REALITY, 'short_id': 'ab'},
                    'utls': {'enabled': True, 'fingerprint': 'chrome'}}})

    def test_websocket_takes_the_name_and_early_data_from_the_link(self):
        given = {'path': '/a?ed=2048', 'headers': {'host': 'cdn.example', 'X': 1}}
        found = self.one(node('vless', tls=True, network='ws', client_fingerprint='safari16', ws_opts=given,
                              alpn=['h2', 'http/1.1']))
        self.assertEqual(found['transport'], dict(
            type='ws', path='/a', headers={'Host': 'cdn.example', 'X': '1'}, max_early_data=2048,
            early_data_header_name='Sec-WebSocket-Protocol'))
        # The transport chooses the HTTP version. With h2 in the list a server picks what a WebSocket cannot use.
        self.assertEqual(found['tls'], dict(enabled=True, server_name='cdn.example',
                                            utls={'enabled': True, 'fingerprint': 'safari'}))
        self.assertEqual(self.one(node('trojan', network='ws', ws_opts=given))['tls'], {'enabled': True})
        self.assertEqual(self.one(node('trojan', alpn=['h2']))['tls'], {'enabled': True, 'alpn': ['h2']})
        # sing-box would ask for '/a%3Fx=1' here.
        for path, code in (('/a?x=1&ed=2048', 'unsupported_transport'), ('/a?x=1', 'unsupported_transport'),
                           ('/%zz', 'invalid_field')):
            for upgrade in (False, True):
                bad = node('vless', 'bad', network='ws', ws_opts={'path': path, 'v2ray-http-upgrade': upgrade})
                self.assertEqual(self.render([reality(), bad])[2][0].code, code)
        for path, expected in (('/p?ed=1', '/p'), ('/p', '/p'), ('/p#x', '/p'), ('', '/')):
            given = self.one(node('trojan', network='ws', ws_opts={'path': path}))
            self.assertEqual(given['transport']['path'], expected)

    def test_other_transports(self):
        host = {'Host': 'h.example'}
        for network, given, expected in (
                ('ws', {'path': '/u?ed=2560', 'headers': host, 'v2ray-http-upgrade': True},
                 {'type': 'httpupgrade', 'path': '/u', 'host': 'h.example'}),
                ('grpc', {'grpc-service-name': 'svc'}, {'type': 'grpc', 'service_name': 'svc'}),
                ('h2', {'path': '/h', 'host': ['h.example']}, {'type': 'http', 'path': '/h', 'host': ['h.example']})):
            found = self.one(node('vmess', tls=True, network=network, **{network + '_opts': given}))
            self.assertEqual(found['transport'], expected)
        plain = self.one(node('vmess', network='http', http_opts={'path': ['/x'], 'headers': {'Host': ['h.example']}}))
        self.assertEqual(plain['transport'], {'type': 'http', 'path': '/x', 'host': ['h.example'], 'method': 'GET'})
        mux = self.one(node('trojan', smux={'enabled': True, 'protocol': 'yamux', 'max-connections': 4, 'brutal-opts': {
            'enabled': True, 'up': '20 Mbps', 'down': '1 Gbps'}}))['multiplex']
        self.assertEqual(mux, dict(enabled=True, protocol='yamux', max_connections=4,
                                   brutal=dict(enabled=True, up_mbps=20, down_mbps=1000)))
        for checked, expected in ((None, 'auto'), (True, 'aes-128-gcm')):   # 'auto' in TLS is no encryption
            self.assertEqual(self.one(node('vmess', tls=True, skip_cert_verify=checked))['security'], expected)

    def test_quic_types(self):
        found = self.one(node('hysteria2', ports='443,5000-6000', hop_interval='15-30', up='100 Mbps', down='25 MBps',
                              obfs='salamander', obfs_password='o', sni='s.example', client=None))
        self.assertEqual(found, {'server': 'a.example', 'server_ports': ['443:443', '5000:6000'], 'hop_interval': '15s',
                                 'up_mbps': 100, 'down_mbps': 200, 'password': 'secret',
                                 'obfs': {'type': 'salamander', 'password': 'o'},
                                 'tls': {'enabled': True, 'server_name': 's.example'}})
        tuic = self.one(node('tuic', ip='192.0.2.9', reduce_rtt=True, heartbeat_interval=10000))
        self.assertEqual((tuic['server'], tuic['tls'], tuic['heartbeat'], tuic['zero_rtt_handshake']),
                         ('192.0.2.9', {'enabled': True, 'server_name': 'a.example', 'alpn': ['h3']}, '10000ms', True))

    def test_wireguard_is_an_endpoint_and_other_types(self):
        config, tags, _ = self.render([node('wireguard', reserved=[1, 2, 3], ipv6='fd00::2', mtu=1280,
                                            persistent_keepalive=25)])
        self.assertEqual(config['endpoints'], [{
            'type': 'wireguard', 'tag': 'wireguard', 'address': ['10.0.0.2/32', 'fd00::2/128'], 'private_key': WG_KEY,
            'mtu': 1280, 'peers': [{'address': 'a.example', 'port': 443, 'public_key': WG_KEY, 'reserved': [1, 2, 3],
                                    'allowed_ips': ['0.0.0.0/0', '::/0'], 'persistent_keepalive_interval': 25}]}])
        self.assertEqual(tags['Open']['outbounds'], ['Auto', 'wireguard'])

    def test_shadowsocks_plugins(self):
        obfs = self.one(node('ss', plugin='obfs', plugin_opts={'mode': 'tls', 'host': 'a;b.example'}))
        self.assertEqual((obfs['plugin'], obfs['plugin_opts'], obfs['network']),
                         ('obfs-local', 'obfs=tls;obfs-host=a\\;b.example', 'tcp'))
        v2ray = self.one(node('ss', plugin='v2ray-plugin', plugin_opts={
            'mode': 'websocket', 'tls': True, 'host': 'h.example', 'path': '/a=1', 'mux': False}))
        self.assertEqual(v2ray['plugin_opts'], 'mode=websocket;tls;host=h.example;path=/a\\=1;mux=0')
        cover = {'host': 'cover.example', 'password': 'p', 'version': 3, 'skip-cert-verify': True}
        _, tags, _ = self.render([node('ss', plugin='shadow-tls', plugin_opts=cover), node('trojan', 'ss ShadowTLS')])
        self.assertNotIn('server', tags['ss'])
        cover = tags[tags['ss']['detour']]
        self.assertIs(cover['tls']['insecure'], True)
        self.assertEqual([cover[name] for name in ('type', 'server', 'version')], ['shadowtls', 'a.example', 3])
        self.assertEqual(cover['tls']['server_name'], 'cover.example')
        ssh = self.one(node('ssh', username='u', private_key='-----BEGIN OPENSSH PRIVATE KEY-----\nx', host_key=['k']))
        self.assertEqual((ssh['user'], ssh['private_key'][0][-1], ssh['host_key']), ('u', 'x', ['k']))
        socks = self.one(node('socks5', username='u', password='p'))
        self.assertEqual((socks['version'], socks['network'], socks['username']), ('5', 'tcp', 'u'))

    def test_what_has_no_equivalent_is_listed_with_the_reason(self):
        pool = [reality(), node('vless', 'x', tls=True, network='xhttp'), node('vless', 'pq', encryption='mlkem768.x'),
                node('trojan', 'pin', fingerprint='ab' * 32), node('wireguard', 'awg', amnezia_wg_option={'jc': 4}),
                node('tuic', 'v4', uuid=None, password=None, token='t'), node('ssh', 'file', private_key='/home/u/key'),
                node('ss', 'old', cipher='aes-256-ofb'), node('socks5', 'relay', '127.0.0.1', 1080),
                node('vmess', 'h1', tls=True, network='http'),
                node('trojan', 'mux', smux={'enabled': True, 'protocol': 'x'}),
                node('ss', 'query', plugin='v2ray-plugin', plugin_opts={'mode': 'websocket', 'path': '/?a=1'}),
                node('ss', 'cover', plugin='shadow-tls', plugin_opts={'host': 'c.example', 'fingerprint': 'ab' * 32})]
        _, tags, skipped = self.render(pool)
        self.assertEqual({item.name: item.code for item in skipped}, {
            'x': 'unsupported_transport', 'pq': 'unsupported_encryption', 'pin': 'unsupported_pin',
            'awg': 'unsupported_amnezia', 'v4': 'unsupported_version', 'file': 'local_key_file',
            'old': 'unsupported_cipher', 'relay': 'local_only', 'h1': 'unsupported_transport', 'mux': 'invalid_field',
            'query': 'unsupported_plugin', 'cover': 'unsupported_pin'})
        self.assertEqual(tags['Auto']['outbounds'], ['reality'])
        self.assertEqual(refusal(profile_singbox.build, pool[1:], Options())[0], 'nothing_supported')
        self.assertEqual(profile_singbox._CONVERTERS.keys(), IMPORT_FIELDS.keys() - {'naive'})
        public = node('trojan', source='public')
        self.assertEqual(refusal(profile_singbox.build, [public], Options())[0], 'public_nodes_need_consent')
        self.assertNotIn('secret', repr(profile_singbox.build([node('trojan')], Options())))

    def test_chain_and_fragmentation(self):
        entry, last = node('trojan', tfo=True), reality()
        _, tags, _ = self.render([last, entry], Options(chain=(entry.key, last.key), fragment='record'))
        self.assertEqual([tags[name].get('detour') for name in ('trojan', 'reality')], [None, 'trojan'])
        self.assertEqual([tags[name]['tls'].get('record_fragment') for name in ('trojan', 'reality')], [True, None])
        self.assertIs(tags['trojan']['tcp_fast_open'], True)
        self.assertEqual(tags['Open']['outbounds'], ['Auto', 'reality'])
        self.assertIs(self.one(node('trojan'), Options(fragment='tcp'))['tls']['fragment'], True)
        for last, expected in ((node('wireguard'), 'xudp'), (node('tuic'), None)):
            carrier = node('vmess')
            _, tags, _ = self.render([carrier, last], Options(chain=(carrier.key, last.key)))
            self.assertEqual(tags['vmess'].get('packet_encoding'), expected)
        other = node('vless', network='xhttp')
        self.assertEqual(refusal(profile_singbox.build, [entry, other], Options(chain=(entry.key, other.key))),
                         ('chain_unsupported', 'unsupported_transport'))

    def test_names_are_resolved_inside_the_tunnel(self):
        config, tags, _ = self.render([reality()], Options(dns=('https://dns.example/q', 'https://1.0.0.1/q')))
        servers = {item['tag']: item for item in config['dns']['servers']}
        self.assertEqual(servers['dns-open'], dict(type='https', tag='dns-open', server='dns.example', path='/q',
                                                   server_port=443, detour='Open', domain_resolver='dns-nodes'))
        self.assertEqual((servers['dns-nodes']['server'], servers['dns-direct']['type']), ('1.0.0.1', 'local'))
        self.assertNotIn('detour', servers['dns-nodes'])
        self.assertEqual((config['route']['default_domain_resolver'], tags['DIRECT']['domain_resolver']),
                         ('dns-nodes', 'dns-direct'))
        self.assertEqual((config['dns']['final'], config['dns']['strategy']), ('dns-open', 'ipv4_only'))
        # Without a short life a remembered address opens another site after the next start.
        self.assertEqual(config['dns']['rules'][-1],
                         {'query_type': ['A', 'AAAA'], 'server': 'dns-fake', 'rewrite_ttl': 1})
        local = config['dns']['rules'][0]
        short = [bool(re.search(local['domain_regex'][0], name)) for name in ('nas', 'a.b')]
        self.assertEqual((local['server'], short), ('dns-direct', [True, False]))
        self.assertEqual(config['inbounds'][0]['address'], ['198.19.0.1/30', 'fcfe:dcba:9876::1/126'])

    def test_a_node_with_ech_can_look_up_its_key(self):
        pool = [node('vless', 'own', tls=True, servername='s.example', ech_opts={'enable': True}),
                node('trojan', ech_opts={'enable': True}),
                node('anytls', server='keyed.example', ech_opts={'enable': True, 'config': 'QUJD'}),
                reality(ech_opts={'enable': True})]
        config, tags, _ = self.render(pool)
        # The rule for the same record further down answers with nothing.
        self.assertEqual(config['dns']['rules'][0], {
            'query_type': ['HTTPS'], 'domain': ['a.example', 's.example'], 'server': 'dns-nodes'})
        self.assertNotIn('ech', tags['reality']['tls'])         # sing-box refuses the pair

    def test_a_short_list_is_tested_more_often(self):
        # Before 1.14 only the next test leaves a dead node.
        for count, given, expected in ((1, 300, '300s'), (2, 300, '60s'), (2, 30, '30s'), (50, 300, '150s'),
                                       (200, 300, '300s')):
            pool = [node('ss', str(number), port=number) for number in range(1, count + 1)]
            _, tags, _ = self.render(pool, Options(interval=given))
            self.assertEqual((tags['Auto']['interval'], tags['Auto']['idle_timeout']), (expected, '1800s'))

    def test_routes(self):
        for options in (dict(apps=('Telegram.exe',)), dict(domains=('# note',))):
            self.assertEqual(refusal(profile_singbox.build, [reality()], Options(mode='blocked', **options))[0],
                             'domains_required')
        public = node('vless', 'public', tls=True, source='public')
        config, _, _ = self.render([public], Options(
            allow_public=True, mode='blocked', domains=('b.example', '91.108.4.0/22'),
            direct_domains=('d.example',), desync_port=1, apps=('org.telegram.messenger', 'Telegram.exe')))
        rules, listed = config['route']['rules'], {'domain_suffix': ['b.example'], 'ip_cidr': ['91.108.4.0/22']}
        package = {'package_name': ['org.telegram.messenger']}
        self.assertEqual(rules[-8:], [
            {'domain_suffix': ['d.example'], 'outbound': 'DIRECT'},
            dict(listed, port=list(profile.PLAIN_PORTS), action='reject'), dict(listed, outbound='Open'),
            dict(package, port=list(profile.PLAIN_PORTS), action='reject'), dict(package, outbound='Open'),
            {'network': 'udp', 'port': 443, 'action': 'reject'}, {'network': 'tcp', 'action': 'sniff'},
            {'network': 'tcp', 'protocol': 'tls', 'outbound': 'DIRECT', 'tls_record_fragment': True}])
        self.assertEqual(config['route']['final'], 'DIRECT')
        # A sniffed name would replace the known one, so only plain addresses are looked at.
        self.assertEqual(rules[:2], [{'port': 53, 'action': 'hijack-dns'},
                                     {'ip_cidr': ['0.0.0.0/0', '::/0'], 'action': 'sniff'}])
        self.assertNotIn('sniff', [rule.get('action') for rule in self.render([reality()])[0]['route']['rules']])
        self.assertIn({'ip_version': 6, 'action': 'reject'}, rules)
        config, _, _ = self.render([reality()], Options(mode='except', direct_countries=('RU',), strategy='manual'))
        self.assertEqual(config['route']['rules'][-1], dict(domain_suffix=['ru', 'su', 'xn--p1ai'], outbound='DIRECT'))
        self.assertEqual((config['route']['final'], config['outbounds'][0]['default']), ('Open', 'reality'))
        # The handshake can be split on the phone without any server.
        config, tags, _ = self.render([], Options(mode='blocked', desync_port=1))
        self.assertFalse('Open' in tags or 'detour' in config['dns']['servers'][0])


# -- the real core on 127.0.0.1 ---------------------------------------------
DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
SING_BOX = os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX')


def read_address(stream):
    kind = stream.read(1)[0]
    if kind == 3:
        host = stream.read(stream.read(1)[0]).decode()
    else:
        host = str(ipaddress.ip_address(stream.read(4 if kind == 1 else 16)))
    return host, struct.unpack('>H', stream.read(2))[0]


def pack_address(host, port):
    try:
        address = ipaddress.ip_address(host)
        head = (b'\1' if address.version == 4 else b'\4') + address.packed
    except ValueError:
        head = b'\3' + bytes([len(host)]) + host.encode()
    return head + struct.pack('>H', port)


class Server(socketserver.ThreadingTCPServer):
    """A web server on 127.0.0.1 that says who answered."""
    daemon_threads, block_on_close = True, False

    def __init__(self, label):
        self.label, self.seen, self.peers, self.served = label, [], [], 0
        super().__init__(('127.0.0.1', 0), None)
        self.port = self.server_address[1]
        threading.Thread(target=self.serve_forever, args=(0.02,), daemon=True).start()

    def finish_request(self, peer, _):
        self.peers.append(peer)
        peer.settimeout(5)
        # A closed connection reads as an empty string, hence the last two.
        with suppress(OSError, IndexError, struct.error), peer.makefile('rb') as stream:
            self.handle(peer, stream)

    def handle(self, peer, stream, host=''):
        first = stream.readline()
        while stream.readline() not in (b'\r\n', b''):
            pass
        body = b'' if b'/generate_204' in first else f'{self.label} {host}'.encode()
        if first:
            self.served += 1
            peer.sendall(b'HTTP/1.1 %d OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n' % (
                200 if body else 204, len(body)) + body)

    def close(self):
        self.shutdown()
        self.server_close()
        for peer in self.peers:
            self.shutdown_request(peer)


class Socks(Server):
    """A SOCKS5 server that answers itself, or dials the 127.0.0.1 port given in `relay`."""

    def __init__(self, label, relay=None):
        self.relay, self.packets = relay or {}, []
        super().__init__(label)

    def handle(self, peer, stream):
        stream.read(stream.read(2)[1])
        peer.sendall(b'\5\0')
        command, target = stream.read(3)[1], read_address(stream)
        if command == 3:
            return self._datagram(peer)
        self.seen.append(target)
        peer.sendall(b'\5\0\0' + pack_address('127.0.0.1', 1))
        if target[0] in self.relay:
            with socket.create_connection(('127.0.0.1', self.relay[target[0]]), 5) as upstream:
                threading.Thread(target=self._copy, args=(upstream, peer), daemon=True).start()
                self._copy(stream.raw, upstream)
        elif target[1] != 443:
            super().handle(peer, stream, target[0])

    @staticmethod
    def _copy(source, target):
        read = getattr(source, 'read', None) or source.recv
        with suppress(OSError):
            while data := read(65536):
                target.sendall(data)
            target.shutdown(socket.SHUT_WR)

    def _datagram(self, peer):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.bind(('127.0.0.1', 0))
            udp.settimeout(5)
            peer.sendall(b'\5\0\0' + pack_address(*udp.getsockname()))
            data, sender = udp.recvfrom(4096)
            self.packets.append(data)
            udp.sendto(data, sender)

    def node(self, name=None, **options):
        return node('socks5', name or self.label, '127.0.0.1', self.port, **options)


class Names:
    """A DNS server where every name is 127.0.0.1."""

    def __init__(self):
        self.asked = set()
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(('127.0.0.1', 0))
        self.url = 'udp://127.0.0.1:%d' % self.socket.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        with suppress(OSError):
            while True:
                query, sender = self.socket.recvfrom(4096)
                at, name = 12, []
                while query[at]:
                    name.append(query[at + 1:at + 1 + query[at]].decode())
                    at += query[at] + 1
                self.asked.add('.'.join(name))
                kind, end = query[at + 2], at + 5
                answer = b'\xc0\x0c\0\1\0\1\0\0\0\x1e\0\4\x7f\0\0\1' if kind == 1 else b''
                self.socket.sendto(query[:2] + b'\x81\x80\0\1' + struct.pack('>H', bool(answer)) + b'\0\0\0\0'
                                   + query[12:end] + answer, sender)

    def close(self):
        self.socket.close()


def ask(port, name, kind):
    query = b'\1\1\1\0\0\1\0\0\0\0\0\0' + b''.join(
        bytes([len(part)]) + part.encode() for part in name.split('.')) + struct.pack('>BHH', 0, kind, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.settimeout(1)
        udp.sendto(query, ('127.0.0.1', port))
        answer = udp.recv(4096)
    return str(ipaddress.ip_address(answer[-4:])) if answer[7] and kind == 1 else answer[7]


def program_file():
    """The file that the system names for this process. A program that was started through a link has another name."""
    if sys.platform == 'linux':
        return os.readlink('/proc/self/exe')
    if sys.platform == 'win32':
        import ctypes
        name = ctypes.create_unicode_buffer(32768)
        ctypes.windll.kernel32.GetModuleFileNameW(None, name, len(name))
        return name.value
    return subprocess.run(['ps', '-o', 'comm=', '-p', str(os.getpid())], capture_output=True, text=True, check=True).stdout.strip()


def client_hello(name):
    context, inner, outer = ssl.create_default_context(), ssl.MemoryBIO(), ssl.MemoryBIO()
    with suppress(ssl.SSLWantReadError):
        context.wrap_bio(inner, outer, server_hostname=name).do_handshake()
    return outer.read()


class Live(unittest.TestCase):
    def setUp(self):
        self.folder = self.enterContext(tempfile.TemporaryDirectory())

    def add(self, item):
        self.addCleanup(item.close)
        return item

    def free_port(self):
        with socket.create_server(('127.0.0.1', 0)) as listener:
            return listener.getsockname()[1]

    def launch(self, *command, content=b''):
        program = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        self.addCleanup(program.wait, 5)
        self.addCleanup(program.kill)
        program.stdin.write(content)
        program.stdin.close()

    def ready(self):
        # The port opens before the program starts to handle connections.
        probe = self.add(Server('ready'))
        self.until(lambda: self.get('127.0.0.1', probe.port))

    def until(self, check, seconds=40):
        deadline = time.monotonic() + seconds
        while True:
            with suppress(OSError):
                if check():
                    return
            self.assertLess(time.monotonic(), deadline, 'nothing happened in time')
            time.sleep(0.03)

    def connect(self, host, port, command=1):
        peer = socket.create_connection(('127.0.0.1', self.port), 5)
        self.addCleanup(peer.close)
        stream = peer.makefile('rb')
        self.addCleanup(stream.close)
        peer.sendall(b'\5\1\0' + bytes([5, command, 0]) + pack_address(host, port))
        if stream.read(5)[:4] != b'\5\0\5\0':
            raise ConnectionError
        return peer, stream, read_address(stream)

    def get(self, host, port=80):
        """The label of the server that answered, or None when the connection was refused."""
        with suppress(OSError):
            peer, stream, _ = self.connect(host, port)
            peer.sendall(f'GET / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n'.encode())
            return stream.read().decode().partition('\r\n\r\n')[2] or None

    def datagram(self, host, port):
        """Send one packet through the program and return what comes back."""
        *_, relay = self.connect('0.0.0.0', 0, command=3)
        with suppress(socket.timeout), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
            udp.settimeout(0.5)
            udp.sendto(b'\0\0\0' + pack_address(host, port) + b'hello', relay)
            return udp.recv(4096)

    def sink(self):
        found = self.add(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        found.bind(('127.0.0.1', 0))
        found.settimeout(0.5)
        return found, found.getsockname()[1]


@unittest.skipUnless(DATA, 'no core is installed for the live test')
class LiveTest(Live):
    def setUp(self):
        super().setUp()
        self.core = [str(resolve_pinned(Path(DATA))[0]), '-d', self.folder, '-f', '-']

    def start(self, nodes, options, change=None, **more):
        self.port = self.free_port()
        config = build(nodes, options, mixed_port=self.port, **more)
        if change:
            change(config)
        self.launch(*self.core, content=encode(config))
        self.ready()

    def test_the_core_accepts_every_kind_of_profile(self):
        pool = [reality('\U0001f1e9\U0001f1ea a, #&'), node('trojan', 'Open', password='a\x85\x7f\u2028"\\\t'),
                node('ss', 'DIRECT'), node('hysteria2', 'Auto'), node('wireguard', 'w'), node('vmess'), node('tuic'),
                node('anytls'), node('ssh', username='u', password='p'), node('http'),
                node('socks5', 'relay', '127.0.0.1', 1080)]
        public = node('trojan', 'public', source='public')
        for number, (nodes, options, more) in enumerate((
                (pool, Options(), dict(control_port=9090, secret='s"\\', password='p:"\\')),
                (pool, Options(mode='blocked', domains=('b.example', '91.108.4.0/22'), apps=('A (b).exe', '/o/a b'),
                               direct_domains=('d.example',), desync_port=1081, fragment='record', tun=True, lan=True,
                               platform='macos', local_apps=('/x/python',), bypass_addresses=('192.0.2.1',)),
                 dict(password='p:"\\-twelve-signs')),
                ([*pool, public], Options(mode='except', direct_countries=('RU',), direct_apps=('g.exe',), tun=True,
                                          domains=('b.ru', '192.0.2.0/24'), apps=('c.exe',), ipv6=True,
                                          platform='linux', strategy='fallback', allow_public=True,
                                          local_apps=('x',)), {}),
                (pool, Options(strategy='balance', tun=True, platform='windows', local_apps=('x',), block_quic=True,
                               dns=('https://dns.example/q', 'tls://dns.example'),
                               direct_dns=('system', '1.1.1.1', 'tcp://9.9.9.9', 'tls://[2606:4700:4700::1111]')), {}),
                (pool, Options(strategy='manual', udp=False, chain=(pool[-1].key, pool[0].key, pool[4].key)), {}),
                ([], Options(mode='blocked', desync_port=1081), {}))):
            with self.subTest(number=number):
                content = encode(dict(make(nodes, options, **more), **{'log-level': 'info'}))
                checked = subprocess.run([*self.core, '-t'], input=content, capture_output=True, timeout=10)
                self.assertEqual(checked.returncode, 0, checked.stdout[-400:])
                self.assertNotRegex(checked.stdout.decode(), 'level=(warn|error|fatal)')

    def home(self, nodes, options, device):
        """The document of the home gateway without its adapter. Every connection of this test is one of `device`."""
        from proxy_workbench.unblock.connection.controller import Controller
        control = self.free_port()

        def change(config):
            config['tun'], config['dns']['listen'] = {'enable': False}, '127.0.0.1:%d' % self.free_port()
            config['rules'] = [rule.replace(device, '127.0.0.1/32') for rule in config['rules']]
        self.start(nodes, options, change, control_port=control, secret='s')
        return Controller(control, 's')

    def test_the_core_turns_the_way_of_a_device_that_may_go_directly(self):
        from proxy_workbench.unblock.connection.controller import Closer
        tunnel, origin, names = self.add(Socks('tunnel')), self.add(Server('origin')), self.add(Names())
        controller = self.home([tunnel.node()], Options(
            tun=True, gateway=True, platform='linux', direct_when_down=('192.168.1.80',), gateway_dns=(names.url,),
            test_url='http://check.example/generate_204', local_apps=('x',)), '192.168.1.80/32')
        self.assertEqual(controller.groups()['Spare'].members, ('Open', 'DIRECT'))
        found, closer = [], Closer()

        def listen():
            for visit in controller.arrivals(closer):
                found.append(tuple(visit[:2]))
        thread = threading.Thread(target=listen, daemon=True)
        thread.start()
        self.addCleanup(closer.set)
        # The core tells only what comes after somebody listens.
        self.until(lambda: self.get('site.example', origin.port) == 'tunnel site.example' and found)
        controller.select('Spare', 'DIRECT')
        self.assertEqual(self.get('site.example', origin.port), 'origin ')
        self.until(lambda: found[-1] == ('127.0.0.1', 'DIRECT'))
        controller.select('Open', 'tunnel')
        controller.select('Spare', 'Open')
        self.assertEqual(self.get('site.example', origin.port), 'tunnel site.example')
        self.until(lambda: found[-1] == ('127.0.0.1', 'tunnel'))
        self.assertEqual({*found}, {('127.0.0.1', 'DIRECT'), ('127.0.0.1', 'tunnel')})

    def test_the_core_closes_the_sites_for_adults_for_one_device(self):
        tunnel, names = self.add(Socks('tunnel')), self.add(Names())
        options = dict(tun=True, gateway=True, platform='linux', gateway_dns=(names.url,), kid_devices=('192.168.1.60',),
                       local_apps=('x',), test_url='http://check.example/generate_204')
        self.home([tunnel.node()], Options(**options, kid_domains=('+.adult.example',)), '192.168.1.60/32')
        self.assertIsNone(self.get('www.adult.example'))
        self.assertEqual(self.get('fine.example'), 'tunnel fine.example')
        for name in ('www.adult.example', 'fine.example'):      # By an address, as after a question to somebody else.
            peer, stream, _ = self.connect('198.51.100.9' if name[0] == 'w' else '198.51.100.10', 443)
            peer.sendall(client_hello(name))
            stream.read()
        self.assertEqual({host for host, port in tunnel.seen if port == 443}, {'198.51.100.10'})
        self.home([tunnel.node()], Options(**options), '192.168.1.60/32')
        self.assertIsNone(self.get('fine.example'))             # Without the list nothing is open.

    def test_another_node_takes_over_and_nothing_falls_back_to_a_direct_connection(self):
        first, second, origin = self.add(Socks('first')), self.add(Socks('second')), self.add(Server('origin'))
        names = self.add(Names())
        self.start([first.node(), second.node()], Options(
            strategy='fallback', test_url='http://check.example/generate_204', direct_dns=(names.url,)))
        self.until(lambda: ('check.example', 80) in second.seen)
        self.assertEqual(self.get('site.example'), 'first site.example')
        self.assertEqual([self.get(host, origin.port) for host in ('localhost', 'a.b.localhost')], ['origin '] * 2)
        self.assertIsNone(self.get('2001:db8::1'))
        first.close()
        # The interval is five minutes, so only the failure itself can cause the switch.
        self.until(lambda: self.get('site.example') == 'second site.example', 12)
        second.close()
        self.assertIsNone(self.get('direct.example', origin.port))
        self.assertEqual((origin.served, names.asked), (2, set()))

    def test_chain_passes_through_each_node_in_order_and_skips_the_listed_sites(self):
        last, names, origin = self.add(Socks('exit')), self.add(Names()), self.add(Server('origin'))
        entry = self.add(Socks('entry', relay={'exit.example': last.port}))
        nodes = [node('socks5', 'exit', 'exit.example', last.port), entry.node()]
        self.start(nodes, Options(chain=(nodes[1].key, nodes[0].key), strategy='manual', direct_dns=(names.url,),
                                  mode='except', direct_domains=('bank.example',)))
        self.assertEqual(self.get('site.example'), 'exit site.example')
        self.assertEqual(self.get('www.bank.example', origin.port), 'origin ')
        self.assertEqual((entry.seen, last.seen), ([('exit.example', last.port)], [('site.example', 80)]))
        self.assertEqual(names.asked, {'www.bank.example'})     # the entry resolves the name of the exit

    def test_another_device_does_not_reach_this_computer_through_a_foreign_name(self):
        tunnel, origin, names = self.add(Socks('tunnel')), self.add(Server('origin')), self.add(Names())

        def closed(config):                 # The test itself stays on this computer.
            config.update({'allow-lan': False, 'bind-address': '127.0.0.1'})

        def as_another_device(config):      # The client of the test plays it: 127.0.0.1 is a stranger now.
            closed(config)
            config['rules'] = [rule.replace('SRC-IP-CIDR,127.0.0.0/8', 'SRC-IP-CIDR,127.0.0.2/32')
                               for rule in config['rules']]

        self.ready = lambda: self.until(lambda: self.get('ready.example'))
        for mode in ('blocked', 'except'):
            options = Options(lan=True, mode=mode, domains=('b.example',), direct_domains=('bank.example',),
                              strategy='manual', direct_dns=(names.url,))
            self.start([tunnel.node()], options, as_another_device, password='twelve-signs')
            for host in ('rebind.example', 'bank.example', 'b.example', '127.1'):
                self.assertEqual(self.get(host, origin.port), f'tunnel {host}')
            for host in ('nas.lan', 'localhost', '127.0.0.1'):
                self.assertIsNone(self.get(host, origin.port))
            self.assertEqual((origin.served, names.asked), (0, set()))
        del self.ready
        self.start([tunnel.node()], options, closed, password='twelve-signs')
        self.assertEqual(self.get('bank.example', origin.port), 'origin ')

    def test_only_the_listed_traffic_uses_the_tunnel(self):
        tunnel, origin, names = self.add(Socks('tunnel')), self.add(Server('origin')), self.add(Names())
        nodes = [node('socks5', 'tunnel', 'node.example', tunnel.port)]
        self.start(nodes, Options(mode='blocked', domains=('blocked.example', '198.51.100.0/24'), strategy='manual',
                                  direct_dns=(names.url,)))
        for host in ('blocked.example', 'www.blocked.example', '198.51.100.9'):
            self.assertEqual(self.get(host), f'tunnel {host}')
        self.assertEqual(self.get('notblocked.example', origin.port), 'origin ')
        # The name of the node and the direct site were asked outside, the blocked site never was.
        self.assertEqual(names.asked, {'node.example', 'notblocked.example'})
        # A program that resolved the name itself connects to an address; the handshake shows the name.
        peer, *_ = self.connect('203.0.113.7', 443)
        peer.sendall(client_hello('www.blocked.example'))
        self.until(lambda: ('203.0.113.7', 443) in tunnel.seen)

    @unittest.skipIf(os.name == 'nt', 'ps is not available')
    @unittest.skipIf(sys.platform == 'darwin' and int(platform.release().partition('.')[0]) >= 27,
                     'macOS 27 does not tell the core which program opened a connection')
    def test_exceptions_by_program(self):
        program = program_file()
        tunnel, origin, names = self.add(Socks('tunnel')), self.add(Server('origin')), self.add(Names())
        for app in (os.path.basename(program), program):
            for mode, apps, answer, found in (
                    ('except', dict(direct_apps=(app,)), 'origin ', True),
                    ('blocked', dict(apps=(app,)), 'tunnel site.example', True),
                    ('except', dict(direct_apps=(app + '2',)), 'tunnel site.example', False)):
                with self.subTest(app=app, mode=mode, **apps):
                    self.start([tunnel.node()], Options(mode=mode, strategy='manual', direct_dns=(names.url,), **apps))
                    if found:       # Now and then the core does not find the program of one connection on Linux.
                        self.until(lambda: self.get('site.example', origin.port) == answer, 5)
                    else:
                        self.assertEqual({self.get('site.example', origin.port) for _ in range(5)}, {answer})

    def test_ads_are_refused_by_the_core(self):
        tunnel = self.add(Socks('tunnel'))
        names = tuple(f'+.n{number}.example' for number in range(100_000))
        self.start([tunnel.node()], Options(strategy='manual', refused_domains=('+.ads.example', *names),
                                            needed_domains=('good.ads.example',)))
        self.assertEqual([self.get(host) for host in ('site.example', 'good.ads.example')],
                         ['tunnel site.example', 'tunnel good.ads.example'])
        for host in ('ads.example', 'www.ads.example', 'n99999.example'):
            self.assertIsNone(self.get(host))
        self.assertEqual({host for host, _ in tunnel.seen}, {'site.example', 'good.ads.example'})

    def test_the_local_bypass_and_plain_http_through_a_public_node(self):
        tunnel, bypass = self.add(Socks('public')), self.add(Socks('bypass'))
        public = Node.build(tunnel.node().options, 'public', 'public')
        self.start([public], Options(allow_public=True, strategy='manual', mode='blocked', desync_port=bypass.port,
                                     domains=('blocked.example',)))
        self.assertEqual([self.get('blocked.example', port) for port in (80, 8080, 8081)], [None] * 3)
        # Any other port may carry encryption, so it stays open. The page of the protection says that.
        self.assertEqual([self.get('blocked.example', 8888), self.get('other.example')],
                         ['public blocked.example', 'bypass other.example'])
        self.assertEqual((tunnel.seen, bypass.seen), ([('blocked.example', 8888)], [('other.example', 80)]))

    def test_udp_never_leaves_directly_when_the_node_cannot_carry_it(self):
        tunnel, names, (sink, port) = self.add(Socks('tunnel')), self.add(Names()), self.sink()
        options = Options(strategy='manual', direct_dns=(names.url,))
        self.start([tunnel.node(udp=False)], options)
        self.assertIsNone(self.datagram('site.example', port))
        self.assertRaises(socket.timeout, sink.recv, 100)
        self.assertEqual(names.asked, set())

        def without_the_guard(config):
            config['rules'] = [rule for rule in config['rules'] if rule != 'MATCH,REJECT']
        self.start([tunnel.node(udp=False)], options, without_the_guard)
        self.datagram('site.example', port)
        self.assertEqual(sink.recv(100), b'hello')      # this is the leak the rule prevents
        self.start([tunnel.node(udp=True)], options)
        self.assertTrue(self.datagram('192.0.2.1', port).endswith(b'hello'))
        self.assertEqual(tunnel.packets, [b'\0\0\0' + pack_address('192.0.2.1', port) + b'hello'])

    def test_a_private_address_does_not_open_a_direct_way_for_the_whole_socket(self):
        # The core sends every datagram of one local socket the way of the first. A web page can make a browser start
        # with a private address (WebRTC), and a torrent program gets such peers from strangers.
        tunnel, (_, port) = self.add(Socks('tunnel')), self.sink()
        for mode, more in (('all', {}), ('except', {}), ('blocked', dict(apps=('/nowhere/browser',)))):
            self.start([tunnel.node(udp=True)], Options(mode=mode, strategy='manual', **more))
            for first in ('10.255.255.1', '127.0.0.1', 'nas.lan'):
                *_, relay = self.connect('0.0.0.0', 0, command=3)
                with self.subTest(mode=mode, first=first), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                    udp.settimeout(.3)
                    udp.sendto(b'\0\0\0' + pack_address(first, port) + b'near', relay)
                    time.sleep(.1)
                    answer = b''
                    for _ in range(5):              # The refused way can still be closing.
                        udp.sendto(b'\0\0\0' + pack_address('198.51.100.7', port) + b'far', relay)
                        with suppress(socket.timeout):
                            answer = udp.recv(4096)
                            break
                    self.assertTrue(answer.endswith(b'far'), 'past the tunnel')

    def test_direct_sites_open_where_encrypted_dns_is_closed(self):
        tunnel, origin, names = self.add(Socks('tunnel')), self.add(Server('origin')), self.add(Names())
        closed = f'https://127.0.0.1:{self.free_port()}/dns-query'

        def without_the_adapter(config):
            config['tun'] = {'enable': False}
        for near, answer in (((), None), ((names.url,), 'origin ')):
            self.start([tunnel.node()], Options(
                mode='blocked', domains=('blocked.example',), strategy='manual', dns=(closed,), tun=True, near_dns=near,
                bypass_addresses=('192.0.2.53',)), without_the_adapter)
            self.assertEqual(self.get('other.example', origin.port), answer)
            self.assertEqual(self.get('blocked.example'), 'tunnel blocked.example')
        self.assertEqual(names.asked, {'other.example'})

    def test_dns_answers_are_fake_and_real_lookups_use_the_tunnel(self):
        tunnel, names, port = self.add(Socks('tunnel')), self.add(Names()), self.free_port()
        self.start([tunnel.node()], Options(strategy='manual', direct_dns=(names.url,)),
                   lambda config: config['dns'].update(listen=f'127.0.0.1:{port}'))
        self.until(lambda: ask(port, 'site.example', 1).startswith('198.18.'))
        self.assertEqual(ask(port, 'site.example', 28), 0)
        with suppress(socket.timeout):
            ask(port, 'site.example', 16)               # TXT needs a real resolver
        self.until(lambda: {('1.1.1.1', 443), ('8.8.8.8', 443), ('9.9.9.9', 443)} <= set(tunnel.seen))
        self.assertEqual(names.asked, set())

    @unittest.skipUnless(shutil.which('openssl'), 'openssl makes the certificate')
    def test_real_protocols_carry_tcp_and_udp(self):
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1',
                        '-nodes', '-keyout', self.folder + '/key', '-out', self.folder + '/cert', '-subj', '/CN=s.example'],
                       check=True, capture_output=True)
        tls = {'certificate': 'cert', 'private-key': 'key'}
        user, unchecked = {'username': 'u', 'uuid': UUID}, dict(sni='s.example', skip_cert_verify=True)
        shared, web = {'cipher': 'aes-128-gcm', 'password': 'secret'}, {'network': 'ws', 'alpn': ['h2', 'http/1.1']}
        cases = {       # name: what the server listens with, what the node adds
            'ss': (dict(type='shadowsocks', **shared), {}),
            'vmess': ({'users': [user], 'ws-path': '/w'}, dict(network='ws', ws_opts={'path': '/w?ed=2048'})),
            'vless': (dict(tls, users=[dict(user, flow='xtls-rprx-vision')]), dict(
                tls=True, servername='s.example', flow='xtls-rprx-vision', client_fingerprint='chrome',
                skip_cert_verify=True)),
            'trojan': (dict(tls, users=[{'password': 'secret'}], **{'ws-path': '/w'}),
                       dict(unchecked, ws_opts={'path': '/w'}, **web)),
            'hysteria2': (dict(tls, users={'u': 'secret'}), unchecked),
            'anytls': (dict(tls, users={'u': 'secret'}), unchecked),
            'tuic': (dict(tls, users={UUID: 'secret'}), unchecked)}
        ports = {name: self.free_port() for name in cases}
        self.launch(*self.core, content=encode({
            'log-level': 'silent', 'rules': ['MATCH,DIRECT'], 'hosts': {'+.example': '127.0.0.1'}, 'listeners': [
                {'name': name, 'type': name, 'listen': '127.0.0.1', 'port': ports[name], **server}
                for name, (server, _) in cases.items()]}))
        origin, names, (sink, port) = self.add(Server('origin')), self.add(Names()), self.sink()
        sink.settimeout(None)
        threading.Thread(target=lambda: [sink.sendto(*sink.recvfrom(9)) for _ in cases], daemon=True).start()

        def one_site_per_node(config):
            config['rules'][:0] = [f'DOMAIN,{name}.example,{name}' for name in cases]
            config['dns']['nameserver'] = [names.url]       # the core looks up the target of a datagram itself
        self.start([node(name, server='127.0.0.1', port=ports[name], **more) for name, (_, more) in cases.items()],
                   Options(strategy='manual'), one_site_per_node)
        for name in cases:
            with self.subTest(name):
                self.until(lambda: self.get(name + '.example', origin.port) == 'origin ')
                self.assertTrue((self.datagram(name + '.example', port) or b'').endswith(b'hello'))


class SingBoxNearTest(unittest.TestCase):
    """The network of the phone itself. sing-box leads a whole UDP socket the way of its first packet."""

    def test_the_own_network_stays_outside_and_nothing_of_the_vpn_does(self):
        for more in ({}, dict(ipv6=True), dict(mode='except', domains=('a.example',))):
            config = profile_singbox.build([node('socks5')], Options(**more)).config
            tun, = config['inbounds']
            outside = [ipaddress.ip_network(item) for item in tun['route_exclude_address']]
            for address in ('192.168.1.20', '10.0.0.5', '172.19.0.2', '169.254.1.1', '224.0.0.251', '239.255.255.250',
                            '255.255.255.255', 'fe80::1', 'ff02::fb', 'fd12:3456::1'):
                self.assertTrue(any(ipaddress.ip_address(address) in item for item in outside), address)
            # The phone asks the address after the first one for names, and gets addresses from these ranges.
            fake, = [item for item in config['dns']['servers'] if item['type'] == 'fakeip']
            inside = [ipaddress.ip_interface(item).network for item in tun['address']] + [
                ipaddress.ip_network(fake[name]) for name in ('inet4_range', 'inet6_range') if name in fake]
            for number, network in enumerate(inside):
                for other in (*outside, *inside[number + 1:]):
                    self.assertFalse(network.version == other.version and network.overlaps(other), (network, other))
            rules = config['route']['rules']
            first = next(place for place, rule in enumerate(rules) if '192.168.0.0/16' in rule.get('ip_cidr', ()))
            self.assertEqual((rules[first].get('network'), rules[first].get('action')), ('udp', 'reject'))
            self.assertEqual(rules[first + 1], {name: value for name, value in rules[first].items()
                                                if name not in ('network', 'action')} | {'outbound': 'DIRECT'})
        closed = profile_singbox.build([node('socks5')], Options(direct_private=False)).config
        self.assertNotIn('route_exclude_address', closed['inbounds'][0])
        self.assertNotIn('192.168.0.0/16', json.dumps(closed))

    def test_direct_sites_need_no_refusal(self):
        rules = profile_singbox.build([node('socks5')], Options(mode='blocked', domains=('a.example',))).config['route']['rules']
        self.assertEqual([rule for rule in rules if rule.get('action') == 'reject' and 'ip_cidr' in rule], [])


@unittest.skipUnless(SING_BOX, 'no sing-box for the live test')
class SingBoxLiveTest(Live):
    def test_the_program_accepts_every_kind_of_profile(self):
        ech = {'enable': True}
        pool = [reality(ech_opts=ech), node('vless', tls=True, ech_opts=ech), node('vmess', network='http'),
                node('trojan', 'ss ShadowTLS', network='ws', ws_opts={'path': '/a%20b?ed=9', 'headers': {'X': 1}}),
                node('ss', plugin='shadow-tls', plugin_opts={'host': 'c.example', 'password': 'p', 'version': 3}),
                node('hysteria2', ports='500,600-700', obfs='salamander', obfs_password='o'), node('tuic'),
                node('wireguard', reserved=[1, 2, 3]), node('anytls'), node('ssh', password='p'), node('http', tls=True),
                node('socks5', udp=True), node('trojan', 'mux', smux={'enabled': True, 'padding': True}),
                node('trojan', 'bad', network='ws', ws_opts={'path': '/%zz'}), node('trojan', 'bad', smux={
                    'enabled': True, 'protocol': 'x'})]
        for number, options in enumerate((
                Options(fragment='record', ipv6=True), Options(chain=(pool[0].key, pool[5].key, pool[7].key)),
                Options(mode='blocked', domains=('b.example', '192.0.2.0/24'), apps=('org.b',), desync_port=1),
                Options(mode='except', direct_countries=('RU',), strategy='manual', block_quic=True,
                        dns=('tls://dns.example',), direct_dns=('tcp://9.9.9.9', 'system')))):
            path = Path(self.folder, f'{number}.json')
            path.write_bytes(encode(profile_singbox.build(pool, options).config))
            checked = subprocess.run([SING_BOX, 'check', '-c', path], capture_output=True, text=True, timeout=10)
            self.assertEqual((checked.returncode, checked.stderr), (0, ''))

    def test_a_private_address_does_not_open_a_direct_way_for_the_whole_socket(self):
        tunnel, names, (_, port) = self.add(Socks('tunnel')), self.add(Names()), self.sink()

        def closed(rules):
            return rules

        def open_way(rules):                    # As it was. This shows that the test sees the leak.
            return [rule for rule in rules if rule.get('network') != 'udp']
        for change, expected in ((closed, False), (open_way, True)):
            self.port, log = self.free_port(), Path(self.folder, f'{change.__name__}.log')
            config = profile_singbox.build([node('socks5', 'tunnel', 'node.example', tunnel.port, udp=True)], Options(
                strategy='manual', direct_dns=(names.url,))).config
            config['route']['rules'] = change(config['route']['rules'])
            config['inbounds'] = [dict(type='mixed', listen='127.0.0.1', listen_port=self.port)]
            config['route']['auto_detect_interface'], config['log'] = False, dict(level='info', output=str(log))
            path = Path(self.folder, f'{change.__name__}.json')
            path.write_bytes(encode(config))
            self.launch(SING_BOX, 'run', '-c', str(path), '-D', self.folder)
            self.ready()
            for first in ('10.255.255.1', '127.0.0.1', 'fe80::1', 'nas.lan', None):
                *_, relay = self.connect('0.0.0.0', 0, command=3)
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                    udp.settimeout(2)
                    for address in filter(None, (first, '198.51.100.7')):
                        udp.sendto(b'\0\0\0' + pack_address(address, port) + b'x', relay)
                        time.sleep(.1)
                    if first is None:           # An ordinary call goes through the node.
                        self.assertTrue(udp.recv(4096).endswith(b'x'))
            past = [line for line in log.read_text().splitlines() if 'outbound/direct' in line and 'packet connection' in line]
            self.assertEqual(bool(past), expected, past)

    def test_traffic_and_names(self):
        tunnel, origin, names = self.add(Socks('tunnel')), self.add(Server('origin')), self.add(Names())
        self.port, port, (sink, target) = self.free_port(), self.free_port(), self.sink()
        config = profile_singbox.build([node('socks5', 'tunnel', 'node.example', tunnel.port)], Options(
            mode='blocked', domains=('blocked.example',), strategy='manual', direct_dns=(names.url,))).config
        # Listeners take the place of the TUN, which would change the network of this computer.
        config['inbounds'] = [dict(type='mixed', listen='127.0.0.1', listen_port=self.port),
                              dict(type='direct', listen='127.0.0.1', listen_port=port, override_address='192.0.2.1',
                                   override_port=53)]
        config['route']['auto_detect_interface'] = False
        path = Path(self.folder, 'config.json')
        path.write_bytes(encode(config))
        self.launch(SING_BOX, 'run', '-c', str(path), '-D', self.folder)
        self.ready()
        self.assertEqual(self.get('www.blocked.example'), 'tunnel www.blocked.example')
        self.assertEqual([self.get('other.example', origin.port), self.get('2001:db8::1')], ['origin ', None])
        # The request names its Host by address. What DNS said about that address has to win.
        self.assertEqual(self.get(ask(port, 'a.blocked.example', 1)), 'tunnel a.blocked.example')
        peer, *_ = self.connect('203.0.113.7', 443)
        peer.sendall(client_hello('www.blocked.example'))
        self.until(lambda: ('203.0.113.7', 443) in tunnel.seen)
        self.assertEqual(ask(port, 'blocked.example', 28), 0)
        # The node cannot carry datagrams, and they must not go out directly instead.
        self.assertIsNone(self.datagram('blocked.example', target))
        self.assertRaises(socket.timeout, sink.recv, 100)
        self.assertEqual(names.asked, {'node.example', 'other.example'})


class GatewayProfileTests(unittest.TestCase):
    def test_gateway_options_validation(self):
        self.assertEqual(refusal(Options, gateway=True), ('invalid_option', 'gateway'))
        self.assertEqual(refusal(Options, fail_open=True), ('invalid_option', 'fail_open'))
        self.assertEqual(refusal(Options, tun=True, gateway=True, gateway_devices=('8.8.8.8',)),
                         ('invalid_address', None))
        self.assertEqual(refusal(Options, tun=True, gateway=True, direct_devices=('203.0.113.0/24',)),
                         ('invalid_address', None))
        self.assertEqual(refusal(Options, tun=True, gateway=True, gateway_devices=('192.168.1.5%eth0',)),
                         ('invalid_address', None))
        self.assertEqual(refusal(Options, tun=True, gateway=True, gateway_devices=('224.0.0.1',)),
                         ('invalid_address', None))
        self.assertEqual(refusal(Options, tun=True, gateway=True, gateway_dns=('not-a-dns',)),
                         ('invalid_dns', None))
        opts = Options(tun=True, gateway=True, gateway_devices=('192.168.1.50',),
                       direct_devices=('192.168.1.70',), gateway_dns=('udp://192.168.1.1:53',))
        self.assertEqual(profile.gateway_allowed_sources(opts), ('192.168.1.50/32', '192.168.1.70/32'))
        self.assertEqual(profile.gateway_allowed_sources(Options(tun=True, gateway=True)), profile.PRIVATE_UNICAST)

    def test_gateway_dns_rules_direct_devices_and_sealed(self):
        from proxy_workbench.vpn import sensitive
        direct_list = sensitive.past_strangers()
        opts = Options(tun=True, gateway=True, platform='linux', mode='except',
                       direct_domains=direct_list, gateway_devices=('192.168.1.50',),
                       direct_devices=('192.168.1.70',), near_dns=('192.168.1.1',))
        config = make([node('trojan', 'a')], opts)
        self.assertEqual(config['dns']['listen'], '0.0.0.0:53')
        self.assertEqual(config['dns']['enhanced-mode'], 'redir-host')
        self.assertNotIn('fake-ip-range', config['dns'])
        self.assertTrue(all(item.endswith('#Open') for item in config['dns']['nameserver']))
        policy = config['dns']['nameserver-policy']
        self.assertIn('+.sberbank.ru', policy)
        self.assertIn('+.gosuslugi.ru', policy)
        raw = profile.encode(config)

        def check_keys(obj):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    self.assertLessEqual(len(key), 1024, f'YAML key too long ({len(key)}): {key[:80]}')
                    check_keys(value)
            elif isinstance(obj, list):
                for item in obj:
                    check_keys(item)

        check_keys(json.loads(raw))
        try:
            import yaml
        except ImportError:
            pass
        else:
            parsed = yaml.safe_load(raw)
            self.assertIn('+.sberbank.ru', parsed['dns']['nameserver-policy'])

        # Allowed console goes through Open, unauthorized device and public IP rejected.
        self.assertEqual(send(config, 'site.example', source='192.168.1.50'), 'Open')
        self.assertEqual(send(config, 'site.example', source='192.168.1.99'), 'REJECT')
        self.assertEqual(send(config, 'site.example', source='203.0.113.5'), 'REJECT')
        # Container loopback is unreachable from LAN devices.
        self.assertEqual(send(config, '127.0.0.1', source='192.168.1.50'), 'REJECT')
        self.assertEqual(send(config, 'printer.local', source='192.168.1.50'), 'REJECT')
        # Direct device routes DIRECT.
        self.assertEqual(send(config, 'site.example', source='192.168.1.70'), 'DIRECT')
        # Banks and state services route DIRECT in except mode.
        self.assertEqual(send(config, 'sberbank.ru', source='192.168.1.50'), 'DIRECT')
        self.assertEqual(send(config, 'gosuslugi.ru', source='192.168.1.50'), 'DIRECT')
        # So do payments and the accounts of sellers, but not the shop beside them.
        for name in ('www.paypal.com', 'www.ebay.com', 'sellercentral.amazon.com'):
            self.assertEqual(send(config, name, source='192.168.1.50'), 'DIRECT', name)
        self.assertEqual(send(config, 'www.amazon.com', source='192.168.1.50'), 'Open')

        # mode='all' (e.g. hide_address) keeps banks/state services inside Open.
        hidden = make([node('trojan', 'a')], Options(tun=True, gateway=True, platform='linux', mode='all',
                                                     gateway_devices=('192.168.1.50',)))
        self.assertEqual(send(hidden, 'sberbank.ru', source='192.168.1.50'), 'Open')

        # sealed default strips DIRECT; allow_direct=True keeps DIRECT on Open.
        closed = profile.sealed(make([node('trojan', 'a')], opts))
        open_group = by_name(closed)[profile.OPEN]['proxies']
        self.assertNotIn('DIRECT', open_group)
        self.assertIn('REJECT', open_group)
        opened = profile.sealed(make([node('trojan', 'a')], opts), allow_direct=True)
        open_group2 = by_name(opened)[profile.OPEN]['proxies']
        self.assertIn('DIRECT', open_group2)
        self.assertIn('REJECT', open_group2)

    def test_who_may_go_directly_while_no_server_works(self):
        opts = Options(tun=True, gateway=True, platform='linux', gateway_devices=('192.168.1.50', '192.168.1.96/28'),
                       direct_devices=('192.168.1.70',), direct_when_down=('192.168.1.80', '192.168.1.100', '192.168.1.50'))
        # In both lists: closed. And who is named anywhere may use the gateway.
        self.assertEqual(profile.spared(opts), ('192.168.1.80/32',))
        self.assertEqual(profile.past_a_closed_gateway(opts), ('192.168.1.70/32', '192.168.1.80/32'))
        self.assertIn('192.168.1.80/32', profile.gateway_allowed_sources(opts))
        self.assertEqual(profile.without(('10.0.0.0/30',), ('10.0.0.1/32',)), ('10.0.0.0/32', '10.0.0.2/31'))
        config = make([node('trojan', 'a')], opts)
        for source, way in (('192.168.1.80', 'Spare'), ('192.168.1.100', 'Open'), ('192.168.1.50', 'Open'),
                            ('192.168.1.70', 'DIRECT'), ('192.168.1.99', 'Open'), ('192.168.1.10', 'REJECT'),
                            ('198.18.0.1', 'Spare')):
            self.assertEqual(send(config, 'site.example', source=source), way, source)
        self.assertEqual(by_name(config)['Spare']['proxies'], ['Open', 'DIRECT'])
        self.assertTrue(all(item.endswith('#Spare') for item in config['dns']['nameserver']))
        self.assertNotIn('DIRECT', by_name(profile.sealed(config))[profile.OPEN]['proxies'])
        self.assertNotIn('Spare-Plain', by_name(config))
        # What a stranger could read stays closed as long as he carries it, and opens with the direct way.
        strange = make([node('trojan', 'a', source='public')], Options(
            tun=True, gateway=True, platform='linux', allow_public=True, direct_when_down=('192.168.1.80',)))
        self.assertEqual(by_name(strange)['Spare-Plain']['proxies'], ['REJECT', 'DIRECT'])
        self.assertEqual(send(strange, 'site.example', port=80, source='192.168.1.80'), 'Spare-Plain')
        self.assertEqual(send(strange, 'site.example', port=80, source='192.168.1.50'), 'REJECT')
        # Nothing of it without the list, when everybody goes directly, or when everybody in it is in the other list too.
        for more in (dict(), dict(direct_when_down=('192.168.1.80',), fail_open=True),
                     dict(direct_when_down=('192.168.1.80',), gateway_devices=('192.168.1.0/24',))):
            config = make([node('trojan', 'a')], Options(tun=True, gateway=True, platform='linux', **more))
            self.assertNotIn('Spare', by_name(config))
            self.assertTrue(all(item.endswith('#Open') for item in config['dns']['nameserver']))
        self.assertEqual(refusal(Options, tun=True, direct_when_down=('192.168.1.80',)), ('invalid_option', 'gateway'))
        self.assertEqual(refusal(Options, tun=True, gateway=True, direct_when_down=('8.8.8.8',)), ('invalid_address', None))

    def test_kids_and_ads_count_for_every_device_of_theirs(self):
        base = dict(tun=True, gateway=True, platform='linux', direct_devices=('192.168.1.60', '192.168.1.70'),
                    kid_devices=('192.168.1.60', '192.168.1.61'))
        config = make([node('trojan', 'a')], Options(**base, kid_domains=('+.adult.example',), refused_domains=('ads.example',)))
        for source, site, way in (
                ('192.168.1.60', 'www.adult.example', 'REJECT'), ('192.168.1.61', 'adult.example', 'REJECT'),
                ('192.168.1.60', 'site.example', 'DIRECT'), ('192.168.1.61', 'site.example', 'Open'),
                ('192.168.1.50', 'adult.example', 'Open'), ('192.168.1.70', 'adult.example', 'DIRECT'),
                ('192.168.1.50', 'ads.example', 'REJECT'), ('192.168.1.70', 'ads.example', 'REJECT')):
            self.assertEqual(send(config, site, source=source), way, (source, site))
        self.assertTrue(config['sniffer']['enable'] and config['sniffer']['force-dns-mapping'])
        closed = make([node('trojan', 'a')], Options(**base))
        for source, way in (('192.168.1.60', 'REJECT'), ('192.168.1.61', 'REJECT'), ('192.168.1.50', 'Open')):
            self.assertEqual(send(closed, 'site.example', source=source), way)
        self.assertEqual(refusal(Options, tun=True, kid_devices=('192.168.1.60',)), ('invalid_option', 'gateway'))
        self.assertEqual(config['hosts'][profile.INSIDE_NAME], profile.INSIDE)
        self.assertNotIn(profile.INSIDE_NAME, make([node('trojan', 'a')])['hosts'])

    def test_is_local_handles_trailing_dot_and_case(self):
        for address in ('127.0.0.1', '127.10.20.30', '0.0.0.0', '::1', '::', '::ffff:127.0.0.1',
                        'localhost', 'localhost.', 'sub.localhost', 'sub.localhost.', 'LOCALHOST.'):
            with self.subTest(address=address):
                self.assertTrue(profile.is_local(address))
        for address in ('localhost.example.org', 'notlocalhost.', '192.168.1.1', 'vpn.example.org.'):
            with self.subTest(address=address):
                self.assertFalse(profile.is_local(address))


if __name__ == '__main__':
    unittest.main()
