"""Check an AppDir or upgrade, back up or restore an AppImage offline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys
import tempfile


PAYLOAD = Path('usr/share/proxy-workbench')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def snapshot(root):
    return {path.relative_to(root): (path.stat().st_mode, path.read_bytes() if path.is_file() else None)
            for path in root.rglob('*')}


def verify_gnome(appdir=None):
    """Probe the isolated build interpreter or the actual one-file application."""
    frozen = appdir is not None
    if frozen:
        command = [appdir / 'AppRun', '--check-gnome']
    else:
        command = [sys.executable, '-I', '-B', '-c',
                   "import runpy, sys; sys.exit(runpy.run_path(sys.argv[1])['gnome_probe']())",
                   Path(__file__).resolve().with_name('linux_portable.py')]
    with tempfile.TemporaryDirectory() as work:
        env = dict(PATH=os.environ.get('PATH', os.defpath), HOME=work, TMPDIR=work,
                   GSETTINGS_BACKEND='memory', DBUS_SESSION_BUS_ADDRESS='disabled:',
                   DBUS_SYSTEM_BUS_ADDRESS='disabled:')
        try:
            result = subprocess.run(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                                    capture_output=True, timeout=90)
            report = json.loads(result.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            raise ValueError('GNOME dependency probe could not run') from exc
    checks = ['PyGObject', 'GLib-2.0', 'GObject-2.0', 'Gio-2.0', 'Gio.DBus',
              'Gio.Settings', 'org.gnome.system.proxy', 'libdconfsettings.so']
    if (not isinstance(report, dict) or result.returncode or 'failed' in report
            or report.get('frozen') is not frozen or report.get('checked') != checks
            or not report.get('pygobject') or (frozen and type(report.get('system_bus_socket')) is not bool)):
        failed = report.get('failed') if isinstance(report, dict) else None
        if failed not in [*checks, 'desktop_linux_events', 'system_proxy_gnome']:
            failed = 'incomplete probe'
        raise ValueError(f'GNOME dependency check failed: {failed}')
    return report


def verify(source, work):
    require(os.name == 'posix' and os.geteuid() != 0, 'Use an ordinary POSIX account')
    require((source / 'AppRun').is_file() and (source / PAYLOAD / 'portable-sha256.json').is_file()
            and not os.path.lexists(source / PAYLOAD / 'portable'), 'Expected an unused source AppDir')
    home, cwd = work / 'home', work / 'cwd'
    home.mkdir()
    cwd.mkdir()
    env = dict(os.environ, HOME=str(home), PYTHONUTF8='1')
    for key in ('APPIMAGE', 'APPDIR', 'PYTHONHOME'):
        env.pop(key, None)
    for key in ('DATA', 'LOGS', 'CACHE', 'PREVIOUS_DATA'):
        env['PROXY_WORKBENCH_' + key] = str(home)

    def launch(folder, *args, refused=False):
        result = subprocess.run([folder / 'AppRun', *args], cwd=cwd, env=env, capture_output=True,
                                encoding='utf-8', timeout=60, stdin=subprocess.DEVNULL)
        require(not any(home.iterdir()) and not any(cwd.iterdir()), 'Unexpected writes outside AppDir')
        require(result.returncode == (2 if refused else 0), f'Unexpected exit {result.returncode}: {result.stderr}')
        if refused:
            require(not result.stdout and result.stderr.startswith('Linux portable launch refused:'),
                    'Expected a launcher refusal')
            return
        return json.loads(result.stdout)

    def paths(folder):
        data = folder / PAYLOAD / 'portable/data'
        layout = launch(folder, '--print-paths')['layout']
        require(layout['mode'] == 'environment' and Path(layout['data']) == data
                and all(Path(layout[k]) == data / k for k in ('cache', 'logs')), 'Wrong profile paths')
        return data

    first = shutil.copytree(source, work / 'Первая копия.AppDir')
    old = paths(first)
    require(launch(first, 'profile', 'list', '--json') == [], 'Expected an empty profile list')
    example = first / PAYLOAD / 'proxy_workbench/gallery/service-basic.json'
    saved = launch(first, 'profile-gallery', 'install', example, '--db', old, '--confirm-sha256',
                   hashlib.sha256(example.read_bytes()).hexdigest(), '--json')['result']
    rows = launch(first, 'profile', 'list', '--json')
    require(len(rows) == 1 and saved and all(rows[0][key] == saved[key] for key in saved), 'Profile missing')
    second = shutil.copytree(first, work / 'Moved copy.AppDir')
    first.rename(work / 'retired')
    data = paths(second)
    require(launch(second, 'profile', 'list', '--json') == rows, 'Profile changed after transfer')
    database = data / 'proxies.sqlite3'
    for target in (database, data):
        mode = stat.S_IMODE(target.stat().st_mode)
        target.chmod(mode & ~0o222)
        try:
            before = snapshot(data)
            launch(second, '--print-paths', refused=True)
            launch(second, 'profile', 'list', '--json', refused=True)
            require(snapshot(data) == before, 'Profile changed during refused launch')
        finally:
            target.chmod(mode)
    require(launch(second, 'profile', 'list', '--json') == rows and not first.exists(),
            'Profile unavailable after restoring permissions')
    return dict(format='source AppDir', platform=platform.system(), machine=platform.machine(),
                uid=os.geteuid(), moved=True, profile_preserved=True, read_only_refused=['database', 'data'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--appdir', type=Path)
    mode.add_argument('--gnome-appdir', type=Path, help='trusted extracted GNOME AppDir')
    mode.add_argument('--upgrade-appimage', type=Path, metavar='CURRENT', help='stopped AppImage to copy forward')
    mode.add_argument('--backup-appimage', type=Path, metavar='CURRENT', help='save a stopped image and profile')
    mode.add_argument('--restore-appimage', type=Path, metavar='BACKUP', help='recover the saved image and profile')
    mode.add_argument('--verify-restored-appimage', type=Path, metavar='IMAGE',
                      help='check a restored pair before first use, without launching or writing')
    parser.add_argument('--backup-id', help='trusted backup ID from the completed backup')
    parser.add_argument('--current-sha256', help='trusted digest of the original image')
    parser.add_argument('--image', type=Path, help='local replacement AppImage')
    parser.add_argument('--sha256', help='trusted digest of the replacement')
    parser.add_argument('--into', type=Path, help='new directory for the image and profile')
    parser.add_argument('--confirm', help='apply the reviewed plan ID')
    args = parser.parse_args()
    inputs = (args.current_sha256, args.image, args.sha256, args.into)
    if args.upgrade_appimage or args.backup_appimage or args.restore_appimage or args.verify_restored_appimage:
        if args.verify_restored_appimage:
            if (not args.current_sha256 or not args.backup_id
                    or any(value is not None for value in (args.image, args.sha256, args.into, args.confirm))):
                parser.error('verification requires only --current-sha256 and --backup-id')
        elif args.upgrade_appimage:
            if not all(inputs) or args.backup_id is not None:
                parser.error('upgrade requires --current-sha256, --image, --sha256 and --into only')
        else:
            if not args.current_sha256 or not args.into or args.image is not None or args.sha256 is not None:
                parser.error('backup and restore require --current-sha256 and --into without replacement options')
            if (args.restore_appimage and not args.backup_id) or (args.backup_appimage and args.backup_id is not None):
                parser.error('--backup-id is required only for restore')
        import sqlite3
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from proxy_workbench.desktop.updates import portable_upgrade as upgrade
        try:
            os.umask(0o077)
            if args.verify_restored_appimage:
                from proxy_workbench.desktop.updates.portable_appimage import verify_restored
                report = verify_restored(args.verify_restored_appimage, args.current_sha256.lower(), args.backup_id)
            elif args.upgrade_appimage:
                report = upgrade.upgrade(args.upgrade_appimage, args.image, args.into,
                                         args.current_sha256.lower(), args.sha256.lower(), args.confirm)
            else:
                from proxy_workbench.desktop.updates.portable_appimage import recover
                report = recover(args.backup_appimage or args.restore_appimage, args.into,
                                 args.current_sha256.lower(), args.backup_id, args.confirm)
            print(json.dumps(report))
        except (upgrade.Refusal, upgrade.check.Refusal) as exc:
            parser.error(str(exc))
        except (OSError, sqlite3.Error, ValueError, RecursionError):
            parser.error('portable_upgrade_failed' if args.upgrade_appimage else 'portable_recovery_failed')
    elif any(value is not None for value in (*inputs, args.confirm, args.backup_id)):
        parser.error('image options require an AppImage operation')
    elif args.gnome_appdir:
        try:
            print(json.dumps(verify_gnome(args.gnome_appdir.resolve())))
        except ValueError as exc:
            parser.error(str(exc))
    else:
        with tempfile.TemporaryDirectory() as temp:
            print(json.dumps(verify(args.appdir.resolve(), Path(temp).resolve())))
