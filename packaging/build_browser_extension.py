"""Offline builder and verifier for the Chrome/Chromium and Firefox browser extensions.

    python packaging/build_browser_extension.py build --target all --out dist
    python packaging/build_browser_extension.py verify dist/proxy-workbench-browser-chrome-<v>.zip

Nothing is downloaded, no runtime dependencies are added, and no browser is
started.  Only an explicit, verified allowlist of text files from
``integrations/browser/`` and the four pictures of the application icon is
packed into deterministic ZIP archives.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.base import branding


DEFAULT_SOURCE_DIR = ROOT / 'integrations' / 'browser'
DEFAULT_OUT_DIR = ROOT / 'dist'
TARGETS = ('chrome', 'firefox')
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
TEXT_MODE = 0o100644
MAX_SOURCE_BYTES = 262144
SHA256_RE = re.compile(r'^[0-9a-f]{64}$')

#: The application icon, made by ``packaging/icon/build.py``.  No other picture is admitted.
ICONS = {str(size): f'icon-{size}.png' for size in (16, 32, 48, 128)}
MAX_ICON_BYTES = 32768
_ICON_FILES = {name: f'shared/{name}' for name in ICONS.values()}

#: Notes for people who open the source folder.  Never packed.
SOURCE_NOTES = frozenset({'README.md'})

#: Exact mapping from archive member name to relative path inside ``integrations/browser/``.
TARGET_FILES: dict[str, dict[str, str]] = {
    'chrome': {
        'adapter.js': 'chrome/adapter.js',
        'background.js': 'chrome/background.js',
        'contract.js': 'shared/contract.js',
        'controller.js': 'shared/controller.js',
        'manifest.json': 'chrome/manifest.json',
        'popup.css': 'shared/popup.css',
        'popup.html': 'shared/popup.html',
        'popup.js': 'shared/popup.js',
        **_ICON_FILES,
    },
    'firefox': {
        'adapter.js': 'firefox/adapter.js',
        'background.js': 'firefox/background.js',
        'contract.js': 'shared/contract.js',
        'controller.js': 'shared/controller.js',
        'manifest.json': 'firefox/manifest.json',
        'popup.css': 'shared/popup.css',
        'popup.html': 'shared/popup.html',
        'popup.js': 'shared/popup.js',
        **_ICON_FILES,
    },
}

IMAGE_SUFFIXES = frozenset({
    '.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.svg', '.svgz', '.bmp', '.avif', '.tiff',
})

FORBIDDEN_MANIFEST_KEYS = frozenset({
    'host_permissions',
    'update_url',
    'optional_permissions',
    'optional_host_permissions',
    'content_scripts',
    'externally_connectable',
    'web_accessible_resources',
    'chrome_settings_overrides',
    'devtools_page',
    'sidebar_action',
    'theme',
})

_FORBIDDEN_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('external_url_scheme', re.compile(r'(?:https?|wss?)://', re.IGNORECASE)),
    ('fetch_api', re.compile(r'\bfetch\s*\(')),
    ('xhr_api', re.compile(r'\bXMLHttpRequest\b')),
    ('websocket_api', re.compile(r'\bWebSocket\b')),
    ('beacon_api', re.compile(r'\bsendBeacon\b')),
    ('dynamic_eval', re.compile(r'\beval\s*\(|\bnew\s+Function\b')),
    ('unsafe_dom_write', re.compile(r'\bdocument\.write\b|\binnerHTML\b|\bouterHTML\b|\binsertAdjacentHTML\b')),
    ('forbidden_browser_api', re.compile(r'\.(?:cookies|history|tabs|management)\b|\bwebRequest\b|\.onRequest\b')),
    ('image_markup', re.compile(r'<img\b|<svg\b|data:image/', re.IGNORECASE)),
)


class ExtensionBuildError(ValueError):
    """Structured error raised when extension sources or archives fail verification."""

    def __init__(self, code: str, detail: str | None = None):
        self.code = code
        self.detail = detail or code
        super().__init__(self.detail)


@dataclass(frozen=True)
class _ParserExit(Exception):
    status: int
    message: str


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _ParserExit(2, message)


def _check_no_symlink_parts(path: Path, stop_at: Path | None = None) -> None:
    current = path
    while True:
        if current.is_symlink():
            raise ExtensionBuildError('symlink_refused', f'Symlink refused: {current}')
        if stop_at is not None and current == stop_at:
            break
        if current.parent == current:
            break
        current = current.parent


def _echo_directive(host: str | None) -> str:
    if host is None:
        return "connect-src 'none'"
    if (len(host) > 253 or not re.fullmatch(
            r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', host)
            or re.search(r'(?:^|\.)(?:localhost|local|lan|home\.arpa)$', host)):
        raise ExtensionBuildError('invalid_echo_host', 'Expected your HTTPS DNS name only')
    return f'connect-src https://{host}/ip'


def _validate_csp(csp: str, echo_host: str | None = None) -> None:
    if not isinstance(csp, str) or not csp.strip():
        raise ExtensionBuildError('invalid_csp', 'Missing content_security_policy')
    directive = _echo_directive(echo_host)
    if [d.strip() for d in csp.split(';') if d.strip().lower().startswith('connect-src')] != [directive]:
        raise ExtensionBuildError('invalid_csp', 'Unexpected connection policy or missing --echo-host')
    lowered = csp.replace(directive, "connect-src 'none'", 1).lower()
    for bad in ('unsafe-inline', 'unsafe-eval', 'http:', 'https:', 'ws:', 'wss:', '*'):
        if bad in lowered:
            raise ExtensionBuildError('invalid_csp', f'Forbidden CSP token: {bad}')
    for required in (
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "object-src 'none'",
        "connect-src 'none'",
        "img-src 'none'",
    ):
        if required not in lowered:
            raise ExtensionBuildError('invalid_csp', f'CSP missing directive: {required}')


def _browser_version(target: str) -> str:
    """Chrome has four numeric fields. Keep the final release above all previews."""
    version = branding.PRODUCT_VERSION
    if target == 'firefox':
        return version
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d{1,4}))?', version)
    if not match or any(int(part) > 65535 or str(int(part)) != part for part in match.groups()[:3]):
        raise ExtensionBuildError('version_mismatch', 'Unsupported browser release number')
    suffix = 65535
    if match[4]:
        suffix = {'a': 10000, 'b': 20000, 'rc': 30000}[match[4]] + int(match[5])
    return '.'.join((*match.groups()[:3], str(suffix)))


def _validate_manifest_bytes(target: str, raw: bytes, echo_host: str | None = None) -> dict:
    try:
        manifest = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ExtensionBuildError('invalid_manifest', f'Invalid manifest JSON: {exc}') from None
    if not isinstance(manifest, dict):
        raise ExtensionBuildError('invalid_manifest', 'Manifest must be a JSON object')

    forbidden = sorted(FORBIDDEN_MANIFEST_KEYS & set(manifest))
    if forbidden:
        raise ExtensionBuildError('forbidden_manifest_key', f'Forbidden manifest keys: {", ".join(forbidden)}')

    if (manifest.get('version') != _browser_version(target)
            or (target == 'chrome' and manifest.get('version_name') != branding.PRODUCT_VERSION)):
        raise ExtensionBuildError(
            'version_mismatch',
            f'Manifest version does not match product release {branding.PRODUCT_VERSION!r}',
        )

    permissions = manifest.get('permissions')
    if permissions != ['proxy', 'storage', 'alarms']:
        raise ExtensionBuildError('invalid_permissions', 'Expected exact permissions [proxy, storage, alarms]')

    if manifest.get('icons') != ICONS:
        raise ExtensionBuildError('invalid_manifest', 'icons must name the four pictures of the application icon')

    if target == 'chrome':
        if manifest.get('manifest_version') != 3:
            raise ExtensionBuildError('invalid_manifest', 'Chrome extension requires manifest_version 3')
        bg = manifest.get('background')
        if not isinstance(bg, dict) or bg.get('service_worker') != 'background.js':
            raise ExtensionBuildError('invalid_manifest', 'Chrome background.service_worker must be background.js')
        action = manifest.get('action')
        if not isinstance(action, dict) or action.get('default_popup') != 'popup.html':
            raise ExtensionBuildError('invalid_manifest', 'Chrome action.default_popup must be popup.html')
        csp_obj = manifest.get('content_security_policy')
        if not isinstance(csp_obj, dict):
            raise ExtensionBuildError('invalid_csp', 'Chrome extension_pages CSP required')
        _validate_csp(csp_obj.get('extension_pages', ''), echo_host)
    elif target == 'firefox':
        if manifest.get('manifest_version') != 2:
            raise ExtensionBuildError('invalid_manifest', 'Firefox extension requires manifest_version 2')
        bg = manifest.get('background')
        expected_scripts = ['contract.js', 'controller.js', 'adapter.js', 'background.js']
        if not isinstance(bg, dict) or bg.get('scripts') != expected_scripts:
            raise ExtensionBuildError('invalid_manifest', 'Firefox background.scripts mismatch')
        action = manifest.get('browser_action')
        if not isinstance(action, dict) or action.get('default_popup') != 'popup.html':
            raise ExtensionBuildError('invalid_manifest', 'Firefox browser_action.default_popup must be popup.html')
        settings = manifest.get('browser_specific_settings')
        gecko = settings.get('gecko') if isinstance(settings, dict) else None
        if not isinstance(gecko, dict) or not isinstance(gecko.get('id'), str) or not gecko['id'].strip():
            raise ExtensionBuildError('invalid_manifest', 'Firefox browser_specific_settings.gecko.id required')
        if 'update_url' in gecko:
            raise ExtensionBuildError('forbidden_manifest_key', 'Firefox update_url is not permitted')
        _validate_csp(manifest.get('content_security_policy', ''), echo_host)
    else:
        raise ExtensionBuildError('unknown_target', f'Unknown target: {target}')

    return manifest


def _validate_icon(member_name: str, raw: bytes) -> None:
    """A square RGBA PNG of the size in its name, without text, metadata or trailing bytes."""
    side = next(int(size) for size, name in ICONS.items() if name == member_name)
    kinds, offset = [], 8
    while raw[:8] == b'\x89PNG\r\n\x1a\n' and len(raw) <= MAX_ICON_BYTES and offset + 12 <= len(raw):
        length = int.from_bytes(raw[offset:offset + 4], 'big')
        chunk = raw[offset + 4:offset + 8 + length]
        if zlib.crc32(chunk) != int.from_bytes(raw[offset + 8 + length:offset + 12 + length], 'big'):
            break
        kinds.append(chunk[:4])
        offset += 12 + length
    if (offset != len(raw) or kinds[:1] != [b'IHDR'] or kinds[-1:] != [b'IEND'] or set(kinds[1:-1]) != {b'IDAT'}
            or raw[16:29] != side.to_bytes(4, 'big') * 2 + b'\x08\x06\x00\x00\x00'):
        raise ExtensionBuildError('invalid_icon', f'{member_name} is not a plain {side}x{side} PNG')


def _validate_member(member_name: str, raw: bytes) -> None:
    (_validate_icon if member_name in _ICON_FILES else _validate_text_member)(member_name, raw)


def _validate_text_member(member_name: str, raw: bytes) -> None:
    if len(raw) > MAX_SOURCE_BYTES:
        raise ExtensionBuildError('file_too_large', f'{member_name} exceeds {MAX_SOURCE_BYTES} bytes')
    if b'\x00' in raw:
        raise ExtensionBuildError('binary_file_refused', f'NUL byte in {member_name}')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise ExtensionBuildError('invalid_utf8', f'{member_name} is not valid UTF-8') from None
    if member_name == 'popup.html':     # The only address outside: a link that the person has to click.
        text = text.replace(f'<a href="{branding.PROJECT_URL}" target="_blank" rel="noopener noreferrer">', '', 1)
    for code, pattern in _FORBIDDEN_TEXT_PATTERNS:
        if code == 'fetch_api' and member_name == 'popup.js':
            text = text.replace('root.fetch(echoUrl, {', '', 1)
        if pattern.search(text):
            raise ExtensionBuildError('forbidden_pattern', f'{member_name} matched forbidden pattern ({code})')


def _scan_source_tree(source_dir: Path) -> None:
    expected_rel = {rel for mapping in TARGET_FILES.values() for rel in mapping.values()}
    actual_rel: set[str] = set()
    for path in sorted(source_dir.rglob('*')):
        if path.is_symlink():
            raise ExtensionBuildError('symlink_refused', f'Symlink in source tree: {path}')
        if path.is_dir():
            continue
        rel = path.relative_to(source_dir).as_posix()
        if path.suffix.lower() in IMAGE_SUFFIXES and rel not in expected_rel:
            raise ExtensionBuildError('image_file_refused', f'Image file not allowed: {rel}')
        actual_rel.add(rel)

    unexpected = sorted(actual_rel - expected_rel - SOURCE_NOTES)
    if unexpected:
        raise ExtensionBuildError('unexpected_source_file', f'Unexpected files in source tree: {", ".join(unexpected)}')
    missing = sorted(expected_rel - actual_rel)
    if missing:
        raise ExtensionBuildError('missing_source_file', f'Missing required source files: {", ".join(missing)}')


def verify_sources(source_dir: Path | str = DEFAULT_SOURCE_DIR, *, target: str = 'all') -> dict[str, dict[str, bytes]]:
    """Verify all source files under ``source_dir`` and return validated bytes per target."""
    src = Path(source_dir)
    if src.is_symlink() or not src.is_dir():
        raise ExtensionBuildError('invalid_source_dir', f'Source directory missing or symlink: {src}')
    _check_no_symlink_parts(src)
    _scan_source_tree(src)

    chosen = TARGETS if target == 'all' else (target,)
    for t in chosen:
        if t not in TARGETS:
            raise ExtensionBuildError('unknown_target', f'Unsupported target: {t}')

    loaded: dict[str, dict[str, bytes]] = {}
    for t in chosen:
        bundle: dict[str, bytes] = {}
        for member_name in sorted(TARGET_FILES[t]):
            rel_path = TARGET_FILES[t][member_name]
            file_path = src / rel_path
            if file_path.is_symlink() or not file_path.is_file():
                raise ExtensionBuildError('missing_source_file', f'Missing source file: {rel_path}')
            raw = file_path.read_bytes()
            if member_name == 'manifest.json':
                _validate_manifest_bytes(t, raw)
            else:
                _validate_member(member_name, raw)
            bundle[member_name] = raw
        loaded[t] = bundle
    return loaded


def _write_new_file(path: Path, data: bytes, *, overwrite: bool) -> None:
    if path.is_symlink():
        raise ExtensionBuildError('symlink_refused', f'Refusing symlink output: {path}')
    if path.exists():
        if path.is_dir():
            raise ExtensionBuildError('output_is_directory', f'Output path is a directory: {path}')
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ExtensionBuildError('unsafe_output', 'Expected a regular output file with one link')
        if not overwrite:
            raise ExtensionBuildError('output_exists', f'Output already exists: {path}')
    _check_no_symlink_parts(path.parent)
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if overwrite else os.O_EXCL)
    fd = os.open(str(path), flags | getattr(os, 'O_NOFOLLOW', 0), 0o644)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(data)


def _pack_deterministic_zip(members: dict[str, bytes]) -> bytes:
    with tempfile.SpooledTemporaryFile(max_size=1 << 20) as buffer:
        with zipfile.ZipFile(buffer, mode='w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for member_name in sorted(members):
                info = zipfile.ZipInfo(filename=member_name, date_time=ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.create_system = 3
                info.external_attr = TEXT_MODE << 16
                archive.writestr(info, members[member_name])
        buffer.seek(0)
        return buffer.read()


def build_extension(
    target: str = 'all',
    *,
    source_dir: Path | str = DEFAULT_SOURCE_DIR,
    out_dir: Path | str = DEFAULT_OUT_DIR,
    overwrite: bool = False,
    unpack: bool = False,
    echo_host: str | None = None,
) -> dict:
    """Verify sources and build deterministic ZIP archive(s) plus ``.sha256`` sidecars."""
    bundles = verify_sources(source_dir, target=target)
    dest = Path(out_dir)
    if dest.is_symlink():
        raise ExtensionBuildError('symlink_refused', f'Output directory is a symlink: {dest}')
    _check_no_symlink_parts(dest)
    dest.mkdir(parents=True, exist_ok=True)

    artifacts = []
    version = branding.PRODUCT_VERSION
    for t in sorted(bundles):
        members = bundles[t]
        if echo_host is not None:
            members['manifest.json'] = members['manifest.json'].replace(
                b"connect-src 'none'", _echo_directive(echo_host).encode('ascii'), 1)
            _validate_manifest_bytes(t, members['manifest.json'], echo_host)
        zip_bytes = _pack_deterministic_zip(members)
        digest = hashlib.sha256(zip_bytes).hexdigest()
        zip_name = f'proxy-workbench-browser-{t}-{version}.zip'
        zip_path = dest / zip_name
        sha_path = dest / f'{zip_name}.sha256'
        _write_new_file(zip_path, zip_bytes, overwrite=overwrite)
        _write_new_file(sha_path, f'{digest}  {zip_name}\n'.encode('utf-8'), overwrite=overwrite)

        entry = {
            'target': t,
            'version': version,
            'browser_version': _browser_version(t),
            'zip': str(zip_path),
            'sha256': digest,
            'bytes': len(zip_bytes),
            'sha256_file': str(sha_path),
            'files': sorted(members),
        }
        if unpack:
            unpack_dir = dest / t
            if unpack_dir.is_symlink():
                raise ExtensionBuildError('symlink_refused', f'Unpack dir is a symlink: {unpack_dir}')
            unpack_dir.mkdir(parents=True, exist_ok=True)
            for member_name, raw in members.items():
                _write_new_file(unpack_dir / member_name, raw, overwrite=overwrite)
            entry['unpacked_dir'] = str(unpack_dir)
        artifacts.append(entry)

    return {
        'ok': True,
        'version': version,
        'artifacts': artifacts,
    }


def _infer_target_from_manifest(raw: bytes) -> str:
    try:
        manifest = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ExtensionBuildError('invalid_manifest', 'Cannot parse manifest.json inside archive') from None
    if not isinstance(manifest, dict):
        raise ExtensionBuildError('invalid_manifest', 'manifest.json must be an object')
    mv = manifest.get('manifest_version')
    if mv == 3:
        return 'chrome'
    if mv == 2:
        return 'firefox'
    raise ExtensionBuildError('invalid_manifest', f'Unsupported manifest_version: {mv!r}')


def verify_archive(
    archive_path: Path | str,
    *,
    target: str | None = None,
    expected_sha256: str | None = None,
    echo_host: str | None = None,
) -> dict:
    """Verify an existing extension ZIP archive offline."""
    path = Path(archive_path)
    if path.is_symlink() or not path.is_file():
        return {
            'ok': False,
            'problem': f'Archive missing or symlink: {path}',
        }
    if target is not None and target not in TARGETS:
        return {
            'ok': False,
            'problem': f'Unsupported target: {target}',
        }
    if expected_sha256 is not None and not SHA256_RE.fullmatch(expected_sha256.lower()):
        return {
            'ok': False,
            'problem': 'Invalid expected SHA-256 hex digest',
        }

    if target is not None and target not in TARGETS:
        return {'ok': False, 'problem': 'Unsupported browser target'}
    # Hash and inspect exactly the same bytes. Members have their own smaller limits.
    with path.open('rb') as handle:
        raw_archive = handle.read(4 * 1024 * 1024 + 1)
    if len(raw_archive) > 4 * 1024 * 1024:
        return {'ok': False, 'problem': 'Extension archive exceeds 4 MiB'}
    actual_sha256 = hashlib.sha256(raw_archive).hexdigest()
    if expected_sha256 is not None and actual_sha256 != expected_sha256.lower():
        return {
            'ok': False,
            'sha256': actual_sha256,
            'bytes': len(raw_archive),
            'problem': 'Archive SHA-256 mismatch',
        }

    try:
        with zipfile.ZipFile(io.BytesIO(raw_archive), 'r') as archive:
            infos = archive.infolist()
            names: list[str] = []
            contents: dict[str, bytes] = {}
            for info in infos:
                name = info.filename
                if (
                    not name
                    or name.startswith('/')
                    or '\\' in name
                    or '/' in name
                    or name in ('.', '..')
                    or info.is_dir()
                ):
                    return {
                        'ok': False,
                        'sha256': actual_sha256,
                        'bytes': len(raw_archive),
                        'problem': f'Unsafe or nested archive entry: {name}',
                    }
                if stat.S_ISLNK(info.external_attr >> 16):
                    return {
                        'ok': False,
                        'sha256': actual_sha256,
                        'bytes': len(raw_archive),
                        'problem': f'Symlink entry refused in archive: {name}',
                    }
                if Path(name).suffix.lower() in IMAGE_SUFFIXES and name not in _ICON_FILES:
                    return {
                        'ok': False,
                        'sha256': actual_sha256,
                        'bytes': len(raw_archive),
                        'problem': f'Image entry refused in archive: {name}',
                    }
                if info.file_size > MAX_SOURCE_BYTES:
                    return {
                        'ok': False,
                        'sha256': actual_sha256,
                        'bytes': len(raw_archive),
                        'problem': f'Archive entry too large: {name}',
                    }
                if name in contents:
                    return {
                        'ok': False,
                        'sha256': actual_sha256,
                        'bytes': len(raw_archive),
                        'problem': f'Duplicate archive entry: {name}',
                    }
                names.append(name)
                contents[name] = archive.read(info)

            if 'manifest.json' not in contents:
                return {
                    'ok': False,
                    'sha256': actual_sha256,
                    'bytes': len(raw_archive),
                    'problem': 'Archive missing manifest.json',
                }

            detected_target = target or _infer_target_from_manifest(contents['manifest.json'])
            expected_members = set(TARGET_FILES[detected_target])
            if set(names) != expected_members:
                return {
                    'ok': False,
                    'target': detected_target,
                    'sha256': actual_sha256,
                    'bytes': len(raw_archive),
                    'problem': 'Archive member set does not match expected files',
                }

            manifest = _validate_manifest_bytes(detected_target, contents['manifest.json'], echo_host)
            for name in sorted(contents):
                if name != 'manifest.json':
                    _validate_member(name, contents[name])

            return {
                'ok': True,
                'target': detected_target,
                'version': branding.PRODUCT_VERSION,
                'browser_version': manifest['version'],
                'sha256': actual_sha256,
                'bytes': len(raw_archive),
                'members': sorted(names),
                'problem': None,
            }
    except ExtensionBuildError as exc:
        return {
            'ok': False,
            'sha256': actual_sha256,
            'bytes': len(raw_archive),
            'problem': exc.detail,
        }
    except (OSError, zipfile.BadZipFile, RuntimeError, ValueError, EOFError) as exc:
        return {
            'ok': False,
            'sha256': actual_sha256,
            'bytes': len(raw_archive),
            'problem': f'Invalid ZIP archive: {exc}',
        }


def _parser(prog: str = 'proxy-workbench browser-extension') -> argparse.ArgumentParser:
    parser = _Parser(
        prog=prog,
        description='Offline packager and verifier for Proxy Workbench browser extensions.',
        allow_abbrev=False,
    )
    sub = parser.add_subparsers(dest='command', required=True)

    build_p = sub.add_parser('build', help='Verify sources and build deterministic ZIP package(s)')
    build_p.add_argument(
        '--target',
        choices=('all', 'chrome', 'firefox'),
        default='all',
        help='Extension target to build (default: all)',
    )
    build_p.add_argument(
        '--out',
        default=str(DEFAULT_OUT_DIR),
        help='Output directory for built ZIP archives and .sha256 sidecars',
    )
    build_p.add_argument(
        '--source',
        default=str(DEFAULT_SOURCE_DIR),
        help='Source directory (default: integrations/browser)',
    )
    build_p.add_argument(
        '--unpack',
        action='store_true',
        help='Also write verified unpacked extension directory per target',
    )
    build_p.add_argument(
        '--overwrite',
        action='store_true',
        help='Allow overwriting existing output archives in --out',
    )

    verify_p = sub.add_parser('verify', help='Verify a built browser extension ZIP archive offline')
    for command in (build_p, verify_p):
        command.add_argument('--echo-host', help='Pin your HTTPS echo host for manual GET /ip')
    verify_p.add_argument('archive', help='Path to extension ZIP archive')
    verify_p.add_argument(
        '--target',
        choices=('chrome', 'firefox'),
        default=None,
        help='Optional expected browser target (auto-detected from manifest if omitted)',
    )
    verify_p.add_argument(
        '--sha256',
        default=None,
        help='Optional expected 64-char hex SHA-256 digest',
    )
    return parser


def main(argv: list[str] | None = None, *, stdout=None, stderr=None) -> int:
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr
    try:
        args = _parser().parse_args(argv)
        if args.command == 'build':
            result = build_extension(
                target=args.target,
                source_dir=Path(args.source),
                out_dir=Path(args.out),
                overwrite=bool(args.overwrite),
                unpack=bool(args.unpack),
                echo_host=args.echo_host,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2), file=out_stream)
            return 0
        if args.command == 'verify':
            result = verify_archive(
                Path(args.archive),
                target=args.target,
                expected_sha256=args.sha256,
                echo_host=args.echo_host,
            )
            print(json.dumps(result, ensure_ascii=False, indent=2), file=out_stream)
            return 0 if result.get('ok') else 1
        return 2
    except _ParserExit as exc:
        print(exc.message, file=err_stream)
        return exc.status
    except OSError as exc:
        print(json.dumps({'ok': False, 'error': 'io_error', 'detail': exc.strerror}), file=err_stream)
        return 2
    except ExtensionBuildError as exc:
        print(json.dumps({'ok': False, 'error': exc.code, 'detail': exc.detail}, ensure_ascii=False), file=err_stream)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
