"""Offline verification and atomic multi-entry import of local profile gallery bundles.

Covers H35 and 10.4 without executing code, opening gateways, running network
checks or bypassing locks:

* inputs are explicit local UTF-8 JSON files (single gallery entries or strict
  JSON arrays of embedded gallery entry objects — never ZIP archives, never
  embedded filesystem paths or external URLs);
* every entry passes strict screening (no external links, executable code,
  private keys, passwords/tokens, account sign-in or captcha) plus
  ``profile_gallery.validate_entry`` and ``profile_gallery.roundtrip``;
* duplicates and shadowing are rejected both across the bundle and against the
  target store (including NFKC/casefold lookalike names and archived profiles);
* ``plan`` / ``install`` (without ``--confirm-sha256``) only preview and compute
  a confirmation SHA-256 bound to the exact bundle content, target database,
  conflict policy and current local database revision;
* ``install --confirm-sha256`` writes all entries in one ``BEGIN IMMEDIATE``
  transaction (through ``profile_gallery.install`` and ``profiles.import_profile``)
  or rolls back everything on any conflict, verification mismatch or error.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import os
import re
import sqlite3
import stat
import sys
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

from proxy_workbench.base.storage import backup_guard, db
from . import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog

BUNDLE_KIND = 'proxy-workbench/profile-gallery-bundle'
BUNDLE_VERSION = 1
MAX_BUNDLE_ENTRIES = 64
MAX_BUNDLE_BYTES = 1024 * 1024
MAX_ENTRY_BYTES = profile_gallery.MAX_FILE_BYTES
INSTALL_BUSY_TIMEOUT_MS = profile_gallery.INSTALL_BUSY_TIMEOUT_MS

E_GALLERY_IO = profile_gallery.E_GALLERY_IO
E_GALLERY_JSON = profile_gallery.E_GALLERY_JSON
E_GALLERY_SCHEMA = profile_gallery.E_GALLERY_SCHEMA
E_GALLERY_FORBIDDEN = profile_gallery.E_GALLERY_FORBIDDEN
E_GALLERY_PROFILE = profile_gallery.E_GALLERY_PROFILE
E_GALLERY_CATALOG = profile_gallery.E_GALLERY_CATALOG
E_GALLERY_SHADOW = profile_gallery.E_GALLERY_SHADOW
E_GALLERY_ROUNDTRIP = profile_gallery.E_GALLERY_ROUNDTRIP
E_GALLERY_CONFIRM = profile_gallery.E_GALLERY_CONFIRM

__all__ = [
    'BUNDLE_KIND', 'BUNDLE_VERSION', 'MAX_BUNDLE_ENTRIES', 'MAX_BUNDLE_BYTES',
    'MAX_ENTRY_BYTES', 'INSTALL_BUSY_TIMEOUT_MS', 'EMPTY_STORE_REVISION',
    'E_GALLERY_IO', 'E_GALLERY_JSON', 'E_GALLERY_SCHEMA', 'E_GALLERY_FORBIDDEN',
    'E_GALLERY_PROFILE', 'E_GALLERY_CATALOG', 'E_GALLERY_SHADOW',
    'E_GALLERY_ROUNDTRIP', 'E_GALLERY_CONFIRM',
    'BundleError', 'BundleFile', 'BundleItem', 'BundleSource',
    'read_bundle', 'check_bundle', 'store_revision', 'compute_confirm_sha256',
    'plan_bundle', 'apply_bundle', 'desktop', '_parser', 'main',
]

_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_ARCHIVE_SUFFIXES = frozenset({
    '.zip', '.jar', '.whl', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.7z', '.rar',
})
_SCRIPT_SUFFIXES = frozenset({
    '.py', '.pyc', '.pyo', '.sh', '.bash', '.zsh', '.ps1', '.bat', '.cmd',
    '.js', '.mjs', '.cjs', '.exe', '.dll', '.so', '.dylib',
})
_BINARY_PREFIXES = (
    (b'PK\x03\x04', 'ZIP-архив запрещён'),
    (b'PK\x05\x06', 'ZIP-архив запрещён'),
    (b'PK\x07\x08', 'ZIP-архив запрещён'),
    (b'\x1f\x8b', 'сжатый архив (gzip) запрещён'),
    (b'BZh', 'сжатый архив (bzip2) запрещён'),
    (b'\xfd7zXZ\x00', 'сжатый архив (xz) запрещён'),
    (b'7z\xbc\xaf\x27\x1c', 'архив 7z запрещён'),
    (b'#!', 'исполняемый скрипт (#!) запрещён'),
    (b'\x7fELF', 'исполняемый файл запрещён'),
    (b'MZ', 'исполняемый файл запрещён'),
    (b'\xfe\xed\xfa\xce', 'исполняемый файл запрещён'),
    (b'\xce\xfa\xed\xfe', 'исполняемый файл запрещён'),
    (b'\xfe\xed\xfa\xcf', 'исполняемый файл запрещён'),
    (b'\xcf\xfa\xed\xfe', 'исполняемый файл запрещён'),
    (b'\xca\xfe\xba\xbe', 'исполняемый файл запрещён'),
)

_FORBIDDEN_KEYS = frozenset({
    'path', 'file', 'files', 'include', 'source_path', 'ref', '$ref',
    'script', 'code', 'exec', 'command', 'plugin', 'hook',
    'private_key', 'privatekey', 'password', 'passwd', 'secret',
    'token', 'api_key', 'apikey', 'cookie', 'credentials', 'authorization',
    'urls', 'href', 'link', 'webhook', 'endpoint',
})

_PRIVATE_KEY_RE = re.compile(
    r'-----BEGIN\b|PRIVATE\s+KEY|\bssh-(?:rsa|ed25519)\b|\becdsa-sha2-'
    r'|\bprivate[-_ ]?key\b|приватн\w*\s+ключ|закрыт\w*\s+ключ|секретн\w*\s+ключ',
    re.IGNORECASE,
)
_EXEC_CODE_RE = re.compile(
    r'#!|<script\b|javascript:|vbscript:|data:text/|file://|file:/'
    r'|\beval\s*\(|\bexec\s*\(|__import__|\bsubprocess\b|\bos\.system\b'
    r'|\bpowershell\b|\bcmd\.exe\b|\bbash\s+-c\b|\bsh\s+-c\b',
    re.IGNORECASE,
)
_CAPTCHA_RE = re.compile(
    r'recaptcha|hcaptcha|altcha|cf-turnstile|challenge-platform',
    re.IGNORECASE,
)


class BundleError(profile_gallery.GalleryError):
    """Refusal while reading, verifying or installing a gallery bundle."""


def _fail(code: str, message: str, where: str = '') -> BundleError:
    return BundleError(code, message, where=where)


def _name_key(name: str) -> str:
    return ' '.join(unicodedata.normalize('NFKC', name).casefold().split())


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode('utf-8')).hexdigest()


# --------------------------------------------------------------------------- #
# Strict local reading & security screening (JSON data only, no code, no zip)
# --------------------------------------------------------------------------- #

def _check_local_path(raw: Any, *, where: str = 'path') -> Path:
    if isinstance(raw, Path):
        text = os.fspath(raw)
    elif isinstance(raw, str):
        text = raw
    else:
        raise _fail(E_GALLERY_SCHEMA, 'ожидается локальный путь к файлу', where)
    if not text or '\x00' in text:
        raise _fail(E_GALLERY_SCHEMA, 'некорректный локальный путь', where)
    if '://' in text or text.startswith(('//', '\\\\')):
        raise _fail(E_GALLERY_FORBIDDEN, 'внешние ссылки и сетевые пути запрещены', where)
    path = Path(text)
    suffixes = {part.lower() for part in path.suffixes}
    if suffixes & _ARCHIVE_SUFFIXES:
        raise _fail(E_GALLERY_FORBIDDEN, 'архивы (включая ZIP) не принимаются; только JSON', path.name or where)
    if suffixes & _SCRIPT_SUFFIXES:
        raise _fail(E_GALLERY_FORBIDDEN, 'исполняемые файлы и скрипты запрещены; только JSON', path.name or where)
    return path


def _read_local_bytes(path: Path, *, max_bytes: int) -> tuple[bytes, os.stat_result]:
    where = path.name or str(path)
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise _fail(E_GALLERY_IO, f'файл не читается: {exc.strerror}', where) from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise _fail(E_GALLERY_IO, 'ожидается обычный локальный файл, не ссылка и не каталог', where)
    if info.st_size > max_bytes:
        raise _fail(E_GALLERY_IO, f'файл больше {max_bytes} байт', where)
    flags = (os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
             | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0))
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as handle:
            finfo = os.fstat(handle.fileno())
            if not stat.S_ISREG(finfo.st_mode) or not os.path.samestat(info, finfo):
                raise _fail(E_GALLERY_IO, 'файл изменился или оказался ссылкой при открытии', where)
            raw = handle.read(max_bytes + 1)
    except BundleError:
        raise
    except OSError as exc:
        raise _fail(E_GALLERY_IO, f'файл не читается: {exc.strerror}', where) from None
    if len(raw) > max_bytes:
        raise _fail(E_GALLERY_IO, f'файл больше {max_bytes} байт', where)
    return raw, info


def _screen_bytes(raw: bytes, where: str) -> None:
    for prefix, reason in _BINARY_PREFIXES:
        if raw.startswith(prefix):
            raise _fail(E_GALLERY_FORBIDDEN, reason, where)
    if len(raw) >= 263 and raw[257:262] == b'ustar':
        raise _fail(E_GALLERY_FORBIDDEN, 'архив TAR запрещён', where)


def _strict_json(raw: bytes, where: str) -> Any:
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise _fail(E_GALLERY_JSON, 'ожидается UTF-8 JSON', where) from None
    if text.startswith('\ufeff'):
        raise _fail(E_GALLERY_JSON, 'BOM запрещён', where)

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise _fail(E_GALLERY_JSON, 'повторяющийся ключ JSON', where)
            result[key] = value
        return result

    def constant(name: str) -> Any:
        raise _fail(E_GALLERY_JSON, f'значение {name} запрещено', where)

    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except BundleError:
        raise
    except RecursionError:
        raise _fail(E_GALLERY_JSON, 'слишком глубокая вложенность', where) from None
    except ValueError as exc:
        raise _fail(E_GALLERY_JSON, f'некорректный JSON: {exc}', where) from None


def _is_demo_probe_url(raw_item: dict[str, Any], key_path: tuple[str, ...]) -> bool:
    return (raw_item.get('class') == 'demo'
            and len(key_path) == 3
            and key_path[0] == 'probes'
            and key_path[2] == 'url')


_SHORT_BASIC = re.compile(r'\bBasic\s+([A-Za-z0-9+/]{2,11}={0,2})(?![A-Za-z0-9+/=])', re.I)


def _embedded_auth(text: str) -> bool:
    if re.search(r'\bBearer\s+\S', text, re.I):
        return True
    # The shared backup guard deliberately ignores short, ordinary words.
    # Also recognise a short encoded user:password without rejecting "Basic demo".
    for match in _SHORT_BASIC.finditer(text):
        try:
            if b':' in base64.b64decode(match[1] + '=' * (-len(match[1]) % 4), validate=True):
                return True
        except ValueError:
            continue
    return False


def _screen_string(value: str, where: str, *, allow_demo_url: bool) -> None:
    try:
        credential = backup_guard.contains_credential(value, extra_check=_embedded_auth)
    except (RecursionError, ValueError):
        raise _fail(E_GALLERY_JSON, 'не удалось безопасно проверить строку', where) from None
    if credential:
        raise _fail(E_GALLERY_FORBIDDEN, 'учётные данные в пакете запрещены', where)
    match = _PRIVATE_KEY_RE.search(value)
    if match:
        raise _fail(E_GALLERY_FORBIDDEN, f'приватные ключи запрещены ({match.group(0)!r})', where)
    match = _EXEC_CODE_RE.search(value)
    if match:
        raise _fail(E_GALLERY_FORBIDDEN, f'исполняемый код и активные схемы запрещены ({match.group(0)!r})', where)
    match = _CAPTCHA_RE.search(value)
    if match:
        raise _fail(E_GALLERY_FORBIDDEN, f'капча и проверки доступа запрещены ({match.group(0)!r})', where)
    if not allow_demo_url:
        lower = value.lower()
        if '://' in value or 'www.' in lower or lower.startswith(('http:', 'https:', 'ftp:')):
            raise _fail(E_GALLERY_FORBIDDEN, 'внешние ссылки в содержимом пакета запрещены', where)


def _screen_raw_entry(raw_item: Any, where: str) -> None:
    if isinstance(raw_item, str):
        raise _fail(E_GALLERY_FORBIDDEN,
                    'элемент пакета должен быть JSON-объектом записи, не путём и не ссылкой', where)
    if not isinstance(raw_item, dict):
        raise _fail(E_GALLERY_SCHEMA, 'ожидается JSON-объект записи галереи', where)
    # json.loads accepts unpaired surrogate escapes and exponents that
    # overflow to infinity. Reject both before passing values to the CLI.
    try:
        encoded = json.dumps(raw_item, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    except (ValueError, RecursionError):
        raise _fail(E_GALLERY_JSON, 'запись не представима в строгом UTF-8 JSON', where) from None
    if len(encoded) > MAX_ENTRY_BYTES:
        raise _fail(E_GALLERY_IO, f'запись больше {MAX_ENTRY_BYTES} байт', where)

    def walk(node: Any, key_path: tuple[str, ...]) -> None:
        if len(key_path) > 32:
            raise _fail(E_GALLERY_JSON, 'слишком глубокая вложенность', where)
        node_where = where if not key_path else f"{where}.{'.'.join(key_path)}"
        if isinstance(node, dict):
            for key, value in node.items():
                _screen_string(key, node_where, allow_demo_url=False)
                low = key.lower()
                child_path = (*key_path, key)
                if low == 'url' and not _is_demo_probe_url(raw_item, child_path):
                    raise _fail(E_GALLERY_FORBIDDEN, 'внешние ссылки (url) в пакете запрещены',
                                f'{node_where}.{key}')
                if low in _FORBIDDEN_KEYS:
                    raise _fail(E_GALLERY_FORBIDDEN, f'поле {key!r} в пакете запрещено',
                                f'{node_where}.{key}')
                walk(value, child_path)
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, (*key_path, f'[{idx}]'))
        elif isinstance(node, str):
            _screen_string(node, node_where, allow_demo_url=_is_demo_probe_url(raw_item, key_path))

    walk(raw_item, ())
    try:
        profiles.assert_secret_free(raw_item)
    except profiles.ProfileError as exc:
        code = E_GALLERY_FORBIDDEN if exc.code == profiles.E_SECRET_IN_PROFILE else E_GALLERY_PROFILE
        raise _fail(code, 'недопустимые поля или учётные данные в записи', where) from None


# --------------------------------------------------------------------------- #
# Bundle model & reading
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class BundleFile:
    """Metadata of one verified local JSON file contributing to a bundle."""

    path: Path
    sha256: str
    format: str
    item_count: int


@dataclass(frozen=True)
class BundleItem:
    """One validated gallery entry inside an ordered bundle."""

    index: int
    origin_file: Path
    origin_index: int | None
    origin_label: str
    entry: profile_gallery.GalleryEntry
    entry_sha256: str


@dataclass(frozen=True)
class BundleSource:
    """Complete verified bundle content and its deterministic content hash."""

    files: tuple[BundleFile, ...]
    items: tuple[BundleItem, ...]
    content_sha256: str


def _compute_content_sha256(files: Sequence[BundleFile], items: Sequence[BundleItem]) -> str:
    payload = {
        'kind': 'proxy-workbench/gallery-bundle-content/v1',
        'files': [{'format': item.format, 'sha256': item.sha256, 'item_count': item.item_count}
                  for item in files],
        'items': [{'id': item.entry.entry_id, 'class': item.entry.entry_class,
                   'name': item.entry.name, 'digest': item.entry.digest,
                   'entry_sha256': item.entry_sha256}
                  for item in items],
    }
    return _canonical_sha256(payload)


def read_bundle(paths: Iterable[Any] = (), *, bundle_files: Iterable[Any] = (),
                catalog: Any = None) -> BundleSource:
    """Read, screen and validate one or more local gallery JSON files or JSON-array bundles."""
    specs: list[tuple[Any, bool]] = [(item, False) for item in paths]
    specs.extend((item, True) for item in bundle_files)
    if not specs:
        raise _fail(E_GALLERY_SCHEMA, 'укажите хотя бы один локальный JSON-файл или --bundle')

    resolved_catalog = catalog if catalog is not None else servicecatalog.load_catalog()
    seen_file_ids: dict[tuple[int, int], str] = {}

    def inputs():
        for raw_path, must_be_array in specs:
            path = _check_local_path(raw_path)
            where = path.name or str(path)
            raw_bytes, info = _read_local_bytes(path, max_bytes=MAX_BUNDLE_BYTES)
            file_key = (info.st_dev, info.st_ino)
            if file_key in seen_file_ids:
                raise _fail(E_GALLERY_SHADOW, f'файл уже указан ранее ({seen_file_ids[file_key]})', where)
            seen_file_ids[file_key] = where
            yield path, must_be_array, raw_bytes

    return _parse_bundle(inputs(), resolved_catalog)


def _parse_bundle(inputs, resolved_catalog) -> BundleSource:
    """Share the exact same screening and identity rules with in-memory uploads."""
    seen_ids: dict[str, str] = {}
    seen_names: dict[str, str] = {}
    seen_digests: dict[str, str] = {}
    demo_targets: dict[str, tuple[dict[str, Any], str]] = {}

    files: list[BundleFile] = []
    items: list[BundleItem] = []

    for path, must_be_array, raw_bytes in inputs:
        where = path.name or str(path)
        _screen_bytes(raw_bytes, where)
        parsed = _strict_json(raw_bytes, where)
        if isinstance(parsed, list):
            if not parsed:
                raise _fail(E_GALLERY_SCHEMA, 'пакет пуст; ожидается хотя бы одна запись', where)
            if len(parsed) > MAX_BUNDLE_ENTRIES:
                raise _fail(E_GALLERY_IO, f'в пакете больше {MAX_BUNDLE_ENTRIES} записей', where)
            fmt = 'bundle-array'
            raw_entries: list[tuple[int | None, Any]] = [(idx, obj) for idx, obj in enumerate(parsed)]
        elif isinstance(parsed, dict):
            if must_be_array:
                raise _fail(E_GALLERY_SCHEMA, '--bundle ожидает строгий JSON-массив записей галереи', where)
            if len(raw_bytes) > MAX_ENTRY_BYTES:
                raise _fail(E_GALLERY_IO, f'файл записи больше {MAX_ENTRY_BYTES} байт', where)
            fmt = 'gallery-entry'
            raw_entries = [(None, parsed)]
        else:
            raise _fail(E_GALLERY_SCHEMA, 'ожидается JSON-объект записи или JSON-массив пакета', where)

        file_sha = hashlib.sha256(raw_bytes).hexdigest()
        files.append(BundleFile(path=path, sha256=file_sha, format=fmt, item_count=len(raw_entries)))

        for origin_idx, raw_item in raw_entries:
            if len(items) >= MAX_BUNDLE_ENTRIES:
                raise _fail(E_GALLERY_IO, f'в пакете суммарно больше {MAX_BUNDLE_ENTRIES} записей', where)
            label = where if origin_idx is None else f'{where}[{origin_idx}]'
            _screen_raw_entry(raw_item, label)
            entry = profile_gallery.validate_entry(raw_item, catalog=resolved_catalog, where=label)
            for key, table, what in (
                (entry.entry_id, seen_ids, 'id'),
                (_name_key(entry.name), seen_names, 'имя профиля'),
                (entry.digest, seen_digests, 'содержимое профиля'),
            ):
                if key in table:
                    raise _fail(E_GALLERY_SHADOW, f'{what} дублируется в пакете (уже в {table[key]})', label)
            for target_id, probe in entry.probes.items():
                known = demo_targets.get(target_id)
                if known is not None and known[0] != probe:
                    raise _fail(E_GALLERY_SHADOW,
                                f'демо-цель {target_id!r} уже описана иначе в {known[1]}', label)
            seen_ids[entry.entry_id] = label
            seen_names[_name_key(entry.name)] = label
            seen_digests[entry.digest] = label
            for target_id, probe in entry.probes.items():
                demo_targets.setdefault(target_id, (probe, label))

            items.append(BundleItem(
                index=len(items),
                origin_file=path,
                origin_index=origin_idx,
                origin_label=label,
                entry=entry,
                entry_sha256=_canonical_sha256(entry.as_dict()),
            ))

    content_sha256 = _compute_content_sha256(files, items)
    return BundleSource(files=tuple(files), items=tuple(items), content_sha256=content_sha256)


# --------------------------------------------------------------------------- #
# Target database, local revision binding & atomic multi-entry transaction
# --------------------------------------------------------------------------- #

def _workbench_db(value: Any) -> Path:
    path = _check_local_path(value, where='db')
    where = '--db'
    try:
        info = os.lstat(path)
    except OSError:
        raise _fail(E_GALLERY_IO, 'база Workbench не найдена. Укажите существующую базу', where) from None
    if stat.S_ISLNK(info.st_mode):
        raise _fail(E_GALLERY_IO, 'символическая ссылка на базу или папку данных запрещена', where)
    if stat.S_ISDIR(info.st_mode):
        path = path / db.DB_FILENAME
        try:
            info = os.lstat(path)
        except OSError:
            raise _fail(E_GALLERY_IO,
                        'в выбранной папке не найдена база Workbench', where) from None
        if stat.S_ISLNK(info.st_mode):
            raise _fail(E_GALLERY_IO, 'символическая ссылка на базу запрещена', where)
    if not stat.S_ISREG(info.st_mode):
        raise _fail(E_GALLERY_IO, 'ожидается обычный файл базы Workbench', where)
    try:
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise _fail(E_GALLERY_IO, 'не удалось определить путь базы Workbench') from None


def _database_target(conn: sqlite3.Connection) -> str:
    """Use the actual open SQLite main file, never a path supplied by the caller."""
    filename = next((row[2] for row in conn.execute('PRAGMA database_list') if row[1] == 'main'), None)
    if filename:
        try:
            return str(Path(filename).resolve(strict=True))
        except (OSError, RuntimeError):
            pass
    raise _fail(E_GALLERY_IO, 'не удалось определить открытую базу Workbench')


def _verify_workbench_db(conn: sqlite3.Connection) -> int:
    profiles.verify_schema(conn)
    user_version, application_id = db.read_header(conn)
    if application_id not in (0, db.APPLICATION_ID):
        raise db.DbForeignError(db.E_FOREIGN_DB, 'application_id принадлежит другому приложению')
    if user_version > db.SCHEMA_VERSION:
        raise db.DbVersionError(db.E_VERSION_AHEAD,
                                f'база версии {user_version} новее поддерживаемой {db.SCHEMA_VERSION}')
    return user_version


def _hash_store_state(schema_version: int, rows: Sequence[Sequence[Any]]) -> str:
    return _canonical_sha256({
        'kind': 'proxy-workbench/profiles-store-revision/v1',
        'schema_version': schema_version,
        'rows': [list(row) for row in rows],
    })


EMPTY_STORE_REVISION = _hash_store_state(db.SCHEMA_VERSION, ())


def store_revision(conn: sqlite3.Connection) -> tuple[str, int, int]:
    """Deterministic digest of the ``profiles`` table state plus (profile_count, row_count)."""
    schema_version = _verify_workbench_db(conn)
    rows = conn.execute(
        f"SELECT {', '.join(profiles.CONTRACT_COLUMNS)} "
        'FROM profiles ORDER BY id ASC, revision ASC'
    ).fetchall()
    rev_sha256 = _hash_store_state(schema_version, rows)
    profile_count = len(profiles.ProfileStore(conn, verify=False).list(include_archived=True))
    return rev_sha256, profile_count, len(rows)


def compute_confirm_sha256(
    source: BundleSource,
    *,
    conn: sqlite3.Connection,
    local_revision: str,
    storage_mode: str,
    on_conflict: str,
    planned_actions: Sequence[str],
) -> str:
    """Bind the plan to the actual database, bundle, conflict policy and local revision."""
    if storage_mode not in ('db', 'temp'):
        raise _fail(E_GALLERY_SCHEMA, 'storage_mode: ожидается db или temp')
    if on_conflict not in ('fail', 'reuse'):
        raise _fail(E_GALLERY_SHADOW, 'on_conflict: только fail или reuse')
    if len(planned_actions) != len(source.items):
        raise _fail(E_GALLERY_SCHEMA, 'число запланированных действий не совпадает с числом записей')
    return _plan_digest(source, _database_target(conn) if storage_mode == 'db' else 'temp',
                        local_revision, storage_mode, on_conflict, planned_actions)


def _plan_digest(source, target, local_revision, storage_mode, on_conflict, planned_actions):
    return _canonical_sha256({
        'kind': 'proxy-workbench/gallery-bundle-confirm/v2',
        'target': target,
        'content_sha256': source.content_sha256,
        'local_revision': local_revision,
        'storage': storage_mode,
        'on_conflict': on_conflict,
        'items': [
            {
                'id': item.entry.entry_id,
                'name': item.entry.name,
                'digest': item.entry.digest,
                'entry_sha256': item.entry_sha256,
                'action': action,
            }
            for item, action in zip(source.items, planned_actions)
        ],
    })


def _decide_item(store: profiles.ProfileStore, entry: profile_gallery.GalleryEntry,
                 on_conflict: str) -> tuple[str, profiles.ProfileRecord | None]:
    if on_conflict not in ('fail', 'reuse'):
        raise _fail(E_GALLERY_SHADOW, 'on_conflict: только fail или reuse')
    wanted = _name_key(entry.name)
    existing: profiles.ProfileRecord | None = None
    for record in store.list(include_archived=True):
        if _name_key(record.name) == wanted and record.name != entry.name:
            raise _fail(E_GALLERY_SHADOW,
                        f'имя {entry.name!r} совпадает с существующим профилем '
                        'с точностью до регистра или написания')
        if record.name == entry.name:
            if record.archived:
                raise _fail(E_GALLERY_SHADOW, f'профиль {record.name!r} в архиве; имя занято')
            existing = record
    if existing is None:
        return 'create', None
    if (on_conflict == 'reuse'
            and existing.digest == entry.digest
            and existing.spec.as_dict() == entry.spec.as_dict()):
        return 'reuse', existing
    if on_conflict == 'reuse':
        raise _fail(E_GALLERY_SHADOW,
                    f'профиль {entry.name!r} уже есть с другим содержимым; пакет его не заменяет')
    raise _fail(E_GALLERY_SHADOW,
                f'имя профиля {entry.name!r} уже занято; пакет профиль не заменяет '
                '(--reuse подойдёт, только если содержимое совпадает)')


class _HeldStore(profiles.ProfileStore):
    """ProfileStore participating in the caller's ``BEGIN IMMEDIATE`` transaction."""

    @contextlib.contextmanager
    def _write(self):
        if not self.conn.in_transaction:
            raise _fail(E_GALLERY_IO, 'запись вне транзакции установки пакета')
        yield


