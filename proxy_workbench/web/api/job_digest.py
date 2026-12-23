"""Private HTTPS summaries for explicit, scoped job reads. Never dispatch work."""
from __future__ import annotations

import copy
import hashlib
import json
import math
import time

from . import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.health import outage_retry
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quality
from proxy_workbench.proxies.health import digest
from proxy_workbench.proxies.health import pause
from proxy_workbench.proxies.health import private as history
from .job_reads import progress_summary
from .jobs import _job_visible
from .service import _scope_values


def _recent(conn, collections, pools):
    # Apply both grants *before* the recent-job limit. Other collections
    # cannot evict this reader's jobs, even indirectly through an ETag.
    predicates, params = jobs.scope_sql(collections, pools)
    allowed = ' AND '.join(predicates) or '1'
    rows = conn.execute(f"""
        SELECT j.id,j.collection_id,j.profile_id,j.profile_revision
        FROM job j JOIN collections c ON c.id=j.collection_id
        WHERE {allowed} AND c.kind='private' AND c.archived_at IS NULL AND c.id NOT IN (?,?)
          AND j.kind IN ('check','recheck','run') AND length(CAST(j.scope_json AS BLOB))<=65536
          AND ((j.state IN ('partial','succeeded') AND j.finished_at IS NOT NULL) OR j.state='paused')
          AND (j.idempotency_key IS NULL OR j.idempotency_key NOT GLOB 'outage:*')
        ORDER BY j.created_at DESC,j.id DESC LIMIT ?
    """, (*params, db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID, apiv1.DIGEST_LIMIT))
    return {key: tuple(identity) for key, *identity in rows
            if type(key) is str and outage_retry._JOB.fullmatch(key)}


class _ScopedStore(jobs.JobStore):
    """Apply the same allowlist when search validation follows a parent link."""

    def __init__(self, conn, collections, pools):
        super().__init__(conn)
        self.collections, self.pools = collections, pools
        self.recent = _recent(conn, collections, pools)
        self.shareable = True

    def job(self, job_id):
        if job_id not in self.recent:
            raise ValueError
        job = super().job(job_id)
        scope = job.scope
        if (not _job_visible(job, self.collections, self.pools)
                or (scope.collection_id, scope.profile_id, scope.profile_revision) != self.recent[job_id]):
            raise ValueError
        if job.scope.filters.get('countries'):
            # A local country database may change independently of SQLite.
            self.shareable = False
        return job


def _rules(directory):
    path = directory / 'denylist.txt'
    if path.is_symlink() or path.exists() and not path.is_file():
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
    rules = proxytool.load_local_denylist(directory)
    if rules.error or rules.invalid:
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
    return rules


# Keep a single small job only until this snapshot has classified its
# observations. Larger queues stay on the streaming reader.
_PREFETCH_BYTES = 512 * 1024


def _fingerprint(conn, scope, config, job, interruption, period, policy):
    """Hash the actual inputs to measure, after the entire queue passed access checks."""
    stamp = hashlib.sha256(json.dumps((scope, config, job.kind, job.state, job.created_at,
                                       job.finished_at, interruption, period.valid, policy)).encode())
    # Mirror target_health_history._records for a private queue (no direct
    # control). Sort only item rowids, then stream one bounded verdict at a
    # time. A correction can leave all item IDs and event sequences intact.
    rows = conn.execute("""
        SELECT i.rowid,i.endpoint_id,i.state,i.observation_id,i.error_code IS NULL,
               o.started_at,o.finished_at,o.access_id,o.access_revision,e.canonical,
               CASE WHEN i.state='done' AND a.mode='none' AND a.secret_ref IS NULL
                         AND length(CAST(o.verdict AS BLOB))<=? THEN CAST(o.verdict AS BLOB) END
        FROM job_item i LEFT JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
             AND o.endpoint_id=i.endpoint_id AND o.profile_id=? AND o.profile_revision=?
        LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
             AND a.access_revision=o.access_revision
        LEFT JOIN endpoints e ON e.id=i.endpoint_id AND length(CAST(e.canonical AS BLOB))<=512
        WHERE i.rowid IN (SELECT rowid FROM job_item WHERE job_id=?) ORDER BY i.rowid
    """, (quality.VERDICT_LIMIT, job.profile_id, job.profile_revision, job.id))
    positions = {}
    staged = {}
    left = _PREFETCH_BYTES
    for pos, row in enumerate(rows, 1):
        seq, endpoint, state, observation, clean, started, finished, access, revision, canonical = row[:-1]
        raw = row[-1]
        if not clean or not (state == 'pending' and observation is None or state == 'done' and raw):
            return None, None, None
        stamp.update(repr((*row[:-1], len(raw or b''))).encode())
        if raw:
            stamp.update(raw)
            left -= len(raw)
        if left < 0 or endpoint in positions:
            staged = None
        elif staged is not None:
            # _private rejects direct controls before this query. Preserve
            # pending positions and the two empty control fields of _records.
            staged[seq] = (endpoint, started, canonical, access, revision, raw, None, None, finished)
        positions[endpoint] = pos
    return stamp.digest(), positions, staged


