"""Desktop delivery: where a run writes, how an old data folder moves, and what an update may do.

The product's user interface is the existing loopback browser GUI, so this module
is a thin host, not a second front end: it resolves writable paths, prepares a
worker command, and hands the rest to ``gui.main``.  A new GUI framework is only
justified by a limitation this code can name, and no such limitation is known.

Three rules shape everything here:

* an installed application never writes into its own bundle - ``.app`` and
  ``Program Files`` are read-only for a normal user, and a frozen build that
  writes next to its executable (the old ``paths.default_data``) cannot run
  there at all;
* portable mode is a decision the user makes explicitly, never a fallback that
  happens when a writable folder happens to exist;
* an artifact that was not signed is reported as unsigned.  Nothing in this
  module creates, buys or stores a signing credential.

The lower half of the module is the platform layer of F22: the part that owns
the running instance.  A browser tab is not the application - closing it must
not stop the background work, quitting must, a second launch has to reach the
first one instead of starting a rival, the login item is the user's decision
and nobody else's, and a machine that fell asleep has to be told about it.
"""
from __future__ import annotations

from pathlib import Path
import sys

if __name__ == '__main__' and not __package__ and not getattr(sys, 'frozen', False):
    # A source login runs this file from an arbitrary cwd. Remove the script
    # directory before any import can mistake our secrets.py for the stdlib.
    package_dir = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == package_dir:
        sys.path.pop(0)
    sys.path.insert(0, str(package_dir.parent))
    __package__ = 'proxy_workbench'

import argparse
import contextlib
from contextlib import closing
from dataclasses import dataclass, field
import hashlib
import json
import os
import plistlib
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import tempfile
import threading
import time

from .i18n import tr
from .paths import PACKAGE

# A marker file next to the executable is the only portable-mode signal: an
# environment variable is a per-launch override, not a durable decision.
PORTABLE_MARKER_NAME = 'proxy-workbench-portable.json'
PORTABLE_PROFILE_ID = '.proxy-workbench-profile-v1'
DATA_ENV = 'PROXY_WORKBENCH_DATA'
CACHE_ENV = 'PROXY_WORKBENCH_CACHE'
LOGS_ENV = 'PROXY_WORKBENCH_LOGS'
PORTABLE_ENV = 'PROXY_WORKBENCH_PORTABLE'
UPDATE_MANIFEST_ENV = 'PROXY_WORKBENCH_UPDATE_MANIFEST'
# Mirrors db.SCHEMA_VERSION.  The real number is read from db at run time; this
# value is only the fallback for a tree where the storage layer is absent, and
# tests/test_desktop_signing.py fails when the two disagree.
FALLBACK_SCHEMA_VERSION = 21
UPDATE_STATE_NAME = 'update-state.json'
BACKUP_PREFIX = 'pre-update-'
READ_CHUNK = 1024 * 1024
# F22 platform layer.
PREFERENCES_NAME = 'desktop-preferences.json'
JOURNAL_NAME = 'desktop-journal.jsonl'
JOURNAL_MAX_RECORDS = 400
INSTANCE_LOCK_NAME = 'desktop-instance.lock'
CONTROL_SOCKET_NAME = 'desktop-control.sock'
CONTROL_MAX_LINE = 64 * 1024
CONTROL_TIMEOUT_S = 5.0
#: How long ``--quit`` waits for the instance to let go: the interface gives a
#: running worker up to 45 seconds to stop before it exits.
QUIT_WAIT_S = 60.0
TRAY_HELPER_NAME = 'proxy-workbench-tray'
TRAY_READY_TIMEOUT_S = 25.0
PLATFORM_POLL_S = 5.0
WAKE_GAP_S = 90.0
AUTOSTART_ID = 'com.proxy-workbench.desktop'
AUTOSTART_VALUE = 'ProxyWorkbench'
WINDOWS_RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
AUTOSTART_DESKTOP_NAME = 'proxy-workbench.desktop'
#: Flags this host consumes; everything else is passed on to the interface.
HOST_FLAGS = ('--background', '--no-tray')
# Only a packaged launcher's in-process choice can pin the active profile.
# A worker starts at the same launcher and recomputes it from its own location.
_portable_session = None

__all__ = [
    'DesktopError', 'LayoutError', 'UpdateError',
    'Layout', 'resolve_layout', 'ensure_layout', 'is_writable_dir',
    'PORTABLE_MARKER_NAME', 'PORTABLE_PROFILE_ID', 'portable_marker', 'is_portable',
    'write_portable_marker', 'activate_portable',
    'frozen', 'app_root', 'portable_root', 'macos_bundle', 'resource_root', 'resource_path',
    'worker_command', 'child_environment', 'child_cwd', 'describe_environment',
    'MigrationPlan', 'MigrationResult', 'legacy_data_roots', 'plan_migration', 'apply_migration',
    'UpdateManifest', 'UpdateNotice', 'Verification', 'SchemaCompatibility', 'UpdatePlan',
    'UpdateResult', 'compare_versions', 'read_manifest', 'find_update', 'data_schema_version',
    'supported_schema_version', 'schema_compatible', 'verify_artifact', 'plan_update', 'apply_update',
    'SigningStatus', 'NotarizationStatus', 'SignatureInfo', 'signing_status', 'notarization_status',
    'signature_of', 'publish_label',
    'Instance', 'ControlServer', 'control_request', 'read_instance', 'InstanceLock',
    'AutostartStatus', 'autostart_status', 'enable_autostart', 'disable_autostart',
    'PlatformObserver', 'network_fingerprint', 'mark_jobs_suspended', 'close_job_sleeps',
    'journal', 'read_journal', 'read_preferences', 'interface_holder', 'published_url',
    'open_schedule_engine', 'wake_tick', 'run_startup_migration', 'DesktopHost', 'main',
]


class DesktopError(Exception):
    """Base class for delivery problems that have a user-visible action."""


class LayoutError(DesktopError):
    """A path that has to be writable cannot be written."""


class UpdateError(DesktopError):
    """An update was refused before anything was changed."""


# --------------------------------------------------------------------------
# platform facts
# --------------------------------------------------------------------------

def frozen():
    """True inside a PyInstaller bundle, where the package lives in a temp dir."""
    return bool(getattr(sys, 'frozen', False))


def macos_bundle(executable=None):
    """The ``.app`` directory containing the executable, or None off macOS bundles.

    The path inside a bundle is ``…/App.app/Contents/MacOS/App``, so the bundle
    is two levels above the executable's directory, not one.
    """
    path = Path(executable or sys.executable).resolve()
    binaries = path.parent
    if binaries.name != 'MacOS':
        return None
    contents = binaries.parent
    return contents.parent if contents.name == 'Contents' and contents.parent.name.endswith('.app') else None


def app_root(executable=None):
    """Directory that holds the running executable - usually not writable."""
    return Path(executable or sys.executable).resolve().parent


def portable_root(executable=None):
    """The unit a user moves to a USB stick: the ``.app`` bundle, else the program folder."""
    return macos_bundle(executable) or app_root(executable)


def resource_root():
    """Read-only root of packaged resources (UI, sources.json).

    PyInstaller unpacks bundled data into ``sys._MEIPASS``; a source checkout
    reads straight from the package.  Nothing here ever writes to this path.
    """
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        return Path(meipass)
    return PACKAGE


def resource_path(*parts):
    """Absolute path of one packaged resource; missing resources raise OSError."""
    return resource_root().joinpath(*parts)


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
    path = portable_marker(root)
    payload = dict(schema=1, product='proxy-workbench',
                   requested_at=time.time() if now is None else now,
                   data='data', cache='cache', logs='logs')
    path.parent.mkdir(parents=True, exist_ok=True)
    _write_json(path, payload)
    return path


def _per_user_bases(environ, home, platform):
    """Standard per-user data, cache and log roots, in that order."""
    if platform == 'win32':
        local = environ.get('LOCALAPPDATA') or str(home / 'AppData' / 'Local')
        roaming = environ.get('APPDATA') or local
        return (Path(local) / 'proxy-workbench',
                Path(local) / 'proxy-workbench' / 'Cache',
                Path(roaming) / 'proxy-workbench' / 'Logs')
    if platform == 'darwin':
        support = home / 'Library' / 'Application Support'
        return (support / 'proxy-workbench', home / 'Library' / 'Caches' / 'proxy-workbench',
                home / 'Library' / 'Logs' / 'proxy-workbench')
    data = Path(environ.get('XDG_DATA_HOME') or home / '.local' / 'share')
    cache = Path(environ.get('XDG_CACHE_HOME') or home / '.cache')
    state = Path(environ.get('XDG_STATE_HOME') or home / '.local' / 'state')
    return data / 'proxy-workbench', cache / 'proxy-workbench', state / 'proxy-workbench' / 'logs'


def _is_checkout(package):
    parent = Path(package).parent
    return (parent / 'pyproject.toml').is_file() and (parent / 'Start.bat').is_file()


def resolve_layout(environ=None, *, frozen_=None, executable=None, platform=None,
                   home=None, package=None):
    """Resolve data, cache and logs for this launch.

    A packaged portable launcher pins its profile before dispatch. For other
    launches and explicit layout calculations the order is:

    1. ``PROXY_WORKBENCH_DATA`` - an explicit path, per launch;
    2. ``PROXY_WORKBENCH_PORTABLE=1`` - portable for this launch only;
    3. a marker file next to the program - a durable portable decision;
    4. an installed build (frozen, or a folder that is not writable) - per-user;
    5. a source checkout - the ``data/`` folder the project has always used;
    6. anything else - per-user.

    Rule 5 keeps ``Start.bat``/``run.sh``/pipx behaviour identical to today.
    Rule 4 is the change F23 asks for: a frozen build no longer writes next to
    its executable, because that place is read-only on macOS and in Program
    Files.
    """
    if executable is None and (environ is None or environ is os.environ):
        if _portable_session is None and sys.platform == 'win32' and frozen():
            from .portable_profile import prepare_windows
            result = prepare_windows(sys.argv[1:])
            if result is not None:
                raise SystemExit(result)
        if _portable_session is not None:
            return _portable_session
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    is_frozen = frozen() if frozen_ is None else bool(frozen_)
    home = Path(home) if home is not None else Path(environ.get('HOME') or Path.home())
    package = Path(package) if package is not None else PACKAGE
    program = Path(executable) if executable is not None else Path(sys.executable)
    root = portable_root(program)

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


def activate_portable(layout):
    """Keep the CLI, host, GUI and subprocess defaults on one prepared profile."""
    global _portable_session
    if not layout.portable:
        raise LayoutError('A portable profile is required.')
    _portable_session = layout
    os.environ.update({DATA_ENV: str(layout.data), CACHE_ENV: str(layout.cache), LOGS_ENV: str(layout.logs)})


def ensure_layout(layout):
    """Create the three folders, or explain which one cannot be written.

    A read-only bundle is a supported state, not a crash: the caller gets a
    LayoutError naming the folder and the override that fixes it.
    """
    for folder in (layout.data, layout.cache, layout.logs):
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise LayoutError(tr(
                f'Не удалось создать папку {folder}: {exc}. Укажите writable-путь через {DATA_ENV}.',
                f'Cannot create {folder}: {exc}. Point {DATA_ENV} at a writable folder.')) from exc
        if not os.access(folder, os.W_OK | os.X_OK):
            raise LayoutError(tr(
                f'Папка {folder} доступна только для чтения. Укажите writable-путь через {DATA_ENV} '
                f'или включите portable mode.',
                f'{folder} is read-only. Point {DATA_ENV} at a writable folder or use portable mode.'))
    return layout


# --------------------------------------------------------------------------
# worker command, child environment, cwd
# --------------------------------------------------------------------------

def worker_command(*args, executable=None):
    """Command line that runs the CLI in a child process, frozen or not.

    Frozen, the executable is the program itself, so arguments must be CLI
    arguments - ``gui`` has already been consumed.  Not frozen, the module
    entry point is used so an editable checkout keeps working.
    """
    program = str(Path(executable) if executable is not None else sys.executable)
    if frozen():
        return [program, *args]
    return [program, '-u', '-m', 'proxy_workbench', *args]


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


def describe_environment(layout=None):
    """Everything a diagnostic bundle needs to explain where files went."""
    layout = layout or resolve_layout()
    return dict(layout=layout.as_dict(), frozen=frozen(), executable=str(Path(sys.executable).resolve()),
                resource_root=str(resource_root()), portable_root=str(layout.root if layout.portable else portable_root()),
                writable=is_writable_dir(layout.data), python=sys.version.split()[0])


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
        if relative.as_posix() in ('proxies.sqlite3-wal', 'proxies.sqlite3-shm', 'proxies.sqlite3-journal'):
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
            source_file = backup / relative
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


# --------------------------------------------------------------------------
# updates
# --------------------------------------------------------------------------

_VERSION_PART = re.compile(r'(\d+|[A-Za-z]+)')


def _update_fields(items):
    fields = dict(items)
    if len(fields) != len(items):
        raise UpdateError('Duplicate key in update metadata.')
    return fields


def compare_versions(left, right):
    """-1/0/1 for two dotted versions; a pre-release tag sorts before its release.

    Each part is ``(rank, value)``: a number outranks a pre-release tag, and a
    pre-release tag outranks the end of the string.  Without that third rank
    ``3.0.0rc1`` would be cut off at the first missing part and compare as
    newer than the release it precedes.
    """
    def parts(value):
        return [(0, int(chunk)) if chunk.isdigit() else (1, chunk)
                for chunk in _VERSION_PART.findall(str(value or ''))]

    a, b = parts(left), parts(right)
    for index in range(max(len(a), len(b))):
        x = a[index] if index < len(a) else (2, '')
        y = b[index] if index < len(b) else (2, '')
        if x != y:
            return -1 if x < y else 1
    return 0


@dataclass(frozen=True)
class UpdateManifest:
    """A release description a user can be shown and a file can be checked against.

    Fields the publisher does not fill in are refused rather than guessed:
    ``sha256`` is mandatory, and ``signature``/``key_id`` are the only source
    of a signed claim.
    """

    version: str
    url: str
    sha256: str
    size: int | None = None
    channel: str = 'stable'
    released_at: float | None = None
    min_data_schema: int | None = None
    max_data_schema: int | None = None
    signature: str | None = None
    key_id: str | None = None
    notes_url: str | None = None
    extra: dict = field(default_factory=dict, repr=False, compare=False)

    REQUIRED = ('version', 'url', 'sha256')

    @classmethod
    def from_dict(cls, payload):
        if not isinstance(payload, dict):
            raise UpdateError(tr('Манифест обновления должен быть объектом JSON.',
                                 'The update manifest must be a JSON object.'))
        missing = [name for name in cls.REQUIRED if not payload.get(name)]
        if missing:
            raise UpdateError(tr(f'В манифесте обновления нет: {", ".join(missing)}.',
                                 f'The update manifest is missing: {", ".join(missing)}.'))
        if not isinstance(payload['sha256'], str) or not re.fullmatch('[a-fA-F0-9]{64}', payload['sha256']):
            raise UpdateError('Invalid sha256 in update manifest.')
        for name in ('size', 'min_data_schema', 'max_data_schema'):
            value = payload.get(name)
            if value is not None and (type(value) is not int or value < int(name == 'size')):
                raise UpdateError(f'Invalid {name} in update manifest.')
        low, high = payload.get('min_data_schema'), payload.get('max_data_schema')
        if low is not None and high is not None and low > high:
            raise UpdateError('Invalid database schema range.')
        for name in ('version', 'url', 'signature', 'key_id', 'channel'):
            value = payload.get(name)
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise UpdateError(f'Invalid {name} in update manifest.')
        if payload.get('released_at') is not None and type(payload['released_at']) not in (int, float):
            raise UpdateError('Invalid release timestamp.')
        known = {name for name in ('version', 'url', 'sha256', 'size', 'channel', 'released_at',
                                   'min_data_schema', 'max_data_schema', 'signature', 'key_id', 'notes_url')}
        return cls(version=str(payload['version']), url=str(payload['url']),
                   sha256=str(payload['sha256']).lower(),
                   size=int(payload['size']) if payload.get('size') is not None else None,
                   channel=str(payload.get('channel') or 'stable'),
                   released_at=float(payload['released_at']) if payload.get('released_at') is not None else None,
                   min_data_schema=_optional_int(payload, 'min_data_schema'),
                   max_data_schema=_optional_int(payload, 'max_data_schema'),
                   signature=payload.get('signature') or None, key_id=payload.get('key_id') or None,
                   notes_url=payload.get('notes_url') or None,
                   extra={k: v for k, v in payload.items() if k not in known})

    @classmethod
    def from_file(cls, path):
        path = Path(path)
        try:
            payload = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_update_fields)
        except OSError as exc:
            raise UpdateError(tr(f'Не удалось прочитать манифест обновления {path}: {exc}.',
                                 f'Cannot read the update manifest {path}: {exc}.')) from exc
        except ValueError as exc:
            raise UpdateError(tr(f'Манифест обновления {path} не является корректным JSON: {exc}.',
                                 f'The update manifest {path} is not valid JSON: {exc}.')) from exc
        return cls.from_dict(payload)

    def as_dict(self):
        return dict(version=self.version, url=self.url, sha256=self.sha256, size=self.size,
                    channel=self.channel, released_at=self.released_at,
                    min_data_schema=self.min_data_schema, max_data_schema=self.max_data_schema,
                    signature=self.signature, key_id=self.key_id, notes_url=self.notes_url, **self.extra)


def _optional_int(payload, name):
    value = payload.get(name)
    return None if value is None else int(value)


@dataclass(frozen=True)
class UpdateNotice:
    """What the user is told before anything is downloaded or replaced."""

    current_version: str
    manifest: UpdateManifest
    reason: str = ''

    @property
    def available(self):
        return compare_versions(self.manifest.version, self.current_version) > 0

    @property
    def signed_claim(self):
        return bool(self.manifest.signature)

    def as_dict(self):
        return dict(current_version=self.current_version, available=self.available,
                    version=self.manifest.version, url=self.manifest.url, sha256=self.manifest.sha256,
                    channel=self.manifest.channel, released_at=self.manifest.released_at,
                    notes_url=self.manifest.notes_url, reason=self.reason,
                    signed_claim=self.signed_claim)


def read_manifest(path_or_payload):
    """Accept a path or an already parsed payload; both end at one place."""
    if isinstance(path_or_payload, (dict, UpdateManifest)):
        return path_or_payload if isinstance(path_or_payload, UpdateManifest) else UpdateManifest.from_dict(path_or_payload)
    return UpdateManifest.from_file(path_or_payload)


