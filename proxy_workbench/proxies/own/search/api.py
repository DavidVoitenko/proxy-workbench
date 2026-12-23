"""Private collection search through the existing authenticated job API."""
from __future__ import annotations

from concurrent.futures import Future
from contextlib import closing, contextmanager
from dataclasses import replace
import hashlib
import json
import re
import secrets
import sqlite3
import time

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from . import advance as private_find_advance
from proxy_workbench.proxies.results import quick_find
from proxy_workbench.proxies.checks import engine
from proxy_workbench.base.local_arguments import Refusal


_FIELDS = frozenset({
    'collection_id', 'profile_id', 'profile_revision', 'private_find', 'no_sources',
    'countries', 'protocol', 'want', 'max_seconds', 'workers', 'rate', 'budget', 'advance_from', 'region',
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
    maximum = 5000
    if 'region' in body:
        maximum = jobs.PROTECTED_QUEUE_LIMIT
        if not re.fullmatch('[a-zA-Z]{2}', body['region']['country']):
            raise apiv1.field_error('region.country', 'expected a two-letter country code')
        if 'advance_from' in body:
            raise apiv1.field_error('advance_from', 'signed limits apply to one queue only')
    cap = budget.get('max_items', maximum)
    if cap > maximum:
        raise apiv1.field_error('budget.max_items', f'at most {maximum} for this private search')
    time_limits = [b['max_seconds'] for b in (body, budget) if 'max_seconds' in b]
    if 'advance_from' in body and not re.fullmatch('job-[0-9a-f]{16}', body['advance_from']):
        raise apiv1.field_error('advance_from', 'expected a private search job ID')
    options = {k: v for k, v in body.items() if k not in (
        'no_sources', 'private_find', 'budget', 'max_seconds', 'advance_from', 'region')}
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


def _receipt(job, total, body):
    receipt = dict(job_id=job.id, state=job.state, kind=job.kind, items=total, collection_id=job.collection_id,
                   profile_id=job.profile_id, profile_revision=job.profile_revision, no_sources=True,
                   private_find=True, want=body['want'], countries=job.scope.filters['countries'],
                   budget=dict(job.scope.budgets))
    if 'region' in body:
        # A replay returns the approved release even if it is no longer installed.
        receipt['region'] = json.loads(job.scope.to_json())['filters']['region']
    if 'advance_from' in body:
        receipt.update(advance_from=body['advance_from'], queue_want=job.scope.filters['want'])
    return receipt


def plan(service, call):
    from . import plan as private_find_plan
    private_find_plan.authorize(call, service.clock())
    if call.body.get('private_find') is not True:
        raise apiv1.field_error('private_find', 'must be true for a private search')
    args, cap = _options(call.body)
    return private_find_plan.preview(service, call, args, cap)


def submit(workbench, call, *, service=None):
    """The request digest survives restarts, separately from mutable collection contents."""
    started = time.monotonic()
    body = dict(call.body)
    confirmed = any(name in body for name in ('plan_id', 'confirm_plan', 'advance_from', 'region', 'confirm_region'))
    governed = body.get('require_robots') is True
    if governed:
        del body['require_robots']
        # A plan or successor has its own approval contract. Never strip
        # the policy flag and silently consume an ungoverned plan.
        if confirmed or not call.idempotency_key:
            raise apiv1.field_error('require_robots', 'requires a direct, idempotent private search')
        from . import plan as private_find_plan
        private_find_plan.authorize(call, workbench.clock())
        for permission in ('jobs.read', 'read.results.detail'):
            apiv1.require_permission(call.principal, permission, workbench.clock())
    if confirmed:
        from . import plan as private_find_plan
        private_find_plan.authorize(call, workbench.clock())
        if (service is None or body.get('private_find') is not True or body.pop('confirm_plan', None) is not True
                or not body.pop('plan_id', None)):
            raise apiv1.field_error('confirm_plan', 'requires plan_id and explicit confirmation')
        approval = body.pop('confirm_region', None)
        if ('region' in body and approval is not True) or ('region' not in body and approval is not None):
            raise apiv1.field_error('confirm_region', 'requires region and explicit confirmation')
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
                    receipt = _receipt(old, store.queue_progress(old)['total'], body)
                    if confirmed:
                        receipt['plan_confirmed'] = True
                    return receipt
            prepared = pin = None
            if confirmed:
                prepared, lease, marker, spent, pin = private_find_plan.consume(
                    service, workbench, call, args, cap, body)
            if pin is not None:
                try:
                    collection_find.require_ready(workbench, args)
                except (Refusal, ValueError, TypeError):
                    raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                         action='Review the previous service pause before a new search.') from None
            job, selected, _, _ = quick_find._queue(
                workbench, args, args.countries, geo, started, api_request=request_hash,
                idempotency_key=durable_key, max_items=cap, prepared=prepared,
                find_parent=body.get('advance_from'), require_robots=governed, region=pin)
            if confirmed:
                if pin is None:
                    private_find_advance.attach(store, job, marker, spent)
                else:
                    try:
                        from . import resume as private_find_resume
                        collection_find.seal_plan(workbench, job, len(selected), started)
                        private_find_resume.seal(store, job, marker['operator'])
                    except (Refusal, ValueError, jobs.Validation, engine.WorkbenchError):
                        raise private_find_plan._conflict() from None
                private_find_plan.before_commit(call, workbench, lease, pin)
    except Refusal as exc:
        if str(exc) == 'unknown_collection':
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404) from None
        raise apiv1.field_error('profile_id', 'select an active saved profile revision') from None
    except jobs.Validation:
        raise apiv1.field_error('profile_revision', 'saved profile or collection unavailable') from None
    jobrunner.notify_queued(workbench.db_path, job)
    receipt = _receipt(job, len(selected), body)
    if confirmed:
        receipt['plan_confirmed'] = True
    return receipt


