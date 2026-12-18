"""Select and pin a standalone Workbench backup without opening the live database."""
from __future__ import annotations

from contextlib import closing
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from . import corporate_bundle, db
from .backup_guard import contains_credential


def _check(manifest):
    if not db.verify_backup(manifest, deep=False):
        return 'checksum_mismatch'
    # A read-only WAL connection can still create sidecars. Only inspect the
    # checksummed main file, after local_backup_manifest ruled out pending work.
    uri = Path(manifest.path).as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True)) as reader:
        if (reader.execute('PRAGMA integrity_check').fetchone() != ('ok',)
                or db.read_header(reader) != (manifest.schema_version, manifest.application_id)):
            return 'invalid_database'
        if (manifest.application_id not in (0, db.APPLICATION_ID)
                or not 0 <= manifest.schema_version <= db.SCHEMA_VERSION
                or not {'candidates', 'results'} <= set(db.tables(reader))):
            return 'incompatible_database'
        if db.database_contains_credentials(reader):
            return 'credentials_detected'
    return None


def _pair_failure(artifact):
    companion = db.manifest_path(artifact)
    try:
        if artifact.is_symlink() or companion.is_symlink():
            return 'linked_file'
        if not artifact.is_file() or not companion.is_file():
            return 'missing_file'
        for suffix in ('-journal', '-wal'):
            journal = Path(str(artifact) + suffix)
            if journal.is_symlink() or (journal.exists() and journal.stat().st_size):
                return 'pending_changes'
        if companion.stat().st_size <= 65536 and db.as_manifest(companion).bytes != artifact.stat().st_size:
            return 'size_mismatch'
    except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
        pass
    return 'invalid_manifest'


def select(directory):
    """Inspect local pairs in manifest time order, with deterministic ties."""
    directory = Path(directory)
    if directory.is_symlink() or directory.resolve() != directory:
        raise ValueError('linked backup directory')
    if not directory.exists():
        return None, []
    # An unreadable manifest has no trustworthy timestamp. Account for such
    # entries separately, including orphaned standard .bak files.
    names = set()
    for item in directory.iterdir():
        if item.name.endswith(db.MANIFEST_SUFFIX):
            names.add(item.name[:-len(db.MANIFEST_SUFFIX)])
        elif item.name.endswith('.bak'):
            names.add(item.name)
    candidates, skipped = [], []
    for name in sorted(names):
        if (name in ('', '.', '..') or not name.isprintable() or contains_credential(name)):
            skipped.append(dict(name=None, reason='unsafe_name'))
            continue
        artifact = directory / name
        try:
            manifest = db.local_backup_manifest(artifact)
            if manifest.manifest_schema != db.MANIFEST_SCHEMA:
                raise ValueError
        except (OSError, ValueError, TypeError, KeyError, RecursionError, OverflowError):
            skipped.append(dict(name=name, reason=_pair_failure(artifact)))
            continue
        candidates.append(manifest)
    for candidate in sorted(candidates, key=lambda m: -m.created_at):
        try:
            reason = _check(candidate)
        except (sqlite3.Error, OSError, ValueError, RecursionError, OverflowError):
            reason = 'invalid_database'
        if reason is None:
            return candidate, skipped
        skipped.append(dict(name=Path(candidate.path).name, reason=reason))
    return None, skipped


def plan_digest(manifest, target):
    """Bind approval to the local artifact, its metadata and the output path."""
    metadata = db.sha256_file(db.manifest_path(manifest.path))
    payload = ['last-good-v1', manifest.path, manifest.sha256, metadata, str(target)]
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def restore(manifest, target, confirmation):
    """Rebuild from private, checksum-pinned bytes before publishing the result."""
    target.parent.mkdir(parents=True, exist_ok=True)
    parent = target.parent.lstat()
    with (corporate_bundle._directory(target.parent) as fd,
          tempfile.TemporaryDirectory(prefix='.pwb-recovery-', dir=target.parent) as temp):
        source = Path(temp) / 'source.sqlite'
        # SQLite reopens by path. Do not let a changed source or a newly
        # introduced WAL supply different rows after confirmation.
        if db.local_backup_manifest(manifest.path) != manifest:
            raise ValueError('backup changed')
        shutil.copyfile(manifest.path, source)
        if (not db.verify_backup(replace(manifest, path=str(source)), deep=False)
                or plan_digest(manifest, target) != confirmation):
            raise ValueError('backup changed')
        ready = Path(temp) / 'ready'
        report = db.restore(source, ready, apply=True, reason='restore')
        if not report.verified:
            raise ValueError('restore verification failed')
        destination = target / db.DB_FILENAME
        result = replace(report.manifest, path=str(destination), source_path=manifest.path)
        db.write_json(db.manifest_path(report.manifest.path), result.to_dict())
        # Commit the pair in one exclusive rename. A competing writer must
        # never observe a target containing just the manifest or lose its own
        # empty directory in a race after preview.
        ready.chmod(0o700)
        if (target.resolve() != target or not os.path.samestat(parent, target.parent.lstat())
                or fd is not None and not os.path.samestat(parent, os.fstat(fd))):
            raise ValueError('destination changed')
        if (db.local_backup_manifest(manifest.path) != manifest
                or plan_digest(manifest, target) != confirmation):
            raise ValueError('backup changed')
        corporate_bundle._publish(fd, ready if fd is None else ready.relative_to(target.parent),
                                  target if fd is None else target.name)
        return result