def find_update(current_version, manifest, *, channel=None):
    """A notice when the manifest offers something newer, else None."""
    manifest = read_manifest(manifest)
    if channel and manifest.channel != channel:
        return None
    notice = UpdateNotice(current_version=current_version, manifest=manifest)
    if not notice.available:
        return None
    return UpdateNotice(current_version, manifest, tr('доступна новая версия', 'a newer version is available'))


def data_schema_version(data):
    """``PRAGMA user_version`` of the database in a data folder, or None."""
    path = Path(data) / 'proxies.sqlite3'
    try:
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            return None
        from . import db
        uri = path.absolute().as_uri() + '?mode=ro'
        if not any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
            uri += '&immutable=1'
        with closing(sqlite3.connect(uri, uri=True)) as conn:
            version, app_id = db.read_header(conn)
            return version if app_id in (0, db.APPLICATION_ID) else None
    except (sqlite3.Error, ValueError, OSError):
        return None


def supported_schema_version():
    """The newest schema this build can open, read from the storage layer."""
    try:
        from . import db
    except ImportError:
        return FALLBACK_SCHEMA_VERSION
    version = getattr(db, 'SCHEMA_VERSION', None)
    return FALLBACK_SCHEMA_VERSION if version is None else int(version)


@dataclass(frozen=True)
class SchemaCompatibility:
    compatible: bool
    data_version: int | None
    supported: int
    manifest: UpdateManifest
    reason: str

    def as_dict(self):
        return dict(compatible=self.compatible, data_version=self.data_version, supported=self.supported,
                    min_data_schema=self.manifest.min_data_schema,
                    max_data_schema=self.manifest.max_data_schema, reason=self.reason)


def schema_compatible(data, manifest):
    """Refuse an update whose schema contract does not cover the user's data.

    Three independent checks, because each fails differently: the manifest may
    promise to read the current data, the manifest may promise to leave it
    alone, and this build must be able to open a database of that version.
    """
    manifest = read_manifest(manifest)
    version = data_schema_version(data)
    supported = supported_schema_version()
    if version is None:
        try:
            (Path(data) / 'proxies.sqlite3').lstat()
        except FileNotFoundError:
            pass
        except OSError:
            return SchemaCompatibility(False, None, supported, manifest, 'Cannot inspect the database.')
        else:
            return SchemaCompatibility(False, None, supported, manifest, tr(
                'Невозможно подтвердить схему существующей базы.', 'Cannot verify the existing database schema.'))
        return SchemaCompatibility(True, None, supported, manifest, tr(
            'базы ещё нет - обновление не может её сломать', 'no database yet - an update cannot break it'))
    if version > supported:
        return SchemaCompatibility(False, version, supported, manifest, tr(
            f'база версии {version} новее этой программы ({supported})',
            f'the database is version {version}, newer than this build ({supported})'))
    if manifest.min_data_schema is not None and version < manifest.min_data_schema:
        return SchemaCompatibility(False, version, supported, manifest, tr(
            f'новая версия читает базу от {manifest.min_data_schema}, у вас {version}',
            f'the new version needs schema {manifest.min_data_schema}, this database is {version}'))
    if manifest.max_data_schema is not None and version > manifest.max_data_schema:
        return SchemaCompatibility(False, version, supported, manifest, tr(
            f'новая версия не обещает работу с базой версии {version}',
            f'the new version does not claim support for schema {version}'))
    return SchemaCompatibility(True, version, supported, manifest, tr(
        'схема совместима', 'the schema is compatible'))


@dataclass(frozen=True)
class SignatureInfo:
    signed: bool
    authority: str = ''
    kind: str = 'unknown'
    reason: str = ''

    def as_dict(self):
        return dict(signed=self.signed, authority=self.authority, kind=self.kind, reason=self.reason)


@dataclass(frozen=True)
class Verification:
    ok: bool
    path: Path
    digest: str
    digest_matches: bool
    size_matches: bool
    signature: SignatureInfo
    reason: str = ''

    @property
    def signed(self):
        return self.signature.signed

    def as_dict(self):
        return dict(ok=self.ok, path=str(self.path), digest=self.digest,
                    digest_matches=self.digest_matches, size_matches=self.size_matches,
                    signature=self.signature.as_dict(), reason=self.reason)


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(READ_CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def verify_artifact(path, manifest, *, platform=None, runner=None, finder=None):
    """Check a downloaded file against the manifest before anything is replaced.

    ``ok`` requires a matching digest.  A signature is reported only when a
    real check ran: a missing tool or a missing identity means ``signed=False``
    with a reason, never ``True`` by assumption.
    """
    path = Path(path)
    manifest = read_manifest(manifest)
    platform = sys.platform if platform is None else platform
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        return Verification(False, path, '', False, False, SignatureInfo(False, reason=tr(
            'файла нет', 'the file is missing')), tr('файла нет', 'the file is missing'))
    size = path.stat().st_size
    digest = sha256_file(path)
    digest_matches = digest.lower() == manifest.sha256.lower()
    size_matches = manifest.size is None or int(manifest.size) == size
    signature = (signature_of(path.absolute(), platform=platform, runner=runner, finder=finder)
                 if digest_matches and size_matches else SignatureInfo(False))
    if not digest_matches:
        reason = tr('контрольная сумма не совпала', 'the checksum does not match')
    elif not size_matches:
        reason = tr('размер не совпал с манифестом', 'the size does not match the manifest')
    elif manifest.signature or manifest.key_id:
        reason = tr('Для подписи манифеста нужен доверенный ключ.',
                    'Use update_preflight with a trusted key to verify the manifest signature.')
        return Verification(False, path, digest, True, True, signature, reason)
    else:
        reason = tr('файл соответствует манифесту', 'the file matches the manifest')
    return Verification(digest_matches and size_matches, path, digest, digest_matches, size_matches,
                        signature, reason)


@dataclass(frozen=True)
class UpdatePlan:
    """An update that passed every check, plus what has to happen to apply it."""

    layout: Layout
    manifest: UpdateManifest
    artifact: Path
    verification: Verification
    compatibility: SchemaCompatibility
    target: Path
    backup: Path
    receipt: Path
    executable: bool = True
    previous_digest: str = ''

    @property
    def ready(self):
        return self.executable and self.verification.ok and self.compatibility.compatible

    def as_dict(self):
        return dict(ready=self.ready, target=str(self.target), backup=str(self.backup),
                    receipt=str(self.receipt), executable=self.executable,
                    manifest=self.manifest.as_dict(), verification=self.verification.as_dict(),
                    compatibility=self.compatibility.as_dict())


@dataclass(frozen=True)
class UpdateResult:
    applied: bool
    plan: UpdatePlan
    installed: Path | None = None
    backup: Path | None = None
    rolled_back: bool = False
    receipt: Path | None = None
    errors: tuple = ()
    preview: bool = False

    @property
    def ok(self):
        return self.applied and not self.errors

    def as_dict(self):
        return dict(applied=self.applied, ok=self.ok, installed=str(self.installed) if self.installed else None,
                    backup=str(self.backup) if self.backup else None, rolled_back=self.rolled_back,
                    receipt=str(self.receipt) if self.receipt else None, errors=list(self.errors),
                    preview=self.preview)


def _backup_path(source, now=None):
    stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(now if now is not None else time.time()))
    return source.parent / f'{source.name}-{BACKUP_PREFIX}{stamp}'


def _isolated_file(path, *, saved=False):
    """The legacy byte-copy API is not an installer or a package extractor."""
    path = Path(path)
    if (path.is_symlink() or not path.is_file() or path.suffix != ('.previous' if saved else '')
            or path.samefile(sys.executable) or path.stat().st_mode & 0o111):
        return False
    with path.open('rb') as stream:
        return not stream.read(4).startswith((b'MZ', b'#!', b'PK', b'\x7fELF'))


def plan_update(layout, manifest, artifact, *, executable=None, platform=None, runner=None, now=None):
    """Preview a local file transfer. Never replace the interpreter or a running program."""
    manifest = read_manifest(manifest)
    target = Path(executable or sys.executable).absolute()
    artifact = Path(artifact).absolute()
    verification = verify_artifact(artifact, manifest, platform=platform, runner=runner)
    compatibility = schema_compatible(layout.data, manifest)
    root = layout.data.parent.resolve()
    allowed = (executable is not None and not layout.data.is_symlink() and root != root.parent
               and all(path.resolve().is_relative_to(root) and not path.resolve().is_relative_to(layout.data.resolve())
                       and _isolated_file(path) for path in (target, artifact))
               and not target.samefile(artifact))
    return UpdatePlan(layout=layout, manifest=manifest, artifact=artifact, verification=verification,
                      compatibility=compatibility, target=target, executable=allowed,
                      previous_digest=sha256_file(target) if allowed else '',
                      backup=_backup_path(layout.data, now=now), receipt=layout.data / UPDATE_STATE_NAME)


def _backup_digest(folder):
    """Bind the pending receipt to all saved content, including settings."""
    digest = hashlib.sha256()
    for path in sorted(folder.rglob('*')):
        if path.is_symlink():
            raise UpdateError('A backup cannot contain symbolic links.')
        if path.is_file():
            digest.update(str(path.relative_to(folder)).encode('utf-8') + b'\0')
            digest.update(sha256_file(path).encode('ascii'))
    return digest.hexdigest()


