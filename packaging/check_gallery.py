"""Offline PR moderation and catalog validator for profile gallery proposals (H35).

Runs using Python standard library + repository modules only (no third-party
dependencies, no network access, no arbitrary code execution from PR inputs).

Exit codes:
  0  - every inspected proposal is valid and free of collisions
  1  - moderation rejected one or more files, collisions, symlinks, or invalid entries
  2  - invalid CLI usage, missing input path, invalid --base, or offline guard trip
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
from itertools import islice
import os
from pathlib import Path
import re
import socket
import stat
import sys
import tempfile
import threading
from typing import Any, Iterable, Mapping, Sequence
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.base.storage import db  # noqa: E402
from proxy_workbench.integrations.gallery import bundle as gallery_bundle, profiles as profile_gallery  # noqa: E402
from proxy_workbench.proxies.checks import profiles, service_catalog as servicecatalog  # noqa: E402

REPORT_KIND = 'proxy-workbench/gallery-review'
REPORT_VERSION = 1

_DEFAULT_PORTS = {'http': 80, 'https': 443}

_LOCAL_FILE_REF_RE = re.compile(
    r'file://|file:/'
    r'|\.\.[/\\]'
    r'|(?:^|[\s"\'=(])~[/\\]'
    r'|(?<![A-Za-z0-9_+.-])[A-Za-z]:(?:\\|/(?!/))'
    r'|\\\\[^\s\\]+\\'
    r'|\blocalhost\b'
    r'|(?<![0-9a-fA-F:])::1(?![0-9a-fA-F:])'
    r'|\.(?:local|lan|home|internal|intranet|corp|home\.arpa|localdomain)\b',
    re.IGNORECASE,
)
_UNIX_PATH_RE = re.compile(
    r'(?<![A-Za-z0-9:/._-])/(?:etc|usr|var|tmp|home|users|volumes|proc|sys|dev|opt|bin|sbin|root|private|library|system)(?:/|$)',
    re.IGNORECASE,
)
_PROTECTED_TARGET_RE = re.compile(
    r'\bpaywall\b|\bwaf\b|cloudflare[-_ ]?challenge|anti[-_ ]?bot|bot[-_ ]?detect'
    r'|\b2fa\b|\bmfa\b|\btotp\b|\bwebauthn\b|\bpasskey\b'
    r'|\bwp-admin\b|(?<![a-z0-9-])/(?:wp-admin|admin)(?:/|$)'
    r'|\bcensorship\b|(?:vpn|proxy)[-_ ]?bypass|geo[-_ ]?unblock'
    r'|антибот|п[еэ]йвол|обход\w*\s+блокиров|разблокировк',
    re.IGNORECASE,
)
_EXTRA_CODE_RE = re.compile(
    r'\bimport\s+[A-Za-z_]\w*|\bfrom\s+[A-Za-z_]\w*\s+import\b'
    r'|\b(?:__import__|eval|exec|compile|open|getattr|setattr|delattr|globals|locals)\s*\('
    r'|`[^`]+`|\$\([^)]+\)|<\?php\b|<iframe\b|\bon(?:error|load|click|mouseover)\s*=',
    re.IGNORECASE,
)

_AUDIT_LOCK = threading.Lock()
_AUDIT_HOOK_INSTALLED = False
_OFFLINE_GUARD_STACK: list[list[str]] = []


class OfflineViolationError(RuntimeError):
    """Raised if gallery validation ever attempts a socket or DNS operation."""


class UsageInputError(ValueError):
    """Invalid CLI invocation, missing path, or invalid --base catalog (exit 2)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _audit_hook(event: str, args: tuple[Any, ...]) -> None:
    if not _OFFLINE_GUARD_STACK:
        return
    if event in (
        'socket.connect',
        'socket.bind',
        'socket.sendto',
        'socket.sendmsg',
        'socket.getaddrinfo',
        'socket.gethostbyaddr',
        'socket.gethostbyname',
        'socket.getnameinfo',
    ):
        _OFFLINE_GUARD_STACK[-1].append(event)
        raise OfflineViolationError(f'сетевые и DNS-операции запрещены при проверке галереи ({event})')