def _roundtrip_all(source: BundleSource, *, catalog: Any = None) -> list[dict[str, Any]]:
    return [profile_gallery.roundtrip(item.entry, catalog=catalog) for item in source.items]


def _item_summary(item: BundleItem, action: str | None = None, *,
                  existing: profiles.ProfileRecord | None = None,
                  result: dict[str, Any] | None = None,
                  error: dict[str, str] | None = None) -> dict[str, Any]:
    return {
        'index': item.index,
        'origin': item.origin_label,
        'file': item.origin_file.name,
        'origin_index': item.origin_index,
        'entry': {
            'id': item.entry.entry_id,
            'class': item.entry.entry_class,
            'title': item.entry.title,
            'entry_sha256': item.entry_sha256,
        },
        'profile': {
            'name': item.entry.name,
            'digest': item.entry.digest,
            'targets': [target.id for target in item.entry.spec.targets],
        },
        'action': action,
        'existing': existing.ref.as_dict() if existing is not None else None,
        'result': result,
        'error': error,
    }


def _file_summary(bf: BundleFile) -> dict[str, Any]:
    return {
        'file': bf.path.name,
        'sha256': bf.sha256,
        'format': bf.format,
        'item_count': bf.item_count,
    }


def _evaluate_plan(conn: sqlite3.Connection, source: BundleSource, *,
                   storage_mode: str, on_conflict: str) -> tuple[str, int, int, list[dict[str, Any]], str | None]:
    local_rev, profile_count, row_count = store_revision(conn)
    store = profiles.ProfileStore(conn, verify=False)
    planned_items: list[dict[str, Any]] = []
    has_refusal = False
    for item in source.items:
        try:
            action, existing = _decide_item(store, item.entry, on_conflict)
        except profile_gallery.GalleryError as exc:
            has_refusal = True
            planned_items.append(_item_summary(
                item, 'refused', error={'code': exc.code, 'message': str(exc)},
            ))
        else:
            planned_items.append(_item_summary(item, action, existing=existing))
    confirm = None if has_refusal else compute_confirm_sha256(
        source, conn=conn, local_revision=local_rev, storage_mode=storage_mode,
        on_conflict=on_conflict, planned_actions=[item['action'] for item in planned_items],
    )
    return local_rev, profile_count, row_count, planned_items, confirm


