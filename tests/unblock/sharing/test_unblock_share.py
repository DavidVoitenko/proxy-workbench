import base64
import contextlib
import dataclasses
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import plistlib
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, unquote, urlsplit
import zipfile
import zlib

from proxy_workbench.unblock.sharing import ios_profile, share, share_page
from proxy_workbench.unblock.nodes import links, profile
from proxy_workbench.unblock.sharing.share_words import WORDS
from proxy_workbench.unblock.nodes.model import FIELDS, Node, UnblockError


UUID = '11111111-2222-4333-8444-555555555555'
KEY = base64.b64encode(bytes(range(32))).decode()
REALITY = {'public-key': base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('='), 'short-id': 'ab12'}
TOOL_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


def node(kind, name='', source='personal', server='a.example', port=443, **options):
    given = {key.replace('_', '-'): value for key, value in options.items()}
    return Node.build({'type': kind, 'server': server, 'port': port, **given}, name, source)


def vless(name='Дом 🇩🇪', **options):
    return node('vless', name, uuid=UUID, tls=True, **{'servername': 'www.example.com', **options})


def reality(name='Дом 🇩🇪', **options):
    return vless(name, flow='xtls-rprx-vision', client_fingerprint='chrome', reality_opts=dict(REALITY), **options)


def tunnel(name='wg', awg=True, **options):
    masking = {'jc': 4, 'jmin': 40, 'jmax': 70, 's1': 10, 's2': 20, 'h1': '1', 'h2': '2', 'h3': '3', 'h4': '4',
               'i1': '<b 0xf6>'}
    extra = {'amnezia_wg_option': masking} if awg else {}
    return node('wireguard', name, **{'port': 51820, 'ip': '10.8.0.2', 'ipv6': 'fd00::2', 'private_key': KEY,
                                      'public_key': KEY, **extra, **options})


def vmess(name='', **options):
    return node('vmess', name, **{'uuid': UUID, 'alterId': 0, 'cipher': 'auto', 'tls': True, **options})


def vmess_body(link):
    return json.loads(base64.b64decode(link.removeprefix('vmess://')))


def hysteria(name='Hy 1', **options):
    return node('hysteria', name, **{'auth_str': 'p@ss', 'up': '50', 'down': '100', 'udp': True, **options})


def mieru(name='M', **options):
    return node('mieru', name, username='u', password='p/w', transport='UDP', **options)


def node_of_a_proxy():
    return node('http', 'Proxy', username='u', password='p')


def codes(export):
    return [item.code for item in export.skipped]


class ClientTests(unittest.TestCase):
    def test_every_scheme_survives_the_decoding_its_client_does(self):
        url = 'https://192.168.1.5:8443/s/a%2Fb+c?x=1&y=2'
        for identifier, start, times in (('karing', 'karing://install-config?', 2),
                                         ('clash-mi', 'clashmi://install-config?', 2),
                                         ('v2rayng', 'v2rayng://install-config?', 2),
                                         ('sing-box', 'sing-box://import-remote-profile?', 1),
                                         ('flclash', 'flclash://install-config?', 1),
                                         ('clash-meta', 'clashmeta://install-config?', 1),
                                         ('nekobox', 'sn://subscription?', 1)):
            with self.subTest(identifier):
                link = share.deeplink(identifier, url, 'Мой VPN & co')
                self.assertTrue(link.startswith(start), link)
                parts = urlsplit(link)
                value = parse_qs(parts.query)['url'][0]
                self.assertEqual(url, unquote(value) if times == 2 else value)
                if identifier in ('v2rayng', 'sing-box'):
                    self.assertEqual('Мой VPN & co', unquote(parts.fragment))
                elif identifier != 'flclash':
                    self.assertEqual(['Мой VPN & co'], parse_qs(parts.query)['name'])
        # These read everything after the prefix as the address itself.
        self.assertEqual('happ://add/' + url, share.deeplink('happ', url))
        self.assertEqual('v2raytun://import/' + url, share.deeplink('v2raytun', url))
        self.assertEqual('hiddify://import/' + url + '#Workbench', share.deeplink('hiddify', url))

    def test_a_client_without_a_documented_scheme_gets_none(self):
        for identifier in ('amneziawg', 'amneziavpn', 'wireguard'):
            self.assertIsNone(share.deeplink(identifier, 'https://a.example/s'))
            self.assertNotIn('install-config', str(share.client(identifier).direct))
        # Known only from other people's pages, and said so.
        for identifier, start in (('streisand', 'streisand://import/'), ('shadowrocket', 'shadowrocket://add/')):
            self.assertEqual(start + 'https://a.example/s', share.deeplink(identifier, 'https://a.example/s'))
            self.assertTrue(share.client(identifier).hearsay.startswith('https://'))
        self.assertIsNone(share.export([reality()], 'streisand').deeplink)

    def test_an_address_that_would_break_the_link_is_refused(self):
        for url in ('ftp://a.example/', 'https:///x', 'https://a.example/#x', 'https://a.example/ b', 'x', None,
                    'https://a.example/' + 'a' * 9000, 'https://a.example/"'):
            with self.subTest(url=str(url)[:30]), self.assertRaisesRegex(UnblockError, 'invalid_url'):
                share.deeplink('happ', url)

    def test_the_list_has_one_row_per_system(self):
        rows = share.clients('ios')
        self.assertEqual({'ios'}, {row['platform'] for row in rows})
        self.assertIn(('happ', 'https://apps.apple.com/app/id6504287215'),
                      [(row['id'], row['install_url']) for row in rows])
        self.assertNotIn('v2rayng', [row['id'] for row in rows])
        self.assertEqual({'ios', 'android', 'desktop', 'router'}, {row['platform'] for row in share.clients()})
        json.dumps(rows)
        for row in share.clients():
            self.assertTrue(row['install_url'].startswith('https://') and row['source'].startswith('https://'))
        for wrong in ('nope', None, ['happ']):
            with self.assertRaisesRegex(UnblockError, 'unknown_client'):
                share.client(wrong)


