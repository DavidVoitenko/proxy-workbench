"""Private contents of a real encrypted point, inspected via the offline CLI."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop_database as inventory
from tests.delivery import test_update_preflight_recovery as fixture, test_update321 as comparison


class RecoveryDetails(unittest.TestCase):
    cli = fixture.Recovery.cli

    def prepare(self, version=db.SCHEMA_VERSION):
        case = fixture.Recovery()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        self.home, self.key, self.password = case.home, case.key, case.password
        self.point, self.data, self.database = case.point, case.data, case.database
        if version != db.SCHEMA_VERSION:
            self.database.rename(self.home / 'unused')
            with patch.object(db, 'SCHEMA_VERSION', version), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:version + 1]):
                db.migrate(self.database)
        with closing(db.connect(self.database)) as conn:
            db.create_collection(conn, 'Private title', collection_id='personal-list')
            db.create_collection(conn, 'Archived empty', collection_id='empty-list')
            db.archive_collection(conn, 'empty-list')
            self.endpoint = db.upsert_endpoint(conn, '192.0.2.158:8012')
            db.add_member(conn, 'personal-list', self.endpoint)
            conn.execute("INSERT INTO profiles(id,name,config) VALUES ('my-id','My title','private-config')")
        self.digest = case.create()['recovery_sha256']
        self.assertNotIn(b'private-config', self.point.read_bytes())

    def compare(self, **options):
        def snapshot():
            return {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()}

        before = snapshot()
        with patch.object(db, 'migrate', side_effect=AssertionError('unexpected migration')):
            result = comparison.CompareRecovery.compare(self, **options)
        self.assertEqual(before, snapshot())
        for secret in ('personal-list', 'empty-list', 'Private title', 'Archived empty', 'my-id',
                       'My title', 'private-config', self.endpoint, '192.0.2.', 'new-private', 'manual'):
            self.assertNotIn(secret, json.dumps(result))
        return result

    def test_exact_then_only_unrelated_changes(self):
        self.prepare()
        result = self.compare()
        self.assertEqual(result['code'], 'workspace_matches_recovery', result)
        expected = dict(status='unchanged', profiles=dict(unchanged=1, added=0, changed=0, missing=0),
                        private_collections=dict(unchanged=2, added=0, changed=0, missing=0),
                        private_entries=dict(unchanged=1, added=0, changed=0, missing=0))
        self.assertEqual(result['user_data'], expected)
        with closing(db.connect(self.database)) as conn:
            db.add_member(conn, db.PUBLIC_COLLECTION_ID, self.endpoint)
            conn.execute("UPDATE endpoints SET country='NL'")
            conn.execute('UPDATE collections SET revision=revision+1')
        (self.data / 'denylist.txt').write_text('example.invalid')
        result = self.compare()
        self.assertEqual(result['code'], 'workspace_changed')
        self.assertEqual(result['changed_files'], ['denylist.txt', db.DB_FILENAME])
        self.assertEqual(result['user_data'], expected)

    def test_additive_schema_change_preserves_strict_status_and_reports_additions(self):
        self.prepare(18)
        self.assertEqual(db.migrate(self.database).status, 'migrated')
        with patch.object(db, '_matching_snapshot', side_effect=AssertionError('incompatible full comparison')):
            result = self.compare()
        self.assertEqual((result['data_schema'], result['workspace_schema']), (18, db.SCHEMA_VERSION))
        self.assertEqual(result['code'], 'workspace_changed')
        self.assertEqual(result['user_data']['status'], 'unchanged')
        with closing(db.connect(self.database)) as conn:
            db.create_collection(conn, 'new-private', collection_id='additional')
            db.add_member(conn, 'additional', self.endpoint)
            db.add_member(conn, 'personal-list', db.upsert_endpoint(conn, '192.0.2.159:8012'))
            conn.executemany("INSERT INTO profiles(id,config) VALUES (?, '{}')", [('a',), ('z',)])
        result = self.compare()
        self.assertFalse(result['ok'])
        self.assertEqual(result['next_action'], 'preserve_data_and_restore_separately')
        self.assertEqual(result['user_data'], dict(
            status='additions_only', profiles=dict(unchanged=1, added=2, changed=0, missing=0),
            private_collections=dict(unchanged=2, added=1, changed=0, missing=0),
            private_entries=dict(unchanged=1, added=2, changed=0, missing=0)))

    def test_replacements_at_equal_counts_and_in_place_edits(self):
        self.prepare()
        with closing(db.connect(self.database)) as conn:
            conn.execute("UPDATE profiles SET config='new-private'")
            db.rename_collection(conn, 'personal-list', 'new-private')
            conn.execute("DELETE FROM collections WHERE id='empty-list'")
            db.create_collection(conn, 'New')
            conn.execute("UPDATE endpoints SET canonical='192.0.2.159:8012'")
        details = self.compare()['user_data']
        self.assertEqual(details, dict(
            status='originals_changed', profiles=dict(unchanged=0, added=0, changed=1, missing=0),
            private_collections=dict(unchanged=0, added=1, changed=1, missing=1),
            private_entries=dict(unchanged=0, added=0, changed=1, missing=0)))
        with closing(db.connect(self.database)) as conn:
            conn.execute("UPDATE profiles SET id='other'")
            db.remove_member(conn, 'personal-list', self.endpoint)
            db.add_member(conn, 'personal-list', db.upsert_endpoint(conn, '192.0.2.160:8012'))
        details = self.compare()['user_data']
        self.assertEqual(details['status'], 'originals_changed')
        for category in ('profiles', 'private_entries'):
            self.assertEqual(details[category], dict(unchanged=0, added=1, changed=0, missing=1))

    def test_no_partial_results_after_failure_or_for_unsupported_schema(self):
        self.prepare()
        with patch.object(inventory, 'compare_user_data', side_effect=AssertionError('unexpected comparison')):
            self.assertNotIn('user_data', self.compare(password='incorrect passphrase'))
            self.assertNotIn('user_data', self.compare(digest='00' * 32))
            for version in (db.SCHEMA_VERSION + 1, db.SCHEMA_VERSION - 1):
                with closing(sqlite3.connect(self.database)) as conn:
                    conn.execute(f'PRAGMA user_version={version}')
                result = self.compare()
                self.assertEqual(result['code'], 'workspace_changed')
                self.assertEqual(result['user_data'], {'status': 'unknown'})
        with closing(db.connect(self.database)) as conn:
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION}')
            conn.execute('UPDATE profiles SET revision=0')
        result = self.compare()
        self.assertEqual(result['code'], 'workspace_changed')
        self.assertEqual(result['user_data'], {'status': 'unknown'})

    def test_incomplete_forward_migration_and_late_source_change(self):
        self.prepare(18)
        with closing(sqlite3.connect(self.database)) as conn:
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION}')
        with patch.object(inventory, 'compare_user_data', side_effect=AssertionError('incomplete schema')):
            result = self.compare()
        self.assertEqual(result['code'], 'workspace_changed')
        self.assertEqual(result['user_data'], {'status': 'unknown'})

        with closing(sqlite3.connect(self.database)) as conn:
            conn.execute('PRAGMA user_version=18')
        inspect = inventory.compare_user_data

        def race(*args):
            details = inspect(*args)
            (self.data / 'gui-settings.json').write_bytes(b'{}')
            return details

        with patch.object(inventory, 'compare_user_data', side_effect=race):
            result = comparison.CompareRecovery.compare(self)
        self.assertEqual(result['code'], 'source_changed')
        self.assertNotIn('user_data', result)
