"""Owner review of saved service refusals and one bounded, private queue submission."""
from __future__ import annotations

from contextlib import closing
import hashlib
import hmac
import json
import re
import sqlite3
import time

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import backup_guard, db
from ..jobs import runner as jobrunner, store as jobs
from ..checks import engine as proxytool
from ..results import quality
from . import summary as target_health, pause as target_health_pause
from proxy_workbench.base.route_policy import unique_fields


_JOB = re.compile(r'job-[0-9a-f]{16}')
_MAX_ITEMS = 10
_MAX_REVIEW = jobs.PROTECTED_QUEUE_LIMIT
_SERVICE = ('http_502', 'http_503', 'http_504')


class RetryError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _recent(conn, *, collections=None):
    if conn is None or not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job'").fetchone():
        return []
    predicates, params = jobs.scope_sql(collections, None)
    allowed = ' AND '.join(predicates) or '1'
    return [key for key, in conn.execute(f"""
        SELECT j.id FROM job j JOIN collections c ON c.id=j.collection_id
        WHERE {allowed} AND c.kind='private' AND c.archived_at IS NULL AND c.id NOT IN (?,?)
          AND j.kind IN ('check','recheck','quick_test','run','scan')
          AND ((j.state IN ('partial','succeeded') AND j.finished_at IS NOT NULL)
            OR (j.state='paused' AND EXISTS (
              SELECT 1 FROM checkpoint x WHERE x.job_id=j.id AND x.name='execution'
              AND instr(x.state_json, '"interruption"')>0)))
          AND length(CAST(j.scope_json AS BLOB))<=65536
          AND (j.idempotency_key IS NULL OR j.idempotency_key NOT GLOB 'outage:*')
        ORDER BY j.created_at DESC,j.id DESC LIMIT 20
    """, (*params, db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID)) if type(key) is str and _JOB.fullmatch(key)]


def _profile(conn, job, *, snapshot=None):
    scope = job.scope
    if (scope.collection_id != job.collection_id or scope.profile_id != job.profile_id
            or scope.profile_revision != job.profile_revision or job.profile_id == 'unprofiled'
            or not re.fullmatch('[a-zA-Z0-9_.-]{1,80}', job.profile_id)
            or backup_guard.contains_credential(job.profile_id)):
        raise RetryError('profile')
    version = f'{job.profile_id}@{job.profile_revision}'
    if snapshot is not None and snapshot.profile is not None and snapshot.profile[0] == version:
        _, cfg, digest = snapshot.profile
    else:
        saved = conn.execute('SELECT config,revision,archived_at FROM profiles WHERE id IN (?,?) '
                             'ORDER BY id=? DESC LIMIT 1', (version, job.profile_id, version)).fetchone()
        if not saved or saved[1] != job.profile_revision or saved[2] is not None or len(saved[0]) > 262144:
            raise RetryError('profile')
        cfg = json.loads(saved[0], object_pairs_hook=unique_fields)
        digest = jobrunner._sample_profile_digest(cfg)
        if snapshot is not None:
            snapshot.profile = version, cfg, digest
    if (scope.profile_digest not in (digest, job.profile_id)
            or type(cfg.get('attempts')) is not int or not 1 <= cfg['attempts'] <= 100
            or not target_health.checks_transfer(cfg) or type(cfg.get('targets')) is not list
            or not 1 <= len(cfg['targets']) <= 20):
        raise RetryError('profile')
    return cfg, digest


def _permitted(job, cfg, *, stored_run=False):
    # A run without feeds is eligible only for same-job continuation after
    # its private queue was sealed. It cannot authorize a separate retry.
    if ((job.kind not in ('check', 'recheck') and not stored_run)
            or job.cli_owned and not (stored_run and job.protected_cli_search)
            or any(key in job.scope.filters for key in ('schedule_id', 'interactive_recheck', 'outage_parent'))
            or not permitted_targets(cfg, protected=job.protected_cli_search or 'region' in job.scope.filters)):
        return False
    return True


