"""Offline CLI follow-up against synthetic provider refreshes and retained checks."""
from datetime import timedelta
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history
from tests.proxies.providers import test_provider_replacement170 as review
from tests.proxies.own import test_provider_sync as fixture


class FollowUpTests(unittest.TestCase):
    # Reuse the guarded fixture and the real CLI entry point with redaction assertions.
    setUp = review.ProviderReplacementTests.setUp
    cli = review.ProviderReplacementTests.cli
    decide = review.ProviderReplacementTests.decide
    series = review.ProviderReplacementTests.series
    event = review.ProviderReplacementTests.event

    def submit(self):
        self.series()
        return self.decide(self.cli())

    def refresh(self, *, change=None):
        self.now += 60
        items = [fixture.row(i, host=f'11.22.33.{i}') for i in range(1, 5)]
        if change:
            items[0].update(change)
        self.account.pages.append(fixture.page(*reversed(items)))
        # Only the synthetic sync itself may use the in-memory fixture vault.
        vault = self.account.vault
        with patch.object(vault, 'get', type(vault).get.__get__(vault)):
            self.account.call('refresh')

    def check(self, state, reason):
        result = self.cli('--follow-up')
        self.assertTrue(result['dry_run'])
        row, = result['rows']
        self.assertEqual((row['state'], row['reason']), (state, reason))
        self.assertEqual(result['counts'][state], 1)
        return row

    def test_new_sync_original_policy_and_no_refund_after_removal(self):
        self.policy.update(limit=3, prior_used=1, already_submitted=[self.ids[2]])
        self.decide(self.submit(), number=2)
        self.assertEqual(self.cli('--follow-up')['counts']['unknown'], 2)
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.cli(error='ownership_conflict')
        before = self.account.desk.path.read_bytes()
        result = self.cli('--follow-up')
        self.assertEqual(result['counts'], dict(present=1, missing=1, recovered=0, unknown=0))
        self.assertEqual({row['item']: row['state'] for row in result['rows']}, {1:'missing', 2:'present'})
        self.assertEqual((result['used'], result['remaining']), (3, 0))
        self.assertEqual(self.cli('--follow-up'), result)
        self.assertEqual(before, self.account.desk.path.read_bytes())
        self.assertEqual(len(self.account.requests), 2)
        self.policy['static'].reverse()
        self.assertEqual({row['item']: row['state'] for row in self.cli('--follow-up')['rows']},
                         {3:'missing', 2:'present'})

    def test_only_fresh_original_profile_passes_count_without_a_conflicting_check(self):
        self.policy['owned_profiles'].append(history.profile_id(review.OTHER))
        self.series()
        self.event(0, 0, 'proxy_error', review.OTHER)
        self.event(3, 5, 'passed', review.OTHER)
        self.decide(self.cli())
        self.check('unknown', 'sync_required')
        self.refresh()
        self.event(0, 0, 'passed', review.OTHER)
        self.event(0, -1, 'passed')
        self.check('present', 'recovery_unverified')
        self.now += 1
        self.check('recovered', 'fresh_pass')
        self.event(0, 0, 'blocked', review.OTHER)
        self.check('present', 'recovery_unverified')
        self.now += 1
        self.event(0, 0, 'passed')
        self.event(0, 0, 'passed', review.OTHER)
        self.check('recovered', 'fresh_pass')
        self.now += 901
        self.check('present', 'recovery_unverified')
        self.assertEqual(self.cli()['rows'][0]['state'], 'already_submitted')

    def test_changed_access_does_not_inherit_success_or_free_another_slot(self):
        self.submit()
        self.refresh(change=dict(password='synthetic-rotation'))
        first = min(self.account.listing(), key=lambda row: row['proxy'])
        self.assertNotEqual(first['id'], self.ids[0])
        self.assertTrue(history.record(self.conn, first['id'], 1, review.TARGET, 'passed', 15, self.now))
        self.check('present', 'access_changed')
        self.policy['static'][0]['id'] = first['id']
        self.assertIsNone(self.check('unknown', 'policy_entry_changed')['item'])
        self.assertEqual(self.cli()['rows'][0]['state'], 'already_submitted')

    def test_future_sync_and_unmatched_revisions_cannot_prove_recovery(self):
        self.submit()
        self.refresh()
        self.event(0, 0, 'passed')
        self.conn.execute('UPDATE provider_account SET last_sync=?', (self.now + 1,))
        self.check('unknown', 'sync_required')
        self.now += 1
        self.conn.execute('UPDATE personal SET revision=2 WHERE id=?', (self.ids[0],))
        self.check('unknown', 'entry_unavailable')
        self.conn.execute('UPDATE accesses SET access_revision=2 WHERE id=?', (self.ids[0],))
        self.check('present', 'access_changed')

    def test_account_identity_pending_review_and_orphaned_link(self):
        self.submit()
        self.refresh()
        self.conn.execute("UPDATE provider_account SET failure='provider_reduced'")
        self.check('unknown', 'account_unavailable')
        self.conn.execute("UPDATE provider_account SET failure=''")
        self.conn.execute('DELETE FROM provider_link WHERE access_id=?', (self.ids[0],))
        self.check('unknown', 'incomplete_inventory')
        self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0' * 32,))
        self.check('unknown', 'account_changed')

    def test_ledger_period_rules_old_records_and_no_writes_without_submissions(self):
        self.assertEqual(self.cli('--follow-up')['rows'], [])
        self.cli('--follow-up', '--record', 'submitted', error='invalid_arguments')
        self.cli('--follow-up', '--item', '1', error='invalid_arguments')
        self.decide(self.submit(), decision='kept', number=2)
        self.policy.update(limit=3)
        self.cli('--follow-up', error='period_conflict')
        self.policy.update(limit=2, already_submitted=[self.ids[0]], prior_used=1)
        self.cli('--follow-up', error='duplicate_decision')
        self.policy.update(already_submitted=[], prior_used=0)
        self.now += 7 * history.DAY
        self.refresh()
        self.cli(error='outside_period')
        self.check('present', 'recovery_unverified')
        self.conn.execute('DROP TABLE provider_replacement_context')
        self.assertIsNone(self.check('unknown', 'missing_context')['item'])
        self.policy.update(period_start=str(self.today + timedelta(days=7)),
                           period_end=str(self.today + timedelta(days=14)))
        self.assertEqual(self.cli('--follow-up')['used'], 0)
        self.assertEqual(self.cli()['rows'][0]['state'], 'already_submitted')
