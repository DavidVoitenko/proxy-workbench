"""Find usable endpoints in one existing collection without publishing an export."""
from __future__ import annotations

from contextlib import closing
import heapq
from itertools import chain, islice
import json
import math
from os.path import commonprefix
import re
import sqlite3
import sys
import time

from proxy_workbench.base import admission as core, maintenance
from proxy_workbench.base.storage import db
from ..checks.geography import geoip
from ..jobs import runner as jobrunner, store as jobs
from ..checks import engine
from proxy_workbench.base.i18n import tr
from proxy_workbench.sites.regions.redirect_compare import write_new_file
from proxy_workbench.base.local_arguments import Refusal, _local, _Parser


def _parser(*, resume=False, batch=False, inspect=False):
    parser = _Parser(prog='proxy-workbench quick-find', description=__doc__, allow_abbrev=False)
    parser.add_argument('--data', required=True, help='existing local Workbench data directory')
    parser.add_argument('--json', action='store_true', help='include counters, expiry times and any shortfall')
    if inspect:
        parser.add_argument('--inspect-plan', required=True, metavar='FILE',
                            help='read queue progress and remaining budgets offline as JSON, without addresses')
        parser.add_argument('--region-key', action='append', metavar='HEX',
                            help='trusted publisher key for a regional plan if not installed locally')
        return parser
    parser.add_argument('--output', help='create a new private file outside the data directory')
    if not batch:
        parser.add_argument('--region-preset', action='append', metavar='CC',
                            help='signed check ceilings for a protected plan, separate from --country')
        parser.add_argument('--region-key', action='append', metavar='HEX', help='trusted Ed25519 public key')
        parser.add_argument('--region-revision', action='append', type=int, metavar='N',
                            help='reviewed revision of the installed country preset')
        parser.add_argument('--confirm-region', action='count',
                            help='approve the reviewed preset for this invocation, including --resume')
    if resume:
        parser.add_argument('--resume', required=True, metavar='FILE', help='continue the saved private queue')
        parser.add_argument('--advance', metavar='JOB_ID', action='append',
                            help='approve one more bounded queue after this completed job')
        return parser
    parser.epilog = ('Inspect offline with quick-find --data DIR --inspect-plan FILE [--json]. '
                     'Continue with quick-find --data DIR --resume FILE [--advance JOB_ID] [--json] [--output FILE]. '
                     'Compare saved filters with quick-find --data DIR --collection ID --cached-batch FILE.')
    parser.add_argument('--stable-only', action='store_true',
                        help='require stable saved history with --cached-only or for every --cached-batch group')
    if batch:
        parser.add_argument('--cached-batch', required=True, metavar='FILE',
                            help='read 1–8 saved-match groups from a local JSON request and return JSON')
        parser.add_argument('--collection', required=True, help='active private collection ID')
        parser.add_argument('--deadline', '--max-seconds', type=float, default=15,
                            help='one time limit for the full selection in seconds (default 15)')
        return parser
    parser.add_argument('--cached-only', action='store_true',
                        help='read current saved private matches without a job, worker or network request')
    parser.add_argument('--min-valid-seconds', type=int, default=None,
                        help='with --cached-only, require this much remaining validity')
    parser.add_argument('--max-latency-ms', type=float, metavar='MS',
                        help='with --cached-only, require a measured latency at or below MS (0 < MS <= 600000)')
    parser.add_argument('--sort', choices=('latency',),
                        help='with --cached-only, return the fastest measurements first, unknowns last')
    parser.add_argument('--plan', metavar='FILE', help='create a private resume file before checking')
    parser.add_argument('--plan-only', action='store_true', help='save the queue without starting checks')
    parser.add_argument('--pause-on-interruption', action='store_true',
                        help='with --plan, protect one fixed HTTPS queue of up to 500 private entries')
    parser.add_argument('--collection', required=True, help='active collection ID')
    parser.add_argument('--profile', '--profile-id', required=True, help='saved profile ID without a revision suffix')
    parser.add_argument('--profile-revision', '--revision', type=int, default=1)
    parser.add_argument('--want', required=True, type=int, help='total number of usable endpoints')
    parser.add_argument('--country', '--countries', action='append', default=[], metavar='DE,NL',
                        help='endpoint countries, comma-separated or repeated')
    parser.add_argument('--protocol', choices=engine.PROTOCOLS, default='all')
    parser.add_argument('--workers', type=int, default=8, help='maximum concurrent checks, 1 to 64')
    parser.add_argument('--rate', type=float, default=8, help='maximum request starts per second, up to 100')
    parser.add_argument('--max-items', type=int, help='cap eligible rows before queueing, at least --want')
    parser.add_argument('--max-requests', type=int, default=100, help='check request limit (default 100)')
    parser.add_argument('--max-bytes', type=int, default=8 * 1024 * 1024, help='response byte limit (default 8388608)')
    parser.add_argument('--deadline', '--max-seconds', type=float, default=60, help='time limit in seconds (default 60)')
    return parser


# Strict subset of the local parser's plain form. A canonical dotted
# address already has an explicit scheme, unpadded octets and port.
_CANONICAL_V4 = re.compile(r'(?:' + '|'.join(sorted(engine.SCHEMES)) + r')://' + engine._IPV4_HOST
                           + r':([1-9][0-9]{0,4})')


def _valid_member(endpoint, address):
    if not isinstance(address, str) or not address or '@' in address:
        return False
    match = _CANONICAL_V4.fullmatch(address)
    if match is not None:
        canonical = int(match[1]) <= 65535
    else:
        canonical = engine.normalize_custom(address) == address
    return canonical and db.endpoint_id(address) == endpoint


def _protocol_prefixes(protocol):
    return (protocol + '://', *(alias + '://' for alias, group in engine.PROTOCOL_ALIASES.items()
                                if group == protocol))


def _member_country(country):
    country = country.strip().upper() if isinstance(country, str) else ''
    return country if geoip.COUNTRY_CODE.fullmatch(country) and country != 'ZZ' else None


def _eligible_member(endpoint, address, declared, protocol, countries, geo):
    """Use the same identity and geographic checks for a new plan and its saved rows."""
    if (protocol != 'all' and not engine.matches_selection({'proxy': address}, protocol)
            or not _valid_member(endpoint, address)):
        return False, None
    if not declared and not geo:
        return not countries, None
    country = _member_country(declared or geo.country_of(address))
    return not countries or country in countries, country


def _has_access_index(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='index' "
                        "AND tbl_name='accesses' AND name='accesses_by_endpoint'").fetchone() is not None


def _restricted_member_sql(conn):
    """Match restricted access on membership alias m, including old read-only databases."""
    # The first tracked measurement creates the optional lookup index. With it,
    # use a point lookup so a small private collection costs only its own rows.
    # Older databases need a single scan, never a scan per collection member.
    predicate = "mode IS NOT 'none' OR secret_ref IS NOT NULL OR access_revision IS NOT 1"
    if _has_access_index(conn):
        return f"EXISTS (SELECT 1 FROM accesses a WHERE a.endpoint_id=m.endpoint_id AND ({predicate}))"
    return f"m.endpoint_id IN (SELECT endpoint_id FROM accesses WHERE {predicate})"


def _owned_member_sql(conn):
    owned = "m.origin IN ('manual','import')"
    # Only an open transaction pins the empty table through the next query.
    if conn.in_transaction and not conn.execute('SELECT 1 FROM accesses LIMIT 1').fetchone():
        return owned
    return f"{owned} AND NOT ({_restricted_member_sql(conn)})"


_ADDRESS_JOIN = 'endpoints e CROSS JOIN membership m ON e.id=m.endpoint_id'
_MEMBER_JOIN = 'membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id'


