"""Request-local reuse for several saved selections of one private collection."""
from __future__ import annotations

from itertools import islice
import math
import sqlite3
import time

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.results import quick_find
from proxy_workbench.base.local_arguments import Refusal


def selections(collection_id, body):
    """Resolve the same bounded batch for Desktop, CLI and the local API."""
    from .api import _saved_filters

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


def _country_rows(conn, first, countries, geo, cap, unfiltered):
    # Only declared labels can be reused here. In particular a missing
    # label in an unfiltered group says nothing about a GeoIP lookup.
    after = None
    if unfiltered and geo is None:
        prefix, labels = unfiltered
        codes = frozenset(countries)
        for endpoint, address in prefix.items():
            country = labels[address]
            if country in codes:
                yield endpoint, address, country
            after = address
    yield from quick_find._cached_member_rows(conn, first, countries, geo, cap, resume_after=after)


def _dense_collection(conn, collection, groups):
    # A legacy access list would require another full scan each time a
    # country drops out. Keep the original protocol queries in that case.
    if not quick_find._has_access_index(conn) and conn.execute('SELECT 1 FROM accesses LIMIT 1').fetchone():
        return False
    # Disjoint scheme ranges can use the canonical index throughout when
    # most endpoints are local. Bound even the density probe by the request.
    budget = 4 * sum(g.max_items for g in groups)
    size, = conn.execute('SELECT count(*) FROM (SELECT 1 FROM membership WHERE collection_id=? LIMIT ?)',
                         (collection, budget)).fetchone()
    return size > engine.CANDIDATE_PAGE and not conn.execute(
        'SELECT 1 FROM endpoints LIMIT 1 OFFSET ?', (2 * size,)).fetchone()


def _scheme_prefixes(conn, groups, geo, deadline):
    """Fill all-protocol and narrower groups together in canonical order."""
    broad = next(group for group in groups if group.protocol == 'all')
    members = {}
    prefixes = {(g.protocol, g.countries): ({}, {}) for g in groups}
    # Each valid canonical address starts with one exact scheme. Both
    # socks5:// and socks5h:// contribute to the same SOCKS5 limit.
    for scheme in sorted(engine.SCHEMES):
        protocol = engine.PROTOCOL_ALIASES.get(scheme, scheme)
        after = None
        while True:
            by_country = {}
            unfiltered = []
            remaining = 0
            for group in groups:
                if group.protocol not in ('all', protocol):
                    continue
                prefix, labels = prefixes[group.protocol, group.countries]
                if len(prefix) == group.max_items:
                    continue
                remaining += group.max_items - len(prefix)
                entry = group.max_items, prefix, labels
                if not group.countries:
                    unfiltered.append(entry)
                for code in group.countries:
                    by_country.setdefault(code, []).append(entry)
            if not remaining:
                break
            if time.monotonic() >= deadline:
                raise Refusal('deadline')
            for targets in by_country.values():
                targets.extend(unfiltered)
            countries = () if unfiltered else by_country
            rows = quick_find._cached_member_rows(conn, broad, countries, geo, remaining, by_address=True,
                                                  resume_after=after, scheme=scheme)
            for endpoint, address, country in rows:
                members[endpoint] = address
                filled = False
                for limit, prefix, labels in by_country.get(country, unfiltered):
                    prefix[endpoint] = address
                    labels[address] = country
                    if len(prefix) == limit:
                        filled = True
                if filled:
                    # Resume strictly after the last shared row. When a common
                    # country fills, the tail can use the rare-country index.
                    after = address
                    break
            else:
                break
    return members, prefixes


