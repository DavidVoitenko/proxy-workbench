"""Build a private wheel or stage Desktop sources with verified publisher keys."""
from __future__ import annotations

import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'packaging'))
try:
    import package_files
    import repeat_build
finally:
    sys.path.pop(0)

MODULE = 'proxy_workbench/delivery/catalog/releases.py'
DESKTOP_MODULE = 'proxy_workbench/delivery/update_preflight.py'
MARKER = b'\n_BUILTIN_PUBLISHER = None\n'
DESKTOP_FILES = {
    'README.md', 'pyproject.toml', 'native/local-explanation/main.swift', 'native/server-links/main.swift',
    'native/android-vpn/LICENSE',
    'proxy_workbench/__init__.py', 'proxy_workbench/__main__.py',
    'proxy_workbench/ui/index.html', 'proxy_workbench/ui/app.js', MODULE, DESKTOP_MODULE,
    *('packaging/' + name for name in (
        'build_macos.py', 'build_windows.py', 'build_windows_arm64.py', 'windows-arm64.iss',
        'pack_core.py', 'package_files.py', 'tray_helper.py', 'links_helper.py',
        'desktop_launcher.py', 'cli_launcher.py', 'build_portable.py', 'portable_windows_upgrade.py',
        'windows_kit_format.py', 'launcher.py', 'release_manifest.py', 'verify_delivery.py', 'verify_release.py', 'windows_signing.py',
        'signpath_windows.py', 'package_managers.py', 'windows-installer.iss', 'windows-english.iss', 'windows_languages.py',
        'locale_coverage.py', 'proxy-workbench.spec',
        'proxy-workbench-macos.spec', 'proxy-workbench-windows-gui.spec', 'proxy-workbench-windows-cli.spec',
        'icon/workbench.ico', 'icon/workbench.icns', 'icon/wizard-small.bmp', 'notices.py')),
    *('packaging/windows-languages/' + path.name for path in (ROOT / 'packaging' / 'windows-languages').glob('*.isl')),
    *('packaging/licences/' + path.name for path in (ROOT / 'packaging' / 'licences').glob('*.txt')),
}


def read_publisher(path, fingerprint):
    # A raw signing seed and a public key have the same length and syntax.
    # The independently authenticated publisher fingerprint is mandatory.
    from proxy_workbench.delivery import delivery_signature, offline_delivery
    from proxy_workbench.vpn.exits import VpnError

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


def _pinned_code(code, name, public):
    code = code.replace(b'\r\n', b'\n')
    if code.count(MARKER) != 1:
        raise ValueError(f'expected one unconfigured publisher in {name}')
    return code.replace(MARKER, f"\n_BUILTIN_PUBLISHER = bytes.fromhex('{public.hex()}')\n".encode('ascii'))


def _pin(folder, name, public):
    module = folder / name
    pinned = _pinned_code(module.read_bytes(), name, public)
    module.write_bytes(pinned)
    return pinned


def _validate(public, desktop):
    if type(public) is not bytes or len(public) != 32:
        raise ValueError('invalid asset public key')
    if desktop is not None and (type(desktop) is not bytes or len(desktop) != 32 or desktop == public):
        raise ValueError('use a separate Desktop public key')


def stage(folder, public, *, desktop=None):
    _validate(public, desktop)
    # Start clean even if build/, dist/ or an egg-info tree exists in the checkout.
    for source in (*(ROOT / name for name in ('pyproject.toml', 'README.md', 'LICENSE')),
                   *package_files.files().values()):
        target = folder / source.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)

    if desktop is not None:
        _pin(folder, DESKTOP_MODULE, desktop)
    return _pin(folder, MODULE, public)


