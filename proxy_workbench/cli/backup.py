"""Backup, restore and maintenance commands.

Resolve helpers through proxytool at call time to preserve existing overrides.
"""
from __future__ import annotations


def _cmd_backup(workbench, args, action):
    """``backup create|list|verify|verify-restore|preview|restore|rollback|retention|cleanup|rebind``.

    Only `create` and `list` existed, so the rest of F24 -- the restore preview
    into a new data path, retention/cleanup with a preview, the rollback of a
    migration and the secret rebind after a restore -- was a library nothing
    could reach: `grep` over the product found no caller of `db.restore`,
    `db.retention_preview`, `db.apply_retention`, `db.cleanup`, `db.rollback` or
    `db.rebind_secrets`.  A `backup create` nobody could use is not a backup.
    Every destructive step is a two-call contract: the first prints what *would*
    happen, the second applies it only with ``--apply``.
    """
    from proxy_workbench.base.storage import db as store
    from proxy_workbench.proxies.checks.engine import (
        WorkbenchError, _cmd_backup_cleanup, _cmd_backup_rebind, _cmd_backup_restore, emit, tr,
    )

    if getattr(args, 'protect_history', False) and action != 'retention':
        raise WorkbenchError(tr('Для --protect-history выберите backup retention.',
                                'Use --protect-history with backup retention.'), 'E_VALIDATION_FIELD')
    if action == 'verify-restore':
        return _verify_restore(workbench, args)
    if getattr(args, 'verify_all', False):
        return _verify_all(workbench, args)
    if getattr(args, 'last_good', False) or getattr(args, 'confirm_restore', None) is not None:
        return _last_good(workbench, args, action)
    backup_dir = workbench.backup_dir
    if action in ('create', 'now'):
        manifest = workbench.backup_create(reason='manual')
        return emit(args, manifest.to_dict() if hasattr(manifest, 'to_dict') else str(manifest),
                    tr(f'Резервная копия: {manifest.path} (sha256 {manifest.sha256[:16]}…)',
                       f'backup: {manifest.path} (sha256 {manifest.sha256[:16]}…)'))
    if action in ('list', ''):
        rows = workbench.backup_list()
        return emit(args, rows, '\n'.join(f"{row['name']} {row['size']} " + tr('байт', 'bytes') for row in rows)
                    or tr('Резервных копий нет.', 'no backups yet'))
    if action == 'verify':
        found = store.list_backups(backup_dir)
        if not found:
            return emit(args, {'checked': 0}, tr('Резервных копий нет.', 'no backups yet'))
        checked = [{'path': item.path, 'ok': store.verify_backup(item)} for item in found]
        broken = [item['path'] for item in checked if not item['ok']]
        if broken:
            raise WorkbenchError(tr('Копия повреждена или не совпадает: ' + ', '.join(broken),
                                    'a backup is corrupt or does not match: ' + ', '.join(broken)),
                                 'E_DATA_BACKUP_FAILED')
        return emit(args, {'checked': len(checked), 'ok': True},
                    tr(f'Проверено копий: {len(checked)}', f'backups checked: {len(checked)}'))
    if action in ('preview', 'restore', 'rollback'):
        try:
            return _cmd_backup_restore(workbench, args, action)
        except (OSError, ValueError):
            raise WorkbenchError(tr('Копию не удалось прочитать или записать. Проверьте папку и выберите копию из backup list.',
                                    'the backup could not be read or written. Check the folder and choose a copy from backup list.'),
                                 'E_DATA_BACKUP_FAILED') from None
    if action in ('retention', 'cleanup'):
        return _cmd_backup_cleanup(workbench, args, action)
    if action == 'rebind':
        return _cmd_backup_rebind(workbench, args)
    raise WorkbenchError(tr(f'Неизвестное действие backup: {action}', f'unknown backup action: {action}'),
                         'E_VALIDATION_FIELD')


def _backup_target(args, workbench):
    """Where a restore would put its files.  Always explicit: a restore never
    guesses the folder it overwrites."""
    from proxy_workbench.proxies.checks.engine import Path, WorkbenchError, tr

    target = getattr(args, 'to_data', None)
    if not target:
        raise WorkbenchError(tr('Укажите папку назначения: --to-data ПАПКА',
                                'name the target folder: --to-data PATH'), 'E_VALIDATION_FIELD')
    return Path(target)


