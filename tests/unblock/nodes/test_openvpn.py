"""Client files of OpenVPN, and the three newest kinds of servers in Clash files and links."""
import base64
import datetime
import json
import os
import re
import unittest

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from proxy_workbench.unblock.nodes import formats, links, openvpn, options, profile
from proxy_workbench.unblock.nodes.model import IMPORT_FIELDS, Node, SECRETS, UnblockError

NOW = datetime.datetime.now(datetime.timezone.utc)
PEM = serialization.Encoding.PEM
PLAIN = serialization.NoEncryption()


def certificate(name, issuer=None, signer=None, days=30, organization=None):
    key = ec.generate_private_key(ec.SECP256R1())
    title = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)] + (
        [x509.NameAttribute(NameOID.ORGANIZATION_NAME, organization)] if organization else []))
    made = (x509.CertificateBuilder().subject_name(title).issuer_name(issuer.subject if issuer else title)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(NOW - datetime.timedelta(days=400)).not_valid_after(NOW + datetime.timedelta(days=days))
            .add_extension(x509.BasicConstraints(ca=not issuer, path_length=None), True).sign(signer or key, hashes.SHA256()))
    return made.public_bytes(PEM).decode(), key, made


def private(key, password=None):
    lock = serialization.BestAvailableEncryption(password) if password else PLAIN
    return key.private_bytes(PEM, serialization.PrivateFormat.PKCS8, lock).decode()


CA, CA_KEY, CA_CERT = certificate('Example CA')
CERT, KEY, _ = certificate('person', CA_CERT, CA_KEY)
STATIC = '-----BEGIN OpenVPN Static key V1-----\n' + '\n'.join(os.urandom(16).hex() for _ in range(16)) + (
    '\n-----END OpenVPN Static key V1-----')
V2 = '-----BEGIN OpenVPN tls-crypt-v2 client key-----\n' + base64.encodebytes(os.urandom(300)).decode() + (
    '-----END OpenVPN tls-crypt-v2 client key-----')


def block(name, text):
    return f'<{name}>\n{text.strip()}\n</{name}>\n'


HEAD = 'client\ndev tun\nproto udp\nremote vpn.example.com 1194\nresolv-retry infinite\nnobind\npersist-key\nverb 3\n'
FILE = HEAD + 'remote-cert-tls server\ncipher AES-256-GCM\n' + block('ca', CA) + block('cert', CERT) + block('key', private(KEY))
LOGIN = HEAD + 'auth-user-pass\n' + block('ca', CA)


