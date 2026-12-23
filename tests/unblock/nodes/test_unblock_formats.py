"""Pasted text, subscriptions and client files: exact nodes, line numbers, limits.

One live test needs a verified Mihomo core: set PROXY_WORKBENCH_TEST_CORE_DATA to
its data folder. It loads a configuration and opens no connection.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import time
import traceback
import unittest
from unittest import mock
import zlib

from proxy_workbench.unblock.nodes import formats
from proxy_workbench.unblock.nodes.formats import Skip, parse
from proxy_workbench.unblock.nodes.model import UnblockError


CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
UUID = 'b831381d-6324-4d53-ad4f-8cda48b30811'
PBK = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
A, B = 'trojan://pa@a.example:443#A', 'trojan://pb@b.example:443#B'


def key(number):
    return base64.b64encode(bytes([number]) * 32).decode()


def b64(text):
    return base64.b64encode(text.encode()).decode()


CLASH = '''\
# A comment
mixed-port: 7890
base: &base
  type: vless
  uuid: %s
  udp: true      # trailing comment
  tls: true
extra: &extra {client-fingerprint: firefox, network: tcp}
proxies:
  - name: "Flag \\U0001F1F3\\U0001F1F1 \\"x\\""
    <<: *base
    server: a.example
    port: 443
    reality-opts:
      public-key: %s
      short-id: 0123
  - {name: 'it''s # not a comment', <<: [*base, *extra], server: 2001:db8::1, port: 443, udp: false}
  - name: broken
    type: vless
     server: a.example
  -   name: Сервер
      type: vmess
      server: b.example
      port: 80
      uuid: %s
      alterId: 0
      cipher: auto
      network: ws
      ws-opts:
        path: "/a,b: c"
        headers:
          Host: h.example
  - { name: flow, type: ss, server: 1.2.3.4,
      port: 8388, # why not
      cipher: aes-128-gcm, "password": 'a b' }
  - name: no uuid
    type: vless
    server: a.example
    port: 1
  - name: hy
    type: hysteria2
    server: c.example
    port: 443
    password: 12345
    alpn:
    - h3
    obfs:
  - name: masque
    type: masque
    server: a.example
    port: 1
  - {name: out, type: direct}
proxy-groups:
  - {name: G, type: select, proxies: [a, b]}
rules:
  - MATCH,G
''' % (UUID, PBK, UUID)

SING_BOX = {
    'log': {'level': 'info'},
    'inbounds': [{'type': 'mixed', 'listen_port': 1}],
    'outbounds': [
        {'type': 'selector', 'tag': 'select', 'outbounds': ['v']},
        {'type': 'direct', 'tag': 'direct'},
        {'type': 'vless', 'tag': 'v', 'server': 'a.example', 'server_port': 443, 'uuid': UUID, 'flow': 'xtls-rprx-vision',
         'packet_encoding': 'xudp', 'detour': 'direct', 'tcp_fast_open': True,
         'tls': {'enabled': True, 'server_name': 's.example', 'utls': {'enabled': True, 'fingerprint': 'firefox'},
                 'reality': {'enabled': True, 'public_key': PBK, 'short_id': 'ab'}}},
        {'type': 'vmess', 'tag': 'm', 'server': 'a.example', 'server_port': 443, 'uuid': UUID, 'security': 'auto',
         'alter_id': 0, 'network': 'tcp', 'tls': {'enabled': True, 'alpn': 'h2', 'insecure': True},
         'transport': {'type': 'http', 'host': ['h.example'], 'path': '/h', 'method': 'PUT'},
         'multiplex': {'enabled': True, 'protocol': 'h2mux', 'max_streams': 8, 'brutal': {'enabled': True, 'up_mbps': 5}}},
        {'type': 'trojan', 'tag': 't', 'server': 'a.example', 'server_port': 443, 'password': 'p',
         'tls': {'enabled': True}, 'transport': {'type': 'ws', 'path': '/w', 'headers': {'Host': ['h.example']},
                                                 'max_early_data': 2048, 'early_data_header_name': 'Sec-WebSocket-Protocol'}},
        {'type': 'shadowsocks', 'tag': 's', 'method': 'aes-128-gcm', 'password': 'p', 'detour': 'st',
         'udp_over_tcp': {'enabled': True, 'version': 2}},
        {'type': 'shadowtls', 'tag': 'st', 'server': 'c.example', 'server_port': 8443, 'version': 3, 'password': 'q',
         'tls': {'enabled': True, 'server_name': 'www.example.com', 'utls': {'enabled': True, 'fingerprint': 'safari'}}},
        {'type': 'hysteria2', 'tag': 'h', 'server': 'a.example', 'server_ports': ['2080:3000', '4000:4000'],
         'server_port': 443, 'hop_interval': '1m30s', 'up_mbps': 100, 'password': 'p',
         'obfs': {'type': 'salamander', 'password': 'o'}, 'tls': {'enabled': True, 'server_name': 's.example'}},
        {'type': 'tuic', 'tag': 'u', 'server': 'a.example', 'server_port': 443, 'uuid': UUID, 'password': 'p',
         'congestion_control': 'bbr', 'zero_rtt_handshake': True, 'heartbeat': '10s', 'tls': {'enabled': True}},
        {'type': 'tuic', 'tag': 'u over streams', 'server': 'a.example', 'server_port': 443, 'uuid': UUID, 'password': 'p',
         'udp_over_stream': True, 'tls': {'enabled': True}},
        {'type': 'hysteria2', 'tag': 'gecko', 'server': 'b.example', 'server_port': 443, 'password': 'p',
         'obfs': {'type': 'gecko', 'password': 'o', 'min_packet_size': 600, 'max_packet_size': 1300}, 'tls': {'enabled': True}},
        {'type': 'hysteria2', 'tag': 'realm', 'password': 'p', 'tls': {'enabled': True, 'server_name': 's.example'},
         'realm': {'server_url': 'https://r.example:8443', 'token': 't', 'realm_id': 'cabin', 'stun_servers': 's1.example'}},
        {'type': 'hysteria2', 'tag': 'realm with a client', 'password': 'p', 'tls': {'enabled': True}, 'realm': {
            'server_url': 'https://r.example', 'realm_id': 'cabin', 'http_client': {'detour': 'v'}}},
        {'type': 'hysteria', 'tag': 'h1', 'server': 'a.example', 'server_port': 443, 'up_mbps': 10, 'down': '50 Mbps',
         'obfs': 'o', 'auth_str': 'a', 'hop_interval': '20s', 'server_ports': '2000:3000', 'tls': {
             'enabled': True, 'server_name': 's.example', 'alpn': ['h3']}},
        {'type': 'hysteria', 'tag': 'h1 without tls', 'server': 'a.example', 'server_port': 1, 'up_mbps': 1, 'down_mbps': 1},
        {'type': 'shadowsocksr', 'tag': 'r', 'server': 'a.example', 'server_port': 443, 'method': 'aes-128-cfb',
         'password': 'p', 'obfs': 'http_simple', 'obfs_param': 'h.example', 'protocol': 'auth_chain_a', 'protocol_param': '1:x'},
        {'type': 'snell', 'tag': 'n4', 'server': 'a.example', 'server_port': 1, 'version': 4, 'psk': 'p', 'reuse': True,
         'obfs_mode': 'http', 'obfs_host': 'h.example'},
        {'type': 'snell', 'tag': 'n6', 'server': 'a.example', 'server_port': 1, 'version': 6, 'psk': 'p' * 12, 'userkey': 'u',
         'mode': 'unshaped', 'network': 'tcp'},
        {'type': 'anytls', 'tag': 'a', 'server': 'a.example', 'server_port': 443, 'password': 'p',
         'idle_session_timeout': '30s', 'tls': {'enabled': True}},
        {'type': 'socks', 'tag': 'k', 'server': 'a.example', 'server_port': 1080, 'username': 'u', 'password': 'p'},
        {'type': 'socks', 'tag': 'k4', 'server': 'a.example', 'server_port': 1080, 'version': '4'},
        {'type': 'vless', 'tag': 'chained', 'server': 'a.example', 'server_port': 1, 'uuid': UUID, 'detour': 'v'},
        {'type': 'vless', 'tag': 'quic', 'server': 'a.example', 'server_port': 1, 'uuid': UUID,
         'transport': {'type': 'quic'}},
        {'type': 'wireguard', 'tag': 'old', 'server': 'a.example', 'server_port': 1, 'local_address': ['10.0.0.2/32'],
         'private_key': key(1), 'peer_public_key': key(2), 'reserved': [1, 2, 3], 'mtu': 1280}],
    'endpoints': [
        {'type': 'wireguard', 'tag': 'wg', 'address': ['10.0.0.2/32', 'fd00::2/128'], 'private_key': key(1), 'mtu': 1408,
         'peers': [{'address': '192.0.2.1', 'port': 51820, 'public_key': key(2), 'pre_shared_key': key(3),
                    'allowed_ips': ['0.0.0.0/0'], 'persistent_keepalive_interval': 25}]}],
}


def base(kind, server='a.example', port=443, **options):
    return {'type': kind, 'server': server, 'port': port, **{name.replace('_', '-'): value for name, value in options.items()}}


SING_BOX_NODES = {
    'v': base('vless', uuid=UUID, flow='xtls-rprx-vision', network='tcp', udp=True, tfo=True, tls=True,
              packet_encoding='xudp', servername='s.example', client_fingerprint='firefox',
              reality_opts={'public-key': PBK, 'short-id': 'ab'}),
    'm': base('vmess', uuid=UUID, cipher='auto', alterId=0, tls=True, alpn=['h2'], skip_cert_verify=True, network='h2',
              h2_opts={'path': '/h', 'host': ['h.example']},
              smux={'enabled': True, 'protocol': 'h2mux', 'max-streams': 8, 'brutal-opts': {'enabled': True, 'up': '5'}}),
    't': base('trojan', password='p', udp=True, network='ws', ws_opts={
        'path': '/w', 'headers': {'Host': 'h.example'}, 'max-early-data': 2048,
        'early-data-header-name': 'Sec-WebSocket-Protocol'}),
    's': base('ss', 'c.example', 8443, cipher='aes-128-gcm', password='p', udp=True, udp_over_tcp=True,
              udp_over_tcp_version=2, plugin='shadow-tls', client_fingerprint='safari',
              plugin_opts={'host': 'www.example.com', 'password': 'q', 'version': 3}),
    'h': base('hysteria2', password='p', ports='2080-3000,4000-4000', hop_interval='90', up='100', obfs='salamander',
              obfs_password='o', sni='s.example'),
    'u': base('tuic', uuid=UUID, password='p', congestion_controller='bbr', reduce_rtt=True, heartbeat_interval=10000),
    'u over streams': base('tuic', uuid=UUID, password='p', udp_over_stream=True, udp_over_stream_version=2),
    'gecko': base('hysteria2', 'b.example', password='p', obfs='gecko', obfs_password='o', obfs_min_packet_size=600,
                  obfs_max_packet_size=1300),
    'realm': base('hysteria2', 'r.example', 8443, password='p', sni='s.example', realm_opts={
        'enable': True, 'server-url': 'https://r.example:8443', 'token': 't', 'realm-id': 'cabin',
        'stun-servers': ['s1.example']}),
    'h1': base('hysteria', up='10', down='50', obfs='o', auth_str='a', hop_interval='20', ports='2000-3000',
               sni='s.example', alpn=['h3'], udp=True),
    'r': base('ssr', cipher='aes-128-cfb', password='p', obfs='http_simple', obfs_param='h.example',
              protocol='auth_chain_a', protocol_param='1:x', udp=True),
    'n4': base('snell', port=1, version=4, psk='p', reuse=True, udp=True, obfs_opts={'mode': 'http', 'host': 'h.example'}),
    'n6': base('snell', port=1, version=6, psk='p' * 12, userkey='u', mode='unshaped'),
    'a': base('anytls', password='p', udp=True, idle_session_timeout=30),
    'k': base('socks5', port=1080, username='u', password='p', udp=True),
    'old': base('wireguard', port=1, udp=True, ip='10.0.0.2', private_key=key(1), public_key=key(2), reserved=[1, 2, 3],
                mtu=1280),
    'wg': base('wireguard', '192.0.2.1', 51820, udp=True, ip='10.0.0.2', ipv6='fd00::2', private_key=key(1),
               public_key=key(2), pre_shared_key=key(3), allowed_ips=['0.0.0.0/0'], persistent_keepalive=25, mtu=1408),
}


def xray(protocol, settings, tag='proxy', **stream):
    out = {'protocol': protocol, 'tag': tag, 'settings': settings}
    return {**out, 'streamSettings': stream} if stream else out


CERT = ['-----BEGIN CERTIFICATE-----', *base64.encodebytes(bytes(range(200))).decode().split(), '-----END CERTIFICATE-----']
NESTED = {'vnext': [{'address': 'a.example', 'port': 443, 'users': [
    {'id': UUID, 'encryption': 'none', 'flow': 'xtls-rprx-vision'}]}]}
FRAGMENT = xray('freedom', {'fragment': {'packets': 'tlshello'}}, 'fragment')
REALITY = {'serverName': 's.example', 'publicKey': PBK, 'shortId': 'ab', 'fingerprint': 'chrome', 'spiderX': '/'}
XRAY = [
    (xray('vless', NESTED, network='tcp', security='reality', realitySettings=REALITY,
          sockopt={'dialerProxy': 'fragment'}),
     base('vless', uuid=UUID, flow='xtls-rprx-vision', network='tcp', udp=True, tls=True, servername='s.example',
          client_fingerprint='chrome', reality_opts={'public-key': PBK, 'short-id': 'ab', 'spider-x': '/'})),
    (xray('vless', {'address': 'a.example', 'port': 443, 'id': UUID, 'encryption': 'none'}, network='xhttp',
          security='tls', tlsSettings={'serverName': 's.example', 'alpn': ['h2'], 'pinnedPeerCertSha256': 'ab' * 32},
          xhttpSettings={'path': '/x', 'host': 'h.example', 'mode': 'auto', 'xPaddingBytes': '1-2',     # `extra` replaces it.
                         'extra': {'xmux': {'maxConcurrency': 1}, 'xPaddingBytes': '100-200'}}),
     base('vless', uuid=UUID, network='xhttp', udp=True, tls=True, servername='s.example', client_fingerprint='chrome',
          alpn=['h2'], fingerprint='ab' * 32, xhttp_opts={
              'path': '/x', 'host': 'h.example', 'mode': 'auto', 'x-padding-bytes': '100-200',
              'reuse-settings': {'max-concurrency': '1'}})),
    (xray('vmess', {'vnext': [{'address': 'a.example', 'port': 80, 'users': [{'id': UUID, 'alterId': 0, 'security': 'auto'}]}]},
          network='raw', rawSettings={'header': {'type': 'http', 'request': {
              'path': ['/a', '/b'], 'method': 'GET', 'headers': {'Host': ['h.example', 'i.example']}}}}),
     base('vmess', port=80, uuid=UUID, alterId=0, cipher='auto', udp=True, network='http', packet_encoding='xudp', http_opts={
         'path': ['/a', '/b'], 'method': 'GET', 'headers': {'Host': ['h.example', 'i.example']}})),
    (xray('trojan', {'servers': [{'address': 'a.example', 'port': 443, 'password': 'p'}]}, network='ws', security='tls',
          wsSettings={'path': '/w?ed=2048', 'headers': {'host': 'h.example'}}),
     base('trojan', password='p', udp=True, network='ws', client_fingerprint='chrome', ws_opts={
         'path': '/w', 'headers': {'Host': 'h.example'}, 'max-early-data': 2048,
         'early-data-header-name': 'Sec-WebSocket-Protocol'})),
    (xray('shadowsocks', {'servers': [{'address': 'a.example', 'port': 443, 'method': 'aes-128-gcm', 'password': 'p',
                                       'uot': True}]}),
     base('ss', cipher='aes-128-gcm', password='p', udp=True, udp_over_tcp=True)),
    (xray('vless', {'address': 'a.example', 'port': 443, 'id': UUID, 'encryption': 'none'}, network='xhttp', security='tls',
          tlsSettings={'serverName': 's.example', 'verifyPeerCertByName': 'c.example'}, xhttpSettings={
              'path': '/x', 'extra': {'downloadSettings': {'address': 'd.example', 'port': 80, 'network': 'xhttp',
                                                           'security': 'none', 'xhttpSettings': {'path': '/x', 'extra': None}}}}),
     base('vless', uuid=UUID, network='xhttp', udp=True, tls=True, servername='s.example', client_fingerprint='chrome',
          name_cert_verify='c.example', xhttp_opts={'path': '/x', 'download-settings': {
              'server': 'd.example', 'port': 80, 'path': '/x', 'host': 'd.example', 'tls': False, 'alpn': ['http/1.1'],
              'name-cert-verify': ''}})),
    (xray('vless', {'address': 'a.example', 'port': 443, 'id': UUID, 'encryption': 'none'}, network='splithttp',
          splithttpSettings={'path': '/x', 'extra': None}),
     base('vless', uuid=UUID, network='xhttp', udp=True, alpn=['http/1.1'], xhttp_opts={'path': '/x'})),
    (xray('vmess', {'address': 'a.example', 'port': 443, 'id': UUID}, network='mkcp', kcpSettings={
        'mtu': 1350, 'tti': 20, 'uplinkCapacity': 5, 'downlinkCapacity': 20, 'congestion': True, 'readBufferSize': 2,
        'header': {'type': 'srtp'}, 'seed': 's'}),
     base('vmess', uuid=UUID, alterId=0, cipher='auto', udp=True, network='mkcp', packet_encoding='xudp', mkcp_opts={
         'mtu': 1350, 'tti': 20, 'uplink-capacity': 5, 'downlink-capacity': 20, 'congestion': True, 'header': 'srtp',
         'seed': 's'})),
    (xray('vmess', {'address': 'a.example', 'port': 443, 'id': UUID}, network='kcp', kcpSettings={'mtu': 1350}, finalmask={
        'udp': [{'type': 'mkcp-legacy', 'settings': {'value': 's'}}, {'type': 'mkcp-legacy', 'settings': {'header': 'utp'}}]}),
     base('vmess', uuid=UUID, alterId=0, cipher='auto', udp=True, network='mkcp', packet_encoding='xudp', mkcp_opts={
         'mtu': 1350, 'header': 'utp', 'seed': 's'})),
    (xray('socks', {'servers': [{'address': 'a.example', 'port': 443, 'users': [{'user': 'u', 'pass': 'p'}]}]}),
     base('socks5', username='u', password='p', udp=True)),
    (xray('http', {'address': 'a.example', 'port': 443, 'user': 'u', 'pass': 'p'}, security='tls'),
     base('http', username='u', password='p', tls=True)),
    (xray('hysteria', {'version': 2, 'address': 'a.example', 'port': 443}, network='hysteria', security='tls',
          tlsSettings={'serverName': 's.example'}, hysteriaSettings={'version': 2, 'auth': 'p'},
          finalmask={'udp': [{'type': 'salamander', 'settings': {'password': 'o'}}]}),
     base('hysteria2', password='p', sni='s.example', obfs='salamander', obfs_password='o')),
    (xray('wireguard', {'secretKey': key(1), 'address': ['10.0.0.2/32'], 'reserved': [1, 2, 3], 'peers': [
        {'endpoint': '[2001:db8::1]:51820', 'publicKey': key(2), 'keepAlive': 5}], 'remoteDNS': ['1.1.1.1']}),
     base('wireguard', '2001:db8::1', 51820, udp=True, ip='10.0.0.2', private_key=key(1), public_key=key(2),
          reserved=[1, 2, 3], persistent_keepalive=5, dns=['1.1.1.1'], remote_dns_resolve=True)),
    (xray('vless', {'address': '192.0.2.1', 'port': 443, 'id': UUID, 'encryption': 'none'}, network='grpc', security='tls',
          tlsSettings={'serverName': 's.example', 'fingerprint': 'chrome', 'certificates': [
              {'usage': 'verify', 'certificate': CERT}]}, grpcSettings={'serviceName': '', 'multiMode': True}),
     base('vless', '192.0.2.1', uuid=UUID, network='grpc', udp=True, tls=True, servername='s.example',
          client_fingerprint='chrome', fingerprint=hashlib.sha256(bytes(range(200))).hexdigest(),
          grpc_opts={'grpc-service-name': '//Tun'})),
]

CONF = f'''\
# Name = Дом
[Interface]
PrivateKey = {key(1)}
Address = 10.8.1.2/32, fd00::2/128
DNS = 1.1.1.1, home.lan, 2606:4700:4700::1111
MTU = 1280
#ListenPort = 1

[Peer]
PublicKey = {key(2)}   # the server
PresharedKey = {key(3)}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = [2001:db8::5]:51820
PersistentKeepalive = 25
'''
CONF_NODE = base('wireguard', '2001:db8::5', 51820, udp=True, ip='10.8.1.2', ipv6='fd00::2', private_key=key(1),
                 public_key=key(2), pre_shared_key=key(3), allowed_ips=['0.0.0.0/0', '::/0'], persistent_keepalive=25,
                 mtu=1280, dns=['1.1.1.1', '2606:4700:4700::1111'], remote_dns_resolve=True)
AWG = {'Jc': '4', 'Jmin': '40', 'Jmax': '70', 'S1': '15', 'S2': '20', 'S3': '1', 'S4': '2', 'H1': '5-9', 'H2': '2',
       'H3': '3', 'H4': '4', 'I1': '<b 0xc0ff><r 10>', 'I2': '', 'J1': '<b 0x01>', 'Itime': '9'}


def qt(text):
    return 'vpn://' + base64.urlsafe_b64encode(
        len(text.encode()).to_bytes(4, 'big') + zlib.compress(text.encode())).decode().rstrip('=')


class Case(unittest.TestCase):
    maxDiff = None

    def fails(self, code):
        return self.assertRaisesRegex(UnblockError, f'^{code}$')

    def servers(self, text):
        return [node.server for node in parse(text).nodes]


class Text(Case):
    def test_links_of_a_message_and_their_lines(self):
        text = (f'Привет! Вот ключи:\r\n\r\n# comment\r\n- `{A}`\r\nпробуй {B.split("#")[0]} сейчас\r\nvless://broken\r\n'
                f'juicity://YWJj\r\nhttps://a.example/sub\r\nsub://aHR0cA\r\n<code>ss://{b64("aes-128-gcm:p")}@c.example:1#C d</code>'
                f'  tuic://t@d.example:2#D https://t.me/x\r\n{A}\r\n')
        result = parse(text)
        self.assertEqual([(node.name, node.server) for node in result.nodes], [
            ('A', 'a.example'), ('trojan b.example', 'b.example'), ('C d', 'c.example'), ('D https://t.me/x', 'd.example')])
        self.assertEqual(result.skipped, (
            Skip(1, 'not_a_link'), Skip(6, 'invalid_link'), Skip(7, 'unsupported_type'), Skip(8, 'subscription_link'),
            Skip(9, 'subscription_link'), Skip(11, 'duplicate')))
        self.assertEqual(result.kind, 'links')

    def test_base64_in_every_wrapping(self):
        body = f'{A}\n{B}\n# ünï?>~\n'
        packed = b64(body)
        self.assertTrue(set('+/') & set(packed))
        lines = '\n'.join(textwrap.wrap(packed, 20))
        for title, text in {
                'plain': packed, 'wrapped': lines, 'crlf': lines.replace('\n', '\r\n').encode(),
                'url-safe without padding': packed.replace('+', '-').replace('/', '_').rstrip('='),
                'twice': b64(packed), 'byte order mark': b'\xef\xbb\xbf' + packed.encode()}.items():
            with self.subTest(title):
                result = parse(text)
                self.assertEqual([node.server for node in result.nodes], ['a.example', 'b.example'])
                self.assertEqual(result.kind, 'base64')
        result = parse(f'{b64(A)}\n{b64(B)}\n')
        self.assertEqual((len(result.nodes), result.skipped, result.kind), (2, (), 'base64'))
        self.assertEqual(parse(b64('proxies:\n- {name: x, type: trojan, server: a.example, port: 1, password: p}')).kind,
                         'clash')

    def test_encodings(self):
        self.assertEqual(self.servers(A.encode('utf-16')), ['a.example'])
        self.assertEqual(self.servers(b'\xf0junk\n' + A.encode()), ['a.example'])

    def test_source_marks_every_node(self):
        for text in (A, CLASH, json.dumps(SING_BOX), CONF, qt(CONF)):
            self.assertEqual({node.source for node in parse(text, 'public').nodes}, {'public'})
            self.assertEqual({node.source for node in parse(text).nodes}, {'personal'})
        with self.fails('invalid_field'):
            parse(A, 'friend')

    def test_nothing_recognized(self):
        for text, detail in (('', None), (' \n\n', None), ('просто текст', 'not_a_link'), ('<!doctype html><p>', 'not_a_link'),
                             ('juicity://YWJj', 'unsupported_type'), ('{"a": 1}', 'unsupported_format'), ('{"a": ', 'not_a_link'),
                             ('[1, null]', 'invalid_entry'), ('proxies:\n', None), ('proxies: []', None), ('vpn://AAAA', 'invalid_link'),
                             ('{"outbounds": [{"type": "direct"}]}', None), ('[Peer]\nPublicKey = x', 'invalid_credentials'),
                             (b'\x00\x01\x02', 'not_a_link'), (None, None), ('proxies:\n\t- name: x', None)):
            with self.subTest(text), self.fails('nothing_recognized') as caught:
                parse(text)
            if detail:
                self.assertEqual(caught.exception.detail, detail)

    def test_limits(self):
        with self.fails('too_large'):
            parse('#' * (formats.MAX_BYTES + 1))
        with self.fails('too_large'):
            parse('\r' * formats.MAX_LINES + '\n\n' + A)
        text = '\n'.join(f'trojan://p@h{number}.example:1#same' for number in range(9))
        with mock.patch.object(formats, 'MAX_NODES', 4):
            result = parse(text)
        self.assertEqual([node.name for node in result.nodes], ['same', 'same (2)', 'same (3)', 'same (4)'])
        self.assertEqual(result.skipped, (Skip(5, 'too_many_nodes'),))

    def test_hostile_files_end_quickly(self):
        spaces = b' ' * (formats.MAX_BYTES - 1)
        swollen = 'vpn://' + base64.b64encode(bytes(4) + zlib.compress(spaces)).decode() + '\n'
        bomb = 'a0: &a0 [x, x, x, x, x, x, x, x]\n' + ''.join(
            f'a{n}: &a{n} [{", ".join([f"*a{n - 1}"] * 8)}]\n' for n in range(1, 30))
        entry = '- {name: *a29, type: ss, server: *a29, port: 1, cipher: *a29, password: p, udp: *a29, dialer-proxy: *a29}\n'
        started = time.process_time()
        for title, text in {
                'aliases': bomb + 'proxies:\n' + entry + '- {type: trojan, server: a.example, port: 1, password: p}\n',
                'deep flow': 'proxies: ' + '[' * 100000, 'deep json': '[' * 100000,
                'deep blocks': 'proxies:\n' + ''.join(' ' * n + '- a:\n' for n in range(500)) + '- {type: trojan, server: a.example, port: 1, password: p}',
                'open quote': 'proxies:\n' + '- {name: "x\n' * 5000, 'open string': '{"' + '\\"' * 200000,
                'open comment': '{' + '/* ' * 200000, 'open quotes': 'proxies:\n- ' + "'" * 200000, 'spaces': 'proxies:\n- name: ' + 'x ' * 200000,
                'space run': 'proxies:\n- a' + ' ' * 100000 + 'b', 'links in one line': 'ss://' * 400000,
                'compressed spaces': swollen * 60, 'merges': 'x: &x {' + ', '.join(f'k{n}: 1' for n in range(500))
                + '}\nproxies:\n' + ('- <<: [' + ', '.join(['*x'] * 2000) + ']\n') * 100,
                'slashes': '/' * 300000, 'base64': 'A' * 300000, 'colons': '- ' + 'a:' * 200000}.items():
            with self.subTest(title):
                try:
                    self.assertEqual(self.servers(text), ['a.example'])
                except UnblockError as exc:
                    self.assertEqual(exc.code, 'nothing_recognized')
                    self.assertNotIn(title, ('aliases', 'deep blocks'))
        self.assertLess(time.process_time() - started, 8)

    def test_one_damaged_key_leaves_the_others(self):
        lines = '[Interface]\n' * (formats.MAX_LINES + 1)
        self.assertEqual(self.servers(f'{qt(lines)}\n{A}'), ['a.example'])
        self.assertEqual(parse(f'{qt(lines)}\n{A}').skipped, (Skip(1, 'too_large'),))
        swollen = qt(' ' * (formats.MAX_BYTES - 5))         # The next key is over the common limit.
        result = parse(f'{A}\n{swollen}\n{qt(CONF)}\n{B}')
        self.assertEqual([node.server for node in result.nodes], ['a.example'])
        self.assertEqual(result.skipped[-1].code, 'too_many_nodes')

    def test_a_long_list_of_failures_ends(self):
        with mock.patch.object(formats, 'MAX_ENTRIES', 3):
            result = parse(f'{A}\nvless://x\nvless://x\n{B}')
        self.assertEqual((len(result.nodes), result.skipped), (1, (
            Skip(2, 'invalid_link'), Skip(3, 'invalid_link'), Skip(4, 'too_many_nodes'))))

    def test_every_port_of_a_mieru_link_counts(self):
        link = 'mierus://u:p@a.example?' + '&'.join('port=1&protocol=TCP' for _ in range(3))
        with mock.patch.object(formats, 'MAX_ENTRIES', 5):
            result = parse('\n'.join([link] * 3))
        self.assertEqual([skip.code for skip in result.skipped], ['duplicate'] * 5 + ['too_many_nodes'])

    def test_keys_that_only_the_core_can_check_are_not_taken_from_strangers(self):
        text = json.dumps({'proxies': [
            {'name': 'p', 'type': 'ssh', 'server': 'a.example', 'port': 22, 'username': 'u', 'password': 'p'},
            {'name': 'h', 'type': 'ssh', 'server': 'b.example', 'port': 22, 'username': 'u', 'host-key': [
                'ecdsa-sha2-nistp256 ' + base64.b64encode(b'\0\0\0\x13ecdsa-sha2-nistp256' + bytes(77)).decode()]}]})
        self.assertEqual(self.servers(text), ['a.example', 'b.example'])
        result = parse(text, 'public')
        self.assertEqual([node.server for node in result.nodes], ['a.example'])
        self.assertEqual(result.skipped, (Skip(None, 'unsupported_key_file'),))

    def test_errors_hold_no_text(self):
        for text in ('vless://topsecret', '{"outbounds": [{"type": "vless", "uuid": "topsecret"}]}', 'proxies:\n- topsecret: [',
                     f'[Interface]\nPrivateKey = topsecret\n[Peer]\nEndpoint = a.example:1', b64('topsecret topsecret')):
            with self.subTest(text[:20]):
                with self.assertRaises(UnblockError) as caught:
                    parse(text)
                self.assertNotIn('topsecret', ''.join(traceback.format_exception(caught.exception)) + repr(caught.exception.detail))
                self.assertNotIn('topsecret', repr(parse(f'{A}\n{text}') if '\n' not in text and text[0] != '{' else ''))
        self.assertNotIn('pa', repr(parse(A).nodes))


class Clash(Case):
    def test_a_real_file(self):
        result = parse(CLASH)
        self.assertEqual(result.kind, 'clash')
        common = {'uuid': UUID, 'tls': True, 'network': 'tcp'}
        self.assertEqual([(node.name, node.options) for node in result.nodes], [
            ('Flag 🇳🇱 "x"', base('vless', **common, udp=True, client_fingerprint='chrome',
                                reality_opts={'public-key': PBK, 'short-id': '0123'})),
            ("it's # not a comment", base('vless', '2001:db8::1', **common, client_fingerprint='firefox')),
            ('Сервер', base('vmess', 'b.example', 80, uuid=UUID, alterId=0, cipher='auto', network='ws', ws_opts={
                'path': '/a,b: c', 'headers': {'Host': 'h.example'}})),
            ('flow', base('ss', '1.2.3.4', 8388, cipher='aes-128-gcm', password='a b')),
            ('hy', base('hysteria2', 'c.example', password='12345', alpn=['h3']))])
        lines = CLASH.split('\n')
        self.assertEqual([(lines[skip.line - 1].strip(), skip.code) for skip in result.skipped], [
            ('- name: broken', 'invalid_yaml'), ('- name: no uuid', 'invalid_credentials'),
            ('- name: masque', 'unsupported_type')])

    def test_other_shapes_of_the_section(self):
        entry = '{name: x, type: trojan, server: a.example, port: 1, password: p}'
        block = '- name: x\n  type: trojan\n  server: a.example\n  port: 1\n  password: p\n'
        for title, text in {
                'flow list': f'proxies: [{entry}]', 'flow list over lines': f'proxies: [\n  {entry},\n]\nrules: []',
                'no indent': 'proxies:\n' + block, 'fragment': block, 'indented fragment': textwrap.indent(block, '    '),
                'old name': f'Proxy:\n- {entry}', 'windows lines': ('proxies:\n' + block).replace('\n', '\r\n'),
                'quoted key': '"proxies":\n' + block, 'indented file': textwrap.indent('proxies:\n' + block, '  '),
                'json': json.dumps({'proxies': [base('trojan', port=1, name='x', password='p')]}),
                'json list': json.dumps([base('trojan', port=1, name='x', password='p')]),
                'whole file in braces': f'{{mode: rule, proxies: [{entry}]}}',
                'after a broken section': f'rules:\n  - "x\n   bad: [\nproxies:\n- {entry}'}.items():
            with self.subTest(title):
                result = parse(text)
                self.assertEqual([(node.name, node.options) for node in result.nodes], [
                    ('x', base('trojan', port=1, password='p'))])
                self.assertEqual((result.kind, result.skipped), ('clash', ()))
        self.assertEqual(parse('- name: x\n- {type: trojan, server: a.example, port: 1, password: p}').skipped,
                         (Skip(1, 'unsupported_type'),))

    def test_scalars(self):
        text = '''\
proxies:
- name: key
  type: ssh
  server: a.example
  port: "22"
  username: ~
  username: null-user
  private-key: |
    -----BEGIN PRIVATE KEY-----
    MC4CAQAwBQYDK2VwBCIEIAABAgMEBQYHCAkKCwwNDg8Q

    ERITFBUWFxgZGhscHR4f
    -----END PRIVATE KEY-----
  password: a#b:c  # comment
- name: >-
    two
    lines
  type: http
  server: a.example
  port: 80
  username: 'it''s'
  password: "tab\\tnew\\x41\\ud83d\\ude80"
- {name: http://x/?a#b, type: trojan, server: a.example, port: 1, password: 1e5, sni: 0x10, tls: true}
'''
        nodes = parse(text).nodes
        self.assertEqual([node.name for node in nodes], ['key', 'two lines', 'http://x/?a#b'])
        self.assertEqual(nodes[0].options, base(
            'ssh', port=22, username='null-user', password='a#b:c',
            private_key='-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIAABAgMEBQYHCAkKCwwNDg8Q\n\n'
                        'ERITFBUWFxgZGhscHR4f\n-----END PRIVATE KEY-----\n'))
        self.assertEqual((nodes[1].options['username'], nodes[1].options['password']), ("it's", 'tab\tnewA🚀'))
        self.assertEqual((nodes[2].options['password'], nodes[2].options['sni']), ('1e5', '0x10'))

    def test_chains_and_old_keys(self):
        def entry(name, **options):
            return {'name': name, 'type': 'vmess', 'server': 'a.example', 'port': 1, 'uuid': UUID, 'cipher': 'auto', **options}
        result = parse(json.dumps({'proxies': [
            {'name': 'out', 'type': 'direct'}, entry('1', **{'dialer-proxy': 'out'}), entry('2', **{'dialer-proxy': '1'}),
            entry('3', network='ws', **{'ws-path': '/w', 'ws-headers': {'Host': 'h.example'}, 'packet_addr': True}),
            {'name': '4', 'type': 'wireguard', 'private-key': key(1), 'ip': '10.0.0.2', 'peers': [
                {'server': 'b.example', 'port': 2, 'public-key': key(2), 'allowed-ips': ['0.0.0.0/0']}]},
            'text', {'name': '5', 'type': 'trojan', 'server': 'a.example', 'port': 1, 'password': 'p', 'certificate': 'x'}]}))
        self.assertEqual([node.name for node in result.nodes], ['1', '3', '4'])
        self.assertEqual(result.nodes[1].options, base(
            'vmess', port=1, uuid=UUID, cipher='auto', alterId=0, network='ws', packet_encoding='packetaddr',
            ws_opts={'path': '/w', 'headers': {'Host': 'h.example'}}))
        self.assertEqual((result.nodes[2].server, result.nodes[2].options['public-key']), ('b.example', key(2)))
        self.assertEqual([skip.code for skip in result.skipped], ['unsupported_chain', 'invalid_entry', 'unsupported_field'])
        for given, encoding in (({'xudp': True}, 'xudp'), ({'xudp': True, 'packet-addr': True}, 'xudp'), (
                {'packet-addr': True}, 'packetaddr'), ({'xudp': True, 'packet-encoding': 'packetaddr'}, 'packetaddr'), ({}, None)):
            node, = parse(json.dumps({'proxies': [entry('n', **given)]})).nodes
            self.assertEqual(node.options.get('packet-encoding'), encoding)


    def test_kinds_that_have_no_link_or_other_names(self):
        def entry(kind, **options):
            return {'name': kind, 'type': kind, 'server': 'a.example', 'port': 443, **{
                name.replace('_', '-'): value for name, value in options.items()}}
        result = parse(json.dumps({'proxies': [
            entry('snell', psk='p', version=3, udp=True, obfs_opts={'mode': 'tls', 'host': 'h.example'}),
            {'name': 'mieru', 'type': 'mieru', 'server': 'a.example', 'port-range': '2090-2099', 'transport': 'TCP',
             'username': 'u', 'password': 'p', 'udp': True},
            {**entry('hysteria', up='1', up_speed=20, down_speed=40, obfs_protocol='wechat-video'), 'auth_str': 'a'},
            entry('vmess', uuid=UUID, alterId=0, cipher='auto', network='mkcp', mkcp_opts={'seed': 's', 'header': 'none'}),
            entry('hysteria2', password='p', realm_opts={'enable': True, 'server-url': 'https://a.example', 'realm-id': 'x',
                                                         'stun-servers': ['s1.example:3478'], 'certificate': 'x'})]}))
        self.assertEqual([node.options for node in result.nodes], [
            base('snell', psk='p', version=3, udp=True, obfs_opts={'mode': 'tls', 'host': 'h.example'}),
            base('mieru', port=2090, port_range='2090-2099', transport='TCP', username='u', password='p', udp=True),
            base('hysteria', up='20', down='40', auth_str='a', protocol='wechat-video', udp=True),
            base('vmess', uuid=UUID, alterId=0, cipher='auto', network='mkcp', mkcp_opts={'seed': 's'}),
            base('hysteria2', password='p', realm_opts={'enable': True, 'server-url': 'https://a.example', 'realm-id': 'x',
                                                        'stun-servers': ['s1.example:3478']})])
        self.assertEqual(result.skipped, ())
        alone = base('ssr', cipher='rc4-md5', password='p', obfs='plain', protocol='origin')
        for text in (alone, [alone]):           # Xray files are also known by the word `protocol`.
            self.assertEqual([(node.options, parse(json.dumps(text)).kind) for node in parse(json.dumps(text)).nodes],
                             [(alone, 'clash')])


class Json(Case):
    def test_sing_box(self):
        result = parse(json.dumps(SING_BOX))
        self.assertEqual(result.kind, 'sing-box')
        self.assertEqual({node.name: node.options for node in result.nodes}, SING_BOX_NODES)
        self.assertEqual([skip.code for skip in result.skipped], [
            'unsupported_field', 'unsupported_security', 'unsupported_type', 'unsupported_chain', 'unsupported_transport'])

    def test_sing_box_certificates_become_pins(self):
        der = bytes(range(200))
        pem = '-----BEGIN CERTIFICATE-----\n' + base64.encodebytes(der).decode() + '-----END CERTIFICATE-----\n'
        out = {'type': 'trojan', 'tag': 't', 'server': 'a.example', 'server_port': 1, 'password': 'p'}
        for certificate in (pem.strip().split('\n'), pem, [pem]):
            node, = parse(json.dumps({'outbounds': [{**out, 'tls': {'enabled': True, 'certificate': certificate}}]})).nodes
            self.assertEqual(node.options['fingerprint'], hashlib.sha256(der).hexdigest())
        for tls in ({'enabled': True, 'certificate_public_key_sha256': 'x'}, {'enabled': False}):
            with self.fails('nothing_recognized'):
                parse(json.dumps({'outbounds': [{**out, 'tls': tls}]}))

    def test_short_forms_of_sing_box(self):
        out = {'type': 'shadowsocks', 'server': 'a.example', 'server_port': 1, 'method': 'aes-128-gcm', 'password': 'p',
               'udp_over_tcp': True, 'plugin': 'obfs-local', 'plugin_opts': 'obfs=http'}
        node, = parse(json.dumps(out)).nodes
        self.assertEqual((node.name, node.options), ('ss a.example', base(
            'ss', port=1, cipher='aes-128-gcm', password='p', udp=True, udp_over_tcp=True, plugin='obfs',
            plugin_opts={'mode': 'http'})))

    def test_grpc_without_a_name_in_sing_box(self):
        """sing-box and Xray call the path `//Tun`, the core would say `/GunService/Tun`."""
        out = {'type': 'vless', 'server': 'a.example', 'server_port': 1, 'uuid': UUID, 'transport': {'type': 'grpc'}}
        self.assertEqual(parse(json.dumps(out)).nodes[0].options['grpc-opts'], {'grpc-service-name': '//Tun'})
        clash = {'type': 'vless', 'server': 'a.example', 'port': 1, 'uuid': UUID, 'network': 'grpc'}
        self.assertEqual(parse(json.dumps(clash)).nodes[0].options['grpc-opts'], {'grpc-service-name': 'GunService'})

    def test_json_with_comments(self):
        text = '''{ // client
  "outbounds": [ /* one */ {"type": "trojan", "server": "a.example", "server_port": 1, "password": "a//b,]",
     "tls": {"enabled": true,}, "tag": "x # y",}, # last
  ],
}'''
        node, = parse(text).nodes
        self.assertEqual((node.name, node.options), ('x # y', base('trojan', port=1, password='a//b,]', udp=True)))

    def test_xray(self):
        for out, options in XRAY:
            with self.subTest(out['protocol'], network=out.get('streamSettings', {}).get('network')):
                result = parse(json.dumps({'outbounds': [out, FRAGMENT, xray('blackhole', {}, 'block')]}))
                self.assertEqual([(node.name, node.options) for node in result.nodes], [('proxy', options)])
                self.assertEqual((result.kind, result.skipped), ('xray', ()))
                self.assertEqual(parse(json.dumps(out)).nodes[0].options if 'sockopt' not in out.get('streamSettings', {})
                                 else options, options)

    def test_xray_masks(self):
        """Fragments and noise are cut on this side. Any other mask needs the same one on the server."""
        for mask, count in (('fragment', 1), ('noise', 1), ('sudoku', 0), ('header-custom', 0)):
            for side in ('tcp', 'udp'):
                out = xray('vless', NESTED, network='tcp', finalmask={side: [{'type': mask}]})
                with self.subTest(mask, side=side):
                    result = parse(f'[{json.dumps(out)}, {json.dumps(SING_BOX["outbounds"][8])}]')
                    self.assertEqual((len(result.nodes) - 1, len(result.skipped)), (count, 1 - count))

    def test_xray_list_of_configurations(self):
        def config(remarks, *outs):
            return {'remarks': remarks, 'dns': {}, 'outbounds': [*outs, xray('freedom', {}, 'direct')]}
        first, second = (xray('trojan', {'address': f'{name}.example', 'port': 1, 'password': 'p'}, name, security='tls')
                         for name in 'ab')
        chain = {**second, 'proxySettings': {'tag': 'a'}, 'tag': 'c'}
        masked = xray('vless', NESTED, network='kcp', finalmask={'udp': [{'type': 'mkcp-legacy'}]})
        result = parse(json.dumps([config('🇩🇪 Один', first), config('Два', first, second, chain, masked), 5]))
        self.assertEqual([(node.name, node.server) for node in result.nodes], [
            ('🇩🇪 Один', 'a.example'), ('Два b', 'b.example')])
        self.assertEqual([skip.code for skip in result.skipped],
                         ['duplicate', 'unsupported_chain', 'unsupported_transport', 'invalid_entry'])

    def test_sip008_and_single_objects(self):
        server = {'id': 'x', 'remarks': 'Имя', 'server': 'a.example', 'server_port': 8388, 'password': 'p',
                  'method': 'chacha20-ietf-poly1305', 'plugin': 'obfs-local', 'plugin_opts': 'obfs=http;obfs-host=h.example'}
        options = base('ss', port=8388, cipher='chacha20-ietf-poly1305', password='p', udp=True, plugin='obfs',
                       plugin_opts={'mode': 'http', 'host': 'h.example'})
        for text in ({'version': 1, 'servers': [server, {'server': 'b.example'}]}, server):
            result = parse(json.dumps(text))
            self.assertEqual([(node.name, node.options) for node in result.nodes], [('Имя', options)])
            self.assertEqual(result.kind, 'sip008')
        node, = parse(json.dumps({'ps': 'n', 'add': 'a.example', 'port': 1, 'id': UUID, 'net': 'tcp'})).nodes
        self.assertEqual((node.name, node.kind, node.port), ('n', 'vmess', 1))
        self.assertEqual(self.servers(json.dumps([A, B, 'junk'])), ['a.example', 'b.example'])


class WireGuard(Case):
    def test_wireguard(self):
        result = parse(CONF)
        self.assertEqual([(node.name, node.options) for node in result.nodes], [('Дом', CONF_NODE)])
        self.assertEqual((result.kind, result.skipped), ('wireguard', ()))

    def test_amneziawg(self):
        text = CONF.replace('MTU', '\n'.join(f'{name} = {value}' for name, value in AWG.items()) + '\nMTU')
        result = parse(text.replace(' = ', '='))
        self.assertEqual(result.kind, 'amneziawg')
        self.assertEqual(result.nodes[0].options, {**CONF_NODE, 'amnezia-wg-option': {
            'jc': 4, 'jmin': 40, 'jmax': 70, 's1': 15, 's2': 20, 's3': 1, 's4': 2, 'h1': '5-9', 'h2': '2', 'h3': '3',
            'h4': '4', 'i1': '<b 0xc0ff><r 10>', 'j1': '<b 0x01>', 'itime': 9}})

    def test_repeated_lines_add_up(self):
        text = CONF
        for name, first, second in (('Address', '10.8.1.2/32', 'fd00::2/128'), ('AllowedIPs', '0.0.0.0/0', '::/0'),
                                    ('DNS', '1.1.1.1, home.lan', '2606:4700:4700::1111')):
            self.assertIn(f'{name} = {first}, {second}', text)
            text = text.replace(f'{name} = {first}, {second}', f'{name} = {first}  # one\n{name.lower()} = {second}')
        self.assertEqual(parse(text).nodes[0].options, CONF_NODE)

    def test_several_peers_and_files(self):
        def conf(address, *peers):
            return f'[Interface]\nPrivateKey = {key(1)}\nAddress = {address}\nReserved = 1, 2, 3\n' + ''.join(
                f'\n# {name}\n[Peer]\nPublicKey = {key(2)}\nPersistentKeepalive = off\n{endpoint}\n' for name, endpoint in peers)
        result = parse(conf('10.0.0.2', ('one', 'Endpoint = a.example:1'), ('relay', ''), ('two', 'endpoint=b.example:2'))
                       + conf('10.0.0.3', ('three', 'Endpoint = c.example')) + conf('', ('bad', 'Endpoint = d.example:1')))
        self.assertEqual([(node.name, node.server, node.port, node.options['ip']) for node in result.nodes], [
            ('one', 'a.example', 1, '10.0.0.2'), ('two', 'b.example', 2, '10.0.0.2'), ('three', 'c.example', 51820, '10.0.0.3')])
        self.assertEqual(result.nodes[0].options['reserved'], [1, 2, 3])
        self.assertNotIn('persistent-keepalive', result.nodes[0].options)
        self.assertEqual([skip.code for skip in result.skipped], ['invalid_address'])

    def test_amnezia_keys(self):
        awg = json.dumps({'config': CONF.replace('MTU', 'Jc = 3\nMTU').replace('1.1.1.1', '$PRIMARY_DNS'), 'port': 1})
        body = {'description': 'Мой сервер', 'hostName': '192.0.2.1', 'containers': [
            {'container': 'amnezia-awg', 'awg': {'last_config': awg, 'isThirdPartyConfig': True}},
            {'container': 'amnezia-openvpn', 'openvpn': {'last_config': json.dumps({'config': 'client\ndev tun'})}},
            {'container': 'amnezia-xray', 'xray': {'last_config': json.dumps({'outbounds': [XRAY[0][0], FRAGMENT]})}}]}
        result = parse(qt(json.dumps(body, ensure_ascii=False)))
        self.assertEqual([(node.name, node.kind) for node in result.nodes], [
            ('Мой сервер awg', 'wireguard'), ('Мой сервер xray', 'vless')])
        self.assertEqual(result.nodes[0].options, {**CONF_NODE, 'dns': ['2606:4700:4700::1111'], 'amnezia-wg-option': {'jc': 3}})
        self.assertEqual((result.kind, result.skipped), ('amnezia', (Skip(1, 'unsupported_type'),)))
        # A plain file inside, uncompressed text, and a damaged key next to good ones.
        plain = 'vpn://' + base64.urlsafe_b64encode(CONF.replace('10.8.1.2', '10.8.1.3').encode()).decode()
        result = parse(f'{qt(CONF)}\nvpn://AAAA\n{plain}\n{A}')
        self.assertEqual([node.options.get('ip') for node in result.nodes], ['10.8.1.2', '10.8.1.3', None])
        self.assertEqual(result.skipped, (Skip(2, 'invalid_link'),))
        result = parse(f'{A}\n\n{qt(CONF.replace("10.8.1.2/32, fd00::2/128", "x"))}')
        self.assertEqual(result.skipped, (Skip(3, 'invalid_address'),))      # The line of the paste, not of the file inside.


@unittest.skipUnless(CORE_DATA, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with a verified core')
class Live(Case):
    def test_the_core_accepts_nodes_of_every_format(self):
        from proxy_workbench.vpn.distribution import resolve_pinned
        nodes = [node for text in (
            CLASH, json.dumps(SING_BOX), json.dumps({'outbounds': [out for out, _ in XRAY] + [FRAGMENT]}), CONF,
            CONF.replace('MTU', '\n'.join(f'{name} = {value}' for name, value in AWG.items()) + '\nMTU'))
            for node in parse(text).nodes]
        self.assertEqual(len(nodes), 5 + len(SING_BOX_NODES) + len(XRAY) + 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, 'config.json')
            path.write_text(json.dumps({'proxies': [node.outbound(f'n{number}') for number, node in enumerate(nodes)]},
                                       ensure_ascii=False), encoding='utf-8')
            result = subprocess.run([str(resolve_pinned(Path(CORE_DATA))[0]), '-t', '-d', folder, '-f', str(path)],
                                    capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