def _cmd_backup_restore(workbench, args, action):
    from proxy_workbench.base.storage import db as store
    from proxy_workbench.proxies.checks.engine import Path, WorkbenchError, _backup_target, emit, tr

    target = _backup_target(args, workbench)
    if action == 'rollback':
        # Rollback restores the file a pre-migration backup recorded, so it takes
        # that backup by name (or the newest one) and the target folder.
        # `args.items[0]` is the action itself; a named backup is the first
        # positional after it.
        wanted = next((item for item in (args.items or [])[1:] if item), '')
        if not wanted:
            found = store.list_backups(workbench.backup_dir)
            if not found:
                raise WorkbenchError(tr('Нет резервной копии для отката.',
                                        'no backup to roll back to.'), 'E_STATE_NOT_FOUND')
            wanted = found[0]
        elif not Path(wanted).exists():         # A name from `backup list`.
            wanted = workbench.backup_dir / wanted
            if not wanted.is_file():
                raise WorkbenchError(tr('Нет такой резервной копии. Имена показывает backup list.',
                                        'there is no such backup. backup list shows the names.'), 'E_STATE_NOT_FOUND')
        report = store.rollback(wanted, target, apply=bool(args.apply))
    elif action == 'restore':
        report = store.restore(workbench.data, target, apply=bool(args.apply),
                               reason='restore')
    else:
        preview = store.restore_preview(workbench.data, target, reason='restore')
        return emit(args, preview.to_dict(),
                    tr('Предпросмотр восстановления; добавьте --apply, чтобы выполнить.',
                       'restore preview; add --apply to run it.'))
    if not args.apply:
        return emit(args, report.preview.to_dict(),
                    tr('Предпросмотр отката; добавьте --apply, чтобы выполнить.',
                       'rollback preview; add --apply to run it.') if action == 'rollback' else
                    tr('Предпросмотр восстановления; добавьте --apply, чтобы выполнить.',
                       'restore preview; add --apply to run it.'))
    if report.preview.conflicts and not report.verified:
        raise WorkbenchError(
            tr('В папке назначения есть файлы с теми же именами: '
               + ', '.join(report.preview.conflicts),
               'the target folder already holds files with these names: '
               + ', '.join(report.preview.conflicts)), 'E_PATH_CONFLICT')
    return emit(args, report.to_dict(), tr(
        f'Копия восстановлена в {target}. Прежняя база не изменилась. Чтобы открыть восстановленную, добавьте --data с этой папкой.',
        f'The copy is restored in {target}. The earlier database has not changed. To open the restored one, add --data with this folder.'))


def _retention_policy(args):
    from proxy_workbench.base.storage import db as store
    from proxy_workbench.proxies.checks.engine import WorkbenchError, tr

    include = tuple(name.strip() for name in (getattr(args, 'target', '') or '').split(',')
                    if name.strip()) or ('observations', 'results')
    hours = getattr(args, 'retention_hours', 0) or 0
    protect = bool(getattr(args, 'protect_history', False))
    if protect:
        if (getattr(args, 'target', '') and include != ('observations',)) or getattr(args, 'include_fresh', False):
            raise WorkbenchError(tr('В этом режиме можно удалять только архивные измерения.',
                                    'Protected cleanup accepts only archived observations.'), 'E_VALIDATION_FIELD')
        include = ('observations',)
    return store.RetentionPolicy(
        protect_history=protect,
        max_age_seconds=(hours * 3600 if hours > 0 else None),
        expired_only=not bool(getattr(args, 'include_fresh', False)),
        include=include,
        keep_newest=int(getattr(args, 'keep_newest', 0) or 0))


def _cmd_backup_cleanup(workbench, args, action):
    from proxy_workbench.base.storage import db as store
    from proxy_workbench.proxies.checks.engine import _retention_policy, emit, tr

    if action == 'cleanup':
        if not args.apply:
            return emit(args, store.cleanup_preview(workbench.data).to_dict(),
                        tr('Предпросмотр очистки данных; добавьте --apply, чтобы удалить.',
                           'data cleanup preview; add --apply to delete.'))
        report = store.cleanup(workbench.data, apply=True,
                               keep_lock=bool(getattr(args, 'keep_lock', False)))
        return emit(args, report.to_dict(), tr('Очистка данных выполнена.', 'data cleanup applied.'))
    policy = _retention_policy(args)
    # The connection is the workbench's own: it closes it on exit, and closing it
    # here made `Workbench.close()` fail on an already closed handle.
    conn = workbench.conn
    if not args.apply:
        return emit(args, store.retention_preview(conn, policy).to_dict(),
                    tr('Предпросмотр retention; добавьте --apply, чтобы удалить.',
                       'retention preview; add --apply to delete.'))
    report = store.apply_retention(conn, policy, vacuum=bool(getattr(args, 'vacuum', False)))
    return emit(args, report.to_dict(), tr('Retention применена.', 'retention applied.'))


