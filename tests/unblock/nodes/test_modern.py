"""Lossless imports, explicit compatibility boundaries and safe defaults."""
import asyncio
import base64
import json
import tempfile
import unittest
from urllib.parse import quote

from proxy_workbench.unblock.nodes import formats, profile, profile_singbox, public_nodes
from proxy_workbench.unblock.nodes.links import parse_link, to_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.nodes.options import make
from proxy_workbench.unblock.nodes.store import Store


KEY = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
VLESS = 'vless://u@a.example:443?'
REALITY = VLESS + 'security=reality&pbk=' + KEY
NAIVE = 'naive+https://user:p%40ss%3Aword@a.example:8443?sni=b.example#Test'
GOOD = 'anytls://p@a.example:443#good'


def imported(data):
    return formats.parse(json.dumps(data)).nodes[0]


class Modern(unittest.TestCase):
    def roundtrip(self, node):
        self.assertEqual(parse_link(to_link(node)), node)
        self.assertEqual(imported({'proxies': [node.outbound()]}), node)

    def test_modern_fields_cannot_carry_injected_lines_through_import_or_export(self):
        for raw in (NAIVE.replace('user:', 'user%0d:'), REALITY + '&supportX25519MLKEM768=1&sni=bad%0dhost'):
            with self.subTest(raw=raw), self.assertRaises(UnblockError):
                parse_link(raw)
        node = parse_link(NAIVE)
        node.options['password'] += '\ninvalid'
        with self.assertRaisesRegex(UnblockError, 'unsupported_link'):
            to_link(node)

    def test_naive_links_and_subscription(self):
        for scheme in ('https', 'quic'):
            with self.subTest(scheme):
                raw = NAIVE.replace('https', scheme)
                node = parse_link(raw)
                self.roundtrip(node)
                self.assertEqual((node.kind, node.security, node.over_udp), ('naive', 'tls', scheme == 'quic'))
                self.assertEqual(node.options['password'], 'p@ss:word')
                self.assertNotIn('p@ss', str(node.public()))
                self.assertIn('NaiveProxy', node.public()['method'])
                self.assertEqual(formats.parse(base64.b64encode(raw.encode())).nodes, (node,))
                self.assertEqual(profile.build([node], profile.Options(), mixed_port=7001)['proxies'][0],
                                 node.outbound())
                config = profile_singbox.build([node], profile.Options(), target_114=True).config
                out = next(o for o in config['outbounds'] if o['type'] == 'naive')
                self.assertEqual(out['tls'], {'enabled': True, 'server_name': 'b.example'})
                self.assertEqual(out.get('quic', False), scheme == 'quic')
                self.assertEqual(imported(out), node)
        self.assertEqual(parse_link('naive://u:p@a.example').port, 443)
        self.assertFalse(profile.carries_udp(parse_link(NAIVE)))

    def test_naive_no_cleartext_or_ignored_certificate_settings(self):
        for raw in ('naive+http://u:p@a.example', 'naive+https://u@a.example', 'naive://u:p@a.example/x',
                    'naive://u:p@a.example?insecure=1', 'naive://u:p@a.example?protocol=http',
                    'naive://u:p@a.example?pcs=aa', 'naive://u:p@a.example?extra-headers=X%3A%20x%0D%0AY%3A1'):
            with self.subTest(raw), self.assertRaises(UnblockError):
                parse_link(raw)
        for tls in ({}, {'enabled': True, 'insecure': True}, {'enabled': True, 'certificate_path': '/etc/hosts'}):
            with self.subTest(tls), self.assertRaises(UnblockError):
                imported(dict(type='naive', server='a.example', server_port=443, username='u', password='p', tls=tls))

    def test_naive_stays_out_of_pinned_core_until_selected(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            store.add_text(NAIVE + '\n' + GOOD)
            self.assertEqual([n.kind for n in store.nodes()], ['anytls'])
            self.assertEqual(store.nodes(enabled=False), (parse_link(NAIVE),))
            self.assertEqual(formats.parse(store.export('links', enabled=False).data).nodes, (parse_link(NAIVE),))
        self.assertEqual([n.kind for n in public_nodes._usable(NAIVE + '\n' + GOOD, False)[0]], ['anytls'])
        legacy = profile_singbox.build([parse_link(NAIVE), parse_link(GOOD)], profile.Options())
        self.assertEqual(legacy.skipped[0].code, 'unsupported_version')

    def test_naive_udp_only_when_requested(self):
        for enabled in (False, True):
            node = parse_link(NAIVE.split('#')[0] + '&uot=1&udp=' + str(int(enabled)))
            self.roundtrip(node)
            self.assertEqual(profile.carries_udp(node), enabled)
            config = profile_singbox.build([node], profile.Options(), target_114=True).config
            out = next(o for o in config['outbounds'] if o['type'] == 'naive')
            self.assertEqual('udp_over_tcp' in out, enabled)
            self.assertEqual(profile.carries_udp(imported(out)), enabled)

    def test_explicit_security_never_disappears_during_conversion(self):
        node = parse_link(REALITY + '&support-x25519mlkem768=true')
        for target in (False, True):
            result = profile_singbox.build([node, parse_link(GOOD)], profile.Options(), target_114=target)
            self.assertEqual([s.code for s in result.skipped], ['unsupported_security'])
        for link in (VLESS + 'security=tls&supportX25519MLKEM768=1',
                     REALITY + '&pqv=required&pqv=', REALITY + '&x=1' * 257 + '&pqv=required',
                     'anytls://u@a.example?security=reality&pbk=' + KEY):
            with self.subTest(link[:25]), self.assertRaises(UnblockError):
                parse_link(link)
        # Some providers use sing-box field names with a VLESS encryption string.
        original = parse_link(VLESS + 'encryption=mlkem768x25519plus.native.1rtt.' + KEY)
        mixed = dict(type='vless', server='a.example', server_port=443, uuid='u',
                     encryption=original.options['encryption'])
        self.assertEqual(imported(mixed).options['encryption'], original.options['encryption'])
        with self.assertRaises(UnblockError):
            imported(dict(mixed, encryption='invalid'))

    def test_download_tls_and_reality_must_agree(self):
        base = dict(type='vless', server='a.example', port=443, uuid='u', tls=True, network='xhttp')
        for down in ({'tls': False, 'reality-opts': {'public-key': KEY}},
                     {'reality-opts': {'support-x25519mlkem768': True}},
                     {'server': 'b.example', 'port': False}):
            with self.subTest(down), self.assertRaises(UnblockError):
                make({**base, 'xhttp-opts': {'download-settings': down}})
        checked = make({**base, 'xhttp-opts': {'download-settings': {'server': '[::1]', 'port': '8443'}}})
        self.assertEqual(checked.options['xhttp-opts']['download-settings'], {'server': '::1', 'port': 8443})
        unchecked = make({**base, 'xhttp-opts': {'download-settings': {'skip-cert-verify': True}}})
        self.assertEqual(profile.transport_quality(unchecked), 'unverified')

    def test_xhttp_http3_cannot_carry_reality_in_either_direction(self):
        with self.assertRaisesRegex(UnblockError, 'unsupported_transport'):
            parse_link(REALITY + '&type=xhttp&alpn=h3')
        down = {'security': 'reality', 'realitySettings': {'publicKey': KEY, 'alpn': ['h3']}}
        with self.assertRaisesRegex(UnblockError, 'unsupported_transport'):
            parse_link(VLESS + 'security=tls&type=xhttp&extra=' + quote(json.dumps({'downloadSettings': down})))
        # A separate TLS download can use HTTP/3 while the upload uses REALITY over TCP.
        down = {'security': 'tls', 'tlsSettings': {'alpn': ['h3']}, 'address': 'b.example', 'port': 443}
        node = parse_link(REALITY + '&type=xhttp&extra=' + quote(json.dumps({'downloadSettings': down})))
        self.roundtrip(node)
        self.assertTrue(profile.needs_udp(node))

    def test_bad_nested_settings_cannot_break_the_saved_list(self):
        base = dict(type='vless', server='a.example', port=443, uuid='u', tls=True, network='xhttp')
        for field in ('xhttp-opts', 'shadow-tls-opts', 'reality-opts', 'ech-opts'):
            with self.subTest(field), self.assertRaises(UnblockError):
                Node.build({**base, field: 'wrong'})
        with self.assertRaises(UnblockError):
            Node.build({**base, 'xhttp-opts': {'download-settings': ['wrong']}})

    def test_shadowtls_password_and_legacy_markers(self):
        with self.assertRaises(UnblockError):
            parse_link('ss://aes-128-gcm:p@a.example:443?plugin=shadow-tls%3Bhost=b.example%3Bversion=3')
        bare = parse_link(VLESS + 'security=shadowtls&sni=b.example&shadow-tls-password=p')
        self.assertEqual(profile.transport_quality(bare), 'plain')
        self.assertEqual(bare.public()['warning'], 'not_encrypted')
        self.assertNotIn('ECH', parse_link(REALITY + '&ech=QUJD').public()['method'])
        self.assertNotIn('uTLS', parse_link('ss://aes-128-gcm:p@a.example:443?fp=firefox').public()['method'])

    def test_strict_hop_durations_from_subscriptions(self):
        base = dict(type='hysteria2', server='a.example', server_ports=['443:444'], password='p',
                    hop_interval='10s', hop_interval_max='1m30s', tls={'enabled': True})
        self.assertEqual(imported(base).options['hop-interval'], '10-90')
        for bad in ('-30s', 'junk30s', '30sX', '20.5s', True):
            with self.subTest(bad), self.assertRaises(UnblockError):
                imported(dict(base, hop_interval_max=bad))

    def test_amnezia_sizes_fit_the_core(self):
        for bad in ('s1=65535', 's2=65534', 'jmax=65535', 'j1=%3Cr%201001%3E', 'i1=%3Cr%2010%3Ebad'):
            with self.subTest(bad), self.assertRaises(UnblockError):
                parse_link(f'wg://{KEY}@a.example:443?publickey={KEY}&address=10.0.0.2&{bad}')

    def test_reality_hybrid_upload_and_download(self):
        reality = {'publicKey': KEY, 'shortId': '12', 'supportX25519MLKEM768': True, 'serverName': 'b.example'}
        stream = {'network': 'xhttp', 'security': 'reality', 'realitySettings': reality,
                  'xhttpSettings': {'mode': 'stream-up', 'downloadSettings': {
                      'network': 'xhttp', 'address': 'b.example', 'port': 8443, 'security': 'reality',
                      'realitySettings': reality, 'xhttpSettings': {'path': '/d'}}}}
        node = imported({'protocol': 'vless', 'settings': {'address': 'a.example', 'port': 443, 'id': 'u'},
                         'streamSettings': stream})
        for o in (node.options, node.options['xhttp-opts']['download-settings']):
            self.assertTrue(o['reality-opts']['support-x25519mlkem768'])
        self.assertIn('X25519MLKEM768', node.public()['method'])
        self.assertIn('stream-up', node.public()['method'])
        self.roundtrip(node)
        self.assertTrue(parse_link(REALITY + '&supportX25519MLKEM768=1').options['reality-opts']['support-x25519mlkem768'])

    def test_mldsa_verification_never_disappears(self):
        for key in ('pqv', 'mldsa65Verify', 'mldsa65-verify', 'ml_dsa_65_verify'):
            with self.subTest(key), self.assertRaisesRegex(UnblockError, 'unsupported_security'):
                parse_link(REALITY + '&' + key + '=required')
        for record in (
                {'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': 'u',
                 'reality-opts': {'public-key': KEY, 'mldsa65-verify': 'required'}},
                {'type': 'vless', 'server': 'a.example', 'server_port': 443, 'uuid': 'u',
                 'tls': {'enabled': True, 'reality': {'enabled': True, 'public_key': KEY, 'mldsa65_verify': 'required'}}},
                {'protocol': 'vless', 'settings': {'address': 'a.example', 'port': 443, 'id': 'u'},
                 'streamSettings': {'security': 'reality', 'realitySettings': {'password': KEY, 'mldsa65Verify': 'x'}}}):
            with self.subTest(record), self.assertRaises(UnblockError) as problem:
                imported(record)
            self.assertEqual(problem.exception.detail, 'unsupported_security')

    def test_xhttp_download_is_a_second_endpoint(self):
        for change in ({'address': 'a/b'}, {'address': False}, {'address': {'from': 1, 'to': 2}},
                       {'port': 65536}, {'port': 0}, {'security': 'broken'},
                       {'network': 'ws'}, {'security': 'reality', 'realitySettings': {
                           'password': KEY, 'mldsa65Verify': 'required'}}):
            extra = quote(json.dumps({'downloadSettings': {'address': 'b.example', 'port': 443, **change}}))
            with self.subTest(change), self.assertRaises(UnblockError):
                parse_link(VLESS + 'type=xhttp&extra=' + extra)
        node = parse_link(REALITY + '&type=xhttp&extra=' + quote(json.dumps({
            'downloadSettings': {'address': 'b.example', 'security': 'none'}})))
        self.assertFalse(profile.encrypted(node))
        self.assertEqual(profile.transport_quality(node), 'plain')
        self.assertEqual(node.public()['warning'], 'not_encrypted')

    def test_shadowtls_v3_native(self):
        for kind in ('vless', 'vmess', 'trojan', 'anytls'):
            with self.subTest(kind):
                node = parse_link(f'{kind}://u@a.example:443?security=shadowtls&sni=b.example&shadow-tls-version=3'
                                  '&shadow-tls-password=outer%26secret&fp=firefox')
                self.roundtrip(node)
                self.assertIn('ShadowTLS v3', node.public()['method'])
                self.assertNotIn('outer', str(node.public()))
                self.assertEqual(node.options['shadow-tls-opts'], {'password': 'outer&secret', 'version': 3})
                result = profile_singbox.build([node, parse_link(GOOD)], profile.Options())
                self.assertEqual(result.skipped[0].code, 'unsupported_plugin')
        for change in ({'tls': False}, {'reality-opts': {'public-key': KEY}}, {'shadow-tls-opts': {'version': 3}},
                       {'shadow-tls-opts': {'version': 9, 'password': 'x'}}):
            with self.subTest(change), self.assertRaises(UnblockError):
                make({'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': 'u', 'tls': True,
                      'shadow-tls-opts': {'version': 3, 'password': 'p'}, **change})

    def test_shadowtls_detour_preserves_cert_policy(self):
        node = parse_link('ss://aes-128-gcm:p@a.example:443?plugin=shadow-tls%3Bhost=b.example%3Bpassword=q'
                          '%3Bversion=3%3Bskip-cert-verify=1&fp=firefox&udp=0')
        config = profile_singbox.build([node], profile.Options()).config
        self.assertEqual(imported(config), node)
        self.assertIn('ShadowTLS v3', node.public()['method'])
        for out in config['outbounds']:
            if out['type'] == 'shadowtls':
                out['tls']['certificate_public_key_sha256'] = ['unavailable']
        with self.assertRaises(UnblockError):
            imported(config)

    def test_gecko_hop_range_and_ech_for_sing_box_114(self):
        node = parse_link('hy2://p@a.example:443?mport=443,8443-8444&hop-interval=15-30&obfs=gecko'
                          '&obfs-password=o&obfs-min-packet-size=600&obfs-max-packet-size=1100'
                          '&ech=cover.example%2Bhttps%3A%2F%2F1.1.1.1%2Fdns-query')
        config = profile_singbox.build([node], profile.Options(), target_114=True).config
        out = next(o for o in config['outbounds'] if o['type'] == 'hysteria2')
        self.assertEqual((out['hop_interval'], out['hop_interval_max']), ('15s', '30s'))
        self.assertEqual(out['tls']['ech']['query_server_name'], 'cover.example')
        self.assertEqual(out['obfs']['max_packet_size'], 1100)
        back = imported(out)
        self.assertEqual(back.options['hop-interval'], '15-30')
        self.assertIn('Gecko', back.public()['method'])
        self.roundtrip(back)
        for interval in ('30-10', 's1s0', '0', '3s0'):
            with self.subTest(interval), self.assertRaises(UnblockError):
                parse_link('hy2://p@a.example:443?mport=443,444&hop-interval=' + interval)

    def test_old_ciphers_and_plain_nodes_require_selection(self):
        raw = ['ss://rc4-md5:p@a.example:443', 'vmess://u@b.example:443?aid=8&security=tls',
               'ss://none:p@c.example:443', 'vless://u@d.example:443']
        nodes = [parse_link(link) for link in raw]
        self.assertEqual([n.public()['warning'] for n in nodes],
                         ['rc4', 'legacy_vmess', 'not_encrypted', 'not_encrypted'])
        for node in nodes:
            self.roundtrip(node)
        self.assertEqual(public_nodes._usable('\n'.join(raw), False)[0], [])
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            store.add_text('\n'.join([*raw, GOOD]))
            self.assertEqual([n.kind for n in store.nodes()], ['anytls'])
            store.enable(nodes[0].key)
            self.assertIn(nodes[0], Store(folder).nodes())
            store.enable(nodes[0].key, enabled=False)
            self.assertEqual([n.kind for n in store.nodes()], ['anytls'])

    def test_subscription_updates_preserve_the_persons_choice(self):
        rc4 = 'ss://rc4-md5:p@old.example:443'
        raw = base64.b64encode('\n'.join((rc4, NAIVE, GOOD, REALITY + '&pqv=required')).encode())
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            store.add_subscription('https://sub.example/list')
            self.assertEqual(asyncio.run(store.refresh(lambda url: raw))[0].total, 3)
            self.assertEqual(store.nodes(), (parse_link(GOOD),))
            store.enable(parse_link(rc4).key)
            store.enable(parse_link(GOOD).key, enabled=False)
            reopened = Store(folder)
            self.assertEqual(asyncio.run(reopened.refresh(lambda url: raw))[0].total, 3)
            self.assertEqual(reopened.nodes(), (parse_link(rc4),))
            for kind in ('links', 'base64', 'mihomo'):
                saved = reopened.export(kind, enabled=None)
                self.assertEqual((saved.count, saved.skipped), (3, ()))
                self.assertEqual(formats.parse(saved.data).nodes, reopened.nodes(enabled=None))

    def test_awg_and_tuic_names(self):
        for alias, extra, version in (('awg', 'j1=%3Cb%200x01%3E&itime=5', '1.5'),
                                      ('amneziawg', 'h1=8-20&s4=4', '2.0')):
            node = parse_link(f'{alias}://{KEY}@a.example:443?publickey={KEY}&address=10.0.0.2&{extra}')
            self.roundtrip(node)
            self.assertIn('AmneziaWG ' + version, node.public()['method'])
        for bad in ('h1=8-4', 'h2=4294967296', 'jmin=100&jmax=9', 'h1=1-9&h2=8-10'):
            with self.assertRaises(UnblockError):
                parse_link(f'wg://{KEY}@a.example:443?publickey={KEY}&address=10.0.0.2&{bad}')
        tuic = parse_link('tuic://11111111-2222-3333-4444-555555555555:p@a.example')
        self.assertIn('TUIC v5', tuic.public()['method'])
