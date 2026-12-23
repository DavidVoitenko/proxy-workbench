"""Persist collected candidates and page through the selected membership in canonical order."""
from __future__ import annotations

from itertools import islice
import json
import sqlite3

from proxy_workbench.base.storage import db as schema
from proxy_workbench.base.branding import PRODUCT_VERSION


#: One page of the candidate source.  The corpus is read page by page instead of
#: with a single ``fetchall``: a half-million addresses is a list of a hundred
#: megabytes the engine would hold for the whole run, and the front half of a
#: scan is supposed to be bounded.  Each page is a fresh statement, so the
#: commit the store path makes every batch cannot invalidate a half-read
#: cursor of the corpus.
CANDIDATE_PAGE = 4096


def open_db(path, **kwargs):
    """Open the workbench database through the one migrator (``base/storage/db.py``).

    This function used to own the schema.  It no longer writes DDL: the
    versioned migrator checks ``user_version``/``application_id`` before any
    write, takes a technical backup of a pre-versioning file and refuses a
    database that belongs to another application or to a newer program.
   The old contract -- a bare connection -- is
    kept so every existing caller keeps working; callers that want the migration
    report call :func:`open_db_with_report`.
    """
    from ..checks.engine import open_db_with_report

    conn, _report = open_db_with_report(path, **kwargs)
    return conn


def open_db_with_report(path, **kwargs):
    """``open_db`` plus the migration report the CLI and the GUI show once."""
    from ..checks.engine import ensure_public_collection

    kwargs.setdefault('app_version', PRODUCT_VERSION)
    conn, report = schema.open_db(path, **kwargs)
    try:
        ensure_public_collection(conn)
    except BaseException:
        conn.close()
        raise
    return conn, report


def ensure_public_collection(conn):
    """The public base always exists; a personal list is never seeded from it.

    Creating it here (and not in a migration) keeps a fresh database usable
    without a second code path: ``db.create_collection`` refuses a duplicate id,
    so this is a no-op on every open after the first.
    """
    from ..checks.engine import time

    row = conn.execute('SELECT 1 FROM collections WHERE id=?', (schema.PUBLIC_COLLECTION_ID,)).fetchone()
    if not row:
        conn.execute('INSERT INTO collections(id, name, kind, created_at) VALUES (?,?,?,?)',
                     (schema.PUBLIC_COLLECTION_ID, schema.PUBLIC_COLLECTION_NAME, 'public', time.time()))
        conn.commit()
    return schema.PUBLIC_COLLECTION_ID


_ENDPOINT_COLUMNS = '__pwk_endpoint_columns__'


def endpoint_columns(conn):
    """The writable columns of ``endpoints``, read once per connection.

    ``db.upsert_endpoint`` asks ``PRAGMA table_info`` on *every* call, and a
    collection of 50 000 results makes 500 020 of them: measured at ~7 us for
    the PRAGMA against ~33 us for the whole call, so the column lookup alone is
    a fifth of the most expensive single operation in a scan.

    The cache is keyed on the connection *and* on ``PRAGMA schema_version``, so
    a migration that runs while the connection is open invalidates it by itself
    and cannot let a stale column set be written against a new schema.  The real
    fix belongs in ``db.columns``; until then this is the same answer computed
    once instead of once per row.
    """
    try:
        version = conn.execute('PRAGMA schema_version').fetchone()[0]
    except Exception:  # noqa: BLE001 - a closed or odd connection reads as "no cache"
        return set(schema.columns(conn, 'endpoints')) - {'id', 'canonical'}
    cached = getattr(conn, _ENDPOINT_COLUMNS, None)
    if cached is not None and cached[0] == version:
        return cached[1]
    known = set(schema.columns(conn, 'endpoints')) - {'id', 'canonical'}
    try:
        setattr(conn, _ENDPOINT_COLUMNS, (version, known))
    except AttributeError:  # a Connection subclass that forbids attributes
        pass
    return known


