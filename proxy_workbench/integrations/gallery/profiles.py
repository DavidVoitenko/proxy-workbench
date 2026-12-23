"""Local gallery of check profiles: strict entries, safe import/export, offline PR check.

A gallery entry is a small JSON file (``examples/gallery/<id>.json``) that wraps one
:class:`profiles.ProfileSpec` together with what a reviewer needs to judge it.  The
gallery owns no network or database of its own. File exports create new files.
Only confirmed installs and updates write profiles into the selected database
after validation and a round trip in a throw-away synthetic database.

Two classes of entries are kept apart on purpose:

* ``demo``    - profiles for local QA.  Every target id starts with ``demo.`` and
  its probe is described inline with a host under the reserved ``.invalid`` TLD,
  so a demo profile can never point at a real machine.  The profile name starts
  with ``[demo] `` and is therefore never confused with a working profile.
* ``service`` - profiles built from the shipped service catalog
  (``servicecatalog``).  Targets are catalog preset ids pinned by preset version;
  an entry may not carry URLs of its own, so real addresses enter the gallery
  only through the reviewed catalog.

Rules enforced by the parser, not left to moderation: GET/HEAD only (no POST), no
login / account / OAuth / captcha / bypass / DPI wording or endpoints, no
credentials, no query parameter that looks like a secret, no IP literals (private
or not), no local-network host names, no URLs/e-mails in free text, no
zero-width/bidi characters, no unknown fields, canonical profile config only.
Shadowing is refused at three levels: a demo id cannot reuse a catalog preset id,
two gallery entries cannot share an id, a profile name (NFKC + casefold) or a
config digest, and two demo entries cannot define the same demo target
differently.  :func:`install` never overwrites a profile that already exists.

Integration interface (stable)
------------------------------
``load_entry(path) -> dict``             strict read of one gallery file.
``validate_entry(data, *, catalog=None) -> GalleryEntry``
``check_gallery(paths, *, catalog=None, roundtrip=True) -> CheckReport``
``to_import_document(entry) -> dict``    document accepted by ``profiles.import_profile``.
``entry_from_export(document, *, entry_id, title, summary, maintainer, catalog=None,
                    demo_probes=None) -> GalleryEntry``   (``export_profile`` -> entry)
``roundtrip(entry) -> dict``             real import + export in a temp database.
``install(store, entry, *, on_conflict='fail'|'reuse') -> profiles.ProfileRef``
``read_install_source(path_or_id) -> InstallSource``  entry + sha256 of the exact bytes.
``plan_install(db_path, source, *, on_conflict) -> dict``   read-only preview of install.
``apply_install(db_path, source, *, confirm_sha256, on_conflict) -> dict``
                                         one locked transaction, rolled back on any error.
``write_new_file(path, payload) -> Path`` exclusive create, never overwrites.
CLI: ``python -m proxy_workbench.profile_gallery check|build|export|propose|install|sync ...``.
Errors are :class:`GalleryError` with a ``code`` (``E_GALLERY_*``).
"""
from __future__ import annotations

import argparse
import contextlib
import errno
import hashlib
import ipaddress
import json
import os
import re
import shlex
import sqlite3
import stat
import sys
import tempfile
import time
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable, Mapping
from urllib.parse import parse_qsl, urlsplit

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog

__all__ = [
    'ENTRY_KIND', 'ENTRY_VERSION', 'CLASSES', 'DEMO_PREFIX', 'DEMO_TARGET_PREFIX',
    'MAX_FILE_BYTES', 'CheckReport', 'GalleryEntry', 'GalleryError',
    'InstallSource', 'apply_install', 'check_gallery', 'entry_from_export', 'install',
    'load_entry', 'plan_install', 'read_install_source', 'roundtrip',
    'to_import_document', 'validate_entry', 'write_new_file', 'main',
]

ENTRY_KIND = 'proxy-workbench/profile-gallery'
ENTRY_VERSION = 1
CLASSES = ('demo', 'service')
DEMO_PREFIX = '[demo] '
DEMO_TARGET_PREFIX = 'demo.'
DEMO_TLD = '.invalid'

MAX_FILE_BYTES = 64 * 1024
MAX_FILES = 500
MAX_TITLE = 80
MAX_SUMMARY = 300
MAX_MAINTAINER = 80
MAX_STATUSES = 8
MAX_HEADERS = 8
MAX_HEADER_VALUE = 120
MAX_URL = 300
MAX_QUERY_VALUE = 32
MAX_GALLERY_TARGETS = servicecatalog.MAX_TARGETS_PER_SELECTION

DEFAULT_GALLERY = Path(__file__).resolve().parents[2] / 'gallery'
if not DEFAULT_GALLERY.is_dir() and (DEFAULT_GALLERY.parent.parent / 'pyproject.toml').is_file():
    DEFAULT_GALLERY = DEFAULT_GALLERY.parent.parent / 'examples' / 'gallery'

E_GALLERY_IO = 'E_GALLERY_IO'
E_GALLERY_JSON = 'E_GALLERY_JSON'
E_GALLERY_SCHEMA = 'E_GALLERY_SCHEMA'
E_GALLERY_FORBIDDEN = 'E_GALLERY_FORBIDDEN'
E_GALLERY_PROFILE = 'E_GALLERY_PROFILE'
E_GALLERY_CATALOG = 'E_GALLERY_CATALOG'
E_GALLERY_SHADOW = 'E_GALLERY_SHADOW'
E_GALLERY_ROUNDTRIP = 'E_GALLERY_ROUNDTRIP'
E_GALLERY_EXISTS = 'E_GALLERY_EXISTS'
E_GALLERY_CONFIRM = 'E_GALLERY_CONFIRM'

# How long ``apply_install`` waits for another writer of the same database.
INSTALL_BUSY_TIMEOUT_MS = 5000
DESKTOP_LOCK_WAIT_S = 0.4
_SHA256 = re.compile(r'^[0-9a-f]{64}$')

_ENTRY_ID = re.compile(r'^[a-z0-9][a-z0-9-]{1,47}$')
_DEMO_TARGET = re.compile(r'^demo\.[a-z0-9][a-z0-9-]{0,40}$')
_HOST_LABEL = re.compile(r'^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$')
_IPV4_IN_TEXT = re.compile(r'(?<!\d)\d{1,3}(?:\.\d{1,3}){3}(?!\d)')
_QUERY_VALUE = re.compile(r'^[A-Za-z0-9._-]{0,%d}$' % MAX_QUERY_VALUE)

# Wording and endpoints the gallery rules forbid: account sign-in, credentials,
# captchas, protection bypass.  Matched case-insensitively against every free
# text, every demo target id and every probe URL (host, path and query).
_FORBIDDEN = re.compile(
    r'log-?in|log-?on|sign-?in|sign-?on|sign-?up|oauth|oidc|openid|saml|\bsso\b|auth(?!or)'
    r'|account|passw|passwd|\bpwd\b|token|secret|cookie|session|credential|api[-_]?key'
    r'|captcha|turnstile|bypass|unblock|circumvent|evade|evasion|\bdpi\b|stealth|obfusc'
    r'|обход|капч|логин|\bвход\b|\bвойти|авториз|аккаунт|учётн|учетн|парол|токен|разблок',
    re.IGNORECASE)
_SECRET_QUERY_KEY = re.compile(
    r'key|token|sig|secret|pass|pwd|auth|session|sid|code|credential|cookie|nonce|otp',
    re.IGNORECASE)
_LOCAL_HOST_SUFFIXES = ('.local', '.lan', '.home', '.internal', '.intranet', '.corp',
                        '.home.arpa', '.localhost', '.localdomain')

_ENTRY_FIELDS = ('kind', 'version', 'id', 'class', 'title', 'summary', 'maintainer',
                 'profile', 'probes', 'presets')
_PROFILE_FIELDS = ('name', 'digest', 'config')
_PROBE_FIELDS = ('url', 'method', 'statuses', 'headers')


class GalleryError(ValueError):
    """A gallery file or entry is refused; ``code`` is machine readable."""

    def __init__(self, code: str, message: str, *, where: str = ''):
        super().__init__(f'{where}: {message}' if where else message)
        self.code = code
        self.where = where


def _fail(code: str, message: str, where: str = '') -> GalleryError:
    return GalleryError(code, message, where=where)


