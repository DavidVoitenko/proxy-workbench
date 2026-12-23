"""Read-only private search estimates and process-local, single-use approvals."""
from __future__ import annotations

from contextlib import closing
from functools import lru_cache
import hashlib
import json
import re
import secrets
import sqlite3
import time
from typing import NamedTuple

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.jobs import store as jobs
from . import advance as private_find_advance
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.results import quick_find
from proxy_workbench.base.local_arguments import Refusal


def _encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def authorize(call, now):
    for permission in ('jobs.submit', 'read.results'):
        apiv1.require_permission(call.principal, permission, now)
    if 'advance_from' in call.body:
        apiv1.require_permission(call.principal, 'jobs.read', now)
    if call.principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    apiv1.require_scope(call.principal, 'collection', call.body.get('collection_id'))


def _conflict():
    return apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                          action='Request a new private search plan and review its limits.')


def _binding(call, token):
    return hashlib.sha256(_encoded([call.principal.key_id, token])).digest()


class _MemberPage(NamedTuple):
    # The boundary IDs are hashes. Never retain addresses or verdicts in a plan.
    request: bytes
    digest: bytes
    total: int
    excluded: dict
    bounds: tuple | None
    by_address: bool


def _pending_page(service, conn, call, version):
    """Reuse a pending preview only for the same key, request and pinned snapshot."""
    if version is None:
        return None
    key = _binding(call, call.body)
    now, tick = service.clock(), time.monotonic()
    with service._lock:
        for _, issued, expiry, deadline, stamp, page in reversed(service._private_find_plans.values()):
            if (stamp == version and page and page.request == key and issued <= now < expiry
                    and tick < deadline):
                break
        else:
            return None
    # BEGIN is deferred. Pin the snapshot before the second sample so a
    # concurrent change cannot combine old counts with a newly read queue.
    conn.execute('SELECT 1 FROM collections LIMIT 1').fetchone()
    return page if service._progress_version.sample(service.db_path) == version else None


def _members(wb, args, cap, deny, digest, deadline, *, geo=None, by_address=False, offset=0):
    """Keep only the approved prefix in memory, but account for every exclusion."""
    skipped = dict(origin=0, restricted_access=0, invalid=0, protocol=0,
                   unknown_country=0, country=0, denied=0, max_items=0)
    if offset:
        skipped['previous'] = 0
    items, selected = [], {}
    total = 0
    # The snapshot is pinned. An empty table cannot add a restriction or
    # supply a country, even for an address beyond the selected prefix.
    access, metadata = wb.conn.execute(
        'SELECT EXISTS(SELECT 1 FROM accesses), EXISTS(SELECT 1 FROM candidate_meta)').fetchone()
    restricted_sql = quick_find._restricted_member_sql(wb.conn) if access else '0'
    declared_sql = 'c.country' if metadata else 'NULL'
    join = 'LEFT JOIN candidate_meta c ON c.proxy=e.canonical' if metadata else ''
    source = ('endpoints e CROSS JOIN membership m' if by_address
              else 'membership m LEFT JOIN endpoints e')
    rows = wb.conn.execute(f"""
        SELECT m.endpoint_id,e.canonical,m.origin,m.added_at,{declared_sql},{restricted_sql}
        FROM {source} ON e.id=m.endpoint_id
        {join}
        WHERE m.collection_id=? ORDER BY e.canonical,m.endpoint_id""", (args.collection,))
    rows.row_factory = None
    # Country metadata repeats across rows. GeoIP lookups remain address-specific.
    country_code = lru_cache(maxsize=256)(quick_find._member_country)
    countries = frozenset(args.countries)
    prefixes = quick_find._protocol_prefixes(args.protocol) if args.protocol not in (None, 'all') else ()
    denied = deny.match if deny is not None and deny.rules else None
    # Bind ordered blocks including exclusions beyond the approved prefix.
    block = []
    for endpoint, address, origin, added, declared, restricted in rows:
        total += 1
        if total % 256 == 0 and time.monotonic() >= deadline:
            raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
        if len(block) == 256:
            digest.update(_encoded(block))
            block.clear()
        if origin not in ('manual', 'import'):
            reason = 'origin'
        elif restricted:
            reason = 'restricted_access'
        elif not quick_find._valid_member(endpoint, address):
            reason = 'invalid'
        else:
            reason = None
        if reason:
            block.append([endpoint, origin, added, declared, restricted])
            skipped[reason] += 1
            continue
        country = country_code(declared or (geo.country_of(address) if geo else None))
        block.append([endpoint, origin, added, declared, restricted, country])
        if prefixes and not address.startswith(prefixes):
            skipped['protocol'] += 1
        elif countries and country not in countries:
            skipped['unknown_country' if not country else 'country'] += 1
        elif denied and denied(address):
            skipped['denied'] += 1
        elif offset:
            skipped['previous'] += 1
            offset -= 1
        elif len(items) >= cap:
            skipped['max_items'] += 1
        else:
            items.append(jobs.QueueItem(endpoint, access_id=engine.PUBLIC_ACCESS_ID, access_revision=1))
            selected[address] = country
    if block:
        digest.update(_encoded(block))
    return total, skipped, items, selected


