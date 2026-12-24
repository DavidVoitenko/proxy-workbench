"""Desktop artifact metadata, compatibility, local file updates and signature checks.

The isolated file API here never installs a package. Signed installer handoffs
and first launch recovery are handled by the desktop_updates modules.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

from .profile import DesktopError, Layout, _backup_path, _unlink, sha256_file
from proxy_workbench.base.held import patiently
from proxy_workbench.base.i18n import tr

UPDATE_MANIFEST_ENV = 'PROXY_WORKBENCH_UPDATE_MANIFEST'
# Mirrors db.SCHEMA_VERSION.  The real number is read from db at run time; this
# value is only the fallback for a tree where the storage layer is absent, and
# tests/desktop/test_desktop_signing.py fails when the two disagree.
FALLBACK_SCHEMA_VERSION = 21
UPDATE_STATE_NAME = 'update-state.json'
INSTALL_DIRECTORY = '.desktop-install'
FIRST_LAUNCH = 'first-launch'


class UpdateError(DesktopError):
    """An update was refused before anything was changed."""


# --------------------------------------------------------------------------
# updates
# --------------------------------------------------------------------------

_VERSION_PART = re.compile(r'(\d+|[A-Za-z]+)')


def _update_fields(items):
    fields = dict(items)
    if len(fields) != len(items):
        raise UpdateError('Duplicate key in update metadata.')
    return fields


def first_launch_pending(data):
    """Old receipts remain advisory. A failed lookup is not evidence of absence."""
    try:
        folder = data / INSTALL_DIRECTORY
        from proxy_workbench.base.local_files import _real_directory
        if not _real_directory(folder.lstat()):
            return True
        (folder / FIRST_LAUNCH).lstat()
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True
    return True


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
        from proxy_workbench.base.storage import db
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
        from proxy_workbench.base.storage import db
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


def verify_artifact(path, manifest, *, platform=None, runner=None, finder=None):
    """Check a downloaded file against the manifest before anything is replaced.

    ``ok`` requires a matching digest.  A signature is reported only when a
    real check ran: a missing tool or a missing identity means ``signed=False``
    with a reason, never ``True`` by assumption.
    """
    from . import host as desktop

    path = Path(path)
    manifest = read_manifest(manifest)
    platform = desktop.sys.platform if platform is None else platform
    if path.is_symlink() or not path.is_file() or not path.stat().st_size:
        return Verification(False, path, '', False, False, SignatureInfo(False, reason=tr(
            'файла нет', 'the file is missing')), tr('файла нет', 'the file is missing'))
    size = path.stat().st_size
    digest = sha256_file(path)
    digest_matches = digest.lower() == manifest.sha256.lower()
    size_matches = manifest.size is None or int(manifest.size) == size
    signature = (desktop.signature_of(path.absolute(), platform=platform, runner=runner, finder=finder)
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
    from .host import _copy_tree, _write_json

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
        patiently(lambda: os.replace(staged, plan.target))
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
            patiently(lambda: os.replace(current, aside))
            try:
                patiently(lambda: os.replace(restored, current))
                patiently(lambda: os.replace(previous, plan.target))
            except OSError:
                if current.exists():
                    patiently(lambda: os.replace(current, restored))
                patiently(lambda: os.replace(aside, current))
                raise
    except (OSError, ValueError, sqlite3.Error, UpdateError) as exc:
        return UpdateResult(False, plan, backup=plan.backup, errors=(str(exc),))
    return UpdateResult(False, plan, backup=plan.backup, rolled_back=True)


def _restore_program(target, previous):
    if not Path(previous).is_file():
        return False
    try:
        patiently(lambda: os.replace(Path(previous), Path(target)))
    except OSError:
        return False
    return True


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
    from . import host as desktop

    platform = desktop.sys.platform if platform is None else platform
    if platform == 'darwin':
        if not desktop._which('codesign', finder):
            return SigningStatus('darwin', 'codesign', False, reason=tr(
                'codesign не найден: нужен Xcode Command Line Tools',
                'codesign is missing: install the Xcode Command Line Tools'))
        environ = os.environ if environ is None else environ
        keychain = environ.get('MACOS_BUILD_KEYCHAIN')
        done = desktop._run(['security', 'find-identity', '-v', '-p', 'codesigning',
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
        if not desktop._which('signtool', finder):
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
    from . import host as desktop

    environ = os.environ if environ is None else environ
    platform = desktop.sys.platform if platform is None else platform
    if platform != 'darwin':
        return NotarizationStatus(platform, '', False, reason=tr(
            'нотаризация описана только для macOS', 'notarization is described for macOS only'))
    if not desktop._which('xcrun', finder):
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
    from . import host as desktop

    path = Path(path)
    platform = desktop.sys.platform if platform is None else platform
    if not path.exists():
        return SignatureInfo(False, reason=tr('файла нет', 'the file is missing'))
    if platform == 'darwin':
        if not desktop._which('codesign', finder):
            return SignatureInfo(False, kind='unknown', reason=tr(
                'codesign недоступен: подпись не проверена',
                'codesign is unavailable: the signature was not verified'))
        display = desktop._run(['codesign', '--display', '--verbose=4', str(path)], runner)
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
        if desktop._run(['codesign', '--verify', '--strict', '--verbose=2', '-R', requirement,
                         *(['--deep'] if path.suffix.lower() == '.app' else []), str(path)], runner) is None:
            return SignatureInfo(False, authority=authority, kind='unverified', reason=tr(
                'подпись есть, но не проходит проверку', 'a signature is present but does not verify'))
        return SignatureInfo(True, authority=authority, kind='codesign',
                             reason=tr('подпись проверена', 'the signature verified'))
    if platform == 'win32':
        if not desktop._which('signtool', finder):
            return SignatureInfo(False, kind='unknown', reason=tr(
                'signtool недоступен: подпись не проверена',
                'signtool is unavailable: the signature was not verified'))
        done = desktop._run(['signtool', 'verify', '/pa', str(path)], runner)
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
