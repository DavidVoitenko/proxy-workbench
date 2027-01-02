"""Build reproducible .deb and .rpm packages from a ready frozen Linux AppDir or AppImage."""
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
import stat
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
try:
    from proxy_workbench.base.branding import PRODUCT_VERSION
finally:
    sys.path.pop(0)

FILE_TIME = 315532800  # 1980-01-01T00:00:00Z
DEB_ARCH = {'x86_64': 'amd64', 'arm64': 'arm64', 'aarch64': 'arm64'}
RPM_ARCH = {'x86_64': 'x86_64', 'arm64': 'aarch64', 'aarch64': 'aarch64'}
CANON_ARCH = {'x86_64': 'x86_64', 'arm64': 'arm64', 'aarch64': 'arm64'}
INSTALLED_MARKER = 'usr/share/proxy-workbench/installed-package'
ICON_SOURCE = ROOT / 'proxy_workbench' / 'tray' / 'app-icon.png'

WRAPPER = (
    '#!/bin/sh\n'
    'set -eu\n'
    'APPDIR=/opt/proxy-workbench\n'
    'export APPDIR\n'
    'unset PYTHONHOME PYTHONPATH APPIMAGE ARGV0 OWD\n'
    'exec /opt/proxy-workbench/usr/bin/proxy-workbench "$@"\n'
).encode('utf-8')

DESKTOP_ENTRY = (
    '[Desktop Entry]\n'
    'Type=Application\n'
    'Name=Proxy Workbench\n'
    'Comment=Free VPN and free proxies, open source\n'
    'Comment[ru]=Бесплатный VPN и бесплатные прокси с открытым кодом\n'
    'Exec=/usr/bin/proxy-workbench\n'
    'Icon=proxy-workbench\n'
    'Categories=Network;\n'
    'Terminal=false\n'
    'StartupWMClass=proxy-workbench\n'
).encode('utf-8')

REFRESH_MENUS = (
    'if command -v update-desktop-database >/dev/null 2>&1; then\n'
    '    update-desktop-database -q /usr/share/applications || true\n'
    'fi\n'
    'if command -v gtk-update-icon-cache >/dev/null 2>&1; then\n'
    '    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true\n'
    'fi\n'
)

RESTORE_PROXIES = (
    'restore_user_proxy() {\n'
    '    user="$1"\n'
    '    uid="$2"\n'
    '    home="$3"\n'
    '    [ -x /usr/bin/proxy-workbench ] || return 0\n'
    '    [ -n "$home" ] && [ -d "$home" ] && [ ! -L "$home" ] || return 0\n'
    '    journal="$home/.proxy-workbench/system-proxy/system-proxy-recovery.json"\n'
    '    entry="$home/.config/autostart/proxy-workbench-restore-proxy.desktop"\n'
    '    if [ ! -e "$journal" ] && [ ! -e "$entry" ]; then\n'
    '        return 0\n'
    '    fi\n'
    '    runtime="/run/user/$uid"\n'
    '    bus="unix:path=$runtime/bus"\n'
    '    if [ -S "$runtime/bus" ]; then\n'
    '        if command -v runuser >/dev/null 2>&1; then\n'
    '            runuser -u "$user" -- env HOME="$home" XDG_RUNTIME_DIR="$runtime" '
    'DBUS_SESSION_BUS_ADDRESS="$bus" /usr/bin/proxy-workbench --restore-system-proxy >/dev/null 2>&1 || true\n'
    '        elif command -v su >/dev/null 2>&1; then\n'
    '            su -s /bin/sh - "$user" -c "XDG_RUNTIME_DIR=/run/user/$uid '
    'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus '
    'exec /usr/bin/proxy-workbench --restore-system-proxy" >/dev/null 2>&1 || true\n'
    '        fi\n'
    '    else\n'
    '        if command -v runuser >/dev/null 2>&1; then\n'
    '            runuser -u "$user" -- env HOME="$home" '
    '/usr/bin/proxy-workbench --restore-system-proxy >/dev/null 2>&1 || true\n'
    '        elif command -v su >/dev/null 2>&1; then\n'
    '            su -s /bin/sh - "$user" -c \'exec /usr/bin/proxy-workbench --restore-system-proxy\' '
    '>/dev/null 2>&1 || true\n'
    '        fi\n'
    '    fi\n'
    '}\n'
    'if [ -r /etc/passwd ]; then\n'
    '    while IFS=: read -r pwb_user _ pwb_uid _ _ pwb_home _; do\n'
    '        case "$pwb_uid" in\n'
    '            ""|*[!0-9]*) continue ;;\n'
    '        esac\n'
    '        if [ "$pwb_uid" -ge 1000 ] && [ "$pwb_uid" -lt 65534 ]; then\n'
    '            restore_user_proxy "$pwb_user" "$pwb_uid" "$pwb_home"\n'
    '        fi\n'
    '    done < /etc/passwd\n'
    'fi\n'
)

