"""Loopback approval of one frozen subset of an owned, anonymous check."""

from __future__ import annotations

import hmac
import json
import re
from dataclasses import dataclass

from . import job_digest as api_job_digest, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.health import outage_retry, history as target_health_history
from proxy_workbench.proxies.own.search import resume as private_find_resume
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from .service import _scope_values
from proxy_workbench.base.route_policy import unique_fields


@dataclass(frozen=True)
class LocalCall(apiv1.Call):
    """Only the loopback transport constructs this after authenticating the caller."""

    max_queue_depth: int = 0


class Replay(dict):
    """A durable receipt does not count as another submission."""


_INVALID = (
    jobs.JobError,
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    IndexError,
    OverflowError,
    RecursionError,
    proxytool.WorkbenchError,
)
_PERMISSIONS = ('jobs.control', 'jobs.read', 'jobs.submit', 'read.results', 'read.results.detail')
_FILTERS = {
    'protocol',
    'want',
    'max_per_host',
    'min_host_interval_s',
    'count_what',
    'cancel_on_goal',
    'reuse_fresh',
}
_BUDGETS = {'max_items', 'max_requests', 'max_bytes', 'max_seconds', 'workers', 'rate', 'timeout_s', 'deadline_s'}


def _conflict():
    return apiv1.ApiError(
        'E_CONFLICT_REVISION',
        status=409,
        action='Review the original private check, service delay and remaining limits.',
    )


def _authorize(call, now):
    if (
        type(call) is not LocalCall
        or call.principal.kind != 'api_key'
        or _scope_values(call.principal, 'pools') is not None
    ):
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    for permission in _PERMISSIONS:
        apiv1.require_permission(call.principal, permission, now)


def _operator(wb, principal):
    # A missing or unreadable scope cannot be treated as an unrestricted key.
    # Compare it in the same snapshot as the parent, including on a replay.
    row = wb.conn.execute(
        'SELECT resource_scope_json,permissions_json FROM api_keys WHERE id=?', (principal.key_id,)
    ).fetchone()
    if row:
        scope = json.loads(row[0], object_pairs_hook=unique_fields)
        rights = json.loads(row[1])
        if (
            scope == {'collections': list(principal.collections), 'pools': []}
            and type(rights) is list
            and sorted(rights) == sorted(principal.permissions)
        ):
            return private_find_resume.operator(wb, principal)
    raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)


def _parent(service, wb, call):
    """Check object scope before reading any observations, including on replay."""
    _authorize(call, wb.clock())
    owner = _operator(wb, call.principal)
    job_id = call.params['id']
    predicates, params = jobs.scope_sql(_scope_values(call.principal, 'collections'), None)
    allowed = ' AND '.join(predicates) or '1'
    row = wb.conn.execute(
        f"""
        SELECT c.revision FROM job j JOIN collections c ON c.id=j.collection_id
        WHERE {allowed} AND j.id=? AND c.kind='private' AND c.archived_at IS NULL AND c.id NOT IN (?,?)
          AND j.kind IN ('check','recheck') AND j.state IN ('succeeded','partial')
          AND length(CAST(j.scope_json AS BLOB))<=65536
    """,
        (*params, job_id, db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID),
    ).fetchone()
    if not row or not outage_retry._JOB.fullmatch(job_id):
        raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
    store = wb.jobs()
    job = service._read_job(store, call, job_id)
    filters = job.scope.filters
    if (
        job.scope.collection_id != job.collection_id
        or job.scope.profile_id != job.profile_id
        or job.scope.profile_revision != job.profile_revision
        or job.cli_owned
        or set(filters) - _FILTERS
        or set(job.scope.budgets) - _BUDGETS
        or filters.get('reuse_fresh')
        or filters.get('want')
        or wb.conn.execute(
            'SELECT 1 FROM checkpoint WHERE job_id=? AND name=?', (job_id, target_health_history._CONTROL)
        ).fetchone()
    ):
        raise _conflict()
    (first,) = store.events(job_id, limit=1)
    if (
        first.seq != 1
        or first.data.get('to') != 'created'
        or first.data.get('retry_of') is not None
        or first.data.get('input_digest') != job.input_digest
    ):
        raise _conflict()
    return job, owner, row[0]


