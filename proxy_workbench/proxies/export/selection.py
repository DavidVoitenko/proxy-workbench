"""Select and rank measured proxies, then publish through the snapshot service.

Import shared engine helpers at call time. This lets proxytool re-export the
original API and use the caller's current normalizer and source lookups.
"""
from __future__ import annotations

import hashlib
import heapq
import json
import math
import re
import sqlite3
import time
from pathlib import Path

from proxy_workbench.base import admission as core, http_outcomes
from proxy_workbench.base.storage import db as schema
from ..checks.reputation import Denylist, result_allowed

SORTS = ('recommended', 'quality', 'speed', 'stability', 'uptime', 'bandwidth')
EXPORT_ORDERS = {
    'quality': 'e.score DESC, e.latency, e.proxy',
    'speed': 'e.latency, e.reliability DESC, e.proxy',
    'stability': 'e.jitter, e.latency, e.proxy',
    'uptime': 'e.uptime DESC, e.checks DESC, e.score DESC, e.proxy',
    'bandwidth': 'e.bandwidth IS NULL, e.bandwidth DESC, e.score DESC, e.proxy',
    'recommended': 'e.recommended DESC, e.score DESC, e.proxy',
}

# Private to the selection pass. JSON data can never supply this key.
_EXPORT_ROWID = object()
_EXPORT_REFERENCE = object()


def _may_have_reference(payload):
    """JSON with no such keys cannot carry attempt-level reference evidence."""
    return ('"reference"' in payload or '"reference_length"' in payload or '"exact_length"' in payload
            or 'HASH_MISMATCH' in payload or 'hash_mismatch' in payload or '\\u' in payload)


class _EncodedSamples:
    """Canonical sample array for this publication only."""

    __slots__ = ('text',)

    def __init__(self, text):
        self.text = text


def _indexed_measurement(raw, previous, current, encode):
    """Reuse only verified offsets, never a cached verdict or a stored secret.

    A worker repeatedly publishes the same profile after individual checks.
    Index a sample span only after decoding the entire row normally and
    confirming that the writer's exact JSON encoding occurs in the payload.
    A change anywhere in the input invalidates the span.
    """
    payload = raw.decode('utf-8')
    key = hashlib.sha256(raw).digest()
    span = previous.get(key)
    if span is not None:
        start, end = span
        row = json.loads(payload[:start] + 'null' + payload[end:])
        if 'samples' in row and row['samples'] is None:
            row['samples'] = _EncodedSamples(payload[start:end])
            current[key] = span
            return row
    row = json.loads(payload)
    if not isinstance(row, dict) or not isinstance(row.get('samples'), list):
        return row
    marker = '"samples": '
    position = payload.find(marker)
    if position >= 0:
        start = position + len(marker)
        samples = encode(row['samples'])
        if len(samples) >= 512 and payload.startswith(samples, start):
            current[key] = (start, start + len(samples))
            row['samples'] = _EncodedSamples(samples)
    return row


