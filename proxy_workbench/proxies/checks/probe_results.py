"""Run one planned check and summarize its HTTP, speed and capability measurements."""
from __future__ import annotations

import statistics

from proxy_workbench.base import admission as core, http_outcomes
from .probe_runtime import _CheckRun


def _measurement_counts(samples):
    counts = http_outcomes.counts(samples)
    if 'reference_checks' in counts:
        changes = {}
        for sample in samples:
            if direction := sample.get('reference_length'):
                changes[direction] = changes.get(direction, 0) + 1
        if changes:
            counts['reference_length_checks'] = changes
    return counts


def summarize(proxy, samples, config):
    from .engine import _measurement_counts, time

    successful = [s['ms'] for s in samples if s['ok']]
    reliability = len(successful) / len(samples)
    per_target = []
    for i in range(len(config['targets'])):
        subset = [s for s in samples if s['target'] == i]
        per_target.append(sum(s['ok'] for s in subset) / len(subset) if subset else 0.0)
    median = statistics.median(successful) if successful else None
    jitter = statistics.pstdev(successful) if successful else None
    score = 100 * min(per_target) / (1 + (median + jitter) / 1000) if successful else 0
    return dict(proxy=proxy, reliability=reliability, min_target_reliability=min(per_target),
                latency_ms=median, jitter_ms=jitter, score=round(score, 5),
                successes=len(successful), requests=len(samples), checked_at=time.time(), samples=samples,
                **_measurement_counts(samples))


def plan_outcome_of(proxy, config, mode, samples, *, own_ips=None, minimums=None, passed=None, timed_rules=()):
    """The ``probes`` verdict of what ``request_once`` already measured.

    The samples are the network work; the *level of evidence* is a rule of
    :mod:`probes`, so it is asked there instead of being re-derived here.  That
    is what keeps the promise of F01: a row measured in ``tcp``/``handshake``
    can never carry ``transfer_ok`` even when a target answered on a later
    attempt, because ``evidence_for`` reads the mode's own ladder.
    """
    from .engine import time
    from . import probes
    outcomes = []
    by_probe = {}
    for sample in samples:
        by_probe.setdefault(sample.get('target'), []).append(sample)
    for index, target in enumerate(config['targets']):
        subset = by_probe.get(index, ())
        successes = sum(item['ok'] for item in subset)
        threshold = minimums[index] if minimums is not None else 1.0
        ok = successes > 0 and successes / len(subset) + 1e-12 >= threshold
        last = subset[-1] if subset else {}
        if last.get('confirmation') and not last['ok']:
            # A high average cannot compensate for a failed confirmation.
            ok = False
        failure = next((item for item in reversed(subset) if not item['ok']), {})
        slow = None
        if timed_rules and timed_rules[index].max_latency_ms is not None:
            slow = next((item for item in subset if item['ok']
                         and timed_rules[index].exceeds_latency(item.get('ms'))), None)
            if slow is not None:
                # Keep the HTTP sample intact. The response was valid but
                # missed the service's latency requirement.
                ok = False
                failure = slow
        body_limit = int(config.get('max_bytes') or 0) or None
        if type(target.get('max_body_bytes')) is int and target['max_body_bytes'] > 0:
            body_limit = min(body_limit or target['max_body_bytes'], target['max_body_bytes'])
        outcomes.append(probes.TargetOutcome(
            target_id=str(target.get('name') or index), ok=ok,
            code='E_TARGET_LATENCY_EXCEEDED' if slow is not None else failure.get('error_code') or failure.get('error'),
            stage='target' if slow is not None else failure.get('error_stage'), status=(failure or last).get('status'),
            bytes=sum(item.get('bytes') or 0 for item in subset),
            attempts=len(subset), url=str(target.get('url') or ''),
            total_ms=(failure or last).get('ms'), body_limit=body_limit,
            connection='cold'))
    ok = bool(outcomes) and (all(item.ok for item in outcomes) if passed is None
                             else passed and any(item.ok for item in outcomes))
    span = max((item.get('ms') or 0.0 for item in samples), default=0.0)
    finished = time.time()
    return probes.PlanOutcome(
        endpoint=proxy, mode=mode.name, base=mode.base or mode.name,
        evidence='none', ok=ok, targets=tuple(outcomes),
        code=None if ok else next((item.code for item in outcomes if not item.ok), None),
        stage=None if ok else next((item.stage for item in outcomes if not item.ok), None),
        requested_mode=mode.requested or mode.name,
        started_at=finished - span / 1000.0, finished_at=finished)