class _Snapshot:
    """One bounded set of validated periods, shared only inside this transaction."""

    def __init__(self, service, store, now, deadline, candidates=None, *, path_service=None, recurrence=False):
        self.store = store
        self.conn = store._conn
        self.directory = service.data
        self.now, self.deadline = now, deadline
        self.until = math.inf
        self.entries = {}
        self.candidates = candidates
        self.path_service = path_service
        self.recurrence = recurrence
        self.measured = {}
        self.rules = _rules(self.directory)

    def entry(self, key):
        if time.monotonic() >= self.deadline:
            raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
        if key not in self.entries:
            try:
                self.entries[key] = self._measure(key)
            except (jobs.JobError, ValueError, KeyError, TypeError, RecursionError, OverflowError,
                    AttributeError, IndexError):
                self.entries[key] = None, None
        return self.entries[key]

    def _measure(self, key):
        scope, config, interruption, search, job = digest._private(
            self.conn, key, self.directory, self.now, self.rules, store=self.store)
        if self.path_service is not None:
            if (not interruption or not 1 <= self.path_service <= len(config['targets'])
                    or not any(w['reason'] in pause.STOPS for w in interruption['windows'])):
                raise ValueError
        if (self.path_service is not None or self.recurrence) and job.kind != 'run':
            digest._current_members(self.conn, job, self.rules)
        # Reject revoked membership and out-of-scope reuse before fetching
        # any verdict. The digest reader then verifies the original queue,
        # exact observation, revision and credential-free access.
        rows = self.conn.execute("""
            SELECT e.canonical,m.added_at,o.job_id,i.state
            FROM job_item i JOIN endpoints e ON e.id=i.endpoint_id
            LEFT JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
            LEFT JOIN observations o ON o.id=i.observation_id
            WHERE i.job_id=?""", (job.collection_id, key))
        verified = {key}
        for address, added, source, state in rows:
            if (state not in jobs.ITEM_STATES or type(added) not in (int, float)
                    or not 0 < added <= job.created_at or self.rules.match(address)):
                raise ValueError
            if source is not None and source not in verified:
                if not search or self.store.recent.get(source) != self.store.recent[key]:
                    raise ValueError
                self.store.job(source)
                verified.add(source)
        period = history.Period(self.conn, job, config, self.rules) if self.path_service is None else None
        stamp = staged = None
        # Partial stops depend on the execution journal, and a search can
        # refer to other queues. Keep those on the full measurement path.
        if (period is not None and self.candidates is not None and job.kind in ('check', 'recheck')
                and job.state in ('paused', 'succeeded') and self.store.shareable):
            stamp, positions, staged = _fingerprint(self.conn, scope, config, job, interruption, period, self.rules.digest)
            candidate = self.candidates.get(key)
            if stamp is not None and candidate is not None:
                old, start, end, payload = candidate
                if old == stamp and start <= self.now < end:
                    self.until = min(self.until, end)
                    self.measured[key] = candidate
                    result, times = json.loads(payload)
                    if times:
                        period.first, period.newest, period.end, period.expires = times
                        period.positions = positions
                    return result, period if times else None
        result, report, observations = digest.measure(
            self.conn, scope, config, self.now, None, search, period, interruption, staged)
        end = observations.next_change
        # Keep validators stable between actual changes. Clients can count
        # down to an absolute deadline without polling a relative timer.
        if interruption:
            latest = interruption['windows'][-1]
            if 'status' in latest and 'pause' not in result:
                result.update(service=latest['target'] + 1, http_status=latest['status'])
            if result.pop('wait_s', None) is not None:
                result['wait_until'] = interruption['until']
        if result.get('pause', {}).pop('remaining_s', 0):
            result['wait_until'] = outage_retry._execution(self.conn, key)['next_attempt_at']
        if 'wait_until' in result:
            end = min(end, result['wait_until'])
        self.until = min(self.until, end)
        result.pop('last_run_age_s', None)
        result['queue'].pop('oldest_age_s', None)
        result['queue'].pop('newest_age_s', None)
        if self.path_service is not None:
            return self._paths(job, result, interruption), None
        period = period if period.complete(report) else None
        # The history comparison is always rebuilt in this reader's scope.
        # Store only fixed codes, counts and times. Never retain identifiers
        # of measured paths, transport markers, profile data or verdicts.
        if stamp is not None and not result['queue']['unavailable'] and not (period and any(period.failures)):
            times = (period.first, period.newest, period.end, period.expires) if period else None
            payload = json.dumps((digest.codes(result), times)).encode()
            if len(payload) <= 32768:
                self.measured[key] = stamp, self.now, end, payload
        return result, period

    def _paths(self, job, result, interruption):
        """Only one service in this queue. Never supplement a gap from a neighbouring job."""
        execution = outage_retry._execution(self.conn, job.id)
        total, finished = interruption['total'], interruption['finished']
        progress = dict(total=total, finished=finished, unfinished=total - finished)
        paths = pause.path_recovery(job.id, execution, progress, result['attempts_per_service'],
                                    only_service=self.path_service)
        counts = {name: len(paths[name]) for name in ('recovered', 'still_failing', 'unconfirmed')}
        items = [dict(entry, outcome=name) for name in counts for entry in paths[name]]
        items.sort(key=lambda entry: entry['item'])
        page = dict(version=1, state=job.state, service=self.path_service, services=len(result['services']),
                    queue_size=total, runs=result['runs'], last_run=result['last_run'],
                    unavailable_runs=paths['unavailable_runs'], total=len(items), counts=counts, items=items)
        latest = interruption['windows'][-1]
        if 'status' in latest:
            page.update(stop_service=latest['target'] + 1, http_status=latest['status'])
        if 'wait_until' in result:
            page['wait_until'] = result['wait_until']
        # A stored-only run freezes its ordered queue separately after submission.
        frozen = None
        if job.kind == 'run' and not job.private_search:
            frozen = outage_retry._stored_run(self.conn, job)['queue_digest']
        page['source'] = apiv1.digest_of((job.id, job.input_digest, frozen, job.created_at, job.finished_at,
                                          execution, result['queue'], page))
        return page

    def report(self, key):
        recent = self.store.recent
        if key not in recent:
            return None
        result, period = self.entry(key)
        if result is None or self.path_service is not None:
            return result
        periods = []
        if period:
            periods.append(period)
            keys = list(recent)
            for earlier in keys[keys.index(key) + 1:]:
                if recent[earlier] != recent[key]:
                    continue
                _, prior = self.entry(earlier)
                if not prior or prior.access != period.access or prior.end >= periods[-1].first:
                    break
                periods.append(prior)
        history.attach(result, periods, self.now, include_recurrence=self.recurrence)
        result['history'].pop('oldest_age_s', None)
        result['history'].pop('newest_age_s', None)
        return digest.codes(result)


