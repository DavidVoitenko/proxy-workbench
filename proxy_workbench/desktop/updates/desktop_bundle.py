"""Finish an approved macOS Desktop handoff while the private DMG is still pinned."""
from __future__ import annotations

import ctypes
import os
from pathlib import Path
import plistlib
import re
import secrets
import stat

from proxy_workbench.base import local_files as corporate_bundle
from . import desktop_macos as mac
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.workspace import transfer
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.base.i18n import tr

_APP = PRODUCT_NAME + '.app'
_VOLUMES = Path('/Volumes')
_CHANGED = 'changed_during_check'


def _applications():
    import pwd
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / 'Applications'


def _identity(app, *, mounted=False):
    """The executable and metadata must be ordinary files within this bundle."""
    info = transfer._local_path(app).lstat()
    if (not stat.S_ISDIR(info.st_mode) or app.name != _APP
            or not mounted and (info.st_uid != os.getuid() or info.st_mode & 0o022)):
        raise check.Refusal('macos_app_path')
    files = []
    for path in (app / 'Contents/MacOS' / PRODUCT_NAME, app / 'Contents/Info.plist'):
        entry = transfer._local_path(path).lstat()
        if (entry.st_nlink != 1 or entry.st_dev != info.st_dev
                or not mounted and (entry.st_uid != os.getuid() or entry.st_mode & 0o022)):
            raise check.Refusal('macos_app_path')
        files.append(check._file_stamp(entry))
    return info.st_dev, info.st_ino, *files


def installed(data):
    """Outside Applications the existing open-only workflow stays available."""
    app = mac.desktop.macos_bundle()
    if app is None or app.parent not in (Path('/Applications'), _applications()):
        return None
    if (mac.sys.platform != 'darwin' or not mac.desktop.frozen()
            or os.getuid() == 0 or os.getuid() != os.geteuid()
            or app / 'Contents/MacOS' / PRODUCT_NAME != Path(mac.sys.executable)
            or app == data or app in data.parents or data in app.parents):
        raise check.Refusal('macos_app_path')
    parent = transfer._local_path(app.parent).lstat()
    system = app.parent == Path('/Applications')
    if (parent.st_uid != (0 if system else os.getuid()) or parent.st_mode & 0o002
            or parent.st_mode & 0o020 and not (system and parent.st_gid == 80)
            or not os.access(app.parent, os.W_OK | os.X_OK)):
        raise check.Refusal('macos_app_path')
    return app, parent, _identity(app)


def _readonly(volume):
    return volume.is_mount() and os.statvfs(volume).f_flag & os.ST_RDONLY


def _source(image, ready):
    # DiskImageMounter may choose a suffixed volume name. Never infer the
    # source from that name, a Finder selection or the Applications link.
    error = 'macos_mount_unverified'
    report = mac._probe(ready, error, '/usr/bin/hdiutil', 'info', '-plist')
    try:
        records = plistlib.loads(report.stdout)['images']
        record, = (r for r in records if r.get('image-path') == str(image))
        path, = (e['mount-point'] for e in record['system-entities'] if e.get('mount-point'))
        volume = Path(path)
    except (ValueError, KeyError, TypeError, AttributeError, plistlib.InvalidFileException):
        raise check.Refusal(error) from None
    if (record.get('shadow-path') or volume.parent != _VOLUMES or str(volume) != path
            or transfer._local_path(volume) != volume or not _readonly(volume)):
        raise check.Refusal(error)
    return volume / _APP


def _verify(app, team, version, ready, *, assess=False):
    mac._probe(ready, 'macos_app_signature_failed', mac._CODESIGN, '--verify', '--strict',
               '--deep', '-R', mac._app_requirement(team, version), str(app))
    if assess:
        result = mac._probe(ready, 'macos_app_policy_failed', '/usr/sbin/spctl', '--assess',
                            '--type', 'execute', '--ignore-cache', '--no-cache', '--verbose=4', str(app))
        if re.findall(rb'^source=([^\n]*)$', result.stderr + b'\n' + result.stdout, re.M) != [
                b'Notarized Developer ID']:
            raise check.Refusal('macos_app_policy_failed')


