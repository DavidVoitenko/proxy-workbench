"""Offline selector and connection claims for synthetic, approved device exports."""
import base64
import json
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


URIS = ('socks5h://synthetic.invalid:1080', 'https://secure.invalid:8443',
        'socks5://synthetic.invalid:1080', 'http://192.0.2.1:8080')


class DeviceSupportTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]

    def test_marker_and_hostname_positions_do_not_assert_runtime_support(self):
        report = vpn_devices.compatibility(self.pool, include_credentials=False)
        details = report['transport']
        self.assertEqual(details['proxy_hostnames'], [0, 1, 2])
        self.assertEqual(details['socks5h'], [0])
        self.assertEqual(details['socks5h_marker'], {'links': 'retained', 'base64': 'retained',
                                                   'clash': 'not_encoded', 'sing-box': 'not_encoded'})
        for key in ('http_connect', 'proxy_dns', 'tls_handshake'):
            self.assertEqual(details[key], 'unknown')
        self.assertEqual(report['dns'], 'unknown')
        self.assertFalse(report['device_tested'])
        for marker in ('invalid', '192.0.', '1080', '8443', *[item.id for item in self.pool]):
            self.assertNotIn(marker, json.dumps(report))
        for kind in ('links', 'base64'):
            data = vpn_devices.RENDERERS[kind](self.pool).to_bytes()
            if kind == 'base64':
                data = base64.b64decode(data)
            self.assertCountEqual(data.decode().splitlines(), URIS)
            self.assertEqual(report['formats'][kind]['identical'], 0)
        for kind in ('clash', 'sing-box'):
            self.assertEqual(report['formats'][kind]['identical'], 1)
        core = json.loads(vpn_core.render_provider(self.pool).to_bytes())
        members = {row['name']: row for row in core['proxies']}
        for index in (0, 2):
            self.assertEqual(members['exit-' + self.pool[index].id]['type'], 'socks5')
        tls = members['exit-' + self.pool[1].id]
        self.assertEqual(tls['server'], 'secure.invalid')
        self.assertIs(tls['tls'], True)
        self.assertIs(tls['skip-cert-verify'], False)

    def test_refused_target_and_missing_marker_have_distinct_reports(self):
        old = vpn_devices.compatibility(self.pool[::-1], version='1.10.2', include_credentials=False)
        self.assertEqual(old['transport']['socks5h'], [3])
        self.assertEqual(old['transport']['socks5h_marker']['sing-box'], 'refused')
        plain = vpn_devices.compatibility(self.pool[1:], include_credentials=False)
        self.assertEqual(set(plain['transport']['socks5h_marker'].values()), {'not_requested'})
        imported = parse_exit(URIS[0], source=Source.IMPORT)
        with self.assertRaisesRegex(VpnError, 'unapproved_exit'):
            vpn_devices.compatibility([imported], include_credentials=False)

    def test_https_preview_rejects_changed_tls_verification_fields(self):
        for kind in ('clash', 'sing-box'):
            original = vpn_devices.RENDERERS[kind]

            def change_tls(exits, **options):
                data = json.loads(original(exits, **options).to_bytes())
                if kind == 'clash':
                    data['proxies'][0]['sni'] = 'another.invalid'
                else:
                    data['outbounds'][1]['tls']['insecure'] = 0  # JSON number, not a boolean
                return vpn_core._encode(data)

            with self.subTest(kind=kind), patch.dict(vpn_devices.RENDERERS, {kind: change_tls}):
                report = vpn_devices.compatibility([self.pool[1]], include_credentials=False)
                self.assertEqual(report['formats'][kind]['refusal'], 'render_mismatch')

    def test_selector_must_bind_each_id_to_its_original_endpoint(self):
        for kind in ('clash', 'sing-box'):
            original = vpn_devices.RENDERERS[kind]

            def swap_group(exits, **options):
                data = json.loads(original(exits, **options).to_bytes())
                if len(exits) > 1:
                    if kind == 'clash':
                        a, b = data['proxies']
                        key = 'name'
                        selection = data['proxy-groups'][0]['proxies']
                    else:
                        selector, a, b = data['outbounds']
                        key = 'tag'
                        selection = selector['outbounds']
                    a[key], b[key] = b[key], a[key]
                    selection.reverse()
                return vpn_core._encode(data)

            with self.subTest(kind=kind), patch.dict(vpn_devices.RENDERERS, {kind: swap_group}):
                report = vpn_devices.compatibility(self.pool[:2], include_credentials=False)
                row = report['formats'][kind]
                self.assertEqual((row['export'], row['refusal']), ('refused', 'render_mismatch'))
