"""Local HTTP API: the legacy read-only endpoints and the versioned ``/v1``.

Two surfaces share one process and one snapshot reader:

* the 2.x read-only endpoints (``/proxies``, ``/random``, ``/status``, ``/pac``,
  ``/clash``, ``/singbox``) with the ``--api-token`` / ``PROXY_WORKBENCH_API_TOKEN``
  compatibility path, and
* the versioned control API under ``/v1`` (:mod:`proxy_workbench.web.api.v1`).

Both read the same published generation through :class:`Exports`, so the three
interfaces -- CLI, GUI and API -- cannot drift into different row sets: the
selection, the freshness decision and the error codes all come from
:mod:`proxy_workbench.base.admission` and :mod:`proxy_workbench.proxies.export.service`.

The legacy token keeps exactly the rights it has always had (``read.*`` and
nothing else).  It is not registered as a key and gains no admin or private
permission when it meets the new API; it travels as an explicit *compatibility
path* and says so in a ``Warning`` header.
"""
from __future__ import annotations

import copy
import heapq
import json
import secrets as random_source
import sqlite3
import threading
import time
from itertools import compress, islice as islice
from operator import and_ as and_, itemgetter
from pathlib import Path
from urllib.parse import parse_qs as parse_qs, urlsplit as urlsplit

# Keep the original module paths for scripts and the desktop client.
# Runtime hooks such as sort_rows and cache limits are resolved at call time.
from . import job_reads as api_job_reads, pools as api_pools, stability as api_stability
from .ranked_chunks import RankedChunks, same_scope
from .page_rows import (
    _MAX_MASKS_PER_COLUMN as _MAX_MASKS_PER_COLUMN,
    _AgeBound as _AgeBound,
    _AgePrefix as _AgePrefix,
    _LatencyBound as _LatencyBound,
    _MaskedRows as _MaskedRows,
    _ThresholdMask as _ThresholdMask,
    _age_cutoff as _age_cutoff,
)
from .collections import (
    CollectionOperationsMixin,
    COLLECTION_KINDS as COLLECTION_KINDS,
    PRIVATE_ENDPOINTS_FIELD as PRIVATE_ENDPOINTS_FIELD,
    _close as _close,
    _endpoint_values as _endpoint_values,
    _refuse_unsupported_allow_private as _refuse_unsupported_allow_private,
    _schema_rows as _schema_rows,
    collection_kind as collection_kind,
    schema_public_collection as schema_public_collection,
)
from .checks import CheckOperationsMixin, collection_check_queue
from .export_view import _ExportView, _ScopeMasks as _ScopeMasks, _SCOPE_FIELDS as _SCOPE_FIELDS
from .gateway import GatewayOperationsMixin, _GATEWAY_CONFIG_LOCK as _GATEWAY_CONFIG_LOCK
from .jobs import JobOperationsMixin, _job_visible as _job_visible
from .profiles import ProfileOperationsMixin, _profile_dict as _profile_dict, spec_of as spec_of
from .results import ResultOperationsMixin
from .service import (
    SCOPE_KINDS,
    API_CODE_ALIASES as API_CODE_ALIASES,
    _MODULE_ERRORS,
    _ModuleErrors as _ModuleErrors,
    _api_code,
    _collection_of,
    _error_status,
    _module_errors as _module_errors,
    _require_compare_scope,
    _scope_values,
    is_loopback,
)
from .artifacts import (
    ArtifactOperationsMixin,
    ARTIFACT_CONTENT_TYPES as ARTIFACT_CONTENT_TYPES,
    EXPORT_FORMAT_FILES as EXPORT_FORMAT_FILES,
    _artifact_content_type as _artifact_content_type,
    _artifact_is_secret as _artifact_is_secret,
)
from .legacy import (
    ENDPOINTS,
    WILDCARD_HOSTS as WILDCARD_HOSTS,
    LegacyKeyStore,
    _status_body as _status_body,
    accepted_host_names,
    legacy_handler as _legacy_handler,
)
from .query import (
    FORMATS,
    FRESHNESS_MODES,
    MAX_LIMIT as MAX_LIMIT,
    TRUE_VALUES as TRUE_VALUES,
    _DEFAULT_SORT_KEYS as _DEFAULT_SORT_KEYS,
    _NUMERIC_OR_NONE,
    _NUMERIC_TYPES,
    _SORT_FIELDS as _SORT_FIELDS,
    _SORT_KEYS as _SORT_KEYS,
    _STR_TYPES as _STR_TYPES,
    _flag as _flag,
    _number,
    _numeric_column as _numeric_column,
    _numeric_values as _numeric_values,
    _quality_ordered as _quality_ordered,
    _sort_order as _sort_order,
    country_criterion_of as country_criterion_of,
    country_matches as country_matches,
    country_selected as country_selected,
    parse_query as parse_query,
    policy_of as policy_of,
    select as select,
    sort_rows as sort_rows,
)
from .reservations import (
    ReservationOperationsMixin,
    Reservations,
    DEFAULT_LEASE_TTL_S as DEFAULT_LEASE_TTL_S,
    LEASE_STATES as LEASE_STATES,
    _caller_key_id as _caller_key_id,
    _lease_body as _lease_body,
    _no_lease as _no_lease,
)
from .pools import PoolOperationsMixin
from .schedules import ScheduleOperationsMixin
from .sources import (
    SourceOperationsMixin,
    COHORT_KEYS as COHORT_KEYS,
    SOURCE_FORMAT_ALIASES as SOURCE_FORMAT_ALIASES,
    SOURCE_SETTINGS as SOURCE_SETTINGS,
    _compare_source_ids as _compare_source_ids,
    read_source_settings as read_source_settings,
    require_named_collections as require_named_collections,
    write_source_settings as write_source_settings,
)
from . import keys as apikeys, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.base.i18n import tr
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.checks.engine import (PROTOCOLS, SORTS,
                                                   export_manifest as proxytool_export_manifest, proxy_protocol as proxy_protocol,
                                                   reputation_status, row_history, PUBLIC_ACCESS as PUBLIC_ACCESS)

