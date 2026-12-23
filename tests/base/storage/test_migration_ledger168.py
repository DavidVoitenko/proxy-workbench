"""Upgrading an existing profile preserves its first-application record."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.base.storage import db
from tests.base.storage.test_area_ddl_migration import migrate_upto


def ledger(path):
    with closing(db.connect(path)) as conn:
        return {r[0]: tuple(r[1:]) for r in conn.execute(
            'SELECT version, applied_at, app_version, backup_path FROM schema_migrations')}


class MigrationLedger(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / db.DB_FILENAME

    def test_historical_rows_survive_reapplication_with_the_original_backup(self):
        migrate_upto(self.path, 17, app_version='first', now=1_700_000_000)
        earlier = migrate_upto(self.path, 18, app_version='previous', now=1_700_100_000)
        before = ledger(self.path)
        self.assertEqual(before[18], (1_700_100_000, 'previous', earlier.backup.path))
        report = db.migrate(self.path, app_version='current', now=1_700_200_000)
        self.assertEqual(report.previous_version, 18)
        self.assertEqual(report.applied[0][0], 18)
        self.assertNotEqual(report.backup.path, earlier.backup.path)
        after = ledger(self.path)
        self.assertEqual({k: after[k] for k in before}, before)
        for version in range(19, db.SCHEMA_VERSION + 1):
            self.assertEqual(after[version], (1_700_200_000, 'current', report.backup.path))
        self.assertEqual(db.migrate(self.path, app_version='reopen').applied, ())
        self.assertEqual(ledger(self.path), after)

    def test_boundary_missing_from_an_older_journal_is_still_backfilled(self):
        migrate_upto(self.path, 18, app_version='old', now=1_700_000_000)
        with closing(db.connect(self.path)) as conn:
            conn.execute('DELETE FROM schema_migrations WHERE version=18')
            conn.commit()
        report = db.migrate(self.path, app_version='current', now=1_700_100_000)
        self.assertEqual(ledger(self.path)[18], (1_700_100_000, 'current', report.backup.path))
