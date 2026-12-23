"""One private Scrapoxy handoff, exercised only with synthetic local data."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.own import test_migration172 as migration
from tests.proxies.own.test_provider_limits import TARGET, PASSED
from tests.web.test_quick_start_browser import QuickStartFixture
from tests.desktop.updates.test_scrapoxy_reimport import FIRST, NEXT, PRIVATE


FRESH = NEXT + '\nhttp,another.invalid,8080,,'


class CheckImported(unittest.TestCase):
    setUp = migration.MigrationSelection.setUp
    post = migration.MigrationSelection.post
    select = migration.MigrationSelection.select

    def add(self, text, storage='session'):
        plan = dict(ticket=self.post('preview', text=text)['ticket'], storage=storage)
        proof = self.post('compare', **plan)['comparison']
        return self.post('import', **plan, comparison=proof, confirm=True, include_batch=True)

    def check(self, batch, lines, status=400, **changes):
        request = dict(scrapoxy_batch=batch, lines=lines, confirm=True, target=TARGET)
        request.update(changes)
        response = self.server.client.post('/api/personal/check', json=request)
        self.assertEqual(response.status_code, status)
        self.assertFalse(any(value in response.text for value in PRIVATE))
        return response.json()

    def test_exact_inserted_lines_and_one_use_consent(self):
        self.add(FRESH, 'system')
        self.add(FIRST)
        older = {row['id']: row for row in self.desk.listing()['items']}
        result = self.add(FRESH)
        self.assertEqual((result['added'], result['skipped']), (2, 2))
        token = result['batch']
        self.assertEqual(self.select(dict(batch=token)), dict(lines=[4, 6], storage='session'))
        for lines in ([], [True], [2], [3], [4, 4], [4, 5]):
            self.assertEqual(self.check(token, lines)['code'], 'invalid_selection')
        self.assertEqual(self.check(token, [4], confirm=1)['code'], 'confirmation_required')
        self.assertEqual(self.check(token, [4], ids=list(older))['code'], 'invalid_request')
        self.assertEqual(self.check(token, [4], target='http://localhost/')['code'], 'invalid_target')
        self.assertEqual(self.check('0' * 64, [4])['code'], 'scrapoxy_stale')
        self.assertIsNone(self.desk.worker)
        with patch.object(personal_check, 'check_one', return_value=PASSED) as probe:
            self.assertEqual(self.check(token, [4], 200), dict(started=True))
            self.desk.worker.join(5)
            probe.assert_awaited_once()
            self.assertEqual(self.check(token, [6])['code'], 'scrapoxy_stale')
            report = dict(checked=1, total=1, skipped=0, passed=1, running=False, error=None)
            self.assertEqual(self.select(dict(batch=token)), report)
            rows = {row['id']: row for row in self.desk.listing()['items']}
            self.assertEqual({key: rows[key] for key in older}, older)
            new = {row['proxy']: row for key, row in rows.items() if key not in older}
            self.assertEqual(new['https://edge.invalid:8443']['status'], 'passed')
            other = new['http://another.invalid:8080']
            self.assertEqual(other['status'], 'unchecked')
            self.desk.handle('check', dict(ids=[other['id']], target=TARGET))
            self.desk.worker.join(5)
            self.assertEqual(self.select(dict(batch=token)), report)
        self.assertIsNone(self.desk.listener)
        self.assertEqual(self.add(FRESH), dict(added=0, skipped=4))
        self.select(dict(batch=token), 400)

    def test_expired_or_replaced_revision_refuses_whole_selection(self):
        token = self.add(FIRST)['batch']
        with patch.object(self.desk.scrapoxy_batch, 'deadline', 0):
            self.assertEqual(self.check(token, [1])['code'], 'scrapoxy_stale')
        row = next(item for item in self.desk.listing()['items'] if item['auth'])
        self.desk.handle('rotate', dict(ids=[row['id']], password='replacement-sample'))
        self.assertEqual(self.check(token, [1, 2, 3])['code'], 'scrapoxy_stale')
        self.assertIsNone(self.desk.worker)


class DesktopBatch(QuickStartFixture):
    def test_import_review_cancel_then_check(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        for contents in (FIRST, FRESH):
            card.locator('input[type=file]').set_input_files(
                dict(name='list.csv', mimeType='text/csv', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()
            card.locator('select').first.select_option('session')
            card.get_by_role('checkbox').check()
            self.page.once('dialog', lambda dialog: dialog.accept())
            card.get_by_role('button', name='Import to My proxies').click()
            expect(card.get_by_role('button', name='Review new accounts for checking')).to_be_visible()
        card.get_by_role('button', name='Review new accounts for checking').click()
        area = self.page.locator('#personal-proxies')
        expect(area.get_by_role('checkbox')).to_have_count(2)
        expect(area.get_by_label('Line 4')).to_be_checked()
        area.get_by_label('Line 6').uncheck()
        area.locator('input[type=url]').fill(TARGET)
        start = area.get_by_role('button', name='Check selected')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.assertIsNone(self.app.personal.worker)
        with patch.object(personal_check, 'check_one', return_value=PASSED) as probe:
            self.page.once('dialog', lambda dialog: dialog.accept())
            start.click()
            expect(area).to_contain_text('Results for the new Scrapoxy accounts')
            expect(area.locator('.imp-counters b')).to_have_text(['1', '0', '0'])
            probe.assert_awaited_once()
        self.assertFalse(any(value in area.inner_text() for value in PRIVATE))
        self.assertEqual(self.app.personal.listing()['summary']['passed'], 1)
