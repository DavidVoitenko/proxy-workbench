"""One successor per confirmed private queue, with a shared worker allowance."""
from __future__ import annotations

import math
import time

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.base.http_outcomes import service_stop


def conflict():
    return apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                          action='Check the last approved job, current matches and remaining limits.')


def _marker(store, key):
    return (store.checkpoint(key, 'find_plan') or {}).get('state') or {}


def _chain(store, job, marker):
    """Walk only reciprocal links in the same private scope, newest first."""
    head = job.id
    scope = job.scope
    identity = scope.collection_id, scope.profile_id, scope.profile_revision
    binding, want = marker.get('binding'), marker.get('want')
    if not binding or type(want) is not int or not 1 <= want <= 1000:
        raise conflict()
    while True:
        current = job.scope
        flags = current.filters
        if (job.kind != 'run' or not flags.get('find_request') or flags.get('no_sources') is not True
                or (job.collection_id, job.profile_id, job.profile_revision) != identity
                or (current.collection_id, current.profile_id, current.profile_revision) != identity
                or current.profile_digest != scope.profile_digest
                or flags.get('countries') != scope.filters.get('countries')
                or flags.get('protocol') != scope.filters.get('protocol')):
            raise conflict()
        if (type(flags.get('want')) is not int or not 1 <= flags['want'] <= want
                or flags.get('find_parent') != marker.get('previous')
                or marker.get('binding') != binding or marker.get('queue') != job.input_digest
                or marker.get('want') != want):
            raise conflict()
        yield job
        if 'previous' not in marker:
            return
        child = job.id
        job = store.job(marker['previous'])
        marker = _marker(store, job.id)
        # Each parent has exactly one reciprocal next link in this snapshot.
        # A cycle could only re-enter at the head, not at an interior node
        # (which would need two different children).
        if job.id == head or marker.get('next') != child:
            raise conflict()


def _input_cap(queue, principal):
    """Check the current grant and limits even for a previously verified queue."""
    scope = queue.scope
    if (queue.profile_id, queue.profile_revision) != (scope.profile_id, scope.profile_revision):
        raise conflict()
    pool = scope.filters.get('pool_id')
    if principal.pools and pool is not None and pool not in principal.pools:
        raise conflict()
    cap = scope.budgets.get('max_items', 5000)
    if type(cap) is not int or not 1 <= cap <= 5000:
        raise conflict()
    return cap


def _check_input(conn, queue, cap, rows=None):
    if rows is None:
        rows = conn.execute("""SELECT item_id,endpoint_id,access_id,access_revision
                               FROM job_item WHERE job_id=? ORDER BY rowid LIMIT ?""", (queue.id, cap + 1))
        rows.row_factory = None
    digest, size = jobs._digest_rows(queue.kind, queue.scope, rows)
    if digest != queue.input_digest or size > cap:
        raise conflict()


def _approved(store, queues, principal, *, verified_inputs=()):
    """Check each frozen private input before rating any of its saved members."""
    for queue in queues:
        cap = _input_cap(queue, principal)
        if (queue.id, queue.input_digest) not in verified_inputs:
            _check_input(store._conn, queue, cap)
        yield queue


def matches(service, store, job, *, poll=None, sort=None, max_latency_ms=None, min_valid_seconds=0,
            match_limit=None, stable_principal=None, verified_inputs=()):
    marker = _marker(store, job.id)

    def select(at, validator):
        try:
            history = _chain(store, job, marker) if 'previous' in marker else None
            if history is None and job.scope.filters.get('find_parent') is not None:
                raise conflict()
            want = marker.get('want') if history is not None else job.scope.filters['want']
            if match_limit is not None:
                if type(want) is not int or not 1 <= want <= 1000:
                    raise conflict()
                want = min(want, match_limit)
            if stable_principal is not None:
                history = _approved(store, (job,) if history is None else history, stable_principal,
                                    verified_inputs=verified_inputs)
            return collection_find._results(
                service, store._conn, job, now=at, poll=validator, history=history, want=want,
                sort=sort, max_latency_ms=max_latency_ms, min_valid_seconds=min_valid_seconds,
                stable_principal=stable_principal)
        except jobs.JobNotFound:
            raise conflict() from None

    now = service.clock()
    result = select(now, poll)
    if result is None:
        return None
    size = result['found']
    at = service.clock()
    if stable_principal is not None and at < now:
        raise conflict()
    current = collection_find._current(result, at, min_valid_seconds=min_valid_seconds)
    if at < now or current['found'] != size or at >= current.get('history_until', math.inf):
        if poll is not None:
            poll.stable = False
        # Even an empty list can gain a winner when an old refusal ages out.
        # Refill a filtered list once on the pinned snapshot. A second rating
        # change during the read cannot be fixed by dropping expired items.
        if at > now and (stable_principal is not None or min_valid_seconds
                         or max_latency_ms is not None or sort == 'latency'):
            current = select(at, None)
            stamp = service.clock()
            if stable_principal is not None and not at <= stamp < current.get('history_until', math.inf):
                raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
            return collection_find._current(current, stamp, min_valid_seconds=min_valid_seconds)
    return current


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


def previous(wb, key, args, binding, limits, now, deadline, *, verified_prefix=None):
    """Reuse queue seals only for a prefix verified in this exact snapshot."""
    store = wb.jobs()
    try:
        job = store.job(key)
        if job.collection_id != args.collection:
            raise jobs.JobNotFound(key)
        marker = _marker(store, key)
        if 'next' in marker or marker.get('binding') != binding or marker.get('want') != args.want:
            raise conflict()
        offset = 0
        spent = _cost(store, job, limits)
        require_handoff(store, job, store.checkpoint(job.id, 'execution')['state'])

        def verified():
            nonlocal offset
            for queue in _chain(store, job, marker):
                if time.monotonic() >= deadline:
                    raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
                if queue.state != 'succeeded' or store.unfinished(queue.id):
                    raise conflict()
                # Each verified predecessor was full. Only its ordered inputs
                # are fixed. Always yield it for a fresh admission decision.
                offset += limits['max_items']
                if verified_prefix is None:
                    rows = wb.conn.execute("""SELECT item_id,endpoint_id,access_id,access_revision
                                              FROM job_item WHERE job_id=? ORDER BY rowid""", (queue.id,))
                    rows.row_factory = None
                    digest, size = jobs._digest_rows('run', queue.scope, rows)
                    if digest != queue.input_digest or size != limits['max_items']:
                        raise conflict()
                yield queue
            if verified_prefix is not None and offset != verified_prefix:
                raise conflict()

        items = collection_find._results(wb, store._conn, job, now=now, history=verified(), want=args.want)['items']
        if len(items) >= args.want:
            raise conflict()
        return marker, offset, items, spent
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