# Additional historical imports exposed by this module.
import dataclasses as dataclasses
import hmac as hmac
import ipaddress as ipaddress
import random as random
from contextlib import contextmanager as contextmanager
from http.server import BaseHTTPRequestHandler as BaseHTTPRequestHandler
from array import array as array
from bisect import bisect_right as bisect_right
import math as math
import os as os
from proxy_workbench.proxies.checks import anonymity as anonymity
from proxy_workbench.base.local_network import LocalHTTPServer as LocalHTTPServer
from .result_index import ResultIndex as ResultIndex
from proxy_workbench.proxies.export import formats as formats
from proxy_workbench.proxies.checks.geography import geoip as geoip

proxytool_export_file = proxytool.export_file  # Backward-compatible import path.

DEFAULT_PORT = 8765
V1_DEFAULT_PORT = 8766
TOKEN_ENV = 'PROXY_WORKBENCH_API_TOKEN'

# Keep the existing module names for consumers of the public job vocabulary.
_CHECK_STOP_REASONS = api_job_reads._CHECK_STOP_REASONS
_SEARCH_STOP_REASONS = api_job_reads._SEARCH_STOP_REASONS


# Share the few supported protocol names across rows without interning
# arbitrary strings from the ranking.
_PUBLIC_PROTOCOLS = {name: name for name in proxytool.PROTOCOLS}

# A copy reserves all output slots in their wire order. Only immutable
# defaults belong here. In particular every row gets its own source list.
_PUBLIC_ROW = dict(
    proxy=None, endpoint_id=None, protocol=None, host=None, port=None,
    country=None, anonymity=None, exit_ip=None, exit_country=None, asn=None,
    provider=None, hosting=None, latency_ms=None, mbps=None, jitter_ms=None,
    source_keys=None, reliability=None, uptime=None, checks=None, score=None,
    checked_at=None, valid_until=None, collection_id=None, profile_id=None, profile_revision=None,
    age_seconds=None, admission_reason=None, time_state=None, max_age_seconds=None,
    ttl_backfilled=False, freshness='unknown', reputation_status='unknown', reputation_sources='',
)