@contextmanager
def offline_guard():
    """Block all socket and DNS calls while checking gallery files."""
    global _AUDIT_HOOK_INSTALLED
    from unittest.mock import patch

    events: list[str] = []

    def forbid(operation: str) -> Any:
        def _blocked(*_args: Any, **_kwargs: Any) -> Any:
            events.append(operation)
            raise OfflineViolationError(f'сетевые и DNS-операции запрещены при проверке галереи ({operation})')

        return _blocked

    with _AUDIT_LOCK:
        if not _AUDIT_HOOK_INSTALLED:
            sys.addaudithook(_audit_hook)
            _AUDIT_HOOK_INSTALLED = True

    _OFFLINE_GUARD_STACK.append(events)
    try:
        with ExitStack() as stack:
            for name in ('connect', 'connect_ex', 'bind', 'sendto', 'sendmsg'):
                if hasattr(socket.socket, name):
                    stack.enter_context(patch.object(socket.socket, name, forbid(f'socket.{name}')))
            for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex',
                         'gethostbyaddr', 'getnameinfo'):
                if hasattr(socket, name):
                    stack.enter_context(patch.object(socket, name, forbid(f'socket.{name}')))
            yield events
    finally:
        _OFFLINE_GUARD_STACK.pop()


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _normalized_probe_destination(probe: Mapping[str, Any]) -> tuple[Any, ...]:
    parts = urlsplit(str(probe['url']))
    scheme = parts.scheme.lower()
    host = (parts.hostname or '').lower()
    port = parts.port if parts.port is not None else _DEFAULT_PORTS.get(scheme)
    path = parts.path or '/'
    query = tuple(sorted(parse_qsl(parts.query, keep_blank_values=True)))
    return (str(probe['method']).upper(), scheme, host, port, path, query)


def _normalized_probe_signature(probe: Mapping[str, Any]) -> dict[str, Any]:
    dest = _normalized_probe_destination(probe)
    headers = {str(k).lower(): str(v) for k, v in sorted(dict(probe.get('headers', {})).items())}
    return {
        'method': dest[0],
        'scheme': dest[1],
        'host': dest[2],
        'port': dest[3],
        'path': dest[4],
        'query': [list(pair) for pair in dest[5]],
        'statuses': sorted(int(code) for code in probe['statuses']),
        'headers': headers,
    }


def _assignment_fingerprint(entry: profile_gallery.GalleryEntry) -> str:
    """Canonical fingerprint of a profile's effective check assignment.

    Ignores target order and free-text wording (title/summary/description/name)
    so rewording or reordering the same checks is caught as a duplicate assignment.
    """
    spec = entry.spec
    targets = sorted(
        (
            {
                'id': target.id,
                'kind': target.kind,
                'enabled': target.enabled,
                'min_success': target.min_success,
                'max_latency_ms': target.max_latency_ms,
            }
            for target in spec.targets
        ),
        key=lambda item: (
            item['id'],
            item['kind'],
            item['enabled'],
            item['min_success'],
            -1.0 if item['max_latency_ms'] is None else float(item['max_latency_ms']),
        ),
    )
    if entry.entry_class == 'demo':
        destinations: Any = [
            {'target': target_id, **_normalized_probe_signature(probe)}
            for target_id, probe in sorted(entry.probes.items())
        ]
    else:
        destinations = sorted((preset_id, int(ver)) for preset_id, ver in entry.presets.items())
    payload = {
        'kind': 'proxy-workbench/gallery-assignment/v1',
        'class': entry.entry_class,
        'attempts': spec.attempts,
        'optional_rule': spec.optional_rule.as_dict(),
        'budget': spec.budget.as_dict(),
        'targets': targets,
        'destinations': destinations,
    }
    return hashlib.sha256(_canonical_json(payload).encode('utf-8')).hexdigest()


