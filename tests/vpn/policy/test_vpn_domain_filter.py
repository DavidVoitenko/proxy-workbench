"""Offline compilation and VPN decisions using a separate, optional domain list."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.sources import domain_blocklist as lists
from proxy_workbench.vpn.policy import policy as vpn
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.policy.test_vpn_policy import ADDRESS, APP, NOW, OTHER, URI, allow, block


ROOT = 'ads.example.test'
EXCEPTION = 'ok.ads.example.test'
DENIED = 'private.ads.example.test'
SOURCE = '||ads.example.test^\n||other.test^\n'
EXCEPTIONS = [EXCEPTION, DENIED, 'unused.other.test']


class DomainFilterTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'filters.txt'
        self.source.write_text(SOURCE, encoding='utf-8')
        self.compiled = self.home / 'PRIVATE-filter.json'
        self.own = parse_exit(URI, source=Source.OWNER_APPROVED)
        self.base = dict(schema=1, app=APP, exit_ids=[self.own.id],
                         rules=[block(DENIED), allow('*.example.test'), block(OTHER), allow(ADDRESS)])
        self.path = self.home / 'PRIVATE-policy.json'
        self.path.write_text(json.dumps(self.base), encoding='utf-8')

    def cli(self, *args, error=False):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), patch('subprocess.Popen', side_effect=AssertionError):
            code = __main__.main(list(map(str, args)))
        self.assertEqual(code, 2 if error else 0)
        out, err = stdout.getvalue(), stderr.getvalue()
        for marker in ('PRIVATE', str(self.home), 'example.test', 'other.test', ADDRESS, self.own.id, 'Traceback'):
            self.assertNotIn(marker, out + err)
        self.assertFalse(out if error else err)
        return json.loads(err if error else out)

    def simulate(self, target, *extra, filtered=True, exit_id=None):
        options = ('--blocklist', self.compiled) if filtered else ()
        result = self.cli('vpn-policy', 'dry-run', target, '--file', self.path, '--app', APP,
                          '--exit-id', exit_id or self.own.id, *options, *extra)
        self.assertTrue(result['simulation'])
        self.assertEqual(result['action'], 'block')
        self.assertIsNone(result['exit_id'])
        return result

    def test_compile_then_validate_and_simulate_without_merging_or_writing_policy(self):
        original = self.path.read_bytes()
        mine = self.home / 'exceptions.txt'
        mine.write_text('\n'.join(EXCEPTIONS), encoding='utf-8')
        result = self.cli('domain-blocklist', 'compile', self.source, '--strict', '--output', self.compiled,
                          '--except-file', mine)
        self.assertTrue(result['written'])
        saved = self.compiled.read_bytes()
        self.assertEqual(self.cli('vpn-policy', 'validate', self.path, '--blocklist', self.compiled),
                         dict(valid=True, rule_count=4, exit_count=1, blocklist_count=4))
        for target in (ROOT, 'https://DEEP.Sub.Ads.Example.Test.:443/path', 'sub.' + EXCEPTION):
            with self.subTest(target=target):
                row = self.simulate(target)
                self.assertEqual((row['destination'], row['reason']), ('block', 'domain_blocked'))
        self.assertEqual(self.simulate(ROOT, '--answer', ADDRESS)['reason'], 'domain_blocked')
        normal = self.simulate(ROOT, '--answer', ADDRESS, filtered=False)
        self.assertNotIn('blocklist_count', normal)
        self.assertEqual(normal['destination'], 'allow')
        for target in ('notads.example.test', EXCEPTION):
            row = self.simulate(target, '--answer', ADDRESS)
            self.assertEqual((row['destination'], row['reason']), ('allow', 'verification_required'))
        self.assertEqual(self.simulate(EXCEPTION, exit_id='DIRECT')['reason'], 'exit_not_listed')
        self.assertEqual(self.simulate(DENIED, '--answer', ADDRESS)['reason'], 'blocked_rule')
        self.assertEqual(self.simulate('unused.other.test', '--answer', ADDRESS)['reason'], 'default_block')
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.compiled.read_bytes(), saved)

    def test_exceptions_cannot_bypass_exit_or_address_checks(self):
        compiled, _ = lists.load([self.source], except_names=EXCEPTIONS)
        policy = vpn.Policy(self.base, blocklist=compiled.document())
        check = vpn.ExitCheck(self.own, 3, policy.id, 'passed', NOW - 1, NOW + 60)
        response = vpn.Resolution(EXCEPTION, (ADDRESS,), NOW - 1, NOW + 60)
        args = dict(app=APP, exit=self.own, revision=3, check=check, resolution=response, now=NOW)
        imported = parse_exit(URI, source=Source.IMPORT)
        with patch('socket.socket', side_effect=AssertionError), patch('socket.getaddrinfo', side_effect=AssertionError):
            for change, reason in (
                (dict(exit=imported, check=replace(check, exit=imported)), 'unapproved_exit'),
                (dict(check=None), 'unverified_exit'), (dict(exit='DIRECT'), 'unapproved_exit'),
                (dict(transport='udp'), 'unsupported_transport'), (dict(app='other'), 'wrong_application'),
                (dict(resolution=None), 'resolution_required'),
                (dict(resolution=replace(response, addresses=(ADDRESS, OTHER))), 'blocked_address'),
                (dict(resolution=replace(response, addresses=('127.0.0.1',))), 'unsafe_address'),
            ):
                with self.subTest(reason=reason):
                    denied = policy.decide(EXCEPTION, **dict(args, **change))
                    self.assertEqual((denied.reason, denied.exit_id, denied.addresses), (reason, None, ()))
                    self.assertFalse(denied)
            result = policy.decide(EXCEPTION, **args)
            self.assertEqual((result.action, result.exit_id, result.addresses), ('allow', self.own.id, (ADDRESS,)))
            self.assertEqual(policy.decide(ROOT, **dict(args, resolution=replace(response, host=ROOT))).reason,
                             'domain_blocked')
            self.assertTrue(policy.decide(ADDRESS, **dict(args, resolution=None)))

    def test_scope_binds_list_and_exceptions_and_cannot_drop_them_during_export(self):
        snapshot = lists.load([self.source])[0].document()
        filtered = vpn.Policy(self.base, blocklist=snapshot)
        self.assertEqual(filtered.id, vpn.Policy(self.base, blocklist=json.dumps(snapshot, indent=2)).id)
        check = vpn.ExitCheck(self.own, 3, filtered.id, 'passed', NOW - 1, NOW + 60)
        args = dict(app=APP, exit=self.own, revision=3, check=check, now=NOW)
        changed = dict(snapshot, exceptions=[EXCEPTION])
        for policy in (vpn.Policy(self.base), vpn.Policy(self.base, blocklist=changed)):
            self.assertNotEqual(policy.id, filtered.id)
            self.assertEqual(policy.decide(ADDRESS, **args).reason, 'unverified_exit')
        snapshot['block'].clear()
        self.assertEqual(filtered.decide(ROOT, **args).reason, 'domain_blocked')
        with self.assertRaises(FrozenInstanceError):
            filtered._blocklist._wild = frozenset()
        literal = vpn.Policy(dict(self.base, rules=[allow(ADDRESS)]), blocklist=changed)
        with self.assertRaisesRegex(VpnError, 'unsupported_rules'):
            literal.mihomo_rules(**dict(args, check=replace(check, policy_id=literal.id)))

    def test_large_list_keeps_rule_numbers_and_ignores_list_supplied_exceptions(self):
        self.source.write_text(SOURCE + '@@||ok.ads.example.test^\n' +
                               ''.join(f'x{i}.example.test\n' for i in range(300)), encoding='utf-8')
        compiled, report = lists.load([self.source])
        self.assertEqual(report['coverage']['unsupported_rules'], 1)
        policy = vpn.Policy(self.base, blocklist=compiled.document())
        self.assertEqual(policy.summary()['blocklist_count'], 304)
        for target in (EXCEPTION, 'x299.example.test'):
            decision = policy.preview(target, app=APP, exit_id=self.own.id)
            self.assertEqual((decision.reason, decision.rule), ('domain_blocked', 2))

    def test_missing_bad_or_repeated_filter_never_reverts_to_an_allow(self):
        options = ('--blocklist', self.compiled)
        self.assertEqual(self.cli('vpn-policy', 'validate', self.path, *options, error=True)['error'], 'file_error')
        self.compiled.write_text('{"schema":1,"schema":1,"kind":"PRIVATE"}', encoding='utf-8')
        for command in (('validate', self.path), ('dry-run', ROOT, '--file', self.path, '--app', APP,
                                                 '--exit-id', self.own.id, '--answer', ADDRESS)):
            result = self.cli('vpn-policy', *command, *options, error=True)
            self.assertEqual(result, {'error': 'invalid_blocklist'})
        self.assertEqual(self.cli('vpn-policy', 'validate', self.path, *options, *options, error=True),
                         {'error': 'invalid_arguments'})
        with self.assertRaisesRegex(VpnError, 'invalid_policy'):
            vpn.Policy(dict(self.base, blocklist='PRIVATE-path'))
