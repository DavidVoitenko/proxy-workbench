"""Verify install, upgrade, proxy-restoring removal, and zero leftovers for .deb, .rpm, and Arch PKGBUILD."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

INSTALLED_PATHS = (
    Path('/opt/proxy-workbench'),
    Path('/usr/bin/proxy-workbench'),
    Path('/usr/share/applications/proxy-workbench.desktop'),
    Path('/usr/share/icons/hicolor/256x256/apps/proxy-workbench.png'),
)


def _run(*cmd: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, check=check, text=True, capture_output=True)


def _seed_kde_recovery(home: Path, port: int = 18899) -> Path:
    cfg = home / '.config'
    autostart = cfg / 'autostart'
    state = home / '.proxy-workbench' / 'system-proxy'
    autostart.mkdir(parents=True, exist_ok=True)
    state.mkdir(parents=True, exist_ok=True)
    cfg.chmod(0o700)
    autostart.chmod(0o700)
    state.chmod(0o700)
    kioslaverc = cfg / 'kioslaverc'
    kioslaverc.write_bytes(
        f'[Proxy Settings]\nProxyType=1\nhttpProxy=http://127.0.0.1:{port}\nhttpsProxy=http://127.0.0.1:{port}\n'.encode()
    )
    kioslaverc.chmod(0o600)
    scope = f'kde:{os.stat(home).st_uid}:{cfg}:{os.stat(cfg).st_dev}:{os.stat(cfg).st_ino}'
    body = {
        'before': {'ProxyType': '0', 'file': True, 'group': True},
        'platform': 'kde',
        'port': port,
        'scope': hashlib.sha256(scope.encode('utf-8')).hexdigest(),
        'version': 1,
    }
    payload = json.dumps(body, sort_keys=True, separators=(',', ':')).encode('ascii')
    journal = state / 'system-proxy-recovery.json'
    journal.write_bytes(hashlib.sha256(payload).hexdigest().encode('ascii') + b'\n' + payload)
    journal.chmod(0o600)
    entry = autostart / 'proxy-workbench-restore-proxy.desktop'
    entry.write_text(
        '[Desktop Entry]\nType=Application\nExec=/usr/bin/proxy-workbench --restore-system-proxy\n'
        'X-Proxy-Workbench-Recovery=true\n',
        encoding='utf-8',
    )
    entry.chmod(0o600)
    return kioslaverc


def _installed_package_version(kind: str) -> str:
    if kind == 'deb':
        return _run('dpkg-query', '-W', '-f=${Version}', 'proxy-workbench').stdout.strip()
    if kind == 'rpm':
        return _run('rpm', '-q', '--qf', '%{VERSION}', 'proxy-workbench').stdout.strip()
    parts = _run('pacman', '-Q', 'proxy-workbench').stdout.strip().split()
    return parts[1] if len(parts) >= 2 else ''


def _verify_installed(kind: str, version: str, user: str, home: Path) -> None:
    for path in INSTALLED_PATHS:
        if not path.exists():
            raise RuntimeError(f'missing installed path: {path}')
    desktop = Path('/usr/share/applications/proxy-workbench.desktop').read_text(encoding='utf-8')
    if 'Exec=/usr/bin/proxy-workbench' not in desktop or 'Icon=proxy-workbench' not in desktop:
        raise RuntimeError('invalid desktop entry')
    pkg_version = _installed_package_version(kind)
    if pkg_version != version:
        raise RuntimeError(f'expected installed package version {version}, got: {pkg_version!r}')
    out = _run('runuser', '-u', user, '--', 'env', f'HOME={home}', '/usr/bin/proxy-workbench', '--version').stdout
    if not out.startswith('Proxy Workbench '):
        raise RuntimeError(f'unexpected binary --version output: {out!r}')
    if Path('/opt/proxy-workbench.profile').exists():
        raise RuntimeError('installed package created a portable profile in /opt')


def _verify_removed(kioslaverc: Path, home: Path) -> None:
    for path in INSTALLED_PATHS:
        if path.exists() or path.is_symlink():
            raise RuntimeError(f'leftover after removal: {path}')
    content = kioslaverc.read_text(encoding='utf-8')
    if 'ProxyType=0' not in content or 'httpProxy=http://127.0.0.1:' in content:
        raise RuntimeError(f'proxy was not restored on removal: {content!r}')
    if (home / '.proxy-workbench/system-proxy/system-proxy-recovery.json').exists():
        raise RuntimeError('recovery journal remained after removal')
    if (home / '.config/autostart/proxy-workbench-restore-proxy.desktop').exists():
        raise RuntimeError('one-time recovery autostart entry remained after removal')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kind', choices=('deb', 'rpm', 'arch'), required=True)
    parser.add_argument('--old', type=Path, required=True)
    parser.add_argument('--new', type=Path, required=True)
    parser.add_argument('--old-version', required=True)
    parser.add_argument('--new-version', required=True)
    args = parser.parse_args(argv)

    user = 'pwbtest'
    home = Path(f'/home/{user}')
    if not home.exists():
        _run('useradd', '-m', '-u', '1001', '-s', '/bin/sh', user)
    if args.kind == 'deb':
        _run('dpkg', '-i', str(args.old))
        _verify_installed('deb', args.old_version, user, home)
        _run('dpkg', '-i', str(args.new))
        _verify_installed('deb', args.new_version, user, home)
        kioslaverc = _seed_kde_recovery(home)
        _run('chown', '-R', f'{user}:{user}', str(home))
        _run('dpkg', '--remove', 'proxy-workbench')
        _verify_removed(kioslaverc, home)
    elif args.kind == 'rpm':
        _run('rpm', '-i', str(args.old))
        _verify_installed('rpm', args.old_version, user, home)
        _run('rpm', '-U', str(args.new))
        _verify_installed('rpm', args.new_version, user, home)
        kioslaverc = _seed_kde_recovery(home)
        _run('chown', '-R', f'{user}:{user}', str(home))
        _run('rpm', '-e', 'proxy-workbench')
        _verify_removed(kioslaverc, home)
    else:
        _run('pacman', '-U', '--noconfirm', str(args.old))
        _verify_installed('arch', args.old_version, user, home)
        _run('pacman', '-U', '--noconfirm', str(args.new))
        _verify_installed('arch', args.new_version, user, home)
        kioslaverc = _seed_kde_recovery(home)
        _run('chown', '-R', f'{user}:{user}', str(home))
        _run('pacman', '-Rns', '--noconfirm', 'proxy-workbench')
        _verify_removed(kioslaverc, home)

    print(f'{args.kind}: install, upgrade, proxy-restoring remove, and zero leftovers verified')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
