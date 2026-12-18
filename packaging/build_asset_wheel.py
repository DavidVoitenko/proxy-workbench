"""Build a private wheel with verified public keys for assets and optionally Desktop updates."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
MODULE = 'proxy_workbench/asset_catalog.py'
DESKTOP_MODULE = 'proxy_workbench/update_preflight.py'
MARKER = b'\n_BUILTIN_PUBLISHER = None\n'


def read_publisher(path, fingerprint):
    # A raw signing seed and a public key have the same length and syntax.
    # The independently authenticated publisher fingerprint is mandatory.
    from proxy_workbench import delivery_signature, offline_delivery
    from proxy_workbench.vpn_exits import VpnError

    if path.suffix != '.pub':
        raise ValueError('expected a public .pub file')
    try:
        raw = offline_delivery._read_bounded(path, 66, 'invalid_public_key')
    except (VpnError, OSError):
        raise ValueError('cannot read a regular local public key file') from None
    if not delivery_signature._HEX.fullmatch(raw):
        raise ValueError('expected 64 hexadecimal digits')
    public = bytes.fromhex(raw.decode('ascii'))
    if hashlib.sha256(public).hexdigest() != fingerprint:
        raise ValueError('publisher fingerprint mismatch')
    return public


def _pin(folder, name, public):
    module = folder / name
    code = module.read_bytes().replace(b'\r\n', b'\n')
    if code.count(MARKER) != 1:
        raise ValueError(f'expected one unconfigured publisher in {name}')
    pinned = code.replace(MARKER, f"\n_BUILTIN_PUBLISHER = bytes.fromhex('{public.hex()}')\n".encode('ascii'))
    module.write_bytes(pinned)
    return pinned


def stage(folder, public, *, desktop=None):
    if type(public) is not bytes or len(public) != 32:
        raise ValueError('invalid asset public key')
    if desktop is not None and (type(desktop) is not bytes or len(desktop) != 32 or desktop == public):
        raise ValueError('use a separate Desktop public key')
    # Start clean even if build/, dist/ or an egg-info tree exists in the checkout.
    setup = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['tool']['setuptools']
    files = [ROOT / name for name in ('pyproject.toml', 'README.md', 'LICENSE')]
    files.extend((ROOT / 'proxy_workbench').glob('*.py'))
    for package, names in setup['package-data'].items():
        directory = ROOT / setup['package-dir'].get(package, package)
        files.extend(directory / name for name in names)
    for source in files:
        target = folder / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    if desktop is not None:
        _pin(folder, DESKTOP_MODULE, desktop)
    return _pin(folder, MODULE, public)


def build(public, output, *, desktop=None):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        pinned = stage(folder, public, desktop=desktop)
        desktop_code = (folder / DESKTOP_MODULE).read_bytes()
        subprocess.run([sys.executable, '-I', '-c',
                        "from setuptools.build_meta import build_wheel; build_wheel('dist')"],
                       cwd=folder, check=True)
        wheel, = (folder / 'dist').glob('*.whl')
        subprocess.run([sys.executable, '-I', str(ROOT / 'packaging/verify_wheel.py'), str(wheel)], check=True)
        with ZipFile(wheel) as archive:
            if archive.namelist().count(MODULE) != 1 or archive.read(MODULE) != pinned:
                raise ValueError('wheel asset publisher verification failed')
            if archive.namelist().count(DESKTOP_MODULE) != 1 or archive.read(DESKTOP_MODULE) != desktop_code:
                raise ValueError('wheel Desktop publisher verification failed')
        output.mkdir(parents=True, exist_ok=True)
        target = output / wheel.name
        with wheel.open('rb') as source, target.open('xb') as dest:
            shutil.copyfileobj(source, dest)
        return target


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--public-key-file', required=True, type=Path, help='local Ed25519 public key (.pub)')
    parser.add_argument('--publisher-sha256', required=True, help='trusted SHA-256 of the 32 raw public bytes')
    parser.add_argument('--desktop-key-file', type=Path, help='independent Desktop update public key (.pub)')
    parser.add_argument('--desktop-key-sha256', help='trusted SHA-256 of the 32 raw Desktop public bytes')
    parser.add_argument('--out-dir', required=True, type=Path, help='private wheel directory')
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    try:
        public = read_publisher(args.public_key_file, args.publisher_sha256)
        if (args.desktop_key_file is None) != (args.desktop_key_sha256 is None):
            raise ValueError('specify both Desktop key options together')
        desktop = (read_publisher(args.desktop_key_file, args.desktop_key_sha256)
                   if args.desktop_key_file is not None else None)
        wheel = build(public, args.out_dir, desktop=desktop)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    if desktop is not None:
        print(f'desktop_publisher={args.desktop_key_sha256}')
    print(f'{wheel}  publisher={args.publisher_sha256}  wheel_sha256={hashlib.sha256(wheel.read_bytes()).hexdigest()}')


if __name__ == '__main__':
    main()
