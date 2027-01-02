"""Stage an AppDir or build a type-2 Linux AppImage from trusted local inputs."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile

import build_linux_portable as source
from linux_portable import check_dependencies
import notices
import pack_core
import package_files
from verify_portable_linux import verify_gnome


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
FROZEN_RUN = b'''#!/bin/sh
set -eu
APPDIR=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd)
export APPDIR
unset PYTHONHOME PYTHONPATH
exec "$APPDIR/usr/bin/proxy-workbench" "$@"
'''
DESKTOP = '''[Desktop Entry]
Type=Application
Name=Proxy Workbench
Comment=Free VPN and free proxies, open source
Comment[ru]=Бесплатный VPN и бесплатные прокси с открытым кодом
Exec=AppRun
Icon=proxy-workbench
Categories=Network;
Terminal=false
'''.encode()
MACHINES = {62: 'x86_64', 183: 'aarch64'}
#: 1980-01-01, the date of the files in all our packages.
FILE_TIME = '315532800'
CORES = {'x86_64': 'linux-amd64', 'aarch64': 'linux-arm64'}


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


def _metadata(path, payload, launcher):
    (path / 'AppRun').write_bytes(launcher)
    (path / 'AppRun').chmod(0o755)
    (path / 'proxy-workbench.desktop').write_bytes(DESKTOP)
    shutil.copyfile(payload / 'proxy_workbench/tray/app-icon.png', path / 'proxy-workbench.png')


def appdir(path, *, publishers=None):
    """Source-only developer staging. The released image uses frozen_appdir."""
    path.mkdir(mode=0o700)
    payload = path / 'usr/share/proxy-workbench'
    payload.parent.mkdir(parents=True)
    receipt = source.build(payload, publishers=publishers)
    _metadata(path, payload, APP_RUN)
    return dict(receipt, format='AppDir', python_bundled=False)


def freezer_available(arch):
    return (sys.platform == 'linux' and platform.machine() == arch
            and importlib.util.find_spec('PyInstaller') is not None)


def check_gnome_build():
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise ValueError('build the GNOME AppImage as an ordinary Linux user')
    if not shutil.which('glib-compile-schemas'):
        raise ValueError('GNOME build requires glib-compile-schemas')
    return verify_gnome()


def frozen_appdir(path, stage, arch, *, gnome=False, publishers=None):
    """Freeze the checked Git snapshot, never the developer's checkout or profile."""
    if not freezer_available(arch):
        raise ValueError(f'build on {arch} Linux with PyInstaller available in the build interpreter')
    if gnome:
        check_gnome_build()
    payload = stage / 'source'
    receipt = source.build(payload) if publishers is None else source.build(payload, publishers=publishers)
    launcher = payload / 'packaging/linux_portable.py'
    entry = launcher.read_bytes()
    if b'def frozen_main(' not in entry:
        raise ValueError('Git HEAD lacks the self-contained AppImage launcher')
    if gnome:
        if entry.count(b'GNOME_FLAVOR = False') != 1 or b'--check-gnome' not in entry:
            raise ValueError('Git HEAD lacks the GNOME AppImage probe')
        launcher = stage / 'gnome_entry.py'
        launcher.write_bytes(entry.replace(b'GNOME_FLAVOR = False', b'GNOME_FLAVOR = True'))
    check_dependencies(payload)
    path.mkdir(mode=0o700)
    binaries = path / 'usr/bin'
    binaries.mkdir(parents=True)
    # Match the existing single-file build, with the portable entry point
    # used by workers too. Collect only data admitted by the source builder.
    # -P -s instead of -I, which would also ignore PYTHONHASHSEED below.
    command = [sys.executable, '-P', '-s', '-B', '-m', 'PyInstaller', '--onefile', '--noupx',
               '--name', 'proxy-workbench', '--paths', str(payload), '--specpath', str(stage),
               '--workpath', str(stage / 'build'), '--distpath', str(binaries),
               '--hidden-import', 'keyring.backends.null',
               '--collect-data', 'tzdata',
               *(part for name in package_files.UNUSED for part in ('--exclude-module', name)),
               # The source builder admits UI and offline guide files through SOURCE, outside STATIC.
               '--add-data', f'{payload / "proxy_workbench/ui"}:proxy_workbench/ui',
               '--add-data', f'{payload / "proxy_workbench/guides"}:proxy_workbench/guides']
    if gnome:
        # Activate PyInstaller's GI hooks for native libraries, overrides,
        # typelibs, GIO modules and compiled schemas, even for lazy imports.
        for module in ('gi', 'gi._gi', 'gi.repository.GObject', 'gi.repository.GLib', 'gi.repository.Gio',
                       'proxy_workbench.desktop.linux_events', 'proxy_workbench.network.system_proxy_gnome'):
            command.extend(('--hidden-import', module))
    for module in package_files.frozen_imports(payload):
        command.extend(('--hidden-import', module))
    for name in (*sorted(source.STATIC), *package_files.SCRIPTS):
        relative = Path(source.bundle_name(name))
        if relative.parts[0] == 'proxy_workbench':
            command.extend(('--add-data', f'{payload / relative}:{relative.parent}'))
    # Python orders sets by a random number of each start. A fixed one gives the same program every time.
    subprocess.run([*command, launcher], cwd=payload, check=True, stdout=subprocess.DEVNULL,
                   env={k: v for k, v in os.environ.items() if not k.startswith('PYTHON')}
                   | {'PYTHONHASHSEED': '1', 'PYTHONDONTWRITEBYTECODE': '1'})
    program = binaries / 'proxy-workbench'
    with program.open('rb') as stream:
        header = stream.read(20)
    if (header[:7] != b'\x7fELF\x02\x01\x01'
            or MACHINES.get(int.from_bytes(header[18:20], 'little')) != arch):
        raise ValueError('frozen Linux application does not match the AppImage runtime')
    # The network component lies beside the program and not in it: a one-file
    # program would unpack another 20 MB at each start.
    pack_core.pack(CORES[arch], binaries)
    _metadata(path, payload, FROZEN_RUN)
    shutil.copyfile(payload / 'LICENSE', path / 'LICENSE')
    # An unknown licence ends the build here. The GNOME trial takes more of the system, and nobody publishes it.
    text = notices.appimage(stage / 'build', [payload, stage], strict=not gnome)
    folder = path / 'usr/share/licenses/proxy-workbench'
    folder.mkdir(parents=True)
    (folder / notices.licences.NAME).write_text(text, encoding='utf-8')
    if gnome:
        # Execute only the just-built payload, never the supplied AppImage runtime.
        receipt = dict(receipt, flavor='gnome', gnome_probe=verify_gnome(path))
    return dict(receipt, format='AppDir', python_bundled=True)


