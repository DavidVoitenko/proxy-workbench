"""Bounded local HTTP reads across verified synthetic export publications."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import statistics
import sys
import tempfile
import threading
import time
from unittest.mock import patch
import weakref

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network
from tests.support.soak_api import percentile, rss_mib


PATHS = ('/status', '/proxies?limit=32', '/proxies?country=DE&limit=16',
         '/proxies?protocol=http&limit=32', '/random?country=FR&limit=4')
CLIENTS = 4


def _snapshot(directory, prefix, count, now):
    records = [ws.measurement(f'http://{prefix}-{i}.invalid:8080', now=now, age=10,
                              valid_for=3600, country='DE' if i % 2 == 0 else 'FR')
               for i in range(count)]
    return exportsvc.write_snapshot(
        directory, records, scope=exportsvc.ExportScope(identity=core.Scope('public-base', ws.profile_id(), 1)),
        now=now, options=exportsvc.ExportOptions(readonly=False),
        client=exportsvc.resolve_client_target(environ={}))


def _validate(body, path, prefix, rows):
    if path == '/status':
        if body['reader_state'] != 'ok' or body['available'] != rows:
            raise ValueError('status')
        return
    page = body['proxies']
    limit = int(path.rpartition('=')[2])
    if len(page) != limit or body['count'] != limit or body['stale']:
        raise ValueError('count')
    for row in page:
        if (not row['proxy'].startswith('http://' + prefix + '-') or row['freshness'] != 'fresh'
                or ('country=' in path and row['country'] != path.split('country=')[1][:2])):
            raise ValueError('mixed_generation_or_filter')


def _summary(times):
    if not times:
        return {'requests': 0}
    return dict(requests=len(times), p50_ms=percentile(times, .50),
                p95_ms=percentile(times, .95), max_ms=round(max(times), 2))


def _exercise(home, seconds, rows, rps, switch_s, budget_mib):
    directory = home / 'exports'
    now = time.time()
    snapshots = [_snapshot(directory, name, rows, now) for name in ('amber', 'blue')]
    prefixes = dict(zip((item.generation for item in snapshots), ('amber', 'blue')))
    exportsvc.publish(snapshots[0], directory, confirm=True)
    server = api.make_api_server(home, host='127.0.0.1', port=0, token='local-fixture', execute_jobs=False)
    thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
    thread.start()
    guard = threading.Lock()
    stop = threading.Event()
    switches, reads, reloads, views, memory = [], [], [], [], []
    errors, statuses = Counter(), Counter()
    original_load = exportsvc.load_snapshot

    def load(*args, **kwargs):
        # Plain wrapper: Mock would keep a reference to every invocation.
        start = time.monotonic()
        result = original_load(*args, **kwargs)
        reloads.append((start, time.monotonic(), result.generation))
        return result

    def request(path):
        start = time.monotonic()
        status, generation, error = None, None, None
        try:
            response = client.get(path)
            status = response.status_code
            response.raise_for_status()
            body = response.json()
            generation = body['generation']
            _validate(body, path, prefixes[generation], rows)
        except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
            error = type(exc).__name__
        with guard:
            reads.append((start, time.monotonic(), path, generation))
            statuses[str(status)] += 1
            if error:
                errors[error] += 1

    def reader(index):
        # Stagger the four workers, and never catch up missed slots in a burst.
        due = started + index / rps
        number = index
        while due < end and not stop.wait(max(0, due - time.monotonic())):
            current = time.monotonic()
            if current >= end:
                break
            request(PATHS[number % len(PATHS)])
            due = current + CLIENTS / rps
            number += CLIENTS

    def sample():
        rss = rss_mib()
        memory.append((round(time.monotonic() - started, 2), rss))
        if rss > budget_mib:
            stop.set()

    try:
        base = f'http://127.0.0.1:{server.server_port}'
        with patch.object(exportsvc, 'load_snapshot', load), httpx.Client(
                base_url=base, timeout=10, trust_env=False, follow_redirects=False,
                headers={'Authorization': 'Bearer local-fixture'}) as client:
            started = time.monotonic()
            end = started + seconds
            sample()
            due, sampling = started + switch_s, started + 1
            with ThreadPoolExecutor(max_workers=CLIENTS) as pool:
                tasks = [pool.submit(reader, i) for i in range(CLIENTS)]
                try:
                    while not stop.wait(max(0, min(due, sampling, end) - time.monotonic())):
                        stamp = time.monotonic()
                        if stamp >= end:
                            break
                        if stamp >= due:
                            if server.exports._cached is not None:
                                views.append(weakref.ref(server.exports._cached))
                            item = snapshots[(len(switches) + 1) % 2]
                            exportsvc.publish(item, directory, confirm=True)
                            switches.append((stamp, time.monotonic(), item.generation))
                            due += switch_s
                        if stamp >= sampling:
                            sample()
                            sampling += 1
                finally:
                    stop.set()
                for task in tasks:
                    task.result()
            sample()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    elapsed = time.monotonic() - started
    timings, overlapping, hot = [], [], []
    for before, after, path, generation in reads:
        # A concurrent publication may land anywhere during this response.
        allowed = {snapshots[0].generation}
        for change, done, published in switches:
            if change > after:
                break
            if done < before:
                allowed.clear()
            allowed.add(published)
        if generation not in allowed:
            errors['unexpected_generation'] += 1
        ms = 1000 * (after - before)
        timings.append(ms)
        (overlapping if any(lo <= after and before <= hi for lo, hi, _ in reloads) else hot).append(ms)
    window = max(1, len(memory) // 5)
    early = statistics.median(rss for _, rss in memory[window:2 * window] or memory)
    late = statistics.median(rss for _, rss in memory[-window:])
    peak = max(rss for _, rss in memory)
    expected = [snapshots[0].generation] + [item[2] for item in switches]
    actual = [item[2] for item in reloads]
    return dict(seconds=round(elapsed, 2), rows=rows, clients=CLIENTS, rps_limit=rps,
                switch_seconds=switch_s, switches=len(switches), loads=len(reloads),
                one_load_per_publication=expected == actual, prior_views_alive=sum(ref() is not None for ref in views),
                ranked_bytes=[item.manifest['ranked.json']['bytes'] for item in snapshots],
                statuses=dict(statuses), errors=dict(errors), http=_summary(timings),
                initial_http_ms=round(1000 * (min(reads)[1] - min(reads)[0]), 2) if reads else None,
                during_load=_summary(overlapping), repeat=_summary(hot),
                snapshot_load_ms=[round(1000 * (hi - lo), 2) for lo, hi, _ in reloads],
                budget_mib=budget_mib, peak_sampled_mib=peak, second_fifth_mib=round(early, 2),
                final_fifth_mib=round(late, 2), growth_mib=round(late - early, 2),
                samples=memory, server_stopped=not thread.is_alive())


def benchmark(*, seconds=120, rows=20000, rps=8, switch_s=10, budget_mib=512):
    if not (1 <= seconds <= 600 and 64 <= rows <= 30000 and 1 <= rps <= 16
            and 1 <= switch_s <= 600 and 1 <= budget_mib <= 1024):
        raise ValueError('benchmark bounds exceeded')
    with offline_network() as attempts, tempfile.TemporaryDirectory() as folder:
        result = _exercise(Path(folder), seconds, rows, rps, switch_s, budget_mib)
        attempts.collect_children()
        result['external_attempts'] = len(attempts)
    result['ok'] = (not attempts and not result['errors'] and result['server_stopped']
                    and result['peak_sampled_mib'] <= budget_mib and result['one_load_per_publication']
                    and result['http']['requests'] > 0)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', default=120, type=int)
    parser.add_argument('--rows', default=20000, type=int)
    parser.add_argument('--rps', default=8, type=int)
    parser.add_argument('--switch-s', default=10, type=int)
    parser.add_argument('--budget-mib', default=512, type=int)
    try:
        report = benchmark(**vars(parser.parse_args()))
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['ok'] else 1)
