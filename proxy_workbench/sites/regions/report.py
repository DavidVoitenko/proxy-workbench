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
import os
from pathlib import Path
import secrets
import stat
import statistics
import sys
import time

from .. import browser_check
from proxy_workbench.proxies.checks.geography import geoip as geoip
from proxy_workbench.proxies.own import owned_chain
from . import redirect_report, qa as region_qa, projects as regional_projects
from proxy_workbench.base import route_policy
from .redirect_compare import trace_delta, write_new_file

# Keep the original API for region-run, HAR export and direct report callers.
from .report_inputs import (
    DEFAULT_MAX_AGE, DEFAULT_MAX_GAP, DEFAULT_SLOW_MS, LINK_SCHEMA, MAX_COUNTRIES, MAX_INPUT_BYTES,
    MAX_LATENCY_MS, MAX_MAX_AGE, MAX_MAX_GAP, MAX_PORTS, MAX_SLOW_MS, MAX_TIMESTAMP, MIN_COUNTRIES,
    MIN_MAX_AGE, MIN_MAX_GAP, MIN_SLOW_MS, RegionReportError,
    _BROWSER_BLOCKED_KEYS as _BROWSER_BLOCKED_KEYS, _BROWSER_CONFIG_KEYS as _BROWSER_CONFIG_KEYS,
    _BROWSER_DOM_KEYS as _BROWSER_DOM_KEYS, _BROWSER_HTTP_KEYS as _BROWSER_HTTP_KEYS,
    _BROWSER_RESULT_KEYS as _BROWSER_RESULT_KEYS, _BROWSER_TOTALS_KEYS as _BROWSER_TOTALS_KEYS,
    _ECHO_STATUS_REASON_RE as _ECHO_STATUS_REASON_RE, _PAGE_ID_RE, _REASONS as _REASONS,
    _REGION_QA_FIXED_REASONS as _REGION_QA_FIXED_REASONS, _RUN_ID_RE, _SHA256_RE as _SHA256_RE,
    _TUNNEL_REASON_RE as _TUNNEL_REASON_RE, _check_timestamp, _is_country,
    _is_finite_number as _is_finite_number, _is_int, _is_region_qa_reason as _is_region_qa_reason,
    _validate_port_list as _validate_port_list, canonical_digest, validate_browser_check, validate_link,
    validate_region_qa, validate_regional_projects,
)
from .report_verdicts import (
    MARKER_FAILED_CODES, MAX_CLOCK_SKEW_S as MAX_CLOCK_SKEW_S, VERDICTS,
    _VERDICT_DESCRIPTIONS as _VERDICT_DESCRIPTIONS, _aggregate_countries, _build_geo_entries,
    _chain_final, _classify_port, _evaluate_freshness, _public_browser_row as _public_browser_row,
)


SCHEMA = 'region-report/1'

EXIT_OK = 0
EXIT_PROBLEMS = 1
EXIT_INPUT = 2


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RegionReportError('invalid_arguments')


def _has_control(text):
    return any(ord(ch) < 32 or ord(ch) == 127 for ch in text)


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
