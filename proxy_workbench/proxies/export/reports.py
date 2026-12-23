"""List retained export generations and compare membership under matching rules."""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from typing import Any

from proxy_workbench.base import admission as core
from .contract import POINTER_NAME, SUPPORTED_SCHEMA_VERSIONS, _digest, valid_generation_name
from proxy_workbench.base.i18n import tr
from ..checks.engine import PROTOCOL_EXPORTS


def _report_comparison_key(scope, policy, options, extra, compat, denylist_digest):
    """Identity of the rules, independent of rows, counts and publication time."""
    criterion = policy.country_criterion
    if ((criterion is not None and not callable(getattr(criterion, 'digest', None)))
            or (policy.deny_match is not None and denylist_digest is None)):
        return None
    return _digest({
        'version': 1,
        'scope': scope.canonical(),
        'network': scope.core_scope.network_id,
        'profile_network': scope.identity.network_id,
        'request_profile': extra.get('request_profile_digest'),
        'max_age': policy.max_age_seconds,
        'min_success': policy.min_success,
        'min_anonymity': policy.min_anonymity,
        'strict': policy.strict,
        'protocol': policy.protocol,
        'countries': sorted(policy.countries),
        'unknown_country': policy.unknown_country,
        'country_criterion': criterion.digest() if criterion is not None else None,
        'exclude_hosting': policy.exclude_hosting,
        'denied': sorted(policy.denied),
        'denylist': denylist_digest,
        'max_latency': policy.max_latency_ms,
        'required_capabilities': sorted(policy.required_capabilities),
        'future_tolerance': policy.future_tolerance_seconds,
        'backfill_legacy_ttl': policy.backfill_legacy_ttl,
        'allow_missing_identity': policy.allow_missing_identity,
        'sort': options.sort,
        'top': options.top,
        'limits': dict(options.limits),
        'credentials': options.credentials,
        'client_target': compat.get('client_target'),
        'client_target_state': compat.get('client_target_state'),
        'empty_policy': options.empty_policy,
        'set_ttl_seconds': options.set_ttl_seconds,
    })


# Report listing reads bounded metadata and file sizes. The explicit compare
# request verifies and reads only the two canonical TXT membership lists.
_REPORT_METADATA_BYTES = 512 * 1024
_REPORT_MEMBER_BYTES = 8 * 1024 * 1024
_REPORT_FILES = frozenset(('proxies.txt', 'snapshot.txt', 'hostport.txt', 'ranked.json',
                          'ranked.csv', 'proxychains.txt', 'proxy.pac', 'clash.yaml',
                          *PROTOCOL_EXPORTS.values()))
_REPORT_COUNTS = ('checked', 'scope_candidates', 'passed', 'exported')
_REPORT_CHECKSUM = re.compile(r'[a-f0-9]{64}')


def _report_json(path: Path) -> Any:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > _REPORT_METADATA_BYTES:
        return None
    with path.open('rb') as handle:
        raw = handle.read(_REPORT_METADATA_BYTES + 1)
    if len(raw) > _REPORT_METADATA_BYTES:
        return None
    return json.loads(raw)


