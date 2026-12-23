"""Private, offline device exports. Only synthetic session credentials are used."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.core import PrivateConfig
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


URIS = (
    'http://192.0.2.1:8080',
    'https://PRIVATE-login:PRIVATE-password%40%3A%23%2F%25@private-host.invalid:8443',
    'socks5://other.invalid:1080',
    'socks5h://PRIVATE-2:snow-%E2%9C%93@[2001:db8::1]:1081',
)
PRIVATE = ('PRIVATE', 'private-host', 'other.invalid', '192.0.2.1', '2001:db8', '8443', 'snow-')
CONSENT = dict(include_credentials=True, confirm=True)
RENDERERS = (vpn_devices.render_sing_box, vpn_devices.render_links)


class DeviceExportTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]

    def assert_private(self, text):
        for value in PRIVATE:
            self.assertNotIn(value, text)

    def test_device_fragment_has_only_the_manual_group_and_private_routes(self):
        payload = vpn_devices.render_sing_box(self.pool, **CONSENT)
        data = json.loads(payload.to_bytes())
        self.assertEqual(set(data), {'outbounds', 'route'})
        self.assertEqual(data['route'], {'final': 'Personal', 'rules': [{'network': 'udp', 'action': 'reject'}]})
        selector, *members = data['outbounds']
        tags = sorted('exit-' + item.id for item in self.pool)
        self.assertEqual(selector, dict(type='selector', tag='Personal', outbounds=tags, default=tags[0]))
        self.assertEqual([row['tag'] for row in members], tags)
        by_tag = {row['tag']: row for row in members}
        http, https, socks, remote = [by_tag['exit-' + item.id] for item in self.pool]
        self.assertEqual(http, dict(type='http', server='192.0.2.1', server_port=8080, tag=http['tag']))
        self.assertEqual(https['type'], 'http')
        self.assertEqual(https['tls'], dict(enabled=True, server_name='private-host.invalid', insecure=False))
        self.assertEqual((https['username'], https['password']), ('PRIVATE-login', 'PRIVATE-password@:#/%'))
        for outbound in (socks, remote):
            self.assertEqual((outbound['type'], outbound['version']), ('socks', '5'))
            self.assertNotIn('tls', outbound)
        self.assertEqual(remote['server'], '2001:db8::1')
        self.assertEqual(remote['password'], 'snow-✓')

    def test_deterministic_private_bytes_and_links_preserve_schemes(self):
        for render in RENDERERS:
            payload = render(self.pool, **CONSENT)
            self.assertIs(type(payload), PrivateConfig)
            self.assert_private(repr(payload))
            self.assertEqual(payload.to_bytes(), render(tuple(reversed(self.pool)), **CONSENT).to_bytes())
            self.assertTrue(payload.to_bytes().endswith(b'\n'))
        text = vpn_devices.render_links(self.pool, **CONSENT).to_bytes().decode()
        self.assertCountEqual(text.splitlines(), URIS)
        imported = [parse_exit(line, source=Source.IMPORT) for line in text.splitlines()]
        self.assertEqual([row.entry for row in imported], [row.entry for row in sorted(self.pool, key=lambda x: x.id)])
        with self.assertRaisesRegex(VpnError, '^unapproved_exit$'):
            vpn_devices.render_links(imported, **CONSENT)

    def test_credentials_are_opt_in_and_both_flags_must_be_boolean(self):
        for render in RENDERERS:
            for options in ({}, {'confirm': True}, {'include_credentials': False}):
                payload = render(self.pool, **options).to_bytes()
                for marker in (b'PRIVATE', b'snow-', b'username', b'password', b'@'):
                    self.assertNotIn(marker, payload)
            for options in (dict(include_credentials=True), dict(include_credentials=1, confirm=True),
                            dict(include_credentials=True, confirm=1), dict(confirm='PRIVATE-login')):
                with self.assertRaisesRegex(VpnError, '^confirmation_required$') as error:
                    render(self.pool, **options)
                self.assert_private(repr(error.exception))

    def test_reject_entire_empty_unapproved_raw_oversized_or_duplicate_pool(self):
        approved = self.pool[1]
        other = parse_exit(URIS[1].replace('password', 'rotated'), source=Source.OWNER_APPROVED)
        imported = parse_exit(URIS[0], source=Source.IMPORT)
        for pool, code in (([], 'invalid_pool'), (None, 'invalid_pool'),
                           ([approved] * (personal.MAX_ROWS + 1), 'invalid_pool'),
                           ([approved, imported], 'unapproved_exit'), ([URIS[1]], 'unapproved_exit'),
                           ([{'trust': 'own', 'uri': URIS[1]}], 'unapproved_exit'),
                           ([approved, other], 'duplicate_exit')):
            for operation in (*RENDERERS, vpn_devices.compatibility):
                with self.assertRaises(VpnError) as error:
                    operation(pool)
                self.assertEqual(error.exception.code, code)
                self.assert_private(repr(error.exception))

    def test_structure_is_separate_from_client_and_capability_evidence(self):
        self.pool[-1] = self.pool[-1].confirmed(udp=True, ipv6=True)
        for version in (None, '1.11.0', 'v1.12'):
            report = vpn_devices.compatibility(self.pool, version=version)
            self.assert_private(json.dumps(report))
            self.assertEqual(report, dict(operation='device_compatibility', count=4,
                                         schemes=['http', 'https', 'socks5', 'socks5h'],
                                         credentials_required=True, sing_box_structure='ok',
                                         client_import='unknown', udp='unknown', ipv6='unknown', dns='unknown'))
            vpn_devices.render_sing_box(self.pool, version=version)
        for version in ('1.10.2', '1.99', 'PRIVATE-version', URIS[1], 1, [], '9' * 5000):
            report = vpn_devices.compatibility(self.pool, version=version)
            self.assert_private(json.dumps(report))
            self.assertEqual(report['sing_box_structure'], 'incompatible_target')
            with self.assertRaisesRegex(VpnError, '^incompatible_target$') as error:
                vpn_devices.render_sing_box(self.pool, version=version)
            self.assert_private(repr(error.exception))

    def test_uri_export_agrees_with_existing_personal_session_export(self):
        with tempfile.TemporaryDirectory() as home, closing(personal.PersonalDesk(
                Path(home), system_vault_factory=lambda: None)) as desk:
            ticket = desk.handle('preview', {'text': '\n'.join(URIS)})['ticket']
            items = desk.handle('import', dict(ticket=ticket, storage='session'))['items']
            ids = [row['id'] for row in items]
            for options in ({}, CONSENT):
                existing = desk.handle('export', dict(format='txt', ids=ids, **options))['content']
                links = vpn_devices.render_links(self.pool, **options).to_bytes().decode()
                self.assertCountEqual(existing.splitlines(), links.splitlines())
