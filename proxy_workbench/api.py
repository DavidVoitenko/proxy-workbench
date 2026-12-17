"""Local HTTP API: the legacy read-only endpoints and the versioned ``/v1``.

Two surfaces share one process and one snapshot reader:

* the 2.x read-only endpoints (``/proxies``, ``/random``, ``/status``, ``/pac``,
  ``/clash``, ``/singbox``) with the ``--api-token`` / ``PROXY_WORKBENCH_API_TOKEN``
  compatibility path, and
* the versioned control API under ``/v1`` (:mod:`proxy_workbench.apiv1`).

Both read the same published generation through :class:`Exports`, so the three
interfaces -- CLI, GUI and API -- cannot drift into different row sets: the
selection, the freshness decision and the error codes all come from
:mod:`proxy_workbench.core` and :mod:`proxy_workbench.exportsvc`.

The legacy token keeps exactly the rights it has always had (``read.*`` and
nothing else).  It is not registered as a key and gains no admin or private
permission when it meets the new API; it travels as an explicit *compatibility
path* and says so in a ``Warning`` header.
"""
from __future__ import annotations

import copy
import dataclasses
import heapq
import hmac
import ipaddress
import json
import random
import secrets as random_source
import sqlite3
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler
from array import array
from bisect import bisect_left, bisect_right
from collections import OrderedDict
from collections.abc import Sequence
from itertools import compress, islice
import math
import os
from operator import and_, itemgetter
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import anonymity
from .local_network import LocalHTTPServer as LocalHTTPServer
from . import api_job_reads
from . import apikeys
from . import apiv1
from . import core
from . import exportsvc
from . import formats
from . import geoip
from .branding import PRODUCT_NAME, PRODUCT_VERSION
from .i18n import tr
from . import proxytool
from .proxytool import (PROTOCOLS, SORTS,
                        export_manifest as proxytool_export_manifest, proxy_protocol,
                        reputation_status, row_history, PUBLIC_ACCESS)

proxytool_export_file = proxytool.export_file  # Backward-compatible import path.

DEFAULT_PORT = 8765
V1_DEFAULT_PORT = 8766
TOKEN_ENV = 'PROXY_WORKBENCH_API_TOKEN'
FORMATS = ('json', 'txt', 'hostport')
MAX_LIMIT = 1_000_000
ENDPOINTS = {
    '/proxies': 'working proxies, best first; filters: protocol, country, max_latency, min_mbps, anonymity, hosting, limit, format',
    '/random': 'random working proxies (limit, default 1); same filters',
    '/pac': 'proxy auto-config for browsers with the best matching proxies; same filters',
    '/clash': 'Clash / Mihomo config with the best matching proxies; same filters',
    '/singbox': 'sing-box config with the best matching proxies; same filters',
    '/status': 'summary of the latest export',
    '/sources': 'read-only source catalog; filters: q, set, category, protocol, format, access, state, limit, offset',
    '/sources/{id}': 'one source with research evidence, runtime history and cache',
    '/source-sets': 'available source sets and the saved selection',
    '/v1': 'versioned control API; needs an API key (read.status is enough for reads)',
}

#: Reasons a consumer may ask for, kept in one place so CLI, GUI and API answer
#: with the same vocabulary.
FRESHNESS_MODES = ('fresh', 'expired', 'unknown', 'all')

# Keep the existing module names for consumers of the public job vocabulary.
_CHECK_STOP_REASONS = api_job_reads._CHECK_STOP_REASONS
_SEARCH_STOP_REASONS = api_job_reads._SEARCH_STOP_REASONS

#: The file of a snapshot artifact that answers a requested ``format``.  The
#: artifact always carries the whole set; the format only names the one the
#: caller will download, so an unknown name is a refusal rather than a silent
#: "here is something else".
EXPORT_FORMAT_FILES = {
    'json': 'ranked.json',
    'txt': 'proxies.txt',
    'csv': 'ranked.csv',
    'pac': 'proxy.pac',
    'clash': 'clash.yaml',
    'singbox': 'singbox.json',
}


def is_loopback(host):
    if host == 'localhost':
        return True
    try:
        return ipaddress.ip_address(host.strip('[]')).is_loopback
    except ValueError:
        return False


def public_row(row, now=None, *, _timing=None):
    """Stable, compact record of one exported proxy.

    The age, the admission reason and the freshness view come from the one
    admission contract (:mod:`proxy_workbench.core`), not from a second
    calculation here: a consumer that recomputed freshness locally would
    disagree with the engine as soon as the clock or the policy moved.
    """
    timing = time_state_of(row, now) if _timing is None else _timing
    proxy = row['proxy']
    address = proxy.partition('://')[2]
    host, _, port = address.rpartition(':')
    history = row_history(row)
    verdict = row.get('reputation') if isinstance(row.get('reputation'), dict) else {}
    dnsbl = verdict.get('dnsbl') if isinstance(verdict.get('dnsbl'), list) else []
    source_keys = row.get('source_keys') or []
    if isinstance(source_keys, str):
        source_keys = [source_keys]
    elif not isinstance(source_keys, (list, tuple, set)):
        source_keys = []
    return {
        'proxy': proxy,
        # The stable id of the address.  A path segment cannot carry a full
        # address (`ID_PATTERN` has no `/`), so this is what `/v1/results/{id}`
        # and `/v1/results/{id}/observations` are addressed by; without it those
        # two declared operations could never find anything.
        'endpoint_id': row.get('endpoint_id'),
        'protocol': proxy_protocol(proxy),
        'host': host.strip('[]'),
        'port': int(port),
        'country': row.get('country') or None,
        'anonymity': (row.get('anonymity') or {}).get('level'),
        'exit_ip': row.get('exit_ip') or None,
        'exit_country': row.get('exit_country') or None,
        'asn': row.get('asn') or None,
        'provider': row.get('provider') or None,
        'hosting': row.get('hosting'),
        'latency_ms': row.get('latency_ms'),
        'mbps': (row.get('speed') or {}).get('mbps'),
        'jitter_ms': row.get('jitter_ms'),
        'source_keys': list(source_keys),
        'reliability': row.get('reliability'),
        'uptime': round(history['passes'] / history['checks'], 4) if history['checks'] else None,
        'checks': history['checks'],
        'score': row.get('score'),
        'checked_at': row.get('checked_at'),
        'valid_until': row.get('valid_until'),
        # Legacy ranked files can contain arbitrarily shaped JSON. Only
        # a string can identify a collection or match a restricted key.
        'collection_id': row.get('collection_id') if isinstance(row.get('collection_id'), str) else None,
        'profile_id': row.get('profile_id'),
        'profile_revision': row.get('profile_revision'),
        'age_seconds': timing['age'],
        'admission_reason': row.get('admission_reason'),
        # One decision about the clock, taken now, for both fields: a row must
        # not report one time state and the freshness of another.
        'time_state': TIME_STATE_CODES.get(timing['state']),
        # A legacy row that carries no recorded lifetime is read with a one-time
        # backfill, and the fact that it was backfilled is visible here.  Without
        # these two the API showed a fresh row with no way to tell it apart from
        # one whose lifetime was really measured.
        'max_age_seconds': row.get('max_age_seconds') or READ_POLICY.max_age_seconds,
        'ttl_backfilled': bool(timing.get('ttl_backfilled')),
        'freshness': FRESHNESS_BY_STATE.get(timing['state'], 'unknown'),
        'reputation_status': reputation_status(row),
        'reputation_sources': ','.join(item.get('zone', '') for item in dnsbl
                                       if isinstance(item, dict) and item.get('status') == 'listed'),
    }


#: The policy a reader applies when a snapshot does not declare one.
READ_POLICY = core.Policy(max_age_seconds=core.DEFAULT_MAX_AGE_SECONDS,
                          allow_missing_identity=True)


#: How a query flag is spelled when it arrives from a URL.  ``apiv1`` already
#: coerces the declared boolean parameters, so these are the values a caller
#: may still send by hand and the values a test passes in.
TRUE_VALUES = ('1', 'true', 'yes', 'on')


def _endpoint_values(body):
    """The endpoint list of a request body, in the shape the route declares.

    ``endpoint_ids`` is declared as a string, so a caller sends
    ``"id1,id2"``; a list is accepted too because the same helper serves the
    internal callers that already hold one.  Both spellings go through the one
    parser, so a value never reaches the membership writer half-read.
    """
    raw = (body or {}).get('endpoint_ids')
    if raw is None:
        return []
    items = raw if isinstance(raw, (list, tuple)) else str(raw).replace('\n', ',').split(',')
    return [str(item).strip() for item in items if str(item).strip()]


def _flag(query, name):
    """Whether a declared boolean query parameter was asked for."""
    value = (query or {}).get(name)
    if isinstance(value, str):
        return value.strip().lower() in TRUE_VALUES
    return bool(value)


#: The stable code of each time state.  ``core``
#: classifies the clock; this is the one place its names become codes, so the
#: API, the CLI and the report never spell the same state two ways.
TIME_STATE_CODES = {
    core.TIME_OK: None,
    core.TIME_UNKNOWN: 'E_TIME_UNKNOWN',
    core.TIME_FUTURE: 'E_TIME_FUTURE',
    core.TIME_TTL_MISSING: 'E_TIME_TTL_MISSING',
    core.TIME_EXPIRED: 'E_TIME_TTL_EXPIRED',
    core.CLOCK_ROLLBACK: 'E_TIME_CLOCK_ROLLBACK',
}

#: The four explicit freshness views a mixed-age table needs.
FRESHNESS_BY_STATE = {
    core.TIME_OK: 'fresh', core.TIME_EXPIRED: 'expired', core.TIME_TTL_MISSING: 'unknown',
}


def time_state_of(row, now=None):
    """The one admission-time decision about a row's clock, from ``core``.

    ``freshness`` and ``time_state`` are two spellings of this one answer, so
    they are derived together here.  Reading ``time_state`` off the stored row
    while recomputing ``freshness`` let a row say ``time_ok`` and
    ``freshness='expired'`` at the same moment -- a consumer comparing the two
    fields saw a contradiction that neither meant.
    """
    return core.time_state_of(row, time.time() if now is None else now, READ_POLICY)


def freshness_of(row, now=None):
    """Which freshness view a row belongs to, decided by ``core`` alone.

    ``stale`` used to be one boolean meaning "no usable proxy anywhere"; a table
    of mixed-age rows needs the four explicit views instead.  The
    decision itself is :func:`core.time_state_of`, including the documented
    backfill of a legacy row that carries no recorded lifetime -- a reader must
    not grow its own idea of how long a result is good.
    """
    return FRESHNESS_BY_STATE.get(time_state_of(row, now)['state'], 'unknown')


# Country combinations overlap. Keep only the most recent order and limit
# its row pointers to 1 MiB on a 64-bit build.
_MAX_COUNTRY_UNION_ROWS = 131_072

# One matching partition of a mixed fresh order, up to 1 MiB of row pointers.
_MAX_SCOPE_ROWS = 131_072

# Two double columns for just the last combined selection, up to 2 MiB.
_MAX_MEASUREMENT_ROWS = 131_072

# One double column of checked_at timestamps for the last selected order, up to 1 MiB.
_MAX_CHECKED_AT_ROWS = 131_072

_NUMERIC_TYPES = frozenset((int, float))
_NUMERIC_OR_NONE = frozenset((int, float, type(None)))
_STR_TYPES = frozenset((str,))
# Temporary columns are useful only for medium-size and large snapshots.
_MAX_SORT_ROWS = 131_072
# One 32-bit permutation (up to 1 MiB) for the latest broad numeric query.
_MAX_BROAD_ROWS = 262_144
_MAX_COUNTRY_ALIASES = 512

# Only repeated large three-bound queries justify sorting timestamps.
_MIN_RANK_ROWS = 4096
# At most 3 * 8 * 16 KiB of bitmap payload per indexed order.
_MAX_MASKS_PER_COLUMN = 8
_MAX_SCOPE_GROUPS = 64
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
        self._countries = None
        self._country_union = None
        self._subset_sorts = {}
        self._broad_order = None
        self._throughput_mask = None
        self._by_name = None
        self._collections = None
        self._collection_sample = None
        self._uniform = {}
        self._scope_order = None
        # Not carried into the next window: a column is rebuilt from the
        # retained row order at most once per window, never once per page.
        self._latencies = {}
        self._measurements = None
        self._checked_at = None
        self._rank_lock = threading.Lock()
        self._rank_key = None
        self._first_masks = self._ranks = None
        self._scope_groups = None
        # A token cannot alias a newer view, even when Python reuses a row id.
        # Holding just the token in an ETag cache never retains the publication.
        self.page_epoch = object()

    def retain_indexes(self, previous, removed):
        """Dropping rows cannot change the relative order of the survivors."""
        from . import geo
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
        if sort not in _SORT_KEYS:
            return self.fresh
        with self._lock:
            if sort not in self._orders:
                self._orders[sort] = tuple(sort_rows(self.fresh, sort))
            return self._orders[sort]

    def by_protocol(self, sort, protocol):
        """Fresh rows of one supported protocol, in exactly ``ordered(sort)`` order.

        Keyed by the finite pair (supported sort, supported protocol), like
        :meth:`ordered`: a cursor walk over a filtered list used to re-test every
        published row's protocol on every page.  Nothing a caller chose beyond
        those two closed sets is retained.
        """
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
        with self._lock:
            if self._by_name is None:
                index = {}
                for position, row in enumerate(self.rows):
                    endpoint = row.get('endpoint_id')
                    if isinstance(endpoint, str) and endpoint:
                        index.setdefault(endpoint, position)
                    address = row['proxy']
                    index.setdefault(address, position)
                    scheme, _, hostport = address.partition('://')
                    if scheme in ('http', 'https', 'socks5'):
                        index.setdefault(hostport, position)
                self._by_name = index
            position = self._by_name.get(name)
            return self.rows[position] if position is not None else None

    def by_country(self, rows, countries):
        """Published endpoint claims are already local. Index each code once."""
        from . import geo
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


#: A pointer whose timestamps are this recent is read again on every request.
#: Two seconds covers the coarsest common file-system clock (FAT).
POINTER_SETTLE_SECONDS = 2.0


class _LatencyBound(Sequence):
    """Rows with a numeric column at or below a bound, in indexed order.

    Counting and slicing walk a float column and the row tuple in C; only the
    rows of the requested page are touched.  The rows and the order are those
    the per-row filter keeps from the same index.
    """

    def __init__(self, rows, latencies, bound, *, ordered=False):
        self._rows, self._latencies, self._bound = rows, latencies, bound
        # An ascending column gives a prefix of matching rows, so
        # even a deep cursor needs neither a recount nor a scan to its offset.
        self._ordered = ordered
        self._length = bisect_right(latencies, bound) if ordered else None

    def __iter__(self):
        if self._ordered:
            return islice(self._rows, self._length)
        return compress(self._rows, map(self._bound.__ge__, self._latencies))

    def __len__(self):
        if self._length is None:
            self._length = sum(map(self._bound.__ge__, self._latencies))
        return self._length

    def __getitem__(self, index):
        if isinstance(index, slice):
            start, stop, step = index.indices(len(self))
            if step < 1:
                return list(self)[index]
            if self._ordered:
                return list(self._rows[start:stop:step])
            return list(islice(iter(self), start, max(start, stop), step))
        size = len(self)
        position = index + size if index < 0 else index
        if not 0 <= position < size:
            raise IndexError(index)
        return self._rows[position] if self._ordered else next(islice(iter(self), position, None))


class _ThresholdMask:
    """Recent measurement intervals, protected by the view's rank lock.

    Store only observed values bracketing each bound. Any limit in this
    interval selects the same rows, including ties and missing values (+inf).
    """

    def __init__(self, *, ordered=False):
        self.ordered = ordered
        self.recent = []

    def match(self, column, bound):
        if self.ordered:
            return (1 << bisect_right(column, bound)) - 1
        for index, (lower, upper, mask) in enumerate(self.recent):
            if lower <= bound < upper:
                if index:
                    self.recent.insert(0, self.recent.pop(index))
                return mask
        lower, upper = -math.inf, math.inf
        # Pack the binary digits in C. Row zero is the least significant bit.
        digits = bytearray(b'0') * len(column)
        for i, value in enumerate(column):
            if value <= bound:
                digits[i] = 49  # ASCII '1'
                if value > lower:
                    lower = value
            elif value < upper:
                upper = value
        digits.reverse()
        mask = int(digits, 2)
        self.recent.insert(0, (lower, upper, mask))
        if len(self.recent) > _MAX_MASKS_PER_COLUMN:
            self.recent.pop()
        return mask