def _sparse_width(conn, collection, max_items, owned_only):
    """Bound a short queue's index probe by one page and by local membership."""
    if (not conn.in_transaction or not max_items or 4 * max_items > engine.CANDIDATE_PAGE
            or conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) < 4):
        return 0
    members, = conn.execute('SELECT count(*) FROM (SELECT 1 FROM membership WHERE collection_id=? LIMIT ?)',
                            (collection, engine.CANDIDATE_PAGE)).fetchone()
    # Allow for interleaved addresses and country mismatches. Even the
    # optional country probe must fit inside the local membership budget.
    if members < max(256, 4 * max_items):
        return 0
    # Legacy access restrictions need a table scan. Keep that to one
    # statement instead of rebuilding it for the prefix, tail and count.
    if owned_only and not _has_access_index(conn) and conn.execute('SELECT 1 FROM accesses LIMIT 1').fetchone():
        return 0
    return min(members, 32 * max_items)


def _selection_rows(conn, membership, where, params, lower, upper, width):
    """Stream ordered rows, switching to local membership beyond a sparse prefix."""
    country = 'c.country'
    metadata = 'LEFT JOIN candidate_meta c ON c.proxy=e.canonical'
    if conn.in_transaction and not conn.execute('SELECT 1 FROM candidate_meta LIMIT 1').fetchone():
        country, metadata = 'NULL', ''

    def ordered(source, condition, values):
        query = (f'SELECT m.endpoint_id,e.canonical,{country} FROM {source} {metadata} '
                 f'WHERE {where}{condition} ORDER BY e.canonical')
        return conn.execute(query, (*params, *values))

    start, end = (' AND e.canonical>=?', ' AND e.canonical<?') if lower else ('', '')
    bounds = (lower, upper) if lower else ()
    if width:
        edge = conn.execute(f'SELECT e.canonical FROM endpoints e WHERE 1{start}{end} '
                            'ORDER BY e.canonical LIMIT 1 OFFSET ?', (*bounds, width - 1)).fetchone()
        if edge is not None:
            # Give SQLite just one upper bound. With two (even an implicit
            # GLOB bound), it may walk the remainder of an unrelated range.
            yield from ordered(_ADDRESS_JOIN, start + ' AND e.canonical<=?', (*bounds[:1], edge[0]))
            yield from ordered(_MEMBER_JOIN, ' AND e.canonical>?' + end, (edge[0], *bounds[1:]))
            return
        # The complete range fits in the probe, including an empty scheme.
        membership = _ADDRESS_JOIN
    yield from ordered(membership, start + end, bounds)


def _selection(conn, collection, protocol, countries, geo, *, owned_only=False, finished_job=None, max_items=None):
    """Freeze local eligibility before starting any probes. Never infer an exit country."""
    items, selected = [], {}
    size = 0
    # A dense collection can stream the canonical index and stop at the
    # approved prefix. In a sparse collection, cap the index walk by
    # both the local membership and the requested queue size.
    by_address = finished_job is None and engine._prefer_protocol_index(conn, collection, ['*'])
    width = 0
    membership = 'membership m JOIN endpoints e ON e.id=m.endpoint_id'
    if by_address:
        membership = _ADDRESS_JOIN
    elif finished_job is None:
        width = _sparse_width(conn, collection, max_items, owned_only)
        if width:
            membership = _MEMBER_JOIN
    where = 'm.collection_id=?'
    params = (collection,)
    if owned_only:
        where += f" AND {_owned_member_sql(conn)}"
    # Count out-of-range positions in the same snapshot. They are part of
    # the checkpoint, but need no metadata join or Python normalization.
    lower = upper = None
    if (by_address or width) and conn.in_transaction and protocol in engine.PROTOCOLS and protocol != 'all':
        lower = commonprefix(_protocol_prefixes(protocol))
        upper = lower[:-1] + chr(ord(lower[-1]) + 1)
    countries = frozenset(countries)
    rare = None
    if ((by_address or width) and countries and not geo
            and len(countries) + 3 <= conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER)):
        # Country is an endpoint attribute. Without a local GeoIP fallback,
        # missing metadata cannot qualify. Keep the legacy spelling bucket.
        rare = _rare_country_range(conn, sorted(countries), 'c.proxy>=? AND c.proxy<?' if lower else '1',
                                   (lower, upper) if lower else (), max_items or 1024)
    if finished_job is not None:
        # A later measurement can replace a result with the same endpoint.
        # Only the observation attached to the original verdict is exportable.
        where += """ AND m.endpoint_id IN (
            SELECT j.endpoint_id FROM job_item j JOIN results r ON r.endpoint_id=j.endpoint_id
            AND r.observation_id IS j.observation_id
            WHERE j.job_id=? AND j.state IN ('done','partial')
            AND r.profile_id=? AND r.profile_revision=? AND r.access_id=? AND r.access_revision=1)"""
        params += (finished_job.id, finished_job.profile_id, finished_job.profile_revision, engine.PUBLIC_ACCESS_ID)
    if rare:
        join, _, condition, values = rare
        query = f'SELECT m.endpoint_id,e.canonical,c.country FROM {join} WHERE {where} AND {condition}'
        rows = conn.execute(query + ' ORDER BY e.canonical', (*params, *values))
    else:
        rows = _selection_rows(conn, membership, where, params, lower, upper, width)
    for endpoint, address, declared in rows:
        size += 1
        # Count even a mismatch, but avoid parsing and hashing its address.
        # Missing metadata still needs the offline GeoIP fallback if available.
        if countries and (declared or not geo) and _member_country(declared) not in countries:
            continue
        eligible, country = _eligible_member(endpoint, address, declared, protocol, countries, geo)
        if not eligible:
            continue
        selected[address] = country
        if finished_job is None:
            items.append(jobs.QueueItem(endpoint, access_id=engine.PUBLIC_ACCESS_ID, access_revision=1))
        if max_items is not None and len(selected) >= max_items:
            break
    # No earlier positions need counting when the requested protocol
    # already starts the catalogue and its range filled the queue.
    full = max_items is not None and len(selected) >= max_items
    if width and lower and not rare and full and not conn.execute(
            'SELECT 1 FROM endpoints WHERE canonical<? LIMIT 1', (lower,)).fetchone():
        return size, items, selected
    if rare or (width and lower):
        # Count every eligible membership through the last chosen address,
        # including other countries and schemes, just like the ordered scan.
        count = f'SELECT count(*) FROM {membership} WHERE {where}'
        if full:
            size, = conn.execute(count + ' AND e.canonical<=?', (collection, next(reversed(selected)))).fetchone()
        else:
            size, = conn.execute(count, (collection,)).fetchone()
    elif lower:
        count = f'SELECT count(*) FROM {membership} WHERE {where} AND e.canonical'
        size += conn.execute(count + '<?', (collection, lower)).fetchone()[0]
        if not full:
            # Only a scan that ran to the end would have visited later schemes.
            size += conn.execute(count + '>=?', (collection, upper)).fetchone()[0]
    return size, items, selected


def _search_profile(wb, args):
    collection = wb.conn.execute(
        "SELECT created_at FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
        (args.collection,)).fetchone()
    if collection is None:
        raise Refusal('unknown_collection')
    profile, revision, raw = jobrunner.resolve_profile(wb, args.profile, args.profile_revision, active=True)
    if profile != args.profile or revision != args.profile_revision:
        raise Refusal('unknown_profile_revision')
    config, named, _ = jobrunner._scan_config(wb, raw)
    if not config.get('targets'):
        raise Refusal('invalid_profile')
    minimum = jobrunner._saved_min_success(raw) if named is None else 0.0
    return collection[0], raw, config, named, minimum


def _search_limits(args, max_items, *, region=None):
    limits = dict(workers=min(args.workers, args.want, args.max_requests), rate=args.rate,
                  max_requests=args.max_requests, max_bytes=args.max_bytes, max_seconds=args.deadline)
    if max_items is not None:
        limits['max_items'] = max_items
    if region is not None:
        for name in ('workers', 'rate'):
            limits[name] = min(limits[name], region['options'][name])
    return limits


