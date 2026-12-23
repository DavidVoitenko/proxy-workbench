"""Desktop matches use the same local transaction and receipt as the owner CLI."""
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import history as personal_history
from tests.proxies.own import (
    test_provider_archive182 as archive, test_provider_sync as fixture, test_provider_ui171 as ui,
)


def prepare(case):
    case.client = case.server.client
    preview = ui.ProviderUI.post(case, dict(action='preview', policy=case.policy))
    saved = ui.ProviderUI.post(case, dict(action='record', policy=case.policy, item=1, decision='submitted',
                                           revision=preview['revision'], confirm=True))
    desk = case.server.app.personal
    # Simulate one list refresh with an in-memory provider. All other operations
    # must work with a locked vault and without making another request.
    account = fixture.ProviderTests()
    account.desk, account.requests = desk, []
    account.pages = [fixture.page(*(fixture.row(i, host=f'11.22.33.{90 if i == 1 else i}') for i in range(1, 5)))]
    desk.sync.transport = httpx.MockTransport(account.response)
    case.addCleanup(lambda: case.assertEqual(len(account.requests), 1))
    vault = desk._factory()
    with patch.object(vault, 'get', type(vault).get.__get__(vault)):
        account.call('refresh')
    row, = [r for r in account.listing() if '11.22.33.90:' in r['proxy']]
    case.match = dict(schema='provider-replacement-match/1', source='webshare', code=saved['recorded']['code'],
                      replacement=dict(id=row['id'], revision=row['revision']))


def record_pass(case):
    entry = case.match['replacement']
    case.assertTrue(personal_history.record(case.conn, entry['id'], entry['revision'], ui.TARGET,
                                             'passed', 15, time.time()))


class ReplacementDesktop(unittest.TestCase):
    def setUp(self):
        ui.ProviderUI.setUp(self)
        prepare(self)
        self.preview = dict(action='reconcile', match=self.match)
        self.archive = dict(action='archive', **archive.period(self.policy))

    def post(self, payload, error=None):
        response = self.client.post(ui.ROUTE, json=payload)
        self.assertEqual(response.status_code, 400 if error else 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('acc_', 'sec_', '11.22.', 'owned.invalid', 'private-path', str(self.home),
                       fixture.PASSWORD, fixture.USER, fixture.TOKEN, 'address_key', 'entry_key'):
            self.assertNotIn(marker, response.text)
        result = response.json()
        if error:
            self.assertEqual(result['code'], error)
        else:
            self.assertEqual(result['provider_changes'], 0)
        return result

    def test_preview_and_local_receipt_are_separate_and_do_not_spend_a_slot(self):
        before = self.post(self.archive)
        unverified = self.post(self.preview)
        self.assertEqual(unverified['state'], 'checks_required')
        self.assertNotIn('revision', unverified)
        record_pass(self)
        original = self.server.app.personal.path.read_bytes()
        preview = self.post(self.preview)
        self.assertEqual(self.server.app.personal.path.read_bytes(), original)
        self.assertTrue(preview['dry_run'])
        self.assertEqual((preview['state'], preview['identity']), ('confirmation_required', 'retained'))
        approval = dict(action='confirm-replacement', match=self.match, revision=preview['revision'], confirm=True)
        record_pass(self)
        self.post(approval, 'revision_conflict')
        self.assertNotIn('receipt', self.post(self.archive)['rows'][0])
        approval.update(revision=self.post(self.preview)['revision'])
        saved = self.post(approval)
        self.assertEqual(saved['state'], 'operator_matched')
        self.assertFalse(saved['provider_confirmed'])
        self.post(approval, 'already_matched')
        for report in (self.post(self.archive), self.post(dict(action='follow-up', policy=self.policy))):
            for key in ('limit', 'used', 'remaining', 'counts'):
                self.assertEqual(report[key], before[key])
            row, = report['rows']
            self.assertEqual(row['state'], 'missing')
            self.assertEqual(row['receipt']['matched_at'], saved['matched_at'])
            self.assertFalse(row['receipt']['provider_confirmed'])

    def test_reject_mixed_actions_extra_fields_and_wrong_source_or_revision(self):
        record_pass(self)
        approval = dict(action='confirm-replacement', match=self.match,
                        revision=self.post(self.preview)['revision'], confirm=True)
        self.assertEqual(self.client.post(ui.ROUTE, json=approval, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        for key in approval:
            self.post({k: v for k, v in approval.items() if k != key}, 'invalid_request')
        for change in (dict(confirm=1), dict(confirm=False), dict(action='reconcile'), dict(revision=None),
                       dict(path=str(self.home)), dict(plan_id='1'), dict(policy=self.policy)):
            self.post(dict(approval, **change), 'invalid_request')
        self.post(dict(self.preview, confirm=True), 'invalid_request')
        entry = self.match['replacement']
        for change, reason in ((dict(source='proxycheap'), 'request_not_found'),
                               (dict(address='11.22.33.90'), 'invalid_policy'),
                               (dict(replacement=dict(entry, revision=True)), 'invalid_policy'),
                               (dict(replacement=dict(entry, revision=entry['revision'] + 1)), 'revision_conflict')):
            self.post(dict(approval, match=dict(self.match, **change)), reason)
        self.conn.execute("UPDATE provider_account SET ref=?", ('sec_' + '0' * 32,))
        self.post(approval, 'account_changed')
        self.assertNotIn('receipt', self.post(self.archive)['rows'][0])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class ReplacementBrowser(unittest.TestCase):
    def test_match_from_request_history_edit_cancel_confirm_and_reread(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.policy = ui.seed(self)
        prepare(self)
        area = self.page.locator('#personal-proxies')
        requests = []
        self.page.on('request', lambda req: requests.append(req.post_data_json) if req.url.endswith(ui.ROUTE) else None)

        def button(name):
            return area.get_by_role('button', name=name, exact=True)

        for name in ('Review replacements', 'Request history', 'Check saved list', 'Match new entry'):
            button(name).click()
        entry = area.get_by_role('combobox', name='New entry')
        preview, save = button('Preview match'), button('Save local match')
        expect(preview).to_be_disabled()
        option = 'http://11.22.33.90:8500 · revision 1'
        entry.select_option(label=option)
        preview.click()
        expect(area).to_contain_text('repeat the checks')
        expect(save).to_have_count(0)
        record_pass(self)
        preview.click()
        expect(save).to_be_visible()
        entry.select_option(label='http://11.22.33.2:8500 · revision 1')
        expect(save).to_have_count(0)
        entry.select_option(label=option)
        with self.page.expect_response('**' + ui.ROUTE) as response:
            preview.click()
        self.assertEqual(requests[-1], dict(action='reconcile', match=self.match))
        dialogs = []

        def cancel(dialog):
            dialogs.append(dialog.message)
            dialog.dismiss()

        self.page.once('dialog', cancel)
        save.click()
        for marker in ('Webshare', self.match['code'], '11.22.33.90', 'revision 1'):
            self.assertIn(marker, dialogs[0])
        self.assertEqual(requests[-1]['action'], 'reconcile')
        self.page.once('dialog', lambda dialog: dialog.accept())
        save.click()
        expect(area).to_contain_text('Matched locally')
        self.assertEqual(requests[-2], dict(action='confirm-replacement', match=self.match, confirm=True,
                                             revision=response.value.json()['revision']))
        self.assertEqual(requests[-1], dict(action='archive', **archive.period(self.policy)))
        expect(area).to_contain_text('Remaining 1')
        expect(button('Match new entry')).to_have_count(0)
        expect(area).not_to_contain_text('11.22.')
        self.assertNotIn('11.22.', str(requests))
