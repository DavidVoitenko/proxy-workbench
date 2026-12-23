"""Private import history projections and recovery into a new local collection."""
from __future__ import annotations

import hashlib
import hmac
from io import BytesIO
import json
import math
import re
import secrets
import time

from proxy_workbench.base.storage import db as schema
from . import importer
from ..checks import engine as proxytool


_STATES = ('committed', 'failed', 'cancelled')
_REASONS = (importer.CODE_FORMAT, importer.ROW_CREDENTIALS, importer.ROW_HOSTNAME,
            importer.ROW_PRIVATE, importer.ROW_MISSING_FIELD)
_COUNTS = ('total', 'valid', 'duplicates', 'duplicate_in_source', 'already_member',
           'rejected', 'skipped', 'added', 'unchanged', 'removed', 'credentials_stored')
_FIELDS = 'b.id, b.collection_id, c.name, b.state, b.revision, b.created_at'
_FROM = ' FROM import_batch b LEFT JOIN collections c ON c.id=b.collection_id '
_INVALID = 'Отчёт об импорте отсутствует или повреждён.'


def _options(query, allowed):
    if query.keys() - allowed or any(len(values) != 1 for values in query.values()):
        raise ValueError('Укажите каждый допустимый параметр истории только один раз.')
    return {key: values[0] for key, values in query.items()}


def _page(params):
    limit, offset = params.get('limit', '25'), params.get('offset', '0')
    if not all(re.fullmatch(r'[0-9]+', n) for n in (limit, offset)):
        raise ValueError('Размер страницы и смещение должны быть целыми неотрицательными числами.')
    try:
        limit, offset = int(limit), int(offset)
    except ValueError:
        raise ValueError('Некорректный размер страницы или смещение.') from None
    if not 1 <= limit <= 100:
        raise ValueError('Размер страницы должен быть от 1 до 100.')
    return limit, offset


def _offset(offset, limit, matched):
    return offset if offset < matched else max(0, matched - 1) // limit * limit


def _batch(row):
    identifier, collection, name, state, revision, created = row
    if (state not in _STATES or not isinstance(identifier, str) or not identifier
            or not isinstance(collection, str) or not isinstance(name, (str, type(None)))
            or (revision is not None and (type(revision) is not int or revision < 0))
            or (created is not None and (type(created) not in (int, float) or not math.isfinite(created)))):
        raise ValueError(_INVALID)
    return dict(id=identifier, collection_id=collection, collection_name=name,
                state=state, revision=revision, created_at=created)


def batches(conn, query):
    """Filter and page metadata without selecting a single report blob."""
    params = _options(query, {'q', 'state', 'collection', 'limit', 'offset'})
    limit, offset = _page(params)
    state = params.get('state', 'all')
    if state not in ('all', *_STATES):
        raise ValueError('Неизвестный статус импорта.')
    if conn is None:
        return dict(rows=[], matched=0, offset=0, limit=limit)
    where = ["b.state IN ('committed','failed','cancelled')"]
    args = {}
    if state != 'all':
        where.append('b.state=:state')
        args['state'] = state
    if params.get('collection'):
        where.append('b.collection_id=:collection')
        args['collection'] = params['collection']
    search = params.get('q', '').strip().casefold()
    if search:
        # SQLite lower() only handles ASCII. Keep wildcard characters literal.
        conn.create_function('casefold', 1, lambda s: s.casefold() if isinstance(s, str) else '')
        where.append('(instr(casefold(b.id), :q) OR instr(casefold(b.collection_id), :q) '
                     'OR instr(casefold(c.name), :q))')
        args['q'] = search
    source = _FROM + 'WHERE ' + ' AND '.join(where)
    matched = conn.execute('SELECT COUNT(*)' + source, args).fetchone()[0]
    offset = _offset(offset, limit, matched)
    sql = 'SELECT ' + _FIELDS + source + ' ORDER BY b.created_at DESC, b.id DESC LIMIT :limit OFFSET :offset'
    rows = [_batch(row) for row in conn.execute(sql, dict(args, limit=limit, offset=offset))]
    return dict(rows=rows, matched=matched, offset=offset, limit=limit)


