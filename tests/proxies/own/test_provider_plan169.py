"""Offline checks for provider comparison on a populated private desk."""
from contextlib import closing
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from tests.proxies.providers import test_provider_lists as fixture
from tests.proxies.providers.test_provider_lists import cheap
from tests.proxies.own.test_provider_sync import page, row


class ProviderPlanTests(unittest.TestCase):
    def setUp(self):
        self.account = fixture.ProviderListTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.desk = self.account.desk
        self.vault = self.account.vault

    def refresh(self, *rows):
        self.account.pages.append(list(rows))
        return self.account.call('refresh')

    def test_unchanged_refresh_batches_reads_and_visits_each_managed_secret_once(self):
        rows = [cheap(i) for i in range(1, 20)]
        self.account.connect(rows)
        conn = self.desk._db['system']
        refs = {ref for ref, in conn.execute('SELECT secret_ref FROM accesses')}
        self.account.connect(page(row(1)), source='webshare')
        conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 8)
        statements, reads = [], []
        original = provider_sync._plan

        def observe(store, *args):
            conn.set_trace_callback(statements.append)
            try:
                with patch.object(self.vault, 'get', wraps=self.vault.get) as get:
                    result = original(store, *args)
                    reads.extend(call.args[0] for call in get.call_args_list)
                    return result
            finally:
                conn.set_trace_callback(None)

        changes = conn.total_changes
        with patch.object(provider_sync, '_plan', observe):
            report = self.refresh(*reversed(rows))
        self.assertEqual(report['unchanged'], len(rows))
        self.assertEqual(conn.total_changes - changes, 1)
        self.assertCountEqual(reads, refs)
        # One ownership query and three batches at the reduced SQLite limit.
        self.assertLessEqual(len(statements), 4)

    def test_moved_missing_and_colliding_entries_are_included_in_review(self):
        self.account.connect([cheap(1), cheap(2), cheap(3)])
        self.account.connect(page(dict(row(1), port=8004, username='shared')), source='webshare')
        preview = self.desk.handle('preview', dict(text='11.22.33.44:8005:mine:synthetic'))
        self.desk.handle('import', dict(ticket=preview['ticket'], storage='system'))
        before = self.account.records()
        review = self.refresh(cheap(1, host='11.22.33.45'), cheap(2),
                              cheap(4, login='shared'), cheap(5, login='mine'))
        self.assertTrue(review['review'])
        self.assertEqual([review[k] for k in ('changed', 'unchanged', 'removed', 'skipped')], [1, 1, 1, 2])
        self.assertEqual(self.account.records(), before)
        self.account.call('apply', ticket=review['ticket'], confirm=True)
        after = self.account.records()
        self.assertCountEqual([item['proxy'] for item in after],
                              ['http://11.22.33.45:8001', 'http://11.22.33.44:8002',
                               'http://11.22.33.44:8004', 'http://11.22.33.44:8005'])
        self.assertEqual(self.account.call('status', 'webshare')['count'], 1)

    def test_another_writer_can_edit_during_a_vault_read_and_invalidates_the_plan(self):
        rows = [cheap(1), cheap(2), cheap(3)]
        self.account.connect(rows)
        conn = self.desk._db['system']
        refs = {ref for ref, in conn.execute('SELECT secret_ref FROM accesses')}
        read = self.vault.get

        def edit_once(ref):
            if ref in refs:
                refs.clear()
                with closing(sqlite3.connect(self.desk.path, timeout=.2)) as writer, writer:
                    writer.execute("UPDATE personal SET note='manual edit'")
            return read(ref)

        with patch.object(self.vault, 'get', edit_once):
            with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
                self.refresh(*rows)
        self.assertEqual([item['note'] for item in self.account.records()], ['manual edit'] * 3)

    def test_same_address_never_bypasses_status_or_revision_checks(self):
        self.account.connect([cheap(1)])
        conn = self.desk._db['system']
        ref, = conn.execute('SELECT secret_ref FROM accesses').fetchone()
        payload = self.vault.get(ref)
        conn.execute("UPDATE personal SET status='delete_pending'")
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            self.refresh(cheap(1))
        conn.execute("UPDATE personal SET status='unchecked', revision=revision+1")
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            self.refresh(cheap(1))
        conn.execute("UPDATE personal SET revision=revision-1")
        self.vault.stage(ref, replace(payload, revision=payload.revision + 1))
        self.vault.mark_ready(ref)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_conflict$'):
            self.refresh(cheap(1))
        self.assertEqual(self.account.call('status')['count'], 1)