# --------------------------------------------------------------------------- #
# Strict reading: no code, no duplicates, bounded size
# --------------------------------------------------------------------------- #

def _strict_json(text: str, where: str) -> Any:
    """``json.loads`` that refuses duplicate keys, NaN/Infinity and deep nesting.

    JSON is data only: no YAML tags, no pickle, no ``eval``; this is the whole
    protection against running code from a gallery file, so nothing else may
    ever be used to read one.
    """
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise _fail(E_GALLERY_JSON, f'повторяющийся ключ {key!r}', where)
            result[key] = value
        return result

    def constant(name: str) -> Any:
        raise _fail(E_GALLERY_JSON, f'значение {name} запрещено', where)

    try:
        return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)
    except GalleryError:
        raise
    except RecursionError:
        raise _fail(E_GALLERY_JSON, 'слишком глубокая вложенность', where) from None
    except ValueError as exc:
        raise _fail(E_GALLERY_JSON, f'некорректный JSON: {exc}', where) from None


def load_entry(path: Any) -> dict[str, Any]:
    """Read one gallery file: regular file, not a symlink, UTF-8, <= 64 KiB."""
    path = Path(path)
    return _parse_entry_bytes(_read_entry_bytes(path), path.name)


def _read_entry_bytes(path: Path) -> bytes:
    where = path.name
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise _fail(E_GALLERY_IO, f'файл не читается: {exc.strerror}', where) from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise _fail(E_GALLERY_IO, 'ожидается обычный файл, не ссылка и не каталог', where)
    if info.st_size > MAX_FILE_BYTES:
        raise _fail(E_GALLERY_IO, f'файл больше {MAX_FILE_BYTES} байт', where)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise _fail(E_GALLERY_IO, f'файл не читается: {exc.strerror}', where) from None
    if len(raw) > MAX_FILE_BYTES:
        raise _fail(E_GALLERY_IO, f'файл больше {MAX_FILE_BYTES} байт', where)
    return raw


def _parse_entry_bytes(raw: bytes, where: str) -> Any:
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise _fail(E_GALLERY_JSON, 'ожидается UTF-8', where) from None
    if text.startswith('﻿'):
        raise _fail(E_GALLERY_JSON, 'BOM запрещён', where)
    return _strict_json(text, where)


# --------------------------------------------------------------------------- #
# Field checks
# --------------------------------------------------------------------------- #

def _mapping(value: Any, where: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise _fail(E_GALLERY_SCHEMA, 'ожидается объект', where)
    return value


def _only(data: Mapping[str, Any], allowed: Iterable[str], where: str) -> None:
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        raise _fail(E_GALLERY_SCHEMA, f'неизвестные поля {unknown}', where)


def _invisible(text: str) -> bool:
    return any(unicodedata.category(char) in ('Cc', 'Cf', 'Co', 'Cs') for char in text)


def _free_text(value: Any, where: str, *, limit: int, allow_empty: bool = False) -> str:
    """Human text: one line, bounded, no hidden characters, no addresses, no forbidden words."""
    if not isinstance(value, str):
        raise _fail(E_GALLERY_SCHEMA, 'ожидается строка', where)
    if value != value.strip():
        raise _fail(E_GALLERY_SCHEMA, 'пробелы по краям запрещены', where)
    if not value and not allow_empty:
        raise _fail(E_GALLERY_SCHEMA, 'пустая строка', where)
    if len(value) > limit:
        raise _fail(E_GALLERY_SCHEMA, f'длиннее {limit} символов', where)
    if _invisible(value):
        raise _fail(E_GALLERY_FORBIDDEN, 'управляющие или невидимые символы запрещены', where)
    if '://' in value or '@' in value or 'www.' in value.lower():
        raise _fail(E_GALLERY_FORBIDDEN, 'адреса и e-mail в тексте запрещены', where)
    if _IPV4_IN_TEXT.search(value):
        raise _fail(E_GALLERY_FORBIDDEN, 'IP-адреса в тексте запрещены', where)
    match = _FORBIDDEN.search(value)
    if match:
        raise _fail(E_GALLERY_FORBIDDEN,
                    f'запрещённая тема {match.group(0)!r}: вход в аккаунты, учётные данные, '
                    'капчи и обход защиты в галерею не принимаются', where)
    return value


def _name_key(name: str) -> str:
    """Identity of a profile name for shadowing checks."""
    return ' '.join(unicodedata.normalize('NFKC', name).casefold().split())


def _check_host(host: str, where: str, *, demo: bool) -> None:
    if not host:
        raise _fail(E_GALLERY_FORBIDDEN, 'в адресе нет хоста', where)
    try:
        ipaddress.ip_address(host.strip('[]'))
    except ValueError:
        pass
    else:
        raise _fail(E_GALLERY_FORBIDDEN, 'IP-адрес вместо имени хоста запрещён', where)
    if _IPV4_IN_TEXT.search(host):
        raise _fail(E_GALLERY_FORBIDDEN, 'IP-адрес в имени хоста запрещён', where)
    labels = host.split('.')
    if len(labels) < 2 or not all(_HOST_LABEL.fullmatch(label) for label in labels):
        raise _fail(E_GALLERY_SCHEMA, f'некорректное имя хоста {host!r}', where)
    if demo:
        if not host.endswith(DEMO_TLD):
            raise _fail(E_GALLERY_FORBIDDEN,
                        f'демонстрационный профиль ходит только на служебные хосты *{DEMO_TLD}', where)
        return
    if host == 'localhost' or host.endswith(_LOCAL_HOST_SUFFIXES) or host.endswith(DEMO_TLD):
        raise _fail(E_GALLERY_FORBIDDEN, f'хост {host!r} не публичный', where)


def _check_url(url: Any, where: str, *, demo: bool) -> str:
    """A probe URL: http(s), no userinfo, no IP, no secret query, no forbidden endpoint."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL:
        raise _fail(E_GALLERY_SCHEMA, f'ожидается URL до {MAX_URL} символов', where)
    if _invisible(url) or any(char.isspace() for char in url):
        raise _fail(E_GALLERY_FORBIDDEN, 'пробелы и невидимые символы в URL запрещены', where)
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https'):
        raise _fail(E_GALLERY_SCHEMA, 'поддерживаются только http и https', where)
    if '@' in parts.netloc or parts.username is not None or parts.password is not None:
        raise _fail(E_GALLERY_FORBIDDEN, 'учётные данные в URL запрещены', where)
    if parts.fragment:
        raise _fail(E_GALLERY_FORBIDDEN, 'фрагмент в URL запрещён', where)
    try:
        port = parts.port
    except ValueError:
        raise _fail(E_GALLERY_SCHEMA, 'некорректный порт', where) from None
    if port is not None and not 1 <= port <= 65535:
        raise _fail(E_GALLERY_SCHEMA, 'некорректный порт', where)
    host = (parts.hostname or '').lower()
    if '[' in parts.netloc:
        raise _fail(E_GALLERY_FORBIDDEN, 'IP-адрес вместо имени хоста запрещён', where)
    _check_host(host, where, demo=demo)
    match = _FORBIDDEN.search(f'{host}{parts.path}')
    if match:
        raise _fail(E_GALLERY_FORBIDDEN,
                    f'адрес похож на вход, учётные данные, капчу или обход: {match.group(0)!r}', where)
    if parts.query:
        try:
            pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True)
        except ValueError:
            raise _fail(E_GALLERY_SCHEMA, 'некорректная строка запроса', where) from None
        for key, value in pairs:
            if _SECRET_QUERY_KEY.search(key) or _FORBIDDEN.search(key):
                raise _fail(E_GALLERY_FORBIDDEN, f'параметр запроса {key!r} похож на секрет', where)
            if not _QUERY_VALUE.fullmatch(value):
                raise _fail(E_GALLERY_FORBIDDEN,
                            f'значение параметра {key!r}: только короткие простые значения', where)
    return url


def _check_probe(raw: Any, where: str) -> dict[str, Any]:
    data = _mapping(raw, where)
    _only(data, _PROBE_FIELDS, where)
    url = _check_url(data.get('url'), f'{where}.url', demo=True)
    method = data.get('method')
    if method not in ('GET', 'HEAD'):
        raise _fail(E_GALLERY_FORBIDDEN, 'разрешены только GET и HEAD (без POST)', f'{where}.method')
    statuses = data.get('statuses')
    if (not isinstance(statuses, list) or not statuses or len(statuses) > MAX_STATUSES
            or any(type(code) is not int or not 100 <= code <= 599 for code in statuses)
            or len(set(statuses)) != len(statuses)):
        raise _fail(E_GALLERY_SCHEMA, f'ожидается до {MAX_STATUSES} разных HTTP-кодов',
                    f'{where}.statuses')
    headers = data.get('headers', {})
    if not isinstance(headers, dict) or len(headers) > MAX_HEADERS:
        raise _fail(E_GALLERY_SCHEMA, 'ожидается объект заголовков', f'{where}.headers')
    for name, value in headers.items():
        if not isinstance(name, str) or name.lower() not in servicecatalog.SAFE_PROBE_HEADERS:
            raise _fail(E_GALLERY_FORBIDDEN, f'заголовок {name!r} не из списка безопасных',
                        f'{where}.headers')
        _free_text(value, f'{where}.headers.{name}', limit=MAX_HEADER_VALUE, allow_empty=True)
    return {'url': url, 'method': method, 'statuses': list(statuses), 'headers': dict(headers)}


def _check_catalog_preset(preset: Any, where: str) -> None:
    """A service entry inherits the catalog's URLs, so they obey the gallery rules too."""
    if preset.deprecated:
        raise _fail(E_GALLERY_CATALOG, f'сервис {preset.preset_id!r} в каталоге устарел', where)
    if preset.user_owned or preset.origin == 'user':
        raise _fail(E_GALLERY_CATALOG,
                    f'сервис {preset.preset_id!r} пользовательский; в галерею идут только '
                    'сервисы штатного каталога', where)
    if preset.preset_id.startswith(DEMO_TARGET_PREFIX):
        raise _fail(E_GALLERY_SHADOW, 'сервис каталога занял пространство имён demo.*', where)
    for text in (preset.preset_id, preset.title_en, preset.title_ru):
        match = _FORBIDDEN.search(text)
        if match:
            raise _fail(E_GALLERY_FORBIDDEN,
                        f'сервис {preset.preset_id!r} относится к входу или учётным данным '
                        f'({match.group(0)!r}) и в галерею не принимается', where)
    for probe in preset.probes:
        if probe.method not in ('GET', 'HEAD'):
            raise _fail(E_GALLERY_FORBIDDEN, 'разрешены только GET и HEAD', where)
        _check_url(probe.url, f'{where}[{preset.preset_id}]', demo=False)


# --------------------------------------------------------------------------- #
# Entry
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class GalleryEntry:
    """A validated gallery entry.  ``as_dict()`` is the canonical file content."""

    entry_id: str
    entry_class: str
    title: str
    summary: str
    maintainer: str
    name: str
    spec: profiles.ProfileSpec
    probes: dict[str, dict[str, Any]] = field(default_factory=dict)
    presets: dict[str, int] = field(default_factory=dict)

    @property
    def digest(self) -> str:
        return self.spec.digest

    def as_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            'kind': ENTRY_KIND, 'version': ENTRY_VERSION, 'id': self.entry_id,
            'class': self.entry_class, 'title': self.title, 'summary': self.summary,
            'maintainer': self.maintainer,
            'profile': {'name': self.name, 'digest': self.spec.digest,
                        'config': self.spec.as_dict()},
        }
        if self.entry_class == 'demo':
            data['probes'] = {key: dict(self.probes[key]) for key in sorted(self.probes)}
        else:
            data['presets'] = {key: self.presets[key] for key in sorted(self.presets)}
        return data


