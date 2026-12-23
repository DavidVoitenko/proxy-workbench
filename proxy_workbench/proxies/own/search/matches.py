"""Read the completed part of a private search in a Desktop or API job snapshot."""
from __future__ import annotations

import heapq
import math
import sqlite3
from dataclasses import replace
from itertools import islice
from os.path import commonprefix

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.results import quick_find


# Later pages are in ascending canonical address order. Once a full
# answer is available, only a reused result can displace an earlier one.
# Require agreement on the job ID in both the payload and the column.
# Start the duplicate check at j instead of trying every quote. Any other
# name ending in job_id also sends the row to the full reader, safely.
_KEEP_POSSIBLY_REUSED = r"""
    AND CASE WHEN r.job_id = ? AND typeof(r.payload)='text'
                  AND r.payload NOT GLOB '*\*' AND r.payload NOT GLOB '*job_id"*job_id"*'
                  AND json_valid(r.payload)
             THEN json_type(r.payload, '$.job_id') IS NOT 'text'
                  OR json_extract(r.payload, '$.job_id') IS NOT r.job_id
             ELSE 1 END"""


def _country_filter(countries, geo):
    # Legacy values need Python strip/upper and possibly a GeoIP lookup.
    marks = ','.join('?' * len(countries))
    fallback = ' OR c.country IS NULL' if geo else ''
    return f"(c.country NOT GLOB '[A-Z][A-Z]' OR c.country IN ({marks}){fallback})"


def _member_query(conn, job, geo):
    flags = job.scope.filters
    conditions = [quick_find._owned_member_sql(conn)]
    params = [job.collection_id]
    countries = flags['countries']
    if countries:
        conditions.append(_country_filter(countries, geo))
        params.extend(countries)
    protocol = flags['protocol']
    if protocol not in (None, 'all'):
        schemes = [protocol, *(alias for alias, group in engine.PROTOCOL_ALIASES.items() if group == protocol)]
        conditions.append('(' + ' OR '.join('e.canonical GLOB ?' for _ in schemes) + ')')
        params.extend(scheme + '://*' for scheme in schemes)
    return ' AND '.join(conditions), params


