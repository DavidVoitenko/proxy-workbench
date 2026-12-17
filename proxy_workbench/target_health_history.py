"""Pair explicit controls with public jobs and read bounded local evidence."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

from . import db, diagnostics, local_failures, quality


_CONTROL = 'direct_http_v1'


def _binding(scope, config, at, facts):
    # Job names, URLs and request metadata never enter the checkpoint.
    from .jobrunner import _sample_profile_digest
    return _sample_profile_digest([scope['job_id'], scope['profile_id'], scope['profile_revision'],
                                   config, float(at), facts])


def _expected(config):
    from . import branding
    target = config['targets'][0]
    url = target['url']
    if (target.get('method') != 'GET' or target.get('headers') != {} or '***' in url
            or sum(t['url'] == url for t in config['targets']) != 1
            or config.get('request_profile_digest') != branding.profile_digest(config['request_profile'])):
        raise ValueError
    return [(p.kind, p.target) for p in diagnostics.CONTROL_CHECKS] + [('http', url)]


def _facts(config, control):
    """Only store the fixed device checks and first direct GET performed by diagnose."""
    from . import target_health as health
    health._check_control(control)
    expected = _expected(config)
    if ([(p['kind'], p['target']) for p in control['probes']] != expected
            or control['limit'] != len(expected)):
        raise ValueError
    facts = dict(state=control['state'], code=control.get('code'), probes=[])
    for probe in control['probes']:
        if probe.keys() - {'kind', 'target', 'ok', 'status', 'code', 'ms'}:
            raise ValueError
        facts['probes'].append({k: probe[k] for k in ('ok', 'status', 'code') if k in probe})
    if any(p.get('code') is not None and p['code'] not in diagnostics.CODES
           for p in (facts, *facts['probes'])):
        raise ValueError
    return facts


def save_control(conn, config, profile, revision, control, started, finished):
    """Record an explicitly requested control against just the latest matching public check."""
    from . import target_health as health
    from .proxytool import TARGET_OUTAGE_WINDOW_S

    try:
        if (conn.in_transaction or not health._timestamp(started) or not health._timestamp(finished)
                or not 0 <= finished - started <= TARGET_OUTAGE_WINDOW_S):
            return
        health._check_profile(config)
        facts = _facts(config, control)
        facts['started'] = started
        with conn:
            conn.execute('BEGIN IMMEDIATE')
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
            binding = _binding(scope, stored, finished, facts)
            payload = json.dumps(dict(binding=binding, facts=facts), allow_nan=False)
            # Repeated controls are ambiguous. Never choose the most favourable result.
            conn.execute("""INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)
                            ON CONFLICT(job_id,name) DO UPDATE SET state_json='{}'""",
                         (scope['job_id'], _CONTROL, finished, payload))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, sqlite3.Error):
        # Bad or unwritable history cannot change the diagnostic's own verdict.
        return


def saved_control(scope, config, row, at, payload, now):
    """Validate both ends of a local pair before reconstructing its in-memory verdict."""
    from . import target_health as health
    from .proxytool import TARGET_OUTAGE_WINDOW_S, snapshot_network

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
        probes = [dict(p, kind=kind, target=target)
                  for p, (kind, target) in zip(facts['probes'], _expected(config), strict=True)]
        control = dict(probes=probes, checked=len(probes), limit=len(probes),
                       state=facts['state'], code=facts['code'])
        if dict(_facts(config, control), started=facts['started']) != facts:
            return {}
        return dict(control=control, control_at=at)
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


def _records(conn, scope, position, *, endpoint=None):
    # Keep queue gaps. Validate the original access, job and endpoint, never
    # substitute the latest result (possibly from another profile or job).
    query = """WITH items AS (
        SELECT rowid AS seq, endpoint_id, state, observation_id FROM job_item
        WHERE job_id=? AND (? IS NULL OR endpoint_id=?) ORDER BY rowid LIMIT ? OFFSET ?)
        SELECT i.endpoint_id, o.started_at, e.canonical, o.access_id, o.access_revision,
          CASE WHEN i.state='done' AND a.mode='none' AND a.secret_ref IS NULL
               AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END,
          c.at, CASE WHEN length(CAST(c.state_json AS BLOB))<=1024 THEN CAST(c.state_json AS BLOB) END
        FROM items i
        LEFT JOIN observations o ON o.id=i.observation_id AND o.endpoint_id=i.endpoint_id
          AND o.job_id=? AND o.profile_id=? AND o.profile_revision=?
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
          AND a.access_revision=o.access_revision
        LEFT JOIN endpoints e ON e.id=i.endpoint_id AND length(CAST(e.canonical AS BLOB))<=512
        LEFT JOIN checkpoint c ON c.job_id=o.job_id AND c.name=?
        ORDER BY i.seq"""
    limit = 2 if endpoint is not None else (1 if position else diagnostics.DEFAULT_BUNDLE_SAMPLE)
    return conn.execute(query, (scope['job_id'], endpoint, endpoint, limit,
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


def read(directory, job_id, position, *, recovery=False):
    """Pin one database snapshot. Return at most 25 bounded observation payloads."""
    root = Path(directory).absolute()
    path = root / db.DB_FILENAME
    if root.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError
    try:
        with closing(db.connect(path, read_only=True)) as conn:
            conn.execute('BEGIN')
            if db.read_header(conn)[1] != db.APPLICATION_ID:
                raise ValueError
            keys = [job['job_id'] for job in local_failures.recent(conn)['jobs']]
            if not keys or job_id is not None and job_id not in keys:
                raise ValueError
            key = job_id or keys[0]
            scope, profile = _profile(conn, key)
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
            return scope, profile, total, records
    except (sqlite3.Error, db.DbError):
        raise ValueError from None
