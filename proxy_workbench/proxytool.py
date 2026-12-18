#!/usr/bin/env python3
"""Independent public proxy collector and resumable service benchmark."""
from __future__ import annotations

import argparse as argparse  # Re-exported for existing CLI callers.
import asyncio
import contextlib
from contextlib import asynccontextmanager as asynccontextmanager
import csv
import errno
from functools import lru_cache
from itertools import islice as islice
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import random
import re
import shutil as shutil  # Re-exported for callers patching proxytool.shutil.copyfile.
import socket
import sqlite3
import ssl as ssl  # Backward-compatible module attribute.
import stat as stat
import statistics
import sys
import tempfile as tempfile
import time
import zlib
from urllib.parse import (
    urlsplit, urlunsplit as urlunsplit, urljoin as urljoin, parse_qsl as parse_qsl, urlencode as urlencode,
)

import httpx

from .branding import DEFAULT_REQUEST_PROFILE, PRODUCT_VERSION, merge_headers, profile_digest, validate_profile
from .branding import PRODUCT_NAME as PRODUCT_NAME
from .branding import REQUEST_PROFILES as REQUEST_PROFILES
from .reputation import Denylist, local_denial, make_policy, result_allowed, screen_proxy, verdict_blocks
from .maintenance import clear_runtime, exclusive_lock
from . import anonymity
from . import cli_messages
# Preserve existing imports and overrides of the backup commands.
from .cli_backup import (
    _backup_target as _backup_target, _cmd_backup as _cmd_backup, _cmd_backup_cleanup as _cmd_backup_cleanup,
    _cmd_backup_rebind as _cmd_backup_rebind, _cmd_backup_restore as _cmd_backup_restore,
    _retention_policy as _retention_policy,
)
# Preserve existing imports and overrides of the one-off check command.
from .cli_diagnose import (
    _cmd_diagnose as _cmd_diagnose, _diagnose_inputs as _diagnose_inputs, _diagnose_status as _diagnose_status,
)
from .cli_direct import (
    _direct_checks as _direct_checks, _direct_counters as _direct_counters,
    _direct_inputs as _direct_inputs, _direct_result as _direct_result,
    _print_direct_json as _print_direct_json, test_proxies,
)
from . import cli_export
from .cli_export import (
    _SelectionError as _SelectionError, print_proxies, read_selection_file as read_selection_file,
)
# Preserve imports and overrides of management commands and collection lookup.
from .cli_management import (
    MANAGEMENT_COMMANDS, _as_json as _as_json, _busy_collection as _busy_collection,
    _cli_collection_id, _cmd_geo as _cmd_geo, _cmd_import as _cmd_import,
    _cmd_preset as _cmd_preset, _cmd_profile as _cmd_profile, _database_phrase as _database_phrase,
    _import_policy as _import_policy, _print_code as _print_code, _resolve_collection as _resolve_collection,
    active_profile_id as active_profile_id, emit, importer_error as importer_error, management_command,
    pools_error as pools_error, profiles_error as profiles_error, secrets_error as secrets_error,
)
from .cli_parser import (
    EPILOG_EN as EPILOG_EN, EPILOG_RU as EPILOG_RU, _SourcesFile as _SourcesFile,
    _check_arguments, parser,
)
# Preserve existing imports and overrides of the pool commands.
from .cli_pool import (
    POOL_SUBCOMMANDS as POOL_SUBCOMMANDS, _cmd_pool as _cmd_pool,
    _pool_budget as _pool_budget, _pool_watch_text as _pool_watch_text,
)
# Preserve existing imports and overrides of the schedule commands.
from .cli_schedule import (
    _cmd_schedule as _cmd_schedule, _hhmm as _hhmm, parse_window as parse_window, scheduler_error as scheduler_error,
)
# Preserve existing command, completion and report imports.
from .cli_sources import (
    SOURCE_SUBCOMMANDS as SOURCE_SUBCOMMANDS, _cmd_source as _cmd_source, _cmd_source_compare as _cmd_source_compare,
    _cohorts_text as _cohorts_text, _comparison_text as _comparison_text, _percent as _percent,
    _source_command as _source_command, _source_comparison_args as _source_comparison_args,
    _source_comparison_windows as _source_comparison_windows, _source_flag as _source_flag,
    _source_ids_argument as _source_ids_argument, _source_text as _source_text,
    _supplier_text as _supplier_text,
)
from . import core
from . import db as schema
from . import diagnostics
from . import export_files
# Preserve the original import paths for CLI, API and desktop readers.
from .export_files import (EXPORT_GENERATION_RETENTION as EXPORT_GENERATION_RETENTION,
                           export_file as export_file, export_manifest as export_manifest)
from .export_files import (_restore_bytes as _restore_bytes, current_generation_name as current_generation_name,
                           prune_export_generations as prune_export_generations)
from .export_selection import (
    EXPORT_ORDERS as EXPORT_ORDERS, SORTS as SORTS, _EncodedSamples as _EncodedSamples,
    _EXPORT_REFERENCE as _EXPORT_REFERENCE, _EXPORT_ROWID as _EXPORT_ROWID,
    _export_measurements as _export_measurements, _indexed_measurement as _indexed_measurement,
    _may_have_reference as _may_have_reference, _restore_export_details as _restore_export_details,
    _row_order as _row_order, _top_export_rows as _top_export_rows, export as export,
    sort_rows as sort_rows, uptime_of as uptime_of,
)
from . import geoip
from . import http_outcomes
# Keep saved results and observation hooks available to existing callers.
from .saved_measurements import (
    MIN_FRESHNESS_SECONDS, REPUTATION_STATUSES as REPUTATION_STATUSES,
    _KEEP_POSSIBLY_FRESH as _KEEP_POSSIBLY_FRESH, _MEASUREMENT_SUMMARY as _MEASUREMENT_SUMMARY,
    _collection_window, _decode_measurement as _decode_measurement, _finished_job_measurements,
    _job_window, _long_integer_pattern as _long_integer_pattern, _number, _observation_access_store,
    _prior_successes, _recency as _recency, _result_restriction as _result_restriction,
    _scoped_measurements, anonymous_access as anonymous_access, finish_job_item,
    freshness_seconds as freshness_seconds, newest_measurements as newest_measurements,
    next_history as next_history, record_observation, reputation_status, row_fresh as row_fresh,
    row_history as row_history, stamp_freshness as stamp_freshness,
)
from . import socks4
from . import source_catalog_settings
# Keep existing CLI, API and job-runner imports of the source planning helpers.
from .source_catalog_settings import (
    CATALOG_ADAPTER_KINDS as CATALOG_ADAPTER_KINDS, LINE_KIND as LINE_KIND, SOURCE_KINDS as SOURCE_KINDS,
    SourcePlan as SourcePlan, _collection_specs as _collection_specs, _dedupe_sources as _dedupe_sources,
    _feed_digest as _feed_digest, _legacy_aliases as _legacy_aliases, _parse_source_url as _parse_source_url,
    _source_settings as _source_settings, _source_settings_path as _source_settings_path,
    catalog_source_plans as catalog_source_plans, plan_of_legacy_spec as plan_of_legacy_spec,
    read_sources_file as read_sources_file, source_catalog_for as source_catalog_for, source_key as source_key,
    source_plan_of as source_plan_of, source_selection_view as source_selection_view,
    source_spec as source_spec, sources_catalog, write_source_settings,
)
# Keep the source history API and collector hooks at their original paths.
from .source_provenance import (
    _source_state_for_fetch as _source_state_for_fetch, _source_state_row as _source_state_row,
    _write_source_provenance as _write_source_provenance, record_source_generation as record_source_generation,
    record_source_identity as record_source_identity, record_source_observation as record_source_observation,
    record_source_state as record_source_state, source_contributions as source_contributions,
    stored_generation as stored_generation,
)
# GUI result pages and exports share these source lookups and ranking helpers.
from .source_recommendations import (
    _source_values as _source_values, listed_counts as listed_counts,
    recommendation_sources as recommendation_sources, recommender as recommender,
    source_map as source_map,
)
from . import tls
from . import formats
from .i18n import tr, utf8_output
from . import paths
from .pipeline import AdaptiveConcurrency, MeasurementDeferred, PipelineControl

# Engine entry points and hooks shared by the CLI, API and desktop app.
from .source_http import (
    COLLECT_BUDGET_ERRORS as COLLECT_BUDGET_ERRORS, DEFAULT_SOURCE_MAX_BYTES as DEFAULT_SOURCE_MAX_BYTES,
    DEFAULT_SOURCE_MAX_CANDIDATES as DEFAULT_SOURCE_MAX_CANDIDATES,
    DEFAULT_SOURCE_MAX_LINE_BYTES as DEFAULT_SOURCE_MAX_LINE_BYTES,
    DEFAULT_SOURCE_MAX_REDIRECTS as DEFAULT_SOURCE_MAX_REDIRECTS, DEFAULT_SOURCE_PAGES as DEFAULT_SOURCE_PAGES,
    MAX_SOURCE_BYTES, MAX_SOURCE_CANDIDATES, MAX_SOURCE_LINE_BYTES, MAX_SOURCE_PAGES as MAX_SOURCE_PAGES,
    MAX_SOURCE_REDIRECTS, PREVIEW_CHECK_CANDIDATES as PREVIEW_CHECK_CANDIDATES,
    PREVIEW_MAX_BYTES as PREVIEW_MAX_BYTES, PREVIEW_MAX_CANDIDATES as PREVIEW_MAX_CANDIDATES,
    PinnedSourceTransport as PinnedSourceTransport, SOURCE_LIMIT_ERRORS as SOURCE_LIMIT_ERRORS,
    SOURCE_METADATA_HOSTS as SOURCE_METADATA_HOSTS, SOURCE_REDIRECT_STATUSES as SOURCE_REDIRECT_STATUSES,
    SourceFetchError as SourceFetchError, _LINE_BREAK as _LINE_BREAK,
    _collection_body_budget as _collection_body_budget, _collection_budget_error as _collection_budget_error,
    _declared_response_length as _declared_response_length,
    _is_blocked_source_hostname as _is_blocked_source_hostname, _is_blocked_source_ip as _is_blocked_source_ip,
    _read_bounded_body as _read_bounded_body, _read_bounded_lines as _read_bounded_lines,
    _source_headers as _source_headers, _source_ip_literal as _source_ip_literal,
    _source_limit as _source_limit, _source_stream as _source_stream,
    _validate_source_destination as _validate_source_destination, fetch_catalog as fetch_catalog,
)
from .collection_inputs import (
    DETECT_PROTOCOLS as DETECT_PROTOCOLS, HTTP_FIELDS_LINE as HTTP_FIELDS_LINE,
    INLINE_COMMENT as INLINE_COMMENT, LOCAL_PARSE_CACHE as LOCAL_PARSE_CACHE, LOOSE_ADDRESS as LOOSE_ADDRESS,
    SCHEMES as SCHEMES, _DNS_HOST as _DNS_HOST, _FAST_IPV4_PROXY as _FAST_IPV4_PROXY,
    _FAST_LOCAL_HOST as _FAST_LOCAL_HOST, _HOST_LABEL as _HOST_LABEL, _IPV4_HOST as _IPV4_HOST,
    _OCTET as _OCTET, _PLAIN_LOCAL as _PLAIN_LOCAL, _PROXY_SCHEME as _PROXY_SCHEME,
    _input_fingerprint as _input_fingerprint, _local_address as _local_address,
    _local_normalizer as _local_normalizer, _matches_local_input as _matches_local_input,
    _normalize_proxy as _normalize_proxy, _normalize_proxy_general as _normalize_proxy_general,
    _read_input_proof as _read_input_proof, _require_readable_denylist, _resume_cli_input as _resume_cli_input,
    ip_literal, load_local_denylist, loose_addresses as loose_addresses, normalize as normalize,
    normalize_custom, normalize_custom_list as normalize_custom_list, public_url,
)
from .collection_store import (
    CANDIDATE_PAGE, _CANDIDATE_PAGE_SQL as _CANDIDATE_PAGE_SQL, _ENDPOINT_COLUMNS as _ENDPOINT_COLUMNS,
    _candidate_batches, _insert_feed_rows as _insert_feed_rows, _ordered_member_query as _ordered_member_query,
    _prefer_protocol_index as _prefer_protocol_index, _queue_protocols as _queue_protocols,
    _write_local_candidates as _write_local_candidates, adopt_legacy_membership as adopt_legacy_membership,
    candidate_pages, collection_candidates as collection_candidates, collection_queue,
    collection_queue_keys as collection_queue_keys, endpoint_columns as endpoint_columns, ensure_collection,
    ensure_public_collection as ensure_public_collection, meta_columns as meta_columns, open_db,
    open_db_with_report, record_candidate_meta as record_candidate_meta, upsert_endpoint,
)
from .collection_run import (
    COLLECT_WRITE_BATCH as COLLECT_WRITE_BATCH, LOCAL_ITEM_WINDOW as LOCAL_ITEM_WINDOW,
    LOCAL_WRITE_WINDOW as LOCAL_WRITE_WINDOW, SOURCE_BACKOFF_S as SOURCE_BACKOFF_S,
    SOURCE_OUTCOMES as SOURCE_OUTCOMES, SOURCE_QUARANTINE_AFTER as SOURCE_QUARANTINE_AFTER,
    SOURCE_QUARANTINE_S as SOURCE_QUARANTINE_S, _LocalGoalReached as _LocalGoalReached,
    _source_backoff_seconds as _source_backoff_seconds, collect as collect, collect_to_size,
    preview_collect as preview_collect, run_preview as run_preview, source_outcome as source_outcome,
)

ROOT = paths.PACKAGE
TLS = tls.default_context()
# How long a run waits for the data folder lock held by a short background task.
DATA_LOCK_WAIT_S = 10.0
SAFE_TARGET_HEADERS = {'accept', 'accept-encoding', 'accept-language', 'cache-control', 'pragma', 'user-agent', 'x-client-version', 'x-request-id'}

ATOMIC_REPLACE_ATTEMPTS = 40


def retry_file_access(operation):
    """Retry a brief Windows file lock without hiding a persistent I/O error."""
    for attempt in range(ATOMIC_REPLACE_ATTEMPTS):
        try:
            return operation()
        except PermissionError:
            if attempt == ATOMIC_REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(0.05)


def atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    retry_file_access(lambda: temp.write_text(content, encoding='utf-8'))
    # Windows refuses to replace a file another process has open for reading
    # (the GUI polls progress while the CLI writes it); such locks are brief.
    retry_file_access(lambda: temp.replace(path))


SNAPSHOT_SCHEMA_VERSION = 1
# Worker publication reads this limit at the start of each sample index pass.
_MAX_SAMPLE_SPANS = 32768
#: An address with no credentials still has an access identity, and a named one:
#: an empty id is indistinguishable from a row that never recorded who measured
#: it, and admission refuses that.  The web
#: surface reads the same identity (``gui.App.snapshot_access``); the two have to
#: name the same thing or the table and the engine disagree about which rows
#: exist at all.
PUBLIC_ACCESS_ID = 'default'
PUBLIC_ACCESS = core.Access(PUBLIC_ACCESS_ID, 1)


def as_access(value):
    """One access identity in the shape the admission contract reads.

    The vault's record (`secrets.Access`) and the contract's own `core.Access` are
    two dataclasses with the same meaning, and passing the vault's one used to
    raise `AttributeError: 'Access' object has no attribute 'access_id'` at the
    first row: a caller that had a real credential identity could not measure
    with it.  The credential value is never touched here -- only the identity and
    its revision travel into a row.
    """
    if value is None:
        return PUBLIC_ACCESS
    if isinstance(value, core.Access):
        return value
    identifier = getattr(value, 'access_id', None) or getattr(value, 'id', None)
    if isinstance(identifier, str) and identifier:
        return core.Access(identifier, int(getattr(value, 'access_revision', 0) or 0))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return core.Access(str(value[0]), int(value[1] or 0))
    raise ValueError('Не удалось прочитать идентичность доступа: ожидается Access, '
                     '(access_id, access_revision) или None')
PROTOCOL_EXPORTS = {'http': 'http.txt', 'https': 'https.txt', 'socks4': 'socks4.txt', 'socks5': 'socks5.txt'}
PROTOCOL_ALIASES = {'socks5h': 'socks5'}

# The measurement row is written with every key column named:
# a positional insert breaks the moment a migration adds a column, which is
# exactly how a stale binary is stopped from writing into a newer schema.
_RESULT_VALUES = '''INTO results(
    profile, proxy, payload, endpoint_id, access_id, access_revision,
    profile_id, profile_revision, checked_at, valid_until, error_code, error_stage, job_id,
    observation_id)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)'''
INSERT_RESULT = 'INSERT OR REPLACE ' + _RESULT_VALUES
# On current databases a recheck changes the measurement, not its key.
# Preserve the row and its stable index entries instead of deleting it.
UPSERT_RESULT = 'INSERT ' + _RESULT_VALUES + '''
    ON CONFLICT(profile_id,profile_revision,access_id,access_revision,endpoint_id)
    DO UPDATE SET profile=excluded.profile, proxy=excluded.proxy,
        payload=excluded.payload, observation_id=excluded.observation_id,
        checked_at=excluded.checked_at, valid_until=excluded.valid_until,
        error_code=excluded.error_code, error_stage=excluded.error_stage, job_id=excluded.job_id'''


def _publish_legacy_files(directory, generation, names, report, before_commit=None):
    return export_files.publish_legacy_files(directory, generation, names, report, before_commit,
                                             retry_file_access=retry_file_access)


def snapshot_network(cfg):
    """The measurement network a snapshot belongs to.

    ``gui.App.snapshot_scope`` reads the same value from
    ``request_profile_digest``, so the engine pins exactly that: a row is
    comparable with a snapshot only when both name the same network.  The status
    also carries an explicit ``network_id`` for readers that prefer it.
    """
    return str((cfg or {}).get('request_profile_digest') or 'default')