def _desktop_files(folder):
    """Freeze a single local commit, without untracked files or working-tree edits."""
    from proxy_workbench.delivery.portable_verify import SOURCE, STATIC

    def git(*args):
        return subprocess.run(['git', *args], cwd=ROOT, check=True, stdout=subprocess.PIPE,
                              env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1')).stdout

    revision = git('rev-parse', '--verify', 'HEAD^{commit}').decode('ascii').strip()
    if not re.fullmatch(r'(?:[a-f0-9]{40}|[a-f0-9]{64})', revision):
        raise ValueError('invalid source revision')
    required = DESKTOP_FILES | {name for name in STATIC if not name.startswith('packaging/')}
    inputs = {name for name in required if not name.startswith('proxy_workbench/')}
    raw = git('archive', '--format=tar', revision, '--', 'proxy_workbench', *sorted(inputs))
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as archive:
        for item in archive:
            if item.name not in required and not SOURCE.fullmatch(item.name):
                continue
            if not item.isfile():
                raise ValueError('Desktop inputs must be regular files')
            path = folder / item.name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as output:
                shutil.copyfileobj(archive.extractfile(item), output)
            required.discard(item.name)
    if required:
        raise ValueError(f'missing Desktop files: {sorted(required)}')
    return revision


def stage_desktop(target, public, desktop):
    """Publish a complete PyInstaller source tree without replacing an earlier one."""
    from proxy_workbench.base import local_files as files

    if desktop is None:
        raise ValueError('Desktop builds require both publisher keys')
    _validate(public, desktop)
    target = files.local_path(target)
    if os.path.lexists(target):
        raise FileExistsError('Desktop source path already exists')
    if target.resolve().is_relative_to(ROOT):
        raise ValueError('choose a new Desktop source directory outside this checkout')
    parent = target.parent
    before = parent.lstat()
    with files._directory(parent) as fd, tempfile.TemporaryDirectory(dir=parent, prefix='.desktop-') as name:
        staged = Path(name) / 'source'
        staged.mkdir(mode=0o700)
        active = staged.lstat()
        revision = _desktop_files(staged)
        _pin(staged, MODULE, public)
        _pin(staged, DESKTOP_MODULE, desktop)
        if (not os.path.samestat(before, files.local_path(target).parent.lstat())
                or fd is not None and not os.path.samestat(before, os.fstat(fd))
                or not os.path.samestat(active, staged.lstat())):
            raise ValueError('Desktop staging directory changed')
        files._publish(fd, staged if fd is None else staged.relative_to(parent), target if fd is None else target.name)
    return revision


def build(public, output, *, desktop=None):
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        pinned = stage(folder, public, desktop=desktop)
        desktop_code = (folder / DESKTOP_MODULE).read_bytes()
        subprocess.run([sys.executable, '-I', '-c',
                        "from setuptools.build_meta import build_wheel; build_wheel('dist')"],
                       cwd=folder, check=True)
        wheel, = (folder / 'dist').glob('*.whl')
        repeat_build.level_zip(wheel)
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
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument('--out-dir', type=Path, help='private wheel directory')
    output.add_argument('--desktop-source', type=Path, help='new PyInstaller source directory from local Git HEAD')
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    try:
        public = read_publisher(args.public_key_file, args.publisher_sha256)
        if (args.desktop_key_file is None) != (args.desktop_key_sha256 is None):
            raise ValueError('specify both Desktop key options together')
        desktop = (read_publisher(args.desktop_key_file, args.desktop_key_sha256)
                   if args.desktop_key_file is not None else None)
        if args.desktop_source is not None:
            revision = stage_desktop(args.desktop_source, public, desktop)
            print(f'{args.desktop_source}  source={revision}  publisher={args.publisher_sha256}  '
                  f'desktop_publisher={args.desktop_key_sha256}')
            return
        wheel = build(public, args.out_dir, desktop=desktop)
    except (ValueError, OSError, NotImplementedError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        parser.error(str(exc))
    if desktop is not None:
        print(f'desktop_publisher={args.desktop_key_sha256}')
    print(f'{wheel}  publisher={args.publisher_sha256}  wheel_sha256={hashlib.sha256(wheel.read_bytes()).hexdigest()}')


if __name__ == '__main__':
    main()
