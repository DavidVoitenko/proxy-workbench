"""Short, safe advice when the desktop or interface launch fails for a known reason.

Only the double-click / ``python -m proxy_workbench`` / ``gui`` launches use
this; the command line and its worker keep their own messages and exit codes.

The rule is narrow on purpose: a failure is explained only when its type says
what the user can do about it - a missing required package, a refused file or
port, a busy port, an unusable SQLite database, a full disk. Everything else,
including ``SystemExit`` (help, GUI exit), ``KeyboardInterrupt`` (Ctrl-C) and
programming errors, propagates unchanged.

The printed text is fixed: no exception message, argument, path or secret is
ever echoed. The only variable part is the name of a missing package, and only
when it is one of the known required packages below.

Keep this module free of third-party imports: it runs when they are missing.
"""
from __future__ import annotations

import errno
import os
import sqlite3
import sys

from .i18n import tr, utf8_output


#: Exit status of an explained launch failure. An uncaught exception also exits
#: with 1, so scripts that looked at the status see no change.
EXIT_CODE = 1

#: Set to ``1`` to get the original traceback instead of the advice.
TRACEBACK_ENV = 'PROXY_WORKBENCH_TRACEBACK'

#: Top-level import names of required packages and of what they pull in.
#: Optional extras (tray, MCP) are absent here: their absence is handled where
#: they are used and is never a reason to refuse the launch.
REQUIRED_MODULES = frozenset({
    'httpx', 'httpcore', 'h11', 'anyio', 'sniffio', 'idna', 'certifi', 'socksio',
    'keyring', 'tzdata', 'cryptography', 'cffi', '_cffi_backend',
})

# POSIX errno values and Windows ``winerror`` values are kept apart: the same
# number means different things on the two (112 is EHOSTDOWN on Linux).
_IN_USE = ({errno.EADDRINUSE}, {10048})                       # WSAEADDRINUSE
_DENIED = ({errno.EACCES, errno.EPERM, errno.EROFS}, {5, 10013})  # ERROR_ACCESS_DENIED, WSAEACCES
_NO_SPACE = ({errno.ENOSPC, getattr(errno, 'EDQUOT', errno.ENOSPC)}, {39, 112})  # HANDLE_DISK_FULL, DISK_FULL

# A DbError with this code is a programming refusal (unsafe identifier, bad
# argument), not a property of the user's database.
_DB_VALIDATION = 'E_VALIDATION_FIELD'


class Advice:
    """What went wrong and what to do, both in plain words, plus a stable code."""

    __slots__ = ('code', 'problem', 'action')

    def __init__(self, code, problem, action):
        self.code, self.problem, self.action = code, problem, action

    def __repr__(self):
        return f'Advice({self.code!r})'


def _missing_module(exc):
    if not isinstance(exc, ImportError):
        return None
    name = (getattr(exc, 'name', None) or '').split('.', 1)[0]
    return name if name in REQUIRED_MODULES else None


def _matches(exc, codes):
    posix, windows = codes
    winerror = getattr(exc, 'winerror', None)
    if winerror is not None:
        return winerror in windows
    return getattr(exc, 'errno', None) in posix


def _db_error(exc):
    module = sys.modules.get('proxy_workbench.db')
    base = getattr(module, 'DbError', None)
    if base is None or not isinstance(exc, base):
        return None
    return exc if getattr(exc, 'code', None) != _DB_VALIDATION else None