def public_row(row, now=None, *, _timing=None):
    """Stable, compact record of one exported proxy.

    The age, the admission reason and the freshness view come from the one
    admission contract (:mod:`proxy_workbench.base.admission`), not from a second
    calculation here: a consumer that recomputed freshness locally would
    disagree with the engine as soon as the clock or the policy moved.
    """
    timing = time_state_of(row, now) if _timing is None else _timing
    proxy = row['proxy']
    scheme, _, address = proxy.partition('://')
    host, _, port = address.rpartition(':')
    history = row.get('history') or row_history(row)
    source_keys = row.get('source_keys')
    if not source_keys:
        source_keys = []
    elif type(source_keys) is list:
        source_keys = source_keys.copy()
    elif isinstance(source_keys, str):
        source_keys = [source_keys]
    elif isinstance(source_keys, (list, tuple, set)):
        source_keys = list(source_keys)
    else:
        source_keys = []
    collection = row.get('collection_id')
    result = _PUBLIC_ROW.copy()
    result['proxy'] = proxy
    # The stable id of the address.  A path segment cannot carry a full
    # address (`ID_PATTERN` has no `/`), so this is what `/v1/results/{id}`
    # and `/v1/results/{id}/observations` are addressed by; without it those
    # two declared operations could never find anything.
    result['endpoint_id'] = row.get('endpoint_id')
    result['protocol'] = proxytool.PROTOCOL_ALIASES.get(scheme, _PUBLIC_PROTOCOLS.get(scheme, scheme))
    result['host'] = host.strip('[]')
    result['port'] = int(port)
    # A legacy publication can still contain a proxy flagged by the certificate check.
    if row.get('cert_check') == 'forged' or row.get('cert_warning') == 'TLS_CERT_FORGED':
        result['cert_check'] = 'forged'
    result['country'] = row.get('country') or None
    if anonymity_info := row.get('anonymity'):
        result['anonymity'] = anonymity_info.get('level')
    result['exit_ip'] = row.get('exit_ip') or None
    result['exit_country'] = row.get('exit_country') or None
    result['asn'] = row.get('asn') or None
    result['provider'] = row.get('provider') or None
    result['hosting'] = row.get('hosting')
    result['latency_ms'] = row.get('latency_ms')
    if speed := row.get('speed'):
        result['mbps'] = speed.get('mbps')
    result['jitter_ms'] = row.get('jitter_ms')
    result['source_keys'] = source_keys
    result['reliability'] = row.get('reliability')
    checks = history['checks']
    result['checks'] = checks
    if checks:
        passes = history['passes']
        # A complete run has exact uptime. Preserve normal division and
        # rounding for mixed types and partial histories.
        if type(checks) is int and type(passes) is int and passes == checks:
            result['uptime'] = 1.0
        else:
            result['uptime'] = round(passes / checks, 4)
    result['score'] = row.get('score')
    result['checked_at'] = row.get('checked_at')
    result['valid_until'] = row.get('valid_until')
    # Legacy ranked files can contain arbitrarily shaped JSON. Only
    # a string can identify a collection or match a restricted key.
    result['collection_id'] = collection if isinstance(collection, str) else None
    result['profile_id'] = row.get('profile_id')
    result['profile_revision'] = row.get('profile_revision')
    result['age_seconds'] = timing['age']
    result['admission_reason'] = row.get('admission_reason')
    # One decision about the clock, taken now, for both fields: a row must
    # not report one time state and the freshness of another.
    result['time_state'] = TIME_STATE_CODES.get(timing['state'])
    # A legacy row that carries no recorded lifetime is read with a one-time
    # backfill, and the fact that it was backfilled is visible here.  Without
    # these two the API showed a fresh row with no way to tell it apart from
    # one whose lifetime was really measured.
    result['max_age_seconds'] = row.get('max_age_seconds') or READ_POLICY.max_age_seconds
    result['ttl_backfilled'] = bool(timing.get('ttl_backfilled'))
    result['freshness'] = FRESHNESS_BY_STATE.get(timing['state'], 'unknown')
    verdict = row.get('reputation')
    if verdict is not None:
        result['reputation_status'] = reputation_status(row)
        dnsbl = verdict.get('dnsbl') if isinstance(verdict, dict) else None
        if isinstance(dnsbl, list) and dnsbl:
            result['reputation_sources'] = ','.join(
                item.get('zone', '') for item in dnsbl
                if isinstance(item, dict) and item.get('status') == 'listed')
    return result


#: The policy a reader applies when a snapshot does not declare one.
READ_POLICY = core.Policy(max_age_seconds=core.DEFAULT_MAX_AGE_SECONDS,
                          allow_missing_identity=True)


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

# At most one mixed-freshness order, up to 1 MiB of row references.
_MAX_HISTORY_ROWS = 131_072

