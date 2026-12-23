"""Measure conditional private digest reads on synthetic jobs over loopback HTTP."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.proxies.health.test_api_digest170 import JobDigest


def benchmark():
    fixture = JobDigest()
    try:
        # The fixture runs the real worker against an in-memory HTTPS mock,
        # guards sockets and owns a temporary database and a scoped API key.
        fixture.setUp()
        keys = [fixture.complete() for _ in range(20)]
        fixture.calls.clear()
        now = time.time() + 120
        with fixture.conn:
            fixture.conn.execute("UPDATE observations SET verdict=json_set(verdict,'$.valid_until',?)", (now + 60,))
        fixture.service.clock = lambda: now
        path = 'progress?ids=' + ','.join(keys) + '&digest=true'
        headers = {'Authorization': 'Bearer reader'}
        confirmed = [6] * len(keys)
        checksum = hashlib.sha256()

        def poll(changed):
            start = time.perf_counter_ns()
            cpu_start = time.process_time_ns()
            reply = fixture.http.get(path, headers=headers)
            cpu = (time.process_time_ns() - cpu_start) / 1e6
            elapsed = (time.perf_counter_ns() - start) / 1e6
            fixture.assertEqual(reply.status_code, 200 if changed else 304)
            if changed:
                data = reply.json()
                fixture.assertEqual(data['visible'], len(keys))
                fixture.assertEqual([row['id'] for row in data['items']], keys)
                for i, row in enumerate(data['items']):
                    fixture.assertEqual(row['digest']['queue']['confirmed'], confirmed[i])
                    row['id'] = i  # Different worker runs generate different job IDs.
                checksum.update(json.dumps(data, sort_keys=True).encode())
            else:
                fixture.assertEqual((reply.content, reply.headers['etag']), (b'', headers['If-None-Match']))
            headers['If-None-Match'] = reply.headers['etag']
            return elapsed, cpu

        first = poll(True)
        times = {n: [] for n in (0, 1, 4, 20)}
        for _ in range(10):
            for changed, values in times.items():
                with fixture.conn:
                    if changed:
                        fixture.conn.execute('BEGIN')
                    for i in range(changed):
                        confirmed[i] = 5 if confirmed[i] == 6 else 6
                        # Change one saved observation per job without adding
                        # events or changing the progress counters.
                        fixture.conn.execute("""
                            UPDATE observations SET verdict=json_set(verdict,'$.valid_until',?)
                            WHERE rowid=(SELECT min(rowid) FROM observations WHERE job_id=?)""",
                            (now + (60 if confirmed[i] == 6 else -1), keys[i]))
                values.append(poll(changed))
        fixture.assertEqual(fixture.calls, [])
        result = {}
        for i, label in enumerate(('http_ms', 'process_cpu_ms')):
            result[label] = {'first': round(first[i], 3),
                             **{n: round(median(pair[i] for pair in v), 3) for n, v in times.items()}}
        return dict(result, normalized_sha256=checksum.hexdigest())
    finally:
        if not fixture.doCleanups():
            raise RuntimeError('fixture cleanup or offline guard failed')


if __name__ == '__main__':
    print(json.dumps(benchmark(), indent=2))