def _evidence(wb, args, config, minimum, deny, items, selected, digest, now, deadline):
    scope = core.Scope(args.collection, args.profile, args.profile_revision, engine.snapshot_network(config))
    policy = core.Policy(min_success=engine.policy_min_success(minimum),
                         strict=bool((config.get('reputation') or {}).get('strict')),
                         deny_match=deny.match if deny is not None else None)
    counts = dict(fresh_pass=0, fresh_rejected=0, expired=0, unusable=0, missing=len(items))
    expires = now + 60
    # Restrict the indexed reads before decoding even a compact result. This
    # also keeps a large unrelated profile out of the endpoint working set.
    for start in range(0, len(items), 400):
        if time.monotonic() >= deadline:
            raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
        endpoints = [item.endpoint_id for item in items[start:start + 400]]
        window = (','.join('?' for _ in endpoints), endpoints)
        rows = engine._scoped_measurements(wb.conn, args.profile, scope, engine.PUBLIC_ACCESS, policy,
                                           frozen=selected, compact=True, window=window)
        for address, row, endpoint, observation in rows:
            counts['missing'] -= 1
            verdict = core.admit(row, scope, engine.PUBLIC_ACCESS, policy, now)
            if verdict.time_state == core.TIME_EXPIRED:
                reason = 'expired'
            elif (verdict.time_state != core.TIME_OK or row.get('error') or row.get('error_code')
                  or verdict.observation_state == core.OBSERVATION_MISSING):
                reason = 'unusable'
            else:
                expires = min(expires, verdict.valid_until)
                accepted = (row.get('endpoint_id', endpoint) == endpoint and verdict.admitted
                            and engine.result_allowed(row, minimum, denylist=deny, strict=policy.strict))
                reason = 'fresh_pass' if accepted else 'fresh_rejected'
            counts[reason] += 1
            digest.update(_encoded([endpoint, observation, reason, row]))
    return counts, expires


def _require_release(data, pin):
    from proxy_workbench.proxies.results import quick_find_region

    try:
        quick_find_region.require_current(data, pin)
    except Refusal:
        raise _conflict() from None


