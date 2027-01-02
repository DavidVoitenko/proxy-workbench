"""Check and pin standalone Workbench backups without opening the live database."""
from __future__ import annotations

from contextlib import closing, contextmanager
from dataclasses import replace
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import tempfile

from .. import local_files as corporate_bundle
from . import db
from .backup_guard import contains_credential, path_contains_credential, unique_members
from ..paths import regular_file, unchanged_read


def _complete_schema(reader, version):
    """Derive required tables, keys and columns for the saved version locally."""
    tables = set(db.tables(reader))
    with closing(sqlite3.connect(':memory:', isolation_level=None)) as reference:
        reference.row_factory = sqlite3.Row
        context = db._MigrationContext(now=0)
        for migration in db.MIGRATIONS[:version + 1]:
            migration.apply(reference, context)
        for table in db.tables(reference):
            if version == 0 and table == 'schema_migrations':
                continue  # pre-versioning Workbench
            required = set(db.columns(reference, table))
            if version == 0 and table == 'candidate_meta':
                required.discard('source')
            if (table not in tables or not required <= set(db.columns(reader, table))
                    or db.primary_key(reference, table) != db.primary_key(reader, table)):
                return False
    return True


def _saved_counts(reader):
    """Count saved memberships per private list, including archived lists."""
    tables = set(db.tables(reader))
    counts = dict(private_lists=None, private_entries=None, profiles=None, schedules=None)
    if 'collections' in tables:
        counts['private_lists'] = reader.execute(
            "SELECT count(*) FROM collections WHERE kind='private'").fetchone()[0]
        if 'membership' in tables:
            counts['private_entries'] = reader.execute("""
                SELECT coalesce(sum((SELECT count(*) FROM membership WHERE collection_id=c.id)), 0)
                FROM collections c WHERE c.kind='private'""").fetchone()[0]
    for table in ('profiles', 'schedules'):
        if table in tables:
            counts[table] = reader.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
    return counts


def _same_artifact(original, current):
    return (regular_file(current) and current.st_nlink == 1 and os.path.samestat(original, current)
            and current.st_size == original.st_size and current.st_mtime_ns == original.st_mtime_ns
            and current.st_ctime_ns == original.st_ctime_ns)


class _Rejected(ValueError):
    """A local pair cannot be used. Only the reason code goes into the report."""


@contextmanager
def _checked_reader(manifest):
    path = Path(manifest.path)
    original = path.lstat()
    if not regular_file(original) or original.st_nlink != 1:
        raise _Rejected('linked_file')
    if not db.verify_backup(manifest, deep=False) or not _same_artifact(original, path.lstat()):
        raise _Rejected('checksum_mismatch')
    # A read-only WAL connection can still create sidecars. Inspect only
    # the standalone main file after checking for pending work.
    uri = path.as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True)) as reader:
        if not _same_artifact(original, path.lstat()):
            raise _Rejected('checksum_mismatch')
        reader.execute('PRAGMA trusted_schema=OFF')
        reader.execute('PRAGMA temp_store=MEMORY')
        if (reader.execute('PRAGMA integrity_check(1)').fetchone() != ('ok',)
                or db.read_header(reader) != (manifest.schema_version, manifest.application_id)):
            raise _Rejected('invalid_database')
        if (manifest.application_id not in (0, db.APPLICATION_ID)
                or not 0 <= manifest.schema_version <= db.SCHEMA_VERSION
                or not _complete_schema(reader, manifest.schema_version)):
            raise _Rejected('incompatible_database')
        if reader.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise _Rejected('invalid_database')
        if db.database_contains_credentials(reader):
            raise _Rejected('credentials_detected')
        yield reader
    if not _same_artifact(original, path.lstat()):
        raise _Rejected('checksum_mismatch')


def _check(manifest, *, counts=None):
    try:
        with _checked_reader(manifest) as reader:
            if counts is not None:
                saved = _saved_counts(reader)
    except _Rejected as exc:
        return str(exc)
    if counts is not None:
        counts[manifest.sha256] = saved
    return None


