"""Local installation checks with an optional direct HTTPS probe."""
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
import stat
import sys
import tempfile
import time

from proxy_workbench.base.storage import db
from proxy_workbench.base import paths
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.diagnostics import HealthCheck, HealthReport
from proxy_workbench.base.i18n import tr, utf8_output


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
        # The last one is no language: it holds the keys that the compressed packs share.
        files.update(f'i18n/{name}.js' for name in ('ar', 'az', 'bn', 'de', 'es', 'fa', 'fr', 'hi', 'id', 'it', 'ja', 'kk', 'ko', 'my',
                                                    'pl', 'pt', 'tr', 'uk', 'ur', 'uz', 'vi', 'zh', 'keys'))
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


# Leftovers of interrupted writes and restores. The scan reads names and lstat
# metadata only: never file contents, never through a symbolic link, never a
# write, lock acquisition beyond a released shared probe, or cleanup.
RECENT_SECONDS = 15 * 60
MAX_DEPTH = 4
MAX_ENTRIES = 20_000
SQLITE_BASES = ('.sqlite3', '.sqlite', '.db')
SQLITE_SIDECARS = ('-journal', '-wal', '-shm')
SKIP_DIRS = frozenset(('vault',))
UPDATE_STATE = 'update-state.json'
SYSTEM_PROXY_JOURNAL = 'system-proxy-recovery.json'
RECOVERY_TYPES = {
    'sqlite_journal': (
        tr('журнал SQLite', 'SQLite journal'),
        tr('Не удаляйте: SQLite завершит или откатит запись при следующем открытии. Закройте все копии и '
           'процессы Workbench, запустите приложение один раз и повторите проверку.',
           'Do not delete it: SQLite completes or rolls back the write on the next open. Close every '
           'Workbench copy and worker, start the application once and run the check again.')),
    'temporary_file': (
        tr('временный файл атомарной записи', 'temporary file of an atomic write'),
        tr('Основной файл не заменён частичной записью. Повторите прерванную операцию. Удалять вручную '
           'можно только при закрытом приложении и после копии папки данных.',
           'The target file was not replaced by a partial write. Repeat the interrupted operation. Remove '
           'it manually only with the application closed and after copying the data folder.')),
    'restore_temp': (
        tr('временный файл восстановления', 'restore temporary file'),
        tr('Восстановление файла прервано до его замены. Повторите восстановление штатной командой.',
           'A file restore stopped before replacing the file. Repeat the restore with the usual command.')),
    'backup_snapshot': (
        tr('незавершённый снимок резервной копии', 'incomplete backup snapshot'),
        tr('Резервное копирование или восстановление базы прервано. Повторите его: готовая копия '
           'публикуется только после проверки.',
           'A database backup or restore was interrupted. Repeat it: a finished copy is published only '
           'after verification.')),
    'backup_unverified': (
        tr('резервная копия без манифеста', 'backup without a manifest'),
        tr('Копия не проверена. Не используйте её для восстановления, создайте новую резервную копию.',
           'The copy is unverified. Do not restore from it; create a new backup.')),
    'interrupted_update': (
        tr('прерванное обновление', 'interrupted update'),
        tr('Не удаляйте файл состояния: он нужен для отката. Используйте штатный откат обновления.',
           'Keep the state file: rollback needs it. Use the application update rollback.')),
    'system_proxy_journal': (
        tr('журнал восстановления системного прокси', 'system proxy recovery journal'),
        tr('Переключение системного прокси не завершено. Не удаляйте журнал, примите восстановление в '
           'приложении.',
           'A system proxy change did not finish. Keep the journal and accept recovery in the application.')),
}


def _artifact_type(name, is_dir, parent, siblings):
    if is_dir:
        return 'backup_snapshot' if name.startswith('.pwb-snapshot-') else None
    if name.endswith('.restore-tmp'):
        return 'restore_temp'
    if name.endswith('.tmp') or name.startswith(('.pwb-transfer-', '.pwb-sealed-', '.stage-')):
        return 'temporary_file'
    for suffix in SQLITE_SIDECARS:
        if name.endswith(suffix) and name[:-len(suffix)].endswith(SQLITE_BASES):
            return 'sqlite_journal'
    if (parent == db.BACKUP_DIRNAME and name.startswith(db.DB_FILENAME) and name.endswith('.bak')
            and name + db.MANIFEST_SUFFIX not in siblings):
        return 'backup_unverified'
    if name == UPDATE_STATE + '.pending' and UPDATE_STATE not in siblings:
        # A pending record next to its receipt is a finished update kept for rollback.
        return 'interrupted_update'
    if name == SYSTEM_PROXY_JOURNAL:
        return 'system_proxy_journal'
    return None


def _lock_held(path):
    """True when another holder owns the lock. The shared probe is released at once."""
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        return False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return False
        if os.name == 'nt':
            import msvcrt
            try:
                msvcrt.locking(fd, msvcrt.LK_NBRLCK, 1)
            except OSError:
                return True
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except OSError:
                return True
            fcntl.flock(fd, fcntl.LOCK_UN)
        return False
    finally:
        os.close(fd)


