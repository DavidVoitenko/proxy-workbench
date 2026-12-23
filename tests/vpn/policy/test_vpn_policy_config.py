"""The private lab renderer is a closed subset of the existing core configuration."""
from dataclasses import replace
import ipaddress
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.policy import policy as vpn
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


APP = 'ci-build'
PROFILE = 'a' * 24
NOW = 1_800_000_000
SERVER = '93.184.214.1'
IP = '93.184.216.34'
NETWORK = '93.184.216.0/24'
RULES = [{'match': IP, 'action': 'block'}, {'match': NETWORK, 'action': 'allow'}]


def own(scheme='https'):
    return parse_exit(f'{scheme}://PRIVATE-user:PRIVATE-password@{SERVER}:8443', source=Source.OWNER_APPROVED)


class LabConfigTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        for call in ('socket.socket', 'socket.getaddrinfo', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError('unexpected I/O')))
        self.clock = SimpleNamespace(time=Mock(return_value=NOW), monotonic=Mock(return_value=45))
        self.enterContext(patch.object(vpn, 'time', self.clock))
        with patch.object(vpn_core.secrets, 'token_urlsafe', side_effect=['PRIVATE-control', 'PRIVATE-inbound']):
            self.bindings = vpn_core.Bindings(32001, 32002)
        self.exit = own()
        self.policy, self.params = self.scope(self.exit, RULES)

    @staticmethod
    def scope(item, rules):
        policy = vpn.Policy(dict(schema=1, app=APP, exit_ids=[item.id, 'b' * 64], rules=rules))
        check = vpn.ExitCheck(item, 3, policy.id, 'passed', NOW - 10, NOW + 60, profile_id=PROFILE)
        return policy, dict(app=APP, exit=item, revision=3, check=check, profile_id=PROFILE)

    def render(self, **changes):
        return vpn.render_lab_config(self.policy, self.bindings, **dict(self.params, **changes))

    def test_only_one_route_and_no_management_override(self):
        for scheme in ('http', 'https', 'socks5', 'socks5h'):
            with self.subTest(scheme=scheme):
                item = own(scheme)
                if scheme.startswith('socks'):
                    item = item.confirmed(udp=True, ipv6=True)
                policy, args = self.scope(item, RULES)
                original = json.loads(vpn_core.render_config([item], self.bindings).to_bytes())
                private = vpn.render_lab_config(policy, self.bindings, **args)
                self.assertEqual(private.to_bytes(), vpn.render_lab_config(policy, self.bindings, **args).to_bytes())
                data = json.loads(private.to_bytes())
                for key in ('secret', 'external-controller', 'proxy-groups'):
                    original.pop(key)
                original['rules'] = list(policy.mihomo_rules(**args))
                self.assertEqual(data, original)
                self.assertEqual(len(data['proxies']), 1)
                self.assertEqual(data['proxies'][0]['name'], 'exit-' + item.id)
                self.assertEqual(data['authentication'], ['workbench:PRIVATE-inbound'])
                self.assertEqual(data['bind-address'], '127.0.0.1')
                self.assertFalse(data['allow-lan'] or data['ipv6'] or data['tun']['enable'] or data['dns']['enable'])
                self.assertFalse(data['proxies'][0].get('udp'))
                self.assertNotIn('PRIVATE', repr(private))
                self.assertNotIn('PRIVATE-control', private.to_bytes().decode())
                self.assertNotIn('DIRECT', private.to_bytes().decode())

    def test_every_address_in_compiled_fixture_agrees_with_policy(self):
        data = json.loads(self.render().to_bytes())
        rules = data['rules']
        self.assertEqual((rules[0], rules[-1]), ('NETWORK,UDP,REJECT', 'MATCH,REJECT'))
        parsed = []
        for line in rules[1:-1]:
            kind, prefix, destination, flag = line.split(',')
            self.assertEqual((kind, flag), ('IP-CIDR', 'no-resolve'))
            self.assertIn(destination, ('REJECT', 'exit-' + self.exit.id))
            parsed.append((ipaddress.IPv4Network(prefix), destination))
        for ip in ipaddress.IPv4Network('93.184.216.0/23'):
            compiled = next((target for net, target in parsed if ip in net), 'REJECT')
            decision = self.policy.decide(str(ip), **self.params)
            self.assertEqual(compiled, 'exit-' + self.exit.id if decision else 'REJECT')
        empty, args = self.scope(self.exit, [])
        closed = json.loads(vpn.render_lab_config(empty, self.bindings, **args).to_bytes())
        self.assertEqual(closed['rules'], ['NETWORK,UDP,REJECT', 'MATCH,REJECT'])

    def test_refusals_precede_access_to_the_core_renderer(self):
        check = self.params['check']
        untrusted = parse_exit(f'https://PRIVATE-user:PRIVATE-password@{SERVER}:8443', source=Source.IMPORT)
        with patch.object(vpn_core, 'render_config', side_effect=AssertionError('unexpected serialization')):
            for changes in (dict(check=None), dict(exit=untrusted, check=replace(check, exit=untrusted)),
                            dict(exit=own()), dict(revision=4), dict(app='changed'), dict(profile_id=None),
                            dict(profile_id='c' * 24), dict(profile_id=True),
                            dict(check=replace(check, profile_id=None)),
                            dict(profile_id='bad', check=replace(check, profile_id='bad')),
                            dict(check=replace(check, checked_at=NOW + 1)), dict(check=replace(check, expires_at=NOW))):
                with self.assertRaises(VpnError):
                    self.render(**changes)
            for match in ('api.example.test', '*.example.test', '2606:4700:ffff::1'):
                policy, args = self.scope(self.exit, [*RULES, dict(match=match, action='allow')])
                with self.assertRaisesRegex(VpnError, '^unsupported_rules$'):
                    vpn.render_lab_config(policy, self.bindings, **args)
            # Even an accidental replacement of the nested parser's rule tuple
            # cannot change a checked scope after the outer object was frozen.
            self.policy._policy.rules = self.policy._policy.rules[1:]
            self.assertFalse(self.policy.decide(IP, **self.params))
            with self.assertRaisesRegex(VpnError, '^policy_changed$'):
                self.render()

    def test_expiry_during_render_and_delayed_handoff(self):
        check = replace(self.params['check'], checked_at=NOW - 179, expires_at=NOW + 600)
        private = self.render(check=check)
        self.assertEqual(private.expires_at, NOW + 1)
        for wall, elapsed in ((NOW + 1, 0), (NOW, 1), (NOW - 1, 0), (NOW, -1)):
            self.clock.time.return_value = wall
            self.clock.monotonic.return_value = 45 + elapsed
            with self.assertRaisesRegex(VpnError, '^stale_check$'):
                private.to_bytes()
        self.clock.monotonic.return_value = 45
        self.clock.time.side_effect = [NOW, NOW + 60]
        with self.assertRaisesRegex(VpnError, '^stale_check$'):
            self.render()

    def test_profile_and_resolution_lifetimes_cannot_be_transferred(self):
        host = 'api.example.test'
        policy, args = self.scope(self.exit, [dict(match=host, action='allow')])
        bound = vpn.Resolution(host, ('93.184.216.35',), NOW, NOW + 5, check=args['check'])
        decision = policy.decide(host, resolution=bound, **args)
        self.assertTrue(decision)
        self.assertEqual(decision.expires_at, NOW + 5)
        self.assertEqual(policy.decide(host, resolution=replace(bound, expires_at=NOW + 80),
                                       **args).expires_at, NOW + 60)
        self.assertFalse(policy.decide(host, resolution=bound, now=NOW + 5, **args))
        for changed in (dict(profile_id=None), dict(profile_id='b' * 24), dict(transport='udp'),
                        dict(check=replace(args['check'])), dict(revision=4)):
            self.assertFalse(policy.decide(host, resolution=bound, **dict(args, **changed)))
        for invalid in (replace(bound, check=None), replace(bound, checked_at=NOW - 11),
                        replace(bound, addresses=('93.184.216.35', '2606:4700:ffff::1'))):
            self.assertFalse(policy.decide(host, resolution=invalid, **args))
        with self.assertRaisesRegex(VpnError, '^unsupported_rules$'):
            vpn.render_lab_config(policy, self.bindings, **args)

    def test_renderer_drift_must_not_add_an_exit_or_change_the_inbound(self):
        original = json.loads(vpn_core.render_config([self.exit], self.bindings).to_bytes())
        proxy, = original['proxies']
        for values in ({'proxies': [proxy, proxy]}, {'proxies': [dict(proxy, type='direct')]},
                       {'proxies': [dict(proxy, udp=True)]}, {'authentication': []}, {'ipv6': True},
                       {'allow-lan': True}, {'tun': {'enable': True}}, {'dns': {'enable': True}}):
            altered = vpn_core._encode(dict(original, **values))
            with patch.object(vpn_core, 'render_config', return_value=altered), \
                    self.assertRaisesRegex(VpnError, '^incompatible_config$'):
                self.render()
