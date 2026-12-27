"""Share links: exact options, both directions, refusals, and a real core when one is given.

The live tests need a verified Mihomo core: set PROXY_WORKBENCH_TEST_CORE_DATA to
its data folder. They use 127.0.0.1 only.
"""
from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import hashlib
import http.client
import http.server
import itertools
import json
import os
from pathlib import Path
import random
import selectors
import shutil
import socket
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import traceback
import unittest
from urllib.parse import quote, unquote

from proxy_workbench.unblock.nodes.formats import parse
from proxy_workbench.unblock.nodes.links import make, parse_link, parse_links, to_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError


CORE_DATA = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
UUID = 'b831381d-6324-4d53-ad4f-8cda48b30811'
PBK = base64.urlsafe_b64encode(bytes(range(32))).decode().rstrip('=')
PIN = 'ab' * 32
LONG = base64.urlsafe_b64encode(bytes(1184)).decode().rstrip('=')
EXTRA = {
    'xPaddingBytes': {'from': 100, 'to': 1000}, 'noGRPCHeader': True, 'scMaxEachPostBytes': 1000000,
    'sessionKey': 'x_session', 'uplinkHTTPMethod': 'PUT', 'noSSEHeader': True, 'headers': {'X-A': 'b'},
    'xmux': {'maxConcurrency': '16-32', 'cMaxReuseTimes': 0, 'hKeepAlivePeriod': 30},
    'downloadSettings': {
        'address': 'down.example', 'port': 8443, 'network': 'xhttp', 'security': 'reality',
        'realitySettings': {'serverName': 'r.example', 'publicKey': PBK, 'shortId': 'ab', 'fingerprint': 'firefox'},
        'xhttpSettings': {'path': '/down', 'host': 'd.example', 'extra': {'xmux': {'maxConnections': 4}}}}}
#: A tunnel that sends through REALITY and receives through a CDN.
CDN_DOWN = {'downloadSettings': {
    'address': 'cdn.example', 'port': 443, 'network': 'xhttp', 'security': 'tls', 'tlsSettings': {'serverName': 'c.example'},
    'xhttpSettings': {'path': '/x'}}}


#: The line that a server shows for an Ed25519 key.
HOST_KEY = 'ssh-ed25519 ' + base64.b64encode(b'\0\0\0\x0bssh-ed25519\0\0\0 ' + bytes(range(32))).decode()
#: From the documentation of Mieru: a simple link, its traffic pattern, and a standard link of another client.
PATTERN = 'CCoQARoECAEQCiIYCAMQASoIMDAwMTAyMDMqCDA0MDUwNjA3'
MIERUS = ('mierus://baozi:manlianpenfen@1.2.3.4?handshake-mode=HANDSHAKE_NO_WAIT&mtu=1400&multiplexing=MULTIPLEXING_HIGH'
          '&port=6666&port=9998-9999&port=6489&port=4896&profile=default&protocol=TCP&protocol=TCP&protocol=UDP&protocol=UDP'
          f'&traffic-pattern={PATTERN}')
MIERU = ('mieru://CpsBCgdkZWZhdWx0ElgKBWJhb3ppEg1tYW5saWFucGVuZmVuGkA0MGFiYWM0MGY1OWRhNTVkYWQ2YTk5ODMxYTUxMTY1MjJmYmM4MGUz'
         'ODViYjFhYjE0ZGM1MmRiMzY4ZjczOGE0Gi8SCWxvY2FsaG9zdBoFCIo0EAIaDRACGgk5OTk5LTk5OTkaBQjZMhABGgUIoCYQASD4CioCCAQSB2Rl'
         'ZmF1bHQYnUYguAgwBTgA')


A_LINK = 'trojan://p@a.example:443#n'


def key(number):
    return base64.b64encode(bytes([number]) * 32).decode()


def b64(text):
    return base64.b64encode(text.encode()).decode()


def vmess(**item):
    item = {'v': '2', 'ps': 'n', 'add': 'a.example', 'port': '443', 'id': UUID, 'aid': '0', **item}
    return 'vmess://' + b64(json.dumps(item, ensure_ascii=False))


def ss(account, rest):
    return 'ss://' + b64(account) + '@' + rest


def ssr(*fields, **params):
    """A ShadowsocksR link as its clients write it."""
    def pack(text):
        return base64.urlsafe_b64encode(text.encode()).decode().rstrip('=')
    return 'ssr://' + pack(':'.join((*fields[:-1], pack(fields[-1]))) + '/?' + '&'.join(
        f'{name}={pack(text)}' for name, text in params.items()))


def expected(kind, port=443, server='a.example', **options):
    options = {name.replace('_', '-'): value for name, value in options.items()}
    base = {'type': kind, 'server': server, 'port': port}
    if kind in ('vless', 'vmess', 'trojan', 'ss', 'ssr', 'mieru', 'hysteria', 'anytls', 'wireguard'):
        base['udp'] = True
    if kind in ('vless', 'vmess'):
        base.update({'uuid': UUID, 'network': 'tcp'})
    if kind == 'vmess':
        base.update({'alterId': 0, 'cipher': 'auto', 'packet-encoding': 'xudp'})
    return {key: value for key, value in {**base, **options}.items() if value is not None}


