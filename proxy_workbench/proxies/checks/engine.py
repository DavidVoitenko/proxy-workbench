#!/usr/bin/env python3
"""Independent public proxy collector and resumable service benchmark."""
from __future__ import annotations

import argparse as argparse  # Re-exported for existing CLI callers.
import asyncio
import contextlib
from contextlib import asynccontextmanager as asynccontextmanager
import csv
import errno as errno
from functools import lru_cache as lru_cache
from itertools import islice as islice
import hashlib
import ipaddress as ipaddress
import json
import math as math
import os
from pathlib import Path
import random as random
import re as re
import shutil as shutil  # Re-exported for callers patching proxytool.shutil.copyfile.
import socket as socket
import sqlite3
import ssl as ssl  # Backward-compatible module attribute.
import stat as stat
import statistics as statistics
import sys
import tempfile as tempfile
import time
import zlib as zlib
from urllib.parse import (
    urlsplit as urlsplit, urlunsplit as urlunsplit, urljoin as urljoin, parse_qsl as parse_qsl, urlencode as urlencode,
)

import httpx

from proxy_workbench.base.branding import (
    DEFAULT_REQUEST_PROFILE as DEFAULT_REQUEST_PROFILE, PRODUCT_VERSION as PRODUCT_VERSION,
    merge_headers as merge_headers, profile_digest as profile_digest, validate_profile as validate_profile,
)
from proxy_workbench.base.branding import PRODUCT_NAME as PRODUCT_NAME
from proxy_workbench.base.branding import REQUEST_PROFILES as REQUEST_PROFILES
from .reputation import (
    Denylist, local_denial as local_denial, make_policy as make_policy, result_allowed as result_allowed,
    screen_proxy, verdict_blocks as verdict_blocks,
)
from proxy_workbench.base.maintenance import clear_runtime, exclusive_lock
from . import anonymity as anonymity
from proxy_workbench.cli import messages as cli_messages
# Preserve existing imports and overrides of the backup commands.
from proxy_workbench.cli.backup import (
    _backup_target as _backup_target, _cmd_backup as _cmd_backup, _cmd_backup_cleanup as _cmd_backup_cleanup,
    _cmd_backup_rebind as _cmd_backup_rebind, _cmd_backup_restore as _cmd_backup_restore,
    _retention_policy as _retention_policy,
)
# Preserve existing imports and overrides of the one-off check command.
from proxy_workbench.cli.diagnose import (
    _cmd_diagnose as _cmd_diagnose, _diagnose_inputs as _diagnose_inputs, _diagnose_status as _diagnose_status,
)
from proxy_workbench.cli.direct import (
    _direct_checks as _direct_checks, _direct_counters as _direct_counters,
    _direct_inputs as _direct_inputs, _direct_result as _direct_result,
    _print_direct_json as _print_direct_json, test_proxies,
)
from proxy_workbench.cli import export as cli_export
from proxy_workbench.cli.export import (
    _SelectionError as _SelectionError, print_proxies, read_selection_file as read_selection_file,
)
# Preserve imports and overrides of management commands and collection lookup.
from proxy_workbench.cli.management import (
    MANAGEMENT_COMMANDS, _as_json as _as_json, _busy_collection as _busy_collection,
    _cli_collection_id, _cmd_geo as _cmd_geo, _cmd_import as _cmd_import,
    _cmd_preset as _cmd_preset, _cmd_profile as _cmd_profile, _database_phrase as _database_phrase,
    _import_policy as _import_policy, _print_code as _print_code, _resolve_collection as _resolve_collection,
    active_profile_id as active_profile_id, emit, importer_error as importer_error, management_command,
    pools_error as pools_error, profiles_error as profiles_error, secrets_error as secrets_error,
)
from proxy_workbench.cli.parser import (
    EPILOG_EN as EPILOG_EN, EPILOG_RU as EPILOG_RU, _SourcesFile as _SourcesFile,
    _check_arguments, parser,
)
# Preserve existing imports and overrides of the pool commands.
from proxy_workbench.cli.pool import (
    POOL_SUBCOMMANDS as POOL_SUBCOMMANDS, _cmd_pool as _cmd_pool,
    _pool_budget as _pool_budget, _pool_watch_text as _pool_watch_text,
)
# Preserve existing imports and overrides of the schedule commands.
from proxy_workbench.cli.schedule import (
    _cmd_schedule as _cmd_schedule, _hhmm as _hhmm, parse_window as parse_window, scheduler_error as scheduler_error,
)
# Preserve existing command, completion and report imports.
from proxy_workbench.cli.sources import (
    SOURCE_SUBCOMMANDS as SOURCE_SUBCOMMANDS, _cmd_source as _cmd_source, _cmd_source_compare as _cmd_source_compare,
    _cohorts_text as _cohorts_text, _comparison_text as _comparison_text, _percent as _percent,
    _source_command as _source_command, _source_comparison_args as _source_comparison_args,
    _source_comparison_windows as _source_comparison_windows, _source_flag as _source_flag,
    _source_ids_argument as _source_ids_argument, _source_text as _source_text,
    _supplier_text as _supplier_text,
)
from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db as schema
from proxy_workbench.base import diagnostics as diagnostics
from ..export import files as export_files
# Preserve the original import paths for CLI, API and desktop readers.
from ..export.files import (EXPORT_GENERATION_RETENTION as EXPORT_GENERATION_RETENTION,
                            export_file as export_file, export_manifest as export_manifest)