def _write_bundle(
    conn: sqlite3.Connection,
    source: BundleSource,
    *,
    confirm: str,
    storage_mode: str,
    on_conflict: str,
    catalog: Any = None,
) -> tuple[str, str, list[dict[str, Any]]]:
    store = _HeldStore(conn, verify=False)
    conn.execute('BEGIN IMMEDIATE')
    try:
        local_rev, _, _ = store_revision(conn)
        decisions: list[tuple[str, profiles.ProfileRecord | None]] = []
        for item in source.items:
            decisions.append(_decide_item(store, item.entry, on_conflict))
        expected = compute_confirm_sha256(
            source,
            conn=conn,
            local_revision=local_rev,
            storage_mode=storage_mode,
            on_conflict=on_conflict,
            planned_actions=[action for action, _ in decisions],
        )
        if confirm != expected:
            raise _fail(
                E_GALLERY_CONFIRM,
                'подтверждение не соответствует пакету, выбранной базе или её состоянию. Постройте план заново',
            )
        applied_items: list[dict[str, Any]] = []
        for item, (action, existing) in zip(source.items, decisions):
            ref = profile_gallery.install(store, item.entry, on_conflict=on_conflict, catalog=catalog)
            record = store.get(ref.profile_id, ref.revision)
            if (record.name != item.entry.name
                    or record.digest != item.entry.digest
                    or record.spec.as_dict() != item.entry.spec.as_dict()
                    or record.archived):
                raise _fail(E_GALLERY_ROUNDTRIP,
                            'профиль в базе не совпал с записью; установка пакета отменена',
                            item.origin_label)
            applied_items.append(_item_summary(
                item,
                action,
                existing=existing,
                result={**ref.as_dict(), 'name': record.name, 'digest': record.digest},
            ))
        new_rev, _, _ = store_revision(conn)
        conn.execute('COMMIT')
    except BaseException:
        with contextlib.suppress(sqlite3.Error):
            conn.execute('ROLLBACK')
        raise
    return local_rev, new_rev, applied_items


