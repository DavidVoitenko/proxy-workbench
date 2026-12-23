"""Plan a field-level bulk annotation edit without accessing the stores."""
from __future__ import annotations

from collections import Counter
import hmac
import json

from . import annotation_transfer


def _value(payload):
    op = payload['op']
    if op in ('tag', 'untag'):
        return annotation_transfer._tags([payload.get('tag')], importing=True)[0]
    if op == 'note':
        mode = payload.get('note_mode')
        if mode not in ('empty', 'replace'):
            raise ValueError('Выберите способ изменения заметок.')
        note = payload.get('note')
        note = annotation_transfer._note(note.strip() if isinstance(note, str) else note)
        if mode == 'empty' and not note:
            raise ValueError('Для заполнения пустых заметок укажите текст.')
        return note
    if op not in ('favorite', 'unfavorite'):
        raise ValueError('Неизвестная операция с пометками.')
    return None


def plan(app, payload, proxies, entries, *, apply=False):
    """Return public counts and a session token, plus private edits on apply."""
    op = payload['op']
    value = _value(payload)
    field, target = app._annotation_target(op, value)
    tag = value if field == 'tags' else None
    signature = hmac.new(app._annotation_key, b'bulk-marks-v1\0', 'sha256')

    def sign(record):
        # JSON escapes line breaks inside strings, keeping each record distinct.
        signature.update(json.dumps(record, sort_keys=True, separators=(',', ':')).encode())
        signature.update(b'\n')

    sign({key: val for key, val in payload.items() if key not in ('proxies', 'preview_token')})
    # Different access revisions can refer to the same annotated address.
    # Bind the row multiplicity while counting and editing each address once.
    frequencies = Counter(proxies)
    counts = dict(rows=len(proxies), addresses=len(frequencies), changed=0, unchanged=0,
                  created_notes=0, overwritten_notes=0, cleared_notes=0, protected_notes=0)
    updated = dict(entries) if apply else None
    before = {}
    for proxy in sorted(frequencies):
        entry = entries.get(proxy, {})
        previous = app._annotation_value(entry, field, tag)
        sign([proxy, frequencies[proxy], previous])
        if previous == target or (not previous and not target):
            continue
        if field == 'note':
            if not previous:
                counts['created_notes'] += 1
            elif payload['note_mode'] == 'empty':
                counts['protected_notes'] += 1
                continue
            elif target:
                counts['overwritten_notes'] += 1
            else:
                counts['cleared_notes'] += 1
        counts['changed'] += 1
        if apply:
            before[proxy] = previous
            updated[proxy] = dict(entry)
            app._put_annotation(updated[proxy], field, tag, target)

    counts['unchanged'] = counts['addresses'] - counts['changed']
    undo = None
    if before:
        undo = dict(kind='annotations', op=op, value=tag if tag is not None else target, before=before)
    return counts, signature.hexdigest(), updated, undo