def _queue(wb, args, countries, geo, started, *, desktop=False, planned=False,
           api_request=None, idempotency_key=None, max_items=None, prepared=None, find_parent=None,
           require_robots=False, region=None):
    if max_items is None:
        max_items = getattr(args, 'max_items', None)
    protect = planned and getattr(args, 'pause_on_interruption', False)
    if region is not None:
        if api_request:
            if not idempotency_key or prepared is None or find_parent or require_robots or desktop or planned:
                raise Refusal('region_protected_plan_required')
        elif not (protect or desktop):
            raise Refusal('region_protected_plan_required')
        if not planned and (not max_items or max_items > jobs.PROTECTED_QUEUE_LIMIT):
            raise Refusal('protected_queue_size')
        protect = True
    store = wb.jobs()
    with store._write() as conn:
        if not api_request and store.jobs(state='running', limit=1):
            raise Refusal('worker_busy')
        if prepared is None:
            _, raw, config, _, minimum = _search_profile(wb, args)
            # Without an explicit prefix, reject an oversized protected queue
            # before saving a plan. Never silently shorten the requested set.
            cap = jobs.PROTECTED_QUEUE_LIMIT + 1 if protect and max_items is None else max_items
            size, items, selected = _selection(conn, args.collection, args.protocol, countries, geo,
                                               owned_only=desktop or planned or bool(api_request), max_items=cap)
            if protect and not 1 <= len(items) <= jobs.PROTECTED_QUEUE_LIMIT:
                raise Refusal('protected_queue_size')
        else:
            # Recomputed and verified under the caller's BEGIN IMMEDIATE.
            raw, config, minimum, size, items, selected = prepared
        # Bound speculative work by the goal and never lift per-host limits.
        limits = _search_limits(args, max_items, region=region)
        filters = dict(no_sources=True, reuse_fresh=True, max_per_host=1, protocol=args.protocol,
                       countries=countries, want=args.want, count_what='endpoint', cancel_on_goal=True)
        if require_robots:
            from proxy_workbench.integrations.mcp import robots as mcp_robots
            digest = mcp_robots.require_search(wb.data, args.collection, args.profile, args.profile_revision, raw)
            filters.update(require_robots=True, robots_digest=digest, reuse_fresh=False)
            limits['workers'] = 1
        if api_request:
            filters['find_request'] = api_request
            if find_parent is not None:
                # The queue digest must still identify a successor if its
                # execution or plan checkpoint is lost during recovery.
                filters['find_parent'] = find_parent
        if desktop:
            filters['desktop_find'] = True
            if max_items is not None:
                filters['desktop_queue'] = True
        if region is not None:
            filters['region'] = region
        if planned and protect:
            filters.update(quick_find_plan=2, cli_run='quick-find-v2', pause_on_interruption=True)
        elif planned:
            filters.update(quick_find_plan=1, cli_run='quick-find-v1')
        scope = jobs.Scope(args.collection, args.profile, args.profile_revision,
                           profile_digest=jobrunner._sample_profile_digest(raw) if desktop or planned or api_request else '',
                           filters=filters, budgets=limits)
        job = store.submit('run', scope, items, idempotency_key=idempotency_key)
        # Publish only the durable queue checkpoint in the same transaction.
        # A restarted worker must never rebuild it from unfiltered membership.
        store.save_checkpoint(job.id, 'collection', dict(
            queue_ready=True, state='complete', collection_size=size, collection_before=size,
            sources_total=0, sources_done=0, raw_rows=0, added=0, blocked=0,
            requests=0, bytes=0, seconds=time.monotonic() - started), emit=False)
    return job, selected, config, minimum


def _accepted(wb, job, selected, config, minimum, now):
    """Read only eligible, finished members of this job. Never expose raw payloads."""
    identity = core.Scope(job.collection_id, job.profile_id, job.profile_revision, engine.snapshot_network(config))
    window = ("SELECT endpoint_id FROM job_item WHERE job_id=? AND state IN ('done','partial')", (job.id,))
    policy, denylist = _policy(wb, config, minimum)
    yield from _matches(wb, identity, selected, policy, denylist, minimum, now, window, job.id)


def _policy(wb, config, minimum):
    reputation = config.get('reputation') or {}
    denylist = engine.load_local_denylist(wb.data) if reputation.get('local_enabled', True) else None
    engine._require_readable_denylist(denylist)
    policy = core.Policy(min_success=engine.policy_min_success(minimum), strict=bool(reputation.get('strict')),
                         deny_match=denylist.match if denylist is not None else None)
    return policy, denylist


# Only an unambiguous top-level JSON false proves a failed check. SQLite
# finds the first duplicate key, Python keeps the last. Leave duplicates,
# escaped keys, missing verdicts and malformed payloads to the usual reader.
_KEEP_POSSIBLY_PASSING = """
    AND CASE WHEN instr(r.payload, 'false') AND json_valid(r.payload)
                  AND instr(r.payload, char(92)) = 0
                  AND instr(substr(r.payload, instr(r.payload, '"check_passed"') + 1), '"check_passed"') = 0
             THEN json_type(r.payload, '$.check_passed') IS NOT 'false'
             ELSE 1 END"""


# Both failed and short-lived observations can be skipped only when their
# check is in the past. A future check still invalidates a conditional read.
# Compare positive integer parts to the previous second. Exponents, escaped
# or repeated keys and the boundary second need the exact token reader.
_KEEP_POSSIBLY_MATCHING = r"""
    AND CASE WHEN typeof(r.payload)='text' AND json_valid(r.payload)
                  AND r.payload NOT GLOB '*\*'
                  AND ((r.payload NOT GLOB '*valid_until"*valid_until"*'
                        AND CAST(r.payload -> '$.valid_until' AS INTEGER) BETWEEN 1 AND ?
                        AND (r.payload -> '$.valid_until') NOT GLOB '*[eE]*')
                       OR (r.payload NOT GLOB '*check_passed"*check_passed"*'
                           AND json_type(r.payload, '$.check_passed')='false'))
                  AND r.payload NOT GLOB '*checked_at"*checked_at"*'
                  AND CAST(r.payload -> '$.checked_at' AS INTEGER) BETWEEN 1 AND ?
                  AND (r.payload -> '$.checked_at') NOT GLOB '*[eE]*'
             THEN 0 ELSE 1 END"""


def _cached_rows(conn, identity, window, fields, *, valid_after=None, skip_failed=False, ceiling=None,
                 poll_bounds=None):
    """Use the same result scope for deadline hints and full measurements."""
    # Only a bounded table whose entire matching key range was verified
    # in this transaction can be read in storage order.
    scan = 'NOT INDEXED' if window is None else ''
    sql = f"""SELECT {fields} FROM results r {scan}
              WHERE r.profile=? AND r.profile_id=? AND r.profile_revision=?
              AND r.access_id=? AND r.access_revision=?"""
    params = (identity.profile_id, identity.profile_id, identity.profile_revision,
              engine.PUBLIC_ACCESS.access_id, engine.PUBLIC_ACCESS.access_revision)
    if window is not None:
        marks, ids = window
        sql += f' AND r.endpoint_id IN ({marks})'
        params += tuple(ids)
    if valid_after is not None:
        sql += engine._KEEP_POSSIBLY_FRESH
        params += (valid_after - 1,)
    if skip_failed:
        sql += _KEEP_POSSIBLY_PASSING
    elif poll_bounds is not None:
        sql += _KEEP_POSSIBLY_MATCHING
        params += poll_bounds
    if ceiling is not None:
        # The job reader uses this same conservative check on the payload,
        # including the observation time needed for conditional requests.
        from ..own.search.matches import _KEEP_POSSIBLY_FAST
        sql += _KEEP_POSSIBLY_FAST
        params += ceiling
    rows = conn.execute(sql, params)
    rows.row_factory = None
    return rows


