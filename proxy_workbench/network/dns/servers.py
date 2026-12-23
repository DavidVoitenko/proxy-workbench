"""Parallel loopback comparison and selection across multiple local DNS servers."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import partial

from .lab_baseline import (
    LATENCY_TIE_ABS_MS as P95_TIE_ABS_MS,
    LATENCY_TIE_REL as P95_TIE_REL,
    MIN_COMPARISON_SAMPLES,
    MISMATCH_OUTCOMES,
    build_run_conditions,
    unexpected_failure_count,
)


MIN_SERVERS = 2
MAX_SERVERS = 8
SERVER_PRIORITY_ORDER = ('correctness', 'failures', 'coverage', 'p95_latency')


def _lab():
    from . import lab as dns_lab
    return dns_lab


def validate_servers(servers):
    """Validate 2 to 8 distinct ``127.0.0.1:PORT`` server endpoints."""
    lab = _lab()
    if type(servers) not in (list, tuple) or len(servers) < MIN_SERVERS:
        raise lab.LabInputError('invalid_servers')
    if len(servers) > MAX_SERVERS:
        raise lab.LabInputError('too_many_servers')
    ports = tuple(lab.parse_server(entry)[1] for entry in servers)
    if len(set(ports)) != len(ports):
        raise lab.LabInputError('duplicate_server')
    return ports


def _build_exchange(transport, ca_file):
    lab = _lab()
    if type(transport) is not str or transport not in lab.SERVER_TRANSPORTS:
        raise lab.LabInputError('invalid_transport')
    if transport in ('dot', 'doh'):
        if not ca_file:
            raise lab.LabInputError('invalid_ca')
        context = lab._lab_context(ca_file)
        return partial(lab._encrypted, context=context, doh=(transport == 'doh'))
    if ca_file is not None:
        raise lab.LabInputError('invalid_option')
    return lab._exchange_tcp if transport == 'tcp' else lab._exchange_udp


def _measure_server(port, transport, exchange, cases, rounds, timeout, pace):
    """Measure one local server over all rounds using the shared global pacer."""
    lab = _lab()
    trace = []
    report = lab._measure({transport: (port, exchange)}, cases, rounds, timeout, pace,
                          _trace=trace)[transport]
    matches = {(r, i): values[transport] for r, i, values in trace if transport in values}
    summary = report['summary']
    outcomes = summary['outcomes']
    mismatched = sum(outcomes.get(code, 0) for code in MISMATCH_OUTCOMES)
    summary.update(
        mismatched=mismatched,
        missing=summary['failed'] - mismatched,
        unexpected_failures=unexpected_failure_count(transport, outcomes),
        matched_latency_ms=lab._latency(list(matches.values())),
        coverage=_coverage_block(report['cases'], rounds, summary['sent'] - summary['tcp_fallbacks']),
    )
    return report, matches


def _coverage_block(rows, rounds, started):
    uncovered = [row['index'] for row in rows if row['matched'] != rounds]
    total = len(rows)
    covered = total - len(uncovered)
    return {
        'cases_total': total,
        'cases_covered': covered,
        'cases_any_match': sum(row['matched'] > 0 for row in rows),
        # Each worker visits cases in order until the shared deadline.
        'cases_attempted': min(started, total),
        'uncovered_cases': uncovered,
        'coverage_rate': round(covered / total, 4),
        'attempt_coverage_rate': round(started / (total * rounds), 4),
    }


def _select_best(reports):
    stats = {}
    eligible = []
    for label, report in reports.items():
        summary = report['summary']
        cov = summary['coverage']
        queries = summary['queries']
        reasons = [code for code in summary['outcomes'] if code != 'match']
        if summary['sent'] - summary['tcp_fallbacks'] != queries:
            reasons.append('incomplete_sent')
        if cov['uncovered_cases'] or summary['matched'] != queries:
            reasons.append('incomplete_coverage')
        if not reasons:
            eligible.append(label)

        # Eligible servers matched every case in every round. For a failed
        # server, only slots shared by all servers are comparable.
        common = 'paired_latency_ms' if reasons else 'matched_latency_ms'
        stats[label] = {
            'server': label,
            'eligible': not reasons,
            'ineligible_reasons': sorted(reasons),
            **{key: summary[key] for key in ('queries', 'matched', 'failed', 'mismatched',
                                             'missing', 'timeouts', 'unexpected_failures')},
            **{key: cov[key] for key in ('coverage_rate', 'cases_covered', 'cases_total')},
            'budget_exhausted': summary['outcomes'].get('budget_exhausted', 0),
            'correctness_rate': round(summary['matched'] / queries, 4),
            'availability_rate': round((queries - summary['missing']) / queries, 4),
            'matched_latency_ms': dict(summary['matched_latency_ms']),
            'common_latency_ms': dict(summary[common]),
        }

    common_samples = min((stats[item]['common_latency_ms']['samples'] for item in eligible), default=0)
    budget_exhausted_total = sum(item['budget_exhausted'] for item in stats.values())
    p95 = {item: stats[item]['common_latency_ms']['p95'] for item in eligible}
    tied_servers = []
    decided_by = None
    best_server = None
    reasons = []

    if budget_exhausted_total > 0:
        status = 'insufficient_data'
        reasons.append('budget_exhausted')
    elif not eligible:
        status = 'no_eligible_server'
        reasons.append('no_server_completed_all_cases')
    elif len(eligible) == 1:
        status = 'selected'
        best_server = eligible[0]
        decided_by = 'correctness_and_coverage'
        reasons.append('only_eligible_server')
    elif common_samples < MIN_COMPARISON_SAMPLES:
        status = 'insufficient_data'
        reasons.append('insufficient_common_samples')
    else:
        best_p95 = min(p95.values())
        margin = max(P95_TIE_ABS_MS, P95_TIE_REL * best_p95)
        contenders = [item for item in eligible if p95[item] <= best_p95 + margin]
        if len(contenders) == 1:
            status = 'selected'
            best_server = contenders[0]
            decided_by = 'p95_latency'
            reasons.append('lowest_p95_latency')
        else:
            status = 'tie'
            tied_servers = contenders
            reasons.append('p95_latency_tied')

    def _rank_key(item):
        latency = item['common_latency_ms']
        return (
            not item['eligible'],
            -item['matched'],
            item['mismatched'],
            item['unexpected_failures'],
            -item['cases_covered'],
            -reports[item['server']]['summary']['coverage']['cases_any_match'],
            latency['p95'] if latency['samples'] else float('inf'),
            latency['median'] if latency['samples'] else float('inf'),
        )

    ranking = [dict(rank=rank, **item)
               for rank, item in enumerate(sorted(stats.values(), key=_rank_key), start=1)]
    return {
        'status': status,
        'best_server': best_server,
        'tied_servers': tied_servers,
        'decided_by': decided_by,
        'priority_order': list(SERVER_PRIORITY_ORDER),
        'reasons': reasons,
        'eligible_servers': eligible,
        'common_samples': common_samples,
        'tie_margins': {
            'p95_abs_ms': P95_TIE_ABS_MS,
            'p95_rel': P95_TIE_REL,
            'min_common_samples': MIN_COMPARISON_SAMPLES,
        },
        'ranking': ranking,
    }


def compare_servers(servers, cases, *, transport='auto', ca_file=None,
                    rounds=1, timeout=1.0, qps=20.0):
    """Measure 2 to 8 local servers of the same transport in parallel and select the best."""
    lab = _lab()
    try:
        ports = validate_servers(servers)
        cases = lab._validate(cases, rounds, timeout, qps, len(ports))
        exchange = _build_exchange(transport, ca_file)
    except lab.LabInputError as error:
        return lab._invalid(error.code, error.index)

    pace = lab._Pacer(qps)
    worker = partial(_measure_server, transport=transport, exchange=exchange,
                     cases=cases, rounds=rounds, timeout=timeout, pace=pace)
    with ThreadPoolExecutor(max_workers=len(ports)) as pool:
        results = list(pool.map(worker, ports))

    reports = {}
    paired_slots = set.intersection(*(set(matches) for _, matches in results))
    for index, (report, matches) in enumerate(results):
        report['index'] = index
        report['summary']['paired_latency_ms'] = lab._latency([matches[slot] for slot in paired_slots])
        reports[f'server_{index + 1}'] = report

    totals = {'servers': len(reports)}
    for key in ('queries', 'sent', 'matched', 'failed', 'mismatched', 'missing', 'timeouts'):
        totals[key] = sum(report['summary'][key] for report in reports.values())

    return {
        'version': lab.VERSION,
        'mode': 'servers',
        'transport': transport,
        'rounds': rounds,
        'servers': reports,
        'summary': totals,
        'run_conditions': build_run_conditions(cases, rounds, timeout, qps),
        'selection': _select_best(reports),
        'verdict': 'fail' if totals['failed'] else 'pass',
    }
