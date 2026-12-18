"""Private HTTPS summaries for explicit, scoped job reads. Never dispatch work."""
from __future__ import annotations

import copy
import math
import time

from . import apiv1, db, jobs, outage_retry, proxytool, target_health_digest as digest, target_health_private as history
from .api_job_reads import progress_summary
from .api_jobs import _job_visible
from .api_service import _scope_values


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


class _Snapshot:
    """One bounded set of validated periods, shared only inside this transaction."""

    def __init__(self, service, store, now, deadline):
        self.store = store
        self.conn = store._conn
        self.directory = service.data
        self.now, self.deadline = now, deadline
        self.until = math.inf
        self.entries = {}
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
        period = history.Period(self.conn, job, config, self.rules)
        result, report, observations = digest.measure(
            self.conn, scope, config, self.now, None, search, period, interruption)
        self.until = min(self.until, observations.next_change)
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
            self.until = min(self.until, result['wait_until'])
        result.pop('last_run_age_s', None)
        return result, period if period.complete(report) else None

    def report(self, key):
        recent = self.store.recent
        if key not in recent:
            return None
        result, period = self.entry(key)
        if result is None:
            return None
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
        history.attach(result, periods, self.now)
        for part in (result['history'], result['queue']):
            part.pop('oldest_age_s', None)
            part.pop('newest_age_s', None)
        return digest.codes(result)


def read(service, call, ids):
    from .private_find_api import _simultaneous

    if call.principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    for permission in ('jobs.read', 'read.results', 'read.results.detail'):
        apiv1.require_permission(call.principal, permission, service.clock())
    if not 1 <= len(ids) <= apiv1.DIGEST_LIMIT:
        raise apiv1.field_error('ids', 'invalid digest batch size')
    collections = _scope_values(call.principal, 'collections')
    pools = _scope_values(call.principal, 'pools')

    def scan(request, previous):
        deadline = time.monotonic() + (request.deadline_s or 15)
        # Never deliver the old membership if a writer revoked access
        # during the scan. Retry once with a fresh transaction and time.
        for _ in range(2):
            version = service._progress_version.sample(service.db_path)
            with service._job_reader(stream=True) as reader:
                if reader is None:
                    return {}, None
                store = _ScopedStore(reader._conn, collections, pools)
                if not any(key in store.recent for key in ids):
                    return {}, None
                now = service.clock()
                snapshot = _Snapshot(service, store, now, deadline)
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
                    or not now <= service.clock() < snapshot.until):
                continue
            shared = None
            if version is not None and store.shareable:
                shared = version, snapshot.rules.digest, now, snapshot.until, visible
            return visible, shared
        raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)

    rows = _simultaneous(service, call, ids, scan)
    if call.operation == 'jobs.get':
        if not rows:
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        return dict(id=ids[0], digest=rows[ids[0]]['digest'])
    return progress_summary(ids, rows)