def permitted_targets(cfg, *, protected):
    if (any(cfg.get(k) for k in ('anonymity', 'speedtest', 'capabilities', 'confirm_passed'))
            or (cfg.get('reputation') or {}).get('dnsbl_enabled')):
        return False
    for rule in cfg['targets']:
        url = rule['url']
        parsed, host, _ = proxytool._parse_source_url(url)
        ip = proxytool._source_ip_literal(host)
        if (parsed.scheme != 'https' or parsed.query or rule.get('method') not in ('GET', 'HEAD')
                or rule.get('headers') != {} or backup_guard.contains_credential(url)
                or proxytool._is_blocked_source_hostname(host)
                or ip is not None and proxytool._is_blocked_source_ip(ip)
                or not isinstance(rule.get('statuses'), list) or not rule['statuses']
                or protected and 429 in rule['statuses']
                or any(type(n) is not int or not 100 <= n <= 599 for n in rule['statuses'])):
            return False
    return True


def _execution(conn, job_id):
    row = conn.execute("""SELECT CASE WHEN length(CAST(state_json AS BLOB))<=? THEN state_json END
                          FROM checkpoint WHERE job_id=? AND name='execution'""",
                       (quality.VERDICT_LIMIT, job_id)).fetchone()
    if not row:
        return {}
    saved = json.loads(row[0], object_pairs_hook=unique_fields)
    if type(saved) is not dict:
        raise RetryError('changed')
    return saved


def _later_delay(conn, job, since, until, *, snapshot=None):
    # A later interrupted check can leave all older observations current.
    later = conn.execute("""
        SELECT j.id FROM job j JOIN checkpoint c ON c.job_id=j.id AND c.name='execution'
        WHERE j.profile_id=? AND j.profile_revision=? AND j.id<>? AND c.at>=?
          AND instr(c.state_json, '"next_attempt_at"')>0 LIMIT 101
    """, (job.profile_id, job.profile_revision, job.id, since))
    for index, (other,) in enumerate(later):
        if index >= 100:
            raise RetryError('limit')
        if snapshot is None:
            end = _execution(conn, other).get('next_attempt_at')
        elif other in snapshot.delays:
            end = snapshot.delays[other]
        else:
            end = snapshot.remember_delay(other, _execution(conn, other))
        if end is None:
            continue
        if type(end) not in (int, float) or not 0 < end <= 253402300799:
            raise RetryError('changed')
        until = max(until or 0, end)
    return until


def stored_run_shape(job):
    """Cheap filter for the Jobs list. The full queue and permissions are checked on open."""
    flags = job.scope.filters
    search = job.private_search or job.protected_cli_search
    return (job.kind == 'run' and flags.get('no_sources') is True and flags.get('reuse_fresh') is search
            and not any(flags.get(k) for k in ('check_as_collected', 'collect_budget', 'private_find'))
            and (search or jobs._digest_rows(job.kind, job.scope, ())[0] == job.input_digest))


def _stored_run(conn, job):
    search = job.private_search or job.protected_cli_search
    if not stored_run_shape(job):
        raise RetryError('profile')
    saved = jobs.JobStore(conn).checkpoint(job.id, 'collection')
    state = saved and saved['state']
    if (not state or state.get('queue_ready') is not True or state.get('state') != 'complete'
            or not search and not state.get('queue_digest')
            or any(state.get(k) != 0 for k in ('requests', 'bytes', 'added', 'sources_total', 'sources_done'))
            or type(state.get('seconds')) not in (int, float) or not 0 <= state['seconds'] < 2**53):
        raise RetryError('changed')
    return state


def _search_queue(conn, job, cfg, data):
    """Only a fixed endpoint search, with exactly one submitting client."""
    flags = job.scope.filters
    cli = job.protected_cli_search
    maximum = _MAX_REVIEW if cli else 5000
    want, cap = flags.get('want'), job.scope.budgets.get('max_items', maximum if cli else None)
    if (type(want) is not int or type(cap) is not int or not 1 <= want <= min(1000, cap) or cap > maximum
            or flags.get('count_what') != 'endpoint' or flags.get('cancel_on_goal') is not True
            or flags.get('max_per_host') != 1 or job.scope.profile_digest != jobrunner._sample_profile_digest(cfg)
            or (flags.get('desktop_queue') is True) != (flags.get('desktop_find') is True)
            or sum((cli, bool(flags.get('find_request')), bool(flags.get('desktop_find')))) != 1):
        raise RetryError('changed')
    from ..checks.geography import geoip
    jobrunner.check_desktop_queue(conn, job)
    return cap, geoip.CountryDB.load_optional(geoip.default_path(data)) if flags['countries'] else None