def check_bundle(
    paths: Iterable[Any] = (),
    *,
    bundle_files: Iterable[Any] = (),
    catalog: Any = None,
    roundtrip_import: bool = True,
) -> dict[str, Any]:
    """Validate bundle files and run real offline round-trip + atomic temp-store verification."""
    resolved_catalog = catalog if catalog is not None else servicecatalog.load_catalog()
    source = read_bundle(paths, bundle_files=bundle_files, catalog=resolved_catalog)
    rt_results: list[dict[str, Any]] = []
    if roundtrip_import:
        rt_results = _roundtrip_all(source, catalog=resolved_catalog)
        with tempfile.TemporaryDirectory(prefix='pw-gallery-bundle-check-') as folder:
            db.migrate(Path(folder))
            conn = db.connect(Path(folder))
            try:
                conn.execute(f'PRAGMA busy_timeout={int(INSTALL_BUSY_TIMEOUT_MS)}')
                confirm = compute_confirm_sha256(
                    source,
                    conn=conn,
                    local_revision=EMPTY_STORE_REVISION,
                    storage_mode='temp',
                    on_conflict='fail',
                    planned_actions=['create'] * len(source.items),
                )
                _, _, applied_items = _write_bundle(
                    conn,
                    source,
                    confirm=confirm,
                    storage_mode='temp',
                    on_conflict='fail',
                    catalog=resolved_catalog,
                )
                store = profiles.ProfileStore(conn, verify=False)
                for item, applied in zip(source.items, applied_items):
                    exported = profiles.export_profile(store, applied['result']['profile_id'], at=0.0)
                    expected_doc = profile_gallery.to_import_document(item.entry)
                    if exported['revisions'][-1]['config'] != expected_doc['revisions'][-1]['config']:
                        raise _fail(E_GALLERY_ROUNDTRIP, 'экспорт из пакета не совпал с исходной записью',
                                    item.origin_label)
            finally:
                conn.close()
    return {
        'passed': True,
        'kind': BUNDLE_KIND,
        'version': BUNDLE_VERSION,
        'content_sha256': source.content_sha256,
        'count': len(source.items),
        'roundtrip': bool(roundtrip_import),
        'files': [_file_summary(bf) for bf in source.files],
        'items': [
            {
                'index': item.index,
                'origin': item.origin_label,
                'id': item.entry.entry_id,
                'class': item.entry.entry_class,
                'name': item.entry.name,
                'digest': item.entry.digest,
                'entry_sha256': item.entry_sha256,
                'targets': [target.id for target in item.entry.spec.targets],
                'roundtrip': rt_results[item.index] if rt_results else None,
            }
            for item in source.items
        ],
    }