TLS = {'tls': True, 'client_fingerprint': 'chrome'}
EARLY = {'max-early-data': 2048, 'early-data-header-name': 'Sec-WebSocket-Protocol'}
#: One link, its name and every option it must give. Nothing may be missing or extra.
LINKS = {
    'reality': (
        f'vless://{UUID}@203.0.113.1:443?security=reality&encryption=none&pbk={PBK}&sid=0123abcd&spx=%2Fa&fp=firefox'
        '&sni=www.example.com&flow=xtls-rprx-vision-udp443&type=tcp#%F0%9F%87%B3%F0%9F%87%B1%20Амстердам',
        '🇳🇱 Амстердам', expected(
            'vless', server='203.0.113.1', tls=True, flow='xtls-rprx-vision', servername='www.example.com',
            client_fingerprint='firefox',
            reality_opts={'public-key': PBK, 'short-id': '0123abcd', 'spider-x': '/a'})),
    'websocket over tls on ipv6': (
        f'vless://{UUID}@[2001:db8::1]:8443?security=tls&type=ws&host=h.example&path=%2Fws%3Fa%3D1%26ed%3D2048'
        '&sni=s.example&alpn=h2%2Chttp%2F1.1&allowInsecure=1&packetEncoding=packet&pcs=' + ':'.join(['AB'] * 32),
        'vless 2001:db8::1', expected(
            'vless', 8443, '2001:db8::1', **TLS, network='ws', servername='s.example', alpn=['h2', 'http/1.1'],
            skip_cert_verify=True, fingerprint=PIN, packet_encoding='packetaddr',
            ws_opts={'path': '/ws?a=1', 'headers': {'Host': 'h.example'}, **EARLY})),
    'http upgrade': (
        f'vless://{UUID}@a.example:443?security=tls&type=httpupgrade&host=h.example&path=/up?ed=2560#n', 'n',
        expected('vless', **TLS, network='ws', ws_opts={
            'path': '/up', 'headers': {'Host': 'h.example'}, 'v2ray-http-upgrade': True,
            'v2ray-http-upgrade-fast-open': True})),
    'grpc with ech from dns': (
        f'vless://{UUID}@a.example:443?security=tls&type=grpc&serviceName=svc&mode=multi'
        '&ech=e.example%2Bhttps%3A%2F%2F1.1.1.1%2Fdns-query#n', 'n',
        expected('vless', **TLS, network='grpc', grpc_opts={'grpc-service-name': 'svc'},
                 ech_opts={'enable': True, 'query-server-name': 'e.example'})),
    'websocket without a host': (       # Xray sends the TLS name, the core alone would send the address.
        f'vless://{UUID}@203.0.113.7:443?security=tls&type=ws&path=/w&sni=s.example#n', 'n',
        expected('vless', server='203.0.113.7', **TLS, network='ws', servername='s.example',
                 ws_opts={'path': '/w', 'headers': {'Host': 's.example'}})),
    'grpc without a name': (f'vless://{UUID}@a.example:443?type=grpc&serviceName=&mode=gun#n', 'n', expected(
        'vless', network='grpc', grpc_opts={'grpc-service-name': '//Tun'})),
    'grpc with full paths': (f'trojan://p@a.example:443?type=grpc&serviceName=%2Fa%2Fb%7Cc#n', 'n', expected(
        'trojan', password='p', client_fingerprint='chrome', network='grpc', grpc_opts={'grpc-service-name': '/a/b'})),
    'h2 with an ech list': (
        f'vless://{UUID}@a.example:443?security=tls&type=http&host=a.example,b.example&path=/h&ech=AEX+DQ==#n', 'n',
        expected('vless', **TLS, network='h2', h2_opts={'path': '/h', 'host': ['a.example', 'b.example']},
                 ech_opts={'enable': True, 'config': 'AEX+DQ=='})),
    'http obfuscation without tls': (
        f'vless://{UUID}@a.example:80?type=tcp&headerType=http&host=a.example,b.example&path=/&security=none'
        '&fp=chrome&sni=x.example#n', 'n',
        expected('vless', 80, network='http', http_opts={'path': ['/'], 'headers': {'Host': ['a.example', 'b.example']}})),
    'xhttp with split download': (
        f'vless://{UUID}@a.example:443?security=tls&type=splithttp&mode=packet-up&path=%2Fx&host=h.example'
        f'&extra={quote(json.dumps(EXTRA))}#n', 'n',
        expected('vless', **TLS, network='xhttp', xhttp_opts={
            'path': '/x', 'host': 'h.example', 'mode': 'packet-up', 'x-padding-bytes': '100-1000',
            'no-grpc-header': True, 'sc-max-each-post-bytes': '1000000', 'session-key': 'x_session',
            'uplink-http-method': 'PUT', 'headers': {'X-A': 'b'},
            'reuse-settings': {'max-concurrency': '16-32', 'h-keep-alive-period': 30},
            'download-settings': {
                'server': 'down.example', 'port': 8443, 'path': '/down', 'host': 'd.example', 'tls': True,
                'servername': 'r.example', 'client-fingerprint': 'firefox', 'reuse-settings': {'max-connections': '4'},
                'skip-cert-verify': False, 'reality-opts': {'public-key': PBK, 'short-id': 'ab'}}})),
    'xhttp with a download without reality': (
        f'vless://{UUID}@a.example:443?security=reality&pbk={PBK}&sni=r.example&type=xhttp&host=r.example&extra='
        f'{quote(json.dumps(CDN_DOWN))}#n', 'n',
        expected('vless', **TLS, network='xhttp', servername='r.example', reality_opts={'public-key': PBK}, xhttp_opts={
            'host': 'r.example', 'download-settings': {
                'server': 'cdn.example', 'port': 443, 'path': '/x', 'host': 'c.example', 'servername': 'c.example',
                'tls': True, 'client-fingerprint': 'chrome', 'skip-cert-verify': False,
                'reality-opts': {'public-key': ''}}})),
    'xhttp without tls': (      # Xray then speaks HTTP/1.1, and the core would start with HTTP/2.
        f'vless://{UUID}@a.example:80?security=none&type=xhttp&path=/x&host=h.example#n', 'n',
        expected('vless', 80, network='xhttp', alpn=['http/1.1'], xhttp_opts={'path': '/x', 'host': 'h.example'})),
    'xhttp over http/3 with a download without tls': (
        f'vless://{UUID}@a.example:443?security=tls&type=xhttp&alpn=h3&extra=' + quote(json.dumps({'downloadSettings': {
            'address': 'd.example', 'port': 80, 'security': 'none', 'xhttpSettings': {'path': '/x'}}})) + '#n', 'n',
        expected('vless', **TLS, network='xhttp', alpn=['h3'], xhttp_opts={'download-settings': {
            'server': 'd.example', 'port': 80, 'path': '/x', 'host': 'd.example', 'tls': False, 'alpn': ['http/1.1']}})),
    'xhttp with a checked download': (
        f'vless://{UUID}@a.example:443?security=tls&type=xhttp&host=h.example&pcs={PIN}&vcn=c.example&ech=AEX%2BDQ==&extra='
        + quote(json.dumps({'downloadSettings': {
            'address': 'd.example', 'port': 443, 'security': 'tls', 'tlsSettings': {
                'serverName': 'd.example', 'pinnedPeerCertSha256': 'cd' * 32, 'verifyPeerCertByName': 'e.example',
                'echConfigList': 'AEX+DQ=='}, 'xhttpSettings': {'path': '/x'}}})) + '#n', 'n',
        expected('vless', **TLS, network='xhttp', fingerprint=PIN, name_cert_verify='c.example',
                 ech_opts={'enable': True, 'config': 'AEX+DQ=='}, xhttp_opts={'host': 'h.example', 'download-settings': {
                     'server': 'd.example', 'port': 443, 'path': '/x', 'host': 'd.example', 'servername': 'd.example',
                     'tls': True, 'client-fingerprint': 'chrome', 'skip-cert-verify': False, 'fingerprint': 'cd' * 32,
                     'name-cert-verify': 'e.example', 'ech-opts': {'enable': True, 'config': 'AEX+DQ=='}}})),
    'xhttp with a pin and a download without one': (
        f'vless://{UUID}@a.example:443?security=tls&type=xhttp&pcs={PIN}&vcn=c.example&ech=AEX%2BDQ==&extra='
        f'{quote(json.dumps(CDN_DOWN))}#n', 'n',
        expected('vless', **TLS, network='xhttp', fingerprint=PIN, name_cert_verify='c.example',
                 ech_opts={'enable': True, 'config': 'AEX+DQ=='}, xhttp_opts={'download-settings': {
                     'server': 'cdn.example', 'port': 443, 'path': '/x', 'host': 'c.example', 'servername': 'c.example',
                     'tls': True, 'client-fingerprint': 'chrome', 'skip-cert-verify': False, 'fingerprint': '',
                     'name-cert-verify': '', 'ech-opts': {'enable': False}}})),
    'another name in the certificate': (
        f'vless://{UUID}@a.example:443?security=tls&sni=s.example&vcn=c.example#n', 'n',
        expected('vless', **TLS, servername='s.example', name_cert_verify='c.example')),
    'post-quantum encryption': (
        f'vless://{UUID}@a.example:443?encryption=mlkem768x25519plus.xorpub.1rtt.100-111-1111.{PBK}.{LONG}#n', 'n',
        expected('vless', encryption=f'mlkem768x25519plus.xorpub.1rtt.100-111-1111.{PBK}.{LONG}')),
    'vmess json': (
        vmess(ps='Имя 🚀', scy='aes-128-gcm', net='ws', type='none', host='h.example', path='/p?ed=2048', tls='tls',
              sni='s.example', alpn='h2,http/1.1', fp='safari', aid=2, port=8443, insecure='1'), 'Имя 🚀',
        expected('vmess', 8443, alterId=2, cipher='aes-128-gcm', network='ws', tls=True, servername='s.example',
                 client_fingerprint='safari', alpn=['h2', 'http/1.1'], skip_cert_verify=True,
                 ws_opts={'path': '/p', 'headers': {'Host': 'h.example'}, **EARLY})),
    'vmess json over grpc': (vmess(net='grpc', path='svc', type='gun', tls='tls', fp='', sni=''), 'n', expected(
        'vmess', **TLS, network='grpc', grpc_opts={'grpc-service-name': 'svc'})),
    'vmess json with http obfuscation': (vmess(net='tcp', type='http', path='/a', host='h.example', tls=''), 'n', expected(
        'vmess', network='http', http_opts={'path': ['/a'], 'headers': {'Host': ['h.example']}})),
    'vmess json over mkcp': (vmess(net='kcp', type='wechat-video', path='se ed', tls=''), 'n', expected(
        'vmess', network='mkcp', mkcp_opts={'seed': 'se ed', 'header': 'wechat-video'})),
    'vmess uri over mkcp': (
        f'vmess://{UUID}@a.example:443?type=kcp&headerType=none&seed=s&mtu=1200#n', 'n',
        expected('vmess', network='mkcp', mkcp_opts={'seed': 's', 'mtu': 1200})),
    'vmess uri over mkcp with the masks of xray': (
        f'vmess://{UUID}@a.example:443?type=kcp&fm=' + quote(json.dumps({'udp': [
            {'type': 'mkcp-legacy', 'settings': {'value': 's'}}, {'type': 'mkcp-legacy', 'settings': {'header': 'wechat'}}]}))
        + '#n', 'n', expected('vmess', network='mkcp', mkcp_opts={'seed': 's', 'header': 'wechat-video'})),
    'vmess uri': (
        f'vmess://{UUID}@a.example:443?encryption=chacha20-poly1305&security=tls&type=tcp&packetEncoding=none#n', 'n',
        expected('vmess', **TLS, cipher='chacha20-poly1305', packet_encoding=None)),
    'vmess of shadowrocket': (
        'vmess://' + b64(f'auto:{UUID}@a.example:443') + '?remarks=n&obfs=websocket&obfsParam=h.example&path=/x&tls=1'
        '&peer=p.example', 'n', expected(
            'vmess', **TLS, network='ws', servername='p.example', ws_opts={'path': '/x', 'headers': {'Host': 'h.example'}})),
    'trojan': (
        'trojan://p%40ss%3Aw%2F%23@a.example:443?sni=s.example&type=ws&path=/t&host=h.example#n', 'n',
        expected('trojan', password='p@ss:w/#', client_fingerprint='chrome', network='ws', sni='s.example',
                 ws_opts={'path': '/t', 'headers': {'Host': 'h.example'}})),
    'trojan with reality': (
        f'trojan://p@a.example:443?security=reality&pbk={PBK}&sni=s.example&type=tcp#n', 'n',
        expected('trojan', password='p', client_fingerprint='chrome', sni='s.example', reality_opts={'public-key': PBK})),
    'ss with obfs': (
        ss('aes-256-gcm:pa:ss@w', 'a.example:8388/?plugin=obfs-local%3Bobfs%3Dtls%3Bobfs-host%3Dbing.com#n'), 'n',
        expected('ss', 8388, cipher='aes-256-gcm', password='pa:ss@w', plugin='obfs',
                 plugin_opts={'mode': 'tls', 'host': 'bing.com'})),
    'ss in one base64 block': ('ss://' + b64('chacha20-ietf-poly1305:p@ss@1.2.3.4:8388') + '#n', 'n', expected(
        'ss', 8388, '1.2.3.4', cipher='chacha20-ietf-poly1305', password='p@ss')),
    'ss 2022 with two keys': (
        f'ss://2022-blake3-aes-256-gcm:{quote(key(1), safe="")}%3A{quote(key(255), safe="")}@a.example:443#n', 'n',
        expected('ss', cipher='2022-blake3-aes-256-gcm', password=f'{key(1)}:{key(255)}')),
    'ss with v2ray-plugin': (
        ss('aes-128-gcm:p', 'a.example:443?plugin=v2ray-plugin%3Btls%3Bhost%3Dh.example%3Bpath%3D%2Fw%3Bmux%3D4#n'), 'n',
        expected('ss', cipher='aes-128-gcm', password='p', plugin='v2ray-plugin', plugin_opts={
            'mode': 'websocket', 'tls': True, 'host': 'h.example', 'path': '/w', 'mux': True})),
    'ss with v2ray-plugin and its certificate': (
        ss('aes-128-gcm:p', f'a.example:443?plugin=v2ray-plugin%3Btls%3Bhost%3Dh.example%3BcertRaw%3D{b64("cert")}%3Bmux%3D0#n'),
        'n', expected('ss', cipher='aes-128-gcm', password='p', plugin='v2ray-plugin', plugin_opts={
            'mode': 'websocket', 'tls': True, 'host': 'h.example', 'mux': False,
            'fingerprint': hashlib.sha256(b'cert').hexdigest()})),
    'ss with shadow-tls': (
        ss('aes-128-gcm:p', 'a.example:443?plugin=shadow-tls%3Bhost%3Dh.example%3Bpassword%3Dq%5C%3B%5C%3D1%3Bversion%3D3'
           '&fp=firefox#n'), 'n',
        expected('ss', cipher='aes-128-gcm', password='p', plugin='shadow-tls', client_fingerprint='firefox',
                 plugin_opts={'host': 'h.example', 'password': 'q;=1', 'version': 3})),
    'ss with shadow-tls of shadowrocket': (
        ss('aes-128-gcm:p', '127.0.0.1:1?shadow-tls=' + b64(json.dumps(
            {'version': '3', 'host': 'h.example', 'password': 'q', 'address': 'a.example', 'port': '443'})) + '#n'), 'n',
        expected('ss', cipher='aes-128-gcm', password='p', plugin='shadow-tls',
                 plugin_opts={'host': 'h.example', 'password': 'q', 'version': 3})),
    'ss over xray websocket': (
        ss('aes-128-gcm:p', 'a.example:443?type=ws&security=tls&host=h.example&path=/w?ed=2048#n'), 'n',
        expected('ss', cipher='aes-128-gcm', password='p', plugin='v2ray-plugin', plugin_opts={
            'mode': 'websocket', 'tls': True, 'host': 'h.example', 'path': '/w', 'mux': False})),
    'ssr': (
        ssr('a.example', '443', 'auth_sha1_v4', 'aes-256-cfb', 'tls1.2_ticket_auth', 'p:ä/ s', obfsparam='h.example',
            protoparam='1:x', remarks='Имя', group='g'), 'Имя', expected(
                'ssr', cipher='aes-256-cfb', password='p:ä/ s', obfs='tls1.2_ticket_auth', obfs_param='h.example',
                protocol='auth_sha1_v4', protocol_param='1:x')),
    'ssr on ipv6': (
        ssr('2001:db8::1', '443', 'origin', 'none', 'http_simple_compatible', 'p', remarks='n'), 'n', expected(
            'ssr', server='2001:db8::1', cipher='none', password='p', obfs='http_simple', protocol='origin')),
    'mieru': (
        'mierus://u%40x:p%3Aw@a.example?profile=home&port=20-30&protocol=UDP&multiplexing=MULTIPLEXING_OFF&mtu=1400'
        f'&handshake-mode=HANDSHAKE_NO_WAIT&traffic-pattern={PATTERN}', 'home',
        expected('mieru', 20, username='u@x', password='p:w', port_range='20-30', transport='UDP',
                 multiplexing='MULTIPLEXING_OFF', handshake_mode='HANDSHAKE_NO_WAIT', traffic_pattern=PATTERN)),
    'hysteria': (
        'hysteria://a.example:443?protocol=udp&auth=12%2034&peer=s.example&insecure=1&upmbps=100&downmbps=200&alpn=hysteria'
        '&obfs=xplus&obfsParam=o#n', 'n',
        expected('hysteria', auth_str='12 34', sni='s.example', skip_cert_verify=True, up='100', down='200',
                 alpn=['hysteria'], obfs='o')),
    'hysteria in the words of mihomo': (
        f'hysteria://a.example:443?protocol=wechat-video&auth=x&up=100%20Mbps&down=800%20Kbps&mport=1000-2000&obfs=o&pcs={PIN}#n',
        'n', expected('hysteria', auth_str='x', protocol='wechat-video', up='100', down='800 Kbps', ports='1000-2000',
                      obfs='o', fingerprint=PIN)),
    'hysteria2 with gecko': (
        'hy2://p@a.example?obfs=gecko&obfs-password=o&obfs-min-packet-size=600&obfs-max-packet-size=1300#n', 'n',
        expected('hysteria2', password='p', obfs='gecko', obfs_password='o', obfs_min_packet_size=600,
                 obfs_max_packet_size=1300)),
    'hysteria2 with gecko of xray': (
        'hy2://p@a.example?fm=' + quote(json.dumps({'udp': [{'type': 'salamander', 'settings': {
            'password': 'o', 'packetSize': {'from': 700, 'to': 1300}}}]})) + '#n', 'n',
        expected('hysteria2', password='p', obfs='gecko', obfs_password='o', obfs_min_packet_size=700,
                 obfs_max_packet_size=1300)),
    'hysteria2 behind a realm': (
        'hysteria2+realm://my%2Ftoken@r.example/my-cabin?auth=u:p&insecure=1&stun=s1.example:3478&stun=192.0.2.1:3478#n', 'n',
        expected('hysteria2', server='r.example', password='u:p', skip_cert_verify=True, realm_opts={
            'enable': True, 'server-url': 'https://r.example', 'token': 'my/token', 'realm-id': 'my-cabin',
            'stun-servers': ['s1.example:3478', '192.0.2.1:3478']})),
    'hysteria2 behind a realm without tls': (
        'hysteria2+realm+http://t@r.example/my-cabin?auth=p&sni=s.example&stun=s1.example:3478#n', 'n',
        expected('hysteria2', 80, 'r.example', password='p', sni='s.example', realm_opts={
            'enable': True, 'server-url': 'http://r.example', 'token': 't', 'realm-id': 'my-cabin',
            'stun-servers': ['s1.example:3478']})),
    'hysteria2 behind a realm of xray': (
        'hy2://p@192.0.2.9?fm=' + quote(json.dumps({'udp': [{'type': 'realm', 'settings': {
            'url': 'realm+http://t@r.example:8080/my-cabin', 'stunServers': ['s1.example:3478']}}]})) + '&sni=s.example#n', 'n',
        expected('hysteria2', 8080, 'r.example', password='p', sni='s.example', realm_opts={
            'enable': True, 'server-url': 'http://r.example:8080', 'token': 't', 'realm-id': 'my-cabin',
            'stun-servers': ['s1.example:3478']})),
    'hysteria2': (
        'hy2://user:pa%20ss@a.example:443,5000-6000/?obfs=salamander&obfs-password=o&insecure=1&sni=s.example'
        '&hop-interval=30s&upmbps=50&pinSHA256=' + '-'.join(['AB'] * 32) + '#n', 'n',
        expected('hysteria2', password='user:pa ss', ports='443,5000-6000', obfs='salamander', obfs_password='o',
                 skip_cert_verify=True, sni='s.example', hop_interval='30', up='50', fingerprint=PIN)),
    'hysteria2 with mport and the default port': ('hysteria2://p@a.example?mport=2000-3000&obfs=none#n', 'n', expected(
        'hysteria2', password='p', ports='2000-3000')),
    'hysteria2 with the masks of xray': (
        'hysteria2://p@a.example?fm=' + quote(json.dumps({'udp': [
            {'type': 'salamander', 'settings': {'password': 'o'}},
            {'type': 'udphop', 'settings': {'mode': 'intervalRemote', 'interval': {'from': 10, 'to': 20},
                                            'remotePorts': '2000-3000'}}]})) + '#n', 'n',
        expected('hysteria2', password='p', obfs='salamander', obfs_password='o', ports='2000-3000', hop_interval='10-20')),
    'tuic': (
        f'tuic://{UUID}:p%3Aw@a.example:443?congestion_control=bbr&udp_relay_mode=quic&alpn=h3&allow_insecure=1'
        '&disable_sni=1&reduce_rtt=1#n', 'n',
        expected('tuic', uuid=UUID, password='p:w', alpn=['h3'], skip_cert_verify=True, disable_sni=True,
                 reduce_rtt=True, congestion_controller='bbr', udp_relay_mode='quic')),
    'tuic v4': ('tuic://tok@a.example:443#n', 'n', expected('tuic', token='tok')),
    'tuic with a pin and udp over a stream': (
        f'tuic://{UUID}:p@a.example:443?udp_over_stream=1&udp_over_stream_version=2&pcs={PIN}&vcn=c.example#n', 'n',
        expected('tuic', uuid=UUID, password='p', udp_over_stream=True, udp_over_stream_version=2, fingerprint=PIN,
                 name_cert_verify='c.example')),
    'wireguard': (
        f'wireguard://{quote(key(255), safe="")}@a.example:51820?publickey={key(254)}&presharedkey={quote(key(3))}'
        '&address=10.0.0.2/32,fd00::2/64&reserved=1,2,3&mtu=1280&keepalive=25&allowedips=0.0.0.0/0,::/0'
        '&dns=1.1.1.1,home.lan#n', 'n',
        expected('wireguard', 51820, private_key=key(255), public_key=key(254), pre_shared_key=key(3), ip='10.0.0.2',
                 ipv6='fd00::2/64', reserved=[1, 2, 3], mtu=1280, persistent_keepalive=25,
                 allowed_ips=['0.0.0.0/0', '::/0'], dns=['1.1.1.1'], remote_dns_resolve=True)),
    'amneziawg': (
        f'wg://a.example:1?privateKey={key(1)}&publicKey={key(2)}&ip=10.0.0.2&reserved=AQID&jc=4&jmin=40&jmax=70&s1=5'
        '&h1=1&h2=5-9&i1=%3Cb%200x01%3E#n', 'n',
        expected('wireguard', 1, private_key=key(1), public_key=key(2), ip='10.0.0.2', reserved=[1, 2, 3],
                 amnezia_wg_option={'jc': 4, 'jmin': 40, 'jmax': 70, 's1': 5, 'h1': '1', 'h2': '5-9', 'i1': '<b 0x01>'})),
    'anytls': ('anytls://p@a.example:8443?sni=s.example&insecure=1#n', 'n', expected(
        'anytls', 8443, password='p', sni='s.example', skip_cert_verify=True, client_fingerprint='chrome')),
    'anytls with a pin': (f'anytls://p@a.example:8443?hpkp={PIN}#n', 'n', expected(
        'anytls', 8443, password='p', fingerprint=PIN, client_fingerprint='chrome')),
    'socks5': ('socks5://u:p%3A@a.example:1080#n', 'n', expected('socks5', 1080, username='u', password='p:')),
    'socks of v2rayn': ('socks://' + b64('u:p') + '@a.example:1080#n', 'n', expected(
        'socks5', 1080, username='u', password='p')),
    'socks in one base64 block': ('socks://' + b64('v:p@a.example:1080') + '#n', 'n', expected(
        'socks5', 1080, username='v', password='p')),
    'socks5 without a password': ('socks5://user@a.example:1080#n', 'n', expected('socks5', 1080, username='user')),
    'http': ('http://u:p@a.example:8080#n', 'n', expected('http', 8080, username='u', password='p')),
    'https': ('https://a.example:8443/?sni=s.example#n', 'n', expected('http', 8443, tls=True, sni='s.example')),
    'ssh': ('ssh://root:p%23@a.example#n', 'n', expected('ssh', 22, username='root', password='p#')),
}

