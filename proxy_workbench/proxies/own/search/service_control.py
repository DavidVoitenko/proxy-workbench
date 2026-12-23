"""An owner's one-time comparison of a failed private HTTPS service with a direct GET."""
from __future__ import annotations

import json
import re
import secrets
import sqlite3
import ssl
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.base import diagnostics, maintenance
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.health import outage_retry
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import summary as health
from proxy_workbench.proxies.health import digest
from proxy_workbench.proxies.health import history
from proxy_workbench.proxies.health import private
from proxy_workbench.network.corporate.pac_status import _run
from proxy_workbench.proxies.health.local_failures import LocalFailureError
from proxy_workbench.base.route_policy import unique_fields

_NAME = 'private_service_control_v1'
_LIMIT = proxytool.TARGET_OUTAGE_WINDOW_S
_CERTIFICATE = 'certificate_verification'
_REQUEST_STAGES = {
    'connection.connect_tcp': 'tcp',
    'connection.start_tls': 'tls',
    'http11.send_request_headers': 'send',
    'http11.send_request_body': 'send',
    'http11.receive_response_headers': 'headers',
}


def _selection(conn, folder, args, now):
    """Treat the full original private queue as the unit of comparison."""
    key, index = args.job_id, args.service - 1
    if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID) or key not in outage_retry._recent(conn):
        raise LocalFailureError('control_unavailable')
    path = folder / 'denylist.txt'
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError
    rules = proxytool.load_local_denylist(folder)
    scope, config, interruption, search, job = digest._private(conn, key, folder, now, rules)
    if job.collection_id != args.private_control or interruption or search:
        raise LocalFailureError('control_unavailable')
    period = private.Period(conn, job, config, rules)
    _, report, _ = digest.measure(conn, scope, config, now, None, None, period, None)
    return _validate(conn, folder, scope, job, config, period, report, rules, index)


def _validate(conn, folder, scope, job, config, period, report, rules, index):
    if (job.kind not in ('check', 'recheck')
            or job.state != 'succeeded' or 'region' in job.scope.filters
            or not 0 <= index < len(config['targets']) or config['attempts'] < 2):
        raise LocalFailureError('control_unavailable')
    digest._current_members(conn, job, rules)
    target = config['targets'][index]
    url = history.checked_url(config, index)
    if (rules.match(url) or target['statuses'] != [200] or target.get('contains') or target.get('sha256')
            or any(t.get('method') != 'GET' or t.get('headers') for t in config['targets'])):
        raise LocalFailureError('control_target')
    if (not period.complete(report) or len(period.targets) < 2 or period.end > job.finished_at
            or not period.failures[index] or any(rows for i, rows in enumerate(period.failures) if i != index)
            or len(set(period.failures[index].values())) != 1):
        raise LocalFailureError('control_first')
    failure = next(iter(period.failures[index].values()))
    # An HTTP rate limit, challenge or pending service pause must not invite another request.
    if failure == ('http', 500):
        path_result, code = 'http_error', 500
    elif period.timeout_service(report) == index + 1:
        path_result, code = 'timeout', None
    elif (failure == ('connection', 'TLS_CERT_INVALID', 'tls')
          and report['https_comparisons'][index]['stage'] == _CERTIFICATE):
        # The HTTPS comparison also rules out an ambiguous outer proxy handshake.
        path_result, code = _CERTIFICATE, None
    else:
        raise LocalFailureError('control_first')
    until = min(period.first + _LIMIT, period.expires)
    entries = conn.execute("""SELECT i.observation_id,o.started_at,o.finished_at,o.verdict
        FROM job_item i JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
        WHERE i.job_id=? ORDER BY i.rowid""", (job.id,))
    identity = jobrunner._sample_profile_digest([
        # Desktop resolves its folder. The terminal may reach it through a linked one, such as /var on a Mac.
        _NAME, str(folder.resolve()), scope, job.created_at, job.finished_at, job.scope.to_json(),
        config, index, period.access, [jobrunner._sample_profile_digest(list(row)) for row in entries],
    ])
    view = {'service': index + 1, 'paths': len(period.positions), 'failed_paths': len(period.failures[index]),
            'path_status': code, 'path_result': path_result}
    if path_result == 'timeout':
        view['path_stage'] = failure[2]
    return job, config, identity, until, view


