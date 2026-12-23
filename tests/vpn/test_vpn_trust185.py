"""Non-authorizing trust comparisons using synthetic policy and exit evidence."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.vpn.policy import policy as vpn
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.policy.test_vpn_policy import ADDRESS, APP, NOW, RULES, URI, V6, allow


HOST = 'api.example.test'
PROTECTED = 'mail.example.test'


class TrustClasses(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.exit = parse_exit(URI, source=Source.OWNER_APPROVED)
        self.doc = dict(schema=1, app=APP, exit_ids=[self.exit.id], rules=RULES + [allow('accounts.google.com')],
                        sensitive_domains=dict(mail=[PROTECTED]))
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'PRIVATE-file'
        self.path.write_text(json.dumps(self.doc), encoding='utf-8')

    def explain(self, target, *options, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['vpn-policy', 'explain', target, '--file', str(self.path), *options])
        self.assertEqual(code, 2 if error else 0)
        self.assertFalse(out.getvalue() if error else err.getvalue())
        body = err.getvalue() if error else out.getvalue()
        for value in ('PRIVATE', self.exit.id, 'example.test', 'google.com', ADDRESS, APP, V6):
            self.assertNotIn(value, body)
        result = json.loads(body)
        if error:
            self.assertEqual(result, dict(error=error))
            return
        self.assertTrue(result['simulation'])
        self.assertEqual((result['action'], result['exit_id'], result['required_exit']),
                         ('block', None, 'owner_approved'))
        self.assertEqual(set(result['classes']), {'own', 'verified', 'untrusted'})
        for name, row in result['classes'].items():
            self.assertEqual(row['action'], 'block')
            self.assertTrue(row['reasons'])
            if name != 'own':
                self.assertIn('unapproved_exit', row['reasons'])
        return result

    def test_https_is_no_proof_and_plaintext_dns_and_udp_have_separate_denials(self):
        report = self.explain('https://' + HOST + '/PRIVATE')
        self.assertEqual((report['transport'], report['reason'], report['rule']), ('tcp', 'resolution_required', 2))
        rows = report['classes']
        self.assertEqual(rows['own']['reasons'], ['resolution_required', 'verification_required'])
        self.assertIn('node_admission_required', rows['verified']['reasons'])
        self.assertIn('verified_tls_or_reality_required', rows['verified']['reasons'])
        reasons = rows['untrusted']['reasons']
        self.assertNotIn('tcp_443_required', reasons)
        for missing in ('tls_unconfirmed', 'trusted_encrypted_dns_required', 'application_identity_required',
                        'proxy_admission_required'):
            self.assertIn(missing, reasons)
        for target, reason in [(HOST, 'port_unknown'), ('http://' + HOST + ':443', 'cleartext_http'),
                               ('https://' + HOST + ':8443', 'tcp_443_required'), (HOST + ':53', 'plaintext_dns_forbidden')]:
            self.assertIn(reason, self.explain(target)['classes']['untrusted']['reasons'])
        for transport in ('udp', 'quic'):
            report = self.explain(HOST + ':443', '--transport', transport)
            self.assertEqual(report['reason'], 'unsupported_transport')
            for row in report['classes'].values():
                self.assertIn('unsupported_transport', row['reasons'])
            self.assertIn('tcp_443_required', report['classes']['untrusted']['reasons'])

    def test_sensitive_names_and_original_policy_denials_survive_class_explanation(self):
        for target in ('sub.' + PROTECTED, 'ACCOUNTS.GOOGLE.COM.'):
            report = self.explain(target)
            self.assertTrue(report['sensitive'])
            self.assertEqual(report['reason'], 'sensitive_profile_required')
            rows = report['classes']
            self.assertIn('bound_resolution_required', rows['own']['reasons'])
            for name in ('verified', 'untrusted'):
                self.assertIn('sensitive_owner_only', rows[name]['reasons'])
        for literal in (ADDRESS, V6, '[' + V6 + ']:443'):
            rows = self.explain(literal)['classes']
            self.assertIn('sensitive_name_required', rows['own']['reasons'])
            self.assertIn('sensitivity_unknown', rows['verified']['reasons'])
        for target, reason in [('private.example.test', 'blocked_rule'), ('other.test', 'default_block'),
                               ('https://PRIVATE@' + HOST, 'invalid_target')]:
            rows = self.explain(target)['classes']
            for row in rows.values():
                self.assertIn(reason, row['reasons'])
        blocklist = self.path.with_name('PRIVATE-filter')
        blocklist.write_text(json.dumps(domain_blocklist.Blocklist([PROTECTED], []).document()), encoding='utf-8')
        rows = self.explain(PROTECTED, '--blocklist', str(blocklist))['classes']
        for row in rows.values():
            self.assertIn('domain_blocked', row['reasons'])
        self.assertIn('sensitive_owner_only', rows['verified']['reasons'])

    def test_input_cannot_assign_trust_or_confirm_evidence(self):
        for flags in [('--trust', 'own'), ('--tls', 'passed'), ('--transport', 'PRIVATE'),
                      ('--transport', 'udp', '--transport', 'tcp'), ('--answer', ADDRESS)]:
            self.explain(HOST, *flags, error='invalid_arguments')
        self.path.write_text(json.dumps(dict(self.doc, trust='own')), encoding='utf-8')
        self.explain(HOST, error='invalid_policy')

    def test_real_gate_checks_source_transport_and_current_evidence_before_permission(self):
        policy = vpn.Policy(dict(schema=1, app=APP, exit_ids=[self.exit.id], rules=[allow(ADDRESS)]))
        check = vpn.ExitCheck(self.exit, 1, policy.id, 'passed', NOW - 1, NOW + 60)
        context = dict(app=APP, exit=self.exit, revision=1, now=NOW, check=check)
        self.assertTrue(policy.decide(ADDRESS, **context))
        self.assertEqual(policy.explain(ADDRESS)['reason'], 'verification_required')
        imported = parse_exit(URI, source=Source.IMPORT)
        self.assertEqual(imported.id, self.exit.id)
        foreign = dict(context, exit=imported, check=replace(check, exit=imported))
        with self.assertRaisesRegex(VpnError, 'unapproved_exit'):
            policy.mihomo_rules(**foreign)
        with self.assertRaisesRegex(VpnError, 'invalid_source'):
            parse_exit(URI, source=Source.ADMITTED_NODE)
        for args, reason in [(foreign, 'unapproved_exit'), (dict(context, exit=dict(trust='own')), 'unapproved_exit'),
                             (dict(context, transport='quic'), 'unsupported_transport'),
                             (dict(context, check=None), 'unverified_exit'), (dict(context, now=NOW + 60), 'stale_check')]:
            decision = policy.decide(ADDRESS, **args)
            self.assertEqual((decision.action, decision.reason, decision.exit_id, decision.addresses),
                             ('block', reason, None, ()))