def _catalog(catalog: Any) -> Any:
    return catalog if catalog is not None else servicecatalog.load_catalog()


def _check_spec(config: Any, where: str) -> profiles.ProfileSpec:
    if not isinstance(config, dict):
        raise _fail(E_GALLERY_SCHEMA, 'ожидается объект', where)
    try:
        profiles.assert_secret_free(config)
        spec = profiles.ProfileSpec.from_dict(config)
    except profiles.ProfileError as exc:
        raise _fail(E_GALLERY_PROFILE, f'{exc.code}: {exc}', where) from None
    if spec.as_dict() != config:
        raise _fail(E_GALLERY_SCHEMA,
                    'config не в канонической форме ProfileSpec.as_dict(); ожидается '
                    + json.dumps(spec.as_dict(), ensure_ascii=False, sort_keys=True), where)
    if len(spec.targets) > MAX_GALLERY_TARGETS:
        raise _fail(E_GALLERY_SCHEMA, f'больше {MAX_GALLERY_TARGETS} целей', where)
    if spec.description:
        _free_text(spec.description, f'{where}.description', limit=profiles.MAX_DESCRIPTION)
    return spec


def validate_entry(data: Any, *, catalog: Any = None, where: str = 'entry') -> GalleryEntry:
    """Strict schema check of one entry.  Returns the typed entry or raises."""
    entry = _mapping(data, where)
    _only(entry, _ENTRY_FIELDS, where)
    if entry.get('kind') != ENTRY_KIND:
        raise _fail(E_GALLERY_SCHEMA, f'kind: ожидается {ENTRY_KIND!r}', where)
    version = entry.get('version')
    if type(version) is not int or version != ENTRY_VERSION:
        raise _fail(E_GALLERY_SCHEMA, f'version: поддерживается только {ENTRY_VERSION}', where)
    entry_id = entry.get('id')
    if not isinstance(entry_id, str) or not _ENTRY_ID.fullmatch(entry_id):
        raise _fail(E_GALLERY_SCHEMA, 'id: ожидается [a-z0-9-], 2..48 символов', where)
    if _FORBIDDEN.search(entry_id):
        raise _fail(E_GALLERY_FORBIDDEN, 'id содержит запрещённую тему', where)
    entry_class = entry.get('class')
    if entry_class not in CLASSES:
        raise _fail(E_GALLERY_SCHEMA, f'class: ожидается одно из {CLASSES}', where)
    title = _free_text(entry.get('title'), f'{where}.title', limit=MAX_TITLE)
    summary = _free_text(entry.get('summary'), f'{where}.summary', limit=MAX_SUMMARY)
    maintainer = _free_text(entry.get('maintainer'), f'{where}.maintainer', limit=MAX_MAINTAINER)

    profile = _mapping(entry.get('profile'), f'{where}.profile')
    _only(profile, _PROFILE_FIELDS, f'{where}.profile')
    raw_name = profile.get('name')
    name = _free_text(raw_name, f'{where}.profile.name', limit=profiles.MAX_NAME)
    try:
        if profiles.clean_name(name) != name:
            raise _fail(E_GALLERY_SCHEMA, 'имя профиля не в чистой форме', f'{where}.profile.name')
    except profiles.ProfileError as exc:
        raise _fail(E_GALLERY_PROFILE, f'{exc.code}: {exc}', f'{where}.profile.name') from None
    spec = _check_spec(profile.get('config'), f'{where}.profile.config')
    if profile.get('digest') != spec.digest:
        raise _fail(E_GALLERY_SCHEMA, f'digest не совпадает с config; ожидается {spec.digest}',
                    f'{where}.profile.digest')

    target_ids = [target.id for target in spec.targets]
    if entry_class == 'demo':
        if not name.startswith(DEMO_PREFIX):
            raise _fail(E_GALLERY_SCHEMA, f'имя демо-профиля начинается с {DEMO_PREFIX!r}',
                        f'{where}.profile.name')
        if 'presets' in entry:
            raise _fail(E_GALLERY_SCHEMA, 'у демо-профиля нет presets', where)
        for target_id in target_ids:
            if not _DEMO_TARGET.fullmatch(target_id):
                raise _fail(E_GALLERY_SHADOW,
                            f'цель {target_id!r}: демо-цели называются demo.<имя>, '
                            'настоящие данные в демо-профиль не смешиваются', where)
            if _FORBIDDEN.search(target_id):
                raise _fail(E_GALLERY_FORBIDDEN, f'цель {target_id!r}: запрещённая тема', where)
        raw_probes = _mapping(entry.get('probes'), f'{where}.probes')
        if set(raw_probes) != set(target_ids):
            raise _fail(E_GALLERY_SCHEMA,
                        f'probes описывают ровно цели профиля: {sorted(target_ids)}', f'{where}.probes')
        probes = {key: _check_probe(raw_probes[key], f'{where}.probes.{key}') for key in raw_probes}
        known = _catalog(catalog).preset_index
        for target_id in target_ids:
            if target_id in known:
                raise _fail(E_GALLERY_SHADOW, f'демо-цель {target_id!r} затеняет сервис каталога', where)
        return GalleryEntry(entry_id, entry_class, title, summary, maintainer, name, spec, probes=probes)

    if name.casefold().startswith(DEMO_PREFIX.strip().casefold()) or '[demo]' in name.casefold():
        raise _fail(E_GALLERY_SCHEMA, 'метка [demo] только у демо-профилей', f'{where}.profile.name')
    if 'probes' in entry:
        raise _fail(E_GALLERY_FORBIDDEN,
                    'сервисный профиль не несёт своих адресов: только сервисы каталога', where)
    raw_presets = _mapping(entry.get('presets'), f'{where}.presets')
    if set(raw_presets) != set(target_ids):
        raise _fail(E_GALLERY_SCHEMA,
                    f'presets закрепляют ровно цели профиля: {sorted(target_ids)}', f'{where}.presets')
    index = _catalog(catalog).preset_index
    presets: dict[str, int] = {}
    for target_id in target_ids:
        if target_id.startswith(DEMO_TARGET_PREFIX):
            raise _fail(E_GALLERY_SHADOW, f'цель {target_id!r} из демо-пространства', where)
        preset = index.get(target_id)
        if preset is None:
            raise _fail(E_GALLERY_CATALOG,
                        f'цели {target_id!r} нет в каталоге сервисов; свои адреса в галерею не '
                        'выгружаются', where)
        _check_catalog_preset(preset, f'{where}.presets')
        pinned = raw_presets[target_id]
        if type(pinned) is not int or pinned != preset.version:
            raise _fail(E_GALLERY_CATALOG,
                        f'{target_id}: закреплена версия {pinned!r}, в каталоге {preset.version}',
                        f'{where}.presets')
        presets[target_id] = pinned
    return GalleryEntry(entry_id, entry_class, title, summary, maintainer, name, spec, presets=presets)


