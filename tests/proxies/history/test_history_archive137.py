"""Publish real stopped recovery points to temporary, isolated archive directories."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import archive, partition, snapshots as history_snapshots, orphans
from tests.proxies.history import (
    test_history_job_partition as jobs, test_history_partition as plain, test_retention_128 as active,
)


class HistoryArchive(unittest.TestCase):
    def setUp(self):
        harness = active.SupersededChecks()
        self.addCleanup(harness.doCleanups)
        harness.setUp()  # Includes offline_network and an isolated stopped database.
        self.case = harness.case
        self.source = self.case.part
        self.parent = self.case.root / 'archive-private-marker'
        self.parent.mkdir()
        self.target = self.parent / 'week-26'
        flags = (jobs.INCLUDE, '--compress-cold')
        ticket = harness.cli('--dry-run', *flags)['partition_preview']
        record = harness.cli('--offline-copy', *flags, '--partition-into', self.source, '--confirm', ticket)
        self.digest = record['source_snapshot_sha256']
        self.args = ['--partition', self.source, '--archive-into', self.target, '--source-sha256', self.digest]

    def cli(self, *args, expected=0, child=False):
        argv = list(map(str, args))
        if child:
            proc = subprocess.run([sys.executable, '-m', 'proxy_workbench.history_archive', *argv],
                                  text=True, capture_output=True, timeout=40)
            code, out, err = proc.returncode, proc.stdout, proc.stderr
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
        self.assertEqual(result['deleted'], 0)
        if expected:
            self.assertFalse(result['verified'])
            self.assertNotIn('archive_preview', result)
        return result

    def test_module_copies_gzip_jobs_and_restores_after_source_directory_is_gone(self):
        original = jobs._snapshot(self.case.home)
        before = jobs._snapshot(self.source)
        review = self.cli(*self.args, child=True)
        self.assertFalse(self.target.exists())
        self.assertEqual(review['archive_bytes'], sum(path.stat().st_size for path in self.source.iterdir()))
        self.assertEqual(review['required_free_bytes'], review['archive_bytes'] + review['scratch_bytes'])
        answer = self.cli(*self.args, '--confirm', review['archive_preview'], child=True)
        self.assertTrue(answer['verified'])
        self.assertEqual(answer['copied_bytes'], review['archive_bytes'])
        self.assertEqual((answer['restored_jobs'], answer['restored_observations']), (1, 2))
        self.assertEqual(jobs._snapshot(self.source), before)
        self.assertEqual(set(self.parent.iterdir()), {self.target})
        for path in self.source.iterdir():
            copied = self.target / path.name
            self.assertFalse(copied.samefile(path))
            self.assertEqual(copied.read_bytes(), path.read_bytes())
            if os.name == 'posix':
                self.assertEqual(copied.stat().st_mode & 0o077, 0)
        self.source.rename(self.case.root / 'source-offline')
        checked = self.cli('--partition', self.target, '--verify', '--source-sha256', self.digest, child=True)
        self.assertTrue(checked['verified'])
        self.assertEqual(checked['required_free_bytes'], review['scratch_bytes'])
        point = history_snapshots.RecoveryPoint(self.case.home, self.target, source_digest=self.digest)
        self.assertEqual(history_snapshots.review([point], scratch_parent=self.parent), ())
        self.case._restore(self.target)
        self.assertEqual(jobs._snapshot(self.case.home), original)

    def test_plain_v1_uses_archive_scratch_and_rejects_later_damage(self):
        fixture = plain.HistoryPartitionTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        fixture._seed_standard_history()
        preview = fixture._cli('--dry-run')['partition_preview']
        fixture._cli('--offline-copy', '--partition-into', str(fixture.part_dir), '--confirm', preview)
        args = ['--partition', fixture.part_dir, '--archive-into', self.target]
        review = self.cli(*args)
        with patch.object(orphans, '_restore_partition', wraps=orphans._restore_partition) as restore:
            result = self.cli(*args, '--confirm', review['archive_preview'])
        staged, scratch = restore.call_args.args
        self.assertEqual((staged.parent, scratch.parent.parent), (self.parent, self.parent))
        self.assertEqual((result['restored_observations'], result['restored_jobs']), (12, 0))
        with (self.target / partition.COLD_DB_FILENAME).open('ab') as stream:
            stream.write(b'corrupt')
        self.cli('--partition', self.target, '--verify', expected=2)

    def test_insufficient_space_before_and_after_confirmation_prevents_even_staging(self):
        plan = self.cli(*self.args)
        manifest = json.loads((self.source / partition.MANIFEST_FILENAME).read_text())
        self.assertGreaterEqual(plan['scratch_bytes'], 3 * manifest['cold']['uncompressed_bytes'])
        free = plan['required_free_bytes'] - 1
        with patch.object(archive.shutil, 'disk_usage', return_value=SimpleNamespace(free=free)), \
                patch.object(partition, '_stage_dir', side_effect=AssertionError):
            for args in (self.args, [*self.args, '--confirm', plan['archive_preview']]):
                self.assertEqual(self.cli(*args, expected=2)['error'], 'insufficient_space')
        self.assertEqual(list(self.parent.iterdir()), [])

    def test_preview_binds_source_bytes_and_target_and_never_echoes_options(self):
        token = self.cli(*self.args)['archive_preview']
        self.cli(*self.args, '--unexpected', 'private-marker', expected=2)
        self.cli('--partition', self.source, '--verify', '--source-sha256', '0' * 64, expected=2)
        self.cli('--partition', self.source, '--archive-into', self.source / 'inside', expected=2)
        self.cli('--partition', self.source, '--archive-into', self.parent / 'other',
                 '--source-sha256', self.digest, '--confirm', token, expected=2)
        file = self.source / partition.MANIFEST_FILENAME
        file.write_bytes(file.read_bytes() + b'\n')
        self.assertEqual(self.cli(*self.args, '--confirm', token, expected=2)['error'], 'preview_changed')
        self.assertFalse(self.target.exists())

    def test_corrupt_copy_failed_trial_and_publication_race_never_replace_another_directory(self):
        before = jobs._snapshot(self.source)
        args = [*self.args, '--confirm', self.cli(*self.args)['archive_preview']]
        copy = archive._copy_file

        def corrupt(src, dst, stamp):
            copy(src, dst, stamp)
            if dst.name == partition.COMPRESSED_COLD:
                with dst.open('ab') as stream:
                    stream.write(b'damaged')

        with patch.object(archive, '_copy_file', corrupt):
            self.cli(*args, expected=2)
        with patch.object(orphans, '_restore_partition', side_effect=orphans.ReportError('private-marker')):
            self.cli(*args, expected=2)
        self.assertEqual(list(self.parent.iterdir()), [])
        publish = partition._publish_directory

        def race(*args, **kwargs):
            self.target.mkdir()
            (self.target / 'other').write_bytes(b'other writer')
            return publish(*args, **kwargs)

        with patch.object(partition, '_publish_directory', race):
            self.cli(*args, expected=2)
        self.assertEqual((self.target / 'other').read_bytes(), b'other writer')
        self.assertEqual(jobs._snapshot(self.source), before)

    def test_sidecar_new_entries_and_linked_partitions_are_refused(self):
        for name in (db.DB_FILENAME + '-wal', 'private-marker'):
            (self.source / name).write_bytes(b'fixture')
            self.cli(*self.args, expected=2)
            (self.source / name).rename(self.case.root / name)
        (self.case.root / 'linked').hardlink_to(self.source / partition.MANIFEST_FILENAME)
        self.cli(*self.args, expected=2)
        self.assertFalse(self.target.exists())