def _available(conn, job, now, until):
    if not now < until:
        raise LocalFailureError('control_expired')
    if conn.execute("""SELECT 1 FROM job WHERE profile_id=? AND id<>?
                       AND (state IN ('queued','running','paused') OR created_at>=?) LIMIT 1""",
                    (job.profile_id, job.id, job.created_at)).fetchone():
        raise LocalFailureError('control_changed')
    saved = outage_retry._execution(conn, job.id)
    previous = outage_retry._later_delay(conn, job, 0, None)
    if (saved.get('next_attempt_at') or saved.get('stop_reason') in ('rate_limited', 'target_unavailable')
            or previous is not None and previous > now):
        raise LocalFailureError('control_pause')


def _receipt(conn, key):
    row = conn.execute("""SELECT at,CASE WHEN length(CAST(state_json AS BLOB))<=1024 THEN state_json END
                          FROM checkpoint WHERE job_id=? AND name=?""", (key, _NAME)).fetchone()
    if row is None:
        return None
    value = json.loads(row[1], object_pairs_hook=unique_fields)
    if type(value) is not dict or value.get('started') != row[0]:
        raise LocalFailureError('control_changed')
    return value


def _fact(identity, service, started, end=None, status=None, *, failure=None, stage=None):
    observed = {'service': service, 'started': started, 'finished': end, 'status': status}
    # Omit absent facts to preserve all original v1 bindings.
    if failure is not None:
        if failure not in (_CERTIFICATE, 'timeout') or end is None or status is not None:
            raise LocalFailureError('control_changed')
        observed['direct_result'] = failure
    if stage is not None:
        if (stage not in ('dns', *_REQUEST_STAGES.values()) or end is None or status is not None
                or failure == _CERTIFICATE):
            raise LocalFailureError('control_changed')
        observed['direct_stage'] = stage
    return dict(observed, binding=jobrunner._sample_profile_digest([identity, observed]))


def _describe(selection, saved, now):
    job, _, identity, until, view = selection
    failure = saved.get('direct_result')
    if (saved != _fact(identity, view['service'], saved['started'], saved['finished'], saved['status'],
                       failure=failure, stage=saved.get('direct_stage'))
            or not health._timestamp(saved['started']) or saved['started'] > now
            or not job.finished_at <= saved['started'] < until
            or saved['finished'] is None and saved['status'] is not None):
        raise LocalFailureError('control_changed')
    status = saved['status']
    end = saved['finished']
    if (end is not None and (not health._timestamp(end) or not saved['started'] <= end < until or end > now)
            or status is not None and (type(status) is not int or not 100 <= status <= 599)):
        raise LocalFailureError('control_changed')
    if end is None:
        direct = finding = 'unconfirmed'
    elif failure == _CERTIFICATE:
        direct = _CERTIFICATE
        finding = 'same_certificate_failure' if view['path_result'] == direct else 'direct_certificate_failure'
    elif status is None:
        direct, finding = failure or 'no_response', 'no_response'
    elif status == 200:
        direct, finding = 'passed', 'direct_passed'
    elif status == 429:
        direct, finding = 'http_error', 'direct_limited'
    elif status == view['path_status']:
        direct, finding = 'http_error', 'same_response'
    else:
        direct, finding = 'http_error', 'different_response'
    result = dict(view, state='recorded', direct_result=direct, direct_status=status, finding=finding,
                  fresh=end is not None and now < until)
    if direct == _CERTIFICATE:
        # The existing certificate code already identifies TLS, including in older records.
        result['direct_stage'] = 'tls'
    elif 'direct_stage' in saved:
        result['direct_stage'] = saved['direct_stage']
    return result


