"""Job readers, progress polling, mutations and system events for WorkbenchService."""
from __future__ import annotations

import dataclasses
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from . import job_reads as api_job_reads, v1 as apiv1
from .collections import _close
from .job_reads import _job_dict
from .service import SCOPE_KINDS, _scope_values
from proxy_workbench.base.i18n import tr


def _job_visible(job, collections, pools):
    """Keep single-job reads and actions aligned with progress and list scope_sql."""
    if job is None or (collections is not None and job.collection_id not in collections):
        return False
    if pools is None:
        return True
    pool = job.scope.filters.get('pool_id')
    if pool is None:
        return not job.kind.startswith('pool_')
    return isinstance(pool, str) and pool in pools


class JobOperationsMixin:
    """Manage database readers, job visibility and control on the shared service."""

    def _job_store(self):
        """A job store on a writable connection: a job is a durable record.

        Reading the published snapshot stays on the read-only path; recording
        work never does, otherwise "the API never writes" would be true and the
        job would vanish with the process.
        """
        from proxy_workbench.proxies.jobs import store as jobs_module
        try:
            conn = self.writable_connection()
        except apiv1.ApiError:
            return None, None
        try:
            jobs_module.install_schema(conn)
            return jobs_module.JobStore(conn), conn
        except (sqlite3.Error, jobs_module.JobError):
            _close(conn)
            return None, None

    def _take_stream_reader(self):
        # Only the HTTP server owns an idle reader. Each request thread
        # borrows it exclusively, with no lock held during SQLite work.
        with self._lock:
            idle, self._idle_stream_reader = self._idle_stream_reader, None
        try:
            info = self.db_path.stat()
        except OSError:
            info = None
        if idle is not None:
            previous, conn = idle
            if info is not None and os.path.samestat(previous, info):
                return info, conn
            _close(conn)
        return info, self.connection(check_same_thread=False)

    def _close_stream_reader(self):
        with self._lock:
            self._reuse_stream_reader = False
            idle, self._idle_stream_reader = self._idle_stream_reader, None
        if idle is not None:
            _close(idle[1])

    @contextmanager
    def _job_reader(self, *, stream=False):
        """One committed snapshot per poll, without a write lock or migration."""
        from proxy_workbench.proxies.jobs import store as jobs_module
        if stream and self._reuse_stream_reader:
            info, conn = self._take_stream_reader()
        else:
            info, conn = None, self.connection()
        try:
            if conn is None:
                if self.db_path.is_file():
                    raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
                yield None
                return
            conn.execute('BEGIN')
            exists = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='job'").fetchone()
            if info is not None:
                # The path could have been replaced between checkout and
                # SQLite pinning the snapshot, including on the first open.
                try:
                    current = os.path.samestat(info, self.db_path.stat())
                except OSError:
                    current = False
                if not current:
                    raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503)
            yield jobs_module.JobStore(conn) if exists else None
            if info is not None:
                # End the snapshot before handing the connection to another
                # stream or yielding frames. Never retain a JobStore or rows.
                conn.rollback()
                with self._lock:
                    if self._reuse_stream_reader and self._idle_stream_reader is None:
                        self._idle_stream_reader = info, conn
                        conn = None
        except sqlite3.Error as exc:
            raise apiv1.ApiError('E_STATE_SNAPSHOT_STATIC', status=503, message=type(exc).__name__) from None
        finally:
            _close(conn)

    def _read_job(self, store, call, job_id):
        from proxy_workbench.proxies.jobs import store as jobs_module
        try:
            job = store.job(job_id) if store is not None else None
        except (jobs_module.JobNotFound, jobs_module.Validation):
            job = None
        if not _job_visible(job, _scope_values(call.principal, 'collections'), _scope_values(call.principal, 'pools')):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404, details={'id': job_id})
        return job

    def progress_stamp(self):
        """Cheap wake hint only. No transaction stays open between polls."""
        stamps = []
        for suffix in ('', '-wal', '-journal'):
            try:
                info = Path(str(self.db_path) + suffix).stat()
            except FileNotFoundError:
                stamps.append(None)
            except OSError:
                return None
            else:
                stamps.append((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))
        return tuple(stamps)

    def _progress_read(self, call, read):
        if type(call) is apiv1._ProgressCall:
            # Always sample *before* opening the read snapshot. If another
            # commit races the read, its next poll will have a new version.
            version = self._progress_version.sample(self.db_path)
            if version is not None:
                return apiv1.ProgressRead(version, lambda: read(version))
        return read(None)

    def _op_jobs_progress(self, call):
        """A single read transaction for a dashboard's explicit job selection."""
        apiv1.require_permission(call.principal, 'jobs.read', self.clock())
        ids = apiv1.progress_ids(call.query.get('ids'))
        if call.query.get('digest'):
            from . import job_digest as api_job_digest
            return api_job_digest.read(self, call, ids)
        if call.query.get('recovery'):
            # Recovery can change with time or local policy alone. Never
            # validate or share these rows using the SQLite commit version.
            return self._progress_snapshot(call, ids, None)
        if call.query.get('matches'):
            return api_job_reads.progress_matches(self, call, ids, _scope_values(call.principal, 'collections'),
                                                  _scope_values(call.principal, 'pools'))
        return self._progress_read(call, lambda version: self._progress_snapshot(call, ids, version))

    def _progress_snapshot(self, call, ids, version):
        eta = call.query.get('eta', False)
        collections = _scope_values(call.principal, 'collections')
        pools = _scope_values(call.principal, 'pools')

        def read():
            with self._job_reader(stream=True) as store:
                if store is None:
                    return {}
                visible = store.progress_many(ids, collection_ids=collections, pool_ids=pools)
                if eta:
                    store.eta_progress(visible)
                else:
                    store.staged_progress(visible)
                    if call.query.get('recovery'):
                        api_job_reads.add_recovery(self, call, store, visible)
                return visible

        visible = self._progress_version.queues(version, ids, collections, pools, read, eta=eta)
        return api_job_reads.progress_summary(ids, visible)

    def _op_jobs_list(self, call):
        limit = min(int(call.query.get('limit') or 50), 500)
        offset = self._offset(call)
        with self._job_reader() as store:
            allowed = _scope_values(call.principal, 'collections')
            scoped = sorted(allowed) if allowed is not None else None
            pools = _scope_values(call.principal, 'pools')
            scope = {'collection_ids': scoped}
            if pools is not None:
                scope['pool_ids'] = sorted(pools)
            if store is None:
                items, total = [], 0
            else:
                # Apply both restrictions before pagination. A short nonempty
                # final page already gives the exact size on this snapshot.
                if call.query.get('compact') is True:
                    items = store.job_summaries(**scope, limit=limit, offset=offset)
                else:
                    items = [_job_dict(job) for job in store.jobs(**scope, limit=limit, offset=offset)]
                total = (offset + len(items) if len(items) < limit and (items or not offset)
                         else store.count_jobs(**scope))
        items = self._guard_objects(items, call, 'id', 'jobs')
        return {'items': items, 'stream_id': 'jobs', 'total': total,
                'cursor_seq': offset + len(items) if items else None,
                'next_seq': offset + len(items) + 1 if offset + len(items) < total else None}

    _reused_sources = staticmethod(api_job_reads._reused_sources)

    def _op_jobs_get(self, call):
        if call.query.get('digest'):
            from . import job_digest as api_job_digest
            return api_job_digest.read(self, call, [call.params['id']])
        return self._progress_read(call, lambda version: api_job_reads.detail(self, call, version))

    def _op_jobs_results(self, call):
        return api_job_reads.results(self, call)

    def _op_jobs_events(self, call):
        return api_job_reads.events(self, call)

    def _record_job(self, workbench, kind, collection_id, items):
        """The job an asynchronous operation reports under.

        The work itself already happened; the job exists so the caller can ask
        after it with the same cursor schema as every other stream, and so a
        repeated idempotency key returns the same id.
        """
        from proxy_workbench.proxies.jobs import store as jobs_module
        scope = jobs_module.Scope(collection_id=collection_id,
                                 profile_id=self.published_profile_id(),
                                 profile_revision=1,
                                 profile_digest=self.published_profile_id())
        store = workbench.jobs()
        job = store.submit(kind, scope, (), idempotency_key=workbench.clock_ns())
        store.start(job.id)
        store.finish(job.id, state='succeeded', reason_code=jobs_module.CODE_OK)
        return job.id

    def _job_store_of(self, workbench, call, *, background=False):
        """Apply both collection and pool restrictions before changing a job."""
        from proxy_workbench.proxies.jobs import store as jobs_module
        store = jobs_module.JobStore(workbench.conn, clock=self.clock)
        if any(_scope_values(call.principal, kind) is not None for kind in SCOPE_KINDS):
            job = self._read_job(store, call, call.params.get('id'))
        elif background:
            job = store.job(call.params.get('id'))
        if not background:
            return store
        if job.scope.filters.get('local_inputs'):
            from proxy_workbench.proxies.jobs import run_inputs
            run_inputs.require_owner(job, call, self.clock())
        if 'region' in job.scope.filters and job.scope.filters.get('find_request'):
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                 action='Use resume-plan for an interrupted signed search or review a new plan.')
        if job.cli_owned:
            raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                 action=tr('Для продолжения повторите исходную команду run в терминале.',
                                           'To resume, repeat the original run command in the terminal.'))
        return store

    def _op_jobs_batch(self, call):
        """One explicit action. Never include a related job or retry a refusal."""
        from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs

        apiv1.require_permission(call.principal, 'jobs.control', self.clock())
        key = call.idempotency_key
        if not isinstance(key, str) or not key.strip() or len(key) > 128:
            raise apiv1.field_error('Idempotency-Key', 'expected a nonempty key of at most 128 characters')
        body = apiv1.validate_job_batch(call.body)
        action, ids = body['action'], body['job_ids']
        desktop = isinstance(call, apiv1.DesktopBatchCall)
        namespace = 'desktop.jobs.batch' if desktop else 'jobs.batch'
        identity = apiv1.digest_of((namespace, call.principal.key_id, key))
        digest = apiv1.digest_of((action, ids, call.snapshots) if desktop else (action, ids))
        collections = _scope_values(call.principal, 'collections')
        pools = _scope_values(call.principal, 'pools')

        def visible(store, job_id):
            try:
                job = store.job(job_id)
            except jobs.JobNotFound:
                return None
            return job if _job_visible(job, collections, pools) else None

        def apply(store, job):
            if action == 'resume' and job.scope.filters.get('local_inputs'):
                from proxy_workbench.proxies.jobs import run_inputs
                try:
                    run_inputs.require_owner(job, call, self.clock())
                except apiv1.ApiError:
                    return 'owner'
            if action == 'resume' and 'region' in job.scope.filters and job.scope.filters.get('find_request'):
                return 'owner'
            if job.cli_owned or job.scope.filters.get('interactive_recheck'):
                return 'owner'
            if job.state == 'running':
                beat = store.checkpoint(job.id, 'heartbeat') or {}
                if beat.get('state', {}).get('runner') != 'durable':
                    return 'owner'
            # Compare inside the same write transaction as the transition.
            # A replay above this layer must instead recover its first receipt.
            if desktop and not call.current(store, job):
                return 'stale'
            try:
                if action == 'pause':
                    updated = store.pause(job.id, reason_code='paused_by_user')
                elif action == 'resume':
                    updated = store.resume(job.id)
                else:
                    updated = store.cancel(job.id, reason_code='cancelled_by_user')
            except jobs.StateConflict:
                return 'conflict'
            if updated.state == job.state:
                return 'unchanged'
            if action == 'resume':
                wake.append(updated)
            return 'changed'

        wake = []

        def execute(workbench):
            store = jobs.JobStore(workbench.conn, clock=self.clock)
            # A job can already be in the requested state. Its own journal
            # then has no transition to replay. Record even those no-ops,
            # and the refusals, in the same transaction as the transitions.
            with store._write() as conn:
                conn.execute('CREATE TABLE IF NOT EXISTS api_job_batch_receipt('
                             'identity TEXT PRIMARY KEY, digest TEXT NOT NULL, outcomes TEXT NOT NULL) WITHOUT ROWID')
                receipt = conn.execute('SELECT digest, outcomes FROM api_job_batch_receipt WHERE identity=?',
                                       (identity,)).fetchone()
                if receipt is not None and receipt[0] != digest:
                    raise apiv1.ApiError('E_CONFLICT_IDEMPOTENCY', status=409)
                saved = json.loads(receipt[1]) if receipt is not None else None
                outcomes = []
                for index, job_id in enumerate(ids):
                    job = visible(store, job_id)
                    if job is None:
                        outcomes.append('missing')
                    elif receipt is not None:
                        outcomes.append(saved[index])
                    else:
                        outcomes.append(apply(store, job))
                if receipt is None:
                    conn.execute('INSERT INTO api_job_batch_receipt(identity,digest,outcomes) VALUES (?,?,?)',
                                 (identity, digest, json.dumps(outcomes)))
            if wake:
                jobrunner.notify_queued(self.db_path, wake[0])
            target = {'pause': 'paused', 'resume': 'queued', 'cancel': 'cancelled'}[action]
            failures = {'missing': (404, 'E_STATE_NOT_FOUND'), 'owner': (409, 'E_CONFLICT_REVISION'),
                        'stale': (409, 'E_STALE_SELECTION'),
                        'conflict': (409, 'E_STATE_JOB_TRANSITION')}
            items = []
            for job_id, outcome in zip(ids, outcomes):
                if outcome in ('changed', 'unchanged'):
                    items.append(dict(job_id=job_id, status=200, state=target, changed=outcome == 'changed'))
                else:
                    status, code = failures[outcome]
                    items.append(dict(job_id=job_id, status=status, code=code))
            return dict(action=action, items=items)

        return self._with_workbench(execute)

    def _op_jobs_pause(self, call):
        return self._with_workbench(lambda workbench: _job_dict(
            self._job_store_of(workbench, call).pause(call.params.get('id'), reason_code='paused_by_user',
                                                       idempotency_key=call.idempotency_key)))

    def _op_jobs_outage_retry_plan(self, call):
        from . import outage_retry as api_outage_retry
        return api_outage_retry.preview(self, call)

    def _op_jobs_outage_retry(self, call):
        from . import outage_retry as api_outage_retry
        return api_outage_retry.confirm(self, call)

    def _op_jobs_resume_plan(self, call):
        from proxy_workbench.proxies.own.search import resume as private_find_resume
        return private_find_resume.preview(self, call)

    def _op_jobs_resume_region(self, call):
        from proxy_workbench.proxies.own.search import resume as private_find_resume
        return self._with_workbench(lambda workbench: private_find_resume.confirm(self, workbench, call))

    def _op_jobs_resume(self, call):
        return self._with_workbench(lambda workbench: self._queued_job_dict(
            self._job_store_of(workbench, call, background=True).resume(
                call.params.get('id'), idempotency_key=call.idempotency_key)))

    def _queued_job_dict(self, job):
        from proxy_workbench.proxies.jobs import runner as jobrunner
        jobrunner.notify_queued(self.db_path, job)
        return _job_dict(job)

    def _op_jobs_cancel(self, call):
        """Cancel is idempotent and never erases what was already measured."""
        return self._with_workbench(lambda workbench: _job_dict(
            self._job_store_of(workbench, call).cancel(call.params.get('id'), reason_code='cancelled_by_user',
                                              idempotency_key=call.idempotency_key)))

    def _op_jobs_retry(self, call):
        """Create a new queue from the original job's remaining eligible items."""
        def action(workbench):
            store = self._job_store_of(workbench, call, background=True)
            job_id = str(call.params.get('id'))
            from proxy_workbench.proxies.jobs.store import RetryDeferred
            if 'outage_parent' in store.job(job_id).scope.filters:
                # The ordinary retry would give a one-off service retry fresh budgets.
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409,
                                     action='Review the service retry result in Jobs.')
            try:
                retried, excluded = store.retry_in_collection(job_id, idempotency_key=call.idempotency_key)
            except RetryDeferred as exc:
                details = {'next_attempt_at': exc.next_attempt_at}
                if exc.target_status is not None:
                    details['target_status'] = exc.target_status
                raise apiv1.ApiError(
                    'E_CONFLICT_REVISION', status=409, retry_after=exc.retry_after, details=details,
                    message=tr('Срок ожидания ответа сервиса ещё не истёк.',
                               'The service retry window has not opened yet.'),
                    action=tr('Повторите запрос после указанного срока.',
                              'Retry after the indicated delay.')) from None
            if retried is None:
                raise apiv1.ApiError(
                    'E_CONFLICT_REVISION', status=409,
                    details={'job_id': job_id, 'blocked': excluded, 'blocked_only': True},
                    action=tr('Все оставшиеся адреса заблокированы или удалены из коллекции. '
                              'Проверьте состав коллекции перед новой проверкой.',
                              'All remaining items are blocked or no longer in the collection. '
                              'Review the collection before starting a new check.'))
            answer = self._queued_job_dict(retried)
            answer['job_id'] = answer['id']
            if excluded:
                answer['excluded_blocked'] = excluded
            return answer
        return self._with_workbench(action)

    def _op_events_system(self, call):
        """The system stream, read the same way as a job stream."""
        """Every job's events in one stream, numbered by the order they were written.

        The old handler read ``int(cursor)`` of an opaque base64 cursor (a 500
        on every resume) and merged per-job ``seq`` values, which repeat from
        one job to the next, so the stream broke on the second job.  The system
        stream's ``seq`` is now the row order of ``job_event``, which is global
        and increasing, and an event of a collection the key cannot see is not
        in it.
        """
        stream = str(call.query.get('stream') or 'system')
        if stream.startswith('job:'):
            return self._op_jobs_events(dataclasses.replace(
                call, params={**dict(call.params or {}), 'id': stream[4:]}))
        if stream != 'system':
            raise apiv1.field_error('stream', tr('system или job:<id>', 'system or job:<id>'))
        after = int(call.query.get('cursor_seq') or 0)
        limit = min(int(call.query.get('limit') or 200), 1000)
        from proxy_workbench.proxies.jobs.store import scope_sql
        conditions, bindings = scope_sql(_scope_values(call.principal, 'collections'),
                                         _scope_values(call.principal, 'pools'))
        conn = self.connection()
        items = []
        try:
            sql = ('SELECT e.rowid AS rid, e.job_id, e.seq, e.at, e.type, e.code, '
                   'e.data_json, j.collection_id FROM job_event e '
                   'LEFT JOIN job j ON j.id = e.job_id WHERE e.rowid > ?')
            params = [after, *bindings]
            if conditions:
                sql += ' AND ' + ' AND '.join(conditions)
            sql += ' ORDER BY e.rowid LIMIT ?'
            params.append(limit)
            rows = conn.execute(sql, params).fetchall() if conn is not None else []
        except sqlite3.Error:
            rows = []
        finally:
            _close(conn)
        for row in rows:
            try:
                data = json.loads(row['data_json'] or '{}')
            except (TypeError, ValueError):
                data = {}
            # The system stream reads the event table directly, without
            # passing through JobEvent.to_json().
            if not isinstance(data, dict):
                data = {}
            data.pop('idempotency_key', None)
            items.append({'seq': int(row['rid']), 'at': row['at'], 'type': row['type'],
                          'job_id': row['job_id'], 'item_id': data.get('item_id'),
                          'code': row['code'], 'data': dict(data, job_seq=row['seq'])})
            if len(items) >= limit:
                break
        return {'items': items, 'stream_id': 'system', 'next_seq': None,
                'last_seq': items[-1]['seq'] if items else after}