class _AgePrefix:
    """Recent expired prefixes by position count, never by request time."""

    def __init__(self, column, expired=0):
        self.order = array('I', sorted(range(len(column)), key=column.__getitem__))
        self.recent = OrderedDict()
        if expired:
            # All positions below the first cutoff form a strict prefix,
            # including ties. Only the count, never the cutoff, is retained.
            self.recent[expired.bit_count()] = expired

    def expired(self, column, cutoff):
        count = bisect_left(self.order, cutoff, key=column.__getitem__)
        if not count:
            return 0
        if count in self.recent:
            self.recent.move_to_end(count)
            return self.recent[count]
        # A moving clock can advance several different age limits between
        # polls. Start at the closest prefix, including the two endpoints.
        nearest = min((0, len(column), *self.recent), key=lambda prior: abs(prior - count))
        if nearest == len(column):
            mask = (1 << nearest) - 1
        else:
            mask = self.recent.get(nearest, 0)
        start, end = sorted((count, nearest))
        changes = bytearray((len(column) + 7) // 8)
        for position in self.order[start:end]:
            changes[position >> 3] |= 1 << (position & 7)
        mask ^= int.from_bytes(changes, 'little')
        self.recent[count] = mask
        if len(self.recent) > _MAX_MASKS_PER_COLUMN:
            self.recent.popitem(last=False)
        return mask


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
            if len(self.masks) >= _MAX_SCOPE_GROUPS:
                self.masks = None
                return
            bits = self.masks[fields] = bytearray(self.width)
        bits[i >> 3] |= 1 << (i & 7)

    def groups(self):
        return tuple(dict(zip(_SCOPE_FIELDS, fields), mask=int.from_bytes(bits, 'little'))
                     for fields, bits in (self.masks or {}).items())


class _MaskedRows(Sequence):
    """One request's matches. Skip blocks by population count on deep pages."""

    def __init__(self, rows, mask, groups):
        self.rows, self.mask, self.groups = rows, mask, groups

    def __len__(self):
        return self.mask.bit_count()

    def __getitem__(self, index):
        if not isinstance(index, slice):
            position = index + len(self) if index < 0 else index
            if not 0 <= position < len(self):
                raise IndexError(index)
            return self[position:position + 1][0]
        start, stop, step = index.indices(len(self))
        if step != 1:
            return self[:][index]
        if start >= stop:
            return []
        remaining = stop - start
        items = []
        data = self.mask.to_bytes((self.mask.bit_length() + 7) // 8, 'little')
        for offset in range(0, len(data), 128):
            block = int.from_bytes(data[offset:offset + 128], 'little')
            count = block.bit_count()
            if start >= count:
                start -= count
                continue
            while start:
                block &= block - 1
                start -= 1
            while block:
                items.append(self.rows[offset * 8 + (block & -block).bit_length() - 1])
                remaining -= 1
                if not remaining:
                    return items
                block &= block - 1
        return items


class _AgeBound(Sequence):
    """Scan only numeric columns. Fetch row objects when a page requests them.

    Positions live for one request and fit in 32 bits under _MAX_CHECKED_AT_ROWS.
    Each optional pair is a measurement column and its inclusive upper bound.
    """

    def __init__(self, rows, checked, cutoff, first=None, second=None):
        self._rows = rows
        if second is not None:
            values, bound = first
            other, maximum = second
            indices = (i for i, stamp in enumerate(checked)
                       if stamp >= cutoff and values[i] <= bound and other[i] <= maximum)
        elif first is not None:
            values, bound = first
            indices = (i for i, stamp in enumerate(checked) if stamp >= cutoff and values[i] <= bound)
        else:
            indices = (i for i, stamp in enumerate(checked) if stamp >= cutoff)
        self._positions = array('I', indices)

    def __len__(self):
        return len(self._positions)

    def __iter__(self):
        return map(self._rows.__getitem__, self._positions)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self._rows[i] for i in self._positions[index]]
        return self._rows[self._positions[index]]


def _age_cutoff(clock, max_age):
    """Smallest float ``checked_at`` with ``clock - checked_at <= max_age``, or ``None``."""
    try:
        now = float(clock)
        age = float(max_age)
    except (TypeError, ValueError, OverflowError):
        return None
    if not (math.isfinite(now) and math.isfinite(age)):
        return None
    cutoff = now - age
    if not math.isfinite(cutoff):
        return None
    if now - cutoff > age:
        cutoff = math.nextafter(cutoff, math.inf)
    else:
        previous = math.nextafter(cutoff, -math.inf)
        if now - previous <= age:
            cutoff = previous
    if not (math.isfinite(cutoff) and now - cutoff <= age
            and now - math.nextafter(cutoff, -math.inf) > age):
        return None
    return cutoff


def _copy_result(row, now):
    """Detach mutable output values only for rows that leave the service."""
    result = row.copy()
    checked = core._number(row.get('checked_at'))
    result['age_seconds'] = None if checked is None else now - checked
    result['source_keys'] = list(row.get('source_keys') or ())
    if isinstance(row.get('provider'), (dict, list)):
        result['provider'] = copy.deepcopy(row['provider'])
    return result


def _copy_page_items(rows, now, with_age):
    items = [_copy_result(row, now) for row in rows]
    if not with_age:
        for item in items:
            del item['age_seconds']
    return items


class Exports:
    """One coherent current generation, reloaded when its pointer or files change.

    The pointer names a generation and nothing else: a consumer that pinned a
    generation keeps reading that one, and a new publication does not move it.
   The re-read key is the generation plus
    its manifest digest, not an mtime, and a generation whose manifest does not
    verify is *refused* rather than served half-checked.
    """

    def __init__(self, directory, generation=None):
        self.directory = Path(directory)
        self.generation = generation
        self.lock = threading.Lock()
        self.key = None
        self.revision = 0
        self.visible = None
        self.rows = []
        self.status = {}
        self.detail = None
        self.reader_state = 'missing'
        self._cached = None
        self._deadlines = []
        self._eligible = bytearray()
        self._pointer = None

    def _current_pointer(self):
        """The parsed pointer and its manifest digest, decoded once per file version.

        Every read used to open, parse and re-hash an unchanged ``current.json``
        under ``self.lock``, so concurrent readers queued behind identical work.
        A publication replaces the pointer atomically (a new inode), and an
        in-place edit changes its size or timestamps.  The parse is reused only
        while that stamp is unchanged and the file is older than
        ``POINTER_SETTLE_SECONDS``, so a coarse file-system clock cannot hide a
        quick same-size rewrite.  The generation's checksums are still verified
        on every reload, exactly as before.
        """
        try:
            info = (self.directory / exportsvc.POINTER_NAME).stat()
        except OSError:
            self._pointer = None
            manifest = proxytool_export_manifest(self.directory)
            return manifest, _manifest_digest(manifest)
        stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        cached = self._pointer
        settled = time.time() - max(info.st_mtime, info.st_ctime) > POINTER_SETTLE_SECONDS
        if cached is not None and cached[0] == stamp and settled:
            return cached[1], cached[2]
        # Stat before read: a replacement between the two leaves a stamp that
        # cannot match the next stat, so the newer pointer is read again.
        manifest = proxytool_export_manifest(self.directory)
        digest = _manifest_digest(manifest)
        self._pointer = (stamp, manifest, digest) if manifest is not None else None
        return manifest, digest

    def _refuse(self, key, detail):
        if self.key != key or self._cached is None:
            self._clear(key, detail)
            status = dict(reader_state=self.reader_state, reader_detail=detail, state='error',
                          state_detail=detail, available=0, exported=0, stale=False)
            self._cached = _ExportView((), (), status, float('-inf'), float('inf'))
        return self._cached

    def _clear(self, key=None, detail=None):
        self.key = key
        self._cached = None
        self._deadlines = []
        self._eligible = bytearray()
        self.revision += 1
        self.visible = None
        self.rows = []
        self.status = {}
        self.detail = detail
        self.reader_state = 'broken' if detail else 'missing'

    def load(self):
        """External callers own the returned list, dictionaries and metadata."""
        view, now = self._timed_view()
        return [_copy_result(row, now) for row in view.fresh], copy.deepcopy(view.status)

    def _timed_view(self):
        # A concurrent reader may still be serializing its pinned window after
        # a later request has advanced the clock or selected a new generation.
        started = time.time()
        view = self._view()
        return view, started if view.since <= started < view.until else view.since

    def _view(self):
        """Check the publication on every call, and the clock on every cache hit."""
        with self.lock:
            # A pinned reader verifies its own status.json manifest below.
            # A different generation's pointer is not part of that snapshot:
            # including it here forced a full reload on every publication.
            manifest, digest = (None, None) if self.generation else self._current_pointer()
            generation = self.generation or (manifest or {}).get('generation')
            if generation:
                key = (generation, digest, _read_stamp(self.directory, generation))
            elif (self.directory / 'generations').is_dir() or (self.directory / 'current.json').exists():
                return self._refuse((None, 'pointer_unreadable'), 'E_STATE_NO_SNAPSHOT')
            else:
                key = ('legacy-root', _root_stamp(self.directory))

            if key != self.key:
                if generation:
                    try:
                        snapshot = exportsvc.load_snapshot(self.directory, generation=generation,
                                                           verify=True, include_samples=False)
                        records = snapshot.rows
                        status = snapshot.status.as_dict()
                    except exportsvc.ExportError as exc:
                        return self._refuse(key, exc.code)
                    except (OSError, ValueError, TypeError, RecursionError):
                        return self._refuse(key, 'E_STATE_NO_SNAPSHOT')
                else:
                    try:
                        records = json.loads((self.directory / 'ranked.json').read_text(encoding='utf-8'))
                    except FileNotFoundError:
                        self._clear(key)
                        self._cached = _ExportView((), (), {'reader_state': 'missing'},
                                                   float('-inf'), float('inf'))
                        return self._cached
                    except (OSError, ValueError, UnicodeError, RecursionError):
                        return self._refuse(key, 'E_STATE_NO_SNAPSHOT')
                    try:
                        status = json.loads((self.directory / 'status.json').read_text(encoding='utf-8'))
                    except (OSError, ValueError, UnicodeError):
                        status = {}
                    if not isinstance(records, list) or not isinstance(status, dict):
                        return self._refuse(key, 'E_STATE_SNAPSHOT_SCHEMA')
                    status = dict(status, schema_version=status.get('schema_version', 1),
                                  stop_reason='legacy', state='partial', complete=False)
                self.status = status
                self.reader_state = 'ok' if generation else 'legacy'
                self.key, self.detail, self._cached = key, None, None
                try:
                    self._refresh_time(time.time(), records)
                except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                    return self._refuse(key, 'E_STATE_SNAPSHOT_SCHEMA')
            now = time.time()
            cached = self._cached
            if cached is not None and cached.since <= now < cached.until:
                return cached
            if self.reader_state == 'broken':
                return self._refuse(key, self.detail)
            return self._refresh_time(now)

    def _refresh_time(self, now, records=None):
        """Rebuild on a different generation or clock rollback, otherwise visit due rows only."""
        old = self._cached
        rebuild = old is None or now < old.since
        rows = list(records) if records is not None else self.rows.copy()
        if not rebuild:
            indices = []
            while self._deadlines and self._deadlines[0][0] <= now:
                if len(indices) >= max(32, len(rows) // 4):
                    # A large jump is cheaper as one pass than N heap pops.
                    rebuild = True
                    break
                indices.append(heapq.heappop(self._deadlines)[1])
        if rebuild:
            self._deadlines = []
            self._eligible = bytearray(len(rows))
            indices = range(len(rows))
        removed = []
        gained = False
        for index in indices:
            row = rows[index]
            timing = time_state_of(row, now)
            state = timing['state']
            freshness = FRESHNESS_BY_STATE.get(state, 'unknown')
            code = TIME_STATE_CODES.get(state)
            if records is not None:
                rows[index] = public_row(row, now, _timing=timing)
            elif row['freshness'] != freshness or row['time_state'] != code:
                # A reader of an older window can still be serializing its page.
                rows[index] = dict(row, freshness=freshness, time_state=code,
                                   ttl_backfilled=bool(timing.get('ttl_backfilled')))
            if not rebuild:
                if self._eligible[index] and state != core.TIME_OK:
                    removed.append(row)
                elif not self._eligible[index] and state == core.TIME_OK:
                    gained = True
            self._eligible[index] = state == core.TIME_OK
            if state == core.TIME_OK:
                deadline = timing['valid_until']
            elif state == core.TIME_FUTURE:
                deadline = timing['checked_at'] - READ_POLICY.future_tolerance_seconds
            else:
                continue
            if rebuild:
                self._deadlines.append((deadline, index))
            else:
                heapq.heappush(self._deadlines, (deadline, index))
        if rebuild:
            heapq.heapify(self._deadlines)
        until = self._deadlines[0][0] if self._deadlines else float('inf')
        fresh = tuple(compress(rows, self._eligible))
        visible = self.key, tuple(map(itemgetter('proxy'), fresh))
        if visible != self.visible:
            self.visible = visible
            self.revision += 1
        self.rows = rows
        # Removing an earlier expiry leaves the set deadline and run state
        # intact. Re-evaluate the full status for admissions and the final loss.
        shrinking = not rebuild and not gained
        if shrinking and fresh and _number(old.status.get('expires_at'), 0) > now:
            status = dict(old.status, available=len(fresh))
        else:
            status = dict(self.status)
            if status:
                _apply_set_state(status, fresh, rows, now=now)
            status.update(reader_state=self.reader_state, reader_detail=self.detail, available=len(fresh))
        current = _ExportView(tuple(rows), fresh, status, now, until)
        if shrinking and fresh:
            current.retain_indexes(old, removed)
        self._cached = current
        return current


def _root_stamp(root):
    import hashlib
    parts = []
    for name in ('ranked.json', 'status.json'):
        try:
            stat = (root / name).stat()
        except OSError:
            parts.append(f'{name}:missing')
            continue
        parts.append(f'{name}:{stat.st_ino}:{stat.st_ctime_ns}:{stat.st_mtime_ns}:{stat.st_size}')
    return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()


def _manifest_digest(pointer):
    """One identity for a published generation: the checksums it advertises."""
    import hashlib
    manifest = (pointer or {}).get('manifest')
    if not isinstance(manifest, dict) or not manifest:
        return None
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode('utf-8')).hexdigest()


def _read_stamp(directory, generation):
    """Did the two files this reader actually reads change since last time?

    The manifest proves a generation is intact; this proves the reader is
    looking at the same bytes it verified last time.  Both are needed: a
    checksum alone would happily keep serving a cached answer after somebody
    edited the file behind the reader's back, and the contract's answer to that
    is a refusal, not a stale cache hit.
    """
    root = Path(directory)/'generations'/generation
    parts = []
    for name in ('ranked.json', 'status.json'):
        try:
            stat = (root / name).stat()
        except OSError:
            parts.append(f'{name}:missing')
            continue
        parts.append(f'{name}:{stat.st_ino}:{stat.st_ctime_ns}:{stat.st_size}:{stat.st_mtime_ns}')
    return '|'.join(parts)


def _apply_set_state(status, admitted, rows, *, now=None):
    """Fill the set-level fields the way the contract separates them (§4.3).

    ``state`` describes the run, ``state_detail`` the reason the set is what it
    is, and ``expires_at`` the lifetime of the *set* -- the newest member, never
    ``min()`` over the rows, which is what made one dead address empty a whole
    pool.
    """
    now = time.time() if now is None else now
    status.setdefault('generation', None)
    expires_at = status.get('expires_at')
    if admitted:
        try:
            newest = max(float(row.get('valid_until') or 0) for row in admitted)
            expires_at = max(float(expires_at or 0), newest)
        except (TypeError, ValueError, OverflowError):
            pass
    status['expires_at'] = expires_at
    status['valid_until'] = expires_at
    # A status with no counts of its own keeps them absent rather than inventing
    # zeros: "0 checked" and "we do not know" are different answers.
    status.setdefault('checked', None)
    status.setdefault('scope_candidates', None)
    if not admitted:
        if rows:
            status['state'] = 'stale'
            status['state_detail'] = status.get('state_detail') or 'all_expired'
            status['stale'] = True
        else:
            status['state'] = status.get('state') if status.get('state') != 'stale' else 'empty'
            status['state_detail'] = status.get('state_detail') or 'empty_no_match'
            status['stale'] = False
        return
    status['stale'] = False
    try:
        status['complete'] = bool(status.get('complete')) and float(expires_at or 0) > now
    except (TypeError, ValueError, OverflowError):
        status['complete'] = False
    if status.get('state') == 'stale':
        status['state'] = 'complete' if status['complete'] else 'partial'
        status['state_detail'] = 'ok'
    status.setdefault('state_detail', 'ok')
    status.setdefault('available', len(admitted))


def parse_query(query):
    """Validated filters from a query string; raises ValueError with a message."""
    values = {key: items[-1] for key, items in parse_qs(query, keep_blank_values=True).items()}
    protocol = values.get('protocol', 'all') or 'all'
    if protocol == 'socks5h':
        protocol = 'socks5'
    if protocol not in PROTOCOLS:
        raise ValueError('protocol: all, http, https or socks5')
    countries = geoip.parse_countries(values.get('country', ''))
    minimum = values.get('anonymity', 'any') or 'any'
    if minimum not in anonymity.MIN_LEVELS:
        raise ValueError('anonymity: any, anonymous or elite')
    fmt = values.get('format', 'json') or 'json'
    if fmt not in FORMATS:
        raise ValueError('format: json, txt or hostport')
    try:
        max_latency = float(values.get('max_latency') or 0)
        min_mbps = float(values.get('min_mbps') or 0)
        limit = int(values.get('limit') or 0)
    except ValueError:
        raise ValueError('max_latency, min_mbps and limit must be numbers') from None
    if not 0 <= max_latency < float('inf') or not 0 <= min_mbps < float('inf') or not 0 <= limit <= MAX_LIMIT:
        raise ValueError('max_latency, min_mbps and limit must not be negative')
    hosting = values.get('hosting', '')
    if hosting not in ('', '0', '1'):
        raise ValueError('hosting: 0 (hide hosting providers) or 1 (only hosting providers)')
    freshness = values.get('freshness', 'fresh') or 'fresh'
    if freshness not in FRESHNESS_MODES:
        raise ValueError('freshness: fresh, expired, unknown or all')
    return dict(protocol=protocol, countries=countries, anonymity=minimum, max_latency=max_latency,
                min_mbps=min_mbps, limit=limit, format=fmt, hosting=hosting, freshness=freshness)


def policy_of(query, *, min_success=2/3, strict=False, denylist=None, max_age_seconds=None):
    """The one admission policy the read paths share."""
    return core.Policy(
        max_age_seconds=float(max_age_seconds or core.DEFAULT_MAX_AGE_SECONDS),
        min_success=min_success, min_anonymity=query.get('anonymity', 'any'),
        strict=strict, protocol=query.get('protocol', 'all'),
        countries=frozenset(query.get('countries') or ()),
        exclude_hosting=query.get('hosting') == '1',
        max_latency_ms=query.get('max_latency') or None,
        denied=frozenset(denylist.proxies) if denylist else frozenset(),
        deny_match=denylist.match if denylist else None,
        allow_missing_identity=True, protocol_of=proxy_protocol)


def select(rows, query, *, denylist=None, now=None, workbench=None, limit=None):
    """The rows a query selects, decided by the one admission contract.

    Every surface that shows a list -- CLI ``get``, the GUI table and this API --
    calls this function, so one scope gives one set (F18, F29 acceptance 7).
    The country part is ``geo``'s rule, reached through ``workbench`` when the
    caller has one, so this list and an export cannot disagree about a row.
    """
    now = time.time() if now is None else now
    policy = policy_of(query, denylist=denylist)
    rank = anonymity.LEVEL_RANK
    wanted = query.get('freshness', 'fresh')
    keep_min_mbps = query.get('min_mbps') or 0
    max_latency = float(query.get('max_latency') or 0)
    hosting = query.get('hosting')
    selected = []
    for row in rows:
        if wanted != 'all' and freshness_of(row, now) != wanted:
            continue
        if keep_min_mbps and (row.get('mbps') or 0) < keep_min_mbps:
            continue
        if max_latency:
            latency = row.get('latency_ms')
            if latency is None or latency > max_latency:
                continue
        if hosting in ('0', '1') and bool(row.get('hosting')) is not (hosting == '1'):
            continue
        if query.get('anonymity', 'any') != 'any' and \
                rank.get(row['anonymity'] or 'unknown', -1) < rank[query['anonymity']]:
            continue
        if policy.protocol and policy.protocol != 'all' and row['protocol'] != policy.protocol:
            continue
        selected.append(row)
        if limit and not policy.countries and len(selected) >= limit:
            break
    return country_selected(selected, query, now=now, workbench=workbench)


#: The one country rule of F08, applied to a set of rows.
#:
#: This used to be ``row['country'] not in query['countries']`` written out
#: here and again in ``_matches`` -- an include-only test that could not say
#: "not this country", could not compare the exit country, and dropped an
#: unknown country without saying so.  The criterion was already written, in
#: ``geo``, and already reached by the CLI, the export and the GUI list; it
#: simply was not on this path, so two copies of the rule answered for the
#: same rows.  Both copies now call the same function, which is read-only and
#: starts nothing.
def country_criterion_of(query, *, basis='endpoint', unknown='exclude'):
    """The criterion this API's query asks for, or an empty one."""
    from . import geo
    wanted = query.get('countries') if isinstance(query, dict) else None
    if not wanted:
        return geo.CountryCriterion()
    return geo.parse_criterion({'include': list(wanted), 'basis': basis, 'unknown': unknown})


def country_selected(rows, query, *, now=None, workbench=None):
    """The rows one country criterion keeps, through the rule the export uses."""
    from . import proxytool
    wanted = query.get('countries') if isinstance(query, dict) else None
    if not wanted:
        return list(rows)
    criterion = country_criterion_of(query)
    if workbench is not None:
        return list(workbench.filter_by_country(rows, criterion, now=now).kept)
    return list(proxytool.filter_by_country(rows, criterion, now=now).kept)


def country_matches(row, query, *, now=None, workbench=None):
    """Whether one row satisfies the query's country criterion."""
    return bool(country_selected([row], query, now=now, workbench=workbench))


def _number(value, missing):
    try:
        return float(value) if value is not None else missing
    except (TypeError, ValueError):
        return missing


#: The order each ``sort`` names, over the published row: the same keys, in the
#: same priority, as the engine's own ``EXPORT_ORDERS`` puts them in SQL.
_SORT_KEYS = {
    'quality': lambda row: (-_number(row.get('score'), float('-inf')),
                            _number(row.get('latency_ms'), float('inf')), row.get('proxy') or ''),
    'speed': lambda row: (_number(row.get('latency_ms'), float('inf')),
                          -_number(row.get('reliability'), float('-inf')), row.get('proxy') or ''),
    'stability': lambda row: (_number(row.get('jitter_ms'), float('inf')),
                              _number(row.get('latency_ms'), float('inf')), row.get('proxy') or ''),
    'uptime': lambda row: (-_number(row.get('uptime'), float('-inf')),
                           -_number(row.get('checks'), float('-inf')),
                           -_number(row.get('score'), float('-inf')), row.get('proxy') or ''),
    'bandwidth': lambda row: (row.get('mbps') is None, -_number(row.get('mbps'), 0.0),
                              -_number(row.get('score'), float('-inf')), row.get('proxy') or ''),
}
_DEFAULT_SORT_KEYS = dict(_SORT_KEYS)
_SORT_FIELDS = {
    'quality': ('score', 'latency_ms'),
    'speed': ('latency_ms', 'reliability'),
    'stability': ('jitter_ms', 'latency_ms'),
    'uptime': ('uptime', 'checks', 'score'),
    'bandwidth': ('mbps', 'score'),
}


def _numeric_column(rows, field, missing):
    """Homogeneous float list for one field, or ``(None, False)`` for legacy/NaN rows."""
    return _numeric_values([row[field] for row in rows], missing)


def _numeric_values(values, missing):
    types = set(map(type, values))
    if not (types <= _NUMERIC_OR_NONE):
        return None, False
    has_none = type(None) in types
    if int in types:
        values = [missing if v is None else float(v) for v in values] if has_none else list(map(float, values))
    elif has_none:
        values = [missing if v is None else v for v in values]
    if math.isnan(sum(values)):
        return None, False
    return values, has_none


def _quality_ordered(rows):
    """Prove the published order matches the default key, including every tie."""
    previous_score = math.inf
    previous_latency = -math.inf
    previous_proxy = ''
    try:
        for row in rows:
            score, latency, proxy = row['score'], row['latency_ms'], row['proxy']
            if (type(score) not in _NUMERIC_OR_NONE or type(latency) not in _NUMERIC_OR_NONE
                    or type(proxy) is not str):
                return False
            score = -math.inf if score is None else float(score)
            latency = math.inf if latency is None else float(latency)
            if score != score or latency != latency or score > previous_score:
                return False
            if score == previous_score and (latency < previous_latency or
                                             (latency == previous_latency and proxy < previous_proxy)):
                return False
            previous_score, previous_latency, previous_proxy = score, latency, proxy
    except (KeyError, OverflowError):
        return False
    return True


def _sort_order(rows, name, columns=None):
    """Permutation of ``rows`` matching ``_DEFAULT_SORT_KEYS[name]``, or ``None``."""
    if columns is not None:
        proxies, values, lats = columns
    elif name in ('quality', 'speed'):
        # A shuffled snapshot can be much larger than the CPU cache. Read
        # its three sort fields together before sorting the compact columns.
        field = 'score' if name == 'quality' else 'reliability'
        proxies, values, lats = [], [], []
        for row in rows:
            proxies.append(row['proxy'])
            values.append(row[field])
            lats.append(row['latency_ms'])
    else:
        proxies = [row['proxy'] for row in rows]
    if not (set(map(type, proxies)) <= _STR_TYPES):
        return None
    order = list(range(len(rows)))
    if name in ('quality', 'speed'):
        values, _ = _numeric_values(values, -math.inf)
        lats, _ = _numeric_values(lats, math.inf)
        if values is None or lats is None:
            return None
        order.sort(key=proxies.__getitem__)
        if name == 'speed':
            if values and values.count(values[0]) != len(values):
                order.sort(key=values.__getitem__, reverse=True)
            order.sort(key=lats.__getitem__)
        else:
            order.sort(key=lats.__getitem__)
            order.sort(key=values.__getitem__, reverse=True)
        return order
    if name == 'bandwidth':
        raw_mbps = [row['mbps'] for row in rows]
        types = set(map(type, raw_mbps))
        if not (types <= _NUMERIC_OR_NONE):
            return None
        has_none = type(None) in types
        if int in types:
            mbps = [-math.inf if v is None else float(v) for v in raw_mbps] if has_none else list(map(float, raw_mbps))
        elif has_none:
            mbps = [-math.inf if v is None else v for v in raw_mbps]
        else:
            mbps = raw_mbps
        scores, _ = _numeric_column(rows, 'score', -math.inf)
        if math.isnan(sum(mbps)) or scores is None:
            return None
        order.sort(key=proxies.__getitem__)
        order.sort(key=scores.__getitem__, reverse=True)
        order.sort(key=mbps.__getitem__, reverse=True)
        if has_none:
            order = [i for i in order if raw_mbps[i] is not None] + [i for i in order if raw_mbps[i] is None]
        return order
    if name == 'stability':
        jitters, _ = _numeric_column(rows, 'jitter_ms', math.inf)
        lats, _ = _numeric_column(rows, 'latency_ms', math.inf)
        if jitters is None or lats is None:
            return None
        order.sort(key=proxies.__getitem__)
        order.sort(key=lats.__getitem__)
        order.sort(key=jitters.__getitem__)
        return order
    if name == 'uptime':
        uptimes, _ = _numeric_column(rows, 'uptime', -math.inf)
        checks, _ = _numeric_column(rows, 'checks', -math.inf)
        scores, _ = _numeric_column(rows, 'score', -math.inf)
        if uptimes is None or checks is None or scores is None:
            return None
        order.sort(key=proxies.__getitem__)
        order.sort(key=scores.__getitem__, reverse=True)
        order.sort(key=checks.__getitem__, reverse=True)
        order.sort(key=uptimes.__getitem__, reverse=True)
        return order
    return None


def sort_rows(rows, sort):
    """Rows in the order ``sort`` asks for.

    ``recommended`` (or no sort) is the order the snapshot was published in:
    the recommendation score is computed at export time and is not a field of
    the published row, so it cannot be recomputed here.
    """
    name = str(sort or '')
    key = _SORT_KEYS.get(name)
    if not key:
        return list(rows)
    if key is _DEFAULT_SORT_KEYS.get(name):
        items = rows if isinstance(rows, (list, tuple)) else list(rows)
        if name == 'quality' and _quality_ordered(items):
            return list(items)
        if not 128 <= len(items) <= _MAX_SORT_ROWS:
            return sorted(items, key=key)
        try:
            order = _sort_order(items, name)
        except (KeyError, TypeError, ValueError, OverflowError):
            order = None
        if order is not None:
            return list(map(items.__getitem__, order))
        return sorted(items, key=key)
    return sorted(rows, key=key)


# ---------------------------------------------------------------------------
# The service layer /v1 is built on
# ---------------------------------------------------------------------------


class WorkbenchService(apiv1.Service):
    """The engine behind ``/v1``: one read of the pinned generation, one scope.

    Every operation that answers "which rows exist" goes through the same
    :class:`Exports` reader and the same admission policy the CLI and the GUI
    use.  An operation that is not wired raises ``NotImplementedError``, which
    ``apiv1`` turns into an honest ``E_SERVICE_UNAVAILABLE`` naming the
    operation -- never a fabricated empty answer.
    """

    REQUIRED = apiv1.Service.REQUIRED

    def __init__(self, data, exports=None, key_store=None, db_path=None, clock=None):
        self.data = Path(data)
        self.exports = exports or Exports(self.data / 'exports')
        self.db_path = Path(db_path) if db_path else self.data / 'proxies.sqlite3'
        self.keys = key_store
        self.clock = clock or time.time
        self._lock = threading.RLock()
        self.started = self.clock()
        self._private_find_plans = {}
        self._match_tags = {}
        self._progress_version = api_job_reads.ProgressVersion()
        self._reuse_stream_reader = False
        self._idle_stream_reader = None
        self.reservations = Reservations(self.clock)

    # -- helpers -----------------------------------------------------------

    def connection(self, *, check_same_thread=True):
        """A read-only connection; the API never writes to the database."""
        if not self.db_path.is_file():
            return None
        try:
            conn = sqlite3.connect(self.db_path.absolute().as_uri() + '?mode=ro', uri=True, timeout=2,
                                   check_same_thread=check_same_thread)
            conn.row_factory = sqlite3.Row
            return conn
        except sqlite3.Error:
            return None

    def published_profile_id(self):
        """The profile the published snapshot names, or a stable placeholder.

        A collect-only run that is not given a profile still has to record a
        scope: an empty id would make the job unaddressable, so the published
        one is used and the caller can always override it.
        """
        profile = self.exports.status.get('profile')
        return str(profile or 'unprofiled')

    def writable_connection(self):
        """A writable connection for the operations a key is allowed to perform.

        The API never writes measurement data, but a management key does create
        and rename collections; that goes through the same schema helpers the
        engine uses, never through raw SQL.
        """
        if not self.db_path.is_file():
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no data folder'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        conn = sqlite3.connect(self.db_path, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    def scope_of(self, status):
        """The scope a published snapshot declares, never a guess."""
        return core.Scope(str(status.get('collection_id') or ''),
                          str(status.get('profile') or status.get('profile_id') or ''),
                          int(status.get('profile_revision') or 1),
                          str(status.get('network_id') or 'default'))

    def rows_for(self, query=None, wanted=None):
        """The rows a request may see, and the status of the generation they are from.

        ``wanted`` is the set of freshness views the caller asked for; every row
        keeps its own ``freshness`` value and its own reason, so a mixed-age set
        stays mixed instead of being sorted into "there is nothing here".
        """
        view, now = self.exports._timed_view()
        views = wanted if isinstance(wanted, (set, frozenset)) else {str(wanted or 'fresh')}
        rows = view.fresh if views == {'fresh'} else (r for r in view.rows if r['freshness'] in views)
        return [_copy_result(row, now) for row in rows], copy.deepcopy(view.status)

    def page(self, items, stream_id, offset=0, limit=None):
        """One page plus the ``(stream_id, seq)`` cursor the contract defines.

        Rows are numbered from 1: ``next_seq`` is the sequence number of the
        first row of the next page, so the offset it resumes at is one less
        (:meth:`_offset`).
        """
        start = max(0, int(offset or 0))
        window = items[start:start + limit] if limit else items[start:]
        return {'items': window, 'stream_id': stream_id,
                'cursor_seq': start + len(window) if window else None,
                'next_seq': start + len(window) + 1 if window and start + len(window) < len(items) else None,
                'total': len(items)}

    @staticmethod
    def _offset(call):
        """The offset a :meth:`page` cursor resumes at.

        The cursor carries ``next_seq``, the 1-based number of the next row.
        Reading it as an offset (``schedules.list`` did) skipped one row per
        page, and ignoring it (every result listing did) served page one again
        forever.
        """
        query = getattr(call, 'query', None) or {}
        return max(0, int(query.get('cursor_seq') or 0) - 1)

    def _paged(self, call, items, stream_id, **extra):
        """A whole list cut to the page the caller asked for.

        Most listings used to return every row with ``next_seq: None`` and
        read no ``limit`` at all, although the route declares both ``limit``
        and ``cursor``: a declared parameter that is silently ignored.
        """
        limit = (getattr(call, 'query', None) or {}).get('limit')
        body = self.page(list(items), stream_id, self._offset(call), int(limit) if limit else None)
        body.update(extra)
        return body

    def queue_state(self):
        # Admission includes paused jobs. A single query keeps the three
        # counters on the same committed snapshot during worker transitions.
        with self._job_reader() as store:
            counts = store.active_counts() if store else {}
        return dict(depth=sum(counts.values()), capacity=apiv1.ApiConfig().max_queue_depth,
                    queued=counts.get('queued', 0), running=counts.get('running', 0),
                    paused=counts.get('paused', 0))

    # -- dispatch ----------------------------------------------------------

    def invoke(self, operation, call):
        handler = getattr(self, '_op_' + operation.replace('.', '_'), None)
        if handler is None:
            raise NotImplementedError(operation)
        if getattr(getattr(call, 'principal', None), 'kind', None) == 'team_guest':
            from . import team_reader
            return team_reader.read(self, operation, call, handler)
        return handler(call)

    # -- service area ------------------------------------------------------

    def _op_service_state(self, call):
        view = self.exports._view()
        rows, status = view.fresh, view.status
        return {'version': PRODUCT_VERSION, 'queue': self.queue_state(),
                'pools': self._pools_summary(), 'generation': status.get('generation'),
                'available': len(rows), 'state': status.get('state'),
                'state_detail': status.get('state_detail'),
                'collection_id': status.get('collection_id'),
                'profile': status.get('profile')}

    def _op_service_version(self, call):
        return {'product': PRODUCT_NAME, 'version': PRODUCT_VERSION,
                'api_version': '1', 'schema_version': exportsvc.SNAPSHOT_SCHEMA_VERSION}

    def _op_service_health(self, call):
        view = self.exports._view()
        rows, status = view.fresh, view.status
        return {'state': 'error' if status.get('reader_state') == 'broken' else 'ok',
                'reader_state': status.get('reader_state'), 'detail': status.get('reader_detail'),
                'available': len(rows), 'generation': status.get('generation')}

    def _op_service_capabilities(self, call):
        from . import proxytool as engine
        return {'permissions': sorted(apiv1.PERMISSIONS),
                'sorts': list(SORTS),
                'protocols': list(PROTOCOLS), 'formats': list(FORMATS),
                'freshness': list(FRESHNESS_MODES),
                'snapshot_schema_versions': list(exportsvc.SUPPORTED_SCHEMA_VERSIONS),
                # What is really measured, and what is declared unsupported:
                # a websocket, a long connection, media, UDP or HTTP/3 is
                # reported as unprobed rather than as a passing GET.
                'probes': engine.capability_manifest(),
                # The one country criterion every surface filters with.
                'country': {'basis': 'endpoint', 'unknown': 'exclude',
                            'digest': engine.criterion_digest()},
                'network': {'bind': 'loopback'}}

    def _op_service_readiness(self, call):
        view = self.exports._view()
        state = view.status.get('reader_state')
        return {'ready': state == 'ok', 'available': len(view.fresh), 'reader_state': state}

    def _op_service_queue(self, call):
        return self.queue_state()

    # -- results -----------------------------------------------------------

    def _result_page(self, call, rows, status, *, now, limit=None, epoch=None):
        limit = min(int(limit or call.query.get('limit') or 100), 1000)
        # The cursor is the only way a caller can ask for the next page; the
        # page used to be read from an ``offset`` no route declares, so
        # following ``next_cursor`` returned the first page again forever.
        offset = self._offset(call)
        stream_id = f'generation:{status.get("generation") or "none"}'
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
        allowed = _scope_values(call.principal, 'collections')
        # Every row of this generation inside the key's scope: the per-row
        # collection check could not remove anything.
        in_scope = allowed is None or view.all_collections_allowed(allowed)
        countries = geoip.parse_countries(str(query['country'])) if query.get('country') else ()
        # A legacy table can contain non-numeric or NaN sort keys. Keep
        # its original sort-before-filter order even for a single country.
        if views == {'fresh'} and (not countries or status.get('reader_state') == 'ok'):
            # Same rows and order as filtering ``ordered(sort)`` by protocol,
            # without one pass over the whole generation per page.
            indexed = protocol if protocol in PROTOCOLS and protocol != 'all' else None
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
            rows = sort_rows((row for row in view.rows if row['freshness'] in views), query.get('sort'))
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
                return _LatencyBound(rows, column, bound, ordered=sort == 'speed')
            if sort == 'speed':
                return _AgeBound(rows, islice(checked, bisect_right(column, bound)), cutoff)
            return _AgeBound(rows, checked, cutoff, (column, bound))
        return _AgeBound(rows, checked, cutoff)

    def _op_results_list(self, call):
        rows, view, now = self._selected_rows(call)
        return self._result_page(call, rows, view.status, now=now, epoch=view.page_epoch)

    def _op_results_random(self, call):
        rows, view, now = self._selected_rows(call)
        status = view.status
        # The route declares ``count`` (default 1); ``limit`` is not even a
        # parameter of this route, so reading it always gave one row.
        count = min(int(call.query.get('count') or 1), 100)
        if isinstance(rows, _LatencyBound):
            rows = list(rows)
        picked = random.sample(rows, min(len(rows), count)) if rows else []
        return {'items': [_copy_result(row, now) for row in picked],
                'stream_id': f'generation:{status.get("generation") or "none"}',
                'next_seq': None, 'generation': status.get('generation')}

    def _op_results_top(self, call):
        rows, view, now = self._selected_rows(call)
        count = min(int(call.query.get('count') or 10), apiv1.MAX_PAGE_LIMIT)
        return self._result_page(call, rows[:count], view.status, now=now, limit=count)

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
            from .jobs import scope_sql
            clauses, args = scope_sql(_scope_values(call.principal, 'collections'),
                                      _scope_values(call.principal, 'pools'))
            # A published address can also have observations from unrelated
            # private jobs. Apply job visibility before the 200-row window.
            visible = ("AND EXISTS (SELECT 1 FROM job j WHERE j.id=observations.job_id AND "
                       + " AND ".join(clauses) + ") ") if clauses else ""
            rows = conn.execute(
                'SELECT o.* FROM (SELECT rowid AS rid FROM observations '
                f'WHERE endpoint_id=? {visible}ORDER BY finished_at DESC LIMIT 200) recent '
                'CROSS JOIN observations o ON o.rowid=recent.rid', (endpoint, *args))
            items = [dict(item) for item in rows]
        except sqlite3.Error:
            items = []
        finally:
            if conn is not None:
                conn.close()
        return {'items': items, 'stream_id': f'observations:{endpoint}', 'next_seq': None}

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

    # -- status and exports -------------------------------------------------

    def _op_service_status(self, call):
        view = self.exports._view()
        rows, status = view.fresh, view.status
        body = copy.deepcopy(status)
        body['available'] = len(rows)
        body['rows_total'] = len(view.rows)
        body['endpoints'] = ENDPOINTS
        body['service'] = PRODUCT_NAME
        body['version'] = PRODUCT_VERSION
        return body

    def _guarded_artifact(self, call, artifact_id):
        """The artifact, but only when the key's scope names its collection.

        The three artifact reads declared no ``scope=`` on their routes and looked
        the row up by primary key alone, so a key restricted to collection A read
        and downloaded the artifact of collection B.  The backstop guard could not
        catch it: it inspects the top level of the answer, and these operations
        return ``{"item": {...}}`` (F29, acceptance 5).
        """
        artifact = self._artifact(artifact_id)
        if not self._guard_objects([artifact], call, 'collection_id', 'collections'):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': artifact_id},
                                 action=apiv1.tr('объект вне scope ключа',
                                                  'the object is outside the key scope'))
        return artifact

    def _op_exports_status(self, call):
        return {'item': self._guarded_artifact(call, call.params.get('id'))}

    def _op_exports_compatibility(self, call):
        artifact = self._guarded_artifact(call, call.params.get('id'))
        return {'item': dict(artifact, compat=artifact.get('compat') or {})}

    def _op_exports_download(self, call):
        """Serve one file of a recorded artifact, and only that file.

        ``export_artifact`` (migration 11) records the *generation*, not a
        directory, so the directory is derived from the generation the export
        published.  Reading ``artifact['directory']`` here raised a ``KeyError``
        and the download answered 500 for every artifact the API had just
        written.  The manifest recorded in the same row is the allow-list: a
        name that is not in it is a 404 even if a file of that name exists.
        """
        artifact = self._guarded_artifact(call, call.params.get('id'))
        generation = str(artifact.get('generation') or '')
        if not generation or not exportsvc.GENERATION_PATTERN.fullmatch(generation):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'id': call.params.get('id'), 'reason': 'no generation'})
        directory = self.exports.directory / 'generations' / generation
        name = str(call.params.get('name') or '')
        recorded = (artifact.get('manifest_json') or {})
        if name not in recorded:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'name': name, 'files': sorted(recorded)})
        target = directory / name
        if not target.is_file() or target.resolve().parent != directory.resolve():
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'name': name})
        return {'data': target.read_bytes(), 'filename': target.name,
                'content_type': _artifact_content_type(name),
                # The generation's own status records whether the artifact was
                # cut with credential references in it.  A redacted identity (a
                # subscription, the legacy token) is refused such an artifact by
                # ``apiv1`` instead of receiving bytes it may not read.
                'secrets': _artifact_is_secret(directory, name)}

    def _op_checks_collect(self, call):
        """Accept a collection run and hand it to the job store.

        The engine runs the work in its own process; what this returns is the
        durable job record, so the same idempotency key can be replayed and a
        client can watch the run without owning it (F11, F29 acceptance 3).
        """
        from . import jobrunner, jobs as jobs_module

        body = call.body or {}
        budgets = self._check_job_options(body, 'collect')
        collection_id = str(body.get('collection_id') or schema_public_collection())
        apiv1.require_scope(call.principal, 'collection', collection_id)
        # A collect run still measures something, so the scope names the profile
        # it runs under; the published one is the default rather than a blank.
        profile_id = str(body.get('profile_id') or self.published_profile_id())
        revision = int(body.get('profile_revision') or 1)
        store, conn = self._job_store()
        if store is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no writable database'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        try:
            if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                (collection_id,)).fetchone():
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            scope = jobs_module.Scope(collection_id=collection_id, profile_id=profile_id,
                                      profile_revision=revision,
                                      filters={'mode': str(body.get('mode') or 'collect_only'),
                                               'want': int(body.get('want') or 0)}, budgets=budgets)
            job = store.submit('collect', scope, (), idempotency_key=call.idempotency_key)
        except jobs_module.JobError as exc:
            raise apiv1.ApiError('E_CONFLICT_BUSY', status=409,
                                 details={'reason': str(exc)},
                                 action=tr('дождитесь окончания текущего задания',
                                           'wait for the running job to finish')) from None
        finally:
            _close(conn)
        jobrunner.notify_queued(self.db_path, job)
        return {'job_id': job.id, 'state': job.state, 'collection_id': collection_id,
                'created_at': job.created_at}

    def _op_checks_recheck(self, call):
        return self._submit_collection_job(call, 'recheck')

    def _profile_store(self):
        from . import profiles as profiles_module
        try:
            conn = self.writable_connection()
        except apiv1.ApiError:
            return None, None
        try:
            profiles_module.verify_schema(conn)
            return profiles_module.ProfileStore(conn), conn
        except Exception:
            _close(conn)
            return None, None

    def _op_profiles_create(self, call):
        from . import profiles as profiles_module
        store, conn = self._profile_store()
        if store is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no writable database'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        body = call.body or {}
        name = str(body.get('name') or '').strip()
        try:
            spec = profiles_module.create_spec(**spec_of(body))
            ref = store.create(name, spec)
        except profiles_module.ProfileError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc),
                                 details={'name': name}) from None
        finally:
            _close(conn)
        return {'id': ref.profile_id, 'revision': ref.revision, 'name': name}

    def _op_profiles_update_version(self, call):
        from . import profiles as profiles_module
        store, conn = self._profile_store()
        if store is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                 details={'reason': 'no writable database'},
                                 action=tr('откройте папку данных программы',
                                           'open the program data folder first'))
        identifier = str(call.params.get('id') or '')
        profile_id, _, revision = identifier.partition('@')
        body = call.body or {}
        try:
            current = store.head(profile_id)
            if call.expected_revision is not None and \
                    int(call.expected_revision) != int(current.revision):
                # The caller edited an older version: refuse instead of
                # overwriting what it never saw.
                raise apiv1.ApiError(
                    'E_CONFLICT_REVISION',
                    details={'expected': call.expected_revision, 'current': current.revision,
                             'profile_id': profile_id},
                    action=tr('перечитайте профиль и повторите',
                              'read the profile again and retry'))
            ref = store.update(profile_id, profiles_module.create_spec(**spec_of(body, current.spec)),
                               base_revision=current.revision, name=body.get('name'))
        except profiles_module.ProfileError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc),
                                 details={'profile_id': profile_id}) from None
        finally:
            _close(conn)
        return {'id': ref.profile_id, 'revision': ref.revision,
                'name': body.get('name') or current.name,
                'profile_id': ref.profile_id, 'profile_revision': ref.revision}

    def _op_exports_create(self, call):
        """Create an export artifact, through the engine's own export path.

        This route used to answer 409 and tell the caller to use the GUI or the
        CLI, which left the key the bootstrap hands out unable to finish a
        check without a manual step.  An administrator with a key must be able
        to import, check, read and export without leaving the API.

        Only ``proxytool.export`` builds a generation, and only it decides
        whether the active pointer moves: ``kind='published'`` publishes,
        ``kind='selection'`` and ``kind='diagnostic'`` are separate artifacts
        that never touch the active pool.
        """
        from . import proxytool as engine

        def action(workbench):
            body = call.body or {}
            kind = str(body.get('kind') or 'published')
            if kind not in exportsvc.ARTIFACT_KINDS:
                raise apiv1.field_error('kind', tr(
                    f'вид артефакта: {", ".join(exportsvc.ARTIFACT_KINDS)}',
                    f'artifact kind: {", ".join(exportsvc.ARTIFACT_KINDS)}'))
            conn = workbench.conn
            profile = str(body.get('profile_id') or self.published_profile_id())
            if not conn.execute('SELECT 1 FROM profiles WHERE id=?', (profile,)).fetchone():
                row = conn.execute('SELECT id FROM profiles ORDER BY created_at DESC LIMIT 1').fetchone()
                if row is None:
                    raise apiv1.ApiError(
                        'E_STATE_NO_SNAPSHOT', status=409,
                        details={'reason': 'no check profile has been measured yet'},
                        action=tr('запустите проверку, затем повторите экспорт',
                                  'run a check, then export again'))
                profile = str(row[0])
            collection = str(body.get('collection_id') or schema_public_collection())
            # ``endpoint_ids`` is the selection: named endpoints become a
            # ``kind='selection'`` artifact that never moves the active pool.
            chosen = _endpoint_values(body)
            if chosen and kind == 'published':
                kind = 'selection'
            selection = self._canonical_selection(workbench, chosen) if chosen else None
            client_target = str(body.get('format') or '') or None
            # `include_secrets` asks for credential *references*, never values: the
            # mode name is `reference`, and it was `include` -- a value outside
            # `CREDENTIALS_MODES`, so `ExportOptions` refused the request after the
            # `export.secret` check had already passed and the caller saw a 500
            # instead of an artifact.
            wants_secrets = bool(body.get('include_secrets'))
            report = engine.export(
                conn, profile, workbench.data / 'exports',
                collection_id=collection,
                profile_revision=int(body.get('profile_revision') or 1),
                allowed_proxies=selection,
                diagnostic=kind == 'diagnostic',
                credentials=(exportsvc.CREDENTIALS_REFERENCE if wants_secrets
                             else exportsvc.CREDENTIALS_REDACT),
                secret_grant=exportsvc.SecretGrant(
                    allowed=wants_secrets, issued_by=call.principal.key_id
                    if call.principal is not None else None) if wants_secrets else None,
                active_profile_path=None if kind == 'selection' else workbench.data / 'last-profile.txt')
            written = list(report.get('files') or ())
            if client_target:
                wanted = EXPORT_FORMAT_FILES.get(client_target)
                if wanted is None or wanted not in written:
                    raise apiv1.ApiError(
                        'E_VALIDATION_FIELD', status=400,
                        details={'format': client_target, 'file': wanted, 'files': written},
                        action=tr('выберите формат из написанных в артефакте',
                                   'choose a format that the artifact carries'))
            answer = {key: report[key] for key in ('kind', 'generation', 'state', 'stop_reason',
                                                   'state_detail', 'exported', 'valid_until',
                                                   'expires_at', 'max_age_seconds', 'complete',
                                                   'files', 'directory', 'collection_id',
                                                   'profile', 'profile_revision', 'compat')
                      if key in report}
            answer['format'] = client_target or 'txt'
            answer['file'] = EXPORT_FORMAT_FILES.get(client_target or 'txt')
            answer['artifact_id'] = self._artifact_id_of(report)
            answer['job_id'] = self._record_job(workbench, f'export:{kind}', collection,
                                                int(report.get('exported') or 0))
            return answer
        return self._with_workbench(action)

    def _canonical_selection(self, workbench, values):
        """Endpoint ids or canonical addresses as canonical addresses.

        Object-level scope is checked by the route guard before this runs, so a
        caller cannot name an endpoint outside its collections and get it
        exported under someone else's scope.
        """
        conn = workbench.conn
        resolved = []
        for value in values:
            row = conn.execute('SELECT canonical FROM endpoints WHERE id=? OR canonical=?',
                               (value, value)).fetchone()
            if row is not None:
                resolved.append(str(row[0]))
        if not resolved:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'endpoint_ids': values[:20]},
                                 action=tr('укажите существующие адреса', 'name existing endpoints'))
        return resolved

    def _artifact_id_of(self, report):
        """The ``export_artifact`` row the export just recorded, if it is there."""
        conn = self.connection()
        try:
            row = conn.execute('SELECT id FROM export_artifact WHERE generation=? ORDER BY published_at DESC '
                               'LIMIT 1', (report.get('generation'),)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        return str(row[0]) if row is not None else None

    def _artifact(self, artifact_id):
        conn = self.connection()
        try:
            row = conn.execute('SELECT * FROM export_artifact WHERE id=?',
                               (artifact_id,)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            if conn is not None:
                conn.close()
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': artifact_id})
        item = dict(row)
        try:
            item['manifest_json'] = json.loads(item.get('manifest_json') or '{}')
        except (TypeError, ValueError):
            item['manifest_json'] = {}
        return item

    # -- collections --------------------------------------------------------

    def _op_collections_list(self, call):
        conn = self.connection()
        try:
            rows = [dict(row) for row in _schema_rows(conn, 'collections')]
        finally:
            _close(conn)
        items = self._guard_objects(rows, call, 'id', 'collections')
        return {'items': items, 'stream_id': 'collections', 'next_seq': None}

    def _op_collections_get(self, call):
        wanted = call.params.get('id')
        conn = self.connection()
        try:
            rows = [dict(row) for row in _schema_rows(conn, 'collections')]
        finally:
            _close(conn)
        for row in rows:
            if row.get('id') == wanted:
                return self._guard_objects([row], call, 'id', 'collections')[0]
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})

    def _op_collections_create(self, call):
        from . import db as schema
        body = call.body or {}
        _refuse_unsupported_allow_private(body)
        name = str(body.get('name') or '').strip()
        if not name:
            raise apiv1.field_error('name', tr('имя коллекции обязательно',
                                                'a collection needs a name'))
        conn = self.writable_connection()
        try:
            identifier = schema.create_collection(
                conn, name, kind=collection_kind(body.get('kind')))
            conn.commit()
        except schema.DbError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc), details={'name': name}) from None
        finally:
            _close(conn)
        return {'id': identifier, 'name': name, 'kind': collection_kind(body.get('kind')),
                'created_at': time.time()}

    @staticmethod
    def _collection_row(conn, identifier):
        """One collection with its revision, or 404; an old file reads as revision 1."""
        row = conn.execute('SELECT * FROM collections WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': identifier})
        found = dict(row)
        found['revision'] = int(found.get('revision') or 1)
        found['archived'] = found.get('archived_at') is not None
        return found

    @staticmethod
    def _check_collection_revision(call, current):
        """``If-Match`` (or ``revision``) must name the revision that is stored now."""
        expected = call.expected_revision
        if expected is not None and int(expected) != current['revision']:
            raise apiv1.ApiError(
                'E_CONFLICT_REVISION', status=409,
                details={'expected': int(expected), 'stored': current['revision']},
                action=tr('перечитайте коллекцию и повторите с её ревизией',
                          'read the collection again and retry with its revision'))

    def _op_collections_update(self, call):
        """Rename, archive or restore a collection under its revision.

        The revision is ``collections.revision`` (migration 20); every change
        moves it by one.  A request that changes nothing leaves it alone.
        """
        from . import db as schema
        identifier = call.params.get('id')
        body = call.body or {}
        _refuse_unsupported_allow_private(body)
        conn = self.writable_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            current = self._collection_row(conn, identifier)
            self._check_collection_revision(call, current)
            if body.get('name') is not None:
                name = str(body['name']).strip()
                if not name:
                    raise apiv1.field_error('name', tr('имя не может быть пустым',
                                                        'the name must not be blank'))
                if name != current['name']:
                    schema.rename_collection(conn, identifier, name)
            archived = body.get('archived')
            if archived is True and not current['archived']:
                schema.archive_collection(conn, identifier)
            elif archived is False and current['archived']:
                schema.unarchive_collection(conn, identifier)
            conn.execute('COMMIT')
            return self._collection_row(conn, identifier)
        except schema.DbError as exc:
            raise apiv1.ApiError('E_VALIDATION_FIELD', action=str(exc)) from None
        finally:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            _close(conn)

    def _op_collections_archive(self, call):
        from . import db as schema
        identifier = call.params.get('id')
        conn = self.writable_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            current = self._collection_row(conn, identifier)
            self._check_collection_revision(call, current)
            if not current['archived']:
                schema.archive_collection(conn, identifier)
            conn.execute('COMMIT')
            fresh = self._collection_row(conn, identifier)
        except schema.DbError as exc:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                 details={'id': identifier}, action=str(exc)) from None
        finally:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            _close(conn)
        return {'id': identifier, 'archived': True, 'revision': fresh['revision']}

    def _op_collections_matches(self, call):
        from . import private_find_api
        return private_find_api.cached(self, call)

    def _op_collections_members(self, call):
        wanted = call.params.get('id')
        conn = self.connection()
        try:
            rows = conn.execute(
                'SELECT e.id AS endpoint_id, e.canonical AS canonical, m.origin AS origin, '
                'm.added_at AS added_at FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
                'WHERE m.collection_id = ? ORDER BY e.canonical', (wanted,)).fetchall()
            items = [dict(row) for row in rows]
        except sqlite3.Error:
            items = []
        finally:
            _close(conn)
        # The route already refused a collection outside the key's scope.  The
        # rows used to be filtered once more by comparing each *endpoint id*
        # with the allowed *collection ids*, so a scoped key always saw an
        # empty member list of its own collection.
        return self._paged(call, items, f'collection:{wanted}')

    def _guard_objects(self, items, call, field, kind, collection_field='collection_id'):
        """Never reveal an object the caller's resource scope does not name.

        A key's scope names collections and pools.  An object of
        any other kind -- a job, a schedule -- is visible when the collection it
        belongs to is in the scope.  Before this rule the filter asked
        :func:`_scope_values` for a kind the principal does not carry, was told
        ``None`` and read it as "unrestricted", so a key scoped to one collection
        received every other collection's job list (F29, acceptance 5).
        """
        allowed = _scope_values(call.principal, kind)
        if allowed is None:
            return items
        if kind not in SCOPE_KINDS:
            allowed = _scope_values(call.principal, 'collections') or frozenset()
            return [item for item in items if _collection_of(item, collection_field) in allowed]
        return [item for item in items if item.get(field) in allowed]

    # -- profiles -----------------------------------------------------------

    def _op_profiles_list(self, call):
        conn = self.connection()
        try:
            rows = [dict(row) for row in conn.execute(
                'SELECT id, name, revision, parent_id, digest, created_at, archived_at, is_default '
                'FROM profiles WHERE name IS NOT NULL ORDER BY created_at, id')] if conn is not None else []
        except sqlite3.Error:
            rows = []
        finally:
            _close(conn)
        return {'items': self._guard_objects(rows, call, 'id', 'profiles'),
                'stream_id': 'profiles', 'next_seq': None}

    def _op_profiles_get(self, call):
        """One profile version, or its head when the caller does not name one.

        Rows are stored as ``<profile_id>@<revision>``, so a bare id addresses
        the head: the newest version, which is the one a reader means.
        """
        from . import profiles as profiles_module
        wanted = str(call.params.get('id') or '')
        profile_id, _, revision = wanted.partition('@')
        store, conn = self._profile_store()
        try:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
            record = store.get(profile_id, int(revision)) if revision else store.head(profile_id)
        except profiles_module.ProfileError as exc:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted},
                                 action=str(exc)) from None
        finally:
            _close(conn)
        item = dict(id=record.ref.profile_id, profile_id=record.ref.profile_id,
                    revision=record.ref.revision, name=record.name, digest=record.digest,
                    created_at=record.created_at, archived_at=record.archived_at,
                    is_default=record.is_default)
        guarded = self._guard_objects([item], call, 'id', 'profiles')
        if not guarded:
            # A forbidden object and a missing one answer alike.
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return guarded[0]

    def _op_profiles_presets(self, call):
        from . import servicecatalog
        items = [dict(item) for item in servicecatalog.list_sets()] \
            if hasattr(servicecatalog, 'list_sets') else []
        return {'items': items, 'stream_id': 'presets', 'next_seq': None}

    # -- jobs ---------------------------------------------------------------

    def _job_store(self):
        """A job store on a writable connection: a job is a durable record.

        Reading the published snapshot stays on the read-only path; recording
        work never does, otherwise "the API never writes" would be true and the
        job would vanish with the process.
        """
        from . import jobs as jobs_module
        try:
            conn = self.writable_connection()
        except apiv1.ApiError:
            return None, None
        try:
            jobs_module.install_schema(conn)
            return jobs_module.JobStore(conn), conn
        except (sqlite3.Error, jobs_module.JobError):
            _close(conn)
            return None, None

    def _take_stream_reader(self):
        # Only the HTTP server owns an idle reader. Each request thread
        # borrows it exclusively, with no lock held during SQLite work.
        with self._lock:
            idle, self._idle_stream_reader = self._idle_stream_reader, None
        try:
            info = self.db_path.stat()
        except OSError:
            info = None
        if idle is not None:
            previous, conn = idle
            if info is not None and os.path.samestat(previous, info):
                return info, conn
            _close(conn)
        return info, self.connection(check_same_thread=False)

    def _close_stream_reader(self):
        with self._lock:
            self._reuse_stream_reader = False
            idle, self._idle_stream_reader = self._idle_stream_reader, None
        if idle is not None:
            _close(idle[1])

    @contextmanager
    def _job_reader(self, *, stream=False):
        """One committed snapshot per poll, without a write lock or migration."""
        from . import jobs as jobs_module
        if stream and self._reuse_stream_reader:
            info, conn = self._take_stream_reader()
        else:
            info, conn = None, self.connection()
        try:
            if conn is None:
                if self.db_path.is_file():
                    raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
                yield None
                return
            conn.execute('BEGIN')
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job'").fetchone()
            if info is not None:
                # The path could have been replaced between checkout and
                # SQLite pinning the snapshot, including on the first open.
                try:
                    current = os.path.samestat(info, self.db_path.stat())
                except OSError:
                    current = False
                if not current:
                    raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
            yield jobs_module.JobStore(conn) if exists else None
            if info is not None:
                # End the snapshot before handing the connection to another
                # stream or yielding frames. Never retain a JobStore or rows.
                conn.rollback()
                with self._lock:
                    if self._reuse_stream_reader and self._idle_stream_reader is None:
                        self._idle_stream_reader = info, conn
                        conn = None
        except sqlite3.Error as exc:
            raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503, message=type(exc).__name__) from None
        finally:
            _close(conn)

    def _read_job(self, store, call, job_id):
        from . import jobs as jobs_module
        try:
            job = store.job(job_id) if store is not None else None
        except (jobs_module.JobNotFound, jobs_module.Validation):
            job = None
        allowed = _scope_values(call.principal, 'collections')
        if job is None or (allowed is not None and job.collection_id not in allowed):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': job_id})
        return job

    def progress_stamp(self):
        """Cheap wake hint only. No transaction stays open between polls."""
        stamps = []
        for suffix in ('', '-wal', '-journal'):
            try:
                info = Path(str(self.db_path) + suffix).stat()
            except FileNotFoundError:
                stamps.append(None)
            except OSError:
                return None
            else:
                stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        return tuple(stamps)

    def _progress_read(self, call, read):
        if type(call) is apiv1._ProgressCall:
            # Always sample *before* opening the read snapshot. If another
            # commit races the read, its next poll will have a new version.
            version = self._progress_version.sample(self.db_path)
            if version is not None:
                return apiv1.ProgressRead(version, lambda: read(version))
        return read(None)

    def _op_jobs_progress(self, call):
        """A single read transaction for a dashboard's explicit job selection."""
        apiv1.require_permission(call.principal, 'jobs.read', self.clock())
        ids = apiv1.progress_ids(call.query.get('ids'))
        return self._progress_read(call, lambda version: self._progress_snapshot(call, ids, version))

    def _progress_snapshot(self, call, ids, version):
        collections = _scope_values(call.principal, 'collections')
        pools = _scope_values(call.principal, 'pools')

        def read():
            with self._job_reader() as store:
                return {} if store is None else store.progress_many(
                    ids, collection_ids=collections, pool_ids=pools)

        visible = self._progress_version.queues(version, ids, collections, pools, read)
        totals = dict(total=0, finished=0, unfinished=0)
        items = []
        for job_id in ids:
            row = visible.get(job_id)
            if row is None:
                items.append(dict(id=job_id, status=404, code='E_STATE_NOT_FOUND'))
                continue
            for name in totals:
                totals[name] += row['progress'][name]
            items.append(dict(row, status=200))
        return dict(requested=len(ids), visible=len(visible), totals=totals, items=items)

    def _op_jobs_list(self, call):
        limit = min(int(call.query.get('limit') or 50), 500)
        offset = self._offset(call)
        with self._job_reader() as store:
            allowed = _scope_values(call.principal, 'collections')
            scoped = sorted(allowed) if allowed is not None else None
            if store is None:
                items, total = [], 0
            elif call.query.get('compact') is True:
                # Status dashboards can skip the original, potentially large
                # filter document. Keep counts and rows on the same snapshot.
                items = store.job_summaries(collection_ids=scoped, limit=limit, offset=offset)
                total = store.count_jobs(collection_ids=scoped)
            else:
                jobs = store.jobs(collection_ids=scoped, limit=limit, offset=offset)
                items = [_job_dict(job) for job in jobs]
                total = store.count_jobs(collection_ids=scoped)
        items = self._guard_objects(items, call, 'id', 'jobs')
        return {'items': items, 'stream_id': 'jobs', 'total': total,
                'cursor_seq': offset + len(items) if items else None,
                'next_seq': offset + len(items) + 1 if offset + len(items) < total else None}

    _reused_sources = staticmethod(api_job_reads._reused_sources)

    def _op_jobs_get(self, call):
        return self._progress_read(call, lambda version: api_job_reads.detail(self, call, version))

    def _op_jobs_results(self, call):
        return api_job_reads.results(self, call)

    def _op_jobs_events(self, call):
        return api_job_reads.events(self, call)

    # -- pools --------------------------------------------------------------

    def _pool_store(self):
        from . import pools as pools_module
        conn = self.connection()
        if conn is None:
            return None, None
        try:
            return pools_module.PoolStore(conn), conn
        except (sqlite3.Error, pools_module.PoolError):
            _close(conn)
            return None, None

    def _pools_summary(self):
        store, conn = self._pool_store()
        try:
            return [store.get(spec['id']).__dict__ if hasattr(store.get(spec['id']), '__dict__') else spec
                    for spec in store.list()] if store is not None else []
        except Exception:
            return []
        finally:
            _close(conn)

    def _op_pools_list(self, call):
        store, conn = self._pool_store()
        try:
            items = [_pool_dict(spec) for spec in store.list()] if store is not None else []
        except (sqlite3.Error, Exception):
            items = []
        finally:
            _close(conn)
        return {'items': self._guard_objects(items, call, 'id', 'pools'),
                'stream_id': 'pools', 'next_seq': None}

    def _op_pools_get(self, call):
        store, conn = self._pool_store()
        try:
            spec = store.get(call.params.get('id')) if store is not None else None
        finally:
            _close(conn)
        if spec is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': call.params.get('id')})
        return self._guard_objects([_pool_dict(spec)], call, 'id', 'pools')[0]

    def _op_pools_status(self, call):
        store, conn = self._pool_store()
        try:
            status = store.status(call.params.get('id')) if store is not None else None
        except Exception:
            status = None
        finally:
            _close(conn)
        if status is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': call.params.get('id')})
        return _status_dict(status)

    def _op_pools_members(self, call):
        pool_id = call.params.get('id')
        store, conn = self._pool_store()
        try:
            spec = store.get(pool_id) if store is not None else None
            # A pool that does not exist, or whose collection the key cannot
            # see, is not found -- it used to answer 200 with an empty list.
            if spec is None or not self._guard_objects([_pool_dict(spec)], call, 'id', 'pools'):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': pool_id})
            if _scope_values(call.principal, 'pools') is None and \
                    not self._guard_objects([_pool_dict(spec)], call, 'id', 'jobs'):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': pool_id})
            # `pools.Member` is a dataclass, not a mapping: `dict(member)` raised
            # `TypeError` and the route answered 500 for every pool, so the
            # membership a refill had just written was never visible over /v1.
            items = [_member_dict(member) for member in store.members(pool_id)]
        finally:
            _close(conn)
        # Members are filtered by the pool, which was checked above; comparing
        # member endpoint ids with allowed pool ids emptied every scoped list.
        return self._paged(call, items, f'pool:{pool_id}')


    # -- the service layer the modules are reached through ------------------
    #
    # Everything below goes through :class:`proxy_workbench.Workbench`, the one
    # object the CLI and the GUI also use.  An operation that is not wired
    # raises ``NotImplementedError`` and ``apiv1`` turns it into an honest
    # ``E_SERVICE_UNAVAILABLE`` -- never a fabricated empty answer.

    def workbench(self):
        """The engine's own service object, opened on the API's database."""
        from . import proxytool as engine
        return engine.Workbench(self.data, db_path=self.db_path, clock=self.clock)

    def _with_workbench(self, action):
        """Run one action against the engine and translate its refusals.

        A module exception never reaches the client: it becomes the stable
        ``E_*`` code the CLI prints, so one refusal reads the same in a terminal
        and in a JSON body.
        """
        from . import proxytool as engine
        workbench = self.workbench()
        try:
            return action(workbench)
        except engine.WorkbenchError as exc:
            raise apiv1.ApiError(_api_code(exc.code), status=_error_status(exc.code),
                                 message=str(exc)) from None
        except _MODULE_ERRORS as exc:
            code = getattr(exc, 'code', None) or 'E_VALIDATION_FIELD'
            raise apiv1.ApiError(_api_code(code) if isinstance(code, str) and code.startswith('E_')
                                 else 'E_VALIDATION_FIELD',
                                 status=_error_status(code), message=str(exc)) from None
        except (sqlite3.Error, OSError) as exc:
            raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503,
                                 message=f'{type(exc).__name__}') from None
        except ValueError as exc:
            # The engine refuses a bad value with ``ValueError`` (an export
            # selection it cannot normalize, a profile it does not know).  That
            # is the caller's input, not an outage: it used to surface as
            # ``500 E_SERVICE_UNAVAILABLE``.
            raise apiv1.ApiError('E_VALIDATION_FIELD', status=400,
                                 message=str(exc) or 'invalid value',
                                 details={'reason': str(exc)[:300]}) from None
        finally:
            workbench.close()

    # -- imports ------------------------------------------------------------

    def _import_source(self, call, workbench):
        """The import source out of a request body, in the route's own shape.

        ``content`` is the field the route documents; a document format the
        importer does not own (a Clash or sing-box config) is the CLI's
        ``import --import-format``, so the two are not two normalizers.
        """
        from . import importer
        body = call.body or {}
        content = body.get('content')
        if not isinstance(content, str) or not content:
            raise apiv1.field_error('content', tr('нужен текст списка', 'the list content is required'))
        return importer.ImportSource.from_text(content, name=str(body.get('name') or 'api-import'),
                                               channel='clipboard')

    def _import_collection(self, call):
        """The collection the route addresses; the body never overrides the path."""
        return str(call.params.get('id') or (call.body or {}).get('collection_id')
                   or schema_public_collection())

    def _import_format(self, call):
        from . import importer
        wanted = str((call.body or {}).get('format') or 'txt')
        return wanted if wanted in importer.FORMATS else None

    def _import_policy(self, call):
        """The endpoint policy of an import, from the request body.

        ``importer.DEFAULT_POLICY`` refuses hostnames, private addresses and the
        RFC 5737 documentation ranges.  The CLI has ``--allow-private-endpoints``
        and the GUI has had a checkbox since the defect was found -- but no call
        from this file ever passed a policy, so a user's own gateway list
        imported through the API was accepted by the form and dropped by the
        importer, with no way to say otherwise.  The choice is now an explicit
        request field, and it is written to the audit log, because "this
        collection is deliberately local" is a statement about trust.
        """
        from . import importer
        body = call.body or {}
        wanted = body.get('allow_private_endpoints')
        if wanted is None:
            return importer.DEFAULT_POLICY
        if not isinstance(wanted, bool):
            raise apiv1.field_error('allow_private_endpoints',
                                    tr('ожидается true или false', 'expected true or false'))
        return importer.EndpointPolicy(public_only=not wanted)

    def _audit_import_policy(self, workbench, call, collection_id, policy):
        """Record the endpoint policy an import ran under."""
        try:
            workbench.keys()._audit(
                getattr(getattr(call, 'principal', None), 'key_id', None),
                'import.policy',
                object_kind='collection', object_id=collection_id,
                scope={'allow_private_endpoints': not policy.public_only,
                       'credentials': policy.credentials})
        except Exception:  # noqa: BLE001 - an audit that cannot be written is not an import failure
            pass

    def _op_imports_preview(self, call):
        def action(workbench):
            collection = self._import_collection(call)
            policy = self._import_policy(call)
            self._audit_import_policy(workbench, call, collection, policy)
            plan = workbench.import_preview(self._import_source(call, workbench), collection,
                                            mode=str((call.body or {}).get('mode') or 'merge'),
                                            fmt=self._import_format(call), policy=policy)
            body = plan.to_dict()
            body['allow_private_endpoints'] = not policy.public_only
            return body
        return self._with_workbench(action)

    def _op_imports_commit(self, call):
        def action(workbench):
            collection = self._import_collection(call)
            policy = self._import_policy(call)
            self._audit_import_policy(workbench, call, collection, policy)
            plan = workbench.import_preview(self._import_source(call, workbench), collection,
                                            mode=str((call.body or {}).get('mode') or 'merge'),
                                            fmt=self._import_format(call),
                                            idempotency_key=call.idempotency_key,
                                            policy=policy)
            if plan.needs_mapping:
                raise apiv1.ApiError('E_VALIDATION_SCHEMA', status=422,
                                     details={'needs_mapping': True})
            report = workbench.import_commit(plan, allow_partial=bool((call.body or {}).get('allow_partial')))
            # The route is an async job: a long operation answers with a job id
            # and never holds the request open.
            body = report.to_dict()
            body['allow_private_endpoints'] = not policy.public_only
            body['job_id'] = self._record_job(workbench, 'import', collection, len(report.added or ()))
            return body
        return self._with_workbench(action)

    def _record_job(self, workbench, kind, collection_id, items):
        """The job an asynchronous operation reports under.

        The work itself already happened; the job exists so the caller can ask
        after it with the same cursor schema as every other stream, and so a
        repeated idempotency key returns the same id.
        """
        from . import jobs as jobs_module
        scope = jobs_module.Scope(collection_id=collection_id,
                                 profile_id=self.published_profile_id(),
                                 profile_revision=1,
                                 profile_digest=self.published_profile_id())
        store = workbench.jobs()
        job = store.submit(kind, scope, (), idempotency_key=workbench.clock_ns())
        store.start(job.id)
        store.finish(job.id, state='succeeded', reason_code=jobs_module.CODE_OK)
        return job.id

    # -- collections: membership -------------------------------------------

    def _op_collections_member_add(self, call):
        return self._with_workbench(lambda workbench: self._membership(call, workbench, add=True))

    def _op_collections_member_remove(self, call):
        return self._with_workbench(lambda workbench: self._membership(call, workbench, add=False))

    def _membership(self, call, workbench, *, add):
        from . import db as schema
        collection = str(call.params.get('id') or schema_public_collection())
        body = call.body or {}
        # The add route names one endpoint, the remove route names it in the
        # path; both end up in the same one-call change list.
        values = _endpoint_values(body)
        if body.get('endpoint'):
            values.append(str(body['endpoint']))
        if call.params.get('endpoint_id'):
            values.append(str(call.params['endpoint_id']))
        values = list(dict.fromkeys(values))
        if not values:
            raise apiv1.field_error('endpoint', tr('нужен адрес', 'an address is required'))
        from . import proxytool as engine
        conn = workbench.conn
        if conn.execute('SELECT 1 FROM collections WHERE id=?', (collection,)).fetchone() is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': collection})
        changed = []
        if add:
            # The one normalizer decides what an address is; a value it cannot
            # read ("not an endpoint") used to be stored verbatim as a member.
            # Credentials are refused structurally by it.  Every value is
            # checked before the first one is written.
            values = [engine.normalize_custom(value) or value for value in values]
            bad = [value for value in values if engine.normalize_custom(value) != value]
            if bad:
                raise apiv1.ApiError(
                    'E_VALIDATION_FIELD', status=400,
                    details={'field': 'endpoint', 'reason': 'not a proxy address',
                             'value': str(bad[0])[:128]},
                    action=tr('укажите scheme://host:port', 'send scheme://host:port'))
        for value in values:
            if add:
                canonical = value
                endpoint = schema.upsert_endpoint(conn, canonical)
                schema.add_member(conn, collection, endpoint,
                                  origin=str(body.get('origin') or 'manual'), now=workbench.clock())
                changed.append(canonical)
                continue
            # The path names an endpoint *id*; hashing it again as if it were
            # an address never matched a row.  An address is still accepted
            # and resolved through the normalizer.
            endpoint = value
            if conn.execute('SELECT 1 FROM endpoints WHERE id=?', (endpoint,)).fetchone() is None:
                canonical = engine.normalize_custom(value)
                endpoint = schema.endpoint_id(canonical) if canonical else None
            if endpoint is None or not schema.remove_member(conn, collection, endpoint):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'endpoint_id': value, 'collection_id': collection})
            changed.append(endpoint)
        conn.commit()
        return {'collection_id': collection, 'changed': changed, 'added': bool(add)}

    def _op_collections_merge(self, call):
        """Copy the members of ``from_collection_id`` into this collection.

        The route declares ``from_collection_id`` and no content; the handler
        used to run an import and demand ``content``, so the documented body
        was always refused.  Nothing is removed from either collection.
        """
        def action(workbench):
            conn = workbench.conn
            target = str(call.params.get('id') or '')
            source = str((call.body or {}).get('from_collection_id') or '').strip()
            if not source:
                raise apiv1.field_error('from_collection_id', tr('укажите исходную коллекцию',
                                                                  'name the source collection'))
            if source == target:
                raise apiv1.field_error('from_collection_id',
                                        tr('коллекция не сливается сама с собой',
                                           'a collection cannot be merged into itself'))
            self._check_collection_revision(call, self._collection_row(conn, target))
            self._collection_row(conn, source)

            def count():
                return conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                    (target,)).fetchone()[0]
            before = count()
            conn.execute('INSERT OR IGNORE INTO membership(collection_id, endpoint_id, added_at, origin) '
                         "SELECT ?, endpoint_id, ?, 'import' FROM membership WHERE collection_id=?",
                         (target, workbench.clock(), source))
            conn.commit()
            after = count()
            return {'collection_id': target, 'from_collection_id': source,
                    'added': after - before, 'members': after,
                    'job_id': self._record_job(workbench, 'merge', target, after - before)}
        return self._with_workbench(action)

    def _op_collections_replace(self, call):
        """Replace the members of one collection with a list, as a job.

        The route is ``async_job``; the report carried no ``job_id``, so a
        successful replace was answered with 503.
        """
        def action(workbench):
            collection = str(call.params.get('id') or schema_public_collection())
            self._check_collection_revision(call, self._collection_row(workbench.conn, collection))
            source = self._import_source(call, workbench)
            policy = self._import_policy(call)
            self._audit_import_policy(workbench, call, collection, policy)
            plan = workbench.import_preview(source, collection, mode='replace',
                                            fmt=self._import_format(call), policy=policy,
                                            idempotency_key=call.idempotency_key)
            if plan.needs_mapping:
                raise apiv1.ApiError('E_VALIDATION_SCHEMA', status=400,
                                     details={'needs_mapping': True})
            report = workbench.import_commit(plan)
            body = report.to_dict()
            body['job_id'] = self._record_job(workbench, 'replace', collection,
                                              len(report.added or ()))
            return body
        return self._with_workbench(action)

    # -- jobs ---------------------------------------------------------------

    def _job_store_of(self, workbench, call, *, background=False):
        """Apply the same collection boundary to job control as to job reads."""
        from . import jobs as jobs_module
        store = jobs_module.JobStore(workbench.conn, clock=self.clock)
        allowed = _scope_values(call.principal, 'collections')
        if allowed is not None:
            try:
                job = store.job(call.params.get('id'))
            except jobs_module.JobNotFound:
                job = None
            if job is None or job.collection_id not in allowed:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        if background and store.job(call.params.get('id')).cli_owned:
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                 action=tr('Для продолжения повторите исходную команду run в терминале.',
                                           'To resume, repeat the original run command in the terminal.'))
        return store

    def _op_jobs_batch(self, call):
        """One explicit action. Never include a related job or retry a refusal."""
        from . import jobrunner, jobs

        apiv1.require_permission(call.principal, 'jobs.control', self.clock())
        key = call.idempotency_key
        if not isinstance(key, str) or not key.strip() or len(key) > 128:
            raise apiv1.field_error('Idempotency-Key', 'expected a nonempty key of at most 128 characters')
        body = apiv1.validate_job_batch(call.body)
        action, ids = body['action'], body['job_ids']
        desktop = isinstance(call, apiv1.DesktopBatchCall)
        namespace = 'desktop.jobs.batch' if desktop else 'jobs.batch'
        identity = apiv1.digest_of((namespace, call.principal.key_id, key))
        digest = apiv1.digest_of((action, ids, call.snapshots) if desktop else (action, ids))
        collections = _scope_values(call.principal, 'collections')
        pools = _scope_values(call.principal, 'pools')

        def visible(store, job_id):
            try:
                job = store.job(job_id)
            except jobs.JobNotFound:
                return None
            if collections is not None and job.collection_id not in collections:
                return None
            pool = job.scope.filters.get('pool_id')
            if pools is not None and (pool is not None or job.kind.startswith('pool_')) and pool not in pools:
                return None
            return job

        def apply(store, job):
            if job.cli_owned or job.scope.filters.get('interactive_recheck'):
                return 'owner'
            if job.state == 'running':
                beat = store.checkpoint(job.id, 'heartbeat') or {}
                if beat.get('state', {}).get('runner') != 'durable':
                    return 'owner'
            # Compare inside the same write transaction as the transition.
            # A replay above this layer must instead recover its first receipt.
            if desktop and not call.current(store, job):
                return 'stale'
            try:
                if action == 'pause':
                    updated = store.pause(job.id, reason_code='paused_by_user')
                elif action == 'resume':
                    updated = store.resume(job.id)
                else:
                    updated = store.cancel(job.id, reason_code='cancelled_by_user')
            except jobs.StateConflict:
                return 'conflict'
            if updated.state == job.state:
                return 'unchanged'
            if action == 'resume':
                wake.append(updated)
            return 'changed'

        wake = []

        def execute(workbench):
            store = jobs.JobStore(workbench.conn, clock=self.clock)
            # A job can already be in the requested state. Its own journal
            # then has no transition to replay. Record even those no-ops,
            # and the refusals, in the same transaction as the transitions.
            with store._write() as conn:
                conn.execute('CREATE TABLE IF NOT EXISTS api_job_batch_receipt('
                             'identity TEXT PRIMARY KEY, digest TEXT NOT NULL, outcomes TEXT NOT NULL) WITHOUT ROWID')
                receipt = conn.execute('SELECT digest, outcomes FROM api_job_batch_receipt WHERE identity=?',
                                       (identity,)).fetchone()
                if receipt is not None and receipt[0] != digest:
                    raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409)
                saved = json.loads(receipt[1]) if receipt is not None else None
                outcomes = []
                for index, job_id in enumerate(ids):
                    job = visible(store, job_id)
                    if job is None:
                        outcomes.append('missing')
                    elif receipt is not None:
                        outcomes.append(saved[index])
                    else:
                        outcomes.append(apply(store, job))
                if receipt is None:
                    conn.execute('INSERT INTO api_job_batch_receipt(identity,digest,outcomes) VALUES (?,?,?)',
                                 (identity, digest, json.dumps(outcomes)))
            if wake:
                jobrunner.notify_queued(self.db_path, wake[0])
            target = {'pause': 'paused', 'resume': 'queued', 'cancel': 'cancelled'}[action]
            failures = {'missing': (404, 'E_STATE_NOT_FOUND'), 'owner': (409, 'E_CONFLICT_REVISION'),
                        'stale': (409, 'E_STALE_SELECTION'),
                        'conflict': (409, 'E_STATE_JOB_TRANSITION')}
            items = []
            for job_id, outcome in zip(ids, outcomes):
                if outcome in ('changed', 'unchanged'):
                    items.append(dict(job_id=job_id, status=200, state=target, changed=outcome == 'changed'))
                else:
                    status, code = failures[outcome]
                    items.append(dict(job_id=job_id, status=status, code=code))
            return dict(action=action, items=items)

        return self._with_workbench(execute)

    def _op_jobs_pause(self, call):
        return self._with_workbench(lambda workbench: _job_dict(
            self._job_store_of(workbench, call).pause(call.params.get('id'), reason_code='paused_by_user',
                                                       idempotency_key=call.idempotency_key)))

    def _op_jobs_resume(self, call):
        return self._with_workbench(lambda workbench: self._queued_job_dict(
            self._job_store_of(workbench, call, background=True).resume(
                call.params.get('id'), idempotency_key=call.idempotency_key)))

    def _queued_job_dict(self, job):
        from . import jobrunner
        jobrunner.notify_queued(self.db_path, job)
        return _job_dict(job)

    def _op_jobs_cancel(self, call):
        """Cancel is idempotent and never erases what was already measured."""
        return self._with_workbench(lambda workbench: _job_dict(
            self._job_store_of(workbench, call).cancel(call.params.get('id'), reason_code='cancelled_by_user',
                                              idempotency_key=call.idempotency_key)))

    def _op_jobs_retry(self, call):
        """Create a new queue from the original job's remaining eligible items."""
        def action(workbench):
            store = self._job_store_of(workbench, call, background=True)
            job_id = str(call.params.get('id'))
            from .jobs import RetryDeferred
            try:
                retried, excluded = store.retry_in_collection(job_id, idempotency_key=call.idempotency_key)
            except RetryDeferred as exc:
                details = {'next_attempt_at': exc.next_attempt_at}
                if exc.target_status is not None:
                    details['target_status'] = exc.target_status
                raise apiv1.ApiError(
                    'E_CONFLICT_REVISION', status=409, retry_after=exc.retry_after, details=details,
                    message=tr('Срок ожидания ответа сервиса ещё не истёк.',
                               'The service retry window has not opened yet.'),
                    action=tr('Повторите запрос после указанного срока.',
                              'Retry after the indicated delay.')) from None
            if retried is None:
                raise apiv1.ApiError(
                    'E_CONFLICT_REVISION', status=409,
                    details={'job_id': job_id, 'blocked': excluded, 'blocked_only': True},
                    action=tr('Все оставшиеся адреса заблокированы или удалены из коллекции. '
                              'Проверьте состав коллекции перед новой проверкой.',
                              'All remaining items are blocked or no longer in the collection. '
                              'Review the collection before starting a new check.'))
            answer = self._queued_job_dict(retried)
            answer['job_id'] = answer['id']
            if excluded:
                answer['excluded_blocked'] = excluded
            return answer
        return self._with_workbench(action)

    def _op_events_system(self, call):
        """The system stream, read the same way as a job stream."""
        """Every job's events in one stream, numbered by the order they were written.

        The old handler read ``int(cursor)`` of an opaque base64 cursor (a 500
        on every resume) and merged per-job ``seq`` values, which repeat from
        one job to the next, so the stream broke on the second job.  The system
        stream's ``seq`` is now the row order of ``job_event``, which is global
        and increasing, and an event of a collection the key cannot see is not
        in it.
        """
        stream = str(call.query.get('stream') or 'system')
        if stream.startswith('job:'):
            return self._op_jobs_events(dataclasses.replace(
                call, params={**dict(call.params or {}), 'id': stream[4:]}))
        if stream != 'system':
            raise apiv1.field_error('stream', tr('system или job:<id>', 'system or job:<id>'))
        after = int(call.query.get('cursor_seq') or 0)
        limit = min(int(call.query.get('limit') or 200), 1000)
        allowed = _scope_values(call.principal, 'collections')
        conn = self.connection()
        items = []
        try:
            sql = ('SELECT e.rowid AS rid, e.job_id, e.seq, e.at, e.type, e.code, '
                   'e.data_json, j.collection_id FROM job_event e '
                   'LEFT JOIN job j ON j.id = e.job_id WHERE e.rowid > ?')
            params = [after]
            if allowed is not None:
                sql += f' AND j.collection_id IN ({",".join("?" * len(allowed))})'
                params.extend(sorted(allowed))
            sql += ' ORDER BY e.rowid LIMIT ?'
            params.append(limit)
            rows = conn.execute(sql, params).fetchall() if conn is not None else []
        except sqlite3.Error:
            rows = []
        finally:
            _close(conn)
        for row in rows:
            try:
                data = json.loads(row['data_json'] or '{}')
            except (TypeError, ValueError):
                data = {}
            # The system stream reads the event table directly, without
            # passing through JobEvent.to_json().
            if not isinstance(data, dict):
                data = {}
            data.pop('idempotency_key', None)
            items.append({'seq': int(row['rid']), 'at': row['at'], 'type': row['type'],
                          'job_id': row['job_id'], 'item_id': data.get('item_id'),
                          'code': row['code'], 'data': dict(data, job_seq=row['seq'])})
            if len(items) >= limit:
                break
        return {'items': items, 'stream_id': 'system', 'next_seq': None,
                'last_seq': items[-1]['seq'] if items else after}

    # -- checks as jobs -----------------------------------------------------

    def _op_checks_check(self, call):
        return self._submit_collection_job(call, 'check')

    def _op_checks_plan(self, call):
        from . import private_find_api
        return private_find_api.plan(self, call)

    def _op_checks_run(self, call):
        body = call.body or {}
        if body.get('require_robots') and (
                not body.get('no_sources') or not body.get('profile_revision')
                or not body.get('profile_id') or body['profile_id'] == 'unprofiled'):
            raise apiv1.field_error('require_robots', 'requires a stored-only run and a pinned revision')
        if body.get('private_find') is True:
            from . import private_find_api
            return self._with_workbench(lambda workbench: private_find_api.submit(workbench, call, service=self))
        if 'plan_id' in body or 'confirm_plan' in body or 'advance_from' in body:
            raise apiv1.field_error('private_find', 'required to confirm a private search plan')
        if 'countries' in body:
            raise apiv1.field_error('countries', 'requires private_find=true')
        return self._submit_collection_job(call, 'run')

    def _op_checks_quick_test(self, call):
        """A quick test is a job with a budget, not a request that never returns."""
        return self._submit_collection_job(call, 'quick_test')

    def _check_job_options(self, body, kind):
        """Do not accept execution controls the selected worker cannot honour."""
        budgets = dict(body.get('budget') or {})
        if kind == 'run' and body.get('no_sources'):
            for name in ('collection_id', 'profile_id'):
                if not body.get(name):
                    raise apiv1.field_error(name, 'set an explicit value for a stored-only run')
            for name in ('prioritize_sources', 'check_as_collected', 'collect_budget'):
                if body.get(name) or (name == 'collect_budget' and name in body):
                    raise apiv1.field_error(name, 'incompatible with no_sources')
        if 'max_cost' in budgets:
            raise apiv1.field_error('budget.max_cost', 'monetary cost limits are not supported')
        mode = body.get('mode')
        supported = (None, 'collect_only') if kind == 'collect' else (None, 'full')
        if mode not in supported:
            raise apiv1.field_error('mode', 'use collect_only for collection or full for checks')
        if 'count_what' in body and 'want' not in body:
            raise apiv1.field_error('count_what', 'set want to the required number of matches')
        if body.get('cancel_on_goal') and 'want' not in body:
            raise apiv1.field_error('cancel_on_goal', 'set want to the required number of matches')
        for name in ('workers', 'rate'):
            if name in body:
                budgets[name] = body[name]
        if body.get('max_seconds') is not None:
            budgets['max_seconds'] = min(body['max_seconds'], budgets.get('max_seconds', body['max_seconds']))
        return budgets

    def _submit_collection_job(self, call, kind):
        from . import proxytool as engine
        from . import jobs as jobs_module
        from . import jobrunner

        def action(workbench):
            body = call.body or {}
            budgets = self._check_job_options(body, kind)
            collection = str(body.get('collection_id') or schema_public_collection())
            apiv1.require_scope(call.principal, 'collection', collection)
            conn = workbench.conn
            if not conn.execute('SELECT 1 FROM collections WHERE id=? AND archived_at IS NULL',
                                (collection,)).fetchone():
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            endpoint = None
            if kind == 'quick_test':
                endpoint = engine.normalize_custom(body.get('endpoint'))
                if endpoint is None:
                    raise apiv1.field_error('endpoint', 'a valid credential-free proxy address is required')
            protocol = body.get('protocol', 'all')
            items = [] if kind == 'run' else collection_check_queue(
                conn, collection, endpoint=endpoint, limit=budgets.get('max_items'), protocol=protocol)
            profile_id, revision, raw = jobrunner.resolve_profile(
                workbench, body.get('profile_id') or self.published_profile_id(),
                body.get('profile_revision'), active=kind == 'run')
            if kind == 'run' and body.get('profile_revision', revision) != revision:
                raise apiv1.field_error('profile_revision', 'the requested profile revision is unavailable')
            filters = {'protocol': protocol, 'want': int(body.get('want') or 0)}
            if kind == 'run':
                filters['collect_budget'] = dict(body.get('collect_budget') or {})
                # An omitted or false opt-in must keep the original run digest.
                for name in ('prioritize_sources', 'check_as_collected', 'no_sources'):
                    if body.get(name):
                        filters[name] = True
            for name in ('max_per_host', 'min_host_interval_s', 'count_what', 'cancel_on_goal', 'reuse_fresh'):
                if name in body:
                    filters[name] = body[name]
            digest = profile_id
            if kind == 'run' and body.get('require_robots'):
                from . import mcp_robots
                policy_digest = mcp_robots.require(workbench.data, collection, profile_id, revision, raw)
                if policy_digest is not None:
                    filters['robots_digest'] = policy_digest
                digest = jobrunner._sample_profile_digest(raw)
                filters['require_robots'] = True
            scope = jobs_module.Scope(collection_id=collection,
                                      profile_id=profile_id, profile_revision=revision,
                                      profile_digest=digest,
                                      filters=filters, budgets=budgets)
            idem = call.idempotency_key
            if kind == 'run' and idem:
                # The job table has a single namespace, unlike HTTP's
                # per-principal, per-route replay cache. Keep the durable
                # key outside the 128-character range of raw API keys.
                import hashlib
                identity = json.dumps([call.principal.key_id, call.operation, idem])
                idem = 'run:' + hashlib.sha512(identity.encode()).hexdigest()
            try:
                job = workbench.jobs().submit(kind, scope, items, idempotency_key=idem)
            except jobs_module.IdempotencyConflict as exc:
                if kind != 'run':
                    raise
                raise apiv1.ApiError(exc.code, status=409) from None
            jobrunner.notify_queued(self.db_path, job)
            return {'job_id': job.id, 'kind': job.kind, 'state': job.state,
                    'collection_id': collection, 'items': len(items),
                    **({'collect_budget': filters['collect_budget']} if kind == 'run' else {}),
                    **({'check_as_collected': True} if filters.get('check_as_collected') else {}),
                    **({'no_sources': True} if filters.get('no_sources') else {}),
                    'budget': budgets}
        return self._with_workbench(action)

    # -- pools as jobs ------------------------------------------------------

    def _pool_profile(self, workbench, wanted):
        """The profile a new pool is measured under, and its revision.

        ``profile_id`` is optional on the route; the default is the one the
        GUI uses -- the profile of the last check (``last-profile.txt``).  A
        profile that does not exist is refused here: the pool used to be
        created and then failed on its first recheck.
        """
        from . import proxytool as engine
        profile_id = str(wanted or '').strip()
        if not profile_id:
            profile_id = engine.active_profile_id(workbench) or ''
            if not profile_id:
                raise apiv1.field_error(
                    'profile_id', tr('профиль не указан, а проверок ещё не было',
                                     'no profile was given and no check has run yet'),
                    action=tr('укажите profile_id или сначала выполните проверку',
                              'send profile_id, or run a check first'))
            return profile_id, 1
        conn = workbench.conn
        if conn.execute('SELECT 1 FROM profiles WHERE id=?', (profile_id,)).fetchone() is not None:
            return profile_id, 1
        head = conn.execute("SELECT revision FROM profiles WHERE id GLOB ? "
                            'ORDER BY revision DESC LIMIT 1',
                            (profile_id.replace('[', '[[]').replace('*', '[*]')
                             .replace('?', '[?]') + '@*',)).fetchone() \
            if 'revision' in {row[1] for row in conn.execute('PRAGMA table_info(profiles)')} else None
        if head is not None:
            return profile_id, int(head[0] or 1)
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                             details={'field': 'profile_id', 'profile_id': profile_id},
                             action=tr('выберите профиль из GET /v1/profiles',
                                       'pick a profile from GET /v1/profiles'))

    def _op_pools_create(self, call):
        def action(workbench):
            body = call.body or {}
            pool_id = str(body.get('name') or body.get('id') or '').strip()
            if not pool_id:
                raise apiv1.field_error('name', tr('имя пула обязательно', 'a pool needs a name'))
            if workbench.pools().get(pool_id) is not None:
                raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409,
                                     details={'id': pool_id},
                                     action=tr('выберите другое имя', 'choose another name'))
            profile_id, profile_revision = self._pool_profile(workbench, body.get('profile_id'))
            spec = workbench.pools().create(
                pool_id, collection_id=str(body.get('collection_id') or schema_public_collection()),
                profile_id=profile_id, profile_revision=profile_revision,
                desired=int(body.get('desired') or 0), minimum=int(body.get('minimum') or 0),
                reserve=int(body.get('reserve') or 0), policy=body.get('policy') or None)
            return _pool_dict(spec)
        return self._with_workbench(action)

    def _op_pools_update(self, call):
        def action(workbench):
            store = workbench.pools()
            pool_id = str(call.params.get('id') or '')
            spec = store.get(pool_id)
            if spec is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': pool_id})
            if call.expected_revision is not None and \
                    int(call.expected_revision) != int(getattr(spec, 'revision', 1) or 1):
                raise apiv1.ApiError('E_CONFLICT_REVISION',
                                     details={'expected': call.expected_revision,
                                              'stored': getattr(spec, 'revision', 1)})
            body = call.body or {}
            name = body.get('name')
            if name is not None and str(name).strip() != pool_id:
                # A pool's name is its id: members, leases, schedules and
                # gateway bindings all refer to it.  Renaming it used to be
                # accepted and silently dropped.
                raise apiv1.field_error(
                    'name', tr('имя пула — его идентификатор и не меняется',
                               'the name of a pool is its id and cannot be changed'),
                    action=tr('создайте новый пул с нужным именем',
                              'create a new pool with the name you want'))
            if body.get('policy'):
                store.set_policy(pool_id, body['policy'])
            if body.get('desired') is not None or body.get('reserve') is not None or \
                    body.get('minimum') is not None:
                store.set_target(pool_id, desired=body.get('desired'), reserve=body.get('reserve'),
                                 minimum=body.get('minimum'))
            return _pool_dict(store.get(pool_id))
        return self._with_workbench(action)

    def _op_pools_start(self, call):
        """Starting a pool means filling it and then keeping it filled.

        `start` used to save `STATE_EMPTY` and return: the pool stayed 0/desired
        until something else refilled it, and nothing else did (F14, §7.13).  The
        save itself was broken too -- it passed a whole `PoolStatus` where
        `save_status` wants the state string and two keywords, so the route
        answered 500.

        The first refill is here, and so is the watch that keeps doing it:
        `pools.watch` was written, tested and started by nobody, so a pool that
        lost members after the first refill stayed lost.  The loop is started by
        the same call that starts the pool and stopped by the same ``pause``,
        which is what makes "watch restores the pool" true rather than a
        function nobody reaches.
        """
        def action(workbench):
            from . import pools as pools_module
            pool_id = str(call.params.get('id'))
            store = workbench.pools()
            started = pools_state_for('start', store.status(pool_id))
            store.save_status(pool_id, started.state,
                              deficit_reason=started.deficit_reason,
                              next_attempt_at=started.next_attempt_at)
            body = _status_dict(workbench.pool_refill(
                pool_id, pool_candidate_source(workbench.conn)))
            if _pool_watch_asked(call):
                body['watch'] = pools_module.watch_registry(self.data).start(
                    pool_id, source_factory=pool_candidate_source,
                    budget=call_budget(call))
            else:
                body['watch'] = pools_module.watch_registry(self.data).stop(pool_id)
            body['watching'] = body['watch']['watching']
            return body
        return self._with_workbench(action)

    def _op_pools_pause(self, call):
        def action(workbench):
            body = self._pool_transition(workbench, call.params.get('id'), 'pause')
            # The watch belongs to the pool, so pausing the pool stops it.
            from . import pools as pools_module
            body['watch'] = pools_module.watch_registry(self.data).stop(
                str(call.params.get('id')))
            body['watching'] = body['watch']['watching']
            return body
        return self._with_workbench(action)

    def _pool_transition(self, workbench, pool_id, action):
        store = workbench.pools()
        moved = pools_state_for(action, store.status(str(pool_id)))
        store.save_status(str(pool_id), moved.state,
                          deficit_reason=moved.deficit_reason,
                          next_attempt_at=moved.next_attempt_at)
        return _status_dict(store.status(str(pool_id)))

    def _op_pools_refill(self, call):
        """Refill *this* pool and report what it can serve afterwards.

        The route answered 202 and queued a check of whatever collection the body
        named -- by default the public base -- while `call.params['id']`, the pool
        the caller actually asked about, was never read.  `pools.refill` and
        `Workbench.pool_refill` existed and nothing called them, so a pool created
        with `--desired 5` stayed 0/5 and the caller was told "job queued" (F14,
        §7.13 "Maintained N is restored from the reserve/sources").
        """
        def action(workbench):
            status = workbench.pool_refill(
                str(call.params.get('id')),
                pool_candidate_source(workbench.conn))
            body = _status_dict(status)
            body['kind'] = 'pool_refill'
            body['pool_id'] = str(call.params.get('id'))
            return body
        return self._with_workbench(action)

    def _op_pools_recheck(self, call):
        """Measure the pool's own collection, as the job the route promises.

        The route used to create a ``pool_recheck`` job and return its id, and
        nothing in the tree ever ran a job of that kind: the client held a job
        id for work that could not start.  The job is now created *and executed*
        through the one engine, so the observations, the per-item states and the
        events all belong to the job the client was given, and a run that cannot
        start closes the job with its refusal instead of leaving it dangling.
        """
        def action(workbench):
            from . import proxytool as engine
            from . import jobs as jobs_module
            pool_id = str(call.params.get('id'))
            spec = workbench.pools().require(pool_id)
            collection = str(spec.collection_id)
            items = collection_check_queue(workbench.conn, collection)
            job = workbench.jobs().submit(
                'pool_recheck',
                jobs_module.Scope(collection_id=collection, profile_id=spec.profile_id,
                                  profile_revision=int(spec.profile_revision),
                                  profile_digest=spec.profile_id,
                                  filters={'protocol': (call.body or {}).get('protocol', 'all')},
                                  budgets={'max_seconds': (call.body or {}).get('max_seconds')}),
                items, idempotency_key=call.idempotency_key)
            if job.state in ('succeeded', 'partial', 'cancelled', 'failed'):
                # A replay of the same idempotency key returns the job that
                # request produced, already finished; it must not measure again.
                return {'job_id': job.id, 'kind': 'pool_recheck', 'state': job.state,
                        'pool_id': pool_id, 'collection_id': collection, 'items': len(items),
                        'replayed': True}
            report = engine.run_pool_recheck(
                workbench, pool_id, job_id=job.id,
                protocol=(call.body or {}).get('protocol', 'all'),
                max_seconds=(call.body or {}).get('max_seconds'))
            report.update({'kind': 'pool_recheck', 'items': len(items), 'replayed': False})
            return report
        return self._with_workbench(action)

    # -- schedules ----------------------------------------------------------

    def _scheduler(self, workbench):
        from . import scheduler
        return scheduler.Scheduler(workbench.schedules(), clock=workbench.clock)

    def _op_schedules_list(self, call):
        def action(workbench):
            engine = self._scheduler(workbench)
            items = [_schedule_dict(spec) for spec in engine.list()
                     if self._schedule_visible(spec, call, workbench)]
            return self._paged(call, items, 'schedules')
        return self._with_workbench(action)

    def _op_schedules_get(self, call):
        return _schedule_dict(self._find_schedule(call))

    def _schedule_visible(self, spec, call, workbench):
        collections = _scope_values(call.principal, 'collections')
        allowed_pools = _scope_values(call.principal, 'pools')
        if allowed_pools is not None and spec.pool_id not in allowed_pools:
            return False
        collection = spec.collection_id
        if not collection and spec.pool_id:
            pool = workbench.pools().get(spec.pool_id)
            collection = pool.collection_id if pool else None
        return collections is None or collection in collections

    def _find_schedule(self, call):
        wanted = str(call.params.get('id') or '')

        def action(workbench):
            for spec in self._scheduler(workbench).list():
                if spec.id == wanted and self._schedule_visible(spec, call, workbench):
                    return spec
            return None
        found = self._with_workbench(action)
        if found is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return found

    def _op_schedules_create(self, call):
        def action(workbench):
            workbench.conn.execute('BEGIN IMMEDIATE')
            engine = self._scheduler(workbench)
            payload = self._schedule_payload(call)
            if engine.get(payload['id']) is not None:
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     details={'id': payload['id']})
            if payload.get('pool_id'):
                pool = workbench.pools().require(payload['pool_id'])
                if payload.get('collection_id') not in (None, pool.collection_id):
                    raise apiv1.field_error('collection_id', 'must match the pool collection')
                payload['collection_id'] = pool.collection_id
            else:
                payload['collection_id'] = payload.get('collection_id') or schema_public_collection()
                if workbench.conn.execute('SELECT 1 FROM collections WHERE id=?',
                                          (payload['collection_id'],)).fetchone() is None:
                    # A schedule on a collection that does not exist was
                    # stored and then failed on every run.
                    raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                         details={'field': 'collection_id',
                                                  'collection_id': payload['collection_id']})
            from . import scheduler
            spec = scheduler.ScheduleSpec.from_dict(payload)
            if not self._schedule_visible(spec, call, workbench):
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            spec = engine.add(spec)
            return _schedule_dict(spec)
        return self._with_workbench(action)

    #: The API's schedule vocabulary mapped onto the module's own names.  A
    #: field the module does not know is dropped *here*, on purpose, and never
    #: passed through as if it had been understood.
    SCHEDULE_KINDS = {'check': 'interval', 'refill': 'interval', 'recheck': 'interval',
                      'export': 'interval', 'source': 'interval'}

    def _schedule_payload(self, call, current=None):
        """The route body in the shape the schedule store persists."""
        from . import scheduler
        body = dict(call.body or {})
        payload = current.to_dict() if current else {
            'id': str(body.get('name') or '').strip(), 'kind': scheduler.KIND_INTERVAL,
            'timezone': 'UTC', 'action': str(body.get('kind') or 'check')}
        if 'name' in body:
            payload['name'] = str(body['name']).strip()
            if not payload['name']:
                raise apiv1.field_error('name', 'must not be blank')
        for key in ('interval_minutes', 'pool_id', 'collection_id'):
            if key in body:
                payload[key] = body[key]
        for field, key in (('window', 'windows'), ('quiet_hours', 'quiet_hours')):
            value = body.get(field)
            if isinstance(value, dict):
                if value.get('timezone'):
                    payload['timezone'] = value['timezone']
                if value.get('from') or value.get('to'):
                    if not value.get('from') or not value.get('to'):
                        raise apiv1.field_error(field, 'both from and to are required')
                    start, end = _hhmm(value['from']), _hhmm(value['to'])
                    if start == end:
                        raise apiv1.field_error(field, tr('окно не может быть пустым',
                                                          'the window may not be empty'))
                    payload[key] = [scheduler.Window(start, end).to_dict()]
                elif not value:
                    payload[key] = []
        budgets = body.get('budgets')
        if isinstance(budgets, dict):
            payload['budgets'] = {**payload.get('budgets', {}),
                                  **{key.removeprefix('max_'): budgets[key] for key in
                                     ('max_requests', 'max_bytes', 'max_seconds') if key in budgets}}
        if body.get('enabled') is not None:
            payload['enabled'] = bool(body['enabled'])
        return payload

    def _op_schedules_update(self, call):
        def action(workbench):
            from . import scheduler
            workbench.conn.execute('BEGIN IMMEDIATE')
            current = next((item for item in self._scheduler(workbench).list()
                            if item.id == call.params.get('id')
                            and self._schedule_visible(item, call, workbench)), None)
            if current is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'id': call.params.get('id')})
            if call.expected_revision is not None and \
                    int(call.expected_revision) != current.revision:
                raise apiv1.ApiError('E_CONFLICT_REVISION',
                                     details={'expected': call.expected_revision,
                                              'stored': current.revision})
            payload = self._schedule_payload(call, current)
            payload['revision'] = current.revision + 1
            merged = scheduler.ScheduleSpec.from_dict(payload)
            workbench.schedules().save_spec(merged)
            return _schedule_dict(merged)
        return self._with_workbench(action)

    def _op_schedules_delete(self, call):
        self._find_schedule(call)
        def action(workbench):
            self._scheduler(workbench).remove(str(call.params.get('id')))
            return {'id': call.params.get('id'), 'deleted': True}
        return self._with_workbench(action)

    def _op_schedules_enable(self, call):
        return self._with_workbench(lambda workbench: self._schedule_flag(workbench, call, True))

    def _op_schedules_disable(self, call):
        return self._with_workbench(lambda workbench: self._schedule_flag(workbench, call, False))

    def _schedule_flag(self, workbench, call, enabled):
        import dataclasses
        engine = self._scheduler(workbench)
        current = next((item for item in engine.list() if item.id == call.params.get('id')), None)
        if current is None or not self._schedule_visible(current, call, workbench):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': call.params.get('id')})
        current = dataclasses.replace(current, enabled=bool(enabled), revision=current.revision + 1)
        workbench.schedules().save_spec(current)
        if enabled:
            engine.resume(current.id)
        else:
            engine.pause(current.id)
        return _schedule_dict(current)

    def _op_schedules_next_run(self, call):
        found = self._find_schedule(call)

        def action(workbench):
            engine = self._scheduler(workbench)
            plan = engine.plan(found, engine.state(found.id), self.clock())
            return {'id': found.id, 'timezone': found.timezone, 'next_at': plan.next_at,
                    'reason': plan.reason, 'overdue': plan.overdue, 'dst_skipped': plan.dst_skipped}
        return self._with_workbench(action)

    def _op_schedules_counters(self, call):
        found = self._find_schedule(call)

        def action(workbench):
            runs = workbench.schedules().recent_runs(found.id, limit=50)
            return {'id': found.id,
                    'counters': self._scheduler(workbench).state(found.id).counters.to_dict(),
                    'runs': [run.as_dict() if hasattr(run, 'as_dict') else dict(run) for run in runs]}
        return self._with_workbench(action)

    # -- sources ------------------------------------------------------------

    def _source_settings(self):
        """The user's own source list, stored next to the data it feeds.

        It is a separate file from the bundled catalog on purpose: a catalog is
        read-only research, this file is the user's choice, and neither is
        rewritten by an update.
        """
        return read_source_settings(self.data)

    def _write_source_settings(self, settings):
        write_source_settings(self.data, settings)
        return settings

    def _catalog(self):
        return proxytool.sources_catalog(self.data)

    def _op_sources_catalog(self, call):
        """The versioned source catalog with its honest evidence states.

        The rows come from ``source_management.build_view`` -- the same view the
        CLI and the GUI get -- so every row carries the derived fields F13 asks
        for: ``support`` (supported / needs_adapter / needs_auth /
        experimental / unsupported) and ``dataset_group``, the key that tells
        "the same list published twice" from "two independent publishers".  The
        old handler returned the raw manifest, which has neither, and filtered
        by scanning the whole JSON of every row.
        """
        view = self._source_view(call)
        rows = view.get('sources') or []
        end = view.get('offset', 0) + len(rows)
        # One read of the catalog for the three header fields: an accepted
        # catalog in the data folder is ~650 KB of JSON that ``_catalog`` parses
        # and validates on every call, and this used to be done three times.
        catalog = self._catalog()
        return {'items': self._guard_objects(rows, call, 'id', 'sources'),
                'stream_id': 'sources-catalog',
                'next_seq': end if end < view.get('total', len(rows)) else None,
                'total': view.get('total', len(rows)),
                'offset': view.get('offset', 0),
                'limit': view.get('limit', len(rows)),
                'filters': view.get('filters'),
                'facets': view.get('facets'),
                'access_groups': view.get('access_groups'),
                'sets': view.get('sets'),
                'schema_version': catalog.get('schema_version'),
                'published_at': catalog.get('published_at'),
                'revision': catalog.get('revision')}

    def _source_view(self, call, *, source_ids=None, query=None):
        """``source_management.build_view`` over the local database."""
        from . import source_management
        db = self._connection_ro()
        catalog = self._catalog()
        settings = source_management.selection_of(self._catalog_settings())
        runtime = source_management.runtime_snapshot(db, now=self.clock(), source_ids=source_ids)
        try:
            filters = source_management.parse_query(query) if query else {}
            filters.update({key: value for key, value in (call.query or {}).items()
                            if key in ('q', 'set', 'category', 'protocol', 'format', 'access',
                                       'state', 'sort', 'limit', 'offset')})
            if call.query.get('cursor_seq') is not None:
                filters['offset'] = call.query['cursor_seq']
            if call.query.get('query') and not filters.get('q'):
                filters['q'] = call.query['query']
            return source_management.build_view(
                catalog, settings, runtime=runtime,
                query=filters,
                redact=not self._principal_can_read_secrets(call), now=self.clock(), db=db)
        finally:
            _close(db)

    def _principal_can_read_secrets(self, call):
        principal = getattr(call, 'principal', None)
        return bool(principal is not None and getattr(principal, 'include_secrets', False))

    def _connection_ro(self):
        try:
            return self.connection()
        except sqlite3.Error:
            return None

    def _catalog_settings(self):
        """The catalog selection document, migrated from whatever is on disk.

        The API used to work on a *separate* flat URL list (``sources.json``),
        which meant an id from ``/v1/sources/catalog`` could not be enabled,
        disabled or refreshed at all: two different notions of "a source" in
        one product.  Both are migrated into one document here.
        """
        from . import source_catalog
        if proxytool._source_settings_path(self.data).exists():
            return proxytool.source_catalog_for(self.data)
        settings = self._source_settings()
        return source_catalog.migrate_settings(
            {'sources': settings['sources'], 'download_disabled_ids': settings['disabled']},
            self._catalog())

    def _write_catalog_settings(self, settings):
        return proxytool.write_source_settings(self.data, settings)

    def _op_sources_list(self, call):
        """The user's selection with what the last collection actually saw.

        One row per *catalog source*, not per raw URL: the id a client holds
        from ``/v1/sources/catalog`` is the id it can act on here, and every
        row carries the runtime snapshot the tables recorded.
        """
        view = self._source_view(call)
        items = []
        for row in view.get('sources') or []:
            item = dict(row)
            runtime = item.get('runtime') or {}
            item['addressed'] = int(runtime.get('accepted') or 0)
            item['seen'] = int(runtime.get('received') or 0)
            item['http_state'] = runtime.get('http_state')
            item['last_attempt_at'] = runtime.get('last_attempt_at')
            items.append(item)
        selection = view.get('selection') or {}
        end = view.get('offset', 0) + len(items)
        return {'items': self._guard_objects(items, call, 'id', 'sources'),
                'stream_id': 'sources', 'next_seq': end if end < view.get('total', len(items)) else None,
                'total': view.get('total', len(items)),
                'offset': view.get('offset', 0), 'limit': view.get('limit'),
                'selected': list(selection.get('selected_ids', ())),
                'disabled': list(selection.get('download_disabled_ids', ())),
                'custom': [item.get('id') for item in selection.get('custom_sources', ())]}

    def _op_sources_get(self, call):
        from . import source_management
        wanted = str(call.params.get('id') or '')
        db = self._connection_ro()
        try:
            detail = source_management.detail_view(
                self._catalog(), self._catalog_settings(), wanted,
                runtime=source_management.runtime_snapshot(db, now=self.clock(),
                                                          source_ids=[wanted]),
                db=db, now=self.clock(),
                redact=not self._principal_can_read_secrets(call))
        finally:
            _close(db)
        if detail is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        return detail

    def _op_sources_create(self, call):
        from . import source_catalog, source_management
        body = call.body or {}
        self._source_override_fields(body)
        url = str(body.get('url') or '').strip()
        if not url:
            raise apiv1.field_error('url', tr('нужен URL источника', 'a source URL is required'))
        settings = self._catalog_settings()
        selection = settings.setdefault('source_selection', {})
        try:
            kind = SOURCE_FORMAT_ALIASES.get(body.get('format'), body.get('format') or 'http')
            custom = source_catalog.custom_source(url, kind)
        except ValueError as exc:
            raise apiv1.field_error('url', str(exc)) from None
        if custom['id'] in set(selection.get('selected_ids', ())):
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409, details={'url': url},
                                 message=tr('источник уже добавлен', 'the source is already added'))
        selection.setdefault('custom_sources', []).append(source_catalog.normalize_custom(custom))
        selection.setdefault('selected_ids', []).append(custom['id'])
        changed = source_management.select_ids(settings, [custom['id']], self._catalog())
        self._write_catalog_settings(changed)
        return {'id': custom['id'], 'url': custom['url'], 'enabled': True, 'created': True,
                'custom': True, 'format': kind,
                'sources': len(changed.get('source_selection', {}).get('selected_ids', []))}

    def _op_sources_update(self, call):
        """Re-point a *custom* source at a new URL; a catalog entry is not editable.

        Silently editing a catalog record would be a lie about what the
        publisher serves, so only a source the user added themselves can move.
        """
        from . import source_catalog
        wanted = str(call.params.get('id') or '')
        body = call.body or {}
        self._source_override_fields(body)
        settings = self._catalog_settings()
        selection = settings.get('source_selection', {})
        customs = selection.get('custom_sources') or []
        for index, item in enumerate(customs):
            if isinstance(item, dict) and item.get('id') == wanted:
                try:
                    url = str(body.get('url') or item.get('url') or '').strip()
                    adapter = item.get('adapter') or {}
                    kind = (SOURCE_FORMAT_ALIASES.get(body.get('format'), body.get('format'))
                            if body.get('format') else
                            (adapter.get('config') or {}).get('legacy_kind') or adapter.get('kind') or 'http')
                    replacement = source_catalog.custom_source(url, kind)
                    if item.get('name'):
                        replacement['name'] = item['name']
                except ValueError as exc:
                    raise apiv1.field_error('url', str(exc)) from None
                customs[index] = source_catalog.normalize_custom(replacement)
                selection['selected_ids'] = [
                    replacement['id'] if value == wanted else value
                    for value in selection.get('selected_ids', [])]
                selection['download_disabled_ids'] = [
                    replacement['id'] if value == wanted else value
                    for value in selection.get('download_disabled_ids', [])]
                selection.get('specs', {}).pop(wanted, None)
                self._write_catalog_settings(settings)
                return {'id': replacement['id'], 'url': replacement['url'], 'updated': True,
                        'custom': True, 'format': kind}
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted},
                             message=tr('изменить можно только свой источник; запись каталога '
                                        'описывает опубликованный список',
                                        'only your own source can be changed; a catalog record '
                                        'describes a published list'))

    @staticmethod
    def _source_override_fields(body):
        """Reject knobs this selection document cannot persist or execute."""
        for field in ('interval_minutes', 'max_bytes'):
            if body.get(field) not in (None, 0):
                raise apiv1.field_error(field, tr(
                    'Переопределение не поддерживается для источника; используйте настройки задания сбора.',
                    'This source override is unsupported; configure the collection job instead.'))

    def _op_sources_enable(self, call):
        return self._source_flag(call, enabled=True)

    def _op_sources_disable(self, call):
        return self._source_flag(call, enabled=False)

    def _source_flag(self, call, *, enabled):
        from . import source_management
        wanted = str(call.params.get('id') or '')
        settings = self._catalog_settings()
        selection = settings.get('source_selection', {})
        known = set(selection.get('selected_ids', ())) | set(selection.get('download_disabled_ids', ()))
        if wanted not in known:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        changed = source_management.set_downloads(settings, [wanted], not enabled, self._catalog())
        self._write_catalog_settings(changed)
        result = changed.get('source_selection', {})
        return {'id': wanted, 'enabled': bool(enabled),
                'disabled': sorted(result.get('download_disabled_ids', ())),
                'selected': list(result.get('selected_ids', ()))}

    def _op_sources_refresh_preview(self, call):
        """What a refresh would decide, with its own reasons.

        The decision comes from ``sourcedesk`` and the *state* comes from the
        ``source_feed`` row the last collection wrote.  The old handler
        synthesized a ``FeedState`` out of the last report and therefore always
        described a source that had never been fetched.
        """
        return self._source_refresh_state(call, refresh=False)

    def _op_sources_refresh(self, call):
        """The refresh decision, reported under a job id as the route promises.

        The route is an async job and the transport requires a ``job_id``; the
        handler returned the plan without one, so every call answered
        ``503 E_SERVICE_UNAVAILABLE``.  The decision is recorded as a finished
        job, the same way imports report, so a client can follow it.
        """
        body = self._source_refresh_state(call, refresh=True)

        def action(workbench):
            return self._record_job(workbench, 'source_refresh',
                                    str((call.body or {}).get('collection_id')
                                        or schema_public_collection()), 0)
        body['job_id'] = self._with_workbench(action)
        return body

    def _known_source(self, source_id):
        """Whether a source id names a catalog entry or one of the user's own."""
        catalog = self._catalog()
        if any(isinstance(item, dict) and item.get('id') == source_id
               for item in catalog.get('sources') or ()):
            return True
        selection = self._catalog_settings().get('source_selection', {})
        known = set(selection.get('selected_ids', ())) | set(selection.get('download_disabled_ids', ()))
        known |= {item.get('id') for item in selection.get('custom_sources') or ()
                  if isinstance(item, dict)}
        return source_id in known

    def _feed_state_of(self, source_id, collection_id):
        """The real ``source_feed`` row of one source, or a state that says so."""
        from . import sourcedesk
        state = sourcedesk.FeedState(source_id=source_id, collection_id=collection_id)
        conn = self._connection_ro()
        if conn is None:
            return state
        try:
            row = conn.execute('SELECT * FROM source_feed WHERE source_id=? AND collection_id=?',
                               (source_id, collection_id)).fetchone()
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        if row is None:
            return state
        record = dict(row)

        def listed(name):
            try:
                return tuple(json.loads(record.get(name) or '[]'))
            except (TypeError, ValueError):
                return ()

        return sourcedesk.FeedState(
            source_id=source_id, collection_id=collection_id,
            mode=record.get('mode') or 'replace',
            active=listed('active_json'), last_good=listed('last_good_json'),
            last_attempt_at=record.get('last_attempt_at'),
            last_success_at=record.get('last_success_at'),
            last_good_at=record.get('last_good_at'),
            last_validated_at=record.get('last_validated_at'),
            expires_at=record.get('expires_at'),
            next_attempt_at=record.get('next_attempt_at'),
            quarantine_until=record.get('quarantine_until'),
            consecutive_failures=int(record.get('consecutive_failures') or 0),
            last_outcome=record.get('last_outcome'),
            last_error=record.get('last_error'),
            etag=record.get('etag'), last_modified=record.get('last_modified'),
            body_sha256=record.get('body_sha256'),
            retry_after=record.get('retry_after'),
            access_id=record.get('access_id'),
            access_revision=int(record.get('access_revision') or 1))

    def _source_refresh_state(self, call, *, refresh):
        from . import sourcedesk
        wanted = str(call.params.get('id') or '')
        if not self._known_source(wanted):
            # An unknown id used to get a plan of its own ("never fetched").
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        state = self._feed_state_of(wanted, schema_public_collection())
        fetched = bool(state.active or state.last_good or state.last_attempt_at)
        if not fetched:
            # A source that has never been fetched has no refresh plan, and
            # inventing one is what the old handler did: it synthesised a state
            # out of the last collect report and answered "ok, nothing to do"
            # for a source nothing had ever asked.  The honest answer names the
            # absence and says what would create it.
            return {'source_id': wanted, 'mode': None, 'outcome': 'never_fetched',
                    'reason_code': None, 'applied': False, 'next_attempt_at': None,
                    'has_feed_row': False,
                    'feed': {'active': [], 'last_good': [], 'expires_at': None, 'etag': None,
                             'last_outcome': None, 'last_error': None,
                             'consecutive_failures': state.consecutive_failures,
                             'quarantine_until': state.quarantine_until,
                             'next_attempt_at': state.next_attempt_at},
                    'diagnostics': [{'code': 'SOURCE_NEVER_FETCHED',
                                     'detail': tr('источник ещё ни разу не загружался; '
                                                  'строки source_feed нет',
                                                  'this source has never been fetched; there is '
                                                  'no source_feed row')}]}
        result = sourcedesk.FeedResult(
            outcome=state.last_outcome or 'ok',
            fetched_at=state.last_attempt_at or 0.0,
            entries=state.active,
            etag=state.etag, last_modified=state.last_modified,
            body_sha256=state.body_sha256, retry_after=state.retry_after)
        plan = sourcedesk.plan_refresh(state, result, now=self.clock())
        diagnostics = sourcedesk.feed_diagnostics(state, now=self.clock())
        return {'source_id': wanted, 'mode': plan.mode, 'outcome': plan.outcome,
                'reason_code': plan.reason_code, 'applied': bool(refresh and plan.applied),
                'next_attempt_at': plan.next_attempt_at,
                'has_feed_row': True,
                'feed': {'active': list(state.active), 'last_good': list(state.last_good),
                         'expires_at': state.expires_at, 'etag': state.etag,
                         'last_outcome': state.last_outcome, 'last_error': state.last_error,
                         'consecutive_failures': state.consecutive_failures,
                         'quarantine_until': state.quarantine_until,
                         'next_attempt_at': state.next_attempt_at},
                'diagnostics': [{'code': item.code, 'detail': item.detail} for item in diagnostics]}

    def _op_sources_refresh_status(self, call):
        from . import sourcedesk
        wanted = str(call.params.get('id') or '')
        if not self._known_source(wanted):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': wanted})
        state = self._feed_state_of(wanted, schema_public_collection())
        diagnostics = sourcedesk.feed_diagnostics(state, now=self.clock())
        return {'source_id': wanted, 'job_id': str(call.params.get('job_id') or ''),
                'outcome': state.last_outcome, 'has_feed_row': bool(state.last_attempt_at),
                'feed': {'active': list(state.active), 'last_good': list(state.last_good),
                         'expires_at': state.expires_at, 'etag': state.etag,
                         'last_error': state.last_error,
                         'consecutive_failures': state.consecutive_failures,
                         'quarantine_until': state.quarantine_until},
                'diagnostics': [{'code': item.code, 'detail': item.detail} for item in diagnostics]}

    def _last_collect_report(self):
        path = self.data / 'sources-report.json'
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            return None

    # -- source comparison --------------------------------------------

    def _op_sources_compare(self, call):
        _require_compare_scope(call)
        return self._with_workbench(lambda workbench: self._compare_sources(workbench, call))

    def _op_sources_compare_suppliers(self, call):
        _require_compare_scope(call)
        return self._with_workbench(lambda workbench: self._compare_suppliers(workbench, call))

    def _op_sources_compare_cohorts(self, call):
        _require_compare_scope(call)
        return self._with_workbench(lambda workbench: self._compare_cohorts(workbench, call))

    def _comparison_cohort(self, workbench, call, sources, *, default_label=''):
        """The one cohort these three routes share, built from the same numbers.

        A comparison is only meaningful inside a window, one profile revision
        and one admission threshold.  Without them a client would be asking
        two different questions and reading one answer, so the window defaults
        to the span of the observations that actually exist and a database
        with none is refused instead of compared over an invented window.
        """
        body = call.body or {}
        spec = dict(body.get('cohort') or {})
        for name in ('start', 'end', 'profile_id', 'profile_revision', 'collection_id',
                     'min_success', 'label'):
            if body.get(name) is not None:
                spec[name] = body[name]
        spec.setdefault('label', default_label)
        return workbench.source_cohort(sources, **spec)

    def _comparison_criterion(self, call):
        body = call.body or {}
        return {name: body[name] for name in ('family_jaccard', 'sample_floor')
                if body.get(name) is not None}

    def _comparison_survival(self, workbench, sources, cohort, call):
        body = call.body or {}
        windows = body.get('survival_windows')
        if not body.get('survival') and not windows:
            return []
        from . import sourcedesk
        steps = sourcedesk.survival_across_windows(
            workbench.conn, sources=tuple(sorted(sources)),
            profile_id=cohort.profile_id, profile_revision=cohort.profile_revision,
            collection_id=cohort.collection_id, min_success=cohort.min_success,
            start=cohort.start, end=cohort.end, count=max(2, int(windows or 3)))
        return [step.as_dict() for step in steps]

    def _compare_sources(self, workbench, call):
        sources = _compare_source_ids(call)
        cohort = self._comparison_cohort(workbench, call, sources, default_label='window-1')
        report = workbench.source_comparison(sources, cohort=cohort, **self._comparison_criterion(call))
        body = report.as_dict()
        body['survival'] = self._comparison_survival(workbench, sources, cohort, call)
        return body

    def _compare_suppliers(self, workbench, call):
        body = call.body or {}
        left, right = str(body.get('left') or ''), str(body.get('right') or '')
        _compare_source_ids(call)  # Validate the shared request fields before using the supplier pair.
        cohort = self._comparison_cohort(workbench, call, (left, right), default_label='suppliers')
        report = workbench.source_supplier_comparison(
            left, right, cohort=cohort, **self._comparison_criterion(call))
        answer = report.as_dict()
        answer['survival'] = self._comparison_survival(workbench, (left, right), cohort, call)
        return answer

    def _compare_cohorts(self, workbench, call):
        body = call.body or {}
        sources = _compare_source_ids(call)
        specs = [item for item in (body.get('cohorts') or ()) if isinstance(item, dict)]
        cohorts = []
        for index, item in enumerate(specs):
            # A window given in the body is used as it stands; one that is not
            # falls back to the span of the observations, so a client that only
            # says "the two periods I care about" still gets a real window.
            spec = {name: item[name] for name in COHORT_KEYS if item.get(name) is not None}
            spec.setdefault('label', f'window-{index + 1}')
            cohorts.append(workbench.source_cohort(sources, **spec))
        # ``compare_cohorts`` refuses to average windows that are not
        # comparable and says why; the breakdowns still come back, so a client
        # can show the per-window rows next to the reason.
        answer = workbench.source_cohort_comparison(
            sources, tuple(cohorts), **self._comparison_criterion(call))
        for comparison in answer['cohorts']:
            comparison['survival'] = self._comparison_survival(
                workbench, sources,
                workbench.source_cohort(sources, **{
                    name: comparison['cohort'][name] for name in COHORT_KEYS
                    if comparison['cohort'].get(name) is not None}),
                call)
        return answer

    # -- gateway ------------------------------------------------------------

    def _op_gateway_bindings(self, call):
        items = self._gateway_bindings()
        allowed = _scope_values(call.principal, 'pools')
        if allowed is not None:
            items = [item for item in items if item.get('pool_id') in allowed]
        return {'items': items, 'stream_id': 'gateway', 'next_seq': None,
                'published': self._gateway_published()}

    def _gateway_bindings(self):
        """The bindings ``gateway.bind`` stored, one per listener.

        They are written as ``export_artifact`` rows of kind ``binding``; this
        listing used to describe the published snapshot only, so a binding
        that had just been accepted never appeared in it.
        """
        conn = self.connection()
        try:
            rows = conn.execute("SELECT manifest_json FROM export_artifact WHERE kind='binding' "
                                'ORDER BY id').fetchall() if conn is not None else []
        except sqlite3.Error:
            rows = []
        finally:
            _close(conn)
        items = []
        for row in rows:
            try:
                item = json.loads(row[0] or '{}')
            except (TypeError, ValueError):
                continue
            if isinstance(item, dict) and item.get('listener'):
                items.append(item)
        return items

    def _gateway_published(self):
        view = self.exports._view()
        rows, status = view.fresh, view.status
        return {'generation': status.get('generation'),
                'collection_id': status.get('collection_id'),
                'profile': status.get('profile'),
                'profile_revision': status.get('profile_revision'),
                'available': len(rows)}

    def _gateway_listeners(self):
        config = self._gateway_config()
        return [{'host': config['listen_host'], 'port': config['listen_port'],
                 'listen_host': config['listen_host'], 'listen_port': config['listen_port'],
                 'running': False}]

    def _op_gateway_listeners(self, call):
        return {'items': self._gateway_listeners(), 'stream_id': 'gateway-listeners', 'next_seq': None}

    def _op_gateway_sessions(self, call):
        return {'items': [], 'stream_id': 'gateway-sessions', 'next_seq': None, 'total': 0,
                'note': tr('сессии живут в процессе шлюза, а не в файле', 'sessions live in the gateway process, not in a file')}

    #: Where the control API keeps the gateway configuration it is given.
    GATEWAY_CONFIG_FILE = 'api-gateway-config.json'
    GATEWAY_CONFIG_FIELDS = ('listen_host', 'listen_port', 'transports', 'max_per_proxy',
                             'connect_timeout_s', 'handshake_deadline_s', 'session_ttl_s')

    def _gateway_config(self):
        """The stored configuration over the gateway's own defaults, with its revision."""
        from . import gateway
        config = {'listen_host': gateway.DEFAULT_HOST, 'listen_port': gateway.DEFAULT_PORT,
                  'transports': ['http', 'socks5'], 'max_per_proxy': None,
                  'connect_timeout_s': 8, 'handshake_deadline_s': 30, 'session_ttl_s': 600,
                  'revision': 1}
        try:
            stored = json.loads((self.data / self.GATEWAY_CONFIG_FILE).read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            stored = {}
        if isinstance(stored, dict):
            config.update({name: stored[name] for name in (*self.GATEWAY_CONFIG_FIELDS, 'revision')
                           if name in stored})
        config['revision'] = int(config.get('revision') or 1)
        return config

    def _op_gateway_config_get(self, call):
        config = self._gateway_config()
        loopback = is_loopback(str(config['listen_host']))
        return {**config, 'host': config['listen_host'], 'port': config['listen_port'],
                'bind': 'loopback' if loopback else 'network'}

    def _op_gateway_bind(self, call):
        """Record a binding of one listener; it does not start a process.

        A binding is a decision, and a decision that started a listener from an
        HTTP request would be a surprise the user never asked for.  One
        listener has one binding; its revision starts at 1 and moves by one on
        every change, and a stale ``If-Match`` is refused.
        """
        body = call.body or {}
        listener = str(body.get('listener') or 'default')
        conn = self.writable_connection()
        try:
            conn.execute('BEGIN IMMEDIATE')
            pool_id = str(body.get('pool_id') or '')
            row = conn.execute('SELECT id, collection_id, profile_id, profile_revision FROM pools WHERE id=?',
                               (pool_id,)).fetchone()
            if row is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'pool_id': pool_id})
            key = f'bind:{listener}'
            stored = conn.execute('SELECT manifest_json FROM export_artifact WHERE id=?',
                                  (key,)).fetchone()
            try:
                current = int(json.loads(stored[0] or '{}').get('revision') or 1) if stored else None
            except (TypeError, ValueError, AttributeError):
                current = 1
            expected = call.expected_revision
            if expected is not None and int(expected) != (current or 1):
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     details={'expected': int(expected), 'stored': current or 1},
                                     action=tr('перечитайте привязки и повторите',
                                               'read the bindings again and retry'))
            binding = {'listener': listener, 'pool_id': pool_id,
                       'collection_id': row['collection_id'],
                       'profile_id': body.get('profile_id') or row['profile_id'],
                       'profile_revision': row['profile_revision'],
                       'generation': body.get('generation'),
                       'session_ttl_s': body.get('session_ttl_s'),
                       'revision': 1 if current is None else current + 1,
                       'updated_at': self.clock()}
            conn.execute(
                'INSERT OR REPLACE INTO export_artifact(id, kind, collection_id, profile_id, '
                'profile_revision, generation, published_at, state, manifest_json) '
                'VALUES (?,?,?,?,?,?,?,?,?)',
                (key, 'binding', row['collection_id'], binding['profile_id'],
                 row['profile_revision'], body.get('generation') or '', self.clock(), 'ready',
                 json.dumps(binding, ensure_ascii=False)))
            conn.execute('COMMIT')
            return binding
        except sqlite3.Error as exc:
            raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503,
                                 message=type(exc).__name__) from None
        finally:
            if conn.in_transaction:
                conn.execute('ROLLBACK')
            _close(conn)

    def _op_gateway_config_set(self, call):
        """Store a new gateway configuration under its revision.

        The body used to be ignored and ``applied: false`` returned whatever it
        said, so a stale revision or an unknown transport was accepted.  The
        stored configuration is what ``GET /v1/gateway/config`` and the
        listener listing report; a running gateway keeps its settings until it
        is started again.
        """
        from . import gateway
        body = call.body or {}
        if call.expected_revision is None:
            raise apiv1.ApiError('E_VALIDATION_FIELD',
                                 details={'field': 'revision', 'required': 'If-Match'},
                                 message=tr('конфигурация шлюза меняется с ревизией',
                                            'gateway config changes carry a revision'))
        with _GATEWAY_CONFIG_LOCK:
            current = self._gateway_config()
            if int(call.expected_revision) != current['revision']:
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     details={'expected': int(call.expected_revision),
                                              'stored': current['revision']},
                                     action=tr('перечитайте конфигурацию и повторите',
                                               'read the configuration again and retry'))
            if 'transports' in body:
                transports = body['transports']
                if not isinstance(transports, list) or not transports or \
                        not all(isinstance(item, str) for item in transports):
                    raise apiv1.field_error('transports', tr('нужен непустой список',
                                                             'a non-empty list is required'))
                unknown = sorted({item for item in transports if item not in gateway.SUPPORTED})
                if unknown:
                    raise apiv1.ApiError(
                        'E_VALIDATION_FIELD', status=400,
                        details={'field': 'transports', 'reason': 'unknown transport',
                                 'unknown': unknown, 'supported': list(gateway.SUPPORTED)})
                body = dict(body, transports=list(dict.fromkeys(transports)))
            changed = {name: body[name] for name in self.GATEWAY_CONFIG_FIELDS if name in body}
            updated = {**current, **changed}
            if any(current.get(name) != value for name, value in changed.items()):
                updated['revision'] = current['revision'] + 1
                stored = {name: updated[name] for name in (*self.GATEWAY_CONFIG_FIELDS, 'revision')}
                proxytool.atomic(self.data / self.GATEWAY_CONFIG_FILE,
                            json.dumps(stored, ensure_ascii=False, indent=1))
        return {**updated, 'applied': True, 'restart_required': True}

    # -- profiles -----------------------------------------------------------

    def _op_profiles_validate(self, call):
        from . import profiles as profiles_module
        def action(workbench):
            store = workbench.profiles()
            record = self._selected_profile(store, call)
            record.spec.validate()
            return {'valid': True, 'profile': profiles_module.export_profile(
                store, record.profile_id, revision=record.revision)}
        return self._with_workbench(action)

    @staticmethod
    def _selected_profile(store, call):
        """Resolve the named profile or explicit revision addressed by a route."""
        from . import profiles as profiles_module
        wanted = str(call.params.get('id') or '')
        profile_id, _, revision = wanted.partition('@')
        try:
            return store.get(profile_id, int(revision) if revision else None)
        except profiles_module.ProfileError as exc:
            if exc.code == profiles_module.E_STATE_PROFILE_UNKNOWN:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'id': wanted}) from None
            raise
        except ValueError:
            raise apiv1.field_error('id', 'profile revision must be an integer') from None

    def _op_profiles_clone(self, call):
        def action(workbench):
            store = workbench.profiles()
            source = self._selected_profile(store, call)
            name = str((call.body or {}).get('name') or f'{source.name} copy')
            ref = store.copy(source.profile_id, new_name=name, revision=source.revision)
            return {'id': ref.profile_id, 'revision': ref.revision, 'name': name,
                    'profile_id': ref.profile_id, 'profile_revision': ref.revision}
        return self._with_workbench(action)

    def _op_profiles_archive(self, call):
        def action(workbench):
            store = workbench.profiles()
            record = self._selected_profile(store, call)
            store.archive(record.profile_id)
            return {'id': record.profile_id, 'archived': True}
        return self._with_workbench(action)

    # -- reservations -------------------------------------------------------

    def _op_reservations_acquire(self, call):
        """Take the addresses out of the pool for the life of a lease.

        The three reservation routes used to answer from the published snapshot
        and to ignore everything the body said: ``lease_id``, ``ttl_s`` and
        ``state`` were read and dropped, nothing was reserved, and two acquires
        of one pool handed out the same addresses -- a made-up ``lease_id``
        renewed and released a lease that never existed (F29, acceptance 5).
        """
        pool_id = str((call.body or {}).get('pool_id') or '')
        body = call.body or {}
        count = int(body.get('count') or 1)
        ttl_s = int(body.get('ttl_s') or 0) or DEFAULT_LEASE_TTL_S
        candidates = self._pool_candidates(call, pool_id)
        lease, retry_in = self.reservations.acquire(pool_id, _caller_key_id(call),
                                                    candidates, count, ttl_s)
        if lease is None:
            raise apiv1.ApiError('E_LIMIT_QUEUE', status=429,
                                 retry_after=max(1, int(retry_in or 0)),
                                 details={'pool_id': pool_id, 'available': 0,
                                          'count': count, 'retry_after_s': max(1, int(retry_in or 0))},
                                 action=tr('пул полностью арендован: повторите после освобождения '
                                           'или истечения TTL',
                                           'the pool is fully leased: retry after a lease is '
                                           'released or expires'))
        return _lease_body(lease, 'acquire', len(candidates))

    def _op_reservations_lease(self, call):
        """Renew a lease this key holds.  Someone else's lease is not found."""
        body = call.body or {}
        pool_id = str(body.get('pool_id') or '')
        lease_id = str(body.get('lease_id') or '')
        ttl_s = int(body.get('ttl_s') or 0) or DEFAULT_LEASE_TTL_S
        lease = self.reservations.renew(lease_id, pool_id, _caller_key_id(call), ttl_s)
        return _lease_body(lease, 'lease', None)

    def _op_reservations_release(self, call):
        """Give the addresses back, and say what became of the lease."""
        body = call.body or {}
        pool_id = str(body.get('pool_id') or '')
        lease_id = str(body.get('lease_id') or '')
        state = str(body.get('state') or 'returned')
        lease = self.reservations.release(lease_id, pool_id, _caller_key_id(call), state)
        return _lease_body(lease, 'release', None)

    def _op_reservations_feedback(self, call):
        """Bounded target-aware feedback on one pool member.

        What the pool can store is the member's own phase: a positive report
        puts it back in service, a negative one parks it in cooldown.  The
        per-target detail the route accepts has nowhere to live -- there is no
        feedback table -- so it is echoed back as ``stored: false`` with the
        reason instead of being dropped in silence.
        """
        from . import pools as pools_module
        body = call.body or {}
        pool_id = str(body.get('pool_id') or '')
        endpoint_id = str(body.get('endpoint_id') or '')
        ok = bool(body.get('ok'))
        store, conn = self._pool_store()
        try:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                     details={'reason': 'no readable database'})
            store.require(pool_id)
            if store.member(pool_id, endpoint_id) is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'pool_id': pool_id, 'endpoint_id': endpoint_id})
            state = pools_module.MEMBER_ACTIVE if ok else pools_module.MEMBER_COOLDOWN
            store.set_member_state(pool_id, endpoint_id, state)
            if conn is not None:
                conn.commit()
        except apiv1.ApiError:
            raise
        except Exception as exc:
            code = getattr(exc, 'code', None) or 'E_STATE_NOT_FOUND'
            raise apiv1.ApiError(_api_code(code), status=_error_status(code),
                                 details={'pool_id': pool_id, 'endpoint_id': endpoint_id},
                                 message=str(exc)) from None
        finally:
            _close(conn)
        unstored = {name: body[name] for name in ('latency_ms', 'target_id', 'error_code')
                    if body.get(name) is not None}
        return {'pool_id': pool_id, 'endpoint_id': endpoint_id, 'ok': ok,
                'member_state': state, 'recorded': True, 'reputation_changed': False,
                'note': tr('отзыв применён к пулу, глобальная репутация не меняется',
                           'the feedback was applied to the pool; global reputation is unchanged'),
                'not_stored': ({'fields': sorted(unstored),
                                'reason': 'no feedback table in the schema'} if unstored else {})}

    def _pool_candidates(self, call, pool_id):
        """The addresses *this* pool can serve right now, best first.

        A reservation is about one pool.  The old implementation answered from
        the published snapshot and used ``pool_id`` for nothing but the scope
        check, so a lease over a pool of collection B handed out addresses of
        collection A.  The rows are the pool's own members and the admission is
        the shared contract's, never a second calculation here.
        """
        from . import core
        from . import pools as pools_module
        body = call.body or {}
        store, conn = self._pool_store()
        try:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                     details={'reason': 'no readable database'},
                                     action=tr('откройте папку данных программы',
                                               'open the program data folder first'))
            spec = store.require(pool_id)
            serving = [member.endpoint_id for member in store.members(pool_id)
                       if member.state in (pools_module.MEMBER_ACTIVE,
                                           pools_module.MEMBER_RESERVE)]
        except apiv1.ApiError:
            raise
        except Exception as exc:
            code = getattr(exc, 'code', None) or 'E_STATE_NOT_FOUND'
            raise apiv1.ApiError(_api_code(code), status=_error_status(code),
                                 details={'pool_id': pool_id}, message=str(exc)) from None
        finally:
            _close(conn)
        if not serving:
            return []
        profile = str(body.get('profile_id') or spec.profile_id)
        max_age = int(body.get('max_age_seconds') or 0) or core.DEFAULT_MAX_AGE_SECONDS
        policy = core.Policy(max_age_seconds=max_age,
                             exclude_hosting=bool(body.get('exclude_hosting')),
                             allow_missing_identity=True)
        # The measurement network is the one the engine pins for a profile
        # (``snapshot_network``), not a guess: a row measured on another network
        # is not comparable with this pool and must not be leased as if it were.
        scope = core.Scope(spec.collection_id, profile, int(spec.profile_revision or 1),
                           self._profile_network(profile))
        conn = self.connection()
        try:
            marks = ','.join('?' * len(serving))
            found = conn.execute(
                'SELECT e.id AS endpoint_id, e.canonical AS proxy, r.payload AS payload '
                'FROM endpoints e LEFT JOIN results r ON r.endpoint_id = e.id '
                f'AND r.profile_id = ? WHERE e.id IN ({marks}) ORDER BY e.canonical',
                (profile, *serving)).fetchall() if conn is not None else []
        except sqlite3.Error:
            found = []
        finally:
            _close(conn)
        rows = []
        for record in found:
            if not record['payload']:
                continue
            try:
                row = json.loads(record['payload'])
            except (TypeError, ValueError):
                continue
            row['proxy'] = row.get('proxy') or record['proxy']
            row['endpoint_id'] = row.get('endpoint_id') or record['endpoint_id']
            rows.append(row)
        selection = core.select(rows, scope, PUBLIC_ACCESS, policy, self.clock())
        # The same presentation a published row carries, so a leased address and
        # a downloaded one cannot disagree about its age or its verdict.
        return [{'proxy': str(row.get('proxy')),
                 'endpoint_id': row.get('endpoint_id'),
                 'age_seconds': row.get('age_seconds'),
                 'admission_reason': row.get('admission_reason'),
                 'score': row.get('score'),
                 'country': row.get('country'),
                 'latency_ms': row.get('latency_ms')}
                for row in exportsvc.attach_admission(selection.admitted, selection)]

    def _profile_network(self, profile_id):
        """The measurement network of a profile, from its own stored config."""
        conn = self.connection()
        try:
            row = conn.execute('SELECT config FROM profiles WHERE id=?',
                               (profile_id,)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        if row is None:
            return None
        try:
            config = json.loads(row[0] or '{}')
        except (TypeError, ValueError):
            config = {}
        from .proxytool import snapshot_network
        return snapshot_network(config)

    # -- results ------------------------------------------------------------

    def _op_results_selection(self, call):
        """An explicit selection, read against its own scope and nothing else."""
        wanted = [item for item in str(call.query.get('endpoint_ids') or '').split(',') if item]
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


#: Where the user's own source list lives.  It is a separate file from the
#: bundled catalog so an update never rewrites a choice the user made.
SOURCE_SETTINGS = 'sources.json'
SOURCE_FORMAT_ALIASES = {'text': 'http', 'json': 'json-records', 'csv': 'fields',
                         'page_json': 'page-json', 'html': 'html-table'}


def read_source_settings(data):
    """The user's own source list plus the ones they switched off."""
    path = Path(data) / SOURCE_SETTINGS
    try:
        stored = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        stored = {}
    if isinstance(stored, list):
        stored = {'sources': stored}
    elif not isinstance(stored, dict):
        stored = {}
    sources = [str(item) for item in (stored.get('sources') or []) if isinstance(item, str)]
    disabled = [str(item) for item in (stored.get('disabled') or []) if isinstance(item, str)]
    return {'sources': sources, 'disabled': disabled}


def write_source_settings(data, settings):
    """Persist the user's source list; an unwritable folder is an error, not a loss."""
    path = Path(data) / SOURCE_SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(dict(settings), ensure_ascii=False, indent=1) + '\n',
                         encoding='utf-8')
    temporary.replace(path)
    return settings


