"""Offline encrypted workspace transfer between stopped Proxy Workbench instances."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing, contextmanager, suppress
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import sqlite3
import warnings

from cryptography.exceptions import InvalidTag

from .paths import closed_write_info, regular_file, snapshot_time_ns, unchanged_read
from . import corporate_bundle, db, file_vault, gui, personal, workspace_records as records
from .workspace_records import WorkspaceTransferError


MAGIC = b'PWBWORKSPACE\x01'
HEADER_LEN = len(MAGIC) + file_vault.SALT
NONCE_LEN = file_vault.NONCE
TAG_LEN = 16
OVERHEAD = HEADER_LEN + NONCE_LEN + TAG_LEN
MIN_CONTAINER_BYTES = OVERHEAD + 8 + 2
MAX_CONTAINER_BYTES = OVERHEAD + 8 + records.MAX_MANIFEST_BYTES + records.MAX_VAULT_BYTES

_LOCK_FILES = ('schedule-runtime.lock', 'gui-instance.lock', 'workbench.lock', 'gui-settings.lock', 'desktop-instance.lock')
_PORTABLE_FILES = ('gui-settings.json', 'denylist.txt', gui.VIEWS_FILE, db.DB_FILENAME, file_vault.FILENAME)
_RESERVED_OUTPUT_NAMES = frozenset({
    *_LOCK_FILES, 'desktop-control.sock',
    'gui-settings.json',
    'denylist.txt',
    gui.VIEWS_FILE.casefold(),
    db.DB_FILENAME.casefold(),
    file_vault.FILENAME.casefold(),
    personal.PRIVATE_DB.casefold(),
})
_PENDING_TEMP_NAMES = frozenset({
    'gui-settings.json.tmp',
    'gui-views.json.tmp',
    'denylist.txt.tmp',
    'proxies.sqlite3.tmp',
    'personal.pwv.tmp',
    'gui-annotations.json.tmp',
})
_PENDING_TEMP_PREFIXES = ('.pwb-', '.tmp')
_VAULT_ERRORS = {
    'terminal_required': 'Use a terminal with hidden input for the personal vault check.',
    'unsupported_platform': 'The personal vault check requires macOS, Linux or Windows.',
    'vault_missing': 'This transfer contains no personal vault.',
    'vault_check_failed': 'Could not open and verify the personal vault. Keep the original and the archive.',
}


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _real_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not _is_reparse_point(info)


def _stat_stamp(info: os.stat_result) -> tuple:
    return (info.st_dev, info.st_ino, info.st_nlink, info.st_size, info.st_mtime_ns, snapshot_time_ns(info))


def _local_path(value, *, missing_code: str = 'invalid_path') -> Path:
    if not isinstance(value, (str, Path)):
        raise WorkspaceTransferError('invalid_path')
    text = os.fspath(value)
    if (not text or not text.isprintable() or '\x00' in text
            or text.startswith(('//', '\\\\')) or '://' in text):
        raise WorkspaceTransferError('invalid_path')
    raw_path = Path(text)
    if '..' in raw_path.parts:
        raise WorkspaceTransferError('invalid_path')
    path = raw_path.absolute()
    if sys.platform == 'darwin' and path.parts[1:2] in (('var',), ('tmp',)):
        path = Path('/private', *path.parts[1:])
    if str(path).startswith(('//', '\\\\')) or not path.name:
        raise WorkspaceTransferError('invalid_path')
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if part == path:
                break
            raise WorkspaceTransferError(missing_code) from None
        except OSError:
            raise WorkspaceTransferError('io_error') from None
        if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
            raise WorkspaceTransferError('unsafe_path')
    return path


def _read_regular_file(path: Path, limit: int) -> tuple[bytes, os.stat_result]:
    try:
        before = path.lstat()
    except FileNotFoundError:
        raise WorkspaceTransferError('invalid_path') from None
    except OSError:
        raise WorkspaceTransferError('io_error') from None
    if stat.S_ISLNK(before.st_mode) or _is_reparse_point(before) or not stat.S_ISREG(before.st_mode):
        raise WorkspaceTransferError('unsafe_path')
    if before.st_nlink != 1:
        raise WorkspaceTransferError('hardlink_refused')
    if before.st_size > limit:
        raise WorkspaceTransferError('too_large')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        with os.fdopen(os.open(path, flags), 'rb') as handle:
            opened = os.fstat(handle.fileno())
            if (not stat.S_ISREG(opened.st_mode) or _is_reparse_point(opened)
                    or not os.path.samestat(before, opened)):
                raise WorkspaceTransferError('source_changed')
            if opened.st_nlink != 1:
                raise WorkspaceTransferError('hardlink_refused')
            if opened.st_size > limit:
                raise WorkspaceTransferError('too_large')
            data = handle.read(opened.st_size + 1)
            if len(data) != opened.st_size:
                raise WorkspaceTransferError('source_changed')
            if len(data) > limit:
                raise WorkspaceTransferError('too_large')
            if not unchanged_read(before, opened, os.fstat(handle.fileno()), path.lstat()):
                raise WorkspaceTransferError('source_changed')
            return data, before
    except WorkspaceTransferError:
        raise
    except OSError:
        raise WorkspaceTransferError('io_error') from None


def _try_lock_existing(path: Path, stack: ExitStack, *, read_only: bool = False) -> None:
    try:
        before = path.lstat()
    except FileNotFoundError:
        return
    except OSError:
        raise WorkspaceTransferError('io_error') from None
    if stat.S_ISLNK(before.st_mode) or _is_reparse_point(before) or not stat.S_ISREG(before.st_mode):
        raise WorkspaceTransferError('unsafe_path')
    if before.st_nlink != 1:
        raise WorkspaceTransferError('hardlink_refused')
    if path.name == 'desktop-instance.lock' and before.st_size > 0:
        raise WorkspaceTransferError('instance_running')

    if os.name == 'nt':
        import msvcrt
        try:
            handle = open(path, 'rb' if read_only else 'r+b')
        except OSError:
            raise WorkspaceTransferError('instance_running') from None
        stack.enter_context(handle)
        offset = 0x7FFFFFFF if path.name == 'desktop-instance.lock' else 0
        try:
            handle.seek(offset)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise WorkspaceTransferError('instance_running') from None

        def _unlock_win():
            with suppress(OSError):
                handle.seek(offset)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

        stack.callback(_unlock_win)
    else:
        import fcntl
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        try:
            fd = os.open(path, flags)
        except OSError:
            raise WorkspaceTransferError('io_error') from None
        handle = os.fdopen(fd, 'rb')
        stack.enter_context(handle)
        if not os.path.samestat(before, os.fstat(handle.fileno())):
            raise WorkspaceTransferError('source_changed')
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise WorkspaceTransferError('instance_running') from None

        def _unlock_posix():
            with suppress(OSError):
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

        stack.callback(_unlock_posix)


def _check_wal_and_sidecars(source_dir: Path) -> None:
    for filename in (db.DB_FILENAME, personal.PRIVATE_DB):
        for suffix in ('-wal', '-shm', '-journal'):
            path = source_dir / (filename + suffix)
            if os.path.lexists(path):
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode) or _is_reparse_point(info):
                    raise WorkspaceTransferError('unsafe_path')
                if info.st_nlink != 1:
                    raise WorkspaceTransferError('hardlink_refused')
                raise WorkspaceTransferError('pending_wal_changes')


def _snapshot_directory_state(source_dir: Path) -> tuple[os.stat_result, dict[str, tuple], list[tuple[str, bool]]]:
    dir_info = source_dir.lstat()
    if not _real_directory(dir_info):
        raise WorkspaceTransferError('unsafe_path')
    stamps: dict[str, tuple] = {}
    entries: list[tuple[str, bool]] = []
    with os.scandir(source_dir) as scan:
        for entry in scan:
            if len(entries) >= 2048:
                raise WorkspaceTransferError('too_large')
            name = entry.name
            if (name in _PENDING_TEMP_NAMES or name.startswith(_PENDING_TEMP_PREFIXES)
                    or name.endswith('.tmp')):
                raise WorkspaceTransferError('pending_changes')
            if name == 'desktop-control.sock':
                raise WorkspaceTransferError('instance_running')
            info = os.lstat(entry.path)
            if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
                if name in _PORTABLE_FILES or name in _LOCK_FILES or name.startswith(db.DB_FILENAME + '-'):
                    raise WorkspaceTransferError('unsafe_path')
            is_dir = stat.S_ISDIR(info.st_mode)
            entries.append((name, is_dir))
            if (name in _PORTABLE_FILES or name in _LOCK_FILES
                    or name in (db.DB_FILENAME + '-wal', db.DB_FILENAME + '-shm', db.DB_FILENAME + '-journal')):
                stamps[name] = _stat_stamp(info)
    return dir_info, stamps, sorted(entries)


@contextmanager
def _stopped_source_guard(source_dir: Path, *, read_only: bool = False):
    """Ensure the source workspace is stopped, free of pending WAL/temp writes, and stable."""
    if not os.path.lexists(source_dir):
        raise WorkspaceTransferError('source_missing')
    info = source_dir.lstat()
    if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info) or not stat.S_ISDIR(info.st_mode):
        raise WorkspaceTransferError('unsafe_path')

    with ExitStack() as stack:
        # For verification, include lock acquisition in the guarded interval.
        # A newly created lock must not become an unchecked part of the baseline.
        baseline = _snapshot_directory_state(source_dir) if read_only else None
        for name in _LOCK_FILES:
            _try_lock_existing(source_dir / name, stack, read_only=read_only)
        _check_wal_and_sidecars(source_dir)
        before_dir, before_stamps, before_entries = baseline or _snapshot_directory_state(source_dir)

        def recheck():
            _check_wal_and_sidecars(source_dir)
            after_dir, after_stamps, after_entries = _snapshot_directory_state(source_dir)
            if (_stat_stamp(before_dir) != _stat_stamp(after_dir)
                    or before_entries != after_entries or before_stamps != after_stamps):
                raise WorkspaceTransferError('source_changed')
        if read_only:
            recheck()
        yield before_entries, recheck


def _validate_passphrase(password: str) -> str:
    if (not isinstance(password, str) or not 12 <= len(password) <= 1024
            or not password.strip() or any(ch in password for ch in ('\x00', '\r', '\n'))):
        raise WorkspaceTransferError('invalid_passphrase')
    return password


def _read_passphrase(*, confirm: bool, use_stdin: bool) -> str:
    if use_stdin:
        if sys.stdin.isatty():
            raise WorkspaceTransferError('unsafe_stdin')
        raw = sys.stdin.read(2049)
        if len(raw) > 2048:
            raise WorkspaceTransferError('invalid_passphrase')
        if '\n' in raw:
            line, _, rest = raw.partition('\n')
            if rest.strip():
                raise WorkspaceTransferError('invalid_passphrase')
        else:
            line = raw
        if line.endswith('\r'):
            line = line[:-1]
        return _validate_passphrase(line)

    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        password = getpass.getpass('Transfer passphrase: ')
        _validate_passphrase(password)
        if confirm:
            again = getpass.getpass('Repeat transfer passphrase: ')
            if not hmac.compare_digest(password.encode('utf-8'), again.encode('utf-8')):
                raise WorkspaceTransferError('passphrase_mismatch')
        return password


def _require_crypto() -> None:
    if not file_vault.supported():
        raise WorkspaceTransferError('crypto_unavailable')


def _encrypt_container(manifest_bytes: bytes, vault_bytes: bytes, password: str) -> bytes:
    _require_crypto()
    _validate_passphrase(password)
    framed = len(manifest_bytes).to_bytes(8, 'big') + manifest_bytes + vault_bytes
    salt = secrets.token_bytes(file_vault.SALT)
    header = MAGIC + salt
    nonce = secrets.token_bytes(file_vault.NONCE)
    cipher = file_vault._cipher(password, salt)
    return header + nonce + cipher.encrypt(nonce, framed, header)


def _check_container_envelope(raw: bytes) -> None:
    if not isinstance(raw, (bytes, bytearray)) or not bytes(raw).startswith(MAGIC):
        raise WorkspaceTransferError('invalid_format')
    if not MIN_CONTAINER_BYTES <= len(raw) <= MAX_CONTAINER_BYTES:
        raise WorkspaceTransferError('invalid_format')


def _decrypt_container(raw: bytes, password: str) -> tuple[dict, bytes]:
    _require_crypto()
    _validate_passphrase(password)
    _check_container_envelope(raw)
    header = raw[:HEADER_LEN]
    nonce = raw[HEADER_LEN:HEADER_LEN + NONCE_LEN]
    ciphertext = raw[HEADER_LEN + NONCE_LEN:]
    cipher = file_vault._cipher(password, header[len(MAGIC):])
    try:
        framed = cipher.decrypt(nonce, ciphertext, header)
    except InvalidTag:
        raise WorkspaceTransferError('wrong_passphrase_or_damaged') from None

    if len(framed) < 8:
        raise WorkspaceTransferError('invalid_format')
    manifest_len = int.from_bytes(framed[:8], 'big')
    if not 0 < manifest_len <= records.MAX_MANIFEST_BYTES or 8 + manifest_len > len(framed):
        raise WorkspaceTransferError('invalid_format')
    manifest_raw = framed[8:8 + manifest_len]
    vault_bytes = framed[8 + manifest_len:]
    if len(vault_bytes) > records.MAX_VAULT_BYTES:
        raise WorkspaceTransferError('too_large')
    manifest_doc = records.strict_json_loads(
        manifest_raw, limit=records.MAX_MANIFEST_BYTES, error_code='invalid_format'
    )
    manifest = records.validate_manifest(manifest_doc, vault_bytes=vault_bytes)
    return manifest, vault_bytes


def _publish_file(output_path: Path, content: bytes, parent_info, recheck) -> None:
    parent = output_path.parent
    if not _real_directory(parent_info) or not os.path.samestat(parent_info, _local_path(parent).lstat()):
        raise WorkspaceTransferError('unsafe_path')
    with corporate_bundle._directory(parent) as fd:
        if fd is not None and not os.path.samestat(parent_info, os.fstat(fd)):
            raise WorkspaceTransferError('unsafe_path')
        name = '.pwb-wstransfer-' + secrets.token_hex(16)
        tmp = parent / name if fd is None else name
        target = output_path if fd is None else output_path.name
        created = {}
        try:
            _write_exclusive(fd, parent, name, content, created)
            recheck()
            if not os.path.samestat(parent_info, _local_path(output_path).parent.lstat()):
                raise WorkspaceTransferError('source_changed')
            current = os.stat(tmp, dir_fd=fd, follow_symlinks=False)
            if not regular_file(current) or _stat_stamp(created[name]) != _stat_stamp(current):
                raise WorkspaceTransferError('source_changed')
            try:
                os.link(tmp, target, src_dir_fd=fd, dst_dir_fd=fd)
            except FileExistsError:
                raise WorkspaceTransferError('output_exists') from None
        finally:
            if name in created:
                with suppress(OSError):
                    if os.path.samestat(created[name], os.stat(tmp, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(tmp, dir_fd=fd)
        if fd is not None:
            os.fsync(fd)


def _write_exclusive(stage_fd: int | None, stage_path: Path, name: str, content: bytes, created: dict) -> None:
    target = name if stage_fd is not None else (stage_path / name)
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(target, flags, 0o600, dir_fd=stage_fd), 'w+b') as stream:
        created[name] = os.fstat(stream.fileno())
        if stream.write(content) != len(content):
            raise WorkspaceTransferError('io_error')
        stream.flush()
        file_vault._durable_file(stream.fileno())
        stream.seek(0)
        digest = hashlib.sha256(content).hexdigest()
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise WorkspaceTransferError('io_error')
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != len(content):
            raise WorkspaceTransferError('io_error')
        created[name] = info
    if os.name == 'nt':
        current = closed_write_info(target, info, digest)
        if current is None:
            raise WorkspaceTransferError('source_changed')
        created[name] = current


def _cleanup_stage(parent_fd: int | None, stage_ref, stage_path: Path, made: os.stat_result, created: dict) -> None:
    with suppress(OSError, WorkspaceTransferError):
        current_stage = os.stat(stage_ref, dir_fd=parent_fd, follow_symlinks=False)
        if not os.path.samestat(made, current_stage):
            return
        with corporate_bundle._directory(stage_ref, parent_fd) as stage_fd:
            if stage_fd is not None and not os.path.samestat(made, os.fstat(stage_fd)):
                return
            for name, expected_info in created.items():
                with suppress(OSError):
                    target = name if stage_fd is not None else (stage_path / name)
                    current = os.stat(target, dir_fd=stage_fd, follow_symlinks=False)
                    if os.path.samestat(expected_info, current):
                        os.unlink(target, dir_fd=stage_fd)
        os.rmdir(stage_ref, dir_fd=parent_fd)


def _publish_directory(target_dir: Path, manifest: dict, vault_bytes: bytes, *, recheck) -> list[str]:
    recheck()
    if os.path.lexists(target_dir):
        raise WorkspaceTransferError('target_exists')
    parent = target_dir.parent
    try:
        before_parent = parent.lstat()
    except FileNotFoundError:
        raise WorkspaceTransferError('invalid_path') from None
    except OSError:
        raise WorkspaceTransferError('io_error') from None
    if not _real_directory(before_parent):
        raise WorkspaceTransferError('unsafe_path')

    created: dict[str, os.stat_result] = {}
    with ExitStack() as stack:
        try:
            parent_fd = stack.enter_context(corporate_bundle._directory(parent))
        except OSError:
            raise WorkspaceTransferError('io_error') from None
        if parent_fd is not None and not os.path.samestat(before_parent, os.fstat(parent_fd)):
            raise WorkspaceTransferError('unsafe_path')
        dest_ref = target_dir if parent_fd is None else target_dir.name
        try:
            os.stat(dest_ref, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise WorkspaceTransferError('target_exists')

        stage_name = '.pwb-workspace-' + secrets.token_hex(16)
        stage_path = parent / stage_name
        stage_ref = stage_path if parent_fd is None else stage_name
        try:
            os.mkdir(stage_ref, 0o700, dir_fd=parent_fd)
            made = os.stat(stage_ref, dir_fd=parent_fd, follow_symlinks=False)
        except OSError:
            raise WorkspaceTransferError('io_error') from None
        if not _real_directory(made):
            raise WorkspaceTransferError('unsafe_path')

        try:
            with corporate_bundle._directory(stage_ref, parent_fd) as stage_fd:
                if stage_fd is not None and not os.path.samestat(made, os.fstat(stage_fd)):
                    raise WorkspaceTransferError('unsafe_path')
                if manifest['settings'] is not None:
                    settings_bytes = (
                        json.dumps(manifest['settings'], ensure_ascii=False, allow_nan=False, indent=2) + '\n'
                    ).encode('utf-8')
                    _write_exclusive(stage_fd, stage_path, 'gui-settings.json', settings_bytes, created)
                    if manifest['has_denylist_file']:
                        denylist_bytes = manifest['settings']['denylist'].encode('utf-8')
                        _write_exclusive(stage_fd, stage_path, 'denylist.txt', denylist_bytes, created)

                if manifest['views'] is not None:
                    views_bytes = json.dumps(
                        {'views': manifest['views']['views']}, ensure_ascii=False, allow_nan=False
                    ).encode('utf-8')
                    _write_exclusive(stage_fd, stage_path, gui.VIEWS_FILE, views_bytes, created)

                if manifest['database'] is not None:
                    payload = records.database_bytes(manifest['database'])
                    _write_exclusive(stage_fd, stage_path, db.DB_FILENAME, payload, created)
                    del payload

                if manifest['personal_vault'] is not None:
                    _write_exclusive(stage_fd, stage_path, file_vault.FILENAME, vault_bytes, created)
                    if hashlib.sha256(vault_bytes).hexdigest() != manifest['personal_vault']['sha256']:
                        raise WorkspaceTransferError('invalid_vault')

                listing = set(os.listdir(stage_path if stage_fd is None else stage_fd))
                if listing != set(created.keys()):
                    raise WorkspaceTransferError('io_error')
                for name, expected_info in created.items():
                    ref = name if stage_fd is not None else (stage_path / name)
                    current = os.stat(ref, dir_fd=stage_fd, follow_symlinks=False)
                    if (not regular_file(current) or current.st_nlink != 1
                            or _stat_stamp(expected_info) != _stat_stamp(current)):
                        raise WorkspaceTransferError('io_error')
                if stage_fd is not None:
                    os.fsync(stage_fd)

            recheck()
            if (not os.path.samestat(before_parent, _local_path(target_dir).parent.lstat())
                    or not os.path.samestat(made, os.stat(stage_ref, dir_fd=parent_fd, follow_symlinks=False))):
                raise WorkspaceTransferError('unsafe_path')
            try:
                corporate_bundle._publish(parent_fd, stage_ref, dest_ref)
            except FileExistsError:
                raise WorkspaceTransferError('target_exists') from None
            except OSError:
                raise WorkspaceTransferError('io_error') from None
        except BaseException:
            _cleanup_stage(parent_fd, stage_ref, stage_path, made, created)
            raise

    try:
        file_vault._sync_directory(parent)
    except OSError:
        raise WorkspaceTransferError('io_error') from None
    return sorted(created.keys())


def pack(source_dir: Path, output_path: Path, password: str, *, confirm: bool = False) -> dict:
    """Export and encrypt a stopped workspace directory into a new archive file."""
    if not confirm:
        raise WorkspaceTransferError('confirmation_required')
    _require_crypto()
    _validate_passphrase(password)
    src = _local_path(source_dir, missing_code='source_missing')
    out = _local_path(output_path)

    if (out.name.casefold() in _RESERVED_OUTPUT_NAMES
            or out.name.rstrip(' .').casefold().endswith(('-journal', '-wal', '-shm'))):
        raise WorkspaceTransferError('reserved_output')
    if out.parent == src or src in out.parents or (src.is_dir() and any(
            os.path.samestat(src.lstat(), parent.lstat()) for parent in out.parents)):
        raise WorkspaceTransferError('reserved_output')
    if os.path.lexists(out):
        raise WorkspaceTransferError('output_exists')

    parent_info = out.parent.lstat()
    with _stopped_source_guard(src) as (dir_entries, recheck):
        settings_path = src / 'gui-settings.json'
        denylist_path = src / 'denylist.txt'
        views_path = src / gui.VIEWS_FILE
        db_path = src / db.DB_FILENAME
        vault_path = src / file_vault.FILENAME

        settings_raw = _read_regular_file(settings_path, records.MAX_SETTINGS_BYTES)[0] if settings_path.exists() else None
        denylist_raw = _read_regular_file(denylist_path, records.MAX_DENYLIST_BYTES)[0] if denylist_path.exists() else None
        settings_doc, has_denylist_file, settings_omitted, settings_warnings = records.extract_settings(
            settings_raw, denylist_raw
        )

        views_raw = _read_regular_file(views_path, records.MAX_VIEWS_BYTES)[0] if views_path.exists() else None
        views_doc, views_warnings = records.extract_views(views_raw)

        db_omitted: list[dict] = []
        excluded_tables: list[dict] = []
        db_warnings: list[dict] = []
        database_doc = None
        if db_path.exists():
            # Enforce regular file, no hardlinks, and size ceiling before reading via SQLite.
            info = db_path.lstat()
            if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info) or not stat.S_ISREG(info.st_mode):
                raise WorkspaceTransferError('unsafe_path')
            if info.st_nlink != 1:
                raise WorkspaceTransferError('hardlink_refused')
            if info.st_size > records.MAX_DB_BYTES:
                raise WorkspaceTransferError('too_large')
            database_doc, excluded_tables, db_omitted, db_warnings = records.extract_database_records(db_path)

        vault_bytes = b''
        vault_meta = None
        if vault_path.exists():
            vault_bytes = _read_regular_file(vault_path, records.MAX_VAULT_BYTES)[0]
            vault_meta = records.validate_opaque_vault(vault_bytes)

        excluded_files = [
            records.classify_excluded_entry(name, is_dir=is_dir)
            for name, is_dir in dir_entries
            if name not in _PORTABLE_FILES and name not in _LOCK_FILES
            and name not in (db.DB_FILENAME + '-wal', db.DB_FILENAME + '-shm', db.DB_FILENAME + '-journal')
        ]

        if settings_doc is None and views_doc is None and database_doc is None and vault_meta is None:
            raise WorkspaceTransferError('empty_workspace')

        cross_warnings = records.check_cross_references(settings_doc, views_doc, database_doc)
        manifest = {
            'kind': records.MANIFEST_KIND,
            'format_version': records.FORMAT_VERSION,
            'settings': settings_doc,
            'has_denylist_file': has_denylist_file,
            'views': views_doc,
            'database': database_doc,
            'personal_vault': vault_meta,
            'omitted_fields': settings_omitted + db_omitted,
            'excluded_files': excluded_files,
            'excluded_database_tables': excluded_tables,
            'warnings': settings_warnings + views_warnings + db_warnings + cross_warnings,
        }
        validated_manifest = records.validate_manifest(manifest, vault_bytes=vault_bytes)
        manifest_bytes = json.dumps(
            validated_manifest, ensure_ascii=False, allow_nan=False, separators=(',', ':')
        ).encode('utf-8')
        if len(manifest_bytes) > records.MAX_MANIFEST_BYTES:
            raise WorkspaceTransferError('too_large')
        container = _encrypt_container(manifest_bytes, vault_bytes, password)

        recheck()
        _publish_file(out, container, parent_info, recheck)
    digest = hashlib.sha256(container).hexdigest()
    return {
        'ok': True,
        'action': 'pack',
        'artifact_sha256': digest,
        'artifact_bytes': len(container),
        **records.summarize_manifest(validated_manifest),
    }


def _read_and_check_pin(bundle_path: Path, expected_sha256: str | None) -> tuple[bytes, str]:
    src = _local_path(bundle_path)
    raw, _info = _read_regular_file(src, MAX_CONTAINER_BYTES)
    _check_container_envelope(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        if not isinstance(expected_sha256, str) or not records.SHA256_RE.fullmatch(expected_sha256.lower()):
            raise WorkspaceTransferError('pin_mismatch')
        if not hmac.compare_digest(digest, expected_sha256.lower()):
            raise WorkspaceTransferError('pin_mismatch')
    return raw, digest


def preview(bundle_path: Path, password: str, *, expected_sha256: str | None = None) -> dict:
    """Verify and decrypt an encrypted workspace archive without creating or modifying files."""
    _require_crypto()
    _validate_passphrase(password)
    raw, digest = _read_and_check_pin(bundle_path, expected_sha256)
    manifest, _vault_bytes = _decrypt_container(raw, password)
    return {
        'ok': True,
        'action': 'preview',
        'artifact_sha256': digest,
        'artifact_bytes': len(raw),
        **records.summarize_manifest(manifest),
    }


def restore(
    bundle_path: Path,
    target_dir: Path,
    password: str,
    *,
    confirm_sha256: str | None = None,
) -> dict:
    """Verify an encrypted workspace archive and restore it atomically into a new directory."""
    if confirm_sha256 is None:
        raise WorkspaceTransferError('confirmation_required')
    if not isinstance(confirm_sha256, str) or not records.SHA256_RE.fullmatch(confirm_sha256.lower()):
        raise WorkspaceTransferError('pin_mismatch')
    _require_crypto()
    _validate_passphrase(password)

    dest = _local_path(target_dir)
    if os.path.lexists(dest):
        raise WorkspaceTransferError('target_exists')

    parent_info = dest.parent.lstat()
    archive = _local_path(bundle_path)
    stamp = _stat_stamp(archive.lstat())

    def recheck():
        if (stamp != _stat_stamp(_local_path(archive).lstat())
                or not os.path.samestat(parent_info, _local_path(dest).parent.lstat())):
            raise WorkspaceTransferError('source_changed')

    raw, digest = _read_and_check_pin(archive, confirm_sha256)
    manifest, vault_bytes = _decrypt_container(raw, password)
    restored_files = _publish_directory(dest, manifest, vault_bytes, recheck=recheck)
    return {
        'ok': True,
        'action': 'restore',
        'artifact_sha256': digest,
        'artifact_bytes': len(raw),
        'restored_files': restored_files,
        **records.summarize_manifest(manifest),
    }


def _compare_rows(differences: list[dict], component: str, expected: list[dict], actual: list[dict]) -> None:
    """Count changes by stable identity without exposing IDs or values."""
    def indexed(rows):
        if component == 'memberships':
            return {(r['collection_id'], r['endpoint_id']): r for r in rows}
        if component == 'views':
            # Preserve JSON types, including the distinction between false and 0.
            return {r['id']: json.dumps(r, sort_keys=True) for r in rows}
        return {r['id']: r for r in rows}

    before, after = indexed(expected), indexed(actual)
    missing = sum(key not in after for key in before)
    extra = sum(key not in before for key in after)
    changed = sum(row != after[key] for key, row in before.items() if key in after)
    reordered = component == 'views' and (
        [key for key in before if key in after] != [key for key in after if key in before]
    )
    if missing or extra or changed or reordered:
        differences.append({
            'component': component, 'reason': 'changed',
            'missing': missing, 'extra': extra, 'changed': changed,
            **({'reordered': reordered} if component == 'views' else {}),
        })


def _compare_workspace(target: Path, manifest: dict, vault: bytes) -> list[dict]:
    differences = []

    def present(component: str, filename: str, expected: bool, limit: int) -> bool:
        path = target / filename
        try:
            info = path.lstat()
        except FileNotFoundError:
            if expected:
                differences.append({'component': component, 'reason': 'missing'})
            return False
        if not regular_file(info):
            raise WorkspaceTransferError('unsafe_path')
        if info.st_nlink != 1:
            raise WorkspaceTransferError('hardlink_refused')
        if info.st_size > limit:
            raise WorkspaceTransferError('too_large')
        if not expected:
            differences.append({'component': component, 'reason': 'extra'})
        return expected

    # Compare restored JSON directly. Re-exporting would silently reset watch
    # and merge two different deny lists, hiding edits in the destination.
    settings = manifest['settings']
    if present('settings', 'gui-settings.json', settings is not None, records.MAX_SETTINGS_BYTES):
        raw, _ = _read_regular_file(target / 'gui-settings.json', records.MAX_SETTINGS_BYTES)
        try:
            actual = records.strict_json_loads(raw, limit=records.MAX_SETTINGS_BYTES)
            if json.dumps(actual, sort_keys=True) != json.dumps(settings, sort_keys=True):
                differences.append({'component': 'settings', 'reason': 'changed'})
        except (WorkspaceTransferError, RecursionError):
            differences.append({'component': 'settings', 'reason': 'invalid'})

    if present('denylist', 'denylist.txt', manifest['has_denylist_file'], records.MAX_DENYLIST_BYTES):
        raw, _ = _read_regular_file(target / 'denylist.txt', records.MAX_DENYLIST_BYTES)
        if raw != settings['denylist'].encode('utf-8'):
            differences.append({'component': 'denylist', 'reason': 'changed'})

    views = manifest['views']
    if present('views', gui.VIEWS_FILE, views is not None, records.MAX_VIEWS_BYTES):
        raw, _ = _read_regular_file(target / gui.VIEWS_FILE, records.MAX_VIEWS_BYTES)
        try:
            doc = records.strict_json_loads(raw, limit=records.MAX_VIEWS_BYTES)
            if not isinstance(doc, dict) or set(doc) != {'views'}:
                raise WorkspaceTransferError('invalid_views')
            records.validate_views_payload({'kind': gui.VIEWS_KIND, 'version': 1, 'views': doc['views']})
            _compare_rows(differences, 'views', views['views'], doc['views'])
        except (WorkspaceTransferError, ValueError, OverflowError, RecursionError):
            differences.append({'component': 'views', 'reason': 'invalid'})

    database = manifest['database']
    if present('database', db.DB_FILENAME, database is not None, records.MAX_DB_BYTES):
        projection, *_ = records.extract_database_records(target / db.DB_FILENAME, restored=True)
        for component in ('collections', 'memberships'):
            _compare_rows(differences, component, database[component], projection[component])

    has_vault = manifest['personal_vault'] is not None
    if present('personal_vault', file_vault.FILENAME, has_vault, records.MAX_VAULT_BYTES):
        raw, _ = _read_regular_file(target / file_vault.FILENAME, records.MAX_VAULT_BYTES)
        if raw != vault:
            differences.append({'component': 'personal_vault', 'reason': 'changed'})
    return differences


def _check_vault_index(conn, vault):
    """Validate Desktop's private index and reference ownership without fetching credentials."""
    from . import provider_sync, secrets as vaults

    store = vaults.AccessStore(conn, vault)
    remaining = set(vault.refs())

    def claim(ref):
        if ref not in remaining or vault.state(ref) != vaults.STATE_READY:
            raise file_vault.VaultError('invalid_record')
        remaining.remove(ref)

    count = 0
    for row in personal._records(conn):
        item = personal._public(row, 'file')
        access = personal.PersonalDesk._access(store, item)
        if access.secret_ref is not None:
            claim(access.secret_ref)
        count += 1
    if provider_sync._exists(conn):
        for ref, in conn.execute('SELECT ref FROM provider_account'):
            claim(ref)
    if (remaining or count != conn.execute('SELECT count(*) FROM accesses').fetchone()[0]
            or count != conn.execute('SELECT count(*) FROM personal').fetchone()[0]):
        raise file_vault.VaultError('invalid_record')