def _hint_rows(conn, identity, members, started, timeout, fields, *, poll_at, valid_after, ceiling=None):
    page_size = 400
    ids = list(members)
    full_scan = False
    if len(ids) >= 2 * page_size:
        if time.monotonic() - started >= timeout:
            raise Refusal('deadline')
        # Check keys only, never unrelated payloads. If the entire table
        # fits within the prefix budget, probe the whole profile range.
        bounded = conn.in_transaction and not conn.execute(
            'SELECT 1 FROM results LIMIT 1 OFFSET ?', (len(ids),)).fetchone()
        rows = conn.execute("""SELECT CASE WHEN typeof(endpoint_id)='text'
                                           THEN CAST(endpoint_id AS BLOB) END FROM results
                               WHERE profile_id=? AND profile_revision=?
                                 AND access_id=? AND access_revision=? LIMIT ?""",
                            (identity.profile_id, identity.profile_revision, engine.PUBLIC_ACCESS.access_id,
                             engine.PUBLIC_ACCESS.access_revision, len(ids) if bounded else page_size + 1))
        rows.row_factory = None
        measured = [raw.decode('ascii', 'replace') if raw is not None else None for raw, in rows]
        if len(measured) <= page_size:
            ids = [endpoint for endpoint in measured if endpoint in members]
        elif bounded and all(endpoint in members for endpoint in measured):
            full_scan = True
    poll_bounds = None
    # Reserve five scope parameters and two bounds per SQL filter. A full
    # scan can still work when the connection cannot bind a 32-address probe.
    available = conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 7
    if len(ids) < page_size or available < 32:
        ceiling = None
    elif ceiling is not None or poll_at is not None:
        if time.monotonic() - started >= timeout:
            raise Refusal('deadline')
        # Only enable selective JSON filters. Sample across the approved
        # prefix, even when the winners cluster at one end. This only
        # chooses a query plan, never a set of winners.
        sample = ids[::len(ids) // 32][:32]
        probe = (','.join('?' * len(sample)), sample)

        def selective(**options):
            survivors = _cached_rows(conn, identity, probe, '1', **options).fetchmany(9)
            return len(survivors) <= 8

        requested_ceiling = ceiling
        if ceiling is not None and not selective(ceiling=ceiling):
            ceiling = None
        if ceiling is None and poll_at is not None:
            bounds = int(valid_after) - 1, int(poll_at) - 1
            if selective(poll_bounds=bounds):
                poll_bounds = bounds
            elif (requested_ceiling is not None and available >= len(sample) + 2
                  and selective(poll_bounds=bounds, ceiling=requested_ceiling)):
                # Slow and expired observations can each fill half the
                # prefix while almost nothing survives both requirements.
                poll_bounds, ceiling = bounds, requested_ceiling
                available -= 2
    # Plain hint scans (including grouped reads) also have to fit the
    # connection's bind limit when a full-table scan would exceed scope.
    page_size = min(page_size, max(1, available))
    filters = dict(skip_failed=poll_at is None, poll_bounds=poll_bounds, ceiling=ceiling)
    if full_scan:
        # No extra key can contribute a hint, even beyond --max-items.
        # Keep one cursor for all pages instead of rebuilding IN lists.
        if time.monotonic() - started >= timeout:
            raise Refusal('deadline')
        rows = _cached_rows(conn, identity, None, fields, **filters)
        for count, row in enumerate(rows, 1):
            if count % page_size == 0 and time.monotonic() - started >= timeout:
                raise Refusal('deadline')
            yield row
        return
    for start in range(0, len(ids), page_size):
        if time.monotonic() - started >= timeout:
            raise Refusal('deadline')
        page = ids[start:start + page_size]
        window = (','.join('?' * len(page)), page)
        yield from _cached_rows(conn, identity, window, fields, **filters)


def _time_hint(token, raw=None, key=None):
    if (token and len(token) <= 32 and token[:1].isdigit()
            and (raw is None or (b'\\' not in raw and raw.count(key) == 1))):
        value = float(token)
        return value if value > 0 and math.isfinite(value) else None
    return None


def _deadline_order(conn, identity, members, valid_after, started, timeout, *, poll_at=None):
    """Rank the approved prefix by lifetime, without trusting the SQL column."""
    # SQLite's -> preserves the JSON number spelling. Comparing json_extract
    # REALs could lose close ties to Python float rounding. An ambiguous key,
    # missing TTL (legacy backfill) or undecodable value has no safe bound:
    # read it first, through the ordinary admission path.
    fields = """r.endpoint_id, CAST(r.payload AS BLOB),
                CASE WHEN json_valid(r.payload)
                     THEN CAST(r.payload -> '$.valid_until' AS BLOB) END"""
    if poll_at is not None:
        fields += """, CASE WHEN json_valid(r.payload)
                             THEN CAST(r.payload -> '$.checked_at' AS BLOB) END"""
    else:
        fields += ', NULL'
    ranked = []
    rows = _hint_rows(conn, identity, members, started, timeout, fields, poll_at=poll_at,
                      valid_after=valid_after)
    for endpoint, raw, token, observed in rows:
        until = _time_hint(token, raw, b'"valid_until"')
        if poll_at is not None and until is not None:
            # A possible future observation must reach _matches even if
            # its deadline cannot win. Only an in-scope one blocks an ETag.
            checked = _time_hint(observed, raw, b'"checked_at"')
            if checked is None or checked > poll_at:
                until = None
        if until is None or until > valid_after:
            ranked.append((-(until or math.inf), members[endpoint], endpoint))
    ranked.sort()
    return ranked


def _latency_hint(token):
    # A known deadline already rules out escapes and invalid JSON. Preserve
    # integer precision above 2**53 and parse decimal/exponent forms as loads().
    if token is None or token == b'null':
        return math.inf
    if len(token) > 32:
        return None
    if token[:1].isdigit():
        value = int(token) if token.isdigit() else float(token)
        if math.isfinite(value):
            return value
    return None


def _latency_fields(poll_at, *, extra_keys=()):
    """Extract exact tokens for ordering. A NULL deadline invalidates every hint."""
    keys = ['valid_until', 'latency_ms']
    if poll_at is not None:
        keys.append('checked_at')
    keys.extend(extra_keys)
    # Keep full payloads in SQLite until admission. Gate all hints
    # on the deadline. Escaped and repeated keys require Python decoding
    # because SQLite takes the first value and Python takes the last.
    # Start at the key to avoid retries at every quote. If two suffixes
    # match, require both opening quotes before rejecting the hint.
    unambiguous = ' AND '.join(f"""(r.payload NOT GLOB '*{key}"*{key}"*'
                                 OR r.payload NOT GLOB '*"{key}"*"{key}"*')""" for key in keys)
    fields = f"""r.endpoint_id, CASE WHEN typeof(r.payload)='text' AND json_valid(r.payload)
                     AND r.payload NOT GLOB '*\\*' AND {unambiguous}
                     THEN CAST(r.payload -> '$.valid_until' AS BLOB) END"""
    fields += """, CASE WHEN json_valid(r.payload)
                         THEN CAST(r.payload -> '$.latency_ms' AS BLOB) END"""
    if poll_at is not None:
        fields += """, CASE WHEN json_valid(r.payload)
                             THEN CAST(r.payload -> '$.checked_at' AS BLOB) END"""
    else:
        fields += ', NULL'
    return fields


def _latency_bound(token, timing, observed, valid_after, poll_at, max_latency_ms):
    until = _time_hint(token)
    if poll_at is not None:
        # A future observation must reach the API validator even above the latency limit.
        checked = _time_hint(observed)
        if checked is None or checked > poll_at:
            until = None
    if until is not None and until <= valid_after:
        return None
    latency = _latency_hint(timing) if until is not None else None
    if latency is not None and max_latency_ms is not None and latency > max_latency_ms:
        return None
    # Uncertain keys precede every real latency, including zero.
    return (-1 if latency is None else latency, -(until or math.inf))


def _latency_order(conn, identity, members, valid_after, started, timeout, *, poll_at, max_latency_ms, fastest):
    """Bound every possible latency winner, including expiry and address ties."""
    ranked = []
    ceiling = None
    if max_latency_ms is not None:
        # During a poll, use the observation clock, never the stricter
        # minimum-validity cutoff. A future check could invalidate the tag.
        ceiling = max_latency_ms, int(valid_after if poll_at is None else poll_at) - 1
    rows = _hint_rows(conn, identity, members, started, timeout, _latency_fields(poll_at),
                      poll_at=poll_at, valid_after=valid_after, ceiling=ceiling)
    for endpoint, token, timing, observed in rows:
        bound = _latency_bound(token, timing, observed, valid_after, poll_at, max_latency_ms)
        if bound is not None:
            # When only the ceiling is requested, rank by lifetime and
            # address just as we would without a latency filter.
            key = bound if fastest else bound[1:]
            ranked.append((*key, members[endpoint], endpoint))
    ranked.sort()
    return ranked


def _cached_measurements(conn, identity, members, window, valid_after, *, compact=True, verify_bytes=False):
    """The current result key has at most one row per selected endpoint."""
    # The same read transaction already bound each ID to its canonical
    # address and checked membership, origin and access in _cached_candidates.
    summary = engine._MEASUREMENT_SUMMARY if compact else 'NULL'
    # Grouped reads previously joined r.proxy against canonical before
    # decoding it. A corrupt UTF-8 value must still miss that comparison.
    proxy = "CASE WHEN typeof(r.proxy)='text' THEN CAST(r.proxy AS BLOB) END" if verify_bytes else 'r.proxy'
    fields = f'{proxy}, CAST(r.payload AS BLOB), r.endpoint_id, {summary}'
    long_digits = engine._long_integer_pattern()
    rows = _cached_rows(conn, identity, window, fields, valid_after=valid_after)
    for address, raw, endpoint, short in rows:
        if verify_bytes:
            expected = members.get(endpoint)
            if expected is None or expected.encode('utf-8') != address:
                continue
            address = expected
        if raw is None or members.get(endpoint) != address:
            continue
        try:
            row, _ = engine._decode_measurement(raw, short, long_digits)
        except (TypeError, ValueError, RecursionError):
            continue
        if isinstance(row, dict) and row.get('proxy') == address:
            yield address, row, endpoint, None


def _matches(wb, identity, selected, policy, denylist, minimum, now, window, job_id=None, *,
             poll=None, members=None, cutoff=None, include_latency=False, type_evidence=None, min_valid_seconds=0,
             max_latency_ms=None, admissions=None, ratings=None):
    if not selected:
        return
    compact = type_evidence is None
    fresh = None
    if admissions is not None:
        # Only grouped jobs use this path. Each queue already checked its
        # observation, canonical address, access and membership in the same
        # transaction. Recompute job-specific fields even on a hit.
        scope = identity, policy, minimum, include_latency
        pending = {}
        for endpoint, address in zip(window[1], selected, strict=True):
            saved = admissions.get(address)
            if saved is not None:
                previous, source, item = saved
                if previous == scope and item['checked_at'] <= now < item['valid_until']:
                    yield dict(item, country=selected[address], reused=source != job_id)
                    continue
            pending[endpoint] = address
        if not pending:
            return
        if len(pending) != len(selected):
            window = (','.join('?' * len(pending)), list(pending))
        # The current results key has at most one measurement per endpoint.
        # Try the all-fresh proof for this window (at most 64 rows), keeping
        # the decoded rows for ordinary admission if any row is uncertain.
        rows = list(_cached_measurements(wb.conn, identity, pending, window, now, verify_bytes=True))
        fresh = core.current_publication([row for _, row, _, _ in rows], identity, engine.PUBLIC_ACCESS,
                                         policy, now, published_at=None, generation=None)
    elif members is not None:
        # A unique measurement already too short at the start cannot meet
        # the stricter deadline at delivery, even if its check is future-dated.
        rows = _cached_measurements(wb.conn, identity, members, window, now + min_valid_seconds,
                                    compact=compact)
    else:
        rows = engine._scoped_measurements(wb.conn, identity.profile_id, identity, engine.PUBLIC_ACCESS, policy,
                                           frozen=selected, compact=compact, window=window, fresh_at=now)
    for address, row, endpoint, _ in rows:
        if row.get('endpoint_id', endpoint) != endpoint:
            continue
        if cutoff is not None:
            # Only earlier address windows set this bound, so they win
            # ties too. Keep unknown lifetimes and future observations for
            # the normal TTL and validator decisions below.
            until = core._number(row.get('valid_until'))
            if (until is not None and until <= cutoff
                    and (poll is None or (core._number(row.get('checked_at')) or 0) <= now)):
                continue
        # Apply the limit only after legacy recency resolution. A poll
        # still needs the time state of a slow or untimed observation.
        latency = row.get('latency_ms') if include_latency else None
        if latency is not None and (type(latency) not in (float, int) or not 0 <= latency <= sys.float_info.max):
            latency = None
        too_slow = max_latency_ms is not None and (latency is None or latency > max_latency_ms)
        if too_slow and poll is None:
            continue
        if fresh:
            # current_publication proved every identity and explicit timestamp
            # in this block under this same policy and observation clock.
            checked, until = float(row['checked_at']), float(row['valid_until'])
        else:
            verdict = core.admit(row, identity, engine.PUBLIC_ACCESS, policy, now)
            if ratings is not None and verdict.time_state == core.TIME_FUTURE:
                ratings.until = min(ratings.until, verdict.checked_at)
            if (poll is not None and verdict.time_state == core.TIME_FUTURE
                    and core._identity_reason(row, identity, engine.PUBLIC_ACCESS, policy) is None):
                # This observation can become admissible without a database write.
                poll.stable = False
            if not verdict.admitted:
                continue
            checked, until = verdict.checked_at, verdict.valid_until
        if too_slow or not engine.result_allowed(row, minimum, denylist=denylist, strict=policy.strict):
            continue
        if ratings is not None:
            ratings.consider(endpoint, row)
        item = dict(proxy=address, country=selected[address], checked_at=checked,
                    valid_until=until, reused=job_id is None or row.get('job_id') != job_id)
        if latency is not None:
            item['latency_ms'] = latency
        if admissions is not None and len(admissions) < 1000:
            source = row.get('job_id')
            if source is None or (isinstance(source, str) and len(source) <= 64):
                admissions[address] = scope, source, item.copy()
        if type_evidence is not None:
            # Keep raw attempts inside this read. Only return the verified names.
            item['checked_types'] = type_evidence(row)
        yield item


def _rare_country_range(conn, countries, where, bounds, cap):
    """Use a covering index only when it can bound the whole candidate set.

    A country can cover almost the entire database. For that case a small
    membership or an early canonical match is cheaper than sorting every hit.
    Probe the metadata alone, with an explicit work limit, before joining.
    """
    if not conn.in_transaction or not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='index' AND name='candidate_country_lookup' "
            "AND tbl_name='candidate_meta' AND sql=?", (db.COUNTRY_INDEX,)).fetchone():
        return None
    marks = ','.join('?' for _ in countries)
    source = 'candidate_meta c INDEXED BY candidate_country_lookup'
    # Keep the catch-all bucket. The full query and _eligible_member still
    # decide whether each country, endpoint and grant actually qualifies.
    present = db.COUNTRY_ROWS.format(field='c.country')
    bucket = db.COUNTRY_BUCKET.format(field='c.country')
    condition = f"{present} AND {bucket} IN ('',{marks}) AND {where}"
    values = (*countries, *bounds)
    bound = min(4096, max(256, cap * 4))
    if conn.execute(f'SELECT 1 FROM {source} WHERE {condition} LIMIT 1 OFFSET ?',
                    (*values, bound)).fetchone():
        return None
    return (f'{source} CROSS JOIN endpoints e ON e.canonical=c.proxy '
            'CROSS JOIN membership m ON m.endpoint_id=e.id', 'c.proxy', condition, values)