def comparison(conn, folder, scope, job, config, period, report, rules, now, *, desktop=False):
    """Read separate evidence for the owner's local digest only, without re-reading the whole queue."""
    try:
        saved = _receipt(conn, job.id)
        if saved is None:
            if not desktop:
                return
            # Eligibility is only a hint. The explicit preview and confirmation
            # independently reconstruct the entire selection from the journal.
            failed = [i for i, rows in enumerate(period.failures) if rows]
            if len(failed) != 1 or not period.complete(report):
                return
            try:
                _, _, _, until, view = _validate(conn, folder.absolute(), scope, job, config, period,
                                                report, rules, failed[0])
                _available(conn, job, now, until)
            except LocalFailureError:
                return
            return dict(view, state='available', fresh_ms=int((until - now) * 1000))
        if type(saved['service']) is not int or db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise ValueError
        selection = _validate(conn, folder.absolute(), scope, job, config, period, report, rules, saved['service'] - 1)
        view = _describe(selection, saved, now)
        # Dispatch required the newest job of this profile through completion.
        # An overlapping receipt cannot be assigned uniquely to that interval.
        if conn.execute("""SELECT 1 FROM job WHERE profile_id=? AND id<>?
                           AND created_at BETWEEN ? AND ? LIMIT 1""",
                        (job.profile_id, job.id, job.created_at, saved['finished'] or saved['started'])).fetchone():
            raise ValueError
        if desktop:
            view['fresh_ms'] = max(0, int((selection[3] - now) * 1000))
        return view
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError, IndexError, OSError, OverflowError):
        return {'state': 'unavailable'}


def _groups(periods, index):
    """Keep matching episodes together, including returns after a full pass."""
    groups = []
    active = {}
    for first, last, kind, failures in private.failure_spans(periods, index):
        # Even a single failed path can have failing siblings. Private direct
        # checks are only meaningful when every other service passed.
        if kind == 'unknown' or any(sum(map(bool, periods[-n].failures)) != 1 for n in range(first, last + 1)):
            active.clear()
            continue
        failure = next(iter(failures.values()))
        if failure == ('http', 500):
            result, stage, status = 'http_error', 'http', 500
        elif failure == ('connection', 'TLS_CERT_INVALID', 'tls'):
            result, stage, status = _CERTIFICATE, 'tls', None
        elif failure[0] == 'connection' and failure[1] in health._PRE_HTTP_TIMEOUTS:
            result, stage, status = 'timeout', failure[2], None
        else:
            continue
        identity = frozenset(failures), failure
        if identity not in active:
            positions = sorted(periods[0].positions[key] for key in failures)
            active[identity] = []
            groups.append((dict(stage=stage, path_result=result, path_status=status, failed_items=positions),
                           active[identity]))
        active[identity].extend(range(first, last + 1))
    return groups


def attach_history(result, periods, comparisons, now, *, desktop=False):
    """Owner-only observations. Never add a vote to the proxy diagnosis."""
    if len(periods) < 2 or len(result['services']) < 2 or result['attempts_per_service'] < 2:
        return
    unconfirmed = 'unconfirmed', None, 'unconfirmed', None
    for index, service in enumerate(result['services']):
        for group, numbers in _groups(periods, index):
            answers = {}
            for n in numbers:
                view = comparisons.get(periods[-n])
                if view and view['state'] == 'recorded' and view['service'] == index + 1:
                    outcome = view['direct_result'], view['direct_status'], view['finding'], view.get('direct_stage')
                else:
                    outcome = unconfirmed
                answers.setdefault(outcome, []).append(n)
            if len(numbers) == 1 and unconfirmed in answers:
                continue
            deadline = min(min(periods[-n].first + _LIMIT, periods[-n].expires) for n in numbers)
            outcomes = []
            for (code, status, finding, stage), ids in answers.items():
                row = dict(direct_result=code, direct_status=status, finding=finding, count=len(ids), jobs=ids)
                if stage is not None:
                    row['direct_stage'] = stage
                outcomes.append(row)
            group.update(jobs=len(numbers), historical=now >= deadline, outcomes=outcomes)
            if desktop:
                group['fresh_ms'] = max(0, int((deadline - now) * 1000))
            service['history'].setdefault('direct_checks', []).append(group)
    if not desktop and any('direct_checks' in s['history'] for s in result['services']):
        result['history']['summary'] += (' See direct_checks under each affected service for saved direct results'
                                         ' and gaps. Each result applies to its own job only.')


@contextmanager
def _write(folder):
    # The unique checkpoint is durable before DNS. A lost reply or crash
    # cannot authorize a second GET. Never migrate, create or replace a DB.
    path = folder / db.DB_FILENAME
    if folder.is_symlink() or path.is_symlink() or not path.is_file():
        raise ValueError
    with (maintenance.exclusive_lock(folder / 'workbench.lock'),
          closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=1)) as conn, conn):
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('BEGIN IMMEDIATE')
        yield conn