def _protected_queue(conn, job, cfg, rules, data):
    """Validate the frozen private queue on dispatch, including Jobs → Resume."""
    search = job.private_search or job.protected_cli_search
    if (job.collection_id in (db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID)
            or any(job.scope.filters.get(k) for k in ('source_sample', 'local_inputs', 'require_robots'))
            or not search and any(job.scope.filters.get(k) for k in ('want', 'reuse_fresh', 'desktop_find',
                                                                      'find_request'))
            or not _permitted(job, cfg, stored_run=job.kind == 'run') or rules.error or rules.invalid
            or not conn.execute("SELECT 1 FROM collections WHERE id=? AND kind='private' AND archived_at IS NULL",
                                (job.collection_id,)).fetchone()):
        raise RetryError('profile')
    if search:
        from ..results import quick_find
        cap, geo = _search_queue(conn, job, cfg, data)
        flags = job.scope.filters
    items = conn.execute("""
        SELECT i.item_id,i.endpoint_id,i.access_id,i.access_revision,i.state,i.observation_id,
               e.canonical,m.added_at,r.checked_at,r.observation_id,c.country
        FROM job_item i LEFT JOIN endpoints e ON e.id=i.endpoint_id
        LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        LEFT JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
        LEFT JOIN results r ON r.endpoint_id=i.endpoint_id AND r.profile_id=? AND r.profile_revision=?
              AND r.access_id=i.access_id AND r.access_revision=i.access_revision
        WHERE i.job_id=? ORDER BY i.rowid LIMIT ?
    """, (job.collection_id, job.profile_id, job.profile_revision, job.id, _MAX_REVIEW + 1))
    queue = []
    for item, endpoint, access, revision, state, obs, address, added, latest, current, declared in items:
        if len(queue) >= _MAX_REVIEW:
            raise RetryError('limit')
        if (item != endpoint or access != db.PUBLIC_ACCESS_ID or revision != 1
                or not address or db.endpoint_id(address) != endpoint):
            raise RetryError('changed')
        if search and (len(queue) >= cap or not quick_find._eligible_member(
                endpoint, address, declared, flags['protocol'], flags['countries'], geo)[0]):
            raise RetryError('changed')
        pending = state in jobs.UNFINISHED_ITEM_STATES
        if (pending or search) and (type(added) not in (int, float) or not 0 < added <= job.created_at):
            raise RetryError('changed')
        if pending and (obs is not None or latest is not None and latest >= job.created_at or rules.match(address)):
            raise RetryError('changed')
        if search and not pending and (state not in ('done', 'unreachable', 'partial')
                                       or current != obs or latest is None):
            raise RetryError('changed')
        queue.append((item, endpoint, access, revision))
    # A private search submits its exact ordered rows with the request. A
    # stored-only sweep seals the rows later and has a separate queue digest.
    expected = job.input_digest
    if job.kind == 'run':
        frozen = _stored_run(conn, job)
        if not search:
            expected = frozen['queue_digest']
    if jobs._digest_rows(job.kind, job.scope, queue)[0] != expected:
        raise RetryError('changed')
    if not queue:
        raise RetryError('none')
    return queue


def _search_receipt(store, job, execution):
    """Bind the saved balance and the exact positions already settled, including reused rows."""
    rows = store._conn.execute("""
        SELECT i.item_id,i.state,i.observation_id,m.origin,m.added_at,c.country
        FROM job_item i LEFT JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
        LEFT JOIN endpoints e ON e.id=i.endpoint_id LEFT JOIN candidate_meta c ON c.proxy=e.canonical
        WHERE i.job_id=? ORDER BY i.rowid LIMIT ?
    """, (job.collection_id, job.id, _MAX_REVIEW + 1))
    return dict(digest=jobs._digest(job.id, job.input_digest, _stored_run(store._conn, job), execution,
                                    list(map(tuple, rows))))


def save_search_receipt(store, job, execution):
    # Written only by the worker, in the same transaction as the pause.
    store.save_checkpoint(job.id, 'find_pause', _search_receipt(store, job, execution), emit=False)


def protected_run(workbench, job, cfg, options, previous):
    context = protected_context(workbench, job, cfg, options, previous)
    return target_health_pause.RecoveryRun(cfg, options, **context)