from ..export.files import (_restore_bytes as _restore_bytes, current_generation_name as current_generation_name,
                            prune_export_generations as prune_export_generations)
from ..export.selection import (
    EXPORT_ORDERS as EXPORT_ORDERS, SORTS as SORTS, _EncodedSamples as _EncodedSamples,
    _EXPORT_REFERENCE as _EXPORT_REFERENCE, _EXPORT_ROWID as _EXPORT_ROWID,
    _export_measurements as _export_measurements, _indexed_measurement as _indexed_measurement,
    _may_have_reference as _may_have_reference, _restore_export_details as _restore_export_details,
    _row_order as _row_order, _top_export_rows as _top_export_rows, export as export,
    sort_rows as sort_rows, uptime_of as uptime_of,
)
from .geography import geoip
from proxy_workbench.base import http_outcomes as http_outcomes
# Keep saved results and observation hooks available to existing callers.
from .saved_measurements import (
    MIN_FRESHNESS_SECONDS as MIN_FRESHNESS_SECONDS, REPUTATION_STATUSES as REPUTATION_STATUSES,
    _KEEP_POSSIBLY_FRESH as _KEEP_POSSIBLY_FRESH, _MEASUREMENT_SUMMARY as _MEASUREMENT_SUMMARY,
    _collection_window as _collection_window, _decode_measurement as _decode_measurement,
    _finished_job_measurements as _finished_job_measurements, _job_window as _job_window,
    _long_integer_pattern as _long_integer_pattern, _number as _number,
    _observation_access_store as _observation_access_store, _prior_successes as _prior_successes,
    _recency as _recency, _result_restriction as _result_restriction,
    _scoped_measurements as _scoped_measurements, anonymous_access as anonymous_access,
    finish_job_item as finish_job_item, freshness_seconds as freshness_seconds,
    newest_measurements as newest_measurements, next_history as next_history,
    record_observation as record_observation, reputation_status as reputation_status, row_fresh as row_fresh,
    row_history as row_history, stamp_freshness as stamp_freshness,
)
from proxy_workbench.network import pace
from . import socks4 as socks4
from ..sources import catalog_settings as source_catalog_settings
# Keep existing CLI, API and job-runner imports of the source planning helpers.
from ..sources.catalog_settings import (
    CATALOG_ADAPTER_KINDS as CATALOG_ADAPTER_KINDS, LINE_KIND as LINE_KIND, SOURCE_KINDS as SOURCE_KINDS,
    SourcePlan as SourcePlan, _collection_specs as _collection_specs, _dedupe_sources as _dedupe_sources,
    _feed_digest as _feed_digest, _legacy_aliases as _legacy_aliases, _parse_source_url as _parse_source_url,
    _source_settings as _source_settings, _source_settings_path as _source_settings_path,
    catalog_source_plans as catalog_source_plans, plan_of_legacy_spec as plan_of_legacy_spec,
    read_sources_file as read_sources_file, source_catalog_for as source_catalog_for, source_key as source_key,
    source_plan_of as source_plan_of, source_selection_view as source_selection_view,
    source_spec as source_spec, sources_catalog as sources_catalog, write_source_settings,
)
# Keep the source history API and collector hooks at their original paths.
from ..sources.provenance import (
    _source_state_for_fetch as _source_state_for_fetch, _source_state_row as _source_state_row,
    _write_source_provenance as _write_source_provenance, record_source_generation as record_source_generation,
    record_source_identity as record_source_identity, record_source_observation as record_source_observation,
    record_source_state as record_source_state, source_contributions as source_contributions,
    stored_generation as stored_generation,
)
# GUI result pages and exports share these source lookups and ranking helpers.
from ..sources.recommendations import (
    _source_values as _source_values, listed_counts as listed_counts,
    recommendation_sources as recommendation_sources, recommender as recommender,
    source_map as source_map,
)
from proxy_workbench.base import tls
from ..export import formats as formats
from proxy_workbench.base.i18n import tr, utf8_output
from proxy_workbench.base import paths
from proxy_workbench.base import project_sign
from .pipeline import (
    AdaptiveConcurrency as AdaptiveConcurrency, MeasurementDeferred as MeasurementDeferred,
    PipelineControl as PipelineControl,
)

