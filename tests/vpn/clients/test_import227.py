"""Private Clash YAML through the real node-port CLI, with offline network and core doubles."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import node_port, nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_node217 as ss, test_node221 as clash, test_nodes201 as nodes
from tests.vpn.clients import test_resumeprofile213 as resumed
from tests.network.corporate import test_subscriptionhost214 as feed


_BLOCK = f"""# private collection
proxies:
  - name: 'Office #1, O''Brien'
    type: vless
    server: {nodes._SERVER}
    port: 443 # TLS
    uuid: {nodes._KEY}
    tls: true
    servername: exit.invalid
    skip-cert-verify: false
    udp: false
"""
_INLINE = (f'  - {{name: "Private, #2", type: trojan, server: {nodes._SERVER}, port: 443, '
           f'password: {nodes._USER}, sni: exit.invalid}}\n')
_BODY = (_BLOCK + _INLINE).encode()


class ClashYAML(unittest.TestCase):
    def test_block_flow_and_quoted_strings_preserve_json_equivalence(self):
        expected = vpn_nodes.parse(clash.document([clash._VLESS, clash._TROJAN]))
        self.assertEqual(vpn_nodes.parse(_BODY), expected)
        rows = clash._ROWS.copy()
        for bits in (128, 256):
            _, key = ss.ss2022(bits)
            rows.append(dict(clash._SS, cipher=f'2022-blake3-aes-{bits}-gcm', password=key))
        expected = vpn_nodes.parse(clash.document(rows))
        text = '\ufeffproxies:\n'
        for i, node in enumerate(expected):
            row = dict(node.outbound(), name=f'Мой узел {i}')
            fields = [f'{k}: {json.dumps(v, ensure_ascii=False)}' for k, v in row.items()]
            text += '- ' + ('{' + ', '.join(fields) + '}' if i % 2 else '\n  '.join(fields)) + '\n'
        for alpn in ('[h3]', "['h3']", '\n    - h3'):
            raw = text.replace('alpn: ["h3"]\n', 'alpn: ' + alpn + '\n').replace('\n', '\r\n')
            self.assertEqual(vpn_nodes.parse(raw.encode()), expected)
        special = "private,#:'{}secret"
        raw = 'proxies:\n' + _INLINE.replace(nodes._USER, "'private,#:''{}secret'")
        self.assertEqual(vpn_nodes.parse(raw.encode())[0].credential, special)

    def test_document_is_atomic_and_rejects_unsupported_yaml(self):
        invalid = [
            _BLOCK + _INLINE + _INLINE.replace('Private, #2', 'another'),
            _BLOCK + _INLINE.replace('Private, #2', "Office #1, O'Brien"),
            _BLOCK + 'proxies:\n' + _INLINE, _BLOCK + '    "p\\u006frt": 443',
            _BLOCK + _INLINE.replace('port: 443', '"port": 443, port: 443'),
            _BLOCK + _INLINE.replace('443', '0443'), _BLOCK + _INLINE.rstrip() + ' trailing',
            _BLOCK + _INLINE.replace(nodes._USER, "'secret' garbage"),
            _BLOCK + _INLINE.replace(nodes._USER, '012345678901234'),
            _BLOCK + _INLINE.replace(nodes._USER, '1.2e+123456789'),
            _BLOCK + _INLINE.replace(nodes._USER, '&p ' + nodes._USER),
            _BLOCK + _INLINE.replace(nodes._USER, '!!str ' + nodes._USER),
            _BLOCK + _INLINE.replace(nodes._USER, '*p'), _BLOCK + '    <<: *options',
            _BLOCK.replace('- name:', '- &row name:'), _BLOCK + '  - *row',
            _BLOCK + '  - !include https://other.invalid/path', _BLOCK + '    network: ws',
            _BLOCK + '    plugin: module', _BLOCK + '    dialer-proxy: DIRECT',
            _BLOCK + '    script: |\n      do_not_run()', _BLOCK + '---\n' + _BLOCK,
            _BLOCK.replace('    port:', '\tport:'), _BLOCK.replace('    port:', '   port:'),
            _BLOCK.replace('tls: true', 'tls: false'), _BLOCK.replace('udp: false', 'udp: true'),
            _BLOCK.replace('verify: false', 'verify: true'), _BLOCK.replace(nodes._SERVER, '127.0.0.1'),
            _BLOCK + '  - ' + '[' * 8000, _BLOCK + '#' * 16384,
            'proxies:\n' + ''.join(_INLINE.replace('443', str(i)).replace('#2', str(i)) for i in range(1, 10)),
        ]
        for key in ('rules', 'proxy-providers', 'proxy-groups', 'allow-lan', 'external-controller', 'dns'):
            invalid.append(_BLOCK + key + ': https://private.invalid/hidden')
        for value in ('true', '"443"', '0443', '4.43e2', '443.0', '4_43', '0x1bb', '7:23', '65536'):
            invalid.append(_BLOCK.replace('port: 443', 'port: ' + value))
        for value in ('on', 'null', 'Yes', '2026-01-01', '!!python/object:foo', '>', '*group'):
            invalid.append(_BLOCK.replace("'Office #1, O''Brien'", value))
        for i, raw in enumerate(invalid):
            with self.subTest(case=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(raw.encode())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OwnerCLI(unittest.TestCase):
    setUp = resumed.Resume.setUp
    cli = nodes.Commands.cli

    def test_local_review_select_one_and_check(self):
        self.conf.write_bytes(_BODY)
        self.assertEqual(self.cli()['rows'], [dict(row=1, protocol='vless'), dict(row=2, protocol='trojan')])
        args = ['--serve', '2', '--seconds', '1']
        plan = self.cli(*args)
        self.assertEqual(plan['rows'], [dict(row=2, protocol='trojan')])
        flags = ['--confirm', plan['confirm']]
        self.assertEqual(self.cli(*args, *flags, expected=2)['code'], 'confirmation_required')
        self.assertEqual(self.cli('--serve', '1', '--seconds', '1', *flags, '--confirm-owner',
                                  expected=2)['code'], 'review_changed')
        self.start.assert_not_called()
        with patch.object(node_port.wireguard_port, '_password', return_value='private-temporary-local-password'), \
                redirect_stdout(io.StringIO()) as stream:
            code = __main__.main(self.args + args + flags + ['--confirm-owner'])
        self.assertEqual(code, 0)
        listening, closed = map(json.loads, stream.getvalue().splitlines())
        self.assertEqual((listening['state'], closed['state']), ('listening', 'closed'))
        self.assertEqual(listening['rows'][0]['http_status'], 204)
        self.assertEqual(self.probe.call_count, 1)
        self.assertEqual(self.probe.call_args.args[0], 'owner.invalid')
        config = json.loads(self.start.call_args.args[2].to_bytes())
        self.assertEqual(config['proxies'], [vpn_nodes.parse(_BODY)[1].outbound()])
        for secret in (*clash._PRIVATE, 'Office #1', 'Private, #2', 'private-temporary-local-password'):
            self.assertNotIn(secret, str(plan) + stream.getvalue())

    def test_local_policy_changed_source_and_invalid_rows(self):
        self.conf.write_bytes(_BODY)
        token = self.cli()['confirm']
        self.conf.write_bytes(_BODY + b'# changed')
        self.assertEqual(self.cli('--confirm-owner', '--confirm', token, expected=2)['code'], 'review_changed')
        (self.home / 'denylist.txt').write_text('exit.invalid\n')
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        self.conf.write_bytes(_BODY + b'proxy-providers: https://private.invalid/hidden')
        self.assertEqual(self.cli(expected=2), dict(ok=False, code='invalid_node_list'))
        self.start.assert_not_called()

    def test_pinned_subscription_needs_both_approvals_and_unchanged_bytes(self):
        self.conf.write_text('https://' + feed._HOST + feed._PATH)
        self.args += ['--subscription-host', feed._HOST, '--resumable',
                      '--fetch-sha256', hashlib.sha256(_BODY).hexdigest()]
        with patch.object(corporate_pac_fetch, 'download', return_value=_BODY) as download:
            first = self.cli()
            self.assertEqual(first['state'], 'subscription_preview')
            self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                             'confirmation_required')
            download.assert_not_called()
            args = ['--confirm-owner', '--confirm-credentials', '--confirm']
            plan = self.cli(*args, first['confirm'])
            self.assertEqual([r['protocol'] for r in plan['rows']], ['vless', 'trojan'])
            download.return_value += b'\n'
            self.assertEqual(self.cli(*args, plan['confirm'], expected=2)['code'], 'subscription_changed')
            self.start.assert_not_called()
            download.return_value = _BODY
            plan = self.cli(*args, self.cli()['confirm'])
            report = self.cli(*args, plan['confirm'])
            self.assertEqual([r['http_status'] for r in report['rows']], [204, 204])
            self.assertEqual(self.cli(*args, plan['confirm'], expected=2)['code'], 'confirmation_used')
            self.assertEqual(download.call_count, 4)
            for secret in (*clash._PRIVATE, feed._PATH, 'Office #1', 'Private, #2'):
                self.assertNotIn(secret, str((first, plan, report)))

    def test_pinned_malformed_snapshot_never_saved(self):
        self.conf.write_text('https://owner.invalid/source')
        out = self.home / 'snapshot'
        raw = _BODY + b'rules: [MATCH,DIRECT]'
        with patch.object(corporate_pac_fetch, 'download', return_value=raw):
            args = ['--fetch-sha256', hashlib.sha256(raw).hexdigest(), '--output', str(out)]
            report = self.cli(*args, '--confirm-owner', '--confirm-credentials', '--confirm',
                              self.cli(*args)['confirm'], expected=2)
            self.assertEqual(report, dict(ok=False, code='invalid_node_list'))
            self.assertFalse(out.exists())
            self.start.assert_not_called()
