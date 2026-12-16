"""Stage an AppDir or build a type-2 Linux AppImage from trusted local inputs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import tarfile
import tempfile

import build_linux_portable as source


APP_RUN = b'''#!/bin/sh
set -eu
APPDIR=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd)
export APPDIR
if ! command -v python3 >/dev/null 2>&1; then
    echo 'Proxy Workbench requires Python 3.11+ and its project dependencies.' >&2
    exit 2
fi
exec python3 -B -s "$APPDIR/usr/share/proxy-workbench/packaging/linux_portable.py" "$@"
'''
DESKTOP = b'''[Desktop Entry]
Type=Application
Name=Proxy Workbench
Exec=AppRun
Icon=proxy-workbench
Categories=Network;
Terminal=false
'''
MACHINES = {62: 'x86_64', 183: 'aarch64'}


def runtime_bytes(path, expected):
    if not expected or path is None:
        raise ValueError('supply a local type-2 runtime and its trusted SHA-256')
    if not stat.S_ISREG(path.lstat().st_mode) or not 64 <= path.stat().st_size <= 16 << 20:
        raise ValueError('invalid runtime file')
    with path.open('rb') as stream:
        data = stream.read((16 << 20) + 1)
    if hashlib.sha256(data).hexdigest() != expected.lower():
        raise ValueError('runtime SHA-256 mismatch')
    machine = int.from_bytes(data[18:20], 'little')
    if (data[:7] != b'\x7fELF\x02\x01\x01' or data[8:11] != b'AI\x02'
            or machine not in MACHINES or int.from_bytes(data[16:18], 'little') not in (2, 3)):
        raise ValueError('requires an ELF64 x86_64 or aarch64 type-2 AppImage runtime')
    # A type-2 runtime locates the filesystem at the end of its ELF sections.
    offset = struct.unpack_from('<Q', data, 40)[0]
    stride, count = struct.unpack_from('<HH', data, 58)
    if stride != 64 or not count or offset + stride * count != len(data):
        raise ValueError('runtime must end at the ELF section table, without an attached image')
    return data, MACHINES[machine]


def appdir(path):
    path.mkdir(mode=0o700)
    payload = path / 'usr/share/proxy-workbench'
    payload.parent.mkdir(parents=True)
    receipt = source.build(payload)
    (path / 'AppRun').write_bytes(APP_RUN)
    (path / 'AppRun').chmod(0o755)
    (path / 'proxy-workbench.desktop').write_bytes(DESKTOP)
    shutil.copyfile(payload / 'proxy_workbench/demo/assets/social-preview.png', path / 'proxy-workbench.png')
    return dict(receipt, format='AppDir', python_bundled=False)


def tools():
    return {name: shutil.which(name) for name in ('mksquashfs', 'unsquashfs')}


def build_image(destination, runtime, digest):
    binary, architecture = runtime_bytes(runtime, digest)
    programs = tools()
    if not all(programs.values()):
        raise ValueError('local squashfs-tools required: mksquashfs and unsquashfs')
    if os.path.lexists(destination):
        raise ValueError('destination already exists')
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.pwb-image-') as work:
        stage = Path(work).resolve()
        folder = stage / 'Workbench.AppDir'
        receipt = appdir(folder)
        payload = folder / 'usr/share/proxy-workbench'
        if 'def profile_base(' not in (payload / 'packaging/linux_portable.py').read_text(encoding='utf-8'):
            raise ValueError('Git HEAD lacks the AppImage profile launcher')
        # -all-root changes ownership. Every packaged source must remain
        # readable by ordinary users of the read-only mounted filesystem.
        for path in (folder, *folder.rglob('*')):
            path.chmod(0o755 if path.is_dir() or path.name == 'AppRun' else 0o644)
        squash = stage / 'payload.squashfs'
        subprocess.run([programs['mksquashfs'], folder, squash, '-noappend', '-all-root',
                        '-no-progress', '-comp', 'gzip'], check=True, stdout=subprocess.DEVNULL)
        image = stage / 'result.AppImage'
        with image.open('xb') as output, squash.open('rb') as source_file:
            if source_file.read(4) != b'hsqs':
                raise ValueError('invalid SquashFS header')
            source_file.seek(0)
            output.write(binary)
            shutil.copyfileobj(source_file, output)
            output.flush()
            os.fsync(output.fileno())
        # Read back the assembled image, without mounting it or executing it.
        restored = stage / 'restored'
        subprocess.run([programs['unsquashfs'], '-no-progress', '-offset', str(len(binary)),
                        '-dest', restored, image], check=True, stdout=subprocess.DEVNULL)
        members = {p.relative_to(folder) for p in folder.rglob('*')}
        if {p.relative_to(restored) for p in restored.rglob('*')} != members:
            raise ValueError('AppImage member mismatch')
        for name in members:
            path, copy = folder / name, restored / name
            if (copy.lstat().st_mode != path.lstat().st_mode
                    or (path.is_file() and copy.read_bytes() != path.read_bytes())):
                raise ValueError('AppImage content or mode mismatch')
        with image.open('rb') as stream:
            checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
        image.chmod(0o700)
        os.link(image, destination)
        return dict(receipt, format='AppImage type 2', arch=architecture,
                    sha256=checksum, runtime_sha256=digest.lower(), executed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--appdir', type=Path)
    mode.add_argument('--appimage', type=Path)
    parser.add_argument('--runtime', type=Path)
    parser.add_argument('--runtime-sha256')
    args = parser.parse_args()
    try:
        if args.check:
            programs = tools()
            arch = None
            if args.runtime or args.runtime_sha256:
                _, arch = runtime_bytes(args.runtime, args.runtime_sha256)
            ready = all(programs.values()) and arch is not None
            print(json.dumps(dict(ready=ready, runtime_arch=arch, tools=programs)))
            return 0 if ready else 1
        if args.appdir:
            result = appdir(args.appdir)
        else:
            result = build_image(args.appimage, args.runtime, args.runtime_sha256)
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
