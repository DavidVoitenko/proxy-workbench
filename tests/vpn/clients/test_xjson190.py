"""Private Xray and V2Ray Shadowsocks files and pinned, loopback-only feeds."""
from contextlib import ExitStack
import json
import os
import socket
import ssl
import sys
import unittest

from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_desktopnode209 as desktop, test_node_results202 as results
from tests.vpn import test_personalclient215 as native
from tests.vpn.clients import test_resumeprofile213 as resume
from tests.vpn.clients import test_sipfiles186 as sip, test_xray_import179 as xray

_EMAIL = 'private-label@example.invalid'
_SERVERS = [dict(address=s['server'], port=s['server_port'], method=s['method'], password=s['password'])
            for s in sip._ROWS]


def outbound(server, wrapped=False):
    return dict(protocol='shadowsocks', settings={'servers': [server]} if wrapped else server)


_ROWS = [dict(outbound(dict(server, level=0, email=_EMAIL), i % 2), tag=f'Private label {i}')
         for i, server in enumerate(_SERVERS)]
_BODY = xray.document(_ROWS + xray._ROWS)
_REVIEW = [dict(row=i, protocol=kind) for i, kind in enumerate(['ss'] * 5 + ['vless', 'vmess', 'trojan'], 1)]


class ShadowsocksJSON(unittest.TestCase):
    def test_both_shapes_match_sip008_and_mix_with_tls_entries(self):
        expected = vpn_nodes.parse(sip.document())
        for wrapped in (False, True):
            raw = xray.document([outbound(s, wrapped) for s in _SERVERS])
            self.assertEqual(vpn_nodes.parse(raw), expected)
        self.assertEqual(vpn_nodes.parse(_BODY), expected + vpn_nodes.parse(xray.document(xray._ROWS)))
        combined, origins = vpn_nodes.combine([xray.document(_ROWS), sip.document(sip._ROWS[:3])])
        self.assertEqual(combined, expected)
        for i, origin in enumerate(origins[:3], 1):
            self.assertEqual(origin['duplicates'], [dict(source=2, source_row=i)])

    def test_ambiguous_or_unsupported_row_rejects_entire_file(self):
        server = _SERVERS[0]
        bad = [{k: v for k, v in server.items() if k != key} for key in server]
        for key, values in {
            'address': [None, 'localhost', '127.0.0.1', '10.0.0.1', '::1', 42],
            'port': [False, '443', 1.0, 0, 65536], 'level': [False, '0', 0.0, 1, None],
            'email': [None, [], 'invalid\nlabel', 'z' * 129],
            'method': ['none', 'aes-256-cfb', 'aes-192-gcm', '2022-blake3-chacha20-poly1305', [], None],
            'password': ['short', 'invalid secret', 'x' * 129, None, 123456789012],
            'network': ['udp', 'tcp'], 'plugin': ['', 'custom'], 'plugin_opts': [''],
            'uot': [True, False], 'users': [[]], 'streamSettings': [{}], 'ivCheck': [True],
        }.items():
            bad.extend(server | {key: value} for value in values)
        bad.extend([dict(_SERVERS[-1], password=_SERVERS[-2]['password']),
                    dict(_SERVERS[-1], password=_SERVERS[-1]['password'].rstrip('='))])
        invalid = [outbound(s, wrapped) for s in bad for wrapped in (True, False)]
        invalid += [outbound(s) for s in (None, [], dict(server, servers=[server]), dict(servers=[server], level=0))]
        invalid += [outbound(dict(servers=v)) for v in (None, [], {}, [None], [server, _SERVERS[1]])]
        row = outbound(server)
        invalid += [row | change for change in (
            dict(streamSettings={}), dict(streamSettings=xray._STREAM), dict(protocol='ss'), dict(tag=xray._TAG),
            dict(mux={}), dict(proxySettings={}), dict(settings=dict(servers=[dict(servers=[server])])),
            dict(type='shadowsocks'), dict(email=_EMAIL), dict(plugin='custom'))]
        cases = [xray.document([xray._ROWS[0], item]) for item in invalid]
        cases += [xray.document([_ROWS[0], outbound(server, True)]),
                  xray.document([row]).replace(b'"method":', br'"metho\u0064": "none", "method":'),
                  xray.document([row], routing={}), xray.document([row, dict(type='direct')])]
        for index, raw in enumerate(cases):
            with self.subTest(index=index), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(raw)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OwnerImport(unittest.TestCase):
    attach = sip.OwnerImport.attach
    approve = sip.OwnerImport.approve
    finish = sip.OwnerImport.finish
    cli = sip.OwnerImport.cli
    request = sip.OwnerImport.request
    download = sip.OwnerImport.download
    publisher = sip.OwnerImport.publisher
    export_row = sip.OwnerImport.export_row

    def setUp(self):
        resume.Resume.setUp(self)
        self.conf.write_bytes(_BODY)
        results.Results.launch(self)

    def redacted(self, reply):
        sip.OwnerImport.redacted(self, reply)
        for marker in (_EMAIL, 'Private label', xray._TAG):
            self.assertNotIn(marker, str(reply))
        return reply

    def test_local_rejection_and_cli_export(self):
        plan = self.cli()
        self.assertEqual(plan['rows'], _REVIEW)
        self.conf.write_bytes(_BODY.replace(b'Private label', b'Changed label'))
        self.assertEqual(self.cli('--confirm-owner', '--confirm', plan['confirm'], expected=2)['code'],
                         'review_changed')
        self.conf.write_bytes(xray.document([xray._ROWS[0], outbound(dict(_SERVERS[1], plugin='custom'), True)]))
        for report in (self.cli(expected=2), self.request('preview', **self.spec)):
            self.assertEqual(report['code'], 'invalid_node_list')
        self.start.assert_not_called()
        self.conf.write_bytes(_BODY)
        self.export_row(4)

    def check_profile(self, data, index):
        node = vpn_nodes.parse(sip.document())[index - 1]
        expected = vpn_nodes.render(node, 'owner.invalid', None, None, address=desktop.ADDRESS, platform='linux')
        self.assertTrue(data == expected.to_bytes())

    def test_cli_subscription_check_then_export(self):
        server = self.publisher(*([_BODY] * 4))
        self.args.extend(['--subscription-host', self.spec['subscription_host'],
                          '--fetch-sha256', self.spec['fetch_sha256']])
        consent = ['--confirm-owner', '--confirm-credentials', '--confirm']
        first = self.cli('--resumable')
        self.assertFalse(server.requests)
        plan = self.cli('--resumable', *consent, first['confirm'])
        self.assertEqual(plan['rows'], _REVIEW)
        self.start.assert_not_called()
        saved = self.cli('--resumable', *consent, plan['confirm'])
        output = self.home / 'split'
        flags = ['--from-check', saved['checked_receipt'], '--tun', '5', '--route-ip', desktop.ADDRESS,
                 '--platform', 'linux', '--output', str(output)]
        review = self.cli(*flags, *consent, self.cli(*flags)['confirm'])
        self.assertEqual(review['rows'], [_REVIEW[4]])
        self.assertEqual(self.cli(*flags, *consent, review['confirm'], expected=2)['code'], 'confirmation_required')
        self.assertFalse(output.exists())
        report = self.cli(*flags, *consent, review['confirm'], '--confirm-route')
        self.assertEqual(report['state'], 'exported')
        self.check_profile((output / 'personal-node.yaml').read_bytes(), 5)
        self.assertEqual(len(server.requests), 4)

    def test_pinned_but_invalid_subscription_cannot_start_nodes(self):
        bad = xray.document([_ROWS[0], xray._ROWS[0], outbound(dict(_SERVERS[1], level=1), True)])
        server = self.publisher(bad)
        flags = ['--subscription-host', self.spec['subscription_host'], '--fetch-sha256', self.spec['fetch_sha256'],
                 '--resumable']
        first = self.cli(*flags)
        failed = self.cli(*flags, '--confirm-owner', '--confirm-credentials', '--confirm', first['confirm'], expected=2)
        self.assertEqual(failed['code'], 'invalid_node_list')
        self.assertEqual(len(server.requests), 1)
        self.start.assert_not_called()

    def test_changed_subscription_cannot_start_nodes(self):
        self.publisher(_BODY, _BODY.replace(_EMAIL.encode(), b'changed@example.invalid'))
        flags = ['--subscription-host', self.spec['subscription_host'], '--fetch-sha256', self.spec['fetch_sha256'],
                 '--resumable']
        consent = ['--confirm-owner', '--confirm-credentials', '--confirm']
        review = self.cli(*flags, *consent, self.cli(*flags)['confirm'])
        self.assertEqual(self.cli(*flags, *consent, review['confirm'], expected=2)['code'], 'subscription_changed')
        self.start.assert_not_called()

    def desktop_export(self, remote):
        def review(action, fields):
            plan = self.request(action, **fields)
            if not remote:
                return plan
            self.assertTrue(plan['fetch_only'])
            start = self.approve(plan)
            self.finish()
            return self.request('status', claim=start['claim'])

        plan = review('subscription_preview' if remote else 'preview', self.spec)
        self.assertEqual(plan['rows'], _REVIEW)
        self.probe.assert_not_called()
        result = self.approve(plan, 'subscription_check') if remote else results.Results.begin(self, plan)
        self.assertEqual(result['state'], 'checking')
        self.finish()
        saved = self.request('results')['results']
        self.assertEqual([row['http_status'] for row in saved['rows']], [204] * 8)
        choice = {k: v for k, v in self.spec.items() if k not in ('serve', 'seconds')}
        choice.update(batch=saved['batch'], row=2, platform='linux', route_ip=desktop.ADDRESS)
        selected = review('tun_preview', choice)
        self.check_profile(self.download(selected)['profile'].encode(), 2)
        self.assertFalse(self.download(selected)['ok'])
        self.assertNotIn('profile', self.request('status'))

    def test_desktop_local_export(self):
        self.desktop_export(False)

    def test_desktop_subscription_export(self):
        server = self.publisher(*([_BODY] * 4))
        first = self.request('subscription_preview', **self.spec)
        self.assertFalse(self.approve(first, confirm_credentials=False)['ok'])
        self.assertFalse(server.requests)
        self.desktop_export(True)
        self.assertEqual(len(server.requests), 4)


