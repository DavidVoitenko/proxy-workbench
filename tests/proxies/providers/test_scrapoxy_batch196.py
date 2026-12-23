"""One exact password replacement approval, synthetic accounts and loopback only."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.proxies.providers import sync as provider_sync
from proxy_workbench.base import secrets as vaults
from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.web.test_quick_start_browser import QuickStartFixture
from tests.proxies.providers.test_scrapoxy_rotation import REFRESH


FIRST = migration.FIRST + '\nhttps://example-gamma:old-sample@edge.invalid:8443'
NEXT = REFRESH + '\nhttp,new.invalid,8080,,'
PHRASE = 'fictional-test-passphrase'


class BatchRotation(unittest.TestCase):
    setUp = migration.LocalImport.setUp
    post = migration.LocalImport.post

    def prepare(self, storage='session'):
        first = self.post('preview', text=FIRST)['ticket']
        self.post('import', ticket=first, storage=storage, confirm=True)
        self.store = self.desk._store(storage)
        self.store.conn.execute("UPDATE personal SET note='Keep',limit_mb=42,status='passed',checked_at=1")
        plan = dict(storage=storage, ticket=self.post('preview', text=NEXT)['ticket'])
        comparison = self.post('compare', **plan, include_lines=True)
        self.assertEqual(comparison['changed_lines'], [2, 3, 4])
        self.scope = dict(plan, comparison=comparison['comparison'])
        self.ids = {n: self.desk.handle('scrapoxy-selection', dict(self.scope, line=n))['id'] for n in (2, 3, 4)}
        review = self.post('review-rotation', **self.scope, lines=[2, 4])
        self.assertEqual(set(review), {'lines', 'rotation'})
        self.assertEqual(review['lines'], [2, 4])
        return dict(self.scope, **review, confirm=True)

    def state(self):
        vault = self.store.vault
        return (self.desk.listing()['items'], {ref: (vault.state(ref), vault.get(ref)) for ref in vault.refs()})

    def test_exact_subset_keeps_other_accounts_and_can_import_afterwards(self):
        request = self.prepare('system')
        before, _ = self.state()
        self.assertEqual(self.post('rotate-batch', **request), dict(changed=2, lines=[2, 4]))
        self.post('rotate-batch', 409, **request)
        after, stored = self.state()
        self.assertEqual(len(stored), 3)
        for previous, row in zip(before, after, strict=True):
            if row['id'] in (self.ids[2], self.ids[4]):
                previous.update(status='unchecked', checked_at=None, revision=2)
                previous.pop('history')
                self.assertEqual(row.pop('history')['revision'], 2)
            self.assertEqual(row, previous)
        plan = dict(storage='system', ticket=request['ticket'])
        fresh = self.post('compare', **plan, include_lines=True)
        self.assertEqual((fresh['changed_lines'], fresh['unchanged'], fresh['new']), ([3], 2, 1))
        self.assertEqual(self.post('import', **plan, comparison=fresh['comparison'], confirm=True),
                         dict(added=1, skipped=3))
        self.assertIsNone(self.desk.worker)
        self.assertIsNone(self.desk.listener)

    def test_invalid_forged_and_expired_scope(self):
        request = self.prepare()
        before = self.state()
        for lines in ([], [True, 4], [2, 2], [2, '4'], [2, 0], {}, None):
            self.post('review-rotation', 400, **self.scope, lines=lines)
            self.post('rotate-batch', 400, **dict(request, lines=lines))
        for lines in ([2, 5], [2, 6], [1]):
            self.post('review-rotation', 409, **self.scope, lines=lines)
        for key in ('rotation', 'lines', 'comparison', 'confirm'):
            self.post('rotate-batch', 400, **{k: v for k, v in request.items() if k != key})
        for extra in (dict(ids=list(self.ids.values())), dict(password='other-sample'), dict(line=2)):
            self.post('rotate-batch', 400, **request, **extra)
        for changes in (dict(lines=[2, 3]), dict(lines=[2]), dict(lines=[2, 3, 4]), dict(lines=[4, 2]),
                        dict(confirm=False), dict(confirm=1), dict(ticket='0'*64), dict(storage='system'),
                        dict(comparison='0'*64), dict(rotation='0'*64)):
            self.post('rotate-batch', 409, **dict(request, **changes))
        self.assertFalse(self.desk.path.exists())
        token, _, entries = self.desk.ticket
        self.desk.ticket = token, 0, entries
        self.post('rotate-batch', 409, **request)
        self.assertEqual(self.state(), before)

    def test_refuse_changed_owner_saved_metadata_and_keychain(self):
        request = self.prepare()
        before = self.state()
        with patch.object(provider_sync, 'linked', return_value={self.ids[4]: ('US', 'Demo')}):
            self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'provider_conflict')
        listener = SimpleNamespace(access_id=self.ids[4], accounted_bytes=0, total_bytes=lambda: 0)
        with patch.object(self.desk, 'listener', listener):
            self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'disconnect_first')
        with patch.object(self.desk.sync, 'busy', True):
            self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'busy')
        self.assertEqual(self.state(), before)
        self.store.conn.execute("UPDATE personal SET note='Different' WHERE id=?", (self.ids[4],))
        self.post('rotate-batch', 409, **request)
        self.store.conn.execute("UPDATE personal SET note='Keep' WHERE id=?", (self.ids[4],))
        ref = self.store.require(self.ids[4]).secret_ref
        self.store.vault.stage(ref, vaults.SecretPayload('example-gamma', 'outside-sample',
                                                       vaults.make_verifier('outside-sample')))
        self.store.vault.mark_ready(ref)
        before = self.state()
        self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'preview_expired')
        self.assertEqual(self.state(), before)

    def test_ambiguous_second_record_blocks_entire_batch(self):
        request = self.prepare()
        endpoint = self.store.require(self.ids[4]).endpoint_id
        duplicate = self.store.create(endpoint, 'https', username='example-gamma', password='extra-sample')
        self.store.conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) "
                                "VALUES(?,1,'Manual','','',0)", (duplicate.id,))
        before = self.state()
        self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'ambiguous_access')
        self.assertEqual(self.state(), before)

    def test_keychain_or_database_failure_after_first_write_rolls_back_both(self):
        request = self.prepare('system')
        before = self.state()
        ready = self.store.vault.mark_ready
        calls = []

        def fail_second(ref):
            calls.append(ref)
            ready(ref)
            if len(calls) == 2:
                raise vaults.SecretVaultLocked('example-sensitive-sample')

        with patch.object(self.store.vault, 'mark_ready', side_effect=fail_second):
            self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'unavailable')
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.state(), before)
        self.store.conn.execute("""CREATE TRIGGER reject_second BEFORE UPDATE ON personal
            WHEN (SELECT count(*) FROM personal WHERE revision=2)=1
            BEGIN SELECT RAISE(ABORT,'example-sensitive-sample'); END""")
        self.post('rotate-batch', 409, **request)
        self.assertEqual(self.state(), before)
        self.assertFalse(self.store.conn.in_transaction)
        self.assertFalse(list(self.store.conn.execute('SELECT * FROM provider_cleanup')))

    def test_external_keychain_edit_while_staging_keeps_both_original_bindings(self):
        request = self.prepare('system')
        items, original = self.state()
        vault = self.store.vault
        ref = self.store.require(self.ids[2]).secret_ref
        ready = vault.mark_ready
        changed = vaults.SecretPayload('example-alpha', 'outside-sample', vaults.make_verifier('outside-sample'))

        def external_edit(staged):
            ready(staged)
            vault.stage(ref, changed)
            ready(ref)

        with patch.object(vault, 'mark_ready', side_effect=external_edit):
            self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'preview_expired')
        original[ref] = (vaults.STATE_READY, changed)
        self.assertEqual(self.state(), (items, original))

    def test_encrypted_save_failure_and_reopen(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        request = self.prepare('file')
        with patch.object(self.store.vault, 'save', side_effect=OSError('example-sensitive-sample')):
            self.assertEqual(self.post('rotate-batch', 409, **request)['code'], 'vault_write')
        self.assertIsNone(self.desk._file)
        for expected in ([2, 3, 4], [3]):
            self.desk.handle('vault-unlock', dict(password=PHRASE))
            scope = dict(storage='file', ticket=self.post('preview', text=NEXT)['ticket'])
            comparison = self.post('compare', **scope, include_lines=True)
            self.assertEqual(comparison['changed_lines'], expected)
            if len(expected) > 1:
                scope.update(comparison=comparison['comparison'])
                review = self.post('review-rotation', **scope, lines=[2, 4])
                self.post('rotate-batch', **scope, **review, confirm=True)
            self.desk.handle('vault-lock', {})


class DesktopBatch(QuickStartFixture):
    def test_cancel_then_confirm_exact_selection_once(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()
        for contents in (FIRST, NEXT):
            card.locator('input[type=file]').set_input_files(
                dict(name='private.csv', mimeType='text/csv', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()
            card.locator('select').first.select_option('session')
            if contents == FIRST:
                card.get_by_role('checkbox').check()
                self.page.once('dialog', lambda d: d.accept())
                card.get_by_role('button', name='Import to My proxies').click()
                expect(card.locator('p[role=status]')).to_contain_text('Added 4')
        change = card.get_by_role('button', name='Replace selected passwords from file')
        expect(change).to_be_disabled()
        card.get_by_role('checkbox', name='All', exact=True).check()
        card.get_by_label('Line 3', exact=True).uncheck()
        before = self.app.personal.listing()['items']
        messages, sent = [], []
        self.page.on('request', lambda req: sent.append(req.post_data) if req.url.endswith('/api/scrapoxy-import') else None)
        self.page.once('dialog', lambda d: (messages.append(d.message), d.dismiss()))
        change.click()
        expect(change).to_be_enabled()
        self.assertEqual(self.app.personal.listing()['items'], before)
        self.page.once('dialog', lambda d: (messages.append(d.message), d.accept()))
        change.click()
        expect(card).to_contain_text('Line 2, 4 · Passwords changed 2')
        expect(card.locator('.imp-counters[role=status] b')).to_have_text(['1', '2', '1', '1', '0'])
        expect(card.get_by_label('File record with a different password').locator('option')).to_have_text(['—', '3'])
        self.assertEqual(len(messages), 2)
        for message in messages:
            self.assertIn('This session only', message)
            self.assertIn('Selected: 2', message)
            self.assertIn('Line 2, 4', message)
        self.assertFalse(any(value in ''.join(sent + messages + [card.inner_text()]) for value in migration.PRIVATE))
        self.assertIsNone(self.app.personal.worker)
        self.assertIsNone(self.app.personal.listener)