def _pair(artifact, *, restored=False):
    """Validate before BackupManifest.from_dict can round or coerce JSON values."""
    def independent_file(path):
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)):
            raise _Rejected('linked_file')
        if not stat.S_ISREG(info.st_mode):
            raise _Rejected('missing_file')
        return info

    companion = db.manifest_path(artifact)
    original = independent_file(artifact)
    before = independent_file(companion)
    for suffix in ('-journal', '-wal'):
        try:
            info = Path(str(artifact) + suffix).lstat()
        except FileNotFoundError:
            continue
        if not regular_file(info) or info.st_nlink != 1 or info.st_size:
            raise _Rejected('pending_changes')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(companion, flags), 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not regular_file(opened) or not os.path.samestat(before, opened):
            raise _Rejected('invalid_manifest')
        raw = stream.read(65537)
        if (len(raw) > 65536 or len(raw) != before.st_size
                or not unchanged_read(before, opened, os.fstat(stream.fileno()), companion.lstat())):
            raise _Rejected('invalid_manifest')
    data = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_members)
    if (not isinstance(data, dict)
            or any(type(data[key]) is not int for key in
                   ('bytes', 'schema_version', 'application_id', 'manifest_schema'))
            or data['manifest_schema'] != db.MANIFEST_SCHEMA
            or type(data['created_at']) not in (int, float)
            or not math.isfinite(data['created_at']) or data['created_at'] < 0
            or any(not isinstance(data[key], str) for key in
                   ('path', 'source_path', 'reason', 'tool', 'sha256'))
            or len(data['sha256']) != 64 or any(c not in '0123456789abcdef' for c in data['sha256'])):
        raise _Rejected('invalid_manifest')
    # Original backups may have been moved. A published restore, however,
    # must identify the exact destination and the selected local source.
    if restored and (data['path'] != str(artifact) or data['reason'] != 'restore'
                     or data['tool'] not in ('VACUUM INTO', 'backup API')):
        raise _Rejected('invalid_manifest')
    current = independent_file(artifact)
    if data['bytes'] <= 0 or data['bytes'] != original.st_size or data['bytes'] != current.st_size:
        raise _Rejected('size_mismatch')
    if not _same_artifact(original, current):
        raise _Rejected('checksum_mismatch')
    manifest = db.BackupManifest.from_dict(dict(data, path=str(artifact)))
    return manifest, hashlib.sha256(raw).hexdigest()


def pair_id(manifest, metadata):
    """Distinguish exact selections even across identical copies."""
    return hashlib.sha256(json.dumps([manifest.path, metadata]).encode()).hexdigest()


def _selected_manifest(artifact, sha256, selection):
    artifact = corporate_bundle.local_path(artifact)
    if contains_credential(artifact.name):
        raise ValueError('unsafe backup name')
    manifest, metadata = _pair(artifact)
    if manifest.sha256 != sha256 or pair_id(manifest, metadata) != selection:
        raise _Rejected('selection_changed')
    return manifest


def checked_pair(artifact, sha256, selection):
    """Recheck only the exact file and adjacent manifest selected in Desktop."""
    manifest = _selected_manifest(artifact, sha256, selection)
    if _check(manifest):
        raise ValueError('backup changed')
    return manifest


def _idle_pair(path):
    """Only compare standalone, idle files. Pin both identities across the entire scan."""
    corporate_bundle.local_path(path)
    for suffix in ('-wal', '-journal', '-shm'):
        try:
            Path(str(path) + suffix).lstat()
        except FileNotFoundError:
            continue
        raise _Rejected('pending_changes')
    return path.lstat(), db.manifest_path(path).lstat()


def _require_same_pair(path, before):
    if not all(_same_artifact(a, b) for a, b in zip(before, _idle_pair(path))):
        raise _Rejected('pair_changed')