DEB_POSTINST = ('#!/bin/sh\nset -eu\n' + REFRESH_MENUS).encode('utf-8')
DEB_POSTRM = ('#!/bin/sh\nset -eu\n' + REFRESH_MENUS).encode('utf-8')
DEB_PRERM = (
    '#!/bin/sh\n'
    'set -eu\n'
    'case "${1:-}" in\n'
    '    remove|purge)\n'
    + RESTORE_PROXIES +
    '        ;;\n'
    'esac\n'
    'exit 0\n'
).encode('utf-8')


def deb_name(version: str, arch: str) -> str:
    return f'proxy-workbench_{version}_{DEB_ARCH[arch]}.deb'


def rpm_name(version: str, arch: str) -> str:
    return f'proxy-workbench-{version}-1.{RPM_ARCH[arch]}.rpm'


def _ar_member(name: str, data: bytes) -> bytes:
    header = (
        f'{name:<16}{FILE_TIME:<12}{0:<6}{0:<6}{0o100644:<8o}{len(data):<10}`\n'
    ).encode('ascii')
    if len(header) != 60:
        raise ValueError(f'invalid ar header for {name}')
    pad = b'\n' if len(data) % 2 else b''
    return header + data + pad


def _tar_gz_bytes(entries: list[tuple[str, bytes | None, int]]) -> bytes:
    """Create a deterministic gzip-compressed tar archive from (path, data_or_None_for_dir, mode)."""
    buffer = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=buffer, mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode='w', format=tarfile.GNU_FORMAT) as archive:
            for rel_path, data, mode in sorted(entries, key=lambda item: item[0]):
                info = tarfile.TarInfo(name=rel_path)
                info.mtime = FILE_TIME
                info.uid = 0
                info.gid = 0
                info.uname = 'root'
                info.gname = 'root'
                if data is None:
                    info.type = tarfile.DIRTYPE
                    info.mode = mode
                    info.size = 0
                    archive.addfile(info)
                else:
                    info.type = tarfile.REGTYPE
                    info.mode = mode
                    info.size = len(data)
                    archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def _validate_version(version: str) -> str:
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}(?:(?:a|b|rc)[0-9]+)?', version):
        raise ValueError(f'invalid package version: {version}')
    return version


