"""Read local export generations and publish the legacy files beside them.

The snapshot service owns the pointer switch. The caller supplies that
operation and its existing file-lock retry policy for the staged copies.
"""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import shutil

from proxy_workbench.base.held import remove_tree


EXPORT_GENERATION_RETENTION = 3


def export_manifest(directory, pointer='current.json'):
    """Read one export pointer without ever accepting a path outside ``generations``."""
    path = Path(directory)/pointer
    try:
        try:
            text = path.read_text(encoding='utf-8')
        except PermissionError:
            from ..checks.engine import retry_file_access
            text = retry_file_access(lambda: path.read_text(encoding='utf-8'))
        manifest = json.loads(text)
        generation = manifest.get('generation') if isinstance(manifest, dict) else None
        if (isinstance(generation, str) and generation not in ('', '.', '..')
                and '/' not in generation and '\\' not in generation):
            return manifest
    except (OSError, UnicodeError, json.JSONDecodeError):
        pass
    return None


def current_generation_name(directory, pointer='current.json'):
    manifest = export_manifest(directory, pointer)
    return manifest.get('generation') if manifest else None


def prune_export_generations(directory, keep=EXPORT_GENERATION_RETENTION, current=None):
    root = Path(directory)/'generations'
    if not root.is_dir():
        return [], [], 0
    if current is None:
        current = current_generation_name(directory)
    entries = [path for path in root.iterdir() if path.is_dir() and path.name.startswith('.generation-')]
    entries.sort(key=lambda path: path.stat().st_mtime, reverse=True)
    others = [path for path in entries if path.name != current]
    keep_others = max(0, keep - (1 if current else 0))
    removed, failed = [], []
    for path in others[keep_others:]:
        try:
            remove_tree(path)
            removed.append(path.name)
        except OSError:
            failed.append(path.name)
    remaining = len(entries) - len(removed)
    return removed, failed, remaining


def export_file(directory, name, generation=None, pointer='current.json'):
    """Resolve a file from one export generation, with a legacy-root fallback.

    Once ``generations/`` exists, falling back to mutable root files after a
    broken/deleted pointer could mix two snapshots.  Legacy installations with
    no generation directory continue to work unchanged.
    """
    directory = Path(directory)
    try:
        name = os.fspath(name)
    except TypeError:
        return directory/'generations'/'.missing'/'invalid-export-name'
    if (not isinstance(name, str) or not name or name in ('.', '..')
            or '/' in name or '\\' in name or Path(name).name != name):
        return directory/'generations'/'.missing'/'invalid-export-name'
    if generation is None:
        generation = current_generation_name(directory, pointer)
    if generation:
        return directory/'generations'/generation/name
    if (directory/pointer).exists() or (directory/'generations').is_dir():
        return directory/'generations'/'.missing'/name
    return directory/name


def publish_legacy_files(directory, generation, names, report, before_commit=None, *, retry_file_access):
    """Publish compatibility root files before switching ``current.json``.

    Root files are legacy conveniences, while API/GUI readers use the
    immutable generation.  Staging every copy first means an I/O failure
    cannot expose a new pointer with half-written compatibility files.  Small
    rename backups provide rollback if a later replace fails (notably on
    Windows when a reader briefly holds a file open).  ``before_commit`` is
    called while those backups still exist, so a pointer failure restores the
    complete previous root set.
    """
    directory = Path(directory)
    legacy_names = list(dict.fromkeys([*names, 'status.json']))
    staged, backups, installed = {}, {}, []
    try:
        for name in legacy_names:
            source = generation/name
            temporary = directory/(name+'.publish-tmp')
            retry_file_access(lambda: temporary.unlink(missing_ok=True))
            if name == 'status.json':
                retry_file_access(lambda: temporary.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8'))
            else:
                retry_file_access(lambda: shutil.copyfile(source, temporary))
            staged[name] = temporary
        for name in legacy_names:
            target = directory/name
            if target.exists() or target.is_symlink():
                backup = directory/('.'+name+'.publish-backup')
                retry_file_access(lambda: backup.unlink(missing_ok=True))
                retry_file_access(lambda: target.replace(backup))
                backups[name] = backup
        for name, temporary in staged.items():
            retry_file_access(lambda: temporary.replace(directory/name))
            installed.append(directory/name)
        if before_commit is not None:
            before_commit()
    except BaseException:
        for path in reversed(installed):
            with contextlib.suppress(OSError):
                path.unlink()
        for name, backup in reversed(list(backups.items())):
            with contextlib.suppress(OSError):
                retry_file_access(lambda: backup.replace(directory/name))
        raise
    finally:
        for temporary in staged.values():
            with contextlib.suppress(OSError):
                temporary.unlink()
        for backup in backups.values():
            with contextlib.suppress(OSError):
                backup.unlink()
    return True


def _restore_bytes(path, content):
    path = Path(path)
    if content is None:
        path.unlink(missing_ok=True)
        return
    temporary = path.with_name(path.name+'.restore-tmp')
    temporary.write_bytes(content)
    temporary.replace(path)
