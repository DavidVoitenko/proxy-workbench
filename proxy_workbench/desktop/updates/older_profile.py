"""The first start of a portable copy beside an older one: it takes the data of that copy along.

An AppImage keeps its data in `<its file name>.profile`, and the name of each published file has the version in it. A kit for
Windows keeps them in its own folder, which has the version in its name too. So whoever downloaded the next version and opened
it found an empty program: no servers, no keys, no settings. All of it was still there, beside the old file.

The data are copied. The old copy stays whole with everything that it has, and can be opened again or deleted. Only a new file
that still has the name of its release looks for them, only in the same folder, only a profile with our mark that belongs to
the same person, and only once: a copy that has data of its own is never touched. The older file may have been given a shorter
name, as the guide for Linux does.
"""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import re
import shutil
import sys
from types import SimpleNamespace

from .. import control, host as desktop
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.held import remove_tree
from proxy_workbench.base.i18n import tr

_IMAGE = re.compile(r'proxy-workbench-(\d+\.\d+\.\d+)-linux-(?:x86_64|arm64)(?: ?\(\d+\))?\.AppImage\.profile')
#: "Extract all" makes a folder with the name of the ZIP, and this one lies inside. Other programs unpack it alone.
_KIT = re.compile(r'proxy-workbench-(\d+\.\d+\.\d+)-windows-(?:x64|arm64)-portable(?: ?\(\d+\))?', re.I)
_ZIP = re.compile(r'proxy-workbench-(\d+\.\d+\.\d+)-windows-(?:x64|arm64)-portable-kit(?: ?\(\d+\))?', re.I)
#: The first start of a copy makes them. Where none of them is, nobody has worked with it yet.
_STORES = 'proxies.sqlite3', 'gui-settings.json', 'personal.sqlite3', 'personal.pwv', 'unblock/nodes.json', 'unblock/service.json'
#: Made anew by every start, or only about one run.
LEFT_OUT = frozenset(('cache', 'logs', 'tmp', 'desktop-control.sock', 'gui-progress.json'))
ROOM = 64 * 1024 ** 2                   # What has to stay free after the copy.


def _unused(data):
    """Nobody has worked with this copy yet: no folder, or only what the question for its version has made."""
    return not any(os.path.lexists(data / name) for name in _STORES) if data.is_dir() else not os.path.lexists(data)


def _neighbours(base, linux):
    """The folders in which the profile of another copy can be."""
    yield from base.parent.iterdir()
    if not linux and _ZIP.fullmatch(base.parent.name):
        for folder in base.parent.parent.iterdir():
            if folder != base.parent and _ZIP.fullmatch(folder.name) and folder.is_dir():
                yield from folder.iterdir()


def _version(path, pattern):
    found = pattern.fullmatch(path.name)
    return found[1] if found else None


def find(base, *, linux, version=PRODUCT_VERSION):
    """The profile of the older copy that was used last, as (its data folder, its version or its name), or None."""
    pattern = _IMAGE if linux else _KIT
    if _version(base, pattern) is None:         # A name of the person's own: he wants a copy apart.
        return None
    found = []
    with suppress(OSError):
        for path in _neighbours(base, linux):
            older, data = _version(path, pattern), path / 'data'
            renamed = linux and older is None and path.name.endswith('.AppImage.profile')
            if path == base or not renamed and (older is None or desktop.compare_versions(version, older) <= 0):
                continue
            older = older or path.name.removesuffix('.profile')
            with suppress(OSError, ValueError):
                if _ours(path) and _ours(data) and not _unused(data):
                    used = data / 'gui-address.json'
                    found.append(((used if used.is_file() else data).stat().st_mtime, data, older))
    return max(found, default=(0, None))[1:] if found else None


def _ours(folder):
    from . import portable_profile as profile
    if folder.name == 'data':
        mark = folder / desktop.PORTABLE_PROFILE_ID
        return folder.is_dir() and not folder.is_symlink() and profile._regular(mark, len(profile.PROFILE_CONTENT)) == profile.PROFILE_CONTENT
    info = folder.lstat()
    return profile._plain(info) and folder.is_dir() and (os.name != 'posix' or info.st_uid == os.geteuid())


def _closed(data, version):
    """The lock of the older copy, after it has ended. It must not write while its files are read."""
    layout = SimpleNamespace(data=data, portable=True)
    running = desktop.read_instance(layout)
    if running is not None:
        answer = desktop.control_request(running.control, running.token, dict(action='quit', reason='newer'))
        if control.will_quit(answer):
            control.wait_for_release(layout, timeout=control.QUIT_WAIT_S, read=desktop.read_instance)
    lock = desktop.InstanceLock(layout)
    if desktop.interface_holder(layout) or not lock.acquire():
        raise ValueError(tr(f'Прежняя программа ({version}) ещё работает. Закройте её и откройте эту программу снова: она возьмёт ваши данные.',
                            f'The earlier program ({version}) is still running. Quit it and open this program again: it takes your data along.'))
    return lock


def _size(data):
    return sum(path.stat().st_size for path in data.rglob('*') if path.is_file() and not path.is_symlink())


def bring(base, argv, *, linux, version=PRODUCT_VERSION):
    """Copy the data of the older copy into this one, before its profile is opened for the first time.

    Returns the version they come from, or None. ValueError has the words for the person; then nothing was changed.
    """
    from proxy_workbench.__main__ import _launches_app
    if not _launches_app(argv) or argv and argv[0].split('=', 1)[0] in (
            '--print-paths', '--portable', '--status', '--quit', '--update-notice', '--autostart', '--autostart-status',
            '--migrate-preview', '--new-gateway-password'):
        return None
    target = base / 'data'
    if not _unused(target) or not (source := find(base, linux=linux, version=version)):
        return None
    data, older = source
    lock = _closed(data, older)
    stage = base.parent / f'.{base.name}.bringing'      # On the same disk. A start that was cut off leaves only this.
    try:
        from . import portable_profile as profile
        profile._inspect(data)
        needed = _size(data)
        if shutil.disk_usage(base.parent).free < needed + ROOM:
            raise ValueError(tr(
                f'Рядом лежат данные прежней программы ({older}), но для их копии не хватает места. Освободите {(needed + ROOM) // 1024 ** 2 + 1} МБ '
                'и откройте программу снова.',
                f'The data of the earlier program ({older}) are here, but there is no room for a copy of them. Free '
                f'{(needed + ROOM) // 1024 ** 2 + 1} MB and open the program again.'))
        remove_tree(stage, ignore_errors=True)
        try:
            shutil.copytree(data, stage, ignore=lambda folder, names: [
                name for name in names if name.endswith('.lock') or Path(folder) == data and name in LEFT_OUT])
        except (OSError, shutil.Error) as exc:
            remove_tree(stage, ignore_errors=True)
            raise ValueError(tr(f'Не удалось скопировать данные прежней программы ({older}). Они целы. Проверьте место на диске и откройте '
                                'программу снова.', f'Could not copy the data of the earlier program ({older}). They are whole. Check the free '
                                'disk space and open the program again.')) from exc
        if os.name == 'posix':
            stage.chmod(0o700)
        base.mkdir(mode=0o700, exist_ok=True)
        remove_tree(target, ignore_errors=True)         # Nothing of the person's, see `_unused`.
        os.replace(stage, target)
    finally:
        lock.release()
    if sys.stderr is not None:
        print(tr(f'Данные взяты у прежней программы ({older}), которая лежит рядом. Прежняя копия осталась как была.',
                 f'The data were taken from the earlier program ({older}) beside this file. The earlier copy stays as it was.'),
              file=sys.stderr, flush=True)
    return older