def _scan(root):
    """Return (type, lstat, size) artifacts and lock files. Bounded, never follows symlinks."""
    found, locks = [], []
    skipped, truncated = 0, False
    seen = 0
    stack = [(root, '', 0)]
    while stack:
        folder, parent, depth = stack.pop()
        try:
            with os.scandir(folder) as iterator:
                entries = list(iterator)
        except OSError:
            skipped += 1
            continue
        siblings = {entry.name for entry in entries}
        for entry in entries:
            seen += 1
            if seen > MAX_ENTRIES:
                truncated = True
                stack.clear()
                break
            try:
                if entry.is_symlink():
                    skipped += 1
                    continue
                info = entry.stat(follow_symlinks=False)
            except OSError:
                skipped += 1
                continue
            is_dir = stat.S_ISDIR(info.st_mode)
            if not is_dir and not stat.S_ISREG(info.st_mode):
                continue
            kind = _artifact_type(entry.name, is_dir, parent, siblings)
            if kind == 'backup_snapshot':
                size = 0
                try:
                    with os.scandir(entry.path) as inner:
                        for child in inner:
                            if not child.is_symlink() and child.is_file(follow_symlinks=False):
                                size += child.stat(follow_symlinks=False).st_size
                except OSError:
                    pass
                found.append((kind, info, size))
            elif kind:
                found.append((kind, info, info.st_size))
            elif is_dir:
                if entry.name not in SKIP_DIRS and depth + 1 < MAX_DEPTH:
                    stack.append((entry.path, entry.name, depth + 1))
            elif entry.name.endswith('.lock'):
                locks.append(entry.path)
    return found, locks, skipped, truncated


def recovery(data, *, now=None):
    """Count leftovers of interrupted writes in an explicit data folder. Report only."""
    result = dict(mode='report_only', outcome='unavailable', ok=False, active=False, total=0, stale=0,
                  recent=0, bytes=0, types=[], skipped=0, truncated=False, removed=0)
    if data is None:
        result.update(reason='explicit_data_required',
                      action=tr('Укажите папку данных через --data.', 'Pass the data folder with --data.'))
        return result
    root = Path(data).absolute()
    try:
        info = os.lstat(root)
    except OSError:
        info = None
    if info is None or not stat.S_ISDIR(info.st_mode):
        result.update(reason='data_directory_required', action=tr(
            'Укажите существующую папку данных, не символическую ссылку.',
            'Pass an existing data folder that is not a symbolic link.'))
        return result
    when = time.time() if now is None else now
    found, locks, skipped, truncated = _scan(root)
    active = any(_lock_held(path) for path in locks)
    groups = {}
    for kind, entry, size in found:
        group = groups.setdefault(kind, dict(type=kind, count=0, stale=0, recent=0, active=0, bytes=0))
        group['count'] += 1
        group['bytes'] += size
        if kind == 'sqlite_journal' and active:
            # An open WAL database keeps its sidecars while idle; its mtime proves nothing.
            group['active'] += 1
        elif when - entry.st_mtime < RECENT_SECONDS:
            # Includes future stamps: a skewed clock cannot prove an old failure.
            group['recent'] += 1
        else:
            group['stale'] += 1
    types = []
    for kind in RECOVERY_TYPES:
        if kind in groups:
            label, action = RECOVERY_TYPES[kind]
            types.append(dict(groups[kind], label=label, action=action))
    stale = sum(group['stale'] for group in types)
    busy = sum(group['recent'] + group['active'] for group in types)
    if stale:
        outcome = 'interrupted'
        action = tr('Остались следы прерванной операции. Выполните советы по каждому типу. Doctor ничего не '
                    'удаляет.', 'An interrupted operation left files behind. Follow the advice for each type. '
                    'Doctor removes nothing.')
        if active:
            action += ' ' + tr('Сначала дождитесь завершения работы Workbench и закройте его.',
                               'First let Workbench finish and close it.')
    elif busy:
        outcome = 'in_progress'
        action = tr('Похоже, запись ещё идёт или только что прервалась. Ничего не удаляйте и повторите проверку '
                    'через 15 минут при закрытом приложении.',
                    'A write appears to be running or just stopped. Remove nothing and check again in 15 '
                    'minutes with the application closed.')
    elif truncated:
        outcome = 'incomplete'
        action = tr('Папка слишком большая для полной проверки. Повторите на закрытой копии с меньшим объёмом.',
                    'The folder is too large for a full check. Retry on a closed, smaller copy.')
    else:
        outcome = 'clean'
        action = ''
    result.update(outcome=outcome, ok=outcome in ('clean', 'in_progress'), active=active,
                  total=sum(group['count'] for group in types), stale=stale,
                  recent=sum(group['recent'] for group in types),
                  bytes=sum(group['bytes'] for group in types), types=types, skipped=skipped,
                  truncated=truncated, action=action)
    return result


