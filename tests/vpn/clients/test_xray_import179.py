"""Private TCP/TLS JSON lists through node-port and the Desktop handler, offline."""
import hashlib
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.base import local_network
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_node_results202 as desktop, test_nodes201 as nodes


_TAG = 'Private Office'
_TLS = dict(serverName='exit.invalid')
_STREAM = dict(network='tcp', security='tls', tlsSettings=_TLS)
_SERVER = dict(address=nodes._SERVER, port=443)
_VLESS = dict(id=nodes._KEY, encryption='none')
_VMESS = dict(id=nodes._KEY, alterId=0, security='auto')
_TROJAN = dict(_SERVER, password=nodes._USER)


def outbound(protocol, server):
    key = 'servers' if protocol == 'trojan' else 'vnext'
    return dict(protocol=protocol, settings={key: [server]}, streamSettings=_STREAM)


_ROWS = [
    dict(outbound('vless', dict(_SERVER, users=[_VLESS])), tag=_TAG),
    outbound('vmess', dict(_SERVER, port=18443, users=[_VMESS])),
    dict(outbound('trojan', _TROJAN), streamSettings=dict(_STREAM, tlsSettings=dict(_TLS, allowInsecure=False))),
]


def document(rows, **extra):
    return json.dumps(dict(outbounds=rows, **extra)).encode()


