"""Reconcile withdrawn personal accounts from fictional, offline Scrapoxy lists."""
from dataclasses import replace
from datetime import date, timedelta
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import sync as provider_sync
from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.web.test_quick_start_browser import QuickStartFixture


FRESH = 'https://example-alpha:original-sample@edge.invalid:8443'
PHRASE = 'fictional-test-passphrase'
FUTURE = (date.today() + timedelta(days=30)).isoformat()


class Withdrawn(unittest.TestCase):
    setUp = migration.LocalImport.setUp
    post = migration.LocalImport.post

    def setup_store(self, storage='session'):
        self.storage = storage
        first = self.post('preview', text=migration.FIRST)['ticket']
        self.post('import', ticket=first, storage=storage, confirm=True)
        self.store = self.desk._store(storage)
        self.conn = self.store.conn
        self.original = self.desk.listing()['items']
        self.key = self.original[1]['id']
        self.desk.handle('update', dict(ids=[self.key], provider='Scrapoxy', note='West',
                                        expires=FUTURE, limit_mb=77))

    def choices(self, text=FRESH):
        scope = dict(ticket=self.post('preview', text=text)['ticket'], storage=self.storage)
        scope['comparison'] = self.post('compare', **scope)['comparison']
        response = self.server.client.post('/api/personal/scrapoxy-selection', json=dict(scope, inventory=True))
        self.assertEqual(response.status_code, 200)
        for value in ('example-', '-sample', 'acc_', 'sec_'):
            self.assertNotIn(value, response.text)
        self.scope = scope
        return response.json()['choices']

    def choose_west(self, text=FRESH, action='pause-missing'):
        choice, = [c for c in self.choices(text) if c['note'] == 'West']
        self.assertEqual(choice['action'], action)
        return dict(self.scope, approval=choice['approval'], confirm=True)

    def test_exact_choice_reversible_old_expiry_survives_write_and_reopen(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.setup_store('file')
        self.conn.execute("UPDATE personal SET status='passed',checked_at=42,latency_ms=1,country='US'")
        self.desk._save_file()
        request = self.choose_west()
        with patch.object(self.store.vault, 'save', side_effect=OSError('secret-sample')):
            self.assertEqual(self.post('pause-missing', 409, **request)['code'], 'vault_write')
        self.assertIsNone(self.desk._file)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        before = self.desk.listing()['items']
        self.assertEqual(before[1]['expires'], FUTURE)
        request = self.choose_west()
        self.assertEqual(self.post('pause-missing', **request), dict(changed=1))
        self.post('pause-missing', 409, **request)
        self.desk.handle('vault-lock', {})
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        after = self.desk.listing()['items']
        self.assertEqual(after[::2], before[::2])
        self.assertEqual(after[1]['status'], 'expired')
        self.assertIsNone(after[1]['checked_at'])
        self.assertLess(after[1]['days_left'], 0)
        # Reappearing in a new inventory must never reactivate a paused account automatically.
        restore = self.choose_west(migration.FIRST, 'restore-expiry')
        self.assertEqual(self.desk.listing()['items'], after)
        self.post('restore-expiry', **restore)
        restored = self.desk.listing()['items'][1]
        self.assertEqual((restored['status'], restored['expires'], restored['note'], restored['limit_mb']),
                         ('unchecked', FUTURE, 'West', 77))
        self.assertEqual(self.choices(migration.FIRST), [])
        self.assertIsNone(self.desk.listener)
        self.assertIsNone(self.desk.worker)

    def test_strict_confirmation_busy_managed_stale_metadata_and_vault_change(self):
        self.setup_store('system')
        request = self.choose_west()
        before = self.desk.listing()['items']
        for fields in (dict(confirm=1), dict(confirm=False), dict(storage='file'),
                       dict(approval='f'*64), dict(comparison='e'*64)):
            self.post('pause-missing', 409, **dict(request, **fields))
        self.post('pause-missing', 400, **dict(request, ids=[self.key]))
        self.post('restore-expiry', 409, **request)
        with patch.object(provider_sync, 'linked', return_value={self.key: ('US', 'Example')}):
            self.post('pause-missing', 409, **request)
        with patch.object(self.desk.sync, 'busy', True):
            self.assertEqual(self.post('pause-missing', 409, **request)['code'], 'busy')
        read = self.store.vault.get
        selected = self.store.require(self.key).secret_ref
        with patch.object(self.store.vault, 'get', side_effect=lambda ref:
                          replace(read(ref), password='new-sample') if ref == selected else read(ref)):
            self.assertEqual(self.post('pause-missing', 409, **request)['code'], 'preview_expired')
        self.assertEqual(before, self.desk.listing()['items'])
        self.conn.execute("UPDATE personal SET note='East' WHERE id=?", (self.key,))
        self.assertEqual(self.post('pause-missing', 409, **request)['code'], 'preview_expired')
        self.assertEqual(self.desk.listing()['items'][1]['expires'], FUTURE)

    def test_no_guessing_duplicate_labels_no_manual_records_or_expired_accounts(self):
        self.setup_store()
        self.conn.execute("UPDATE personal SET note=''")
        self.conn.execute("UPDATE personal SET provider='Manual' WHERE id=?", (self.original[2]['id'],))
        self.assertEqual(self.choices(), [])
        self.conn.execute("UPDATE personal SET note='West',expires='2020-01-01' WHERE id=?", (self.key,))
        self.assertEqual(self.choices(), [])
        self.conn.execute("UPDATE personal SET expires='' WHERE id=?", (self.key,))
        request = self.choose_west()
        self.post('pause-missing', **request)
        restore = self.choose_west(action='restore-expiry')
        self.desk.handle('update', dict(ids=[self.key], provider='Scrapoxy', note='West', expires=FUTURE))
        self.post('restore-expiry', 409, **restore)
        self.assertFalse(list(self.conn.execute('SELECT * FROM scrapoxy_paused')))
        self.assertEqual(self.desk.listing()['items'][1]['expires'], FUTURE)


class DesktopWithdrawal(QuickStartFixture):
    def test_cancel_pause_and_restore(self):
        from playwright.sync_api import expect

        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')
        card.get_by_role('button', name='Import my exported list').click()

        def open_list(contents):
            card.locator('input[type=file]').set_input_files(
                dict(name='private.csv', mimeType='text/csv', buffer=contents.encode()))
            card.get_by_role('button', name='Review records').click()
            card.locator('select').first.select_option('session')

        open_list(migration.FIRST)
        card.get_by_label('I am authorized to use all these accounts.').check()
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Import to My proxies').click()
        expect(card.locator('p[role=status]')).to_contain_text('Added 3')
        before = self.app.personal.listing()['items']
        open_list(migration.NEXT)
        show = card.get_by_role('button', name='Show missing and paused accounts')
        expect(show).to_be_visible()
        expect(card).not_to_contain_text('old.invalid')
        show.click()
        pause = card.get_by_role('button', name='Pause missing account')
        messages = []
        self.page.once('dialog', lambda d: (messages.append(d.message), d.dismiss()))
        pause.click()
        self.assertEqual(self.app.personal.listing()['items'], before)
        self.assertIn('old.invalid', messages[0])
        self.assertIn('This session only', messages[0])
        self.assertNotIn('example-', card.inner_text())
        self.page.once('dialog', lambda d: d.accept())
        pause.click()
        expect(card.locator('p[role=status]')).to_contain_text('Account paused')
        self.assertEqual(self.app.personal.listing()['items'][2]['status'], 'expired')
        open_list(migration.NEXT)
        show.click()
        self.page.once('dialog', lambda d: d.accept())
        card.get_by_role('button', name='Restore previous expiry').click()
        expect(card.locator('p[role=status]')).to_contain_text('Previous expiry restored')
        self.assertEqual(before, self.app.personal.listing()['items'])
