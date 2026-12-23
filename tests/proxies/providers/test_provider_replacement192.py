"""One Webshare change applied in a verified refresh. Loopback and mock transport only."""
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import replacement as provider_replacement
from tests.proxies.own import test_provider_sync as fixture, test_provider_ui171 as ui
from tests.proxies.own import test_replacement_desktop185 as desktop, test_replacement_receipt184 as receipt


class SuggestionDesktop(unittest.TestCase):
    setUp = desktop.ReplacementDesktop.setUp
    post = desktop.ReplacementDesktop.post

    def test_find_accept_and_recheck_without_disclosing_a_private_selector(self):
        entry = self.match['replacement']
        other = self.policy['static'][1]
        locate = dict(action='locate', source='webshare', code=self.match['code'], entries=[other, entry])
        for extra in (dict(source='proxyseller'), dict(confirm=True), dict(entries=[entry, entry]),
                      dict(entries=[dict(entry, revision=True)]), dict(path=str(self.home))):
            self.post(dict(locate, **extra), 'invalid_request')
        self.post(dict(locate, entries=[other]), 'revision_conflict')
        report = self.post(locate)
        self.assertEqual((report['item'], report['state'], report['identity']), (2, 'checks_required', 'retained'))
        self.assertNotIn('revision', report)
        desktop.record_pass(self)
        preview = self.post(dict(locate, entries=[entry, other]))
        self.assertEqual(preview['item'], 1)
        self.assertFalse(preview['provider_confirmed'])
        approve = dict(action='confirm-suggestion', confirm=True, revision=preview['revision'], match=self.match)
        self.post(dict(approve, confirm=False), 'invalid_request')
        self.post(dict(approve, match=dict(self.match, replacement=other)), 'revision_conflict')
        self.post(dict(approve, action='confirm-replacement'), 'revision_conflict')
        desktop.record_pass(self)
        self.post(approve, 'revision_conflict')
        approve.update(revision=self.post(locate)['revision'])
        self.assertEqual(self.post(approve)['state'], 'operator_matched')
        self.post(approve, 'already_matched')
        saved = self.post(locate)
        self.assertEqual((saved['state'], saved['replacement']), ('operator_matched', 'unverified'))
        self.assertNotIn('revision', saved)
        desktop.record_pass(self)
        self.assertEqual(self.post(locate)['replacement'], 'fresh_pass')
        self.assertEqual(self.post(self.archive)['used'], 1)
        self.conn.execute('UPDATE provider_link SET row_key=? WHERE access_id=?', ('d' * 64, entry['id']))
        self.post(locate, 'identity_conflict')
        self.conn.execute("UPDATE provider_account SET failure='provider_unavailable'")
        self.post(locate, 'account_unavailable')

    def test_changed_identity_or_connection_never_redirects_an_offer(self):
        locate = dict(action='locate', source='webshare', code=self.match['code'], entries=[self.match['replacement']])
        self.conn.execute('UPDATE provider_link SET row_key=? WHERE access_id=?',
                          ('e' * 64, self.match['replacement']['id']))
        self.post(locate, 'identity_conflict')
        self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0' * 32,))
        self.post(locate, 'account_changed')