def _hhmm(value):
    """``HH:MM`` as local wall-clock minutes; the schedule module owns the bounds."""
    text = str(value).strip()
    hours, _, minutes = text.partition(':')
    if not hours.isdigit() or not minutes.isdigit():
        raise ValueError(f'ожидается ЧЧ:ММ, получено {text!r}')
    return int(hours) * 60 + int(minutes)


#: A module code the API answers with a different, canonical one.  A missing
#: object and a forbidden one must look alike, and `E_POOL_UNKNOWN` is a missing
#: object; the module's own vocabulary stays visible in the details.
API_CODE_ALIASES = {'E_POOL_UNKNOWN': 'E_STATE_NOT_FOUND'}


def _api_code(code):
    name = str(code or '')
    return API_CODE_ALIASES.get(name, name)


#: The content type each file of an artifact is served with.  The download route
#: is a raw body, and a redaction rule that cannot tell JSON from text cannot be
#: applied to it, so the file names its own type here.
ARTIFACT_CONTENT_TYPES = {
    'ranked.json': 'application/json; charset=utf-8',
    'singbox.json': 'application/json; charset=utf-8',
    'ranked.csv': 'text/csv; charset=utf-8',
    'proxy.pac': 'application/x-ns-proxy-autoconfig; charset=utf-8',
    'clash.yaml': 'text/yaml; charset=utf-8',
}


