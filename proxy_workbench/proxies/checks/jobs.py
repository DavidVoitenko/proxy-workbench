"""Register and finish persistent scan jobs and coordinate pool rechecks."""
from __future__ import annotations

import json
import sqlite3

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db as schema
from proxy_workbench.base.i18n import tr
from .workbench import WorkbenchError


def submit_scan_job(workbench, db, kind, *, profile, profile_revision, collection_id,
                    candidates, filters=None, budgets=None, idempotency_key=None,
                    continue_interrupted=False):
    """Register a scan in the persistent lifecycle and return its job id.

    ``idempotency_key`` makes a repeated request return the same job instead of
    starting a second one.  Every queue item is created here, so
    a restart knows what was still unfinished.

    Pass ``candidates=None`` to queue the collection's selected protocol. An explicit
    iterable (including an empty selection) retains exactly its own scope.

    ``continue_interrupted`` is for a caller that holds ``workbench.lock``, so
    no other process can be measuring: a job of this kind still ``running`` was
    left by a process that died, and it is paused instead of blocking every
    later run with ``E_CONFLICT_BUSY``.  A paused job asked for exactly the same
    work is then resumed rather than started again, so its finished items --
    the dead addresses included -- are not measured a second time.
    """
    from .engine import PUBLIC_ACCESS_ID, collection_queue
    from ..jobs import store as jobs
    store = workbench.jobs()
    scope = jobs.Scope(collection_id=collection_id, profile_id=profile,
                      profile_revision=int(profile_revision or 1), profile_digest=profile,
                      filters=filters or {}, budgets=budgets or {})
    if candidates is None:
        items = collection_queue(db, collection_id, protocol=scope.filters.get('protocol') or 'all')
    else:
        items = [value if isinstance(value, jobs.QueueItem) else
                 jobs.QueueItem(endpoint_id=schema.upsert_endpoint(db, value),
                                access_id=PUBLIC_ACCESS_ID, access_revision=1)
                 for value in candidates]
    db.commit()
    if continue_interrupted:
        for stale in store.jobs(state='running'):
            if stale.kind == kind or (stale.kind == 'run' and stale.scope.filters.get('cli_run')):
                store.pause(stale.id, reason_code=jobs.CODE_INTERRUPTED)
        paused_jobs = store.jobs(kind=kind, state='paused', newest_first=True)
        if paused_jobs:
            digest = jobs._input_digest(kind, scope, items)
            for paused in paused_jobs:
                if paused.input_digest == digest:
                    store.resume(paused.id)
                    store.start(paused.id)
                    return paused.id
    job = store.submit(kind, scope, items, idempotency_key=idempotency_key)
    # ``queued`` -> ``running`` before the first claim; refused with
    # E_CONFLICT_BUSY while another job is already measuring.
    try:
        store.start(job.id)
    except jobs.JobError as exc:
        # A queued job nobody runs would be picked up later by the background
        # runner as work the user never asked it to do.
        if job.state == 'queued' and not idempotency_key:
            store.cancel(job.id, reason_code=getattr(exc, 'code', None))
        raise
    return job.id


def pause_scan_job(store, job_id):
    """Leave an interrupted job resumable; a refusal is not an error here."""
    from ..jobs import store as jobs
    if not job_id:
        return None
    try:
        return store.pause(job_id, reason_code=jobs.CODE_INTERRUPTED)
    except (jobs.JobError, sqlite3.Error):
        return None


def finish_scan_job(store, job_id, state, reason_code):
    """Close a job with its honest state; a refusal is not an error here."""
    from ..jobs import store as jobs
    if not job_id:
        return None
    try:
        return store.finish(job_id, state=state, reason_code=reason_code)
    except jobs.JobError:
        return None


def run_pool_recheck(workbench, pool_id, *, job_id, protocol='all', max_seconds=None,
                     deadline_s=None, on_progress=None):
    """Run a queued ``pool_recheck`` job: measure the pool's own collection.

    The route ``POST /v1/pools/{id}/recheck`` used to create this job and
    nothing ever executed it -- no consumer of the kind existed anywhere in the
    tree, so the client got a ``job_id`` for a run that could not start.  This
    is that consumer: the same :func:`scan`, the same profile and revision the
    pool was created with, and the job is the one the observations are written
    into, so progress, recovery and the per-item states all belong to it.

    What the pool asks for travels into the run as ``want``/``count_what`` from
    :meth:`pools.PoolSpec.find_request` -- the unit is the pool's own, not a
    hard-coded one, so a pool capped per exit-IP is measured in exits.
    """
    from .engine import asyncio, finish_scan_job, local_provider_resolver, scan

    store = workbench.jobs()
    spec = workbench.pools().require(pool_id)
    collection = str(spec.collection_id)
    profile_row = workbench.conn.execute('SELECT config FROM profiles WHERE id=?',
                                         (spec.profile_id,)).fetchone()
    if profile_row is None:
        raise WorkbenchError(
            tr(f'Профиль пула не найден: {spec.profile_id}', f'pool profile not found: {spec.profile_id}'),
            'E_STATE_PROFILE_UNKNOWN')
    config = json.loads(profile_row[0])
    status = workbench.pools().status(pool_id)
    want = int((getattr(status, 'find', None) or {}).get('n') or 0)
    count_what = str((getattr(status, 'find', None) or {}).get('what') or spec.count_unit)
    store.start(job_id)
    # `scan` answers with the profile id; the run's own state travels in
    # `run_state`, so that is where the numbers are read from.
    state = {}
    try:
        asyncio.run(scan(
            workbench.conn, config, protocol=protocol, recheck=True,
            collection_id=collection, profile_revision=int(spec.profile_revision),
            want=want, count_what=count_what, job_id=job_id, job_store=store,
            provider_of=local_provider_resolver(workbench.data),
            deadline_s=max_seconds or deadline_s, on_progress=on_progress,
            progress=bool(on_progress), run_state=state))
    except Exception as exc:  # noqa: BLE001 - the job must close honestly
        from ..jobs import store as joblifecycle
        finish_scan_job(store, job_id, 'failed', getattr(exc, 'code', None)
                        or joblifecycle.CODE_INTERRUPTED)
        raise
    terminal = 'succeeded' if (state or {}).get('state') == core.SELECTION_COMPLETE else 'partial'
    finish_scan_job(store, job_id, terminal, (state or {}).get('stop_reason') or 'E_VERDICT_OK')
    return {'job_id': job_id, 'state': state or {}, 'pool_id': pool_id,
            'collection_id': collection, 'profile_id': spec.profile_id,
            'profile_revision': int(spec.profile_revision),
            'want': want, 'count_what': count_what, 'job_state': terminal}
