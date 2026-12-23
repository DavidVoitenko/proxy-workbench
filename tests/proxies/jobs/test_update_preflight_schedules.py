"""Schedule evidence from a synthetic recovery point through the offline CLI."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop_database as inventory
from proxy_workbench.proxies.jobs import schedule as scheduler
from tests.delivery import test_update321 as comparison, test_update_preflight_recovery as fixture


class ScheduleComparison(unittest.TestCase):
    cli = fixture.Recovery.cli

    def prepare(self, version=db.SCHEMA_VERSION):
        case = fixture.Recovery()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        self.home, self.key, self.password = case.home, case.key, case.password
        self.point, self.data, self.database = case.point, case.data, case.database
        if version != db.SCHEMA_VERSION:
            self.database.rename(self.home / 'unused')
            case.sign(min_data_schema=version)
            with patch.object(db, 'SCHEMA_VERSION', version), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:version + 1]):
                db.migrate(self.database)
        if version >= 7:
            with closing(db.connect(self.database)) as conn:
                conn.execute("""INSERT INTO pools(id,collection_id,profile_id,profile_revision)
                                VALUES ('hidden-pool','hidden-list','hidden-profile',1)""")
                store = scheduler.SqliteScheduleStore(conn)
                store.save_spec(scheduler.ScheduleSpec(id='hidden-a', name='hidden-name', interval_minutes=15,
                                                       pool_id='hidden-pool'))
                store.save_spec(scheduler.ScheduleSpec(id='hidden-b', interval_minutes=45, enabled=False))
        self.digest = case.create()['recovery_sha256']

    def compare(self, **options):
        def snapshot():
            return {p: p.read_bytes() for p in self.home.rglob('*') if p.is_file()}

        before = snapshot()
        with patch.object(db, 'migrate', side_effect=AssertionError('migration')), \
                patch.object(scheduler, 'Scheduler', side_effect=AssertionError('scheduler')):
            report = comparison.CompareRecovery.compare(self, **options)
        self.assertEqual(before, snapshot())
        self.assertNotIn('hidden-', json.dumps(report))
        return report

    def edit(self, sql):
        with closing(sqlite3.connect(self.database, isolation_level=None)) as conn:
            conn.execute(sql)

    def test_exact_runtime_only_then_settings_changes(self):
        self.prepare()
        result = self.compare()
        self.assertEqual(result['code'], 'workspace_matches_recovery')
        expected = dict(status='unchanged', unchanged=2, changed=0, missing=0, added=0, runtime_changed=0)
        self.assertEqual(result['schedules'], expected)
        self.edit("UPDATE schedules SET next_run_at=23, last_run_at=22, skipped=1 WHERE id='hidden-a'")
        result = self.compare()
        self.assertEqual(result['code'], 'workspace_changed')
        self.assertEqual(result['changed_files'], [db.DB_FILENAME])
        self.assertEqual(result['schedules'], dict(expected, runtime_changed=1))
        self.edit("UPDATE schedules SET interval_minutes=30 WHERE id='hidden-a'")
        self.edit("UPDATE schedules SET enabled=1 WHERE id='hidden-b'")
        result = self.compare()
        self.assertEqual(result['schedules'], dict(expected, status='originals_changed', changed=2,
                                                   unchanged=0, runtime_changed=1))
        self.assertEqual(result['user_data']['status'], 'unchanged')
        self.assertEqual(result['next_action'], 'preserve_data_and_restore_separately')

    def test_pool_binding_pause_and_equal_total_replacement(self):
        self.prepare()
        self.edit("UPDATE pools SET profile_id='hidden-new-profile'")
        expected = dict(status='originals_changed', unchanged=1, changed=1, added=0, missing=0, runtime_changed=0)
        self.assertEqual(self.compare()['schedules'], expected)
        self.edit("UPDATE pools SET profile_id='hidden-profile', profile_revision=2")
        self.edit("UPDATE schedules SET paused=1 WHERE id='hidden-b'")
        self.assertEqual(self.compare()['schedules'], dict(expected, unchanged=0, changed=2))
        self.edit("UPDATE schedules SET id='hidden-c' WHERE id='hidden-a'")
        self.assertEqual(self.compare()['schedules'], dict(expected, unchanged=0, added=1, missing=1))

    def test_additive_migrations_preserve_defaults_and_new_columns_matter(self):
        self.prepare(15)
        self.assertEqual(db.migrate(self.database).status, 'migrated')
        result = self.compare()
        self.assertEqual(result['code'], 'workspace_changed')
        expected = dict(status='unchanged', unchanged=2, changed=0, added=0, missing=0, runtime_changed=0)
        self.assertEqual(result['schedules'], expected)
        self.edit("""INSERT INTO schedules(id,kind,interval_minutes,enabled)
                     VALUES ('hidden-0','interval',7,1),('hidden-z','interval',9,0)""")
        self.assertEqual(self.compare()['schedules'], dict(expected, status='additions_only', added=2))
        self.edit("UPDATE schedules SET catch_up_grace_s=5 WHERE id='hidden-a'")
        self.assertEqual(self.compare()['schedules'], dict(expected, status='originals_changed',
                                                           added=2, unchanged=1, changed=1))

    def test_unknown_has_no_partial_counts_and_preserves_other_diagnostics(self):
        self.prepare()
        for change in ("DELETE FROM pools", "UPDATE schedules SET id=NULL WHERE id='hidden-b'"):
            with self.subTest(change=change):
                self.edit(change)
                result = self.compare()
                self.assertEqual(result['code'], 'workspace_changed')
                self.assertEqual(result['user_data']['status'], 'unchanged')
                self.assertEqual(result['schedules'], {'status': 'unknown'})
                self.edit("UPDATE schedules SET pool_id=NULL")
        self.edit("ALTER TABLE schedules DROP COLUMN enabled")
        with patch.object(inventory, 'compare_schedules', side_effect=AssertionError('unsupported schema')):
            self.assertEqual(self.compare()['schedules'], {'status': 'unknown'})
            self.edit(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
            self.assertEqual(self.compare()['schedules'], {'status': 'unknown'})

    def test_legacy_schedules_can_be_checked_without_profile_metadata(self):
        self.prepare(7)
        self.edit("UPDATE schedules SET interval_minutes=17 WHERE id='hidden-a'")
        result = self.compare()
        self.assertEqual(result['user_data'], {'status': 'unknown'})
        self.assertEqual(result['schedules'], dict(status='originals_changed', unchanged=1, changed=1,
                                                   missing=0, added=0, runtime_changed=0))

    def test_no_schedule_table_before_schema_seven(self):
        self.prepare(6)
        self.assertEqual(self.compare()['schedules'], {'status': 'unknown'})

    def test_refusals_and_late_changes_withhold_counts(self):
        self.prepare()
        with patch.object(inventory, 'compare_schedules', side_effect=AssertionError('unauthenticated')):
            self.assertNotIn('schedules', self.compare(digest='00' * 32))
            self.assertNotIn('schedules', self.compare(password='incorrect passphrase'))
        compare = inventory.compare_schedules

        def race(*args):
            counts = compare(*args)
            (self.data / 'gui-settings.json').write_bytes(b'{}')
            return counts

        with patch.object(inventory, 'compare_schedules', side_effect=race):
            result = comparison.CompareRecovery.compare(self)
        self.assertEqual(result['code'], 'source_changed')
        self.assertNotIn('schedules', result)
