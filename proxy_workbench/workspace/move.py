"""Copy a reviewed workspace and an independent backup of the same SQLite snapshot."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing, suppress
from dataclasses import replace
from pathlib import Path

from proxy_workbench.base.storage import backup_guard, backup_recovery, db
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.paths import regular_file, unchanged_read, windows_local_path

_SETTINGS = ('gui-settings.json', 'gui-views.json', 'denylist.txt', 'gui-targets.json', 'gui-sources.json')


def _fail(reason):
    raise db.BackupError(db.E_BACKUP_FAILED, reason)


def _path(value):
    """Allow missing destination parents, never traverse a link or remote name."""
    raw = os.fspath(value)
    if (not raw or not raw.isprintable() or raw.startswith(('//', '\\')) or '://' in raw
            or '..' in Path(raw).parts or backup_guard.path_contains_credential(raw)):
        _fail('invalid workspace path')
    path = Path(raw).absolute()
    if sys.platform == 'darwin' and path.parts[1:2] in (('tmp',), ('var',)):
        path = Path('/private', *path.parts[1:])
    if os.name == 'nt' and not windows_local_path(path):
        _fail('invalid workspace path')
    if not path.name:
        _fail('invalid workspace path')
    for folder in (*reversed(path.parents), path):
        try:
            info = folder.lstat()
        except FileNotFoundError:
            break
        if not corporate_bundle._real_directory(info):
            raise db.BackupError(db.E_PATH_CONFLICT, 'expected a local directory', path=folder)
    return path


def _file(path):
    info = path.lstat()
    if not regular_file(info) or info.st_nlink != 1:
        _fail('linked or invalid workspace file')
    return info


def _settings(old):
    for name in _SETTINGS:
        path = old / name
        if not os.path.lexists(path):
            continue
        before = _file(path)
        # Bound one file in memory. All copied text must pass the same
        # credential checks as a database backup.
        if before.st_size > 32 * 1024 * 1024:
            _fail('oversized workspace setting')
        with path.open('rb') as handle:
            opened = os.fstat(handle.fileno())
            raw = handle.read(before.st_size + 1)
            if (len(raw) != before.st_size
                    or not unchanged_read(before, opened, os.fstat(handle.fileno()), path.lstat())):
                _fail('workspace settings changed')
        parsed = (json.loads(raw, object_pairs_hook=backup_guard.unique_members)
                  if name.endswith('.json') else raw.decode('utf-8-sig'))
        if backup_guard.contains_credential(parsed):
            _fail('plaintext credentials detected in workspace settings')
        yield name, raw


def _inputs(conn):
    """Copy only credential-free parts explicitly journalled by the local API."""
    if not db._table_exists(conn, 'job'):
        return
    for identifier, raw in conn.execute(
            "SELECT id,scope_json FROM job WHERE kind='import' AND state='succeeded' ORDER BY id"):
        meta = json.loads(raw or '{}').get('filters') or {}
        if 'input_owner' not in meta:
            continue
        from proxy_workbench.proxies.sources import importer
        size, digest = meta.get('input_size'), meta.get('input_sha256')
        if (type(identifier) is not str or not re.fullmatch('job-[0-9a-f]{16}', identifier)
                or type(size) is not int or not 0 < size <= importer.MAX_IMPORT_BYTES
                or type(digest) is not str or not re.fullmatch('[0-9a-f]{64}', digest)):
            _fail('invalid staged input record')
        yield identifier, size, digest, meta.get('allow_private_endpoints')


def _review(old, target):
    source = old / db.DB_FILENAME
    _file(source)
    for suffix in ('-wal', '-journal', '-shm', db.MANIFEST_SUFFIX):
        sidecar = Path(str(source) + suffix)
        if os.path.lexists(sidecar):
            _file(sidecar)
    preview = db.restore_preview(source, target, reason='data-path-move')
    files = [preview.files[0]]
    settings = dict(_settings(old))
    files.extend((name, len(raw), hashlib.sha256(raw).hexdigest()) for name, raw in settings.items())
    with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as reader:
        reader.execute('PRAGMA trusted_schema=OFF')
        inputs = list(_inputs(reader))
    files.extend(('run-inputs/' + ident + '.txt', size, digest) for ident, size, digest, _ in inputs)
    return replace(preview, files=tuple(files), total_bytes=sum(size for _, size, _ in files)), settings, inputs


def approval(preview):
    """Also bind committed WAL changes and the chosen location, including an empty target."""
    source = Path(preview.source_path)
    target = _path(preview.target_path)
    parent = backup_recovery.destination_parent(target)
    anchor = target if target.exists() else parent
    stamp = anchor.lstat()
    material = [preview.source_path, preview.target_path, preview.files, str(anchor), stamp.st_dev, stamp.st_ino]
    for suffix in ('-wal', '-journal'):
        path = Path(str(source) + suffix)
        if os.path.lexists(path) and _file(path).st_size:
            material.append([suffix, db.sha256_file(path)])
    return hashlib.sha256(json.dumps(material).encode()).hexdigest()


def _publish(ready, target, original, parent):
    with corporate_bundle._directory(target.parent) as fd:
        if (target != _path(target) or not os.path.samestat(parent, target.parent.lstat())
                or fd is not None and not os.path.samestat(parent, os.fstat(fd))):
            _fail('workspace destination changed')

        def move(src, dst):
            if fd is None:
                corporate_bundle._publish(None, src, dst)
            else:
                corporate_bundle._publish(fd, src.relative_to(target.parent), dst.relative_to(target.parent))

        if original is None:
            move(ready, target)
            return
        if not os.path.samestat(original, target.lstat()) or any(target.iterdir()):
            _fail('workspace destination is no longer empty')
        # Preserve the identity and permissions of an existing empty directory.
        # Publish the database last and never replace intervening user files.
        moved = []
        try:
            for child in sorted(ready.iterdir(), key=lambda p: p.name == db.DB_FILENAME):
                if (not os.path.samestat(original, target.lstat())
                        or {item.name for item in target.iterdir()} != {name for name, _ in moved}):
                    _fail('workspace destination changed')
                snapshot = _published_identity(child)
                move(child, target / child.name)
                moved.append((child.name, snapshot))
        except BaseException:
            # Only take back entries still identical to those just published.
            # Never sweep a user-selected folder, even if it started empty.
            for name, snapshot in reversed(moved):
                with suppress(OSError, ValueError):
                    if (os.path.samestat(original, target.lstat())
                            and _published_identity(target / name) == snapshot):
                        move(target / name, ready / name)
            raise


def _published_identity(path):
    """The copy has only files and one level of backup or input directories."""
    def stamp(info):
        return info.st_dev, info.st_ino, info.st_mode, info.st_size, info.st_mtime_ns, info.st_nlink

    info = path.lstat()
    if regular_file(info):
        return stamp(info)
    if not corporate_bundle._real_directory(info):
        raise ValueError('destination changed')
    return stamp(info), {child.name: stamp(child.lstat()) for child in path.iterdir()}


def _prepare(old, target, ready, settings, inputs, now):
    source = old / db.DB_FILENAME
    report = db.restore(source, ready, apply=True, reason='data-path-move', now=now)
    if not report.verified:
        _fail('workspace copy verification failed')
    # A second snapshot of the live database could include later commits.
    # Instead use the already rebuilt and verified file for both copies.
    saved = report.manifest
    with closing(db.connect(saved.path, read_only=True)) as reader:
        if list(_inputs(reader)) != inputs:
            _fail('staged inputs changed')
    name = db._default_backup_name('pre-data-path-move', saved.schema_version, saved.created_at)
    backup = ready / db.BACKUP_DIRNAME / name
    backup.parent.mkdir(mode=0o700)
    db._require_space(ready, saved.bytes + sum(len(v) for v in settings.values())
                      + sum(item[1] for item in inputs), backup=True)
    shutil.copyfile(saved.path, backup)
    backup.chmod(0o600)
    manifest = replace(saved, path=str(target / db.BACKUP_DIRNAME / name), reason='pre-data-path-move')
    db.write_json(db.manifest_path(backup), manifest.to_dict())
    db.write_json(db.manifest_path(saved.path), replace(saved, path=str(target / db.DB_FILENAME)).to_dict())
    for item in (backup, Path(saved.path)):
        db.manifest_path(item).chmod(0o600)
        if not db.verify_backup(db.local_backup_manifest(item)):
            _fail('workspace backup verification failed')
    for filename, data in settings.items():
        corporate_bundle._write(None, ready / filename, data, {})
        if (ready / filename).read_bytes() != data:
            _fail('settings copy verification failed')
    if inputs:
        from proxy_workbench.proxies.jobs import store as jobs, run_inputs
        try:
            for item in inputs:
                run_inputs._write(ready, item[0], run_inputs._verified_bytes(old, item))
                run_inputs._verified_bytes(ready, item)
        except (jobs.Validation, OSError):
            _fail('staged input missing, changed or inaccessible')
    return manifest


def migrate(old_path, new_path, *, apply, now, expected=None):
    """Prepare a separate, verified copy. Never switch Desktop or delete the original."""
    try:
        old, target = _path(old_path), _path(new_path)
        plan, settings, inputs = _review(old, target)
        if not apply:
            return db.RestoreReport(plan, note='preview only')
        if not plan.ok:
            raise db.BackupError(db.E_PATH_CONFLICT, 'destination not empty', path=target)
        digest = approval(plan)
        if expected is not None and digest != expected:
            raise db.BackupError(db.E_PATH_CONFLICT, 'workspace or destination changed after review')
        original = target.lstat() if target.exists() else None
        target.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        parent = _path(target).parent.lstat()
        # A missing parent may just have been created by this move.
        current = approval(plan)
        with tempfile.TemporaryDirectory(prefix='.pwb-move-', dir=target.parent) as temp:
            ready = Path(temp) / 'ready'
            backup = _prepare(old, target, ready, settings, inputs, now)
            ready.chmod(0o700)
            if approval(_review(old, target)[0]) != current:
                _fail('workspace changed during copy')
            _publish(ready, target, original, parent)
        files = ((db.DB_FILENAME, backup.bytes, backup.sha256), *plan.files[1:])
        result = replace(plan, applied=True, files=files, total_bytes=sum(row[1] for row in files))
        note = f'old data path kept at {old}. Backup of the old database saved to {backup.path}.'
        return db.RestoreReport(result, backup, True, note)
    except (OSError, sqlite3.Error, ValueError, AttributeError, NotImplementedError, RecursionError) as exc:
        raise db.BackupError(db.E_BACKUP_FAILED, 'could not copy the reviewed workspace') from exc
