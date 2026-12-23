"""Portable user annotations. Planning never reads or writes an application store."""
from __future__ import annotations

from copy import deepcopy
import re

from ..checks.engine import normalize_custom


KIND = 'proxy-workbench-annotations'
VERSION = 1
_FIELDS = {'favorite', 'tags', 'note'}


def _address(proxy):
    if (not isinstance(proxy, str) or not proxy or len(proxy) > 512 or not proxy.isascii()
            or '%' in proxy or normalize_custom(proxy) != proxy):
        raise ValueError('Некорректный адрес в файле пометок.')
    return proxy


def _tags(values, *, importing):
    if not isinstance(values, list):
        raise ValueError('Теги должны быть списком.')
    tags = set()
    for value in values:
        if not isinstance(value, str):
            raise ValueError('Тег должен быть строкой.')
        tag = value.strip()
        if not tag and not importing:
            continue
        if not 1 <= len(tag) <= 40 or value.splitlines() != [value] or re.search(r'[\ud800-\udfff]', value):
            raise ValueError('Теги должны быть непустыми строками до 40 символов без переносов.')
        if importing and tag in tags:
            raise ValueError('Повторяющийся тег в одной записи.')
        tags.add(tag)
    return sorted(tags)


def _note(value):
    if not isinstance(value, str) or len(value) > 2000 or re.search(r'[\ud800-\udfff]', value):
        raise ValueError('Заметка должна быть строкой длиной до 2000 символов.')
    return value


def export_document(entries, *, include_notes=False):
    """Project only portable fields. Notes require explicit boolean consent."""
    if not isinstance(entries, dict):
        raise ValueError('Некорректные локальные пометки.')
    rows = []
    for proxy, entry in entries.items():
        _address(proxy)
        if not isinstance(entry, dict) or not isinstance(entry.get('favorite', False), bool):
            raise ValueError('Некорректная локальная пометка.')
        row = {}
        if entry.get('favorite') is True:
            row['favorite'] = True
        tags = _tags(entry.get('tags', []), importing=False)
        if tags:
            row['tags'] = tags
        if include_notes is True:
            note = _note(entry.get('note', ''))
            if note:
                row['note'] = note
        if row:
            rows.append(dict(proxy=proxy, **row))
    rows.sort(key=lambda item: item['proxy'])
    return dict(kind=KIND, version=VERSION, entries=rows)


def _read_rows(document):
    if (not isinstance(document, dict) or document.keys() != {'kind', 'version', 'entries'}
            or document['kind'] != KIND or type(document['version']) is not int
            or document['version'] != VERSION or not isinstance(document['entries'], list)):
        raise ValueError('Неверный формат или версия файла пометок.')
    seen = set()
    for item in document['entries']:
        if not isinstance(item, dict) or item.keys() - _FIELDS - {'proxy'} or not item.keys() & _FIELDS:
            raise ValueError('Неверный набор полей пометки.')
        proxy = _address(item.get('proxy'))
        if proxy in seen:
            raise ValueError('Адрес в файле пометок повторяется.')
        seen.add(proxy)
        # Validate even the fields the user did not choose to import.
        if 'favorite' in item and item['favorite'] is not True:
            raise ValueError('В файле пометок для избранного допустимо только true.')
        tags = _tags(item.get('tags', []), importing=True)
        if 'tags' in item and not tags:
            raise ValueError('Пустой список тегов в файле пометок.')
        note = _note(item.get('note', ''))
        if 'note' in item and not note:
            raise ValueError('Пустая заметка в файле пометок.')
        yield proxy, item.get('favorite', False), tags, note


def plan_import(entries, document, *, fields, note_mode):
    """Return updated local entries, public counts and a private field-level undo log."""
    if not isinstance(entries, dict):
        raise ValueError('Некорректные локальные пометки.')
    if (not isinstance(fields, list) or not fields
            or any(not isinstance(key, str) or key not in _FIELDS for key in fields)
            or len(fields) != len(set(fields))):
        raise ValueError('Выберите поля пометок без повторов.')
    if note_mode not in ('keep', 'replace'):
        raise ValueError('Выберите способ обработки совпадающих заметок.')
    updated = deepcopy(entries)
    counts = dict(total=0, changed=0, added=0, updated=0, unchanged=0, favorites_added=0,
                  tags_added=0, notes_added=0, notes_kept=0, notes_replaced=0)
    edits = []
    for proxy, favorite, tags, note in _read_rows(document):
        counts['total'] += 1
        local = updated.get(proxy, {})
        changes = {}
        if 'favorite' in fields and favorite and not local.get('favorite'):
            changes['favorite'] = True
            counts['favorites_added'] += 1
        if 'tags' in fields and tags:
            existing = set(local.get('tags', []))
            new = set(tags) - {tag.strip() for tag in existing}
            if new:
                changes['tags'] = sorted(existing | new)
                counts['tags_added'] += len(new)
        if 'note' in fields and note and note != local.get('note'):
            if not local.get('note'):
                changes['note'] = note
                counts['notes_added'] += 1
            elif note_mode == 'replace':
                changes['note'] = note
                counts['notes_replaced'] += 1
            else:
                counts['notes_kept'] += 1
        if not changes:
            counts['unchanged'] += 1
            continue
        counts['changed'] += 1
        counts['updated' if proxy in entries else 'added'] += 1
        before = {key: local.get(key) for key in changes}
        edits.append(dict(proxy=proxy, before=before, after=changes))
        updated[proxy] = {**local, **deepcopy(changes)}
    return updated, counts, edits
