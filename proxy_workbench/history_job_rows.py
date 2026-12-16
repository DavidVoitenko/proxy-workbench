"""Lossless transfer of job rows for history partition v2. The caller owns all transactions."""
from __future__ import annotations

import hashlib
from collections import Counter

# Insertion order matters for job_item.job_id. Archive columns have no affinity
# so even a value of an unexpected storage class survives unchanged.
TABLES = ('job', 'job_item', 'job_event', 'checkpoint')
_COLUMNS = {
    'job': ('id', 'kind', 'state', 'scope_json', 'input_digest', 'profile_id', 'profile_revision',
            'collection_id', 'idempotency_key', 'created_at', 'started_at', 'finished_at'),
    'job_item': ('job_id', 'item_id', 'endpoint_id', 'access_id', 'access_revision', 'state',
                 'observation_id', 'error_code'),
    'job_event': ('job_id', 'seq', 'at', 'type', 'code', 'data_json'),
    'checkpoint': ('job_id', 'name', 'at', 'state_json'),
    'observations': ('id', 'job_id', 'endpoint_id', 'access_id', 'access_revision', 'profile_id',
                     'profile_revision', 'started_at', 'finished_at', 'verdict', 'error_code', 'error_stage'),
}
_KEYS = {
    'job': ('id',), 'job_item': ('job_id', 'item_id'), 'job_event': ('job_id', 'seq'),
    'checkpoint': ('job_id', 'name'), 'observations': ('id',),
}
_REQUIRED = {
    'job_item': ('job_id', 'item_id'),
    'observations': ('endpoint_id', 'access_id', 'access_revision', 'profile_id', 'profile_revision', 'verdict'),
}
_TYPES = {
    'seq': 'INTEGER', 'access_revision': 'INTEGER', 'profile_revision': 'INTEGER',
    'at': 'REAL', 'created_at': 'REAL', 'started_at': 'REAL', 'finished_at': 'REAL',
}
_COLUMNS_SQL = {table: ', '.join(f'"{name}"' for name in names) for table, names in _COLUMNS.items()}
_BATCH = 500


def validate_source(conn):
    """Check the v2 projection, including hidden fields, key order and both directions of FKs."""
    tables = {r[0] for r in conn.execute("SELECT name FROM main.sqlite_master WHERE type='table'")}
    if not tables.issuperset(_COLUMNS) or conn.execute(
        "SELECT 1 FROM main.sqlite_master WHERE type='trigger' OR lower(sql) LIKE 'create virtual table%'"
    ).fetchone():
        raise ValueError('Unsupported history table structure')
    for table, names in _COLUMNS.items():
        key = _KEYS[table]
        required = _REQUIRED.get(table, ())
        expected = [
            (i, name, _TYPES.get(name, 'TEXT'), int(name in required), None,
             key.index(name) + 1 if name in key else 0, 0)
            for i, name in enumerate(names)
        ]
        if [tuple(r) for r in conn.execute(f'PRAGMA main.table_xinfo("{table}")')] != expected:
            raise ValueError(f'Unsupported history schema for {table}')
        conn.execute(f'SELECT _rowid_ FROM main."{table}" LIMIT 0')

    links = [
        ('job_item', 'job_id', 'job'),
        ('observations', 'endpoint_id', 'endpoints'),
        ('observations', 'access_id', 'accesses'),
    ]
    if 'results' in tables:
        links.append(('results', 'observation_id', 'observations'))
    expected = [(child, 0, parent, field, 'id', 'NO ACTION', 'NO ACTION', 'NONE')
                for child, field, parent in links]
    actual = []
    for child in tables:
        for row in conn.execute("SELECT * FROM pragma_foreign_key_list(?, 'main')", (child,)):
            if child in _COLUMNS or row[2].lower() in _COLUMNS:
                actual.append((child, *row[1:]))
    if Counter(actual) != Counter(expected):
        raise ValueError('Unsupported history foreign keys')


def _cold_ddl(table):
    return f'CREATE TABLE cold_{table}(source_rowid INTEGER PRIMARY KEY, {_COLUMNS_SQL[table]})'


def _validate_cold(conn):
    for table in TABLES:
        objects = conn.execute('SELECT type, sql FROM main.sqlite_master WHERE tbl_name=?', ('cold_' + table,))
        if [tuple(r) for r in objects] != [('table', _cold_ddl(table))]:
            raise ValueError(f'Unsupported cold schema for {table}')


