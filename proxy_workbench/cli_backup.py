"""Backup, restore and maintenance commands.

Resolve helpers through proxytool at call time to preserve existing overrides.
"""
from __future__ import annotations


def _cmd_backup(workbench, args, action):
    """``backup create|list|verify|preview|restore|rollback|retention|cleanup|rebind``.

    Only `create` and `list` existed, so the rest of F24 -- the restore preview
    into a new data path, retention/cleanup with a preview, the rollback of a
    migration and the secret rebind after a restore -- was a library nothing
    could reach: `grep` over the product found no caller of `db.restore`,
    `db.retention_preview`, `db.apply_retention`, `db.cleanup`, `db.rollback` or
    `db.rebind_secrets`.  A `backup create` nobody could use is not a backup.
    Every destructive step is a two-call contract: the first prints what *would*
    happen, the second applies it only with ``--apply``.
    """
    from . import db as store
    from .proxytool import (
        WorkbenchError, _cmd_backup_cleanup, _cmd_backup_rebind, _cmd_backup_restore, emit, tr,
    )

    if getattr(args, 'protect_history', False) and action != 'retention':
        raise WorkbenchError(tr('Для --protect-history выберите backup retention.',
                                'Use --protect-history with backup retention.'), 'E_VALIDATION_FIELD')
    backup_dir = workbench.backup_dir
    if action in ('create', 'now'):
        manifest = workbench.backup_create(reason='manual')
        return emit(args, manifest.to_dict() if hasattr(manifest, 'to_dict') else str(manifest),
                    tr(f'Резервная копия: {manifest.path} (sha256 {manifest.sha256[:16]}…)',
                       f'backup: {manifest.path} (sha256 {manifest.sha256[:16]}…)'))
    if action in ('list', ''):
        rows = workbench.backup_list()
        return emit(args, rows, '\n'.join(f"{row['name']} {row['size']} байт" for row in rows)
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
        return _cmd_backup_restore(workbench, args, action)
    if action in ('retention', 'cleanup'):
        return _cmd_backup_cleanup(workbench, args, action)
    if action == 'rebind':
        return _cmd_backup_rebind(workbench, args)
    raise WorkbenchError(tr(f'Неизвестное действие backup: {action}', f'unknown backup action: {action}'),
                         'E_VALIDATION_FIELD')


def _backup_target(args, workbench):
    """Where a restore would put its files.  Always explicit: a restore never
    guesses the folder it overwrites."""
    from .proxytool import Path, WorkbenchError, tr

    target = getattr(args, 'to_data', None)
    if not target:
        raise WorkbenchError(tr('Укажите папку назначения: --to-data ПАПКА',
                                'name the target folder: --to-data PATH'), 'E_VALIDATION_FIELD')
    return Path(target)


def _cmd_backup_restore(workbench, args, action):
    from . import db as store
    from .proxytool import WorkbenchError, _backup_target, emit, tr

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
                       'rollback preview; add --apply to run it.'))
    if report.preview.conflicts and not report.verified:
        raise WorkbenchError(
            tr('В папке назначения есть файлы с теми же именами: '
               + ', '.join(report.preview.conflicts),
               'the target folder already holds files with these names: '
               + ', '.join(report.preview.conflicts)), 'E_PATH_CONFLICT')
    return emit(args, report.to_dict(), report.note or tr('Восстановлено.', 'restored.'))


def _retention_policy(args):
    from . import db as store
    from .proxytool import WorkbenchError, tr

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
    from . import db as store
    from .proxytool import _retention_policy, emit, tr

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
    from . import db as store
    from .proxytool import Path, emit, json, tr

    mapping = json.loads(Path(args.mapping).read_text(encoding='utf-8')) \
        if getattr(args, 'mapping', None) else {}
    report = store.rebind_secrets(workbench.data, mapping, dry_run=not args.apply)
    body = report.to_dict() if hasattr(report, 'to_dict') else {'report': str(report)}
    if not args.apply:
        return emit(args, body, tr('Предпросмотр перепривязки секретов.',
                                   'secret rebind preview.'))
    return emit(args, body, tr('Секреты перепривязаны.', 'secrets rebound.'))