async def _check_target_batch(proxy, config, rate, start, width):
    """Run distinct targets in one attempt. Preserve target order on return."""
    from .engine import asyncio, request_once

    targets = config['targets']
    if width == 1:
        return [await request_once(proxy, targets[start], config, rate)]
    tasks = [asyncio.create_task(request_once(proxy, target, config, rate))
             for target in targets[start:start + width]]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        # A local resource failure, cancellation or exhausted budget is not
        # a partial verdict. Finish closing the other transports before exit.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


def _config_needs_cert_check(config):
    if config.get('check_certificates') is True:
        return True
    return any(str(t.get('url') or '').lower().startswith('https://')
               for t in (config.get('targets') or ()) if isinstance(t, dict))


def _should_check_cert_forgery(config, rate, row, budget):
    from . import engine, probe_transport

    if not row.get('is_working') or row.get('error') or row.get('error_code'):
        return False
    if config.get('check_certificates') is False:
        return False
    if getattr(rate, 'check_certificates_allowed', True) is not True:
        return False
    if getattr(rate, 'site_guard', None) is not None:
        return False
    if budget is not None and budget.gate.budgets.max_requests is not None:
        return False
    if engine.proxy_client is not probe_transport.proxy_client:
        return False
    return _config_needs_cert_check(config)


async def check_proxy(proxy, config, rate, own_ips=None):
    from .engine import (
        Transport, _check_target_batch, _stamp_evidence, allowed_failures, check_capabilities,
        check_cert_forgery_status, judge_proxy, matches_selection, measure_speed, plan_outcome_of,
        probe_plan, request_once, result_allowed, summarize,
    )
    from . import pipeline as chain, probes
    samples = []
    mode, _options = rate.plan_for(config) if isinstance(rate, _CheckRun) else probe_plan(config)
    targets = config['targets']
    limits = rate.failure_limits if isinstance(rate, _CheckRun) else None
    minimums = rate.minimums if isinstance(rate, _CheckRun) else None
    if minimums is None and config.get('fail_fast'):
        minimums = (config['fail_fast']['min_success'],) * len(targets)
    optional = rate.optional_services if isinstance(rate, _CheckRun) else ()
    timed_rules = rate.timed_rules if isinstance(rate, _CheckRun) else ()
    failed_optional = set() if optional else None
    if limits is None:
        limits = (allowed_failures(config),) * len(targets)
    failures = [0] * len(targets)
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    parallel = (budget is not None and budget.hosts is not None
                and budget.hosts.max_per_host > 1 and not budget.hosts.min_interval_s
                and len(targets) > 1)
    transport = Transport(proxy, config)
    confirm = config.get('confirm_passed') is True

    def report(*, aborted=False, error=None):
        row = summarize(proxy, samples, config)
        row['mode'] = mode.name
        if aborted:
            row['aborted'] = True
        outcome = plan_outcome_of(proxy, config, mode, samples, minimums=minimums,
                                  passed=False if aborted or error else None, timed_rules=timed_rules)
        if confirm:
            row['confirmed'] = error is None
            if error:
                # Preserve actual ratios, but forbid a later, more lenient
                # selection from admitting an unconfirmed measurement.
                if error == 'E_CONFIRMATION_REQUIRED':
                    error = outcome.code or error
                row.update(error=error, error_code=error, error_stage=outcome.stage or 'target')
        return _stamp_evidence(row, outcome)

    rounds = config['attempts'] + int(confirm)
    for attempt in range(rounds):
        confirming = confirm and attempt == config['attempts']
        if confirming:
            # URL profiles share one threshold across mandatory targets.
            # Test the original rounds before another success can lift it.
            baseline = summarize(proxy, samples, config)
            if not result_allowed(baseline, minimums[0] if minimums else 1.0):
                return report(error='E_CONFIRMATION_REQUIRED')
            if not matches_selection(baseline, max_latency=getattr(rate, 'max_latency', None)):
                return report(error='E_STATE_LATENCY')
        index = 0
        while index < len(targets):
            if failed_optional and optional[index] in failed_optional:
                index += 1
                continue
            end = index + 1
            if parallel and not confirming:
                # Do not speculate past a decisive result. Independent
                # alternatives can overlap while every possible loss in
                # this batch still leaves the requested quorum reachable.
                urls = {targets[index]['url']}
                at_risk = set() if optional else None
                last = min(len(targets), index + min(budget.hosts.max_per_host, probes.MAX_TARGETS))
                while end < last:
                    if failed_optional and optional[end] in failed_optional:
                        break
                    limit = limits[end - 1]
                    if ((timed_rules and timed_rules[end - 1].max_latency_ms is not None)
                            or (limit is not None and failures[end - 1] >= limit)):
                        if not optional or not optional[end - 1]:
                            break
                        at_risk.add(optional[end - 1])
                        if len(failed_optional) + len(at_risk) > rate.optional_failures:
                            break
                    if at_risk and optional[end] in at_risk:
                        break
                    if targets[end]['url'] in urls:
                        break
                    urls.add(targets[end]['url'])
                    end += 1
            if end == index + 1:
                batch = [await request_once(proxy, targets[index], config, rate)]
            else:
                async with budget.target_slots(end - index, config['max_bytes']) as width:
                    batch = await _check_target_batch(proxy, config, rate, index, width)
            for sample in batch:
                if sample.get('budget_limited'):
                    raise chain.BudgetExhausted(chain.E_LIMIT_BUDGET, 'Response cut short by the byte budget.')
                samples.append(dict(sample, target=index, attempt=attempt + 1))
                if confirming:
                    samples[-1]['confirmation'] = True
                    if not sample['ok']:
                        return report(aborted=True, error='E_CONFIRMATION_FAILED')
                failures[index] += not sample['ok']
                limit = limits[index]
                slow = timed_rules and sample['ok'] and timed_rules[index].exceeds_latency(sample.get('ms'))
                if slow or (limit is not None and failures[index] > limit):
                    if optional and optional[index] and len(failed_optional) < rate.optional_failures:
                        # Every URL in a service must meet its threshold. Once
                        # one cannot, spend no further attempts on that service.
                        failed_optional.add(optional[index])
                        index += 1
                        continue
                    return report(aborted=True, error='E_CONFIRMATION_REQUIRED' if confirm else None)
                index += 1
    row = report()
    if _should_check_cert_forgery(config, rate, row, budget):
        cert_status = await check_cert_forgery_status(proxy, config, rate, latency_ms=row.get('latency_ms'))
        if cert_status == 'forged':
            row['cert_check'] = 'forged'
            if getattr(rate, 'cert_forgery_warn_only', False):
                row['cert_warning'] = 'TLS_CERT_FORGED'
                row['warnings'] = ['TLS_CERT_FORGED']
            else:
                row['error'] = 'TLS_CERT_FORGED'
                row['error_code'] = 'TLS_CERT_FORGED'
                row['error_stage'] = 'tls'
                row['is_working'] = False
                row['code'] = 'TLS_CERT_FORGED'
                row['stage'] = 'tls'
                return row
        elif cert_status in ('checked', 'not_compared'):
            row['cert_check'] = cert_status
    # The judge is asked only through proxies that already work for a target.
    if config.get('anonymity') and own_ips and row['successes']:
        row['anonymity'] = await judge_proxy(proxy, config, rate, own_ips)
    # Bandwidth is measured only for proxies that work for every target.
    if config.get('speedtest') and row['min_target_reliability'] > 0:
        row['speed'] = await measure_speed(proxy, config, rate)
    # The capability kinds F20 added are measured only where the module says
    # they can be, and each one files its own state; a transport that cannot do
    # them says so instead of silently reporting the basic ladder.
    if config.get('capabilities'):
        row['capabilities'] = await check_capabilities(proxy, config, transport, rate=rate)
    return row


