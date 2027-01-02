"""Pack the finished Linux program as a .deb for Debian, Ubuntu, Mint and Kali and as an .rpm for Fedora and openSUSE.

    python packaging/linux_packages/build.py --appimage dist/x.AppImage --arch x86_64 --out packages

Nothing is compiled again: both packages hold the very program of the AppImage, in /opt/proxy-workbench, with a command, an
entry in the menu and an icon. The same input gives the same bytes. `rpmbuild` makes the .rpm, and the .deb needs no tool
of Debian. Beside each file lies its `.sha256`.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]

from linux_portable import INSTALLED  # noqa: E402
from proxy_workbench.base.branding import PRODUCT_VERSION  # noqa: E402

#: 1980-01-01, the date of the files in all our packages.
TIME = 315532800
#: The name of the processor in our files: in Debian, in Fedora, and its number in the program itself.
ARCHES = {'x86_64': ('amd64', 'x86_64', 62), 'arm64': ('arm64', 'aarch64', 183)}
#: The program is frozen on Ubuntu 22.04, see build_appimage_release.py. An older system says so before the installation.
GLIBC = '2.35'
HOME = 'opt/proxy-workbench'
COMMAND = 'usr/bin/proxy-workbench'
MENU = 'usr/share/applications/proxy-workbench.desktop'
ICON = 'usr/share/icons/hicolor/256x256/apps/proxy-workbench.png'
COPYRIGHT = 'usr/share/doc/proxy-workbench/copyright'
SUMMARY = 'Free VPN and free proxies, open source'
TEXT = '''Opens sites through free or your own VPN servers, finds working proxies
and checks them. The window opens in your browser.'''
#: Shared with pacman. The package for Arch is built at home from PKGBUILD.
SCRIPT = Path(__file__).with_name('proxy-workbench.install')


def functions():
    """The shell functions of `proxy-workbench.install` without the names that only pacman calls."""
    return SCRIPT.read_text(encoding='utf-8').partition('\npost_install()')[0] + '\n'


def content(appdir, kind):
    """Every file of the package by its path: the bytes and the mode, or the target of a link."""
    program = appdir / COMMAND
    # The program reads the first word, see `desktop.updates.self_install`. Then it offers the next version of this kind.
    files = {f'{HOME}/{INSTALLED}': (f'{kind} package. The files in this folder belong to the package manager.\n'.encode(), 0o644)}
    for path in sorted(program.parent.iterdir()):
        files[f'{HOME}/usr/bin/{path.name}'] = path.read_bytes(), 0o755 if os.access(path, os.X_OK) else 0o644
    for path in sorted((appdir / 'usr/share/licenses/proxy-workbench').iterdir()):
        files[f'usr/share/doc/proxy-workbench/{path.name}'] = path.read_bytes(), 0o644
    files[COPYRIGHT] = (appdir / 'LICENSE').read_bytes(), 0o644
    files[MENU] = (appdir / 'proxy-workbench.desktop').read_bytes().replace(b'Exec=AppRun\n', f'Exec=/{COMMAND}\n'.encode()), 0o644
    files[ICON] = (appdir / 'proxy-workbench.png').read_bytes(), 0o644
    files[COMMAND] = f'/{HOME}/{COMMAND}', None
    return files


def _check(appdir, arch):
    """Whether this is the finished program for this processor, and not a folder of the sources."""
    with (appdir / COMMAND).open('rb') as stream:
        head = stream.read(20)
    if head[:4] != b'\x7fELF' or int.from_bytes(head[18:20], 'little') != ARCHES[arch][2]:
        raise ValueError(f'The program in {appdir} is not one for {arch}.')


def _tar(rows):
    """A .tar.gz that depends on nothing but `rows`: names with bytes and a mode, or a link."""
    packed = io.BytesIO()
    folders = {str(parent) for name in rows for parent in Path('.', name).parents} - {'.'}
    with gzip.GzipFile(filename='', mode='wb', fileobj=packed, mtime=0) as plain, \
            tarfile.open(fileobj=plain, mode='w', format=tarfile.GNU_FORMAT) as archive:
        for name in sorted({*rows, *folders, ''}):
            info = tarfile.TarInfo('./' + name)
            info.mtime, info.uname, info.gname = TIME, 'root', 'root'
            data, mode = rows.get(name, (None, 0o755))
            if data is None:
                info.type, info.mode = tarfile.DIRTYPE, mode
                archive.addfile(info)
            elif mode is None:
                info.type, info.linkname, info.mode = tarfile.SYMTYPE, data, 0o777
                archive.addfile(info)
            else:
                info.size, info.mode = len(data), mode
                archive.addfile(info, io.BytesIO(data))
    return packed.getvalue()


def build_deb(appdir, out, version, arch):
    """https://man7.org/linux/man-pages/man5/deb.5.html: an `ar` archive with two tar files."""
    rows = content(appdir, 'deb')
    plain = {name: data for name, (data, mode) in rows.items() if mode is not None}
    control = {
        'control': f'''Package: proxy-workbench
Version: {version}
Section: net
Priority: optional
Architecture: {ARCHES[arch][0]}
Installed-Size: {sum(map(len, plain.values())) // 1024 + 1}
Depends: libc6 (>= {GLIBC})
Maintainer: Proxy Workbench <contact@proxyworkbench.com>
Homepage: https://proxyworkbench.com/
Description: {SUMMARY}
''' + ''.join(f' {line}\n' for line in TEXT.splitlines()),
        'md5sums': ''.join(f'{hashlib.md5(data).hexdigest()}  {name}\n' for name, data in sorted(plain.items())),
        'postinst': f'#!/bin/sh\n{functions()}_pwb_menus\n',
        'prerm': f'#!/bin/sh\n{functions()}if [ "$1" = remove ]; then _pwb_leave; fi\n',
        'postrm': f'#!/bin/sh\n{functions()}_pwb_menus\n',
    }
    members = {
        'debian-binary': b'2.0\n',
        'control.tar.gz': _tar({name: (text.encode(), 0o644 if name in ('control', 'md5sums') else 0o755)
                                for name, text in control.items()}),
        'data.tar.gz': _tar(rows),
    }
    data = b'!<arch>\n'
    for name, body in members.items():
        data += f'{name:<16}{TIME:<12}{0:<6}{0:<6}{0o100644:<8o}{len(body):<10}`\n'.encode() + body + b'\n' * (len(body) % 2)
    return _write(out / f'proxy-workbench_{version}_{ARCHES[arch][0]}.deb', data)


