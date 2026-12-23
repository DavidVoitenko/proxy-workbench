"""Private, synthetic per-device rules. No client, resolver or server is started."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from proxy_workbench.base import route_policy
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


FORMATS = (vpn_devices.render_clash, vpn_devices.render_sing_box)


def policy(*pairs):
    return dict(schema=1, rules=[dict(match=name, action=action) for name, action in pairs])


class DeviceDestinationPolicyTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in (
            'https://PRIVATE-login:PRIVATE-password@node.invalid:8443', 'socks5h://192.0.2.10:1080')]

    def render(self, render, document):
        original = deepcopy(document)
        profile = render(self.pool, destination_policy=document)
        self.assertEqual(document, original)
        data = profile.to_bytes()
        self.assertNotIn(b'PRIVATE', data)
        self.assertNotIn(b'DIRECT', data.upper())
        self.assertNotIn('invalid', repr(profile))
        self.assertEqual(data, render(self.pool[::-1], destination_policy=document).to_bytes())
        return json.loads(data, object_pairs_hook=route_policy.unique_fields)

    def test_exact_names_precedence_and_no_other_profile_changes(self):
        base = route_policy.Policy(policy(('Stop.Invalid.', 'block'), ('stop.invalid', 'allow'),
                                          ('Go.Invalid', 'allow'), ('go.invalid', 'block'),
                                          ('xn--bcher-kva.invalid', 'allow')))
        document = base.document()
        clash = self.render(vpn_devices.render_clash, document)
        sing = self.render(vpn_devices.render_sing_box, document)
        self.assertEqual(clash.pop('rules'), [
            'NETWORK,UDP,REJECT', 'DOMAIN,stop.invalid,REJECT', 'DOMAIN,stop.invalid,Personal',
            'DOMAIN,go.invalid,Personal', 'DOMAIN,go.invalid,REJECT', 'DOMAIN,xn--bcher-kva.invalid,Personal',
            'MATCH,REJECT'])
        self.assertEqual(sing.pop('route'), dict(rules=[
            dict(network='udp', action='reject'), dict(domain=['stop.invalid'], action='reject'),
            dict(domain=['stop.invalid'], action='route', outbound='Personal'),
            dict(domain=['go.invalid'], action='route', outbound='Personal'),
            dict(domain=['go.invalid'], action='reject'),
            dict(domain=['xn--bcher-kva.invalid'], action='route', outbound='Personal'), dict(action='reject')]))
        # All selector, DNS, authentication and TLS settings remain byte-equivalent as JSON values.
        for renderer, profile, key in zip(FORMATS, (clash, sing), ('rules', 'route')):
            ordinary = json.loads(renderer(self.pool).to_bytes())
            ordinary.pop(key)
            self.assertEqual(profile, ordinary)
        tags = sorted('exit-' + item.id for item in self.pool)
        self.assertEqual(clash['proxy-groups'], [dict(type='select', name='Personal', proxies=tags)])
        self.assertEqual(sing['outbounds'][0], dict(type='selector', tag='Personal', outbounds=tags, default=tags[0]))

    def test_empty_policy_is_distinct_from_no_policy(self):
        for renderer in FORMATS:
            self.assertEqual(renderer(self.pool, destination_policy=None).to_bytes(), renderer(self.pool).to_bytes())
        clash = self.render(vpn_devices.render_clash, policy())
        self.assertEqual(clash['rules'], ['NETWORK,UDP,REJECT', 'MATCH,REJECT'])
        sing = self.render(vpn_devices.render_sing_box, policy())
        self.assertEqual(sing['route'], dict(rules=[dict(network='udp', action='reject'), dict(action='reject')]))

    def test_invalid_or_unrepresentable_member_refuses_the_whole_policy(self):
        allowed = ('go.invalid', 'allow')
        invalid = [False, {}, [], json.dumps(policy(allowed)), dict(policy(), schema=True),
                   dict(policy(), direct=True), dict(schema=1, rules=[dict(match='go.invalid', action='allow', port=80)]),
                   policy(*[allowed] * (route_policy.MAX_RULES + 1)), policy(allowed, ('other.invalid', 'direct'))]
        for name in ('*.example.invalid', '*', 'single', 'xn--a.invalid', '192.0.2.1', '::1', '2001:db8::/32',
                     '192.0.2.0/24', 'PRIVATE.invalid,DIRECT', 'PRIVATE.invalid:443', 'https://PRIVATE.invalid/'):
            for action in ('allow', 'block'):
                invalid.append(policy(allowed, (name, action)))
        for renderer in FORMATS:
            for index, document in enumerate(invalid):
                with self.subTest(format=renderer.__name__, index=index), self.assertRaisesRegex(
                        VpnError, '^invalid_policy$'):
                    renderer(self.pool, destination_policy=document)

    def test_destination_policy_cannot_grant_ownership_credentials_or_client_support(self):
        allowed = policy(('go.invalid', 'allow'))
        imported = parse_exit('http://other.invalid:8080', source=Source.IMPORT)
        for renderer in FORMATS:
            with self.assertRaisesRegex(VpnError, '^unapproved_exit$'):
                renderer([*self.pool, imported], destination_policy=allowed)
            with self.assertRaisesRegex(VpnError, '^confirmation_required$'):
                renderer(self.pool, destination_policy=allowed, include_credentials=True)
        with self.assertRaisesRegex(VpnError, '^incompatible_target$'):
            vpn_devices.render_sing_box(self.pool, destination_policy=allowed, version='1.10.2')
