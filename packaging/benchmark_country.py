"""Time the GUI's country filter with a synthetic, published profile.

Run from the repository root with python packaging/benchmark_country.py.
Never opens the user's database, reads live feeds, or contacts a public address.
"""
from contextlib import contextmanager
import json
from pathlib import Path
import statistics
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


@contextmanager
def fixture():
    case = unittest.TestCase()
    try:
        yield case
    finally:
        if not case.doCleanups():
            raise RuntimeError('Could not close the temporary fixture')


def bench(case, count=200_000):
    profile = ws.profile_id()
    now = int(time.time())
    home = ws.build_data((), publish=False, case=case)
    conn = ws.core.open_db(home / 'proxies.sqlite3')
    try:
        with conn:
            conn.execute('BEGIN')
            for i in range(count):
                # Generated identifiers only. No checker is invoked.
                proxy = f'http://11.{i // 65536}.{(i // 256) % 256}.{i % 256}:8423'
                row = ws.measurement(proxy, now=now, age=20, country='DE' if i % 100 == 0 else 'CH')
                ws.support.store_result(conn, (profile, proxy, row))
        keys = ('proxy', 'collection_id', 'profile_id', 'profile_revision', 'network_id',
                'access_id', 'access_revision', 'checked_at', 'valid_until', 'min_target_reliability', 'reliability')
        published = [{k: row[k] for k in keys} for row in
                     (json.loads(value) for value, in conn.execute('SELECT payload FROM results'))]
    finally:
        conn.close()
    ws.publish_generation(home, published, profile, now=now)
    del published
    server = ws.ServerFixture(home)
    case.addCleanup(server.close)
    measurements, seen = [], set()
    for offset in range(0, 600, 100):
        start = time.perf_counter()
        response = server.client.get('/api/results', params=dict(
            view='fresh', country='DE', limit=100, offset=offset, explain=1, sort='recommended', detail_tokens=1
        ), timeout=120)
        response.raise_for_status()
        page = response.json()
        measurements.append(round(1000 * (time.perf_counter() - start), 1))
        addresses = {row['proxy'] for row in page['rows'] if row['country'] == 'DE'}
        matches = (count + 99) // 100
        if (len(addresses) != 100 or seen.intersection(addresses) or not page['published']
                or page['total'] != matches or page['filter_stats']['hidden']['country'] != count - matches):
            raise RuntimeError('Unexpected page, overlap or filter counts')
        seen.update(addresses)
    return dict(records=count, matches=matches, cold_ms=measurements[0],
                pages_ms=measurements[1:], median_warm_ms=statistics.median(measurements[1:]))


if __name__ == '__main__':
    with offline_network() as problems, fixture() as cleanup:
        report = bench(cleanup)
    if problems:
        raise RuntimeError('Unexpected network request')
    print(json.dumps(report))
