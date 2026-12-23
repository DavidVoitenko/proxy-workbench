"""Review redundant pre-partition SQLite copies without modifying the recovery set."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from . import partition as history, orphans
from proxy_workbench.base.paths import regular_file


@dataclass(frozen=True)
class RecoveryPoint:
    original_dir: Path
    partition_dir: Path
    pinned: bool = False
    retired: bool = False
    source_digest: str | None = None


def _snapshot(point):
    archive = history._partition_snapshot(point.partition_dir)
    if point.retired:
        if not point.source_digest or any(os.path.lexists(point.original_dir / (db.DB_FILENAME + suffix))
                                          for suffix in ('', *history._SIDECARS)):
            raise orphans.ReportError('Unexpected retired original or missing source digest.')
        return archive, None
    stamps = orphans._snapshot(point.original_dir)
    if (point.original_dir / db.DB_FILENAME).stat().st_nlink != 1:
        raise orphans.ReportError('Original databases must be independent files.')
    return archive, stamps


def review(points, *, keep_latest=1, scratch_parent=None):
    """Return original DB paths reproducible from preserved, tested recovery sets.

    No partition, sidecar or directory is a candidate. Supply every point,
    including retired ones with its independently recorded source digest.
    A review is valid only for the unchanged stopped copies.
    """
    candidates, _, _ = _verified(points, keep_latest, scratch_parent)
    return candidates


def _verified(points, keep_latest, scratch_parent=None):
    if type(keep_latest) is not int or keep_latest < 1:
        raise ValueError('Keep at least one original database.')
    points = tuple(points)
    seen = set()
    with ExitStack() as stack:
        for point in points:
            if type(point.pinned) is not bool or type(point.retired) is not bool:
                raise ValueError('Invalid recovery point flags.')
            for folder in (point.original_dir, point.partition_dir):
                if not history._plain_directory(folder) or folder.resolve() in seen:
                    raise orphans.ReportError('Each recovery point needs separate directories.')
                seen.add(folder.resolve())
            orphans._guard_existing_locks(point.original_dir, stack)
        scratch = Path(tempfile.gettempdir() if scratch_parent is None else scratch_parent).resolve()
        if any(scratch.is_relative_to(folder) for folder in seen):
            raise orphans.ReportError('Use a temporary folder outside the recovery set.')
        try:
            before = [_snapshot(point) for point in points]
            dates = []
            for point in points:
                manifest = history._validate_manifest(point.partition_dir / history.MANIFEST_FILENAME,
                                                        error_cls=orphans.ReportError)
                stamp = manifest.get('created_at')
                if not history._is_finite_ts(stamp):
                    raise orphans.ReportError('Missing or invalid recovery date.')
                dates.append(stamp)
                with tempfile.TemporaryDirectory(dir=scratch) as tmp:
                    target = Path(tmp) / 'restored.sqlite3'
                    result = orphans._restore_partition(point.partition_dir, target)
                    digest = result['source_snapshot_sha256']
                    if not result['verified'] or (point.source_digest is not None and digest != point.source_digest):
                        raise orphans.ReportError('Recovery point does not match the recorded source.')
                    if not point.retired:
                        original = point.original_dir / db.DB_FILENAME
                        with closing(sqlite3.connect(original.absolute().as_uri() + '?mode=ro&immutable=1',
                                                     uri=True, timeout=0)) as conn:
                            conn.execute('PRAGMA trusted_schema = OFF')
                            if history._full_snapshot_digest(conn) != digest:
                                raise orphans.ReportError('Restored history differs from the original database.')
            if before != [_snapshot(point) for point in points]:
                raise orphans.ReportError('Recovery set changed during verification.')
        except (ValueError, sqlite3.Error, OSError):
            raise orphans.ReportError('Cannot verify recovery set.') from None
    # Keep ties at the cutoff. Missing or corrupt dependencies abort the
    # entire review above, even if they belong to an older retired point.
    cutoff = sorted(dates, reverse=True)[keep_latest - 1] if len(dates) >= keep_latest else 0
    if any(point.retired and (point.pinned or stamp >= cutoff) for point, stamp in zip(points, dates)):
        raise orphans.ReportError('A required original is already missing.')
    candidates = tuple(point.original_dir / db.DB_FILENAME for point, stamp in zip(points, dates)
                       if not point.pinned and not point.retired and stamp < cutoff)
    return candidates, before, dates


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Standard usage errors can repeat user-supplied paths and digests.
        raise ValueError('invalid review options')


def _points(args):
    if any(not value.strip() for pair in args.point for value in pair):
        raise ValueError('empty directory')
    numbers = set(range(1, len(args.point) + 1))
    pinned = set(args.pin)
    retired = {int(number): digest for number, digest in args.retired}
    if (len(retired) != len(args.retired) or not (pinned | retired.keys()) <= numbers
            or pinned.intersection(retired) or any(not history._is_sha256_hex(v) for v in retired.values())):
        raise ValueError('invalid point selection')
    return [RecoveryPoint(Path(source).absolute(), Path(archive).absolute(),
                          pinned=i in pinned, retired=i in retired, source_digest=retired.get(i))
            for i, (source, archive) in enumerate(args.point, 1)]


def _inventory(points):
    """Count all regular files, including settings left in retired folders."""
    roots = [folder for point in points for folder in (point.original_dir, point.partition_dir)]
    resolved = {folder.resolve(strict=True) for folder in roots}
    if len(resolved) != len(roots) or any(resolved.intersection(folder.parents) for folder in resolved):
        raise orphans.ReportError('Recovery point directories must not overlap.')
    files = {}
    while roots:
        path = roots.pop()
        info = path.lstat()
        if corporate_bundle._real_directory(info):
            roots.extend(path.iterdir())
        elif regular_file(info) and info.st_nlink == 1:
            files[path] = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        else:
            raise orphans.ReportError('Cannot account for linked or nonregular files.')
    return files


def _budget(rows, dates, current, limit):
    savings = sum(row['potential_savings_bytes'] for row in rows)
    minimum = current - savings
    planned = current
    candidates = []
    for _, row in sorted(zip(dates, rows), key=lambda pair: pair[0]):
        if planned <= limit:
            break
        if row['potential_savings_bytes']:
            candidates.append(row['number'])
            planned -= row['potential_savings_bytes']
    return dict(limit_bytes=limit, current_bytes=current, minimum_bytes=minimum,
                unavoidable_excess_bytes=max(0, minimum - limit), within_budget=current <= limit,
                achievable=minimum <= limit, planned_retained_bytes=planned, candidate_points=candidates)


def _report(points, keep_latest, budget_bytes=None):
    if budget_bytes is not None and (type(budget_bytes) is not int or budget_bytes < 1):
        raise ValueError('Budget must be a positive number of bytes.')
    files = _inventory(points) if budget_bytes is not None else None
    redundant, stamps, dates = _verified(points, keep_latest)
    candidates = set(redundant)
    rows = []
    for number, point in enumerate(points, 1):
        original = point.original_dir / db.DB_FILENAME
        archive, source = stamps[number - 1]
        size = 0 if source is None else source[0][2]
        status = ('retired' if point.retired else 'pinned' if point.pinned else
                  'redundant' if original in candidates else 'keep')
        rows.append(dict(number=number, status=status, original_database_bytes=size,
                         partition_bytes=sum(stamp[2] for stamp in archive[1]),
                         potential_savings_bytes=size if original in candidates else 0))
    risks = ['all_partition_files_required', 'original_settings_required']
    if candidates:
        risks.append('discarding_original_reduces_redundancy')
    if any(p.retired for p in points):
        risks.append('retired_point_depends_on_archive')
    report = dict(mode='review_only', verified=True, keep_latest=keep_latest, points=rows, risks=risks,
                  potential_savings_bytes=sum(row['potential_savings_bytes'] for row in rows), deleted=0)
    if files is not None:
        if _inventory(points) != files:
            raise orphans.ReportError('Recovery file inventory changed during review.')
        report['budget'] = _budget(rows, dates, sum(item[2] for item in files.values()), budget_bytes)
        if not report['budget']['achievable']:
            risks.append('budget_below_required_bytes')
    return report


def main(argv=None):
    """Report only numbered points. Never echo paths, hashes or database content."""
    parser = _Parser(prog='proxy-workbench history-snapshots', allow_abbrev=False,
                     description='Verify stopped offline snapshots and report redundant original databases.')
    parser.add_argument('--point', nargs=2, action='append', required=True, metavar=('ORIGINAL_DIR', 'PARTITION_DIR'),
                        help='pair of folders, repeat for each point, numbered from 1')
    parser.add_argument('--keep-latest', type=int, default=1, metavar='N',
                        help='keep at least N newest originals, including ties (default 1)')
    parser.add_argument('--budget-bytes', type=int, metavar='N',
                        help='plan for a positive total size in bytes across all supplied directories')
    parser.add_argument('--pin', type=int, action='append', default=[], metavar='NUMBER',
                        help='keep this numbered original regardless of its age, repeatable')
    parser.add_argument('--retired', nargs=2, action='append', default=[], metavar=('NUMBER', 'SOURCE_SHA256'),
                        help='already absent original and its recorded logical snapshot digest, repeatable')
    try:
        args = parser.parse_args(argv)
        points = _points(args)
        result = _report(points, args.keep_latest, args.budget_bytes)
    except (ValueError, OSError, TypeError, sqlite3.Error, OverflowError, RuntimeError, orphans.ReportError):
        print(json.dumps(dict(mode='review_only', verified=False, error='review_refused', deleted=0)))
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
