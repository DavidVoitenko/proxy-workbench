"""Recover the last verified backup strictly before a known bad edit."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_recovery as recovery, db
from proxy_workbench.__main__ import main
from tests.base.storage import test_lastgood236 as previous, test_recover237 as emergency


class BeforeIncident(unittest.TestCase):
    setUp = previous.LastGood.setUp
    invoke = previous.LastGood.invoke
    make = previous.LastGood.make
    process = emergency.EmergencyRecovery.process
    cutoff = '1970-01-01T00:00:10Z'

    def test_valid_newer_edits_and_broken_older_backup(self):
        self.make('old.bak', 1)
        wanted = self.make('wanted.bak', 9.25)
        broken = self.make('corrupt.bak', 9.75)
        Path(broken.path).write_bytes(b'truncated')
        self.make('exact.bak', 10)
        self.make('latest.bak', 11)
        self.source.write_bytes(b'live data unavailable')
        normal = self.invoke('list', '--last-good')
        self.assertEqual(normal['selected']['name'], 'latest.bak')
        self.assertNotIn('before_utc', normal)
        args = ('--before', self.cutoff)
        for action in ('list', 'verify'):
            with patch.object(recovery, '_check', wraps=recovery._check) as verify:
                result = self.invoke(action, '--last-good', *args)
            self.assertEqual(verify.call_count, 1)
            self.assertEqual(result['before_utc'], self.cutoff)
            self.assertEqual(result['selected']['sha256'], wanted.sha256)
            self.assertCountEqual(result['skipped'], [
                dict(name='exact.bak', reason='at_or_after_cutoff'),
                dict(name='latest.bak', reason='at_or_after_cutoff'),
                dict(name='corrupt.bak', reason='size_mismatch')])
        target = (*args, '--to-data', self.target)
        preview = self.process('preview', *target)
        pin = preview['restore_sha256']
        human = self.invoke('preview', '--last-good', *target, human=True)
        self.assertIn(f'--before {self.cutoff} --apply --confirm-restore {pin}', human)
        self.assertIn('exact.bak', human)
        restored = self.process('restore', *target, '--apply', '--confirm-restore', pin)
        self.assertTrue(restored['verified'] and restored['applied'])
        with closing(db.connect(self.target, read_only=True)) as conn:
            self.assertEqual(conn.execute('SELECT id FROM profiles').fetchone()[0], 'wanted.bak')
        self.assertEqual(self.source.read_bytes(), b'live data unavailable')

    def test_pin_binds_cutoff_even_for_same_copy(self):
        self.make('only.bak', 1)
        args = ('--last-good', '--to-data', self.target)
        pin = self.invoke('preview', *args, '--before', self.cutoff)['restore_sha256']
        for change in ((), ('--before', '1970-01-01T00:00:11Z')):
            refused = self.invoke('restore', *args, *change, '--apply', '--confirm-restore', pin, rc=2)
            self.assertEqual(refused['reason'], 'plan_mismatch')
        self.assertFalse(self.target.exists())

    def test_no_copy_before_cutoff(self):
        self.make('only.bak', 10)
        result = self.invoke('preview', '--last-good', '--before', self.cutoff, '--to-data', self.target, rc=2)
        self.assertIsNone(result['selected'])
        self.assertNotIn('restore_sha256', result)
        self.assertEqual(result['skipped'], [dict(name='only.bak', reason='at_or_after_cutoff')])
        self.assertFalse(self.target.exists())

    def test_recheck_detects_better_eligible_backup_during_rebuild(self):
        self.make('first.bak', 5)
        self.make('later.bak', 12)
        args = ('--last-good', '--before', self.cutoff, '--to-data', self.target)
        pin = self.invoke('preview', *args)['restore_sha256']
        copy = recovery.shutil.copyfile

        def newer(source, target):
            copy(source, target)
            self.make('better.bak', 8)

        with patch.object(recovery.shutil, 'copyfile', newer):
            self.invoke('restore', *args, '--apply', '--confirm-restore', pin, rc=2)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.home.glob('.pwb-recovery-*')), [])

    def test_invalid_or_misplaced_cutoffs_rejected_before_workspace_access(self):
        missing = self.home / 'absent'
        invalid = ('1970-01-01', '1970-01-01T00:00:10', '1970-01-01T00:00:10+01:00',
                   '1970-01-01T00:00:10.5Z', '2026-02-29T00:00:10Z', '1970-01-01T24:00:00Z')
        cases = [('backup', 'list', '--last-good', '--before', value) for value in invalid]
        cases.extend([('backup', 'restore', '--before', self.cutoff, '--to-data', str(self.target), '--apply'),
                      ('backup', 'verify', '--last-good', '--before', self.cutoff, '--before', self.cutoff),
                      ('get', '--before', self.cutoff)])
        for argv in cases:
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as exit_code:
                    main([*argv, '--data', str(missing)])
                self.assertEqual(exit_code.exception.code, 2)
        self.assertFalse(missing.exists())
        self.assertFalse(self.target.exists())