def _cmd_backup_rebind(workbench, args):
    """Re-point the vault after a restore into a new data path."""
    from proxy_workbench.base.storage import db as store
    from proxy_workbench.proxies.checks.engine import Path, WorkbenchError, emit, json, tr

    try:
        mapping = json.loads(Path(args.mapping).read_text(encoding='utf-8')) \
            if getattr(args, 'mapping', None) else {}
        if not isinstance(mapping, dict):
            raise ValueError
    except (OSError, ValueError, RecursionError):
        raise WorkbenchError(
            tr('Файл --mapping не прочитан. Нужен JSON вида {"старая ссылка": "новая ссылка"}.',
               'the --mapping file could not be read. It needs JSON like {"old reference": "new reference"}.'),
            'E_VALIDATION_FIELD') from None
    report = store.rebind_secrets(workbench.data, mapping, dry_run=not args.apply)
    body = report.to_dict() if hasattr(report, 'to_dict') else {'report': str(report)}
    if not args.apply:
        return emit(args, body, tr('Предпросмотр перепривязки секретов.',
                                   'secret rebind preview.'))
    return emit(args, body, tr('Секреты перепривязаны.', 'secrets rebound.'))


def _summary(item, pairs, counts=None):
    from pathlib import Path

    row = dict(name=Path(item.path).name) if counts is None else dict(counts=counts[item.sha256])
    row.update(created_at=item.created_at, bytes=item.bytes, schema_version=item.schema_version,
               sha256=item.sha256, pair_id=pairs[item.path])
    return row


def _count_line(row):
    from datetime import UTC, datetime
    from proxy_workbench.proxies.checks.engine import tr

    try:
        when = datetime.fromtimestamp(row['created_at'], UTC).isoformat().replace('+00:00', 'Z')
    except (ValueError, OSError, OverflowError):
        when = str(row['created_at'])
    counts = row['counts']
    labels = (('private_lists', tr('личных списков', 'private lists')),
              ('private_entries', tr('записей', 'entries')),
              ('profiles', tr('профилей', 'profiles')),
              ('schedules', tr('расписаний', 'schedules')))
    values = ', '.join(f"{label} {counts[key] if counts[key] is not None else '—'}" for key, label in labels)
    return f"{when}  {values}\n  SHA-256 {row['sha256']}"


def _skipped_lines(skipped):
    from proxy_workbench.proxies.checks.engine import tr

    reasons = {
        'at_or_after_cutoff': tr('создана в указанное время или позже', 'created at or after the cutoff'),
        'unsafe_name': tr('небезопасное имя', 'unsafe name'),
        'linked_file': tr('файл или манифест по ссылке', 'linked file or manifest'),
        'missing_file': tr('нет файла или манифеста', 'missing file or manifest'),
        'unreadable_file': tr('не удалось прочитать файл или манифест', 'unreadable file or manifest'),
        'pending_changes': tr('есть журнал SQLite', 'pending SQLite journal'),
        'invalid_manifest': tr('повреждён или недоступен манифест', 'invalid or unreadable manifest'),
        'size_mismatch': tr('не совпадает размер файла', 'file size mismatch'),
        'checksum_mismatch': tr('не совпадает SHA-256', 'SHA-256 mismatch'),
        'invalid_database': tr('ошибка проверки SQLite', 'SQLite verification failed'),
        'incompatible_database': tr('несовместимая база', 'incompatible database'),
        'credentials_detected': tr('открытые учётные данные', 'plaintext credentials'),
    }
    return [tr('Пропуск', 'Skipped') + (f" {row['name'] or '—'}" if 'name' in row else '')
            + f" — {reasons[row['reason']]}" for row in skipped]


def _verify_restore(workbench, args):
    from proxy_workbench.base.storage import backup_recovery as recovery
    from proxy_workbench.proxies.checks.engine import emit, tr

    report = recovery.verify_restore(workbench.data, args.to_data, args.backup_sha256, args.pair_id)
    messages = {
        'match': tr('Схема и данные совпадают. После пересборки хеши могут различаться.',
                    'Schema and data match. Rebuilding can change the file hash.'),
        'different': tr('Схема или данные различаются. Сохраните обе копии.',
                        'Schema or data differ. Keep both copies.'),
        'unconfirmed': tr('Сверка не завершена. Закройте базы, проверьте выбор копии, папку и оба манифеста.',
                          'Could not verify. Close both databases and check the selection, folder and manifests.'),
    }
    message = messages[report['status']]
    if 'reason' in report:
        message += f" ({report['reason']})"
    lines = [message, tr('Резервная копия', 'Backup') + ' SHA-256 ' + (report['backup_sha256'] or '—'),
             tr('Восстановленная база', 'Restored database') + ' SHA-256 ' + (report['restored_sha256'] or '—')]
    emit(args, report, '\n'.join(lines))
    return 0 if report['ok'] else 2


