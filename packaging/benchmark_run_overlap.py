"""Measure /v1/checks/run with and without overlap on two synthetic lists."""
from __future__ import annotations

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import asynccontextmanager
import json
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import store_profile


FAST, SLOW = 'https://lists.invalid/fast', 'https://lists.invalid/slow'
A, B = 'http://192.0.2.1:8080', 'http://192.0.2.2:8080'
ROWS = {FAST: [A, A], SLOW: [A, B, B]}
BODIES = {url: ('\n'.join(rows) + '\n').encode() for url, rows in ROWS.items()}
REPLY = b'healthy'
COLLECT = dict(max_requests=3, max_bytes=1024, max_items=4)
CHECK = dict(max_requests=4, max_bytes=128, max_items=4)
METRICS = ('first_check', 'first_pass', 'completion')


def _sample(home, overlap, goal, delay_ms, check_ms, fast_ms):
    with engine.Workbench(home) as wb:
        group = db.create_collection(wb.conn, 'Synthetic')
        config = engine.validate_targets([dict(url='https://service.invalid/', contains='healthy')],
                                         SimpleNamespace(attempts=1, timeout=3, max_bytes=128))
        store_profile(wb.conn, 'fixture', config)
        wb.conn.commit()
    service = apiv1.ApiV1(api.WorkbenchService(home), FakeKeys([ADMIN]))
    options = dict(collection_id=group, profile_id='fixture', workers=1, reuse_fresh=False,
                   max_seconds=8, collect_budget=COLLECT, budget=CHECK)
    if overlap:
        options['check_as_collected'] = True
    if goal:
        options['want'] = 1
    request = apiv1.Request(
        'POST', '/v1/checks/run', body=json.dumps(options).encode(),
        headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                 'Idempotency-Key': 'benchmark', 'Authorization': 'Bearer ' + ADMIN.key_id})
    reads, delivered, checks, replies = [], [], [], []
    times = {}
    slow_started = asyncio.Event()
    reply_ready = threading.Event()
    slow_cancelled = checked_before_reply = False

    def elapsed():
        return round((time.perf_counter() - start) * 1000, 3)

    @asynccontextmanager
    async def feed(client, url, *args, **kwargs):
        nonlocal slow_cancelled
        reads.append(url)
        if url == SLOW:
            slow_started.set()
            try:
                await asyncio.sleep(delay_ms / 1000)
            except asyncio.CancelledError:
                slow_cancelled = True
                raise
            finally:
                times['slow_settled'] = elapsed()
        else:
            # Give both modes the same two started requests. The slow feed
            # never waits for a check, so a sequential worker cannot deadlock.
            await slow_started.wait()
            if fast_ms:
                await asyncio.sleep(fast_ms / 1000)
        delivered.append(url)
        yield httpx.Response(200, content=BODIES[url], request=httpx.Request('GET', url))

    def client(proxy, config):
        async def answer(request):
            nonlocal checked_before_reply
            if not checks:
                times['first_check'] = elapsed()
                checked_before_reply = SLOW not in delivered
            checks.append(proxy)
            await asyncio.sleep(check_ms / 1000)
            replies.append(proxy)
            reply_ready.set()
            return httpx.Response(200, content=REPLY)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run():
        try:
            return jobrunner.JobRunner(home).run_pending()
        finally:
            times['worker_end'] = elapsed()
            reply_ready.set()

    def first_visible():
        reply = get(service, path + '/results', key=ADMIN.key_id, query='limit=1')
        if reply.status_code != 200:
            raise RuntimeError('result_read_failed')
        frame = next(iter(reply.stream), None)
        return frame and json.loads(frame.split('data: ', 1)[1])['data'].get('passed') is True

    # Only the test parser admits the reserved documentation addresses.
    with patch.object(engine, 'normalize', engine.normalize_custom), \
            patch.object(engine, 'resolve_collect_sources', return_value=[FAST, SLOW]), \
            patch.object(engine, '_source_stream', feed), patch.object(engine, 'proxy_client', client), \
            ThreadPoolExecutor(max_workers=1) as pool:
        start = time.perf_counter()
        accepted = service.handle(request)
        if accepted.status_code != 202:
            raise RuntimeError('submission_failed')
        job_id = accepted.json()['job_id']
        path = '/v1/jobs/' + job_id
        worker = pool.submit(run)
        reply_ready.wait(timeout=10)
        # Observe a committed passing result on the normal read surface.
        # The worker does not wait for this reader or use its timestamps.
        for _ in range(100):
            if first_visible():
                times['first_pass'] = elapsed()
                break
            if worker.done():
                break
            wait((worker,), timeout=.005)
        report, = worker.result(timeout=10)
        if 'first_pass' not in times and first_visible():
            times['first_pass'] = elapsed()
        final = get(service, path, key=ADMIN.key_id, query='progress=true').json()
        times['completion'] = elapsed()

    with engine.Workbench(home) as wb:
        members = [row[0] for row in engine.collection_candidates(wb.conn, group)]
        observations = [row[0] for row in wb.conn.execute(
            'SELECT endpoint_id FROM observations WHERE job_id=?', (job_id,))]
        jobs = [job.id for job in wb.jobs().jobs()]
    collect, progress = final.get('collect', {}), final.get('progress', {})
    for metric, field in (('api_first_pass', 'time_to_first_pass_s'),
                          ('run_first_pass', 'run_time_to_first_pass_s'), ('run_goal', 'run_time_to_n_s')):
        if final.get(field) is not None:
            times[metric] = round(final[field] * 1000, 3)
    expected = {proxy for url in delivered for proxy in ROWS[url]}
    actual = dict(list_requests=len(reads), list_bytes=sum(len(BODIES[url]) for url in delivered),
                  check_requests=len(checks), check_bytes=len(replies) * len(REPLY))
    reported = dict(list_requests=collect.get('requests'), list_bytes=collect.get('bytes'),
                    check_requests=final.get('requests'), check_bytes=final.get('bytes'))
    errors = []

    def require(condition, label):
        if not condition:
            errors.append(label)

    require(jobs == [job_id] and report['job_id'] == final.get('id') == job_id, 'job_identity')
    require(final.get('check_as_collected', False) is overlap and final.get('phase') == 'check', 'mode')
    require(sorted(reads) == [FAST, SLOW] and FAST in delivered and collect.get('sources_total') == 2
            and collect.get('sources_done') == len(delivered), 'sources')
    require(SLOW in delivered or (goal and overlap and slow_cancelled), 'unexpected_source_cancellation')
    require(sorted(members) == sorted(expected) and collect.get('added') == len(expected)
            and collect.get('collection_size') == len(expected) and progress.get('total') == len(expected)
            and collect.get('raw_rows') == sum(len(ROWS[url]) for url in delivered), 'candidates')
    require(checks == replies and len(set(checks)) == len(checks)
            and sorted(observations) == sorted(db.endpoint_id(row) for row in checks), 'measurements')
    require(progress.get('finished') == final.get('checked') == final.get('passed') == len(checks)
            and progress.get('unfinished') == len(expected) - len(checks), 'progress')
    if goal:
        require(final.get('goal_met') and final.get('stop_reason') == 'want_reached'
                and final.get('state') in ('partial', 'succeeded') and len(checks) == 1
                and checks[0] in expected, 'goal')
    else:
        require(final.get('state') == 'succeeded' and sorted(checks) == [A, B], 'completion')
    require(actual == reported, 'transport_cost')
    for section, limits, prefix in ((collect, COLLECT, 'list'), (final, CHECK, 'check')):
        left = section.get('budget_remaining', {})
        for unit in ('requests', 'bytes'):
            require(left.get(unit) == limits['max_' + unit] - actual[prefix + '_' + unit], prefix + '_' + unit)
    require(collect.get('budget_remaining', {}).get('items') == COLLECT['max_items'] - len(expected), 'item_cost')
    require(all(key in times for key in METRICS), 'missing_timing')
    return dict(state=final.get('state'), stop_reason=final.get('stop_reason'), goal_met=final.get('goal_met'),
                slow_source='cancelled' if slow_cancelled else 'completed' if SLOW in delivered else 'missing',
                raw_rows=collect.get('raw_rows'), candidates=len(members), checked=len(observations),
                pending=progress.get('unfinished'), first_check_before_slow_reply=checked_before_reply,
                timing_ms=times, observed=actual, reported=reported, errors=errors)