def _artifact_content_type(name):
    return ARTIFACT_CONTENT_TYPES.get(name, 'text/plain; charset=utf-8')


def _artifact_is_secret(directory, name):
    """Whether this generation was cut with credential references in it.

    ``status.json`` of the *generation* is the artifact's own record, not the
    mutable convenience copy in the exports root, so a later publication cannot
    change the answer for an artifact that is already on disk.
    """
    try:
        status = json.loads((directory / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError, UnicodeError):
        return False
    return str(status.get('credentials') or 'redact') != exportsvc.CREDENTIALS_REDACT


def _error_status(code):
    """The HTTP status the code canonically carries.

    One table, so a refusal never answers 200 with an error body and never
    answers 500 for a plain validation problem.
    """
    name = str(code or '')
    if name.startswith(('E_AUTH_', 'E_CONFLICT_ACCESS')):
        return 401 if 'EXPIRED' in name or 'FAILED' in name else 403
    if name.startswith('E_STATE_') and name.endswith('NOT_FOUND'):
        # ``E_STATE_JOB_NOT_FOUND`` is a missing object: 404, like every other
        # one, not the 409 of a state conflict.
        return 404
    if name.startswith(('E_CONFLICT_', 'E_STATE_')):
        return 409
    if name.startswith(('E_POOL_', 'E_EXPORT_', 'E_IMPORT_')):
        # A pool/export/import refusal names the state of an object, so it is a
        # conflict, not a malformed request.  `E_POOL_UNKNOWN` in particular is
        # "no such pool": a missing and a forbidden object must answer alike.
        return 409 if name != 'E_POOL_UNKNOWN' else 404
    if name.startswith(('E_LIMIT_',)):
        return 429
    if name.startswith('E_VALIDATION_'):
        # The documented status of a validation error (``openapi.json`` lists
        # 400, never 422), the same one the transport's own checks answer.
        return 400
    if name.startswith('E_SECRET_'):
        return 409
    if name.startswith('E_SERVICE_'):
        return 503
    return 400


def _module_errors():
    """Every public error a module can raise, collected once.

    The service layer must not leak a module class to a client, so the set is
    built from the modules themselves rather than restated here.  Every entry is
    a *base* class of its module (``ImportProblem`` covers format, encoding,
    size, revision, partial, cancelled, busy and an unknown collection), so a
    refusal the module adds later is translated to a code instead of escaping
    as a traceback out of a request.
    """
    from . import importer, jobs, pools, profiles, scheduler
    from . import secrets as secretstore
    return (importer.ImportProblem, jobs.JobError, pools.PoolError, profiles.ProfileError,
            scheduler.ScheduleError, secretstore.SecretError)


class _ModuleErrors(tuple):
    """A tuple of exception classes usable in ``except``."""

    def __contains__(self, item):
        return tuple.__contains__(self, item) or any(
            isinstance(item, cls) for cls in self)


_MODULE_ERRORS = _ModuleErrors(_module_errors())


def collection_check_queue(conn, collection, *, endpoint=None, limit=None, protocol='all'):
    """Freeze only the requested endpoint IDs, in canonical address order."""
    from .jobs import QueueItem

    if endpoint is not None:
        row = conn.execute(
            'SELECT e.id FROM endpoints e WHERE e.canonical=? AND EXISTS '
            '(SELECT 1 FROM membership m WHERE m.collection_id=? AND m.endpoint_id=e.id)',
            (endpoint, collection)).fetchone()
        if row is None:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        return [QueueItem(endpoint_id=row[0], access_id=proxytool.PUBLIC_ACCESS_ID, access_revision=1)]

    return proxytool.collection_queue(conn, collection, limit=limit, protocol=protocol)


def schema_endpoint_id(conn, canonical):
    """The endpoint id of a canonical address, creating the row if needed."""
    from . import db as schema
    return schema.upsert_endpoint(conn, canonical)


def pool_candidate_source(conn, *, min_success=1.0):
    """The candidate source `pools.refill` asks, served from the local database.

    A pool's candidates are the members of *its own* collection, and the tiers are
    served honestly: the reserve is the pool's own current members, `known` is the
    collection rows that already carry a measurement, and `sources` is the rest --
    offered with ``allowed=False``, which is what puts them in ``recheck_due``
    instead of pretending they work.  The admission verdict is the shared
    contract's, never a second calculation here.

    Nothing is dialled: a candidate is a stored row, and the measurement that
    turns `sources` into `known` is the `pool_recheck` job.
    """
    from . import pools as pools_module
    from .reputation import result_allowed

    def source(spec, kind, budget, now):
        limit = max(0, int(budget or 0))
        if not limit:
            return []
        try:
            members = {row[0] for row in conn.execute(
                'SELECT endpoint_id FROM pool_member WHERE pool_id=?', (spec.id,)).fetchall()}
        except sqlite3.Error:
            members = set()
        rows = conn.execute(
            'SELECT e.id, e.canonical, r.payload, r.checked_at, r.valid_until'
            ' FROM membership m JOIN endpoints e ON e.id = m.endpoint_id'
            ' LEFT JOIN results r ON r.endpoint_id = e.id AND r.profile_id=?'
            ' WHERE m.collection_id=? ORDER BY e.canonical LIMIT ?',
            (spec.profile_id, spec.collection_id, limit)).fetchall()
        offered = []
        for endpoint_id, canonical, raw_payload, checked_at, valid_until in rows:
            # Read by position, not by column name.  This source is handed
            # whatever connection the caller had, and ``PoolStore.open`` does
            # not promise a ``sqlite3.Row`` factory; indexing a plain tuple by
            # name raised ``TypeError`` inside a background watch, where the
            # pool reported it as "the source failed" and simply never filled.
            is_member = endpoint_id in members
            if kind == pools_module.SOURCE_RESERVE and not is_member:
                continue
            if kind != pools_module.SOURCE_RESERVE and is_member:
                continue
            payload = {}
            if raw_payload:
                try:
                    payload = json.loads(raw_payload)
                except (TypeError, ValueError):
                    payload = {}
            measured = checked_at is not None
            allowed = bool(measured and kind == pools_module.SOURCE_KNOWN
                           and result_allowed(payload, min_success))
            # F14 quotas (country / ASN / exit-IP) are enforced on these three
            # fields.  Without them a pool that asked for five *different*
            # exits could not be filled on the live API path: every candidate
            # arrived with `exit_ip=None`, so the quota was satisfied by zero
            # and the cap it was meant to express never fired.  They come from
            # the row's own payload, which is the only place a measurement of
            # them exists; an address never measured stays `None` and the pool
            # then reports `quota_unknown` instead of guessing.
            anonymity = payload.get('anonymity') if isinstance(payload.get('anonymity'), dict) else {}
            geo = payload.get('geo') if isinstance(payload.get('geo'), dict) else {}
            exit_ip = anonymity.get('exit_ip') or payload.get('exit_ip') or None
            country = payload.get('country') or geo.get('country') or None
            asn = geo.get('asn')
            try:
                asn = int(asn) if asn is not None else None
            except (TypeError, ValueError):
                asn = None
            offered.append(pools_module.Candidate(
                endpoint_id=endpoint_id, canonical=canonical,
                collection_id=spec.collection_id, allowed=allowed,
                admission_reason=(None if allowed or kind == pools_module.SOURCE_RESERVE
                                  else (pools_module.REASON_TIME_MISSING if not measured
                                        else pools_module.REASON_DENIED)),
                checked_at=checked_at, valid_until=valid_until,
                protocol=proxytool_proxy(canonical),
                country=str(country).strip().upper() or None if country else None,
                asn=asn, exit_ip=str(exit_ip).strip() or None if exit_ip else None,
                origin_domain=pools_module.DOMAIN_OWN))
        return offered

    return source


def proxytool_proxy(canonical):
    from .proxytool import proxy_protocol
    try:
        return proxy_protocol(str(canonical))
    except Exception:  # a malformed address is unknown, never an exception here
        return ''


def pools_state_for(action, status):
    """The pool state after ``start``/``pause``; the module owns the vocabulary.

    Built with `dataclasses.replace`, not by naming every field: `PoolStatus` grew
    a dozen counters (deficit_reasons, budget_spent, recheck_due, source_errors, …)
    and the hand-written constructor call stopped listing them, so both
    `POST /v1/pools/{id}/start` and `.../pause` answered 500 with
    `missing 12 required positional arguments`.  `replace` carries every field the
    module adds next without a second edit here.
    """
    from dataclasses import replace
    from . import pools as pools_module
    if action == 'start':
        return replace(status, state=pools_module.STATE_EMPTY)
    return replace(status, state=status.state, ready_for_clients=False)


_job_dict = api_job_reads._job_dict
_event_dict = api_job_reads._event_dict
apiv1_stream = api_job_reads.apiv1_stream


def _item_dict(item):
    return item.to_json() if hasattr(item, 'to_json') else dict(item)


def _schedule_dict(spec):
    return {'id': spec.id, 'name': spec.name or spec.id, 'revision': spec.revision,
            'kind': spec.kind, 'action': spec.effective_action, 'enabled': spec.enabled,
            'interval_minutes': spec.interval_minutes, 'timezone': spec.timezone,
            'pool_id': spec.pool_id, 'collection_id': spec.collection_id,
            'windows': [window.to_dict() for window in spec.windows],
            'quiet_hours': [window.to_dict() for window in spec.quiet_hours],
            'budgets': spec.budgets.to_dict() if hasattr(spec.budgets, 'to_dict') else {},
            'dst_policy': getattr(spec, 'dst_policy', None),
            'catch_up': getattr(spec, 'catch_up', None)}


def _profile_dict(record):
    return record.as_dict() if hasattr(record, 'as_dict') else {
        'id': getattr(record, 'id', None), 'name': getattr(record, 'name', None),
        'revision': getattr(record, 'revision', None)}


def _pool_dict(spec):
    if hasattr(spec, 'as_dict'):
        return spec.as_dict()
    if hasattr(spec, '__dict__'):
        return {k: v for k, v in vars(spec).items()}
    return dict(spec)


def _status_dict(status):
    if hasattr(status, 'as_dict'):
        return status.as_dict()
    return {k: v for k, v in vars(status).items()}


def _member_dict(member):
    """One pool member as JSON; the module's own shape, never a guessed one."""
    if hasattr(member, 'as_dict'):
        return member.as_dict()
    if hasattr(member, '__dict__'):
        return dict(vars(member))
    return dict(member)


#: The API says "own" and "public" in the user's words; the schema stores the
#: kinds of the contract.  An unknown kind is an error, never a silent default.
COLLECTION_KINDS = {'own': 'private', 'private': 'private',
                    'public': 'public', 'legacy': 'public'}


def spec_of(body, base=None):
    """The profile document out of a request body.

    The route declares the fields of a profile in the flat shape the user edits
    (targets, rule, k, attempts); the store takes the structured spec. Updates
    retain fields that the caller did not change.
    """
    body = dict(body or {})
    body.pop('name', None)
    body.pop('revision', None)
    for field in ('max_age_seconds', 'connect_timeout_s', 'timeout_s', 'max_bytes', 'parent_id'):
        if body.get(field) is not None:
            raise apiv1.field_error(field, 'this option is not supported by named profiles')
        body.pop(field, None)
    rule = body.pop('rule', None)
    k = body.pop('k', None)
    spec = base.as_dict() if base is not None else {}
    spec.pop('version', None)
    spec.update({name: value for name, value in body.items() if value is not None})
    if base is not None and rule is None and k is None:
        return spec
    # The route speaks the service-set vocabulary (all/any/at_least_k) and the
    # store speaks the optional-target rule (none/all/any/at_least).  "all"
    # over an empty optional set is not a weaker rule, it is an impossible one,
    # so it is carried as "none" there; the required targets combine through
    # their own ``min_success``.
    optional = [item for item in (spec.get('targets') or [])
                if isinstance(item, dict) and item.get('kind') == 'optional']
    mode = {'at_least_k': 'at_least'}.get(rule, rule) or (
        base.optional_rule.mode if base is not None else 'all')
    if mode != 'none' and not optional:
        mode = 'none'
    spec['optional_rule'] = {'mode': mode, 'k': int(k if k is not None else (
        base.optional_rule.k if base is not None else 1))}
    return spec


def schema_public_collection():
    from . import db as schema
    return schema.PUBLIC_COLLECTION_ID


def collection_kind(value):
    text = str(value or 'own').strip().lower()
    if text not in COLLECTION_KINDS:
        raise apiv1.field_error('kind', tr('public или own', 'public or own'))
    return COLLECTION_KINDS[text]


#: The routes that really decide whether a collection may hold private addresses.
#: ``allow_private_endpoints`` reaches ``importer.DEFAULT_POLICY``, is recorded in
#: the audit log and is the choice the CLI spells ``--allow-private-endpoints``.
PRIVATE_ENDPOINTS_FIELD = 'allow_private_endpoints'


#: The keys of one F21 cohort, in the order ``Workbench.source_cohort`` takes
#: them.  Read from the engine so a rename there cannot leave this building a
#: different window than the one the function documents.
COHORT_KEYS = ('start', 'end', 'profile_id', 'profile_revision', 'collection_id',
               'min_success', 'label')


def _pool_watch_asked(call):
    """Whether ``start`` was asked to keep the pool filled.

    The default is yes: F14 asks for a pool that *maintains* its size, and a
    loop that a client has to switch on separately is a pool that quietly stops
    being maintained.  ``watch: false`` is the honest way to fill a pool once
    and leave it there.
    """
    body = call.body or {}
    return body.get('watch', True) is not False


def call_budget(call):
    """``budget.max_requests`` as the number ``pools.refill`` counts.

    The route body carries an object because a budget has more than one field
    in other routes; ``pools.refill``'s ``budget`` is a single count of state
    changes, and handing it the object raised ``TypeError`` -- which the
    service layer reported as an unavailable service rather than as a bad
    parameter.  A budget that was asked for is applied, not ignored.
    """
    budget = (call.body or {}).get('budget')
    if not isinstance(budget, dict):
        return None
    limit = budget.get('max_requests')
    if limit is None:
        return None
    return max(0, int(limit))


def _compare_source_ids(call):
    """The publisher ids of a comparison, as the body stated them."""
    body = call.body or {}
    raw = body.get('sources') or []
    if isinstance(raw, str):
        raw = [raw]
    wanted = tuple(dict.fromkeys(str(item).strip() for item in raw if str(item).strip()))
    if not wanted:
        raise apiv1.field_error(
            'sources', tr('нужен хотя бы один источник для сравнения',
                          'at least one source is needed for a comparison'))
    return wanted


_GATEWAY_CONFIG_LOCK = threading.Lock()


def _require_compare_scope(call):
    """Every collection a comparison names must be inside the key's scope.

    The comparison routes take ``collection_id`` at the top level, inside
    ``cohort`` and inside each of ``cohorts``; none of them was checked, so a
    key limited to one collection could read the numbers of any other.  A
    scoped key that names no collection would compare across all of them, so
    it has to name one of its own.
    """
    allowed = _scope_values(call.principal, 'collections')
    if allowed is None:
        return
    body = call.body or {}
    cohorts = [item for item in body.get('cohorts') or () if isinstance(item, dict)]
    named = [body.get('collection_id'), (body.get('cohort') or {}).get('collection_id')]
    named += [item.get('collection_id') for item in cohorts]
    named = [str(value) for value in named if value]
    if not named or (not body.get('collection_id')
                     and any(not item.get('collection_id') for item in cohorts)):
        raise apiv1.field_error(
            'collection_id', tr('ключ ограничен коллекциями: укажите одну из них',
                                'the key is limited to collections: name one of them'))
    for value in named:
        apiv1.require_scope(call.principal, 'collection', value)


def _refuse_unsupported_allow_private(body):
    """Refuse a collection-level ``allow_private`` instead of dropping it.

    ``allow_private`` was declared on ``POST /v1/collections`` and
    ``PATCH /v1/collections/{id}`` while the ``collections`` table has no such
    column .  The handlers read ``name``
    and ``kind``, ignored the flag and answered 200, so a client that sent
    ``{"name": "priv", "kind": "own", "allow_private": true}`` was told the
    collection was created and then kept sending private addresses to an import
    that refuses them.  F07 says a parameter is never ignored silently, and
    the cheaper of the two honest answers is a refusal that names the field
    that does work.

    Implementing the flag for real is not a matter of adding a column: the
    policy has to reach every path that writes a member -- ``members``,
    ``imports``, ``merge`` and ``replace`` -- and each of them is a different
    writer.  A flag that is stored but not consulted is the same silent lie
    with a longer fuse, so the field stays refused until the schema and the
    membership writers can honour it together.
    """
    if not isinstance(body, dict) or 'allow_private' not in body:
        return
    value = body.get('allow_private')
    if value is None or value is False:
        # The schema's own default: nothing was asked for, so nothing is
        # refused.  Only an affirmative request can be the wrong promise.
        return
    raise apiv1.field_error(
        'allow_private',
        tr('у коллекции нет такого поля: `collections` хранит только имя и вид, '
           'а приватные адреса разрешаются импорту',
           'a collection has no such column: `collections` stores only a name '
           'and a kind, and private addresses are decided at import time'),
        action=tr(f'передайте `{PRIVATE_ENDPOINTS_FIELD}: true` в '
                  f'`POST /v1/collections/{{id}}/imports` или '
                  f'`POST /v1/collections/{{id}}/imports/preview`',
                  f'send `{PRIVATE_ENDPOINTS_FIELD}: true` to '
                  f'`POST /v1/collections/{{id}}/imports` or '
                  f'`POST /v1/collections/{{id}}/imports/preview` instead'))


#: The kinds a key's resource scope is expressed in (the shared contract: a key is
#: limited to named `collection_id` and `pool_id`).  Every other kind is filtered
#: by the collection the object belongs to, never by a scope list that cannot exist.
SCOPE_KINDS = ('collections', 'pools')


def _collection_of(item, field='collection_id'):
    """The collection an object belongs to, read from the row or from its scope."""
    value = item.get(field)
    if isinstance(value, str) and value:
        return value
    scope = item.get('scope')
    if isinstance(scope, dict):
        value = scope.get('collection_id')
        if isinstance(value, str) and value:
            return value
    return None


def _scope_values(principal, kind):
    """The resource scope of a principal, or ``None`` when it is unrestricted.

    An empty list means "everything these permissions already allow" -- the
    documented meaning of an unset scope -- so only a non-empty list narrows
    anything.  A missing object and a forbidden one answer alike, so a caller
    cannot probe for the existence of a scope it may not see.

    A kind the scope is not expressed in -- a job, a schedule, a profile, a source
    -- answers with the *collections*, because that is the only thing such an object
    can be inside.  Returning ``None`` there used to read as "this key is
    unrestricted": the principal carries no ``jobs`` attribute, so a key scoped to
    one collection received every other collection's object list.  The same
    rule withholds the shared configuration a scoped key has no claim to: a source
    row carries the provider URL verbatim, credential included.
    """
    if kind not in SCOPE_KINDS:
        kind = 'collections'
    scope = getattr(principal, 'resource_scope', None) or {}
    values = scope.get(kind) if isinstance(scope, dict) else None
    if values is None:
        values = getattr(principal, kind, None)
    if not values:
        return None
    return set(values)


def _schema_rows(conn, table):
    if conn is None:
        return []
    try:
        return conn.execute(f'SELECT * FROM {table}').fetchall()
    except sqlite3.Error:
        return []


def _close(conn):
    if conn is not None:
        try:
            conn.close()
        except sqlite3.Error:
            pass


#: How long a lease lives when the caller did not say.  The route declares
#: ``ttl_s`` as required, so this only covers a body that reached the service
#: without one (a direct internal call); the API layer answers such a body with
#: its own validation error before it gets here.
DEFAULT_LEASE_TTL_S = 300

#: What the caller may report about a lease it gives back.
LEASE_STATES = ('returned', 'lost', 'consumed')


class Reservations:
    """Live leases over the members of a pool: a promise about capacity.

    A lease takes its addresses *out* of the pool for the life of the lease.
    Before this registry the three reservation routes answered from the
    published snapshot and read nothing they were given: ``lease_id``,
    ``ttl_s`` and ``state`` were dropped, so two acquires of one pool handed out
    the same addresses and a made-up ``lease_id`` renewed and released a lease
    that never existed (F29, acceptance 5).

    Ownership is per key: a lease belongs to the key that took it, and renewing
    or releasing someone else's answers like a lease that does not exist, so a
    key cannot learn that another key is holding anything.  An expired lease is
    free again on the next call -- the TTL is the whole expiry policy, checked
    lazily rather than by a sweeper, so a lease can never be stranded by a
    process that stopped.

    The registry lives in the service, which is the process that hands the
    addresses out.  A restart forgets it, so two servers on one database would
    still both lease.
    """

    def __init__(self, clock=None):
        self._clock = clock or time.time
        self._lock = threading.RLock()
        self._leases = {}
        self._by_pool = {}

    def now(self):
        return float(self._clock())

    def acquire(self, pool_id, key_id, candidates, count, ttl_s):
        """Free the addresses nobody holds.  Returns (lease, retry_after_s)."""
        now = self.now()
        limit = max(1, int(count or 1))
        with self._lock:
            self._expire(now)
            held = self._by_pool.get(pool_id) or {}
            taken = {proxy for record in held.values() for proxy in record['proxies']}
            free = [row for row in candidates if row.get('proxy') not in taken][:limit]
            if not free:
                soonest = min((record['expires_at'] for record in held.values()), default=None)
                return None, (max(0.0, soonest - now) if soonest is not None else None)
            lease_id = 'lease-' + random_source.token_hex(8)
            record = {
                'lease_id': lease_id, 'pool_id': pool_id, 'key_id': key_id,
                'proxies': [row.get('proxy') for row in free], 'rows': free,
                'acquired_at': now, 'expires_at': now + max(1, int(ttl_s or 0)),
                'state': 'active', 'renewed_at': None, 'released_at': None,
            }
            self._leases[lease_id] = record
            self._by_pool.setdefault(pool_id, {})[lease_id] = record
            return record, None

    def renew(self, lease_id, pool_id, key_id, ttl_s):
        record = self._owned(lease_id, pool_id, key_id)
        now = self.now()
        with self._lock:
            self._expire(now)
            if record['lease_id'] not in self._leases:
                raise _no_lease(lease_id, pool_id)
            record['expires_at'] = now + max(1, int(ttl_s or 0))
            record['renewed_at'] = now
        return dict(record)

    def release(self, lease_id, pool_id, key_id, state='returned'):
        if state not in LEASE_STATES:
            raise apiv1.field_error('state', ', '.join(LEASE_STATES))
        record = self._owned(lease_id, pool_id, key_id)
        with self._lock:
            self._expire(self.now())
            if record['lease_id'] not in self._leases:
                raise _no_lease(lease_id, pool_id)
            self._drop(lease_id)
        record = dict(record)
        record['state'] = state
        record['released_at'] = self.now()
        return record

    def held(self, pool_id=None):
        """The live leases, for a status answer and for tests."""
        with self._lock:
            self._expire(self.now())
            records = list(self._leases.values()) if pool_id is None else \
                list((self._by_pool.get(pool_id) or {}).values())
            return [dict(record) for record in records]

    def forget(self, key_id=None):
        """Drop the leases of one key (or of every key)."""
        with self._lock:
            for lease_id in [lease_id for lease_id, record in self._leases.items()
                             if key_id is None or record['key_id'] == key_id]:
                self._drop(lease_id)

    def _owned(self, lease_id, pool_id, key_id):
        with self._lock:
            self._expire(self.now())
            record = self._leases.get(lease_id)
        # A foreign lease and a lease that never existed answer alike.
        if record is None or record['pool_id'] != pool_id or record['key_id'] != key_id:
            raise _no_lease(lease_id, pool_id)
        return record

    def _expire(self, now):
        for lease_id in [lease_id for lease_id, record in self._leases.items()
                         if record['expires_at'] <= now]:
            record = self._leases[lease_id]
            record['state'] = 'expired'
            self._drop(lease_id)

    def _drop(self, lease_id):
        record = self._leases.pop(lease_id, None)
        if record is None:
            return None
        holders = self._by_pool.get(record['pool_id'])
        if holders is not None:
            holders.pop(lease_id, None)
            if not holders:
                self._by_pool.pop(record['pool_id'], None)
        return record


def _no_lease(lease_id, pool_id):
    return apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                          details={'lease_id': lease_id, 'pool_id': pool_id},
                          action=tr('аренды нет, она истекла или принадлежит другому ключу',
                                     'the lease is gone: it expired or belongs to another key'))