class ExportTests(unittest.TestCase):
    def test_a_link_client_gets_links_that_parse_back(self):
        nodes = [reality(), node('trojan', 'T', password='p@ss/w:rd', sni='c.example'),
                 node('ss', 'S', cipher='aes-256-gcm', password='se/cret')]
        export = share.export(nodes, 'happ')
        self.assertEqual((3, ()), (export.count, export.skipped))
        for original, link in zip(nodes, export.links):
            found = links.parse_link(link)
            self.assertEqual((original.name, original.server, original.port), (found.name, found.server, found.port))
            for field in ('uuid', 'password', 'flow', 'reality-opts', 'cipher'):
                self.assertEqual(original.options.get(field), found.options.get(field))
            self.assertIs(True, found.options['udp'])       # Mihomo's own default would switch UDP off
        self.assertEqual(('links.txt', '\n'.join(export.links) + '\n'),
                         (export.file.name, export.file.content.decode()))
        self.assertEqual('\n'.join(export.links), base64.b64decode(export.subscription().content).decode())

    def test_client_side_tuning_does_not_block_the_export(self):
        plain, tuned = reality(), reality(tfo=True, mptcp=True, ip_version='ipv4', smux={'enabled': True})
        self.assertEqual(share.export([plain], 'happ').links, share.export([tuned], 'happ').links)

    def test_reasons_a_client_cannot_use_a_node(self):
        for identifier, item, code in (
                ('happ', tunnel(), 'unsupported_protocol'),
                ('happ', vless(network='h2', h2_opts={'path': '/'}), 'unsupported_transport'),
                ('happ', vless(skip_cert_verify=True), 'insecure_tls_removed'),
                ('happ', node('ss', cipher='aes-256-cfb', password='x'), 'unsupported_cipher'),
                ('happ', node('ss', cipher='aes-256-gcm', password='x', plugin='obfs',
                              plugin_opts={'mode': 'http', 'host': 'b.example'}), 'unsupported_plugin'),
                ('happ', node('socks5', tls=True), 'unsupported_tls'),
                ('happ', vless(server='127.0.0.1'), 'local_only'),
                ('happ', vless(source='public'), 'public_nodes_need_consent'),
                ('streisand', tunnel(), 'no_import_form'),
                ('nekobox', vless(network='xhttp', xhttp_opts={'path': '/x'}), 'unsupported_transport'),
                ('nekobox', vless(encryption='mlkem768x25519plus.native.0rtt.x'), 'unsupported_encryption'),
                ('nekobox', vless(fingerprint='ab' * 32), 'unsupported_pin'),
                ('nekobox', vless(ech_opts={'enable': True}), 'unsupported_ech'),
                ('nekobox', node('tuic', token='t'), 'unsupported_version'),
                ('amneziavpn', vless(network='ws', ws_opts={'v2ray-http-upgrade': True}), 'unsupported_transport'),
                ('amneziawg', tunnel(reserved=[1, 2, 3]), 'unsupported_reserved'),
                ('v2rayng', tunnel(), 'unsupported_amnezia'),
                # The v2rayN form has no place for the REALITY keys, and each reader drops something of its own.
                *((name, vmess(servername='x.example', reality_opts=dict(REALITY), client_fingerprint='chrome'),
                   'unsupported_security') for name in ('happ', 'streisand', 'v2raytun', 'shadowrocket', 'nekobox',
                                                        'v2rayng', 'amneziavpn')),
                ('nekobox', vmess(skip_cert_verify=True), 'unsupported_security'),
                # Its own readers drop the seed of mKCP or connect over plain TCP instead.
                *((name, vmess(tls=False, network='mkcp', mkcp_opts={'seed': 's'}), 'unsupported_transport')
                  for name in ('nekobox', 'hiddify', 'amneziavpn')),
                *((name, vless(name_cert_verify='real.example'), 'unsupported_tls')
                  for name in ('nekobox', 'hiddify', 'shadowrocket', 'amneziavpn')),
                *((name, node('hysteria2', password='p', realm_opts={
                    'enable': True, 'server-url': 'https://meet.example', 'realm-id': 'r'}), 'unsupported_transport')
                  for name in ('happ', 'v2rayng', 'nekobox', 'hiddify')),
                ('nekobox', node('hysteria2', password='p', obfs='gecko', obfs_password='q'), 'unsupported_obfs'),
                *((name, hysteria(protocol='wechat-video'), 'unsupported_transport')
                  for name in ('nekobox', 'hiddify')),
                *((name, item, 'unsupported_protocol') for name in ('happ', 'v2rayng', 'streisand', 'v2raytun')
                  for item in (hysteria(), mieru(), node('ssr'), node('snell'))),
                *((name, item, 'unsupported_protocol') for name in ('karing', 'sing-box')
                  for item in (mieru(), node('ssr'), node('snell'))),
                ('hiddify', node('ssr'), 'unsupported_protocol'), ('hiddify', node('snell'), 'no_import_form'),
                *(('shadowrocket', item, 'no_import_form') for item in (hysteria(), mieru(), node('snell'))),
                ('amneziavpn', vmess(servername='x.example'), 'unsupported_security'),
                ('amneziavpn', vless(flow='xtls-rprx-vision'), 'unsupported_flow'),
                ('amneziavpn', vless(network='http', http_opts={'path': ['/']}), 'unsupported_transport'),
                ('hiddify', node('ssh', username='u', private_key='KEY'), 'no_import_form')):
            with self.subTest(client=identifier, kind=item.kind, code=code):
                with self.assertRaises(UnblockError) as caught:
                    share.export([item], identifier)
                self.assertEqual(('nothing_supported', code), (caught.exception.code, caught.exception.detail))
                good = reality('good') if identifier != 'amneziawg' else tunnel('good')
                export = share.export([item, good], identifier)
                self.assertEqual((1, [(item.key[:16], code)]), (export.count, [tuple(s) for s in export.skipped]))

    def test_the_newer_protocols_travel_in_the_words_of_each_reader(self):
        # NekoBox: HysteriaFmt.kt. Hiddify 5.9.15: ray2sing/hysteria.go and url_schema.go. Both take whole megabits.
        item = hysteria(ports='20000-30000,443', down='4 MBps', obfs='x', sni='s.example', alpn=['hy'])
        for identifier, port, query in (('nekobox', '443', {'mport': ['20000-30000,443']}),
                                        ('hiddify', '20000-30000,443', {})):
            link, = share.export([item], identifier).links
            head, _, tail = link.partition('?')
            self.assertEqual(f'hysteria://a.example:{port}', head)
            found = parse_qs(tail.partition('#')[0])
            self.assertEqual({'auth': ['p@ss'], 'upmbps': ['50'], 'downmbps': ['32'], 'obfs': ['xplus'],
                              'obfsParam': ['x'], 'peer': ['s.example'], 'alpn': ['hy'], **query}, found)
        link, = share.export([mieru(port_range='2000-3000')], 'hiddify').links
        self.assertTrue(link.startswith('mierus://u:p%2Fw@a.example?'), link)
        found = parse_qs(urlsplit(link).query)
        self.assertEqual((['2000-3000'], ['UDP'], None), (found['port'], found['protocol'], found.get('udp')))
        ssr = node('ssr', 'R', cipher='aes-256-cfb', password='p', obfs='plain', protocol='origin')
        link, = share.export([ssr], 'shadowrocket').links
        self.assertEqual(('ssr', 'aes-256-cfb', 'p'), (links.parse_link(link).kind, *(
            links.parse_link(link).options[key] for key in ('cipher', 'password'))))
        # Xray and the clients around it read the name from `vcn`.
        for item in (vless(name_cert_verify='real.example'), node('hysteria2', password='p',
                                                                  name_cert_verify='real.example')):
            link, = share.export([item], 'v2rayng').links
            self.assertEqual(['real.example'], parse_qs(urlsplit(link).query)['vcn'])
        self.assertEqual('real.example', vmess_body(
            share.export([vmess(name_cert_verify='real.example')], 'v2rayng').links[0])['vcn'])
        self.assertEqual(('kcp', 'srtp', 's'), tuple(vmess_body(share.export([vmess(
            tls=False, network='mkcp', mkcp_opts={'seed': 's', 'header': 'srtp'})], 'v2rayng').links[0])[key]
            for key in ('net', 'type', 'path')))

    def test_a_pinned_certificate_replaces_the_switched_off_check(self):
        link, = share.export([vless(skip_cert_verify=True, fingerprint='ab' * 32)], 'happ').links
        query = parse_qs(urlsplit(link).query)
        self.assertEqual(['ab' * 32], query['pcs'])
        self.assertNotIn('allowInsecure', query)

    def test_port_ranges_go_where_the_client_looks_for_them(self):
        item = node('hysteria2', 'H', password='a:b', ports='20000-30000,443', obfs='salamander',
                    obfs_password='q', sni='e.example')
        spread, = share.export([item], 'happ').links
        self.assertTrue(spread.startswith('hysteria2://a%3Ab@a.example:20000-30000,443?'), spread)
        self.assertNotIn('mport', spread)
        self.assertEqual('20000-30000,443', links.parse_link(spread).options['ports'])
        single, = share.export([item], 'v2rayng').links
        self.assertTrue(single.startswith('hysteria2://a%3Ab@a.example:443?'), single)
        self.assertEqual(['20000-30000,443'], parse_qs(urlsplit(single).query)['mport'])

    def test_vmess_keeps_what_its_client_can_read(self):
        item = vmess(servername='x.example', reality_opts=dict(REALITY), client_fingerprint='chrome')
        body = vmess_body(share.export([item], 'hiddify').links[0])
        self.assertEqual(('reality', REALITY['public-key'], 'ab12'), (body['tls'], body['pbk'], body['sid']))
        # Hiddify knows only v2rayN's name of the switched off check.
        body = vmess_body(share.export([vmess(skip_cert_verify=True)], 'hiddify').links[0])
        self.assertEqual(('1', 'tls'), (body['insecure'], body['tls']))
        self.assertNotIn('insecure', vmess_body(share.export([vmess()], 'hiddify').links[0]))
        # AmneziaVPN takes the name from the Host header, or uses the address.
        for good in (vmess(servername='a.example'), vmess(),
                     vmess(servername='x.example', network='ws', ws_opts={'headers': {'Host': 'x.example'}})):
            self.assertEqual(1, share.export([good], 'amneziavpn').count)

    def test_shadowsocks_accounts_in_the_form_of_each_client(self):
        item = node('ss', 'S', port=8388, cipher='aes-256-gcm', password='p.x,@:/')
        link, = share.export([item], 'hiddify').links       # base64 with a dot inside stays unread there
        self.assertTrue(link.startswith('ss://aes-256-gcm:p.x%2C%40%3A%2F@a.example:8388'), link)
        self.assertEqual('p.x,@:/', links.parse_link(link).options['password'])
        modern = node('ss', 'S', port=8388, cipher='2022-blake3-aes-128-gcm', password='MTIzNDU2Nzg5MDEyMzQ1Ng==')
        link, = share.export([modern], 'amneziavpn').links  # it decodes every account, also the 2022 ones
        user, rest = link.removeprefix('ss://').split('@')
        self.assertEqual('2022-blake3-aes-128-gcm:MTIzNDU2Nzg5MDEyMzQ1Ng==',
                         base64.urlsafe_b64decode(user + '=' * (-len(user) % 4)).decode())
        self.assertTrue(rest.startswith('a.example:8388'))
        link, = share.export([modern], 'happ').links
        self.assertTrue(link.startswith('ss://2022-blake3-aes-128-gcm:'), link)

    def test_socks_uses_the_form_of_each_client(self):
        item = node('socks5', 'Мой', port=1080, username='u', password='p?/ы')
        link, = share.export([item], 'v2rayng').links
        head, name = link.split('#')
        user, address = head.removeprefix('socks://').split('@')
        self.assertEqual(('u:p?/ы', 'a.example:1080', 'Мой'),
                         (base64.urlsafe_b64decode(user + '=' * (-len(user) % 4)).decode(), address, unquote(name)))
        self.assertTrue(share.export([item], 'nekobox').links[0].startswith('socks5://u:'))
        self.assertEqual(('socks://[2001:db8::1]:1080#x',),
                         share.export([node('socks5', 'x', server='2001:db8::1', port=1080)], 'happ').links)

    def test_a_single_node_travels_in_one_tap(self):
        link = share.export([reality()], 'hiddify').links[0]
        # Hiddify 6.5.0 takes such a link for a subscription and fails, as packaging/client_apps has seen on a phone.
        self.assertIsNone(share.export([reality()], 'hiddify').deeplink)
        self.assertEqual('v2raytun://import/' + link, share.export([reality()], 'v2raytun').deeplink)
        # v2rayNG takes a whole list and decodes it twice.
        pair = share.export([reality(), vless('b')], 'v2rayng')
        value = parse_qs(urlsplit(pair.deeplink).query)['url'][0]
        self.assertEqual('\n'.join(pair.links), unquote(value))
        self.assertIsNone(share.export([reality(), vless('b')], 'hiddify').deeplink)
        self.assertIsNone(share.export([reality(), vless('b')], 'hiddify').qr)
        self.assertEqual('happ://add/' + share.export([reality()], 'happ').links[0],
                         share.export([reality()], 'happ').deeplink)

    def test_karing_takes_links_beside_its_profile(self):
        pair = share.export([reality(), vless('b')], 'karing', title='Моё 22.12')
        query = parse_qs(urlsplit(pair.deeplink).query)
        self.assertEqual((list(pair.links), ['Моё 22.12']), (unquote(query['url'][0]).split('\n'), query['name']))
        self.assertEqual('profile.json', pair.file.name)
        self.assertEqual('profile.json', pair.subscription().name)
        self.assertTrue(share.export([reality()], 'karing').qr.startswith('vless://'))
        # A link would lose something here, so the whole profile goes as a file.
        for node in (tunnel(awg=False), node_of_a_proxy()):
            export = share.export([reality(), node], 'karing')
            self.assertEqual((2, (), None, None), (export.count, export.links, export.deeplink, export.qr))

    def test_wireguard_takes_only_plain_tunnels(self):
        self.assertIn('[Interface]', share.export([tunnel(awg=False)], 'wireguard').qr)
        with self.assertRaisesRegex(UnblockError, 'nothing_supported') as caught:
            share.export([tunnel()], 'wireguard')
        self.assertEqual('unsupported_amnezia', caught.exception.detail)

    def test_ipv6_brackets_do_not_go_into_a_raw_deep_link(self):
        for identifier, one_tap in (('hiddify', False), ('v2raytun', False), ('v2rayng', True)):
            export = share.export([reality(server='2001:db8::1')], identifier)
            self.assertIs(one_tap, export.deeplink is not None)
            self.assertIn('@[2001:db8::1]:443', export.qr)

    def test_links_of_one_comparison_are_made_once(self):
        pool = [reality(), vless('b', network='ws', ws_opts={'path': '/x'})]
        with mock.patch.object(links, 'to_link', side_effect=links.to_link) as made:
            rows = ios_profile.recommend(pool)
        self.assertEqual(2, made.call_count)
        self.assertEqual({2}, {row['count'] for row in rows if row['id'] != 'amneziawg'})

    def test_copies_are_sent_once_and_an_empty_set_is_refused(self):
        self.assertEqual(1, share.export([reality(), reality('other')], 'happ').count)
        for nodes in ([], ()):
            with self.assertRaisesRegex(UnblockError, 'no_nodes'):
                share.export(nodes, 'happ')

    def test_public_nodes_need_consent(self):
        item = vless(source='public')
        self.assertEqual(1, share.export([item], 'happ', allow_public=True).count)
        self.assertEqual(1, share.export([item], 'clash-mi', allow_public=True).count)

    def test_keys_stay_out_of_repr_and_errors(self):
        for identifier in ('happ', 'clash-mi', 'amneziavpn'):
            export = share.export([reality()], identifier)
            for text in (repr(export), str(export), repr(export.file)):
                self.assertNotIn(UUID, text)
                self.assertNotIn('vless://', text)
        with self.assertRaises(UnblockError) as caught:
            share.export([vless(network='h2')], 'happ')
        self.assertNotIn(UUID, repr(caught.exception) + str(caught.exception.detail))

    def test_the_answer_for_the_interface(self):
        answer = share.export([reality(), tunnel()], 'happ').as_dict()
        json.dumps(answer)
        self.assertEqual({'client', 'format', 'count', 'links', 'deeplink', 'qr_svg', 'file', 'skipped'},
                         set(answer))
        self.assertEqual([{'id': tunnel().key[:16], 'code': 'unsupported_protocol'}], answer['skipped'])
        self.assertTrue(answer['qr_svg'].startswith('<svg '))
        packed = share.export([tunnel('a'), tunnel('b', port=2)], 'amneziawg').as_dict()
        self.assertEqual(('base64', None, None),
                         (packed['file']['encoding'], packed['links'], packed['qr_svg']))
        self.assertTrue(base64.b64decode(packed['file']['content']).startswith(b'PK'))