REFUSED = {
    'unsupported_type': ('juicity://YWJj', 'naive+https://a.example:1', 'ftp://a.example:21'),
    'invalid_link': ('', 'vless', f'vless://{UUID}@a.example:1?type=ws&\x01=1', 'vmess://e30x', 'vmess://!!!',
                     f'vless://{UUID}@a.example:1?type=xhttp&extra=%7B', 'x' * 70000, 'ssr://YWJj', 'mieru://YWJj',
                     'mieru://', 'mierus://u:p@a.example?port=1&port=2&protocol=TCP'),
    'subscription_link': ('https://a.example/sub', 'https://a.example:8443/sub?token=1', 'http://a.example'),
    'invalid_credentials': ('trojan://a.example:443', f'vless://@a.example:443', 'tuic://not-uuid:p@a.example:1',
                            ss('2022-blake3-aes-256-gcm:c2hvcnQ=', 'a.example:1'),
                            f'wireguard://short@a.example:1?publickey={key(1)}&address=10.0.0.2',
                            'hy2://p@a.example?obfs=salamander', 'ss://bm9jb2xvbg@a.example:1',
                            'mierus://u@a.example?port=1&protocol=TCP'),
    'invalid_port': (f'vless://{UUID}@a.example', f'vless://{UUID}@a.example:0', f'vless://{UUID}@a.example:65536',
                     f'vless://{UUID}@2001:db8::1:443', 'hy2://p@a.example:9-5', 'socks5://a.example:80a',
                     'mierus://u:p@a.example?port=9-5&protocol=TCP', 'hysteria://a.example?upmbps=1&downmbps=1'),
    'invalid_server': (f'vless://{UUID}@:443', f'vless://{UUID}@a..b:443', f'vless://{UUID}@[::1:443'),
    'invalid_address': (f'wireguard://{quote(key(1), safe="")}@a.example:1?publickey={key(2)}',
                        f'wireguard://{quote(key(1), safe="")}@a.example:1?publickey={key(2)}&address=10.0.0.300'),
    'invalid_reality': (f'vless://{UUID}@a.example:1?security=reality', f'vless://{UUID}@a.example:1?security=reality&pbk=abc',
                        f'vless://{UUID}@a.example:1?security=reality&pbk={PBK}&sid=abc'),
    'invalid_encryption': tuple(f'vless://{UUID}@a.example:1?encryption={text}' for text in (
        'aes', f'mlkem768x25519plus.native.0rtt.{PBK}AA', f'mlkem768x25519plus.native.0rtt.100-1-1.{PBK}',
        f'mlkem768x25519plus.native.0rtt.{"/" * 43}')),
    'invalid_pin': (f'trojan://p@a.example:1?pcs=abcd',),
    'invalid_ech': (f'vless://{UUID}@a.example:1?security=tls&ech=%21',),
    'unsupported_flow': (f'vless://{UUID}@a.example:1?flow=xtls-rprx-direct',),
    'unsupported_transport': (f'vless://{UUID}@a.example:1?type=kcp', 'trojan://p@a.example:1?type=xhttp',
                              f'vless://{UUID}@a.example:1?type=ws&security=reality&pbk={PBK}',
                              f'vless://{UUID}@a.example:1?type=xhttp&mode=gun',
                              f'vless://{UUID}@a.example:1?fm=' + quote('{"tcp": [{"type": "sudoku"}]}'),
                              f'vmess://{UUID}@a.example:1?type=kcp&headerType=dns',
                              'hysteria://a.example:1?upmbps=1&downmbps=1&protocol=faketcp',
                              f'vmess://{UUID}@a.example:1?type=tcp&fm=' + quote('{"udp": [{"type": "mkcp-legacy"}]}'),
                              f'vmess://{UUID}@a.example:1?type=xhttp', ss('aes-128-gcm:p', 'a.example:1?type=grpc')),
    'unsupported_security': ('trojan://p@a.example:1?security=none', f'vless://{UUID}@a.example:1?security=quic'),
    'unsupported_cipher': (ss('des:p', 'a.example:1'),),
    'unsupported_plugin': (ss('aes-128-gcm:p', 'a.example:1?plugin=kcptun%3Bkey%3Da'),
                           ss('aes-128-gcm:p', 'a.example:1?plugin=v2ray-plugin%3Bmode%3Dquic')),
    'unsupported_obfs': ('hy2://p@a.example?obfs=other&obfs-password=x',),
    'unsupported_field': (f'anytls://p@a.example:1?security=reality&pbk={PBK}',
                          f'vless://{UUID}@a.example:1?security=tls&sni=s.example&vcn=one.example,two.example'),
    'invalid_field': (f'wireguard://{quote(key(1), safe="")}@a.example:1?publickey={key(2)}&address=10.0.0.2&reserved=1,2',
                      f'vless://{UUID}@a.example:1?type=ws&path=/%C2%80', 'hysteria://a.example:1',
                      'hysteria://a.example:1?upmbps=0&downmbps=1', 'hysteria2+realm://t@r.example?auth=p',
                      'mierus://u:p@a.example?port=1&protocol=TCP&traffic-pattern=IgIYYw=='),
}