def _snapshot(wb, args, cap, body, call, *, previous=None):
    now = wb.clock()
    deadline = time.monotonic() + (call.deadline_s or 15)
    created, raw, config, named, minimum = quick_find._search_profile(wb, args)
    # The protected worker always enforces the local denylist.
    local = 'region' in body or (config.get('reputation') or {}).get('local_enabled', True)
    deny = engine.load_local_denylist(wb.data) if local else None
    engine._require_readable_denylist(deny)
    db = wb.db_path.stat()
    revision = wb.conn.execute('SELECT revision FROM collections WHERE id=?', (args.collection,)).fetchone()[0]
    original = {key: value for key, value in body.items() if key != 'advance_from'}
    binding = hashlib.sha256(_encoded([call.principal.key_id, original, db.st_dev, db.st_ino,
                                       created, revision, raw, config, deny.digest if deny is not None else None]))
    digest = binding.copy()
    digest.update(_encoded(body))
    pin = None
    if 'region' in body:
        from proxy_workbench.proxies.results import quick_find_region
        selection = body['region']
        try:
            approved = quick_find_region.desktop_selection(wb.data, selection['country'], selection['revision'])
        except Refusal:
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                 action='Check the locally trusted publisher, current revision and expiry.') from None
        from . import resume as private_find_resume
        pin = approved[0]
        operator = private_find_resume.operator(wb, call.principal)
        digest.update(_encoded(operator))
    limits = quick_find._search_limits(args, cap, region=pin)
    if pin is not None:
        try:
            view = quick_find_region.review(approved, limits, config, named, minimum)
        except (Refusal, ValueError, TypeError, KeyError):
            if call.operation == 'checks.run':
                raise _conflict() from None
            raise apiv1.field_error('profile_id', 'incompatible with protected HTTPS checks or signed limits') from None
    if named is not None:
        for key, bound in (('max_requests', named.budget.max_probes), ('max_seconds', named.budget.max_duration_s)):
            if bound is not None:
                limits[key] = min(limits[key], bound)
    marker = dict(binding=binding.hexdigest(), want=args.want)
    request = _binding(call, body)
    if previous is not None and previous.request != request:
        previous = None
    offset, carried, spent = 0, [], None
    if 'advance_from' in body:
        marker['previous'] = body['advance_from']
        parent, offset, carried, spent = private_find_advance.previous(
            wb, marker['previous'], args, marker['binding'], limits, now, deadline,
            verified_prefix=previous.excluded.get('previous') if previous else None)
        digest.update(_encoded(carried))
    geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if args.countries else None
    # GeoIP can change outside SQLite. The ordered prefix reader also does
    # not apply a denylist, so use the full pass whenever rules are active.
    simple = geo is None and not (deny and deny.rules)
    if simple and previous is not None:
        member_hash, total, excluded = previous.digest, previous.total, previous.excluded.copy()
        by_address = previous.by_address
        items, selected = [], {}
        if previous.bounds:
            # The inclusive bounds already account for all prior queues and
            # exclusions. Revalidate each member and bind the actual queue below.
            members, selected = quick_find._cached_candidates(
                wb.conn, args, args.countries, None, cap, bounds=previous.bounds, by_address=by_address)
            items = [jobs.QueueItem(endpoint, access_id=engine.PUBLIC_ACCESS_ID, access_revision=1)
                     for endpoint in members]
        if len(items) + sum(excluded.values()) != total or excluded.get('previous', 0) != offset:
            raise _conflict()
    else:
        # Dense collections can stream the canonical index in queue order,
        # avoiding a full temporary sort. Keep sparse reads collection-first.
        size = wb.conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                               (args.collection,)).fetchone()[0]
        by_address = size > engine.CANDIDATE_PAGE and not wb.conn.execute(
            'SELECT 1 FROM endpoints LIMIT 1 OFFSET ?', (2 * size,)).fetchone()
        member_digest = hashlib.sha256()
        total, excluded, items, selected = _members(wb, args, cap, deny, member_digest, deadline,
                                                   geo=geo, by_address=by_address, offset=offset)
        if by_address and total != size:
            # A dangling membership has no index entry. Rebuild the digest
            # with the original LEFT JOIN so it still counts as invalid.
            by_address = False
            member_digest = hashlib.sha256()
            total, excluded, items, selected = _members(wb, args, cap, deny, member_digest, deadline,
                                                       geo=geo, offset=offset)
        member_hash = member_digest.digest()
    marker['members'] = member_hash.hex()
    if offset and (not items or marker['members'] != parent.get('members')):
        raise private_find_advance.conflict()
    digest.update(member_hash)
    # Bind the actual ordered queue independently of how the prefix was read.
    digest.update(_encoded([(item.endpoint_id, address, country)
                            for item, (address, country) in zip(items, selected.items(), strict=True)]))
    evidence, expires = _evidence(wb, args, config, minimum, deny, items, selected, digest, now, deadline)
    if carried:
        expires = min(expires, min(item['valid_until'] for item in carried))
    reusable = min(args.want, len(carried) + evidence['fresh_pass'])
    missing = args.want - reusable
    pending = len(items) - evidence['fresh_pass'] - evidence['fresh_rejected']
    report = dict(private_find=True, no_sources=True, collection_id=args.collection,
                  profile_id=args.profile, profile_revision=args.profile_revision,
                  countries=args.countries, protocol=args.protocol, want=args.want,
                  members=total, excluded=excluded, selected=len(items), evidence=evidence,
                  already_satisfied=reusable, missing=missing, needs_measurement=pending,
                  minimum_new_passes=missing, candidate_shortfall=max(0, missing - pending),
                  budget=limits, max_per_host=1)
    if pin is not None:
        if not items:
            if call.operation == 'checks.run':
                raise _conflict()
            raise apiv1.field_error('region', 'protected checks require an eligible private member')
        marker['operator'] = operator
        report['region'] = view
        expires = min(expires, pin['expires_at'])
        # The local release and trust anchor can change without a database write.
        _require_release(wb.data, pin)
    if offset:
        remaining = {key: limits['max_' + key] - cost for key, cost in spent.items()}
        goal = args.want - len(carried)
        limits['workers'] = min(limits['workers'], goal, remaining['requests'])
        report.update(advance_from=marker['previous'], carried=len(carried), queue_want=goal,
                      budget_remaining=remaining)
    digest.update(_encoded(report))
    if time.monotonic() >= deadline:
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
    if not now <= wb.clock() < expires:
        raise _conflict()
    bounds = (items[0].endpoint_id, items[-1].endpoint_id) if items else None
    summary = _MemberPage(request, member_hash, total, excluded.copy(), bounds, by_address) if simple else None
    return digest.digest(), dict(report, as_of=now, expires_at=expires), (
        (raw, config, minimum, total, items, selected), marker, spent, pin), summary


