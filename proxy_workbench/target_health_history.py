"""Read a bounded slice of a finished public check without opening a Workbench."""
from contextlib import closing
from pathlib import Path
import sqlite3

from . import db, diagnostics, local_failures, quality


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
               AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END
        FROM items i
        LEFT JOIN observations o ON o.id=i.observation_id AND o.endpoint_id=i.endpoint_id
          AND o.job_id=? AND o.profile_id=? AND o.profile_revision=?
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
          AND a.access_revision=o.access_revision
        LEFT JOIN endpoints e ON e.id=i.endpoint_id AND length(CAST(e.canonical AS BLOB))<=512
        ORDER BY i.seq"""
    limit = 2 if endpoint is not None else (1 if position else diagnostics.DEFAULT_BUNDLE_SAMPLE)
    return conn.execute(query, (scope['job_id'], endpoint, endpoint, limit,
                                (position or 1) - 1, quality.VERDICT_LIMIT, scope['job_id'],
                                scope['profile_id'], scope['profile_revision']))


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
