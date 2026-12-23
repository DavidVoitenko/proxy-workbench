"""Verify an existing recovery after losing the final response, entirely offline."""
import io
import os
import sqlite3
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.__main__ import main
from tests.base.storage import test_lastgood236 as previous
from tests.base.storage import test_ownerrestore179 as private


class ExistingRecovery(unittest.TestCase):
    invoke = previous.LastGood.invoke
    make = previous.LastGood.make
    process = private.SavedCounts.process
    assert_private = private.SavedCounts.assert_private

    def setUp(self):
        previous.LastGood.setUp(self)
        self.original = self.make('hidden179.bak', 1)
        options = ('--backup-sha256', self.original.sha256, '--to-data', self.target)
        plan = self.invoke('preview', *options)
        self.pair_id = plan['selected']['pair_id']
        self.verify = ('verify-restore', *options, '--pair-id', self.pair_id)
        self.invoke('restore', *options, '--apply', '--confirm-restore', plan['restore_sha256'])
        self.restored = self.target / db.DB_FILENAME
        self.manifest = db.as_manifest(self.restored)
        self.source.rename(self.home / 'offline')

    def test_real_process_verifies_rebuilt_data_offline_without_modifying_either_folder(self):
        if self.manifest.tool == 'VACUUM INTO':
            self.assertNotEqual(self.original.sha256, self.manifest.sha256)
        for folder in (self.directory, self.data, self.target):
            folder.chmod(0o555)
            self.addCleanup(folder.chmod, 0o700)

        def state():
            return {p: (p.stat().st_mtime_ns, p.read_bytes()) for p in self.home.rglob('*') if p.is_file()}

        before = state()
        self.assertEqual(self.process(*self.verify), {
            'status': 'match', 'ok': True, 'applied': False, 'backup_sha256': self.original.sha256,
            'restored_sha256': self.manifest.sha256})
        text = self.invoke(*self.verify, human=True)
        self.assert_private(text)
        self.assertIn(self.original.sha256, text)
        self.assertIn(self.manifest.sha256, text)
        self.assertEqual(state(), before)

    def test_changed_rows_and_schema_even_with_matching_manifests(self):
        for sql in ("UPDATE profiles SET config='changed'", "CREATE TABLE another (id INTEGER)"):
            with self.subTest(sql=sql):
                with closing(sqlite3.connect(self.restored, isolation_level=None)) as conn:
                    conn.execute(sql)
                refused = self.invoke(*self.verify, rc=2)
                self.assertEqual(refused['status'], 'unconfirmed')
                self.assertIn(refused['reason'], ('checksum_mismatch', 'size_mismatch'))
                digest = db.sha256_file(self.restored)
                replace(self.manifest, bytes=self.restored.stat().st_size, sha256=digest).write()
                self.assertEqual(self.invoke(*self.verify, rc=2), {
                    'status': 'different', 'ok': False, 'applied': False, 'backup_sha256': self.original.sha256,
                    'restored_sha256': digest})
                self.restored.write_bytes(Path(self.original.path).read_bytes())
                replace(self.manifest, bytes=self.original.bytes, sha256=self.original.sha256).write()
                self.assertEqual(self.invoke(*self.verify)['status'], 'match')

    def test_cannot_substitute_an_identical_duplicate_or_changed_manifest(self):
        duplicate = self.directory / 'a.bak'
        duplicate.write_bytes(Path(self.original.path).read_bytes())
        db.manifest_path(duplicate).write_bytes(db.manifest_path(self.original.path).read_bytes())
        other, chosen = self.invoke('verify', '--all', '--counts')['verified']
        self.assertEqual(chosen['pair_id'], self.pair_id)
        self.assertNotEqual(other['pair_id'], self.pair_id)
        self.assertEqual(self.invoke(*self.verify)['status'], 'match')
        self.assertEqual(self.invoke(*self.verify[:-1], other['pair_id'], rc=2)['status'], 'unconfirmed')
        replace(self.original, reason='changed').write()
        self.assertEqual(self.invoke(*self.verify, rc=2)['status'], 'unconfirmed')
        self.original.write()
        for change in ({'path': str(self.source)}, {'source_path': str(self.source)},
                       {'source_path': str(duplicate)}, {'reason': 'manual'}):
            db.write_json(db.manifest_path(self.restored), replace(self.manifest, **change).to_dict())
            with patch.object(db, 'verify_backup', side_effect=AssertionError('unexpected database read')):
                self.assertEqual(self.invoke(*self.verify, rc=2)['status'], 'unconfirmed')
        db.manifest_path(self.restored).write_text('{"path":"private","path":"other"}')
        self.assertEqual(self.invoke(*self.verify, rc=2)['status'], 'unconfirmed')

    def test_pending_writes_and_substitutions_during_comparison(self):
        for path in (self.original.path, str(self.restored)):
            for suffix in ('-wal', '-journal', '-shm'):
                sidecar = Path(path + suffix)
                sidecar.write_bytes(b'pending')
                self.assertEqual(self.invoke(*self.verify, rc=2)['reason'], 'pending_changes')
                self.assertEqual(sidecar.read_bytes(), b'pending')
                sidecar.unlink()
        for path in (self.restored, Path(self.original.path), db.manifest_path(self.original.path),
                     db.manifest_path(self.restored)):
            def substitute(*_, path=path):
                temporary = self.home / 'new'
                temporary.write_bytes(path.read_bytes())
                temporary.replace(path)
                return True

            with patch.object(db, '_matching_snapshot', side_effect=substitute):
                self.assertEqual(self.invoke(*self.verify, rc=2)['status'], 'unconfirmed')

    @unittest.skipIf(os.name == 'nt', 'symlink privilege')
    def test_never_follow_links_or_open_the_active_database(self):
        alias = self.home / 'linked'
        alias.symlink_to(self.target, target_is_directory=True)
        with patch.object(db, 'verify_backup', side_effect=AssertionError('unexpected database read')):
            for folder in (alias, self.data, self.directory, self.home / 'missing'):
                args = tuple(folder if value == self.target else value for value in self.verify)
                self.assertEqual(self.invoke(*args, rc=2)['status'], 'unconfirmed')
            self.assertFalse((self.home / 'missing').exists())
            for path in (self.restored, db.manifest_path(self.restored)):
                moved = path.rename(self.home / path.name)
                path.symlink_to(moved)
                self.assertEqual(self.invoke(*self.verify, rc=2)['status'], 'unconfirmed')
                path.unlink()
                os.link(moved, path)
                self.assertEqual(self.invoke(*self.verify, rc=2)['status'], 'unconfirmed')
                path.unlink()
                moved.rename(path)

    def test_reject_ambiguous_or_mutating_options_before_initialization(self):
        missing = self.home / 'missing'
        for args in (self.verify[:-2], self.verify + ('--apply',), self.verify + ('--last-good',),
                     self.verify + ('--to-data', missing), self.verify + ('--pair-id', self.pair_id),
                     self.verify + ('--confirm-restore', self.pair_id), ('restore', '--pair-id', self.pair_id)):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(['backup', *map(str, args), '--data', str(missing)])
                self.assertEqual(caught.exception.code, 2)
        self.assertFalse(missing.exists())
