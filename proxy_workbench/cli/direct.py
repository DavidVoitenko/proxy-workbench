"""One-off CLI checks over explicit inputs, without a database or job.

Resolve shared helpers through proxytool at call time so callers can still
override the checker and report functions at their original import paths.
"""
from __future__ import annotations

import asyncio
import json
import sys
from itertools import islice
from pathlib import Path

import httpx


def _direct_inputs(args):
    """Read only explicitly named inputs. Never echo a rejected line."""
    from proxy_workbench.proxies.checks.engine import _local_address

    yield from args.items
    for filename in args.input:
        remaining = args.source_max_bytes
        line_limit = args.source_max_line_bytes
        count = 0
        with Path(filename).open('rb') as stream:
            while raw := stream.readline((line_limit if remaining > line_limit else remaining) + 1):
                size = len(raw)
                if size > remaining or size > line_limit:
                    raise ValueError('input size')
                line = raw.decode('utf-8-sig') if remaining == args.source_max_bytes else raw.decode()
                remaining -= size
                value = _local_address(line)
                if not value:
                    continue
                count += 1
                if count > args.source_max_candidates:
                    raise ValueError('input count')
                yield value


def _direct_counters(row):
    from proxy_workbench.proxies.checks.engine import http_outcomes

    fields = ('http_responses', 'outcomes', 'reference_checks', 'reference_length_checks')
    counts = {key: row[key] for key in fields if key in row}
    if 'reference_checks' in counts:
        counts['reference_state'] = http_outcomes.reference_state(counts)
    return counts


def _direct_result(proxy, row, args, *, addresses_only=False):
    """Keep only measurement fields. Target URLs, headers and response bodies stay private."""
    from proxy_workbench.proxies.checks.engine import (
        _direct_counters,
        diagnostics,
        http_outcomes,
        matches_selection,
        measurement_bytes,
        measurement_requests,
        result_allowed,
    )

    ok = result_allowed(row, args.min_success)
    too_slow = ok and not matches_selection(row, max_latency=args.max_latency or None)
    if addresses_only:
        # A plain list only needs the address and the stage's accounting.
        return dict(proxy=proxy, ok=ok and not too_slow, requests=measurement_requests(row),
                    outcomes=row.get('outcomes', {}), http_responses=row.get('http_responses', 0),
                    bytes=measurement_bytes(row), latency_ms=row.get('latency_ms'))
    errors = {diagnostics.recorded_error(sample) for sample in row.get('samples', ()) if sample.get('error')}
    if 'confirmed' in row and row.get('error'):
        errors.add(row['error'])
    elif row.get('error') == 'TLS_CERT_FORGED':
        errors.add('TLS_CERT_FORGED')
    warnings = list(row.get('warnings') or ([row['cert_warning']] if row.get('cert_warning') else []))
    if too_slow:
        ok = False
        errors.add('E_STATE_LATENCY')
    targets = []
    speed = row.get('speed') or {}
    speed_fields = ('state', 'code', 'bytes', 'max_bytes', 'mbps', 'partial', 'partial_mbps')
    tunnels = http_outcomes.tunnel_fields(row.get('samples', ()))
    for index, target in enumerate(row.get('probe_targets', ())):
        fields = {name: target.get(name) for name in (
            'ok', 'code', 'stage', 'status', 'attempts', 'successes', 'reliability', 'skipped', 'bytes', 'total_ms')}
        if target.get('attempts') == 1:
            fields.update(tunnels.get(index, {}))
        targets.append(dict(index=index, **fields, **_direct_counters(target)))
    extra = {}
    if ((getattr(args, 'json', False) or getattr(args, 'format', None) == 'json')
            and any((t['attempts'] or 0) > 1 for t in targets)):
        extra['attempt_details'] = http_outcomes.direct_attempt_details(row.get('samples', ()))
    return dict(proxy=proxy, state='passed' if ok else 'failed', ok=ok, **extra,
                successes=row.get('successes', 0), requests=measurement_requests(row),
                bytes=measurement_bytes(row), latency_ms=row.get('latency_ms'),
                jitter_ms=row.get('jitter_ms'), min_target_reliability=row.get('min_target_reliability'),
                mbps=speed.get('mbps'), aborted=bool(row.get('aborted')),
                **({'speed': {k: speed[k] for k in speed_fields if k in speed}} if speed else {}),
                errors=sorted(errors), targets=targets,
                **_direct_counters(row),
                **({'warnings': warnings} if warnings else {}),
                **({'cert_check': row['cert_check']} if row.get('cert_check') == 'not_compared' else {}),
                **({'confirmed': row['confirmed']} if 'confirmed' in row else {}))


