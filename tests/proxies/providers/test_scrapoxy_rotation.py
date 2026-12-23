"""Rotate a single matching private account from an offline, synthetic export."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import sync as provider_sync
from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.web.test_quick_start_browser import QuickStartFixture


REFRESH = migration.NEXT.replace('other-sample', 'beta-updated-sample')


class PasswordUpdate(unittest.TestCase):
    setUp = migration.LocalImport.setUp
    post = migration.LocalImport.post

    def prepare(self, storage='session'):
        first = self.post('preview', text=migration.FIRST)['ticket']
        self.post('import', ticket=first, storage=storage, confirm=True)
        request = dict(ticket=self.post('preview', text=REFRESH)['ticket'], storage=storage)
        review = self.post('compare', **request, include_lines=True)
        self.assertEqual(review['changed_lines'], [2, 3])
        return dict(request, comparison=review['comparison'], line=2, confirm=True)

    def test_selected_revision_only_then_add_new(self):
        request = self.prepare()
        selected = self.desk.handle('scrapoxy-selection', {k: v for k, v in request.items() if k != 'confirm'})
        key = selected['id']
        self.desk.handle('update', dict(ids=[key], provider='Scrapoxy', note='Keep', limit_mb=42))
        self.desk._db['session'].execute(
            "UPDATE personal SET status='passed',checked_at=42,latency_ms=1,country='US' WHERE id=?", (key,))
        before = {item['id']: item for item in self.desk.listing()['items']}
        self.assertEqual(self.post('rotate', **request), dict(changed=1, line=2))
        expected = before[key]
        expected.update(revision=expected['revision'] + 1, status='unchecked', checked_at=None,
                        latency_ms=None, country=None)
        after = {item['id']: item for item in self.desk.listing()['items']}
        history = after[key].pop('history')
        expected.pop('history')
        self.assertEqual((history['revision'], history['checks_7d']), (expected['revision'], 0))
        self.assertEqual(after, before)
        for line in (2, 3):
            self.assertEqual(self.post('rotate', 409, **dict(request, line=line))['code'], 'preview_expired')
        plan = dict(ticket=request['ticket'], storage='session')
        review = self.post('compare', **plan, include_lines=True)
        self.assertEqual((review['changed_lines'], review['unchanged'], review['missing']), ([3], 1, 1))
        self.post('rotate', 409, **dict(request, comparison=review['comparison']))
        result = self.post('import', **plan, comparison=review['comparison'], confirm=True, include_batch=True)
        self.assertEqual(self.desk.handle('scrapoxy-selection', dict(batch=result['batch']))['lines'], [4])
        self.assertEqual(self.desk.listing()['summary']['total'], 4)
        self.assertIsNone(self.desk.worker)
        self.assertIsNone(self.desk.listener)

    def test_strict_scope_and_changed_owner(self):
        request = self.prepare()
        before = self.desk.listing()['items']
        for field in ('confirm', 'line', 'comparison'):
            self.post('rotate', 400, **{k: v for k, v in request.items() if k != field})
        for payload in (dict(line=True), dict(line=0), dict(password='other-sample'), dict(delete=True),
                        dict(ids=[before[0]['id']]), dict(include_batch=True)):
            self.post('rotate', 400, **dict(request, **payload))
        for payload in (dict(line=4), dict(line=5), dict(confirm=1), dict(confirm=False),
                        dict(comparison='0' * 64), dict(ticket='0' * 64)):
            self.post('rotate', 409, **dict(request, **payload))
        with patch.object(provider_sync, 'linked', return_value={r['id']: ('US', 'Demo') for r in before}):
            self.assertEqual(self.post('rotate', 409, **request)['code'], 'provider_conflict')
        self.assertEqual(self.desk.listing()['items'], before)
        self.desk.handle('update', dict(ids=[r['id'] for r in before], provider='Manual'))
        self.assertEqual(self.post('rotate', 409, **request)['code'], 'preview_expired')
        proof = self.post('compare', ticket=request['ticket'], storage='session')['comparison']
        self.post('rotate', 409, **dict(request, comparison=proof))
        self.assertEqual([r['revision'] for r in self.desk.listing()['items']], [r['revision'] for r in before])

    def test_expired_review_and_failed_rotation_never_report_success(self):
        request = self.prepare()
        before = self.desk.listing()['items']
        with patch.object(self.desk, 'rotate', return_value=dict(failed=['acc_private'], changed=[])):
            self.assertEqual(self.post('rotate', 409, **request)['code'], 'unavailable')
        ticket, _, entries = self.desk.ticket
        self.desk.ticket = ticket, 0, entries
        self.assertEqual(self.post('rotate', 409, **request)['code'], 'preview_expired')
        self.assertEqual(self.desk.listing()['items'], before)

    def test_duplicate_saved_identity_cannot_pick_an_arbitrary_account(self):
        request = self.prepare()
        store = self.desk._store('session')
        endpoint = store.conn.execute("SELECT id FROM endpoints WHERE canonical='https://edge.invalid:8443'").fetchone()[0]
        duplicate = store.create(endpoint, 'https', username='example-alpha', password='second-sample')
        store.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,?,'Manual','','',0)",
                           (duplicate.id, duplicate.access_revision))
        before = self.desk.listing()['items']
        self.assertEqual(self.post('rotate', 409, **request)['code'], 'ambiguous_access')
        self.assertEqual(self.desk.listing()['items'], before)

    def test_file_round_trip_and_wrong_destination(self):
        phrase = 'fictional-test-passphrase'
        self.desk.handle('vault-create', dict(password=phrase, confirm=True))
        request = self.prepare('file')
        self.post('rotate', 409, **dict(request, storage='session'))
        self.post('rotate', **dict(request, line=3))
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=phrase))
        self.post('rotate', 409, **request)
        plan = dict(ticket=self.post('preview', text=REFRESH)['ticket'], storage='file')
        self.assertEqual(self.post('compare', **plan, include_lines=True)['changed_lines'], [2])


class DesktopUpdate(QuickStartFixture):
    def test_change_without_additions_confirm_one_record(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        for contents in (migration.FIRST, '\n'.join(REFRESH.splitlines()[:3])):
            card.locator('input[type=file]').set_input_files(
                dict(name='private.csv', mimeType='text/csv', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()
            card.locator('select').first.select_option('session')
            if contents == migration.FIRST:
                card.get_by_role('checkbox').check()
                self.page.once('dialog', lambda d: d.accept())
                card.get_by_role('button', name='Import to My proxies').click()
                expect(card.locator('p[role=status]')).to_contain_text('Added 3')
        change = card.get_by_role('button', name='Replace password from file')
        expect(change).to_be_disabled()
        expect(card.get_by_role('button', name='Import to My proxies')).to_be_disabled()
        line = card.get_by_label('File record with a different password')
        line.select_option('3')
        before = self.app.personal.listing()['items']
        self.page.once('dialog', lambda d: d.dismiss())
        change.click()
        self.assertEqual(self.app.personal.listing()['items'], before)
        card.get_by_role('button', name='Select in My proxies').click()
        personal = self.page.locator('#personal-proxies')
        expect(personal).to_contain_text('Scrapoxy record 3 is selected')
        messages, sent = [], []
        self.page.once('dialog', lambda d: (messages.append(d.message), d.accept()))
        self.page.on('request', lambda req: sent.append(req.post_data) if req.url.endswith('/api/scrapoxy-import') else None)
        change.click()
        expect(card).to_contain_text('Line 3 · Passwords changed 1')
        expect(card.locator('.imp-counters[role=status] b')).to_have_text(['0', '1', '1', '1', '0'])
        expect(line.locator('option')).to_have_text(['—', '2'])
        expect(change).to_be_disabled()
        expect(personal).not_to_contain_text('Scrapoxy record 3 is selected')
        self.assertIn('This session only', messages[0])
        self.assertIn('different password 3', messages[0])
        self.assertFalse(any(value in ''.join(sent + messages + [card.inner_text()]) for value in migration.PRIVATE))
        self.assertIsNone(self.app.personal.worker)
        self.assertIsNone(self.app.personal.listener)