def _check_saved_data(plan):
    backup = plan.backup
    if backup.is_symlink() or not backup.is_dir():
        raise UpdateError('The pre-update backup is missing.')
    database = backup / 'proxies.sqlite3'
    version = plan.compatibility.data_version
    if version is not None:
        if database.is_symlink() or not database.is_file():
            raise UpdateError('Missing database backup.')
        with closing(sqlite3.connect(database.absolute().as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
            if (version > supported_schema_version() or conn.execute('PRAGMA user_version').fetchone()[0] != version
                    or conn.execute('PRAGMA quick_check(1)').fetchone() != ('ok',)):
                raise UpdateError('The saved database is not compatible with the previous program.')
    elif database.exists():
        raise UpdateError('Unexpected database in the saved data.')
    return _backup_digest(backup)


def apply_update(plan, *, execute=False):
    """Legacy isolated file copy only. Signed installer previews never call this."""
    if not plan.ready:
        reasons = [plan.verification.reason] if not plan.verification.ok else []
        if not plan.compatibility.compatible:
            reasons.append(plan.compatibility.reason)
        if not plan.executable:
            reasons.append('Executable and installer replacement is disabled.')
        return UpdateResult(False, plan, errors=tuple(reasons))
    if not execute:
        return UpdateResult(False, plan, backup=plan.backup, receipt=plan.receipt, preview=True)
    pending = plan.receipt.with_name(UPDATE_STATE_NAME + '.pending')
    previous = plan.target.with_name(plan.target.name + '.previous')
    backup = staged = installed = None
    try:
        if (not _isolated_file(plan.target) or not _isolated_file(plan.artifact)
                or plan.manifest.signature or plan.manifest.key_id
                or sha256_file(plan.target) != plan.previous_digest
                or schema_compatible(plan.layout.data, plan.manifest) != plan.compatibility
                or any(os.path.lexists(file) for file in (previous, pending, plan.backup, plan.receipt))):
            raise UpdateError('Stale plan or unresolved previous update.')
        with tempfile.NamedTemporaryFile(dir=plan.target.parent, delete=False) as stage:
            staged = Path(stage.name)
        shutil.copy2(plan.artifact, staged)
        if (sha256_file(staged) != plan.manifest.sha256 or staged.stat().st_mode & 0o111
                or (plan.manifest.size is not None and staged.stat().st_size != plan.manifest.size)):
            raise UpdateError('The staged file does not match the verified artifact.')
        backup = _copy_tree(plan.layout.data, plan.backup, database=plan.layout.data / 'proxies.sqlite3')
        if not backup:
            raise UpdateError('Could not back up the data directory.')
        backup_digest = _check_saved_data(plan)
        with previous.open('xb') as saved, plan.target.open('rb') as original:
            shutil.copyfileobj(original, saved)
        if sha256_file(previous) != plan.previous_digest:
            raise UpdateError('The previous file changed during staging.')
        record = dict(schema=1, started_at=time.time(), version=plan.manifest.version,
                      backup=str(backup), target=str(plan.target), sha256=plan.verification.digest,
                      signed=plan.verification.signed, signature=plan.verification.signature.as_dict(),
                      previous_sha256=plan.previous_digest, backup_sha256=backup_digest)
        _write_json(pending, record)
        os.replace(staged, plan.target)
        installed = plan.target
        _write_json(plan.receipt, dict(record, applied_at=time.time()))
    except (OSError, sqlite3.Error, UpdateError) as exc:
        # Never replace an intact target with a partially copied previous file.
        restored = installed is not None and _restore_program(plan.target, previous)
        if staged is not None and installed is None:
            _unlink(staged)
        return UpdateResult(False, plan, backup=backup, rolled_back=restored, errors=(str(exc),))
    return UpdateResult(True, plan, installed=installed, backup=backup, receipt=plan.receipt)


def rollback(plan, *, execute=False):
    """Restore a verified pair. Retain the newer data separately, never downgrade it in place."""
    if not execute:
        return UpdateResult(False, plan, backup=plan.backup, preview=True)
    previous = plan.target.with_name(plan.target.name + '.previous')
    pending = plan.receipt.with_name(UPDATE_STATE_NAME + '.pending')
    current = plan.layout.data
    aside = current.parent / (current.name + '-from-newer-' + time.strftime('%Y%m%d-%H%M%S'))
    try:
        if (not plan.ready or not _isolated_file(previous, saved=True) or not _isolated_file(plan.target)
                or current.is_symlink() or pending.is_symlink() or not pending.is_file()
                or os.path.lexists(aside)):
            raise UpdateError('No safe rollback is available.')
        record = json.loads(pending.read_text(encoding='utf-8'), object_pairs_hook=_update_fields)
        if (not isinstance(record, dict) or record.get('schema') != 1 or record.get('version') != plan.manifest.version
                or record.get('target') != str(plan.target) or record.get('backup') != str(plan.backup)
                or record.get('sha256') != plan.manifest.sha256
                or record.get('previous_sha256') != plan.previous_digest
                or sha256_file(previous) != plan.previous_digest
                or record.get('backup_sha256') != _check_saved_data(plan)):
            raise UpdateError('The pending update does not match the saved program and data.')
        with tempfile.TemporaryDirectory(dir=current.parent) as temp:
            restored = Path(temp) / 'restored'
            shutil.copytree(plan.backup, restored, symlinks=True)
            if _backup_digest(restored) != record['backup_sha256']:
                raise UpdateError('The restored copy does not match the backup.')
            os.replace(current, aside)
            try:
                os.replace(restored, current)
                os.replace(previous, plan.target)
            except OSError:
                if current.exists():
                    os.replace(current, restored)
                os.replace(aside, current)
                raise
    except (OSError, ValueError, sqlite3.Error, UpdateError) as exc:
        return UpdateResult(False, plan, backup=plan.backup, errors=(str(exc),))
    return UpdateResult(False, plan, backup=plan.backup, rolled_back=True)


# --------------------------------------------------------------------------
# signing and notarization
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class SigningStatus:
    """Whether this machine can sign, and what is missing if it cannot."""

    platform: str
    tool: str
    available: bool
    identity: str = ''
    reason: str = ''
    env_names: tuple = ()

    def as_dict(self):
        return dict(platform=self.platform, tool=self.tool, available=self.available,
                    identity=self.identity, reason=self.reason, env_names=list(self.env_names))


@dataclass(frozen=True)
class NotarizationStatus:
    platform: str
    tool: str
    available: bool
    profile: str = ''
    reason: str = ''
    env_names: tuple = ()

    def as_dict(self):
        return dict(platform=self.platform, tool=self.tool, available=self.available,
                    profile=self.profile, reason=self.reason, env_names=list(self.env_names))


def _run(argv, runner=None):
    """Run a probe command; a missing tool is a fact, not an exception."""
    call = runner or (lambda command: subprocess.run(command, capture_output=True, text=True, timeout=60))
    try:
        done = call(list(argv))
    except (OSError, subprocess.SubprocessError):
        return None
    return done if getattr(done, 'returncode', 1) == 0 else None


def _which(tool, finder=None):
    return (finder or shutil.which)(tool)


def signing_status(environ=None, *, platform=None, runner=None, finder=None):
    """Report signing capability for this platform.

    This function only looks.  It never creates a certificate, never stores a
    password, and never asks an interactive tool to make one.
    """
    platform = sys.platform if platform is None else platform
    if platform == 'darwin':
        if not _which('codesign', finder):
            return SigningStatus('darwin', 'codesign', False, reason=tr(
                'codesign не найден: нужен Xcode Command Line Tools',
                'codesign is missing: install the Xcode Command Line Tools'))
        environ = os.environ if environ is None else environ
        keychain = environ.get('MACOS_BUILD_KEYCHAIN')
        done = _run(['security', 'find-identity', '-v', '-p', 'codesigning',
                     *([keychain] if keychain else [])], runner)
        if done is None:
            return SigningStatus('darwin', 'codesign', False, reason=tr(
                'не удалось прочитать кодовые идентичности',
                'could not read the code signing identities'))
        # `security find-identity` prints one line per identity with the name in
        # double quotes:  1) ABC… "Developer ID Application: Name (TEAMID)"
        identities = re.findall(r'^\s*\d+\)\s+[0-9A-Fa-f]+\s+"([^"\n]+)"\s*$', done.stdout, re.M)
        distribution = [name for name in identities if name.startswith('Developer ID Application: ')]
        requested = environ.get('MACOS_SIGNING_IDENTITY', '').strip()
        if requested:
            distribution = [name for name in distribution if name == requested]
        if (requested and not distribution) or len(distribution) > 1:
            return SigningStatus('darwin', 'codesign', False, reason=tr(
                'нужен один действующий сертификат Developer ID Application с указанным именем',
                'expected one valid Developer ID Application matching MACOS_SIGNING_IDENTITY'))
        if distribution:
            return SigningStatus('darwin', 'codesign', True, identity=distribution[0],
                                 reason=tr('подпись Developer ID доступна', 'a Developer ID identity is available'))
        if identities:
            return SigningStatus('darwin', 'codesign', True, identity=identities[0], reason=tr(
                'подпись доступна, но идентичности для распространения нет',
                'signing is available, but no distribution identity is present'))
        return SigningStatus('darwin', 'codesign', False, reason=tr(
            'в связке ключей нет ни одной кодовой идентичности',
            'the keychain holds no code signing identity'))
    if platform == 'win32':
        if not _which('signtool', finder):
            return SigningStatus('win32', 'signtool', False, reason=tr(
                'signtool не найден: нужен Windows SDK',
                'signtool is missing: install the Windows SDK'))
        return SigningStatus('win32', 'signtool', True, reason=tr(
            'инструмент есть; сертификат должен быть предоставлен сборке',
            'the tool exists; a certificate must be supplied to the build'))
    return SigningStatus(platform, '', False, reason=tr(
        'подпись на этой платформе не настроена', 'signing is not configured for this platform'))


def notarization_status(environ=None, *, platform=None, runner=None, finder=None):
    """Report whether notarization could run: the tool plus credentials, never new ones."""
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    if platform != 'darwin':
        return NotarizationStatus(platform, '', False, reason=tr(
            'нотаризация описана только для macOS', 'notarization is described for macOS only'))
    if not _which('xcrun', finder):
        return NotarizationStatus(platform, 'xcrun notarytool', False, reason=tr(
            'xcrun не найден', 'xcrun is missing'))
    required = ('NOTARYTOOL_PROFILE',)
    profile = environ.get('NOTARYTOOL_PROFILE', '').strip()
    if not profile:
        return NotarizationStatus(platform, 'xcrun notarytool', False, reason=tr(
            'для нотаризации нужен готовый профиль NOTARYTOOL_PROFILE',
            'notarization requires a saved NOTARYTOOL_PROFILE'), env_names=required)
    return NotarizationStatus(platform, 'xcrun notarytool', True, profile=profile,
                              reason=tr('нотаризация доступна', 'notarization is available'),
                              env_names=required)


def signature_of(path, *, platform=None, runner=None, finder=None):
    """Inspect the signature that is actually on a file.

    Only a tool that ran and succeeded produces ``signed=True``.  Two cases
    matter and both count as unsigned: no tool to check with, and an ad-hoc
    signature.  PyInstaller signs an unsigned build ad-hoc by default, and
    ``codesign --verify`` passes on it, so treating that as "signed" is exactly
    how an unsigned artifact ends up described as a signed one.
    """
    path = Path(path)
    platform = sys.platform if platform is None else platform
    if not path.exists():
        return SignatureInfo(False, reason=tr('файла нет', 'the file is missing'))
    if platform == 'darwin':
        if not _which('codesign', finder):
            return SignatureInfo(False, kind='unknown', reason=tr(
                'codesign недоступен: подпись не проверена',
                'codesign is unavailable: the signature was not verified'))
        display = _run(['codesign', '--display', '--verbose=4', str(path)], runner)
        text = _output(display)
        if display is None:
            return SignatureInfo(False, kind='unsigned', reason=tr(
                'подпись не найдена', 'no signature was found'))
        if re.search(r'^Signature=adhoc\b|^CodeDirectory .*\badhoc\b', text, re.M | re.I):
            return SignatureInfo(False, kind='adhoc', reason=tr(
                'подпись ad-hoc: издатель не подтверждён, это не подпись для распространения',
                'ad-hoc signature: the publisher is not identified, which is not a distribution signature'))
        authority = _authority(text, 'Authority')
        if not authority:
            return SignatureInfo(False, kind='unsigned', reason=tr(
                'подпись есть, но издатель в ней не назван', 'a signature is present but names no authority'))
        if not authority.startswith('Developer ID Application: '):
            return SignatureInfo(False, authority=authority, kind='unverified', reason=tr(
                'подпись не принадлежит Developer ID Application', 'not a Developer ID Application signature'))
        # A certificate with a lookalike common name is insufficient. Verify
        # the Apple trust anchor and the Developer ID Application extension.
        requirement = '=anchor apple generic and certificate leaf[field.1.2.840.113635.100.6.1.13] exists'
        if _run(['codesign', '--verify', '--strict', '--verbose=2', '-R', requirement,
                 *(['--deep'] if path.suffix.lower() == '.app' else []), str(path)], runner) is None:
            return SignatureInfo(False, authority=authority, kind='unverified', reason=tr(
                'подпись есть, но не проходит проверку', 'a signature is present but does not verify'))
        return SignatureInfo(True, authority=authority, kind='codesign',
                             reason=tr('подпись проверена', 'the signature verified'))
    if platform == 'win32':
        if not _which('signtool', finder):
            return SignatureInfo(False, kind='unknown', reason=tr(
                'signtool недоступен: подпись не проверена',
                'signtool is unavailable: the signature was not verified'))
        done = _run(['signtool', 'verify', '/pa', str(path)], runner)
        if done is None:
            return SignatureInfo(False, kind='unsigned', reason=tr(
                'подпись не найдена', 'no signature was found'))
        return SignatureInfo(True, kind='authenticode', reason=tr('подпись проверена', 'the signature verified'))
    return SignatureInfo(False, kind='unknown', reason=tr(
        'проверка подписи на этой платформе не реализована',
        'signature inspection is not implemented for this platform'))


def _output(done):
    """Combined stdout and stderr: codesign writes its report to stderr."""
    if done is None:
        return ''
    return f'{getattr(done, "stdout", "") or ""}\n{getattr(done, "stderr", "") or ""}'


def _authority(text, marker):
    for line in str(text).splitlines():
        if line.startswith(marker + '='):
            return line.partition('=')[2].strip()
    return ''


def publish_label(status, notarized=False):
    """The one wording a release note may use for this signature state.

    ``'signed'`` requires a signature that was verified here.  Everything else
    is spelled out, so an unsigned artifact can never be described as signed.
    """
    if status.available and not notarized:
        return tr('подпись доступна, но не выполнена', 'signing is available but was not performed')
    if status.available and notarized:
        return tr('подписано и нотарифицировано', 'signed and notarized')
    return tr('не подписано', 'unsigned')


# --------------------------------------------------------------------------
# platform layer: the process that owns the instance
# --------------------------------------------------------------------------
#
# Everything below is a host around the same interface the browser already uses.
# It owns no product state and repeats no decision: it reads what the interface
# publishes, asks the interface to act, and reports the two things only the
# operating system can see - that the machine slept, and that the network the
# measurements were taken on is no longer the network they describe.
#
# Five promises, each of which is checkable from outside:
#
# 1. closing the browser page leaves the background work running;
# 2. quitting from the menu bar stops the listeners and leaves no process;
# 3. a second launch reaches the first one instead of starting a rival;
# 4. the login item exists only because the user asked for it;
# 5. after a resume the scheduler is told about the sleep
#    (``scheduler.mark_wake``) and the job budget is given the slept time back
#    (``jobs.mark_awake``), so the missed slots are coalesced instead of
#    replayed one measurement at a time.

def preferences_path(layout):
    return layout.data / PREFERENCES_NAME


def _load_json(path, fallback):
    """Read JSON that a previous build wrote, tolerating damage."""
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        return fallback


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
    _write_json(preferences_path(layout), payload)
    return payload


_preferences_lock = threading.RLock()


def update_preferences(layout, **changes):
    """One read-modify-write of the desktop decisions."""
    with _preferences_lock:
        payload = read_preferences(layout)
        payload.update(changes)
        return save_preferences(layout, payload)


def journal_path(layout):
    return layout.data / JOURNAL_NAME


def journal(layout, event, **fields):
    """One durable line about something the user cannot see happen.

    A journal write must never take the background work down with it, so every
    failure here is swallowed: the record is a convenience, not a dependency.
    """
    record = dict(schema=1, at=time.time(), event=event, **fields)
    path = journal_path(layout)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + '\n')
        _trim_journal(path)
    except OSError:
        pass
    return record


def _trim_journal(path):
    """Keep the file bounded without reading the whole history into memory."""
    try:
        if path.stat().st_size < 512 * 1024:
            return
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()[-JOURNAL_MAX_RECORDS:]
        temporary = path.with_name(path.name + '.tmp')
        temporary.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        os.replace(temporary, path)
    except OSError:
        pass


def read_journal(layout, limit=20):
    path = journal_path(layout)
    try:
        lines = path.read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return []
    found = []
    for line in lines[-int(limit):]:
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


# -- the running instance ---------------------------------------------------

@dataclass(frozen=True)
class Instance:
    """Everything a second launch needs to reach the application that is up.

    The control token is in here, in a record only the owner of the data folder
    can read, and it has to be: the second launch is a separate process, and the
    control socket is the only way it can ask the first one to show the page.
    """

    pid: int
    control: str
    token: str
    url: str = ''
    started_at: float = 0.0
    tray_pid: int = 0
    version: str = ''
    platform: str = ''

    def as_dict(self):
        return dict(pid=self.pid, control=self.control, token=self.token, url=self.url,
                    started_at=self.started_at, tray_pid=self.tray_pid,
                    version=self.version, platform=self.platform)

    @classmethod
    def from_payload(cls, payload):
        if not isinstance(payload, dict) or not payload.get('control'):
            return None
        try:
            return cls(pid=int(payload.get('pid') or 0), control=str(payload['control']),
                       token=str(payload.get('token') or ''), url=str(payload.get('url') or ''),
                       started_at=float(payload.get('started_at') or 0.0),
                       tray_pid=int(payload.get('tray_pid') or 0),
                       version=str(payload.get('version') or ''),
                       platform=str(payload.get('platform') or ''))
        except (TypeError, ValueError):
            return None


def instance_lock_path(layout):
    return layout.data / INSTANCE_LOCK_NAME


def read_instance(layout):
    """The instance record of a running application, or None."""
    return Instance.from_payload(_load_json(instance_lock_path(layout), None))


class InstanceLock:
    """Exclusive claim on one data folder, released by the kernel on exit.

    The lock is what makes a second launch a second *launch* instead of a second
    application: it is held for the whole life of the process, so a crash cannot
    leave a claim behind and a clean exit cannot lose it.
    """

    def __init__(self, layout):
        self.path = instance_lock_path(layout)
        self.handle = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            # Not "a+b": an append handle would put every published record at
            # the end of the file and the record a second launch reads would be
            # two JSON objects glued together.
            # O_CREAT without O_TRUNC also avoids two simultaneous first
            # launches truncating each other's published record.
            handle = os.fdopen(os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0), 0o600), 'r+b')
        except OSError:
            return False
        try:
            if os.name == 'nt':
                import msvcrt
                # Windows byte locks forbid other processes from *reading*
                # those bytes. Lock beyond the JSON record so second launches
                # can still read the control address while the owner is alive.
                handle.seek(0x7FFFFFFF)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self.handle = handle
        return True

    def publish(self, instance):
        """Write the record a second launch reads, inside the lock we hold."""
        if self.handle is None:
            return None
        payload = json.dumps(instance.as_dict(), ensure_ascii=False).encode('utf-8')
        try:
            self.handle.seek(0)
            self.handle.write(payload)
            self.handle.truncate()
            self.handle.flush()
            os.fsync(self.handle.fileno())
        except OSError:
            return None
        return instance

    def release(self):
        """Empty the record first: a stale address is worse than no address."""
        handle, self.handle = self.handle, None
        if handle is None:
            return
        try:
            handle.seek(0)
            handle.truncate()
            handle.flush()
        except OSError:
            pass
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0x7FFFFFFF)
                with contextlib.suppress(OSError):
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_UN)
        finally:
            with contextlib.suppress(OSError):
                handle.close()


class ControlServer:
    """The one local socket the tray helper and a second launch both speak to.

    One line of JSON in, exactly one line of JSON out, for every line received -
    an event line is answered like a command so a client can keep a single
    request/reply pairing.  A handler that raises answers with an error instead
    of taking the channel (and with it the background work) down.

    The owner-only socket lives inside the data folder or a private temporary
    directory for long paths and portable Linux profiles. On
    Windows, where a named pipe needs privileges this product does not ask for,
    it is a loopback listener guarded by a token instead.
    """

    def __init__(self, layout, handler, *, platform=None, token=None):
        self.layout = layout
        self.handler = handler
        self.platform = sys.platform if platform is None else platform
        self.token = token or secrets.token_hex(16)
        self.address = ''
        self.socket_path = layout.data / CONTROL_SOCKET_NAME
        self._socket_dir = None
        self._socket = None
        self._thread = None
        self._stop = threading.Event()

    def start(self) -> str:
        """Bind and start serving.  Returns the address to publish, or ''."""
        try:
            if self.platform == 'win32':
                self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                self._socket.bind(('127.0.0.1', 0))
                self.address = f'tcp://127.0.0.1:{self._socket.getsockname()[1]}'
            else:
                # macOS permits only 104 bytes for a UNIX socket address.
                # A normal Unicode home/data path can exceed that limit.
                # A portable Linux profile may be on FAT, which cannot
                # host a UNIX socket. Keep the ephemeral endpoint on this
                # machine, in the same private directory used for long paths.
                if (self.platform == 'linux' and self.layout.portable
                        or len(os.fsencode(self.socket_path)) > 100):
                    self._socket_dir = Path(tempfile.mkdtemp(
                        prefix='pw-control-', dir='/tmp' if Path('/tmp').is_dir() else None))
                    self.socket_path = self._socket_dir / 'control.sock'
                self.socket_path.parent.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(OSError):
                    self.socket_path.unlink()
                self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self._socket.bind(str(self.socket_path))
                _restrict(self.socket_path)
                self.address = f'unix://{self.socket_path}'
        except OSError:
            self.stop()
            return ''
        self._socket.listen(8)
        self._socket.settimeout(1.0)
        self._thread = threading.Thread(target=self._serve, name='desktop-control', daemon=True)
        self._thread.start()
        return self.address

    def _serve(self):
        listener = self._socket
        while not self._stop.is_set():
            try:
                connection, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            threading.Thread(target=self._session, args=(connection,), daemon=True).start()

    def _session(self, connection):
        buffer = b''
        with connection, contextlib.suppress(OSError):
            connection.settimeout(CONTROL_TIMEOUT_S)
            while not self._stop.is_set():
                chunk = connection.recv(4096)
                if not chunk:
                    return
                buffer += chunk
                if len(buffer) > CONTROL_MAX_LINE:
                    return
                while b'\n' in buffer:
                    line, buffer = buffer.split(b'\n', 1)
                    reply = self.answer(line)
                    connection.sendall(json.dumps(reply, ensure_ascii=False, default=str).encode('utf-8') + b'\n')

    def answer(self, line: bytes) -> dict:
        """One request line to one answer, whatever the line was."""
        try:
            request = json.loads(line.decode('utf-8'))
        except (ValueError, UnicodeError):
            return dict(ok=False, error='the request is not valid JSON')
        if not isinstance(request, dict):
            return dict(ok=False, error='the request is not a JSON object')
        if secrets.compare_digest(str(request.get('token') or ''), self.token) is False:
            return dict(ok=False, error='the control token does not match')
        try:
            reply = self.handler(request)
        except Exception as exc:  # a broken control action must not stop the background work
            return dict(ok=False, error=f'{type(exc).__name__}: {exc}')
        return reply if isinstance(reply, dict) else dict(ok=True)

    def stop(self):
        self._stop.set()
        connection, self._socket = self._socket, None
        if connection is not None:
            with contextlib.suppress(OSError):
                connection.close()
        with contextlib.suppress(OSError, ValueError):
            if self._thread is not None:
                self._thread.join(timeout=2.0)
        if self.platform != 'win32':
            with contextlib.suppress(OSError):
                self.socket_path.unlink()
            if self._socket_dir is not None:
                with contextlib.suppress(OSError):
                    self._socket_dir.rmdir()


def _restrict(path):
    """Owner-only permissions for a socket that grants control of the process."""
    with contextlib.suppress(OSError, AttributeError):
        os.chmod(path, 0o600)


def _parse_control_address(address):
    """``unix:///path`` or ``tcp://127.0.0.1:port`` into connect() arguments."""
    text = str(address or '')
    if text.startswith('unix://'):
        return 'unix', text[len('unix://'):], 0
    if text.startswith('tcp://'):
        host, _, port = text[len('tcp://'):].rpartition(':')
        return 'tcp', (host or '127.0.0.1', int(port or 0)), 0
    raise ValueError(f'unknown control address: {address!r}')


def control_request(address, token, request, *, timeout=CONTROL_TIMEOUT_S):
    """Send one command to a running instance and return its answer.

    Used by the second launch and by anything else that has to reach the
    process that is already up.  A failure is a value, not an exception: the
    caller has to be able to say "the instance that answered is not there
    anymore" without a traceback.
    """
    try:
        kind, target, _ = _parse_control_address(address)
    except (TypeError, ValueError):
        return dict(ok=False, error='the running instance published no usable address')
    connection = None
    try:
        if kind == 'unix':
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.settimeout(timeout)
            connection.connect(target)
        else:
            connection = socket.create_connection(target, timeout=timeout)
        connection.settimeout(timeout)
        connection.sendall(json.dumps({**request, 'token': token}).encode('utf-8') + b'\n')
        buffer = b''
        while b'\n' not in buffer and len(buffer) <= CONTROL_MAX_LINE:
            chunk = connection.recv(4096)
            if not chunk:
                break
            buffer += chunk
        line, _, _ = buffer.partition(b'\n')
        if not line:
            return dict(ok=False, error='the running instance closed the connection')
        answer = json.loads(line.decode('utf-8'))
        return answer if isinstance(answer, dict) else dict(ok=False, error='the answer is not an object')
    except (OSError, ValueError, UnicodeError) as exc:
        return dict(ok=False, error=f'{type(exc).__name__}: {exc}')
    finally:
        if connection is not None:
            with contextlib.suppress(OSError):
                connection.close()


# -- login item -------------------------------------------------------------

@dataclass(frozen=True)
class AutostartStatus:
    """Whether the application starts when the user logs in, and why not."""

    platform: str
    supported: bool
    enabled: bool
    path: Path | None = None
    command: tuple = ()
    reason: str = ''
    changed_at: float | None = None

    def as_dict(self):
        return dict(platform=self.platform, supported=self.supported, enabled=self.enabled,
                    path=str(self.path) if self.path else None, command=list(self.command),
                    reason=self.reason, changed_at=self.changed_at)


def _home(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ.get('HOME') or Path.home())


def autostart_path(*, platform=None, environ=None):
    """Where this platform keeps a per-user login item for this application."""
    platform = sys.platform if platform is None else platform
    home = _home(environ)
    if platform == 'darwin':
        return home / 'Library' / 'LaunchAgents' / f'{AUTOSTART_ID}.plist'
    if platform == 'win32':
        return None
    config = Path((os.environ if environ is None else environ).get('XDG_CONFIG_HOME')
                  or home / '.config') / 'autostart'
    return config / AUTOSTART_DESKTOP_NAME