def protected_context(workbench, job, cfg, options, previous):
    """Validate the original queue, profile and interruption history before applying any ceilings."""
    conn = workbench.conn
    profile, digest = _profile(conn, job)
    if profile != cfg:
        raise RetryError('profile')
    queue = _protected_queue(conn, job, cfg, options['denylist'], workbench.data)
    windows = (target_health_pause.history(previous, digest, len(cfg['targets']))
               if 'interruption' in previous else [])
    if (windows and (job.private_search or job.protected_cli_search)
            and previous['interruption']['goal'] != options['want']):
        raise RetryError('changed')
    armed = bool(windows) or target_health_pause._recent_pass(conn, job, cfg)
    return dict(armed=armed, digest=digest, previous=windows, created=job.created_at, queue=queue,
                job_id=job.id, prior_paths=target_health_pause.saved_paths(job.id, previous, len(queue)))


def _continuation(conn, job, execution, rules, data, *, observation_only=False, at=None, snapshot=None,
                  compare_paths=False):
    cfg, digest = _profile(conn, job, snapshot=snapshot)
    windows = target_health_pause.history(execution, digest, len(cfg['targets']))
    store = jobs.JobStore(conn)
    progress = snapshot.visible[job.id]['progress'] if snapshot is not None else store.queue_progress(job)
    search = job.private_search or job.protected_cli_search
    goal_met = False
    if search:
        goal = execution['interruption']['goal']
        found = execution['found']
        receipt = store.checkpoint(job.id, 'find_pause')
        if (type(goal) is not int or not 1 <= goal <= job.scope.filters['want']
                or type(found) is not int or not 0 <= found <= progress['finished']
                or not receipt or receipt['state'] != _search_receipt(store, job, execution)):
            raise RetryError('changed')
        goal_met = found >= goal
    report = dict(job_id=job.id, state=job.state, created_at=job.created_at, profile=job.profile_id,
                  revision=job.profile_revision, targets=len(cfg['targets']),
                  finished=progress['finished'], total=progress['total'])
    balance = {}
    for field in ('requests', 'bytes', 'seconds'):
        cost = execution.get(field)
        if (type(cost) not in ((int, float) if field == 'seconds' else (int,)) or not 0 <= cost < 2**53):
            raise RetryError('changed')
        cap = job.scope.budgets.get('max_' + field)
        if field == 'seconds':
            cap = jobrunner._minimum(cap, job.scope.budgets.get('timeout_s'), job.scope.budgets.get('deadline_s'))
            if job.kind == 'run' and not job.cli_owned and 'region' not in job.scope.filters and cap is not None:
                # The check clock starts after membership selection. The
                # original deadline also paid for that single handoff. Protected
                # plans count preparation directly in the execution ledger.
                cap = max(0, cap - _stored_run(conn, job)['seconds'])
        if cap is not None:
            left = max(0, cap - cost)
            recorded = (execution.get('budget_remaining') or {}).get(field)
            if type(recorded) not in (int, float) or not abs(recorded - left) <= 1e-6:
                raise RetryError('changed')
            balance[field] = left
    report['remaining'] = balance
    report['windows'], report['service_history'] = target_health_pause.review_history(
        windows, progress, execution, cfg['attempts'])
    if compare_paths and any(window['reason'] in target_health_pause.STOPS for window in windows):
        report['path_recovery'] = target_health_pause.path_recovery(job.id, execution, progress, cfg['attempts'])
    if job.terminal:
        if execution['interruption']['limited']:
            report['reason'] = 'rate'
        elif not goal_met and progress['unfinished'] and any(value <= 0 for value in balance.values()):
            report['reason'] = 'spent'
        return report
    _protected_queue(conn, job, cfg, rules, data)
    latest = windows[-1]
    until = execution.get('next_attempt_at')
    if until is not None and (type(until) not in (float, int) or not job.created_at < until <= 253402300799):
        raise RetryError('changed')
    # Only a dispatch decision needs the shared cooldown. A saved-job
    # explanation must never disclose timing from another collection.
    if not observation_only:
        until = _later_delay(conn, job, job.created_at, until, snapshot=snapshot)
    if execution['interruption']['limited'] or execution.get('stop_reason') == 'RATE_LIMITED':
        report['reason'] = 'rate'
    elif (goal_met or progress['unfinished'] != latest['pending'] or progress['finished'] != latest['checked']
          or any(execution.get(k) != latest[k] for k in ('pending', 'checked'))
          or not progress['unfinished']):
        report['reason'] = 'changed'
    elif any(value <= 0 for value in balance.values()):
        report['reason'] = 'spent'
    elif max(until or 0, execution['interruption']['earliest']) > (time.time() if at is None else at):
        report.update(reason='wait', until=max(until or 0, execution['interruption']['earliest']))
    elif not observation_only:
        report['resume_seq'] = progress['last_seq']
    return report