# Two double columns for just the last combined selection, up to 2 MiB.
_MAX_MEASUREMENT_ROWS = 131_072

# One double column of checked_at timestamps for the last selected order, up to 1 MiB.
_MAX_CHECKED_AT_ROWS = 131_072

# Temporary columns are useful only for medium-size and large snapshots.
_MAX_SORT_ROWS = 131_072
# One 32-bit permutation (up to 1 MiB) for the latest broad numeric query.
_MAX_BROAD_ROWS = 262_144
_MAX_COUNTRY_ALIASES = 512

# Only repeated large three-bound queries justify sorting timestamps.
_MIN_RANK_ROWS = 4096
_MAX_SCOPE_GROUPS = 64

#: A pointer whose timestamps are this recent is read again on every request.
#: Two seconds covers the coarsest common file-system clock (FAT).
POINTER_SETTLE_SECONDS = 2.0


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
        self._verified_ranking = None
        self._block_index = {}
        self._failed_member = None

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

    def _refuse_export(self, key, error):
        view = self._refuse(key, error.code)
        name = error.context.get('name')
        # A companion can be restored without touching the pointer, ranking
        # or status. Remember just the culprit while the view is unavailable.
        if (error.code == 'E_STATE_SNAPSHOT_MANIFEST' and isinstance(name, str)
                and name and name not in ('.', '..', 'ranked.json', 'status.json')
                and name.isprintable() and Path(name).name == name):
            member = self.directory / 'generations' / key[0] / name
            self._failed_member = member, _member_stamp(member)
        return view

    def _discard_rows(self):
        self.key = None
        self._verified_ranking = None
        self._block_index = {}
        self._failed_member = None
        self._cached = None
        self._deadlines = []
        self._eligible = bytearray()
        self.visible = None
        self.rows = []

    def _clear(self, key=None, detail=None):
        self._discard_rows()
        self.key = key
        self.revision += 1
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

    def _republished(self, pointer, key):
        """Only identical verified rankings can share a projection across publications."""
        cached = self._cached
        known = self._verified_ranking
        if not known or not pointer or not cached or key[0] == self.key[0]:
            return False
        # Comparing the pointer is a cheap way of declining the fast path.
        # Positive evidence must come from the files inside the new generation.
        if _ranking_digest(pointer.get('manifest')) != known:
            return False
        updated = exportsvc.verify_republication(self.directory, key[0], known)
        if updated is None:
            return False
        status = updated.as_dict()
        # Stability candidates depend on the scope as well as the bytes. A
        # different scope needs the full private fields from the original rows.
        if not same_scope(self.status, status):
            return False
        now = time.time()
        if not cached.since <= now < cached.until:
            return False
        # No indexes, cursors, history, status or authorization cached on the
        # previous view follow the rows. Public ages are computed at delivery.
        response = dict(status)
        _apply_set_state(response, cached.fresh, cached.rows, now=now)
        response.update(reader_state='ok', reader_detail=None, available=len(cached.fresh))
        current = _ExportView(cached.rows, cached.fresh, response, now, cached.until)
        current.stability_candidates = cached.stability_candidates
        self.visible = key, self.visible[1]
        self.key, self.status, self._cached = key, status, current
        self.revision += 1
        return True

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

            if self._failed_member and key == self.key:
                member, seen = self._failed_member
                if _member_stamp(member) != seen:
                    self._discard_rows()
            if key != self.key:
                if generation and self._verified_ranking:
                    try:
                        if self._republished(manifest, key):
                            return self._cached
                    except exportsvc.ExportError as exc:
                        return self._refuse_export(key, exc)
                    except (OSError, ValueError, TypeError, RecursionError):
                        return self._refuse(key, 'E_STATE_NO_SNAPSHOT')
                # The old generation cannot be served again, even if the
                # reload fails. Drop its indexes before decoding the next one.
                # Readers already serializing a page own their pinned view.
                chunks = None
                if generation and not self.generation:
                    prior = bool(self._block_index and self._verified_ranking and self._cached)
                    chunks = RankedChunks(self._block_index, self.rows.copy() if prior else (),
                                          self.status, self._cached.stability_candidates if prior else b'')
                self._discard_rows()
                if generation:
                    try:
                        snapshot = exportsvc.load_snapshot(self.directory, generation=generation,
                                                           verify=True, include_samples=False, _chunks=chunks)
                        # Keep just one private list. Replacing an entry below
                        # can then release the original row immediately.
                        records = list(snapshot.rows)
                        status = snapshot.status.as_dict()
                        if (not self.generation and snapshot.kind == 'published' and not snapshot.status.legacy
                                and status.get('generation') and not any('generation' in row for row in records)):
                            self._verified_ranking = _ranking_digest(snapshot.manifest)
                            if self._verified_ranking:
                                self._block_index = chunks.index
                        del snapshot
                    except exportsvc.ExportError as exc:
                        return self._refuse_export(key, exc)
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
                    self._refresh_time(time.time(), records, chunks=chunks)
                except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                    return self._refuse(key, 'E_STATE_SNAPSHOT_SCHEMA')
            now = time.time()
            cached = self._cached
            if cached is not None and cached.since <= now < cached.until:
                return cached
            if self.reader_state == 'broken':
                return self._refuse(key, self.detail)
            return self._refresh_time(now)

    def _refresh_time(self, now, records=None, *, chunks=None):
        """Rebuild on a different generation or clock rollback, otherwise visit due rows only."""
        old = self._cached
        rebuild = old is None or now < old.since
        reused = None
        if records is not None:
            # The public projection drops network and access identity.
            # Record eligibility while the original rows are still available.
            scope = dict(self.status, reader_state=self.reader_state)
            if chunks is None:
                candidates = api_stability.candidates(records, scope)
            else:
                candidates, reused = chunks.projection(records, scope)
            rows = records
        else:
            rows = self.rows.copy()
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
        # A scan can stamp a whole batch at once. Reuse core's answer only
        # within this pass, with exactly the same clock inputs. In particular
        # True and 1 compare equal but have different meanings to core.
        last_checked = last_expires = None
        for index in indices:
            row = rows[index]
            checked = row.get('checked_at')
            expires = row.get('valid_until')
            # Keep two scalars instead of allocating a pair per measurement.
            if type(checked) not in _NUMERIC_TYPES or type(expires) not in _NUMERIC_OR_NONE:
                timing = time_state_of(row, now)
                last_checked = None
            elif checked != last_checked or expires != last_expires:
                timing = time_state_of(row, now)
                last_checked, last_expires = checked, expires
            state = timing['state']
            if records is not None and (reused is None or not reused[index]):
                rows[index] = public_row(row, now, _timing=timing)
            else:
                freshness = FRESHNESS_BY_STATE.get(state, 'unknown')
                code = TIME_STATE_CODES.get(state)
                if row['freshness'] != freshness or row['time_state'] != code:
                    # An earlier reader may still be serializing its page.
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
        if records is not None:
            current.stability_candidates = candidates
        elif old is not None:
            current.stability_candidates = old.stability_candidates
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


