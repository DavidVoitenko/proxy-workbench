"""Destructive migration tests touch only disposable, locally generated recovery sets."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import archive, partition, orphans
from tests.proxies.history import (
    test_history_archive137 as copies, test_history_job_partition as jobs, test_history_partition as plain,
)


def _sizes(folder):
    files = [p.stat() for p in folder.rglob('*') if p.is_file()]
    return sum(s.st_size for s in files), sum(s.st_blocks * 512 for s in files)


@unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'requires POSIX directory handles')
class Migration(unittest.TestCase):
    def setUp(self):
        harness = copies.HistoryArchive()
        self.addCleanup(harness.doCleanups)
        harness.setUp()  # Synthetic closed SQLite history and offline_network.
        self.case = harness.case
        self.work = self.case.root / 'working-data'
        self.work.mkdir(mode=0o700)
        self.source = harness.source.rename(self.work / 'week-26')
        self.target = harness.target
        self.note = self.work / 'settings.txt'
        self.note.write_bytes(b'private-marker')
        args = ['--partition', self.source, '--archive-into', self.target, '--source-sha256', harness.digest]
        self.copy_token = harness.cli(*args)['archive_preview']
        harness.cli(*args, '--confirm', self.copy_token)
        self.args = ['--partition', self.source, '--migrate-to', self.target, '--source-sha256', harness.digest]
        self.digest = harness.digest

    def cli(self, *args, expected=0, child=False):
        argv = list(map(str, args))
        if child:
            process = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'history-archive', *argv],
                                     capture_output=True, text=True, timeout=40)
            code, out, err = process.returncode, process.stdout, process.stderr
        else:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = archive.main(argv)
            out, err = stdout.getvalue(), stderr.getvalue()
        self.assertEqual(err, '')
        self.assertEqual(code, expected, out)
        for marker in (*self.case.markers, self.digest, 'private-marker'):
            self.assertNotIn(marker, out)
        result = json.loads(out)
        if expected:
            self.assertFalse(result['verified'])
            self.assertNotIn('migration_preview', result)
        return result

    def approval(self):
        return [*self.args, '--confirm', self.cli(*self.args)['migration_preview']]

    def test_cli_measures_working_folder_and_restores_without_original_partition(self):
        before = _sizes(self.work)
        saved = jobs._snapshot(self.target)
        original = jobs._snapshot(self.case.home)
        plan = self.cli(*self.args, child=True)
        self.assertEqual(_sizes(self.work), before)
        self.assertTrue(plan['verified'])
        self.assertEqual(plan['deleted'], 0)
        self.assertEqual(self.cli(*self.args, '--confirm', self.copy_token, expected=2)['deleted'], 0)
        result = self.cli(*self.args, '--confirm', plan['migration_preview'], child=True)
        self.assertEqual((result['verified'], result['deleted']), (True, 3))
        self.assertEqual(list(self.work.iterdir()), [self.note])
        self.assertEqual(self.note.read_bytes(), b'private-marker')
        after = _sizes(self.work)
        self.assertEqual(before[0] - after[0], result['removed_bytes'])
        self.assertEqual(before[1] - after[1], result['allocated_bytes'])
        self.assertGreater(before[1], after[1])
        print('Working files (length, allocated) before/after:', before, after)
        self.assertEqual(jobs._snapshot(self.case.home), original)
        self.assertEqual(jobs._snapshot(self.target), saved)
        self.assertTrue(self.cli('--partition', self.target, '--verify', '--source-sha256', self.digest)['verified'])
        self.case._restore(self.target)
        self.cli(*self.args, '--confirm', plan['migration_preview'], expected=2)

    def test_confirmation_retests_restore_and_aborts_on_verification_failure(self):
        before = jobs._snapshot(self.source)
        args = self.approval()
        with patch.object(orphans, '_restore_partition', side_effect=orphans.ReportError('private-marker')) as trial:
            self.assertEqual(self.cli(*args, expected=2)['deleted'], 0)
            trial.assert_called_once()
            self.assertEqual(trial.call_args.args[0].resolve(), self.target.resolve())     # /var is a link on macOS.
        self.assertEqual(jobs._snapshot(self.source), before)

    def test_uncompressed_history_with_an_active_cold_reader_is_not_retired(self):
        fixture = plain.HistoryPartitionTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture._seed_standard_history()
        token = fixture._cli('--dry-run')['partition_preview']
        fixture._cli('--offline-copy', '--partition-into', str(fixture.part_dir), '--confirm', token)
        target = self.target.parent / 'plain'
        copy = ['--partition', fixture.part_dir, '--archive-into', target]
        self.cli(*copy, '--confirm', self.cli(*copy)['archive_preview'])
        args = ['--partition', fixture.part_dir, '--migrate-to', target]
        confirmed = [*args, '--confirm', self.cli(*args)['migration_preview']]
        with closing(sqlite3.connect(fixture.part_dir / partition.COLD_DB_FILENAME)) as conn:
            conn.execute('BEGIN')
            conn.execute('SELECT count(*) FROM cold_observations').fetchone()
            self.assertEqual(self.cli(*confirmed, expected=2)['deleted'], 0)
        self.assertEqual(self.cli(*confirmed)['deleted'], 3)
        self.assertEqual(self.cli('--partition', target, '--verify')['restored_observations'], 12)

    def test_opposite_migrations_cannot_remove_each_others_only_archive(self):
        args = self.approval()
        reverse = ['--partition', self.target, '--migrate-to', self.source]
        reverse.extend(['--confirm', self.cli(*reverse)['migration_preview']])
        trial = archive._trial

        def concurrent(*params):
            with patch.object(archive, '_trial', side_effect=AssertionError('second migration passed the lock')):
                self.assertEqual(self.cli(*reverse, expected=2)['deleted'], 0)
            return trial(*params)

        with patch.object(archive, '_trial', concurrent):
            self.assertEqual(self.cli(*args)['deleted'], 3)
        self.case._restore(self.target)

    def test_active_sqlite_transactions_and_sidecars_refuse_retirement(self):
        args = self.approval()
        for folder in (self.source, self.target):
            with closing(sqlite3.connect(folder / db.DB_FILENAME)) as conn:
                conn.execute('BEGIN IMMEDIATE')
                self.assertEqual(self.cli(*args, expected=2)['deleted'], 0)
                self.assertTrue(conn.in_transaction)
                conn.rollback()
            wal = folder / (db.DB_FILENAME + '-wal')
            wal.write_bytes(b'private-marker')
            self.cli(*args, expected=2)
            self.assertEqual(wal.read_bytes(), b'private-marker')
            wal.rename(self.case.root / (folder.parent.name + '.offline'))
        self.assertTrue(self.source.exists())

    def test_linked_nested_and_self_references_are_not_independent_archives(self):
        alias = self.work / 'alias'
        alias.symlink_to(self.target, target_is_directory=True)
        for path in (self.source, alias, self.source / 'nested'):
            self.cli('--partition', self.source, '--migrate-to', path, expected=2)
        (self.case.root / 'linked').hardlink_to(self.target / partition.MANIFEST_FILENAME)
        self.cli(*self.args, expected=2)
        self.assertTrue(self.source.exists())

    def test_replacement_after_preview_invalidates_approval_even_for_matching_bytes(self):
        for folder in (self.source, self.target):
            args = self.approval()
            moved = folder.rename(folder.with_name('before-replacement'))
            shutil.copytree(moved, folder)
            before = jobs._snapshot(self.source)
            self.assertEqual(self.cli(*args, expected=2)['deleted'], 0)
            self.assertEqual(jobs._snapshot(self.source), before)
        (self.target / partition.COMPRESSED_COLD).write_bytes(b'damaged')
        self.cli(*self.args, expected=2)
        self.assertTrue(self.source.exists())

    def test_extra_file_after_detach_is_preserved_and_original_name_restored(self):
        args = self.approval()
        publish = corporate_bundle._publish

        def race(parent, source, target):
            publish(parent, source, target)
            if source == self.source.name:
                (self.work / target / 'unexpected').write_bytes(b'private-marker')

        with patch.object(corporate_bundle, '_publish', race):
            report = self.cli(*args, expected=2)
        self.assertEqual(report['deleted'], 0)
        self.assertEqual((self.source / 'unexpected').read_bytes(), b'private-marker')
        self.assertEqual(len(list(self.source.iterdir())), 4)

    def test_incomplete_removal_reports_progress_and_keeps_remaining_files(self):
        args = self.approval()
        unlink = os.unlink

        def fail_second(path, **kwargs):
            if path == partition.COMPRESSED_COLD:
                raise PermissionError
            return unlink(path, **kwargs)

        with patch.object(os, 'unlink', fail_second):
            result = self.cli(*args, expected=2)
        self.assertEqual((result['error'], result['deleted']), ('migration_interrupted', 1))
        detached, = self.work.glob('.pwb-retiring-*')
        self.assertEqual({p.name for p in detached.iterdir()}, {partition.MANIFEST_FILENAME, partition.COMPRESSED_COLD})
        self.case._restore(self.target)
