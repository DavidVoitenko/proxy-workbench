"""Read the completed part of a private search in a Desktop or API job snapshot."""
from __future__ import annotations

import heapq
import math
import sqlite3
from itertools import islice
from os.path import commonprefix

from . import core, db, proxytool as engine, quick_find


# Only an unambiguous top-level JSON false proves a failed check. SQLite
# finds the first duplicate key, Python keeps the last. Leave duplicates,
# escaped keys, missing verdicts and malformed payloads to the usual reader.
_KEEP_POSSIBLY_PASSING = """
    AND CASE WHEN instr(r.payload, 'false') AND json_valid(r.payload)
                  AND instr(r.payload, char(92)) = 0
                  AND instr(substr(r.payload, instr(r.payload, '"check_passed"') + 1), '"check_passed"') = 0
             THEN json_type(r.payload, '$.check_passed') IS NOT 'false'
             ELSE 1 END"""


# Later pages are in ascending canonical address order. Once a full
# answer is available, only a reused result can displace an earlier one.
# Require agreement on the job ID in both the payload and the column.
_KEEP_POSSIBLY_REUSED = """
    AND CASE WHEN r.job_id = ? AND instr(r.payload, char(92)) = 0
                  AND instr(substr(r.payload, instr(r.payload, '"job_id"') + 1), '"job_id"') = 0
                  AND json_valid(r.payload)
             THEN json_type(r.payload, '$.job_id') IS NOT 'text'
                  OR json_extract(r.payload, '$.job_id') IS NOT r.job_id
             ELSE 1 END"""


def _member_query(conn, job, geo):
    flags = job.scope.filters
    conditions = [quick_find._owned_member_sql(conn)]
    params = [job.collection_id]
    countries = flags['countries']
    if countries:
        # Legacy values need Python strip/upper and possibly a GeoIP lookup.
        marks = ','.join('?' * len(countries))
        fallback = ' OR c.country IS NULL' if geo else ''
        conditions.append(f"(c.country NOT GLOB '[A-Z][A-Z]' OR c.country IN ({marks}){fallback})")
        params.extend(countries)
    protocol = flags['protocol']
    if protocol not in (None, 'all'):
        schemes = [protocol, *(alias for alias, group in engine.PROTOCOL_ALIASES.items() if group == protocol)]
        conditions.append('(' + ' OR '.join('e.canonical GLOB ?' for _ in schemes) + ')')
        params.extend(scheme + '://*' for scheme in schemes)
    return ' AND '.join(conditions), params