def _approve(conn, folder, args, now, expected=None):
    selection = _selection(conn, folder, args, now)
    job, cfg, identity, until, _ = selection
    if identity != args.confirm_comparison or cfg['targets'][args.service - 1]['url'] != args.direct_service:
        raise LocalFailureError('control_changed')
    if _receipt(conn, job.id) != expected:
        raise LocalFailureError('control_exists' if expected is None else 'control_changed')
    _available(conn, job, now, until)
    return selection


def _request(url, address, limits, remaining):
    # ConnectTimeout alone cannot distinguish the TCP and TLS handshakes.
    # Retain only the operation name of a failed trace, never its payload.
    stage = None

    async def trace(event, info):
        nonlocal stage
        operation, _, state = event.rpartition('.')
        if state == 'failed':
            stage = _REQUEST_STAGES.get(operation)
        elif operation in _REQUEST_STAGES and state == 'started':
            # HTTP/1.1 may still receive a response after a write error.
            stage = None

    try:
        status = _run(history._direct_status(url, address, limits, remaining, None, trace=trace))
        return status, None, None
    except (httpx.HTTPError, OSError) as exc:
        if isinstance(exc, ssl.SSLCertVerificationError) or (
                isinstance(exc, httpx.ConnectError)
                and diagnostics._connect_tls_failure(exc) == ('tls', 'TLS_CERT_INVALID')):
            return None, _CERTIFICATE, None
        timeout = isinstance(exc, (TimeoutError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.WriteTimeout))
        return None, 'timeout' if timeout else None, stage


def _compare(folder, args, *, guard=None):
    with _write(folder) as conn:
        started, origin = time.time(), time.monotonic()
        job, config, identity, until, _ = _approve(conn, folder, args, started)
        if guard:
            guard()
        reserved = _fact(identity, args.service, started)
        conn.execute('INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)',
                     (job.id, _NAME, started, json.dumps(reserved)))

    def remaining(*, dispatch=True):
        if guard and dispatch:
            guard()
        now = time.time()
        left = until - max(now, started + (time.monotonic() - origin))
        if now < started or left <= 0:
            raise LocalFailureError('control_expired')
        return left

    # Only the approved target is resolved. No third-party connectivity
    # probes, fallback resolver, redirects or retry after ambiguous I/O.
    target = config['targets'][args.service - 1]
    limits = diagnostics.ControlLimits(max_redirects=0, request_profile=config['request_profile'])
    try:
        address = history.single_address(target, min(remaining(), limits.connect_timeout_s))
    except history.ResolutionFailure as exc:
        remaining()
        status, failure, stage = None, 'timeout' if exc.timed_out else None, 'dns'
    else:
        with history.journal(folder) as conn:
            _approve(conn, folder, args, time.time(), reserved)
        remaining()
        status, failure, stage = _request(target['url'], address, limits, remaining)
    with _write(folder) as conn:
        remaining(dispatch=False)
        finished = time.time()
        actual = _approve(conn, folder, args, finished, reserved)
        saved = _fact(identity, args.service, started, finished, status, failure=failure, stage=stage)
        result = _describe(actual, saved, finished)
        conn.execute('UPDATE checkpoint SET state_json=? WHERE job_id=? AND name=?',
                     (json.dumps(saved), job.id, _NAME))
        return result


@dataclass(frozen=True)
class _Preview:
    owner: str
    token: str
    identity: str
    issued: float
    expires: float
    deadline: float

    def check(self, app, owner):
        if (owner != self.owner or not self.issued <= time.time() < self.expires
                or time.monotonic() >= self.deadline):
            raise LocalFailureError('control_preview')
        if app.running():
            raise LocalFailureError('control_busy')


def forget_preview(app, owner):
    """A fresh queue selection in this tab also invalidates a preview in flight."""
    with app.mutex:
        entry = getattr(app, '_private_service_preview', None)
        if entry and entry.owner == owner:
            app._private_service_preview = None