def upsert_endpoint(conn, canonical, **fields):
    """``db.upsert_endpoint`` with its column set cached (see above).

    The statement is the module's own, unchanged: an INSERT that ignores a
    conflict and an UPDATE that names only the columns that exist.
    """
    from ..checks.engine import endpoint_columns

    known = endpoint_columns(conn)
    identifier = schema.endpoint_id(canonical)
    written = {name: value for name, value in fields.items() if name in known}
    conn.execute('INSERT OR IGNORE INTO endpoints(id, canonical) VALUES (?,?)',
                 (identifier, canonical))
    if written:
        names = sorted(written)
        assignments = ', '.join(f'"{name}" = ?' for name in names)
        conn.execute(f'UPDATE endpoints SET {assignments} WHERE id = ?',
                     [written[name] for name in names] + [identifier])
    return identifier


def ensure_collection(conn, collection_id=None):
    """Resolve a scope collection, refusing one that does not exist.

    ``None`` means the public base, which every install has.  A named id that is
    missing is an error rather than a silent fall back: collecting into a list
    the user cannot see is worse than not collecting at all.
    """
    from ..checks.engine import ensure_public_collection

    if collection_id in (None, '', schema.PUBLIC_COLLECTION_ID):
        return ensure_public_collection(conn)
    row = conn.execute('SELECT id FROM collections WHERE id=? AND archived_at IS NULL',
                       (str(collection_id),)).fetchone()
    if not row:
        raise ValueError(f'Коллекция не найдена: {collection_id}')
    return str(row['id'] if not isinstance(row, tuple) else row[0])


def record_candidate_meta(conn, proxy, country=None, source=None):
    """Record where an address came from, in whichever shape the table has.

    ``candidate_meta.source`` was added in 1.6 and the migrator leaves an
    existing two-column table alone, so a database that predates the column is
    still readable and still collectable: the many-to-many ``candidate_seen``
    carries the provenance either way, and this only fills the first-seen
    mirror when the column exists.  (Handoff to ``base/storage/db.py``: migration 0 could
    backfill this column instead; the engine does not write DDL.)
    """
    from ..checks.engine import meta_columns

    if 'source' in meta_columns(conn):
        conn.execute('''INSERT INTO candidate_meta(proxy, country, source) VALUES (?, ?, ?)
            ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country),
            source=COALESCE(candidate_meta.source, excluded.source)''',
                       (proxy, country, source))
    elif country:
        conn.execute('''INSERT INTO candidate_meta(proxy, country) VALUES (?, ?)
            ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country)''',
                   (proxy, country))
    return True


def meta_columns(conn):
    """Column names of ``candidate_meta`` for *this* connection.

    Cached per connection, not in a module global: the workbench opens several
    databases in one process (tests, the GUI, a tool over a copied file) and a
    global answer from the first one silently describes the others.  The
    attribute lives on the connection, so it dies with it.
    """
    cached = getattr(conn, '_workbench_meta_columns', None)
    if cached is None:
        cached = {row[1] for row in conn.execute('PRAGMA table_info(candidate_meta)')}
        try:
            conn._workbench_meta_columns = cached
        except AttributeError:  # pragma: no cover - a connection without __dict__
            pass
    return cached


def collection_candidates(conn, collection_id):
    """Canonical addresses that belong to one collection, in address order.

    Membership is the scope.  A collection with no
    membership rows yields nothing rather than silently falling back to every
    address ever collected -- that fallback is how a private list turned into
    the public base.
    """
    return conn.execute(
        'SELECT e.canonical FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
        'WHERE m.collection_id = ? ORDER BY e.canonical', (collection_id,)).fetchall()


def _prefer_protocol_index(conn, collection_id, patterns):
    """Keep protocol scans proportional to the collection being checked."""
    from ..checks.engine import CANDIDATE_PAGE

    if not patterns or not conn.execute(
            'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
            (collection_id, CANDIDATE_PAGE)).fetchone():
        return False

    def broad_range(size):
        # Probe only the canonical index. A range full of other collections
        # would otherwise require a separate membership lookup for every URL.
        return any(conn.execute('SELECT 1 FROM endpoints WHERE canonical GLOB ? LIMIT 1 OFFSET ?',
                                (pattern, 2 * size)).fetchone() for pattern in patterns)

    if not broad_range(CANDIDATE_PAGE):
        return True
    size = conn.execute('SELECT count(*) FROM membership WHERE collection_id=?', (collection_id,)).fetchone()[0]
    return not broad_range(size)


