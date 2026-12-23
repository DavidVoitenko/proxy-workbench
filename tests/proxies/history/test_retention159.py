"""Check staged files once during a full trial restore."""
from collections import Counter
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import archive as history_archive, partition
from tests.proxies.history import test_history_archive137 as copies


class StagedArchive(unittest.TestCase):
    def setUp(self):
        self.fixture = copies.HistoryArchive()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        token = self.fixture.cli(*self.fixture.args)['archive_preview']
        self.args = [*self.fixture.args, '--confirm', token]

    def test_hashes_staged_databases_once_and_rechecks_after_publication(self):
        fixture = self.fixture
        with patch.object(db, 'sha256_file', wraps=db.sha256_file) as digest:
            report = fixture.cli(*self.args)
        self.assertTrue(report['verified'])
        self.assertEqual((report['restored_jobs'], report['restored_observations']), (1, 2))
        paths = [call.args[0] for call in digest.call_args_list]
        staged = Counter(path.name for path in paths if path.parent.name.startswith('.pwb-archive-'))
        self.assertEqual(staged, Counter(path.name for path in fixture.source.iterdir()))
        for path in fixture.source.iterdir():
            published = fixture.target / path.name
            self.assertIn(published, paths)
            self.assertEqual(published.read_bytes(), path.read_bytes())

    def test_changed_staged_bytes_never_reach_publication(self):
        fixture = self.fixture
        copy = history_archive._copy_file

        def change(src, dst, stamp):
            copy(src, dst, stamp)
            if dst.name == damaged:
                with dst.open('r+b') as stream:
                    stream.seek(-1, 2)
                    byte = stream.read(1)[0]
                    stream.seek(-1, 2)
                    # Replace the manifest's final newline with a space to keep its JSON valid.
                    stream.write(b' ' if damaged == partition.MANIFEST_FILENAME else bytes([byte ^ 1]))

        for damaged in (db.DB_FILENAME, partition.COMPRESSED_COLD, partition.MANIFEST_FILENAME):
            with self.subTest(damaged=damaged), patch.object(history_archive, '_copy_file', change):
                fixture.cli(*self.args, expected=2)
                self.assertEqual(list(fixture.parent.iterdir()), [])