def _screen_text_moderation(text: str, where: str, *, allow_demo_url: bool) -> None:
    if _LOCAL_FILE_REF_RE.search(text):
        raise profile_gallery.GalleryError(
            profile_gallery.E_GALLERY_FORBIDDEN,
            'ссылки на локальные файлы, домашние каталоги и локальные хосты запрещены',
            where=where,
        )
    if not allow_demo_url and _UNIX_PATH_RE.search(text):
        raise profile_gallery.GalleryError(
            profile_gallery.E_GALLERY_FORBIDDEN,
            'пути к системным каталогам в тексте запрещены',
            where=where,
        )
    if _PROTECTED_TARGET_RE.search(text):
        raise profile_gallery.GalleryError(
            profile_gallery.E_GALLERY_FORBIDDEN,
            'защищённые цели, WAF/антибот, 2FA и обход блокировок в галерею не принимаются',
            where=where,
        )
    if _EXTRA_CODE_RE.search(text):
        raise profile_gallery.GalleryError(
            profile_gallery.E_GALLERY_FORBIDDEN,
            'фрагменты исполняемого кода и шаблонов подстановки запрещены',
            where=where,
        )


def _screen_moderation(raw_item: Mapping[str, Any], where: str) -> None:
    """Additional moderation screening on top of gallery_bundle._screen_raw_entry."""
    def walk(node: Any, key_path: tuple[str, ...]) -> None:
        node_where = where if not key_path else f"{where}.{'.'.join(key_path)}"
        if isinstance(node, dict):
            for key, value in node.items():
                _screen_text_moderation(key, node_where, allow_demo_url=False)
                walk(value, (*key_path, key))
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, (*key_path, f'[{idx}]'))
        elif isinstance(node, str):
            if key_path == ('kind',) and node == profile_gallery.ENTRY_KIND:
                return
            allow_demo_url = gallery_bundle._is_demo_probe_url(dict(raw_item), key_path)
            _screen_text_moderation(node, node_where, allow_demo_url=allow_demo_url)

    walk(raw_item, ())


def _safe_error_dict(exc: Exception, *, where: str) -> dict[str, str]:
    code = getattr(exc, 'code', profile_gallery.E_GALLERY_SCHEMA)
    if isinstance(exc, profile_gallery.GalleryError):
        message = str(exc)
    else:
        message = f'{where}: ошибка проверки ({type(exc).__name__})'
    return {'code': code, 'message': message}


def _validate_cli_path_arg(raw: str, *, label: str) -> Path:
    if not isinstance(raw, str) or not raw or '\x00' in raw:
        raise UsageInputError(profile_gallery.E_GALLERY_SCHEMA, f'некорректный путь {label}')
    if '://' in raw or raw.startswith(('//', '\\\\')):
        raise UsageInputError(profile_gallery.E_GALLERY_FORBIDDEN, f'сетевой или URL-путь запрещён ({label})')
    return Path(raw)


def _discover_targets(raw_paths: Sequence[str], *, is_base: bool = False) -> tuple[list[tuple[Path, str]], list[dict[str, str]]]:
    """Expand CLI paths without following symlinks and without filtering out non-JSON files."""
    targets: list[tuple[Path, str]] = []
    dir_errors: list[dict[str, str]] = []
    multiple_roots = len(raw_paths) > 1
    for raw in raw_paths:
        path = _validate_cli_path_arg(raw, label='--base' if is_base else 'путь')
        display_root = path.name or str(path)
        try:
            info = os.lstat(path)
        except OSError as exc:
            raise UsageInputError(profile_gallery.E_GALLERY_IO, f'путь не найден ({display_root}): {exc.strerror}') from None
        if stat.S_ISLNK(info.st_mode):
            if is_base:
                raise UsageInputError(profile_gallery.E_GALLERY_IO, f'символическая ссылка в --base запрещена ({display_root})')
            targets.append((path, display_root))
            continue
        if stat.S_ISDIR(info.st_mode):
            try:
                with os.scandir(path) as stream:
                    children = sorted(islice(stream, profile_gallery.MAX_FILES + 1), key=lambda entry: entry.name)
            except OSError as exc:
                raise UsageInputError(profile_gallery.E_GALLERY_IO, f'каталог не читается ({display_root}): {exc.strerror}') from None
            if not children:
                msg = f'каталог галереи пуст ({display_root})'
                if is_base:
                    raise UsageInputError(profile_gallery.E_GALLERY_SCHEMA, msg)
                dir_errors.append({'file': display_root, 'code': profile_gallery.E_GALLERY_SCHEMA, 'message': msg})
                continue
            for child in children:
                child_label = f'{display_root}/{child.name}' if multiple_roots else child.name
                targets.append((Path(child.path), child_label))
        else:
            targets.append((path, display_root))
    if len(targets) > profile_gallery.MAX_FILES:
        raise UsageInputError(profile_gallery.E_GALLERY_IO, f'больше {profile_gallery.MAX_FILES} файлов за одну проверку')
    return targets, dir_errors


