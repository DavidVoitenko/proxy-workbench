"""One disposable year through the public membership, history and size-limit commands."""
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import partition as history_partition, orphan_retention, orphans
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import abandoned, catalog as source_catalog
from tests.support.offline_guard import offline_network
from tests.proxies.history.test_retention_year import bench


WEEKLY = '--weekly-archive'
HISTORY = '--history-retention'
SETTINGS = ('--retention-days', 90, '--limit', 500)


class RetentionAcceptance(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.home = self.root / 'year'
        self.path = self.home / db.DB_FILENAME
        self.archive = self.home / 'history-archive'
        self.now = None
        self.work = bench._SyntheticWorkload(
            self.root, seed_epoch=int(time.time()) - 52 * bench.WEEK - bench.DAY,
            active_pool=48, churn_per_week=1, unreferenced_obs_per_endpoint=2,
            payload_pad_bytes=0, include_unreferenced=True, split_cohorts=True,
            separate_active=True, repeat_checks=True,
        )
        self.work.init_dir(self.home)
        self.second = proxytool.source_plan_of(self.work.catalog['sources'][1])
        selection = source_catalog.migrate_settings(
            dict(use_sources=True, sources=[p.legacy_specs[0] for p in (self.work.plan, self.second)]),
            self.work.catalog,
        )
        (self.home / 'gui-settings.json').write_text(json.dumps(selection))
        favorite = self.work.protected['marked_annotation']['proxy']
        self.work.marked_entries[favorite]['favorite'] = True
        (self.home / orphans.ANNOTATIONS).write_text(json.dumps(dict(entries=self.work.marked_entries)))
        # The days of the lists are kept by the program itself and move with every collection.
        self.saved = {f: f.read_bytes() for f in self.home.glob('*.json') if f.name != abandoned.STATE_FILE}

    def advance(self, weeks):
        for week in weeks:
            self.now = self.work.advance_week(self.home, week, missed_scan=43 <= week <= 47)
            # Feed 2 retains a public address that disappeared from feed 1.
            proxy = self.work.active_proxies[0]
            stamp = self.work.week_ts(week) + 110
            with closing(db.connect(self.path)) as conn, patch.object(self.work, 'plan', self.second):
                self.work._write_feed_snapshot(conn, stamp, [proxy])
                conn.execute("""INSERT INTO membership_source VALUES(?,?,?,'public',?,?)
                    ON CONFLICT(collection_id,endpoint_id,source_id) DO UPDATE SET last_seen_at=excluded.last_seen_at""",
                    (bench.BASE, db.endpoint_id(proxy), self.second.source_id, stamp, stamp))
                conn.commit()
        if week == 52:
            self.now = None  # The final checks run in fresh processes on the real clock.

    def cli(self, *args, home=None, expected=0):
        argv = ['orphans', '--data', str(home or self.home), *map(str, args)]
        if self.now is None:
            proc = subprocess.run([sys.executable, '-m', 'proxy_workbench', *argv],
                                  text=True, capture_output=True, timeout=90)
            code, out, err = proc.returncode, proc.stdout, proc.stderr
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
            clock = patch.object(orphans.time, 'time', return_value=self.now)
            with clock, redirect_stdout(stdout), redirect_stderr(stderr):
                code = __main__.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        self.assertEqual(code, expected, out + err)
        for marker in ('Traceback', str(self.root), bench.NOTE_MARKER, bench.SECRET_REF,
                       self.work.plan.url, self.second.url, self.work.active_proxies[0]):
            self.assertNotIn(marker, out + err)
        if expected:
            self.assertFalse(out)
            return err
        return json.loads(out)

    def snapshot(self, *, journal=True, path=None):
        # A read-only WAL connection can leave sidecars that prevent the next offline command.
        with closing(sqlite3.connect((path or self.path).as_uri() + '?mode=rw', uri=True)) as conn:
            conn.execute('PRAGMA query_only=ON')
            self.assertEqual(conn.execute('PRAGMA integrity_check').fetchall(), [('ok',)])
            self.assertIsNone(conn.execute('PRAGMA foreign_key_check').fetchone())
            if journal:
                return history_partition._full_snapshot_digest(conn)
            # Compare every original table and row ID without masking changes to other policies.
            hashes = {}
            for table in db.tables(conn):
                if table == orphan_retention.TABLE:
                    continue
                digest = hashlib.sha256()
                name, fields = history_partition._table_projection(conn, table)
                for row in conn.execute(f'SELECT {fields} FROM {name} NOT INDEXED'):
                    digest.update(repr(row).encode())
                hashes[table] = digest.hexdigest()
            return hashes

    def check_members(self, expected):
        with closing(sqlite3.connect(self.path)) as conn:
            actual = set(conn.execute('SELECT rowid,* FROM membership'))
        self.assertEqual(actual, expected)

    def test_calendar_outage_and_year_end_recovery(self):
        self.advance(range(1, 48))
        absent = 'no_verified_scan_in_last_30_days'
        for mode, settings in ((WEEKLY, ('--limit', 5)), (HISTORY, SETTINGS)):
            preview = self.cli(mode, 'preview', *settings)
            self.assertIn(absent, preview['blockers'])
            if mode == HISTORY:
                self.assertIsNone(preview['once_preview'])
            enabled = self.cli(mode, 'enable', *settings, '--confirm', preview['enable_preview'])
            self.assertTrue(enabled['due'])
            skipped = self.cli(mode, 'run')
            self.assertIn(absent, skipped['history'][0]['blockers'])
            self.assertEqual(skipped['moved'], 0)
            self.assertEqual(skipped['next_run_at'], self.now + bench.WEEK)
            self.assertEqual(self.cli(mode, 'run'), skipped)
        self.assertFalse(self.archive.exists())
        self.advance(range(48, 53))
        with closing(sqlite3.connect(self.path)) as conn:
            members = set(conn.execute('SELECT rowid,* FROM membership'))
        report = self.cli('--dry-run')
        self.assertEqual(report['verified_sources'], 2)
        self.assertGreater(report['eligible'], 5)
        batch = self.cli(WEEKLY, 'run')
        self.assertEqual(batch['moved'], 5)
        self.assertFalse(self.cli(WEEKLY, 'run')['moved'])
        self.cli(WEEKLY, 'undo', '--confirm', 'wrong', expected=2)
        self.assertFalse(self.cli(WEEKLY, 'undo', '--confirm', batch['undo_preview'])['enabled'])
        self.check_members(members)

        preview = self.cli('--dry-run')
        move = ('--offline-copy', '--archive', '--confirm')
        self.cli(*move, 'wrong', expected=2)
        self.check_members(members)
        self.assertEqual(self.cli(*move, preview['archive_preview'])['moved'], preview['eligible'])
        with closing(sqlite3.connect(self.path)) as conn:
            archived = {r[0] for r in conn.execute(
                'SELECT endpoint_id FROM membership WHERE collection_id=?', (bench.ARCHIVE,))}
        self.assertEqual(len(archived), preview['eligible'])
        self.assertFalse(archived.intersection(x['endpoint_id'] for x in self.work.protected.values()))
        self.verify_limit()
        undo = self.cli('--dry-run')['restore_preview']
        self.cli('--offline-copy', '--restore', '--confirm', undo)
        self.check_members(members)
        self.verify_history()
        self.assertEqual({f: f.read_bytes() for f in self.saved}, self.saved)

    def verify_limit(self):
        part = self.root / 'point'
        args = ('--offline-copy', '--partition-into', part, '--include-completed-jobs',
                '--include-superseded-checks', '--compress-cold', '--max-active-bytes')
        before = self.snapshot()
        small = self.cli(*args, 1)
        self.assertEqual(small['status'], 'limit_unreachable')
        self.assertIsNone(small['limit_preview'])
        size = small['compact_database_bytes']
        preview = self.cli(*args, size)
        self.assertEqual(preview['status'], 'ready')
        self.assertFalse(part.exists())
        result = self.cli(*args, size, '--confirm', preview['limit_preview'])
        self.assertEqual(result['status'], 'applied')
        self.assertEqual((part / db.DB_FILENAME).stat().st_size, size)
        self.assertLess(size, self.path.stat().st_size)
        restored = self.root / 'restored.sqlite3'
        self.cli('--offline-copy', '--restore-partition-into', restored, home=part)
        self.assertEqual(before, self.snapshot(path=restored))
        self.assertEqual(before, self.snapshot())
        print('Year, jobs, observations, original bytes, compact bytes, gzip bytes, moved:',
              self.work.total_seeded_jobs, self.work.total_seeded_observations, self.path.stat().st_size,
              size, preview['cold_database_bytes'], result['moved'])

    def verify_history(self):
        original = self.snapshot(journal=False)
        weekly = self.cli(HISTORY, 'run')
        self.assertTrue(0 < weekly['moved'] <= 500, weekly)
        self.assertEqual(self.cli(HISTORY, 'run')['moved'], 0)
        first = self.snapshot(journal=False)
        self.assertNotEqual(first, original)
        preview = self.cli(HISTORY, 'preview', *SETTINGS)
        once = (HISTORY, 'once', *SETTINGS, '--confirm')
        before = self.snapshot()
        self.cli(*once, preview['enable_preview'], expected=2)
        self.assertEqual(before, self.snapshot())
        manual = self.cli(*once, preview['once_preview'])
        self.assertEqual(manual['moved'], preview['projected'])
        self.assertTrue(manual['enabled'])
        self.cli(*once, preview['once_preview'], expected=2)
        with closing(sqlite3.connect(self.path)) as conn:
            digests = [r[0] for r in conn.execute(
                "SELECT digest FROM orphan_history_journal WHERE action='archive' ORDER BY id")]
            retained = {r[0] for r in conn.execute('SELECT id FROM observations')}
            self.assertTrue(self.work.protected_observations <= retained)
            self.assertEqual(len(retained) + weekly['moved'] + manual['moved'], self.work.total_seeded_observations)
        self.assertEqual(len(digests), 2)
        latest = self.archive / (digests[-1] + '.sqlite3')
        saved = latest.read_bytes()
        latest.write_bytes(saved[:-1])
        before = self.snapshot()
        self.cli(HISTORY, 'undo', '--confirm', manual['undo_preview'], expected=2)
        self.assertEqual(before, self.snapshot())
        latest.write_bytes(saved)
        for expected in (first, original):
            status = self.cli(HISTORY, 'status')
            undo = self.cli(HISTORY, 'undo', '--confirm', status['undo_preview'])
            self.assertFalse(undo['enabled'])
            self.assertEqual(self.snapshot(journal=False), expected)
        self.assertIsNone(undo['undo_preview'])
        print('Weekly and manual observations, working bytes before and after, cold file bytes:',
              weekly['moved'], manual['moved'], weekly['database_bytes_before'], manual['database_bytes'],
              sum(p.stat().st_size for p in self.archive.glob('*.sqlite3')))

    def test_retry_after_trial_failure(self):
        self.advance(range(1, 16))
        preview = self.cli(HISTORY, 'preview', *SETTINGS)
        self.assertTrue(preview['once_preview'], preview)
        args = (HISTORY, 'once', *SETTINGS, '--confirm', preview['once_preview'])
        before = self.snapshot()
        original = self.snapshot(journal=False)
        with patch.object(orphan_retention, '_restore', side_effect=sqlite3.OperationalError('trial')):
            self.cli(*args, expected=2)
        self.assertEqual(self.snapshot(), before)
        self.assertIsNone(self.cli(HISTORY, 'status')['undo_preview'])
        batch, = self.archive.glob('*.sqlite3')
        saved = batch.read_bytes()
        batch.write_bytes(saved[:-1])
        self.cli(*args, expected=2)
        self.assertEqual(batch.read_bytes(), saved[:-1])
        self.assertEqual(self.snapshot(), before)
        batch.write_bytes(saved)
        identity = batch.stat().st_ino
        # A failure checking free space after commit must still leave a recoverable batch.
        with patch.object(orphan_retention.shutil, 'disk_usage', side_effect=OSError):
            applied = self.cli(*args)
        self.assertEqual(applied['moved'], preview['projected'])
        self.assertFalse(applied['compacted'])
        self.assertEqual(applied['reclaimed_bytes'], 0)
        self.assertFalse(applied['enabled'])
        self.assertEqual(batch.stat().st_ino, identity)
        self.assertEqual(batch.read_bytes(), saved)
        self.assertEqual(list(self.archive.iterdir()), [batch])
        self.cli(HISTORY, 'undo', '--confirm', applied['undo_preview'])
        self.assertEqual(self.snapshot(journal=False), original)