def _path_page(query, page, identity, workspace):
    """Bind the first page's ETag and every cursor to the full selection."""
    limit = query.get('path_limit', 100)
    source = apiv1.digest_of((identity, workspace, page['source']))
    stream = 'paths:' + source
    offset = 0
    if 'path_cursor' in query:
        _, offset, _ = apiv1.decode_cursor(query['path_cursor'])
        if not 0 < offset < page['total'] or query['path_cursor'] != apiv1.encode_cursor(stream, offset):
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409)
    end = offset + limit
    return dict(page, source=source, offset=offset, limit=limit, items=page['items'][offset:end],
                next_cursor=apiv1.encode_cursor(stream, end) if end < page['total'] else None)


def read(service, call, ids):
    from proxy_workbench.proxies.own.search.api import _simultaneous

    if call.principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    for permission in ('jobs.read', 'read.results', 'read.results.detail'):
        apiv1.require_permission(call.principal, permission, service.clock())
    if not 1 <= len(ids) <= apiv1.DIGEST_LIMIT:
        raise apiv1.field_error('ids', 'invalid digest batch size')
    collections = _scope_values(call.principal, 'collections')
    pools = _scope_values(call.principal, 'pools')
    path_service = call.query.get('path_service')
    recurrence = call.query.get('recurrence', False)
    if type(recurrence) is not bool or recurrence and (
            call.query.get('digest') is not True or path_service is not None):
        raise apiv1.field_error('recurrence', 'use with digest=true only')
    if path_service is not None:
        limit = call.query.get('path_limit', 100)
        if (call.operation != 'jobs.get' or len(ids) != 1 or type(path_service) is not int
                or not 1 <= path_service <= 20 or type(limit) is not int or not 1 <= limit <= 100):
            raise apiv1.field_error('path_service', 'request one service and up to 100 rows')
    identity = None
    if len(ids) > 1 or path_service is not None:
        p = call.principal
        identity = apiv1.digest_of((p.key_id, p.kind, p.collections, p.pools, sorted(p.permissions),
                                    p.expires_at, p.revoked_at, p.rotation_grace_until))

    def scan(request, previous):
        deadline = time.monotonic() + (request.deadline_s or 15)
        # Never deliver the old membership if a writer revoked access
        # during the scan. Retry once with a fresh transaction and time.
        for _ in range(2):
            version = service._progress_version.sample(service.db_path)
            files = None
            if path_service is not None or recurrence and version is None:
                files = service.progress_stamp()
                if not files or not files[0]:
                    return {}, None
            with service._job_reader(stream=True) as reader:
                if reader is None:
                    return {}, None
                store = _ScopedStore(reader._conn, collections, pools)
                if not any(key in store.recent for key in ids):
                    return {}, None
                now = service.clock()
                candidates = None
                if version is not None and identity is not None and path_service is None:
                    candidates = service._progress_version.digest_batch(version, identity)
                snapshot = _Snapshot(service, store, now, deadline, candidates,
                                     path_service=path_service, recurrence=recurrence)
                if previous is not None:
                    stamp, policy, start, end, rows = previous
                    if (stamp == version == service._progress_version.sample(service.db_path)
                            and policy == snapshot.rules.digest and start <= service.clock() < end):
                        return copy.deepcopy(rows), None
                reports = {key: data for key in ids if (data := snapshot.report(key)) is not None}
                visible = store.progress_many(list(reports), collection_ids=collections, pool_ids=pools)
                for key, row in visible.items():
                    row['digest'] = reports[key]
            if (snapshot.rules.digest != _rules(service.data).digest
                    or version is not None and version != service._progress_version.sample(service.db_path)
                    or version is None and files is not None and files != service.progress_stamp()
                    or not now <= service.clock() < snapshot.until):
                continue
            if path_service is not None:
                if time.monotonic() >= deadline:
                    raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
                for row in visible.values():
                    row['path_recovery'] = _path_page(request.query, row.pop('digest'), identity, files[0][:2])
                return visible, None
            shared = None
            if version is not None and store.shareable:
                shared = version, snapshot.rules.digest, now, snapshot.until, visible
                if candidates is not None:
                    service._progress_version.remember_digests(version, identity, snapshot.measured)
            return visible, shared
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)

    # A path selection revalidates the complete source on every page, even on a conditional GET.
    # In-flight readers may share a finished report only for the same view.
    rows = scan(call, None)[0] if path_service is not None else _simultaneous(service, call, (ids, recurrence), scan)
    if call.operation == 'jobs.get':
        if not rows:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        if path_service is not None:
            return dict(id=ids[0], path_recovery=rows[ids[0]]['path_recovery'])
        return dict(id=ids[0], digest=rows[ids[0]]['digest'])
    return progress_summary(ids, rows)
