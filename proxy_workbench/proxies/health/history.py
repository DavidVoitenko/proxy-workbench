"""Pair explicit controls with public jobs and read bounded local evidence."""
from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics
from . import local_failures
from ..results import quality


_CONTROL = 'direct_http_v1'


def _binding(scope, config, at, facts):
    # Job names, URLs and request metadata never enter the checkpoint.
    from ..jobs.runner import _sample_profile_digest
    return _sample_profile_digest([scope['job_id'], scope['profile_id'], scope['profile_revision'],
                                   config, float(at), facts])


def _expected(config, index=0):
    from proxy_workbench.base import branding
    if type(index) is not int or not 0 <= index < len(config['targets']):
        raise ValueError
    target = config['targets'][index]
    url = target['url']
    if (target.get('method') != 'GET' or target.get('headers') != {} or '***' in url
            or sum(t['url'] == url for t in config['targets']) != 1
            or config.get('request_profile_digest') != branding.profile_digest(config['request_profile'])):
        raise ValueError
    return [(p.kind, p.target) for p in diagnostics.CONTROL_CHECKS] + [('http', url)]


def _facts(config, control, index=0):
    """Store only the fixed device checks and one profile-bound direct GET."""
    from . import summary as health
    health._check_control(control)
    expected = _expected(config, index)
    if ([(p['kind'], p['target']) for p in control['probes']] != expected
            or control['limit'] != len(expected)):
        raise ValueError
    facts = dict(state=control['state'], code=control.get('code'), probes=[])
    if index:  # Original snapshots implicitly cover target zero.
        facts['target'] = index
    for probe in control['probes']:
        if probe.keys() - {'kind', 'target', 'ok', 'status', 'code', 'ms'}:
            raise ValueError
        facts['probes'].append({k: probe[k] for k in ('ok', 'status', 'code') if k in probe})
    if any(p.get('code') is not None and p['code'] not in diagnostics.CODES
           for p in (facts, *facts['probes'])):
        raise ValueError
    return facts


def _running_job(conn, profile, revision, started, finished):
    """Only an explicitly named profile can select an in-progress public check."""
    from ..jobs import runner as jobrunner
    if not profile:
        return None
    kinds = jobrunner._CHECK_KINDS
    # The job can finish during the request. Never fall back to a previous
    # job when this one has no fresh rows or there are concurrent matches.
    rows = conn.execute(f"""
        SELECT id FROM job j
        WHERE profile_id=? AND profile_revision=? AND collection_id=?
          AND kind IN ({','.join('?' for _ in kinds)}) AND created_at>0 AND started_at BETWEEN created_at AND ?
          AND ((state='running' AND finished_at IS NULL) OR (finished_at>? AND finished_at<=?))
          AND length(CAST(id AS BLOB))=20 AND id GLOB ?
          AND NOT EXISTS (SELECT 1 FROM job_item i WHERE i.job_id=j.id
                          AND (i.access_id IS NOT ? OR i.access_revision IS NOT 1))
        LIMIT 2""", (profile, revision, db.PUBLIC_COLLECTION_ID, *kinds, started, started, finished,
                     local_failures._PATTERN, db.PUBLIC_ACCESS_ID)).fetchall()
    if not rows:
        return None
    (key,), = rows
    return key


def _fresh_item(conn, scope, config, started, finished):
    """Require a committed, complete first series before the direct request."""
    from . import summary as health
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S, snapshot_network

    latest = conn.execute("""
        SELECT i.rowid FROM job_item i JOIN observations o
          ON o.id=i.observation_id AND o.job_id=i.job_id AND o.endpoint_id=i.endpoint_id
        WHERE i.job_id=? AND i.state='done' AND o.started_at>=?
          AND o.finished_at BETWEEN o.started_at AND ?
        ORDER BY o.started_at DESC, i.rowid DESC LIMIT 1""",
        (scope['job_id'], finished - TARGET_OUTAGE_WINDOW_S, started)).fetchone()
    if not latest:
        return False
    record = _records(conn, scope, 1, seq=latest[0]).fetchone()
    row, reports, _ = health._saved_observation(record, scope, config, {}, finished)
    return (row is not None and record[4] == scope['access_revision'] and reports and reports[0]['complete']
            and row.get('network_id') == snapshot_network(config)
            and row.get('mode') == config.get('mode', 'services')
            and health._timestamp(row.get('valid_until')) and finished < row['valid_until'])