class Links(unittest.TestCase):
    maxDiff = None

    def fails(self, code):
        return self.assertRaisesRegex(UnblockError, f'^{code}$')

    def test_every_option_of_every_form(self):
        for title, (link, name, options) in LINKS.items():
            with self.subTest(title):
                node = parse_link(link)
                self.assertEqual(node.options, options)
                self.assertEqual((node.name, node.source), (name, 'personal'))

    def test_links_survive_a_round_trip(self):
        for title, (link, name, options) in LINKS.items():
            with self.subTest(title):
                node = parse_link(link)
                again = parse_link(to_link(node))
                self.assertEqual((again.options, again.name), (options, name))
                self.assertEqual(to_link(again), to_link(node))

    def test_a_file_and_a_link_give_the_same_node(self):
        """One canonical form, or copies of a server would not be found."""
        nodes = [parse_link(link) for link, _, _ in LINKS.values()]
        result = parse(json.dumps({'proxies': [node.outbound(f'n{number}') for number, node in enumerate(nodes)]}))
        self.assertEqual([node.options for node in result.nodes], [node.options for node in nodes])
        self.assertEqual(parse('\n'.join(map(to_link, nodes))).nodes, tuple(nodes))

    def test_what_other_clients_read_in_our_links(self):
        link = to_link(parse_link(LINKS['reality'][0]))
        self.assertTrue(link.startswith(f'vless://{UUID}@203.0.113.1:443?'))
        for part in ('encryption=none', 'security=reality', 'type=tcp', f'pbk={PBK}', 'sid=0123abcd', 'fp=firefox'):
            self.assertIn(part, link)
        item = json.loads(base64.b64decode(to_link(parse_link(LINKS['vmess json'][0])).removeprefix('vmess://')))
        self.assertEqual({name: item[name] for name in ('ps', 'add', 'port', 'aid', 'net', 'path', 'host', 'tls', 'sni')}, {
            'ps': 'Имя 🚀', 'add': 'a.example', 'port': '8443', 'aid': '2', 'net': 'ws', 'path': '/p?ed=2048',
            'host': 'h.example', 'tls': 'tls', 'sni': 's.example'})
        self.assertIn('congestion_control=bbr', to_link(parse_link(LINKS['tuic'][0])))
        self.assertIn('mport=443%2C5000-6000', to_link(parse_link(LINKS['hysteria2'][0])))
        self.assertIn('@[2001:db8::1]:8443?', to_link(parse_link(LINKS['websocket over tls on ipv6'][0])))
        link = to_link(parse_link(LINKS['hysteria'][0]))
        for part in ('auth=12%2034', 'peer=s.example', 'upmbps=100', 'downmbps=200', 'obfs=xplus', 'obfsParam=o'):
            self.assertIn(part, link)
        self.assertTrue(to_link(parse_link(LINKS['hysteria2 behind a realm'][0])).startswith(
            'hysteria2+realm://my%2Ftoken@r.example/my-cabin?'))
        self.assertTrue(to_link(parse_link(LINKS['mieru'][0])).startswith('mierus://u%40x:p%3Aw@a.example?'))
        self.assertIn('port=20-30&protocol=UDP', to_link(parse_link(LINKS['mieru'][0])))
        item = json.loads(base64.b64decode(to_link(parse_link(LINKS['vmess json over mkcp'][0])).removeprefix('vmess://')))
        self.assertEqual((item['net'], item['type'], item['path']), ('kcp', 'wechat-video', 'se ed'))
        account, _, query = base64.urlsafe_b64decode(to_link(parse_link(LINKS['ssr'][0])).removeprefix(
            'ssr://') + '===').decode().partition('/?')
        self.assertEqual(account, 'a.example:443:auth_sha1_v4:aes-256-cfb:tls1.2_ticket_auth:cDrDpC8gcw')
        self.assertIn('protoparam=MTp4', query)

    def test_hand_made_nodes_come_back_equal(self):
        """Other modules build nodes themselves. A missing option stays missing."""
        for options in (
                {'type': 'trojan', 'password': 'p'}, {'type': 'ss', 'cipher': 'aes-128-gcm', 'password': 'p'},
                {'type': 'anytls', 'password': 'p'}, {'type': 'hysteria2', 'password': 'p', 'down': '100 Mbps'},
                {'type': 'vless', 'uuid': UUID, 'network': 'tcp', 'tls': True, 'servername': 's.example'},
                {'type': 'vless', 'uuid': UUID, 'network': 'grpc', 'servername': 's.example', 'tfo': True, 'grpc-opts': {
                    'grpc-service-name': 'GunService'}},
                {'type': 'vless', 'uuid': 'any text ', 'network': 'tcp'},
                {'type': 'vmess', 'uuid': UUID, 'alterId': 0, 'cipher': 'auto', 'network': 'tcp', 'ip-version': 'ipv4'},
                {'type': 'vmess', 'uuid': UUID, 'alterId': 0, 'cipher': 'auto', 'network': 'ws',
                 'ws-opts': {'path': '/', 'max-early-data': 10}},
                {'type': 'ssh', 'username': 'u', 'password': 'p', 'host-key': [HOST_KEY]},
                {'type': 'socks5', 'username': 'u', 'password': 'p', 'udp': True, 'tls': True}):
            with self.subTest(options):
                node = Node.build({'server': 'a.example', 'port': 443, **options}, 'n')
                self.assertEqual(parse_link(to_link(node)).options, node.options)

    def test_a_link_states_what_the_core_would_add(self):
        """Other clients have other defaults, so nothing may depend on them."""
        for server, host in (('a.example', 'a.example'), ('192.0.2.1', 's.example')):
            node = make({'type': 'vless', 'server': server, 'port': 443, 'uuid': UUID, 'tls': True, 'network': 'ws',
                         'servername': 's.example', 'ws-opts': {'path': '/'}})
            self.assertIn(f'&host={host}&', to_link(node))
            self.assertEqual(parse_link(to_link(node)).options['ws-opts']['headers'], {'Host': host})
        node = make({'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'network': 'grpc'})
        self.assertIn('serviceName=GunService', to_link(node))
        self.assertIn('serviceName=&', to_link(parse_link(LINKS['grpc without a name'][0])) + '&')
        # Settings that a download takes from the upload side have no place in a link.
        node = make({'type': 'vmess', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'network': 'mkcp', 'mkcp-opts': {
            'seed': 's', 'tti': 20, 'uplink-capacity': 50}})     # Speeds are the business of each side.
        self.assertEqual(parse_link(to_link(node)).options['mkcp-opts'], {'seed': 's'})
        # A link cannot ask for HTTP/2 without TLS. Servers take both.
        down = {'server': 'b.example', 'port': 80, 'tls': False, 'path': '/', 'host': 'b.example'}
        for options in ({}, {'tls': True, 'alpn': ['h2'], 'xhttp-opts': {'download-settings': down}}):
            node = make({'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'network': 'xhttp', **options})
            again = parse_link(to_link(node)).options
            self.assertEqual(again['xhttp-opts']['download-settings'] if options else again, {
                **(down if options else node.options), 'alpn': ['http/1.1']})
            self.assertNotIn('noneSettings', unquote(to_link(node)))
        with self.fails('unsupported_link'):
            to_link(make({'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'tls': True, 'network': 'xhttp',
                          'xhttp-opts': {'download-settings': {'server': 'b.example'}}}))

    def test_redundant_options_do_not_block_a_link(self):
        node = Node.build({'type': 'vless', 'server': 'a.example', 'port': 443, 'uuid': UUID, 'udp': True, 'tls': False,
                           'encryption': 'none', 'flow': '', 'smux': {'enabled': True}, 'network': 'ws', 'ws-opts': {
                               'path': '/', 'headers': {'Host': 'h.example', 'User-Agent': 'Go'}}}, 'n')
        self.assertEqual(parse_link(to_link(node)).options, expected(
            'vless', network='ws', ws_opts={'path': '/', 'headers': {'Host': 'h.example'}}))

    def test_one_mieru_link_holds_several_nodes(self):
        """The core takes one port, or one range, with one protocol."""
        nodes = parse_links(MIERUS + '#n')
        self.assertEqual([(node.port, node.options.get('port-range'), node.options['transport']) for node in nodes], [
            (6666, None, 'TCP'), (9998, '9998-9999', 'TCP'), (6489, None, 'UDP'), (4896, None, 'UDP')])
        self.assertEqual({node.name for node in nodes}, {'n'})
        self.assertEqual(nodes[0], parse_link(MIERUS))
        nodes = parse_links(MIERU)
        self.assertEqual([node.options for node in nodes], [expected(
            'mieru', port, 'localhost', username='baozi', password='manlianpenfen', transport=transport,
            multiplexing='MULTIPLEXING_HIGH') for port, transport in ((6666, 'TCP'), (9999, 'TCP'), (6489, 'UDP'), (4896, 'UDP'))])
        self.assertEqual([len(parse(text).nodes) for text in (MIERUS, MIERU, f'{MIERUS}\n{MIERU}')], [4, 4, 8])
        self.assertEqual(parse_links(A_LINK), [parse_link(A_LINK)])
        binding = bytes.fromhex('1a0408011002')             # Port 1 over TCP.
        server = b'\x0a\x071.2.3.4' + binding * 65
        profile = b'\x0a\x01n\x12\x06\x0a\x01u\x12\x01p\x1a' + bytes([len(server) & 127 | 128, len(server) >> 7]) + server
        config = b'\x0a' + bytes([len(profile) & 127 | 128, len(profile) >> 7]) + profile
        for link in ('mieru://' + base64.b64encode(config).decode(),
                     'mierus://u:p@a.example?' + '&'.join(f'port={port}&protocol=TCP' for port in range(1, 66))):
            with self.fails('too_many_nodes'):
                parse_links(link)

    def test_a_setting_without_a_link_form_is_an_error(self):
        for options in ({'type': 'http', 'headers': {'X-Token': 'secret'}}, {'type': 'snell', 'psk': 'secret'},
                        {'type': 'hysteria', 'up': '1', 'down': '1', 'auth': '/w=='},
                        {'type': 'hysteria2', 'realm-opts': {'enable': True, 'server-url': 'https://a.example', 'realm-id': 'x',
                                                             'sni': 's.example'}},
                        {'type': 'trojan', 'password': 'p', 'ss-opts': {'enabled': True, 'password': 'q'}},
                        {'type': 'vless', 'uuid': UUID, 'network': 'ws', 'ws-opts': {'headers': {'X-Key': 'k'}}}):
            with self.subTest(options), self.fails('unsupported_link') as caught:
                to_link(Node.build({'server': 'a.example', 'port': 443, **options}))
            self.assertNotIn('secret', ''.join(traceback.format_exception(caught.exception)))

    def test_refusals(self):
        for code, links in REFUSED.items():
            for link in links:
                with self.subTest(code=code, link=link[:80]), self.fails(code):
                    parse_link(link)
        for value in (None, b'vless://', 5):
            with self.subTest(value), self.fails('invalid_link'):
                parse_link(value)

    def test_errors_and_repr_have_no_secrets(self):
        for link in (f'vless://{UUID}@a.example:1?extra=%7B&type=xhttp', f'trojan://topsecret@a.example:x',
                     ss('2022-blake3-aes-256-gcm:topsecret', 'a.example:1'), f'tuic://{UUID[:-1]}:topsecret@a.example:1',
                     'vmess://' + b64('{"id": "topsecret", "add": ')):
            with self.subTest(link[:40]):
                with self.assertRaises(UnblockError) as caught:
                    parse_link(link)
                text = ''.join(traceback.format_exception(caught.exception)) + repr(caught.exception.detail)
                for secret in ('topsecret', UUID[:-1]):
                    self.assertNotIn(secret, text)
        for link, _, options in LINKS.values():
            text = repr(parse_link(link)) + str(parse_link(link).public())
            for name in ('uuid', 'password', 'private-key', 'token', 'obfs-password', 'auth-str', 'protocol-param'):
                if len(str(options.get(name, ''))) > 3:
                    self.assertNotIn(options[name], text)

    def test_messy_but_working_links(self):
        base = f'vless://{UUID}@a.example:443'
        self.assertEqual(parse_link(f'  {base}?security=tls&amp;type=ws&amp;path=/a \n').options['ws-opts'], {'path': '/a'})
        self.assertNotIn('ws-opts', parse_link(base + '?type=ws').options)
        for query, options in (('path=/&eh=X-Early', {'path': '/'}), ('path=/&ed=x', {'path': '/'}), (
                'path=/&ed=9', {'path': '/', 'max-early-data': 9, 'early-data-header-name': 'Sec-WebSocket-Protocol'})):
            node = parse_link(f'{base}?type=ws&{query}')
            self.assertEqual(node.options['ws-opts'], options)
            self.assertEqual(parse_link(to_link(node)), node)
        self.assertEqual(parse_link(base + '#100% free #1').name, '100% free #1')
        self.assertEqual(parse_link(base + '/?type=tcp#a%0Ab').name, 'a b')
        self.assertEqual(parse_link(base + '?security=tls&fp=hellochrome_131').options['client-fingerprint'], 'chrome')
        self.assertEqual(parse_link(base + '?type=xhttp&extra={"xmux":+{"maxConcurrency":+"8-16"}}').options['xhttp-opts'],
                         {'reuse-settings': {'max-concurrency': '8-16'}})
        for extra in ('null', '', '{}', '""', '{"xmux":null,"downloadSettings":null,"headers":null}'):
            for link in (f'{base}?type=xhttp&mode=auto&extra={extra}', f'{base}?type=xhttp&mode=auto&extra={quote(extra)}'):
                self.assertEqual(parse_link(link).options['xhttp-opts'], {'mode': 'auto'})
        cut = '{"tcp":+[{"type":+"fragment",+"settings":+{"packets":+"tlshello"}}]}'
        self.assertEqual(parse_link(base + '?type=tcp&fm=' + cut), parse_link(base + '?type=tcp'))
        self.assertEqual(parse_link(base + f'?security=tls&sni=s.example&vcn=s.example').options['servername'], 's.example')
        self.assertEqual(parse_link(base + f'?security=tls&vcn=other.example&pcs={PIN}').options['fingerprint'], PIN)
        self.assertNotIn('name-cert-verify', parse_link(base + f'?security=tls&vcn=one.example,two.example&pcs={PIN}').options)
        for query in ('auth=a%20b&obfs=none', 'auth_str=a%20b&obfs=xplus', 'obfs=plain'):       # Panels write it differently.
            user = '' if 'auth' in query else 'a%20b@'
            node = parse_link(f'hysteria://{user}a.example:443?{query}&upmbps=1&downmbps=1')
            self.assertEqual(node.options, expected('hysteria', auth_str='a b', up='1', down='1'))
        # The meeting point is not the name of the server.
        realm = quote('{"udp":[{"type":"realm","settings":{"url":"realm://t@r.example/x","stunServers":["192.0.2.1:3478"]}}]}')
        node = parse_link(f'hy2://p@s.example?fm={realm}')
        self.assertEqual((node.server, node.sni), ('r.example', 's.example'))
        self.assertEqual(parse_link(f'VLESS://{UUID}@Пример.рф:443').server, 'xn--e1afmkfd.xn--p1ai')
        self.assertEqual(parse_link(vmess(scy='null', tls=None, net=None)).options['cipher'], 'auto')
        self.assertEqual(parse_link('ss://' + b64('aes-128-gcm:p').rstrip('=') + '@a.example:1/').options['password'], 'p')


class _Page(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'reached ' + self.path.encode()
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@unittest.skipUnless(CORE_DATA, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with a verified core')
class Live(unittest.TestCase):
    """The options mean to the core what the link meant."""

    @classmethod
    def setUpClass(cls):
        from proxy_workbench.vpn.distribution import resolve_pinned
        cls.core = str(resolve_pinned(Path(CORE_DATA))[0])
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)

    def config(self, **config):
        path = self.folder / f'config{threading.get_ident()}.json'
        path.write_text(json.dumps({'log-level': 'error', 'rules': ['MATCH,DIRECT'], **config}, ensure_ascii=False),
                        encoding='utf-8')
        return [self.core, '-d', str(self.folder), '-f', str(path)]

    def accepts(self, proxies):
        result = subprocess.run([*self.config(proxies=proxies), '-t'], capture_output=True, text=True, timeout=10)
        return result.returncode == 0, result.stdout + result.stderr

    def test_the_core_accepts_every_form(self):
        nodes = [parse_link(link) for link, _, _ in LINKS.values()] + parse_links(MIERUS) + parse_links(MIERU)
        accepted, output = self.accepts([node.outbound(f'n{number}') for number, node in enumerate(nodes)])
        self.assertTrue(accepted, output)

    def generated(self, *what):
        text = subprocess.run([self.core, 'generate', *what], capture_output=True, text=True, timeout=10).stdout
        return dict((name.strip(), value.strip(' "')) for name, _, value in
                    (line.partition(':') for line in text.splitlines()))

    numbers = itertools.count(random.randrange(15000, 31000))

    def port(self):
        """A free port that no outgoing connection gets meanwhile: every system takes those from higher numbers."""
        for number in self.numbers:
            with socket.socket() as sock, suppress(OSError):
                sock.bind(('127.0.0.1', number))
                return number

    def stun_server(self):
        """Tells everyone the address it sees, as RFC 8489 asks."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(('127.0.0.1', 0))
        self.addCleanup(sock.close)

        def serve():
            while True:
                try:
                    data, (host, port) = sock.recvfrom(2048)
                    mask = data[4:8]
                    seen = bytes(a ^ b for a, b in zip(port.to_bytes(2, 'big') + socket.inet_aton(host), mask[:2] + mask))
                    sock.sendto(b'\1\1\0\x0c' + data[4:20] + b'\0\x20\0\x08\0\1' + seen, (host, port))
                except OSError:
                    return
        threading.Thread(target=serve, daemon=True).start()
        return sock.getsockname()[1]

    def wrapping_relay(self, port):
        """Puts plain connections into TLS, so a client that starts TLS itself gets nothing.

        Like a CDN, it does not know HTTP/2 without TLS.
        """
        context = ssl.create_default_context()
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
        context.set_alpn_protocols(['http/1.1'])

        class Relay(socketserver.BaseRequestHandler):
            def handle(self):
                # Only one thread may read, write or close a given TLS connection.
                near = self.request
                near.settimeout(5)
                with (suppress(OSError), socket.create_connection(('127.0.0.1', port), 5) as raw,
                      context.wrap_socket(raw) as far, selectors.DefaultSelector() as ready):
                    ready.register(near, selectors.EVENT_READ, far)
                    ready.register(far, selectors.EVENT_READ, near)
                    while events := ready.select(5):
                        for key, _ in events:
                            source = key.fileobj
                            while True:
                                data = source.recv(65536)
                                if not data or data.startswith(b'PRI * HTTP/2'):
                                    return
                                key.data.sendall(data)
                                if source is near or not far.pending():
                                    break

        door = self.enterContext(socketserver.ThreadingTCPServer(('127.0.0.1', 0), Relay))
        thread = threading.Thread(target=door.serve_forever, args=(.05,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(door.shutdown)
        return door.server_address[1]

    @unittest.skipUnless(shutil.which('openssl'), 'openssl is needed for a local certificate')
    def test_traffic_flows_through_links(self):
        cert, private = self.folder / 'c.pem', self.folder / 'k.pem'
        subprocess.run(['openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes',
                        '-keyout', private, '-out', cert, '-days', '2', '-subj', '/CN=s.example', '-addext',
                        'subjectAltName=DNS:s.example'], check=True, capture_output=True, timeout=10)
        pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        reality = self.generated('reality-keypair')
        mlkem = self.generated('vless-mlkem768')
        x25519 = self.generated('vless-x25519')
        ech = subprocess.run([self.core, 'generate', 'ech-keypair', 'cover.example'], check=True, capture_output=True,
                             text=True, timeout=10).stdout
        ech_config, ech_key = ech.removeprefix('Config: ').split('\nKey: ', 1)
        secured = {'certificate': cert.read_text(), 'private-key': private.read_text()}
        user, ports = [{'username': 'u', 'uuid': UUID}], {name: self.port() for name in (
            'hybrid', 'ech', 'shadow', 'shadowss',
            'ss', 'obfs', 'vmess', 'mkcp', 'ws', 'grpc', 'unnamed', 'xhttp', 'trojan', 'reality', 'hysteria2', 'gecko',
            'meeting', 'realm', 'tuic', 'anytls', 'mieru', 'mieru-udp', 'snell', 'snell-6', 'ssr', 'socks', 'http')}
        stun, plain = self.stun_server(), self.wrapping_relay(ports['xhttp'])
        meeting = {'enable': True, 'server-url': f'http://127.0.0.1:{ports["meeting"]}', 'token': 't', 'realm-id': 'cabin',
                   'stun-servers': [f'127.0.0.1:{stun}']}
        at = {name: f'127.0.0.1:{number}' for name, number in ports.items()}
        shadow = {'enable': True, 'version': 3, 'users': [{'name': 'u', 'password': 'outer'}],
                  'handshake': {'dest': at['trojan']}}
        servers = {
            'hybrid': {'type': 'vless', 'users': user, 'decryption': (
                f'mlkem768x25519plus.native.600s.{x25519["PrivateKey"]}.{mlkem["Seed"]}')},
            'ech': {'type': 'vless', 'users': user, 'ech-key': ech_key.strip(), **secured},
            'shadow': {'type': 'vless', 'users': user, 'shadow-tls': shadow},
            'shadowss': {'type': 'shadowsocks', 'cipher': '2022-blake3-aes-256-gcm', 'password': key(7),
                         'shadow-tls': shadow},
            'ss': {'type': 'shadowsocks', 'cipher': '2022-blake3-aes-256-gcm', 'password': key(7)},
            'obfs': {'type': 'shadowsocks', 'cipher': 'aes-128-gcm', 'password': 'p',
                     'simple-obfs': {'enable': True, 'mode': 'http'}},
            'vmess': {'type': 'vmess', 'users': [{**user[0], 'alterId': 0}], 'ws-path': '/ws'},
            'mkcp': {'type': 'vmess', 'users': [{**user[0], 'alterId': 0}], 'mkcp-config': {
                'enable': True, 'seed': 'se ed', 'header': 'wechat-video'}},
            'ws': {'type': 'vless', 'users': user, 'ws-path': '/ws', **secured},
            'grpc': {'type': 'vless', 'users': user, 'grpc-service-name': 'svc', **secured},
            'unnamed': {'type': 'vless', 'users': user, 'grpc-service-name': '//Tun', **secured},   # Xray without a name
            'xhttp': {'type': 'vless', 'users': user, 'xhttp-config': {'path': '/x', 'mode': 'auto'}, **secured},
            'trojan': {'type': 'trojan', 'users': [{'username': 'u', 'password': 'p@ss'}], **secured},
            'reality': {'type': 'vless', 'users': [{**user[0], 'flow': 'xtls-rprx-vision'}], 'reality-config': {
                'dest': at['trojan'], 'private-key': reality['PrivateKey'], 'short-id': ['0123abcd'],
                'server-names': ['s.example']}},
            'hysteria2': {'type': 'hysteria2', 'users': {'u': 'p'}, 'obfs': 'salamander', 'obfs-password': 'o', **secured},
            'gecko': {'type': 'hysteria2', 'users': {'u': 'p'}, 'obfs': 'gecko', 'obfs-password': 'o',
                      'obfs-min-packet-size': 600, 'obfs-max-packet-size': 1300, **secured},
            'meeting': {'type': 'hysteria2-realm', 'token': 't'},
            'realm': {'type': 'hysteria2', 'users': {'u': 'p'}, 'realm-opts': meeting, **secured},
            'mieru': {'type': 'mieru', 'transport': 'TCP', 'users': {'u': 'p'}},
            'mieru-udp': {'type': 'mieru', 'transport': 'UDP', 'users': {'u': 'p'}},
            'snell': {'type': 'snell', 'psk': 'p', 'version': 4, 'obfs-opts': {'mode': 'http', 'host': 'h.example'}},
            'snell-6': {'type': 'snell', 'psk': 'p' * 12, 'version': 6, 'mode': 'unshaped'},
            'ssr': {'type': 'shadowsocks', 'cipher': 'chacha20-ietf', 'password': 'p'},     # The same with plain and origin.
            'tuic': {'type': 'tuic', 'users': {UUID: 'p'}, 'alpn': ['h3'], **secured},
            'anytls': {'type': 'anytls', 'users': {'u': 'p'}, **secured},
            'socks': {'type': 'socks', 'users': [{'username': 'u', 'password': 'p'}]},
            'http': {'type': 'http', 'users': [{'username': 'u', 'password': 'p'}]}}
        tls = f'security=tls&sni=s.example&pcs={pin}'
        links = {
            'hybrid': f'vless://{UUID}@{at["hybrid"]}?encryption=mlkem768x25519plus.native.1rtt.'
                      f'{x25519["Password"]}.{mlkem["Client"]}',
            'ech': f'vless://{UUID}@{at["ech"]}?{tls}&ech={quote(ech_config)}&fp=chrome',
            'shadow': f'vless://{UUID}@{at["shadow"]}?security=shadowtls&sni=s.example&pcs={pin}'
                      '&shadow-tls-version=3&shadow-tls-password=outer&fp=chrome',
            'shadowss': f'ss://2022-blake3-aes-256-gcm:{quote(key(7), safe="")}@{at["shadowss"]}'
                        f'?plugin=shadow-tls%3Bhost=s.example%3Bpassword=outer%3Bversion=3%3Bfingerprint={pin}&fp=chrome',
            'ss': f'ss://2022-blake3-aes-256-gcm:{quote(key(7), safe="")}@{at["ss"]}',
            'obfs': ss('aes-128-gcm:p', f'{at["obfs"]}?plugin=obfs-local%3Bobfs%3Dhttp%3Bobfs-host%3Dh.example'),
            'vmess': vmess(add='127.0.0.1', port=ports['vmess'], net='ws', path='/ws?ed=2048', host='h.example', tls=''),
            'mkcp': vmess(add='127.0.0.1', port=ports['mkcp'], net='kcp', path='se ed', type='wechat-video', tls=''),
            'ws': f'vless://{UUID}@{at["ws"]}?{tls}&type=ws&path=/ws',
            'grpc': f'vless://{UUID}@{at["grpc"]}?{tls}&type=grpc&serviceName=svc',
            'unnamed': f'vless://{UUID}@{at["unnamed"]}?{tls}&type=grpc&serviceName=',
            'xhttp': f'vless://{UUID}@{at["xhttp"]}?{tls}&type=xhttp&path=/x&mode=packet-up&alpn=h2',
            'xhttp and a download without tls': f'vless://{UUID}@{at["xhttp"]}?{tls}&type=xhttp&path=/x&mode=packet-up&extra='
            + quote(json.dumps({'downloadSettings': {'address': '127.0.0.1', 'port': plain, 'security': 'none',
                                                     'xhttpSettings': {'path': '/x'}}})),
            'xhttp without tls': f'vless://{UUID}@127.0.0.1:{plain}?security=none&type=xhttp&path=/x',
            'trojan': f'trojan://p%40ss@{at["trojan"]}?{tls}',
            'another name': f'trojan://p%40ss@{at["trojan"]}?security=tls&sni=other.example&vcn=s.example',
            'reality': f'vless://{UUID}@{at["reality"]}?security=reality&pbk={reality["PublicKey"]}&sid=0123abcd'
                       '&sni=s.example&flow=xtls-rprx-vision',
            'hysteria2': f'hy2://p@{at["hysteria2"]}?sni=s.example&pinSHA256={pin}&obfs=salamander&obfs-password=o',
            'gecko': f'hy2://p@{at["gecko"]}?sni=s.example&pinSHA256={pin}&obfs=gecko&obfs-password=o',
            'realm': f'hysteria2+realm+http://t@{at["meeting"]}/cabin?auth=p&sni=s.example&pinSHA256={pin}'
                     f'&stun=127.0.0.1:{stun}',
            'tuic': f'tuic://{UUID}:p@{at["tuic"]}?sni=s.example&pcs={pin}&congestion_control=bbr',
            'anytls': f'anytls://p@{at["anytls"]}?sni=s.example&hpkp={pin}',
            'mieru': f'mierus://u:p@127.0.0.1?port={ports["mieru"]}&protocol=TCP',
            'mieru-udp': f'mierus://u:p@127.0.0.1?port={ports["mieru-udp"]}&protocol=UDP&handshake-mode=HANDSHAKE_NO_WAIT',
            'ssr': ssr('127.0.0.1', str(ports['ssr']), 'origin', 'chacha20-ietf', 'plain', 'p'),
            'socks': f'socks5://u:p@{at["socks"]}', 'http': f'http://u:p@{at["http"]}',
            'refuse a wrong pin': f'trojan://p%40ss@{at["trojan"]}?security=tls&sni=s.example&pcs={PIN}',
            'refuse wrong ech': f'vless://{UUID}@{at["ech"]}?{tls}&ech=' + quote(
                self.generated('ech-keypair', 'cover.example')['Config']),
            'refuse a wrong pin of tuic': f'tuic://{UUID}:p@{at["tuic"]}?sni=s.example&pcs={PIN}',
            'refuse a wrong pin of anytls': f'anytls://p@{at["anytls"]}?sni=s.example&hpkp={PIN}',
            'refuse another name': f'trojan://p%40ss@{at["trojan"]}?security=tls&sni=other.example',
            'refuse a wrong name': f'trojan://p%40ss@{at["trojan"]}?security=tls&sni=s.example&vcn=other.example',
            'refuse a wrong password': f'trojan://no@{at["trojan"]}?{tls}'}
        links['reality hybrid'] = links['reality'] + '&supportX25519MLKEM768=1&fp=chrome'
        links['anytls fresh'] = links['anytls'] + '&disable-reuse=1&fp=firefox'
        for mode in ('auto', 'stream-up', 'stream-one'):
            links['xhttp ' + mode] = links['xhttp'].replace('packet-up', mode)
        for name, download_pin in (('xhttp checked download', pin), ('refuse wrong download pin', PIN)):
            down = {'address': '127.0.0.1', 'port': ports['xhttp'], 'network': 'xhttp', 'security': 'tls',
                    'tlsSettings': {'serverName': 's.example', 'pinnedPeerCertSha256': download_pin},
                    'xhttpSettings': {'path': '/x'}}
            links[name] = links['xhttp stream-up'] + '&extra=' + quote(json.dumps({'downloadSettings': down}))
        # Each link is read, written and read again, so both directions carry traffic.
        nodes = {name: parse_link(to_link(parse_link(link))) for name, link in links.items()}
        for name, options in (('snell', {'psk': 'p', 'version': 4, 'obfs-opts': {'mode': 'http', 'host': 'h.example'}}),
                              ('snell-6', {'psk': 'p' * 12, 'version': 6, 'mode': 'unshaped', 'reuse': True})):
            nodes[name] = make({'type': 'snell', 'server': '127.0.0.1', 'port': ports[name], **options})
        self.assertEqual(servers.keys() - {'meeting'}, {name for name in nodes if ' ' not in name})
        doors = {name: self.port() for name in nodes}
        page = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Page)
        self.addCleanup(page.server_close)
        threading.Thread(target=page.serve_forever, daemon=True).start()
        self.addCleanup(page.shutdown)
        command = self.config(
            tls={'custom-certifactes': [cert.read_text()]}, proxies=[node.outbound(name) for name, node in nodes.items()],
            listeners=[{'name': name + ' in', 'listen': '127.0.0.1', 'port': ports[name], 'proxy': 'DIRECT', **server}
                       for name, server in servers.items()] + [
                {'name': name + ' door', 'type': 'mixed', 'listen': '127.0.0.1', 'port': door, 'proxy': name}
                for name, door in doors.items()])
        log = open(self.folder / 'core.log', 'w+')
        self.addCleanup(log.close)
        core = subprocess.Popen(command, stdout=log, stderr=log)
        self.addCleanup(core.wait, 5)
        self.addCleanup(core.terminate)

        def fetch(name):
            deadline = time.monotonic() + (2 if name.startswith('refuse') else 12)
            while True:
                connection = http.client.HTTPConnection('127.0.0.1', doors[name], timeout=3)
                try:
                    connection.set_tunnel('127.0.0.1', page.server_port)
                    connection.request('GET', '/' + quote(name))
                    return connection.getresponse().read().decode()
                except (OSError, http.client.HTTPException) as exc:
                    if name.startswith('refuse') and not isinstance(exc, ConnectionRefusedError):
                        return 'refused'
                    if core.poll() is not None or time.monotonic() > deadline:
                        log.seek(0)
                        return f'{type(exc).__name__}: {log.read()[-600:]}'
                    time.sleep(0.1)
                finally:
                    connection.close()

        with ThreadPoolExecutor(8) as pool:
            for name, answer in zip(nodes, pool.map(fetch, nodes)):
                with self.subTest(name):
                    self.assertEqual(answer, 'refused' if name.startswith('refuse') else 'reached /' + quote(name))


if __name__ == '__main__':
    unittest.main()
