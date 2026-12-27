"""Build reproducible Chrome (MV3) and Firefox (MV2) ZIP packages for extensions/browser/.

    python3 packaging/build_extension.py --target all --out dist/extension --unpack

No network calls are made and no store uploads happen. Archives use sorted member
names, fixed timestamps (1980-01-01 00:00:00), and normalized file modes (0o100644)
so two builds from the same source produce identical bytes and SHA-256 digests.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.base import branding  # noqa: E402

DEFAULT_SOURCE_DIR = ROOT / 'extensions' / 'browser'
DEFAULT_OUT_DIR = ROOT / 'dist' / 'extension'
TARGETS = ('chrome', 'firefox')
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
FILE_MODE = 0o100644

EXPECTED_LOCALES = (
    'en', 'ru', 'uk', 'pl', 'de', 'fr', 'es', 'pt_BR', 'it',
    'tr', 'ja', 'zh_CN', 'fa', 'ar', 'hi', 'id', 'vi', 'ko',
    'ur', 'bn', 'uz', 'kk', 'az', 'my',
)
MAX_LOCALE_BYTES = 65536
MAX_EXT_NAME_CHARS = 75
MAX_EXT_DESC_CHARS = 132
MAX_MESSAGE_CHARS = 1000
STORE_CSP_STRIP_TOKENS = ('http://127.0.0.1:*', 'http://localhost:*', 'https://*.test')
_PLACEHOLDER_POS_RE = re.compile(r'\$\d+')
_PLACEHOLDER_NAMED_RE = re.compile(r'\$[A-Za-z][A-Za-z0-9_@]*\$')
_MSG_REF_RE = re.compile(r'^__MSG_([A-Za-z0-9_]+)__$')

SHARED_STATIC_MEMBERS = (
    'icons/icon-128.png',
    'icons/icon-16.png',
    'icons/icon-32.png',
    'icons/icon-48.png',
    'shared/constants.js',
    'shared/list.js',
    'shared/machine.js',
    'shared/pac.js',
    'shared/popup.css',
    'shared/popup.html',
    'shared/popup.js',
    'shared/rules.js',
    'shared/runtime.js',
    'shared/visibility.js',
)

# Compatibility alias for callers inspecting the static shared file list.
SHARED_MEMBERS = tuple(f'_locales/{code}/messages.json' for code in EXPECTED_LOCALES) + SHARED_STATIC_MEMBERS

TARGET_SPECS: dict[str, dict[str, str]] = {
    'chrome': {
        'manifest.json': 'manifest.chrome.json',
        'background.js': 'chrome/background.js',
        'chrome/adapter.js': 'chrome/adapter.js',
        **{name: name for name in SHARED_STATIC_MEMBERS},
    },
    'firefox': {
        'manifest.json': 'manifest.firefox.json',
        'firefox/background.js': 'firefox/background.js',
        'firefox/adapter.js': 'firefox/adapter.js',
        **{name: name for name in SHARED_STATIC_MEMBERS},
    },
}


def chrome_numeric_version(product_version: str) -> str:
    """Convert product version (e.g. 4.0.0 or 4.0.0b2) to Chrome's 4-part numeric version."""
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?', product_version.strip())
    if not match:
        raise ValueError(f'Unsupported product version: {product_version!r}')
    major, minor, patch, stage, num = match.groups()
    if stage is None:
        fourth = 65535
    elif stage == 'a':
        fourth = 10000 + int(num)
    elif stage == 'b':
        fourth = 20000 + int(num)
    else:
        fourth = 30000 + int(num)
    return f'{major}.{minor}.{patch}.{fourth}'


def _ensure_regular_file(path: Path, source_root: Path) -> None:
    if path.is_symlink():
        raise ValueError(f'Symlink refused: {path}')
    resolved = path.resolve()
    if not resolved.is_relative_to(source_root.resolve()):
        raise ValueError(f'Path escapes source root: {path}')
    if not resolved.is_file():
        raise FileNotFoundError(f'Missing source file: {path}')


def _strip_test_csp(csp: str) -> str:
    """Remove local/test-only origins from connect-src for store packages."""
    directives: list[str] = []
    for raw_part in csp.split(';'):
        part = raw_part.strip()
        if not part:
            continue
        tokens = part.split()
        if tokens and tokens[0].lower() == 'connect-src':
            kept = [tok for tok in tokens if tok not in STORE_CSP_STRIP_TOKENS]
            directives.append(' '.join(kept))
        else:
            directives.append(' '.join(tokens))
    result = '; '.join(directives)
    if csp.rstrip().endswith(';'):
        result += ';'
    return result


