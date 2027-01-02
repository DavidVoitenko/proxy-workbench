"""Backup manifests, verification, restore and rollback into a new data folder.

Resolve SQLite snapshot operations and verification hooks through db when
called. This keeps backup and restore on the same path as schema upgrades.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import math
from pathlib import Path
import sqlite3
import time

from .db_connection import (
    DB_FILENAME, BackupError, DbError, E_BACKUP_FAILED, E_PATH_CONFLICT,
    _database_file, _now, _source_database, read_header,
)

BACKUP_DIRNAME = "backups"
MANIFEST_SUFFIX = ".manifest.json"
MANIFEST_SCHEMA = 1


@dataclass(frozen=True)
class BackupManifest:
    """A technical backup: the file, its checksum and enough context to explain it."""

    path: str
    sha256: str
    bytes: int
    created_at: float
    schema_version: int
    application_id: int
    source_path: str
    reason: str
    tool: str
    manifest_schema: int = MANIFEST_SCHEMA

    def to_dict(self):
        return {
            "manifest_schema": self.manifest_schema,
            "path": self.path,
            "sha256": self.sha256,
            "bytes": self.bytes,
            "created_at": self.created_at,
            "schema_version": self.schema_version,
            "application_id": self.application_id,
            "source_path": self.source_path,
            "reason": self.reason,
            "tool": self.tool,
        }

    @classmethod
    def from_dict(cls, data):
        return cls(
            path=data["path"], sha256=data["sha256"], bytes=int(data["bytes"]),
            created_at=float(data["created_at"]), schema_version=int(data["schema_version"]),
            application_id=int(data["application_id"]), source_path=data["source_path"],
            reason=data["reason"], tool=data["tool"],
            manifest_schema=int(data.get("manifest_schema", MANIFEST_SCHEMA)),
        )

    def write(self):
        """Write ``<backup>.manifest.json`` next to the backup and return its path."""
        from .db import write_json

        target = manifest_path(self.path)
        write_json(target, self.to_dict())
        return str(target)


@dataclass(frozen=True)
class RestorePreview:
    """What a restore would put where, without having written anything."""

    source_path: str
    target_path: str
    files: tuple = ()                  # ((name, bytes, sha256), ...)
    secrets: tuple = ()                # (SecretBinding, ...)
    conflicts: tuple = ()              # names that already exist in the target folder
    total_bytes: int = 0
    reason: str = "restore"
    applied: bool = False

    @property
    def ok(self):
        return not self.conflicts

    def to_dict(self):
        return {
            "source_path": self.source_path,
            "target_path": self.target_path,
            "files": [list(item) for item in self.files],
            "secrets": [item.to_dict() for item in self.secrets],
            "conflicts": list(self.conflicts),
            "total_bytes": self.total_bytes,
            "reason": self.reason,
            "applied": self.applied,
            "ok": self.ok,
        }


@dataclass(frozen=True)
class RestoreReport:
    """Result of a restore: where the copy landed and what was verified."""

    preview: RestorePreview
    manifest: "BackupManifest | None" = None
    verified: bool = False
    note: str = ""

    def to_dict(self):
        return {
            "preview": self.preview.to_dict(),
            "manifest": self.manifest.to_dict() if self.manifest else None,
            "verified": self.verified,
            "note": self.note,
        }


def backup_workspace_bytes(conn):
    """Initial disk check for the SQLite snapshot, including its extra page."""
    page_size = conn.execute("PRAGMA page_size").fetchone()[0]
    pages = conn.execute("PRAGMA page_count").fetchone()[0]
    free_pages = conn.execute("PRAGMA freelist_count").fetchone()[0]
    return (pages - free_pages + 1) * page_size


def manifest_path(backup_file):
    return Path(str(backup_file) + MANIFEST_SUFFIX)


def _default_backup_name(reason, user_version, now):
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now))
    safe = "".join(char if char.isalnum() or char in "-_" else "-" for char in str(reason))
    return f"{DB_FILENAME}.v{user_version}.{safe}.{stamp}.bak"


def create_backup(source, backup_dir, *, reason="pre-migration", name=None, app_version=None, now=None,
                  verify=False, stays=False):
    """Copy a database through a consistent SQLite path and write a manifest.

    ``source`` is a path or an already open connection. The copy is a complete,
    readable database rather than a byte copy of a WAL-mode file, which is what makes
    the pre-migration backup restorable. An existing artifact is never overwritten.
    With verify=True the manifest is published only after integrity checks pass.
    A copy that is made to be kept or carried away is refused while the database holds a
    plaintext credential. With stays=True it lies in the private folder of the database
    for the way back from an update, next to the same credential, and is made all the same.
    """
    from .db import (
        _copy_consistently, _require_space, backup_workspace_bytes, connect, contains_credential,
        database_contains_credentials, path_contains_credential, sha256_file, verify_backup,
    )

    now = _now(now)
    backup_dir = Path(backup_dir)
    reserved = owns = False
    try:
        source_path = str(source) if isinstance(source, (str, Path)) else _database_file(source)
        if not stays and (any(contains_credential(str(value)) for value in (reason, name))
                          or any(path_contains_credential(path) for path in (backup_dir, source_path))):
            raise BackupError(E_BACKUP_FAILED, "backup metadata contains credentials")
        backup_dir.mkdir(parents=True, exist_ok=True)
        if isinstance(source, (str, Path)):
            if not Path(source).is_file():
                raise BackupError(E_BACKUP_FAILED, "source database does not exist", path=source)
            conn = sqlite3.connect(f"{Path(source).absolute().as_uri()}?mode=ro",
                                   uri=True, isolation_level=None)
            owns = True
        else:
            conn = source
        user_version, application_id = read_header(conn)
        target = backup_dir / (name or _default_backup_name(reason, user_version, now))
        if not name and (target.exists() or manifest_path(target).exists()):
            # A retry in the same second must not overwrite the previous copy.
            target = target.with_suffix(f".{time.time_ns()}.bak")
        companion = manifest_path(target)
        temporary = companion.with_name(companion.name + ".tmp")
        for path in (companion, temporary):
            if path.exists() or path.is_symlink():
                raise BackupError(E_BACKUP_FAILED, "backup file already exists", path=path)
        if conn.in_transaction:
            # VACUUM INTO cannot run inside a transaction; the caller keeps its data.
            raise BackupError(E_BACKUP_FAILED, "source connection is inside a transaction")
        _require_space(backup_dir, backup_workspace_bytes(conn), backup=True)
        # Check before creating even a temporary database. If another
        # connection commits while we copy, inspect the actual snapshot too.
        version = conn.execute("PRAGMA data_version").fetchone()[0]
        if not stays and database_contains_credentials(conn):
            raise BackupError(E_BACKUP_FAILED,
                              "plaintext credentials detected. Move them to the vault before backing up.")
        try:
            target.touch(mode=0o600, exist_ok=False)
        except FileExistsError as exc:
            raise BackupError(E_BACKUP_FAILED, "backup file already exists", path=target) from exc
        reserved = True
        tool = _copy_consistently(conn, target)
        if not stays and conn.execute("PRAGMA data_version").fetchone()[0] != version:
            copy = connect(target.absolute(), read_only=True)
            try:
                if database_contains_credentials(copy):
                    raise BackupError(E_BACKUP_FAILED, "plaintext credentials detected during backup")
            finally:
                copy.close()
        manifest = BackupManifest(
            path=str(target), sha256=sha256_file(target), bytes=target.stat().st_size,
            created_at=now, schema_version=user_version, application_id=application_id,
            source_path=source_path, reason=reason, tool=tool)
        if verify and not verify_backup(manifest):
            raise BackupError(E_BACKUP_FAILED, "backup failed integrity verification", path=target)
        try:
            manifest.write()
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            raise BackupError(E_BACKUP_FAILED, f"manifest could not be written: {exc}", path=target) from exc
        reserved = False
        return manifest
    except RecursionError as exc:
        raise BackupError(E_BACKUP_FAILED, "cannot inspect deeply nested backup data") from exc
    except (OSError, sqlite3.Error) as exc:
        raise BackupError(E_BACKUP_FAILED, str(exc), path=backup_dir) from exc
    finally:
        if owns:
            conn.close()
        if reserved:
            target.unlink(missing_ok=True)


def verify_backup(manifest, *, deep=True):
    """True when the file is still there, still matches the checksum, and still opens."""
    from .db import sha256_file

    manifest = as_manifest(manifest)
    path = Path(manifest.path)
    if not path.is_file() or path.stat().st_size != manifest.bytes:
        return False
    if sha256_file(path) != manifest.sha256:
        return False
    if not deep:
        return True
    try:
        conn = sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error:
        return False
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            return False
        return read_header(conn) == (manifest.schema_version, manifest.application_id)
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def as_manifest(value):
    """Accept a manifest, a backup file or a manifest file, and return the manifest."""
    from .db import read_json

    if isinstance(value, BackupManifest):
        return value
    path = Path(value)
    if path.name.endswith(MANIFEST_SUFFIX):
        return BackupManifest.from_dict(read_json(path))
    return BackupManifest.from_dict(read_json(manifest_path(path)))


def local_backup_manifest(artifact):
    """Read metadata from the adjacent manifest, even after a folder move."""
    artifact = Path(artifact)
    companion = manifest_path(artifact)
    for path in (artifact, companion):
        if path.is_symlink() or not path.is_file():
            raise ValueError("missing or linked backup file")
    if companion.stat().st_size > 65536:
        raise ValueError("invalid backup manifest")
    manifest = as_manifest(companion)
    if (manifest.bytes != artifact.stat().st_size or manifest.bytes <= 0
            or not math.isfinite(manifest.created_at)
            or not isinstance(manifest.reason, str)
            or not isinstance(manifest.sha256, str) or len(manifest.sha256) != 64
            or any(c not in '0123456789abcdef' for c in manifest.sha256)):
        raise ValueError("invalid backup manifest")
    # The checksum covers the standalone file only.
    for suffix in ("-wal", "-journal"):
        sidecar = Path(str(artifact) + suffix)
        if sidecar.is_symlink() or (sidecar.exists() and sidecar.stat().st_size):
            raise ValueError("backup has pending changes")
    return replace(manifest, path=str(artifact))


def list_backups(backup_dir, *, local_only=False):
    """List readable manifests newest first, optionally requiring local artifacts.

    A copy lies beside its manifest. The path inside is that of the day it was made, and a portable
    folder gets another one with every drive letter.
    """
    from .db import read_json

    backup_dir = Path(backup_dir)
    if not backup_dir.is_dir():
        return []
    found = []
    for path in sorted(backup_dir.glob("*" + MANIFEST_SUFFIX)):
        try:
            artifact = path.with_name(path.name[:-len(MANIFEST_SUFFIX)])
            if local_only:
                found.append(local_backup_manifest(artifact))
            else:
                found.append(replace(BackupManifest.from_dict(read_json(path)), path=str(artifact)))
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            continue
    return sorted(found, key=lambda item: item.created_at, reverse=True)


# ---------------------------------------------------------------------------
# restore, rollback and data path migration
# ---------------------------------------------------------------------------


def restore_preview(source, target_data_path, *, reason="restore"):
    """Describe a restore into a *new* data path. Writes nothing, ever.

    The current data path is never a target: a restore that would overwrite live data
    is refused rather than confirmed afterwards (§3.4, §3.5.6).
    """
    from .db import secret_bindings, sha256_file

    source = _source_database(source)
    target = Path(target_data_path)
    if not source.is_file():
        raise BackupError(E_BACKUP_FAILED, "source database does not exist", path=source)
    if target.exists() and target.is_file():
        raise BackupError(E_PATH_CONFLICT, "restore target must be a data folder", path=target)
    if target.exists() and source.resolve() == (target / DB_FILENAME).resolve():
        raise BackupError(E_PATH_CONFLICT, "restore target must be a new data path", path=target)

    conflicts = tuple(sorted(item.name for item in target.iterdir())) if target.is_dir() else ()
    files = [(DB_FILENAME, source.stat().st_size, sha256_file(source))]
    companion = manifest_path(source)
    if companion.is_file():
        files.append((companion.name, companion.stat().st_size, sha256_file(companion)))
    try:
        secrets = secret_bindings(source)
    except (DbError, sqlite3.Error):
        # A file the reader cannot open is the reader's problem to report, not a
        # reason to refuse to describe the copy.
        secrets = ()
    return RestorePreview(str(source), str(target), tuple(files), secrets, conflicts,
                          sum(size for _name, size, _digest in files), reason, False)


def restore(source, target_data_path, *, apply=False, reason="restore", now=None):
    """Restore a database into a new data folder. ``apply=False`` is a preview.

    The copy goes through the SQLite backup API, so a WAL source is restored
    consistently. The database it came from is left exactly where it is.
    """
    from .db import (
        _clean_snapshot, contains_credential, database_contains_credentials, path_contains_credential, probe,
        restore_preview, sha256_file, verify_backup,
    )

    if contains_credential(str(reason)) or any(path_contains_credential(path) for path in (source, target_data_path)):
        raise BackupError(E_BACKUP_FAILED, "restore metadata contains credentials")
    preview = restore_preview(source, target_data_path, reason=reason)
    if not apply:
        return RestoreReport(preview, None, False, "preview only; nothing was written")
    if not preview.ok:
        raise BackupError(E_PATH_CONFLICT,
                          f"target data path is not empty: {list(preview.conflicts)}",
                          path=preview.target_path)

    target = Path(preview.target_path)
    source = Path(preview.source_path)
    destination = target / DB_FILENAME
    reader = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
    try:
        # Legacy copies can predate today's credential guard. Pin the same
        # snapshot for inspection and backup, even if a WAL writer commits.
        reader.execute("BEGIN")
        if database_contains_credentials(reader):
            raise BackupError(E_BACKUP_FAILED, "plaintext credentials detected in restore source")
        target.mkdir(parents=True, exist_ok=True)
        destination.touch(mode=0o600, exist_ok=False)
        try:
            _clean_snapshot(reader, destination)
        except BaseException:
            destination.unlink(missing_ok=True)
            raise
    except RecursionError as exc:
        raise BackupError(E_BACKUP_FAILED, "cannot inspect deeply nested restore data") from exc
    except (OSError, sqlite3.Error) as exc:
        raise BackupError(E_BACKUP_FAILED, str(exc), path=destination) from exc
    finally:
        reader.close()

    user_version, application_id = probe(destination)
    manifest = BackupManifest(
        path=str(destination), sha256=sha256_file(destination), bytes=destination.stat().st_size,
        created_at=_now(now), schema_version=user_version, application_id=application_id,
        source_path=str(source), reason=reason, tool="backup API")
    manifest.write()
    restored = RestorePreview(preview.source_path, preview.target_path,
                              ((DB_FILENAME, manifest.bytes, manifest.sha256),),
                              preview.secrets, (), manifest.bytes, reason, True)
    return RestoreReport(restored, manifest, verify_backup(manifest),
                         "secrets are references only; rebind them with rebind_secrets()")


def rollback(manifest_or_backup, target_data_path, *, apply=False, now=None):
    """Put a pre-migration backup back, into a separate data path.

    The current (migrated) database stays where it is: F24 asks for the backup to
    come back and the new database to survive, not for a lossy downgrade in place.
    """
    from .db import restore, verify_backup

    manifest = as_manifest(manifest_or_backup)
    if manifest is not manifest_or_backup:      # A file, and its folder may have moved since.
        manifest = replace(manifest, path=str(manifest_or_backup).removesuffix(MANIFEST_SUFFIX))
    if not verify_backup(manifest):
        raise BackupError(E_BACKUP_FAILED, "backup failed checksum verification", path=manifest.path)
    return restore(manifest.path, target_data_path, apply=apply, reason="rollback", now=now)


def migrate_data_path(old_data_path, new_data_path, *, apply=False, now=None, expected=None):
    """Preview or publish an independent copy. The running data path stays unchanged."""
    from proxy_workbench.workspace import move as workspace_move
    return workspace_move.migrate(old_data_path, new_data_path, apply=apply, now=now, expected=expected)