def save_control(conn, config, profile, revision, control, started, finished):
    """Record an explicitly requested control against just the latest matching public check."""
    from . import summary as health
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S

    try:
        if (conn.in_transaction or not health._timestamp(started) or not health._timestamp(finished)
                or not 0 <= finished - started <= TARGET_OUTAGE_WINDOW_S):
            return
        health._check_profile(config)
        facts = _facts(config, control)
        facts['started'] = started
        with conn:
            conn.execute('BEGIN IMMEDIATE')
            running = _running_job(conn, profile, revision, started, finished)
            if running:
                scope, raw = _profile(conn, running)
                stored = health._decode(raw)
                if stored != config:
                    return
                # A repeat remains ambiguous even if all rows have since expired.
                exists = conn.execute('SELECT 1 FROM checkpoint WHERE job_id=? AND name=?',
                                      (running, _CONTROL)).fetchone()
                if exists or _fresh_item(conn, scope, stored, started, finished):
                    _write_control(conn, scope, stored, finished, dict(facts, live=True))
                return
            match = None
            for job in local_failures.recent(conn)['jobs']:
                key = job['job_id']
                if not conn.execute('SELECT 1 FROM job WHERE id=? AND finished_at BETWEEN ? AND ?',
                                    (key, finished - TARGET_OUTAGE_WINDOW_S, started)).fetchone():
                    continue
                scope, raw = _profile(conn, key)
                stored = health._decode(raw)
                if (scope['profile_revision'] != revision or profile and scope['profile_id'] != profile
                        or stored != config):
                    continue
                if match is None:
                    match = scope, stored
                elif match[0]['profile_id'] != scope['profile_id']:
                    return  # The same configuration has two distinct profile owners.
            if match is None:
                return
            scope, stored = match
            _write_control(conn, scope, stored, finished, facts)
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, sqlite3.Error):
        # Bad or unwritable history cannot change the diagnostic's own verdict.
        return


def _write_control(conn, scope, config, finished, facts):
    """Call under BEGIN IMMEDIATE. Desktop also refuses a second probe before sending."""
    payload = json.dumps(dict(binding=_binding(scope, config, finished, facts), facts=facts), allow_nan=False)
    # Repeated controls are ambiguous. Never choose the most favourable result.
    conn.execute("""INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)
                    ON CONFLICT(job_id,name) DO UPDATE SET state_json='{}'""",
                 (scope['job_id'], _CONTROL, finished, payload))


def control_interval(conn, scope, config, now):
    """Identify the bound service even if no row is in time. Pair each row separately."""
    from . import summary as health
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S

    saved = conn.execute("""SELECT at, CAST(state_json AS BLOB) FROM checkpoint
        WHERE job_id=? AND name=? AND length(CAST(state_json AS BLOB))<=1024""",
        (scope['job_id'], _CONTROL)).fetchone()
    if saved and health._timestamp(saved[0]) and saved[0] <= now:
        try:
            payload = health._decode(saved[1])
            facts = payload['facts']
            started = facts['started']
            index = facts.get('target', 0)
            if (health._timestamp(started) and 0 <= saved[0] - started <= TARGET_OUTAGE_WINDOW_S
                    and type(index) is int and 0 <= index < len(config['targets'])
                    and payload['binding'] == _binding(scope, config, saved[0], facts)):
                return started, saved[0], index
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            pass
    return None, None, 0


def saved_control(scope, config, row, at, payload, now, measured_until=None):
    """Validate both ends of a local pair before reconstructing its in-memory verdict."""
    from . import summary as health
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S, snapshot_network

    if not payload:
        return {}
    try:
        saved = health._decode(payload)
        facts = saved['facts']
        if (not health._timestamp(at) or not health._timestamp(facts['started'])
                or not health._timestamp(row.get('valid_until')) or at >= row['valid_until']
                or not row['checked_at'] <= facts['started'] <= at <= now
                or at - row['checked_at'] > TARGET_OUTAGE_WINDOW_S
                or row.get('network_id') != snapshot_network(config)
                or row.get('mode') != config.get('mode', 'services')
                or saved['binding'] != _binding(scope, config, at, facts)):
            return {}
        index = facts.get('target', 0)
        probes = [dict(p, kind=kind, target=target)
                  for p, (kind, target) in zip(facts['probes'], _expected(config, index), strict=True)]
        control = dict(probes=probes, checked=len(probes), limit=len(probes),
                       state=facts['state'], code=facts['code'])
        expected = dict(_facts(config, control, index), started=facts['started'])
        if facts.get('live') is True or index:
            if not health._timestamp(measured_until) or not row['checked_at'] <= measured_until <= facts['started']:
                return {}
        pair = dict(control=control, control_at=at)
        if index:
            if 'direct_body' in facts or 'live' in facts:
                return {}
            pair['target'] = index
        elif facts.get('live') is True:
            expected['live'] = True
        if 'direct_body' in facts:
            from . import direct as target_health_direct
            if 'live' in facts:
                return {}
            expected['direct_body'] = pair['direct_body'] = target_health_direct.validate(
                config, probes[-1], facts['direct_body'])
        if expected != facts:
            return {}
        return pair
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return {}