def matches(service, store, job, *, poll=None, sort=None, max_latency_ms=None, min_valid_seconds=0,
            match_limit=None, stable_principal=None, verified_inputs=()):
    """The response is a current verdict, never a copy of a stale job result."""
    if (job.kind not in ('run', 'recheck') or not job.scope.filters.get('find_request')
            or job.scope.filters.get('no_sources') is not True):
        raise apiv1.field_error('matches', 'requires a private_find job')
    try:
        # A robots decision can change without a database commit.
        robots = job.scope.filters.get('require_robots')
        result = private_find_advance.matches(service, store, job, poll=None if robots else poll,
                                              sort=sort, max_latency_ms=max_latency_ms,
                                              min_valid_seconds=min_valid_seconds, match_limit=match_limit,
                                              stable_principal=stable_principal, verified_inputs=verified_inputs)
        if robots:
            from proxy_workbench.integrations.mcp import robots as mcp_robots
            wb = engine.Workbench(service.data, conn=store._conn)
            _, _, raw = jobrunner.resolve_profile(wb, job.profile_id, job.profile_revision, active=True)
            mcp_robots.require_search(service.data, job.collection_id, job.profile_id, job.profile_revision,
                                      raw, expected=job.scope.filters.get('robots_digest', ''))
        return result
    except (Refusal, jobs.Validation, ValueError):
        raise apiv1.ApiError('E_CONFLICT_REVISION', status=409) from None


