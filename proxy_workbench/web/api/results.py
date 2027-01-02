"""Scope-aware result selection, numeric bounds, paging and detail for /v1."""
from __future__ import annotations

import math
import random
import sqlite3
from bisect import bisect_right
from itertools import islice
from operator import and_

from proxy_workbench.proxies.checks import anonymity
from . import stability as api_stability, v1 as apiv1
from proxy_workbench.proxies.checks.geography import geoip
from .export_view import _SCOPE_FIELDS
from .page_rows import _LatencyBound, _MaskedRows, _ThresholdMask, _age_cutoff
from .query import _SORT_KEYS, _flag, country_selected
from .service import _scope_values
from proxy_workbench.base.i18n import tr
from proxy_workbench.proxies.checks.engine import PROTOCOLS


class ResultOperationsMixin:
    """Apply the current caller scope before slicing and rendering results."""

    @staticmethod
    def _result_stream(status, stability):
        stream = f'generation:{status.get("generation") or "none"}'
        return stream if stability is None else stream + ':stable:' + stability

    def _result_page(self, call, rows, status, *, now, limit=None, epoch=None, stability=None):
        from .server import _copy_page_items
        limit = min(int(limit or call.query.get('limit') or 100), 1000)
        # The cursor is the only way a caller can ask for the next page; the
        # page used to be read from an ``offset`` no route declares, so
        # following ``next_cursor`` returned the first page again forever.
        offset = self._offset(call)
        stream_id = self._result_stream(status, stability)
        if stability is not None and epoch is not None:
            epoch = (epoch, stability)
        page = self.page(rows, stream_id, offset, limit)
        with_age = call.query.get('include_age') is not False
        if epoch is not None and status.get('reader_state') == 'ok' and call.path:
            # Only the actual selected page qualifies. Moving age filters can
            # change its rows or total even without a new publication.
            version = (epoch, repr(now) if with_age and page['items'] else None, page['total'],
                       tuple(map(id, page['items'])))
            if type(call) is apiv1._ConditionalResultsCall:
                # The validator keeps only version, never these borrowed rows.
                # Preserve the JSON field order, including on an ETag miss.
                selected, page['items'] = page['items'], None
                page = apiv1.ResultPage(page, version, lambda: _copy_page_items(selected, now, with_age))
            else:
                page = apiv1.ResultPage(page, version)
        if page['items'] is not None:
            page['items'] = _copy_page_items(page['items'], now, with_age)
        page['generation'] = status.get('generation')
        page['state'] = status.get('state')
        page['state_detail'] = status.get('state_detail')
        page['expires_at'] = status.get('expires_at')
        return page

    def _freshness_view(self, query):
        """Which freshness views a request asked for, from the declared parameters.

        The route declares ``include_stale`` and ``include_unknown`` (the shared contract: "the unknown and stale modes are explicit parameters, not a silent
        exclusion of rows").  It never declared a ``freshness`` parameter, so
        reading one here used to read a value that could not arrive: expired and
        unknown rows were unreachable over ``/v1`` no matter what the caller
        asked for.  The two flags are the documented spelling, and asking for
        neither is still fresh rows only.
        """
        wanted = {'fresh'}
        if _flag(query, 'include_stale'):
            wanted.add('expired')
        if _flag(query, 'include_unknown'):
            wanted.add('unknown')
        return wanted

    def _selected_rows(self, call):
        """The published rows one results query selects, filtered, guarded and sorted.

        ``results.list`` declares a dozen filters and a sort; the handler read
        two of them (protocol and country) and answered 200 for the rest, so
        ``max_latency_ms=100`` or ``sort=speed`` returned the same rows as no
        parameter at all (F07: a parameter is never silently ignored).
        """
        from .server import _MAX_BROAD_ROWS, _MIN_RANK_ROWS, sort_rows, time
        query = call.query or {}
        # Use the same instant for the request's age cutoff and its displayed
        # ages, while retaining the service's independently injectable clock.
        clock = self.clock() if self.clock is not time.time else None
        view, now = self.exports._timed_view()
        if clock is None:
            clock = now
        status = view.status
        wanted = query.get('generation')
        if wanted and wanted != status.get('generation'):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'generation': wanted,
                                          'published': status.get('generation')},
                                 action=tr('читайте опубликованное поколение',
                                           'read the published generation'))
        views = self._freshness_view(query)
        protocol = query.get('protocol')
        indexed = protocol if protocol in PROTOCOLS and protocol != 'all' else None
        allowed = _scope_values(call.principal, 'collections')
        # Every row of this generation inside the key's scope: the per-row
        # collection check could not remove anything.
        in_scope = allowed is None or view.all_collections_allowed(allowed)
        try:
            countries = geoip.parse_countries(str(query['country'])) if query.get('country') else ()
        except ValueError:
            raise apiv1.field_error('country', tr('ожидаются двухбуквенные коды стран, например DE,NL',
                                                  'two-letter country codes are expected, for example DE,NL')) from None
        # A legacy table can contain non-numeric or NaN sort keys. Keep
        # its original sort-before-filter order even for a single country.
        if views == {'fresh'} and (not countries or status.get('reader_state') == 'ok'):
            # Same rows and order as filtering ``ordered(sort)`` by protocol,
            # without one pass over the whole generation per page.
            country = countries[0] if len(countries) == 1 else None
            if len(countries) > 1:
                rows = view.country_union(query.get('sort'), indexed, countries)
            else:
                sort = query.get('sort')
                large = view.large_candidates(sort, indexed, country, query)
                if large is not None:
                    key, candidates = large
                    # For a selective query, sort only the matches. A broad
                    # query still builds the reusable order for later pages.
                    filters = dict(query, country=None, max_age_seconds=None)
                    age = query.get('max_age_seconds')
                    threshold = len(candidates) // 8
                    use_positions = sort in ('speed', 'quality') and len(candidates) <= _MAX_BROAD_ROWS
                    # Probe with the usual filter. A narrow query needs
                    # neither a mask nor temporary columns for the full order.
                    fuse = (use_positions and in_scope and age is not None and query.get('min_mbps')
                            and query.get('max_latency_ms') is None and not _flag(query, 'exclude_hosting')
                            and not query.get('collection_id') and not query.get('profile_id')
                            and query.get('profile_revision') is None and query.get('anonymity') in (None, '', 'any'))
                    if fuse:
                        matched = view.repeated_throughput(key, float(query['min_mbps']), float(age), clock)
                        if matched is not None:
                            return matched, view, now
                    selected = self._filter_rows(candidates, filters, now=clock,
                                                 fresh_age=None if age is None else float(age),
                                                 allowed_collections=None if in_scope else allowed,
                                                 max_matches=threshold if fuse or not use_positions else None)
                    if selected is not None and len(selected) <= threshold and view.finite_sort(sort):
                        return sort_rows(selected, sort), view, now
                    if use_positions:
                        if selected is None:
                            matched = view.throughput_matches(key, candidates, sort, float(query['min_mbps']),
                                                              float(age), clock)
                        else:
                            matched = view.broad_matches(key, candidates, sort, selected)
                        if matched is not None:
                            return matched, view, now
                rows = view.selection(sort, indexed, country)
            if indexed:
                query = dict(query, protocol=None)
            combined = (len(rows) >= _MIN_RANK_ROWS and status.get('reader_state') == 'ok'
                        and query.get('max_age_seconds') is not None and query.get('min_mbps')
                        and query.get('max_latency_ms') is not None)
            if rows and in_scope and (not combined or view.uniform_scope_match(query) is True):
                bounded = self._latency_bound(view, rows, query, indexed, countries, clock=clock)
                if bounded is not None:
                    return bounded, view, now
            elif rows and status.get('reader_state') == 'ok' and query.get('max_age_seconds') is not None:
                # The numeric index is always the full published order. Apply
                # this request's scope to surviving positions before counting
                # or slicing, even if none of the numeric bounds removed rows.
                scope = {field: query[field] for field in _SCOPE_FIELDS if field in query}
                numeric = {k: v for k, v in query.items() if k not in _SCOPE_FIELDS}
                bounded = self._latency_bound(view, rows, numeric, indexed, countries, clock=clock,
                                              scoped=True)
                if bounded is not None:
                    if isinstance(bounded, _MaskedRows):
                        # Apply the same guard to each distinct group, before
                        # counting even a single match. Only this request owns
                        # the intersection. The groups are disjoint.
                        groups = self._filter_rows(bounded.groups, scope, now=clock, allowed_collections=allowed)
                        bounded.mask &= sum(group['mask'] for group in groups)
                        return bounded, view, now
                    rows = self._filter_rows(bounded, scope, now=clock, allowed_collections=allowed)
                    return rows, view, now
            countries = ()
        elif views == {'fresh'}:
            rows = view.ordered(query.get('sort'))
        else:
            rows = view.history_order(views, query.get('sort'), indexed)
            if indexed:
                query = dict(query, protocol=None)
        if countries:
            rows = view.by_country(rows, countries)
        if query.get('country'):
            query = dict(query, country=None)
        fresh_age = None
        if views == {'fresh'} and query.get('max_age_seconds') is not None:
            # Fresh rows already have numeric timestamps. Test the moving
            # cutoff in the same pass as the remaining filters and scope.
            fresh_age = float(query['max_age_seconds'])
            query = dict(query, max_age_seconds=None)
        other_filters = (query.get('protocol') not in (None, '', 'all')
                         or query.get('max_latency_ms') is not None or query.get('min_mbps')
                         or _flag(query, 'exclude_hosting') or query.get('max_age_seconds') is not None)
        collection = query.get('collection_id')
        profile = query.get('profile_id')
        revision = query.get('profile_revision')
        filter_anonymity = query.get('anonymity') not in (None, '', 'any')
        if other_filters or collection or profile or revision is not None or filter_anonymity:
            if not other_filters and fresh_age is None and rows and views == {'fresh'}:
                if in_scope:
                    matches = view.uniform_scope_match(query)
                    if matches is not None:
                        return (rows if matches else ()), view, now
                if (status.get('reader_state') == 'ok' and collection and profile
                        and revision is not None and not filter_anonymity):
                    if allowed is not None and collection not in allowed:
                        return (), view, now
                    return view.exact_scope(rows, collection, profile, int(revision)), view, now
            rows = self._filter_rows(rows, query, now=clock, fresh_age=fresh_age,
                                     allowed_collections=None if in_scope else allowed)
            return rows, view, now
        if fresh_age is not None:
            rows = [row for row in rows if clock - row['checked_at'] <= fresh_age
                    and (in_scope or row.get('collection_id') in allowed)]
            return rows, view, now
        if in_scope:
            return rows, view, now
        return self._guard_objects(rows, call, 'collection_id', 'collections'), view, now

    @staticmethod
    def _latency_bound(view, rows, query, protocol, countries, clock=None, *, scoped=False):
        """Apply bounds to a fresh order. Callers must still enforce any remaining scope."""
        from .server import _AgeBound, _MAX_MEASUREMENT_ROWS, _MIN_RANK_ROWS, compress
        bound = query.get('max_latency_ms')
        minimum = query.get('min_mbps')
        max_age = query.get('max_age_seconds')
        if ((bound is None and not minimum and max_age is None)
                or query.get('protocol') not in (None, '', 'all')):
            return None
        if (query.get('collection_id') or query.get('profile_id')
                or query.get('profile_revision') is not None
                or query.get('anonymity') not in (None, '', 'any')):
            # An affirmative verdict on every fresh row also covers the
            # selected countries and protocol. Never index a filtered subset
            # under the key of the full order.
            if (view.status.get('reader_state') != 'ok'
                    or view.uniform_scope_match(query) is not True):
                return None
        if bound is not None:
            bound = float(bound)
            if not math.isfinite(bound):
                return None
        sort = query.get('sort')
        exclude_hosting = _flag(query, 'exclude_hosting')
        if not minimum and exclude_hosting:
            return None
        if minimum:
            ceiling = -float(minimum)
            if not math.isfinite(ceiling) or view.status.get('reader_state') != 'ok':
                return None
        # A malformed key in another country can leave the selected
        # measurements out of order. Prefix searches would then miscount.
        if len(countries) > 1 and (
                view.status.get('reader_state') != 'ok' or not view.can_sort_subset(sort)):
            return None
        checked = None
        cutoff = None
        columns = None
        lat_column = None
        groups = None
        if max_age is not None:
            if clock is None:
                return None
            cutoff = _age_cutoff(clock, max_age)
            if cutoff is None:
                return None
            if (minimum or (bound is not None and len(countries) > 1)) and len(rows) > _MAX_MEASUREMENT_ROWS:
                return None
            timestamps = None
            if minimum or (bound is not None and len(countries) > 1):
                fused = view._checked_and_measurements(
                    rows, sort, protocol, countries,
                    exclude_hosting=exclude_hosting if minimum else False,
                    cutoff=cutoff,
                    scoped=scoped and minimum and bound is not None and len(rows) >= _MIN_RANK_ROWS,
                )
                if fused is not None:
                    timestamps, columns, groups = fused
            elif bound is not None:
                fused = view._checked_and_latencies(rows, sort, protocol, countries, cutoff=cutoff)
                if fused is not None:
                    timestamps, lat_column = fused
            if timestamps is None:
                timestamps = view.checked_times(rows, sort, protocol, countries)
                if timestamps is None:
                    return None
            column, oldest, newest = timestamps
            if cutoff > newest:
                return ()
            if cutoff > oldest:
                checked = column
            elif bound is None and not minimum:
                return rows
        if minimum:
            if columns is None:
                columns = view.measurement_columns(rows, sort, protocol, countries,
                                                   exclude_hosting=exclude_hosting)
            if columns is None:
                return None
            if bound is not None and cutoff is not None and len(rows) >= _MIN_RANK_ROWS:
                key = (sort if sort in _SORT_KEYS else None, protocol, countries, exclude_hosting)
                ranked = view.ranked_matches(rows, key, columns, column, bound, ceiling, cutoff, scoped,
                                             groups)
                if ranked is not None:
                    return ranked
            latency, bandwidth = columns
            ordered = sort == 'bandwidth' and not exclude_hosting
            if checked is None:
                if bound is None and ordered:
                    return _LatencyBound(rows, bandwidth, ceiling, ordered=True)
                passing = map(ceiling.__ge__, bandwidth)
                if bound is not None:
                    if sort == 'speed':
                        passing = islice(passing, bisect_right(latency, bound))
                    elif ordered:
                        passing = islice(map(bound.__ge__, latency), bisect_right(bandwidth, ceiling))
                    else:
                        passing = map(and_, passing, map(bound.__ge__, latency))
                return list(compress(rows, passing))
            latency_filter = (latency, bound) if bound is not None else None
            if ordered:
                return _AgeBound(rows, islice(checked, bisect_right(bandwidth, ceiling)), cutoff,
                                 latency_filter)
            if bound is not None and sort == 'speed':
                return _AgeBound(rows, islice(checked, bisect_right(latency, bound)), cutoff,
                                 (bandwidth, ceiling))
            return _AgeBound(rows, checked, cutoff, (bandwidth, ceiling), latency_filter)
        if bound is not None:
            if len(countries) > 1:
                if columns is None:
                    columns = view.measurement_columns(rows, sort, protocol, countries,
                                                       exclude_hosting=False, latency_only=True)
                if columns is None:
                    return None
                column = columns[0]
            else:
                if lat_column is not None:
                    column = lat_column
                else:
                    country = countries[0] if countries else None
                    column = view.latencies(rows, sort, protocol, country)
                if column is None:
                    return None
            if checked is None:
                if not scoped and sort != 'speed' and _MIN_RANK_ROWS <= len(rows) <= _MAX_MEASUREMENT_ROWS:
                    return _ThresholdMask.latency_page(view, rows, column, bound)
                return _LatencyBound(rows, column, bound, ordered=sort == 'speed')
            if sort == 'speed':
                return _AgeBound(rows, islice(checked, bisect_right(column, bound)), cutoff)
            return _AgeBound(rows, checked, cutoff, (column, bound))
        return _AgeBound(rows, checked, cutoff)

    def _result_candidates(self, call):
        """Apply history to the entire visible order before paging, truncation or sampling."""
        rows, view, now = self._selected_rows(call)
        stability = None
        if call.query.get('stable_only'):
            rows, stability = api_stability.select(
                self, view, rows, now, _scope_values(call.principal, 'collections'),
                _scope_values(call.principal, 'pools'))
        return rows, view, now, stability

    def _op_results_list(self, call):
        rows, view, now, stability = self._result_candidates(call)
        return self._result_page(call, rows, view.status, now=now, epoch=view.page_epoch, stability=stability)

    def _op_results_random(self, call):
        from .server import _copy_result
        rows, view, now, stability = self._result_candidates(call)
        status = view.status
        # The route declares ``count`` (default 1); ``limit`` is not even a
        # parameter of this route, so reading it always gave one row.
        count = min(int(call.query.get('count') or 1), 100)
        if isinstance(rows, _LatencyBound):
            rows = list(rows)
        picked = random.sample(rows, min(len(rows), count)) if rows else []
        return {'items': [_copy_result(row, now) for row in picked],
                'stream_id': self._result_stream(status, stability),
                'next_seq': None, 'generation': status.get('generation')}

    def _op_results_top(self, call):
        rows, view, now, stability = self._result_candidates(call)
        count = min(int(call.query.get('count') or 10), apiv1.MAX_PAGE_LIMIT)
        return self._result_page(call, rows[:count], view.status, now=now, limit=count, stability=stability)

    def _find_row(self, wanted, *, snapshot=None):
        """The published row a path segment names, or ``None``.

        A path segment cannot carry a full address: `ID_PATTERN` allows
        `[A-Za-z0-9._:-]` and every scheme contains `://`.  A row is therefore
        addressed by its `endpoint_id` (published for this) or by `host:port`;
        the full URL is still accepted for a caller that percent-encoded it, and
        a row that names none of the three is simply not found.

        The snapshot is loaded first: reading `exports.rows` straight off the
        reader returned whatever was cached when the server started, so a row
        published after the process came up was not found at all.
        """
        from .server import _copy_result
        text = str(wanted or '').strip()
        if not text:
            return None
        view, now = snapshot or self.exports._timed_view()
        row = view.find(text)
        return _copy_result(row, now) if row is not None else None

    def _guarded_row(self, call, wanted, *, snapshot=None):
        """One published row, refused when the key's scope does not name it."""
        row = self._find_row(wanted, snapshot=snapshot)
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        if not self._guard_objects([row], call, 'collection_id', 'collections'):
            # Same code as a missing row: a key must not learn that an
            # out-of-scope object exists.
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return row

    def _op_results_detail(self, call):
        snapshot = self.exports._timed_view()
        row = self._guarded_row(call, call.params.get('id'), snapshot=snapshot)
        return {'item': row, 'generation': snapshot[0].status.get('generation')}

    def _op_results_observations(self, call):
        wanted = call.params.get('id')
        row = self._guarded_row(call, wanted)
        endpoint = row.get('endpoint_id')
        conn = self.connection()
        try:
            if conn is None:
                return {'items': [], 'stream_id': 'observations', 'next_seq': None}
            limit, offset = int(call.query.get('limit') or 200), self._offset(call)
            if not endpoint:
                conn.execute('BEGIN')
                # A legacy publication can lack the ID. Resolve it on the
                # same read-only connection without attempting an upsert.
                known = conn.execute('SELECT id FROM endpoints WHERE canonical=?', (row['proxy'],)).fetchone()
                if known is None:
                    return {'items': [], 'stream_id': 'observations', 'next_seq': None}
                endpoint = known[0]
            # The index orders starts, not finishes. Keep large verdicts out
            # of the sorter. CROSS JOIN keeps the ordered window as SQLite's
            # outer loop, with one primary-key lookup per returned row.
            from proxy_workbench.proxies.jobs.store import scope_sql
            clauses, args = scope_sql(_scope_values(call.principal, 'collections'),
                                      _scope_values(call.principal, 'pools'))
            # A published address can also have observations from unrelated
            # private jobs. Apply job visibility before the 200-row window.
            visible = ("AND EXISTS (SELECT 1 FROM job j WHERE j.id=observations.job_id AND "
                       + " AND ".join(clauses) + ") ") if clauses else ""
            rows = conn.execute(
                'SELECT o.* FROM (SELECT rowid AS rid FROM observations '
                f'WHERE endpoint_id=? {visible}ORDER BY finished_at DESC, rowid DESC LIMIT ? OFFSET ?) recent '
                'CROSS JOIN observations o ON o.rowid=recent.rid', (endpoint, *args, limit + 1, offset))
            items = [dict(item) for item in rows]
        except sqlite3.Error:
            items = []
        finally:
            if conn is not None:
                conn.close()
        return {'items': items[:limit], 'stream_id': f'observations:{endpoint}',
                'next_seq': offset + limit + 1 if len(items) > limit else None}

    def _matches(self, row, query):
        return bool(self._filter_rows([row], query))

    def _filter_rows(self, rows, query, *, now=None, fresh_age=None, allowed_collections=None,
                     max_matches=None):
        """The rows a results query keeps, every declared filter applied.

        The country part is the one criterion ``select`` and the export use.
        It used to be evaluated row by row with a *new* ``Workbench`` each time
        -- one database connection per published row, none of them closed --
        so one ``?country=`` request opened as many connections as there were
        rows.  The whole list now goes through one criterion and one engine.
        """
        if not query and fresh_age is None and allowed_collections is None:
            return list(rows)
        now = self.clock() if now is None else now
        protocol = query.get('protocol')
        if protocol == 'all':
            protocol = None
        collection = query.get('collection_id')
        profile = query.get('profile_id')
        revision = query.get('profile_revision')
        if revision is not None:
            revision = int(revision)
        max_latency = query.get('max_latency_ms')
        max_latency = None if max_latency is None else float(max_latency)
        min_mbps = query.get('min_mbps')
        min_mbps = float(min_mbps) if min_mbps else None
        minimum = query.get('anonymity')
        max_age = query.get('max_age_seconds')
        rank = anonymity.LEVEL_RANK
        required_rank = rank.get(minimum, 0) if minimum and minimum != 'any' else None
        exclude_hosting = _flag(query, 'exclude_hosting')
        if (fresh_age is None and max_age is None and not protocol and max_latency is None
                and min_mbps is None and not exclude_hosting and not query.get('country')):
            # Resolve an explicit collection against the caller's scope once.
            # Test membership before reading profiles from any excluded rows.
            if collection:
                if allowed_collections is not None and collection not in allowed_collections:
                    return []
                allowed_collections = (collection,)
            return [row for row in rows
                    if (allowed_collections is None or row.get('collection_id') in allowed_collections)
                    and (not profile or row.get('profile_id') == profile)
                    and (revision is None or row.get('profile_revision') == revision)
                    and (required_rank is None or rank.get(row.get('anonymity') or 'unknown', -1) >= required_rank)]
        kept = []
        for row in rows:
            if fresh_age is not None and not now - row['checked_at'] <= fresh_age:
                continue
            if protocol and row.get('protocol') != protocol:
                continue
            if collection and row.get('collection_id') != collection:
                continue
            if profile and row.get('profile_id') != profile:
                continue
            if revision is not None and row.get('profile_revision') != revision:
                continue
            if max_latency is not None:
                latency = row.get('latency_ms')
                if latency is None or float(latency) > max_latency:
                    continue
            if min_mbps is not None:
                mbps = row.get('mbps')
                if mbps is None or float(mbps) < min_mbps:
                    continue
            if required_rank is not None and rank.get(row.get('anonymity') or 'unknown', -1) < required_rank:
                continue
            if exclude_hosting and row.get('hosting'):
                continue
            if max_age is not None:
                checked = row.get('checked_at')
                try:
                    if checked is None or now - float(checked) > float(max_age):
                        continue
                except (TypeError, ValueError):
                    continue
            if allowed_collections is not None and row.get('collection_id') not in allowed_collections:
                continue
            # A large, cold numeric selection can abandon this attempt in
            # favour of the shared order. Never return a truncated result.
            if max_matches is not None and len(kept) >= max_matches:
                return None
            kept.append(row)
        if query.get('country') and kept:
            criterion = {'countries': geoip.parse_countries(str(query['country']))}
            workbench = self.workbench()
            try:
                kept = country_selected(kept, criterion, now=now, workbench=workbench)
            finally:
                workbench.close()
        return kept

    def _op_results_selection(self, call):
        """An explicit selection, read against its own scope and nothing else."""
        from .server import sort_rows
        wanted = [item for item in str(call.query.get('endpoint_ids') or '').split(',') if item]
        if not wanted and call.query.get('selection_id'):
            # No selection is stored under an id. An empty answer read like "nothing works any more".
            raise apiv1.field_error('selection_id', tr('выборки по этому имени не хранятся',
                                                       'no selection is stored under this name'),
                                    action=tr('передайте адреса в endpoint_ids', 'send the addresses in endpoint_ids'))
        view, now = self.exports._timed_view()
        rows, status = view.fresh, view.status
        if not wanted:
            return self._result_page(call, [], status, now=now)
        # The same three spellings ``results.detail`` accepts: an endpoint id,
        # a full URL, or ``host:port`` (a path- and comma-safe form).
        names = set(wanted)
        picked = [row for row in rows
                  if row.get('proxy') in names or row.get('endpoint_id') in names
                  or str(row.get('proxy') or '').partition('://')[2] in names]
        picked = sort_rows(picked, call.query.get('sort'))
        return self._result_page(call, self._guard_objects(picked, call, 'collection_id', 'collections'),
                                 status, now=now)