class Outbounds(unittest.TestCase):
    def test_normalize_as_links_and_keep_limits(self):
        expected = vpn_nodes.parse(nodes._LIST)
        raw = document(_ROWS)
        self.assertEqual(vpn_nodes.parse(b'\xef\xbb\xbf\n' + raw), expected)
        combined, origins = vpn_nodes.combine([raw, nodes._LIST])
        self.assertEqual(combined, expected)
        for i, origin in enumerate(origins, 1):
            self.assertEqual(origin['duplicates'], [dict(source=2, source_row=i)])
        rows = [outbound('trojan', dict(_TROJAN, port=i)) for i in range(1, 10)]
        self.assertEqual(len(vpn_nodes.parse(document(rows[:8]).ljust(16384))), 8)
        for data in (document(rows), raw.ljust(16385)):
            with self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(data)

    def test_reject_ambiguous_documents(self):
        raw = document(_ROWS)
        sing = dict(type='trojan', server=nodes._SERVER, server_port=8443, password=nodes._USER,
                    tls=dict(enabled=True, server_name='exit.invalid'))
        duplicate = outbound('vless', dict(_SERVER, users=[dict(_VLESS, id=nodes._KEY.upper())]))
        cases = [
            raw + raw, document([]), document([None]), document([_ROWS[0], None]),
            document([_ROWS[0], sing]), document([sing, _ROWS[0]]), document([sing | _ROWS[2]]),
            document([_ROWS[0], dict(duplicate, tag='other')]), document([_ROWS[0], dict(_ROWS[2], tag=_TAG)]),
            raw.replace(b'"outbounds":', b'"outbounds": [], "outbounds":'),
            raw.replace(b'"protocol":', b'"protocol": "direct", "protocol":'),
            raw.replace(b'"id":', br'"id": null, "i\u0064":'),
            raw.replace(b'"allowInsecure":', br'"allowInsecure": true, "allowInsecur\u0065":'),
            raw.replace(b'18443', b'NaN'),
        ]
        for key in ('routing', 'inbounds', 'dns', 'policy', 'log', 'transport', 'proxies'):
            cases.append(document(_ROWS, **{key: {}}))
        for index, value in enumerate(cases):
            with self.subTest(index=index), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(value)

    def test_require_every_field_except_tag_and_allow_insecure(self):
        def without_one_field(obj):
            for key, value in obj.items():
                if key not in ('tag', 'allowInsecure'):
                    yield {k: v for k, v in obj.items() if k != key}
                if isinstance(value, dict):
                    for child in without_one_field(value):
                        yield obj | {key: child}
                elif isinstance(value, list):
                    for child in without_one_field(value[0]):
                        yield obj | {key: [child]}

        for row in _ROWS:
            for index, partial in enumerate(without_one_field(row)):
                with self.subTest(protocol=row['protocol'], index=index), self.assertRaisesRegex(
                        VpnError, '^invalid_node_list$'):
                    vpn_nodes.parse(document([partial]))

    def test_reject_unsupported_options_in_later_rows(self):
        row = _ROWS[0]
        invalid = [dict(row, **extra) for extra in (
            dict(tag=''), dict(tag=' office'), dict(tag='a\nb'), dict(tag=None), dict(protocol='freedom'),
            dict(proxySettings={}), dict(mux={}), dict(sendThrough='0.0.0.0'), dict(plugin='custom'),
            dict(streamSettings=[]), dict(settings=None), dict(settings=dict(servers=[_TROJAN])),
            dict(settings=dict(row['settings'], servers=[_TROJAN])))]
        for extra in (dict(network='ws'), dict(network='grpc'), dict(security='none'), dict(security='xtls'),
                      dict(security='reality'), dict(realitySettings={}), dict(tcpSettings={}), dict(sockopt={}),
                      dict(tlsSettings=None)):
            invalid.append(dict(row, streamSettings=_STREAM | extra))
        for extra in (dict(allowInsecure=True), dict(allowInsecure=0), dict(allowInsecure='false'),
                      dict(serverName='localhost'), dict(serverName='Exit.invalid'), dict(fingerprint='chrome'),
                      dict(alpn=['h2']), dict(certificates=[])):
            invalid.append(dict(row, streamSettings=dict(_STREAM, tlsSettings=_TLS | extra)))
        server, = row['settings']['vnext']
        invalid.extend([
            dict(_ROWS[2], settings=dict(servers=[_TROJAN, dict(_TROJAN, port=444)])),
            dict(row, settings=dict(vnext=[server, dict(server, port=444)])),
            outbound('vless', dict(_SERVER, users=[_VLESS, _VLESS])),
        ])
        for value in (None, {}, [], [None]):
            invalid.append(dict(_ROWS[2], settings=dict(servers=value)))
            invalid.append(dict(row, settings=dict(vnext=value)))
            invalid.append(outbound('vless', dict(_SERVER, users=value)))
        for extra in (dict(port=True), dict(port='443'), dict(port=443.0), dict(port=0), dict(port=65536),
                      dict(address='10.1.0.1'), dict(address='node.invalid'), dict(password='short'),
                      dict(password='secret\npassword'), dict(flow=''), dict(level=1)):
            invalid.append(outbound('trojan', _TROJAN | extra))
        for extra in (dict(id='bad'), dict(encryption='auto'), dict(flow='xtls-rprx-vision'), dict(email='x')):
            invalid.append(outbound('vless', dict(_SERVER, users=[_VLESS | extra])))
        for extra in (dict(alterId=False), dict(alterId=0.0), dict(alterId=1), dict(security='none')):
            invalid.append(outbound('vmess', dict(_SERVER, users=[_VMESS | extra])))
        prefix = outbound('trojan', dict(_TROJAN, port=8443))
        for index, value in enumerate(invalid):
            with self.subTest(index=index), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(document([prefix, value]))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OwnerReview(unittest.TestCase):
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach
    request = desktop.Results.request
    begin = desktop.Results.begin

    def setUp(self):
        nodes.Commands.setUp(self)
        self.conf.write_bytes(document(_ROWS))
        desktop.Results.launch(self)

    def test_review_and_confirm_in_cli_and_desktop(self):
        plan = self.cli()
        review = self.request('preview', **self.spec)
        self.assertEqual(review['rows'], plan['rows'])
        self.assertEqual(plan['rows'], [dict(row=i, protocol=r['protocol']) for i, r in enumerate(_ROWS, 1)])
        self.assertEqual(self.cli('--confirm', plan['confirm'], expected=2)['code'], 'confirmation_required')
        self.assertFalse(self.request('apply', confirmation=review['confirmation'], confirm=False)['ok'])
        self.verified.assert_not_called()
        self.probe.assert_not_called()
        result = self.cli('--confirm', plan['confirm'], '--confirm-owner')
        self.assertEqual([r['http_status'] for r in result['rows']], [204] * 3)
        approved = self.request('preview', **self.spec)
        self.assertEqual(self.begin(approved)['state'], 'checking')
        if worker := self.panel.job:
            worker.join(4)
            self.assertFalse(worker.is_alive())
        actual = self.request('results')['results']
        self.assertEqual([r['http_status'] for r in actual['rows']], [204] * 3)
        self.assertNotIn(_TAG, str((plan, review, result, approved, actual)))
        self.assertEqual(self.probe.call_count, 6)
        for call, node in zip(self.start.call_args_list, vpn_nodes.parse(nodes._LIST) * 2, strict=True):
            profile = json.loads(call.args[2].to_bytes())
            self.assertEqual(profile['proxies'], [node.outbound()])
            self.assertEqual(profile['rules'][-1], 'MATCH,REJECT')

    def test_private_subscription_requires_separate_approvals_and_exact_pin(self):
        raw = self.conf.read_bytes()
        self.conf.write_text('https://profiles.invalid/private')
        self.args.extend(['--subscription-host', 'profiles.invalid', '--resumable',
                          '--fetch-sha256', hashlib.sha256(raw).hexdigest()])
        flags = ['--confirm-owner', '--confirm-credentials', '--confirm']
        with (patch.object(corporate_pac_fetch, 'download', return_value=raw) as download,
              patch.object(local_network, 'route_addresses', return_value=()) as routes):
            self.assertEqual(self.cli(expected=2)['code'], 'network_unavailable')
            download.assert_not_called()
            routes.return_value = ('192.0.2.44',)
            first = self.cli()
            self.assertEqual(first['state'], 'subscription_preview')
            download.assert_not_called()
            plan = self.cli(*flags, first['confirm'])
            self.assertEqual([r['protocol'] for r in plan['rows']], ['vless', 'vmess', 'trojan'])
            self.assertNotIn(_TAG, str(plan))
            self.start.assert_not_called()
            download.return_value += b'\n'
            self.assertEqual(self.cli(*flags, plan['confirm'], expected=2)['code'], 'subscription_changed')
            self.start.assert_not_called()
            self.probe.assert_not_called()

    def test_changed_invalid_and_nonprivate_inputs_never_start_core(self):
        plan = self.cli()
        self.conf.write_bytes(document(_ROWS) + b'\n')
        self.assertEqual(self.cli('--confirm', plan['confirm'], '--confirm-owner', expected=2)['code'], 'review_changed')
        self.conf.chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'private_conf_required')
        self.conf.chmod(0o600)
        self.conf.write_bytes(document(_ROWS).replace(b'"allowInsecure": false', b'"allowInsecure": true'))
        for error in (self.cli(expected=2), self.request('preview', **self.spec)):
            self.assertEqual(error['code'], 'invalid_node_list')
            self.assertNotIn(_TAG, str(error))
        self.verified.assert_not_called()
        self.probe.assert_not_called()