class ProfileFileTests(unittest.TestCase):
    def test_a_clash_profile_leaves_the_vpn_to_the_application(self):
        export = share.export([reality(), tunnel()], 'clash-mi')
        config = json.loads(export.file.content)
        self.assertEqual(('profile.yaml', 2, None), (export.file.name, export.count, export.qr))
        self.assertEqual([UUID, KEY], [config['proxies'][0]['uuid'], config['proxies'][1]['private-key']])
        self.assertNotIn('tun', config)
        self.assertNotIn('external-controller', config)
        self.assertIn('MATCH,Open', config['rules'])
        self.assertEqual(export.file, export.subscription())

    def test_every_type_of_the_core_reaches_a_clash_client(self):
        new = [hysteria(), mieru(), node('ssr', cipher='aes-256-cfb', password='p', obfs='plain', protocol='origin'),
               node('snell', psk='a long secret', version=4)]
        for identifier in ('clash-mi', 'flclash', 'clash-meta'):
            export = share.export(new, identifier)
            self.assertEqual((4, ()), (export.count, export.skipped))
            self.assertEqual([item.kind for item in new],
                             [proxy['type'] for proxy in json.loads(export.file.content)['proxies']])
            self.assertEqual(FIELDS.keys(), share.client(identifier).kinds)
        export = share.export(new, 'sing-box')
        self.assertEqual((1, ['unsupported_protocol'] * 3), (export.count, codes(export)))
        found = next(item for item in json.loads(export.file.content)['outbounds'] if item['type'] == 'hysteria')
        self.assertEqual((50, 100, 'p@ss'), (found['up_mbps'], found['down_mbps'], found['auth_str']))

    def test_settings_of_this_computer_do_not_travel(self):
        options = profile.Options(tun=True, lan=True, desync_port=1090, fragment='tcp', local_apps=('helper',),
                                  mode='except', direct_domains=('bank.example',))
        config = json.loads(share.export([reality()], 'flclash', options=options).file.content)
        self.assertEqual(['vless'], [proxy['type'] for proxy in config['proxies']])
        self.assertNotIn('helper', json.dumps(config))
        self.assertIs(False, config['allow-lan'])
        self.assertIn('+.bank.example', json.dumps(config))
        with self.assertRaisesRegex(UnblockError, 'invalid_option'):
            share.export([reality()], 'flclash', options={'mode': 'all'})

    def test_programs_of_this_computer_do_not_travel(self):
        options = profile.Options(mode='except', apps=('org.telegram.messenger', 'chrome.exe'),
                                  direct_apps=('/Users/anna/Bank', 'Safari.app'), bypass_addresses=('203.0.113.7',))
        for identifier in ('flclash', 'karing'):
            text = share.export([reality()], identifier, options=options).file.content.decode()
            self.assertIn('org.telegram.messenger', text)
            for foreign in ('chrome.exe', 'anna', 'Safari', '203.0.113.7'):
                self.assertNotIn(foreign, text)
            # Without a site or a package nothing would use the VPN, and nobody would notice.
            with self.assertRaisesRegex(UnblockError, 'domains_required'):
                share.export([reality()], identifier, options=profile.Options(mode='blocked', apps=('chrome.exe',)))

    def test_a_sing_box_profile(self):
        export = share.export([reality('one'), tunnel('two')], 'karing')
        config = json.loads(export.file.content)
        found = next(item for item in config['outbounds'] if item['type'] == 'vless')
        self.assertEqual((UUID, True), (found['uuid'], found['tls']['reality']['enabled']))
        self.assertEqual([(tunnel('two').key[:16], 'unsupported_amnezia')], [tuple(s) for s in export.skipped])
        with self.assertRaisesRegex(UnblockError, 'nothing_supported') as caught:
            share.export([tunnel()], 'sing-box')
        self.assertTrue(caught.exception.detail)

    @unittest.skipUnless(TOOL_DATA, 'needs a verified core')
    def test_the_core_accepts_the_clash_profile(self):
        from proxy_workbench.vpn import distribution as vpn_distribution

        core = vpn_distribution.resolve_pinned(Path(TOOL_DATA))[0]
        nodes = [reality(), tunnel(), vless('ws', network='ws', ws_opts={'path': '/ws'}),
                 node('hysteria2', password='p', ports='20000-30000'), node('anytls', password='p'),
                 node('tuic', uuid=UUID, password='p'), node('ss', cipher='aes-256-gcm', password='x'),
                 hysteria(), mieru(), node('snell', psk='a long secret', version=4),
                 node('ssr', cipher='aes-256-cfb', password='p', obfs='plain', protocol='origin')]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'profile.yaml'
            path.write_bytes(share.export(nodes, 'clash-meta').file.content)
            done = subprocess.run([str(core), '-t', '-d', folder, '-f', str(path)], capture_output=True, text=True,
                                  timeout=15)
            self.assertEqual(0, done.returncode, done.stdout[-600:])


