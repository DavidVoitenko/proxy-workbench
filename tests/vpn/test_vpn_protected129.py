"""Synthetic protected destination preflight, with no network or installed core."""
from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.policy import policy as vpn
from proxy_workbench.vpn import readiness as ready
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.policy.test_vpn_policy import ADDRESS, APP, NOW, RULES, URI
from tests.vpn.test_vpn_sensitive import ASCII, HOST, PROFILE


class ProtectedPreflightTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(vpn, 'time', SimpleNamespace(time=lambda: NOW)))
        self.exit = parse_exit(URI, source=Source.OWNER_APPROVED)
        self.doc = dict(schema=1, app=APP, exit_ids=[self.exit.id], rules=RULES,
                        sensitive_domains=dict(mail=[HOST, ASCII]))
        self.policy = vpn.Policy(self.doc)
        self.check = vpn.ExitCheck(self.exit, 1, self.policy.id, 'passed', NOW - 5, NOW + 60, profile_id=PROFILE)
        self.dns = vpn.Resolution(HOST, (ADDRESS,), NOW - 1, NOW + 20, check=self.check)

    def test_bad_idna_left_of_protected_suffix_never_matches_a_wildcard(self):
        for host in ('xn--a.' + HOST, 'a.xn--a.' + ASCII, 'xn--a.example.test'):
            dns = replace(self.dns, host=host)
            decision = self.policy.decide(host, app=APP, exit=self.exit, revision=1, profile_id=PROFILE,
                                          resolution=dns, check=self.check)
            self.assertEqual((decision.action, decision.reason), ('block', 'invalid_target'))
            preview = self.policy.preview(host, app=APP, exit_id=self.exit.id, resolution=replace(dns, check=None))
            self.assertEqual(preview.reason, 'invalid_target')
        valid = ASCII + '.' + HOST
        self.assertTrue(self.policy.decide(valid, app=APP, exit=self.exit, revision=1, profile_id=PROFILE,
                                          resolution=replace(self.dns, host=valid), check=self.check))

    def test_cli_wildcard_does_not_preview_an_invalid_idna_name_as_allowed(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-policy', 'dry-run',
                                 'xn--a.example.test', '--file', '-', '--app', APP, '--exit-id', self.exit.id,
                                 '--answer', ADDRESS], input=json.dumps(self.doc), text=True, capture_output=True,
                                timeout=15, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        row = json.loads(result.stdout)
        self.assertEqual((row['action'], row['destination'], row['reason']), ('block', 'block', 'invalid_target'))
        self.assertNotIn('example.test', result.stdout)

    def test_config_preflight_rechecks_policy_pins_and_exact_exit_without_disclosing_them(self):
        self.enterContext(patch.object(ready, 'os', SimpleNamespace(name='posix', O_NOFOLLOW=1)))
        self.enterContext(patch.object(ready.vpn_distribution, 'status', return_value=dict(ok=True, code='ok')))
        review = ready.DestinationReview(policy=self.policy, app=APP, target=HOST, revision=1, profile_id=PROFILE,
                                         check=self.check, resolution=self.dns, pinned_addresses=(ADDRESS,))
        other = parse_exit(URI.replace('password', 'rotated'), source=Source.OWNER_APPROVED)
        changed = vpn.Policy(dict(self.doc, sensitive_domains=dict(finance=[HOST])))
        self.assertEqual(other.id, self.exit.id)

        def assess(value, code, exits=(self.exit,)):
            report = ready.assess(None, exits=exits, destination=value)
            self.assertEqual(report['checks']['destination']['code'], code)
            self.assertIs(report['can_check_config'], code == 'destination_checked')
            self.assertIs(report['can_enable_tunnel'], False)
            for marker in ('PRIVATE', HOST, PROFILE, ADDRESS, self.exit.id, self.policy.id):
                self.assertNotIn(marker, json.dumps(report))

        assess(review, 'destination_checked')
        assess(review, 'destination_exit_required', ())
        assess(review, 'unverified_exit', (other,))
        assess(dict(action='allow'), 'invalid_destination_review')
        assess(replace(review, policy=changed), 'unverified_exit')
        assess(replace(review, profile_id=None), 'invalid_destination_review')
        assess(replace(review, target='other.example.test'), 'resolution_required')
        assess(replace(review, pinned_addresses=()), 'destination_pins_changed')
        for change, code in ((dict(addresses=('93.184.216.36',)), 'destination_pins_changed'),
                             (dict(addresses=(ADDRESS, '127.0.0.1')), 'unsafe_address'),
                             (dict(host='other.example.test'), 'resolution_required'),
                             (dict(expires_at=NOW), 'resolution_required'),
                             (dict(check=replace(self.check)), 'resolution_mismatch')):
            assess(replace(review, resolution=replace(self.dns, **change)), code)