def resume_ready(workbench, job, previous):
    try:
        review = _continuation(workbench.conn, job, previous, _rules(workbench), workbench.data)
        return 'resume_seq' in review
    except (jobs.JobError, ValueError, TypeError, KeyError, AttributeError, IndexError, sqlite3.Error,
            OSError, RuntimeError, OverflowError, RecursionError):
        return False


def recovery_summary(service, store, job, *, at=None, snapshot=None):
    """Project only validated, per-service observations for this scoped job."""
    if (job.protected_cli_search or 'region' in job.scope.filters
            or job.state not in ('paused', 'succeeded', 'partial')
            or job.kind not in ('run', 'check', 'recheck')):
        return {'status': 'not_recorded'}
    try:
        execution = _execution(store._conn, job.id)
        if snapshot is not None:
            snapshot.remember_delay(job.id, execution)
        if 'interruption' not in execution:
            if job.kind == 'run' and store.has_search_pause(job.id):
                return {'status': 'changed'}
            return {'status': 'not_recorded'}
        at = time.time() if at is None else at
        report = _continuation(store._conn, job, execution, _rules(service), service.data, at=at,
                               snapshot=snapshot)
    except (jobs.JobError, ValueError, TypeError, KeyError, AttributeError, IndexError, sqlite3.Error,
            OSError, RuntimeError, OverflowError, RecursionError):
        return {'status': 'changed'}
    status = report.get('reason') or ('eligible' if 'resume_seq' in report else 'history')
    result = {'status': status, 'finished': report['finished'], 'total': report['total'],
              'remaining': report['remaining'], 'services': report['service_history'],
              'stop_reason': report['windows'][-1]['reason']}
    if status == 'wait':
        # The worker must honor the shared delay. A scoped reader may see
        # only this job's own deadline, even when another job extends it.
        own = max(execution.get('next_attempt_at') or 0, execution['interruption']['earliest'])
        if own > at:
            result['until'] = own
    return result


def _observations(conn, job, cfg, denylist, counts, *, strict=False):
    # The historic observation is authoritative. A current result can veto a
    # retry if replaced, but cannot supply a missing attempt from another job.
    sql = """
        SELECT i.item_id,i.endpoint_id,i.access_id,i.access_revision,i.state,i.observation_id,
               o.started_at,e.canonical,m.added_at,r.observation_id,
               CASE WHEN a.mode='none' AND a.secret_ref IS NULL
                    AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END
        FROM job_item i LEFT JOIN endpoints e ON e.id=i.endpoint_id
        LEFT JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
        LEFT JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
            AND o.endpoint_id=i.endpoint_id AND o.profile_id=? AND o.profile_revision=?
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
            AND a.access_revision=o.access_revision
        LEFT JOIN results r ON r.endpoint_id=i.endpoint_id AND r.profile_id=o.profile_id
            AND r.profile_revision=o.profile_revision AND r.access_id=i.access_id
            AND r.access_revision=i.access_revision AND r.job_id=i.job_id AND r.proxy=e.canonical
        WHERE i.job_id=? ORDER BY i.rowid LIMIT ?
    """
    scope = dict(job_id=job.id, profile_id=job.profile_id, profile_revision=job.profile_revision,
                 collection_id=job.collection_id, access_id=db.PUBLIC_ACCESS_ID, access_revision=1,
                 network_id=proxytool.snapshot_network(cfg))
    args = (quality.VERDICT_LIMIT, job.collection_id, job.profile_id, job.profile_revision, job.id, _MAX_REVIEW + 1)
    queue, selected = [], []
    remaining = 8 * 1024 * 1024
    for item, endpoint, access, revision, state, obs, at, address, added, latest, raw in conn.execute(sql, args):
        remaining -= len(raw or b'')
        if len(queue) >= _MAX_REVIEW or remaining < 0:
            raise RetryError('limit')
        queue.append((item, endpoint, access, revision))
        if strict and (access != db.PUBLIC_ACCESS_ID or revision != 1 or item != endpoint
                        or not address or db.endpoint_id(address) != endpoint):
            raise RetryError('changed')
        if state in jobs.UNFINISHED_ITEM_STATES:
            if strict and obs is not None:
                raise RetryError('changed')
            counts['pending'] += 1
            continue
        if (state not in ('done', 'unreachable') or not raw or access != db.PUBLIC_ACCESS_ID
                or revision != 1 or item != endpoint or type(at) not in (int, float)
                or not job.created_at <= at <= job.finished_at):
            if strict:
                raise RetryError('changed')
            counts['other'] += 1
            continue
        observed = quality._observation(raw, scope, endpoint, at, object_pairs_hook=unique_fields)
        if not observed or observed[0]['proxy'] != address:
            if strict:
                raise RetryError('changed')
            counts['other'] += 1
            continue
        # A passing overall verdict may still contain a rate-limited attempt.
        if strict:
            row = observed[0]
            if (row.get('code') == 'HTTP_429' or 'rate_limit' in row.get('outcomes', {})
                    or any(sample.get('status') == 429 or sample.get('error') == 'HTTP_429'
                           or sample.get('code') == 'HTTP_429' or sample.get('outcome') == 'rate_limit'
                           for samples in (row['samples'], row.get('probe_targets', [])) for sample in samples)):
                raise RetryError('rate')
        category = target_health.outage_evidence(observed[0], cfg)
        counts[category] += 1
        if category not in _SERVICE:
            continue
        if (state != 'done' or observed[1] or obs != latest or type(added) not in (int, float)
                or not 0 < added <= job.created_at or proxytool.normalize(address) != address
                or denylist.match(address)):
            counts['excluded'] += 1
            continue
        selected.append((endpoint, added, obs, hashlib.sha256(raw).hexdigest(), len(queue)))
    if job.kind in ('check', 'recheck') and jobs._digest_rows(job.kind, job.scope, queue)[0] != job.input_digest:
        raise RetryError('changed')
    return selected