def verify_restore(data, target, sha256, selection, *, source=None):
    """Compare the reviewed backup with an existing restore, never following manifest paths."""
    result = {'ok': False, 'applied': False, 'status': 'unconfirmed',
              'backup_sha256': None, 'restored_sha256': None}
    try:
        directory = corporate_bundle.local_path(data / db.BACKUP_DIRNAME)
        target = corporate_bundle.local_path(target)
        workspace = directory.parent
        active = workspace.lstat()
        if (not corporate_bundle._real_directory(directory.lstat())
                or not corporate_bundle._real_directory(target.lstat())
                or target.is_relative_to(workspace) or workspace.is_relative_to(target)
                or any(os.path.samestat(active, p.lstat()) for p in (target, *target.parents))
                or path_contains_credential(target)):
            raise _Rejected('invalid_target')

        destination = target / db.DB_FILENAME
        target_before = _idle_pair(destination)
        restored, _ = _pair(destination, restored=True)
        if source is not None and source != restored.source_path:
            raise _Rejected('wrong_source')
        # CLI supplies only the opaque pair ID. Match a local directory
        # entry by spelling. Never resolve or open a path from the JSON.
        artifact = next((p for p in directory.iterdir() if str(p) == restored.source_path), None)
        if artifact is None:
            raise _Rejected('wrong_source')
        source_before = _idle_pair(artifact)
        original = _selected_manifest(artifact, sha256, selection)
        _require_same_pair(artifact, source_before)
        with _checked_reader(original) as reader:
            result['backup_sha256'] = original.sha256
            _require_same_pair(destination, target_before)
            with _checked_reader(restored) as copy:
                matched = db._matching_snapshot(reader, copy)
        _require_same_pair(artifact, source_before)
        _require_same_pair(destination, target_before)
        result.update(ok=matched, status='match' if matched else 'different', restored_sha256=restored.sha256)
    except _Rejected as exc:
        result['reason'] = str(exc)
    except (OSError, RuntimeError, sqlite3.Error, db.DbError, ValueError, TypeError, KeyError, OverflowError):
        result['reason'] = 'pair_unavailable'
    return result


def inspect_pairs(directory, *, before=None, first_only=False, sha256=None, counts=None, pair_ids=None):
    """Check local pairs newest first, breaking timestamp ties by filename."""
    try:
        directory = corporate_bundle.local_path(directory)
        info = directory.lstat()
    except FileNotFoundError:
        return [], []
    if not corporate_bundle._real_directory(info):
        raise ValueError('invalid backup directory')
    # An unreadable manifest has no trustworthy timestamp. Account for such
    # entries separately, including orphaned standard .bak files.
    names = set()
    for item in directory.iterdir():
        if item.name.endswith(db.MANIFEST_SUFFIX):
            names.add(item.name[:-len(db.MANIFEST_SUFFIX)])
        elif item.name.endswith('.bak'):
            names.add(item.name)
    candidates, skipped, verified = [], [], []
    for name in sorted(names):
        if (name in ('', '.', '..') or not name.isprintable() or contains_credential(name)):
            skipped.append(dict(name=None, reason='unsafe_name'))
            continue
        artifact = directory / name
        try:
            manifest, metadata = _pair(artifact)
        except _Rejected as exc:
            reason = str(exc)
        except FileNotFoundError:
            reason = 'missing_file'
        except OSError:
            reason = 'unreadable_file'
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
            reason = 'invalid_manifest'
        else:
            candidates.append((manifest, metadata))
            continue
        skipped.append(dict(name=name, reason=reason))
    for candidate, metadata in sorted(candidates, key=lambda item: -item[0].created_at):
        if sha256 is not None and candidate.sha256 != sha256:
            continue
        if before is not None and candidate.created_at >= before:
            skipped.append(dict(name=Path(candidate.path).name, reason='at_or_after_cutoff'))
            continue
        try:
            reason = _check(candidate, counts=counts)
        except OSError:
            reason = 'unreadable_file'
        except (sqlite3.Error, ValueError, RecursionError, OverflowError):
            reason = 'invalid_database'
        if reason is None:
            if pair_ids is not None:
                pair_ids[candidate.path] = pair_id(candidate, metadata)
            verified.append(candidate)
            if first_only:
                break
        else:
            skipped.append(dict(name=Path(candidate.path).name, reason=reason))
    return verified, skipped


def select(directory, *, before=None, sha256=None, counts=None, pair_ids=None):
    """Stop deep verification at the first usable backup during recovery."""
    verified, skipped = inspect_pairs(directory, before=before, first_only=True, sha256=sha256,
                                     counts=counts, pair_ids=pair_ids)
    return (verified[0] if verified else None), skipped


