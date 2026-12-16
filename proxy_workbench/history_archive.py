"""Copy a complete stopped history partition to a new directory without deleting the source."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import hashlib
import hmac
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat

from . import backup_guard, db, history_partition as partition, history_snapshots, orphans


def _snapshot(folder):
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode):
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
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(source, flags | getattr(os, 'O_BINARY', 0)), 'rb') as src:
        info = os.fstat(src.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != stamp):
            raise ValueError
        with destination.open('xb') as dst:
            os.chmod(destination, 0o600)
            remaining = info.st_size
            while remaining:
                chunk = src.read(min(remaining, 1024 * 1024))
                if not chunk or dst.write(chunk) != len(chunk):
                    raise OSError
                remaining -= len(chunk)
            if src.read(1):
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


def _run(args):
    verify = args.verify
    if (not args.partition.strip() or args.partition.startswith(('//', '\\\\')) or '://' in args.partition
            or verify and args.confirm is not None):
        raise ValueError
    source = Path(args.partition).absolute()
    if source.is_symlink() or not source.is_dir():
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
        unpack = cold.get('uncompressed_bytes', 0)
        # Match restore_partition's two databases and eight spare pages,
        # conservatively assuming SQLite's largest possible page size.
        scratch = unpack + 2 * (manifest['compact']['bytes'] + (unpack or cold['bytes'])) + 8 * 65536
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
            staged, _, copied = _inspect(stage, digest)
            if copied != hashes:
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
    parser.add_argument('--source-sha256', help='independently recorded logical snapshot digest')
    parser.add_argument('--confirm', metavar='ARCHIVE_PREVIEW', help='copy the exact reviewed partition')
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
