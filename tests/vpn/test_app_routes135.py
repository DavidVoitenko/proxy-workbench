"""One private Mihomo process allowlist, using only synthetic offline exits."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import app_routes as routes
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.clients.test_vpn_devices import CONSENT, URIS


APPS = ['pwb-alpha', 'Reader.exe', 'Example App', 'test_tool++']


class AppRoutes(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.exits = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]
        self.pool = [self.exits[1]]

    def test_exact_rules_and_no_implicit_route_or_listener(self):
        for item in self.exits:
            with self.subTest(scheme=item.entry.endpoint.scheme):
                profile = routes.render([item], APPS)
                self.assertIs(type(profile), vpn_core.PrivateConfig)
                self.assertNotIn(APPS[0], repr(profile))
                data = profile.to_bytes()
                self.assertNotIn(b'username', data)
                self.assertNotIn(b'password', data)
                self.assertNotIn(b'PRIVATE', data)
                tag = 'exit-' + item.id
                self.assertEqual(json.loads(data), {
                    'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'find-process-mode': 'always',
                    'proxies': vpn_core._proxies([item], include_credentials=False),
                    'rules': ['NETWORK,UDP,REJECT', *(f'PROCESS-NAME,{app},{tag}' for app in APPS),
                              'MATCH,REJECT'],
                })
                self.assertTrue(routes.verify(data, (item,), APPS))
                self.assertFalse(routes.verify(data, (item,), list(reversed(APPS))))
                self.assertFalse(routes.verify(data, (item,), ['pwb-beta']))

    def test_one_current_owner_exit_and_unambiguous_names_required(self):
        imported = parse_exit(URIS[1], source=Source.IMPORT)
        changed = parse_exit(URIS[1], source=Source.OWNER_APPROVED)
        object.__setattr__(changed, 'id', self.exits[0].id)
        for pool in (None, [], self.exits[:2], [imported], [changed], [URIS[1]], self.exits[1]):
            with self.assertRaises(VpnError):
                routes.render(pool, APPS)
        for apps in (None, [], 'app', ('app',), [None], [1], ['App', 'APP'], ['app', 'app'],
                     [f'app{i}' for i in range(65)], ['x' * 129], [''], [' a'], ['a '], ['a.'],
                     ['.'], ['..'], ['app*'], ['app?'], ['x[1]'], ['x/y'], ['C:\\path.exe'],
                     ['app,REJECT'], ['app\nMATCH,DIRECT'], ['a\x00b'], ['a|b'], ['a;b'], ['αpp']):
            with self.assertRaisesRegex(VpnError, '^invalid_apps$'):
                routes.render(self.pool, apps)
        names = ['x' * 128] + [f'app{i}' for i in range(63)]
        self.assertTrue(routes.verify(routes.render(self.pool, names).to_bytes(), self.pool, names))

    def test_secrets_require_consent_and_same_identity_does_not_hide_password_change(self):
        for options in (dict(include_credentials=True), dict(include_credentials=1, confirm=True),
                        dict(include_credentials=True, confirm=1), dict(confirm='yes')):
            with self.assertRaisesRegex(VpnError, '^confirmation_required$'):
                routes.render(self.pool, APPS, **options)
        for item in (self.exits[1], self.exits[3]):
            data = routes.render([item], APPS, **CONSENT).to_bytes()
            self.assertTrue(routes.verify(data, [item], APPS, include_credentials=True))
            self.assertFalse(routes.verify(data, [item], APPS))
            plain = routes.render([item], APPS).to_bytes()
            self.assertFalse(routes.verify(plain, [item], APPS, include_credentials=True))
        rotated = parse_exit(URIS[1].replace('password', 'rotated'), source=Source.OWNER_APPROVED)
        self.assertEqual(rotated.id, self.pool[0].id)
        data = routes.render(self.pool, APPS, **CONSENT).to_bytes()
        self.assertFalse(routes.verify(data, [rotated], APPS, include_credentials=True))
        self.assertFalse(routes.verify(data, [self.exits[0]], APPS, include_credentials=True))

    def test_verification_reads_supplied_bytes_independently_and_rejects_modified_rules(self):
        raw = routes.render(self.pool, APPS, **CONSENT).to_bytes()
        doc = json.loads(raw)
        rules = doc['rules']
        with patch.object(vpn_core, '_proxies', side_effect=AssertionError('unexpected rendering')):
            self.assertTrue(routes.verify(raw, self.pool, APPS, include_credentials=True))
            for change in ({'mode': 'global'}, {'allow-lan': 0}, {'ipv6': True}, {'mixed-port': 7890},
                           {'find-process-mode': 'off'}, {'proxy-groups': []}, {'proxies': doc['proxies'] * 2},
                           {'rules': rules[1:]}, {'rules': rules[:-1]}, {'rules': rules[::-1]},
                           {'rules': [*rules[:-1], 'MATCH,DIRECT']},
                           {'rules': [rules[0], 'PROCESS-NAME,pwb-alpha,DIRECT', *rules[2:]]}):
                altered = json.dumps({**doc, **change}).encode()
                self.assertFalse(routes.verify(altered, self.pool, APPS, include_credentials=True))
            for field, value in (('server', 'other.invalid'), ('port', 8444), ('port', True),
                                 ('username', 'other'), ('password', 'other'), ('tls', False),
                                 ('skip-cert-verify', True), ('name', 'exit-' + '0' * 64)):
                altered = deepcopy(doc)
                altered['proxies'][0][field] = value
                self.assertFalse(routes.verify(json.dumps(altered).encode(), self.pool, APPS,
                                               include_credentials=True))
        altered = deepcopy(doc['proxies'])
        altered[0]['server'] = 'another.invalid'
        with patch.object(vpn_core, '_proxies', return_value=altered):
            with self.assertRaisesRegex(VpnError, '^invalid_profile$'):
                routes.render(self.pool, APPS, **CONSENT)

    def test_no_diagnostics_or_partial_output_on_malformed_content(self):
        data = routes.render(self.pool, APPS).to_bytes()
        duplicate = data.replace(b'"mode":', b'"mode":"direct","mode":', 1)
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            for value in (None, '', bytearray(data), b'', b'[]', b'\xff', b'{}', b'[' * 5000,
                          b' ' * 65536 + data, data + data, duplicate, data[:-10]):
                self.assertIs(routes.verify(value, self.pool, APPS), False)
            self.assertIs(routes.verify(data, self.pool, APPS, include_credentials=0), False)
        self.assertEqual(output.getvalue(), '')