class WireguardTests(unittest.TestCase):
    TEXT = (f'[Interface]\nPrivateKey = {KEY}\nAddress = 10.8.0.2/32, fd00::2/128\nDNS = 1.1.1.1, 8.8.8.8\n'
            'Jc = 4\nJmin = 40\nJmax = 70\nS1 = 10\nS2 = 20\nH1 = 1\nH2 = 2\nH3 = 3\nH4 = 4\nI1 = <b 0xf6>\n'
            f'\n[Peer]\nPublicKey = {KEY}\nAllowedIPs = 0.0.0.0/0, ::/0\nEndpoint = a.example:51820\n'
            'PersistentKeepalive = 25\n')

    def test_the_file_is_exact(self):
        export = share.export([tunnel('Мой office 1')], 'amneziawg')
        self.assertEqual(self.TEXT, export.file.content.decode())
        self.assertEqual(('office-1-1.conf', self.TEXT), (export.file.name, export.qr))
        text = share.wireguard_conf(tunnel(awg=False, server='2001:db8::1', mtu=1280, pre_shared_key=KEY,
                                           ip='10.8.0.2/24', dns=['9.9.9.9'], allowed_ips=['0.0.0.0/0'],
                                           persistent_keepalive=15))
        for line in ('Endpoint = [2001:db8::1]:51820', 'MTU = 1280', f'PresharedKey = {KEY}', 'DNS = 9.9.9.9',
                     'Address = 10.8.0.2/24, fd00::2/128', 'AllowedIPs = 0.0.0.0/0', 'PersistentKeepalive = 15'):
            self.assertIn('\n' + line + '\n', text)
        self.assertNotIn('Jc', text)

    def test_a_value_cannot_add_lines(self):
        base = tunnel()
        for mark in ('\n', '\r', '\r\n', '\x85', '\u2028'):
            for changes in ({'ip': f'10.0.0.2{mark}PostUp = x'},
                            {'private-key': f'{KEY}{mark}PostUp = x'},
                            {'amnezia-wg-option': {'i1': f'a{mark}PostUp = x'}}):
                with self.subTest(mark=ascii(mark), changes=changes):
                    with self.assertRaisesRegex(UnblockError, 'invalid_field'):
                        share.wireguard_conf(tunnel(**{k.replace('-', '_'): v for k, v in changes.items()}))
                    bypassed = dataclasses.replace(base, options={**base.options, **changes})
                    with self.assertRaisesRegex(UnblockError, 'invalid_field'):
                        share.wireguard_conf(bypassed)
                    if '\r' in mark or (mark == '\n' and 'private-key' not in changes):
                        with self.assertRaisesRegex(UnblockError, 'invalid_field'):
                            Node.build(bypassed.options)
        with self.assertRaisesRegex(UnblockError, 'unsupported_amnezia'):
            share.wireguard_conf(tunnel(amnezia_wg_option={'postup': 'x'}))

    def test_only_addresses_of_resolvers_fit_the_file(self):
        for given, wanted in ((['https://1.1.1.1/dns-query', '9.9.9.9', 'corp.example'], '9.9.9.9'),
                              (['tls://dns.example'], '1.1.1.1, 8.8.8.8'),
                              (['10.8.0.1', 'fd00::1'], '10.8.0.1, fd00::1')):
            self.assertIn(f'\nDNS = {wanted}\n', share.wireguard_conf(tunnel(dns=given)))

    def test_amneziawg_3_and_an_empty_reserved(self):
        options = {'version': 3, 'jc': 4, 'header-protection-key': KEY, 'content-padding-addition': '0-32',
                   'rekey-after-time': '100-120', 'max-handshake-attempts': '5', 'random-trailers': True,
                   'disable-cookies': False}
        text = share.export([tunnel(amnezia_wg_option=options, reserved=[0, 0, 0])], 'amneziawg').qr
        self.assertEqual(['Jc = 4', f'HeaderProtectionKey = {KEY}', 'ContentPaddingAddition = 0-32',
                          'RekeyAfterTime = 100-120', 'MaxHandshakeAttempts = 5', 'RandomTrailers = on',
                          'DisableCookies = off'], text.split('\n\n')[0].splitlines()[4:])
        # Mihomo's own fields of version 1.5 have no line in the file.
        old = tunnel('a', amnezia_wg_option={'j1': '<c>'})
        self.assertEqual(['unsupported_amnezia'], codes(share.export([old, tunnel()], 'amneziawg')))

    def test_several_tunnels_travel_as_an_archive_with_valid_names(self):
        export = share.export([tunnel('Очень длинное имя', port=1), tunnel('A very long name indeed', port=2),
                               tunnel('A very long name indeed', port=3)], 'amneziawg')
        with zipfile.ZipFile(io.BytesIO(export.file.content)) as archive:
            names = archive.namelist()
            self.assertIn(':2\n', archive.read(names[1]).decode())
        self.assertEqual(3, len(set(names)))
        for name in names:
            self.assertRegex(name, r'\A[A-Za-z0-9][A-Za-z0-9-]{0,14}\.conf\Z')

    def test_the_amnezia_key_is_what_qt_compresses(self):
        export = share.export([tunnel()], 'amneziavpn')
        key, = export.links
        packed = base64.urlsafe_b64decode(key.removeprefix('vpn://') + '==')
        self.assertEqual(len(self.TEXT), int.from_bytes(packed[:4], 'big'))
        self.assertEqual(self.TEXT, zlib.decompress(packed[4:]).decode())
        self.assertEqual((key, self.TEXT), (export.deeplink, export.qr))
        # Its scanner reads files, not links, so a link has no QR there.
        other = share.export([reality()], 'amneziavpn')
        self.assertEqual((None, None, True), (other.qr, other.deeplink, other.links[0].startswith('vless://')))