def _windows_programs(executable):
    """Prefer the windowed sibling in this installation, never a PATH lookup."""
    program = Path(executable or sys.executable).absolute()
    names = (('proxy-workbench-gui.exe', 'proxy-workbench-cli.exe') if frozen()
             else ('pythonw.exe', 'python.exe'))
    if program.name.lower() not in names:
        return (program,)
    return tuple(program if name == program.name.lower() else program.with_name(name)
                 for name in names if name == program.name.lower() or program.with_name(name).is_file())


def autostart_command(*, platform=None, executable=None, layout=None):
    """The command a login item runs: no browser, the menu bar is the interface."""
    platform = sys.platform if platform is None else platform
    if platform in ('linux', 'win32') and layout is not None:
        # Keep a venv's interpreter path (resolving symlinks loses the venv).
        program = str(_windows_programs(executable)[0] if platform == 'win32'
                      else Path(executable or sys.executable).absolute())
        args = () if frozen() else (str(Path(__file__).resolve()),)
        return (program, *args, '--background', '--data', str(layout.data.resolve()))
    program = str(Path(executable or sys.executable).resolve())
    if frozen():
        return (program, '--background')
    return (program, '-m', 'proxy_workbench.desktop', '--background')


def _windows_run_value(key=None):
    """Keep the type. A REG_EXPAND_SZ with identical text is not our entry."""
    import winreg
    try:
        if key is not None:
            return winreg.QueryValueEx(key, AUTOSTART_VALUE)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            return winreg.QueryValueEx(key, AUTOSTART_VALUE)
    except FileNotFoundError:
        return None


def _windows_login_status(command, executable, value):
    import winreg
    if value is not None:
        # Previous versions wrote the console path, and older installers
        # omitted --data. Only accept exact commands from the same directory.
        for program in _windows_programs(executable):
            previous = autostart_command(platform='win32', executable=program)
            for candidate in ((str(program), *command[1:]), previous):
                if value == (subprocess.list2cmdline(candidate), winreg.REG_SZ):
                    return AutostartStatus('win32', True, True, None, candidate,
                                           tr('запуск при входе: ключ Run в профиле пользователя',
                                              'start at login: the Run key of the current user'))
        return AutostartStatus('win32', False, False, reason=tr(
            'Автозапуск занят другой установкой.', 'Another installation owns the login item.'))
    return AutostartStatus('win32', True, False, None, command,
                           tr('запуск при входе выключен', 'start at login is off'))


def autostart_status(layout=None, *, platform=None, environ=None, executable=None):
    """Read the login item.  Never writes, never guesses an intention.

    The preference is the user's decision; the file is the fact.  When they
    disagree the file wins and the reason says so, because a login item that
    exists is the thing a user can actually see.
    """
    platform = sys.platform if platform is None else platform
    if layout is not None and layout.portable and platform in ('linux', 'win32'):
        return AutostartStatus(platform, False, False, reason=tr(
            'Для переносимой копии автозапуск отключён.', 'Start at login is disabled for portable copies.'))
    command = autostart_command(platform=platform, executable=executable, layout=layout)
    if platform == 'win32':
        try:
            return _windows_login_status(command, executable, _windows_run_value())
        except (ImportError, OSError):
            return AutostartStatus(platform, False, False, reason=tr(
                'Не удалось прочитать автозапуск.', 'Could not read the login item.'))
    path = autostart_path(platform=platform, environ=environ)
    if platform != 'darwin' and platform.startswith('linux'):
        if layout is not None and path.is_file():
            try:
                lines = path.read_text(encoding='utf-8').splitlines()
            except (OSError, UnicodeError):
                return AutostartStatus(platform, False, False, path, reason=tr(
                    'Не удалось прочитать автозапуск.', 'Could not read the login item.'))
            previous = autostart_command(platform=platform, executable=executable)
            legacy = ' '.join(f'"{part}"' if ' ' in part else part for part in previous)
            if not any(f'Exec={line}' in lines for line in (_linux_exec(command), legacy)):
                return AutostartStatus(platform, False, False, path, reason=tr(
                    'Автозапуск занят другой установкой.', 'Another installation owns the login item.'))
            if 'Hidden=true' in lines or 'X-GNOME-Autostart-enabled=false' in lines:
                return AutostartStatus(platform, True, False, path, command,
                                       tr('Автозапуск выключен в системе.', 'Login item disabled by the system.'))
        return AutostartStatus(platform, True, path.is_file() if path else False, path, command,
                               tr('запуск при входе включён', 'start at login is on')
                               if path and path.is_file() else tr('запуск при входе выключен',
                                                                  'start at login is off'))
    if platform != 'darwin':
        return AutostartStatus(platform, False, False, path, command, tr(
            'запуск при входе на этой платформе не настроен',
            'start at login is not configured for this platform'))
    if path is None or not path.is_file():
        return AutostartStatus('darwin', True, False, path, command, tr(
            'запуск при входе выключен', 'start at login is off'))
    return AutostartStatus('darwin', True, True, path, command, tr(
        'запуск при входе включён', 'start at login is on'))


def _launch_agent_plist(command, *, environment=None, working_directory=None,
                        stdout=None, stderr=None):
    payload = {
        'Label': AUTOSTART_ID,
        'ProgramArguments': list(command),
        'RunAtLoad': True,
        # A login item is not a service: if the user quits the application, it
        # stays quit until the next login.
        'KeepAlive': False,
        'ProcessType': 'Background',
    }
    if environment:
        payload['EnvironmentVariables'] = {str(k): str(v) for k, v in environment.items()}
    if working_directory:
        payload['WorkingDirectory'] = str(working_directory)
    if stdout:
        payload['StandardOutPath'] = str(stdout)
    if stderr:
        payload['StandardErrorPath'] = str(stderr)
    return plistlib.dumps(payload, sort_keys=True).decode('utf-8')


def _login_environment(layout, platform):
    """What a login item needs to find this installation from a cold start."""
    environ = {}
    if platform == 'darwin' and not frozen():
        environ['PYTHONPATH'] = str(Path(PACKAGE).parent)
        environ['PYTHONUTF8'] = '1'
        environ['PYTHONUNBUFFERED'] = '1'
    return environ


def _linux_exec(command):
    """Quote desktop-entry arguments, including field codes, without a shell."""
    def quote(arg):
        if any(c in arg for c in '\r\n\0'):
            raise DesktopError(tr('Недопустимый путь.', 'Invalid login item path.'))
        arg = re.sub(r'(["\x60$\\])', r'\\\1', arg)
        return '"' + arg.replace('\\', '\\\\').replace('%', '%%') + '"'
    return ' '.join(map(quote, command))


def _write_windows_run(key, value):
    import winreg
    if value is None:
        winreg.DeleteValue(key, AUTOSTART_VALUE)
    else:
        winreg.SetValueEx(key, AUTOSTART_VALUE, 0, value[1], value[0])


@contextlib.contextmanager
def _windows_run_change(previous, target):
    """Roll back a failed save only while our value still owns the slot."""
    import winreg
    changed = tr('Автозапуск изменился.', 'The login item changed.')
    if target == previous:
        # A change of gateway choice alone requires no registry write.
        if _windows_run_value() != previous:
            raise DesktopError(changed)
        yield
        return

    open_key = winreg.CreateKeyEx if previous is None else winreg.OpenKey
    with open_key(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0,
                  winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        if _windows_run_value(key) != previous:
            raise DesktopError(changed)
        try:
            _write_windows_run(key, target)
            if _windows_run_value(key) != target:
                raise DesktopError(changed)
            yield
        except BaseException:
            try:
                if _windows_run_value(key) == target:
                    _write_windows_run(key, previous)
                    if _windows_run_value(key) != previous:
                        raise OSError
            except OSError as exc:
                raise DesktopError(tr('Не удалось восстановить автозапуск. Проверьте настройки.',
                                      'Could not restore the login item. Check settings.')) from exc
            raise


def _set_windows_login(layout, enabled, executable, now, tray_enabled, gateway=False):
    """Commit the Run entry and the choices made in one Apply together."""
    if layout.portable:
        raise DesktopError(tr('Для переносимой копии автозапуск отключён.',
                              'Start at login is disabled for portable copies.'))
    try:
        import winreg
    except ImportError as exc:
        raise DesktopError(tr('На этой платформе нельзя записать автозапуск.',
                              'This platform cannot write a start-at-login entry.')) from exc
    command = autostart_command(platform='win32', executable=executable, layout=layout)
    line = subprocess.list2cmdline(command)
    if enabled and len(line.encode('utf-16-le')) > 260 * 2:
        raise DesktopError(tr('Слишком длинный путь для автозапуска.', 'Login item path is too long.'))
    target = (line, winreg.REG_SZ) if enabled else None
    stamp = time.time() if now is None else now
    with _preferences_lock:
        previous = _windows_run_value()
        current = _windows_login_status(command, executable, previous)
        if not current.supported:
            raise DesktopError(current.reason)
        prefs = read_preferences(layout, strict=True)
        prefs['autostart'] = dict(enabled=enabled, changed_at=stamp, platform='win32',
                                  gateway=enabled and gateway is True, command=list(command) if enabled else [])
        if tray_enabled is not None:
            from .platform_tray import PREFERENCE_KEY
            tray = prefs.get(PREFERENCE_KEY)
            prefs[PREFERENCE_KEY] = dict(tray if isinstance(tray, dict) else {},
                                         enabled=tray_enabled is True, changed_at=stamp)

        with _windows_run_change(previous, target):
            save_preferences(layout, prefs)
    if tray_enabled is not None:
        journal(layout, 'platform_tray.preference', enabled=tray_enabled is True)
    if enabled:
        journal(layout, 'autostart.enabled', platform='win32', command=list(command))
    else:
        journal(layout, 'autostart.disabled', platform='win32')
    return autostart_status(layout, platform='win32', executable=executable)


def enable_autostart(layout, *, platform=None, environ=None, executable=None, now=None,
                     gateway=False, tray_enabled=None):
    """Write the login item.  Only ever called from an explicit user action."""
    platform = sys.platform if platform is None else platform
    if platform == 'win32':
        return _set_windows_login(layout, True, executable, now, tray_enabled, gateway)
    command = autostart_command(platform=platform, executable=executable, layout=layout)
    if platform == 'linux':
        current = autostart_status(layout, platform=platform, environ=environ, executable=executable)
        if not current.supported:
            raise DesktopError(current.reason)
    if platform.startswith('linux'):
        path = autostart_path(platform=platform, environ=environ)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = _linux_exec(command)
        _write_text(path, '\n'.join([
            '[Desktop Entry]', 'Type=Application', 'Name=Proxy Workbench',
            f'Exec={line}', 'Terminal=false', 'NoDisplay=true',
            'X-GNOME-Autostart-enabled=true', '',
        ]))
    elif platform == 'darwin':
        path = autostart_path(platform=platform, environ=environ)
        path.parent.mkdir(parents=True, exist_ok=True)
        _write_text(path, _launch_agent_plist(
            command,
            environment=_login_environment(layout, platform),
            working_directory=(Path(PACKAGE).parent if not frozen() else macos_bundle()),
            stdout=layout.logs / 'autostart.log', stderr=layout.logs / 'autostart.log'))
    else:
        raise DesktopError(tr('Запуск при входе на этой платформе не поддерживается.',
                              'Start at login is not supported on this platform.'))
    stamp = time.time() if now is None else now
    update_preferences(layout, autostart=dict(enabled=True, changed_at=stamp,
                                              gateway=gateway is True and platform == 'linux',
                                              platform=platform, command=list(command)))
    journal(layout, 'autostart.enabled', platform=platform, command=list(command))
    return autostart_status(layout, platform=platform, environ=environ, executable=executable)


def disable_autostart(layout, *, platform=None, environ=None, now=None, executable=None,
                      tray_enabled=None):
    """Remove the login item.  The user may always take this back."""
    platform = sys.platform if platform is None else platform
    if platform == 'win32':
        return _set_windows_login(layout, False, executable, now, tray_enabled)
    if platform == 'linux':
        current = autostart_status(layout, platform=platform, environ=environ)
        if not current.supported:
            raise DesktopError(current.reason)
    path = autostart_path(platform=platform, environ=environ)
    if path is not None:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
    stamp = time.time() if now is None else now
    update_preferences(layout, autostart=dict(enabled=False, changed_at=stamp,
                                              platform=platform, command=[]))
    journal(layout, 'autostart.disabled', platform=platform)
    return autostart_status(layout, platform=platform, environ=environ)


def set_autostart(layout, enabled, **kwargs):
    """One entry point so a menu click and a future API cannot disagree."""
    if enabled:
        return enable_autostart(layout, **kwargs)
    return disable_autostart(layout, **kwargs)


def _write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False)
    try:
        with handle:
            handle.write(text)
        os.replace(handle.name, path)
    except BaseException:
        _unlink(handle.name)
        raise


# -- sleep, wake and the network -------------------------------------------

def network_fingerprint():
    """A cheap identity of the current network path, with no dependencies.

    It is the addresses this machine holds, which change when the user moves
    between a home network, a phone hotspot and a VPN.  It is deliberately not
    a route table: parsing one is a portability bug waiting to happen, and the
    native observer reports the real path where one exists.
    """
    from .local_network import route_addresses
    return route_addresses()


class PlatformObserver:
    """Sleep, wake and network change, from the OS where it can tell us.

    On macOS the menu bar helper forwards the real ``NSWorkspace`` notifications
    and the real network path, because only the system knows when the lid
    closed. Linux can receive logind and NetworkManager events over the system
    bus independently of the tray. Windows registers power and IP Helper
    callbacks without a window. Underneath the native observers, a poll
    compares the wall clock with the monotonic clock: a machine that slept
    comes back with a wall clock that jumped forward and a monotonic clock that
    did not, and that difference is the slept time.  Windows counts sleep inside
    its monotonic clock, so the poll alone can miss sleep there.
    """

    def __init__(self, on_sleep, on_wake, on_network, *, gap_s=WAKE_GAP_S, poll_s=PLATFORM_POLL_S,
                 platform=None, initial_network=None):
        self.on_sleep = on_sleep
        self.on_wake = on_wake
        self.on_network = on_network
        self.gap_s = float(gap_s)
        self.poll_s = float(poll_s)
        self.platform = sys.platform if platform is None else platform
        self._stop = threading.Event()
        self._thread = None
        self._clock_lock = threading.Lock()
        self._native_lock = threading.Lock()
        self._linux_events = None
        self._windows_events = None
        self._native_sleeping = False
        self._origin_wall = time.time()
        self._origin_mono = time.monotonic()
        self._network = network_fingerprint() if initial_network is None else tuple(initial_network)
        self.clock_gaps_supported = self.platform != 'win32'

    def start(self):
        if self._thread is None and not self._stop.is_set():
            if self.platform == 'linux':
                from .desktop_linux_events import LinuxEvents
                self._linux_events = LinuxEvents(self._platform_event)
                self._linux_events.start()
            elif self.platform == 'win32':
                from .desktop_windows_events import WindowsEvents
                self._windows_events = WindowsEvents(self._platform_event)
                self._windows_events.start()
            self._thread = threading.Thread(target=self._loop, name='desktop-platform', daemon=True)
            self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._linux_events is not None:
            self._linux_events.stop()
        if self._windows_events is not None:
            self._windows_events.stop()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=self.poll_s + 1.0)

    def _loop(self):
        while not self._stop.wait(self.poll_s):
            try:
                self._poll()
            except Exception:  # a background observer may never take the work down
                pass

    def _clock_gap(self, *, native=False):
        with self._clock_lock:
            wall, mono = time.time(), time.monotonic()
            drift = (wall - self._origin_wall) - (mono - self._origin_mono)
            if not native and abs(drift) < self.gap_s:
                return None
            self._origin_wall, self._origin_mono = wall, mono
            # A backwards jump is a changed clock, not a sleep: nothing slept.
            return max(0.0, drift)

    def _poll(self):
        # Leave a pending native sleep to its matching wake. The latter
        # consumes the elapsed clock gap even when the timer runs first.
        with self._native_lock:
            gap = None if self._native_sleeping else self._clock_gap()
            if gap is not None:
                self.on_wake(slept_s=gap, source='clock')
            self._check_network()

    @staticmethod
    def _sample_routes():
        try:
            return network_fingerprint()
        except (OSError, ValueError):
            # A failed sample must not swallow a native path interruption.
            return ()

    def _check_network(self, *, path_changed=False):
        current = self._sample_routes()
        if current != self._network:
            previous, self._network = self._network, current
            self.on_network(previous=previous, current=current, source='address')
        elif path_changed:
            self.on_network(source='path')

    def _platform_event(self, name, body):
        with self._native_lock:
            if self._stop.is_set():
                return
            if name == 'path':
                # IP Helper and CoreWLAN signal changes only, even when
                # the local address and interface have stayed the same.
                self._check_network(path_changed=True)
                return
            if name == 'network' and body.get('status') in ('satisfied', 'internet_access'):
                # The last five-second route sample can predate sign-in.
                # Publish both signals together, without a transient release.
                previous, self._network = self._network, self._sample_routes()
                self.on_network(previous=previous, current=self._network,
                                status=body['status'], source='system')
                return
            if name == 'wake':
                try:
                    # Refresh while a paired sleep still blocks admission.
                    self._check_network()
                finally:
                    self._native_sleeping = False
                    self.native_event(name, body)
                return
            if name == 'sleep':
                self._native_sleeping = True
            self.native_event(name, body)

    def native_event(self, name, body=None):
        """A report from the native observer or menu bar helper."""
        body = body or {}
        if name == 'wake':
            # Consume the clock gap here too. A later poll must not invalidate
            # a fresh confirmation for a wake already seen by the native helper.
            gap = self._clock_gap(native=True)
            self.on_wake(slept_s=float(body.get('slept_s', gap) or 0.0), source='system')
        elif name == 'sleep':
            self.on_sleep(source='system')
        elif name == 'network':
            self.on_network(status=str(body.get('status') or ''), source='system')
        return name


# -- the sleep the job layer and the scheduler have to hear about -----------

def _data_connection(layout, timeout=10.0):
    """A short-lived connection to the application's own database."""
    from . import db
    connection, _ = db.open_db(str(layout.data))
    with contextlib.suppress(sqlite3.Error, AttributeError, TypeError):
        connection.execute(f'PRAGMA busy_timeout={int(timeout * 1000)}')
    return connection


