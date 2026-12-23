"""Validate regional geography, browser measurements and their link manifests.

The validators accept decoded documents. They retain the source ordering and
compute digests before the report builder joins measurements by port.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

from .. import browser_check
from proxy_workbench.proxies.checks.geography import geoip
from . import qa as region_qa, projects as regional_projects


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

MAX_INPUT_BYTES = 256 * 1024
MAX_LATENCY_MS = int(browser_check.MAX_TOTAL_TIMEOUT_S * 1000)
MAX_TIMESTAMP = 4_102_444_800  # 2100-01-01T00:00:00Z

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


class RegionReportError(ValueError):
    """Input, schema, or linking error with a fixed static code and anonymous reason."""

    def __init__(self, code):
        self.code = code
        self.reason = _REASONS[code]
        super().__init__(code)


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