def _profile(conn, key):
    rows = conn.execute("""SELECT j.profile_id, j.profile_revision, CAST(p.config AS BLOB)
        FROM job j JOIN profiles p ON p.revision=j.profile_revision
          AND p.id IN (j.profile_id, j.profile_id || '@' || j.profile_revision)
        WHERE j.id=? AND length(CAST(p.config AS BLOB))<=?""", (key, quality.VERDICT_LIMIT)).fetchall()
    if len(rows) != 1:
        raise ValueError
    profile, revision, raw = rows[0]
    if type(profile) is not str or not profile or type(revision) is not int or revision < 1:
        raise ValueError
    return dict(job_id=key, collection_id=db.PUBLIC_COLLECTION_ID, profile_id=profile,
                profile_revision=revision, access_id=db.PUBLIC_ACCESS_ID, access_revision=1), raw


def _records(conn, scope, position, *, endpoint=None, seq=None):
    # Keep queue gaps. Validate the original access, job and endpoint, never
    # substitute the latest result (possibly from another profile or job).
    selector = 'rowid=?' if seq is not None else '(? IS NULL OR endpoint_id=?)'
    params = (seq,) if seq is not None else (endpoint, endpoint)
    query = f"""WITH items AS (
        SELECT rowid AS seq, endpoint_id, state, observation_id FROM job_item
        WHERE job_id=? AND {selector} ORDER BY rowid LIMIT ? OFFSET ?)
        SELECT i.endpoint_id, o.started_at, e.canonical, o.access_id, o.access_revision,
          CASE WHEN i.state='done' AND a.mode='none' AND a.secret_ref IS NULL
               AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END,
          c.at, CASE WHEN length(CAST(c.state_json AS BLOB))<=1024 THEN CAST(c.state_json AS BLOB) END,
          o.finished_at
        FROM items i
        LEFT JOIN observations o ON o.id=i.observation_id AND o.endpoint_id=i.endpoint_id
          AND o.job_id=? AND o.profile_id=? AND o.profile_revision=?
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
          AND a.access_revision=o.access_revision
        LEFT JOIN endpoints e ON e.id=i.endpoint_id AND length(CAST(e.canonical AS BLOB))<=512
        LEFT JOIN checkpoint c ON c.job_id=o.job_id AND c.name=?
        ORDER BY i.seq"""
    limit = 2 if endpoint is not None else (1 if position else diagnostics.DEFAULT_BUNDLE_SAMPLE)
    return conn.execute(query, (scope['job_id'], *params, limit,
                                (position or 1) - 1, quality.VERDICT_LIMIT, scope['job_id'],
                                scope['profile_id'], scope['profile_revision'], _CONTROL))


def _history(conn, scope, keys, selected, *, include_later=False):
    """Match queue items by endpoint across jobs. A position only identifies the anchor."""
    endpoint = selected[0]
    if not isinstance(endpoint, str) or not endpoint:
        raise ValueError
    records = []
    candidates = keys if include_later else keys[keys.index(scope['job_id']):]
    for key in reversed(candidates):
        if not conn.execute("SELECT 1 FROM job WHERE id=? AND profile_id=? AND profile_revision=?",
                            (key, scope['profile_id'], scope['profile_revision'])).fetchone():
            continue
        rows = list(_records(conn, dict(scope, job_id=key), None, endpoint=endpoint))
        if len(rows) > 1:
            raise ValueError  # An ambiguous job cannot be paired with one direct control.
        if rows:
            records.append((key, rows[0]))
    return records


@contextmanager
def journal(directory):
    """Keep the original queue, profile revision and observations in one read transaction."""
    root = Path(directory).absolute()
    path = root / db.DB_FILENAME
    if root.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError
    try:
        with closing(db.connect(path, read_only=True)) as conn:
            conn.execute('BEGIN')
            if db.read_header(conn)[1] != db.APPLICATION_ID:
                raise ValueError
            yield conn
    except (sqlite3.Error, db.DbError):
        raise ValueError from None


@contextmanager
def snapshot(directory, job_id):
    with journal(directory) as conn:
        keys = [job['job_id'] for job in local_failures.recent(conn)['jobs']]
        if not keys or job_id is not None and job_id not in keys:
            raise ValueError
        key = job_id or keys[0]
        scope, profile = _profile(conn, key)
        yield conn, scope, profile, keys