def _verify_all(workbench, args):
    from proxy_workbench.base.storage import backup_recovery as recovery, db
    from proxy_workbench.proxies.checks.engine import emit, tr

    pairs = {}
    counts = {} if args.backup_counts else None
    try:
        verified, skipped = recovery.inspect_pairs(workbench.data / db.BACKUP_DIRNAME, counts=counts,
                                                    pair_ids=pairs)
    except (OSError, ValueError, RuntimeError):
        emit(args, dict(ok=False, applied=False, selected=None, reason='unavailable_directory'),
             tr('Не удалось прочитать каталог копий. Проверьте путь, ссылки и права доступа.',
                'Cannot read the backup folder. Check the path, links and permissions.'))
        return 2

    if counts is not None:
        skipped = [dict(reason=row['reason']) for row in skipped]
    lines = _skipped_lines(skipped)
    copies, rows = {}, []
    for item in verified:
        row = _summary(item, pairs, counts)
        if counts is not None:
            line = _count_line(row)
            if item.sha256 in copies:
                row['duplicate'] = True
                line += tr(' — дубликат', ' — duplicate')
        else:
            line = tr('Проверена', 'Verified') + f" {row['name']} (SHA-256 {item.sha256})"
            if item.sha256 in copies:
                row['duplicate_of'] = copies[item.sha256]
                line += tr(' — копия файла ', ' — duplicate of ') + row['duplicate_of']
        copies.setdefault(item.sha256, row.get('name'))
        rows.append(row)
        lines.append(line + f"\n  --pair-id {row['pair_id']}")

    count = len(rows) + len(skipped)
    selected = rows[0] if rows else None
    body = dict(ok=bool(rows) and not skipped, checked=count, verified=rows,
                skipped=skipped, selected=selected, applied=False)
    lines.append(tr(f'Исправных копий {len(rows)} из {count}.',
                    f'Usable backups {len(rows)} of {count}.'))
    if selected:
        if counts is None:
            lines.append(tr('Последняя исправная копия', 'Newest usable backup') + ' — ' + selected['name'])
        else:
            lines.append(tr('Сначала новые копии. Прочерк означает отсутствие таблицы.',
                            'Newest first. A dash means the table is absent.'))
            lines.append('backup preview --backup-sha256 SHA256 --data ' + tr('ПАПКА --to-data НОВАЯ_ПАПКА',
                                                                            'FOLDER --to-data NEW_FOLDER'))
    else:
        body['reason'] = 'no_usable_backup' if count else 'no_backups'
        lines.append(tr('Нет исправной локальной копии.', 'No usable local backup.'))
    emit(args, body, '\n'.join(lines))
    return 0 if body['ok'] else 2


