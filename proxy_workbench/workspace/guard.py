"""Locks and snapshot identity shared by stopped-workspace readers.

These checks run before a transfer, an upgrade or a recovery. Importing
them must not initialize the Desktop, HTTP stack, credential store or a
GUI installation. The public transfer API still exposes the same errors.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager, suppress
import os
from pathlib import Path
import stat

from proxy_workbench.base.storage import db
from proxy_workbench.base import paths
from proxy_workbench.base.paths import snapshot_time_ns


_LOCK_FILES = ('schedule-runtime.lock', 'gui-instance.lock', 'workbench.lock', 'gui-settings.lock', 'desktop-instance.lock')
_PORTABLE_FILES = ('gui-settings.json', 'denylist.txt', paths.VIEWS_FILE, db.DB_FILENAME, paths.PRIVATE_VAULT)
_PENDING_TEMP_NAMES = frozenset({
    'gui-settings.json.tmp',
    'gui-views.json.tmp',
    'denylist.txt.tmp',
    'proxies.sqlite3.tmp',
    'personal.pwv.tmp',
    'gui-annotations.json.tmp',
})
_PENDING_TEMP_PREFIXES = ('.pwb-', '.tmp')

ERROR_MESSAGES = {
    'invalid_path': 'Invalid local path.',
    'unsafe_path': 'Refusing symlink, reparse point, or unsafe path.',
    'hardlink_refused': 'Refusing file with multiple hard links.',
    'source_missing': 'Source workspace directory does not exist.',
    'source_changed': 'Source workspace changed during transfer.',
    'instance_running': 'Stop all Proxy Workbench instances and services before transferring.',
    'pending_wal_changes': 'Source database has pending WAL or rollback journal changes.',
    'pending_changes': 'Source directory has unfinished temporary writes.',
    'empty_workspace': 'Source workspace contains no portable settings, views, collections, or vault.',
    'too_large': 'File exceeds the workspace transfer size limit.',
    'invalid_format': 'Unsupported or invalid encrypted workspace archive.',
    'wrong_passphrase_or_damaged': 'Wrong passphrase or damaged workspace archive.',
    'invalid_passphrase': 'Passphrase must be 12 to 1024 non-blank characters without line breaks.',
    'passphrase_mismatch': 'Passphrases do not match.',
    'unsafe_stdin': 'Standard input for passphrase must be a non-interactive pipe or file.',
    'confirmation_required': 'Explicit confirmation flag is required for this operation.',
    'pin_mismatch': 'Archive SHA-256 confirmation does not match the file.',
    'output_exists': 'Output archive already exists. Choose a new path.',
    'reserved_output': 'Output archive cannot use a reserved workspace filename or live inside the source directory.',
    'target_missing': 'Restored workspace directory does not exist.',
    'target_schema_mismatch': 'The restored database does not have the current Workbench schema.',
    'target_exists': 'Target directory already exists. Restore requires a new empty destination path.',
    'credentials_detected': 'Refusing transfer: plaintext credentials or secret tokens were detected.',
    'invalid_settings': 'Settings contain unsupported fields or invalid values.',
    'unsupported_settings_version': 'Only settings version 3 is supported for workspace transfer.',
    'invalid_views': 'Saved views contain invalid or unsupported fields.',
    'unportable_view': 'Saved views contain non-portable filters such as note search or unknown parameters.',
    'foreign_database': 'Database belongs to another application.',
    'db_version_ahead': 'Database schema version is newer than this program supports.',
    'invalid_database': 'Database structure is invalid or missing required schema.',
    'unsupported_database_schema': 'Database table contains unsupported columns that cannot be transferred safely.',
    'corrupt_database': 'Database failed integrity verification.',
    'invalid_vault': 'Encrypted personal.pwv vault file is invalid or damaged.',
    'crypto_unavailable': 'Required authenticated encryption or SQLite serialization support is unavailable.',
    'io_error': 'Filesystem operation failed during workspace transfer.',
}


class WorkspaceTransferError(Exception):
    """Fixed error code and message; never embeds user input, paths, or secrets."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(self.message)

    @property
    def message(self) -> str:
        return ERROR_MESSAGES.get(self.code, 'Workspace transfer failed.')


def _is_reparse_point(info: os.stat_result) -> bool:
    return bool(getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _real_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not _is_reparse_point(info)


def _stat_stamp(info: os.stat_result) -> tuple:
    return (info.st_dev, info.st_ino, info.st_nlink, info.st_size, info.st_mtime_ns, snapshot_time_ns(info))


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
    for filename in (db.DB_FILENAME, paths.PRIVATE_DB):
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