def collection_queue(conn, collection_id, *, limit=None, protocol='all', exclude_job_id=None, rowid_window=None):
    """Freeze matching IDs in canonical order, applying the limit after selection."""
    from ..checks.engine import PUBLIC_ACCESS_ID, collection_queue_keys
    from ..jobs.store import QueueItem
    keys = collection_queue_keys(conn, collection_id, limit=limit, protocol=protocol,
                                 exclude_job_id=exclude_job_id, rowid_window=rowid_window)
    return [QueueItem(key, key, PUBLIC_ACCESS_ID, 1) for key in keys]


def collection_queue_keys(conn, collection_id, *, limit=None, protocol='all', exclude_job_id=None, rowid_window=None):
    """Stream ordered membership IDs. Do not mutate the source tables while iterating."""
    from ..checks.engine import CANDIDATE_PAGE, _ordered_member_query, _queue_protocols

    maximum = -1 if limit is None else min(limit, 2**63 - 1)
    patterns = _queue_protocols(protocol)
    if maximum == 0 or (rowid_window is not None and rowid_window[0] >= rowid_window[1]):
        return
    if rowid_window is None and exclude_job_id is None and 0 < maximum <= CANDIDATE_PAGE:
        # A dense prefix can fill a short queue without sorting the whole
        # collection. A resume usually already owns this prefix.
        prefix = 'SELECT id, canonical FROM endpoints'
        if patterns:
            prefix = ' UNION ALL '.join([prefix + ' WHERE canonical GLOB ?'] * len(patterns))
        rows = conn.execute(
            f'SELECT e.id FROM ({prefix} ORDER BY canonical LIMIT ?) e '
            'CROSS JOIN membership m ON m.endpoint_id=e.id WHERE m.collection_id=? '
            'ORDER BY e.canonical LIMIT ?', (*patterns, max(32, maximum * 2), collection_id, maximum)).fetchall()
        if len(rows) == maximum:
            for row in rows:
                yield row[0]
            return

    query, params = _ordered_member_query(conn, collection_id, patterns, maximum, exclude_job_id, rowid_window)
    for row in conn.execute(query, params):
        yield row[0]


def _queue_protocols(protocol):
    from ..checks.engine import PROTOCOLS, PROTOCOL_ALIASES

    if protocol not in PROTOCOLS:
        raise ValueError('unsupported protocol')
    if protocol == 'all':
        return []
    return [protocol + '://*', *(alias + '://*' for alias, group in PROTOCOL_ALIASES.items() if group == protocol)]


def _ordered_member_query(conn, collection_id, patterns, maximum, exclude_job_id, rowid_window):
    from ..checks.engine import _prefer_protocol_index

    # A resumed stream already owns both finished and pending items.
    # Exclude them before sorting or applying the queue limit.
    scope = 'm.collection_id=?'
    args = (collection_id,)
    if exclude_job_id is not None:
        scope += ' AND NOT EXISTS (SELECT 1 FROM job_item j WHERE j.job_id=? AND j.item_id=m.endpoint_id)'
        args += (exclude_job_id,)
    if rowid_window is not None:
        scope += ' AND m.rowid>? AND m.rowid<=?'
        args += rowid_window
    if rowid_window is None and _prefer_protocol_index(conn, collection_id, patterns):
        # A large collection can seek directly to each scheme in the
        # canonical index. Merge the ordered ranges before applying LIMIT.
        part = ('SELECT e.id AS endpoint_id, e.canonical FROM endpoints e WHERE e.canonical GLOB ? '
                f'AND EXISTS (SELECT 1 FROM membership m WHERE m.endpoint_id=e.id AND {scope})')
        query = ' UNION ALL '.join([part] * len(patterns)) + ' ORDER BY canonical LIMIT ?'
        params = [value for pattern in patterns for value in (pattern, *args)]
    else:
        # A small list can be sparse in the global address index.
        # A late batch should visit only its new membership rowids.
        source = 'membership m' if rowid_window is None else 'membership m NOT INDEXED'
        query = (f'SELECT m.endpoint_id FROM {source} CROSS JOIN endpoints e ON e.id=m.endpoint_id '
                 f'WHERE {scope}')
        if patterns:
            query += ' AND (' + ' OR '.join(['e.canonical GLOB ?'] * len(patterns)) + ')'
        query += ' ORDER BY e.canonical LIMIT ?'
        params = [*args, *patterns]
    return query, (*params, maximum)


