"""Private Clash/Mihomo JSON via node-port, pinned HTTPS and Desktop."""
import hashlib
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import nodes as vpn_nodes
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.clients import test_nodes201 as nodes, test_node217 as ss, test_quicnodes217 as quic
from tests.vpn import test_personalclient215 as native
from tests.network.corporate import test_subscriptionhost214 as feed


_LABEL = 'private label 221'
_TLS = dict(server=nodes._SERVER, port=443, uuid=nodes._KEY, tls=True, servername='exit.invalid')
_VLESS = dict(_TLS, type='vless', name=_LABEL)
_VMESS = dict(_TLS, type='vmess', port=18443, cipher='auto', alterId=0)
_TROJAN = dict(type='trojan', server=nodes._SERVER, port=443, password=nodes._USER, sni='exit.invalid')
_HY = dict(type='hysteria2', server=nodes._SERVER, port=18443, password='test-secret:for@owner',
           sni='gateway.invalid', alpn=['h3'])
_TUIC = dict(_HY, type='tuic', uuid=quic.USER)
_SS = dict(type='ss', server=nodes._SERVER, port=18443, cipher='aes-256-gcm', password=ss._PASSWORD)
_ROWS = [_VLESS, _VMESS, _TROJAN, _HY, _TUIC, _SS]
_PRIVATE = (_LABEL, nodes._KEY, nodes._SERVER, nodes._USER, 'exit.invalid', 'gateway.invalid',
            quic.USER, _HY['password'], ss._PASSWORD)


def document(rows):
    return json.dumps(dict(proxies=rows)).encode()