def _key(job_id):
    return 'outage:' + hashlib.sha512(job_id.encode('ascii')).hexdigest()


def _existing(conn, store, parent):
    row = conn.execute('SELECT id FROM job WHERE idempotency_key=?', (_key(parent.id),)).fetchone()
    if not row:
        return None
    child = store.job(row[0])
    if (not _JOB.fullmatch(child.id) or child.kind != 'check' or child.collection_id != parent.collection_id
            or child.profile_id != parent.profile_id or child.profile_revision != parent.profile_revision
            or child.scope.filters.get('outage_parent') != parent.id):
        raise RetryError('changed')
    progress = store.queue_progress(child)
    result = dict(job_id=child.id, state=child.state, finished=progress['finished'], total=progress['total'])
    if child.terminal:
        saved = _execution(conn, child.id)
        passed = saved.get('passed')
        if type(passed) is int and 0 <= passed <= progress['finished']:
            result['passed'] = passed
        if (saved.get('stop_reason') in ('TARGET_UNAVAILABLE', 'RATE_LIMITED')
                and type(saved.get('target_status')) is int and saved['target_status'] in (429, 502, 503, 504)):
            result['stop_status'] = saved['target_status']
    return result


def _limits(job, count, requests):
    limits = dict(max_items=count, max_requests=requests, max_seconds=60, max_bytes=2 * 1024 * 1024,
                  rate=1, workers=1)
    for name in (*limits, 'deadline_s', 'timeout_s'):
        value = job.scope.budgets.get(name)
        if value is None or (name == 'rate' and type(value) in (float, int) and value == 0):
            continue
        if type(value) not in (int, float) or not 0 < value < 2**53:
            raise RetryError('limit')
        key = 'max_seconds' if name in ('deadline_s', 'timeout_s') else name
        limits[key] = min(limits[key], value)
    return limits


def _remaining_limits(job, execution, limits):
    """The API cannot renew the original request, byte or time allowance."""
    remaining = execution.get('budget_remaining', {})
    for field in ('requests', 'bytes', 'seconds'):
        name = 'max_' + field
        cap = job.scope.budgets.get(name)
        if field == 'seconds':
            cap = jobrunner._minimum(cap, job.scope.budgets.get('timeout_s'), job.scope.budgets.get('deadline_s'))
        cost = execution.get(field)
        types = (float, int) if field == 'seconds' else (int,)
        if type(cost) not in types or not 0 <= cost < 2**53:
            raise RetryError('changed')
        if cap is None and field not in remaining:
            continue
        left = remaining.get(field)
        if type(left) not in types or not 0 < left < 2**53 or (cap is not None and left > cap - cost + 1e-6):
            raise RetryError('limit')
        limits[name] = min(limits[name], left, cap - cost if cap is not None else left)
        if limits[name] <= 0:
            raise RetryError('limit')


