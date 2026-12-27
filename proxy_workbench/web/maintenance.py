"""Desktop storage cleanup, retention, backup, restore and data folder migration.

App provides the data folder, connections, locks and pending import previews.
"""
from __future__ import annotations

import math
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path


class MaintenanceMixin:
    def cleanup_preview_view(self):
        """What a data-folder cleanup removes, what it keeps and how big it is."""
        from proxy_workbench.base.storage import db as schema
        try:
            preview = schema.cleanup_preview(self.data)
        except (schema.DbError, OSError) as exc:
            raise ValueError('Не удалось прочитать папку data: %s' % exc) from None
        return preview.to_dict()

    def cleanup_apply(self, payload):
        """Remove the runtime artifacts the preview named, and report the result."""
        from proxy_workbench.base.storage import db as schema
        payload = payload or {}
        # Windows does not delete a file that is still open. Before the mutex: a page being read may need it.
        for reader in (self._country_pages, self._stability_pages, self._failure_pages):
            reader.forget()
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                with self.data_lock():
                    report = schema.cleanup(self.data, apply=True, keep_lock=True)
            except RuntimeError as exc:
                raise ValueError(str(exc)) from None
            except (schema.DbError, OSError) as exc:
                raise ValueError('Не удалось удалить данные: %s' % exc) from None
        self.events_path.unlink(missing_ok=True)
        self.event_seq, self.event_seen, self.events_loaded = {}, set(), False
        self._import_plans = []
        body = report.preview.to_dict()
        body.update(applied=True, removed=list(report.removed),
                    failed=[{'name': name, 'error': error} for name, error in report.failed])
        return body

    def retention_policy_of(self, payload):
        from proxy_workbench.base.storage import db as schema
        payload = payload or {}
        include = payload.get('include')
        protect = payload.get('protect_history', False)
        if type(protect) is not bool:
            raise ValueError('Проверьте режим сохранения истории.')
        if include is None:
            include = ('observations',) if protect else ('observations', 'results')
        if isinstance(include, str):
            include = [item.strip() for item in include.split(',') if item.strip()]
        if not isinstance(include, (list, tuple)) or not include:
            raise ValueError('Выберите, что чистить: измерения, результаты или оба.')
        age = payload.get('max_age_seconds')
        if age in (None, ''):
            age = None
        else:
            try:
                age = float(age)
            except (TypeError, ValueError):
                raise ValueError('Срок хранения должен быть числом секунд.') from None
            if not math.isfinite(age) or age < 0:
                raise ValueError('Срок хранения должен быть конечным неотрицательным числом.')
        keep = payload.get('keep_newest', 0)
        if keep is None:
            keep = 0
        if isinstance(keep, float) and not keep.is_integer():
            raise ValueError('keep_newest должен быть целым числом.')
        keep = int(keep)
        if not 0 <= keep <= 2**63 - 1:
            raise ValueError('keep_newest вне допустимого диапазона.')
        for option in ('expired_only', 'vacuum'):
            if option in payload and payload[option] not in (True, False):
                raise ValueError('%s должен быть логическим значением.' % option)
        if protect and (tuple(include) != ('observations',) or not payload.get('expired_only', True)):
            raise ValueError('В этом режиме можно удалять только архивные измерения.')
        return schema.RetentionPolicy(max_age_seconds=age, protect_history=protect,
                                      expired_only=bool(payload.get('expired_only', True)),
                                      include=tuple(include), keep_newest=keep)

    def retention_preview_view(self, payload=None):
        from proxy_workbench.base.storage import db as schema
        policy = self.retention_policy_of(payload or {})
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана.')
        try:
            preview = schema.retention_preview(conn, policy)
        except (schema.DbError, sqlite3.Error) as exc:
            raise ValueError('Не удалось посчитать объём очистки: %s' % exc) from None
        finally:
            conn.close()
        return preview.to_dict()

    def retention_apply(self, payload):
        from proxy_workbench.base.storage import db as schema
        payload = payload or {}
        policy = self.retention_policy_of(payload)
        counts = payload.get('preview_counts')
        if policy.protect_history and (not counts or 'preview_now' not in payload):
            raise ValueError('Сначала проверьте список архивных измерений.')
        if 'preview_counts' in payload and (not isinstance(counts, dict) or any(
                type(value) is not int or value <= 0 for value in counts.values())):
            raise ValueError('Проверьте параметры очистки ещё раз.')
        now = payload.get('preview_now')
        if 'preview_now' in payload and (type(now) not in (int, float) or not 0 < now <= time.time()):
            raise ValueError('Проверьте параметры очистки ещё раз.')
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            with self.writable_connection() as conn:
                try:
                    report = schema.apply_retention(conn, policy, now=now, expected_counts=counts,
                                                    vacuum=bool(payload.get('vacuum')))
                except (schema.DbError, sqlite3.Error) as exc:
                    if getattr(exc, 'code', None) == 'E_RETENTION_CHANGED':
                        raise ValueError('Количество строк для удаления изменилось. Повторите предпросмотр.') from None
                    raise ValueError(str(exc)) from None
        return report.to_dict()

    def backup_directory(self):
        from proxy_workbench.base.storage import db as schema
        directory = self.data / schema.BACKUP_DIRNAME
        if directory.resolve() != directory or (directory.exists() and not directory.is_dir()):
            raise ValueError('Недоступна локальная папка резервных копий.')
        return directory

    @staticmethod
    def backup_summary(manifest):
        return dict(path=manifest.path, created_at=manifest.created_at, bytes=manifest.bytes,
                    schema_version=manifest.schema_version, sha256=manifest.sha256, reason=manifest.reason)

    def backups_view(self, payload=None):
        from proxy_workbench.base.storage import db as schema
        if payload and 'compare' in payload:
            from proxy_workbench.base.storage import backup_recovery as recovery

            if isinstance(payload, dict) and payload['compare'] == 'restore':
                fields = {'source', 'target', 'backup_sha256', 'pair_id'}
                if (set(payload) != fields | {'compare'}
                        or not all(isinstance(payload[key], str) and payload[key].strip() for key in fields)
                        or any(len(payload[key]) != 64 or set(payload[key]) - set('0123456789abcdef')
                               for key in ('backup_sha256', 'pair_id'))):
                    raise ValueError('Проверьте параметры сравнения.')
                return recovery.verify_restore(self.data, payload['target'], payload['backup_sha256'],
                                               payload['pair_id'], source=payload['source'])
            if not isinstance(payload, dict) or len(payload) != 1 or payload['compare'] is not True:
                raise ValueError('Проверьте параметры сравнения.')
            counts, pairs = {}, {}
            try:
                verified, skipped = recovery.inspect_pairs(self.backup_directory(), counts=counts, pair_ids=pairs)
            except (OSError, ValueError, RuntimeError):
                raise ValueError('Недоступна локальная папка резервных копий.') from None
            # Only local paths, never metadata strings supplied by a manifest.
            return dict(backups=[dict(path=m.path, created_at=m.created_at, bytes=m.bytes,
                                      schema_version=m.schema_version, sha256=m.sha256,
                                      counts=counts[m.sha256], pair_id=pairs[m.path])
                                 for m in verified], skipped=skipped)

        manifests = schema.list_backups(self.backup_directory(), local_only=True)
        return dict(backups=[self.backup_summary(item) for item in manifests])

    def backup_create(self):
        from proxy_workbench.base.storage import db as schema
        source = self.data / schema.DB_FILENAME
        stamp = time.strftime('%Y%m%dT%H%M%S', time.gmtime())
        name = f'{source.name}.manual.{stamp}.{secrets.token_hex(8)}.bak'
        with self.mutex:
            if source.is_symlink() or not source.is_file():
                raise ValueError('Локальная база ещё не создана.')
            try:
                with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as conn:
                    manifest = schema.create_backup(conn, self.backup_directory(), name=name,
                                                    reason='manual', verify=True)
            except (schema.DbError, OSError, sqlite3.Error) as exc:
                raise ValueError('Не удалось создать резервную копию: %s' % exc) from None
        return dict(self.backup_summary(manifest), verified=True)

    def verify_selected_backup(self, source, payload):
        from proxy_workbench.base.storage import db as schema
        if 'backup_sha256' not in payload:
            return
        artifact = Path(source)
        try:
            if artifact.parent == self.backup_directory():
                manifest = schema.local_backup_manifest(artifact)
                if manifest.sha256 == payload['backup_sha256'] and schema.verify_backup(manifest):
                    return
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            pass
        raise ValueError('Выбранная резервная копия не прошла проверку.')

    def restore_compared_backup(self, payload, *, apply):
        from proxy_workbench.base.storage import db as schema
        """Preview and publish a reviewed, checksum-pinned database in a new folder."""
        from proxy_workbench.base.storage import backup_recovery as recovery

        try:
            source = Path(payload['source'])
            if source.parent != self.backup_directory() or source.name in ('.', '..'):
                raise ValueError
            digest, selection = payload['backup_sha256'], payload['pair_id']
            manifest = recovery.checked_pair(source, digest, selection)
        except (OSError, RuntimeError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
            raise ValueError('Выбранная копия изменилась или недоступна. Выберите резервную копию заново.') from None
        try:
            raw_target = payload['target'].strip()
            if raw_target.startswith(('//', '\\\\')) or '://' in raw_target:
                raise ValueError
            requested = Path(raw_target)
            target = requested.resolve()
            parent = recovery.destination_parent(target)
            if (requested.is_symlink() or target.exists() or target.is_relative_to(self.data)
                    or any(path.samefile(self.data) for path in (parent, *parent.parents))
                    or not str(target).isprintable() or schema.contains_credential(str(target))):
                raise ValueError
        except (OSError, RuntimeError, ValueError, TypeError):
            raise ValueError('Укажите новую папку вне рабочего каталога.') from None
        try:
            required, free = recovery.recovery_space(manifest, parent)
            if free < required:
                raise ValueError
            if not apply:
                preview = schema.RestorePreview(str(source), str(target),
                                                ((schema.DB_FILENAME, manifest.bytes, digest),),
                                                total_bytes=manifest.bytes)
                return dict(preview.to_dict(), restore_sha256=recovery.plan_digest(
                    manifest, target, parent, sha256=digest))
            result = recovery.restore(manifest, target, payload['restore_sha256'], parent,
                                      sha256=digest, selection=selection)
            return dict(verified=True, preview=dict(target_path=str(target), applied=True),
                        restored_sha256=result.sha256)
        except (OSError, RuntimeError, sqlite3.Error, schema.DbError, ValueError, TypeError, KeyError, OverflowError):
            raise ValueError('Не удалось восстановить копию. Проверьте свободное место и повторите предпросмотр.') from None

    def restore_preview_view(self, payload):
        from proxy_workbench.base.storage import db as schema
        payload = payload or {}
        source = str(payload.get('source') or '').strip()
        target = str(payload.get('target') or '').strip()
        if not source or not target:
            raise ValueError('Укажите, откуда восстанавливать и в какую папку.')
        if 'pair_id' in payload or 'restore_sha256' in payload:
            return self.restore_compared_backup(payload, apply=False)
        try:
            self.verify_selected_backup(source, payload)
            return schema.restore_preview(source, target, reason='restore').to_dict()
        except schema.BackupError as exc:
            raise ValueError(str(exc)) from None
        except (OSError, schema.DbError) as exc:
            raise ValueError('Не удалось прочитать источник: %s' % exc) from None

    def restore_apply(self, payload):
        from proxy_workbench.base.storage import db as schema
        payload = payload or {}
        source = str(payload.get('source') or '').strip()
        target = str(payload.get('target') or '').strip()
        if not source or not target:
            raise ValueError('Укажите, откуда восстанавливать и в какую папку.')
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            if 'pair_id' in payload or 'restore_sha256' in payload:
                return self.restore_compared_backup(payload, apply=True)
            try:
                self.verify_selected_backup(source, payload)
                report = schema.restore(source, target, apply=True, reason='restore')
            except schema.BackupError as exc:
                raise ValueError(str(exc)) from None
            except (OSError, schema.DbError) as exc:
                raise ValueError('Не удалось восстановить: %s' % exc) from None
        return report.to_dict()

    def data_path_migrate(self, payload):
        from proxy_workbench.base.storage import db as schema
        """Move the data folder to a new place, with a backup of the old one."""
        from proxy_workbench.workspace import move as workspace_move

        payload = payload or {}
        if (not isinstance(payload, dict) or type(payload.get('target')) is not str
                or type(payload.get('apply', False)) is not bool):
            raise ValueError('Проверьте параметры переноса.')
        new_path = payload['target'].strip()
        if not new_path:
            raise ValueError('Укажите новую папку данных.')
        apply = payload.get('apply', False)
        if 'review_sha256' in payload and (not apply or type(payload['review_sha256']) is not str):
            raise ValueError('Повторите предпросмотр.')
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                report = schema.migrate_data_path(self.data, new_path, apply=apply, expected=payload.get('review_sha256'))
                review = workspace_move.approval(report.preview) if not apply and report.preview.ok else None
            except schema.BackupError as exc:
                raise ValueError(str(exc)) from None
            except (OSError, schema.DbError) as exc:
                raise ValueError('Не удалось перенести папку данных: %s' % exc) from None
        body = report.preview.to_dict()
        body['verified'] = report.verified
        body['staged_inputs'] = sum(name.startswith('run-inputs/') for name, *_ in report.preview.files)
        if review:
            body['review_sha256'] = review
        if apply:
            if not report.verified or report.manifest is None:
                raise ValueError('Не удалось проверить резервную копию.')
            body['note'] = report.note
            body['backup_path'] = report.manifest.path
            body['backup_sha256'] = report.manifest.sha256
        return body
