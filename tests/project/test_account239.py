"""Check saved jobs from Desktop using only loopback, a memory vault and mock GETs."""
from contextlib import closing
import os
import sqlite3
import unittest

import httpx

from tests.proxies.providers import test_follow236 as follow
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_archive182 as archive, test_provider_sync as fixture
from tests.proxies.own import test_provider_ui171 as ui
from tests.proxies.providers import test_webshare207 as desktop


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

    def test_archive_rechecks_confirmed_pairs_and_requires_fresh_sync_before_resume(self):
        b = self.batch
        self.assertNotIn('last_batch', self.post(self.history))
        b.ready(2)
        b.queue.extend([b.jobs[3], httpx.ReadTimeout(fixture.TOKEN)])
        self.post(self.request)
        self.server.close()
        b.restart()
        desktop.Actions.start_server(self)
        before = b.account.desk.path.read_bytes()
        restored = self.post(self.history)['last_batch']
        self.assertEqual((restored['matched'], restored['provider_changes']), (1, 0))
        first, second = restored['rows']
        self.assertEqual((first['code'], first['synced_entry']['identity']), (b.codes[2], 'retained'))
        self.assertEqual((second['state'], second['error']), ('verifying', 'submission_pending'))
        b.now += 901
        stale = self.post(self.history)['last_batch']
        self.assertEqual(stale['matched'], 0)
        self.assertEqual([r['error'] for r in stale['rows']], ['sync_required'] * 2)
        self.assertTrue(stale['rows'][0]['provider_confirmed'])
        self.assertEqual(b.account.desk.path.read_bytes(), before)
        self.assertNotIn('last_batch', b.read('--archive', *archive.period(b.policy).values()))
        b.vault.assert_not_called()
        self.assertFalse(b.calls)
        b.sync(2, 3)
        current = self.post(self.history)['last_batch']
        self.assertEqual(current['matched'], 1)
        self.assertEqual(current['rows'][0]['synced_entry']['last_sync'], b.now)
        self.assertEqual(current['rows'][1], second)
        b.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0'*32,))
        changed = self.post(self.history)['last_batch']
        self.assertEqual(changed['matched'], 0)
        self.assertEqual([r['error'] for r in changed['rows']], ['account_changed'] * 2)
        self.assertFalse(b.calls)

    def test_changed_inventory_requires_manual_review_instead_of_resume(self):
        b = self.batch

        def change_inventory():
            b.conn.execute('UPDATE personal SET revision=revision+1')
            return fixture.page(b.pairs[3])

        b.ready(2)
        b.queue.extend([b.jobs[3], change_inventory])
        self.post(self.request, 'inventory_conflict')
        restored = self.post(self.history)['last_batch']
        self.assertEqual(restored['matched'], 0)
        self.assertEqual([r['error'] for r in restored['rows']], ['inventory_conflict'] * 2)

    def test_lost_batch_before_final_commit_can_resume_without_repeating_job_reads(self):
        b = self.batch

        b.conn.execute("""CREATE TRIGGER interrupt_completion BEFORE UPDATE ON provider_webshare_job
            WHEN NEW.state='completed' BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        b.ready(2)
        b.ready(3)
        self.post(self.request, 'unavailable')
        b.conn.execute('DROP TRIGGER interrupt_completion')
        self.server.close()
        b.restart()
        desktop.Actions.start_server(self)
        rows = self.post(self.history)['last_batch']['rows']
        self.assertEqual([r['code'] for r in rows], self.request['codes'])
        self.assertEqual([r['state'] for r in rows], ['verifying'] * 2)
        self.assertEqual([r['error'] for r in rows], ['submission_pending'] * 2)
        b.vault.assert_not_called()
        self.assertFalse(b.calls)
        b.queue.extend(fixture.page(pair) for pair in b.pairs.values())
        self.assertEqual(self.post(self.request)['matched'], 2)
        self.assertEqual(b.calls, [('pair', 2), ('pair', 3)])
        report = self.post(self.history)
        self.assertEqual((report['last_batch']['matched'], report['used']), (2, 2))
        self.assertFalse(any('receipt' in row for row in report['rows']))

    def test_unknown_failed_and_conflicting_jobs_are_never_suggested_for_resume(self):
        b = self.batch
        b.conn.execute("UPDATE provider_webshare_job SET state='unknown',request_id=NULL WHERE request_id=202")
        b.queue.append(dict(b.jobs[3], plan_id=302))
        self.post(self.request)
        rows = self.post(self.history)['last_batch']['rows']
        self.assertEqual([r['error'] for r in rows], ['submission_unknown', 'replacement_unverified'])
        self.assertEqual(b.calls, [('job', 3)])
        self.post(dict(self.request, codes=['0'*12]), 'request_not_found')
        self.assertEqual(self.post(self.history)['last_batch']['rows'], rows)
        b.queue.append(dict(b.jobs[3], state='failed'))
        self.post(dict(self.request, codes=[b.codes[3]]))
        row, = self.post(self.history)['last_batch']['rows']
        self.assertEqual((row['code'], row['error']), (b.codes[3], 'submission_failed'))
        self.assertEqual(b.calls, [('job', 3)] * 2)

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
        restored = self.post(self.history)['last_batch']
        self.assertEqual((restored['matched'], restored['rows'][1]['error']), (1, 'provider_rate'))
        retry_at = b.conn.execute('SELECT retry_at FROM provider_webshare_pause').fetchone()[0]
        self.assertEqual(restored['retry_at'], retry_at)
        self.assertEqual(self.post(self.request), result)
        b.vault.assert_not_called()
        self.assertFalse(b.calls)
        b.now = retry_at + 1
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
    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.batch = saved_jobs(self)
        # Load the same synthetic private log into the disposable browser server.
        with closing(sqlite3.connect(self.server.app.personal.path)) as target:
            self.batch.conn.backup(target)
        self.server.app.personal._factory = lambda: self.batch.account.vault
        self.client = self.server.client

    def test_reopen_selection_offline_in_every_desktop_language(self):
        from playwright.sync_api import expect

        b = self.batch
        b.ready(2)
        b.queue.extend([b.jobs[3], httpx.ReadTimeout(fixture.TOKEN)])
        desktop.Actions.post(self, dict(action='webshare-status-batch', codes=list(b.codes.values()), confirm=True))
        area = self.page.locator('#personal-proxies')
        for locale in 'en ru uk de es fr pt it pl tr zh ja'.split():
            if locale != 'en':
                self.page.locator('#sidebar-lang-toggle').click()
                self.page.locator(f'#lang-menu [data-code={locale}]').click()
            expect(self.page.locator('html')).to_have_attribute('lang', locale)
            for key in ('open', 'archive', 'archiveOpen'):
                name = self.page.evaluate('key => uiLabel("replaceDesk." + key)', key)
                area.get_by_role('button', name=name, exact=True).click()
            expect(area).to_contain_text(b.codes[3])
            expect(area).not_to_contain_text('workspace.replaceDesk')
            if locale != 'en':
                for english in ('Last selection in this period', 'Select unfinished jobs', 'Webshare confirmed the pair.'):
                    expect(area).not_to_contain_text(english)
            if locale == 'ru':
                expect(area).to_contain_text('Последняя выборка за период')
                expect(area).to_contain_text('Webshare подтвердил пару.')
                area.get_by_role('button', name='Выбрать незавершённые задания').click()
                expect(area.get_by_role('row').filter(has_text=b.codes[3]).get_by_role('checkbox')).to_be_checked()
        self.assertEqual(len(b.calls), 4)

    def test_confirm_only_selected_jobs_partial_result_reload_and_find(self):
        from playwright.sync_api import expect

        b = self.batch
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
        expect(area).to_contain_text('Last selection in this period · Matched in the synced list · 1 of 2')
        expect(area.get_by_role('row').filter(has_text=b.codes[2])).to_contain_text('Webshare confirmed the pair.')
        area.get_by_role('button', name='Select unfinished jobs').click()
        expect(picks[0]).not_to_be_checked()
        expect(picks[1]).to_be_checked()
        self.assertEqual(len(b.calls), 4)
        self.assertEqual(requests[-1]['action'], 'archive')
        b.queue.append(fixture.page(b.pairs[3]))
        check.click()
        expect(area).to_contain_text('Matched in the synced list · 1 of 1')
        expect(area.get_by_role('button', name='Select unfinished jobs')).to_have_count(0)
        self.assertEqual(requests[-2]['codes'], [b.codes[3]])
        self.assertEqual(b.calls[4:], [('pair', 3)])
        self.assertNotIn(fixture.TOKEN, area.inner_html() + str(prompts))
        expect(area).not_to_contain_text('11.22.')
        area.get_by_role('row').filter(has_text=b.codes[3]).get_by_role('button', name='Find synced entry').click()
        expect(area).to_contain_text('11.22.33.93:8500')
        expect(area).to_contain_text('Webshare confirmed this IP and port')
        expect(area.get_by_role('button', name='Save local match')).to_have_count(0)
        self.assertFalse(b.queue)