class ClashJSON(unittest.TestCase):
    def test_same_nodes_as_links_and_safe_outbound_roundtrip(self):
        rows = _ROWS.copy()
        links = [nodes._LIST.decode(), quic.HY, quic.TUIC, ss.sip002()]
        for bits in (128, 256):
            link, key = ss.ss2022(bits)
            links.append(link)
            rows.append(dict(_SS, cipher=f'2022-blake3-aes-{bits}-gcm', password=key))
        expected = vpn_nodes.parse('\n'.join(links).encode())
        parsed = vpn_nodes.parse(b'\xef\xbb\xbf\n' + document(rows) + b'\n')
        self.assertEqual(parsed, expected)
        full = [dict(node.outbound(), name=f'Личный узел {i}') for i, node in enumerate(parsed)]
        self.assertEqual(vpn_nodes.parse(document(full)), expected)
        for node in parsed:
            self.assertEqual(node.outbound()['name'], 'Personal')
            for secret in _PRIVATE:
                self.assertNotIn(secret, repr(node))

    def test_whole_document_and_duplicate_checks(self):
        raw = document([_VLESS])
        invalid = [
            b'{}', b'[]', b'proxies: []', raw + raw, b'\x00' + raw, raw + b' ' * 16384,
            document([]), document({}), document([_VLESS, None]), document([_VLESS, nodes._TROJAN]),
            document([dict(_TROJAN, port=p) for p in range(1, 10)]),
            document([_VLESS, dict(_VLESS, name='other', uuid=nodes._KEY.upper())]),
            document([_VLESS, dict(_VMESS, name=_LABEL)]),
            raw.replace(b'"proxies":', b'"proxies": [], "proxies":'),
            raw.replace(b'"tls": true', br'"tls": false, "t\u006cs": true'),
            raw.replace(b'443', b'NaN'),
        ]
        for key in ('rules', 'proxy-groups', 'proxy-providers', 'dns', 'tun', 'external-controller', 'allow-lan'):
            invalid.append(json.dumps({'proxies': [_VLESS], key: {}}).encode())
        for i, value in enumerate(invalid):
            with self.subTest(i=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(value)

    def test_reject_unsafe_ambiguous_or_ignored_options(self):
        cases = [
            (_VLESS, dict(type='http', server='127.0.0.1')),
            (_VLESS, dict(tls=False)), (_VLESS, dict(tls=1)), (_VLESS, dict(network='ws')),
            (_VLESS, {'reality-opts': {}}), (_VLESS, dict(flow='')), (_VLESS, dict(uuid=None)),
            (_VMESS, dict(alterId=False)), (_VMESS, dict(alterId=1)), (_VMESS, dict(cipher='none')),
            (_TROJAN, dict(password='short')), (_TROJAN, dict(sni='localhost')), (_TROJAN, dict(tls=False)),
            (_HY, dict(alpn=['h3', 'h2'])), (_HY, dict(ports='1000-2000')), (_HY, dict(insecure=False)),
            (_TUIC, dict(uuid='00000000-0000-0000-0000-000000000000')), (_TUIC, dict(token='x')),
            (_SS, dict(cipher='none')), (_SS, dict(cipher='2022-blake3-aes-128-gcm')),
            (_SS, dict(plugin='obfs')), (_SS, dict(password=nodes._USER + '\n')),
        ]
        for row in _ROWS:
            for key in row.keys() - {'name', 'alpn'}:
                cases.append(({k: v for k, v in row.items() if k != key}, {}))
            for values in (dict(port=True), dict(port=443.0), dict(port=65536), dict(port='443'),
                           dict(server='10.1.0.1'), dict(server='node.invalid'), dict(udp=0), dict(udp=True),
                           {'dialer-proxy': 'DIRECT'}, {'skip-cert-verify': True}, {'skip-cert-verify': 0},
                           dict(name=''), dict(name='a\nb'), dict(name=None), dict(unknown=None)):
                cases.append((row, values))
        for i, (row, values) in enumerate(cases):
            with self.subTest(i=i), self.assertRaisesRegex(VpnError, '^invalid_node_list$'):
                vpn_nodes.parse(document([dict(_TROJAN, port=8443), row | values]))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OwnerReview(unittest.TestCase):
    setUp = nodes.Commands.setUp
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach

    def test_cli_approval_policy_redaction_and_changed_source(self):
        self.conf.write_bytes(document(_ROWS))
        plan = self.cli()
        self.assertEqual(plan['rows'], [dict(row=i, protocol=r['type']) for i, r in enumerate(_ROWS, 1)])
        token = ['--confirm', plan['confirm']]
        self.assertEqual(self.cli(*token, expected=2)['code'], 'confirmation_required')
        self.conf.write_bytes(document(_ROWS) + b'\n')
        self.assertEqual(self.cli(*token, '--confirm-owner', expected=2)['code'], 'review_changed')
        (self.home/'denylist.txt').write_text('gateway.invalid\n')
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        self.conf.write_bytes(document([_VLESS, dict(_TROJAN, **{'skip-cert-verify': True})]))
        error = self.cli(expected=2)
        self.assertEqual(error['code'], 'invalid_node_list')
        self.start.assert_not_called()
        for secret in _PRIVATE:
            self.assertNotIn(secret, str((plan, error)))

    def test_snapshot_requires_exact_pin_and_validates_before_writing(self):
        out = self.home / 'snapshot'
        self.conf.write_text('https://owner.invalid/private-list\n')
        with patch.object(corporate_pac_fetch, 'download') as get:
            for raw, code in ((document([dict(_VLESS, tls=False)]), 'invalid_node_list'),
                              (document(_ROWS), 'subscription_changed')):
                flags = ['--output', str(out), '--fetch-sha256', hashlib.sha256(raw).hexdigest()]
                get.return_value = raw if code == 'invalid_node_list' else raw + b'\n'
                args = flags + ['--confirm', self.cli(*flags)['confirm'], '--confirm-owner', '--confirm-credentials']
                self.assertEqual(self.cli(*args, expected=2)['code'], code)
                self.assertFalse(out.exists())
            get.return_value = raw
            self.assertEqual(self.cli(*args)['count'], len(_ROWS))
            saved = out / 'nodes.conf'
            self.assertEqual(saved.read_bytes(), raw)
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
            self.start.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_review_and_check(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        self.conf.write_bytes(document(_ROWS))
        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        self.page.goto(self.page.url.split('#')[0] + '#gateway')
        self.page.reload()
        panel = self.page.locator('#node-port')
        panel.get_by_label('Full path to your private').fill(str(self.conf))
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        panel.get_by_role('button', name='Review nodes').click()
        rows = panel.locator('tbody tr')
        expect(rows).to_have_count(len(_ROWS))
        expect(rows.nth(2)).to_contain_text('trojan · TLS')
        expect(rows.last).to_contain_text('Shadowsocks · AEAD')
        run = panel.get_by_role('button', name='Check all nodes', exact=True)
        expect(run).to_be_disabled()
        self.start.assert_not_called()
        preview = panel.inner_text()
        panel.get_by_label('I manage these').check()
        run.click()
        expect(rows.last).to_contain_text('HTTP 204')
        self.assertEqual(self.probe.call_count, len(_ROWS))
        for secret in _PRIVATE:
            self.assertNotIn(secret, preview + panel.inner_text())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class PrivateSubscription(unittest.TestCase):
    setUp = feed.PrivateSubscription.setUp
    cli = feed.PrivateSubscription.cli
    apply = feed.PrivateSubscription.apply
    publisher = feed.PrivateSubscription.publisher

    def test_two_approvals_over_loopback_https(self):
        raw = document(_ROWS)
        self.options[-1] = hashlib.sha256(raw).hexdigest()
        server = self.publisher()
        server.answers = [(200, raw)] * 2
        first = self.cli()
        self.assertEqual(server.requests, [])
        plan = self.apply(first)
        self.assertEqual([r['protocol'] for r in plan['rows']], [r['type'] for r in _ROWS])
        self.start.assert_not_called()
        report = self.apply(plan)
        self.assertEqual(len(server.requests), 2)
        self.assertEqual([r['http_status'] for r in report['rows']], [204] * len(_ROWS))
        for secret in _PRIVATE:
            self.assertNotIn(secret, str((plan, report)))


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class NativeJSON(unittest.TestCase):
    setUp = native.NativeClients.setUp
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch

    def test_cli_tls_checks_on_loopback(self):
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        ports = [item['listen_port'] for item in self.peer['inbounds']]
        rows = []
        for row, port in zip(_ROWS[:3], ports, strict=True):
            key = 'sni' if row['type'] == 'trojan' else 'servername'
            rows.append(row | {'server': native._HOST, 'port': port, key: 'proxy.test'})
        self.conf.write_bytes(document(rows))
        with self.launch(peer, ports):
            plan = self.cli([])
            self.assertEqual(self.origin.requests, [])
            result = self.cli(['--confirm-owner', '--confirm', plan['confirm']])
            self.assertEqual([r['http_status'] for r in result['rows']], [204] * len(rows))
            self.assertEqual(len(self.origin.requests), len(rows))