def _summary(conn, batch_id):
    # Both the metadata and the rejection cursor belong to the same snapshot.
    # Do not materialize samples or the lists of added/removed addresses in Python.
    extra = """, json_valid(b.report_json), json_extract(b.report_json, '$.mode'),
        json_extract(b.report_json, '$.format'), json_type(b.report_json, '$.counts'),
        json_extract(b.report_json, '$.counts'), json_type(b.report_json, '$.rejected')"""
    row = conn.execute('SELECT ' + _FIELDS + extra + _FROM + 'WHERE b.id=?', (batch_id,)).fetchone()
    if row is None:
        raise ValueError(_INVALID)
    batch = _batch(row[:6])
    valid, mode, fmt, count_type, raw, detail_type = row[6:]
    if (not valid or mode not in importer.MODES or fmt not in importer.FORMATS
            or count_type != 'object' or detail_type != 'array'):
        raise ValueError(_INVALID)
    try:
        values = json.loads(raw)
    except ValueError:
        raise ValueError(_INVALID) from None
    counts = {key: values[key] for key in _COUNTS if key in values}
    # Missing counters must not turn into a successful import of zero rows in the UI.
    if (not {'total', 'duplicates', 'rejected', 'added', 'removed'} <= counts.keys()
            or any(type(n) is not int or not 0 <= n < 2**53 for n in counts.values())
            or counts['rejected'] > counts['total']):
        raise ValueError(_INVALID)
    # Rollback records contain the proposed diff, not completed writes.
    if batch['state'] != 'committed':
        counts.update(added=0, removed=0)
    return dict(batch=batch, mode=mode, format=fmt, counts=counts)


def report(conn, query, *, csv=False):
    """Validate all stored issues, including those outside the requested page."""
    params = _options(query, {'batch', 'reason'} if csv else {'batch', 'reason', 'limit', 'offset'})
    batch_id, reason = params.get('batch', ''), params.get('reason', '')
    if conn is None or not batch_id.strip() or (reason and reason not in _REASONS):
        raise ValueError('Выберите существующий отчёт и допустимую причину отклонения.')
    limit, offset = _page(params)
    summary = _summary(conn, batch_id)
    reasons, rows, tail = {}, [], []
    matched = 0
    if csv:
        output = BytesIO()
        output.write(b'line,reason\r\n')
    sql = """
        SELECT item.type, json_type(item.value, '$.line'),
               json_extract(item.value, '$.line'), json_extract(item.value, '$.reason')
        FROM import_batch b, json_each(b.report_json, '$.rejected') item WHERE b.id=?
    """
    for kind, number_type, line, code in conn.execute(sql, (batch_id,)):
        if (kind != 'object' or number_type != 'integer' or type(line) is not int
                or not 0 < line < 2**53 or code not in _REASONS):
            raise ValueError(_INVALID)
        reasons[code] = reasons.get(code, 0) + 1
        if reason and reason != code:
            continue
        if csv:
            # Both columns are strictly validated ASCII without delimiters.
            output.write(f'{line},{code}\r\n'.encode('ascii'))
        elif offset <= matched < offset + limit:
            rows.append(dict(line=line, reason=code))
        elif matched < offset:
            # Keep one fallback page if a later request overshoots the end.
            if matched % limit == 0:
                tail.clear()
            tail.append(dict(line=line, reason=code))
        matched += 1
    available = sum(reasons.values())
    if available > summary['counts']['rejected']:
        raise ValueError(_INVALID)
    if csv:
        return output.getvalue(), matched
    if offset >= matched:
        offset, rows = _offset(offset, limit, matched), tail
    return dict(summary, reasons=reasons, available=available, matched=matched,
                offset=offset, limit=limit, rows=rows)


class RecoveryConflict(Exception):
    """The name is taken or the confirmed plan is no longer current."""

    def __init__(self, code):
        self.code = code
        super().__init__('Коллекция с таким названием уже существует.' if code == 'name_conflict'
                         else 'Состав коллекции или отчёт изменился. Повторите предпросмотр.')


class RecoveryInput(ValueError):
    """Validation messages that can be displayed without exposing saved data."""


def recovery_request(payload, *, apply):
    fields = {'batch', 'name', 'scope'}
    if apply:
        fields.update(('preview_token', 'confirm_count'))
    if not isinstance(payload, dict) or payload.keys() != fields:
        raise RecoveryInput('Проверьте параметры восстановления.')
    batch, name, scope = payload['batch'], payload['name'], payload['scope']
    if not isinstance(batch, str) or not batch.strip() or scope not in ('missing', 'all'):
        raise RecoveryInput('Выберите импорт и состав новой коллекции.')
    if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 160
            or re.search(r'[\x00\ud800-\udfff]', name)):
        raise RecoveryInput('Введите название коллекции длиной от 1 до 160 символов.')
    if apply:
        token, count = payload['preview_token'], payload['confirm_count']
        if not isinstance(token, str) or not token.strip() or type(count) is not int or count < 1:
            raise RecoveryInput('Подтвердите непустую выборку и точное число адресов.')
    return batch, name.strip(), scope


# Use the same joins for the preview and the INSERT. A matching address in
# another collection says nothing about whether it returned to this one.
_RECOVERY_SOURCE = """
    FROM import_batch b JOIN json_each(b.report_json, '$.removed') item
    LEFT JOIN endpoints e ON e.canonical=item.value
    LEFT JOIN membership m ON m.collection_id=b.collection_id AND m.endpoint_id=e.id
    WHERE b.id=:batch
"""