def _member_rows(conn, queue, condition, params, limit):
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
    # A legacy item can refer to an endpoint by a different key. In that
    # case a point lookup on the primary key could miss an observation.
    if (limit <= 64
            and conn.execute("SELECT 1 FROM job_item WHERE job_id=? AND state IN ('done','partial') "
                             "LIMIT 1 OFFSET 255", (queue.id,)).fetchone()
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
    # A sparse queue, a legacy database or a shortfall uses job order for
    # the remaining lookups. Sort only identities and codes, never payloads.
    rest = (f'SELECT {columns} FROM job_item j CROSS JOIN endpoints e ON e.id=j.endpoint_id '
            f'{filters}{tail}{order}')
    cursor = conn.execute(rest, bindings)
    cursor.row_factory = None
    yield from cursor


def _windows(conn, job, geo, now, filled, rows, current, *, maximum=None, poll_at=None):
    flags = job.scope.filters
    key = (job.profile_id, job.profile_revision, engine.PUBLIC_ACCESS_ID)
    verdict = ''
    deadline = ()
    fields = None
    # Only current schemas have exactly one measurement per endpoint and key.
    # Older schemas need the usual full recency comparison across jobs.
    if current:
        verdict = engine._KEEP_POSSIBLY_FRESH + _KEEP_POSSIBLY_PASSING
        deadline = (now - 1,)
        if maximum is not None and sqlite3.sqlite_version_info >= (3, 38):
            fields = quick_find._latency_fields(poll_at)
    previous = None
    while page := list(islice(rows, 64)):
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
            if len(ids) == len(page):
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


def _ranked_queue(conn, queue, condition, params, identity, now, poll, maximum):
    """Bind each hint to the finished item's own current measurement."""
    poll_at = now if poll is not None else None
    # Compare the payload, as in _matches. An absent job_id means reused.
    fields = quick_find._latency_fields(poll_at, extra_keys=('job_id',))
    rows = conn.execute(f"""
        SELECT e.canonical,c.country,{fields},
               CASE WHEN json_valid(r.payload) THEN (r.payload -> '$.job_id') IS json_quote(j.job_id) END,
               CASE WHEN json_valid(r.payload) THEN json_extract(r.payload,'$.network_id') IS ? END
        FROM job_item j CROSS JOIN endpoints e ON e.id=j.endpoint_id
        LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        CROSS JOIN membership m ON m.endpoint_id=j.endpoint_id
        CROSS JOIN results r ON r.endpoint_id=j.endpoint_id
        WHERE j.job_id=? AND j.state IN ('done','partial')
          AND m.collection_id=? AND {condition}
          AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1
          AND r.observation_id IS j.observation_id
          {engine._KEEP_POSSIBLY_FRESH} {_KEEP_POSSIBLY_PASSING}""",
        (identity.network_id, queue.id, *params, identity.profile_id, identity.profile_revision,
         engine.PUBLIC_ACCESS_ID, now - 1))
    rows.row_factory = None
    members = {}
    ranked = []
    useful = False
    for address, declared, endpoint, token, timing, observed, direct, same_network in rows:
        # Multiple legacy items may refer to one endpoint, but the current
        # results key guarantees a single matching observation.
        if endpoint in members:
            continue
        bound = quick_find._latency_bound(token, timing, observed, now, poll_at, maximum)
        if bound is None:
            useful = True
            continue
        members[endpoint] = address, declared
        ranked.append((bound[0], bool(direct), address, endpoint))
        # A whole page of ambiguous payloads or a changed network
        # makes a second scan wasteful. This probe only chooses the
        # reader. It can never authorize or exclude an observation.
        useful = useful or (same_network and bound[0] >= 0)
        if len(ranked) == 32 and not useful:
            return None
    ranked.sort()
    return members, ranked


def accepted(wb, job, queues, config, minimum, now, geo, want, *, poll=None, sort=None, max_latency_ms=None):
    """Share only request-local policy and schema checks across verified queues."""
    identity = core.Scope(job.collection_id, job.profile_id, job.profile_revision, engine.snapshot_network(config))
    policy, denylist = quick_find._policy(wb, config, minimum)
    current = tuple(db.primary_key(wb.conn, 'results')) == db.RESULTS_KEY
    if poll is not None and poll.unchanged(wb, identity, policy, minimum, geo, denylist, 0, current=current):
        return None
    condition, params = _member_query(wb.conn, job, geo)
    fastest = sort == 'latency'
    timing = fastest or max_latency_ms is not None

    def matches(queue, selected, window):
        for row in quick_find._matches(wb, identity, selected, policy, denylist, minimum, now, window, queue.id,
                                       poll=poll, include_latency=timing):
            if max_latency_ms is None or row.get('latency_ms', math.inf) <= max_latency_ms:
                yield row

    def ranked_matches(queue, limit, members, ranked):
        flags = queue.scope.filters

        def read(ids, cutoff):
            selected, endpoints = {}, []
            for endpoint in ids:
                address, declared = members[endpoint]
                eligible, country = quick_find._eligible_member(
                    endpoint, address, declared, flags['protocol'], flags['countries'], geo)
                if eligible:
                    selected[address] = country
                    endpoints.append(endpoint)
            return matches(queue, selected, (','.join('?' * len(endpoints)), endpoints))

        ordered = quick_find._ordered_matches(members, ranked, read, limit, order(sort))
        yield from islice(ordered, limit)

    def admitted(queue, limit):
        count = reused = 0
        rows = _member_rows(wb.conn, queue, condition, params, limit)

        # A faster observation may appear anywhere, even after a full
        # page of reused addresses. The default order can still stop early.
        def filled():
            return not fastest and count >= limit

        for selected, window in _windows(wb.conn, queue, geo, now, filled, rows, current,
                                         maximum=None if fastest else max_latency_ms,
                                         poll_at=now if poll is not None else None):
            if timing and not current:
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
        for queue in queues:
            limit = queue.scope.filters['want']
            if (fastest and current and sqlite3.sqlite_version_info >= (3, 38)
                    and wb.conn.execute("SELECT 1 FROM job_item WHERE job_id=? AND state IN ('done','partial') "
                                        "LIMIT 1 OFFSET ?", (queue.id, max(32, 2 * limit) - 1)).fetchone()):
                hints = _ranked_queue(wb.conn, queue, condition, params, identity, now, poll, max_latency_ms)
                if hints is not None:
                    yield from ranked_matches(queue, min(want, limit), *hints)
                    continue
            rows = admitted(queue, limit)
            # A successor may have been approved only for the remaining shortfall.
            # Applying the global limit already covers all full-size queues.
            if limit < want:
                rows = heapq.nsmallest(limit, rows, key=order(sort))
            yield from rows

    return iterate()