def _swap(parent, folder):
    # One RENAME_SWAP, with both names relative to held directories. No
    # delete-then-rename fallback, even when the file system lacks exchange.
    rename = getattr(ctypes.CDLL(None, use_errno=True), 'renameatx_np', None)
    if rename is None:
        raise check.Refusal('macos_exchange_failed')
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    name = os.fsencode(_APP)
    if rename(parent, name, folder, name, 2):
        raise check.Refusal('macos_exchange_failed')


def replace(image, target, candidate, team, ready):
    app, parent, previous = target
    source = _source(image, ready)
    original = _identity(source, mounted=True)
    backup = app.parent / f'{PRODUCT_NAME} Update - {secrets.token_hex(8)}' / _APP

    def before():
        ready()
        if (not os.path.samestat(parent, app.parent.lstat()) or _identity(app) != previous
                or _identity(source, mounted=True) != original):
            raise check.Refusal(_CHANGED)

    _verify(app, team, PRODUCT_VERSION, before)
    _verify(source, team, candidate.version, before, assess=True)
    prompt = tr('Заменить установленное приложение? Запишите путь к прежней версии. '
                'Отмена оставит образ открытым и приложение без изменений.',
                'Replace the installed app? Record the previous app location. '
                'Cancel leaves the image open and the installed app unchanged.')
    if not mac.dialog(f'{prompt}\n\n{PRODUCT_VERSION} → {candidate.version}\nDeveloper ID {team}\n'
                      f'{app}\n\n{PRODUCT_VERSION}\n{backup}', confirm=True,
                      action=tr('Заменить приложение', 'Replace app')):
        return None
    before()
    if _source(image, ready) != source:
        raise check.Refusal(_CHANGED)
    with corporate_bundle._directory(app.parent) as root:
        if not os.path.samestat(parent, os.fstat(root)):
            raise check.Refusal(_CHANGED)
        os.mkdir(backup.parent.name, 0o700, dir_fd=root)
        with corporate_bundle._directory(backup.parent.name, root) as folder:
            private = os.fstat(folder)

            def paths():
                if (private.st_uid != os.getuid() or private.st_mode & 0o077
                        or not os.path.samestat(parent, transfer._local_path(app.parent).lstat())
                        or not os.path.samestat(private, backup.parent.lstat())):
                    raise check.Refusal(_CHANGED)

            paths()
            if os.listdir(folder):
                raise check.Refusal(_CHANGED)
            mac._probe(before, 'macos_copy_failed', '/usr/bin/ditto', str(source), str(backup))
            incoming = _identity(backup)

            def staged():
                paths()
                before()
                if _identity(backup) != incoming:
                    raise check.Refusal(_CHANGED)

            _verify(app, team, PRODUCT_VERSION, staged)
            _verify(backup, team, candidate.version, staged, assess=True)
            staged()
            _swap(root, folder)

            def swapped():
                paths()
                if _identity(app) != incoming or _identity(backup) != previous:
                    raise check.Refusal(_CHANGED)

            try:
                swapped()
                os.fsync(folder)
                os.fsync(root)
                _verify(app, team, candidate.version, ready, assess=True)
                swapped()
            except Exception:
                # A changed name could now designate an unrelated app. Do not
                # touch either path unless both still name our two bundles.
                try:
                    swapped()
                    _swap(root, folder)
                except Exception:
                    raise check.Refusal('macos_rollback_unconfirmed') from None
                raise check.Refusal('macos_update_reverted') from None
    return app, incoming, backup


def restart(result, data, candidate, team, recheck, release):
    """Release the stopped workspace before asking Launch Services to start a new instance."""
    app, incoming, backup = result
    prompt = tr('Приложение заменено. Запустить новую версию с прежней папкой данных?',
                'App replaced. Start the new version with the same data folder?')
    if not mac.dialog(f'{prompt}\n\n{candidate.version}\n{app}\n{data}\n\n{PRODUCT_VERSION}\n{backup}',
                      confirm=True, action=tr('Запустить', 'Start')):
        return

    def unchanged():
        recheck()
        if _identity(app) != incoming:
            raise check.Refusal(_CHANGED)

    _verify(app, team, candidate.version, unchanged, assess=True)
    release()
    mac._probe(lambda: None, 'macos_restart_unconfirmed', '/usr/bin/open', '-n', str(app),
               '--args', '--data', str(data))
