"""Local disaster recovery with a missing or damaged live database."""
from contextlib import closing
from dataclasses import replace
import errno
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_recovery as recovery, db
from tests.base.storage import test_lastgood236 as previous
from tests.support.workbench_support import legacy_database


class EmergencyRecovery(unittest.TestCase):
    setUp = previous.LastGood.setUp
    invoke = previous.LastGood.invoke
    make = previous.LastGood.make
    plan = previous.LastGood.plan
    apply = previous.LastGood.apply

    def process(self, action, *args, code=0, crash=False):
        launch = [sys.executable, '-B', '-m', 'proxy_workbench']
        if crash:
            # Kill the process after verification, just before the exclusive
            # rename. No finally block gets to remove the staging directory.
            launch = [sys.executable, '-B', '-c', """
import os, runpy
from proxy_workbench.base import local_files as corporate_bundle
corporate_bundle._publish = lambda *args: os._exit(93)
runpy.run_module('proxy_workbench', run_name='__main__')
"""]
        result = subprocess.run([*launch, 'backup', action, '--last-good', '--data', str(self.data),
                                 '--json', *map(str, args)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        return json.loads(result.stdout) if result.stdout else None

    def test_missing_workspace_and_read_only_source_never_create_database_or_lock(self):
        self.data.rename(self.home / 'offline')
        self.assertIsNone(self.process('list', code=2)['selected'])
        self.assertFalse(self.data.exists())
        self.source = self.home / 'offline' / db.DB_FILENAME
        first = self.make('old.bak', 10)
        bad = self.make('new.bak', 20)
        Path(bad.path).write_bytes(b'interrupted')
        self.data.chmod(0o555)
        self.addCleanup(self.data.chmod, 0o700)
        self.assertEqual(self.process('verify')['selected']['sha256'], first.sha256)
        args = ('--to-data', self.target)
        preview = self.process('preview', *args)
        self.assertEqual(preview['skipped'], [dict(name='new.bak', reason='size_mismatch')])
        restored = self.process('restore', *args, '--apply', '--confirm-restore', preview['restore_sha256'])
        self.assertTrue(restored['verified'])
        self.assertEqual(list(self.data.iterdir()), [self.directory])
        self.assertEqual({x.name for x in self.target.iterdir()},
                         {db.DB_FILENAME, db.DB_FILENAME + db.MANIFEST_SUFFIX})
        with closing(db.connect(self.target, read_only=True)) as conn:
            self.assertEqual(conn.execute('SELECT id FROM profiles').fetchone()[0], 'old.bak')

    def test_interrupted_restore_can_retry_with_fresh_plan(self):
        self.make('first.bak', 1)
        second = self.make('second.bak', 2)
        self.source.write_bytes(b'live file is corrupt')
        target = ('--to-data', self.target)
        pin = self.process('preview', *target)['restore_sha256']
        args = (*target, '--apply', '--confirm-restore')
        self.process('restore', *args, pin, crash=True, code=93)
        self.assertFalse(self.target.exists())
        staging, = self.home.glob('.pwb-recovery-*')
        self.assertTrue((staging / 'ready' / db.DB_FILENAME).is_file())
        Path(second.path).write_bytes(b'damaged after crash')
        refused = self.process('restore', *args, pin, code=2)
        self.assertEqual(refused['reason'], 'plan_mismatch')
        self.assertNotIn('restore_sha256', refused)
        self.assertFalse(self.target.exists())
        preview = self.process('preview', *target)
        result = self.process('restore', *args, preview['restore_sha256'])
        self.assertEqual(result['selected']['name'], 'first.bak')
        self.assertTrue(db.verify_backup(db.as_manifest(self.target / db.DB_FILENAME)))
        self.assertEqual(self.source.read_bytes(), b'live file is corrupt')
        self.assertTrue(staging.exists())

    def test_incomplete_schema_and_broken_references_even_with_correct_hash(self):
        self.make('good.bak', 1)
        for i, sql in enumerate(('DROP TABLE profiles', 'ALTER TABLE profiles RENAME COLUMN config TO wrong',
                                 "INSERT INTO membership(collection_id,endpoint_id,origin) VALUES ('x','y','test')"), 2):
            item = self.make(f'{i}.bak', i)
            with closing(sqlite3.connect(item.path, isolation_level=None)) as conn:
                conn.execute('PRAGMA foreign_keys=OFF')
                conn.execute(sql)
            replace(item, sha256=db.sha256_file(item.path), bytes=Path(item.path).stat().st_size).write()
        plan = self.plan()
        self.assertEqual(plan['selected']['name'], 'good.bak')
        self.assertEqual([i['reason'] for i in plan['skipped']],
                         ['invalid_database', 'incompatible_database', 'incompatible_database'])

    def test_unavailable_files_and_invalid_manifest_types_dont_block_older_pair(self):
        self.make('good.bak', 1)
        unavailable = self.make('unavailable.bak', 2)
        malformed = self.make('malformed.bak', 3)
        metadata = db.manifest_path(malformed.path)
        original = metadata.read_text()
        digest = db.sha256_file

        def limited(path):
            if str(path) == unavailable.path:
                raise PermissionError
            return digest(path)

        with patch.object(db, 'sha256_file', limited):
            for text in (original.replace('{', '{"created_at": 10,', 1),
                         json.dumps(dict(malformed.to_dict(), created_at='999')),
                         json.dumps(dict(malformed.to_dict(), bytes=malformed.bytes + 0.5)),
                         json.dumps(dict(malformed.to_dict(), manifest_schema=True))):
                metadata.write_text(text)
                report = self.invoke('verify', '--last-good')
                self.assertEqual(report['selected']['name'], 'good.bak')
                self.assertCountEqual([row['reason'] for row in report['skipped']],
                                      ['invalid_manifest', 'unreadable_file'])

    def test_legacy_backup_is_still_recoverable(self):
        old = self.home / 'pre-versioned.sqlite'
        with closing(legacy_database(old)) as conn:
            conn.execute("INSERT INTO profiles VALUES ('legacy','{}')")
            conn.commit()
        db.create_backup(old, self.directory)
        self.apply(self.plan()['restore_sha256'])
        with closing(db.connect(self.target, read_only=True)) as conn:
            self.assertEqual(db.read_header(conn), (0, 0))
            self.assertEqual(conn.execute('SELECT id FROM profiles').fetchone()[0], 'legacy')

    def test_space_checked_before_staging_and_failure_during_copy_is_clean(self):
        item = self.make('large.bak', 1)
        self.target = self.home / 'new' / 'workspace'
        plan = self.plan()
        self.assertGreaterEqual(plan['required_bytes'], 2 * item.bytes)
        with (patch.object(recovery.shutil, 'disk_usage', return_value=SimpleNamespace(free=item.bytes)),
              patch.object(recovery.shutil, 'copyfile') as copy):
            refused = self.plan(rc=2)
            self.assertEqual(refused['reason'], 'insufficient_space')
            self.assertNotIn('restore_sha256', refused)
            self.assertFalse(self.apply(plan['restore_sha256'], rc=2)['applied'])
            copy.assert_not_called()
        self.assertFalse(self.target.parent.exists())
        with patch.object(recovery.shutil, 'copyfile', side_effect=OSError(errno.ENOSPC, 'full')):
            full = self.apply(plan['restore_sha256'], rc=2)
            self.assertEqual(full['reason'], 'insufficient_space')
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.target.parent.iterdir()), [])
        self.assertTrue(db.verify_backup(item))

    def test_incomplete_output_at_publication_is_never_accepted(self):
        item = self.make('ok.bak', 1)
        pin = self.plan()['restore_sha256']
        write = db.write_json

        def truncated_manifest(path, payload):
            if payload.get('source_path') == item.path:
                Path(path).write_bytes(b'{')
                return
            write(path, payload)

        with patch.object(db, 'write_json', truncated_manifest):
            self.apply(pin, rc=2)
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.home.glob('.pwb-recovery-*')), [])

    def test_destination_parent_replaced_or_selection_changes_during_copy(self):
        self.make('only.bak', 1)
        parent = self.home / 'destination'
        parent.mkdir()
        self.target = parent / 'new'
        pin = self.plan()['restore_sha256']
        parent.rename(self.home / 'previous')
        parent.mkdir()
        self.apply(pin, rc=2)
        self.assertFalse(self.target.exists())
        pin = self.plan()['restore_sha256']
        copy = recovery.shutil.copyfile

        def newer(source, target):
            copy(source, target)
            self.make('new.bak', 2)

        with patch.object(recovery.shutil, 'copyfile', newer):
            self.apply(pin, rc=2)
        self.assertEqual(list(parent.iterdir()), [])

    @unittest.skipIf(os.name == 'nt', 'hard links depend on the volume')
    def test_hard_link_to_outside_data_is_never_selected(self):
        item = self.make('linked.bak', 1)
        os.link(item.path, self.home / 'external')
        self.assertEqual(self.plan(rc=2)['skipped'], [dict(name='linked.bak', reason='linked_file')])