def _lease_body(lease, action, available=None):
    """One lease, as the three reservation routes answer it."""
    now = time.time()
    body = {'action': action, 'lease_id': lease['lease_id'], 'pool_id': lease['pool_id'],
            'key_id': lease['key_id'], 'state': lease['state'],
            'granted': len(lease['proxies']),
            'acquired_at': lease['acquired_at'], 'expires_at': lease['expires_at'],
            'ttl_s': round(max(0.0, lease['expires_at'] - now), 3),
            'items': [dict(row) for row in lease['rows']]}
    if lease.get('renewed_at') is not None:
        body['renewed_at'] = lease['renewed_at']
    if lease.get('released_at') is not None:
        body['released_at'] = lease['released_at']
    if available is not None:
        body['available'] = available
    return body


def _caller_key_id(call):
    principal = getattr(call, 'principal', None)
    return getattr(principal, 'key_id', None) or 'anonymous'


class LegacyKeyStore(apiv1.KeyStore):
    """The ``--api-token`` secret as a read-only principal, and nothing more.

    It is deliberately *not* registered as an API key: it keeps exactly the
    permissions it had in 2.x (``read.*``), it is never upgraded to admin, and
    the pipeline marks every use as a deprecated compatibility path.
    """

    REQUIRED = apiv1.KeyStore.REQUIRED

    def __init__(self, token, manager=None, manager_store=None):
        self.token = token
        self.manager = manager
        self.store = manager_store or (apiv1.ApiKeyStore(manager) if manager is not None else None)

    def verify(self, secret):
        if self.token and hmac.compare_digest(str(secret).encode(), str(self.token).encode()):
            return apiv1.Principal(key_id='legacy-read-token', kind='legacy',
                                   permissions=frozenset(apiv1.LEGACY_READ_PERMISSIONS))
        if self.store is not None:
            return self.store.verify(secret)
        return None

    def _delegate(self, name, *args, **kwargs):
        if self.store is None:
            raise apiv1.ApiError('E_AUTH_PERMISSION', status=403,
                                 details={'reason': 'no key manager is attached'},
                                 action=tr('выдайте ключ через локальный bootstrap',
                                           'issue a key through the local bootstrap'))
        return getattr(self.store, name)(*args, **kwargs)

    def list_keys(self, principal, limit=None, **kwargs):
        return self._delegate('list_keys', principal, limit, **kwargs)

    def get_key(self, principal, key_id):
        return self._delegate('get_key', principal, key_id)

    def create_key(self, principal, spec):
        return self._delegate('create_key', principal, spec)

    def update_key(self, principal, key_id, patch):
        return self._delegate('update_key', principal, key_id, patch)

    def rotate_key(self, principal, key_id, grace_s=0.0, **kwargs):
        return self._delegate('rotate_key', principal, key_id, grace_s, **kwargs)

    def revoke_key(self, principal, key_id, **kwargs):
        return self._delegate('revoke_key', principal, key_id, **kwargs)

    def disable_key(self, principal, key_id, **kwargs):
        return self._delegate('disable_key', principal, key_id, **kwargs)

    def enable_key(self, principal, key_id, **kwargs):
        return self._delegate('enable_key', principal, key_id, **kwargs)

    def delete_key(self, principal, key_id, **kwargs):
        return self._delegate('delete_key', principal, key_id)

    def read_audit(self, principal, **filters):
        return self._delegate('read_audit', principal, **filters)

    def audit(self, record):
        if self.store is not None:
            return self.store.audit(record)
        return None


