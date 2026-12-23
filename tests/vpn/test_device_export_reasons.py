"""Per-format transfer reasons before a device export. Synthetic, offline data only."""
import base64
import json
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
PRIVATE = ('PRIVATE', 'private-host', 'other.invalid', '192.0.2.1', '2001:db8', '8443', 'snow-',
           'exit-', '://', '@')
KINDS = ('links', 'sing-box', 'clash', 'base64')
CONSENT = dict(include_credentials=True, confirm=True)
UNKNOWN = dict(device_tested=False, client_import='unknown', dns='unknown', udp='unknown', ipv6='unknown')


def own(uri):
    return parse_exit(uri, source=Source.OWNER_APPROVED)


class TransferReasonTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.pool = [own(uri) for uri in URIS]

    def assert_private(self, value):
        text = value if type(value) is str else json.dumps(value)
        for marker in PRIVATE:
            self.assertNotIn(marker, text)
        for item in self.pool:
            self.assertNotIn(item.id, text)
            self.assertNotIn(item.id[:12], text)

    def test_omitted_credentials_are_counted_per_format_without_private_values(self):
        report = vpn_devices.compatibility(self.pool, include_credentials=False)
        self.assert_private(report)
        self.assertEqual({key: report[key] for key in UNKNOWN}, UNKNOWN)
        self.assertEqual((report['operation'], report['count'], report['credentials']),
                         ('device_transfer', 4, 'omitted'))
        self.assertEqual(report['schemes'], ['http', 'https', 'socks5', 'socks5h'])
        self.assertIs(report['credentials_required'], True)
        self.assertEqual(tuple(report['formats']), KINDS)
        for kind in KINDS:
            self.assertEqual(report['formats'][kind], dict(
                export='ready', refusal=None, included=4, skipped=0, credentials_omitted=2, identical=0,
                reasons={}, positions={'credentials_omitted': [1, 3], 'ready': [0, 2]}), kind)

    def test_confirmed_credentials_round_trip_through_every_real_renderer(self):
        report = vpn_devices.compatibility(self.pool, **CONSENT)
        self.assert_private(report)
        self.assertEqual(report['credentials'], 'included')
        for kind in KINDS:
            row = report['formats'][kind]
            self.assertEqual((row['export'], row['included'], row['skipped'], row['credentials_omitted']),
                             ('ready', 4, 0, 0), kind)
            self.assertEqual(row['positions'], {'ready': [0, 1, 2, 3]})
        # Positions follow the caller's selection, not the sorted export order.
        reverse = vpn_devices.compatibility(list(reversed(self.pool)), include_credentials=False)
        self.assertEqual(reverse['formats']['links']['positions'],
                         {'credentials_omitted': [0, 2], 'ready': [1, 3]})

    def test_credential_decision_uses_the_same_two_boolean_consent(self):
        for options in (dict(include_credentials=True), dict(include_credentials=True, confirm=1),
                        dict(include_credentials=1, confirm=True), dict(include_credentials='PRIVATE-login')):
            with self.assertRaisesRegex(VpnError, '^confirmation_required$') as error:
                vpn_devices.compatibility(self.pool, **options)
            self.assert_private(repr(error.exception))

    def test_incompatible_sing_box_target_skips_only_that_format(self):
        for version in ('1.10.2', 'PRIVATE-version', URIS[1], 7):
            report = vpn_devices.compatibility(self.pool, version=version, **CONSENT)
            self.assert_private(report)
            self.assertEqual(report['formats']['sing-box'], dict(
                export='refused', refusal='incompatible_target', included=0, skipped=4, credentials_omitted=0,
                identical=0, reasons={'incompatible_target': 4}, positions={'incompatible_target': [0, 1, 2, 3]}))
            for kind in ('links', 'clash', 'base64'):
                self.assertEqual(report['formats'][kind]['export'], 'ready')
            with self.assertRaisesRegex(VpnError, '^incompatible_target$'):
                vpn_devices.render_sing_box(self.pool, version=version, **CONSENT)
        self.assertEqual(vpn_devices.compatibility(self.pool, version='1.11.0', **CONSENT)
                         ['formats']['sing-box']['export'], 'ready')

    def test_logins_on_one_endpoint_become_identical_without_credentials(self):
        pool = [own('http://PRIVATE-a:PRIVATE-1@private-host.invalid:8443'),
                own('http://PRIVATE-b:PRIVATE-2@private-host.invalid:8443')]
        omitted = vpn_devices.compatibility(pool, include_credentials=False)
        included = vpn_devices.compatibility(pool, **CONSENT)
        self.assert_private(omitted)
        self.assert_private(included)
        for kind in KINDS:
            self.assertEqual(omitted['formats'][kind]['identical'], 1)
            self.assertEqual(included['formats'][kind]['identical'], 0)

    def test_generator_output_is_verified_and_partial_or_empty_files_are_refused(self):
        real = dict(vpn_devices.RENDERERS)
        target = self.pool[1]

        def drop_auth(exits, **options):
            # Loses the authorization of one access, as a faulty generator would.
            text = real['links'](exits, **options).to_bytes().decode()
            plain = target.entry.endpoint.url()
            lines = [plain if 'private-host' in line else line for line in text.splitlines()]
            return PrivateConfig(('\n'.join(lines) + '\n').encode())

        def insecure(exits, **options):
            data = json.loads(real['sing-box'](exits, **options).to_bytes())
            for row in data['outbounds']:
                if 'tls' in row:
                    row['tls']['insecure'] = True
            return PrivateConfig(json.dumps(data).encode())

        def refuse_one(exits, **options):
            if any(item is target for item in exits):
                raise VpnError('invalid_exit')
            return real['clash'](exits, **options)

        def lose_group_member(exits, **options):
            return real['base64'](list(exits)[:1], **options)

        def empty(exits, **options):
            return PrivateConfig(b'')

        def crash(exits, **options):
            raise UnicodeError('PRIVATE-password')

        cases = (('links', drop_auth, {'render_mismatch': [1]}, 'render_mismatch'),
                 ('sing-box', insecure, {'render_mismatch': [1]}, 'render_mismatch'),
                 ('clash', refuse_one, {'invalid_exit': [1]}, 'invalid_exit'),
                 ('base64', lose_group_member, {}, 'render_mismatch'),
                 ('links', empty, {'render_mismatch': [0, 1, 2, 3]}, 'render_mismatch'),
                 ('clash', crash, {'render_failed': [0, 1, 2, 3]}, 'render_failed'))
        for kind, fake, skipped, refusal in cases:
            with self.subTest(kind=kind, fake=fake.__name__), patch.dict(vpn_devices.RENDERERS, {kind: fake}):
                report = vpn_devices.compatibility(self.pool, **CONSENT)
                self.assert_private(report)
                row = report['formats'][kind]
                self.assertEqual((row['export'], row['refusal']), ('refused', refusal))
                self.assertEqual({code: rows for code, rows in row['positions'].items() if code != 'ready'}, skipped)
                self.assertEqual(row['reasons'], {code: len(rows) for code, rows in skipped.items()})
                self.assertEqual(row['skipped'], sum(map(len, skipped.values())))
                self.assertEqual(row['included'] + row['skipped'], 4)
                for other in set(KINDS) - {kind}:
                    self.assertEqual(report['formats'][other]['export'], 'ready')

    def test_whole_group_refusal_for_substitution_or_unapproved_members(self):
        imported = parse_exit(URIS[0], source=Source.IMPORT)
        swapped_entry = own(URIS[2])
        object.__setattr__(swapped_entry, 'entry', self.pool[0].entry)
        swapped_source = own(URIS[3])
        object.__setattr__(swapped_source, 'source', Source.IMPORT)
        broken = own(URIS[0])
        object.__setattr__(broken, 'entry', personal.Entry(broken.entry.endpoint, 'PRIVATE-login', None))
        rotated = own(URIS[1].replace('password', 'rotated'))
        for pool, code in (([], 'invalid_pool'), (None, 'invalid_pool'), (tuple(URIS), 'unapproved_exit'),
                           ([self.pool[1]] * (personal.MAX_ROWS + 1), 'invalid_pool'),
                           ([self.pool[0], imported], 'unapproved_exit'),
                           ([{'trust': 'own', 'uri': URIS[1]}], 'unapproved_exit'),
                           ([self.pool[0], swapped_entry], 'unapproved_exit'),
                           ([swapped_source], 'unapproved_exit'), ([broken], 'unapproved_exit'),
                           ([self.pool[1], rotated], 'duplicate_exit')):
            for options in ({}, dict(include_credentials=False), CONSENT):
                with self.subTest(code=code, options=options), self.assertRaises(VpnError) as error:
                    vpn_devices.compatibility(pool, **options)
                self.assertEqual(error.exception.code, code)
                self.assert_private(repr(error.exception))
            for kind in KINDS:
                with self.assertRaises(VpnError) as error:
                    vpn_devices.RENDERERS[kind](pool, **CONSENT)
                self.assertEqual(error.exception.code, code)

    def test_recheck_refuses_stale_or_substituted_approval(self):
        rotated = [own(URIS[1].replace('password', 'rotated')) if i == 1 else item for i, item in enumerate(self.pool)]

        def expired():
            raise VpnError('approval_expired')

        def leaky():
            raise RuntimeError('PRIVATE-password private-host.invalid')

        for recheck in (expired, leaky, lambda: rotated, lambda: list(reversed(self.pool)),
                        lambda: self.pool[:3], lambda: None, lambda: [URIS[0]] * 4,
                        lambda: [parse_exit(uri, source=Source.IMPORT) for uri in URIS]):
            for options in ({}, dict(include_credentials=False), CONSENT):
                with self.assertRaisesRegex(VpnError, '^approval_expired$') as error:
                    vpn_devices.compatibility(self.pool, recheck=recheck, **options)
                self.assert_private(repr(error.exception))
                self.assertIsNone(error.exception.__cause__)
        fresh = [own(uri) for uri in URIS]
        calls = []
        report = vpn_devices.compatibility(self.pool, recheck=lambda: calls.append(1) or fresh, **CONSENT)
        self.assertEqual((calls, report['formats']['links']['export']), ([1], 'ready'))
        self.assertEqual(vpn_devices.compatibility(self.pool, recheck=lambda: tuple(fresh))['operation'],
                         'device_compatibility')

    def test_report_is_bounded_and_base64_matches_links(self):
        pool = [own(f'socks5://PRIVATE-{n}:PRIVATE-pw@192.0.2.{n % 250 + 1}:{1024 + n}') for n in range(300)]
        report = vpn_devices.compatibility(pool, include_credentials=False)
        text = json.dumps(report)
        self.assertNotIn('PRIVATE', text)
        self.assertLess(len(text), 20000)
        for kind in KINDS:
            self.assertEqual(report['formats'][kind]['positions'], {'credentials_omitted': list(range(300))})
        links = vpn_devices.render_links(self.pool, **CONSENT).to_bytes()
        self.assertEqual(base64.b64decode(vpn_devices.render_base64(self.pool, **CONSENT).to_bytes()), links)


if __name__ == '__main__':
    unittest.main()
