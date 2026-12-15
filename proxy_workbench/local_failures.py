"""Read-only, anonymous view of failures from one completed public job."""
import json
import re
import sqlite3

from . import db, http_outcomes, jobrunner, jobs, quality


FILTERS = (*http_outcomes.ATTEMPT_FILTERS, 'other', 'unavailable')
_PATTERN = 'job-' + '[0-9a-f]' * 16


class LocalFailureError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def recent(conn):
    """Use a GUI read snapshot. Never expose labels, custom IDs or live jobs."""
    if conn is None:
        return {'jobs': []}
    kinds = jobrunner._CHECK_KINDS
    states = sorted(jobs.TERMINAL_JOB_STATES)
    query = f"""SELECT id,kind,state,created_at FROM job j
        WHERE length(CAST(id AS BLOB))=20 AND id GLOB ? AND collection_id=? AND kind IN ({','.join('?' for _ in kinds)})
        AND state IN ({','.join('?' for _ in states)})
        AND created_at>0 AND created_at<8640000000000
        AND EXISTS (SELECT 1 FROM job_item i WHERE i.job_id=j.id)
        AND NOT EXISTS (SELECT 1 FROM job_item i WHERE i.job_id=j.id
                        AND (i.access_id IS NOT ? OR i.access_revision IS NOT 1))
        ORDER BY created_at DESC,id DESC LIMIT 20"""
    try:
        rows = conn.execute(query, (_PATTERN, db.PUBLIC_COLLECTION_ID, *kinds, *states, db.PUBLIC_ACCESS_ID))
        return dict(jobs=[dict(job_id=key, kind=kind, state=state, created_at=at) for key, kind, state, at in rows])
    except sqlite3.Error:
        raise LocalFailureError('job_unavailable') from None


def _rate_limited(conn, key):
    # A deferred attempt has no observation. Only its job checkpoint can
    # establish a pause, never a diagnosis for a particular queue position.
    row = conn.execute("""SELECT CAST(state_json AS BLOB) FROM checkpoint
                          WHERE job_id=? AND name='execution'
                          AND length(CAST(state_json AS BLOB))<=?""", (key, quality.VERDICT_LIMIT)).fetchone()
    if not row:
        return False
    try:
        state = json.loads(row[0])
    except (ValueError, RecursionError):
        return False
    return isinstance(state, dict) and state.get('stop_reason') == 'RATE_LIMITED'


def _attempts(row):
    """Use only the original saved attempts. Never infer a refusal from a skipped slot."""
    samples = row.get('samples')
    if not isinstance(samples, list) or not samples:
        if row.get('error') == 'UNREACHABLE':
            return 0, ['transport_error']
        return 0, ['unavailable']
    outcomes = set()
    attempts = 0
    missing = row.get('requests', len(samples)) != len(samples)
    for sample in samples:
        if not isinstance(sample, dict) or type(sample.get('ok')) is not bool:
            missing = True
            continue
        outcome = http_outcomes._saved_outcome(sample)
        if not outcome or (not sample['ok'] and outcome == 'passed'):
            missing = True
            continue
        attempts += 1
        if outcome != 'passed':
            outcomes.add(outcome)
    reasons = []
    for key, values in http_outcomes.ATTEMPT_FILTERS.items():
        if outcomes.intersection(values):
            reasons.append(key)
    if outcomes.difference(*http_outcomes.ATTEMPT_FILTERS.values()):
        reasons.append('other')
    if missing:
        reasons.append('unavailable')
    return attempts, reasons


def _items(conn, key):
    # job_item.rowid is the order used by JobStore.items. A different job
    # may already have replaced results for this endpoint. Never fall back to it.
    sql = """SELECT i.endpoint_id,j.profile_id,j.profile_revision,o.started_at,
        CASE WHEN i.state IN ('done','unreachable') AND a.mode='none' AND a.secret_ref IS NULL
                  AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END
        FROM job_item i JOIN job j ON j.id=i.job_id
        LEFT JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
            AND o.endpoint_id=i.endpoint_id AND o.profile_id=j.profile_id AND o.profile_revision=j.profile_revision
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
            AND a.access_revision=o.access_revision
        WHERE i.job_id=? ORDER BY i.rowid"""
    scope = dict(job_id=key, collection_id=db.PUBLIC_COLLECTION_ID, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
    for index, (endpoint, profile, revision, at, raw) in enumerate(conn.execute(sql, (quality.VERDICT_LIMIT, key)), 1):
        scope.update(profile_id=profile, profile_revision=revision)
        observed = None
        if raw and type(at) in (float, int) and 0 < at < 8640000000000:
            observed = quality._observation(raw, scope, endpoint, at)
        if not observed or observed[0].get('last_observation_state') != 'measured':
            yield dict(item=index, checked_at=None, attempts=0, reasons=['unavailable'])
            continue
        attempts, reasons = _attempts(observed[0])
        if reasons:
            yield dict(item=index, checked_at=at, attempts=attempts, reasons=reasons)


def build(conn, body):
    """Return one page and per-filter counts. An item can match multiple categories."""
    if type(body) is not dict or set(body) - {'job_id', 'quick', 'offset', 'limit'}:
        raise LocalFailureError('invalid_request')
    key, quick = body.get('job_id'), body.get('quick', '')
    offset, limit = body.get('offset', 0), body.get('limit', 25)
    if (type(key) is not str or not re.fullmatch('job-[0-9a-f]{16}', key)
            or type(quick) is not str or quick not in ('', *FILTERS)
            or type(offset) is not int or not 0 <= offset <= 2**53-1
            or type(limit) is not int or not 1 <= limit <= 50):
        raise LocalFailureError('invalid_request')
    job = next((entry for entry in recent(conn)['jobs'] if entry['job_id'] == key), None)
    if job is None:
        raise LocalFailureError('job_unavailable')
    counts, rows, total = dict.fromkeys(FILTERS, 0), [], 0
    try:
        limited = _rate_limited(conn, key)
        for row in _items(conn, key):
            for reason in row['reasons']:
                counts[reason] += 1
            if quick and quick not in row['reasons']:
                continue
            if offset <= total < offset + limit:
                rows.append(row)
            total += 1
    except (sqlite3.Error, UnicodeError):
        raise LocalFailureError('job_unavailable') from None
    return dict(job, quick=quick, offset=offset, limit=limit, total=total,
                counts=counts, rows=rows, rate_limited=limited)
