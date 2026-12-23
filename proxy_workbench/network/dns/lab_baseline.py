"""Reliability recommendation, scenario condition reporting and baseline regression for dns_lab."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import statistics


MAX_BASELINE_BYTES = 128 * 1024
MIN_COMPARISON_SAMPLES = 2
LATENCY_TIE_ABS_MS = 1.0
LATENCY_TIE_REL = 0.05
STABILITY_TIE_ABS_MS = 1.0
STABILITY_TIE_REL = 0.10
PRIORITY_ORDER = ('correctness', 'unexpected_failures', 'common_latency', 'stability')

KNOWN_OUTCOMES = frozenset({
    'match', 'malformed', 'id_mismatch', 'not_response', 'opcode_mismatch',
    'truncated', 'question_mismatch', 'rcode_mismatch', 'answer_mismatch',
    'oversized', 'timeout', 'budget_exhausted', 'unreachable', 'network_error',
    'certificate_error', 'tls_error', 'http_status', 'http_media_type', 'http_framing',
})
MISMATCH_OUTCOMES = frozenset({'rcode_mismatch', 'answer_mismatch'})
TLS_OUTCOMES = frozenset({'certificate_error', 'tls_error'})
HTTP_OUTCOMES = frozenset({'http_status', 'http_media_type', 'http_framing'})
PROTOCOL_OUTCOMES = frozenset({
    'malformed', 'id_mismatch', 'not_response', 'opcode_mismatch',
    'question_mismatch', 'oversized',
})
CONNECTIVITY_OUTCOMES = frozenset({'unreachable', 'network_error'})
UNEXPECTED_FAILURE_OUTCOMES = frozenset({
    'timeout', 'unreachable', 'network_error', 'malformed', 'id_mismatch',
    'not_response', 'opcode_mismatch', 'question_mismatch', 'oversized',
    'certificate_error', 'tls_error', 'http_status', 'http_media_type', 'http_framing',
})
RECOMMENDATION_STATUSES = frozenset({
    'recommended', 'tie', 'no_eligible_transport', 'insufficient_data',
})

_RCODE_RE = re.compile(r'RCODE(?:[0-9]|1[0-5])\Z')
_CASE_ROW_KEYS = frozenset({
    'index', 'type', 'expected_rcode', 'expected_count', 'attempts', 'matched',
    'outcomes', 'tcp_fallback_outcomes', 'observed_rcodes', 'latency_ms',
})
_TRANSPORT_SUMMARY_KEYS = frozenset({
    'sent', 'tcp_fallbacks', 'outcomes', 'warnings', 'queries', 'matched',
    'failed', 'timeouts', 'latency_ms', 'paired_latency_ms', 'mismatched', 'missing',
})
_TOP_SUMMARY_KEYS = frozenset({'queries', 'sent', 'matched', 'failed', 'mismatched', 'missing'})
_LATENCY_KEYS = frozenset({'samples', 'median', 'p95', 'min', 'max'})
_ALLOWED_REPORT_KEYS = frozenset({
    'version', 'mode', 'rounds', 'transports', 'summary', 'verdict',
    'run_conditions', 'recommendation', 'case_conditions', 'baseline_comparison',
})


def _lab():
    from . import lab as dns_lab
    return dns_lab


def _is_int(value):
    return type(value) is int


def _is_num(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        # JSON integers can exceed the range used for latency arithmetic.
        return False


def _reject_constant(_):
    raise _lab().LabInputError('invalid_baseline')


def unexpected_failure_count(transport_name, outcomes):
    """Count unexpected transport, timeout, TLS, HTTP or protocol failures."""
    total = sum(count for code, count in outcomes.items() if code in UNEXPECTED_FAILURE_OUTCOMES)
    if transport_name != 'udp':
        total += outcomes.get('truncated', 0)
    return total


def build_run_conditions(cases, rounds, timeout, qps):
    """Return anonymous task and timing parameters for compatibility checks."""
    return {
        'rounds': rounds,
        'timeout_s': round(float(timeout), 6),
        'qps': round(float(qps), 6),
        'case_count': len(cases),
        'case_profile': [
            {
                'index': index,
                'type': case.qtype,
                'expected_rcode': case.rcode,
                'expected_count': len(case.addresses),
            }
            for index, case in enumerate(cases)
        ],
    }


def _stability_metrics(samples, latency_summary):
    if latency_summary['samples'] < 2:
        return {
            'measurable': False,
            'tail_spread_ms': None,
            'stdev_ms': None,
            'range_ms': None,
        }
    tail_spread = round(latency_summary['p95'] - latency_summary['median'], 3)
    range_ms = round(latency_summary['max'] - latency_summary['min'], 3)
    stdev_ms = None if samples is None or len(samples) < 2 else round(statistics.pstdev(samples), 3)
    return {
        'measurable': True,
        'tail_spread_ms': tail_spread,
        'stdev_ms': stdev_ms,
        'range_ms': range_ms,
    }


def build_case_conditions(reports, cases, rounds, trace=None):
    """Summarize observed conditions for each scenario across all four transports."""
    lab = _lab()
    rows = []
    for index, case in enumerate(cases):
        passing = []
        degraded = []
        failing = []
        timed_out = []
        budget_exhausted = []
        per_transport = {}
        all_outcomes = set()

        for name in lab.COMPARISON:
            row = reports[name]['cases'][index]
            attempts = row['attempts']
            matched = row['matched']
            failed = attempts - matched
            outcomes = dict(row['outcomes'])
            all_outcomes.update(outcomes)
            mismatched = sum(outcomes.get(code, 0) for code in MISMATCH_OUTCOMES)
            missing = failed - mismatched
            timeouts = outcomes.get('timeout', 0)
            exhausted = outcomes.get('budget_exhausted', 0)
            unexpected = unexpected_failure_count(name, outcomes)
            complete = (matched == attempts and attempts > 0 and exhausted == 0)

            if complete:
                passing.append(name)
            elif matched > 0:
                degraded.append(name)
            else:
                failing.append(name)
            if timeouts > 0:
                timed_out.append(name)
            if exhausted > 0:
                budget_exhausted.append(name)

            per_transport[name] = {
                'attempts': attempts,
                'matched': matched,
                'failed': failed,
                'mismatched': mismatched,
                'missing': missing,
                'timeouts': timeouts,
                'budget_exhausted': exhausted,
                'unexpected_failures': unexpected,
                'complete': complete,
                'outcomes': outcomes,
            }

        if trace is not None:
            paired_samples = sum(
                1 for _, idx, matches in trace
                if idx == index and len(matches) == len(lab.COMPARISON)
            )
            eligible_common_samples = (
                sum(1 for _, idx, matches in trace if idx == index and all(t in matches for t in passing))
                if len(passing) >= 2 else (rounds if len(passing) == 1 else 0)
            )
        else:
            if any(per_transport[t]['matched'] == 0 for t in lab.COMPARISON):
                paired_samples = 0
            elif len(passing) == len(lab.COMPARISON):
                paired_samples = rounds
            elif rounds == 1:
                paired_samples = 1
            else:
                paired_samples = min(per_transport[t]['matched'] for t in lab.COMPARISON)
            eligible_common_samples = rounds if passing else 0

        fastest = None
        if not budget_exhausted:
            if len(passing) == 1:
                fastest = passing[0]
            elif len(passing) >= 2:
                medians = {}
                for name in passing:
                    if trace is not None:
                        series = [
                            matches[name] for _, idx, matches in trace
                            if idx == index and all(t in matches for t in passing)
                        ]
                        medians[name] = lab._latency(series)['median']
                    else:
                        medians[name] = reports[name]['cases'][index]['latency_ms']['median']
                if all(medians[name] is not None for name in passing):
                    best = min(medians[name] for name in passing)
                    margin = max(LATENCY_TIE_ABS_MS, LATENCY_TIE_REL * best)
                    contenders = [name for name in passing if (medians[name] - best) <= margin]
                    if len(contenders) == 1:
                        fastest = contenders[0]

        if budget_exhausted:
            status = 'incomplete'
        elif len(passing) == len(lab.COMPARISON):
            status = 'all_pass'
        elif passing:
            status = 'partial_pass'
        else:
            status = 'none_pass'

        conditions = []
        if status == 'all_pass':
            conditions.append('all_transports_matched')
        if reports['udp']['cases'][index]['outcomes'].get('truncated', 0) > 0:
            conditions.append('udp_truncated')
        if set(passing) == {'tcp', 'dot', 'doh'}:
            conditions.append('stream_only_matched')
        if passing and set(passing) <= {'udp', 'tcp'}:
            conditions.append('plaintext_only_matched')
        if passing and set(passing) <= {'dot', 'doh'}:
            conditions.append('encrypted_only_matched')
        if timed_out:
            conditions.append('timeout_observed')
        if budget_exhausted:
            conditions.append('budget_exhausted')
        if any(reports[t]['cases'][index]['outcomes'].keys() & TLS_OUTCOMES for t in ('dot', 'doh')):
            conditions.append('tls_failure')
        if reports['doh']['cases'][index]['outcomes'].keys() & HTTP_OUTCOMES:
            conditions.append('http_failure')
        if all_outcomes & MISMATCH_OUTCOMES:
            conditions.append('answer_divergence')
        if (all_outcomes & PROTOCOL_OUTCOMES) or any(
            reports[t]['cases'][index]['outcomes'].get('truncated', 0) > 0
            for t in ('tcp', 'dot', 'doh')
        ):
            conditions.append('protocol_error')
        if all_outcomes & CONNECTIVITY_OUTCOMES:
            conditions.append('unreachable')
        if degraded:
            conditions.append('intermittent_failure')
        if paired_samples == 0:
            conditions.append('not_paired_comparable')
        if not passing:
            conditions.append('no_passing_transport')

        rows.append({
            'index': index,
            'type': case.qtype,
            'expected_rcode': case.rcode,
            'expected_count': len(case.addresses),
            'status': status,
            'conditions': sorted(conditions),
            'passing_transports': passing,
            'degraded_transports': degraded,
            'failing_transports': failing,
            'timed_out_transports': timed_out,
            'budget_exhausted_transports': budget_exhausted,
            'paired_samples': paired_samples,
            'eligible_common_samples': eligible_common_samples,
            'comparable': paired_samples > 0,
            'fastest_passing_transport': fastest,
            'transports': per_transport,
        })
    return rows


def recommend_transport(reports, cases, rounds, trace=None):
    """Select the most reliable transport or report a tie/insufficient data."""
    lab = _lab()
    stats = {}
    eligible = []

    for name in lab.COMPARISON:
        summary = reports[name]['summary']
        outcomes = summary['outcomes']
        queries = summary['queries']
        sent = summary['sent']
        matched = summary['matched']
        failed = summary['failed']
        mismatched = summary['mismatched']
        missing = summary['missing']
        timeouts = summary['timeouts']
        exhausted = outcomes.get('budget_exhausted', 0)
        truncated = outcomes.get('truncated', 0)
        unexpected = unexpected_failure_count(name, outcomes)
        is_eligible = (
            queries > 0 and matched == queries and failed == 0 and mismatched == 0
            and missing == 0 and timeouts == 0 and exhausted == 0
            and unexpected == 0 and sent == queries
        )
        reasons = sorted(code for code in outcomes if code != 'match')
        if sent < queries and 'incomplete_sent' not in reasons:
            reasons.append('incomplete_sent')
            reasons.sort()
        if is_eligible:
            eligible.append(name)
        stats[name] = {
            'queries': queries,
            'sent': sent,
            'matched': matched,
            'failed': failed,
            'mismatched': mismatched,
            'missing': missing,
            'timeouts': timeouts,
            'budget_exhausted': exhausted,
            'truncated': truncated,
            'unexpected_failures': unexpected,
            'correctness_rate': round(matched / queries, 4) if queries else 0.0,
            'availability_rate': round((queries - missing) / queries, 4) if queries else 0.0,
            'eligible': is_eligible,
            'ineligible_reasons': reasons,
        }

    timeouts_info = {
        'total': sum(stats[name]['timeouts'] for name in lab.COMPARISON),
        'transports_affected': [name for name in lab.COMPARISON if stats[name]['timeouts'] > 0],
        'by_transport': {
            name: {
                'count': stats[name]['timeouts'],
                'rate': round(stats[name]['timeouts'] / stats[name]['queries'], 4)
                if stats[name]['queries'] else 0.0,
                'affected_cases': [
                    row['index'] for row in reports[name]['cases']
                    if row['outcomes'].get('timeout', 0) > 0
                ],
            }
            for name in lab.COMPARISON
        },
    }

    common_latency = {}
    common_series = {}
    common_scope = {}
    for name in lab.COMPARISON:
        if trace is not None:
            if stats[name]['eligible'] and eligible:
                series = [
                    matches[name] for _, _, matches in trace
                    if all(item in matches for item in eligible)
                ]
                scope = 'eligible_common'
            else:
                series = [
                    matches[name] for _, _, matches in trace
                    if len(matches) == len(lab.COMPARISON)
                ]
                scope = 'all_four_paired'
            common_series[name] = series
            common_latency[name] = lab._latency(series)
        else:
            common_series[name] = None
            if stats[name]['eligible']:
                common_latency[name] = dict(reports[name]['summary']['latency_ms'])
                scope = 'eligible_common'
            else:
                common_latency[name] = dict(reports[name]['summary']['paired_latency_ms'])
                scope = 'all_four_paired'
        common_scope[name] = scope if common_latency[name]['samples'] > 0 else 'none'

    stability = {
        name: _stability_metrics(common_series[name], common_latency[name])
        for name in lab.COMPARISON
    }

    all_four_paired_samples = reports[lab.COMPARISON[0]]['summary']['paired_latency_ms']['samples']
    eligible_common_samples = (
        min(common_latency[name]['samples'] for name in eligible) if eligible else 0
    )
    budget_exhausted_transports = [
        name for name in lab.COMPARISON if stats[name]['budget_exhausted'] > 0
    ]
    budget_exhausted_total = sum(stats[name]['budget_exhausted'] for name in lab.COMPARISON)
    unmeasured_transports = [
        name for name in lab.COMPARISON
        if stats[name]['sent'] == 0 or reports[name]['summary']['latency_ms']['samples'] == 0
    ]
    ineligible_transports = {
        name: stats[name]['ineligible_reasons']
        for name in lab.COMPARISON if not stats[name]['eligible']
    }
    if trace is not None:
        uncomparable_cases = [
            index for index in range(len(cases))
            if not any(idx == index and len(matches) == len(lab.COMPARISON) for _, idx, matches in trace)
        ]
    else:
        uncomparable_cases = [
            index for index in range(len(cases))
            if any(reports[name]['cases'][index]['matched'] == 0 for name in lab.COMPARISON)
        ]

    total_queries = stats[lab.COMPARISON[0]]['queries']
    uncomparable_reasons = []
    if budget_exhausted_total > 0:
        uncomparable_reasons.append('budget_exhausted')
    if not eligible:
        uncomparable_reasons.append('no_eligible_transport')
    elif len(eligible) == 1:
        uncomparable_reasons.append('only_one_eligible_transport')
    if len(eligible) >= 2 and eligible_common_samples < MIN_COMPARISON_SAMPLES:
        uncomparable_reasons.append('insufficient_common_samples')
    if all_four_paired_samples < total_queries:
        uncomparable_reasons.append('not_all_transports_paired')
    if rounds == 1 and len(cases) == 1:
        uncomparable_reasons.append('single_sample_run')

    uncomparable_info = {
        'all_four_paired_samples': all_four_paired_samples,
        'eligible_common_samples': eligible_common_samples,
        'min_required_samples': MIN_COMPARISON_SAMPLES,
        'budget_exhausted_total': budget_exhausted_total,
        'budget_exhausted_transports': budget_exhausted_transports,
        'unmeasured_transports': unmeasured_transports,
        'ineligible_transports': ineligible_transports,
        'uncomparable_cases': uncomparable_cases,
        'reasons': uncomparable_reasons,
    }

    tied_transports = []
    decided_by = None
    recommended = None
    reasons = []

    if budget_exhausted_total > 0:
        status = 'insufficient_data'
        reasons.append('budget_exhausted')
    elif not eligible:
        status = 'no_eligible_transport'
        reasons.append('no_transport_completed_all_cases')
    elif len(eligible) == 1:
        status = 'recommended'
        recommended = eligible[0]
        decided_by = 'correctness'
        reasons.append('only_eligible_transport')
        if rounds == 1:
            reasons.append('single_round')
    elif eligible_common_samples < MIN_COMPARISON_SAMPLES or any(
        common_latency[name]['median'] is None for name in eligible
    ):
        status = 'insufficient_data'
        reasons.append('insufficient_common_samples')
    else:
        best_med = min(common_latency[name]['median'] for name in eligible)
        lat_margin = max(LATENCY_TIE_ABS_MS, LATENCY_TIE_REL * best_med)
        lat_contenders = [
            name for name in eligible
            if (common_latency[name]['median'] - best_med) <= lat_margin
        ]
        if len(lat_contenders) == 1:
            status = 'recommended'
            recommended = lat_contenders[0]
            decided_by = 'common_latency'
            reasons.append('lowest_common_latency')
        else:
            best_spread = min(stability[name]['tail_spread_ms'] for name in lat_contenders)
            spread_margin = max(STABILITY_TIE_ABS_MS, STABILITY_TIE_REL * best_spread)
            spread_contenders = [
                name for name in lat_contenders
                if (stability[name]['tail_spread_ms'] - best_spread) <= spread_margin
            ]
            if len(spread_contenders) == 1:
                status = 'recommended'
                recommended = spread_contenders[0]
                decided_by = 'stability'
                reasons.append('latency_tied_lowest_tail_spread')
            elif all(stability[name]['stdev_ms'] is not None for name in spread_contenders):
                best_stdev = min(stability[name]['stdev_ms'] for name in spread_contenders)
                stdev_margin = max(STABILITY_TIE_ABS_MS, STABILITY_TIE_REL * best_stdev)
                stdev_contenders = [
                    name for name in spread_contenders
                    if (stability[name]['stdev_ms'] - best_stdev) <= stdev_margin
                ]
                if len(stdev_contenders) == 1:
                    status = 'recommended'
                    recommended = stdev_contenders[0]
                    decided_by = 'stability'
                    reasons.append('latency_tied_lowest_jitter')
                else:
                    status = 'tie'
                    tied_transports = stdev_contenders
                    reasons.append('latency_and_stability_tied')
            else:
                status = 'tie'
                tied_transports = spread_contenders
                reasons.append('latency_and_stability_tied')

    def _rank_key(name):
        item = stats[name]
        lat = common_latency[name]['median']
        spread = stability[name]['tail_spread_ms']
        stdev = stability[name]['stdev_ms']
        return (
            0 if item['eligible'] else 1,
            -item['correctness_rate'],
            item['mismatched'],
            item['unexpected_failures'],
            0 if lat is not None else 1,
            lat if lat is not None else float('inf'),
            spread if spread is not None else float('inf'),
            stdev if stdev is not None else float('inf'),
            lab.COMPARISON.index(name),
        )

    ordered = sorted(lab.COMPARISON, key=_rank_key)
    ranking = []
    for position, name in enumerate(ordered, start=1):
        item = stats[name]
        ranking.append({
            'rank': position,
            'transport': name,
            'eligible': item['eligible'],
            'correctness_rate': item['correctness_rate'],
            'availability_rate': item['availability_rate'],
            'matched': item['matched'],
            'queries': item['queries'],
            'mismatched': item['mismatched'],
            'missing': item['missing'],
            'timeouts': item['timeouts'],
            'budget_exhausted': item['budget_exhausted'],
            'truncated': item['truncated'],
            'unexpected_failures': item['unexpected_failures'],
            'common_scope': common_scope[name],
            'common_latency_ms': common_latency[name],
            'stability': stability[name],
            'ineligible_reasons': item['ineligible_reasons'],
        })

    return {
        'status': status,
        'recommended_transport': recommended,
        'tied_transports': tied_transports,
        'decided_by': decided_by,
        'priority_order': list(PRIORITY_ORDER),
        'reasons': reasons,
        'eligible_transports': eligible,
        'ranking': ranking,
        'timeouts': timeouts_info,
        'uncomparable': uncomparable_info,
        'tie_margins': {
            'latency_abs_ms': LATENCY_TIE_ABS_MS,
            'latency_rel': LATENCY_TIE_REL,
            'stability_abs_ms': STABILITY_TIE_ABS_MS,
            'stability_rel': STABILITY_TIE_REL,
            'min_common_samples': MIN_COMPARISON_SAMPLES,
        },
    }


def _validate_latency_block(block, max_samples):
    lab = _lab()
    if type(block) is not dict or set(block) != _LATENCY_KEYS:
        raise lab.LabInputError('invalid_baseline')
    samples = block['samples']
    if not _is_int(samples) or not 0 <= samples <= max_samples:
        raise lab.LabInputError('invalid_baseline')
    values = [block['min'], block['median'], block['p95'], block['max']]
    if samples == 0:
        if any(value is not None for value in values):
            raise lab.LabInputError('invalid_baseline')
        return
    if any(not _is_num(value) or value < 0 for value in values):
        raise lab.LabInputError('invalid_baseline')
    low, median, p95, high = values
    if not (low <= median <= p95 <= high):
        raise lab.LabInputError('invalid_baseline')


def _validate_outcomes_map(table, *, exact_total=None):
    lab = _lab()
    if type(table) is not dict:
        raise lab.LabInputError('invalid_baseline')
    total = 0
    for code, count in table.items():
        if code not in KNOWN_OUTCOMES or not _is_int(count) or count <= 0:
            raise lab.LabInputError('invalid_baseline')
        total += count
    if exact_total is not None and total != exact_total:
        raise lab.LabInputError('invalid_baseline')
    return total


def _validate_rcodes_map(table, max_total):
    lab = _lab()
    if type(table) is not dict:
        raise lab.LabInputError('invalid_baseline')
    total = 0
    for code, count in table.items():
        if type(code) is not str or (code not in lab.RCODES and not _RCODE_RE.match(code)):
            raise lab.LabInputError('invalid_baseline')
        if not _is_int(count) or count <= 0:
            raise lab.LabInputError('invalid_baseline')
        total += count
    if total > max_total:
        raise lab.LabInputError('invalid_baseline')


def validate_baseline_report(document):
    """Strictly validate an earlier compare report before trusting its counts."""
    lab = _lab()
    if type(document) is not dict:
        raise lab.LabInputError('invalid_baseline')
    required = {'version', 'mode', 'rounds', 'transports', 'summary', 'verdict'}
    if not required <= set(document) or set(document) - _ALLOWED_REPORT_KEYS:
        raise lab.LabInputError('invalid_baseline')
    if (not _is_int(document['version']) or document['version'] != lab.VERSION
            or document['mode'] != 'compare'
            or document['verdict'] not in ('pass', 'fail')):
        raise lab.LabInputError('invalid_baseline')
    rounds = document['rounds']
    if not _is_int(rounds) or not 1 <= rounds <= lab.MAX_ROUNDS:
        raise lab.LabInputError('invalid_baseline')

    transports = document['transports']
    if type(transports) is not dict or set(transports) != set(lab.COMPARISON):
        raise lab.LabInputError('invalid_baseline')

    profiles = {}
    paired_counts = set()
    agg_totals = {key: 0 for key in _TOP_SUMMARY_KEYS}

    for name in lab.COMPARISON:
        entry = transports[name]
        if type(entry) is not dict or set(entry) != {'cases', 'summary'}:
            raise lab.LabInputError('invalid_baseline')
        rows = entry['cases']
        if type(rows) is not list or not 1 <= len(rows) <= lab.MAX_CASES:
            raise lab.LabInputError('invalid_baseline')
        queries = len(rows) * rounds
        if queries * len(lab.COMPARISON) > lab.MAX_QUERIES:
            raise lab.LabInputError('invalid_baseline')

        row_outcomes_sum = {}
        matched_sum = 0
        samples_sum = 0
        profile = []

        for expected_idx, row in enumerate(rows):
            if type(row) is not dict or set(row) != _CASE_ROW_KEYS:
                raise lab.LabInputError('invalid_baseline')
            if (not _is_int(row['index']) or row['index'] != expected_idx
                    or type(row['type']) is not str or row['type'] not in lab.TYPES
                    or type(row['expected_rcode']) is not str or row['expected_rcode'] not in lab.EXPECTED_RCODES
                    or not _is_int(row['expected_count'])
                    or not 0 <= row['expected_count'] <= lab.MAX_ADDRESSES):
                raise lab.LabInputError('invalid_baseline')
            if row['expected_rcode'] == 'NXDOMAIN' and row['expected_count'] != 0:
                raise lab.LabInputError('invalid_baseline')
            if not _is_int(row['attempts']) or row['attempts'] != rounds:
                raise lab.LabInputError('invalid_baseline')
            if not _is_int(row['matched']) or not 0 <= row['matched'] <= rounds:
                raise lab.LabInputError('invalid_baseline')
            _validate_outcomes_map(row['outcomes'], exact_total=rounds)
            if row['outcomes'].get('match', 0) != row['matched']:
                raise lab.LabInputError('invalid_baseline')
            if type(row['tcp_fallback_outcomes']) is not dict or row['tcp_fallback_outcomes']:
                raise lab.LabInputError('invalid_baseline')
            _validate_rcodes_map(row['observed_rcodes'], rounds)
            _validate_latency_block(row['latency_ms'], rounds)

            for code, count in row['outcomes'].items():
                row_outcomes_sum[code] = row_outcomes_sum.get(code, 0) + count
            matched_sum += row['matched']
            samples_sum += row['latency_ms']['samples']
            profile.append((row['index'], row['type'], row['expected_rcode'], row['expected_count']))

        profiles[name] = profile
        summary = entry['summary']
        if type(summary) is not dict or set(summary) != _TRANSPORT_SUMMARY_KEYS:
            raise lab.LabInputError('invalid_baseline')
        _validate_outcomes_map(summary['outcomes'], exact_total=queries)
        if summary['outcomes'] != row_outcomes_sum:
            raise lab.LabInputError('invalid_baseline')
        if (not _is_int(summary['queries']) or summary['queries'] != queries
                or not _is_int(summary['tcp_fallbacks']) or summary['tcp_fallbacks'] != 0
                or not _is_int(summary['matched']) or summary['matched'] != matched_sum
                or not _is_int(summary['failed']) or summary['failed'] != queries - matched_sum):
            raise lab.LabInputError('invalid_baseline')
        exhausted = summary['outcomes'].get('budget_exhausted', 0)
        if not _is_int(summary['sent']) or not queries - exhausted <= summary['sent'] <= queries:
            raise lab.LabInputError('invalid_baseline')
        expected_mismatched = sum(summary['outcomes'].get(code, 0) for code in MISMATCH_OUTCOMES)
        if (not _is_int(summary['mismatched']) or summary['mismatched'] != expected_mismatched
                or not _is_int(summary['missing'])
                or summary['missing'] != summary['failed'] - expected_mismatched
                or not _is_int(summary['timeouts'])
                or summary['timeouts'] != summary['outcomes'].get('timeout', 0)):
            raise lab.LabInputError('invalid_baseline')
        warnings = summary['warnings']
        if (type(warnings) is not dict
                or set(warnings) != {'recursion_available', 'not_authoritative'}
                or any(not _is_int(v) or not 0 <= v <= queries for v in warnings.values())):
            raise lab.LabInputError('invalid_baseline')
        _validate_latency_block(summary['latency_ms'], queries)
        if summary['latency_ms']['samples'] != samples_sum:
            raise lab.LabInputError('invalid_baseline')
        _validate_latency_block(summary['paired_latency_ms'], matched_sum)
        paired_counts.add(summary['paired_latency_ms']['samples'])

        for key in _TOP_SUMMARY_KEYS:
            agg_totals[key] += summary[key]

    reference_profile = profiles[lab.COMPARISON[0]]
    if any(profiles[name] != reference_profile for name in lab.COMPARISON[1:]):
        raise lab.LabInputError('invalid_baseline')
    if len(paired_counts) != 1:
        raise lab.LabInputError('invalid_baseline')

    top_summary = document['summary']
    if type(top_summary) is not dict or set(top_summary) != _TOP_SUMMARY_KEYS:
        raise lab.LabInputError('invalid_baseline')
    if any(not _is_int(top_summary[key]) or top_summary[key] != agg_totals[key] for key in _TOP_SUMMARY_KEYS):
        raise lab.LabInputError('invalid_baseline')
    expected_verdict = 'fail' if top_summary['failed'] else 'pass'
    if document['verdict'] != expected_verdict:
        raise lab.LabInputError('invalid_baseline')

    if 'run_conditions' in document:
        rc = document['run_conditions']
        expected_rc_keys = {'rounds', 'timeout_s', 'qps', 'case_count', 'case_profile'}
        if type(rc) is not dict or set(rc) != expected_rc_keys:
            raise lab.LabInputError('invalid_baseline')
        if (not _is_int(rc['rounds']) or rc['rounds'] != rounds
                or not _is_num(rc['timeout_s'])
                or not lab.TIMEOUT_RANGE[0] <= rc['timeout_s'] <= lab.TIMEOUT_RANGE[1]
                or not _is_num(rc['qps'])
                or not lab.QPS_RANGE[0] <= rc['qps'] <= lab.QPS_RANGE[1]
                or not _is_int(rc['case_count']) or rc['case_count'] != len(reference_profile)
                or type(rc['case_profile']) is not list
                or len(rc['case_profile']) != len(reference_profile)):
            raise lab.LabInputError('invalid_baseline')
        for idx, (entry, expected) in enumerate(zip(rc['case_profile'], reference_profile)):
            if (type(entry) is not dict
                    or set(entry) != {'index', 'type', 'expected_rcode', 'expected_count'}
                    or not _is_int(entry['index']) or not _is_int(entry['expected_count'])
                    or (entry['index'], entry['type'], entry['expected_rcode'], entry['expected_count']) != expected
                    or entry['index'] != idx):
                raise lab.LabInputError('invalid_baseline')

    if 'recommendation' in document:
        rec = document['recommendation']
        if (type(rec) is not dict or type(rec.get('status')) is not str
                or rec['status'] not in RECOMMENDATION_STATUSES
                or 'recommended_transport' not in rec):
            raise lab.LabInputError('invalid_baseline')
        rec_t = rec['recommended_transport']
        if rec['status'] == 'recommended':
            if rec_t not in lab.COMPARISON:
                raise lab.LabInputError('invalid_baseline')
        elif rec_t is not None:
            raise lab.LabInputError('invalid_baseline')

    return document


def load_baseline_json(raw):
    """Parse and strictly validate raw JSON bytes of an earlier compare report."""
    lab = _lab()
    if type(raw) is not bytes:
        raise lab.LabInputError('invalid_baseline')
    if len(raw) > MAX_BASELINE_BYTES:
        raise lab.LabInputError('baseline_too_large')
    try:
        document = json.loads(
            raw.decode('utf-8'),
            object_pairs_hook=lab._unique,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise lab.LabInputError('invalid_baseline') from None
    return validate_baseline_report(document)


def load_baseline_file(path):
    """Read a regular local baseline JSON file safely within MAX_BASELINE_BYTES."""
    lab = _lab()
    if not isinstance(path, (str, os.PathLike)):
        raise lab.LabInputError('baseline_unreadable')
    raw_path = os.fspath(path)
    if type(raw_path) is not str or not raw_path or raw_path == '-' or raw_path.startswith(('//', '\\\\')):
        raise lab.LabInputError('baseline_unreadable')
    from proxy_workbench.vpn import distribution as vpn_distribution
    try:
        path = lab._local_path(raw_path)
        with vpn_distribution._read(path, private=False) as (handle, _):
            raw = handle.read(MAX_BASELINE_BYTES + 1)
    except (OSError, ValueError):
        raise lab.LabInputError('baseline_unreadable') from None
    return load_baseline_json(raw)


def _task_profile(report):
    lab = _lab()
    rows = report['transports'][lab.COMPARISON[0]]['cases']
    return [
        (row['index'], row['type'], row['expected_rcode'], row['expected_count'])
        for row in rows
    ]


def _pair(before, after, digits=None):
    if before is None or after is None:
        delta = None
    elif digits is None:
        delta = after - before
    else:
        delta = round(after - before, digits)
    return {'baseline': before, 'current': after, 'delta': delta}


def _transport_aggregates(report):
    lab = _lab()
    per_transport = {}
    totals = dict(
        queries=0, matched=0, failed=0, mismatched=0,
        missing=0, timeouts=0, budget_exhausted=0, unexpected_failures=0,
    )
    for name in lab.COMPARISON:
        summary = report['transports'][name]['summary']
        outcomes = summary['outcomes']
        queries = summary['queries']
        matched = summary['matched']
        failed = summary['failed']
        mismatched = summary['mismatched']
        missing = summary['missing']
        timeouts = summary['timeouts']
        exhausted = outcomes.get('budget_exhausted', 0)
        unexpected = unexpected_failure_count(name, outcomes)
        available = queries - missing
        per_transport[name] = {
            'queries': queries,
            'matched': matched,
            'failed': failed,
            'mismatched': mismatched,
            'missing': missing,
            'available': available,
            'timeouts': timeouts,
            'budget_exhausted': exhausted,
            'unexpected_failures': unexpected,
            'correctness_rate': round(matched / queries, 4) if queries else 0.0,
            'availability_rate': round(available / queries, 4) if queries else 0.0,
            'outcomes': outcomes,
            'latency_ms': summary['latency_ms'],
            'paired_latency_ms': summary['paired_latency_ms'],
        }
        totals['queries'] += queries
        totals['matched'] += matched
        totals['failed'] += failed
        totals['mismatched'] += mismatched
        totals['missing'] += missing
        totals['timeouts'] += timeouts
        totals['budget_exhausted'] += exhausted
        totals['unexpected_failures'] += unexpected
    return per_transport, totals


def compare_with_baseline(baseline, current):
    """Compare current compare_lab report against a validated earlier baseline."""
    lab = _lab()
    b_profile = _task_profile(baseline)
    c_profile = _task_profile(current)
    reasons = []
    if baseline['rounds'] != current['rounds']:
        reasons.append('rounds_differs')
    if len(b_profile) != len(c_profile):
        reasons.append('case_count_differs')
    elif b_profile != c_profile:
        reasons.append('case_profile_differs')

    timing_verified = False
    if 'run_conditions' in baseline and 'run_conditions' in current:
        timing_verified = True
        if baseline['run_conditions']['timeout_s'] != current['run_conditions']['timeout_s']:
            reasons.append('timeout_differs')
        if baseline['run_conditions']['qps'] != current['run_conditions']['qps']:
            reasons.append('qps_differs')

    if reasons:
        return {
            'status': 'not_comparable',
            'compatible': False,
            'reasons': reasons,
            'scope_verified': False,
            'timing_conditions_verified': timing_verified,
            'regression_detected': None,
            'regression_reasons': [],
            'summary': None,
            'transports': None,
            'recommendation': None,
        }

    b_transports, b_totals = _transport_aggregates(baseline)
    c_transports, c_totals = _transport_aggregates(current)

    b_avail = b_totals['queries'] - b_totals['missing']
    c_avail = c_totals['queries'] - c_totals['missing']
    summary_diff = {
        'verdict': {
            'baseline': baseline['verdict'],
            'current': current['verdict'],
            'changed': baseline['verdict'] != current['verdict'],
        },
        'correctness_rate': _pair(
            round(b_totals['matched'] / b_totals['queries'], 4),
            round(c_totals['matched'] / c_totals['queries'], 4),
            4,
        ),
        'availability_rate': _pair(
            round(b_avail / b_totals['queries'], 4),
            round(c_avail / c_totals['queries'], 4),
            4,
        ),
        'counts': {
            key: _pair(b_totals[key], c_totals[key])
            for key in ('matched', 'failed', 'mismatched', 'missing',
                        'timeouts', 'budget_exhausted', 'unexpected_failures')
        },
    }

    transports_diff = {}
    regression_reasons = []

    def _note_regression(reason):
        if reason not in regression_reasons:
            regression_reasons.append(reason)

    for name in lab.COMPARISON:
        bt = b_transports[name]
        ct = c_transports[name]
        if ct['matched'] < bt['matched']:
            _note_regression('correctness_decreased')
        if ct['available'] < bt['available']:
            _note_regression('availability_decreased')
        if ct['timeouts'] > bt['timeouts']:
            _note_regression('timeouts_increased')
        if ct['unexpected_failures'] > bt['unexpected_failures']:
            _note_regression('unexpected_failures_increased')

        codes = sorted(bt['outcomes'].keys() | ct['outcomes'].keys())
        transports_diff[name] = {
            'correctness': {
                'matched': _pair(bt['matched'], ct['matched']),
                'mismatched': _pair(bt['mismatched'], ct['mismatched']),
                'rate': _pair(bt['correctness_rate'], ct['correctness_rate'], 4),
            },
            'availability': {
                'available': _pair(bt['available'], ct['available']),
                'missing': _pair(bt['missing'], ct['missing']),
                'timeouts': _pair(bt['timeouts'], ct['timeouts']),
                'budget_exhausted': _pair(bt['budget_exhausted'], ct['budget_exhausted']),
                'unexpected_failures': _pair(bt['unexpected_failures'], ct['unexpected_failures']),
                'rate': _pair(bt['availability_rate'], ct['availability_rate'], 4),
            },
            'latency_ms': {
                'median': _pair(bt['latency_ms']['median'], ct['latency_ms']['median'], 3),
                'p95': _pair(bt['latency_ms']['p95'], ct['latency_ms']['p95'], 3),
                'paired_median': _pair(bt['paired_latency_ms']['median'], ct['paired_latency_ms']['median'], 3),
                'paired_p95': _pair(bt['paired_latency_ms']['p95'], ct['paired_latency_ms']['p95'], 3),
                'samples': _pair(bt['latency_ms']['samples'], ct['latency_ms']['samples']),
                'paired_samples': _pair(bt['paired_latency_ms']['samples'], ct['paired_latency_ms']['samples']),
            },
            'outcome_deltas': {
                code: ct['outcomes'].get(code, 0) - bt['outcomes'].get(code, 0)
                for code in codes
            },
        }

    recommendation_diff = None
    if 'recommendation' in baseline and 'recommendation' in current:
        b_rec = baseline['recommendation']
        c_rec = current['recommendation']
        b_status = b_rec['status']
        c_status = c_rec['status']
        b_transport = b_rec['recommended_transport']
        c_transport = c_rec['recommended_transport']
        if b_transport is not None and c_transport is None:
            _note_regression('recommendation_lost')
        recommendation_diff = {
            'baseline_status': b_status,
            'current_status': c_status,
            'baseline_transport': b_transport,
            'current_transport': c_transport,
            'changed': (b_status != c_status or b_transport != c_transport),
        }

    return {
        'status': 'comparable',
        'compatible': True,
        'reasons': [],
        'scope_verified': False,
        'timing_conditions_verified': timing_verified,
        'regression_detected': bool(regression_reasons),
        'regression_reasons': regression_reasons,
        'summary': summary_diff,
        'transports': transports_diff,
        'recommendation': recommendation_diff,
    }


def validate_output_path(path, *, disallow=()):
    """Validate destination for a new exclusive report file without revealing paths."""
    lab = _lab()
    if not isinstance(path, (str, os.PathLike)):
        raise lab.LabInputError('output_unwritable')
    raw_path = os.fspath(path)
    if type(raw_path) is not str or not raw_path or raw_path == '-' or raw_path.startswith(('//', '\\\\')):
        raise lab.LabInputError('output_unwritable')
    try:
        target = lab._local_path(raw_path)
    except (OSError, ValueError):
        raise lab.LabInputError('output_unwritable') from None
    if not target.parent.is_dir():
        raise lab.LabInputError('output_unwritable')
    if os.path.lexists(target):
        raise lab.LabInputError('output_exists')
    resolved_target = target.parent.resolve() / target.name
    for other in disallow:
        if other is None:
            continue
        other_str = os.fspath(other)
        if not other_str or other_str == '-':
            continue
        try:
            other = lab._local_path(other_str)
        except (OSError, ValueError):
            raise lab.LabInputError('output_unwritable') from None
        if other.parent.resolve() / other.name == resolved_target:
            raise lab.LabInputError('output_unwritable')
    return target


def write_report_file(path, report):
    """Create a private JSON report without replacing any existing path."""
    text = json.dumps(report, sort_keys=True, allow_nan=False) + '\n'
    if os.name == 'nt':
        from . import lab_windows as dns_lab_windows
        try:
            target = _lab()._local_path(path)
            dns_lab_windows.publish_file(target, target.parent.lstat(), text.encode('utf-8'), lambda: None)
        except ValueError:
            raise OSError('private report unavailable') from None
        return target
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as handle:
        handle.write(text)
    return Path(path)