def selection(conn, scope, keys, position, *, recovery=False):
    """Return at most 25 bounded observation payloads in the caller's snapshot."""
    key = scope['job_id']
    total, = conn.execute('SELECT count(*) FROM job_item WHERE job_id=?', (key,)).fetchone()
    if position and position > total:
        raise ValueError
    records = list(_records(conn, scope, position))
    if recovery:
        if not position or not records:
            raise ValueError
        records = _history(conn, scope, keys, records[0])
    else:
        records = [(key, record) for record in records]
    return total, records


def read(directory, job_id, position, *, recovery=False):
    """Read a selection without retaining the database connection."""
    with snapshot(directory, job_id) as (conn, scope, profile, keys):
        total, records = selection(conn, scope, keys, position, recovery=recovery)
        return scope, profile, total, records


def desktop_target(conn, key, position, now, index=0, *, confirm_recovery=False):
    """Select a recent failure, or an explicitly requested recovery. Use the stored target only."""
    from ..checks import engine as proxytool
    from . import summary as health
    from ..jobs.runner import _sample_profile_digest

    if conn is None or db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
        raise local_failures.LocalFailureError('control_unavailable')
    keys = [job['job_id'] for job in local_failures.recent(conn)['jobs']]
    if key not in keys:
        raise local_failures.LocalFailureError('control_unavailable')
    if conn.execute('SELECT 1 FROM checkpoint WHERE job_id=? AND name=?', (key, _CONTROL)).fetchone():
        raise local_failures.LocalFailureError('control_exists')
    scope, raw = _profile(conn, key)
    config = health._decode(raw)
    health._check_profile(config)
    if type(index) is not int or not 0 <= index < len(config['targets']):
        raise local_failures.LocalFailureError('control_target')
    selected, = _records(conn, scope, position)
    row, reports, _ = health._saved_observation(selected, scope, config, {}, now)
    if (not row or selected[4] != scope['access_revision']
            or row.get('network_id') != proxytool.snapshot_network(config)
            or row.get('mode') != config.get('mode', 'services')
            or not health._timestamp(row.get('valid_until'))):
        raise local_failures.LocalFailureError('control_unavailable')
    finished, = conn.execute('SELECT finished_at FROM job WHERE id=?', (key,)).fetchone()
    until = min(row['valid_until'], row['checked_at'] + proxytool.TARGET_OUTAGE_WINDOW_S)
    if (not health._timestamp(finished) or not health._timestamp(selected[8])
            or not row['checked_at'] <= selected[8] <= finished <= now < until):
        raise local_failures.LocalFailureError('control_expired')
    recovery = None
    if confirm_recovery:
        from . import batch as target_health_batch
        # Never turn a passing job into a general direct-check capability.
        # Use the same comparison as --batch, including intervening jobs.
        slots = ','.join('?' for _ in keys)
        matches = conn.execute(f'SELECT id FROM job WHERE id IN ({slots}) AND profile_id=? AND profile_revision=?',
                               (*keys, scope['profile_id'], scope['profile_revision']))
        same_profile = {row[0] for row in matches}
        related = [k for k in keys if k in same_profile]
        if not related or related[0] != key:
            raise local_failures.LocalFailureError('control_recovery')
        batch = target_health_batch.review(conn, scope, config, now, keys=related)
        decision = batch['https_comparisons'][index]['review']
        if (decision.get('event') != 'paths_recovered' or decision['finding'] != 'paths_passed'
                or decision['latest_window_fresh'] is not True or not reports[index]['complete']):
            raise local_failures.LocalFailureError('control_recovery')
        recovery = (related, decision)
    elif (not reports[index]['complete'] or not any(s['target'] == index and not s['ok']
                                                   and local_failures._eligible(s) for s in row['samples'])):
        raise local_failures.LocalFailureError('control_first')
    checked_url(config, index)
    material = [scope, position, index, finished, selected[3], selected[8], config, row]
    if recovery is not None:
        material.append(recovery)
    binding = _sample_profile_digest(material)
    return scope, config, binding, until


