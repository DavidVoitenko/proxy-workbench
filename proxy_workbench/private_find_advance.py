"""One successor per confirmed private queue, with a shared worker allowance."""
from __future__ import annotations

import heapq
import math
import time

from . import apiv1, collection_find, jobs
from .http_outcomes import service_stop


def conflict():
    return apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                          action='Check the last approved job, current matches and remaining limits.')


def _marker(store, key):
    return (store.checkpoint(key, 'find_plan') or {}).get('state') or {}


def _chain(store, job, marker):
    """Walk only reciprocal links in the same private scope, newest first."""
    seen = set()
    binding = marker['binding']
    scope = job.scope
    while True:
        if (job.id in seen or job.kind != 'run' or not job.scope.filters.get('find_request')
                or job.scope.filters.get('no_sources') is not True
                or job.collection_id != scope.collection_id or job.profile_id != scope.profile_id
                or job.profile_revision != scope.profile_revision or job.scope.profile_digest != scope.profile_digest
                or marker.get('binding') != binding or marker.get('queue') != job.input_digest):
            raise conflict()
        seen.add(job.id)
        yield job
        if 'previous' not in marker:
            return
        child = job.id
        job = store.job(marker['previous'])
        marker = _marker(store, job.id)
        if marker.get('next') != child:
            raise conflict()


def _results(app, store, history, now, want):
    def admitted():
        for queue in history:
            yield from collection_find._results(app, store._conn, queue, now=now)['items']

    items = heapq.nsmallest(want, admitted(), key=lambda row: (not row['reused'], row['proxy']))
    return dict(items=items, as_of=now, found=len(items), missing=want - len(items),
                reused=sum(item['reused'] for item in items))


def matches(service, store, job):
    now = service.clock()
    marker = _marker(store, job.id)
    if 'previous' not in marker:
        return collection_find._results(service, store._conn, job, now=now)
    try:
        return _results(service, store, _chain(store, job, marker), now, marker['want'])
    except jobs.JobNotFound:
        raise conflict() from None


def _cost(store, job, limits):
    state = (store.checkpoint(job.id, 'execution') or {}).get('state') or {}
    frozen = (store.checkpoint(job.id, 'collection') or {}).get('state') or {}
    if (frozen.get('queue_ready') is not True or state.get('state') != 'complete'
            or state.get('stop_reason') not in ('complete', 'want_reached', 'want_short_endpoint',
                                                 'want_unreachable_endpoint')
            or service_stop(state) or 'inflight_hold' in state or state.get('store_failures')):
        raise conflict()
    spent = {}
    for key in ('requests', 'bytes', 'seconds'):
        cost = state.get(key)
        preparation = frozen.get(key)
        for value in (cost, preparation):
            if (type(value) is not int and not (key == 'seconds' and type(value) is float)
                    or not 0 <= value < limits['max_' + key]):
                raise conflict()
        spent[key] = cost + preparation
        if spent[key] >= limits['max_' + key]:
            raise conflict()
    return spent


def require_handoff(store, job, saved):
    """Reject a missing or rolled-back shared allowance before any further work."""
    previous_id = job.scope.filters.get('find_parent')
    if previous_id is None:
        return
    marker = _marker(store, job.id)
    if (marker.get('previous') != previous_id or marker.get('queue') != job.input_digest
            or not marker.get('binding')):
        raise jobs.Validation('private search plan changed')
    try:
        parent = store.job(previous_id)
        prior = _marker(store, previous_id)
        if (parent.state != 'succeeded' or parent.collection_id != job.collection_id
                or prior.get('next') != job.id or prior.get('binding') != marker['binding']
                or prior.get('queue') != parent.input_digest):
            raise jobs.Validation('private search predecessor changed')
        minimum = _cost(store, parent, job.scope.budgets)
    except (jobs.JobNotFound, apiv1.ApiError):
        raise jobs.Validation('private search cost unavailable') from None
    for name, lower_bound in minimum.items():
        value = saved.get(name)
        if (type(value) is not int and not (name == 'seconds' and type(value) is float and math.isfinite(value))
                or value < lower_bound):
            raise jobs.Validation('private search allowance changed')


def previous(wb, key, args, binding, limits, now, deadline):
    """Verify every full queue before skipping its prefix of the approved collection."""
    store = wb.jobs()
    try:
        job = store.job(key)
        if job.collection_id != args.collection:
            raise jobs.JobNotFound(key)
        marker = _marker(store, key)
        if 'next' in marker or marker.get('binding') != binding or marker.get('want') != args.want:
            raise conflict()
        history = []
        spent = _cost(store, job, limits)
        require_handoff(store, job, store.checkpoint(job.id, 'execution')['state'])
        for queue in _chain(store, job, marker):
            if time.monotonic() >= deadline:
                raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
            if queue.state != 'succeeded' or store.unfinished(queue.id):
                raise conflict()
            rows = wb.conn.execute("""SELECT item_id,endpoint_id,access_id,access_revision
                                      FROM job_item WHERE job_id=? ORDER BY rowid""", (queue.id,))
            digest, size = jobs._digest_rows('run', queue.scope, (tuple(row) for row in rows))
            if digest != queue.input_digest or size != limits['max_items']:
                raise conflict()
            history.append(queue)
        items = _results(wb, store, history, now, args.want)['items']
        if len(items) >= args.want:
            raise conflict()
        return marker, len(history) * limits['max_items'], items, spent
    except jobs.JobNotFound:
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404) from None


def attach(store, job, marker, spent):
    """Inside the submit transaction, before the worker can claim the new job."""
    store.save_checkpoint(job.id, 'find_plan', dict(marker, queue=job.input_digest), emit=False)
    if 'previous' in marker:
        key = marker['previous']
        store.save_checkpoint(key, 'find_plan', dict(_marker(store, key), next=job.id), emit=False)
        # The worker deducts this cumulative execution checkpoint, then its
        # own new queue preparation. Never transfer verdicts or paused work.
        store.save_checkpoint(job.id, 'execution', spent, emit=False)