def _cached_ranges(conn, collection, pattern, after, bounds, cap, by_address, by_country, defer_country):
    """Cover the requested key range once, starting with a bounded index walk."""
    metadata = '' if defer_country else 'LEFT JOIN candidate_meta c ON c.proxy=e.canonical'
    table, column = 'endpoints e', 'e.canonical'
    ordered = f'{table} CROSS JOIN membership m ON m.endpoint_id=e.id {metadata}'
    if by_country:
        # Without GeoIP, an address without metadata cannot qualify. Probe
        # endpoints and membership only for matching metadata rows.
        table, column = 'candidate_meta c', 'c.proxy'
        ordered = (f'{table} CROSS JOIN endpoints e ON e.canonical=c.proxy '
                   'CROSS JOIN membership m ON m.endpoint_id=e.id')
    lower, start = f'{column} IS NOT NULL', ()
    upper, end = '', ()
    if bounds is not None:
        # A previous read established the exact range, including aliases.
        lower, start = f'{column} >= (SELECT canonical FROM endpoints WHERE id=?)', (bounds[0],)
        upper, end = f' AND {column} <= (SELECT canonical FROM endpoints WHERE id=?)', (bounds[1],)
    elif pattern != '*':
        # SQLite can prefer a GLOB's implicit upper bound to the nearer
        # page edge and scan the rest of the scheme. Use the same binary
        # prefix range explicitly (all protocol prefixes are ASCII).
        prefix = pattern[:-1]
        lower, start = f'{column} >= ?', (prefix,)
        upper, end = f' AND {column} < ?', (prefix[:-1] + chr(ord(prefix[-1]) + 1),)
    if after is not None:
        lower, start = f'{column} > ? AND {lower}', (after, *start)

    if by_country:
        rare = _rare_country_range(conn, by_country, lower + upper, (*start, *end), cap)
        if rare is not None:
            yield rare
            return

    # First try four pages. For a short page interleaved with unrelated
    # addresses, try a wider index range before paying for a membership
    # sort on every page (including the Broker's live reread).
    if not by_address and conn.execute('SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
                                       (collection, 4 * cap)).fetchone():
        for width in (4 * cap, 2 * engine.CANDIDATE_PAGE):
            edge = conn.execute(f'SELECT {column} FROM {table} WHERE {lower}{upper} '
                                f'ORDER BY {column} LIMIT 1 OFFSET ?', (*start, *end, width)).fetchone()
            if edge is None:
                by_address = True
                break
            yield ordered, column, lower + f' AND {column} <= ?', (*start, edge[0])
            lower, start = f'{column} > ?', (edge[0],)
            if width >= 2 * engine.CANDIDATE_PAGE:
                break

    where, params = lower + upper, start + end
    if by_address or engine._prefer_protocol_index(conn, collection, [pattern]):
        yield ordered, column, where, params
    else:
        source = f'membership m CROSS JOIN endpoints e ON m.endpoint_id=e.id {metadata}'
        yield source, column, where, params