def checked_url(config, index):
    from urllib.parse import urlsplit

    from proxy_workbench.sites import browser_check
    from proxy_workbench.integrations.workload_proxy import FORBIDDEN_HOSTS

    try:
        # Match the CLI's selected GET and allow only an unambiguous,
        # displayable HTTPS path without credentials or hidden parameters.
        url = _expected(config, index)[-1][1]
        parts = urlsplit(url)
        host = browser_check.normalize_domain(parts.hostname)
        normalized, (_, _, port) = browser_check.parse_target_url(url, host)
        path = parts.path or '/'
        if (not url.isascii() or port != 443 or host in FORBIDDEN_HOSTS or host.endswith('.svc') or '?' in url
                or normalized.lower() != url.lower() or browser_check._safe_path(path) != path
                or path == browser_check._HIDDEN_PATH
                or any((other.hostname, other.path or '/') == (host, path)
                       for other in (urlsplit(t['url']) for i, t in enumerate(config['targets']) if i != index))):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise local_failures.LocalFailureError('control_target') from None
    return url


class ResolutionFailure(local_failures.LocalFailureError):
    """No DNS result, distinct from an address rejected by policy."""

    def __init__(self, *, timed_out):
        super().__init__('control_dns')
        self.timed_out = timed_out


def _lookup(host, timeout):
    """Bound the system resolver without changing the GUI's global socket timeout."""
    import queue
    import socket
    import threading

    result = queue.SimpleQueue()

    def resolve():
        try:
            rows = socket.getaddrinfo(host + '.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
        except TimeoutError:
            rows = None
        except OSError:
            rows = ()
        result.put(rows)

    threading.Thread(target=resolve, daemon=True).start()
    try:
        return result.get(timeout=timeout)
    except queue.Empty:
        return None


async def _direct_status(url, address, limits, remaining, body, *, trace=None):
    """Use one verified literal, preserving Host and TLS SNI. Read headers only by default."""
    import asyncio
    import httpx
    from proxy_workbench.base.branding import merge_headers
    from proxy_workbench.reports.doctor_connectivity import _context

    target = httpx.URL(url)
    headers = merge_headers(limits.request_profile, {'Host': target.host, 'Connection': 'close'})
    request = httpx.Request('GET', target.copy_with(host=address), headers=headers,
                            extensions={'sni_hostname': target.host, 'timeout': {'connect': limits.connect_timeout_s}})
    if trace is not None:
        request.extensions['trace'] = trace
    status = None
    try:
        async with asyncio.timeout(min(remaining(), limits.per_check_timeout_s)), httpx.AsyncHTTPTransport(
                verify=_context(), trust_env=False, retries=0) as transport:
            remaining()
            response = await transport.handle_async_request(request)
            try:
                status = response.status_code
                if body is not None:
                    from .direct import count_response
                    await count_response(response, body)
            finally:
                await response.aclose()
    except (TimeoutError, httpx.HTTPError):
        if status is None or body is None:
            raise
        body['state'] = 'unknown'
    return status


def single_address(target, timeout):
    from urllib.parse import urlsplit

    from proxy_workbench.gateway.allowlist_from_usage_limits import _public_address
    from proxy_workbench.integrations.workload_proxy import FORBIDDEN_HOSTS

    host = urlsplit(target['url']).hostname
    rows = _lookup(host, timeout)
    if not rows:
        raise ResolutionFailure(timed_out=rows is None)
    try:
        address = _public_address(rows)
        if address in FORBIDDEN_HOSTS or len({row[4][0] for row in rows}) != 1:
            raise ValueError
    except ValueError:
        raise local_failures.LocalFailureError('control_address') from None
    return address


def run_desktop_control(config, remaining, verify, *, body=None, index=0):
    from dataclasses import replace
    from proxy_workbench.network.corporate.pac_status import _run

    limits = diagnostics.ControlLimits(max_redirects=0, request_profile=config['request_profile'])
    target = config['targets'][index]
    address = single_address(target, min(remaining(), limits.connect_timeout_s))

    # check_control turns checker exceptions into evidence. A failed
    # authorization must abort the whole operation instead.
    refusal = None

    def check(probe, limits):
        nonlocal refusal
        try:
            if refusal:
                return dict(ok=False)
            if probe.kind == 'http':
                verify()
            left = remaining()
        except local_failures.LocalFailureError as exc:
            refusal = exc
            return dict(ok=False)
        limits = replace(limits, connect_timeout_s=min(limits.connect_timeout_s, left),
                         per_check_timeout_s=min(limits.per_check_timeout_s, left))
        if probe.kind == 'resolve':
            ok = bool(_lookup(probe.target, limits.connect_timeout_s))
            return dict(ok=ok, code=None if ok else 'DEVICE_DNS_FAILURE')
        if probe.kind == 'connect':
            return diagnostics._default_control_check(probe, limits)
        status = _run(_direct_status(probe.target, address, limits, remaining, body))
        return diagnostics._control_http_status(status)

    verdict = diagnostics.check_control(targets=[target], limits=limits, checker=check)
    if refusal:
        raise refusal
    return verdict.to_dict()
