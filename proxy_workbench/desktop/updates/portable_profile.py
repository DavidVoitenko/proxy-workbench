"""Prepare a packaged portable profile before importing the CLI or browser UI."""
from __future__ import annotations

from contextlib import ExitStack, closing, suppress
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys
import tempfile

from .. import host as desktop
from proxy_workbench.base.i18n import tr


PROFILE_CONTENT = b'proxy-workbench portable profile 1\n'
ADOPT = '--adopt-portable-profile'
INSTALL_STAGE_PREFIX = '.pw-install-'
UPGRADE_STAGE_PREFIX = '.pwb-upgrade-'
INCOMPLETE_PROFILE = INSTALL_STAGE_PREFIX + 'profile'
#: The folders of the login session, None where unset. For a program that starts outside of the profile.
login = {}
_archive_confirmed = False


def _plain(info):
    return not (stat.S_ISLNK(info.st_mode) or
                getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _regular(path, limit):
    info = path.lstat()
    if not (_plain(info) and stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit):
        raise ValueError(tr('Недопустимый файл профиля.', 'Invalid portable profile file.'))
    with path.open('rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError(tr('Файл профиля изменился.', 'Profile file changed during startup.'))
        return stream.read(limit + 1)


def _inspect(folder):
    """Reject redirects before following any profile paths, including Windows junctions."""
    pending = [folder]
    while pending:
        current = pending.pop()
        try:
            info = current.lstat()
        except FileNotFoundError:
            continue
        if _plain(info):
            if stat.S_ISDIR(info.st_mode):
                pending.extend(current.iterdir())
                continue
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and current != folder:
                continue
            if stat.S_ISSOCK(info.st_mode) and current == folder / desktop.CONTROL_SOCKET_NAME:
                continue
        raise ValueError(tr('В профиле обнаружена ссылка или специальный файл.',
                            'A portable folder contains a link, junction or special file.'))


def _check_folder(path):
    info = path.lstat()
    if not (_plain(info) and stat.S_ISDIR(info.st_mode)):
        raise ValueError(tr('Нужна обычная папка.', 'Expected a plain directory.'))
    if os.name == 'posix' and (info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError(tr('Папка должна принадлежать вам и иметь права 0700.',
                            'The profile must be owned by you and support mode 0700.'))


def _folder(path, rollback):
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        pass
    else:
        rollback.callback(path.rmdir)  # Only our own empty directories.
    _check_folder(path)
    with tempfile.NamedTemporaryFile(dir=path, prefix='.pw-write-') as probe:
        # On FAT, file and directory permission masks are independent.
        if os.name == 'posix':
            info = os.fstat(probe.fileno())
            if info.st_uid != os.geteuid() or info.st_mode & 0o077:
                raise ValueError(tr('Файлы профиля должны быть доступны только вам.',
                                    'Profile files must be private to your account.'))
        probe.write(b'1')
        probe.flush()
        os.fsync(probe.fileno())


def _storage_probe(data):
    # Test the actual medium, including exclusive locking, WAL and atomic
    # replacement, without opening a real database or modifying any settings.
    with tempfile.TemporaryDirectory(dir=data, prefix='.pw-store-') as temp:
        path = Path(temp) / 'probe'
        with closing(sqlite3.connect(path, timeout=0)) as conn:
            if conn.execute('PRAGMA journal_mode=WAL').fetchone() != ('wal',):
                raise OSError('SQLite WAL')
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('CREATE TABLE probe (value INTEGER)')
            conn.commit()
        destination = path.with_suffix('.old')
        destination.touch()
        os.replace(path, destination)


def _validate_args(argv, data):
    # These gallery commands open --db directly, bypassing the desktop layout.
    # A saved command must not install into the old copy after a move. Keep
    # unrelated read-only inputs (exports and reports) available.
    gallery = tuple(argv[:2]) in (('profile-gallery', 'install'), ('profile-gallery', 'sync'),
                                  ('gallery-bundle', 'plan'), ('gallery-bundle', 'install'))
    supplied = False
    tokens = iter(argv)
    for arg in tokens:
        option, equals, value = arg.partition('=')
        if option in ('--d', '--da', '--dat', '--autostart'):
            raise ValueError(tr('Этот параметр недоступен для переносимой копии.',
                                'This option is unavailable in portable mode.'))
        if option == '--data' or (gallery and option == '--db'):
            if not equals:
                value = next(tokens, '')
            destinations = (data,)
            if option == '--db':
                from proxy_workbench.base.storage.db import DB_FILENAME
                destinations = (data, data / DB_FILENAME)
            if (supplied or not value or '..' in Path(value).parts
                    or Path(os.path.abspath(value)) not in destinations):
                if option == '--db':
                    raise ValueError(tr(
                        'Для --db укажите один раз папку данных этой копии из --print-paths или файл базы в ней.',
                        'Use --db once with this copy’s data directory from --print-paths or its database file.'))
                raise ValueError(tr('Используйте только папку данных этой копии.',
                                    'Use only this portable copy’s data directory.'))
            supplied = True


def prepare(base, argv, *, linux=False):
    """Pin paths by location. Names in a marker never become path input."""
    data = base / 'data'
    parent = data if linux else base
    cache, logs = parent / 'cache', parent / 'logs'
    if argv == [ADOPT]:
        adopt = True
    else:
        adopt = False
        _validate_args(argv, data)
        from . import older_profile
        older_profile.bring(base, argv, linux=linux)
    home, tmp = data / 'home', data / 'tmp'
    folders = (base, data, cache, logs, home, tmp) if linux else (data, cache, logs)
    # Check ancestors first. A refusal here must not probe or create siblings.
    for path in folders:
        with suppress(FileNotFoundError):
            _check_folder(path)
    for path in ([data] if linux else [data, cache, logs]):
        _inspect(path)
    identity = data / desktop.PORTABLE_PROFILE_ID
    try:
        known = _regular(identity, len(PROFILE_CONTENT)) == PROFILE_CONTENT
    except FileNotFoundError:
        known = False
        if not adopt and any(p.exists() and any(p.iterdir()) for p in (data, cache, logs)):
            raise ValueError(tr(
                f'Найдены прежние данные. Если это ваш профиль, запустите программу с {ADOPT}.',
                f'Existing data found. Only for your own trusted profile, launch once with {ADOPT}.'))
    else:
        if not known:
            raise ValueError(tr('Метка профиля повреждена.', 'Invalid portable profile marker.'))

    # A writable directory may still contain a read-only database after a copy.
    # Request write access without creating, truncating or running SQLite on it.
    from proxy_workbench.base.storage.db import DB_FILENAME
    for suffix in ('', '-wal', '-shm', '-journal'):
        with suppress(FileNotFoundError):
            with (data / (DB_FILENAME + suffix)).open('r+b'):
                pass
    with ExitStack() as rollback:
        for folder in folders:
            _folder(folder, rollback)
        _storage_probe(data)
        # Record adoption only after every location passed its write probe.
        if not known:
            with identity.open('xb') as stream:
                rollback.callback(identity.unlink)
                stream.write(PROFILE_CONTENT)
                stream.flush()
                os.fsync(stream.fileno())
        rollback.pop_all()
    _clear_inherited_settings()
    if linux:
        own = dict(HOME=str(home), TMPDIR=str(tmp), XDG_CONFIG_HOME=str(home / '.config'),
                   XDG_CACHE_HOME=str(cache), XDG_DATA_HOME=str(home / '.local/share'),
                   XDG_STATE_HOME=str(home / '.local/state'))
        login.update((name, os.environ.get(name)) for name in own)
        os.environ.update(own)
        tempfile.tempdir = str(tmp)
    desktop.activate_portable(desktop.Layout(data, cache, logs, 'portable', base, tr(
        'Переносимая копия', 'Portable distribution')))
    return adopt


def _clear_inherited_settings():
    # Discard another copy's settings, credentials and migration source before
    # the CLI parser, GUI child environment or keyring can cache them.
    for key in tuple(os.environ):
        # The switch of an administrator is no setting of another copy.
        if key.startswith('PROXY_WORKBENCH_') and key not in ('PROXY_WORKBENCH_LANG', 'PROXY_WORKBENCH_UPDATES'):
            del os.environ[key]
    os.environ['PYTHON_KEYRING_BACKEND'] = 'keyring.backends.null.Keyring'


def transfer(base, argv, *, linux=False):
    if argv[:1] == ['doctor'] and '--migration-plan' in argv:
        # Run before prepare() creates folders, profile markers or SQLite probes.
        _validate_args(argv, base / 'data')
        _clear_inherited_settings()
        from proxy_workbench.workspace import migration_plan
        return migration_plan.run(argv[1:])
    if argv[:1] not in (['--portable-export'], ['--portable-import']):
        return None
    _clear_inherited_settings()
    from . import portable_transfer
    return portable_transfer.main(base, argv, linux=linux)


def failure(exc, base, *, linux=False):
    # OS exceptions may include private database filenames. Show only the
    # selected profile root and a fixed action, never arguments or file data.
    from proxy_workbench.base.startup_help import disk_full
    if type(exc) is not ValueError and disk_full(exc):
        return _display_failure(tr(
            'Программа не открылась: на диске закончилось место. Ваши данные целы. Освободите место и откройте программу снова.',
            'The program did not open: the disk is full. Your data are whole. Free some space and open the program again.')
            + f'\n{base}', linux=linux)
    detail = str(exc) if type(exc) is ValueError else tr(
        'Не удалось подготовить профиль.', 'Could not prepare the profile.')
    action = (tr('Перенесите AppImage и папку .profile в свою папку на доступном для записи '
                 'разделе ext4 с правами 0700. Не используйте sudo.',
                 'Move the AppImage and its .profile folder to a private writable location on '
                 'ext4 with mode 0700. Do not use sudo.') if linux else
              tr('Перенесите всю папку в личный каталог NTFS с правом записи. '
                 'Не запускайте от имени администратора.',
                 'Move the whole program folder to a private writable NTFS location. '
                 'Do not run as administrator.'))
    return _display_failure(f'{detail}\n{base}\n{action}', linux=linux)


def _display_failure(text, *, linux=False):
    if sys.stderr is not None:
        print(text, file=sys.stderr, flush=True)
    if sys.stderr is None and not linux:
        from proxy_workbench.base.startup_help import show_native, title
        show_native(title(), text)
    if linux and not sys.argv[1:] and not (sys.stderr and sys.stderr.isatty()):
        import subprocess
        if os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY'):
            try:
                env = os.environ.copy()
                env['LD_LIBRARY_PATH'] = env.get('LD_LIBRARY_PATH_ORIG', '')
                subprocess.run(['/usr/bin/zenity', '--error', '--no-markup', '--title=Proxy Workbench',
                                '--text=' + text], env=env, check=False)
            except OSError:
                pass
    return 2


def _incomplete_windows_copy(root):
    # A signed upgrade can already have both EXEs while data is being copied.
    # Older stages have only the temporary parent name to distinguish them.
    if root.name.casefold() == 'copy' and root.parent.name.casefold().startswith(UPGRADE_STAGE_PREFIX):
        return True
    with os.scandir(root) as entries:
        return any(entry.name.casefold().startswith(INSTALL_STAGE_PREFIX) for entry in entries)


def _opened_in_archive(root):
    """Whether this program lies alone in the temporary folder: it was opened inside the ZIP.

    Windows and archivers unpack only the file with the double click. The network component stays in the ZIP, and the
    folder is soon removed, also below an entry that starts the program with Windows.
    """
    if Path(sys.executable).name.casefold() != 'proxy-workbench-gui.exe' or (root / 'proxy-workbench-cli.exe').exists():
        return False
    with suppress(OSError):
        return any(os.path.samefile(folder, tempfile.gettempdir()) for folder in root.parents)
    return False


def _open_there():
    import ctypes as c
    from ctypes import wintypes as w
    from proxy_workbench.base.branding import PRODUCT_NAME
    box = c.WinDLL('user32.dll', use_last_error=True, winmode=0x800).MessageBoxW
    box.argtypes = [w.HWND, w.LPCWSTR, w.LPCWSTR, w.UINT]
    # OK/Cancel, warning icon, default Cancel, bring in front of Explorer.
    return box(None, tr(
        'Вы открыли программу прямо в архиве ZIP. Без остальных файлов из него VPN может не подключиться, а Windows '
        'скоро удалит и саму программу.\n\nНажмите «Отмена», щёлкните по ZIP правой кнопкой и выберите «Извлечь все». '
        'Затем откройте proxy-workbench-gui.exe в новой папке.\n\nВсё равно запустить отсюда?',
        'You opened the program inside the ZIP. Without the other files the VPN may not connect, and Windows soon '
        'removes the program itself.\n\nPress Cancel, right-click the ZIP and choose Extract All. Then open '
        'proxy-workbench-gui.exe in the new folder.\n\nStart it from here anyway?'), PRODUCT_NAME, 0x10131) == 1


def prepare_windows(argv):
    """Return an exit code for adoption or refusal, None for normal routing."""
    global _archive_confirmed
    if argv[:2] == ['--wireguard-guard', 'device']:
        return None     # The part for the administrator, see `unblock.elevated`. It must not write into this profile.
    if argv[:1] == ['--return-proxy']:
        return None     # Windows starts this line at a sign-in, see `desktop.return_proxy`. No window, and nothing to prepare.
    root = desktop.portable_root()
    if (not _archive_confirmed and not argv and sys.stderr is None
            and 'PWB_STARTED_BY_UPDATE' not in os.environ and _opened_in_archive(root)):
        if not _open_there():
            return 2
        _archive_confirmed = True
    marker = desktop.portable_marker(root)
    try:
        # A fresh install can be interrupted before its marker is published.
        # Do not fall through to the per-user profile or dispatch a transfer.
        if _incomplete_windows_copy(root):
            message = tr(
                'Установка или обновление не завершено. Дождитесь окончания операции. '
                'Если она прервалась, сохраните эту папку без изменений и откройте прежнюю копию '
                'или восстановите резервную копию в новой папке.',
                'Installation or update is incomplete. Wait for it to finish. '
                'If interrupted, keep this folder intact and use the previous copy '
                'or restore a backup into a new folder.')
            return _display_failure(f'{message}\n{root}')
        try:
            raw = _regular(marker, 65536)
        except FileNotFoundError:
            raw = None
        if raw is not None:
            try:
                fields = json.loads(raw)
            except (ValueError, RecursionError):
                fields = None
            if (not isinstance(fields, dict) or fields.get('schema') != 1
                    or fields.get('product') != 'proxy-workbench'
                    or any(fields.get(k) != k for k in ('data', 'cache', 'logs'))):
                raise ValueError(tr('Восстановите метку из исходного ZIP.',
                                    'Restore the portable marker from the original ZIP.'))
            result = transfer(root, argv)
            if result is not None:
                return result
            if prepare(root, argv):
                return 0
    except (OSError, sqlite3.Error, ValueError) as exc:
        return failure(exc, root)
    return None
