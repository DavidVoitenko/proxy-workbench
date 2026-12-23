"""Offline v20/v21 history compatibility, including a live journal across migration."""
from contextlib import closing
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import partition as history
from tests.proxies.history import test_history_partition as plain, test_retention_acceptance151 as active

EXIT = ('2001:db8::23', 'FR', 'fixture', 1700000000.125)


class ArchiveGeoTests(unittest.TestCase):
    def setup_case(self, case):
        self.addCleanup(case.doCleanups)
        case.setUp()  # Synthetic workspace and offline network guard.
        return case

    def partition(self, case, *options):
        preview = case._cli('--dry-run', *options)
        case._cli('--offline-copy', '--partition-into', str(case.part_dir), *options,
                  '--confirm', preview['partition_preview'])
        return preview

    def restore(self, case, expected=0):
        case._cli('--offline-copy', '--restore-partition-into', str(case.restored_db),
                  data_dir=case.part_dir, expected=expected)
        if expected:
            self.assertFalse(case.restored_db.exists())
            return
        with closing(sqlite3.connect(case.path)) as source, closing(sqlite3.connect(case.restored_db)) as restored:
            self.assertEqual(history._full_snapshot_digest(source), history._full_snapshot_digest(restored))

    def test_a_v21_database_relabelled_as_v20_cannot_issue_a_preview(self):
        case = self.setup_case(plain.HistoryPartitionTests())
        case._seed_standard_history()
        with closing(sqlite3.connect(case.path)) as conn:
            conn.execute('PRAGMA user_version=20')
        before = case._snapshot_dir()
        case._cli('--dry-run', expected=2)
        self.assertEqual(before, case._snapshot_dir())

    def test_partition_estimates_hashes_and_restores_all_geo_values(self):
        case = self.setup_case(plain.HistoryPartitionTests())
        moved, *_ = case._seed_standard_history()
        original = case._cli('--dry-run')
        with closing(db.connect(case.path)) as conn:
            conn.execute("UPDATE endpoints SET hosting_basis='fixture'")
            conn.execute("INSERT INTO pools(id,quota_basis) VALUES('pool','exit')")
            conn.execute('UPDATE observations SET exit_ip=?,exit_country=?,exit_country_source=?,exit_country_at=?',
                         EXIT)
            conn.commit()
        plan = self.partition(case)
        payload = sum(map(len, EXIT[:3])) + 8
        self.assertEqual(plan['partition']['eligible_payload_bytes'] - original['partition']['eligible_payload_bytes'],
                         len(moved) * payload)
        before = original['storage']['archive']['retained_payload_bytes']
        after = plan['storage']['archive']['retained_payload_bytes']
        self.assertEqual(after['endpoints'] - before['endpoints'], 2 * len('fixture'))
        self.assertEqual(after['observations'] - before['observations'], (len(moved) + 2) * payload)
        manifest = case.part_dir / history.MANIFEST_FILENAME
        self.assertNotIn(EXIT[0], manifest.read_text())
        cold = case.part_dir / history.COLD_DB_FILENAME
        with closing(sqlite3.connect(cold)) as conn:
            rows = conn.execute('SELECT exit_ip,exit_country,exit_country_source,exit_country_at '
                                'FROM cold_observations').fetchall()
            self.assertEqual(rows, [EXIT] * len(moved))
        self.restore(case)

        # Updating only the file checksum cannot mask changes to a geo field.
        case.restored_db = case.root / 'tampered.sqlite3'
        with closing(sqlite3.connect(cold)) as conn:
            conn.execute("UPDATE cold_observations SET exit_country='GB'")
            conn.commit()
        meta = json.loads(manifest.read_text())
        meta['cold'].update(sha256=db.sha256_file(cold), bytes=cold.stat().st_size)
        manifest.write_text(json.dumps(meta))
        self.restore(case, expected=2)

    def test_offline_v20_stays_v20_and_mismatched_metadata_is_refused(self):
        with patch.object(db, 'SCHEMA_VERSION', 20), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:21]):
            case = self.setup_case(plain.HistoryPartitionTests())
            case._seed_standard_history()
        self.partition(case, '--compress-cold')
        path = case.part_dir / history.MANIFEST_FILENAME
        meta = json.loads(path.read_text())
        self.assertEqual(meta['source_schema_version'], 20)
        self.assertEqual(meta['compact']['schema_version'], 20)
        self.restore(case)
        case.restored_db = case.root / 'wrong-version.sqlite3'
        meta['compact']['schema_version'] = meta['source_schema_version'] = 21
        path.write_text(json.dumps(meta))
        self.restore(case, expected=2)

    def test_undo_v20_batch_after_migration_then_archive_v21(self):
        with patch.object(db, 'SCHEMA_VERSION', 20), patch.object(db, 'MIGRATIONS', db.MIGRATIONS[:21]):
            case = self.setup_case(active.RetentionAcceptance())
            case.advance(range(1, 16))
        mode, settings = active.HISTORY, active.SETTINGS

        def transfer():
            preview = case.cli(mode, 'preview', *settings)
            self.assertGreater(preview['projected'], 0)
            case.cli(mode, 'once', *settings, '--confirm', preview['once_preview'])

        def undo():
            case.cli(mode, 'undo', '--confirm', case.cli(mode, 'status')['undo_preview'])

        read = 'SELECT rowid, * FROM observations ORDER BY rowid'
        with closing(sqlite3.connect(case.path)) as conn:
            legacy = conn.execute(read).fetchall()
        transfer()
        db.migrate(case.path)
        undo()
        with closing(sqlite3.connect(case.path)) as conn:
            self.assertEqual(conn.execute(read).fetchall(), [row + (None,) * 4 for row in legacy])
            conn.execute('UPDATE observations SET exit_ip=?,exit_country=?,exit_country_source=?,exit_country_at=?',
                         EXIT)
            conn.commit()
        before = case.snapshot(journal=False)
        transfer()
        undo()
        self.assertEqual(case.snapshot(journal=False), before)