def _collect_appdir_entries(appdir: Path, icon_path: Path) -> list[tuple[str, bytes | None, int]]:
    """Collect normalized package filesystem entries (leading './' for dpkg compatibility)."""
    binary = appdir / 'usr' / 'bin' / 'proxy-workbench'
    if not binary.is_file():
        raise ValueError(f'missing frozen executable: {binary}')

    files: dict[str, tuple[bytes, int]] = {}
    dirs: set[str] = {
        '.',
        './opt',
        './opt/proxy-workbench',
        './opt/proxy-workbench/usr',
        './opt/proxy-workbench/usr/bin',
        './opt/proxy-workbench/usr/share',
        './opt/proxy-workbench/usr/share/proxy-workbench',
        './usr',
        './usr/bin',
        './usr/share',
        './usr/share/applications',
        './usr/share/icons',
        './usr/share/icons/hicolor',
        './usr/share/icons/hicolor/256x256',
        './usr/share/icons/hicolor/256x256/apps',
        './usr/share/doc',
        './usr/share/doc/proxy-workbench',
    }

    def add_file(pkg_rel: str, data: bytes, mode: int) -> None:
        norm = './' + pkg_rel.lstrip('./')
        parts = Path(norm).parts
        for idx in range(1, len(parts)):
            parent = './' + '/'.join(parts[1:idx]) if idx > 1 else '.'
            dirs.add(parent)
        files[norm] = (data, mode)

    # Copy usr/bin/* (proxy-workbench + sibling mihomo-* core and notices)
    bin_dir = appdir / 'usr' / 'bin'
    for item in sorted(bin_dir.iterdir()):
        if not item.is_file() or item.is_symlink():
            continue
        mode = 0o755 if item.name == 'proxy-workbench' or item.name.startswith('mihomo-') else 0o644
        add_file(f'opt/proxy-workbench/usr/bin/{item.name}', item.read_bytes(), mode)

    # License and third-party notices
    license_file = appdir / 'LICENSE'
    if not license_file.is_file():
        license_file = ROOT / 'LICENSE'
    if license_file.is_file():
        lic_data = license_file.read_bytes()
        add_file('opt/proxy-workbench/LICENSE', lic_data, 0o644)
        add_file('usr/share/doc/proxy-workbench/copyright', lic_data, 0o644)
    notices_dir = appdir / 'usr' / 'share' / 'licenses' / 'proxy-workbench'
    if notices_dir.is_dir():
        for item in sorted(notices_dir.iterdir()):
            if item.is_file() and not item.is_symlink():
                add_file(f'opt/proxy-workbench/usr/share/licenses/proxy-workbench/{item.name}', item.read_bytes(), 0o644)

    # Installed-package marker so linux_portable.py uses user XDG profile instead of /opt/*.profile
    add_file(f'opt/proxy-workbench/{INSTALLED_MARKER}', b'installed-package\n', 0o644)

    # System entry point, menu entry and 256x256 icon
    add_file('usr/bin/proxy-workbench', WRAPPER, 0o755)
    add_file('usr/share/applications/proxy-workbench.desktop', DESKTOP_ENTRY, 0o644)
    app_icon = appdir / 'proxy-workbench.png'
    icon_bytes = app_icon.read_bytes() if app_icon.is_file() else icon_path.read_bytes()
    add_file('usr/share/icons/hicolor/256x256/apps/proxy-workbench.png', icon_bytes, 0o644)

    entries: list[tuple[str, bytes | None, int]] = [(d, None, 0o755) for d in sorted(dirs)]
    for path in sorted(files):
        data, mode = files[path]
        entries.append((path, data, mode))
    return entries


def _write_with_sha256(target: Path, data: bytes) -> dict:
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    tmp = None
    try:
        fd, raw_name = tempfile.mkstemp(dir=target.parent, prefix='.pwb-pkg-')
        tmp = Path(raw_name)
        with os.fdopen(fd, 'wb') as stream:
            os.fchmod(stream.fileno(), 0o644)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, target)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    sha_path = target.with_name(target.name + '.sha256')
    sha_path.write_text(f'{digest}  {target.name}\n', encoding='ascii', newline='\n')
    return {'file': target.name, 'bytes': len(data), 'sha256': digest}