def benchmark(*, delay_ms=250, check_ms=80, fast_ms=0, repeats=3):
    if (any(type(n) is not int for n in (delay_ms, check_ms, fast_ms, repeats))
            or fast_ms < 0 or check_ms < 1 or not fast_ms + check_ms < delay_ms <= 600
            or not 1 <= repeats <= 5):
        raise ValueError('require fast-ms >= 0, check-ms >= 1, fast-ms + check-ms < delay-ms <= 600 and 1–5 repeats')
    scenarios = {}
    with offline_network() as attempts:
        for goal, name in enumerate(('all', 'want_one')):
            modes = {'sequential': [], 'overlap': []}
            for repeat in range(repeats):
                order = list(modes)
                if (goal + repeat) % 2:
                    order.reverse()
                for mode in order:
                    with tempfile.TemporaryDirectory() as folder:
                        modes[mode].append(_sample(Path(folder), mode == 'overlap', bool(goal),
                                                   delay_ms, check_ms, fast_ms))
            medians = {mode: {key: round(statistics.median(row['timing_ms'][key] for row in rows), 3)
                              for key in METRICS if all(key in row['timing_ms'] for row in rows)}
                       for mode, rows in modes.items()}
            saved = {key: round(medians['sequential'][key] - medians['overlap'][key], 3)
                     for key in METRICS if all(key in group for group in medians.values())}
            scenarios[name] = dict(median_ms=medians, saved_ms=saved, samples=modes)
        attempts.collect_children()
    ok = not attempts and not any(row['errors'] for case in scenarios.values()
                                  for rows in case['samples'].values() for row in rows)
    return dict(ok=ok, external_attempts=len(attempts), delay_ms=delay_ms, fast_ms=fast_ms, check_ms=check_ms,
                repeats=repeats, scenarios=scenarios)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fast-ms', type=int, default=0)
    parser.add_argument('--delay-ms', type=int, default=250)
    parser.add_argument('--check-ms', type=int, default=80)
    parser.add_argument('--repeats', type=int, default=3)
    try:
        result = benchmark(**vars(parser.parse_args()))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['ok'] else 1)
