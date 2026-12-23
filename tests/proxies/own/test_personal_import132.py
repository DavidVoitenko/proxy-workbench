"""Private imports verify endpoint identity before staging any credentials."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own import desk as personal
from tests.support.offline_guard import offline_network


class PersonalBatchImport(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.store = self.desk._store('session')
        self.conn = self.store.conn

    def apply(self, text):
        plan = self.desk.handle('preview', dict(text=text))
        self.assertEqual(plan['rejected'], 0)
        trace = []
        self.conn.set_trace_callback(trace.append)
        try:
            result = self.desk.handle('import', dict(ticket=plan['ticket'], storage='session'))
        finally:
            self.conn.set_trace_callback(None)
        self.assertNotIn('private-marker', json.dumps([plan, result, trace]))
        return result, trace[trace.index('BEGIN IMMEDIATE') + 1:trace.index('COMMIT')]

    def test_json_and_text_share_one_endpoint_without_rewriting_existing_logins(self):
        rows = [dict(host='edge.invalid', port=8100, protocol='http',
                     username=f'private-marker-{i}', password='private-marker-original') for i in range(12)]
        first, writes = self.apply(json.dumps(rows))
        self.assertEqual(first['added'], len(rows))
        self.assertEqual(sum('INTO ENDPOINTS' in sql.upper() for sql in writes), 1)
        repeated = '\n'.join(f"edge.invalid:8100:{row['username']}:private-marker-new" for row in rows)
        again, statements = self.apply(repeated)
        self.assertEqual((again['skipped'], again['added']), (len(rows), 0))
        self.assertEqual(again['items'], first['items'])
        self.assertFalse(any('INSERT' in sql.upper() for sql in statements))
        for item, row in zip(again['items'], rows):
            with self.store.resolve(item['id']) as access:
                self.assertEqual(access.auth, (row['username'], row['password']))

    def test_bounded_reads_and_writes_with_a_small_sql_variable_limit(self):
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 16)
        lines = '\n'.join(f'edge-{i}.invalid:8123' for i in range(100))
        first, writes = self.apply(lines)
        self.assertEqual(first['added'], 100)
        self.assertLessEqual(len([s for s in writes if 'INTO ENDPOINTS' in s.upper()]), 13)
        repeated, reads = self.apply(lines)
        self.assertEqual((repeated['skipped'], repeated['added']), (100, 0))
        self.assertLessEqual(len(reads), 13)
        self.assertEqual(self.conn.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_reimport_after_deletion_preserves_the_other_login_and_anonymous_access(self):
        text = ('edge.invalid:8100\nedge.invalid:8100:one:private-marker-first\n'
                'edge.invalid:8100:two:private-marker-second\nother.invalid:8100:three:private-marker')
        first, _ = self.apply(text)
        original = [row['id'] for row in first['items']]
        removed = self.store.require(original[1])
        self.assertEqual(self.desk.handle('delete', dict(ids=[removed.id]))['failed'], [])
        self.assertNotIn(removed.secret_ref, self.store.vault.refs())
        paste = text.rsplit('\n', 1)[0].replace('private-marker-first', 'private-marker-replaced')
        with patch.object(self.store.vault, 'get', wraps=self.store.vault.get) as read:
            result, _ = self.apply(paste)
            read.assert_called_once_with(self.store.require(original[2]).secret_ref)
        self.assertEqual((result['added'], result['skipped']), (1, 2))
        ids = [row['id'] for row in result['items']]
        self.assertEqual(ids[:3], [original[0], original[2], original[3]])
        self.assertNotIn(removed.id, ids)
        with self.store.resolve(ids[3]) as access:
            self.assertEqual(access.auth, ('one', 'private-marker-replaced'))

    def test_mismatched_address_aborts_before_vault_staging_and_consumes_ticket(self):
        wrong = db.endpoint_id('http://edge.invalid:8100')
        self.conn.execute('INSERT INTO endpoints VALUES (?, ?)', (wrong, 'http://other.invalid:8100'))
        text = 'first.invalid:8100:user:private-marker\nedge.invalid:8100:user:private-marker'
        ticket = self.desk.handle('preview', dict(text=text))['ticket']
        request = dict(ticket=ticket, storage='session')
        with patch.object(self.store.vault, 'stage', wraps=self.store.vault.stage) as stage:
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_record$'):
                self.desk.handle('import', request)
            self.assertEqual(stage.call_count, 0)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM endpoints').fetchone()[0], 1)
        self.assertFalse(self.conn.execute('SELECT 1 FROM accesses').fetchone())
        self.assertFalse(self.store.vault.refs())
        with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
            self.desk.handle('import', request)