def classify(exc):
    """Return :class:`Advice` for an expected launch failure, else ``None``."""
    if not isinstance(exc, Exception):
        return None  # SystemExit, KeyboardInterrupt, GeneratorExit
    name = _missing_module(exc)
    if name:
        return Advice('STARTUP_DEPENDENCY_MISSING',
                      tr(f'Не найден обязательный компонент {name}.', f'Required component {name} is missing.'),
                      tr('Переустановите программу в этом окружении.',
                         'Reinstall the application in this environment.'))
    database = _db_error(exc)
    if database is not None:
        module = sys.modules['proxy_workbench.db']
        if isinstance(exc, module.DbVersionError):
            return Advice('STARTUP_DATABASE_NEWER',
                          tr('База данных создана более новой версией программы.',
                             'The database was created by a newer version of the application.'),
                          tr('Установите новую версию программы или выберите другую папку данных (--data). '
                             'Не удаляйте файл базы.',
                             'Install the newer version or choose another data folder (--data). '
                             'Do not delete the database file.'))
        if isinstance(exc, module.DbForeignError):
            return Advice('STARTUP_DATABASE_FOREIGN',
                          tr('В папке данных лежит база другой программы.',
                             'The data folder contains a database of another application.'),
                          tr('Выберите другую папку данных (--data).', 'Choose another data folder (--data).'))
        return _database_advice()
    if isinstance(exc, sqlite3.OperationalError) or type(exc) is sqlite3.DatabaseError:
        return _database_advice()
    if isinstance(exc, OSError):
        if _matches(exc, _IN_USE):
            return Advice('STARTUP_ADDRESS_IN_USE',
                          tr('Нужный программе локальный порт уже занят.',
                             'A local port the application needs is already in use.'),
                          tr('Закройте другую копию программы или другую программу на этом порту, '
                             'либо укажите другой порт: --port, --api-port или --gateway-port.',
                             'Close the other copy of the application or the program using the port, '
                             'or choose another port with --port, --api-port or --gateway-port.'))
        if _matches(exc, _NO_SPACE):
            return Advice('STARTUP_DISK_FULL',
                          tr('На диске с данными программы закончилось место.',
                             'The disk with the application data is full.'),
                          tr('Освободите место на диске или выберите другую папку данных (--data).',
                             'Free some disk space or choose another data folder (--data).'))
        if isinstance(exc, PermissionError) or _matches(exc, _DENIED):
            return Advice('STARTUP_ACCESS_DENIED',
                          tr('Система запретила доступ к файлу, папке или порту, нужному программе.',
                             'The system denied access to a file, folder or port the application needs.'),
                          tr('Проверьте права на папку данных или выберите другую (--data), '
                             'и разрешите программе открывать локальные порты.',
                             'Check permissions of the data folder or choose another one (--data), '
                             'and allow the application to open local ports.'))
    return None


def _database_advice():
    return Advice('STARTUP_DATABASE',
                  tr('Не удалось открыть базу данных программы.', 'Could not open the application database.'),
                  tr('Закройте другие копии программы и повторите запуск. Не удаляйте файл базы и файлы '
                     'журнала рядом с ним.',
                     'Close other copies of the application and try again. Do not delete the database file '
                     'or the journal files next to it.'))


def doctor_command(argv=()):
    """The command to suggest, shaped like the launch the user just made."""
    if getattr(sys, 'frozen', False):
        command = 'proxy-workbench-cli.exe doctor' if os.name == 'nt' else 'proxy-workbench doctor'
    elif os.path.basename(sys.argv[0] if sys.argv else '') == '__main__.py':
        command = 'python -m proxy_workbench doctor'
    else:
        command = 'proxy-workbench doctor'
    # The value of --data is never echoed; only the reminder to pass it again.
    if any(token == '--data' or token.startswith('--data=') for token in argv):
        command += ' --data …'
    return command


def message(advice, argv=()):
    return '\n'.join((
        tr(f'Программа не запустилась: {advice.problem}', f'The application did not start: {advice.problem}'),
        advice.action,
        tr(f'Проверка установки: {doctor_command(argv)}', f'Check the installation: {doctor_command(argv)}'),
        tr(f'Код: {advice.code}', f'Code: {advice.code}'),
    ))


def report(exc, argv=(), stream=None):
    """Print advice for ``exc`` and return :data:`EXIT_CODE`, or return ``None``.

    ``None`` means the caller must re-raise: the failure is not an expected
    launch problem, or the user asked for the traceback.
    """
    if os.environ.get(TRACEBACK_ENV) == '1':
        return None
    advice = classify(exc)
    if advice is None:
        return None
    if stream is None:
        utf8_output()
        stream = sys.stderr
    if stream is None:
        return None  # windowless build with no console: let the normal crash path log it
    try:
        print(message(advice, argv), file=stream, flush=True)
    except (OSError, ValueError):
        return None
    return EXIT_CODE