class QrTests(unittest.TestCase):
    # Read back on 2026-12-22 by Apple's QR detector, together with 16 more lengths from 1 to 1273 bytes.
    KNOWN = {14: 21, 106: 41, 430: 81, 1273: 117}      # bytes: modules on a side

    @staticmethod
    def text(size):
        return ''.join(chr(33 + index * 7 % 90) for index in range(size))

    def decode(self, rows):
        """An independent reader: format, mask, data path, blocks and Reed-Solomon parity."""
        from tests.support.web_support import EXP, LOG

        size = len(rows)
        version = (size - 17) // 4
        bits = sum(rows[row][8] << index for index, row in enumerate((0, 1, 2, 3, 4, 5, 7, 8)))
        bits |= sum(rows[8][column] << index for index, column in enumerate((7, 5, 4, 3, 2, 1, 0), 8))
        data = (bits ^ 0x5412) >> 10
        level, mask = data >> 3, data & 7
        self.assertIn(level, (0, 1))
        centers = [6, *range(size - 7, 6, -self.step(version))][::1] if version > 1 else []
        centers = [center for center in centers if center == 6 or center > 10][:version // 7 + 2 if version > 1 else 0]

        def fixed(r, c):
            if r == 6 or c == 6 or (r < 9 and c < 9) or (r < 9 and c >= size - 8) or (r >= size - 8 and c < 9):
                return True
            if version > 6 and ((r < 6 and c >= size - 11) or (c < 6 and r >= size - 11)):
                return True
            return any(abs(r - a) < 3 and abs(c - b) < 3 for a in centers for b in centers
                       if (a, b) not in ((6, 6), (6, size - 7), (size - 7, 6)))

        rule = (lambda r, c: (r + c) % 2, lambda r, c: r % 2, lambda r, c: c % 3, lambda r, c: (r + c) % 3,
                lambda r, c: (r // 2 + c // 3) % 2, lambda r, c: r * c % 2 + r * c % 3,
                lambda r, c: (r * c % 2 + r * c % 3) % 2, lambda r, c: ((r + c) % 2 + r * c % 3) % 2)[mask]
        stream, column, up = [], size - 1, True
        while column > 0:
            column -= column == 6
            for r in (reversed(range(size)) if up else range(size)):
                stream += [rows[r][c] ^ (rule(r, c) == 0) for c in (column, column - 1) if not fixed(r, c)]
            up, column = not up, column - 2
        words = [int(''.join('01'[bit] for bit in stream[i:i + 8]), 2) for i in range(0, len(stream) - 7, 8)]
        # The table of the standard for the versions used below: (blocks, error codewords per block).
        blocks, errors = {(1, 0): (1, 10), (6, 0): (4, 16), (16, 0): (10, 28), (25, 1): (12, 26)}[version, level]
        short, longer = divmod(len(words) - blocks * errors, blocks)
        sizes = [short + (number >= blocks - longer) for number in range(blocks)]
        parts, source = [[] for _ in sizes], iter(words)
        for index in range(short + 1):
            for part, length in zip(parts, sizes):
                if index < length:
                    part.append(next(source))
        tails = [[] for _ in sizes]
        for _ in range(errors):
            for tail in tails:
                tail.append(next(source))
        for part, tail in zip(parts, tails):
            for root in range(errors):
                value = 0
                for word in part + tail:
                    value = (EXP[LOG[value] + root] if value else 0) ^ word
                self.assertEqual(0, value, 'parity')
        flat = ''.join(f'{word:08b}' for part in parts for word in part)
        width = 8 if version < 10 else 16
        self.assertEqual('0100', flat[:4])
        length, start = int(flat[4:4 + width], 2), 4 + width
        return bytes(int(flat[start + 8 * i:start + 8 * i + 8], 2) for i in range(length)).decode()

    @staticmethod
    def step(version):
        # Distances from ISO/IEC 18004, annex E, for the versions used below.
        return {1: 1, 6: 28, 16: 24, 25: 26}[version]

    def test_what_was_encoded_can_be_read(self):
        for size, modules in self.KNOWN.items():
            with self.subTest(size=size):
                rows = share.qr_matrix(self.text(size))
                self.assertEqual(modules, len(rows))
                self.assertEqual(self.text(size), self.decode(rows))

    def test_the_limit_and_the_picture(self):
        self.assertTrue(share.qr_fits('x' * 1273))
        self.assertFalse(share.qr_fits('x' * 1274))
        self.assertFalse(share.qr_fits(''))
        for wrong in ('x' * 1274, ''):
            with self.assertRaisesRegex(UnblockError, 'qr_too_long'):
                share.qr_matrix(wrong)
        rows, svg = share.qr_matrix('hello'), share.qr_svg('hello')
        self.assertIn('viewBox="0 0 29 29"', svg)
        drawn = set()
        for part in svg.split(' d="')[2].split('"')[0].split('M')[1:]:
            x, rest = part.split(',')
            y, width = rest.split('v')[0].split('h')
            drawn |= {(int(y) - 4, int(x) - 4 + index) for index in range(int(width))}
        self.assertEqual({(r, c) for r, row in enumerate(rows) for c, cell in enumerate(row) if cell}, drawn)

    def test_a_key_too_long_for_a_picture_still_has_a_file(self):
        export = share.export([tunnel(amnezia_wg_option={'i1': '<b 0x' + 'ab' * 1200 + '>'})], 'amneziawg')
        self.assertIsNone(export.qr)
        self.assertGreater(len(export.file.content), 2400)


class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class PageTests(unittest.TestCase):
    RETRY = 'f' * 32

    def page(self, *arguments, **options):
        page = share_page.SharePage(*arguments, **{'host': '127.0.0.1', **options}).start()
        self.addCleanup(page.close)
        return page

    def call(self, page, method, path, body=None, headers=None):
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        parts = urlsplit(page.address)
        client = http.client.HTTPSConnection(parts.hostname, parts.port, timeout=5, context=context)
        with contextlib.closing(client):
            sent = {'Content-Type': 'application/json', **(headers or {})} if body is not None else headers or {}
            client.request(method, path, json.dumps(body) if type(body) is dict else body, sent)
            answer = client.getresponse()
            if page.fingerprint:
                certificate = client.sock.getpeercert(True) if client.sock else None
                if certificate:
                    self.assertEqual(page.fingerprint, hashlib.sha256(certificate).hexdigest())
            return answer.status, answer.headers, answer.read()

    def open(self, page, code=None, retry=RETRY):
        status, _, body = self.call(page, 'POST', '/open', {'code': code or page.code, 'retry': retry})
        return status, json.loads(body)

    def assertClosed(self, page, state):
        self.assertTrue(page.wait(5))
        self.assertEqual(state, page.status()['state'])
        parts = urlsplit(page.address)
        with self.assertRaises(OSError):
            socket.create_connection((parts.hostname, parts.port), .5).close()

    def test_a_whole_delivery(self):
        page = self.page(share.export([reality(), tunnel()], 'clash-mi'))
        self.assertEqual(f'{page.address}/#{page.code}', page.url)
        for path in ('/', '/page.js', '/page.css'):
            status, headers, body = self.call(page, 'GET', path)
            self.assertEqual((200, 'no-store'), (status, headers['Cache-Control']))
            self.assertIn("default-src 'none'", headers['Content-Security-Policy'])
            for secret in (UUID, page.code, 'proxies'):
                self.assertNotIn(secret.encode(), body)
        status, answer = self.open(page, page.code.lower().replace('-', ' '))
        self.assertEqual((200, 'Clash Mi', False, None),
                         (status, answer['client'], answer['last'], answer['deeplink']))
        status, headers, body = self.call(page, 'GET', answer['files'][0]['url'])
        self.assertEqual((200, UUID), (status, json.loads(body)['proxies'][0]['uuid']))
        self.assertEqual("attachment; filename*=UTF-8''profile.yaml", headers['Content-Disposition'])
        self.assertEqual(('opened', '127.0.0.1'), (page.status()['state'], page.status()['device']))
        self.assertEqual(200, self.call(page, 'POST', '/done', {'token': answer['token']})[0])
        self.assertClosed(page, 'delivered')
        self.assertNotIn(UUID, repr(vars(page)))

    def test_nothing_is_served_before_the_code_or_with_another_token(self):
        page = self.page(share.export([reality()], 'clash-mi'))
        token = page._token
        self.assertEqual(404, self.call(page, 'GET', f'/f/{token}/0/profile.yaml')[0])
        self.assertEqual(403, self.call(page, 'POST', '/done', {'token': token})[0])
        self.assertEqual(200, self.open(page)[0])
        for path in ('/f/wrong/0/profile.yaml', f'/f/{token}/1/profile.yaml', f'/f/{token}/x/y', f'/s/{token}',
                     '/f', '/../page.js', '/f/%FF/0/a'):
            self.assertEqual(404, self.call(page, 'GET', path)[0], path)
        self.assertEqual('opened', page.status()['state'])

    def test_wrong_codes_are_counted_and_then_even_the_right_one_fails(self):
        page = self.page(share.export([reality()], 'happ'))
        for _ in range(5):
            self.assertEqual((403, {'code': 'wrong_code'}), self.open(page, 'AAAAA-AAAAA'))
        self.assertEqual((403, {'code': 'too_many_attempts'}), self.open(page))
        self.assertEqual((5, 'waiting'), (page.status()['wrong_codes'], page.status()['state']))
        self.assertIn('links', page._open(page.code, self.RETRY, '192.0.2.9'))      # another device is not blocked

    def test_many_wrong_codes_close_the_page(self):
        page = self.page(share.export([reality()], 'happ'))
        for number in range(share_page._WRONG_TOTAL):
            with self.assertRaises(UnblockError):
                page._open('x', self.RETRY, f'10.0.{number // 5}.1')
        self.assertClosed(page, 'locked')

    def test_the_first_device_keeps_the_delivery(self):
        page = self.page(share.export([reality()], 'happ'))
        first = self.open(page)[1]
        self.assertEqual(first, self.open(page)[1])         # a reload of the same tab
        self.assertEqual({'code': 'already_used'}, self.open(page, retry='0' * 32)[1])
        with self.assertRaisesRegex(UnblockError, 'already_used'):
            page._open(page.code, self.RETRY, '127.0.0.2')
        with self.assertRaisesRegex(UnblockError, 'denied'):
            page._done(page._token, '127.0.0.2')
        self.assertEqual((True, []), (first['last'], first['files']))       # the text is already there

    def test_a_file_goes_only_to_the_device_that_used_the_code(self):
        page = self.page(share.export([reality()], 'clash-mi'))
        path = self.open(page)[1]['files'][0]['url']
        self.assertEqual((None, None), page._fetch(path, '127.0.0.2', True))
        self.assertIsNotNone(page._fetch(path, '127.0.0.1', True)[0])

    def test_time_runs_out(self):
        clock = _Clock()
        page = self.page(share.export([reality()], 'happ'), minutes=1, clock=clock)
        self.assertEqual(60, page.status()['seconds'])
        clock.now += 59
        self.assertEqual(200, self.open(page)[0])
        self.assertEqual(share_page.HOLD, page.status()['seconds'])     # time to install the application
        clock.now += share_page.HOLD
        with self.assertRaisesRegex(UnblockError, 'expired'):
            page._open(page.code or 'x', self.RETRY, '127.0.0.1')
        self.assertClosed(page, 'expired')

    def test_after_the_last_file_only_a_moment_is_left(self):
        clock = _Clock()
        files = [share.File(f'{name}.conf', 'application/octet-stream', name.encode()) for name in 'ab']
        page = self.page(files=files, clock=clock)
        urls = [entry['url'] for entry in self.open(page)[1]['files']]
        self.call(page, 'GET', urls[0])
        self.assertGreater(page.status()['seconds'], share_page.GRACE)
        self.assertEqual((200, b''), (self.call(page, 'HEAD', urls[1])[0], self.call(page, 'HEAD', urls[1])[2]))
        self.assertGreater(page.status()['seconds'], share_page.GRACE)
        self.assertEqual(b'b', self.call(page, 'GET', urls[1])[2])
        self.assertEqual(share_page.GRACE, page.status()['seconds'])
        clock.now += share_page.GRACE
        self.assertClosed(page, 'delivered')

    def test_foreign_sites_and_broken_requests_are_refused(self):
        page = self.page(share.export([reality()], 'happ'))
        good = {'code': page.code, 'retry': self.RETRY}
        self.assertEqual(421, self.call(page, 'GET', '/', headers={'Host': 'evil.example'})[0])
        self.assertEqual(421, self.call(page, 'POST', '/open', good, {'Origin': 'https://evil.example'})[0])
        self.assertEqual(400, self.call(page, 'POST', '/open', good, {'Content-Type': 'text/plain'})[0])
        for body in ('[]', '{', '{"code": 1, "retry": "x"}', ' ' * 2000, '['*900,
                     json.dumps({'code': '\ud800', 'retry': self.RETRY})):
            self.assertEqual(400, self.call(page, 'POST', '/open', body)[0])
        self.assertEqual(404, self.call(page, 'POST', '/open', {'code': page.code})[0])
        self.assertEqual(404, self.call(page, 'POST', '/else', good)[0])
        self.assertEqual('waiting', page.status()['state'])
        self.assertEqual(200, self.call(page, 'POST', '/open', good, {'Origin': page.address})[0])

    def test_the_owners_certificate_allows_import_by_address(self):
        context, _ = share_page._own_certificate('127.0.0.1')
        with socket.create_server(('127.0.0.1', 0)) as probe:
            port = probe.getsockname()[1]
        settings = mock.Mock(host='127.0.0.1', port=port, context=lambda: context, allows=lambda peer: True)
        page = self.page(share.export([reality(), vless('b')], 'happ'), settings=settings, title='Дом')
        self.assertIsNone(page.fingerprint)
        answer = self.open(page)[1]
        address = answer['deeplink']['url'].removeprefix('happ://add/')
        self.assertEqual(f'https://127.0.0.1:{port}/s/{answer["token"]}', address)
        self.assertFalse(answer['last'])
        status, headers, body = self.call(page, 'GET', urlsplit(address).path)
        self.assertEqual((200, 2), (status, len(base64.b64decode(body).splitlines())))
        self.assertEqual('Дом', base64.b64decode(headers['Profile-Title'].removeprefix('base64:')).decode())
        self.assertLessEqual(page.status()['seconds'], share_page.GRACE)
        # A client that cannot read an address has nothing there, and the page stays as it was.
        with socket.create_server(('127.0.0.1', 0)) as probe:
            settings.port = probe.getsockname()[1]
        page = self.page(share.export([tunnel()], 'amneziawg'), settings=settings)
        answer = self.open(page)[1]
        self.assertIsNone(answer['deeplink'])
        self.assertEqual(404, self.call(page, 'GET', f'/s/{answer["token"]}')[0])
        self.assertGreater(page.status()['seconds'], share_page.GRACE)

    def test_a_part_of_the_files_is_not_a_delivery(self):
        clock = _Clock()
        files = [share.File(f'{name}.conf', 'application/octet-stream', name.encode()) for name in 'ab']
        page = self.page(files=files, clock=clock)
        self.assertEqual(b'a', self.call(page, 'GET', self.open(page)[1]['files'][0]['url'])[2])
        clock.now += 3600
        self.assertClosed(page, 'expired')

    def raw(self, page, tls=True):
        parts = urlsplit(page.address)
        stream = socket.create_connection((parts.hostname, parts.port), 5)
        if tls:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
            stream = context.wrap_socket(stream)
        self.addCleanup(stream.close)
        return stream

    def assertCut(self, stream):
        stream.settimeout(3)
        try:
            self.assertEqual(b'', stream.recv(100))
        except TimeoutError:
            self.fail('the connection is still open')
        except OSError:
            pass                        # a reset is an end as well

    def test_slow_requests_do_not_hold_the_few_places(self):
        page = self.page(share.export([reality()], 'happ'))
        waiting = [self.raw(page, tls=False) for _ in range(5)] + [self.raw(page) for _ in range(3)]
        host = page.address.removeprefix('https://')
        waiting[5].sendall(b'GET / HTTP/1.1\r\nHost: ')          # never ends
        waiting[6].sendall(f'POST /open HTTP/1.1\r\nHost: {host}\r\nContent-Type: application/json\r\n'
                           'Content-Length: 9\r\n\r\n{'.encode())
        with mock.patch.object(share_page, '_REQUEST', 0):
            for stream in waiting:
                self.assertCut(stream)
        for _ in range(100):                                    # the threads give their places back
            with contextlib.suppress(OSError):
                self.assertEqual(200, self.call(page, 'GET', '/')[0])
                break
            time.sleep(.05)
        else:
            self.fail('no place is free')

    def test_a_refusal_is_not_lost_when_the_request_is_still_on_its_way(self):
        # A socket closed too early answers the rest of the request with a reset. Linux and Windows then
        # drop the refusal as well, so the server has to read on until the phone hangs up.
        page = self.page(share.export([reality()], 'happ'))
        host = page.address.removeprefix('https://')
        for fields, size, status in (('Origin: https://evil.example', 300, 421), ('Content-Type: text/plain', 300, 400),
                                     ('Content-Type: application/json', share_page._BODY + 300, 400)):
            stream = self.raw(page)
            stream.sendall(f'POST /open HTTP/1.1\r\nHost: {host}\r\n{fields}\r\n'
                           f'Content-Length: {size}\r\n\r\n'.encode())
            with self.subTest(fields):
                self.assertTrue(stream.recv(100).startswith(b'HTTP/1.0 %d ' % status))
                for _ in range(3):
                    stream.sendall(bytes(100))
                    time.sleep(.05)
            stream.close()

        def free():
            deadline = time.monotonic() + 5
            while page._server._streams:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.01)
        free()
        with mock.patch.object(share_page, '_REST', .1):        # and it does not wait for one who stays
            stream = self.raw(page)
            stream.sendall(f'POST /open HTTP/1.1\r\nHost: {host}\r\nContent-Length: 9\r\n\r\n'.encode())
            self.assertTrue(stream.recv(100).startswith(b'HTTP/1.0 400 '))
            free()

    def start_download(self, page):
        url, stream = self.open(page)[1]['files'][0]['url'], self.raw(page)
        host = page.address.removeprefix('https://')
        stream.sendall(f'GET {url} HTTP/1.1\r\nHost: {host}\r\n\r\n'.encode())
        self.assertTrue(stream.recv(100).startswith(b'HTTP/1.0 200'))
        return stream

    def test_a_slow_download_is_no_slow_request(self):
        page = self.page(files=[share.File('big.bin', 'application/octet-stream', bytes(6_000_000))])
        stream = self.start_download(page)
        with mock.patch.object(share_page, '_REQUEST', 0):
            time.sleep(.2)
            size = 0
            while part := stream.recv(65536):
                size += len(part)
        self.assertGreater(size, 6_000_000)

    def test_a_running_download_may_end_after_the_time_is_over(self):
        clock = _Clock()
        page = self.page(files=[share.File('big.bin', 'application/octet-stream', bytes(6_000_000))], clock=clock)
        stream = self.start_download(page)
        clock.now += share_page.GRACE + 1
        self.assertFalse(page.wait(.25))
        self.assertEqual('opened', page.status()['state'])
        size = 0
        while part := stream.recv(65536):
            size += len(part)
        self.assertGreater(size, 6_000_000)
        self.assertClosed(page, 'delivered')

    def test_a_broken_download_is_not_a_delivery(self):
        clock = _Clock()
        page = self.page(files=[share.File('big.bin', 'application/octet-stream', bytes(6_000_000))], clock=clock)

        def settled():
            for _ in range(100):
                if not page._active:
                    return
                time.sleep(.05)
            self.fail('the download still runs')

        self.start_download(page).close()
        settled()
        self.assertEqual(('opened', set(), False), (page.status()['state'], page._taken, page._received))
        clock.now += share_page.HOLD - 1
        self.assertEqual(6_000_000, len(self.call(page, 'GET', self.open(page)[1]['files'][0]['url'])[2]))
        settled()
        # A browser may ask twice and drop one of them. What arrived stays delivered.
        self.start_download(page).close()
        settled()
        self.assertEqual((True, {'0'}), (page._received, page._taken))
        self.assertLessEqual(page.status()['seconds'], share_page.GRACE)

    def test_closing_ends_every_connection(self):
        page = self.page(share.export([reality()], 'happ'))
        streams = [self.raw(page), self.raw(page, tls=False)]
        self.assertEqual(200, self.call(page, 'GET', '/')[0])
        with mock.patch.object(share_page._Server, 'drain'):    # nobody asked for anything, so skip the pause
            page.close()
        for stream in streams:
            self.assertCut(stream)

    def test_everybody_who_closes_waits_for_the_last_answer(self):
        page, leave = self.page(share.export([reality()], 'happ')), threading.Event()
        with mock.patch.object(share_page._Server, 'drain', lambda server: leave.wait(5)):
            closers = [threading.Thread(target=page.close) for _ in range(2)]
            for closer in closers:
                closer.start()
            closers[1].join(.1)
            self.assertEqual([True, True, False], [*(closer.is_alive() for closer in closers), page.wait(.05)])
            leave.set()
            for closer in closers:
                closer.join(5)
        self.assertTrue(page.wait(1))
        never = share_page.SharePage(share.export([reality()], 'happ'), host='127.0.0.1')
        never.close()
        self.assertTrue(never.wait(0))
        self.assertEqual('closed', never.status()['state'])

    def test_a_profile_opens_as_a_page_so_that_safari_installs_it(self):
        page = self.page(files=[ios_profile.as_file(ios_profile.dns_profile(), 'DNS Cloudflare')])
        url = self.open(page)[1]['files'][0]['url']
        _, headers, body = self.call(page, 'GET', url)
        self.assertTrue(url.endswith('/dns-cloudflare.mobileconfig'))
        self.assertEqual(('application/x-apple-aspen-config', None),
                         (headers['Content-Type'], headers['Content-Disposition']))
        self.assertEqual('Configuration', plistlib.loads(body)['PayloadType'])

    def test_it_only_listens_at_home(self):
        export = share.export([reality()], 'happ')
        for options, code in ((dict(host='8.8.8.8'), 'not_a_home_address'),
                              (dict(host='0.0.0.0'), 'not_a_home_address'),
                              (dict(host='name'), 'invalid_address'), (dict(host='10.0.0.1', port=80), 'invalid_port'),
                              (dict(host='10.0.0.1', device='10.9.0.1'), 'invalid_address'),
                              (dict(host='10.0.0.1', network='10.0.0.0/8'), 'invalid_address'),
                              (dict(host='10.0.0.1', minutes=0), 'invalid_lifetime')):
            with self.subTest(options), self.assertRaisesRegex(UnblockError, code):
                share_page.SharePage(export, **options)
        with self.assertRaisesRegex(UnblockError, 'nothing_to_share'):
            share_page.SharePage(host='127.0.0.1')
        page = share_page.SharePage(export, host='192.168.1.5', device='192.168.1.9')
        self.assertEqual([True, False, False],
                         [page._allows(peer) for peer in ('192.168.1.9', '192.168.1.8', '8.8.8.8')])
        self.assertFalse(share_page.SharePage(export, host='192.168.1.5')._allows('192.168.2.1'))

    def test_another_device_is_cut_off_before_the_handshake(self):
        page = self.page(share.export([reality()], 'happ'), device='127.0.0.2', network='127.0.0.0/24')
        with self.assertRaises(OSError):
            self.call(page, 'GET', '/')

    def test_a_busy_port_and_a_silent_client(self):
        first = self.page(share.export([reality()], 'happ'))
        port = urlsplit(first.address).port
        with self.assertRaisesRegex(UnblockError, 'port_unavailable'):
            share_page.SharePage(share.export([reality()], 'happ'), host='127.0.0.1', port=port).start()
        with socket.create_connection(('127.0.0.1', port), 2):      # never starts TLS
            self.assertEqual(200, self.call(first, 'GET', '/')[0])
        with self.assertRaisesRegex(UnblockError, 'already_started'):
            first.start()

    def test_the_private_key_does_not_stay_on_disk(self):
        seen, real = [], ssl.SSLContext.load_cert_chain

        def load(context, path):
            seen.append((Path(path), Path(path).stat().st_mode & 0o777))
            return real(context, path)

        with mock.patch.object(ssl.SSLContext, 'load_cert_chain', load):
            share_page._own_certificate('192.168.1.5')
        (path, mode), = seen
        self.assertFalse(path.exists() or path.parent.exists())
        if os.name == 'posix':
            self.assertEqual(0o600, mode)

    def test_during_a_vpn_the_home_network_comes_before_those_of_virtual_machines(self):
        from proxy_workbench.gateway import lan as gateway_lan
        from proxy_workbench.base import local_network
        rows = {'172.17.0.1': ('docker0', '172.17.0.0/16'), '10.211.55.2': ('bridge100', '10.211.55.0/24'),
                '192.168.1.5': ('en0', '192.168.1.0/24')}
        found = {host: gateway_lan.Interface(name, network, 0) for host, (name, network) in rows.items()}
        with mock.patch.object(gateway_lan, 'interfaces', return_value=found), \
                mock.patch.object(local_network, 'route_addresses', return_value=('198.18.0.1',)):
            self.assertEqual('192.168.1.5', share_page.addresses()[0]['host'])

    def test_addresses_skip_tunnels_and_prefer_the_route(self):
        from proxy_workbench.gateway.lan import Interface

        found = {host: Interface(name, network, ()) for host, name, network in (
            ('192.168.1.5', 'en0', '192.168.1.0/24'), ('10.8.0.2', 'utun4', '10.8.0.2/32'),
            ('10.0.0.7', 'en1', '10.0.0.0/22'), ('203.0.113.5', 'en2', '203.0.113.0/24'))}
        main = ('192.168.1.5', '2001:db8::1')
        with mock.patch('proxy_workbench.gateway.lan.interfaces', return_value=found), \
                mock.patch('proxy_workbench.base.local_network.route_addresses', return_value=main):
            self.assertEqual([dict(host='192.168.1.5', name='en0', network='192.168.1.0/24'),
                              dict(host='10.0.0.7', name='en1', network='10.0.0.0/22')], share_page.addresses())
        with mock.patch('proxy_workbench.gateway.lan.interfaces', return_value={}), \
                mock.patch('proxy_workbench.base.local_network.route_addresses', return_value=('192.168.1.5',)):
            self.assertEqual([dict(host='192.168.1.5', name='', network='192.168.1.0/24')], share_page.addresses())
        with mock.patch('proxy_workbench.gateway.lan.interfaces', return_value={}), \
                mock.patch('proxy_workbench.base.local_network.route_addresses', return_value=()), \
                self.assertRaisesRegex(UnblockError, 'no_home_network'):
            share_page.SharePage(share.export([reality()], 'happ'))

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def phone(self, **changes):
        """What the phone shows and sends for one answer of the computer."""
        from tests.support.web_support import node_ok

        answer = dict(dict(title='W', client='Happ', token='t', last=True, files=[], links=['vless://a', 'vless://b'],
                           deeplink=dict(url='happ://add/x', systems=None), strangers=False, updates=False,
                           install=[['ios', 'https://apps.apple.com/x']]), **changes)
        script = share_page._ASSETS['/page.js'][1].decode()
        return json.loads(node_ok(DOM.replace('ANSWER', json.dumps(answer)) + script + DOM_END))

    def test_the_script_on_the_phone(self):
        words = WORDS['ru']
        out = self.phone()
        # The page stays until the person comes back from the store, and closes with the button.
        self.assertEqual([['/open', {'code': 'AB12', 'retry': out['retry']}]], out['calls'])
        self.assertRegex(out['retry'], r'\A[0-9a-f]{32}\Z')
        self.assertEqual(['', '/'], out['replaced'][1:])            # the code leaves the address bar
        self.assertEqual({'https://apps.apple.com/x', 'happ://add/x'}, set(out['hrefs']))
        self.assertIn('vless://a\nvless://b', out['texts'])
        for text in (words['install'], words['add'], words['confirm'], words['copy'], words['connect'], words['keep'],
                     words['done']):
            self.assertIn(text.replace('{app}', 'Happ'), out['texts'])
        self.assertNotIn(words['strangers'], out['texts'])
        self.assertEqual(2, out['main'])                            # one large button per step
        # Nothing to install or to fetch: the page may close at once.
        self.assertEqual(['/open', '/done'], [path for path, _ in self.phone(install=[])['calls']])
        out = self.phone(strangers=True, updates=True)
        self.assertIn(words['strangers'], out['texts'])
        self.assertIn(words['updates'].replace('{app}', 'Happ'), out['texts'])
        self.assertNotIn(words['keep'], out['texts'])

    def test_a_profile_on_the_phone(self):
        words = WORDS['ru']
        out = self.phone(client=None, install=[], links=[], deeplink=None, last=False,
                         files=[dict(name='encrypted-dns.mobileconfig', url='/f/t/0/encrypted-dns.mobileconfig')])
        self.assertEqual(['/f/t/0/encrypted-dns.mobileconfig'], out['hrefs'])
        for name in ('profile_get', 'profile_set', 'profile_note'):
            self.assertIn(words[name], out['texts'])
        self.assertNotIn(words['connect'].replace('{app}', ''), out['texts'])


DOM = r"""
const made = [], calls = [], replaced = [];
class El { constructor(tag) { this.tag = tag; this.children = []; this.hidden = true; this.textContent = '';
  this.value = ''; made.push(this); }
  append(...items) { this.children.push(...items); } replaceChildren() { this.children = []; }
  addEventListener() {} remove() {} focus() {} select() {} }
const byId = {};
const store = {};
globalThis.document = {documentElement: {}, getElementById: id => byId[id] ||= new El(id),
  createElement: tag => new El(tag), execCommand: () => true};
globalThis.sessionStorage = {getItem: key => store[key] ?? null, setItem: (key, value) => { store[key] = value; }};
Object.defineProperty(globalThis, 'navigator', {configurable: true,
  value: {language: 'ru-RU', userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)', maxTouchPoints: 5}});
globalThis.location = {hash: '#AB12', pathname: '/'};
globalThis.history = {replaceState: (...items) => replaced.push(...items)};
globalThis.fetch = async (path, options) => { calls.push([path, JSON.parse(options.body)]);
  return {ok: true, json: async () => path === '/open' ? ANSWER : {closed: true}}; };
"""
DOM_END = r"""
setTimeout(() => process.stdout.write(JSON.stringify({calls, replaced, retry: store.retry,
  status: byId.status.textContent, hrefs: made.map(item => item.href).filter(Boolean),
  main: made.filter(item => / main$|^main$/.test(item.className || '')).length,
  texts: made.map(item => item.textContent)})), 20);
"""


class ProfileTests(unittest.TestCase):
    def payloads(self, body):
        document = plistlib.loads(body)
        self.assertEqual(('Configuration', 1), (document['PayloadType'], document['PayloadVersion']))
        everything = [document, *document['PayloadContent']]
        self.assertEqual(len(everything), len({item['PayloadUUID'] for item in everything}))
        for item in everything:
            self.assertRegex(item['PayloadUUID'], r'\A[0-9A-F]{8}(-[0-9A-F]{4}){3}-[0-9A-F]{12}\Z')
            self.assertTrue(item['PayloadIdentifier'] and item['PayloadVersion'] == 1)
        return {item['PayloadType']: item for item in document['PayloadContent']}

    def test_dns_over_https_and_tls(self):
        found = self.payloads(ios_profile.dns_profile('quad9'))['com.apple.dnsSettings.managed']
        self.assertEqual({'DNSProtocol': 'HTTPS', 'ServerURL': 'https://dns.quad9.net/dns-query',
                          'ServerAddresses': ['9.9.9.9', '149.112.112.112', '2620:fe::fe', '2620:fe::9']},
                         found['DNSSettings'])
        self.assertNotIn('OnDemandRules', found)
        found = self.payloads(ios_profile.dns_profile('google', protocol='tls'))['com.apple.dnsSettings.managed']
        self.assertEqual(('TLS', 'dns.google', None), (found['DNSSettings']['DNSProtocol'],
                                                       found['DNSSettings']['ServerName'],
                                                       found['DNSSettings'].get('ServerURL')))
        own = self.payloads(ios_profile.dns_profile(None, url='https://dns.example.org/q{?dns}', addresses=['10.0.0.1'],
                                                    domains=['*.Blocked.example', 'сайт.рф']))
        settings = own['com.apple.dnsSettings.managed']['DNSSettings']
        self.assertEqual(['blocked.example', 'xn--80aswg.xn--p1ai'], settings['SupplementalMatchDomains'])
        self.assertEqual(['10.0.0.1'], settings['ServerAddresses'])

    def test_rules_are_ordered_and_end_with_connect(self):
        rules = ios_profile.on_demand(except_wifi=['Home'], except_domains=['corp.example'], cellular=False)
        self.assertEqual([
            {'Action': 'Disconnect', 'InterfaceTypeMatch': 'WiFi', 'SSIDMatch': ['Home']},
            {'Action': 'Disconnect', 'InterfaceTypeMatch': 'Cellular'},
            {'Action': 'EvaluateConnection', 'ActionParameters': [
                {'DomainAction': 'NeverConnect', 'Domains': ['corp.example']}]},
            {'Action': 'Connect'}], rules)
        body = ios_profile.dns_profile(except_wifi=['Home'])
        self.assertEqual(['Disconnect', 'Connect'], [rule['Action'] for rule in self.payloads(body)[
            'com.apple.dnsSettings.managed']['OnDemandRules']])
        with self.assertRaisesRegex(UnblockError, 'invalid_rules'):
            ios_profile.on_demand(wifi=False, cellular=False)
        with self.assertRaisesRegex(UnblockError, 'invalid_wifi_name'):
            ios_profile.on_demand(except_wifi=['x' * 33])
        with self.assertRaisesRegex(UnblockError, 'invalid_domain'):
            ios_profile.on_demand(except_domains=['a b'])
        for options in (dict(except_wifi='Home'), dict(except_domains='corp.example')):     # not letter by letter
            with self.assertRaises(UnblockError):
                ios_profile.on_demand(**options)

    def test_the_same_choice_replaces_the_installed_profile(self):
        self.assertEqual(ios_profile.dns_profile(), ios_profile.dns_profile())
        first, second = (plistlib.loads(ios_profile.dns_profile(name)) for name in ('google', 'quad9'))
        self.assertNotEqual(first['PayloadIdentifier'], second['PayloadIdentifier'])

    def test_broken_resolvers_are_refused(self):
        for options, code in ((dict(resolver='nope'), 'unknown_resolver'), (dict(protocol='udp'), 'invalid_protocol'),
                              (dict(resolver=None), 'invalid_resolver'),
                              (dict(resolver=None, url='http://a.example/q'), 'invalid_resolver'),
                              (dict(resolver=None, url='https://a.example:99999/q'), 'invalid_resolver'),
                              (dict(resolver=None, protocol='tls', server_name='a b'), 'invalid_resolver'),
                              (dict(resolver=None, url='https://a.example/q', addresses=['x']), 'invalid_resolver'),
                              (dict(title='\n'), 'invalid_name')):
            with self.subTest(options), self.assertRaisesRegex(UnblockError, code):
                ios_profile.dns_profile(**options)

    def test_ikev2_with_a_password(self):
        found = self.payloads(ios_profile.ikev2_profile('VPN.example.org', username='anna', password='s3cret'))
        vpn = found['com.apple.vpn.managed']
        self.assertEqual(('IKEv2', 'VPN vpn.example.org'), (vpn['VPNType'], vpn['UserDefinedName']))
        ike = vpn['IKEv2']
        self.assertEqual(('vpn.example.org', 'vpn.example.org', 'anna', 'None', 1, 'anna', 's3cret'),
                         tuple(ike[key] for key in ('RemoteAddress', 'RemoteIdentifier', 'LocalIdentifier',
                                                    'AuthenticationMethod', 'ExtendedAuthEnabled', 'AuthName',
                                                    'AuthPassword')))
        for part in ('IKESecurityAssociationParameters', 'ChildSecurityAssociationParameters'):
            self.assertEqual(('AES-256-GCM', 19), (ike[part]['EncryptionAlgorithm'], ike[part]['DiffieHellmanGroup']))
        self.assertEqual((1, 1, None), (ike['IncludeAllNetworks'], ike['ExcludeLocalNetworks'],
                                        ike.get('OnDemandEnabled')))

    def test_ikev2_with_a_secret_or_an_identity(self):
        from cryptography import x509
        from cryptography.hazmat.primitives.serialization import Encoding

        body = ios_profile.ikev2_profile('203.0.113.5', shared_secret='x' * 20, all_traffic=False, always=True,
                                         except_wifi=['Home'])
        ike = self.payloads(body)['com.apple.vpn.managed']['IKEv2']
        self.assertEqual(('SharedSecret', 'x' * 20, 1), (ike['AuthenticationMethod'], ike['SharedSecret'],
                                                         ike['OnDemandEnabled']))
        self.assertEqual(['Disconnect', 'Connect'], [rule['Action'] for rule in ike['OnDemandRules']])
        self.assertNotIn('IncludeAllNetworks', ike)
        with mock.patch.object(ssl.SSLContext, 'load_cert_chain', lambda self, path: made.append(
                Path(path).read_bytes())):
            made = []
            share_page._own_certificate('192.168.1.5')
        pem = made[0][:made[0].index(b'-----BEGIN PRIVATE')]
        found = self.payloads(ios_profile.ikev2_profile('vpn.example.org', identity=b'p12', authority=pem))
        self.assertEqual(found['com.apple.security.pkcs12']['PayloadUUID'],
                         found['com.apple.vpn.managed']['IKEv2']['PayloadCertificateUUID'])
        self.assertNotIn('Password', found['com.apple.security.pkcs12'])
        self.assertNotIn('CertificateType', found['com.apple.vpn.managed']['IKEv2'])
        self.assertEqual(x509.load_pem_x509_certificate(pem).public_bytes(Encoding.DER),
                         found['com.apple.security.root']['PayloadContent'])

    def test_an_elliptic_identity_is_announced(self):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec, rsa
        from cryptography.hazmat.primitives.serialization import pkcs12
        import datetime

        def identity(key):
            names = [x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, text)]) for text in ('anna', 'Home CA')]
            start = datetime.datetime(2026, 1, 1)
            certificate = (x509.CertificateBuilder().subject_name(names[0]).issuer_name(names[1])
                           .public_key(key.public_key()).serial_number(1).not_valid_before(start)
                           .not_valid_after(start + datetime.timedelta(days=3650)).sign(key, hashes.SHA256()))
            return pkcs12.serialize_key_and_certificates(b'anna', key, certificate, None,
                                                         serialization.BestAvailableEncryption(b'open')), certificate

        def ike(**options):
            body = ios_profile.ikev2_profile('vpn.example.org', **options)
            return self.payloads(body)['com.apple.vpn.managed']['IKEv2']

        packed, certificate = identity(ec.generate_private_key(ec.SECP384R1()))
        found = ike(identity=packed, identity_password='open')
        self.assertEqual(('ECDSA384', 'Home CA'), (found['CertificateType'],
                                                   found['ServerCertificateIssuerCommonName']))
        # With its own authority the server's certificate comes from that one.
        found = ike(identity=packed, identity_password='open',
                    authority=certificate.public_bytes(serialization.Encoding.DER))
        self.assertEqual('anna', found['ServerCertificateIssuerCommonName'])
        self.assertNotIn('CertificateType', ike(identity=packed))       # sealed: the phone asks
        with self.assertRaisesRegex(UnblockError, 'invalid_certificate'):
            ike(identity=packed, identity_password='other')
        packed, _ = identity(rsa.generate_private_key(65537, 2048))
        self.assertNotIn('CertificateType', ike(identity=packed, identity_password='open'))

    def test_a_vpn_offers_no_rule_that_would_keep_it_off(self):
        # `EvaluateConnection` matches every network, and no other name would start the VPN.
        with self.assertRaises(TypeError):
            ios_profile.ikev2_profile('vpn.example.org', shared_secret='x' * 20, always=True,
                                      except_domains=['corp.example'])

    def test_ikev2_refusals_do_not_repeat_secrets(self):
        for options, code in ((dict(), 'choose_one_login'), (dict(username='u'), 'invalid_credentials'),
                              (dict(username='u', password='hidden', shared_secret='x' * 20), 'choose_one_login'),
                              (dict(shared_secret='hidden'), 'weak_secret'),
                              (dict(shared_secret='x' * 20, authority='hidden'), 'invalid_certificate'),
                              (dict(shared_secret='x' * 20, except_wifi=['Home']), 'invalid_rules')):
            with self.subTest(code), self.assertRaises(UnblockError) as caught:
                ios_profile.ikev2_profile('vpn.example.org', **options)
            self.assertEqual(code, caught.exception.code)
            self.assertNotIn('hidden', repr(caught.exception))