def _geo_range(conn, queue, countries):
    # The country index omits every address without a declaration. When
    # the job covers much of the workspace, scan the canonical index
    # first and keep every possible GeoIP match, including gaps. Rowids
    # identify addresses only inside this read transaction.
    if not conn.execute('SELECT 1 FROM candidate_meta LIMIT 1 OFFSET 255').fetchone():
        return None
    total, = conn.execute('SELECT count(*) FROM (SELECT 1 FROM endpoints LIMIT 16385)').fetchone()
    if total > 16384 or not conn.execute(
            "SELECT 1 FROM job_item WHERE job_id=? AND state IN ('done','partial') LIMIT 1 OFFSET ?",
            (queue.id, max(255, total // 2 - 1))).fetchone():
        return None
    rows = conn.execute(f"""SELECT e.rowid FROM endpoints e LEFT JOIN candidate_meta c ON c.proxy=e.canonical
                            WHERE {_country_filter(countries, True)} LIMIT 257""", countries)
    ids = tuple(row[0] for row in rows)
    if len(ids) > 256:
        return None
    where = f"e.rowid IN ({','.join('?' * len(ids))})" if ids else '0'
    return f'endpoints e {_MEMBER_JOINS}', where, ids


def _rare_members(conn, queue, countries, condition, params, geo, *, keyed=False):
    """Reject unrelated job items before visiting addresses and measurements."""
    # The ranked query binds seven extra values (two job IDs, network,
    # measurement key and deadline) in addition to the range and filters.
    available = conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - len(params) - 7
    if len(countries) > available:
        return None
    # A missing index or a wide bucket needs no further queue probe.
    rare = quick_find._rare_country_range(conn, countries, 'c.proxy IS NOT NULL', (), 64)
    if rare is None:
        return None
    source, _, where, values = rare
    if geo:
        # The index is only a cost estimate here, never an exclusion.
        possible = _geo_range(conn, queue, countries)
        if possible is None:
            return None
        source, where, values = possible
        if len(values) > available:
            return None
    elif not keyed and not conn.execute(
            "SELECT 1 FROM job_item WHERE job_id=? AND state IN ('done','partial') LIMIT 1 OFFSET 255",
            (queue.id,)).fetchone():
        return None
    # An empty collection range cannot match even a legacy item. Avoid
    # walking the job for an empty IN list. Otherwise point lookups need
    # the item-key check already made for the canonical prefix.
    bindings = (queue.id, *values, *params)
    scope = f"{where} AND m.collection_id=?"
    if keyed or not conn.execute(f"SELECT 1 FROM {source} WHERE {scope} LIMIT 1", (*values, params[0])).fetchone():
        tables = f'{source} CROSS JOIN job_item j ON j.item_id=e.id AND j.endpoint_id=e.id'
        filters = f"j.job_id=? AND j.state IN ('done','partial') AND {scope} AND {condition}"
        return tables, filters, bindings
    # Legacy queues can have several item IDs for one endpoint. Filter on
    # endpoint_id and keep every original item for observation checks.
    join = 'LEFT' if geo else 'CROSS'
    tables = f"""job_item j CROSS JOIN endpoints e ON e.id=j.endpoint_id
                 {join} JOIN candidate_meta c ON c.proxy=e.canonical"""
    filters = f"""j.job_id=? AND j.state IN ('done','partial') AND j.endpoint_id IN (
                   SELECT e.id FROM {source} WHERE {scope} AND {condition})"""
    return tables, filters, bindings


def _shortlist(conn, queue, bindings, valid_after, poll_at, maximum):
    """Choose an early result join or a bounded list of possible job items."""
    lookup = f"""CROSS JOIN results r ON r.endpoint_id=j.endpoint_id
                 AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
                 AND r.observation_id IS j.observation_id
                 {engine._KEEP_POSSIBLY_FRESH} {quick_find._KEEP_POSSIBLY_PASSING}"""
    key = (queue.profile_id, queue.profile_revision, engine.PUBLIC_ACCESS_ID, valid_after - 1)
    fields = quick_find._latency_fields(poll_at)

    def possible(token, timing, observed):
        return quick_find._latency_bound(token, timing, observed, valid_after, poll_at, maximum) is not None

    # Probe by item ID, independently of both address and insertion order.
    sample = conn.execute(f"""
        SELECT {fields} FROM (SELECT endpoint_id,observation_id FROM job_item
                              WHERE job_id=? AND state IN ('done','partial') ORDER BY item_id LIMIT 16) j
        {lookup}""", (queue.id, *key))
    fresh = kept = 0
    for _, token, timing, observed in sample:
        fresh += 1
        if possible(token, timing, observed):
            kept += 1
            if kept == 4:
                return None
    # Keep the actual observation clock separate from the TTL margin.
    # A future-dated slow row can still invalidate a conditional response.
    if maximum is not None and kept < fresh:
        lookup += _KEEP_POSSIBLY_FAST
        key += (maximum, int(valid_after if poll_at is None else poll_at) - 1)
    if fresh < 6:
        # Ordinary expired payloads can be discarded entirely in SQLite.
        return lookup, '', (*key, *bindings)

    # Near the deadline, or with a latency ceiling, parse the exact JSON
    # tokens first only if most items are likely to be excluded.
    rows = conn.execute(f"""SELECT j.item_id, {fields} FROM job_item j {lookup}
                            WHERE j.job_id=? AND j.state IN ('done','partial')""", (*key, queue.id))
    rows.row_factory = None
    items = (item for item, _, token, timing, observed in rows if possible(token, timing, observed))
    available = min(5000, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - len(bindings))
    selected = tuple(islice(items, max(0, available + 1)))
    if len(selected) > available:
        return None
    tail = f" AND j.item_id IN ({','.join('?' * len(selected))})" if selected else ' AND 0'
    return '', tail, bindings + selected


def _member_rows(conn, queue, condition, params, limit, filled, prefilter=None, countries=(), geo=None):
    """Walk a short canonical prefix first on large, endpoint-keyed queues."""
    columns = 'j.endpoint_id,e.canonical,c.country,j.observation_id'
    filters = f"""
        LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        CROSS JOIN membership m ON m.endpoint_id=j.endpoint_id
        WHERE j.job_id=? AND j.state IN ('done','partial')
          AND m.collection_id=? AND {condition}"""
    order = ' ORDER BY e.canonical'
    bindings = (queue.id, *params)
    tail = ''
    result_join = ''
    edge = None
    large = ((limit <= 64 or prefilter)
             and conn.execute("SELECT 1 FROM job_item WHERE job_id=? AND state IN ('done','partial') "
                              "LIMIT 1 OFFSET 255", (queue.id,)).fetchone())
    plan = _shortlist(conn, queue, bindings, *prefilter) if large and prefilter else None
    if plan is not None:
        result_join, tail, bindings = plan
    # A legacy item can refer to an endpoint by a different key. In that
    # case a point lookup on the primary key could miss an observation.
    elif (limit <= 64 and large
            and not conn.execute("SELECT 1 FROM job_item WHERE job_id=? AND item_id IS NOT endpoint_id "
                                 "LIMIT 1", (queue.id,)).fetchone()):
        protocol = queue.scope.filters['protocol']
        prefix = '' if protocol in (None, 'all') else commonprefix(quick_find._protocol_prefixes(protocol))
        # The upper bound must apply before the job join. Otherwise a handful
        # of matching rows can cause a walk through every other collection.
        edge = conn.execute('SELECT canonical FROM endpoints WHERE canonical>=? '
                            'ORDER BY canonical LIMIT 1 OFFSET 127', (prefix,)).fetchone()
        if edge:
            first = (f'SELECT {columns} FROM endpoints e CROSS JOIN job_item j ON j.item_id=e.id '
                     f'{filters} AND e.canonical>=? AND e.canonical<=?{order}')
            yield from conn.execute(first, (*bindings, prefix, edge[0]))
            # Non-matching schemes below prefix were excluded by condition.
            tail = ' AND e.canonical>?'
            bindings += (edge[0],)
    # Keep the early exit for a reused prefix. Only probe the country
    # index if more addresses are needed and no result shortlist won.
    if countries and plan is None and (large or limit > 64):
        rare = _rare_members(conn, queue, countries, condition, params, geo, keyed=bool(edge))
        if rare is not None:
            tables, predicate, values = rare
            if edge:
                values += (edge[0],)
            yield from conn.execute(f'SELECT {columns} FROM {tables} WHERE {predicate}{tail}{order}', values)
            return
    # A sparse queue, a legacy database or a shortfall uses job order for
    # the remaining lookups. Sort only identities and codes, never payloads.
    if tail and filled():
        # The prefix supplied enough direct matches. Reject proven direct
        # rows before the address, country and access lookups and the sort.
        # Every survivor still passes normal observation and admission checks.
        lookup = f"""CROSS JOIN results r ON r.endpoint_id=j.endpoint_id
                     AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
                     AND r.observation_id IS j.observation_id {_KEEP_POSSIBLY_REUSED}"""
        key = (queue.profile_id, queue.profile_revision, engine.PUBLIC_ACCESS_ID, queue.id)
        # Sample in endpoint ID order, independent of the address prefix.
        # When many results could be reused, ordinary paging can stop early
        # without first inspecting every payload in the job.
        sample = f"""SELECT 1 FROM (SELECT endpoint_id, observation_id, state FROM job_item
                                   WHERE job_id=? ORDER BY item_id LIMIT 32) j
                     {lookup} WHERE j.state IN ('done','partial') LIMIT 1 OFFSET 7"""
        if not conn.execute(sample, (queue.id, *key)).fetchone():
            result_join = lookup
            bindings = (*key, *bindings)
    rest = (f'SELECT {columns} FROM job_item j {result_join} CROSS JOIN endpoints e ON e.id=j.endpoint_id '
            f'{filters}{tail}{order}')
    cursor = conn.execute(rest, bindings)
    cursor.row_factory = None
    yield from cursor


def _windows(conn, job, geo, now, filled, rows, current, *, first=64, maximum=None, poll_at=None):
    flags = job.scope.filters
    key = (job.profile_id, job.profile_revision, engine.PUBLIC_ACCESS_ID)
    verdict = ''
    deadline = ()
    fields = None
    # Only current schemas have exactly one measurement per endpoint and key.
    # Older schemas need the usual full recency comparison across jobs.
    if current:
        verdict = engine._KEEP_POSSIBLY_FRESH + quick_find._KEEP_POSSIBLY_PASSING
        deadline = (now - 1,)
        if maximum is not None and sqlite3.sqlite_version_info >= (3, 38):
            fields = quick_find._latency_fields(poll_at)
    previous = None
    # Try only the requested number of addresses first. Once they fill
    # the answer, later pages need only consider potentially reused rows.
    # Split only the first block so we still finish the 128-address
    # prefix before asking _member_rows to scan the rest of the queue.
    split = iter((first, 64 - first)) if first < 64 else iter(())
    while page := list(islice(rows, next(split, 64))):
        # Check observations after sorting so a short reply need not inspect
        # any payloads beyond the last requested block.
        marks = ','.join(['(?,?)'] * len(page))
        bindings = [value for endpoint, _, _, obs in page for value in (endpoint, obs)]
        only_reused = bool(verdict) and filled()
        restriction = _KEEP_POSSIBLY_REUSED if only_reused else ''
        job_filter = (job.id,) if only_reused else ()
        page_sql = f'WITH page(endpoint,obs) AS (VALUES {marks})'
        where = f"""r.endpoint_id=p.endpoint
            AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
            AND r.observation_id IS p.obs {restriction} {verdict}"""
        params = (*bindings, *key, *job_filter, *deadline)
        if fields:
            # Filter within the same address window. A hint can rule out
            # a row, never admit it or change the reused-first order.
            valid = conn.execute(f"""{page_sql} SELECT {fields} FROM page p
                                     CROSS JOIN results r WHERE {where}""", params)
            valid.row_factory = None
            ids = {endpoint for endpoint, token, timing, observed in valid
                   if quick_find._latency_bound(token, timing, observed, now, poll_at, maximum) is not None}
            # A whole page of fast or ambiguous results suggests that
            # extracting hints only adds work for this queue.
            if len(ids) == 64:
                fields = None
        else:
            valid = conn.execute(f"""{page_sql} SELECT p.endpoint FROM page p
                                     WHERE EXISTS (SELECT 1 FROM results r WHERE {where})""", params)
            ids = {row[0] for row in valid}
        selected, endpoints = {}, []
        for endpoint, address, declared, _ in page:
            # Several legacy job items can refer to the same endpoint.
            if endpoint == previous or endpoint not in ids:
                continue
            previous = endpoint
            eligible, country = quick_find._eligible_member(
                endpoint, address, declared, flags['protocol'], flags['countries'], geo)
            if eligible:
                selected[address] = country
                endpoints.append(endpoint)
        if endpoints:
            yield selected, (','.join('?' * len(endpoints)), endpoints)


def _legacy_selection(wb, queue, identity, policy, now, selected, window):
    # An old results key permits several observations for the same endpoint.
    # Existence of a matching older observation cannot authorize a newer one
    # from another job. Verify the same recency winner the reader will admit.
    latest = engine._scoped_measurements(wb.conn, identity.profile_id, identity, engine.PUBLIC_ACCESS, policy,
                                         frozen=selected, compact=True, window=window, fresh_at=now)
    bindings = [(endpoint, observation, address) for address, _, endpoint, observation in latest]
    if not bindings:
        return {}
    marks = ','.join(['(?,?,?)'] * len(bindings))
    rows = wb.conn.execute(f"""
        WITH latest(endpoint,obs,address) AS (VALUES {marks})
        SELECT address FROM latest l JOIN job_item j ON j.endpoint_id=l.endpoint
        WHERE j.job_id=? AND j.state IN ('done','partial') AND j.observation_id IS l.obs""",
        (*[value for row in bindings for value in row], queue.id))
    return {address: selected[address] for address, in rows}


def order(sort):
    if sort == 'latency':
        return lambda item: (item.get('latency_ms', math.inf), not item['reused'], item['proxy'])
    return lambda item: (not item['reused'], item['proxy'])


_MEMBER_JOINS = """LEFT JOIN candidate_meta c ON c.proxy=e.canonical
                   CROSS JOIN membership m ON m.endpoint_id=e.id"""


# Only plain positive JSON numbers can pass both integer-part tests.
# For decimals, rounding can reach the next integer, never cross it.
# Leave exponents, escapes, duplicate keys and the current second to the
# exact token reader. A future observation can invalidate a poll even if slow.
_KEEP_POSSIBLY_FAST = r"""
    AND CASE WHEN typeof(r.payload)='text' AND json_valid(r.payload)
                  AND r.payload NOT GLOB '*\*'
                  AND r.payload NOT GLOB '*latency_ms"*latency_ms"*'
                  AND r.payload NOT GLOB '*checked_at"*checked_at"*'
                  AND CAST(r.payload -> '$.latency_ms' AS INTEGER) > ?
                  AND (r.payload -> '$.latency_ms') NOT GLOB '*[eE]*'
                  AND CAST(r.payload -> '$.checked_at' AS INTEGER) BETWEEN 1 AND ?
                  AND (r.payload -> '$.checked_at') NOT GLOB '*[eE]*'
             THEN 0 ELSE 1 END"""


def _rank_reserve(limit):
    return max(256, 2 * limit)


def _filtered_hints(conn, source, values, key, queue_id, maximum, now, poll_at, limit):
    """Read tie keys only for bounded batches that survived the ceiling."""
    rows = conn.execute(f"SELECT r.endpoint_id {source} {_KEEP_POSSIBLY_FAST}", (*values, maximum, int(now) - 1))
    rows.row_factory = None
    size = min(2 * _rank_reserve(limit), conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - len(key) - 1)
    ids = (endpoint for endpoint, in rows if isinstance(endpoint, str))
    page = tuple(islice(ids, size))
    # A short first batch never reaches compaction. Admission can
    # settle every tie without a job or address hint in that case.
    if len(page) < size:
        fields = f"'',NULL,{quick_find._latency_fields(poll_at)},0,1"
        binds = key
    else:
        fields = f"""CAST(r.proxy AS BLOB),NULL,{quick_find._latency_fields(poll_at, extra_keys=('job_id',))},
                     CASE WHEN json_valid(r.payload) THEN (r.payload -> '$.job_id') IS json_quote(?) END,1"""
        binds = (queue_id, *key)
    # The current results key identifies exactly the observation matched
    # by the job join above for the duration of this read transaction.
    while page:
        hints = conn.execute(f"""SELECT {fields} FROM results r
                                 WHERE r.profile_id=? AND r.profile_revision=? AND r.access_id=?
                                   AND r.access_revision=1 AND r.endpoint_id IN ({','.join('?' * len(page))})""",
                             (*binds, *page))
        hints.row_factory = None
        yield from hints
        page = tuple(islice(ids, size))


def _ranked_queue(conn, queue, condition, params, identity, now, poll, maximum, valid_after, limit, rare=None):
    """Keep a bounded prefix of likely winners and a lower bound on the rest."""
    poll_at = now if poll is not None else None
    # Compare the payload, as in _matches. An absent job_id means reused.
    fields = quick_find._latency_fields(poll_at, extra_keys=('job_id',))
    # When few items are still owned or in the requested country, filter
    # those first. The sample only chooses when to check membership.
    endpoints_sql = 'CROSS JOIN endpoints e ON e.id=j.endpoint_id'
    members_sql = f'{endpoints_sql} {_MEMBER_JOINS}'
    results_sql = 'CROSS JOIN results r ON r.endpoint_id=j.endpoint_id'
    if rare is not None:
        dense = False
        tables, filters, bindings = rare
    else:
        # Dense queues can defer even the endpoint lookup. The full reader
        # requires r.proxy=e.canonical, so a mismatched hint can never win.
        dense = conn.execute(f"""SELECT 1 FROM (SELECT endpoint_id FROM job_item
                                 WHERE job_id=? AND state IN ('done','partial') LIMIT 16) j
                                 {members_sql} WHERE m.collection_id=? AND {condition}
                                 LIMIT 1 OFFSET 11""", (queue.id, *params)).fetchone()
        tables = 'job_item j'
        filters = "j.job_id=? AND j.state IN ('done','partial')"
        bindings = (queue.id,)
        if not dense:
            tables += f' {members_sql}'
            filters += f' AND m.collection_id=? AND {condition}'
            bindings += tuple(params)
    address_fields = 'CAST(r.proxy AS BLOB),NULL' if dense else 'e.canonical,c.country'
    source = f"""FROM {tables} {results_sql}
        WHERE {filters}
          AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
          AND r.observation_id IS j.observation_id
          {engine._KEEP_POSSIBLY_FRESH} {quick_find._KEEP_POSSIBLY_PASSING}"""
    key = (identity.profile_id, identity.profile_revision, engine.PUBLIC_ACCESS_ID)
    values = (*bindings, *key, valid_after - 1)
    network = "CASE WHEN json_valid(r.payload) THEN json_extract(r.payload,'$.network_id') IS ? END"
    if dense:
        # Network agreement only guides the choice of reader. Check it on
        # the sample, leaving the remaining payloads to the admission step.
        sample = conn.execute(f"SELECT {fields},{network} {source} LIMIT 32",
                              (identity.network_id, *values)).fetchall()
        if len(sample) < 32:
            # The probe exhausted the join. As in _filtered_hints, this
            # prefix cannot reach compaction. Leave all ties to admission.
            hints = (('', None, endpoint, token, timing, observed, False, same)
                     for endpoint, token, timing, observed, same in sample)
            return _rank_hints(hints, dense, valid_after, poll_at, maximum, limit)
        if not any(row[-1] for row in sample):
            return None
        latencies = [quick_find._latency_hint(timing)
                     for _, token, timing, _, same in sample if token and same]
        if maximum is not None and sum(value is not None and value > maximum for value in latencies) >= 16:
            rows = _filtered_hints(conn, source, values, key, queue.id, maximum, now, poll_at, limit)
            return _rank_hints(rows, dense, valid_after, poll_at, maximum, limit)
        if len(set(latencies)) >= 16:
            # Distinct timings usually leave few ties.
            # Use the best possible tie key (reused, empty address) until
            # admission. Every equal latency must then be read before output.
            timings = conn.execute(f"SELECT '',NULL,{quick_find._latency_fields(poll_at)},0,1 {source}", values)
            timings.row_factory = None
            hints = _rank_hints(timings, dense, valid_after, poll_at, maximum, limit, deferred=True)
            timings.close()
            if hints is not None:
                return hints
        network = '1'
    else:
        values = (identity.network_id, *values)
    rows = conn.execute(f"""
        SELECT {address_fields},{fields},
               CASE WHEN json_valid(r.payload) THEN (r.payload -> '$.job_id') IS json_quote(?) END,
               {network} {source}""", (queue.id, *values))
    rows.row_factory = None
    return _rank_hints(rows, dense, valid_after, poll_at, maximum, limit)


def _rank_hints(rows, dense, valid_after, poll_at, maximum, limit, *, deferred=False):
    members = {}
    ranked = []
    useful = False
    reserve = _rank_reserve(limit)
    cutoff = None
    for address, declared, endpoint, token, timing, observed, direct, same_network in rows:
        # Multiple legacy items may refer to one endpoint, but the current
        # results key guarantees a single matching observation.
        if endpoint in members or not isinstance(endpoint, str):
            continue
        bound = quick_find._latency_bound(token, timing, observed, valid_after, poll_at, maximum)
        if bound is None:
            useful = True
            continue
        if dense and isinstance(address, bytes):
            # Read as bytes so a corrupt result address cannot abort the
            # scan. Invalid UTF-8 cannot match a valid canonical address.
            try:
                address = address.decode('utf-8')
            except UnicodeDecodeError:
                continue
        if not isinstance(address, str):
            continue
        hint = (bound[0], bool(direct), address, endpoint)
        if cutoff is not None and hint >= cutoff:
            continue
        members[endpoint] = None if dense else (address, declared)
        ranked.append(hint)
        if len(ranked) == 2 * reserve:
            # Compact in batches. The cutoff can only improve, so a later
            # duplicate of a discarded endpoint cannot re-enter the prefix.
            ranked.sort()
            cutoff = ranked[reserve]
            # A timing-only prefix cannot settle a tie at the requested
            # boundary. Stop immediately, before scanning the remaining
            # measurements without the ordering keys they may need.
            if deferred and ranked[limit - 1][0] == cutoff[0]:
                return None
            del ranked[reserve:]
            members = {row[-1]: members[row[-1]] for row in ranked}
        # A whole page of ambiguous payloads or a changed network
        # makes a second scan wasteful. This probe only chooses the
        # reader. It can never authorize or exclude an observation.
        useful = useful or (same_network and bound[0] >= 0)
        if len(ranked) == 32 and not useful:
            return None
    ranked.sort()
    return (None if dense else members), ranked, cutoff


def _ranked_members(conn, ids, condition, params):
    """Check each possible winner in the same snapshot as the timing hints."""
    capacity = conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - len(params)
    page = {}
    for start in range(0, len(ids), capacity):
        chunk = ids[start:start + capacity]
        rows = conn.execute(f"""
            SELECT e.id,e.canonical,c.country FROM endpoints e {_MEMBER_JOINS}
            WHERE e.id IN ({','.join('?' * len(chunk))}) AND m.collection_id=? AND {condition}""", (*chunk, *params))
        for endpoint, address, country in rows:
            page[endpoint] = address, country
    return page


def _short_pages(conn, queues, condition, params, identity, valid_after, poll_at, maximum):
    """Check finished observations across small queues before opening admission windows."""
    # Unlike a single large queue, an approved chain may have one goal per
    # address. Keep the queue boundaries even when the join is shared.
    size = min(64, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - len(params) - 4)
    queues = iter(queues)
    fields = quick_find._latency_fields(poll_at)
    key = (identity.profile_id, identity.profile_revision, engine.PUBLIC_ACCESS_ID, valid_after - 1)
    while block := list(islice(queues, max(1, size))):
        if len(block) == 1:
            yield block[0], None
            continue
        ids = tuple(queue.id for queue in block)
        rows = conn.execute(f"""
            SELECT j.job_id,e.canonical,c.country,{fields}
            FROM job_item j CROSS JOIN results r ON r.endpoint_id=j.endpoint_id
            CROSS JOIN endpoints e ON e.id=j.endpoint_id {_MEMBER_JOINS}
            WHERE j.job_id IN ({','.join('?' * len(ids))}) AND j.state IN ('done','partial')
              AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
              AND r.observation_id IS j.observation_id
              {engine._KEEP_POSSIBLY_FRESH} {quick_find._KEEP_POSSIBLY_PASSING}
              AND m.collection_id=? AND {condition}""", (*ids, *key, *params))
        rows.row_factory = None
        pages = {job_id: {} for job_id in ids}
        counts = dict.fromkeys(ids, 0)
        for job_id, address, declared, endpoint, token, timing, observed in rows:
            # Legacy item keys may repeat an endpoint or exceed the saved
            # cap. Hand an oversized block back to normal streaming/ranking.
            counts[job_id] += 1
            if counts[job_id] == 32:
                rows.close()
                pages.clear()
                break
            if quick_find._latency_bound(token, timing, observed, valid_after, poll_at, maximum) is not None:
                pages[job_id][endpoint] = address, declared
        for queue in block:
            yield queue, pages.get(queue.id)


def result_scope(job, config):
    return core.Scope(job.collection_id, job.profile_id, job.profile_revision, engine.snapshot_network(config))


def accepted(wb, job, queues, config, minimum, now, geo, want, *, poll=None, sort=None, max_latency_ms=None,
             min_valid_seconds=0, ratings=None):
    """Share only request-local policy and schema checks across verified queues."""
    identity = result_scope(job, config)
    policy, denylist = quick_find._policy(wb, config, minimum)
    current = tuple(db.primary_key(wb.conn, 'results')) == db.RESULTS_KEY
    # Stable validators already include the measurement margin as an absolute
    # cutoff. Subtracting it from the independent rating window would age it twice.
    margin = min_valid_seconds if ratings is None else 0
    if poll is not None and poll.unchanged(wb, identity, policy, minimum, geo, denylist, margin,
                                           current=current):
        return None
    condition, params = _member_query(wb.conn, job, geo)
    countries = job.scope.filters['countries']
    # The cutoff affects only expiry. Future observations and access policy
    # are evaluated against the actual snapshot time, not the requested TTL.
    valid_after = now + min_valid_seconds
    fastest = sort == 'latency'
    timing = fastest or max_latency_ms is not None

    # A shared projection omits the lifetime evidence needed for a rating.
    admissions = getattr(poll, 'admissions', None) if current and ratings is None else None
    if admissions is not None and denylist is not None:
        # Only the built-in empty list has a provably inert callback. A
        # local rule file can change between jobs without a database commit.
        if type(denylist) is engine.Denylist and not denylist.rules and policy.deny_match == denylist.match:
            policy = replace(policy, deny_match=None)
        else:
            admissions = None

    def matches(queue, selected, window):
        rows = quick_find._matches(wb, identity, selected, policy, denylist, minimum, now, window, queue.id,
                                   poll=poll, include_latency=timing, admissions=admissions, ratings=ratings)
        if ratings is not None:
            # One bounded page of admitted winners. Rate before counting,
            # truncating or deciding a latency shortlist is sufficient.
            rows = list(rows)
            stable = ratings.select(window[1])
            rows = [row for row in rows if db.endpoint_id(row['proxy']) in stable]
            stable.clear()
        for row in rows:
            if row['valid_until'] <= valid_after:
                continue
            if max_latency_ms is None or row.get('latency_ms', math.inf) <= max_latency_ms:
                yield row

    def page_matches(queue, page, ids):
        selected, endpoints = {}, []
        for endpoint in ids:
            if endpoint not in page:
                continue
            address, declared = page[endpoint]
            eligible, country = quick_find._eligible_member(
                endpoint, address, declared, queue.scope.filters['protocol'], countries, geo)
            if eligible:
                selected[address] = country
                endpoints.append(endpoint)
        return matches(queue, selected, (','.join('?' * len(endpoints)), endpoints))

    def ranked_matches(queue, limit, members, ranked):
        def read(ids, cutoff):
            page = members if members is not None else _ranked_members(wb.conn, ids, condition, params)
            return page_matches(queue, page, ids)

        ordered = quick_find._ordered_matches(members, ranked, read, limit, order(sort))
        yield from islice(ordered, limit)

    def admitted(queue, limit):
        count = reused = 0

        # A faster observation may appear anywhere, even after a full
        # page of reused addresses. The default order can still stop early.
        def filled():
            return current and not fastest and count >= limit

        prefilter = None
        if current and not fastest and sqlite3.sqlite_version_info >= (3, 38):
            prefilter = (valid_after, now if poll is not None else None, max_latency_ms)
        rows = _member_rows(wb.conn, queue, condition, params, limit, filled, prefilter, countries, geo)
        for selected, window in _windows(wb.conn, queue, geo, valid_after, filled, rows, current,
                                         first=limit if current and not fastest else 64,
                                         maximum=None if fastest else max_latency_ms,
                                         poll_at=now if poll is not None else None):
            if (timing or min_valid_seconds or ratings is not None) and not current:
                selected = _legacy_selection(wb, queue, identity, policy, now, selected, window)
            for row in matches(queue, selected, window):
                count += 1
                reused += row['reused']
                yield row
            # Reused results come first. Always complete the last address
            # window because measurements within it arrive by endpoint ID.
            if not fastest and reused >= limit:
                break

    def iterate():
        cap = job.scope.budgets.get('max_items')
        if current and sqlite3.sqlite_version_info >= (3, 38) and type(cap) is int and 0 < cap < 32:
            pages = _short_pages(wb.conn, queues, condition, params, identity, valid_after,
                                 now if poll is not None else None, max_latency_ms)
        else:
            pages = ((queue, None) for queue in queues)
        for queue, page in pages:
            limit = queue.scope.filters['want']
            if page is not None:
                if page:
                    rows = page_matches(queue, page, page)
                    yield from heapq.nsmallest(min(want, limit), rows, key=order(sort))
                continue
            if (fastest and current and sqlite3.sqlite_version_info >= (3, 38)
                    and wb.conn.execute("SELECT 1 FROM job_item WHERE job_id=? AND state IN ('done','partial') "
                                        "LIMIT 1 OFFSET ?", (queue.id, max(32, 2 * limit) - 1)).fetchone()):
                target = min(want, limit)
                rare = _rare_members(wb.conn, queue, countries, condition, params, geo) if countries else None
                hints = _ranked_queue(wb.conn, queue, condition, params, identity, now, poll, max_latency_ms,
                                      valid_after, target, rare)
                if hints is not None:
                    members, ranked, cutoff = hints
                    page = list(ranked_matches(queue, target, members, ranked))
                    # Admission can reject a fast hint or move an ambiguous
                    # one later. Publish only a proven prefix. Otherwise the
                    # ordinary streaming reader resolves the entire snapshot.
                    if cutoff is None or (len(page) == target and order(sort)(page[-1]) <= cutoff[:-1]):
                        yield from page
                        continue
            rows = admitted(queue, limit)
            # A successor may have been approved only for the remaining shortfall.
            # Applying the global limit already covers all full-size queues.
            if limit < want:
                rows = heapq.nsmallest(limit, rows, key=order(sort))
            yield from rows

    return iterate()
