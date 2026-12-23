"""Windows file snapshots and durable history publication, using only local fixtures."""
from contextlib import ExitStack
import hashlib
import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import backup_recovery, db
from proxy_workbench.proxies.history import (
    archive as history_archive, partition as history_partition, snapshots as history_snapshots,
)
from proxy_workbench.sites import integrity, integrity_batch
from proxy_workbench.delivery import offline_kit
from proxy_workbench.proxies.history import orphans
from proxy_workbench.base import paths
from proxy_workbench.proxies.sources import bundle as source_bundle
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.proxies.history import test_history_partition as history_fixture


def _windows_os(**overrides):
    # Keep real file I/O and avoid changing os.name for pathlib or other threads.
    return SimpleNamespace(**(vars(os) | {'name': 'nt', 'O_BINARY': getattr(os, 'O_BINARY', 0)} | overrides))


class WindowsHistory(unittest.TestCase):
    def test_partition_and_restore_require_writable_fsync_without_truncation(self):
        case = history_fixture.HistoryPartitionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        moved, *_ = case._seed_standard_history()
        ticket = case._cli('--dry-run')['partition_preview']
        args = '--offline-copy', '--partition-into', str(case.part_dir), '--confirm', ticket
        synced = []

        def reopen(path, flags, *args, **kwargs):
            if Path(path).is_file():
                if not flags & (os.O_WRONLY | os.O_RDWR):
                    raise PermissionError('Windows cannot flush a read-only handle')
                self.assertFalse(flags & (os.O_CREAT | os.O_TRUNC))
                synced.append(Path(path).name)
            return os.open(path, flags, *args, **kwargs)

        windows = _windows_os(open=reopen)
        with patch.object(history_partition, 'os', windows):
            with patch.object(windows, 'fsync', side_effect=OSError('flush failed')):
                case._cli(*args, expected=2)
            self.assertFalse(case.part_dir.exists())
            synced.clear()
            case._cli(*args)
            result = case._cli('--offline-copy', '--restore-partition-into', str(case.restored_db),
                               data_dir=case.part_dir)
        self.assertEqual(len(synced), 4)
        self.assertTrue(result['verified'])
        self.assertEqual(result['restored_observations'], len(moved))