class _Registries:
    def __init__(self) -> None:
        self.inodes: dict[tuple[int, int], str] = {}
        self.ids: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.digests: dict[str, str] = {}
        self.assignments: dict[str, str] = {}
        self.demo_targets: dict[str, tuple[dict[str, Any], str]] = {}
        self.demo_destinations: dict[tuple[Any, ...], tuple[str, str]] = {}

    def register(self, *, label: str, inode: tuple[int, int], entry: profile_gallery.GalleryEntry, assignment: str) -> None:
        self.inodes.setdefault(inode, label)
        self.ids.setdefault(entry.entry_id, label)
        self.names.setdefault(profile_gallery._name_key(entry.name), label)
        self.digests.setdefault(entry.digest, label)
        self.assignments.setdefault(assignment, label)
        for target_id, probe in entry.probes.items():
            self.demo_targets.setdefault(target_id, (probe, label))
            self.demo_destinations.setdefault(_normalized_probe_destination(probe), (target_id, label))


def _add_item_error(record: dict[str, Any], code: str, message: str, *, conflict_with: str | None = None) -> None:
    item = {'code': code, 'message': message}
    if conflict_with is not None:
        item['conflict_with'] = conflict_with
    if item not in record['errors']:
        record['errors'].append(item)


def _check_one_item_single(
    path: Path,
    label: str,
    *,
    catalog: Any,
    canonical: bool,
) -> tuple[dict[str, Any], dict[str, Any] | None, profile_gallery.GalleryEntry | None, tuple[int, int] | None, str | None]:
    """Run all single-file checks on one path without mutating cross-file registries."""
    record: dict[str, Any] = {
        'file': label,
        'status': 'rejected',
        'sha256': None,
        'id': None,
        'class': None,
        'name': None,
        'digest': None,
        'targets': [],
        'errors': [],
    }

    try:
        info = os.lstat(path)
    except OSError as exc:
        _add_item_error(record, profile_gallery.E_GALLERY_IO, f'{label}: файл не читается: {exc.strerror}')
        return record, None, None, None, None

    if stat.S_ISLNK(info.st_mode):
        _add_item_error(record, profile_gallery.E_GALLERY_IO, f'{label}: символическая ссылка запрещена')
        return record, None, None, None, None
    if stat.S_ISDIR(info.st_mode):
        _add_item_error(record, profile_gallery.E_GALLERY_IO, f'{label}: подкаталоги в галерее запрещены')
        return record, None, None, None, None
    if not stat.S_ISREG(info.st_mode):
        _add_item_error(record, profile_gallery.E_GALLERY_IO, f'{label}: ожидается обычный файл')
        return record, None, None, None, None

    inode = (info.st_dev, info.st_ino)
    name = path.name
    if name.startswith('.'):
        _add_item_error(record, profile_gallery.E_GALLERY_FORBIDDEN, f'{label}: скрытые файлы запрещены')
    try:
        gallery_bundle._check_local_path(path, where=label)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))
    if path.suffix.lower() != '.json':
        _add_item_error(record, profile_gallery.E_GALLERY_SCHEMA, f'{label}: ожидается JSON-файл с расширением .json')

    try:
        raw_bytes, _ = gallery_bundle._read_local_bytes(path, max_bytes=profile_gallery.MAX_FILE_BYTES)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))
        return record, None, None, inode, None

    record['sha256'] = _sha256_bytes(raw_bytes)

    try:
        parsed = gallery_bundle._strict_json(raw_bytes, label)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))
        return record, None, None, inode, None

    if not isinstance(parsed, dict):
        _add_item_error(record, profile_gallery.E_GALLERY_SCHEMA, f'{label}: ожидается JSON-объект одной записи галереи')
        return record, None, None, inode, None

    security_failed = False
    try:
        gallery_bundle._screen_raw_entry(parsed, label)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))
        security_failed = True
    try:
        _screen_moderation(parsed, label)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))
        security_failed = True

    if security_failed:
        return record, parsed, None, inode, None

    try:
        entry = profile_gallery.validate_entry(parsed, catalog=catalog, where=label)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))
        return record, parsed, None, inode, None

    record['id'] = entry.entry_id
    record['class'] = entry.entry_class
    record['name'] = entry.name
    record['digest'] = entry.digest
    record['targets'] = [target.id for target in entry.spec.targets]

    if path.name != f'{entry.entry_id}.json':
        _add_item_error(record, profile_gallery.E_GALLERY_SCHEMA, f'{label}: файл должен называться {entry.entry_id}.json')

    if canonical:
        expected_text = profile_gallery._dumps(entry.as_dict())
        if raw_bytes.decode('utf-8') != expected_text:
            _add_item_error(record, profile_gallery.E_GALLERY_SCHEMA, f'{label}: файл не в каноническом формате gallery')

    # Within-entry duplicate demo probe destinations
    local_destinations: dict[tuple[Any, ...], str] = {}
    for target_id, probe in sorted(entry.probes.items()):
        dest = _normalized_probe_destination(probe)
        if dest in local_destinations:
            _add_item_error(
                record,
                profile_gallery.E_GALLERY_SHADOW,
                f'{label}: цели {target_id!r} и {local_destinations[dest]!r} дублируют один адрес проверки',
            )
        else:
            local_destinations[dest] = target_id

    assignment = _assignment_fingerprint(entry)
    try:
        profile_gallery.roundtrip(entry, catalog=catalog)
        gallery_bundle.read_bundle([path], catalog=catalog)
    except profile_gallery.GalleryError as exc:
        _add_item_error(record, exc.code, str(exc))

    return record, parsed, entry, inode, assignment