def _stamp_evidence(row, outcome):
    """Put the ladder's verdict into the row, so the level is not re-derived."""
    from .engine import _measurement_counts
    from . import probes
    row['evidence'] = probes.evidence_for(outcome)
    row['is_working'] = probes.is_working(outcome)
    row['code'] = outcome.code
    row['stage'] = outcome.stage
    row['probe_targets'] = [item.to_public() for item in outcome.targets]
    groups = [[] for _ in outcome.targets]
    for sample in row['samples']:
        groups[sample['target']].append(sample)
    for target, samples in zip(row['probe_targets'], groups):
        count = sum(sample['ok'] for sample in samples)
        attempts = target['attempts']
        target.update(successes=count, reliability=count / attempts if attempts else None,
                      skipped=not attempts, **_measurement_counts(samples))
    return row


async def check_capabilities(proxy, config, transport=None, *, rate=None):
    """Run the declared capability kinds and file one state per kind.

    Each kind is measured by :mod:`probes` against the very same
    :class:`Transport` the basic ladder uses, so "websocket supported" means a
    real 101 and a real pong came back through this proxy -- never a promise.
    """
    from .engine import Transport, _budgeted_transport
    from . import probes
    transport = _budgeted_transport(transport or Transport(proxy, config), rate)
    settings = {'mode': 'collect_only', 'capabilities': config.get('capabilities')}
    try:
        plan = probes.build_plan(settings)
    except probes.ProbeError as exc:
        return [{'kind': 'unknown', 'id': 'capabilities', 'state': 'error', 'code': exc.code,
                 'detail': exc.detail, 'connection': 'cold', 'metrics': {}}]
    results = []
    for spec in plan.capabilities:
        outcome = await probes.run_capability(spec, plan.options, transport)
        results.append(outcome.to_public())
    return results


