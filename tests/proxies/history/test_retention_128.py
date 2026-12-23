"""Opt-in v2 retention of superseded public checks, using a disposable offline copy."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import unittest

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import partition as history_partition, orphans
from tests.proxies.history import test_history_job_partition as fixture

EXTEND = '--include-superseded-checks'
FLAGS = (fixture.INCLUDE, EXTEND)


class SupersededChecks(unittest.TestCase):
    def setUp(self):
        self.case = fixture.HistoryJobPartitionTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()  # Includes offline_network and synthetic completed jobs.
        self.home = self.case.home

    def cli(self, *args, expected=0, home=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = __main__.main(['orphans', '--data', str(home or self.home), *map(str, args)])
            except SystemExit as exc:
                status = exc.code
        self.assertEqual(status, expected, out.getvalue() + err.getvalue())
        for marker in self.case.markers:
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if not expected:
            return json.loads(out.getvalue())

    def test_smaller_working_file_and_full_restore_including_public_jobs(self):
        case = self.case
        with closing(db.connect(case.path)) as conn:
            old = [case._check(conn, age, (fixture.LIVE,)) for age in range(120, 100, -1)]
            latest = case._check(conn, 1, (fixture.LIVE,))
            standalone = case._measure(conn, case.now - 180 * fixture.DAY, fixture.LIVE, None)[1]
            conn.commit()
        before = fixture._snapshot(self.home)
        original = self.cli(fixture.INCLUDE)
        preview = self.cli(*FLAGS)
        self.assertEqual(preview['partition_blockers'], [])
        plan = preview['partition']
        self.assertEqual(plan['superseded_public_observations'], len(old) + 1)
        self.assertEqual(plan['eligible_jobs'], len(old) + 3)  # Previous event tail is now superseded.
        self.assertNotEqual(original['partition_preview'], preview['partition_preview'])
        output = ('--offline-copy', '--partition-into', case.part, '--confirm')
        self.cli(*FLAGS, *output, original['partition_preview'], expected=2)
        self.assertFalse(case.part.exists())
        baseline = case.root / 'baseline'
        self.cli(fixture.INCLUDE, '--offline-copy', '--partition-into', baseline,
                 '--confirm', original['partition_preview'])
        result = self.cli(*FLAGS, *output, preview['partition_preview'])
        self.assertEqual((result['verified'], result['deleted']), (True, 0))
        compact = case.part / db.DB_FILENAME
        self.assertLess(compact.stat().st_size, (baseline / db.DB_FILENAME).stat().st_size)
        print('Working bytes before and after extending v2', (baseline / db.DB_FILENAME).stat().st_size,
              compact.stat().st_size)
        with fixture._reader(case.path) as source, fixture._reader(compact) as main:
            for table in ('membership', 'membership_source', 'results', 'endpoints', 'accesses'):
                name, projection = history_partition._table_projection(source, table)
                sql = f'SELECT {projection} FROM {name} NOT INDEXED'
                self.assertEqual(main.execute(sql).fetchall(), source.execute(sql).fetchall(), table)
            remaining = {row[0] for row in main.execute('SELECT id FROM job')}
            self.assertIn(latest, remaining)
            self.assertIn(case.keyed, remaining)
            self.assertFalse(remaining.intersection([*old, case.mixed]))
            self.assertTrue(main.execute('SELECT 1 FROM observations WHERE id=?', (standalone,)).fetchone())
        restored = case.root / 'restored.sqlite3'
        self.cli('--offline-copy', '--restore-partition-into', restored, home=case.part)
        with fixture._reader(case.path) as source, fixture._reader(restored) as recovered:
            self.assertEqual(history_partition._full_snapshot_digest(source),
                             history_partition._full_snapshot_digest(recovered))
        self.assertEqual(before, fixture._snapshot(self.home))

    def test_active_only_without_an_archive_and_protected_membership(self):
        self.cli(EXTEND, expected=2)
        with closing(db.connect(self.case.path)) as conn:
            conn.execute('UPDATE membership SET collection_id=?', (fixture.BASE,))
            conn.execute('DELETE FROM collections WHERE id=?', (fixture.ARCHIVE,))
            conn.commit()
        self.assertIsNone(self.cli(fixture.INCLUDE)['partition_preview'])
        plan = self.cli(*FLAGS)['partition']
        self.assertEqual((plan['eligible_jobs'], plan['superseded_public_observations']), (2, 4))
        with closing(db.connect(self.case.path)) as conn:
            private = db.create_collection(conn, 'Private')
            db.add_member(conn, private, db.endpoint_id(fixture.A), origin='manual')
            conn.commit()
        self.assertIsNone(self.cli(*FLAGS)['partition_preview'])

    def test_mixed_job_stays_whole_if_newer_public_evidence_is_unverified(self):
        with closing(db.connect(self.case.path)) as conn:
            conn.execute("UPDATE job SET state='cancelled' WHERE id=?", (self.case.latest,))
            conn.commit()
        narrowed = self.cli(*FLAGS)
        normal = self.cli(fixture.INCLUDE)
        self.assertEqual(narrowed['partition']['superseded_public_observations'], 0)
        self.assertEqual(narrowed['partition']['eligible_jobs'], 1)
        self.assertNotEqual(narrowed['partition_preview'], normal['partition_preview'])
        token = narrowed['partition_preview']
        (self.home / orphans.ANNOTATIONS).write_text(json.dumps({'entries': {fixture.A: {}}}))
        self.cli(*FLAGS, '--offline-copy', '--partition-into', self.case.part, '--confirm', token, expected=2)
        self.assertFalse(self.case.part.exists())
