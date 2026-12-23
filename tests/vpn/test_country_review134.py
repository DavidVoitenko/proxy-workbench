"""Offline byte-level acceptance for private device routes. Synthetic credentials only."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import country_routes as vpn_country_routes
from proxy_workbench.vpn.country_route_review import verify
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.clients.test_vpn_devices import URIS


KINDS = ('clash', 'sing-box')


class CountryRouteReview(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]
        self.routes = [('West.invalid.', self.pool[1].id), ['second.invalid', self.pool[0].id],
                       ('xn--bcher-kva.invalid', self.pool[2].id), ('east.invalid', self.pool[3].id),
                       ('again.invalid', self.pool[1].id)]

    def render(self, kind, credentials=False):
        return vpn_country_routes.render(kind, self.pool, self.routes, include_credentials=credentials,
                                         confirm=credentials).to_bytes()

    def test_actual_exports_preserve_all_assignments_and_explicit_credential_choice(self):
        for kind in KINDS:
            for credentials in (False, True):
                with self.subTest(kind=kind, credentials=credentials):
                    profile = self.render(kind, credentials)
                    with patch.object(vpn_country_routes, 'render', side_effect=AssertionError('re-render')):
                        self.assertIs(verify(profile, kind, tuple(reversed(self.pool)), tuple(self.routes),
                                             include_credentials=credentials), True)
                        self.assertIs(verify(profile, kind, self.pool, self.routes,
                                             include_credentials=not credentials), False)

    def test_assignment_order_exact_domains_and_deny_defaults(self):
        for kind in KINDS:
            clash = kind == 'clash'
            original = json.loads(self.render(kind))
            for change in ('udp', 'fallback', 'order', 'missing', 'extra', 'wrong_exit', 'suffix', 'direct'):
                doc = deepcopy(original)
                rules = doc.get('route', doc)['rules']
                if change == 'udp':
                    del rules[0]
                elif change == 'fallback':
                    rules[-1] = 'MATCH,DIRECT' if clash else dict(action='route', outbound='direct')
                elif change == 'order':
                    rules[1], rules[2] = rules[2], rules[1]
                elif change == 'missing':
                    del rules[1]
                elif change == 'extra':
                    rules.insert(1, rules[1])
                elif change == 'wrong_exit':
                    other = 'exit-' + self.pool[0].id
                    if clash:
                        rules[1] = 'DOMAIN,west.invalid,' + other
                    else:
                        rules[1]['outbound'] = other
                elif change == 'suffix':
                    if clash:
                        rules[1] = rules[1].replace('DOMAIN,', 'DOMAIN-SUFFIX,')
                    else:
                        rules[1]['domain_suffix'] = rules[1].pop('domain')
                elif clash:
                    doc['mode'] = 'direct'
                else:
                    doc['route']['final'] = 'direct'
                with self.subTest(kind=kind, change=change):
                    self.assertIs(verify(json.dumps(doc).encode(), kind, self.pool, self.routes), False)

    def test_same_tag_cannot_hide_a_different_exit_credential_or_transport(self):
        for kind in KINDS:
            original = json.loads(self.render(kind, True))
            for change in ('server', 'port', 'username', 'password', 'downgrade', 'insecure',
                           'udp', 'direct', 'order', 'extra', 'missing', 'unknown'):
                doc = deepcopy(original)
                clash = kind == 'clash'
                rows = doc['proxies' if clash else 'outbounds']
                tls = next(row for row in rows if row.get('tls'))
                if change == 'port':
                    tls['port' if clash else 'server_port'] += 1
                elif change in ('server', 'username', 'password'):
                    tls[change] = 'replacement.invalid'
                    if change == 'server' and not clash:
                        tls['tls']['server_name'] = tls[change]
                elif change == 'downgrade':
                    if clash:
                        tls['tls'] = False
                        del tls['skip-cert-verify']
                    else:
                        del tls['tls']
                elif change == 'insecure':
                    if clash:
                        tls['skip-cert-verify'] = True
                    else:
                        tls['tls']['insecure'] = True
                elif change == 'udp':
                    next(row for row in rows if row['type'].startswith('socks'))['udp'] = True
                elif change == 'direct':
                    rows[0]['type'] = 'direct'
                elif change == 'order':
                    rows.reverse()
                elif change == 'extra':
                    doc['dns'] = {}
                elif change == 'missing':
                    rows.pop()
                else:
                    tls['detour'] = 'direct'
                with self.subTest(kind=kind, change=change):
                    self.assertIs(verify(json.dumps(doc).encode(), kind, self.pool, self.routes,
                                         include_credentials=True), False)

    def test_fails_closed_without_printing_private_data(self):
        output = io.StringIO()
        for kind in KINDS:
            content = self.render(kind, True)
            rotated = parse_exit(URIS[1].replace('password', 'rotated'), source=Source.OWNER_APPROVED)
            self.assertEqual(rotated.id, self.pool[1].id)
            altered = self.pool.copy()
            altered[1] = rotated
            imported = [parse_exit(URIS[0], source=Source.IMPORT), *self.pool[1:]]
            with redirect_stdout(output), redirect_stderr(output):
                def refused(data=content, label=kind, pool=self.pool, routes=self.routes, credentials=True):
                    self.assertIs(verify(data, label, pool, routes, include_credentials=credentials), False)

                for key in (b'"rules":', b'"server":', b'"password":'):
                    duplicate = content.replace(key, key + b'null,' + key, 1)
                    self.assertNotEqual(len(duplicate), len(content))
                    refused(duplicate)
                for data in (None, b'', b'\xff', b'null', b'[' * 5000, content[:-8], content + content):
                    refused(data)
                for pool in (altered, imported, self.pool[1:], [*self.pool, self.pool[0]], []):
                    refused(pool=pool)
                for routes in ([], self.routes[::-1], self.routes[:-1], [*self.routes, self.routes[0]],
                               [('*.example.invalid', self.pool[0].id)], [None]):
                    refused(routes=routes)
                refused(credentials=1)
                refused(label='links')
                refused(label=KINDS[1 - KINDS.index(kind)])
        self.assertEqual(output.getvalue(), '')
