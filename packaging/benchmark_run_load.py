"""Soak in-process API runs and progress reads on one disposable Workbench."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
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
from tests.support.soak_api import percentile, rss_mib
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import store_profile


FAST, SLOW = 'https://fixture.invalid/first', 'https://fixture.invalid/last'
MEMBERS = tuple(f'http://192.0.2.{i}:8080' for i in range(1, 9))
BODIES = {url: ('\n'.join(rows) + '\n').encode() for url, rows in (
    (FAST, MEMBERS[:4] + MEMBERS[:1]), (SLOW, MEMBERS[3:] + MEMBERS[-1:]))}
REPLY = b'ok'
COLLECT = dict(max_requests=2, max_bytes=1024, max_items=len(MEMBERS))
# One principal, with the normal 240 reads/minute API ceiling.
READ_INTERVAL = .30
MAX_SECONDS = 8


class Fixture:
    """One worker processes one job at a time. Never retain HTTP calls."""
    def reset(self):
        self.feeds, self.checked = [], []
        self.first = threading.Event()
        self.slow_delivered = False
        self.overlap = False

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.feeds.append(url)
        if url == SLOW:
            async with asyncio.timeout(3):
                while not self.first.is_set():
                    await asyncio.sleep(.005)
            await asyncio.sleep(.12)
            self.slow_delivered = True
        yield httpx.Response(200, content=BODIES[url], request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            if not self.checked:
                self.overlap = not self.slow_delivered
                self.first.set()
            self.checked.append(proxy)
            await asyncio.sleep(.015)
            return httpx.Response(200, content=REPLY)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)


def _summary(values):
    if not values:
        return dict(count=0)
    return dict(count=len(values), p50_ms=percentile(values, .50), p95_ms=percentile(values, .95),
                p99_ms=percentile(values, .99), max_ms=round(max(values), 2))


def _windows(values):
    width = max(1, len(values) // 5)
    return values[width:2 * width] or values, values[-width:]


def _progress(data, previous, errors):
    progress = data['progress']
    current = progress['total'], progress['finished'], progress['last_seq']
    if (not 0 <= current[1] <= current[0] <= len(MEMBERS)
            or current[0] != current[1] + progress['unfinished']
            or any(a < b for a, b in zip(current, previous))):
        errors['queue_progress'] += 1
    return current


def _validate(data, fixture, check, errors):
    count = min(check['max_requests'], len(MEMBERS))
    limited = count < len(MEMBERS)
    collect, progress = data['collect'], data['progress']
    if (data.get('phase') != 'check' or data['state'] != ('partial' if limited else 'succeeded')
            or limited and data.get('stop_reason') != 'E_LIMIT_BUDGET'):
        errors['terminal_state'] += 1
    if not fixture.overlap or not fixture.slow_delivered or sorted(fixture.feeds) != [FAST, SLOW]:
        errors['source_overlap'] += 1
    if (len(fixture.checked) != count or len(set(fixture.checked)) != count
            or not set(fixture.checked).issubset(MEMBERS)):
        errors['duplicate_or_missing_checks'] += 1
    if (collect.get('added') != len(MEMBERS) or collect.get('sources_done') != 2
            or collect.get('budget_remaining', {}).get('items') != 0
            or progress['total'] != len(MEMBERS) or progress['finished'] != count
            or data.get('checked') != count or data.get('passed') != count
            or data.get('pending') != len(MEMBERS) - count):
        errors['final_progress'] += 1
    for label, section, limit, requests, size in (
            ('collect', collect, COLLECT, len(fixture.feeds), sum(map(len, BODIES.values()))),
            ('check', data, check, len(fixture.checked), len(fixture.checked) * len(REPLY))):
        for unit, actual in (('requests', requests), ('bytes', size)):
            remaining = limit['max_' + unit] - actual
            if (section.get(unit) != actual or remaining < 0
                    or section.get('budget_remaining', {}).get(unit) != remaining):
                errors[label + '_' + unit] += 1
    if not 0 <= data.get('budget_remaining', {}).get('seconds', -1) <= MAX_SECONDS:
        errors['deadline_balance'] += 1


def _exercise(home, seconds, budget_mib, growth_mib):
    config = engine.validate_targets([dict(url='https://service.invalid/fixture', contains='ok')],
                                     SimpleNamespace(attempts=1, timeout=2, max_bytes=128))
    keys = FakeKeys([ADMIN])
    keys.audit_log = deque(maxlen=32)
    service = api.WorkbenchService(home)
    control = apiv1.ApiV1(service, keys)
    worker = jobrunner.JobRunner(home)
    fixture = Fixture()
    statuses, errors = Counter(), Counter()
    submit_ms, read_ms, job_ms, samples = [], [], [], []
    worker_ms = []
    worker_thread = None
    jobs = live = grew = checked = overlapped = peak_depth = 0
    start = time.monotonic()
    end = start + seconds
    next_read = start

    def run_one():
        nonlocal worker_thread
        worker_thread = threading.current_thread()
        started = time.monotonic()
        result = worker.run_pending()
        worker_ms.append((time.monotonic() - started) * 1000)
        return result

    def sample():
        rss = rss_mib()
        samples.append((round(time.monotonic() - start, 2), jobs, rss))
        if rss > budget_mib:
            errors['memory_budget'] += 1

    def submit(group, index, check):
        body = dict(collection_id=group, profile_id='fixture', check_as_collected=True, reuse_fresh=False,
                    workers=2, rate=20, max_seconds=MAX_SECONDS, collect_budget=COLLECT, budget=check)
        request = apiv1.Request('POST', '/v1/checks/run', body=json.dumps(body).encode(),
                                headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                                         'Authorization': 'Bearer ' + ADMIN.key_id,
                                         'Idempotency-Key': f'run-{index}'})
        before = time.monotonic()
        result = control.handle(request)
        submit_ms.append((time.monotonic() - before) * 1000)
        statuses[str(result.status_code)] += 1
        if result.status_code != 202:
            raise ValueError
        return result.json()['job_id'], check, before

    def poll(job_id):
        nonlocal next_read
        time.sleep(max(0, next_read - time.monotonic()))
        before = time.monotonic()
        next_read = before + READ_INTERVAL
        result = get(control, '/v1/jobs/' + job_id, key=ADMIN.key_id, query='progress=true')
        read_ms.append((time.monotonic() - before) * 1000)
        statuses[str(result.status_code)] += 1
        if result.status_code != 200:
            raise ValueError
        data = result.json()
        if data['id'] != job_id or data.get('check_as_collected') is not True:
            errors['status_identity'] += 1
        return data

    with engine.Workbench(home) as wb:
        conn = wb.conn
        store_profile(conn, 'fixture', config)
        conn.commit()
        sample()
        with patch.object(engine, 'normalize', engine.normalize_custom), \
                patch.object(engine, 'resolve_collect_sources', lambda *a, **kw: [FAST, SLOW]), \
                patch.object(engine, '_source_stream', fixture.feed), patch.object(engine, 'proxy_client', fixture.client), \
                ThreadPoolExecutor(max_workers=1, thread_name_prefix='run-load') as executor:
            try:
                while time.monotonic() < end and not errors:
                    # Fresh scopes force each job to grow its own queue. Keep
                    # the same database, API caches and worker across pairs.
                    pair = []
                    for i, cap in enumerate((10, 6)):
                        group = db.create_collection(conn, f'fixture-{jobs + i}')
                        conn.commit()
                        pair.append(submit(group, jobs + i, dict(max_requests=cap, max_items=8, max_bytes=1024)))
                    depth = service.queue_state()['depth']
                    peak_depth = max(peak_depth, depth)
                    if depth != 2:
                        errors['queue_depth'] += 1
                    # The normal consumer selects the newest submission first.
                    for job_id, check, submitted in reversed(pair):
                        time.sleep(max(0, next_read - time.monotonic()))
                        fixture.reset()
                        task = executor.submit(run_one)
                        fixture.first.wait(timeout=2)
                        previous = (0, 0, 0)
                        saw_partial_queue = False
                        while True:
                            data = poll(job_id)
                            previous = _progress(data, previous, errors)
                            if data['state'] == 'running':
                                live += 1
                                saw_partial_queue |= 0 < previous[0] < len(MEMBERS)
                            if task.done() or time.monotonic() > submitted + 3 * MAX_SECONDS:
                                break
                        report, = task.result(timeout=MAX_SECONDS + 1)
                        if data['state'] not in ('partial', 'succeeded'):
                            data = poll(job_id)
                            _progress(data, previous, errors)
                        if report['job_id'] != job_id or report['state'] != data['state']:
                            errors['worker_identity'] += 1
                        _validate(data, fixture, check, errors)
                        grew += int(saw_partial_queue and data['progress']['total'] == len(MEMBERS))
                        overlapped += int(fixture.overlap)
                        checked += len(fixture.checked)
                        jobs += 1
                        job_ms.append((time.monotonic() - submitted) * 1000)
                    if service.queue_state()['depth']:
                        errors['backlog'] += 1
                    sample()
            except Exception as exc:
                errors[type(exc).__name__] += 1
            finally:
                worker.stop()
        worker_stopped = worker_thread is None or not worker_thread.is_alive()
        if not worker_stopped:
            errors['worker_alive'] += 1
        depth = service.queue_state()['depth']
        states = dict(conn.execute('SELECT state,count(*) FROM job GROUP BY state'))
        observations = conn.execute('SELECT count(*) FROM observations').fetchone()[0]
        linked = conn.execute(
            "SELECT count(*) FROM job_item j JOIN observations o ON o.id=j.observation_id "
            "AND j.endpoint_id=o.endpoint_id AND j.job_id=o.job_id WHERE j.state='done'").fetchone()[0]
        if (depth or sum(states.values()) != jobs or linked != checked
                or states.get('partial', 0) != jobs // 2 or states.get('succeeded', 0) != jobs // 2
                or conn.execute('SELECT count(*) FROM job_item').fetchone()[0] != jobs * len(MEMBERS)
                or observations != checked or conn.execute('PRAGMA foreign_key_check').fetchone()
                or conn.execute('PRAGMA quick_check').fetchone()[0] != 'ok'):
            errors['database'] += 1

    elapsed = time.monotonic() - start
    rss = [item[2] for item in samples]
    early, late = (statistics.median(window) for window in _windows(rss))
    if late - early > growth_mib:
        errors['memory_growth'] += 1
    if jobs and not grew:
        errors['no_live_queue_growth'] += 1
    if not jobs and not errors:
        errors['no_jobs'] += 1
    first, last = _windows(read_ms)
    early_jobs, late_jobs = _windows(worker_ms)
    return dict(seconds=round(elapsed, 2), requested_seconds=seconds, jobs=jobs, observations=observations,
                jobs_per_s=round(jobs / elapsed, 3), checks_per_s=round(checked / elapsed, 3),
                live_polls=live, queues_seen_growing=grew, checks_before_slow_reply=overlapped,
                peak_queue_depth=peak_depth, final_queue_depth=depth, submit=_summary(submit_ms),
                job_states=states, worker_stopped=worker_stopped, worker=_summary(worker_ms),
                worker_second_fifth=_summary(early_jobs), worker_final_fifth=_summary(late_jobs),
                progress=_summary(read_ms), progress_second_fifth=_summary(first), progress_final_fifth=_summary(last),
                submit_to_terminal_poll=_summary(job_ms), statuses=dict(statuses), errors=dict(errors),
                budget_mib=budget_mib, growth_limit_mib=growth_mib, peak_sampled_mib=max(rss),
                second_fifth_mib=round(early, 2), final_fifth_mib=round(late, 2),
                growth_mib=round(late - early, 2), samples=samples)


def benchmark(*, seconds=180, budget_mib=512, growth_mib=32):
    if (any(type(value) is not int for value in (seconds, budget_mib, growth_mib))
            or not 1 <= seconds <= 600 or not 1 <= budget_mib <= 1024 or not 1 <= growth_mib <= 256):
        raise ValueError('benchmark bounds exceeded')
    with offline_network() as attempts, tempfile.TemporaryDirectory() as folder:
        result = _exercise(Path(folder), seconds, budget_mib, growth_mib)
        attempts.collect_children()
    result['external_attempts'] = len(attempts)
    result['workspace_removed'] = not Path(folder).exists()
    result['ok'] = not attempts and not result['errors'] and result['workspace_removed']
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--seconds', default=180, type=int)
    parser.add_argument('--budget-mib', default=512, type=int)
    parser.add_argument('--growth-mib', default=32, type=int)
    try:
        report = benchmark(**vars(parser.parse_args()))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['ok'] else 1)
