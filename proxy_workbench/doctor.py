"""Offline installation checks. Keep this import path free of third-party packages."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
from importlib import metadata, util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import sys
import tempfile
import time

from . import db, paths
from .branding import PRODUCT_VERSION
from .diagnostics import HealthCheck, HealthReport
from .i18n import tr, utf8_output


DEPENDENCIES = ('httpx', 'socksio', 'certifi', 'keyring', 'tzdata', 'cryptography')
API_PORT = 8765
GATEWAY_PORT = 8899
CHECK_SECONDS = 10
REINSTALL = tr('Переустановите программу в этом окружении.', 'Reinstall the application in this environment.')
CHECK_DATA = tr('Проверьте путь --data и права на папку.', 'Check the --data path and directory permissions.')
CLOSE_DB = tr('Закройте приложение и повторите проверку на локальной копии базы.',
              'Close the application and retry on a local copy of the database.')


def _installation(package):
    if paths.FROZEN:
        return 'frozen'
    root = package.parent
    if (root / 'pyproject.toml').is_file() and (root / 'proxytool.py').is_file():
        return 'source'
    if (root / 'proxytool.py').is_file() and (root / 'requirements.txt').is_file():
        return 'headless'
    return 'wheel'


def _pins(package, installation):
    try:
        if installation == 'wheel':
            lines = metadata.requires('proxy-workbench') or ()
        elif installation == 'frozen':
            return {}
        else:
            lines = (package.parent / 'requirements.txt').read_text(encoding='utf-8').splitlines()
    except (metadata.PackageNotFoundError, OSError, UnicodeError):
        return {}
    pins = {}
    for line in lines:
        match = re.fullmatch(r'([\w-]+)(?:\[[^]]+\])?\s*==\s*([^;\s]+)', line.strip())
        if match:
            pins[match[1].lower()] = match[2]
    return pins


def _dependency(name, pin, frozen):
    # Discovery avoids invoking keyring backends or loading a broken dependency.
    present = False
    try:
        present = util.find_spec(name) is not None
        version = metadata.version(name) if present else None
    except (metadata.PackageNotFoundError, ValueError, ImportError, OSError):
        version = None
    if not version:
        if frozen and present:
            return HealthCheck(name, True, detail=tr('в сборке, версия неизвестна',
                                                     'bundled, version unavailable'))
        return HealthCheck(name, False, 'DEPENDENCY_MISSING',
                           tr('нет модуля или метаданных', 'module or metadata missing'), REINSTALL)
    params = dict(version=version, expected=pin)
    if pin and version != pin:
        return HealthCheck(name, False, 'DEPENDENCY_VERSION',
                           tr(f'{version}, требуется {pin}', f'{version}, expected {pin}'), REINSTALL, params)
    return HealthCheck(name, True, detail=version, params=params)


def _resources(package, installation):
    broken = []
    for name, keys in (('sources.json', ()), ('source-catalog.json', ('sources',)),
                       ('openapi.json', ('openapi', 'paths')), ('data/service_sets.json', ('presets', 'service_sets'))):
        try:
            content = json.loads((package / name).read_text(encoding='utf-8'))
            if not content or (not keys and not isinstance(content, list)) or (
                    keys and (not isinstance(content, dict) or not all(content.get(k) for k in keys))):
                broken.append(name)
        except (ValueError, RecursionError, OSError):
            broken.append(name)
    if installation != 'headless':
        ui = package / 'ui'
        files = {'index.html', 'style.css', 'app.js', 'bootstrap.js'}
        try:
            html = (ui / 'index.html').read_text(encoding='utf-8')
            files.update(re.findall(r'(?:src|href)="/([\w.-]+\.(?:js|css))\b', html))
        except (OSError, UnicodeError):
            broken.append('ui/index.html')
        files.update(f'i18n/{lang}.js' for lang in ('de', 'es', 'fr', 'it', 'ja', 'pl', 'pt', 'tr', 'uk', 'zh'))
        docs = package.parent / 'docs' if installation == 'source' else package / 'demo'
        for root, names in ((ui, sorted(files)), (docs, ('demo.html', 'demo.css', 'demo.js', 'privacy.md', 'privacy.ru.md'))):
            for name in names:
                try:
                    with (root / name).open('rb') as stream:
                        if stream.read(1):
                            continue
                except OSError:
                    pass
                broken.append(f'{root.name}/{name}')
    if broken:
        return HealthCheck('resources', False, 'RESOURCES_INVALID', ', '.join(sorted(set(broken))), REINSTALL)
    return HealthCheck('resources', True, detail=installation)


def _storage(data):
    folder = data
    try:
        while not folder.exists() and folder.parent != folder:
            folder = folder.parent
        free = shutil.disk_usage(folder).free
        # The same minimum workspace used for a fresh schema in db.migrate.
        enough = free >= 1024 * 1024
        yield HealthCheck('disk', enough, None if enough else 'DISK_LOW', f'{free / 1048576:.1f} MiB',
                          '' if enough else tr('Освободите место на диске.', 'Free some disk space.'),
                          {'free_bytes': free})
    except OSError:
        yield HealthCheck('disk', False, 'DISK_UNAVAILABLE', tr('объём неизвестен', 'unknown capacity'), CHECK_DATA)
    try:
        # TemporaryFile owns its scratch file. Never touch an existing user's
        # file or create a missing installation directory during diagnosis.
        with tempfile.TemporaryFile(dir=folder) as probe:
            probe.write(b'1')
            probe.flush()
        detail = tr('папка доступна для записи', 'directory writable') if folder == data else tr(
            'родительская папка доступна для записи', 'nearest existing parent writable')
        yield HealthCheck('data', True, detail=detail, params={'exists': folder == data})
    except OSError:
        yield HealthCheck('data', False, 'DATA_UNWRITABLE', tr('запись невозможна', 'write failed'), CHECK_DATA)


def _database(path):
    deadline = None
    try:
        if not path.exists():
            return HealthCheck('database', True, detail=tr('новая установка, базы ещё нет',
                                                           'no database yet'), params={'type': 'missing'})
        if not path.is_file() or path.stat().st_size == 0:
            return HealthCheck('database', False, 'DATABASE_INVALID',
                               tr('пустая база или неверный тип файла', 'empty or invalid file'), CHECK_DATA)
        # A closed WAL database opened with mode=ro alone can create auxiliary
        # WAL/SHM files. Never ignore a live WAL when checking integrity.
        wal = Path(str(path) + '-wal')
        shm = Path(str(path) + '-shm')
        if wal.exists() != shm.exists() or Path(str(path) + '-journal').exists():
            return HealthCheck('database', False, 'DATABASE_BUSY',
                               tr('есть незавершённый журнал', 'pending database journal'), CLOSE_DB)
        uri = path.absolute().as_uri() + '?mode=ro' + ('' if wal.exists() else '&immutable=1')
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as conn:
            conn.execute('PRAGMA trusted_schema=OFF')
            conn.execute('PRAGMA query_only=ON')
            conn.execute('BEGIN')
            version, app_id = db.read_header(conn)
            params = {'type': 'sqlite', 'sqlite_version': sqlite3.sqlite_version,
                      'schema': version, 'expected': db.SCHEMA_VERSION}
            if app_id != db.APPLICATION_ID:
                return HealthCheck('database', False, 'DATABASE_FOREIGN',
                                   tr('SQLite без идентификатора Workbench', 'SQLite without a Workbench ID'),
                                   CHECK_DATA, params)
            params['type'] = 'workbench'
            detail = f'SQLite, schema {version}'
            if version != db.SCHEMA_VERSION:
                action = (tr('Обновите приложение.', 'Update the application.') if version > db.SCHEMA_VERSION else
                          tr('Сохраните резервную копию перед обновлением базы.',
                             'Back up the data before upgrading the database.'))
                return HealthCheck('database', False, 'DATABASE_VERSION', detail, action, params)
            if not {'endpoints', 'collections', 'results', 'membership'}.issubset(db.tables(conn)):
                return HealthCheck('database', False, 'DATABASE_SCHEMA', detail, CLOSE_DB, params)
            # Avoid an unbounded page scan on large, slow or damaged media.
            deadline = time.monotonic() + CHECK_SECONDS
            conn.set_progress_handler(lambda: time.monotonic() >= deadline, 10_000)
            if conn.execute('PRAGMA quick_check(1)').fetchone() != ('ok',):
                return HealthCheck('database', False, 'DATABASE_CORRUPT', detail, CLOSE_DB, params)
            params['quick_check'] = 'ok'
            if not os.access(path, os.W_OK):
                return HealthCheck('database', False, 'DATABASE_READ_ONLY', detail, CHECK_DATA, params)
            return HealthCheck('database', True, detail=detail + ', quick_check OK', params=params)
    except (OSError, sqlite3.Error):
        if deadline is not None and time.monotonic() >= deadline:
            return HealthCheck('database', False, 'DATABASE_CHECK_INCOMPLETE',
                               tr('проверка SQLite не завершилась вовремя', 'SQLite check timed out'), CLOSE_DB)
        return HealthCheck('database', False, 'DATABASE_UNREADABLE',
                           tr('не удалось прочитать SQLite', 'cannot read SQLite'), CLOSE_DB)


def _ports(ports):
    with ExitStack() as stack:
        for name, port in ports:
            try:
                sock = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                sock.bind(('127.0.0.1', port))
                actual = sock.getsockname()[1]
                yield HealthCheck(name, True, detail=f'127.0.0.1:{actual}', params={'port': actual})
            except (OSError, OverflowError):
                yield HealthCheck(name, False, 'PORT_UNAVAILABLE', f'127.0.0.1:{port}',
                                  tr('Закройте другую копию программы или выберите свободный порт.',
                                     'Close the other instance or choose a free port.'), {'port': port})


def inspect(data, *, port=0, api_port=API_PORT, gateway_port=GATEWAY_PORT):
    package = paths.PACKAGE
    installation = _installation(package)
    python_ok = sys.version_info >= (3, 11)
    checks = [HealthCheck('version', True, detail=PRODUCT_VERSION),
              HealthCheck('python', python_ok, None if python_ok else 'PYTHON_VERSION', sys.version.split()[0],
                          '' if python_ok else tr('Установите Python 3.11 или новее.', 'Install Python 3.11 or newer.'))]
    pins = _pins(package, installation)
    checks.extend(_dependency(name, pins.get(name), installation == 'frozen') for name in DEPENDENCIES)
    checks.append(_resources(package, installation))
    try:
        folder = paths.default_data() if data is None else Path(data)
    except (OSError, RuntimeError, ValueError):
        checks.append(HealthCheck('data', False, 'DATA_UNAVAILABLE',
                                  tr('не удалось определить папку', 'cannot resolve the directory'), CHECK_DATA))
    else:
        checks.extend(_storage(folder))
        checks.append(_database(folder / db.DB_FILENAME))
    ports = [('api_port', api_port), ('gateway_port', gateway_port)]
    if installation != 'headless':
        ports.append(('gui_port', port))
    checks.extend(_ports(ports))
    return HealthReport(tuple(checks))


def run(*, data=None, port=0, api_port=API_PORT, gateway_port=GATEWAY_PORT, as_json=False, port_details=False):
    utf8_output()
    report = inspect(data, port=port, api_port=api_port, gateway_port=gateway_port)
    result = dict(report.to_dict(), internet_checked=False)
    if port_details:
        from . import port_diagnostics
        try:
            folder = paths.default_data() if data is None else Path(data)
        except (OSError, RuntimeError, ValueError):
            folder = None
        if folder is not None:
            details = port_diagnostics.inspect(
                folder, port=None if _installation(paths.PACKAGE) == 'headless' else port,
                api_port=api_port, gateway_port=gateway_port)
            result['port_details'] = details
            if details['conflicts'] or details['duplicate_group_ports'] or details['invalid']:
                result['ok'] = False
    if as_json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(report.render())
        if 'port_details' in result:
            for entry in result['port_details']['ports']:
                print(entry['detail'])
                if entry['conflict'] or not report.ok:
                    print(entry['action'])
            if result['port_details']['duplicate_group_ports']:
                print(tr('Несколько групп используют один порт. Выберите разные порты.',
                         'Multiple groups use one port. Choose distinct ports.'))
        print(tr('Доступ в интернет не проверялся.', 'Internet access was not tested.'))
    return 0 if result['ok'] else 1


def _explain(code, as_json):
    from .doctor_explain import explain

    utf8_output()
    entry = explain(code)
    known = entry is not None
    code, title, action = entry or (
        'UNKNOWN_CODE', tr('Неизвестный код ошибки.', 'Unknown error code.'),
        tr('Передайте только один код, например doctor --explain E_DATA_WRITE. Не вставляйте журналы и пароли.',
           'Pass a single code such as doctor --explain E_DATA_WRITE. Keep logs and passwords out of the command.'))
    if as_json:
        print(json.dumps(dict(ok=known, code=code, title=title, action=action, internet_checked=False),
                         ensure_ascii=False))
    else:
        print(f'[{code}] {title}\n{action}', file=sys.stdout if known else sys.stderr)
    return 0 if known else 2


def parser(*, lookup=False):
    parser = argparse.ArgumentParser(prog='proxy-workbench doctor', exit_on_error=not lookup,
                                     description=tr('Проверка установки без сетевых запросов.',
                                                    'Check the installation without network requests.'))
    parser.add_argument('--data', type=Path)
    parser.add_argument('--json', dest='as_json', action='store_true')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--api-port', type=int, default=API_PORT)
    parser.add_argument('--gateway-port', type=int, default=GATEWAY_PORT)
    parser.add_argument('--port-details', action='store_true',
                        help=tr('Сопоставить порты с сохранёнными локальными настройками.',
                                'Compare ports with saved local settings.'))
    parser.add_argument('--explain', metavar='CODE', action='append', default=argparse.SUPPRESS,
                        help=tr('Объяснить один код ошибки без запуска проверок.',
                                'Explain one error code without running checks.'))
    return parser


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    lookup = any(arg.startswith('--e') and '--explain'.startswith(arg.partition('=')[0]) for arg in argv)
    command = parser(lookup=lookup)
    if lookup:
        # argparse's default errors include offending values. Even a pasted
        # multi-word log or an option-like secret must stay out of both streams.
        try:
            args, extra = command.parse_known_args(argv)
        except argparse.ArgumentError:
            return _explain(None, '--json' in argv)
        codes = getattr(args, 'explain', ())
        return _explain(codes[0] if not extra and len(codes) == 1 else None, args.as_json)
    return run(**vars(command.parse_args(argv)))
