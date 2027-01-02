"""Writable desktop profiles, preferences, migration and SQLite-aware file copies.

The host owns the active portable session and the running executable. Profile
selection uses the launch facts supplied by the host and never activates a
session or writes any files by itself.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import time

from .control import _load_json
from proxy_workbench.base.held import BRIEF, patiently
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.paths import PACKAGE, regular_file

# A marker file next to the executable is the only portable-mode signal: an
# environment variable is a per-launch override, not a durable decision.
PORTABLE_MARKER_NAME = 'proxy-workbench-portable.json'
PORTABLE_PROFILE_ID = '.proxy-workbench-profile-v1'
DATA_ENV = 'PROXY_WORKBENCH_DATA'
CACHE_ENV = 'PROXY_WORKBENCH_CACHE'
LOGS_ENV = 'PROXY_WORKBENCH_LOGS'
PORTABLE_ENV = 'PROXY_WORKBENCH_PORTABLE'
BACKUP_PREFIX = 'pre-update-'
READ_CHUNK = 1024 * 1024
PREFERENCES_NAME = 'desktop-preferences.json'
JOURNAL_NAME = 'desktop-journal.jsonl'
JOURNAL_MAX_RECORDS = 400
JOURNAL_MAX_BYTES = 512 * 1024


class DesktopError(Exception):
    """Base class for delivery problems that have a user-visible action."""


class LayoutError(DesktopError):
    """A path that has to be writable cannot be written."""


def is_writable_dir(path):
    """True when a directory can actually be created or written in, not merely owned."""
    path = Path(path)
    probe = path if path.is_dir() else path.parent
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return os.access(probe, os.W_OK | os.X_OK)


# --------------------------------------------------------------------------
# layout
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Layout:
    """Three writable folders and the rule that produced them."""

    data: Path
    cache: Path
    logs: Path
    mode: str          # 'per-user' | 'portable' | 'checkout' | 'environment'
    root: Path         # the folder a user would move or back up
    reason: str        # human readable rule, quoted in diagnostics

    @property
    def portable(self):
        return self.mode == 'portable'

    def as_dict(self):
        return dict(data=str(self.data), cache=str(self.cache), logs=str(self.logs),
                    mode=self.mode, root=str(self.root), reason=self.reason, portable=self.portable)


def portable_marker(root):
    return Path(root) / PORTABLE_MARKER_NAME


def is_portable(root):
    return portable_marker(root).is_file()


def write_portable_marker(root, environ=None, now=None):
    """Record the explicit portable decision so later launches keep it."""
    environ = os.environ if environ is None else environ
    from .host import _write_json
    path = portable_marker(root)
    payload = dict(schema=1, product='proxy-workbench',
                   requested_at=time.time() if now is None else now,
                   data='data', cache='cache', logs='logs')
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(path, payload)
    return path


def _resolve_home(environ, home):
    if home is not None:
        return Path(home)
    for key in ('HOME', 'USERPROFILE'):
        if environ.get(key):
            return Path(environ[key])
    return Path.home()


def _per_user_bases(environ, home, platform):
    """Standard per-user data, cache and log roots, in that order."""
    if platform == 'win32':
        local = environ.get('LOCALAPPDATA')
        if not local:
            local = _resolve_home(environ, home) / 'AppData' / 'Local'
            # A shell can redirect HOME to OneDrive. Keep an existing profile at the old fallback.
            if (home is None and environ.get('USERPROFILE') and environ.get('HOME')
                    and not (local / 'proxy-workbench').exists()):
                local = Path(environ['USERPROFILE']) / 'AppData' / 'Local'
        roaming = environ.get('APPDATA') or local
        return (Path(local) / 'proxy-workbench',
                Path(local) / 'proxy-workbench' / 'Cache',
                Path(roaming) / 'proxy-workbench' / 'Logs')
    if platform == 'darwin':
        base = _resolve_home(environ, home)
        support = base / 'Library' / 'Application Support'
        return (support / 'proxy-workbench', base / 'Library' / 'Caches' / 'proxy-workbench',
                base / 'Library' / 'Logs' / 'proxy-workbench')
    data = Path(environ['XDG_DATA_HOME']) if environ.get('XDG_DATA_HOME') else _resolve_home(environ, home) / '.local' / 'share'
    cache = Path(environ['XDG_CACHE_HOME']) if environ.get('XDG_CACHE_HOME') else _resolve_home(environ, home) / '.cache'
    state = Path(environ['XDG_STATE_HOME']) if environ.get('XDG_STATE_HOME') else _resolve_home(environ, home) / '.local' / 'state'
    return data / 'proxy-workbench', cache / 'proxy-workbench', state / 'proxy-workbench' / 'logs'


def _is_checkout(package):
    parent = Path(package).parent
    return (parent / 'pyproject.toml').is_file() and (parent / 'Start.bat').is_file()


def select_layout(environ, *, platform, is_frozen, home, package, root):
    """Choose writable paths after the host has checked for a pinned profile."""
    override = environ.get(DATA_ENV)
    if override:
        data = Path(override).expanduser().resolve()
        cache = Path(environ.get(CACHE_ENV) or data / 'cache').expanduser().resolve()
        logs = Path(environ.get(LOGS_ENV) or data / 'logs').expanduser().resolve()
        return Layout(data, cache, logs, 'environment', data, tr(
            f'путь задан переменной {DATA_ENV}', f'path set by {DATA_ENV}'))

    if _portable_requested(environ, root):
        return _portable_layout(root, tr('portable mode включён явно', 'portable mode was requested explicitly'))

    checkout = _is_checkout(package)
    write_root = package.parent if checkout and not is_frozen else root
    if is_frozen or not is_writable_dir(write_root):
        data, cache, logs = _per_user_bases(environ, home, platform)
        return Layout(data, cache, logs, 'per-user', data, tr(
            'установленная сборка: папки пользователя',
            'installed build: per-user folders'))

    if checkout:
        data = package.parent / 'data'
        return Layout(data, data / 'cache', data / 'logs', 'checkout', package.parent, tr(
            'исходники проекта: data/ рядом с проектом', 'source checkout: data/ next to the project'))

    data, cache, logs = _per_user_bases(environ, home, platform)
    return Layout(data, cache, logs, 'per-user', data, tr(
        'папки пользователя', 'per-user folders'))


def _portable_requested(environ, root):
    flag = str(environ.get(PORTABLE_ENV) or '').strip().lower()
    return flag in ('1', 'true', 'yes', 'on') or is_portable(root)


def _portable_layout(root, reason):
    root = Path(root)
    return Layout(root / 'data', root / 'cache', root / 'logs', 'portable', root, reason)


def ensure_layout(layout):
    """Create the three folders, or explain which one cannot be written.

    A read-only bundle is a supported state, not a crash: the caller gets a
    LayoutError naming the folder and the override that fixes it.
    """
    from proxy_workbench.base import vault as os_vault
    for folder in (layout.data, layout.cache, layout.logs):
        try:
            os_vault.ensure_private_dir(folder, 0o700)
        except OSError as exc:
            raise LayoutError(tr(
                f'Программа не может создать папку {folder}: {exc}.\nПроверьте свободное место на диске и свой доступ '
                f'к этой папке. Другую папку для данных задаёт переменная {DATA_ENV}.',
                f'The application cannot create the folder {folder}: {exc}.\nCheck the free disk space and your access '
                f'to this folder. The variable {DATA_ENV} sets another folder for the data.')) from exc
        if not os.access(folder, os.W_OK | os.X_OK):
            raise LayoutError(tr(
                f'Программа не может записывать в папку {folder}.\nРазрешите запись в неё. Другую папку для данных '
                f'задаёт переменная {DATA_ENV}.',
                f'The application cannot write to the folder {folder}.\nAllow writing to it. The variable {DATA_ENV} '
                f'sets another folder for the data.'))
    return layout


def child_environment(layout, base=None):
    """Environment for a worker child.

    The language variable is deliberately absent: ``gui.CHILD_ENV`` owns it and
    the integration contract makes that binding part of the interface
    contract.
    """
    env = dict(os.environ if base is None else base)
    env[DATA_ENV] = str(layout.data)
    env[CACHE_ENV] = str(layout.cache)
    env[LOGS_ENV] = str(layout.logs)
    env['PYTHONUTF8'] = '1'
    return env


def child_cwd(layout):
    """Working directory for a worker child.

    ``gui.py`` starts workers with ``cwd=ROOT.parent``, which inside a bundle is
    the read-only unpack directory.  A writable, user-owned folder is the only
    correct answer for both cases.
    """
    return layout.data


# -- preferences and journal ------------------------------------------------

def preferences_path(layout):
    return layout.data / PREFERENCES_NAME


def read_preferences(layout, *, strict=False):
    """Durable desktop decisions.  Absent file means "the user decided nothing"."""
    if strict:
        # A failed read must not turn a change of login settings into a
        # replacement of unrelated desktop decisions with their defaults.
        try:
            payload = json.loads(preferences_path(layout).read_text(encoding='utf-8'))
            if not isinstance(payload, dict):
                raise ValueError
        except FileNotFoundError:
            payload = {}
        except ValueError as exc:
            raise DesktopError(tr('Не удалось прочитать настройки.', 'Could not read preferences.')) from exc
    else:
        payload = _load_json(preferences_path(layout), {})
    if not isinstance(payload, dict):
        payload = {}
    payload.setdefault('schema', 1)
    autostart = payload.get('autostart')
    payload['autostart'] = autostart if isinstance(autostart, dict) else {'enabled': False}
    payload['autostart'].setdefault('enabled', False)
    payload['autostart'].setdefault('changed_at', None)
    migrations = payload.get('migrations')
    payload['migrations'] = migrations if isinstance(migrations, dict) else {}
    return payload


def save_preferences(layout, payload):
    from .host import _write_json
    _write_json(preferences_path(layout), payload)
    return payload


_preferences_lock = threading.RLock()


def update_preferences(layout, **changes):
    """One read-modify-write of the desktop decisions."""
    from .host import read_preferences, save_preferences
    with _preferences_lock:
        payload = read_preferences(layout)
        payload.update(changes)
        return save_preferences(layout, payload)


def journal_path(layout):
    return layout.data / JOURNAL_NAME


def _journal_opener(path, flags):
    # Let open() own the descriptor even if constructing the stream fails.
    flags |= getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    return os.open(path, flags, 0o600)


def journal(layout, event, **fields):
    """One durable line about something the user cannot see happen.

    A journal write must never take the background work down with it, so every
    failure here is swallowed: the record is a convenience, not a dependency.
    """
    from proxy_workbench.base import vault as os_vault
    record = dict(schema=1, at=time.time(), event=event, **os_vault.redact_record(fields))
    path = journal_path(layout)
    try:
        line = (json.dumps(record, ensure_ascii=False, default=str) + '\n').encode('utf-8')
        if len(line) > JOURNAL_MAX_BYTES:
            return record
        os_vault.ensure_private_dir(path.parent, 0o700)
        with open(path, 'ab', opener=_journal_opener) as handle:
            if not regular_file(os.fstat(handle.fileno())):
                return record
            handle.write(line)
        os_vault.restrict_path(path, 0o600)
        _trim_journal(path)
    except (OSError, ValueError):
        pass
    return record


def _journal_tail(path):
    with open(path, 'rb', opener=_journal_opener) as handle:
        info = os.fstat(handle.fileno())
        if not regular_file(info):
            return []
        size = info.st_size
        handle.seek(max(0, size - JOURNAL_MAX_BYTES - 1))
        data = handle.read(JOURNAL_MAX_BYTES + 1)
    if size > JOURNAL_MAX_BYTES:
        data = data.partition(b'\n')[2]  # Never interpret a fragment as an event.
    return data.splitlines()


def _trim_journal(path):
    """Keep the file bounded without reading the whole history into memory."""
    from proxy_workbench.base import vault as os_vault
    try:
        if path.stat().st_size < JOURNAL_MAX_BYTES:
            return
        lines = _journal_tail(path)[-JOURNAL_MAX_RECORDS:]
        os_vault.atomic_write_private(path, b''.join(line + b'\n' for line in lines))
    except OSError:
        pass


def read_journal(layout, limit=20):
    path = journal_path(layout)
    try:
        lines = _journal_tail(path)
    except OSError:
        return []
    found = []
    for line in lines[-int(limit):]:
        try:
            row = json.loads(line.decode('utf-8'))
            if type(row) is dict:
                found.append(row)
        except (ValueError, RecursionError):
            continue
    return found


# --------------------------------------------------------------------------
# data folder migration
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class MigrationPlan:
    """What a move would do, computed without touching anything."""

    source: Path
    target: Path
    items: tuple = ()            # (relative path, bytes)
    total_bytes: int = 0
    missing: tuple = ()          # files in the source that the target already has, with a different size
    backup: Path | None = None
    reason: str = ''

    @property
    def empty(self):
        return not self.items

    def as_dict(self):
        return dict(source=str(self.source), target=str(self.target), files=len(self.items),
                    total_bytes=self.total_bytes, conflicts=[str(p) for p in self.missing],
                    backup=str(self.backup) if self.backup else None, reason=self.reason)


@dataclass(frozen=True)
class MigrationResult:
    applied: bool
    source: Path
    target: Path
    copied: tuple = ()
    skipped: tuple = ()
    backup: Path | None = None
    receipt: Path | None = None
    errors: tuple = ()
    preview: bool = False

    @property
    def ok(self):
        return self.applied and not self.errors

    def as_dict(self):
        return dict(applied=self.applied, source=str(self.source), target=str(self.target),
                    copied=[str(p) for p in self.copied], skipped=[str(p) for p in self.skipped],
                    backup=str(self.backup) if self.backup else None,
                    receipt=str(self.receipt) if self.receipt else None,
                    errors=list(self.errors), preview=self.preview, ok=self.ok)


def _separate_profile(layout, executable):
    if layout.portable:
        return True
    from .host import portable_root
    root = portable_root(executable)
    if (root / 'data' / PORTABLE_PROFILE_ID).is_file():
        return True
    # The per-user Windows installer includes a different portable-README.
    # Removing a kit marker must never trigger import into that installation.
    note = root / 'portable-README.txt'
    if not note.is_file() or note.is_symlink():
        return False
    try:
        with note.open('rb') as stream:
            return stream.readline(64).rstrip() == b'Proxy Workbench - portable kit'
    except OSError:
        return True


def legacy_data_roots(layout, *, environ=None, executable=None, package=None):
    """Folders an earlier build may have written into, newest rule first.

    A frozen build used to put ``data/`` next to the executable, and that is
    still what an unupgraded copy on disk holds.  The checkout folder is listed
    too because a user who installed the app next to their sources has both.
    """
    from .host import app_root, portable_root
    if _separate_profile(layout, executable):
        return []
    environ = os.environ if environ is None else environ
    package = Path(package) if package is not None else PACKAGE
    found = []
    previous = environ.get('PROXY_WORKBENCH_PREVIOUS_DATA')
    if previous:
        found.append(Path(previous).expanduser())
    found.append(portable_root(executable) / 'data')
    found.append(app_root(executable) / 'data')
    found.append(Path(package).parent / 'data')
    seen = []
    for path in found:
        if path != layout.data and path.is_dir() and path not in seen:
            seen.append(path)
    return tuple(seen)


def plan_migration(layout, *, environ=None, executable=None, package=None, source=None, now=None):
    """Preview a move of one legacy folder into the resolved layout.

    Nothing is written.  A file that already exists in the target with a
    different size is a conflict, not something to overwrite silently.
    """
    if source is not None:
        candidates = (Path(source).expanduser(),)
    else:
        candidates = legacy_data_roots(layout, environ=environ, executable=executable, package=package)
    for candidate in candidates:
        if candidate.is_dir():
            break
    else:
        return MigrationPlan(source=candidates[0] if candidates else Path('.'), target=layout.data,
                             reason=tr('старая папка не найдена', 'no legacy folder found'))

    items, conflicts, total = [], [], 0
    for path in sorted(candidate.rglob('*')):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(candidate)
        if (relative.as_posix() in ('proxies.sqlite3-wal', 'proxies.sqlite3-shm', 'proxies.sqlite3-journal')
                or relative.as_posix() in _COPY_EXCLUDED - {_GATEWAY_PASSWORD}):
            continue
        size = path.stat().st_size
        existing = layout.data / relative
        if existing.is_file() and not _same_content(path, existing):
            conflicts.append(relative)
            continue
        items.append((relative, size))
        total += size
    backup = _backup_path(candidate, now=now)
    return MigrationPlan(source=candidate, target=layout.data, items=tuple(items), total_bytes=total,
                         missing=tuple(conflicts), backup=backup,
                         reason=tr('перенос старой папки в выбранное место',
                                   'moving the old folder into the chosen location'))


def apply_migration(plan, *, execute=False):
    """Copy the planned files, keeping a verified backup of the source.

    The source is never deleted: a user who migrates by accident keeps their
    old folder, and the receipt says which copy is the live one.
    """
    if plan.empty:
        errors = () if plan.source.is_dir() else (tr('старая папка не найдена', 'no legacy folder found'),)
        return MigrationResult(applied=False, source=plan.source, target=plan.target, errors=errors)
    if not execute:
        return MigrationResult(applied=False, source=plan.source, target=plan.target,
                               copied=(), skipped=plan.missing, backup=plan.backup,
                               receipt=None, preview=True)
    from .host import _copy_tree, _write_json
    copied, errors = [], []
    backup = _copy_tree(plan.source, plan.backup, database=plan.source / 'proxies.sqlite3')
    if backup is None:
        return MigrationResult(applied=False, source=plan.source, target=plan.target,
                               errors=(tr('Не удалось создать резервную копию; перенос не выполнен.',
                                          'Could not create the backup; migration was not applied.'),))
    try:
        for relative, _size in plan.items:
            # The snapshot contains committed WAL data; copying the original
            # main database here would silently discard those transactions.
            # No backup holds the password of the rotating proxy, but the programs that use it go on with the new folder.
            source_file = (plan.source if relative.as_posix() == _GATEWAY_PASSWORD else backup) / relative
            destination = plan.target / relative
            try:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_file, destination)
            except OSError as exc:
                errors.append(f'{relative}: {exc}')
            else:
                copied.append(relative)
    except OSError as exc:
        errors.append(str(exc))
    receipt = plan.target / 'migration-receipt.json'
    _write_json(receipt, dict(schema=1, source=str(plan.source), target=str(plan.target),
                              applied_at=time.time(), backup=str(backup) if backup else None,
                              copied=[str(p) for p in copied], conflicts=[str(p) for p in plan.missing],
                              errors=errors, live_target=str(plan.target)))
    return MigrationResult(applied=bool(copied), source=plan.source, target=plan.target,
                           copied=tuple(copied), skipped=plan.missing, backup=backup,
                           receipt=receipt, errors=tuple(errors))


def _fingerprint(folder):
    """A cheap identity of a folder's contents, so "nothing changed" is a fact."""
    count = 0
    size = 0
    newest = 0.0
    try:
        for path in Path(folder).rglob('*'):
            try:
                info = path.stat()
            except OSError:
                continue
            count += 1
            size += info.st_size
            newest = max(newest, info.st_mtime)
    except OSError:
        return None
    return dict(files=count, bytes=size, newest=newest)


