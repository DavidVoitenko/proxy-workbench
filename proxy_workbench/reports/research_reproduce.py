"""Fixed offline HTTP comparisons for the research-report command."""
import asyncio
from contextlib import closing
import csv
import hashlib
import io
import json
import sqlite3
import sys
from types import SimpleNamespace

import httpx

from proxy_workbench.base import http_outcomes
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base.branding import PRODUCT_VERSION


SCHEMA = 'research-fixtures/1'
COLUMNS = ('sequence', 'http_status', 'bytes_counted', 'outcome', 'reference_state', 'length_change', 'passed')
# HTTP status, repeated byte and length. No addresses, live inputs or response files.
FIXTURES = ((200, 65, 16), (200, 66, 16), (200, 65, 15), (200, 65, 17),
            (403, 65, 16), (502, 65, 16), (None, None, 0), (200, 65, 16))
REFERENCE = b'A' * 16


def _config():
    rule = dict(url='https://fixture.invalid/', method='GET', statuses=[200],
                min_body_bytes=len(REFERENCE), max_body_bytes=len(REFERENCE),
                sha256=hashlib.sha256(REFERENCE).hexdigest())
    options = SimpleNamespace(timeout=5, attempts=1, max_bytes=1024, request_profile='workbench')
    return proxytool.validate_targets([rule], options)


async def _run(config):
    target, = config['targets']
    rows = []
    calls = []

    def respond(request):
        status, byte, size = FIXTURES[len(calls)]
        calls.append(request.method)
        if status is None:
            raise httpx.ConnectTimeout('fixture')
        return httpx.Response(status, content=bytes([byte]) * size)

    def client(_proxy, _config):
        return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False, follow_redirects=False)

    for number, (status, _, _) in enumerate(FIXTURES, 1):
        sample = await proxytool.request_once('', target, config, proxytool.Rate(0), client_factory=client)
        if len(calls) != number or calls[-1] != 'GET' or sample['status'] != status:
            raise ValueError
        row = proxytool.summarize('', [dict(sample, target=0, attempt=1)], config)
        outcome = sample['outcome']
        length = sample.get('reference_length')
        state = http_outcomes.reference_state(row)
        if (outcome not in ('passed', 'hash_mismatch', 'assertion', 'response_limit',
                            'forbidden', 'http_5xx', 'transport_error')
                or length not in (None, 'longer', 'shorter')
                or type(sample['bytes']) is not int or not 0 <= sample['bytes'] <= len(REFERENCE)
                or state not in ('matched', 'changed', 'unverified')):
            raise ValueError
        rows.append((number, status, sample['bytes'], outcome, state, length,
                     int(proxytool.result_allowed(row, 1.0))))
    # The repeated reference brackets the negative controls. A broken setup
    # must not produce a reproducible report of infrastructure failures.
    if rows[0][1:] != rows[-1][1:] or not rows[0][-1] or any(row[-1] for row in rows[1:-1]):
        raise ValueError
    return rows


def _database(rows):
    with closing(sqlite3.connect(':memory:')) as conn:
        conn.execute('PRAGMA page_size=4096')
        conn.execute('PRAGMA user_version=1')
        conn.execute('''CREATE TABLE measurements(
            sequence INTEGER PRIMARY KEY, http_status INTEGER, bytes_counted INTEGER NOT NULL,
            outcome TEXT NOT NULL, reference_state TEXT NOT NULL, length_change TEXT,
            passed INTEGER NOT NULL CHECK(passed IN (0,1))) STRICT''')
        conn.executemany('INSERT INTO measurements VALUES(?,?,?,?,?,?,?)', rows)
        conn.commit()
        raw = conn.serialize()
    with closing(sqlite3.connect(':memory:')) as reader:
        reader.deserialize(raw)
        if (reader.execute('PRAGMA integrity_check').fetchall() != [('ok',)]
                or reader.execute('SELECT * FROM measurements ORDER BY sequence').fetchall() != rows):
            raise ValueError
    return raw


def _protocol(config):
    target, = config['targets']
    protocol = dict(schema=SCHEMA, workbench=PRODUCT_VERSION, python=sys.version.split()[0],
                    sqlite=sqlite3.sqlite_version, httpx=httpx.__version__, transport='MockTransport',
                    runs=2, workers=1, requests_per_second=0, attempts=config['attempts'],
                    timeout_seconds=config['timeout'], max_bytes=config['max_bytes'],
                    request_profile=config['request_profile'], method=target['method'],
                    accepted_statuses=target['statuses'], min_success=1.0, follow_redirects=False,
                    reference_sha256=target['sha256'], exact_bytes=target['max_body_bytes'],
                    fixtures=[dict(sequence=i, status=status, fill_byte=byte, size_bytes=size,
                                   fault='ConnectTimeout' if status is None else None)
                              for i, (status, byte, size) in enumerate(FIXTURES, 1)])
    return (json.dumps(protocol, indent=2, sort_keys=True, allow_nan=False) + '\n').encode('ascii')


def build():
    """Compare two fresh runs before preparing any files."""
    config = _config()
    rows = asyncio.run(_run(config))
    if rows != asyncio.run(_run(_config())):
        raise ValueError
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(COLUMNS)
    writer.writerows(rows)
    method = f"""# Offline HTTP reference measurements

Proxy Workbench {PRODUCT_VERSION} · {SCHEMA}

Run the fixed set again in a new directory or compare an existing one.

    python -m proxy_workbench research-report --reproduce --output NEW_DIRECTORY
    python -m proxy_workbench research-report --reproduce --verify --output EXISTING_DIRECTORY

Use the software versions recorded in protocol.json. Its fixtures array gives
the exact order. For an HTTP response repeat fill_byte exactly size_bytes times
and supply its byte count as Content-Length. The timeout fixture raises
ConnectTimeout before any response. The first and last bodies are identical
positive controls. Every request gets a fresh in-memory HTTPX MockTransport
client. There is one attempt per fixture, no pacing, no redirects and no DNS
or socket connection. The request size cap is further limited by exact_bytes.

The Workbench HTTP checker tests the status, exact body length and SHA-256.
The normal result threshold decides passed (1 or 0). bytes_counted is capped
at exact_bytes. A confirmed length change is separate from a hash mismatch.
An absent status or length change is blank in CSV and NULL in SQLite.

Two sequential runs must agree on every exported field. The tables contain
one copy of those results, ordered by sequence. Elapsed time and wall clocks
are omitted. This measures checker behavior on fixed inputs. It cannot
establish real proxy performance or reconstruct historical network traffic.
"""
    return {'protocol.json': _protocol(config), 'methodology.md': method.encode('utf-8'),
            'measurements.csv': stream.getvalue().encode('ascii'), 'dataset.sqlite': _database(rows)}
