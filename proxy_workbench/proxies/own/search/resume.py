"""Review and explicitly approve one more pass of a frozen signed API search."""

from __future__ import annotations

import re
import sqlite3

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from . import plan as private_find_plan
from proxy_workbench.proxies.results import quick_find_region
from proxy_workbench.proxies.health import pause as target_health_pause
from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.results import quick_find_plan as plan
from proxy_workbench.base.local_arguments import Refusal

_COST = ('requests', 'bytes', 'seconds')


def _conflict():
    return apiv1.ApiError(
        'E_CONFLICT_REVISION',
        status=409,
        action='Review the paused search, service delay, signed release and remaining budget.',
    )


def _grant(wb, row):
    # The built-in key manager rotates a secret under the same public ID.
    # Its random salt changes with that generation. Never read a verifier,
    # store the salt, or include mutable usage counters in the binding.
    columns = {field[1] for field in wb.conn.execute('PRAGMA table_info(api_keys)')}
    disabled = 'disabled_at' if 'disabled_at' in columns else 'NULL'
    current = wb.conn.execute(
        f"""
        SELECT id,created_at,expires_at,revoked_at,{disabled},permissions_json,resource_scope_json,
               rotation_grace_until,verifier_salt FROM api_keys WHERE rowid=?""",
        (row,),
    ).fetchone()
    if (
        not current
        or current[3] is not None
        or current[4] is not None
        or current[2] is not None
        and current[2] <= wb.clock()
    ):
        raise _conflict()
    return jobs._digest(tuple(current))


def operator(wb, principal):
    """Bind the requesting identity and grants, including an installed key's generation."""
    owner = {
        'identity': jobs._digest(
            principal.kind,
            principal.key_id,
            sorted(principal.permissions),
            sorted(principal.collections),
            sorted(principal.pools),
            principal.expires_at,
            principal.revoked_at,
            principal.rotation_grace_until,
        ),
        'expires_at': principal.expires_at,
    }
    row = wb.conn.execute('SELECT rowid FROM api_keys WHERE id=?', (principal.key_id,)).fetchone()
    if row:
        owner.update(row=row[0], grant=_grant(wb, row[0]))
    return owner


def _approval(job, marker):
    return jobs._digest(
        job.id,
        job.input_digest,
        job.idempotency_key,
        job.created_at,
        marker['digest'],
        marker['collection_revision'],
        marker['operator'],
        marker['approved_seq'],
        marker['initial_spent'],
    )


def _dispatch_digest(store, job, marker):
    return jobs._digest(
        _approval(job, marker),
        job.started_at,
        store.checkpoint(job.id, 'execution'),
        store.checkpoint(job.id, 'find_pause'),
    )


def seal(store, job, owner):
    """Only submit or a confirmed continuation can stamp the current queue event."""
    state = store.checkpoint(job.id, 'execution')['state']
    marker = dict(
        collection_find._marker(store, job),
        operator=owner,
        approved_seq=store.last_seq(job.id),
        initial_spent={k: state[k] for k in _COST},
    )
    marker['approval'] = _approval(job, marker)
    marker['dispatch'] = _dispatch_digest(store, job, marker)
    store.save_checkpoint(job.id, 'quick_plan', marker, emit=False)


def _require_operator(wb, owner):
    try:
        if (
            owner['expires_at'] is not None
            and wb.clock() >= owner['expires_at']
            or 'row' in owner
            and _grant(wb, owner['row']) != owner['grant']
        ):
            raise Refusal('changed')
    except (apiv1.ApiError, sqlite3.Error):
        raise Refusal('changed') from None


def require_dispatch(wb, job):
    store = wb.jobs()
    marker = collection_find._marker(store, job)
    if job.state != 'queued' or not job.idempotency_key or marker.get('approved_seq') != store.last_seq(job.id):
        raise Refusal('changed')
    owner = marker.get('operator')
    if owner is None:
        # Legacy first approvals predate the owner binding. They cannot resume.
        if job.started_at is not None or 'dispatch' in marker:
            raise Refusal('changed')
        return None
    if marker['approval'] != _approval(job, marker) or marker['dispatch'] != _dispatch_digest(store, job, marker):
        raise Refusal('changed')
    _require_operator(wb, owner)
    return lambda: _require_operator(wb, owner)