def policy_min_success(value):
    """``--min-success 0`` means "no reliability threshold", not "nothing passes".

    The admission policy is defined on ``(0, 1]``, so a zero threshold is carried
    as the smallest positive fraction.  The value the user asked for is still
    what the status reports; only the comparison uses the clamp.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 2 / 3
    return number if number > 0 else 1e-9


def _target_pause_message(state):
    if state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE':
        return tr('Система сообщает об отключении сети. Незавершённые проверки отложены. После восстановления связи повторите исходную команду.',
                  'The operating system reports the network is down. Unfinished checks were deferred. Retry the original command when back online.')
    index = state.get('target_index')
    label = str(index + 1) if type(index) is int and 0 <= index < 1_000_000 else '?'
    status = state.get('target_status')
    if type(status) is not int or not 100 <= status <= 599:
        return tr('Проверки отложены. Проверьте доступность цели и состояние задания.',
                  'Checks were deferred. Check the target availability and job state.')
    message = tr(f'Цель {label} вернула HTTP {status}. Незавершённые проверки отложены.',
                 f'Target {label} returned HTTP {status}. Unfinished checks were deferred.')
    retry = state.get('next_attempt_at')
    if type(retry) in (float, int) and 0 < retry < 10**12:
        delay = max(0, math.ceil(retry - time.time()))
        message += tr(f' Повторите не раньше чем через {delay} с.',
                      f' Wait at least {delay} seconds before retrying.')
    if status == 429:
        message += tr(' Снизьте частоту запросов через --rate.', 'Reduce the request rate with --rate.')
    elif status >= 500:
        message += tr(' Проверьте доступность сервиса перед повтором.', 'Check service availability before retrying.')
    return message


class Rate:
    def __init__(self, rate, *, targets=None):
        self.interval = 1 / rate if rate else 0
        # Queue clients waiting for the same start opportunity in input
        # order. Neither lock is held during arbitrary client preparation.
        self._preparation = asyncio.Lock()
        self.lock = asyncio.Lock()
        self.next = 0.0
        self.control = PipelineControl() if targets is not None else None
        self._targets = {id(target): i for i, target in enumerate(targets or ())}
        self._interrupted = asyncio.Event()
        self.backoff = {}

    def check(self):
        if self.backoff:
            raise MeasurementDeferred(self.backoff['stop_reason'], 'Target requested a delay.')
        if self._interrupted.is_set():
            raise MeasurementDeferred('want_reached', 'Search goal reached.')

    def want_reached(self):
        """Stop new attempts without cancelling responses already in flight."""
        self._interrupted.set()

    def network_down(self):
        """Stop on an explicit local interface failure, without blaming a target."""
        if self.control is None:
            return
        if not self.backoff:
            self.backoff = dict(stop_reason='LOCAL_NETWORK_UNAVAILABLE')
        self.control.pause()
        self._interrupted.set()
        self.check()

    def defer(self, target, status, headers, *, require_pause=False):
        """Stop the batch on a rate limit or an explicit service cooldown."""
        if self.control is None:
            return
        from . import sourcedesk
        now = time.time()
        try:
            until = sourcedesk.retry_after_from_response(headers, now=now)
        except (OverflowError, OSError, ValueError):
            until = None
        if until is not None and not (now < until <= 253402300799):
            until = None
        if status != 429 and until is None and not require_pause:
            return
        self._pause_target(self._targets.get(id(target)), status, until)

    def _pause_target(self, index, status, until):
        # Concurrent responses can extend, but never shorten, the delay.
        if not self.backoff or (until or 0) > (self.backoff.get('next_attempt_at') or 0):
            self.backoff = dict(stop_reason='RATE_LIMITED' if status == 429 else 'TARGET_UNAVAILABLE',
                                target_index=index, target_status=status,
                                next_attempt_at=until)
        self.control.pause()
        self._interrupted.set()
        self.check()

    async def _wait_until_ready(self, budget):
        self.check()
        # A coarse event-loop clock can wake us early on Windows.
        while (delay := self.next - time.perf_counter()) > 0:
            if budget is not None:
                budget.check_available()
            if self.control is None:
                await asyncio.sleep(delay)
            else:
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(delay):
                        await self._interrupted.wait()
                self.check()

    def dispatched(self):
        """Synchronous handoff to transport. A slow setup cannot bank time."""
        if self.interval:
            self.next = time.perf_counter() + self.interval

    async def wait(self, *, budget=None, max_bytes=0):
        """Share pacing and body reservations without serializing responses."""
        self.check()
        if not self.interval:
            return await budget.reserve(max_bytes) if budget is not None else None
        async with self.lock:
            await self._wait_until_ready(budget)
            reservation = await budget.reserve(max_bytes) if budget is not None else None
            self.dispatched()
            return reservation


def bundled_sources_path():
    """The flat URL list the collector has always read by default."""
    return ROOT / 'sources.json'


def resolve_collect_sources(args, *, data=None, catalog=None):
    """Resolve the CLI selection using the active installation and settings writer."""
    return source_catalog_settings.resolve_collect_sources(
        args, data=data, catalog=catalog, bundled_sources_path=bundled_sources_path,
        write_source_settings=write_source_settings)


def target_config(args, denylist=None):
    if getattr(args, 'check_bundle', None) is not None:
        from . import check_bundle
        config = check_bundle.load_bundle(args.check_bundle, options=args).config
    elif args.config:
        config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    else:
        config = {'targets': [{'url': args.url or 'https://example.com/'}]}
    if not isinstance(config, dict):
        raise ValueError('config: ожидается объект')
    targets = config.get('targets')
    if not isinstance(targets, list) or not targets:
        raise ValueError('config: нужен непустой список targets')
    judge = {'judge_url': args.judge_url} if getattr(args, 'judge_url', None) else config.get('anonymity')
    speedtest = ({'url': args.speedtest_url, 'max_bytes': args.speedtest_bytes} if getattr(args, 'speedtest_url', None)
                 else config.get('speedtest'))
    if getattr(args, 'speedtest_timeout', None) is not None:
        if not isinstance(speedtest, dict) or not speedtest.get('url'):
            raise ValueError('--speedtest-timeout requires a speed test URL')
        speedtest = dict(speedtest, timeout_s=args.speedtest_timeout)
    validated = validate_targets(targets, args,
                                 request_profile=getattr(args, 'request_profile', None) or config.get('request_profile'),
                                 reputation=config.get('reputation'),
                                 denylist=denylist, anonymity_config=judge, speedtest_config=speedtest)
    for key in ('adaptive_timeout', 'confirm_passed'):
        if key in config and type(config[key]) is not bool:
            raise ValueError(f'{key} must be a boolean')
        if config.get(key) or getattr(args, key, False):
            validated[key] = True
    if validated.get('confirm_passed') and not probe_plan(validated)[0].checks_transfer:
        raise ValueError('confirm_passed requires HTTP transfer checks')
    if (getattr(args, 'command', None) in ('test', 'scan', 'run') and getattr(args, 'data', None)
            and getattr(args, 'check_bundle', None) is None):
        from . import reference_store
        reference_store.bind_defaults(args.data, validated)
    return validated


SPEEDTEST_BYTES = 5_000_000
MAX_SPEEDTEST_BYTES = 200_000_000


def validate_speedtest(config):
    """A normalized download test, omitting the optional timeout for old profiles."""
    if not config or not config.get('url'):
        return None
    url = config['url']
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('speedtest.url: ожидается http(s) URL')
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('speedtest.url: нужен http(s) URL без userinfo')
    size = config.get('max_bytes', SPEEDTEST_BYTES)
    if type(size) is not int or not 10_000 <= size <= MAX_SPEEDTEST_BYTES:
        raise ValueError('speedtest.max_bytes: от 10000 до 200000000')
    result = {'url': url, 'max_bytes': size}
    if config.get('timeout_s') is not None:
        from . import probes
        result['timeout_s'] = probes.validate_speed_timeout(config['timeout_s'])
    return result


_RESPONSE_CHECKS = frozenset({'content_type', 'not_contains', 'min_body_bytes', 'max_body_bytes', 'json_assertions'})


def _response_profile(target, max_bytes):
    """Validate opt-in response rules, including profiles reloaded directly from storage."""
    if _RESPONSE_CHECKS.isdisjoint(target):
        return None
    from . import probes
    rules = {key: target[key] for key in _RESPONSE_CHECKS if key in target}
    for key, value in rules.items():
        if value is None or (isinstance(value, (str, list, tuple)) and not value):
            raise ValueError(f'Цель: {key}: пустое условие проверки.')
    # The checker has always accepted empty GET/HEAD responses by default.
    rules.setdefault('min_body_bytes', 0)
    rules.setdefault('max_body_bytes', max_bytes)
    profile = probes.validate_target(dict(
        name='target', url=target['url'], method=target['method'], statuses=target['statuses'],
        contains=target.get('contains'), sha256=target.get('sha256'), **rules))
    if profile.min_body_bytes > max_bytes:
        raise ValueError('Цель: min_body_bytes не может превышать общий лимит max_bytes.')
    return profile


TARGET_OUTAGE_HOSTS = 3
TARGET_OUTAGE_WINDOW_S = 60


class _CheckRun(Rate):
    """Request pacing and immutable response rules shared by one check run.

    Rules stay out of the serialized profile. Separate runs always validate
    their own targets, even if they reuse the same URLs or profile name.
    """

    def __init__(self, rate, config, *, prepare_plan=True, min_success=1.0, service_limits=None):
        targets = config.get('targets') or ()
        super().__init__(rate, targets=targets)
        self._possible_outages = {}
        self._pending_status = {}
        self._unavailable = set()
        self.profiles = {}
        self.references = {}
        self._latencies = {key: [] for key in self._targets} if config.get('adaptive_timeout') else {}
        self.max_latency = None
        self.plan = None
        self.failure_limits = None
        self.minimums = (min_success,) * len(targets)
        self.timed_rules = ()
        self.optional_services = ()
        self.optional_failures = 0
        try:
            if 'reference_defaults' in config:
                from . import reference_store
                self.references = reference_store.indexed(config)
            for key in ('adaptive_timeout', 'confirm_passed'):
                if type(config.get(key, False)) is not bool:
                    raise ValueError('invalid HTTP option')
            confirm = config.get('confirm_passed', False)
            if confirm and service_limits is not None:
                # Named service profiles have an independent quorum verdict.
                raise ValueError('confirmation requires a URL profile')
            if service_limits is not None:
                rules, self.optional_failures = service_limits
                if len(rules) != len(targets):
                    raise ValueError('missing service threshold')
                self.minimums = tuple(rule.min_success for rule in rules)
                if any(rule.max_latency_ms is not None for rule in rules):
                    self.timed_rules = tuple(rules)
                self.optional_services = tuple(rule.id if rule.kind == 'optional' else None for rule in rules)
                self.failure_limits = tuple(_failure_limit(config['attempts'], threshold)
                                            for threshold in self.minimums)
            if prepare_plan or confirm:
                self.plan = probe_plan(config)
                if confirm and not self.plan[0].checks_transfer:
                    raise ValueError('confirmation requires HTTP transfer')
                if self.failure_limits is None:
                    self.failure_limits = (allowed_failures(config),) * len(targets)
            for target in targets:
                if isinstance(target, dict) and not _RESPONSE_CHECKS.isdisjoint(target):
                    self.profiles[id(target)] = _response_profile(target, config['max_bytes'])
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            # A damaged stored assertion is a job error. It says nothing about
            # any address and must never reach the per-proxy failure handler.
            raise WorkbenchError(tr('Проверьте параметры профиля и правила ответа.',
                                    'Check the profile settings and response rules.'),
                                 'E_VALIDATION_FIELD') from None

    def plan_for(self, config):
        # A caller can inject its own probe, including wrappers that choose
        # the built-in HTTP checker only after a preliminary check.
        if self.plan is None:
            self.plan = probe_plan(config)
        return self.plan

    def timeout_for(self, target, ceiling):
        """Allow ample headroom even after a run of fast, valid responses."""
        recent = self._latencies.get(id(target))
        if not recent or len(recent) < 5:
            return ceiling
        # A new proxy may be slower. Keep at least half the user's allowance,
        # and let any slow success raise it immediately for this target.
        return min(ceiling, max(1.0, ceiling / 2, 4 * max(recent) / 1000))

    def observe_latency(self, target, sample):
        recent = self._latencies.get(id(target))
        if recent is None:
            return
        if not sample['ok']:
            # A shortened timeout must not keep the next retry on that limit.
            recent.clear()
            return
        recent.append(sample['ms'])
        del recent[:-8]

    def _resolve(self, index, save):
        self._pending_status.pop(index, None)
        held = self._possible_outages.pop(index, {})
        if index not in self._unavailable:
            for _, proxy, verdict in held.values():
                save(proxy, verdict, False)

    def _pause_target(self, index, status, until):
        # A late result cannot turn a deferred check into a negative verdict.
        self._unavailable.add(index)
        self._pending_status.pop(index, None)
        self._possible_outages.pop(index, None)
        super()._pause_target(index, status, until)

    def settle_failures(self, save):
        for index in tuple(self._possible_outages):
            self._resolve(index, save)

    def pending_failures(self):
        return (group.values() for group in self._possible_outages.values())

    def awaiting_evidence(self, proxy):
        return any(name == proxy for held in self._possible_outages.values()
                   for _, name, _ in held.values())

    def record(self, proxy, samples, passed, verdict, save):
        """Hold at most two matching temporary refusals per target.

        Only identical rejected HTTP statuses for one target are evidence.
        Count each host once across ports, protocols and attempts.
        A different response from the same target breaks the streak.
        """
        if not samples or (passed and not self._possible_outages):
            return save(proxy, verdict, passed)
        failed_target = failed_status = None
        mixed = passed
        answered = set()
        for sample in samples:
            index = sample.get('target')
            if type(index) is not int or index < 0:
                mixed = True
                continue
            status = http_outcomes.temporary_refusal(sample)
            if status is not None:
                if index in self._pending_status and self._pending_status[index] != status:
                    # An intervening response with a different status settles
                    # the earlier observations, even inside a mixed check.
                    self._resolve(index, save)
                if failed_target is not None and (failed_target != index or failed_status != status):
                    mixed = True
                failed_target, failed_status = index, status
            else:
                if not sample.get('ok'):
                    mixed = True
                if sample.get('status') is not None:
                    answered.add(index)
        for index in answered:
            if index in self._possible_outages:
                self._resolve(index, save)
        if mixed or failed_target is None or failed_target in answered:
            return save(proxy, verdict, passed)
        if failed_target in self._unavailable:
            self.check()
        now = time.monotonic()
        host = _candidate_host(proxy)
        self._pending_status[failed_target] = failed_status
        held = self._possible_outages.setdefault(failed_target, {})
        for key, (started, name, previous) in tuple(held.items()):
            if key == host or now - started > TARGET_OUTAGE_WINDOW_S:
                del held[key]
                save(name, previous, False)
        if len(held) + 1 >= TARGET_OUTAGE_HOSTS:
            self._pause_target(failed_target, failed_status, None)
        held[host] = now, proxy, verdict


def validate_targets(targets, args, request_profile=None, reputation=None, denylist=None, anonymity_config=None,
                     speedtest_config=None):
    request_profile = request_profile or getattr(args, 'request_profile', None) or DEFAULT_REQUEST_PROFILE
    validate_profile(request_profile)
    version = 2
    for t in targets:
        if not isinstance(t, dict) or not isinstance(t.get('url'), str):
            raise ValueError('target: нужен объект с URL')
        p = urlsplit(t['url'])
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            raise ValueError('target URL: нужен http(s) URL без userinfo')
        try:
            port = p.port
        except ValueError:
            raise ValueError('target URL: некорректный порт') from None
        if port is not None and not 1 <= port <= 65535:
            raise ValueError('target URL: некорректный порт')
        if not isinstance(t.get('method', 'GET'), str):
            raise ValueError('method: ожидается строка')
        t.setdefault('method', 'GET')
        t['method'] = t['method'].upper()
        if t['method'] not in ('GET', 'HEAD'):
            raise ValueError('Поддерживаются GET и HEAD')
        t.setdefault('statuses', list(range(200, 300)))
        if not isinstance(t['statuses'], list) or not t['statuses'] or any(type(s) is not int or not 100 <= s <= 599 for s in t['statuses']):
            raise ValueError('statuses: ожидается список HTTP-кодов')
        t.setdefault('headers', {})
        if not isinstance(t['headers'], dict) or any(not isinstance(k, str) or not isinstance(v, str) or '\n' in k+v or '\r' in k+v for k, v in t['headers'].items()):
            raise ValueError('headers: ожидается объект со строковыми значениями')
        if any(name.lower() not in SAFE_TARGET_HEADERS for name in t['headers']):
            raise ValueError('headers: разрешены только безопасные HTTP-заголовки без credentials')
        t.setdefault('contains', None)
        t.setdefault('sha256', None)
        if t['contains'] is not None and not isinstance(t['contains'], str):
            raise ValueError('contains: ожидается строка')
        if t['sha256'] is not None and (not isinstance(t['sha256'], str) or not re.fullmatch('[a-fA-F0-9]{64}', t['sha256'])):
            raise ValueError('sha256: ожидается хеш из 64 hex символов')
        profile = _response_profile(t, args.max_bytes)
        if profile is not None:
            # v2 stored these keys without checking them. Never resume its successes.
            version = 3
            for key in _RESPONSE_CHECKS.intersection(t):
                value = getattr(profile, key)
                t[key] = list(value) if key == 'json_assertions' else value
    args_dnsbl = getattr(args, 'dnsbl', None)
    args_zones = getattr(args, 'dnsbl_zones', None)
    args_timeout = getattr(args, 'reputation_timeout', None)
    args_strict = getattr(args, 'strict_clean', None)
    args_local = getattr(args, 'local_denylist', None)
    policy = make_policy(reputation, denylist or Denylist.empty(),
                         local_override=args_local,
                         dnsbl_override=args_dnsbl,
                         zones_override=args_zones if args_zones else None,
                         timeout_override=args_timeout,
                         strict_override=args_strict)
    config = dict(version=version, targets=targets, attempts=args.attempts,
                  timeout=args.timeout, max_bytes=args.max_bytes,
                  request_profile=request_profile,
                  request_profile_digest=profile_digest(request_profile),
                  reputation=policy)
    # Optional keys are added only when they change measurements, so older
    # profiles keep their identity.
    connect_timeout = getattr(args, 'connect_timeout', None)
    if connect_timeout is not None and connect_timeout < args.timeout:
        config['connect_timeout'] = connect_timeout
    if getattr(args, 'fail_fast', False):
        config['fail_fast'] = {'min_success': args.min_success}
    speedtest = validate_speedtest(speedtest_config)
    if speedtest:
        config['speedtest'] = speedtest
    judge = anonymity.validate_judge(anonymity_config)
    if judge:
        config['anonymity'] = judge
    return config


def proxy_client(proxy, config):
    """A fresh client for one request through `proxy`; SOCKS4 needs its own transport."""
    options = dict(trust_env=False, timeout=request_timeout(config), follow_redirects=False)
    if proxy.startswith('socks4://'):
        return httpx.AsyncClient(transport=socks4.transport(proxy, verify=TLS), **options)
    return httpx.AsyncClient(proxy=proxy, verify=TLS, **options)


def request_timeout(config):
    """Whole-request timeout with an optional shorter limit for connecting."""
    return httpx.Timeout(config['timeout'], connect=config.get('connect_timeout', config['timeout']))


def _tunnel_host_port(url):
    parsed = urlsplit(url)
    if not parsed.hostname:
        raise ValueError('URL без хоста')
    return parsed.hostname, parsed.port or (443 if parsed.scheme in ('https', 'wss') else 80)


def _probe_stage_of(exc, stage='target'):
    """The stage and stable code of a transport failure, from the one classifier."""
    return diagnostics.classification(exc)


def _ws_frame(payload, opcode=0x1):
    """One masked client frame (RFC 6455 §5.3)."""
    import os as _os
    mask = _os.urandom(4)
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    length = len(payload)
    if length < 126:
        head = bytes((0x80 | opcode, 0x80 | length))
    elif length < 65536:
        head = bytes((0x80 | opcode, 0x80 | 126)) + length.to_bytes(2, 'big')
    else:
        head = bytes((0x80 | opcode, 0x80 | 127)) + length.to_bytes(8, 'big')
    return head + mask + masked


def _ws_frames(buffer, max_frame_bytes=None):
    """Decode as many complete frames as the buffer holds; the rest is returned."""
    out = []
    while True:
        if len(buffer) < 2:
            break
        first, second = buffer[0], buffer[1]
        opcode = first & 0x0F
        length = second & 0x7F
        offset = 2
        if length == 126:
            if len(buffer) < offset + 2:
                break
            length = int.from_bytes(buffer[offset:offset + 2], 'big')
            offset += 2
        elif length == 127:
            if len(buffer) < offset + 8:
                break
            length = int.from_bytes(buffer[offset:offset + 8], 'big')
            offset += 8
        if max_frame_bytes is not None and length > max_frame_bytes:
            raise ValueError('BODY_TOO_LARGE')
        if second & 0x80:
            if len(buffer) < offset + 4:
                break
            offset += 4
        if len(buffer) < offset + length:
            break
        out.append((opcode, buffer[offset:offset + length]))
        buffer = buffer[offset + length:]
    return out, buffer


class Transport:
    """The network seam ``probes.py`` measures through.

    ``probes`` never opens a socket: it builds a request, hands it to one of
    these four methods and interprets what comes back.  Everything the probe
    ladder can measure has an entry point here, so an endpoint that cannot
    carry a transfer is never recorded as if it did:

    * :meth:`send` -- one request, bounded by ``ProbeRequest.max_bytes``;
    * :meth:`download` -- a chunk-level :class:`probes.TransferTrace`, which is
      what the throughput window is computed from;
    * :meth:`websocket` -- a real RFC 6455 upgrade plus ping/pong;
    * :meth:`hold` -- a connection that must stay open.

    ``send`` and ``download`` go through ``httpx`` (the same client, the same
    SOCKS4 transport and the same TLS context as the rest of the product);
    ``websocket`` and ``hold`` need a raw socket, so the CONNECT is issued by
    hand -- ``asyncio.open_connection`` has no proxy argument.
    """

    def __init__(self, proxy=None, config=None):
        self.proxy = proxy
        self.config = config or {}
        self.calls = 0
        self._keepalive = None

    def _client(self, timeout, connect=None):
        options = dict(trust_env=False, verify=TLS, follow_redirects=False,
                       timeout=httpx.Timeout(timeout, connect=connect or timeout))
        if self.proxy and self.proxy.startswith('socks4://'):
            return httpx.AsyncClient(transport=socks4.transport(self.proxy, verify=TLS), **options)
        if self.proxy:
            options['proxy'] = self.proxy
        return httpx.AsyncClient(**options)

    # -- 1. a single bounded request -------------------------------------

    async def send(self, request, *, options):
        from . import probes
        self.calls += 1
        started = time.perf_counter()
        try:
            async with self._client(options.read_timeout_s, options.connect_timeout_s) as client:
                async with client.stream(request.method, request.url,
                                         headers=request.header_map(),
                                         content=request.body) as response:
                    first = time.perf_counter()
                    body = bytearray()
                    # A bounded chunk size is what makes the byte budget real: a
                    # transport that only checked after a 64 KiB chunk would
                    # overshoot the ceiling by that much.
                    size = max(1, min(8192, request.max_bytes)) if request.max_bytes else 8192
                    async for chunk in response.aiter_bytes(chunk_size=size):
                        body.extend(chunk[:max(0, request.max_bytes - len(body))])
                        if len(body) >= request.max_bytes:
                            break
                    finished = time.perf_counter()
                    return probes.ProbeResponse(
                        status=response.status_code, headers=tuple(response.headers.items()),
                        body=bytes(body), url=str(response.url),
                        connect_ms=round((first - started) * 1000, 2),
                        handshake_ms=round((first - started) * 1000, 2),
                        ttfb_ms=round((first - started) * 1000, 2),
                        transfer_ms=round((finished - first) * 1000, 2),
                        total_ms=round((finished - started) * 1000, 2))
        except Exception as exc:  # a broken proxy raises more than httpx errors
            stage, code = _probe_stage_of(exc)
            return probes.ProbeResponse(code=code, stage=request.stage if stage is None else stage)

    async def send_stage(self, request, *, options):
        """``run_stage`` uses the same seam; the proxy address is the target."""
        return await self.send(request, options=options)

    # -- 2. a bounded download -------------------------------------------

    async def download(self, target, *, options, reuse=False, trace=None):
        from . import probes
        trace = trace or probes.TransferTrace(url=target.url, connection='cold')
        started = time.perf_counter()
        trace.begin(started)
        try:
            async with self._client(options.read_timeout_s, options.connect_timeout_s) as client:
                headers = merge_headers(self.config.get('request_profile', DEFAULT_REQUEST_PROFILE),
                                        dict(target.headers))
                async with client.stream('GET', target.url, headers=headers) as response:
                    trace.status = response.status_code
                    if response.status_code != 200:
                        return trace.fail(f'HTTP_{response.status_code}', time.perf_counter())
                    # Measure payload bytes without decompression or rechunking.
                    # A fixed-size iterator loses its buffered tail on timeout.
                    length = response.headers.get('content-length', '')
                    expected = int(length) if re.fullmatch('[0-9]{1,20}', length) else None
                    # Transfer-Encoding overrides Content-Length. Also avoid
                    # comparing an already decoded buffer to its encoded size.
                    if 'transfer-encoding' in response.headers or (
                            response.is_stream_consumed and response.headers.get('content-encoding')):
                        expected = None
                    chunks = response.aiter_bytes() if response.is_stream_consumed else response.aiter_raw()
                    async for chunk in chunks:
                        if not chunk:
                            continue
                        accepted = min(len(chunk), target.max_bytes - trace.bytes)
                        trace.add(accepted, time.perf_counter())
                        if trace.bytes >= target.max_bytes:
                            # Do not read past the reservation to discover EOF.
                            trace.truncated = accepted < len(chunk) or expected != trace.bytes
                            break
                    else:
                        # Only a natural EOF can establish a short response.
                        # Reaching our own cap above is not a peer disconnect.
                        if expected is not None and trace.bytes < expected:
                            return trace.fail('CONTENT_TRUNCATED', time.perf_counter())
                        if expected is not None and trace.bytes > expected:
                            trace.truncated = True
                    return trace.finish(trace.last_byte_at or time.perf_counter())
        except Exception as exc:
            # Headers already arrived even when the first body read failed.
            if trace.status == 200 and isinstance(exc, (httpx.RemoteProtocolError, httpx.ReadError)):
                return trace.fail('CONTENT_TRUNCATED', time.perf_counter())
            return trace.fail(diagnostics.classification(exc)[1], time.perf_counter())

    # -- raw socket behind the proxy --------------------------------------

    async def _open(self, url, timeout):
        host, port = _tunnel_host_port(url)
        writer = None
        try:
            # The same protocol handshake as the gateway, under one deadline.
            # Sending CONNECT to a SOCKS listener can never establish a tunnel.
            async with asyncio.timeout(timeout):
                if self.proxy:
                    from .gateway import open_tunnel
                    reader, writer = await open_tunnel(self.proxy, host, port, ssl_context=TLS)
                else:
                    reader, writer = await asyncio.open_connection(host, port)
                if urlsplit(url).scheme in ('https', 'wss'):
                    await writer.start_tls(TLS, server_hostname=host)
                return reader, writer
        except BaseException:
            if writer is not None:
                writer.close()
                with contextlib.suppress(Exception):
                    await writer.wait_closed()
            raise

    # -- 3. websocket ------------------------------------------------------

    async def websocket(self, request, *, options, spec):
        from . import probes
        trace = probes.WsTrace(connection='cold')
        started = time.perf_counter()
        writer = None
        budget = spec.budget
        try:
            reader, writer = await self._open(request.url, float(budget['handshake_timeout_s']))
            parsed = urlsplit(request.url)
            host = parsed.netloc
            path = parsed.path or '/'
            if parsed.query:
                path += '?' + parsed.query
            import base64
            import os as _os
            key = base64.b64encode(_os.urandom(16)).decode('ascii')
            lines = [f'GET {path} HTTP/1.1', f'Host: {host}', 'Upgrade: websocket',
                     'Connection: Upgrade', f'Sec-WebSocket-Key: {key}',
                     'Sec-WebSocket-Version: 13']
            for name, value in request.header_map().items():
                lines.append(f'{name}: {value}')
            writer.write(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1'))
            await writer.drain()
            head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'),
                                          float(budget['handshake_timeout_s']))
            fields = head.split(b' ')
            trace.status = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0
            trace.handshake_ms = round((time.perf_counter() - started) * 1000, 2)
            headers = {}
            for line in head.decode('latin-1').split('\r\n')[1:]:
                if ':' in line:
                    name, _, value = line.partition(':')
                    headers[name.strip().lower()] = value.strip()
            trace.upgrade = headers.get('upgrade')
            trace.subprotocol = headers.get('sec-websocket-protocol')
            trace.extensions = headers.get('sec-websocket-extensions')
            if trace.status != 101:
                return trace
            expected = base64.b64encode(hashlib.sha1(
                (key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode('ascii')).digest()).decode('ascii')
            if (headers.get('sec-websocket-accept') != expected
                    or 'upgrade' not in {item.strip().lower()
                                         for item in headers.get('connection', '').split(',')}):
                trace.error = 'WS_HANDSHAKE_INVALID'
                return trace
            wanted = int(budget.get('max_pings') or 0)
            buffer = b''
            for index in range(max(1, wanted)):
                ping_started = time.perf_counter()
                ping_payload = b'ping%d' % index
                writer.write(_ws_frame(ping_payload, opcode=0x9))
                await writer.drain()
                trace.pings_sent += 1
                while True:
                    remaining = float(budget['ping_timeout_s']) - (time.perf_counter() - ping_started)
                    if remaining <= 0:
                        return trace
                    try:
                        chunk = await asyncio.wait_for(reader.read(4096), remaining)
                    except (asyncio.TimeoutError, TimeoutError):
                        # No frame inside the ping budget: the trace is finished
                        # and the summarizer names it `no_pong` or `closed`
                        # from what did arrive, which is the honest verdict.
                        return trace
                    if not chunk:
                        trace.closed_by_peer = True
                        return trace
                    buffer += chunk
                    try:
                        frames, buffer = _ws_frames(buffer, int(budget['max_frame_bytes']))
                    except ValueError:
                        trace.error = 'BODY_TOO_LARGE'
                        return trace
                    for opcode, payload in frames:
                        trace.frames += 1
                        trace.bytes_in += len(payload)
                        if trace.bytes_in > int(budget['max_frame_bytes']):
                            trace.error = 'BODY_TOO_LARGE'
                            return trace
                        if opcode == 0x9:  # a ping from the server, answered
                            writer.write(_ws_frame(payload, opcode=0xA))
                            await writer.drain()
                        elif opcode == 0xA and payload == ping_payload:
                            trace.pongs += 1
                            trace.rtt_ms = round((time.perf_counter() - ping_started) * 1000, 2)
                            break
                    if trace.pongs > index:
                        break
            return trace
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            trace.error = type(exc).__name__
            trace.detail = diagnostics.classification(exc)[1]
            return trace
        finally:
            if writer is not None:
                with contextlib.suppress(Exception):
                    writer.close()

    # -- 4. a connection that must stay open -------------------------------

    async def hold(self, request, *, options, spec):
        from . import probes
        trace = probes.HoldTrace(connection='cold')
        budget = spec.budget
        want = float(budget.get('hold_s') or 0)
        minimum = float(budget.get('min_sustained_s') or 0)
        writer = None
        try:
            opened = time.perf_counter()
            reader, writer = await self._open(request.url, options.connect_timeout_s)
            parsed = urlsplit(request.url)
            path = parsed.path or '/'
            if parsed.query:
                path += '?' + parsed.query
            lines = [f'GET {path} HTTP/1.1', f'Host: {parsed.netloc}', 'Connection: keep-alive']
            for name, value in request.header_map().items():
                lines.append(f'{name}: {value}')
            writer.write(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1'))
            await writer.drain()
            trace.opened_at = opened
            buffer = await asyncio.wait_for(reader.read(4096), options.read_timeout_s)
            trace.first_byte_at = time.perf_counter()
            trace.status = 200
            trace.bytes, trace.chunks = len(buffer), 1
            deadline = trace.first_byte_at + want
            while time.perf_counter() < deadline:
                remaining = min(deadline - time.perf_counter(), options.read_timeout_s)
                if remaining <= 0:
                    break
                try:
                    chunk = await asyncio.wait_for(reader.read(4096), remaining)
                except (asyncio.TimeoutError, TimeoutError):
                    # The hold window ended with the connection still open and
                    # nothing more to deliver.  That is the measurement the
                    # caller asked for, not a failure of the connection.
                    break
                if not chunk:
                    trace.closed_by_peer = True
                    break
                trace.bytes += len(chunk)
                trace.chunks += 1
                trace.last_byte_at = time.perf_counter()
            trace.closed_at = time.perf_counter()
            sustained = trace.sustained_s or 0.0
            if not trace.closed_by_peer and sustained >= minimum and trace.chunks > 1:
                trace.error = None
            elif trace.closed_by_peer or sustained < minimum:
                trace.error = 'CONNECTION_CLOSED'
                trace.detail = f'соединение прожило {sustained:.2f} с при минимуме {minimum:.2f} с'
            return trace
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            trace.error = 'CONNECTION_CLOSED'
            trace.detail = diagnostics.classification(exc)[1]
            trace.closed_at = time.perf_counter()
            return trace
        finally:
            if writer is not None:
                with contextlib.suppress(Exception):
                    writer.close()


@contextlib.asynccontextmanager
async def _probe_io(max_bytes, rate=None, *, usage=None):
    """Reserve one request and a body allowance before opening a connection."""
    from . import pipeline as chain
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    try:
        if isinstance(rate, Rate) and budget is not None:
            reservation = await rate.wait(budget=budget, max_bytes=max_bytes)
        else:
            if rate is not None:
                await rate.wait()
            reservation = await budget.reserve(max_bytes) if budget is not None else None
    except MeasurementDeferred as exc:
        # A capability adapter can translate exceptions into diagnostics.
        # The enclosing stage still needs to know this probe never started.
        if budget is not None:
            budget.exhausted = exc
        raise
    cap = reservation.bytes if reservation is not None else max_bytes
    if usage is None:
        usage = {}
    usage.update(max_bytes=cap, bytes=0)
    try:
        yield usage
    finally:
        if reservation is not None:
            await budget.settle(reservation, usage['bytes'])


@contextlib.asynccontextmanager
async def _http_io(proxy, config, rate, cap, factory):
    """Prepare a fresh client outside the pacing lock and admit only a ready stream.

    A factory can suspend or fail on entry. Never hold a shared start lock or
    spend a request during this step. Both pacing and the wait for body space
    use the job deadline, outside the per-request time allowance.
    """
    from . import pipeline as chain
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    try:
        # Older external meters expose only reserve/settle. A real job
        # can refuse a spent budget before constructing the client.
        if isinstance(budget, chain.RequestBudget):
            budget.check_available()
        if isinstance(rate, Rate):
            if rate.interval:
                async with rate._preparation:
                    await rate._wait_until_ready(budget)
                    if isinstance(budget, chain.RequestBudget):
                        budget.check_available()
            else:
                rate.check()
    except MeasurementDeferred as exc:
        if budget is not None:
            budget.exhausted = exc
        raise
    loop = asyncio.get_running_loop()
    usage = {}
    async with asyncio.timeout(config['timeout']) as timer, factory(proxy, config) as client, \
            contextlib.AsyncExitStack() as stack:
        async def dispatch(request=None):
            # One fresh client, one attempt. A redirect or authentication
            # retry must not reuse the first request's reservation.
            if usage:
                raise ValueError('unexpected second request')
            remaining = timer.when() - loop.time()
            if remaining <= 0:
                raise TimeoutError
            timer.reschedule(None)
            await stack.enter_async_context(_probe_io(cap, rate, usage=usage))
            timer.reschedule(loop.time() + remaining)
            if isinstance(rate, Rate):
                rate.dispatched()
            usage['started'] = time.monotonic()

        # HTTPX invokes the last request hook after asynchronous preparation
        # and immediately before handing the request to its transport.
        if isinstance(client, httpx.AsyncClient) and isinstance(rate, Rate):
            hooks = client.event_hooks['request']
            hooks.append(dispatch)
            stack.callback(hooks.remove, dispatch)
        else:
            # Injected simple clients expose only the stream boundary.
            await dispatch()
        yield client, usage


async def _read_probe_body(response, usage, *, chunks=None):
    """Read at most the reserved allowance, without an extra overflow read.

    A full buffer needs an unencoded Content-Length to prove it is complete;
    otherwise it is a truncated measurement, never evidence for an assertion.
    """
    cap = usage['max_bytes']
    body = bytearray()
    if cap <= 0:
        raise ValueError('BODY_TOO_LARGE')
    # HTTPX rechunks *after* decoding. Asking it for a full buffer hides
    # every byte preceding a disconnect or timeout. Other transports can
    # bound the read at the source, so still pass them the reservation.
    chunk_size = None if isinstance(response, httpx.Response) else cap
    if chunks is None:
        chunks = response.aiter_bytes(chunk_size=chunk_size)
    async for chunk in chunks:
        remaining = cap - len(body)
        if len(chunk) > remaining:
            # HTTPX may have already delivered the whole last chunk. Only
            # count it for length evidence. Never copy or hash the excess.
            usage['observed_bytes'] = len(body) + len(chunk)
            usage['bytes'] = cap
            raise ValueError('BODY_TOO_LARGE')
        body.extend(chunk)
        usage['bytes'] = len(body)
        if len(body) >= cap:
            complete = (response.headers.get('content-length') == str(len(body))
                        and not response.headers.get('content-encoding'))
            if not complete:
                raise ValueError('BODY_TOO_LARGE')
            break
    return bytes(body)


class _ReservedDownload:
    """Keep admission outside the speed test's transfer clock and timeout."""

    def __init__(self, transport, usage, rate):
        self.transport, self.usage, self.rate = transport, usage, rate

    async def download(self, target, *, options, reuse=False, trace=None):
        from dataclasses import replace
        from . import probes
        usage = self.usage
        extra = probes.download_kwargs(self.transport, reuse=reuse, trace=trace)
        usage['bytes'] = usage['max_bytes']  # conservative for older readers
        try:
            bounded = replace(target, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            result = await self.transport.download(bounded, options=options, **extra)
        except BaseException:
            # The whole-probe deadline cancels the reader before it can return.
            if trace is not None and trace.started_at is not None:
                usage['bytes'] = trace.bytes
            raise
        usage['bytes'] = result.bytes
        return result


class _BudgetedProbeTransport:
    """Apply pacing and the shared budget to each capability request."""

    def __init__(self, transport, rate=None):
        self.transport = transport
        self.rate = rate

    async def send(self, request, *, options):
        from dataclasses import replace
        async with _probe_io(request.max_bytes, self.rate) as usage:
            usage['bytes'] = usage['max_bytes']  # conservative on interruption
            bounded = replace(request, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            response = await self.transport.send(bounded, options=options)
            usage['bytes'] = len(response.body)
            return response

    async def send_stage(self, request, *, options):
        return await self.send(request, options=options)

    async def _capability(self, method, request, *, options, spec):
        from dataclasses import replace
        key = 'max_frame_bytes' if method == 'websocket' else 'max_bytes'
        request_cap = request.max_bytes or options.max_body_bytes
        cap = min(request_cap, int(spec.budget.get(key, request_cap)))
        async with _probe_io(cap, self.rate) as usage:
            usage['bytes'] = usage['max_bytes']
            bounded = replace(spec, budget={**spec.budget, key: usage['max_bytes']})
            request = replace(request, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            trace = await getattr(self.transport, method)(request, options=options, spec=bounded)
            usage['bytes'] = trace.bytes_in if method == 'websocket' else trace.bytes
            return trace

    async def websocket(self, request, *, options, spec):
        return await self._capability('websocket', request, options=options, spec=spec)

    async def hold(self, request, *, options, spec):
        return await self._capability('hold', request, options=options, spec=spec)


def _budgeted_transport(transport, rate=None):
    from . import pipeline as chain
    if rate is None and chain.CURRENT_REQUEST_BUDGET.get() is None:
        return transport
    return _BudgetedProbeTransport(transport, rate)


def _reference_length(target, response, usage):
    """Require a complete, unencoded GET with a corroborated exact length."""
    expected = target.get('max_body_bytes')
    if (not expected or expected != target.get('min_body_bytes') or usage['max_bytes'] != expected
            or target['method'] != 'GET' or response.status_code != 200
            or any(name in response.headers for name in ('content-encoding', 'transfer-encoding', 'content-range'))):
        return None
    observed = usage.get('observed_bytes', usage['bytes'])
    if response.headers.get('content-length') == str(observed):
        if observed == expected:
            return 'matched'
        return 'longer' if observed > expected else 'shorter'
    return None


async def request_once(proxy, target, config, rate, *, client_factory=None, body_observer=None,
                       content_reference=None):
    from . import http_outcomes, pipeline as chain
    deferred_response = None
    usage = {}
    expected = target.get('max_body_bytes')
    exact_length = (type(expected) is int and expected > 0
                    and type(target.get('min_body_bytes')) is int and expected == target['min_body_bytes'])
    length = None
    standard = comparison = None
    adaptive = isinstance(rate, _CheckRun) and config.get('adaptive_timeout')
    result = dict(ok=False, status=None, ms=None, bytes=0, error=None)
    try:
        if isinstance(rate, _CheckRun) and id(target) in rate._targets:
            profile = rate.profiles.get(id(target))
        else:
            profile = _response_profile(target, config['max_bytes'])
        cap = min(config['max_bytes'], profile.max_body_bytes) if profile else config['max_bytes']
        if profile is None and content_reference is None and body_observer is None:
            if isinstance(rate, _CheckRun) and rate.references:
                standard = rate.references.get(id(target))
            if standard is not None or '/.well-known/proxy-workbench/v1/' in target['url']:
                from . import personal_reference
                standard = standard or personal_reference.builtin(target)
        if adaptive:
            timeout = rate.timeout_for(target, config['timeout'])
            result['timeout_s'] = timeout
            if timeout < config['timeout']:
                config = dict(config, timeout=timeout,
                              connect_timeout=min(timeout, config.get('connect_timeout', timeout)))
        headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE), target['headers'])
        async with _http_io(proxy, config, rate, cap, client_factory or proxy_client) as (client, usage):
            if isinstance(proxy, str):
                from . import wire_report
                wire_report.watch(client, proxy, target, result)
            guard = getattr(rate, 'site_guard', None)
            if guard is not None:
                guard.before_request(rate)
            async with client.stream(target['method'], target['url'], headers=headers) as response:
                result['status'] = response.status_code
                if guard is not None and (response.status_code >= 300
                                          or response.headers.get('cf-mitigated') == 'challenge'):
                    guard.stop(rate, site=True)
                if response.status_code not in target['statuses']:
                    if isinstance(rate, Rate) and (
                            response.status_code == 429 or response.status_code in http_outcomes.TRANSIENT_TARGET_STATUSES):
                        try:
                            rate.defer(target, response.status_code, response.headers)
                        except MeasurementDeferred as deferred:
                            # Stream cleanup may itself raise a transport error.
                            # Only this response's own deferral takes precedence.
                            deferred_response = deferred
                            raise
                    result['error'] = f'HTTP_{response.status_code}'
                    result['error_stage'] = {407: 'auth', 429: 'rate_limit'}.get(response.status_code, 'target')
                    return result
                # A status-only success may be a request for human
                # verification. Record the refusal without keeping the
                # headers or reading an unrelated challenge body.
                status_only = (profile is None and response.status_code == 200 and target['method'] == 'GET'
                               and not target['contains'] and not target['sha256'])
                if ((status_only or standard) and response.headers.get('cf-mitigated') == 'challenge'
                        and response.headers.get('content-type', '').partition(';')[0].strip().lower() == 'text/html'):
                    result.update(error='CONTENT_MISMATCH', outcome='verification_required')
                    return result
                try:
                    if standard is not None:
                        body, comparison = await personal_reference.measure(response, usage, standard, _read_probe_body)
                    elif content_reference is None:
                        body = await _read_probe_body(response, usage)
                    else:
                        from . import personal_reference
                        body, result['reference_status'] = await personal_reference.measure(
                            response, usage, content_reference, _read_probe_body
                        )
                except ValueError as exc:
                    if str(exc) == 'BODY_TOO_LARGE' and usage['max_bytes'] < cap:
                        # The run cut the response short. This does not
                        # establish that the target's size rule failed.
                        result['budget_limited'] = True
                    raise
                finally:
                    result['bytes'] = usage['bytes']
                    if exact_length:
                        length = _reference_length(target, response, usage)
                if guard is not None and http_outcomes.verification_form(body, response.headers.get('content-type', '')):
                    guard.stop(rate, site=True)
                if profile is not None:
                    from . import probes
                    answer = probes.ProbeResponse(
                        status=response.status_code, body=body,
                        headers=(('content-type', response.headers.get('content-type', '')),))
                    outcome = probes.evaluate_response(profile, answer, body_limit=usage['max_bytes'])
                    # The optional diagnostic detail may contain private response data.
                    result['ok'] = outcome.ok
                    if not outcome.ok:
                        result.update(error=outcome.code, error_code=outcome.code,
                                      error_stage=diagnostics.stage_of(outcome.code))
                elif target['contains'] is not None and target['contains'].encode() not in body:
                    result['error'] = 'CONTENT_MISMATCH'
                elif ((status_only or standard) and
                      http_outcomes.verification_form(body, response.headers.get('content-type', ''))):
                    result.update(error='CONTENT_MISMATCH', outcome='verification_required')
                elif standard is not None:
                    if comparison == 'changed':
                        result['error'] = 'HASH_MISMATCH'
                    elif comparison != 'matched' and target['sha256']:
                        result.update(error='REFERENCE_UNVERIFIED', error_stage='assertion')
                    else:
                        result['ok'] = True
                elif target['sha256'] and hashlib.sha256(body).hexdigest() != target['sha256'].lower():
                    result['error'] = 'HASH_MISMATCH'
                else:
                    result['ok'] = True
                if body_observer is not None and result['ok']:
                    body_observer(body)
    except (chain.BudgetExhausted, MeasurementDeferred):
        raise
    except Exception as exc:
        if deferred_response is not None:
            raise deferred_response from None
        local = local_os_error(exc)
        if local is not None:
            if isinstance(rate, Rate) and _network_down(local):
                rate.network_down()
            # This machine ran out of sockets: no verdict about the proxy.
            raise
        # Broken proxies raise more than httpx errors (socksio parses raw replies).
        # The stage and the stable code come from the one classifier, so the
        # funnel in a diagnostic packet can tell "the proxy died at the TCP
        # stage" from "the target answered 503".
        result['ok'] = False
        too_large = isinstance(exc, ValueError) and str(exc) == 'BODY_TOO_LARGE'
        result['error'] = 'BODY_TOO_LARGE' if too_large else type(exc).__name__
        result['error_stage'], result['error_code'] = diagnostics.classification(result['error'] if too_large else exc)
        # A rejected CONNECT has a proxy response, no target response. Retain
        # only a leading status code, never the proxy's free-form reason.
        refused = isinstance(exc, httpx.ProxyError) and re.match(r'^([45][0-9]{2})(?:\s|$)', str(exc))
        if refused:
            result['proxy_status'] = int(refused[1])
            if result['proxy_status'] == 407:
                result.update(error='HTTP_407', error_stage='auth', error_code='AUTH_FAILED')
            else:
                result['outcome'] = 'proxy_rejected'
        elif (isinstance(exc, httpx.ProxyError) and proxy.startswith(('socks5://', 'socks5h://'))
              and str(exc) == 'Invalid username/password'):
            # HTTPX maps an RFC 1929 rejection to this local error. Never
            # attach the exception text or invent an HTTP response code.
            result.update(outcome='proxy_auth', error_stage='auth', error_code='AUTH_FAILED')
        elif isinstance(exc, httpx.TransportError):
            result['outcome'] = 'transport_error'
            if isinstance(exc, httpx.ProxyError) and proxy.startswith(('socks5://', 'socks5h://')):
                http_outcomes.record_socks5_refusal(result, str(exc))
    finally:
        start = usage.get('started')
        if start is not None:
            result['ms'] = round((time.monotonic() - start) * 1000, 2)
            if adaptive:
                rate.observe_latency(target, result)
        if result['error'] in ('CONTENT_MISMATCH', 'HASH_MISMATCH'):
            result['error_stage'] = 'assertion'
        if 'outcome' not in result:
            result['outcome'] = http_outcomes.classify(result)
        if ((length == 'longer' and result['error'] != 'BODY_TOO_LARGE')
                or (length == 'shorter' and result['error'] != 'BODY_TOO_SMALL')
                or (length == 'matched' and not result['ok'])):
            length = None
        if content_reference is not None and (
                result.get('outcome') == 'verification_required'
                or (not result['ok'] and result.get('error') != 'CONTENT_MISMATCH')):
            result['reference_status'] = 'unverified'
        if standard is not None:
            result['reference'] = 'unverified'
            if result['ok'] and comparison == 'matched':
                result['reference'] = 'matched'
            elif result['error'] == 'HASH_MISMATCH' and comparison == 'changed':
                result['reference'] = 'mismatch'
        elif target.get('sha256'):
            # evaluate_response checks the fingerprint before JSON assertions.
            if result['ok'] or result['error'] == 'JSON_ASSERT':
                result['reference'] = 'matched'
            elif result['error'] == 'HASH_MISMATCH':
                result['reference'] = 'mismatch'
            else:
                result['reference'] = 'unverified'
                if length in ('longer', 'shorter'):
                    result['reference_length'] = length
        elif exact_length:
            # Keep length-only evidence separate from SHA-256 counters.
            result['exact_length'] = length or 'unverified'
        if start is not None and (observe := getattr(rate, 'observe_interruption', None)):
            observe(target, result, deferred_response)
    return result


def _measurement_counts(samples):
    counts = http_outcomes.counts(samples)
    if 'reference_checks' in counts:
        changes = {}
        for sample in samples:
            if direction := sample.get('reference_length'):
                changes[direction] = changes.get(direction, 0) + 1
        if changes:
            counts['reference_length_checks'] = changes
    return counts


def summarize(proxy, samples, config):
    successful = [s['ms'] for s in samples if s['ok']]
    reliability = len(successful) / len(samples)
    per_target = []
    for i in range(len(config['targets'])):
        subset = [s for s in samples if s['target'] == i]
        per_target.append(sum(s['ok'] for s in subset) / len(subset) if subset else 0.0)
    median = statistics.median(successful) if successful else None
    jitter = statistics.pstdev(successful) if successful else None
    score = 100 * min(per_target) / (1 + (median + jitter) / 1000) if successful else 0
    return dict(proxy=proxy, reliability=reliability, min_target_reliability=min(per_target),
                latency_ms=median, jitter_ms=jitter, score=round(score, 5),
                successes=len(successful), requests=len(samples), checked_at=time.time(), samples=samples,
                **_measurement_counts(samples))


def _failure_limit(attempts, minimum):
    needed = max(1, math.ceil(minimum * attempts - 1e-9))
    return attempts - needed


def allowed_failures(config):
    """Failures per target a proxy may have and still pass, or None without fail-fast."""
    fail_fast = config.get('fail_fast')
    if not fail_fast:
        return None
    return _failure_limit(config['attempts'], fail_fast['min_success'])


def probe_plan(config):
    """The check mode and its limits, from the modes module.

    One place decides what "recheck" or "monitor" means and how long a single
    probe may take; the engine asks it instead of re-deriving the numbers, so a
    mode behaves the same from the CLI, the GUI and the API.
    """
    from . import probes
    mode = probes.resolve_mode(str(config.get('mode') or 'services'))
    connect = float(config.get('connect_timeout') or 4.0)
    read = float(config.get('timeout') or 8.0)
    attempts = max(1, int(config.get('attempts') or 1))
    targets = max(1, len(config.get('targets') or ()))
    # This estimate can be larger than the probe engine's ceiling even
    # for valid defaults (20 targets x 3 attempts). Bound only the derived
    # value. User timeouts, attempt limits and the run deadline still apply.
    bounds = probes.LIMITS['whole_probe_timeout_s']
    estimate = (connect + connect + read) * attempts * targets
    options = probes.validate_options({
        'attempts': attempts,
        'connect_timeout_s': connect,
        # A handshake cannot outlive the connect it grows out of, so it is the
        # same bound -- stated once, measured once.
        'handshake_timeout_s': connect,
        'read_timeout_s': read,
        'whole_probe_timeout_s': min(bounds.maximum, max(bounds.minimum, estimate)),
        'max_body_bytes': int(config.get('max_bytes') or 262144),
    })
    return mode, options


def capability_manifest():
    """What is really measured, and what is declared unsupported.

    A websocket, a long connection, a media segment, UDP or HTTP/3 is not
    measured here, so it is reported as unsupported rather than as a passing
    probe that only ever did a GET.
    """
    from . import probes
    return probes.probes_manifest()


def plan_outcome_of(proxy, config, mode, samples, *, own_ips=None, minimums=None, passed=None, timed_rules=()):
    """The ``probes`` verdict of what ``request_once`` already measured.

    The samples are the network work; the *level of evidence* is a rule of
    :mod:`probes`, so it is asked there instead of being re-derived here.  That
    is what keeps the promise of F01: a row measured in ``tcp``/``handshake``
    can never carry ``transfer_ok`` even when a target answered on a later
    attempt, because ``evidence_for`` reads the mode's own ladder.
    """
    from . import probes
    outcomes = []
    by_probe = {}
    for sample in samples:
        by_probe.setdefault(sample.get('target'), []).append(sample)
    for index, target in enumerate(config['targets']):
        subset = by_probe.get(index, ())
        successes = sum(item['ok'] for item in subset)
        threshold = minimums[index] if minimums is not None else 1.0
        ok = successes > 0 and successes / len(subset) + 1e-12 >= threshold
        last = subset[-1] if subset else {}
        if last.get('confirmation') and not last['ok']:
            # A high average cannot compensate for a failed confirmation.
            ok = False
        failure = next((item for item in reversed(subset) if not item['ok']), {})
        slow = None
        if timed_rules and timed_rules[index].max_latency_ms is not None:
            slow = next((item for item in subset if item['ok']
                         and timed_rules[index].exceeds_latency(item.get('ms'))), None)
            if slow is not None:
                # Keep the HTTP sample intact. The response was valid but
                # missed the service's latency requirement.
                ok = False
                failure = slow
        body_limit = int(config.get('max_bytes') or 0) or None
        if type(target.get('max_body_bytes')) is int and target['max_body_bytes'] > 0:
            body_limit = min(body_limit or target['max_body_bytes'], target['max_body_bytes'])
        outcomes.append(probes.TargetOutcome(
            target_id=str(target.get('name') or index), ok=ok,
            code='E_TARGET_LATENCY_EXCEEDED' if slow is not None else failure.get('error_code') or failure.get('error'),
            stage='target' if slow is not None else failure.get('error_stage'), status=(failure or last).get('status'),
            bytes=sum(item.get('bytes') or 0 for item in subset),
            attempts=len(subset), url=str(target.get('url') or ''),
            total_ms=(failure or last).get('ms'), body_limit=body_limit,
            connection='cold'))
    ok = bool(outcomes) and (all(item.ok for item in outcomes) if passed is None
                             else passed and any(item.ok for item in outcomes))
    span = max((item.get('ms') or 0.0 for item in samples), default=0.0)
    finished = time.time()
    return probes.PlanOutcome(
        endpoint=proxy, mode=mode.name, base=mode.base or mode.name,
        evidence='none', ok=ok, targets=tuple(outcomes),
        code=None if ok else next((item.code for item in outcomes if not item.ok), None),
        stage=None if ok else next((item.stage for item in outcomes if not item.ok), None),
        requested_mode=mode.requested or mode.name,
        started_at=finished - span / 1000.0, finished_at=finished)


async def _check_target_batch(proxy, config, rate, start, width):
    """Run distinct targets in one attempt. Preserve target order on return."""
    targets = config['targets']
    if width == 1:
        return [await request_once(proxy, targets[start], config, rate)]
    tasks = [asyncio.create_task(request_once(proxy, target, config, rate))
             for target in targets[start:start + width]]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        # A local resource failure, cancellation or exhausted budget is not
        # a partial verdict. Finish closing the other transports before exit.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


async def check_proxy(proxy, config, rate, own_ips=None):
    from . import pipeline as chain, probes
    samples = []
    mode, _options = rate.plan_for(config) if isinstance(rate, _CheckRun) else probe_plan(config)
    targets = config['targets']
    limits = rate.failure_limits if isinstance(rate, _CheckRun) else None
    minimums = rate.minimums if isinstance(rate, _CheckRun) else None
    if minimums is None and config.get('fail_fast'):
        minimums = (config['fail_fast']['min_success'],) * len(targets)
    optional = rate.optional_services if isinstance(rate, _CheckRun) else ()
    timed_rules = rate.timed_rules if isinstance(rate, _CheckRun) else ()
    failed_optional = set() if optional else None
    if limits is None:
        limits = (allowed_failures(config),) * len(targets)
    failures = [0] * len(targets)
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    parallel = (budget is not None and budget.hosts is not None
                and budget.hosts.max_per_host > 1 and not budget.hosts.min_interval_s
                and len(targets) > 1)
    transport = Transport(proxy, config)
    confirm = config.get('confirm_passed') is True

    def report(*, aborted=False, error=None):
        row = summarize(proxy, samples, config)
        row['mode'] = mode.name
        if aborted:
            row['aborted'] = True
        outcome = plan_outcome_of(proxy, config, mode, samples, minimums=minimums,
                                  passed=False if aborted or error else None, timed_rules=timed_rules)
        if confirm:
            row['confirmed'] = error is None
            if error:
                # Preserve actual ratios, but forbid a later, more lenient
                # selection from admitting an unconfirmed measurement.
                if error == 'E_CONFIRMATION_REQUIRED':
                    error = outcome.code or error
                row.update(error=error, error_code=error, error_stage=outcome.stage or 'target')
        return _stamp_evidence(row, outcome)

    for attempt in range(config['attempts'] + int(confirm)):
        confirming = attempt == config['attempts']
        if confirming:
            # URL profiles share one threshold across mandatory targets.
            # Test the original rounds before another success can lift it.
            baseline = summarize(proxy, samples, config)
            if not result_allowed(baseline, minimums[0] if minimums else 1.0):
                return report(error='E_CONFIRMATION_REQUIRED')
            if not matches_selection(baseline, max_latency=getattr(rate, 'max_latency', None)):
                return report(error='E_STATE_LATENCY')
        index = 0
        while index < len(targets):
            if failed_optional and optional[index] in failed_optional:
                index += 1
                continue
            end = index + 1
            if parallel and not confirming:
                # Do not speculate past a decisive result. Independent
                # alternatives can overlap while every possible loss in
                # this batch still leaves the requested quorum reachable.
                urls = {targets[index]['url']}
                at_risk = set() if optional else None
                last = min(len(targets), index + min(budget.hosts.max_per_host, probes.MAX_TARGETS))
                while end < last:
                    if failed_optional and optional[end] in failed_optional:
                        break
                    limit = limits[end - 1]
                    if ((timed_rules and timed_rules[end - 1].max_latency_ms is not None)
                            or (limit is not None and failures[end - 1] >= limit)):
                        if not optional or not optional[end - 1]:
                            break
                        at_risk.add(optional[end - 1])
                        if len(failed_optional) + len(at_risk) > rate.optional_failures:
                            break
                    if at_risk and optional[end] in at_risk:
                        break
                    if targets[end]['url'] in urls:
                        break
                    urls.add(targets[end]['url'])
                    end += 1
            if end == index + 1:
                batch = [await request_once(proxy, targets[index], config, rate)]
            else:
                async with budget.target_slots(end - index, config['max_bytes']) as width:
                    batch = await _check_target_batch(proxy, config, rate, index, width)
            for sample in batch:
                if sample.get('budget_limited'):
                    raise chain.BudgetExhausted(chain.E_LIMIT_BUDGET, 'Response cut short by the byte budget.')
                samples.append(dict(sample, target=index, attempt=attempt + 1))
                if confirming:
                    samples[-1]['confirmation'] = True
                    if not sample['ok']:
                        return report(aborted=True, error='E_CONFIRMATION_FAILED')
                failures[index] += not sample['ok']
                limit = limits[index]
                slow = timed_rules and sample['ok'] and timed_rules[index].exceeds_latency(sample.get('ms'))
                if slow or (limit is not None and failures[index] > limit):
                    if optional and optional[index] and len(failed_optional) < rate.optional_failures:
                        # Every URL in a service must meet its threshold. Once
                        # one cannot, spend no further attempts on that service.
                        failed_optional.add(optional[index])
                        index += 1
                        continue
                    return report(aborted=True, error='E_CONFIRMATION_REQUIRED' if confirm else None)
                index += 1
    row = report()
    # The judge is asked only through proxies that already work for a target.
    if config.get('anonymity') and own_ips and row['successes']:
        row['anonymity'] = await judge_proxy(proxy, config, rate, own_ips)
    # Bandwidth is measured only for proxies that work for every target.
    if config.get('speedtest') and row['min_target_reliability'] > 0:
        row['speed'] = await measure_speed(proxy, config, rate)
    # The capability kinds F20 added are measured only where the module says
    # they can be, and each one files its own state; a transport that cannot do
    # them says so instead of silently reporting the basic ladder.
    if config.get('capabilities'):
        row['capabilities'] = await check_capabilities(proxy, config, transport, rate=rate)
    return row


def _stamp_evidence(row, outcome):
    """Put the ladder's verdict into the row, so the level is not re-derived."""
    from . import probes
    row['evidence'] = probes.evidence_for(outcome)
    row['is_working'] = probes.is_working(outcome)
    row['code'] = outcome.code
    row['stage'] = outcome.stage
    row['probe_targets'] = [item.to_public() for item in outcome.targets]
    groups = [[] for _ in outcome.targets]
    for sample in row['samples']:
        groups[sample['target']].append(sample)
    for target, samples in zip(row['probe_targets'], groups):
        count = sum(sample['ok'] for sample in samples)
        attempts = target['attempts']
        target.update(successes=count, reliability=count / attempts if attempts else None,
                      skipped=not attempts, **_measurement_counts(samples))
    return row


async def check_capabilities(proxy, config, transport=None, *, rate=None):
    """Run the declared capability kinds and file one state per kind.

    Each kind is measured by :mod:`probes` against the very same
    :class:`Transport` the basic ladder uses, so "websocket supported" means a
    real 101 and a real pong came back through this proxy -- never a promise.
    """
    from . import probes
    transport = _budgeted_transport(transport or Transport(proxy, config), rate)
    settings = {'mode': 'collect_only', 'capabilities': config.get('capabilities')}
    try:
        plan = probes.build_plan(settings)
    except probes.ProbeError as exc:
        return [{'kind': 'unknown', 'id': 'capabilities', 'state': 'error', 'code': exc.code,
                 'detail': exc.detail, 'connection': 'cold', 'metrics': {}}]
    results = []
    for spec in plan.capabilities:
        outcome = await probes.run_capability(spec, plan.options, transport)
        results.append(outcome.to_public())
    return results


async def measure_speed(proxy, config, rate):
    """Download throughput through the proxy in Mbit/s, counted from the first response byte.

    The window, the minimums and the "one chunk is not a measurement" rule are
    :mod:`probes`' -- this function only supplies the bytes. Only confirmed
    measurements populate mbps. Partial estimates stay separate.
    """
    from . import probes
    test = config['speedtest']
    target = probes.validate_speed_target({'url': test['url'], 'max_bytes': int(test.get('max_bytes') or 5_000_000),
                                           'timeout_s': test.get('timeout_s')})
    mode, options = rate.plan_for(config) if isinstance(rate, _CheckRun) else probe_plan(config)
    if target.timeout_s is not None and target.timeout_s > options.whole_probe_timeout_s:
        # The scanner derives this estimate from unrelated service attempts.
        # Extend only this download's local copy. The outer job deadline,
        # per-read timeout, connection timeout and byte reservation still apply.
        from dataclasses import replace
        options = replace(options, whole_probe_timeout_s=target.timeout_s)
    async with _probe_io(target.max_bytes, rate) as usage:
        transport = _ReservedDownload(Transport(proxy, config), usage, rate)
        measurement = await probes.run_speed_test(target, options, transport)
    result = dict(measurement.to_public())
    result['max_bytes'] = usage['max_bytes']
    # The historical keys stay: the row, the profile evaluation and the export
    # all read them.  `ms` is the whole-probe time the old row carried.
    result['mbps'] = measurement.mbps
    result['bytes'] = measurement.bytes
    result['ms'] = measurement.total_ms if measurement.total_ms is not None else measurement.transfer_ms
    result['error'] = None if measurement.state == 'ok' else (measurement.code or measurement.state)
    return result


async def detect_own_ips(config):
    """IPs of this machine as the judge sees them; kept in memory only.

    ``global_only=False`` is deliberate: a self-hosted judge echoes the
    loopback or LAN address it saw, and dropping it left the baseline empty --
    which then made every endpoint look "elite" for want of a comparison, or
    "unknown" because the judge could not be verified.  The judge host's own
    addresses are still subtracted, so its server address never becomes ours.
    """
    url = config['anonymity']['judge_url']
    headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE))
    async with httpx.AsyncClient(trust_env=False, verify=TLS, timeout=config['timeout'],
                                 follow_redirects=False) as client:
        body = await anonymity.fetch_judge(client, url, headers)
    own = anonymity.extract_public_ips(body.decode('utf-8', errors='replace'), global_only=False)
    # Judges such as azenv also print their own server address; never treat it as ours.
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(urlsplit(url).hostname, None)
        own -= {ipaddress.ip_address(info[4][0].split('%')[0]).compressed for info in infos}
    except (OSError, ValueError):
        pass
    if not own:
        raise ValueError('judge URL не показал IP этого устройства')
    return own