async def _direct_checks(proxies, config, args, *, denylist=None, stream_items=False):
    """Use the scan pipeline without opening a database or creating jobs."""
    from proxy_workbench.proxies.checks import pipeline as chain
    from proxy_workbench.proxies.checks.engine import (
        CANDIDATE_PAGE,
        EndpointConcurrency,
        _already_canonical,
        _candidate_line_bytes,
        _check_budgets,
        _check_workers,
        _CheckRun,
        _direct_result,
        _requests_per_item,
        _require_readable_denylist,
        blocked_result,
        check_proxy,
        exit_address_of,
        fit_workers,
        local_denial,
    )

    workers = fit_workers(_check_workers(args.workers, len(proxies), config['targets'],
                                         args.max_per_host, args.min_host_interval))
    rate = _CheckRun(args.rate, config, min_success=args.min_success)
    rate.max_latency = args.max_latency or None
    rate.check_certificates_allowed = (
        getattr(args, 'check_certificates', None) is not False
        and config.get('check_certificates') is not False
        and getattr(args, 'check_bundle', None) is None
        and not hasattr(args, 'region_preset')
        and not (args.max_requests or None)
    )
    rate.cert_forgery_warn_only = True
    policy = config.get('reputation') or {}
    if policy.get('local_enabled', True):
        _require_readable_denylist(denylist)
    results = {}
    interrupted = {}
    checked = passed = blocked = 0
    passed_only = getattr(args, 'passed_only', False)
    addresses_only = stream_items and passed_only and not args.json and args.format != 'json'
    outcomes = {}
    http_responses = 0

    def remember(proxy, report, ok):
        nonlocal checked, passed, http_responses
        checked += 1
        passed += int(ok)
        # Count only settled checks, including rows hidden by --passed-only.
        http_responses += report.get('http_responses', 0)
        for outcome, count in report.get('outcomes', {}).items():
            outcomes[outcome] = outcomes.get(outcome, 0) + count
        if ok or not passed_only:
            if addresses_only:
                report.pop('outcomes')
                report.pop('http_responses')
            results[proxy] = report

    async def source():
        addresses = iter(proxies)
        size = min(CANDIDATE_PAGE, budgets.max_queue_items + 1)
        while batch := list(islice(addresses, size)):
            yield ('\n'.join(batch) + '\n').encode('utf-8')

    async def measure(item, *, stage, limit):
        nonlocal checked, blocked
        denied = local_denial(item.endpoint, policy, denylist)
        if denied:
            if not passed_only:
                report = _direct_result(item.endpoint, blocked_result(item.endpoint, denied), args)
                report.update(errors=['E_SCOPE_DENYLIST'], local_rule=denied['local_rule'])
                results[item.endpoint] = report
            checked += 1
            blocked += 1
            return chain.StageOutcome(stage, False, code='LOCAL_DENIED', failed_stage='reputation')
        limit.budget.before_request = rate.check
        with limit.budget:
            row = await check_proxy(item.endpoint, config, rate)
            limit.budget.check()
        report = _direct_result(item.endpoint, row, args, addresses_only=addresses_only)
        rate.record(item.endpoint, row.get('samples'), report['ok'], report, remember)
        return chain.StageOutcome(stage, report['ok'], requests=report['requests'], bytes=report['bytes'],
                                  latency_ms=report['latency_ms'], exit_ip=exit_address_of(row) or None,
                                  failed_stage=None if report['ok'] else 'target')

    def observe(result):
        if result.endpoint not in results and not rate.awaiting_evidence(result.endpoint):
            interrupted[result.endpoint] = result.reason_code or 'INCOMPLETE'

    budgets = _check_budgets(config, workers, source_bytes=sum(map(_candidate_line_bytes, proxies)),
                             max_requests=args.max_requests or None, max_bytes=args.run_max_bytes or None,
                             deadline_s=args.deadline or None, max_stored_results=1)
    plan = chain.PipelineConfig(
        sources=(chain.SourceSpec(source_id='direct', fetch=source),),
        requests_per_item=_requests_per_item(config, len(proxies), budgets.max_requests),
        budgets=budgets, limits=chain.Limits(max_per_host=args.max_per_host,
                                            min_host_interval_s=args.min_host_interval),
        find=chain.FindPolicy(n=args.want, what=args.count_what),
        cancel_on_goal=args.cancel_on_goal,
        runners=chain.Runners(basic=measure), normalize=_already_canonical,
        run_cheap=False, run_expensive=False, on_result=None if passed_only else observe,
        on_want_reached=rate.want_reached)
    concurrency = EndpointConcurrency(minimum=1, maximum=budgets.worker_ceiling(),
                                      target_success=0.8, window=16, increase=2, decrease_factor=0.5)
    run = await chain.Pipeline(plan, concurrency=concurrency, control=rate.control).run()
    rate.settle_failures(remember)
    reason = rate.backoff.get('stop_reason', run.reason)
    pending_reason = reason if reason != 'items_exhausted' else 'INCOMPLETE'

    def ordered_items():
        # Completion order can differ from input order. Build pending
        # records only as they are printed, never for a filtered report.
        for proxy in proxies:
            if passed_only and not results:
                break
            item = results.pop(proxy, None)
            if item is not None:
                yield item
            elif not passed_only:
                code = interrupted.get(proxy) or pending_reason
                yield dict(proxy=proxy, state='pending', ok=None, errors=[code])

    if args.want and not run.find.satisfied and reason == 'items_exhausted':
        reason = 'want_short_' + args.count_what
    report = dict(state=run.state, stop_reason=reason, unique=len(proxies), checked=checked,
                time_to_first_pass_s=run.metrics.time_to_first_pass_s, time_to_n_s=run.metrics.time_to_n_s,
                passed=passed, failed=checked - passed, pending=len(proxies) - checked,
                blocked=blocked, http_responses=http_responses, outcomes=outcomes,
                requests=run.counters.requests, bytes=run.counters.bytes,
                peak_inflight=run.metrics.peak_inflight, peak_requests=run.resources.peak_requests,
                found=run.find.met if args.want else passed,
                requested=args.want, goal_met=run.find.satisfied if args.want else None,
                count_what=args.count_what if args.want else 'endpoint',
                items=ordered_items() if stream_items else list(ordered_items()))
    if passed_only:
        report['passed_only'] = True
    if rate.backoff:
        report.update(rate.backoff, state='partial')
    return report