def _prepare_manifest(raw: bytes, target: str, version: str, *, store: bool = False) -> bytes:
    doc = json.loads(raw.decode('utf-8'))
    if not isinstance(doc, dict):
        raise ValueError(f'Invalid manifest object for {target}')
    if target == 'chrome':
        if doc.get('manifest_version') != 3:
            raise ValueError('Chrome manifest must be manifest_version 3')
        doc['version'] = chrome_numeric_version(version)
        doc['version_name'] = version
        if store:
            csp_obj = doc.get('content_security_policy')
            if isinstance(csp_obj, dict) and isinstance(csp_obj.get('extension_pages'), str):
                csp_obj['extension_pages'] = _strip_test_csp(csp_obj['extension_pages'])
    else:
        if doc.get('manifest_version') != 2:
            raise ValueError('Firefox manifest must be manifest_version 2')
        doc['version'] = version
        if store:
            if isinstance(doc.get('content_security_policy'), str):
                doc['content_security_policy'] = _strip_test_csp(doc['content_security_policy'])
            bss = doc.setdefault('browser_specific_settings', {})
            gecko = bss.setdefault('gecko', {})
            gecko['data_collection_permissions'] = {'required': ['none']}
    return (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def _placeholder_tokens(message: str) -> tuple[frozenset[str], frozenset[str]]:
    pos = frozenset(_PLACEHOLDER_POS_RE.findall(message))
    named = frozenset(tok.upper() for tok in _PLACEHOLDER_NAMED_RE.findall(message))
    return pos, named


def _placeholder_defs(entry: dict, member_name: str, key: str) -> dict[str, str]:
    raw = entry.get('placeholders')
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f'Invalid placeholders object for {key} in {member_name}')
    defs: dict[str, str] = {}
    for pname, pval in raw.items():
        if not isinstance(pval, dict) or not isinstance(pval.get('content'), str):
            raise ValueError(f'Invalid placeholder {pname!r} for {key} in {member_name}')
        defs[pname] = pval['content']
    return defs


def _validate_message_size(key: str, message: str, member_name: str) -> None:
    if not message.strip():
        raise ValueError(f'Empty message {key} in {member_name}')
    if key == 'ext_name' and len(message) > MAX_EXT_NAME_CHARS:
        raise ValueError(f'Message {key} exceeds {MAX_EXT_NAME_CHARS} chars in {member_name}')
    if key == 'ext_description' and len(message) > MAX_EXT_DESC_CHARS:
        raise ValueError(f'Message {key} exceeds {MAX_EXT_DESC_CHARS} chars in {member_name}')
    if len(message) > MAX_MESSAGE_CHARS:
        raise ValueError(f'Message {key} exceeds {MAX_MESSAGE_CHARS} chars in {member_name}')


def _validate_locale(raw: bytes, member_name: str, reference: dict | None = None) -> dict:
    if not raw or len(raw) > MAX_LOCALE_BYTES:
        raise ValueError(f'Locale file size out of range (1..{MAX_LOCALE_BYTES} bytes): {member_name}')
    doc = json.loads(raw.decode('utf-8'))
    if not isinstance(doc, dict) or not doc:
        raise ValueError(f'Invalid locale file: {member_name}')
    for key, value in doc.items():
        if not isinstance(value, dict) or not isinstance(value.get('message'), str):
            raise ValueError(f'Invalid locale entry {key} in {member_name}')
        _validate_message_size(key, value['message'], member_name)
        _placeholder_defs(value, member_name, key)

    if reference is not None:
        ref_keys = set(reference)
        got_keys = set(doc)
        if got_keys != ref_keys:
            missing = sorted(ref_keys - got_keys)
            extra = sorted(got_keys - ref_keys)
            parts = []
            if missing:
                parts.append(f'missing={missing}')
            if extra:
                parts.append(f'extra={extra}')
            raise ValueError(f'Locale keys mismatch in {member_name}: {" ".join(parts)}')
        for key in sorted(ref_keys):
            ref_entry = reference[key]
            got_entry = doc[key]
            ref_defs = _placeholder_defs(ref_entry, '_locales/en/messages.json', key)
            got_defs = _placeholder_defs(got_entry, member_name, key)
            if got_defs != ref_defs:
                raise ValueError(
                    f'Placeholder definitions mismatch for {key} in {member_name}: '
                    f'expected {ref_defs!r}, got {got_defs!r}'
                )
            ref_tokens = _placeholder_tokens(ref_entry['message'])
            got_tokens = _placeholder_tokens(got_entry['message'])
            if got_tokens != ref_tokens:
                raise ValueError(
                    f'Placeholder tokens mismatch for {key} in {member_name}: '
                    f'expected {ref_tokens!r}, got {got_tokens!r}'
                )
    return doc


def _validate_manifest_locales(manifest_bytes: bytes, target: str, en_doc: dict) -> None:
    doc = json.loads(manifest_bytes.decode('utf-8'))
    if doc.get('default_locale') != 'en':
        raise ValueError(f'{target} manifest default_locale must be "en"')
    action_key = 'action' if target == 'chrome' else 'browser_action'
    action = doc.get(action_key)
    candidates = [doc.get('name'), doc.get('description')]
    if isinstance(action, dict):
        candidates.append(action.get('default_title'))
    for value in candidates:
        if isinstance(value, str):
            match = _MSG_REF_RE.fullmatch(value)
            if match and match.group(1) not in en_doc:
                raise ValueError(f'{target} manifest references missing message key: {match.group(1)}')