async def judge_proxy(proxy, config, rate, own_ips):
    """The anonymity verdict, with the code that explains an ``unknown``.

    ``classify_detail`` and not ``classify``: the two-key form throws away the
    very thing the user needs when the level is ``unknown`` -- whether the
    answer was empty, a CAPTCHA, or an unverified judge -- and it throws away
    the exit address the judge itself labelled.  Both now travel into the row.
    """
    from . import pipeline as chain
    from . import wire_report
    usage = {}
    response = None

    def observed(*args, **kwargs):
        return dict(anonymity.result(*args, **kwargs),
                    observation=wire_report.judge_fields(response, usage, own_ips))

    headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE))
    try:
        async with _http_io(proxy, config, rate, anonymity.MAX_JUDGE_BYTES, proxy_client) as (client, usage):
            async with client.stream('GET', config['anonymity']['judge_url'], headers=headers) as response:
                if not 200 <= response.status_code < 300:
                    raise ValueError(f'HTTP_{response.status_code}')
                body = await _read_probe_body(response, usage)
    except (chain.BudgetExhausted, MeasurementDeferred):
        raise
    except ValueError as exc:
        return observed('unknown', error=str(exc), started=usage.get('started'))
    except Exception as exc:
        # An anonymity check that failed is unknown, never a pass: the level the
        # user asked for is not granted on a failed request.
        return observed('unknown', error=diagnostics.classification(exc)[1], started=usage.get('started'))
    # ``judge_verified`` says the direct bootstrap really did show one of our
    # addresses.  Without that baseline an echo that leaks nothing proves
    # nothing, and the level stays ``unknown`` rather than ``elite``.
    detail = anonymity.classify_detail(body, own_ips, judge_verified=bool(own_ips))
    return observed(detail['level'], detail['signals'], started=usage.get('started'),
                            exit_address=detail.get('exit_ip') or anonymity.exit_ip(body),
                            code=detail.get('code'))