def _prefixes(wb, groups, geo, deadline):
    """Split an ordered country scan into independently capped eligible prefixes."""
    selections = {}
    members = {}
    plans = {}
    for group in sorted(groups, key=lambda group: group.max_items):
        # The largest prefix covers every smaller request for the same members.
        plans.setdefault((group.protocol, bool(group.countries)), {})[group.countries] = group
    protocols = {protocol for protocol, _ in plans}
    # A missing declared label is different from a GeoIP fallback. Keep
    # those two reads separate when both are needed in the same request.
    if ('all' in protocols and len(protocols) > 1 and any(g.countries for g in groups)
            and (geo is None or all(g.countries for g in groups))):
        if time.monotonic() >= deadline:
            raise Refusal('deadline')
        combined = [group for plan in plans.values() for group in plan.values()]
        if _dense_collection(wb.conn, groups[0].collection, combined):
            return _scheme_prefixes(wb.conn, combined, geo, deadline)
    # Read broader prefixes first, regardless of the requested output order.
    for protocol, filtered in sorted(plans, key=lambda key: (key[0] != 'all', key[1])):
        if time.monotonic() >= deadline:
            raise Refusal('deadline')
        plan = plans[protocol, filtered]
        if protocol != 'all':
            schemes = quick_find._protocol_prefixes(protocol)
            for countries, group in list(plan.items()):
                broad = selections.get(('all', countries))
                # A complete, already approved prefix in the right protocol
                # is also the first such prefix in the narrower scan.
                if (broad and len(broad[0]) >= group.max_items
                        and all(address.startswith(schemes) for address in broad[0].values())):
                    selections[protocol, countries] = broad
                    del plan[countries]
            if not plan:
                continue
        # An unfiltered GET reports declared countries only, even when a
        # different group in the same request needs the GeoIP fallback.
        first = next(iter(plan.values()))
        unfiltered = selections.get((protocol, ()))
        if not filtered or (len(plan) == 1 and (not unfiltered or geo is not None)):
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
        rows = _country_rows(wb.conn, first, countries, geo, cap, unfiltered)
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


def _rank(prefix, groups, hints, now):
    """Sort once for one address prefix and one ordering, retaining all possible winners."""
    fastest = groups[0].sort == 'latency'
    after = now + min(group.min_valid_seconds for group in groups)
    maximum = max(group.max_latency_ms or math.inf for group in groups)
    limit = max(group.max_items for group in groups)
    ranked = []
    for endpoint, address in islice(prefix.items(), limit):
        bound = hints.get(endpoint)
        if bound is None or -bound[1] <= after or bound[0] > maximum:
            continue
        key = bound if fastest else bound[1:]
        ranked.append((*key, address, endpoint))
    ranked.sort()
    return ranked


def _narrow(ranked, prefix, group, hints, now):
    # Membership was capped in canonical order before ranking, including
    # expired and unmeasured addresses. Never cap the sorted rows instead.
    last = None
    if len(prefix) > group.max_items:
        last = next(islice(prefix.values(), group.max_items - 1, None))
    after = now + group.min_valid_seconds
    maximum = group.max_latency_ms or math.inf
    for row in ranked:
        if last is None or row[-2] <= last:
            latency, expiry = hints[row[-1]]
            if -expiry > after and latency <= maximum:
                yield row


def _ordered(group, prefix, countries, ranked, now, admit):
    fastest = group.sort == 'latency'

    def read(page, cutoff):
        # Admission is independent of request-specific ranking and filters.
        # Apply even the ceiling only to the actual winning observation.
        for item in admit(page, countries, group.stable_only):
            if _fits(group, item, now):
                yield item

    key = quick_find._cached_latency_key if fastest else None
    return quick_find._ordered_matches(islice(prefix, group.max_items), ranked, read, group.want, key)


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
                from proxy_workbench.proxies.results.result_stability import PrivateRatings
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

            plans = {}
            orders = {}
            if hints is not None:
                for group in groups:
                    prefix, _ = selections[group.protocol, group.countries]
                    plans.setdefault((id(prefix), group.sort), []).append(group)
            streams = []
            for group in groups:
                prefix, countries = selections[group.protocol, group.countries]
                key = id(prefix), group.sort
                ranked = None
                if hints is not None:
                    if key not in orders:
                        orders[key] = _rank(prefix, plans[key], hints, now)
                    ranked = orders[key]
                    if len(plans[key]) > 1:
                        ranked = _narrow(ranked, prefix, group, hints, now)
                ordered = _ordered(group, prefix, countries, ranked, now, admit)
                streams.append((group, min(len(prefix), group.max_items), countries, ordered, []))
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
