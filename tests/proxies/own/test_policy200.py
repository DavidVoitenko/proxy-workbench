"""Rank private replacement proposals through the offline owner CLI."""
import unittest

from proxy_workbench.proxies.own import history as personal_history, recovery as personal_recovery
from tests.proxies.providers import test_provider_replacement170 as review


class ProposalBatch(unittest.TestCase):
    cli = review.ProviderReplacementTests.cli
    event = review.ProviderReplacementTests.event
    states = review.ProviderReplacementTests.states
    decide = review.ProviderReplacementTests.decide

    def setUp(self):
        review.ProviderReplacementTests.setUp(self)
        self.now += 18000
        self.policy.update(proposal_hours=1)

    def sustained(self):
        for age in (10800, 7200, 3600, 1800, 0):
            self.event(3, age, 'passed')
            for index, span in enumerate((3600, 10800, 7200)):
                if age <= span:
                    self.event(index, age, 'connect_refused' if index == 1 else 'proxy_error')

    def test_quota_and_local_decisions_rerank_without_reordering_private_items(self):
        self.sustained()
        before = self.account.desk.path.read_bytes()
        plan = self.cli('--dry-run')
        self.assertEqual(self.cli(), plan)
        self.assertEqual(self.account.desk.path.read_bytes(), before)
        self.assertEqual(plan['proposals'], [2, 3])
        self.assertEqual(plan['planned'], 2)
        self.assertEqual(plan['used'], 0)
        self.assertEqual(self.states(plan), ['limit_reached', 'review', 'review'])
        self.assertEqual([r['span_seconds'] for r in plan['rows']], [3600, 10800, 7200])
        self.assertTrue(all(r['reason'] == 'sustained_refusal' for r in plan['rows']))
        self.decide(plan, number=1, error='not_eligible')
        kept = self.decide(plan, 'kept', 2)
        self.assertEqual(kept['proposals'], [3, 1])
        self.decide(plan, number=3, error='revision_conflict')
        saved = self.decide(kept, 'submitted', 3)
        self.assertEqual(saved['proposals'], [1])
        self.assertEqual(saved['remaining'], 1)
        self.assertEqual(self.states(saved), ['review', 'kept', 'already_submitted'])

    def test_external_usage_and_policy_changes_are_bound_to_this_review(self):
        self.sustained()
        self.policy.update(prior_used=1, already_submitted=[self.ids[1]], proposal_hours=2)
        plan = self.cli('--dry-run')
        self.assertEqual(plan['proposals'], [3])
        self.assertEqual(plan['rows'][0]['reason'], 'duration_required')
        self.policy.update(proposal_hours=3)
        self.decide(plan, 'kept', 3, error='revision_conflict')
        self.assertEqual(self.cli()['proposals'], [])
        self.policy.update(proposal_hours=1, prior_used=2)
        self.assertEqual(self.cli()['proposals'], [])
        del self.policy['proposal_hours']
        self.assertNotIn('proposals', self.cli())

    def test_exclude_mixed_timeouts_service_and_device_failures_before_allocation(self):
        self.sustained()
        self.policy['limit'] = 1
        self.event(1, 5400, 'proxy_timeout')
        self.event(3, 5400, 'passed')
        self.now += 1
        self.event(2, 0, 'service_error')
        plan = self.cli('--dry-run')
        self.assertEqual(plan['proposals'], [1])
        self.assertEqual([r['reason'] for r in plan['rows']],
                         ['sustained_refusal', 'proxy_timeout', 'service_error'])
        for status in ('blocked', 'rate_limited', 'network_down', 'auth_failed', 'dns_error'):
            self.now += 1
            self.event(0, 0, status)
            report = self.cli()
            self.assertEqual(report['proposals'], [])
            self.assertEqual(report['rows'][0]['reason'], status)
        self.now += 1
        self.event(0, 0, 'passed')
        self.assertEqual(self.cli()['rows'][0]['reason'], 'recovered')

    def test_hold_or_conflicting_control_revokes_proposals(self):
        self.sustained()
        plan = self.cli()
        salt = b'7' * 16
        tag = personal_recovery._digest(salt, 'site', 'https://owned.invalid')
        self.conn.execute('CREATE TABLE private_check_delay(salt BLOB,site BLOB,retry_at REAL)')
        self.conn.execute('INSERT INTO private_check_delay VALUES(?,?,?)', (salt, tag, self.now + 30))
        self.decide(plan, 'kept', 2, error='revision_conflict')
        held = self.cli()
        self.assertEqual(held['proposals'], [])
        self.assertEqual([r['reason'] for r in held['rows']], ['check_cooldown'] * 3)
        self.now += 30
        self.assertEqual(self.cli()['proposals'], [2, 3])
        self.event(3, 0, 'network_down')
        contradicted = self.cli()
        self.assertEqual(contradicted['proposals'], [])
        self.assertEqual([r['reason'] for r in contradicted['rows']], ['control_failed'] * 3)

    def test_tied_duration_uses_round_count_then_policy_order_and_expires(self):
        for age in (3600, 1800, 900, 0):
            self.event(3, age, 'passed')
            for index in range(3):
                if age != 900 or index != 0:
                    self.event(index, age, 'proxy_error')
        self.assertEqual(self.cli()['proposals'], [2, 3])
        self.now += 901
        self.assertEqual(self.states(), ['stale'] * 3)

    def test_invalid_threshold_never_falls_back_to_standard_review(self):
        for value in (True, None, 1.5, '2', 0, -1, personal_history.MAX_HISTORY):
            self.policy.update(proposal_hours=value)
            self.cli('--dry-run', error='invalid_policy')
