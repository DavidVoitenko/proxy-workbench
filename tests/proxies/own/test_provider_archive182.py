"""Recorded requests survive removal. Only synthetic accounts and loopback are used."""
from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
import json
import os
import time
import unittest

from proxy_workbench import __main__
from proxy_workbench.proxies.own import history
from tests.proxies.own import test_provider_followup172 as follow, test_provider_ui171 as ui


def period(policy):
    return {key: policy[key] for key in ('source', 'period_start', 'period_end')}


class ArchiveCLI(unittest.TestCase):
    setUp = follow.FollowUpTests.setUp
    cli = follow.FollowUpTests.cli
    decide = follow.FollowUpTests.decide
    submit = follow.FollowUpTests.submit
    series = follow.FollowUpTests.series
    event = follow.FollowUpTests.event
    refresh = follow.FollowUpTests.refresh

    def read(self, *args, error=None):
        output = StringIO()
        with redirect_stdout(output):
            code = __main__.main(['provider-replacement', '--data', str(self.home), *args])
        value = output.getvalue()
        self.account.redacted(value)
        for marker in ('acc_', 'sec_', '11.22.', 'owned.invalid', 'private-path', str(self.home),
                       self.policy['owned_profiles'][0], 'entry_key', 'address_key', 'account_id', 'review'):
            self.assertNotIn(marker, value)
        result = json.loads(value)
        self.assertEqual(code, 2 if error else 0, result)
        self.assertEqual(result.get('error'), error, result)
        self.assertEqual(result['provider_changes'], 0)
        return result

    def test_removed_after_sync_with_no_policy_or_retained_checks(self):
        self.assertEqual(self.read('--list-periods')['periods'], [])
        self.policy.update(limit=3)
        submitted = self.submit()
        ref = submitted['recorded']['code']
        self.assertRegex(ref, '^[a-f0-9]{12}$')
        self.policy.update(prior_used=1)
        self.decide(self.cli(), decision='kept', number=2)
        original = period(self.policy)
        self.now += 8 * history.DAY
        self.refresh(change=dict(proxy_address='11.22.33.90'))
        self.assertNotIn(self.ids[0], [row['id'] for row in self.account.listing()])
        self.policy.update(period_start=str(self.today + timedelta(days=7)),
                           period_end=str(self.today + timedelta(days=14)), prior_used=0)
        self.policy['static'] = self.policy['static'][1:]
        self.series_current_entries()
        self.decide(self.cli())
        self.file.unlink()
        self.conn.execute('DELETE FROM personal_history')
        before = self.account.desk.path.read_bytes()
        periods = self.read('--list-periods')['periods']
        self.assertEqual(periods, [dict(period(self.policy), submitted=1), dict(original, submitted=1)])
        result = self.read('--archive', *original.values())
        self.assertTrue(result['dry_run'])
        self.assertEqual((result['used'], result['remaining']), (2, 1))
        row, = result['rows']
        self.assertEqual((row['code'], row['state'], row['reason'], row['failures']),
                         (ref, 'missing', 'absent_from_local_list', 3))
        self.assertLess(row['recorded_at'], result['last_sync'])
        self.assertEqual(self.read('--archive', *original.values()), result)
        self.assertEqual(self.read('--archive', *period(self.policy).values())['counts']['unknown'], 1)
        self.assertEqual(self.account.desk.path.read_bytes(), before)
        self.assertEqual(len(self.account.requests), 2)

    def series_current_entries(self):
        for age in (1200, 600, 0):
            self.event(1, age, 'proxy_error')
            self.event(3, age + 5, 'passed')

    def test_disconnected_revised_and_legacy_requests_stay_distinct(self):
        self.decide(self.submit(), number=2)
        args = ('--archive', *period(self.policy).values())
        self.assertEqual(self.read(*args)['counts']['unknown'], 2)
        self.refresh(change=dict(password='synthetic-rotation'))
        self.event(1, 0, 'passed')
        result = self.read(*args)
        self.assertCountEqual([row['reason'] for row in result['rows']], ['access_changed', 'fresh_pass'])
        self.assertEqual(len({row['code'] for row in result['rows']}), 2)
        self.conn.execute('DELETE FROM provider_link WHERE access_id=?', (self.ids[1],))
        self.assertIn('incomplete_inventory', [row['reason'] for row in self.read(*args)['rows']])
        self.conn.execute("UPDATE provider_account SET ref=?", ('sec_' + '0' * 32,))
        changed = self.read(*args)
        self.assertIsNone(changed['last_sync'])
        self.assertEqual({row['reason'] for row in changed['rows']}, {'account_changed'})
        self.conn.execute('DELETE FROM provider_account')
        self.assertEqual({row['reason'] for row in self.read(*args)['rows']}, {'account_unavailable'})
        self.conn.execute('DROP TABLE provider_replacement_context')
        self.assertEqual({row['reason'] for row in self.read(*args)['rows']}, {'missing_context'})

    def test_archive_has_no_write_or_online_options(self):
        args = ('--archive', *period(self.policy).values())
        for extra in (('--policy', str(self.file)), ('--record', 'submitted'), ('--webshare-preview',),
                      ('--plan-id', '1'), ('--list-periods',), ('--item', '1'), args):
            self.read(*args, *extra, error='invalid_arguments')
        self.read('--archive', 'webshare', '2026-01-01', '2025-01-01', error='invalid_arguments')
        self.read(*args, error='period_conflict')
        self.read(error='invalid_arguments')


