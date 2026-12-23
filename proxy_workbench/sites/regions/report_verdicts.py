"""Evaluate regional evidence and aggregate port verdicts by country.

Work on validated rows and explicit timestamps only. The caller handles
browser bindings and removes local names and port numbers before export.
"""
from __future__ import annotations

from proxy_workbench.proxies.own import owned_chain
from . import qa as region_qa
from .report_inputs import MAX_COUNTRIES, MAX_PORTS, MIN_COUNTRIES, RegionReportError


MAX_CLOCK_SKEW_S = 60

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