# --------------------------------------------------------------------------- #
# Interchange with the standard profile import/export
# --------------------------------------------------------------------------- #

def to_import_document(entry: Any) -> dict[str, Any]:
    """The document ``profiles.import_profile`` accepts, built from typed fields only."""
    if not isinstance(entry, GalleryEntry):
        entry = validate_entry(entry)
    config = entry.spec.as_dict()
    document = {
        'kind': profiles.EXPORT_KIND,
        'version': profiles.EXPORT_VERSION,
        'secrets': 'none',
        'name': entry.name,
        'digest': entry.spec.digest,
        'revisions': [{'revision': 1, 'parent_revision': None, 'created_at': None,
                       'digest': entry.spec.digest, 'config': config}],
    }
    profiles.assert_secret_free(document)
    return document


def entry_from_export(document: Any, *, entry_id: str, title: str, summary: str,
                      maintainer: str, catalog: Any = None,
                      demo_probes: Mapping[str, Any] | None = None) -> GalleryEntry:
    """Turn a ``profiles.export_profile`` document (head revision) into a gallery entry.

    The class follows from the targets: all ``demo.*`` -> ``demo`` (probe
    definitions must come from ``demo_probes``), all catalog presets ->
    ``service``.  Anything else is the user's real data and is refused.
    """
    data = _mapping(document, 'document')
    if data.get('kind') != profiles.EXPORT_KIND or data.get('version') != profiles.EXPORT_VERSION:
        raise _fail(E_GALLERY_SCHEMA, f'ожидается документ {profiles.EXPORT_KIND} '
                    f'версии {profiles.EXPORT_VERSION}', 'document')
    revisions = data.get('revisions')
    if not isinstance(revisions, list) or not revisions:
        raise _fail(E_GALLERY_SCHEMA, 'revisions: непустой список', 'document')
    try:
        profiles.assert_secret_free(data)
        head = _mapping(revisions[-1], 'document.revisions[-1]')
        spec = profiles.ProfileSpec.from_dict(head.get('config'))
    except profiles.ProfileError as exc:
        raise _fail(E_GALLERY_PROFILE, f'{exc.code}: {exc}', 'document') from None
    ids = [target.id for target in spec.targets]
    catalog = _catalog(catalog)
    demo = [item for item in ids if item.startswith(DEMO_TARGET_PREFIX)]
    entry: dict[str, Any] = {
        'kind': ENTRY_KIND, 'version': ENTRY_VERSION, 'id': entry_id,
        'title': title, 'summary': summary, 'maintainer': maintainer,
        'profile': {'name': data.get('name'), 'digest': spec.digest, 'config': spec.as_dict()},
    }
    if demo and len(demo) == len(ids):
        probes = demo_probes or {}
        missing = sorted(set(ids) - set(probes))
        if missing:
            raise _fail(E_GALLERY_SCHEMA, f'нет описаний демо-целей {missing}; укажите --gallery',
                        'document')
        entry['class'] = 'demo'
        entry['probes'] = {key: probes[key] for key in ids}
    elif not demo:
        unknown = sorted(set(ids) - set(catalog.preset_index))
        if unknown:
            raise _fail(E_GALLERY_CATALOG,
                        f'цели {unknown} не из каталога сервисов: это ваши реальные данные, '
                        'в галерею они не выгружаются', 'document')
        entry['class'] = 'service'
        entry['presets'] = {key: catalog.preset(key).version for key in ids}
    else:
        raise _fail(E_GALLERY_SHADOW, 'демо-цели и настоящие сервисы в одном профиле не смешиваются',
                    'document')
    return validate_entry(entry, catalog=catalog)


def _comparable(document: Mapping[str, Any]) -> dict[str, Any]:
    head = document['revisions'][-1]
    return {'name': document['name'], 'digest': document['digest'],
            'revision_digest': head['digest'], 'config': head['config']}


def roundtrip(entry: Any, *, catalog: Any = None) -> dict[str, Any]:
    """Prove the entry survives the real import and export unchanged.

    A fresh synthetic database is created by ``db.migrate`` in a temporary
    directory, the document goes through ``profiles.import_profile``, comes back
    through ``profiles.export_profile`` and is converted into an entry again.
    Nothing outside the temporary directory is touched.
    """
    if not isinstance(entry, GalleryEntry):
        entry = validate_entry(entry, catalog=catalog)
    document = to_import_document(entry)
    with tempfile.TemporaryDirectory(prefix='pw-gallery-') as folder:
        store = profiles.open_store(Path(folder))
        try:
            ref = profiles.import_profile(store, json.dumps(document, ensure_ascii=False),
                                          on_conflict='fail', at=0.0)
            exported = profiles.export_profile(store, ref.profile_id, at=0.0)
        finally:
            store.close()
    if _comparable(exported) != _comparable(document):
        raise _fail(E_GALLERY_ROUNDTRIP, 'импорт и экспорт изменили профиль', entry.entry_id)
    back = entry_from_export(exported, entry_id=entry.entry_id, title=entry.title,
                             summary=entry.summary, maintainer=entry.maintainer,
                             catalog=catalog, demo_probes=entry.probes)
    if back.as_dict() != entry.as_dict():
        raise _fail(E_GALLERY_ROUNDTRIP, 'запись галереи не восстановилась из экспорта',
                    entry.entry_id)
    return {'id': entry.entry_id, 'name': exported['name'], 'digest': exported['digest'],
            'profile_revision': ref.revision}


def install(store: profiles.ProfileStore, entry: Any, *, on_conflict: str = 'fail',
            catalog: Any = None) -> profiles.ProfileRef:
    """Import an entry into a store without ever replacing someone else's profile.

    ``fail`` refuses an existing name; ``reuse`` returns the existing profile only
    when its content is identical.  Renaming and overwriting are not offered.
    """
    if not isinstance(entry, GalleryEntry):
        entry = validate_entry(entry, catalog=catalog)
    _install_decision(store, entry, on_conflict)
    try:
        return profiles.import_profile(store, to_import_document(entry), on_conflict=on_conflict)
    except profiles.ProfileError as exc:
        code = E_GALLERY_SHADOW if exc.code == profiles.E_CONFLICT_NAME else E_GALLERY_PROFILE
        raise _fail(code, f'{exc.code}: {exc}') from None