def _check_restored_vault(path, recheck):
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        password = getpass.getpass('Personal vault passphrase: ')
    recheck()
    try:
        # Match Desktop's in-memory unlock, without a running desk, saves or scheduled work.
        with closing(personal._connect(':memory:')) as conn:
            conn.execute('PRAGMA temp_store=MEMORY')
            conn.execute('PRAGMA secure_delete=ON')
            conn.execute('PRAGMA query_only=ON')
            with closing(file_vault.FileVault(path, conn, password, create=False)) as vault:
                _check_vault_index(conn, vault)
                vault.require_current(vault.unlock_id)
    except Exception:
        # Private records and library exceptions must never reach the CLI.
        raise WorkspaceTransferError('vault_check_failed') from None


def _verify(bundle_path, target_dir, get_password, expected_sha256, *, check_vault=False):
    if expected_sha256 is None:
        raise WorkspaceTransferError('pin_mismatch')
    _require_crypto()
    archive = _local_path(bundle_path)
    stamp = _stat_stamp(archive.lstat())
    raw, digest = _read_and_check_pin(archive, expected_sha256)
    target = _local_path(target_dir, missing_code='target_missing')
    if not os.path.lexists(target):
        raise WorkspaceTransferError('target_missing')

    with _stopped_source_guard(target, read_only=True) as (_, recheck):
        def recheck_inputs():
            if stamp != _stat_stamp(_local_path(archive).lstat()):
                raise WorkspaceTransferError('source_changed')
            _local_path(target)
            recheck()

        if check_vault:
            if sys.platform not in ('darwin', 'linux', 'win32'):
                raise WorkspaceTransferError('unsupported_platform')
            if sys.stdin is None or not sys.stdin.isatty():
                raise WorkspaceTransferError('terminal_required')
        manifest, vault = _decrypt_container(raw, get_password())
        del raw
        recheck()
        differences = _compare_workspace(target, manifest, vault)
        recheck_inputs()
        if check_vault and not differences:
            if manifest['personal_vault'] is None:
                raise WorkspaceTransferError('vault_missing')
            del vault
            _check_restored_vault(target / file_vault.FILENAME, recheck_inputs)
            recheck_inputs()
    return {
        'ok': not differences, 'action': 'verify', 'artifact_sha256': digest,
        'match': not differences, 'differences': differences,
        **({'code': 'workspace_mismatch'} if differences else {}),
        **({'vault_verified': True} if check_vault and not differences else {}),
    }