class GuideTests(unittest.TestCase):
    def do(self, *arguments, **options):
        return [step['do'] for step in ios_profile.app_steps(*arguments, **options)]

    def test_steps_match_what_the_page_offers(self):
        one = share.export([reality()], 'hiddify')
        self.assertEqual(['install', 'scan', 'connect', 'allow_vpn', 'check'], self.do('hiddify', export=one, by='qr'))
        self.assertEqual(['install', 'scan', 'accept_certificate', 'enter_code', 'tap_copy', 'paste_in_app', 'connect',
                          'allow_vpn', 'check'], self.do('hiddify', export=one))
        self.assertEqual(['install', 'scan', 'accept_certificate', 'enter_code', 'tap_open_in_app', 'connect',
                          'allow_vpn', 'check'], self.do('happ', export=share.export([reality()], 'happ')))
        self.assertIn('tap_copy', self.do('happ'))
        self.assertIn('tap_open_in_app', self.do('happ', trusted=True))
        self.assertNotIn('accept_certificate', self.do('happ', trusted=True))
        self.assertEqual(['tap_download', 'import_file'], self.do('sing-box')[4:6])
        # Only Android opens `vpn://`, on an iPhone the key is pasted.
        key = share.export([tunnel()], 'amneziavpn')
        self.assertIn('tap_open_in_app', self.do('amneziavpn', 'android', export=key))
        self.assertIn('paste_in_app', self.do('amneziavpn', 'ios', export=key))
        first = ios_profile.app_steps('happ')[0]
        self.assertEqual(('https://apps.apple.com/app/id6504287215', 'app_store'), (first['url'], first['shop']))
        # A file from GitHub needs a permission that a store does not.
        self.assertEqual(['install', 'allow_unknown_app', 'scan'], self.do('v2rayng', 'android')[:3])
        self.assertEqual('google_play', ios_profile.app_steps('hiddify', 'android')[0]['shop'])
        self.assertNotIn('allow_unknown_app', self.do('hiddify', 'android'))
        for arguments, options, code in ((('v2rayng', 'ios'), {}, 'unsupported_system'),
                                         (('sing-box', 'ios'), {'by': 'qr'}, 'invalid_way')):
            with self.assertRaisesRegex(UnblockError, code):
                ios_profile.app_steps(*arguments, **options)

    def test_profile_steps(self):
        steps = ios_profile.profile_steps('dns')
        self.assertEqual(8, next(step for step in steps if step['do'] == 'open_settings')['within_minutes'])
        self.assertIn('choose_dns', [step['do'] for step in steps])
        self.assertIn('turn_on_vpn', [step['do'] for step in ios_profile.profile_steps('ikev2')])
        json.dumps(steps)
        with self.assertRaisesRegex(UnblockError, 'invalid_kind'):
            ios_profile.profile_steps('x')

    def test_the_store_answers_by_exact_number(self):
        asked = []

        def fetch(url):
            asked.append(url)
            # A look-alike with the same name has another number.
            return json.dumps({'results': [{'trackId': 6472431552, 'trackName': 'Karing'},
                                           {'trackId': 1, 'trackName': 'Happ'}]}).encode()

        found = ios_profile.store_availability('RU', fetch)
        self.assertEqual((True, False), (found['karing'], found['happ']))
        self.assertNotIn('v2rayng', found)
        self.assertTrue(asked[0].startswith('https://itunes.apple.com/lookup?id=') and asked[0].endswith('&country=ru'))
        rows = ios_profile.recommend([reality(), tunnel()], available=found)
        self.assertEqual([('karing', 1, 1)], [(row['id'], row['count'], row['skipped']) for row in rows])
        self.assertEqual('sing-box', ios_profile._FIRST[0])
        ids = [row['id'] for row in ios_profile.recommend([reality()], 'ios')]
        self.assertLess(ids.index('karing'), ids.index('hiddify'))
        self.assertLess(ids.index('sing-box'), ids.index('clash-mi'))
        self.assertEqual('clash-mi', ios_profile.recommend([reality(), tunnel()], 'ios', available={
            'hiddify': False})[0]['id'])
        for wrong in (lambda url: b'{}', lambda url: b'x', lambda url: (_ for _ in ()).throw(OSError()),
                      lambda url: (_ for _ in ()).throw(http.client.IncompleteRead(b''))):
            with self.assertRaisesRegex(UnblockError, 'store_unavailable'):
                ios_profile.store_availability('ru', wrong)
        with self.assertRaisesRegex(UnblockError, 'invalid_country'):
            ios_profile.store_availability('ru&x=1', fetch)


if __name__ == '__main__':
    unittest.main()