class Reading(unittest.TestCase):
    def refused(self, text, code, detail=None, **files):
        with self.assertRaises(UnblockError) as caught:
            openvpn.read(text, files.get('files'))
        self.assertEqual((caught.exception.code, caught.exception.detail), (code, detail), text[-120:])

    def test_a_file_becomes_an_outbound_of_the_core(self):
        found = formats.parse(FILE)
        self.assertEqual((found.kind, found.skipped, len(found.nodes)), ('openvpn', (), 1))
        node = found.nodes[0]
        self.assertEqual((node.kind, node.server, node.port, node.transport, node.over_udp, node.source),
                         ('openvpn', 'vpn.example.com', 1194, 'udp', True, 'personal'))
        plain = {key: value for key, value in node.options.items() if '-----' not in str(value)}
        self.assertEqual(plain, {
            'type': 'openvpn', 'server': 'vpn.example.com', 'port': 1194, 'proto': 'udp', 'auth': 'SHA1',
            'cipher': 'AES-256-GCM', 'data-ciphers': [*openvpn.AEAD], 'mtu': 1400, 'ping': 10, 'ping-restart': 120,
            'handshake-timeout': 30, 'udp': True})
        # The program keeps keys in one spelling, so the same file is the same server.
        again = formats.parse(FILE.replace('\n', '\r\n').replace(CERT.strip(), 'Certificate:\n  Data: text\n' + CERT.strip()))
        self.assertEqual(again.nodes[0].key, node.key)

    def test_saved_and_public_forms_hold_no_secrets(self):
        node = formats.parse(FILE + block('tls-auth', STATIC) + 'key-direction 1\n').nodes[0]
        shown = json.dumps(node.public()) + repr(node)
        for secret in (KEY, STATIC.split('\n')[1]):
            self.assertNotIn(secret if type(secret) is str else private(secret).split('\n')[1], shown)
        self.assertLessEqual({'key', 'cert', 'tls-auth', 'tls-crypt', 'tls-crypt-v2', 'password'}, SECRETS)
        self.assertEqual(Node.build(json.loads(json.dumps(node.options)), node.name), node)
        with self.assertRaises(UnblockError):       # Never a link that lost its keys.
            links.to_link(node)

    def test_several_places_and_connection_parts(self):
        text = FILE.replace('remote vpn.example.com 1194\n', 'port 1195\nremote one.example\nremote two.example 443 tcp-client\n'
                            'remote two.example 443 tcp4\n<connection>\nremote 192.0.2.7 80\nproto tcp\n</connection>\n')
        found = openvpn.read(text)
        self.assertEqual([tuple(item) for item in found.remotes], [
            ('one.example', 1195, 'udp'), ('two.example', 443, 'tcp'), ('192.0.2.7', 80, 'tcp')])
        nodes = openvpn.build(found, 'Office')
        self.assertEqual([node.name for node in nodes], [
            'Office (one.example:1195 UDP)', 'Office (two.example:443 TCP)', 'Office (192.0.2.7:80 TCP)'])
        # One account cannot be used twice at once: the server throws out the first connection.
        self.assertEqual(len({profile.single_key(node) for node in nodes}), 1)
        self.assertTrue(profile._no_core_check(profile.plan(nodes, profile.Options()), profile.Options()))
        many = ''.join(f'remote 192.0.2.{number} 1194\n' for number in range(1, 60))
        found = openvpn.read(FILE.replace('remote vpn.example.com 1194\n', many))
        self.assertEqual((len(found.remotes), found.notes), (openvpn.MAX_REMOTES, ('many_servers',)))

    def test_every_protection_of_the_first_packets(self):
        for name, body in (('tls-auth', STATIC), ('tls-crypt', STATIC), ('tls-crypt-v2', V2)):
            commented = body.replace('V1-----\n', 'V1-----\n', 1) if name == 'tls-crypt-v2' else '#\n# 2048 bit key\n#\n' + body
            node = formats.parse(FILE + block(name, commented)).nodes[0]
            self.assertTrue(node.options[name].startswith('-----BEGIN OpenVPN '), name)
            self.refused(FILE + block(name, body.replace(body.split('\n')[2], 'x')), 'ovpn_tls_key')
        self.assertNotIn('key-direction', openvpn.read(FILE + block('tls-auth', STATIC)).options)
        for line in ('key-direction 1\n', 'tls-auth [inline] 1\n'):
            self.assertEqual(openvpn.read(FILE + line + block('tls-auth', STATIC)).options['key-direction'], '1')
        self.refused(FILE + block('tls-auth', STATIC) + block('tls-crypt', STATIC), 'ovpn_setting', 'tls-crypt')

    def test_a_login_is_asked_for_and_never_guessed(self):
        found = openvpn.read(LOGIN)
        self.assertEqual((found.login, found.key_password), (True, False))
        for given in ({}, {'username': 'me'}, {'password': 'x'}, {'username': ' ', 'password': 'x'}):
            with self.assertRaises(UnblockError) as caught:
                openvpn.build(found, **given)
            self.assertEqual(caught.exception.code, 'ovpn_login')
        node, = openvpn.build(found, 'Uni', username=' me ', password=' two words ')
        self.assertEqual((node.name, node.options['username'], node.options['password']), ('Uni', 'me', ' two words '))
        inline = openvpn.read(HEAD + block('ca', CA) + block('auth-user-pass', 'me\nsecret'))
        self.assertEqual((inline.login, inline.options['username'], inline.options['password']), (False, 'me', 'secret'))
        inline_then_ref = openvpn.read(HEAD + block('ca', CA) + block('auth-user-pass', 'me\nsecret') + 'auth-user-pass [inline]\n')
        self.assertEqual((inline_then_ref.login, inline_then_ref.options['username'], inline_then_ref.options['password']),
                         (False, 'me', 'secret'))
        # Text that was pasted has no place for a password.
        with self.assertRaises(UnblockError) as caught:
            formats.parse(LOGIN)
        self.assertEqual((caught.exception.code, caught.exception.detail), ('nothing_recognized', 'ovpn_login'))
        self.refused(HEAD + block('ca', CA), 'ovpn_login')

    def test_a_locked_key_is_opened_with_its_password(self):
        found = openvpn.read(FILE.replace(private(KEY), private(KEY, b'word')))
        self.assertTrue(found.key_password)
        for wrong in ('', 'other'):
            with self.assertRaises(UnblockError) as caught:
                openvpn.build(found, key_password=wrong)
            self.assertEqual(caught.exception.code, 'ovpn_key_password')
        node, = openvpn.build(found, key_password='word')
        self.assertEqual(node.options['key'], private(KEY).strip())
        # A comment saying UNENCRYPTED must not trigger a password prompt.
        commented = openvpn.read(FILE.replace('<key>\n', '<key>\n# UNENCRYPTED key\n'))
        self.assertFalse(commented.key_password)
        # An expired leaf cert before a valid CA must be refused before asking for a key password.
        old, old_key, old_made = certificate('old-leaf', CA_CERT, CA_KEY, days=-3)
        old_day = old_made.not_valid_after_utc.date().isoformat()
        expired_locked = (HEAD + block('ca', CA) + block('cert', old + CA)
                          + block('key', private(old_key, b'word')))
        self.refused(expired_locked, 'ovpn_certificate_expired', old_day)

    def test_files_chosen_together(self):
        text = HEAD + 'ca keys/ca.crt\ncert C:\\\\vpn\\\\me.crt\nkey "me.key"\ntls-auth ta.key 1\n'
        for missing, detail in ((('ca.crt',), 'ca'), (('me.crt',), 'cert'), (('ta.key',), 'tls-auth')):
            files = {'ca.crt': CA, 'Me.crt': CERT, 'me.key': private(KEY), 'ta.key': STATIC}
            files = {name: body for name, body in files.items() if name.lower() not in missing}
            self.refused(text, 'ovpn_files', detail, files=files)
        found = openvpn.read(text, files={'ca.crt': CA, 'Me.crt': CERT, 'me.key': private(KEY), 'ta.key': STATIC})
        self.assertEqual((found.options['key-direction'], len(openvpn.build(found))), ('1', 1))

    def test_what_starts_programs_or_cannot_work_is_refused(self):
        for line in ('up /etc/openvpn/up.sh', 'down x', '--up x', 'route-up "a b"', 'plugin x.so', 'tls-verify x', 'ipchange x',
                     'auth-user-pass-verify x via-env', 'up-delay\nup x', 'setenv opt up x'):
            self.refused(FILE + line + '\n', 'ovpn_script')
        self.refused(FILE.replace('verb 3\n', '<connection>\nremote a.example\nup x\n</connection>\n'), 'ovpn_script')
        for text, code, detail in (
                ('secret static.key', 'ovpn_static_key', None), (block('secret', STATIC), 'ovpn_static_key', None),
                ('dev tap', 'ovpn_tap', None), ('dev-type tap', 'ovpn_tap', None), ('dev tap0', 'ovpn_tap', None),
                ('server 10.8.0.0 255.255.255.0', 'ovpn_server_file', None), ('mode server', 'ovpn_server_file', None),
                ('pkcs12 me.p12', 'ovpn_key_elsewhere', None), ('cryptoapicert "SUBJ:me"', 'ovpn_key_elsewhere', None),
                ('http-proxy 192.0.2.1 8080', 'ovpn_through_proxy', None), ('socks-proxy 192.0.2.1', 'ovpn_through_proxy', None),
                ('static-challenge "Code" 1', 'ovpn_code', None), ('fragment 1300', 'ovpn_setting', 'fragment'),
                ('scramble obfuscate x', 'ovpn_setting', 'scramble'), ('compress lz4-v2', 'ovpn_setting', 'compress'),
                ('compress', 'ovpn_setting', 'compress'), ('auth none', 'ovpn_setting', 'auth'),
                ('cipher none', 'unsupported_cipher', None), ('proto udp-server', 'ovpn_setting', 'proto'),
                ('unheard-of 1', 'ovpn_setting', None), (block('unheard-of', 'x'), 'ovpn_setting', None),
                ('verb "3', 'ovpn_damaged', None), ('<ca>\nx', 'ovpn_damaged', None)):
            self.refused(FILE + text + '\n', code, detail)
        self.assertEqual(len(openvpn.build(openvpn.read(FILE + 'setenv opt unheard-of 1\nscript-security 2\n'))), 1)

    def test_what_is_no_client_file(self):
        self.refused('', 'empty_file')
        self.refused('hello', 'ovpn_not_file')
        self.refused(FILE.replace('remote vpn.example.com 1194\n', ''), 'ovpn_no_remote')
        self.refused('x' * (openvpn.MAX_FILE + 1), 'file_too_large')
        self.refused('port 1194\nserver 10.8.0.0 255.255.255.0\nca ca.crt\n', 'ovpn_server_file')
        self.refused(FILE.replace('vpn.example.com', 'bad host$'), 'ovpn_setting', 'proto')
        self.refused(FILE.replace('vpn.example.com 1194', 'vpn.example.com 99999'), 'invalid_port')
        for blank in ('YOUR_SERVER_IP', 'your-server', 'my-server-1', '<address>'):
            self.refused(FILE.replace('vpn.example.com', blank), 'ovpn_no_remote')
        self.assertEqual(openvpn.read(FILE.replace('vpn.example.com', 'myserver.example.org')).remotes[0].host, 'myserver.example.org')

    def test_files_of_well_known_servers(self):
        # Words of a home station, of OpenVPN Access Server and of a provider, without their addresses and keys.
        synology = 'dev tun\ntls-client\n\nremote nas.example.org 1194\n\n# The "float" tells OpenVPN\n#float\npull\nproto udp\n' \
                   'script-security 2\nreneg-sec 0\ncipher AES-256-CBC\ndata-ciphers "AES-256-CBC"\nauth SHA512\nauth-user-pass\n'
        access = 'setenv FORWARD_COMPATIBLE 1\nclient\nserver-poll-timeout 4\nnobind\nremote a.example 1194 udp\nremote a.example 443 tcp\n' \
                 'remote a.example 1194 udp\ndev tun\ndev-type tun\nremote-cert-tls server\ntls-version-min 1.2\nreneg-sec 604800\n' \
                 'sndbuf 0\nrcvbuf 0\nauth-user-pass\ncomp-lzo no\nverb 3\nsetenv PUSH_PEER_INFO\nkey-direction 1\n' + block('tls-auth', STATIC)
        provider = 'client\ndev tun\nproto udp\nremote 192.0.2.9 51820\nremote 192.0.2.9 80\nremote-random\nresolv-retry infinite\nnobind\n' \
                   'cipher AES-256-GCM\nsetenv CLIENT_CERT 0\ntun-mtu 1500\nmssfix 0\npersist-key\npersist-tun\nreneg-sec 0\n' \
                   'remote-cert-tls server\nauth-user-pass\n' + block('tls-crypt', STATIC)
        for text, places, cipher in ((synology, 1, 'AES-256-CBC'), (access, 2, 'AES-256-GCM'), (provider, 2, 'AES-256-GCM')):
            file = openvpn.read(text + block('ca', CA))
            self.assertEqual((len(file.remotes), file.options['cipher'], file.login, file.inside), (places, cipher, True, False))
            self.assertEqual(len(openvpn.build(file, username='a', password='b')), places)
        self.refused(provider + block('ca', CA) + 'up /etc/openvpn/update-resolv-conf\n', 'ovpn_script')
        # Lines that were usual in files of 2.3 and 2.4, and that change nothing for the core.
        old = openvpn.read(FILE + 'tun-ipv6\nncp-disable\ncomp-lzo\ncomp-noadapt\npause-exit\n')
        self.assertEqual((old.options['comp-lzo'], len(openvpn.build(old))), ('yes', 1))

    def test_a_key_for_one_place_only_is_not_lost_in_silence(self):
        part = '<connection>\nremote b.example 443 tcp\nconnect-timeout 5\n{}</connection>\n'
        self.assertEqual(len(openvpn.read(FILE + part.format('setenv opt unheard-of 1\n')).remotes), 2)
        self.refused(FILE + part.format(block('tls-crypt', STATIC)), 'ovpn_setting', 'tls-crypt')
        self.refused(FILE + part.format('key-direction 1\n'), 'ovpn_setting', 'key-direction')
        self.refused(FILE + part.format('unheard-of 1\n'), 'ovpn_setting')
        self.refused(FILE + part.format('mode server\n'), 'ovpn_server_file')
        self.refused(FILE + part.format('port\n'), 'ovpn_setting', 'port')
        noted = openvpn.read(FILE + part.format('verify-x509-name server name\n'))
        self.assertIn('name_not_checked', noted.notes)

    def test_damaged_and_finished_certificates(self):
        self.refused(FILE.replace(CA.split('\n')[3], 'AAAA'), 'ovpn_certificate')
        other, other_key, _ = certificate('somebody', CA_CERT, CA_KEY)
        self.refused(FILE.replace(CERT, other), 'ovpn_key')
        self.refused(FILE.replace(block('key', private(KEY)), ''), 'ovpn_files', 'key')
        old, old_key, made = certificate('old', CA_CERT, CA_KEY, days=-3)
        day = made.not_valid_after_utc.date().isoformat()
        self.refused(FILE.replace(CERT, old).replace(private(KEY), private(old_key)), 'ovpn_certificate_expired', day)
        self.refused(HEAD + block('cert', CERT) + block('key', private(KEY)), 'ovpn_files', 'ca')

    def test_ciphers_and_packets(self):
        def of(*lines):
            return openvpn.read(FILE.replace('cipher AES-256-GCM\n', '') + ''.join(line + '\n' for line in lines))
        self.assertEqual(of().options['cipher'], 'AES-256-GCM')
        old = of('cipher BF-CBC')
        self.assertEqual((old.options['data-ciphers'], old.notes), ([*openvpn.AEAD], ('old_cipher',)))
        # A server that names no cipher takes the announced one, and that is the first.
        self.assertEqual(of('cipher AES-128-CBC').options['data-ciphers'], ['AES-128-CBC', *openvpn.AEAD])
        self.assertEqual(of('cipher AES-128-CBC').options['cipher'], 'AES-128-CBC')
        self.assertEqual(of('data-ciphers AES-128-GCM:?CHACHA20-POLY1305:X', 'data-ciphers-fallback AES-256-CBC').options[
            'data-ciphers'], ['AES-256-CBC', 'AES-128-GCM', 'CHACHA20-POLY1305'])
        self.assertEqual(of('data-ciphers DEFAULT').options['data-ciphers'], [*openvpn.AEAD])      # The word of OpenVPN 2.7.
        self.assertEqual(of('data-ciphers DEFAULT:AES-256-CBC').options['data-ciphers'], [*openvpn.AEAD, 'AES-256-CBC'])
        self.refused(FILE.replace('cipher AES-256-GCM\n', '') + 'data-ciphers-fallback none\n', 'unsupported_cipher')
        old_fb = of('data-ciphers-fallback BF-CBC')
        self.assertIn('old_cipher', old_fb.notes)
        for line in ('comp-lzo', 'comp-lzo no', 'comp-lzo adaptive', 'compress lzo'):       # All of them add the same byte.
            self.assertEqual(of(line).options['comp-lzo'], 'yes', line)
        self.assertNotIn('comp-lzo', of('compress stub-v2').options)
        self.assertEqual([of(f'tun-mtu {size}').options['mtu'] for size in (1500, 1300, 100)], [1400, 1300, 576])
        self.assertEqual({key: of('keepalive 15 45').options[key] for key in ('ping', 'ping-restart')}, {'ping': 15, 'ping-restart': 45})
        self.assertEqual(of('auth RSA-SHA512').options['auth'], 'SHA512')

    def test_names_dns_and_notes(self):
        text = '# OVPN_ACCESS_SERVER_FRIENDLY_NAME=My work\n' + FILE
        self.assertEqual(openvpn.read(text).title, 'My work')
        found = openvpn.read(FILE + 'dhcp-option DNS 10.0.0.53\ndhcp-option DNS bad\ndhcp-option DOMAIN corp.example\n'
                             'route 10.0.0.0 255.0.0.0\nverify-x509-name server name\n')
        self.assertEqual((found.options['dns'], found.options['remote-dns-resolve']), (['10.0.0.53'], True))
        self.assertEqual((found.inside, found.notes), (True, ('name_not_checked',)))
        self.assertFalse(openvpn.read(FILE + 'route 10.0.0.0 255.0.0.0\nredirect-gateway def1\n').inside)

    def test_a_public_authority_proves_nothing(self):
        self.assertTrue(profile.proven(formats.parse(FILE).nodes[0]))
        public, key, made = certificate('Root X1', organization='Internet Security Research Group')
        found = openvpn.read(LOGIN.replace(CA, public))
        self.assertEqual(found.notes, ('name_not_checked',))
        node, = openvpn.build(found, username='vpn', password='vpn')
        self.assertFalse(profile.proven(node))
        self.assertEqual(profile.transport_quality(node), 'unverified')

    def test_amnezia_and_strangers(self):
        body = {'description': 'Home', 'containers': [
            {'container': 'amnezia-openvpn', 'openvpn': {'last_config': json.dumps({'config': FILE})}},
            {'container': 'amnezia-openvpn-cloak', 'openvpn': {'last_config': json.dumps({'config': FILE})}, 'cloak': {}},
            {'container': 'amnezia-ipsec', 'ikev2': {'last_config': json.dumps({'cert': 'x'})}}]}
        key = 'vpn://' + base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip('=')
        found = formats.parse(key)
        self.assertEqual([(node.name, node.kind) for node in found.nodes], [('Home openvpn', 'openvpn')])
        self.assertEqual([skip.code for skip in found.skipped], ['unsupported_type'] * 2)
        for text in (FILE, json.dumps({'proxies': [formats.parse(FILE).nodes[0].outbound()]})):
            self.assertEqual(len(formats.parse(text).nodes), 1)
            with self.assertRaises(UnblockError):
                formats.parse(text, source='public')

    def test_dns_of_the_tunnel_goes_through_the_tunnel(self):
        node = formats.parse(FILE).nodes[0]
        document = profile.build([node], profile.Options(), mixed_port=1080)
        row, = [item for item in document['proxies'] if item['type'] == 'openvpn']
        self.assertTrue(row['remote-dns-resolve'] and row['dns'] and row['udp'])
        self.assertTrue(profile.carries_udp(node) and profile.needs_udp(node))
        self.assertFalse(profile.fragmentable(node))

    def test_dns_field_rejects_untrusted_entries(self):
        base_opts = formats.parse(FILE).nodes[0].options
        good = dict(base_opts, **{'remote-dns-resolve': True, 'dns': ['1.1.1.1', 'https://1.1.1.1/dns-query']})
        openvpn.check(dict(good))
        for bad_dns in (['1.1.1.1#DIRECT'], ['dhcp://en0'], ['not a dns server /etc/passwd']):
            with self.subTest(dns=bad_dns), self.assertRaises(UnblockError) as caught:
                openvpn.check(dict(base_opts, **{'remote-dns-resolve': True, 'dns': bad_dns}))
            self.assertEqual((caught.exception.code, caught.exception.detail), ('invalid_field', 'dns'))