def fit_workers(requested):
    """How many full checks this process can really run at once.

    The same descriptor arithmetic the chain derives its own worker count from
    (``open_fd_budget``), so the pre-check sizing and the run agree.
    """
    try:
        return max(1, min(requested, (open_fd_budget(requested) - 32) // FDS_PER_REQUEST))
    except (ImportError, OSError, ValueError):
        return min(requested, 128)


def fit_prefilter(workers, requested):
    """Connections left for the reachability pre-check once the full-check workers are counted."""
    if requested <= 0:
        return 0
    if os.name == 'nt':
        # The Windows proactor loop has no per-process select() limit.
        return requested
    return max(1, min(requested, fit_workers(workers + requested) - workers))


#: Connect errors that describe this machine running out of something, not the
#: proxy being dead.  They are raised instead of becoming ``UNREACHABLE``: a
#: verdict about the proxy would be wrong, and the adaptive limit must see them.
NETWORK_DOWN_ERRNOS = frozenset((errno.ENETDOWN, 10050))  # includes Winsock WSAENETDOWN


def _network_down(exc):
    return exc.errno in NETWORK_DOWN_ERRNOS or getattr(exc, 'winerror', None) == 10050


# Winsock may supply the socket code in either errno or winerror. Some
# Python builds translate it to the equivalent POSIX errno first.
_LOCAL_RESOURCES = {10024: 'handles', 10049: 'address', 10055: 'memory'}
_LOCAL_RESOURCES.update({getattr(errno, symbol): reason for symbol, reason in (
    ('EMFILE', 'handles'), ('ENFILE', 'handles'), ('EADDRNOTAVAIL', 'address'),
    ('ENOMEM', 'memory'), ('ENOBUFS', 'memory')) if hasattr(errno, symbol)})
LOCAL_CONNECT_ERRNOS = frozenset(_LOCAL_RESOURCES)


def local_resource(exc):
    if isinstance(exc, socket.gaierror):
        if exc.errno is not None and exc.errno == getattr(socket, 'EAI_MEMORY', None):
            return 'memory'
        return None
    if isinstance(exc, OSError):
        return _LOCAL_RESOURCES.get(getattr(exc, 'winerror', None)) or _LOCAL_RESOURCES.get(exc.errno)
    return None


def local_os_error(exc):
    """The local-resource ``OSError`` behind ``exc`` (httpx wraps it), or None."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, OSError) and (local_resource(exc) is not None
                                       or (not isinstance(exc, socket.gaierror) and _network_down(exc))):
            return exc
        exc = exc.__cause__ or exc.__context__
    return None


class EndpointConcurrency(AdaptiveConcurrency):
    """The scan's adaptive limit: only local trouble counts as overload.

    A proxy that refuses, times out or answers garbage is a verdict about that
    proxy.  Counting it as a failed measurement walked the limit down to one
    in-flight check on any real corpus -- most public addresses are dead -- and
    the run crawled through its timeouts one by one.  Outcomes that carry the
    measurement stage they failed at are verdicts; an outcome without one (a
    runner that raised, e.g. out of descriptors) still shrinks the limit.
    """

    def observe_outcome(self, outcome):
        return self.observe(outcome.ok or bool(outcome.failed_stage), outcome.latency_s)


async def reachable(proxy, timeout):
    """Whether anything accepts a TCP connection at the proxy's address."""
    _, host, port = formats.split(proxy)
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except (asyncio.TimeoutError, ValueError):
        return False
    except OSError as exc:
        if local_os_error(exc) is not None:
            raise
        return False
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()
    return True


def unreachable_result(proxy):
    return dict(proxy=proxy, reliability=0, min_target_reliability=0,
                latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                checked_at=time.time(), samples=[], error='UNREACHABLE')


def blocked_result(proxy, verdict):
    return dict(proxy=proxy, reliability=0, min_target_reliability=0,
                latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                checked_at=time.time(), samples=[], reputation=verdict)


def exit_address_of(row):
    """The exit address a row confirms, or ``''``.

    The judge writes `anonymity.exit_ip`; a top-level `exit_ip` is accepted too,
    because a row imported from elsewhere may carry it there.  A row without a
    confirmed exit confirms nothing, and "no exit IP" is not "exit == proxy IP".
    """
    if not isinstance(row, dict):
        return ''
    anonymity = row.get('anonymity')
    if isinstance(anonymity, dict):
        value = anonymity.get('exit_ip')
        if isinstance(value, str) and value:
            return value
    value = row.get('exit_ip')
    return value if isinstance(value, str) else ''


def measurement_requests(row):
    """How many HTTP requests one measurement spent, for the resource budget.

    A row without samples spent nothing known: a refused verdict and a proxy that
    died before the first request are not charged with a request they never made.
    """
    if not isinstance(row, dict):
        return 0
    try:
        return max(0, int(row.get('requests') or 0))
    except (TypeError, ValueError):
        return 0


def measurement_bytes(row):
    """How many response bytes one measurement read, for the resource budget."""
    if not isinstance(row, dict):
        return 0
    total = 0
    for sample in row.get('samples') or ():
        if isinstance(sample, dict):
            try:
                total += max(0, int(sample.get('bytes') or 0))
            except (TypeError, ValueError):
                continue
    speed = row.get('speed')
    if isinstance(speed, dict):
        try:
            total += max(0, int(speed.get('bytes') or 0))
        except (TypeError, ValueError):
            pass
    return total


# Give a waiting pause/cancel and progress readers a turn during a slow
# check without committing every individual result in a busy stream.
SCAN_IDLE_COMMIT_S = 0.15
SCAN_CHECKPOINT_S = 1.0


def _candidate_host(proxy):
    """The host part of ``scheme://host:port``: the unit the per-host limit counts."""
    rest = proxy.partition('://')[2] or proxy
    return rest.rpartition(':')[0] or rest


def _candidate_line_bytes(proxy):
    """UTF-8 length of one canonical address, including its line terminator."""
    return (len(proxy) if proxy.isascii() else len(proxy.encode('utf-8'))) + 1


class HostSpread:
    """First port of every host at once, further ports of a host in later rounds."""

    def __init__(self):
        self._seen: set[str] = set()
        self._later: dict[str, list[str]] = {}

    def admit(self, proxy):
        """True when ``proxy`` may go out now; otherwise it is kept for a round."""
        host = _candidate_host(proxy)
        if host in self._seen:
            self._later.setdefault(host, []).append(proxy)
            return False
        self._seen.add(host)
        return True

    def rounds(self, *, page_size=None):
        """Drain in host rounds, optionally packing that order into bounded pages."""
        if page_size is not None and page_size < 1:
            raise ValueError('page_size must be positive')
        # Walk the first round without copying all host keys. Only hosts
        # with another port need to be kept for the following round.
        active = self._later.values()
        batch, index = [], 0
        while active:
            following = []
            for ports in active:
                batch.append(ports[index])
                if index + 1 < len(ports):
                    following.append(ports)
                if len(batch) == page_size:
                    yield batch
                    batch = []
            self._later.clear()
            active = following
            index += 1
            if page_size is None:
                yield batch
                batch = []
        if batch:
            yield batch

#: What one in-flight measurement really holds open: the socket, the TLS session
#: and the connection a redirect chain may still open.
FDS_PER_REQUEST = 3

#: Descriptors the process keeps for everything that is not a probe: the
#: database, the report file, the standard streams, the loop's own fd.
RESERVED_FDS = 128

#: The RAM one in-flight measurement may hold, and the ceiling over all of them.
#: The share follows the body's own cap, so a profile that allows a bigger
#: response reserves a bigger share instead of the ceiling being exceeded in
#: silence.
DEFAULT_RAM_PER_INFLIGHT = 256 * 1024
DEFAULT_MAX_RAM_BYTES = 64 * 1024 * 1024
#: Upper bound of the reserved body memory of one scan, whatever --workers says.
MAX_SCAN_RAM_BYTES = 1024 * 1024 * 1024


def scan_ram_budget(workers, ram_per_inflight, *, available_bytes=None):
    """Reserve up to a quarter of available memory for response bodies.

    Leave room for decoding, TLS, SQLite and other processes. Always permit
    one measurement, even when its configured maximum exceeds that share.
    """
    wanted = max(DEFAULT_MAX_RAM_BYTES, ram_per_inflight * max(1, int(workers)))
    ceiling = MAX_SCAN_RAM_BYTES
    if available_bytes is not None:
        ceiling = min(ceiling, available_bytes // 4)
    return min(wanted, max(ceiling, ram_per_inflight))


def _check_workers(workers, pending, targets, max_per_host, min_host_interval_s):
    """Keep enough capacity for independent targets of a single endpoint."""
    width = 1 if min_host_interval_s else max(1, min(max_per_host, len(targets)))
    return max(1, min(workers, pending * width))


def _requests_per_item(config, pending, maximum, *, judge=False):
    """Estimate the requests for one complete check only when the cap can bind."""
    if maximum is None or pending < 2:
        return 1
    rounds = int(config.get('attempts') or 1) + int(bool(config.get('confirm_passed')))
    cost = rounds * len(config.get('targets') or ())
    cost += int(bool(config.get('speedtest'))) + int(judge)
    for spec in config.get('capabilities') or ():
        if isinstance(spec, dict):
            cost += 2 if spec.get('kind') == 'media' else 1
    return cost if 1 < cost <= maximum < cost * pending else 1


def _check_budgets(config, workers, *, source_bytes, max_requests, max_bytes, deadline_s,
                   max_stored_results=4096):
    """Direct tests and database scans share one set of resource limits."""
    from . import pipeline as chain
    from .memory_limits import available_memory_bytes
    workers = max(1, int(workers))
    ram = max(int(config.get('max_bytes') or 0), DEFAULT_RAM_PER_INFLIGHT)
    available = available_memory_bytes() if workers > 1 else None
    budget = scan_ram_budget(workers, ram, available_bytes=available)
    slots = min(workers, budget // ram)
    fds = open_fd_budget(slots)
    return chain.Budgets(
        max_inflight=workers, max_open_fds=fds,
        fds_per_request=FDS_PER_REQUEST, max_ram_bytes=budget,
        ram_per_inflight_bytes=ram, max_queue_items=max(2 * min(slots, fds // FDS_PER_REQUEST), 64),
        max_results_pending=64, max_stored_results=max_stored_results, max_source_bytes=source_bytes,
        max_requests=max_requests, max_bytes=max_bytes, deadline_s=deadline_s)


def _raise_open_fds(requested):
    """Ask the kernel for the descriptors ``requested`` probes need and report
    what the process really has."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        desired = requested * FDS_PER_REQUEST + RESERVED_FDS
        if soft < desired:
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE,
                                   (min(desired, hard) if hard != resource.RLIM_INFINITY else desired, hard))
                soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
            except (OSError, ValueError):
                pass
        return soft
    except (ImportError, OSError, ValueError):
        return 256


def open_fd_budget(requested):
    """The descriptors this run may spend on probes.

    What the kernel grants, not what the user typed: a worker count nobody can
    open the sockets for is a number the run only discovers at EMFILE.  The
    chain derives its worker count from this (F12, resources not workers).
    """
    return max(FDS_PER_REQUEST * 4, _raise_open_fds(requested) - RESERVED_FDS)


def _worked(row):
    """Whether the measurement itself worked, before the run's own policy.

    A proxy that answered is a different fact from a proxy this run is willing
    to publish, and the expensive stage needs the first to decide the second.
    """
    if not isinstance(row, dict) or row.get('error') or row.get('error_code'):
        return False
    return bool(core.reliability_fraction(row.get('min_target_reliability')))


def _finished_probe(row, proxy):
    """A missing or mismatched observation cannot replace a finished check."""
    return (isinstance(row, dict) and row.get('proxy', proxy) == proxy
            and core._number(row.get('checked_at')) is not None
            and (bool(row.get('error') or row.get('error_code'))
                 or core.reliability_fraction(row.get('min_target_reliability')) is not None))


#: The target the expensive stage spends on: somebody else's judge service and a
#: body-sized download.  It has its own limits so one slow or rate-limited
#: third party cannot eat the run (pipeline.TargetPolicy).
EXPENSIVE_TARGET = 'judge'


def _already_canonical(value):
    """The normaliser the chain uses for a candidate from the collection.

    ``collect`` already ran the project's one normaliser, and the collection
    stores what it returned; normalising a second time would be a second
    grammar for the same address.  The chain still refuses
    anything it cannot split into a scheme, a host and a port, so a corrupt
    candidate is rejected and counted rather than measured.
    """
    return value or None


def exit_address_possible(config, probe, expensive_probe):
    """Whether this run can produce a confirmed exit address at all.

    Only the judge reports one.  Without it the unit "N confirmed exit IPs" is
    not a small target, it is an impossible one, and a run that sweeps the whole
    corpus to discover that is a run that spent everything to say nothing.  A
    caller that injects its own probe may put the address there itself, so only
    the product's own probe is asked.
    """
    return bool(config.get('anonymity')) or expensive_probe is not None or probe is not check_proxy


# Keep the actual built-in runner distinct from injected probes. A custom
# runner can have its own attempt counts and timeout contract.
_HTTP_CHECKER = check_proxy


async def scan(db, config, *, workers=128, rate=100, recheck=False, probe=_HTTP_CHECKER, progress=True, on_progress=None, min_success=2/3, screen=None, denylist=None, min_anonymity='any', protocol='all', max_latency=None,
               countries=(), country_exclude=(), country_basis='endpoint', country_unknown='exclude',
               country_of=None, want=0, recheck_passing=False, prefilter=0, prefilter_timeout=3,
               exclude_hosting=False, provider_of=None, run_state=None,
               collection_id=None, profile_revision=1, max_age_seconds=None, profile_id=None,
               access=None, job_id=None, job_store=None, deadline_s=None,
               max_requests=None, max_bytes=None, count_what='endpoint', cancel_on_goal=False,
               max_per_host=1, min_host_interval_s=0.0, target_inflight=2, expensive_probe=None,
               open_job=None, service_limits=None, include_finished=False, on_checkpoint=None,
               _batches=None, _gui_progress=False, _finished_only=False, _after_item_rowid=None,
               _scheduled_quarantine=False, site_guard=None, _recovery_run=None):
    """Check every pending candidate of the profile.

    The run *is* the chain of ``pipeline.py`` — the same ``Pipeline``,
    ``Budgets``, ``ResourceGate``, ``AdaptiveConcurrency``, ``HostLimiter``,
    ``TargetPolicy``, ``Ledger`` and ``FindPolicy`` the module documents, driven
    by ``run``'s own sources and runners.  Nothing here re-implements a rule that
    already has one owner: the worker count is derived from the descriptor and
    RAM budgets rather than taken from ``--workers`` as a constant, the request
    and byte totals are reserved before a measurement and charged with what it
    really spent, per-host and per-target limits hold, and the three units of
    ``--want`` are three different numbers.

    The stages, from cheap to expensive:

    * ``cheap`` — a TCP connect, when ``prefilter`` is on.  Most public
      addresses are dead, and dropping them there is far faster than a full
      request with its own connect timeout.  ``prefilter`` says *whether* the
      stage runs; how many connects it makes at once is a consequence of the
      budgets like everything else.
    * ``basic`` — the reputation screen and then one request through every
      target of the profile.  This is ``probe``, unchanged, so a caller that
      injects its own probe still gets exactly the measurements it injected.
    * ``expensive`` — ``expensive_probe``, when the caller supplies one: the
      judge and the bandwidth download, the two things only a proxy that already
      works may cost.  They are a separate stage so that somebody else's service
      and a body-sized download are bounded by the per-target limits and by the
      run's byte budget instead of sitting outside them.

    ``job_store`` hands the run to the persistent lifecycle of ``jobs.py``: the
    queue, the per-item states and the events come from there, so a cancel, a
    crash or a restart keeps the last completed result and the queue of
    unfinished items.  ``deadline_s``, ``max_requests`` and
    ``max_bytes`` are the resource budgets of ``pipeline.py`` -- one global
    time and one request/byte ceiling instead of ``attempts x targets`` per
    address.

    ``open_job`` registers the job once the scope is known, for a run whose
    queue only this function can name (a ``--watch`` round re-checks the
    addresses that pass): it is called with the addresses the run will measure
    and returns the job id.

    The durable worker saves on_checkpoint counters on this connection
    before the transaction containing the corresponding results commits.
    """
    limiter = _batches.limiter if _batches is not None else _recovery_run
    if limiter is None:
        limiter = _CheckRun(rate, config, prepare_plan=probe is _HTTP_CHECKER or service_limits is not None,
                            min_success=min_success, service_limits=service_limits)
        if _batches is not None:
            _batches.limiter = limiter
    limiter.max_latency = max_latency
    limiter.site_guard = site_guard
    denylist = denylist or Denylist.empty()
    policy = config.get('reputation', {})
    strict = bool(policy.get('strict', False))
    active_denylist = denylist if policy.get('local_enabled', True) else None
    _require_readable_denylist(active_denylist)
    if active_denylist and active_denylist.rules and policy.get('denylist_digest') != active_denylist.digest:
        # A queued profile can predate an edit to the rule file. Attribute
        # the rejection to the actual rules without changing profile identity.
        policy = make_policy(policy, active_denylist)
    if not config.get('anonymity'):
        min_anonymity = 'any'
    encoded = json.dumps(config, sort_keys=True)
    profile = profile_id or hashlib.sha256(encoded.encode()).hexdigest()[:20]
    db.execute('INSERT OR IGNORE INTO profiles(id, config, digest, created_at) VALUES (?, ?, ?, ?)',
               (profile, encoded, profile, time.time()))
    countries = frozenset(countries or ())
    country_of = country_of or (lambda proxy: None)
    # The scope is fixed here and pinned into every row: the same collection, the
    # same profile revision and the same access revision must be visible to the
    # GUI, the API and the gateway, or a consumer could mix two measurements.
    collection_id = ensure_collection(db, collection_id)
    access = as_access(access)
    network_id = snapshot_network(config)
    # The same criterion the export uses, so a row the check narrows and a row
    # the export drops are the same row for the same reason.
    criterion = country_criterion(countries, country_exclude, country_basis, country_unknown)
    admission_policy = core.Policy(
        max_age_seconds=float(max_age_seconds if max_age_seconds else MIN_FRESHNESS_SECONDS),
        min_success=policy_min_success(min_success), min_anonymity=min_anonymity, strict=strict,
        countries=countries, denied=frozenset(active_denylist.proxies) if active_denylist else frozenset(),
        max_latency_ms=max_latency,
        country_criterion=criterion, exit_country_of=country_of,
        deny_match=active_denylist.match if active_denylist is not None else None,
        protocol_of=proxy_protocol, country_of=country_of,
        hosting_of=(lambda proxy: is_hosting(proxy, provider_of)) if exclude_hosting else None,
        exclude_hosting=bool(exclude_hosting))
    engine = core.AdmissionEngine(admission_policy)
    frozen_candidates = None
    finished_candidates = set()
    if job_id is not None and job_store is not None:
        from .jobs import TERMINAL_ITEM_STATES
        frozen_candidates = set()
        removed = False
        tail, params = '', (collection_id, job_id)
        if _scheduled_quarantine:
            # Deferred calendar rows have no measurement to count as checked.
            tail = " AND NOT (j.state='blocked' AND j.error_code IS 'E_PUBLIC_QUARANTINE')"
        if _after_item_rowid is not None:
            tail, params = tail + ' AND j.rowid>?', (*params, _after_item_rowid)
        for canonical, item_state, missing in db.execute(
                'SELECT e.canonical, j.state, m.endpoint_id IS NULL FROM job_item j '
                'LEFT JOIN endpoints e ON e.id=j.endpoint_id '
                'LEFT JOIN membership m ON m.endpoint_id=j.endpoint_id AND m.collection_id=? '
                'WHERE j.job_id=?' + tail, params):
            if _finished_only and item_state not in TERMINAL_ITEM_STATES:
                continue
            if not canonical or missing:
                removed |= item_state not in TERMINAL_ITEM_STATES
                continue
            frozen_candidates.add(canonical)
            if item_state in TERMINAL_ITEM_STATES:
                finished_candidates.add(canonical)
        # A removal between submission and execution must not leave a
        # permanent pending item behind a successfully finished job.
        if (removed and hasattr(job_store, 'sync_membership')
                and job_store.job(job_id).scope.collection_id == collection_id):
            members = db.execute(
                'SELECT j.endpoint_id FROM job_item j CROSS JOIN membership m ON m.endpoint_id=j.endpoint_id '
                'WHERE j.job_id=? AND m.collection_id=?', (job_id, collection_id))
            job_store.sync_membership(job_id, (row[0] for row in members))

    def selected(proxy):
        # Protocol and country narrow which candidates are checked; they are not
        # part of the profile, so a later wider run reuses these results.
        # The country half goes through the same criterion the admission
        # contract uses, so `basis=exit` and an exclude set are honoured here
        # too instead of only at export time.
        if frozen_candidates is not None and proxy not in frozen_candidates:
            return False
        if protocol not in (None, 'all') and proxy_protocol(proxy) != protocol:
            return False
        if exclude_hosting and is_hosting(proxy, provider_of):
            return False
        if getattr(criterion, 'active', False):
            # An exit is learned through the probe. Even an endpoint outside
            # the include set can have a matching exit under basis='either'.
            if criterion.basis in ('exit', 'either'):
                return True
            return core._country_criterion_reason({'proxy': proxy}, admission_policy) is None
        return not countries or country_of(proxy) in countries

    def counts_as_passed(row):
        # A completed check can have reached the target and failed a later
        # stage. Its transport success alone cannot seed a resumed search.
        return (row.get('check_passed', True) is True
                and result_allowed(row, min_success, denylist=active_denylist, strict=strict, min_anonymity=min_anonymity)
                and matches_selection(row, protocol, max_latency)
                and core._country_criterion_reason(row, admission_policy) is None)

    from . import pipeline as chain

    # ``--want`` counts endpoints unless the user asks for another unit: N
    # endpoints, N IPs and N confirmed exit IPs are different numbers, and the
    # caller names the one it means.  The chain owns the
    # arithmetic of the three units; what this function does is fill the other
    # two so the report can show them beside the one that was asked for.
    find = chain.FindPolicy(n=want, what=count_what)
    unique_ips = set() if _batches is None else _batches.ips
    unique_exits = set() if _batches is None else _batches.exits
    passed = 0
    status_counts = {'clean': 0, 'listed': 0, 'unknown': 0, 'local_denied': 0}

    def counted(row):
        """What the store has already confirmed of ``--want``'s unit.

        Only used to *seed* the chain with what the database already holds; the
        chain counts everything this run measures.  The two never overlap: a row
        that is already confirmed is not measured again, and a row this run
        measures is not in the store yet.

        ``ip`` counts an address that really is one.  A hostname endpoint has an
        address and no IP, so reporting it as an IP — here or in the counter the
        chain keeps — would make "N unique IPs" a number nothing can satisfy.
        """
        host = str(row.get('proxy') or '').partition('://')[2].rpartition(':')[0]
        host = ip_literal(host.strip('[]').lower())
        fresh_ip = bool(host) and host not in unique_ips
        if host:
            unique_ips.add(host)
        exit_ip = exit_address_of(row)
        fresh_exit = bool(exit_ip) and exit_ip not in unique_exits
        if exit_ip:
            unique_exits.add(exit_ip)
        if find.what == 'endpoint':
            return 1
        return int(fresh_ip) if find.what == 'ip' else int(fresh_exit)

    # A re-check keeps each proxy's history and its last usable payload until a
    # replacement is actually written.  A cancellation must never erase data.
    # A verdict that is already trustworthy is not kept: the run will not measure
    # it, so its payload is only needed for the counters below, and holding every
    # stored row of a large profile for the whole sweep is what the front half of
    # a scan must not do.
    previous = {}
    only = None
    seeded = _batches.summary.get('found', 0) if _batches is not None else 0
    done = set()
    now = time.time()
    scope = core.Scope(collection_id, profile, int(profile_revision or 1), network_id)
    # Completed observations and reused results share the same bounded
    # journal path. Never buffer network responses or credentials here.
    from . import jobs
    batch_writer = getattr(job_store, 'finish_scan_batch', None)
    pending_items = []
    journal_failures = 0

    def finish_items(batch):
        try:
            batch_writer(job_id, batch)
            return 0
        except (jobs.ItemNotFound, jobs.Validation, jobs.StateConflict, sqlite3.IntegrityError):
            # The savepoint rolled back. Isolate an invalid item while keeping
            # the event order of every successful sub-batch.
            if len(batch) <= 1:
                return len(batch)
            mid = len(batch) // 2
            return finish_items(batch[:mid]) + finish_items(batch[mid:])
        except (jobs.JobError, sqlite3.Error):
            # Retrying the whole queue individually cannot repair a DB failure.
            return len(batch)

    def flush_items():
        nonlocal journal_failures
        if pending_items:
            batch = tuple(pending_items)
            pending_items.clear()
            journal_failures += finish_items(batch)

    def queue_item(endpoint, row, observation):
        if observation:
            state = 'unreachable' if row.get('error') == 'UNREACHABLE' else 'done'
            pending_items.append((endpoint, state, observation, row.get('error_code')))
        else:
            pending_items.append((endpoint, 'partial', None, None))
        if len(pending_items) >= jobs.SCAN_BATCH_SIZE:
            flush_items()

    job_window = _job_window(db, collection_id, job_id, frozen_candidates, finished_candidates,
                             recheck=recheck and not recheck_passing)
    if _after_item_rowid is not None:
        # This run only appends while its single writer owns the workbench.
        # The cursor is process-local. Recovery always re-reads the full queue.
        job_window = ('SELECT endpoint_id FROM job_item WHERE job_id=? AND rowid>?',
                      (job_id, _after_item_rowid))
    window = job_window or _collection_window(db, collection_id)
    if (find.enabled or include_finished) and recheck and not recheck_passing and finished_candidates:
        # A durable worker reports the whole job even without a search
        # target. Rebuild distinct IPs from this job's live observations.
        for proxy, row in _finished_job_measurements(db, job_id, scope, access, admission_policy):
            if proxy not in finished_candidates or not selected(proxy):
                continue
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            if counts_as_passed(row):
                passed += 1
                seeded += counted(row)
    # Explicit rechecks do not use old verdicts to select or skip items.
    # A short search can start before loading history. An ordinary
    # continuation and a passing-only watch still need existing verdicts.
    short_search = ((find.enabled and find.n - seeded <= CANDIDATE_PAGE)
                    or (max_requests is not None and max_requests <= CANDIDATE_PAGE))
    defer_recheck = recheck and not recheck_passing and short_search
    # A legacy table can hold several jobs per endpoint. Choose its winner
    # before checking age so an expired newer verdict cannot revive an old one.
    defer_expired = (not recheck and not recheck_passing and short_search
                     and tuple(schema.primary_key(db, 'results')) == schema.RESULTS_KEY)
    prior = () if defer_recheck else _scoped_measurements(
        db, profile, scope, access, admission_policy, frozen=frozen_candidates, compact=True, window=window,
        fresh_at=now if defer_expired else None)
    for proxy, row, endpoint_id, prior_observation in prior:
        if recheck_passing:
            if not (selected(proxy) and counts_as_passed(row)):
                continue
            previous[proxy] = core.measurement_context(row)
            continue
        if recheck:
            previous[proxy] = core.measurement_context(row)
            continue
        # A normal continuation may skip a result only while its verdict is still
        # trustworthy.  In particular, UNREACHABLE and expired rows are pending on
        # the next scan; treating every row as done made a dead proxy permanent.
        # "Trustworthy" is the one admission contract, not a local freshness test:
        # a row with no recorded lifetime is never assumed fresh.
        if (core.observation_state(row) != core.OBSERVATION_MISSING and not row.get('error') and not row.get('error_code')
                and core.time_state_of(row, now, admission_policy)['state'] == core.TIME_OK):
            done.add(proxy)
            if not selected(proxy):
                continue
            if job_store is not None and job_id and proxy not in finished_candidates:
                if batch_writer is not None:
                    queue_item(endpoint_id, row, prior_observation)
                elif prior_observation:
                    finish_job_item(job_store, job_id, endpoint_id, row, prior_observation)
                else:
                    item = job_store.claim(job_id, item_id=endpoint_id)
                    if item is not None:
                        job_store.finish_item(job_id, item.item_id, 'partial', verdict={'reused': True})
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            if counts_as_passed(row):
                passed += 1
                seeded += counted(row)
            continue
        if not defer_expired:
            previous[proxy] = core.measurement_context(row)
    flush_items()
    if journal_failures:
        # A stopped or incomplete queue cannot seed another run as complete.
        raise WorkbenchError('Не удалось обновить очередь сохранённых проверок.', 'E_STATE_JOB_TRANSITION')
    done.update(finished_candidates)
    if recheck_passing:
        only = set(previous)
    if _batches is not None and _batches.collect_cost is not None:
        _batches.collect_cost()
    db.commit()

    # The scope, counted without materialising it: the progress of a sweep of a
    # half-million addresses has to have a denominator before the first probe.
    total = 0
    initial = 0
    source_bytes = 0
    queue = [] if open_job is not None and job_id is None else None
    unfiltered = (only is None and queue is None and protocol in (None, 'all')
                  and not exclude_hosting and not countries and not getattr(criterion, 'active', False))
    if unfiltered and frozen_candidates is not None:
        # Both sets have already been restricted to the job's live members.
        total, initial = len(frozen_candidates), len(done)
        source_bytes = sum(_candidate_line_bytes(proxy) for proxy in frozen_candidates if proxy not in done)
    elif (unfiltered and not done and frozen_candidates is None
          and db.execute('PRAGMA encoding').fetchone()[0] == 'UTF-8'):
        # Count unsorted membership once. BLOB length counts exactly the
        # UTF-8 bytes the feeder will emit, including one newline per row.
        total, source_bytes = db.execute(
            "SELECT count(*), coalesce(sum(length(CAST(e.canonical AS BLOB)) + 1), 0) "
            "FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id "
            "WHERE m.collection_id=? AND e.canonical>''", (collection_id,)).fetchone()
    else:
        scope_addresses = frozen_candidates if frozen_candidates is not None else candidate_pages(db, collection_id)
        for proxy in scope_addresses:
            if (only is not None and proxy not in only) or not selected(proxy):
                continue
            total += 1
            if proxy in done:
                initial += 1
                continue
            source_bytes += _candidate_line_bytes(proxy)
            if queue is not None:
                queue.append(proxy)
    if queue is not None:
        job_id = open_job(queue)

    needs_more = not find.enabled or seeded < find.n
    if (find.enabled and needs_more and find.what == 'exit'
            and not exit_address_possible(config, probe, expensive_probe)):
        # Asked for a unit this profile cannot produce at all.  Saying so before
        # the first probe is the difference between a run that costs a minute and
        # a run that costs the whole budget to report `found=0`.
        message = tr(
            'Нельзя набрать подтверждённые выходные IP: в профиле нет judge. '
            'Добавьте --judge-url (он же включает проверку анонимности) или считайте '
            'адреса через --count-what ip.',
            'Cannot reach the requested number of confirmed exit IPs: this profile has no judge. '
            'Add --judge-url (it also turns the anonymity check on) or count addresses with '
            '--count-what ip.')
        if progress:
            print(message, file=sys.stderr, flush=True)
        counts = {'endpoints': passed, 'unique_ips': len(unique_ips), 'exit_ips': len(unique_exits),
                  'local_denied': status_counts['local_denied']}
        if run_state is not None:
            run_state.update(profile=profile, state='partial', stop_reason='want_unreachable_exit',
                             scope_candidates=total, checked=initial, pending=max(0, total - initial),
                             passed=passed, found=seeded, count_what=find.what, workers=0,
                             peak_inflight=0, peak_requests=0, rate=rate, requests=0, concurrency={}, **counts)
        if on_progress:
            on_progress(dict(phase='scanning', profile=profile, checked=initial, candidates=total,
                             passed=passed, pending=max(0, total - initial), state='partial',
                             stop_reason='want_unreachable_exit', scope_candidates=total, speed=0.0,
                             found=seeded, eta_seconds=None, workers=0, peak_inflight=0, peak_requests=0, rate=rate,
                             concurrency={}, reputation=status_counts, unreachable=0, **counts))
        return profile

    # Other profiles only influence the order of pending probes. When
    # stored measurements already meet the goal, never read their payloads.
    proven = set()
    paged_priority = short_search and total > CANDIDATE_PAGE
    if initial < total and needs_more:
        # A small search often stops inside the first page. First establish
        # whether a priority pass is needed at all, preserving shuffle order.
        proven = _prior_successes(db, profile, window, first_only=paged_priority)

    unreachable = 0
    started = last_commit = time.monotonic()

    # The budgets of the run.  ``--workers`` is the ceiling the user asks for, not
    # the number of workers: the chain derives its own from the descriptors the
    # process really has and from the RAM each in-flight measurement may hold,
    # and moves that number with the observed success rate.  ``--max-requests``
    # and ``--run-max-bytes`` are the totals a stage is charged against, and the
    # probes reserve every request and its body allowance before I/O.
    pending_count = total - initial if needs_more else 0
    workers = _check_workers(workers, pending_count, config.get('targets') or (), max_per_host, min_host_interval_s)
    budgets = _check_budgets(config, workers, source_bytes=source_bytes,
                             max_requests=max_requests, max_bytes=max_bytes, deadline_s=deadline_s)
    # One target: the expensive stage's.  The judge is somebody else's service
    # and the bandwidth test reads a body, so the share it may take is bounded
    # separately from the run's own total.
    targets = ()
    if expensive_probe is not None:
        judge_requests = max_requests if max_requests is None else max(1, max_requests // 2)
        if _batches is not None and _batches.request_limit is not None:
            judge_requests = max(0, max(1, _batches.request_limit // 2) - _batches.expensive_requests)
        targets = (chain.TargetPolicy(EXPENSIVE_TARGET, max_inflight=max(1, int(target_inflight)),
                                      max_requests=judge_requests),)
    limits = chain.Limits(max_per_host=max(1, int(max_per_host)),
                          min_host_interval_s=max(0.0, float(min_host_interval_s)),
                          targets=targets)
    access_store = None
    observation_location = None
    # What the scope already holds when the run starts.  ``completed`` counts a
    # row from the moment the scope is satisfied, so "how much of the scope is
    # done" is one number throughout the run and not one that jumps when the
    # first new verdict is written.
    completed = initial
    committed = initial
    # Publish the first verdict and a small group even when a steady
    # stream never goes idle. Count across batches, including resumed
    # observations. A last result already commits in the finalizer.
    early_commits = []
    if _batches is not None and _batches.single_job:
        previous_checks = _batches.summary.get('checked', 0)
        early_commits = [n - previous_checks for n in (4, 1) if initial < n - previous_checks < total]
        # Recovery can already be past both milestones. Commit the first
        # new observation promptly, even if earlier batches only replayed.
        if _batches.commit_first_new and initial < total:
            early_commits.append(initial + 1)
    dirty_batch = asyncio.Event() if job_store is not None and job_id else None

    def save_check_cost(counters):
        if _batches is not None:
            counters['expensive'] = engine.target_used(EXPENSIVE_TARGET)
        on_checkpoint(counters)

    def commit_results(counters=None):
        nonlocal last_commit, committed
        flush_items()
        if counters is not None:
            save_check_cost(counters)
        if _batches is not None and _batches.collect_cost is not None:
            _batches.collect_cost()
        db.commit()
        if _batches is not None and completed > initial:
            _batches.commit_first_new = False
        committed = completed
        while early_commits and committed >= early_commits[-1]:
            early_commits.pop()
        if dirty_batch is not None:
            dirty_batch.clear()
        last_commit = time.monotonic()

    async def commit_when_idle():
        # A durable worker can spend requests before the first result.
        # Record that initial wait promptly, then sample long waits at a
        # bounded rate. Other scans wake only when a batch opens.
        interval = SCAN_IDLE_COMMIT_S if on_checkpoint is not None else None
        while True:
            try:
                async with asyncio.timeout(interval):
                    await dirty_batch.wait()
            except TimeoutError:
                if not dirty_batch.is_set():
                    save_check_cost(run_counters())
            if on_checkpoint is not None:
                interval = SCAN_CHECKPOINT_S
            if not dirty_batch.is_set():
                continue
            # Never keep the SQLite write lock for the next slow reply.
            count = completed
            await asyncio.sleep(SCAN_IDLE_COMMIT_S)
            if dirty_batch.is_set() and count == completed:
                commit_results(run_counters() if on_checkpoint is not None else None)

    result_sql = INSERT_RESULT
    if pending_count and tuple(schema.primary_key(db, 'results')) == schema.RESULTS_KEY:
        result_sql = UPSERT_RESULT
    encode_result = json.JSONEncoder(ensure_ascii=False).encode
    deferred_history = (defer_recheck or defer_expired) and pending_count > 0 and db.execute(
        'SELECT 1 FROM results WHERE profile_id=? AND profile_revision=? '
        'AND access_id=? AND access_revision=? LIMIT 1',
        (profile, scope.profile_revision, access.access_id, access.access_revision)).fetchone() is not None
    # _scoped_measurements binds six fixed values before the endpoint IDs.
    lookup_size = min(500, max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 6))

    # One queue, the same number parked on busy hosts, plus the active
    # workers. Unfinished attempts must not grow the history cache forever.
    history_capacity = 2 * budgets.max_queue_items + workers
    unread = set()
    ready = {}

    def take_history(proxy):
        if not deferred_history:
            return schema.endpoint_id(proxy), previous.pop(proxy, None)
        if proxy not in ready:
            # A handful of replies can finish a short search. After that,
            # read the outstanding queue together, including addresses
            # fed before the first worker finished. Replies can be out
            # of order, so always key history by the canonical address.
            if completed - initial < 4 or proxy not in unread:
                unread.discard(proxy)
                batch = [proxy]
            else:
                batch = list(unread)
                unread.clear()
            for start in range(0, len(batch), lookup_size):
                endpoints = []
                for name in batch[start:start + lookup_size]:
                    endpoint = schema.endpoint_id(name)
                    endpoints.append(endpoint)
                    ready[name] = endpoint, None
                marks = ','.join('?' * len(endpoints))
                history = _scoped_measurements(db, profile, scope, access, admission_policy,
                                               frozen=frozen_candidates, compact=True, window=(marks, endpoints))
                for name, old, endpoint, _ in history:
                    # apply_measurement filters the old evidence once.
                    ready[name] = endpoint, old
        return ready.pop(proxy)

    def prepare_measurement(proxy, row):
        country = country_of(proxy)
        if country:
            row['country'] = country
        # The collection stream contains existing endpoints. Re-inserting the
        # same endpoint here adds an indexed write and a schema lookup to every
        # measurement without changing the row.
        endpoint, old = take_history(proxy)
        # One measurement folded into the row by the one admission contract:
        # ``valid_until`` is written here, once, from the measurement time and
        # the policy of this profile revision, and is never recomputed at export
        # time.
        measurement = core.Measurement(
            endpoint_id=endpoint, checked_at=row.get('checked_at'), verdict=row,
            error=row.get('error'), job_id=job_id, network_id=network_id,
            ok=result_allowed(row, min_success))
        merged = core.apply_measurement(old, measurement, admission_policy,
                                        access=access, collection_id=collection_id,
                                        profile=(profile, int(profile_revision or 1)))
        merged.setdefault('proxy', proxy)
        return endpoint, merged

    def write_measurement(proxy, endpoint, merged):
        # A deferred write must retain its original job, not the current
        # batch's scope, input set, history cache or transport.
        nonlocal access_store, observation_location
        observation_id = None
        payload = encode_result(merged)
        # The measurement of record is written first and the result row points
        # at it, so no stop can leave a result without an observation behind it.
        # It exists only when the run is a tracked job.
        if job_store is not None and job_id:
            if access_store is None:
                schema.ensure_observation_lookup(db)
                from .observation_geo import Snapshot
                access_store = _observation_access_store(db)
                observation_location = Snapshot(db, country_of)
            observation_id = record_observation(
                db, merged, job_id=job_id, endpoint_id=endpoint, access=access,
                profile=profile, profile_revision=profile_revision, provider_of=provider_of,
                access_store=access_store, _result_json=payload, _location=observation_location)
        db.execute(result_sql, (
            profile, proxy, payload, endpoint,
            access.access_id or '', int(access.access_revision or 0), profile,
            int(profile_revision or 1),
            merged.get('checked_at'), merged.get('valid_until'),
            merged.get('error_code'), merged.get('error_stage'), job_id or '',
            observation_id))
        return observation_id

    def store(proxy, row, passed_ok):
        """Store and count the same verdict that advanced the search goal."""
        nonlocal completed, passed
        if not db.in_transaction:
            db.execute('BEGIN')
            if dirty_batch is not None:
                dirty_batch.set()
        endpoint, merged = prepare_measurement(proxy, row)
        observation_id = write_measurement(proxy, endpoint, merged)
        completed += 1
        status = reputation_status(merged)
        status_counts[status] = status_counts.get(status, 0) + 1
        # The three units of the report beside the one the chain counts: the
        # host of every address that passed and the exit address the judge
        # confirmed.  A proxy nobody measured through a target has no exit IP,
        # and "no exit IP" is not "the exit is the proxy's own address".
        if passed_ok:
            passed += 1
            counted(merged)
        if observation_id is not None:
            if batch_writer is not None:
                queue_item(endpoint, merged, observation_id)
            else:
                finish_job_item(job_store, job_id, endpoint, merged, observation_id)
        # Flush at least once a second while measurements arrive, or every
        # thousand fast results. Tiny batches rewrite the same index pages and
        # stall a large scan on Windows; cancellation still commits in finally.
        if on_checkpoint is None and (completed % 1000 == 0 or time.monotonic() - last_commit >= 1):
            commit_results()

    # -- the chain's own source, stages and result stream --------------------

    def candidate_chunk(batch):
        if deferred_history:
            # Some probes may be deferred without ever writing a row.
            # Dropping old hints is safe: a late reply can read by ID.
            if len(unread) + len(ready) > history_capacity:
                unread.clear()
                ready.clear()
            unread.update(batch)
        return ('\n'.join(batch) + '\n').encode('utf-8')

    async def candidates():
        """The scope as a bounded byte stream, one page at a time.

        This is the source half of the chain: the corpus is read a page at a
        time and handed to the pipeline as a stream, so the first probes start
        while the last addresses are still being read, and a run holds a page of
        the collection instead of all of it.  ``collect`` still fills the
        collection first — the addresses have to be in the database to be a
        scope — but from here the bytes flow into the measurements directly.
        """
        if initial == total:
            return
        # Feed enough input to fill the queue and yield to its workers.
        # Selection and shuffling still see a full database page.
        chunk_size = min(CANDIDATE_PAGE, budgets.max_queue_items + 1)
        # Proven addresses first, so the first results of a run are the ones
        # most likely to work.  With an empty known-good index the order is the
        # address order, which is also the cheapest order to insert into SQLite.
        phases = (True, False) if proven else (None,)
        for phase in phases:
            # Pages come in address order, so the thousands of ports some lists
            # publish for one IP arrive together and every worker queued behind
            # that one host (a 663k corpus ran at 28 checks/s).  The first port
            # of a host goes out at once; further ports of the same host wait and
            # are sent afterwards one per host per round, so hosts stay in
            # parallel and the per-host limit still holds.
            spread = HostSpread()
            for page in _candidate_batches(db, collection_id, CANDIDATE_PAGE, job_window=job_window):
                if phase and paged_priority:
                    # Restrict lookups by the indexed endpoint key. Retain the
                    # matches for the second pass so no address is sent twice.
                    for start in range(0, len(page), lookup_size):
                        part = page[start:start + lookup_size]
                        marks = ','.join('?' * len(part))
                        ids = f'SELECT id FROM endpoints WHERE canonical IN ({marks})'
                        proven.update(_prior_successes(db, profile, (ids, part)))
                if want:
                    # find-N mode shuffles so early results are not all from one
                    # subnet or source.  Per page, so the shuffle is still spread
                    # over the corpus without materialising the corpus to do it.
                    random.shuffle(page)
                body = []
                for proxy in page:
                    if (only is not None and proxy not in only) or not selected(proxy):
                        continue
                    if proxy in done:
                        # Its verdict is still trustworthy, so this run does not
                        # measure it again — the same rule the whole continuation
                        # is built on, applied where the addresses are read.
                        continue
                    if phase is not None and (proxy in proven) is not phase:
                        continue
                    if spread.admit(proxy):
                        body.append(proxy)
                        if len(body) == chunk_size:
                            yield candidate_chunk(body)
                            body.clear()
                if body:
                    yield candidate_chunk(body)
                # With many ports of one host a page may enqueue just one
                # address, or none. Give workers a turn and let the stream
                # reader check its stop flags before fetching another page.
                await asyncio.sleep(0)
                if limiter._interrupted.is_set():
                    return
                yield b''
            for batch in spread.rounds(page_size=chunk_size):
                yield candidate_chunk(batch)

    rows: dict[str, dict] = {}
    store_failures: list[str] = []
    incomplete_probes = 0

    def incomplete_result(proxy, stage, row):
        nonlocal incomplete_probes
        incomplete_probes += 1
        unread.discard(proxy)
        ready.pop(proxy, None)
        rows.pop(proxy, None)
        return chain.StageOutcome(stage, False, code='E_STATE_NO_OBSERVATION',
                                  requests=measurement_requests(row), bytes=measurement_bytes(row))

    def finish(proxy, passed_ok):
        """Write the verdict the chain has just decided, before the next item.

        Durability belongs here, inside the chain, and not in the consumer of
        the result stream: a run interrupted between the decision and the
        hand-off would otherwise lose a measurement it had already paid for and
        re-measure the address next time.  A write that fails is counted rather
        than raised — one unwritable row must not take the run down — and the
        count is reported with the rest of the run.
        """
        row = rows.pop(proxy, None)
        if row is None:
            return
        if job_id and job_store is not None:
            row['check_passed'] = bool(passed_ok)
        limiter.record(proxy, row.get('samples'), passed_ok, row, persist)

    def persist(proxy, row, passed_ok):
        if _batches is not None and proxy in _batches.held:
            _batches.resolved.add(proxy)
            return
        try:
            store(proxy, row, passed_ok)
        except Exception as exc:  # noqa: BLE001 - one row must not end the run
            store_failures.append(type(exc).__name__)

    def reject_local(proxy, stage):
        verdict = local_denial(proxy, policy, active_denylist)
        if not verdict:
            return None
        rows[proxy] = blocked_result(proxy, verdict)
        finish(proxy, False)
        return chain.StageOutcome(stage, False, code='LOCAL_DENIED', failed_stage='reputation')

    async def cheap_stage(item, *, stage, limit):
        """The cheap stage: does anything accept a connection at this address?

        A TCP connect is a fraction of a full request and no HTTP request at all,
        so it is charged no request — only the descriptors it holds.  Most public
        addresses are dead, and dropping them here is what keeps a sweep of a
        large corpus affordable.
        """
        nonlocal unreachable
        proxy = item.endpoint
        limiter.check()
        denied = reject_local(proxy, stage)
        if denied is not None:
            return denied
        try:
            with limit.budget:
                if await reachable(proxy, prefilter_timeout):
                    return chain.StageOutcome(stage, True)
        except OSError as exc:
            if _network_down(exc):
                limiter.network_down()
            raise
        unreachable += 1
        rows[proxy] = unreachable_result(proxy)
        finish(proxy, False)
        return chain.StageOutcome(stage, False, code='UNREACHABLE', failed_stage='tcp')

    def _verdict(stage, row, *, final):
        """One stage's own answer, and the verdict the whole run will record.

        ``final`` is the stage that applies the run's own policy (denylist,
        anonymity level, latency) and therefore the last word; an earlier stage
        only reports whether the measurement itself worked.  The verdict is
        returned as well as the stage outcome, because it is the one number the
        store and the chain's find-N must agree on — decided once, here.
        """
        ok = counts_as_passed(row) if final else _worked(row)
        if ok:
            return chain.StageOutcome(stage, True, exit_ip=exit_address_of(row) or None,
                                      latency_ms=_number(row.get('latency_ms')) or None,
                                      requests=measurement_requests(row), bytes=measurement_bytes(row)), True
        if row.get('error'):
            return chain.StageOutcome(stage, False, code=row.get('error') or 'PROBE_FAILED',
                                      failed_stage=row.get('error_stage') or 'target',
                                      latency_ms=_number(row.get('latency_ms')) or None,
                                      requests=measurement_requests(row), bytes=measurement_bytes(row)), False
        return chain.StageOutcome(stage, False, code='POLICY_REJECTED', failed_stage='policy',
                                  exit_ip=exit_address_of(row) or None,
                                  requests=measurement_requests(row), bytes=measurement_bytes(row)), False

    async def basic_stage(item, *, stage, limit):
        """The basic stage: the reputation screen, then one request per target.

        ``probe`` is the caller's own seam and is called exactly as before, with
        the profile and the rate limiter, so a caller that injects a probe gets
        the measurements it injected and no more.
        """
        proxy = item.endpoint
        limiter.check()
        if not prefilter:
            denied = reject_local(proxy, stage)
            if denied is not None:
                return denied
        limit.budget.before_request = limiter.check
        verdict = None
        if screen is not None:
            try:
                with limit.budget:
                    verdict = await screen(proxy, config)
                    limit.budget.check()
            except (chain.BudgetExhausted, MeasurementDeferred):
                raise
            except Exception:
                verdict = {'status': 'unknown', 'checked_at': time.time(), 'error': 'SCREEN_ERROR',
                           'local_rule': None, 'dnsbl': []}
            if not isinstance(verdict, dict) or not isinstance(verdict.get('status'), str):
                verdict = {'status': 'unknown', 'checked_at': time.time(), 'error': 'SCREEN_ERROR',
                           'local_rule': None, 'dnsbl': []}
            if verdict_blocks(verdict, strict):
                rows[proxy] = blocked_result(proxy, verdict)
                finish(proxy, False)
                return chain.StageOutcome(stage, False,
                                          code=str(verdict.get('status') or 'BLOCKED').upper(),
                                          failed_stage='reputation')
            limiter.check()
        try:
            with limit.budget:
                row = await probe(proxy, config, limiter)
                limit.budget.check()
        except (chain.BudgetExhausted, MeasurementDeferred):
            raise
        except Exception as exc:
            local = local_os_error(exc)
            if local is not None:
                if _network_down(local):
                    limiter.network_down()
                # Not a verdict: the chain records a failed stage, the limit
                # shrinks and the address stays pending for the next run.
                raise
            # One malformed proxy must never stop the whole scan, and the reason
            # it died is recorded with a stage so the funnel can count it.
            row = unreachable_result(proxy)
            row['error'] = type(exc).__name__
            row['error_stage'], row['error_code'] = diagnostics.classification(exc)
        if not _finished_probe(row, proxy):
            return incomplete_result(proxy, stage, row)
        row.setdefault('proxy', proxy)
        if verdict is not None:
            row['reputation'] = verdict
        rows[proxy] = row
        outcome, ok = _verdict(stage, row, final=expensive_probe is None)
        # A failed basic check never reaches the expensive stage.  Persist its
        # verdict here even when judge/speed probes are configured.
        if not outcome.ok or expensive_probe is None:
            finish(proxy, ok)
        return outcome

    async def expensive_stage(item, *, stage, limit):
        """The expensive stage: what only a proxy that already works may cost.

        The judge is somebody else's service and the bandwidth test reads a body:
        this is where the per-target limits and the run's byte budget apply, which
        is exactly what did not happen while both were folded into one call.
        """
        proxy = item.endpoint
        limiter.check()
        limit.budget.before_request = limiter.check
        row = rows.get(proxy)
        if row is None:  # pragma: no cover - the basic stage always stores a row
            return chain.StageOutcome(stage, True)
        try:
            with limit.budget:
                row = await expensive_probe(proxy, config, limiter, row)
                limit.budget.check()
        except (chain.BudgetExhausted, MeasurementDeferred):
            raise
        except Exception as exc:
            # A judge that failed is unknown, never a pass, and it must not throw
            # away a working measurement: the basic verdict stands and the reason
            # is recorded on the row.
            row = dict(row)
            row['expensive_error'] = type(exc).__name__
        if not isinstance(row, dict):
            row = dict(rows.get(proxy) or unreachable_result(proxy))
        if not _finished_probe(row, proxy):
            return incomplete_result(proxy, stage, row)
        row.setdefault('proxy', proxy)
        rows[proxy] = row
        outcome, ok = _verdict(stage, row, final=True)
        finish(proxy, ok)
        return outcome

    planned_requests = 1
    if probe is _HTTP_CHECKER or service_limits is not None or expensive_probe is not None:
        planned_requests = _requests_per_item(
            config, pending_count, max_requests, judge=expensive_probe is not None and bool(config.get('anonymity')))
    def found_goal():
        limiter.want_reached()
        # A CLI check may still be draining in-flight replies. Stop the
        # source readers now, before another retry or page is dispatched.
        if _batches is not None and not _batches.single_job and not _batches.stopped:
            _batches.stop_readers('want_reached')

    config_chain = chain.PipelineConfig(
        sources=(chain.SourceSpec(source_id=f'collection:{collection_id}', fetch=candidates),),
        budgets=budgets, limits=limits, find=find, on_want_reached=found_goal,
        cancel_on_goal=cancel_on_goal,
        requests_per_item=planned_requests,
        # What the store already proves in the requested unit.  Those verdicts are
        # not measured again, so the chain cannot count them a second time.
        initial_met=seeded,
        initial_ips=frozenset(unique_ips), initial_exit_ips=frozenset(unique_exits),
        runners=chain.Runners(cheap=cheap_stage if prefilter else None,
                               basic=basic_stage,
                               expensive=expensive_stage if expensive_probe is not None else None),
        normalize=_already_canonical, parse=chain.parse_lines,
        run_cheap=bool(prefilter), run_basic=True,
        run_expensive=expensive_probe is not None,
        # Deliberate decision, not a default: every proxy this run is willing to
        # publish pays for the expensive stage.
        #
        # `EXPENSIVE_UNTIL_N` stops paying for the judge and the bandwidth
        # download as soon as the requested N is met.  That is the right policy
        # for a run whose *only* goal is "give me N", and it is wrong for this
        # one: `--min-anonymity` is a filter, not a goal.  A row that skipped the
        # expensive stage has no anonymity verdict at all, so `core.Policy`
        # ranks it `unknown` and drops it from the export -- and a corpus of
        # 4000 addresses measured with `--want 5` would yield 5 elite proxies
        # and 3995 silent rejections, with the filter looking like it had
        # rejected 3995 addresses.  Under `ALL_PASSING` every passing address
        # gets a real level, and the export is "the elite ones" instead of "the
        # first five measured".
        #
        # The price is real -- one judge request and one body-sized download per
        # passing address -- and it is what `--max-requests`, `--deadline`,
        # `--judge-concurrency` and the per-target budgets exist to bound.  A
        # run that stops early leaves the unmeasured rows with no verdict at all,
        # which is the honest state; it does not leave them with a wrong one.
        expensive_policy=chain.EXPENSIVE_ALL_PASSING,
        carry_fresh_prior=False)
    if _batches is not None:
        if _batches.hosts is None:
            _batches.hosts = chain.HostLimiter(max_per_host=limits.max_per_host,
                                              min_interval_s=limits.min_host_interval_s)
        _batches.flush_items = flush_items
    clock = chain.SystemClock()
    deadline_at = None
    if _batches is not None and _batches.deadline is not None and not _finished_only:
        # The coordinator uses monotonic(); the pipeline clock uses
        # perf_counter(). Map the remaining duration, not their epochs.
        deadline_at = clock.monotonic() + (_batches.deadline - time.monotonic())
    engine = chain.Pipeline(config_chain, clock=clock, control=limiter.control,
                            deadline_at=deadline_at,
                            hosts=_batches.hosts if _batches is not None else None,
                            concurrency=EndpointConcurrency(
                                minimum=1, maximum=budgets.worker_ceiling(),
                                target_success=0.8, window=16, increase=2, decrease_factor=0.5))

    cached_pass = passed > 0

    def run_counters():
        """Numerical progress only. Request charges include work still in flight."""
        spent = engine.resources()
        timings = engine.live_metrics()
        return dict(scope_candidates=total, checked=completed, pending=max(0, total - completed),
                    time_to_first_pass_s=0.0 if cached_pass else timings.time_to_first_pass_s,
                    time_to_n_s=timings.time_to_n_s,
                    passed=passed, found=engine.progress().met, endpoints=passed, unique_ips=len(unique_ips),
                    exit_ips=len(unique_exits), local_denied=status_counts['local_denied'],
                    workers=budgets.worker_ceiling(), peak_inflight=spent.peak_inflight,
                    peak_requests=spent.peak_requests, active_requests=spent.active_requests,
                    rate=rate, requests=spent.requests,
                    bytes=spent.bytes, peak_fds=spent.peak_fds)

    if _batches is not None and on_checkpoint is not None:
        # A source commit also drains the check journal, including any
        # request already in flight before the next periodic checkpoint.
        _batches.check_cost = lambda: save_check_cost(run_counters())

    def publish(*, file_only=False):
        elapsed = max(0.001, time.monotonic() - started)
        speed = (completed - initial) / elapsed
        eta = (total - completed) / speed if speed else 0
        incomplete = completed < total
        counts = run_counters()
        found_now = counts['found']
        state, reason, detail = engine.stopped()
        if reason in ('budget_exhausted', 'deadline_exceeded'):
            # The budget ended the run, and the budget's own code is reported in
            # place of the bare reason: "stopped" does not say which ceiling was
            # reached or how much of it was spent.
            snapshot_state = 'partial'
            stop_reason = detail or reason
        elif recheck_passing:
            snapshot_state = 'partial'
            stop_reason = 'recheck_passing'
        elif reason in ('cancelled', 'paused', 'stopped'):
            # A run that did not finish is "stopped" to everything downstream —
            # the job, the export, the report.  The chain's finer reason is kept
            # beside it rather than replacing it.
            snapshot_state = 'partial'
            stop_reason = 'stopped'
        elif reason == 'want_reached':
            snapshot_state = 'partial' if incomplete else 'complete'
            stop_reason = 'want_reached'
        elif reason == 'items_exhausted':
            snapshot_state, stop_reason = 'complete', 'complete'
        elif incomplete and want and found_now >= want:
            snapshot_state = 'partial'
            stop_reason = 'want_reached'
        elif incomplete:
            snapshot_state = 'partial'
            stop_reason = 'stopped'
        else:
            snapshot_state = 'complete'
            stop_reason = 'complete'
        if find.enabled and not incomplete and found_now < find.n:
            # The sweep finished and the requested unit is still short.  Saying
            # `complete` alone left "N unique IPs" indistinguishable from a
            # corpus of nothing; the reason names the unit that was unreachable.
            stop_reason = ('want_unreachable_' + find.what if not found_now
                           else 'want_short_' + find.what)
        if incomplete_probes and reason == 'items_exhausted':
            snapshot_state, stop_reason = 'partial', 'E_STATE_NO_OBSERVATION'
        if limiter.backoff:
            snapshot_state, stop_reason = 'partial', limiter.backoff['stop_reason']
        if journal_failures or store_failures:
            snapshot_state, stop_reason = 'partial', 'E_DATA_WRITE'
        metrics = engine.live_metrics()
        target_info = {k: v for k, v in limiter.backoff.items() if k != 'stop_reason'}
        if run_state is not None and not file_only:
            run_state.update(profile=profile, state=snapshot_state, stop_reason=stop_reason,
                             chain_stop=reason, chain_state=state,
                             expensive_policy=config_chain.expensive_policy,
                             run_expensive=config_chain.expensive_required,
                             count_what=find.what,
                             concurrency=metrics.concurrency, **target_info, **counts)
        if on_progress:
            on_progress(dict(phase='scanning', profile=profile, candidates=total,
                             state=snapshot_state, stop_reason=stop_reason, chain_stop=reason,
                             speed=round(speed, 2), eta_seconds=round(eta) if speed else None,
                             concurrency=metrics.concurrency,
                             reputation=status_counts, unreachable=unreachable, **target_info, **counts))
        if progress and not file_only:
            print(tr(f'Проверено {completed}/{total}; {speed:.1f} прокси/с; осталось ~{eta / 60:.1f} мин', f'Checked {completed}/{total}; {speed:.1f} proxies/s; ~{eta / 60:.1f} min left'), flush=True)

    async def reporter():
        while True:
            # A progress callback may inspect the queue on the same connection.
            flush_items()
            publish()
            if not _gui_progress:
                await asyncio.sleep(2)
                continue
            # The GUI callback only writes the progress file. Sample changing
            # counters between the ordinary console and queue updates without
            # flushing SQLite or rewriting a stalled check on every tick.
            before = progress_mark()
            for _ in range(3):
                await asyncio.sleep(.5)
                current = progress_mark()
                if current != before:
                    publish(file_only=True)
                    before = current
            await asyncio.sleep(.5)

    def progress_mark():
        spent = engine.resources()
        return completed, spent.requests, spent.active_requests, spent.bytes

    def unmeasured(result):
        """Whether a result is a measurement the run must not record as one.

        A spent budget ends the run; it does not make the addresses it did not
        reach dead.  Such an item never reaches a runner at all — the gate
        refuses the stage before the socket is opened — so nothing was written
        for it and nothing has to be taken back.  The check stays as the one place
        that says so, in case a stage ever fails for a budget reason after it
        started.
        """
        codes = {outcome.code for outcome in result.stages if not outcome.ok}
        if codes & {chain.E_LIMIT_BUDGET, chain.DEADLINE_EXCEEDED, chain.E_LIMIT_BODY}:
            rows.pop(result.endpoint, None)
            return True
        return False

    reporter_task = None
    idle_task = None

    try:
        async def consume():
            """Drain the result stream; the verdicts are already written.

            Each item is written the moment the chain decides it, inside the
            stage that decided it, so an interrupted run keeps what it measured
            and never writes it twice.  The stream is still read here, because a
            chain whose results nobody takes blocks once its queue is full.
            """
            try:
                async for result in engine.stream():
                    unmeasured(result)
                    # The stage has now settled its reservation and the
                    # pipeline has credited this result toward the goal.
                    if (on_checkpoint is not None and db.in_transaction
                            and ((early_commits and completed >= early_commits[-1])
                                 or completed - committed >= 1000 or time.monotonic() - last_commit >= 1)):
                        commit_results(run_counters())
            finally:
                # The chain is over, so the live report is over with it.  Left
                # running it would keep the run alive after the last result.
                if reporter_task is not None:
                    reporter_task.cancel()
                if idle_task is not None:
                    idle_task.cancel()

        async with asyncio.TaskGroup() as group:
            if progress or on_progress:
                reporter_task = group.create_task(reporter())
            if dirty_batch is not None:
                idle_task = group.create_task(commit_when_idle())
            group.create_task(consume())
    finally:
        try:
            if _batches is not None and job_store is not None and job_id:
                _batches.hold(limiter, job_store, job_id, prepare_measurement, write_measurement)
            else:
                limiter.settle_failures(persist)
            commit_results(run_counters() if on_checkpoint is not None else None)
        except BaseException:
            db.rollback()
            raise
        finally:
            rows.clear()
            if _batches is not None:
                _batches.check_cost = None
                _batches.flush_items = None
                _batches.expensive_requests += engine.target_used(EXPENSIVE_TARGET)
            publish()
    if incomplete_probes and run_state is not None:
        run_state['incomplete_probes'] = incomplete_probes
    if journal_failures and run_state is not None:
        run_state['job_item_failures'] = journal_failures
    if store_failures and run_state is not None:
        # A verdict the run decided and could not write is not a verdict the user
        # can rely on, so it is named rather than counted away.
        run_state['store_failures'] = len(store_failures)
        run_state['store_failure_kinds'] = sorted(set(store_failures))
    return profile


def submit_scan_job(workbench, db, kind, *, profile, profile_revision, collection_id,
                    candidates, filters=None, budgets=None, idempotency_key=None,
                    continue_interrupted=False):
    """Register a scan in the persistent lifecycle and return its job id.

    ``idempotency_key`` makes a repeated request return the same job instead of
    starting a second one.  Every queue item is created here, so
    a restart knows what was still unfinished.

    Pass ``candidates=None`` to queue the collection's selected protocol. An explicit
    iterable (including an empty selection) retains exactly its own scope.

    ``continue_interrupted`` is for a caller that holds ``workbench.lock``, so
    no other process can be measuring: a job of this kind still ``running`` was
    left by a process that died, and it is paused instead of blocking every
    later run with ``E_CONFLICT_BUSY``.  A paused job asked for exactly the same
    work is then resumed rather than started again, so its finished items --
    the dead addresses included -- are not measured a second time.
    """
    from . import jobs
    store = workbench.jobs()
    scope = jobs.Scope(collection_id=collection_id, profile_id=profile,
                      profile_revision=int(profile_revision or 1), profile_digest=profile,
                      filters=filters or {}, budgets=budgets or {})
    if candidates is None:
        items = collection_queue(db, collection_id, protocol=scope.filters.get('protocol') or 'all')
    else:
        items = [value if isinstance(value, jobs.QueueItem) else
                 jobs.QueueItem(endpoint_id=schema.upsert_endpoint(db, value),
                                access_id=PUBLIC_ACCESS_ID, access_revision=1)
                 for value in candidates]
    db.commit()
    if continue_interrupted:
        for stale in store.jobs(state='running'):
            if stale.kind == kind or (stale.kind == 'run' and stale.scope.filters.get('cli_run')):
                store.pause(stale.id, reason_code=jobs.CODE_INTERRUPTED)
        paused_jobs = store.jobs(kind=kind, state='paused', newest_first=True)
        if paused_jobs:
            digest = jobs._input_digest(kind, scope, items)
            for paused in paused_jobs:
                if paused.input_digest == digest:
                    store.resume(paused.id)
                    store.start(paused.id)
                    return paused.id
    job = store.submit(kind, scope, items, idempotency_key=idempotency_key)
    # ``queued`` -> ``running`` before the first claim; refused with
    # E_CONFLICT_BUSY while another job is already measuring.
    try:
        store.start(job.id)
    except jobs.JobError as exc:
        # A queued job nobody runs would be picked up later by the background
        # runner as work the user never asked it to do.
        if job.state == 'queued' and not idempotency_key:
            store.cancel(job.id, reason_code=getattr(exc, 'code', None))
        raise
    return job.id


def pause_scan_job(store, job_id):
    """Leave an interrupted job resumable; a refusal is not an error here."""
    from . import jobs
    if not job_id:
        return None
    try:
        return store.pause(job_id, reason_code=jobs.CODE_INTERRUPTED)
    except (jobs.JobError, sqlite3.Error):
        return None


def finish_scan_job(store, job_id, state, reason_code):
    """Close a job with its honest state; a refusal is not an error here."""
    from . import jobs
    if not job_id:
        return None
    try:
        return store.finish(job_id, state=state, reason_code=reason_code)
    except jobs.JobError:
        return None


def run_pool_recheck(workbench, pool_id, *, job_id, protocol='all', max_seconds=None,
                     deadline_s=None, on_progress=None):
    """Run a queued ``pool_recheck`` job: measure the pool's own collection.

    The route ``POST /v1/pools/{id}/recheck`` used to create this job and
    nothing ever executed it -- no consumer of the kind existed anywhere in the
    tree, so the client got a ``job_id`` for a run that could not start.  This
    is that consumer: the same :func:`scan`, the same profile and revision the
    pool was created with, and the job is the one the observations are written
    into, so progress, recovery and the per-item states all belong to it.

    What the pool asks for travels into the run as ``want``/``count_what`` from
    :meth:`pools.PoolSpec.find_request` -- the unit is the pool's own, not a
    hard-coded one, so a pool capped per exit-IP is measured in exits.
    """
    store = workbench.jobs()
    spec = workbench.pools().require(pool_id)
    collection = str(spec.collection_id)
    profile_row = workbench.conn.execute('SELECT config FROM profiles WHERE id=?',
                                         (spec.profile_id,)).fetchone()
    if profile_row is None:
        raise WorkbenchError(
            tr(f'Профиль пула не найден: {spec.profile_id}', f'pool profile not found: {spec.profile_id}'),
            'E_STATE_PROFILE_UNKNOWN')
    config = json.loads(profile_row[0])
    status = workbench.pools().status(pool_id)
    want = int((getattr(status, 'find', None) or {}).get('n') or 0)
    count_what = str((getattr(status, 'find', None) or {}).get('what') or spec.count_unit)
    store.start(job_id)
    # `scan` answers with the profile id; the run's own state travels in
    # `run_state`, so that is where the numbers are read from.
    state = {}
    try:
        asyncio.run(scan(
            workbench.conn, config, protocol=protocol, recheck=True,
            collection_id=collection, profile_revision=int(spec.profile_revision),
            want=want, count_what=count_what, job_id=job_id, job_store=store,
            provider_of=local_provider_resolver(workbench.data),
            deadline_s=max_seconds or deadline_s, on_progress=on_progress,
            progress=bool(on_progress), run_state=state))
    except Exception as exc:  # noqa: BLE001 - the job must close honestly
        from . import jobs as joblifecycle
        finish_scan_job(store, job_id, 'failed', getattr(exc, 'code', None)
                        or joblifecycle.CODE_INTERRUPTED)
        raise
    terminal = 'succeeded' if (state or {}).get('state') == core.SELECTION_COMPLETE else 'partial'
    finish_scan_job(store, job_id, terminal, (state or {}).get('stop_reason') or 'E_VERDICT_OK')
    return {'job_id': job_id, 'state': state or {}, 'pool_id': pool_id,
            'collection_id': collection, 'profile_id': spec.profile_id,
            'profile_revision': int(spec.profile_revision),
            'want': want, 'count_what': count_what, 'job_state': terminal}


# Ready-made formats for other tools, next to the per-protocol host:port lists.
PROXYCHAINS_TYPES = {'http': 'http', 'socks4': 'socks4', 'socks5': 'socks5'}
PROTOCOLS = ('all', 'http', 'https', 'socks4', 'socks5')


def row_country(row, country_of=None):
    return row.get('country') or (country_of(row.get('proxy', '')) if country_of else None)


def country_resolver(db, geo=None, *, job_id=None):
    """Country from source metadata first, then the offline GeoIP database."""
    if job_id is None:
        meta = dict(db.execute('SELECT proxy, country FROM candidate_meta WHERE country IS NOT NULL'))
    else:
        # A late list may add only a handful of addresses. Do not copy
        # every collection's metadata at the start of every such batch.
        meta = dict(db.execute(
            'SELECT c.proxy,c.country FROM job_item j CROSS JOIN endpoints e ON e.id=j.endpoint_id '
            'CROSS JOIN candidate_meta c ON c.proxy=e.canonical WHERE j.job_id=? AND c.country IS NOT NULL',
            (job_id,)))
    cache = {}

    def country_of(proxy):
        if proxy not in cache:
            cache[proxy] = meta.get(proxy) or (geo.country_of(proxy) if geo else None)
        return cache[proxy]
    if isinstance(geo, geoip.CountryDB):
        country_of._exit_lookup = geo.lookup
    return country_of


def exit_country(row, country_of=None):
    """Country of the address the judge saw, which can differ from the proxy's own address."""
    address = (row.get('anonymity') or {}).get('exit_ip')
    if not address or not country_of:
        return None
    return country_of(f'http://[{address}]:1' if ':' in address else f'http://{address}:1')


def provider_resolver(asn_db):
    """Provider (AS number, organisation, hosting flag) of a proxy address, or None without a database."""
    if asn_db is None:
        return None
    # A tracked check now records ASN even for failed measurements. Keep
    # repeated lookups cheap without retaining the whole run in memory.
    return lru_cache(maxsize=4096)(asn_db.provider_of)


def local_provider_resolver(data):
    """Use only the optional local database, never a remote lookup."""
    try:
        return provider_resolver(geoip.AsnDB.load_optional(geoip.asn_path(data)))
    except (OSError, EOFError, ValueError, csv.Error, zlib.error):
        return None


def is_hosting(proxy, provider_of):
    return bool(provider_of and (provider_of(proxy) or {}).get('hosting'))


def proxy_protocol(proxy):
    scheme = str(proxy).partition('://')[0]
    return PROTOCOL_ALIASES.get(scheme, scheme)


def country_criterion(countries=(), exclude=(), basis='endpoint', unknown='exclude'):
    """The one country criterion every surface filters with.

    The object is built by :mod:`proxy_workbench.geo` and nowhere else, so a
    country chosen by name, and the explicit "unknown" policy, mean the same
    thing in the CLI, in the GUI and in the API.  ``unknown`` defaults to
    excluding an address whose country is not known, because an unknown country
    is not evidence of the one that was asked for.
    """
    from . import geo
    return geo.CountryCriterion(include=tuple(countries or ()), exclude=tuple(exclude or ()),
                                basis=basis, unknown=unknown)


def filter_by_country(rows, criterion, resolver=None, now=None):
    """One country rule over a set of rows, used by GUI, API and export alike.

    ``geo.filter_rows`` is the implementation; this name is the public one and
    it is what :meth:`Workbench.filter_by_country` and the API's own filters
    call.  It is a pure function of the rows and the criterion: nothing is
    started, no address is dialled, and a row whose country is unknown is
    reported as unknown rather than quietly counted as a country.

    Without a ``resolver`` a bare :meth:`geo.Resolver` is used, which reads the
    country the row itself carries as the claim it is -- the same claim
    ``geo_country_verdict`` reads for the export.  An empty resolver is not
    "no knowledge": it refuses to *add* knowledge, and refusing to add any
    would have made every row unknown, which is why the three surfaces each
    wrote their own copy of the test instead.
    """
    from . import geo
    if resolver is None:
        resolver = geo.Resolver(now=now)
    return geo.filter_rows(rows, criterion, resolver=resolver, now=now)


def criterion_digest(countries=(), exclude=(), basis='endpoint', unknown='exclude'):
    """The identity of the country criterion a snapshot was filtered with.

    It travels in the status so a reader can tell two generations apart by the
    rule that selected them, not only by the rows that survived it.
    """
    return country_criterion(countries, exclude, basis, unknown).digest()


def matches_selection(row, protocol='all', max_latency=None, countries=(), country_of=None,
                      exclude_hosting=False, provider_of=None, criterion=None, exit_country_of=None):
    """Selection by protocol, maximum median latency (ms), country codes and hosting providers.

    ``criterion`` is the whole rule (``geo.CountryCriterion``): an include set,
    an "exclude these" set, which country's country is compared and what an
    unknown one does.  Without it the historical ``countries=`` shortcut is
    used, so every existing caller keeps its behaviour.
    """
    if protocol not in (None, 'all') and proxy_protocol(row.get('proxy', '')) != protocol:
        return False
    if exclude_hosting and is_hosting(row.get('proxy', ''), provider_of):
        return False
    if criterion is not None and getattr(criterion, 'active', False):
        policy = core.Policy(country_criterion=criterion, country_of=country_of,
                             exit_country_of=exit_country_of)
        if core._country_criterion_reason(row, policy) is not None:
            return False
    elif countries:
        # The same criterion object the GUI and the API build; ``unknown``
        # excludes an address whose country was never established.
        verdict = geo_country_verdict(country_criterion(countries), row, country_of)
        if not verdict.matched:
            return False
    if max_latency:
        latency = row.get('latency_ms')
        if latency is None or latency > max_latency:
            return False
    return True


def geo_country_verdict(criterion, row, country_of=None, now=None):
    """Evaluate one row against the country criterion, through ``geo``.

    The row's own country and the database's answer each become a
    ``CountryFact`` with their own source, so the verdict can say which one it
    compared and whether the fact was stale -- a country is never silently
    accepted.

    The facts are read by ``geo.Resolver.from_row``, the same reader the GUI
    list and the read-only API use.  It used to build the endpoint fact here
    and nothing else, so a criterion that compares the *exit* country read
    nothing here and answered "unknown" for a row the list and the export
    agreed about -- one row, two answers, which is exactly what F08 forbids.
    """
    from . import geo
    moment = time.time() if now is None else now
    declared = row.get('country')
    if not declared and country_of is not None:
        # A caller that only has a resolver function and no databases still
        # gets the row's own claim; the resolver below adds nothing else.
        declared = country_of(row.get('proxy', '')) or None
        row = dict(row, country=declared)
    endpoint, exit_fact, _provider = geo.Resolver(now=moment).from_row(row or {})
    return geo.evaluate(criterion, endpoint=endpoint, exit=exit_fact, now=moment)


class Workbench:
    """The one service layer behind the CLI, the API and the GUI.

    Every module built in this wave -- ``jobs``, ``importer``, ``profiles``,
    ``probes``, ``pools``, ``scheduler``, ``sourcedesk``, ``geo``, ``pipeline``,
    ``secrets``, ``servicecatalog``, ``apikeys`` -- is reached through this
    object.  A module that only its own tests import is dead code, so each
    store below is a named method rather than an import in a test file: the
    command, the route and the GUI all arrive here.

    The layer owns no second engine.  It opens the database through
    :func:`open_db` (one migrator, one writer), hands out the module stores and
    translates their contract errors into :class:`WorkbenchError`, which the
    CLI prints and the API turns into a stable ``E_*`` code.  No public
    exception of a module leaks past this boundary.
    """

    def __init__(self, data, *, db_path=None, clock=None, conn=None):
        self.data = Path(data)
        self.db_path = Path(db_path) if db_path else self.data / 'proxies.sqlite3'
        self.clock = clock or time.time
        # A caller that already holds the migrated connection (the scan) lends
        # it: a second writer on the same file would wait on the scan's open
        # batch for the whole busy timeout, with the event loop blocked.
        self._conn = conn
        self._owns_conn = conn is None
        self._report = None
        self._stores = {}
        self._counter = 0

    # -- database ----------------------------------------------------------

    def connect(self):
        """Open (and migrate) the workbench database, once per object."""
        if self._conn is None:
            self._conn, self._report = open_db_with_report(self.db_path, app_version=PRODUCT_VERSION)
        return self._conn

    @property
    def conn(self):
        return self.connect()

    def clock_ns(self):
        """A value no two calls in one run return twice (an idempotency key)."""
        self._counter += 1
        return f'{int(self.clock() * 1000)}-{self._counter}'

    @property
    def migration_report(self):
        self.connect()
        return self._report

    def close(self):
        conn, self._conn = self._conn, None
        self._stores.clear()
        owned, self._owns_conn = self._owns_conn, True
        if conn is not None and owned:
            try:
                conn.commit()
            finally:
                conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _store(self, name, factory):
        store = self._stores.get(name)
        if store is None:
            store = factory()
            self._stores[name] = store
        return store

    # -- module stores -----------------------------------------------------

    def jobs(self):
        """Persistent job and item lifecycle (``jobs.JobStore``)."""
        from . import jobs
        return self._store('jobs', lambda: jobs.JobStore(self.conn))

    def pools(self):
        from . import pools
        return self._store('pools', lambda: pools.PoolStore(self.conn))

    def schedules(self):
        """Schedules, quiet hours and budgets (``scheduler.SqliteScheduleStore``)."""
        from . import scheduler
        return self._store('schedules', lambda: scheduler.SqliteScheduleStore(self.conn))

    def keys(self):
        """API keys, permissions and audit (``apikeys.ApiKeyManager``)."""
        from . import apikeys
        apikeys.ensure_schema(self.conn)
        return self._store('keys', lambda: apikeys.ApiKeyManager(self.conn))

    def profiles(self):
        from . import profiles
        # ``open_store`` accepts a path and a live connection; the connection is
        # already migrated by :func:`open_db`, so nothing is migrated twice.
        return self._store('profiles', lambda: profiles.ProfileStore(self.conn, verify=True))

    def accesses(self, vault=None):
        """Secret store and access identities (``secrets.AccessStore``)."""
        from . import secrets as secretstore
        if vault is not None:
            return secretstore.AccessStore(self.conn, vault)
        return self._store('accesses', lambda: secretstore.AccessStore(
            self.conn, secretstore.vault_for_database(self.conn)))

    def sources(self):
        """User sources, subscriptions and feed lifecycle (``sourcedesk``)."""
        from . import sourcedesk
        return self._store('sources', lambda: sourcedesk.SourceDesk(self.conn))

    # -- source comparison -------------------------------------------

    def source_dataset_groups(self, source_ids):
        """``{source_id: dataset group}`` the catalog already records.

        The research pass compared full snapshots and found that some
        publishers serve byte-identical payloads under different ids
        (``hookzof`` and ``proxifly``, 21 036 identical SOCKS5 endpoints).  That verdict is in
        the catalog, so the comparison does not have to rediscover it by
        downloading and comparing two lists again -- and an uncollected pair
        still reads as one dataset rather than as a second opinion.
        """
        from . import source_catalog
        return source_catalog.dataset_groups(sources_catalog(self.data), source_ids)

    def source_cohort(self, sources, *, start=None, end=None, profile_id='',
                      profile_revision=1, collection_id='', min_success=2 / 3,
                      label=''):
        """One comparable unit of observation, built the same way everywhere.

        A comparison is only meaningful inside one cohort, so the window, the
        profile revision and the admission threshold are decided once and the
        three surfaces pass the same numbers in.  With no explicit window the
        span of the observations that actually exist is used -- an honest
        answer to "over what we measured" -- and a database with no
        measurement is refused instead of compared over an invented window.
        """
        from . import sourcedesk
        first, last = self.observation_span(sources)
        low = float(start) if start is not None else first
        high = float(end) if end is not None else last
        if low is None or high is None:
            raise WorkbenchError(
                tr(f'Нет ни одного измерения для {", ".join(sources) or "источников"}: '
                   'сравнивать нечего. Сначала выполните проверку (run/scan).',
                   f'no measurement exists for {", ".join(sources) or "the sources"}: '
                   'there is nothing to compare. Run a check (run/scan) first.'),
                'E_STATE_NO_SNAPSHOT')
        return sourcedesk.Cohort(low, high, profile_id=profile_id,
                                 profile_revision=int(profile_revision),
                                 collection_id=collection_id, min_success=min_success,
                                 label=label)

    def observation_span(self, sources):
        """The first and last observation these sources were part of."""
        ids = tuple(sorted({str(item) for item in (sources or ()) if str(item)}))
        if not ids:
            return None, None
        marks = ','.join('?' * len(ids))
        row = self.conn.execute(
            f'SELECT min(o.started_at), max(o.finished_at) FROM observations o '
            f'JOIN candidate_seen s ON s.endpoint_id = o.endpoint_id '
            f'WHERE s.source IN ({marks})', ids).fetchone()
        if row is None:
            return None, None
        low, high = row[0], row[1]
        if low is None or high is None or float(high) <= float(low):
            return None, None
        return float(low), float(high)

    def source_comparison(self, sources, *, cohort, family_jaccard=None, sample_floor=None,
                          with_survival=False, dataset_groups=None):
        """Publishers compared on observed measurements (F21, ``compare_sources``).

        Overlap, a unique contribution per family, cost per admitted address
        and every named bias come back together, because a pass rate read
        without them is the number this function exists to qualify.
        """
        from . import sourcedesk
        wanted = tuple(str(item) for item in (sources or ()) if str(item))
        kwargs = {'dataset_groups': (dataset_groups if dataset_groups is not None
                                     else self.source_dataset_groups(wanted)),
                  'with_survival': bool(with_survival)}
        if family_jaccard is not None:
            kwargs['family_jaccard'] = family_jaccard
        if sample_floor is not None:
            kwargs['sample_floor'] = sample_floor
        return sourcedesk.compare_sources(self.conn, sources=wanted, cohort=cohort, **kwargs)

    def source_supplier_comparison(self, left, right, *, cohort, **kwargs):
        """Two of the user's own suppliers on identical terms (``compare_suppliers``)."""
        from . import sourcedesk
        return sourcedesk.compare_suppliers(self.conn, left, right, cohort=cohort, **kwargs)

    def source_cohort_comparison(self, sources, cohorts, **kwargs):
        """Several windows side by side, with why they are not one number.

        ``compare_cohorts`` returns the per-cohort breakdowns *and* the reason
        the comparison must not be averaged, so a caller cannot accidentally
        present two different experiments as one number.
        """
        from . import sourcedesk
        breakdowns, warnings = sourcedesk.compare_cohorts(
            self.conn, sources=tuple(str(item) for item in sources), cohorts=tuple(cohorts),
            **kwargs)
        return {'cohorts': [item.as_dict() for item in breakdowns], 'warnings': list(warnings)}

    def catalog(self, path=None):
        """Versioned service presets (``servicecatalog``)."""
        from . import servicecatalog
        return self._store('catalog', lambda: servicecatalog.load_catalog(path))

    def geo_resolver(self, country_db=None, provider_db=None, declared=None):
        from . import geo
        return geo.Resolver(country_db=country_db, provider_db=provider_db,
                            declared=declared, now=self.clock())

    # -- country criterion (geo) -------------------------------------------

    def country_criterion(self, include=(), exclude=(), basis='endpoint',
                          unknown='exclude', max_age_seconds=None):
        """One country criterion for CLI, GUI and API (F08, geo.CountryCriterion).

        The three surfaces build the same object through this method, so a
        country chosen by name and ``unknown`` behave identically everywhere
        and one filter answers for all of them.
        """
        from . import geo
        return geo.CountryCriterion(include=tuple(include or ()), exclude=tuple(exclude or ()),
                                    basis=basis, unknown=unknown,
                                    max_age_seconds=max_age_seconds)

    def filter_by_country(self, rows, criterion, resolver=None, now=None):
        """The GUI list, the read-only API and the export, one country rule.

        This method had no caller: each of the three surfaces had written its
        own include-only ``row['country'] in wanted`` test, so none of them
        could say "not this country", compare the exit country, or report what
        an unknown country did to the row.  They all come here now, and the
        rule is :func:`filter_by_country` below -- the same one the export
        reaches through ``core._country_criterion_reason``.
        """
        return filter_by_country(rows, criterion, resolver=resolver,
                                 now=self.clock() if now is None else now)

    # -- import (importer + sourcedesk) ------------------------------------

    def import_source(self, data, name=None, channel='file'):
        """A named import source for the transactionally committing importer."""
        from . import importer
        if isinstance(data, (str, Path)) and Path(data).is_file():
            return importer.ImportSource.from_path(Path(data), channel=channel)
        return importer.ImportSource.from_text(str(data), name=name or 'clipboard', channel=channel)

    def import_preview(self, source, collection_id, mode='merge', fmt=None, policy=None,
                       idempotency_key=None):
        from . import importer
        return importer.preview(self.conn, source, collection_id=collection_id, mode=mode,
                                fmt=fmt, policy=policy, idempotency_key=idempotency_key,
                                now=self.clock())

    def import_commit(self, plan, *, allow_partial=False, busy=None, should_cancel=None):
        """Commit a preview, deferring while the collection is being checked.

        ``busy`` answers with a reason while a job is still measuring that
        collection: the commit is refused with ``E_CONFLICT_BUSY`` instead of
        writing membership underneath a running scan (defect: R1).
        """
        from . import importer
        return importer.commit(self.conn, plan, allow_partial=allow_partial, busy=busy,
                               should_cancel=should_cancel, now=self.clock())

    def import_client_config(self, document, fmt, *, policy=None, limits=None):
        """Endpoints of a Clash/sing-box/subscription document (``sourcedesk``).

        This is the *format* half of an import: ``importer`` owns plain lists
        (TXT, URI, CSV, JSON) and this path owns proxy-client documents, so the
        two never become a second normalizer for the same input.  Credentials in
        a document are refused here exactly as they are in a flat list.
        """
        from . import sourcedesk
        if fmt == 'clash':
            return sourcedesk.import_clash(document, normalize=normalize_custom, limits=limits)
        if fmt == 'singbox':
            return sourcedesk.import_singbox(document, normalize=normalize_custom, limits=limits)
        raise WorkbenchError(tr(f'Неизвестный формат конфигурации: {fmt}',
                                f'unknown configuration format: {fmt}'))

    def add_members(self, collection_id, canonical_values, origin='import'):
        """Add canonical addresses to a collection through the one membership writer."""
        added = 0
        for value in canonical_values:
            endpoint = upsert_endpoint(self.conn, value)
            schema.add_member(self.conn, collection_id, endpoint, origin=origin, now=self.clock())
            self.conn.execute('INSERT OR IGNORE INTO candidates(proxy, endpoint_id) VALUES (?, ?)',
                              (value, endpoint))
            added += 1
        self.conn.commit()
        return added

    # -- profiles and presets ----------------------------------------------

    def profile_list(self):
        return list(self.profiles().list())

    def presets(self, query='', category=None, capability=None):
        from . import servicecatalog
        return servicecatalog.search_presets(self.catalog(), query, category, capability)

    # -- pools -------------------------------------------------------------

    def pool_status(self, pool_id):
        return self.pools().status(pool_id)

    def pool_refill(self, pool_id, source, budget=None, now=None):
        from . import pools
        return pools.refill(self.pools(), pool_id, source, budget=budget,
                            now=now if now is not None else self.clock())

    # -- schedules ---------------------------------------------------------

    def schedule_plan(self, spec_id, now=None):
        """Next run of one schedule, with its timezone and window."""
        from . import scheduler
        engine = scheduler.Scheduler(self.schedules(), clock=self.clock)
        spec = next((item for item in engine.list() if item.id == spec_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {spec_id}',
                                    f'schedule not found: {spec_id}'))
        moment = self.clock() if now is None else now
        return engine.plan(spec, engine.state(spec.id), moment)

    # -- probes ------------------------------------------------------------

    def probe_options(self, **fields):
        from . import probes
        return probes.validate_options(fields)

    def probe_one(self, proxy, targets, options, transport):
        """Check one endpoint with the modes-and-evidence probe (``probes``).

        ``transport`` is the caller-owned callable that opens a connection
        through ``proxy``; the engine supplies it, so this module never becomes
        a second network entry point.
        """
        from . import probes
        return probes.check_targets(transport, tuple(targets), options)

    def probe_mode(self, name, base=None, monitoring=False):
        from . import probes
        return probes.resolve_mode(name, base=base, monitoring=monitoring)

    # -- pipeline ----------------------------------------------------------

    def pipeline_priors(self, collection_id, profile_id, max_age_s):
        """Known-good results for the current profile revision and public access."""
        from . import jobrunner, pipeline
        now = self.clock()
        # A named revision can coexist with the unversioned configuration
        # saved by scan. In a tie prefer the named profile's rules.
        record = self.conn.execute(
            "SELECT id, revision, config FROM profiles WHERE id=? OR id=(? || '@' || revision) "
            "ORDER BY revision DESC, id DESC LIMIT 1", (profile_id, profile_id)).fetchone()
        if record is None:
            return pipeline.PriorIndex(now=now, max_age_s=max_age_s)
        config = json.loads(record[2])
        if record[0] != profile_id:
            config, _, _ = jobrunner._scan_config(self, config)
        scope = core.Scope(collection_id, profile_id, record[1], snapshot_network(config))
        reputation = config.get('reputation') or {}
        denylist = load_local_denylist(self.data) if reputation.get('local_enabled', True) else None
        _require_readable_denylist(denylist)
        policy = core.Policy(min_success=policy_min_success(jobrunner._saved_min_success(config)),
                             strict=bool(reputation.get('strict')), backfill_legacy_ttl=False,
                             deny_match=denylist.match if denylist is not None else None)

        def admitted():
            rows = _scoped_measurements(self.conn, profile_id, scope, PUBLIC_ACCESS, policy, compact=True)
            for proxy, row, _, _ in rows:
                decision = core.admit(row, scope, PUBLIC_ACCESS, policy, now)
                if decision.admitted:
                    # Reliability is the ranking signal. The expiration
                    # timestamp only bounds reuse, even across a pause.
                    reliability = row.get('min_target_reliability', row.get('reliability'))
                    yield pipeline.PriorItem(proxy, decision.checked_at, value=core.reliability_fraction(reliability),
                                             exit_ip=exit_address_of(row) or None, valid_until=decision.valid_until)

        return pipeline.PriorIndex(admitted(), now=now, max_age_s=max_age_s)

    # -- keys --------------------------------------------------------------

    def key_bootstrap(self, name='administrator', permissions=None, ttl_s=None):
        """Issue the first administrative key through a local trusted bootstrap.

        This is the only way an administrator comes into existence, and it needs
        a locally trusted caller, not a secret from the network.

        The default permission set is *this machine's* administrator: key
        administration plus every write the control API offers.  Anything less
        would hand the user a key that cannot create a collection, import a
        list, submit a check or export -- the key would exist and still answer
        403 for everything they asked it for.
        """
        return self.keys().bootstrap_admin(local_trusted=True, name=name,
                                           permissions=permissions or local_admin_permissions(),
                                           ttl_s=ttl_s)

    def key_admin(self, secret):
        """The administrative identity a presented secret resolves to, or ``None``."""
        from . import apikeys
        try:
            return self.keys().authenticate(secret, permission='admin.keys')
        except apikeys.ApiKeyError:
            return None

    def key_actor(self, secret):
        return self.keys().authenticate(secret)

    # -- backups and layout (desktop) --------------------------------------

    def layout(self):
        from . import desktop
        return desktop.resolve_layout()

    def backup_create(self, reason='manual', name=None):
        """A technical backup of the database with its manifest and checksum."""
        if not self.db_path.is_file():
            raise WorkbenchError(tr('Нет базы данных для резервной копии.',
                                    'there is no database to back up'))
        return schema.create_backup(self.db_path, self.backup_dir, reason=reason, name=name,
                                    app_version=PRODUCT_VERSION, now=self.clock())

    @property
    def backup_dir(self):
        """Where backups live: inside the data folder the desktop layout names."""
        return self.data / 'backups'

    def backup_list(self):
        """Existing backups with their manifest, newest first."""
        target = self.backup_dir
        if not target.is_dir():
            return []
        found = []
        for path in sorted(target.iterdir(), reverse=True):
            if not path.is_file() or path.name.endswith(schema.MANIFEST_SUFFIX):
                continue
            manifest = path.with_name(path.name + schema.MANIFEST_SUFFIX)
            info = {'name': path.name, 'path': str(path), 'manifest': str(manifest),
                    'present': path.is_file(), 'size': path.stat().st_size}
            if manifest.is_file():
                try:
                    info['manifest_data'] = schema.as_manifest(manifest)
                except (OSError, UnicodeError, ValueError, schema.DbError):
                    info['manifest_data'] = None
            found.append(info)
        return found


def local_admin_permissions():
    """What an administrator of *this* installation may do.

    Key administration on its own is not administration: a key that may only
    read keys cannot create a collection, import a list, submit a check or
    export, and the user would see 403 for every action they took it for.
    """
    from . import apikeys
    return tuple(sorted(set(apikeys.ADMIN_PERMISSIONS) | set(apikeys.WRITE_PERMISSIONS)
                        | set(apikeys.READ_PERMISSIONS)))


class WorkbenchError(RuntimeError):
    """A management operation refused; the CLI prints it, the API codes it.

    Module exceptions stay inside :class:`Workbench`; this is the single
    boundary both surfaces share, so a refusal reads the same in a terminal and
    in a JSON body.
    """

    def __init__(self, message, code='E_STATE_SNAPSHOT_STATIC'):
        super().__init__(message)
        self.code = code


class _PublicRefusal(WorkbenchError):
    """A fixed localized instruction containing no input, paths or exception text."""


def _cli_failure(exc, stage):
    message = str(exc) if isinstance(exc, _PublicRefusal) else cli_messages.explain(exc, stage)
    print(message, file=sys.stderr)
    return 2


async def stoppable(coro, stop_file):
    task = asyncio.create_task(coro)
    try:
        while not task.done():
            if stop_file and stop_file.exists():
                task.cancel()
                break
            await asyncio.wait({task}, timeout=0.25)
        return await task
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def download_geoip(path, timeout=60, url=None, validate=None):
    """Fetch the latest DB-IP Lite CSV (country by default); returns the month downloaded."""
    error = None
    url = url or geoip.DOWNLOAD_URL
    validate = validate or geoip.validate_download
    async with httpx.AsyncClient(trust_env=False, verify=TLS, timeout=timeout, follow_redirects=True) as client:
        for month in geoip.candidate_months():
            async with client.stream('GET', url.format(month=month)) as response:
                if response.status_code == 404:
                    error = 'HTTP_404'
                    continue
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > geoip.MAX_DOWNLOAD_BYTES:
                        raise ValueError('GEOIP_TOO_LARGE')
            validate(bytes(body))
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + '.tmp')
            with geoip.country_update(path):
                temp.write_bytes(body)
                temp.replace(path)
            return month
    raise ValueError(error or 'GEOIP_UNAVAILABLE')


def serve(args):
    """Read-only HTTP API over the latest export; runs next to scans without the data lock."""
    from . import api
    port = api.DEFAULT_PORT if args.port is None else args.port
    if not 0 <= port <= 65535:
        print(tr('Неверный порт API', 'Invalid API port'), file=sys.stderr)
        return 2
    try:
        server = api.make_api_server(args.data, args.host, port, args.api_token, execute_jobs=True)
    except (ValueError, OSError) as exc:
        print(tr(f'API не запущено: {exc}', f'API not started: {exc}'), file=sys.stderr)
        return 2
    shown = f'[{args.host}]' if ':' in args.host else args.host
    base = f'http://{shown}:{server.server_port}'
    print(tr(f'API: {base}  (Ctrl+C — остановить)', f'API: {base}  (Ctrl+C to stop)'), flush=True)
    print(f'  {base}/proxies?protocol=socks5&country=DE&limit=10&format=txt', flush=True)
    print(f'  {base}/random?max_latency=1500', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def run_gateway(args, countries):
    """Rotating local proxy over the latest export; like serve, it never takes the data lock."""
    from . import gateway
    port = gateway.DEFAULT_PORT if args.port is None else args.port
    if not 0 <= port <= 65535:
        print(tr('Неверный порт шлюза', 'Invalid gateway port'), file=sys.stderr)
        return 2
    filters = dict(protocol=args.protocol, countries=countries, anonymity=args.min_anonymity,
                   max_latency=args.max_latency)
    # `args.api_token` is deliberately not read for the gateway: the password is a
    # separate identity.  On a LAN bind the gateway makes
    # its own and prints it, so a password a phone was given is never a control
    # secret and a leaked API token is never a working proxy.
    gateway_token = getattr(args, 'gateway_token', None)
    if gateway_token and args.api_token and gateway_token == args.api_token:
        print(tr('Пароль шлюза не должен совпадать с токеном API: задайте --gateway-token.',
                 'the gateway password must not equal the API token: set --gateway-token'),
              file=sys.stderr)
        return 2

    async def run():
        server = await gateway.start(args.data, args.host, port, gateway_token, filters, args.rotate,
                                     max(0, args.max_per_proxy), max(0.0, args.session_ttl) * 60,
                                     lan=args.lan)
        pool = server.gateway.pool
        shown_host = server.bind.published_host if args.lan and gateway.is_loopback(args.host) else args.host
        shown = f'[{shown_host}]' if ':' in shown_host else shown_host
        address = f'{shown}:{server.sockets[0].getsockname()[1]}'
        available = len(pool.matching(binding=pool.default_binding))
        print(tr(f'Ротирующий прокси: {address} (HTTP и SOCKS5 TCP), в пуле {available} прокси. Ctrl+C — остановить.',
                 f'Rotating proxy: {address} (HTTP and SOCKS5 TCP), {available} proxies in the pool. Ctrl+C to stop.'),
              flush=True)
        if server.gateway.token_origin == 'generated':
            print(tr(f'Пароль шлюза (сохраните): {server.gateway.token}',
                     f'Gateway password (save it): {server.gateway.token}'), flush=True)
        if server.gateway.token:
            print(f'  curl -x http://workbench:PASSWORD@{address} https://example.org/  # replace PASSWORD',
                  flush=True)
            print(f'  curl -x http://country-de-session-1:PASSWORD@{address} https://example.org/',
                  flush=True)
        else:
            print(f'  curl -x http://{address} https://example.org/', flush=True)
            print(f'  curl http://{address}/status', flush=True)
        async with server:
            await server.serve_forever()
    try:
        asyncio.run(run())
    except (ValueError, OSError) as exc:
        print(tr(f'Шлюз не запущен: {exc}', f'Gateway not started: {exc}'), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


def bench_chain(args):
    """Measure the chain on its own fixture and print what it measured.

    This is the only place a user can see the chain's own numbers, and it is a
    local synthetic run: documentation addresses, a stub measurement, no socket
    and no DNS.  The notice travels with every number, because a throughput
    figure without it reads as a claim about live public proxies.
    """
    from . import pipeline as chain
    try:
        report = chain.benchmark(items=max(1, int(args.bench_items)), find_n=max(0, int(args.bench_n)),
                                 what=args.count_what).to_public()
    except chain.PipelineError as exc:
        print(tr(f'Ошибка замера: {exc}', f'Benchmark failed: {exc}'), file=sys.stderr)
        return 2
    emit(args, report)
    if not args.json:
        print(tr(f'Фикстура {report["fixture"]} (digest {report["digest"]}), адресов {report["items"]}, '
                 f'состояние {report["state"]}, {report["measured"]} измерений, '
                 f'{report["items_per_s"]:.1f} в секунду, первый результат {report["time_to_first_s"]:.3f} с, '
                 f'до N {report["time_to_n_s"] if report["time_to_n_s"] is not None else "—"} с.',
                 f'Fixture {report["fixture"]} (digest {report["digest"]}), {report["items"]} addresses, '
                 f'state {report["state"]}, {report["measured"]} measured, {report["items_per_s"]:.1f}/s, '
                 f'first result {report["time_to_first_s"]:.3f}s, '
                 f'to N {report["time_to_n_s"] if report["time_to_n_s"] is not None else "—"}s.'), flush=True)
        print(report['notice'], file=sys.stderr)
    return 0


def _cmd_api_key(workbench, args, action):
    """``api-key bootstrap|list|create|rotate|revoke|...`` -- F29, the user path.

    ``bootstrap`` is the only way an administrator comes into existence and it
    needs a locally trusted caller, so it prints the secret exactly once and
    never stores it.
    """
    from . import apikeys
    manager = workbench.keys()
    if action in ('bootstrap', 'init'):
        # This is the one branch that needs no key: the caller is the local,
        # file-locked process the user started.  It is therefore also the only
        # branch that must not be able to run twice by accident.
        admins = existing_admin_keys(workbench)
        if admins and not args.yes:
            return emit(args, {'already': [item['name'] for item in admins]},
                        tr(f'Административный ключ уже есть: {admins[0]["name"]}. '
                           'Новый выдаст --yes.', f'an administrator key already exists: {admins[0]["name"]}. '
                           'Use --yes for another one.'))
        issued = manager.bootstrap_admin(local_trusted=True, name=args.name or 'administrator',
                                         permissions=local_admin_permissions(),
                                         ttl_s=(args.ttl_days * 86400) if args.ttl_days else None)
        return emit(args, {'id': issued.info.id, 'prefix': issued.info.prefix, 'secret': issued.secret},
                    tr(f'Ключ {issued.info.id} ({issued.info.prefix}). СЕКРЕТ ПОКАЗЫВАЕТСЯ ОДИН РАЗ:\n{issued.secret}',
                       f'key {issued.info.id} ({issued.info.prefix}). THE SECRET IS SHOWN ONCE:\n{issued.secret}'))
    if action in ('', 'list'):
        rows = [item.as_dict() for item in manager.list_keys(actor=_admin_actor(workbench, args),
                                                             limit=args.limit or 500)]
        return emit(args, rows, '\n'.join(
            f"{item['id']} {item['name']} {item['state']} {','.join(sorted(item.get('permissions') or ()))[:60]}"
            for item in rows) or tr('Ключей нет.', 'no keys'))
    if action == 'create':
        permissions = tuple(args.permission) or apikeys.READ_PERMISSIONS
        unknown = sorted(set(permissions) - set(apikeys.PERMISSIONS))
        if unknown:
            raise WorkbenchError(tr(f'Неизвестные права: {", ".join(unknown)}',
                                    f'unknown permissions: {", ".join(unknown)}'), 'E_VALIDATION_FIELD')
        scope = {'collections': list(args.scope_collection)} if args.scope_collection else None
        issued = manager.create(actor=_admin_actor(workbench, args), name=args.name or 'key',
                                permissions=permissions, scope=scope,
                                ttl_s=(args.ttl_days * 86400) if args.ttl_days else None)
        return emit(args, {'id': issued.info.id, 'prefix': issued.info.prefix, 'secret': issued.secret},
                    tr(f'Ключ {issued.info.id} ({issued.info.prefix}). СЕКРЕТ ПОКАЗЫВАЕТСЯ ОДИН РАЗ:\n{issued.secret}',
                       f'key {issued.info.id} ({issued.info.prefix}). THE SECRET IS SHOWN ONCE:\n{issued.secret}'))
    key_id = args.key_id or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    if not key_id:
        raise WorkbenchError(tr('Укажите ключ: --key-id ИД', 'name the key: --key-id ID'))
    actor = _admin_actor(workbench, args)
    if action == 'rotate':
        issued = manager.rotate(key_id, actor=actor, grace_s=max(0.0, args.grace))
        return emit(args, {'id': issued.info.id, 'prefix': issued.info.prefix, 'secret': issued.secret},
                    tr(f'Новый секрет ключа {key_id} (старый живёт {args.grace:g} с):\n{issued.secret}',
                       f'new secret of key {key_id} (old one lives {args.grace:g} s):\n{issued.secret}'))
    simple = {'revoke': manager.revoke, 'disable': manager.disable,
              'enable': manager.enable, 'delete': manager.delete}
    if action in simple:
        info = simple[action](key_id, actor=actor)
        return emit(args, info.as_dict() if hasattr(info, 'as_dict') else {'id': key_id, 'state': action})
    raise WorkbenchError(tr(f'Неизвестное действие api-key: {action}',
                            f'unknown api-key action: {action}'))


def existing_admin_keys(workbench):
    """Active keys that already hold ``admin.keys``, read without a key.

    The bootstrap branch is the only command that acts without a credential,
    so it has to be able to see whether one already exists -- otherwise every
    invocation would mint another administrator.
    """
    found = []
    for row in workbench.conn.execute(
            'SELECT id, name, permissions_json, revoked_at, disabled_at, expires_at FROM api_keys').fetchall():
        if row['revoked_at'] is not None or row['disabled_at'] is not None:
            continue
        if row['expires_at'] is not None and row['expires_at'] <= workbench.clock():
            continue
        try:
            permissions = set(json.loads(row['permissions_json'] or '[]'))
        except (TypeError, ValueError):
            continue
        if 'admin.keys' in permissions:
            found.append({'id': row['id'], 'name': row['name']})
    return found


#: Where the management commands read the administrator secret from.  An
#: environment variable and not ``argv``: a secret in the command line is visible
#: to every process on the machine and lands in the shell history.
ADMIN_KEY_ENV = 'PROXY_WORKBENCH_ADMIN_KEY'


def _admin_actor(workbench, args):
    """The administrator identity the management commands act as.

    Every privileged branch needs a *real* key: ``apikeys`` issues keys, and a
    command that could act without one would be a second way around the
    permission checks.  ``api-key bootstrap`` is the only branch that mints one
    without a key, and it does so because it is locally trusted.
    """
    from . import apikeys
    secret = os.environ.get(ADMIN_KEY_ENV) or args.admin_token or ''
    if not secret:
        raise WorkbenchError(tr(
            f'Нужен административный ключ: задайте {ADMIN_KEY_ENV} или выполните api-key bootstrap',
            f'an administrator key is required: set {ADMIN_KEY_ENV} or run api-key bootstrap'),
            'E_AUTH_PERMISSION')
    try:
        return workbench.keys().authenticate(secret, permission='admin.keys')
    except apikeys.ApiKeyError as exc:
        raise WorkbenchError(tr(f'Административный ключ не принят: {exc}',
                                f'the administrator key was refused: {exc}'), 'E_AUTH_PERMISSION') from None


def main(argv=None):
    utf8_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['doctor']:
        from . import doctor
        return doctor.main(argv[1:])
    try:
        p = parser()
        args = _check_arguments(p, argv)
    except (OSError, sqlite3.Error, schema.DbError, ValueError) as exc:
        return _cli_failure(exc, 'storage')
    source_check = args.command == 'source' and (args.items or [])[:1] == ['check']
    if not source_check and args.command not in ('run', 'scan', 'test', 'collect', 'export', 'import', 'get'):
        return _dispatch(p, args)
    # Include startup (data folder, locks, database) and final progress writes.
    # Parser errors still exit via SystemExit(2), outside this boundary.
    try:
        with contextlib.ExitStack() as resources:
            return _dispatch(p, args, resources)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print(tr('Остановлено. Проверьте состояние задания перед повтором.',
                 'Stopped. Check the job state before retrying.'), file=sys.stderr)
        return 130
    except Exception as exc:
        return _cli_failure(exc, 'source check' if source_check else args.command)


def _dispatch(p, args, resources=None):
    if args.command == 'doctor':
        from . import doctor
        if args.items:
            p.reject(tr('Уберите позиционные аргументы doctor.', 'doctor takes no positional arguments.'))
        return doctor.run(data=args.data, port=args.port or 0, as_json=args.json)
    if getattr(args, 'check_bundle', None) is not None and args.command not in ('test', 'scan', 'run'):
        p.reject(tr('--check-bundle доступен в test, scan и run.', '--check-bundle requires test, scan or run.'))
    if getattr(args, 'source_bundle', None) is not None and (args.command not in ('collect', 'run') or args.no_sources):
        p.reject(tr('--source-bundle требует collect или run без --no-sources.',
                   '--source-bundle requires collect or run without --no-sources.'))
    if '@signed' in (getattr(args, 'source_bundle', None), getattr(args, 'check_bundle', None)):
        from . import asset_catalog_bundles
        asset_catalog_bundles.pin(args)
    if args.lan and args.command != 'gateway':
        p.reject(tr('--lan доступен только для gateway.', '--lan is available only for gateway.'))
    if args.passed_only and args.command != 'test':
        p.reject(tr('--passed-only доступен только для test.', '--passed-only is only available for test.'))
    if args.cancel_on_goal and (args.command not in ('test', 'scan', 'run') or args.want <= 0):
        p.reject(tr('--cancel-on-goal требует --want больше нуля в test, scan или run.',
                   '--cancel-on-goal requires a positive --want in test, scan or run.'))
    if args.check_as_collected and args.command != 'run':
        p.reject(tr('--check-as-collected доступен только для run.', '--check-as-collected requires run.'))
    if args.prioritize_sources and args.command != 'run':
        p.reject(tr('--prioritize-sources доступен только для run.', '--prioritize-sources requires run.'))
    if (args.adaptive_timeout or args.confirm_passed) and args.command not in ('test', 'scan', 'run'):
        p.reject(tr('--adaptive-timeout и --confirm-passed доступны в test, scan и run.',
                    '--adaptive-timeout and --confirm-passed require test, scan or run.'))
    collect_limits = (args.collect_max_items, args.collect_max_requests, args.collect_max_bytes)
    if any(n is not None for n in collect_limits) and args.command not in ('collect', 'run'):
        p.reject(tr('Лимиты сбора доступны в collect и run.', 'Collection limits apply to collect and run.'))
    if args.command == 'collect' and args.want and args.count_what != 'endpoint':
        p.reject(tr('collect считает адреса. Для IP используйте scan или run.',
                   'collect counts endpoints. Use scan or run for IP-based goals.'))
    cli_messages.numeric_options(p, args, {
        'source_max_bytes': (1, MAX_SOURCE_BYTES),
        'source_max_line_bytes': (1, MAX_SOURCE_LINE_BYTES),
        'source_max_candidates': (1, MAX_SOURCE_CANDIDATES),
        'source_max_redirects': (0, MAX_SOURCE_REDIRECTS),
        'min_success': (0, 1),
    })
    if getattr(args, 'speedtest_url', None) and getattr(args, 'speedtest_bytes', None) is not None:
        from . import probes
        # Below the smallest honest sample every speed test ends "insufficient":
        # the run would pay for a download on every proxy and never get a number.
        if args.speedtest_bytes < probes.SPEED_LIMITS.min_bytes:
            p.reject(tr(f'--speedtest-bytes должен быть не меньше {probes.SPEED_LIMITS.min_bytes}',
                       f'--speedtest-bytes must be at least {probes.SPEED_LIMITS.min_bytes}'))
    try:
        countries = geoip.parse_countries(args.country)
        country_exclude = geoip.parse_countries(getattr(args, 'country_exclude', '') or '')
    except ValueError:
        p.reject(tr('Для --country и --country-exclude укажите двухбуквенные коды ISO через запятую, например DE,NL.',
                    'Use comma-separated two-letter ISO codes for --country and --country-exclude, for example DE,NL.'))
    country_basis = getattr(args, 'country_basis', 'endpoint') or 'endpoint'
    country_unknown = getattr(args, 'country_unknown', 'exclude') or 'exclude'
    export_now = cli_export.prepare_export(p, args, countries=countries, country_exclude=country_exclude,
                                           country_basis=country_basis, country_unknown=country_unknown)
    if args.command == 'test':
        return test_proxies(args)
    os.umask(0o077)
    if args.command == 'schedule' and args.items[:1] == ['preview']:
        # A proposed schedule never opens or locks the workspace.
        return management_command(args)
    if args.command == 'backup' and args.last_good:
        # Reads only standalone backup pairs, including from read-only media.
        # No live database, denylist or workspace lock. Recovery checks the
        # selection again and publishes exclusively outside the workspace.
        return management_command(args)
    args.data.mkdir(parents=True, exist_ok=True)
    if args.command == 'serve':
        return serve(args)
    if args.command == 'gateway':
        return run_gateway(args, countries)
    if args.command == 'get':
        return print_proxies(args, countries)
    if args.command == 'bench':
        return bench_chain(args)
    denylist = load_local_denylist(args.data, args.denylist_file)
    collect_denylist = Denylist.empty() if args.local_denylist is False else denylist
    # Exclusive OS lock is released even after a crash; read-only exports also lock.
    # The desktop app's job runner and scheduler hold it for a moment every
    # second, so a worker started from the interface waits for that instead of
    # failing on the first try; only a run that keeps the folder busy is refused.
    lock = (args.data / 'workbench.lock').open('a+b')
    if resources is not None:
        resources.callback(lock.close)
    deadline = time.monotonic() + DATA_LOCK_WAIT_S
    while True:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0); lock.write(b'0'); lock.flush(); lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() >= deadline:
                print(cli_messages.busy(), file=sys.stderr)
                if resources is None:
                    lock.close()
                return 2
            time.sleep(0.1)
    if args.command == 'clear-data':
        if not args.yes:
            p.reject(tr('clear-data требует явного --yes', 'clear-data needs an explicit --yes'))
        try:
            with exclusive_lock(args.data/'gui-instance.lock'):
                removed = clear_runtime(args.data, keep_lock=True)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            lock.close()
            return 2
        print(tr('Удалено: ', 'Deleted: ') + (', '.join(removed) if removed else tr('ничего', 'nothing')), flush=True)
        lock.close()
        return 0
    if args.command in MANAGEMENT_COMMANDS:
        # Management commands run under the same data lock as a scan, on the
        # same migrated database, and reach the modules through Workbench.
        try:
            return management_command(args)
        finally:
            if resources is None:
                lock.close()
    geo_path = args.geoip_db or geoip.default_path(args.data)
    if args.command == 'update-geoip':
        try:
            month = asyncio.run(download_geoip(geo_path, args.source_timeout))
        except (httpx.HTTPError, TimeoutError, OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            print(tr(f'Не удалось скачать базу стран: {reason}', f'Could not download the country database: {reason}'), file=sys.stderr)
            lock.close()
            return 2
        print(tr(f'База стран обновлена: DB-IP {month}. {geoip.ATTRIBUTION}', f'Country database updated: DB-IP {month}. {geoip.ATTRIBUTION}'), flush=True)
        try:
            month = asyncio.run(download_geoip(geoip.asn_path(args.data), args.source_timeout, geoip.ASN_URL,
                                               geoip.validate_asn_download))
        except (httpx.HTTPError, TimeoutError, OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            # Countries already work; providers are an extra and must not fail the update.
            print(tr(f'Не удалось скачать базу провайдеров: {reason}', f'Could not download the provider database: {reason}'),
                  file=sys.stderr)
        else:
            print(tr(f'База провайдеров обновлена: DB-IP {month}.', f'Provider database updated: DB-IP {month}.'), flush=True)
        lock.close()
        return 0
    try:
        geo = geoip.CountryDB.load_optional(geo_path)
    except (OSError, EOFError, UnicodeError, csv.Error):
        print(tr('База стран повреждена; выполните update-geoip.', 'The country database is damaged; run update-geoip.'), file=sys.stderr)
        geo = None
    except ValueError:
        print(tr('База стран не прошла проверку. Проверьте состояние восстановления.',
                 'The country database could not be verified. Check the restore status.'), file=sys.stderr)
        lock.close()
        return 2
    if countries and geo is None:
        print(tr('База стран не найдена: страна известна только для адресов из Geonode. '
              'Скачайте базу командой update-geoip.', 'No country database: countries are known only for Geonode addresses. '
              'Download it with the update-geoip command.'), file=sys.stderr)
    provider_of = local_provider_resolver(args.data)
    if args.no_hosting and provider_of is None:
        print(tr('База провайдеров не найдена: --no-hosting не действует. Скачайте её командой update-geoip.',
                 'No provider database: --no-hosting has no effect. Download it with the update-geoip command.'),
              file=sys.stderr)
    db = open_db(args.data / 'proxies.sqlite3')
    if resources is not None:
        resources.callback(db.close)
    country_of = None
    config = None
    profile = None
    code = 0
    latest = {}
    last_report = None
    last_scan_state = None
    scan_in_progress = False
    current_published = False
    scan_interrupted = False
    # The run is one job in the persistent lifecycle: a cancel, a crash or a
    # restart keeps the last completed result and the queue of unfinished items.
    # It is optional, so a read-only run still works.
    scan_workbench = None
    collection_run = None
    recovered_goal = skip_sources = None
    current_job_id = ['']
    try:
        scan_workbench = Workbench(args.data, db_path=args.data / 'proxies.sqlite3', conn=db)
    except (schema.DbError, sqlite3.Error, OSError):
        scan_workbench = None

    def update_progress(values):
        latest.update(values, updated_at=time.time())
        if args.progress_file:
            atomic(args.progress_file, json.dumps(latest))

    update_progress(dict(phase='starting', checked=0, candidates=0))

    stage = 'storage'
    try:
        # Normalize the scope before resolving any inputs. The same ID must
        # reach collection, queue construction, checking and publication.
        args.collection = _cli_collection_id(db, args.collection)
        if args.command in ('scan', 'run'):
            stage = 'config'
            config = target_config(args, denylist=denylist)
            # Reject an unsupported HTTP plan before the combined command
            # starts collection, opens a job or contacts a judge.
            probe_plan(config)
            if not config['reputation'].get('local_enabled', True):
                collect_denylist = Denylist.empty()
            profile = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]
        if args.command in ('run', 'scan'):
            _require_readable_denylist(collect_denylist)
            job_filters = dict(protocol=args.protocol, countries=sorted(countries),
                               min_anonymity=args.min_anonymity, want=args.want,
                               count_what=args.count_what)
            if args.cancel_on_goal:
                job_filters['cancel_on_goal'] = True
            job_budgets = dict(deadline_s=args.deadline or None,
                               max_requests=args.max_requests or None,
                               max_bytes=args.run_max_bytes or None)

            scan_selection = dict(
                rate=args.rate, min_success=args.min_success, denylist=denylist,
                min_anonymity=args.min_anonymity, protocol=args.protocol,
                max_latency=args.max_latency or None, countries=countries, country_exclude=country_exclude,
                country_basis=country_basis, country_unknown=country_unknown,
                exclude_hosting=args.no_hosting, provider_of=provider_of,
                collection_id=args.collection or None, count_what=args.count_what)
            if args.command == 'run' and scan_workbench is not None:
                from .cli_resume import CollectionRun
                from .overlap import CheckBatches
                stage = 'resume'
                collection_run = CollectionRun(scan_workbench, args, profile, job_filters, job_budgets)
                batches = CheckBatches(**job_budgets)
                collection_run.restore_checks(batches)
                if collection_run.recovered:
                    if args.want:
                        replay = collection_run.replay_goal(config, geo=geo, **scan_selection,
                                                            recheck=args.recheck or args.recheck_passing)
                        recovered_goal = asyncio.run(stoppable(replay, args.stop_file))
                    if recovered_goal is not None:
                        skip_sources = 'want_reached'
                    elif any(limit is not None and batches.summary[key] >= limit for key, limit in
                             (('requests', batches.request_limit), ('bytes', batches.byte_limit))):
                        skip_sources = 'E_LIMIT_BUDGET'
        if args.command in ('collect', 'run'):
            stage = 'collect'
            # F13: without an explicit `--sources` the collection follows the
            # user's *selection* in the source catalog, not the bundled flat
            # list of 55 URLs.  Before this, a run always asked for a list file
            # and a source the user had switched on in the catalog was never
            # downloaded at all.
            def source_limit(explicit, check_limit):
                # In a combined run the check's global budgets stay independent.
                if args.command == 'collect' and check_limit:
                    return min(explicit, check_limit) if explicit is not None else check_limit
                return explicit

            def selected_sources():
                sources = resolve_collect_sources(args, data=args.data)
                if args.prioritize_sources:
                    from . import sourcedesk
                    return sourcedesk.prioritize_sources(db, sources, collection_id=args.collection,
                                                         profile_id=profile, min_success=args.min_success)
                return sources

            async def collect_inputs(batches=None):
                options = {}
                limits = dict(max_items=args.collect_max_items,
                              max_requests=source_limit(args.collect_max_requests, args.max_requests),
                              max_bytes=source_limit(args.collect_max_bytes, args.run_max_bytes))
                if collection_run is not None:
                    options.update(_completed_feeds=collection_run.completed,
                                   _completed_inputs=collection_run.completed_inputs,
                                   on_checkpoint=collection_run.checkpoint, _keep_completed_page=True)
                    if args.input:
                        options['_input_prefix'] = collection_run.input_prefix
                    for key, counter in (('max_requests', 'requests'), ('max_bytes', 'bytes'), ('max_items', 'added')):
                        limits[key] = collection_run.remaining(counter, limits[key])
                if skip_sources:
                    # Report this invocation's zero spend without opening a list
                    # or overwriting the original collection checkpoint.
                    remaining = limits['max_items']
                    limits['max_items'] = 0
                    report = await collect_to_size(db, args.collection, selected_sources, args.input,
                                                   denylist=collect_denylist, **limits)
                    report['budget']['max_items'] = remaining
                    report.update(stop_reason=skip_sources, stopped_early=True,
                                  sources_total=collection_run.previous.get('sources_total', 0))
                    return report
                return await collect_to_size(
                    db, args.collection, selected_sources, args.input,
                    want=args.want if args.command == 'collect' else 0,
                    **limits, **options,
                    timeout=args.source_timeout, on_progress=update_progress, denylist=collect_denylist,
                    quiet=args.json and args.command == 'collect',
                    allow_private_sources=args.allow_private_sources, detect_protocols=args.detect_protocols,
                    max_source_bytes=args.source_max_bytes,
                    max_source_line_bytes=args.source_max_line_bytes,
                    max_source_candidates=args.source_max_candidates,
                    max_source_redirects=args.source_max_redirects,
                    allow_private_endpoints=args.allow_private_endpoints, _batches=batches)

            def save_collection(report):
                atomic(args.data / 'sources-report.json', json.dumps(report, indent=2) + '\n')
                summary = {k: report[k] for k in ('collection_id', 'collection_before', 'collection_size',
                           'added', 'raw_rows', 'blocked', 'sources_total', 'budget', 'budget_exhausted',
                           'requested', 'goal_met', 'stop_reason') if k in report}
                update_progress(dict(summary, candidates=report['collection_size'], phase='collecting'))
                if args.json and args.command == 'collect':
                    print(json.dumps(summary, ensure_ascii=False))
                else:
                    print(tr(f'В выбранной коллекции {report["collection_size"]} адресов, добавлено {report["added"]}.',
                             f'Selected collection has {report["collection_size"]} addresses, {report["added"]} added.'),
                          flush=True)

            if not args.check_as_collected or scan_workbench is None:
                async def collect_first():
                    if collection_run is None or skip_sources or batches.deadline is None:
                        return await collect_inputs()
                    # The normal sequential path has no concurrent checker
                    # to wake and cancel the outstanding source readers.
                    remaining = batches.deadline - time.monotonic()
                    if remaining <= 0:
                        batches.stop_readers('DEADLINE_EXCEEDED')
                    timer = asyncio.get_running_loop().call_later(
                        max(0, remaining), batches.stop_readers, 'DEADLINE_EXCEEDED')
                    try:
                        report = await collect_inputs(batches)
                        if batches.stopped:
                            report.update(stop_reason=batches.stopped, stopped_early=True)
                        return report
                    finally:
                        timer.cancel()
                        batches.collect_cost = None

                collected = asyncio.run(stoppable(collect_first(), args.stop_file))
                save_collection(collected)
        if args.command in ('scan', 'run', 'export') and (not args.check_as_collected or scan_workbench is None):
            # Include country metadata just received during this very run.
            country_of = country_resolver(db, geo)
        if args.command in ('scan', 'run'):
            stage = 'scan'
            workers = fit_workers(args.workers)
            print(tr(f'Воркеров: {workers}; полный обход; профиль {profile}', f'Workers: {workers}; full pass; profile {profile}'), flush=True)

            dnsbl_gate = asyncio.Semaphore(8)
            async def reputation_check(proxy, scan_config):
                policy = scan_config.get('reputation', {})
                if policy.get('dnsbl_enabled'):
                    async with dnsbl_gate:
                        return await screen_proxy(proxy, policy, denylist)
                return await screen_proxy(proxy, policy, denylist)

            # The judge and the bandwidth download are the expensive half of one
            # measurement, and they are the half that may only be paid for by a
            # proxy that already works.  They are wired here as the chain's
            # expensive stage instead of being folded into the request stage, so
            # that somebody else's service and a body-sized download are bounded
            # by the per-target limits and by the run's byte budget — which is
            # exactly what did not happen while both were one call.
            probe = check_proxy
            expensive_probe = None
            basic_config = config
            own_ips = ()
            if config.get('anonymity') or config.get('speedtest'):
                if config.get('anonymity') and (not skip_sources or args.watch):
                    stage = 'judge'
                    try:
                        if collection_run is not None and batches.deadline is not None:
                            async def detect_before_deadline():
                                remaining = batches.deadline - time.monotonic()
                                if remaining <= 0:
                                    return ()
                                timeout = asyncio.timeout(remaining)
                                try:
                                    async with timeout:
                                        return await detect_own_ips(config)
                                except TimeoutError:
                                    if not timeout.expired():
                                        raise
                                    return ()
                            own_ips = asyncio.run(stoppable(detect_before_deadline(), args.stop_file))
                        else:
                            own_ips = asyncio.run(detect_own_ips(config))
                    except (httpx.HTTPError, TimeoutError, OSError, ValueError) as exc:
                        raise _PublicRefusal(tr('Не удалось определить внешний IP через --judge-url. ',
                                                'Could not determine the external IP via --judge-url. ') +
                                             (tr('Проверьте формат ответа сервиса.', 'Check the response format.')
                                              if isinstance(exc, ValueError) else cli_messages.explain(exc, stage))) from None
                    stage = 'scan'
                    print(tr(f'Проверка анонимности: judge {public_url(config["anonymity"]["judge_url"])}', f'Anonymity check: judge {public_url(config["anonymity"]["judge_url"])}'), flush=True)
                # The profile hash covers the whole profile, judge and speedtest
                # included, so only the copy the request stage reads is trimmed.
                basic_config = {key: value for key, value in config.items()
                                if key not in ('anonymity', 'speedtest')}

                async def probe(proxy, scan_config, limiter):
                    return await check_proxy(proxy, basic_config, limiter)

                async def expensive_probe(proxy, scan_config, limiter, row):
                    """Judge and bandwidth for a proxy that already works.

                    The same two conditions the single call used to apply: the
                    judge is asked only of a proxy that reached a target, and the
                    bandwidth only of a proxy that reached every one of them.
                    """
                    if scan_config.get('anonymity') and own_ips and row.get('successes'):
                        row['anonymity'] = await judge_proxy(proxy, scan_config, limiter, own_ips)
                    if scan_config.get('speedtest') and (row.get('min_target_reliability') or 0) > 0:
                        row['speed'] = await measure_speed(proxy, scan_config, limiter)
                    return row

            # Whether the cheap stage runs at all.  Its size used to be this
            # number of connections; it is now the chain's derived worker count,
            # like everything else (F12, resources not workers).
            prefilter = fit_prefilter(workers, args.prefilter)

            async def run_scan(*, batches=None, limits=None, **options):
                nonlocal last_scan_state, scan_in_progress, scan_interrupted
                state = {}
                limits = job_budgets if limits is None else limits
                report_progress = update_progress
                # These private files are passed as a pair by gui.App.start.
                if (args.progress_file == args.data / 'gui-progress.json'
                        and args.stop_file == args.data / 'gui-stop'):
                    options['_gui_progress'] = True
                if batches is not None:
                    def report_progress(values):
                        update_progress(batches.combined(values))
                    options['_batches'] = batches
                scan_interrupted = False
                scan_in_progress = True
                try:
                    await scan(db, config, workers=workers, **scan_selection,
                               probe=probe, on_progress=report_progress, screen=reputation_check,
                               country_of=country_of, prefilter=prefilter,
                               prefilter_timeout=min(args.prefilter_timeout, args.connect_timeout),
                               deadline_s=limits.get('deadline_s'),
                               max_requests=limits.get('max_requests'),
                               max_bytes=limits.get('max_bytes'),
                               max_per_host=args.max_per_host,
                               min_host_interval_s=args.min_host_interval,
                               target_inflight=args.judge_concurrency,
                               expensive_probe=expensive_probe,
                               job_store=scan_workbench.jobs() if scan_workbench else None,
                               job_id=current_job_id[0] or None,
                               run_state=state, **options)
                except (KeyboardInterrupt, asyncio.CancelledError):
                    scan_interrupted = True
                    state.update(state='partial', stop_reason='stopped')
                    # The diagnostic export replaces the live CLI counters.
                    # Keep the earlier batches just as the live view does.
                    last_scan_state = batches.combined(state) if batches is not None else state
                    # Paused, not left ``running``: a job that still looks live
                    # refused every later run with E_CONFLICT_BUSY, and the same
                    # command could not continue where this one stopped.
                    if scan_workbench is not None:
                        pause_scan_job(scan_workbench.jobs(), current_job_id[0])
                    raise
                except Exception:
                    scan_interrupted = True
                    state.update(state='error', stop_reason='error')
                    last_scan_state = batches.combined(state) if batches is not None else state
                    if scan_workbench is not None:
                        pause_scan_job(scan_workbench.jobs(), current_job_id[0])
                    raise
                finally:
                    scan_in_progress = False
                last_scan_state = state
                return state

            def open_job(candidates, *, limits=None, **extra):
                current_job_id[0] = submit_scan_job(
                    scan_workbench, db, 'check', profile=profile, profile_revision=1,
                    collection_id=ensure_collection(db, args.collection or None),
                    candidates=candidates, filters=dict(job_filters, **extra),
                    budgets=job_budgets if limits is None else limits,
                    continue_interrupted=not extra.get('watch_round'))
                print(tr(f'Задание: {current_job_id[0]}', f'job: {current_job_id[0]}'), flush=True)
                return current_job_id[0]

            def close_job():
                if scan_workbench is None or not current_job_id[0]:
                    return
                from . import jobs as joblifecycle
                state_now = last_scan_state or {}
                reason = state_now.get('stop_reason') or joblifecycle.CODE_OK
                if state_now.get('state') == 'complete':
                    terminal = 'succeeded'
                elif reason == 'recheck_passing':
                    # A re-check of the passing addresses is complete when its
                    # own queue is; the items decide.
                    terminal = None
                else:
                    terminal = 'partial'
                finish_scan_job(scan_workbench.jobs(), current_job_id[0], terminal, reason)
                if state_now.get('target_status') or reason == 'LOCAL_NETWORK_UNAVAILABLE':
                    scan_workbench.jobs().save_checkpoint(current_job_id[0], 'execution', state_now)

            async def check_as_collected():
                nonlocal country_of
                from . import jobs

                async def check_batch(queue, limits, *, exhausted=None):
                    nonlocal country_of
                    finished = isinstance(queue, jobs.Job) and queue.terminal
                    current_job_id[0] = collection_run.open(queue, limits)
                    print(tr(f'Задание: {current_job_id[0]}', f'job: {current_job_id[0]}'), flush=True)
                    country_of = country_resolver(db, geo, job_id=current_job_id[0]
                                                  if country_basis == 'endpoint' else None)

                    state = await run_scan(batches=batches, limits={} if exhausted else limits, recheck=args.recheck,
                                           recheck_passing=args.recheck_passing, want=args.want,
                                           cancel_on_goal=args.cancel_on_goal, include_finished=True,
                                           on_checkpoint=collection_run.save_checks,
                                           _finished_only=finished or bool(exhausted))
                    if exhausted and not finished:
                        count = collection_run.store.unfinished(current_job_id[0])
                        state.update(state='partial', stop_reason=exhausted, pending=count,
                                     scope_candidates=state['scope_candidates'] + count)
                    if finished:
                        current_job_id[0] = ''
                        return state
                    if current_job_id[0] in batches.journals:
                        scan_workbench.jobs().pause(current_job_id[0], reason_code='awaiting_target_evidence')
                    else:
                        close_job()
                    current_job_id[0] = ''
                    return state

                async def produce(active):
                    if args.check_as_collected:
                        try:
                            report = await collect_inputs(active)
                        finally:
                            active.collect_cost = None
                    else:
                        report = collected
                    collection_run.collection_done = True
                    return report

                if recovered_goal is not None:
                    report, summary = await produce(batches), recovered_goal
                else:
                    report, summary = await batches.run(produce, collection_run.take_queue, check_batch, args.want)
                if args.check_as_collected:
                    # Keep the durable cursor until the atomic rename succeeds.
                    # A process killed here cannot rely on finally/interrupt().
                    save_collection(report)
                collection_run.finish(summary, replayed=recovered_goal is not None)
                country_of = country_resolver(db, geo)
                update_progress(dict(summary, candidates=summary['scope_candidates'], phase='scanning'))
                return summary

            first_pass = True
            while True:
                # A watch round rechecks only the passing set after the initial sweep.
                stage = 'scan'
                current_job_id[0] = ''
                if first_pass and collection_run is not None:
                    if args.check_as_collected:
                        stage = 'collect'
                    last_scan_state = asyncio.run(stoppable(check_as_collected(), args.stop_file))
                    collection_run = None
                else:
                    if first_pass:
                        if scan_workbench is not None:
                            stage = 'resume'
                            open_job(None)
                            stage = 'scan'
                        request = run_scan(recheck=args.recheck, recheck_passing=args.recheck_passing,
                                           want=args.want, cancel_on_goal=args.cancel_on_goal)
                    else:
                        request = run_scan(
                            recheck_passing=True,
                            open_job=(lambda queue: open_job(queue, watch_round=True))
                            if scan_workbench is not None else None)
                    last_scan_state = asyncio.run(stoppable(request, args.stop_file))
                    close_job()
                deferred = (bool(last_scan_state.get('target_status')) or
                            last_scan_state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE')
                stage = 'export'
                last_report = export_now(db, profile, denylist=denylist, country_of=country_of,
                                         provider_of=provider_of, run_state=last_scan_state, diagnostic=deferred)
                current_published = not deferred
                if deferred:
                    print(_target_pause_message(last_scan_state), file=sys.stderr, flush=True)
                    last_report.update(state='partial', **{key: last_scan_state.get(key) for key in
                                       ('target_status', 'target_index', 'next_attempt_at', 'stop_reason')})
                else:
                    first_pass = False
                    for key in ('target_status', 'target_index'):
                        latest.pop(key, None)
                update_progress(last_report)
                if not args.watch:
                    if deferred:
                        code = 1
                    break
                now = time.time()
                next_check = max(now + args.watch * 60, last_scan_state.get('next_attempt_at') or 0)
                update_progress(dict(phase='waiting', next_check_at=next_check))
                if not deferred:
                    print(tr(f'Сохранено {last_report["exported"]}. Следующая перепроверка рабочих прокси через {args.watch:g} мин.', f'Saved {last_report["exported"]}. Next re-check of working proxies in {args.watch:g} min.'),
                          flush=True)
                asyncio.run(stoppable(asyncio.sleep(next_check - now), args.stop_file))
        elif args.command == 'export':
            stage = 'profile'
            profile = (args.data / 'last-profile.txt').read_text(encoding='utf-8').strip()
            stage = 'export'
            # A selected slice is its own artifact and leaves the published
            # pointer alone, so the report is the only place the GUI
            # learns where that artifact is.
            last_report = export_now(db, profile, denylist=denylist, country_of=country_of, provider_of=provider_of)
            update_progress(last_report)
            current_published = last_report.get('kind') == 'published'
    except (KeyboardInterrupt, asyncio.CancelledError):
        if args.command == 'run':
            print(tr('Остановлено. Для продолжения повторите ту же команду run.',
                     'Stopped. Repeat the same run command to continue.'), flush=True)
        elif args.command == 'scan':
            print(tr('Остановлено. Для продолжения повторите scan с теми же параметрами и --data.',
                     'Stopped. Repeat scan with the same options and --data to continue.'), flush=True)
        else:
            print(tr('Остановлено. Проверьте уже сохранённые результаты перед повтором.',
                     'Stopped. Review saved results before retrying.'), file=sys.stderr)
        code = 130
    except Exception as exc:
        if collection_run is not None and collection_run.failed_cost is not None:
            print(tr('E_DATA_WRITE. Не удалось сохранить сбор. Проверьте доступ к базе и повторите команду run.',
                     'E_DATA_WRITE. Could not save collection progress. Check database access and repeat run.'),
                  file=sys.stderr)
        else:
            _cli_failure(exc, stage)
        code = 2
    finally:
        try:
            if collection_run is None or collection_run.failed_cost is None:
                db.commit()
            if collection_run is not None:
                collection_run.interrupt()
            if code and scan_interrupted and last_scan_state and profile \
                    and db.execute('SELECT 1 FROM profiles WHERE id=?', (profile,)).fetchone():
                update_progress(dict(phase='exporting_diagnostic'))
                try:
                    last_report = export_now(db, profile, denylist=denylist, country_of=country_of,
                                             provider_of=provider_of, run_state=last_scan_state, diagnostic=True)
                except Exception:
                    print(tr('Не удалось сохранить диагностический снимок. Проверьте свободное место и права записи.',
                             'Could not save the diagnostic snapshot. Check free space and write permissions.'), file=sys.stderr)
                else:
                    update_progress(last_report)
            if current_published and last_report:
                cli_export.print_export_summary(last_report)
        finally:
            phase = 'stopped' if code == 130 else 'error' if code else 'complete'
            if code == 1 and last_scan_state and (last_scan_state.get('target_status') or
                                                  last_scan_state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE'):
                phase = 'partial'
            update_progress(dict(phase=phase, exit_code=code))
            if resources is None:
                db.close()
                lock.close()
    return code


if __name__ == '__main__':
    # Keep the same WorkbenchError when CLI handlers import this module under -m.
    if __spec__ is not None:
        sys.modules.setdefault(__spec__.name, sys.modules[__name__])
    raise SystemExit(main())