def _plan(app, conn, job_id, expires, denylist, *, api_operator=None):
    store = jobs.JobStore(conn)
    parent = store.job(job_id)
    if parent.protected_cli_search or 'region' in parent.scope.filters:
        # Protected plans require renewed approval in their original client.
        return None
    execution = _execution(conn, job_id)
    strict = api_operator is not None
    if strict and ('interruption' in execution or execution.get('target_status') not in (None, 502, 503, 504)
                   or execution.get('stop_reason') not in ('complete', 'TARGET_UNAVAILABLE')):
        raise RetryError('changed')
    if 'interruption' in execution:
        report = _continuation(conn, parent, execution, denylist, app.data)
        if 'resume_seq' in report and not getattr(app, '_job_runner', None):
            del report['resume_seq']
            report['reason'] = 'worker'
        return report, None, ()
    if (type(parent.created_at) not in (int, float) or type(parent.finished_at) not in (int, float)
            or not 0 < parent.created_at <= parent.finished_at <= time.time()):
        raise RetryError('changed')
    cfg, digest = _profile(conn, parent)
    if strict and not permitted_targets(cfg, protected=True):
        raise RetryError('profile')
    counts = dict.fromkeys((*_SERVICE, 'passed', 'transport', 'pending', 'rate_limit', 'other', 'excluded'), 0)
    selected = _observations(conn, parent, cfg, denylist, counts, strict=strict)
    status = execution.get('target_status')
    reason = execution.get('stop_reason')
    stopped = reason in ('TARGET_UNAVAILABLE', 'RATE_LIMITED')
    code = status if stopped and type(status) is int and status in (429, 502, 503, 504) else None
    previous = _existing(conn, store, parent)
    if not (stopped or previous or any(counts[k] for k in (*_SERVICE, 'rate_limit'))):
        return None
    until = execution.get('next_attempt_at')
    if until is not None and (type(until) not in (float, int) or not parent.created_at < until <= 253402300799):
        raise RetryError('changed')
    count = len(selected)
    requests = count * len(cfg['targets']) * cfg['attempts']
    limits = _limits(parent, count, requests)
    if strict:
        _remaining_limits(parent, execution, limits)
    report = dict(job_id=parent.id, created_at=parent.created_at, profile=parent.profile_id,
                  revision=parent.profile_revision, targets=len(cfg['targets']), counts=counts, eligible=count,
                  stop_status=code, retry=previous, requests=requests, limits=limits)
    now = time.time()
    if previous:
        report['reason'] = 'duplicate'
    elif reason == 'RATE_LIMITED' or counts['rate_limit'] or code == 429:
        report['reason'] = 'rate'
    elif until and until > now:
        report.update(reason='cooldown', until=until)
    elif not count:
        report['reason'] = 'none'
    elif reason == 'LOCAL_NETWORK_UNAVAILABLE':
        report['reason'] = 'unavailable'
    elif (count > _MAX_ITEMS or requests > 20 or count > limits['max_items']
          or requests > limits['max_requests']):
        report['reason'] = 'limit'
    elif not _permitted(parent, cfg):
        report['reason'] = 'profile'
    elif not getattr(app, '_job_runner', None):
        report['reason'] = 'worker'
    elif sum(store.active_counts().values()) >= apiv1.ApiConfig().max_queue_depth or conn.execute(
            "SELECT 1 FROM job WHERE collection_id=? AND profile_id=? AND state IN ('queued','running','paused')",
            (parent.collection_id, parent.profile_id)).fetchone():
        report['reason'] = 'busy'
    else:
        until = _later_delay(conn, parent, 0 if strict else parent.finished_at, until)
        if until and until > now:
            report.update(reason='cooldown', until=until)
            return report, None, ()
        interval = parent.scope.filters.get('min_host_interval_s', 0)
        if type(interval) not in (int, float) or not 0 <= interval < 2**53:
            raise RetryError('profile')
        scope = jobs.Scope(parent.collection_id, parent.profile_id, parent.profile_revision, profile_digest=digest,
                           filters=dict(source_sample=True, reuse_fresh=False, max_per_host=1,
                                        min_host_interval_s=max(1, interval), outage_parent=job_id),
                           budgets=limits)
        proof = json.dumps([expires, report, scope.canonical(), selected, parent.input_digest, execution, denylist.digest],
                           sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
        if strict:
            tag = hmac.digest(app._outage_approval_key, b'api-outage-v1\0' + api_operator.encode() + proof, 'sha256')
            report.update(approval=f'api1.{expires}.{tag.hex()}', positions=[row[-1] for row in selected])
        else:
            tag = hmac.digest(app._detail_key, b'outage-retry-v1\0' + proof, 'sha256').hex()
            report['approval'] = f'{expires}.{tag}'
        return report, scope, selected
    return report, None, ()


def _rules(app):
    denylist = proxytool.load_local_denylist(app.data)
    if denylist.error or denylist.invalid:
        raise RetryError('unavailable')
    return denylist


def _submit(store, job_id, scope, selected):
    items = [jobs.QueueItem(endpoint, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
             for endpoint, *_ in selected]
    return store.submit('check', scope, items, idempotency_key=_key(job_id))


def _queue(app, job_id, approval):
    if type(approval) is not str or not re.fullmatch(r'[0-9]{1,12}\.[a-f0-9]{64}', approval):
        raise RetryError('invalid_request')
    expires = int(approval.partition('.')[0])
    path = app.data / db.DB_FILENAME
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=1, isolation_level=None)) as conn:
        conn.execute('PRAGMA trusted_schema=OFF')
        conn.execute('PRAGMA foreign_keys=ON')
        store = jobs.JobStore(conn)
        with store._write():
            if job_id not in _recent(conn):
                raise RetryError('changed')
            plan = _plan(app, conn, job_id, expires, _rules(app))
            if not plan:
                raise RetryError('changed')
            report, scope, selected = plan
            if scope is None:
                raise RetryError(report.get('reason', 'changed'))
            if not hmac.compare_digest(approval, report['approval']) or not 0 < expires - time.time() <= 120:
                raise RetryError('changed')
            child = _submit(store, job_id, scope, selected)
        jobrunner.notify_queued(path, child)
        return dict(job_id=child.id, state=child.state, total=len(selected), finished=0)