def revalidate(wb, job, *, running):
    """An API audit or a replay can commit while this pass owns the worker."""
    from proxy_workbench.proxies.health import outage_retry

    store = wb.jobs()
    with store._write() as conn:
        current = store.job(job.id)
        marker = collection_find._marker(store, current)
        if (
            current.state != ('running' if running else 'queued')
            or current.scope != job.scope
            or current.input_digest != job.input_digest
            or current.idempotency_key != job.idempotency_key
            or marker.get('approval') != _approval(current, marker)
        ):
            raise Refusal('changed')
        if running:
            _require_operator(wb, marker['operator'])
        else:
            require_dispatch(wb, current)
        policy = collection_find._validate(wb, [current], api=True)
        state = store.checkpoint(job.id, 'execution')['state']
        plan._protection(wb, current, policy, state, None, inspecting=True)
        if (outage_retry._later_delay(conn, current, job.created_at, None) or 0) > wb.clock():
            raise Refusal('cooldown')
        return conn.execute('PRAGMA data_version').fetchone()[0]


def _authorize(call, now):
    if call.principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    for permission in ('jobs.control', 'jobs.read', 'jobs.submit', 'read.results'):
        apiv1.require_permission(call.principal, permission, now)


def _owned(service, wb, call):
    job = service._read_job(wb.jobs(), call, call.params['id'])
    marker = collection_find._marker(wb.jobs(), job)
    if (
        not job.scope.filters.get('find_request')
        or 'region' not in job.scope.filters
        or not job.idempotency_key
        or marker.get('operator') != operator(wb, call.principal)
        or marker.get('approval') != _approval(job, marker)
    ):
        raise _conflict()
    return job, marker


def _reason(store, job, seq, record):
    state = record['state']
    (event,) = store.events(job.id, after_seq=seq - 1, limit=1)
    if (
        event.at < record['at']
        or event.type != 'job.state'
        or event.data.get('from') != 'running'
        or event.data.get('to') != 'paused'
        or state.get('store_failures')
        or state.get('target_status') == 429
        or state.get('interruption', {}).get('limited')
    ):
        raise _conflict()
    stop = state.get('stop_reason')
    if stop is not None and stop not in target_health_pause.STOPS:
        raise _conflict()
    if store.pause_reason(job) == 'heartbeat_timeout':
        return jobs.CODE_INTERRUPTED
    if (
        event.data.get('action') != 'pause'
        or event.code != stop
        or 'inflight_hold' in state
        or state['interruption']['windows'][-1]['reason'] != stop
    ):
        raise _conflict()
    return stop


def _inspect(wb, job, marker):
    store = wb.jobs()
    if (
        job.state != 'paused'
        or job.started_at is None
        or wb.conn.execute("SELECT 1 FROM job WHERE state IN ('queued','running') LIMIT 1").fetchone()
    ):
        raise _conflict()
    pin = job.scope.filters['region']
    approved = quick_find_region.require_current(wb.data, pin)
    current = collection_find._validate(wb, [job], api=True)
    record = store.checkpoint(job.id, 'execution')
    state = record['state']
    plan._protection(wb, job, current, state, None, inspecting=True)
    progress = store.queue_progress(job)
    seq = progress['last_seq']
    reason = _reason(store, job, seq, record)
    review = plan._review(wb, job, current, state)
    pending = progress['unfinished']
    if (
        review['status'] not in ('eligible', 'not_recorded', 'wait')
        or marker['approved_seq'] >= seq
        or not pending
        or pending != state['pending']
        or state['checked'] != progress['finished']
        or state['found'] >= job.scope.filters['want']
        or progress['by_state']['pending'] != pending
    ):
        raise _conflict()
    # The preview owns no writes. Until confirmation the elapsed time held by
    # a crashed request continues to grow. Bind its original timestamp and
    # counters, not a projected number of seconds that changes between calls.
    now = wb.clock()
    before = {k: state[k] for k in _COST}
    last = {k: before[k] - marker['initial_spent'][k] for k in _COST}
    saved = plan._preview_crash(job, current[3], record)
    limits, left = plan._budgets(job, current[3], saved)
    if min(left.values()) <= 0 or min(last.values()) < 0 or not job.created_at <= record['at'] <= now:
        raise _conflict()
    expiry = min(now + 60, pin['expires_at'], marker['operator']['expires_at'] or pin['expires_at'])
    if 'inflight_hold' in state:
        expiry = min(expiry, record['at'] + limits['max_seconds'] - state['seconds'])
    own_delay = max(state.get('next_attempt_at') or 0, state.get('interruption', {}).get('earliest', 0))
    if review['status'] == 'wait' and own_delay <= now:
        # Never disclose a deadline belonging to another collection.
        raise _conflict()
    report = {
        'job_id': job.id,
        'state': job.state,
        'last_seq': seq,
        'stop_reason': reason,
        'collection_id': job.collection_id,
        'profile_id': job.profile_id,
        'profile_revision': job.profile_revision,
        'protocol': job.scope.filters['protocol'],
        'countries': job.scope.filters['countries'],
        'want': job.scope.filters['want'],
        'found_at_pause': state['found'],
        'checked': progress['finished'],
        'pending': pending,
        'pending_positions': plan._pending_positions(wb.conn, job, 0),
        'budget': limits,
        'spent': before,
        'last_pass': last,
        'budget_remaining': left,
        'reservation': {k: saved[k] - before[k] for k in _COST},
        'conservative': bool(saved.get('conservative')),
        'as_of': now,
        'expires_at': expiry,
        'can_resume': own_delay <= now,
        'next_attempt_at': own_delay if own_delay > now else None,
        'region': quick_find_region.describe(approved, limits, current[2]),
    }
    digest = jobs._digest(
        job.id,
        job.input_digest,
        job.idempotency_key,
        job.created_at,
        job.started_at,
        marker,
        seq,
        reason,
        record,
        store.checkpoint(job.id, 'find_pause'),
    )
    return report, digest, saved


