"""One hour of the existing local API and fake check server, sampled on Linux."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import statistics
import sys
import tempfile
import threading
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.support import soak_api
from tests.support.offline_guard import offline_network


MINUTES = 60
LIMITS = {'rss_kib': 16 * 1024, 'threads': 3, 'files': 5}


def parse_status(raw):
    """Linux reports current RSS in KiB. VmHWM is a peak and never goes down."""
    if type(raw) is not bytes or len(raw) > 65536:
        raise ValueError('invalid process status')
    values = {}
    for line in raw.splitlines():
        field, _, value = line.partition(b':')
        if field not in (b'VmRSS', b'Threads'):
            continue
        unit = rb'[ \t]+kB' if field == b'VmRSS' else b''
        match = re.fullmatch(rb'[ \t]*([1-9][0-9]{0,11})' + unit + rb'[ \t]*', value)
        if not match or field in values:
            raise ValueError('invalid process counter')
        values[field] = int(match[1])
    if len(values) != 2:
        raise ValueError('missing process counter')
    return values[b'VmRSS'], values[b'Threads']


def counters():
    with open('/proc/self/status', 'rb') as stream:
        return parse_status(stream.read(65537))


def snapshot():
    rss, threads = counters()
    with os.scandir('/proc/self/fd') as entries:
        files = -1  # Exclude scandir's own descriptor.
        for _ in entries:
            files += 1
            if files > 1_000_000:
                raise ValueError('file limit exceeded')
    return dict(rss_kib=rss, threads=threads, files=files)


def growth(samples):
    if len(samples) != MINUTES:
        raise ValueError('incomplete hour')
    growing = {}
    for name, threshold in LIMITS.items():
        values = [row.get(name) for row in samples]
        if any(type(value) is not int or not 0 <= value < 10**12 for value in values):
            raise ValueError('invalid sample')
        # Ignore warm-up, single spikes and a one-time increase followed by a plateau.
        blocks = [statistics.median(values[i:i+10]) for i in range(10, MINUTES, 10)]
        if blocks[-1] - blocks[0] >= threshold and sum(b > a for a, b in zip(blocks, blocks[1:])) >= 3:
            growing[name] = blocks
    return growing


def sample(stop, start):
    rows = []
    for minute in range(1, MINUTES + 1):
        due = start + minute * 60
        if stop.wait(max(0, due - time.monotonic())):
            break
        if time.monotonic() - due >= 60:
            raise RuntimeError('missed a minute')
        row = dict(minute=minute, cpu_seconds=round(time.process_time(), 2), **snapshot())
        print(json.dumps(row), flush=True)
        rows.append(row)
    return rows


def main():
    snapshot()  # Check procfs before starting the workload.
    with offline_network() as attempts, tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(1) as pool:
        stop = threading.Event()
        measurements = pool.submit(sample, stop, time.monotonic())
        try:
            # Use the same live counter for the fixture's per-job log, without spawning ps for every job.
            with patch.object(soak_api, 'rss_mib', lambda: round(counters()[0] / 1024, 2)):
                soak_api.exercise(Path(folder), MINUTES * 60)
            rows = measurements.result(timeout=65)
        finally:
            stop.set()
        attempts.collect_children()
        if attempts:
            raise RuntimeError('external network attempt')
    growing = growth(rows)
    print(json.dumps(dict(sustained_growth=growing)))
    return int(bool(growing))


if __name__ == '__main__':
    raise SystemExit(main())
