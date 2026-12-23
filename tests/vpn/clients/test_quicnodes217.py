"""Private QUIC uplinks retain authentication and the same narrow HTTPS destination."""
import base64
import hashlib
import json
import os
import socket
import ssl
import sys
import unittest
from unittest.mock import patch

from tests.vpn import test_personalclient215 as native

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError


USER = 'a1281ad7-799d-43e8-8688-4803314b9f4b'
SECRET = 'test-secret%3Afor%40owner'
HOST = '93.184.216.34:18443'
PARAMS = '/?sni=gateway.invalid&alpn=h3'
HY = f'hysteria2://{SECRET}@{HOST}{PARAMS}'
TUIC = f'tuic://{USER}:{SECRET}@{HOST}{PARAMS}'


class QuicNodes(unittest.TestCase):
    def test_pinned_server_authentication_and_tcp_only_service(self):
        raw = f'{HY}\n{TUIC}'.encode()
        parsed = vpn_nodes.parse(raw)
        self.assertEqual(parsed, vpn_nodes.parse(base64.b64encode(raw)))
        self.assertEqual(parsed, vpn_nodes.parse(raw.replace(b'hysteria2://', b'hy2://')))
        for node in parsed:
            expected_id = USER if node.kind == 'tuic' else None
            self.assertEqual(node.user_id, expected_id)
            self.assertNotIn(USER, repr(node))
            self.assertNotIn('secret', repr(node))
            for client in ('mihomo', 'sing-box'):
                profile = vpn_nodes.client_profile(node, 'owner.invalid', 15432, client, 'local-only')
                self.assertNotIn('secret', repr(profile))
                data = json.loads(profile.to_bytes())
                if client == 'mihomo':
                    upstream, = data['proxies']
                    self.assertEqual(data['authentication'], ['workbench:local-only'])
                    self.assertFalse(data['allow-lan'])
                    self.assertFalse(upstream['skip-cert-verify'])
                    self.assertEqual(upstream['sni'], 'gateway.invalid')
                    self.assertEqual(data['rules'], ['NETWORK,UDP,REJECT',
                        'AND,((DOMAIN,owner.invalid),(DST-PORT,443)),Personal', 'MATCH,REJECT'])
                    self.assertFalse(upstream['udp'])
                else:
                    upstream, = data['outbounds']
                    self.assertEqual(upstream['tls'], dict(enabled=True, server_name='gateway.invalid',
                                                            insecure=False, alpn=['h3']))
                    self.assertEqual(data['inbounds'][0]['listen'], '127.0.0.1')
                    self.assertEqual(data['route']['rules'], [
                        dict(domain=['owner.invalid'], port=443, network='tcp', action='route', outbound='Personal'),
                        dict(action='reject')])
                self.assertEqual(upstream['type'], node.kind)
                self.assertEqual(upstream.get('uuid'), expected_id)
                self.assertEqual(upstream['password'], 'test-secret:for@owner')
            split = vpn_nodes.render(node, 'owner.invalid', None, None, address='93.184.216.36', platform='linux')
            config = json.loads(split.to_bytes())
            self.assertEqual(config['tun']['route-address'], ['93.184.216.36/32'])
            self.assertNotIn('mixed-port', config)
            self.assertEqual(config['rules'][0], 'NETWORK,UDP,REJECT')

    def test_reject_insecure_ambiguous_or_unowned_inputs_atomically(self):
        invalid = [HY.replace(SECRET, 'short'), HY.replace(SECRET, 'other:' + SECRET),
                   TUIC.replace(USER, '00000000-0000-0000-0000-000000000000'),
                   TUIC.replace(USER, 'not-a-uuid'), TUIC.replace(SECRET, SECRET + '%00'),
                   TUIC.replace(SECRET, 'short'), TUIC.replace(':' + SECRET, ''),
                   HY + '\n' + HY.replace('hysteria2:', 'hy2:')]
        for base in (HY, TUIC):
            invalid.extend((base + '&insecure=1', base + '&sni=another.invalid',
                            base.replace(PARAMS, ''), base.replace('alpn=h3', 'alpn=h2'),
                            base.replace('gateway.invalid', 'localhost'),
                            base.replace(HOST, '127.0.0.1:443'), base.replace(HOST, 'gateway.invalid:443'),
                            base.replace(HOST, HOST + ',10443'), base.replace('/?', '/bad?'),
                            base.replace('%3A', '%0A'), base + '&plugin=unknown'))
        for index, value in enumerate(invalid):
            with self.subTest(case=index), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse((value + '\n' + (HY if value.startswith('tuic:') else TUIC)).encode())


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class NativeNodePorts(unittest.TestCase):
    setUp = native.NativeClients.setUp
    launch = native.NativeClients.launch
    denied = native.NativeClients.denied
    cli = native.NativeClients.cli

    def test_six_native_exports_without_system_routing(self):
        import httpx

        # The fixture allows loopback and trusts only a disposable test CA.
        # All three server listeners share one SS/TCP or QUIC/UDP address.
        host = native._HOST
        tls = dict(self.peer['inbounds'][0]['tls'], alpn=['h3'])
        # The pinned Mihomo builds QUIC transports before custom-certifactes
        # are loaded. The local peer therefore sends the synthetic CA as a
        # non-leaf certificate. Pin only that CA (never the leaf) so Mihomo
        # verifies the chain, clock and DNS name without editing host trust.
        root = self.roots.read_text()
        with (self.home / 'leaf.pem').open('a') as chain:
            chain.write(root)
        pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(root)).hexdigest()
        encode = vpn_core._encode

        def local_ca(doc):
            for entry in doc.get('proxies', []):
                if entry['type'] in ('hysteria2', 'tuic'):
                    self.assertFalse(entry['skip-cert-verify'])
                    entry['fingerprint'] = pin
            return encode(doc)

        self.enterContext(patch.object(vpn_core, '_encode', local_ca))
        password = native._USER
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as first, socket.socket(
                socket.AF_INET, socket.SOCK_DGRAM) as second:
            first.bind((host, 0))
            second.bind((host, 0))
            a, b = first.getsockname()[1], second.getsockname()[1]
        c = native.free_port()
        self.peer['inbounds'] = [
            dict(type='hysteria2', tag='hy2', listen=host, listen_port=a, tls=tls, users=[dict(password=password)]),
            dict(type='tuic', tag='tuic', listen=host, listen_port=b, tls=tls,
                 users=[dict(uuid=USER, password=password)]),
            dict(type='shadowsocks', tag='ss', listen=host, listen_port=c,
                 network='tcp', method='aes-256-gcm', password=password),
        ]
        server = self.home / 'peer.json'
        server.write_text(json.dumps(self.peer))
        auth = base64.urlsafe_b64encode(f'aes-256-gcm:{password}'.encode()).decode().rstrip('=')
        self.conf.write_text(f'hy2://{password}@{host}:{a}/?sni=proxy.test\n'
                             f'tuic://{USER}:{password}@{host}:{b}/?sni=proxy.test&alpn=h3\n'
                             f'ss://{auth}@{host}:{c}\n')
        with self.launch(server, [c]):
            for n, kind in enumerate(('hysteria2', 'tuic', 'ss'), 1):
                for client in ('mihomo', 'sing-box'):
                    port = native.free_port()
                    dest = self.home / (kind + client)
                    flags = ['--export-port', str(n), '--client', client, '--port', str(port), '--output', str(dest)]
                    before = len(self.origin.requests)
                    plan = self.cli(flags)
                    result = self.cli([*flags, '--confirm', plan['confirm'], '--confirm-owner', '--confirm-credentials'])
                    self.assertEqual(result['state'], 'exported')
                    self.assertEqual(result['rows'][0]['protocol'], kind)
                    self.assertNotIn(USER, str(result))
                    profile = dest / result['filename']
                    config = json.loads(profile.read_bytes())
                    local_key = (config['authentication'][0].split(':')[1] if client == 'mihomo'
                                 else config['inbounds'][0]['users'][0]['password'])
                    with self.launch(profile, [port]):
                        for protocol in ('http', 'socks5'):
                            proxy = httpx.Proxy(f'{protocol}://{host}:{port}', auth=('workbench', local_key))
                            with httpx.Client(proxy=proxy, trust_env=False, timeout=5,
                                              verify=ssl.create_default_context(cafile=self.roots)) as http:
                                self.assertEqual(http.head('https://site.test/').status_code, 204)
                        self.denied(port, local_key, host='proxy.test')
                        self.denied(port, local_key, destination=444)
                        self.denied(port, None)
                    self.assertEqual(len(self.origin.requests), before + 3)
            self.conf.write_text(self.conf.read_text().replace('proxy.test', 'wrong.test'))
            for row in ('1', '2'):
                refused = self.home / ('wrong-name-' + row)
                flags = ['--export-port', row, '--client', 'mihomo', '--port', str(native.free_port()),
                         '--output', str(refused)]
                plan = self.cli(flags)
                result = self.cli([*flags, '--confirm', plan['confirm'], '--confirm-owner',
                                   '--confirm-credentials'], 1)
                self.assertIn(result['rows'][0]['result'], ('path_unconfirmed', 'timeout'))
                self.assertFalse(refused.exists())
        self.assertEqual(self.origin.requests, [('site.test', None)] * 18)