def mark_jobs_suspended(layout):
    """Record every live job as sleeping before the machine goes to sleep.

    A sleeping machine sends no heartbeat, and the heartbeat timeout is minutes
    long.  Without this marker the first recovery after a resume would read the
    silence as a crash and requeue work that is still running.
    """
    from . import jobs
    marked, errors = [], []
    connection = None
    try:
        connection = _data_connection(layout)
        store = jobs.JobStore(connection)
        for job in store.jobs():
            if not job.active:
                continue
            with contextlib.suppress(jobs.JobError):
                store.mark_suspended(job.id)
                marked.append(job.id)
    except (OSError, sqlite3.Error, jobs.JobError) as exc:
        errors.append(f'{type(exc).__name__}: {exc}')
    finally:
        if connection is not None:
            with contextlib.suppress(sqlite3.Error):
                connection.close()
    return dict(jobs=marked, errors=errors)


def close_job_sleeps(layout):
    """Give the slept time back to every job that was marked suspended."""
    from . import jobs
    closed, errors = [], []
    connection = None
    try:
        connection = _data_connection(layout)
        store = jobs.JobStore(connection)
        for job in store.jobs():
            if not job.active:
                continue
            record = store.checkpoint(job.id, 'suspend')
            state = (record or {}).get('state') or {}
            if not state.get('suspended_at') or state.get('woke_at'):
                continue
            try:
                saved = store.mark_awake(job.id)
            except jobs.JobError as exc:
                errors.append(f'{job.id}: {exc}')
            else:
                closed.append(dict(job=job.id, slept_s=float(saved['state'].get('slept_s') or 0.0)))
    except (OSError, sqlite3.Error, jobs.JobError) as exc:
        errors.append(f'{type(exc).__name__}: {exc}')
    finally:
        if connection is not None:
            with contextlib.suppress(sqlite3.Error):
                connection.close()
    return dict(jobs=closed, errors=errors)


def open_schedule_engine(layout):
    """A ``Scheduler`` over the application's own schedule tables.

    The connection is returned as well, because the caller has to close it: a
    schedule engine is a view over one connection, not a global.
    """
    from . import scheduler
    connection = _data_connection(layout)
    return connection, scheduler.Scheduler(scheduler.SqliteScheduleStore(connection))


def wake_tick(engine):
    """Consume the wake in one tick, now, while the machine is awake.

    ``mark_wake`` is only a flag; the tick is what acts on it.  Ticking straight
    after the mark is the whole point: a schedule that missed six intervals
    while the machine slept comes back with one coalesced run instead of six
    replays, and the overdue slots are decided once rather than rediscovered on
    every later tick.  Nothing is executed here - the job layer owns that - so
    the report is the evidence, not a claim that work was started.
    """
    at = engine.mark_wake()
    report = engine.tick()
    reasons = {}
    for decision in report.decisions:
        reasons[decision.reason] = reasons.get(decision.reason, 0) + 1
    return dict(at=at, woke=bool(report.woke), schedules=len(report.decisions),
                run_requests=len(report.run_requests), reasons=reasons,
                decisions=[decision.reason for decision in report.decisions])


# -- the menu bar helper ----------------------------------------------------

#: The macOS menu bar item, in full, as a string in this module.
#:
#: It lives here rather than in a separate source file because the platform
#: layer is this module, and because a login item, a frozen bundle and a source
#: checkout all have to be able to produce the same helper.  It is compiled once
#: per machine with the Xcode command line tools; when they are missing the
#: application says so and runs without a menu bar instead of pretending.
TRAY_HELPER_SOURCE = r'''
// Proxy Workbench menu bar helper.
//
// The helper owns nothing but the menu bar item.  Every label, every enabled
// flag and every piece of state comes from the application over the control
// socket, so this file holds no product knowledge and no second source of
// truth.  It exits when the socket closes, which is what keeps a menu bar icon
// from outliving the application as an orphan process.
import Cocoa
import CoreWLAN
import Network
import Darwin

private let maxLine = 1 << 18

func logLine(_ text: String) {
    FileHandle.standardError.write(("proxy-workbench-tray: " + text + "\n").data(using: .utf8)!)
}

func json(_ object: Any) -> Data {
    guard let data = try? JSONSerialization.data(withJSONObject: object) else { return Data("{}".utf8) }
    return data
}

func jsonObject(_ data: Data) -> NSDictionary? {
    guard let parsed = try? JSONSerialization.jsonObject(with: data, options: []),
          let object = parsed as? NSDictionary else { return nil }
    return object
}

// MARK: - Control channel

final class Channel {
    private let fd: Int32
    private let lock = NSCondition()
    private var writes: [Data] = []
    private var waiting: [(NSDictionary) -> Void] = []
    private var closed = false
    var onClose: ((String) -> Void)?

    init(path: String) throws {
        let handle = socket(AF_UNIX, SOCK_STREAM, 0)
        guard handle >= 0 else { throw NSError(domain: "tray", code: 1, userInfo: [NSLocalizedDescriptionKey: "socket() failed"]) }
        fd = handle
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let capacity = MemoryLayout.size(ofValue: address.sun_path)
        let bytes = Array(path.utf8)
        guard bytes.count < capacity - 1 else {
            Darwin.close(fd)
            throw NSError(domain: "tray", code: 3, userInfo: [NSLocalizedDescriptionKey: "the control socket path is too long for this platform"])
        }
        withUnsafeMutablePointer(to: &address.sun_path) { raw in
            raw.withMemoryRebound(to: CChar.self, capacity: capacity) { target in
                memcpy(target, bytes, bytes.count)
                target[bytes.count] = 0
            }
        }
        let result = withUnsafePointer(to: &address) { pointer -> Int32 in
            pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockaddrPointer in
                Darwin.connect(fd, sockaddrPointer, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard result == 0 else {
            Darwin.close(fd)
            throw NSError(domain: "tray", code: 2, userInfo: [NSLocalizedDescriptionKey: "connect() to the control socket failed"])
        }
        var timeout = timeval(tv_sec: 2, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
    }

    /// One background thread owns the descriptor: writes and reads are strictly
    /// paired in order, so a reply can never be handed to the wrong request.
    func start() {
        let thread = Thread { [weak self] in self?.loop() }
        thread.name = "tray.channel"
        thread.start()
    }

    /// Every line takes one slot in the reply queue, which is why the
    /// application answers every line exactly once. An event drops its reply.
    private func enqueue(_ payload: [String: Any], completion: ((NSDictionary) -> Void)?) {
        lock.lock()
        if closed {
            lock.unlock()
            return
        }
        writes.append(json(payload))
        waiting.append(completion ?? { _ in })
        lock.signal()
        lock.unlock()
    }

    func request(_ payload: [String: Any], completion: @escaping (NSDictionary) -> Void) {
        enqueue(payload, completion: completion)
    }

    func emit(_ payload: [String: Any]) {
        enqueue(payload, completion: nil)
    }

    private func loop() {
        var buffer = Data()
        while true {
            // While idle, wake on enqueue instead of blocking in read for
            // two seconds. A willSleep notification can have very little time.
            let pending = lock.withLock { () -> [Data] in
                while writes.isEmpty && waiting.isEmpty { lock.wait() }
                let batch = writes
                writes.removeAll()
                return batch
            }
            for line in pending {
                if !writeAll(line + Data([0x0a])) {
                    return finish("the control socket was closed")
                }
            }
            var chunk = [UInt8](repeating: 0, count: 8192)
            let count = chunk.withUnsafeMutableBytes { read(fd, $0.baseAddress, 8192) }
            if count == 0 {
                return finish(errno == 0 || errno == EAGAIN ? "the control socket was closed" : "read failed: \(errno)")
            }
            if count < 0 {
                if errno == EAGAIN || errno == EWOULDBLOCK { continue }
                return finish("read failed: \(errno)")
            }
            buffer.append(contentsOf: chunk[0..<count])
            if buffer.count > maxLine { return finish("the control channel sent too much data") }
            while let index = buffer.firstIndex(of: 0x0a) {
                let line = buffer.subdata(in: buffer.startIndex..<index)
                buffer.removeSubrange(buffer.startIndex...index)
                guard let object = jsonObject(line) else { continue }
                if (object["event"] as? String) != nil {
                    logLine("ignored an unsolicited line")
                    continue
                }
                let completion = lock.withLock { waiting.isEmpty ? nil : waiting.removeFirst() }
                if let completion = completion {
                    DispatchQueue.main.async { completion(object) }
                }
            }
        }
    }

    private func writeAll(_ data: Data) -> Bool {
        var sent = 0
        return data.withUnsafeBytes { raw -> Bool in
            guard let base = raw.baseAddress else { return true }
            while sent < data.count {
                let written = write(fd, base.advanced(by: sent), data.count - sent)
                if written <= 0 {
                    if errno == EAGAIN || errno == EWOULDBLOCK { usleep(2000); continue }
                    return false
                }
                sent += written
            }
            return true
        }
    }

    private func finish(_ reason: String) {
        lock.lock()
        if closed {
            lock.unlock()
            return
        }
        closed = true
        lock.unlock()
        Darwin.close(fd)
        DispatchQueue.main.async { [weak self] in self?.onClose?(reason) }
    }
}

extension NSCondition {
    func withLock<T>(_ body: () -> T) -> T {
        lock()
        defer { unlock() }
        return body()
    }
}

// MARK: - Menu bar item

@objc final class Tray: NSObject, NSApplicationDelegate, CWEventDelegate {
    private let channel: Channel
    private let statusItem: NSStatusItem
    private let monitor = NWPathMonitor()
    private let wifi = CWWiFiClient.shared()
    private let queue = DispatchQueue(label: "tray.path")
    private let token: String
    private var lastNetwork = ""
    private var pollTimer: Timer?
    private var stop = false
    private var rendered = ""
    private var answers = 0

    init(channel: Channel, token: String) {
        self.channel = channel
        self.token = token
        self.statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        if let image = NSImage(systemSymbolName: "network", accessibilityDescription: "Proxy Workbench") {
            image.isTemplate = true
            statusItem.button?.image = image
        }
        statusItem.button?.title = "PW"
        let menu = NSMenu()
        menu.autoenablesItems = false
        statusItem.menu = menu
        rebuild([])
        channel.onClose = { [weak self] reason in
            guard let self = self else { return }
            logLine("exiting: " + reason)
            self.stop = true
            NSApp.terminate(nil)
        }
        channel.start()
        channel.request(["action": "status", "token": token]) { [weak self] body in
            self?.apply(body)
            self?.schedule()
        }
        observePower()
        observeNetwork()
    }

    /// Reported once, from the second answer rather than from startup: AppKit
    /// lays the item out on the run loop, and a frame measured before that is
    /// all zeros - which would prove nothing.  Every value here is a plain JSON
    /// type, because a CGRect inside a dictionary is an Objective-C exception
    /// raised inside JSONSerialization, not a Swift error, and `try?` does not
    /// catch it: the helper would die one line after drawing its item.
    private func reportReady() {
        let box = statusItem.button?.window?.frame ?? .zero
        logLine("ready " + (String(data: json([
            "status_item": true,
            "button": statusItem.button != nil,
            "window": statusItem.button?.window != nil,
            "visible": statusItem.button?.window?.isVisible ?? false,
            "frame": [box.origin.x, box.origin.y, box.size.width, box.size.height],
            "menu_items": statusItem.menu?.numberOfItems ?? 0,
            "pid": ProcessInfo.processInfo.processIdentifier,
        ]), encoding: .utf8) ?? "{}"))
    }

    private func schedule() {
        pollTimer?.invalidate()
        let timer = Timer(timeInterval: 2.0, repeats: true) { [weak self] _ in
            guard let self = self, !self.stop else { return }
            self.channel.request(["action": "status", "token": self.token]) { body in self.apply(body) }
        }
        // Keep the control channel alive while a menu is tracking a click.
        RunLoop.main.add(timer, forMode: .common)
        pollTimer = timer
    }

    private func observePower() {
        let center = NSWorkspace.shared.notificationCenter
        center.addObserver(forName: NSWorkspace.willSleepNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self = self else { return }
            self.channel.emit(["event": "sleep", "token": self.token])
        }
        center.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self = self else { return }
            self.channel.emit(["event": "wake", "token": self.token])
        }
    }

    private func observeNetwork() {
        monitor.pathUpdateHandler = { [weak self] path in
            let state = path.status == .satisfied ? "satisfied"
                : (path.status == .requiresConnection ? "requires_connection" : "offline")
            // A switch between Wi-Fi and Ethernet can keep both the status
            // and the local address. Keep interface indices inside the helper.
            let interfaces = path.availableInterfaces.filter { path.usesInterfaceType($0.type) }.map { $0.index }.sorted()
            let value = "\(state):\(path.isExpensive):\(path.isConstrained):\(interfaces)"
            guard let self = self, value != self.lastNetwork else { return }
            self.lastNetwork = value
            self.channel.emit(["event": "network", "status": state, "token": self.token])
        }
        monitor.start(queue: queue)

        // Roaming between access points can leave NWPath unchanged. Register
        // independently so an unavailable event does not disable the others.
        wifi.delegate = self
        for event in [CWEventType.ssidDidChange, .bssidDidChange, .linkDidChange, .powerDidChange] {
            try? wifi.startMonitoringEvent(with: event)
        }
    }

    // Treat notifications (including loss of the notification source) as
    // invalidations only. Never query or forward any Wi-Fi identifiers here.
    private func wifiChanged() {
        channel.emit(["event": "path", "token": token])
    }

    func ssidDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func bssidDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func linkDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func powerStateDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func clientConnectionInterrupted() { wifiChanged() }
    func clientConnectionInvalidated() { wifiChanged() }

    private func send(_ name: String, _ extra: [String: Any] = [:]) {
        var payload: [String: Any] = ["action": name, "token": token]
        payload.merge(extra) { _, new in new }
        channel.request(payload) { [weak self] body in self?.apply(body) }
    }

    private func apply(_ body: NSDictionary) {
        guard (body["ok"] as? Bool) == true else { return }
        if let title = body["badge"] as? String {
            statusItem.button?.title = title
        }
        rebuild((body["menu"] as? [NSDictionary]) ?? [])
        answers += 1
        if answers == 2 { reportReady() }
        if (body["bye"] as? Bool) == true {
            stop = true
            NSApp.terminate(nil)
        }
    }

    private func rebuild(_ items: [NSDictionary]) {
        let menu = statusItem.menu ?? NSMenu()
        menu.removeAllItems()
        for item in items {
            if (item["separator"] as? Bool) == true {
                menu.addItem(.separator())
                continue
            }
            let entry = NSMenuItem(title: item["label"] as? String ?? "", action: nil, keyEquivalent: "")
            entry.isEnabled = (item["enabled"] as? Bool) ?? true
            entry.state = (item["checked"] as? Bool) == true ? .on : .off
            if let action = item["action"] as? String, let selector = self.selector(for: action) {
                entry.action = selector
                entry.target = self
                if action == "quit" { entry.keyEquivalent = "q" }
            }
            menu.addItem(entry)
        }
        // Logged only when it changes: this is how the application can see that
        // the menu really was built, without a screenshot of the menu bar.
        let signature = "\(menu.numberOfItems):\(menu.items.first?.title ?? "")"
        if signature != rendered {
            rendered = signature
            logLine("rendered " + String(data: json([
                "items": menu.numberOfItems,
                "first": menu.items.first?.title ?? "",
                "enabled": menu.items.filter { $0.isEnabled }.count,
                "actions": menu.items.compactMap { $0.action.map { NSStringFromSelector($0) } },
            ]), encoding: .utf8)!)
        }
    }

    private func selector(for action: String) -> Selector? {
        switch action {
        case "activate": return #selector(activate)
        case "version": return #selector(showVersion)
        case "pause": return #selector(pause)
        case "resume": return #selector(resume)
        case "system-proxy-stop": return #selector(stopSystemProxy)
        case "autostart": return #selector(toggleAutostart)
        case "quit": return #selector(quit)
        default: return nil
        }
    }

    @objc private func activate() { send("activate") }
    @objc private func showVersion() { send("version") }
    @objc private func pause() { send("pause") }
    @objc private func resume() { send("resume") }
    @objc private func stopSystemProxy() { send("system-proxy-stop") }
    @objc private func toggleAutostart() { send("autostart") }
    @objc private func quit() { send("quit") }
}

func argument(_ name: String) -> String {
    let items = CommandLine.arguments
    guard let index = items.firstIndex(of: name), index + 1 < items.count else { return "" }
    return items[index + 1]
}

let socketPath = argument("--socket")
guard !socketPath.isEmpty else {
    FileHandle.standardError.write(Data("proxy-workbench-tray: --socket is required\n".utf8))
    exit(2)
}

do {
    let tray = Tray(channel: try Channel(path: socketPath), token: argument("--token"))
    let app = NSApplication.shared
    app.delegate = tray
    app.run()
} catch {
    FileHandle.standardError.write(Data("proxy-workbench-tray: \(error.localizedDescription)\n".utf8))
    exit(2)
}
'''


def tray_helper_source_digest():
    return hashlib.sha256(TRAY_HELPER_SOURCE.encode('utf-8')).hexdigest()[:16]


def tray_helper_target(layout, digest=None):
    return layout.cache / 'tray' / f'{TRAY_HELPER_NAME}-{digest or tray_helper_source_digest()}'


