"""Anonymous saved failure views and a separate, explicitly authorized direct check."""
from contextlib import closing, nullcontext
import json
from itertools import islice
import re
import secrets
import sqlite3
import threading
import time

from proxy_workbench.reports import check_explanation
from proxy_workbench.base.storage import db
from proxy_workbench.base import http_outcomes
from ..jobs import runner as jobrunner, store as jobs
from ..results import quality


FILTERS = (*http_outcomes.ATTEMPT_FILTERS, 'other', 'unavailable')
REFERENCE_ISSUES = ('reference_changed', 'reference_unverified')
_PATTERN = 'job-' + '[0-9a-f]' * 16


class LocalFailureError(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _recent_query():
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
    return query, (_PATTERN, db.PUBLIC_COLLECTION_ID, *kinds, *states, db.PUBLIC_ACCESS_ID)


def recent(conn):
    """Use a GUI read snapshot. Never expose labels, custom IDs or live jobs."""
    if conn is None:
        return {'jobs': []}
    try:
        rows = conn.execute(*_recent_query())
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


def _eligible(sample):
    """A missing entry never shifts the positions of later attempts."""
    if type(sample) is not dict or type(sample.get('ok')) is not bool:
        return False
    if any(sample.get(field) is not None and check_explanation._status(sample[field]) is None
           for field in ('status', 'proxy_status')):
        return False
    if http_outcomes._conflicting_statuses(sample):
        return False
    status = sample.get('proxy_status') or sample.get('status')
    expected = {'proxy_auth': 407, 'rate_limit': 429, 'forbidden': 403}
    outcome = http_outcomes._saved_outcome(sample)
    if outcome in expected and status is not None and status != expected[outcome]:
        return False
    if sample['ok']:
        return (sample.get('outcome') in (None, 'passed') and not sample.get('error')
                and not sample.get('error_code') and sample.get('proxy_status') is None)
    return bool(outcome and outcome != 'passed')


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


def _observations(conn, key, position=None):
    # job_item.rowid is the order used by JobStore.items. A different job
    # may already have replaced results for this endpoint. Never fall back to it.
    source = 'job j JOIN job_item i ON i.job_id=j.id'
    args = ()
    if position is not None:
        # Authorize and pin just this queue position in one SQLite statement.
        # A missing position still returns the job with no usable observation.
        recent_sql, params = _recent_query()
        source = f"""({recent_sql}) allowed JOIN job j ON j.id=allowed.id
            LEFT JOIN job_item i ON i.job_id=j.id AND i.rowid=(
                SELECT rowid FROM job_item WHERE job_id=? ORDER BY rowid LIMIT 1 OFFSET ?)"""
        args = (*params, key, position - 1)
    sql = f"""SELECT i.endpoint_id,j.profile_id,j.profile_revision,o.started_at,
        CASE WHEN length(CAST(e.canonical AS BLOB)) <= 512 THEN e.canonical END,
        CASE WHEN i.state IN ('done','unreachable') AND a.mode='none' AND a.secret_ref IS NULL
                  AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END
        FROM {source}
        LEFT JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
            AND o.endpoint_id=i.endpoint_id AND o.profile_id=j.profile_id AND o.profile_revision=j.profile_revision
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
            AND a.access_revision=o.access_revision
        LEFT JOIN endpoints e ON e.id=i.endpoint_id
        WHERE j.id=? ORDER BY i.rowid"""
    scope = dict(job_id=key, collection_id=db.PUBLIC_COLLECTION_ID, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
    for endpoint, profile, revision, at, canonical, raw in conn.execute(sql, (quality.VERDICT_LIMIT, *args, key)):
        scope.update(profile_id=profile, profile_revision=revision)
        observed = None
        if (raw and type(at) in (float, int) and 0 < at < 8640000000000
                and type(profile) is str and profile and type(revision) is int and revision > 0):
            observed = quality._observation(raw, scope, endpoint, at)
        if observed and observed[0]['proxy'] == canonical and observed[0].get('last_observation_state') == 'measured':
            yield observed[0]
        else:
            yield None


def explain(conn, body):
    """Read one original saved attempt in a recent public failure row."""
    if type(body) is not dict or set(body) != {'job_id', 'item', 'attempt'}:
        raise LocalFailureError('invalid_request')
    key, position, number = body['job_id'], body['item'], body['attempt']
    if (type(key) is not str or not re.fullmatch('job-[0-9a-f]{16}', key)
            or any(type(n) is not int or not 1 <= n < 2**53 for n in (position, number))):
        raise LocalFailureError('invalid_request')
    if conn is None:
        raise LocalFailureError('job_unavailable')
    try:
        row = next(_observations(conn, key, position))
    except (StopIteration, sqlite3.Error, UnicodeError):
        raise LocalFailureError('job_unavailable') from None
    try:
        if (row is not None and isinstance(row.get('samples'), list) and number <= len(row['samples'])
                and _eligible(row['samples'][number - 1]) and _attempts(row)[1]):
            return check_explanation.attempt_summary(row, number)
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        pass
    raise LocalFailureError('attempt_unavailable')


def recovery(conn, body):
    """Trace an actual failed result across eligible jobs in this read snapshot."""
    from . import summary as target_health, history

    if (type(body) is not dict or set(body) != {'job_id', 'item', 'recovery'}
            or body['recovery'] is not True or type(body['job_id']) is not str
            or not re.fullmatch('job-[0-9a-f]{16}', body['job_id'])
            or type(body['item']) is not int or not 1 <= body['item'] < 2**53):
        raise LocalFailureError('invalid_request')
    key, position = body['job_id'], body['item']
    keys = [job['job_id'] for job in recent(conn)['jobs']]
    if key not in keys:
        raise LocalFailureError('job_unavailable')
    try:
        scope, raw = history._profile(conn, key)
        config = target_health._decode(raw)
        target_health._check_profile(config)
        selected, = history._records(conn, scope, position)
        now = time.time()
        row, reports, pair = target_health._saved_observation(selected, scope, config, {}, now)
        if not row or not _attempts(row)[1]:
            raise ValueError
        records = history._history(conn, scope, keys, selected, include_later=True)
        report = target_health._recovery(records, scope, config, {}, now, include_later=True)
        # Match the clicked observation by job identity, never queue position or time.
        sampled = [k for k, r in records if target_health._timestamp(r[1]) and r[1] <= now]
        anchor = sampled.index(key) + 1
        targets = []
        for target in report['targets']:
            series = target['observed']
            windows = [dict(selected=anchor in w['rows'], offset=w['start_offset_s'],
                            finding=w['finding'], event=w['event'], cause=paired['cause'],
                            direct=paired['finding'], service_event=paired['event'],
                            missing='control_missing' in paired['reasons'])
                       for w, paired in zip(series['windows'], target['service']['windows'], strict=True)]
            targets.append(dict(target=target['target'] + 1, incidents=series['incidents'],
                                recoveries=series['recoveries'], recurrences=series['recurrences'],
                                windows=windows, episodes=series['episodes']))
        result = dict(total=report['total'], used=report['total'] - report['unavailable'], targets=targets)
        if 'direct_body' in pair:
            from . import batch as target_health_batch
            result['selected_read'] = target_health_batch.selected_read(row, reports, pair, config['targets'])
        return result
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error,
            OSError, RecursionError, OverflowError):
        raise LocalFailureError('attempt_unavailable') from None


def build(conn, body):
    """Return one page and per-filter counts. An item can match multiple categories."""
    if type(body) is not dict or set(body) - {'job_id', 'quick', 'offset', 'limit', 'include_attempts'}:
        raise LocalFailureError('invalid_request')
    key, quick = body.get('job_id'), body.get('quick', '')
    offset, limit = body.get('offset', 0), body.get('limit', 25)
    include = body.get('include_attempts', False)
    if (type(key) is not str or not re.fullmatch('job-[0-9a-f]{16}', key)
            or type(quick) is not str or quick not in ('', *FILTERS, *REFERENCE_ISSUES)
            or type(offset) is not int or not 0 <= offset <= 2**53-1
            or type(limit) is not int or not 1 <= limit <= 50 or type(include) is not bool):
        raise LocalFailureError('invalid_request')
    job = next((entry for entry in recent(conn)['jobs'] if entry['job_id'] == key), None)
    if job is None:
        raise LocalFailureError('job_unavailable')
    counts, rows, total = dict.fromkeys(FILTERS, 0), [], 0
    try:
        limited = _rate_limited(conn, key)
        for index, saved in enumerate(_observations(conn, key), 1):
            attempts, reasons = _attempts(saved) if saved is not None else (0, ['unavailable'])
            if not reasons:
                continue
            for reason in reasons:
                counts[reason] += 1
            # A comparison is separate from the failure reason. Only report
            # evidence on this job's own failed rows, never a later result.
            comparison = http_outcomes.reference_state(saved)
            issue = 'reference_' + comparison
            if issue in REFERENCE_ISSUES:
                counts[issue] = counts.get(issue, 0) + 1
            if quick and quick not in reasons and quick != issue:
                continue
            if offset <= total < offset + limit:
                row = dict(item=index, checked_at=saved['checked_at'] if saved else None,
                           attempts=attempts, reasons=reasons)
                if comparison:
                    row['reference_state'] = comparison
                if include:
                    samples = saved['samples'] if attempts else ()
                    numbers = (n for n, sample in enumerate(samples, 1) if _eligible(sample))
                    row['attempt_numbers'] = list(islice(numbers, check_explanation.MAX_ATTEMPTS_SHOWN))
                rows.append(row)
            total += 1
    except (sqlite3.Error, UnicodeError):
        raise LocalFailureError('job_unavailable') from None
    return dict(job, quick=quick, offset=offset, limit=limit, total=total,
                counts=counts, rows=rows, rate_limited=limited)


class DirectControl:
    """One in-memory preview per Desktop instance. No app lock during network I/O."""

    def __init__(self):
        self._lock = threading.Lock()
        self._pending = None

    def action(self, app, body):
        if type(body) is not dict:
            raise LocalFailureError('invalid_request')
        base = {'job_id', 'item', 'action'}
        action = body.get('action')
        measure = action in ('preview_body', 'run_body')
        recover = action in ('preview_recovery', 'run_recovery')
        service = body.get('service', 1)
        if type(service) is not int or not 1 <= service <= 20:
            raise LocalFailureError('invalid_request')
        if recover or not measure and 'service' in body:
            base.add('service')
        preview = action in ('preview', 'preview_body', 'preview_recovery') and set(body) == base
        fields = base | {'preview_token', 'owner', 'confirm'}
        if measure:
            fields.update(('confirm_body', 'limit_bytes'))
        if recover:
            fields.add('confirm_recovery')
        run = (action in ('run', 'run_body', 'run_recovery') and set(body) == fields
               and (not measure or body['confirm_body'] is True and type(body['limit_bytes']) is int)
               and (not recover or body['confirm_recovery'] is True)
               and body['confirm'] is True and body['owner'] is True and type(body['preview_token']) is str
               and re.fullmatch('[a-f0-9]{64}', body['preview_token']))
        key, item = body.get('job_id'), body.get('item')
        if (not (preview or run) or type(key) is not str or not re.fullmatch('job-[0-9a-f]{16}', key)
                or type(item) is not int or not 1 <= item < 2**53):
            raise LocalFailureError('invalid_request')
        if not self._lock.acquire(blocking=False):
            raise LocalFailureError('control_busy')
        try:
            result = self._action(app, key, item, body.get('preview_token'), measure, body.get('limit_bytes'),
                                  service - 1, recover)
            if 'service' in body:
                result['service'] = service
            return result
        finally:
            self._lock.release()

    def _action(self, app, key, item, token, measure, approved_limit, index, recover):
        from . import direct as target_health_direct, history

        pending, self._pending = self._pending, None
        if token is not None:
            if not pending or not secrets.compare_digest(pending[0], token):
                raise LocalFailureError('control_preview')
            _, expected, preview_limit, preview_recovery, issued, deadline = pending
            if (preview_limit != approved_limit or preview_recovery != recover or time.monotonic() >= deadline
                    or not 0 <= time.time() - issued < 30):
                raise LocalFailureError('control_preview')

        def read():
            try:
                if app.running():
                    raise LocalFailureError('control_busy')
                conn = app.read_connection()
                with closing(conn) if conn is not None else nullcontext():
                    selection = history.desktop_target(conn, key, item, time.time(), index, confirm_recovery=recover)
                    if token is not None and selection[2] != expected:
                        raise LocalFailureError('control_changed')
                    return selection
            except LocalFailureError:
                raise
            except (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError):
                raise LocalFailureError('control_unavailable') from None

        scope, config, binding, until = read()
        counter = target_health_direct.counter(config) if measure else None
        limit = counter['limit_bytes'] if measure else None
        started = time.time()
        clock = time.monotonic()
        if token is None:
            seconds = min(30, until - started)
            if seconds <= 0:
                raise LocalFailureError('control_expired')
            preview_token = secrets.token_hex(32)
            self._pending = preview_token, binding, limit, recover, started, clock + seconds
            result = dict(preview_token=preview_token, target=config['targets'][index]['url'],
                          revision=scope['profile_revision'], expires_ms=int(seconds * 1000))
            if measure:
                result['limit_bytes'] = limit
            return result
        if limit != approved_limit or clock >= deadline or not 0 <= started - issued < 30:
            raise LocalFailureError('control_preview')

        def remaining():
            now = time.time()
            left = min(until - now, until - started - (time.monotonic() - clock))
            if left <= 0 or now < started:
                raise LocalFailureError('control_expired')
            return left

        control = history.run_desktop_control(config, remaining, read, body=counter, index=index)
        finished = time.time()
        remaining()
        try:
            facts = dict(history._facts(config, control, index), started=started)
            if measure:
                facts['direct_body'] = target_health_direct.validate(config, control['probes'][-1], counter)
            with app.collection_write() as conn, conn:
                conn.execute('BEGIN IMMEDIATE')
                if history.desktop_target(conn, key, item, finished, index, confirm_recovery=recover)[2] != binding:
                    raise LocalFailureError('control_changed')
                history._write_control(conn, scope, config, finished, facts)
        except (OSError, RuntimeError, sqlite3.Error, ValueError, TypeError, KeyError, OverflowError):
            raise LocalFailureError('control_unsaved') from None
        result = dict(saved=True, status=control['probes'][-1].get('status'))
        if measure:
            result['direct_body'] = counter
        return result
