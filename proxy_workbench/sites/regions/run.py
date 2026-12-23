"""Check an owned HTTPS site across an explicit set of local country ports.

Without --confirm-owner, validate the plan and estimate traffic offline.
See docs/proxies/region-report.md for the plan, CLI and output formats.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import gzip
from itertools import count
import zlib
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit
import secrets
import stat
import sys
import time

from .. import browser_check
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own import owned_chain
from . import qa as region_qa, report as region_report
from proxy_workbench.base import route_policy
from proxy_workbench.base.storage.backup_guard import contains_credential
from .redirect_compare import write_new_file


PLAN_SCHEMA = 'region-run-plan/1'
PREVIEW_SCHEMA = 'region-run-preview/1'

MAX_PLAN_BYTES = 64 * 1024
MAX_CAFILE_BYTES = 1024 * 1024
MAX_COUNTRY_DB_BYTES = geoip.MAX_DOWNLOAD_BYTES
MAX_DECODED_BYTES = 256 * 1024 * 1024
MAX_COUNTRY_RANGES = 2_000_000

MIN_COUNTRIES = region_report.MIN_COUNTRIES
MAX_COUNTRIES = region_report.MAX_COUNTRIES
MAX_PORTS = region_report.MAX_PORTS

DEFAULT_SAMPLES = 1
DEFAULT_ECHO_TIMEOUT_S = 10.0
DEFAULT_BATCH_SIZE = browser_check.MAX_PORTS

EXIT_OK = region_report.EXIT_OK
EXIT_PROBLEMS = region_report.EXIT_PROBLEMS
EXIT_INPUT = region_report.EXIT_INPUT

_REQUIRED_PLAN_KEYS = frozenset({'schema', 'url', 'domain', 'echo_url', 'ready_selector', 'profile'})
_OPTIONAL_PLAN_KEYS = frozenset({'ready_text', 'ready_state', 'owner_meta', 'limits', 'owned_chain'})
_ALL_PLAN_KEYS = _REQUIRED_PLAN_KEYS | _OPTIONAL_PLAN_KEYS
_LIMIT_KEYS = frozenset({
    'samples', 'echo_timeout_s', 'timeout_s', 'total_timeout_s', 'max_requests',
    'delay_ms', 'channel', 'batch_size', 'slow_ms', 'max_age_seconds', 'max_gap_seconds',
})

_REASONS = {
    'invalid_watch': 'Use --watch NEW_DIR with --interval-minutes 15..1440, JSON and no --output.',
    'watch_confirmation': 'Confirm the exact echo hostname and your own exits with --confirm-echo-owner and --confirm-own-exits.',
    'watch_groups': 'Use --data with a fixed manual selection of your own exits for every country port.',
    'watch_changed': 'The reviewed plan, exit selection or output directory changed. Schedule stopped.',
    'invalid_arguments': 'Invalid command-line arguments.',
    'run_invalid': 'The local inputs or linked measurements could not be verified.',
    'plan_missing': 'Plan file is missing or not a regular file.',
    'plan_symlink': 'Plan symlink paths are refused.',
    'plan_too_large': f'Plan file exceeds {MAX_PLAN_BYTES} bytes.',
    'plan_invalid_json': 'Plan file is not valid strict UTF-8 JSON.',
    'invalid_plan': 'Run plan schema or contents are invalid.',
    'confirm_owner_cli_only': 'confirm_owner must be passed via --confirm-owner on the CLI, never inside the plan file.',
    'plan_contains_secret': 'Plan file appears to contain credentials, tokens, or secrets; remove them.',
    'country_db_required': 'A local DB-IP country file (--country-db) is required for verification.',
    'country_db_missing': 'Country database file is missing or not a regular file.',
    'country_db_symlink': 'Country database symlink paths are refused.',
    'country_db_too_large': 'Country database size, decoded size or range count exceeded its limit.',
    'country_db_invalid': 'Country database file is not a valid readable DB-IP CSV(.gz).',
    'country_db_empty': 'Country database contains no valid country IP ranges.',
    'invalid_cafile': 'CA certificate file is missing, symlinked, empty, or too large.',
    'invalid_data_dir': 'Proxy Workbench data folder is missing, symlinked, or not a directory.',
    'invalid_profile': 'Port profile inside the plan is invalid.',
    'invalid_entry': 'A port entry inside the plan profile is invalid.',
    'duplicate_entry': 'Duplicate port names or port numbers in the plan profile.',
    'host_not_loopback': 'Profile host must be strictly 127.0.0.1.',
    'echo_required': 'Explicit HTTPS echo_url is required in the plan.',
    'echo_not_https': 'Plan echo_url must use https://.',
    'echo_invalid': 'Plan echo_url must not contain whitespace, control characters, credentials, or fragments.',
    'invalid_samples': f'Echo samples per port must be 1..{region_qa.MAX_SAMPLES}.',
    'invalid_echo_timeout': 'Echo timeout must be > 0 and <= 120 seconds.',
    'invalid_batch_size': f'Browser batch size must be 1..{browser_check.MAX_PORTS}.',
    'invalid_limits': 'Plan limits section is invalid.',
    'too_few_countries': f'Provide at least {MIN_COUNTRIES} distinct expected countries.',
    'too_many_countries': f'At most {MAX_COUNTRIES} distinct expected countries are allowed.',
    'too_many_ports': f'At most {MAX_PORTS} ports are allowed.',
    'invalid_now': 'Reference timestamp must be a non-negative integer.',
}


class RegionRunError(ValueError):
    """Configuration, input, or execution error with a static code and anonymous reason."""

    def __init__(self, code, *, reason=None, instruction=None):
        self.code = code
        self.reason = reason or _REASONS.get(code) or region_report._REASONS.get(code) or browser_check._REASONS.get(code, _REASONS['run_invalid'])
        self.instruction = instruction
        super().__init__(code)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RegionRunError('invalid_arguments')


@dataclass(frozen=True)
class RunPlan:
    url: str
    domain: str
    echo_url: str
    ready_selector: str
    ready_text: str | None
    ready_state: str
    owner_meta: str | None
    entries: tuple[region_qa.PortEntry, ...]
    countries: tuple[str, ...]
    samples: int
    echo_timeout_s: float
    timeout_s: float
    total_timeout_s: float
    max_requests: int
    delay_ms: int
    channel: str
    batch_size: int
    slow_ms: int
    max_age_seconds: int
    max_gap_seconds: int
    chain: owned_chain.OwnedChain | None = None


def _has_control(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


def _is_int(value, low=None, high=None):
    return region_report._is_int(value, low, high)


def _is_finite_number(value, low, high):
    return (
        type(value) in (int, float)
        and (type(value) is int or math.isfinite(value))
        and low <= value <= high
    )


def _reject_json_constant(token):
    raise ValueError(f'invalid JSON constant: {token}')


def _open_regular_nofollow(path_value, *, max_bytes, missing_code, symlink_code, too_large_code):
    if not isinstance(path_value, (str, Path)):
        raise RegionRunError(missing_code)
    text = str(path_value)
    if not text.strip() or _has_control(text) or '://' in text or text.replace('\\', '/').startswith('//'):
        raise RegionRunError(missing_code)
    path = Path(text).expanduser()
    try:
        lstat = os.lstat(path)
    except OSError:
        raise RegionRunError(missing_code) from None
    if stat.S_ISLNK(lstat.st_mode):
        raise RegionRunError(symlink_code)
    if not stat.S_ISREG(lstat.st_mode):
        raise RegionRunError(missing_code)
    if lstat.st_size > max_bytes:
        raise RegionRunError(too_large_code)
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    try:
        fd = os.open(path, flags)
    except OSError:
        raise RegionRunError(missing_code) from None
    try:
        fstat = os.fstat(fd)
        if not stat.S_ISREG(fstat.st_mode) or not os.path.samestat(lstat, fstat):
            raise RegionRunError(missing_code)
        if fstat.st_size > max_bytes:
            raise RegionRunError(too_large_code)
    except RegionRunError:
        os.close(fd)
        raise
    except OSError:
        os.close(fd)
        raise RegionRunError(missing_code) from None
    return path, fd


def load_plan(path):
    """Safely load and strictly validate a ``region-run-plan/1`` JSON file."""
    _path, fd = _open_regular_nofollow(
        path,
        max_bytes=MAX_PLAN_BYTES,
        missing_code='plan_missing',
        symlink_code='plan_symlink',
        too_large_code='plan_too_large',
    )
    try:
        with os.fdopen(fd, 'rb') as stream:
            raw = stream.read(MAX_PLAN_BYTES + 1)
    except OSError:
        raise RegionRunError('plan_missing') from None
    if len(raw) > MAX_PLAN_BYTES:
        raise RegionRunError('plan_too_large')
    try:
        doc = json.loads(
            raw.decode('utf-8'),
            object_pairs_hook=route_policy.unique_fields,
            parse_constant=_reject_json_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise RegionRunError('plan_invalid_json') from None
    return parse_plan(doc)


def parse_plan(doc):
    """Strictly validate an in-memory ``region-run-plan/1`` object."""
    if not isinstance(doc, dict):
        raise RegionRunError('invalid_plan')
    if 'confirm_owner' in doc:
        raise RegionRunError('confirm_owner_cli_only')
    if contains_credential(doc):
        raise RegionRunError('plan_contains_secret')
    keys = set(doc)
    if not _REQUIRED_PLAN_KEYS.issubset(keys) or keys - _ALL_PLAN_KEYS:
        raise RegionRunError('invalid_plan')
    if doc['schema'] != PLAN_SCHEMA:
        raise RegionRunError('invalid_plan')

    try:
        entries = region_qa.parse_profile(doc['profile'])
    except region_qa.RegionQAError as exc:
        raise RegionRunError(exc.code) from None
    if len(entries) > MAX_PORTS:
        raise RegionRunError('too_many_ports')
    countries = tuple(dict.fromkeys(entry.country for entry in entries))
    if len(countries) < MIN_COUNTRIES:
        raise RegionRunError('too_few_countries')
    if len(countries) > MAX_COUNTRIES:
        raise RegionRunError('too_many_countries')

    echo_url = doc['echo_url']
    if not isinstance(echo_url, str) or any(ch.isspace() for ch in echo_url) or _has_control(echo_url):
        raise RegionRunError('echo_invalid')
    try:
        region_qa.validate_echo_url(echo_url)
        if urlsplit(echo_url).port == 0:
            raise RegionRunError('echo_invalid')
    except region_qa.RegionQAError as exc:
        raise RegionRunError(exc.code) from None
    except ValueError:
        raise RegionRunError('echo_invalid') from None

    limits = doc.get('limits')
    if limits is None:
        limits = {}
    if not isinstance(limits, dict) or set(limits) - _LIMIT_KEYS:
        raise RegionRunError('invalid_limits')

    samples = limits.get('samples', DEFAULT_SAMPLES)
    echo_timeout_s = limits.get('echo_timeout_s', DEFAULT_ECHO_TIMEOUT_S)
    timeout_s = limits.get('timeout_s', browser_check.DEFAULT_TIMEOUT_S)
    total_timeout_s = limits.get('total_timeout_s', browser_check.DEFAULT_TOTAL_TIMEOUT_S)
    max_requests = limits.get('max_requests', browser_check.DEFAULT_MAX_REQUESTS)
    delay_ms = limits.get('delay_ms', browser_check.DEFAULT_DELAY_MS)
    channel = limits.get('channel', 'chrome')
    batch_size = limits.get('batch_size', DEFAULT_BATCH_SIZE)
    slow_ms = limits.get('slow_ms', region_report.DEFAULT_SLOW_MS)
    max_age_seconds = limits.get('max_age_seconds', region_report.DEFAULT_MAX_AGE)
    max_gap_seconds = limits.get('max_gap_seconds', region_report.DEFAULT_MAX_GAP)

    if not _is_int(samples, 1, region_qa.MAX_SAMPLES):
        raise RegionRunError('invalid_samples')
    if not _is_finite_number(echo_timeout_s, 0.0, 120.0) or echo_timeout_s <= 0:
        raise RegionRunError('invalid_echo_timeout')
    if not _is_int(batch_size, 1, browser_check.MAX_PORTS):
        raise RegionRunError('invalid_batch_size')
    if not _is_int(slow_ms, region_report.MIN_SLOW_MS, region_report.MAX_SLOW_MS):
        raise RegionRunError('invalid_slow_ms')
    if not _is_int(max_age_seconds, region_report.MIN_MAX_AGE, region_report.MAX_MAX_AGE):
        raise RegionRunError('invalid_max_age')
    if not _is_int(max_gap_seconds, region_report.MIN_MAX_GAP, region_report.MAX_MAX_GAP):
        raise RegionRunError('invalid_max_gap')

    for name in ('timeout_s', 'total_timeout_s'):
        if name in limits and type(limits[name]) not in (int, float):
            raise RegionRunError('invalid_limits')
    for name in ('max_requests', 'delay_ms'):
        if name in limits and type(limits[name]) is not int:
            raise RegionRunError('invalid_limits')

    ready_text = doc.get('ready_text')
    ready_state = doc.get('ready_state', 'visible')
    owner_meta = doc.get('owner_meta')
    try:
        norm_domain = browser_check.normalize_domain(doc['domain'])
        checked = browser_check.validate_config(
            url=doc['url'],
            domain=norm_domain,
            confirm_owner=norm_domain,
            ready_selector=doc['ready_selector'],
            ports=[entry.port for entry in entries],
            ready_text=ready_text,
            ready_state=ready_state,
            owner_meta=owner_meta,
            timeout=timeout_s,
            total_timeout=total_timeout_s,
            max_requests=max_requests,
            delay_ms=delay_ms,
            channel=channel,
        )
    except browser_check.BrowserCheckError as exc:
        raise RegionRunError(exc.code, reason=exc.reason) from None

    try:
        region_qa.RegionVerifier(
            entries,
            echo_url=echo_url,
            country_db=None,
            samples=samples,
            timeout=float(echo_timeout_s),
        )
    except region_qa.RegionQAError as exc:
        raise RegionRunError(exc.code) from None

    chain = None
    if 'owned_chain' in doc:
        try:
            chain = owned_chain.parse_chain(doc['owned_chain'], doc['url'], echo_url)
            if checked.domain != doc['domain']:
                raise ValueError
        except ValueError:
            raise RegionRunError('invalid_owned_chain') from None

    return RunPlan(
        url=checked.target_url,
        domain=checked.domain,
        echo_url=echo_url,
        ready_selector=checked.ready_selector,
        ready_text=checked.ready_text,
        ready_state=checked.ready_state,
        owner_meta=checked.owner_meta,
        entries=entries,
        countries=countries,
        samples=samples,
        echo_timeout_s=float(echo_timeout_s),
        timeout_s=checked.timeout,
        total_timeout_s=checked.total_timeout,
        max_requests=checked.max_requests,
        delay_ms=checked.delay_ms,
        channel=checked.channel,
        batch_size=batch_size,
        slow_ms=slow_ms,
        max_age_seconds=max_age_seconds,
        max_gap_seconds=max_gap_seconds,
        chain=chain,
    )


def _country_ranges(stream):
    def lines():
        remaining = MAX_DECODED_BYTES
        while True:
            raw = stream.readline(min(remaining, 1024 * 1024) + 1)
            if not raw:
                return
            remaining -= len(raw)
            if remaining < 0 or len(raw) > 1024 * 1024:
                raise RegionRunError('country_db_too_large')
            yield raw.decode('utf-8')

    for row_number, row in enumerate(geoip._parse_rows(lines()), 1):
        if row_number > MAX_COUNTRY_RANGES:
            raise RegionRunError('country_db_too_large')
        yield row


def load_country_db(path):
    """Safely load a local DB-IP country CSV or CSV.GZ file without symlinks or path leaks."""
    resolved, fd = _open_regular_nofollow(
        path,
        max_bytes=MAX_COUNTRY_DB_BYTES,
        missing_code='country_db_missing',
        symlink_code='country_db_symlink',
        too_large_code='country_db_too_large',
    )
    try:
        with os.fdopen(fd, 'rb') as handle, geoip.country_reader(resolved, handle) as raw_stream:
            if resolved.suffix == '.gz':
                with gzip.GzipFile(fileobj=raw_stream, mode='rb') as gz_stream:
                    db = geoip.CountryDB(_country_ranges(gz_stream))
            else:
                db = geoip.CountryDB(_country_ranges(raw_stream))
    except RegionRunError:
        raise
    except (OSError, EOFError, UnicodeDecodeError, ValueError, csv.Error, zlib.error):
        raise RegionRunError('country_db_invalid') from None
    if not db.size:
        raise RegionRunError('country_db_empty')
    return db


def _validate_cafile(path):
    resolved, fd = _open_regular_nofollow(
        path,
        max_bytes=MAX_CAFILE_BYTES,
        missing_code='invalid_cafile',
        symlink_code='invalid_cafile',
        too_large_code='invalid_cafile',
    )
    try:
        fstat = os.fstat(fd)
        if fstat.st_size <= 0:
            raise RegionRunError('invalid_cafile')
    finally:
        os.close(fd)
    return resolved


def _data_dir(data_dir):
    if not isinstance(data_dir, (str, Path)):
        raise RegionRunError('invalid_data_dir')
    text = str(data_dir)
    if not text.strip() or _has_control(text) or '://' in text or text.replace('\\', '/').startswith('//'):
        raise RegionRunError('invalid_data_dir')
    path = Path(text).expanduser()
    try:
        lstat = os.lstat(path)
    except OSError:
        raise RegionRunError('invalid_data_dir') from None
    if stat.S_ISLNK(lstat.st_mode) or not stat.S_ISDIR(lstat.st_mode):
        raise RegionRunError('invalid_data_dir')
    return path


def _load_and_check_groups(data_dir, entries):
    path = _data_dir(data_dir)
    try:
        groups = region_qa.configured_groups(path)
    except region_qa.RegionQAError as exc:
        code = 'group_ports_missing' if exc.code == 'group_ports_missing' else 'group_ports_invalid'
        raise RegionRunError(code) from None
    for entry in entries:
        if entry.port not in groups:
            raise RegionRunError('port_not_in_group_ports')
        if groups[entry.port] != entry.country:
            raise RegionRunError('group_country_differs')
    return groups


def _validate_output_path(path):
    try:
        return region_report._validate_output_path(path)
    except region_report.RegionReportError as exc:
        raise RegionRunError(exc.code, reason=exc.reason) from None


def _anonymous_slots(entries):
    positions = {}
    counts = {}
    slots = []
    for index, entry in enumerate(entries, 1):
        code = entry.country
        positions[code] = positions.get(code, 0) + 1
        counts[code] = counts.get(code, 0) + 1
        suffix = 'main' if positions[code] == 1 else str(positions[code])
        slots.append({'slot': index, 'label': f'{code.lower()}-{suffix}', 'country': code})
    return slots, counts


def preview(plan: RunPlan, *, country_db=None, data=None, cafile=None):
    """Validate local configuration and estimate request budget without touching the network."""
    if not isinstance(plan, RunPlan):
        raise RegionRunError('invalid_plan')
    if country_db is None:
        country_db_loaded = False
    elif isinstance(country_db, geoip.CountryDB):
        if not country_db.size:
            raise RegionRunError('country_db_empty')
        country_db_loaded = True
    else:
        load_country_db(country_db)
        country_db_loaded = True

    group_ports_checked = False
    if data is not None:
        _load_and_check_groups(data, plan.entries)
        group_ports_checked = True

    cafile_provided = False
    if cafile is not None:
        _validate_cafile(cafile)
        cafile_provided = True

    slots, ports_per_country = _anonymous_slots(plan.entries)
    port_count = len(plan.entries)
    planned_batches = math.ceil(port_count / plan.batch_size)
    max_echo_requests = port_count * plan.samples
    max_browser_requests = port_count * plan.max_requests
    missing = ['confirm_owner']
    if plan.chain:
        missing.extend(('confirm_chain', 'confirm_echo_owner', 'confirm_own_exits'))
        if data is None:
            missing.append('data')
        else:
            _watch_exits(data, plan.entries)
    if not country_db_loaded:
        missing.append('country_db')

    return {
        'schema': PREVIEW_SCHEMA,
        'mode': 'preview',
        'network_requests_made': 0,
        'ready': False,
        'missing': missing,
        'checks': {
            'plan_valid': True,
            'owner_confirmed': False,
            'country_db_loaded': country_db_loaded,
            'group_ports_checked': group_ports_checked,
            'cafile_provided': cafile_provided,
        },
        'profile': {
            'fixed': True,
            'countries': list(plan.countries),
            'country_count': len(plan.countries),
            'port_count': port_count,
            'ports_per_country': ports_per_country,
            'slots': slots,
            'auto_substitution': False,
        },
        'readiness': {
            **({'owned_pages': len(plan.chain.pages), 'pinned_hosts': len(plan.chain.pins),
                'trace_redirects': True} if plan.chain else {}),
            'ready_selector_set': True,
            'ready_state': plan.ready_state,
            'ready_text_required': plan.ready_text is not None,
            'owner_meta_required': plan.owner_meta is not None,
            'tls_verified': True,
            'isolated_context_per_port': True,
            'only_verified_countries_opened': True,
        },
        'limits': {
            'concurrency': 1,
            'batch_size': plan.batch_size,
            'planned_batches': planned_batches,
            'echo_samples_per_port': plan.samples,
            'echo_timeout_s': plan.echo_timeout_s,
            'browser_channel': plan.channel,
            'browser_timeout_s': plan.timeout_s,
            'browser_total_timeout_s': plan.total_timeout_s,
            'browser_max_requests_per_port': plan.max_requests,
            'browser_delay_ms': plan.delay_ms,
            'report_slow_ms': plan.slow_ms,
            'report_max_age_seconds': plan.max_age_seconds,
            'report_max_gap_seconds': plan.max_gap_seconds,
        },
        'estimated_cost': {
            'max_echo_requests': max_echo_requests,
            'max_browser_ports': port_count,
            'max_browser_requests': max_browser_requests,
            'max_total_requests': max_echo_requests + max_browser_requests,
            'worst_case_seconds': int(math.ceil(max_echo_requests * plan.echo_timeout_s + plan.total_timeout_s)),
        },
    }


def render_preview_text(doc):
    """Render an anonymous human-readable offline preview."""
    profile = doc['profile']
    limits = doc['limits']
    cost = doc['estimated_cost']
    lines = [
        f"region-run preview: {profile['country_count']} countries ({profile['port_count']} ports) | ready=no",
        f"missing: {','.join(doc['missing']) if doc['missing'] else 'none'}",
        (
            f"limits: concurrency={limits['concurrency']} batches={limits['planned_batches']} "
            f"batch_size={limits['batch_size']} samples={limits['echo_samples_per_port']} "
            f"channel={limits['browser_channel']} total_timeout_s={limits['browser_total_timeout_s']}"
        ),
        (
            f"estimated_cost: max_echo={cost['max_echo_requests']} max_browser={cost['max_browser_requests']} "
            f"max_total={cost['max_total_requests']} worst_case_s={cost['worst_case_seconds']}"
        ),
        f"countries: {','.join(profile['countries'])}",
    ]
    return '\n'.join(lines) + '\n'


def _now_ts(now):
    value = int(time.time()) if now is None else (now() if callable(now) else now)
    if not _is_int(value, 0, region_report.MAX_TIMESTAMP):
        raise RegionRunError('invalid_now')
    return value


def _confirmed_chain(plan, confirm_chain, confirm_echo_owner, confirm_own_exits):
    if (not owned_chain.confirmed(plan.chain, plan.url, plan.echo_url, confirm_chain)
            or confirm_own_exits is not True or confirm_echo_owner != urlsplit(plan.echo_url).hostname
            or plan.domain != urlsplit(plan.url).hostname):
        raise RegionRunError('chain_confirmation')


def _pinned_echo(plan, cafile):
    from proxy_workbench.base.browser_origin import confirmed_origin

    host = urlsplit(plan.echo_url).hostname
    pin = dict(plan.chain.pins)[host]

    def fetch(port, url, timeout):
        if url != plan.echo_url:
            raise RegionRunError('watch_changed')
        with confirmed_origin(port, host, 443, time.monotonic() + timeout, pin=pin) as local:
            return region_qa.https_echo(local, url, timeout, cafile=cafile)

    return fetch


def execute(
    plan: RunPlan,
    *,
    confirm_owner,
    country_db,
    data=None,
    cafile=None,
    now=None,
    fetch=None,
    connect=None,
    runner=None,
    trace_redirects=False,
    viewport='desktop',
    page_key=None,
    expected_exits=None,
    confirm_chain=(),
    confirm_echo_owner=None,
    confirm_own_exits=False,
    sleep=time.sleep,
    monotonic=time.monotonic,
):
    """Run regional verification and linked browser readiness checks, returning ``region-report/1``."""
    if not isinstance(plan, RunPlan) or viewport not in browser_check.VIEWPORTS or type(trace_redirects) is not bool:
        raise RegionRunError('invalid_plan')
    try:
        browser_check.validate_ownership(plan.domain, confirm_owner, plan.owner_meta)
    except browser_check.BrowserCheckError as exc:
        raise RegionRunError(exc.code, reason=exc.reason) from None

    if plan.chain:
        _confirmed_chain(plan, confirm_chain, confirm_echo_owner, confirm_own_exits)
        if expected_exits is None:
            expected_exits = _watch_exits(data, plan.entries)
        trace_redirects = True
    if country_db is None:
        raise RegionRunError('country_db_required')
    if isinstance(country_db, geoip.CountryDB):
        if not country_db.size:
            raise RegionRunError('country_db_empty')
        db = country_db
    else:
        db = load_country_db(country_db)

    groups = _load_and_check_groups(data, plan.entries) if data is not None else None
    cafile_path = _validate_cafile(cafile) if cafile is not None else None
    if plan.chain and fetch is None:
        fetch = _pinned_echo(plan, str(cafile_path) if cafile_path is not None else None)
    if expected_exits is not None and _watch_exits(data, plan.entries) != expected_exits:
        raise RegionRunError('watch_changed')

    verifier = region_qa.RegionVerifier(
        plan.entries,
        echo_url=plan.echo_url,
        country_db=db,
        groups=groups,
        samples=plan.samples,
        timeout=plan.echo_timeout_s,
        cafile=str(cafile_path) if cafile_path is not None else None,
        fetch=fetch,
        connect=connect,
    )
    qa_results = verifier.run()
    geo_ts = _now_ts(now)

    adapter = region_report.RunAdapter(page_key=page_key, max_age_seconds=plan.max_age_seconds, now=geo_ts)
    qa_doc, _ = adapter.bind_region_qa_results(qa_results, now=geo_ts)
    adapter.page_id_for(
        url=plan.url,
        domain=plan.domain,
        ready_selector=plan.ready_selector,
        ready_text=plan.ready_text,
        ready_state=plan.ready_state,
        viewport=viewport,
        chain=plan.chain,
        owner_meta=plan.owner_meta,
    )

    verified_ports = tuple(result.entry.port for result in qa_results if result.verified)
    browser_docs = []
    if verified_ports:
        browser_deadline = monotonic() + plan.total_timeout_s
        for batch_index, start in enumerate(range(0, len(verified_ports), plan.batch_size)):
            batch_ports = verified_ports[start:start + plan.batch_size]
            if batch_index > 0:
                if plan.delay_ms > 0:
                    pause = min(plan.delay_ms / 1000.0, max(0.0, browser_deadline - monotonic()))
                    if pause > 0:
                        sleep(pause)
                remaining = browser_deadline - monotonic()
                if remaining < browser_check.MIN_TOTAL_TIMEOUT_S:
                    break
                batch_total_timeout = min(plan.total_timeout_s, remaining)
                batch_timeout = min(plan.timeout_s, batch_total_timeout)
            else:
                batch_total_timeout = plan.total_timeout_s
                batch_timeout = plan.timeout_s

            batch_opts = dict(
                url=plan.url,
                domain=plan.domain,
                confirm_owner=confirm_owner,
                ready_selector=plan.ready_selector,
                ports=batch_ports,
                data=data,
                ready_text=plan.ready_text,
                ready_state=plan.ready_state,
                owner_meta=plan.owner_meta,
                timeout=batch_timeout,
                total_timeout=batch_total_timeout,
                max_requests=plan.max_requests,
                delay_ms=plan.delay_ms,
                channel=plan.channel,
                viewport=viewport,
            )
            if plan.chain:
                batch_opts.update(_chain=plan.chain, _confirm_chain=confirm_chain)
            try:
                if expected_exits is not None and _watch_exits(data, plan.entries) != expected_exits:
                    raise RegionRunError('watch_changed')
                batch_config = browser_check.validate_config(**batch_opts)
                batch_now = None if now is None else _now_ts(now)
                measured = browser_check.run(
                    **batch_opts,
                    now=batch_now,
                    runner=runner,
                    trace_redirects=trace_redirects,
                    sleep=sleep,
                    monotonic=monotonic,
                )
            except browser_check.BrowserCheckError as exc:
                raise RegionRunError(exc.code, reason=exc.reason, instruction=exc.instruction) from None

            adapter.bind_browser_config(measured, batch_config, now=measured['checked_at'])
            browser_docs.append(measured)
            if measured['stopped_early']:
                break

    report_ts = _now_ts(now)
    link_doc = adapter.link_manifest(now=report_ts)
    report = region_report.build_report(
        region_qa_doc=qa_doc,
        browser_check_docs=browser_docs,
        link_docs=(link_doc,),
        slow_ms=plan.slow_ms,
        max_age_seconds=plan.max_age_seconds,
        max_gap_seconds=plan.max_gap_seconds,
        now=report_ts,
    )
    # No browser config is captured when every exit failed verification.
    # Retain the requested layout bound to page_id for that last comparison.
    if not browser_docs and viewport != 'desktop':
        report['sources']['viewport'] = viewport
    return report


def _parser():
    parser = _Parser(
        prog='proxy-workbench region-run',
        description=(
            'Preview or run linked regional QA and browser readiness checks for your own '
            'HTTPS site across 2..20 explicitly named countries and fixed 127.0.0.1 ports.'
        ),
        allow_abbrev=False,
    )
    parser.add_argument('--runs', type=int, help='Run 1 to 24 checks (default: one, or continuous with --watch)')
    parser.add_argument('--watch', metavar='NEW_DIR',
                        help='Save traced checks and adjacent comparisons until Ctrl+C or NEW_DIR/STOP')
    parser.add_argument('--confirm-echo-owner', metavar='HOST',
                        help='Confirm the exact HTTPS echo hostname for a live watch or owned chain')
    parser.add_argument('--confirm-chain', action='append', metavar='HOST=IP', default=[],
                        help='Confirm each owned host and its public IPv4 pin including start and echo')
    parser.add_argument('--confirm-own-exits', action='store_true',
                        help='Confirm you control all manually selected group exits for a live watch or owned chain')
    parser.add_argument('--interval-minutes', type=int, help='Wait 15 to 1440 minutes after each completed check')
    parser.add_argument('--viewport', choices=browser_check.VIEWPORTS, default='desktop',
                        help='Choose desktop, narrow phone layout, or touch-enabled mobile emulation')
    parser.add_argument('--trace-redirects', action='store_true',
                        help='Include same-origin navigation paths in JSON. Treat the result as private.')
    parser.add_argument('--plan', required=True, help='Path to a local region-run-plan/1 JSON file')
    parser.add_argument('--country-db', default=None, help='Path to a local DB-IP country CSV(.gz) file')
    parser.add_argument(
        '--confirm-owner',
        default=None,
        help='Repeat the owned domain to execute network/browser checks (omit for offline preview)',
    )
    parser.add_argument(
        '--data',
        default=None,
        help='Optional Proxy Workbench data folder; verifies ports against group-ports.json',
    )
    parser.add_argument('--cafile', default=None, help='Optional CA certificate file for a private echo server')
    parser.add_argument(
        '--format',
        choices=('json', 'text'),
        default='json',
        help='Output format: compact json (default) or human-readable text',
    )
    parser.add_argument(
        '--output',
        default=None,
        help='Write output to a new local file (0600) instead of stdout',
    )
    return parser


def _save(path, payload):
    try:
        write_new_file(path, payload)
    except FileExistsError:
        raise RegionRunError('output_exists') from None
    except OSError:
        raise RegionRunError('output_write_failed') from None


def _scheduled_files(args):
    """Preflight every output. A late race is still caught by write_new_file."""
    if args.watch is not None:
        if (not _is_int(args.interval_minutes, 15, 1440) or args.format != 'json'
                or args.output is not None or args.runs is not None and not _is_int(args.runs, 1, 24)):
            raise RegionRunError('invalid_watch')
        args.trace_redirects = True
        return []
    if not args.confirm_chain and (args.confirm_echo_owner is not None or args.confirm_own_exits):
        raise RegionRunError('invalid_arguments')
    if args.runs is None:
        args.runs = 1
    if args.runs == 1:
        if args.interval_minutes is not None:
            raise RegionRunError('invalid_arguments')
        return []
    if (not _is_int(args.runs, 2, 24) or not _is_int(args.interval_minutes, 15, 1440)
            or args.format != 'json'):
        raise RegionRunError('invalid_arguments')
    if args.confirm_owner is None:
        return []
    if args.output is None:
        raise RegionRunError('invalid_arguments')
    first = _validate_output_path(args.output)
    return [first] + [_validate_output_path(str(first.with_name(f'{first.stem}-{i:02d}{first.suffix}')))
                      for i in range(2, args.runs + 1)]


def _stop_schedule(report):
    """Do not repeat a refusal, a failed ownership check, or an unverified route."""
    return (report['sources']['stopped_early'] or not report['freshness']['fresh']
            or any(slot['verdict'] in ('country_unverified', 'indeterminate')
                   or slot['browser'] is None or slot['browser']['status'] in ('refused', 'skipped')
                   or slot['browser']['code'] in ('tls_failed', 'third_party_redirect', 'unapproved_redirect', 'request_limit',
                                                  'navigation_blocked', 'redirect_limit', 'download_blocked',
                                                  'ownership_unverified', 'unexpected_redirect',
                                                  'proxy_auth_required', 'invalid_selector')
                   for slot in report['ports']))


def _watch_exits(data, entries):
    """Pin the selected group identities and members, ignoring mutable usage counters."""
    from proxy_workbench.gateway import group_metrics

    if not data:
        raise RegionRunError('watch_groups')
    state, groups, _ = group_metrics.read_snapshot(_data_dir(data))
    if state != group_metrics.OK:
        raise RegionRunError('watch_groups')
    by_port = {group['port']: group for group in groups}
    fixed = []
    for entry in entries:
        group = by_port.get(entry.port)
        if not group or group['country'] != entry.country or not group['selection']:
            raise RegionRunError('watch_groups')
        fixed.append((group['id'], tuple(group['selection']), group.get('route_policy')))
    return fixed


def _watch_plan(args, plan):
    folder = _validate_output_path(args.watch)
    if args.confirm_owner is None and (args.confirm_echo_owner is not None or args.confirm_own_exits):
        raise RegionRunError('invalid_watch')
    try:
        echo_host = browser_check.normalize_domain(urlsplit(plan.echo_url).hostname)
        normalized, _ = browser_check.parse_target_url(plan.echo_url, echo_host)
        if normalized != plan.echo_url:
            raise RegionRunError('echo_invalid')
        if args.confirm_owner is not None:
            browser_check.validate_ownership(plan.domain, args.confirm_owner, plan.owner_meta)
            if not args.confirm_own_exits or args.confirm_echo_owner != echo_host:
                raise RegionRunError('watch_confirmation')
    except browser_check.BrowserCheckError as exc:
        raise RegionRunError(exc.code, reason=exc.reason) from None
    return folder


def _watch_stopped(folder, identity):
    if not os.path.samestat(folder.lstat(), identity):
        raise RegionRunError('watch_changed')
    try:
        (folder / 'STOP').lstat()
    except FileNotFoundError:
        return False
    return True


def _wait_for_watch(folder, identity, minutes, sleep):
    """Observe STOP promptly without starting a worker or accumulating missed ticks."""
    for _ in range(minutes * 60 // 5):
        if _watch_stopped(folder, identity):
            return False
        sleep(5)
    return not _watch_stopped(folder, identity)


def _json_line(doc):
    return json.dumps(doc, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False) + '\n'


def _watch(args, plan, folder, out, options):
    """Run sequentially. Compare the in-memory pair, never reread editable reports."""
    exits = _watch_exits(args.data, plan.entries)
    if not args.country_db:
        raise RegionRunError('country_db_required')
    if args.cafile is not None:
        _validate_cafile(args.cafile)
    page_key = secrets.token_bytes(32)
    previous = None
    exit_code = EXIT_OK
    db = load_country_db(args.country_db)
    folder.mkdir(mode=0o700)
    identity = folder.lstat()
    if not stat.S_ISDIR(identity.st_mode):
        raise RegionRunError('invalid_watch')
    for cycle in count(1):
        if cycle > 1:
            if not _wait_for_watch(folder, identity, args.interval_minutes, options['sleep']):
                return exit_code
            db = load_country_db(args.country_db)
        if load_plan(args.plan) != plan:
            raise RegionRunError('watch_changed')
        if _watch_stopped(folder, identity):
            return exit_code
        path = _validate_output_path(folder / f'run-{cycle:06d}.json')
        if previous is not None:
            change_path = _validate_output_path(folder / f'changes-{cycle:06d}.json')
        report = execute(plan, country_db=db, page_key=page_key, expected_exits=exits, **options)
        del db
        stopped = _watch_stopped(folder, identity)
        _save(path, _json_line(report))
        delta = None
        if previous is not None:
            delta = region_report.compare_reports([previous, report])
            _save(change_path, _json_line(delta))
        unsafe = _stop_schedule(report)
        event = region_report.watch_summary(report, cycle, delta)
        event['stop'] = ('policy' if unsafe else 'requested' if stopped else
                         'complete' if cycle == args.runs else None)
        out.write(_json_line(event))
        out.flush()
        if unsafe or event['review_required']:
            exit_code = EXIT_PROBLEMS
        if event['stop']:
            return exit_code
        previous = report


def main(
    argv=None,
    *,
    now=None,
    fetch=None,
    connect=None,
    runner=None,
    sleep=time.sleep,
    monotonic=time.monotonic,
    stdout=None,
    stderr=None,
):
    out_stream = stdout if stdout is not None else sys.stdout
    err_stream = stderr if stderr is not None else sys.stderr
    try:
        args = _parser().parse_args(argv)
        scheduled = _scheduled_files(args)
        if args.trace_redirects and args.format != 'json':
            raise RegionRunError('invalid_arguments')
        output_path = _validate_output_path(args.output) if args.output is not None else None
        plan = load_plan(args.plan)
        if plan.chain:
            if args.format != 'json':
                raise RegionRunError('invalid_arguments')
            args.trace_redirects = True
            if args.confirm_owner is not None:
                _confirmed_chain(plan, args.confirm_chain, args.confirm_echo_owner, args.confirm_own_exits)
            elif args.confirm_chain or args.confirm_echo_owner is not None or args.confirm_own_exits:
                raise RegionRunError('chain_confirmation')
        elif args.confirm_chain:
            raise RegionRunError('invalid_arguments')
        folder = _watch_plan(args, plan) if args.watch is not None else None
        if args.confirm_owner is None:
            doc = preview(plan, country_db=args.country_db, data=args.data, cafile=args.cafile)
            if folder is not None:
                if not plan.chain:
                    if args.data is None:
                        doc['missing'].append('data')
                    else:
                        _watch_exits(args.data, plan.entries)
                    doc['missing'].extend(['confirm_echo_owner', 'confirm_own_exits'])
                cost = doc['estimated_cost']['max_total_requests']
                doc['schedule'] = dict(mode='watch', runs=args.runs, interval_minutes=args.interval_minutes,
                                       max_total_requests=None if args.runs is None else args.runs * cost,
                                       max_requests_per_run=cost, compare_adjacent=True)
            elif args.runs > 1:
                doc['schedule'] = dict(runs=args.runs, interval_minutes=args.interval_minutes,
                                       max_total_requests=args.runs * doc['estimated_cost']['max_total_requests'])
            if args.viewport != 'desktop':
                doc['readiness']['viewport'] = args.viewport
            if args.trace_redirects:
                doc['readiness']['trace_redirects'] = True
            payload = (
                render_preview_text(doc)
                if args.format == 'text'
                else _json_line(doc)
            )
            exit_code = EXIT_OK
        else:
            options = dict(confirm_owner=args.confirm_owner, data=args.data, cafile=args.cafile, now=now,
                           fetch=fetch, connect=connect, runner=runner, trace_redirects=args.trace_redirects,
                           viewport=args.viewport, sleep=sleep, monotonic=monotonic)
            if plan.chain:
                options.update(confirm_chain=tuple(args.confirm_chain), confirm_echo_owner=args.confirm_echo_owner,
                               confirm_own_exits=args.confirm_own_exits)
            if folder is not None:
                return _watch(args, plan, folder, out_stream, options)
            if plan.chain:
                options['expected_exits'] = _watch_exits(args.data, plan.entries)
            exit_code = EXIT_OK
            # Bind the reviewed page across this schedule only. The key stays
            # in memory and each measurement still gets its own run ID.
            page_key = secrets.token_bytes(32) if scheduled and args.trace_redirects else None
            for index in range(args.runs):
                if index:
                    sleep(args.interval_minutes * 60)
                    # Preserve the reviewed declaration, but revalidate the
                    # database and port configuration on every run.
                    if load_plan(args.plan) != plan:
                        raise RegionRunError('run_invalid')
                    _validate_output_path(str(scheduled[index]))
                report = execute(plan, country_db=args.country_db, page_key=page_key, **options)
                payload = region_report.render_text(report) if args.format == 'text' else _json_line(report)
                if region_report.has_problems(report):
                    exit_code = EXIT_PROBLEMS

                if scheduled:
                    _save(scheduled[index], payload)
                    if _stop_schedule(report):
                        break
            if scheduled:
                return exit_code

        if output_path is not None:
            _save(output_path, payload)
        else:
            out_stream.write(payload)
        return exit_code
    except RegionRunError as exc:
        err_doc = {'error': exc.code, 'reason': exc.reason}
        if exc.instruction:
            err_doc['instruction'] = exc.instruction
        err_stream.write(json.dumps(err_doc, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n')
        return EXIT_INPUT
    except KeyboardInterrupt:
        return 130
    except (ValueError, RuntimeError, TypeError, RecursionError, OverflowError, OSError):
        # Never pass file paths, profile labels, browser errors or URLs to stderr.
        err_stream.write(json.dumps(dict(error='run_invalid', reason=_REASONS['run_invalid'])) + '\n')
        return EXIT_INPUT


if __name__ == '__main__':
    raise SystemExit(main())