def ensure_tray_helper(layout, *, platform=None, finder=None, runner=None):
    """The menu bar helper for this machine: packaged, cached or compiled once.

    Returns ``(path, reason)``.  A machine without the Xcode command line tools
    gets ``(None, reason)`` - the application then runs without a menu bar and
    says why, instead of claiming a tray it does not have.
    """
    platform = sys.platform if platform is None else platform
    if platform != 'darwin':
        return None, tr(f'меню-бар не собран для {platform}', f'no menu bar helper for {platform}')
    if frozen():
        packaged = resource_path('tray', TRAY_HELPER_NAME)
        if packaged.is_file() and os.access(packaged, os.X_OK):
            return packaged, tr('меню-бар взят из сборки', 'the menu bar helper came from the bundle')
        return None, tr('в сборке нет helper меню-бара',
                        'the bundle has no menu bar helper')
    target = tray_helper_target(layout)
    if target.is_file() and os.access(target, os.X_OK):
        return target, tr('меню-бар уже собран', 'the menu bar helper is already built')
    compiler = (finder or shutil.which)('swiftc')
    if not compiler:
        return None, tr('не найден swiftc: нужен Xcode Command Line Tools',
                        'swiftc is missing: install the Xcode Command Line Tools')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='proxy-workbench-tray-') as folder:
        source = Path(folder) / 'tray.swift'
        source.write_text(TRAY_HELPER_SOURCE, encoding='utf-8')
        staged = Path(folder) / TRAY_HELPER_NAME
        call = runner or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=300))
        try:
            done = call([str(compiler), '-O', '-o', str(staged), str(source)])
        except (OSError, subprocess.SubprocessError) as exc:
            return None, f'swiftc could not be run: {exc}'
        if getattr(done, 'returncode', 1) != 0 or not staged.is_file():
            detail = (getattr(done, 'stderr', '') or '').strip().splitlines()[-1:] or ['unknown error']
            return None, f'swiftc failed: {detail[0]}'
        try:
            shutil.copy2(staged, target)
            os.chmod(target, 0o755)
        except OSError as exc:
            return None, f'the helper could not be cached: {exc}'
    return target, tr('меню-бар собран на этой машине', 'the menu bar helper was built on this machine')


class Tray:
    """The menu bar item, and the helper process that owns it.

    The helper is a child, so it is a candidate for an orphan; three things stop
    it: it exits by itself when the control socket closes, this object terminates
    it on an orderly quit, and a helper left over from a dead instance is reaped
    at the next start.
    """

    def __init__(self, layout, address, token, *, on_event=None, on_spawn=None):
        self.layout = layout
        self.address = address
        self.token = token
        self.on_event = on_event
        self.on_spawn = on_spawn
        self.process = None
        self.path = None
        self.reason = ''
        self.ready = {}
        self.log_path = layout.logs / 'tray.log'
        self.started_at = None
        self._stopped = False
        self._lock = threading.Lock()

    def start(self, *, wait_s=TRAY_READY_TIMEOUT_S):
        """Put the menu bar up without making anything wait for it.

        Compiling the helper and waiting for it to draw its item both happen in
        the background: the interface has to come up in the second the user asked
        for it, and a menu that appears a moment later is not noticed, while a
        window that appears twenty seconds later is.
        """
        thread = threading.Thread(target=self._bring_up, args=(wait_s,),
                                  name='desktop-tray', daemon=True)
        thread.start()
        return self.status()

    def _bring_up(self, wait_s):
        path, reason = ensure_tray_helper(self.layout)
        with self._lock:
            if self._stopped:
                return
            self.reason = reason
        if path is None:
            return
        if not self.socket_path:
            with self._lock:
                self.reason = tr('нет локального сокета для меню-бара на этой платформе',
                                 'this platform has no local socket for the menu bar')
            return
        self.path = path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open('ab') as log:
            log.write(f'--- {time.strftime("%Y-%m-%d %H:%M:%S")} pid={os.getpid()} {path}\n'.encode('utf-8'))
            try:
                process = subprocess.Popen(
                    [str(path), '--socket', str(self.socket_path), '--token', self.token],
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    cwd=str(self.layout.data), start_new_session=True)
            except OSError as exc:
                with self._lock:
                    self.reason = f'the menu bar helper could not be started: {exc}'
                return
        with self._lock:
            # A quit that arrived while the helper was still compiling must not
            # leave a fresh menu bar item behind with nobody left to close it.
            if self._stopped:
                _terminate(process)
                return
            self.process = process
        self.started_at = time.time()
        if self.on_spawn is not None:
            with contextlib.suppress(Exception):
                self.on_spawn(process.pid)
        self._await_ready(wait_s)

    @property
    def socket_path(self):
        try:
            kind, target, _ = _parse_control_address(self.address)
        except (TypeError, ValueError):
            return ''
        return target if kind == 'unix' else ''

    def _await_ready(self, wait_s):
        """Wait for the helper to report what it created, so "the tray is up" is a fact."""
        deadline = time.monotonic() + float(wait_s)
        offset = 0
        report = None
        while time.monotonic() < deadline:
            if self.process is not None and self.process.poll() is not None:
                report = dict(error=f'the menu bar helper exited with {self.process.returncode}')
                break
            try:
                with self.log_path.open('rb') as handle:
                    handle.seek(offset)
                    chunk = handle.read()
                    offset = handle.tell()
            except OSError:
                chunk = b''
            for line in chunk.decode('utf-8', 'replace').splitlines():
                marker = line.find('ready ')
                if marker < 0:
                    continue
                try:
                    report = json.loads(line[marker + len('ready '):])
                except ValueError:
                    report = dict(error='the menu bar helper reported unreadable state')
                break
            if report is not None:
                break
            time.sleep(0.2)
        if report is None:
            report = dict(error=tr('меню-бар не ответил за отведённое время',
                                   'the menu bar helper did not answer in time'))
        with self._lock:
            self.ready = report
            if not report.get('status_item'):
                # Not a reason to kill a working background: say what it said.
                self.reason = report.get('error') or tr('меню-бар не подтвердил элемент',
                                                        'the menu bar item was not confirmed')
        journal(self.layout, 'tray.ready', **{k: v for k, v in report.items() if k != 'frame'})

    def reap(self, previous=None):
        """Stop a menu bar item left behind by an instance that is gone.

        The helper exits by itself when the control socket closes, so this is
        the second line of defence, and it only ever signals a pid that the dead
        instance recorded as its own helper.
        """
        pid = int(getattr(previous, 'tray_pid', 0) or 0)
        if not pid or (self.process is not None and pid == self.process.pid):
            return False
        if not stop_process(pid):
            return False
        journal(self.layout, 'tray.reaped', pid=pid)
        return True

    def event(self, name, body=None):
        """Forward a system event the helper reported to the observer."""
        if self.on_event is not None:
            self.on_event(name, body or {})
        return name

    def stop(self, timeout=5.0):
        with self._lock:
            self._stopped = True
            process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return False
        return _terminate(process, timeout=timeout)

    def status(self):
        with self._lock:
            reason, ready = self.reason, dict(self.ready)
        alive = self.process is not None and self.process.poll() is None
        return dict(supported=self.path is not None, running=bool(alive),
                    pid=(self.process.pid if alive and self.process else 0),
                    path=str(self.path) if self.path else None,
                    reason=reason, ready=ready, started_at=self.started_at)


def _terminate(process, timeout=5.0):
    """End one of our children, escalating only if it refuses to go."""
    if process is None or process.poll() is not None:
        return False
    with contextlib.suppress(OSError):
        process.terminate()
    try:
        process.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        pass
    with contextlib.suppress(OSError):
        process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        process.wait(timeout=2.0)
    return True


def stop_process(pid, timeout=5.0):
    """Terminate a process we started, escalating only if it refuses to go."""
    if not pid or pid <= 1:
        return False
    try:
        done = subprocess.run(['ps', '-p', str(pid), '-o', 'command='],
                              capture_output=True, text=True, timeout=timeout)
        command = (done.stdout or '').strip()
    except (OSError, subprocess.SubprocessError):
        command = ''
    if command and TRAY_HELPER_NAME not in command and 'proxy_workbench' not in command:
        # The pid was reused by something that is none of our business.
        return False
    for number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, number)
        except OSError:
            return True
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            time.sleep(0.1)
    return False


# --------------------------------------------------------------------------
# the data folder an earlier build left behind
# --------------------------------------------------------------------------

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


def interface_holder(layout):
    """True when something else already serves this data folder.

    ``gui.App`` holds ``gui-instance.lock`` for its whole life, so a held lock
    means the interface is up - including when it was started the old way,
    straight from ``gui.py``, which knows nothing about this host and writes no
    instance record of its own.  A free lock is a fact, not a guess, which is
    why this is a lock and not a port probe.

    A folder that cannot be locked at all answers False: the interface will
    report the real problem itself, in a better sentence than this one.
    """
    path = layout.data / 'gui-instance.lock'
    try:
        handle = path.open('r+b') if path.exists() else path.open('w+b')
    except OSError:
        return False
    try:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b'\0')
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return True
    try:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            with contextlib.suppress(OSError):
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_UN)
    finally:
        with contextlib.suppress(OSError):
            handle.close()
    return False


def choose_gui_port(message):
    """Offer an explicit retry or OS allocation before the browser UI exists.

    A missing desktop dialog leaves the CLI's instructions in force. Only
    the fixed labels and port number go to the OS, never the launch arguments.
    """
    cancel = tr('Отмена', 'Cancel')
    retry = tr('Повторить', 'Retry')
    free = tr('Выбрать свободный порт', 'Choose an available port')
    try:
        if sys.platform == 'win32':
            import ctypes
            # MB_CANCELTRYCONTINUE | MB_ICONWARNING. Cancel is the default.
            hint = tr('«Продолжить» выберет свободный порт для этого запуска.',
                      'Continue selects an available port for this launch.')
            result = ctypes.windll.user32.MessageBoxW(None, message + '\n\n' + hint, 'Proxy Workbench', 0x36)
            return {2: 'cancel', 10: 'retry', 11: 'free'}.get(result)
        if sys.platform == 'darwin':
            script = """on run argv
                set choices to {item 2 of argv, item 3 of argv, item 4 of argv}
                try
                    return button returned of (display dialog (item 1 of argv) with title "Proxy Workbench" buttons choices default button 1 cancel button 1 with icon caution)
                on error number -128
                    return item 2 of argv
                end try
            end run"""
            command = ['/usr/bin/osascript', '-e', script, message, cancel, retry, free]
        elif sys.platform.startswith('linux') and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
            command = ['/usr/bin/zenity', '--list', '--title=Proxy Workbench', '--text=' + message,
                       '--hide-header', '--column=Action', '--cancel-label=' + cancel, retry, free]
        else:
            return None
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, encoding='utf-8', check=False)
        if not result.returncode:
            return {cancel: 'cancel', retry: 'retry', free: 'free'}.get(result.stdout.strip())
    except (OSError, UnicodeError, AttributeError):
        pass
    return None


def published_url(layout):
    """Reuse a running GUI only while its lock and public launch identifier match."""
    import httpx
    path = layout.data / 'gui-address.json'
    address = _load_json(path, {})
    if not isinstance(address, dict):
        return ''
    port, instance = address.get('port'), address.get('instance')
    if (type(port) is not int or not 1 <= port <= 65535 or not isinstance(instance, str)
            or not re.fullmatch('[0-9a-f]{32}', instance) or not interface_holder(layout)):
        return ''
    url = f'http://127.0.0.1:{port}/'
    try:
        # Never send the expected identifier, any credentials or a probe to
        # an arbitrary hostname. The active listener identifies itself.
        reply = httpx.head(url, timeout=2, trust_env=False, follow_redirects=False)
    except httpx.HTTPError:
        return ''
    if (reply.status_code == 200 and reply.headers.get('X-Workbench-Instance') == instance
            and _load_json(path, {}) == address and interface_holder(layout)):
        return url
    return ''


def unverified_gui():
    return tr('Папка данных занята, но открытый интерфейс подтвердить не удалось. Повторите после запуска '
              'приложения. Когда папка освободится, --port 0 выберет свободный порт.',
              'The data folder is in use but the running interface could not be verified. Retry after startup. '
              'Once the folder is free, --port 0 selects an available port.')


# --------------------------------------------------------------------------
# the host: one process, one instance, one lifecycle
# --------------------------------------------------------------------------