def _validate_target_args(db_path: Any, temp: bool, on_conflict: str) -> str:
    if (db_path is not None) == bool(temp):
        raise _fail(E_GALLERY_SCHEMA, 'укажите ровно одно хранилище: --db или --temp')
    if on_conflict not in ('fail', 'reuse'):
        raise _fail(E_GALLERY_SHADOW, 'on_conflict: только fail или reuse')
    return 'temp' if temp else 'db'


def plan_bundle(
    source: BundleSource,
    *,
    db_path: Any = None,
    temp: bool = False,
    on_conflict: str = 'fail',
    catalog: Any = None,
) -> dict[str, Any]:
    """Read-only installation plan with explicit item list and confirmation checksum."""
    storage_mode = _validate_target_args(db_path, temp, on_conflict)
    resolved_catalog = catalog if catalog is not None else servicecatalog.load_catalog()
    _roundtrip_all(source, catalog=resolved_catalog)

    if storage_mode == 'temp':
        with tempfile.TemporaryDirectory(prefix='pw-gallery-bundle-plan-') as folder:
            db.migrate(Path(folder))
            conn = db.connect(Path(folder), read_only=True)
            try:
                local_rev, profile_count, row_count, planned_items, confirm_sha256 = _evaluate_plan(
                    conn, source, storage_mode=storage_mode, on_conflict=on_conflict,
                )
            finally:
                conn.close()
        target_desc: dict[str, Any] = {'mode': 'temp', 'db': None, 'ephemeral': True}
    else:
        database = _workbench_db(db_path)
        conn = db.connect(database, read_only=True)
        try:
            local_rev, profile_count, row_count, planned_items, confirm_sha256 = _evaluate_plan(
                conn, source, storage_mode=storage_mode, on_conflict=on_conflict,
            )
        finally:
            conn.close()
        target_desc = {'mode': 'db', 'db': None, 'ephemeral': False}

    has_refusal = confirm_sha256 is None
    return {
        'applied': False,
        'status': 'refused' if has_refusal else 'ready',
        'can_apply': not has_refusal,
        'kind': BUNDLE_KIND,
        'version': BUNDLE_VERSION,
        'on_conflict': on_conflict,
        'content_sha256': source.content_sha256,
        'local_revision': local_rev,
        'store_counts': {'profiles': profile_count, 'revisions': row_count},
        'confirm_sha256': confirm_sha256,
        'storage': target_desc,
        'files': [_file_summary(bf) for bf in source.files],
        'items': planned_items,
    }