def _export_measurements(db, profile, compact, collection_id, sample_spans=None, *, need_attempts=False, reference_filter=None):
    """Read summary rows for a slice, or full rows for a complete export."""
    from ..checks.engine import (
        _MAX_SAMPLE_SPANS,
        _MEASUREMENT_SUMMARY,
        _decode_measurement,
        _long_integer_pattern,
    )

    if compact:
        table = db.execute("SELECT type, sql FROM sqlite_master WHERE name='results'").fetchone()
        compact = table and table[0] == 'table' and not re.search(r'WITHOUT\s+ROWID', table[1], re.I)
    fields = f'r.rowid, {_MEASUREMENT_SUMMARY}' if compact else 'NULL, NULL'
    long_digits = _long_integer_pattern()
    if sample_spans is not None and not compact and not need_attempts and not reference_filter:
        previous_spans = sample_spans.copy()
        sample_spans.clear()
        encode = json.JSONEncoder(ensure_ascii=False).encode
    else:
        sample_spans = None
    for proxy, endpoint, raw, rowid, short, member in db.execute(
            f'SELECT r.proxy, r.endpoint_id, CAST(r.payload AS BLOB), {fields}, '
            'EXISTS (SELECT 1 FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
            'WHERE m.collection_id=? AND m.endpoint_id=r.endpoint_id AND e.canonical=r.proxy) '
            'FROM results r WHERE r.profile=?', (collection_id, profile)):
        if raw is None:
            continue
        try:
            if sample_spans is not None and len(raw) >= 1024 and len(sample_spans) < _MAX_SAMPLE_SPANS:
                row = previous = _indexed_measurement(raw, previous_spans, sample_spans, encode)
            else:
                row, previous = _decode_measurement(raw, short, long_digits)
                if (reference_filter and isinstance(previous, str) and isinstance(row, dict)
                        and _may_have_reference(previous)):
                    # Do not keep full attempt trees for the entire ranking.
                    # The temporary decision disappears when reloading winners.
                    row[_EXPORT_REFERENCE] = http_outcomes.matches(json.loads(previous), reference_filter)
                if (need_attempts and isinstance(previous, str) and isinstance(row, dict)
                        and not http_outcomes.has_counts(row)):
                    # Preserve evidence when the compact projection dropped
                    # the only copy of a legacy measurement's attempts.
                    row['outcomes'] = http_outcomes.legacy_counts(json.loads(previous))
        except (TypeError, ValueError, RecursionError):
            continue
        if not isinstance(row, dict) or not proxy or row.get('proxy') != proxy:
            continue
        # The column is authoritative, including for rows predating the
        # endpoint_id field in the payload.
        if endpoint:
            row['endpoint_id'] = endpoint
        if isinstance(previous, str):
            row[_EXPORT_ROWID] = rowid
        yield row, member


def _restore_export_details(db, profile, rows):
    """Re-read only the winners within the same SQLite snapshot.

    Read the complete object to preserve field order (including 'samples')
    and use rowid, since several revisions can share one endpoint.
    """
    pending = {row[_EXPORT_ROWID]: row for row in rows if _EXPORT_ROWID in row}
    ids = list(pending)
    for start in range(0, len(ids), 500):
        page = ids[start:start + 500]
        marks = ','.join('?' * len(page))
        for rowid, payload, endpoint in db.execute(
                f'SELECT rowid, payload, endpoint_id FROM results WHERE profile=? AND rowid IN ({marks})',
                (profile, *page)):
            row = pending.pop(rowid)
            row.clear()
            row.update(json.loads(payload))
            if endpoint:
                row['endpoint_id'] = endpoint
    if pending:
        raise ValueError('Не удалось восстановить результаты проверки.')


def _top_export_rows(rows, top, order, min_success, recommended=None):
    """Rank without resolving providers or constructing output for losing rows."""
    from ..checks.engine import row_history

    key = _row_order(order)

    def rank(row):
        if order == 'recommended':
            return key(dict(row, recommended=recommended(row)))
        if order == 'uptime':
            history = row_history(row, min_success)
            return key(dict(row, checks=history['checks'], passes=history['passes']))
        if order == 'bandwidth':
            speed = row.get('speed')
            return key(dict(row, mbps=speed.get('mbps') if isinstance(speed, dict) else None))
        return key(row)

    return heapq.nsmallest(top, rows, key=rank)


