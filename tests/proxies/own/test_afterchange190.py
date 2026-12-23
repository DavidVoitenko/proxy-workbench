"""Read-only post-match history through the owner CLI and loopback Desktop."""
import json
import os
import time
import unittest

from proxy_workbench.proxies.own import history, recovery as personal_recovery
from tests.proxies.own import test_provider_archive182 as archive
from tests.proxies.providers import test_provider_replacement170 as review
from tests.proxies.own import test_provider_ui171 as ui, test_replacement_desktop185 as desktop
from tests.proxies.own import test_replacement_receipt184 as receipt


EXTRA = 'https://other.invalid/private'
UNSEEN = 'https://unseen.invalid/private'


class AfterChange(unittest.TestCase):
    setUp = receipt.ReplacementReceipt.setUp
    cli = receipt.ReplacementReceipt.cli
    read = receipt.ReplacementReceipt.read
    decide = receipt.ReplacementReceipt.decide
    series = receipt.ReplacementReceipt.series
    event = receipt.ReplacementReceipt.event
    refresh = receipt.ReplacementReceipt.refresh
    choose = receipt.ReplacementReceipt.choose
    reconcile = receipt.ReplacementReceipt.reconcile
    check_new = receipt.ReplacementReceipt.check_new

    def prepare(self, *, legacy=False):
        self.policy['owned_profiles'] = [history.profile_id(t) for t in (review.OTHER, review.TARGET, EXTRA, UNSEEN)]
        self.series()
        self.event(0, 0, 'connect_refused', review.OTHER)
        self.event(3, 5, 'passed', review.OTHER)
        self.event(3, 800, 'passed', EXTRA)
        submission = self.decide(self.cli())
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.choose(submission)
        self.access = self.match['replacement']['id']
        if legacy:
            # Original format kept only the affected digests in lexical order.
            raw, = self.conn.execute('SELECT failed_profiles FROM provider_replacement_context').fetchone()
            original = sorted(key for key, n in json.loads(raw)['profiles'] if n > 0)
            self.conn.execute('UPDATE provider_replacement_context SET failed_profiles=?', (json.dumps(original),))
        self.check_new(review.OTHER)
        self.check_new()
        revision = self.reconcile()['revision']
        self.assertNotIn('after_match', self.cli('--follow-up')['rows'][0])
        self.matched = self.reconcile('--confirm-replacement', '--revision', revision)['matched_at']
        if legacy:
            self.conn.execute('UPDATE provider_replacement_receipt SET revision=?', (revision,))

    def result(self):
        before = self.account.desk.path.read_bytes()
        archived = self.read('--archive', *archive.period(self.policy).values())
        followed = self.cli('--follow-up')
        self.assertEqual(self.account.desk.path.read_bytes(), before)
        for report in (archived, followed):
            self.assertTrue(report['dry_run'])
            self.assertEqual((report['used'], report['remaining']), (1, 1))
            self.assertEqual(report['rows'][0]['receipt']['check_at_match'], 'fresh_pass')
            raw = json.dumps(report)
            for marker in ('://', 'other.invalid', 'unseen.invalid', *self.policy['owned_profiles']):
                self.assertNotIn(marker, raw)
            self.assertNotRegex(raw, r'[0-9a-f]{24,}')
        actual = archived['rows'][0]['after_match']
        self.assertEqual(actual, followed['rows'][0]['after_match'])
        return actual

    def test_strictly_after_match_by_original_profile_and_no_inferred_success(self):
        self.prepare()
        self.assertEqual([p['state'] for p in self.result()['profiles']],
                         ['no_checks', 'no_checks', 'no_checks', 'missing_context'])
        self.check_new(review.OTHER)
        passed = self.now
        self.check_new(review.OTHER, 'connect_refused')
        refused = self.now
        self.check_new()
        self.check_new(EXTRA, 'timeout')
        self.check_new(UNSEEN)
        self.check_new('https://owned.invalid/another?different')
        self.event(1, 0, 'passed', review.OTHER)
        self.policy['owned_profiles'].reverse()
        outcome = self.result()
        self.assertEqual(outcome['numbering'], 'selection')
        rows = outcome['profiles']
        self.assertEqual([(p['profile'], p['before_failures'], p['state']) for p in rows],
                         [(1, 1, 'refused'), (2, 3, 'passed'), (3, 0, 'inconclusive'), (4, 0, 'missing_context')])
        self.assertEqual(rows[0], dict(profile=1, before_failures=1, state='refused', checks=2, passed=1,
                         refusals=1, failures=1, inconclusive=0, first_at=passed, last_at=refused,
                         last_pass_at=passed, last_failure_at=refused, last_result='refused', gaps_over_1h=0))
        self.assertEqual([p['checks'] for p in rows], [2, 1, 1, 0])
        self.assertEqual(len(self.account.requests), 2)

    def test_sync_interruption_freshness_and_gaps_are_independent_of_lifetime_totals(self):
        self.prepare()
        self.check_new()
        self.now += 900
        self.assertEqual(self.result()['profiles'][1]['state'], 'passed')
        self.now += 1
        self.assertEqual(self.result()['profiles'][1]['state'], 'stale')
        self.now += 8 * history.DAY
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.check_new(advance=0)
        row = self.result()['profiles'][1]
        self.assertEqual((row['state'], row['last_result'], row['passed'], row['gaps_over_1h']),
                         ('before_sync', 'passed', 2, 1))
        self.check_new(status='proxy_error')
        self.assertEqual(self.result()['profiles'][1]['state'], 'failed')
        self.check_new()
        self.check_new(status='network_down')
        self.assertEqual(self.result()['profiles'][1]['state'], 'inconclusive')
        self.check_new()
        self.assertTrue(history.record(self.conn, self.access, 1, review.TARGET, 'proxy_error', 1, self.now + 1))
        self.assertEqual(self.result()['profiles'][1]['state'], 'passed')
        self.now += 1
        self.assertEqual(self.result()['profiles'][1]['state'], 'failed')

    def test_pause_trimmed_ties_and_conflicts_do_not_inherit_a_pass(self):
        self.prepare()
        self.check_new()
        self.check_new(EXTRA)
        salt = b'0' * 16
        self.conn.execute('CREATE TABLE private_check_delay(salt BLOB,site BLOB,retry_at REAL)')
        self.conn.execute('INSERT INTO private_check_delay VALUES(?,?,?)',
                          (salt, personal_recovery._digest(salt, 'site', 'https://owned.invalid'), self.now + 1))
        self.assertEqual([p['state'] for p in self.result()['profiles']][1:3], ['check_cooldown', 'passed'])
        self.now += 1
        cut = self.now - 2
        events = json.loads(self.conn.execute('SELECT events FROM personal_history WHERE id=?',
                                              (self.access,)).fetchone()[0])
        conflict = list(events[-1])
        conflict[3] = 'connect_refused'
        self.conn.execute('UPDATE personal_history SET trimmed_at=?,events=? WHERE id=?',
                          (cut, json.dumps([*events, conflict]), self.access))
        report = self.result()
        self.assertEqual(report['trimmed_at'], cut)
        self.assertEqual([p['state'] for p in report['profiles']][1:3], ['no_checks', 'inconclusive'])
        self.assertEqual(report['profiles'][2]['checks'], 1)
        self.conn.execute('DELETE FROM personal_history WHERE id=?', (self.access,))
        self.assertFalse(any(p['checks'] for p in self.result()['profiles']))

    def test_reconnected_pending_or_changed_access_and_invalid_history_cannot_redirect_results(self):
        self.prepare()
        self.check_new()
        for table, field, value, reason in (
                ('provider_account', 'failure', 'provider_reduced', 'account_unavailable'),
                ('provider_account', 'last_sync', self.now + 1, 'sync_required'),
                ('provider_account', 'ref', 'sec_' + '0' * 32, 'account_changed'),
                ('personal', 'expires', '2010-01-01', 'entry_unavailable'),
                ('personal', 'status', 'delete_pending', 'entry_unavailable'),
                ('provider_link', 'row_key', 'e' * 64, 'identity_conflict'),
                ('accesses', 'secret_ref', 'sec_' + 'f' * 32, 'identity_conflict'),
                ('accesses', 'access_revision', 2, 'entry_unavailable'),
                ('personal_history', 'events', 'secret-invalid-data', 'missing_context')):
            with self.subTest(table=table, field=field):
                where = '' if table == 'provider_account' else ' WHERE ' + (
                    'access_id' if table == 'provider_link' else 'id') + '=?'
                params = (self.access,) if where else ()
                previous, = self.conn.execute(f'SELECT {field} FROM {table}' + where, params).fetchone()
                update = f'UPDATE {table} SET {field}=?' + where
                self.conn.execute(update, (value, *params))
                try:
                    self.assertEqual(self.result(), dict(reason=reason, profiles=[]))
                finally:
                    self.conn.execute(update, (previous, *params))
        self.refresh(change=dict(proxy_address='11.22.33.90', password='synthetic-rotation'))
        new, = [r for r in self.account.listing() if '11.22.33.90:' in r['proxy']]
        self.assertNotEqual(new['id'], self.access)
        self.assertTrue(history.record(self.conn, new['id'], new['revision'], review.TARGET, 'passed', 1, self.now))
        self.assertEqual(self.result(), dict(reason='access_changed', profiles=[]))

    def test_legacy_numbering_survives_reopen_without_fabricated_original_counts(self):
        self.prepare(legacy=True)
        self.check_new()
        self.check_new(review.OTHER, 'connect_refused')
        result = self.result()
        self.assertEqual(result['numbering'], 'log')
        self.assertEqual([p['before_failures'] for p in result['profiles']], [None, None])
        self.assertCountEqual([p['state'] for p in result['profiles']], ['passed', 'refused'])
        self.account.desk.close()
        self.assertEqual(self.result(), result)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class AfterChangeBrowser(unittest.TestCase):
    def test_request_history_reopens_profile_results_offline(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.policy = ui.seed(self)
        control = self.policy['controls'][0]
        self.assertTrue(history.record(self.conn, control['id'], control['revision'], EXTRA, 'passed',
                                       15, time.time() - 900))
        self.policy['owned_profiles'].append(history.profile_id(EXTRA))
        desktop.prepare(self)
        desktop.record_pass(self)
        preview = desktop.ReplacementDesktop.post(self, dict(action='reconcile', match=self.match))
        desktop.ReplacementDesktop.post(self, dict(action='confirm-replacement', match=self.match,
                                                    confirm=True, revision=preview['revision']))
        area = self.page.locator('#personal-proxies')
        calls = []
        self.page.on('request', lambda r: calls.append(r.post_data_json) if r.url.endswith(ui.ROUTE) else None)

        def click(name):
            area.get_by_role('button', name=name, exact=True).click()

        click('Review replacements')
        area.get_by_role('checkbox', name='https://owned.invalid').check()
        expect(area).to_contain_text('#1 · https://owned.invalid')
        click('Request history')
        click('Check saved list')
        panel = area.locator('section').filter(has_text='Checks after matching')
        expect(panel).to_contain_text('No checks after matching')
        desktop.record_pass(self)
        click('Check saved list')
        expect(panel).to_contain_text('Passed 1/1')
        expect(panel.locator('tbody tr').nth(1)).to_contain_text('No checks after matching')
        entry = self.match['replacement']
        self.assertTrue(history.record(self.conn, entry['id'], entry['revision'], ui.TARGET,
                                       'connect_refused', 15, time.time()))
        click('Check saved list')
        expect(panel).to_contain_text('TCP connection refused')
        expect(panel).to_contain_text('Passed 1/2 · Failed 1')
        expect(panel.locator('tbody tr').first).to_contain_text('TCP connection refused')
        expect(panel.locator('tbody tr').nth(1)).to_contain_text('No checks after matching')
        expect(panel).to_contain_text('Last failure')
        expect(area).to_contain_text('Remaining 1')
        self.assertNotRegex(panel.inner_text(), r'://|11\.22\.|owned\.invalid|acc_|sec_|[a-f0-9]{24}')
        self.assertEqual(calls, [dict(action='list-periods')] + [dict(action='archive', **archive.period(self.policy))] * 3)