class DesktopHost:
    """Everything that has to be true for the product to work as a desktop app.

    It holds no product state.  It reads what the interface publishes, asks the
    interface to act, and is answerable for the things only this process can
    know: that the data folder an earlier build left behind was moved, that the
    machine slept, and that a second launch must not become a second copy.
    """

    def __init__(self, layout, argv=(), *, platform=None, tray=True):
        self.layout = layout
        self.platform = sys.platform if platform is None else platform
        self.platform_options = None
        if self.platform in ('linux', 'win32') or any(
                item.split('=', 1)[0] in ('--tray-icon', '--platform-tray') for item in argv):
            from . import platform_tray
            self.platform_options, argv = platform_tray.options_from(argv, layout=layout)
        self.argv = [item for item in argv if item not in HOST_FLAGS]
        self.background = '--background' in argv
        self.tray_requested = bool(tray) and '--no-tray' not in argv
        self.started_at = time.time()
        self.token = secrets.token_hex(16)
        self.lock = InstanceLock(layout)
        self.server = None
        self.app = None
        self.instance = None
        self.previous = None
        self.control = None
        self.tray = None
        self.observer = None
        self.url = ''
        self.notice = None
        self.platform_state = dict(last_wake=None, last_sleep=None, slept_s=0.0,
                                   network=list(network_fingerprint()), network_changed_at=None,
                                   network_state='')
        self._quitting = False
        self._network_reports = 0
        self._wake_lock = threading.Lock()
        self.tray_lock = threading.RLock()
        self._defer_gateway = False

    def gui_arguments(self):
        """A silent Windows/Linux login has no API or shared listener."""
        passed = list(self.argv)
        if not self.background:
            return passed
        if '--no-browser' not in passed:
            passed.insert(0, '--no-browser')
        if self.platform in ('win32', 'linux'):
            if '--no-api' not in passed:
                passed.append('--no-api')
            # Never derive LAN consent from a preference or an environment
            # variable. Explicit command-line LAN launches remain separate.
            if '--no-gateway' not in passed and '--lan' not in passed:
                auto = read_preferences(self.layout)['autostart']
                if (auto.get('enabled') is True and auto.get('gateway') is True
                        and auto.get('platform') == self.platform
                        and autostart_status(self.layout, platform=self.platform).enabled):
                    passed.extend(['--gateway-host', '127.0.0.1'])
                else:
                    self._defer_gateway = True
                    passed.append('--no-gateway')
        return passed

    # -- the instance ------------------------------------------------------

    def claim(self) -> bool:
        """Become the application, or report that one is already running."""
        if not self.lock.acquire():
            return False
        # Read before publishing: whatever is in the file now belongs to a
        # process that is gone, and may have left a menu bar item behind.
        self.previous = read_instance(self.layout)
        self.control = ControlServer(self.layout, self.handle, platform=self.platform, token=self.token)
        address = self.control.start()
        self.instance = self.lock.publish(Instance(
            pid=os.getpid(), control=address, token=self.token, url='',
            started_at=self.started_at, version=_product_version(), platform=self.platform))
        journal(self.layout, 'instance.claimed', pid=os.getpid(), control=address)
        return True

    def running_instance(self):
        return read_instance(self.layout)

    def forward(self) -> int:
        """A second launch reaches the first one and leaves immediately.

        It never becomes a second copy: the lock is held by a live process, and
        a process that exits right after forwarding cannot become an orphan.
        When the control channel is not answering, the page address the first
        instance published is still the honest answer - better than starting a
        rival that would fight over the same database.
        """
        running = self.running_instance()
        if running is not None:
            answer = control_request(running.control, running.token,
                                     dict(action='activate', source='second-launch', argv=self.argv,
                                          open_browser=not self.background and '--no-browser' not in self.argv))
            if answer.get('ok'):
                url = running.url or str(answer.get('url') or '')
                print(tr(f'Приложение уже запущено: {url}',
                         f'The application is already running: {url}'), flush=True)
                journal(self.layout, 'instance.forwarded', pid=running.pid, url=url)
                return 0
        url = published_url(self.layout)
        if not url:
            print(unverified_gui(), file=sys.stderr, flush=True)
            return 2
        if not self.background and '--no-browser' not in self.argv:
            self.open_interface(url)
        print(tr(f'Приложение уже запущено{": " + url if url else ""}; повторный запуск ничего не изменил.',
                 f'The application is already running{": " + url if url else ""}; this launch changed nothing.'),
              flush=True)
        journal(self.layout, 'instance.forwarded', pid=(running.pid if running else 0), url=url,
                control=False)
        return 0

    def defer_to_interface(self) -> int:
        """Stand down for an instance that was started before this host existed.

        A standalone GUI can hold this folder without the desktop control
        channel. Verify its launch identifier before opening the browser.
        """
        if not interface_holder(self.layout):
            return -1
        url = published_url(self.layout)
        if not url:
            print(unverified_gui(), file=sys.stderr, flush=True)
            return 2
        if not self.background and '--no-browser' not in self.argv:
            self.open_interface(url)
        print(tr(f'Приложение уже запущено{": " + url if url else ""} (эта копия закрыта, данные те же).',
                 f'The application is already running{": " + url if url else ""} '
                 f'(this copy closed itself, same data).'), flush=True)
        journal(self.layout, 'instance.deferred', url=url)
        return 0

    def release(self):
        if self.tray is not None:
            self.tray.stop()
        if self.observer is not None:
            self.observer.stop()
        if self.control is not None:
            self.control.stop()
        self.lock.release()
        journal(self.layout, 'instance.released', pid=os.getpid())

    # -- the interface -----------------------------------------------------

    @contextlib.contextmanager
    def gui_handle(self):
        """Run the interface and keep the handle its own ``main`` would hide.

        ``gui.main`` blocks and owns the shutdown of its listeners, which is
        exactly the behaviour that has to survive.  What it does not return is
        the server, and without the server this process cannot show a status,
        stop a run or shut down in bounded time.  One narrow substitution gets
        the handle without touching a line of the interface, and it is undone
        before the interface returns.
        """
        from . import gui
        original = gui.make_server

        def capture(data, port=0, **options):
            server = original(data, port, **options)
            self.adopt(server)
            return server

        gui.make_server = capture
        try:
            yield
        finally:
            gui.make_server = original

    def _enable_vpn_session(self):
        """Opt in for this Desktop process, without activating a listener or tunnel."""
        from . import network_trust_panel
        from .vpn_preview import Preview
        observer, app = self.observer, self.app
        if observer is None or app is None or 'PROXY_WORKBENCH_VPN_PREVIEW' in os.environ:
            return False
        with observer._native_lock:
            if self._quitting or observer._native_sleeping or app.personal.closed:
                return False
            if app.vpn_preview is not None:
                return not app.vpn_preview.closed
            preview = Preview(app.personal)
            try:
                preview.delivery.set_network_state(
                    route_available=bool(self.platform_state['network']),
                    network_state=self.platform_state['network_state'] or None)
                # A session opt-in never starts an environment-configured network watcher.
                network_trust_panel.attach_session(app, preview)
            except Exception:
                preview.close()
                raise
            app.vpn_preview = preview
            return True

    def adopt(self, server):
        self.server = server
        # start_platform precedes GUI startup. Apply the baseline and any
        # outstanding native sleep before accepting a subsequent wake.
        with self.observer._native_lock if self.observer is not None else contextlib.nullcontext():
            self.app = getattr(server, 'app', None)
            if (self.observer is not None and hasattr(self.app, '_vpn_session_lock')
                    and 'PROXY_WORKBENCH_VPN_PREVIEW' not in os.environ):
                self.app._vpn_session_start = self._enable_vpn_session
            preview = getattr(self.app, 'vpn_preview', None)
            if self.observer is not None and preview is not None:
                preview.delivery.set_network_state(
                    route_available=bool(self.platform_state['network']),
                    network_state=self.platform_state['network_state'] or None)
            if self.observer is not None and self.observer._native_sleeping:
                from . import host_vpn_panel, vpn_wake
                vpn_wake.interrupt(self.app, 'sleep')
                host_vpn_panel.power(self.app, 'sleep')
        if self.app is not None and self.platform in ('darwin', 'linux') and self.platform == sys.platform:
            from .wireguard_port_panel import Panel
            self.app._wireguard_port = Panel(self)
            if self.platform == 'darwin' and frozen() and macos_bundle() and not self.layout.portable:
                self.app.version_notice.catalog.bind_installer(self)
        if self.app is not None and self.platform in ('darwin', 'linux', 'win32') and self.platform == sys.platform:
            from .node_port_panel import Panel as NodePanel
            self.app._node_port = NodePanel(self)
            from .ssh_port_panel import Panel as SshPanel
            self.app._ssh_port = SshPanel(self)
        if self.app is not None and self.platform in ('win32', 'linux'):
            self.app._desktop_host = self
            if self.platform == 'linux' and sys.platform == 'linux' and os.getenv('PROXY_WORKBENCH_HOST_VPN') == '1':
                from .vpn_linux_controls import Panel as LinuxTunPanel
                self.app._linux_tun_panel = LinuxTunPanel()
            if self.platform == 'win32' and sys.platform == 'win32' and os.getenv('PROXY_WORKBENCH_HOST_VPN') == '1':
                from .vpn_windows_service import Panel as WindowsTunPanel
                self.app._windows_tun_panel = WindowsTunPanel()
            if self.platform == 'win32' and frozen() and not self.layout.portable:
                self.app.version_notice.catalog.bind_installer(self)
            if self._defer_gateway:
                # The login preference skips opening the listener. Unlike
                # explicit --no-gateway it permits a later manual local start.
                from . import gateway
                self.app.gateway_bind = dict(host='127.0.0.1', port=gateway.DEFAULT_PORT)
        url = f'http://127.0.0.1:{server.server_port}/'
        self.url = url
        if self.instance is not None:
            self.instance = self.lock.publish(Instance(
                pid=self.instance.pid, control=self.instance.control, token=self.token, url=url,
                started_at=self.started_at, tray_pid=(self.tray.process.pid if self.tray and self.tray.process else 0),
                version=self.instance.version, platform=self.platform))
        journal(self.layout, 'instance.address', url=url)
        tray = self.tray
        if self.platform in ('linux', 'win32') and tray is not None:
            tray.request_refresh()

    # -- status ------------------------------------------------------------

    def describe_run(self):
        """What the interface itself says is happening, read defensively.

        Every read here can fail - the folder may be mid-write, the database may
        be locked by a check, the secret store may be locked by the OS - and a
        background status line may never be the reason the background work
        stops.  So each source is isolated and a failure becomes a message.
        """
        state = {}
        if self.app is not None:
            try:
                state = self.app.state() or {}
            except Exception as exc:
                state = dict(error=f'{type(exc).__name__}: {exc}')
        progress = dict(state.get('progress') or {})
        job = dict(state.get('job') or {})
        export = dict(state.get('export') or {})
        if not progress and self.app is None:
            progress = _load_json(self.layout.data / 'gui-progress.json', {})
            job = _load_json(self.layout.data / 'gui-job.json', {})
        running = bool(state['running']) if 'running' in state else bool(progress.get('pid'))
        phase = str(progress.get('phase') or ('running' if running else 'idle'))
        if job.get('stopping'):
            phase = 'stopping'
        if not running and job.get('exit_code') not in (0, 130, None):
            phase = 'error'
        run = dict(running=running, phase=phase, job=job, progress=progress, export=export,
                   gateway=state.get('gateway'), error=state.get('error'))
        recovery = state.get('gateway_recovery') or {}
        run['gateway_failed'] = recovery.get('code') in ('failed', 'occupied', 'stalled')
        proxy = state.get('system_proxy')
        if isinstance(proxy, dict):
            # Keep system settings, paths and diagnostic text off the helper channel.
            proxy_state = proxy.get('state')
            port = proxy.get('port')
            run['system_proxy'] = dict(
                state=proxy_state if proxy_state in ('off', 'starting', 'active', 'stopping', 'recovery') else 'error',
                port=port if type(port) is int and 1 <= port <= 65535 else None,
                personal=proxy.get('personal') is True)
        return run

    def describe_vault(self):
        """Can the secret store be read right now, and what does the user do?

        A locked keychain must never take the background down, so this only
        reports.  ``action`` is the text the secret layer itself carries: the
        fix is a user action, not a retry.
        """
        from . import secrets as secretstore
        try:
            vault = secretstore.open_vault('auto')
        except secretstore.SecretError as exc:
            return dict(state='unavailable', reason=exc.describe(), action=exc.action or '')
        except Exception as exc:
            return dict(state='unavailable', reason=f'{type(exc).__name__}: {exc}', action='')
        name = getattr(vault, 'name', 'unknown')
        if name == 'os-vault':
            try:
                refs = vault.refs()
            except secretstore.SecretError as exc:
                return dict(state='locked', reason=exc.describe(), action=exc.action or '')
            except Exception as exc:
                return dict(state='unavailable', reason=f'{type(exc).__name__}: {exc}', action='')
            return dict(state='ready', reason=tr('системное хранилище доступно',
                                                'the system secret store is available'),
                        references=len(refs))
        return dict(state='session', reason=tr('секреты только на время сеанса',
                                               'secrets live only for this session'),
                    references=len(getattr(vault, 'refs', lambda: [])() or []))

    def status(self):
        run = self.describe_run()
        export = run['export'] or {}
        available = int(export.get('available') or 0)
        total = int(export.get('rows_total') or 0)
        gateway = run.get('gateway') or {}
        lan = bool(gateway.get('lan') or getattr(getattr(self.app, 'gateway', None), 'lan', False))
        headline = _headline(run, available)
        autostart = autostart_status(self.layout, platform=self.platform)
        result = dict(
            ok=True,
            badge=('LAN · ' if lan else '') + (str(available) if available else '—'),
            headline=headline,
            url=self.url,
            pid=os.getpid(),
            started_at=self.started_at,
            run=dict(running=run['running'], phase=run['phase'], job=run['job'],
                     progress=run['progress'], error=run.get('error')),
            pool=dict(available=available, total=total,
                      in_use=int(gateway.get('in_use') or 0),
                      expired=int(export.get('expired_count') or 0),
                      stale=bool(export.get('stale')), published=bool(export.get('published')),
                      state=export.get('state') or ('missing' if not export else 'ok')),
            gateway=dict(running=bool(gateway), lan=lan, address=gateway.get('address') or '',
                         in_use=int(gateway.get('in_use') or 0),
                         mobile_ready=bool(gateway.get('mobile_ready'))),
            vault=self.describe_vault(),
            platform=dict(self.platform_state),
            autostart=autostart.as_dict(),
            tray=(self.tray.status() if self.tray is not None
                  else dict(supported=False, running=False, reason=tr('меню-бар не запрошен',
                                                                      'the menu bar was not requested'))),
            migration=self.notice,
            layout=self.layout.as_dict(),
        )
        proxy = run.get('system_proxy')
        if self.platform in ('linux', 'win32'):
            failed = (run.get('error') or run['phase'] == 'error' or run.get('gateway_failed')
                      or (proxy or {}).get('state') in ('recovery', 'error'))
            result['indicator'] = ('error' if failed else 'checking' if run['running']
                                   else 'gateway' if gateway else 'idle')
            if run.get('gateway_failed'):
                result['headline'] = tr('Ошибка шлюза. Откройте интерфейс.',
                                        'Gateway error. Open the interface.')
            elif gateway and not failed and not run['running']:
                result['headline'] = tr('Шлюз работает', 'Gateway running') + ' · ' + headline
            bind = getattr(self.app, 'gateway_bind', None) or {}
            result['gateway']['controllable'] = bool(
                not self._quitting and not lan and not run.get('error')
                and bind.get('host') in ('127.0.0.1', '::1')
                and (proxy or {}).get('state', 'off') == 'off')
        if proxy:
            result['system_proxy'] = proxy
            if proxy['state'] != 'off':
                suffix = {'active': '', 'starting': '…', 'stopping': '…'}.get(proxy['state'], '!')
                result['badge'] = tr('Прокси', 'Proxy') + suffix + ' · ' + result['badge']
        # Only the version number crosses the helper channel. Notes and
        # download links stay in the local GUI, which owns the check.
        notice = getattr(self.app, 'version_notice', None)
        if notice is not None and self.url:
            with contextlib.suppress(Exception):
                release = notice.status()
                local = release.get('catalog') or {}
                if local.get('available'):
                    result['available_version'] = local['version']
                elif release.get('available'):
                    result['available_version'] = release['version']
        result['menu'] = tray_menu(result)
        return result

    # -- actions the menu bar and a second launch can ask for ---------------

    def handle(self, request) -> dict:
        """One control request in, one answer out.  Never raises."""
        event = str(request.get('event') or '')
        if event:
            # A line the menu bar helper sent because the system told it
            # something: a lid closed, a machine woke, a network path changed.
            self.tray_event(event, request)
            return self.status()
        action = str(request.get('action') or 'status')
        if action in ('status', 'hello'):
            return self.status()
        if action == 'activate':
            if request.get('open_browser', True):
                self.open_interface()
            return dict(self.status(), bye=False)
        if action == 'version':
            if self.url and self.app is not None:
                self.open_interface(self.url + '?notice=version#help')
            return self.status()
        if action in ('pause', 'stop'):
            outcome = self.pause_run()
            return dict(self.status(), **outcome)
        if action in ('resume', 'start'):
            outcome = self.resume_run()
            return dict(self.status(), **outcome)
        if action in ('gateway-pause', 'gateway-resume') and self.platform in ('linux', 'win32'):
            return self.gateway_action(action)
        if action == 'system-proxy-stop':
            # A menu click can arrive after another client stopped the proxy.
            # Never turn a stale click into a recovery or forward caller options.
            if self._quitting or self.describe_run().get('system_proxy', {}).get('state') != 'active':
                return self.status()
            try:
                self.app.system_proxy_action({'action': 'stop'})
            except Exception:
                reply = self.status()
                reply['menu'].insert(1, dict(
                    label=tr('Не удалось отключить системный прокси. Откройте интерфейс.',
                             'Could not turn off the system proxy. Open the interface.'), enabled=False))
                return reply
            return self.status()
        if action == 'autostart':
            with self.tray_lock:
                if 'enabled' not in request:
                    wanted = not autostart_status(self.layout, platform=self.platform).enabled
                elif type(request['enabled']) is bool:
                    wanted = request['enabled']
                else:
                    return dict(ok=False, error='invalid autostart setting')
                outcome = self.set_autostart(wanted)
            return dict(self.status(), **outcome)
        if action == 'quit':
            self.quit(str(request.get('reason') or 'menu'))
            return dict(self.status(), bye=True)
        if action == 'state':
            return self.status()
        return dict(ok=False, error=f'unknown action: {action}')

    def gateway_action(self, action):
        """A stale click can never switch direction or restore a LAN listener."""
        app = self.app
        denied = dict(ok=False, error=tr('Откройте интерфейс и проверьте состояние шлюза.',
                                        'Open the interface and check the gateway status.'))
        if app is None or self._quitting:
            return denied
        try:
            with app.mutex:
                listener = getattr(app, 'gateway', None)
                bind = getattr(app, 'gateway_bind', None) or {}
                proxy = getattr(app, 'system_proxy', None)
                if (self._quitting or getattr(app, '_gateway_closing', False)
                        or getattr(listener, 'lan', False)
                        or bind.get('host') not in ('127.0.0.1', '::1')
                        or (proxy is not None and proxy.status().get('state') != 'off')):
                    return denied
                if action == 'gateway-pause' and listener is not None:
                    app.stop_gateway()
                elif action == 'gateway-resume' and listener is None:
                    app.start_gateway()
                else:
                    return denied
        except Exception:
            return denied
        journal(self.layout, 'tray.gateway', action=action)
        return self.status()

    def open_interface(self, url=None):
        """Show the page.  This is not what starts or stops anything."""
        import webbrowser
        target = url or self.url
        if not target:
            return dict(opened=False, reason=tr('интерфейс ещё не запущен',
                                                'the interface is not up yet'))
        try:
            webbrowser.open(target)
        except Exception as exc:
            return dict(opened=False, reason=f'{type(exc).__name__}: {exc}')
        return dict(opened=True, url=target)

    def pause_run(self):
        """Stop the check that is running; the application stays up."""
        if self.app is None:
            return dict(paused=False, reason=tr('интерфейс ещё не запущен',
                                                'the interface is not up yet'))
        try:
            answer = self.app.stop()
        except Exception as exc:
            return dict(paused=False, reason=f'{type(exc).__name__}: {exc}')
        journal(self.layout, 'run.paused', stopping=bool(answer.get('stopping')))
        return dict(paused=bool(answer.get('stopping')), reason='')

    def resume_run(self):
        """Start a check with the settings the user last chose."""
        if self.app is None:
            return dict(resumed=False, reason=tr('интерфейс ещё не запущен',
                                                 'the interface is not up yet'))
        try:
            job = self.app.start({'action': 'run'})
        except Exception as exc:
            return dict(resumed=False, reason=f'{type(exc).__name__}: {exc}')
        journal(self.layout, 'run.resumed', job=job.get('id') if isinstance(job, dict) else None)
        return dict(resumed=True, reason='')

    def set_autostart(self, enabled):
        try:
            status = set_autostart(self.layout, enabled, platform=self.platform)
        except DesktopError as exc:
            return dict(autostart=None, reason=str(exc))
        except OSError as exc:
            return dict(autostart=None, reason=f'{type(exc).__name__}: {exc}')
        return dict(autostart=status.as_dict(), reason=status.reason)

    def quit(self, reason='menu'):
        """Say who is still connected, stop the listeners, let the interface return.

        The bounded shutdown of the API, the rotating proxy and the worker stays
        where it already is - inside the interface's own ``finally``.  All this
        has to do is count the clients that are about to lose their connection
        and ask the server to stop serving.
        """
        if self._quitting:
            return False
        self._quitting = True
        clients = self.connected_clients()
        journal(self.layout, 'instance.quit', reason=reason, url=self.url, **clients)
        print(tr(f'Выход. Подключено клиентов: {clients["clients"]}. '
                 f'Останавливаю слушатели…',
                 f'Quit. Connected clients: {clients["clients"]}. Stopping the listeners…'),
              flush=True)
        if self.tray is not None:
            self.tray.stop()
        server = self.server
        if server is None:
            return True
        threading.Thread(target=_shutdown, args=(server,), name='desktop-shutdown', daemon=True).start()
        return True

    def connected_clients(self):
        """Who is talking to the application right now, before it goes away.

        A user who quits with a phone on the rotating proxy deserves to be told
        that the phone is about to be cut off.  Both numbers come from state the
        product already keeps, so nothing here can fail for a new reason.
        """
        gateway, in_use = None, 0
        try:
            run = self.describe_run()
            gateway = run.get('gateway') or None
            in_use = int((gateway or {}).get('in_use') or 0)
        except Exception as exc:
            gateway = {'error': f'{type(exc).__name__}: {exc}'}
        return dict(clients=in_use, gateway_running=bool(gateway),
                    gateway_address=(gateway or {}).get('address') or '',
                    workers=1 if (self.app is not None and self.app.running()) else 0)

    # -- sleep, wake, network ---------------------------------------------

    def start_platform(self):
        """Watch the machine and put the menu bar up."""
        self.observer = PlatformObserver(self.on_sleep, self.on_wake, self.on_network,
                                         platform=self.platform, initial_network=self.platform_state['network'])
        self.observer.start()
        if self.tray_requested:
            address = self.control.address if self.control else ''
            if self.platform in ('linux', 'win32'):
                self.sync_platform_tray()
            else:
                self.tray = Tray(self.layout, address, self.token, on_event=self.tray_event,
                                 on_spawn=self.tray_spawned)
                self.tray.reap(self.previous)
                self.tray.start()
        return self

    def sync_platform_tray(self):
        """Apply a saved tray preference without changing this launch's overrides."""
        from .platform_tray import PlatformTray, TrayOptions
        with self.tray_lock:
            options = self.platform_options
            if options is None or not self.tray_requested or self._quitting:
                return
            stored = read_preferences(self.layout).get('platform_tray')
            if options.source not in ('argv', 'env'):
                enabled = isinstance(stored, dict) and stored.get('enabled') is True
                options = TrayOptions(enabled, options.icon, options.disabled, 'preferences')
                self.platform_options = options
            if not options.wanted(self.platform):
                if self.tray is not None:
                    self.tray.stop()
                    self.tray = None
                return
            if self.tray is not None:
                state = self.tray.status()
                if state['running'] or state.get('starting'):
                    return
                self.tray.stop()
            self.tray = PlatformTray(self.layout, self.control.address if self.control else '',
                                     self.token, options=options, platform=self.platform,
                                     on_event=self.tray_event)
            self.tray.start()

    def tray_spawned(self, pid):
        """Publish the helper's pid, so a later launch can reap it if we die."""
        if self.instance is None:
            return
        self.instance = self.lock.publish(Instance(
            pid=self.instance.pid, control=self.instance.control, token=self.token,
            url=self.url, started_at=self.started_at, tray_pid=int(pid or 0),
            version=self.instance.version, platform=self.platform))
        journal(self.layout, 'tray.spawned', pid=pid)
    def tray_event(self, name, body):
        if self.observer is not None:
            if self.platform == 'darwin':
                # Only the three NWPath statuses belong to this helper. An
                # unknown report cannot offer another platform's access hint.
                body = body or {}
                if name == 'network' and body.get('status') not in ('satisfied', 'offline', 'requires_connection'):
                    body = {'status': 'network_unsettled'}
                # Serialize with route polling and session adoption. Refresh
                # routes under the sleep hold and on a positive NWPath.
                self.observer._platform_event(name, body)
            else:
                self.observer.native_event(name, body)

    def on_sleep(self, source='clock'):
        from .vpn_wake import interrupt
        interrupt(self.app, 'sleep')
        from . import host_vpn_panel
        host_vpn_panel.power(self.app, 'sleep')
        with self._wake_lock:
            self.platform_state['last_sleep'] = time.time()
            marked = mark_jobs_suspended(self.layout)
        journal(self.layout, 'platform.sleep', source=source, jobs=len(marked['jobs']),
                errors=marked['errors'])
        return marked

    def on_wake(self, slept_s=0.0, source='clock'):
        """The resume, told to the two layers that have to hear about it."""
        from .gateway_recovery import recover_current
        from .vpn_wake import interrupt
        interrupt(self.app, 'wake')
        from . import host_vpn_panel
        host_vpn_panel.power(self.app, 'wake')
        listener = getattr(self.app, 'gateway', None)
        with self._wake_lock:
            self.platform_state['last_wake'] = time.time()
            self.platform_state['slept_s'] = round(
                float(self.platform_state.get('slept_s') or 0.0) + max(0.0, float(slept_s or 0.0)), 3)
            recover_current(self.app, listener, getattr(self.app, 'gateway_woke', None))
            jobs_report = close_job_sleeps(self.layout)
            tick_report = self.tick_after_wake()
        record = dict(source=source, slept_s=float(slept_s or 0.0), jobs=jobs_report,
                      schedules=tick_report, network_changed_at=self.platform_state.get('network_changed_at'))
        journal(self.layout, 'platform.wake', **record)
        return record

    def tick_after_wake(self):
        """Coalesce missed intervals and submit them through the same runner."""
        try:
            return self.schedule_tick(woke=True)
        except Exception as exc:
            return dict(error=f'{type(exc).__name__}: {exc}')

    def schedule_tick(self, *, woke=False):
        """Wake and headless timers share one durable dispatcher."""
        from .schedule_runtime import runtime_for
        return runtime_for(self.layout.data).tick(woke=woke)

    def on_network(self, previous=None, current=None, status='', source='address'):
        """A new network path: measurements from the old one are not this one.

        Stored results remain unchanged. A result is a fact about
        the network that produced it, so the change is recorded next to the data
        and shown in the menu; rewriting the history here would destroy the very
        evidence that says which network a row came from.

        The first report a platform observer makes is its current state, not a
        change, so it is recorded and does not raise a "the network changed"
        alarm on every start.
        """
        from .gateway_recovery import recover_current
        listener = getattr(self.app, 'gateway', None)
        initial = source == 'system' and self._network_reports == 0
        if source == 'system':
            self._network_reports += 1
        changed = current is not None and list(current) != list(self.platform_state.get('network') or [])
        if current is not None:
            self.platform_state['network'] = list(current)
        if status:
            self.platform_state['network_state'] = str(status)
        network_state = str(status) if status and source == 'system' else None
        if initial and network_state and not changed:
            preview = getattr(self.app, 'vpn_preview', None)
            if preview is not None:
                preview.delivery.set_network_state(network_state=network_state,
                                                   route_available=bool(current) if current is not None else None)
        if changed or source == 'path' or (not initial and status and source == 'system'):
            from .vpn_wake import interrupt
            try:
                interrupt(self.app, 'network', network_state=network_state,
                          route_available=bool(current) if current is not None else None)
            finally:
                # An independent LAN grant still needs revocation on a failed stop.
                self.platform_state['network_changed_at'] = time.time()
                with contextlib.suppress(ValueError, OSError):
                    recover_current(self.app, listener, getattr(self.app, 'gateway_network_changed', None))
        # Store only cardinality. A route change must not copy local IPs into the journal.
        journal(self.layout, 'platform.network', source=source, status=status, initial=initial,
                previous_count=len(previous or ()), current_count=len(current or ()))
        return self.platform_state

    # -- startup -----------------------------------------------------------

    def announce_migration(self):
        """Move an old data folder once, and tell the user it happened."""
        try:
            report = run_startup_migration(self.layout, package=None)
        except Exception as exc:
            report = dict(applied=False, reason=f'{type(exc).__name__}: {exc}')
        if not report.get('applied'):
            return report
        self.notice = dict(at=time.time(), reason=report['reason'], moved=report['moved'])
        for item in report['moved']:
            print(tr(f'Данные перенесены из {item["source"]}: файлов {item["files"]}, '
                     f'резервная копия {item["backup"] or "не создана"}.',
                     f'Data moved from {item["source"]}: {item["files"]} files, '
                     f'backup {item["backup"] or "not created"}.'), flush=True)
        if report['moved'][0]['conflicts']:
            print(tr('Файлы, которые уже отличались в новой папке, оставлены как есть.',
                     'Files that already differed in the new folder were left alone.'), flush=True)
        return report