def _review(service, wb, call, job, owner, revision, expires):
    conn = wb.conn
    if job.id not in outage_retry._recent(conn, collections=_scope_values(call.principal, 'collections')):
        raise _conflict()
    # Do not silently drop a row whose ownership or vault access cannot be
    # established. Check the entire original queue, including pending rows.
    if conn.execute(
        f"""
            SELECT 1 FROM (SELECT endpoint_id FROM job_item WHERE job_id=? LIMIT ?) i
            WHERE NOT EXISTS (SELECT 1 FROM membership m
                WHERE m.endpoint_id=i.endpoint_id AND m.collection_id=?
                  AND m.added_at>0 AND m.added_at<=? AND {quick_find._owned_member_sql(conn)})
            LIMIT 1
            """,
        (job.id, outage_retry._MAX_REVIEW + 1, job.collection_id, job.created_at),
    ).fetchone():
        raise _conflict()
    if sum(wb.jobs().active_counts().values()) >= call.max_queue_depth:
        raise apiv1.ApiError('E_LIMIT_QUEUE', status=429, retry_after=5)
    rules = api_job_digest._rules(wb.data)
    binding = jobs._digest(owner, revision, job.state, job.finished_at)
    plan = outage_retry._plan(service, conn, job.id, expires, rules, api_operator=binding)
    if not plan or plan[1] is None:
        # Keep other collections' shared cooldowns and any earlier receipt private.
        raise _conflict()
    return (*plan, rules.digest)


def preview(service, call):
    _authorize(call, service.clock())
    expires = int(service.clock()) + 120
    try:
        with service._job_reader() as store:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            wb = proxytool.Workbench(service.data, db_path=service.db_path, clock=service.clock, conn=store._conn)
            job, owner, revision = _parent(service, wb, call)
            report, scope, _, _ = _review(service, wb, call, job, owner, revision, expires)
            if not 0 < expires - service.clock() <= 120:
                raise _conflict()
            return {
                'job_id': job.id,
                'collection_id': job.collection_id,
                'profile_id': job.profile_id,
                'profile_revision': job.profile_revision,
                'targets': report['targets'],
                'counts': report['counts'],
                'positions': report['positions'],
                'limits': dict(scope.budgets),
                'min_host_interval_s': scope.filters['min_host_interval_s'],
                'expires_at': expires,
                'approval': report['approval'],
            }
    except _INVALID:
        raise _conflict() from None


def _receipt(job, child):
    return {
        'job_id': child.id,
        'parent_job_id': job.id,
        'collection_id': job.collection_id,
        'state': 'queued',
        'items': child.scope.budgets['max_items'],
    }


def _replay(service, wb, call, job, owner):
    # The worker may have superseded the original measurements and filled
    # the queue. A replay depends on the durable receipt and current grants.
    store = wb.jobs()
    prior = outage_retry._existing(wb.conn, store, job)
    if not prior:
        return None
    child = service._read_job(store, call, prior['job_id'])
    saved = store.checkpoint(child.id, 'api_outage_retry')
    identity = jobs._digest(job.id, job.input_digest, owner, call.idempotency_key)
    if not saved or saved['state']['identity'] != identity:
        raise _conflict()
    if saved['state']['request'] != jobs._digest(call.body):
        raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409)
    if saved['state']['digest'] != child.input_digest or 'pool_id' in child.scope.filters:
        raise _conflict()
    return Replay(_receipt(job, child))


def confirm(service, call):
    _authorize(call, service.clock())
    approval = call.body.get('approval', '')
    match = re.fullmatch(r'api1\.([0-9]{1,12})\.[0-9a-f]{64}', approval)
    if not match or call.body.get('confirm') is not True:
        raise apiv1.field_error('approval', 'requires a local outage retry approval and confirm=true')
    if not call.idempotency_key:
        raise apiv1.field_error('Idempotency-Key', 'required')
    expires = int(match[1])
    # A duplicate may arrive while the worker is committing a measurement.
    # Do not contend for the SQLite writer just to read back its receipt.
    try:
        with service._job_reader() as store:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
            wb = proxytool.Workbench(service.data, db_path=service.db_path, clock=service.clock, conn=store._conn)
            job, owner, _ = _parent(service, wb, call)
            receipt = _replay(service, wb, call, job, owner)
            if receipt:
                return receipt
        return service._with_workbench(lambda wb: _submit(service, wb, call, expires, approval))
    except _INVALID:
        raise _conflict() from None


def _submit(service, wb, call, expires, approval):
    store = wb.jobs()
    try:
        with store._write():
            job, owner, revision = _parent(service, wb, call)
            receipt = _replay(service, wb, call, job, owner)
            if receipt:
                return receipt
            identity = jobs._digest(job.id, job.input_digest, owner, call.idempotency_key)
            request = jobs._digest(call.body)
            report, scope, selected, policy = _review(service, wb, call, job, owner, revision, expires)
            if not hmac.compare_digest(approval, report['approval']):
                raise _conflict()
            child = outage_retry._submit(store, job.id, scope, selected)
            store.save_checkpoint(
                child.id,
                'api_outage_retry',
                {'identity': identity, 'request': request, 'digest': child.input_digest},
                emit=False,
            )
            if api_job_digest._rules(wb.data).digest != policy or not 0 < expires - wb.clock() <= 120:
                raise _conflict()
            _authorize(call, wb.clock())
    except _INVALID:
        raise _conflict() from None
    jobrunner.notify_queued(wb.db_path, child)
    return _receipt(job, child)