def _retained_report(directory: Path) -> tuple[dict, dict] | None:
    try:
        if not directory.is_dir() or directory.is_symlink() or directory.parent.is_symlink():
            return None
        data = _report_json(directory / 'status.json')
        if (not isinstance(data, dict) or type(data.get('schema_version')) is not int
                or data['schema_version'] not in SUPPORTED_SCHEMA_VERSIONS
                or data.get('generation') != directory.name or data.get('kind') != 'published'
                or data.get('state') not in (core.SELECTION_COMPLETE, core.SELECTION_PARTIAL, core.SELECTION_EMPTY)
                or type(data.get('selection_requested', 0)) is not int or data.get('selection_requested', 0) != 0):
            return None
        # A finished sweep may reject some or all rows. Its scope coverage
        # and stop reason are recorded independently of the result-set state.
        stop = data.get('stop_reason')
        if not isinstance(stop, str) or not (stop == 'complete' or stop.startswith(('want_short_', 'want_unreachable_'))):
            return None
        published = data.get('published_at')
        counts = {name: data.get(name) for name in _REPORT_COUNTS}
        if (type(published) not in (int, float) or not 0 < published < 8.64e12
                or any(type(value) is not int or value < 0 for value in counts.values())
                or counts['checked'] < counts['scope_candidates']):
            return None
        manifest = data.get('manifest')
        if not isinstance(manifest, dict) or not _REPORT_FILES <= manifest.keys() <= _REPORT_FILES | {'singbox.json'}:
            return None
        for name, entry in manifest.items():
            if not isinstance(entry, dict) or type(entry.get('bytes')) is not int:
                return None
            checksum = entry.get('sha256')
            info = (directory / name).lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_size != entry['bytes']
                    or not isinstance(checksum, str) or not _REPORT_CHECKSUM.fullmatch(checksum)):
                return None
        comparison_key = data.get('comparison_key')
        if not isinstance(comparison_key, str) or not _REPORT_CHECKSUM.fullmatch(comparison_key):
            comparison_key = None
        return (dict(generation=directory.name, published_at=published, comparison_key=comparison_key,
                     **counts), manifest['proxies.txt'])
    except (OSError, ValueError, RecursionError):
        return None


def list_export_reports(directory: Any) -> list[dict]:
    """List complete retained reports without opening their exported contents."""
    root = Path(directory)
    generations = root / 'generations'
    try:
        pointer = _report_json(root / POINTER_NAME)
    except (OSError, ValueError, RecursionError):
        pointer = None
    current = (pointer.get('generation') if isinstance(pointer, dict)
               and pointer.get('kind', 'published') == 'published' else None)
    candidates = []
    if not generations.is_symlink():
        try:
            with os.scandir(generations) as entries:
                candidates = [generations / item.name for item in entries
                              if valid_generation_name(item.name)]
        except OSError:
            pass
    if valid_generation_name(current) and generations / current not in candidates:
        candidates.append(generations / current)
    reports = []
    for candidate in candidates:
        record = _retained_report(candidate)
        if record is not None:
            summary, _ = record
            reports.append(dict(summary, current=summary['generation'] == current))
    return sorted(reports, key=lambda report: (report['published_at'], report['generation']), reverse=True)


def _report_members(directory: Path, summary: dict, entry: dict) -> set[bytes] | None:
    if not 0 <= entry['bytes'] <= _REPORT_MEMBER_BYTES:
        return None
    try:
        with (directory / 'proxies.txt').open('rb') as handle:
            raw = handle.read(entry['bytes'] + 1)
    except OSError:
        return None
    if len(raw) != entry['bytes'] or hashlib.sha256(raw).hexdigest() != entry['sha256']:
        return None
    lines = raw.splitlines()
    if len(lines) != summary['exported'] or not all(lines):
        return None
    return set(lines)


def compare_export_reports(directory: Any, before: str, after: str) -> dict | None:
    """Return membership totals for comparable reports, or None if either is unavailable."""
    if before == after or any(not valid_generation_name(name) or len(name) > 128 for name in (before, after)):
        raise ValueError(tr('Выберите два разных отчёта экспорта.', 'Choose two different export reports.'))
    generations = Path(directory) / 'generations'
    left = _retained_report(generations / before)
    right = _retained_report(generations / after)
    if left is None or right is None:
        return None
    first, first_entry = left
    second, second_entry = right
    before_key, after_key = first['comparison_key'], second['comparison_key']
    if not before_key or not after_key:
        return dict(comparable=False, reason='unknown')
    if before_key != after_key:
        return dict(comparable=False, reason='different')
    original = _report_members(generations / before, first, first_entry)
    updated = _report_members(generations / after, second, second_entry)
    if original is None or updated is None:
        return None
    retained = sum(endpoint in updated for endpoint in original)
    return dict(comparable=True, added=len(updated) - retained,
                removed=len(original) - retained, retained=retained)