@unittest.skipUnless(native.native_available(), 'native macOS or isolated Linux with pinned clients required')
class NativeExports(unittest.TestCase):
    setUp = native.NativeClients.setUp
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch

    def test_http_and_socks_on_both_clients(self):
        import httpx

        # Use the existing loopback HTTPS fixture with a disposable trust root.
        rows = []
        self.peer['inbounds'] = []
        with ExitStack() as ports:
            for i, server in enumerate(_SERVERS):
                sock = ports.enter_context(socket.socket())
                sock.bind((native._HOST, 0))
                port = sock.getsockname()[1]
                rows.append(outbound(dict(server, address=native._HOST, port=port, email=_EMAIL, level=0), i % 2))
                self.peer['inbounds'].append(dict(type='shadowsocks', tag=str(i), listen=native._HOST,
                                                   listen_port=port, network='tcp', method=server['method'],
                                                   password=server['password']))
        self.conf.write_bytes(xray.document(rows))
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        trust = ssl.create_default_context(cafile=self.roots)
        with self.launch(peer, [item['listen_port'] for item in self.peer['inbounds']]):
            for i, server in enumerate(_SERVERS, 1):
                for client in ('mihomo', 'sing-box'):
                    with self.subTest(method=server['method'], client=client):
                        port = native.free_port()
                        output = self.home / f'export-{i}-{client}'
                        flags = ['--export-port', str(i), '--client', client, '--port', str(port),
                                 '--output', str(output)]
                        plan = self.cli(flags)
                        self.assertEqual(plan['rows'], [_REVIEW[i-1]])
                        result = self.cli([*flags, '--confirm', plan['confirm'], '--confirm-owner',
                                           '--confirm-credentials'])
                        self.assertEqual(result['state'], 'exported')
                        profile = output / result['filename']
                        config = json.loads(profile.read_bytes())
                        self.assertNotIn(_EMAIL, str((plan, result, config)))
                        password = (config['authentication'][0].split(':')[1] if client == 'mihomo'
                                    else config['inbounds'][0]['users'][0]['password'])
                        with self.launch(profile, [port]):
                            for protocol in ('http', 'socks5'):
                                proxy = httpx.Proxy(f'{protocol}://{native._HOST}:{port}', auth=('workbench', password))
                                with httpx.Client(proxy=proxy, trust_env=False, timeout=5, verify=trust) as http:
                                    self.assertEqual(http.head('https://site.test/').status_code, 204)
        self.assertEqual(self.origin.requests, [('site.test', None)] * 30)