def _validate_selection(selected):
    if not isinstance(selected, dict) or selected.keys() != set(TABLES):
        raise ValueError('Expected a rowid selection for each job table')
    for table in TABLES:
        ids = selected[table]
        if (not isinstance(ids, tuple)
                or any(type(rid) is not int or not -(1 << 63) <= rid < 1 << 63 for rid in ids)
                or any(ids[i - 1] >= ids[i] for i in range(1, len(ids)))):
            raise ValueError(f'Expected strictly increasing rowids for {table}')


def _batches(ids):
    for start in range(0, len(ids), _BATCH):
        batch = ids[start:start + _BATCH]
        yield batch, ','.join('?' * len(batch))


def _rows(conn, table, ids=None, *, cold=False):
    if cold:
        yield from conn.execute(f'SELECT * FROM main.cold_{table} ORDER BY source_rowid')
        return
    sql = f'SELECT _rowid_, {_COLUMNS_SQL[table]} FROM main."{table}" NOT INDEXED'
    if ids is None:
        yield from conn.execute(sql + ' ORDER BY _rowid_')
        return
    for batch, marks in _batches(ids):
        cursor = conn.execute(f'{sql} WHERE _rowid_ IN ({marks}) ORDER BY _rowid_', batch)
        for rid in batch:
            row = cursor.fetchone()
            if row is None or row[0] != rid:
                raise ValueError(f'Missing selected row in {table}')
            yield row


def digest(conn, selected=None, *, cold=False):
    """Hash table boundaries and typed rows in source rowid order, even for empty tables."""
    from .history_partition import _hash_row

    if cold:
        if selected is not None:
            raise ValueError('Cold digest must cover all archived rows')
        _validate_cold(conn)
    else:
        validate_source(conn)
        if selected is not None:
            _validate_selection(selected)
    hasher = hashlib.sha256()
    for table in TABLES:
        _hash_row(hasher, (table, '_rowid_', *_COLUMNS[table]))
        for row in _rows(conn, table, None if selected is None else selected[table], cold=cold):
            _hash_row(hasher, row)
    return hasher.hexdigest()


def _insert_sql(table, *, cold=False):
    target = f'cold_{table}' if cold else f'"{table}"'
    rowid = 'source_rowid' if cold else '_rowid_'
    marks = ','.join('?' * (1 + len(_COLUMNS[table])))
    return f'INSERT OR ABORT INTO main.{target}({rowid}, {_COLUMNS_SQL[table]}) VALUES ({marks})'


def write(src_ro, cold, selected):
    validate_source(src_ro)
    _validate_selection(selected)
    for table in TABLES:
        cold.execute(_cold_ddl(table))
        inserted = cold.executemany(_insert_sql(table, cold=True), _rows(src_ro, table, selected[table]))
        if inserted.rowcount != len(selected[table]):
            raise ValueError(f'Cold insert count mismatch for {table}')


def prune(work, selected):
    validate_source(work)
    _validate_selection(selected)
    for table in reversed(TABLES):
        for batch, marks in _batches(selected[table]):
            deleted = work.execute(f'DELETE FROM main."{table}" WHERE _rowid_ IN ({marks})', batch)
            if deleted.rowcount != len(batch):
                raise ValueError(f'Delete count mismatch for {table}')


def _check_row(table, expected, actual):
    if actual is None or len(actual) != len(expected) or any(
        type(a) is not type(b) or a != b or (type(a) is float and a.hex() != b.hex())
        for a, b in zip(expected, actual)
    ):
        raise ValueError(f'History row mismatch for {table}')


def restore(work, cold):
    validate_source(work)
    _validate_cold(cold)
    for table in TABLES:
        insert = _insert_sql(table)
        read = f'SELECT _rowid_, {_COLUMNS_SQL[table]} FROM main."{table}" WHERE _rowid_=?'
        for row in _rows(cold, table, cold=True):
            work.execute(insert, row)
            # Affinity in the destination could otherwise hide a changed storage class.
            _check_row(table, row, work.execute(read, (row[0],)).fetchone())


def verify(src_ro, compact, cold, selected):
    """Consume exactly one expected destination row per source row and reject any leftovers."""
    validate_source(src_ro)
    validate_source(compact)
    _validate_cold(cold)
    _validate_selection(selected)
    for table in TABLES:
        kept = _rows(compact, table)
        moved = _rows(cold, table, cold=True)
        ids = iter(selected[table])
        wanted = next(ids, None)
        for row in _rows(src_ro, table):
            if row[0] == wanted:
                _check_row(table, row, next(moved, None))
                wanted = next(ids, None)
            else:
                _check_row(table, row, next(kept, None))
        if wanted is not None or next(kept, None) is not None or next(moved, None) is not None:
            raise ValueError(f'History selection mismatch for {table}')