def run_startup_migration(layout, *, environ=None, executable=None, package=None, now=None):
    """Move a data folder an earlier build left behind - once, and say so.

    The old folder is never deleted and a file that already differs in the new
    one is never overwritten, so the worst case is a folder the user still has
    and a receipt that names which copy is live.  It repeats only when the old
    folder actually changed, which is why the record is kept next to the data.
    """
    from .host import journal, read_preferences, update_preferences

    environ = os.environ if environ is None else environ
    # A custom data folder is a separate workspace, not permission to import
    # the current checkout or another installation into it.
    previous = environ.get('PROXY_WORKBENCH_PREVIOUS_DATA')
    if _separate_profile(layout, executable):
        roots = ()
    elif previous:
        roots = (Path(previous).expanduser(),)
    elif layout.mode == 'per-user':
        roots = legacy_data_roots(layout, environ=environ, executable=executable, package=package)
    else:
        roots = ()
    if not roots:
        return dict(applied=False, reason=tr('старой папки нет', 'there is no legacy folder'))
    preferences = read_preferences(layout)
    record = preferences['migrations']
    stamp = time.time() if now is None else now
    performed = []
    for root in roots:
        fingerprint = _fingerprint(root)
        if fingerprint is None:
            continue
        known = record.get(str(root))
        if isinstance(known, dict) and known.get('fingerprint') == fingerprint:
            continue
        plan = plan_migration(layout, source=root, now=now)
        if plan.empty:
            record[str(root)] = dict(fingerprint=fingerprint, at=stamp, files=0, applied=False)
            continue
        result = apply_migration(plan, execute=True)
        performed.append(dict(source=str(result.source), files=len(result.copied),
                              bytes=plan.total_bytes, conflicts=len(result.skipped),
                              errors=list(result.errors), backup=str(result.backup) if result.backup else None))
        record[str(root)] = dict(fingerprint=fingerprint, at=stamp, files=len(result.copied),
                                 applied=result.applied, conflicts=len(result.skipped),
                                 errors=list(result.errors))
    if not performed:
        return dict(applied=False, reason=tr('старые папки не менялись', 'the legacy folders did not change'))
    update_preferences(layout, migrations=record)
    journal(layout, 'migration.applied', moved=performed)
    return dict(applied=True, moved=performed,
                reason=tr('данные перенесены из старой папки', 'the data was moved from the old folder'))