#: One page of the scope, as an ordered range over the address index with
#: membership as a test — see :func:`candidate_pages` for why it is not a join.
_CANDIDATE_PAGE_SQL = (
    'SELECT e.canonical FROM endpoints e WHERE e.canonical > ? '
    'AND EXISTS (SELECT 1 FROM membership m WHERE m.endpoint_id = e.id AND m.collection_id = ?) '
    'ORDER BY e.canonical LIMIT ?')


def _candidate_batches(conn, collection_id, page, *, job_window=None):
    """Use a membership lookup for a small collection and keyset pages for a large one."""
    if page == 0:
        return
    if job_window:
        # Recheck current membership before sending even a frozen item.
        # Start from the short job queue rather than walking every endpoint.
        sql, params = job_window
        query = (f"SELECT DISTINCT e.canonical FROM ({sql}) j CROSS JOIN endpoints e ON e.id=j.endpoint_id "
                 "WHERE e.canonical>? AND EXISTS (SELECT 1 FROM membership m "
                 "WHERE m.endpoint_id=e.id AND m.collection_id=?) ORDER BY e.canonical LIMIT ?")
    else:
        # A collection just over one page should not have to walk an
        # unrelated catalogue. Limit the membership sort to two pages.
        probe = 'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?'
        by_address = page > 0 and conn.execute(probe, (collection_id, page)).fetchone() is not None
        if by_address and not conn.execute(probe, (collection_id, 2 * page)).fetchone():
            # On dense catalogues the canonical index is already ordered.
            by_address = not conn.execute('SELECT 1 FROM endpoints LIMIT 1 OFFSET ?', (4 * page,)).fetchone()
        params = ()
        query = _CANDIDATE_PAGE_SQL if by_address else (
            "SELECT e.canonical FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id "
            "WHERE e.canonical>? AND m.collection_id=? ORDER BY e.canonical LIMIT ?")
    # Sorting every remaining membership again per page is costly on a
    # large list. Save the cursor before the caller can reorder the batch.
    last = ''
    while True:
        rows = [address for (address,) in conn.execute(query, (*params, last, collection_id, page))]
        if not rows:
            return
        last = rows[-1]
        final = len(rows) < page
        yield rows
        if final:
            return


def candidate_pages(conn, collection_id, *, page=CANDIDATE_PAGE):
    """Yield the selected collection in canonical address order."""
    from ..checks.engine import _candidate_batches

    for batch in _candidate_batches(conn, collection_id, page):
        yield from batch


