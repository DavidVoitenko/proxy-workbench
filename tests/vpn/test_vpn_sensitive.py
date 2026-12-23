"""Private, synthetic admission checks. No system or resolver interaction."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import unittest

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.vpn.policy import policy as vpn
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.policy.test_vpn_policy import ADDRESS, APP, NOW, RULES, URI, allow


HOST = 'mail.example.test'
PROFILE = 'b' * 24
IDN = 'почта.example.test'
ASCII = IDN.encode('idna').decode('ascii')


class SensitivePolicyTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.own = parse_exit(URI, source=Source.OWNER_APPROVED)
        self.groups = dict(mail=[HOST, IDN], finance=['bank.example.test'], accounts=['login.example.test'],
                           organization=['sso.example.test'])
        self.doc = dict(schema=1, app=APP, exit_ids=[self.own.id], rules=RULES, sensitive_domains=self.groups)
        self.policy = vpn.Policy(self.doc)
        self.check = vpn.ExitCheck(self.own, 3, self.policy.id, 'passed', NOW - 10, NOW + 60, profile_id=PROFILE)
        self.dns = vpn.Resolution(HOST, (ADDRESS,), NOW - 1, NOW + 10, check=self.check)
        self.context = dict(app=APP, exit=self.own, revision=3, now=NOW, check=self.check, profile_id=PROFILE)

    def test_matching_label_boundaries_and_idna_without_new_permissions(self):
        context = dict(self.context, check=replace(self.check, profile_id=None), profile_id=None)
        for host in (HOST, 'sub.' + HOST, ASCII, 'a.' + ASCII, 'a.bank.example.test', 'login.example.test',
                     'sso.example.test'):
            decision = self.policy.decide('https://' + host.upper() + '.:443/path',
                                          resolution=replace(self.dns, host=host, check=None), **context)
            self.assertEqual(decision.reason, 'sensitive_profile_required')
            self.assertFalse(decision)
        for host in ('notmail.example.test', 'mail.example.test.foo.example.test', 'example.test'):
            self.assertTrue(self.policy.decide(host, resolution=replace(self.dns, host=host, check=None), **context))
        self.assertEqual(self.policy.decide(ADDRESS, **self.context).reason, 'sensitive_name_required')
        self.assertEqual(self.policy.decide('private.example.test', **self.context).reason, 'blocked_rule')
        literal = vpn.Policy(dict(self.doc, rules=[allow(ADDRESS)]))
        with self.assertRaisesRegex(VpnError, 'unsupported_rules'):
            literal.mihomo_rules(**dict(self.context, check=replace(self.check, policy_id=literal.id)))

    def test_only_current_owner_check_and_its_own_fresh_resolution_succeed(self):
        allowed = self.policy.decide(HOST, resolution=self.dns, **self.context)
        self.assertEqual((allowed.action, allowed.addresses, allowed.expires_at), ('allow', (ADDRESS,), NOW + 10))
        self.assertNotIn(HOST, json.dumps(allowed.public()))
        imported = parse_exit(URI, source=Source.IMPORT)
        foreign = replace(self.check, exit=imported)
        self.assertEqual(imported.id, self.own.id)
        for change in (dict(exit=imported, check=foreign, resolution=replace(self.dns, check=foreign)),
                       dict(check=None), dict(profile_id=None), dict(profile_id='c' * 24), dict(revision=4),
                       dict(now=NOW + 60), dict(check=replace(self.check, status='failed')), dict(resolution=None),
                       dict(resolution=replace(self.dns, check=None)), dict(resolution=replace(self.dns, check=replace(self.check))),
                       dict(resolution=replace(self.dns, checked_at=NOW - 11)),
                       dict(resolution=replace(self.dns, addresses=(ADDRESS, '127.0.0.1')))):
            with self.subTest(change=tuple(change)):
                result = self.policy.decide(HOST, **(dict(self.context, resolution=self.dns) | change))
                self.assertEqual((result.action, result.exit_id, result.addresses), ('block', None, ()))

    def test_policy_identity_is_canonical_immutable_and_bound_to_categories(self):
        self.groups['mail'] = [ASCII, HOST.upper() + '.']
        self.assertEqual(vpn.Policy(self.doc).id, self.policy.id)
        self.groups['mail'] = [ASCII]
        self.groups['organization'].append(HOST)
        changed = vpn.Policy(self.doc)
        self.assertNotEqual(changed.id, self.policy.id)
        self.assertEqual(changed.decide(HOST, resolution=self.dns, **self.context).reason, 'unverified_exit')
        self.groups.clear()
        self.assertEqual(self.policy.summary()['sensitive_count'], 5)
        self.assertEqual(self.policy.preview(HOST, app=APP, exit_id=self.own.id).reason, 'sensitive_profile_required')
        for exceptions, reason in (([], 'domain_blocked'), ([HOST], 'sensitive_profile_required')):
            blocklist = domain_blocklist.Blocklist([HOST], exceptions).document()
            self.doc['sensitive_domains'] = dict(mail=[HOST])
            policy = vpn.Policy(self.doc, blocklist=blocklist)
            self.assertEqual(policy.preview(HOST, app=APP, exit_id=self.own.id).reason, reason)

    def test_invalid_lists_fail_closed(self):
        for bad in (None, {}, [], dict(allow=[HOST]), dict(mail=[]), dict(finance=HOST),
                    dict(mail=[HOST, HOST.upper()]), dict(mail=[IDN], accounts=[ASCII]),
                    dict(mail=[f'n{n}.test' for n in range(1025)])):
            with self.assertRaisesRegex(VpnError, 'invalid_policy'):
                vpn.Policy(dict(self.doc, sensitive_domains=bad))
        for bad in (None, 'localhost', 'foo.local', 'foo.lan', 'a..test', 'bad.test..', '*.test', '*.a.test',
                    '127.1', ADDRESS, 'https://' + HOST, HOST + ':443', 'xn--a.test', 'x\u200by.example.test'):
            with self.subTest(bad=bad), self.assertRaisesRegex(VpnError, 'invalid_policy'):
                vpn.Policy(dict(self.doc, sensitive_domains=dict(organization=[bad])))

    def test_public_cli_reveals_counts_and_refuses_to_authorize(self):
        def cli(*args, code=0):
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-policy', *args],
                                  input=json.dumps(self.doc), capture_output=True, text=True, timeout=15,
                                  cwd=Path(__file__).resolve().parents[2])
            self.assertEqual(proc.returncode, code)
            for marker in ('PRIVATE', 'example.test', ASCII, IDN, ADDRESS, self.own.id):
                self.assertNotIn(marker, proc.stdout + proc.stderr)
            return json.loads(proc.stderr if code else proc.stdout)

        self.assertEqual(cli('validate', '-')['sensitive_count'], 5)
        args = ('--file', '-', '--app', APP, '--exit-id', self.own.id, '--answer', ADDRESS)
        report = cli('dry-run', 'account.' + ASCII, *args)
        self.assertEqual((report['destination'], report['action'], report['reason']),
                         ('block', 'block', 'sensitive_profile_required'))
        self.assertEqual(cli('dry-run', 'public.example.test', *args)['reason'], 'verification_required')
        self.groups['mail'].append('PRIVATE!bad.example.test')
        self.assertEqual(cli('validate', '-', code=2)['error'], 'invalid_policy')