def discover_locales(source_dir: Path) -> list[str]:
    locales_dir = source_dir / '_locales'
    if locales_dir.is_symlink() or not locales_dir.is_dir():
        raise FileNotFoundError(f'Missing _locales directory: {locales_dir}')
    found: list[str] = []
    for entry in sorted(locales_dir.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            raise ValueError(f'Symlink refused: {entry}')
        if not entry.is_dir():
            raise ValueError(f'Unexpected file in _locales: {entry.name}')
        found.append(entry.name)
    missing = sorted(set(EXPECTED_LOCALES) - set(found))
    if missing:
        raise ValueError(f'Missing required locale(s): {", ".join(missing)}')
    return found


def collect_target_payloads(
    target: str,
    *,
    source_dir: Path = DEFAULT_SOURCE_DIR,
    version: str = branding.PRODUCT_VERSION,
    store: bool = False,
) -> list[tuple[str, bytes]]:
    if target not in TARGET_SPECS:
        raise ValueError(f'Unknown target: {target}')
    locales = discover_locales(source_dir)
    en_member = '_locales/en/messages.json'
    en_path = source_dir / en_member
    _ensure_regular_file(en_path, source_dir)
    en_data = en_path.read_bytes()
    en_doc = _validate_locale(en_data, en_member)

    spec = dict(TARGET_SPECS[target])
    for code in locales:
        member = f'_locales/{code}/messages.json'
        spec[member] = member

    payloads: list[tuple[str, bytes]] = []
    manifest_bytes: bytes | None = None
    for member_name in sorted(spec):
        rel = spec[member_name]
        src_path = source_dir / rel
        _ensure_regular_file(src_path, source_dir)
        data = src_path.read_bytes()
        if member_name == 'manifest.json':
            data = _prepare_manifest(data, target, version, store=store)
            manifest_bytes = data
        elif member_name == en_member:
            data = en_data
        elif member_name.startswith('_locales/') and member_name.endswith('/messages.json'):
            _validate_locale(data, member_name, reference=en_doc)
        payloads.append((member_name, data))
    if manifest_bytes is not None:
        _validate_manifest_locales(manifest_bytes, target, en_doc)
    return payloads


def build_zip_bytes(payloads: list[tuple[str, bytes]], *, store: bool = False) -> bytes:
    # Store archives must match their published digest even across zlib and zlib-ng.
    method = zipfile.ZIP_STORED if store else zipfile.ZIP_DEFLATED
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode='w') as zf:
        for member_name, data in sorted(payloads, key=lambda item: item[0]):
            info = zipfile.ZipInfo(filename=member_name, date_time=ZIP_TIME)
            info.create_system = 3  # Unix
            info.external_attr = FILE_MODE << 16
            zf.writestr(info, data, compress_type=method, compresslevel=None if store else 9)
    return buf.getvalue()


def build_target(
    target: str,
    out_dir: Path,
    *,
    source_dir: Path = DEFAULT_SOURCE_DIR,
    version: str = branding.PRODUCT_VERSION,
    unpack: bool = False,
    store: bool = False,
) -> dict:
    payloads = collect_target_payloads(target, source_dir=source_dir, version=version, store=store)
    archive_bytes = build_zip_bytes(payloads, store=store)
    digest = hashlib.sha256(archive_bytes).hexdigest()

    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = '-store' if store else ''
    zip_name = f'proxy-workbench-extension-{target}{suffix}-{version}.zip'
    zip_path = out_dir / zip_name
    zip_path.write_bytes(archive_bytes)

    sha_path = out_dir / f'{zip_name}.sha256'
    sha_path.write_text(f'{digest}  {zip_name}\n', encoding='utf-8')

    unpacked_dir = None
    if unpack:
        target_dir = out_dir / target
        if target_dir.exists():
            shutil.rmtree(target_dir)
        for member_name, data in payloads:
            dest = target_dir / member_name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        unpacked_dir = str(target_dir)

    return {
        'target': target,
        'store': store,
        'zip': str(zip_path),
        'name': zip_name,
        'size': len(archive_bytes),
        'sha256': digest,
        'sha256_file': str(sha_path),
        'members': len(payloads),
        'unpacked_dir': unpacked_dir,
    }


def main(argv: list[str] | None = None, *, stdout=None) -> int:
    parser = argparse.ArgumentParser(description='Build reproducible browser extension ZIP files.')
    parser.add_argument('--target', choices=('all', *TARGETS), default='all')
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument('--version', default=branding.PRODUCT_VERSION)
    parser.add_argument('--unpack', action='store_true')
    parser.add_argument('--store', action='store_true', help='Strip test-only CSP origins and add store metadata.')
    args = parser.parse_args(argv)

    chosen = TARGETS if args.target == 'all' else (args.target,)
    artifacts = [
        build_target(
            t,
            args.out,
            source_dir=args.source,
            version=args.version,
            unpack=args.unpack,
            store=args.store,
        )
        for t in chosen
    ]
    if len(artifacts) > 1:
        sums = ''.join(f"{item['sha256']}  {item['name']}\n" for item in artifacts)
        (args.out / 'SHA256SUMS').write_text(sums, encoding='utf-8')

    report = {
        'version': args.version,
        'artifacts': artifacts,
    }
    stream = sys.stdout if stdout is None else stdout
    stream.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
