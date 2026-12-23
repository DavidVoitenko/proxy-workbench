"""Reusable indexes over a single publication between freshness transitions.

Read cache limits and sorting hooks from api at use time so a live reader
can observe changes even when the generation and its indexes stay warm.
"""
from __future__ import annotations

import math
import threading
from array import array
from operator import itemgetter

from proxy_workbench.proxies.checks import anonymity
from .page_rows import _MaskedRows, _ThresholdMask
from .query import (
    _DEFAULT_SORT_KEYS, _NUMERIC_OR_NONE, _NUMERIC_TYPES, _SORT_FIELDS, _SORT_KEYS,
    _quality_ordered, country_criterion_of, country_selected,
)
from .result_index import ResultIndex


_SCOPE_FIELDS = ('collection_id', 'profile_id', 'profile_revision', 'anonymity')


class _ExportView:
    """One generation between two freshness transitions. Borrow rows for reads only."""

    def __init__(self, rows, fresh, status, since, until):
        self.rows = rows
        self.fresh = fresh
        self.status = status
        self.since = since
        self.until = until
        self._lock = threading.Lock()
        self._orders = {}
        self._history_order = None
        self._countries = None
        self._country_union = None
        self._subset_sorts = {}
        self._broad_order = None
        self._throughput_mask = None
        self._by_name = ResultIndex()
        self._collections = None
        self._collection_sample = None
        self._uniform = {}
        self._scope_order = None
        # Not carried into the next window: a column is rebuilt from the
        # retained row order at most once per window, never once per page.
        self._latencies = {}
        self._latency_masks = None
        self._measurements = None
        self._checked_at = None
        self._rank_lock = threading.Lock()
        self._rank_key = None
        self._first_masks = self._ranks = None
        self._scope_groups = None
        # A token cannot alias a newer view, even when Python reuses a row id.
        # Holding just the token in an ETag cache never retains the publication.
        self.page_epoch = object()
        self.stability_candidates = b''
        self.stability_cache = None

    def retain_indexes(self, previous, removed):
        """Dropping rows cannot change the relative order of the survivors."""
        from proxy_workbench.proxies.checks.geography import geo
        if len(removed) == 1:
            lost = removed[0]
            def keep(rows):
                return tuple(row for row in rows if row is not lost)
        else:
            lost_ids = {id(row) for row in removed}
            def keep(rows):
                return tuple(row for row in rows if id(row) not in lost_ids)
        with previous._lock:
            self._orders = {key: keep(rows) for key, rows in previous._orders.items()}
            if previous._countries is not None:
                self._countries = previous._countries.copy()
                for code in {geo.normalize_code(row.get('country')) for row in removed}:
                    if code in self._countries:
                        self._countries[code] = keep(self._countries[code])
            # Positions refer to all rows in the generation, including expired ones.
            self._by_name = previous._by_name
            # So do the collections: a removal only narrows the fresh subset.
            self._collections = previous._collections
            # A positive validation survives deletions. A failure may have
            # come from the row that expired, so check that order anew.
            self._subset_sorts = {name: True for name, valid in previous._subset_sorts.items() if valid}

    def ordered(self, sort):
        # Only the finite set of supported sorts is cached. Never retain a
        # user's filters, permissions, cursor, or random choices.
        from .server import sort_rows
        if sort not in _SORT_KEYS:
            return self.fresh
        with self._lock:
            if sort not in self._orders:
                self._orders[sort] = tuple(sort_rows(self.fresh, sort))
            return self._orders[sort]

    def history_order(self, views, sort, protocol):
        """Reuse one mixed-freshness order within this window only.

        Expiry can replace a row even when it remains visible. Never carry
        these references across windows or cache the caller's scope or age.
        """
        from .server import _MAX_HISTORY_ROWS, sort_rows
        key = (frozenset(views), sort if sort in _SORT_KEYS else None, protocol)
        with self._lock:
            cached = self._history_order
        if cached is not None and cached[0] == key:
            return cached[1]

        rows = self.rows
        if views != {'fresh', 'expired', 'unknown'}:
            rows = [row for row in rows if row['freshness'] in views]
        # Preserve sort-before-filter even with malformed legacy sort keys.
        if sort in _SORT_KEYS:
            rows = sort_rows(rows, sort)
        if protocol:
            rows = [row for row in rows if row.get('protocol') == protocol]
        if rows is not self.rows and len(rows) <= _MAX_HISTORY_ROWS:
            rows = tuple(rows)
            with self._lock:
                self._history_order = key, rows
        return rows

    def by_protocol(self, sort, protocol):
        """Fresh rows of one supported protocol, in exactly ``ordered(sort)`` order.

        Keyed by the finite pair (supported sort, supported protocol), like
        :meth:`ordered`: a cursor walk over a filtered list used to re-test every
        published row's protocol on every page.  Nothing a caller chose beyond
        those two closed sets is retained.
        """
        from .server import sort_rows
        key = (sort if sort in _SORT_KEYS else None, protocol)
        with self._lock:
            cached = self._orders.get(key)
            order = self._orders.get(sort)
        if cached is None:
            # For a validated publication, sort the selected protocol only
            # unless a full order already exists. Legacy sort fields may be
            # ill-formed, so preserve sort-before-filter in that case.
            if order is None and sort in _SORT_KEYS and self.status.get('reader_state') == 'ok':
                try:
                    matching = [r for r in self.fresh if r['protocol'] == protocol]
                except KeyError:
                    matching = [r for r in self.fresh if r.get('protocol') == protocol]
                cached = tuple(sort_rows(matching, sort))
            else:
                rows = order if order is not None else self.ordered(sort)
                try:
                    cached = tuple([row for row in rows if row['protocol'] == protocol])
                except KeyError:
                    cached = tuple(row for row in rows if row.get('protocol') == protocol)
            with self._lock:
                cached = self._orders.setdefault(key, cached)
        return cached

    def selection(self, sort, protocol, country=None):
        """Only index fixed partitions of this window, never a request or a key's scope."""
        from .server import sort_rows
        if not country:
            return self.by_protocol(sort, protocol) if protocol else self.ordered(sort)
        # A single normalized country partitions the published rows. Across
        # all countries a given order holds at most one reference per row.
        key = (sort if sort in _SORT_KEYS else None, protocol, country)
        with self._lock:
            cached = self._orders.get(key)
        if cached is None:
            rows = self.by_country(self.fresh, (country,))
            if not rows or (not protocol and sort not in _SORT_KEYS):
                return rows
            if protocol:
                try:
                    rows = [row for row in rows if row['protocol'] == protocol]
                except KeyError:
                    rows = [row for row in rows if row.get('protocol') == protocol]
            # Sort just the survivors. The stable input order is still the
            # publication order, including for ties.
            cached = tuple(sort_rows(rows, sort) if sort in _SORT_KEYS else rows)
            with self._lock:
                cached = self._orders.setdefault(key, cached)
        return cached

    def latencies(self, rows, sort, protocol, country):
        """``latency_ms`` of :meth:`selection` as one float column, or ``None``.

        A missing latency sorts last at +inf for speed and is NaN for
        other orders. Neither passes a finite bound. A non-numeric value
        makes the column unavailable, so such a generation keeps the general
        per-row path and its exact behaviour.
        """
        key = (sort if sort in _SORT_KEYS else None, protocol, country)
        with self._lock:
            if key in self._latencies:
                return self._latencies[key]
        column = self._build_latencies(rows, sort)
        with self._lock:
            return self._latencies.setdefault(key, column)

    @staticmethod
    def _build_latencies(rows, sort):
        from .server import _MAX_MEASUREMENT_ROWS
        missing = math.inf if sort == 'speed' else math.nan
        try:
            raw = [row['latency_ms'] for row in rows] if len(rows) <= _MAX_MEASUREMENT_ROWS else None
        except KeyError:
            raw = None
        if raw is not None:
            types = set(map(type, raw))
            if types <= _NUMERIC_OR_NONE:
                try:
                    if type(None) in types:
                        if math.isnan(missing):
                            present = [v for v in raw if v is not None]
                            if present and math.isnan(sum(present, 0.0)) and any(map(math.isnan, present)):
                                return None
                        column = array('d', [missing if v is None else v for v in raw])
                    else:
                        column = array('d', raw)
                    if (type(None) not in types or not math.isnan(missing)) and (
                            math.isnan(sum(column)) and any(map(math.isnan, column))):
                        return None
                    return column
                except OverflowError:
                    return None
        column = array('d')
        try:
            for row in rows:
                value = row.get('latency_ms')
                if value is None:
                    column.append(missing)
                    continue
                value = float(value)
                if value != value:
                    raise ValueError('NaN latency')
                column.append(value)
        except (TypeError, ValueError, OverflowError):
            return None
        return column

    def measurement_columns(self, rows, sort, protocol, countries, *, exclude_hosting, latency_only=False):
        """Latency and negated throughput in the selected order.

        Like country_union, retain a single order, never thresholds, caller
        permissions or matching rows. Missing latency sorts last at +inf.
        Negation makes the descending bandwidth order searchable with the
        same upper-bound operation. Missing or excluded measurements sort
        as +inf. Excluding hosting can break the prefix, so scan that case.
        """
        from .server import _MAX_MEASUREMENT_ROWS
        if len(rows) > _MAX_MEASUREMENT_ROWS:
            return None
        # None marks a latency-only entry. Both hosting modes share the
        # latency column, but a throughput query always needs a complete pair.
        key = (sort if sort in _SORT_KEYS else None, protocol, countries,
               None if latency_only else exclude_hosting)
        with self._lock:
            cached = self._measurements
        if cached is not None and (cached[0] == key or (latency_only and cached[0][:3] == key[:3])):
            return cached[1]
        if latency_only:
            latency = self._build_latencies(rows, sort)
            columns = (latency, None) if latency is not None else None
        else:
            columns = self._build_measurements(rows, exclude_hosting=exclude_hosting)
        if columns is None:
            return None
        with self._lock:
            self._measurements = key, columns
        return columns

    @staticmethod
    def _build_measurements(rows, *, exclude_hosting):
        n = len(rows)
        inf = math.inf
        lat_vals = [inf] * n
        bw_vals = [inf] * n
        fallback = False
        try:
            for i, row in enumerate(rows):
                ms = row['latency_ms']
                if ms is not None:
                    if type(ms) not in _NUMERIC_TYPES:
                        fallback = True
                        break
                    lat_vals[i] = ms
                mb = row['mbps']
                if mb is not None:
                    if type(mb) not in _NUMERIC_TYPES:
                        fallback = True
                        break
                    if exclude_hosting and row['hosting']:
                        if type(mb) is float:
                            if mb != mb:
                                return None
                        else:
                            float(mb)
                    else:
                        bw_vals[i] = -mb
        except (KeyError, OverflowError):
            fallback = True
        if not fallback:
            try:
                latency = array('d', lat_vals)
                bandwidth = array('d', bw_vals)
            except OverflowError:
                return None
            if (math.isnan(sum(latency)) and any(map(math.isnan, latency))) or (
                    math.isnan(sum(bandwidth)) and any(map(math.isnan, bandwidth))):
                return None
            return latency, bandwidth
        latency = array('d', [inf]) * n
        bandwidth = array('d', [inf]) * n
        try:
            for i, row in enumerate(rows):
                ms, mbps = row.get('latency_ms'), row.get('mbps')
                if ms is not None:
                    latency[i] = float(ms)
                    if math.isnan(latency[i]):
                        return None
                if mbps is not None:
                    mbps = float(mbps)
                    if math.isnan(mbps):
                        return None
                    if not exclude_hosting or not row.get('hosting'):
                        bandwidth[i] = -mbps
        except (TypeError, ValueError, OverflowError):
            return None
        return latency, bandwidth

    @staticmethod
    def _build_checked_times(rows):
        try:
            raw = [row['checked_at'] for row in rows]
        except KeyError:
            return None
        if set(map(type, raw)) <= _NUMERIC_TYPES:
            try:
                timestamps = array('d', raw)
            except OverflowError:
                return None
            oldest = min(timestamps)
            newest = max(timestamps)
            if not (math.isfinite(oldest) and math.isfinite(newest)):
                return None
            if math.isnan(sum(timestamps)) and any(map(math.isnan, timestamps)):
                return None
            return timestamps, oldest, newest
        timestamps = array('d', [0.0]) * len(rows)
        oldest = math.inf
        newest = -math.inf
        try:
            for i, row in enumerate(rows):
                checked = row.get('checked_at')
                if isinstance(checked, bool) or not isinstance(checked, (int, float)):
                    return None
                stamp = float(checked)
                if not math.isfinite(stamp):
                    return None
                timestamps[i] = stamp
                if stamp < oldest:
                    oldest = stamp
                if stamp > newest:
                    newest = stamp
        except (TypeError, ValueError, OverflowError):
            return None
        return timestamps, oldest, newest

    def checked_times(self, rows, sort, protocol, countries):
        """Measurement timestamps of one selected order, with min and max, or ``None``.

        Keep only the most recent order, never request clocks, age cutoffs,
        caller permissions, or filtered results.  Every fresh row carries a
        finite ``checked_at``; any malformed value disables the column so the
        general per-row path keeps its exact behaviour.
        """
        from .server import _MAX_CHECKED_AT_ROWS
        if not rows or len(rows) > _MAX_CHECKED_AT_ROWS:
            return None
        key = (sort if sort in _SORT_KEYS else None, protocol, countries)
        with self._lock:
            cached = self._checked_at
        if cached is not None and cached[0] == key:
            return cached[1]
        entry = self._build_checked_times(rows)
        if entry is None:
            return None
        with self._lock:
            self._checked_at = key, entry
        return entry

    def _checked_and_measurements(self, rows, sort, protocol, countries, *, exclude_hosting, cutoff,
                                  scoped=False):
        """Build checked_at and measurement columns in one pass when both caches are cold."""
        from .server import _MAX_CHECKED_AT_ROWS, _MAX_MEASUREMENT_ROWS
        n = len(rows)
        if not n or n > _MAX_CHECKED_AT_ROWS or n > _MAX_MEASUREMENT_ROWS:
            return None
        norm_sort = sort if sort in _SORT_KEYS else None
        age_key = (norm_sort, protocol, countries)
        meas_key = (norm_sort, protocol, countries, exclude_hosting)
        with self._lock:
            age_cached = self._checked_at
            meas_cached = self._measurements
        age_hit = age_cached is not None and age_cached[0] == age_key
        meas_hit = meas_cached is not None and meas_cached[0] == meas_key
        if age_hit and meas_hit:
            return age_cached[1], meas_cached[1], None
        if age_hit or meas_hit:
            return None
        scope_masks = _ScopeMasks(n) if scoped else None
        inf = math.inf
        timestamps = array('d', [0.0]) * n
        latency = array('d', [inf]) * n
        bandwidth = array('d', [inf]) * n
        oldest, newest = inf, -inf
        try:
            for i, row in enumerate(rows):
                checked = row['checked_at']
                if type(checked) not in _NUMERIC_TYPES:
                    return None
                checked = float(checked)
                if not math.isfinite(checked):
                    return None
                if checked < oldest:
                    oldest = checked
                if checked > newest:
                    newest = checked
                timestamps[i] = checked
                if scope_masks is not None:
                    scope_masks.add(i, row)
                ms = row['latency_ms']
                if ms is not None:
                    if type(ms) not in _NUMERIC_TYPES or ms != ms:
                        return None
                    latency[i] = ms
                mb = row['mbps']
                if mb is not None:
                    if type(mb) not in _NUMERIC_TYPES or mb != mb:
                        return None
                    if exclude_hosting and row['hosting']:
                        float(mb)  # Preserve overflow checks even for excluded rows.
                    else:
                        bandwidth[i] = -mb
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        entry = timestamps, oldest, newest
        columns = latency, bandwidth
        with self._lock:
            self._checked_at = age_key, entry
            if cutoff <= newest:
                self._measurements = meas_key, columns
        return entry, columns, scope_masks.groups() if scope_masks is not None else None

    def _checked_and_latencies(self, rows, sort, protocol, countries, *, cutoff):
        """Build checked_at and latency columns in one pass when both caches are cold."""
        from .server import _MAX_CHECKED_AT_ROWS
        n = len(rows)
        if not n or n > _MAX_CHECKED_AT_ROWS:
            return None
        norm_sort = sort if sort in _SORT_KEYS else None
        age_key = (norm_sort, protocol, countries)
        lat_key = (norm_sort, protocol, countries[0] if countries else None)
        with self._lock:
            age_cached = self._checked_at
            lat_hit = lat_key in self._latencies
            lat_cached = self._latencies[lat_key] if lat_hit else None
        age_hit = age_cached is not None and age_cached[0] == age_key
        if age_hit and lat_hit:
            return (age_cached[1], lat_cached) if lat_cached is not None else None
        if age_hit or lat_hit:
            return None
        missing = math.inf if sort == 'speed' else math.nan
        missing_is_nan = math.isnan(missing)
        ca_vals = [0.0] * n
        lat_vals = [missing] * n
        try:
            for i, row in enumerate(rows):
                checked = row['checked_at']
                if type(checked) not in _NUMERIC_TYPES:
                    return None
                ca_vals[i] = checked
                ms = row['latency_ms']
                if ms is not None:
                    if type(ms) not in _NUMERIC_TYPES:
                        return None
                    if missing_is_nan and ms != ms:
                        return None
                    lat_vals[i] = ms
            timestamps = array('d', ca_vals)
            lat_col = array('d', lat_vals)
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        oldest = min(timestamps)
        newest = max(timestamps)
        if not (math.isfinite(oldest) and math.isfinite(newest)):
            return None
        if math.isnan(sum(timestamps)) and any(map(math.isnan, timestamps)):
            return None
        if not missing_is_nan and math.isnan(sum(lat_col)) and any(map(math.isnan, lat_col)):
            return None
        entry = timestamps, oldest, newest
        with self._lock:
            self._checked_at = age_key, entry
            if cutoff <= newest:
                lat_col = self._latencies.setdefault(lat_key, lat_col)
        return entry, lat_col

    def can_sort_subset(self, sort):
        """A non-finite key outside a selection can change the relative order inside it."""
        from .server import _MAX_COUNTRY_UNION_ROWS
        if sort not in _SORT_KEYS or len(self.fresh) <= _MAX_COUNTRY_UNION_ROWS:
            # These orders already filtered before sorting.
            return True
        return self.finite_sort(sort)

    def finite_sort(self, sort):
        with self._lock:
            if sort in self._subset_sorts:
                return self._subset_sorts[sort]
        try:
            fields = _SORT_FIELDS[sort]
            if len(fields) == 2:
                # Read both keys while the row is hot. Two separate scans of
                # a large publication used to dominate the first narrow page.
                first, second = fields
                valid = True
                for row in self.fresh:
                    a, b = row[first], row[second]
                    if ((a is not None and not math.isfinite(a))
                            or (b is not None and not math.isfinite(b))):
                        valid = False
                        break
            else:
                valid = all(math.isfinite(value) for field in fields
                            for value in map(itemgetter(field), self.fresh) if value is not None)
        except (KeyError, TypeError, ValueError, OverflowError):
            valid = False
        with self._lock:
            self._subset_sorts[sort] = valid
        return valid

    def large_candidates(self, sort, protocol, country, query):
        """Scan in publication order for large cold sorts or a reusable permutation."""
        from .server import _MAX_CHECKED_AT_ROWS, _MAX_MEASUREMENT_ROWS
        if (sort not in _SORT_KEYS or _SORT_KEYS[sort] is not _DEFAULT_SORT_KEYS.get(sort)
                or self.status.get('reader_state') != 'ok'):
            return None
        cap = min(_MAX_MEASUREMENT_ROWS if query.get('min_mbps') else math.inf,
                  _MAX_CHECKED_AT_ROWS if query.get('max_age_seconds') is not None else math.inf)
        if len(self.fresh) <= cap:
            return None
        key = (sort, protocol, country) if country else (sort, protocol) if protocol else sort
        with self._lock:
            if self._broad_order is not None and self._broad_order[0] == key:
                return key, self._broad_order[1]
            if key in self._orders or sort in self._orders:
                return None
        candidates = self.selection(None, protocol, country)
        return (key, candidates) if len(candidates) > cap else None

    def throughput_matches(self, key, candidates, sort, minimum, age, clock):
        """Scan a full-scope partition and bracket the cutoffs with observed values."""
        with self._lock:
            cached = self._broad_order
        cold = cached is None or cached[0] != key or cached[1] is not candidates
        digits = bytearray(b'0') * len(candidates)
        newest_rejected = largest_rejected = -math.inf
        oldest_kept = smallest_kept = math.inf
        # Always gather all keys on a cold order. Different limits on a
        # later page walk can admit rows excluded by this request.
        columns = None
        if cold:
            field = 'score' if sort == 'quality' else 'reliability'
            proxies, values, lats = columns = ([], [], [])
        for i, row in enumerate(candidates):
            if cold:
                proxies.append(row.get('proxy'))
                values.append(row.get(field))
                lats.append(row.get('latency_ms'))
            stamp = row['checked_at']
            if clock - stamp <= age:
                if stamp < oldest_kept:
                    oldest_kept = stamp
                mbps = row.get('mbps')
                if mbps is None:
                    continue
                value = float(mbps)
                if value < minimum:
                    if value > largest_rejected:
                        largest_rejected = value
                else:
                    digits[i] = 49
                    if value < smallest_kept:
                        smallest_kept = value
            elif stamp > newest_rejected:
                newest_rejected = stamp
        matched = self.broad_matches(key, candidates, sort, digits=digits, columns=columns)
        if matched is not None:
            # One bit per position (32 KiB at the cap), no caller or request limits.
            with self._lock:
                self._throughput_mask = (matched.rows, oldest_kept, newest_rejected,
                                         largest_rejected, smallest_kept, matched.mask)
        return matched

    def repeated_throughput(self, key, minimum, age, clock):
        """Only for full access. A timestamp crossing invalidates both bounds.

        Compare by subtraction in the same direction as the scan, including
        rounding at ties. Only age-eligible rows contributed throughput bounds.
        """
        with self._lock:
            cached = self._throughput_mask
            if cached is None or cached[0] is not self._orders.get(key):
                return None
        rows, oldest, newest, lower, upper, mask = cached
        if clock - oldest <= age < clock - newest and lower < minimum <= upper:
            return _MaskedRows(rows, mask, None)
        return None

    def broad_matches(self, key, candidates, sort, selected=None, *, digits=None, columns=None):
        """Apply a publication-order subsequence to the full sorted partition."""
        from .server import _sort_order, compress
        with self._lock:
            cached = self._broad_order
            if cached is None or cached[1] is not candidates or cached[0] != key:
                try:
                    if sort == 'quality' and _quality_ordered(candidates):
                        self._orders[key] = tuple(candidates)
                        if digits is None:
                            return selected
                        positions = range(len(candidates))
                    else:
                        positions = _sort_order(candidates, sort, columns)
                except (KeyError, TypeError, ValueError, OverflowError):
                    return None
                if positions is None:
                    return None
                if not isinstance(positions, range):
                    self._orders[key] = tuple(map(candidates.__getitem__, positions))
                    positions = array('I', positions)
                cached = self._broad_order = key, candidates, positions
            order = self._orders[key]
        if digits is not None:
            if not isinstance(cached[2], range):
                digits = bytearray(map(digits.__getitem__, cached[2]))
            digits.reverse()
            return _MaskedRows(order, int(digits, 2), None)
        if len(selected) == len(candidates):
            return order
        # The filter only drops rows. Merge by identity to avoid hashing
        # addresses or conflating equal records. Never retain this mask.
        mask = bytearray(len(candidates))
        remaining = iter(selected)
        wanted = next(remaining, None)
        for index, row in enumerate(candidates):
            if row is wanted:
                mask[index] = 1
                wanted = next(remaining, None)
        return list(compress(order, map(mask.__getitem__, cached[2])))

    def country_union(self, sort, protocol, countries):
        """One shared order for a cursor walk, local to this exact freshness window."""
        # parse_countries already sorted and deduplicated the two-letter codes.
        # No caller identity, arbitrary threshold or authorization is retained.
        from .server import _MAX_COUNTRY_UNION_ROWS, sort_rows
        key = (sort if sort in _SORT_KEYS else None, protocol, countries)
        with self._lock:
            cached = self._country_union
            if cached is not None and cached[0] == key:
                return cached[1]
            order = self._orders.get(sort) if len(self.fresh) > _MAX_COUNTRY_UNION_ROWS else None
            candidate = None
            if (len(self.fresh) <= _MAX_COUNTRY_UNION_ROWS and sort == 'quality'
                    and _SORT_KEYS[sort] is _DEFAULT_SORT_KEYS[sort]):
                candidate = self._orders.get((sort, protocol), self._orders.get(sort))
                if cached is not None:
                    (prior_sort, prior_protocol, prior_countries), prior = cached
                    if (prior_sort == sort and prior_protocol in (None, protocol)
                            and (candidate is None or len(prior) < len(candidate))
                            and set(countries).issubset(prior_countries)):
                        candidate = prior
        # These smaller selections historically filtered before sorting.
        # Validate the entire source, including keys outside the new subset.
        if candidate is not None and _quality_ordered(candidate):
            order = candidate

        # The limit applies to the selected rows, even when the publication
        # itself is much larger. Reuse an existing full order if available.
        def matching(source):
            if protocol:
                source = (row for row in source if row.get('protocol') == protocol)
            return self.by_country(source, countries)

        if order is None and not self.can_sort_subset(sort):
            order = self.ordered(sort)
        rows = matching(order if order is not None else self.fresh)
        if len(rows) > _MAX_COUNTRY_UNION_ROWS:
            if order is not None or sort not in _SORT_KEYS:
                return rows
            # This combination cannot be retained. Build the shared order
            # once so later pages never sort an oversized selection again.
            del rows
            return matching(self.ordered(sort))
        if order is None and sort in _SORT_KEYS:
            rows = sort_rows(rows, sort)
        selected = tuple(rows)
        with self._lock:
            self._country_union = key, selected
        return selected

    def ranked_matches(self, rows, key, columns, timestamps, bound, ceiling, cutoff, scoped,
                       groups=None):
        """One order per window. Never retain a caller, cutoff or combined mask."""
        from .server import _AgePrefix
        with self._rank_lock:
            first = key != self._rank_key
            if first:
                self._rank_key = key
                self._first_masks = self._ranks = self._scope_groups = None
                if not scoped:
                    return None
            if scoped and self._scope_groups is None:
                if groups is None:
                    scope_masks = _ScopeMasks(len(rows))
                    for i, row in enumerate(rows):
                        scope_masks.add(i, row)
                        if scope_masks.masks is None:
                            break
                    groups = scope_masks.groups()
                self._scope_groups = groups
            if scoped and not self._scope_groups:
                return None
            latency, bandwidth = columns
            if self._ranks is None:
                if self._first_masks is None:
                    sort, _, _, exclude_hosting = key
                    ms = _ThresholdMask(ordered=sort == 'speed')
                    throughput = _ThresholdMask(ordered=sort == 'bandwidth' and not exclude_hosting)
                    expired = 0
                else:
                    ms, throughput, expired = self._first_masks
                if first:
                    # Build each independent mask once. The timestamp order
                    # is only needed when the cutoff can change on a repeat.
                    digits = bytearray(b'0') * len(rows)
                    for i, stamp in enumerate(timestamps):
                        if stamp < cutoff:
                            digits[i] = 49
                    digits.reverse()
                    expired = int(digits, 2)
                    self._first_masks = ms, throughput, expired
                else:
                    self._ranks = (ms, throughput, _AgePrefix(timestamps, expired))
                    self._first_masks = None
            if self._ranks is not None:
                ms, throughput, age = self._ranks
                expired = age.expired(timestamps, cutoff)
            matches = ms.match(latency, bound) & throughput.match(bandwidth, ceiling) & ~expired
            return _MaskedRows(rows, matches, self._scope_groups if scoped else None)

    def _uniform_field(self, field):
        """One boolean per requested schema field for this freshness window."""
        with self._lock:
            if field not in self._uniform:
                first = self.fresh[0].get(field)
                self._uniform[field] = (type(first) in (str, int, type(None))
                                        and all(row.get(field) == first for row in self.fresh))
            return self._uniform[field]

    def uniform_scope_match(self, query):
        """Return a single verdict only when the entire fresh order agrees.

        Publication metadata alone does not prove that the rows share a
        scope. The collection check here never replaces caller authorization.
        """
        for field in ('collection_id', 'profile_id', 'profile_revision', 'anonymity'):
            value = query.get(field)
            if value is None or (not value and field != 'profile_revision') or (field == 'anonymity' and value == 'any'):
                continue
            if not self._uniform_field(field):
                return None
            actual = self.fresh[0].get(field)
            if field == 'anonymity':
                rank = anonymity.LEVEL_RANK
                return rank.get(actual or 'unknown', -1) >= rank.get(value, 0)
            if actual != (int(value) if field == 'profile_revision' else value):
                return False
        return True

    def exact_scope(self, rows, collection, profile, revision):
        """One positive partition of this order. The caller authorizes the collection first."""
        from .server import _MAX_SCOPE_ROWS
        with self._lock:
            cached = self._scope_order
        if cached is not None and cached[0] is rows:
            # Compare with actual published fields. No key, permissions,
            # request strings or negative lookups are stored in the view.
            first = cached[1][0]
            if (first.get('collection_id') == collection and first.get('profile_id') == profile
                    and first.get('profile_revision') == revision):
                return cached[1]
        selected = tuple(row for row in rows
                         if row.get('collection_id') == collection and row.get('profile_id') == profile
                         and row.get('profile_revision') == revision)
        if selected and len(selected) <= _MAX_SCOPE_ROWS and isinstance(rows, tuple):
            with self._lock:
                self._scope_order = rows, selected
        return selected

    def all_collections_allowed(self, allowed):
        """One out-of-scope collection disproves full access. Only a full scan proves it."""
        from .server import _MIN_RANK_ROWS
        with self._lock:
            if self._collections is None:
                if len(self.rows) >= _MIN_RANK_ROWS:
                    if self._collection_sample is None:
                        sample = self.rows[:16] + self.rows[-16:]
                        self._collection_sample = frozenset(row.get('collection_id')
                                                            for row in sample)
                    if not self._collection_sample <= allowed:
                        return False
                try:
                    self._collections = frozenset({row['collection_id'] for row in self.rows})
                except KeyError:
                    self._collections = frozenset(row.get('collection_id') for row in self.rows)
                self._collection_sample = None
            return self._collections <= allowed

    def find(self, name):
        """The first published match for each public result identifier."""
        return self._by_name.find(self.rows, name)

    def by_country(self, rows, countries):
        """Published endpoint claims are already local. Index each code once."""
        from .server import _MAX_COUNTRY_ALIASES
        from proxy_workbench.proxies.checks.geography import geo
        if not countries:
            return rows
        criterion = country_criterion_of({'countries': countries})
        # The public country query currently accepts only endpoint includes.
        # Keep richer country policies on the shared, general evaluation path.
        if (criterion.basis != geo.BASIS_ENDPOINT or criterion.exclude or not criterion.include
                or criterion.max_age_seconds is not None or criterion.unknown != geo.UNKNOWN_EXCLUDE):
            return country_selected(rows, {'countries': countries})
        if rows is self.fresh and len(criterion.include) == 1:
            with self._lock:
                if self._countries is None:
                    groups = {}
                    for row in rows:
                        raw = row.get('country')
                        # Only normalized codes can be keys in groups.
                        group = groups.get(raw) if type(raw) is str else None
                        if group is not None:
                            group.append(row)
                        else:
                            code = geo.normalize_code(raw)
                            if code:
                                groups.setdefault(code, []).append(row)
                    self._countries = {key: tuple(group) for key, group in groups.items()}
                return self._countries.get(next(iter(criterion.include)), ())
        # Most claims are already normalized. Validate non-matches once per
        # raw string so lower-case codes, whitespace and malformed legacy values
        # retain their previous meaning without repeating regex work.
        matched = set(criterion.include)
        rejected = set()
        kept = []
        append = kept.append
        for row in rows:
            code = row.get('country')
            if type(code) is str:
                if code in matched:
                    append(row)
                elif code not in rejected:
                    if geo.normalize_code(code) in criterion.include:
                        if len(matched) < _MAX_COUNTRY_ALIASES:
                            matched.add(code)
                        append(row)
                    elif len(rejected) < _MAX_COUNTRY_ALIASES:
                        rejected.add(code)
            elif code is not None and geo.normalize_code(code) in criterion.include:
                append(row)
        return kept


class _ScopeMasks:
    """Collect disjoint bitmaps while the cold measurement scan already has each row."""

    def __init__(self, size):
        self.width = (size + 7) // 8
        self.masks = {}

    def add(self, i, row):
        if self.masks is None:
            return
        try:
            fields = (row['collection_id'], row['profile_id'], row['profile_revision'], row['anonymity'])
            bits = self.masks.get(fields)
        except (KeyError, TypeError):
            self.masks = None
            return
        if bits is None:
            from .server import _MAX_SCOPE_GROUPS
            if len(self.masks) >= _MAX_SCOPE_GROUPS:
                self.masks = None
                return
            bits = self.masks[fields] = bytearray(self.width)
        bits[i >> 3] |= 1 << (i & 7)

    def groups(self):
        return tuple(dict(zip(_SCOPE_FIELDS, fields), mask=int.from_bytes(bits, 'little'))
                     for fields, bits in (self.masks or {}).items())