def remove_entry(case):
    case.client = case.server.client
    preview = ui.ProviderUI.post(case, dict(action='preview', policy=case.policy))
    saved = ui.ProviderUI.post(case, dict(action='record', policy=case.policy, item=1, decision='submitted',
                                           revision=preview['revision'], confirm=True))
    # Simulate the resulting local index. No more profiles or controls to select.
    case.conn.execute('DELETE FROM personal WHERE id=?', (case.policy['static'][0]['id'],))
    case.conn.execute('DELETE FROM personal_history')
    case.conn.execute('UPDATE provider_account SET last_sync=?', (time.time(),))
    return saved['recorded']['code']


class ArchiveDesktop(unittest.TestCase):
    setUp = ui.ProviderUI.setUp
    post = ui.ProviderUI.post

    def test_owner_route_reads_only_exact_recorded_periods(self):
        self.assertEqual(self.post(dict(action='list-periods'))['periods'], [])
        code = remove_entry(self)
        self.assertEqual(self.post(dict(action='list-periods'))['periods'], [dict(period(self.policy), submitted=1)])
        payload = dict(action='archive', **period(self.policy))
        row, = self.post(payload)['rows']
        self.assertEqual((row['code'], row['state']), (code, 'missing'))
        self.assertEqual(self.client.post(ui.ROUTE, json=payload, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        self.post(dict(action='list-periods', source='webshare'), 'invalid_request')
        for change in (dict(source=[]), dict(period_end='bad'), dict(confirm=True), dict(decision='submitted'),
                       dict(policy=self.policy), dict(plan_id='1'), dict(path=str(self.home))):
            self.post(dict(payload, **change), 'invalid_request')
        self.post(dict(payload, source='proxycheap'), 'period_conflict')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class ArchiveBrowser(unittest.TestCase):
    def test_history_opens_even_when_review_form_is_unavailable(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.policy = ui.seed(self)
        code = remove_entry(self)
        area = self.page.locator('#personal-proxies')
        area.get_by_role('button', name='Review replacements').click()
        area.get_by_role('button', name='Request history').click()
        expect(area.get_by_label('Provider and period')).to_contain_text(self.policy['period_start'])
        with self.page.expect_response('**' + ui.ROUTE) as reply:
            area.get_by_role('button', name='Check saved list').click()
        self.assertEqual(reply.value.request.post_data_json, dict(action='archive', **period(self.policy)))
        expect(area).to_contain_text(code)
        expect(area).to_contain_text('IP absent from the local list')
        expect(area).not_to_contain_text('11.22.')