def _install_decision(store: profiles.ProfileStore, entry: GalleryEntry,
                      on_conflict: str) -> tuple[str, profiles.ProfileRecord | None]:
    """What :func:`install` would do: ``('create', None)`` or ``('reuse', record)``.

    Reads only.  Every refusal :func:`install` knows is raised here, so a preview
    and the real install can never disagree about the same database state.
    """
    if on_conflict not in ('fail', 'reuse'):
        raise _fail(E_GALLERY_SHADOW, 'on_conflict: только fail или reuse')
    wanted = _name_key(entry.name)
    existing: profiles.ProfileRecord | None = None
    for record in store.list(include_archived=True):
        if _name_key(record.name) == wanted and record.name != entry.name:
            raise _fail(E_GALLERY_SHADOW,
                        f'имя {entry.name!r} совпадает с профилем {record.name!r} с точностью '
                        'до регистра или написания')
        if record.name == entry.name:
            if record.archived:
                raise _fail(E_GALLERY_SHADOW, f'профиль {record.name!r} в архиве; имя занято')
            existing = record
    if existing is None:
        return 'create', None
    if on_conflict == 'reuse' and existing.digest == entry.digest:
        return 'reuse', existing
    if on_conflict == 'reuse':
        raise _fail(E_GALLERY_SHADOW,
                    f'профиль {entry.name!r} уже есть с другим содержимым; галерея его не заменяет')
    raise _fail(E_GALLERY_SHADOW,
                f'имя профиля {entry.name!r} уже занято; галерея профиль не заменяет '
                '(--reuse подойдёт, только если содержимое совпадает)')


# --------------------------------------------------------------------------- #
# Install into an explicit Workbench database: preview first, then confirmed write
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class InstallSource:
    """A gallery entry together with the sha256 of the exact bytes it was parsed from."""

    path: Path
    sha256: str
    entry: GalleryEntry


def _entry_path(value: Any) -> Path:
    """A file path, or the id of an entry of the shipped gallery."""
    path = Path(value)
    if isinstance(value, str) and _ENTRY_ID.fullmatch(value) and not path.exists():
        return DEFAULT_GALLERY / f'{value}.json'
    return path


def read_install_source(value: Any, *, catalog: Any = None) -> InstallSource:
    """Read the file once; hash and parse the same bytes, so nothing slips in between."""
    path = _entry_path(value)
    raw = _read_entry_bytes(path)
    entry = validate_entry(_parse_entry_bytes(raw, path.name), catalog=catalog, where=path.name)
    return InstallSource(path, hashlib.sha256(raw).hexdigest(), entry)


def _workbench_db(value: Any) -> Path:
    """An existing database file, or a data folder holding one.  Never created here."""
    path = Path(value)
    if path.is_dir():
        path = path / db.DB_FILENAME
    if not path.is_file():
        raise _fail(E_GALLERY_IO, f'база Workbench не найдена: {path}; установка новую базу не создаёт')
    return path


def _plan_dict(source: InstallSource, database: Path, on_conflict: str) -> dict[str, Any]:
    entry = source.entry
    return {
        'applied': False, 'action': None, 'on_conflict': on_conflict,
        'entry': {'id': entry.entry_id, 'class': entry.entry_class, 'title': entry.title,
                  'file': str(source.path), 'sha256': source.sha256},
        'profile': {'name': entry.name, 'digest': entry.digest,
                    'targets': [target.id for target in entry.spec.targets]},
        'db': str(database), 'existing': None, 'result': None, 'error': None,
    }


def plan_install(db_path: Any, source: InstallSource, *, on_conflict: str = 'fail',
                 catalog: Any = None) -> dict[str, Any]:
    """Preview of an install: what would happen, read through a read-only connection.

    A refusal is part of the plan (``action == 'refused'`` with ``error``), so the
    reader sees why before anything is attempted.  The database is not modified.
    """
    database = _workbench_db(db_path)
    roundtrip(source.entry, catalog=catalog)
    plan = _plan_dict(source, database, on_conflict)
    conn = db.connect(database, read_only=True)
    try:
        store = profiles.ProfileStore(conn)
        try:
            action, existing = _install_decision(store, source.entry, on_conflict)
        except GalleryError as exc:
            plan['action'] = 'refused'
            plan['error'] = {'code': exc.code, 'message': str(exc)}
            return plan
    finally:
        conn.close()
    plan['action'] = action
    if existing is not None:
        plan['existing'] = existing.ref.as_dict()
    return plan


class _HeldStore(profiles.ProfileStore):
    """A store whose writes join the transaction the caller already holds.

    ``apply_install`` takes ``BEGIN IMMEDIATE`` before reading, so the conflict
    check and the insert happen under one write lock.  Without an open
    transaction a write is refused instead of silently running on its own.
    """

    @contextlib.contextmanager
    def _write(self):
        if not self.conn.in_transaction:
            raise _fail(E_GALLERY_IO, 'запись вне транзакции установки')
        yield


def apply_install(db_path: Any, source: InstallSource, *, confirm_sha256: str,
                  on_conflict: str = 'fail', catalog: Any = None) -> dict[str, Any]:
    """Install exactly the previewed content into an existing Workbench database.

    ``confirm_sha256`` must equal the sha256 shown by :func:`plan_install` for
    these very bytes; a file changed after the preview is refused.  The decision,
    the insert and a read-back of the new row run in one ``BEGIN IMMEDIATE``
    transaction; any error rolls it back, so the database is either unchanged or
    holds the verified profile.  An existing profile is never replaced.
    """
    confirm = (confirm_sha256 or '').strip().lower()
    if not _SHA256.fullmatch(confirm):
        raise _fail(E_GALLERY_CONFIRM, 'подтверждение: ожидается полный sha256 из плана (64 hex)')
    if confirm != source.sha256:
        raise _fail(E_GALLERY_CONFIRM,
                    'sha256 файла не совпадает с подтверждённым: файл изменился после просмотра '
                    'плана; посмотрите план заново', source.path.name)
    database = _workbench_db(db_path)
    entry = source.entry
    roundtrip(entry, catalog=catalog)
    plan = _plan_dict(source, database, on_conflict)
    # A file that is not a Workbench database is refused before the read-write
    # open, which would otherwise switch its journal mode.
    probe = db.connect(database, read_only=True)
    try:
        profiles.verify_schema(probe)
    finally:
        probe.close()
    conn = db.connect(database)
    try:
        conn.execute(f'PRAGMA busy_timeout={int(INSTALL_BUSY_TIMEOUT_MS)}')
        action, record, ref = _write_install(conn, entry, on_conflict, catalog)
    finally:
        conn.close()
    plan.update(applied=action == 'create', action=action,
                result={**ref.as_dict(), 'name': record.name, 'digest': record.digest})
    return plan


@dataclass
class _SyncUpdate:
    previous: GalleryEntry
    expected: str
    keep_local_as: str | None
    reviewed: profiles.ProfileRecord | None = None
    saved: profiles.ProfileRef | None = None


def _sync_decision(store, entry, update):
    if update is None:
        return _install_decision(store, entry, 'fail')
    previous = update.previous
    if previous.name != entry.name or previous.entry_class != entry.entry_class:
        raise _fail(E_GALLERY_SHADOW, 'изменилось имя или класс записи галереи')
    if update.keep_local_as is not None:
        existing = store.find(previous.name)
        if (existing is None or existing.row_id != update.expected
                or existing.digest in (previous.digest, entry.digest)
                or previous.digest == entry.digest):
            raise _fail(E_GALLERY_SHADOW, 'нужны текущая ревизия с локальными правками и обновление галереи')
        if not any(row.name == previous.name and row.spec == previous.spec
                   for row in store.history(existing.profile_id)):
            raise _fail(E_GALLERY_SHADOW, 'в истории этого профиля нет указанной исходной версии')
        # Apply the same archive and normalized-name checks as a fresh install.
        _install_decision(store, replace(previous, spec=existing.spec), 'reuse')
        _install_decision(store, replace(previous, name=update.keep_local_as), 'fail')
        return 'copy_and_update', existing
    _, existing = _install_decision(store, previous, 'reuse')
    if (existing is None or existing.row_id != update.expected
            or existing.spec.as_dict() != previous.spec.as_dict()):
        raise _fail(E_GALLERY_SHADOW, 'профиль или его ревизия не совпадают с прежней записью')
    return ('reuse' if existing.digest == entry.digest else 'update'), existing