def _render_recovery(report):
    titles = {
        'clean': tr('следов прерванной записи нет', 'no leftovers of interrupted writes'),
        'in_progress': tr('операция идёт или только что прервалась', 'an operation is running or just stopped'),
        'interrupted': tr('найдены следы прерванной операции', 'an interrupted operation left files behind'),
        'incomplete': tr('проверка неполная', 'incomplete check'),
        'unavailable': tr('проверка невозможна', 'check unavailable'),
    }
    lines = [tr('Восстановление: ', 'Recovery: ') + titles[report['outcome']] + '.']
    if report['active']:
        lines.append(tr('Workbench сейчас держит блокировку данных.', 'Workbench currently holds a data lock.'))
    for group in report['types']:
        lines.append(tr(f"  {group['label']}: {group['count']} (старых {group['stale']}, свежих {group['recent']}, "
                        f"активных {group['active']}), {group['bytes'] / 1024:.1f} KiB",
                        f"  {group['label']}: {group['count']} (stale {group['stale']}, recent {group['recent']}, "
                        f"active {group['active']}), {group['bytes'] / 1024:.1f} KiB"))
        lines.append('    ' + group['action'])
    if report['skipped']:
        lines.append(tr(f"Пропущено без перехода: {report['skipped']} (символические ссылки или нет доступа).",
                        f"Skipped without following: {report['skipped']} (symbolic links or no access)."))
    if report.get('action'):
        lines.append(report['action'])
    return '\n'.join(lines)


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


def run(*, data=None, port=0, api_port=API_PORT, gateway_port=GATEWAY_PORT, as_json=False, port_details=False,
        recovery_check=False, check_internet=False):
    utf8_output()
    report = inspect(data, port=port, api_port=api_port, gateway_port=gateway_port)
    if check_internet is True:
        from . import doctor_connectivity
        report = HealthReport((*report.checks, doctor_connectivity.check()))
    result = dict(report.to_dict(), internet_checked=check_internet is True)
    if port_details:
        from proxy_workbench.network import port_diagnostics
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
    if recovery_check:
        # Only an explicit folder: never the default installation or another user's data.
        result['recovery'] = recovery(data)
        if not result['recovery']['ok']:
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
        if 'recovery' in result:
            print(_render_recovery(result['recovery']))
        if not result['internet_checked']:
            print(tr('Доступ в интернет не проверялся.', 'Internet access was not tested.'))
    return 0 if result['ok'] else 1


def _explain(code, as_json):
    from .doctor_explain import explain

    utf8_output()
    entry = explain(code)
    if entry is None and isinstance(code, str) and code.upper().startswith('INTERNET_'):
        from .doctor_connectivity import advice
        entry = advice(code.upper())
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
                                     description=tr('По умолчанию установка проверяется без сетевых запросов.',
                                                    'Check the installation offline by default.'))
    parser.add_argument('--data', type=Path)
    parser.add_argument('--json', dest='as_json', action='store_true')
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--api-port', type=int, default=API_PORT)
    parser.add_argument('--gateway-port', type=int, default=GATEWAY_PORT)
    parser.add_argument('--check-internet', action='store_true',
                        help=tr('Один прямой запрос HTTPS к www.google.com/generate_204 без прокси. '
                                'Сервис увидит ваш IP-адрес.',
                                'Make one direct HTTPS request to www.google.com/generate_204 without a proxy. '
                                'The service sees your IP address.'))
    parser.add_argument('--port-details', action='store_true',
                        help=tr('Сопоставить порты с сохранёнными локальными настройками.',
                                'Compare ports with saved local settings.'))
    parser.add_argument('--recovery', dest='recovery_check', action='store_true',
                        help=tr('Сосчитать следы прерванной записи или восстановления в папке --data. '
                                'Ничего не удаляет.',
                                'Count leftovers of interrupted writes or restores in the --data folder. '
                                'Removes nothing.'))
    parser.add_argument('--migration-plan', action='store_true', default=argparse.SUPPRESS,
                        help=tr('Проверить закрытую базу в папке --data.', 'Inspect a stopped --data profile only.'))
    parser.add_argument('--rehearse-in', metavar='FOLDER', default=argparse.SUPPRESS,
                        help=tr('Для --migration-plan выполнить обновление на временной копии в личной папке.',
                                'With --migration-plan, upgrade a disposable copy inside a private directory.'))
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
    if '--migration-plan' in argv:
        # Do not run installation checks, the disk write probe or socket probes.
        from proxy_workbench.workspace import migration_plan
        return migration_plan.run(argv)
    args = command.parse_args(argv)
    if getattr(args, 'migration_plan', False) or hasattr(args, 'rehearse_in'):
        command.error(tr('Укажите --migration-plan полностью.', 'Spell out --migration-plan in full.'))
    # Keep old abbreviations such as --api-p without letting a new prefix
    # silently authorize the only outbound operation.
    if args.check_internet and '--check-internet' not in argv:
        command.error(tr('Укажите --check-internet полностью.', 'Spell out --check-internet in full.'))
    if args.recovery_check and args.data is None:
        command.error(tr('--recovery требует явной папки --data.', '--recovery requires an explicit --data folder.'))
    return run(**vars(args))