def key_manager(data, db_path=None):
    """The ``apikeys`` manager on the workbench database, or ``None``.

    A database that does not exist yet is created through the one migrator, so a
    fresh installation can still be given its first administrator key: refusing
    here would leave the user with no way into ``/v1`` at all.
    """
    from . import proxytool as engine
    path = Path(db_path) if db_path else Path(data) / 'proxies.sqlite3'
    conn = None
    try:
        conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        if not path.is_file() or not _is_migrated(conn):
            conn.close()
            engine.open_db(path).close()
            conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
            conn.row_factory = sqlite3.Row
        apikeys.ensure_schema(conn)
        return apikeys.ApiKeyManager(conn)
    except (sqlite3.Error, OSError, apikeys.ApiKeyError, ValueError):
        if conn is not None:
            conn.close()
        return None


def _is_migrated(conn):
    """Whether the file already carries this program's schema."""
    from . import db as schema
    try:
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        application = conn.execute('PRAGMA application_id').fetchone()[0]
    except sqlite3.Error:
        return False
    return version == schema.SCHEMA_VERSION and application == schema.APPLICATION_ID


def make_control_api(data, host='127.0.0.1', port=V1_DEFAULT_PORT, token=None,
                     execute_jobs=False, **options):
    """The versioned control API on its own port, next to the legacy reader."""
    manager = key_manager(data)
    service = WorkbenchService(data)
    keys = LegacyKeyStore(token, manager)
    try:
        server = apiv1.make_server(service=service, keys=keys, host=host, port=port, **options)
    except BaseException:
        if manager is not None:
            manager.conn.close()
        raise
    server = _with_key_manager(server, manager, service)
    return _with_job_runner(server, data) if execute_jobs else server