# --------------------------------------------------------------------------
# shared file helpers
# --------------------------------------------------------------------------

def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(READ_CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def _backup_path(source, now=None):
    stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(now if now is not None else time.time()))
    return source.parent / f'{source.name}-{BACKUP_PREFIX}{stamp}'


def _same_content(left, right):
    """True when two files are byte-identical.

    Size alone is not enough: two settings files of the same length with
    different content are a conflict, and overwriting one of them would lose
    whichever the user wrote last.
    """
    left, right = Path(left), Path(right)
    if left.stat().st_size != right.stat().st_size:
        return False
    return sha256_file(left) == sha256_file(right)


def _write_json(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False)
    try:
        with handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())           # Without it a power cut can leave the new name with an empty file.
        patiently(lambda: os.replace(handle.name, path), BRIEF)
    except BaseException:
        _unlink(handle.name)
        raise


def _unlink(path):
    try:
        patiently(lambda: Path(path).unlink(), BRIEF)
    except OSError:
        pass


_GATEWAY_PASSWORD = 'gateway-password.json'
_COPY_EXCLUDED = frozenset({
    _GATEWAY_PASSWORD,
    'desktop-instance.lock',
    'desktop-control.sock',
    'unblock/owner.json',
})


def _copy_tree(source, destination, database=None):
    """Copy a data folder, taking the database through the SQLite backup API.

    Copying a live WAL database file by file can produce a torn copy, so the
    main database is snapshotted by SQLite and the side files are then ignored.
    Returns the backup path, or None when nothing could be written.
    """
    from proxy_workbench.base import vault as os_vault
    source, destination = Path(source), Path(destination)
    if not source.is_dir():
        return None
    try:
        os_vault.ensure_private_dir(destination, 0o700)
        for path in sorted(source.rglob('*')):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(source)
            if rel.as_posix() in _COPY_EXCLUDED:
                continue
            if database is not None and str(path) in {str(database) + ending
                                                      for ending in ('-wal', '-shm', '-journal')}:
                continue
            target = destination / rel
            os_vault.ensure_private_dir(target.parent, 0o700)
            if database is not None and path == Path(database):
                _snapshot_database(path, target)
            else:
                shutil.copy2(path, target)
            os_vault.restrict_path(target, 0o600)
    except OSError:
        return None
    return destination


def _snapshot_database(source, target):
    try:
        with closing(sqlite3.connect(Path(source).resolve().as_uri() + '?mode=ro', uri=True)) as reader, \
                closing(sqlite3.connect(target)) as writer:
            reader.backup(writer)
    except sqlite3.Error:
        shutil.copy2(source, target)
