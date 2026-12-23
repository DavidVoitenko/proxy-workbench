"""Copy, verify or explicitly retire an identical stopped history partition."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import stat
import sys

from proxy_workbench.base.paths import regular_file, unchanged_read
from proxy_workbench.base.storage import backup_guard, db
from proxy_workbench.base import local_files as corporate_bundle
from . import partition, snapshots as history_snapshots, orphans


def _snapshot(folder):
    info = folder.lstat()
    if not corporate_bundle._real_directory(info):
        raise ValueError
    cold, stamps = partition._partition_snapshot(folder)
    names = (db.DB_FILENAME, cold, partition.MANIFEST_FILENAME)
    if set(os.listdir(folder)) != set(names):
        raise ValueError
    return (info.st_dev, info.st_ino), dict(zip(names, stamps))


def _inspect(folder, expected):
    before = _snapshot(folder)
    manifest = partition._validate_manifest(folder / partition.MANIFEST_FILENAME, error_cls=orphans.ReportError)
    if (not partition._is_finite_ts(manifest.get('created_at')) or backup_guard.contains_credential(manifest)
            or expected is not None and manifest['source_snapshot_sha256'] != expected):
        raise ValueError
    hashes = {}
    for entry in (manifest['compact'], manifest['cold']):
        name = entry['filename']
        if name not in before[1] or before[1][name][2] != entry['bytes']:
            raise ValueError
        hashes[name] = db.sha256_file(folder / name)
        if hashes[name] != entry['sha256']:
            raise ValueError
    hashes[partition.MANIFEST_FILENAME] = db.sha256_file(folder / partition.MANIFEST_FILENAME)
    if _snapshot(folder) != before:
        raise ValueError
    return before, manifest, hashes


def _copy_file(source, destination, stamp):
    before = os.lstat(source)
    if (not regular_file(before) or before.st_nlink != 1
            or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != stamp):
        raise ValueError
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(source, flags | getattr(os, 'O_BINARY', 0)), 'rb') as src:
        info = os.fstat(src.fileno())
        if (not regular_file(info) or info.st_nlink != 1 or info.st_size != before.st_size
                or not os.path.samestat(info, before)):
            raise ValueError
        with destination.open('xb') as dst:
            os.chmod(destination, 0o600)
            remaining = info.st_size
            buffer = memoryview(bytearray(min(remaining, 256 * 1024)))
            while remaining:
                count = src.readinto(buffer[:remaining])
                if not count or dst.write(buffer[:count]) != count:
                    raise OSError
                remaining -= count
            if src.read(1) or not unchanged_read(before, info, os.fstat(src.fileno()), os.lstat(source)):
                raise ValueError
            dst.flush()
            os.fsync(dst.fileno())


def _trial(folder, parent, parent_info, digest):
    # Both the restored file and the partition reader's unpack/merge work
    # stay on the archive filesystem. No full-size copy in the system temp dir.
    with partition._stage_dir(parent, parent_info, '.pwb-trial-', orphans.ReportError) as (tmp, _):
        result = orphans._restore_partition(folder, tmp / 'verified.sqlite3')
        if not result['verified'] or result['source_snapshot_sha256'] != digest:
            raise ValueError
        return dict(restored_bytes=result['database_bytes'], restored_observations=result['restored_observations'],
                    restored_jobs=result.get('restored_jobs', 0))


def _scratch_bytes(manifest):
    cold = manifest['cold']
    unpack = cold.get('uncompressed_bytes', 0)
    # Match restore_partition's two databases and eight spare pages,
    # conservatively assuming SQLite's largest possible page size.
    return unpack + 2 * (manifest['compact']['bytes'] + (unpack or cold['bytes'])) + 8 * 65536


def _migration_path(raw):
    # Refuse external macOS volumes before even inspecting their directories.
    path = Path(raw).absolute()
    if not raw.strip() or any(part.casefold() == 'volumes' for part in path.parts):
        raise ValueError
    return corporate_bundle.local_path(raw)


def _pin(stack, folder, *, exclusive):
    import fcntl
    parent = stack.enter_context(corporate_bundle._directory(folder.parent))
    handle = stack.enter_context(corporate_bundle._directory(folder.name, parent))
    for fd, path in ((parent, folder.parent), (handle, folder)):
        info = os.fstat(fd)
        if not os.path.samestat(info, path.lstat()) or info.st_mode & 0o022:
            raise ValueError
    # Opposite migrations must not both conclude that their other copy is safe.
    fcntl.flock(handle, (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
    return parent, handle


def _lock_databases(stack, folder, snapshot):
    # Partition outputs are standalone rollback-journal databases. Do not
    # open a WAL database for writing, even just to probe for live readers.
    paths = [folder / name for name in snapshot[1] if name.endswith('.sqlite3')]
    for path in paths:
        if partition._read_file_header(path)[18:20] != b'\x01\x01':
            raise ValueError
    if _snapshot(folder) != snapshot:
        raise ValueError
    for path in paths:
        conn = stack.enter_context(closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=0)))
        conn.execute('PRAGMA trusted_schema = OFF')
        conn.execute('BEGIN EXCLUSIVE')
        conn.execute('PRAGMA query_only = ON')


def _retire(source, target, original, saved, parent_fd, source_fd, report):
    """Detach without replacement, then unlink only the three pinned names."""
    hidden = '.pwb-retiring-' + secrets.token_hex(16)
    detached = source.with_name(hidden)
    remaining = dict(original[1])
    corporate_bundle._publish(parent_fd, source.name, hidden)
    try:
        partition._fsync_dir(parent_fd)
        # A concurrent replacement could have won the race to the rename.
        # Verify the moved inode and its entire inventory before each removal.
        for name in original[1]:
            if (not os.path.samestat(os.fstat(source_fd), detached.lstat())
                    or os.path.lexists(source) or _snapshot(target) != saved
                    or set(os.listdir(source_fd)) != remaining.keys()):
                raise ValueError
            for entry, stamp in remaining.items():
                info = os.stat(entry, dir_fd=source_fd, follow_symlinks=False)
                if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                        or (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != stamp):
                    raise ValueError
            os.unlink(name, dir_fd=source_fd)
            remaining.pop(name)
            report['deleted'] += 1
        if not os.path.samestat(os.fstat(source_fd), detached.lstat()):
            raise ValueError
        os.rmdir(hidden, dir_fd=parent_fd)
        partition._fsync_dir(parent_fd)
    except (OSError, ValueError, RuntimeError):
        # Never recursively clean the detached directory. Before the first
        # unlink, put it back only if the original name is still free.
        if not report['deleted']:
            try:
                corporate_bundle._publish(parent_fd, hidden, source.name)
                partition._fsync_dir(parent_fd)
            except (OSError, RuntimeError):
                pass
        return dict(report, error='migration_interrupted', verified=False)
    return dict(report, verified=True, removed_bytes=report['archive_bytes'])


def _migrate(args):
    if sys.platform != 'darwin' and not sys.platform.startswith('linux'):
        raise ValueError
    source, target = map(_migration_path, (args.partition, args.migrate_to))
    if source == target or source in target.parents or target in source.parents:
        raise ValueError
    with ExitStack() as stack:
        parent_fd, source_fd = _pin(stack, source, exclusive=True)
        archive_parent_fd, archive_fd = _pin(stack, target, exclusive=False)
        original, manifest, hashes = _inspect(source, args.source_sha256)
        digest = manifest['source_snapshot_sha256']
        saved, _, copied = _inspect(target, digest)
        if hashes != copied or original[0] == saved[0]:
            raise ValueError
        required = _scratch_bytes(manifest)
        free = shutil.disk_usage(target.parent).free
        report = dict(mode='migration_preview' if args.confirm is None else 'migration',
                      archive_bytes=sum(row[2] for row in original[1].values()),
                      allocated_bytes=sum(os.stat(name, dir_fd=source_fd, follow_symlinks=False).st_blocks * 512
                                          for name in original[1]),
                      required_free_bytes=required, available_bytes=free, deleted=0, verified=False)
        if free < required:
            return dict(report, error='insufficient_space')
        parents = [(os.fstat(fd).st_dev, os.fstat(fd).st_ino) for fd in (parent_fd, archive_parent_fd)]
        approval = json.dumps(['history-migrate-v1', str(source), str(target), parents, original, saved,
                               hashes, args.source_sha256], sort_keys=True, separators=(',', ':'))
        token = hashlib.sha256(approval.encode('ascii')).hexdigest()
        if args.confirm is not None and not hmac.compare_digest(token, args.confirm):
            return dict(report, error='preview_changed')
        report.update(_trial(target, target.parent, os.fstat(archive_parent_fd), digest))
        # Complete all content reads before taking SQLite locks. On POSIX a
        # second open/close of a database can release process-wide file locks.
        for folder, snapshot, parent, fd in ((source, original, parent_fd, source_fd),
                                             (target, saved, archive_parent_fd, archive_fd)):
            if (not os.path.samestat(os.fstat(parent), folder.parent.lstat())
                    or not os.path.samestat(os.fstat(fd), folder.lstat())):
                raise ValueError
            current, _, checksums = _inspect(folder, digest)
            if current != snapshot or checksums != hashes:
                raise ValueError
        if args.confirm is not None:
            for name in saved[1]:
                partition._fsync_file(target / name)
        _lock_databases(stack, source, original)
        _lock_databases(stack, target, saved)
        if _snapshot(source) != original or _snapshot(target) != saved:
            raise ValueError
        if args.confirm is None:
            return dict(report, migration_preview=token, verified=True)
        partition._fsync_dir(archive_fd)
        partition._fsync_dir(archive_parent_fd)
        return _retire(source, target, original, saved, parent_fd, source_fd, report)


def _run(args):
    if args.migrate_to is not None:
        return _migrate(args)
    verify = args.verify
    if (not args.partition.strip() or args.partition.startswith(('//', '\\\\')) or '://' in args.partition
            or verify and args.confirm is not None):
        raise ValueError
    source = Path(args.partition).absolute()
    if not partition._plain_directory(source):
        raise ValueError
    source = source.resolve(strict=True)
    target = source if verify else partition.validate_output_dir(
        source, args.archive_into, error_cls=orphans.ReportError)
    parent = target.parent
    parent_info = parent.stat()
    with ExitStack() as stack:
        orphans._guard_existing_locks(source, stack)
        before, manifest, hashes = _inspect(source, args.source_sha256)
        digest = manifest['source_snapshot_sha256']
        archive_bytes = sum(stamp[2] for stamp in before[1].values())
        cold = manifest['cold']
        scratch = _scratch_bytes(manifest)
        required = scratch + (0 if verify else archive_bytes)
        free = shutil.disk_usage(parent).free
        mode = 'verify' if verify else ('preview' if args.confirm is None else 'archive')
        report = dict(mode=mode,
                      archive_bytes=archive_bytes, scratch_bytes=scratch, required_free_bytes=required,
                      available_bytes=free, deleted=0, verified=False)
        if free < required:
            return dict(report, error='insufficient_space')
        if verify:
            trial = _trial(source, parent, parent_info, digest)
            if _snapshot(source) != before:
                raise ValueError
            return dict(report, verified=True, **trial)

        report['same_filesystem'] = before[0][0] == parent_info.st_dev
        approval = json.dumps(['history-archive-v1', str(source), before, hashes, args.source_sha256,
                               str(target), parent_info.st_dev, parent_info.st_ino],
                              sort_keys=True, separators=(',', ':')).encode('ascii')
        token = hashlib.sha256(approval).hexdigest()
        if args.confirm is None:
            return dict(report, archive_preview=token)
        if not hmac.compare_digest(token, args.confirm):
            return dict(report, error='preview_changed')

        with partition._stage_dir(parent, parent_info, '.pwb-archive-', orphans.ReportError) as (stage, fd):
            for name, stamp in before[1].items():
                _copy_file(source / name, stage / name, stamp)
            # Pin the exact approved manifest. The trial hashes both staged
            # databases against it before opening them, so avoid a second scan.
            staged = _snapshot(stage)
            name = partition.MANIFEST_FILENAME
            if staged[1][name][2] != before[1][name][2] or db.sha256_file(stage / name) != hashes[name]:
                raise ValueError
            trial = _trial(stage, parent, parent_info, digest)
            if _snapshot(source) != before or _snapshot(stage) != staged:
                raise ValueError
            partition.validate_output_dir(source, target, parent_info=parent_info, error_cls=orphans.ReportError)
            partition._publish_directory(stage, target, parent_fd=fd, parent_info=parent_info,
                                         error_cls=orphans.ReportError, cold_filename=cold['filename'])
        # Reopen by the final name. Never remove an existing or published directory.
        if _inspect(target, digest)[2] != hashes or _snapshot(source) != before:
            raise ValueError
        return dict(report, verified=True, copied_bytes=archive_bytes, **trial)


def _parser() -> argparse.ArgumentParser:
    parser = history_snapshots._Parser(prog='proxy-workbench history-archive',
                                       description=__doc__, allow_abbrev=False)
    parser.add_argument('--partition', required=True, metavar='DIR', help='complete offline partition')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--archive-into', metavar='NEW_DIR', help='new directory outside the source')
    action.add_argument('--verify', action='store_true', help='test restoration of an existing partition')
    action.add_argument('--migrate-to', metavar='EXISTING_ARCHIVE',
                        help='review removal of the local partition after testing an identical archive')
    parser.add_argument('--source-sha256', help='independently recorded logical snapshot digest')
    parser.add_argument('--confirm', metavar='PREVIEW', help='confirm the exact copy or migration preview')
    return parser


def main(argv=None):
    try:
        result = _run(_parser().parse_args(argv))
    except (ValueError, TypeError, OSError, sqlite3.Error, OverflowError, RuntimeError, orphans.ReportError):
        # Paths, SQL errors, individual records and supplied digests stay private.
        result = dict(verified=False, deleted=0, error='archive_refused')
    print(json.dumps(result, indent=2))
    return 2 if 'error' in result else 0


if __name__ == '__main__':
    raise SystemExit(main())