#: A bind on every interface.  The address itself is never what a client dials.
WILDCARD_HOSTS = ('0.0.0.0', '::', '')


def accepted_host_names(host):
    """The ``Host`` names ``/v1`` answers for a server bound to ``host``.

    A loopback bind is reached as ``localhost`` as often as by its number, and
    a network bind (``serve --host 0.0.0.0 --api-token ...``) is reached by the
    machine's own name and addresses -- before this, the wildcard bind only
    accepted ``Host: 0.0.0.0``, which no client sends.  Every other name is
    still refused, which is what keeps DNS rebinding out.  Nothing here
    resolves a name: the addresses come from the local routing table.
    """
    names = [str(host or '').strip('[]'), *apiv1.LOOPBACK_HOSTS]
    if not is_loopback(str(host or '')):
        import socket
        try:
            hostname = socket.gethostname().strip().rstrip('.')
        except OSError:
            hostname = ''
        if hostname:
            short = hostname.split('.')[0]
            names += [hostname, short, short + '.local']
        if str(host or '').strip('[]') in WILDCARD_HOSTS:
            from .local_network import route_addresses
            names += list(route_addresses())
    return tuple(dict.fromkeys(name.lower() for name in names
                               if name and name not in WILDCARD_HOSTS))


def make_api_server(data, host='127.0.0.1', port=DEFAULT_PORT, token=None, v1=True,
                    execute_jobs=False):
    """The 2.x read-only server, with ``/v1`` served from the same socket.

    Both prefixes are answered by the same handler so a client never has to
    guess which port carries the control API, and the legacy token is accepted
    for the compatibility paths only -- it is refused on ``/v1`` with
    ``E_AUTH_PERMISSION`` naming the key manager, exactly as the acceptance
    test for a legacy token requires.
    """
    if not is_loopback(host) and not token:
        raise ValueError(tr(f'API на {host} доступно из сети: задайте токен через --api-token или {TOKEN_ENV}.',
                            f'the API on {host} is reachable from the network: set a token with --api-token or {TOKEN_ENV}'))
    exports = Exports(Path(data) / 'exports')
    manager = key_manager(data)
    service = WorkbenchService(data, exports=exports, key_store=manager)
    # ``port=0`` means "any free port"; the config wants the real number, and a
    # loopback bind needs no host allow-list beyond itself.
    # A loopback bind is reached as ``localhost`` as often as by its number;
    # naming only the bind address made ``http://localhost:8765/v1/...`` answer
    # ``E_AUTH_ORIGIN`` while the legacy paths on the same socket answered it.
    control = apiv1.ApiV1(service, LegacyKeyStore(token, manager),
                          apiv1.ApiConfig(host=host, allowed_hosts=accepted_host_names(host),
                                          allowed_bind_hosts=(host,),
                                          allow_remote_bind=bool(token)))

    class Handler(BaseHTTPRequestHandler):
        server_version = f'{PRODUCT_NAME}/{PRODUCT_VERSION}'
        sys_version = ''

        def log_message(self, *args):
            pass

        def send(self, status, body, content_type='application/json; charset=utf-8', headers=()):
            data = body if isinstance(body, bytes) else body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(data)

        def send_json(self, status, value, headers=()):
            self.send(status, json.dumps(value, ensure_ascii=False, indent=1) + '\n', headers=headers)

        def authorized(self, query):
            """The legacy token check, plus the deprecation notice for ``?token=``."""
            if not token:
                return True, ()
            supplied = self.headers.get('Authorization', '').removeprefix('Bearer ').strip()
            query_token = (parse_qs(query).get('token') or [''])[-1]
            notice = ()
            if not supplied and query_token:
                supplied = query_token
                notice = (('Deprecation', 'true'),
                          ('Warning', '299 - "a token in the query string is deprecated; '
                                      'send Authorization: Bearer instead"'))
            return hmac.compare_digest(supplied.encode(), token.encode()), notice

        def trusted_host(self):
            # Blocks DNS rebinding when the API is only meant for this computer.
            if token or not is_loopback(host):
                return True
            name = self.headers.get('Host', '').rsplit(':', 1)[0].strip('[]').lower()
            return is_loopback(name)

        def do_HEAD(self):
            self.do_GET()

        def do_POST(self):
            self.do_GET()

        def do_PATCH(self):
            self.do_GET()

        def do_DELETE(self):
            self.do_GET()

        def do_PUT(self):
            self.do_GET()

        def do_OPTIONS(self):
            self.do_GET()

        def discard_legacy_body(self):
            """Consume bounded request bytes before a legacy refusal closes TCP.

            Closing a Windows socket with unread data can reset it before the
            client receives the intended HTTP response.
            """
            try:
                length = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                return False
            if length < 0 or length > control.config.max_body_bytes:
                return False
            if not length:
                return True
            timeout = self.connection.gettimeout()
            try:
                self.connection.settimeout(2.0)
                return len(self.rfile.read(length)) == length
            except OSError:
                return False
            finally:
                self.connection.settimeout(timeout)

        def _control(self):
            url = urlsplit(self.path)
            try:
                length = max(0, int(self.headers.get('Content-Length') or 0))
            except ValueError:
                # A malformed length used to raise out of the handler and drop
                # the connection with no answer at all.
                self.close_connection = True
                return self.send_json(400, {'error': {
                    'code': 'E_VALIDATION_SCHEMA',
                    'message': 'the Content-Length header is not a number'}})
            capped = min(length, control.config.max_body_bytes + 1)
            if capped and (blocked := control.blocked_upload(self)):
                self.close_connection = True
                return self.send(blocked.status, blocked.body, blocked.content_type, tuple(blocked.headers))
            body = self.rfile.read(capped) if capped else b''
            if length > capped:
                self.close_connection = True
            response = control.handle(apiv1.Request(
                method=self.command, path=url.path, query=url.query,
                headers=dict(self.headers.items()), body=body,
                client_host=self.client_address[0],
                wait_cancelled=lambda delay: self.server.wait_cancelled(self.connection, delay)))
            if response.stream is None:
                return self.send(response.status, response.body, response.content_type,
                                 tuple(response.headers))
            # An event stream has no length known in advance.  It used to be
            # sent with ``Content-Length: 0`` and its frames written as ``str``,
            # so the client read an empty body and the thread died on the
            # first frame.  This handler speaks HTTP/1.0: the body is the
            # frames, and the end of the stream is the end of the connection.
            self.close_connection = True
            self.send_response(response.status)
            self.send_header('Content-Type', response.content_type)
            self.send_header('X-Content-Type-Options', 'nosniff')
            for name, value in response.headers:
                self.send_header(name, value)
            if not any(name.lower() == 'cache-control' for name, _ in response.headers):
                self.send_header('Cache-Control', 'no-store')
            self.send_header('Connection', 'close')
            self.end_headers()
            if self.command == 'HEAD':
                response.stream.close()
                return
            try:
                for frame in response.stream:
                    self.wfile.write(frame.encode('utf-8') if isinstance(frame, str) else frame)
                    self.wfile.flush()
            except OSError:
                pass  # the subscriber went away
            finally:
                response.stream.close()

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path.startswith(apiv1.API_PREFIX):
                return self._control()
            if not self.trusted_host():
                return self.send_json(403, {'error': 'host not allowed'})
            peer = self.client_address[0]
            with control.auth_backoff.verification(peer):
                retry = control.auth_backoff.retry_after(peer)
                if not retry:
                    allowed, notice = self.authorized(url.query)
                    if not allowed:
                        control.auth_backoff.failed(peer)
            if retry:
                self.close_connection = True
                return self.send_json(429, {'error': 'too many failed sign-in attempts'},
                                      headers=(('Retry-After', str(retry)),))
            if not allowed:
                return self.send_json(401, {'error': 'missing or wrong token'}, headers=notice)
            if self.command not in ('GET', 'HEAD'):
                # Every legacy path is a read.  Only the source paths used to
                # say so; ``POST /proxies`` or ``DELETE /status`` answered 200
                # with the data, as if the method had meant something.
                self.discard_legacy_body()
                return self.send_json(405, {'error': 'read-only endpoint'},
                                      headers=(('Allow', 'GET, HEAD'), *notice))
            if url.path == '/source-sets' or url.path == '/sources' or url.path.startswith('/sources/'):
                from . import source_management
                source_id = url.path.removeprefix('/sources/') if url.path.startswith('/sources/') else None
                if source_id is not None and (not source_id or '/' in source_id):
                    return self.send_json(404, {'error': 'source not found'})
                db = service.connection()
                try:
                    catalog = proxytool.sources_catalog(data)
                    settings = service._catalog_settings()
                    if url.path == '/source-sets':
                        body = {'sets': source_management.sets_view(catalog, settings)}
                    else:
                        runtime = source_management.runtime_snapshot(
                            db, now=service.clock(), source_ids=[source_id] if source_id else None)
                        body = (source_management.detail_view(
                            catalog, settings, source_id, runtime, db=db, now=service.clock()) if source_id else
                            source_management.build_view(catalog, settings, runtime, query=url.query,
                                                         db=db, now=service.clock()))
                    if body is None:
                        return self.send_json(404, {'error': 'source not found'})
                    return self.send_json(200, body, headers=notice)
                except (ValueError, OSError) as exc:
                    return self.send_json(400, {'error': str(exc)})
                finally:
                    _close(db)
            view, now = exports._timed_view()
            rows, status = view.fresh, view.status
            if url.path in ('/', '/status'):
                return self.send_json(200, _status_body(status, len(rows)), headers=notice)
            if url.path not in ('/proxies', '/random', '/pac', '/clash', '/singbox'):
                return self.send_json(404, {'error': 'not found', 'endpoints': ENDPOINTS})
            try:
                query = parse_query(url.query)
            except ValueError as exc:
                return self.send_json(400, {'error': str(exc)})
            # The reader has already decided freshness for this instant.
            # Never include non-admitted rows in client configurations.
            if query['freshness'] not in ('fresh', 'all'):
                selected = ()
            else:
                selected = view.by_country(rows, query['countries'])
                if (query['protocol'] != 'all' or query['max_latency'] or query['min_mbps']
                        or query['hosting'] or query['anonymity'] != 'any'):
                    selected = select(selected, dict(query, countries=(), freshness='all'),
                                      limit=query['limit'] if url.path == '/proxies' else None)
            if url.path == '/pac':
                return self.send(200, formats.pac(row['proxy'] for row in selected),
                                 'application/x-ns-proxy-autoconfig', notice)
            if url.path == '/clash':
                return self.send(200, formats.clash(selected), 'text/yaml; charset=utf-8', notice)
            if url.path == '/singbox':
                return self.send(200, formats.singbox(selected), 'application/json; charset=utf-8', notice)
            if url.path == '/random':
                selected = random.sample(selected, min(len(selected), query['limit'] or 1))
            elif query['limit']:
                selected = selected[:query['limit']]
            if url.path == '/random' and not selected:
                return self.send_json(404, {'error': 'no proxy matches these filters', 'available': len(rows)})
            if query['format'] == 'txt':
                return self.send(200, ''.join(row['proxy'] + '\n' for row in selected),
                                 'text/plain; charset=utf-8', notice)
            if query['format'] == 'hostport':
                return self.send(200, ''.join(f"{row['proxy'].partition('://')[2]}\n" for row in selected),
                                 'text/plain; charset=utf-8', notice)
            body = {'count': len(selected), 'generated_at': status.get('generated_at'),
                    'generation': status.get('generation'), 'state': status.get('state'),
                    'state_detail': status.get('state_detail'),
                    'valid_until': status.get('valid_until'), 'expires_at': status.get('expires_at'),
                    'stale': status.get('stale', False), 'proxies': [_copy_result(row, now) for row in selected]}
            return self.send_json(200, body, headers=notice)

    try:
        server = apiv1.ControlHTTPServer((host, port), Handler)
    except BaseException:
        if manager is not None:
            manager.conn.close()
        raise
    server.daemon_threads = True
    server.control_api = control
    server.exports = exports
    server.workbench_service = service
    server = _with_key_manager(server, manager, service)
    return _with_job_runner(server, data) if execute_jobs else server