def export(db, profile, directory, *, top=0, sort='quality', min_success=2/3, denylist=None, local_override=None, min_anonymity='any',
           protocol='all', max_latency=None, countries=(), country_exclude=(),
           country_basis='endpoint', country_unknown='exclude',
           country_of=None, exclude_hosting=False, provider_of=None,
           watch_minutes=0, allowed_proxies=None, run_state=None, diagnostic=False, query='', quick='',
           active_profile_path=None, collection_id=None, profile_revision=1, max_age_seconds=None,
           access=None, credentials='redact', client_target=None, client_binary=None,
           secret_grant=None, _sample_spans=None):
    """Write one immutable generation and, for a real run, publish it.

    The files, the status and the pointer are produced by the snapshot service
    (``exportsvc``).  This function only decides *what* goes into the artifact:
    the scope, the policy and the rows the current filters select.  Three kinds
    of artifact exist and only one of them may switch the active pool -- an
    exported selection, a top-N slice and a search result all stay separate
    files until the user publishes them explicitly.

    ``diagnostic=True`` never touches the active pointer; ``allowed_proxies``
    makes the artifact a ``selection``.  A re-export with a different ``--watch``
    cannot change the lifetime of an already measured address, because
    ``valid_until`` was written at measurement time.
    """
    from . import service as exportsvc
    from ..checks.engine import (
        EXPORT_GENERATION_RETENTION,
        MIN_FRESHNESS_SECONDS,
        _publish_legacy_files,
        _source_values,
        as_access,
        atomic,
        country_criterion,
        ensure_collection,
        is_hosting,
        listed_counts,
        normalize,
        policy_min_success,
        proxy_protocol,
        public_url,
        recommender,
        reputation_status,
        row_country,
        row_history,
        snapshot_network,
        source_map,
    )

    config = db.execute('SELECT config FROM profiles WHERE id=?', (profile,)).fetchone()
    if not config:
        raise ValueError('Профиль проверки не найден')
    denylist = denylist or Denylist.empty()
    selection_requested = None
    if allowed_proxies is not None:
        try:
            requested = list(allowed_proxies)
        except TypeError:
            raise ValueError('Некорректный список выбранных прокси.') from None
        if not 1 <= len(requested) <= 1000:
            raise ValueError('Выберите от 1 до 1000 прокси.')
        normalized = [normalize(value) for value in requested]
        if any(value is None for value in normalized):
            raise ValueError('Выбранный список содержит неподдерживаемый адрес или credentials.')
        selection_requested = set(normalized)
    if not isinstance(query, str) or len(query) > 100:
        raise ValueError('Некорректный поиск экспорта.')
    query = query.strip().lower()
    quick = quick.strip().lower() if isinstance(quick, str) else quick
    if quick not in http_outcomes.QUICK_FILTERS:
        raise ValueError('Неизвестный быстрый фильтр экспорта.')
    attempt_filter = quick in http_outcomes.ATTEMPT_FILTERS
    reference_filter = quick if quick in http_outcomes.REFERENCE_FILTERS else None
    cfg = json.loads(config[0])
    reputation_policy = cfg.get('reputation', {})
    strict = bool(reputation_policy.get('strict', False))
    # A minimum anonymity level only applies to profiles that asked a judge.
    if not cfg.get('anonymity'):
        min_anonymity = 'any'
    else:
        # Defect 13: a level asked of an export without a judge is not a
        # preference, it is an unprovable claim.  `probes.require_anonymity`
        # owns the rule; the old behaviour silently dropped the requirement and
        # wrote the rows out as if the user had got what they asked for.
        from ..checks import probes
        judge_url = str((cfg.get('anonymity') or {}).get('judge_url') or '').strip()
        probes.require_anonymity(min_anonymity,
                                 probes.validate_judge_spec({'url': judge_url} if judge_url else None))
    if local_override is False:
        active_denylist = None
    elif local_override is True or reputation_policy.get('local_enabled', True):
        active_denylist = denylist
    else:
        active_denylist = None
    if active_denylist is not None and active_denylist.error:
        raise ValueError('Не удалось прочитать локальный denylist; экспорт остановлен.')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    published_at = time.time()
    collection_id = ensure_collection(db, collection_id)
    access = as_access(access)
    max_age_seconds = float(max_age_seconds if max_age_seconds else MIN_FRESHNESS_SECONDS)
    countries = frozenset(countries or ())
    network_id = snapshot_network(cfg)
    # F08 parity: the export now filters with the *same* criterion object the
    # GUI and the API build, so `basis=exit`, the deliberate "never here" set
    # and the three `unknown` policies mean the same thing on every surface.
    # Before this only `basis=endpoint` with an include list was expressible,
    # and the export dropped a row the table kept (or the other way round).
    criterion = country_criterion(countries, country_exclude, country_basis, country_unknown)
    policy = core.Policy(
        max_age_seconds=max_age_seconds, min_success=policy_min_success(min_success),
        min_anonymity=min_anonymity, strict=strict, protocol=protocol or None,
        countries=countries, max_latency_ms=max_latency,
        country_criterion=criterion, exit_country_of=country_of,
        exclude_hosting=bool(exclude_hosting),
        denied=frozenset(active_denylist.proxies) if active_denylist is not None else frozenset(),
        deny_match=active_denylist.match if active_denylist is not None else None,
        protocol_of=proxy_protocol, country_of=country_of,
        hosting_of=(lambda proxy: is_hosting(proxy, provider_of)) if exclude_hosting else None)
    scope = core.Scope(collection_id, profile, int(profile_revision or 1), network_id)
    export_scope = exportsvc.ExportScope(identity=scope, protocol=protocol or 'all',
                                         countries=tuple(sorted(countries)),
                                         exclude_hosting=bool(exclude_hosting), query=query, quick=quick,
                                         selection=tuple(sorted(selection_requested or ())),
                                         top=int(top or 0))
    kind = 'diagnostic' if diagnostic else ('selection' if selection_requested is not None else 'published')

    local_filtered = 0
    source_checks = []
    source_quality = {}
    status_counts = {'clean': 0, 'listed': 0, 'unknown': 0, 'local_denied': 0}
    anonymity_counts = {}
    breakdown = {'protocols': {}, 'countries': {}}
    if sort not in EXPORT_ORDERS:
        raise ValueError('Неизвестный порядок сортировки экспорта.')
    top = top or 0

    def measurements():
        for row, member in _export_measurements(db, profile, compact, collection_id, _sample_spans,
                                               need_attempts=attempt_filter, reference_filter=reference_filter):
            # Source health includes every valid measurement, independently
            # of the active filters. Keep only the address and this verdict.
            source_checks.append((row['proxy'], int(result_allowed(row, min_success))))
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            level = (row.get('anonymity') or {}).get('level')
            if level:
                anonymity_counts[level] = anonymity_counts.get(level, 0) + 1
            # A saved success is historical evidence, not proof that this
            # address is still in the collection at publication time.
            if member or (legacy_public and not row.get('job_id')):
                yield row

    # Pin row IDs between ranking and restoring attempts. Release the read
    # snapshot before rendering or publishing, preserving a caller transaction.
    db.execute('SAVEPOINT export_selection')
    try:
        scope_candidates = db.execute(
            'SELECT COUNT(*) FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
            'WHERE m.collection_id=?', (collection_id,)).fetchone()[0]
        compact = bool(query or quick or selection_requested is not None
                       or (top > 0 and (not scope_candidates or top < scope_candidates)))
        candidate_count = db.execute('SELECT COUNT(*) FROM candidates').fetchone()[0]
        # Older result-only stores have no catalogue at all. Never extend
        # that compatibility path to a named collection or a live scan.
        legacy_public = (collection_id == schema.PUBLIC_COLLECTION_ID and not run_state
                         and not candidate_count and not scope_candidates
                         and db.execute('SELECT 1 FROM membership LIMIT 1').fetchone() is None)
        selection = core.select(measurements(), scope, access, policy, published_at, published_at=published_at)
        stored_checked = len(source_checks)
        # A small profile may be backed by a much larger shared catalogue.
        # For dense reads one sequential scan costs less than many lookups.
        addresses = (p for p, _ in source_checks) if stored_checked * 2 < candidate_count else None
        sources = source_map(db, proxies=addresses)
        for proxy, source_passed in source_checks:
            for source in (_source_values(sources.get(proxy)) or ('unknown',)):
                quality = source_quality.setdefault(source, {'checked': 0, 'passed': 0})
                quality['checked'] += 1
                quality['passed'] += source_passed
        source_checks.clear()
        passed = len(selection.admitted)
        eligible = []
        selection_eligible = set()
        for row in selection.admitted:
            proxy = row.get('proxy', '')
            if quick == 'clean' and reputation_status(row) != 'clean':
                continue
            if quick == 'speed':
                speed = row.get('speed')
                mbps = speed.get('mbps', row.get('mbps')) if isinstance(speed, dict) else row.get('mbps')
                if mbps is None or not mbps > 0:
                    continue
            if quick == 'http' and proxy_protocol(proxy) not in ('http', 'https'):
                continue
            if attempt_filter and not http_outcomes.matches(row, quick):
                continue
            if reference_filter:
                included = row.pop(_EXPORT_REFERENCE, None)
                if not (included if included is not None else http_outcomes.matches(row, quick)):
                    continue
            if query and query not in proxy.lower():
                continue
            if selection_requested is not None and proxy not in selection_requested:
                continue
            if active_denylist is not None and active_denylist.match(proxy):
                local_filtered += 1
                continue
            if selection_requested is not None:
                selection_eligible.add(proxy)
            eligible.append(row)

        # Only the recommended order needs family counts before taking a slice.
        limited = 0 < top < len(eligible)
        winners = eligible
        if limited and sort != 'recommended':
            winners = _top_export_rows(eligible, top, sort, min_success)
        proxies = (r['proxy'] for r in winners) if len(winners) * 2 < max(candidate_count, stored_checked) else None
        listed = listed_counts(db, proxies=proxies)
        recommended = recommender(source_quality, listed, sources, min_success)
        if limited and sort == 'recommended':
            winners = _top_export_rows(eligible, top, sort, min_success, recommended)
        if compact:
            _restore_export_details(db, profile, winners)
    finally:
        db.execute('RELEASE export_selection')

    # The breakdown describes every match before the cap. Only exported
    # rows need the remaining derived fields and offline provider lookup.
    selected = []
    for row in winners:
        proxy = row['proxy']
        published_row = dict(row)
        verdict = row.get('reputation') if isinstance(row.get('reputation'), dict) else {}
        dnsbl = verdict.get('dnsbl') if isinstance(verdict.get('dnsbl'), list) else []
        published_row['reputation_status'] = reputation_status(row)
        published_row['reputation_sources'] = ','.join(item.get('zone', '') for item in dnsbl
                                                       if isinstance(item, dict) and item.get('status') == 'listed')
        published_row['country'] = row_country(row, country_of) or ''
        published_row['exit_ip'] = core.exit_address_of_row(row)
        published_row['listed_in'] = listed.get(proxy, 1)
        published_row['source_keys'] = list(_source_values(sources.get(proxy)))
        published_row['recommended'] = recommended(row)
        published_row['exit_country'] = core.row_exit_country(row, policy) or ''
        provider = (provider_of(proxy) if provider_of else None) or {}
        published_row['asn'] = provider.get('asn')
        published_row['provider'] = provider.get('org')
        published_row['hosting'] = provider.get('hosting')
        history = row_history(row, min_success)
        published_row['checks'] = history['checks']
        published_row['passes'] = history['passes']
        published_row['mbps'] = (row.get('speed') or {}).get('mbps') if isinstance(row.get('speed'), dict) else None
        # An access identity is published only when it points at a credential.
        # The credential-free public identity is how the row
        # was *measured*; carrying it as an access reference would make every
        # plain proxy look password-protected and the compatibility report would
        # drop it from PAC, Clash and sing-box.  The stored row keeps it either
        # way, so re-admitting the measurement still matches the scope.
        if not (row.get('access_ref') or row.get('credentials_state') == 'reference'):
            published_row.pop('access_id', None)
            published_row.pop('access_revision', None)
        selected.append(published_row)
    if not limited:
        selected = sort_rows(selected, sort)

    def count_match(proxy, country):
        for group, value in (('protocols', proxy_protocol(proxy)), ('countries', country or '??')):
            breakdown[group][value] = breakdown[group].get(value, 0) + 1

    for row in selected:
        count_match(row['proxy'], row['country'])
    if limited:
        returned = {id(row) for row in winners}
        for row in eligible:
            if id(row) not in returned:
                count_match(row['proxy'], row_country(row, country_of))
    elif top:
        selected = selected[:top]

    run_state = dict(run_state or {})
    if not run_state:
        run_state = dict(state='complete' if stored_checked == scope_candidates else 'partial',
                         stop_reason='complete' if stored_checked == scope_candidates else 'stopped',
                         checked=stored_checked, scope_candidates=scope_candidates, passed=passed)
    if selection.state != core.SELECTION_COMPLETE:
        # The state describes the set, not the sweep: nothing matched is
        # "empty", everything expired is "stale", and a set that lost members
        # is "partial".  Calling all three "complete" is what made one dead
        # address indistinguishable from a finished run.
        run_state['state'] = selection.state
        run_state.setdefault('state_detail', selection.state_detail)
        run_state.setdefault('stop_reason', 'complete')
    run_state.setdefault('checked', stored_checked)
    run_state.setdefault('scope_candidates', scope_candidates)
    run_state.setdefault('passed', passed)
    run_state['candidates'] = candidate_count
    run_state['local_filtered'] = local_filtered

    options = exportsvc.ExportOptions(sort=sort, top=int(top or 0), credentials=credentials,
                                      client_target=client_target, client_binary=client_binary,
                                      keep_generations=EXPORT_GENERATION_RETENTION,
                                      published_at=published_at, set_ttl_seconds=max_age_seconds)
    extra = dict(
        targets=[dict(name=t.get('name', ''), url=public_url(t['url'])) for t in cfg.get('targets', [])],
        request_profile=cfg.get('request_profile', 'workbench'),
        request_profile_digest=cfg.get('request_profile_digest', ''),
        reputation=dict(reputation_policy, counts=status_counts),
        anonymity=dict(enabled=bool(cfg.get('anonymity')), min_level=min_anonymity, counts=anonymity_counts),
        network_id=network_id,
        source_quality=source_quality, source_health_basis='fresh_profile_checks',
        breakdown=breakdown, watch_minutes=float(watch_minutes),
        min_success=min_success, protocol=protocol, max_latency=max_latency,
        countries=list(countries or ()), exclude_hosting=bool(exclude_hosting and provider_of),
        query=query, quick=quick, sort=sort, top=int(top or 0))
    # The reader must be able to recheck this generation offline, using the
    # recorded countries even if the local GeoIP database changes later.
    if criterion.active and (criterion.basis != 'endpoint' or criterion.unknown != 'exclude' or criterion.exclude):
        extra['country_filter'] = dict(basis=criterion.basis, unknown=criterion.unknown,
                                       exclude=list(criterion.exclude))
    if run_state.get('open_network'):
        extra['open_network'] = run_state['open_network']
    artifact = exportsvc.write_snapshot(directory, selected, scope=export_scope, options=options,
                                        kind=kind, policy=policy, selection=selection, now=published_at,
                                        run_state=run_state, extra=extra, grant=secret_grant,
                                        denylist_digest=active_denylist.digest if active_denylist is not None else None)
    report = artifact.status.as_dict()
    report['exported'] = len(selected)
    # ``complete`` answers a different question from ``state``: it says the run
    # covered its whole scope.  A sweep that finished and rejected a few rows is
    # still complete -- conflating the two is what made "everything expired" and
    # "every check finished" look alike.
    report['complete'] = bool(
        run_state.get('state') in (core.SELECTION_COMPLETE, core.SELECTION_PARTIAL)
        and int(run_state.get('checked') or 0) >= int(run_state.get('scope_candidates') or 0)
        and not report.get('stale'))
    report['selection_requested'] = len(selection_requested) if selection_requested is not None else 0
    report['selection_exported'] = len(selected) if selection_requested is not None else 0
    report['selection_missing'] = sorted(selection_requested - selection_eligible) if selection_requested is not None else []
    report['selection_truncated'] = max(0, len(selection_eligible) - len(selected)) if selection_requested is not None else 0
    report['kind'] = kind
    report['directory'] = str(artifact.directory)
    report['files'] = list(artifact.files)
    try:
        exportsvc.record_artifact(db, artifact)
        db.commit()
    except sqlite3.Error:
        # The artifact is already on disk; refusing to publish because the
        # bookkeeping table is unavailable would lose the user's work.
        db.rollback()
    # Only a published run may repoint an already connected client.  A selected
    # slice, a top-N cut and a search result are files the user downloads; they
    # never move the active pool, and they never touch ``last-profile.txt``.
    # ``exportsvc.publish`` refuses a
    # selection outright -- the branch below exists so a published run still
    # gets the legacy compatibility files and the pointer in one rollback-safe
    # step.
    pointer_name = exportsvc.DIAGNOSTIC_POINTER_NAME if diagnostic else exportsvc.POINTER_NAME
    profile_path = Path(active_profile_path) if active_profile_path and not diagnostic else None
    if kind == 'selection':
        pass
    elif not diagnostic:
        _publish_legacy_files(directory, artifact.directory, artifact.files, report,
                              before_commit=lambda: exportsvc.publish(artifact, directory, confirm=True,
                                                                     pointer_name=pointer_name))
    else:
        exportsvc.publish(artifact, directory, confirm=True, pointer_name=pointer_name)

    if profile_path is not None:
        try:
            profile_path.parent.mkdir(parents=True, exist_ok=True)
            atomic(profile_path, profile + '\n')
        except OSError:
            # The pointer already moved; failing the whole export here would hide
            # a published generation behind an error.
            pass
    return report