def preview(service, call):
    _authorize(call, service.clock())
    try:
        with service._job_reader() as store:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            wb = engine.Workbench(service.data, db_path=service.db_path, clock=service.clock, conn=store._conn)
            job, marker = _owned(service, wb, call)
            report, digest, _ = _inspect(wb, job, marker)
            quick_find_region.require_current(wb.data, job.scope.filters['region'])
    except (
        Refusal,
        jobs.JobError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OSError,
        engine.WorkbenchError,
    ):
        raise _conflict() from None
    now = service.clock()
    _authorize(call, now)
    if not report['as_of'] <= now < report['expires_at']:
        raise _conflict()
    if not report['can_resume']:
        return report
    return private_find_plan.remember(service, call, report, digest, resume=job.id)


def confirm(service, wb, call):
    _authorize(call, wb.clock())
    if not call.idempotency_key:
        raise apiv1.field_error('Idempotency-Key', 'required to approve a continuation')
    if (
        call.body.get('confirm_resume') is not True
        or call.body.get('confirm_region') is not True
        or not re.fullmatch('[a-f0-9]{48}', call.body.get('plan_id', ''))
    ):
        raise apiv1.field_error('confirm_resume', 'requires a resume plan and both explicit confirmations')
    store = wb.jobs()
    try:
        with store._write():
            job, marker = _owned(service, wb, call)
            # A receipt is per job, operator and request key. It survives later
            # pauses, server restarts and release changes without waking a worker.
            slot = 'resume.' + jobs._digest(marker['operator'], call.idempotency_key)[:56]
            request = jobs._digest(call.body)
            prior = store.checkpoint(job.id, slot)
            if prior:
                if prior['state']['request'] != request:
                    raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409)
                return prior['state']['receipt']
            expected, issued, expiry, deadline, _, _ = private_find_plan.claim(service, wb, call, resume=job.id)
            report, actual, saved = _inspect(wb, job, marker)
            if not report['can_resume'] or expected != actual or report['last_seq'] != call.body['last_seq']:
                raise _conflict()
            if 'inflight_hold' in store.checkpoint(job.id, 'execution')['state']:
                plan._save_execution(store, job, saved)
            queued = store.resume(job.id, scope=job.scope, expected_seq=report['last_seq'])
            seal(store, queued, marker['operator'])
            receipt = {
                'job_id': job.id,
                'collection_id': job.collection_id,
                'state': 'queued',
                'resume_confirmed': True,
                'approved_seq': store.last_seq(job.id),
                'spent': {k: saved[k] for k in _COST},
                'budget_remaining': report['budget_remaining'],
            }
            store.save_checkpoint(job.id, slot, {'request': request, 'receipt': receipt}, emit=False)
            private_find_plan.before_commit(call, wb, (issued, expiry, deadline), job.scope.filters['region'])
            _authorize(call, wb.clock())
    except (
        Refusal,
        jobs.JobError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OSError,
        engine.WorkbenchError,
    ):
        raise _conflict() from None
    jobrunner.notify_queued(wb.db_path, queued)
    return receipt