def verify(bundle_path: Path, target_dir: Path, password: str, *, expected_sha256: str) -> dict:
    """Compare an existing stopped restoration with the pinned encrypted archive."""
    return _verify(bundle_path, target_dir, lambda: password, expected_sha256)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, json.dumps({
            'ok': False,
            'code': 'invalid_arguments',
            'error': 'Invalid arguments. See --help.',
        }) + '\n')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog='proxy-workbench workspace-transfer',
        description='Offline encrypted workspace transfer between stopped Proxy Workbench instances.',
        allow_abbrev=False,
    )
    commands = parser.add_subparsers(dest='command', required=True, parser_class=_Parser)

    pack_cmd = commands.add_parser(
        'pack',
        help='export a stopped workspace into an encrypted archive',
        allow_abbrev=False,
    )
    pack_cmd.add_argument('--source', required=True, type=Path, help='stopped workspace data directory')
    pack_cmd.add_argument('--output', required=True, type=Path, help='new encrypted archive file path')
    pack_cmd.add_argument('--confirm', action='store_true', help='explicitly confirm creating the encrypted export')
    pack_cmd.add_argument('--passphrase-stdin', action='store_true', help='read transfer passphrase from non-tty stdin')

    preview_cmd = commands.add_parser(
        'preview',
        help='decrypt and inspect an encrypted workspace archive without writing anything',
        allow_abbrev=False,
    )
    preview_cmd.add_argument('--bundle', required=True, type=Path, help='encrypted workspace archive file')
    preview_cmd.add_argument('--expected-sha256', default=None, help='optional expected archive SHA-256 hex digest')
    preview_cmd.add_argument('--passphrase-stdin', action='store_true', help='read transfer passphrase from non-tty stdin')

    restore_cmd = commands.add_parser(
        'restore',
        help='restore an encrypted workspace archive into a new empty target directory',
        allow_abbrev=False,
    )
    restore_cmd.add_argument('--bundle', required=True, type=Path, help='encrypted workspace archive file')
    restore_cmd.add_argument('--target', required=True, type=Path, help='new empty destination workspace directory')
    restore_cmd.add_argument('--confirm-sha256', default=None, help='required SHA-256 digest of the verified archive')
    restore_cmd.add_argument('--passphrase-stdin', action='store_true', help='read transfer passphrase from non-tty stdin')

    verify_cmd = commands.add_parser(
        'verify',
        help='compare an existing stopped destination with a verified archive without writing',
        allow_abbrev=False,
    )
    verify_cmd.add_argument('--bundle', required=True, type=Path, help='encrypted workspace archive file')
    verify_cmd.add_argument('--target', required=True, type=Path, help='existing stopped destination directory')
    verify_cmd.add_argument('--expected-sha256', required=True, help='SHA-256 digest from pack')
    prompts = verify_cmd.add_mutually_exclusive_group()
    prompts.add_argument('--passphrase-stdin', action='store_true', help='read transfer passphrase from non-tty stdin')
    prompts.add_argument('--check-vault', action='store_true',
                         help='after a match, open and check the restored personal vault in memory (terminal only)')

    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == 'pack':
            if not args.confirm:
                raise WorkspaceTransferError('confirmation_required')
            _require_crypto()
            src = _local_path(args.source, missing_code='source_missing')
            out = _local_path(args.output)
            if out.name.casefold() in _RESERVED_OUTPUT_NAMES or out.parent == src or src in out.parents:
                raise WorkspaceTransferError('reserved_output')
            if os.path.lexists(out):
                raise WorkspaceTransferError('output_exists')
            password = _read_passphrase(confirm=True, use_stdin=args.passphrase_stdin)
            result = pack(src, out, password, confirm=True)
        elif args.command == 'preview':
            _require_crypto()
            _read_and_check_pin(args.bundle, args.expected_sha256)
            password = _read_passphrase(confirm=False, use_stdin=args.passphrase_stdin)
            result = preview(args.bundle, password, expected_sha256=args.expected_sha256)
        elif args.command == 'verify':
            result = _verify(args.bundle, args.target, lambda: _read_passphrase(
                confirm=False, use_stdin=args.passphrase_stdin), args.expected_sha256, check_vault=args.check_vault)
        else:
            if args.confirm_sha256 is None:
                raise WorkspaceTransferError('confirmation_required')
            if not isinstance(args.confirm_sha256, str) or not records.SHA256_RE.fullmatch(args.confirm_sha256.lower()):
                raise WorkspaceTransferError('pin_mismatch')
            _require_crypto()
            dest = _local_path(args.target)
            if os.path.lexists(dest):
                raise WorkspaceTransferError('target_exists')
            _read_and_check_pin(args.bundle, args.confirm_sha256)
            password = _read_passphrase(confirm=False, use_stdin=args.passphrase_stdin)
            result = restore(args.bundle, dest, password, confirm_sha256=args.confirm_sha256)
    except WorkspaceTransferError as exc:
        print(json.dumps({'ok': False, 'code': exc.code, 'error': _VAULT_ERRORS.get(exc.code, exc.message)},
                         sort_keys=True))
        return 1
    except (OSError, sqlite3.Error, db.DbError, ValueError, TypeError, RecursionError, OverflowError, NotImplementedError):
        print(json.dumps({'ok': False, 'code': 'io_error', 'error': records.ERROR_MESSAGES['io_error']}))
        return 1
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print(json.dumps({
            'ok': False,
            'code': 'cancelled',
            'error': ('Cancelled. Use a terminal with hidden input.'
                      if args.command == 'verify' and args.check_vault
                      else 'Cancelled. Use a terminal with hidden input or non-tty stdin.'),
        }, sort_keys=True))
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