def preview(service, call, args, cap):
    """One read transaction. No schema initialization, queue, job or published data."""
    # Sample before opening the snapshot. A concurrent commit, even while
    # preview is running, must force a complete recount on confirmation.
    version = service._progress_version.sample(service.db_path)
    conn = service.connection()
    if conn is None:
        raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
    try:
        with closing(conn):
            conn.execute('BEGIN')
            wb = engine.Workbench(service.data, db_path=service.db_path, clock=service.clock, conn=conn)
            previous = _pending_page(service, conn, call, version)
            digest, report, _, summary = _snapshot(wb, args, cap, call.body, call, previous=previous)
    except Refusal as exc:
        if str(exc) == 'unknown_collection':
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404) from None
        raise apiv1.field_error('profile_id', 'select an active saved profile revision') from None
    except (jobs.Validation, ValueError):
        raise apiv1.field_error('profile_revision', 'saved profile or measurements unavailable') from None
    except (OSError, sqlite3.Error, engine.WorkbenchError):
        raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503) from None
    authorize(call, service.clock())
    return remember(service, call, report, digest, version=version, summary=summary)


def remember(service, call, report, digest, *, version=None, summary=None, resume=None):
    token = secrets.token_hex(24)
    key = _binding(call, token if resume is None else ['resume', resume, token])
    with service._lock:
        plans = service._private_find_plans
        if len(plans) >= 128:
            del plans[next(iter(plans))]
        plans[key] = (digest, report['as_of'], report['expires_at'], time.monotonic() + 60, version, summary)
    return dict(report, plan_id=token)


def claim(service, wb, call, *, resume=None):
    """Called after the durable replay lookup, under the same writer as submit."""
    token = call.body.get('plan_id')
    if not isinstance(token, str) or not re.fullmatch('[a-f0-9]{48}', token):
        raise apiv1.field_error('plan_id', 'expected a private search plan ID')
    key = _binding(call, token if resume is None else ['resume', resume, token])
    with service._lock:
        saved = service._private_find_plans.pop(key, None)
    if saved is None:
        raise _conflict()
    _, issued, expiry, deadline, _, _ = saved
    if not issued <= wb.clock() < expiry or time.monotonic() >= deadline:
        raise _conflict()
    return saved


def consume(service, wb, call, args, cap, body):
    expected, issued, expiry, deadline, version, summary = claim(service, wb, call)
    try:
        # Under BEGIN IMMEDIATE no other writer can invalidate this sample.
        # Always reread evidence: future measurements can become current
        # without a database write or the plan reaching its expiry.
        if version is None or wb.conn.total_changes or service._progress_version.sample(wb.db_path) != version:
            summary = None
        actual, report, (prepared, marker, spent, pin), _ = _snapshot(wb, args, cap, body, call, previous=summary)
    except (Refusal, jobs.Validation, ValueError, engine.WorkbenchError):
        raise _conflict() from None
    if (not secrets.compare_digest(expected, actual) or not issued <= wb.clock() < expiry
            or time.monotonic() >= deadline):
        raise _conflict()
    authorize(call, wb.clock())
    if spent:
        args.want = report['queue_want']
        args.workers = report['budget']['workers']
    return prepared, (issued, expiry, deadline), marker, spent, pin


def before_commit(call, wb, lease, pin):
    """Queue insertion can cross a measurement expiry or a release update."""
    issued, expiry, deadline = lease
    if pin is not None:
        _require_release(wb.data, pin)
    now = wb.clock()
    authorize(call, now)
    if not issued <= now < expiry or time.monotonic() >= deadline:
        raise _conflict()