def recovery_plan(conn, batch, name, scope, key, *, confirmation=None):
    """Validate the report and sign the identities, not just category sizes."""
    if confirmation is not None and not re.fullmatch('[0-9a-f]{88}', confirmation):
        raise RecoveryConflict('preview_changed')
    nonce = secrets.token_hex(12) if confirmation is None else confirmation[:24]
    data = report(conn, {'batch': [batch], 'limit': ['1']})
    meta = data['batch']
    expected = data['counts']['removed']
    if meta['state'] != 'committed' or data['mode'] != 'replace' or not expected:
        raise RecoveryInput('Выберите завершённый импорт с заменой и удалёнными адресами.')
    # A committed report repeats its batch identity. Never trust a blob
    # transplanted from another collection or a different revision.
    rowid, identity, removed_type, added_type, added_count = conn.execute("""
        SELECT rowid,
               json_extract(report_json, '$.batch_id', '$.collection_id', '$.state',
                            '$.revision_after', '$.created_at'),
               json_type(report_json, '$.removed'), json_type(report_json, '$.added'),
               json_array_length(report_json, '$.added')
        FROM import_batch WHERE id=?
    """, (batch,)).fetchone()
    identity = json.loads(identity)
    if (identity != [batch, meta['collection_id'], 'committed', meta['revision'], meta['created_at']]
            or type(identity[3]) is not int or identity[3] <= 0 or type(identity[4]) not in (int, float)
            or removed_type != 'array' or added_type != 'array' or added_count != data['counts']['added']):
        raise ValueError(_INVALID)
    if any(row[0].strip().casefold() == name.casefold() for row in conn.execute('SELECT name FROM collections')):
        raise RecoveryConflict('name_conflict')
    mac = hmac.new(key, digestmod='sha256')
    mac.update(json.dumps([meta, name, scope, nonce], sort_keys=True).encode())
    # Bind the whole report without copying the entire private JSON into Python.
    digest = hashlib.sha256()
    with conn.blobopen('import_batch', 'report_json', rowid, readonly=True) as blob:
        while chunk := blob.read(64 * 1024):
            digest.update(chunk)
    mac.update(digest.digest())
    counts = dict(removed=0, returned=0, unavailable=0, missing=0)
    sql = ('SELECT item.type, item.value, e.id, m.endpoint_id' + _RECOVERY_SOURCE +
           ' ORDER BY item.value COLLATE BINARY')
    previous = None
    for kind, address, endpoint, member in conn.execute(sql, {'batch': batch}):
        if (kind != 'text' or address == previous or '@' in address
                or proxytool.normalize_custom(address) != address):
            raise ValueError(_INVALID)
        previous = address
        counts['removed'] += 1
        if endpoint is None:
            counts['unavailable'] += 1
        elif member is not None:
            counts['returned'] += 1
        else:
            counts['missing'] += 1
        mac.update(json.dumps([address, endpoint, member is not None]).encode())
    if counts['removed'] != expected:
        raise ValueError(_INVALID)
    counts['selected'] = counts['missing'] + (counts['returned'] if scope == 'all' else 0)
    return dict(batch=batch, name=name, scope=scope, counts=counts,
                preview_token=nonce + mac.hexdigest() if counts['selected'] else None)


def recover(conn, plan, payload):
    """Called under BEGIN IMMEDIATE with a freshly evaluated plan."""
    supplied = payload['preview_token']
    token = plan['preview_token']
    if not token or not supplied.isascii() or not hmac.compare_digest(token, supplied):
        raise RecoveryConflict('preview_changed')
    if payload['confirm_count'] != plan['counts']['selected']:
        raise RecoveryInput('Подтвердите точное число восстанавливаемых адресов.')
    # Replaying the same confirmation cannot recreate a renamed collection.
    # A new explicit preview receives its own nonce and thus a different ID.
    identifier = 'col-' + hashlib.sha256(token.encode('ascii')).hexdigest()[:24]
    if conn.execute('SELECT 1 FROM collections WHERE id=?', (identifier,)).fetchone():
        raise RecoveryConflict('preview_changed')
    now = time.time()
    schema.create_collection(conn, plan['name'], kind='private', now=now, collection_id=identifier)
    sql = ('INSERT INTO membership(collection_id, endpoint_id, added_at, origin) '
           'SELECT :collection, e.id, :now, :origin' + _RECOVERY_SOURCE +
           " AND e.id IS NOT NULL AND (:scope='all' OR m.endpoint_id IS NULL)")
    cursor = conn.execute(sql, dict(collection=identifier, now=now, origin=importer.ORIGIN_IMPORT,
                                    batch=plan['batch'], scope=plan['scope']))
    if cursor.rowcount != plan['counts']['selected']:
        raise RecoveryConflict('preview_changed')
    return dict(collection=identifier, name=plan['name'], kind='private', members=cursor.rowcount)