def _with_key_manager(server, manager, service):
    """Release the server-owned SQLite connections on every close path."""
    service._reuse_stream_reader = True
    original_close = server.server_close
    closed = False

    def server_close():
        nonlocal closed
        try:
            return original_close()
        finally:
            if not closed:
                closed = True
                service._close_stream_reader()
                service._progress_version.close()
                if manager is not None:
                    manager.conn.close()

    server.server_close = server_close
    return server


def _with_job_runner(server, data):
    """Tie queue execution to a real server lifecycle, not test construction."""
    from . import jobrunner
    worker = jobrunner.runner_for(data)
    original_serve = server.serve_forever
    original_close = server.server_close
    state = {'started': False}

    def stop_worker():
        if state['started']:
            state['started'] = False
            worker.stop()

    def serve_forever(*args, **kwargs):
        if not state['started']:
            worker.start()
            state['started'] = True
        try:
            return original_serve(*args, **kwargs)
        finally:
            stop_worker()

    def server_close():
        stop_worker()
        return original_close()

    server.serve_forever = serve_forever
    server.server_close = server_close
    server.job_runner = worker
    return server


def _status_body(status, available):
    """The legacy ``/status`` shape, extended with what the contract requires."""
    body = {
        'service': PRODUCT_NAME, 'version': PRODUCT_VERSION, 'available': available,
        'schema_version': status.get('schema_version'), 'generation': status.get('generation'),
        'profile': status.get('profile'), 'state': status.get('state'),
        'state_detail': status.get('state_detail'),
        'stop_reason': status.get('stop_reason'), 'scope': status.get('scope'),
        'scope_digest': status.get('scope_digest'),
        'collection_id': status.get('collection_id'),
        'profile_revision': status.get('profile_revision'),
        'network_id': status.get('network_id'),
        'scope_candidates': status.get('scope_candidates'), 'checked': status.get('checked'),
        'pending': status.get('pending'), 'passed': status.get('passed'),
        'query': status.get('query'), 'quick': status.get('quick'),
        'candidates': status.get('candidates'), 'generated_at': status.get('generated_at'),
        'max_age_seconds': status.get('max_age_seconds'),
        'valid_until': status.get('valid_until'), 'expires_at': status.get('expires_at'),
        'stale': status.get('stale', False), 'complete': status.get('complete'),
        'sort': status.get('sort'), 'reputation': status.get('reputation'),
        'reader_state': status.get('reader_state'),
        'reader_detail': status.get('reader_detail'),
        'anonymity': status.get('anonymity'), 'source_quality': status.get('source_quality'),
        'source_health_basis': status.get('source_health_basis'),
        'breakdown': status.get('breakdown'),
        'selection_requested': status.get('selection_requested', 0),
        'selection_exported': status.get('selection_exported', 0),
        'selection_missing': status.get('selection_missing', []),
        'targets': status.get('targets', []), 'endpoints': ENDPOINTS,
    }
    return body