def _write_install(conn, entry, on_conflict, catalog=None, *, before_commit=None, update=None):
    """Check for conflicts and verify the inserted row under one write lock."""
    store = _HeldStore(conn)
    conn.execute('BEGIN IMMEDIATE')
    try:
        if update is None:
            action, _ = _install_decision(store, entry, on_conflict)
            ref = install(store, entry, on_conflict=on_conflict, catalog=catalog)
        else:
            action, existing = _sync_decision(store, entry, update)
            if existing != update.reviewed:
                raise _fail(E_GALLERY_CONFIRM, 'профиль изменился после проверки плана')
            if update.keep_local_as is not None:
                saved = store.copy(existing.profile_id, revision=existing.revision, new_name=update.keep_local_as)
                copy = store.get(saved.profile_id, saved.revision)
                if (copy.name != update.keep_local_as or copy.spec != existing.spec
                        or copy.digest != existing.digest
                        or copy.parent_id != existing.row_id or copy.archived or copy.is_default):
                    raise _fail(E_GALLERY_ROUNDTRIP, 'ошибка проверки локальной копии, запись отменена')
                update.saved = saved
            ref = store.update(existing.profile_id, entry.spec, base_revision=existing.revision)
        record = store.get(ref.profile_id, ref.revision)
        if (record.name != entry.name or record.digest != entry.digest
                or record.spec.as_dict() != entry.spec.as_dict() or record.archived):
            raise _fail(E_GALLERY_ROUNDTRIP, 'профиль в базе не совпал с записью; запись отменена')
        if before_commit is not None:
            before_commit()
        conn.execute('COMMIT')
    except BaseException:
        with contextlib.suppress(sqlite3.Error):
            conn.execute('ROLLBACK')
        raise
    return action, record, ref


def _sync(args) -> dict[str, Any]:
    """Bind the plan to both Git commits, the profile revision and the database."""
    from .git import LocalGallery, RepositoryError

    if (args.update is None) != (args.from_commit is None):
        raise _fail(E_GALLERY_SCHEMA, 'для обновления нужны вместе --update и --from-commit')
    if args.keep_local_as is not None:
        if args.update is None:
            raise _fail(E_GALLERY_SCHEMA, '--keep-local-as требует --update и --from-commit')
        args.keep_local_as = profiles.clean_name(args.keep_local_as)
    try:
        repo = LocalGallery(args.repository, args.approved_commit)
        raw, old = repo.read(args.entry, args.from_commit)
    except (OSError, RepositoryError) as exc:
        raise _fail('E_GALLERY_REPOSITORY', str(exc)) from exc

    path = Path('examples/gallery') / (args.entry + '.json')

    def parse(data):
        entry = validate_entry(_parse_entry_bytes(data, path.name), where=path.name)
        if entry.entry_id != args.entry:
            raise _fail(E_GALLERY_SCHEMA, 'ID записи не совпадает с именем файла')
        return entry

    source = InstallSource(path, hashlib.sha256(raw).hexdigest(), parse(raw))
    update = _SyncUpdate(parse(old), args.update, args.keep_local_as) if old is not None else None
    database = _workbench_db(args.db).resolve()
    plan = _plan_dict(source, database, 'fail' if update is None else 'update')
    plan.update(approved_commit=args.approved_commit, from_commit=args.from_commit)
    with contextlib.closing(db.connect(database, read_only=True)) as conn:
        action, existing = _sync_decision(profiles.ProfileStore(conn), source.entry, update)
    plan['action'] = action
    if existing is not None:
        plan['existing'] = {**existing.ref.as_dict(), 'digest': existing.digest,
                            'is_default': existing.is_default}
    if update is not None:
        update.reviewed = existing
        if update.keep_local_as is not None:
            plan['local_copy'] = {'name': update.keep_local_as, 'digest': existing.digest,
                                  'source': existing.row_id, 'result': None}
    plan['profile']['config'] = source.entry.spec.as_dict()
    plan['confirm_sha256'] = hashlib.sha256(_dumps(plan).encode()).hexdigest()
    if args.confirm is None:
        return plan
    if args.confirm.lower() != plan['confirm_sha256']:
        raise _fail(E_GALLERY_CONFIRM, 'план отличается от подтверждённого, проверьте его заново')
    try:
        with contextlib.closing(db.connect(database)) as conn:
            conn.execute(f'PRAGMA busy_timeout={int(INSTALL_BUSY_TIMEOUT_MS)}')
            action, record, ref = _write_install(
                conn, source.entry, 'fail', update=update, before_commit=repo.check_main)
    except RepositoryError as exc:
        raise _fail('E_GALLERY_REPOSITORY', str(exc)) from exc
    if update is not None and update.saved is not None:
        plan['local_copy']['result'] = update.saved.as_dict()
    plan.update(applied=action != 'reuse', action=action,
                result={**ref.as_dict(), 'name': record.name, 'digest': record.digest})
    return plan


@contextlib.contextmanager
def _desktop_lock(app):
    """Wait briefly for an idle polling tick. Never retry a database operation."""
    deadline = time.monotonic() + DESKTOP_LOCK_WAIT_S
    with contextlib.ExitStack() as stack:
        while True:
            if app.running():
                raise RuntimeError('active check')
            try:
                stack.enter_context(app.data_lock())
                break
            except RuntimeError as exc:
                # maintenance.exclusive_lock wraps a failed nonblocking OS lock.
                cause = exc.__cause__
                remaining = deadline - time.monotonic()
                if (not isinstance(cause, OSError) or cause.errno not in (errno.EAGAIN, errno.EWOULDBLOCK, errno.EACCES)
                        or remaining <= 0):
                    raise
                time.sleep(min(0.025, remaining))
                if time.monotonic() >= deadline:
                    raise
        yield


@contextlib.contextmanager
def _desktop_writer(app, source):
    with _desktop_lock(app):
        if hashlib.sha256(_read_entry_bytes(source.path)).hexdigest() != source.sha256:
            raise _fail(E_GALLERY_CONFIRM, 'changed')
        # writable_connection also checks the running state under the mutex.
        with app.writable_connection() as conn:
            yield conn


def desktop(app, payload):
    """Only shipped IDs and the locally approved channel. No file or database paths."""
    if payload == {'action': 'list'}:
        items = []
        for path in _gallery_files([DEFAULT_GALLERY]):
            source = read_install_source(path)
            entry = source.entry
            if path.name != entry.entry_id + '.json':
                raise _fail(E_GALLERY_IO, 'gallery filename mismatch')
            items.append(dict(id=entry.entry_id, title=entry.title, name=entry.name,
                              summary=entry.summary, kind=entry.entry_class, sha256=source.sha256,
                              targets=[target.id for target in entry.spec.targets]))
        if getattr(app, 'data', None) is not None:
            from . import signed as signed_gallery
            shipped = {item['id'] for item in items}
            for identifier, digest, title, entry in signed_gallery.installed(app.data):
                if identifier not in shipped:
                    items.append(dict(id=identifier, title=title, name=entry.name, summary=entry.summary, signed=True,
                                      kind=entry.entry_class, sha256=digest,
                                      targets=[target.id for target in entry.spec.targets]))
        result = dict(items=items)
        if os.environ.get('PROXY_WORKBENCH_GALLERY_REPOSITORY'):
            from . import approved as community_gallery
            result['community'] = community_gallery.preview(app)
        return result
    if type(payload) is dict and payload.get('action') == 'community':
        from . import approved as community_gallery
        return community_gallery.apply(app, payload)
    if (type(payload) is not dict or set(payload) != {'action', 'id', 'sha256', 'confirm'}
            or payload['action'] != 'install' or payload['confirm'] is not True
            or type(payload['id']) is not str or not _ENTRY_ID.fullmatch(payload['id'])
            or type(payload['sha256']) is not str or not _SHA256.fullmatch(payload['sha256'])):
        raise _fail(E_GALLERY_SCHEMA, 'invalid request')
    path = DEFAULT_GALLERY / (payload['id'] + '.json')
    if re.fullmatch('signed-[0-9a-f]{32}', payload['id']) and not path.exists():
        from . import signed as signed_gallery
        return signed_gallery.import_reviewed(app, payload['id'], payload['sha256'])
    source = read_install_source(path)
    if source.entry.entry_id != payload['id'] or source.sha256 != payload['sha256']:
        raise _fail(E_GALLERY_CONFIRM, 'changed')
    roundtrip(source.entry)
    # A worker may take the writer lock between two clicks. An identical
    # installed revision can be returned from one committed read snapshot.
    # A new profile must still pass every check inside the writer transaction.
    reader = app.read_connection()
    if reader is not None:
        with contextlib.closing(reader):
            if db.read_header(reader)[0] == db.SCHEMA_VERSION:
                db.assert_current(reader)
                action, existing = _install_decision(profiles.ProfileStore(reader), source.entry, 'reuse')
                if action == 'reuse':
                    if existing.spec.as_dict() != source.entry.spec.as_dict():
                        raise _fail(E_GALLERY_ROUNDTRIP, 'profile content mismatch')
                    return dict(action='reuse', profile_id=existing.ref.profile_id,
                                revision=existing.ref.revision)
    with _desktop_writer(app, source) as conn:
        profiles.verify_schema(conn)
        action, _, ref = _write_install(conn, source.entry, 'reuse')
    return dict(action=action, profile_id=ref.profile_id, revision=ref.revision)