def _apply_collision_checks(
    record: dict[str, Any],
    *,
    label: str,
    parsed: dict[str, Any] | None,
    entry: profile_gallery.GalleryEntry | None,
    inode: tuple[int, int] | None,
    assignment: str | None,
    registries: _Registries,
) -> bool:
    """Check an item against cross-file registries; returns True if collision-free."""
    had_collision = False
    if inode is not None and inode in registries.inodes:
        _add_item_error(
            record,
            profile_gallery.E_GALLERY_SHADOW,
            f'{label}: файл уже проверен ранее ({registries.inodes[inode]})',
            conflict_with=registries.inodes[inode],
        )
        had_collision = True

    if entry is None:
        if parsed is not None:
            raw_id = parsed.get('id')
            if isinstance(raw_id, str) and profile_gallery._ENTRY_ID.fullmatch(raw_id) and raw_id in registries.ids:
                _add_item_error(
                    record,
                    profile_gallery.E_GALLERY_SHADOW,
                    f'{label}: id {raw_id!r} уже занят файлом {registries.ids[raw_id]}',
                    conflict_with=registries.ids[raw_id],
                )
                had_collision = True
            raw_profile = parsed.get('profile')
            if isinstance(raw_profile, dict) and isinstance(raw_profile.get('name'), str):
                raw_name = raw_profile['name'].strip()
                if raw_name and profile_gallery._name_key(raw_name) in registries.names:
                    owner = registries.names[profile_gallery._name_key(raw_name)]
                    _add_item_error(
                        record,
                        profile_gallery.E_GALLERY_SHADOW,
                        f'{label}: имя профиля совпадает с {owner}',
                        conflict_with=owner,
                    )
                    had_collision = True
        return not had_collision

    for key, table, what in (
        (entry.entry_id, registries.ids, 'id'),
        (profile_gallery._name_key(entry.name), registries.names, 'имя профиля'),
        (entry.digest, registries.digests, 'содержимое профиля'),
        (assignment, registries.assignments, 'назначение профиля'),
    ):
        if key is not None and key in table:
            _add_item_error(
                record,
                profile_gallery.E_GALLERY_SHADOW,
                f'{label}: {what} уже занято файлом {table[key]}',
                conflict_with=table[key],
            )
            had_collision = True

    for target_id, probe in sorted(entry.probes.items()):
        known = registries.demo_targets.get(target_id)
        if known is not None and known[0] != probe:
            _add_item_error(
                record,
                profile_gallery.E_GALLERY_SHADOW,
                f'{label}: демо-цель {target_id!r} уже описана иначе в {known[1]}',
                conflict_with=known[1],
            )
            had_collision = True
        dest = _normalized_probe_destination(probe)
        known_dest = registries.demo_destinations.get(dest)
        if known_dest is not None and known_dest[0] != target_id:
            _add_item_error(
                record,
                profile_gallery.E_GALLERY_SHADOW,
                f'{label}: адрес демо-цели {target_id!r} повторяет {known_dest[0]!r} из {known_dest[1]}',
                conflict_with=known_dest[1],
            )
            had_collision = True

    return not had_collision