def destination_parent(target):
    """Locate the volume even when the requested path has missing ancestors."""
    for parent in target.parents:
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if not corporate_bundle._real_directory(info):
            raise ValueError('invalid destination parent')
        return parent
    raise ValueError('no destination volume')


def recovery_space(manifest, parent):
    # The private, checksum-pinned input is itself the physical snapshot.
    # Older SQLite also needs the backup API scratch file and a journal.
    uri = Path(manifest.path).as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True)) as reader:
        page = reader.execute('PRAGMA page_size').fetchone()[0]
        pages = reader.execute('PRAGMA page_count').fetchone()[0]
        free = reader.execute('PRAGMA freelist_count').fetchone()[0]
    rebuild = pages - free if sqlite3.sqlite_version_info >= (3, 27) else 3 * pages
    return manifest.bytes + (rebuild + 2) * page, shutil.disk_usage(parent).free


def plan_digest(manifest, target, parent, *, before=None, sha256=None):
    """Bind approval to the local artifact, its metadata and the output path."""
    current, metadata = _pair(Path(manifest.path))
    if current != manifest:
        raise ValueError('backup changed')
    info = parent.lstat()
    payload = ['last-good-v2', manifest.path, manifest.sha256, metadata,
               str(target), str(parent), info.st_dev, info.st_ino]
    if before is not None:
        payload.append({'before': before})
    if sha256 is not None:
        if manifest.sha256 != sha256:
            raise ValueError('backup changed')
        payload.append({'sha256': sha256})
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def restore(manifest, target, confirmation, anchor, *, before=None, sha256=None, selection=None):
    """Rebuild from private, checksum-pinned bytes before publishing the result."""
    if plan_digest(manifest, target, anchor, before=before, sha256=sha256) != confirmation:
        raise ValueError('backup changed')
    target.parent.mkdir(parents=True, exist_ok=True)
    parent = target.parent.lstat()
    with (corporate_bundle._directory(target.parent) as fd,
          tempfile.TemporaryDirectory(prefix='.pwb-recovery-', dir=target.parent) as temp):
        source = Path(temp) / 'source.sqlite'
        # SQLite reopens by path. Do not let a changed source or a newly
        # introduced WAL supply different rows after confirmation.
        shutil.copyfile(manifest.path, source)
        if not db.verify_backup(replace(manifest, path=str(source)), deep=False):
            raise ValueError('backup changed')
        ready = Path(temp) / 'ready'
        # Reuse the normal VACUUM INTO path directly on the private copy.
        # db.restore would make a redundant second physical snapshot here.
        rebuilt = db.create_backup(source, ready, name=db.DB_FILENAME, reason='restore', verify=True)
        with (closing(db.connect(source, read_only=True)) as reader,
              closing(db.connect(rebuilt.path, read_only=True)) as copy):
            if not db._matching_snapshot(reader, copy):
                raise ValueError('restore verification failed')
        destination = target / db.DB_FILENAME
        result = replace(rebuilt, path=str(destination), source_path=manifest.path)
        db.write_json(db.manifest_path(rebuilt.path), result.to_dict())
        # Desktop pins one specific pair. CLI selectors must also account
        # for a newer matching backup appearing during the rebuild.
        if selection is not None:
            latest = checked_pair(Path(manifest.path), sha256, selection)
        else:
            latest, _ = select(Path(manifest.path).parent, before=before, sha256=sha256)
        if (latest != manifest
                or plan_digest(manifest, target, anchor, before=before, sha256=sha256) != confirmation):
            raise ValueError('backup changed')
        # Verify the actual pair left on disk after rewriting the paths.
        if (db.as_manifest(rebuilt.path) != result
                or not db.verify_backup(rebuilt, deep=False)):
            raise ValueError('incomplete restore')
        ready.chmod(0o700)
        if (target.resolve() != target or not os.path.samestat(parent, target.parent.lstat())
                or fd is not None and not os.path.samestat(parent, os.fstat(fd))):
            raise ValueError('destination changed')
        corporate_bundle._publish(fd, ready if fd is None else ready.relative_to(target.parent),
                                  target if fd is None else target.name)
        return result
