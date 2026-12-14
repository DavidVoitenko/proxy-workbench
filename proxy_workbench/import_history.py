"""Read-only, allowlisted projections of local import history for the GUI."""
from __future__ import annotations

from io import BytesIO
import json
import math
import re

from . import importer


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
