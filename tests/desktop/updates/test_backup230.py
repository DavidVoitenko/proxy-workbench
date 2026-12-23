"""Desktop's local content check. Only inert handoff fixtures and synthetic SQLite data."""
from contextlib import closing
import hashlib
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop_database as database
from tests.desktop.updates import test_restart225 as fixture


class RestartContents(unittest.TestCase):
    prepare = fixture.WorkspaceRestart.prepare
    restart = fixture.WorkspaceRestart.restart
    approve = fixture.WorkspaceRestart.approve
    status = fixture.WorkspaceRestart.status
    secrets = fixture.WorkspaceRestart.secrets

    def test_swap_at_same_count_and_with_extra_members(self):
        self.approve()
        with closing(db.connect(self.db)) as conn:
            original = db.endpoint_id(self.secrets[2])
            other = db.upsert_endpoint(conn, '192.0.2.230:8100')
            conn.execute('UPDATE membership SET endpoint_id=? WHERE endpoint_id=?', (other, original))
            self.status('changed')
            db.add_member(conn, self.secrets[1], db.upsert_endpoint(conn, '192.0.2.231:8100'))
            db.add_member(conn, 'empty', original)
            self.status('changed')
            conn.execute('UPDATE membership SET endpoint_id=? WHERE endpoint_id=?', (original, other))
            conn.execute("UPDATE collections SET revision=revision+1 WHERE id=?", (self.secrets[1],))
            self.status('ready')
            conn.execute("UPDATE endpoints SET canonical='192.0.2.235:8100' WHERE id=?", (original,))
            self.status('changed')

    def test_profile_edit_under_original_revision_and_receipt_integrity(self):
        self.approve()
        baseline = self.original['database_v1']
        for modified in (dict(baseline, rows={}), dict(baseline, format='unknown'),
                         {k: v for k, v in baseline.items() if k != 'format'}):
            self.path.write_text(json.dumps(dict(self.original, database_v1=modified)))
            self.status('unavailable')
        self.path.write_text(json.dumps(self.original))
        with closing(db.connect(self.db)) as conn:
            conn.execute("UPDATE profiles SET config='{}'")
            self.status('changed')

    def test_count_only_receipt_retains_loss_detection_but_cannot_confirm_contents(self):
        self.approve()
        salt = self.original['recovery_sha256']

        def key(text):
            return hashlib.sha256(bytes.fromhex(salt) + text.encode()).hexdigest()

        rows = {key('profile:1:' + self.secrets[0]): 0, key('collection:' + self.secrets[1]): 1,
                key('collection:empty'): 0}
        raw = json.dumps([salt, db.SCHEMA_VERSION, rows], sort_keys=True, separators=(',', ':')).encode()
        old = dict(schema=db.SCHEMA_VERSION, rows=rows, sha256=hashlib.sha256(raw).hexdigest())
        self.path.write_text(json.dumps(dict(self.original, database_v1=old)))
        self.status('legacy')
        with closing(db.connect(self.db)) as conn:
            conn.execute("DELETE FROM membership")
            self.status('changed')


class ContentSnapshot(unittest.TestCase):
    digest = '2f' * 32

    def setUp(self):
        self.conn = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        self.migrate(0, 19)
        db.create_collection(self.conn, 'Личный список', collection_id='mine', now=1)
        self.conn.execute("INSERT INTO profiles(id, name, config) VALUES ('p', 'My profile', '{}')")

    def migrate(self, start, end):
        context = db._MigrationContext(now=1)
        for migration in db.MIGRATIONS[start:end + 1]:
            migration.apply(self.conn, context)
        self.conn.execute(f'PRAGMA user_version={end}')

    def receipt(self):
        return dict(database_v1=database.snapshot(self.conn.serialize(), self.digest),
                    recovery_sha256=self.digest)

    def test_original_fields_after_migration_and_archived_members(self):
        conn = self.conn
        db.add_member(conn, 'mine', db.upsert_endpoint(conn, '192.0.2.1:8080'), now=2)
        db.archive_collection(conn, 'mine')
        saved = self.receipt()
        self.migrate(20, db.SCHEMA_VERSION)
        conn.execute("UPDATE endpoints SET country='US'")
        self.assertEqual(database._compare(conn, saved), 'ready')
        for table, update in [('membership', "origin='import'"), ('membership', 'added_at=3'),
                              ('collections', "name='replacement'"), ('collections', 'archived_at=NULL'),
                              ('profiles', "name='replacement'"), ('profiles', 'is_default=1'),
                              ('profiles', "parent_id='other'"), ('profiles', 'archived_at=4'),
                              ('profiles', "digest='other'"), ('profiles', 'created_at=0')]:
            with self.subTest(update=update):
                conn.execute('BEGIN')
                conn.execute(f'UPDATE {table} SET {update}')
                self.assertEqual(database._compare(conn, saved), 'changed')
                conn.rollback()

    def test_large_list_reordered_additions_and_scoped_fingerprints(self):
        conn = self.conn
        self.migrate(20, db.SCHEMA_VERSION)
        size = 20000
        conn.execute('BEGIN')
        conn.executemany('INSERT INTO endpoints(id,canonical) VALUES (?,?)',
                         ((f'e-{n}', f'192.0.2.2:{1000 + n}') for n in range(size)))
        conn.execute("INSERT INTO membership SELECT 'mine',id,2,'manual' FROM endpoints ORDER BY id DESC")
        conn.commit()
        saved = self.receipt()
        raw = json.dumps(saved)
        self.assertLess(len(raw), size * 12)
        for secret in ('My profile', '"mine"', 'e-19999', '192.0.2.2:', '"manual"'):
            self.assertNotIn(secret, raw)
        self.assertNotEqual(database.snapshot(conn.serialize(), '42' * 32)['rows'], saved['database_v1']['rows'])
        conn.execute("DELETE FROM membership")
        conn.execute("INSERT INTO membership SELECT 'mine',id,2,'manual' FROM endpoints ORDER BY id")
        self.assertEqual(self.receipt(), saved)
        for eid in ('a', 'e-50-extra', 'z'):
            conn.execute("INSERT INTO endpoints(id,canonical) VALUES (?,?)", (eid, 'new-' + eid))
            db.add_member(conn, 'mine', eid)
        self.assertEqual(database._compare(conn, saved), 'ready')
        conn.execute("DELETE FROM membership WHERE endpoint_id='e-9999'")
        self.assertEqual(database._compare(conn, saved), 'changed')
        with patch.object(database.records, 'MAX_MANIFEST_BYTES', 1024):
            with self.assertRaisesRegex(database.check.Refusal, 'receipt_too_large'):
                self.receipt()

    def test_short_selector_collision_does_not_certify_changed_content(self):
        first = b'a' * 32
        second = b'a' * 31 + b'b'
        saved = database._pack(iter([first]), 1024)
        self.assertFalse(database._preserved(iter([second]), saved))