def desktop(app, body, session):
    """Only the main local browser session may preview and spend a comparison."""
    owner = session()
    if not owner:
        raise LocalFailureError('session_required')
    preview = body.get('action') == 'preview_private'
    fields = {'action', 'job_id', 'collection_id', 'service', 'direct_service'}
    if not preview:
        fields.update(('preview_token', 'owner', 'confirm_direct'))
    if (set(body) != fields or type(body['job_id']) is not str or not outage_retry._JOB.fullmatch(body['job_id'])
            or type(body['collection_id']) is not str or not 1 <= len(body['collection_id']) <= 128
            or type(body['service']) is not int or not 1 <= body['service'] <= 20
            or type(body['direct_service']) is not str or not 1 <= len(body['direct_service']) <= 512
            or not body['direct_service'].isascii()
            or not preview and (body['action'] != 'run_private' or body['owner'] is not True
                                or body['confirm_direct'] is not True or type(body['preview_token']) is not str
                                or not re.fullmatch('[a-f0-9]{64}', body['preview_token']))):
        raise LocalFailureError('invalid_request')
    args = SimpleNamespace(job_id=body['job_id'], private_control=body['collection_id'],
                           service=body['service'], direct_service=body['direct_service'])
    folder = Path(health._local_path(str(app.data))).absolute()
    if preview:
        with app.mutex:
            request = _Preview(owner, '', '', 0, 0, 0)
            app._private_service_preview = request
        with history.journal(folder) as conn:
            job, cfg, identity, until, view = _selection(conn, folder, args, time.time())
            if _receipt(conn, job.id) is not None:
                raise LocalFailureError('control_exists')
            if cfg['targets'][args.service - 1]['url'] != args.direct_service:
                raise LocalFailureError('control_url')
            issued, clock = time.time(), time.monotonic()
            _available(conn, job, issued, until)
        seconds = min(30, until - issued)
        pending = _Preview(owner, secrets.token_hex(32), identity, issued, issued + seconds, clock + seconds)
        with app.mutex:
            pending.check(app, session())
            if app._private_service_preview is not request:
                raise LocalFailureError('control_preview')
            app._private_service_preview = pending
        return dict(view, preview_token=pending.token, expires_ms=int(seconds * 1000), revision=job.profile_revision)

    with app.mutex:
        pending = getattr(app, '_private_service_preview', None)
        if not pending or pending.owner != owner or not secrets.compare_digest(pending.token, body['preview_token']):
            raise LocalFailureError('control_preview')
        app._private_service_preview = None
    pending.check(app, session())
    # _approve verifies the original queue, service index, profile and exact URL
    # under the CLI writer lock. The caller cannot supply a comparison digest.
    args.confirm_comparison = pending.identity
    result = _compare(folder, args, guard=lambda: pending.check(app, session()))
    return dict(saved=True, service=result['service'])


def run(args):
    """Preview and result retrieval are offline. The network operation has a separate approval."""
    if (not args.data or not args.private_control or not outage_retry._JOB.fullmatch(args.job_id or '')
            or args.service is None or not 1 <= args.service <= 20 or len(args.private_control) > 128
            or any(value is not None for value in (args.item, args.digest, args.batch, args.direct_body,
                   args.control, args.controls, args.recovery, args.confirm_recovery, args.dns_history, args.dns_approved))):
        raise ValueError
    approve = (args.direct_service, args.confirm_direct, args.confirm_owner, args.confirm_comparison)
    if any(v is not None for v in approve) and (
            not all(approve) or not re.fullmatch('[a-f0-9]{64}', args.confirm_comparison)):
        raise ValueError
    folder = Path(health._local_path(args.data)).absolute()
    try:
        if args.confirm_comparison:
            return _compare(folder, args)
        with history.journal(folder) as conn:
            now = time.time()
            selection = _selection(conn, folder, args, now)
            job, _, identity, until, view = selection
            saved = _receipt(conn, job.id)
            if saved is not None:
                return _describe(selection, saved, now)
            _available(conn, job, now, until)
            return dict(view, state='preview', comparison_sha256=identity, expires_at=until,
                        disclosure='One direct DNS lookup and HTTPS GET to your service can expose your IP.')
    except LocalFailureError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, AttributeError, IndexError, OSError, RuntimeError,
            OverflowError, sqlite3.Error, db.DbError, jobs.JobError):
        raise LocalFailureError('control_unavailable') from None