def _print_plan(plan: dict[str, Any], argv_entry: str) -> None:
    entry, profile = plan['entry'], plan['profile']
    print('план установки (база не изменялась)')
    print(f"  запись:   {entry['id']} [{entry['class']}] {entry['title']}")
    print(f"  файл:     {entry['file']}")
    print(f"  sha256:   {entry['sha256']}")
    print(f"  профиль:  {profile['name']!r}, digest {profile['digest'][:12]}, "
          f"целей {len(profile['targets'])}: {', '.join(profile['targets'])}")
    print(f"  база:     {plan['db']}")
    if plan['action'] == 'create':
        print('  действие: создать новый профиль (ревизия 1)')
    elif plan['action'] == 'reuse':
        existing = plan['existing']
        print(f"  действие: такой же профиль уже есть ({existing['profile_id']}@"
              f"{existing['profile_revision']}); база не изменится")
    else:
        print(f"  действие: отказ {plan['error']['code']}: {plan['error']['message']}")
        return
    command = ['python', '-m', 'proxy_workbench.profile_gallery', 'install', argv_entry,
               '--db', plan['db']]
    if plan['on_conflict'] == 'reuse':
        command.append('--reuse')
    command += ['--confirm-sha256', entry['sha256']]
    print('чтобы записать: ' + ' '.join(shlex.quote(part) for part in command))


# --------------------------------------------------------------------------- #
# Whole-gallery check (the PR gate)
# --------------------------------------------------------------------------- #

