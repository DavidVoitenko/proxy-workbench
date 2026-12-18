"""Check saved jobs from Desktop using only loopback, a memory vault and mock GETs."""
from contextlib import closing
import os
import sqlite3
import unittest

import httpx

from tests import test_follow236 as follow, test_personal_browser as browser
from tests import test_provider_archive182 as archive, test_provider_sync as fixture
from tests import test_provider_ui171 as ui, test_webshare207 as desktop


def saved_jobs(case):
    batch = follow.FollowBatch()
    case.addCleanup(lambda: case.assertTrue(batch.doCleanups()))
    batch.setUp()
    batch.sync(2, 3)
    batch.vault.reset_mock()
    return batch


class Desktop(unittest.TestCase):
    post = desktop.Actions.post

    def setUp(self):
        self.batch = saved_jobs(self)
        self.home = self.batch.home
        self.http_client = self.batch.original_client
        desktop.Actions.start_server(self)
        self.addCleanup(lambda: self.server.close())
        self.history = dict(action='archive', **archive.period(self.batch.policy))
        self.request = dict(action='webshare-status-batch', codes=list(self.batch.codes.values()), confirm=True)

    def test_strict_selection_and_account_before_any_get(self):
        b = self.batch
        for key in self.request:
            self.post({k: v for k, v in self.request.items() if k != key}, 'invalid_request')
        for extra in (dict(confirm=1), dict(confirm=False), dict(source='webshare'), dict(plan_id='302'),
                      dict(job_id='202'), dict(dry_run=False), dict(approval='a'*64), dict(path='x')):
            self.post(dict(self.request, **extra), 'invalid_request')
        for codes in (None, [], b.codes[2], [True], [{}], ['a'*11], ['A'*12], [b.batch[1]], [b.codes[2]] * 11):
            self.post(dict(self.request, codes=codes), 'invalid_request')
        self.post(dict(self.request, codes=[b.codes[2], '0'*12]), 'request_not_found')
        b.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0'*32,))
        self.post(self.request, 'account_changed')
        b.vault.assert_not_called()
        self.assertFalse(b.calls)

    def test_pause_restart_resume_then_accept_only_one_exact_pair(self):
        b = self.batch
        b.ready(2)
        b.queue.extend([b.jobs[3], httpx.Response(429)])
        result = self.post(self.request)
        self.assertEqual((result['error'], result['matched'], result['provider_changes']), ('batch_incomplete', 1, 0))
        self.assertEqual(result['rows'][1]['error'], 'provider_rate')
        self.server.close()
        b.restart()
        desktop.Actions.start_server(self)
        self.assertEqual(self.post(self.request), result)
        b.vault.assert_not_called()
        self.assertFalse(b.calls)
        b.now = b.conn.execute('SELECT retry_at FROM provider_webshare_pause').fetchone()[0] + 1
        b.sync(2, 3)
        b.queue.append(fixture.page(b.pairs[3]))
        self.assertEqual(self.post(self.request)['matched'], 2)
        self.assertEqual(b.calls, [('pair', 3)])
        history = self.post(self.history)
        self.assertFalse(any('receipt' in row for row in history['rows']))
        self.assertEqual((history['used'], history['remaining']), (2, 0))
        for i in (3, 2):
            b.choose({'recorded': {'code': b.codes[i]}}, suffix=90+i)
            if i == 3:
                wrong = b.match['replacement']
        locate = dict(action='locate', source='webshare', code=b.codes[2], entries=[wrong, b.match['replacement']])
        self.assertEqual(self.post(locate)['state'], 'checks_required')
        b.check_new()
        report = self.post(locate)
        self.assertEqual((report['provider_confirmed'], report['item']), (True, 2))
        approve = dict(action='confirm-suggestion', revision=report['revision'], match=b.match, confirm=True)
        self.post(dict(approve, match=dict(b.match, replacement=wrong)), 'revision_conflict')
        self.assertEqual(self.post(approve)['state'], 'operator_matched')
        self.assertEqual([r['code'] for r in self.post(self.history)['rows'] if 'receipt' in r], [b.codes[2]])
        self.assertEqual(b.calls, [('pair', 3)])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(unittest.TestCase):
    def test_confirm_only_selected_jobs_partial_result_reload_and_find(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        b = saved_jobs(self)
        # Load the same synthetic private log into the disposable browser server.
        with closing(sqlite3.connect(self.server.app.personal.path)) as target:
            b.conn.backup(target)
        self.server.app.personal._factory = lambda: b.account.vault
        area = self.page.locator('#personal-proxies')
        prompts = []
        requests = []
        self.page.on('request', lambda r: requests.append(r.post_data_json) if r.url.endswith(ui.ROUTE) else None)

        def history():
            for name in ('Review replacements', 'Request history', 'Check saved list'):
                area.get_by_role('button', name=name, exact=True).click()

        history()
        check = area.get_by_role('button', name='Check selected Webshare jobs')
        expect(check).to_be_disabled()
        picks = [area.get_by_label('Select request ' + code) for code in b.codes.values()]
        picks[0].check()
        self.page.once('dialog', lambda d: (prompts.append(d.message), d.dismiss()))
        check.click()
        self.assertIn(b.codes[2], prompts[-1])
        self.assertNotIn(b.codes[3], prompts[-1])
        self.assertFalse(b.calls)
        self.assertEqual(requests[-1]['action'], 'archive')
        picks[1].check()
        self.page.on('dialog', lambda d: (prompts.append(d.message), d.accept()))
        b.ready(2)
        b.queue.extend([b.jobs[3], httpx.ReadTimeout(fixture.TOKEN)])
        check.click()
        expect(area).to_contain_text('Matched in the synced list · 1 of 2')
        expect(area).to_contain_text('Still pending or interrupted')
        self.assertEqual(requests[-2], dict(action='webshare-status-batch', codes=list(b.codes.values()), confirm=True))
        self.assertEqual(b.calls, [('job', 2), ('pair', 2), ('job', 3), ('pair', 3)])
        expect(check).to_be_disabled()
        self.page.reload()
        history()
        expect(area).to_contain_text('Webshare · verifying')
        expect(check).to_be_disabled()
        picks[1].check()
        b.queue.append(fixture.page(b.pairs[3]))
        check.click()
        expect(area).to_contain_text('Matched in the synced list · 1 of 1')
        self.assertEqual(requests[-2]['codes'], [b.codes[3]])
        self.assertEqual(b.calls[4:], [('pair', 3)])
        self.assertNotIn(fixture.TOKEN, area.inner_html() + str(prompts))
        expect(area).not_to_contain_text('11.22.')
        area.get_by_role('row').filter(has_text=b.codes[3]).get_by_role('button', name='Find synced entry').click()
        expect(area).to_contain_text('11.22.33.93:8500')
        expect(area).to_contain_text('Webshare confirmed this IP and port')
        expect(area.get_by_role('button', name='Save local match')).to_have_count(0)
        self.assertFalse(b.queue)
