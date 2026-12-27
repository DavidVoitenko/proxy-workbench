"""Annotations, denylist changes and undo history."""
from __future__ import annotations

import copy
import hmac
import json
import re
import secrets
import time
from contextlib import closing

from .actions import BULK_SCOPES
from .documents import digest_of
from .http import MAX_BODY
from .result_pages import in_results
from .settings import _settings_lock, _write_imported_settings


HISTORY_FILE = 'gui-history.json'
HISTORY_LIMIT = 50


_INVALID_MARKS = 'Проверьте выборку и параметры пометок.'
_MARKS_CHANGED = 'Пометки или выборка изменились. Повторите предпросмотр.'


class AnnotationChanged(ValueError):
    """The result or an edited field changed since the details were opened."""


class UndoBlocked(ValueError):
    """Only the fixed reason code is public during an undo preview."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


class AnnotationsMixin:
    def add_denylist(self, payload):
        from proxy_workbench.proxies.checks import engine as core
        from .app import MAX_SELECTION
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        proxies = payload.get('proxies')
        if not isinstance(proxies, list) or not 1 <= len(proxies) <= MAX_SELECTION:
            raise ValueError('Выберите от 1 до 1000 прокси для локального denylist.')
        normalized = []
        seen = set()
        for value in proxies:
            if not isinstance(value, str):
                raise ValueError('Выбран список содержит некорректный адрес прокси.')
            proxy = core.normalize(value)
            if proxy is None:
                raise ValueError('Нужен публичный IP-адрес, порт и протокол без логина или пароля.')
            if proxy not in seen:
                seen.add(proxy)
                normalized.append(proxy)

        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            settings = self.settings()
            existing = set(line.strip() for line in settings.get('denylist', '').splitlines() if line.strip())
            existing_proxies = {core.normalize(line) for line in existing}
            existing_proxies.discard(None)
            added = [proxy for proxy in normalized if proxy not in existing_proxies]
            if added:
                settings['denylist'] = '\n'.join(sorted(existing | set(added)))
                self.save(settings)
            return dict(added=added, count=len(added))

    # -- tags, favourites, notes, saved views, history ------------------

    def _annotations_document(self):
        """A missing file is empty. A broken one must never be overwritten."""
        try:
            data = json.loads(self.annotations.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict) or not isinstance(data.get('entries'), dict):
                raise ValueError
            for entry in data['entries'].values():
                if (not isinstance(entry, dict) or not isinstance(entry.get('tags', []), list)
                        or not all(isinstance(item, str) for item in entry.get('tags', []))
                        or not isinstance(entry.get('note', ''), str)
                        or not isinstance(entry.get('favorite', False), bool)):
                    raise ValueError
            return data
        except FileNotFoundError:
            return {'entries': {}}
        except (ValueError, RecursionError, OSError):
            raise ValueError('Не удалось прочитать файл пометок. Проверьте gui-annotations.json.') from None

    def _annotation_snapshot(self, *, strict=True):
        """One read-only revision shared by filters, row labels and tag suggestions."""
        with self.annotations.lock:
            try:
                info = self.annotations.path.stat()
                stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if self._annotation_cache and self._annotation_cache[0] == stamp:
                    return self._annotation_cache[1]
                entries = self._annotations_document()['entries']
                tags = sorted({tag for entry in entries.values() for tag in entry.get('tags', [])})
                snapshot = (entries, tuple(tags), digest_of(entries))
                self._annotation_cache = (stamp, snapshot) if info.st_size <= 8 * 1024 * 1024 else None
                return snapshot
            except FileNotFoundError:
                self._annotation_cache = None
            except (ValueError, OSError):
                self._annotation_cache = None
                if strict:
                    raise ValueError('Не удалось прочитать файл пометок. Проверьте gui-annotations.json.') from None
            return {}, (), digest_of({})

    def annotation_state(self):
        return copy.deepcopy(self._annotation_snapshot()[0])

    def tags_in_use(self):
        return list(self._annotation_snapshot(strict=False)[1])

    @staticmethod
    def _annotation_visible(conn, plan, proxy):
        from proxy_workbench.base.storage import db as schema
        from proxy_workbench.proxies.checks import engine as core
        """A visible published result may be annotated even after its TTL."""
        if (not plan['published'] or not plan['profile'] or not in_results(conn, plan, [proxy])
                or core.normalize_custom(proxy) != proxy):
            return False
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                            "AND name='candidate_scope_exclusion'").fetchone():
            return True
        return not conn.execute(
            'SELECT 1 FROM candidate_scope_exclusion WHERE proxy=? AND scope_digest=?',
            (proxy, schema.DEFAULT_SCOPE)).fetchone()

    @staticmethod
    def _annotation_fields(entry):
        return dict(favorite=bool(entry.get('favorite')), tags=sorted(set(entry.get('tags', []))),
                    note=entry.get('note', ''))

    def _annotation_versions(self, plan, proxy, fields):
        versions = {}
        for field, value in fields.items():
            state = json.dumps([proxy, plan['profile'], plan['generation'], field, value],
                               separators=(',', ':')).encode()
            versions[field] = hmac.digest(self._annotation_key, state, 'sha256').hex()
        return versions

    @staticmethod
    def _annotation_request(payload):
        from proxy_workbench.proxies.checks import engine as core
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        proxy = payload.get('proxy')
        if (not isinstance(proxy, str) or not proxy or len(proxy) > 512
                or core.normalize_custom(proxy) != proxy):
            raise ValueError('Некорректный адрес прокси.')
        changes = payload.get('changes')
        if not isinstance(changes, dict) or not changes or changes.keys() - {'favorite', 'tags', 'note'}:
            raise ValueError('Укажите изменения избранного, тегов или заметки.')
        versions = payload.get('annotation_versions')
        if not isinstance(versions, dict) or any(
                not isinstance(versions.get(key), str) or not versions[key].strip() for key in changes):
            raise ValueError('Для каждого изменённого поля нужна версия из карточки результата.')
        changes = dict(changes)
        if 'favorite' in changes and not isinstance(changes['favorite'], bool):
            raise ValueError('Для избранного укажите true или false.')
        if 'note' in changes:
            note = changes['note']
            if not isinstance(note, str) or len(note) > 2000 or re.search(r'[\ud800-\udfff]', note):
                raise ValueError('Заметка должна быть строкой длиной до 2000 символов.')
        if 'tags' in changes:
            tags = changes['tags']
            if not isinstance(tags, list) or any(
                    not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 40
                    or tag.splitlines() != [tag] or re.search(r'[\ud800-\udfff]', tag)
                    for tag in tags):
                raise ValueError('Теги должны быть непустыми строками до 40 символов без переносов.')
            changes['tags'] = sorted({tag.strip() for tag in tags})
        return proxy, changes, versions

    def export_annotations(self, payload):
        from proxy_workbench.proxies.results import annotation_transfer
        if not isinstance(payload, dict) or set(payload) - {'include_notes'}:
            raise ValueError('Некорректные параметры копии пометок.')
        include = payload.get('include_notes', False)
        if not isinstance(include, bool):
            raise ValueError('Укажите, нужны ли заметки в файле.')
        entries = self._annotation_snapshot()[0]
        result = annotation_transfer.export_document(entries, include_notes=include)
        # Leave room for preview options and the confirmation token on reimport.
        if len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_BODY - 1024:
            raise ValueError('Файл пометок слишком велик для переноса.')
        return result

    def import_annotations(self, payload, *, apply=False):
        from proxy_workbench.proxies.results import annotation_transfer
        if not isinstance(payload, dict) or set(payload) - {'document', 'fields', 'note_mode', 'preview_token'}:
            raise ValueError('Некорректные параметры переноса пометок.')
        incoming = payload.get('document')
        fields = payload.get('fields', ['favorite', 'tags'])
        mode = payload.get('note_mode', 'keep')
        with self.history.lock, self.annotations.lock:
            original = self._annotations_document()
            updated, counts, edits = annotation_transfer.plan_import(
                original['entries'], incoming, fields=fields, note_mode=mode)
            # Bind every field in both documents, including skipped records.
            plan = json.dumps(['import-marks-v1', original, incoming, fields, mode],
                              ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
            token = hmac.digest(self._annotation_key, plan, 'sha256').hex()
            if not apply:
                return dict(counts=counts, preview_token=token)
            supplied = payload.get('preview_token')
            if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(token, supplied):
                raise AnnotationChanged('Пометки или параметры изменились. Повторите предпросмотр.')
            if not edits:
                return dict(counts=counts, history=None)
            log = self._history_document()
            undo = dict(kind='annotations', op='import', edits=edits)
            history = self._write_annotation_edit(original, updated, log, undo, len(edits))
            return dict(counts=counts, history=history)

    def results_marks(self, payload, *, apply=False):
        from proxy_workbench.proxies.results import bulk_marks, mark_scope
        """Preview or confirm one field edit against the current Results selection."""
        if not isinstance(payload, dict):
            raise ValueError(_INVALID_MARKS)
        op, scope = payload.get('op'), payload.get('scope')
        keys = {'op', 'scope', 'scope_digest', 'query'}
        if scope == 'selected':
            keys.add('proxies')
        if op in ('tag', 'untag'):
            keys.add('tag')
        elif op == 'note':
            keys.update(('note', 'note_mode'))
        elif op not in ('favorite', 'unfavorite'):
            raise ValueError(_INVALID_MARKS)
        if apply:
            keys.add('preview_token')
        if (payload.keys() != keys or not isinstance(scope, str) or scope not in BULK_SCOPES
                or not isinstance(payload['query'], dict)
                or not isinstance(payload['scope_digest'], str) or not payload['scope_digest'].strip()
                or (scope == 'selected' and not isinstance(payload['proxies'], list))
                or (apply and not isinstance(payload['preview_token'], str))):
            raise ValueError(_INVALID_MARKS)

        # Same order as a single-row edit. Resolve the selection again on
        # apply, including annotation filters, before signing its current values.
        with self.history.lock, self.annotations.lock:
            proxies = mark_scope.resolve(self, payload)
            if payload['query'].get('network_type'):
                plan = self.result_plan(self.query_of(payload['query']))
                if (plan['digest'] != payload['scope_digest']
                        or (scope == 'selected' and any(plan['network_lookup'](p) != plan['network_type']
                                                        for p in proxies))):
                    raise mark_scope.ScopeChanged()
            original = self._annotations_document()
            counts, token, updated, undo = bulk_marks.plan(self, payload, proxies, original['entries'], apply=apply)
            if not apply:
                return dict(counts=counts, preview_token=token)
            supplied = payload['preview_token']
            if not supplied.isascii() or not hmac.compare_digest(token, supplied):
                raise AnnotationChanged(_MARKS_CHANGED)
            history = None
            if counts['changed']:
                history = self._write_annotation_edit(original, updated, self._history_document(),
                                                      undo, counts['changed'])
            return dict(counts=counts, history=history)

    def _history_document(self):
        """A missing file is empty. Never replace a history that failed to load."""
        try:
            log = json.loads(self.history.path.read_text(encoding='utf-8'))
            if (not isinstance(log, dict) or not isinstance(log.get('entries'), list)
                    or not all(isinstance(item, dict) for item in log['entries'])):
                raise ValueError
            return log
        except FileNotFoundError:
            return {'entries': []}
        except (ValueError, RecursionError, OSError):
            raise ValueError('Не удалось прочитать историю. Проверьте gui-history.json.') from None

    def public_history(self, limit):
        """Keep private undo payloads, especially large imports, out of idle polls."""
        with self.history.lock:
            try:
                info = self.history.path.stat()
                stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if self._history_cache is None or self._history_cache[0] != stamp:
                    entries = self._history_document()['entries']
                    public = [{k: v for k, v in entry.items() if k != 'undo'}
                              for entry in reversed(entries[-HISTORY_LIMIT:])]
                    self._history_cache = stamp, public
                return copy.deepcopy(self._history_cache[1][:limit])
            except (OSError, ValueError):
                self._history_cache = None
                return []

    def _write_annotation_edit(self, original, entries, log, undo, count):
        """Both locks are held. Roll back the marks if saving the history fails."""
        self.annotations.write(dict(original, entries=entries))
        try:
            if undo is None:
                self.history.write(log)
                return None
            return self.record_history('annotations', f"{undo['op']}: {count}", undo,
                                       count=count, document=log)
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            self.annotations.write(original)
            raise

    def edit_annotation(self, payload):
        """Merge only the submitted fields against the latest on-disk entry."""
        proxy, changes, supplied = self._annotation_request(payload)
        unavailable = 'Адрес больше недоступен. Обновите таблицу результатов.'
        with self.history.lock, self.annotations.lock:
            plan = self.result_plan({})
            conn = self.read_connection()
            if conn is None:
                raise AnnotationChanged(unavailable)
            with closing(conn):
                if not self._annotation_visible(conn, plan, proxy):
                    raise AnnotationChanged(unavailable)
                try:
                    row = self._detail_record(conn, plan['profile'], proxy)
                except (TypeError, ValueError):
                    raise AnnotationChanged(unavailable) from None
                if row is None:
                    raise AnnotationChanged(unavailable)
            document = self._annotations_document()
            entries = dict(document['entries'])
            entry = dict(entries.get(proxy) or {})
            current = self._annotation_fields(entry)
            versions = self._annotation_versions(plan, proxy, current)
            if any(not supplied[k].isascii() or not hmac.compare_digest(supplied[k], versions[k])
                   for k in changes):
                raise AnnotationChanged('Пометки или публикация изменились. Откройте карточку заново.')
            changed = {k: v for k, v in changes.items() if current[k] != v}
            history = None
            if changed:
                log = self._history_document()
                before = {k: entry.get(k) for k in changed}
                for key, value in changed.items():
                    if key in ('note', 'tags') and not value:
                        entry.pop(key, None)
                    else:
                        entry[key] = value
                if entry:
                    entries[proxy] = entry
                else:
                    entries.pop(proxy, None)
                undo = dict(kind='annotations', op='edit', proxy=proxy, before=before, after=changed)
                history = self._write_annotation_edit(document, entries, log, undo, 1)
                current.update(changed)
                versions = self._annotation_versions(plan, proxy, current)
            return dict(proxy=proxy, **current, annotation_versions=versions,
                        changed=bool(changed), history=history)

    def _restore_mark_fields(self, state, descriptor):
        """Only tags added or removed by this save participate in its undo."""
        proxy = descriptor.get('proxy')
        before, after = descriptor.get('before'), descriptor.get('after')
        damaged = 'Запись об отмене пометок повреждена.'
        if (not isinstance(proxy, str) or not isinstance(before, dict) or not isinstance(after, dict)
                or before.keys() != after.keys() or not after or after.keys() - {'favorite', 'note', 'tags'}):
            raise ValueError(damaged)
        entry = state.get(proxy, {})
        current = self._annotation_fields(entry)
        restored = dict(entry)
        for key, target in after.items():
            previous = before[key]
            if key == 'tags':
                if (not isinstance(target, list) or (previous is not None and not isinstance(previous, list))
                        or not all(isinstance(t, str) for t in target)
                        or not all(isinstance(t, str) for t in previous or [])):
                    raise ValueError(damaged)
                old, new, tags = set(previous or []), set(target), set(current[key])
                added, removed = new - old, old - new
                conflict = not added <= tags or bool(removed & tags)
                previous = sorted((tags - added) | removed) or None
            else:
                expected = bool if key == 'favorite' else str
                if not isinstance(target, expected) or (previous is not None and not isinstance(previous, expected)):
                    raise ValueError(damaged)
                conflict = current[key] != target
            if conflict:
                raise UndoBlocked('conflict', 'Пометка уже изменилась. Отмените более позднее изменение. '
                                              'Ничего не изменено.')
            if previous is None:
                restored.pop(key, None)
            else:
                restored[key] = previous
        if restored:
            state[proxy] = restored
        else:
            state.pop(proxy, None)

    def set_annotation(self, proxies, op, value=None):
        """Record just the changed field, or membership of one individual tag."""
        field, target = self._annotation_target(op, value)
        tag = str(value) if field == 'tags' else None
        before = {}
        with self.annotations.lock:
            document = self._annotations_document()
            state = document['entries']
            for proxy in proxies:
                entry = state.get(proxy, {})
                previous = self._annotation_value(entry, field, tag)
                # Missing favorite/note fields already mean false/empty.
                if previous == target or (not previous and not target):
                    continue
                before[proxy] = previous
                self._put_annotation(entry, field, tag, target)
                state[proxy] = entry
            if not before:
                return 0, None
            self.annotations.write(document)
        return len(before), dict(kind='annotations', op=op, value=tag if tag is not None else target, before=before)

    @staticmethod
    def _annotation_target(op, value):
        if op in ('tag', 'untag'):
            return 'tags', op == 'tag'
        if op == 'note':
            return 'note', str(value or '')[:2000]
        if op in ('favorite', 'unfavorite'):
            return 'favorite', op == 'favorite'
        if op in ('exclude', 'include'):
            return 'excluded', True if op == 'exclude' else None
        raise ValueError('Неизвестная операция с метками.')

    @staticmethod
    def _annotation_value(entry, field, tag):
        return tag in entry.get('tags', []) if field == 'tags' else entry.get(field)

    @staticmethod
    def _put_annotation(entry, field, tag, value):
        if field == 'tags':
            tags = set(entry.get('tags', []))
            if value:
                tags.add(tag)
            else:
                tags.discard(tag)
            value = sorted(tags) or None
        if value is None:
            entry.pop(field, None)
        else:
            entry[field] = value

    def _restored_annotations(self, original, descriptor, summary):
        """Return a write candidate and affected addresses, never mutate the original."""
        state = dict(original['entries'])
        op = descriptor.get('op')
        if op in ('edit', 'import'):
            edits = [descriptor] if op == 'edit' else descriptor.get('edits')
            if not isinstance(edits, list) or not edits or not all(isinstance(edit, dict) for edit in edits):
                raise ValueError('Запись об отмене пометок повреждена.')
            for edit in edits:
                self._restore_mark_fields(state, edit)
            return state, {edit['proxy'] for edit in edits}
        before = descriptor.get('before')
        if not isinstance(before, dict):
            raise ValueError('Запись об отмене пометок повреждена.')
        if op is None:
            # Older history saved the entire previous entry, but not the new
            # note or tag. Only flag operations have an unambiguous target.
            op = str(summary).partition(':')[0]
            if op not in ('favorite', 'unfavorite', 'exclude', 'include') or not all(
                    isinstance(item, dict) for item in before.values()):
                raise UndoBlocked('legacy', 'В старой записи недостаточно данных для безопасной отмены. '
                                            'Измените пометку вручную.')
            field, _ = self._annotation_target(op, None)
            before = {proxy: item.get(field) for proxy, item in before.items()}
        value = descriptor.get('value')
        field, target = self._annotation_target(op, value)
        tag = value if field == 'tags' else None
        previous_type = str if field == 'note' else bool
        if ((field in ('tags', 'note') and not isinstance(value, str))
                or any(old is not None and not isinstance(old, previous_type) for old in before.values())):
            raise ValueError('Запись об отмене пометок повреждена.')
        for proxy, previous in before.items():
            entry = dict(state.get(proxy, {}))
            if self._annotation_value(entry, field, tag) != target:
                raise UndoBlocked('conflict', 'Пометка уже изменилась. Отмените более позднее изменение '
                                              'или исправьте пометку вручную. Ничего не изменено.')
            self._put_annotation(entry, field, tag, previous)
            if entry:
                state[proxy] = entry
            else:
                state.pop(proxy, None)
        return state, before.keys()

    def annotation_undo(self, descriptor, *, summary=''):
        with self.annotations.lock:
            original = self._annotations_document()
            state, affected = self._restored_annotations(original, descriptor, summary)
            if affected:
                self.annotations.write(dict(original, entries=state))
        return len(affected)

    def record_history(self, kind, summary, undo=None, *, document=None, **extra):
        with self.history.lock:
            if document is None:
                document = self.history.read()
            entries = [item for item in (document.get('entries') or []) if isinstance(item, dict)]
            entry = dict(id=secrets.token_hex(6), at=time.time(), kind=kind, summary=summary,
                         recoverable=bool(undo), undo=undo, **extra)
            entries.append(entry)
            self.history.write(dict(document, entries=entries[-HISTORY_LIMIT:]))
        if kind == 'annotations':
            return {key: item for key, item in entry.items() if key != 'undo'}
        return entry

    @staticmethod
    def _undo_counts():
        return dict(addresses=0, favorites_added=0, favorites_removed=0,
                    tags_added=0, tags_removed=0, notes_restored=0, notes_cleared=0,
                    exclusions_added=0, exclusions_removed=0, denylist_removed=0)

    def _annotation_undo_counts(self, original, restored, affected):
        counts = self._undo_counts()
        for proxy in affected:
            old, new = original.get(proxy, {}), restored.get(proxy, {})
            changed = False
            for key, prefix in (('favorite', 'favorites'), ('excluded', 'exclusions')):
                if bool(old.get(key)) != bool(new.get(key)):
                    counts[prefix + ('_added' if new.get(key) else '_removed')] += 1
                    changed = True
            old_tags, new_tags = set(old.get('tags', [])), set(new.get('tags', []))
            if old_tags != new_tags:
                counts['tags_added'] += len(new_tags - old_tags)
                counts['tags_removed'] += len(old_tags - new_tags)
                changed = True
            if old.get('note', '') != new.get('note', ''):
                counts['notes_restored' if new.get('note') else 'notes_cleared'] += 1
                changed = True
            if changed:
                counts['addresses'] += 1
        return counts

    def _restored_denylist(self, descriptor):
        # settings() can migrate a legacy document. A preview must only read.
        current, side = self._settings_import_state()
        removed = descriptor.get('removed')
        if not isinstance(removed, list) or not all(isinstance(item, str) for item in removed):
            raise ValueError('Запись об отмене повреждена.')
        lines = current.get('denylist', '').splitlines()
        rules = [line.strip() for line in lines if line.strip()]
        # A separate edit to the file used by the worker must not be
        # overwritten by the copy in the GUI settings, even for old clients.
        if rules != [line.strip() for line in (side or '').splitlines() if line.strip()]:
            raise UndoBlocked('conflict', 'Содержимое списков исключений не совпадает.')
        present = set(removed).intersection(rules)
        kept = [line for line in lines if line.strip() and line.strip() not in present]
        return (current, side), dict(current, denylist='\n'.join(kept)), len(present)

    def undo_history(self, payload, *, preview=False):
        """Preview and confirmation recompute the same edit under the same locks."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        target = payload.get('id')
        confirmed = 'preview_token' in payload
        valid_id = isinstance(target, str) and bool(target.strip())
        changed = 'Запись или данные изменились. Повторите предпросмотр отмены.'
        if preview and (not valid_id or set(payload) != {'id'}):
            raise ValueError('Укажите идентификатор операции.')
        if confirmed and not valid_id:
            raise AnnotationChanged(changed)

        # state() takes mutex before reading history. Keep the same order here.
        with self.mutex, self.history.lock, self.annotations.lock:
            try:
                log = self._history_document()
                entries = reversed(log['entries'])
                if target:
                    found = next((item for item in entries if item.get('id') == target), None)
                else:
                    found = next((item for item in entries if item.get('recoverable') and not item.get('undone')), None)
                if found and found.get('undone'):
                    raise UndoBlocked('undone', 'Эта операция уже отменена.')
                if not found or not found.get('recoverable'):
                    raise ValueError('Нет операции, которую можно отменить.')
                descriptor = found.get('undo')
                if not isinstance(descriptor, dict):
                    raise ValueError('Запись об отмене повреждена.')
                kind = descriptor.get('kind')
                if kind == 'annotations':
                    source = self._annotations_document()
                    restored, affected = self._restored_annotations(source, descriptor, found.get('summary'))
                    if preview or confirmed:
                        counts = self._annotation_undo_counts(source['entries'], restored, affected)
                elif kind == 'denylist':
                    source, restored, removed = self._restored_denylist(descriptor)
                    counts = self._undo_counts()
                    counts['addresses'] = counts['denylist_removed'] = removed
                else:
                    raise ValueError('Эту операцию нельзя отменить автоматически.')

                if preview or confirmed:
                    if not counts['addresses']:
                        raise UndoBlocked('conflict', 'Нет изменений для отмены.')
                    # The history entry includes its id and private descriptor.
                    # Bind the original document, not only the aggregate counts.
                    raw = json.dumps(['history-undo-v1', found, source], sort_keys=True,
                                     ensure_ascii=False, separators=(',', ':')).encode()
                    token = hmac.digest(self._annotation_key, raw, 'sha256').hex()
                    if preview:
                        return dict(id=target, allowed=True, reason='ready', counts=counts, preview_token=token)
                    supplied = payload['preview_token']
                    if (not isinstance(supplied, str) or not supplied.isascii()
                            or not hmac.compare_digest(token, supplied)):
                        raise AnnotationChanged(changed)
            except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError) as exc:
                if preview:
                    reason = exc.reason if isinstance(exc, UndoBlocked) else 'unavailable'
                    return dict(id=target, allowed=False, reason=reason,
                                counts=self._undo_counts(), preview_token=None)
                if confirmed:
                    raise AnnotationChanged(changed) from None
                raise

            previous = found.copy()
            found.update(undone=True, undone_at=time.time())
            if kind == 'annotations':
                self._write_annotation_edit(source, restored, log, None, len(affected))
            elif removed:
                candidate = self._prepare_settings(restored)
                with _settings_lock(self.data):
                    if self._settings_import_state() != source:
                        raise AnnotationChanged(changed)
                    # Do not change the live rules if the history cannot be
                    # saved. A failed settings commit restores its side file.
                    self.history.write(log)
                    try:
                        _write_imported_settings(self.data, candidate, True, source[1])
                    except (OSError, ValueError):
                        found.clear()
                        found.update(previous)
                        self.history.write(log)
                        raise
            else:
                self.history.write(log)
            return dict(undone=found['id'], summary=found.get('summary'), kind=found.get('kind'))
