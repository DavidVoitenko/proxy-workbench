"""Offline regional site-availability report across 2..20 explicitly verified countries.

Combines already-saved local ``region_qa`` / ``regional_projects`` geography
verification reports with anonymous ``browser-check/1`` DOM-readiness reports
for explicitly checked ``127.0.0.1`` Workbench group ports.

Why a linking contract is required:
    ``browser-check/1`` reports are strictly anonymous and omit port numbers,
    URLs, domains and selectors, identifying entries only by sequential
    ``slot`` (1..N). Joining ``browser-check/1`` to ``region_qa`` without an
    explicit binding would require guessing slot-to-port order and could mix
    unrelated runs or different checked pages.

    :class:`RunAdapter` and the ``region-report-link/1`` contract solve this
    without modifying ``region_qa``, ``regional_projects``, or ``browser_check``.
    Each run creates an anonymous ``run_id``, a keyed anonymous ``page_id``
    (computed via HMAC-SHA256 with an ephemeral in-memory key, never saved),
    canonical SHA-256 digests of every artifact, and explicit ``slot -> port``
    tables. Bind the live browser result before saving it. The optional
    cross-file checksum detects mismatched artifacts, not a forged bundle.

This module sends no requests. Traced browser reports can contain relative
paths. Comparisons and watch summaries replace those paths with aliases.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import statistics
import sys
import time

from . import browser_check, geoip, owned_chain, redirect_report, region_qa, regional_projects, route_policy
from .redirect_compare import trace_delta, write_new_file


SCHEMA = 'region-report/1'
LINK_SCHEMA = 'region-report-link/1'

MIN_COUNTRIES = 2
MAX_COUNTRIES = 20
MAX_PORTS = browser_check.MAX_PORTS  # 50

DEFAULT_SLOW_MS = 3000
MIN_SLOW_MS = 100
MAX_SLOW_MS = 60_000

DEFAULT_MAX_AGE = regional_projects.DEFAULT_MAX_AGE  # 3600
MIN_MAX_AGE = regional_projects.MIN_MAX_AGE  # 60
MAX_MAX_AGE = regional_projects.MAX_MAX_AGE  # 86400

DEFAULT_MAX_GAP = 1800
MIN_MAX_GAP = 60
MAX_MAX_GAP = 86_400

MAX_CLOCK_SKEW_S = 60
MAX_INPUT_BYTES = 256 * 1024
MAX_LATENCY_MS = int(browser_check.MAX_TOTAL_TIMEOUT_S * 1000)
MAX_TIMESTAMP = 4_102_444_800  # 2100-01-01T00:00:00Z

EXIT_OK = 0
EXIT_PROBLEMS = 1
EXIT_INPUT = 2

VERDICTS = (
    'open',
    'slow',
    'marker_failed',
    'unavailable',
    'country_unverified',
    'indeterminate',
)
MARKER_FAILED_CODES = frozenset({
    'dom_timeout',
    'dom_check_failed',
    'invalid_selector',
    'ownership_unverified',
})

_RUN_ID_RE = re.compile(r'^run_[0-9a-f]{16,64}$')
_PAGE_ID_RE = re.compile(r'^page_[0-9a-f]{16,64}$')
_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')
_TUNNEL_REASON_RE = re.compile(r'^tunnel_[1-5][0-9]{2}$')
_ECHO_STATUS_REASON_RE = re.compile(r'^echo_status_[1-5][0-9]{2}$')
_REGION_QA_FIXED_REASONS = frozenset({
    'ok',
    'echo_required',
    'echo_not_https',
    'echo_invalid',
    'geoip_missing',
    'port_not_in_group_ports',
    'group_country_differs',
    'port_closed',
    'group_unavailable',
    'budget_exhausted',
    'echo_blocked',
    'echo_timeout',
    'echo_tls_failed',
    'echo_failed',
    'echo_body_invalid',
    'echo_ip_not_public',
    'country_unknown',
    'country_mismatch',
    'invalid_samples',
    'invalid_timeout',
    'invalid_profile',
    'host_not_loopback',
    'invalid_entry',
    'duplicate_entry',
})

_BROWSER_CONFIG_KEYS = frozenset({
    'ports',
    'channel',
    'ready_state',
    'ready_text_required',
    'owner_meta_required',
    'timeout_s',
    'total_timeout_s',
    'max_requests',
    'delay_ms',
    'tls_verified',
    'isolated_context_per_port',
})
_BROWSER_TOTALS_KEYS = frozenset({
    'requested',
    'attempted',
    'passed',
    'failed',
    'skipped',
    'http_ok',
    'dom_ready',
    'network_errors',
    'timeouts',
    'refused',
})
_BROWSER_RESULT_KEYS = frozenset({
    'slot',
    'status',
    'code',
    'reason',
    'http',
    'dom',
    'latency_ms',
    'network_error',
    'timed_out',
    'blocked',
})
_BROWSER_HTTP_KEYS = frozenset({'reached', 'ok', 'status', 'latency_ms'})
_BROWSER_DOM_KEYS = frozenset({'checked', 'ready', 'latency_ms'})
_BROWSER_BLOCKED_KEYS = frozenset({
    'third_party',
    'iframe',
    'method',
    'download',
    'redirect',
    'websocket',
    'request_limit',
})

_REASONS = {
    'invalid_arguments': 'Invalid command-line arguments.',
    'invalid_saved_report': 'Invalid or inconsistent saved region-report/1 measurement.',
    'incompatible_reports': 'Use distinct linked runs in time order with the same viewport and slow threshold.',
    'different_pages': 'Page IDs differ. Use one schedule for owned chains. For single-origin runs, independently check the target before --confirm-same-page.',
    'invalid_slow_ms': f'Slow latency threshold must be {MIN_SLOW_MS}..{MAX_SLOW_MS} ms.',
    'invalid_max_age': f'Max artifact age must be {MIN_MAX_AGE}..{MAX_MAX_AGE} seconds.',
    'invalid_max_gap': f'Max time gap between checks must be {MIN_MAX_GAP}..{MAX_MAX_GAP} seconds.',
    'invalid_now': 'Reference timestamp must be a non-negative integer.',
    'invalid_page_spec': 'Page specification is invalid or incomplete.',
    'input_missing': 'An input artifact file is missing or not a regular file.',
    'input_symlink': 'Input symlink paths are refused.',
    'input_too_large': f'Input artifact exceeds {MAX_INPUT_BYTES} bytes.',
    'input_invalid_json': 'Input artifact is not valid strict UTF-8 JSON.',
    'invalid_output': 'Output path must be a new regular file in an existing directory.',
    'output_exists': 'Output file already exists; choose a new path.',
    'output_write_failed': 'Failed to write output file.',
    'geo_source_required': 'Provide --region-qa and/or --regional-projects.',
    'invalid_region_qa': 'region_qa report schema or contents are invalid.',
    'region_qa_error': 'region_qa report recorded a configuration error.',
    'invalid_regional_projects': 'regional_projects artifact schema or contents are invalid.',
    'regional_projects_error': 'regional_projects artifact recorded a configuration error.',
    'geo_sources_conflict': 'region_qa and regional_projects artifacts disagree.',
    'invalid_browser_check': 'browser-check/1 report schema or contents are invalid.',
    'invalid_link': 'region-report-link/1 manifest schema or contents are invalid.',
    'link_required': 'A region-report-link/1 manifest (--link) is required whenever --browser-check is supplied.',
    'run_id_mismatch': 'Link manifests belong to different run_id values.',
    'page_id_mismatch': 'Artifacts or link manifests belong to different page_id values.',
    'conflicting_link_binding': 'Link manifests bind conflicting geography artifacts.',
    'duplicate_browser_check': 'Duplicate browser-check/1 digest in link manifests or inputs.',
    'duplicate_browser_port': 'A port appears in multiple browser-check/1 batches for the same run.',
    'missing_bound_artifact': 'A geography artifact referenced by --link was not supplied.',
    'missing_bound_browser_check': 'A browser-check/1 report referenced by --link was not supplied.',
    'region_qa_digest_mismatch': 'Supplied --region-qa does not match the digest or ports bound in --link.',
    'regional_projects_digest_mismatch': 'Supplied --regional-projects does not match the digest or ports bound in --link.',
    'browser_check_digest_mismatch': 'Supplied --browser-check reports do not match the digests bound in --link.',
    'slot_mapping_mismatch': 'Browser-check slot count or ordering does not match the link slot mapping.',
    'browser_port_not_in_geo_source': 'A port in the link slot mapping does not exist in the geography source.',
    'artifact_from_future': 'An artifact timestamp is too far ahead of the reference clock.',
    'too_few_countries': f'Provide at least {MIN_COUNTRIES} distinct expected countries.',
    'too_many_countries': f'At most {MAX_COUNTRIES} distinct expected countries are allowed.',
    'too_many_ports': f'At most {MAX_PORTS} ports are allowed.',
}

_VERDICT_DESCRIPTIONS = {
    'ok': 'Country verified and page DOM marker satisfied within latency threshold.',
    'slow_latency': 'Country verified and page DOM marker satisfied, but latency reached or exceeded threshold.',
    'browser_result_missing': 'Country verified, but no linked browser-check result covers this port.',
    'browser_check_skipped': 'Browser check skipped this port before completion.',
    'browser_tls_unverified': 'Browser check did not enforce TLS verification.',
    'browser_context_not_isolated': 'Browser check did not use isolated contexts per port.',
    'browser_latency_missing': 'Browser check succeeded without reporting total latency.',
    'browser_ignored_unverified_country': 'Browser check result was discarded because exit country was not verified.',
    'region_qa_stale': 'region_qa artifact is older than the allowed max age.',
    'regional_projects_stale': 'regional_projects artifact is older than the allowed max age.',
    'browser_check_stale': 'browser-check/1 artifact is older than the allowed max age.',
    'link_stale': 'region-report-link/1 manifest is older than the allowed max age.',
    'run_time_gap_exceeded': 'Time gap between geography verification and browser check exceeds max gap.',
    'geo_sources_time_gap_exceeded': 'Time gap between region_qa and regional_projects exceeds max gap.',
    'mixed_port_verdicts': 'Ports assigned to the same country produced conflicting verdicts.',
}


class RegionReportError(ValueError):
    """Input, schema, or linking error with a fixed static code and anonymous reason."""

    def __init__(self, code):
        self.code = code
        self.reason = _REASONS[code]
        super().__init__(code)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RegionReportError('invalid_arguments')


def _is_int(value, low=None, high=None):
    if type(value) is not int:
        return False
    if low is not None and value < low:
        return False
    if high is not None and value > high:
        return False
    return True


def _is_finite_number(value, low=None, high=None):
    if type(value) not in (int, float) or (type(value) is float and not math.isfinite(value)):
        return False
    if low is not None and value < low:
        return False
    if high is not None and value > high:
        return False
    return True


def _is_country(value):
    return isinstance(value, str) and bool(geoip.COUNTRY_CODE.fullmatch(value)) and value != 'ZZ'


def _is_region_qa_reason(value):
    if not isinstance(value, str):
        return False
    return (
        value in _REGION_QA_FIXED_REASONS
        or bool(_TUNNEL_REASON_RE.fullmatch(value))
        or bool(_ECHO_STATUS_REASON_RE.fullmatch(value))
    )


def _has_control(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _check_timestamp(value, code):
    if not _is_int(value, 0, MAX_TIMESTAMP):
        raise RegionReportError(code)
    return value


def canonical_digest(doc):
    """Deterministic SHA-256 hex digest of a JSON-compatible object."""
    try:
        encoded = json.dumps(
            doc,
            sort_keys=True,
            separators=(',', ':'),
            ensure_ascii=False,
            allow_nan=False,
        ).encode('utf-8')
    except (TypeError, ValueError):
        raise RegionReportError('input_invalid_json') from None
    return hashlib.sha256(encoded).hexdigest()


def _reject_json_constant(token):
    raise ValueError(f'invalid JSON constant: {token}')


def _load_json_file(path_value, *, invalid_code='input_invalid_json'):
    if not isinstance(path_value, (str, Path)):
        raise RegionReportError('input_missing')
    text = str(path_value)
    if not text.strip() or _has_control(text) or '://' in text or text.replace('\\', '/').startswith('//'):
        raise RegionReportError('input_missing')
    try:
        path = Path(text).expanduser()
        lstat = os.lstat(path)
    except (OSError, RuntimeError, ValueError):
        raise RegionReportError('input_missing') from None
    if stat.S_ISLNK(lstat.st_mode):
        raise RegionReportError('input_symlink')
    if not stat.S_ISREG(lstat.st_mode):
        raise RegionReportError('input_missing')
    if lstat.st_size > MAX_INPUT_BYTES:
        raise RegionReportError('input_too_large')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise RegionReportError('input_missing') from None
    try:
        fstat = os.fstat(fd)
        if not stat.S_ISREG(fstat.st_mode):
            raise RegionReportError('input_missing')
        if fstat.st_size > MAX_INPUT_BYTES:
            raise RegionReportError('input_too_large')
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
    except RegionReportError:
        raise
    except OSError:
        raise RegionReportError('input_missing') from None
    if len(raw) > MAX_INPUT_BYTES:
        raise RegionReportError('input_too_large')
    try:
        doc = json.loads(
            raw.decode('utf-8'),
            object_pairs_hook=route_policy.unique_fields,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise RegionReportError(invalid_code) from None
    if not isinstance(doc, dict):
        raise RegionReportError(invalid_code)
    return doc


def _validate_output_path(value):
    if (
        not isinstance(value, (str, Path))
        or not str(value).strip()
        or _has_control(str(value))
        or '://' in str(value)
        or str(value).replace('\\', '/').startswith('//')
    ):
        raise RegionReportError('invalid_output')
    path = Path(value)
    if path.is_symlink() or path.is_dir() or not path.parent.is_dir():
        raise RegionReportError('invalid_output')
    if path.exists():
        raise RegionReportError('output_exists')
    return path


# --------------------------------------------------------------------------- upstream validators

def validate_region_qa(doc):
    """Strictly validate a ``region_qa.report()`` JSON document."""
    if not isinstance(doc, dict):
        raise RegionReportError('invalid_region_qa')
    keys = set(doc)
    required = {'schema', 'generated_at', 'totals', 'countries'}
    if not required.issubset(keys) or keys - (required | {'attribution', 'error'}):
        raise RegionReportError('invalid_region_qa')
    if doc['schema'] != region_qa.SCHEMA or type(doc['schema']) is not int:
        raise RegionReportError('invalid_region_qa')
    if 'attribution' in doc and not isinstance(doc['attribution'], str):
        raise RegionReportError('invalid_region_qa')
    if doc.get('error') is not None:
        if not isinstance(doc['error'], str) or not doc['error']:
            raise RegionReportError('invalid_region_qa')
        raise RegionReportError('region_qa_error')
    generated_at = _check_timestamp(doc['generated_at'], 'invalid_region_qa')

    countries = doc['countries']
    if not isinstance(countries, list) or not 1 <= len(countries) <= MAX_PORTS:
        raise RegionReportError('invalid_region_qa')

    rows = []
    seen_names = set()
    seen_ports = set()
    verified_count = 0
    for item in countries:
        if not isinstance(item, dict) or set(item) != {
            'name', 'port', 'expected_country', 'observed_country', 'status', 'reason', 'samples'
        }:
            raise RegionReportError('invalid_region_qa')
        name = item['name']
        port = item['port']
        expected = item['expected_country']
        observed = item['observed_country']
        status = item['status']
        reason = item['reason']
        samples = item['samples']

        if not isinstance(name, str) or not region_qa._NAME.fullmatch(name):
            raise RegionReportError('invalid_region_qa')
        if not _is_int(port, 1, 65535):
            raise RegionReportError('invalid_region_qa')
        if not _is_country(expected):
            raise RegionReportError('invalid_region_qa')
        if observed is not None and not _is_country(observed):
            raise RegionReportError('invalid_region_qa')
        if status not in (region_qa.VERIFIED, region_qa.UNVERIFIED):
            raise RegionReportError('invalid_region_qa')
        if not _is_region_qa_reason(reason):
            raise RegionReportError('invalid_region_qa')
        if not _is_int(samples, 0, region_qa.MAX_SAMPLES):
            raise RegionReportError('invalid_region_qa')
        if name in seen_names or port in seen_ports:
            raise RegionReportError('invalid_region_qa')
        seen_names.add(name)
        seen_ports.add(port)

        if status == region_qa.VERIFIED:
            if reason != 'ok' or observed != expected or samples < 1:
                raise RegionReportError('invalid_region_qa')
            verified_count += 1
        else:
            if reason == 'ok':
                raise RegionReportError('invalid_region_qa')
            if reason == 'country_mismatch' and (observed is None or observed == expected):
                raise RegionReportError('invalid_region_qa')

        rows.append({
            'name': name,
            'port': port,
            'expected_country': expected,
            'observed_country': observed,
            'status': status,
            'reason': reason,
            'samples': samples,
        })

    totals = doc['totals']
    if not isinstance(totals, dict) or set(totals) != {'ports', 'verified', 'unverified'}:
        raise RegionReportError('invalid_region_qa')
    if (
        not _is_int(totals['ports'], 1, MAX_PORTS)
        or not _is_int(totals['verified'], 0, MAX_PORTS)
        or not _is_int(totals['unverified'], 0, MAX_PORTS)
    ):
        raise RegionReportError('invalid_region_qa')
    if totals['ports'] != len(rows) or totals['verified'] != verified_count or totals['unverified'] != len(rows) - verified_count:
        raise RegionReportError('invalid_region_qa')

    return {
        'generated_at': generated_at,
        'rows': tuple(rows),
        'ports': tuple(row['port'] for row in rows),
        'digest': canonical_digest(doc),
    }


def validate_regional_projects(doc):
    """Strictly validate a ``regional_projects.build()`` JSON artifact."""
    if not isinstance(doc, dict) or set(doc) != {
        'schema', 'kind', 'generated_at', 'max_age_seconds', 'strict', 'error', 'projects', 'skipped'
    }:
        raise RegionReportError('invalid_regional_projects')
    if doc['schema'] != regional_projects.SCHEMA or type(doc['schema']) is not int:
        raise RegionReportError('invalid_regional_projects')
    if doc['kind'] != regional_projects.KIND:
        raise RegionReportError('invalid_regional_projects')
    generated_at = _check_timestamp(doc['generated_at'], 'invalid_regional_projects')
    max_age_seconds = doc['max_age_seconds']
    if not _is_int(max_age_seconds, MIN_MAX_AGE, MAX_MAX_AGE):
        raise RegionReportError('invalid_regional_projects')
    if type(doc['strict']) is not bool:
        raise RegionReportError('invalid_regional_projects')
    if doc['error'] is not None:
        if not isinstance(doc['error'], str) or not doc['error']:
            raise RegionReportError('invalid_regional_projects')
        raise RegionReportError('regional_projects_error')

    raw_projects = doc['projects']
    raw_skipped = doc['skipped']
    if not isinstance(raw_projects, list) or not isinstance(raw_skipped, list):
        raise RegionReportError('invalid_regional_projects')
    total_entries = len(raw_projects) + len(raw_skipped)
    if not 1 <= total_entries <= MAX_PORTS:
        raise RegionReportError('invalid_regional_projects')

    seen_names = set()
    seen_ports = set()
    projects = []
    for item in raw_projects:
        if not isinstance(item, dict) or set(item) != {'name', 'country', 'port'}:
            raise RegionReportError('invalid_regional_projects')
        name, country, port = item['name'], item['country'], item['port']
        if not isinstance(name, str) or not region_qa._NAME.fullmatch(name):
            raise RegionReportError('invalid_regional_projects')
        if not _is_country(country):
            raise RegionReportError('invalid_regional_projects')
        if not _is_int(port, 1, 65535):
            raise RegionReportError('invalid_regional_projects')
        if name in seen_names or port in seen_ports:
            raise RegionReportError('invalid_regional_projects')
        seen_names.add(name)
        seen_ports.add(port)
        projects.append({'name': name, 'country': country, 'port': port})

    skipped = []
    for item in raw_skipped:
        if not isinstance(item, dict) or set(item) != {'name', 'country', 'reason'}:
            raise RegionReportError('invalid_regional_projects')
        name, country, reason = item['name'], item['country'], item['reason']
        if not isinstance(name, str) or not region_qa._NAME.fullmatch(name):
            raise RegionReportError('invalid_regional_projects')
        if not _is_country(country):
            raise RegionReportError('invalid_regional_projects')
        if not _is_region_qa_reason(reason) or reason == 'ok':
            raise RegionReportError('invalid_regional_projects')
        if name in seen_names:
            raise RegionReportError('invalid_regional_projects')
        seen_names.add(name)
        skipped.append({'name': name, 'country': country, 'reason': reason})

    return {
        'generated_at': generated_at,
        'max_age_seconds': max_age_seconds,
        'strict': doc['strict'],
        'projects': tuple(projects),
        'skipped': tuple(skipped),
        'verified_ports': tuple(item['port'] for item in projects),
        'digest': canonical_digest(doc),
    }


def validate_browser_check(doc):
    """Strictly validate a ``browser-check/1`` JSON report."""
    if not isinstance(doc, dict) or set(doc) - {'measurement_id'} != {
        'schema', 'checked_at', 'config', 'stopped_early', 'stop_code', 'stop_reason', 'totals', 'results'
    }:
        raise RegionReportError('invalid_browser_check')
    if 'measurement_id' in doc and (
        not isinstance(doc['measurement_id'], str) or not _SHA256_RE.fullmatch(doc['measurement_id'])
    ):
        raise RegionReportError('invalid_browser_check')
    if doc['schema'] != browser_check.SCHEMA:
        raise RegionReportError('invalid_browser_check')
    checked_at = _check_timestamp(doc['checked_at'], 'invalid_browser_check')

    config = doc['config']
    if (not isinstance(config, dict) or set(config) - {'viewport'} != _BROWSER_CONFIG_KEYS
            or config.get('viewport', 'desktop') not in browser_check.VIEWPORTS):
        raise RegionReportError('invalid_browser_check')
    if not _is_int(config['ports'], browser_check.MIN_PORTS, MAX_PORTS):
        raise RegionReportError('invalid_browser_check')
    if config['channel'] not in browser_check.CHANNELS:
        raise RegionReportError('invalid_browser_check')
    if config['ready_state'] not in browser_check.READY_STATES:
        raise RegionReportError('invalid_browser_check')
    for flag_key in ('ready_text_required', 'owner_meta_required', 'tls_verified', 'isolated_context_per_port'):
        if type(config[flag_key]) is not bool:
            raise RegionReportError('invalid_browser_check')
    if not _is_finite_number(config['timeout_s'], browser_check.MIN_TIMEOUT_S, browser_check.MAX_TIMEOUT_S):
        raise RegionReportError('invalid_browser_check')
    if not _is_finite_number(
        config['total_timeout_s'], browser_check.MIN_TOTAL_TIMEOUT_S, browser_check.MAX_TOTAL_TIMEOUT_S
    ):
        raise RegionReportError('invalid_browser_check')
    if not _is_int(config['max_requests'], browser_check.MIN_MAX_REQUESTS, browser_check.MAX_MAX_REQUESTS):
        raise RegionReportError('invalid_browser_check')
    if not _is_int(config['delay_ms'], browser_check.MIN_DELAY_MS, browser_check.MAX_DELAY_MS):
        raise RegionReportError('invalid_browser_check')

    stopped_early = doc['stopped_early']
    stop_code = doc['stop_code']
    stop_reason = doc['stop_reason']
    if type(stopped_early) is not bool:
        raise RegionReportError('invalid_browser_check')
    if stopped_early:
        if (
            not isinstance(stop_code, str)
            or stop_code not in browser_check._REASONS
            or stop_reason != browser_check._REASONS[stop_code]
        ):
            raise RegionReportError('invalid_browser_check')
    else:
        if stop_code is not None or stop_reason is not None:
            raise RegionReportError('invalid_browser_check')

    results = doc['results']
    if not isinstance(results, list) or len(results) != config['ports']:
        raise RegionReportError('invalid_browser_check')

    counts = {
        'requested': len(results),
        'attempted': 0,
        'passed': 0,
        'failed': 0,
        'skipped': 0,
        'http_ok': 0,
        'dom_ready': 0,
        'network_errors': 0,
        'timeouts': 0,
        'refused': 0,
    }
    normalized_results = []
    fields = _BROWSER_RESULT_KEYS
    if results and isinstance(results[0], dict) and 'redirects' in results[0]:
        fields = fields | {'redirects'}
        if 'chain_start' in results[0]:
            fields = fields | {'chain_start'}
            if not config['tls_verified'] or not config['isolated_context_per_port']:
                raise RegionReportError('invalid_browser_check')
    for expected_slot, row in enumerate(results, 1):
        if (not isinstance(row, dict) or set(row) != fields
                or 'chain_start' in row and (type(row['chain_start']) is not str
                                            or row['chain_start'] != results[0]['chain_start'])
                or 'redirects' in row and (not browser_check.valid_redirect_trace(
                                               row['redirects'], chain_start=row.get('chain_start'))
                                           or row.get('status') == 'skipped' and row['redirects'])):
            raise RegionReportError('invalid_browser_check')
        if row['slot'] != expected_slot or type(row['slot']) is not int:
            raise RegionReportError('invalid_browser_check')
        status = row['status']
        code = row['code']
        if status not in ('ok', 'failed', 'refused', 'skipped'):
            raise RegionReportError('invalid_browser_check')
        if not isinstance(code, str) or code not in browser_check._REASONS:
            raise RegionReportError('invalid_browser_check')
        if row['reason'] != browser_check._REASONS[code]:
            raise RegionReportError('invalid_browser_check')

        http_info = row['http']
        if not isinstance(http_info, dict) or set(http_info) != _BROWSER_HTTP_KEYS:
            raise RegionReportError('invalid_browser_check')
        if type(http_info['reached']) is not bool or type(http_info['ok']) is not bool:
            raise RegionReportError('invalid_browser_check')
        if http_info['status'] is not None and not _is_int(http_info['status'], 100, 599):
            raise RegionReportError('invalid_browser_check')
        if http_info['latency_ms'] is not None and not _is_int(http_info['latency_ms'], 0, MAX_LATENCY_MS):
            raise RegionReportError('invalid_browser_check')

        dom_info = row['dom']
        if not isinstance(dom_info, dict) or set(dom_info) != _BROWSER_DOM_KEYS:
            raise RegionReportError('invalid_browser_check')
        if type(dom_info['checked']) is not bool or type(dom_info['ready']) is not bool:
            raise RegionReportError('invalid_browser_check')
        if dom_info['latency_ms'] is not None and not _is_int(dom_info['latency_ms'], 0, MAX_LATENCY_MS):
            raise RegionReportError('invalid_browser_check')

        if row['latency_ms'] is not None and not _is_int(row['latency_ms'], 0, MAX_LATENCY_MS):
            raise RegionReportError('invalid_browser_check')
        if type(row['network_error']) is not bool or type(row['timed_out']) is not bool:
            raise RegionReportError('invalid_browser_check')

        blocked = row['blocked']
        if not isinstance(blocked, dict) or set(blocked) != _BROWSER_BLOCKED_KEYS:
            raise RegionReportError('invalid_browser_check')
        if not all(_is_int(val, 0) for val in blocked.values()):
            raise RegionReportError('invalid_browser_check')

        if status == 'ok' and (
            code != 'ok' or not http_info['reached'] or not http_info['ok']
            or http_info['status'] is None or not 200 <= http_info['status'] < 300
            or http_info['status'] in (204, 205) or not dom_info['checked'] or not dom_info['ready']
            or dom_info['latency_ms'] is None or http_info['latency_ms'] is None
            or row['network_error'] or row['timed_out']
        ):
            raise RegionReportError('invalid_browser_check')
        if status != 'ok' and (code == 'ok' or dom_info['ready']):
            raise RegionReportError('invalid_browser_check')

        if status != 'skipped':
            counts['attempted'] += 1
        if status == 'ok':
            counts['passed'] += 1
        elif status == 'skipped':
            counts['skipped'] += 1
        else:
            counts['failed'] += 1
        if status == 'refused':
            counts['refused'] += 1
        if http_info['ok']:
            counts['http_ok'] += 1
        if dom_info['ready']:
            counts['dom_ready'] += 1
        if row['network_error']:
            counts['network_errors'] += 1
        if row['timed_out']:
            counts['timeouts'] += 1
        normalized_results.append(row)

    # A refusal or ownership failure must not be followed by a reported success.
    stops = {'service_refused', 'rate_limited', 'ownership_unverified', 'invalid_selector',
             'proxy_auth_required', 'tunnel_failed'}
    first_stop = next((i for i, row in enumerate(results)
                       if row['code'] in stops or row['status'] in ('refused', 'skipped')), None)
    if (stopped_early != (first_stop is not None)
            or first_stop is not None and (
                stop_code != results[first_stop]['code']
                or any(row['status'] != 'skipped' for row in results[first_stop + 1:]))):
        raise RegionReportError('invalid_browser_check')
    totals = doc['totals']
    if not isinstance(totals, dict) or set(totals) != _BROWSER_TOTALS_KEYS:
        raise RegionReportError('invalid_browser_check')
    if not all(_is_int(val, 0, MAX_PORTS) for val in totals.values()):
        raise RegionReportError('invalid_browser_check')
    if totals != counts:
        raise RegionReportError('invalid_browser_check')

    return {
        'checked_at': checked_at,
        'measurement_id': doc.get('measurement_id'),
        'raw_digest': canonical_digest({k: v for k, v in doc.items() if k != 'measurement_id'}),
        'config': dict(config),
        'stopped_early': stopped_early,
        'stop_code': stop_code,
        'totals': dict(totals),
        'results': tuple(normalized_results),
        'digest': canonical_digest(doc),
    }


def _validate_port_list(ports, *, allow_empty=False, error_code='invalid_link'):
    if not isinstance(ports, list) or len(ports) > MAX_PORTS or (not allow_empty and not ports):
        raise RegionReportError(error_code)
    seen = set()
    out = []
    for port in ports:
        if not _is_int(port, 1, 65535) or port in seen:
            raise RegionReportError(error_code)
        seen.add(port)
        out.append(port)
    return tuple(out)


def validate_link(doc):
    """Strictly validate a ``region-report-link/1`` manifest."""
    if not isinstance(doc, dict):
        raise RegionReportError('invalid_link')
    keys = set(doc)
    required = {'schema', 'run_id', 'created_at', 'max_age_seconds'}
    optional = {'page_id', 'region_qa', 'regional_projects', 'browser_checks'}
    if not required.issubset(keys) or keys - (required | optional):
        raise RegionReportError('invalid_link')
    if doc['schema'] != LINK_SCHEMA:
        raise RegionReportError('invalid_link')
    run_id = doc['run_id']
    if not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
        raise RegionReportError('invalid_link')
    created_at = _check_timestamp(doc['created_at'], 'invalid_link')
    max_age_seconds = doc['max_age_seconds']
    if not _is_int(max_age_seconds, MIN_MAX_AGE, MAX_MAX_AGE):
        raise RegionReportError('invalid_link')

    page_id = doc.get('page_id')
    if page_id is not None and (not isinstance(page_id, str) or not _PAGE_ID_RE.fullmatch(page_id)):
        raise RegionReportError('invalid_link')

    rq_binding = None
    if 'region_qa' in doc and doc['region_qa'] is not None:
        rq = doc['region_qa']
        if not isinstance(rq, dict) or set(rq) != {'sha256', 'ports'}:
            raise RegionReportError('invalid_link')
        if not isinstance(rq['sha256'], str) or not _SHA256_RE.fullmatch(rq['sha256']):
            raise RegionReportError('invalid_link')
        rq_ports = _validate_port_list(rq['ports'], allow_empty=False, error_code='invalid_link')
        rq_binding = {'sha256': rq['sha256'], 'ports': rq_ports}

    rp_binding = None
    if 'regional_projects' in doc and doc['regional_projects'] is not None:
        rp = doc['regional_projects']
        if not isinstance(rp, dict) or set(rp) != {'sha256', 'verified_ports'}:
            raise RegionReportError('invalid_link')
        if not isinstance(rp['sha256'], str) or not _SHA256_RE.fullmatch(rp['sha256']):
            raise RegionReportError('invalid_link')
        rp_ports = _validate_port_list(rp['verified_ports'], allow_empty=True, error_code='invalid_link')
        rp_binding = {'sha256': rp['sha256'], 'verified_ports': rp_ports}

    bc_bindings = []
    if 'browser_checks' in doc and doc['browser_checks'] is not None:
        bcs = doc['browser_checks']
        if not isinstance(bcs, list) or not 1 <= len(bcs) <= MAX_PORTS:
            raise RegionReportError('invalid_link')
        seen_digests = set()
        seen_ports = set()
        for entry in bcs:
            if not isinstance(entry, dict) or set(entry) - {'binding_sha256'} != {'sha256', 'page_id', 'slots'}:
                raise RegionReportError('invalid_link')
            binding = entry.get('binding_sha256')
            if 'binding_sha256' in entry and (not isinstance(binding, str) or not _SHA256_RE.fullmatch(binding)):
                raise RegionReportError('invalid_link')
            digest = entry['sha256']
            entry_page_id = entry['page_id']
            slots = entry['slots']
            if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
                raise RegionReportError('invalid_link')
            if digest in seen_digests:
                raise RegionReportError('duplicate_browser_check')
            seen_digests.add(digest)
            if not isinstance(entry_page_id, str) or not _PAGE_ID_RE.fullmatch(entry_page_id):
                raise RegionReportError('invalid_link')
            if page_id is None:
                page_id = entry_page_id
            elif entry_page_id != page_id:
                raise RegionReportError('page_id_mismatch')
            if not isinstance(slots, list) or not 1 <= len(slots) <= MAX_PORTS:
                raise RegionReportError('invalid_link')
            slot_ports = []
            for expected_slot, mapping in enumerate(slots, 1):
                if not isinstance(mapping, dict) or set(mapping) != {'slot', 'port'}:
                    raise RegionReportError('invalid_link')
                if mapping['slot'] != expected_slot or type(mapping['slot']) is not int:
                    raise RegionReportError('invalid_link')
                port = mapping['port']
                if not _is_int(port, 1, 65535):
                    raise RegionReportError('invalid_link')
                if port in seen_ports:
                    raise RegionReportError('duplicate_browser_port')
                seen_ports.add(port)
                slot_ports.append(port)
            bc_bindings.append({
                'sha256': digest,
                'binding_sha256': binding,
                'page_id': entry_page_id,
                'ports': tuple(slot_ports),
            })

    if rq_binding is None and rp_binding is None and not bc_bindings:
        raise RegionReportError('invalid_link')

    return {
        'run_id': run_id,
        'created_at': created_at,
        'max_age_seconds': max_age_seconds,
        'page_id': page_id,
        'region_qa': rq_binding,
        'regional_projects': rp_binding,
        'browser_checks': tuple(bc_bindings),
    }


# --------------------------------------------------------------------------- anonymous per-run linking adapter

def generate_run_id():
    """Return a fresh anonymous per-run identifier (``run_<32 hex>``)."""
    return f'run_{secrets.token_hex(16)}'


def compute_page_id(
    *,
    url,
    domain,
    ready_selector,
    ready_text=None,
    ready_state='visible',
    owner_meta=None,
    viewport='desktop',
    chain=None,
    key=None,
    _allow_test_http_invalid=False,
):
    """Compute a keyed anonymous page identifier without exposing URL, domain or markers.

    ``key`` defaults to fresh per-process random bytes so ``page_id`` acts as
    an opaque same-page token within one run/adapter without leaking a
    dictionary-attackable hash across external artifacts.
    """
    try:
        norm_domain = browser_check.normalize_domain(domain)
        norm_url, _origin = browser_check.parse_target_url(
            url, norm_domain, _allow_test_http_invalid=_allow_test_http_invalid
        )
        selector, text, state = browser_check.validate_ready_spec(ready_selector, ready_text, ready_state)
        meta = browser_check.validate_ownership(norm_domain, norm_domain, owner_meta)
    except browser_check.BrowserCheckError:
        raise RegionReportError('invalid_page_spec') from None

    if viewport not in browser_check.VIEWPORTS:
        raise RegionReportError('invalid_page_spec')
    if chain is not None and (not isinstance(chain, owned_chain.OwnedChain)
                              or not owned_chain.confirmed(chain, norm_url, chain.echo, chain.confirmations())):
        raise RegionReportError('invalid_page_spec')
    if key is None:
        key_bytes = secrets.token_bytes(32)
    elif isinstance(key, (bytes, bytearray)) and len(key) >= 16:
        key_bytes = bytes(key)
    else:
        raise RegionReportError('invalid_page_spec')

    payload = json.dumps(
        {
            'url': norm_url,
            **({'owned_chain': chain} if chain else {}),
            **({'viewport': viewport} if viewport != 'desktop' else {}),
            'domain': norm_domain,
            'ready_selector': selector,
            'ready_text': text,
            'ready_state': state,
            'owner_meta_hash': (
                hashlib.sha256(meta.encode('utf-8')).hexdigest() if meta is not None else None
            ),
        },
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False,
    ).encode('utf-8')
    digest = hmac.new(key_bytes, payload, hashlib.sha256).hexdigest()[:24]
    return f'page_{digest}'


def write_link(path, doc):
    """Validate and atomically write a new ``region-report-link/1`` file (``0600``)."""
    validate_link(doc)
    output_path = _validate_output_path(path)
    payload = json.dumps(doc, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n'
    try:
        write_new_file(output_path, payload)
    except FileExistsError:
        raise RegionReportError('output_exists') from None
    except OSError:
        raise RegionReportError('output_write_failed') from None
    return output_path


def _binding_digest(run_id, page_id, digest, ports, region, projects, capture):
    """Cross-check a private slot table against the exact captured documents."""
    return canonical_digest({
        'schema': LINK_SCHEMA, 'run_id': run_id, 'page_id': page_id,
        'browser': digest, 'ordered_ports': list(ports), 'capture': capture,
        'region': region and region['sha256'], 'projects': projects and projects['sha256'],
    })


@dataclass(frozen=True)
class _BrowserBatchBinding:
    sha256: str
    page_id: str
    ports: tuple[int, ...]
    binding_sha256: str | None

    def as_dict(self):
        return {
            'sha256': self.sha256,
            'page_id': self.page_id,
            **({'binding_sha256': self.binding_sha256} if self.binding_sha256 else {}),
            'slots': [{'slot': idx, 'port': port} for idx, port in enumerate(self.ports, 1)],
        }


class RunAdapter:
    """In-memory per-run adapter producing ``region-report-link/1`` manifests.

    Binds ``region_qa``, ``regional_projects``, and one or more
    ``browser-check/1`` batches under one anonymous ``run_id`` and one keyed
    ``page_id`` without modifying the upstream modules or calling the network.
    """

    def __init__(self, run_id=None, *, page_key=None, max_age_seconds=DEFAULT_MAX_AGE, now=None):
        if run_id is None:
            run_id = generate_run_id()
        elif not isinstance(run_id, str) or not _RUN_ID_RE.fullmatch(run_id):
            raise RegionReportError('invalid_link')
        if not _is_int(max_age_seconds, MIN_MAX_AGE, MAX_MAX_AGE):
            raise RegionReportError('invalid_max_age')
        if page_key is None:
            page_key = secrets.token_bytes(32)
        elif not isinstance(page_key, (bytes, bytearray)) or len(page_key) < 16:
            raise RegionReportError('invalid_page_spec')
        if now is not None and not _is_int(now, 0, MAX_TIMESTAMP):
            raise RegionReportError('invalid_now')

        self.run_id = run_id
        self._page_key = bytes(page_key)
        self.max_age_seconds = max_age_seconds
        self._default_now = now
        self._page_id = None
        self._region_qa = None
        self._regional_projects = None
        self._browser_checks = []
        self._seen_browser_digests = set()
        self._seen_browser_ports = set()

    def _timestamp(self, now):
        value = int(time.time()) if now is None and self._default_now is None else (
            self._default_now if now is None else now
        )
        return _check_timestamp(value, 'invalid_now')

    def _register_page_id(self, page_id):
        if not isinstance(page_id, str) or not _PAGE_ID_RE.fullmatch(page_id):
            raise RegionReportError('invalid_page_spec')
        if self._page_id is None:
            self._page_id = page_id
        elif self._page_id != page_id:
            raise RegionReportError('page_id_mismatch')
        return self._page_id

    def page_id_for(
        self,
        *,
        url,
        domain,
        ready_selector,
        ready_text=None,
        ready_state='visible',
        owner_meta=None,
        viewport='desktop',
        chain=None,
        _allow_test_http_invalid=False,
    ):
        """Derive and pin the anonymous ``page_id`` for this run."""
        pid = compute_page_id(
            url=url,
            domain=domain,
            ready_selector=ready_selector,
            ready_text=ready_text,
            ready_state=ready_state,
            owner_meta=owner_meta,
            key=self._page_key,
            viewport=viewport,
            chain=chain,
            _allow_test_http_invalid=_allow_test_http_invalid,
        )
        return self._register_page_id(pid)

    def page_id_from_config(self, config: browser_check.CheckedConfig):
        """Derive and pin the anonymous ``page_id`` from a ``browser_check.CheckedConfig``."""
        if not isinstance(config, browser_check.CheckedConfig):
            raise RegionReportError('invalid_page_spec')
        return self.page_id_for(
            url=config.target_url,
            domain=config.domain,
            ready_selector=config.ready_selector,
            ready_text=config.ready_text,
            ready_state=config.ready_state,
            owner_meta=config.owner_meta,
            viewport=config.viewport,
            chain=config.chain,
            _allow_test_http_invalid=config.allow_http_invalid,
        )

    def bind_region_qa(self, doc, *, now=None):
        """Bind a validated ``region_qa.report()`` dict and return a stage link manifest."""
        parsed = validate_region_qa(doc)
        binding = {'sha256': parsed['digest'], 'ports': list(parsed['ports'])}
        if self._region_qa is not None and self._region_qa != binding:
            raise RegionReportError('conflicting_link_binding')
        self._region_qa = binding
        return {
            'schema': LINK_SCHEMA,
            'run_id': self.run_id,
            'created_at': self._timestamp(now),
            'max_age_seconds': self.max_age_seconds,
            'region_qa': {'sha256': binding['sha256'], 'ports': list(binding['ports'])},
        }

    def bind_region_qa_results(self, results, *, now=None):
        """Build a ``region_qa.report()`` from ``RegionResult`` items and bind it."""
        qa_doc = region_qa.report(results, now=self._timestamp(now))
        return qa_doc, self.bind_region_qa(qa_doc, now=qa_doc['generated_at'])

    def bind_regional_projects(self, doc, *, now=None):
        """Bind a validated ``regional_projects.build()`` dict and return a stage link manifest."""
        parsed = validate_regional_projects(doc)
        binding = {'sha256': parsed['digest'], 'verified_ports': list(parsed['verified_ports'])}
        if self._regional_projects is not None and self._regional_projects != binding:
            raise RegionReportError('conflicting_link_binding')
        self._regional_projects = binding
        return {
            'schema': LINK_SCHEMA,
            'run_id': self.run_id,
            'created_at': self._timestamp(now),
            'max_age_seconds': self.max_age_seconds,
            'regional_projects': {
                'sha256': binding['sha256'],
                'verified_ports': list(binding['verified_ports']),
            },
        }

    def bind_browser_check(self, doc, *, ports, page_id, now=None):
        """Record a declared mapping only. Detached claims cannot establish availability."""
        return self._bind_browser(doc, ports, page_id, now)

    def _bind_browser(self, doc, ports, page_id, now, capture=None):
        parsed = validate_browser_check(doc)
        if isinstance(ports, (str, bytes)):
            raise RegionReportError('slot_mapping_mismatch')
        port_list = list(ports)
        if len(port_list) != len(parsed['results']):
            raise RegionReportError('slot_mapping_mismatch')
        seen_batch = set()
        for port in port_list:
            if not _is_int(port, 1, 65535) or port in seen_batch:
                raise RegionReportError('slot_mapping_mismatch')
            seen_batch.add(port)
        pid = self._register_page_id(page_id)
        # Commit in both directions. Editing just the private link cannot
        # reassign a slot, even if its own checksums are recalculated.
        if capture:
            measurement_id = _binding_digest(self.run_id, pid, parsed['raw_digest'], port_list,
                                             self._region_qa, self._regional_projects, capture)
            digest = canonical_digest(dict(doc, measurement_id=measurement_id))
        else:
            digest = parsed['digest']
        if digest in self._seen_browser_digests:
            raise RegionReportError('duplicate_browser_check')
        if any(port in self._seen_browser_ports for port in port_list):
            raise RegionReportError('duplicate_browser_port')
        if len(self._seen_browser_ports) + len(port_list) > MAX_PORTS:
            raise RegionReportError('too_many_ports')
        timestamp = self._timestamp(now)
        if capture:
            doc['measurement_id'] = measurement_id
        self._seen_browser_digests.add(digest)
        self._seen_browser_ports.update(port_list)
        batch = _BrowserBatchBinding(digest, pid, tuple(port_list), capture)
        self._browser_checks.append(batch)
        return {
            'schema': LINK_SCHEMA,
            'run_id': self.run_id,
            'created_at': timestamp,
            'max_age_seconds': self.max_age_seconds,
            'page_id': pid,
            'browser_checks': [batch.as_dict()],
        }

    def bind_browser_config(self, doc, config: browser_check.CheckedConfig, *, now=None):
        """Bind geography first, then the live run() object, then save the files.

        A verified binding adds only an opaque measurement_id to doc. Reading
        unbound JSON and supplying a config after the fact is not evidence.
        """
        capture = None
        if type(doc) is getattr(browser_check, '_MeasuredReport', None):
            try:
                capture = doc.measurement_id_for(config)
            except (TypeError, ValueError, OverflowError, RecursionError):
                raise RegionReportError('invalid_browser_check') from None
            if not capture:
                raise RegionReportError('slot_mapping_mismatch')
        pid = self.page_id_from_config(config)
        if self._region_qa is None and self._regional_projects is None:
            capture = None
        return self._bind_browser(doc, config.ports, pid, now, capture)

    def link_manifest(self, *, now=None):
        """Return the combined ``region-report-link/1`` manifest for all bound stages."""
        if self._region_qa is None and self._regional_projects is None and not self._browser_checks:
            raise RegionReportError('invalid_link')
        manifest = {
            'schema': LINK_SCHEMA,
            'run_id': self.run_id,
            'created_at': self._timestamp(now),
            'max_age_seconds': self.max_age_seconds,
        }
        if self._page_id is not None:
            manifest['page_id'] = self._page_id
        if self._region_qa is not None:
            manifest['region_qa'] = {
                'sha256': self._region_qa['sha256'],
                'ports': list(self._region_qa['ports']),
            }
        if self._regional_projects is not None:
            manifest['regional_projects'] = {
                'sha256': self._regional_projects['sha256'],
                'verified_ports': list(self._regional_projects['verified_ports']),
            }
        if self._browser_checks:
            manifest['browser_checks'] = [batch.as_dict() for batch in self._browser_checks]
        validate_link(manifest)
        return manifest


def merge_links(links):
    """Validate and merge one or more ``region-report-link/1`` manifests of the same run."""
    if not links:
        raise RegionReportError('invalid_link')
    parsed_links = [validate_link(link) for link in links]
    run_id = parsed_links[0]['run_id']
    page_id = None
    rq_binding = None
    rp_binding = None
    bc_bindings = []
    seen_bc_digests = set()
    seen_bc_ports = set()
    created_times = []
    max_ages = []

    for link in parsed_links:
        if link['run_id'] != run_id:
            raise RegionReportError('run_id_mismatch')
        if link['page_id'] is not None:
            if page_id is None:
                page_id = link['page_id']
            elif link['page_id'] != page_id:
                raise RegionReportError('page_id_mismatch')
        if link['region_qa'] is not None:
            if rq_binding is None:
                rq_binding = link['region_qa']
            elif rq_binding != link['region_qa']:
                raise RegionReportError('conflicting_link_binding')
        if link['regional_projects'] is not None:
            if rp_binding is None:
                rp_binding = link['regional_projects']
            elif rp_binding != link['regional_projects']:
                raise RegionReportError('conflicting_link_binding')
        for batch in link['browser_checks']:
            if batch['sha256'] in seen_bc_digests:
                raise RegionReportError('duplicate_browser_check')
            if any(port in seen_bc_ports for port in batch['ports']):
                raise RegionReportError('duplicate_browser_port')
            seen_bc_digests.add(batch['sha256'])
            seen_bc_ports.update(batch['ports'])
            bc_bindings.append(batch)
        created_times.append(link['created_at'])
        max_ages.append(link['max_age_seconds'])

    if len(seen_bc_ports) > MAX_PORTS:
        raise RegionReportError('too_many_ports')

    return {
        'run_id': run_id,
        'page_id': page_id,
        'created_at_min': min(created_times),
        'created_at_max': max(created_times),
        'max_age_seconds': min(max_ages),
        'region_qa': rq_binding,
        'regional_projects': rp_binding,
        'browser_checks': tuple(bc_bindings),
    }


# --------------------------------------------------------------------------- core join & report

def _build_geo_entries(rq_parsed, rp_parsed):
    """Cross-check and merge ``region_qa`` and ``regional_projects`` without guessing."""
    if rq_parsed is not None and rp_parsed is not None:
        rq_verified = [
            (row['name'], row['expected_country'], row['port'])
            for row in rq_parsed['rows']
            if row['status'] == region_qa.VERIFIED
        ]
        rp_verified = [
            (row['name'], row['country'], row['port'])
            for row in rp_parsed['projects']
        ]
        rq_unverified = [
            (row['name'], row['expected_country'], row['reason'])
            for row in rq_parsed['rows']
            if row['status'] == region_qa.UNVERIFIED
        ]
        rp_unverified = [
            (row['name'], row['country'], row['reason'])
            for row in rp_parsed['skipped']
        ]
        if rq_verified != rp_verified or rq_unverified != rp_unverified:
            raise RegionReportError('geo_sources_conflict')

    entries = []
    if rq_parsed is not None:
        for row in rq_parsed['rows']:
            entries.append({
                'name': row['name'],
                'port': row['port'],
                'expected_country': row['expected_country'],
                'observed_country': row['observed_country'],
                'status': row['status'],
                'reason': row['reason'],
                'samples': row['samples'],
            })
        geo_timestamps = [rq_parsed['generated_at']]
        if rp_parsed is not None:
            geo_timestamps.append(rp_parsed['generated_at'])
    else:
        for row in rp_parsed['projects']:
            entries.append({
                'name': row['name'],
                'port': row['port'],
                'expected_country': row['country'],
                'observed_country': row['country'],
                'status': region_qa.VERIFIED,
                'reason': 'ok',
                'samples': None,
            })
        for row in rp_parsed['skipped']:
            entries.append({
                'name': row['name'],
                'port': None,
                'expected_country': row['country'],
                'observed_country': None,
                'status': region_qa.UNVERIFIED,
                'reason': row['reason'],
                'samples': None,
            })
        geo_timestamps = [rp_parsed['generated_at']]

    if len(entries) > MAX_PORTS:
        raise RegionReportError('too_many_ports')
    countries = tuple(dict.fromkeys(item['expected_country'] for item in entries))
    if len(countries) < MIN_COUNTRIES:
        raise RegionReportError('too_few_countries')
    if len(countries) > MAX_COUNTRIES:
        raise RegionReportError('too_many_countries')
    return tuple(entries), countries, geo_timestamps


def _resolve_linked_artifacts(rq_parsed, rp_parsed, bc_parsed_list, link_docs):
    """Require explicit ``region-report-link/1`` binding whenever browser checks exist."""
    if bc_parsed_list and not link_docs:
        raise RegionReportError('link_required')
    if not link_docs:
        return None, {}

    merged = merge_links(link_docs)
    if merged['region_qa'] is not None:
        if rq_parsed is None:
            raise RegionReportError('missing_bound_artifact')
        if (
            rq_parsed['digest'] != merged['region_qa']['sha256']
            or rq_parsed['ports'] != merged['region_qa']['ports']
        ):
            raise RegionReportError('region_qa_digest_mismatch')
    elif rq_parsed is not None and merged['browser_checks']:
        # A link manifest connecting browser checks must bind the geography source too.
        raise RegionReportError('region_qa_digest_mismatch')

    if merged['regional_projects'] is not None:
        if rp_parsed is None:
            raise RegionReportError('missing_bound_artifact')
        if (
            rp_parsed['digest'] != merged['regional_projects']['sha256']
            or rp_parsed['verified_ports'] != merged['regional_projects']['verified_ports']
        ):
            raise RegionReportError('regional_projects_digest_mismatch')
    elif rp_parsed is not None and merged['browser_checks']:
        raise RegionReportError('regional_projects_digest_mismatch')

    bc_by_digest = {}
    for bc in bc_parsed_list:
        if bc['digest'] in bc_by_digest:
            raise RegionReportError('duplicate_browser_check')
        bc_by_digest[bc['digest']] = bc

    bound_digests = {batch['sha256'] for batch in merged['browser_checks']}
    if set(bc_by_digest) != bound_digests:
        if set(bc_by_digest) - bound_digests:
            raise RegionReportError('browser_check_digest_mismatch')
        raise RegionReportError('missing_bound_browser_check')

    port_to_browser = {}
    for batch in merged['browser_checks']:
        bc = bc_by_digest[batch['sha256']]
        if len(bc['results']) != len(batch['ports']):
            raise RegionReportError('slot_mapping_mismatch')
        binding = batch['binding_sha256']
        bc['linked_measurement'] = False
        if binding:
            expected = _binding_digest(merged['run_id'], batch['page_id'], bc['raw_digest'], batch['ports'],
                                       merged['region_qa'], merged['regional_projects'], binding)
            if bc['measurement_id'] != expected:
                raise RegionReportError('slot_mapping_mismatch')
            bc['linked_measurement'] = True
        for slot_row, port in zip(bc['results'], batch['ports']):
            port_to_browser[port] = (bc, slot_row)

    return merged, port_to_browser


def _evaluate_freshness(rq_parsed, rp_parsed, bc_parsed_list, merged_link, geo_timestamps, *,
                        max_age_seconds, max_gap_seconds, now_ts):
    age_limits = [max_age_seconds]
    if rp_parsed is not None:
        age_limits.append(rp_parsed['max_age_seconds'])
    if merged_link is not None:
        age_limits.append(merged_link['max_age_seconds'])
    effective_max_age = min(age_limits)
    effective_max_gap = min(max_gap_seconds, effective_max_age)

    timestamps = []
    if rq_parsed is not None:
        timestamps.append(rq_parsed['generated_at'])
    if rp_parsed is not None:
        timestamps.append(rp_parsed['generated_at'])
    for bc in bc_parsed_list:
        timestamps.append(bc['checked_at'])
    if merged_link is not None:
        timestamps.append(merged_link['created_at_max'])
    for ts in timestamps:
        if ts > now_ts + MAX_CLOCK_SKEW_S:
            raise RegionReportError('artifact_from_future')

    issues = []
    global_issues = []

    rq_age = max(0, now_ts - rq_parsed['generated_at']) if rq_parsed is not None else None
    if rq_age is not None and rq_age > effective_max_age:
        issues.append('region_qa_stale')
        global_issues.append('region_qa_stale')

    rp_age = max(0, now_ts - rp_parsed['generated_at']) if rp_parsed is not None else None
    if rp_age is not None and rp_age > effective_max_age:
        issues.append('regional_projects_stale')
        global_issues.append('regional_projects_stale')

    if rq_parsed is not None and rp_parsed is not None:
        geo_gap = abs(rq_parsed['generated_at'] - rp_parsed['generated_at'])
        if geo_gap > effective_max_gap:
            issues.append('geo_sources_time_gap_exceeded')
            global_issues.append('geo_sources_time_gap_exceeded')
    else:
        geo_gap = None

    link_age = max(0, now_ts - merged_link['created_at_min']) if merged_link is not None else None
    if link_age is not None and link_age > effective_max_age:
        issues.append('link_stale')
        global_issues.append('link_stale')

    batch_freshness = {}
    bc_ages = []
    bc_gaps = []
    for bc in bc_parsed_list:
        age = max(0, now_ts - bc['checked_at'])
        gap = max(abs(bc['checked_at'] - geo_ts) for geo_ts in geo_timestamps)
        bc_ages.append(age)
        bc_gaps.append(gap)
        b_issues = []
        if age > effective_max_age:
            b_issues.append('browser_check_stale')
            if 'browser_check_stale' not in issues:
                issues.append('browser_check_stale')
        if gap > effective_max_gap:
            b_issues.append('run_time_gap_exceeded')
            if 'run_time_gap_exceeded' not in issues:
                issues.append('run_time_gap_exceeded')
        batch_freshness[bc['digest']] = tuple(b_issues)

    return {
        'checked_at': now_ts,
        'effective_max_age_seconds': effective_max_age,
        'effective_max_gap_seconds': effective_max_gap,
        'fresh': not issues,
        'issues': tuple(issues),
        'region_qa_age_seconds': rq_age,
        'regional_projects_age_seconds': rp_age,
        'geo_sources_gap_seconds': geo_gap,
        'link_age_seconds': link_age,
        'browser_check_max_age_seconds': max(bc_ages) if bc_ages else None,
        'browser_check_max_gap_seconds': max(bc_gaps) if bc_gaps else None,
    }, tuple(global_issues), batch_freshness


def _chain_final(start, hops, code, status, http_status):
    """Distinguish a stopped instruction from a failed visit to its destination."""
    if status == 'skipped':
        return None
    last = hops[-1] if hops else None
    stopped = last and (last['next_page'] is None or code in ('request_limit', 'redirect_limit'))
    page, path = owned_chain.START, start
    if last:
        page = last['page'] if stopped else last['next_page']
        path = last['path'] if stopped else last['location']
    return dict(page=page, path=path, http_status=http_status, code=code,
                break_step=None if code == 'ok' else len(hops) if stopped else len(hops) + 1)


def _public_browser_row(bc, slot_row):
    chain = {}
    if 'chain_start' in slot_row:
        chain['chain_start'] = slot_row['chain_start']
        chain['chain_final'] = _chain_final(
            slot_row['chain_start'], slot_row['redirects'], slot_row['code'],
            slot_row['status'], slot_row['http']['status'])
    return {
        **chain,
        **({'redirects': slot_row['redirects']} if 'redirects' in slot_row else {}),
        'slot': slot_row['slot'],
        'status': slot_row['status'],
        'code': slot_row['code'],
        'http_reached': slot_row['http']['reached'],
        'http_ok': slot_row['http']['ok'],
        'http_status': slot_row['http']['status'],
        'http_latency_ms': slot_row['http']['latency_ms'],
        'dom_checked': slot_row['dom']['checked'],
        'dom_ready': slot_row['dom']['ready'],
        'dom_latency_ms': slot_row['dom']['latency_ms'],
        'latency_ms': slot_row['latency_ms'],
        'network_error': slot_row['network_error'],
        'timed_out': slot_row['timed_out'],
        'tls_verified': bc['config']['tls_verified'],
        'isolated_context': bc['config']['isolated_context_per_port'],
    }


def _classify_port(entry, port_to_browser, global_issues, batch_freshness, slow_ms):
    geo_info = {
        'status': entry['status'],
        'reason': entry['reason'],
        'observed_country': entry['observed_country'],
        'samples': entry['samples'],
    }
    bound = port_to_browser.get(entry['port']) if entry['port'] is not None else None
    unbound = bound is not None and not bound[0]['linked_measurement']
    if unbound:
        # A claimed port association cannot even supply per-country HTTP metadata.
        missing = ['browser_binding_unverified']
        if not bound[0]['config']['tls_verified']:
            missing.append('browser_tls_unverified')
        bound = None
    browser_info = _public_browser_row(bound[0], bound[1]) if bound is not None else None

    if global_issues:
        reasons = list(global_issues)
        if entry['status'] != region_qa.VERIFIED and entry['reason'] not in reasons:
            reasons.append(entry['reason'])
        elif bound is not None and bound[1]['code'] != 'ok' and bound[1]['code'] not in reasons:
            reasons.append(bound[1]['code'])
        return {
            'name': entry['name'],
            'country': entry['expected_country'],
            'port': entry['port'],
            'verdict': 'indeterminate',
            'reasons': reasons,
            'latency_ms': None,
            'geo': geo_info,
            'browser': browser_info,
        }

    if entry['status'] != region_qa.VERIFIED:
        reasons = [entry['reason']]
        if bound is not None:
            reasons.append('browser_ignored_unverified_country')
        return {
            'name': entry['name'],
            'country': entry['expected_country'],
            'port': entry['port'],
            'verdict': 'country_unverified',
            'reasons': reasons,
            'latency_ms': None,
            'geo': geo_info,
            'browser': browser_info,
        }

    if bound is None:
        return {
            'name': entry['name'],
            'country': entry['expected_country'],
            'port': entry['port'],
            'verdict': 'indeterminate',
            'reasons': missing if unbound else ['browser_result_missing'],
            'latency_ms': None,
            'geo': geo_info,
            'browser': None,
        }

    bc, slot_row = bound
    b_issues = batch_freshness.get(bc['digest'], ())
    if b_issues:
        reasons = list(b_issues)
        if slot_row['code'] != 'ok':
            reasons.append(slot_row['code'])
        return {
            'name': entry['name'],
            'country': entry['expected_country'],
            'port': entry['port'],
            'verdict': 'indeterminate',
            'reasons': reasons,
            'latency_ms': None,
            'geo': geo_info,
            'browser': browser_info,
        }

    if not bc['config']['tls_verified']:
        return {
            'name': entry['name'],
            'country': entry['expected_country'],
            'port': entry['port'],
            'verdict': 'indeterminate',
            'reasons': ['browser_tls_unverified'],
            'latency_ms': None,
            'geo': geo_info,
            'browser': browser_info,
        }
    if not bc['config']['isolated_context_per_port']:
        return {
            'name': entry['name'],
            'country': entry['expected_country'],
            'port': entry['port'],
            'verdict': 'indeterminate',
            'reasons': ['browser_context_not_isolated'],
            'latency_ms': None,
            'geo': geo_info,
            'browser': browser_info,
        }

    slot_status = slot_row['status']
    slot_code = slot_row['code']
    latency_ms = slot_row['latency_ms']

    if slot_status == 'skipped':
        verdict = 'indeterminate'
        reasons = ['browser_check_skipped']
        if slot_code not in reasons:
            reasons.append(slot_code)
        usable_latency = None
    elif slot_status == 'ok':
        if latency_ms is None:
            verdict = 'indeterminate'
            reasons = ['browser_latency_missing']
            usable_latency = None
        elif latency_ms >= slow_ms:
            verdict = 'slow'
            reasons = ['slow_latency']
            usable_latency = latency_ms
        else:
            verdict = 'open'
            reasons = ['ok']
            usable_latency = latency_ms
    elif slot_status == 'failed' and slot_code in MARKER_FAILED_CODES:
        verdict = 'marker_failed'
        reasons = [slot_code]
        usable_latency = latency_ms
    else:
        verdict = 'unavailable'
        reasons = [slot_code]
        usable_latency = latency_ms

    return {
        'name': entry['name'],
        'country': entry['expected_country'],
        'port': entry['port'],
        'verdict': verdict,
        'reasons': reasons,
        'latency_ms': usable_latency,
        'geo': geo_info,
        'browser': browser_info,
    }


def _aggregate_countries(country_order, port_rows):
    grouped = {code: [] for code in country_order}
    for row in port_rows:
        grouped[row['country']].append(row)

    countries = []
    for code in country_order:
        rows = grouped[code]
        verdicts = {row['verdict'] for row in rows}
        reasons = []
        for row in rows:
            for reason in row['reasons']:
                if reason not in reasons:
                    reasons.append(reason)

        if len(verdicts) == 1:
            verdict = next(iter(verdicts))
        elif verdicts == {'open', 'slow'}:
            verdict = 'slow'
        else:
            verdict = 'indeterminate'
            if 'mixed_port_verdicts' not in reasons:
                reasons.append('mixed_port_verdicts')

        if verdict in ('open', 'slow') and all(row['latency_ms'] is not None for row in rows):
            latency_ms = max(row['latency_ms'] for row in rows)
        else:
            latency_ms = None

        http_statuses = sorted({
            row['browser']['http_status']
            for row in rows
            if row['browser'] is not None and row['browser']['http_status'] is not None
        })
        countries.append({
            'country': code,
            'verdict': verdict,
            'reasons': reasons,
            'latency_ms': latency_ms,
            'http_statuses': http_statuses,
            'ports': len(rows),
            'verified_ports': sum(1 for row in rows if row['geo']['status'] == region_qa.VERIFIED),
            'open_ports': sum(1 for row in rows if row['verdict'] == 'open'),
            'slow_ports': sum(1 for row in rows if row['verdict'] == 'slow'),
            'port_names': [row['name'] for row in rows],
        })
    return countries


def build_report(
    *,
    region_qa_doc=None,
    regional_projects_doc=None,
    browser_check_docs=(),
    link_docs=(),
    slow_ms=DEFAULT_SLOW_MS,
    max_age_seconds=DEFAULT_MAX_AGE,
    max_gap_seconds=DEFAULT_MAX_GAP,
    now=None,
):
    """Join validated local reports without guessing and classify 2..20 countries."""
    if region_qa_doc is None and regional_projects_doc is None:
        raise RegionReportError('geo_source_required')
    if not _is_int(slow_ms, MIN_SLOW_MS, MAX_SLOW_MS):
        raise RegionReportError('invalid_slow_ms')
    if not _is_int(max_age_seconds, MIN_MAX_AGE, MAX_MAX_AGE):
        raise RegionReportError('invalid_max_age')
    if not _is_int(max_gap_seconds, MIN_MAX_GAP, MAX_MAX_GAP):
        raise RegionReportError('invalid_max_gap')

    now_ts = int(time.time()) if now is None else now
    if not _is_int(now_ts, 0, MAX_TIMESTAMP):
        raise RegionReportError('invalid_now')

    rq_parsed = validate_region_qa(region_qa_doc) if region_qa_doc is not None else None
    rp_parsed = validate_regional_projects(regional_projects_doc) if regional_projects_doc is not None else None
    bc_parsed_list = [validate_browser_check(doc) for doc in browser_check_docs]

    merged_link, port_to_browser = _resolve_linked_artifacts(
        rq_parsed, rp_parsed, bc_parsed_list, list(link_docs)
    )
    entries, country_order, geo_timestamps = _build_geo_entries(rq_parsed, rp_parsed)

    known_ports = {entry['port'] for entry in entries if entry['port'] is not None}
    for port in port_to_browser:
        if port not in known_ports:
            raise RegionReportError('browser_port_not_in_geo_source')

    freshness, global_issues, batch_freshness = _evaluate_freshness(
        rq_parsed,
        rp_parsed,
        bc_parsed_list,
        merged_link,
        geo_timestamps,
        max_age_seconds=max_age_seconds,
        max_gap_seconds=max_gap_seconds,
        now_ts=now_ts,
    )

    port_rows = [
        _classify_port(entry, port_to_browser, global_issues, batch_freshness, slow_ms)
        for entry in entries
    ]
    # Operator labels can themselves be hosts, addresses or credential references.
    # Local port numbers and labels belong only in the private source/manifest.
    positions = {}
    for row in port_rows:
        country = row['country']
        positions[country] = positions.get(country, 0) + 1
        suffix = 'main' if positions[country] == 1 else str(positions[country])
        row['name'] = country.lower() + '-' + suffix
        row.pop('port')
    viewports = {doc['config'].get('viewport', 'desktop') for doc in bc_parsed_list}
    if len(viewports) > 1:
        raise RegionReportError('invalid_browser_check')
    country_rows = _aggregate_countries(country_order, port_rows)

    totals = {
        'countries': len(country_rows),
        'ports': len(port_rows),
    }
    for verdict in VERDICTS:
        totals[verdict] = sum(1 for row in country_rows if row['verdict'] == verdict)

    opened = [row for row in country_rows if row['verdict'] in ('open', 'slow') and row['latency_ms'] is not None]
    if opened:
        fastest = min(opened, key=lambda row: (row['latency_ms'], row['country']))
        slowest = max(opened, key=lambda row: (row['latency_ms'], row['country']))
        fastest_country, fastest_ms = fastest['country'], fastest['latency_ms']
        slowest_country, slowest_ms = slowest['country'], slowest['latency_ms']
        median_ms = int(round(statistics.median(row['latency_ms'] for row in opened)))
    else:
        fastest_country = fastest_ms = slowest_country = slowest_ms = median_ms = None

    by_verdict = {
        verdict: [row['country'] for row in country_rows if row['verdict'] == verdict]
        for verdict in VERDICTS
    }
    stop_codes = sorted({bc['stop_code'] for bc in bc_parsed_list if bc['stopped_early'] and bc['stop_code']})

    return {
        'schema': SCHEMA,
        'generated_at': now_ts,
        'run_id': merged_link['run_id'] if merged_link is not None else None,
        'page_id': merged_link['page_id'] if merged_link is not None else None,
        'thresholds': {
            'slow_ms': slow_ms,
            'max_age_seconds': freshness['effective_max_age_seconds'],
            'max_gap_seconds': freshness['effective_max_gap_seconds'],
        },
        'sources': {
            'region_qa': rq_parsed is not None,
            'regional_projects': rp_parsed is not None,
            'browser_checks': len(bc_parsed_list),
            **({'viewport': next(iter(viewports))} if viewports and viewports != {'desktop'} else {}),
            'linked': merged_link is not None and all(b['linked_measurement'] for b in bc_parsed_list),
            'stopped_early': any(bc['stopped_early'] for bc in bc_parsed_list),
            'stop_codes': stop_codes,
        },
        'freshness': {
            'fresh': freshness['fresh'],
            'issues': list(freshness['issues']),
            'region_qa_age_seconds': freshness['region_qa_age_seconds'],
            'regional_projects_age_seconds': freshness['regional_projects_age_seconds'],
            'geo_sources_gap_seconds': freshness['geo_sources_gap_seconds'],
            'link_age_seconds': freshness['link_age_seconds'],
            'browser_check_max_age_seconds': freshness['browser_check_max_age_seconds'],
            'browser_check_max_gap_seconds': freshness['browser_check_max_gap_seconds'],
        },
        'totals': totals,
        'comparison': {
            'fastest_ok_country': fastest_country,
            'fastest_ok_ms': fastest_ms,
            'slowest_ok_country': slowest_country,
            'slowest_ok_ms': slowest_ms,
            'median_ok_ms': median_ms,
            'by_verdict': by_verdict,
        },
        'countries': country_rows,
        'ports': port_rows,
    }


def has_problems(report):
    """True unless all countries are ``open``, fresh, and no browser run stopped early."""
    if not report['freshness']['fresh'] or report['sources']['stopped_early']:
        return True
    totals = report['totals']
    return totals['open'] != totals['countries']


def render_text(report):
    """Render an anonymous human-readable country comparison."""
    totals = report['totals']
    comp = report['comparison']
    fresh = report['freshness']
    lines = [
        (
            f"region-report: {totals['countries']} countries ({totals['ports']} ports) | "
            f"open {totals['open']} slow {totals['slow']} marker_failed {totals['marker_failed']} "
            f"unavailable {totals['unavailable']} country_unverified {totals['country_unverified']} "
            f"indeterminate {totals['indeterminate']}"
        )
    ]
    run_bits = []
    if report['run_id']:
        run_bits.append(f"run={report['run_id']}")
    if report['page_id']:
        run_bits.append(f"page={report['page_id']}")
    run_bits.append(f"slow_ms={report['thresholds']['slow_ms']}")
    run_bits.append('fresh=yes' if fresh['fresh'] else f"fresh=no ({','.join(fresh['issues'])})")
    lines.append('meta: ' + ' '.join(run_bits))

    if comp['fastest_ok_country'] is not None:
        lines.append(
            f"latency (opened): fastest {comp['fastest_ok_country']} {comp['fastest_ok_ms']}ms, "
            f"median {comp['median_ok_ms']}ms, slowest {comp['slowest_ok_country']} {comp['slowest_ok_ms']}ms"
        )
    else:
        lines.append('latency (opened): none')

    verdict_groups = [
        f"{verdict}={','.join(codes)}"
        for verdict, codes in comp['by_verdict'].items()
        if codes
    ]
    if verdict_groups:
        lines.append('groups: ' + ' | '.join(verdict_groups))

    lines.append('')
    lines.append('COUNTRY  LABEL             VERDICT             GEO             HTTP  DOM      LATENCY  REASONS')
    for row in report['ports']:
        geo_obs = row['geo']['observed_country'] or '-'
        geo_col = f"{row['geo']['status']}({geo_obs})"
        browser = row['browser']
        if browser is None:
            http_col = '-'
            dom_col = '-'
        else:
            http_col = str(browser['http_status']) if browser['http_status'] is not None else ('err' if browser['network_error'] else '-')
            if browser['dom_ready']:
                dom_col = 'ready'
            elif browser['dom_checked']:
                dom_col = 'fail'
            else:
                dom_col = '-'
        lat_col = f"{row['latency_ms']}ms" if row['latency_ms'] is not None else '-'
        reasons_col = ','.join(row['reasons'])
        lines.append(
            f"{row['country']:<7}  {row['name']:<16}  {row['verdict']:<18}  "
            f"{geo_col:<14}  {http_col:<4}  {dom_col:<7}  {lat_col:<7}  {reasons_col}"
        )
    return '\n'.join(lines) + '\n'


# --------------------------------------------------------------------------- saved redirect comparisons

def _saved_countries(doc):
    """Validate the evidence used for comparison. Never display imported labels or reasons."""
    def require(condition):
        if not condition:
            raise RegionReportError('invalid_saved_report')

    require(doc['schema'] == SCHEMA and _is_int(doc['generated_at'], 0, MAX_TIMESTAMP))
    require(_RUN_ID_RE.fullmatch(doc['run_id']) and _PAGE_ID_RE.fullmatch(doc['page_id']))
    sources = doc['sources']
    require(sources['linked'] is True and type(doc['freshness']['fresh']) is bool
            and type(sources['stopped_early']) is bool
            and sources.get('viewport', 'desktop') in browser_check.VIEWPORTS)
    slow = doc['thresholds']['slow_ms']
    require(_is_int(slow, MIN_SLOW_MS, MAX_SLOW_MS))
    ports = doc['ports']
    require(type(ports) is list and MIN_COUNTRIES <= len(ports) <= MAX_PORTS)
    grouped = {}
    names = set()
    starts = set()
    for row in ports:
        country = row['country']
        require(_is_country(country) and row['verdict'] in VERDICTS)
        require(type(row['name']) is str and row['name'] not in names)
        names.add(row['name'])
        grouped.setdefault(country, []).append(row)
        geo, browser = row['geo'], row['browser']
        require(geo['status'] in (region_qa.VERIFIED, region_qa.UNVERIFIED))
        verified = geo['status'] == region_qa.VERIFIED
        require(not verified or geo['observed_country'] == country)
        require(type(row['reasons']) is list and len(row['reasons']) <= 32
                and all(type(r) is str for r in row['reasons']))
        if browser is not None:
            require(browser['status'] in ('ok', 'failed', 'refused', 'skipped')
                    and browser['code'] in browser_check._REASONS
                    and type(browser['http_reached']) is bool
                    and (browser['http_status'] is None or _is_int(browser['http_status'], 100, 599)))
            start = browser.get('chain_start')
            require(('chain_start' in browser) == ('chain_final' in browser))
            if 'chain_start' in browser:
                require(type(start) is str and 'redirects' in browser
                        and browser['tls_verified'] is True and browser['isolated_context'] is True)
            starts.add(start)
            require(len(starts) == 1)
            if 'redirects' in browser:
                hops = browser['redirects']
                require(browser_check.valid_redirect_trace(hops, chain_start=start))
                if start is not None:
                    require(browser['chain_final'] == _chain_final(
                        start, hops, browser['code'], browser['status'], browser['http_status']))
                if hops:
                    require(browser['status'] != 'skipped' and
                            (browser['status'] != 'ok' or hops[-1]['location'] is not None))
        if row['verdict'] in ('country_unverified', 'indeterminate'):
            continue
        require(verified and browser is not None and browser['status'] != 'skipped'
                and browser['tls_verified'] is True and browser['isolated_context'] is True)
        if row['verdict'] in ('open', 'slow'):
            require(browser['status'] == browser['code'] == 'ok' and browser['http_ok'] is True
                    and browser['http_reached'] is True and _is_int(browser['http_status'], 200, 299)
                    and browser['http_status'] not in (204, 205) and browser['dom_ready'] is True
                    and _is_int(row['latency_ms'], 0, MAX_LATENCY_MS)
                    and row['latency_ms'] == browser['latency_ms']
                    and (row['latency_ms'] >= slow) == (row['verdict'] == 'slow'))
        else:
            require(browser['status'] != 'ok' and browser['code'] != 'ok'
                    and (browser['code'] in MARKER_FAILED_CODES) == (row['verdict'] == 'marker_failed'))
    require(MIN_COUNTRIES <= len(grouped) <= MAX_COUNTRIES)
    countries = _aggregate_countries(grouped, ports)
    require(doc['countries'] == countries)
    totals = {'countries': len(countries), 'ports': len(ports)}
    for verdict in VERDICTS:
        codes = [row['country'] for row in countries if row['verdict'] == verdict]
        require(doc['comparison']['by_verdict'][verdict] == codes)
        totals[verdict] = len(codes)
    require(doc['totals'] == totals and all(type(v) is int for v in doc['totals'].values()))
    return grouped


def _observation(rows, aliases, fresh):
    if not rows:
        return {'issue': 'not_recorded'}
    if not fresh:
        return {'issue': 'stale_at_capture'}
    if any(row['verdict'] in ('country_unverified', 'indeterminate') for row in rows):
        return {'issue': 'unverified'}
    browsers = [row['browser'] for row in rows]
    if any('redirects' not in b for b in browsers):
        return {'issue': 'trace_missing'}
    first = browsers[0]
    if any(any(b[k] != first[k] for k in ('redirects', 'http_status', 'code')) for b in browsers[1:]):
        return {'issue': 'ambiguous'}

    def alias(path):
        if path is None:
            return None
        if path == '/[redacted]':
            return 'hidden'
        return aliases.setdefault(path, f'p{len(aliases) + 1}')

    hops = [{'status': hop['status'], 'from': alias(hop['path']), 'to': alias(hop['location'])}
            for hop in first['redirects']]
    if 'chain_start' in first:
        for item, original in zip(hops, first['redirects']):
            item.update(page=original['page'], next_page=original['next_page'])
    code = first['code']
    blocked = hops and (hops[-1]['to'] is None or code in ('redirect_limit', 'request_limit'))
    terminal = first['http_reached'] and first['http_status'] not in redirect_report.REDIRECT_STATUSES
    resource = (hops[-1]['to'] if hops else 'start') if terminal and not blocked else None
    final = dict(http_status=first['http_status'], code=code, resource=resource,
                 verdict='slow' if any(r['verdict'] == 'slow' for r in rows) else rows[0]['verdict'],
                 break_step=None if code == 'ok' else len(hops) if blocked else len(hops) + 1)
    if 'chain_start' in first:
        final['page'] = first['chain_final']['page']
    item = {'redirects': hops, 'final': final}
    if any('hidden' in hop.values() for hop in hops):
        item['issue'] = 'redacted'
    return item


def compare_reports(reports, *, confirm_same_page=False):
    """Compare consecutive saved runs by country without pairing anonymous ports by position."""
    if not 2 <= len(reports) <= 24 or type(confirm_same_page) is not bool:
        raise RegionReportError('invalid_arguments')
    try:
        groups = [_saved_countries(doc) for doc in reports]
    except (KeyError, TypeError, AttributeError, RecursionError):
        raise RegionReportError('invalid_saved_report') from None
    times = [doc['generated_at'] for doc in reports]
    viewports = {doc['sources'].get('viewport', 'desktop') for doc in reports}
    if (len({doc['run_id'] for doc in reports}) != len(reports) or times != sorted(times)
            or len(viewports) != 1 or len({doc['thresholds']['slow_ms'] for doc in reports}) != 1):
        raise RegionReportError('incompatible_reports')
    same_page = len({doc['page_id'] for doc in reports}) == 1
    # Page aliases are local to the reviewed target set. Never compare them
    # using only the operator's declaration that the starting URL matches.
    chain_modes = {'chain_start' in row['browser'] for doc in reports for row in doc['ports'] if row['browser']}
    if len(chain_modes) > 1:
        raise RegionReportError('incompatible_reports')
    if not same_page and (not confirm_same_page or True in chain_modes):
        raise RegionReportError('different_pages')
    aliases, countries = {}, []
    problems = any(has_problems(doc) for doc in reports)
    for country in sorted(set().union(*groups)):
        history = [_observation(group.get(country), aliases, doc['freshness']['fresh'])
                   for group, doc in zip(groups, reports)]
        changes = [dict(from_run=i, to_run=i + 1, **trace_delta(left, right))
                   for i, (left, right) in enumerate(zip(history, history[1:]), 1)]
        problems |= any(change['result'] != 'same' for change in changes)
        countries.append(dict(country=country, history=history, changes=changes))
    return dict(schema='region-redirect-comparison/1', generated_at=times, viewport=next(iter(viewports)),
                page_binding='linked' if same_page else 'operator_confirmed',
                countries=countries, review_required=problems)


def watch_summary(report, cycle, comparison):
    """Public progress event. Keep path aliases consistent with the adjacent comparison."""
    countries = []
    review = has_problems(report)
    if comparison is None:
        aliases = {}
        for country, rows in _saved_countries(report).items():
            observation = _observation(rows, aliases, report['freshness']['fresh'])
            review |= 'issue' in observation
            countries.append(dict(country=country, observation=observation, change=None))
    else:
        review |= comparison['review_required']
        for row in comparison['countries']:
            change = row['changes'][-1]
            countries.append(dict(country=row['country'], observation=row['history'][-1],
                                  change=change['result'], first_different_step=change.get('first_different_step')))
    return dict(schema='region-watch/1', cycle=cycle, generated_at=report['generated_at'],
                viewport=report['sources'].get('viewport', 'desktop'), countries=countries,
                review_required=review)


def _render_comparison(report):
    lines = [f"Redirect comparison  {report['viewport']}  {report['page_binding']}"]
    for row in report['countries']:
        lines.append(row['country'])
        for index, item in enumerate(row['history'], 1):
            parts = []
            for hop in item.get('redirects', []):
                source, dest = hop['from'], hop['to'] or 'blocked'
                if 'page' in hop:
                    source = f"{hop['page']} {source}"
                    if hop['next_page']:
                        dest = f"{hop['next_page']} {dest}"
                parts.append(f"{source} -{hop['status']}-> {dest}")
            if 'final' in item:
                final = item['final']
                page = f"{final['page']} " if 'page' in final else ''
                parts.append(f"final {page}{final['http_status'] or '-'} {final['code']} {final['verdict']}")
                if final['break_step']:
                    parts.append(f"break at step {final['break_step']}")
            if 'issue' in item:
                parts.append(item['issue'])
            lines.append(f"  run {index}  " + ' | '.join(parts))
        for change in row['changes']:
            fields = [f"step {step['step']} " + ', '.join(step['fields']) for step in change['steps']]
            lines.append(f"  {change['from_run']} -> {change['to_run']}  {change['result']}  " + ' | '.join(fields))
    return '\n'.join(lines) + '\n'


# --------------------------------------------------------------------------- CLI

def _parser():
    parser = _Parser(
        prog='proxy-workbench region-report',
        description=(
            'Combine saved region_qa/regional_projects reports with linked browser-check/1 '
            'reports across 2..20 countries offline without guessing.'
        ),
        allow_abbrev=False,
    )
    parser.add_argument('--compare', nargs='+', metavar='REPORT',
                        help='compare 2 to 24 saved regional redirect reports in chronological order')
    parser.add_argument('--confirm-same-page', action='store_true',
                        help='confirm independently that different page IDs refer to the same page and checks')
    parser.add_argument(
        '--region-qa',
        default=None,
        help='Path to a saved region_qa JSON report',
    )
    parser.add_argument(
        '--regional-projects',
        default=None,
        help='Path to a saved regional-projects JSON artifact',
    )
    parser.add_argument(
        '--browser-check',
        action='append',
        default=[],
        help='Path to a saved browser-check/1 JSON report (repeatable)',
    )
    parser.add_argument(
        '--link',
        action='append',
        default=[],
        help='Path to a saved region-report-link/1 manifest binding run_id, page_id and ports (repeatable)',
    )
    parser.add_argument(
        '--slow-ms',
        type=int,
        default=DEFAULT_SLOW_MS,
        help=f'Total latency threshold in ms for slow verdict ({MIN_SLOW_MS}..{MAX_SLOW_MS}, default {DEFAULT_SLOW_MS})',
    )
    parser.add_argument(
        '--max-age',
        type=int,
        default=DEFAULT_MAX_AGE,
        help=f'Max allowed artifact age in seconds ({MIN_MAX_AGE}..{MAX_MAX_AGE}, default {DEFAULT_MAX_AGE})',
    )
    parser.add_argument(
        '--max-gap',
        type=int,
        default=DEFAULT_MAX_GAP,
        help=f'Max allowed time gap between geo and browser checks in seconds ({MIN_MAX_GAP}..{MAX_MAX_GAP}, default {DEFAULT_MAX_GAP})',
    )
    parser.add_argument(
        '--format',
        choices=('json', 'text'),
        default='json',
        help='Output format: compact json (default) or human-readable text comparison',
    )
    parser.add_argument(
        '--output',
        default=None,
        help='Write output to a new local file (0600) instead of stdout',
    )
    return parser


def main(argv=None, *, now=None, stdout=None, stderr=None):
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr
    try:
        args = _parser().parse_args(argv)
        output_path = _validate_output_path(args.output) if args.output is not None else None
        if args.compare:
            if (not 2 <= len(args.compare) <= 24 or args.region_qa or args.regional_projects
                    or args.browser_check or args.link or args.slow_ms != DEFAULT_SLOW_MS
                    or args.max_age != DEFAULT_MAX_AGE or args.max_gap != DEFAULT_MAX_GAP):
                raise RegionReportError('invalid_arguments')
            report = compare_reports([_load_json_file(path) for path in args.compare],
                                     confirm_same_page=args.confirm_same_page)
            problems = report['review_required']
        else:
            if args.confirm_same_page:
                raise RegionReportError('invalid_arguments')
            region_qa_doc = (
                _load_json_file(args.region_qa, invalid_code='invalid_region_qa')
                if args.region_qa is not None else None
            )
            regional_projects_doc = (
                _load_json_file(args.regional_projects, invalid_code='invalid_regional_projects')
                if args.regional_projects is not None else None
            )
            browser_check_docs = [
                _load_json_file(path, invalid_code='invalid_browser_check')
                for path in args.browser_check
            ]
            link_docs = [
                _load_json_file(path, invalid_code='invalid_link')
                for path in args.link
            ]
            report = build_report(
                region_qa_doc=region_qa_doc,
                regional_projects_doc=regional_projects_doc,
                browser_check_docs=browser_check_docs,
                link_docs=link_docs,
                slow_ms=args.slow_ms,
                max_age_seconds=args.max_age,
                max_gap_seconds=args.max_gap,
                now=now,
            )
            problems = has_problems(report)
        if args.format == 'text':
            payload = _render_comparison(report) if args.compare else render_text(report)
        else:
            payload = json.dumps(
                report,
                sort_keys=True,
                separators=(',', ':'),
                ensure_ascii=False,
                allow_nan=False,
            ) + '\n'
        if output_path is not None:
            try:
                write_new_file(output_path, payload)
            except FileExistsError:
                raise RegionReportError('output_exists') from None
            except OSError:
                raise RegionReportError('output_write_failed') from None
        else:
            out_stream.write(payload)
        return EXIT_PROBLEMS if problems else EXIT_OK
    except RegionReportError as exc:
        err_doc = {'error': exc.code, 'reason': exc.reason}
        err_stream.write(
            json.dumps(err_doc, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n'
        )
        return EXIT_INPUT


if __name__ == '__main__':
    raise SystemExit(main())
