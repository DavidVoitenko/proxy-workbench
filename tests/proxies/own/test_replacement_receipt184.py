"""Reconcile synthetic synced entries through the offline owner CLI."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history
from tests.proxies.own import test_provider_archive182 as archive
from tests.proxies.providers import test_provider_replacement170 as review
from tests.proxies.own import test_provider_sync as fixture


class ReplacementReceipt(unittest.TestCase):
    setUp = archive.ArchiveCLI.setUp
    cli = archive.ArchiveCLI.cli
    decide = archive.ArchiveCLI.decide
    submit = archive.ArchiveCLI.submit
    series = archive.ArchiveCLI.series
    event = archive.ArchiveCLI.event
    refresh = archive.ArchiveCLI.refresh
    read = archive.ArchiveCLI.read

    def choose(self, submitted, suffix=90):
        row, = [r for r in self.account.listing() if f'11.22.33.{suffix}:' in r['proxy']]
        self.match = dict(schema='provider-replacement-match/1', source='webshare',
                          code=submitted['recorded']['code'],
                          replacement=dict(id=row['id'], revision=row['revision']))

    def reconcile(self, *args, error=None):
        file = self.home / 'match.json'
        file.write_text(json.dumps(self.match), encoding='utf-8')
        return self.read('--reconcile', str(file), *args, error=error)

    def check_new(self, target=review.TARGET, status='passed', advance=1):
        self.now += advance
        entry = self.match['replacement']
        self.assertTrue(history.record(self.conn, entry['id'], entry['revision'], target, status, 15, self.now))

    def test_explicit_local_receipt_is_durable_and_never_charges_twice(self):
        submitted = self.submit()
        self.now += 8 * history.DAY
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.choose(submitted)
        self.check_new()
        original = self.account.desk.path.read_bytes()
        preview = self.reconcile()
        self.assertTrue(preview['dry_run'])
        self.assertFalse(preview['provider_confirmed'])
        self.assertEqual((preview['state'], preview['replacement'], preview['identity']),
                         ('confirmation_required', 'fresh_pass', 'retained'))
        self.assertEqual(preview, self.reconcile())
        self.assertEqual(original, self.account.desk.path.read_bytes())
        approve = ('--confirm-replacement', '--revision', preview['revision'])
        saved = self.reconcile(*approve)
        self.assertFalse(saved['dry_run'])
        self.assertFalse(saved['provider_confirmed'])
        self.assertEqual(saved['state'], 'operator_matched')
        self.reconcile(*approve, error='already_matched')
        self.assertEqual(self.conn.execute('SELECT count(*) FROM provider_replacement').fetchone()[0], 1)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM provider_replacement_receipt').fetchone()[0], 1)
        self.conn.execute('DELETE FROM personal_history')
        self.account.desk.close()
        for result in (self.read('--archive', *archive.period(self.policy).values()), self.cli('--follow-up')):
            self.assertEqual((result['used'], result['remaining']), (1, 1))
            row, = result['rows']
            self.assertEqual(row['state'], 'missing')
            self.assertEqual(row['receipt'], dict(state='operator_matched', provider_confirmed=False,
                                                  matched_at=self.now, last_sync=preview['last_sync'],
                                                  check_at_match='fresh_pass'))
        self.assertEqual(len(self.account.requests), 2)

    def test_all_failed_profiles_must_pass_after_sync_and_changes_cancel_approval(self):
        self.policy['owned_profiles'].append(history.profile_id(review.OTHER))
        self.series()
        self.event(0, 0, 'proxy_error', review.OTHER)
        self.event(3, 5, 'passed', review.OTHER)
        submitted = self.decide(self.cli())
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.choose(submitted)
        self.check_new(advance=0)
        self.check_new(review.OTHER)
        result = self.reconcile()
        self.assertEqual(result['state'], 'checks_required')
        self.assertNotIn('revision', result)
        self.check_new()
        approval = self.reconcile()['revision']
        self.check_new(review.OTHER, 'blocked')
        self.reconcile('--confirm-replacement', '--revision', approval, error='checks_required')
        self.check_new()
        self.assertEqual(self.reconcile()['state'], 'checks_required')
        self.check_new(review.OTHER)
        self.reconcile('--confirm-replacement', '--revision', approval, error='revision_conflict')
        self.now += 901
        self.reconcile(error='sync_required')
        self.assertNotIn('receipt', self.cli('--follow-up')['rows'][0])

    def test_reject_old_or_duplicate_addresses_and_wrong_revisions(self):
        submitted = self.submit()
        self.choose(submitted, 2)
        self.reconcile(error='sync_required')
        self.refresh(change=dict(password='synthetic-rotation'))
        self.reconcile(error='original_present')
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.reconcile(error='address_not_new')
        self.choose(submitted)
        entry = self.match['replacement']
        entry['revision'] = 2
        self.reconcile(error='revision_conflict')
        entry['revision'] = 1
        self.conn.execute('UPDATE accesses SET endpoint_id=(SELECT endpoint_id FROM accesses WHERE id=?) '
                          'WHERE id=?', (entry['id'], self.ids[1]))
        self.reconcile(error='ambiguous_address')
        self.conn.execute('DELETE FROM provider_link WHERE access_id=?', (entry['id'],))
        self.reconcile(error='ownership_conflict')

    def test_legacy_or_unavailable_account_does_not_authorize_a_match(self):
        submitted = self.submit()
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.choose(submitted)
        self.check_new()
        self.conn.execute("UPDATE personal SET status='delete_pending' WHERE id=?", (self.match['replacement']['id'],))
        self.reconcile(error='entry_unavailable')
        self.conn.execute("UPDATE provider_account SET failure='provider_reduced'")
        self.reconcile(error='account_unavailable')
        self.conn.execute("UPDATE provider_account SET failure='',ref=?", ('sec_' + '0' * 32,))
        self.reconcile(error='account_changed')
        self.conn.execute('DROP TABLE provider_replacement_baseline')
        self.reconcile(error='missing_context')
        self.assertEqual(self.cli('--follow-up')['used'], 1)

    def test_two_new_identities_require_an_exact_choice_and_cannot_share_a_receipt(self):
        first = self.submit()
        second = self.decide(first, number=2)
        self.now += 60
        items = [fixture.row(i, host=f'11.22.33.{i}') for i in (3, 4, 90, 91)]
        self.account.pages.append(fixture.page(*items))
        vault = self.account.vault
        with patch.object(vault, 'get', type(vault).get.__get__(vault)):
            self.account.call('refresh')
        self.choose(first)
        self.check_new()
        preview = self.reconcile()
        self.assertEqual((preview['added_addresses'], preview['removed_addresses'], preview['identity']), (2, 2, 'new'))
        self.choose(first, 91)
        self.check_new()
        self.reconcile('--confirm-replacement', '--revision', preview['revision'], error='revision_conflict')
        self.choose(first)
        self.reconcile('--confirm-replacement', '--revision', preview['revision'])
        self.choose(second)
        self.reconcile(error='already_matched')
        for table in ('baseline', 'receipt'):
            saved = str([tuple(row) for row in self.conn.execute('SELECT * FROM provider_replacement_' + table)])
            self.account.redacted(saved)
            for marker in ('acc_', 'sec_', '11.22.', 'owned.invalid', 'private-path', review.PROFILE):
                self.assertNotIn(marker, saved)

    def test_no_mixed_modes_or_extra_fields(self):
        self.choose(self.submit(), 2)
        for extra in (('--policy', str(self.file)), ('--confirm-replacement',), ('--revision', '0' * 64),
                      ('--record', 'submitted'), ('--plan-id', '1'), ('--webshare-preview',), ('--item', '2'),
                      ('--list-periods',), ('--reconcile', str(self.file)),
                      ('--confirm-replacement', '--confirm-replacement', '--revision', '0' * 64)):
            self.reconcile(*extra, error='invalid_arguments')
        self.match['replacement']['revision'] = True
        self.reconcile(error='invalid_policy')
        self.match['replacement']['revision'] = 1
        self.match['password'] = fixture.PASSWORD
        self.reconcile(error='invalid_policy')
        self.assertEqual(len(self.account.requests), 1)