def _cached_member_rows(conn, args, countries, geo, cap, defer_country=False, *, after=None, added_by=None,
                        bounds=None, by_address=False, resume_after=None, scheme=None):
    """Stream eligible private members in canonical order. The caller owns the prefix limit."""
    pattern = '*'
    if scheme is not None:
        # A mixed batch splits its all-protocol read into disjoint exact
        # schemes, assigning each alias to its group after eligibility.
        pattern = scheme + '://*'
    elif args.protocol != 'all':
        # A single requested protocol includes its aliases in one range.
        pattern = commonprefix(_protocol_prefixes(args.protocol)) + '*'
    filters = f'm.collection_id=? AND {_owned_member_sql(conn)}'
    params = [args.collection]
    if after is not None:
        filters += ' AND m.added_at <= ?'
        params.append(added_by)
    else:
        # A batch already read part of this snapshot without a country
        # filter. Unlike a saved plan, it needs no added_at cutoff.
        after = resume_after
    # The country index can bind the selection twice. With a small SQLite
    # variable limit retain the ordinary membership walk and filter in Python.
    indexed_countries = countries
    if countries and 2 * len(countries) + 8 > conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER):
        indexed_countries = ()
        countries = frozenset(countries)
    if indexed_countries:
        # Only reject canonical country codes here. Preserve Python strip/upper
        # semantics for legacy metadata and the optional GeoIP fallback.
        marks = ','.join('?' * len(countries))
        fallback = ' OR c.country IS NULL' if geo else ''
        filters += f" AND (c.country NOT GLOB '[A-Z][A-Z]' OR c.country IN ({marks}){fallback})"
        params.extend(countries)
    ranges = _cached_ranges(conn, args.collection, pattern, after, bounds, cap, by_address,
                            by_country=indexed_countries if not geo else (), defer_country=defer_country)
    country_sql = 'NULL' if defer_country else 'c.country'
    for source, column, where, values in ranges:
        query = (f'SELECT m.endpoint_id,e.canonical,{country_sql} FROM {source} '
                 f'WHERE {filters} AND {where} ORDER BY {column}')
        rows = conn.execute(query, (*params, *values))
        rows.row_factory = None
        for endpoint, address, declared in rows:
            eligible, country = _eligible_member(endpoint, address, declared, args.protocol, countries, geo)
            if eligible:
                yield endpoint, address, country


def _cached_candidates(conn, args, countries, geo, cap, defer_country=False, *, after=None, added_by=None,
                       bounds=None, by_address=False):
    """Stop at the eligible prefix without building a job queue."""
    members, selected = {}, {}
    rows = _cached_member_rows(conn, args, countries, geo, cap, defer_country,
                               after=after, added_by=added_by, bounds=bounds, by_address=by_address)
    for endpoint, address, country in rows:
        selected[address] = country
        members[endpoint] = address
        if len(members) == cap:
            break
    return members, selected


def _cached_latency_key(row):
    return row.get('latency_ms', math.inf), -row['valid_until'], row['proxy']


def _saved_windows(conn, ids):
    """Reserve scope, membership and freshness bindings even for older result keys."""
    size = max(1, conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 7)
    for start in range(0, len(ids), size):
        page = ids[start:start + size]
        yield ','.join('?' * len(page)), page


def _ordered_matches(members, ranked, read, want, latency_key):
    """Yield admitted rows in order, pausing between delivery and replacements."""
    # Ranked groups can lazily filter a shared order. Only inspect the
    # next bound before deciding whether to read another page.
    candidates = iter(members if ranked is None else ranked)
    best = []
    step = min(64, max(16, want)) if ranked is not None else 400
    for first in candidates:
        cutoff = None
        if ranked is not None:
            bound = first[:-1]
            if latency_key is not None:
                # Every unread key is at least bound. A rejected row never
                # enters the heap, and ambiguous keys are all inspected first.
                while best and best[0][0] <= bound:
                    yield heapq.heappop(best)[1]
            elif len(best) == want and bound >= (-best[-1]['valid_until'], best[-1]['proxy']):
                break
            page = [first[-1]]
            page.extend(row[-1] for row in islice(candidates, step - 1))
            step = 64
        else:
            if latency_key is None and len(best) == want:
                cutoff = best[-1]['valid_until']
            page = [first]
            page.extend(islice(candidates, step - 1))
        rows = read(page, cutoff)
        if latency_key is not None:
            for row in rows:
                heapq.heappush(best, (latency_key(row), row))
        else:
            best = heapq.nsmallest(want, chain(best, rows), key=lambda row: (-row['valid_until'], row['proxy']))
    if latency_key is not None:
        while best:
            yield heapq.heappop(best)[1]
    else:
        yield from best


