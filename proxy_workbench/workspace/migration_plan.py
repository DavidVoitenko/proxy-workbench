"""Inspect a stopped database and optionally rehearse its upgrade outside the profile."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, closing
from itertools import zip_longest
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from proxy_workbench.base.storage import backup_recovery, db
from proxy_workbench.desktop import artifacts as desktop_artifacts
from . import guard as workspace_guard, move as workspace_move
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.i18n import tr, utf8_output


class _Refusal(Exception):
    """Only fixed reason codes cross the output boundary."""


def _folder(value):
    try:
        folder = workspace_move._path(value)
    except db.DbError:
        raise _Refusal('unsafe_path') from None
    if not folder.is_dir():
        raise _Refusal('folder_missing')
    return folder


def _check_database(reader, version):
    if (reader.execute('PRAGMA integrity_check(1)').fetchone() != ('ok',)
            or reader.execute('PRAGMA foreign_key_check').fetchone() is not None):
        raise _Refusal('invalid_database')
    if not backup_recovery._complete_schema(reader, version):
        raise _Refusal('incomplete_schema')


def _space(directory, needed):
    free = shutil.disk_usage(directory).free
    return dict(required_bytes=needed, available_bytes=free, enough=free >= needed)


def _plan_space(source, before, conn, version):
    """Account for the verified copy remaining on disk during migration."""
    workspace = db.migration_workspace_bytes(version, before.st_size)
    backup = db.backup_workspace_bytes(conn)
    destination = source / db.BACKUP_DIRNAME
    if os.path.lexists(destination):
        destination = _folder(destination)
    else:
        destination = source
    same = source.stat().st_dev == destination.stat().st_dev
    result = dict(workspace_bytes=workspace, backup_bytes=backup,
                  same_volume=same, data=_space(source, workspace + (backup if same else 0)))
    if not same:
        result['backups'] = _space(destination, backup)
    if not os.access(destination, os.W_OK | os.X_OK):
        raise _Refusal('backup_read_only')
    return result


def _check_original_fields(reader, upgraded):
    """Versions 18 through 21 add columns and indexes. All older fields must agree."""
    total = 0
    for name in db.tables(reader):
        if name == 'schema_migrations':
            continue
        columns = db.columns(reader, name)
        if not set(columns) <= set(db.columns(upgraded, name)):
            raise _Refusal('trial_data_changed')
        # Both views started as physical copies. Scan in table order so large
        # histories need neither an in-memory sort nor temporary files.
        fields = ','.join(db._ident(k) for k in columns)
        query = f'SELECT {fields} FROM {db._ident(name)} NOT INDEXED'
        for original, latest in zip_longest(reader.execute(query), upgraded.execute(query)):
            if original != latest or any(type(a) is not type(b) for a, b in zip(original, latest, strict=True)):
                raise _Refusal('trial_data_changed')
        total += 1
    return total


def _check_preserved(reader, upgraded):
    """Compare keys in their original order, allowing new default rows on legacy upgrades."""
    present = set(db.tables(reader))
    preserved = []
    for name in ('collections', 'membership', 'endpoints', 'profiles', 'schedules', 'pools'):
        if name not in present:
            continue
        key = db.primary_key(reader, name)
        if not key or key != db.primary_key(upgraded, name):
            raise _Refusal('trial_failed')
        fields = ','.join(db._ident(k) for k in key)
        sql = f'SELECT {fields} FROM {name} ORDER BY {fields}'
        current = iter(upgraded.execute(sql))
        for original in reader.execute(sql):
            if not any(row == original for row in current):
                raise _Refusal('trial_data_changed')
        preserved.append(name)
    return preserved


def _rehearse(source, version, conn, parent, recheck, plan):
    """Run the actual migration and read back its backup, then discard both."""
    scratch = _folder(parent)
    if scratch.is_relative_to(source) or os.path.samestat(scratch.stat(), source.stat()):
        raise _Refusal('separate_folder_required')
    if os.name == 'posix':
        info = scratch.stat()
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise _Refusal('private_folder_required')
    if not os.access(scratch, os.W_OK | os.X_OK):
        raise _Refusal('scratch_read_only')
    estimate = plan['space']['workspace_bytes'] + plan['space']['backup_bytes'] + plan['bytes']
    plan['trial_space'] = _space(scratch, estimate)
    if not plan['trial_space']['enough']:
        raise _Refusal('scratch_full')
    with ExitStack() as stack:
        if os.name == 'nt':
            from proxy_workbench.base.storage.private_windows import _Windows
            try:
                _Windows(scratch).directory(stack, scratch, create=False, private=True)
            except (OSError, ValueError):
                raise _Refusal('private_folder_required') from None
        root = stack.enter_context(tempfile.TemporaryDirectory(prefix='.pwb-migration-', dir=scratch))
        path = Path(root) / db.DB_FILENAME
        path.touch(mode=0o600, exist_ok=False)
        with closing(sqlite3.connect(path)) as copy:
            conn.backup(copy)
            copy.execute('PRAGMA trusted_schema=OFF')
            if not db._matching_snapshot(conn, copy):
                raise _Refusal('copy_mismatch')
        recheck()
        report = db.migrate(path, create=False, app_version=PRODUCT_VERSION)
        if (report.status != 'migrated' or report.previous_version != version
                or report.applied != tuple((step['version'], step['name']) for step in plan['steps'])
                or not report.backup or backup_recovery._check(report.backup)):
            raise _Refusal('trial_failed')
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)) as upgraded:
            upgraded.execute('PRAGMA trusted_schema=OFF')
            if db.read_header(upgraded) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
                raise _Refusal('trial_failed')
            _check_database(upgraded, db.SCHEMA_VERSION)
            if 18 <= version < db.SCHEMA_VERSION <= 21:
                # Full field comparison already includes the primary keys.
                verified = _check_original_fields(conn, upgraded)
                preserved = None
            else:
                verified = None
                preserved = _check_preserved(conn, upgraded)
        result = dict(schema=report.schema_version, backup_verified=True,
                      identity_tables=preserved, content_tables=verified, database_bytes=path.stat().st_size)
        recheck()
    return result


def _inspect(source, trial, result, recheck):
    path = source / db.DB_FILENAME
    if not os.path.lexists(path):
        raise _Refusal('database_missing')
    try:
        before = workspace_move._file(path)
    except db.DbError:
        raise _Refusal('unsafe_path') from None
    if before.st_size == 0:
        raise _Refusal('invalid_database')
    result['bytes'] = before.st_size
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA temp_store=MEMORY')
        version, identity = db.read_header(conn)
        if identity != db.APPLICATION_ID and (version, identity) != (0, 0):
            raise _Refusal('foreign_database')
        result['schema'] = version
        if version < 0:
            raise _Refusal('invalid_database')
        if version > db.SCHEMA_VERSION:
            raise _Refusal('newer_database')
        _check_database(conn, version)
        if not (os.access(path, os.W_OK) and os.access(source, os.W_OK | os.X_OK)):
            raise _Refusal('read_only')
        if version == db.SCHEMA_VERSION:
            result.update(status='current', steps=[], backup_required=False)
            return
        steps = [dict(version=m.version, name=m.name, boundary=m.version == version,
                      rebuild=m.version in db.DESTRUCTIVE_MIGRATIONS)
                 for m in db.MIGRATIONS if m.version >= version]
        result.update(steps=steps, backup_required=True, space=_plan_space(source, before, conn, version))
        if not all(item['enough'] for item in result['space'].values() if isinstance(item, dict)):
            raise _Refusal('insufficient_space')
        if db.database_contains_credentials(conn):
            raise _Refusal('backup_refused')
        recheck()
        if trial is not None:
            result['trial'] = _rehearse(source, version, conn, trial, recheck, result)
        result['status'] = 'upgrade'


def inspect(data, *, rehearse_in=None):
    """Only a successful final stability check may produce a positive result."""
    result = dict(ok=False, status='blocked', application_version=PRODUCT_VERSION,
                  expected=db.SCHEMA_VERSION, internet_checked=False, trial=None)
    try:
        source = _folder(data)
        with workspace_guard._stopped_source_guard(source, read_only=True) as (_, recheck):
            def stable():
                recheck()
                if (desktop_artifacts.first_launch_pending(source)
                        or os.path.lexists(source / (desktop_artifacts.UPDATE_STATE_NAME + '.pending'))):
                    raise _Refusal('pending_update')
            stable()
            backups = source / db.BACKUP_DIRNAME
            if os.path.lexists(backups):
                _folder(backups)
            last, skipped = backup_recovery.select(backups)
            result['last_good'] = (dict(schema=last.schema_version, created_at=last.created_at,
                                        bytes=last.bytes) if last else None)
            result['skipped_backups'] = len(skipped)
            stable()
            _inspect(source, rehearse_in, result, stable)
            stable()
    except _Refusal as exc:
        code = str(exc)
    except workspace_guard.WorkspaceTransferError as exc:
        code = exc.code
    except db.DbError as exc:
        code = exc.code
    except sqlite3.Error:
        code = 'invalid_database'
    except (OSError, ValueError, RecursionError, OverflowError):
        code = 'io_error'
    else:
        return dict(result, ok=True)
    if code in ('source_changed', 'instance_running', 'pending_wal_changes', 'pending_update'):
        result.pop('last_good', None)
    return dict(result, code=code, status='blocked', trial=None)


def _render(report):
    if 'schema' in report:
        print(tr('Схема базы', 'Database schema'), report['schema'], '→', report['expected'])
    if report.get('steps'):
        print(tr('Шаги с повторной проверкой исходной версии', 'Steps including the starting version'),
              ', '.join(str(m['version']) for m in report['steps']))
        print(tr('Нужна новая резервная копия.', 'A new backup is required.'))
        for name in ('data', 'backups'):
            if item := report['space'].get(name):
                print(name, tr('нужно байтов', 'bytes needed'), item['required_bytes'],
                      tr('доступно', 'available'), item['available_bytes'])
    if 'last_good' in report:
        print(tr('Проверенная местная копия', 'Verified local backup'),
              report['last_good']['schema'] if report['last_good'] else tr('нет', 'none'))
    if report['ok']:
        if report['trial']:
            print(tr('Пробное обновление и проверка копии прошли.', 'Trial migration and backup check passed.'))
            if report['trial']['content_tables'] is not None:
                print(tr('Все исходные поля совпали. Таблиц проверено', 'All original fields matched. Tables checked'),
                      report['trial']['content_tables'])
        elif report['status'] == 'current':
            print(tr('Схема уже актуальна.', 'The schema is current.'))
        else:
            print(tr('План готов. Для пробного запуска укажите --rehearse-in.',
                     'Plan ready. Use --rehearse-in to try it on a copy.'))
    else:
        print(tr('Проверка остановлена', 'Check stopped'), report['code'])
        if report['code'] in ('newer_database', 'invalid_database', 'incomplete_schema'):
            print(tr('Сохраните исходные файлы. Используйте совместимую версию или восстановите копию в другую папку.',
                     'Keep the originals. Use a compatible build or restore a backup to a separate folder.'))
        elif report['code'] in ('instance_running', 'pending_changes', 'pending_wal_changes', 'source_changed'):
            print(tr('Закройте приложение и все процессы записи. Не удаляйте журналы.',
                     'Close the app and all writers. Keep the journals intact.'))
    print(tr('Профиль не изменён.', 'The profile was not modified.'))


def run(argv):
    utf8_output()
    parser = argparse.ArgumentParser(prog='proxy-workbench doctor', allow_abbrev=False,
                                     description=tr('Проверить обновление закрытой базы на копии.',
                                                    'Plan an upgrade of a stopped database.'))
    parser.add_argument('--migration-plan', action='store_true', required=True)
    parser.add_argument('--data', action='append', required=True, metavar='FOLDER')
    parser.add_argument('--rehearse-in', action='append', metavar='PRIVATE_FOLDER')
    parser.add_argument('--json', dest='as_json', action='store_true')
    args = parser.parse_args(argv)
    if len(args.data) != 1 or len(args.rehearse_in or ()) > 1:
        parser.error(tr('Укажите каждую папку один раз.', 'Supply each directory once.'))
    report = inspect(args.data[0], rehearse_in=args.rehearse_in[0] if args.rehearse_in else None)
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False))
    else:
        _render(report)
    return 0 if report['ok'] else 1
