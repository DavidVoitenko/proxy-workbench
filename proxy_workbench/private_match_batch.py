"""Request-local reuse for several saved selections of one private collection."""
from __future__ import annotations

from itertools import islice
import math
import sqlite3
import time

from . import apiv1, core, db, geoip, proxytool as engine, quick_find
from .source_assessment import Refusal


def selections(collection_id, body):
    """Resolve the same bounded batch for Desktop, CLI and the local API."""
    from .private_find_api import _saved_filters

    body = apiv1.validate_match_batch(body)
    groups = []
    for index, group in enumerate(body['groups']):
        try:
            groups.append(_saved_filters(collection_id, dict(group, profile_id=body['profile_id'],
                                                              profile_revision=body['profile_revision'])))
        except apiv1.ApiError as exc:
            if exc.details.get('field') != 'profile_id':
                exc.details['where'] = f'groups[{index}]'
            raise
    return groups


def _prefixes(wb, groups, geo, deadline):
    """Split an ordered country scan into independently capped eligible prefixes."""
    selections = {}
    members = {}
    plans = {}
    for group in sorted(groups, key=lambda group: group.max_items):
        # The largest prefix covers every smaller request for the same members.
        plans.setdefault((group.protocol, bool(group.countries)), {})[group.countries] = group
    for (protocol, filtered), plan in plans.items():
        if time.monotonic() >= deadline:
            raise Refusal('deadline')
        # An unfiltered GET reports declared countries only, even when a
        # different group in the same request needs the GeoIP fallback.
        first = next(iter(plan.values()))
        if len(plan) == 1:
            prefix, labels = quick_find._cached_candidates(
                wb.conn, first, first.countries, geo if filtered else None, first.max_items)
            selections[protocol, first.countries] = prefix, labels
            members.update(prefix)
            continue

        countries = sorted(set().union(*plan))
        by_country = {code: [] for code in countries}
        for group in plan.values():
            prefix, labels = {}, {}
            selections[protocol, group.countries] = prefix, labels
            for code in group.countries:
                by_country[code].append((group.max_items, prefix, labels))
        remaining = len(plan)
        cap = sum(group.max_items for group in plan.values())
        rows = quick_find._cached_member_rows(wb.conn, first, countries, geo, cap)
        for endpoint, address, country in rows:
            for limit, prefix, labels in by_country[country]:
                if len(prefix) < limit:
                    members[endpoint] = prefix[endpoint] = address
                    labels[address] = country
                    if len(prefix) == limit:
                        remaining -= 1
            if not remaining:
                break
    return members, selections


def _hints(conn, identity, members, now, started, timeout, *, poll_at=None):
    """Scan only the union of approved prefixes. A hint can never admit a row."""
    if len(members) < 32 or sqlite3.sqlite_version_info < (3, 38):
        return None
    rows = quick_find._hint_rows(conn, identity, members, started, timeout,
                                 quick_find._latency_fields(poll_at), poll_at=poll_at, valid_after=now)
    hints = {}
    for endpoint, token, timing, observed in rows:
        bound = quick_find._latency_bound(token, timing, observed, now, poll_at, None)
        if bound is not None:
            hints[endpoint] = bound
    return hints


def _fits(group, item, at):
    return (item['valid_until'] > at + group.min_valid_seconds
            and (group.max_latency_ms is None or item.get('latency_ms', math.inf) <= group.max_latency_ms))


def _ordered(group, prefix, countries, hints, now, admit):
    fastest = group.sort == 'latency'
    maximum = group.max_latency_ms
    after = now + group.min_valid_seconds
    ids = list(islice(prefix, group.max_items))
    ranked = None
    if hints is not None:
        ranked = []
        for endpoint in ids:
            bound = hints.get(endpoint)
            if bound is None or -bound[1] <= after or (maximum is not None and bound[0] > maximum):
                continue
            key = bound if fastest else bound[1:]
            ranked.append((*key, prefix[endpoint], endpoint))
        ranked.sort()

    def read(page, cutoff):
        # Admission is independent of request-specific ranking and filters.
        # Apply even the ceiling only to the actual winning observation.
        for item in admit(page, countries, group.stable_only):
            if _fits(group, item, now):
                yield item

    key = quick_find._cached_latency_key if fastest else None
    return len(ids), quick_find._ordered_matches(ids, ranked, read, group.want, key)


def _group_result(group, eligible, countries, items):
    missing = group.want - len(items)
    result = dict(requested=group.want, found=len(items), missing=missing, goal_met=not missing,
                  eligible=eligible, max_items=group.max_items, min_valid_seconds=group.min_valid_seconds,
                  reused=len(items), countries=list(group.countries), protocol=group.protocol, items=[])
    if group.stable_only:
        result['stable_only'] = True
    if group.sort:
        result['sort'] = group.sort
    if group.max_latency_ms is not None:
        result['max_latency_ms'] = group.max_latency_ms
    for item in items:
        row = dict(item, country=countries[item['proxy']])
        if not group.sort and group.max_latency_ms is None:
            row.pop('latency_ms', None)
        result['items'].append(row)
    return result