def _print_direct_json(result):
    """Write one JSON document without materializing every pending row or the whole output string."""
    items = iter(result.pop('items'))
    encode = json.JSONEncoder(ensure_ascii=False).encode
    write = sys.stdout.write
    write(encode(result)[:-1] + ', "items": [')
    separator = ''
    while batch := list(islice(items, 256)):
        write(separator + encode(batch)[1:-1])
        separator = ', '
    write(']}\n')


def test_proxies(args):
    """Check user-supplied addresses, preserving first-seen order and storing nothing."""
    from proxy_workbench.proxies.checks import pipeline as chain
    from proxy_workbench.proxies.checks.engine import (
        WorkbenchError,
        _direct_checks,
        _direct_inputs,
        _local_normalizer,
        _print_direct_json,
        _target_pause_message,
        cli_messages,
        diagnostics,
        load_local_denylist,
        target_config,
        tr,
    )

    json_output = args.json or args.format == 'json'

    def invalid(code, ru, en=None):
        if json_output:
            print(json.dumps(dict(state='error', error=code, items=[])))
        print(tr(ru, en) if en else ru, file=sys.stderr)
        return 2

    addresses = {}
    bad = duplicates = 0
    # The ordered keys already contain every validated canonical URL.
    # Reserve the small parser cache for aliases such as bare host:port.
    normalizer = _local_normalizer(args.allow_private_endpoints, cache_canonical=False)
    try:
        for value in _direct_inputs(args):
            if value in addresses:
                duplicates += 1
                continue
            proxy = normalizer(value)
            if not proxy:
                bad += 1
            elif proxy in addresses:
                duplicates += 1
            else:
                addresses[proxy] = None
    except (OSError, ValueError) as exc:
        return invalid('INVALID_INPUT', cli_messages.explain(exc, 'input'))
    if bad:
        print(tr(f'Пропущено недопустимых адресов: {bad}', f'Invalid addresses skipped: {bad}'), file=sys.stderr)
    if not addresses:
        return invalid('NO_VALID_ADDRESSES', 'Укажите адреса прокси или файл через --input.',
                       'Supply proxy addresses or a list with --input.')
    if args.want and args.count_what == 'exit':
        return invalid('JUDGE_REQUIRED', 'Для подтверждения выходных IP используйте scan с --judge-url.',
                       'Use scan with --judge-url to confirm exit IPs.')
    stage = 'config'
    try:
        denylist = load_local_denylist(args.data, args.denylist_file)
        config = target_config(args, denylist=denylist)
        if denylist.error and config['reputation'].get('local_enabled', True):
            return invalid('DENYLIST_UNAVAILABLE', 'Проверьте --denylist-file, его формат и права чтения.',
                           'Check --denylist-file, its format and read permissions.')
        stage = 'test'
        result = asyncio.run(_direct_checks(addresses, config, args, denylist=denylist, stream_items=True))
    except (ValueError, OSError, chain.ValidationError, WorkbenchError, httpx.HTTPError, ExceptionGroup) as exc:
        return invalid('INVALID_CHECK', cli_messages.explain(exc, stage))
    result.update(invalid=bad, duplicates=duplicates)
    if json_output:
        _print_direct_json(result)
    else:
        from proxy_workbench.reports import check_explanation

        known = check_explanation._known_codes()
        shown = set()

        def display_code(value):
            name = check_explanation._safe_code(value, known) or 'CHECK_FAILED'
            if len(shown) < 5 and name not in shown:
                info = diagnostics.explain_error(name)
                if info.known and info.code != 'UNKNOWN_FAILURE':
                    print(f'{name}. {info.action}', file=sys.stderr)
                shown.add(name)
            return name

        if result.get('target_status') or result.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE':
            print(_target_pause_message(result), file=sys.stderr)
        for row in result['items']:
            if getattr(args, 'passed_only', False):
                print(row['proxy'].partition('://')[2] if args.format == 'hostport' else row['proxy'])
                continue
            if row['state'] == 'pending':
                print(f"PENDING {row['proxy']}  {display_code(row['errors'][0])}")
                continue
            if row.get('local_rule'):
                print(f"BLOCKED {row['proxy']}  E_SCOPE_DENYLIST ({row['local_rule']})")
                continue
            latency = f"{row['latency_ms']:.0f} ms" if row['latency_ms'] is not None else '—'
            speed = f"; {row['mbps']} Mbit/s" if row['mbps'] else ''
            if (sample := row.get('speed')) and sample.get('partial'):
                speed = tr(f" · частично, {sample['bytes']} байт", f" · partial, {sample['bytes']} bytes")
                if sample.get('partial_mbps') is not None:
                    speed += f" · ~{sample['partial_mbps']} Mbit/s"
            errors = ', '.join(display_code(value) for value in row['errors'])
            warnings = ', '.join(diagnostics.code_title(value) for value in row.get('warnings', ()))
            reference = ''
            if state := row.get('reference_state'):
                reference = ' · ' + {
                    'matched': tr('совпадает с эталоном', 'matches reference'),
                    'changed': tr('отличается от эталона', 'differs from reference'),
                    'unverified': tr('сверка не подтверждена', 'reference unverified'),
                }[state]
            print(f"{'OK  ' if row['ok'] else 'FAIL'} {row['proxy']}  {row['successes']}/{row['requests']}  "
                  f"{latency}{speed}{reference}"
                  + (f"  {errors}" if errors else '')
                  + (f"  {tr('Предупреждение', 'Warning')}: {warnings}" if warnings else ''))
    success = result['goal_met'] if args.want else result['passed'] == result['unique']
    return 0 if success else 1