class WindowsSnapshots(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.root / 'sources.json'
        self.raw = b'{"schema_version":1,"sources":[{"kind":"http","url":"https://list.invalid/a"}]}'
        self.path.write_bytes(self.raw)
        self.enterContext(patch.object(paths, 'os', _windows_os()))

    def samples(self, module, *, change=None):
        # Windows can expose creation time in lstat. Only fstat's change time
        # then tells us about a metadata edit while the file stayed open.
        calls = {'path': 0, 'handle': 0}

        def sample(info, source):
            calls[source] += 1
            ctime = 55 if source == 'path' else 200
            if change == source and calls[source] == 2:
                ctime += 1
            return SimpleNamespace(st_mode=info.st_mode, st_dev=info.st_dev, st_ino=info.st_ino,
                                   st_nlink=info.st_nlink, st_size=info.st_size, st_mtime_ns=info.st_mtime_ns,
                                   st_birthtime_ns=55, st_ctime_ns=ctime)

        return patch.object(module, 'os', _windows_os(lstat=lambda path: sample(os.lstat(path), 'path'),
                                                      fstat=lambda fd: sample(os.fstat(fd), 'handle')))

    def test_integrity_and_source_readers_check_both_timestamp_pairs(self):
        for module, call, error in (
            (integrity, lambda: integrity.read_reference(self.path, stable=True), integrity.IntegrityError),
            (integrity, lambda: integrity._read_bundle_reference(
                self.path, max_bytes=1024, remaining_total=1024, index=1), integrity.IntegrityError),
            (source_bundle, lambda: source_bundle.load_bundle(self.path), source_bundle.BundleError),
        ):
            with self.subTest(module=module.__name__), self.samples(module):
                self.assertTrue(call())
            for change in ('path', 'handle'):
                with self.subTest(module=module.__name__, change=change), self.samples(module, change=change):
                    with self.assertRaises(error):
                        call()

    def test_archive_copy_accepts_comparable_times_and_refuses_a_handle_change(self):
        info = self.path.stat()
        stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, 55)
        with self.samples(history_archive):
            history_archive._copy_file(self.path, self.root / 'copy', stamp)
        self.assertEqual((self.root / 'copy').read_bytes(), self.raw)
        with self.samples(history_archive, change='handle'), self.assertRaises(ValueError):
            history_archive._copy_file(self.path, self.root / 'other', stamp)

    @staticmethod
    def provisional(info):
        fields, named = info.__reduce__()[1]
        named['st_mtime_ns'] -= 100
        return os.stat_result(fields, named)

    def test_closed_file_timestamp_for_catalog_stream_and_workspace(self):
        windows = _windows_os(fstat=lambda fd: self.provisional(os.fstat(fd)))
        with patch.object(offline_kit, 'os', windows), ExitStack() as stack:
            stage = offline_kit._Stage(self.root, self.root.lstat(), None, stack)
            offline_kit._write_new(self.root / 'catalog.json', self.raw, stage)
            with stage.write(self.root / 'download') as stream:
                stream.write(self.raw)
            stage.check()
            (self.root / 'download').write_bytes(b'damaged')
            with self.assertRaisesRegex(offline_kit.VpnError, 'changed_file'):
                stage.check()
        created = {}
        with patch.object(workspace_transfer, 'os', windows):
            workspace_transfer._write_exclusive(None, self.root, 'workspace', self.raw, created)
        self.assertEqual(created['workspace'].st_mtime_ns, (self.root / 'workspace').stat().st_mtime_ns)

    def test_provisional_time_cannot_hide_a_same_length_edit_or_a_replacement(self):
        made = self.provisional(self.path.lstat())
        digest = hashlib.sha256(self.raw).hexdigest()
        self.assertIsNotNone(paths.closed_write_info(self.path, made, digest))
        self.path.write_bytes(b'!' * len(self.raw))
        self.assertIsNone(paths.closed_write_info(self.path, made, digest))
        self.path.rename(self.root / 'replaced')
        self.path.write_bytes(self.raw)
        self.assertIsNone(paths.closed_write_info(self.path, made, digest))

    def test_junction_never_scanned_as_a_history_folder_or_sample_directory(self):
        source = self.root / 'source'
        other = self.root / 'archive'
        source.mkdir()
        other.mkdir()
        junction = source / 'junction'
        junction.mkdir()
        fake = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
        real = Path.lstat
        point = history_snapshots.RecoveryPoint(source, other)
        with patch.object(Path, 'lstat', lambda path: fake if path == junction else real(path)):
            with self.assertRaises(orphans.ReportError):
                history_snapshots._inventory([point])
            with self.assertRaises(orphans.ReportError):
                history_partition.validate_output_dir(other, junction / 'target', error_cls=orphans.ReportError)
        with patch.object(integrity_batch, '_lstat_or_none', return_value=fake), self.assertRaises(
                integrity_batch.BatchError):
            integrity_batch.list_directory(junction)

    def test_changed_backup_companion_is_not_selected(self):
        item = db.BackupManifest(path=str(self.path), sha256=hashlib.sha256(self.raw).hexdigest(),
                                 bytes=len(self.raw), created_at=1, schema_version=db.SCHEMA_VERSION,
                                 application_id=db.APPLICATION_ID, source_path='source', reason='test', tool='test')
        item.write()
        self.assertEqual(backup_recovery._pair(self.path)[0], item)
        calls = 0

        def changed(fd):
            nonlocal calls
            calls += 1
            info = os.fstat(fd)
            fields, named = info.__reduce__()[1]
            named['st_ctime_ns'] += calls
            return os.stat_result(fields, named)

        with patch.object(backup_recovery, 'os', _windows_os(fstat=changed)):
            with self.assertRaisesRegex(ValueError, 'invalid_manifest'):
                backup_recovery._pair(self.path)
