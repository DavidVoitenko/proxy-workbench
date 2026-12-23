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

SHARED_MEMBERS = (
    '_locales/en/messages.json',
    '_locales/ru/messages.json',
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
    'shared/runtime.js',
)

TARGET_SPECS: dict[str, dict[str, str]] = {
    'chrome': {
        'manifest.json': 'manifest.chrome.json',
        'background.js': 'chrome/background.js',
        'chrome/adapter.js': 'chrome/adapter.js',
        **{name: name for name in SHARED_MEMBERS},
    },
    'firefox': {
        'manifest.json': 'manifest.firefox.json',
        'firefox/background.js': 'firefox/background.js',
        'firefox/adapter.js': 'firefox/adapter.js',
        **{name: name for name in SHARED_MEMBERS},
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


def _prepare_manifest(raw: bytes, target: str, version: str) -> bytes:
    doc = json.loads(raw.decode('utf-8'))
    if not isinstance(doc, dict):
        raise ValueError(f'Invalid manifest object for {target}')
    if target == 'chrome':
        if doc.get('manifest_version') != 3:
            raise ValueError('Chrome manifest must be manifest_version 3')
        doc['version'] = chrome_numeric_version(version)
        doc['version_name'] = version
    else:
        if doc.get('manifest_version') != 2:
            raise ValueError('Firefox manifest must be manifest_version 2')
        doc['version'] = version
    return (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def _validate_locale(raw: bytes, member_name: str) -> None:
    doc = json.loads(raw.decode('utf-8'))
    if not isinstance(doc, dict) or not doc:
        raise ValueError(f'Invalid locale file: {member_name}')
    for key, value in doc.items():
        if not isinstance(value, dict) or not isinstance(value.get('message'), str):
            raise ValueError(f'Invalid locale entry {key} in {member_name}')


def collect_target_payloads(
    target: str,
    *,
    source_dir: Path = DEFAULT_SOURCE_DIR,
    version: str = branding.PRODUCT_VERSION,
) -> list[tuple[str, bytes]]:
    if target not in TARGET_SPECS:
        raise ValueError(f'Unknown target: {target}')
    spec = TARGET_SPECS[target]
    payloads: list[tuple[str, bytes]] = []
    for member_name in sorted(spec):
        rel = spec[member_name]
        src_path = source_dir / rel
        _ensure_regular_file(src_path, source_dir)
        data = src_path.read_bytes()
        if member_name == 'manifest.json':
            data = _prepare_manifest(data, target, version)
        elif member_name.startswith('_locales/') and member_name.endswith('/messages.json'):
            _validate_locale(data, member_name)
        payloads.append((member_name, data))
    return payloads


def build_zip_bytes(payloads: list[tuple[str, bytes]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode='w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for member_name, data in sorted(payloads, key=lambda item: item[0]):
            info = zipfile.ZipInfo(filename=member_name, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix
            info.external_attr = FILE_MODE << 16
            zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return buf.getvalue()


def build_target(
    target: str,
    out_dir: Path,
    *,
    source_dir: Path = DEFAULT_SOURCE_DIR,
    version: str = branding.PRODUCT_VERSION,
    unpack: bool = False,
) -> dict:
    payloads = collect_target_payloads(target, source_dir=source_dir, version=version)
    archive_bytes = build_zip_bytes(payloads)
    digest = hashlib.sha256(archive_bytes).hexdigest()

    out_dir.mkdir(parents=True, exist_ok=True)
    zip_name = f'proxy-workbench-extension-{target}-{version}.zip'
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
    args = parser.parse_args(argv)

    chosen = TARGETS if args.target == 'all' else (args.target,)
    artifacts = [
        build_target(t, args.out, source_dir=args.source, version=args.version, unpack=args.unpack)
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