def _verify_whole_install(
    valid_paths: Sequence[Path],
    valid_entries: Sequence[profile_gallery.GalleryEntry],
    *,
    catalog: Any,
) -> dict[str, Any]:
    report = profile_gallery.check_gallery(valid_paths, catalog=catalog, roundtrip_import=True)
    if not report.passed:
        first = report.errors[0]
        raise profile_gallery.GalleryError(first['code'], first['message'])

    if len(valid_paths) <= gallery_bundle.MAX_BUNDLE_ENTRIES:
        bundle_result = gallery_bundle.check_bundle(valid_paths, catalog=catalog, roundtrip_import=True)
        return {
            'ran': True,
            'passed': bool(bundle_result['passed']),
            'mode': 'gallery_bundle',
            'content_sha256': bundle_result['content_sha256'],
        }

    # If the gallery ever grows beyond MAX_BUNDLE_ENTRIES, still verify atomic
    # whole-gallery import in one temporary database.
    with tempfile.TemporaryDirectory(prefix='pw-gallery-review-') as folder:
        db.migrate(Path(folder))
        conn = db.connect(Path(folder))
        try:
            conn.execute('BEGIN IMMEDIATE')
            store = profile_gallery._HeldStore(conn)
            for entry in valid_entries:
                ref = profile_gallery.install(store, entry, on_conflict='fail', catalog=catalog)
                exported = profiles.export_profile(store, ref.profile_id, at=0.0)
                expected_doc = profile_gallery.to_import_document(entry)
                if exported['revisions'][-1]['config'] != expected_doc['revisions'][-1]['config']:
                    raise profile_gallery.GalleryError(
                        profile_gallery.E_GALLERY_ROUNDTRIP,
                        'экспорт после общей установки не совпал с записью',
                        where=entry.entry_id,
                    )
            conn.execute('COMMIT')
        finally:
            conn.close()
    return {'ran': True, 'passed': True, 'mode': 'temp_store', 'content_sha256': None}