async def measure_speed(proxy, config, rate):
    """Download throughput through the proxy in Mbit/s, counted from the first response byte.

    The window, the minimums and the "one chunk is not a measurement" rule are
    :mod:`probes`' -- this function only supplies the bytes. Only confirmed
    measurements populate mbps. Partial estimates stay separate.
    """
    from .engine import Transport, _ReservedDownload, _probe_io, probe_plan
    from . import probes
    test = config['speedtest']
    target = probes.validate_speed_target({'url': test['url'], 'max_bytes': int(test.get('max_bytes') or 5_000_000),
                                           'timeout_s': test.get('timeout_s')})
    mode, options = rate.plan_for(config) if isinstance(rate, _CheckRun) else probe_plan(config)
    if target.timeout_s is not None and target.timeout_s > options.whole_probe_timeout_s:
        # The scanner derives this estimate from unrelated service attempts.
        # Extend only this download's local copy. The outer job deadline,
        # per-read timeout, connection timeout and byte reservation still apply.
        from dataclasses import replace
        options = replace(options, whole_probe_timeout_s=target.timeout_s)
    async with _probe_io(target.max_bytes, rate) as usage:
        transport = _ReservedDownload(Transport(proxy, config), usage, rate)
        measurement = await probes.run_speed_test(target, options, transport)
    result = dict(measurement.to_public())
    result['max_bytes'] = usage['max_bytes']
    # The historical keys stay: the row, the profile evaluation and the export
    # all read them.  `ms` is the whole-probe time the old row carried.
    result['mbps'] = measurement.mbps
    result['bytes'] = measurement.bytes
    result['ms'] = measurement.total_ms if measurement.total_ms is not None else measurement.transfer_ms
    result['error'] = None if measurement.state == 'ok' else (measurement.code or measurement.state)
    return result


def unreachable_result(proxy):
    from .engine import time

    return dict(proxy=proxy, reliability=0, min_target_reliability=0,
                latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                checked_at=time.time(), samples=[], error='UNREACHABLE')


def blocked_result(proxy, verdict):
    from .engine import time

    return dict(proxy=proxy, reliability=0, min_target_reliability=0,
                latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                checked_at=time.time(), samples=[], reputation=verdict)


def exit_address_of(row):
    """The exit address a row confirms, or ``''``.

    The judge writes `anonymity.exit_ip`; a top-level `exit_ip` is accepted too,
    because a row imported from elsewhere may carry it there.  A row without a
    confirmed exit confirms nothing, and "no exit IP" is not "exit == proxy IP".
    """
    if not isinstance(row, dict):
        return ''
    anonymity = row.get('anonymity')
    if isinstance(anonymity, dict):
        value = anonymity.get('exit_ip')
        if isinstance(value, str) and value:
            return value
    value = row.get('exit_ip')
    return value if isinstance(value, str) else ''


def measurement_requests(row):
    """How many HTTP requests one measurement spent, for the resource budget.

    A row without samples spent nothing known: a refused verdict and a proxy that
    died before the first request are not charged with a request they never made.
    """
    if not isinstance(row, dict):
        return 0
    try:
        return max(0, int(row.get('requests') or 0))
    except (TypeError, ValueError):
        return 0


def measurement_bytes(row):
    """How many response bytes one measurement read, for the resource budget."""
    if not isinstance(row, dict):
        return 0
    total = 0
    for sample in row.get('samples') or ():
        if isinstance(sample, dict):
            try:
                total += max(0, int(sample.get('bytes') or 0))
            except (TypeError, ValueError):
                continue
    speed = row.get('speed')
    if isinstance(speed, dict):
        try:
            total += max(0, int(speed.get('bytes') or 0))
        except (TypeError, ValueError):
            pass
    return total


def _worked(row):
    """Whether the measurement itself worked, before the run's own policy.

    A proxy that answered is a different fact from a proxy this run is willing
    to publish, and the expensive stage needs the first to decide the second.
    """
    if not isinstance(row, dict) or row.get('error') or row.get('error_code'):
        return False
    return bool(core.reliability_fraction(row.get('min_target_reliability')))


def _finished_probe(row, proxy):
    """A missing or mismatched observation cannot replace a finished check."""
    return (isinstance(row, dict) and row.get('proxy', proxy) == proxy
            and core._number(row.get('checked_at')) is not None
            and (bool(row.get('error') or row.get('error_code'))
                 or core.reliability_fraction(row.get('min_target_reliability')) is not None))
