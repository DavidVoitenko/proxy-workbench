"""Private sing-box outbounds. Synthetic input and simulated publisher, core and probes."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_mixpanel236 as desktop, test_node217 as ss, test_node221 as clash
from tests.vpn.clients import test_nodes201 as nodes, test_remote231 as remote


_TLS = dict(enabled=True, server_name='exit.invalid')
_SERVER = dict(server=nodes._SERVER, server_port=443)
_VLESS = dict(_SERVER, type='vless', tag=clash._LABEL, uuid=nodes._KEY, tls=_TLS)
_VMESS = dict(_SERVER, type='vmess', server_port=18443, uuid=nodes._KEY, tls=_TLS, alter_id=0, security='auto')
_TROJAN = dict(_SERVER, type='trojan', password=nodes._USER, tls=dict(_TLS, insecure=False))
_HY = dict(_SERVER, type='hysteria2', server_port=18443, password=clash._HY['password'],
           tls=dict(enabled=True, server_name='gateway.invalid', alpn=['h3']))
_TUIC = dict(_HY, type='tuic', uuid=clash._TUIC['uuid'])
_SS = dict(_SERVER, type='shadowsocks', server_port=18443, method='aes-256-gcm', password=ss._PASSWORD)
_ROWS = [_VLESS, _VMESS, _TROJAN, _HY, _TUIC, _SS]
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'


def document(rows, **extra):
    return json.dumps(dict(outbounds=rows, **extra)).encode()


class Outbounds(unittest.TestCase):
    def test_same_nodes_as_clash_and_exported_outbounds(self):
        expected = vpn_nodes.parse(clash.document(clash._ROWS))
        self.assertEqual(vpn_nodes.parse(b'\xef\xbb\xbf\n' + document(_ROWS)), expected)
        expected += vpn_nodes.parse('\n'.join(ss.ss2022(bits)[0] for bits in (128, 256)).encode())
        exported = []
        for i, node in enumerate(expected):
            profile = vpn_nodes.client_profile(node, 'owner.invalid', 15432, 'sing-box', 'local-only').to_bytes()
            with self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(profile)
            outbound, = json.loads(profile)['outbounds']
            exported.append(dict(outbound, tag=f'Узел {i}'))
        self.assertEqual(vpn_nodes.parse(document(exported)), expected)

    def test_reject_whole_profile_and_duplicates(self):
        raw = document([_VLESS])
        invalid = [
            document([]), document({}), document([_VLESS, None]), raw + raw, raw.ljust(16385),
            document([dict(_TROJAN, server_port=i) for i in range(1, 10)]),
            document([_VLESS, dict(_VMESS, tag=clash._LABEL)]),
            document([_VLESS, dict(_VLESS, tag='other', uuid=nodes._KEY.upper())]),
            raw.replace(b'"outbounds":', b'"outbounds": [], "outbounds":'),
            raw.replace(b'"server_port":', b'"server_port": 80, "server_port":'),
            raw.replace(b'"enabled":', br'"enabled": false, "enabl\u0065d":'),
        ]
        for key in ('inbounds', 'route', 'dns', 'experimental', 'log', 'proxies', 'endpoints', 'services'):
            invalid.append(document(_ROWS, **{key: {}}))
        for i, value in enumerate(invalid):
            with self.subTest(i=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(value)

    def test_reject_unsupported_or_ambiguous_fields_in_any_row(self):
        invalid = [
            dict(_VLESS, uuid=None), dict(_VLESS, flow=''), dict(_VLESS, tls=True),
            dict(_VMESS, alter_id=False), dict(_VMESS, security='none'), dict(_VMESS, alter_id=1),
            dict(_TROJAN, password='too short'), dict(_HY, obfs={}), dict(_HY, server_ports=['1:2']),
            dict(_HY, tls=dict(_HY['tls'], alpn=['h3', 'h2'])), dict(_TUIC, uuid='bad'),
            dict(_SS, method='none'), dict(_SS, method='2022-blake3-aes-128-gcm'),
            dict(_SS, plugin='obfs'), dict(_SS, tls=_TLS),
        ]
        for extra in (dict(enabled=1), dict(enabled=False), dict(insecure=True), dict(insecure=0),
                      dict(server_name='localhost'), dict(reality={}), dict(utls={}), dict(alpn=['h3']),
                      dict(certificate_path='test'), dict(disable_sni=True), {'skip-cert-verify': False}):
            invalid.append(dict(_VLESS, tls=_TLS | extra))
        for row in _ROWS:
            for key in row.keys() - {'tag'}:
                invalid.append({k: v for k, v in row.items() if k != key})
            for changes in (dict(server_port=443.0), dict(server_port='443'), dict(server_port=True),
                            dict(server_port=0), dict(server_port=65536), dict(server='10.0.0.1'),
                            dict(server='test.invalid'), dict(network='udp'), dict(network=['tcp']),
                            dict(type='selector'), dict(type='direct'), dict(tag=''), dict(tag='a\nb'),
                            dict(tag=None), dict(detour='other'), dict(transport={}), dict(domain_resolver={}),
                            dict(multiplex={}), dict(unknown=None)):
                invalid.append(row | changes)
        for i, value in enumerate(invalid):
            with self.subTest(i=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(document([dict(_TROJAN, server_port=444), value]))

    @unittest.skipUnless(os.environ.get(_SING) and os.environ.get(_SING + '_SHA256'), 'requires pinned sing-box')
    def test_native_check_synthetic_list_without_starting_a_service(self):
        binary = Path(os.environ[_SING]).resolve()
        self.assertEqual(hashlib.sha256(binary.read_bytes()).hexdigest(), os.environ[_SING + '_SHA256'])
        rows = [dict(row, tag=f'node-{i}', network='tcp') for i, row in enumerate(_ROWS)]
        for bits in (128, 256):
            rows.append(dict(_SS, tag=f'key-{bits}', method=f'2022-blake3-aes-{bits}-gcm', password=ss.ss2022(bits)[1]))
        raw = document(rows)
        self.assertEqual(len(vpn_nodes.parse(raw)), 8)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'synthetic.json'
            path.write_bytes(raw)
            subprocess.run([binary, 'check', '-c', path], cwd=folder, timeout=10, check=True, capture_output=True)


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OwnerImport(unittest.TestCase):
    prepare = desktop.MixedPanel.prepare
    attach = desktop.MixedPanel.attach
    download = desktop.MixedPanel.download
    request = desktop.MixedPanel.request
    plan = desktop.MixedPanel.plan
    approve = desktop.MixedPanel.approve
    finish = desktop.MixedPanel.finish
    review = desktop.MixedPanel.review
    check = desktop.MixedPanel.check
    cli = remote.PrivateLists.cli
    apply = remote.PrivateLists.apply

    def setUp(self):
        desktop.MixedPanel.setUp(self)
        self.bodies = [document(_ROWS[:2]), document(_ROWS[2:4]),
                       clash.document([clash._VLESS]), document(_ROWS[4:])]
        self.conf.write_bytes(self.bodies[0])
        self.paths[2].write_bytes(self.bodies[2])
        for index in (1, 3):
            self.sources[index][2] = remote.digest(self.bodies[index])
        self.options = [*self.first[:3], self.sources[1][2], *self.local, *self.last[:3], self.sources[3][2]]

    def test_same_mixed_batch_through_cli_and_desktop(self):
        first = self.cli()
        self.get.assert_not_called()
        plan = self.apply(first)
        self.start.assert_not_called()
        self.assertEqual([row['protocol'] for row in plan['rows']], [r['type'] for r in clash._ROWS])
        self.assertEqual(plan['rows'][0]['duplicates'], [dict(source=3, source_row=1)])
        self.assertEqual(self.apply(plan)['available_rows'], [1, 2, 3, 4, 5, 6])
        review = self.review()
        self.assertEqual(review['rows'], plan['rows'])
        self.assertEqual(self.start.call_count, 6)
        result = self.check(review)
        self.assertEqual([r['http_status'] for r in result['rows']], [204] * 6)
        for secret in clash._PRIVATE:
            self.assertNotIn(secret, str((review, result)))
        expected = vpn_nodes.parse(clash.document(clash._ROWS))
        self.assertEqual(self.start.call_count, 12)
        for call, node in zip(self.start.call_args_list, expected * 2, strict=True):
            profile = json.loads(call.args[2].to_bytes())
            self.assertEqual(profile['proxies'], [node.outbound()])
            self.assertEqual(profile['rules'][-1], 'MATCH,REJECT')

    def test_unsupported_local_or_remote_settings_and_changed_pin(self):
        self.conf.write_bytes(document(_ROWS[:2], dns={}))
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_node_list')
        self.get.assert_not_called()
        self.conf.write_bytes(self.bodies[0])
        plan = self.apply(self.cli())
        self.bodies[1] += b'\n'
        self.assertEqual(self.apply(plan, expected=2)['code'], 'subscription_changed')
        self.bodies[1] = document(_ROWS[2:4], route={})
        self.options[3] = remote.digest(self.bodies[1])
        self.get.reset_mock()
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'invalid_node_list')
        self.assertEqual(self.get.call_count, 1)
        self.start.assert_not_called()
