"""Review actual policy-bearing exports offline, including deliberately damaged copies."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench.base import route_policy
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.clients.policy_review import verify
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.clients.test_vpn_devices import CONSENT, URIS


KINDS = ('clash', 'sing-box')
POLICY = route_policy.Policy(dict(schema=1, rules=[
    dict(match='Private-A.invalid.', action='block'),
    dict(match='private-b.invalid', action='allow'),
    dict(match='private-a.invalid', action='allow'),
])).document()
DENY_ALL = dict(schema=1, rules=[])


class DevicePolicyReview(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]

    def render(self, kind, policy=POLICY, **options):
        return vpn_devices.RENDERERS[kind](self.pool, destination_policy=policy, **options).to_bytes()

    def test_real_private_profiles_and_deny_all_without_rendering_again(self):
        for kind in KINDS:
            for policy in (POLICY, DENY_ALL):
                for options in ({}, CONSENT):
                    with self.subTest(kind=kind, rules=len(policy['rules']), auth=bool(options)):
                        data = self.render(kind, policy, **options)
                        with patch.dict(vpn_devices.RENDERERS, {}, clear=True):
                            self.assertIs(verify(data, kind, policy), True)
                            self.assertIs(verify(data, kind, DENY_ALL if policy == POLICY else POLICY), False)
            self.assertIs(verify(self.render(kind, None), kind, DENY_ALL), False)

    def test_order_dropped_denials_udp_and_direct_fallback(self):
        for kind in KINDS:
            doc = json.loads(self.render(kind))
            rules = doc.get('route', doc)['rules']
            for changed in (rules[1:], rules[:-1], rules[:1] + rules[2:],
                            [rules[0], rules[3], rules[2], rules[1], rules[4]],
                            rules[:2] + [rules[1]] + rules[2:],
                            rules[:-1] + ['MATCH,DIRECT' if kind == 'clash' else
                                           {'action': 'route', 'outbound': 'direct'}]):
                doc.get('route', doc)['rules'] = changed
                self.assertIs(verify(json.dumps(doc).encode(), kind, POLICY), False)

    def test_cannot_smuggle_direct_selection_insecure_tls_or_alternative_rule_types(self):
        for kind in KINDS:
            original = json.loads(self.render(kind, **CONSENT))
            for variant in ('mode', 'direct', 'selector', 'tls', 'additional', 'suffix', 'udp'):
                doc = deepcopy(original)
                clash = kind == 'clash'
                members = doc['proxies'] if clash else doc['outbounds'][1:]
                selector = doc['proxy-groups'][0] if clash else doc['outbounds'][0]
                rules = doc.get('route', doc)['rules']
                if variant == 'mode':
                    if clash:
                        doc['mode'] = 'direct'
                    else:
                        doc['route']['final'] = 'direct'
                elif variant == 'direct':
                    members[0]['type'] = 'direct'
                elif variant == 'selector':
                    selector['proxies' if clash else 'outbounds'].append('DIRECT')
                elif variant == 'tls':
                    secure = next(item for item in members if item.get('tls'))
                    if clash:
                        secure['skip-cert-verify'] = True
                    else:
                        secure['tls']['insecure'] = True
                elif variant == 'additional':
                    doc['dns'] = {'enable': True}
                elif variant == 'suffix':
                    if clash:
                        rules[2] = rules[2].replace('DOMAIN,', 'DOMAIN-SUFFIX,')
                    else:
                        rules[2]['domain_suffix'] = rules[2].pop('domain')
                elif variant == 'udp':
                    if clash:
                        rules[0] = 'NETWORK,UDP,Personal'
                    else:
                        rules[0]['network'] = 'tcp'
                with self.subTest(kind=kind, variant=variant):
                    self.assertIs(verify(json.dumps(doc).encode(), kind, POLICY), False)

    def test_invalid_or_ambiguous_inputs_return_only_false(self):
        output = io.StringIO()
        for kind in KINDS:
            data = self.render(kind, **CONSENT)
            key = b'"rules":'
            duplicate = data.replace(key, key + b'[],' + key, 1)
            with redirect_stdout(output), redirect_stderr(output):
                for malformed in (None, '', bytearray(data), b'', b'\xff', b'{}', b'null',
                                  b'[' * 5000, data + data, duplicate, data[:-8]):
                    self.assertIs(verify(malformed, kind, POLICY), False)
                for other in (None, 'links', 'base64', 'unknown', *set(KINDS) - {kind}):
                    self.assertIs(verify(data, other, POLICY), False)
                for policy in (None, '{}', {}, dict(schema=True, rules=[]), dict(schema=1, rules=[{}])):
                    self.assertIs(verify(data, kind, policy), False)
                for name in ('*.private-b.invalid', '127.0.0.1', '192.0.2.0/24', 'localhost', 'Private-B.invalid'):
                    policy = deepcopy(POLICY)
                    policy['rules'][1]['match'] = name
                    altered = data.replace(b'private-b.invalid', name.encode())
                    self.assertIs(verify(altered, kind, policy), False)
        self.assertEqual(output.getvalue(), '')