def review_gallery(
    paths: Sequence[str] = (),
    *,
    base_paths: Sequence[str] = (),
    canonical: bool = False,
    catalog: Any = None,
) -> dict[str, Any]:
    """Moderate all gallery files/directories offline without skipping rejected files."""
    with offline_guard():
        resolved_catalog = catalog if catalog is not None else servicecatalog.load_catalog()
        registries = _Registries()

        base_targets, base_dir_errors = _discover_targets(base_paths, is_base=True) if base_paths else ([], [])
        if base_dir_errors:
            raise UsageInputError(base_dir_errors[0]['code'], base_dir_errors[0]['message'])
        for path, label in base_targets:
            rec, parsed, entry, inode, assignment = _check_one_item_single(
                path, label, catalog=resolved_catalog, canonical=False,
            )
            if not rec['errors']:
                _apply_collision_checks(
                    rec, label=label, parsed=parsed, entry=entry, inode=inode,
                    assignment=assignment, registries=registries,
                )
            if rec['errors'] or entry is None or inode is None or assignment is None:
                first = rec['errors'][0] if rec['errors'] else {'code': profile_gallery.E_GALLERY_SCHEMA, 'message': label}
                raise UsageInputError(first['code'], f"некорректная база --base ({label}): {first['message']}")
            rec['status'] = 'ok'
            registries.register(label=label, inode=inode, entry=entry, assignment=assignment)

        target_inputs = list(paths) if paths else [str(profile_gallery.DEFAULT_GALLERY)]
        targets, dir_errors = _discover_targets(target_inputs, is_base=False)

        pass1: list[tuple[Path, str, dict[str, Any], dict[str, Any] | None, profile_gallery.GalleryEntry | None, tuple[int, int] | None, str | None]] = []
        for path, label in targets:
            rec, parsed, entry, inode, assignment = _check_one_item_single(
                path, label, catalog=resolved_catalog, canonical=canonical,
            )
            pass1.append((path, label, rec, parsed, entry, inode, assignment))

        # Pass 2a: clean items first so canonical files claim ownership before
        # individually rejected / misnamed files are checked for collisions.
        valid_paths: list[Path] = []
        valid_entries: list[profile_gallery.GalleryEntry] = []
        for path, label, rec, parsed, entry, inode, assignment in pass1:
            if rec['errors']:
                continue
            collision_free = _apply_collision_checks(
                rec, label=label, parsed=parsed, entry=entry, inode=inode,
                assignment=assignment, registries=registries,
            )
            if collision_free and not rec['errors'] and entry is not None and inode is not None and assignment is not None:
                rec['status'] = 'ok'
                registries.register(label=label, inode=inode, entry=entry, assignment=assignment)
                valid_paths.append(path)
                valid_entries.append(entry)

        # Pass 2b: individually rejected items check collisions against both
        # accepted owners and every other item in the batch (order-independent).
        all_claims: dict[str, dict[Any, list[str]]] = {
            'id': {},
            'name': {},
            'digest': {},
            'assignment': {},
            'demo_target': {},
            'demo_dest': {},
        }
        for _path, label, _rec, parsed, entry, _inode, assignment in pass1:
            if entry is not None:
                all_claims['id'].setdefault(entry.entry_id, []).append(label)
                all_claims['name'].setdefault(profile_gallery._name_key(entry.name), []).append(label)
                all_claims['digest'].setdefault(entry.digest, []).append(label)
                if assignment is not None:
                    all_claims['assignment'].setdefault(assignment, []).append(label)
                for target_id, probe in entry.probes.items():
                    all_claims['demo_target'].setdefault(target_id, []).append(label)
                    all_claims['demo_dest'].setdefault(_normalized_probe_destination(probe), []).append(label)
            elif parsed is not None:
                raw_id = parsed.get('id')
                if isinstance(raw_id, str) and profile_gallery._ENTRY_ID.fullmatch(raw_id):
                    all_claims['id'].setdefault(raw_id, []).append(label)
                raw_profile = parsed.get('profile')
                if isinstance(raw_profile, dict) and isinstance(raw_profile.get('name'), str):
                    raw_name = raw_profile['name'].strip()
                    if raw_name:
                        all_claims['name'].setdefault(profile_gallery._name_key(raw_name), []).append(label)

        for _path, label, rec, parsed, entry, inode, assignment in pass1:
            if rec['status'] == 'ok':
                continue
            _apply_collision_checks(
                rec, label=label, parsed=parsed, entry=entry, inode=inode,
                assignment=assignment, registries=registries,
            )
            if entry is not None:
                checks = (
                    (entry.entry_id, all_claims['id'], 'id'),
                    (profile_gallery._name_key(entry.name), all_claims['name'], 'имя профиля'),
                    (entry.digest, all_claims['digest'], 'содержимое профиля'),
                    (assignment, all_claims['assignment'], 'назначение профиля'),
                )
            elif parsed is not None:
                checks_list: list[tuple[Any, dict[Any, list[str]], str]] = []
                raw_id = parsed.get('id')
                if isinstance(raw_id, str) and profile_gallery._ENTRY_ID.fullmatch(raw_id):
                    checks_list.append((raw_id, all_claims['id'], 'id'))
                raw_profile = parsed.get('profile')
                if isinstance(raw_profile, dict) and isinstance(raw_profile.get('name'), str):
                    raw_name = raw_profile['name'].strip()
                    if raw_name:
                        checks_list.append((profile_gallery._name_key(raw_name), all_claims['name'], 'имя профиля'))
                checks = tuple(checks_list)
            else:
                checks = ()
            for key, claim_map, what in checks:
                if key is None:
                    continue
                others = [owner for owner in claim_map.get(key, ()) if owner != label]
                if others:
                    _add_item_error(
                        rec,
                        profile_gallery.E_GALLERY_SHADOW,
                        f'{label}: {what} конфликтует с {others[0]}',
                        conflict_with=others[0],
                    )

        items: list[dict[str, Any]] = [rec for _p, _l, rec, _pa, _e, _i, _a in pass1]

        rejected_count = sum(1 for item in items if item['status'] != 'ok')
        ok_count = len(items) - rejected_count

        bundle_check: dict[str, Any] = {'ran': False, 'passed': False, 'mode': None, 'content_sha256': None}
        global_errors = list(dir_errors)

        if not items and not global_errors:
            global_errors.append({
                'file': '',
                'code': profile_gallery.E_GALLERY_SCHEMA,
                'message': 'не найдено ни одного файла для проверки',
            })

        if rejected_count == 0 and not global_errors and valid_paths:
            try:
                bundle_check = _verify_whole_install(valid_paths, valid_entries, catalog=resolved_catalog)
            except profile_gallery.GalleryError as exc:
                global_errors.append(_safe_error_dict(exc, where='bundle'))

        passed = rejected_count == 0 and not global_errors and ok_count > 0 and bool(bundle_check['passed'])
        return {
            'kind': REPORT_KIND,
            'version': REPORT_VERSION,
            'status': 'passed' if passed else 'failed',
            'passed': passed,
            'summary': {
                'total': len(items),
                'ok': ok_count,
                'rejected': rejected_count,
                'errors': len(global_errors),
            },
            'base_count': len(base_targets),
            'bundle_check': bundle_check,
            'errors': global_errors,
            'items': items,
        }