# Engine entry points and hooks shared by the CLI, API and desktop app.
from ..sources.http import (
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
from ..sources.collection_inputs import (
    DETECT_PROTOCOLS as DETECT_PROTOCOLS, HTTP_FIELDS_LINE as HTTP_FIELDS_LINE,
    INLINE_COMMENT as INLINE_COMMENT, LOCAL_PARSE_CACHE as LOCAL_PARSE_CACHE, LOOSE_ADDRESS as LOOSE_ADDRESS,
    SCHEMES as SCHEMES, _DNS_HOST as _DNS_HOST, _FAST_IPV4_PROXY as _FAST_IPV4_PROXY,
    _FAST_LOCAL_HOST as _FAST_LOCAL_HOST, _HOST_LABEL as _HOST_LABEL, _IPV4_HOST as _IPV4_HOST,
    _OCTET as _OCTET, _PLAIN_LOCAL as _PLAIN_LOCAL, _PROXY_SCHEME as _PROXY_SCHEME,
    _input_fingerprint as _input_fingerprint, _local_address as _local_address,
    _local_normalizer as _local_normalizer, _matches_local_input as _matches_local_input,
    _normalize_proxy as _normalize_proxy, _normalize_proxy_general as _normalize_proxy_general,
    _read_input_proof as _read_input_proof, _require_readable_denylist, _resume_cli_input as _resume_cli_input,
    ip_literal as ip_literal, load_local_denylist, loose_addresses as loose_addresses, normalize as normalize,
    normalize_custom as normalize_custom, normalize_custom_list as normalize_custom_list, public_url,
)
from ..sources.collection_store import (
    CANDIDATE_PAGE as CANDIDATE_PAGE, _CANDIDATE_PAGE_SQL as _CANDIDATE_PAGE_SQL,
    _ENDPOINT_COLUMNS as _ENDPOINT_COLUMNS, _candidate_batches as _candidate_batches,
    _insert_feed_rows as _insert_feed_rows, _ordered_member_query as _ordered_member_query,
    _prefer_protocol_index as _prefer_protocol_index, _queue_protocols as _queue_protocols,
    _write_local_candidates as _write_local_candidates, adopt_legacy_membership as adopt_legacy_membership,
    candidate_pages as candidate_pages, collection_candidates as collection_candidates,
    collection_queue as collection_queue, collection_queue_keys as collection_queue_keys,
    endpoint_columns as endpoint_columns, ensure_collection,
    ensure_public_collection as ensure_public_collection, meta_columns as meta_columns, open_db,
    open_db_with_report as open_db_with_report, record_candidate_meta as record_candidate_meta,
    upsert_endpoint as upsert_endpoint,
)
from ..sources.collection_run import (
    COLLECT_WRITE_BATCH as COLLECT_WRITE_BATCH, LOCAL_ITEM_WINDOW as LOCAL_ITEM_WINDOW,
    LOCAL_WRITE_WINDOW as LOCAL_WRITE_WINDOW, SOURCE_BACKOFF_S as SOURCE_BACKOFF_S,
    SOURCE_OUTCOMES as SOURCE_OUTCOMES, SOURCE_QUARANTINE_AFTER as SOURCE_QUARANTINE_AFTER,
    SOURCE_QUARANTINE_S as SOURCE_QUARANTINE_S, _LocalGoalReached as _LocalGoalReached,
    _source_backoff_seconds as _source_backoff_seconds, collect as collect, collect_to_size,
    preview_collect as preview_collect, run_preview as run_preview, source_outcome as source_outcome,
)
from .workbench import (
    Workbench, WorkbenchError, _PublicRefusal, local_admin_permissions,
)
from .candidate_selection import (
    PROTOCOLS as PROTOCOLS, PROTOCOL_ALIASES as PROTOCOL_ALIASES, PROTOCOL_EXPORTS as PROTOCOL_EXPORTS,
    PROXYCHAINS_TYPES as PROXYCHAINS_TYPES, country_criterion as country_criterion, country_resolver,
    criterion_digest as criterion_digest, exit_country as exit_country, filter_by_country as filter_by_country,
    geo_country_verdict as geo_country_verdict, is_hosting as is_hosting, local_provider_resolver,
    matches_selection as matches_selection, provider_resolver as provider_resolver,
    proxy_protocol as proxy_protocol, row_country as row_country,
)
from .probe_config import (
    MAX_SPEEDTEST_BYTES as MAX_SPEEDTEST_BYTES, SAFE_TARGET_HEADERS as SAFE_TARGET_HEADERS,
    SPEEDTEST_BYTES as SPEEDTEST_BYTES, _RESPONSE_CHECKS as _RESPONSE_CHECKS, _failure_limit as _failure_limit,
    _response_profile as _response_profile, allowed_failures as allowed_failures,
    capability_manifest as capability_manifest, policy_min_success as policy_min_success, probe_plan,
    snapshot_network as snapshot_network, target_config, validate_speedtest as validate_speedtest,
    validate_targets as validate_targets,
)
from .probe_runtime import (
    Rate as Rate, TARGET_OUTAGE_HOSTS as TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S as TARGET_OUTAGE_WINDOW_S,
    _CheckRun as _CheckRun, _target_pause_message,
)
from .probe_transport import (
    CERT_FORGERY_HOSTS as CERT_FORGERY_HOSTS,
    LOCAL_CONNECT_ERRNOS as LOCAL_CONNECT_ERRNOS, NETWORK_DOWN_ERRNOS as NETWORK_DOWN_ERRNOS,
    Transport as Transport, _LOCAL_RESOURCES as _LOCAL_RESOURCES, _network_down as _network_down,
    _probe_stage_of as _probe_stage_of, _tunnel_host_port as _tunnel_host_port, _ws_frame as _ws_frame,
    _ws_frames as _ws_frames, check_cert_forgery as check_cert_forgery,
    check_cert_forgery_status as check_cert_forgery_status,
    local_os_error as local_os_error, local_resource as local_resource,
    proxy_client as proxy_client, reachable as reachable, request_timeout as request_timeout,
)
from .probe_http import (
    _BudgetedProbeTransport as _BudgetedProbeTransport, _ReservedDownload as _ReservedDownload,
    _budgeted_transport as _budgeted_transport, _http_io as _http_io, _probe_io as _probe_io,
    _read_probe_body as _read_probe_body, _reference_length as _reference_length, detect_own_ips, judge_proxy,
    request_once as request_once,
)
from .probe_results import (
    _check_target_batch as _check_target_batch, _finished_probe as _finished_probe,
    _measurement_counts as _measurement_counts, _stamp_evidence as _stamp_evidence, _worked as _worked,
    blocked_result as blocked_result, check_capabilities as check_capabilities, check_proxy,
    exit_address_of as exit_address_of, measure_speed, measurement_bytes as measurement_bytes,
    measurement_requests as measurement_requests, plan_outcome_of as plan_outcome_of, summarize as summarize,
    unreachable_result as unreachable_result,
)
from .plan import (
    DEFAULT_MAX_RAM_BYTES as DEFAULT_MAX_RAM_BYTES, DEFAULT_RAM_PER_INFLIGHT as DEFAULT_RAM_PER_INFLIGHT,
    EXPENSIVE_TARGET as EXPENSIVE_TARGET, EndpointConcurrency as EndpointConcurrency,
    FDS_PER_REQUEST as FDS_PER_REQUEST, HostSpread as HostSpread, MAX_SCAN_RAM_BYTES as MAX_SCAN_RAM_BYTES,
    RESERVED_FDS as RESERVED_FDS, _already_canonical as _already_canonical, _candidate_host as _candidate_host,
    _candidate_line_bytes as _candidate_line_bytes, _check_budgets as _check_budgets,
    _check_workers as _check_workers, _raise_open_fds as _raise_open_fds,
    _requests_per_item as _requests_per_item, exit_address_possible as exit_address_possible, fit_prefilter,
    fit_workers, open_fd_budget as open_fd_budget, scan_ram_budget as scan_ram_budget,
)
from .run import (
    INSERT_RESULT as INSERT_RESULT, PUBLIC_ACCESS as PUBLIC_ACCESS, PUBLIC_ACCESS_ID as PUBLIC_ACCESS_ID,
    SCAN_CHECKPOINT_S as SCAN_CHECKPOINT_S, SCAN_IDLE_COMMIT_S as SCAN_IDLE_COMMIT_S,
    UPSERT_RESULT as UPSERT_RESULT, _HTTP_CHECKER as _HTTP_CHECKER, _RESULT_VALUES as _RESULT_VALUES,
    as_access as as_access, scan,
)
from .jobs import (
    finish_scan_job, pause_scan_job, run_pool_recheck as run_pool_recheck, submit_scan_job,
)

ROOT = paths.PACKAGE
TLS = tls.default_context()
# How long a run waits for the data folder lock held by a short background task.
DATA_LOCK_WAIT_S = 10.0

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
    from proxy_workbench.base import vault as os_vault
    os_vault.atomic_write_private(path, content.encode('utf-8'))


SNAPSHOT_SCHEMA_VERSION = 1
# Worker publication reads this limit at the start of each sample index pass.
_MAX_SAMPLE_SPANS = 32768


def _publish_legacy_files(directory, generation, names, report, before_commit=None):
    return export_files.publish_legacy_files(directory, generation, names, report, before_commit,
                                             retry_file_access=retry_file_access)


def bundled_sources_path():
    """The flat URL list the collector has always read by default."""
    return ROOT / 'sources.json'


def resolve_collect_sources(args, *, data=None, catalog=None):
    """Resolve the CLI selection using the active installation and settings writer."""
    return source_catalog_settings.resolve_collect_sources(
        args, data=data, catalog=catalog, bundled_sources_path=bundled_sources_path,
        write_source_settings=write_source_settings)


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
    from proxy_workbench.proxies.sources.http import (
        DEFAULT_SOURCE_MAX_REDIRECTS, SOURCE_REDIRECT_STATUSES, SourceFetchError,
        _is_blocked_source_hostname, _is_blocked_source_ip, _iter_decoded_chunks,
        _source_ip_literal, _validate_source_destination,
    )
    error = None
    url = url or geoip.DOWNLOAD_URL
    validate = validate or geoip.validate_download
    async with httpx.AsyncClient(trust_env=False, verify=TLS, timeout=timeout, follow_redirects=False) as client:
        for month in geoip.candidate_months():
            current_url = url.format(month=month)
            not_found = False
            initial_parsed = urlsplit(current_url)
            initial_is_https = initial_parsed.scheme == 'https'
            initial_host = (initial_parsed.hostname or '').split('%', 1)[0]
            try:
                initial_addr = ipaddress.ip_address(initial_host)
                allow_private_target = initial_addr.is_loopback
            except ValueError:
                initial_addr = None
                allow_private_target = False
            if not allow_private_target:
                if (initial_parsed.scheme not in ('http', 'https') or not initial_host
                        or _is_blocked_source_hostname(initial_host)
                        or (initial_addr is not None and _is_blocked_source_ip(initial_addr))
                        or (initial_addr is None and _source_ip_literal(initial_host) is not None)):
                    raise ValueError('GEOIP_UNSAFE_REDIRECT')
            for redirect_count in range(DEFAULT_SOURCE_MAX_REDIRECTS + 1):
                async with client.stream('GET', current_url, headers={'Accept-Encoding': 'identity'}) as response:
                    if response.status_code in SOURCE_REDIRECT_STATUSES:
                        location = response.headers.get('location')
                        if not isinstance(location, str) or not location.strip():
                            raise ValueError('GEOIP_UNSAFE_REDIRECT')
                        if redirect_count >= DEFAULT_SOURCE_MAX_REDIRECTS:
                            raise ValueError('GEOIP_UNSAFE_REDIRECT')
                        next_url = urljoin(current_url, location.strip())
                        next_parsed = urlsplit(next_url)
                        if next_parsed.scheme not in ('http', 'https') or (initial_is_https and next_parsed.scheme != 'https'):
                            raise ValueError('GEOIP_UNSAFE_REDIRECT')
                        if not allow_private_target:
                            try:
                                await _validate_source_destination(next_url)
                            except SourceFetchError as exc:
                                raise ValueError('GEOIP_UNSAFE_REDIRECT') from exc
                        current_url = next_url
                        continue
                    if response.status_code == 404:
                        error = 'HTTP_404'
                        not_found = True
                        break
                    response.raise_for_status()
                    body = bytearray()
                    try:
                        async for chunk in _iter_decoded_chunks(response, geoip.MAX_DOWNLOAD_BYTES):
                            body.extend(chunk)
                            if len(body) > geoip.MAX_DOWNLOAD_BYTES:
                                raise ValueError('GEOIP_TOO_LARGE')
                    except SourceFetchError as exc:
                        if exc.code == 'SOURCE_TOO_LARGE':
                            raise ValueError('GEOIP_TOO_LARGE') from exc
                        raise ValueError(exc.code) from exc
                validate(bytes(body))
                path = Path(path)
                path.parent.mkdir(parents=True, exist_ok=True)
                with geoip.country_update(path):
                    geoip.replace_file(path, body)
                return month
            if not not_found:
                raise ValueError('GEOIP_UNSAFE_REDIRECT')
    raise ValueError(error or 'GEOIP_UNAVAILABLE')


def serve(args):
    """Read-only HTTP API over the latest export; runs next to scans without the data lock."""
    from proxy_workbench.web.api import server as api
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
    from proxy_workbench.desktop.updates.self_update import container_news
    container_news()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def run_gateway(args, countries):
    """Rotating local proxy over the latest export; like serve, it never takes the data lock."""
    from proxy_workbench.gateway import server as gateway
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
    from proxy_workbench.cli import rotation as rotation_cli
    from proxy_workbench.unblock.nodes.model import UnblockError
    try:
        rotation = rotation_cli.from_args(args)
    except UnblockError as exc:
        print(rotation_cli.message(exc.code, tr), file=sys.stderr)
        return 2

    async def run():
        server = await gateway.start(args.data, args.host, port, gateway_token, filters, args.rotate,
                                     max(0, args.max_per_proxy), max(0.0, args.session_ttl) * 60,
                                     lan=args.lan, rotation=rotation)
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
        if rotation is not None:
            own, paid = (len(rotation.pools[name].matching()) if name in rotation.pools else 0
                         for name in ('personal', 'paid'))
            if own or paid:
                print(tr(f'Ваши прокси: свои {own}, платные {paid}.', f'Your proxies: own {own}, paid {paid}.'), flush=True)
            print(tr('Выход меняется автоматически. В HTTPS шлюз не видит страницу, поэтому замечает только обрыв '
                     'соединения. Если сайт показал отказ, смените выход сами:',
                     'The exit changes automatically. Inside HTTPS the gateway cannot see the page, so it notices '
                     'only a broken connection. When a site shows a refusal, change the exit yourself:'), flush=True)
            login = '-u workbench:PASSWORD ' if server.gateway.token else ''
            print(f"  curl {login}-d '{{\"close\":true}}' http://{address}/rotate", flush=True)
        async with server:
            await server.serve_forever()
    try:
        asyncio.run(run())
    except UnblockError as exc:
        print(rotation_cli.message(exc.code, tr), file=sys.stderr)
        return 2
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
    from proxy_workbench.web.api import keys as apikeys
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
    from proxy_workbench.web.api import keys as apikeys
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
        from proxy_workbench.reports import doctor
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
            if args.data:
                from proxy_workbench.base import asked
                resources.enter_context(asked.child(args.data))
                pace.CURRENT.share(args.data)
                resources.callback(pace.CURRENT.flush)
            return _dispatch(p, args, resources)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print(tr('Остановлено. Проверьте состояние задания перед повтором.',
                 'Stopped. Check the job state before retrying.'), file=sys.stderr)
        return 130
    except Exception as exc:
        return _cli_failure(exc, 'source check' if source_check else args.command)


def _dispatch(p, args, resources=None):
    if args.command == 'doctor':
        from proxy_workbench.reports import doctor
        if args.items:
            p.reject(tr('Уберите позиционные аргументы doctor.', 'doctor takes no positional arguments.'))
        return doctor.run(data=args.data, port=args.port or 0, as_json=args.json)
    if getattr(args, 'check_bundle', None) is not None and args.command not in ('test', 'scan', 'run'):
        p.reject(tr('--check-bundle доступен в test, scan и run.', '--check-bundle requires test, scan or run.'))
    if getattr(args, 'source_bundle', None) is not None and (args.command not in ('collect', 'run') or args.no_sources):
        p.reject(tr('--source-bundle требует collect или run без --no-sources.',
                   '--source-bundle requires collect or run without --no-sources.'))
    if '@signed' in (getattr(args, 'source_bundle', None), getattr(args, 'check_bundle', None)):
        from proxy_workbench.delivery.catalog import bundles as asset_catalog_bundles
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
    # Not a field of args: they name an interrupted run, also one of an older version.
    more_ports = 0
    if args.max_per_host is None:
        args.max_per_host, more_ports = 1, 3
    if args.check_as_collected is None:
        # Somebody who needs N proxies need not wait for every list first.
        args.check_as_collected = args.command == 'run' and args.want > 0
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
        if args.format not in ('txt', 'hostport', 'json'):
            p.reject(tr('Формат test: txt, hostport или json.', 'test format must be txt, hostport or json.'))
        return test_proxies(args)
    os.umask(0o077)
    project_sign.use(args.data)
    if args.command in ('serve', 'gateway') or args.command == 'run' and args.watch:
        project_sign.banner()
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
        if args.format not in ('txt', 'hostport', 'json'):
            from proxy_workbench.proxies.export import programs
            from proxy_workbench.web.api import server as api

            if args.format not in programs.PROGRAM_FORMAT_KEYS:
                p.reject(tr('Неизвестный формат get.', 'Unknown get format.'))
            rows, _ = api.Exports(args.data / 'exports').load()
            query = {
                'protocol': args.protocol, 'countries': countries, 'anonymity': args.min_anonymity,
                'max_latency': args.max_latency, 'min_mbps': 0, 'hosting': '0' if args.no_hosting else '',
            }
            selected = api.select(rows, query)
            if args.random:
                random.shuffle(selected)
            if args.top:
                selected = selected[:args.top]
            # Even an empty selection must leave redirected output fail-closed.
            res = programs.render_program(args.format, selected)
            out = getattr(sys.stdout, 'buffer', None)
            if out is None:
                sys.stdout.write(res.content)
            else:
                # The same bytes as from the window: text mode would write other line ends on Windows.
                sys.stdout.flush()
                out.write(res.content.encode('utf-8'))
                out.flush()
            if not res.included or res.skipped or res.verification == 'form_only':
                print(tr(res.summary_ru, res.summary_en), file=sys.stderr)
            return 0 if res.included else 1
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
    if (countries or country_exclude) and geo is None:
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
                exclude_hosting=args.no_hosting, exclude_socks4=args.no_socks4, provider_of=provider_of,
                collection_id=args.collection or None, count_what=args.count_what)
            if args.command == 'run' and scan_workbench is not None:
                from proxy_workbench.cli.resume import CollectionRun
                from ..jobs.overlap import CheckBatches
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
                    from ..sources import desk as sourcedesk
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
                report = await collect_to_size(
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
                # A run with its own limits spends exactly what it was given. Without them one small file follows.
                if all(limits[key] is None for key in limits) and not (batches is not None and batches.stopped):
                    from ..sources import abandoned
                    await abandoned.refresh_github_dates(args.data, report)
                return report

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
                    invalid = sum(row.get('invalid') or 0 for row in report.get('sources', ())
                                  if str(row.get('input', '')).startswith('local-input-'))
                    if invalid:
                        print(tr(f'В вашем списке пропущено строк: {invalid}. Здесь нужны адреса в интернете без логина и пароля.',
                                 f'Lines skipped in your list: {invalid}. Internet addresses without a login are needed here.'),
                              file=sys.stderr, flush=True)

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
                probe._uses_http_checker = True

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

            # How many quick connects may wait at once beside the full checks.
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
                cert_allowed = (
                    getattr(args, 'check_certificates', None) is not False
                    and getattr(args, 'check_bundle', None) is None
                    and not hasattr(args, 'region_preset')
                )
                try:
                    await scan(db, config, workers=workers, **scan_selection,
                               probe=probe, on_progress=report_progress, screen=reputation_check,
                               country_of=country_of, prefilter=prefilter,
                               prefilter_timeout=min(args.prefilter_timeout, args.connect_timeout),
                               deadline_s=limits.get('deadline_s'),
                               max_requests=limits.get('max_requests'),
                               max_bytes=limits.get('max_bytes'),
                               max_per_host=args.max_per_host, more_ports=more_ports,
                               min_host_interval_s=args.min_host_interval,
                               target_inflight=args.judge_concurrency,
                               expensive_probe=expensive_probe,
                               job_store=scan_workbench.jobs() if scan_workbench else None,
                               job_id=current_job_id[0] or None,
                               check_certificates=cert_allowed,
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
                from ..jobs import store as joblifecycle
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
                from ..jobs import store as jobs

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
                cli_export.print_export_summary(last_report, args.command)
                if (not code and last_report['exported'] and args.command in ('run', 'scan')
                        and not args.progress_file and not args.json):
                    project_sign.thank(args.data)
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