def tools():
    return {name: shutil.which(name) for name in ('mksquashfs', 'unsquashfs')}


def missing_build_tools():
    return [name for name in ('git', 'ldd', 'objdump', 'objcopy') if shutil.which(name) is None]


def build_image(destination, runtime, digest, *, gnome=False, publishers=None):
    binary, architecture = runtime_bytes(runtime, digest)
    programs = tools()
    if not all(programs.values()):
        raise ValueError('local squashfs-tools required: mksquashfs and unsquashfs')
    missing = missing_build_tools()
    if missing:
        raise ValueError('missing build tools on PATH: ' + ', '.join(missing))
    if os.path.lexists(destination):
        raise ValueError('destination already exists')
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix='.pwb-image-') as work:
        stage = Path(work).resolve()
        folder = stage / 'Workbench.AppDir'
        receipt = frozen_appdir(folder, stage, architecture, gnome=gnome, publishers=publishers)
        # -all-root changes ownership. Every packaged source must remain
        # readable by ordinary users of the read-only mounted filesystem.
        for path in (folder, *folder.rglob('*')):
            path.chmod(0o755 if path.is_dir() or path.name in ('AppRun', 'proxy-workbench') else 0o644)
        squash = stage / 'payload.squashfs'
        # Fixed dates, and no labels that some systems attach to files: everybody gets the same image. With the
        # variable of the same purpose in the environment, mksquashfs refuses the options.
        subprocess.run([programs['mksquashfs'], folder, squash, '-noappend', '-all-root', '-no-xattrs',
                        '-mkfs-time', FILE_TIME, '-all-time', FILE_TIME, '-no-progress', '-comp', 'gzip'],
                       check=True, stdout=subprocess.DEVNULL,
                       env={k: v for k, v in os.environ.items() if k != 'SOURCE_DATE_EPOCH'})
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
        # A strict umask of the user would take rights away from the copy, and the check of the rights below would fail.
        subprocess.run([programs['unsquashfs'], '-no-progress', '-offset', str(len(binary)),
                        '-dest', restored, image], check=True, stdout=subprocess.DEVNULL, umask=0o022)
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
    parser.add_argument('--gnome', action='store_true', help='require and verify GNOME desktop bindings')
    parser.add_argument('--runtime', type=Path)
    parser.add_argument('--runtime-sha256')
    source.publisher_options(parser)
    args = parser.parse_args()
    try:
        publishers = source.publisher_keys(args, building=not args.check)
        if args.check:
            programs = tools()
            arch = None
            if args.runtime or args.runtime_sha256:
                _, arch = runtime_bytes(args.runtime, args.runtime_sha256)
            freezer = freezer_available(arch)
            missing = missing_build_tools()
            ready = all(programs.values()) and freezer and not missing
            report = dict(runtime_arch=arch, tools=programs, freezer=freezer, missing_build_tools=missing)
            if args.gnome:
                try:
                    report['gnome_probe'] = check_gnome_build()
                except ValueError as exc:
                    report['gnome_error'] = str(exc)
                    ready = False
            print(json.dumps(dict(report, ready=ready)))
            return 0 if ready else 1
        if args.appdir:
            if args.gnome:
                parser.error('--gnome requires --check or --appimage')
            result = appdir(args.appdir, publishers=publishers)
        else:
            result = build_image(args.appimage, args.runtime, args.runtime_sha256,
                                 gnome=args.gnome, publishers=publishers)
    except (OSError, ValueError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