class AppliedSync(unittest.TestCase):
    setUp = receipt.ReplacementReceipt.setUp
    cli = receipt.ReplacementReceipt.cli
    decide = receipt.ReplacementReceipt.decide
    submit = receipt.ReplacementReceipt.submit
    series = receipt.ReplacementReceipt.series
    event = receipt.ReplacementReceipt.event

    def locate(self, submission):
        entries = [dict(id=row['id'], revision=row['revision']) for row in self.account.listing()]
        return provider_replacement.desktop(self.home, dict(action='locate', source='webshare',
                                             code=submission['recorded']['code'], entries=entries))

    def refresh(self, *pages, action='refresh', **options):
        self.now += 60
        self.account.pages.extend(pages)
        vault = self.account.vault
        with patch.object(vault, 'get', type(vault).get.__get__(vault)):
            return self.account.call(action, **options)

    @staticmethod
    def new_rows(*numbers):
        return [fixture.row(i, host=f'11.22.33.{i}') for i in numbers]

    def test_partial_pages_and_pending_review_cannot_create_a_match(self):
        submission = self.submit()
        first = fixture.page(*self.new_rows(90, 2), count=4, more='next')
        last = fixture.page(*self.new_rows(3, 4), count=4)
        with self.assertRaisesRegex(personal.PersonalError, 'provider_unavailable'):
            self.refresh(first, httpx.ConnectTimeout('offline'))
        with self.assertRaisesRegex(personal.PersonalError, 'no_suggestion'):
            self.locate(submission)
        preview = self.refresh(last, first)
        self.assertTrue(preview['review'])
        with self.assertRaisesRegex(personal.PersonalError, 'no_suggestion'):
            self.locate(submission)
        self.refresh(action='apply', ticket=preview['ticket'], confirm=True)
        self.assertEqual(self.locate(submission)['identity'], 'new')
        self.refresh(fixture.page(*self.new_rows(4, 3, 90, 2)))
        self.assertEqual(self.locate(submission)['state'], 'checks_required')
        self.refresh(fixture.page(*self.new_rows(4, 3, 90, 91)))
        with self.assertRaisesRegex(personal.PersonalError, 'identity_conflict'):
            self.locate(submission)

    def test_local_deletion_and_a_later_addition_do_not_form_a_pair(self):
        submission = self.submit()
        self.conn.execute('DELETE FROM personal WHERE id=?', (self.ids[0],))
        self.refresh(fixture.page(*self.new_rows(90, 2, 3, 4)))
        with self.assertRaisesRegex(personal.PersonalError, 'no_suggestion'):
            self.locate(submission)

    def test_multiple_changes_do_not_become_a_pair_after_a_later_refresh(self):
        submission = self.submit()
        self.refresh(fixture.page(*self.new_rows(90, 91, 3, 4)))
        self.refresh(fixture.page(*self.new_rows(90, 2, 3, 4)))
        with self.assertRaisesRegex(personal.PersonalError, 'no_suggestion'):
            self.locate(submission)

    def test_invalid_provider_record_must_not_look_like_a_new_id(self):
        submission = self.submit()
        self.refresh(fixture.page(*self.new_rows(90, 2, 3, 4), dict(id='entry-1', valid=False)))
        with self.assertRaisesRegex(personal.PersonalError, 'no_suggestion'):
            self.locate(submission)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class SuggestionBrowser(unittest.TestCase):
    def test_find_select_save_and_review_in_request_history(self):
        from playwright.sync_api import expect
        from proxy_workbench.proxies.own import check as personal_check
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.policy = ui.seed(self)
        desktop.prepare(self)
        area = self.page.locator('#personal-proxies')
        requests = []
        self.page.on('request', lambda req: requests.append(req.post_data_json) if req.url.endswith(ui.ROUTE) else None)

        def click(*names):
            for name in names:
                area.get_by_role('button', name=name, exact=True).click()

        history = ('Review replacements', 'Request history', 'Check saved list', 'Find synced entry')
        click(*history)
        expect(area).to_contain_text('http://11.22.33.90:8500')
        expect(area).to_contain_text('repeat the checks')
        click('Select in My proxies')
        expect(area.locator('tbody tr:has(input:checked)')).to_have_count(1)
        expect(area.locator('tbody tr:has(input:checked)')).to_contain_text('11.22.33.90')
        probe = self.enterContext(patch.object(personal_check, 'check_one',
                                               return_value=('passed', 4, None, 'passed', 12, None)))

        def check_selected():
            area.get_by_label('Site to check', exact=True).fill(ui.TARGET)
            with self.page.expect_response('**/api/personal/check') as response:
                click('Check selected')
            self.assertEqual(response.value.request.post_data_json['ids'], [self.match['replacement']['id']])
            expect(area.get_by_role('button', name='Check selected', exact=True)).to_be_enabled()

        check_selected()
        click(*history)
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        click('Save local match')
        self.assertEqual(requests[-1]['action'], 'locate')
        self.page.once('dialog', lambda dialog: dialog.accept())
        click('Save local match')
        expect(area).to_contain_text('Matched locally')
        self.assertEqual(requests[-2]['action'], 'confirm-suggestion')
        click('Review matched entry')
        expect(area).to_contain_text('No fresh confirmation')
        click('Select in My proxies')
        check_selected()
        self.assertEqual(probe.await_count, 2)
        click(*history[:3], 'Review matched entry')
        expect(area).to_contain_text('Every affected profile passed')
        expect(area).to_contain_text('Remaining 1')
        self.assertNotIn('11.22.', str(requests))