def apply_bundle(
    source: BundleSource,
    *,
    confirm_sha256: str,
    db_path: Any = None,
    temp: bool = False,
    on_conflict: str = 'fail',
    catalog: Any = None,
) -> dict[str, Any]:
    """Atomically install the planned bundle after verifying content + local revision checksum."""
    storage_mode = _validate_target_args(db_path, temp, on_conflict)
    confirm = (confirm_sha256 or '').strip().lower() if isinstance(confirm_sha256, str) else ''
    if not _SHA256_RE.fullmatch(confirm):
        raise _fail(E_GALLERY_CONFIRM, 'подтверждение: ожидается полный sha256 из плана (64 hex)')

    resolved_catalog = catalog if catalog is not None else servicecatalog.load_catalog()
    _roundtrip_all(source, catalog=resolved_catalog)

    if storage_mode == 'temp':
        with tempfile.TemporaryDirectory(prefix='pw-gallery-bundle-temp-') as folder:
            db.migrate(Path(folder))
            conn = db.connect(Path(folder))
            try:
                conn.execute(f'PRAGMA busy_timeout={int(INSTALL_BUSY_TIMEOUT_MS)}')
                before_rev, after_rev, applied_items = _write_bundle(
                    conn,
                    source,
                    confirm=confirm,
                    storage_mode='temp',
                    on_conflict=on_conflict,
                    catalog=resolved_catalog,
                )
            finally:
                conn.close()
        created_count = sum(1 for item in applied_items if item['action'] == 'create')
        reused_count = sum(1 for item in applied_items if item['action'] == 'reuse')
        return {
            'applied': created_count > 0,
            'status': 'applied',
            'kind': BUNDLE_KIND,
            'version': BUNDLE_VERSION,
            'on_conflict': on_conflict,
            'content_sha256': source.content_sha256,
            'confirm_sha256': confirm,
            'local_revision_before': before_rev,
            'local_revision_after': after_rev,
            'created': created_count,
            'reused': reused_count,
            'storage': {'mode': 'temp', 'db': None, 'ephemeral': True, 'cleaned_up': True},
            'files': [_file_summary(bf) for bf in source.files],
            'items': applied_items,
        }

    database = _workbench_db(db_path)
    # Read-only pre-check before opening read-write so foreign DBs, wrong
    # confirmations or visible conflicts never touch the database or WAL.
    probe = db.connect(database, read_only=True)
    try:
        *_, expected = _evaluate_plan(
            probe, source, storage_mode=storage_mode, on_conflict=on_conflict,
        )
    finally:
        probe.close()

    if confirm != expected:
        raise _fail(
            E_GALLERY_CONFIRM,
            'подтверждение не соответствует пакету, выбранной базе или её состоянию. Постройте план заново',
        )

    conn = db.connect(database)
    try:
        conn.execute(f'PRAGMA busy_timeout={int(INSTALL_BUSY_TIMEOUT_MS)}')
        before_rev, after_rev, applied_items = _write_bundle(
            conn,
            source,
            confirm=confirm,
            storage_mode='db',
            on_conflict=on_conflict,
            catalog=resolved_catalog,
        )
    finally:
        conn.close()

    created_count = sum(1 for item in applied_items if item['action'] == 'create')
    reused_count = sum(1 for item in applied_items if item['action'] == 'reuse')
    return {
        'applied': created_count > 0,
        'status': 'applied',
        'kind': BUNDLE_KIND,
        'version': BUNDLE_VERSION,
        'on_conflict': on_conflict,
        'content_sha256': source.content_sha256,
        'confirm_sha256': confirm,
        'local_revision_before': before_rev,
        'local_revision_after': after_rev,
        'created': created_count,
        'reused': reused_count,
        'storage': {'mode': 'db', 'db': None, 'ephemeral': False},
        'files': [_file_summary(bf) for bf in source.files],
        'items': applied_items,
    }


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _print_plan(plan: dict[str, Any]) -> None:
    storage = plan['storage']
    where = 'временное хранилище (удаляется после проверки)' if storage['ephemeral'] else 'указанная база Workbench'
    print('план установки пакета (база не изменялась)')
    print(f"  хранилище: {where}")
    print(f"  состав:    {len(plan['items'])} записей, content_sha256 {plan['content_sha256']}")
    print(f"  ревизия:   {plan['local_revision']} "
          f"(профилей: {plan['store_counts']['profiles']}, строк: {plan['store_counts']['revisions']})")
    for item in plan['items']:
        entry = item['entry']
        profile = item['profile']
        targets = ', '.join(profile['targets'])
        print(f"  [{item['index'] + 1}] {entry['id']} [{entry['class']}] -> "
              f"{profile['name']!r} ({profile['digest'][:12]}, целей: {targets})")
        if item['action'] == 'create':
            print('      действие: создать новый профиль (ревизия 1)')
        elif item['action'] == 'reuse':
            existing = item['existing']
            print(f"      действие: такой же профиль уже есть ({existing['profile_id']}@"
                  f"{existing['profile_revision']}); будет использован повторно")
        else:
            err = item['error']
            print(f"      действие: отказ {err['code']}: {err['message']}")
    if not plan['can_apply']:
        print('итог: установка пакета отклонена целиком (атомарно); база не изменялась')
        return
    print(f"  подтверждение: {plan['confirm_sha256']}")
    print(f"Для установки выполните install с теми же аргументами и --confirm-sha256 {plan['confirm_sha256']}")