def adopt_legacy_membership(db, plan):
    """Re-state membership a flat run wrote under the hash under the catalog id.

    Additive and idempotent by construction: an ``INSERT OR IGNORE`` for the
    membership pair and an ``UPDATE ... WHERE source IS NULL`` for the metadata
    the hash run left pointing at itself.  Running it twice, or on a database
    that never had a flat run, changes nothing.
    """
    from ..checks.engine import source_key, upsert_endpoint

    legacy_specs = getattr(plan, 'legacy_specs', None) or ()
    if not legacy_specs:
        return 0
    moved = 0
    for spec in legacy_specs:
        old_id = source_key(spec)
        if old_id == plan.source_id:
            continue
        try:
            rows = [row[0] for row in
                    db.execute('SELECT proxy FROM candidate_seen WHERE source=?', (old_id,))]
        except sqlite3.Error:
            continue
        if not rows:
            continue
        moved += len(rows)
        for proxy in rows:
            endpoint = db.execute('SELECT id FROM endpoints WHERE canonical=?', (proxy,)).fetchone()
            endpoint_id = endpoint[0] if endpoint is not None else upsert_endpoint(db, proxy)
            db.execute('INSERT OR IGNORE INTO candidate_seen(proxy, source, endpoint_id) VALUES (?,?,?)',
                       (proxy, plan.source_id, endpoint_id))
        db.execute('UPDATE candidate_meta SET source=? WHERE source=?', (plan.source_id, old_id))
    if moved:
        db.execute('INSERT OR REPLACE INTO source_identity(source_id, family_id, publisher_id, metadata_json)'
                   ' VALUES (?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET'
                   ' family_id=excluded.family_id, publisher_id=excluded.publisher_id',
                   (plan.source_id, plan.family_id, plan.publisher_id, json.dumps(plan.identity, sort_keys=True)))
    return moved


def _write_local_candidates(db, batch, collection_id, origin, stamp, meta_has_source, *,
                            membership_candidates=None, published=None):
    """Write local files in small SQL statements, preserving first-seen metadata."""
    size = min(256, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // 5)
    if size < 1:
        raise sqlite3.OperationalError('SQLite variable limit too small')
    pending = iter(batch.items())
    added = 0
    while group := list(islice(pending, size)):
        pairs, members, links = [], [], []
        for proxy, (endpoint, first, last) in group:
            first = stamp if first is None else first
            links.extend((collection_id, endpoint, origin, first, stamp if last is None else last))
            if published and proxy in published:
                # Another reviewed file in this run already wrote all the
                # local records. Only the time of this sighting changes.
                continue
            pairs.extend((proxy, endpoint))
            # A membership verified in this transaction need not be
            # inserted again. A manual member can still lack all the
            # local source records, so keep the other writes independent.
            if membership_candidates is None or endpoint in membership_candidates:
                members.extend((collection_id, endpoint, first, origin))

        def marks(pattern, rows=len(pairs) // 2):
            return ','.join([pattern] * rows)

        if pairs:
            addresses = marks('(?,?)')
            db.execute('INSERT OR IGNORE INTO endpoints(canonical,id) VALUES ' + addresses, pairs)
            db.execute('INSERT OR IGNORE INTO candidates(proxy,endpoint_id) VALUES ' + addresses, pairs)
        if members:
            members_added = db.execute(
                'INSERT OR IGNORE INTO membership(collection_id,endpoint_id,added_at,origin) VALUES '
                + marks('(?,?,?,?)', len(members) // 4), members)
            added += members_added.rowcount
        if pairs:
            db.execute('INSERT OR IGNORE INTO candidate_seen(proxy,endpoint_id,source) VALUES '
                       + marks("(?,?,'local')"), pairs)
        db.execute('INSERT INTO membership_source(collection_id,endpoint_id,source_id,origin,added_at,last_seen_at) '
                   'VALUES ' + marks("(?,?,'local',?,?,?)", len(group)) +
                   ' ON CONFLICT(collection_id,endpoint_id,source_id) DO UPDATE SET last_seen_at=excluded.last_seen_at',
                   links)
        if pairs and meta_has_source:
            db.execute('INSERT INTO candidate_meta(proxy,country,source) VALUES ' + marks("(?,NULL,'local')") +
                       ' ON CONFLICT(proxy) DO UPDATE SET source=excluded.source WHERE candidate_meta.source IS NULL',
                       pairs[::2])
    return added


def _insert_feed_rows(db, statement, width, rows, conflict=''):
    """Group bound rows within the current collection transaction, in feed order."""
    size = min(256, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // width)
    if not size:
        raise sqlite3.OperationalError('SQLite variable limit too small')
    marks = '(' + ','.join('?' * width) + ')'
    pending = iter(rows)
    written = 0
    while group := list(islice(pending, size)):
        sql = statement + ' VALUES ' + ','.join([marks] * len(group)) + conflict
        written += db.execute(sql, [value for row in group for value in row]).rowcount
    return written