def _ranking_digest(manifest):
    entry = manifest.get('ranked.json') if isinstance(manifest, dict) else None
    return entry.get('sha256') if isinstance(entry, dict) else None


def _manifest_digest(pointer):
    """One identity for a published generation: the checksums it advertises."""
    import hashlib
    manifest = (pointer or {}).get('manifest')
    if not isinstance(manifest, dict) or not manifest:
        return None
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode('utf-8')).hexdigest()


def _member_stamp(path):
    try:
        info = path.lstat()
    except (OSError, ValueError):
        return None
    return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns, info.st_size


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


# ---------------------------------------------------------------------------
# The service layer /v1 is built on
# ---------------------------------------------------------------------------


class WorkbenchService(
    CollectionOperationsMixin,
    SourceOperationsMixin,
    PoolOperationsMixin,
    ScheduleOperationsMixin,
    ProfileOperationsMixin,
    CheckOperationsMixin,
    JobOperationsMixin,
    ResultOperationsMixin,
    ArtifactOperationsMixin,
    GatewayOperationsMixin,
    ReservationOperationsMixin,
    apiv1.Service,
):
    """The engine behind ``/v1``: one read of the pinned generation, one scope.

    Every operation that answers "which rows exist" goes through the same
    :class:`Exports` reader and the same admission policy the CLI and the GUI
    use.  An operation that is not wired raises ``NotImplementedError``, which
    ``apiv1`` turns into an honest ``E_SERVICE_UNAVAILABLE`` naming the
    operation -- never a fabricated empty answer.
    """

    REQUIRED = apiv1.Service.REQUIRED
    _require_compare_scope = staticmethod(_require_compare_scope)
    _scope_values = staticmethod(_scope_values)
    _collection_check_queue = staticmethod(collection_check_queue)

    def __init__(self, data, exports=None, key_store=None, db_path=None, clock=None):
        self.data = Path(data)
        self.exports = exports or Exports(self.data / 'exports')
        self.db_path = Path(db_path) if db_path else self.data / 'proxies.sqlite3'
        self.keys = key_store
        self.clock = clock or time.time
        self._lock = threading.RLock()
        self.started = self.clock()
        self._private_find_plans = {}
        self._input_review_key = random_source.token_bytes(32)
        self._outage_approval_key = random_source.token_bytes(32)
        self._match_tags = {}
        self._pending_matches = {}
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
        self._check_pool_collection(operation, call)
        return handler(call)

    def _check_pool_collection(self, operation, call):
        """A key limited to collections reaches only the pools of those collections.

        The route checks the pool list of a key.  The collection of the pool was
        looked at only in the finished answer: a change of a foreign pool
        answered 404 and was made all the same, and a lease handed its
        addresses out.
        """
        collections = _scope_values(getattr(call, 'principal', None), 'collections')
        if collections is None:
            return
        pool_id = (call.params.get('id') if operation.startswith('pools.')
                   else (call.body or {}).get('pool_id'))
        if not pool_id:
            return
        conn = self.connection()
        try:
            row = conn.execute('SELECT collection_id FROM pools WHERE id=?',
                               (str(pool_id),)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        if row is not None and row[0] not in collections:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': str(pool_id)})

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
        from proxy_workbench.proxies.checks import engine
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

    # -- resource scope -----------------------------------------------------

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

    def workbench(self):
        """The engine's own service object, opened on the API's database."""
        from proxy_workbench.proxies.checks import engine
        return engine.Workbench(self.data, db_path=self.db_path, clock=self.clock)

    def _with_workbench(self, action):
        """Run one action against the engine and translate its refusals.

        A module exception never reaches the client: it becomes the stable
        ``E_*`` code the CLI prints, so one refusal reads the same in a terminal
        and in a JSON body.
        """
        from proxy_workbench.proxies.checks import engine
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


def _hhmm(value):
    """``HH:MM`` as local wall-clock minutes; the schedule module owns the bounds."""
    text = str(value).strip()
    hours, _, minutes = text.partition(':')
    if not hours.isdigit() or not minutes.isdigit():
        raise ValueError(f'ожидается ЧЧ:ММ, получено {text!r}')
    return int(hours) * 60 + int(minutes)


def schema_endpoint_id(conn, canonical):
    """The endpoint id of a canonical address, creating the row if needed."""
    from proxy_workbench.base.storage import db as schema
    return schema.upsert_endpoint(conn, canonical)


# Keep the existing import paths for the CLI, GUI, and job runner.
pool_candidate_source = api_pools.pool_candidate_source
pools_state_for = api_pools.pools_state_for
proxytool_proxy = api_pools.proxytool_proxy
call_budget = api_pools.call_budget
_pool_watch_asked = api_pools._pool_watch_asked
_pool_dict = api_pools._pool_dict
_status_dict = api_pools._status_dict
_member_dict = api_pools._member_dict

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


def key_manager(data, db_path=None):
    """The ``apikeys`` manager on the workbench database, or ``None``.

    A database that does not exist yet is created through the one migrator, so a
    fresh installation can still be given its first administrator key: refusing
    here would leave the user with no way into ``/v1`` at all.
    """
    from proxy_workbench.proxies.checks import engine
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
    from proxy_workbench.base.storage import db as schema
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
    return _with_job_runner(server, data, service) if execute_jobs else server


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
    Handler = _legacy_handler(data, host, token, service, exports, control)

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
    return _with_job_runner(server, data, service) if execute_jobs else server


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


def _with_job_runner(server, data, service):
    """Tie queue execution to a real server lifecycle, not test construction."""
    from proxy_workbench.proxies.jobs import runner as jobrunner
    worker = jobrunner.runner_for(data)
    original_serve = server.serve_forever
    original_close = server.server_close
    state = {'started': False}

    def stop_worker():
        if state['started']:
            state['started'] = False
            service._job_runner = None
            worker.stop()

    def serve_forever(*args, **kwargs):
        if not state['started']:
            worker.start()
            service._job_runner = worker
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