def sort_rows(rows, order):
    """Order rows exactly as the SQL statement of the same name used to.

    The published order is part of the artifact's contract (``recommended``
    first, quality next), so it is applied here in one place instead of being
    left to a temporary SQLite table.
    """
    return sorted(rows, key=_row_order(order))


def _row_order(order):
    keys = {
        'quality': lambda row: (-(row.get('score') or 0), row.get('latency_ms') if row.get('latency_ms') is not None else math.inf, row.get('proxy') or ''),
        'speed': lambda row: (row.get('latency_ms') if row.get('latency_ms') is not None else math.inf, -(row.get('reliability') or 0), row.get('proxy') or ''),
        'stability': lambda row: (row.get('jitter_ms') if row.get('jitter_ms') is not None else math.inf, row.get('latency_ms') if row.get('latency_ms') is not None else math.inf, row.get('proxy') or ''),
        'uptime': lambda row: (-(uptime_of(row)), -(row.get('checks') or 0), -(row.get('score') or 0), row.get('proxy') or ''),
        # The published order is ``bandwidth IS NULL`` ascending, so an
        # unmeasured speed sorts last -- the same order the SQL statement gave.
        'bandwidth': lambda row: (1 if row.get('mbps') is None else 0, -(row.get('mbps') or 0), -(row.get('score') or 0), row.get('proxy') or ''),
        'recommended': lambda row: (-(row.get('recommended') or 0), -(row.get('score') or 0), row.get('proxy') or ''),
    }
    return keys.get(order, keys['quality'])


def uptime_of(row):
    checks = row.get('checks') or 0
    return (row.get('passes') or 0) / checks if checks else 0.0