def _print_text(report: Mapping[str, Any], *, summary_only: bool) -> None:
    if not summary_only:
        for item in report['items']:
            if item['status'] == 'ok':
                print(f"OK   {item['file']} [{item['class']}] {item['id']} {str(item['digest'])[:12]}")
            else:
                print(f"FAIL {item['file']}")
                for err in item['errors']:
                    print(f"     {err['code']}: {err['message']}")
        for err in report['errors']:
            prefix = f"{err['file']}: " if err.get('file') else ''
            print(f"FAIL {err['code']}: {prefix}{err['message']}")
    s = report['summary']
    print(f"итог: {s['ok']} ok, {s['rejected']} отклонено, {s['errors']} общих ошибок (всего {s['total']})")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -I -B packaging/check_gallery.py',
        allow_abbrev=False,
        description='Офлайн-валидатор каталога предложений галереи профилей для PR и CI.',
    )
    parser.add_argument(
        'paths',
        nargs='*',
        help='файлы или каталоги предложений (по умолчанию examples/gallery)',
    )
    parser.add_argument(
        '--base',
        action='append',
        default=[],
        metavar='PATH',
        help='доверенный базовый каталог или файл галереи для проверки коллизий с базой',
    )
    parser.add_argument(
        '--canonical',
        action='store_true',
        help='требовать точное совпадение форматирования JSON с каноническим видом gallery',
    )
    fmt = parser.add_mutually_exclusive_group()
    fmt.add_argument('--json', action='store_true', help='вывести машиночитаемый JSON-отчёт')
    fmt.add_argument('--summary', action='store_true', help='вывести только краткую сводку')
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        report = review_gallery(args.paths, base_paths=args.base, canonical=args.canonical)
    except (UsageInputError, servicecatalog.CatalogError, db.DbError, OfflineViolationError) as exc:
        code = getattr(exc, 'code', profile_gallery.E_GALLERY_IO)
        if isinstance(exc, OfflineViolationError):
            code = profile_gallery.E_GALLERY_FORBIDDEN
        if args.json:
            print(json.dumps({
                'kind': REPORT_KIND,
                'version': REPORT_VERSION,
                'status': 'error',
                'passed': False,
                'error': {'code': code, 'message': str(exc)},
            }, ensure_ascii=False, indent=2))
        else:
            print(f'ошибка {code}: {exc}', file=sys.stderr)
        return 2
    except profile_gallery.GalleryError as exc:
        if args.json:
            print(json.dumps({
                'kind': REPORT_KIND,
                'version': REPORT_VERSION,
                'status': 'error',
                'passed': False,
                'error': {'code': exc.code, 'message': str(exc)},
            }, ensure_ascii=False, indent=2))
        else:
            print(f'ошибка {exc.code}: {exc}', file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_text(report, summary_only=args.summary)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