def cached(wb, args, countries, *, cap, min_valid_seconds=0, timeout=15, poll=None, include_latency=False,
           type_evidence=None, max_latency_ms=None, sort=None, stable_only=False, principal=None):
    """Read one private snapshot. No run, source fetch, measurement or cache write."""
    started = time.monotonic()
    if not 1 <= args.want <= min(cap, 1000) or not cap <= 5000 or not 0 <= min_valid_seconds <= 86400:
        raise Refusal('invalid_limit')
    if max_latency_ms is not None and (type(max_latency_ms) not in (int, float) or not 0 < max_latency_ms <= 600000):
        raise Refusal('invalid_limit')
    if sort not in (None, 'latency'):
        raise Refusal('invalid_options')
    if stable_only:
        from ..own.search import match_batch as private_match_batch
        from types import SimpleNamespace
        group = SimpleNamespace(collection=args.collection, profile=args.profile, profile_revision=args.profile_revision,
                                protocol=args.protocol, countries=tuple(countries), want=args.want, max_items=cap,
                                min_valid_seconds=min_valid_seconds, max_latency_ms=max_latency_ms, sort=sort,
                                stable_only=True)
        result = private_match_batch.read(wb, [group], timeout=timeout, poll=poll, principal=principal)
        if result is None:
            return None
        answer, = result.pop('groups')
        for name in ('countries', 'protocol', 'sort', 'max_latency_ms'):
            answer.pop(name, None)
        return dict(result, **answer)
    fastest = sort == 'latency'
    include_latency = include_latency or fastest or max_latency_ms is not None
    wb.conn.execute('BEGIN')
    try:
        _, _, config, _, minimum = _search_profile(wb, args)
        identity = core.Scope(args.collection, args.profile, args.profile_revision, engine.snapshot_network(config))
        policy, denylist = _policy(wb, config, minimum)
        geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if countries else None
        if poll is not None and poll.unchanged(wb, identity, policy, minimum, geo, denylist, min_valid_seconds):
            if time.monotonic() - started >= timeout:
                raise Refusal('deadline')
            return None
        # Without a geographic filter only the returned rows need metadata.
        defer_country = not countries and cap >= 400
        members, selected = _cached_candidates(wb.conn, args, countries, geo, cap, defer_country)
        now = wb.clock()
        # Older keys can have several jobs per endpoint. Let the shared
        # reader resolve their recency before comparing any deadlines.
        unique = tuple(db.primary_key(wb.conn, 'results')) == db.RESULTS_KEY
        ranked = None
        if (unique and sqlite3.sqlite_version_info >= (3, 38)
                and len(members) >= max(32, args.want * 2)):
            poll_at = now if poll is not None else None
            if fastest or max_latency_ms is not None:
                ranked = _latency_order(wb.conn, identity, members, now + min_valid_seconds, started, timeout,
                                        poll_at=poll_at, max_latency_ms=max_latency_ms, fastest=fastest)
            else:
                ranked = _deadline_order(wb.conn, identity, members, now + min_valid_seconds, started, timeout,
                                         poll_at=poll_at)

        def read(ids, cutoff):
            nonlocal check_delivery
            check_delivery = True
            if time.monotonic() - started >= timeout:
                raise Refusal('deadline')
            for window in _saved_windows(wb.conn, ids):
                yield from _matches(wb, identity, selected, policy, denylist, minimum, now, window, poll=poll,
                                    members=members if unique else None, cutoff=cutoff, include_latency=include_latency,
                                    min_valid_seconds=min_valid_seconds, max_latency_ms=max_latency_ms,
                                    type_evidence=(lambda row: type_evidence(row, config['targets']))
                                    if type_evidence else None)

        # Fill countries only for the answer, including any replacements.
        # A long read must not return an address already expired at delivery.
        check_delivery = True
        ordered = _ordered_matches(members, ranked, read, args.want, _cached_latency_key if fastest else None)
        items = list(islice(ordered, args.want))
        while check_delivery:
            if defer_country:
                size = min(400, wb.conn.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
                for start in range(0, len(items), size):
                    page = {item['proxy']: item for item in items[start:start + size]}
                    marks = ','.join('?' * len(page))
                    sql = f'SELECT proxy,country FROM candidate_meta WHERE proxy IN ({marks})'
                    for address, country in wb.conn.execute(sql, tuple(page)):
                        page[address]['country'] = _member_country(country)
            at = wb.clock()
            if at < now or time.monotonic() - started >= timeout:
                raise Refusal('deadline')
            previous_count = len(items)
            items = [row for row in items if row['valid_until'] > at + min_valid_seconds]
            if len(items) == args.want:
                break
            # Only a latency heap can still yield replacements after want.
            # SQL may have ruled them all out before read() runs again.
            check_delivery = fastest and ranked is not None and 0 < len(items) < previous_count
            for row in ordered:
                check_delivery = True
                if row['valid_until'] > at + min_valid_seconds:
                    items.append(row)
                    if len(items) == args.want:
                        break
        missing = args.want - len(items)
        return dict(cached_only=True, collection_id=args.collection, profile_id=args.profile,
                    profile_revision=args.profile_revision, requested=args.want, found=len(items),
                    missing=missing, goal_met=not missing, eligible=len(members), max_items=cap,
                    min_valid_seconds=min_valid_seconds, reused=len(items), requests=0, bytes=0,
                    elapsed_s=round(time.monotonic() - started, 3), as_of=at, items=items)
    finally:
        wb.conn.rollback()


def _hint(reason, eligible, countries):
    if not eligible and countries:
        return tr('Проверьте локальные данные о странах и выбранный протокол.',
                  'Check the local country data and the selected protocol.')
    if not eligible:
        return tr('Проверьте состав коллекции и выбранный протокол.',
                  'Check collection membership and the selected protocol.')
    if reason in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
        return tr('Дождитесь восстановления целевого сервиса и истечения Retry-After.',
                  'Wait for the target to recover and respect Retry-After.')
    if reason == 'LOCAL_NETWORK_UNAVAILABLE':
        return tr('Восстановите соединение и повторите команду.', 'Reconnect and repeat the command.')
    if reason == 'DEADLINE_EXCEEDED':
        return tr('Для продолжения увеличьте --deadline.', 'Increase --deadline to allow more time.')
    if reason == 'E_LIMIT_BUDGET':
        return tr('Проверьте остатки запросов, байтов и ограничения профиля.',
                  'Check the remaining requests, bytes and profile limits.')
    if reason in ('paused', 'cancelled', 'stopped'):
        return tr('Проверка прервана. Повторите команду, когда будете готовы.',
                  'Checking was interrupted. Repeat the command when ready.')
    return tr('Уменьшите --want или добавьте свои адреса в выбранную коллекцию.',
              'Reduce --want or add your own addresses to the selected collection.')


def _find(args, data, countries):
    started = time.monotonic()
    geo = geoip.CountryDB.load_optional(geoip.default_path(data)) if countries else None
    with maintenance.exclusive_lock(data / 'workbench.lock'), engine.Workbench(data) as wb:
        job, selected, config, minimum = _queue(wb, args, countries, geo, started)
        try:
            # Run this job only. run_pending could claim an unrelated queued task.
            outcome = jobrunner.JobRunner(data)._execute(wb, job)
        except BaseException:
            if wb.jobs().job(job.id).state in ('running', 'queued'):
                wb.jobs().pause(job.id, reason_code=jobs.CODE_INTERRUPTED)
            raise
        if outcome['state'] == 'failed':
            raise Refusal('check_failed')
        state = (wb.jobs().checkpoint(job.id, 'execution') or {}).get('state') or {}
        now = time.time()
        items = heapq.nsmallest(args.want, _accepted(wb, job, selected, config, minimum, now),
                                key=lambda item: (not item['reused'], item['proxy']))
        met = len(items) == args.want
        reason = state.get('stop_reason') or outcome['state']
        if not met and reason in ('complete', 'want_reached', 'succeeded'):
            reason = 'want_short_endpoint'
        balance = state.get('budget_remaining') or {}
        return dict(job_id=job.id, state=outcome['state'], requested=args.want, found=len(items),
                    missing=args.want - len(items), goal_met=met, stop_reason=reason,
                    countries=countries, protocol=args.protocol, eligible=len(selected),
                    checked=state.get('checked', 0), reused=sum(item['reused'] for item in items),
                    requests=state.get('requests', 0), bytes=state.get('bytes', 0),
                    elapsed_s=round(time.monotonic() - started, 3), as_of=now,
                    limits=dict(requests=args.max_requests, bytes=args.max_bytes, seconds=args.deadline,
                                workers=job.scope.budgets['workers'], rate=args.rate,
                                **({'max_items': args.max_items} if args.max_items is not None else {})),
                    budget_remaining={k: balance[k] for k in ('requests', 'bytes', 'seconds') if k in balance},
                    next_attempt_at=state.get('next_attempt_at'), items=items,
                    hint=None if met else _hint(reason, selected, countries))


def _batch_file(args, data, output):
    """Use exactly the batch HTTP request format, without starting an API server."""
    from proxy_workbench.web.api import v1 as apiv1
    from proxy_workbench.sites import integrity
    from ..own.search import match_batch as private_match_batch
    from proxy_workbench.base import route_policy

    if not math.isfinite(args.deadline) or args.deadline <= 0:
        raise Refusal('invalid_limit')
    source = _local(args.cached_batch)
    try:
        raw = integrity.read_reference(source, 64 * 1024, stable=True)
        body = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        groups = private_match_batch.selections(args.collection, body)
        if args.stable_only:
            for group in groups:
                group.stable_only = True
    except (apiv1.ApiError, integrity.IntegrityError, ValueError, RecursionError):
        raise Refusal('invalid_batch') from None
    with closing(db.connect(data / db.DB_FILENAME, read_only=True)) as conn:
        result = private_match_batch.read(engine.Workbench(data, conn=conn), groups, timeout=args.deadline)
    text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    if output is None:
        sys.stdout.write(text)
    else:
        write_new_file(output, text)
    return 0 if all(group['goal_met'] for group in result['groups']) else 1


def main(argv=None):
    try:
        argv = list(sys.argv[1:] if argv is None else argv)
        resume = any(word == '--resume' or word.startswith('--resume=') for word in argv)
        batch = sum(word.split('=', 1)[0] == '--cached-batch' for word in argv)
        inspect = sum(word.split('=', 1)[0] == '--inspect-plan' for word in argv)
        if inspect and (inspect != 1 or sum(word.split('=', 1)[0] == '--data' for word in argv) > 1):
            raise Refusal('invalid_arguments')
        if batch and (resume or batch != 1):
            raise Refusal('invalid_arguments')
        args = _parser(resume=resume, batch=bool(batch), inspect=bool(inspect)).parse_args(argv)
        if resume and args.advance is not None:
            if (len(args.advance) != 1 or not re.fullmatch('job-[0-9a-f]{16}', args.advance[0])
                    or sum(word.split('=', 1)[0] == '--resume' for word in argv) != 1):
                raise Refusal('invalid_advance')
            args.advance = args.advance[0]
        data = _local(args.data).resolve()
        if not (data / db.DB_FILENAME).is_file():
            raise Refusal('existing_database_required')
        if inspect:
            from . import quick_find_plan
            result = quick_find_plan.inspect(args, data)
            print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
            return 0
        countries = ()
        if not resume and not batch:
            if (not args.collection.strip() or not args.profile.strip() or args.profile == 'unprofiled'
                    or '@' in args.profile or not 1 <= args.profile_revision <= 2**31 - 1):
                raise Refusal('invalid_scope')
            if args.max_items is not None and not args.want <= args.max_items <= jobs.DEFAULT_MAX_QUEUE_ITEMS:
                raise Refusal('invalid_limit')
            if (not 1 <= args.workers <= 64 or not math.isfinite(args.rate) or not 0 < args.rate <= 100
                    or not 1 <= args.want <= jobs.DEFAULT_MAX_QUEUE_ITEMS or not 1 <= args.max_requests < 2**63
                    or not 1 <= args.max_bytes < 2**63 or not math.isfinite(args.deadline) or args.deadline <= 0):
                raise Refusal('invalid_limit')
            countries = geoip.parse_countries(','.join(args.country))
            if args.country and not countries:
                raise Refusal('invalid_country')
            if (args.cached_only and (args.plan or args.plan_only)
                    or not args.cached_only and (args.min_valid_seconds is not None
                                                 or args.max_latency_ms is not None or args.sort or args.stable_only)):
                raise Refusal('invalid_options')
            if (args.plan_only or args.pause_on_interruption) and not args.plan:
                raise Refusal('plan_file_required')
            if args.pause_on_interruption and (args.max_items or args.want) > jobs.PROTECTED_QUEUE_LIMIT:
                raise Refusal('protected_queue_size')
        output = _local(args.output) if args.output is not None else None
        if output is not None:
            if output.resolve().is_relative_to(data):
                raise Refusal('output_inside_data')
            if output.exists():
                raise Refusal('output_exists')
            if not output.parent.is_dir():
                raise Refusal('output_directory_missing')
        if batch:
            return _batch_file(args, data, output)
        approved = None
        if args.region_preset or args.region_key or args.region_revision or args.confirm_region:
            from . import quick_find_region
            approved = quick_find_region.approval(args, data)
        if not resume and args.cached_only:
            with closing(db.connect(data / db.DB_FILENAME, read_only=True)) as conn:
                result = cached(engine.Workbench(data, conn=conn), args, countries, cap=args.max_items or 5000,
                                min_valid_seconds=args.min_valid_seconds or 0, timeout=args.deadline,
                                max_latency_ms=args.max_latency_ms, sort=args.sort, stable_only=args.stable_only)
            if not result['goal_met'] and (args.sort or args.max_latency_ms is not None or args.stable_only):
                result['hint'] = tr('Недостаточно свежих совпадений. Проверьте фильтры и --max-items.',
                                    'Not enough fresh matches. Check the filters and --max-items.')
            else:
                result['hint'] = None if result['goal_met'] else tr(
                    'Свежих результатов недостаточно. Для новой проверки уберите --cached-only и --min-valid-seconds.',
                    'Not enough fresh results. To run checks, omit --cached-only and --min-valid-seconds.')
        elif resume or args.plan is not None:
            from . import quick_find_plan
            result = quick_find_plan.run(args, data, countries, output, approved=approved)
        else:
            result = _find(args, data, countries)
        if 'region' in result and (output is not None or not args.json and not result.get('planned_only')):
            region = result['region']
            print(f"{region['country']} r{region['revision']} — {region['warning']}", file=sys.stderr)
        if result.get('planned_only'):
            text = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
            if output is not None:
                write_new_file(output, text)
            else:
                sys.stdout.write(text)
            return 0
        text = (json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n' if args.json
                else ''.join(item['proxy'] + '\n' for item in result['items']))
        if output is not None:
            write_new_file(output, text)
        else:
            sys.stdout.write(text)
        if not args.json or output is not None:
            print(tr('Найдено {found} из {requested}. Повторно использовано {reused}. '
                     'Запросов {requests}, байтов {bytes}, время {elapsed_s} с.',
                     'Found {found} of {requested}. Reused {reused}. '
                     'Requests {requests}, bytes {bytes}, time {elapsed_s} s.').format(**result), file=sys.stderr)
            if result['hint']:
                print(result['hint'], file=sys.stderr)
            if 'can_resume' in result:
                print(tr('Осталось в очереди {pending}. Остаток запросов {requests}, байтов {bytes}, времени {seconds:.2f} с.',
                         'Pending {pending}. Remaining requests {requests}, bytes {bytes}, time {seconds:.2f} s.')
                      .format(pending=result['pending'], **result['budget_remaining']), file=sys.stderr)
                if (result.get('next_attempt_at')
                        and (result.get('can_resume') or not result.get('pause_on_interruption'))):
                    print(tr('Повтор не раньше (Unix)', 'Retry no earlier than (Unix)'),
                          result['next_attempt_at'], file=sys.stderr)
            if result.get('can_resume'):
                print(tr('Для продолжения используйте --resume с тем же файлом плана.',
                         'Continue with --resume and the same plan file.'), file=sys.stderr)
                if 'region' in result:
                    print(tr('Повторите параметры набора и --confirm-region.',
                             'Repeat the preset options and --confirm-region.'), file=sys.stderr)
        return 0 if result['goal_met'] else 1
    except KeyboardInterrupt:
        return 130
    except Refusal as exc:
        code = str(exc)
    except FileExistsError:
        code = 'output_exists'
    except jobs.Validation:
        code = 'invalid_profile_or_queue'
    except RuntimeError:
        code = 'workbench_busy'
    except Exception:
        # Profile configuration, transport exceptions and paths may be private.
        code = 'quick_find_failed'
    print(json.dumps({'error': code}), file=sys.stderr)
    return 2