def _shutdown(server):
    """Ask an HTTP server to stop, from a thread that is not serving it."""
    with contextlib.suppress(Exception):
        server.shutdown()


def _product_version():
    try:
        from .branding import PRODUCT_VERSION
        return PRODUCT_VERSION
    except ImportError:
        return ''


def _headline(run, available):
    """The one line the menu bar shows: what is happening, in this order."""
    if run.get('error'):
        return tr('фон: ошибка чтения состояния', 'background: the state could not be read')
    phase = run['phase']
    progress = run['progress'] or {}
    done, total = progress.get('done'), progress.get('total')
    if run['running']:
        if phase == 'stopping':
            return tr('останавливается…', 'stopping…')
        numbers = f' {done}/{total}' if isinstance(done, int) and isinstance(total, int) and total else ''
        labels = {'scanning': tr('проверка прокси', 'checking proxies'),
                  'collecting': tr('сбор источников', 'collecting sources'),
                  'exporting': tr('экспорт', 'exporting'),
                  'starting': tr('запуск', 'starting'),
                  'waiting': tr('ожидание', 'waiting')}
        return labels.get(phase, phase) + numbers
    if phase == 'error':
        return tr('последняя проверка завершилась ошибкой', 'the last check ended with an error')
    if available:
        return tr(f'готов: {available} прокси', f'ready: {available} proxies')
    return tr('готов, проверок ещё не было', 'ready, no check has run yet')


def tray_menu(status):
    """The menu, built here so the helper has no product knowledge at all."""
    run, pool = status['run'], status['pool']
    autostart = status['autostart'] or {}
    platform = status['platform'] or {}
    vault = status['vault'] or {}
    notice = status.get('migration')
    lines = [dict(label=status['headline'], enabled=False)]
    proxy = status.get('system_proxy') or {}
    phase = proxy.get('state')
    if phase == 'active':
        name = (tr('личный шлюз', 'personal gateway') if proxy.get('personal')
                else tr('общий шлюз', 'shared gateway'))
        label = tr('Системный прокси включён', 'System proxy is on') + ' · ' + name
        port = proxy.get('port')
        if type(port) is int and 1 <= port <= 65535:
            label += tr(f' · порт {port}', f' · port {port}')
        lines.append(dict(label=label, enabled=False))
        lines.append(dict(label=tr('Отключить системный прокси', 'Turn off system proxy'),
                          action='system-proxy-stop', enabled=True))
    elif phase in ('starting', 'stopping', 'recovery', 'error'):
        label = {
            'starting': tr('Включение системного прокси…', 'Turning on system proxy…'),
            'stopping': tr('Отключение системного прокси…', 'Turning off system proxy…'),
            'recovery': tr('Восстановите настройки системного прокси в интерфейсе.',
                           'Restore system proxy settings in the interface.'),
            'error': tr('Ошибка системного прокси. Откройте интерфейс.',
                        'System proxy error. Open the interface.'),
        }[phase]
        lines.append(dict(label=label, enabled=False))
    if (status.get('gateway') or {}).get('lan'):
        lines.append(dict(label=tr('Доступ из сети включён', 'LAN access is on'), enabled=False))
    parts = [tr(f'в пуле: {pool["available"]}', f'in the pool: {pool["available"]}')]
    if pool['in_use']:
        parts.append(tr(f'занято {pool["in_use"]}', f'{pool["in_use"]} in use'))
    if pool['expired']:
        parts.append(tr(f'просрочено {pool["expired"]}', f'{pool["expired"]} expired'))
    lines.append(dict(label=' · '.join(parts), enabled=False))
    extra = []
    if platform.get('last_wake'):
        extra.append(tr(f'сон {platform.get("slept_s") or 0:.0f} с',
                        f'slept {platform.get("slept_s") or 0:.0f} s'))
    if platform.get('network_changed_at'):
        extra.append(tr('сеть сменилась', 'the network changed'))
    if vault.get('state') in ('locked', 'unavailable'):
        extra.append(tr('хранилище секретов недоступно', 'the secret store is unavailable'))
    if extra:
        lines.append(dict(label=' · '.join(extra), enabled=False))
    if notice and notice.get('reason'):
        lines.append(dict(label=notice['reason'], enabled=False))
    version = status.get('available_version')
    if version and status.get('url'):
        lines.append(dict(label=tr(f'Доступна версия {version}', f'Version {version} available'),
                          enabled=True, action='version'))
    menu = list(lines) + [dict(separator=True),
                          dict(label=tr('Открыть интерфейс', 'Open the interface'),
                               action='activate', enabled=bool(status.get('url')))]
    gateway = status.get('gateway') or {}
    if gateway.get('controllable'):
        if gateway.get('running'):
            menu.append(dict(label=tr('Приостановить шлюз', 'Pause gateway'), action='gateway-pause'))
        else:
            menu.append(dict(label=tr('Запустить локальный шлюз', 'Start local gateway'),
                             action='gateway-resume'))
    menu += [dict(label=tr('Пауза проверки', 'Pause the check'), action='pause',
                  enabled=bool(run.get('running')) and run.get('phase') != 'stopping'),
             dict(label=tr('Запустить проверку', 'Start the check'), action='resume',
                  enabled=not run.get('running') and not run.get('error')),
             dict(label=tr('Запускать при входе', 'Start at login'), action='autostart',
                  checked=bool(autostart.get('enabled')), enabled=bool(autostart.get('supported'))),
             dict(separator=True),
             dict(label=tr('Выход', 'Quit'), action='quit')]
    return menu


def main(argv=None):
    """Start the browser GUI on resolved paths, with this process owning it.

    The interface is still the product's user interface and it is still a page
    in a browser; what this host adds is the part a page cannot be: closing the
    page leaves the background work alone, quitting stops it, a second launch
    reaches the one that is already running, and the login item exists only
    because the user turned it on.

    Every argument this host does not understand is passed on unchanged, so the
    browser and headless paths keep working exactly as before.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    # Resolve --data before taking the instance lock. Otherwise two folders
    # share one host, while its interface and journal point at different data.
    data_parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    data_parser.add_argument('--data')
    options, host_argv = data_parser.parse_known_args(argv)
    if options.data is not None:
        os.environ[DATA_ENV] = str(Path(options.data).expanduser().resolve())
    argv = host_argv
    if argv and argv[0] in ('--print-paths', '--portable', '--update-notice', '--autostart',
                            '--autostart-status', '--status', '--quit', '--migrate-preview'):
        return _host_command(argv)
    if any(token in ('-h', '--help', '--version') for token in argv):
        # `--help` and `--version` ask a question and change nothing, so they
        # must be answered whether or not the application is already running.
        # `__main__` routes `--data ... --help` here, because `--data` is one of
        # this host's own flags; without this a running instance swallowed the
        # question and answered "already running", which is a true sentence
        # about the wrong thing.  The parser prints and exits, so the lock is
        # never taken.
        from . import proxytool
        return proxytool.main(argv)
    layout = resolve_layout()
    try:
        ensure_layout(layout)
    except LayoutError as exc:
        print(exc, file=sys.stderr, flush=True)
        return 2
    os.environ.update({DATA_ENV: str(layout.data), CACHE_ENV: str(layout.cache), LOGS_ENV: str(layout.logs)})
    try:
        host = DesktopHost(layout, argv)
    except ValueError as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 2
    if not host.claim():
        return host.forward()
    try:
        deferred = host.defer_to_interface()
        if deferred >= 0:
            return deferred
        host.announce_migration()
        host.start_platform()
        passed = host.gui_arguments()
        with host.gui_handle():
            from . import gui
            result = gui.main(['--data', str(layout.data), *passed])
    finally:
        host.release()
    # Only the normal return path reaches this point, after both listeners,
    # worker shutdown and release of the instance locks.
    finish = getattr(host, '_finish_update', None)
    if finish is not None and result in (None, 0):
        return finish()
    return result


def _host_command(argv):
    from .branding import PRODUCT_VERSION
    command = argv[0]
    layout = resolve_layout()
    if command == '--print-paths':
        print(json.dumps(describe_environment(layout), ensure_ascii=False, indent=2), flush=True)
        return 0
    if command == '--portable':
        try:
            marker = write_portable_marker(portable_root())
        except OSError as exc:
            print(tr(f'Не удалось включить portable mode: {exc}', f'Cannot enable portable mode: {exc}'),
                  file=sys.stderr, flush=True)
            return 2
        print(tr(f'Portable mode включён: {marker}', f'Portable mode enabled: {marker}'), flush=True)
        return 0
    if command == '--autostart-status':
        print(json.dumps(autostart_status(layout).as_dict(), ensure_ascii=sys.platform == 'win32',
                         indent=2), flush=True)
        return 0
    if command == '--autostart':
        if len(argv) != 2 or argv[1] not in ('on', 'off', 'true', 'false'):
            print(tr('Укажите --autostart on или --autostart off.',
                     'Use --autostart on or --autostart off.'), file=sys.stderr, flush=True)
            return 2
        wanted = argv[1] in ('on', 'true')
        try:
            status = set_autostart(layout, wanted)
        except (DesktopError, OSError) as exc:
            print(str(exc), file=sys.stderr, flush=True)
            return 2
        print(json.dumps(status.as_dict(), ensure_ascii=sys.platform == 'win32', indent=2), flush=True)
        return 0
    if command == '--migrate-preview':
        sources = legacy_data_roots(layout)
        print(json.dumps(dict(sources=[str(path) for path in sources],
                              plans=[plan_migration(layout, source=path).as_dict() for path in sources]),
                         ensure_ascii=False, indent=2), flush=True)
        return 0
    if command == '--status':
        running = read_instance(layout)
        if running is None:
            print(json.dumps(dict(running=False, data=str(layout.data)), ensure_ascii=False, indent=2),
                  flush=True)
            return 1
        answer = control_request(running.control, running.token, dict(action='status'))
        answer.pop('layout', None)
        print(json.dumps(answer, ensure_ascii=False, indent=2, default=str), flush=True)
        return 0 if answer.get('ok') else 2
    if command == '--quit':
        return _quit_running(layout)
    location = os.environ.get(UPDATE_MANIFEST_ENV)
    if not location:
        print(tr(f'Укажите файл манифеста обновления или переменную {UPDATE_MANIFEST_ENV}.',
                 f'Pass an update manifest file or set {UPDATE_MANIFEST_ENV}.'), file=sys.stderr, flush=True)
        return 2
    try:
        manifest = read_manifest(location)
        notice = find_update(PRODUCT_VERSION, manifest)
        compatibility = schema_compatible(layout.data, manifest)
    except UpdateError as exc:
        print(exc, file=sys.stderr, flush=True)
        return 2
    if notice is None:
        print(json.dumps(dict(current_version=PRODUCT_VERSION, available=False,
                              compatibility=compatibility.as_dict()), ensure_ascii=False, indent=2), flush=True)
        return 0
    print(json.dumps(dict(notice=notice.as_dict(), compatibility=compatibility.as_dict()),
                     ensure_ascii=False, indent=2), flush=True)
    return 0


def _quit_running(layout, *, timeout=QUIT_WAIT_S):
    """Ask the running instance to quit, and wait until it has let go of its folder.

    The menu bar's Quit item does the same over the same channel.  Windows has
    no menu bar and the GUI executable has no console, so without this command
    the only way to stop the application there was the Task Manager.  The
    uninstaller uses it too: files a running program holds cannot be removed.
    Nothing running is not an error - the wanted state already holds.
    """
    running = read_instance(layout)
    if running is None:
        print(tr('Приложение не запущено.', 'The application is not running.'), flush=True)
        return 0
    answer = control_request(running.control, running.token, dict(action='quit', reason='command'))
    if not answer.get('bye'):
        print(tr(f'Приложение не ответило на запрос выхода: {answer.get("error") or answer}',
                 f'The application did not accept the quit request: {answer.get("error") or answer}'),
              file=sys.stderr, flush=True)
        return 2
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if read_instance(layout) is None:
            print(tr('Приложение закрыто.', 'The application has quit.'), flush=True)
            return 0
        time.sleep(0.2)
    print(tr(f'Приложение ещё не закрылось за {timeout:.0f} с.',
             f'The application has not quit within {timeout:.0f}s.'), file=sys.stderr, flush=True)
    return 2


# --------------------------------------------------------------------------
# shared file helpers
# --------------------------------------------------------------------------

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
        os.replace(handle.name, path)
    except BaseException:
        _unlink(handle.name)
        raise


def _unlink(path):
    try:
        Path(path).unlink()
    except OSError:
        pass


def _copy_tree(source, destination, database=None):
    """Copy a data folder, taking the database through the SQLite backup API.

    Copying a live WAL database file by file can produce a torn copy, so the
    main database is snapshotted by SQLite and the side files are then ignored.
    Returns the backup path, or None when nothing could be written.
    """
    source, destination = Path(source), Path(destination)
    if not source.is_dir():
        return None
    try:
        destination.mkdir(parents=True, exist_ok=True)
        for path in sorted(source.rglob('*')):
            if not path.is_file() or path.is_symlink():
                continue
            if database is not None and str(path) in {str(database) + ending
                                                      for ending in ('-wal', '-shm', '-journal')}:
                continue
            target = destination / path.relative_to(source)
            target.parent.mkdir(parents=True, exist_ok=True)
            if database is not None and path == Path(database):
                _snapshot_database(path, target)
            else:
                shutil.copy2(path, target)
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


def _restore_program(target, previous):
    if not Path(previous).is_file():
        return False
    try:
        os.replace(Path(previous), Path(target))
    except OSError:
        return False
    return True


# Last, because ``python -m proxy_workbench.desktop`` runs this file as
# ``__main__`` and every helper above has to exist before ``main`` is called.
if __name__ == '__main__':
    raise SystemExit(main())