class _MatchPoll:
    """Keep only an opaque validator, the selection digest and its time bounds."""

    def __init__(self, service, call, *, batch=None, transient=None):
        self.batch = batch
        self.transient = transient
        self.service = service
        self.call = call
        # Sample before opening the snapshot. A racing commit invalidates
        # this stamp even when the initial response still sees the old rows.
        self.version = batch[0] if batch is not None else service._progress_version.sample(service.db_path)
        self.stable = False
        self.history_until = float('inf')

    def unchanged(self, wb, identity, policy, minimum, geo, denylist, min_valid_seconds, *, current=None):
        # A local rule file or GeoIP can change independently of SQLite. With
        # the old job-specific key, an expired row can reveal an older verdict.
        if current is None:
            current = tuple(db.primary_key(wb.conn, 'results')) == db.RESULTS_KEY
        if self.version is None or geo is not None or (denylist is not None and denylist.rules) or not current:
            return False
        try:
            (wb.data / 'denylist.txt').stat()
        except FileNotFoundError:
            pass
        except OSError:
            return False
        else:
            return False
        p = self.call.principal
        grouped = self.call.operation == 'collections.matches_batch'
        selection = self.call.body if grouped else {k: v for k, v in self.call.query.items() if k != 'wait_s'}
        self.key = apiv1.digest_of((self.call.operation, self.call.params, selection, p.key_id, p.kind,
                                    p.collections, p.pools, sorted(p.permissions), p.expires_at,
                                    p.revoked_at, identity.network_id, policy.strict, minimum))
        self.stable = True
        if grouped:
            previous = self.transient
        else:
            with self.service._lock:
                previous = self.service._match_tags.get(self.call.offered)
        if previous is None:
            return False
        version, key, at, until = previous
        if self.batch is not None:
            # The shared tag contains only digests, in the requested order.
            if not isinstance(key, tuple) or self.batch[1] >= len(key):
                return False
            key = key[self.batch[1]]
        if (version != self.version or key != self.key
                or self.service._progress_version.sample(self.service.db_path) != version):
            return False
        start = time.monotonic()
        now = self.service.clock()
        self.checked_at = now
        self.recheck_at = start + (until - now - min_valid_seconds)
        return at <= now and now + min_valid_seconds < until

    def response(self, result, *, nested=False):
        if result is None:
            return apiv1.MatchRead(None, self.call.offered, recheck_at=self.recheck_at)
        if not self.stable:
            return result
        # An expiry may promote an unselected item. Bind the validator to
        # the first deadline in the actual answer, regardless of its order.
        selection = result['matches'] if nested else result
        until = min((item['valid_until'] for item in selection['items']), default=float('inf'))
        if self.call.query.get('stable_only'):
            # Stable reads store absolute time boundaries, independent of the requested TTL margin.
            until = min(selection.get('history_until', self.history_until),
                        until - self.call.query.get('min_valid_seconds', 0))
        return self.tagged(result, self.key, selection['as_of'], until)

    def tagged(self, result, key, at, until):
        tag = 'W/"' + secrets.token_hex(16) + '"'
        with self.service._lock:
            tags = self.service._match_tags
            tags[tag] = self.version, key, at, until
            if len(tags) > 32:
                tags.pop(next(iter(tags)))
        return apiv1.MatchRead(result, tag)


def _saved_filters(collection, query):
    options = dict(query)
    cap = options.pop('max_items', 5000)
    minimum = options.pop('min_valid_seconds', 0)
    maximum = options.pop('max_latency_ms', None)
    sort = options.pop('sort', None)
    stable_only = options.pop('stable_only', False)
    if maximum == 0:
        raise apiv1.field_error('max_latency_ms', 'must be positive')
    try:
        args = collection_find._search_args(dict(options, collection_id=collection))
    except Refusal as exc:
        field = 'countries' if str(exc) == 'countries' else 'profile_id'
        raise apiv1.field_error(field, 'invalid private search filters') from None
    if cap < args.want:
        raise apiv1.field_error('max_items', 'must be at least want')
    args.max_items = cap
    args.min_valid_seconds = minimum
    args.max_latency_ms = maximum
    args.sort = sort
    args.stable_only = stable_only
    return args


def cached_batch(service, call):
    from . import match_batch as private_match_batch
    collection = call.params['id']
    apiv1.require_saved_matches(call.principal, collection, service.clock())
    groups = private_match_batch.selections(collection, call.body)
    def read(request, previous):
        poll = _MatchPoll(service, request, transient=previous[0] if previous else None)
        with _saved_workbench(service) as wb:
            result = private_match_batch.read(wb, groups, timeout=request.deadline_s or 15, poll=poll,
                                              principal=request.principal)
        apiv1.require_saved_matches(request.principal, collection, service.clock())
        if result is None:
            # A waiting reader owns its response and the time of its own
            # validation. Do not retain a POST validator in the GET tag cache.
            rows = [dict(g, countries=list(g['countries']), items=[row.copy() for row in g['items']])
                    for g in previous[1]['groups']]
            return dict(previous[1], groups=rows, as_of=poll.checked_at), None
        if not poll.stable:
            return result, None
        until = min((item['valid_until'] - group['min_valid_seconds']
                     for group in result['groups'] for item in group['items']), default=float('inf'))
        proof = (poll.version, poll.key, result['as_of'], min(until, poll.history_until))
        return result, (proof, result)

    return _simultaneous(service, call, call.body, read)


