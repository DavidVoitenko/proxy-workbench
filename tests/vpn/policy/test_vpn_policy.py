"""Offline-only checks using synthetic inputs. No DNS, sockets, core or system settings."""
from dataclasses import FrozenInstanceError, replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import route_policy
from proxy_workbench.vpn.policy import policy as vpn
from proxy_workbench.vpn.core import render_provider
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


APP = 'ci-build'
URI = 'https://PRIVATE-login:PRIVATE-password@93.184.214.1:8443'
ADDRESS = '93.184.216.34'
OTHER = '93.184.216.35'
V6 = '2606:4700:ffff::a'
NOW = 1000


def allow(match):
    return {'match': match, 'action': 'allow'}


def block(match):
    return {'match': match, 'action': 'block'}


RULES = [block('private.example.test'), allow('*.example.test'), allow('example.test'),
         block(OTHER), allow('93.184.216.0/24'), allow('2606:4700:ffff::/64')]


class StrictPolicyTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.own = parse_exit(URI, source=Source.OWNER_APPROVED)
        self.doc = dict(schema=1, app=APP, exit_ids=[self.own.id], rules=RULES)
        self.policy = vpn.Policy(self.doc)
        self.context = self.checked(self.policy, self.own)

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    @staticmethod
    def checked(policy, item):
        return dict(app=APP, exit=item, revision=3, now=NOW,
                    check=vpn.ExitCheck(item, 3, policy.id, 'passed', NOW - 10, NOW + 60))

    def decide(self, target=ADDRESS, **changes):
        return self.policy.decide(target, **dict(self.context, **changes))

    def test_exact_wildcard_exceptions_normalisation_and_dns_pins(self):
        with patch('socket.socket', side_effect=AssertionError), \
                patch('socket.getaddrinfo', side_effect=AssertionError):
            for target, host, rule in [('https://News.Deep.Example.test.:443/page', 'news.deep.example.test', 2),
                                       ('example.test', 'example.test', 3)]:
                resolution = vpn.Resolution(host, (ADDRESS, ADDRESS), NOW, NOW + 2)
                result = self.decide(target, resolution=resolution)
                self.assertEqual((result.action, result.rule, result.addresses), ('allow', rule, (ADDRESS,)))
                self.assertEqual(result.exit_id, self.own.id)
                self.assertNotIn(host, json.dumps(result.public()))
                self.assertNotIn(ADDRESS, repr(result))
            for target in ('notexample.test', 'example.test.evil', 'private.example.test', '127.0.0.1', OTHER):
                self.assertEqual(self.decide(target).action, 'block')
            self.assertEqual(self.decide('private.example.test').rule, 1)
            self.assertEqual(self.decide(OTHER).rule, 4)
            self.assertEqual(self.decide().rule, 5)
            self.assertEqual(self.decide().action, 'allow')
            self.assertEqual(self.decide('example.test').reason, 'resolution_required')
            self.assertEqual(self.decide(transport='udp').reason, 'unsupported_transport')
            self.assertEqual(self.decide(V6).reason, 'ipv6_unconfirmed')
            ipv6 = self.own.confirmed(ipv6=True)
            result = self.policy.decide('[' + V6 + ']:443', **self.checked(self.policy, ipv6))
            self.assertEqual((result.action, result.rule, result.addresses), ('allow', 6, (V6,)))

    def test_all_answers_must_be_safe_fresh_and_bound_to_the_exact_name(self):
        host = 'api.example.test'
        valid = vpn.Resolution(host, (ADDRESS,), NOW - 1, NOW + 1)
        for value in (None, {}, [ADDRESS], replace(valid, host='other.example.test'),
                      replace(valid, addresses=()), replace(valid, addresses=(ADDRESS,) * 33),
                      replace(valid, checked_at=NOW + 1), replace(valid, checked_at=NOW - 180),
                      replace(valid, expires_at=NOW), replace(valid, expires_at=float('nan'))):
            self.assertEqual(self.decide(host, resolution=value).action, 'block')
        for unsafe in ('127.0.0.1', '127.1', '0x7f000001', '169.254.169.254', '10.0.0.1', '172.16.0.1',
                       '192.168.10.1', '100.100.100.200', '168.63.129.16', '147.75.207.207', '0.0.0.0',
                       '224.0.0.1', '192.0.2.1', '::', '::1', 'fe80::1%lo', 'fc00::1', 'ff02::1',
                       '::ffff:127.0.0.1', '::ffff:93.184.216.34', '64:ff9b::a00:1', '2002:7f00:1::',
                       '2001:db8::1', '3fff::1', 'not-an-ip', None, OTHER, V6, self.own.entry.endpoint.host):
            with self.subTest(address=unsafe):
                response = replace(valid, addresses=(ADDRESS, unsafe))
                self.assertEqual(self.decide(host, resolution=response).action, 'block')
        self.assertEqual(self.decide(resolution=valid).reason, 'unexpected_resolution')
        denied = self.decide(host, resolution=replace(valid, addresses=(OTHER,)))
        self.assertEqual((denied.reason, denied.rule), ('blocked_address', 4))

    def test_id_alone_does_not_authorise_an_exit_or_transfer_a_measurement(self):
        imported = parse_exit(URI, source=Source.IMPORT)
        rotated = parse_exit(URI.replace('password', 'rotated'), source=Source.OWNER_APPROVED)
        self.assertEqual(imported.id, self.own.id)
        self.assertEqual(rotated.id, self.own.id)
        other = parse_exit(URI.replace('214.1', '214.2'), source=Source.OWNER_APPROVED)
        check = self.context['check']
        for change in (dict(app='other'), dict(exit=other), dict(exit=imported, check=replace(check, exit=imported)),
                       dict(exit=rotated), dict(exit=self.own.public()), dict(check=None), dict(check=True),
                       dict(check={'status':'passed'}), dict(revision=True), dict(revision=2),
                       dict(check=replace(check, status='failed')), dict(check=replace(check, revision=4)),
                       dict(check=replace(check, policy_id='0' * 64)), dict(check=replace(check, checked_at=NOW + 1)),
                       dict(check=replace(check, checked_at=NOW - vpn.MAX_CHECK_AGE)), dict(now=NOW + 60),
                       dict(now=float('nan')), dict(now=True), dict(check=replace(check, expires_at=float('inf')))):
            with self.subTest(change=tuple(change)):
                result = self.decide(**change)
                self.assertEqual((result.action, result.addresses, result.exit_id), ('block', (), None))
                with self.assertRaises(VpnError):
                    self.policy.mihomo_rules(**dict(self.context, **change))
        changed = vpn.Policy(dict(self.doc, rules=[allow(ADDRESS)]))
        self.assertEqual(changed.decide(ADDRESS, **self.context).reason, 'unverified_exit')
        for host in ('127.0.0.1', 'metadata.google.internal', 'private.invalid', '[::1]'):
            item = parse_exit(URI.replace('93.184.214.1', host), source=Source.OWNER_APPROVED)
            policy = vpn.Policy(dict(self.doc, exit_ids=[item.id], rules=[allow(ADDRESS)]))
            self.assertEqual(policy.decide(ADDRESS, **self.checked(policy, item)).reason, 'unsupported_exit')

    def test_canonical_scope_and_preview_are_distinct_from_authorisation(self):
        second = parse_exit(URI.replace('214.1', '214.2'), source=Source.OWNER_APPROVED)
        ids = [self.own.id, second.id]
        rules = [allow('Api.Example.test.')]
        original = vpn.Policy(dict(self.doc, exit_ids=ids, rules=rules))
        ids.reverse()
        rules[0]['match'] = 'api.example.test'
        self.assertEqual(original.id, vpn.Policy(dict(self.doc, exit_ids=ids, rules=rules)).id)
        rules[0]['match'] = 'other.example.test'
        self.assertNotEqual(original.id, vpn.Policy(dict(self.doc, exit_ids=ids, rules=rules)).id)
        with self.assertRaises(FrozenInstanceError):
            original.id = self.policy.id
        self.assertTrue(self.decide())
        preview = self.policy.preview(ADDRESS, app=APP, exit_id=self.own.id)
        self.assertFalse(preview)
        self.assertFalse(preview.addresses)
        for app, identifier in [(APP, second.id), ('other', self.own.id), (None, {}), (APP, 'DIRECT')]:
            denied = self.policy.preview(ADDRESS, app=app, exit_id=identifier)
            self.assertFalse(denied)
            self.assertIsNone(denied.rule)
        for ambiguous in ('https://user:PRIVATE-value@example.test', '127.1', '0x7f000001',
                          'api.example.test?token=x', 'api.example.test\n', 'api.example.test:0',
                          'api.example.test:65536', '93.184.216.034', 'https://[api.example.test]/'):
            self.assertFalse(self.decide(ambiguous))

    def test_rule_validation_rejects_ambiguous_or_dangerous_policies_in_full(self):
        for bad in (None, {}, dict(self.doc, schema=True), dict(self.doc, app='*'), dict(self.doc, process='CI'),
                    dict(self.doc, exit_ids=[]), dict(self.doc, exit_ids=['DIRECT']),
                    dict(self.doc, exit_ids=[self.own.id] * 2), dict(self.doc, confirmed=True),
                    json.dumps(self.doc).replace('"schema": 1', '"schema": 1, "schema": 1'),
                    json.dumps(self.doc).replace('"action": "block"', '"action":"allow", "action":"block"'),
                    ' ' * route_policy.MAX_BYTES + '{}'):
            with self.assertRaises(VpnError):
                vpn.Policy(bad)
        for rules in ([allow('*.example.test'), block('api.example.test')],
                      [allow('Example.test.'), block('example.test')], [allow(ADDRESS), block(ADDRESS + '/32')],
                      [allow('93.184.216.0/24'), block(OTHER)], [block('*.example.test'), allow('a.example.test')],
                      [dict(allow('test.example'), group='other')], [dict(match='test.example', action='DIRECT')],
                      [dict(allow('test.example'), country='XX')], [block('test.example')] * 257):
            with self.assertRaises(VpnError):
                vpn.Policy(dict(self.doc, rules=rules))
        for value in ('*', '*.org', '*.localhost', 'localhost', 'intranet', 'kubernetes.default.svc',
                      'metadata.google.internal', 'metadata.azure.com', 'foo.local', 'foo.localhost', '*.test.lan',
                      'https://user:PRIVATE-key@bad.example', '93.184.216.34,REJECT', '10.0.0.0/8',
                      '93.184.216.1/24', '0.0.0.0/0', '::/0', '168.63.129.0/24', '147.75.207.0/24',
                      '192.168.0.0/24', '2002:7f00:1::/64', '::ffff:93.184.216.34', 'fc01::1'):
            with self.subTest(value=value), self.assertRaises(VpnError):
                vpn.Policy(dict(self.doc, rules=[allow(ADDRESS), allow(value)]))

    def test_fixture_compiler_is_literal_only_and_denies_by_default(self):
        policy = vpn.Policy(dict(self.doc, rules=[block(OTHER), allow('93.184.216.0/24')]))
        args = self.checked(policy, self.own)
        lines = policy.mihomo_rules(**args)
        self.assertEqual(lines, ('NETWORK,UDP,REJECT', 'IP-CIDR,' + OTHER + '/32,REJECT,no-resolve',
                                 'IP-CIDR,93.184.216.0/24,exit-' + self.own.id + ',no-resolve', 'MATCH,REJECT'))
        upstream, = json.loads(render_provider([self.own]).to_bytes())['proxies']
        self.assertEqual(lines[2].split(',')[2], upstream['name'])
        self.assertNotIn('PRIVATE', repr(lines))
        self.assertNotIn('DIRECT', repr(lines))
        self.assertEqual(lines, policy.mihomo_rules(**args))
        for value in ('*.example.test', V6, self.own.entry.endpoint.host):
            rules = [allow(ADDRESS), block(value) if value == V6 else allow(value)]
            unsupported = vpn.Policy(dict(self.doc, rules=rules))
            with self.assertRaises(VpnError):
                unsupported.mihomo_rules(**self.checked(unsupported, self.own))
        empty = vpn.Policy(dict(self.doc, rules=[]))
        self.assertEqual(empty.mihomo_rules(**self.checked(empty, self.own)), ('NETWORK,UDP,REJECT', 'MATCH,REJECT'))
        self.assertEqual(empty.decide(ADDRESS, **self.checked(empty, self.own)).action, 'block')

    def cli(self, *args, data='', error=False):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.vpn_policy', *map(str, args)],
                                cwd=Path(__file__).resolve().parents[3], text=True, input=data,
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2 if error else 0)
        for marker in ('PRIVATE', 'private.example.test', 'Traceback', ADDRESS, self.own.id):
            self.assertNotIn(marker, result.stdout + result.stderr)
        self.assertFalse(result.stdout if error else result.stderr)
        return json.loads(result.stderr if error else result.stdout)

    def test_cli_has_no_flag_for_asserting_trust_or_exposing_destinations(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = home / 'PRIVATE-file'
        data = json.dumps(self.doc)
        path.write_text(data)
        self.assertEqual(self.cli('validate', path), dict(valid=True, rule_count=6, exit_count=1))
        self.assertEqual(self.cli('validate', '-', data=data)['rule_count'], 6)
        options = ('--app', APP, '--exit-id', self.own.id, '--file', path)
        for target, reason, extra in [('api.example.test', 'resolution_required', ()),
                                      ('api.example.test', 'verification_required', ('--answer', ADDRESS)),
                                      ('api.example.test', 'unsafe_address', ('--answer', '127.0.0.1')),
                                      ('private.example.test', 'blocked_rule', ()),
                                      ('https://user:PRIVATE-value@api.example.test', 'invalid_target', ()),
                                      (ADDRESS, 'verification_required', ()), (OTHER, 'blocked_rule', ())]:
            result = self.cli('dry-run', target, *options, *extra)
            self.assertEqual(result['action'], 'block')
            self.assertEqual(result['reason'], reason)
            self.assertEqual(result['destination'], 'allow' if reason == 'verification_required' else 'block')
            self.assertIs(result['simulation'], True)
        self.cli('dry-run', ADDRESS, *options, '--passed=PRIVATE', error=True)
        self.cli('validate', home / 'PRIVATE-missing', error=True)
        self.cli('validate', '-', data='{"token":"PRIVATE"}', error=True)
        self.cli('validate', '-', data=' ' * (route_policy.MAX_BYTES + 1), error=True)
        self.assertEqual(path.read_text(), data)