def _last_good(workbench, args, action):
    import errno
    import sqlite3
    from proxy_workbench.base.storage import backup_recovery as recovery, db
    from proxy_workbench.base.storage.backup_guard import path_contains_credential
    from proxy_workbench.proxies.checks.engine import Path, WorkbenchError, emit, tr

    confirm = args.confirm_restore
    sha256 = getattr(args, 'backup_sha256', None)
    selector = f'--backup-sha256 {sha256}' if sha256 else '--last-good'
    if (not args.last_good or action not in ('', 'list', 'verify', 'preview', 'restore')
            or len(args.items or []) > 1 or (args.apply and action != 'restore')
            or (confirm is not None) != args.apply):
        raise WorkbenchError(tr(
            f'Для восстановления укажите backup restore {selector} --apply --confirm-restore SHA256.',
            f'To apply use backup restore {selector} --apply --confirm-restore SHA256.'),
            'E_VALIDATION_FIELD')
    try:
        data = workbench.data.resolve()
        target = None
        if action in ('preview', 'restore'):
            requested = _backup_target(args, workbench)
            target = requested.resolve()
            parent = recovery.destination_parent(target)
            if (requested.is_symlink() or target.exists() or target.is_relative_to(data)
                    or data.exists() and any(path.samefile(data) for path in (parent, *parent.parents))
                    or not str(target).isprintable() or not str(data).isprintable()
                    or path_contains_credential(target) or path_contains_credential(data)):
                raise WorkbenchError(tr('Укажите новую папку вне рабочего каталога.',
                                        'Choose a new folder outside the working data directory.'),
                                     'E_PATH_CONFLICT')
        before = int(args.before.timestamp()) if args.before is not None else None
        counts = {} if sha256 else None
        directory = (workbench.data if sha256 else data) / db.BACKUP_DIRNAME
        pairs = {}
        selected, skipped = recovery.select(directory, before=before, sha256=sha256, counts=counts, pair_ids=pairs)
        if sha256:
            skipped = [dict(reason=row['reason']) for row in skipped]
        body = dict(ok=selected is not None, selected=None, skipped=skipped, applied=False)
        lines = _skipped_lines(skipped)
        before_option = ''
        if before is not None:
            stamp = args.before.isoformat().replace('+00:00', 'Z')
            body['before_utc'] = stamp
            before_option = f' --before {stamp}'
            lines.insert(0, tr('Строго до', 'Strictly before') + f' {stamp}')
        if selected is None:
            if sha256:
                body['reason'] = 'no_matching_backup'
                lines.append(tr('Нет исправной копии с этим SHA-256.', 'No usable backup with this SHA-256.'))
            else:
                lines.append(tr('Нет исправной локальной копии.', 'No usable local backup.'))
            emit(args, body, '\n'.join(lines))
            return 2
        body['selected'] = _summary(selected, pairs, counts)
        if sha256:
            lines.append(_count_line(body['selected']))
        else:
            name = Path(selected.path).name
            lines.append(tr('Проверена', 'Verified') + f' {name} (SHA-256 {selected.sha256})')
        lines.append(f'  --pair-id {pairs[selected.path]}')
        if target is not None:
            required, available = recovery.recovery_space(selected, parent)
            if not sha256:
                body['target_path'] = str(target)
                lines.append(tr('Новая папка', 'New folder') + f' {target}')
            body.update(required_bytes=required, available_bytes=available)
            lines.append(tr(f'Нужно {required} байт, доступно {available}.',
                            f'Required {required} bytes, available {available}.'))
            if available < required:
                body.update(ok=False, reason='insufficient_space')
                lines.append(tr('Недостаточно места. Освободите место или выберите другой диск.',
                                'Insufficient space. Free up space or choose another volume.'))
                emit(args, body, '\n'.join(lines))
                return 2
            digest = recovery.plan_digest(selected, target, parent, before=before, sha256=sha256)
            if not args.apply:
                body['restore_sha256'] = digest
                lines.append(f'backup restore {selector}{before_option} --apply --confirm-restore {digest} '
                             + tr('(с теми же --data и --to-data)', '(keep --data and --to-data unchanged)'))
            elif digest != confirm:
                body.update(ok=False, reason='plan_mismatch')
                lines.append(tr('План изменился. Повторите предпросмотр.',
                                'Restore plan mismatch. Preview again.'))
                emit(args, body, '\n'.join(lines))
                return 2
            else:
                result = recovery.restore(selected, target, digest, parent, before=before, sha256=sha256)
                body.update(applied=True, verified=True, restore_sha256=digest)
                body['restored_sha256'] = result.sha256
                if not sha256:
                    body['manifest'] = result.to_dict()
                lines.append(tr('Восстановленная база', 'Restored database') + f' SHA-256 {result.sha256}')
                lines.append(tr('Копия восстановлена и проверена.', 'Backup restored and verified.'))
        return emit(args, body, '\n'.join(lines))
    except WorkbenchError:
        raise
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RuntimeError, db.DbError, sqlite3.Error) as exc:
        cause = exc.__cause__ or exc
        if (getattr(cause, 'errno', None) == errno.ENOSPC
                or getattr(cause, 'sqlite_errorcode', None) == sqlite3.SQLITE_FULL
                or isinstance(exc, db.DbError) and exc.message.startswith('not enough disk space')):
            emit(args, dict(ok=False, applied=False, reason='insufficient_space'),
                 tr('Недостаточно места. Освободите место и повторите предпросмотр.',
                    'Insufficient space. Free up space and preview again.'))
            return 2
        raise WorkbenchError(tr('Проверьте каталог копий и папку назначения. Повторите предпросмотр.',
                                'Check the backup and destination folders. Preview again.'),
                             db.E_BACKUP_FAILED) from exc