def cached(service, call):
    """Only an authorized API key may receive saved, credential-free private results."""
    collection = call.params['id']
    apiv1.require_saved_matches(call.principal, collection, service.clock())
    args = _saved_filters(collection, call.query)

    def read(request, previous=None):
        answer = _read_saved(service, request, args, previous)
        apiv1.require_saved_matches(call.principal, collection, service.clock())
        return answer

    # Even the default expiry order can scan the entire eligible prefix.
    # Conditional requests already have a cheap validation path.
    if type(call) is not apiv1._MatchCall or call.offered or args.max_items < 400:
        return read(call)
    return _parallel_read(service, call, read)


def _parallel_read(service, call, read):
    def conditional(request, previous):
        if previous is not None:
            request = replace(request, offered=previous.tag)
        response = read(request, previous)
        reusable = type(response) is apiv1.MatchRead and not response.not_modified
        return response, response if reusable else None

    return _simultaneous(service, call, call.query, conditional)


def _simultaneous(service, call, selection, read):
    """Temporarily share a selection only while its first reader is still running."""
    p = call.principal
    key = apiv1.digest_of((call.operation, call.params, selection, p.key_id, p.kind, p.collections, p.pools,
                            sorted(p.permissions), p.expires_at, p.revoked_at, p.rotation_grace_until))
    started = time.monotonic()
    end = started + (call.deadline_s or 15)
    with service._lock:
        pending = service._pending_matches.get(key)
        owner = pending is None
        if owner:
            service._pending_matches[key] = pending = Future()
    if owner:
        shared = None
        try:
            response, candidate = read(call, None)
            if time.monotonic() >= end:
                raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
            shared = candidate
            return response
        finally:
            # Do not retain private addresses after the in-flight read, or
            # distribute exceptions from one caller to another.
            with service._lock:
                del service._pending_matches[key]
            pending.set_result(shared)

    try:
        previous = pending.result(timeout=max(0, end - time.monotonic()))
    except TimeoutError:
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503) from None
    remaining = end - time.monotonic()
    if remaining <= 0:
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
    # Wait outside the DB transaction. Give this request a fresh connection
    # and its own authorization, profile, policy, network and expiry check.
    # The ordinary validator rereads on a commit or an uncacheable snapshot.
    result, _ = read(replace(call, deadline_s=remaining), previous)
    elapsed = time.monotonic() - started
    if elapsed >= (call.deadline_s or 15):
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
    if call.operation in ('collections.matches', 'collections.matches_batch'):
        result['elapsed_s'] = round(elapsed, 3)
    return result


@contextmanager
def _saved_workbench(service):
    conn = service.connection()
    if conn is None:
        raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
    try:
        with closing(conn):
            yield engine.Workbench(service.data, db_path=service.db_path, clock=service.clock, conn=conn)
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


def _read_saved(service, call, args, previous):
    poll = _MatchPoll(service, call) if type(call) is apiv1._MatchCall else None
    with _saved_workbench(service) as wb:
        result = quick_find.cached(wb, args, args.countries, cap=args.max_items,
                                   min_valid_seconds=args.min_valid_seconds, timeout=call.deadline_s or 15, poll=poll,
                                   max_latency_ms=args.max_latency_ms, sort=args.sort, stable_only=args.stable_only,
                                   principal=call.principal)
    if previous is not None and result is None:
        # A successful internal validation still needs a complete 200 response.
        # Give this caller the time of its own check and detached records.
        return apiv1.MatchRead(dict(previous, as_of=poll.checked_at,
                                    items=[dict(row) for row in previous['items']]), previous.tag)
    return poll.response(result) if poll is not None else result