def _explain(result, group, ratings, prefix, admitted, at):
    # The boundary can precede every winner's expiry when a rejected address
    # becomes eligible. Keep it separate from measurement and per-item lifetimes.
    if math.isfinite(ratings.until):
        result['history_until'] = ratings.until
    for item in result['items']:
        item['stability'] = ratings.summaries[item['proxy']]
    if result['missing']:
        # A short group exhausted its candidates, so its ordinary matches are
        # all in the shared cache. Never infer totals from a truncated top N.
        ordinary = sum(1 for proxy in islice(prefix.values(), group.max_items)
                       if (item := admitted.get(proxy)) is not None and _fits(group, item, at))
        result['excluded'] = dict(measurement=result['eligible'] - ordinary, stability=ordinary - result['found'])


def read(wb, groups, *, timeout, poll=None, principal=None, explain_stability=False):
    """Read one authorized profile, one policy and one snapshot for the whole request."""
    started = time.monotonic()
    deadline = started + timeout
    first = groups[0]
    conn = wb.conn
    conn.execute('BEGIN')
    conn.set_progress_handler(lambda: time.monotonic() >= deadline, 10000)
    try:
        _, _, config, _, minimum = quick_find._search_profile(wb, first)
        identity = core.Scope(first.collection, first.profile, first.profile_revision, engine.snapshot_network(config))
        policy, denylist = quick_find._policy(wb, config, minimum)
        geo = geoip.CountryDB.load_optional(geoip.default_path(wb.data)) if any(g.countries for g in groups) else None
        unique = tuple(db.primary_key(conn, 'results')) == db.RESULTS_KEY
        if poll is not None and poll.unchanged(wb, identity, policy, minimum, geo, denylist, 0, current=unique):
            return None
        members, selections = _prefixes(wb, groups, geo, deadline)
        need_history = any(group.stable_only for group in groups)

        def streams_at(now):
            ratings = None
            if need_history:
                from .result_stability import PrivateRatings
                ratings = PrivateRatings(conn, config, identity, now, principal, explain=explain_stability)
            # A future-dated observation can become eligible while another
            # request waits. Make sure ordinary admission gets to see it.
            poll_at = now if poll is not None and poll.stable else None
            hints = _hints(conn, identity, members, now, started, timeout, poll_at=poll_at) if unique else None
            admitted = {}

            def admit(ids, countries, stable_only):
                if time.monotonic() >= deadline:
                    raise Refusal('deadline')
                pending = [endpoint for endpoint in ids if members[endpoint] not in admitted]
                # The ordinary reader resolves legacy recency first. Cache only
                # its public projection or a miss, never the measurement payload.
                for endpoint in pending:
                    admitted[members[endpoint]] = None
                for window in quick_find._saved_windows(conn, pending):
                    for item in quick_find._matches(wb, identity, countries, policy, denylist, minimum, now, window,
                                                    members=members if unique else None, include_latency=True,
                                                    poll=poll, ratings=ratings):
                        admitted[item['proxy']] = item
                stable = ratings.select(ids) if stable_only else None
                for endpoint in ids:
                    item = admitted[members[endpoint]]
                    if item is not None and (stable is None or endpoint in stable):
                        yield item

            streams = []
            for group in groups:
                prefix, countries = selections[group.protocol, group.countries]
                eligible, ordered = _ordered(group, prefix, countries, hints, now, admit)
                streams.append((group, eligible, countries, ordered, []))
            return streams, ratings, admitted

        # Reading the last group can age out an earlier winner. Refill
        # from that same snapshot and check all groups against one clock.
        at = wb.clock()
        streams, ratings, admitted = streams_at(at)
        while True:
            for group, _, _, ordered, items in streams:
                fresh = (row for row in ordered if row['valid_until'] > at + group.min_valid_seconds)
                items.extend(islice(fresh, group.want - len(items)))
            current = wb.clock()
            if current < at or time.monotonic() >= deadline:
                raise Refusal('deadline')
            at = current
            if ratings is not None and at >= ratings.until:
                # A previously rejected row can now outrank a whole group.
                # Re-evaluate the same approved prefixes on the pinned snapshot.
                streams, ratings, admitted = streams_at(at)
                continue
            refill = False
            for group, _, _, _, items in streams:
                valid = [item for item in items if item['valid_until'] > at + group.min_valid_seconds]
                if len(valid) < len(items):
                    items[:] = valid
                    refill = True
            if not refill:
                break
        if poll is not None and ratings is not None:
            poll.history_until = ratings.until
        results = []
        for group, eligible, countries, _, items in streams:
            result = _group_result(group, eligible, countries, items)
            if explain_stability and group.stable_only:
                prefix, _ = selections[group.protocol, group.countries]
                _explain(result, group, ratings, prefix, admitted, at)
            results.append(result)
        return dict(cached_only=True, collection_id=first.collection, profile_id=first.profile,
                    profile_revision=first.profile_revision, as_of=at, elapsed_s=round(time.monotonic() - started, 3),
                    requests=0, bytes=0, groups=results)
    except sqlite3.OperationalError as exc:
        if getattr(exc, 'sqlite_errorcode', None) == sqlite3.SQLITE_INTERRUPT:
            raise Refusal('deadline') from None
        raise
    finally:
        conn.set_progress_handler(None, 0)
        conn.rollback()
