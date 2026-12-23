"""Offline country assignment profiles. All endpoints and credentials are fixtures."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.base import route_policy
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.country_routes import render
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


KINDS = ('clash', 'sing-box')
HTTPS = 'https://PRIVATE-user:PRIVATE-pass@secure.invalid:8443'
SOCKS = 'socks5h://192.0.2.1:1080'


def owner(uri):
    return parse_exit(uri, source=Source.OWNER_APPROVED)


class CountryRenderTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.web, self.socks = owner(HTTPS), owner(SOCKS)
        self.pool = [self.web, self.socks]
        self.routes = [('Zeta.Invalid.', self.socks.id), ['alpha.invalid', self.web.id],
                       ('xn--bcher-kva.invalid', self.socks.id)]

    def test_exact_assignment_keeps_order_and_refuses_every_other_destination(self):
        tags = sorted('exit-' + item.id for item in self.pool)
        socks, web = 'exit-' + self.socks.id, 'exit-' + self.web.id
        for kind in KINDS:
            profile = render(kind, self.pool, self.routes)
            self.assertIs(type(profile), vpn_core.PrivateConfig)
            data = profile.to_bytes()
            self.assertEqual(data, render(kind, self.pool[::-1], tuple(self.routes)).to_bytes())
            self.assertNotIn(b'PRIVATE', data)
            self.assertNotIn(b'DIRECT', data.upper())
            self.assertNotIn('invalid', repr(profile))
            doc = json.loads(data, object_pairs_hook=route_policy.unique_fields)
            if kind == 'clash':
                self.assertEqual(set(doc), {'mode', 'allow-lan', 'ipv6', 'proxies', 'rules'})
                self.assertFalse(doc['allow-lan'] or doc['ipv6'])
                self.assertEqual(doc['mode'], 'rule')
                self.assertEqual(doc['rules'], ['NETWORK,UDP,REJECT', f'DOMAIN,zeta.invalid,{socks}',
                                                f'DOMAIN,alpha.invalid,{web}',
                                                f'DOMAIN,xn--bcher-kva.invalid,{socks}', 'MATCH,REJECT'])
                members = {item['name']: item for item in doc['proxies']}
                self.assertIs(members[web]['tls'], True)
                self.assertIs(members[web]['skip-cert-verify'], False)
                self.assertIs(members[socks]['udp'], False)
            else:
                self.assertEqual(set(doc), {'outbounds', 'route'})
                self.assertEqual(doc['route'], dict(rules=[
                    dict(network='udp', action='reject'),
                    dict(domain=['zeta.invalid'], action='route', outbound=socks),
                    dict(domain=['alpha.invalid'], action='route', outbound=web),
                    dict(domain=['xn--bcher-kva.invalid'], action='route', outbound=socks),
                    dict(action='reject'),
                ]))
                members = {item['tag']: item for item in doc['outbounds']}
                self.assertEqual(members[web]['tls'], dict(enabled=True, server_name='secure.invalid', insecure=False))
                self.assertEqual(members[socks]['version'], '5')
            self.assertEqual(list(members), tags)
            self.assertEqual(members[web]['server'], 'secure.invalid')
            self.assertEqual(members[socks]['server'], '192.0.2.1')
        self.assertEqual(self.routes[0][0], 'Zeta.Invalid.')

    def test_bad_assignments_refuse_entire_profile_and_hide_inputs(self):
        bad = [None, [], {}, 'PRIVATE', [None], [dict(domain='PRIVATE.invalid', exit_id=self.web.id)],
               [('missing-id.invalid',)], [('extra.invalid', self.web.id, 'direct')],
               [('only-one.invalid', self.web.id)], [*self.routes, ('a.invalid', '0' * 64)],
               [*self.routes, ('zeta.invalid', self.socks.id)], [*self.routes, ('ALPHA.INVALID.', self.socks.id)],
               [*self.routes, ('new.invalid', 'DIRECT')], [*self.routes, ('new.invalid', self.socks)],
               [*self.routes, ('new.invalid', 'exit-' + self.socks.id)]]
        for name in ('*', '*.PRIVATE.invalid', 'single', 'xn--a.invalid', 'пример.invalid',
                     '192.0.2.2', '127.1', '2001:db8::1', '192.0.2.0/24', '2001:db8::/32',
                     'host.invalid:80', 'x.invalid,REJECT', 'https://PRIVATE.invalid/', 'a.invalid\n', None):
            bad.append([*self.routes, (name, self.web.id)])
        for kind in KINDS:
            for index, routes in enumerate(bad):
                with self.subTest(kind=kind, index=index), self.assertRaisesRegex(VpnError, '^invalid_policy$'):
                    render(kind, self.pool, routes)

    def test_size_limits_cover_both_edges(self):
        pool = [owner(f'http://node-{i}.invalid:8000') for i in range(31)]
        for kind in KINDS:
            for size, count in ((1, 1), (30, 256), (30, 257), (31, 31)):
                routes = [(f'host-{i}.invalid', pool[i % size].id) for i in range(count)]
                if size > 30 or count > 256:
                    with self.assertRaises(VpnError):
                        render(kind, pool[:size], routes)
                else:
                    doc = json.loads(render(kind, pool[:size], routes).to_bytes())
                    members = doc['proxies'] if kind == 'clash' else doc['outbounds']
                    rules = doc['rules'] if kind == 'clash' else doc['route']['rules']
                    self.assertEqual((len(members), len(rules)), (size, count + 2))

    def test_no_implicit_consent_or_exit_substitution(self):
        imported = parse_exit(HTTPS, source=Source.IMPORT)
        self.assertEqual(imported.id, self.web.id)
        for kind in KINDS:
            for pool in ([], [self.web, imported], [imported, self.socks], self.pool + [self.web],
                         self.pool + [owner('http://extra.invalid:80')], [HTTPS, self.socks]):
                with self.assertRaises(VpnError):
                    render(kind, pool, self.routes)
            for include, confirm in ((True, False), (1, True), (True, 1)):
                with self.assertRaisesRegex(VpnError, '^confirmation_required$'):
                    render(kind, self.pool, self.routes, include_credentials=include, confirm=confirm)
            secret = render(kind, self.pool, self.routes, include_credentials=True, confirm=True)
            self.assertNotIn('PRIVATE', repr(secret))
            self.assertIn(b'PRIVATE-pass', secret.to_bytes())
        for kind in ('links', 'base64', 'DIRECT', None, {}):
            with self.assertRaisesRegex(VpnError, '^invalid_kind$'):
                render(kind, self.pool, self.routes)