def _desktop_plan(app, source):
    """Preview without creating the user's database on a first install."""
    target = Path(app.data) / db.DB_FILENAME
    if target.is_symlink():
        raise _fail(E_GALLERY_IO, 'invalid database')
    reader = app.read_connection()
    if reader is None:
        if target.exists():
            raise _fail(E_GALLERY_IO, 'invalid database')
        actions = ['create'] * len(source.items)
        digest = _plan_digest(source, str(target.resolve()), EMPTY_STORE_REVISION, 'db', 'reuse', actions)
        return actions, digest
    with contextlib.closing(reader):
        db.assert_current(reader)
        *_, planned, digest = _evaluate_plan(reader, source, storage_mode='db', on_conflict='reuse')
    return [item['action'] for item in planned], digest


def desktop(app, payload):
    """Preview or install one embedded, bounded JSON array on the authenticated desktop."""
    if type(payload) is not dict or payload.get('action') not in ('plan', 'install'):
        raise _fail(E_GALLERY_SCHEMA, 'invalid request')
    installing = payload['action'] == 'install'
    keys = {'action', 'content'}
    if installing:
        keys.update(('confirm', 'confirm_sha256'))
        if (payload.get('confirm') is not True or type(payload.get('confirm_sha256')) is not str
                or not _SHA256_RE.fullmatch(payload['confirm_sha256'])):
            raise _fail(E_GALLERY_CONFIRM, 'confirmation required')
    encoded = payload.get('content')
    if (payload.keys() != keys or type(encoded) is not str
            or not 0 < len(encoded) <= 4 * ((MAX_BUNDLE_BYTES + 2) // 3)):
        raise _fail(E_GALLERY_SCHEMA, 'invalid request')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise _fail(E_GALLERY_JSON, 'invalid bundle') from None
    if len(raw) > MAX_BUNDLE_BYTES or base64.b64encode(raw).decode('ascii') != encoded:
        raise _fail(E_GALLERY_SCHEMA, 'invalid bundle')
    catalog = servicecatalog.load_catalog()
    # No upload path, file name, database or conflict mode comes from the client.
    source = _parse_bundle([(Path('bundle.json'), True, raw)], catalog)
    _roundtrip_all(source, catalog=catalog)
    actions, digest = _desktop_plan(app, source)
    if not installing:
        return dict(can_apply=digest is not None, confirm_sha256=digest, sha256=source.files[0].sha256,
                    created=actions.count('create'), reused=actions.count('reuse'),
                    items=[dict(action=action, entry=item.entry.as_dict(),
                                targets=[target.id for target in item.entry.spec.targets])
                           for item, action in zip(source.items, actions, strict=True)])
    if digest is None:
        raise _fail(E_GALLERY_SHADOW, 'conflict')
    if payload['confirm_sha256'] != digest:
        raise _fail(E_GALLERY_CONFIRM, 'changed')
    with profile_gallery._desktop_lock(app):
        if (Path(app.data) / db.DB_FILENAME).is_symlink():
            raise _fail(E_GALLERY_IO, 'invalid database')
        with app.writable_connection() as conn:
            conn.execute(f'PRAGMA busy_timeout={int(INSTALL_BUSY_TIMEOUT_MS)}')
            _, _, applied = _write_bundle(conn, source, confirm=digest, storage_mode='db',
                                           on_conflict='reuse', catalog=catalog)
    return dict(created=sum(item['action'] == 'create' for item in applied),
                reused=sum(item['action'] == 'reuse' for item in applied),
                profile_ids=[item['result']['profile_id'] for item in applied])


def _parser() -> argparse.ArgumentParser:
    from . import signed as signed_gallery
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.gallery_bundle',
        allow_abbrev=False,
        description='Пакеты локальной галереи профилей: проверка, план и атомарный импорт без сети и кода.',
    )
    sub = parser.add_subparsers(dest='command', required=True)
    signed_gallery.arguments(sub)

    check = sub.add_parser('check', allow_abbrev=False,
                           help='строгая проверка набора файлов или JSON-массивов пакета')
    check.add_argument('inputs', nargs='*', help='локальные JSON-файлы записей или пакетов')
    check.add_argument('--bundle', action='append', default=[], metavar='FILE',
                       help='локальный JSON-файл со строгим массивом записей галереи')
    check.add_argument('--json', action='store_true', help='машиночитаемый отчёт')

    for name, help_text in (
        ('plan', 'явный список, план и контрольная сумма подтверждения без записи'),
        ('install', 'план (без --confirm-sha256) или атомарная установка пакета'),
    ):
        cmd = sub.add_parser(name, allow_abbrev=False, help=help_text)
        cmd.add_argument('inputs', nargs='*', help='локальные JSON-файлы записей или пакетов')
        cmd.add_argument('--bundle', action='append', default=[], metavar='FILE',
                           help='локальный JSON-файл со строгим массивом записей галереи')
        target = cmd.add_mutually_exclusive_group(required=True)
        target.add_argument('--db', help='существующая база или папка данных Workbench')
        target.add_argument('--temp', action='store_true',
                            help='временное изолированное хранилище Workbench')
        cmd.add_argument('--reuse', action='store_true',
                         help='повторно использовать профиль при полном совпадении имени и содержимого')
        if name == 'install':
            cmd.add_argument('--confirm-sha256', metavar='SHA256', dest='confirm',
                             help='подтверждение состава и локальной ревизии; без флага только план')
        cmd.add_argument('--json', action='store_true', help='машиночитаемый вывод')

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command not in ('check', 'plan', 'install'):
        from . import signed as signed_gallery
        return signed_gallery.command(args)
    try:
        if args.command == 'check':
            report = check_bundle(args.inputs, bundle_files=args.bundle)
            if args.json:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            else:
                for item in report['items']:
                    print(f"OK   {item['origin']} -> {item['id']} [{item['class']}] {item['digest'][:12]}")
                print(f"итог: {report['count']} ok, content_sha256={report['content_sha256']}")
            return 0

        source = read_bundle(args.inputs, bundle_files=args.bundle)
        on_conflict = 'reuse' if args.reuse else 'fail'
        db_path = None if args.temp else args.db

        if args.command == 'plan' or args.confirm is None:
            plan = plan_bundle(source, db_path=db_path, temp=args.temp, on_conflict=on_conflict)
            if args.json:
                print(json.dumps(plan, ensure_ascii=False, indent=2))
            else:
                _print_plan(plan)
            return 0 if plan['can_apply'] else 2

        result = apply_bundle(
            source,
            confirm_sha256=args.confirm,
            db_path=db_path,
            temp=args.temp,
            on_conflict=on_conflict,
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            where = 'временном хранилище' if result['storage']['ephemeral'] else 'указанной базе Workbench'
            print(f"пакет установлен в {where}: создано {result['created']}, "
                  f"повторно использовано {result['reused']}, "
                  f"ревизия {result['local_revision_after'][:12]}")
        return 0
    except (profile_gallery.GalleryError, profiles.ProfileError, servicecatalog.CatalogError, db.DbError) as exc:
        code = getattr(exc, 'code', 'E_GALLERY')
        if args.command == 'check' and getattr(args, 'json', False):
            print(json.dumps({'passed': False, 'error': {'code': code, 'message': str(exc)}},
                             ensure_ascii=False, indent=2))
            return 1
        print(f'ошибка {code}: {exc}', file=sys.stderr)
        return 1 if args.command == 'check' else 2
    except sqlite3.Error as exc:
        print(f'ошибка {E_GALLERY_IO}: база недоступна или занята ({exc}); изменения отменены',
              file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
