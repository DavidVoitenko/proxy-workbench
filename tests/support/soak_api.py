"""Run with python -m tests.support.soak_api --seconds 900. Only a temporary local API is used."""
import argparse
import asyncio
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import math
import os
from pathlib import Path
import sqlite3
import statistics
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


def rss_mib():
    # Current resident memory of this process (server, worker and clients).
    kb = subprocess.check_output(['ps', '-o', 'rss=', '-p', str(os.getpid())], text=True)
    return round(int(kb) / 1024, 2)


def percentile(values, fraction):
    return round(sorted(values)[math.ceil(len(values) * fraction) - 1], 2)


def checks(home):
    """How many checks the history of this folder holds."""
    path = home / db.DB_FILENAME
    if not path.is_file():
        return 0
    with closing(sqlite3.connect(path)) as conn:
        return conn.execute('SELECT count(*) FROM observations').fetchone()[0]


def exercise(home, seconds, note=lambda name, value: None):
    """Jobs and readers for so many seconds. A folder of an earlier run is continued. `note` gets every measured time."""
    hosts = [f'http://192.0.2.{i}:8080' for i in range(1, 25)]
    config = p.validate_targets([dict(url='https://service.invalid/check', contains='ok')],
                                SimpleNamespace(attempts=1, timeout=3, max_bytes=1024))
    earlier = checks(home)
    if not earlier:
        with p.Workbench(home) as workbench:
            store_profile(workbench.conn, 'local', config)
            for host in hosts:
                add_candidate(workbench.conn, host)
            workbench.conn.commit()

    def fixture(proxy, config):
        async def answer(request):
            await asyncio.sleep(.01)
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    identities = [apiv1.Principal(f'fixture-{i}', permissions=frozenset(apiv1.PERMISSIONS)) for i in range(5)]
    keys = FakeKeys(identities)
    keys.audit_log = deque(maxlen=32)  # do not benchmark an unbounded test recorder
    with patch.object(api, 'LegacyKeyStore', return_value=keys):
        server = api.make_api_server(home, host='127.0.0.1', port=0, execute_jobs=False)
    thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    stop = threading.Event()
    latest = deque(maxlen=1)
    errors = Counter()
    statuses = Counter()
    timings = Counter()
    memory = []
    mutex = threading.Lock()
    worker = jobrunner.JobRunner(home)
    started = time.monotonic()
    end = started + seconds

    def request(client, method, path, expected, **options):
        before = time.monotonic()
        result = client.request(method, path, **options)
        elapsed = round(1000 * (time.monotonic() - before))
        with mutex:
            statuses[result.status_code] += 1
            timings[elapsed] += 1
        note('api_ms', elapsed)
        if result.status_code != expected:
            raise AssertionError((method, result.status_code, result.text[:120]))
        return result.json()

    def client(index):
        return httpx.Client(base_url=base, timeout=10, trust_env=False,
                            headers={'Authorization': 'Bearer ' + identities[index].key_id})

    def read(index):
        reads = 0
        with client(index) as http:
            while not stop.is_set() and time.monotonic() < end:
                try:
                    if latest and (reads + index) % 3:
                        job_id = latest[0]
                        snap = request(http, 'GET', '/v1/jobs/' + job_id + '?progress=true', 200)
                        progress = snap['progress']
                        if progress['total'] != len(hosts) or (
                                progress['finished'] + progress['unfinished'] != len(hosts)):
                            raise AssertionError('inconsistent progress')
                    else:
                        request(http, 'GET', '/v1/jobs?limit=8', 200)
                except (AssertionError, KeyError, ValueError, httpx.HTTPError) as exc:
                    with mutex:
                        errors[type(exc).__name__] += 1
                        if sum(errors.values()) == 1:
                            print('first error', str(exc)[:160], flush=True)
                reads += 1
                stop.wait(.35)

    count = 0
    try:
        with patch.object(p, 'proxy_client', fixture), ThreadPoolExecutor(max_workers=4) as readers, client(0) as http:
            futures = [readers.submit(read, i) for i in range(1, 5)]
            try:
                while time.monotonic() < end:
                    tick = time.monotonic()
                    job = request(http, 'POST', '/v1/checks/recheck', 202,
                                  headers={'Idempotency-Key': f'local-{earlier}-{count}'},
                                  json={'profile_id': 'local', 'collection_id': db.PUBLIC_COLLECTION_ID,
                                        'workers': 4, 'rate': 50})
                    latest.append(job['job_id'])
                    result, = worker.run_pending()
                    if result['state'] != 'succeeded' or result['job_id'] != latest[0]:
                        raise AssertionError('worker did not complete its own job')
                    done = request(http, 'GET', '/v1/jobs/' + latest[0] + '?progress=true', 200)
                    if (done['passed'], done['requests'], done['progress']['finished']) != (len(hosts),) * 3:
                        raise AssertionError('incomplete job')
                    count += 1
                    note('job_ms', round(1000 * (time.monotonic() - tick)))
                    note('checks', len(hosts))
                    elapsed = round(time.monotonic() - started, 2)
                    memory.append((elapsed, rss_mib()))
                    if count == 1 or count % 10 == 0:
                        with mutex:
                            print(json.dumps(dict(seconds=elapsed, jobs=count, rss_mib=memory[-1][1],
                                                  requests=sum(statuses.values()), errors=sum(errors.values()))),
                                  flush=True)
                    stop.wait(max(0, min(end, tick + 4) - time.monotonic()))
            finally:
                stop.set()
            for future in futures:
                future.result()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    with closing(sqlite3.connect(home / db.DB_FILENAME)) as conn:
        observations = conn.execute('SELECT count(*) FROM observations').fetchone()[0]
        if (observations != earlier + count * len(hosts) or list(conn.execute('PRAGMA foreign_key_check'))
                or conn.execute('PRAGMA quick_check').fetchone()[0] != 'ok'):
            raise AssertionError('database verification failed')
    window = max(1, len(memory) // 5)
    latencies = list(timings.elements())
    report = dict(seconds=round(time.monotonic() - started, 2), jobs=count, checks=observations - earlier,
                  requests=sum(statuses.values()), statuses=dict(statuses), errors=dict(errors),
                  p50_ms=percentile(latencies, .50), p95_ms=percentile(latencies, .95),
                  p99_ms=percentile(latencies, .99), peak_mib=max(rss for _, rss in memory),
                  second_fifth_mib=statistics.median(rss for _, rss in memory[window:2 * window] or memory),
                  final_fifth_mib=statistics.median(rss for _, rss in memory[-window:]), samples=memory)
    print(json.dumps(report), flush=True)
    if errors:
        raise AssertionError('API errors during soak')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=900)
    seconds = parser.parse_args().seconds
    if seconds < 1:
        parser.error('seconds must be positive')
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory), seconds)