@dataclass
class CheckReport:
    ok: list[dict[str, Any]] = field(default_factory=list)
    errors: list[dict[str, str]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.errors and bool(self.ok)

    def as_dict(self) -> dict[str, Any]:
        return {'passed': self.passed, 'ok': self.ok, 'errors': self.errors}


def _gallery_files(paths: Iterable[Any]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir() and not path.is_symlink():
            files.extend(sorted(item for item in path.iterdir() if item.suffix == '.json'))
        else:
            files.append(path)
    if len(files) > MAX_FILES:
        raise _fail(E_GALLERY_IO, f'больше {MAX_FILES} файлов за одну проверку')
    return files


def check_gallery(paths: Iterable[Any], *, catalog: Any = None,
                  roundtrip_import: bool = True) -> CheckReport:
    """Validate every file, then refuse duplicates and shadowing across files."""
    catalog = _catalog(catalog)
    report = CheckReport()
    seen_ids: dict[str, str] = {}
    seen_names: dict[str, str] = {}
    seen_digests: dict[str, str] = {}
    demo_targets: dict[str, tuple[dict[str, Any], str]] = {}
    for path in _gallery_files(paths):
        where = path.name
        try:
            entry = validate_entry(load_entry(path), catalog=catalog, where=where)
            if path.name != f'{entry.entry_id}.json':
                raise _fail(E_GALLERY_SCHEMA, f'файл должен называться {entry.entry_id}.json', where)
            for key, table, what in ((entry.entry_id, seen_ids, 'id'),
                                     (_name_key(entry.name), seen_names, 'имя профиля'),
                                     (entry.digest, seen_digests, 'содержимое профиля')):
                if key in table:
                    raise _fail(E_GALLERY_SHADOW, f'{what} уже занято файлом {table[key]}', where)
            for target_id, probe in entry.probes.items():
                known = demo_targets.get(target_id)
                if known is not None and known[0] != probe:
                    raise _fail(E_GALLERY_SHADOW,
                                f'демо-цель {target_id!r} уже описана иначе в {known[1]}', where)
            result = roundtrip(entry, catalog=catalog) if roundtrip_import else {
                'id': entry.entry_id, 'name': entry.name, 'digest': entry.digest}
        except GalleryError as exc:
            report.errors.append({'file': where, 'code': exc.code, 'message': str(exc)})
            continue
        seen_ids[entry.entry_id] = where
        seen_names[_name_key(entry.name)] = where
        seen_digests[entry.digest] = where
        for target_id, probe in entry.probes.items():
            demo_targets.setdefault(target_id, (probe, where))
        report.ok.append({'file': where, 'class': entry.entry_class, **result})
    return report


def demo_probes_from(paths: Iterable[Any], *, catalog: Any = None) -> dict[str, dict[str, Any]]:
    """Demo target definitions of a checked gallery, for :func:`entry_from_export`."""
    report = check_gallery(paths, catalog=catalog, roundtrip_import=False)
    if report.errors:
        first = report.errors[0]
        raise _fail(first['code'], first['message'])
    probes: dict[str, dict[str, Any]] = {}
    for path in _gallery_files(paths):
        probes.update(validate_entry(load_entry(path), catalog=catalog).probes)
    return probes


# --------------------------------------------------------------------------- #
# Writing: one new file, never an overwrite
# --------------------------------------------------------------------------- #

def _dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False) + '\n'


def write_new_file(path: Any, payload: Any) -> Path:
    """Create ``path`` exclusively (``O_EXCL``) and write JSON; never overwrite or follow links."""
    path = Path(path)
    text = _dumps(payload)
    if len(text.encode('utf-8')) > MAX_FILE_BYTES:
        raise _fail(E_GALLERY_IO, f'результат больше {MAX_FILE_BYTES} байт', path.name)
    return _write_new_text(path, text)


def _write_new_text(path: Path, text: str) -> Path:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(path, flags, 0o644)
    except FileExistsError:
        raise _fail(E_GALLERY_EXISTS, 'файл уже существует; галерея не перезаписывает файлы',
                    path.name) from None
    except OSError as exc:
        raise _fail(E_GALLERY_IO, f'файл не создаётся: {exc.strerror}', path.name) from None
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
    except BaseException:
        try:
            path.unlink()
        except OSError:
            pass
        raise
    return path


def _propose(args) -> dict[str, Any]:
    from .git import LocalGallery, RepositoryConflict, RepositoryError

    entry, out = Path(args.entry), Path(args.out)
    if out.suffix != '.patch':
        raise _fail(E_GALLERY_SCHEMA, 'для --out укажите новый файл с расширением .patch')
    raw = _read_entry_bytes(entry)
    try:
        repo = LocalGallery(args.repository, args.approved_commit)
        patch = repo.propose(entry.name, raw, args.from_commit, replace=args.replace)
    except RepositoryConflict as exc:
        raise _fail(E_GALLERY_SHADOW, str(exc)) from exc
    except (OSError, RepositoryError) as exc:
        raise _fail('E_GALLERY_REPOSITORY', str(exc)) from exc
    _write_new_text(out, patch)
    return {
        'action': 'modified' if args.replace else 'added', 'file': entry.name,
        'sha256': hashlib.sha256(raw).hexdigest(), 'from_commit': args.from_commit,
        'approved_commit': args.approved_commit, 'patch': str(out),
        'patch_sha256': hashlib.sha256(patch.encode()).hexdigest(),
    }


def _read_export_from_db(db_path: Any, name: str) -> dict[str, Any]:
    """Head revision of a named profile, read through a read-only connection."""
    conn = db.connect(db_path, read_only=True)
    try:
        store = profiles.ProfileStore(conn)
        record = store.find(name)
        if record is None:
            raise _fail(E_GALLERY_IO, f'профиль {name!r} не найден')
        return profiles.export_profile(store, record.profile_id, at=0.0)
    finally:
        conn.close()


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.profile_gallery',
        description='Локальная галерея профилей проверки: проверка, сборка и выгрузка без сети.')
    sub = parser.add_subparsers(dest='command', required=True)

    check = sub.add_parser('check', help='строгая проверка файлов галереи и round trip через импорт')
    check.add_argument('paths', nargs='*', help=f'файлы или каталоги (по умолчанию {DEFAULT_GALLERY})')
    check.add_argument('--json', action='store_true', help='машиночитаемый отчёт')

    build = sub.add_parser('build', help='запись галереи -> новый файл для штатного импорта профиля')
    build.add_argument('entry')
    build.add_argument('--out', required=True, help='новый файл; существующий не перезаписывается')

    export = sub.add_parser('export', help='профиль -> новая запись галереи')
    source = export.add_mutually_exclusive_group(required=True)
    source.add_argument('--document', help='файл штатного экспорта профиля (export_profile)')
    source.add_argument('--db', help='база или папка данных; открывается только для чтения')
    export.add_argument('--name', help='имя профиля в базе (вместе с --db)')
    export.add_argument('--id', required=True, dest='entry_id')
    export.add_argument('--title', required=True)
    export.add_argument('--summary', required=True)
    export.add_argument('--maintainer', required=True)
    export.add_argument('--gallery', action='append', default=[],
                        help='каталог галереи с описаниями демо-целей')
    export.add_argument('--out', required=True, help='новый файл <id>.json')

    propose = sub.add_parser('propose', help='проверить заявку и создать локальный патч без публикации',
                             allow_abbrev=False)
    propose.add_argument('entry', help='новый или исправленный файл <id>.json')
    propose.add_argument('--repository', required=True, help='локальный клон галереи')
    propose.add_argument('--from-commit', required=True, help='полный SHA на момент начала правок')
    propose.add_argument('--approved-commit', required=True, help='полный SHA одобренной main сейчас')
    propose.add_argument('--replace', action='store_true', help='предложить изменение существующей записи')
    propose.add_argument('--out', required=True, help='новый файл .patch для модератора')
    propose.add_argument('--json', action='store_true', help='машиночитаемая сводка')

    setup = sub.add_parser('install', help='запись галереи -> профиль в указанной базе; '
                           'без --confirm-sha256 только план')
    setup.add_argument('entry', help='файл записи или id записи штатной галереи')
    setup.add_argument('--db', required=True,
                       help='существующая база или папка данных Workbench')
    setup.add_argument('--reuse', action='store_true',
                       help='такой же профиль уже есть: использовать его вместо отказа')
    setup.add_argument('--confirm-sha256', metavar='SHA256', dest='confirm',
                       help='записать: sha256 файла из плана; без флага база не меняется')
    setup.add_argument('--json', action='store_true', help='машиночитаемый план или итог')
    sync = sub.add_parser('sync', help='установить или обновить профиль из одобренной локальной main')
    sync.add_argument('entry', help='ID записи галереи')
    sync.add_argument('--repository', required=True, help='корень локального клона галереи')
    sync.add_argument('--approved-commit', required=True, help='полный SHA одобренного коммита main')
    sync.add_argument('--db', required=True, help='существующая база или папка данных Workbench')
    sync.add_argument('--update', metavar='ID@REV', help='ID и ревизия ранее установленного профиля')
    sync.add_argument('--from-commit', help='полный SHA ранее установленного коммита')
    sync.add_argument('--keep-local-as', metavar='NAME',
                      help='сохранить текущие локальные правки в новом профиле перед обновлением')
    sync.add_argument('--confirm-sha256', dest='confirm', help='для записи укажите confirm_sha256 из плана')
    sync.add_argument('--json', action='store_true', help='машиночитаемый план или итог')
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == 'check':
            report = check_gallery(args.paths or [DEFAULT_GALLERY])
            if args.json:
                print(json.dumps(report.as_dict(), ensure_ascii=False, indent=2))
            else:
                for item in report.ok:
                    print(f"OK   {item['file']} [{item['class']}] {item['digest'][:12]}")
                for item in report.errors:
                    print(f"FAIL {item['code']} {item['message']}")
                print(f'итог: {len(report.ok)} ok, {len(report.errors)} ошибок')
            return 0 if report.passed else 1
        if args.command == 'build':
            entry = validate_entry(load_entry(args.entry), where=Path(args.entry).name)
            roundtrip(entry)
            written = write_new_file(args.out, to_import_document(entry))
            print(f'записан {written} ({entry.name}, {entry.digest[:12]})')
            return 0
        if args.command == 'export':
            if args.db:
                if not args.name:
                    raise _fail(E_GALLERY_SCHEMA, '--db требует --name')
                document = _read_export_from_db(args.db, args.name)
            else:
                document = load_entry(args.document)
            probes = demo_probes_from(args.gallery) if args.gallery else None
            entry = entry_from_export(document, entry_id=args.entry_id, title=args.title,
                                      summary=args.summary, maintainer=args.maintainer,
                                      demo_probes=probes)
            if Path(args.out).name != f'{entry.entry_id}.json':
                raise _fail(E_GALLERY_SCHEMA, f'--out должен называться {entry.entry_id}.json')
            roundtrip(entry)
            written = write_new_file(args.out, entry.as_dict())
            print(f'записан {written} [{entry.entry_class}] {entry.digest[:12]}')
            return 0
        if args.command == 'propose':
            report = _propose(args)
            if args.json:
                print(_dumps(report), end='')
            else:
                print(f"{report['action']} {report['file']} — SHA-256 {report['sha256']}")
                print(f"База заявки {report['approved_commit']}")
                print(f"Патч {report['patch']} — SHA-256 {report['patch_sha256']}")
            return 0
        if args.command == 'sync':
            plan = _sync(args)
            if args.json:
                print(_dumps(plan), end='')
            else:
                print(f"{plan['action']} {plan['profile']['name']!r} — {plan['db']}")
                print(f"main {plan['approved_commit']}, SHA-256 файла {plan['entry']['sha256']}")
                if 'local_copy' in plan:
                    saved = plan['local_copy']
                    print(f"Локальная копия {saved['source']} → {saved['name']!r}, digest {saved['digest']}")
                    if saved['result']:
                        print(f"ID копии {saved['result']['profile_id']}@{saved['result']['profile_revision']}")
                if plan['result']:
                    ref = plan['result']
                    print(f"Профиль {ref['profile_id']}@{ref['profile_revision']}")
                else:
                    if plan['existing']:
                        print(f"Текущий профиль {args.update}, по умолчанию {plan['existing']['is_default']}")
                    print(_dumps(plan['profile']['config']), end='')
                    print(f"Для записи повторите команду с --confirm-sha256 {plan['confirm_sha256']}")
            return 0
        if args.command == 'install':
            on_conflict = 'reuse' if args.reuse else 'fail'
            source = read_install_source(args.entry)
            if args.confirm is None:
                plan = plan_install(args.db, source, on_conflict=on_conflict)
                if args.json:
                    print(json.dumps(plan, ensure_ascii=False, indent=2))
                else:
                    _print_plan(plan, args.entry)
                return 2 if plan['action'] == 'refused' else 0
            result = apply_install(args.db, source, confirm_sha256=args.confirm,
                                   on_conflict=on_conflict)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                done = result['result']
                where = f"{done['profile_id']}@{done['profile_revision']}"
                if result['action'] == 'create':
                    print(f"установлен профиль {done['name']!r} ({where}), digest {done['digest'][:12]}")
                else:
                    print(f"такой же профиль {done['name']!r} уже есть ({where}); база не изменена")
            return 0
    except (GalleryError, profiles.ProfileError, servicecatalog.CatalogError, db.DbError) as exc:
        code = getattr(exc, 'code', 'E_GALLERY')
        print(f'ошибка {code}: {exc}', file=sys.stderr)
        return 2
    except sqlite3.Error as exc:
        print(f'ошибка {E_GALLERY_IO}: база недоступна или занята ({exc}); изменения отменены',
              file=sys.stderr)
        return 2
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
