"""The checks of a node: what the core refuses never reaches it, and nothing is lost silently.

The live tests need a verified Mihomo core: set PROXY_WORKBENCH_TEST_CORE_DATA to
its data folder. Apart from one node that would end the core, they open no connection.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
import unittest
from urllib.parse import quote

from proxy_workbench.unblock.nodes import formats, profile, profile_singbox
from proxy_workbench.unblock.nodes.links import parse_link, to_link
from proxy_workbench.unblock.nodes.model import FIELDS, Node, UnblockError
from proxy_workbench.unblock.nodes.options import BROKEN, make, wire


CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
UUID = 'b831381d-6324-4d53-ad4f-8cda48b30811'
PBK = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
PIN = 'ab' * 32
PATTERN = 'CCoQARoECAEQCiIYCAMQASoIMDAwMTAyMDMqCDA0MDUwNjA3'     # From the documentation of Mieru.


def key(number):
    return base64.b64encode(bytes([number]) * 32).decode()


def pem(body, kind=''):
    return f'-----BEGIN {kind}PRIVATE KEY-----\n{base64.b64encode(body).decode()}\n-----END {kind}PRIVATE KEY-----'


def openssh(cipher=b'none', numbers=b'12341234'):
    """An OpenSSH private key container with the right structure."""
    def field(data):
        return len(data).to_bytes(4, 'big') + data
    return b'openssh-key-v1\0' + field(cipher) + field(b'none') + field(b'') + b'\0\0\0\1' + field(b'public') + field(
        numbers + b'private')


#: PKCS #8 with an Ed25519 key, and the line a server shows for one.
SSH_KEY = pem(bytes.fromhex('302e020100300506032b657004220420') + bytes(range(32)))
HOST_KEY = 'ssh-ed25519 ' + base64.b64encode(b'\0\0\0\x0bssh-ed25519\0\0\0 ' + bytes(range(32))).decode()


REALM = {'enable': True, 'server-url': 'https://r.example', 'token': 't', 'realm-id': 'cabin',
         'stun-servers': ['s.example:3478']}
SPEED = {'up': '10', 'down': '50'}
SSR = {'cipher': 'aes-256-cfb', 'password': 'p', 'obfs': 'plain', 'protocol': 'origin'}
MIERU = {'username': 'u', 'password': 'p', 'transport': 'TCP'}
#: What stops the whole core when one node has it: kind, options and our code.
STOPPERS = (
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'mode': 'gun'}}, 'unsupported_transport'),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'mode': 'stream-one', 'download-settings': {'server': 'b.example'}}},
     'unsupported_transport'),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'sc-max-each-post-bytes': '1M'}}, 'invalid_field'),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'sc-min-posts-interval-ms': 'x'}}, 'invalid_field'),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'reuse-settings': {'max-connections': '1-2-3'}}}, 'invalid_field'),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'max-receive-buffer-per-stream': 1 << 40}}, 'invalid_field'),
    ('vless', {'encryption': f'mlkem768x25519plus.native.0rtt.1-2.{PBK}'}, 'invalid_encryption'),
    ('vless', {'encryption': 'mlkem768x25519plus.native.0rtt.' + '_' * 1578 + 'w'}, 'invalid_encryption'),
    ('vless', {'smux': {'enabled': True, 'protocol': 'mux'}}, 'invalid_field'),
    ('vless', {'network': 'ws', 'ws-opts': {'headers': {'X\u2028Y': '1'}}}, 'invalid_field'),
    ('vless', {'network': 'ws', 'ws-opts': {'headers': {'X' * 1100: '1'}}}, 'invalid_field'),
    ('trojan', {'password': 'p', 'ss-opts': {'enabled': True}}, 'invalid_credentials'),
    ('trojan', {'password': 'p', 'ss-opts': {'enabled': True, 'password': 'q', 'method': 'none'}}, 'unsupported_cipher'),
    ('ss', {'cipher': 'dummy', 'password': 'p'}, 'unsupported_cipher'),
    ('ss', {'cipher': 'aes-128-gcm', 'password': 'p', 'udp-over-tcp-version': 3}, 'invalid_field'),
    ('ss', {'cipher': 'aes-128-gcm', 'password': 'p', 'plugin': 'restls', 'plugin-opts': {
        'host': 'h.example', 'password': 'q'}}, 'invalid_plugin'),
    ('ss', {'cipher': 'aes-128-gcm', 'password': 'p', 'plugin': 'restls', 'plugin-opts': {
        'host': 'h.example', 'password': 'q', 'version-hint': 'tls13', 'restls-script': '1<x'}}, 'invalid_field'),
    ('ss', {'cipher': 'aes-128-gcm', 'password': 'p', 'plugin': 'v2ray-plugin', 'plugin-opts': {
        'mode': 'websocket', 'tls': True, 'ech-opts': {'enable': True, 'config': '!'}}}, 'invalid_ech'),
    ('wireguard', {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2', 'remote-dns-resolve': True,
                   'dns': ['rcode://x']}, 'invalid_field'),
    *(('wireguard', {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2', 'remote-dns-resolve': True, 'dns': [text]},
       'invalid_field') for text in ('[1.1.1.1', '[1.1.1.1]', '::1%eth0')),
    ('wireguard', {'private-key': key(1), 'public-key': key(2), 'ipv6': 'fe80::1%en0'}, 'invalid_address'),
    ('wireguard', {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2', 'amnezia-wg-option': {
        'version': 3, 'header-protection-key': 'a b'}}, 'invalid_credentials'),
    ('ssh', {'username': 'u', 'host-key': ['ssh-ed25519 ' + 'A' * 40]}, 'invalid_field'),
    ('ssh', {'username': 'u', 'private-key': pem(b'not a key')}, 'unsupported_key_file'),
    ('ssh', {'username': 'u', 'private-key': pem(openssh()[:-3], 'OPENSSH ')}, 'unsupported_key_file'),
    ('hysteria2', {'password': 'p', 'obfs': 'gecko', 'obfs-password': 'o', 'obfs-min-packet-size': 1300}, 'invalid_field'),
    ('hysteria2', {'password': 'p', 'obfs': 'gecko', 'obfs-password': 'o', 'obfs-max-packet-size': 2049}, 'invalid_field'),
    ('hysteria2', {'password': 'p', 'realm-opts': {'enable': True, 'realm-id': 'x'}}, 'invalid_field'),
    ('hysteria2', {'password': 'p', 'realm-opts': {**REALM, 'fingerprint': 'ab'}}, 'invalid_pin'),
    ('tuic', {'uuid': UUID, 'password': 'p', 'udp-over-stream': True, 'udp-over-stream-version': 3}, 'invalid_field'),
    ('hysteria', {'up': '10'}, 'invalid_field'), ('hysteria', {'up': '0', 'down': '1'}, 'invalid_field'),
    ('hysteria', {'up': '7 bps', 'down': '1'}, 'invalid_field'), ('hysteria', {'up': 'fast', 'down': '1'}, 'invalid_field'),
    ('hysteria', {**SPEED, 'auth': '!'}, 'invalid_credentials'),
    ('hysteria', {**SPEED, 'hop-interval': '10-20'}, 'invalid_field'),
    ('ssr', {**SSR, 'cipher': 'aes-256-gcm'}, 'unsupported_cipher'), ('ssr', {**SSR, 'cipher': 'rc4'}, 'unsupported_cipher'),
    ('ssr', {**SSR, 'obfs': 'http_mix'}, 'unsupported_obfs'), ('ssr', {**SSR, 'protocol': 'auth_chain_f'}, 'unsupported_protocol'),
    ('snell', {'psk': 'p', 'version': 7}, 'unsupported_version'), ('snell', {'psk': 'short', 'version': 6}, 'invalid_credentials'),
    ('snell', {'psk': 'p' * 12, 'version': 6, 'userkey': 'u' * 256}, 'invalid_credentials'),
    ('snell', {'psk': 'p', 'version': 4, 'userkey': 'u'}, 'unsupported_field'),
    ('snell', {'psk': 'p', 'version': 4, 'mode': 'unshaped'}, 'unsupported_field'),
    ('snell', {'psk': 'p' * 12, 'version': 6, 'mode': 'raw'}, 'invalid_field'),
    ('snell', {'psk': 'p' * 12, 'version': 6, 'obfs-opts': {'mode': 'http'}}, 'unsupported_obfs'),
    ('snell', {'psk': 'p', 'version': 4, 'obfs-opts': {'mode': 'shadow-tls'}}, 'invalid_plugin'),
    ('snell', {'psk': 'p', 'version': 4, 'obfs-opts': 'http'}, 'invalid_field'),
    ('mieru', {**MIERU, 'transport': 'QUIC'}, 'unsupported_transport'),
    ('mieru', {**MIERU, 'username': 'u' * 65}, 'invalid_credentials'),
    ('mieru', {**MIERU, 'password': 'ü' * 33}, 'invalid_credentials'),
    ('mieru', {**MIERU, 'multiplexing': 'HIGH'}, 'invalid_field'),
    ('mieru', {**MIERU, 'handshake-mode': 'FAST'}, 'invalid_field'),
    *(('mieru', {**MIERU, 'traffic-pattern': base64.b64encode(bytes.fromhex(text)).decode()}, 'invalid_field') for text in (
        '1a021065', '1a0210011a021065', '22021863', '2204180c200b', '22032a0131', '2a03088002', '32020805', '32021011', '1aff')),
)
#: Values the core would refuse, and what `make` turns them into.
REPAIRED = (
    ('hysteria2', {'password': 'p', 'ports': ','.join(map(str, range(1, 41)))},
     {'password': 'p', 'ports': ','.join(map(str, range(1, 29)))}),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {
        'sc-max-each-post-bytes': '+1000000', 'sc-min-posts-interval-ms': '0', 'x-padding-bytes': '1000-100',
        'session-table': 'ab', 'session-length': '3', 'reuse-settings': {'max-connections': '0', 'h-keep-alive-period': -1}}},
     {'network': 'xhttp', 'xhttp-opts': {
         'sc-max-each-post-bytes': '1000000', 'x-padding-bytes': '100-1000', 'session-length': '3',
         'reuse-settings': {'h-keep-alive-period': -1}}}),
    ('ss', {'cipher': 'none'}, {'cipher': 'none', 'password': ''}),
    ('ssh', {'username': 'u', 'private-key': SSH_KEY, 'private-key-passphrase': 'p', 'host-key': [HOST_KEY]},
     {'username': 'u', 'private-key': SSH_KEY + '\n', 'host-key': [HOST_KEY]}),
    ('hysteria2', {'password': 'p', 'ports': '1-5', 'realm-opts': REALM}, {'password': 'p', 'realm-opts': REALM}),
    ('hysteria', {'up': '010', 'down': '800 kbps', 'auth': 'cMO8'},
     {'up': '10', 'down': '800 Kbps', 'auth-str': 'pü', 'udp': True}),
    ('hysteria', {**SPEED, 'auth': '_w', 'auth-str': 'x'}, {**SPEED, 'auth': '/w==', 'udp': True}),
    ('hysteria', {**SPEED, 'auth': '4oCo'}, {**SPEED, 'auth': '4oCo', 'udp': True}),      # U+2028 breaks the file.
    ('ssr', {'cipher': 'AES-128-CTR', 'password': 'p', 'obfs': 'http_simple_compatible'},
     {'cipher': 'aes-128-ctr', 'password': 'p', 'obfs': 'http_simple', 'protocol': 'origin'}),
    ('snell', {'psk': 'p', 'version': 2, 'udp': True}, {'psk': 'p', 'version': 2}),
    ('snell', {'psk': 'p', 'version': 4, 'mode': 'default', 'obfs-opts': {'mode': 'none'}}, {'psk': 'p', 'version': 4}),
    ('mieru', {'username': 'u', 'password': 'p', 'port-range': '20-30', 'traffic-pattern': PATTERN.rstrip('=')},
     {**MIERU, 'port': 20, 'port-range': '20-30', 'traffic-pattern': PATTERN}),
    ('wireguard', {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2', 'allowed-ips': ['10.0.0.9/24', '::0/0'],
                   'dns': ['rcode://x']},
     {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2', 'allowed-ips': ['10.0.0.0/24', '::/0']}),
    ('vless', {'network': 'xhttp', 'reality-opts': {'public-key': PBK}, 'xhttp-opts': {
        'download-settings': {'server': 'b.example', 'tls': False}}},
     {'network': 'xhttp', 'tls': True, 'client-fingerprint': 'chrome', 'reality-opts': {'public-key': PBK}, 'xhttp-opts': {
         'download-settings': {'server': 'b.example', 'tls': False, 'reality-opts': {'public-key': ''}}}}),
    ('vless', {'network': 'xhttp', 'xhttp-opts': {'session-table': 'ABCDEFGHIJ', 'session-length': '00-10'}},
     {'network': 'xhttp', 'xhttp-opts': {'session-length': '00-10'}}),
)


#: What the core takes without a word and then does something else, or ends.
MISREAD = (
    ('vmess', {'network': 'mkcp', 'mkcp-opts': {'tti': 2000}}, 'invalid_field'),
    ('vmess', {'network': 'mkcp', 'mkcp-opts': {'mtu': 100}}, 'invalid_field'),
    ('vmess', {'network': 'kcp', 'mkcp-opts': {'write-buffer': 1 << 30}}, 'invalid_field'),
    ('vmess', {'network': 'mkcp', 'mkcp-opts': {'header': 'dns'}}, 'unsupported_transport'),
    ('vmess', {'network': 'mkcp', 'reality-opts': {'public-key': PBK}}, 'unsupported_transport'),
    ('hysteria', {**SPEED, 'protocol': 'faketcp'}, 'unsupported_transport'),
    ('hysteria2', {'password': 'p', 'realm-opts': {**REALM, 'server-url': 'r.example'}}, 'invalid_field'),
    ('hysteria2', {'password': 'p', 'realm-opts': {'enable': True, 'server-url': 'https://r.example'}}, 'invalid_field'),
    ('vless', {'tls': True, 'name-cert-verify': 'two names'}, 'invalid_field'),
    ('wireguard', {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2', 'allowed-ips': ['fe80::%en0/64']},
     'invalid_address'),
)
#: One working node of every kind, with the options that only this kind has.
KINDS = {
    'vless': {'uuid': UUID, 'tls': True, 'name-cert-verify': 'c.example'},
    'vmess': {'uuid': UUID, 'network': 'mkcp', 'mkcp-opts': {
        'mtu': 1200, 'tti': 20, 'uplink-capacity': 5, 'downlink-capacity': 50, 'congestion': True, 'write-buffer': 1 << 21,
        'read-buffer': 1 << 21, 'seed': ' s', 'header': 'wechat'}},
    'trojan': {'password': 'p', 'name-cert-verify': 'c.example', 'fingerprint': PIN},
    'ss': {'cipher': 'aes-128-gcm', 'password': 'p', 'plugin': 'shadow-tls', 'plugin-opts': {
        'host': 'h.example', 'password': 'q', 'name-cert-verify': 'c.example'}},
    'ssr': {**SSR, 'obfs': 'tls1.2_ticket_auth', 'obfs-param': 'h.example', 'protocol': 'auth_aes128_md5',
            'protocol-param': '1:x', 'udp': True},
    'snell': {'psk': 'p' * 12, 'version': 6, 'userkey': 'u', 'mode': 'unshaped', 'reuse': True, 'udp': True,
              'client-fingerprint': 'firefox', 'obfs-opts': {'mode': 'shadow-tls', 'host': 'h.example', 'password': 'q',
                                                             'version': 3}},
    'mieru': {**MIERU, 'port-range': '20-30', 'multiplexing': 'MULTIPLEXING_HIGH', 'handshake-mode': 'HANDSHAKE_NO_WAIT',
              'traffic-pattern': PATTERN, 'udp': True},
    'hysteria': {**SPEED, 'auth-str': ' a', 'ports': '1000-2000', 'hop-interval': '10', 'obfs': 'o', 'sni': 's.example',
                 'protocol': 'wechat-video', 'alpn': ['h3'], 'fast-open': True, 'name-cert-verify': 'c.example'},
    'hysteria2': {'password': 'p', 'obfs': 'gecko', 'obfs-password': 'o', 'obfs-min-packet-size': 600,
                  'obfs-max-packet-size': 1300, 'realm-opts': {
                      **REALM, 'sni': 's.example', 'fingerprint': PIN, 'name-cert-verify': 'c.example', 'alpn': ['h2']}},
    'tuic': {'uuid': UUID, 'password': 'p', 'udp-over-stream': True, 'udp-over-stream-version': 2, 'fingerprint': PIN,
             'name-cert-verify': 'c.example'},
    'wireguard': {'private-key': key(1), 'public-key': key(2), 'ip': '10.0.0.2'},
    'anytls': {'password': 'p', 'fingerprint': PIN, 'name-cert-verify': 'c.example'},
    'ssh': {'username': 'u', 'password': 'p'},
    'socks5': {'tls': True, 'name-cert-verify': 'c.example'}, 'http': {'tls': True, 'name-cert-verify': 'c.example'},
}
#: Fields that hold a table, so a text is the wrong value for them.
_TABLES = {'shadow-tls-opts', 'headers', 'reality-opts', 'ech-opts', 'ws-opts', 'grpc-opts', 'h2-opts', 'http-opts', 'xhttp-opts',
           'ss-opts', 'mkcp-opts', 'realm-opts', 'amnezia-wg-option'}



class Make(unittest.TestCase):
    """The checks shared by all formats. Each refused value stops the core from starting."""

    def make(self, kind='vless', **options):
        base = {'type': kind, 'server': 'a.example', 'port': 443}
        base.update({'uuid': UUID} if kind in ('vless', 'vmess') else {})
        return make({**base, **{name.replace('_', '-'): value for name, value in options.items()}}).options

    def test_types_follow_the_weak_decoder_of_the_core(self):
        got = self.make('hysteria2', port='443', password=123456, up=50, udp='true', alpn='h3, h2', skip_cert_verify=1)
        self.assertEqual(got, {'type': 'hysteria2', 'server': 'a.example', 'port': 443, 'password': '123456', 'up': '50',
                               'alpn': ['h3', 'h2'], 'skip-cert-verify': True})
        for bad in ({'tls': 'maybe'}, {'ws-opts': 'x', 'network': 'ws'}, {'alpn': [['h2']]}, {'uuid': ['x']},
                    {'tls': [[1]]}, {'network': 'ws', 'ws-opts': {'max-early-data': '5k'}}):
            with self.subTest(bad), self.assertRaisesRegex(UnblockError, '^invalid_field$'):
                self.make(**bad)

    def test_unknown_keys_are_ignored_and_known_ones_are_never_lost(self):
        got = self.make(network='tcp', icon='x', interface_name='en0', ws_opts={'path': '/unused'}, sni='s.example', tls=True)
        self.assertEqual(got, {'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'network': 'tcp',
                               'tls': True, 'servername': 's.example'})
        for name in ('certificate', 'jls-opts', 'shadow-tls-opts', 'mekya-opts', 'mkcp-opts', 'peers'):
            with self.subTest(name), self.assertRaises(UnblockError) as caught:
                self.make(**{name: 'x'})
            self.assertEqual((caught.exception.code, caught.exception.detail), ('unsupported_field', name))
        got = self.make('ss', cipher='AES-128-GCM', password='p', plugin='shadow-tls',
                        plugin_opts={'host': 'h.example', 'certificate': '/etc/passwd', 'version': '3'})
        self.assertEqual(got['plugin-opts'], {'host': 'h.example', 'version': 3})

    def test_reality_always_gets_a_browser_hello_and_tls(self):
        padded = base64.b64encode(bytes(range(32))).decode()
        got = self.make(reality_opts={'public-key': padded, 'short-id': 12345678})
        self.assertEqual((got['reality-opts'], got['tls'], got['client-fingerprint']),
                         ({'public-key': PBK, 'short-id': '12345678'}, True, 'chrome'))
        self.assertNotIn('reality-opts', self.make(reality_opts={'public-key': '', 'short-id': ''}))
        self.assertEqual(self.make(reality_opts={'public-key': PBK}, client_fingerprint='none')['client-fingerprint'], 'chrome')
        self.assertEqual(parse_link(f'vless://{UUID}@a.example:1?security=reality&pbk={PBK}&fp=none').options[
            'client-fingerprint'], 'chrome')

    def test_early_data_in_a_path_works_like_in_xray(self):
        for name, path, options in (
                ('', '/w?ed=512&a=1', {'path': '/w?a=1', 'max-early-data': 512,
                                       'early-data-header-name': 'Sec-WebSocket-Protocol'}),
                ('', '?ed=0', {'path': '/', 'early-data-header-name': None}),
                ('', '?ed=9', {'path': '/', 'max-early-data': 9, 'early-data-header-name': 'Sec-WebSocket-Protocol'}),
                ('v2ray-http-upgrade', '/w?ed=1', {'path': '/w', 'v2ray-http-upgrade': True,
                                                  'v2ray-http-upgrade-fast-open': True})):
            with self.subTest(path):
                got = self.make(network='ws', ws_opts={'path': path, name: True})
                self.assertEqual(got['ws-opts'], {key: value for key, value in options.items() if value})

    def test_download_settings_get_a_browser_hello(self):
        extra = {'downloadSettings': {'address': 'd.example', 'port': 1, 'security': 'tls', 'tlsSettings': {
            'serverName': 's.example', 'allowInsecure': False}, 'xhttpSettings': {'path': '/d'}}}
        node = parse_link(f'vless://{UUID}@a.example:1?type=xhttp&extra={quote(json.dumps(extra))}')
        self.assertEqual(node.options['xhttp-opts'], {'download-settings': {
            'server': 'd.example', 'port': 1, 'path': '/d', 'host': 's.example', 'tls': True, 'servername': 's.example',
            'client-fingerprint': 'chrome', 'skip-cert-verify': False}})
        link = f'vless://{UUID}@a.example:1?security=tls&alpn=h3&type=xhttp&extra={quote(json.dumps(extra))}'
        self.assertEqual(parse_link(link).options['xhttp-opts']['download-settings']['alpn'], ['h2'])
        self.assertEqual(parse_link(to_link(parse_link(link))), parse_link(link))
        extra['downloadSettings'].pop('security')           # Xray then downloads without TLS, the core would add it.
        node = parse_link(f'vless://{UUID}@a.example:1?security=tls&type=xhttp&extra={quote(json.dumps(extra))}')
        self.assertIs(node.options['xhttp-opts']['download-settings']['tls'], False)
        with self.assertRaisesRegex(UnblockError, 'invalid_reality'):
            self.make(network='xhttp', xhttp_opts={'download-settings': {'reality-opts': {'public-key': 'abc'}}})
        with self.assertRaisesRegex(UnblockError, 'unsupported_transport'):
            self.make(network='xhttp', xhttp_opts={'mode': 'stream-one', 'download-settings': {'server': 'd.example'}})

    def test_early_data_without_a_path_can_be_shared(self):
        for options in ({'max-early-data': 9, 'early-data-header-name': 'Sec-WebSocket-Protocol'},
                        {'v2ray-http-upgrade': True, 'v2ray-http-upgrade-fast-open': True}):
            node = make({'type': 'trojan', 'server': 'a.example', 'port': 1, 'password': 'p', 'network': 'ws',
                         'ws-opts': options})
            self.assertEqual(node.options['ws-opts'], {'path': '/', **options})
            self.assertEqual(to_link(node).partition('path=')[2][:9], '%2F%3Fed%')

    def test_broken_input_gives_a_code(self):
        for bad in ({'server': None, 'tls': True, 'servername': 's.example', 'network': 'ws'}, {'port': None},
                    {'server': ['a']}, {'server': 'a b'}, {'port': {}}):
            with self.subTest(bad), self.assertRaisesRegex(UnblockError, '^invalid_(server|port|field)$'):
                self.make(**bad)
        for value in (5, {'a': 1}, '1,2', '!', [None] * 3, [1, 2, 256], True):
            with self.subTest(value), self.assertRaisesRegex(UnblockError, '^invalid_field$'):
                self.make('wireguard', private_key=key(1), public_key=key(2), ip='10.0.0.2', reserved=value)

    def test_tuic_address_replaces_the_server(self):
        got = self.make('tuic', uuid=UUID, password='p', ip='192.0.2.1')
        self.assertEqual((got['server'], got['sni']), ('192.0.2.1', 'a.example'))
        self.assertNotIn('ip', got)

    def test_ssh_keys_are_never_file_names(self):
        whole = pem(openssh(), 'OPENSSH ')
        self.assertEqual(self.make('ssh', username='u', private_key=whole)['private-key'], whole + '\n')
        sealed = pem(openssh(b'aes256-ctr'), 'OPENSSH ')
        for value, code in (
                ('/root/.ssh/id_rsa', 'unsupported_key_file'), (sealed, 'key_passphrase_required'),
                (pem(openssh(numbers=b'12341235'), 'OPENSSH '), 'unsupported_key_file'),
                (pem(openssh(b'aes256-ctr')[:-9], 'OPENSSH '), 'unsupported_key_file'),
                (SSH_KEY.replace('AB', 'A', 1), 'unsupported_key_file'), (pem(bytes(60), 'EC '), 'unsupported_key_file')):
            with self.subTest(code, value=value[:40]), self.assertRaisesRegex(UnblockError, code):
                self.make('ssh', username='u', private_key=value)
        self.assertEqual(self.make('ssh', username='u', private_key=sealed, private_key_passphrase='p')[
            'private-key-passphrase'], 'p')

    def test_one_node_never_stops_the_core(self):
        for kind, options, code in (*STOPPERS, *MISREAD):
            with self.subTest(kind, **options), self.assertRaisesRegex(UnblockError, f'^{code}$'):
                self.make(kind, **options)

    def test_values_the_core_would_misread(self):
        for kind, given, got in REPAIRED:
            with self.subTest(kind, **given):
                made = self.make(kind, **given)
                self.assertEqual(made, {**{key: made[key] for key in ('type', 'server', 'port')},
                                        **({'uuid': UUID} if kind == 'vless' else {}), **got})
                self.assertEqual(self.make(**made), made)

    def test_every_kind_keeps_its_options(self):
        self.assertEqual(KINDS.keys(), FIELDS.keys())
        for kind, given in KINDS.items():
            with self.subTest(kind):
                made = self.make(kind, **given)
                for name, value in given.items():
                    if name == 'mkcp-opts':
                        value = {**value, 'header': 'wechat-video'}
                    self.assertEqual(made[name], value, name)
                self.assertEqual(self.make(**made), made)

    def test_checks_of_a_certificate_need_one(self):
        for kind in ('vless', 'vmess', 'http', 'socks5'):
            made = self.make(kind, tls=False, name_cert_verify='c.example', fingerprint=PIN)
            self.assertFalse({'name-cert-verify', 'fingerprint'} & made.keys())

    def test_defaults_are_said_aloud(self):
        """Another client would have its own."""
        self.assertEqual(self.make('snell', psk='p')['version'], 1)
        self.assertEqual(self.make('tuic', uuid=UUID, password='p', udp_over_stream=True)['udp-over-stream-version'], 1)
        self.assertNotIn('udp-over-stream-version', self.make('tuic', uuid=UUID, password='p', udp_over_stream_version=2))
        realm = self.make('hysteria2', realm_opts={**REALM, 'stun-servers': []})['realm-opts']
        self.assertEqual(len(realm['stun-servers']), 3)
        self.assertNotIn('realm-opts', self.make('hysteria2', realm_opts={**REALM, 'enable': False}))
        self.assertNotIn('obfs-min-packet-size', self.make('hysteria2', obfs='salamander', obfs_password='o',
                                                           obfs_min_packet_size=9999))

    def test_a_trojan_websocket_never_offers_http2(self):
        """The core offers the list as it is, and a server that picks h2 refuses the WebSocket."""
        for opts in ({'path': '/w'}, {'path': '/w', 'v2ray-http-upgrade': True}):
            self.assertNotIn('alpn', self.make('trojan', password='p', network='ws', ws_opts=opts, alpn=['h2', 'http/1.1']))
        link = 'trojan://p@a.example:443?security=tls&type=ws&path=/w&host=h.example&alpn=h2%2Chttp%2F1.1#n'
        self.assertNotIn('alpn', parse_link(link).options)
        self.assertEqual(parse_link(to_link(parse_link(link))), parse_link(link))
        self.assertEqual(self.make('trojan', password='p', alpn='h2')['alpn'], ['h2'])
        self.assertEqual(self.make(network='ws', tls=True, alpn='h2')['alpn'], ['h2'])      # Here the core has its own list.

    def test_xhttp_without_tls_keeps_its_version(self):
        """The core takes HTTP/1.1 or HTTP/2 from this list. HTTP/3 needs TLS."""
        self.assertEqual(self.make(network='xhttp', alpn='http/1.1')['alpn'], ['http/1.1'])
        for alpn in ('h2', 'h3', 'h2,http/1.1'):
            self.assertNotIn('alpn', self.make(network='xhttp', alpn=alpn))
        self.assertNotIn('alpn', self.make(network='ws', alpn='http/1.1'))

    def test_a_download_does_not_take_the_checks_of_the_upload(self):
        """The core copies whatever is missing, so the pin of one server would refuse the other one."""
        down = {'server': 'd.example', 'tls': True, 'fingerprint': '', 'name-cert-verify': '', 'ech-opts': {'enable': False},
                'reality-opts': {'public-key': ''}}
        got = self.make(network='xhttp', tls=True, fingerprint=PIN, name_cert_verify='c.example',
                        ech_opts={'enable': True}, xhttp_opts={'download-settings': down})
        self.assertEqual(got['xhttp-opts']['download-settings'], {name: down[name] for name in down if name != 'reality-opts'})
        got = self.make(network='xhttp', tls=True, xhttp_opts={'download-settings': down})
        self.assertEqual(got['xhttp-opts']['download-settings'], {'server': 'd.example', 'tls': True})
        # Without TLS the upload checks nothing, so there is nothing to deny.
        got = self.make(network='xhttp', fingerprint=PIN, name_cert_verify='c.example', xhttp_opts={'download-settings': down})
        self.assertEqual(got['xhttp-opts']['download-settings'], {'server': 'd.example', 'tls': True})
        self.assertEqual(self.make(**got), got)
        for opts in ({'download-settings': {'fingerprint': ''}}, {'session-table': 'a'}):
            self.assertNotIn('xhttp-opts', self.make(network='xhttp', xhttp_opts=opts))

    def test_half_of_a_character_is_an_ordinary_error(self):
        """A lone surrogate has no bytes. `Node.key`, a file and the core would all fail on it."""
        bad = '\ud83d'
        for kind, given in KINDS.items():
            for name, value in given.items():
                if type(value) is str:
                    with self.subTest(kind=kind, name=name), self.assertRaises(UnblockError):
                        self.make(kind, **{**given, name: value + bad})
                    with self.subTest(kind=kind, built=name), self.assertRaisesRegex(UnblockError, '^invalid_field$'):
                        Node.build({'type': kind, 'server': 'a.example', 'port': 1, **given, name: value + bad})
        for text in (f'trojan://p{bad}@a.example:1', f'trojan://p@a{bad}.example:1', f'vless://{UUID}@a.example:1?type=ws&path=/{bad}',
                     f'ss://{bad}', f'vmess://{bad}', f'ssr://{bad}', f'mierus://u{bad}:p@a.example?port=1&protocol=TCP',
                     f'hysteria://a.example:1?upmbps=1&downmbps=1&auth={bad}', f'wireguard://{bad}@a.example:1'):
            with self.subTest(text[:20]), self.assertRaises(UnblockError):
                parse_link(text)
            with self.subTest(file=text[:20]):
                self.assertEqual([node.server for node in formats.parse(f'{text}\ntrojan://p@b.example:1#ok').nodes], ['b.example'])
        name = f'a{bad}b'
        self.assertEqual(parse_link(f'trojan://p@a.example:1#{name}').name, 'a b')
        self.assertEqual(formats.parse(json.dumps({'proxies': [
            {'name': name, 'type': 'trojan', 'server': 'b.example', 'port': 1, 'password': 'p'},
            {'name': 'x', 'type': 'trojan', 'server': 'a.example', 'port': 1, 'password': bad}]})).skipped,
            (formats.Skip(None, 'invalid_field'),))

    def test_messages_of_mieru(self):
        self.assertEqual(wire(bytes.fromhex('0896011202616208ac02')), {1: [150, 300], 2: [b'ab']})
        for broken in ('08', '0896', '1203ab', '0d00000000', '00', '08' + 'ff' * 10 + '01'):
            with self.subTest(broken), self.assertRaises(BROKEN):
                wire(bytes.fromhex(broken))

    def test_a_proxy_object_names_the_ports_once(self):
        node = make({'type': 'mieru', 'server': 'a.example', 'port-range': '20-30', **MIERU}, 'n')
        self.assertEqual((node.port, node.outbound().get('port'), node.outbound()['port-range']), (20, None, '20-30'))
        moved = node.replace(server='127.0.0.1', port=5)
        self.assertEqual((moved.outbound()['port'], moved.outbound().get('port-range')), (5, None))
        self.assertEqual(self.make('mieru', **MIERU, port_range='7-7')['port'], 7)
        for several in ('7-8,10', '7,8-10', '8-7'):
            with self.subTest(several), self.assertRaisesRegex(UnblockError, '^invalid_port$'):
                self.make('mieru', **MIERU, port_range=several)

    def test_numbers_that_would_exhaust_the_core(self):
        awg = {'private_key': key(1), 'public_key': key(2), 'ip': '10.0.0.2'}
        for kind, options in (
                ('wireguard', {**awg, 'amnezia_wg_option': {'jc': 100000}}),
                ('wireguard', {**awg, 'amnezia_wg_option': {'s1': 1 << 30}}),
                ('wireguard', {**awg, 'amnezia_wg_option': {'i1': '<b 0x01>\nendpoint=192.0.2.1:1'}}),
                ('vless', {'network': 'xhttp', 'xhttp_opts': {'x-padding-bytes': '999999999'}}),
                ('vless', {'network': 'xhttp', 'xhttp_opts': {'session-table': 'hex', 'session-length': '1-99999999'}}),
                ('tuic', {'uuid': UUID, 'password': 'p', 'max_open_streams': -5})):
            with self.subTest(kind, **options), self.assertRaisesRegex(UnblockError, '^invalid_field$'):
                self.make(kind, **options)


class SingBox(unittest.TestCase):
    """What a phone gets of these options, and what it is told it does not get."""

    def outbound(self, kind, **given):
        node = make({'type': kind, 'server': 'a.example', 'port': 443, **{
            name.replace('_', '-'): value for name, value in given.items()}}, 'n')
        rendered = profile_singbox.build([node], profile.Options()).config
        return next(out for out in rendered['outbounds'] if out['tag'] == 'n')

    def test_names_of_grpc(self):
        """Mihomo writes the whole path where sing-box has an empty name."""
        for name, theirs in (('//Tun', ''), ('/a/Tun', 'a'), ('svc', 'svc')):
            out = self.outbound('vless', uuid=UUID, network='grpc', tls=True, grpc_opts={'grpc-service-name': name})
            self.assertEqual(out['transport'], {'type': 'grpc', 'service_name': theirs})
        for name in ('/a/b/Tun', '/a/b', '/Tun'):
            with self.subTest(name), self.assertRaisesRegex(UnblockError, 'nothing_supported'):
                self.outbound('vless', uuid=UUID, network='grpc', tls=True, grpc_opts={'grpc-service-name': name})
        link = f'vless://{UUID}@a.example:443?security=tls&type=grpc&serviceName=#n'
        rendered = profile_singbox.build([parse_link(link)], profile.Options()).config
        self.assertEqual([node.options['grpc-opts'] for node in formats.parse(json.dumps(
            {'outbounds': rendered['outbounds']})).nodes], [{'grpc-service-name': '//Tun'}])

    def test_the_first_hysteria(self):
        out = self.outbound('hysteria', up='100', down='8 MBps', auth_str='a', obfs='o', ports='20-30,40', hop_interval='10',
                            sni='s.example', skip_cert_verify=True)
        self.assertEqual(out, {
            'type': 'hysteria', 'tag': 'n', 'server': 'a.example', 'server_ports': ['20:30', '40:40'], 'hop_interval': '10s',
            'up_mbps': 100, 'down_mbps': 64, 'auth_str': 'a', 'obfs': 'o', 'tls': {
                'enabled': True, 'server_name': 's.example', 'insecure': True, 'alpn': ['hysteria']}})
        self.assertEqual(self.outbound('hysteria', **SPEED, auth='/w==')['auth'], '/w==')

    def test_udp_of_tuic_over_streams(self):
        """sing-box refuses it together with a relay mode."""
        out = self.outbound('tuic', uuid=UUID, password='p', udp_over_stream=True, udp_relay_mode='quic')
        self.assertEqual((out['udp_over_stream'], out.get('udp_relay_mode')), (True, None))
        self.assertEqual(self.outbound('tuic', uuid=UUID, password='p', udp_relay_mode='quic')['udp_relay_mode'], 'quic')

    def test_nothing_is_dropped_in_silence(self):
        named = {'tls': True, 'name-cert-verify': 'c.example'}
        cases = {
            'ssr': (KINDS['ssr'], 'unsupported_protocol'), 'snell': (KINDS['snell'], 'unsupported_protocol'),
            'mieru': (KINDS['mieru'], 'unsupported_protocol'), 'vmess': (KINDS['vmess'], 'unsupported_transport'),
            'hysteria': ({**SPEED, 'protocol': 'wechat-video'}, 'unsupported_transport'),
            'hysteria2': ({'password': 'p', 'realm-opts': REALM}, 'unsupported_transport'),
            'vless': ({'uuid': UUID, **named}, 'unsupported_tls'), 'http': (named, 'unsupported_tls'),
            'tuic': ({'uuid': UUID, 'password': 'p', 'fingerprint': PIN}, 'unsupported_pin'),
            'anytls': ({'password': 'p', 'fingerprint': PIN}, 'unsupported_pin'),
            'ss': (KINDS['ss'], 'unsupported_tls')}
        nodes = [make({'type': kind, 'server': 'a.example', 'port': 1, **given}, kind) for kind, (given, _) in cases.items()]
        nodes.append(parse_link('trojan://p@a.example:1#good'))
        skipped = profile_singbox.build(nodes, profile.Options()).skipped
        self.assertEqual({item.kind: item.code for item in skipped}, {kind: code for kind, (_, code) in cases.items()})


@unittest.skipUnless(CORE_DATA, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with a verified core')
class Live(unittest.TestCase):
    """The core and `make` agree."""

    @classmethod
    def setUpClass(cls):
        from proxy_workbench.vpn.distribution import resolve_pinned
        cls.core = str(resolve_pinned(Path(CORE_DATA))[0])
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)

    def command(self, **config):
        path = self.folder / f'config{threading.get_ident()}.json'
        path.write_text(json.dumps({'log-level': 'error', 'rules': ['MATCH,DIRECT'], **config}, ensure_ascii=False),
                        encoding='utf-8')
        return [self.core, '-d', str(self.folder), '-f', str(path)]

    def accepts(self, proxies):
        result = subprocess.run([*self.command(proxies=proxies), '-t'], capture_output=True, text=True, timeout=20)
        return result.returncode == 0, result.stdout + result.stderr

    def test_the_core_loads_every_kind(self):
        """Each one alone, because an unknown key would be silent and a wrong value would stop the others."""
        nodes = [make({'server': 'a.example', 'port': 1, **given, 'type': kind}, kind) for kind, given in KINDS.items()]
        nodes += [make({'server': 'a.example', 'port': 1, 'uuid': UUID, **given, 'type': kind}) for kind, given, _ in REPAIRED]
        with ThreadPoolExecutor(3) as pool:
            for node, (accepted, output) in zip(nodes, pool.map(
                    lambda node: self.accepts([node.outbound('n')]), nodes)):
                with self.subTest(node.kind):
                    self.assertTrue(accepted, output)
        accepted, output = self.accepts([node.outbound(f'n{number}') for number, node in enumerate(nodes)])
        self.assertTrue(accepted, output)

    def test_the_core_knows_every_field(self):
        """A key that the core reads refuses a value of a wrong type. An unknown key is ignored."""
        cases = [(kind, field) for kind, fields in FIELDS.items() for field in sorted(
            fields - {'type', 'server', 'port', 'servername', 'sni', 'udp', 'smux'}
            - ({'tls', 'h2-opts', 'http-opts', 'xhttp-opts'} if kind == 'trojan' else set()))]     # `make` drops these.
        wrong = {'plugin-opts': [1], 'obfs-opts': [1]}

        def refused(number):
            kind, field = cases[number]
            given = {'server': 'a.example', 'port': 1, 'name': 'n', 'type': kind, **KINDS[kind]}
            given.pop('port-range', None)
            return not self.accepts([{**given, field: wrong.get(field, {'a': 1} if field not in _TABLES else 'x')}])[0]
        with ThreadPoolExecutor(3) as pool:
            unknown = [case for case, answer in zip(cases, pool.map(refused, range(len(cases)))) if not answer]
        self.assertEqual(unknown, [])

    def test_the_core_refuses_what_we_refuse(self):
        """A control for the test above, and the reason for the checks in `make`."""
        cases = [('vless', {'tls': True, 'reality-opts': {'public-key': 'abc'}}), ('vless', {'flow': 'xtls-rprx-direct'}),
                 ('vless', {'encryption': 'aes'}), ('ss', {'cipher': '2022-blake3-aes-256-gcm', 'password': 'c2hvcnQ='}),
                 ('hysteria2', {'obfs': 'salamander'}), ('wireguard', {'private-key': key(1), 'public-key': key(2)}),
                 ('ssh', {'username': 'u', 'private-key': 'missing-file'}), *(case[:2] for case in STOPPERS),
                 *(case[:2] for case in REPAIRED[:4]), ('hysteria2', REPAIRED[4][1]), ('snell', REPAIRED[9][1]),
                 ('vless', {**REPAIRED[-2][1], 'tls': True}), REPAIRED[-1][:2]]
        nodes = [{'server': '127.0.0.1', 'port': 1, 'name': 'n', 'type': kind, **({'uuid': UUID} if kind == 'vless' else {}),
                  **options} for kind, options in cases]
        with ThreadPoolExecutor(3) as pool:
            for number, (accepted, output) in enumerate(pool.map(lambda node: self.accepts([node]), nodes)):
                with self.subTest(cases[number]):
                    self.assertFalse(accepted)
                    self.assertIn('level=error', output)
                    if number < len(cases) - 8:
                        with self.assertRaises(UnblockError):
                            make(nodes[number])

    def test_one_public_node_cannot_end_the_core(self):
        """The reason for the limits of mKCP: the core divides 1000 by the interval on the first connection."""
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            door = sock.getsockname()[1]
        kind, given, _ = MISREAD[0]
        proxy = {'name': 'n', 'type': kind, 'server': '127.0.0.1', 'port': 9, 'uuid': UUID, 'alterId': 0, 'cipher': 'auto', **given}
        core = subprocess.Popen(self.command(proxies=[proxy], rules=['MATCH,n'], **{
            'mixed-port': door, 'bind-address': '127.0.0.1'}), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(core.wait, 5)
        self.addCleanup(core.kill)
        deadline = time.monotonic() + 10
        while core.poll() is None and time.monotonic() < deadline:
            connection = http.client.HTTPConnection('127.0.0.1', door, timeout=2)
            try:
                connection.request('GET', 'http://192.0.2.1/')
                connection.getresponse()
            except (OSError, http.client.HTTPException):
                time.sleep(0.1)
            finally:
                connection.close()
        self.assertNotIn(core.poll(), (None, 0))


if __name__ == '__main__':
    unittest.main()