def build_deb(appdir: Path, out_dir: Path, *, version: str, arch: str, icon_path: Path = ICON_SOURCE) -> dict:
    version = _validate_version(version)
    arch = CANON_ARCH[arch]
    data_entries = _collect_appdir_entries(appdir, icon_path)
    installed_bytes = sum(len(data) for _, data, _ in data_entries if data is not None)
    installed_kb = max(1, (installed_bytes + 1023) // 1024)

    control_text = (
        f'Package: proxy-workbench\n'
        f'Version: {version}\n'
        f'Section: net\n'
        f'Priority: optional\n'
        f'Architecture: {DEB_ARCH[arch]}\n'
        f'Installed-Size: {installed_kb}\n'
        f'Maintainer: Proxy Workbench <contact@proxyworkbench.com>\n'
        f'Homepage: https://proxyworkbench.com/\n'
        f'Description: Free VPN and free proxies, open source\n'
        f' Finds public proxies, checks them against your sites and serves the working ones.\n'
        f' Supports one-click system proxy on GNOME-family desktops and KDE Plasma.\n'
    ).encode('utf-8')

    md5_lines = []
    for path, data, _ in data_entries:
        if data is not None:
            digest = hashlib.md5(data).hexdigest()  # Debian control metadata format requires MD5.
            md5_lines.append(f'{digest}  {path.lstrip("./")}\n')
    md5sums = ''.join(sorted(md5_lines)).encode('ascii')

    control_tar = _tar_gz_bytes([
        ('.', None, 0o755),
        ('./control', control_text, 0o644),
        ('./md5sums', md5sums, 0o644),
        ('./postinst', DEB_POSTINST, 0o755),
        ('./postrm', DEB_POSTRM, 0o755),
        ('./prerm', DEB_PRERM, 0o755),
    ])
    data_tar = _tar_gz_bytes(data_entries)
    ar_bytes = (
        b'!<arch>\n'
        + _ar_member('debian-binary', b'2.0\n')
        + _ar_member('control.tar.gz', control_tar)
        + _ar_member('data.tar.gz', data_tar)
    )
    target = out_dir / deb_name(version, arch)
    receipt = _write_with_sha256(target, ar_bytes)
    return dict(receipt, format='deb', arch=arch, version=version)


def render_rpm_spec(version: str, arch: str, payload_dir: Path) -> str:
    version = _validate_version(version)
    rpm_arch = RPM_ARCH[arch]
    return (
        '%define _source_date_epoch_from_changelog 0\n'
        '%define clamp_mtime_to_source_date_epoch 1\n'
        '%define use_source_date_epoch_as_buildtime 1\n'
        '%define _buildhost reproducible\n'
        '%define _build_id_links none\n'
        '%define debug_package %{nil}\n'
        '%global __brp_strip %{nil}\n'
        '%global __brp_strip_comment_note %{nil}\n'
        '%global __brp_strip_static_archive %{nil}\n'
        '%global __os_install_post %{nil}\n'
        'AutoReqProv: no\n'
        '\n'
        'Name: proxy-workbench\n'
        f'Version: {version}\n'
        'Release: 1\n'
        'Summary: Free VPN and free proxies, open source\n'
        'License: AGPL-3.0-only\n'
        'URL: https://proxyworkbench.com/\n'
        f'BuildArch: {rpm_arch}\n'
        '\n'
        '%description\n'
        'Finds public proxies, checks them against your sites and serves the working ones.\n'
        'Supports one-click system proxy on GNOME-family desktops and KDE Plasma.\n'
        '\n'
        '%install\n'
        'rm -rf %{buildroot}\n'
        f'cp -a "{payload_dir}/." "%{{buildroot}}/"\n'
        '\n'
        '%post\n'
        + REFRESH_MENUS +
        '\n'
        '%preun\n'
        'if [ "$1" -eq 0 ]; then\n'
        + RESTORE_PROXIES +
        'fi\n'
        '\n'
        '%postun\n'
        + REFRESH_MENUS +
        '\n'
        '%files\n'
        '/opt/proxy-workbench\n'
        '/usr/bin/proxy-workbench\n'
        '/usr/share/applications/proxy-workbench.desktop\n'
        '/usr/share/icons/hicolor/256x256/apps/proxy-workbench.png\n'
        '/usr/share/doc/proxy-workbench/copyright\n'
    )


def _stage_payload(appdir: Path, stage_root: Path, icon_path: Path = ICON_SOURCE) -> None:
    for rel, data, mode in _collect_appdir_entries(appdir, icon_path):
        target = stage_root / rel.lstrip('./')
        if data is None:
            target.mkdir(parents=True, exist_ok=True)
            target.chmod(mode)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            target.chmod(mode)
        os.utime(target, (FILE_TIME, FILE_TIME))


def build_rpm(appdir: Path, out_dir: Path, *, version: str, arch: str,
              icon_path: Path = ICON_SOURCE, write_spec_only: Path | None = None) -> dict:
    version = _validate_version(version)
    arch = CANON_ARCH[arch]
    if write_spec_only is not None:
        spec_text = render_rpm_spec(version, arch, Path('/tmp/pwb-payload'))
        write_spec_only.parent.mkdir(parents=True, exist_ok=True)
        write_spec_only.write_text(spec_text, encoding='utf-8')
        return {'format': 'rpm-spec', 'arch': arch, 'version': version, 'spec': str(write_spec_only)}
    rpmbuild = shutil.which('rpmbuild')
    if not rpmbuild:
        raise RuntimeError('rpmbuild is required to build .rpm packages (use --write-spec on non-Linux hosts)')
    with tempfile.TemporaryDirectory(prefix='pwb-rpm-') as work:
        topdir = Path(work) / 'rpmbuild'
        for sub in ('BUILD', 'BUILDROOT', 'RPMS', 'SOURCES', 'SPECS', 'SRPMS'):
            (topdir / sub).mkdir(parents=True)
        payload = Path(work) / 'payload'
        _stage_payload(appdir, payload, icon_path)
        spec_path = topdir / 'SPECS' / 'proxy-workbench.spec'
        spec_path.write_text(render_rpm_spec(version, arch, payload), encoding='utf-8')
        env = dict(os.environ, SOURCE_DATE_EPOCH=str(FILE_TIME), TZ='UTC', LC_ALL='C.UTF-8')
        subprocess.run(
            [rpmbuild, '-bb', '--define', f'_topdir {topdir}', '--target', RPM_ARCH[arch], str(spec_path)],
            check=True, env=env,
        )
        built = list((topdir / 'RPMS').rglob('*.rpm'))
        if len(built) != 1:
            raise RuntimeError(f'expected one built RPM, found {built}')
        target = out_dir / rpm_name(version, arch)
        receipt = _write_with_sha256(target, built[0].read_bytes())
        return dict(receipt, format='rpm', arch=arch, version=version)


def _unpack_appimage(image: Path, dest: Path) -> Path:
    unsquashfs = shutil.which('unsquashfs')
    if not unsquashfs:
        raise RuntimeError('unsquashfs is required to extract an AppImage')
    with image.open('rb') as stream:
        data = stream.read(64)
    if len(data) < 64 or data[:7] != b'\x7fELF\x02\x01\x01' or data[8:11] != b'AI\x02':
        raise ValueError('not a type-2 AppImage')
    import struct
    offset = struct.unpack_from('<Q', data, 40)[0]
    stride, count = struct.unpack_from('<HH', data, 58)
    if stride != 64 or not count:
        raise ValueError('invalid type-2 AppImage ELF section table')
    fs_offset = offset + stride * count
    appdir = dest / 'Workbench.AppDir'
    subprocess.run([unsquashfs, '-no-progress', '-offset', str(fs_offset), '-dest', str(appdir), str(image)],
                   check=True, stdout=subprocess.DEVNULL, umask=0o022)
    return appdir


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--appdir', type=Path, help='ready frozen AppDir')
    src.add_argument('--appimage', type=Path, help='ready type-2 AppImage')
    parser.add_argument('--format', choices=('deb', 'rpm', 'all'), default='all')
    parser.add_argument('--arch', choices=('x86_64', 'arm64', 'aarch64'), required=True)
    parser.add_argument('--version', default=PRODUCT_VERSION)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--write-spec', type=Path, help='write RPM .spec only without invoking rpmbuild')
    args = parser.parse_args(argv)
    arch = CANON_ARCH[args.arch]
    results = []
    with tempfile.TemporaryDirectory(prefix='pwb-pkg-src-') as work:
        appdir = _unpack_appimage(args.appimage, Path(work)) if args.appimage else args.appdir
        if args.format in ('deb', 'all'):
            results.append(build_deb(appdir, args.out, version=args.version, arch=arch))
        if args.format in ('rpm', 'all'):
            results.append(build_rpm(appdir, args.out, version=args.version, arch=arch,
                                     write_spec_only=args.write_spec))
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
