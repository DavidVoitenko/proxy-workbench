"""Offline verification of every local backup, including incomplete pairs."""
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
import os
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


class VerifyAll(unittest.TestCase):
    setUp = previous.LastGood.setUp
    invoke = previous.LastGood.invoke
    make = previous.LastGood.make

    def test_read_only_process_reports_older_damage_and_never_creates_sidecars(self):
        first = self.make('first.bak', 1)
        with Path(first.path).open('r+b') as stream:
            stream.write(b'broken')
        self.make('middle.bak', 2)
        self.make('recent.bak', 3)
        self.source.write_bytes(b'broken live database')
        before = {p: p.read_bytes() for p in self.data.rglob('*') if p.is_file()}
        for folder in (self.directory, self.data):
            folder.chmod(0o555)
            self.addCleanup(folder.chmod, 0o700)
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'backup', 'verify',
                                 '--all', '--json', '--data', str(self.data)],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertFalse(report['ok'] or report['applied'])
        self.assertEqual(report['checked'], 3)
        self.assertEqual(report['selected']['name'], 'recent.bak')
        self.assertEqual([r['name'] for r in report['verified']], ['recent.bak', 'middle.bak'])
        self.assertEqual(report['skipped'], [dict(name='first.bak', reason='checksum_mismatch')])
        self.assertEqual({p: p.read_bytes() for p in self.data.rglob('*') if p.is_file()}, before)
        self.assertEqual(self.invoke('verify', '--last-good')['selected'], report['selected'])

    def test_duplicate_content_is_verified_independently_with_a_stable_winner(self):
        good = self.make('z.bak', 3)
        other = self.directory / 'a.sqlite'
        other.write_bytes(Path(good.path).read_bytes())
        replace(good, path=str(other)).write()
        db.write_json(db.manifest_path(other), dict(good.to_dict(), path='/untrusted/elsewhere'))
        with patch.object(recovery, '_check', wraps=recovery._check) as inspect:
            report = self.invoke('verify', '--all')
        self.assertEqual(inspect.call_count, 2)
        self.assertTrue(report['ok'])
        self.assertEqual(report['checked'], 2)
        self.assertEqual(report['selected']['name'], 'a.sqlite')
        self.assertEqual(report['verified'][1]['duplicate_of'], 'a.sqlite')
        self.assertNotIn('untrusted', str(report))
        human = self.invoke('verify', '--all', human=True)
        for name in ('a.sqlite', 'z.bak'):
            self.assertIn(name, human)
        other.write_bytes(b'x' * good.bytes)
        self.assertEqual(self.invoke('verify', '--all', rc=2)['selected']['name'], 'z.bak')

    def test_empty_missing_or_incomplete_pairs(self):
        self.data.rename(self.home / 'offline')
        report = self.invoke('verify', '--all', rc=2)
        self.assertFalse(self.data.exists())
        self.assertEqual(report['reason'], 'no_backups')
        self.directory.mkdir(parents=True)
        self.assertEqual(self.invoke('verify', '--all', rc=2)['checked'], 0)
        (self.directory / 'orphan.bak').touch()
        db.manifest_path(self.directory / 'missing.bak').write_text('{}')
        bad = self.directory / 'broken.bak'
        bad.touch()
        db.manifest_path(bad).write_bytes(b'{')
        (self.directory / 'token=private239.bak').touch()
        report = self.invoke('verify', '--all', rc=2)
        self.assertFalse(report['ok'])
        self.assertIsNone(report['selected'])
        self.assertEqual(report['checked'], 4)
        self.assertNotIn('private239', str(report))
        self.assertCountEqual([row['reason'] for row in report['skipped']],
                              ['missing_file', 'missing_file', 'invalid_manifest', 'unsafe_name'])

    def test_matching_hash_does_not_hide_incompatible_or_private_backups(self):
        old = self.home / 'legacy.sqlite'
        with closing(legacy_database(old)) as conn:
            conn.commit()
        db.create_backup(old, self.directory, name='legacy.bak', now=1)
        for sql, name in [('DROP TABLE profiles', 'schema.bak'),
                          ('''UPDATE profiles SET config='{"password":"private239"}' ''', 'sensitive.bak')]:
            item = self.make(name, 2)
            with closing(sqlite3.connect(item.path, isolation_level=None)) as conn:
                conn.execute(sql)
            replace(item, bytes=Path(item.path).stat().st_size, sha256=db.sha256_file(item.path)).write()
        pending = self.make('pending.bak', 3)
        Path(pending.path + '-journal').write_bytes(b'pending')
        report = self.invoke('verify', '--all', rc=2)
        self.assertEqual(report['selected']['schema_version'], 0)
        self.assertCountEqual([row['reason'] for row in report['skipped']],
                              ['pending_changes', 'credentials_detected', 'incompatible_database'])
        self.assertNotIn('private239', str(report))

    @unittest.skipIf(os.name == 'nt', 'symlink privilege')
    def test_linked_files_and_folders_are_refused(self):
        item = self.make('copy.bak', 3)
        os.link(item.path, self.home / 'outside')
        alias = self.directory / 'alias.bak'
        alias.symlink_to(item.path)
        report = self.invoke('verify', '--all', rc=2)
        self.assertEqual([r['reason'] for r in report['skipped']], ['linked_file', 'linked_file'])
        for path in (self.directory, self.data):
            path.symlink_to(path.rename(self.home / ('saved-' + path.name)), target_is_directory=True)
            self.assertEqual(self.invoke('verify', '--all', rc=2)['reason'], 'unavailable_directory')

    def test_incompatible_options_rejected_before_creating_workspace(self):
        for args in [('get',), ('backup', 'preview'), ('backup', 'restore', '--apply'),
                     ('backup', 'verify', 'more'), ('backup', 'verify', '--last-good'),
                     ('backup', 'verify', '--before', '1970-01-01T00:00:10Z'),
                     ('backup', 'verify', '--apply'), ('backup', 'verify', '--all'),
                     ('backup', 'verify', '--to-data', str(self.target))]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main([*args, '--all', '--data', str(self.home / 'missing')])
                self.assertEqual(caught.exception.code, 2)
        self.assertFalse(self.target.exists())
        self.assertFalse((self.home / 'missing').exists())
