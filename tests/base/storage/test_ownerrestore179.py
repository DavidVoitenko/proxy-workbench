"""Choose an older verified local database after an accidental deletion."""
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_recovery as recovery, db
from proxy_workbench.__main__ import main
from tests.base.storage import test_lastgood236 as previous
from tests.support.workbench_support import legacy_database


class SavedCounts(unittest.TestCase):
    setUp = previous.LastGood.setUp
    invoke = previous.LastGood.invoke
    make = previous.LastGood.make

    def process(self, *args, rc=0):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'backup',
                                 *map(str, args), '--data', str(self.data), '--json'],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, rc, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')
        self.assert_private(result.stdout)
        return json.loads(result.stdout)

    def assert_private(self, text):
        for value in (str(self.home), 'hidden179', '127.0.0.1', '.bak'):
            self.assertNotIn(value, text)

    def test_compare_then_restore_before_deletion_without_live_db_or_writable_backups(self):
        with closing(db.connect(self.source)) as conn:
            conn.executescript("""
                INSERT INTO collections(id,name,kind,archived_at) VALUES
                    ('a','hidden179','private',NULL), ('b','archived','private',10);
                INSERT INTO endpoints(id,canonical) VALUES
                    ('1','http://127.0.0.1:8001'), ('2','http://127.0.0.1:8002');
                INSERT INTO membership(collection_id,endpoint_id,origin) VALUES
                    ('a','1','manual'), ('a','2','manual'), ('b','1','manual');
                INSERT INTO profiles(id,config) VALUES ('hidden179','{}');
                INSERT INTO schedules(id,enabled) VALUES ('hidden179',0);
            """)
            conn.execute("INSERT INTO membership(collection_id,endpoint_id,origin) VALUES (?,'1','manual')",
                         (db.PUBLIC_COLLECTION_ID,))
            conn.commit()
        old = db.create_backup(self.source, self.directory, name='hidden179.bak', now=1)
        with closing(db.connect(self.source)) as conn:
            conn.executescript("""
                DELETE FROM membership WHERE collection_id IN ('a','b');
                DELETE FROM collections WHERE kind='private';
                DELETE FROM profiles;
                DELETE FROM schedules;
            """)
        new = db.create_backup(self.source, self.directory, name='empty.bak', now=2)
        db.write_json(db.manifest_path(old.path), dict(old.to_dict(), path=new.path, source_path='hidden179'))
        (self.directory / 'hidden179-orphan.bak').touch()
        self.source.rename(self.home / 'offline')
        before = {p: p.read_bytes() for p in self.data.rglob('*') if p.is_file()}
        for folder in (self.directory, self.data):
            folder.chmod(0o555)
            self.addCleanup(folder.chmod, 0o700)

        audit = self.process('verify', '--all', '--counts', rc=2)
        self.assertEqual(audit['checked'], 3)
        self.assertEqual(audit['skipped'], [dict(reason='missing_file')])
        self.assertEqual(audit['selected']['sha256'], new.sha256)
        latest, earlier = audit['verified']
        self.assertEqual(latest['counts'], dict(private_lists=0, private_entries=0, profiles=0, schedules=0))
        self.assertEqual(earlier['counts'], dict(private_lists=2, private_entries=3, profiles=1, schedules=1))
        self.assertEqual(earlier['sha256'], old.sha256)
        text = self.invoke('verify', '--all', '--counts', human=True, rc=2)
        self.assert_private(text)
        self.assertIn(old.sha256, text)
        self.assertIn('1970-01-01T00:00:01Z', text)

        args = ('--backup-sha256', earlier['sha256'], '--to-data', self.target)
        preview = self.process('preview', *args)
        self.assertEqual(preview['selected'], earlier)
        text = self.invoke('preview', *args, human=True)
        self.assert_private(text)
        self.assertIn(f"--backup-sha256 {old.sha256} --apply --confirm-restore {preview['restore_sha256']}", text)
        self.assertFalse(self.target.exists())
        report = self.process('restore', *args, '--apply', '--confirm-restore', preview['restore_sha256'])
        self.assertTrue(report['verified'] and report['applied'])
        restored = db.as_manifest(self.target / db.DB_FILENAME)
        self.assertEqual(restored.source_path, old.path)
        self.assertEqual(restored.sha256, report['restored_sha256'])
        with closing(db.connect(self.target, read_only=True)) as conn:
            self.assertEqual(conn.execute("SELECT name FROM collections WHERE id='a'").fetchone()[0], 'hidden179')
            self.assertEqual(conn.execute("SELECT count(*) FROM membership").fetchone()[0], 4)
        self.assertEqual(before, {p: p.read_bytes() for p in self.data.rglob('*') if p.is_file()})

    def test_legacy_counts_are_unknown_only_for_absent_tables(self):
        source = self.home / 'legacy.sqlite'
        with closing(legacy_database(source)) as conn:
            conn.execute("INSERT INTO profiles VALUES ('hidden179','{}')")
            conn.commit()
        legacy = db.create_backup(source, self.directory)
        audit = self.invoke('verify', '--all', '--counts')
        self.assertEqual(audit['selected']['counts'],
                         dict(private_lists=None, private_entries=None, profiles=1, schedules=None))
        args = ('--backup-sha256', legacy.sha256.upper(), '--to-data', self.target)
        plan = self.invoke('preview', *args)
        self.assertEqual(plan['selected'], audit['selected'])
        self.invoke('restore', *args, '--apply', '--confirm-restore', plan['restore_sha256'])
        with closing(db.connect(self.target, read_only=True)) as conn:
            self.assertEqual(db.read_header(conn), (0, 0))

    def test_duplicated_hash_binds_specific_file_and_skips_corrupt_duplicates(self):
        item = self.make('z.bak', 1)
        args = ('--backup-sha256', item.sha256, '--to-data', self.target)
        pin = self.invoke('preview', *args)['restore_sha256']
        other = self.directory / 'a.bak'
        other.write_bytes(Path(item.path).read_bytes())
        replace(item, path=str(other)).write()
        audit = self.invoke('verify', '--all', '--counts')
        self.assert_private(str(audit))
        self.assertTrue(audit['verified'][1]['duplicate'])
        refused = self.invoke('restore', *args, '--apply', '--confirm-restore', pin, rc=2)
        self.assertEqual(refused['reason'], 'plan_mismatch')
        self.assertFalse(self.target.exists())
        other.write_bytes(b'x' * item.bytes)
        preview = self.invoke('preview', *args)
        self.assertEqual(preview['skipped'], [dict(reason='checksum_mismatch')])
        self.assertEqual(preview['restore_sha256'], pin)
        copy = recovery.shutil.copyfile

        def replace_after_snapshot(source, target):
            copy(source, target)
            other.write_bytes(Path(source).read_bytes())

        with patch.object(recovery.shutil, 'copyfile', replace_after_snapshot):
            self.invoke('restore', *args, '--apply', '--confirm-restore', pin, rc=2)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.home.glob('.pwb-recovery-*')), [])

    def test_no_fallback_to_latest_or_live_and_confirmation_cannot_change_selection(self):
        item = self.make('old.bak', 1)
        args = ('--backup-sha256', item.sha256, '--to-data', self.target)
        pin = self.invoke('preview', *args)['restore_sha256']
        self.invoke('restore', '--last-good', '--to-data', self.target, '--apply', '--confirm-restore', pin, rc=2)
        self.invoke('restore', *args, '--apply', rc=2)
        self.invoke('restore', *args, '--apply', '--confirm-restore', item.sha256, rc=2)
        self.invoke('preview', '--backup-sha256', item.sha256, '--to-data', self.directory / 'new', rc=2)
        replace(item, reason='changed').write()
        self.invoke('restore', *args, '--apply', '--confirm-restore', pin, rc=2)
        self.make('new.bak', 2)
        Path(item.path + '-wal').write_bytes(b'pending')
        refused = self.invoke('restore', *args, '--apply', '--confirm-restore', pin, rc=2)
        self.assertEqual(refused['reason'], 'no_matching_backup')
        self.assertIsNone(refused['selected'])
        self.assertNotIn('restore_sha256', refused)
        self.assertFalse(self.target.exists())

    def test_replaced_file_cannot_supply_counts_under_an_earlier_digest(self):
        older = self.make('first.bak', 1)
        later = self.make('later.bak', 2)
        swap = self.home / 'replacement'
        swap.write_bytes(Path(older.path).read_bytes())
        verify = db.verify_backup

        def replace_after_hash(manifest, **options):
            result = verify(manifest, **options)
            if manifest.path == later.path:
                swap.replace(later.path)
            return result

        with patch.object(db, 'verify_backup', replace_after_hash):
            report = self.invoke('verify', '--all', '--counts', rc=2)
        self.assertEqual(report['skipped'], [dict(reason='checksum_mismatch')])
        self.assertEqual([row['sha256'] for row in report['verified']], [older.sha256])

    def test_credentials_block_counts_and_selection_even_with_matching_hash(self):
        item = self.make('hidden179.bak', 1)
        with closing(sqlite3.connect(item.path, isolation_level=None)) as conn:
            conn.execute("""UPDATE profiles SET config='{"password":"hidden179"}'""")
        item = replace(item, bytes=Path(item.path).stat().st_size, sha256=db.sha256_file(item.path))
        item.write()
        for args in [('verify', '--all', '--counts'), ('preview', '--backup-sha256', item.sha256,
                                                       '--to-data', self.target)]:
            report = self.invoke(*args, rc=2)
            self.assert_private(str(report))
            self.assertEqual(report['skipped'], [dict(reason='credentials_detected')])
            self.assertIsNone(report['selected'])
        self.assertFalse(self.target.exists())

    def test_invalid_selection_rejected_before_workspace_creation(self):
        missing = self.home / 'absent'
        pin = ('--backup-sha256', 'a' * 64)
        for args in [('backup', 'verify', '--counts'), ('backup', 'verify', '--all', *pin),
                     ('backup', 'restore', '--backup-sha256', 'x' * 64),
                     ('backup', 'restore', '--backup-sha256', '0' * 63),
                     ('backup', 'preview', *pin, *pin), ('backup', 'preview', *pin, '--last-good'),
                     ('backup', 'restore', *pin, '--before', '1970-01-01T00:00:10Z'),
                     ('backup', 'cleanup', *pin, '--apply'), ('get', *pin)]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main([*args, '--data', str(missing)])
                self.assertEqual(caught.exception.code, 2)
        self.assertFalse(missing.exists())
