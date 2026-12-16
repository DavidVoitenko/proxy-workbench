"""Private collection search through the existing authenticated job API."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import sqlite3
import time

from . import apiv1, collection_find, geoip, jobrunner, jobs, quick_find
from . import proxytool as engine
from .source_assessment import Refusal


_FIELDS = frozenset({
    'collection_id', 'profile_id', 'profile_revision', 'private_find', 'no_sources',
    'countries', 'protocol', 'want', 'max_seconds', 'workers', 'rate', 'budget',
})
_BUDGET = frozenset({'max_items', 'max_seconds', 'max_bytes', 'max_requests'})


def _options(body):
    for field in sorted(body.keys() - _FIELDS):
        raise apiv1.field_error(field, 'not an option for a private search')
    for field in ('collection_id', 'profile_id', 'profile_revision', 'want'):
        if not body.get(field):
            raise apiv1.field_error(field, 'required for a private search')
    if body.get('no_sources') is not True:
        raise apiv1.field_error('no_sources', 'must be true for a private search')
    budget = body.get('budget') or {}
    for key in sorted(budget.keys() - _BUDGET):
        raise apiv1.field_error('budget.' + key, 'unsupported search limit')
    cap = budget.get('max_items', 5000)
    if cap > 5000:
        raise apiv1.field_error('budget.max_items', 'at most 5000 for a private search')
    time_limits = [b['max_seconds'] for b in (body, budget) if 'max_seconds' in b]
    options = {k: v for k, v in body.items() if k not in ('no_sources', 'private_find', 'budget', 'max_seconds')}
    options.update(confirm=True, deadline=min(time_limits, default=60))
    for key in ('max_requests', 'max_bytes'):
        if key in budget:
            options[key] = budget[key]
    try:
        args = collection_find._settings(options)
    except Refusal as exc:
        field = 'countries' if str(exc) == 'countries' else 'private_find'
        raise apiv1.field_error(field, 'invalid private search options or limits') from None
    if args.want > cap:
        raise apiv1.field_error('want', 'cannot exceed budget.max_items')
    return args, cap


def _receipt(job, total):
    return dict(job_id=job.id, state=job.state, kind=job.kind, items=total, collection_id=job.collection_id,
                profile_id=job.profile_id, profile_revision=job.profile_revision, no_sources=True,
                private_find=True, want=job.scope.filters['want'], countries=job.scope.filters['countries'],
                budget=dict(job.scope.budgets))


def plan(service, call):
    from . import private_find_plan
    private_find_plan.authorize(call, service.clock())
    if call.body.get('private_find') is not True:
        raise apiv1.field_error('private_find', 'must be true for a private search')
    args, cap = _options(call.body)
    return private_find_plan.preview(service, call, args, cap)


def submit(workbench, call, *, service=None):
    """The request digest survives restarts, separately from mutable collection contents."""
    started = time.monotonic()
    body = dict(call.body)
    confirmed = 'plan_id' in body or 'confirm_plan' in body
    if confirmed:
        from . import private_find_plan
        private_find_plan.authorize(call, workbench.clock())
        if (service is None or body.get('private_find') is not True or body.pop('confirm_plan', None) is not True
                or not body.pop('plan_id', None)):
            raise apiv1.field_error('confirm_plan', 'requires plan_id and explicit confirmation')
        if not call.idempotency_key:
            raise apiv1.field_error('Idempotency-Key', 'required to confirm a plan')
    args, cap = _options(body)
    apiv1.require_scope(call.principal, 'collection', args.collection)
    request_hash = hashlib.sha256(json.dumps(call.body, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    durable_key = None
    if call.idempotency_key:
        identity = json.dumps([call.principal.key_id, call.operation, call.idempotency_key])
        durable_key = 'run:' + hashlib.sha512(identity.encode()).hexdigest()
    geo = geoip.CountryDB.load_optional(geoip.default_path(workbench.data)) if args.countries and not confirmed else None
    store = workbench.jobs()
    try:
        with store._write() as conn:
            if durable_key:
                row = conn.execute('SELECT id FROM job WHERE idempotency_key=?', (durable_key,)).fetchone()
                if row:
                    old = store.job(row[0])
                    if (old.scope.filters.get('find_request') != request_hash
                            or old.collection_id != args.collection or old.kind != 'run'):
                        raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409)
                    receipt = _receipt(old, store.queue_progress(old)['total'])
                    if confirmed:
                        receipt['plan_confirmed'] = True
                    return receipt
            prepared = None
            if confirmed:
                prepared, lease = private_find_plan.consume(service, workbench, call, args, cap, body)
            job, selected, _, _ = quick_find._queue(
                workbench, args, args.countries, geo, started, api_request=request_hash,
                idempotency_key=durable_key, max_items=cap, prepared=prepared)
            if confirmed:
                private_find_plan.before_commit(call, workbench, lease)
    except Refusal as exc:
        if str(exc) == 'unknown_collection':
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404) from None
        raise apiv1.field_error('profile_id', 'select an active saved profile revision') from None
    except jobs.Validation:
        raise apiv1.field_error('profile_revision', 'saved profile or collection unavailable') from None
    jobrunner.notify_queued(workbench.db_path, job)
    receipt = _receipt(job, len(selected))
    if confirmed:
        receipt['plan_confirmed'] = True
    return receipt


def matches(service, store, job):
    """The response is a current verdict, never a copy of a stale job result."""
    if (job.kind not in ('run', 'recheck') or not job.scope.filters.get('find_request')
            or job.scope.filters.get('no_sources') is not True):
        raise apiv1.field_error('matches', 'requires a private_find job')
    try:
        return collection_find._results(service, store._conn, job, now=service.clock())
    except (Refusal, jobs.Validation, ValueError):
        raise apiv1.ApiError('E_CONFLICT_REVISION', status=409) from None


def cached(service, call):
    """Only an authorized API key may receive saved, credential-free private results."""
    collection = call.params['id']

    def authorize():
        if call.principal.kind != 'api_key':
            raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
        apiv1.require_scope(call.principal, 'collection', collection)
        for permission in ('collections.read', 'read.results', 'read.results.detail'):
            apiv1.require_permission(call.principal, permission, service.clock())

    authorize()
    options = dict(call.query)
    cap = options.pop('max_items', 5000)
    minimum = options.pop('min_valid_seconds', 0)
    try:
        args = collection_find._settings(dict(options, collection_id=collection, confirm=True))
    except Refusal as exc:
        field = 'countries' if str(exc) == 'countries' else 'profile_id'
        raise apiv1.field_error(field, 'invalid private search filters') from None
    if cap < args.want:
        raise apiv1.field_error('max_items', 'must be at least want')
    conn = service.connection()
    if conn is None:
        raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
    try:
        with closing(conn):
            wb = engine.Workbench(service.data, db_path=service.db_path, clock=service.clock, conn=conn)
            result = quick_find.cached(wb, args, args.countries, cap=cap,
                                       min_valid_seconds=minimum, timeout=call.deadline_s or 15)
    except Refusal as exc:
        if str(exc) == 'unknown_collection':
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404) from None
        if str(exc) == 'deadline':
            raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503) from None
        raise apiv1.field_error('profile_id', 'select an active saved profile revision') from None
    except (jobs.Validation, ValueError):
        raise apiv1.field_error('profile_revision', 'saved profile or measurements unavailable') from None
    except (OSError, sqlite3.Error, engine.WorkbenchError):
        raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503) from None
    authorize()
    return result