def handler(app, payload):
    """Local owner only. No endpoint, profile, URL or new options are accepted."""
    if type(payload) is not dict:
        raise RetryError('invalid_request')
    action, key = payload.get('action'), payload.get('job_id')
    if action == 'protection' and set(payload) == {'action', 'enabled'} and type(payload['enabled']) is bool:
        try:
            with app.mutex:
                proxytool.atomic(app.data / target_health_pause.SETTING, json.dumps(payload['enabled']))
            return dict(enabled=payload['enabled'])
        except OSError:
            raise RetryError('unavailable') from None
    if action != 'list' and (type(key) is not str or not _JOB.fullmatch(key)):
        raise RetryError('invalid_request')
    try:
        if action == 'queue' and set(payload) == {'action', 'job_id', 'approval', 'confirm'}:
            if payload['confirm'] is not True:
                raise RetryError('invalid_request')
            return _queue(app, key, payload['approval'])
        if payload != {'action': 'list'} and not (action == 'review' and set(payload) == {'action', 'job_id'}):
            raise RetryError('invalid_request')
        conn = app.read_connection()
        if conn is None:
            if action == 'list':
                return {'jobs': [], 'enabled': target_health_pause.enabled(app.data)}
            raise RetryError('changed')
        with closing(conn):
            recent = _recent(conn)
            rules = _rules(app)
            expires = int(time.time()) + 120
            if action == 'review':
                plan = _plan(app, conn, key, expires, rules) if key in recent else None
                if plan is None:
                    raise RetryError('changed')
                return plan[0]
            rows = []
            for key in recent:
                try:
                    plan = _plan(app, conn, key, expires, rules)
                except (jobs.JobError, ValueError, TypeError, KeyError, AttributeError, IndexError,
                        OverflowError, RecursionError):
                    continue
                if plan:
                    report = plan[0]
                    rows.append(dict(job_id=key, created_at=report['created_at']))
            return {'jobs': rows, 'enabled': target_health_pause.enabled(app.data)}
    except RetryError:
        raise
    except (jobs.JobError, ValueError, TypeError, KeyError, AttributeError, IndexError, sqlite3.Error,
            OSError, RuntimeError, OverflowError, RecursionError):
        raise RetryError('unavailable') from None