def spec(version, arch, payload, names):
    """The recipe for `rpmbuild`. Our program is finished, so nothing in it may be stripped or looked through."""
    shared = functions().replace('%', '%%')
    return f'''%define _build_id_links none
%define debug_package %{{nil}}
%define __os_install_post %{{nil}}
%define _buildhost localhost
%define use_source_date_epoch_as_buildtime 1
%define clamp_mtime_to_source_date_epoch 1
%define source_date_epoch_from_changelog 0
%define _binary_payload w6.gzdio
AutoReqProv: no
Name: proxy-workbench
Version: {version}
Release: 1
Summary: {SUMMARY}
License: AGPL-3.0-only
URL: https://proxyworkbench.com/
Requires: glibc >= {GLIBC}

%description
{TEXT}

%install
mkdir -p %{{buildroot}}
cp -a {payload}/. %{{buildroot}}/

%post
{shared}_pwb_menus

%preun
{shared}if [ "$1" = 0 ]; then _pwb_leave; fi

%postun
{shared}_pwb_menus

%files
%defattr(-,root,root,-)
/{HOME}
''' + ''.join(f'/{name}\n' for name in names if not name.startswith(HOME + '/'))


def build_rpm(appdir, out, version, arch):
    if not shutil.which('rpmbuild'):
        raise RuntimeError('rpmbuild is required for the .rpm.')
    with tempfile.TemporaryDirectory(prefix='pwb-rpm-') as work:
        payload, rows = Path(work).resolve() / 'payload', content(appdir, 'rpm')
        for name, (data, mode) in rows.items():
            path = payload / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if mode is None:
                path.symlink_to(data)
            else:
                path.write_bytes(data)
                path.chmod(mode)
        for path in [payload, *payload.rglob('*')]:
            if path.is_dir():
                path.chmod(0o755)
            os.utime(path, (TIME, TIME), follow_symlinks=False)
        recipe = Path(work, 'proxy-workbench.spec')
        recipe.write_text(spec(version, arch, payload, sorted(rows)), encoding='utf-8')
        subprocess.run(['rpmbuild', '-bb', '--quiet', '--target', f'{ARCHES[arch][1]}-linux', '--define', f'_topdir {work}/build',
                        str(recipe)], check=True, stdout=sys.stderr,
                       env=dict(os.environ, SOURCE_DATE_EPOCH=str(TIME), LC_ALL='C.UTF-8', TZ='UTC'))
        made, = Path(work, 'build/RPMS').rglob('*.rpm')
        return _write(out / f'proxy-workbench-{version}-1.{ARCHES[arch][1]}.rpm', made.read_bytes())


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path.write_bytes(data)
    path.with_name(path.name + '.sha256').write_bytes(f'{digest}  {path.name}\n'.encode())
    return {path.name: digest}


def unpack(image, folder):
    """The AppDir inside of a type-2 AppImage: a squashfs behind the sections of its starter."""
    with image.open('rb') as stream:
        head = stream.read(64)
    if len(head) < 64 or head[:4] != b'\x7fELF' or head[8:11] != b'AI\x02':
        raise ValueError(f'{image} is not a type-2 AppImage.')
    size, count = struct.unpack_from('<HH', head, 58)
    start = struct.unpack_from('<Q', head, 40)[0] + size * count
    subprocess.run(['unsquashfs', '-no-progress', '-offset', str(start), '-dest', str(folder), str(image)], check=True,
                   stdout=subprocess.DEVNULL)
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--appimage', type=Path, help='the finished AppImage')
    source.add_argument('--appdir', type=Path, help='its unpacked folder')
    parser.add_argument('--arch', choices=tuple(ARCHES), required=True)
    parser.add_argument('--format', choices=('all', 'deb', 'rpm'), default='all')
    parser.add_argument('--version', default=PRODUCT_VERSION)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}', args.version):
        parser.error('Only a release like 4.8.0 becomes a package.')
    made = {}
    with tempfile.TemporaryDirectory(prefix='pwb-packages-') as work:
        appdir = args.appdir or unpack(args.appimage, Path(work, 'AppDir'))
        _check(appdir, args.arch)
        for kind, build in (('deb', build_deb), ('rpm', build_rpm)):
            if args.format in ('all', kind):
                made |= build(appdir, args.out, args.version, args.arch)
    print(json.dumps(made, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
