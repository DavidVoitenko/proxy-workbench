"""Last-good recovery through the public CLI, with synthetic local databases."""
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_recovery, db
from proxy_workbench.__main__ import main
from tests.support.offline_guard import offline_network


class LastGood(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'work'
        self.source = self.data / db.DB_FILENAME
        self.directory = self.data / db.BACKUP_DIRNAME
        self.target = self.home / 'new data'
        db.migrate(self.source)

    def invoke(self, *args, rc=0, human=False):
        out, err = io.StringIO(), io.StringIO()
        command = ['backup', *map(str, args), '--data', str(self.data)]
        if not human:
            command.append('--json')
        old = os.umask(0o077)
        try:
            with redirect_stdout(out), redirect_stderr(err):
                result = main(command)
        finally:
            os.umask(old)
        self.assertEqual(result, rc, err.getvalue() + out.getvalue())
        if human or not out.getvalue():
            return out.getvalue() + err.getvalue()
        return json.loads(out.getvalue())

    def make(self, name, created):
        with closing(db.connect(self.source)) as conn:
            conn.execute('DELETE FROM profiles')
            conn.execute("INSERT INTO profiles(id, config) VALUES (?, '{}')", (name,))
        return db.create_backup(self.source, self.directory, name=name, now=created)

    def plan(self, **kwargs):
        return self.invoke('preview', '--last-good', '--to-data', self.target, **kwargs)

    def apply(self, pin, *, target=None, rc=0):
        return self.invoke('restore', '--last-good', '--to-data', target or self.target,
                           '--apply', '--confirm-restore', pin, rc=rc)

    def test_corrupt_latest_recovers_verified_previous_without_live_database(self):
        self.make('z.bak', 1)
        wanted = self.make('a.bak', 2)
        latest = self.invoke('create')
        path = Path(latest['path'])
        with path.open('r+b') as file:
            file.write(b'damaged')
        self.source.write_bytes(b'live data, unavailable')
        before = {p: p.read_bytes() for p in self.directory.iterdir()}
        for command in ('list', 'verify'):
            report = self.invoke(command, '--last-good')
            self.assertEqual(report['selected']['name'], 'a.bak')
            self.assertEqual(report['skipped'], [dict(name=path.name, reason='checksum_mismatch')])
        preview = self.plan()
        self.assertFalse(preview['applied'])
        self.assertEqual(preview['selected']['sha256'], wanted.sha256)
        pin = preview['restore_sha256']
        self.assertIn('--confirm-restore ' + pin, self.plan(human=True))
        self.assertFalse(self.target.exists())
        result = self.apply(pin)
        self.assertTrue(result['verified'] and result['applied'])
        destination = self.target / db.DB_FILENAME
        saved = db.as_manifest(destination)
        self.assertEqual(result['manifest'], saved.to_dict())
        self.assertEqual(saved.source_path, wanted.path)
        self.assertTrue(db.verify_backup(saved))
        with closing(db.connect(destination, read_only=True)) as conn:
            self.assertEqual(conn.execute('SELECT id FROM profiles').fetchone()[0], 'a.bak')
        self.assertEqual(self.source.read_bytes(), b'live data, unavailable')
        self.assertEqual(before, {p: p.read_bytes() for p in self.directory.iterdir()})
        self.apply(pin, rc=2)

    def test_tie_and_same_bytes_cannot_silently_switch_to_a_different_copy(self):
        item = self.make('z.bak', 1)
        pin = self.plan()['restore_sha256']
        duplicate = self.directory / 'a.bak'
        duplicate.write_bytes(Path(item.path).read_bytes())
        replace(item, path=str(duplicate)).write()
        truncated = self.make('damaged.bak', 2)
        Path(truncated.path).write_bytes(b'truncated')
        with patch.object(backup_recovery, '_check', wraps=backup_recovery._check) as check:
            plan = self.plan()
        self.assertEqual(check.call_count, 1)
        self.assertEqual(plan['selected']['name'], 'a.bak')
        self.assertEqual(plan['selected']['sha256'], item.sha256)
        self.assertEqual(plan['skipped'][0]['reason'], 'size_mismatch')
        self.apply(pin, rc=2)
        self.assertFalse(self.target.exists())

    def test_pin_requires_same_selection_manifest_and_destination(self):
        first = self.make('a.bak', 1)
        pin = self.plan()['restore_sha256']
        self.apply(first.sha256, rc=2)
        other = self.home / 'other'
        self.apply(pin, target=other, rc=2)
        self.assertFalse(other.exists())
        replace(first, reason='changed').write()
        self.apply(pin, rc=2)
        first.write()
        second = self.make('b.bak', 2)
        self.apply(pin, rc=2)
        newer = self.plan()['restore_sha256']
        Path(second.path).write_bytes(b'bad')
        self.apply(newer, rc=2)
        self.assertFalse(self.target.exists())

    def test_missing_or_inapplicable_flags_never_copy_live_data(self):
        self.make('good.bak', 1)
        for args in [('restore', '--last-good', '--apply'),
                     ('restore', '--apply', '--confirm-restore', 'bad'),
                     ('preview', '--last-good', '--apply'),
                     ('rollback', '--last-good', '--apply'),
                     ('restore', 'filename', '--last-good')]:
            self.invoke(*args, '--to-data', self.target, rc=2)
        self.assertFalse(self.target.exists())
        for path in (self.data, self.directory / 'subfolder', self.home):
            self.invoke('preview', '--to-data', path, '--last-good', rc=2)
        pin = self.plan()['restore_sha256']
        self.target.mkdir()
        self.apply(pin, rc=2)
        self.assertEqual(list(self.target.iterdir()), [])

    def test_invalid_metadata_dangling_pair_and_no_good_copy(self):
        self.assertFalse(self.plan(rc=2)['ok'])
        first = self.make('only.bak', 1)
        db.manifest_path(first.path).write_bytes(b'{')
        (self.directory / 'orphan.bak').touch()
        db.manifest_path(self.directory / 'missing.bak').write_text('{}')
        preview = self.plan(rc=2)
        self.assertIsNone(preview['selected'])
        self.assertCountEqual([row['reason'] for row in preview['skipped']],
                              ['invalid_manifest', 'missing_file', 'missing_file'])
        self.assertNotIn('restore_sha256', preview)
        self.assertFalse(self.target.exists())

    def test_private_legacy_incompatible_and_bad_sqlite_skipped(self):
        self.make('ok.bak', 1)
        first = self.make('secret.bak', 2)
        marker = 'private_fixture_236'
        with closing(sqlite3.connect(first.path, isolation_level=None)) as conn:
            conn.execute('UPDATE profiles SET config=?', (json.dumps(dict(password=marker)),))
        replace(first, sha256=db.sha256_file(first.path), bytes=Path(first.path).stat().st_size).write()
        second = self.make('future.bak', 3)
        with closing(sqlite3.connect(second.path, isolation_level=None)) as conn:
            conn.execute('PRAGMA user_version=999')
        replace(second, sha256=db.sha256_file(second.path), schema_version=999).write()
        bad = self.make('bad.bak', 4)
        Path(bad.path).write_bytes(b'broken')
        replace(bad, sha256=db.sha256_file(bad.path), bytes=6).write()
        preview = self.plan()
        self.assertEqual([i['reason'] for i in preview['skipped']],
                         ['invalid_database', 'incompatible_database', 'credentials_detected'])
        self.assertNotIn(marker, str(preview))
        self.assertEqual(preview['selected']['name'], 'ok.bak')

    @unittest.skipIf(os.name == 'nt', 'symlink privilege')
    def test_links_pending_changes_and_external_manifest_paths(self):
        good = self.make('good.bak', 1)
        pending = self.make('pending.bak', 2)
        Path(pending.path + '-wal').write_bytes(b'pending')
        external = self.home / 'external.bak'
        external.write_bytes(Path(pending.path).read_bytes())
        replace(pending, path=str(external)).write()
        (self.directory / 'linked.bak').symlink_to(external)
        db.manifest_path(self.directory / 'linked.bak').symlink_to(db.manifest_path(external))
        db.write_json(db.manifest_path(good.path), dict(good.to_dict(), path=str(external)))
        preview = self.plan()
        self.assertEqual(preview['selected']['name'], 'good.bak')
        self.assertCountEqual([row['reason'] for row in preview['skipped']], ['linked_file', 'pending_changes'])
        self.assertNotIn('external.bak', str(preview))
        moved = self.directory.rename(self.home / 'elsewhere')
        self.directory.symlink_to(moved, target_is_directory=True)
        self.apply(preview['restore_sha256'], rc=2)
        self.assertFalse(self.target.exists())

    def test_publish_failure_and_destination_race_leave_no_partial_result(self):
        self.make('verified.bak', 1)
        pin = self.plan()['restore_sha256']
        publish = backup_recovery.corporate_bundle._publish
        with patch.object(backup_recovery.corporate_bundle, '_publish', side_effect=OSError):
            self.apply(pin, rc=2)
        self.assertFalse(self.target.exists())

        def create_before_rename(fd, source, destination):
            self.target.mkdir()
            publish(fd, source, destination)

        with patch.object(backup_recovery.corporate_bundle, '_publish', create_before_rename):
            self.apply(pin, rc=2)
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertEqual(list(self.home.glob('.pwb-recovery-*')), [])

    def test_source_change_during_copy_and_failed_rebuild_do_not_publish(self):
        item = self.make('chosen.bak', 1)
        pin = self.plan()['restore_sha256']

        def corrupt_copy(src, dest):
            dest.write_bytes(b'mismatched')

        with patch.object(backup_recovery.shutil, 'copyfile', side_effect=corrupt_copy):
            self.apply(pin, rc=2)
        with patch.object(db, '_matching_snapshot', return_value=False):
            self.apply(pin, rc=2)
        self.assertTrue(db.verify_backup(item))
        self.assertFalse(self.target.exists())
        self.assertEqual(list(self.home.glob('.pwb-recovery-*')), [])
