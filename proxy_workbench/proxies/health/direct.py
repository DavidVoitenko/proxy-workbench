"""One explicitly approved direct GET for a recent failure or a recovered service."""
from contextlib import closing
from pathlib import Path
import sqlite3
import time

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics, maintenance
from . import local_failures, history


def _limit(config):
    cap = config['max_bytes']
    target = config['targets'][0].get('max_body_bytes', cap)
    if any(type(n) is not int or not 0 < n < 2**53 for n in (cap, target)):
        raise ValueError
    return min(cap, target, diagnostics.DEFAULT_CONTROL_LIMITS.max_bytes)


def counter(config):
    return dict(state='unknown', bytes=0, limit_bytes=_limit(config))


def validate(config, probe, body):
    """Recheck the bounded counter even when the checkpoint binding matches."""
    if type(body) is not dict or body.keys() != {'state', 'bytes', 'limit_bytes'}:
        raise ValueError
    state, count, cap = body['state'], body['bytes'], body['limit_bytes']
    if (type(cap) is not int or cap != _limit(config) or type(count) is not int or not 0 <= count <= cap
            or state not in ('complete', 'interrupted', 'limit', 'unknown')
            or state == 'limit' and count != cap or state == 'interrupted' and count == cap
            or (state != 'unknown' or count) and (
                probe.get('status') != 200 or probe.get('ok') is not True or probe.get('code') is not None)):
        raise ValueError
    return body


async def count_response(response, body):
    """Count identity payload only. Never request an overflow chunk or decode content."""
    import httpx

    headers = response.headers
    if response.status_code != 200 or headers.get('content-encoding', 'identity').lower() != 'identity':
        return
    length = headers.get('content-length')
    transfer = headers.get('transfer-encoding')
    if transfer is not None and (transfer.lower() != 'chunked' or length is not None):
        return
    if length is not None and (len(length) > 20 or not length.isascii() or not length.isdecimal()):
        return
    expected = int(length) if length is not None else None
    cap = body['limit_bytes']
    try:
        async for chunk in response.aiter_raw():
            received = body['bytes'] + len(chunk)
            body['bytes'] = min(received, cap)
            if received >= cap:
                body['state'] = 'complete' if received == cap == expected else 'limit'
                return
    except (httpx.RemoteProtocolError, httpx.ReadError):
        body['state'] = 'interrupted'
        return
    # Close-delimited messages cannot distinguish a premature close from EOF.
    if expected is not None and body['bytes'] < expected:
        body['state'] = 'interrupted'
    elif transfer or body['bytes'] == expected:
        body['state'] = 'complete'


def measure(directory, job, item, approved_url, *, service=None, confirm_recovery=False):
    """Use Desktop's exact target, expiry, address and TLS checks without a GUI."""
    index = 0 if service is None else service - 1
    path = Path(directory).absolute() / db.DB_FILENAME

    def target(conn, now):
        if confirm_recovery and service is None:
            raise local_failures.LocalFailureError('control_recovery')
        return history.desktop_target(conn, job, item, now, index, confirm_recovery=confirm_recovery)

    try:
        with history.snapshot(directory, job) as (conn, *_):
            scope, config, binding, until = target(conn, time.time())
        if approved_url != config['targets'][index]['url']:
            raise local_failures.LocalFailureError('control_target')
        body = counter(config) if service is None else None
        started = time.time()
        clock = time.monotonic()

        def remaining():
            now = time.time()
            left = until - max(now, started + (time.monotonic() - clock))
            if left <= 0 or now < started:
                raise local_failures.LocalFailureError('control_expired')
            return left

        def verify():
            with history.snapshot(directory, job) as (current, *_):
                if target(current, time.time())[2] != binding:
                    raise local_failures.LocalFailureError('control_changed')

        control = history.run_desktop_control(config, remaining, verify, body=body, index=index)
        finished = time.time()
        remaining()
        probe = control['probes'][-1]
        facts = dict(history._facts(config, control, index), started=started)
        if body is not None:
            facts['direct_body'] = validate(config, probe, body)
        # Never create or upgrade a missing database, or hold a write transaction over I/O.
        if path.parent.is_symlink() or path.is_symlink():
            raise ValueError
        with (maintenance.exclusive_lock(path.parent / 'workbench.lock'),
              closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True)) as conn, conn):
            conn.row_factory = sqlite3.Row
            conn.execute('PRAGMA foreign_keys=ON')
            conn.execute('BEGIN IMMEDIATE')
            if target(conn, finished)[2] != binding:
                raise local_failures.LocalFailureError('control_changed')
            history._write_control(conn, scope, config, finished, facts)
        result = dict(saved=True, http_status=probe.get('status'))
        if body is not None:
            result['direct_body'] = body
        else:
            result['service'] = service
        return result
    except local_failures.LocalFailureError:
        raise
    except (ValueError, OSError, RuntimeError, KeyError, TypeError, AttributeError, RecursionError,
            OverflowError, sqlite3.Error, db.DbError):
        raise local_failures.LocalFailureError('control_unavailable') from None
