#!/usr/bin/env python3
"""Loopback-only browser interface; no external server or frontend dependencies."""
from __future__ import annotations

import argparse
import base64
import re
import copy
import asyncio
import dataclasses
import gzip
import hashlib
import hmac
import json
import math
import os
import threading
import time
from array import array
from bisect import bisect_right
from contextlib import closing, contextmanager, nullcontext, suppress
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
from urllib.parse import parse_qs, quote, urlsplit
import webbrowser
import weakref

import httpx

from .branding import (PRODUCT_ID, PRODUCT_NAME, PRODUCT_VERSION, REQUEST_PROFILES,
                        SOURCE_CATALOG_URL, SOURCES_URL)
from . import proxytool as core
from .maintenance import clear_runtime, exclusive_lock
from .reputation import normalize_zones
from . import anonymity
from . import annotation_transfer
from . import bulk_marks
from . import check_plan
from . import http_outcomes
from . import network_facts
from . import mark_scope
from .local_network import LocalHTTPServer
from . import api
from . import apikeys
from . import core as admission
from . import exportsvc
from . import gateway
from . import gateway_recovery, gui_rechecks
from .i18n import tr, utf8_output, state_detail_text
from . import paths
from . import personal
from . import desktop_updates
from . import geoip
from . import importer
from . import import_history
from . import quality
from . import gui_live
from . import selection_collection
from . import target_health
from . import source_catalog
from . import source_management
from . import db as schema
from . import diagnostic_read
from . import servicecatalog

def _source_id_flag(payload, flag):
    """A source id and an explicit boolean beside it.

    The flag has to be stated and has to be a boolean.  A pause request that
    omits it used to be read as "pause", and one that sent the string ``"yes"``
    was read as "pause" too: a typo silently switched a source off and the
    answer said it had been asked to.  Both are now refused, and refusal is the
    only honest answer to a request that does not say which way it means.
    """
    payload = payload or {}
    source_id = payload.get('id')
    if not isinstance(source_id, str) or not source_id:
        raise ValueError('Укажите источник.')
    value = payload.get(flag, _MISSING)
    if value is _MISSING:
        raise ValueError(f'Укажите, что делать с источником: {flag}=true или {flag}=false.')
    if not isinstance(value, bool):
        raise ValueError(f'{flag}: ожидается true или false.')
    return source_id, value


class _Missing:
    __slots__ = ()

    def __repr__(self):
        return '<missing>'


_MISSING = _Missing()
# A temporary page locator must never collide with a stored JSON field.
_DETAIL_ROW = object()


def _source_id(payload):
    payload = payload or {}
    source_id = payload.get('id')
    if not isinstance(source_id, str) or not source_id:
        raise ValueError('Укажите источник.')
    return source_id


#: The five support statuses F13 asks of a catalog record.  `support_status`
#: computes them; the names are repeated here only so the filter can reject a
#: typo instead of quietly returning an empty list.
SUPPORT_STATUSES = ('supported', 'needs-auth', 'needs-adapter', 'unsupported', 'experimental')


def _known_source(catalog, settings, source_id):
    if source_catalog.source_by_id(catalog, source_id) is not None:
        return True
    selection = settings.get('source_selection') or {}
    return any(item.get('id') == source_id for item in selection.get('custom_sources', []) if isinstance(item, dict))


def dataclass_as_dict(value):
    """Any frozen dataclass of another module, as the JSON a page can read."""
    if value is None:
        return None
    for name in ('as_dict', 'to_dict'):
        method = getattr(value, name, None)
        if callable(method):
            with suppress(TypeError):
                return method()
    if dataclasses.is_dataclass(value):
        return dataclasses.asdict(value)
    return {key: item for key, item in vars(value).items() if not key.startswith('_')}


def jobs_state_names():
    """The job and item state vocabularies, so a button knows what is legal."""
    from . import jobs as jobs_module
    return dict(job=list(jobs_module.JOB_STATES), item=list(jobs_module.ITEM_STATES),
                terminal=sorted(jobs_module.TERMINAL_JOB_STATES),
                active=sorted(jobs_module.ACTIVE_JOB_STATES))

ROOT = paths.PACKAGE
MAX_BODY = 32 * 1024 * 1024
MAX_SELECTION = 1000
# A bulk action over "all matching" runs on the server: the browser sends the
# filter, not the rows, so a 100k-row scope never has to reach the page.
MAX_BULK_SELECTION = 200_000
MAX_BULK_COPY = 50_000
MAX_INDEXED_RESULTS = 200_000
MAX_INDEXED_ADDRESS_CHARS = 16 * 1024 * 1024
# The result table loads one page at a time.  50 keeps the existing density of
# the user's table; the ceiling exists so a request cannot ask for everything.
PAGE_SIZE = 50
PAGE_SIZE_MAX = 200
MAX_DEFERRED_RECHECKS = PAGE_SIZE
# A quick row test is diagnostic.  It gets its own whole-call deadline so one
# click cannot run for minutes.
QUICK_TEST_DEADLINE_S = 45.0
QUICK_TEST_TIMEOUT_CAP_S = 10.0
QUICK_TEST_MAX_BYTES = 1024 * 1024
# Sidecar files of the interface: user-authored, never touched by the worker.
ANNOTATIONS_FILE = 'gui-annotations.json'
VIEWS_FILE = 'gui-views.json'
VIEWS_KIND = 'proxy-workbench-saved-views'
INVALID_VIEWS_FILE = 'Некорректный файл представлений.'
VIEW_FILTERS = frozenset({'sort', 'view', 'min_success', 'min_anonymity', 'protocol', 'quick', 'filter_chip', 'mark', 'tag',
                          'network_type', 'stable_only',
                          'max_latency', 'q', 'country', 'country_basis', 'country_unknown', 'hosting', 'collection'})
HISTORY_FILE = 'gui-history.json'
HISTORY_LIMIT = 50
EVENTS_FILE = 'gui-events.jsonl'
EVENT_RETENTION = 2000
# The user's own service sets.  A pinned set is a snapshot of definitions
# the catalog published once: later catalog updates must not change it silently,
# so the pin lives beside the user's other documents, not in the worker runtime.
SERVICE_SETS_FILE = 'gui-service-sets.json'
SERVICE_SET_LIMIT = 64
SERVICE_SET_PAGE = 200
# One paste into a personal list is bounded: the interface never reads a file
# the size of a public source dump on behalf of a membership edit.
MAX_COLLECTION_MEMBERS = 20_000
# The scope exclusions live in `db.candidate_scope_exclusion` (migration 18).
# The file below is only where a build from before that migration kept them, and
# `App.import_scope_sidecar` moves its contents across once; nothing reads it
# after that.
SCOPE_EXCLUSIONS_FILE = 'gui-scope-exclusions.json'
SCOPE_EXCLUSION_LIMIT = 20_000
#: The country criterion the table applies.  These are the values the
#: CLI already accepts in ``--country-basis`` / ``--country-unknown``; the page
#: takes them in the query so a link to a scoped table can be shared.
COUNTRY_BASES = ('endpoint', 'exit', 'either')
COUNTRY_UNKNOWNS = ('exclude', 'include_unverified', 'require_measurement')
#: How many publishers one comparison may name.  The overlap matrix is
#: quadratic, so a page that let a whole catalog through would answer a
#: question nobody asked with a request that never finishes.
SOURCE_COMPARE_LIMIT = 24
# The gateway binding the user chose on the gateway page.  A user document for
# the same reason: it names a pool and a profile, it does not run anything.
GATEWAY_CONFIG_FILE = 'gui-gateway.json'
# When a schedule became active.  `schedules` (migration 7) has no
# `activated_at` column and `SqliteScheduleStore` cannot persist one, so the
# interface keeps the instant it created the schedule here; the next run is
# still computed by `scheduler.Scheduler.plan`, not by this file.
SCHEDULES_FILE = 'gui-schedules.json'
# One preview is kept in memory so the commit button acts on exactly the plan
# that was shown.  A few plans, not all of them: the list is a menu of pending
# imports, not a cache of every file the user ever opened.
IMPORT_PLANS = 6
# Bulk actions that change stored state can be undone; a scan cannot.
RECOVERABLE_OPS = frozenset({'tag', 'untag', 'note', 'favorite', 'unfavorite', 'exclude', 'include', 'denylist'})
BULK_OPS = frozenset({'recheck', 'export', 'copy', 'tag', 'untag', 'note', 'favorite',
                      'unfavorite', 'exclude', 'include', 'denylist'})
BULK_SCOPES = frozenset({'page', 'selected', 'all_matching'})
_INVALID_MARKS = 'Проверьте выборку и параметры пометок.'
_MARKS_CHANGED = 'Пометки или выборка изменились. Повторите предпросмотр.'
RESULT_VIEWS = ('fresh', 'stale', 'failed', 'rejected', 'unknown', 'all')
# A policy rejection is separate from a failed measurement.
FRESHNESS_FRESH = 'fresh'
FRESHNESS_STALE = 'stale'
FRESHNESS_FAILED = 'failed'
FRESHNESS_UNKNOWN = 'unknown'
FRESHNESS_REJECTED = 'rejected'
# Compact is the default column set of the user's table (defect: F19).
COMPACT_COLUMNS = ('check', 'num', 'proxy', 'score', 'latency', 'success', 'cleanliness', 'country', 'actions')
ALL_COLUMNS = ('check', 'num', 'proxy', 'score', 'latency', 'jitter', 'speed', 'success', 'uptime',
               'cleanliness', 'anonymity', 'country', 'provider', 'network_type', 'age', 'actions')
DOWNLOAD_CHUNK = 65536


def read_json(path, fallback):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return fallback


#: F21 lives on the sources page, and the page is the user's file.  Rather than
#: editing ``ui/index.html`` -- which belongs to the design, not to a feature --
#: the section is added while the page is served, through the same substitution
#: the token already goes through.  The markup below uses the classes the page
#: already uses, so it looks like the rest of the screen rather than like a
#: widget dropped on it, and the anchor is the one closing tag of the sources
#: page: a page that is rearranged does not get the section rather than getting
#: a broken one.
SOURCE_COMPARE_ANCHOR = '</tbody>\n          </table>\n        </div>\n      </section>\n    </section>'
SOURCE_COMPARE_SECTION = SOURCE_COMPARE_ANCHOR.rsplit(
    '\n    </section>', 1)[0] + '\n' + (
    '''      <section class="card" id="source-compare-card">
        <div class="card-title">
          <div class="geo-title-wrap">
            <span class="code-editor-badge">COMPARE</span>
            <h2>Сравнение источников</h2>
          </div>
          <div class="catalog-head-meta">
            <span id="source-compare-status" class="badge subtle">Нет измерений</span>
          </div>
        </div>
        <p class="hint">Сравнение идёт по тому, что уже измерено: доля прошедших, пересечение
          наборов, уникальный вклад и цена одного пригодного адреса. Сеть при этом не трогается.
          Два источника с одинаковым набором адресов — это один издатель, посчитанный дважды.</p>

        <div class="field-grid">
          <label>
            <span>Идентификаторы источников</span>
            <input id="source-compare-input" spellcheck="false" placeholder="cur-41, cur-43, new-043">
          </label>
          <label>
            <span>Порог приёмки</span>
            <input id="source-compare-min" spellcheck="false" placeholder="0.667">
          </label>
          <label>
            <span>Окон для выживания</span>
            <input id="source-compare-windows" type="number" min="0" max="64" value="0">
          </label>
          <label></label>
          <button type="button" class="button primary chip" id="source-compare-run">Сравнить</button>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Источник</th>
                <th>Состояние</th>
                <th>Отдал</th>
                <th>Измерено</th>
                <th>Прошло</th>
                <th>Неизвестно</th>
                <th>Пригодно</th>
                <th>Доля</th>
                <th>Доверительный интервал</th>
                <th>Своих адресов</th>
                <th>Семейство</th>
              </tr>
            </thead>
            <tbody id="source-compare-rows">
              <tr><td colspan="11" class="empty">Укажите источники и нажмите «Сравнить».</td></tr>
            </tbody>
          </table>
        </div>
        <div id="source-compare-detail"></div>
      </section>
    </section>''')


def inject_source_compare(html):
    """Add the F21 section to the sources page, once, in the page's own style."""
    if SOURCE_COMPARE_ANCHOR not in html or 'id="source-compare-card"' in html:
        return html
    return html.replace(SOURCE_COMPARE_ANCHOR, SOURCE_COMPARE_SECTION, 1)


SOURCE_COMPARE_MARKER = '<script src="/source-compare.js" defer></script>'


def append_source_compare_script(html):
    """Load comparison controls after the shared API client."""
    if SOURCE_COMPARE_MARKER in html or 'id="source-compare-card"' not in html:
        return html
    if '</body>' in html:
        return html.replace('</body>', SOURCE_COMPARE_MARKER + '\n</body>', 1)
    return html + SOURCE_COMPARE_MARKER


def public_source(value, *, keyed=True):
    if not isinstance(value, str):
        return ''
    parts = value.strip().split(None, 1)
    if len(parts) == 2 and parts[0] in core.SOURCE_KINDS:
        label = parts[0] + ' ' + core.public_url(parts[1])
    else:
        label = core.public_url(value)
    # Paths and query strings are intentionally hidden, but a host-only label
    # is ambiguous for several GitHub/raw mirrors.  A short stable digest lets
    # users identify the exact configured entry without exposing credentials.
    return label + ' [' + core.source_key(value)[:8] + ']' if keyed else label


RESULT_ORDERS = {
    # Re-sorted in Python by the recommended score; SQL only gives a stable start.
    'recommended': "json_extract(payload,'$.score') DESC, proxy",
    'quality': "json_extract(payload,'$.score') DESC, json_extract(payload,'$.latency_ms'), proxy",
    'speed': "json_extract(payload,'$.latency_ms'), json_extract(payload,'$.reliability') DESC, proxy",
    'stability': "json_extract(payload,'$.jitter_ms'), json_extract(payload,'$.latency_ms'), proxy",
    'uptime': "1.0*json_extract(payload,'$.history.passes')/json_extract(payload,'$.history.checks') DESC, "
              "json_extract(payload,'$.history.checks') DESC, json_extract(payload,'$.score') DESC, proxy",
    'bandwidth': "json_extract(payload,'$.speed.mbps') IS NULL, json_extract(payload,'$.speed.mbps') DESC, "
                 "json_extract(payload,'$.score') DESC, proxy",
}
# A source needs this many checked proxies before "no working ones" is trusted.
PRUNE_MIN_CHECKED = 20
# The UI translates the scanner's log itself, so the scanner always writes Russian here.
CHILD_ENV = dict(os.environ, PROXY_WORKBENCH_LANG='ru', PYTHONUNBUFFERED='1', PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
DOWNLOADS = ('proxies.txt', 'ranked.csv', 'ranked.json', *core.PROTOCOL_EXPORTS.values(), 'hostport.txt', 'proxychains.txt',
             'proxy.pac', 'clash.yaml', 'singbox.json')
# An empty/stale generation may still be inspected as plain text, but a
# ready-made client configuration must not be presented as usable.
EMPTY_SAFE_DOWNLOADS = {'proxies.txt', 'ranked.csv', 'ranked.json', *core.PROTOCOL_EXPORTS.values(),
                        'hostport.txt', 'proxychains.txt'}


def public_sources(values, *, keyed=True):
    return [public_source(value, keyed=keyed) for value in values] if isinstance(values, list) else []


class Sidecar:
    """One small JSON document the interface owns: tags, views, undo history.

    These are user documents, not worker state, so they never join the runtime
    files of the scanner and are never rewritten by a check.
    """

    def __init__(self, path, fallback=None):
        self.path = Path(path)
        self.fallback = {} if fallback is None else fallback
        self.lock = threading.RLock()

    def read(self):
        with self.lock:
            return read_json(self.path, copy.deepcopy(self.fallback))

    def write(self, payload):
        with self.lock:
            core.atomic(self.path, json.dumps(payload, ensure_ascii=False))
        return payload


def digest_of(*parts):
    """Stable identity of a result scope, used to refuse a stale selection."""
    raw = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]


def _measurement_float(text):
    # A valid JSON exponent can exceed the range of a double. As with other
    # missing metrics, keep the measurement and leave this field unavailable.
    number = float(text)
    return number if math.isfinite(number) else None


def _measurement_int(text):
    # A browser cannot represent a number beyond the finite double range.
    # Limit the conversion even when Python's decimal digit limit is disabled.
    if len(text) > 308 and (len(text.lstrip('-')) > 309 or not math.isfinite(float(text))):
        return None
    return int(text)


def _invalid_constant(text):
    # NaN and Infinity are not JSON. Match SQLite even on Python-only reads.
    raise ValueError('Invalid numeric constant in measurement')


_MEASUREMENT_JSON = json.JSONDecoder(parse_float=_measurement_float, parse_int=_measurement_int,
                                    parse_constant=_invalid_constant)


def _decode_measurement(raw):
    return _MEASUREMENT_JSON.decode(raw.decode('utf-8') if isinstance(raw, bytes) else raw)


def _set_reference_state(row):
    # Derive the label from recorded evidence. An imported display string
    # cannot authorize a match, and samples may be dropped before paging.
    row.pop('reference_state', None)
    if state := http_outcomes.reference_state(row):
        row['reference_state'] = state


def freshness_of(verdict, row):
    """Classify a saved row by measurement state and policy outcome."""
    reason = verdict.reason_code
    if verdict.time_state in (admission.TIME_UNKNOWN, admission.CLOCK_ROLLBACK) or (
            verdict.observation_state == admission.OBSERVATION_MISSING):
        return FRESHNESS_UNKNOWN
    if verdict.observation_state == admission.OBSERVATION_FAILED:
        return FRESHNESS_FAILED
    if reason in ('E_TIME_TTL_EXPIRED', 'E_TIME_TTL_MISSING', 'E_TIME_FUTURE') or (
            verdict.time_state == admission.TIME_EXPIRED):
        return FRESHNESS_STALE
    if verdict.admitted:
        return FRESHNESS_FRESH
    if row.get('min_target_reliability') is None and row.get('error'):
        return FRESHNESS_FAILED
    return FRESHNESS_REJECTED


def normalize_hosting_filter(value):
    """Map the two UI labels to the backend's canonical keep/hide values."""
    if value in ('', 'any', 'keep'):
        return ''
    if value in ('hide', 'exclude'):
        return 'hide'
    raise ValueError('Неверный фильтр провайдера для экспорта.')


SNAPSHOT_OK = 'ok'
SNAPSHOT_LEGACY = 'legacy'
SNAPSHOT_BROKEN = 'broken'
SNAPSHOT_MISSING = 'missing'


class Snapshot:
    """One pinned published generation, read without any writer lock.

    Defect 5: the table, the details and the download must answer while a scan
    or a watch hold ``workbench.lock``.  A generation directory is immutable and
    is published by an atomic rename, so a read-only path can simply resolve the
    pointer once and open the files.  Defect 3: the snapshot keeps per-row
    freshness, so one expired member never empties the set.
    """

    def __init__(self, state, *, generation=None, rows=(), status=None, directory=None, detail=None):
        self.state = state
        self.generation = generation
        self.rows = list(rows)
        self.status = dict(status or {})
        self.directory = Path(directory) if directory else None
        self.detail = detail

    @property
    def usable(self):
        """A snapshot the interface may describe as "the current export"."""
        return self.state in (SNAPSHOT_OK, SNAPSHOT_LEGACY) and bool(self.status)


class CurrentResultsChanged(ValueError):
    """The requested file can no longer be produced from this result scope."""


class MeasurementChanged(ValueError):
    """The selected measurement no longer belongs to the current snapshot."""


class ImportPreviewChanged(ValueError):
    """A compact confirmation must refer to the exact preview still in memory."""

    def __init__(self):
        super().__init__('Предпросмотр устарел или не найден. Повторите предпросмотр.')


class AnnotationChanged(ValueError):
    """The result or an edited field changed since the details were opened."""


class UndoBlocked(ValueError):
    """Only the fixed reason code is public during an undo preview."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


@dataclasses.dataclass(frozen=True)
class _Publication:
    """A single-generation index. No row payloads or access details are needed."""

    state: str
    generation: str | None
    status: dict
    evaluated_at: float
    visible: frozenset[str] = frozenset()
    deadlines: tuple[float, ...] = ()
    next_change: float = math.inf
    admitted: frozenset[str] = frozenset()

    def report(self, now):
        report = copy.deepcopy(self.status)
        if report.get('published'):
            times = self.deadlines
            # At the deadline the measurement has already expired.
            report['freshness'] = dict(
                current=len(times),
                after_5m=len(times) - bisect_right(times, now + 300),
                after_15m=len(times) - bisect_right(times, now + 900),
                after_60m=len(times) - bisect_right(times, now + 3600),
                next_expiry=times[0] if times else None,
                last_expiry=times[-1] if times else None)
        return report


def _snapshot_country_filter(status):
    """Older snapshots record an endpoint-only include list in their scope."""
    if 'country_filter' not in status:
        return None
    rule = status['country_filter']
    if (not isinstance(rule, dict) or rule.keys() != {'basis', 'unknown', 'exclude'}
            or not isinstance(rule['exclude'], list)
            or not isinstance(status.get('scope'), dict)
            or not isinstance(status['scope'].get('countries'), list)):
        raise ValueError('Некорректный фильтр стран в снимке.')
    included = status['scope']['countries']
    if any(not isinstance(code, str) or not re.fullmatch('[A-Z]{2}', code)
           for code in included + rule['exclude']):
        raise ValueError('Некорректный код страны в снимке.')
    return core.country_criterion(included, rule['exclude'], rule['basis'], rule['unknown'])


def read_snapshot(data, *, now=None):
    """Read the current generation once; never take the exclusive data lock."""
    exports = Path(data)/'exports'
    generation = core.current_generation_name(exports)
    if generation:
        rows_path = core.export_file(exports, 'ranked.json', generation=generation)
        status_path = core.export_file(exports, 'status.json', generation=generation)
        try:
            rows = json.loads(rows_path.read_text(encoding='utf-8'))
            status = json.loads(status_path.read_text(encoding='utf-8'))
        except (OSError, UnicodeError, ValueError):
            # A published generation never changes; a generation that cannot be
            # read is a broken publication, not a licence to serve database
            # rows the reader itself would reject.
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_unreadable')
        if (not isinstance(rows, list) or not isinstance(status, dict) or not status
                or not isinstance(status.get('profile'), str) or not status['profile'].strip()):
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_malformed')
        if status.get('generation') not in (None, generation):
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_mismatch')
        try:
            _snapshot_country_filter(status)
        except ValueError:
            return Snapshot(SNAPSHOT_BROKEN, generation=generation, directory=exports,
                            detail='generation_malformed')
        return Snapshot(SNAPSHOT_OK, generation=generation, rows=rows, status=status, directory=exports)
    if (exports/'current.json').exists():
        # A broken pointer must not expose legacy files or unrelated DB rows.
        return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='pointer_unreadable')
    if not (exports/'generations').is_dir() and (exports/'ranked.json').is_file():
        # Pre-generation installation: the mutable root files are the snapshot.
        try:
            rows = json.loads((exports/'ranked.json').read_text(encoding='utf-8'))
            status = read_json(exports/'status.json', {})
        except (OSError, UnicodeError, ValueError):
            return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='legacy_unreadable')
        if not isinstance(rows, list) or not isinstance(status, dict):
            return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='legacy_malformed')
        try:
            _snapshot_country_filter(status)
        except ValueError:
            return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='legacy_malformed')
        return Snapshot(SNAPSHOT_LEGACY, rows=rows, status=status, directory=exports)
    if (exports/'generations').is_dir():
        # Generations exist but the pointer does not resolve: the publication is
        # broken, and falling back to arbitrary database rows is forbidden.
        return Snapshot(SNAPSHOT_BROKEN, directory=exports, detail='pointer_unreadable')
    return Snapshot(SNAPSHOT_MISSING, directory=exports)


def defaults():
    selection = source_catalog.default_settings()
    return dict(settings_version=3, targets=[dict(name='example.com', url='https://example.com/', statuses=[200],
                             contains='Example Domain', headers={}, method='GET')],
                sources=selection['sources'], source_selection=selection['source_selection'],
                use_sources=True,
                proxies='', attempts=3, timeout=8, workers=128, rate=100,
                max_bytes=1048576, source_timeout=60, min_success=2/3, top=0, sort='recommended',
                request_profile='workbench', denylist='',
                reputation=dict(local_enabled=True, dnsbl_enabled=False, dnsbl_zones=[],
                                timeout=2.5, strict=False),
                anonymity=dict(judge_url=''), min_anonymity='any',
                connect_timeout=4, fail_fast=True, protocol='all', max_latency=0, countries='', want=0,
                detect_protocols=False, watch=0, prefilter=512, exclude_hosting=False, speedtest=dict(url='', max_bytes=core.SPEEDTEST_BYTES),
                collection='')


def _valid_target_list(targets):
    return isinstance(targets, list) and 1 <= len(targets) <= 20


def validate(settings):
    if not isinstance(settings, dict):
        raise ValueError('Ожидаются настройки проверки.')
    # A document written before the source catalog carries a flat list of URLs
    # and no selection.  It is migrated here, on the one path every reader and
    # every writer already goes through, so an old install is upgraded the
    # first time anything reads its settings and never loses a URL or a pause
    # doing it.  ``migrate_settings`` is idempotent, so a document that is
    # already v3 is returned untouched.
    if settings.get('settings_version') in (1, 2) or 'source_selection' not in settings \
            or source_catalog.is_legacy_default_selection(settings):
        settings = source_catalog.migrate_settings(settings)
    clean = defaults()
    clean.update({k: settings[k] for k in clean if k in settings})
    if clean['settings_version'] not in (1, 2, 3):
        raise ValueError('Неизвестная версия настроек.')
    clean['settings_version'] = 3
    # Version 3 carries the source-catalog selection made in the Sources tab;
    # it is produced by source_catalog.migrate_settings and must survive a
    # round-trip through validate, or every catalog write would silently lose
    # the user's selection.
    selection = settings.get('source_selection')
    if not isinstance(selection, dict) or not isinstance(selection.get('selected_ids'), list) \
            or not isinstance(selection.get('download_disabled_ids', []), list):
        raise ValueError('source_selection: повреждённые поля.')
    selection = dict(selection, schema_version=1, custom_sources=list(selection.get('custom_sources') or []))
    selection['selected_ids'] = list(dict.fromkeys(selection['selected_ids']))
    selection['download_disabled_ids'] = [value for value in dict.fromkeys(selection.get('download_disabled_ids') or [])
                                           if value in set(selection['selected_ids'])]
    clean['source_selection'] = selection
    if not isinstance(clean['sources'], list):
        raise ValueError('Источники должны быть списком URL (до 5000).')
    if not isinstance(clean['request_profile'], str) or clean['request_profile'] not in REQUEST_PROFILES:
        raise ValueError('Неизвестный request-профиль.')
    if not isinstance(clean['denylist'], str) or len(clean['denylist']) > 2_000_000:
        raise ValueError('Список denylist слишком большой: максимум 2 МБ.')
    for line in clean['denylist'].splitlines():
        value = line.strip()
        if value and not value.startswith('#') and ('@' in value or
                ('://' in value and core.normalize_custom(value) is None)):
            raise ValueError('Denylist не должен содержать логин или пароль.')
    incoming_rep = settings.get('reputation', {})
    if not isinstance(incoming_rep, dict):
        raise ValueError('Настройки чистоты должны быть объектом.')
    reputation = defaults()['reputation']
    reputation.update({k: incoming_rep[k] for k in reputation if k in incoming_rep})
    for key in ('local_enabled', 'dnsbl_enabled', 'strict'):
        if type(reputation[key]) is not bool:
            raise ValueError('Настройки чистоты должны быть логическими.')
    if not isinstance(reputation['dnsbl_zones'], list):
        raise ValueError('DNSBL-зоны должны быть списком.')
    reputation['dnsbl_zones'] = normalize_zones(reputation['dnsbl_zones'])
    if reputation['dnsbl_enabled'] and not reputation['dnsbl_zones']:
        reputation['dnsbl_enabled'] = False
    try:
        reputation['timeout'] = float(reputation['timeout'])
    except (TypeError, ValueError):
        raise ValueError('Таймаут DNSBL должен быть числом.') from None
    if not math.isfinite(reputation['timeout']) or not .1 <= reputation['timeout'] <= 30:
        raise ValueError('Таймаут DNSBL должен быть от 0.1 до 30 секунд.')
    clean['reputation'] = reputation
    for key, low, high, integer in [('attempts', 1, 100, True), ('timeout', .1, 300, False),
            ('workers', 1, 2048, True), ('rate', 0, 10000, False), ('max_bytes', 1, 100_000_000, True),
            ('source_timeout', 1, 3600, False), ('top', 0, 1_000_000_000, True), ('min_success', 0, 1, False),
            ('connect_timeout', .1, 300, False), ('max_latency', 0, 600_000, False), ('want', 0, 1_000_000_000, True),
            ('watch', 0, 1440, False), ('prefilter', 0, 5000, True)]:
        value = clean[key]
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high or (integer and int(value) != value):
            raise ValueError(f'Недопустимое значение: {key}.')
        clean[key] = int(value) if integer else value
    if (clean['sort'] not in core.SORTS or clean['protocol'] not in core.PROTOCOLS
            or type(clean['use_sources']) is not bool or type(clean['fail_fast']) is not bool
            or type(clean['detect_protocols']) is not bool or type(clean['exclude_hosting']) is not bool):
        raise ValueError('Неверный режим сортировки или источников.')
    if not isinstance(clean['proxies'], str) or len(clean['proxies']) > 20_000_000:
        raise ValueError('Список прокси слишком большой: максимум 20 МБ.')
    # Normalize the user import before it can be persisted or exported.  This
    # rejects URL credentials while retaining private/hostname entries for
    # explicitly local user setups; the public collector still applies its
    # separate global-IP policy during collection.
    clean['proxies'] = core.normalize_custom_list(clean['proxies'])
    if not isinstance(clean['sources'], list) or len(clean['sources']) > 5000:
        raise ValueError('Источники должны быть списком URL (до 5000).')
    for url in clean['sources']:
        core.source_spec(url)
    clean['sources'] = list(dict.fromkeys(clean['sources']))
    targets = clean['targets']
    if not _valid_target_list(targets):
        raise ValueError('Добавьте от 1 до 20 сервисов.')
    # Use the exact same normalization/validation as the scanner without writing a file.
    args = argparse.Namespace(config=None, url=None, attempts=clean['attempts'],
                              timeout=clean['timeout'], max_bytes=clean['max_bytes'],
                              request_profile=clean['request_profile'])
    normalized = core.validate_targets(copy.deepcopy(targets), args, request_profile=clean['request_profile'])
    for t in normalized['targets']:
        name = t.get('name', '')
        if not isinstance(name, str) or len(name) > 160:
            raise ValueError('Название сервиса: максимум 160 символов.')
    clean['targets'] = normalized['targets']
    judge = clean['anonymity']
    if not isinstance(judge, dict):
        raise ValueError('Настройки анонимности должны быть объектом.')
    judge_url = judge.get('judge_url') or ''
    if not isinstance(judge_url, str):
        raise ValueError('anonymity.judge_url: ожидается http(s) URL')
    judge_url = judge_url.strip()
    anonymity.validate_judge({'judge_url': judge_url})
    clean['anonymity'] = dict(judge_url=judge_url)
    anonymity.validate_min_level(clean['min_anonymity'])
    speedtest = clean['speedtest']
    if not isinstance(speedtest, dict) or not isinstance(speedtest.get('url', ''), str):
        raise ValueError('speedtest.url: ожидается http(s) URL')
    speed_timeout = speedtest.get('timeout_s')
    speedtest = dict(url=speedtest.get('url', '').strip(), max_bytes=speedtest.get('max_bytes', core.SPEEDTEST_BYTES))
    if speed_timeout is not None:
        from . import probes
        speedtest['timeout_s'] = probes.validate_speed_timeout(speed_timeout)
    core.validate_speedtest(speedtest if speedtest['url'] else None)
    if type(speedtest['max_bytes']) is not int:
        raise ValueError('speedtest.max_bytes: от 10000 до 200000000')
    clean['speedtest'] = speedtest
    if not isinstance(clean['countries'], str) or len(clean['countries']) > 1000:
        raise ValueError('Страны: используйте двухбуквенные ISO-коды, например DE,NL.')
    clean['countries'] = ','.join(geoip.parse_countries(clean['countries']))
    # F02: the scope of a check is one collection id, or empty for the public
    # base.  Existence is decided by the local database when it is used; here
    # only the shape is checked, so a stored setting survives a data folder
    # that has not been opened yet.
    if not isinstance(clean['collection'], str) or len(clean['collection']) > 128 \
            or (clean['collection'] and not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,127}',
                                                         clean['collection'])):
        raise ValueError('Коллекция: ожидается идентификатор коллекции.')
    return clean


_PLAN_FIELDS = ('targets', 'attempts', 'timeout', 'connect_timeout', 'max_bytes', 'min_success',
                'fail_fast', 'min_anonymity', 'anonymity', 'request_profile')
_TARGET_FIELDS = ('url', 'method', 'statuses', 'headers', 'contains', 'sha256', 'name')
_PLAN_ERRORS = (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError)


def _invalid_plan(field=None, target=None):
    return dict(code='invalid_plan', error='Проверьте настройки сервисов и ограничения.', target=target, field=field)


def _plan_error_location(payload, base):
    """Isolate an invalid input using the same validator, never its exception text."""
    def rejected(**updates):
        try:
            validate(dict(base, **updates))
        except _PLAN_ERRORS:
            return True
        return False

    if rejected():
        return _invalid_plan()
    for field in _PLAN_FIELDS:
        if field != 'targets' and rejected(**{field: payload[field]}):
            return _invalid_plan(field)
    for index, target in enumerate(payload['targets']):
        if rejected(targets=[target]):
            for field in _TARGET_FIELDS:
                if field in target and rejected(targets=[dict(base['targets'][0], **{field: target[field]})]):
                    return _invalid_plan(field, index)
            return _invalid_plan('targets', index)
    return _invalid_plan()


def _settings_lock(data):
    # Serialize JSON writers across the CLI and GUI. Background database jobs
    # frequently hold workbench.lock, even when the settings are idle.
    return exclusive_lock(Path(data) / 'gui-settings.lock', blocking=True)


def _write_settings(data, settings):
    core.atomic(Path(data) / 'gui-settings.json',
                json.dumps(settings, ensure_ascii=False, indent=2) + '\n')


def _write_imported_settings(data, settings, sync_denylist, previous_denylist):
    """Publish the settings document last and undo the side file on failure."""
    denylist = data / 'denylist.txt'
    if sync_denylist:
        core.atomic(denylist, settings['denylist'])
    try:
        _write_settings(data, settings)
    except OSError:
        if sync_denylist:
            if previous_denylist is None:
                denylist.unlink(missing_ok=True)
            else:
                core.atomic(denylist, previous_denylist)
        raise


def save_settings(data, payload):
    """The one writer of ``gui-settings.json``: validate, then atomic replace.

    The GUI and the CLI both go through it (directly or through
    ``source_management.write_settings``), so a selection changed from the
    terminal is validated exactly like one changed in the browser and a crash
    cannot leave a half-written selection behind.
    """
    if isinstance(payload, dict) and payload.get('sources_edited') is True:
        payload = source_catalog.reconcile_source_text(payload, core.sources_catalog(data))
    settings = validate(payload)
    with _settings_lock(data):
        _write_settings(data, settings)
    return settings


def read_settings(data, *, persist_migration=True):
    """Current settings without a running server; ``None`` when unreadable.

    ``source_management`` and the CLI use this to answer "what has the user
    chosen" without booting the interface, so the migration in :func:`validate`
    runs on the same path a running server would take.
    """
    app = App.__new__(App)
    app.data = Path(data).resolve()
    try:
        return app.settings() if persist_migration else app._read_settings()[0]
    except (OSError, ValueError):
        return None

INVALID_SETTINGS_FILE = 'Некорректный файл настроек.'


class SettingsImportChanged(ValueError):
    def __init__(self):
        super().__init__('Настройки изменились. Повторите предпросмотр.')


class ViewsImportChanged(ValueError):
    def __init__(self):
        super().__init__('Представления изменились. Повторите предпросмотр.')


class ViewManagementError(ValueError):
    """Fixed public messages never include a stored name or search term."""

    def __init__(self, code):
        self.code = code
        super().__init__({
            'name_conflict': 'Представление с таким названием уже существует.',
            'view_changed': 'Представление изменено или удалено. Обновите список.',
            'unsafe_view': 'Проверьте название и фильтры. Учётные данные и поиск по заметкам сохранять нельзя.',
            'snapshot_unavailable': 'Нет доступного снимка результатов для сравнения.',
            'collection_missing': 'Не найдена коллекция из сохранённого представления.',
            'scope_changed': 'Условия выборки изменились. Обновите результаты.',
            'no_transfer': 'В этом режиме доступность сервисов не проверялась.',
        }[code])


def _view_plan(existing, requested, names):
    """Reserve all original names and recognize old copies even after a deletion."""
    by_name = {item['name']: item for item in existing}
    copies = {}
    for name in by_name:
        match = re.fullmatch(r'(.+)( \(([1-9][0-9]*)\))', name)
        if match and match[3] != '1' and name not in names:
            copies.setdefault(len(match[2]), {}).setdefault(match[1], []).append(name)

    entries, additions = [], []
    for item in requested:
        name = item['name']
        final = name if by_name.get(name) == item else None
        # A suffix may have shortened a name to fit the 80-character field.
        for width, stems in copies.items():
            if final:
                break
            previous = stems.get(name[:80 - width].rstrip(), [])
            final = next((other for other in previous if by_name[other] == dict(item, name=other)), None)
            if final:
                previous.remove(final)
        if final:
            entries.append(dict(name=name, final_name=final, action='skip'))
            continue
        final = name
        number = 1
        while final in by_name or (number > 1 and final in names):
            number += 1
            suffix = f' ({number})'
            final = name[:80 - len(suffix)].rstrip() + suffix
        by_name[final] = dict(item, name=final)
        additions.append(by_name[final])
        entries.append(dict(name=name, final_name=final, action='add'))
    return entries, additions


def _settings_changes(before, after):
    """Report normalized changes without returning addresses or free text."""
    def summary(field, value):
        if field == 'speedtest.timeout_s' and value is None:
            return 'value', None
        if field == 'source_selection':
            return 'redacted', None
        if isinstance(value, (list, dict)):
            return 'count', len(value)
        if field in ('proxies', 'denylist'):
            return 'count', sum(bool(line.strip()) and not line.strip().startswith('#')
                                for line in value.splitlines())
        if (field in ('request_profile', 'sort', 'protocol', 'min_anonymity', 'countries', 'collection')
                or field.endswith('.method') or type(value) in (int, float, bool)):
            return 'value', value
        return 'presence', bool(value)

    changes = []
    target_keys = ('name', 'url', 'method', 'statuses', 'contains', 'sha256', 'headers')

    def compare(field, old, new):
        if old == new:
            return
        if field in ('reputation', 'anonymity', 'speedtest'):
            for key in dict.fromkeys((*new, *old)):
                compare(f'{field}.{key}', old.get(key), new.get(key))
            return
        if field == 'targets' and len(old) == len(new):
            extra = False
            for number, (left, right) in enumerate(zip(old, new), 1):
                for key in target_keys:
                    compare(f'targets.{number}.{key}', left.get(key), right.get(key))
                # Preserve the signal for additional metadata without echoing
                # arbitrary field names from the imported file.
                if ({k: v for k, v in left.items() if k not in target_keys}
                        != {k: v for k, v in right.items() if k not in target_keys}):
                    extra = True
            if not extra:
                return
        kind, previous = summary(field, old)
        _, proposed = summary(field, new)
        changes.append(dict(field=field, kind=kind, before=previous, after=proposed))

    for field in before:
        compare(field, before[field], after[field])
    return changes


class _PageReader:
    """One reusable SQLite reader. Never hold a transaction between page requests."""

    def __init__(self):
        self.lock = threading.Lock()
        self.closed = False
        self.conn = self.identity = self.saved = None

    def _drop(self):
        if self.conn is not None:
            self.conn.close()
        self.conn = self.identity = self.saved = None

    def begin(self, path):
        if self.closed or not path.is_file():
            return None
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        if self.conn is None or self.identity != identity:
            self._drop()
            self.conn = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=2, check_same_thread=False)
            self.identity = identity
        self.conn.execute('BEGIN')
        return self.conn

    def release(self):
        try:
            if self.conn is not None:
                self.conn.rollback()
        except sqlite3.Error:
            self._drop()
            raise
        finally:
            self.lock.release()

    def close(self):
        with self.lock:
            self.closed = True
            self._drop()

class _CountryDirectory:
    """Sparse endpoint countries collected during an existing unfiltered read.

    Keep only SQLite row IDs. An unknown code or an invalid measurement must
    still reach the live reader for geography fallback or diagnostics.
    """
    def __init__(self, plan, version, capacity):
        self.visible = weakref.ref(plan['visible'])
        self.profile = plan['profile']
        self.version = version
        self.capacity = capacity
        self.total = 0
        self.groups = {}

    def add(self, rowid, row):
        code = row.get('country') if row else None
        if not (isinstance(code, str) and len(code) == 2 and code.isascii() and code.isalpha()):
            code = ''
        else:
            code = code.upper()
        self.total += 1
        if code not in self.groups:
            self.groups[code] = []
        ids = self.groups[code]
        if ids is not None:
            if len(ids) >= self.capacity:
                self.groups[code] = None  # broad selections take the normal path
            else:
                ids.append(rowid)

    def candidates(self, plan, version, countries):
        if (self.version != version or self.profile != plan['profile']
                or self.visible() is not plan['visible']):
            return None
        selected = []
        for code in (*countries, ''):
            ids = self.groups.get(code, ())
            if ids is None or len(ids) + len(selected) > self.capacity:
                return None
            selected.extend(ids)
        return (json.dumps(sorted(selected), separators=(',', ':')) if selected else '',
                self.total - len(selected))


class _CountryPages(_PageReader):
    """Keep only possible row IDs for the next page of a large country filter.

    The SQLite data version is meaningful only on the same connection. Never
    retain a transaction between pages. A concurrent reader uses the normal
    stateless path instead of waiting for the first page to finish.
    """
    minimum = 10_000
    capacity = 8192
    directory = None

    def _drop(self):
        self.directory = None
        super()._drop()

    def claim(self, plan, limit, counts, current_file):
        visible = plan.get('visible')
        return (counts is not None and not current_file and limit and 0 < limit <= PAGE_SIZE_MAX
                and plan['sort'] == 'recommended' and plan['country_basis'] == 'endpoint'
                and not plan['search'] and not plan['quick'] and not plan.get('network_type')
                and 'annotation_entries' not in plan and not plan['collection'] and not plan.get('stable_only')
                and isinstance(visible, frozenset) and self.minimum <= len(visible) <= MAX_INDEXED_RESULTS
                and self.lock.acquire(blocking=False))

    def scan(self, profile, projection, country_miss):
        """Recognize repeated measurements in one scan, never across snapshots."""
        select = 'SELECT CAST(payload AS BLOB), proxy, rowid, CASE '
        tail = f'{projection} END FROM results WHERE profile=?'
        rows = self.conn.execute(select + tail + ' ORDER BY rowid', (profile,))
        # Probe a bounded prefix. An import may contain many identical records
        # except for the address. Reuse only a proven miss, never an admission.
        previous = None
        for position, row in enumerate(rows):
            yield row
            if position >= 15:
                break
            raw, proxy, rowid, code = row
            if not raw or len(raw) > 4096 or not country_miss(raw, proxy, code):
                continue
            prefix = b'{"proxy": ' + json.dumps(proxy).encode()
            if not raw.startswith(prefix):
                continue
            suffix = raw[len(prefix):]
            if suffix == previous:
                # Quoting the live address preserves JSON structure even for
                # escaped characters. Read the proven suffix once by ID so
                # no payload goes into a query parameter or SQL trace. The
                # matched prefix is ASCII and SQLite offsets start at one.
                repeated = """WHEN typeof(proxy)='text' AND payload COLLATE BINARY =
                              ('{"proxy": ' || json_quote(proxy) ||
                               (SELECT substr(payload, ?) FROM results WHERE rowid=?)) THEN 1 """
                rows = self.conn.execute(select + repeated + tail + ' AND rowid>? ORDER BY rowid',
                                         (len(prefix) + 1, rowid, profile, rowid))
                break
            previous = suffix
        yield from rows

    def lookup(self, plan, countries):
        # The profile read has already pinned this transaction's snapshot.
        version = self.conn.execute('PRAGMA data_version').fetchone()[0]
        signature = version, plan['profile'], countries
        if self.saved is not None:
            old, visible, ids, misses = self.saved
            if old == signature and visible() is plan['visible']:
                return signature, ids, misses
        if self.directory is not None:
            match = self.directory.candidates(plan, version, countries)
            if match is not None:
                return signature, *match
        return signature, None, 0


class App:
    def __init__(self, data, *, execute_jobs=False):
        self.data = data.resolve()
        self.data.mkdir(parents=True, exist_ok=True)
        self.instance_lock = (self.data/'gui-instance.lock').open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.instance_lock.write(b'0'); self.instance_lock.flush(); self.instance_lock.seek(0)
                msvcrt.locking(self.instance_lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.instance_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.instance_lock.close()
            raise OSError('GUI already running') from None
        self.token = secrets.token_urlsafe(32)
        self.personal = personal.PersonalDesk(self.data)
        from .owner_fetch import OwnerFetch
        self.owner_fetch = OwnerFetch.configured()
        from .proposal_sample import Proposals
        self.proposal_samples = Proposals()
        self.vpn_preview = None
        if os.environ.get('PROXY_WORKBENCH_VPN_PREVIEW') == '1':
            from .vpn_preview import Preview
            self.vpn_preview = Preview(self.personal)
            from . import network_trust_panel
            network_trust_panel.attach(self)
        self.group_ports = None
        self._group_lab = None
        self.version_notice = desktop_updates.DesktopUpdates(self.data)
        self.settings_import_key = secrets.token_bytes(32)
        # One memory-hard transfer at a time. Never hold the view lock during scrypt.
        self._view_transfer = threading.Lock()
        self._redirect_review = threading.Lock()
        self._local_explanation = threading.Lock()
        self._annotation_key = secrets.token_bytes(32)
        self._import_recovery_key = secrets.token_bytes(32)
        self._view_key = secrets.token_bytes(32)
        self._detail_key = secrets.token_bytes(32)
        self._selection_collection_key = secrets.token_bytes(32)
        # The gateway password is a separate secret: the GUI session token must
        # never travel into a QR code or a phone profile.
        self.gateway_token = secrets.token_urlsafe(24)
        self.geo_cache = (None, None)
        self.asn_cache = (None, None)
        self.mutex = threading.RLock()
        from . import system_proxy_runtime, vpn_lab_runtime
        self.system_proxy = system_proxy_runtime.configured(self)
        self.vpn_lab = vpn_lab_runtime.configured()
        self.process = None
        self._wait_thread = None
        self._pending_rechecks = gui_rechecks.PendingRechecks()
        self.live_state = gui_live.LiveState()
        self.log_handle = None
        self.job = read_json(self.data/'gui-job.json', {})
        self.export_reader = api.Exports(self.data/'exports')
        self.stop_path = self.data/'gui-stop'
        self.progress_path = self.data/'gui-progress.json'
        self.annotations = Sidecar(self.data/ANNOTATIONS_FILE, {'entries': {}})
        self._annotation_cache = None
        self.views = Sidecar(self.data/VIEWS_FILE, {'views': []})
        self.history = Sidecar(self.data/HISTORY_FILE, {'entries': []})
        self._history_cache = None
        self.service_sets = Sidecar(self.data/SERVICE_SETS_FILE, {'sets': {}, 'pinned': None})
        self.scope_exclusions_doc = Sidecar(self.data/SCOPE_EXCLUSIONS_FILE, {'exclusions': []})
        # One-time move of the exclusions a previous build kept in the sidecar
        # into `db.candidate_scope_exclusion`.  The sidecar is not deleted --
        # it is the user's document and the import is idempotent -- but nothing
        # reads it again once the flag is set.
        self._scope_sidecar_imported = False
        self.gateway_config = Sidecar(self.data/GATEWAY_CONFIG_FILE, {})
        self.schedule_activations = Sidecar(self.data/SCHEDULES_FILE, {'activated': {}})
        self.events_path = self.data/EVENTS_FILE
        self.event_seq = {}
        self.event_floor = 0
        self.event_seen = set()
        self.event_mark = 0.0
        self.events_loaded = False
        self.event_backfilled = False
        self._publication_lock = threading.Lock()
        self._publication_cache = (None, None)
        self._country_pages = _CountryPages()
        self._stability_pages = _PageReader()
        self._catalog_cache = None
        self._service_catalog = None
        self.catalog_job = {'running': False, 'stage': 'idle', 'added': 0, 'changed': 0, 'retired': 0}
        # The API key manager opens its own connection over the workbench
        # database; it is built on first use and closed with the app.
        self._key_manager = None
        # Previews waiting for their commit button, newest last.  A preview is a
        # frozen plan, not a document: it cannot be rebuilt from JSON, so the
        # page's "apply" acts on the exact object the page was shown.
        self._import_plans = []
        self._job_runner = None
        if execute_jobs:
            from .jobrunner import runner_for
            self._job_runner = runner_for(self.data)
            self._job_runner.start()

    def _read_settings(self):
        settings_path = self.data/'gui-settings.json'
        try:
            stored = json.loads(settings_path.read_text(encoding='utf-8')) if settings_path.exists() else None
        except FileNotFoundError:
            stored = None
        except (OSError, UnicodeError, json.JSONDecodeError):
            raise ValueError('Файл gui-settings.json повреждён или недоступен; исправьте его перед продолжением.') from None
        if stored is None:
            stored = defaults()
            try:
                stored['denylist'] = (self.data/'denylist.txt').read_text(encoding='utf-8')
            except FileNotFoundError:
                pass
            except (OSError, UnicodeError):
                raise ValueError('Не удалось прочитать data/denylist.txt. Исправьте файл перед сохранением.') from None
        elif not isinstance(stored, dict):
            raise ValueError('Файл gui-settings.json должен содержать объект настроек.')
        elif 'denylist' not in stored:
            try:
                stored['denylist'] = (self.data/'denylist.txt').read_text(encoding='utf-8')
            except FileNotFoundError:
                stored['denylist'] = ''
            except (OSError, UnicodeError):
                raise ValueError('Не удалось прочитать data/denylist.txt. Исправьте файл перед сохранением.') from None
        legacy = isinstance(stored, dict) and (stored.get('settings_version') in (1, 2)
                  or source_catalog.is_legacy_default_selection(stored))
        return validate(stored), legacy

    def settings(self):
        result, legacy = self._read_settings()
        if legacy:
            with _settings_lock(self.data):
                result, legacy = self._read_settings()
                if legacy:
                    _write_settings(self.data, result)
        return result


    def _prepare_settings(self, payload):
        if isinstance(payload, dict) and 'denylist' not in payload:
            payload = dict(payload)
            payload['denylist'] = self._read_settings()[0]['denylist']
        if isinstance(payload, dict) and payload.get('sources_edited') is True:
            payload = source_catalog.reconcile_source_text(payload, self.source_document())
        return validate(payload)

    def save(self, payload):
        settings = self._prepare_settings(payload)
        with self.mutex, _settings_lock(self.data):
            _write_settings(self.data, settings)
            core.atomic(self.data/'denylist.txt', settings['denylist'])
        return settings

    # --- Source catalog: shared between UI, CLI and API ---

    CATALOG_FILE = 'source-catalog.json'
    CATALOG_STATE_FILE = 'source-catalog-state.json'

    def read_source_catalog_cache(self):
        """The validators of the last accepted catalog, for a 304 next time."""
        try:
            state = json.loads((self.data/self.CATALOG_STATE_FILE).read_text(encoding='utf-8'))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return {}
        return state if isinstance(state, dict) else {}

    def source_document(self):
        """Last accepted remote catalog, or the bundled one when there is none.

        Named apart from :meth:`catalog` on purpose: that one is the *service*
        catalog, this one is the *source* catalog.  Both were
        called `catalog`, and the later definition silently won, so every
        source page and every source preview was handed the service manifest
        and `source_catalog.source_by_id` raised `KeyError: 'sources'`.
        """
        if self._catalog_cache is not None:
            return self._catalog_cache
        path = self.data/self.CATALOG_FILE
        if path.is_file():
            try:
                self._catalog_cache = source_catalog.load_catalog(path, allow_research=False, allow_unsafe=True)
                bundled = source_catalog.load_bundled()
                if self._catalog_cache['revision'] < bundled['revision']:
                    self._catalog_cache = bundled
                return self._catalog_cache
            except (OSError, ValueError, source_catalog.CatalogError):
                pass
        self._catalog_cache = source_catalog.load_bundled()
        return self._catalog_cache

    def read_db(self):
        """Short read-only connection; never takes the workbench lock."""
        path = self.data/'proxies.sqlite3'
        if not path.is_file():
            return None
        try:
            return sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)
        except sqlite3.Error:
            return None

    @contextmanager
    def source_db(self):
        db = self.read_db()
        try:
            yield db
        finally:
            if db is not None:
                db.close()

    def source_view(self, query=None):
        """The catalog as the page asks for it, plus a support-status filter.

        `source_management.parse_query` validates the filters it knows and
        ignores the rest, so `support` is applied here.  It is a first-class
        filter and not a decoration: `supported`, `needs-auth`, `needs-adapter`,
        `unsupported` and `experimental` are exactly the questions F13 asks of
        a record, and a paid provider has to be findable under `needs-auth`
        while being visibly inert.  The whole catalog is asked for and the page
        slice is taken here, because the module's own pagination would have cut
        the rows the filter is supposed to choose between.
        """
        query = query or {}
        wanted = self._support_filter(query)
        # `parse_query` reads scalars; `parse_qs` hands over a list for every
        # key, so `?limit=200` reached it as `['200']` and `int(['200'])`
        # refused the request with "limit: expected an integer" -- a catalog
        # page that always sends a page size could never ask for one.  One
        # flattening, before either branch.
        flat = {key: (values[0] if isinstance(values, (list, tuple)) and values else values)
                for key, values in query.items()}
        with self.source_db() as db:
            runtime = source_management.runtime_snapshot(db)
            if not wanted:
                view = source_management.build_view(self.source_document(), self.settings(),
                                                    runtime, flat, db=db)
                # The counts travel with the page so the support filter can
                # say "10 need an account" instead of being an empty list.
                view['supports'] = self.support_facets(view['sources'])
                return view
            flat.pop('support', None)
            flat['limit'] = source_management.MAX_ROWS
            flat['offset'] = 0
            view = source_management.build_view(self.source_document(), self.settings(),
                                                runtime, flat, db=db)
        # `support_status` spells the statuses with an underscore
        # (`needs_auth`); the page and the contract say `needs-auth`, so the
        # comparison is on the dash form and the row keeps what the module
        # said.  One spelling, not two answers.
        rows = [row for row in view['sources']
                if str(row.get('support') or '').replace('_', '-') in wanted]
        view['supports'] = self.support_facets(view['sources'])
        view['sources_all'] = len(view['sources'])
        view['total'] = len(rows)
        try:
            offset = max(0, int(query.get('offset') or 0))
        except (TypeError, ValueError):
            offset = 0
        try:
            limit = int(query.get('limit') or 200)
        except (TypeError, ValueError):
            limit = 200
        view['offset'] = offset
        view['limit'] = limit
        view['sources'] = rows[offset:offset + limit]
        view['filters']['support'] = ','.join(sorted(wanted))
        return view

    @staticmethod
    def _support_filter(query):
        raw = query.get('support')
        if isinstance(raw, (list, tuple)):
            raw = ','.join(str(item) for item in raw)
        text = str(raw or '').strip()
        if not text:
            return set()
        values = {item.strip().replace('_', '-') for item in text.split(',') if item.strip()}
        unknown = sorted(values - set(SUPPORT_STATUSES))
        if unknown:
            raise ValueError('Неизвестный статус поддержки: ' + ', '.join(unknown))
        return values

    @staticmethod
    def support_facets(rows):
        """How many records carry each support status, for the filter row."""
        counts = {status: 0 for status in SUPPORT_STATUSES}
        for row in rows:
            status = str(row.get('support') or '').replace('_', '-')
            if status in counts:
                counts[status] += 1
        return counts

    def source_row(self, source_id):
        if not isinstance(source_id, str) or not source_id or len(source_id) > 64:
            raise ValueError('Некорректный ID источника.')
        with self.source_db() as db:
            runtime = source_management.runtime_snapshot(db, source_ids=[source_id])
            view = source_management.detail_view(self.source_document(), self.settings(), source_id, runtime, db)
        if view is None:
            raise ValueError('Такого источника нет в каталоге.')
        return view

    def _save_selection(self, settings):
        return self.save(settings)

    def apply_set(self, payload):
        """Opt in to one catalog set.  Nothing is added implicitly."""
        set_id = (payload or {}).get('set')
        if not isinstance(set_id, str) or not set_id:
            raise ValueError('Выберите набор источников.')
        settings = self.settings()
        if set_id not in {item['id'] for item in self.source_document()['sets']}:
            raise ValueError('Неизвестный набор источников.')
        result = source_management.apply_set(settings, set_id, self.source_document())
        saved = self._save_selection(result)
        return dict(settings=saved, set=set_id,
                    members=[value for value in result['source_selection']['selected_ids']],
                    disabled=saved['source_selection']['download_disabled_ids'])

    def toggle_source(self, payload):
        """One source: pause or resume its download.  Never changes the set."""
        source_id, disabled = _source_id_flag(payload, 'disabled')
        settings = self.settings()
        if not _known_source(self.source_document(), settings, source_id):
            raise ValueError('Такого источника нет в каталоге.')
        result = source_management.set_downloads(settings, [source_id], disabled, self.source_document())
        saved = self._save_selection(result)
        return dict(settings=saved, id=source_id, download_disabled=disabled,
                    in_set=source_id in saved['source_selection']['selected_ids'])

    def select_source(self, payload):
        source_id, selected = _source_id_flag(payload, 'selected')
        settings = self.settings()
        if not _known_source(self.source_document(), settings, source_id):
            raise ValueError('Такого источника нет в каталоге.')
        result = (source_management.select_ids(settings, [source_id], self.source_document()) if selected
                  else source_management.remove_sources(settings, [source_id], self.source_document()))
        saved = self._save_selection(result)
        return dict(settings=saved, id=source_id, selected=selected,
                    in_set=source_id in saved['source_selection']['selected_ids'])

    def remove_source(self, payload):
        """Remove a source from the active set.  Cache and history are kept."""
        source_id = _source_id(payload)
        settings = self.settings()
        if not _known_source(self.source_document(), settings, source_id):
            raise ValueError('Такого источника нет в каталоге.')
        result = source_management.remove_sources(settings, [source_id], self.source_document())
        saved = self._save_selection(result)
        return dict(settings=saved, id=source_id, removed=True,
                    in_set=source_id in saved['source_selection']['selected_ids'])

    def add_source_url(self, payload):
        """Add one of the user's own URLs with an explicitly chosen format."""
        payload = payload or {}
        url = payload.get('url')
        kind = payload.get('kind') or 'http'
        if not isinstance(url, str) or not url.strip():
            raise ValueError('Укажите адрес списка.')
        try:
            descriptor = source_catalog.custom_source(url.strip(), kind,
                                                       allow_unsafe=payload.get('allow_private') is True)
        except source_catalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        settings = self.settings()
        selection = copy.deepcopy(settings.get('source_selection') or {})
        custom = {item.get('id'): item for item in selection.get('custom_sources', []) if isinstance(item, dict)}
        custom[descriptor['id']] = {'id': descriptor['id'], 'url': descriptor['url'],
                                    'name': payload.get('name') or descriptor['url'],
                                    'adapter': descriptor['adapter']}
        selection['custom_sources'] = list(custom.values())
        selection['selected_ids'] = list(dict.fromkeys(list(selection.get('selected_ids', [])) + [descriptor['id']]))
        selection['download_disabled_ids'] = [value for value in selection.get('download_disabled_ids', [])
                                              if value != descriptor['id']]
        selection['catalog_revision'] = self.source_document()['revision']
        settings['source_selection'] = selection
        settings['settings_version'] = 3
        saved = self._save_selection(source_catalog.migrate_settings(settings, self.source_document()))
        return dict(settings=saved, id=descriptor['id'], url=descriptor['url'], kind=kind,
                    adapter=descriptor['adapter']['kind'], added=True)

    def _preview_plan(self, payload, settings):
        """Resolve a preview request to one concrete plan, without writing it."""
        payload = payload or {}
        source_id = payload.get('id')
        url = payload.get('url')
        kind = payload.get('kind') or 'http'
        if isinstance(url, str) and url.strip():
            allow_private = payload.get('allow_private') is True
            try:
                descriptor = source_catalog.custom_source(url.strip(), kind, allow_unsafe=allow_private)
            except source_catalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
            return source_id or descriptor['id'], descriptor['record'], allow_private
        if not isinstance(source_id, str) or not source_id:
            raise ValueError('Укажите источник или адрес списка.')
        catalog = self.source_document()
        selection = settings.get('source_selection') or {}
        custom = {item.get('id'): item for item in selection.get('custom_sources', []) if isinstance(item, dict)}
        item = source_catalog.source_by_id(catalog, source_id)
        if item is None or not item.get('endpoints'):
            item = source_catalog._custom_plan(source_id, custom[source_id], []) if source_id in custom else None
        if item is None:
            raise ValueError('Такого источника нет в каталоге.')
        return source_id, item, payload.get('allow_private') is True

    def preview_source(self, payload, *, proposal=False):
        """Availability and format check. Never writes candidates or settings.

        The check runs the collector's own fetch path -- the same destination
        validation, the same redirect rules, the same byte and record budgets
        and the same adapter the profile names -- against a private temporary
        database.  It used to be a second, simpler implementation: a plain
        ``httpx.Client`` that followed redirects to anywhere, read the whole
        body with no budget and parsed it with a default profile.  That made a
        check able to reach a private address the collector would refuse, and
        able to answer for a format the collector cannot read.
        """
        from . import proxytool
        settings = self.settings()
        source_id, plan, allow_private = self._preview_plan(payload, settings)
        if not source_catalog.collectable_source(plan):
            raise ValueError('Это не список прокси-адресов: формат источника не поддерживается сборщиком.')
        if proposal:
            report = proxytool.run_preview(None, [plan], timeout=self.PREVIEW_TIMEOUT,
                max_source_candidates=proxytool.PREVIEW_CHECK_CANDIDATES,
                sample_limit=proxytool.PREVIEW_CHECK_CANDIDATES, allow_private_sources=False,
                allow_private_endpoints=False)
        else:
            report = self._preview_report(plan, allow_private=allow_private)
        preview = source_management.preview_view(report, source_id, plan.get('name'))
        if proposal and preview['outcome'] in ('available', 'partial', 'limit_exceeded'):
            with suppress(ValueError, OSError, sqlite3.Error):
                preview['review'] = self.proposal_samples.offer(self, payload['kind'], report.get('sample'))
        return preview

    def _preview_report(self, plan, *, allow_private=False):
        """One checked source, through ``proxytool``, writing nothing."""
        # The collector owns a separate TemporaryDirectory per preview. Do
        # not open a second, shared database in data/ merely to pass it along.
        return self._run_preview(plan, None, allow_private=allow_private)

    #: A check is a question, not a collection.  Eight seconds is long enough
    #: for a list on a slow link and short enough that a page waiting on it
    #: stays a page; the collector's own default is four times that.
    PREVIEW_TIMEOUT = 8

    def _run_preview(self, plan, db, *, allow_private=False):
        from . import proxytool
        return proxytool.run_preview(db, [plan], timeout=self.PREVIEW_TIMEOUT,
                                     max_source_candidates=proxytool.PREVIEW_CHECK_CANDIDATES,
                                     allow_private_sources=allow_private,
                                     allow_private_endpoints=False)

    # --- source recovery and scope exclusions -----------------------------
    #
    # These four used to answer a fixed "ok" body no matter what the database
    # held, which is worse than no route at all: the page showed an action as
    # done when nothing had happened.  They now do the work they name, and when
    # the work is not possible they say so with a reason instead of a smile.
    #
    # The exclusions live in `db.candidate_scope_exclusion` (migration 18), so
    # they are read by the same names the rest of the storage uses and undo is
    # a delete.  The addresses themselves are never deleted: an exclusion
    # removes an address from the user's *scope*, and `scoped_rows` is what
    # every read of the results and of the export goes through, so the
    # exclusion is real where the user meets it.

    def source_scope_keys(self, source_id):
        """The ``candidate_seen`` keys of one source, resolved from the catalog.

        A catalog source is stored under its own id -- that is what makes the
        same list one source whether it was reached from the flat URL file or
        from the catalog screen -- so the id is a key in its own right.  The
        short digest of each configured entry is kept alongside it, because a
        collection made before the catalog existed has its membership under
        that digest and this must still be able to exclude, recover or count
        it.  A source that resolves to nothing is reported as unknown rather
        than silently excluding zero addresses.
        """
        source_id = str(source_id or '').strip()
        if not source_id:
            raise ValueError('Укажите источник.')
        keys = {source_id}
        try:
            catalog = self.source_document()
        except (OSError, ValueError):
            catalog = {}
        item = source_catalog.source_by_id(catalog, source_id) if catalog else None
        if item is not None:
            for endpoint in (item.get('endpoints') or []):
                url = endpoint.get('url') if isinstance(endpoint, dict) else None
                if url:
                    keys.add(core.source_key(url))
            for spec in (item.get('legacy_specs') or []):
                if isinstance(spec, str) and spec.strip():
                    keys.add(core.source_key(spec.strip()))
            if item.get('url'):
                keys.add(core.source_key(item['url']))
        settings = self.settings()
        selection = settings.get('source_selection') or {}
        for custom in (selection.get('custom_sources') or []):
            if isinstance(custom, dict) and custom.get('id') == source_id and custom.get('url'):
                keys.add(core.source_key(custom['url']))
        return source_id, sorted(keys)

    def recover_source(self, payload):
        """Clear the failure state of one source and re-check it once.

        Recovery is a state transition with evidence behind it: the runtime
        table of the source is reset (quarantine and backoff gone) and the one
        availability check that follows is a real request.  Without a catalog
        entry there is nothing to recover and the route says so.
        """
        source_id, keys = self.source_scope_keys((payload or {}).get('id'))
        catalog = self.source_document()
        item = source_catalog.source_by_id(catalog, source_id) if catalog else None
        known = item is not None and bool(item.get('endpoints') or item.get('url'))
        cleared = 0
        if known and keys:
            placeholders = ','.join('?' * len(keys))
            try:
                with self.collection_write() as conn:
                    # What "cleared" counts is the pause itself: the backoff,
                    # the quarantine and the failure counter of this source.
                    # The metadata the source wrote is cleaned with it, but it
                    # is not what recovery is about, and counting it made the
                    # answer say "0 cleared" for a source whose quarantine had
                    # just been lifted.
                    cleared = conn.execute(
                        'DELETE FROM source_state WHERE source_id IN (%s)' % placeholders,
                        keys).rowcount or 0
                    conn.execute('DELETE FROM candidate_meta WHERE source IN (%s)' % placeholders,
                                 keys)
                    conn.commit()
            except (schema.DbError, sqlite3.Error, ValueError):
                cleared = 0
        if not known:
            return dict(id=source_id, recovered=False, cleared=cleared, known=False,
                        error='Такого источника нет в каталоге; восстанавливать нечего.',
                        check=None)
        try:
            # ``preview_source`` answers with the flat preview view, so the
            # re-check read a key that view never had and reported nothing
            # after every request it had just made.
            outcome = self.preview_source({'id': source_id}) or {}
            report = {'http_state': outcome.get('http_state'),
                      'parse_state': outcome.get('parse_state'),
                      'status': outcome.get('status'),
                      'recognized': outcome.get('recognized'),
                      'accepted': outcome.get('accepted'),
                      'complete': outcome.get('complete'),
                      'error': outcome.get('error')}
        except ValueError as exc:
            # The state was cleared and the single check that follows refused
            # the source.  Both facts are reported: a recovery that half
            # happened is neither a failure nor a success.
            report = {'http_state': 'refused', 'parse_state': None, 'status': None,
                      'recognized': 0, 'complete': False, 'error': str(exc)}
        return dict(id=source_id, recovered=True, cleared=cleared, known=True,
                    name=item.get('name') or source_id, check=report)

    def import_scope_sidecar(self):
        """Move exclusions written by a build without the table into it, once.

        The previous storage was `gui-scope-exclusions.json`; the table arrived
        with migration 18.  The addresses in the sidecar were the user's own
        decision, so they are carried over rather than dropped, and the import
        is keyed the same way the table is -- one row per (address, scope) --
        so running it twice adds nothing.
        """
        if self._scope_sidecar_imported:
            return 0
        self._scope_sidecar_imported = True
        legacy = [item for item in (self.scope_exclusions_doc.read().get('exclusions') or [])
                  if isinstance(item, dict) and item.get('proxy')]
        if not legacy:
            return 0
        try:
            with self.collection_write() as conn:
                for item in legacy[:SCOPE_EXCLUSION_LIMIT]:
                    try:
                        schema.add_scope_exclusion(
                            conn, str(item['proxy']), source_id=item.get('source'),
                            as_seen=item.get('as_seen'),
                            reason=str(item.get('reason') or 'source_scope'),
                            shared=bool(item.get('shared')))
                    except (schema.DbError, sqlite3.Error, ValueError):
                        continue
                conn.commit()
        except (schema.DbError, sqlite3.Error, OSError):
            return 0
        return len(legacy)

    def scope_exclusion_rows(self):
        """The exclusions as they are stored, newest last, bounded.

        Read through `db.scope_exclusions`, so a row written by anything else
        (a second window of the same application, a restore) is visible here
        too.  A database that is not there yet is an empty scope, not an
        error: the page says "nothing excluded" and the collection is intact.
        """
        self.import_scope_sidecar()
        conn = self.read_rows_connection()
        if conn is None:
            return []
        try:
            rows = schema.scope_exclusions(conn)
        except (schema.DbError, sqlite3.Error):
            rows = []
        finally:
            with suppress(sqlite3.Error):
                conn.close()
        return [dict(proxy=row.get('proxy'), as_seen=row.get('as_seen'),
                     source=row.get('source_id'), reason=row.get('reason'),
                     created_at=row.get('created_at'), shared=bool(row.get('shared')))
                for row in rows if row.get('proxy')]

    def scope_exclusions(self, query=None):
        """What is excluded from the user's scope right now, and by whom."""
        rows = self.scope_exclusion_rows()
        sources = sorted({str(item.get('source') or '') for item in rows} - {''})
        return dict(count=len(rows), proxies=rows[:SCOPE_EXCLUSION_LIMIT], sources=sources,
                    limit=SCOPE_EXCLUSION_LIMIT, truncated=len(rows) > SCOPE_EXCLUSION_LIMIT,
                    storage='database')

    # -- source comparison --------------------------------------------

    def source_comparison(self, payload):
        """Publishers compared on what was actually measured.

        The sources page is where the catalog lives, so it is also where the
        question "which of these actually adds anything?" is asked.  The
        comparison itself is ``sourcedesk``'s and is reached through the one
        ``Workbench`` the CLI and the API also use, so the number on this page
        and the number in a terminal cannot disagree.

        Nothing is collected and no address is contacted: the rows already in
        the database are read.  A database with no measurement therefore
        answers "there is nothing to compare" instead of an empty table that
        would read as "nothing passed".
        """
        payload = payload or {}
        wanted = [part.strip() for part in
                  str(payload.get('sources') or '').replace(',', ' ').split() if part.strip()]
        if not wanted:
            raise ValueError('Выберите хотя бы один источник для сравнения.')
        if len(wanted) > SOURCE_COMPARE_LIMIT:
            raise ValueError(f'Сравнивать можно не больше {SOURCE_COMPARE_LIMIT} источников.')
        windows = int(payload.get('survival_windows') or 0)
        try:
            return self._source_comparison(wanted, payload, windows)
        except core.WorkbenchError as exc:
            # ``WorkbenchError`` is a ``RuntimeError``, which the GET handler
            # does not name -- it escaped, the worker thread died mid-response
            # and the page saw a dropped connection instead of the sentence the
            # refusal carries.  A rejected control is a message.
            raise ValueError(str(exc)) from None

    def _source_comparison(self, wanted, payload, windows):
        with core.Workbench(self.data) as workbench:
            cohort = workbench.source_cohort(
                wanted, label='sources-page',
                start=payload.get('start'), end=payload.get('end'),
                profile_id=str(payload.get('profile_id') or ''),
                profile_revision=int(payload.get('profile_revision') or 1),
                collection_id=str(payload.get('collection_id') or ''),
                min_success=float(payload.get('min_success') or 2 / 3))
            report = workbench.source_comparison(
                wanted, cohort=cohort,
                family_jaccard=payload.get('family_jaccard'),
                sample_floor=payload.get('sample_floor'))
            body = report.as_dict()
            if payload.get('survival') or windows:
                from . import sourcedesk
                body['survival'] = [step.as_dict() for step in sourcedesk.survival_across_windows(
                    workbench.conn, sources=tuple(sorted(wanted)),
                    profile_id=cohort.profile_id, profile_revision=cohort.profile_revision,
                    collection_id=cohort.collection_id, min_success=cohort.min_success,
                    start=cohort.start, end=cohort.end, count=max(2, windows or 3))]
            if len(wanted) == 2:
                # Two sources are also the supplier question, and the same
                # cohort answers it -- so the page can say whether the two are
                # really independent publishers.
                body['suppliers'] = workbench.source_supplier_comparison(
                    wanted[0], wanted[1], cohort=cohort).as_dict()
        return body

    def exclude_source_scope(self, payload):
        """Exclude the addresses one source delivered from the current scope.

        Only *exclusive* addresses go by default: an address another source
        also delivered is not this source's to remove, and a shared address
        needs an explicit ``include_shared`` (source-system-design §12.3).
        """
        payload = payload or {}
        source_id, keys = self.source_scope_keys(payload.get('id'))
        if not keys:
            return dict(id=source_id, excluded=0, delivered=0, shared=0, already_excluded=0,
                        exclusive=0, error='Источник ничего не доставлял; исключать нечего.')
        include_shared = bool(payload.get('include_shared'))
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана. Сначала соберите адреса.')
        try:
            placeholders = ','.join('?' * len(keys))
            delivered = [row[0] for row in conn.execute(
                'SELECT proxy FROM candidate_seen WHERE source IN (%s) ORDER BY proxy' % placeholders,
                keys)]
            shared = set()
            for row in conn.execute(
                    'SELECT proxy, COUNT(DISTINCT source) AS n FROM candidate_seen '
                    'WHERE proxy IN (SELECT proxy FROM candidate_seen WHERE source IN (%s)) '
                    'GROUP BY proxy HAVING n > 1' % placeholders, keys):
                shared.add(row[0])
        except sqlite3.Error:
            delivered, shared = [], set()
        finally:
            with suppress(sqlite3.Error):
                conn.close()
        already = {str(item.get('proxy')) for item in self.scope_exclusion_rows()}
        exclusive = [value for value in delivered if value not in shared]
        chosen = delivered if include_shared else exclusive
        added, present = [], 0
        stamp = time.time()
        with self.collection_write() as writer:
            for value in chosen:
                # `candidate_seen.proxy` is the address exactly as a list
                # published it (`198.51.100.1:8080`), while a results row and
                # `endpoints.canonical` carry the normalised one
                # (`http://198.51.100.1:8080`).  The exclusion is stored in the
                # normalised form, because that is the form `scoped_rows`
                # compares against; without this the list would be right and
                # the exclusion would hide nothing.
                canonical = core.normalize_custom(value) or value
                if canonical in already:
                    present += 1
                    continue
                try:
                    schema.add_scope_exclusion(
                        writer, canonical, source_id=source_id, as_seen=value,
                        reason='source_scope', shared=value in shared, now=stamp)
                except (schema.DbError, sqlite3.Error):
                    continue
                already.add(canonical)
                added.append(canonical)
            writer.commit()
        return dict(id=source_id, excluded=len(added), delivered=len(delivered),
                    exclusive=len(exclusive), shared=len(shared & set(delivered)) - present,
                    already_excluded=present, include_shared=include_shared,
                    excluded_total=len(self.scope_exclusion_rows()),
                    sample=[{'proxy': value, 'shared': value in shared} for value in added[:20]])

    def clear_scope_exclusions(self, payload):
        """Remove exclusions, either all of them or those of one source."""
        payload = payload or {}
        source_id = payload.get('source')
        if source_id:
            source_id, _keys = self.source_scope_keys(source_id)
        with self.collection_write() as conn:
            try:
                removed = schema.clear_scope_exclusions(conn, source_id=source_id or None)
                conn.commit()
            except (schema.DbError, sqlite3.Error) as exc:
                raise ValueError('Не удалось вернуть адреса в область: %s' % exc) from None
        return dict(removed=removed, remaining=len(self.scope_exclusion_rows()),
                    source=str(source_id) if source_id else None)

    def refresh_catalog(self, payload=None):
        with self.mutex:
            if self.catalog_job.get('running'):
                return dict(self.catalog_job)
            self.catalog_job = {'running': True, 'stage': 'starting', 'started_at': time.time(),
                                'added': 0, 'changed': 0, 'retired': 0}
        job = self.catalog_job

        def work():
            from . import proxytool
            url = os.environ.get('PROXY_WORKBENCH_SOURCES_URL', SOURCE_CATALOG_URL)
            try:
                job['stage'] = 'downloading'
                # The catalog is fetched by the same bounded, destination-
                # validated owner as a proxy list, with the stored validators so
                # a publisher with nothing new costs a 304 instead of a body.
                # It used to be a plain ``httpx.Client`` that followed redirects
                # anywhere and read the whole answer with no limit, which made
                # this the one route in the app that could be pointed wherever.
                current = self.source_document()
                state = self.read_source_catalog_cache()
                answer = asyncio.run(proxytool.fetch_catalog(
                    url, current=current, allow_private_sources=False,
                    etag=state.get('etag'), last_modified=state.get('last_modified')))
                if answer.get('state') == 'not_modified':
                    job.update(running=False, stage='done', not_modified=True, error=None)
                    return
                job['stage'] = 'validating'
                incoming = answer['catalog']
                if not isinstance(incoming, dict):
                    raise ValueError('Каталог источников недоступен.')
                diff = source_catalog.catalog_diff(current, incoming)
                core.atomic(self.data/self.CATALOG_FILE, json.dumps(incoming, ensure_ascii=False))
                self._catalog_cache = incoming
                core.atomic(self.data/self.CATALOG_STATE_FILE, json.dumps(
                    {'etag': answer.get('etag'), 'last_modified': answer.get('last_modified'),
                     'body_sha256': answer.get('body_sha256'),
                     'fetched_at': time.time()}, ensure_ascii=False))
                job.update(running=False, stage='done', error=None, **diff)
            except Exception as exc:
                reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                job.update(running=False, stage='error', error=reason or type(exc).__name__)
        threading.Thread(target=work, daemon=True).start()
        return dict(self.catalog_job)

    def catalog_update_status(self):
        with self.mutex:
            return dict(self.catalog_job)

    def export_settings(self, payload):
        """Validate a settings backup without persisting the submitted form."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект настроек.')
        return self._prepare_settings(payload)

    def _import_candidate(self, current, incoming):
        supported = current.keys() - {'settings_version'}
        if not isinstance(incoming, dict) or supported.isdisjoint(incoming):
            raise ValueError(INVALID_SETTINGS_FILE)
        version = incoming.get('settings_version', 3)
        if type(version) is not int or version not in (1, 2, 3):
            raise ValueError(INVALID_SETTINGS_FILE)
        merged = {**current, **incoming, 'settings_version': 3}
        if 'sources' not in incoming:
            merged.pop('sources_edited', None)
        for key in ('reputation', 'anonymity', 'speedtest'):
            if key in incoming:
                merged[key] = {**current[key], **incoming[key]}
        # A complete legacy speed test has an automatic timeout. Restoring
        # it must not inherit a custom deadline from the current settings.
        speed = incoming.get('speedtest') or {}
        if 'url' in speed and 'max_bytes' in speed and 'timeout_s' not in speed:
            merged['speedtest'].pop('timeout_s', None)

        # The legacy URL list and a modern catalog selection describe the same
        # field. Migrate a flat list on its own so the current selection cannot
        # override it. A file omitting both inherits both without migration.
        if 'sources' in incoming:
            disabled = incoming.get('download_disabled_ids', [])
            if not isinstance(disabled, list) or any(not isinstance(value, str) for value in disabled):
                raise ValueError(INVALID_SETTINGS_FILE)
            sources = incoming['sources']
            if isinstance(sources, dict):
                sources = sources.get('sources')
            if not isinstance(sources, list) or len(sources) > 5000:
                raise ValueError(INVALID_SETTINGS_FILE)
            for spec in sources:
                core.source_spec(spec)
            merged['sources'] = sources
        if 'source_selection' in incoming:
            selection = incoming['source_selection']
            if not isinstance(selection, dict) or not selection:
                raise ValueError(INVALID_SETTINGS_FILE)
            if 'sources' not in incoming:
                selection = {**current['source_selection'], **selection}
                incoming = dict(incoming, source_selection=selection)
            if 'selected_ids' not in selection:
                raise ValueError(INVALID_SETTINGS_FILE)
        if 'sources' in incoming or 'source_selection' in incoming:
            migrated = source_catalog.migrate_settings(incoming, self.source_document())
            if version < 3 or 'source_selection' not in incoming or 'sources' not in incoming:
                merged['source_selection'] = migrated['source_selection']
                merged['sources'] = migrated['sources']
        return self._prepare_settings(merged)

    def _settings_import_state(self):
        current, _legacy = self._read_settings()
        try:
            side = (self.data / 'denylist.txt').read_text(encoding='utf-8')
        except FileNotFoundError:
            side = None
        return current, side

    def _settings_import_token(self, current, side, candidate, sync_denylist):
        # Bind the confirmation to both normalized documents and the actual
        # denylist used by the worker without retaining files or pending plans.
        state = json.dumps([current, side, candidate, sync_denylist], sort_keys=True,
                           ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        return hmac.digest(self.settings_import_key, state.encode(), 'sha256').hex()

    def settings_import(self, payload, *, apply=False):
        if not isinstance(payload, dict):
            raise ValueError(INVALID_SETTINGS_FILE)
        incoming = payload.get('settings')
        current, side = self._settings_import_state()
        try:
            candidate = self._import_candidate(current, incoming)
            sync_denylist = 'denylist' in incoming and candidate['denylist'] != (side or '')
            token = self._settings_import_token(current, side, candidate, sync_denylist)
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError, OverflowError):
            raise ValueError(INVALID_SETTINGS_FILE) from None

        changes = _settings_changes(current, candidate)
        if sync_denylist and candidate['denylist'] == current['denylist']:
            changes.extend(_settings_changes({'denylist': side or ''}, candidate))
        if not apply:
            return dict(changes=changes, preview_token=token)

        expected = payload.get('preview_token')
        if not isinstance(expected, str) or not expected.isascii() or not hmac.compare_digest(expected, token):
            raise SettingsImportChanged()
        if not changes:
            return current

        try:
            with self.mutex, _settings_lock(self.data):
                if self._settings_import_state() != (current, side):
                    raise SettingsImportChanged()
                _write_imported_settings(self.data, candidate, sync_denylist, side)
        except OSError:
            raise ValueError('Не удалось записать настройки. Проверьте доступ к папке data.') from None
        return candidate

    def snapshot(self, now=None):
        """The pinned current generation, read without the writer lock."""
        return read_snapshot(self.data, now=now)

    def _publication_stamp(self):
        """Read the pointer each time. Cache only a bounded named generation."""
        exports = self.data/'exports'
        generation = core.current_generation_name(exports)
        if not generation:
            return None
        base = exports/'generations'/generation
        marks = []
        for name, limit in (('ranked.json', 192 * 1024 * 1024), ('status.json', 2 * 1024 * 1024)):
            try:
                # A permission change must also make a cached export unavailable.
                with (base/name).open('rb') as handle:
                    info = os.fstat(handle.fileno())
            except (OSError, ValueError):
                return None
            if info.st_size > limit:
                return None
            marks.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        return generation, tuple(marks)

    def _publication(self, now=None):
        """One coherent read for the table, status and download routes.

        Never retain the rows or their samples. A publication's membership is
        immutable, but the effective status changes at individual deadlines.
        The lock coordinates readers only and never waits on the worker.
        """
        with self._publication_lock:
            stamp = self._publication_stamp()
            moment = time.time() if now is None else now
            saved_stamp, saved = self._publication_cache
            if (stamp is not None and stamp == saved_stamp and saved is not None
                    and saved.evaluated_at <= moment < saved.next_change):
                return saved, saved.report(moment)
            self._publication_cache = (None, None)
            snapshot = self.snapshot(now=moment)
            moment = time.time() if now is None else now
            current = self._summarize_publication(snapshot, moment)
            if (stamp is not None and snapshot.state == SNAPSHOT_OK and stamp[0] == snapshot.generation
                    and len(snapshot.rows) <= MAX_INDEXED_RESULTS
                    and sum(map(len, current.visible)) <= MAX_INDEXED_ADDRESS_CHARS
                    and self._publication_stamp() == stamp):
                self._publication_cache = (stamp, current)
            return current, current.report(moment)

    def export_status(self, snapshot=None, now=None):
        """A caller with a pinned snapshot always gets that snapshot's verdict."""
        if snapshot is None:
            return self._publication(now)[1]
        moment = time.time() if now is None else now
        return self._summarize_publication(snapshot, moment).report(moment)

    def _summarize_publication(self, snapshot, now):
        status = dict(snapshot.status)
        if not status:
            if snapshot.state in (SNAPSHOT_BROKEN, SNAPSHOT_MISSING):
                status = dict(state='error', state_detail=snapshot.detail or 'no_snapshot',
                              published=False, reader_state=snapshot.state, available=0,
                              expired_count=0, stale=False, empty_export=False)
            return _Publication(snapshot.state, snapshot.generation, status, now)
        policy = self.snapshot_policy(status)
        scope, access = self.snapshot_scope(status), self.snapshot_access()
        context = dict(published_at=status.get('generated_at'), generation=snapshot.generation)
        # Keep publication totals separate from today's freshness verdict.
        for key in ('state', 'checked', 'passed'):
            status['published_' + key] = status.get(key)
        compact = admission.current_publication(snapshot.rows, scope, access, policy, now, **context)
        if compact is not None:
            summary, deadlines = compact
            status.update(summary)
            admitted_rows = snapshot.rows
            next_change = min(deadlines)
        else:
            selection = admission.select(snapshot.rows, scope, access, policy, now, **context)
            status.update(selection.as_status())
            admitted_rows = selection.admitted
            deadlines = []
            next_change = math.inf
            for item in selection.admissions:
                if item.admitted:
                    deadlines.append(item.valid_until)
                # Rejected rows can change their reason at a time boundary too.
                if item.valid_until is not None and item.valid_until > now:
                    next_change = min(next_change, item.valid_until)
                if item.time_state == admission.TIME_FUTURE:
                    next_change = min(next_change, item.checked_at - policy.future_tolerance_seconds)
        status['available'] = status['admitted']
        status['expired_count'] = sum(n for reason, n in status['admission_counts'].items()
                                      if reason in admission.TIME_REASONS)
        status['rows_total'] = len(snapshot.rows)
        status['stale'] = status['state'] == admission.SELECTION_STALE or (
            status['state'] == admission.SELECTION_EMPTY and status['state_detail'] == admission.DETAIL_ALL_FAILED)
        status['empty_export'] = status['state'] == admission.SELECTION_EMPTY
        status['reader_state'] = snapshot.state
        status['published'] = snapshot.state in (SNAPSHOT_OK, SNAPSHOT_LEGACY)
        if not status['published']:
            status['state'] = 'error'
            status['state_detail'] = snapshot.detail or 'pointer_unreadable'
            status['stale'] = False
        visible = frozenset(row['proxy'] for row in snapshot.rows
                            if isinstance(row, dict) and isinstance(row.get('proxy'), str) and row['proxy'])
        admitted = visible if not status['rejected'] else frozenset(
            row['proxy'] for row in admitted_rows if isinstance(row.get('proxy'), str))
        return _Publication(snapshot.state, snapshot.generation, status, now,
                            visible, tuple(sorted(deadlines)), next_change, admitted)

    def snapshot_scope(self, status):
        profile = status.get('profile') if isinstance(status, dict) else None
        return admission.Scope(collection_id=str((status or {}).get('collection_id') or 'default'),
                               profile_id=str(profile or ''), profile_revision=1,
                               network_id=str((status or {}).get('request_profile_digest') or 'default'))

    def snapshot_access(self):
        return admission.Access(access_id='default', access_revision=1)

    def snapshot_policy(self, status):
        """Admission policy of a published snapshot, from its own status."""
        max_age = (status or {}).get('max_age_seconds')
        try:
            max_age = float(max_age)
        except (TypeError, ValueError):
            max_age = admission.DEFAULT_MAX_AGE_SECONDS
        if not math.isfinite(max_age) or max_age <= 0:
            max_age = admission.DEFAULT_MAX_AGE_SECONDS
        scope = (status or {}).get('scope') or {}
        countries = frozenset(code for code in (scope.get('countries') or []) if isinstance(code, str))
        protocol = scope.get('protocol')
        return admission.Policy(max_age_seconds=max_age,
                                min_success=float((status or {}).get('min_success') or 2/3),
                                min_anonymity=str((status or {}).get('min_anonymity') or 'any'),
                                strict=bool(((status or {}).get('reputation') or {}).get('strict')),
                                protocol=protocol if protocol in core.PROTOCOLS else None,
                                countries=countries,
                                country_criterion=_snapshot_country_filter(status or {}),
                                exclude_hosting=bool(scope.get('exclude_hosting')),
                                max_latency_ms=(float(scope['max_latency'])
                                                if isinstance(scope.get('max_latency'), (int, float)) else None),
                                allow_missing_identity=True)

    def export_downloads(self, status=None):
        """Advertise files only for a coherent, non-stale published snapshot."""
        status = self.export_status() if status is None else status
        if not status or not status.get('published') or status.get('state') == 'error' or status.get('stale'):
            return []
        return [name for name in DOWNLOADS
                if core.export_file(self.data/'exports', name, generation=status.get('generation')).is_file()]


    @staticmethod
    def _gateway_addresses():
        # Comparing the whole mapping also detects an adapter or subnet
        # change that leaves the selected local IPv4 address untouched.
        return gateway.lan_interfaces(describe=True)

    def preview_gateway_lan(self):
        from .gateway_lan import Preview
        with self.mutex:
            self._gateway_preview = None
            runner = getattr(self, 'gateway', None)
            if (runner is None or runner.lan or not getattr(self, 'gateway_bind', None)
                    or getattr(runner, '_owner_stopping', False) or getattr(self, '_gateway_closing', False)):
                raise ValueError(tr('Сначала запустите локальный шлюз.', 'Start the local gateway first.'))
            addresses = self._gateway_addresses()
            if not addresses:
                raise ValueError(tr('Не найден адрес частной сети.', 'No private network address is available.'))
            grants = {host: secrets.token_urlsafe(24) for host in addresses}
            preview = Preview(grants, time.monotonic() + 60, runner, addresses, runner.port,
                              time.time(), getattr(runner, '_lan_epoch', 0))
            self._gateway_preview = preview
            runner._lan_review = (preview.deadline, addresses, self._gateway_addresses)
            choices = []
            for host, confirmation in grants.items():
                info = addresses.get(host) if isinstance(addresses, dict) else None
                choices.append(dict(address=host, adapter=info.name if info else None,
                                    network=info.network if info else None, confirmation=confirmation))
            result = dict(interfaces=choices, port=runner.port)
            if len(choices) == 1:  # Existing single-address clients.
                result.update(address=choices[0]['address'], confirmation=choices[0]['confirmation'])
            return result

    def toggle_gateway_lan(self, payload):
        if not isinstance(payload, dict) or type(payload.get('enabled')) is not bool:
            raise ValueError('enabled')
        with self.mutex:
            runner = getattr(self, 'gateway', None)
            preview = getattr(self, '_gateway_preview', None)
            if not payload['enabled'] and set(payload) == {'enabled', 'cancel'}:
                # Dismissing an old dialog must never close another tab's listener.
                if preview and payload['cancel'] in preview.grants.values():
                    self._gateway_preview = None
                    preview.runner._lan_review = None
                return dict(cancelled=True)
            self._gateway_preview = None
            if preview:
                preview.runner._lan_review = None
            if payload['enabled']:
                address = payload.get('address')
                if preview and len(preview.grants) == 1 and 'address' not in payload:
                    address = next(iter(preview.grants))
                if (not preview or set(payload) - {'enabled', 'confirmation', 'address'}
                        or not isinstance(address, str) or address not in preview.grants
                        or payload.get('confirmation') != preview.grants[address]
                        or runner is not preview.runner or runner.lan or runner.port != preview.port
                        or self.gateway_bind.get('port') != preview.port
                        or getattr(runner, '_owner_stopping', False) or getattr(self, '_gateway_closing', False)
                        or preview.addresses != self._gateway_addresses()
                        or not gateway_recovery.review_current(preview, time.monotonic())):
                    raise ValueError(tr('Подтвердите доступ к текущей сети ещё раз.',
                                        'Confirm access to the current network again.'))
                self.stop_gateway()
                try:
                    self._open_gateway(preview.addresses, interface=address, review=preview)
                except (OSError, ValueError, RuntimeError):
                    if self.gateway is None:
                        self._open_gateway()
                    raise
            elif set(payload) != {'enabled'}:
                raise ValueError('enabled')
            elif runner is not None and runner.lan:
                self.stop_gateway()
                self._open_gateway()
            self.live_state.wake()
            return dict(enabled=payload['enabled'])

    def _gateway_notice(self, code, port):
        self._gateway_recovery = dict(code=code, port=port, at=time.time())
        self.live_state.wake()

    def system_proxy_action(self, payload):
        return self.system_proxy.action(payload)

    def gateway_network_changed(self, watcher=None):
        self._restart_gateway('network', watcher)

    def gateway_woke(self):
        self._restart_gateway('wake')

    def _restart_gateway(self, reason, watcher=None):
        """Restart only the currently owned listener, always on loopback."""
        if getattr(self, 'system_proxy', None) is not None:
            self.system_proxy.stop()
        with self.mutex:
            if watcher is not None and watcher is not getattr(self, '_gateway_watch', None):
                return
            self._gateway_preview = None
            if watcher is not None and reason == 'network':
                try:
                    from .vpn_wake import interrupt
                    interrupt(self, 'network')
                except Exception:
                    # DeliveryGuard keeps delivery blocked on failure. Still
                    # revoke the independent LAN grant, without logging secrets.
                    import logging
                    logging.getLogger(__name__).error('vpn_interrupt_failed')
            runner = getattr(self, 'gateway', None)
            if runner is None or getattr(self, '_gateway_closing', False):
                return
            # A native wake, a clock gap and a route change may describe the
            # same transition. A live LAN grant is always revoked first.
            # Some monotonic clocks pause during sleep. A long sleep must
            # never be mistaken for a second notification of the same wake.
            age = time.time() - getattr(self, '_gateway_restarted', -math.inf)
            recent = 0 <= age < gateway_recovery.COALESCE_SECONDS
            if recent and not runner.lan and reason != 'failure':
                return
            try:
                self.stop_gateway(recovering=True)
            except ValueError:
                self._gateway_notice('stalled', runner.port)
                return
            # Stop can arrive while shutdown is draining under this lock,
            # or have timed out earlier while the loop was unresponsive.
            if getattr(runner, '_owner_stopping', False):
                return
            if runner.lan:
                self._gateway_network_reset = True
            if reason == 'failure' and recent:
                # A replacement that failed immediately needs operator
                # attention instead of an endless restart loop.
                self._gateway_notice('failed', runner.port)
                return
            try:
                self._open_gateway()
            except ValueError:
                return  # The bind failure already carries the attempted port.
            self._gateway_restarted = time.time()
            self._gateway_notice(reason, self.gateway.port)

    def _watch_gateway(self, runner, stop, addresses):
        heartbeat = gateway_recovery.Heartbeat()
        while not stop.wait(gateway_recovery.CHECK_INTERVAL):
            if addresses:
                try:
                    current = self._gateway_addresses()
                except (OSError, ValueError):
                    current = ()
                if current != addresses:
                    self.gateway_network_changed(stop)
                    continue
            result = heartbeat.check(runner)
            if result == 'failure':
                self._restart_gateway(result, stop)
            elif result == 'stalled':
                with self.mutex:
                    if not stop.is_set() and (getattr(self, '_gateway_recovery', None) or {}).get('code') != result:
                        self._gateway_notice(result, runner.port)

    def recover_gateway(self, payload):
        """Retry the failing local port or explicitly ask the OS for a free one."""
        with self.mutex:
            notice = getattr(self, '_gateway_recovery', None) or {}
            if (not isinstance(payload, dict) or set(payload) != {'port', 'free_port'}
                    or type(payload['port']) is not int or type(payload['free_port']) is not bool
                    or notice.get('code') not in ('occupied', 'failed')
                    or payload['port'] != notice.get('port')
                    or getattr(self, 'gateway', None) is not None
                    or getattr(self, '_gateway_closing', False)):
                raise ValueError(tr('Обновите состояние шлюза.', 'Refresh the gateway status.'))
            self._open_gateway(free_port=payload['free_port'])
            return dict(port=self.gateway.port, address=self.gateway_state()['address'])

    def local_gateway_profile(self, payload):
        """Export the actual local socket only. Never copy a gateway credential."""
        with self.mutex:
            runner = getattr(self, 'gateway', None)
            if (not isinstance(payload, dict) or set(payload) != {'kind', 'port'}
                    or type(payload['port']) is not int or payload['kind'] not in ('pac', 'clash')
                    or not runner or runner.port != payload['port'] or runner.lan
                    or runner.listen_host != '127.0.0.1' or not runner.thread.is_alive()
                    or not runner.server.is_serving()
                    or getattr(self, '_gateway_closing', False)):
                raise ValueError(tr('Обновите состояние шлюза.', 'Refresh the gateway status.'))
            return dict(text=gateway_recovery.local_profile(runner.port, payload['kind']))

    def _reserved_group_ports(self):
        # Called from a group listener thread. Never wait for the UI's
        # lifecycle lock while another thread may be shutting down a listener.
        return {p for p in (getattr(getattr(self, 'gateway', None), 'port', None),
                            getattr(self.personal.listener, 'port', None),
                            getattr(self, '_gui_port', None), getattr(self, '_api_port', None)) if p}

    def groups(self):
        from .group_ports import GroupPorts, GroupPortError
        with self.mutex:
            if getattr(self, '_gateway_closing', False):
                raise GroupPortError('closed')
            if self.group_ports is None:
                self.group_ports = GroupPorts(self.data, other_ports=self._reserved_group_ports)
            return self.group_ports

    def group_network_lab(self):
        from .group_network_lab import GroupNetworkLab

        with self.mutex:
            groups = self.groups()
            if self._group_lab is None:
                self._group_lab = GroupNetworkLab(groups)
            return self._group_lab

    def gateway_connections(self, payload):
        """One listener per request. Never hold a desktop lock across the loop wait."""
        if payload == {'action': 'groups'}:
            groups = self.group_ports
            return dict(groups=groups.active_groups(include_binding=True) if groups else [])
        action = payload.get('action')
        target = payload.get('gateway')
        if action not in ('list', 'applications', 'close', 'preview') or target not in ('pool', 'private', 'group'):
            raise ValueError
        fields = {'gateway', 'action'}
        if target == 'group':
            fields.add('group_id')
            group_id = payload.get('group_id')
            if not isinstance(group_id, str) or not re.fullmatch('[a-f0-9]{16}', group_id):
                raise ValueError
        if action == 'preview':
            address, binding = payload.get('target'), payload.get('binding')
            if (target != 'group' or set(payload) != fields | {'binding', 'target'}
                    or type(binding) is not str or not re.fullmatch('[a-f0-9]{32}', binding)
                    or type(address) is not str or not 1 <= len(address) <= 254 or '/' in address):
                raise ValueError
            groups = self.group_ports
            return dict(decision=groups.preview_route(group_id, binding, address) if groups else None)
        if action == 'close':
            fields.update(('id', 'confirm'))
            identity = payload.get('id')
            if (payload.get('confirm') is not True or not isinstance(identity, str)
                    or not re.fullmatch('[a-f0-9]{32}', identity)):
                raise ValueError
        if set(payload) != fields:
            raise ValueError

        if target == 'group':
            listener = self.group_ports
            args = (group_id,)
        else:
            args = ()
            if target == 'private':
                with self.personal.lock:
                    listener = self.personal.listener
            else:
                with self.mutex:
                    listener = getattr(self, 'gateway', None)
        if action == 'close':
            return dict(closed=bool(listener and listener.close_connection(*args, identity)))
        options = dict(applications=True) if action == 'applications' else {}
        result = dict(connections=listener.live_connections(*args, **options) if listener else [])
        if target == 'group':
            result['binding'] = listener.route_binding(group_id) if listener else None
        return result

    def gateway_traffic(self):
        runner = getattr(self, 'gateway', None)
        result = dict(pool=runner.gateway.traffic_snapshot(include_proxies=True) if runner else None,
                      private=None)
        with self.personal.lock:
            listener = self.personal.listener
            if listener:
                result['private'] = listener.gateway.traffic_snapshot()
        return result

    def gateway_state(self, published=None):
        """Everything the connect page needs, and nothing it must not publish.

        The QR and the copy address carry the gateway password only.  The GUI
        session token and the API token are different identities (defect 18,
        F17) and must never appear here, in a file, or in a log.
        """
        runner = getattr(self, 'gateway', None)
        if runner is None:
            return None
        snapshot = runner.server.gateway.pool.snapshot(top=5)
        host = getattr(runner, 'display_host', '127.0.0.1')
        bind_host = getattr(runner, 'host', '127.0.0.1')
        address = f'[{host}]:{runner.port}' if ':' in host else f'{host}:{runner.port}'
        token = getattr(runner, 'token', None)
        # A phone can use the QR only when the listener is reachable beyond
        # this computer.  The question is answered by the listener itself, not
        # by the address that was asked for: `--lan` with the default address
        # listens on the wildcard, so `runner.host` is still `127.0.0.1` while
        # the socket is already in the network -- and a QR that refuses to
        # appear for a listener a phone can reach is the exact lie F17 is
        # about.  `reachable_from_lan` is `bind.lan and not bind.local and
        # token`, so a passwordless LAN listener is not advertised either.
        listen_host = getattr(runner, 'listen_host', bind_host)
        mobile_ready = bool(getattr(runner.gateway, 'reachable_from_lan', False))
        copy_address = address
        if token:
            copy_address = f'http://workbench:{quote(token, safe="")}@{address}'
        published = self.export_status() if published is None else published
        binding = dict(generation=published.get('generation'),
                       published_at=published.get('published_at') or published.get('generated_at'),
                       expires_at=published.get('expires_at'),
                       state=published.get('state'), state_detail=published.get('state_detail'),
                       state_detail_label=state_detail_text(published.get('state_detail')),
                       scope=published.get('scope') or {},
                       available=published.get('available', 0))
        return dict(snapshot, address=address, copy_address=copy_address, bind_host=bind_host,
                    listen_host=listen_host, lan=bool(getattr(runner, 'lan', False)),
                    lan_reset=bool(getattr(self, '_gateway_network_reset', False)),
                    mobile_ready=mobile_ready, udp_supported=False,
                    username='workbench' if token else None,
                    password=token if token else None, proxies=snapshot['available'],
                    binding=binding, transport=['http', 'socks5'],
                    probe_note=tr('Лента и быстрый тест — это пробы Workbench, а не трафик вашего клиента.',
                                  'The live feed and the quick test are Workbench probes, not your client traffic.'),
                    disconnect_hint=tr('Отключение: уберите прокси в приложении или остановите ротирующий прокси.',
                                       'To disconnect: remove the proxy in your app, or stop the rotating proxy.'))

    def _open_gateway(self, addresses=(), *, interface=None, password=None, free_port=False, review=None):
        """Caller holds the lifecycle lock. A normal start is always local."""
        bind = getattr(self, 'gateway_bind', None)
        if not bind or getattr(self, '_gateway_closing', False):
            raise ValueError('Ротирующий прокси отключён при запуске приложения (--no-gateway).')
        options = {}
        if addresses:
            if interface is None and len(addresses) == 1:
                interface = next(iter(addresses))
            if interface is None:
                raise ValueError(tr('Укажите адрес адаптера через --gateway-interface.',
                                    'Choose an adapter address with --gateway-interface.'))
            def validate_scope():
                if (interface not in addresses or addresses != self._gateway_addresses()
                        or (review and not gateway_recovery.review_current(review))):
                    raise ValueError(tr('Адрес сети изменился.', 'The network address has changed.'))

            validate_scope()
            if isinstance(addresses, dict):
                options['lan_check'] = validate_scope
            password = password or gateway.new_gateway_token()
        try:
            runner = gateway.Background(self.data, bind['host'], 0 if free_port else bind['port'],
                                        token=password or self.gateway_token,
                                        binding=self.gateway_binding(), lan=bool(addresses), interface=interface,
                                        **options)
        except (OSError, ValueError, RuntimeError) as exc:
            port = bind['port']
            occupied = not free_port and gateway_recovery.port_busy(exc)
            self._gateway_notice('occupied' if occupied else 'failed', port)
            if occupied:
                raise ValueError(tr(f'Порт {port} занят. Шлюз не запущен.',
                                    f'Port {port} is in use. The gateway did not start.')) from None
            raise ValueError(tr('Не удалось запустить шлюз. Проверьте порт и адрес.',
                                'Could not start the gateway. Check the port and address.')) from None
        self._gateway_recovery = None
        self._gateway_restarted = -math.inf
        self.gateway = runner
        bind['port'] = runner.port
        if addresses:
            self._local_gateway_token, self.gateway_token = self.gateway_token, password
            self._gateway_network_reset = False
        self._gateway_watch = threading.Event()
        try:
            # Pool loading and binding can take time. Revalidate before
            # publishing the password, and retire a stale listener immediately.
            if addresses:
                try:
                    validate_scope()
                except (ValueError, OSError):
                    self.stop_gateway()
                    raise
            threading.Thread(target=self._watch_gateway, args=(runner, self._gateway_watch, addresses),
                             daemon=True, name='gateway-health').start()
            if 'lan_check' in options:
                runner._lan_tick = time.time()
                runner.gateway.lan_active = lambda: gateway_recovery.lan_current(runner)
        except RuntimeError:
            self.stop_gateway()
            self._gateway_notice('failed', bind['port'])
            raise ValueError('Не удалось запустить наблюдение за сетью.') from None
        self.live_state.wake()

    def start_gateway(self):
        with self.mutex:
            if getattr(self, 'gateway', None) is None:
                self._open_gateway()
            return self.gateway_state()

    def stop_gateway(self, *, recovering=False):
        """A stop revokes LAN approval. Restarting never reopens a shared socket."""
        # Publish manual intent before waiting behind an in-progress recovery.
        # The marker belongs to this listener only. A new Start is independent.
        requested = None if recovering else getattr(self, 'gateway', None)
        if requested is not None:
            requested._owner_stopping = True
        with self.mutex:
            runner = getattr(self, 'gateway', None)
            if runner is None:
                if requested is not None and getattr(requested, '_closed', False):
                    return dict(stopped=True, address=None)
                raise ValueError('Ротирующий прокси не запущен.')
            if not recovering:
                runner._owner_stopping = True
            self._gateway_preview = None
            try:
                gateway_recovery.close_runner(runner)
            except Exception:
                raise ValueError('Не удалось остановить ротирующий прокси.') from None
            if getattr(self, '_gateway_watch', None) is not None:
                self._gateway_watch.set()
                self._gateway_watch = None
                if runner.lan:
                    self.gateway_token = self._local_gateway_token
            self.gateway = None
            self._gateway_recovery = None
            self.live_state.wake()
        return dict(stopped=True, address=None)

    def prune_sources(self, payload):
        """Drop sources that delivered only non-working fresh profile checks."""
        settings = validate(payload)
        catalog = self.source_document()
        aliases = source_catalog.legacy_aliases(catalog)
        materialized = source_catalog.migrate_settings(settings, catalog)
        if materialized.get('sources') != settings.get('sources'):
            # A legacy client (or the editable URL list) can submit new URLs
            # alongside an older catalog selection. Honor that explicit list.
            legacy = dict(settings)
            previous_selection = legacy.pop('source_selection', {})
            legacy['download_disabled_ids'] = previous_selection.get('download_disabled_ids', [])
            settings = source_catalog.migrate_settings(legacy, catalog)
        status = read_json(core.export_file(self.data/'exports', 'status.json'), {})
        if status.get('stale') or status.get('state') in ('error', 'stale'):
            quality = {}
        else:
            quality = status.get('source_quality') or {}
        dead = [source for source in settings['sources']
                if (stats := quality.get(aliases.get(source)) or quality.get(core.source_key(source)))
                and stats.get('checked', 0) >= PRUNE_MIN_CHECKED
                and not stats.get('passed')]
        settings['sources'] = [source for source in settings['sources'] if source not in dead]
        dead_ids = [aliases.get(source) or source_catalog.custom_id(source) for source in dead]
        settings = source_management.remove_sources(settings, dead_ids, catalog)
        saved = self.save(settings)
        return dict(settings=saved, removed=[public_source(source) for source in dead])

    def update_sources(self, payload):
        """Add sources that were published after this version; never re-adds removed built-ins."""
        settings = validate(payload)
        try:
            response = httpx.get(os.environ.get('PROXY_WORKBENCH_SOURCES_URL', SOURCES_URL), timeout=20,
                                 follow_redirects=False, trust_env=False)
            response.raise_for_status()
            if len(response.content) > 1_000_000:
                raise ValueError
            latest = response.json()
            if not isinstance(latest, list):
                raise ValueError
            latest = [source for source in latest if isinstance(source, str)]
            for source in latest:
                core.source_spec(source)
        except (httpx.HTTPError, ValueError):
            raise ValueError('Не удалось получить список источников с GitHub.') from None
        bundled = set(defaults()['sources'])
        known = set(settings['sources'])
        added = [source for source in latest if source not in bundled and source not in known]
        settings['sources'] = settings['sources'] + added
        settings['sources_edited'] = True
        saved = self.save(settings)
        return dict(settings=saved, added=[public_source(source) for source in added])

    def running(self):
        return self._pending_rechecks.active or (
            self.process is not None and (self.process.poll() is None or self.log_handle is not None))

    @contextmanager
    def data_lock(self):
        with self.mutex:
            with exclusive_lock(self.data/'workbench.lock'):
                yield

    def start(self, payload, max_selection=MAX_SELECTION):
        with self.mutex:
            if not isinstance(payload, dict):
                raise ValueError('Ожидается JSON объект.')
            if self.running():
                raise ValueError('Проверка уже идёт. Сначала остановите её.')
            action = payload.get('action', 'run')
            if action not in ('run', 'scan', 'recheck', 'recheck_passing', 'collect', 'export'):
                raise ValueError('Неизвестное действие.')

            selection = None
            export_query = ''
            export_hosting = ''
            export_quick = ''
            if action == 'export':
                if any(isinstance(source, dict) and (source.get('network_type') or 'stable_only' in source)
                       for source in (payload, payload.get('settings'), payload.get('query'))):
                    raise ValueError('Передайте фильтры в условиях текущей выборки.')
                # The worker does not read notes or network facts. Resolve the matching
                # addresses locally, before creating any job or writing files.
                if 'result_query' in payload:
                    if 'selection' in payload or not payload.get('scope_digest'):
                        raise ValueError('Обновите таблицу перед экспортом выборки.')
                    matching = self.resolve_scope(dict(scope='all_matching', query=payload['result_query'],
                                                       scope_digest=payload['scope_digest']))
                    if not matching:
                        raise ValueError('В этой выборке нет строк для экспорта.')
                    payload = dict(payload, selection=matching)
                    max_selection = MAX_BULK_SELECTION
                if 'selection' in payload:
                    values = payload.get('selection')
                    if not isinstance(values, list) or not 1 <= len(values) <= max_selection:
                        raise ValueError(f'Выберите от 1 до {max_selection} прокси для экспорта.')
                    selection = []
                    seen = set()
                    for value in values:
                        if not isinstance(value, str):
                            raise ValueError('Выбран список содержит некорректный адрес прокси.')
                        normalized = core.normalize(value)
                        if normalized is None:
                            raise ValueError('Нужен публичный IP-адрес, порт и протокол без логина или пароля.')
                        if normalized not in seen:
                            seen.add(normalized)
                            selection.append(normalized)
                export_query = payload.get('q', '')
                if not isinstance(export_query, str) or len(export_query) > 100:
                    raise ValueError('Поиск экспорта слишком длинный: максимум 100 символов.')
                export_query = export_query.strip()
                export_hosting = normalize_hosting_filter(payload.get('hosting', ''))
                export_quick = payload.get('quick', '')
                if export_quick not in http_outcomes.QUICK_FILTERS:
                    raise ValueError('Неверный быстрый фильтр экспорта.')
                export_basis = payload.get('country_basis', 'endpoint')
                export_unknown = payload.get('country_unknown', 'exclude')
                if export_basis not in COUNTRY_BASES or export_unknown not in COUNTRY_UNKNOWNS:
                    raise ValueError('Проверьте правила отбора по стране.')
                try:
                    active_profile = (self.data/'last-profile.txt').read_text(encoding='utf-8').strip()
                except (OSError, UnicodeError):
                    active_profile = ''
                if not active_profile or not (self.data/'proxies.sqlite3').is_file():
                    raise ValueError('Сначала запустите проверку.')
                try:
                    db = sqlite3.connect((self.data/'proxies.sqlite3').as_uri()+'?mode=ro', uri=True, timeout=2)
                    try:
                        active = db.execute('SELECT 1 FROM profiles WHERE id=?', (active_profile,)).fetchone()
                    finally:
                        db.close()
                except sqlite3.Error:
                    raise ValueError('Не удалось прочитать активный профиль. Перезапустите проверку.') from None
                if active is None:
                    raise ValueError('Активный профиль не найден. Сначала запустите проверку.')
            elif 'selection' in payload:
                raise ValueError('Выбранные адреса можно экспортировать только действием export.')

            submitted = payload.get('settings')
            if action == 'export':
                # Export controls are deliberately transient. Only scans and collection
                # update the settings that define the next profile.
                settings = validate(self.settings() if submitted is None else submitted)
                if 'hosting' in payload:
                    settings['exclude_hosting'] = export_hosting == 'hide'
                if selection is not None:
                    if 'result_query' in payload and settings['top'] > 0:
                        selection = selection[:settings['top']]
                    settings['top'] = 0
            elif payload.get('quick_start') is True:
                # A wizard run writes the normal transient worker inputs and
                # profile, but never replaces the user's form or local rules.
                if action != 'run' or not isinstance(submitted, dict):
                    raise ValueError('Quick start requires a run with settings.')
                saved = self._read_settings()[0]
                settings = self._prepare_settings(submitted)
                if not settings['want']:
                    raise ValueError('Quick start requires a positive goal.')
                settings['watch'] = 0
                settings['use_sources'] = settings['use_sources'] and saved['use_sources']
                catalog = self.source_document()
                enabled = source_catalog.selection_ids(saved)
                if payload.get('quick_all_sources') is not True:
                    quick = next((s for s in catalog['sets'] if s['id'] == 'quick'), None)
                    members = set(source_catalog.set_members(quick)) if quick else set()
                    enabled = [key for key in enabled if key in members]
                selection_doc = dict(saved['source_selection'], selected_ids=enabled)
                allowed = source_catalog.migrate_settings(
                    dict(saved, source_selection=selection_doc), catalog, upgrade_defaults=False)
                # The editor may have removed URLs since the last save.
                allowed_specs = set(allowed['sources']).intersection(saved['sources'])
                settings['sources'] = [spec for spec in settings['sources'] if spec in allowed_specs]
                if not settings['sources']:
                    settings['use_sources'] = False
            else:
                settings = self.save(self.settings() if submitted is None else submitted)
            if action in ('run', 'collect') and not settings['proxies'].strip() and (not settings['use_sources'] or not settings['sources']):
                raise ValueError('Включите источники или добавьте свой список прокси.')
            # F02: the scope of the check is decided before the worker starts,
            # and an unknown collection is refused here instead of becoming a
            # scan of something else.  The publication carries the same scope,
            # so the results table and the export agree with the check.
            scope_collection = ''
            if settings['collection']:
                conn = self.read_connection()
                if conn is not None:
                    try:
                        scope_collection = self.require_collection(conn, settings['collection'])
                    finally:
                        conn.close()
                elif settings['collection'] != schema.PUBLIC_COLLECTION_ID:
                    raise ValueError('Коллекция не найдена. Проверьте выбранный список.')

            selection_path = self.data/'gui-selection.json'
            selection_path.unlink(missing_ok=True)
            if selection is not None:
                core.atomic(selection_path, json.dumps(selection, ensure_ascii=False))
            core.atomic(self.data/'gui-targets.json', json.dumps({
                'targets': settings['targets'], 'request_profile': settings['request_profile'],
                'reputation': settings['reputation'], 'anonymity': settings['anonymity'],
                'speedtest': settings['speedtest']}, ensure_ascii=False))
            core.atomic(self.data/'gui-sources.json', json.dumps(settings['sources']))
            core.atomic(self.data/'gui-input.txt', settings['proxies'])
            self.stop_path.unlink(missing_ok=True)
            core.atomic(self.progress_path, json.dumps(dict(phase='starting', checked=0, candidates=0)))
            command = paths.worker_command('scan' if action in ('recheck', 'recheck_passing') else action,
                       '--data', str(self.data), '--config', str(self.data/'gui-targets.json'),
                       '--sources', str(self.data/'gui-sources.json'), '--input', str(self.data/'gui-input.txt'),
                       '--denylist-file', str(self.data/'denylist.txt'),
                       '--progress-file', str(self.progress_path), '--stop-file', str(self.stop_path))
            if action == 'run' and payload.get('quick_start') is True:
                command.extend(['--check-as-collected', '--cancel-on-goal', '--deadline', '180'])
            if selection is not None:
                command.extend(['--selection-file', str(selection_path)])
            if scope_collection and action in ('collect', 'run', 'scan', 'recheck', 'recheck_passing'):
                # A check is a measurement of one collection; the worker reads
                # membership as the candidate set.
                command.extend(['--collection', scope_collection])
            if action == 'export':
                if scope_collection:
                    # The published generation is a statement about the same
                    # collection the check measured.
                    command.extend(['--collection', scope_collection])
                if 'q' in payload:
                    command.extend(['--export-query', export_query])
                if 'hosting' in payload:
                    command.extend(['--export-hosting', export_hosting])
                if 'quick' in payload:
                    command.extend(['--export-quick', export_quick])
                if export_basis != 'endpoint':
                    command.extend(['--country-basis', export_basis])
                if export_unknown != 'exclude':
                    command.extend(['--country-unknown', export_unknown])
            eco_limits = {}
            if getattr(self, 'eco_enabled', False) is True and action in ('run', 'scan', 'recheck', 'recheck_passing'):
                from . import eco
                eco_limits = eco.limits(settings)
            for key in ('attempts', 'timeout', 'connect_timeout', 'workers', 'rate', 'max_bytes', 'source_timeout',
                        'min_success', 'top', 'sort', 'min_anonymity', 'protocol', 'max_latency', 'want', 'watch', 'prefilter'):
                command.extend(['--'+key.replace('_', '-'), str(eco_limits.get(key, settings[key]))])
            command.append('--fail-fast' if settings['fail_fast'] else '--no-fail-fast')
            if settings['detect_protocols']:
                command.append('--detect-protocols')
            if settings['exclude_hosting']:
                command.append('--no-hosting')
            command.extend(['--country', settings['countries']])
            reputation = settings['reputation']
            command.append('--local-denylist' if reputation['local_enabled'] else '--no-local-denylist')
            if reputation['dnsbl_enabled']:
                command.append('--dnsbl')
            for zone in reputation['dnsbl_zones']:
                command.extend(['--dnsbl-zone', zone])
            command.extend(['--reputation-timeout', str(reputation['timeout'])])
            if reputation['strict']:
                command.append('--strict-clean')
            if not settings['use_sources']:
                command.append('--no-sources')
            if action == 'recheck':
                command.append('--recheck')
            if action == 'recheck_passing':
                command.append('--recheck-passing')
            self._pending_rechecks = gui_rechecks.PendingRechecks()
            self.job = dict(id=secrets.token_hex(8), action=action, started_at=time.time(),
                            targets=[dict(name=t.get('name', ''), url=core.public_url(t['url'])) for t in settings['targets']],
                            min_success=settings['min_success'], sort=settings['sort'], top=settings['top'],
                            request_profile=settings['request_profile'], reputation=reputation,
                            anonymity=bool(settings['anonymity']['judge_url']), min_anonymity=settings['min_anonymity'],
                            collection=scope_collection or schema.PUBLIC_COLLECTION_ID,
                            selection_requested=len(selection) if selection is not None else 0)
            if eco_limits:
                self.job['eco'] = eco_limits
            if self.log_handle:
                self.log_handle.close()
            self.log_handle = (self.data/'gui-run.log').open('wb')
            try:
                self.process = subprocess.Popen(command, stdout=self.log_handle, stderr=subprocess.STDOUT,
                                                stdin=subprocess.DEVNULL, cwd=ROOT.parent, env=CHILD_ENV)
            except OSError:
                self.log_handle.close()
                self.log_handle = None
                selection_path.unlink(missing_ok=True)
                raise ValueError('Не удалось запустить проверку.') from None
            # The worker is already running. A failed metadata write must
            # never prevent reaping it and releasing its log and queue.
            self._wait_thread = threading.Thread(target=self._wait, args=(self.process,), daemon=True)
            self._wait_thread.start()
            try:
                core.atomic(self.data/'gui-job.json', json.dumps(self.job))
            except OSError:
                self.job['metadata_error'] = True
            self.live_state.wake()
            return self.job

    def _wait(self, process):
        from .jobs import JobError
        code = process.wait()
        with self.mutex:
            if self.process is not process:
                return
            self.job.update(exit_code=code, finished_at=time.time())
            queue = self._pending_rechecks
            log, self.log_handle = self.log_handle, None
            try:
                try:
                    core.atomic(self.data/'gui-job.json', json.dumps(self.job))
                    (self.data/'gui-selection.json').unlink(missing_ok=True)
                finally:
                    if log:
                        log.close()
            except OSError:
                self.job['metadata_error'] = True
            if (not queue.items or code or self.job.get('metadata_error')
                    or self.job.get('stopping') or getattr(self, '_gateway_closing', False)):
                queue.cancel()
                self.live_state.wake()
                return
            queue.active = True
        self.live_state.wake()
        checked = 0
        try:
            # Do not keep the GUI mutex during network I/O.
            with exclusive_lock(self.data / 'workbench.lock'):
                checked = queue.run(self, MAX_DEFERRED_RECHECKS)
        except (ValueError, RuntimeError, OSError, sqlite3.Error, schema.DbError, JobError):
            # A stale snapshot or another writer leaves the previous verdicts intact.
            pass
        finally:
            with self.mutex:
                queue.done += checked
                queue.active = False
                queue.skipped += len(queue.items) - checked
                queue.items.clear()
                queue.scope = None
            self.live_state.wake()

    def defer_recheck(self, payload):
        with self.mutex:
            queue = self._pending_rechecks
            if (isinstance(payload, dict) and payload.get('op') == 'cancel'
                    and set(payload) == {'op', 'job'} and payload['job'] and payload['job'] == queue.job):
                queue.cancel()
                answer = queue.summary()
            else:
                answer = queue.add(self, payload, MAX_DEFERRED_RECHECKS)
            self.live_state.wake()
            return answer

    def stop(self):
        with self.mutex:
            self._pending_rechecks.cancel()
            if self.running():
                if not self._pending_rechecks.active:
                    core.atomic(self.stop_path, 'stop')
                self.job['stopping'] = True
            return dict(stopping=self.running())

    def geo(self):
        """The offline country database, reloaded when the file changes."""
        path = geoip.default_path(self.data)
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            return None
        if self.geo_cache[0] != stamp:
            try:
                self.geo_cache = (stamp, geoip.CountryDB.from_file(path))
            except (OSError, EOFError, UnicodeError, ValueError):
                self.geo_cache = (stamp, None)
        return self.geo_cache[1]

    def asn(self):
        """The offline provider (ASN) database, reloaded when the file changes."""
        path = geoip.asn_path(self.data)
        try:
            info = path.stat()
            stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        except OSError:
            return None
        if self.asn_cache[0] != stamp:
            try:
                self.asn_cache = (stamp, geoip.AsnDB.from_file(path))
            except (OSError, EOFError, UnicodeError, ValueError):
                self.asn_cache = (stamp, None)
        return self.asn_cache[1]

    def geo_status(self):
        database, providers = self.geo(), self.asn()
        return dict(available=database is not None, ranges=database.size if database else 0,
                    providers=providers is not None, provider_ranges=providers.size if providers else 0,
                    attribution=geoip.ATTRIBUTION)

    def update_geo(self):
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
        # Not under the mutex: the download can take a while and the UI keeps
        # polling. The CLI takes the data-folder lock, so a scan cannot overlap.
        try:
            done = subprocess.run(paths.worker_command('update-geoip', '--data', str(self.data)),
                                  capture_output=True, text=True, timeout=600, cwd=ROOT.parent, stdin=subprocess.DEVNULL,
                                  env=CHILD_ENV)
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError('Не удалось скачать базу стран.') from None
        if done.returncode:
            lines = (done.stderr or done.stdout).strip().splitlines()
            raise ValueError(lines[-1] if lines else 'Не удалось скачать базу стран.')
        return self.geo_status()

    def clear_data(self):
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                with self.data_lock():
                    removed = clear_runtime(self.data, keep_lock=True)
            except RuntimeError as exc:
                raise ValueError(str(exc)) from None
            # The measurement event log is machine runtime data and follows the
            # clear.  Tags, favourites, notes and saved views are user documents
            # and stay, exactly like the settings and the denylist.
            with self._publication_lock:
                self._publication_cache = (None, None)
            self.events_path.unlink(missing_ok=True)
            self.event_seq, self.event_seen, self.events_loaded = {}, set(), False
            return dict(removed=removed)

    def state(self):
        with self.mutex:
            active = self.running()
            export = self.export_status()
            state = dict(running=active, job=dict(self.job),
                         pending_rechecks=self._pending_rechecks.summary(),
                         progress=read_json(self.progress_path, {}),
                         sources=read_json(self.data/'sources-report.json', {}),
                         source_urls=public_sources(read_json(self.data/'gui-sources.json', []), keyed=True),
                         source_keys=[core.source_key(url) for url in read_json(self.data/'gui-sources.json', [])
                                      if isinstance(url, str)],
                         export=export,
                         diagnostic=read_json(core.export_file(self.data/'exports', 'status.json',
                                                                pointer='diagnostic.json'), {}),
                         api=getattr(self, 'api_url', None),
                         gateway=self.gateway_state(published=export),
                         gateway_recovery=getattr(self, '_gateway_recovery', None),
                         downloads=self.export_downloads(export),
                         tags=self.tags_in_use(),
                         views=self.saved_views(),
                         history=self.public_history(10),
                         columns=list(COMPACT_COLUMNS),
                         all_columns=list(ALL_COLUMNS))
            if getattr(self, 'system_proxy', None) is not None:
                state['system_proxy'] = self.system_proxy.status()
            if not active and self.job.get('exit_code', 0) not in (0, 130):
                state['progress']['phase'] = 'error'
            elif not active and state['progress'].get('phase') in ('starting', 'scanning', 'collecting', 'exporting', 'waiting'):
                state['progress']['phase'] = 'interrupted'
            try:
                with (self.data/'gui-run.log').open('rb') as handle:
                    handle.seek(0, 2)
                    handle.seek(max(0, handle.tell()-12000))
                    state['log'] = handle.read().decode('utf-8', errors='replace')
            except OSError:
                state['log'] = ''
            return state

    # -- collections -------------------------------------------------
    #
    # A collection is the scope of a check: the public base, the migrated
    # legacy list and a personal list are different rows of the same table, so
    # choosing one cannot show the others.  Membership is the scope, and a
    # collection with no members yields nothing rather than falling back to
    # every address ever collected.

    def collection_items(self, conn):
        """Every collection with the number of its own members.

        The read connection of the interface is a plain one without a row
        factory, so the columns are read by position.  The SQL is the one the
        schema uses: this is not a second definition of a collection.
        """
        items = []
        for identifier, name, kind, archived_at, members in conn.execute(
                'SELECT c.id, c.name, c.kind, c.archived_at, COUNT(m.endpoint_id) '
                'FROM collections c LEFT JOIN membership m ON m.collection_id = c.id '
                'GROUP BY c.id ORDER BY c.kind, c.name'):
            items.append(dict(id=identifier, name=name, kind=kind, archived=bool(archived_at),
                              members=members))
        items.sort(key=lambda item: (item['archived'], item['kind'], item['name']))
        return items

    @staticmethod
    def collection_member_rows(conn, collection_id):
        """``(endpoint_id, canonical, origin, added_at)`` of exactly one collection."""
        return conn.execute(
            'SELECT e.id, e.canonical, m.origin, m.added_at FROM membership m '
            'JOIN endpoints e ON e.id = m.endpoint_id WHERE m.collection_id = ? '
            'ORDER BY e.canonical', (collection_id,)).fetchall()

    @staticmethod
    def collection_row(conn, collection_id):
        """One collection as a plain row, or None."""
        return conn.execute('SELECT id, name, kind, archived_at FROM collections WHERE id = ?',
                            (collection_id,)).fetchone()

    def collections(self, query=None):
        """The list the interface needs to offer an explicit scope."""
        selected = str((query or {}).get('selected', [''])[0] or '').strip()
        conn = self.read_connection()
        if conn is None:
            return dict(collections=[], selected='', default_id=schema.PUBLIC_COLLECTION_ID)
        try:
            items = self.collection_items(conn)
            if selected and not any(item['id'] == selected for item in items):
                raise ValueError(f'Коллекция не найдена: {selected}')
        finally:
            conn.close()
        return dict(collections=items, selected=selected,
                    default_id=schema.PUBLIC_COLLECTION_ID)

    def require_collection(self, conn, collection_id):
        """One existing, not archived collection or an honest refusal."""
        wanted = str(collection_id or '').strip()
        if not wanted:
            wanted = schema.PUBLIC_COLLECTION_ID
        row = self.collection_row(conn, wanted)
        if row is None or row[3] is not None:
            raise ValueError(f'Коллекция не найдена: {wanted}')
        return wanted

    def compare_collections(self, query):
        """Compare two explicit memberships in one read-only SQLite snapshot."""
        allowed = {'left', 'right', 'group', 'q', 'limit', 'offset'}
        if query.keys() - allowed or any(len(values) != 1 for values in query.values()):
            raise ValueError('Укажите только допустимые параметры сравнения, каждый один раз.')
        params = {key: values[0] for key, values in query.items()}
        left, right = params.get('left', '').strip(), params.get('right', '').strip()
        if not left or not right or left == right:
            raise ValueError('Выберите две разные коллекции.')
        group = params.get('group', 'all')
        buckets = ('left', 'shared', 'right')
        if group not in (*buckets, 'all', 'different'):
            raise ValueError('Неизвестная группа сравнения.')
        search = params.get('q', '').strip()
        if len(search) > 128:
            raise ValueError('Поиск по адресам ограничен 128 символами.')
        limit, offset = params.get('limit', str(PAGE_SIZE)), params.get('offset', '0')
        if not re.fullmatch(r'[0-9]+', limit) or not re.fullmatch(r'[0-9]+', offset):
            raise ValueError('Укажите целые неотрицательные размер страницы и смещение.')
        limit, offset = int(limit), int(offset)
        if not 1 <= limit <= PAGE_SIZE_MAX:
            raise ValueError(f'Размер страницы должен быть от 1 до {PAGE_SIZE_MAX}.')

        # Two indexed membership ranges. Test the opposite endpoint id rather
        # than added_at, which can be NULL even for a present member.
        pair = """
            WITH pair(endpoint_id, bucket, left_added_at, right_added_at) AS (
                SELECT a.endpoint_id, CASE WHEN b.endpoint_id IS NULL THEN 'left' ELSE 'shared' END,
                       a.added_at, b.added_at
                FROM membership a LEFT JOIN membership b
                  ON b.collection_id=:right AND b.endpoint_id=a.endpoint_id
                WHERE a.collection_id=:left
                UNION ALL
                SELECT b.endpoint_id, 'right', NULL, b.added_at
                FROM membership b
                WHERE b.collection_id=:right AND NOT EXISTS (
                    SELECT 1 FROM membership a
                    WHERE a.collection_id=:left AND a.endpoint_id=b.endpoint_id
                )
            )
        """
        source = ' FROM pair p JOIN endpoints e ON e.id=p.endpoint_id '
        match = 'instr(lower(e.canonical), lower(:q)) > 0' if search else '1'
        args = dict(left=left, right=right, group=group, q=search)
        missing = 'Выбранная коллекция отсутствует или архивирована.'
        conn = self.read_connection()
        if conn is None:
            raise ValueError(missing)
        with closing(conn):
            active = conn.execute('SELECT COUNT(*) FROM collections WHERE archived_at IS NULL '
                                  'AND id IN (:left, :right)', args).fetchone()[0]
            if active != 2:
                raise ValueError(missing)
            counts, filtered = dict.fromkeys(buckets, 0), dict.fromkeys(buckets, 0)
            totals = pair + 'SELECT bucket, COUNT(*), SUM(' + match + ')' + source + 'GROUP BY bucket'
            for bucket, total, found in conn.execute(totals, args):
                counts[bucket], filtered[bucket] = total, found
            if group == 'all':
                matched = sum(filtered.values())
            elif group == 'different':
                matched = filtered['left'] + filtered['right']
            else:
                matched = filtered[group]
            if offset >= matched:
                offset = max(0, matched - 1) // limit * limit
            page = pair + 'SELECT e.canonical, bucket, left_added_at, right_added_at' + source + """
                WHERE (:group='all' OR bucket=:group OR (:group='different' AND bucket<>'shared'))
                AND """ + match + ' ORDER BY e.canonical LIMIT :limit OFFSET :offset'
            rows = [dict(proxy=canonical, group=bucket, left_added_at=a, right_added_at=b)
                    for canonical, bucket, a, b in conn.execute(page, dict(args, limit=limit, offset=offset))]
        return dict(left=left, right=right, group=group, counts=counts, filtered=filtered,
                    matched=matched, offset=offset, limit=limit, rows=rows)

    def collection_members(self, payload):
        """Page the addresses first, then attach every collection of each address.

        A caller without page options still gets the complete legacy response.
        Counts and the requested page use the same read-only SQLite snapshot.
        """
        payload = payload or {}
        paged = any(key in payload for key in ('limit', 'offset', 'q', 'overlap'))
        query = payload.get('q', '')
        if not isinstance(query, str) or len(query.strip()) > 128:
            raise ValueError('Поиск по адресам ограничен 128 символами.')
        query = query.strip()
        overlap = payload.get('overlap', 'all')
        if overlap not in ('all', 'shared', 'unique'):
            raise ValueError('Допустимые значения overlap — all, shared, unique.')
        limit, offset = payload.get('limit', PAGE_SIZE), payload.get('offset', 0)
        if not all(re.fullmatch(r'[0-9]+', str(value)) for value in (limit, offset)):
            raise ValueError('Размер страницы и смещение должны быть целыми неотрицательными числами.')
        limit, offset = int(limit), int(offset)
        if not 1 <= limit <= PAGE_SIZE_MAX:
            raise ValueError(f'Размер страницы должен быть от 1 до {PAGE_SIZE_MAX}.')
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана. Сначала соберите адреса.')
        try:
            wanted = self.require_collection(conn, payload.get('collection'))
            scope = (' FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
                     'WHERE m.collection_id = ?')
            params = [wanted]
            if query:
                # Canonical addresses are ASCII. instr treats '%' and '_' literally.
                scope += ' AND instr(lower(e.canonical), lower(?)) > 0'
                params.append(query)
            if overlap != 'all':
                scope += ' AND ' if overlap == 'shared' else ' AND NOT '
                scope += ('EXISTS (SELECT 1 FROM membership x WHERE x.endpoint_id = m.endpoint_id '
                          'AND x.collection_id <> m.collection_id)')
            if paged:
                total = conn.execute('SELECT COUNT(*) FROM membership WHERE collection_id = ?',
                                     (wanted,)).fetchone()[0]
                matched = total
                if query or overlap != 'all':
                    matched = conn.execute('SELECT COUNT(*)' + scope, params).fetchone()[0]
                if offset >= matched:
                    offset = max(0, matched - 1) // limit * limit
            sql = ('WITH page AS (SELECT e.id, e.canonical, m.origin, m.added_at' + scope +
                   ' ORDER BY e.canonical LIMIT ? OFFSET ?) '
                   'SELECT p.canonical, p.origin, p.added_at, x.collection_id FROM page p '
                   'JOIN membership x ON x.endpoint_id = p.id ORDER BY p.canonical, x.collection_id')
            rows = []
            for canonical, origin, added_at, collection in conn.execute(
                    sql, (*params, limit if paged else -1, offset)):
                if not rows or rows[-1]['proxy'] != canonical:
                    rows.append(dict(proxy=canonical, origin=origin, added_at=added_at, collections=[]))
                rows[-1]['collections'].append(collection)
        finally:
            conn.close()
        if paged:
            return dict(collection=wanted, members=rows, total=total, matched=matched,
                        offset=offset, limit=limit)
        return dict(collection=wanted, members=rows, total=len(rows))

    def create_collection(self, payload):
        """Create a personal list. It starts empty and stays separate."""
        payload = payload or {}
        name = payload.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            raise ValueError('Название коллекции: от 1 до 160 символов.')
        kind = payload.get('kind') or 'private'
        if kind not in schema.COLLECTION_KINDS:
            raise ValueError(f'Неизвестный вид коллекции: {kind}')
        with self.collection_write() as conn:
            try:
                identifier = schema.create_collection(conn, name, kind=kind)
                conn.commit()
            except schema.DbError as exc:
                raise ValueError(f'Не удалось создать коллекцию: {exc}') from None
        return dict(collection=identifier, name=name.strip(), kind=kind, members=0,
                    collections=self.collections().get('collections', []))

    def collection_from_selection(self, payload, *, apply=False):
        name, pairs = selection_collection.request(payload, apply=apply, maximum=MAX_SELECTION)
        key = self._selection_collection_key
        if name is not None:
            token = selection_collection.preview_token(key, name, pairs, payload.get('preview_token'))

        def resolve(conn):
            endpoints = selection_collection.verify(self, conn, name, pairs)
            if name is None:
                return selection_collection.extend(conn, payload, pairs, endpoints, key)
            if apply:
                return selection_collection.create(conn, name, endpoints, token)
            return dict(name=name, members=len(pairs), preview_token=token)

        unavailable = 'collection_changed' if name is None else 'selection_changed'
        if not apply:
            conn = self.read_connection()
            if conn is None:
                raise selection_collection.Conflict(unavailable)
            with closing(conn):
                return resolve(conn)
        if not (self.data/'proxies.sqlite3').is_file():
            raise selection_collection.Conflict(unavailable)
        with self.collection_write() as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            return resolve(conn)

    def add_collection_members(self, payload):
        """Add addresses to one collection only, skipping repeats and bad lines."""
        payload = payload or {}
        raw = payload.get('proxies')
        if isinstance(raw, str):
            values = [line.strip() for line in raw.splitlines()]
        elif isinstance(raw, list):
            values = [str(line).strip() for line in raw]
        else:
            raise ValueError('Список адресов ожидается текстом или массивом.')
        # A paste is bounded, and the bound is reported: dropping addresses
        # without saying so is the silent parameter loss F07 forbids.
        values = [value for value in values if value]
        dropped = max(0, len(values) - MAX_COLLECTION_MEMBERS)
        values = values[:MAX_COLLECTION_MEMBERS]
        with self.collection_write() as conn:
            try:
                wanted = self.require_collection(conn, payload.get('collection'))
                added, rejected, known = 0, [], 0
                for value in values:
                    # A user list may name a private or hostname endpoint, the
                    # same rule the own-list field follows (validate()).
                    canonical = core.normalize_custom(value)
                    if canonical is None:
                        rejected.append(value[:120])
                        continue
                    endpoint = schema.upsert_endpoint(conn, canonical)
                    member = conn.execute(
                        'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                        (wanted, endpoint)).fetchone()
                    if member is not None:
                        known += 1
                        continue
                    schema.add_member(conn, wanted, endpoint, origin='manual')
                    added += 1
                conn.commit()
            except (schema.DbError, sqlite3.Error) as exc:
                raise ValueError(f'Не удалось изменить коллекцию: {exc}') from None
        body = dict(collection=wanted, added=added, already=known, rejected=rejected[:20],
                    rejected_total=len(rejected), dropped=dropped)
        if payload.get('include_members') is not False:
            body['members'] = self.collection_members({'collection': wanted})
        return body

    def remove_collection_member(self, payload):
        """Drop one address from one collection; every other list keeps it."""
        payload = payload or {}
        value = payload.get('proxy')
        if not isinstance(value, str) or not value.strip():
            raise ValueError('Укажите адрес прокси.')
        canonical = core.normalize_custom(value)
        if canonical is None:
            raise ValueError('Нужен адрес прокси в виде host:port или protocol://host:port.')
        with self.collection_write() as conn:
            try:
                wanted = self.require_collection(conn, payload.get('collection'))
                removed = schema.remove_member(conn, wanted, schema.endpoint_id(canonical))
                conn.commit()
            except (schema.DbError, sqlite3.Error) as exc:
                raise ValueError(f'Не удалось изменить коллекцию: {exc}') from None
        if not removed:
            raise ValueError(f'Адреса {canonical} нет в коллекции {wanted}.')
        body = dict(collection=wanted, removed=1, proxy=canonical)
        if payload.get('include_members') is not False:
            body['members'] = self.collection_members({'collection': wanted})
        return body

    def writable_connection(self):
        """A writing connection under the data lock; never used by a read path.

        The file is created through the one migrator the worker uses, so a
        personal list can be prepared before the first collection instead of
        being refused for a database that does not exist yet.
        """
        if self.running():
            raise ValueError('Проверка идёт и держит базу. Дождитесь окончания или остановите её.')
        try:
            conn, _report = schema.open_db(self.data/'proxies.sqlite3',
                                           app_version=PRODUCT_VERSION)
        except schema.DbError as exc:
            raise ValueError(f'Не удалось открыть локальную базу: {exc}') from None
        return closing(conn)

    @contextmanager
    def collection_write(self):
        """Membership writes take the same lock a check takes, never a side door."""
        with self.data_lock():
            with self.writable_connection() as conn:
                yield conn

    # -- service catalog ---------------------------------------------
    #
    # The catalog is a shipped manifest with an id, a version, a maintainer and
    # a real pass condition per service.  A set is a combination of services
    # with a rule, and applying one writes a complete field inventory, so no
    # judge or threshold of the previous set survives the switch.

    def catalog(self, query=None):
        """Categories, services and sets, with search and multi-selection."""
        query = query or {}
        one = lambda key, default='': str((query.get(key) or [default])[0] or default)
        try:
            catalog = self.service_catalog()
            found = servicecatalog.search_presets(
                catalog, one('q')[:100], one('category') or None, one('capability') or None)
        except servicecatalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        presets = [self.preset_view(catalog, preset) for preset in found]
        stored = self.service_sets.read()
        user_sets = stored.get('sets') or {}
        pinned = stored.get('pinned') or None
        sets = []
        for item in catalog.service_sets:
            try:
                snapshot = catalog.resolve(item.set_id).to_dict()
            except servicecatalog.CatalogError:
                continue
            sets.append(self.pinned_view(snapshot, applied=bool(pinned and pinned.get('set_id') == item.set_id)))
        for set_id, snapshot in sorted(user_sets.items()):
            sets.append(self.pinned_view(snapshot, applied=bool(pinned and pinned.get('set_id') == set_id)))
        selected = [key for key in str(one('selected') or '').split(',') if key]
        # The cost line is a preview: a service the catalog no longer lists is
        # left out of it instead of turning the whole catalog view into an error.
        known = [key for key in selected if key in catalog.preset_index]
        return dict(catalog=catalog.summary(),
                    presets=presets, total=len(presets), sets=sets,
                    pinned_id=(pinned or {}).get('set_id'),
                    pinned_digest=(pinned or {}).get('set_digest'),
                    selected=known,
                    combinations=list(servicecatalog.COMBINATION_IDS),
                    cost=servicecatalog.estimated_cost(
                        servicecatalog.select_presets(catalog, known)) if known else None)

    def service_catalog(self, path=None):
        """The validated manifest, loaded once per process: it cannot change."""
        cached = self._service_catalog
        if cached is None:
            cached = self._service_catalog = servicecatalog.load_catalog(path)
        return cached

    @staticmethod
    def preset_view(catalog, preset):
        """One service as the interface shows it: what it proves and what it does not."""
        payload = preset.to_dict()
        payload['capability_title'] = catalog.capability(preset.capability).title_ru
        payload['probes'] = [dict(probe.to_dict(), pass_condition=probe.pass_condition_ru())
                             for probe in preset.probes]
        payload['in_sets'] = [item.set_id for item in catalog.service_sets
                              if preset.preset_id in item.preset_ids]
        return payload

    @staticmethod
    def pinned_view(snapshot, *, applied=False):
        """A user set or a catalog set in one shape, ready for the interface.

        ``id``/``title``/``digest`` are the same three names the catalog uses,
        so a saved set and a shipped set render through one code path.
        """
        presets = snapshot.get('presets')
        if isinstance(presets, dict):
            probes = sum(len((value or {}).get('probes') or []) for value in presets.values())
        else:
            probes = sum(len((value or {}).get('probes') or []) for value in (presets or []))
        return dict(id=snapshot.get('set_id'), title=snapshot.get('title_ru'),
                    description=snapshot.get('description_ru') or '',
                    version=snapshot.get('set_version'),
                    digest=snapshot.get('set_digest'), origin=snapshot.get('origin') or 'catalog',
                    required=list(snapshot.get('required') or []),
                    optional=list(snapshot.get('optional') or []),
                    combination=snapshot.get('combination'),
                    min_passes=snapshot.get('min_passes') or 0,
                    probes=probes, applied=applied)

    def pinned_set(self):
        """The snapshot the current form was built from, if it is still readable."""
        stored = self.service_sets.read()
        pinned = stored.get('pinned')
        if not isinstance(pinned, dict):
            return None
        try:
            return servicecatalog.PinnedSet.from_dict(pinned)
        except (servicecatalog.CatalogError, TypeError, ValueError):
            return None

    def service_set_detail(self, payload):
        """One set with its services, their probes, and the update diff."""
        payload = payload or {}
        set_id = str(payload.get('set') or '').strip()
        if not set_id:
            raise ValueError('Укажите набор сервисов.')
        pinned = None
        for snapshot in (self.service_sets.read().get('sets') or {}).values():
            if isinstance(snapshot, dict) and snapshot.get('set_id') == set_id:
                try:
                    pinned = servicecatalog.PinnedSet.from_dict(snapshot)
                except (servicecatalog.CatalogError, TypeError, ValueError):
                    pinned = None
                break
        if pinned is None:
            try:
                pinned = self.service_catalog().resolve(set_id)
            except servicecatalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
        detail = dict(pinned.summary(), set=self.pinned_view(pinned.to_dict()),
                      applied=bool((self.service_sets.read().get('pinned') or {}).get('set_id') == set_id),
                      presets=[self.preset_view(self.service_catalog(), preset)
                               for preset in pinned.ordered_presets()])
        try:
            preview = servicecatalog.preview_update(self.service_catalog(), pinned)
            detail['update'] = preview.to_dict()
        except servicecatalog.CatalogError as exc:
            detail['update'] = {'error': str(exc), 'changes': []}
        return detail

    def apply_service_set(self, payload):
        """Apply a set: its complete field inventory plus the targets it measures."""
        payload = payload or {}
        set_id = str(payload.get('set') or '').strip()
        if not set_id:
            raise ValueError('Укажите набор сервисов.')
        catalog = self.service_catalog()
        try:
            pinned = self.resolve_set(catalog, set_id, payload)
            targets = pinned.targets()
            applied = servicecatalog.apply_scenario(self.settings(), pinned.scenario,
                                                    catalog.user_fields(), targets)
        except servicecatalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        settings = validate(applied.settings)
        with self.data_lock():
            stored = self.service_sets.read()
            stored['pinned'] = pinned.to_dict()
            self.service_sets.write(stored)
        return dict(settings=settings, report=applied.report(), set=self.pinned_view(pinned.to_dict()),
                    cost=servicecatalog.estimated_cost(pinned.ordered_presets()))

    def resolve_set(self, catalog, set_id, payload):
        """A catalog set, a saved set, or a multi-selection the user named."""
        stored = self.service_sets.read()
        snapshot = (stored.get('sets') or {}).get(set_id)
        if isinstance(snapshot, dict):
            try:
                return servicecatalog.PinnedSet.from_dict(snapshot)
            except (servicecatalog.CatalogError, TypeError, ValueError):
                pass
        try:
            return catalog.resolve(set_id)
        except servicecatalog.CatalogError:
            pass
        # A selection that has no name yet is a set the user is building here.
        wanted = payload.get('preset_ids') or []
        return servicecatalog.new_user_set(
            catalog, set_id, str(payload.get('title') or set_id),
            str(payload.get('title') or set_id), wanted,
            combination=str(payload.get('combination') or 'any'),
            min_passes=int(payload.get('min_passes') or 1),
            required_ids=payload.get('required_ids'))

    def save_service_set(self, payload):
        """Save the current selection as the user's own set."""
        payload = payload or {}
        set_id = str(payload.get('id') or '').strip()
        title = str(payload.get('title') or '').strip()
        if not re.fullmatch(r'[a-z0-9][a-z0-9._-]{0,63}', set_id or ''):
            raise ValueError('Идентификатор набора: строчные латинские буквы, цифры, точка и дефис.')
        if not title or len(title) > 120:
            raise ValueError('Название набора: от 1 до 120 символов.')
        catalog = self.service_catalog()
        try:
            pinned = servicecatalog.new_user_set(
                catalog, set_id, title, str(payload.get('title_en') or title),
                payload.get('preset_ids') or [],
                combination=str(payload.get('combination') or 'any'),
                min_passes=int(payload.get('min_passes') or 1),
                required_ids=payload.get('required_ids'),
                description_ru=str(payload.get('description') or ''))
        except (servicecatalog.CatalogError, TypeError, ValueError) as exc:
            raise ValueError(str(exc) if isinstance(exc, servicecatalog.CatalogError)
                             else 'Неверные параметры набора.') from None
        with self.data_lock():
            stored = self.service_sets.read()
            saved = dict(stored.get('sets') or {})
            if set_id not in saved and len(saved) >= SERVICE_SET_LIMIT:
                raise ValueError(f'Уже сохранено {SERVICE_SET_LIMIT} наборов. Удалите лишние.')
            saved[set_id] = pinned.to_dict()
            self.service_sets.write(dict(stored, sets=saved))
        return dict(set=self.pinned_view(pinned.to_dict()), saved=len(saved))

    def stored_set(self, set_id):
        """The user's saved snapshot of one set, or None."""
        snapshot = (self.service_sets.read().get('sets') or {}).get(set_id)
        if not isinstance(snapshot, dict):
            return None
        try:
            return servicecatalog.PinnedSet.from_dict(snapshot)
        except (servicecatalog.CatalogError, TypeError, ValueError):
            raise ValueError(f'Набор {set_id} повреждён; сохраните его заново.') from None

    def update_service_set(self, payload):
        """Show the diff first, then apply it: a definition never changes silently."""
        payload = payload or {}
        set_id = str(payload.get('set') or '').strip()
        pinned = self.stored_set(set_id) if set_id else None
        if payload.get('apply'):
            pinned = pinned or self.pinned_set()
            if pinned is None:
                raise ValueError('Нет сохранённого набора для обновления.')
            if not set_id:
                set_id = pinned.set_id
            try:
                catalog = self.service_catalog()
                preview = servicecatalog.preview_update(catalog, pinned)
                upgraded = servicecatalog.upgrade_set(catalog, preview)
            except servicecatalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
            if set_id != upgraded.set_id:
                raise ValueError(f'Обновление меняет набор на {upgraded.set_id}, а выбран {set_id}.')
            with self.data_lock():
                stored = self.service_sets.read()
                saved = dict(stored.get('sets') or {})
                saved[set_id] = upgraded.to_dict()
                self.service_sets.write(dict(stored, sets=saved, pinned=upgraded.to_dict()))
            return dict(set=self.pinned_view(upgraded.to_dict()),
                        changes=[change.to_dict() for change in preview.changes],
                        applied=len([change for change in preview.changes
                                     if change.state != 'unchanged']))
        if pinned is None:
            pinned = self.pinned_set()
        if pinned is None and set_id:
            # A shipped set that was never saved is diffed against itself, so
            # the answer is an honest "already current" instead of a refusal.
            try:
                pinned = self.service_catalog().resolve(set_id)
            except servicecatalog.CatalogError as exc:
                raise ValueError(str(exc)) from None
        if pinned is None:
            raise ValueError('Сначала примените набор: обновлять нечего.')
        try:
            preview = servicecatalog.preview_update(self.service_catalog(), pinned)
        except servicecatalog.CatalogError as exc:
            raise ValueError(str(exc)) from None
        return dict(set_id=preview.set_id, update=preview.to_dict(),
                    changes=[change.to_dict() for change in preview.changes],
                    applied=len([change for change in preview.changes
                                 if change.state != 'unchanged']))

    def delete_service_set(self, payload):
        """Forget one of the user's own sets; the catalog is never touched."""
        set_id = str((payload or {}).get('set') or '').strip()
        with self.data_lock():
            stored = self.service_sets.read()
            saved = dict(stored.get('sets') or {})
            if set_id not in saved:
                raise ValueError(f'Сохранённого набора {set_id} нет.')
            saved.pop(set_id)
            pinned = stored.get('pinned')
            self.service_sets.write(dict(stored, sets=saved,
                                         pinned=None if (pinned or {}).get('set_id') == set_id else pinned))
        return dict(set=set_id, saved=len(saved))

    # -- result scope -----------------------------------------------------
    #
    # The table, the row details, the matrix and every bulk action resolve the
    # same plan first.  A plan is derived from one pinned generation and one
    # profile, it carries a digest, and nothing downstream re-reads the pointer
    # (defect 5: no writer lock; F19: selection cannot silently move to another
    # scope).

    @staticmethod
    def query_of(raw):
        """Accept both a query string and the JSON form the page posts."""
        if not isinstance(raw, dict):
            raise ValueError('Некорректные условия выборки.')
        out = {}
        for key, value in raw.items():
            if key == 'stable_only' and not isinstance(value, str):
                raise ValueError('Некорректный фильтр стабильности.')
            if key == 'network_type' and not isinstance(value, str):
                raise ValueError('Некорректный тип сети.')
            if isinstance(value, (list, tuple)):
                out[key] = [str(item) for item in value]
            elif value is None:
                out[key] = ['']
            else:
                out[key] = [str(value)]
        return out

    def parse_results_query(self, query):
        """Validate one set of table controls.  Unknown values are never ignored."""
        sort = query.get('sort', ['quality'])[0]
        order = RESULT_ORDERS.get(sort)
        view = query.get('view', [FRESHNESS_FRESH])[0]
        stable = query.get('stable_only', [''])
        if not isinstance(stable, (tuple, list)) or len(stable) != 1 or stable[0] not in ('', '1'):
            raise ValueError('Некорректный фильтр стабильности.')
        kinds = query.get('network_type', [''])
        if not isinstance(kinds, (tuple, list)) or len(kinds) != 1 or kinds[0] not in ('', *network_facts.TYPES):
            raise ValueError('Некорректный тип сети.')
        personal = {}
        for key, maximum in (('mark', 10), ('tag', 40), ('note_q', 200)):
            values = query.get(key, [''])
            if (not isinstance(values, (list, tuple)) or len(values) != 1
                    or not isinstance(values[0], str) or len(values[0]) > maximum):
                raise ValueError('Некорректный фильтр пометок.')
            personal[key] = values[0].strip()
        if personal['mark'] not in ('', 'favorite', 'tagged', 'noted', 'unmarked'):
            raise ValueError('Неизвестный фильтр пометок.')
        try:
            threshold = float(query.get('min_success', [2/3])[0])
            offset = max(0, int(query.get('offset', ['0'])[0]))
            limit = int(query.get('limit', [PAGE_SIZE])[0])
            min_anonymity = anonymity.validate_min_level(query.get('min_anonymity', ['any'])[0])
            protocol = query.get('protocol', ['all'])[0]
            quick_values = query.get('quick', [''])
            if not isinstance(quick_values, (list, tuple)) or len(quick_values) != 1:
                raise ValueError
            quick = quick_values[0]
            max_latency = float(query.get('max_latency', ['0'])[0])
            search = query.get('q', [''])[0].strip().lower()[:100]
            countries = frozenset(geoip.parse_countries(query.get('country', [''])[0][:1000]))
            # F08 parity: the same three knobs the CLI and the API already
            # accept.  Their defaults are what this page has always done --
            # the endpoint's own country, an unknown one excluded -- so a link
            # without them selects the same rows it always did.
            country_basis = (query.get('country_basis', ['endpoint'])[0] or 'endpoint').strip()
            country_unknown = (query.get('country_unknown', ['exclude'])[0] or 'exclude').strip()
            hide_hosting = normalize_hosting_filter(query.get('hosting', [''])[0]) == 'hide'
            # F02: the table can be about one collection.  An empty value is
            # every collection the profile measured, which is what the scope
            # was before collections were selectable here.
            collection = query.get('collection', [''])[0].strip()[:128]
        except ValueError:
            raise ValueError('Неверные параметры рейтинга.') from None
        if (not 0 <= threshold <= 1 or order is None or protocol not in core.PROTOCOLS
                or view not in RESULT_VIEWS
                or quick not in http_outcomes.QUICK_FILTERS
                or not math.isfinite(max_latency) or max_latency < 0):
            raise ValueError('Неверные параметры рейтинга.')
        # Named separately so the message says which control was wrong; a
        # filter that silently kept the default would be a filter the user
        # cannot steer.
        if country_basis not in COUNTRY_BASES:
            raise ValueError('country_basis: ' + ', '.join(COUNTRY_BASES) + '.')
        if country_unknown not in COUNTRY_UNKNOWNS:
            raise ValueError('country_unknown: ' + ', '.join(COUNTRY_UNKNOWNS) + '.')
        limit = max(1, min(limit, PAGE_SIZE_MAX))
        return dict(sort=sort, order=order, view=view, min_success=threshold, offset=offset, limit=limit,
                    min_anonymity=min_anonymity, protocol=protocol, quick=quick, max_latency=max_latency,
                    search=search, countries=countries, hide_hosting=hide_hosting, collection=collection,
                    network_type=kinds[0], stable_only=stable[0] == '1',
                    country_basis=country_basis, country_unknown=country_unknown,
                    mark=personal['mark'], tag=personal['tag'].casefold(), note_q=personal['note_q'].casefold())

    def result_plan(self, query, *, now=None, conn=None):
        """One validated description of "which rows the table is about"."""
        parsed = self.parse_results_query(query)
        # A collection that does not exist is refused, not answered with an
        # empty table: an empty table would read as "nothing passed here".
        if parsed['collection']:
            own_connection = conn is None
            if own_connection:
                conn = self.read_connection()
            if conn is not None:
                try:
                    if self.collection_row(conn, parsed['collection']) is None:
                        if not own_connection:
                            raise ViewManagementError('scope_changed')
                        raise ValueError(f"Коллекция не найдена: {parsed['collection']}")
                finally:
                    if own_connection:
                        conn.close()
                        conn = None
        snapshot, status = self._publication(now=now)
        published = bool(status.get('published')) and status.get('state') != 'error'
        profile = status.get('profile') if published else None
        visible = snapshot.visible if published else None
        if not profile:
            # A legacy database stays readable until the first coherent export
            # exists; a broken publication must never reach arbitrary rows.
            if snapshot.state == SNAPSHOT_BROKEN:
                profile = None
            else:
                profile_path = self.data/'last-profile.txt'
                try:
                    profile = profile_path.read_text(encoding='utf-8').strip() or None
                except (OSError, UnicodeError):
                    profile = None
        digest = digest_of('results-v2', profile, snapshot.generation, parsed['view'], parsed['sort'],
                           parsed['min_success'], parsed['min_anonymity'], parsed['protocol'],
                           parsed['quick'], parsed['max_latency'], parsed['search'],
                           sorted(parsed['countries']), parsed['hide_hosting'], published,
                           parsed['collection'], parsed['country_basis'], parsed['country_unknown'])
        if parsed['mark'] or parsed['tag'] or parsed['note_q']:
            entries, _, revision = self._annotation_snapshot()
            parsed.update(annotation_entries=entries, annotation_revision=revision)
            digest = digest_of(digest, parsed['mark'], parsed['tag'], parsed['note_q'], revision)
        if parsed['network_type'] or os.environ.get(network_facts.ENV_NAME):
            parsed.update(self._network_snapshot())
            digest = digest_of(digest, 'network_type', parsed['network_type'], parsed['network_revision'])
        parsed.update(profile=profile, generation=snapshot.generation, snapshot=snapshot, status=status,
                      published=published, visible=visible, digest=digest,
                      measured_collection=(status.get('collection_id') or ''),
                      available=bool((self.data/'proxies.sqlite3').is_file()))
        if parsed['stable_only']:
            self._prepare_stability(parsed, conn, time.time() if now is None else now)
            # Binding the measurement and both time windows prevents an old
            # selection from silently becoming a different set of addresses.
            parsed['digest'] = digest_of(digest, 'stable_only', parsed['stable_revision'])
        return parsed

    def _prepare_stability(self, plan, conn, now):
        from . import result_stability

        status = dict(plan['status'] or {}, visible=plan['visible'])
        plan['stable_status'] = status
        plan['stable_members'] = {}
        plan['stable_revision'] = None
        visible = plan['visible']
        if not plan['published'] or not visible or not plan['profile']:
            return
        index = getattr(self, '_stability_pages', None)
        use_index = (conn is None and index is not None and isinstance(visible, frozenset)
                     and len(visible) <= MAX_INDEXED_RESULTS and index.lock.acquire(blocking=False))
        try:
            if use_index:
                conn = index.begin(self.data / 'proxies.sqlite3')
                if conn is None:
                    return
            with closing(self.read_connection()) if conn is None else nullcontext(conn) as reader:
                if reader is None:
                    return
                cfg = self.profile_config(reader, plan['profile'], required=True)
                access = self.snapshot_access()
                if use_index:
                    # The profile lookup pinned the read transaction. SQLite
                    # data_version is compared only on this very connection.
                    version = reader.execute('PRAGMA data_version').fetchone()[0]
                    if index.saved is not None:
                        saved, members, start, end, rows, revision = index.saved
                        if saved == version and members() is visible and start <= now < end:
                            plan.update(stable_members=rows, stable_revision=revision)
                            return
                rows = result_stability.stable_addresses(reader, cfg, status, access, now)
                revision = digest_of(rows)
                plan.update(stable_members=rows, stable_revision=revision)
                if use_index:
                    until = result_stability.next_boundary(reader, plan['profile'], rows, now)
                    index.saved = version, weakref.ref(visible), now, until, rows, revision
        finally:
            if use_index:
                index.release()

    def _stability_changed(self, plan):
        if not plan.get('stable_only'):
            return False
        # Called at the end of bulk operations. Readers may have passed
        # a boundary or a retained observation may have been corrected.
        now = time.time()
        current, status = self._publication(now=now)
        if current.generation != plan['generation'] or current.visible != plan['visible']:
            return True
        fresh = dict(plan, status=status)
        self._prepare_stability(fresh, None, now)
        return plan['stable_revision'] != fresh['stable_revision']

    def provider_resolver(self):
        return core.provider_resolver(self.asn())

    def _network_snapshot(self):
        """Pin the two local indexes once per query. Raw file identities stay private."""
        from functools import lru_cache
        facts, error = network_facts.configured()
        asn = self.asn() if facts and facts.with_asn else None
        revision = (getattr(facts, 'revision', None), error, self.asn_cache[0] if asn else None)
        lookup = asn.lookup if asn else None

        @lru_cache(maxsize=4096)
        def classify(ip):
            return network_facts.network_type(ip, facts, asn_lookup=lookup)

        def by_endpoint(proxy):
            return classify(network_facts.endpoint_ip(proxy)) if facts else 'unknown'

        return dict(network_facts=network_facts.status(facts, error), network_revision=revision,
                    network_lookup=by_endpoint)

    def _network_changed(self, plan):
        return bool(plan.get('network_type')
                    and plan['network_revision'] != self._network_snapshot()['network_revision'])

    def _result_country_lookup(self, geo=_MISSING):
        """Bounded per-read cache, including misses for repeated exit IPs."""
        from functools import lru_cache
        if geo is _MISSING:
            geo = self.geo()
        return lru_cache(maxsize=4096)(geo.country_of) if geo else None

    def result_policy(self, plan, cfg, *, denylist, geo=_MISSING, country_of=_MISSING):
        """The admission policy of this read, assembled in one place."""
        reputation = cfg.get('reputation', {}) if isinstance(cfg, dict) else {}
        strict = bool(reputation.get('strict', False))
        if not (cfg or {}).get('anonymity'):
            plan = dict(plan, min_anonymity='any')
        max_age = self.status_max_age(plan['status']) if plan.get('status') else admission.DEFAULT_MAX_AGE_SECONDS
        if country_of is _MISSING:
            country_of = self._result_country_lookup(geo)

        def exit_country_of(address):
            # Admission supplies a raw judge address. Reuse the local adapter
            # that formats both IPv4 and bracketed IPv6 for the country DB.
            return core.exit_country({'anonymity': {'exit_ip': address}}, country_of)

        return admission.Policy(max_age_seconds=max_age, min_success=max(plan['min_success'], 1e-9),
                                min_anonymity=plan['min_anonymity'], strict=strict,
                                protocol=plan['protocol'],
                                country_criterion=core.country_criterion(
                                    sorted(plan['countries']), basis=plan.get('country_basis', 'endpoint'),
                                    unknown=plan.get('country_unknown', 'exclude')),
                                countries=plan['countries'] if plan['countries'] else frozenset(),
                                exclude_hosting=plan['hide_hosting'],
                                denied=frozenset(denylist.proxies) if denylist else frozenset(),
                                max_latency_ms=plan['max_latency'] or None,
                                allow_missing_identity=True,
                                deny_match=(denylist.match if denylist else None),
                                protocol_of=core.proxy_protocol,
                                country_of=country_of, exit_country_of=exit_country_of,
                                hosting_of=(lambda proxy: core.is_hosting(proxy, self.provider_resolver())))

    def status_max_age(self, status):
        try:
            value = float((status or {}).get('max_age_seconds'))
        except (TypeError, ValueError):
            return admission.DEFAULT_MAX_AGE_SECONDS
        return value if math.isfinite(value) and value > 0 else admission.DEFAULT_MAX_AGE_SECONDS

    def read_connection(self):
        """A read-only SQLite snapshot: WAL readers never need the writer lock."""
        path = self.data/'proxies.sqlite3'
        if not path.is_file():
            return None
        conn = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)
        try:
            conn.execute('BEGIN')
        except sqlite3.Error:
            conn.close()
            raise
        return conn

    def read_rows_connection(self):
        """The same snapshot, but with rows as mappings.

        `db.scope_exclusions` and the other storage readers build `dict(row)`,
        which needs `sqlite3.Row`; `read_connection` hands out tuples for the
        readers that index by position, so the two cannot be one method.
        """
        conn = self.read_connection()
        if conn is not None:
            conn.row_factory = sqlite3.Row
        return conn

    def profile_config(self, conn, profile, *, required=False):
        if not profile or conn is None:
            return {}
        try:
            record = conn.execute('SELECT config FROM profiles WHERE id=?', (profile,)).fetchone()
            cfg = json.loads(record[0]) if record else None
        except (sqlite3.Error, TypeError, ValueError):
            cfg = None
        if isinstance(cfg, dict):
            return cfg
        if required:
            raise ViewManagementError('snapshot_unavailable')
        return {}

    def scoped_rows(self, plan, *, limit=None, offset=0, counts=None, include_samples=False,
                    regions=None, filter_stats=None, current_file=False, file_info=None, detail_tokens=False,
                    diagnostics=None):
        """One ordered window and the full matching total, optionally counting every view.

        Bulk operations still request the complete scope by omitting the window.
        Matching and counting share a read transaction, policy and clock. Only
        the matrix needs individual samples in the returned rows.
        """
        if counts is not None:
            counts.clear()
            counts.update(dict.fromkeys(RESULT_VIEWS, 0))
        if regions is not None:
            regions.clear()
        if not plan.get('profile') or not plan.get('available'):
            return [], 0, 0, {}
        index = getattr(self, '_country_pages', None)
        indexed = index and index.claim(plan, limit, counts, current_file)
        conn = None
        try:
            conn = index.begin(self.data / 'proxies.sqlite3') if indexed else self.read_connection()
            if conn is None:
                return [], 0, 0, {}
            cfg = self.profile_config(conn, plan['profile'])
            denylist = core.load_local_denylist(self.data)
            if denylist.error:
                raise ValueError('Не удалось прочитать локальный denylist; обновите список.')
            policy = self.result_policy(plan, cfg, denylist=denylist if denylist.rules else None)
            provider_of = self.provider_resolver()
            if policy.exclude_hosting:
                policy = dataclasses.replace(policy, hosting_of=lambda proxy: core.is_hosting(proxy, provider_of))
            ranked = plan['sort'] == 'recommended' and limit != 0
            page = not current_file and limit is not None and 0 < limit <= PAGE_SIZE_MAX
            deep = ranked and offset >= PAGE_SIZE_MAX
            # Only a bounded page can fetch its exact rows in one indexed batch.
            keep_rowids = page and (deep or include_samples) and self._has_result_rowid(conn)
            defer_rows = deep and keep_rowids
            defer_samples = include_samples and keep_rowids
            page_sources = not ranked and page
            full_sources = not ranked and not current_file and not page_sources
            source_keys = self.source_keys(conn, plan['profile']) if limit != 0 and full_sources else {}
            seen = 0
            stop = None if limit is None else offset + limit
            criterion = policy.country_criterion
            endpoint_checked = criterion.active and criterion.basis != 'exit'
            exit_checked = criterion.active and criterion.basis != 'endpoint'

            # A large Fresh page needs full admission explanations only
            # for its ranked winners. Keep one clock for both steps.
            batch_fresh = (indexed and plan['view'] == FRESHNESS_FRESH
                           and not include_samples and not deep)

            def candidates():
                nonlocal seen
                matches = self._result_matches(conn, plan, policy, counts, filter_stats,
                                               batch_fresh=batch_fresh,
                                               detail_tokens=detail_tokens and not current_file, keep_rowids=keep_rowids,
                                               diagnostics=diagnostics, summary_only=not include_samples,
                                               defer_samples=defer_samples)
                for row, verdict, bucket in matches:
                    if current_file or file_info is not None:
                        allowed = bucket == FRESHNESS_FRESH and row['proxy'] in plan['snapshot'].admitted
                        if current_file and not allowed:
                            continue
                        if file_info is not None and allowed:
                            file_info['rows'] += 1
                    seen += 1
                    if current_file and seen > MAX_BULK_COPY:
                        raise ValueError(f'В файле может быть не более {MAX_BULK_COPY} строк. Сузьте фильтры.')
                    if regions is not None:
                        # The active view is already applied, the page is not.
                        # Keep the original country value for the table itself.
                        country = row['country'] if endpoint_checked else core.row_country(row, policy.country_of)
                        row['country'] = country
                        code = self.region_code(country)
                        if code not in regions:
                            regions[code] = dict(country=code, total=0, fresh=0, stale=0,
                                                 failed=0, unknown=0, rejected=0)
                        regions[code]['total'] += 1
                        regions[code][bucket] += 1
                    if not ranked and (seen <= offset or (stop is not None and seen > stop)):
                        continue
                    if not current_file and not defer_rows:
                        _set_reference_state(row)
                    if not include_samples:
                        row.pop('samples', None)
                    yield row, verdict, bucket

            def file_row(row, verdict):
                country = row['country'] if endpoint_checked else core.row_country(row, policy.country_of)
                record = dict(proxy=row['proxy'], country=self.region_code(country),
                            checked_at=verdict.checked_at, valid_until=verdict.valid_until,
                            latency_ms=row.get('latency_ms'), min_target_reliability=row.get('min_target_reliability'),
                            recommended=row.get('recommended'))
                if plan.get('exit_region'):
                    record['exit_country'] = admission.row_exit_country(row, policy)
                    record['exit_city'] = row.get('exit_city')
                return record

            window = candidates()
            if ranked:
                window = self._recommended_window(conn, plan, window, offset, stop,
                                                  file_row if current_file else None, defer_rows=defer_rows,
                                                  include_samples=include_samples, detail_tokens=detail_tokens)
            elif page_sources:
                # Consume the full iterator for view totals. It yields only
                # the requested window for these SQL-ordered pages.
                window = list(window)
                source_keys = self.source_keys(conn, proxies=[item[0].get('proxy', '') for item in window])

            if current_file:
                compact = [item[0] if ranked else file_row(item[0], item[1]) for item in window]
                return compact, seen, len(compact), cfg
            entries = plan.get('annotation_entries')
            if entries is None:
                entries = self._annotation_snapshot(strict=False)[0] if limit != 0 else {}
            matched = []
            for summary, verdict, bucket in window:
                if batch_fresh and callable(verdict):
                    verdict = verdict(summary)
                proxy = summary.get('proxy', '')
                summary.update(verdict.as_dict())
                summary['freshness'] = bucket
                if regions is None and not endpoint_checked:
                    summary['country'] = core.row_country(summary, policy.country_of)
                if not exit_checked:
                    resolved = policy.exit_country_of(admission.exit_address_of_row(summary))
                    summary['exit_country'] = self.region_code(resolved) or self.region_code(summary.get('exit_country'))
                if not criterion.active:
                    summary.pop('country_match', None)
                if not ranked:
                    summary['source_keys'] = list(dict.fromkeys(source_keys.get(proxy, ())))
                    summary.pop('recommendation', None)
                summary['provider'] = provider_of(proxy) if provider_of else None
                # Even a stored payload from another device cannot provide
                # this local label. Unfiltered reads classify only this page.
                summary.pop('network_type', None)
                if 'network_lookup' in plan:
                    summary['network_type'] = plan['network_lookup'](proxy)
                annotation = entries.get(proxy) or {}
                summary['tags'] = list(annotation.get('tags') or [])
                summary['favorite'] = bool(annotation.get('favorite'))
                summary['note'] = annotation.get('note') or ''
                summary.pop('detail_token', None)
                matched.append(summary)
            load_samples = defer_samples and not defer_rows
            if matched and (detail_tokens or load_samples):
                self._finish_detail_page(conn, plan, cfg, matched, tokens=detail_tokens, samples=load_samples)
            return matched, seen, len(matched), cfg
        finally:
            if indexed:
                index.release()
            elif conn is not None:
                conn.close()

    def _recommended_window(self, conn, plan, candidates, offset, stop, file_row, *,
                            defer_rows=False, include_samples=False, detail_tokens=False):
        """Score only matches, retaining provenance only through the requested window."""
        import heapq
        from itertools import islice

        quality = (plan.get('status') or {}).get('source_quality')
        listed, sources = {}, {}
        scorer = core.recommender(quality, listed, sources, plan['min_success'])

        def scored():
            revisions = None
            while block := list(islice(candidates, 256)):
                proxies = [row['proxy'] for row, _, _ in block]
                if quality:
                    if revisions is None:
                        # The newer key starts with profile_id, not profile.
                        # One count avoids a full results scan per source block.
                        revisions = dict(conn.execute(
                            'SELECT proxy, COUNT(*) FROM results WHERE profile=? '
                            'GROUP BY proxy HAVING COUNT(*) > 1', (plan['profile'],)))
                    keys, families = core.recommendation_sources(conn, proxies, revisions)
                    sources.update(keys)
                    listed.update(families)
                    del keys, families
                else:
                    # The source factor is constant. Defer labels to the final page.
                    listed.update(core.listed_counts(conn, proxies=proxies))
                for row, verdict, bucket in block:
                    proxy = row['proxy']
                    row['recommended'] = scorer(row)
                    if file_row:
                        yield file_row(row, verdict), None, bucket
                    else:
                        yield row, verdict, bucket, sources.get(proxy, ()), listed.get(proxy, 0)
                # Drop the old block before advancing the database cursor.
                sources.clear()
                listed.clear()
                del block, proxies

        def rank(item):
            return -(item[0]['recommended'] or 0.0), item[0].get('proxy') or ''

        if defer_rows:
            best = self._recommended_page(conn, plan['profile'], scored(), offset, stop,
                                          include_samples=include_samples, detail_tokens=detail_tokens)
        else:
            best = (sorted(scored(), key=rank) if stop is None
                    else heapq.nsmallest(stop, scored(), key=rank))
            del best[:offset]
        if file_row:
            return best
        labels = {} if quality else self.source_keys(conn, proxies=[item[0]['proxy'] for item in best])
        for i, (row, verdict, bucket, keys, families) in enumerate(best):
            proxy = row['proxy']
            # Reuse the exact scoring inputs of this winner, including primary
            # source multiplicity. Visible source labels remain unique.
            sources[proxy] = keys
            listed[proxy] = families
            row['recommendation'] = scorer.explain(row)
            row['source_keys'] = list(dict.fromkeys(keys if quality else labels.get(proxy, ())))
            best[i] = (row, verdict, bucket)
        return best

    def _recommended_page(self, conn, profile, scored, offset, stop, *, include_samples, detail_tokens):
        """Retain admission and country decisions while deferring payloads to the final page."""
        import heapq

        seen = 0

        def compact():
            nonlocal seen
            for seen, (row, verdict, bucket, keys, families) in enumerate(scored, 1):
                # The original scan order resolves fully tied revisions.
                yield (-row['recommended'], row['proxy'] or '', seen, row[_DETAIL_ROW], verdict, bucket,
                       row.get('country'), row.get('exit_country'), row.get('country_match'), keys, families)

        # A result can match at most once. SQLite's unfiltered count bounds
        # the suffix without decoding any payload. Use the smaller heap and
        # the actual match count to convert offsets measured from the end.
        suffix = conn.execute('SELECT COUNT(*) FROM results').fetchone()[0] - offset
        if suffix < stop:
            last = heapq.nlargest(max(1, suffix), compact())
            page = last[max(0, seen - stop):max(0, seen - offset)][::-1]
            del last
        else:
            page = heapq.nsmallest(stop, compact())[offset:]
        if not page:
            return []
        rowids = [item[3] for item in page]
        payloads = {rid: (raw, identity) for rid, _, raw, *identity
                    in self._page_measurements(conn, profile, rowids, detail_tokens)}
        best = []
        for score, proxy, _, rowid, verdict, bucket, country, observed, match, keys, families in page:
            raw, identity = payloads.pop(rowid)
            row = _decode_measurement(raw)
            if (row.get('proxy') or '') != proxy:
                raise ValueError('Сохранённый результат повреждён.')
            _set_reference_state(row)
            if not include_samples:
                row.pop('samples', None)
            if detail_tokens:
                # Sign from this batch instead of reading the same row again.
                row[_DETAIL_ROW] = (rowid, self._detail_digest(raw), identity)
            row.update(recommended=-score, country=country, exit_country=observed, country_match=match)
            best.append((row, verdict, bucket, keys, families))
        return best

    def _result_matches(self, conn, plan, policy, counts, filter_stats=None, *,
                        now=None, excluded=None, ordered=True, detail_tokens=False, keep_rowids=False,
                        diagnostics=None, summary_only=False, defer_samples=False, batch_fresh=False):
        """Classify once, counting across tabs before applying the active view."""
        status = plan.get('status') or {}
        scope, access = self.snapshot_scope(status), self.snapshot_access()
        collection = plan.get('collection')
        if excluded is None:
            excluded = frozenset(str(item.get('proxy')) for item in self.scope_exclusion_rows())
        hidden = None
        if filter_stats is not None:
            hidden = filter_stats['hidden']
            controls = {
                'E_SCOPE_PROTOCOL': 'protocol',
                'E_SCOPE_HOSTING': 'hosting',
                'E_STATE_ANONYMITY': 'min_anonymity',
                'E_STATE_LATENCY': 'max_latency',
                'E_STATE_MIN_SUCCESS': 'min_success',
            }
        if now is None:
            now = time.time()
        # The country decision must precede freshness, including for failed
        # and expired rows. Admission then only needs the remaining checks.
        remaining = (dataclasses.replace(policy, country_criterion=None, countries=frozenset())
                     if policy.country_criterion.active else policy)
        # Preserve the fresh view's SQL predicate (including legacy rows
        # without min_target_reliability) without discarding other tabs' rows.
        eligibility_sql = '1'
        params = [plan['profile']]
        if plan['view'] == FRESHNESS_FRESH:
            # Above the tolerance, passing the sum already implies a
            # positive value. Keep both tests at or below the boundary.
            eligibility_sql = "json_extract(payload,'$.min_target_reliability')+1e-12>=?"
            if plan['min_success'] <= 1e-12:
                eligibility_sql = "json_extract(payload,'$.min_target_reliability')>0 AND " + eligibility_sql
            params.insert(0, plan['min_success'])
        # Restrict the SQL sort and payload decoding to members of this list.
        # Read membership in the same transaction as the measurements. Legacy
        # results have no endpoint key and still match by canonical address.
        members = None
        by_rowid = keep_rowids or (detail_tokens and self._has_result_rowid(conn))
        locator = 'results.rowid' if by_rowid else 'NULL'
        search = plan['search']
        criterion = policy.country_criterion
        # A known endpoint country outside the include set is definitive.
        # Earlier filters must retain their first-miss counts. Exit-country,
        # missing and ambiguous facts still use the full geography policy.
        country_first = (criterion.basis == 'endpoint' and bool(criterion.include)
                         and not search and not plan['quick'] and 'annotation_entries' not in plan)
        identity = "json_type(payload,'$.proxy')='text' AND json_extract(payload,'$.proxy')=proxy"
        country = "CAST(json_extract(payload,'$.country') AS BLOB)"
        visible = plan['visible']
        if country_first:
            included_codes = frozenset(code.encode('utf-8') for code in criterion.include)

        def country_miss(raw, proxy, projected):
            if projected == 1:  # Exact repeat of a miss from this scan.
                return bool(proxy.strip())
            # SQLite takes the first duplicate key, Python the last. Leave
            # ambiguous keys and invalid UTF-8 to the full decoder.
            if (projected and len(projected) == 2 and projected.isalpha()
                    and projected.upper() not in included_codes and isinstance(proxy, str) and proxy.strip()
                    and raw.count(b'"proxy"') == 1 and raw.count(b'"country"') == 1
                    and (b'\\' not in raw or b'\\u' not in raw) and b'\0' not in raw):
                if not raw.isascii():
                    try:
                        raw.decode('utf-8')
                    except UnicodeDecodeError:
                        return False
                return True
            return False

        index = getattr(self, '_country_pages', None)
        directory = None
        if (index is not None and conn is index.conn and not excluded and not collection
                and counts is not None and not plan['countries'] and not criterion.active
                and (by_rowid or self._has_result_rowid(conn))):
            version = conn.execute('PRAGMA data_version').fetchone()[0]
            directory = _CountryDirectory(plan, version, index.capacity)
            locator = 'results.rowid'
        pending_index = None
        saved_ids = resume_after = None
        if (country_first and index is not None and conn is index.conn and not excluded
                and not collection and counts is not None and (by_rowid or self._has_result_rowid(conn))):
            signature, saved_ids, misses = index.lookup(plan, criterion.include)
            if saved_ids is None:
                # The first page needs neither the Fresh gate nor the samples
                # of a definitive miss. Reuse the normal indexed query for the
                # remaining IDs in this snapshot. Fall back for broad filters.
                candidates = []
                projection = f'WHEN json_valid(payload) AND {identity} THEN {country}'
                for raw, proxy, rowid, projected in index.scan(plan['profile'], projection, country_miss):
                    if proxy not in visible:
                        continue
                    if country_miss(raw, proxy, projected):
                        misses += 1
                    else:
                        candidates.append(rowid)
                        if len(candidates) > index.capacity:
                            # Keep the prefix bounded. Scan the rest normally
                            # without reevaluating any definitive misses.
                            resume_after = rowid
                            break
                if misses:
                    saved_ids = json.dumps(candidates, separators=(',', ':')) if candidates else ''
                    if resume_after is None:
                        pending_index = signature, weakref.ref(visible), saved_ids, misses
            if saved_ids is not None:
                if hidden is not None:
                    filter_stats['in_scope'] += misses
                    hidden['country'] += misses
                if not saved_ids:
                    if pending_index is not None:
                        index.saved = pending_index
                    return
                country_first = resume_after is not None
        sql_order = ordered and plan['sort'] != 'recommended'
        # Sorting and Fresh eligibility both use json_extract before Python
        # sees a row. Leave an invalid payload as NULL so its key can still
        # be checked against the publication, collection and exclusions.
        value = 'results.payload'
        # Page tokens for legacy views hash the full payload in this loop.
        # A modern table signs the winners later, against their original bytes.
        omit_samples = summary_only and not search and (by_rowid or not detail_tokens)
        if omit_samples or defer_samples or search or country_first or sql_order or plan['view'] == FRESHNESS_FRESH:
            value = 'CASE WHEN json_valid(results.payload) THEN results.payload END'
        source = f'SELECT results.proxy, {locator} AS locator, {value} AS payload FROM results '
        if collection and 'endpoint_id' in schema.columns(conn, 'results'):
            source += ('JOIN membership m ON m.endpoint_id = results.endpoint_id '
                       'JOIN endpoints e ON e.id = m.endpoint_id AND e.canonical = results.proxy '
                       'WHERE profile=? AND m.collection_id=?')
            params.append(collection)
        else:
            source += 'WHERE profile=?'
            if saved_ids is not None:
                prefix = source + ' AND results.rowid IN (SELECT value FROM json_each(?))'
                params.append(saved_ids)
                if resume_after is not None:
                    prefix += ' UNION ALL ' + source + ' AND results.rowid > ?'
                    params.extend((plan['profile'], resume_after))
                source = prefix
            if collection:
                members = frozenset(row[0] for row in conn.execute(
                    'SELECT e.canonical FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
                    'WHERE m.collection_id=?', (collection,)))
        projection = identity if search else 'NULL'
        if country_first:
            projection = f"CASE WHEN {identity} THEN {country} END"
        # Keep SQLite from flattening the subquery and repeating json_valid
        # for each sort key and filter. Decode the bytes per row so invalid
        # UTF-8 inside a stored JSON string cannot abort the SQLite iterator.
        # Skip constructing the complete attempt tree for every candidate.
        # For short records a second SQLite projection costs more than it saves.
        # Retain the raw bytes to detect invalid UTF-8 even in omitted samples.
        summary = 'NULL'
        if defer_samples:
            summary = "CAST(json_remove(payload,'$.samples') AS BLOB)"
            if search:
                # A nonmatching address only needs its key, not another JSON
                # projection. Python remains the authority for Unicode search.
                summary = f'CASE WHEN instr(lower(proxy), ?) THEN {summary} END'
                params.insert(0, search)
        elif omit_samples:
            needed = '1'
            if (country_first or pending_index is not None) and len(criterion.include) <= 32:
                # A shorter copy only helps a row Python decodes. Rows with a
                # foreign endpoint country are nearly all definitive misses.
                # Any row without the copy still decodes the full payload.
                needed = ("coalesce(upper(CAST(json_extract(payload,'$.country') AS BLOB)) IN ("
                          + ','.join('?' for _ in criterion.include) + '), 1)')
                params[0:0] = sorted(criterion.include)
            summary = (f"CASE WHEN length(CAST(payload AS BLOB)) >= 1024 AND {needed} "
                       "THEN CAST(json_remove(payload,'$.samples') AS BLOB) END")
        needs_attempts = plan['quick'] in http_outcomes.ATTEMPT_FILTERS
        reference_filter = plan['quick'] in http_outcomes.REFERENCE_FILTERS
        sql = (f'SELECT CAST(payload AS BLOB), {summary}, {eligibility_sql}, proxy, locator, {projection} '
               f'FROM ({source} LIMIT -1 OFFSET 0)')
        if sql_order:
            sql += ' ORDER BY ' + plan['order']

        def explain(row):
            return admission.admit(row, scope, access, remaining, now, published_at=status.get('generated_at'))

        def classify(row, eligible):
            verdict = explain(row)
            bucket = freshness_of(verdict, row)
            if filter_stats is not None and bucket == FRESHNESS_REJECTED:
                # Only the actual first policy rejection counts. Failed, stale
                # and time-unknown observations have their own tabs.
                filter_stats['rejected'][controls.get(verdict.reason_code, 'other')] += 1
            if counts is not None:
                counts[bucket] = counts.get(bucket, 0) + 1
                counts['all'] += 1
            if eligible and plan['view'] in ('all', bucket):
                return row, verdict, bucket

        # Reuse the core's all-fresh proof on live SQLite records. Remove
        # only resolvers whose corresponding rules cannot run. A failed
        # proof or an active callback keeps the ordinary per-row decisions.
        proof_policy = None
        # Both sparse and broad selections apply matches_filters before
        # testing the remaining policy on this read's live records.
        indexed_country = saved_ids is not None or resume_after is not None
        if (batch_fresh and (directory is not None or indexed_country)
                and remaining.deny_match is None and remaining.protocol in (None, 'all')
                and not remaining.exclude_hosting and not remaining.countries):
            proof_policy = dataclasses.replace(remaining, country_criterion=None, protocol_of=None,
                                               country_of=None, exit_country_of=None, hosting_of=None)

        def fresh_block(block):
            rows = [row for row, _ in block]
            if admission.current_publication(rows, scope, access, proof_policy, now,
                                             published_at=status.get('generated_at'), generation=plan['generation']):
                counts[FRESHNESS_FRESH] += len(rows)
                counts['all'] += len(rows)
                for row, eligible in block:
                    if eligible:
                        # Defer only the explanation, using the same scope,
                        # policy and timestamp. The SQL gate stays separate.
                        yield row, explain, FRESHNESS_FRESH
            else:
                for row, eligible in block:
                    if match := classify(row, eligible):
                        yield match

        # Only a declared endpoint code is independent of the address.
        # Cache its normalized spelling for this scan, never the record.
        endpoint_hits = {} if indexed_country and not criterion.exclude else None
        block = []
        for raw, short, eligible, proxy, rowid, projected in conn.execute(sql, params):
            if not eligible and counts is None:
                continue
            if visible is not None and proxy not in visible:
                continue
            if (members is not None and proxy not in members) or proxy in excluded:
                continue
            try:
                if country_first and country_miss(raw, proxy, projected):
                    if hidden is not None:
                        filter_stats['in_scope'] += 1
                        hidden['country'] += 1
                    continue
                payload = raw.decode('utf-8') if raw is not None else None
                if (search and projected and isinstance(proxy, str) and search not in proxy.lower()
                        and payload.count('"proxy"') == 1
                        and ('\\' not in payload or '\\u' not in payload) and '\0' not in payload):
                    row = {'proxy': proxy}
                else:
                    content = short if short and '\0' not in payload else payload
                    row = _decode_measurement(content) if content is not None else None
                    if short and isinstance(row, dict) and (
                            (needs_attempts and not http_outcomes.has_counts(row))
                            or ((reference_filter or counts is not None) and core._may_have_reference(payload))):
                        # Legacy samples and newer summary counters may
                        # disagree. Compare both before discarding attempts.
                        row = _decode_measurement(payload)
            except (TypeError, ValueError, RecursionError):
                row = None
            valid = (isinstance(row, dict) and isinstance(proxy, str) and proxy.strip()
                     and row.get('proxy') == proxy)
            if directory is not None:
                if directory.total >= MAX_INDEXED_RESULTS:
                    directory = None
                else:
                    directory.add(rowid, row if valid else None)
            if not valid:
                if diagnostics is not None:
                    diagnostics['skipped_invalid'] = diagnostics.get('skipped_invalid', 0) + 1
                continue
            if filter_stats is not None:
                filter_stats['in_scope'] += 1
            if 'annotation_entries' in plan:
                entry = plan['annotation_entries'].get(proxy) or {}
                tags = entry.get('tags') or ()
                note = (entry.get('note') or '').strip()
                mark = plan['mark']
                missed = None
                if ((mark == 'favorite' and not entry.get('favorite'))
                        or (mark == 'noted' and not note) or (mark == 'tagged' and not tags)
                        or (mark == 'unmarked' and (entry.get('favorite') or tags or note))):
                    missed = 'mark'
                elif plan['tag'] and not any(tag.strip().casefold() == plan['tag'] for tag in tags):
                    missed = 'tag'
                elif plan['note_q'] and plan['note_q'] not in note.casefold():
                    missed = 'note_q'
                if missed:
                    if hidden is not None:
                        hidden[missed] += 1
                    continue
            if not self.matches_filters(plan, row, policy, hidden, now=now, endpoint_hits=endpoint_hits):
                continue
            if proof_policy is not None:
                if by_rowid:
                    row[_DETAIL_ROW] = rowid
                block.append((row, eligible))
                # Do not keep a batch of large attempt trees alive.
                if len(block) == 32 or ('samples' in row and len(raw) >= 1024):
                    yield from fresh_block(block)
                    block.clear()
            elif match := classify(row, eligible):
                if by_rowid or detail_tokens:
                    row[_DETAIL_ROW] = rowid if by_rowid else self._detail_digest(payload)
                yield match
        if block:
            yield from fresh_block(block)
        # Publish only a completely consumed scan. Abandoned generators and
        # failed queries cannot replace a known-good index.
        if directory is not None:
            index.directory = directory
        if pending_index is not None:
            index.saved = pending_index

    @staticmethod
    def region_code(country):
        code = country.strip().upper() if isinstance(country, str) and country.isascii() else ''
        return code if geoip.COUNTRY_CODE.fullmatch(code) else None

    def matches_filters(self, plan, row, policy, hidden=None, *, now=None, endpoint_hits=None):
        """Apply shared filters in order, optionally counting only the first miss."""
        proxy = row.get('proxy', '')
        if plan['search'] and plan['search'] not in proxy.lower():
            if hidden is not None:
                hidden['q'] += 1
            return False
        quick = plan['quick']
        if quick == 'speed':
            speed = row.get('speed') if isinstance(row.get('speed'), dict) else {}
            speed_mbps = speed.get('mbps', row.get('mbps'))
            quick_match = speed_mbps is not None and speed_mbps > 0
        elif quick == 'http':
            quick_match = core.proxy_protocol(proxy) in ('http', 'https')
        elif quick == 'clean':
            quick_match = core.reputation_status(row) == 'clean'
        elif quick in http_outcomes.ATTEMPT_FILTERS or quick in http_outcomes.REFERENCE_FILTERS:
            quick_match = http_outcomes.matches(row, quick)
        else:
            quick_match = True
        if not quick_match:
            if hidden is not None:
                hidden['quick'] += 1
            return False
        criterion = policy.country_criterion
        code = row.get('country') if endpoint_hits is not None else None
        if isinstance(code, str) and code in endpoint_hits:
            row['country'] = endpoint_hits[code]
            row['country_match'] = 'endpoint'
        elif criterion.active:
            decision, endpoint, observed = admission.country_verdict(row, policy, now)
            if not decision.matched:
                if hidden is not None:
                    hidden['country'] += 1
                return False
            if criterion.basis != 'exit':
                row['country'] = endpoint
            if criterion.basis != 'endpoint':
                row['exit_country'] = observed
            if decision.unknown:
                row['country_match'] = 'needs_measurement' if decision.needs_measurement else 'unverified'
            elif criterion.basis == 'either':
                if endpoint in criterion.include and observed in criterion.include:
                    row['country_match'] = 'both'
                else:
                    row['country_match'] = 'endpoint' if endpoint in criterion.include else 'exit'
            else:
                row['country_match'] = criterion.basis
                if isinstance(code, str) and len(code) == 2 and code.isascii() and code.isalpha():
                    endpoint_hits[code] = endpoint
        if plan.get('network_type') and plan['network_lookup'](proxy) != plan['network_type']:
            if hidden is not None:
                hidden['network_type'] += 1
            return False
        if plan.get('stable_only'):
            from . import result_stability

            entry = plan['stable_members'].get(proxy)
            if (entry is None or entry[0] != row.get('checked_at') or now >= entry[1]
                    or not result_stability.public_scope_matches(
                        row, plan['stable_status'], self.snapshot_access(), now)):
                if hidden is not None:
                    hidden['stable_only'] += 1
                return False
        return True

    def source_keys(self, conn, profile=None, *, proxies=None):
        try:
            return core.source_map(conn, profile, proxies=proxies)
        except sqlite3.Error:
            return {}

    def results(self, query):
        """One page of the current scope, with a digest the client must reuse."""
        plan = self.result_plan(query)
        scope = dict(collection=plan['collection'], measured_collection=plan.get('measured_collection') or '')
        if 'network_facts' in plan:
            scope['network_facts'] = plan['network_facts']
        regions = {} if query.get('regions') == ['1'] else None
        if query.get('fresh_file') == ['1'] and plan['view'] == FRESHNESS_FRESH and plan['published']:
            scope['fresh_file'] = dict(rows=0, limit=MAX_BULK_COPY)
        if query.get('explain') == ['1']:
            scope['filter_stats'] = dict(
                in_scope=0, hidden=dict(q=0, quick=0, country=0),
                rejected=dict(protocol=0, hosting=0, min_anonymity=0, max_latency=0, min_success=0, other=0))
            for key in ('mark', 'tag', 'note_q', 'network_type', 'stable_only'):
                if plan[key]:
                    scope['filter_stats']['hidden'][key] = 0
        if not plan['profile'] or not plan['available']:
            if regions is not None:
                scope['regions'] = []
            return dict(rows=[], total=0, targets=[], profile=plan['profile'], offset=plan['offset'],
                        limit=plan['limit'], view=plan['view'], scope_digest=plan['digest'],
                        generation=plan['generation'], published=plan['published'], **scope,
                        state=(plan.get('status') or {}).get('state'),
                        state_detail=(plan.get('status') or {}).get('state_detail'),
                        state_detail_label=state_detail_text((plan.get('status') or {}).get('state_detail')),
                        counts={}, columns=list(COMPACT_COLUMNS), snapshot_state=plan['snapshot'].state)
        counts = {}
        with_matrix = query.get('matrix') == ['1']
        window, total, _, cfg = self.scoped_rows(plan, offset=plan['offset'], limit=plan['limit'],
                                                  counts=counts, include_samples=with_matrix, regions=regions,
                                                  filter_stats=scope.get('filter_stats'), file_info=scope.get('fresh_file'),
                                                  detail_tokens=query.get('detail_tokens') == ['1'], diagnostics=scope)
        if regions is not None:
            scope['regions'] = sorted(regions.values(),
                                      key=lambda r: (-r['total'], r['country'] is None, r['country']))
        if with_matrix:
            scope['matrix'] = self._matrix_rows(window, cfg)
        targets = [dict(name=item.get('name', ''), url=core.public_url(item['url']))
                   for item in cfg.get('targets', []) if isinstance(item, dict) and item.get('url')]
        return dict(rows=window, total=total, targets=targets, profile=plan['profile'],
                    offset=plan['offset'], limit=plan['limit'], view=plan['view'],
                    scope_digest=plan['digest'], generation=plan['generation'],
                    published=plan['published'], snapshot_state=plan['snapshot'].state, **scope,
                    state=(plan.get('status') or {}).get('state'),
                    state_detail=(plan.get('status') or {}).get('state_detail'),
                    state_detail_label=state_detail_text((plan.get('status') or {}).get('state_detail')),
                    counts=counts, columns=list(COMPACT_COLUMNS),
                    request_profile=cfg.get('request_profile', 'workbench'),
                    reputation_policy=cfg.get('reputation', {}), anonymity=bool(cfg.get('anonymity')),
                    stale=False, favorites_only=plan['mark'] == 'favorite')

    def current_results_file(self, payload):
        """A point-in-time download across the current Fresh tab, without publishing."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается запрос на скачивание.')
        fmt = payload.get('format')
        expected = payload.get('scope_digest')
        if fmt not in ('txt', 'csv', 'json'):
            raise ValueError('Выберите TXT, CSV или JSON.')
        if not isinstance(expected, str) or not expected.strip():
            raise ValueError('Обновите таблицу перед скачиванием.')
        query = self.query_of(payload.get('query'))
        if query.get('view') != ['fresh'] or any(len(values) != 1 for values in query.values()):
            raise ValueError('Скачивание доступно на вкладке свежих результатов.')
        plan = self.result_plan(query)
        if (expected != plan['digest'] or not plan['published'] or not plan['snapshot'].admitted):
            raise CurrentResultsChanged('Обновите таблицу и выберите свежие результаты.')
        include_region = payload.get('exit_region', False)
        if type(include_region) is not bool:
            raise ValueError('Invalid exit_region')
        plan['exit_region'] = include_region and fmt != 'txt'
        rows, _, _, _ = self.scoped_rows(plan, current_file=True)
        if not rows:
            raise CurrentResultsChanged('Нет актуальных замеров для этих условий.')
        options = {'exit_region': True} if plan['exit_region'] else {}
        content = exportsvc.render_current_results(rows, fmt, **options).encode('utf-8')
        # A long sort or serialization can outlive a publication or measurement.
        publication, _ = self._publication()
        if (publication.generation != plan['generation'] or publication.state != plan['snapshot'].state
                or publication.admitted != plan['snapshot'].admitted
                or self._network_changed(plan) or self._stability_changed(plan)
                or ('annotation_revision' in plan and self._annotation_snapshot()[2] != plan['annotation_revision'])
                or min(row['valid_until'] for row in rows) <= time.time()):
            raise CurrentResultsChanged('Срок действия или публикация изменились. Обновите результаты.')
        return fmt, content, len(rows)

    def view_counts(self, plan):
        """How many rows each freshness view holds; drives the view tabs."""
        counts = {}
        self.scoped_rows(plan, limit=0, counts=counts)
        return counts

    def iter_buckets(self, plan):
        """Freshness bucket of every row in scope, ignoring the active view."""
        probe = dict(plan, view='all', offset=0, limit=PAGE_SIZE_MAX)
        rows, _, _, _ = self.scoped_rows(probe, limit=None)
        return (row.get('freshness') for row in rows)

    @staticmethod
    def _matrix_rows(page, config=None):
        """Project just the attempts for the selected window, in its exact order."""
        rows = []
        for row in page:
            samples = (target_health.valid_attempts(row, config) if config is not None
                       else row.get('samples'))
            row.pop('samples', None)
            cells = []
            for sample in samples if isinstance(samples, list) else ():
                if not isinstance(sample, dict):
                    continue
                ms = next((sample[k] for k in ('ms', 'elapsed_ms', 'latency_ms')
                           if sample.get(k) is not None), None)
                cells.append(dict(target=sample.get('target'), attempt=sample.get('attempt'),
                                  ok=bool(sample.get('ok')), status=sample.get('status'),
                                  ms=ms, error=sample.get('error')))
            rows.append(dict(proxy=row.get('proxy'), cells=cells, error=row.get('error'),
                             reliability=row.get('min_target_reliability')))
            if 'network_type' in row:
                rows[-1]['network_type'] = row['network_type']
        return rows

    def matrix(self, query):
        """Compatibility route using the same scope, window and sample projection as Results."""
        data = self.results(dict(query, matrix=['1'], detail_tokens=['0']))
        matrix = dict(rows=data.get('matrix', []), targets=data['targets'], generation=data['generation'],
                      scope_digest=data['scope_digest'], profile=data['profile'])
        if 'network_facts' in data:
            matrix['network_facts'] = data['network_facts']
        return matrix

    @staticmethod
    def recent_checks(conn, row):
        """Return only the timing and recorded outcome of comparable checks."""
        return quality.check_history(conn, row, recent=True)['checks']

    @staticmethod
    def _detail_record(conn, profile, proxy):
        """Use the endpoint index for current databases and the legacy key otherwise."""
        sql = 'SELECT payload FROM results WHERE profile=? AND proxy=?'
        params = [profile, proxy]
        if 'endpoint_id' in schema.columns(conn, 'results'):
            sql += ' AND endpoint_id=?'
            params.append(schema.endpoint_id(proxy))
        record = conn.execute(sql, params).fetchone()
        if record is None:
            return None
        row = _decode_measurement(record[0])
        if not isinstance(row, dict) or row.get('proxy') != proxy:
            raise ValueError('Сохранённый результат повреждён.')
        return row

    @staticmethod
    def _has_result_rowid(conn):
        source = conn.execute("SELECT type, sql FROM sqlite_master WHERE name='results'").fetchone()
        return bool(source and source[0] == 'table' and not re.search(r'WITHOUT\s+ROWID', source[1], re.I))

    @staticmethod
    def _detail_digest(payload):
        return hashlib.sha256(payload.encode('utf-8') if isinstance(payload, str) else payload).digest()

    @staticmethod
    def _detail_context(plan, cfg):
        # A change in the filters, clock, or personal notes does not change
        # which measurement the user selected. A single changed sample does.
        # A named profile can change its settings without changing its id.
        data = [plan['profile'], plan['generation'], plan['snapshot'].state,
                (plan.get('status') or {}).get('generated_at'), cfg]
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).digest()

    @staticmethod
    def _detail_identity_columns(columns):
        # Use fixed schema names. Older three-column databases have none of
        # the additional identity columns carried by current measurements.
        return ''.join(', ' + key for key in schema.RESULTS_NEW_KEY if key in columns)

    def _detail_token(self, context, proxy, rowid, digest, identity=()):
        record = json.dumps([proxy, rowid, *identity], separators=(',', ':')).encode()
        return hmac.digest(self._detail_key, context + record + digest, 'sha256').hex()

    def _page_measurements(self, conn, profile, rowids, tokens):
        """One indexed batch in the same transaction, after filtering and paging."""
        marks = ','.join('?' * len(rowids))
        extra = self._detail_identity_columns(schema.columns(conn, 'results')) if tokens else ''
        sql = f'SELECT rowid, proxy, payload{extra} FROM results WHERE profile=? AND rowid IN ({marks})'
        return conn.execute(sql, (profile, *rowids))

    def _finish_detail_page(self, conn, plan, cfg, rows, *, tokens, samples):
        """Use the same original measurement for matrix attempts and the signed detail token."""
        context = self._detail_context(plan, cfg) if tokens else None
        pending = {}
        for row in rows:
            handle = row.pop(_DETAIL_ROW)
            if isinstance(handle, bytes):
                row['detail_token'] = self._detail_token(context, row['proxy'], None, handle)
            elif isinstance(handle, tuple):
                row['detail_token'] = self._detail_token(context, row['proxy'], *handle)
            else:
                pending[handle] = row
        if not pending:
            return
        for rowid, proxy, raw, *identity in self._page_measurements(conn, plan['profile'], pending, tokens):
            row = pending.pop(rowid)
            if row.get('proxy') != proxy:
                raise ValueError('Сохранённый результат повреждён.')
            if samples:
                record = _decode_measurement(raw)
                if 'samples' in record:
                    row['samples'] = record['samples']
            if tokens:
                row['detail_token'] = self._detail_token(context, proxy, rowid, self._detail_digest(raw), identity)
        if pending:
            raise ValueError('Не удалось прочитать выбранные результаты.')

    def _verified_detail_record(self, conn, plan, cfg, proxy, token):
        # The token is opaque. Check the indexed candidates for this one
        # address, without accepting a different revision as a fallback.
        if not re.fullmatch(r'[0-9a-f]{64}', token):
            return None
        context = self._detail_context(plan, cfg)
        columns = schema.columns(conn, 'results')
        by_rowid = self._has_result_rowid(conn)
        locator = 'rowid' if by_rowid else 'NULL'
        extra = self._detail_identity_columns(columns) if by_rowid else ''
        sql = f'SELECT {locator}, payload{extra} FROM results WHERE profile=? AND proxy=?'
        params = [plan['profile'], proxy]
        if 'endpoint_id' in columns:
            sql += ' AND endpoint_id=?'
            params.append(schema.endpoint_id(proxy))
        for rowid, raw, *identity in conn.execute(sql, params):
            expected = self._detail_token(context, proxy, rowid, self._detail_digest(raw), identity)
            if hmac.compare_digest(expected, token):
                row = _decode_measurement(raw)
                return row if isinstance(row, dict) and row.get('proxy') == proxy else None
        return None

    def exact_detail(self, payload, *, history_only=False):
        fields = {'proxy', 'detail_token'} if history_only else {'proxy', 'detail_token', 'query'}
        if not isinstance(payload, dict) or payload.keys() != fields:
            raise ValueError('Некорректный запрос результата.')
        proxy, token = payload['proxy'], payload['detail_token']
        if (not isinstance(proxy, str) or not proxy.strip() or len(proxy) > 512
                or not isinstance(token, str) or not token.strip()):
            raise ValueError('Укажите адрес и идентификатор измерения.')
        filters = None if history_only else self.parse_results_query(self._table_controls(payload['query']))
        try:
            return self.detail(proxy, detail_token=token, filters=filters, history_only=history_only)
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            raise MeasurementChanged('Измерение изменилось или недоступно. Обновите результаты.') from None

    def detail(self, proxy, *, detail_token=None, filters=None, history_only=False):
        """Full row with its samples.  Read-only, lock-free, and honest about age.

        Defect 5: the details pane must open during a scan or a watch, so no
        exclusive data lock is taken.  Defect 3: an expired row is described
        with its reason instead of being reported as "not found".
        """
        if not isinstance(proxy, str) or not proxy or len(proxy) > 512:
            raise ValueError('Некорректный адрес прокси.')
        plan = self.result_plan({})
        if filters is not None:
            # Selection controls (collection, tags, free text) can change
            # independently. Only the admission policy affects this verdict.
            plan.update(filters)
        if plan['published'] and plan['visible'] is not None and proxy not in plan['visible']:
            raise ValueError('Детали прокси не найдены в текущем снимке.')
        if not plan['profile'] or not plan['available']:
            raise ValueError('Результаты не найдены.')
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Результаты не найдены.')
        try:
            cfg = self.profile_config(conn, plan['profile'], required=detail_token is not None)
            row = (self._detail_record(conn, plan['profile'], proxy) if detail_token is None
                   else self._verified_detail_record(conn, plan, cfg, proxy, detail_token))
            if row is None:
                raise ValueError('Детали прокси не найдены.')
            if history_only:
                # The signed measurement and its observations share this read transaction.
                return quality.check_history(conn, row)
            editable = self._annotation_visible(conn, plan, proxy)
            from . import result_stability
            recent, stability = result_stability.detail(
                conn, row, cfg, dict(plan.get('status') or {}, visible=plan['visible']),
                self.snapshot_access(), time.time())
            listed_at = None
            if (stability is not None and row.get('collection_id') == schema.PUBLIC_COLLECTION_ID
                    and row.get('access_id') == schema.PUBLIC_ACCESS_ID):
                # The endpoint can also be present in a private collection.
                # Never read an earlier timestamp belonging to that collection.
                try:
                    listed = conn.execute('SELECT added_at FROM membership WHERE collection_id=? AND endpoint_id=?',
                                          (schema.PUBLIC_COLLECTION_ID, schema.endpoint_id(proxy))).fetchone()
                except sqlite3.OperationalError as exc:
                    if not str(exc).startswith(('no such table:', 'no such column:')):
                        raise
                    listed = None
                if (listed and type(listed[0]) in (int, float)
                        and 0 < listed[0] <= row['checked_at']):
                    listed_at = listed[0]
        except (TypeError, json.JSONDecodeError):
            raise ValueError('Сохранённый результат повреждён.') from None
        except sqlite3.Error:
            raise ValueError('Не удалось прочитать результаты.') from None
        finally:
            conn.close()
        denylist = core.load_local_denylist(self.data)
        policy = self.result_policy(plan, cfg, denylist=denylist)
        verdict = admission.admit(row, self.snapshot_scope(plan.get('status') or {}),
                                  self.snapshot_access(), policy, time.time(),
                                  published_at=(plan.get('status') or {}).get('generated_at'))
        try:
            annotation = self._annotation_snapshot()[0].get(proxy) or {}
        except ValueError:
            # Keep diagnostics available when a damaged sidecar cannot be edited.
            annotation, editable = {}, False
        from . import exit_regions
        payload = dict(row)
        payload['exit_country'] = admission.row_exit_country(row, policy)
        payload.update(exit_regions.describe(payload['exit_country'], row.get('exit_city')))
        payload.pop('network_type', None)
        if 'network_lookup' in plan:
            payload['network_type'] = plan['network_lookup'](proxy)
        payload.update(verdict.as_dict())
        payload['freshness'] = freshness_of(verdict, row)
        fields = self._annotation_fields(annotation)
        payload.update(fields)
        payload['annotation_versions'] = self._annotation_versions(plan, proxy, fields) if editable else None
        payload['generation'] = plan['generation']
        payload['recent_checks'] = recent
        payload['stability'] = stability
        payload['first_seen_in_collection'] = listed_at
        if detail_token is not None:
            payload['detail_token'] = detail_token
            payload['attempt_outcomes'] = target_health.attempt_outcomes(row, cfg)
        return payload

    def test_proxy(self, payload):
        """A diagnostic row test that is signed with the volume it really used.

        Defect 23 and R18: the quick test must not bypass the shared policy, must
        not run forever, and must say what it did and did not measure.  It never
        replaces the stored observation, so a refresh of the row is offered as a
        separate action instead of being implied by this answer.
        """
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        proxy = core.normalize(str(payload.get('proxy') or '').strip())
        if proxy is None:
            raise ValueError('Укажите публичный IP-адрес и порт прокси без credentials.')
        try:
            threshold = float(payload.get('min_success', 2/3))
        except (TypeError, ValueError):
            raise ValueError('Некорректный порог успешности.') from None
        if not 0 <= threshold <= 1:
            raise ValueError('Некорректный порог успешности.')

        plan = self.result_plan({'min_success': [str(threshold)]})
        profile = plan['profile']
        if not profile or not plan['available']:
            raise ValueError('Сначала выполните проверку: быстрый тест использует её targets.')
        conn = self.read_connection()
        try:
            profile_config = self.profile_config(conn, profile)
        finally:
            if conn is not None:
                conn.close()
        targets = profile_config.get('targets') if isinstance(profile_config, dict) else None
        if not isinstance(targets, list) or not targets:
            raise ValueError('В активном профиле нет targets для быстрого теста.')

        config = dict(profile_config)
        # A row test verifies service availability, not a second anonymity/speed
        # campaign. Keep the configured targets and threshold, but cap the
        # auxiliary request budget so one click cannot hang the GUI.
        config['anonymity'] = None
        config['speedtest'] = None
        config['timeout'] = min(max(float(config.get('timeout', 5)), .1), QUICK_TEST_TIMEOUT_CAP_S)
        config['max_bytes'] = min(max(int(config.get('max_bytes', 1024*1024)), 1024), QUICK_TEST_MAX_BYTES)
        attempts = max(1, int(config.get('attempts', 1) or 1))
        target_names = [str(item.get('name') or core.public_url(item.get('url', ''))) for item in targets
                        if isinstance(item, dict)]
        denylist = core.load_local_denylist(self.data)
        if denylist.error:
            raise ValueError('Не удалось прочитать локальный denylist.')
        required_anonymity = str(profile_config.get('min_anonymity') or 'any')
        reputation = profile_config.get('reputation') or {}
        strict = bool(reputation.get('strict', False))
        denied_by = denylist.match(proxy)
        # The volume this click can cost, stated before it is spent.
        planned_requests = attempts * max(1, len(target_names))
        deadline_s = QUICK_TEST_DEADLINE_S
        scope = dict(kind='quick_diagnostic', stored=False, targets=len(target_names),
                     attempts=attempts, planned_requests=planned_requests,
                     max_request_bytes=config['max_bytes'],
                     request_timeout_s=config['timeout'],
                     whole_deadline_s=deadline_s,
                     skipped=['reputation_pipeline', 'anonymity_judge', 'bandwidth'],
                     policy=dict(min_success=threshold, min_anonymity=required_anonymity,
                                 strict=strict, local_denylist=True),
                     recheck_action='recheck',
                     recheck_note=tr('Полная перепроверка обновит строку результата и её свежесть.',
                                     'A full re-check updates the stored row and its freshness.'))
        if denied_by:
            return dict(ok=False, latency_ms=None, status=None, error='E_SCOPE_DENYLIST',
                        targets=target_names, profile=profile, scope=scope, timed_out=False,
                        admission='E_SCOPE_DENYLIST', stored=False)

        async def _test():
            started = time.monotonic()
            try:
                row = await asyncio.wait_for(core.check_proxy(proxy, config, core.Rate(0)), deadline_s)
            except asyncio.TimeoutError:
                return dict(ok=False, latency_ms=None, status=None, error='E_LIMIT_BUDGET',
                            targets=target_names, profile=profile, timed_out=True,
                            elapsed_s=round(time.monotonic() - started, 3), requests_made=planned_requests)
            errors = [sample.get('error') for sample in row.get('samples', [])
                      if isinstance(sample, dict) and sample.get('error')]
            made = len(row.get('samples') or [])
            reliability = row.get('min_target_reliability')
            ok = bool(reliability is not None and reliability + 1e-12 >= threshold and not row.get('error'))
            admission_code = None
            if row.get('error') or reliability is None or reliability + 1e-12 < threshold:
                admission_code = 'E_STATE_MEASUREMENT_FAILED' if (row.get('error') or not reliability) else 'E_STATE_MIN_SUCCESS'
            elif strict and core.reputation_status(row) not in ('clean',):
                admission_code = 'E_STATE_REPUTATION_UNKNOWN'
            elif required_anonymity != 'any':
                # The judge was not part of this test, so this axis is unknown,
                # never a pass: the shared policy is not bypassed silently.
                ok = False
                admission_code = 'E_STATE_ANONYMITY'
            elif denied_by:
                ok = False
                admission_code = 'E_SCOPE_DENYLIST'
            return dict(ok=ok, latency_ms=row.get('latency_ms'), status=reliability,
                        error=row.get('error') or (errors[0] if errors else ('CHECK_FAILED' if not ok else None)),
                        admission=admission_code, targets=target_names, profile=profile,
                        timed_out=False, elapsed_s=round(time.monotonic() - started, 3),
                        requests_made=made, anonymity_evaluated=False, reputation_evaluated=False,
                        bandwidth_evaluated=False, stored=False)

        try:
            result = asyncio.run(_test())
        except Exception as exc:
            return dict(ok=False, error=type(exc).__name__, latency_ms=None, targets=target_names,
                        profile=profile, scope=scope, timed_out=False, stored=False)
        result['scope'] = dict(scope, requests_made=result.get('requests_made', 0),
                               elapsed_s=result.get('elapsed_s'), timed_out=result.get('timed_out', False))
        return result

    def add_denylist(self, payload):
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        proxies = payload.get('proxies')
        if not isinstance(proxies, list) or not 1 <= len(proxies) <= MAX_SELECTION:
            raise ValueError('Выберите от 1 до 1000 прокси для локального denylist.')
        normalized = []
        seen = set()
        for value in proxies:
            if not isinstance(value, str):
                raise ValueError('Выбран список содержит некорректный адрес прокси.')
            proxy = core.normalize(value)
            if proxy is None:
                raise ValueError('Нужен публичный IP-адрес, порт и протокол без логина или пароля.')
            if proxy not in seen:
                seen.add(proxy)
                normalized.append(proxy)

        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            settings = self.settings()
            existing = set(line.strip() for line in settings.get('denylist', '').splitlines() if line.strip())
            existing_proxies = {core.normalize(line) for line in existing}
            existing_proxies.discard(None)
            added = [proxy for proxy in normalized if proxy not in existing_proxies]
            if added:
                settings['denylist'] = '\n'.join(sorted(existing | set(added)))
                self.save(settings)
            return dict(added=added, count=len(added))

    # -- tags, favourites, notes, saved views, history ------------------

    def _annotations_document(self):
        """A missing file is empty. A broken one must never be overwritten."""
        try:
            data = json.loads(self.annotations.path.read_text(encoding='utf-8'))
            if not isinstance(data, dict) or not isinstance(data.get('entries'), dict):
                raise ValueError
            for entry in data['entries'].values():
                if (not isinstance(entry, dict) or not isinstance(entry.get('tags', []), list)
                        or not all(isinstance(item, str) for item in entry.get('tags', []))
                        or not isinstance(entry.get('note', ''), str)
                        or not isinstance(entry.get('favorite', False), bool)):
                    raise ValueError
            return data
        except FileNotFoundError:
            return {'entries': {}}
        except (ValueError, RecursionError, OSError):
            raise ValueError('Не удалось прочитать файл пометок. Проверьте gui-annotations.json.') from None

    def _annotation_snapshot(self, *, strict=True):
        """One read-only revision shared by filters, row labels and tag suggestions."""
        with self.annotations.lock:
            try:
                info = self.annotations.path.stat()
                stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if self._annotation_cache and self._annotation_cache[0] == stamp:
                    return self._annotation_cache[1]
                entries = self._annotations_document()['entries']
                tags = sorted({tag for entry in entries.values() for tag in entry.get('tags', [])})
                snapshot = (entries, tuple(tags), digest_of(entries))
                self._annotation_cache = (stamp, snapshot) if info.st_size <= 8 * 1024 * 1024 else None
                return snapshot
            except FileNotFoundError:
                self._annotation_cache = None
            except (ValueError, OSError):
                self._annotation_cache = None
                if strict:
                    raise ValueError('Не удалось прочитать файл пометок. Проверьте gui-annotations.json.') from None
            return {}, (), digest_of({})

    def annotation_state(self):
        return copy.deepcopy(self._annotation_snapshot()[0])

    def tags_in_use(self):
        return list(self._annotation_snapshot(strict=False)[1])

    @staticmethod
    def _annotation_visible(conn, plan, proxy):
        """A visible published result may be annotated even after its TTL."""
        if (not plan['published'] or not plan['profile'] or proxy not in plan['visible']
                or core.normalize_custom(proxy) != proxy):
            return False
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                            "AND name='candidate_scope_exclusion'").fetchone():
            return True
        return not conn.execute(
            'SELECT 1 FROM candidate_scope_exclusion WHERE proxy=? AND scope_digest=?',
            (proxy, schema.DEFAULT_SCOPE)).fetchone()

    @staticmethod
    def _annotation_fields(entry):
        return dict(favorite=bool(entry.get('favorite')), tags=sorted(set(entry.get('tags', []))),
                    note=entry.get('note', ''))

    def _annotation_versions(self, plan, proxy, fields):
        versions = {}
        for field, value in fields.items():
            state = json.dumps([proxy, plan['profile'], plan['generation'], field, value],
                               separators=(',', ':')).encode()
            versions[field] = hmac.digest(self._annotation_key, state, 'sha256').hex()
        return versions

    @staticmethod
    def _annotation_request(payload):
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        proxy = payload.get('proxy')
        if (not isinstance(proxy, str) or not proxy or len(proxy) > 512
                or core.normalize_custom(proxy) != proxy):
            raise ValueError('Некорректный адрес прокси.')
        changes = payload.get('changes')
        if not isinstance(changes, dict) or not changes or changes.keys() - {'favorite', 'tags', 'note'}:
            raise ValueError('Укажите изменения избранного, тегов или заметки.')
        versions = payload.get('annotation_versions')
        if not isinstance(versions, dict) or any(
                not isinstance(versions.get(key), str) or not versions[key].strip() for key in changes):
            raise ValueError('Для каждого изменённого поля нужна версия из карточки результата.')
        changes = dict(changes)
        if 'favorite' in changes and not isinstance(changes['favorite'], bool):
            raise ValueError('Для избранного укажите true или false.')
        if 'note' in changes:
            note = changes['note']
            if not isinstance(note, str) or len(note) > 2000 or re.search(r'[\ud800-\udfff]', note):
                raise ValueError('Заметка должна быть строкой длиной до 2000 символов.')
        if 'tags' in changes:
            tags = changes['tags']
            if not isinstance(tags, list) or any(
                    not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 40
                    or tag.splitlines() != [tag] or re.search(r'[\ud800-\udfff]', tag)
                    for tag in tags):
                raise ValueError('Теги должны быть непустыми строками до 40 символов без переносов.')
            changes['tags'] = sorted({tag.strip() for tag in tags})
        return proxy, changes, versions

    def export_annotations(self, payload):
        if not isinstance(payload, dict) or set(payload) - {'include_notes'}:
            raise ValueError('Некорректные параметры копии пометок.')
        include = payload.get('include_notes', False)
        if not isinstance(include, bool):
            raise ValueError('Укажите, нужны ли заметки в файле.')
        entries = self._annotation_snapshot()[0]
        result = annotation_transfer.export_document(entries, include_notes=include)
        # Leave room for preview options and the confirmation token on reimport.
        if len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()) > MAX_BODY - 1024:
            raise ValueError('Файл пометок слишком велик для переноса.')
        return result

    def import_annotations(self, payload, *, apply=False):
        if not isinstance(payload, dict) or set(payload) - {'document', 'fields', 'note_mode', 'preview_token'}:
            raise ValueError('Некорректные параметры переноса пометок.')
        incoming = payload.get('document')
        fields = payload.get('fields', ['favorite', 'tags'])
        mode = payload.get('note_mode', 'keep')
        with self.history.lock, self.annotations.lock:
            original = self._annotations_document()
            updated, counts, edits = annotation_transfer.plan_import(
                original['entries'], incoming, fields=fields, note_mode=mode)
            # Bind every field in both documents, including skipped records.
            plan = json.dumps(['import-marks-v1', original, incoming, fields, mode],
                              ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
            token = hmac.digest(self._annotation_key, plan, 'sha256').hex()
            if not apply:
                return dict(counts=counts, preview_token=token)
            supplied = payload.get('preview_token')
            if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(token, supplied):
                raise AnnotationChanged('Пометки или параметры изменились. Повторите предпросмотр.')
            if not edits:
                return dict(counts=counts, history=None)
            log = self._history_document()
            undo = dict(kind='annotations', op='import', edits=edits)
            history = self._write_annotation_edit(original, updated, log, undo, len(edits))
            return dict(counts=counts, history=history)

    def results_marks(self, payload, *, apply=False):
        """Preview or confirm one field edit against the current Results selection."""
        if not isinstance(payload, dict):
            raise ValueError(_INVALID_MARKS)
        op, scope = payload.get('op'), payload.get('scope')
        keys = {'op', 'scope', 'scope_digest', 'query'}
        if scope == 'selected':
            keys.add('proxies')
        if op in ('tag', 'untag'):
            keys.add('tag')
        elif op == 'note':
            keys.update(('note', 'note_mode'))
        elif op not in ('favorite', 'unfavorite'):
            raise ValueError(_INVALID_MARKS)
        if apply:
            keys.add('preview_token')
        if (payload.keys() != keys or not isinstance(scope, str) or scope not in BULK_SCOPES
                or not isinstance(payload['query'], dict)
                or not isinstance(payload['scope_digest'], str) or not payload['scope_digest'].strip()
                or (scope == 'selected' and not isinstance(payload['proxies'], list))
                or (apply and not isinstance(payload['preview_token'], str))):
            raise ValueError(_INVALID_MARKS)

        # Same order as a single-row edit. Resolve the selection again on
        # apply, including annotation filters, before signing its current values.
        with self.history.lock, self.annotations.lock:
            proxies = mark_scope.resolve(self, payload)
            if payload['query'].get('network_type'):
                plan = self.result_plan(self.query_of(payload['query']))
                if (plan['digest'] != payload['scope_digest']
                        or (scope == 'selected' and any(plan['network_lookup'](p) != plan['network_type']
                                                        for p in proxies))):
                    raise mark_scope.ScopeChanged()
            original = self._annotations_document()
            counts, token, updated, undo = bulk_marks.plan(self, payload, proxies, original['entries'], apply=apply)
            if not apply:
                return dict(counts=counts, preview_token=token)
            supplied = payload['preview_token']
            if not supplied.isascii() or not hmac.compare_digest(token, supplied):
                raise AnnotationChanged(_MARKS_CHANGED)
            history = None
            if counts['changed']:
                history = self._write_annotation_edit(original, updated, self._history_document(),
                                                      undo, counts['changed'])
            return dict(counts=counts, history=history)

    def _history_document(self):
        """A missing file is empty. Never replace a history that failed to load."""
        try:
            log = json.loads(self.history.path.read_text(encoding='utf-8'))
            if (not isinstance(log, dict) or not isinstance(log.get('entries'), list)
                    or not all(isinstance(item, dict) for item in log['entries'])):
                raise ValueError
            return log
        except FileNotFoundError:
            return {'entries': []}
        except (ValueError, RecursionError, OSError):
            raise ValueError('Не удалось прочитать историю. Проверьте gui-history.json.') from None

    def public_history(self, limit):
        """Keep private undo payloads, especially large imports, out of idle polls."""
        with self.history.lock:
            try:
                info = self.history.path.stat()
                stamp = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if self._history_cache is None or self._history_cache[0] != stamp:
                    entries = self._history_document()['entries']
                    public = [{k: v for k, v in entry.items() if k != 'undo'}
                              for entry in reversed(entries[-HISTORY_LIMIT:])]
                    self._history_cache = stamp, public
                return copy.deepcopy(self._history_cache[1][:limit])
            except (OSError, ValueError):
                self._history_cache = None
                return []

    def _write_annotation_edit(self, original, entries, log, undo, count):
        """Both locks are held. Roll back the marks if saving the history fails."""
        self.annotations.write(dict(original, entries=entries))
        try:
            if undo is None:
                self.history.write(log)
                return None
            return self.record_history('annotations', f"{undo['op']}: {count}", undo,
                                       count=count, document=log)
        except (OSError, ValueError, TypeError, RecursionError, OverflowError):
            self.annotations.write(original)
            raise

    def edit_annotation(self, payload):
        """Merge only the submitted fields against the latest on-disk entry."""
        proxy, changes, supplied = self._annotation_request(payload)
        unavailable = 'Адрес больше недоступен. Обновите таблицу результатов.'
        with self.history.lock, self.annotations.lock:
            plan = self.result_plan({})
            conn = self.read_connection()
            if conn is None:
                raise AnnotationChanged(unavailable)
            with closing(conn):
                if not self._annotation_visible(conn, plan, proxy):
                    raise AnnotationChanged(unavailable)
                try:
                    row = self._detail_record(conn, plan['profile'], proxy)
                except (TypeError, ValueError):
                    raise AnnotationChanged(unavailable) from None
                if row is None:
                    raise AnnotationChanged(unavailable)
            document = self._annotations_document()
            entries = dict(document['entries'])
            entry = dict(entries.get(proxy) or {})
            current = self._annotation_fields(entry)
            versions = self._annotation_versions(plan, proxy, current)
            if any(not supplied[k].isascii() or not hmac.compare_digest(supplied[k], versions[k])
                   for k in changes):
                raise AnnotationChanged('Пометки или публикация изменились. Откройте карточку заново.')
            changed = {k: v for k, v in changes.items() if current[k] != v}
            history = None
            if changed:
                log = self._history_document()
                before = {k: entry.get(k) for k in changed}
                for key, value in changed.items():
                    if key in ('note', 'tags') and not value:
                        entry.pop(key, None)
                    else:
                        entry[key] = value
                if entry:
                    entries[proxy] = entry
                else:
                    entries.pop(proxy, None)
                undo = dict(kind='annotations', op='edit', proxy=proxy, before=before, after=changed)
                history = self._write_annotation_edit(document, entries, log, undo, 1)
                current.update(changed)
                versions = self._annotation_versions(plan, proxy, current)
            return dict(proxy=proxy, **current, annotation_versions=versions,
                        changed=bool(changed), history=history)

    def _restore_mark_fields(self, state, descriptor):
        """Only tags added or removed by this save participate in its undo."""
        proxy = descriptor.get('proxy')
        before, after = descriptor.get('before'), descriptor.get('after')
        damaged = 'Запись об отмене пометок повреждена.'
        if (not isinstance(proxy, str) or not isinstance(before, dict) or not isinstance(after, dict)
                or before.keys() != after.keys() or not after or after.keys() - {'favorite', 'note', 'tags'}):
            raise ValueError(damaged)
        entry = state.get(proxy, {})
        current = self._annotation_fields(entry)
        restored = dict(entry)
        for key, target in after.items():
            previous = before[key]
            if key == 'tags':
                if (not isinstance(target, list) or (previous is not None and not isinstance(previous, list))
                        or not all(isinstance(t, str) for t in target)
                        or not all(isinstance(t, str) for t in previous or [])):
                    raise ValueError(damaged)
                old, new, tags = set(previous or []), set(target), set(current[key])
                added, removed = new - old, old - new
                conflict = not added <= tags or bool(removed & tags)
                previous = sorted((tags - added) | removed) or None
            else:
                expected = bool if key == 'favorite' else str
                if not isinstance(target, expected) or (previous is not None and not isinstance(previous, expected)):
                    raise ValueError(damaged)
                conflict = current[key] != target
            if conflict:
                raise UndoBlocked('conflict', 'Пометка уже изменилась. Отмените более позднее изменение. '
                                              'Ничего не изменено.')
            if previous is None:
                restored.pop(key, None)
            else:
                restored[key] = previous
        if restored:
            state[proxy] = restored
        else:
            state.pop(proxy, None)

    def set_annotation(self, proxies, op, value=None):
        """Record just the changed field, or membership of one individual tag."""
        field, target = self._annotation_target(op, value)
        tag = str(value) if field == 'tags' else None
        before = {}
        with self.annotations.lock:
            document = self._annotations_document()
            state = document['entries']
            for proxy in proxies:
                entry = state.get(proxy, {})
                previous = self._annotation_value(entry, field, tag)
                # Missing favorite/note fields already mean false/empty.
                if previous == target or (not previous and not target):
                    continue
                before[proxy] = previous
                self._put_annotation(entry, field, tag, target)
                state[proxy] = entry
            if not before:
                return 0, None
            self.annotations.write(document)
        return len(before), dict(kind='annotations', op=op, value=tag if tag is not None else target, before=before)

    @staticmethod
    def _annotation_target(op, value):
        if op in ('tag', 'untag'):
            return 'tags', op == 'tag'
        if op == 'note':
            return 'note', str(value or '')[:2000]
        if op in ('favorite', 'unfavorite'):
            return 'favorite', op == 'favorite'
        if op in ('exclude', 'include'):
            return 'excluded', True if op == 'exclude' else None
        raise ValueError('Неизвестная операция с метками.')

    @staticmethod
    def _annotation_value(entry, field, tag):
        return tag in entry.get('tags', []) if field == 'tags' else entry.get(field)

    @staticmethod
    def _put_annotation(entry, field, tag, value):
        if field == 'tags':
            tags = set(entry.get('tags', []))
            if value:
                tags.add(tag)
            else:
                tags.discard(tag)
            value = sorted(tags) or None
        if value is None:
            entry.pop(field, None)
        else:
            entry[field] = value

    def _restored_annotations(self, original, descriptor, summary):
        """Return a write candidate and affected addresses, never mutate the original."""
        state = dict(original['entries'])
        op = descriptor.get('op')
        if op in ('edit', 'import'):
            edits = [descriptor] if op == 'edit' else descriptor.get('edits')
            if not isinstance(edits, list) or not edits or not all(isinstance(edit, dict) for edit in edits):
                raise ValueError('Запись об отмене пометок повреждена.')
            for edit in edits:
                self._restore_mark_fields(state, edit)
            return state, {edit['proxy'] for edit in edits}
        before = descriptor.get('before')
        if not isinstance(before, dict):
            raise ValueError('Запись об отмене пометок повреждена.')
        if op is None:
            # Older history saved the entire previous entry, but not the new
            # note or tag. Only flag operations have an unambiguous target.
            op = str(summary).partition(':')[0]
            if op not in ('favorite', 'unfavorite', 'exclude', 'include') or not all(
                    isinstance(item, dict) for item in before.values()):
                raise UndoBlocked('legacy', 'В старой записи недостаточно данных для безопасной отмены. '
                                            'Измените пометку вручную.')
            field, _ = self._annotation_target(op, None)
            before = {proxy: item.get(field) for proxy, item in before.items()}
        value = descriptor.get('value')
        field, target = self._annotation_target(op, value)
        tag = value if field == 'tags' else None
        previous_type = str if field == 'note' else bool
        if ((field in ('tags', 'note') and not isinstance(value, str))
                or any(old is not None and not isinstance(old, previous_type) for old in before.values())):
            raise ValueError('Запись об отмене пометок повреждена.')
        for proxy, previous in before.items():
            entry = dict(state.get(proxy, {}))
            if self._annotation_value(entry, field, tag) != target:
                raise UndoBlocked('conflict', 'Пометка уже изменилась. Отмените более позднее изменение '
                                              'или исправьте пометку вручную. Ничего не изменено.')
            self._put_annotation(entry, field, tag, previous)
            if entry:
                state[proxy] = entry
            else:
                state.pop(proxy, None)
        return state, before.keys()

    def annotation_undo(self, descriptor, *, summary=''):
        with self.annotations.lock:
            original = self._annotations_document()
            state, affected = self._restored_annotations(original, descriptor, summary)
            if affected:
                self.annotations.write(dict(original, entries=state))
        return len(affected)

    def record_history(self, kind, summary, undo=None, *, document=None, **extra):
        with self.history.lock:
            if document is None:
                document = self.history.read()
            entries = [item for item in (document.get('entries') or []) if isinstance(item, dict)]
            entry = dict(id=secrets.token_hex(6), at=time.time(), kind=kind, summary=summary,
                         recoverable=bool(undo), undo=undo, **extra)
            entries.append(entry)
            self.history.write(dict(document, entries=entries[-HISTORY_LIMIT:]))
        if kind == 'annotations':
            return {key: item for key, item in entry.items() if key != 'undo'}
        return entry

    @staticmethod
    def _undo_counts():
        return dict(addresses=0, favorites_added=0, favorites_removed=0,
                    tags_added=0, tags_removed=0, notes_restored=0, notes_cleared=0,
                    exclusions_added=0, exclusions_removed=0, denylist_removed=0)

    def _annotation_undo_counts(self, original, restored, affected):
        counts = self._undo_counts()
        for proxy in affected:
            old, new = original.get(proxy, {}), restored.get(proxy, {})
            changed = False
            for key, prefix in (('favorite', 'favorites'), ('excluded', 'exclusions')):
                if bool(old.get(key)) != bool(new.get(key)):
                    counts[prefix + ('_added' if new.get(key) else '_removed')] += 1
                    changed = True
            old_tags, new_tags = set(old.get('tags', [])), set(new.get('tags', []))
            if old_tags != new_tags:
                counts['tags_added'] += len(new_tags - old_tags)
                counts['tags_removed'] += len(old_tags - new_tags)
                changed = True
            if old.get('note', '') != new.get('note', ''):
                counts['notes_restored' if new.get('note') else 'notes_cleared'] += 1
                changed = True
            if changed:
                counts['addresses'] += 1
        return counts

    def _restored_denylist(self, descriptor):
        # settings() can migrate a legacy document. A preview must only read.
        current, side = self._settings_import_state()
        removed = descriptor.get('removed')
        if not isinstance(removed, list) or not all(isinstance(item, str) for item in removed):
            raise ValueError('Запись об отмене повреждена.')
        lines = current.get('denylist', '').splitlines()
        rules = [line.strip() for line in lines if line.strip()]
        # A separate edit to the file used by the worker must not be
        # overwritten by the copy in the GUI settings, even for old clients.
        if rules != [line.strip() for line in (side or '').splitlines() if line.strip()]:
            raise UndoBlocked('conflict', 'Содержимое списков исключений не совпадает.')
        present = set(removed).intersection(rules)
        kept = [line for line in lines if line.strip() and line.strip() not in present]
        return (current, side), dict(current, denylist='\n'.join(kept)), len(present)

    def undo_history(self, payload, *, preview=False):
        """Preview and confirmation recompute the same edit under the same locks."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        target = payload.get('id')
        confirmed = 'preview_token' in payload
        valid_id = isinstance(target, str) and bool(target.strip())
        changed = 'Запись или данные изменились. Повторите предпросмотр отмены.'
        if preview and (not valid_id or set(payload) != {'id'}):
            raise ValueError('Укажите идентификатор операции.')
        if confirmed and not valid_id:
            raise AnnotationChanged(changed)

        # state() takes mutex before reading history. Keep the same order here.
        with self.mutex, self.history.lock, self.annotations.lock:
            try:
                log = self._history_document()
                entries = reversed(log['entries'])
                if target:
                    found = next((item for item in entries if item.get('id') == target), None)
                else:
                    found = next((item for item in entries if item.get('recoverable') and not item.get('undone')), None)
                if found and found.get('undone'):
                    raise UndoBlocked('undone', 'Эта операция уже отменена.')
                if not found or not found.get('recoverable'):
                    raise ValueError('Нет операции, которую можно отменить.')
                descriptor = found.get('undo')
                if not isinstance(descriptor, dict):
                    raise ValueError('Запись об отмене повреждена.')
                kind = descriptor.get('kind')
                if kind == 'annotations':
                    source = self._annotations_document()
                    restored, affected = self._restored_annotations(source, descriptor, found.get('summary'))
                    if preview or confirmed:
                        counts = self._annotation_undo_counts(source['entries'], restored, affected)
                elif kind == 'denylist':
                    source, restored, removed = self._restored_denylist(descriptor)
                    counts = self._undo_counts()
                    counts['addresses'] = counts['denylist_removed'] = removed
                else:
                    raise ValueError('Эту операцию нельзя отменить автоматически.')

                if preview or confirmed:
                    if not counts['addresses']:
                        raise UndoBlocked('conflict', 'Нет изменений для отмены.')
                    # The history entry includes its id and private descriptor.
                    # Bind the original document, not only the aggregate counts.
                    raw = json.dumps(['history-undo-v1', found, source], sort_keys=True,
                                     ensure_ascii=False, separators=(',', ':')).encode()
                    token = hmac.digest(self._annotation_key, raw, 'sha256').hex()
                    if preview:
                        return dict(id=target, allowed=True, reason='ready', counts=counts, preview_token=token)
                    supplied = payload['preview_token']
                    if (not isinstance(supplied, str) or not supplied.isascii()
                            or not hmac.compare_digest(token, supplied)):
                        raise AnnotationChanged(changed)
            except (ValueError, TypeError, KeyError, AttributeError, OSError, RecursionError, OverflowError) as exc:
                if preview:
                    reason = exc.reason if isinstance(exc, UndoBlocked) else 'unavailable'
                    return dict(id=target, allowed=False, reason=reason,
                                counts=self._undo_counts(), preview_token=None)
                if confirmed:
                    raise AnnotationChanged(changed) from None
                raise

            previous = found.copy()
            found.update(undone=True, undone_at=time.time())
            if kind == 'annotations':
                self._write_annotation_edit(source, restored, log, None, len(affected))
            elif removed:
                candidate = self._prepare_settings(restored)
                with _settings_lock(self.data):
                    if self._settings_import_state() != source:
                        raise AnnotationChanged(changed)
                    # Do not change the live rules if the history cannot be
                    # saved. A failed settings commit restores its side file.
                    self.history.write(log)
                    try:
                        _write_imported_settings(self.data, candidate, True, source[1])
                    except (OSError, ValueError):
                        found.clear()
                        found.update(previous)
                        self.history.write(log)
                        raise
            else:
                self.history.write(log)
            return dict(undone=found['id'], summary=found.get('summary'), kind=found.get('kind'))

    def saved_views(self):
        document = self.views.read()
        views = [item for item in (document.get('views') or []) if isinstance(item, dict)]
        return [dict(item, id=str(item.get('id') or '')) for item in views if item.get('id')]

    def _views_document(self, *, strict=False):
        # A read error must never turn a merge into a replacement of the whole file.
        def unique_object(pairs):
            obj = dict(pairs)
            if len(obj) != len(pairs):
                raise ValueError(INVALID_VIEWS_FILE)
            return obj

        def finite_number(text):
            number = float(text)
            if not math.isfinite(number):
                raise ValueError(INVALID_VIEWS_FILE)
            return number

        try:
            # The manager cannot safely edit an id if the decoder silently
            # discards one of two identically named fields.
            options = (dict(object_pairs_hook=unique_object, parse_constant=finite_number,
                            parse_float=finite_number) if strict else {})
            document = json.loads(self.views.path.read_text(encoding='utf-8'), **options)
        except FileNotFoundError:
            return {'views': []}
        except (ValueError, RecursionError):
            raise ValueError(INVALID_VIEWS_FILE) from None
        if (not isinstance(document, dict) or not isinstance(document.get('views'), list)
                or any(not isinstance(item, dict) or not item.get('id') for item in document['views'])):
            raise ValueError(INVALID_VIEWS_FILE)
        return document

    def _portable_view(self, item, *, stored=False):
        """Project legacy query-string values onto the same filters the table restores."""
        if not isinstance(item, dict) or (not stored and set(item) != {'name', 'query', 'columns'}):
            raise ValueError(INVALID_VIEWS_FILE)
        name = item.get('name')
        raw = item.get('query', {})
        columns = item.get('columns')
        if stored and (columns is None or isinstance(columns, list)):
            columns = list(dict.fromkeys(key for key in columns or [] if key in ALL_COLUMNS)) or list(COMPACT_COLUMNS)
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not isinstance(raw, dict)
                or not isinstance(columns, list) or not columns or any(key not in ALL_COLUMNS for key in columns)
                or len(set(columns)) != len(columns)):
            raise ValueError(INVALID_VIEWS_FILE)
        query = {}
        for key, value in raw.items():
            if stored:
                if key not in VIEW_FILTERS:
                    continue
                if isinstance(value, list):
                    value = value[0] if value else None
                if value is None:
                    continue
                if type(value) in (int, float, bool) and key not in ('min_success', 'max_latency'):
                    value = str(value)
            if key not in VIEW_FILTERS or not (isinstance(value, str) or
                    (key in ('min_success', 'max_latency') and type(value) in (int, float))):
                raise ValueError(INVALID_VIEWS_FILE)
            query[key] = value
        if (query.get('filter_chip', 'all') not in ('all', 'fast', 'elite', 'socks5', *http_outcomes.QUICK_FILTERS[1:])
                or len(query.get('country', '')) > 1000
                or not re.fullmatch(r'(?:[A-Za-z0-9][A-Za-z0-9._:-]{0,127})?', query.get('collection', ''))):
            raise ValueError(INVALID_VIEWS_FILE)
        try:
            self.parse_results_query(self.query_of(query))
            json.dumps([name, query], ensure_ascii=False, allow_nan=False).encode()
        except (ValueError, OverflowError):
            raise ValueError(INVALID_VIEWS_FILE) from None
        return dict(name=name.strip(), query=query, columns=columns)

    def _check_view_credentials(self, views):
        from . import diagnostics

        for view in views:
            for value in (view['name'], view['query'].get('q', ''), view['query'].get('collection', ''),
                          view['query'].get('tag', '')):
                if (apikeys.redact(value) != value or diagnostics.redact_value('?' + value) != '?' + value
                        or ('@' in value and ':' in value.partition('@')[0])
                        or self.token in value or self.gateway_token in value):
                    raise ValueError('Проверьте названия и фильтры представлений на наличие учётных данных.')

    def _checked_view_id(self, identifier):
        # An unavailable view still exposes its id as the handle for deletion.
        if not isinstance(identifier, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', identifier):
            raise ValueError(INVALID_VIEWS_FILE)
        self._check_view_credentials([dict(name=identifier, query={})])
        return identifier

    def _managed_view_data(self, item, *, stored=False):
        """Validate a new view strictly, or safely project a legacy entry."""
        name, raw = item.get('name'), item.get('query', {})
        if not isinstance(name, str) or not name.isprintable() or not isinstance(raw, dict):
            raise ValueError(INVALID_VIEWS_FILE)
        if raw.get('note_q') or (not stored and 'note_q' in raw):
            raise ViewManagementError('unsafe_view')
        view = self._portable_view(item, stored=True) if stored else item
        try:
            self._check_view_credentials([view])
        except ValueError:
            raise ViewManagementError('unsafe_view') from None
        if not stored:
            view = self._portable_view(item)
        query = view['query']
        if (len(query.get('q', '')) > 100 or
                any(isinstance(v, str) and not v.isprintable() for v in query.values())):
            raise ValueError(INVALID_VIEWS_FILE)
        return view

    def _managed_view(self, item):
        # Include every stored field, even those omitted from the safe projection.
        data = json.dumps(item, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        revision = hmac.digest(self._view_key, data, 'sha256').hex()
        try:
            view = self._managed_view_data(item, stored=True)
        except (ValueError, TypeError, OverflowError):
            return dict(id=item['id'], revision=revision, unavailable=True)
        return dict(view, id=item['id'], revision=revision)

    def _view_positions(self, views):
        positions = {self._checked_view_id(item['id']): i for i, item in enumerate(views)}
        if len(positions) != len(views):
            raise ValueError(INVALID_VIEWS_FILE)
        return positions

    def _view_at_revision(self, views, positions, reference):
        identifier = self._checked_view_id(reference['id'])
        supplied = reference['revision']
        if not isinstance(supplied, str) or not supplied.strip():
            raise ValueError(INVALID_VIEWS_FILE)
        index = positions.get(identifier)
        if index is None:
            raise ViewManagementError('view_changed')
        projected = self._managed_view(views[index])
        if not supplied.isascii() or not hmac.compare_digest(supplied, projected['revision']):
            raise ViewManagementError('view_changed')
        return index, projected

    def manage_views(self, payload=_MISSING):
        """Serialize read/check/write, but scope each revision to one entry."""
        with self.views.lock:
            document = self._views_document(strict=True)
            views = document['views']
            positions = self._view_positions(views)
            if payload is _MISSING:
                return dict(views=[self._managed_view(item) for item in views])

            fields = {
                'create': {'op', 'name', 'query', 'columns'},
                'rename': {'op', 'id', 'revision', 'name'},
                'duplicate': {'op', 'id', 'revision', 'name'},
                'update': {'op', 'id', 'revision', 'query', 'columns'},
                'delete': {'op', 'id', 'revision'},
            }
            op = payload.get('op') if isinstance(payload, dict) else None
            if not isinstance(op, str) or payload.keys() != fields.get(op):
                raise ValueError(INVALID_VIEWS_FILE)
            if op != 'create':
                index, projected = self._view_at_revision(views, positions, payload)
                original = views[index]
                if op == 'delete':
                    views.pop(index)
                    self.views.write(document)
                    return dict(removed=projected['id'])
                if projected.get('unavailable'):
                    raise ViewManagementError('unsafe_view')

            source = projected if op in ('duplicate', 'rename') else payload
            name = projected['name'] if op == 'update' else payload['name']
            checked = self._managed_view_data(dict(name=name, query=source['query'], columns=source['columns']))
            if op != 'update':
                folded = checked['name'].casefold()
                for item in views:
                    if op == 'rename' and item is original:
                        continue
                    existing = item.get('name')
                    if isinstance(existing, str) and existing.strip().casefold() == folded:
                        raise ViewManagementError('name_conflict')
            if op in ('create', 'duplicate'):
                identifier = secrets.token_hex(8)
                while identifier in positions:
                    identifier = secrets.token_hex(8)
                saved = dict(checked, id=identifier, created_at=time.time())
                views.append(saved)
            elif op == 'rename':
                saved = views[index] = dict(original, name=checked['name'])
            else:
                saved = views[index] = dict(original, query=checked['query'], columns=checked['columns'])
            result = self._managed_view(saved)
            self.views.write(document)
            return dict(view=result)

    def _comparison_filters(self, payload):
        if (not isinstance(payload, dict) or payload.keys() != {'left', 'right'}
                or any(not isinstance(ref, dict) or ref.keys() != {'id', 'revision'}
                       for ref in payload.values())
                or payload['left']['id'] == payload['right']['id']):
            raise ValueError(INVALID_VIEWS_FILE)
        filters = []
        with self.views.lock:
            views = self._views_document(strict=True)['views']
            positions = self._view_positions(views)
            for side in ('left', 'right'):
                _, view = self._view_at_revision(views, positions, payload[side])
                if view.get('unavailable'):
                    raise ViewManagementError('unsafe_view')
                plan = self.parse_results_query(self.query_of(view['query']))
                # Sorting, columns and paging cannot affect membership or metrics.
                for key in ('sort', 'order', 'offset', 'limit'):
                    plan.pop(key)
                filters.append(plan)
        return filters

    def _comparison_exclusions(self, conn):
        """Mirror the table's exclusions without importing a sidecar on a read."""
        excluded = set()
        if schema.columns(conn, 'candidate_scope_exclusion'):
            excluded.update(row[0] for row in conn.execute(
                'SELECT proxy FROM candidate_scope_exclusion WHERE scope_digest=?', (schema.DEFAULT_SCOPE,)))
        if not self._scope_sidecar_imported:
            legacy = self.scope_exclusions_doc.read().get('exclusions') or []
            excluded.update(str(item['proxy']).strip() for item in legacy[:SCOPE_EXCLUSION_LIMIT]
                            if isinstance(item, dict) and item.get('proxy'))
        return excluded

    @staticmethod
    def _view_metrics(matches, addresses, side):
        """One bit per side in a shared address index. Keep only latency samples."""
        stats = dict(rows=0, addresses=0, fresh=0, stale=0, failed=0, rejected=0, unknown=0)
        values = []
        for row, _, bucket in matches:
            stats['rows'] += 1
            stats[bucket] += 1
            proxy = row.get('proxy')
            seen = addresses.get(proxy, 0)
            if proxy and not (seen & side):
                stats['addresses'] += 1
                addresses[proxy] = seen | side
            latency = row.get('latency_ms')
            if type(latency) in (float, int) and 0 <= latency <= sys.float_info.max:
                values.append(latency)
        n = len(values)
        median = p95 = None
        if n:
            values.sort()
            lo, hi = values[(n - 1) // 2], values[n // 2]
            # Use the ordinary midpoint without overflowing on two large
            # but individually finite measurements.
            if n % 2:
                median = hi
            else:
                median = (lo + hi) / 2 if hi <= sys.float_info.max / 2 else lo / 2 + hi / 2
            p95 = values[(95 * n - 1) // 100]
        return dict(stats, latency_samples=n, median_ms=median, p95_ms=p95)

    def _analysis_reader(self, conn, profile, now, *, hosting):
        """Pin the table's local inputs. Only a page needs the table's sort order."""
        cfg = self.profile_config(conn, profile, required=True)
        excluded = self._comparison_exclusions(conn)
        denylist = core.load_local_denylist(self.data)
        if denylist.error:
            raise ViewManagementError('snapshot_unavailable')
        country_of = self._result_country_lookup()
        provider = self.provider_resolver() if hosting else None

        def matches(plan, *, ordered=False, detail_tokens=False):
            policy = self.result_policy(plan, cfg, denylist=denylist if denylist.rules else None, country_of=country_of)
            if policy.exclude_hosting:
                policy = dataclasses.replace(policy, hosting_of=lambda proxy: core.is_hosting(proxy, provider))
            return self._result_matches(conn, plan, policy, None, now=now, excluded=excluded, ordered=ordered,
                                        detail_tokens=detail_tokens)

        return cfg, matches

    def _table_controls(self, raw):
        """Only table filters, never paging, auxiliary projections or UI state."""
        allowed = VIEW_FILTERS - {'filter_chip'} | {'note_q'}
        if (not isinstance(raw, dict) or raw.keys() - allowed
                or any(not isinstance(value, str) and not
                       (key in ('min_success', 'max_latency') and type(value) in (float, int))
                       for key, value in raw.items())):
            raise ValueError('Некорректные условия выборки.')
        return self.query_of(raw)

    def results_target_health(self, payload):
        """Summarize saved target samples, pinned to the tab the user opened."""
        if (not isinstance(payload, dict) or payload.keys() - {'thresholds'} != {'query', 'scope_digest', 'mode'}
                or type(payload.get('thresholds', False)) is not bool):
            raise ValueError('Некорректные параметры диагностики.')
        return self._target_diagnostics(payload)

    def results_target_issues(self, payload):
        """One page of saved measurements behind a service's issue counts."""
        return self._target_diagnostics(payload, target_health.issue_query(payload))

    def _target_diagnostics(self, payload, issues=None):
        if (payload['mode'] not in ('all', 'view')
                or not isinstance(payload['scope_digest'], str) or not payload['scope_digest'].strip()):
            raise ValueError('Некорректные параметры диагностики.')
        query = self._table_controls(payload['query'])
        self.parse_results_query(query)
        now = time.time()
        try:
            conn = self.read_connection()
            if conn is None:
                raise ViewManagementError('snapshot_unavailable')
            with closing(conn):
                plan = self.result_plan(query, now=now, conn=conn)
                if not plan['profile'] or not plan['available']:
                    raise ViewManagementError('snapshot_unavailable')
                if payload['scope_digest'] != plan['digest']:
                    raise ViewManagementError('scope_changed')
                if payload['mode'] == 'all':
                    plan['view'] = 'all'
                cfg, matches = self._analysis_reader(conn, plan['profile'], now, hosting=plan['hide_hosting'])
                if not target_health.checks_transfer(cfg):
                    raise ViewManagementError('no_transfer')
                targets = cfg.get('targets')
                if (not isinstance(targets, list) or not targets
                        or any(not isinstance(t, dict) or not isinstance(t.get('url'), str)
                               or not t['url'].strip() for t in targets)):
                    raise ViewManagementError('snapshot_unavailable')
                if issues is not None:
                    if issues['target'] >= len(targets):
                        raise target_health.InvalidIssueQuery
                    return self._target_issue_page(conn, plan, cfg, matches(plan, detail_tokens=True),
                                                   payload['mode'], **issues)
                return target_health.summarize(
                    matches(plan), len(targets), payload['mode'], attempts=cfg.get('attempts'),
                    minimum=plan['min_success'] if payload.get('thresholds') else None)
        except (ViewManagementError, target_health.InvalidIssueQuery):
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            raise ViewManagementError('snapshot_unavailable') from None

    def _target_issue_page(self, conn, plan, cfg, matches, mode, *, target, kind, reason, offset, limit):
        import heapq

        total = 0
        size = len(cfg['targets'])

        def candidates():
            nonlocal total
            for row, _, _ in matches:
                item = target_health.issue(row, size, target, kind, reason)
                if item is not None:
                    total += 1
                    item[_DETAIL_ROW] = row[_DETAIL_ROW]
                    yield item

        def rank(item):
            revision = item['access_revision']
            return item['proxy'], revision is None, revision

        # A measurement contributes at most one hit for this service. As for
        # recommendation pages, bound a deep page from the nearer end. The
        # scan index preserves ties when reversing the suffix back to ascending.
        stop = offset + limit
        suffix = conn.execute('SELECT COUNT(*) FROM results').fetchone()[0] - offset if offset else stop
        if suffix < stop:
            tail = heapq.nlargest(max(1, suffix), enumerate(candidates()),
                                  key=lambda pair: (rank(pair[1]), pair[0]))
            rows = [item for _, item in reversed(tail[max(0, total-stop):max(0, total-offset)])]
        else:
            rows = heapq.nsmallest(stop, candidates(), key=rank)[offset:]
        self._finish_detail_page(conn, plan, cfg, rows, tokens=True, samples=False)
        return dict(mode=mode, target=target, kind=kind, reason=reason, offset=offset, limit=limit,
                    total=total, rows=rows)

    def compare_views(self, payload):
        left, right = self._comparison_filters(payload)
        now = time.time()
        try:
            base = self.result_plan({}, now=now)
            if not base['profile'] or not base['available']:
                raise ViewManagementError('snapshot_unavailable')
            conn = self.read_connection()
            if conn is None:
                raise ViewManagementError('snapshot_unavailable')
            with closing(conn):
                _, matches = self._analysis_reader(conn, base['profile'], now,
                                                   hosting=left['hide_hosting'] or right['hide_hosting'])
                for collection in {left['collection'], right['collection']} - {''}:
                    if self.collection_row(conn, collection) is None:
                        raise ViewManagementError('collection_missing')
                entries = None
                if any(p['mark'] or p['tag'] or p['note_q'] for p in (left, right)):
                    entries = self._annotation_snapshot()[0]
                if (left['network_type'] or right['network_type']) and 'network_lookup' not in base:
                    base.update(self._network_snapshot())
                if left['stable_only'] or right['stable_only']:
                    self._prepare_stability(base, conn, now)
                addresses = {}

                def measure(filters, side):
                    plan = dict(filters, profile=base['profile'], visible=base['visible'], status=base['status'])
                    if filters['network_type']:
                        plan['network_lookup'] = base['network_lookup']
                    if filters['stable_only']:
                        plan.update(stable_members=base['stable_members'], stable_status=base['stable_status'])
                    if filters['mark'] or filters['tag'] or filters['note_q']:
                        plan['annotation_entries'] = entries
                    return self._view_metrics(matches(plan), addresses, side)

                a = measure(left, 1)
                b = a if left == right else measure(right, 2)
        except ViewManagementError:
            raise
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            raise ViewManagementError('snapshot_unavailable') from None
        union = len(addresses)
        shared = a['addresses'] + b['addresses'] - union
        return dict(as_of=now, published=base['published'], left=a, right=b,
                    overlap=dict(left_only=union - b['addresses'], shared=shared,
                                 right_only=union - a['addresses'], union=union))

    def export_views(self):
        views = [self._portable_view(item, stored=True) for item in self._views_document()['views']]
        self._check_view_credentials(views)
        return dict(kind=VIEWS_KIND, version=1, views=views)

    def views_import(self, payload, *, apply=False):
        incoming = payload.get('document') if isinstance(payload, dict) else None
        if (not isinstance(incoming, dict) or set(incoming) != {'kind', 'version', 'views'}
                or incoming['kind'] != VIEWS_KIND or type(incoming['version']) is not int
                or incoming['version'] != 1 or not isinstance(incoming['views'], list)):
            raise ValueError(INVALID_VIEWS_FILE)
        requested = [self._portable_view(item) for item in incoming['views']]
        names = {item['name'] for item in requested}
        if len(names) != len(requested):
            raise ValueError(INVALID_VIEWS_FILE)
        self._check_view_credentials(requested)

        with self.views.lock:
            document = self._views_document()
            state = json.dumps([VIEWS_KIND, document, requested], sort_keys=True, separators=(',', ':'))
            token = hmac.digest(self.settings_import_key, state.encode(), 'sha256').hex()
            if apply:
                expected = payload.get('preview_token')
                if not isinstance(expected, str) or not expected.isascii() or not hmac.compare_digest(expected, token):
                    raise ViewsImportChanged()

            existing = [self._portable_view(item, stored=True) for item in document['views']]
            entries, additions = _view_plan(existing, requested, names)
            skipped = [entry['final_name'] for entry in entries if entry['action'] == 'skip']
            result = dict(added=[item['name'] for item in additions], skipped=skipped)
            if not apply:
                return dict(result, entries=entries, preview_token=token)
            if additions:
                document['views'].extend(dict(item, id=secrets.token_hex(8), created_at=time.time())
                                         for item in additions)
                self.views.write(document)
            return result

    def store_view(self, payload):
        name = str((payload or {}).get('name') or '').strip()[:80]
        if not name:
            raise ValueError('Дайте представлению название.')
        query = (payload or {}).get('query') or {}
        if not isinstance(query, dict):
            raise ValueError('Некорректные условия представления.')
        if query.get('note_q'):
            raise ValueError('Поиск по тексту заметки действует только в этом окне.')
        try:
            self.parse_results_query(self.query_of(query))
        except ValueError:
            raise ValueError('Некорректные условия представления.') from None
        columns = [str(name) for name in ((payload or {}).get('columns') or []) if str(name) in ALL_COLUMNS]
        view = dict(id=secrets.token_hex(4), name=name, query=query, columns=columns or list(COMPACT_COLUMNS),
                    created_at=time.time())
        with self.views.lock:
            document = self._views_document()
            views = [item for item in document['views'] if item.get('name') != name] + [view]
            self.views.write(dict(document, views=views))
        return view

    def delete_view(self, payload):
        target = str((payload or {}).get('id') or '')
        with self.views.lock:
            document = self._views_document()
            views = document['views']
            remaining = [item for item in views if str(item.get('id')) != target]
            if len(remaining) == len(views):
                raise ValueError('Представление не найдено.')
            self.views.write(dict(document, views=remaining))
        return dict(removed=target)

    # -- bulk scope -------------------------------------------------------

    def _action_rows(self, payload):
        """Resolve only signed measurements in the current filtered view."""
        changed = 'Область изменилась: обновите таблицу и повторите действие.'
        values, scope, query = payload.get('proxies'), payload.get('scope'), payload.get('query')
        batch = 'detail_tokens' in payload
        if (scope not in BULK_SCOPES or not isinstance(query, dict) or not isinstance(values, list)
                or not values or (batch and (payload['op'] != 'recheck' or 'detail_token' in payload))
                or (not batch and (scope != 'selected' or len(values) != 1))):
            raise ValueError(changed)
        if len(values) > PAGE_SIZE:
            raise ValueError(tr(f'Не более {PAGE_SIZE} адресов за одну перепроверку.',
                                f'Re-check up to {PAGE_SIZE} addresses at a time.'))
        tokens = payload['detail_tokens'] if batch else [payload.get('detail_token')]
        if (not isinstance(tokens, list) or len(tokens) != len(values)
                or any(not isinstance(t, str) or not re.fullmatch('[0-9a-f]{64}', t) for t in tokens)):
            raise ValueError(changed)
        normalize = core.normalize_custom if payload['op'] == 'copy' else core.normalize
        if any(not isinstance(p, str) or normalize(p) != p for p in values):
            raise ValueError('Нужен публичный IP-адрес, порт и протокол без логина или пароля.')
        selected = dict(zip(values, tokens))
        plan = self.result_plan(self.query_of(query))
        if len(selected) != len(values) or not plan['profile'] or plan['digest'] != payload.get('scope_digest'):
            raise ValueError(changed)
        offset, limit = plan['offset'], plan['limit']
        if batch and scope == 'selected':
            # Explicit selections can span pages. Never widen publication
            # visibility or fetch an unbounded page just to verify 50 rows.
            if plan['visible'] is not None and not selected.keys() <= plan['visible']:
                raise ValueError(changed)
            plan = dict(plan, visible=frozenset(selected))
            offset, limit = 0, PAGE_SIZE_MAX
        elif scope == 'all_matching':
            offset, limit = 0, PAGE_SIZE
        page, total, _, cfg = self.scoped_rows(plan, offset=offset, limit=limit, detail_tokens=True)
        rows = {r['proxy']: r for r in page if r['proxy'] in selected
                and hmac.compare_digest(r['detail_token'], selected[r['proxy']])}
        if (rows.keys() != selected.keys() or (scope != 'selected' and len(page) != len(rows))
                or (scope == 'all_matching' and len(rows) != total)):
            raise ValueError(changed)
        return plan, rows, cfg

    def _recheck_rows(self, plan, rows, cfg, scope, *, pending=None):
        """Run one bounded, frozen queue immediately without publishing an export."""
        from . import jobrunner, jobs
        changed = 'Область изменилась: обновите таблицу и повторите действие.'
        first = next(iter(rows.values()))
        collection, revision, profile = first.get('collection_id'), first.get('profile_revision'), plan['profile']
        if (not collection or profile == 'unprofiled' or plan['collection'] not in ('', collection)
                or plan['measured_collection'] not in ('', collection)
                or any(row.get('collection_id') != collection or row.get('profile_revision') != revision
                       or row.get('profile_id') != profile or row.get('access_id') != core.PUBLIC_ACCESS_ID
                       or row.get('access_revision') != 1 or row.get('access_ref')
                       or row.get('credentials_state') == 'reference' or row.get('network_id') != core.snapshot_network(cfg)
                       for row in rows.values())):
            raise ValueError(changed)
        # A standalone refresh must not launch direct judge or DNSBL calls or
        # replace a service-specific verdict with an unrelated HTTP verdict.
        if (not cfg.get('targets') or cfg.get('anonymity') or cfg.get('capabilities')
                or cfg.get('mode') not in (None, 'services')
                or not all(isinstance(item, dict) and item.get('url') for item in cfg['targets'])
                or (cfg.get('reputation') or {}).get('dnsbl_enabled')):
            raise ValueError(tr('Для этого профиля запустите полную проверку.',
                                'Run a full check for this profile.'))
        with core.Workbench(self.data) as workbench:
            conn, store = workbench.conn, workbench.jobs()

            def unchanged(proxy):
                endpoint = schema.endpoint_id(proxy)
                active = jobrunner.resolve_profile(workbench, profile, active=True)
                return (active == (profile, revision, cfg)
                        and revision == (plan['status'].get('profile_revision') or 1)
                        and conn.execute('SELECT 1 FROM membership m JOIN collections c ON c.id=m.collection_id '
                                         'JOIN endpoints e ON e.id=m.endpoint_id '
                                         'JOIN results r ON r.endpoint_id=e.id AND r.proxy=e.canonical '
                                         'WHERE m.collection_id=? AND m.endpoint_id=? AND e.canonical=? '
                                         'AND c.archived_at IS NULL AND r.profile_id=? AND r.profile_revision=? '
                                         'AND r.access_id=? AND r.access_revision=1',
                                         (collection, endpoint, proxy, profile, revision, core.PUBLIC_ACCESS_ID)).fetchone()
                        and not conn.execute('SELECT 1 FROM results WHERE profile_id=? AND endpoint_id=? '
                                             'AND access_id=? AND (profile_revision>? OR access_revision>1)',
                                             (profile, endpoint, core.PUBLIC_ACCESS_ID, revision)).fetchone()
                        and self._verified_detail_record(conn, plan, cfg, proxy, rows[proxy]['detail_token']))

            if not all(unchanged(proxy) for proxy in rows):
                raise ValueError(changed)
            if store.jobs(state='running', limit=1):
                raise jobs.Busy()
            denylist = core.load_local_denylist(self.data)
            if denylist.error or any(denylist.match(proxy) for proxy in rows):
                raise ValueError(tr('Проверьте локальный denylist.', 'Check the local denylist.'))
            config = dict(cfg)
            args = argparse.Namespace(attempts=cfg['attempts'], timeout=cfg['timeout'], max_bytes=cfg['max_bytes'])
            config['targets'] = core.validate_targets(copy.deepcopy(cfg['targets']), args,
                                                      request_profile=cfg.get('request_profile'))['targets']
            core.probe_plan(config)
            core.validate_speedtest(config.get('speedtest'))
            minimum = jobrunner._saved_min_success(cfg)
            deadline = QUICK_TEST_DEADLINE_S
            settings = self._read_settings()[0]
            workers = min(4, settings['workers'], len(rows))
            job_id = core.submit_scan_job(workbench, conn, 'recheck', profile=profile, profile_revision=revision,
                                          collection_id=collection, candidates=rows,
                                          filters={'interactive_recheck': True},
                                          budgets={'workers': workers, 'max_seconds': deadline, 'rate': settings['rate']})
            state = {}

            def require_current(address, *, writing=False):
                # Another client can edit a profile or remove a member during
                # I/O. Pin the final validation to the engine's write transaction.
                try:
                    if writing and not conn.in_transaction:
                        conn.execute('BEGIN IMMEDIATE')
                    rules = core.load_local_denylist(self.data)
                    valid = ((pending is None or not pending.cancelled)
                             and address in rows and not rules.error and not rules.match(address)
                             and store.job(job_id).state == 'running' and unchanged(address))
                except (jobs.JobError, ValueError, sqlite3.Error, OSError):
                    valid = False
                if not valid:
                    raise core.MeasurementDeferred('E_CONFLICT_REVISION', changed)

            async def probe(address, config, limiter):
                from . import pipeline
                budget = pipeline.CURRENT_REQUEST_BUDGET.get() if pending is not None else None
                if budget is not None:
                    check = budget.before_request

                    def before_request():
                        if pending.cancelled:
                            raise core.MeasurementDeferred('E_CONFLICT_REVISION', changed)
                        if check is not None:
                            check()

                    budget.before_request = before_request
                try:
                    require_current(address)
                    result = await core.check_proxy(address, config, limiter)
                    require_current(address, writing=True)
                    return result
                except (core.MeasurementDeferred, pipeline.BudgetExhausted):
                    raise
                except Exception as exc:
                    if pending is None or core.local_os_error(exc) is not None:
                        raise
                    # An internal exception is not evidence that the endpoint failed.
                    raise core.MeasurementDeferred('E_CONFLICT_REVISION', changed) from None
                finally:
                    if budget is not None:
                        budget.before_request = check

            async def screen(address, config):
                return await core.screen_proxy(address, config.get('reputation') or {}, denylist)

            try:
                asyncio.run(core.scan(conn, config, workers=workers, rate=settings['rate'], progress=False, recheck=True,
                                      probe=probe, screen=screen,
                                      profile_id=profile, profile_revision=revision, collection_id=collection,
                                      job_id=job_id, job_store=store, min_success=minimum, denylist=denylist,
                                      max_age_seconds=self.status_max_age(plan['status']),
                                      deadline_s=deadline, run_state=state))
                if state.get('checked') != len(rows) or state.get('store_failures') or state.get('job_item_failures'):
                    state['state'] = 'partial'
                job = store.record_execution(job_id, state)
            except Exception:
                conn.rollback()
                store.fail(job_id, reason_code=jobs.CODE_INTERRUPTED)
                raise ValueError(tr('Проверка прервана.', 'Check interrupted.')) from None
        return dict(op='recheck', scope=scope, count=len(rows), job=dict(id=job_id, state=job.state),
                    stored=job.state == 'succeeded', passed=state.get('passed') == len(rows),
                    checked=state.get('checked', 0), passed_count=state.get('passed', 0),
                    stop_reason=state.get('stop_reason'))

    def _row_action(self, payload):
        from . import jobs
        op = payload['op']
        if op == 'copy':
            plan, rows, _ = self._action_rows(payload)
            row = next(iter(rows.values()))
            proxy = row['proxy']
            if (row['freshness'] != FRESHNESS_FRESH or payload.get('format') not in ('uri', 'hostport')
                    or (plan['published'] and proxy not in plan['snapshot'].admitted)):
                raise ValueError('Обновите таблицу и выберите свежие результаты.')
            return dict(op=op, scope='selected', count=1,
                        text=proxy if payload['format'] == 'uri' else proxy.partition('://')[2])
        busy = 'Проверка уже идёт. Сначала остановите её.'
        if op not in ('recheck', 'denylist'):
            raise ValueError('Неизвестная массовая операция.')
        if self.running():
            raise ValueError(busy)
        try:
            with exclusive_lock(self.data / 'workbench.lock'):
                plan, rows, cfg = self._action_rows(payload)
                if self.running():
                    raise ValueError(busy)
                if op == 'recheck':
                    return self._recheck_rows(plan, rows, cfg, payload['scope'])
                proxy = next(iter(rows))
                with self.mutex, self.history.lock, _settings_lock(self.data):
                    (settings, side), _, _ = self._restored_denylist({'removed': []})
                    if not settings['reputation']['local_enabled']:
                        raise ValueError(tr('Включите локальный denylist.', 'Enable the local denylist.'))
                    if core.load_local_denylist(self.data).match(proxy):
                        return dict(op=op, scope='selected', count=0, added=[])
                    text = '\n'.join(filter(None, (settings['denylist'].rstrip(), proxy)))
                    candidate = self._prepare_settings(dict(settings, denylist=text))
                    previous = self._history_document()
                    entry = self.record_history('denylist', 'denylist: 1', {'kind': 'denylist', 'removed': [proxy]},
                                                count=1, document=previous)
                    try:
                        _write_imported_settings(self.data, candidate, True, side)
                    except (OSError, ValueError):
                        self.history.write(previous)
                        raise
                    entry.pop('undo', None)
                    return dict(op=op, scope='selected', count=1, added=[proxy], history=entry)
        except (RuntimeError, jobs.Busy):
            raise ValueError(busy) from None
        except jobs.JobError:
            raise ValueError('Область изменилась: обновите таблицу и повторите действие.') from None

    def resolve_scope(self, payload):
        """Server-side scope resolution: the browser sends a filter, not rows."""
        scope = (payload or {}).get('scope')
        if scope not in BULK_SCOPES:
            raise ValueError('Неизвестная область массовой операции.')
        if scope == 'selected':
            values = (payload or {}).get('proxies')
            if not isinstance(values, list) or not 1 <= len(values) <= MAX_SELECTION:
                raise ValueError(f'Выберите от 1 до {MAX_SELECTION} прокси.')
            query = payload.get('query') or {}
            if not isinstance(query, dict):
                raise ValueError('Некорректные условия выборки.')
            if 'stable_only' in query or any(query.get(key) for key in ('mark', 'tag', 'note_q', 'network_type')):
                current = self.result_plan(self.query_of(query))
                if current['digest'] != payload.get('scope_digest'):
                    raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
            proxies = []
            normalize = (core.normalize_custom if payload.get('op') in ('favorite', 'unfavorite', 'tag', 'untag', 'note')
                         else core.normalize)
            for value in values:
                normalized = normalize(value) if isinstance(value, str) else None
                if normalized and normalized not in proxies:
                    proxies.append(normalized)
            if not proxies:
                raise ValueError('Выбранные адреса не распознаны.')
            if query.get('stable_only') and any(p not in current['stable_members'] for p in proxies):
                raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
            if query.get('network_type') and any(current['network_lookup'](p) != current['network_type'] for p in proxies):
                raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
            return proxies
        plan = self.result_plan(self.query_of((payload or {}).get('query') or {}))
        expected = (payload or {}).get('scope_digest')
        if (expected or plan.get('network_type') or plan.get('stable_only')) and expected != plan['digest']:
            # F19: a selection or an "all matching" action must not silently
            # move to another scope after filters or generation changed.
            raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
        page = scope == 'page'
        rows, _, _, _ = self.scoped_rows(plan, offset=plan['offset'] if page else 0,
                                         limit=plan['limit'] if page else None)
        if (self._network_changed(plan) or self._stability_changed(plan)
                or ('annotation_revision' in plan and self._annotation_snapshot()[2] != plan['annotation_revision'])):
            raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
        proxies = [row['proxy'] for row in rows if row.get('proxy')]
        if len(proxies) > MAX_BULK_SELECTION:
            raise ValueError(f'Слишком много строк ({len(proxies)}). Сузите фильтры.')
        return proxies

    def bulk(self, payload):
        """One bulk action over page / selected / all-matching rows."""
        if not isinstance(payload, dict):
            raise ValueError('Ожидается JSON объект.')
        op = payload.get('op')
        if op not in BULK_OPS:
            raise ValueError('Неизвестная массовая операция.')
        if payload.get('network_type') or 'stable_only' in payload:
            raise ValueError('Передайте фильтры в условиях текущей выборки.')
        if 'detail_token' in payload or 'detail_tokens' in payload:
            return self._row_action(payload)
        scope = payload.get('scope', 'selected')
        if scope not in BULK_SCOPES:
            raise ValueError('Неизвестная область массовой операции.')
        proxies = self.resolve_scope(payload)
        if not proxies:
            raise ValueError('В этой области нет строк.')
        common = dict(op=op, scope=scope, count=len(proxies))
        if op in ('recheck', 'export'):
            action = 'recheck' if op == 'recheck' else 'export'
            if op == 'export' and scope != 'selected' and not payload.get('settings'):
                raise ValueError('Для экспорта всей выборки сначала сохраните настройки.')
            body = dict(action=action, selection=proxies, settings=payload.get('settings'))
            if op == 'export':
                body['q'] = payload.get('q', '')
                query = payload.get('query') or {}
                if isinstance(query.get('quick'), str) and (query['quick'] in http_outcomes.ATTEMPT_FILTERS
                                                            or query['quick'] in http_outcomes.REFERENCE_FILTERS):
                    body['quick'] = query['quick']
                if 'country' in query and isinstance(body['settings'], dict):
                    body['settings'] = dict(body['settings'], countries=query['country'])
                    body['country_basis'] = query.get('country_basis', 'endpoint')
                    body['country_unknown'] = query.get('country_unknown', 'exclude')
            job = self.start(body, max_selection=MAX_BULK_SELECTION)
            entry = self.record_history('job', f'{op}: {len(proxies)}', None, count=len(proxies),
                                        scope=scope, job_id=job.get('id'))
            return dict(common, job=job, history=entry)
        if op == 'copy':
            if len(proxies) > MAX_BULK_COPY:
                raise ValueError(f'Слишком много строк для копирования ({len(proxies)}).')
            return dict(common, text='\n'.join(proxies) + '\n', history=None)
        value = None
        if op in ('tag', 'untag'):
            value = str(payload.get('tag') or '').strip()[:40]
            if not value:
                raise ValueError('Укажите тег.')
        elif op == 'note':
            value = str(payload.get('note') or '').strip()[:2000]
        if op == 'denylist':
            added = self.add_denylist(dict(proxies=proxies))
            entry = self.record_history('denylist', f'denylist: {added["count"]}',
                                        {'kind': 'denylist', 'removed': list(added['added'])},
                                        count=added['count'])
            return dict(common, added=added['added'], count=len(added['added']), history=entry)
        with self.history.lock:
            changed, undo = self.set_annotation(proxies, op, value)
            summary = f'{op}: {changed}'
            entry = self.record_history('annotations', summary, undo if op in RECOVERABLE_OPS else None,
                                        count=changed)
        return dict(common, changed=changed, history=entry)

    # -- real measurement events -------------------------

    def _event_seq(self, stream):
        return self.event_seq.get(stream, 0)

    def _append_events(self, records):
        """Append real events to the durable log and return them with seq."""
        if not records:
            return []
        written = []
        try:
            with self.events_path.open('a', encoding='utf-8') as handle:
                for record in records:
                    stream = record['stream']
                    self.event_seq[stream] = self._event_seq(stream) + 1
                    event = dict(record, seq=self.event_seq[stream])
                    handle.write(json.dumps(event, ensure_ascii=False) + '\n')
                    written.append(event)
        except OSError:
            return written
        self._trim_events()
        return written

    def _trim_events(self):
        try:
            if self.events_path.stat().st_size <= 512 * 1024:
                return
            with self.events_path.open('r', encoding='utf-8') as handle:
                lines = handle.readlines()
        except OSError:
            return
        kept = lines[-EVENT_RETENTION:]
        try:
            core.atomic(self.events_path, ''.join(kept))
            self.event_floor = min((json.loads(line).get('seq', 0) for line in kept
                                    if line.strip()), default=0)
        except (OSError, ValueError):
            return

    def _load_events(self):
        if getattr(self, 'events_loaded', False):
            return
        self.event_seq = {}
        self.event_floor = 0
        seen = set()
        try:
            with self.events_path.open('r', encoding='utf-8') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    stream, seq = event.get('stream'), event.get('seq')
                    if not isinstance(stream, str) or not isinstance(seq, int):
                        continue
                    self.event_seq[stream] = max(self.event_seq.get(stream, 0), seq)
                    self.event_floor = min(self.event_floor or seq, seq)
                    key = (event.get('item_id'), event.get('at'), event.get('code'))
                    if key[0] is not None:
                        seen.add(key)
        except OSError:
            pass
        self.event_seen = seen
        self.events_loaded = True

    def collect_events(self):
        """Turn finished measurements into events, once each.

        The source is the measurement store itself: one event per completed
        observation, with the proxy, the measured latency and the outcome code.
        No line of the aggregated scan log is parsed and presented as a stream
        of per-proxy checks.
        """
        self._load_events()
        plan = self.result_plan({})
        records = []
        job = dict(self.job or {})
        job_id = job.get('id') or 'none'
        if job.get('started_at') and not job.get('finished_at') and self.process is not None:
            state_key = ('job', job_id, 'running', job.get('started_at'))
            if state_key not in self.event_seen:
                self.event_seen.add(state_key)
                records.append(dict(stream='system', at=time.time(), type='job.state',
                                    job_id=job_id, item_id=None, code='OK',
                                    data=dict(state='running', action=job.get('action'))))
        conn = self.read_connection() if plan.get('profile') and plan.get('available') else None
        if conn is not None:
            try:
                # Only measurements at or after the newest one already reported
                # are new; the first call backfills the latest 200 so a large
                # database is not read end to end on every poll.
                if not self.event_backfilled:
                    self.event_backfilled = True
                    rows = conn.execute(
                        'SELECT proxy, payload FROM results WHERE profile=? '
                        "AND json_extract(payload,'$.checked_at') IS NOT NULL "
                        'ORDER BY json_extract(payload,\'$.checked_at\') DESC, proxy LIMIT 200',
                        (plan['profile'],))
                else:
                    rows = conn.execute(
                        'SELECT proxy, payload FROM results WHERE profile=? '
                        "AND json_extract(payload,'$.checked_at')>=? "
                        'ORDER BY json_extract(payload,\'$.checked_at\'), proxy',
                        (plan['profile'], self.event_mark))
                for proxy, payload in rows:
                    try:
                        body = json.loads(payload)
                    except (TypeError, ValueError):
                        continue
                    checked_at = body.get('checked_at')
                    if not isinstance(checked_at, (int, float)) or isinstance(checked_at, bool):
                        continue
                    code = self.event_code(body)
                    key = (proxy, float(checked_at), code)
                    if key in self.event_seen:
                        continue
                    self.event_seen.add(key)
                    self.event_mark = max(self.event_mark, float(checked_at))
                    records.append(dict(stream=f'job:{job_id}', at=float(checked_at),
                                        type='item.observation', job_id=job_id, item_id=proxy,
                                        code=code,
                                        data=dict(proxy=proxy, latency_ms=body.get('latency_ms'),
                                                  jitter_ms=body.get('jitter_ms'),
                                                  reliability=body.get('min_target_reliability'),
                                                  requests=body.get('requests'), successes=body.get('successes'),
                                                  error=body.get('error'))))
            except sqlite3.Error:
                pass
            finally:
                conn.close()
        if job.get('finished_at') and not job.get('state_reported'):
            self.event_seen.add(('job', job_id, 'finished', job.get('finished_at')))
            self.job['state_reported'] = True
            records.append(dict(stream='system', at=float(job['finished_at']), type='job.state',
                                job_id=job_id, item_id=None, code='OK',
                                data=dict(state='succeeded' if job.get('exit_code') in (0, 130) else 'failed',
                                          exit_code=job.get('exit_code'))))
        return self._append_events(records)

    @staticmethod
    def event_code(body):
        """The outcome of one measurement, as a stable machine code."""
        error = body.get('error')
        if isinstance(error, dict):
            error = error.get('code') or error.get('stage')
        if error:
            return str(error)[:64]
        reliability = body.get('min_target_reliability')
        if isinstance(reliability, (int, float)) and not isinstance(reliability, bool):
            return 'OK' if reliability > 0 else 'E_STATE_MEASUREMENT_FAILED'
        return 'E_STATE_NO_OBSERVATION'

    def events(self, query):
        """New events after a cursor, in cursor order."""
        self._load_events()
        stream = query.get('stream', [''])[0]
        cursor = str(query.get('after', ['0'])[0] or '0')
        try:
            limit = max(1, min(int(query.get('limit', ['200'])[0]), 1000))
        except ValueError:
            limit = 200
        after = 0
        if ':' in cursor:
            name, _, tail = cursor.rpartition(':')
            if tail.isdigit():
                stream, after = stream or name, int(tail)
            else:
                raise ValueError('Некорректный курсор событий.')
        elif cursor.isdigit():
            after = int(cursor)
        self.collect_events()
        found = []
        oldest = None
        try:
            with self.events_path.open('r', encoding='utf-8') as handle:
                for line in handle:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if stream and event.get('stream') != stream:
                        continue
                    seq = event.get('seq')
                    if not isinstance(seq, int):
                        continue
                    if oldest is None or seq < oldest:
                        oldest = seq
                    if seq > after:
                        found.append(event)
        except OSError:
            return dict(events=[], cursor=cursor, stream=stream)
        found.sort(key=lambda item: (item.get('stream', ''), item.get('seq', 0)))
        truncated = found[:limit]
        last = truncated[-1] if truncated else None
        return dict(events=truncated, stream=stream,
                    cursor=(f'{last["stream"]}:{last["seq"]}' if last else cursor),
                    oldest_seq=oldest, source='measurements', truncated=len(found) > limit)

    # --- API keys -----------------------------------------------------
    #
    # `apikeys` was fully written and reachable only from the CLI: `grep` for
    # "key" in this file found nothing, so a user who launched the application
    # without arguments had no way to get the first key and `/v1` was a door
    # with no key in it (F29 asks for the manager in the GUI *and* the CLI).
    #
    # The interface is a locally trusted surface: it holds the data folder
    # lock, its session token is minted per run, and every request must come
    # from 127.0.0.1 with this run's Host and Origin.  So `bootstrap` may mint
    # the first administrator without presenting a credential, exactly as the
    # CLI does.  Every other action goes through the real permission machinery
    # of the module: the actor is either the administrator secret the user
    # pasted into the page (kept in the page's memory, never written to a file
    # or a log) or the installation's own active administrator key, and the
    # audit log names that key either way.

    def api_key_banner(self):
        """What the terminal says about the keys of `/v1`, without a secret.

        The first administrator is not minted here: a terminal line that shows
        a secret scrolls away, and the page is the place where a secret is shown
        once on purpose.  The banner only counts the keys, so a user who starts
        the application with no arguments is told that the door exists and where
        the key is.
        """
        try:
            admins = self.key_admins()
        except (ValueError, OSError, sqlite3.Error, apikeys.ApiKeyError):
            return []
        if not admins:
            return [tr('Ключей API нет: выпустите первый на странице «Ключи» в интерфейсе.',
                       'No API keys yet: issue the first one on the Keys page.')]
        return [tr(f'Ключей API: {len(admins)} административных. Управление — в интерфейсе, вкладка «Ключи».',
                   f'API keys: {len(admins)} administrator key(s). Manage them on the Keys page.')]

    def keys(self):
        if self._key_manager is None:
            manager = api.key_manager(self.data)
            if manager is None:
                raise ValueError('Локальная база недоступна; ключи создать нельзя.')
            self._key_manager = manager
        return self._key_manager

    @staticmethod
    def key_error(exc):
        """An `ApiKeyError` as a sentence the page can show verbatim."""
        detail = str(getattr(exc, 'detail', '') or '')
        action = str(getattr(exc, 'action', '') or '')
        code = str(getattr(exc, 'code', '') or '')
        text = detail or code
        return ' '.join(part for part in (text, action) if part) or 'Ключ отклонён.'

    def key_admins(self):
        """Active keys holding ``admin.keys``, oldest first.

        The same rule the CLI applies: not revoked, not disabled, not expired.
        """
        manager = self.keys()
        now = manager.now()
        found = []
        for row in manager.conn.execute(
                'SELECT id, name, permissions_json, expires_at, revoked_at, disabled_at, created_at '
                'FROM api_keys ORDER BY created_at, id').fetchall():
            if row['revoked_at'] is not None or row['disabled_at'] is not None:
                continue
            if row['expires_at'] is not None and row['expires_at'] <= now:
                continue
            try:
                granted = set(json.loads(row['permissions_json'] or '[]'))
            except (TypeError, ValueError):
                continue
            if 'admin.keys' in granted:
                found.append({'id': row['id'], 'name': row['name'],
                              'created_at': row['created_at']})
        return found

    def key_admin_actor(self, secret=None):
        manager = self.keys()
        if secret:
            try:
                return manager.authenticate(secret, permission='admin.keys', touch=False)
            except apikeys.ApiKeyError as exc:
                raise ValueError(self.key_error(exc)) from None
        admins = self.key_admins()
        if not admins:
            raise ValueError('Административного ключа ещё нет. Выпустите его на этой странице — '
                             'управление ключами откроется сразу после этого.')
        try:
            # The oldest active administrator is the identity the interface
            # acts as; the module checks its rights and the audit log names it.
            return apikeys.Principal(manager.get_key(admins[0]['id']))
        except apikeys.ApiKeyError as exc:  # revoked between the two reads
            raise ValueError(self.key_error(exc)) from None

    def keys_view(self, payload=None):
        """The keys page: every key but never a secret, plus what may be granted."""
        payload = payload or {}
        manager = self.keys()
        admins = self.key_admins()
        body = dict(keys=[], admins=[item['id'] for item in admins], bootstrapped=bool(admins),
                    permissions=sorted(apikeys.PERMISSIONS),
                    local_permissions=list(core.local_admin_permissions()),
                    read_permissions=sorted(apikeys.READ_PERMISSIONS),
                    write_permissions=sorted(apikeys.WRITE_PERMISSIONS),
                    admin_permissions=sorted(apikeys.ADMIN_PERMISSIONS),
                    api_url=getattr(self, 'api_url', None),
                    audit=[])
        if not admins and not payload.get('admin_secret'):
            body['notice'] = tr('Административного ключа ещё нет. Выпустите первый ключ — '
                                'он показывается один раз.',
                                'There is no administrator key yet. Issue the first one — '
                                'its secret is shown once.')
            return body
        actor = self.key_admin_actor(payload.get('admin_secret'))
        now = manager.now()
        body['keys'] = [info.as_dict(now) for info in manager.list_keys(actor=actor, limit=500)]
        body['actor'] = actor.key_id
        body['audit'] = manager.read_audit(actor=actor, limit=40)
        return body

    def key_bootstrap(self, payload):
        """Mint the first administrator through the local trusted surface."""
        payload = payload or {}
        manager = self.keys()
        name = str(payload.get('name') or 'administrator').strip()[:120] or 'administrator'
        issued = manager.bootstrap_admin(local_trusted=True, name=name,
                                         purpose=str(payload.get('purpose') or '') or None,
                                         permissions=core.local_admin_permissions(),
                                         ttl_s=self.key_ttl(payload))
        return issued.as_json()

    @staticmethod
    def key_ttl(payload):
        days = payload.get('ttl_days')
        if days in (None, '', 0):
            return None
        try:
            value = float(days)
        except (TypeError, ValueError):
            raise ValueError('Срок действия должен быть числом дней.') from None
        if value <= 0 or value > 3650:
            raise ValueError('Срок действия: от 1 до 3650 дней.')
        return value * 86400

    def key_create(self, payload):
        """Issue a key with exactly the rights and the scope the user chose."""
        payload = payload or {}
        manager = self.keys()
        actor = self.key_admin_actor(payload.get('admin_secret'))
        name = str(payload.get('name') or '').strip()
        if not name:
            raise ValueError('Укажите название ключа.')
        granted = payload.get('permissions')
        if isinstance(granted, str):
            granted = [item.strip() for item in granted.split(',') if item.strip()]
        if not isinstance(granted, (list, tuple)):
            granted = apikeys.READ_PERMISSIONS
        unknown = sorted(set(granted) - set(apikeys.PERMISSIONS))
        if unknown:
            raise ValueError('Неизвестные права: ' + ', '.join(unknown))
        scope = payload.get('scope')
        if scope is not None and not isinstance(scope, dict):
            raise ValueError('Область ключа должна быть объектом со списками collections и pools.')
        try:
            issued = manager.create(actor=actor, name=name,
                                    purpose=str(payload.get('purpose') or '') or None,
                                    permissions=granted, scope=scope or None,
                                    ttl_s=self.key_ttl(payload))
        except apikeys.ApiKeyError as exc:
            raise ValueError(self.key_error(exc)) from None
        return issued.as_json()

    def key_action(self, payload):
        """Rotate, disable, enable, revoke or delete one key."""
        payload = payload or {}
        manager = self.keys()
        key_id = str(payload.get('id') or '').strip()
        action = str(payload.get('action') or '').strip()
        if not key_id:
            raise ValueError('Укажите ключ.')
        actor = self.key_admin_actor(payload.get('admin_secret'))
        try:
            if action == 'rotate':
                grace = float(payload.get('grace_s') or 0)
                if grace < 0 or grace > 86400:
                    raise ValueError('Окно ротации: от 0 до 86400 секунд.')
                return manager.rotate(key_id, actor=actor, grace_s=grace).as_json()
            if action == 'update':
                fields = {}
                if payload.get('name') is not None:
                    fields['name'] = str(payload['name']).strip()
                if payload.get('purpose') is not None:
                    fields['purpose'] = str(payload['purpose'])
                if 'ttl_days' in payload:
                    fields['ttl_s'] = self.key_ttl(payload)
                if not fields:
                    raise ValueError('Нечего менять: укажите название, описание или срок.')
                info = manager.update_metadata(key_id, actor=actor, **fields)
            elif action == 'disable':
                info = manager.disable(key_id, actor=actor)
            elif action == 'enable':
                info = manager.enable(key_id, actor=actor)
            elif action == 'revoke':
                info = manager.revoke(key_id, actor=actor)
            elif action == 'delete':
                manager.delete(key_id, actor=actor)
                return dict(id=key_id, state='deleted', deleted=True)
            else:
                raise ValueError('Неизвестное действие с ключом: ' + (action or '—'))
        except apikeys.ApiKeyError as exc:
            raise ValueError(self.key_error(exc)) from None
        return info.as_dict(manager.now())

    # --- import -------------------------------------------------------
    #
    # `importer.py` is 1162 lines of a transactionally committing, previewing,
    # mapping-aware importer and the interface could not reach any of it: the
    # own-list box writes membership directly through `add_collection_members`,
    # so there was no preview, no rejected line number, no column mapping, no
    # merge/replace choice, no cancellation and no report.  The routes below
    # are thin: the work is `importer`'s.

    @staticmethod
    def import_source_of(payload):
        text = payload.get('text')
        name = str(payload.get('name') or 'clipboard')
        channel = str(payload.get('channel') or 'clipboard')
        if not isinstance(text, str) or not text.strip():
            raise ValueError('Вставьте список адресов или выберите файл.')
        return importer.ImportSource.from_text(text, name=name, channel=channel)

    @staticmethod
    def import_mapping_of(payload):
        """The column mapping the page sends, or None when it sends none."""
        raw = payload.get('mapping')
        if not isinstance(raw, dict) or not any(raw.get(role) is not None for role in importer.ROLES):
            return None
        return importer.ColumnMapping(**{role: raw.get(role) for role in importer.ROLES})

    def import_policy_of(self, collection_id):
        """Public-only for the public base, permissive for a personal list."""
        if collection_id == schema.PUBLIC_COLLECTION_ID:
            return importer.DEFAULT_POLICY
        return importer.EndpointPolicy(public_only=False)

    def remember_import_plan(self, plan, token=None, previous_token=None):
        # An issue needs only two 32-bit positions (state and reason). Paging
        # then touches at most the requested 200 rows, even on the last page.
        index = {}
        if token is not None:
            for position, row in enumerate(plan.rows):
                if row.state in (importer.REJECTED, importer.DUPLICATE):
                    for reason in (('', row.reason) if row.reason else ('',)):
                        key = (row.state, reason)
                        if key not in index:
                            index[key] = array('I')
                        index[key].append(position)
        with self.mutex:
            # A correction supersedes this tab's original preview. Retaining
            # every version would keep several copies of a large file alive.
            stored = [item for item in self._import_plans if item[0] != plan.batch_id and not (
                token and previous_token and item[2] == previous_token
                and item[1].source_digest == plan.source_digest
                and item[1].collection_id == plan.collection_id)]
            stored.append((plan.batch_id, plan, token, index))
            self._import_plans = stored[-IMPORT_PLANS:]
        return plan.batch_id

    def _import_plan(self, payload, *, issues=False):
        """Check the stored mode even when the caller omits compact on commit."""
        batch_id = payload.get('batch_id')
        with self.mutex:
            found = next((item for item in self._import_plans if item[0] == batch_id), None)
        if found is None:
            raise ImportPreviewChanged()
        _, plan, token, index = found
        if token is not None:
            supplied = payload.get('preview_token')
            if not isinstance(supplied, str) or not supplied.isascii() or not hmac.compare_digest(token, supplied):
                raise ImportPreviewChanged()
        elif issues or 'preview_token' in payload or payload.get('compact') is True:
            # A regular preview may have replaced the same batch id.
            raise ImportPreviewChanged()
        return plan, token is not None, index

    def import_preview(self, payload):
        """Read an import and say what it would do. Writes nothing at all."""
        if not isinstance(payload, dict) or type(payload.get('compact', False)) is not bool:
            raise ValueError('Некорректные параметры предпросмотра.')
        compact = payload.get('compact', False)
        options = {'corrections': payload['corrections']} if 'corrections' in payload else {}
        mode = str(payload.get('mode') or 'merge')
        fmt = str(payload.get('format') or '') or None
        if fmt and fmt not in importer.FORMATS:
            raise ValueError('Неизвестный формат импорта.')
        source = self.import_source_of(payload)
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана. Сначала соберите адреса.')
        try:
            wanted = self.require_collection(conn, payload.get('collection'))
            plan = importer.preview(conn, source, collection_id=wanted, mode=mode, fmt=fmt,
                                    mapping=self.import_mapping_of(payload),
                                    policy=self.import_policy_of(wanted),
                                    idempotency_key=payload.get('idempotency_key') or None, **options)
        except importer.ImportProblem as exc:
            if compact or options:
                raise
            raise ValueError(str(exc)) from None
        finally:
            conn.close()
        token = secrets.token_urlsafe(32) if compact else None
        result = self.import_plan_view(plan, token=token, corrected=len(options.get('corrections') or []))
        self.remember_import_plan(plan, token, payload.get('previous_token'))
        return result

    @staticmethod
    def import_plan_view(plan, *, token=None, corrected=0):
        if token is None:
            body = plan.to_dict()
        else:
            # Do not build, serialize or retain full lists just to discard them.
            body = dataclasses.replace(plan, rows=(), added=(), unchanged=(), removed=()).to_dict()
            for key in ('rows', 'added', 'unchanged', 'removed'):
                body.pop(key, None)
            body.update(counts=plan.counts, reasons=plan.reasons, source={'digest': plan.source_digest},
                        preview_token=token, corrected_count=corrected)
        # `Preview.to_dict` describes the problem but not the proposal, and the
        # page cannot offer a column picker without knowing which columns the
        # header had and which role each one could take.  Both come from the
        # module's own `MappingSuggestion`; nothing here re-guesses a role.
        suggestion = plan.mapping_suggestion
        body['mapping_suggestion'] = suggestion.to_dict() if suggestion is not None else None
        body['columns'] = list(suggestion.columns) if suggestion is not None else list(plan.header)
        body['can_commit'] = not plan.needs_mapping
        body['modes'] = list(importer.MODES)
        body['formats'] = list(importer.FORMATS)
        return body

    def import_issues(self, payload):
        """Return only line numbers and reason codes from the pinned preview."""
        keys = {'batch_id', 'preview_token', 'state', 'reason', 'offset', 'limit'}
        if not isinstance(payload, dict) or payload.keys() - keys:
            raise ValueError('Некорректные параметры списка строк.')
        plan, _, index = self._import_plan(payload, issues=True)
        state, reason = payload.get('state'), payload.get('reason', '')
        offset, limit = payload.get('offset', 0), payload.get('limit', PAGE_SIZE)
        if state not in (importer.REJECTED, importer.DUPLICATE) or not isinstance(reason, str):
            raise ValueError('Выберите отклонённые строки или дубликаты и укажите причину строкой.')
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= PAGE_SIZE_MAX:
            raise ValueError(f'Укажите смещение от нуля и размер страницы от 1 до {PAGE_SIZE_MAX}.')

        positions = index.get((state, reason), ())
        matched = len(positions)
        if offset >= matched:
            offset = max(0, matched - 1) // limit * limit
        rows = []
        for i in positions[offset:offset + limit]:
            row = plan.rows[i]
            rows.append(dict(line=row.line, state=row.state, reason=row.reason, duplicate_of=row.duplicate_of))
        return dict(batch_id=plan.batch_id, state=state, offset=offset, limit=limit, matched=matched, rows=rows)

    def import_commit(self, payload):
        """Apply exactly the plan the page was shown.

        The plan object is the one `preview()` returned: a `Preview` cannot be
        rebuilt from JSON, so keeping it here is what makes "apply" mean the
        numbers above the button rather than a second, possibly different
        computation.  A repeated commit of the same plan replays (F29
        idempotency) and adds nothing.
        """
        if not isinstance(payload, dict) or type(payload.get('compact', False)) is not bool:
            raise ValueError('Некорректные параметры импорта.')
        # A concurrent preview cannot replace the checked plan before commit.
        with self.mutex:
            plan, compact, index = self._import_plan(payload)
            report = self._commit_import_plan(payload, plan, compact, index)
        if compact:
            return dict(batch_id=report.batch_id, replayed=report.replayed, counts=report.counts,
                        reasons=report.reasons, rejected_lines=[row['line'] for row in report.rejected[:50]])
        body = report.to_dict()
        if payload.get('include_members') is not False:
            body['members'] = self.collection_members({'collection': plan.collection_id})
        return body

    def _commit_import_plan(self, payload, plan, compact, index):
        partial = payload.get('allow_partial')
        allow_partial = partial is True if compact else bool(partial)
        if compact and plan.mode == 'replace' and plan.removed:
            confirm = payload.get('confirm_removed')
            if type(confirm) is not int or confirm != len(plan.removed):
                raise ValueError('Подтвердите точное количество удаляемых адресов.')
        if not allow_partial:
            rejected = len(index.get((importer.REJECTED, ''), ())) if compact else len(plan.rejected)
            if rejected:
                raise ValueError('В файле %d непригодных строк. Подтвердите импорт только пригодных '
                                 'или исправьте файл.' % rejected)
        # Read the reason before the write lock: `importer.commit` wants a
        # callable, and the callable must not open a second connection to the
        # file the writer already holds.
        busy_reason = self.busy_collection(plan.collection_id)
        with self.collection_write() as conn:
            try:
                return importer.commit(conn, plan, allow_partial=allow_partial,
                                       busy=lambda: busy_reason)
            except importer.ImportProblem as exc:
                if compact and isinstance(exc, importer.ImportRevisionConflict):
                    raise ImportPreviewChanged() from None
                raise ValueError(str(exc)) from None

    def busy_collection(self, collection_id):
        """Why a collection cannot take members right now, or None.

        Read *before* the write lock is taken: opening a second connection to
        the same file from inside `collection_write()` would run the migrator
        again while the writer holds the lock.
        """
        try:
            with closing(core.Workbench(self.data)) as workbench:
                return core._busy_collection(workbench, collection_id)
        except (OSError, ValueError, sqlite3.Error):
            return None

    def import_batches(self, query=None):
        """Recent import batches with their report, newest first."""
        query = query or {}
        wanted = str((query.get('batch') or [''])[0] or '')
        conn = self.read_connection()
        if conn is None:
            return dict(batches=[], report=None)
        try:
            if wanted:
                report = importer.load_report(conn, wanted)
                if report is None:
                    raise ValueError('Отчёта об импорте нет: ' + wanted)
                return dict(batches=[], report=report.to_dict())
            # The read connection of the interface has no row factory, so the
            # columns are read by position.
            rows = [{'id': row[0], 'collection_id': row[1], 'state': row[2],
                     'revision': row[3], 'created_at': row[4]}
                    for row in conn.execute(
                        'SELECT id, collection_id, state, revision, created_at FROM import_batch '
                        'ORDER BY created_at DESC LIMIT 20').fetchall()]
        except sqlite3.Error as exc:
            raise ValueError('Не удалось прочитать историю импортов: %s' % exc) from None
        finally:
            conn.close()
        return dict(batches=rows, report=None, limits=dict(
            modes=list(importer.MODES), formats=list(importer.FORMATS)))

    def import_history(self, query, *, report=False, csv=False):
        """Only the new GUI views use the private history projection."""
        conn = self.read_connection()
        try:
            if report or csv:
                return import_history.report(conn, query, csv=csv)
            return import_history.batches(conn, query)
        except (sqlite3.Error, UnicodeError, json.JSONDecodeError, RecursionError, OverflowError):
            raise ValueError('Не удалось прочитать историю импорта или отчёт повреждён.') from None
        finally:
            if conn is not None:
                conn.close()

    def recover_import(self, payload, *, apply=False):
        batch, name, scope = import_history.recovery_request(payload, apply=apply)
        if not apply:
            conn = self.read_connection()
            if conn is None:
                raise import_history.RecoveryInput('Отчёт об импорте не найден.')
            with closing(conn):
                return import_history.recovery_plan(conn, batch, name, scope, self._import_recovery_key)
        if not (self.data/'proxies.sqlite3').is_file():
            raise import_history.RecoveryInput('Отчёт об импорте не найден.')
        # Re-evaluate the exact signed selection only after acquiring the
        # writer reservation. The connection context rolls back both inserts.
        with self.collection_write() as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            plan = import_history.recovery_plan(conn, batch, name, scope, self._import_recovery_key,
                                                confirmation=payload['preview_token'])
            return import_history.recover(conn, plan, payload)

    # --- pools and schedules ------------------------------------
    #
    # `pools.py` and `scheduler.py` are complete and were reachable only from
    # the CLI and `/v1`.  The routes below are the same calls the API makes
    # (`workbench.pool_refill`, `pools_state_for`, `Scheduler`), so there is
    # one implementation of a refill and not two.

    def pools_store(self, workbench):
        return workbench.pools()

    def pool_alerts_view(self):
        """Read only active counts and recent schedule outcomes, without running a refill or a tick."""
        conn = self.read_connection()
        if conn is None:
            return dict(pools=[], schedules=[])

        def reference(*parts):
            # Local alert history needs a stable comparison key, never a
            # pool name, account, profile or schedule payload.
            value = json.dumps([str(self.data), *parts], separators=(',', ':'))
            return hashlib.sha256(value.encode()).hexdigest()[:24]

        with closing(conn):
            # PoolStatus.served counts only active rows. The primary key
            # starts with pool_id, so unmonitored pools need no member scan.
            pools = [dict(id=name, minimum=minimum, served=served, ref=reference('pool', name, minimum, *scope))
                     for name, minimum, served, *scope in conn.execute(
                         "SELECT p.id,p.minimum,(SELECT count(*) FROM pool_member m "
                         "WHERE m.pool_id=p.id AND m.state='active'),"
                         "p.collection_id,p.profile_id,p.profile_revision,p.policy_json FROM pools p "
                         "WHERE p.minimum>0 ORDER BY p.id")]
            schedules = {name: dict(id=name, ref=reference('schedule', name, *scope), missed=0)
                         for name, *scope in conn.execute(
                             'SELECT id,pool_id,kind,interval_minutes,timezone FROM schedules '
                             'WHERE enabled=1 AND paused=0 ORDER BY id')}
            if schedules:
                # The run log has no time index. Bound the work even when
                # it spans years, and skip unfinished jobs when looking for
                # consecutive unsuccessful runs. A wake-up can merge many
                # missed slots into one request with a single missed count.
                recent = {}
                for name, state, missed in conn.execute(
                        'SELECT schedule_id,state,missed FROM schedule_run ORDER BY rowid DESC LIMIT 512'):
                    if name not in schedules:
                        continue
                    if name not in recent:
                        recent[name] = []
                        schedules[name]['missed'] = missed or 0
                    states = recent[name]
                    if len(states) < 2 and state not in ('requested', 'queued', 'running', 'paused'):
                        states.append(state)
                for name, states in recent.items():
                    if len(states) == 2 and all(s in ('failed', 'skipped', 'timed_out') for s in states):
                        schedules[name]['missed'] = max(2, schedules[name]['missed'])
            return dict(pools=pools, schedules=list(schedules.values()))

    def pools_view(self, query=None):
        query = query or {}
        if query.get('alerts') == ['1']:
            return self.pool_alerts_view()
        wanted = str((query.get('id') or [''])[0] or '')
        with core.Workbench(self.data) as workbench:
            store = self.pools_store(workbench)
            if wanted:
                spec = store.get(wanted)
                if spec is None:
                    raise ValueError('Пул не найден: ' + wanted)
                status = store.status(wanted)
                return dict(pool=api._pool_dict(spec), status=api._status_dict(status),
                            members=[api._member_dict(item) for item in store.members(wanted)])
            rows = []
            for spec in store.list():
                status = store.status(spec.id)
                # `sum(counts.values())` added `cooldown` and `probation` to
                # the number a client is actually served from: three active,
                # two resting and two on probation read as `served=7` next to
                # `desired=3`.  `PoolStatus.served` is the members in service
                # and is the only number comparable with `desired`; the other
                # phases are reported under their own names, and `count_unit`
                # says what one of them is -- a "5" means five addresses in one
                # pool and five distinct exit addresses in another.
                rows.append(dict(id=spec.id, collection_id=spec.collection_id,
                                 profile_id=spec.profile_id,
                                 profile_revision=spec.profile_revision,
                                 desired=spec.desired, reserve=spec.reserve,
                                 minimum=spec.minimum, state=status.state,
                                 served=status.served, count_unit=status.count_unit,
                                 counts=dict(status.counts or {}),
                                 shortfall=getattr(status, 'shortfall', None),
                                 deficit_reasons=[{'code': code, 'count': count}
                                                  for code, count in (status.deficit_reasons or ())],
                                 ready_for_clients=status.ready_for_clients,
                                 deficit_reason=status.deficit_reason,
                                 next_attempt_at=status.next_attempt_at))
            return dict(pools=rows, collections=self.collection_options(workbench.conn),
                        profiles=self.profile_options(workbench.conn))

    @staticmethod
    def collection_options(conn):
        try:
            return [{'id': row[0], 'name': row[1], 'kind': row[2]}
                    for row in conn.execute(
                        'SELECT id, name, kind FROM collections ORDER BY kind, name')]
        except sqlite3.Error:
            return []

    @staticmethod
    def profile_options(conn):
        try:
            return [{'id': row[0]} for row in conn.execute('SELECT id FROM profiles ORDER BY id')]
        except sqlite3.Error:
            return []

    def pool_create(self, payload):
        from . import pools as pools_module
        payload = payload or {}
        pool_id = str(payload.get('id') or payload.get('name') or '').strip()
        if not pool_id:
            raise ValueError('Укажите имя пула.')
        with core.Workbench(self.data) as workbench:
            store = self.pools_store(workbench)
            if store.get(pool_id) is not None:
                raise ValueError('Пул уже есть: ' + pool_id)
            profile_id = str(payload.get('profile_id') or '').strip() or self.active_profile_id()
            if not profile_id:
                raise ValueError('Пул привязан к профилю проверки: сначала выполните проверку '
                                 'или укажите профиль.')
            collection_id = str(payload.get('collection_id') or schema.PUBLIC_COLLECTION_ID)
            try:
                spec = store.create(pool_id, collection_id=collection_id, profile_id=profile_id,
                                    profile_revision=int(payload.get('profile_revision') or 1),
                                    desired=max(1, int(payload.get('desired') or 1)),
                                    minimum=max(0, int(payload.get('minimum') or 0)),
                                    reserve=max(0, int(payload.get('reserve') or 0)))
            except pools_module.PoolError as exc:
                raise ValueError(str(exc) or 'Не удалось создать пул.') from None
            return dict(pool=api._pool_dict(spec), status=api._status_dict(store.status(pool_id)))

    def active_profile_id(self):
        try:
            return (self.data/'last-profile.txt').read_text(encoding='utf-8').strip()
        except (OSError, UnicodeError):
            return ''

    def pool_action(self, payload):
        """Start, pause, refill, retarget or recheck one named pool."""
        from . import pools as pools_module
        payload = payload or {}
        pool_id = str(payload.get('id') or '').strip()
        action = str(payload.get('action') or '').strip()
        if not pool_id:
            raise ValueError('Укажите пул.')
        if action == 'recheck':
            return self.pool_recheck(pool_id, payload)
        with core.Workbench(self.data) as workbench:
            store = self.pools_store(workbench)
            spec = store.get(pool_id)
            if spec is None:
                raise ValueError('Пул не найден: ' + pool_id)
            status = None
            watch = None
            try:
                if action == 'start':
                    started = api.pools_state_for('start', store.status(pool_id))
                    store.save_status(pool_id, started.state, deficit_reason=started.deficit_reason,
                                      next_attempt_at=started.next_attempt_at)
                    status = workbench.pool_refill(pool_id, api.pool_candidate_source(workbench.conn))
                    # Start the pool and start keeping it: this is the same
                    # ``pools.watch`` the /v1 route starts, and ``pause`` below
                    # stops it, so the loop cannot outlive the pool.
                    watch = (pools_module.watch_registry(self.data).stop(pool_id)
                             if payload.get('watch') is False else
                             pools_module.watch_registry(self.data).start(
                                 pool_id, source_factory=api.pool_candidate_source))
                elif action == 'pause':
                    moved = api.pools_state_for('pause', store.status(pool_id))
                    store.save_status(pool_id, moved.state, deficit_reason=moved.deficit_reason,
                                      next_attempt_at=moved.next_attempt_at)
                    watch = pools_module.watch_registry(self.data).stop(pool_id)
                elif action == 'refill':
                    status = workbench.pool_refill(pool_id, api.pool_candidate_source(workbench.conn))
                elif action == 'target':
                    store.set_target(pool_id, desired=payload.get('desired'),
                                     reserve=payload.get('reserve'), minimum=payload.get('minimum'))
                elif action == 'policy':
                    store.set_policy(pool_id, payload.get('policy') or {})
                elif action == 'member-remove':
                    endpoint_id = str(payload.get('endpoint_id') or '')
                    if not store.remove_member(pool_id, endpoint_id):
                        raise ValueError('Участника нет в пуле: ' + endpoint_id)
                elif action == 'member-state':
                    endpoint_id = str(payload.get('endpoint_id') or '')
                    state = str(payload.get('state') or '')
                    if not endpoint_id or not state:
                        raise ValueError('Укажите участника и его состояние.')
                    store.set_member_state(pool_id, endpoint_id, state, admitted_at=time.time(),
                                           released_at=None)
                else:
                    raise ValueError('Неизвестное действие с пулом: ' + (action or '—'))
                return dict(pool=api._pool_dict(store.get(pool_id)),
                            status=api._status_dict(status or store.status(pool_id)),
                            members=[api._member_dict(item) for item in store.members(pool_id)],
                            action=action,
                            watch=watch,
                            watching=bool((watch or {}).get('watching')))
            except pools_module.PoolError as exc:
                raise ValueError(str(exc) or 'Пул отклонил изменение.') from None

    def pool_recheck(self, pool_id, payload):
        """Queue a measurement of the pool's own collection."""
        from . import jobrunner, jobs as jobs_module
        with core.Workbench(self.data) as workbench:
            spec = workbench.pools().require(pool_id)
            items = api.collection_check_queue(workbench.conn, spec.collection_id)
            job = workbench.jobs().submit(
                'pool_recheck',
                jobs_module.Scope(collection_id=spec.collection_id, profile_id=spec.profile_id,
                                  profile_revision=int(spec.profile_revision),
                                  profile_digest=spec.profile_id),
                items, idempotency_key=workbench.clock_ns())
            jobrunner.notify_queued(workbench.db_path, job)
            return dict(pool_id=pool_id, job_id=job.id, state=job.state,
                        collection_id=spec.collection_id, items=len(items), action='recheck')

    def schedule_activation(self, spec_id, state):
        """Give a schedule the activation instant the store cannot hold.

        ``schedules`` has no ``activated_at`` column and
        ``SqliteScheduleStore.load_state`` cannot restore one, so a schedule
        that has never run has no base instant and ``plan`` answers "not due,
        no next run".  The interface knows when it created the schedule, so it
        hands that instant to the module and lets the module compute the plan.
        """
        if state.activated_at is not None:
            return state
        stored = (self.schedule_activations.read().get('activated') or {}).get(spec_id)
        if stored:
            try:
                state.activated_at = float(stored)
            except (TypeError, ValueError):
                pass
        return state

    def remember_schedule_activation(self, spec_id, at=None):
        document = self.schedule_activations.read()
        activated = dict(document.get('activated') or {})
        activated[spec_id] = time.time() if at is None else float(at)
        self.schedule_activations.write({'activated': activated})

    def schedule_eco(self):
        """Hand this session's eco switch to the schedule runtime of its folder.

        The runtime is the one the job runner and the wake handler of this
        process tick; it only tightens new calendar firings and stores nothing.
        """
        from .schedule_runtime import runtime_for
        enabled = getattr(self, 'eco_enabled', False) is True
        runtime_for(self.data).eco = enabled
        if getattr(self, 'personal', None) is not None:
            self.personal.schedule.eco = enabled
        return enabled

    def schedules_view(self, query=None):
        """Every schedule with its next run, its state and its counters."""
        query = query or {}
        wanted = str((query.get('id') or [''])[0] or '')
        from . import scheduler as scheduler_module
        with core.Workbench(self.data) as workbench:
            engine = scheduler_module.Scheduler(workbench.schedules(), clock=time.time)
            rows = []
            for spec in engine.list():
                state = self.schedule_activation(spec.id, engine.state(spec.id))
                plan = engine.plan(spec, state, time.time())
                runs = workbench.schedules().recent_runs(spec.id, limit=5)
                rows.append(dict(id=spec.id, kind=spec.kind, enabled=spec.enabled,
                                 interval_minutes=spec.interval_minutes,
                                 timezone=spec.timezone, pool_id=spec.pool_id,
                                 windows=[item.to_dict() for item in spec.windows],
                                 quiet_hours=[item.to_dict() for item in spec.quiet_hours],
                                 budgets=spec.budgets.to_dict() if hasattr(spec.budgets, 'to_dict') else {},
                                 next_at=getattr(plan, 'next_at', None),
                                 next_reason=getattr(plan, 'reason', None),
                                 overdue=getattr(plan, 'overdue', 0),
                                 paused=state.paused, pause_reason=state.pause_reason,
                                 last_run_at=state.last_run_at, runs=state.runs,
                                 skipped=state.skipped,
                                 counters=state.counters.to_dict() if hasattr(state, 'counters') else {},
                                 recent=[dict(item) for item in runs],
                                 selected=(wanted == spec.id)))
            return dict(schedules=rows, pools=[{'id': item.id} for item in workbench.pools().list()],
                        selected=wanted or None,
                        persistence=engine.persistence(),
                        power=engine.report()['power'],
                        eco=getattr(self, 'eco_enabled', False) is True,
                        detail=next((item for item in rows if item['id'] == wanted), None))

    def schedule_action(self, payload):
        """Add, enable, disable, remove or run one schedule."""
        import dataclasses
        from . import scheduler as scheduler_module
        payload = payload or {}
        schedule_id = str(payload.get('id') or payload.get('name') or '').strip()
        action = str(payload.get('action') or '').strip()
        if action == 'add' and not schedule_id:
            raise ValueError('Укажите имя расписания.')
        with core.Workbench(self.data) as workbench:
            engine = scheduler_module.Scheduler(workbench.schedules(), clock=time.time)
            store = workbench.schedules()
            if action == 'add':
                windows = []
                for item in (payload.get('windows') or []):
                    try:
                        windows.append(scheduler_module.Window.parse(item))
                    except (scheduler_module.ScheduleError, ValueError) as exc:
                        raise ValueError('Окно запуска неверно: %s' % exc) from None
                quiet = []
                for item in (payload.get('quiet_hours') or []):
                    try:
                        quiet.append(scheduler_module.Window.parse(item))
                    except (scheduler_module.ScheduleError, ValueError) as exc:
                        raise ValueError('Тихое время задано неверно: %s' % exc) from None
                spec_body = {'id': schedule_id, 'kind': 'interval',
                             'interval_minutes': payload.get('interval_minutes') or 60,
                             'timezone': str(payload.get('timezone') or 'UTC'),
                             'windows': [item.to_dict() for item in windows],
                             'quiet_hours': [item.to_dict() for item in quiet]}
                if payload.get('pool_id'):
                    spec_body['pool_id'] = str(payload['pool_id'])
                budgets = payload.get('budgets')
                if isinstance(budgets, dict) and budgets:
                    spec_body['budgets'] = budgets
                try:
                    spec = engine.add(spec_body)
                except scheduler_module.ScheduleError as exc:
                    raise ValueError(exc.text()) from None
                self.remember_schedule_activation(spec.id)
                self.schedule_activation(spec.id, engine.state(spec.id))
            else:
                spec = next((item for item in engine.list() if item.id == schedule_id), None)
                if spec is None:
                    raise ValueError('Расписание не найдено: ' + schedule_id)
                if action == 'remove':
                    engine.remove(schedule_id)
                    return dict(id=schedule_id, removed=True, action=action)
                if action == 'enable':
                    store.save_spec(dataclasses.replace(spec, enabled=True))
                    engine.resume(schedule_id)
                elif action == 'disable':
                    store.save_spec(dataclasses.replace(spec, enabled=False))
                    engine.pause(schedule_id)
                elif action == 'run-now':
                    run = engine.run_now(schedule_id)
                    if run is None:
                        raise ValueError('Расписание %s сейчас не может запуститься '
                                         '(окно, тихое время или пауза).' % schedule_id)
                    return dict(id=schedule_id, run_id=run.run_id, scheduled_for=run.scheduled_for,
                                reason=run.reason, action=action)
                elif action == 'pause':
                    engine.pause(schedule_id)
                elif action == 'resume':
                    engine.resume(schedule_id)
                else:
                    raise ValueError('Неизвестное действие с расписанием: ' + (action or '—'))
            spec = next((item for item in engine.list() if item.id == schedule_id), spec)
            state = self.schedule_activation(schedule_id, engine.state(schedule_id))
            plan = engine.plan(spec, state, time.time())
        return dict(id=spec.id, enabled=spec.enabled, interval_minutes=spec.interval_minutes,
                    timezone=spec.timezone, next_at=getattr(plan, 'next_at', None),
                    next_reason=getattr(plan, 'reason', None),
                    paused=state.paused, action=action)

    # --- gateway binding ----------------------------------------------------

    def gateway_settings(self):
        """The pool and profile the user bound the listener to."""
        stored = self.gateway_config.read() or {}
        known = {'pool_id': str(stored.get('pool_id') or ''),
                 'generation': str(stored.get('generation') or '') or None,
                 'profile_id': str(stored.get('profile_id') or '') or None,
                 'profile_revision': stored.get('profile_revision'),
                 'policy': stored.get('policy') if isinstance(stored.get('policy'), dict) else {}}
        return known

    def gateway_binding(self):
        """The `gateway.Binding` the settings describe, or None."""
        settings = self.gateway_settings()
        if not any((settings.get('pool_id'), settings.get('generation'),
                    settings.get('profile_id'), settings.get('profile_revision'))):
            return None
        revision = settings.get('profile_revision')
        try:
            revision = int(revision) if revision is not None else None
        except (TypeError, ValueError):
            revision = None
        return gateway.Binding(pool_id=settings['pool_id'] or 'default',
                               generation=settings.get('generation') or None,
                               profile_id=settings.get('profile_id') or None,
                               profile_revision=revision,
                               policy=dict(settings.get('policy') or {}))

    def gateway_options(self):
        """What the gateway page can bind to: pools, profiles, generations."""
        body = dict(bindings=self.gateway_settings(),
                    active_profile=self.active_profile_id() or None,
                    pools=[], profiles=[], generations=[])
        try:
            with core.Workbench(self.data) as workbench:
                body['pools'] = [{'id': item.id, 'desired': item.desired,
                                  'collection_id': item.collection_id}
                                 for item in workbench.pools().list()]
                body['profiles'] = self.profile_options(workbench.conn)
        except (OSError, ValueError, sqlite3.Error):
            pass
        status = self.export_status()
        body['generations'] = [item for item in (status.get('generation') or '',) if item]
        return body

    def gateway_configure(self, payload):
        """Bind the listener to a pool and a profile, or unbind it."""
        payload = payload or {}
        settings = self.gateway_settings()
        if payload.get('reset'):
            self.gateway_config.write({})
            settings = self.gateway_settings()
        else:
            pool_id = str(payload.get('pool_id') or '')
            if pool_id and pool_id != 'default':
                try:
                    with core.Workbench(self.data) as workbench:
                        if workbench.pools().get(pool_id) is None:
                            raise ValueError('Пул не найден: ' + pool_id)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    if isinstance(exc, ValueError):
                        raise
            revision = payload.get('profile_revision')
            try:
                revision = int(revision) if revision not in (None, '', 0) else None
            except (TypeError, ValueError):
                raise ValueError('Ревозия профиля должна быть числом.') from None
            settings = {'pool_id': pool_id or 'default',
                        'generation': str(payload.get('generation') or '') or None,
                        'profile_id': str(payload.get('profile_id') or '') or None,
                        'profile_revision': revision,
                        'policy': payload.get('policy') if isinstance(payload.get('policy'), dict) else {}}
            self.gateway_config.write(settings)
        running = getattr(self, 'gateway', None)
        restarted = False
        applied = None
        if running is not None:
            bind = getattr(self, 'gateway_bind', None)
            if bind is not None:
                # The binding is applied on the live listener first.  A restart
                # used to be the only path, so an empty pool produced a 502 for
                # the client that was connected and the person had no way to
                # tell "the pool is empty" from "the gateway is broken".
                # `set_binding` reports how many rows the new binding can
                # serve right now, which is the honest answer either way.
                try:
                    applied = running.set_binding(self.gateway_binding())
                except (ValueError, OSError, RuntimeError) as exc:
                    raise ValueError('Не удалось применить привязку на живом шлюзе: %s' % exc) from None
                if not isinstance(applied, dict) or 'rows' not in applied:
                    # An older listener without the live path still gets the
                    # choice, by rebuilding it.
                    self.stop_gateway()
                    try:
                        self.start_gateway()
                    except ValueError as exc:
                        raise ValueError(str(exc)) from None
                    restarted = True
                    applied = None
        return dict(bindings=self.gateway_settings(), restarted=restarted, applied=applied,
                    rows=(applied or {}).get('rows'),
                    empty=bool(applied) and not applied.get('rows'),
                    gateway=self.gateway_state())

    # --- storage maintenance -----------------------------------------
    #
    # `db.cleanup_preview`, `db.retention_preview`, `db.restore_preview` and
    # `db.migrate_data_path` were called from tests only.  The page therefore
    # deleted first and printed what went afterwards, and the two functions
    # that describe before they act had no way to be reached.  Every route
    # below answers with a preview first and only acts on `apply`.

    def cleanup_preview_view(self):
        """What a data-folder cleanup removes, what it keeps and how big it is."""
        try:
            preview = schema.cleanup_preview(self.data)
        except (schema.DbError, OSError) as exc:
            raise ValueError('Не удалось прочитать папку data: %s' % exc) from None
        return preview.to_dict()

    def cleanup_apply(self, payload):
        """Remove the runtime artifacts the preview named, and report the result."""
        payload = payload or {}
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                with self.data_lock():
                    report = schema.cleanup(self.data, apply=True, keep_lock=True)
            except RuntimeError as exc:
                raise ValueError(str(exc)) from None
            except (schema.DbError, OSError) as exc:
                raise ValueError('Не удалось удалить данные: %s' % exc) from None
        self.events_path.unlink(missing_ok=True)
        self.event_seq, self.event_seen, self.events_loaded = {}, set(), False
        self._import_plans = []
        body = report.preview.to_dict()
        body.update(applied=True, removed=list(report.removed),
                    failed=[{'name': name, 'error': error} for name, error in report.failed])
        return body

    def retention_policy_of(self, payload):
        payload = payload or {}
        include = payload.get('include')
        protect = payload.get('protect_history', False)
        if type(protect) is not bool:
            raise ValueError('Проверьте режим сохранения истории.')
        if include is None:
            include = ('observations',) if protect else ('observations', 'results')
        if isinstance(include, str):
            include = [item.strip() for item in include.split(',') if item.strip()]
        if not isinstance(include, (list, tuple)) or not include:
            raise ValueError('Выберите, что чистить: измерения, результаты или оба.')
        age = payload.get('max_age_seconds')
        if age in (None, ''):
            age = None
        else:
            try:
                age = float(age)
            except (TypeError, ValueError):
                raise ValueError('Срок хранения должен быть числом секунд.') from None
            if not math.isfinite(age) or age < 0:
                raise ValueError('Срок хранения должен быть конечным неотрицательным числом.')
        keep = payload.get('keep_newest', 0)
        if keep is None:
            keep = 0
        if isinstance(keep, float) and not keep.is_integer():
            raise ValueError('keep_newest должен быть целым числом.')
        keep = int(keep)
        if not 0 <= keep <= 2**63 - 1:
            raise ValueError('keep_newest вне допустимого диапазона.')
        for option in ('expired_only', 'vacuum'):
            if option in payload and payload[option] not in (True, False):
                raise ValueError('%s должен быть логическим значением.' % option)
        if protect and (tuple(include) != ('observations',) or not payload.get('expired_only', True)):
            raise ValueError('В этом режиме можно удалять только архивные измерения.')
        return schema.RetentionPolicy(max_age_seconds=age, protect_history=protect,
                                      expired_only=bool(payload.get('expired_only', True)),
                                      include=tuple(include), keep_newest=keep)

    def retention_preview_view(self, payload=None):
        policy = self.retention_policy_of(payload or {})
        conn = self.read_connection()
        if conn is None:
            raise ValueError('Локальная база ещё не создана.')
        try:
            preview = schema.retention_preview(conn, policy)
        except (schema.DbError, sqlite3.Error) as exc:
            raise ValueError('Не удалось посчитать объём очистки: %s' % exc) from None
        finally:
            conn.close()
        return preview.to_dict()

    def retention_apply(self, payload):
        payload = payload or {}
        policy = self.retention_policy_of(payload)
        counts = payload.get('preview_counts')
        if policy.protect_history and (not counts or 'preview_now' not in payload):
            raise ValueError('Сначала проверьте список архивных измерений.')
        if 'preview_counts' in payload and (not isinstance(counts, dict) or any(
                type(value) is not int or value <= 0 for value in counts.values())):
            raise ValueError('Проверьте параметры очистки ещё раз.')
        now = payload.get('preview_now')
        if 'preview_now' in payload and (type(now) not in (int, float) or not 0 < now <= time.time()):
            raise ValueError('Проверьте параметры очистки ещё раз.')
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            with self.writable_connection() as conn:
                try:
                    report = schema.apply_retention(conn, policy, now=now, expected_counts=counts,
                                                    vacuum=bool(payload.get('vacuum')))
                except (schema.DbError, sqlite3.Error) as exc:
                    if getattr(exc, 'code', None) == 'E_RETENTION_CHANGED':
                        raise ValueError('Количество строк для удаления изменилось. Повторите предпросмотр.') from None
                    raise ValueError(str(exc)) from None
        return report.to_dict()

    def backup_directory(self):
        directory = self.data / schema.BACKUP_DIRNAME
        if directory.resolve() != directory or (directory.exists() and not directory.is_dir()):
            raise ValueError('Недоступна локальная папка резервных копий.')
        return directory

    @staticmethod
    def backup_summary(manifest):
        return dict(path=manifest.path, created_at=manifest.created_at, bytes=manifest.bytes,
                    schema_version=manifest.schema_version, sha256=manifest.sha256, reason=manifest.reason)

    def backups_view(self):
        manifests = schema.list_backups(self.backup_directory(), local_only=True)
        return dict(backups=[self.backup_summary(item) for item in manifests])

    def backup_create(self):
        source = self.data / schema.DB_FILENAME
        stamp = time.strftime('%Y%m%dT%H%M%S', time.gmtime())
        name = f'{source.name}.manual.{stamp}.{secrets.token_hex(8)}.bak'
        with self.mutex:
            if source.is_symlink() or not source.is_file():
                raise ValueError('Локальная база ещё не создана.')
            try:
                with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as conn:
                    manifest = schema.create_backup(conn, self.backup_directory(), name=name,
                                                    reason='manual', verify=True)
            except (schema.DbError, OSError, sqlite3.Error) as exc:
                raise ValueError('Не удалось создать резервную копию: %s' % exc) from None
        return dict(self.backup_summary(manifest), verified=True)

    def verify_selected_backup(self, source, payload):
        if 'backup_sha256' not in payload:
            return
        artifact = Path(source)
        try:
            if artifact.parent == self.backup_directory():
                manifest = schema.local_backup_manifest(artifact)
                if manifest.sha256 == payload['backup_sha256'] and schema.verify_backup(manifest):
                    return
        except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
            pass
        raise ValueError('Выбранная резервная копия не прошла проверку.')

    def restore_preview_view(self, payload):
        payload = payload or {}
        source = str(payload.get('source') or '').strip()
        target = str(payload.get('target') or '').strip()
        if not source or not target:
            raise ValueError('Укажите, откуда восстанавливать и в какую папку.')
        try:
            self.verify_selected_backup(source, payload)
            return schema.restore_preview(source, target, reason='restore').to_dict()
        except schema.BackupError as exc:
            raise ValueError(str(exc)) from None
        except (OSError, schema.DbError) as exc:
            raise ValueError('Не удалось прочитать источник: %s' % exc) from None

    def restore_apply(self, payload):
        payload = payload or {}
        source = str(payload.get('source') or '').strip()
        target = str(payload.get('target') or '').strip()
        if not source or not target:
            raise ValueError('Укажите, откуда восстанавливать и в какую папку.')
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                self.verify_selected_backup(source, payload)
                report = schema.restore(source, target, apply=True, reason='restore')
            except schema.BackupError as exc:
                raise ValueError(str(exc)) from None
            except (OSError, schema.DbError) as exc:
                raise ValueError('Не удалось восстановить: %s' % exc) from None
        return report.to_dict()

    def data_path_migrate(self, payload):
        """Move the data folder to a new place, with a backup of the old one."""
        payload = payload or {}
        new_path = str(payload.get('target') or '').strip()
        if not new_path:
            raise ValueError('Укажите новую папку данных.')
        apply = bool(payload.get('apply'))
        with self.mutex:
            if self.running():
                raise ValueError('Сначала остановите текущую операцию.')
            try:
                report = schema.migrate_data_path(self.data, new_path, apply=apply)
            except schema.BackupError as exc:
                raise ValueError(str(exc)) from None
            except (OSError, schema.DbError) as exc:
                raise ValueError('Не удалось перенести папку данных: %s' % exc) from None
        body = report.preview.to_dict()
        body['applied'] = bool(report.preview.applied)
        if apply:
            body['note'] = getattr(report, 'note', None)
            backup = getattr(report, 'backup', None)
            body['backup_path'] = str(getattr(backup, 'path', '') or '')
        return body

    # --- diagnostics -------------------------------------------------
    #
    # `diagnostics.py` knows how to read a run as a funnel -- what entered
    # each stage, what was lost and whose fault it was -- and how to explain an
    # empty result with one code and one action.  None of it had a route, so
    # the page had a progress bar and a log tail and the words "0 results"
    # with nothing behind them.  The routes below are thin: the counting, the
    # codes and the redaction are the module's.

    #: How many result rows the funnel reads.  The counters only need one row
    #: per address, and a sweep of 100k payloads would block the page.
    DIAGNOSTIC_ROWS = 20000
    #: Where a saved bundle may go: inside the data folder, by name.
    BUNDLE_NAME = re.compile(r'^[A-Za-z0-9._-]{1,80}\.json$')

    def _diagnostic_status(self):
        """Use the generation's run counters, not the current number still fresh."""
        status = dict(self.export_status())
        if status.get('reader_state') == SNAPSHOT_MISSING:
            return {}
        for key in ('state', 'checked', 'passed'):
            if status.get('published_' + key) is not None:
                status[key] = status['published_' + key]
        return status

    def diagnostic_rows(self, limit=None):
        """Latest usable measurements of the selected profile, bounded by address."""
        limit = self.DIAGNOSTIC_ROWS if limit is None else max(0, int(limit))
        if not limit:
            return []
        status = self._diagnostic_status()
        conn = self.read_connection()
        if conn is None:
            return []
        with closing(conn):
            profile = diagnostic_read.select_profile(conn, self.data, status)
            return [row for row in diagnostic_read.iter_latest(conn, profile, limit) if row is not None]

    def _diagnostic_report(self, lang=None, *, sample=0):
        """Stream a single read snapshot into the funnel, retaining only bundle examples."""
        status = self._diagnostic_status()
        examples = []
        coverage = dict(rows_total=0, sampled=0, skipped_invalid=0, truncated=False,
                        diagnostic_scope='none')
        conn = self.read_connection()
        with closing(conn) if conn is not None else nullcontext():
            profile = diagnostic_read.select_profile(conn, self.data, status)
            if status.get('reader_state') == SNAPSHOT_BROKEN:
                coverage['diagnostic_scope'] = 'broken'
            elif profile:
                coverage['diagnostic_scope'] = 'published' if status.get('profile') else 'local'
                status['profile'] = profile
            elif conn is not None and conn.execute('SELECT 1 FROM results LIMIT 1').fetchone():
                coverage['diagnostic_scope'] = 'ambiguous'
            if conn is not None and profile:
                total, = conn.execute('SELECT COUNT(DISTINCT proxy) FROM results WHERE profile=?',
                                      (profile,)).fetchone()
                coverage.update(rows_total=total, truncated=total > self.DIAGNOSTIC_ROWS)

            def records():
                for row in diagnostic_read.iter_latest(conn, profile, self.DIAGNOSTIC_ROWS):
                    if row is None:
                        coverage['skipped_invalid'] += 1
                        continue
                    coverage['sampled'] += 1
                    if len(examples) < sample:
                        examples.append(row)
                    yield row

            funnel, zero, losses = self.diagnostic_funnel(records(), status, lang)
        if not profile or (not coverage['sampled'] and (coverage['rows_total'] or not status.get('published'))):
            zero = None
        return status, coverage, examples, funnel, zero, losses

    def diagnostic_funnel(self, rows=None, status=None, lang=None):
        """The run as counters, plus the one sentence that says what to do.

        `lang` reaches `explain_zero` as well as the loss list: without it the
        summary and the action came out in the *terminal* language while the
        line around them was in the page's, so a Russian page could read
        "The job ended with an error / Действие:".
        """
        from . import diagnostics as diag
        rows = self.diagnostic_rows() if rows is None else rows
        status = self._diagnostic_status() if status is None else status
        funnel = diag.build_funnel(rows, status=status)
        zero = diag.explain_zero(funnel, lang=lang)
        losses = [{'stage': stage, 'code': code, 'count': count,
                   'title': diag.code_title(code, lang), 'action': diag.code_action(code, lang)}
                  for stage, code, count in funnel.losses()[:12]]
        return funnel, zero, losses

    def diagnostics_view(self, query=None):
        """Counters of the last run, and an action for every lost address."""
        from . import diagnostics as diag
        query = query or {}
        lang = str((query.get('lang') or [''])[0] or '')[:2] or None
        status, coverage, _, funnel, zero, losses = self._diagnostic_report(lang)
        known = []
        for code in {item['code'] for item in losses} | ({zero.code} if zero else set()):
            if not code or not diag.is_known_code(code):
                continue
            known.append({'code': code, 'stage': diag.code_stage(code),
                          'title': diag.code_title(code, lang), 'action': diag.code_action(code, lang)})
        return dict(
            stages=[{'stage': stage, **counters.to_dict()}
                    for stage, counters in funnel.stages.items()
                    if counters.entered or counters.lost],
            terminal=dict(funnel.terminal), verdicts=dict(funnel.verdicts),
            attribution=dict(funnel.attribution), totals=dict(funnel.totals),
            set_state=funnel.set_state, stop_reason=funnel.stop_reason,
            entry=funnel.entry(), lost=funnel.lost_total(),
            zero=zero.to_dict() if zero is not None else None,
            zero_text=zero.render(lang) if zero is not None else None,
            losses=losses, codes=known,
            **coverage,
            health=diag.health_report(
                version=PRODUCT_VERSION, schema_version=self.schema_version(),
                scope=dataclass_as_dict(self.snapshot_scope(status)),
                profile=status.get('profile'), max_age_seconds=status.get('max_age_seconds'),
            ).to_dict(),
            environment=diag.local_environment(),
        )

    def schema_version(self):
        """`user_version` of the local database, or None when there is none."""
        conn = self.read_connection()  # a scalar read needs no row factory
        if conn is None:
            return None
        try:
            row = conn.execute('PRAGMA user_version').fetchone()
        except sqlite3.Error:
            return None
        finally:
            with suppress(sqlite3.Error):
                conn.close()
        return int(row[0]) if row else None

    def diagnostic_needles(self):
        """Every live secret of this process, for the canary sweep.

        The bundle is built from stored rows, and the stored form of a
        credential is a vault reference, not the value -- but "the schema does
        not hold it" is not the same proof as "the package does not carry it",
        so the finished payload is swept for these strings and refused if any
        of them survives.  The check is mechanical and runs on every save.
        """
        needles = {str(self.token), str(self.gateway_token)}
        conn = self.read_connection()
        if conn is not None:
            try:
                for (reference,) in conn.execute('SELECT secret_ref FROM accesses'):
                    if reference:
                        needles.add(str(reference))
            except sqlite3.Error:
                pass
            finally:
                with suppress(sqlite3.Error):
                    conn.close()
        return sorted(needles)

    def diagnostics_bundle(self, payload):
        """Save exactly the reviewed document, without rereading a changed profile."""
        from . import diagnostics as diag
        from . import sourcedesk
        payload = payload or {}
        action = str(payload.get('action') or 'preview')
        if action == 'save' and 'text' in payload:
            text = payload['text']
            if not isinstance(text, str) or not text.strip():
                raise ValueError('Пустой диагностический пакет. Обновите предпросмотр.')

            def unique_object(pairs):
                obj = dict(pairs)
                if len(obj) != len(pairs):
                    raise ValueError
                return obj

            try:
                document = json.loads(text, object_pairs_hook=unique_object, parse_constant=_invalid_constant)
            except (ValueError, RecursionError):
                raise ValueError('Проверьте JSON в предпросмотре пакета.') from None
            if not isinstance(document, dict):
                raise ValueError('Диагностический пакет должен быть объектом JSON.')
            if not text.endswith('\n'):
                text += '\n'
            rows = document.get('rows')
            items = rows.get('items') if isinstance(rows, dict) else None
            sampled = len(items) if isinstance(items, list) else 0
            total = rows.get('total') if isinstance(rows, dict) else None
            total = max(total, sampled) if type(total) is int else sampled
            notes = []
        else:
            status, coverage, rows, funnel, zero, _ = self._diagnostic_report(sample=diag.DEFAULT_BUNDLE_SAMPLE)
            try:
                bundle = diag.build_bundle(status=status, rows=rows, row_total=coverage['rows_total'],
                                           funnel=funnel, zero=zero)
            except (diag.ActionableError, ValueError, TypeError) as exc:
                raise ValueError('Не удалось собрать диагностический пакет: %s' % exc) from None
            document = bundle.payload
            text = bundle.to_json()
            sampled, total = bundle.sample_size, bundle.total_size
            notes = [note.to_dict() for note in bundle.redactions]

        # Edits and server-generated previews pass the same check before any write.
        needles = self.diagnostic_needles()
        if sourcedesk.find_secret_leaks(document, needles):
            raise ValueError('Пакет содержит секрет и не сохранён.')
        response = dict(redactions=notes, sample=sampled, total=total, truncated=sampled < total,
                        text=text, canary_clean=True, canary_checked=len(needles))
        if action != 'save':
            return dict(response, saved=False, preview=bundle.preview(), describe=bundle.describe())

        name = str(payload.get('name') or '').strip()
        if not self.BUNDLE_NAME.fullmatch(name):
            raise ValueError('Имя файла пакета: латиница, цифры, «-», «_» или «.», оканчивается на .json.')
        target = self.data/'diagnostics'/name
        try:
            with self.mutex:
                core.atomic(target, text)
        except OSError as exc:
            raise ValueError('Не удалось записать пакет: %s' % exc) from None
        return dict(response, saved=True, name=name, path=str(target), bytes=len(text.encode('utf-8')))

    # --- jobs --------------------------------------------------------
    #
    # `jobs.py` keeps a durable job, its items, structured progress and a
    # gapless event stream per job.  None of it had a route: the page showed
    # the worker log, so "пауза" was a word in a text box and the counters a
    # regex over it.  Everything below is read from the store, never parsed
    # out of a line of text.

    def job_store(self, workbench):
        return workbench.jobs()

    @staticmethod
    def job_event_page(conn, job_id, query):
        """Browse saved events by sequence. Never copy raw event data into the UI."""
        from . import diagnostics, jobs

        if not job_id or len(query.get('id', [])) != 1:
            raise ValueError('Укажите одно задание.')
        if not conn.execute('SELECT 1 FROM job WHERE id=?', (job_id,)).fetchone():
            raise ValueError('Задание не найдено.')
        kinds = ('job.state', 'job.progress', 'job.checkpoint', 'item.observation', 'item.verdict', 'item.state')
        # A payload can contain a user note, an address or an arbitrary log
        # message. Read only the state transition, and validate it below.
        transition = """CASE WHEN type IN ('job.state','item.state','item.verdict')
            AND length(CAST(data_json AS BLOB)) <= 65536 AND json_valid(data_json) THEN
            CASE WHEN type='job.state' THEN json_extract(data_json,'$.to')
                 WHEN type IN ('item.state','item.verdict') THEN json_extract(data_json,'$.state')
            END END"""
        filters = {
            'all': '1',
            'state': "type='job.state'",
            'verdict': "type='item.verdict'",
            'issues': f"""(code NOT IN ('OK','','complete','want_reached','recheck_passing')
                OR {transition} IN ('paused','failed','timed_out','partial','cancelled','blocked','unreachable'))""",
        }
        selected = query.get('event_filter', ['all'])
        if len(selected) != 1 or selected[0] not in filters:
            raise ValueError('Некорректный фильтр событий.')
        direction = [key for key in ('before', 'after') if key in query]
        if len(direction) > 1:
            raise ValueError('Выберите одно направление просмотра.')
        forward = direction == ['after']
        params = [job_id]
        predicate = filters[selected[0]]
        anchor = 0
        if direction:
            raw = query[direction[0]]
            if len(raw) != 1 or not re.fullmatch(r'[0-9]{1,16}', raw[0]) or int(raw[0]) > 2**53 - 1:
                raise ValueError('Некорректный номер события.')
            predicate += ' AND seq>?' if forward else ' AND seq<?'
            anchor = int(raw[0])
            params.append(anchor)
        limit = 50
        order = 'ASC' if forward else 'DESC'
        records = conn.execute(f"""SELECT seq, at, type, code, {transition}
            FROM job_event WHERE job_id=? AND {predicate} ORDER BY seq {order} LIMIT ?""",
                               (*params, limit + 1)).fetchall()
        more = len(records) > limit
        records = records[:limit]
        if forward:
            records.reverse()
        rows = []
        public = {jobs.CODE_OK, jobs.CODE_INTERRUPTED, jobs.CODE_OBSOLETE_MEMBERSHIP,
                  'complete', 'want_reached', 'recheck_passing', 'stopped', 'E_SCHEDULE_PAUSED'}
        for seq, at, kind, code, state in records:
            if not isinstance(code, str) or not (
                    code in public or diagnostics.is_known_code(code) or re.fullmatch(r'HTTP_[345][0-9]{2}', code)):
                code = 'UNKNOWN'
            states = jobs.JOB_STATES if kind == 'job.state' else jobs.ITEM_STATES
            rows.append(dict(seq=seq, at=at if type(at) in (float, int) and 0 < at < 8640000000000 else None,
                             type=kind if kind in kinds else 'other', code=code,
                             state=state if state in states else None))
        # A non-zero cursor points to the boundary event on the page just
        # visited. Zero requests the oldest page, without earlier neighbours.
        return dict(events=rows, filter=selected[0],
                    newer=more if forward else bool(anchor and rows),
                    older=bool(anchor and rows) if forward else more)

    @staticmethod
    def _add_schedule_progress(store, job, progress):
        from . import jobs as jobs_module
        if not jobs_module.schedule_deferrals(job):
            return
        execution = {}
        if job.state != 'queued':
            execution = (store.checkpoint(job.id, 'execution') or {}).get('state') or {}
            if not isinstance(execution, dict):
                return
            if job.state == 'running' and execution.get('queue_seq') != progress.get('last_seq'):
                return
        progress.update(jobs_module.schedule_deferrals(job, execution))

    @staticmethod
    def _forecast(store, job, progress):
        if job.kind != 'run':
            return None
        # The job row, event cursor and counters share the caller's read transaction.
        return store._run_eta_snapshot(job, progress=progress)

    def run_forecast(self, job_id):
        """Refresh one selected job without reloading pages of jobs and events."""
        from . import jobs as jobs_module
        if not job_id or len(job_id) > 128:
            raise ValueError
        conn = self.read_connection()
        if conn is None:
            raise ValueError
        with closing(conn):
            store = jobs_module.JobStore(conn)
            try:
                job = store.job(job_id)
                progress = store.progress(job_id).to_json()
                self._add_schedule_progress(store, job, progress)
                return dict(id=job_id, detail=progress, forecast=self._forecast(store, job, progress))
            except (jobs_module.JobError, KeyError) as exc:
                raise ValueError from exc

    def jobs_view(self, query=None):
        """Page through recent or paused jobs without creating a database on launch."""
        from . import jobs as jobs_module
        query = query or {}
        timeline = query.get('timeline', [''])
        if len(timeline) != 1 or timeline[0] not in ('', 'recent', 'page'):
            raise ValueError('Некорректный режим просмотра событий.')
        summary = query.get('summary') == ['paused']
        if summary and timeline[0]:
            raise ValueError('Запросите журнал или сводку по отдельности.')
        state = (query.get('state') or [''])[0] or None
        if state not in (None, 'paused'):
            raise ValueError('Неизвестный фильтр заданий.')
        offset = int((query.get('offset') or ['0'])[0])
        if not 0 <= offset <= 2**31 - 1:
            raise ValueError('Некорректная страница заданий.')
        wanted = str((query.get('id') or [''])[0] or '')
        after = str((query.get('after') or ['0'])[0] or '0')
        try:
            after_seq = max(0, int(after))
        except (TypeError, ValueError):
            after_seq = 0
        body = dict(paused=0, running=False)
        if not summary:
            body.update(jobs=[], selected=wanted or None, events=[], cursor=after_seq,
                        states=jobs_state_names(), offset=0, total=0, page_size=50)
        conn = self.read_connection()
        if conn is None:
            if timeline[0] and (wanted or timeline[0] == 'page'):
                raise ValueError('Задание не найдено.')
            return body
        with closing(conn):
            if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job'").fetchone():
                if timeline[0] and (wanted or timeline[0] == 'page'):
                    raise ValueError('Задание не найдено.')
                return body
            if timeline == ['page']:
                return self.job_event_page(conn, wanted, query)
            counts = dict(conn.execute('SELECT state, count(*) FROM job GROUP BY state'))
            body.update(paused=counts.get('paused', 0), running=bool(counts.get('running')))
            if summary:
                return body
            store = jobs_module.JobStore(conn)
            total = counts.get(state, 0) if state else sum(counts.values())
            limit = body['page_size']
            offset = min(offset, max(0, total - 1) // limit * limit)
            body.update(offset=offset, total=total)
            for job in store.jobs(state=state, limit=limit, offset=offset, newest_first=True):
                progress = None
                try:
                    progress = store.progress(job.id).to_json()
                except (sqlite3.Error, ValueError, KeyError):
                    progress = None
                summary_row = dict(id=job.id, kind=job.kind, state=job.state,
                                   collection_id=job.collection_id, profile_id=job.profile_id,
                                   profile_revision=job.profile_revision, created_at=job.created_at,
                                   started_at=job.started_at, finished_at=job.finished_at, progress=progress)
                if progress is not None and 'quarantine_skipped' in job.scope.filters:
                    self._add_schedule_progress(store, job, progress)
                if job.cli_owned:
                    summary_row['cli_owned'] = True
                if timeline == ['']:
                    summary_row.update(idempotency_key=job.idempotency_key, scope=job.scope.to_json())
                body['jobs'].append(summary_row)
            if wanted:
                if timeline == ['recent']:
                    body['timeline'] = self.job_event_page(conn, wanted, query)
                    body['detail'] = store.progress(wanted).to_json()
                    selected_job = store.job(wanted)
                    self._add_schedule_progress(store, selected_job, body['detail'])
                    if selected_job.kind == 'run':
                        body['forecast'] = self._forecast(store, selected_job, body['detail'])
                    return body
                try:
                    body['detail'] = store.progress(wanted).to_json()
                    self._add_schedule_progress(store, store.job(wanted), body['detail'])
                except Exception:  # noqa: BLE001 - an unknown id is a message, not a crash
                    body['detail'] = None
                try:
                    body['items'] = [item.to_json() for item in store.items(wanted, limit=200)]
                except Exception:  # noqa: BLE001
                    body['items'] = []
                body['events'] = [event.to_json() for event in store.events(wanted, after_seq=after_seq)]
                if body['events']:
                    body['cursor'] = body['events'][-1]['seq']
        return body

    def job_action(self, payload):
        """Pause, resume, cancel or retry one job, with the state it reached."""
        from . import jobrunner, jobs as jobs_module
        payload = payload or {}
        job_id = str(payload.get('id') or '').strip()
        action = str(payload.get('action') or '').strip()
        if action == 'recover':
            # A CLI worker can be alive even when its heartbeat is old. Use
            # the same exclusive writer lock as the background recovery path.
            try:
                with exclusive_lock(self.data/'workbench.lock'), core.Workbench(self.data) as workbench:
                    store = self.job_store(workbench)
                    report = store.recover()
                    return dict(action=action, recovery=report.to_json(),
                                jobs=[dict(id=item.id, kind=item.kind, state=item.state)
                                      for item in store.jobs(limit=50, newest_first=True)])
            except (RuntimeError, jobs_module.JobError) as exc:
                raise ValueError(str(exc)) from None
        if not job_id:
            raise ValueError('Укажите задание.')
        with core.Workbench(self.data) as workbench:
            store = self.job_store(workbench)
            try:
                if action in ('resume', 'retry') and store.job(job_id).cli_owned:
                    raise ValueError('Для продолжения повторите исходную команду run в терминале.')
                if action in ('resume', 'retry') and store.job(job_id).scope.filters.get('interactive_recheck'):
                    raise ValueError('Область изменилась: обновите таблицу и повторите действие.')
                if action == 'pause':
                    job = store.pause(job_id, reason_code=str(payload.get('reason') or '') or None)
                elif action == 'resume':
                    job = store.resume(job_id, expected_seq=payload.get('expected_seq'))
                elif action == 'cancel':
                    job = store.cancel(job_id, reason_code=str(payload.get('reason') or '') or None)
                elif action == 'retry':
                    job = store.retry(job_id)
                else:
                    raise ValueError('Неизвестное действие с заданием: ' + (action or '—'))
                progress = store.progress(job.id).to_json()
                if action in ('resume', 'retry'):
                    jobrunner.notify_queued(workbench.db_path, job)
            except jobs_module.JobError as exc:
                raise ValueError(str(exc) or 'Задание отклонило действие.') from None
        return dict(action=action, id=job.id, state=job.state, progress=progress,
                    job=dict(id=job.id, kind=job.kind, state=job.state,
                             started_at=job.started_at, finished_at=job.finished_at))

    # --- desktop layer -----------------------------------------------
    #
    # `desktop.py` runs the menu bar, the single instance, the login item and
    # sleep/wake, and it keeps a journal of what it did.  The interface had no
    # route to any of it, so a user whose application was already running, or
    # who wanted it to start at login, had no way to see or change that from
    # where everything else is done.  The tokens in the instance record are
    # never read here: they are the control channel, not page content.

    def desktop_layout(self):
        from . import desktop
        try:
            return desktop.resolve_layout()
        except (desktop.DesktopError, OSError):
            return None

    def desktop_view(self):
        """What the background layer is, what it did and how it is set up."""
        from . import desktop
        from . import scheduler as scheduler_module
        body = dict(available=False, instance=None, autostart=None, journal=[],
                    environment=None, power=None, frozen=desktop.frozen())
        layout = self.desktop_layout()
        if layout is None:
            body['error'] = 'Фоновый слой на этой платформе недоступен.'
            return body
        body['available'] = True
        body['layout'] = layout.as_dict()
        # The interface can be pointed at a different folder with `--data`
        # than the one the background layer resolves.  Saying so is honest;
        # quietly reading another folder's journal would not be.
        body['layout_matches_interface'] = Path(layout.data).resolve() == self.data.resolve()
        with suppress(Exception):
            body['environment'] = desktop.describe_environment(layout)
        with suppress(Exception):
            body['autostart'] = dataclass_as_dict(desktop.autostart_status(layout))
        with suppress(Exception):
            instance = desktop.read_instance(layout)
            # `Instance` carries the control token and the control address:
            # they are how a second launch reaches this process, and a page
            # has no business holding either.
            body['instance'] = dict(pid=instance.pid, url=instance.url,
                                    started_at=instance.started_at, tray_pid=instance.tray_pid,
                                    version=instance.version, platform=instance.platform) \
                if instance is not None else None
        with suppress(Exception):
            body['journal'] = [dict(item) for item in desktop.read_journal(layout, limit=40)]
        with suppress(Exception):
            # Sleep, wake and the network are what the background layer exists
            # for; the identity of the current path is what it reacts to.
            body['power'] = scheduler_module.read_system_signal().to_dict()
            body['network'] = list(desktop.network_fingerprint())
        return body

    def desktop_action(self, payload):
        """Turn the login item on or off -- the only write here, and explicit."""
        from . import desktop
        payload = payload or {}
        action = str(payload.get('action') or '').strip()
        layout = self.desktop_layout()
        if layout is None:
            raise ValueError('Фоновый слой на этой платформе недоступен.')
        if action not in ('autostart-on', 'autostart-off'):
            raise ValueError('Неизвестное действие с фоновым слоем: ' + (action or '—'))
        try:
            if action == 'autostart-on':
                status = desktop.enable_autostart(layout)
            else:
                status = desktop.disable_autostart(layout)
        except (desktop.DesktopError, OSError) as exc:
            raise ValueError(str(exc) or 'Не удалось изменить автозапуск.') from None
        with suppress(Exception):
            desktop.journal(layout, 'gui.autostart', enabled=bool(status.enabled))
        return dict(action=action, autostart=dataclass_as_dict(status))

    def close(self):
        from . import network_trust_panel, host_vpn_panel
        host_vpn_panel.close(self)
        network_trust_panel.close(self)
        if getattr(self, 'vpn_lab', None) is not None:
            self.vpn_lab.close()
        if getattr(self, 'system_proxy', None) is not None:
            self.system_proxy.close()
        self.live_state.close()
        if getattr(self, '_country_pages', None) is not None:
            self._country_pages.close()
        if getattr(self, '_stability_pages', None) is not None:
            self._stability_pages.close()
        with self.mutex:
            self._gateway_closing = True
            self._pending_rechecks.cancel()
            lab, self._group_lab = getattr(self, '_group_lab', None), None
            if lab is not None:
                lab.close()
            groups, self.group_ports = getattr(self, 'group_ports', None), None
            if groups is not None:
                groups.close()
            if getattr(self, 'gateway', None) is not None:
                with suppress(ValueError):
                    self.stop_gateway()
        if getattr(self, 'version_notice', None) is not None:
            self.version_notice.close()
        if getattr(self, 'vpn_preview', None) is not None:
            self.vpn_preview.close()
        if getattr(self, 'personal', None) is not None:
            self.personal.close()
        self.stop()
        if self._job_runner is not None:
            self._job_runner.stop()
            self._job_runner = None
        if self._key_manager is not None:
            with suppress(sqlite3.Error, OSError):
                self._key_manager.conn.close()
            self._key_manager = None
        self._import_plans = []
        with self._publication_lock:
            self._publication_cache = (None, None)
        process = self.process
        if process and hasattr(process, 'wait'):
            try:
                process.wait(timeout=30)
            except (subprocess.TimeoutExpired, OSError):
                if hasattr(process, 'terminate'):
                    with suppress(OSError):
                        process.terminate()
                try:
                    process.wait(timeout=10)
                except (subprocess.TimeoutExpired, OSError):
                    # A worker stuck in native I/O must not keep the GUI lock forever.
                    if hasattr(process, 'kill'):
                        with suppress(OSError):
                            process.kill()
                        with suppress(subprocess.TimeoutExpired, OSError):
                            process.wait(timeout=5)
        # A terminated process can still have a pending completion callback.
        # Let it write the job record before another instance opens this folder.
        if self._wait_thread is not None and self._wait_thread is not threading.current_thread():
            self._wait_thread.join(timeout=5)
        with suppress(OSError):
            (self.data/'gui-selection.json').unlink(missing_ok=True)
        self.instance_lock.close()


# A closed list of public assets. User data and reports require the session token.
DEMO_DIR = ROOT / 'demo'
if not DEMO_DIR.is_dir() and (ROOT.parent / 'pyproject.toml').is_file():
    DEMO_DIR = ROOT.parent / 'docs'
UI_ASSETS = {
    **{f'/{name}.js': (ROOT / 'ui' / f'{name}.js', 'text/javascript')
       for name in ('bootstrap', 'source-compare', 'start-guide', 'quick-start', 'check-plan', 'quality-report', 'quality-changes', 'quality', 'compare',
                    'personal', 'share-report', 'alerts', 'thresholds', 'selection', 'providers',
                    'gateway-traffic', 'gateway-connections', 'local-failures', 'gateway-lan', 'client-examples', 'developer-export', 'region-options', 'issue-report', 'version-notice', 'desktop-updates', 'glossary',
                    'group-ports', 'allowlist-from-usage', 'attempt-report', 'network-trust',
                    'collection-find', 'desktop-batch', 'scrapoxy-import', 'archive-panel',
                    'workspace-panel', 'outage-retry', 'renewal-panel',
                    'phone-control', 'grants-panel', 'host-vpn', 'wireguard-panel', 'purchase-claim',
                    'personal-ca-panel', 'observe-panel', 'device-replacement',
                    'tray-settings', 'blocklist-panel', 'error-help', 'connection-review', 'tailnet-panel',
                    'profile-gallery', 'provider-comparison', 'eco', 'vpn-preview', 'device-invite', 'rtc-review', 'reachability', 'system-proxy', 'vpn-lab', 'encrypted-views',
                    'provider-trial', 'region-report', 'redirect-review')},
    '/privacy.md': (DEMO_DIR / 'privacy.md', 'text/plain'),
    '/privacy.ru.md': (DEMO_DIR / 'privacy.ru.md', 'text/plain'),
    '/demo.html': (DEMO_DIR / 'demo.html', 'text/html'),
    '/demo.js': (DEMO_DIR / 'demo.js', 'text/javascript'),
    '/demo.css': (DEMO_DIR / 'demo.css', 'text/css'),
}


_OWNER_PANELS = {
    '/api/tailnet-panel': 4096, '/api/connection-review': 256 * 1024,
    '/api/wireguard-panel': 8192,
    '/api/host-vpn': 1024, '/api/provider-invoice': 2 * 1024 * 1024,
    '/api/purchase-claim': 8192,
    '/api/personal-ca-panel': 65536, '/api/device-replacement': 16384,
    '/api/observe-panel': 384 * 1024, '/api/tray-settings': 4096,
    '/api/signed-gallery': 2 * 1024 * 1024, '/api/blocklist-panel': 4 * 1024 * 1024,
    '/api/desktop-batch': 32 * 1024, '/api/collection-find': 16384,
    '/api/archive-panel': 16384, '/api/workspace-panel': 384 * 1024,
    '/api/scrapoxy-import': 4 * 1024 * 1024, '/api/outage-retry': 16384,
    '/api/provider-ledger': 16384, '/api/renewal-panel': 4096,
    '/api/phone-control': 16384, '/api/grants-panel': 16384,
}
_OWNER_JSON_LIMITS = {
    **_OWNER_PANELS,
    '/api/fetch': 16384, '/api/system-proxy': 16384, '/api/vpn-lab': 16384,
    '/api/developer-export': 16384, '/api/region-options': 1024 * 1024,
    '/api/personal/provider-reset-pages': 4096,
    '/api/personal/attempt-report': 4096,
    '/api/personal/check-progress': 1024, '/api/personal/check-resume': 32768,
    '/api/personal/pair-default': 16384,
    '/api/personal/check-forget': 1024, '/api/personal/reference-store': 16384, '/api/network-trust': 16384,
    '/api/attempt-report': 4096, '/api/allowlist-from-usage': 128 * 1024,
    '/api/gallery-bundle': 1400000, '/api/proposal-sample': 16384,
}
_ENCRYPTED_VIEWS = {'/api/views/encrypted-preview': False, '/api/views/encrypted-import': True}
_MARK_ROUTES = {'/api/results/marks-preview': False, '/api/results/marks-apply': True}
_SELECTION_ROUTES = {'/api/collections/from-selection-preview': False, '/api/collections/from-selection': True}
_INVALID_SELECTION = 'Проверьте название коллекции, выбранные измерения и число адресов.'
_INVALID_TARGET_QUERY = 'Проверьте параметры диагностики сервисов.'


# Offline reports run inside srcdoc, so their two fixed stylesheets must
# satisfy both their own policy and the embedding page's policy.
_GUI_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self' "
    "'sha256-4n4EPS6PpPo+pQjjBkjDcKY2JFCMTXmxk049NKoaGMU=' "
    "'sha256-Jm1Nu6sVV8la13RwIdnw1sHMKlV6KEq8le9o9qxv+q0='; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


class Handler(BaseHTTPRequestHandler):
    server_version = f'{PRODUCT_ID}/{PRODUCT_VERSION}'

    def log_message(self, *args):
        pass

    @property
    def app(self):
        return self.server.app

    # Answers a browser repolls twice a second: an unchanged state is a hash
    # the client revalidates with If-None-Match, so an idle bench costs the
    # server a digest and crosses the wire as an empty 304, and large
    # compressible answers ride gzip instead of raw bytes.
    COMPRESSIBLE = frozenset(('application/json', 'text/html', 'text/javascript', 'text/css'))

    def respond(self, code, payload, mime='application/json; charset=utf-8', *, etag=None, cache='no-store',
                attachment=None, result_count=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode()
        if etag and self.etag_matches(etag):
            return self.not_modified(etag, cache)
        self.send_response(code)
        self.send_header('Content-Type', mime)
        self.send_header('Cache-Control', cache)
        if attachment is not None:
            self.send_header('Content-Disposition', f'attachment; filename="{attachment}"')
            self.send_header('X-Result-Count', str(result_count))
        if etag:
            self.send_header('ETag', f'"{etag}"')
            self.send_header('Vary', 'Accept-Encoding')
        body = payload
        if (len(payload) >= 1024 and mime.split(';')[0].strip() in self.COMPRESSIBLE
                and 'gzip' in (self.headers.get('Accept-Encoding') or '')):
            body = gzip.compress(payload, 6)
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(body)))
        # A tab can close between the request and a background response.
        # Never try to report a read error over the already closed connection.
        try:
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            self.close_connection = True

    def end_headers(self):
        # A reviewed single-use iframe may reach the exact observer URLs.
        # Do not let its policy survive into the next keep-alive response.
        self.send_header('Content-Security-Policy', self.__dict__.pop('_review_csp', _GUI_CSP))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Referrer-Policy', 'same-origin')
        super().end_headers()

    def etag_matches(self, etag):
        header = self.headers.get('If-None-Match')
        if not header:
            return False
        for candidate in header.split(','):
            candidate = candidate.strip()
            if candidate == '*' or candidate.removeprefix('W/').strip('"') == etag:
                return True
        return False

    def not_modified(self, etag, cache='no-cache'):
        self.send_response(304)
        self.send_header('Cache-Control', cache)
        self.send_header('ETag', f'"{etag}"')
        self.send_header('Content-Length', '0')
        try:
            self.end_headers()
        except ConnectionError:
            self.close_connection = True

    def serve_static(self, source, mime, *, substitutions=()):
        """A UI file with a content ETag: reloads revalidate instead of resending."""
        content = source.read_bytes()
        for old, new in substitutions:
            content = content.replace(old.encode(), new.encode())
        etag = hashlib.sha1(content).hexdigest()[:24]
        return self.respond(200, content, mime, etag=etag, cache='no-cache')

    def _manage_views(self, payload=_MISSING):
        try:
            result = self.app.manage_views(payload)
        except ViewManagementError as exc:
            return self.respond(400 if exc.code == 'unsafe_view' else 409, dict(code=exc.code, error=str(exc)))
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            return self.respond(400, dict(error='Проверьте параметры и сохранённый список представлений.'))
        except OSError:
            return self.respond(500, dict(error='Не удалось прочитать или сохранить представления.'))
        return self.respond(200, result)

    def _browser_request(self):
        # Fetch supplies these metadata headers itself. A cross-origin form,
        # navigation, preflight or embedded resource cannot start a session.
        return (self.headers.get_all('Sec-Fetch-Site') == ['same-origin']
                and self.headers.get_all('Sec-Fetch-Mode') == ['same-origin']
                and self.headers.get_all('Sec-Fetch-Dest') == ['empty']
                and self.headers.get_all('X-Workbench-Request') == ['gui']
                and (self.command != 'POST' or 'Origin' in self.headers))

    def _browser_pass(self, nonce):
        # No cookies: every loopback port would receive the same cookie.
        # Each tab gets its own proof, valid only until this GUI restarts.
        signature = hmac.new(self.app.token.encode(), ('gui:' + nonce).encode(), 'sha256')
        return nonce + '.' + signature.hexdigest()

    def allowed(self, auth=True):
        expected = f'127.0.0.1:{self.server.server_port}'
        if self.client_address[0] != '127.0.0.1' or self.headers.get_all('Host') != [expected]:
            self.respond(403, dict(error='Неверный адрес приложения.'))
            return False
        if self.headers.get_all('Origin') not in (None, ['http://' + expected]):
            self.respond(403, dict(error='Запрос с другого сайта отклонён.'))
            return False
        if not auth:
            return True
        direct = self.headers.get_all('X-Workbench-Token', [])
        passes = self.headers.get_all('X-Workbench-Session', [])
        scoped = self.headers.get_all('X-Workbench-Fetch-Token', [])
        if scoped:
            if (self.command == 'POST' and self.path == '/api/fetch' and not direct and not passes
                    and 'Origin' not in self.headers and len(scoped) == 1 and self.app.owner_fetch is not None
                    and self.app.owner_fetch.accepts_token(scoped[0])):
                return True
            self.respond(403, dict(code='session_required'))
            return False
        if len(direct) == 1 and not passes and direct[0].isascii() and secrets.compare_digest(direct[0], self.app.token):
            return True
        if (not direct and len(passes) == 1 and self._browser_request()
                and re.fullmatch(r'[0-9a-f]{32}\.[0-9a-f]{64}', passes[0])
                and secrets.compare_digest(passes[0], self._browser_pass(passes[0][:32]))):
            return True
        self.respond(403, dict(error='Обновите страницу приложения.', code='session_required'))
        return False

    def do_HEAD(self):
        """Public launch identity for a second local instance. Grants no access."""
        if not self.allowed(auth=False):
            return
        instance = getattr(self.server, 'gui_instance', None)
        if self.path == '/' and instance:
            self.send_response(200)
            self.send_header('X-Workbench-Instance', instance)
        else:
            self.send_response(404)
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def do_GET(self):
        path = urlsplit(self.path)
        # Language packs are public static strings (no user data) and are loaded
        # via a plain <script> tag, which cannot carry the session header.
        public = (path.path in ('/', '/app.js', '/style.css', '/favicon.ico', '/connection-review-frame')
                  or path.path in UI_ASSETS or path.path.startswith('/i18n/'))
        if not self.allowed(auth=not public):
            return
        try:
            if path.path == '/connection-review-frame':
                from .connection_review import serve_frame
                return serve_frame(self)
            if path.path == '/':
                content = (ROOT/'ui/index.html').read_text(encoding='utf-8')
                content = content.replace('__PRODUCT_VERSION__', PRODUCT_VERSION)
                content = inject_source_compare(content)
                content = append_source_compare_script(content)
                if self._host_vpn_enabled():
                    content = content.replace('</head>', f'<script src="/host-vpn.js" data-host-vpn-platform="{sys.platform}" defer></script></head>')
                    if sys.platform == 'linux':
                        content = content.replace('</head>', '<script src="/wireguard-panel.js" defer></script></head>')
                        content = content.replace('</head>', '<script src="/tailnet-panel.js" defer></script></head>')
                if getattr(self.app, 'vpn_lab', None) is not None:
                    content = content.replace('</head>', '<script src="/vpn-lab.js" defer></script></head>')
                if getattr(self.app, 'system_proxy', None) is not None:
                    content = content.replace('</head>', '<script src="/system-proxy.js" defer></script></head>')
                if self.app.vpn_preview is not None:
                    content = content.replace('</head>', '<script src="/device-invite.js" defer></script>'
                                              '<script src="/rtc-review.js" defer></script>'
                                              '<script src="/reachability.js" defer></script>'
                                              '<script src="/vpn-preview.js" defer></script>'
                                              '<script src="/phone-control.js" defer></script>'
                                              '<script src="/grants-panel.js" defer></script>'
                                              '<script src="/observe-panel.js" defer></script>'
                                              '<script src="/device-replacement.js" defer></script>'
                                              '<script src="/network-trust.js" defer></script></head>')
                # Asset URLs carry their file mtime: a changed style.css/app.js
                # produces a new URL, so browsers never serve a stale copy.
                try:
                    style_v = str(int((ROOT/'ui/style.css').stat().st_mtime))
                    js_v = str(int((ROOT/'ui/app.js').stat().st_mtime))
                except OSError:
                    style_v = js_v = PRODUCT_VERSION
                content = content.replace('__STYLE_V__', style_v).replace('__JS_V__', js_v)
                return self.respond(200, content.encode(), 'text/html; charset=utf-8')
            if path.path in UI_ASSETS:
                source, mime = UI_ASSETS[path.path]
                return self.serve_static(source, mime + '; charset=utf-8')
            if path.path.startswith('/i18n/'):
                # Lazy-loaded UI language packs: ui/i18n/<code>.js.
                # The code is validated strictly, so no path parts can escape ui/i18n.
                code = path.path[len('/i18n/'):-3] if path.path.endswith('.js') else ''
                if not re.fullmatch(r'[a-z]{2,3}(-[A-Za-z]{2,4})?', code or ''):
                    return self.respond(404, dict(error='Нет такого языкового пакета.'))
                pack = ROOT/'ui'/'i18n'/(code + '.js')
                if not pack.is_file():
                    return self.respond(404, dict(error='Нет такого языкового пакета.'))
                return self.serve_static(pack, 'text/javascript; charset=utf-8')
            if path.path == '/app.js':
                return self.serve_static(ROOT/'ui'/'app.js', 'text/javascript; charset=utf-8',
                                         substitutions=(('__PRODUCT_VERSION__', PRODUCT_VERSION),))
            if path.path == '/style.css':
                return self.serve_static(ROOT/'ui'/'style.css', 'text/css; charset=utf-8')
            if path.path == '/favicon.ico':
                return self.respond(204, b'')
            if path.path == '/api/settings':
                return self.respond(200, self.app.settings())
            if path.path == '/api/geoip':
                return self.respond(200, self.app.geo_status())
            if path.path == '/api/defaults':
                return self.respond(200, defaults())
            if path.path == '/api/state/stream':
                return self.app.live_state.serve(self)
            if path.path == '/api/state':
                etag, payload = gui_live.encode_state(self.app.state())
                return self.respond(200, payload, etag=etag)
            query = parse_qs(path.query)
            if path.path in ('/api/results', '/api/results/matrix'):
                # Preserve blank duplicates on strict single-value fields.
                for key, values in parse_qs(path.query, keep_blank_values=True).items():
                    if key in ('network_type', 'stable_only'):
                        query[key] = values
            if path.path == '/api/quality':
                return self.respond(200, quality.dashboard(self.app, query))
            if path.path == '/api/results':
                return self.respond(200, self.app.results(query))
            if path.path == '/api/results/matrix':
                return self.respond(200, self.app.matrix(query))
            if path.path == '/api/exports/reports':
                return self.respond(200, dict(reports=exportsvc.list_export_reports(self.app.data / 'exports')))
            if path.path == '/api/exports/compare':
                pair = self.query_body(parse_qs(path.query, keep_blank_values=True))
                result = exportsvc.compare_export_reports(self.app.data / 'exports',
                                                          pair.get('before', ''), pair.get('after', ''))
                if result is None:
                    return self.respond(404, dict(error=tr('Отчёт экспорта недоступен.',
                                                            'An export report is unavailable.')))
                return self.respond(200, result)
            if path.path == '/api/events':
                return self.respond(200, self.app.events(query))
            if path.path == '/api/annotations':
                return self.respond(200, dict(entries=self.app.annotation_state(),
                                              tags=self.app.tags_in_use()))
            if path.path == '/api/views':
                return self.respond(200, dict(views=self.app.saved_views()))
            if path.path == '/api/views/manage':
                if path.query:
                    return self.respond(400, dict(error='Для списка представлений параметры не нужны.'))
                return self._manage_views()
            if path.path == '/api/history':
                # The undo descriptor is internal: the page needs to know that
                # an action can be reversed, not how.
                limits = parse_qs(path.query, keep_blank_values=True).get('limit')
                if limits is not None:
                    if (len(limits) != 1 or not re.fullmatch(r'[0-9]+', limits[0])
                            or not 1 <= int(limits[0]) <= HISTORY_LIMIT):
                        raise ValueError(f'Размер журнала должен быть от 1 до {HISTORY_LIMIT}.')
                    limit = int(limits[0])
                    return self.respond(200, dict(entries=self.app.public_history(limit), limit=limit))
                return self.respond(200, dict(entries=self.app.public_history(20)))
            if path.path == '/api/result-detail':
                proxy = query.get('proxy', [''])[0]
                return self.respond(200, self.app.detail(proxy))
            if path.path == '/api/source-catalog':
                return self.respond(200, self.app.source_view(query))
            if path.path == '/api/collections':
                return self.respond(200, self.app.collections(query))
            if path.path == '/api/collections/compare':
                options = parse_qs(path.query, keep_blank_values=True)
                return self.respond(200, self.app.compare_collections(options))
            if path.path == '/api/collections/members':
                options = parse_qs(path.query, keep_blank_values=True)
                if any(len(options.get(key, ())) > 1 for key in ('limit', 'offset', 'q', 'overlap')):
                    raise ValueError('Укажите каждый параметр страницы только один раз.')
                return self.respond(200, self.app.collection_members(
                    {key: values[0] for key, values in options.items()}))
            if path.path == '/api/service-catalog':
                return self.respond(200, self.app.catalog(query))
            if path.path == '/api/service-catalog/set':
                return self.respond(200, self.app.service_set_detail(
                    {'set': query.get('set', [''])[0]}))
            if path.path.startswith('/api/source-catalog/'):
                source_id = path.path[len('/api/source-catalog/'):]
                return self.respond(200, self.app.source_row(source_id))
            if path.path == '/api/sources/scope':
                return self.respond(200, self.app.scope_exclusions(query))
            if path.path == '/api/sources/compare':
                return self.respond(200, self.app.source_comparison(self.query_body(query)))
            if path.path == '/api/sources/update-status':
                return self.respond(200, self.app.catalog_update_status())
            if path.path == '/api/api-keys':
                # The administrator secret never travels in a URL: the page
                # posts it to /api/api-keys/list.  A GET lists what needs no key.
                return self.respond(200, self.app.keys_view({}))
            if path.path == '/api/import/batches':
                return self.respond(200, self.app.import_batches(query))
            if path.path in ('/api/import/history', '/api/import/history/report',
                             '/api/import/history/rejections.csv'):
                options = parse_qs(path.query, keep_blank_values=True)
                if path.path.endswith('.csv'):
                    content, count = self.app.import_history(options, csv=True)
                    return self.respond(200, content, 'text/csv; charset=utf-8',
                                        attachment='import-issues.csv', result_count=count)
                return self.respond(200, self.app.import_history(options, report=path.path.endswith('/report')))
            if path.path == '/api/pools':
                return self.respond(200, self.app.pools_view(query))
            if path.path == '/api/schedules':
                return self.respond(200, self.app.schedules_view(query))
            if path.path == '/api/gateway/options':
                return self.respond(200, self.app.gateway_options())
            if path.path == '/api/gateway/traffic':
                return self.respond(200, self.app.gateway_traffic())
            if path.path == '/api/group-ports':
                return self.respond(200, self.app.groups().status(include_dns=True))
            if path.path == '/api/version-notice':
                return self.respond(200, self.app.version_notice.status())
            if path.path == '/api/diagnostics':
                return self.respond(200, self.app.diagnostics_view(query))
            if path.path == '/api/jobs/forecast':
                if set(query) != {'id'} or len(query['id']) != 1:
                    return self.respond(400, dict(code='invalid_request'))
                try:
                    data = self.app.run_forecast(query['id'][0])
                except ValueError:
                    return self.respond(404, dict(code='not_found'))
                return self.respond(200, data)
            if path.path == '/api/jobs':
                return self.respond(200, self.app.jobs_view(query))
            if path.path == '/api/desktop':
                return self.respond(200, self.app.desktop_view())
            if path.path == '/api/maintenance/cleanup-preview':
                return self.respond(200, self.app.cleanup_preview_view())
            if path.path == '/api/maintenance/retention-preview':
                return self.respond(200, self.app.retention_preview_view(self.query_body(query)))
            if path.path.startswith('/api/download/'):
                name = path.path.rsplit('/', 1)[1]
                if name not in DOWNLOADS:
                    return self.respond(404, dict(error='Файл не найден.'))
                # Stream exports so a large JSON does not fill server memory.
                # Defect 5: no writer lock here.  The generation is resolved once
                # and the file is immutable, so a concurrent publication cannot
                # mix two snapshots and a running scan cannot block the download.
                snapshot, status = self.app._publication()
                if not status or not status.get('published'):
                    return self.respond(409, dict(error='Нет опубликованного снимка экспорта.'))
                if status.get('state') == 'error':
                    return self.respond(409, dict(error='Снимок экспорта завершился ошибкой.'))
                empty_at_publish = (status.get('empty_export') is True and status.get('exported') == 0)
                if status.get('stale') and not (empty_at_publish and name in EMPTY_SAFE_DOWNLOADS):
                    return self.respond(410, dict(error='Снимок экспорта устарел; выполните перепроверку.'))
                try:
                    target = core.export_file(self.app.data/'exports', name, generation=snapshot.generation)
                    with target.open('rb') as handle:
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/octet-stream')
                        self.send_header('Content-Length', str(os.fstat(handle.fileno()).st_size))
                        self.send_header('Content-Disposition', f'attachment; filename="{name}"')
                        self.send_header('Cache-Control', 'no-store')
                        self.end_headers()
                        while chunk := handle.read(DOWNLOAD_CHUNK):
                            self.wfile.write(chunk)
                except ConnectionError:
                    self.close_connection = True
                except OSError:
                    return self.respond(409, dict(error='Файл снимка недоступен; выполните проверку заново.'))
                return
            self.respond(404, dict(error='Не найдено.'))
        except ValueError as exc:
            # A rejected control is a message with an action in it, not a
            # generic "try again".
            message = str(exc) if str(exc) and not str(exc).startswith(('0x', 'not')) else \
                'Неверные параметры запроса.'
            self.respond(400, dict(error=message))
        except (OSError, sqlite3.Error):
            self.respond(400, dict(error='Не удалось прочитать данные. Повторите после завершения операции.'))
        except (apikeys.ApiKeyError, schema.DbError) as exc:
            self.respond(400, dict(error=str(exc) or 'Операция отклонена.'))
        except (KeyError, TypeError, AttributeError, IndexError, RecursionError,
                OverflowError) as exc:
            # A row the reader could not build is a reported error, not a
            # dropped connection.  The GET handler named only ValueError, so a
            # stored NULL or a malformed field raised past every handler, the
            # thread died mid-response and the client saw a protocol error
            # instead of a sentence it could show.
            self.respond(400, dict(error='Не удалось прочитать данные: %s'
                                   % (type(exc).__name__,)))

    def query_body(self, query):
        """Query parameters as a payload, for the reads that take options.

        Every value is a list because `parse_qs` says so; the first one is the
        only one a single-valued option can have, and a repeated one is the
        caller's mistake rather than something to guess at.
        """
        body = {}
        for name, values in (query or {}).items():
            if not isinstance(values, (list, tuple)) or not values:
                continue
            text = values[0]
            if text in ('true', 'false'):
                body[name] = text == 'true'
            elif text.lstrip('-').isdigit():
                body[name] = int(text)
            else:
                body[name] = text
        return body

    def discard_body(self):
        """Read an unused request body, or close the connection if it cannot be read.

        Answering before the body is read leaves it in the socket: on a kept-alive
        connection it would be parsed as the next request, and on Windows closing
        a socket with unread data resets it, so the client sees a connection
        abort instead of the refusal.
        """
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            length = -1
        if 0 < length <= MAX_BODY:
            self.rfile.read(length)
        elif length != 0:
            self.close_connection = True

    def _check_plan(self, payload):
        # Accept only the unsaved settings needed for a review. No access to
        # the user's source catalog, list of addresses or current job.
        if not isinstance(payload, dict) or payload.keys() - _PLAN_FIELDS:
            return self.respond(400, _invalid_plan())
        for field in _PLAN_FIELDS:
            if field not in payload:
                return self.respond(400, _invalid_plan(field))
        judge = payload['anonymity']
        if (not isinstance(judge, dict) or judge.keys() != {'judge_url'}
                or not isinstance(judge['judge_url'], str)):
            return self.respond(400, _invalid_plan('anonymity'))
        targets = payload['targets']
        if not _valid_target_list(targets):
            return self.respond(400, _invalid_plan('targets'))
        for index, target in enumerate(targets):
            if not isinstance(target, dict) or target.keys() - _TARGET_FIELDS:
                return self.respond(400, _invalid_plan('targets', index))
            if 'url' not in target:
                return self.respond(400, _invalid_plan('url', index))
        try:
            base = defaults()
            try:
                normalized = validate(dict(base, **payload))
            except _PLAN_ERRORS:
                return self.respond(400, _plan_error_location(payload, base))
            result = check_plan.review(normalized)
        except _PLAN_ERRORS:
            return self.respond(400, _invalid_plan())
        return self.respond(200, result)

    def _target_response(self, reader, payload):
        try:
            result = reader(payload)
        except ViewManagementError as exc:
            return self.respond(409, dict(code=exc.code, error=str(exc)))
        except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
            return self.respond(400, dict(error=_INVALID_TARGET_QUERY))
        return self.respond(200, result)

    def _encrypted_views(self, path, payload):
        from . import settings_transfer as transfer
        apply = _ENCRYPTED_VIEWS[path]
        fields = {'encrypted', 'password', 'selected'}
        if apply:
            fields.update(('preview_token', 'confirm'))
        invalid = dict(code='invalid_transfer', error='Invalid encrypted transfer.')
        if (self.path != path or type(payload) is not dict or set(payload) != fields
                or type(payload.get('encrypted')) is not str or type(payload.get('password')) is not str
                or not 12 <= len(payload['password']) <= 1024
                or apply and (payload['confirm'] is not True or type(payload['preview_token']) is not str)):
            return self.respond(400, invalid)
        encoded = payload['encrypted']
        if not 0 < len(encoded) <= 4 * ((transfer.MAX_JSON + transfer.OVERHEAD + 2) // 3):
            return self.respond(400, invalid)
        if not self.app._view_transfer.acquire(blocking=False):
            return self.respond(409, dict(code='transfer_busy', error='Transfer in progress.'))
        try:
            raw = base64.b64decode(encoded, validate=True)
            if base64.b64encode(raw).decode('ascii') != encoded:
                raise ValueError
            result = transfer.merge_views(self.app, raw, payload['password'], selected=payload['selected'],
                                          preview_token=payload.get('preview_token'), confirm=apply)
        except ViewsImportChanged:
            code, result = 409, dict(code='stale_preview', error='Review the selection again.')
        except (transfer.TransferError, ValueError, UnicodeError, TypeError, RecursionError, OverflowError):
            code, result = 400, invalid
        except (OSError, RuntimeError):
            code, result = 500, dict(code='transfer_failed', error='Could not import saved views.')
        else:
            code = 200
        finally:
            self.app._view_transfer.release()
        return self.respond(code, result)

    def _host_vpn_enabled(self):
        return (sys.platform in ('darwin', 'linux') and os.environ.get('PROXY_WORKBENCH_HOST_VPN') == '1'
                and self.server.server_address[0] == '127.0.0.1')

    def _owner_panel(self, path, payload):
        """Keep desktop-only operations behind the owner session and strict JSON reader."""
        from .vpn_exits import VpnError
        from .outage_retry import RetryError
        from .renewal_panel import RenewalPanelError
        if not isinstance(payload, dict):
            return self.respond(400, dict(code='invalid_request'))
        if path in ('/api/phone-control', '/api/grants-panel', '/api/device-replacement',
                    '/api/observe-panel') and self.app.vpn_preview is None:
            return self.respond(404, dict(code='disabled'))
        # Fixed imports also make the optional handlers visible to frozen desktop builds.
        if path == '/api/collection-find':
            from .collection_find import handler
        elif path == '/api/desktop-batch':
            from .desktop_batch import handler
        elif path == '/api/wireguard-panel':
            if sys.platform != 'linux' or not self._host_vpn_enabled():
                return self.respond(404, dict(code='disabled'))
            from .wireguard_panel import handler
        elif path == '/api/tailnet-panel':
            if sys.platform != 'linux' or not self._host_vpn_enabled():
                return self.respond(404, dict(code='disabled'))
            from .tailnet_panel import handler
        elif path == '/api/connection-review':
            from .connection_review import handler
        elif path == '/api/observe-panel':
            if (isinstance(payload, dict) and 'display_addresses' in payload
                    and self.server.server_address[0] != '127.0.0.1'):
                return self.respond(404, dict(code='disabled'))
            if (isinstance(payload, dict) and payload.get('action') in ('pair-review', 'pair-before', 'pair-ready', 'pair-after')
                    and not self._host_vpn_enabled()):
                return self.respond(404, dict(code='disabled'))
            from .observe_panel import handler
        elif path == '/api/device-replacement':
            from .device_replacement import handler
        elif path == '/api/personal-ca-panel':
            from .personal_ca_panel import handler
        elif path == '/api/tray-settings':
            from .tray_settings import handler
        elif path == '/api/signed-gallery':
            from .signed_gallery_panel import handler
        elif path == '/api/blocklist-panel':
            from .blocklist_panel import handler
        elif path == '/api/host-vpn':
            if not self._host_vpn_enabled():
                return self.respond(404, dict(code='disabled'))
            from .host_vpn_panel import handler
        elif path == '/api/provider-invoice':
            from .provider_invoice import handler
        elif path == '/api/purchase-claim':
            from .purchase_claim import handler
        elif path == '/api/provider-ledger':
            from .provider_ledger import handler
        elif path == '/api/scrapoxy-import':
            from .scrapoxy_import import handler
        elif path == '/api/archive-panel':
            from .archive_panel import handler
        elif path == '/api/workspace-panel':
            from .workspace_panel import handler
        elif path == '/api/outage-retry':
            from .outage_retry import handler
        elif path == '/api/renewal-panel':
            from .renewal_panel import handler
        elif path == '/api/phone-control':
            from .phone_control import handler
        elif path == '/api/grants-panel':
            from .grants_panel import handler
        else:
            return self.respond(404, dict(code='unavailable'))
        try:
            result = handler(self.app, payload)
        except (VpnError, personal.PersonalError, RetryError, RenewalPanelError) as exc:
            code = exc.code
            if not isinstance(code, str) or not re.fullmatch('[a-zA-Z][a-zA-Z0-9_]{0,63}', code):
                code = 'unavailable'
            error = 'Import refused.' if path == '/api/scrapoxy-import' else 'Cannot complete this operation.'
            return self.respond(400 if code == 'invalid_request' else 409, dict(code=code, error=error))
        except Exception:
            # Parser errors and storage exceptions may contain private access data.
            return self.respond(503, dict(code='unavailable'))
        return self.respond(200, result)

    def _strict_post(self, path):
        # A duplicate field must never silently change the requested scope or edit.
        def unique_object(pairs):
            obj = dict(pairs)
            if len(obj) != len(pairs):
                raise ValueError
            return obj

        if path in _OWNER_JSON_LIMITS and (self.path != path or 'Transfer-Encoding' in self.headers
                or len(self.headers.get_all('Content-Length', [])) != 1
                or len(self.headers.get_all('Content-Type', [])) != 1
                or not re.fullmatch('[0-9]{1,10}', self.headers.get('Content-Length', ''))
                or self.headers.get_content_type() != 'application/json'):
            self.close_connection = True
            return self.respond(400, dict(code='invalid_request'))
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if path in _OWNER_JSON_LIMITS and length > _OWNER_JSON_LIMITS[path]:
                self.close_connection = True
                return self.respond(413, dict(code='invalid_request'))
            if length > (1024 if path in ('/api/gateway/connections', '/api/results/local-failures', '/api/results/local-explanation') else MAX_BODY):
                self.close_connection = True
                return self.respond(413, dict(error='Слишком большой запрос.'))
            if length <= 0:
                raise ValueError
            payload = json.loads(self.rfile.read(length), object_pairs_hook=unique_object)
        except (ValueError, RecursionError, OverflowError):
            self.close_connection = True
            if path in _OWNER_JSON_LIMITS or path in ('/api/source-proposal', '/api/redirect-review') or path in _ENCRYPTED_VIEWS:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            if path == '/api/check-plan':
                return self.respond(400, _invalid_plan())
            if path == '/api/results/target-issues':
                return self.respond(400, dict(error=_INVALID_TARGET_QUERY))
            if path in _MARK_ROUTES:
                return self.respond(400, dict(error=_INVALID_MARKS))
            if path in _SELECTION_ROUTES:
                return self.respond(400, dict(error=_INVALID_SELECTION))
            return self.respond(400, dict(error='Проверьте период и коллекцию.'))
        if path in _OWNER_PANELS:
            return self._owner_panel(path, payload)
        if path == '/api/proposal-sample':
            try:
                reply = self.app.proposal_samples.action(self.app, payload)
            except Exception:
                return self.respond(409, dict(code='sample_unavailable'))
            return self.respond(200, reply)
        if path == '/api/network-trust':
            from . import network_trust_panel
            from .vpn_exits import VpnError
            if self.app.vpn_preview is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = network_trust_panel.action(self.app, payload)
            except VpnError as exc:
                return self.respond(400 if exc.code == 'invalid_request' else 409, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, reply)
        if path in ('/api/allowlist-from-usage', '/api/attempt-report'):
            from . import allowlist_from_usage, attempt_report
            service = allowlist_from_usage if path == '/api/allowlist-from-usage' else attempt_report
            try:
                reply = service.action(self.app, payload)
            except (allowlist_from_usage.UsageError, attempt_report.ReportError) as exc:
                status = 409 if exc.code in ('gateway_changed', 'gateway_unavailable', 'measurement_unavailable') else 400
                return self.respond(status, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, reply)
        if path in ('/api/region-options', '/api/developer-export'):
            from . import developer_export, region_options
            service = region_options if path == '/api/region-options' else developer_export
            try:
                reply = service.action(self.app, payload)
            except (region_options.PresetError, developer_export.DeveloperExportError) as exc:
                status = 409 if exc.code in ('revision_changed', 'gateway_unavailable') else 400
                return self.respond(status, dict(code=exc.code))
            except Exception:
                return self.respond(503, dict(code='unavailable'))
            return self.respond(200, reply)
        if path == '/api/vpn-lab':
            from .vpn_lab_runtime import Busy
            lab = getattr(self.app, 'vpn_lab', None)
            if lab is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = lab.action(payload)
            except ValueError:
                return self.respond(400, dict(code='invalid_request'))
            except Busy:
                return self.respond(409, dict(code='invalid_transition'))
            except Exception:
                return self.respond(503, dict(code='guest_unconfirmed'))
            return self.respond(200, reply)
        if path == '/api/system-proxy':
            from .system_proxy import ProxyError
            if getattr(self.app, 'system_proxy', None) is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = self.app.system_proxy_action(payload)
            except ValueError:
                return self.respond(400, dict(code='invalid_request'))
            except ProxyError as exc:
                return self.respond(409, dict(code=str(exc)))
            except Exception:
                return self.respond(503, dict(code='switch_failed'))
            return self.respond(200, reply)
        if path == '/api/fetch':
            from .owner_fetch import OwnerFetchError
            if self.app.owner_fetch is None:
                return self.respond(404, dict(code='disabled'))
            try:
                reply = self.app.owner_fetch.submit(payload, self.app.groups)
            except OwnerFetchError as exc:
                status = {'invalid_request':400, 'scope_refused':403, 'busy':409,
                          'group_changed':409, 'group_unavailable':409, 'service_pause':429,
                          'timeout':504, 'signer_unavailable':503}.get(exc.code, 502)
                return self.respond(status, dict(code=exc.code))
            except Exception:
                return self.respond(502, dict(code='fetch_failed'))
            return self.respond(200, reply)
        if path in ('/api/browser-groups', '/api/group-network-lab'):
            from . import browser_groups, group_network_lab, group_ports
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                if path == '/api/group-network-lab':
                    result = self.app.group_network_lab().desktop(payload)
                elif payload == {'action': 'list'}:
                    result = dict(groups=browser_groups.selections(self.app.groups(), labels=True))
                elif (payload.get('action') == 'export' and 'selection' in payload
                      and not set(payload) - {'action', 'selection', 'include_exit'}
                      and type(payload.get('include_exit', False)) is bool):
                    result = browser_groups.document(self.app.groups(), payload['selection'],
                                                     include_exit=payload.get('include_exit', False))
                else:
                    return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            except (browser_groups.BrowserGroupsError, group_ports.GroupPortError,
                    group_network_lab.GroupNetworkLabError) as exc:
                return self.respond(400, dict(code=exc.code, error='Group operation unavailable.'))
            except (OSError, sqlite3.Error, RuntimeError, TypeError, ValueError, OverflowError):
                return self.respond(409, dict(code='unavailable', error='Refresh the selected group.'))
            return self.respond(200, result)
        if path == '/api/redirect-review':
            from . import redirect_report
            if self.path != path or not self.app._redirect_review.acquire(blocking=False):
                return self.respond(400, dict(code='invalid_request', error='Cannot compare these files.'))
            try:
                result = redirect_report.desktop(payload)
            except (TypeError, ValueError, RecursionError, OverflowError) as exc:
                # The input may contain private cookies and URLs. Only fixed
                # parser codes may leave this process, never exception text.
                code = exc.args[0] if exc.args and type(exc.args[0]) is str else None
                if code not in redirect_report.DESKTOP_ERRORS:
                    code = 'invalid_request'
                return self.respond(400, dict(code=code, error='Cannot compare these files.'))
            finally:
                self.app._redirect_review.release()
            return self.respond(200, result)
        if path in _ENCRYPTED_VIEWS:
            return self._encrypted_views(path, payload)
        if path == '/api/results/local-explanation':
            from . import local_explanation, local_failures
            # This route accepts only an existing saved attempt. It cannot
            # choose a binary, supply a prompt or include a free-form reason.
            if (self.path != path or type(payload) is not dict
                    or set(payload) not in ({'job_id', 'item', 'attempt', 'lang'},
                                            {'job_id', 'item', 'attempt', 'lang', 'backend', 'model'})
                    or ('backend' in payload and (payload['backend'] != 'ollama'
                        or not isinstance(payload['model'], str)
                        or not local_explanation.valid_ollama_model(payload['model'])))
                    or payload['lang'] not in ('en', 'ru')):
                return self.respond(400, dict(code='invalid_request', error='Invalid request.'))
            if not self.app._local_explanation.acquire(blocking=False):
                return self.respond(409, dict(code='explanation_busy', error='An explanation is in progress.'))
            try:
                lang = payload.pop('lang')
                engine = {k: payload.pop(k) for k in ('backend', 'model') if k in payload}
                conn = self.app.read_connection()
                with closing(conn) if conn is not None else nullcontext():
                    attempt = local_failures.explain(conn, payload)
                # The read snapshot is closed before any model can start.
                evidence = local_explanation.from_saved_attempt(attempt)
                if evidence is None:
                    return self.respond(409, dict(code='attempt_unavailable', error='No supported failure.'))
                code, category = evidence
                result = local_explanation.desktop(
                    dict(action='explain', code=code, category=category, lang=lang, **engine)
                )
            except local_failures.LocalFailureError as exc:
                return self.respond(400 if exc.code == 'invalid_request' else 409,
                                    dict(code=exc.code, error='Check result unavailable.'))
            except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError):
                return self.respond(409, dict(code='explanation_unavailable', error='Explanation unavailable.'))
            finally:
                self.app._local_explanation.release()
            return self.respond(200, result)
        if path == '/api/results/local-failures':
            from . import local_failures
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                conn = self.app.read_connection()
                with closing(conn) if conn is not None else nullcontext():
                    if 'item' in payload or 'attempt' in payload:
                        data = local_failures.explain(conn, payload)
                    elif payload:
                        data = local_failures.build(conn, payload)
                    else:
                        data = local_failures.recent(conn)
            except local_failures.LocalFailureError as exc:
                return self.respond(400 if exc.code == 'invalid_request' else 409,
                                    dict(error='Check results unavailable.', code=exc.code))
            except (OSError, sqlite3.Error, ValueError, TypeError, RecursionError, OverflowError):
                return self.respond(409, dict(error='Check results unavailable.', code='job_unavailable'))
            return self.respond(200, data)
        if path == '/api/gateway/connections':
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                result = self.app.gateway_connections(payload)
            except ValueError:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            except (OSError, RuntimeError):
                return self.respond(503, dict(error='Gateway unavailable.', code='unavailable'))
            return self.respond(200, result)
        if path in ('/api/issue-report', '/api/source-proposal', '/api/version-notice', '/api/eco', '/api/profile-gallery', '/api/gallery-bundle', '/api/group-ports'):
            if self.path != path or type(payload) is not dict:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            if path == '/api/source-proposal':
                from . import issue_report
                try:
                    result = issue_report.source_proposal(self.app, payload)
                except ValueError:
                    return self.respond(400, dict(error='Invalid public source.', code='invalid_source'))
                except Exception:
                    # The transport exception can carry a private URL or a path.
                    return self.respond(503, dict(error='Preview unavailable.', code='unavailable'))
                return self.respond(200, result)
            if path in ('/api/profile-gallery', '/api/gallery-bundle'):
                from . import gallery_bundle, profile_gallery
                try:
                    service = gallery_bundle if path == '/api/gallery-bundle' else profile_gallery
                    result = service.desktop(self.app, payload)
                except profile_gallery.GalleryError as exc:
                    code = {profile_gallery.E_GALLERY_CONFIRM: 'changed',
                            profile_gallery.E_GALLERY_SHADOW: 'conflict'}.get(exc.code, 'invalid_request')
                    return self.respond(400 if code == 'invalid_request' else 409,
                                        dict(error='Profile not installed.', code=code))
                except (ValueError, sqlite3.Error, schema.DbError, RuntimeError, OSError):
                    return self.respond(409, dict(error='Profile unavailable.', code='unavailable'))
                return self.respond(200, result)
            if path == '/api/group-ports':
                from . import group_ports
                try:
                    result = self.app.groups().action(payload, include_dns=True)
                except group_ports.GroupPortError as exc:
                    return self.respond(400, dict(error='Group port request failed.', code=exc.code))
                return self.respond(200, result)
            if path == '/api/eco':
                from . import eco
                try:
                    result = eco.action(self.app, payload)
                except ValueError:
                    return self.respond(400, dict(error='Invalid power settings.', code='invalid_request'))
                return self.respond(200, result)
            if path == '/api/issue-report':
                from . import issue_report
                if payload:
                    return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
                return self.respond(200, issue_report.preview(self.app))
            try:
                reply = self.app.version_notice.action(payload)
            except ValueError:
                return self.respond(400, dict(error='Invalid update settings.', code='invalid_request'))
            return self.respond(200, reply)
        if path.startswith('/api/personal/'):
            if self.path != path:
                return self.respond(400, dict(error='Invalid request.', code='invalid_request'))
            try:
                if path == '/api/personal/vpn-preview':
                    if self.app.vpn_preview is None:
                        return self.respond(404, dict(code='unavailable'))
                    result = self.app.vpn_preview.action(payload)
                elif (path == '/api/personal/purchase-history' and type(payload) is dict
                      and (payload.get('network_type') or payload.get('public_overlap') is True)):
                    asn = self.app.asn() if payload.get('network_type') else None
                    conn = None
                    if payload.get('public_overlap') is True:
                        with suppress(sqlite3.Error, OSError):
                            conn = self.app.read_connection()
                    with closing(conn) if conn is not None else nullcontext():
                        result = self.app.personal.handle('purchase-history', payload, public_conn=conn,
                                                          asn_lookup=asn.lookup if asn else None)
                elif path == '/api/personal/network-inventory':
                    # Use one private inventory snapshot. The ordinary list and
                    # the aggregate networks report do not expose these rows.
                    from . import network_overlap
                    if type(payload) is not dict or payload:
                        raise personal.PersonalError('invalid_request')
                    result = self.app.personal.handle('list', {})
                    items = result['items']
                    report = network_overlap.inventory(items, self.app.asn())
                    rows = report['rows']
                    if report['truncated'] or len(rows) != len(items):
                        raise personal.PersonalError('unavailable')
                    for item, network in zip(items, rows):
                        if any(item[k] != network[k] for k in ('id', 'revision', 'storage')):
                            raise personal.PersonalError('unavailable')
                        item['network'] = {k: network[k] for k in ('prefix', 'asn', 'shared', 'passed', 'checks')}
                    result['network_inventory'] = True
                elif path == '/api/personal/networks':
                    from . import network_overlap
                    if type(payload) is not dict or set(payload) - {'outcomes'} or type(payload.get('outcomes', False)) is not bool:
                        raise personal.PersonalError('invalid_request')
                    items = self.app.personal.handle('list', {})['items']
                    result = network_overlap.report(items, self.app.asn(), outcomes=payload.get('outcomes', False))
                else:
                    result = self.app.personal.handle(path.removeprefix('/api/personal/'), payload)
                    if path == '/api/personal/vault-lock' and self.app.vpn_preview is not None:
                        from .vpn_wake import interrupt
                        interrupt(self.app, 'vault-lock')
            except personal.PersonalError as exc:
                reply = dict(error='Cannot complete this operation.', code=exc.code)
                retry = getattr(exc, 'retry_at', None)
                if exc.code == 'provider_rate' and type(retry) in (int, float) and 0 < retry <= 253402300799:
                    reply['retry_at'] = retry
                return self.respond(409 if exc.code in ('busy', 'preview_expired', 'stale_trial') else 400, reply)
            except Exception:
                # Vault, transport and parser exceptions may contain credentials.
                return self.respond(409, dict(error='Private list unavailable.', code='unavailable'))
            return self.respond(200, result)
        if path == '/api/check-plan':
            return self._check_plan(payload)
        if path == '/api/results/target-issues':
            return self._target_response(self.app.results_target_issues, payload)
        if path in _SELECTION_ROUTES:
            try:
                result = self.app.collection_from_selection(payload, apply=_SELECTION_ROUTES[path])
            except selection_collection.InvalidSelection:
                return self.respond(400, dict(error=_INVALID_SELECTION))
            except selection_collection.Conflict as exc:
                return self.respond(409, dict(code=exc.code, error=str(exc)))
            except (ViewManagementError, json.JSONDecodeError, UnicodeError, KeyError, TypeError,
                    AttributeError, IndexError, OverflowError, RecursionError):
                error = selection_collection.Conflict()
                return self.respond(409, dict(code=error.code, error=str(error)))
            except (ValueError, RuntimeError, sqlite3.Error, schema.DbError, OSError):
                return self.respond(500, dict(error='Не удалось прочитать базу или сохранить коллекцию. '
                                                    'Проверьте доступ к базе и повторите попытку.'))
            return self.respond(200, result)
        if path in _MARK_ROUTES:
            try:
                result = self.app.results_marks(payload, apply=_MARK_ROUTES[path])
            except (AnnotationChanged, mark_scope.ScopeChanged):
                return self.respond(409, dict(code='marks_changed', error=_MARKS_CHANGED))
            except (ValueError, KeyError, TypeError, AttributeError, IndexError, RecursionError, OverflowError):
                return self.respond(400, dict(error=_INVALID_MARKS))
            except (OSError, sqlite3.Error, schema.DbError):
                return self.respond(500, dict(error='Не удалось прочитать результаты или сохранить пометки и историю.'))
            return self.respond(200, result)
        try:
            result = quality.changes(self.app, payload)
        except quality.InvalidSelection as exc:
            return self.respond(400, dict(error=str(exc)))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
                OSError, RecursionError, OverflowError):
            error = ViewManagementError('snapshot_unavailable')
            return self.respond(409, dict(code=error.code, error=str(error)))
        return self.respond(200, result)

    def do_POST(self):
        bootstrap = self.path == '/api/session'
        if not self.allowed(auth=not bootstrap):
            self.discard_body()
            return
        if bootstrap:
            self.discard_body()
            if not self._browser_request():
                return self.respond(403, dict(error='Обновите страницу приложения.'))
            return self.respond(200, dict(session=self._browser_pass(secrets.token_hex(16))))
        try:
            path = urlsplit(self.path).path
            if (path.startswith('/api/personal/') or path in _OWNER_JSON_LIMITS or path in ('/api/issue-report', '/api/source-proposal', '/api/redirect-review',
                    '/api/browser-groups', '/api/group-network-lab',
                    '/api/version-notice', '/api/eco', '/api/profile-gallery', '/api/group-ports',
                    '/api/gateway/connections', '/api/results/local-failures', '/api/results/local-explanation', '/api/quality/changes', '/api/check-plan', '/api/results/target-issues') or path in _MARK_ROUTES
                    or path in _SELECTION_ROUTES or path in _ENCRYPTED_VIEWS):
                return self._strict_post(path)
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= MAX_BODY:
                self.close_connection = True
                return self.respond(413, dict(error='Слишком большой запрос.'))
            payload = json.loads(self.rfile.read(length))
            if path == '/api/settings':
                return self.respond(200, self.app.save(payload))
            if path == '/api/settings/export':
                return self.respond(200, self.app.export_settings(payload))
            if path == '/api/settings/import-preview':
                return self.respond(200, self.app.settings_import(payload))
            if path == '/api/settings/import':
                try:
                    settings = self.app.settings_import(payload, apply=True)
                except SettingsImportChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                return self.respond(200, settings)
            if path == '/api/start':
                return self.respond(200, self.app.start(payload))
            if path == '/api/sources/prune':
                return self.respond(200, self.app.prune_sources(payload))
            if path == '/api/collections':
                return self.respond(200, self.app.create_collection(payload))
            if path == '/api/collections/members':
                return self.respond(200, self.app.add_collection_members(payload))
            if path == '/api/collections/member-remove':
                return self.respond(200, self.app.remove_collection_member(payload))
            if path == '/api/service-catalog/apply':
                return self.respond(200, self.app.apply_service_set(payload))
            if path == '/api/service-catalog/save':
                return self.respond(200, self.app.save_service_set(payload))
            if path == '/api/service-catalog/delete':
                return self.respond(200, self.app.delete_service_set(payload))
            if path == '/api/service-catalog/update':
                return self.respond(200, self.app.update_service_set(payload))
            if path == '/api/sources/update':
                return self.respond(200, self.app.update_sources(payload))
            if path == '/api/sources/set':
                return self.respond(200, self.app.apply_set(payload))
            if path == '/api/sources/toggle':
                return self.respond(200, self.app.toggle_source(payload))
            if path == '/api/sources/select':
                return self.respond(200, self.app.select_source(payload))
            if path == '/api/sources/remove':
                return self.respond(200, self.app.remove_source(payload))
            if path == '/api/sources/recover':
                return self.respond(200, self.app.recover_source(payload))
            if path == '/api/sources/add':
                return self.respond(200, self.app.add_source_url(payload))
            if path in ('/api/sources/preview', '/api/sources/check'):
                return self.respond(200, self.app.preview_source(payload))
            if path == '/api/sources/exclude-scope':
                return self.respond(200, self.app.exclude_source_scope(payload))
            if path == '/api/sources/scope/clear':
                return self.respond(200, self.app.clear_scope_exclusions(payload))
            if path == '/api/sources/refresh':
                return self.respond(200, self.app.refresh_catalog(payload))
            if path == '/api/geoip/update':
                return self.respond(200, self.app.update_geo())
            if path == '/api/clear-data':
                return self.respond(200, self.app.clear_data())
            if path == '/api/stop':
                return self.respond(200, self.app.stop())
            if path == '/api/test-proxy':
                return self.respond(200, self.app.test_proxy(payload))
            if path == '/api/denylist/add':
                return self.respond(200, self.app.add_denylist(payload))
            if path == '/api/results/fresh-download':
                try:
                    fmt, content, count = self.app.current_results_file(payload)
                except CurrentResultsChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                mime = {'txt': 'text/plain', 'csv': 'text/csv', 'json': 'application/json'}[fmt]
                return self.respond(200, content, mime + '; charset=utf-8',
                                    attachment=f'fresh-results.{fmt}', result_count=count)
            if path == '/api/results/recheck-queue':
                return self.respond(200, self.app.defer_recheck(payload))
            if path == '/api/results/bulk':
                return self.respond(200, self.app.bulk(payload))
            if path == '/api/annotations/export':
                return self.respond(200, self.app.export_annotations(payload))
            if path in ('/api/annotations/import-preview', '/api/annotations/import'):
                try:
                    value = self.app.import_annotations(payload, apply=path == '/api/annotations/import')
                except AnnotationChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                except OSError:
                    return self.respond(500, dict(error='Не удалось сохранить пометки и историю.'))
                return self.respond(200, value)
            if path == '/api/annotations/edit':
                try:
                    return self.respond(200, self.app.edit_annotation(payload))
                except AnnotationChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
            if path == '/api/results/query':
                if not isinstance(payload, dict) or not isinstance(payload.get('query'), dict):
                    raise ValueError('Некорректные условия выборки.')
                return self.respond(200, self.app.results(self.app.query_of(payload['query'])))
            if path in ('/api/result-detail', '/api/result-history'):
                try:
                    result = self.app.exact_detail(payload, history_only=path == '/api/result-history')
                except MeasurementChanged as exc:
                    return self.respond(409, dict(code='measurement_changed', error=str(exc)))
                except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
                    return self.respond(400, dict(error='Проверьте параметры выбранного измерения.'))
                return self.respond(200, result)
            if path == '/api/results/target-health':
                return self._target_response(self.app.results_target_health, payload)
            if path == '/api/views':
                return self.respond(200, self.app.store_view(payload))
            if path == '/api/views/manage':
                return self._manage_views(payload)
            if path == '/api/views/compare':
                try:
                    result = self.app.compare_views(payload)
                except ViewManagementError as exc:
                    return self.respond(400 if exc.code == 'unsafe_view' else 409, dict(code=exc.code, error=str(exc)))
                except (ValueError, KeyError, TypeError, RecursionError, OverflowError, OSError):
                    return self.respond(400, dict(error='Проверьте выбранные представления.'))
                return self.respond(200, result)
            if path == '/api/views/export':
                return self.respond(200, self.app.export_views())
            if path in ('/api/views/import-preview', '/api/views/import'):
                try:
                    result = self.app.views_import(payload, apply=path == '/api/views/import')
                except ViewsImportChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                except OSError:
                    return self.respond(500, dict(error='Не удалось записать представления. Проверьте доступ к папке data.'))
                return self.respond(200, result)
            if path == '/api/views/delete':
                return self.respond(200, self.app.delete_view(payload))
            if path in ('/api/history/undo-preview', '/api/history/undo'):
                try:
                    result = self.app.undo_history(payload, preview=path == '/api/history/undo-preview')
                except AnnotationChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                return self.respond(200, result)
            if path == '/api/gateway/lan/preview':
                return self.respond(200, self.app.preview_gateway_lan())
            if path == '/api/gateway/lan':
                return self.respond(200, self.app.toggle_gateway_lan(payload))
            if path == '/api/gateway/profile':
                return self.respond(200, self.app.local_gateway_profile(payload))
            if path == '/api/gateway/recover':
                return self.respond(200, self.app.recover_gateway(payload))
            if path == '/api/gateway/start':
                return self.respond(200, self.app.start_gateway())
            if path == '/api/gateway/stop':
                return self.respond(200, self.app.stop_gateway())
            if path == '/api/gateway/config':
                return self.respond(200, self.app.gateway_configure(payload))
            if path == '/api/api-keys':
                return self.respond(200, self.app.key_create(payload))
            if path == '/api/api-keys/list':
                return self.respond(200, self.app.keys_view(
                    {'admin_secret': str((payload or {}).get('admin_secret') or '')}))
            if path == '/api/api-keys/bootstrap':
                return self.respond(200, self.app.key_bootstrap(payload))
            if path == '/api/api-keys/action':
                return self.respond(200, self.app.key_action(payload))
            if path in ('/api/import/history/recovery-preview', '/api/import/history/recover'):
                try:
                    result = self.app.recover_import(payload, apply=path.endswith('/recover'))
                except import_history.RecoveryConflict as exc:
                    return self.respond(409, dict(code=exc.code, error=str(exc)))
                except import_history.RecoveryInput as exc:
                    return self.respond(400, dict(error=str(exc)))
                except (ValueError, TypeError, KeyError, AttributeError, IndexError, RuntimeError,
                        OverflowError, sqlite3.Error, schema.DbError, OSError):
                    return self.respond(400, dict(error='Не удалось восстановить адреса. Проверьте отчёт импорта.'))
                return self.respond(200, result)
            if path == '/api/import/preview':
                try:
                    return self.respond(200, self.app.import_preview(payload))
                except importer.ImportProblem as exc:
                    if not payload.get('compact') and 'corrections' not in payload:
                        raise
                    # Parser messages can include a source name or a raw cell.
                    # Expose only a stable code and the adapter's own line number.
                    line = exc.detail.get('line')
                    message = 'Проверьте формат файла и сопоставление колонок.'
                    if exc.code == importer.CODE_SIZE:
                        message = 'Превышен допустимый размер импорта.'
                    elif exc.code == importer.CODE_FIELD:
                        message = 'Проверьте параметры импорта и исправленные адреса.'
                    error = dict(code=exc.code, error=message)
                    if type(line) is int and line > 0:
                        error.update(line=line, error=f'Строка {line}. Проверьте номер строки и новый адрес.')
                    return self.respond(400, error)
            if path in ('/api/import/issues', '/api/import/commit'):
                try:
                    result = (self.app.import_issues(payload) if path == '/api/import/issues'
                              else self.app.import_commit(payload))
                except ImportPreviewChanged as exc:
                    return self.respond(409, dict(error=str(exc)))
                return self.respond(200, result)
            if path == '/api/pools/create':
                return self.respond(200, self.app.pool_create(payload))
            if path == '/api/pools/action':
                return self.respond(200, self.app.pool_action(payload))
            if path == '/api/schedules/action':
                return self.respond(200, self.app.schedule_action(payload))
            if path == '/api/diagnostics/bundle':
                return self.respond(200, self.app.diagnostics_bundle(payload))
            if path == '/api/jobs/action':
                return self.respond(200, self.app.job_action(payload))
            if path == '/api/desktop/action':
                return self.respond(200, self.app.desktop_action(payload))
            if path == '/api/maintenance/cleanup':
                return self.respond(200, self.app.cleanup_apply(payload))
            if path == '/api/maintenance/retention-preview':
                return self.respond(200, self.app.retention_preview_view(payload))
            if path == '/api/maintenance/retention':
                return self.respond(200, self.app.retention_apply(payload))
            if path == '/api/maintenance/backups':
                return self.respond(200, self.app.backups_view())
            if path == '/api/maintenance/backup':
                return self.respond(200, self.app.backup_create())
            if path == '/api/maintenance/restore-preview':
                return self.respond(200, self.app.restore_preview_view(payload))
            if path == '/api/maintenance/restore':
                return self.respond(200, self.app.restore_apply(payload))
            if path == '/api/maintenance/data-path':
                return self.respond(200, self.app.data_path_migrate(payload))
            self.respond(404, dict(error='Не найдено.'))
        except (ValueError, KeyError, TypeError, AttributeError, IndexError,
                RecursionError, OverflowError) as exc:
            message = str(exc) if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError) else 'Проверьте поля настроек.'
            self.respond(400, dict(error=message))
        except (importer.ImportProblem, apikeys.ApiKeyError, schema.DbError) as exc:
            # The modules speak in stable codes; the page needs the sentence,
            # not the code, but it must never see a bare exception class.
            self.respond(400, dict(error=str(exc) or getattr(exc, 'code', '') or
                                   'Операция отклонена.'))
        except sqlite3.Error as exc:
            self.respond(400, dict(error='База данных занята другой операцией: %s' % exc))
        except OSError:
            self.respond(500, dict(error='Не удалось записать настройки. Проверьте доступ к папке data.'))


def make_server(data, port=0, *, execute_jobs=False):
    server = LocalHTTPServer(('127.0.0.1', port), Handler, bind_and_activate=False)
    server.daemon_threads = True
    try:
        if port and sys.platform == 'win32':
            # Windows SO_REUSEADDR can share an occupied port with a different
            # application. Ask for a single owner before binding the fixed port.
            import socket
            server.allow_reuse_address = False
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                server.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        server.server_bind()
        server.server_activate()
        server.app = App(data, execute_jobs=execute_jobs)
        server.app._gui_port = server.server_port
        server.app.version_notice.start()
        with suppress(personal.PersonalError, sqlite3.Error, OSError):
            server.app.personal.sync.start()
    except Exception:
        server.server_close()
        raise
    return server


def _start_gui(args):
    from . import desktop
    port = args.port
    while True:
        try:
            return make_server(args.data, port, execute_jobs=True)
        except OSError as exc:
            # An old gui-address.json alone does not establish that a failed
            # bind belongs to this user or even to this application.
            if (args.data / 'gui-instance.lock').exists() and desktop.interface_holder(args):
                url = desktop.published_url(args)
                if not url:
                    raise SystemExit(desktop.unverified_gui()) from None
                print(tr(f'Приложение уже запущено: {url}',
                         f'The application is already running: {url}'), flush=True)
                if not args.no_browser:
                    webbrowser.open(url)
                return None
            reserved = getattr(exc, 'winerror', None) == 10013
            if not reserved and not gateway_recovery.port_busy(exc):
                raise SystemExit(tr(f'Не удалось запустить интерфейс на 127.0.0.1, порт {port}. '
                                    'Проверьте права на папку данных и разрешение на открытие порта.',
                                    f'Could not start the interface on 127.0.0.1, port {port}. '
                                    'Check access to the data folder and permission to bind the port.')) from None
            if not port:
                raise SystemExit(tr('Система не смогла выделить свободный порт интерфейса на 127.0.0.1.',
                                    'The system could not allocate a free interface port on 127.0.0.1.')) from None
            reason = (tr(f'Система запретила открытие порта интерфейса {port} на 127.0.0.1.',
                         f'The system denied access to interface port {port} on 127.0.0.1.')
                      if reserved else tr(f'Порт интерфейса {port} на 127.0.0.1 занят.',
                                          f'Interface port {port} on 127.0.0.1 is in use.'))
            message = reason + tr(
                f' Освободите порт и повторите запуск с --port {port} или укажите --port 0, '
                'чтобы система выбрала свободный порт.',
                f' Free the port and retry with --port {port} or use --port 0 to let the system choose '
                'an available port.')
            choice = None if args.no_browser else desktop.choose_gui_port(message)
            if choice == 'cancel':
                return None
            if choice == 'free':
                port = 0
            elif choice != 'retry':
                raise SystemExit(message) from None


def main(argv=None):
    utf8_output()
    parser = argparse.ArgumentParser(description=tr(f'Локальный интерфейс {PRODUCT_NAME}', f'{PRODUCT_NAME} local interface'))
    parser.add_argument('--version', action='version', version=f'{PRODUCT_NAME} {PRODUCT_VERSION}')
    parser.add_argument('--data', type=Path, default=paths.default_data())
    parser.add_argument('--port', type=int, default=0,
                        help=tr('порт интерфейса на 127.0.0.1. По умолчанию 0 — выбрать свободный порт',
                                'interface port on 127.0.0.1. Default 0 selects an available port'))
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--api-port', type=int, default=api.DEFAULT_PORT,
                        help=tr('порт локального API для своих программ (только этот компьютер)', 'port of the local API for your programs (this computer only)'))
    parser.add_argument('--no-api', action='store_true', help=tr('не запускать локальное API', 'do not start the local API'))
    parser.add_argument('--gateway-port', type=int, default=gateway.DEFAULT_PORT,
                        help=tr('порт ротирующего прокси (только этот компьютер)', 'port of the rotating proxy (this computer only)'))
    parser.add_argument('--gateway-host', default=os.environ.get('PROXY_WORKBENCH_GATEWAY_HOST', '127.0.0.1'),
                        help=tr('адрес ротирующего прокси; по умолчанию только этот компьютер',
                                'rotating proxy bind address; this computer only by default'))
    parser.add_argument('--lan', action='store_true',
                        help=tr('открыть ротирующий прокси в локальной сети для телефона (явное действие)',
                                'expose the rotating proxy on the local network for a phone (explicit opt-in)'))
    parser.add_argument('--gateway-interface', default=os.environ.get('PROXY_WORKBENCH_GATEWAY_INTERFACE'),
                        help=tr('адрес LAN-адаптера для --lan; без --lan он отвергается, а не игнорируется',
                                'LAN adapter address for --lan; without --lan it is refused, not ignored'))
    parser.add_argument('--gateway-token', default=os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'),
                        help=tr('пароль ротирующего прокси; свой для каждого запуска, не пароль интерфейса',
                                'rotating proxy password; its own per run, never the interface password'))
    parser.add_argument('--no-gateway', action='store_true', help=tr('не запускать ротирующий прокси', 'do not start the rotating proxy'))
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error(tr('--port должен быть от 0 до 65535', '--port must be between 0 and 65535'))
    os.umask(0o077)
    server = _start_gui(args)
    if server is None:
        return
    # This public identifier is independent of the GUI token and changes
    # every time the application obtains the folder lock and starts listening.
    server.gui_instance = secrets.token_hex(16)
    try:
        core.atomic(args.data/'gui-address.json', json.dumps(dict(port=server.server_port, instance=server.gui_instance)))
    except OSError:
        try:
            server.app.close()
        finally:
            server.server_close()
        raise SystemExit(tr('Не удалось сохранить адрес интерфейса. Проверьте права на папку данных.',
                            'Could not save the interface address. Check access to the data folder.')) from None
    url = f'http://127.0.0.1:{server.server_port}/'
    print(tr(f'{PRODUCT_NAME} {PRODUCT_VERSION}: {url}\nНе закрывайте это окно, пока работает приложение. Ctrl+C — закрыть.', f'{PRODUCT_NAME} {PRODUCT_VERSION}: {url}\nKeep this window open while you use the application. Ctrl+C closes it.'), flush=True)
    api_server = None
    if not args.no_api:
        try:
            api_server = api.make_api_server(args.data, '127.0.0.1', args.api_port, execute_jobs=True)
        except (OSError, ValueError):
            print(tr(f'Локальное API не запущено: порт {args.api_port} занят.', f'Local API not started: port {args.api_port} is busy.'), flush=True)
        else:
            server.app.api_url = f'http://127.0.0.1:{api_server.server_port}'
            server.app._api_port = api_server.server_port
            threading.Thread(target=api_server.serve_forever, daemon=True).start()
            # The old line named the deprecated `/proxies` and said nothing about
            # `/v1` or about the key that door needs, so a user who launched the
            # application without arguments was never told how to get in.
            print(tr(f'API для своих программ: {server.app.api_url}/v1 '
                     f'(ключ — на странице «Ключи» в интерфейсе, {url}#keys)',
                     f'API for your programs: {server.app.api_url}/v1 '
                     f'(get a key on the Keys page, {url}#keys)'), flush=True)
            for line in server.app.api_key_banner():
                print(line, flush=True)
    if not args.no_gateway:
        # A saved address or environment variable is not consent to share.
        # Only the explicit --lan invocation applies for this process.
        local = api.is_loopback(args.gateway_host)
        host = args.gateway_host if local and args.gateway_host != 'localhost' else gateway.DEFAULT_HOST
        server.app.gateway_bind = dict(host=host, port=args.gateway_port)
        if not args.lan and (not local or args.gateway_interface):
            print(tr('Доступ из сети выключен. Для включения требуется --lan.',
                     'Network access is off. Use --lan to enable it.'), flush=True)
        gateway_token = args.gateway_token
        if not gateway_token:
            gateway_token = server.app.gateway_token
        try:
            with server.app.mutex:
                if args.lan:
                    addresses = server.app._gateway_addresses()
                    if not addresses:
                        raise ValueError(tr('Не найден адрес частной сети.', 'No private network address is available.'))
                    interface = args.gateway_interface
                    if not interface and not local and args.gateway_host not in ('0.0.0.0', '::', ''):
                        interface = args.gateway_host
                    server.app._open_gateway(addresses, interface=interface, password=gateway_token)
                else:
                    server.app.gateway_token = gateway_token
                    server.app._open_gateway()
        except (OSError, ValueError) as exc:
            print(tr(f'Ротирующий прокси не запущен: {exc}. Проверьте порт и адрес.',
                     f'Rotating proxy not started: {exc}. Check the port and bind address.'), flush=True)
        else:
            gateway_state = server.app.gateway_state()
            print(tr(f'Ротирующий прокси: {gateway_state["address"]} (HTTP и SOCKS5, только TCP)',
                     f'Rotating proxy: {gateway_state["address"]} (HTTP and SOCKS5, TCP only)'), flush=True)
            if gateway_state.get('lan'):
                print(tr(f'Слушает на {gateway_state["listen_host"]}; доступен в локальной сети.',
                         f'Listening on {gateway_state["listen_host"]}; reachable on the local network.'), flush=True)
            if gateway_state['mobile_ready']:
                print(tr('LAN-шлюз включён: QR содержит пароль; разрешите порт в брандмауэре.',
                         'LAN gateway enabled: the QR contains the password; allow the port in the firewall.'), flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if api_server:
            api_server.shutdown()
            api_server.server_close()
        server.app.close()
        server.server_close()


if __name__ == '__main__':
    main()
