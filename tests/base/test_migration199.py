"""One private reimport approval for additions and selected credential changes."""
import unittest
from unittest.mock import patch

from proxy_workbench.base import secrets as vaults
from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.web.test_quick_start_browser import QuickStartFixture
from tests.proxies.providers.test_scrapoxy_rotation import REFRESH


FRESH = REFRESH + '\nhttp,new.invalid,8080,,'
PHRASE = 'fictional-test-passphrase'


class MixedImport(unittest.TestCase):
    setUp = migration.LocalImport.setUp
    post = migration.LocalImport.post

    def prepare(self, storage='session'):
        first = self.post('preview', text=migration.FIRST)['ticket']
        self.post('import', ticket=first, storage=storage, confirm=True)
        self.store = self.desk._store(storage)
        self.store.conn.execute("UPDATE personal SET note='Keep',limit_mb=42,status='passed',checked_at=1")
        preview = self.post('preview', text=FRESH)
        self.assertEqual(preview['duplicates'], 1)
        plan = dict(storage=storage, ticket=preview['ticket'])
        comparison = self.post('compare', **plan, include_lines=True)
        self.assertEqual((comparison['changed_lines'], comparison['missing'], comparison['new']), ([2, 3], 1, 2))
        self.scope = dict(plan, comparison=comparison['comparison'])
        review = self.post('review-merge', **self.scope, lines=[2])
        self.assertEqual(review['new_lines'], [4, 6])
        return dict(self.scope, **review, confirm=True)

    def state(self):
        vault = self.store.vault
        return (self.desk.listing()['items'], {ref: (vault.state(ref), vault.get(ref)) for ref in vault.refs()})

    def test_exact_subset_keeps_missing_and_hands_off_only_new_rows(self):
        request = self.prepare('system')
        before, _ = self.state()
        selected = self.desk.handle('scrapoxy-selection', dict(self.scope, line=2))['id']
        result = self.post('merge', **request)
        batch = result.pop('batch')
        self.assertEqual(result, dict(added=2, changed=1, skipped=1))
        self.assertEqual(self.desk.handle('scrapoxy-selection', dict(batch=batch)), dict(storage='system', lines=[4, 6]))
        self.post('merge', 409, **request)
        after, saved = self.state()
        self.assertEqual((len(after), len(saved)), (5, 3))
        self.assertEqual([r for r in after[:3] if r['id'] != selected], [r for r in before if r['id'] != selected])
        row = next(r for r in after if r['id'] == selected)
        self.assertEqual((row['revision'], row['note'], row['limit_mb'], row['status']), (2, 'Keep', 42, 'unchecked'))
        review = self.post('compare', ticket=self.post('preview', text=FRESH)['ticket'],
                           storage='system', include_lines=True)
        self.assertEqual((review['changed_lines'], review['new'], review['unchanged']), ([3], 0, 3))
        self.assertFalse(self.desk.running)
        self.assertIsNone(self.desk.listener)

    def test_reject_wrong_action_scope_and_ambiguous_match(self):
        request = self.prepare()
        before = self.state()
        rotation = self.post('review-rotation', **self.scope, lines=[2])
        for changes in (dict(lines=[3]), dict(new_lines=[4]), dict(new_lines=[4, 5]),
                        dict(rotation=rotation['rotation']), dict(confirm=1), dict(storage='system')):
            self.post('merge', 409, **dict(request, **changes))
        self.post('rotate-batch', 409, **{k: v for k, v in request.items() if k != 'new_lines'})
        for lines in ([], [4, 4], [True], ['6']):
            self.post('merge', 400, **dict(request, new_lines=lines))
        self.assertEqual(self.state(), before)
        self.assertFalse(self.desk.path.exists())
        endpoint = self.store.require(before[0][0]['id']).endpoint_id
        duplicate = self.store.create(endpoint, 'https', username='example-beta', password='other-sample')
        self.store.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                                "VALUES(?,1,'Manual','','',0)", (duplicate.id,))
        before = self.state()
        self.assertEqual(self.post('merge', 409, **request)['code'], 'ambiguous_access')
        self.assertEqual(self.state(), before)

    def test_failure_after_switching_revisions_rolls_back_additions_and_passwords(self):
        request = self.prepare('system')
        before = self.state()
        self.store.conn.execute("""CREATE TRIGGER reject_insert BEFORE INSERT ON personal
            WHEN EXISTS (SELECT 1 FROM personal WHERE revision=2)
            BEGIN SELECT RAISE(ABORT,'example-sensitive-sample'); END""")
        self.assertEqual(self.post('merge', 409, **request)['code'], 'unavailable')
        self.assertEqual(self.state(), before)
        self.assertFalse(list(self.store.conn.execute('SELECT * FROM provider_cleanup')))
        self.assertEqual(self.store.conn.execute('SELECT count(*) FROM endpoints').fetchone()[0], 2)
        self.assertFalse(self.store.conn.in_transaction)

    def test_keychain_failure_during_addition_does_not_replace_password(self):
        request = self.prepare('system')
        before = self.state()
        ready = self.store.vault.mark_ready

        def fail_new(ref):
            ready(ref)
            if self.store.vault.get(ref).username == 'example-gamma':
                raise vaults.SecretVaultLocked('example-sensitive-sample')

        with patch.object(self.store.vault, 'mark_ready', side_effect=fail_new):
            self.assertEqual(self.post('merge', 409, **request)['code'], 'unavailable')
        self.assertEqual(self.state(), before)
        self.assertFalse(list(self.store.conn.execute('SELECT * FROM provider_cleanup')))

    def test_file_reopen_after_failure_and_success(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        request = self.prepare('file')
        with patch.object(self.store.vault, 'save', side_effect=OSError('example-sensitive-sample')):
            self.assertEqual(self.post('merge', 409, **request)['code'], 'vault_write')
        self.assertIsNone(self.desk._file)
        for expected in [([2, 3], 2), ([], 0)]:
            self.desk.handle('vault-unlock', dict(password=PHRASE))
            scope = dict(storage='file', ticket=self.post('preview', text=FRESH)['ticket'])
            comparison = self.post('compare', **scope, include_lines=True)
            self.assertEqual((comparison['changed_lines'], comparison['new']), expected)
            if comparison['new']:
                scope.update(comparison=comparison['comparison'])
                review = self.post('review-merge', **scope, lines=[2, 3])
                self.post('merge', **scope, **review, confirm=True)
            self.desk.handle('vault-lock', {})


class DesktopMerge(QuickStartFixture):
    def test_cancel_and_confirm_one_private_import(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        merge = card.get_by_role('button', name='Add new accounts and replace selected passwords')
        for contents in (migration.FIRST, migration.NEXT, FRESH):
            card.locator('input[type=file]').set_input_files(
                dict(name='private.csv', mimeType='text/csv', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()
            card.locator('select').first.select_option('session')
            card.get_by_label('I am authorized to use all these accounts.').check()
            if contents == migration.FIRST:
                self.page.once('dialog', lambda d: d.accept())
                card.get_by_role('button', name='Import to My proxies').click()
                expect(card.locator('p[role=status]')).to_contain_text('Added 3')
            elif contents == migration.NEXT:
                expect(merge).to_be_disabled()
                card.get_by_label('File record with a different password').select_option('2')
                expect(merge).to_be_enabled()
        expect(merge).to_be_disabled()
        card.get_by_label('Line 2', exact=True).check()
        before = self.app.personal.listing()['items']
        messages, sent = [], []
        self.page.on('request', lambda req: sent.append(req.post_data) if req.url.endswith('/api/scrapoxy-import') else None)
        self.page.once('dialog', lambda d: (messages.append(d.message), d.dismiss()))
        merge.click()
        expect(merge).to_be_enabled()
        self.assertEqual(self.app.personal.listing()['items'], before)
        self.page.once('dialog', lambda d: (messages.append(d.message), d.accept()))
        merge.click()
        expect(card.locator('p[role=status]')).to_contain_text('Added 2 · skipped 1 · Passwords changed 1')
        expect(card.get_by_role('button', name='Review new accounts for checking')).to_be_visible()
        self.assertEqual(len(messages), 2)
        for message in messages:
            self.assertIn('This session only', message)
            self.assertIn('Line 4, 6', message)
            self.assertIn('Line 2', message)
        self.assertFalse(any(value in ''.join(sent + messages + [card.inner_text()]) for value in migration.PRIVATE))
        self.assertIsNone(self.app.personal.worker)
        self.assertIsNone(self.app.personal.listener)