def field(tag, value):
    value = value.encode() if type(value) is str else value
    size = bytes([len(value)]) if len(value) < 64 else (len(value) | 1 << 14).to_bytes(2, 'big')
    return bytes([tag]) + size + value


def trust(*fields):
    return 'tt://?' + base64.urlsafe_b64encode(b''.join(field(*item) for item in fields)).decode().rstrip('=')


TRUST = [(1, 'vpn.example.com'), (2, '192.0.2.4:443'), (5, 'premium'), (6, 'pass:word')]


class Newest(unittest.TestCase):
    def test_a_link_of_trusttunnel(self):
        nodes = formats.parse('look: ' + trust(*TRUST, (2, '[2001:db8::1]:8443'), (3, 'example.org'), (12, 'My server'),
                                               (99 - 60, b'later'))).nodes
        self.assertEqual([(node.name, node.server, node.port) for node in nodes],
                         [('My server', '192.0.2.4', 443), ('My server (2)', '2001:db8::1', 8443)])
        self.assertEqual({key: nodes[0].options[key] for key in ('username', 'password', 'sni', 'name-cert-verify', 'udp')},
                         dict(username='premium', password='pass:word', sni='example.org', udp=True,
                              **{'name-cert-verify': 'vpn.example.com'}))
        self.assertTrue(profile.proven(nodes[0]))
        for node in nodes:
            self.assertEqual(links.parse_link(links.to_link(node)), node)
        quic, = links.parse_links(trust(*TRUST, (9, b'\2'), (16, b'\3')))
        self.assertEqual((quic.options['quic'], quic.over_udp), (True, True))

    def test_certificates_of_a_link(self):
        der = CA_CERT.public_bytes(serialization.Encoding.DER)
        node = links.parse_link(trust(*TRUST, (8, der)))
        self.assertEqual(node.options['fingerprint'], CA_CERT.fingerprint(hashes.SHA256()).hex())
        node = links.parse_link(trust(*TRUST, (8, der), (7, b'\1')))
        self.assertNotIn('fingerprint', node.options)
        self.assertFalse(profile.proven(node))
        with self.assertRaises(UnblockError):
            links.parse_link(trust(*TRUST, (8, der[:-4])))

    def test_links_that_cannot_work(self):
        for fields, code in ((TRUST[:3], 'invalid_credentials'), ([(14, 'https://a.example/x')], 'subscription_link'),
                             ([*TRUST, (0, b'\3')], 'unsupported_version'), ([*TRUST, (11, 'aabb')], 'unsupported_field'),
                             ([*TRUST, (15, 'aabb')], 'unsupported_field'), ([*TRUST, (16, b'\x20')], 'invalid_link'),
                             ([*TRUST, (9, b'\7')], 'unsupported_protocol')):
            with self.assertRaises(UnblockError) as caught:
                links.parse_link(trust(*fields))
            self.assertEqual(caught.exception.code, code)
        for text in ('tt://', 'tt://?', 'tt://?AQ', 'tt://?!!!!'):
            with self.assertRaises(UnblockError):
                links.parse_link(text)
        # Indefinite-length DER certificate and multi-byte hello must be refused.
        with self.assertRaises(UnblockError):
            links.parse_link(trust(*TRUST, (8, b'\x30\x80' + b'\x00' * 128)))
        with self.assertRaises(UnblockError):
            links.parse_link(trust(*TRUST, (16, b'\x01\x02')))

    def clash(self, **values):
        return formats.parse(json.dumps({'proxies': [{'name': 'x', 'server': '192.0.2.1', 'port': 443, **values}]})).nodes[0]

    def refused(self, **values):
        with self.assertRaises(UnblockError) as caught:
            self.clash(**values)
        return caught.exception.detail

    def test_the_new_kinds_in_a_clash_file(self):
        node = self.clash(type='shadowquic', username='u', password='p', udp=True, **{'quic-versions': ['1', 'rfc-9369'], 'up': '50 Mbps'})
        self.assertEqual(node.options['quic-versions'], ['v1', 'v2'])
        self.assertTrue(node.over_udp and profile.carries_udp(node) and profile.proven(node))
        node = self.clash(type='trusttunnel', username='u', password='p', **{'skip-cert-verify': True})
        self.assertFalse(profile.proven(node))
        node = self.clash(type='sudoku', key='abc', **{
            'padding-rate': 0.05, 'enable-pure-downlink': False, 'http-mask': False, 'custom-tables': ['xpxvvpvv']})
        self.assertEqual((node.options['padding-rate'], node.options['enable-pure-downlink'], node.options['httpmask']),
                         ('0.05', False, {'disable': True}))
        self.assertTrue(profile.way_encrypted(node))
        self.assertFalse(profile.way_encrypted(self.clash(type='sudoku', key='abc', **{'aead-method': 'none'})))
        curve = base64.b64encode(bytes(range(32))).decode()
        second = self.clash(type='sudoku', key=curve, **{'server-key': curve, 'udp-mode': 'force'})
        self.assertEqual((second.options['server-key'], second.over_udp, second.public()['method']),
                         (curve.rstrip('='), True, 'Sudoku 2'))

    def test_a_wrong_value_never_reaches_the_core(self):
        for values in (dict(type='trusttunnel', username='u'), dict(type='trusttunnel', username='u', password='p', alpn=['h3']),
                       dict(type='trusttunnel', username='u', password='p', certificate='x'),
                       dict(type='shadowquic', username='u', password='p', **{'quic-versions': ['v9']}),
                       dict(type='shadowquic', username='u', password='p', up='fast'),
                       dict(type='sudoku'), dict(type='sudoku', key='a', **{'padding-rate': 7}),
                       dict(type='sudoku', key='a', **{'table-type': 'x'}), dict(type='sudoku', key='a', **{'udp-mode': 'on'}),
                       dict(type='sudoku', key='a', **{'custom-table': 'xxxxxxxx'}),
                       dict(type='sudoku', key='a', **{'server-key': 'short'}),
                       dict(type='openvpn', username='u', password='p'),
                       dict(type='openvpn', ca=CA, username='u', password='p', dev='tap'),
                       dict(type='openvpn', ca=CA, username='u', password='p', cipher='BF-CBC'),
                       dict(type='trusttunnel', username='u', password='p', **{'max-connections': 99999}),
                       dict(type='trusttunnel', username='u', password='p', quic=True, cwnd=999999),
                       dict(type='shadowquic', username='u', password='p', **{'recv-window': 10**9}),
                       dict(type='shadowquic', username='u', password='p', **{'keep-alive-interval': 10**9})):
            self.refused(**values)
        self.assertEqual(self.clash(type='openvpn', ca=CA, username='u', password='p').kind, 'openvpn')

    def test_other_programs_get_no_kind_they_do_not_know(self):
        from proxy_workbench.unblock.sharing import share
        for kind in ('openvpn', 'trusttunnel', 'shadowquic', 'sudoku'):
            self.assertIn(kind, IMPORT_FIELDS)
            self.assertNotIn(kind, share._ALL)

    def test_encrypted_key_read_without_cryptography(self):
        import builtins
        real_import = builtins.__import__
        text = FILE.replace(private(KEY), private(KEY, b'word'))

        def no_crypto(name, *args, **kwargs):
            if name == 'cryptography' or name.startswith('cryptography.'):
                raise ModuleNotFoundError(name)
            return real_import(name, *args, **kwargs)

        builtins.__import__ = no_crypto
        try:
            found = openvpn.read(text)
        finally:
            builtins.__import__ = real_import
        self.assertTrue(found.key_password)


if __name__ == '__main__':
    unittest.main()
