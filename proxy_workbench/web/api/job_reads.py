"""Read job progress, result history and events for the local /v1 API.

WorkbenchService owns the scoped job lookup and the read transaction. A
detail response uses one snapshot. Streaming results open a new snapshot
for each batch and release it before yielding any events to the caller.
"""
from __future__ import annotations

from dataclasses import replace
from concurrent.futures import Future
import json
import os
import sqlite3
import threading
import time
import weakref

from . import v1 as apiv1


# Only public scan outcomes may leave an execution checkpoint. A worker
# can also store internal failure details and transport diagnostics there.
_CHECK_STOP_REASONS = (
    'E_LIMIT_BUDGET', 'E_LIMIT_BODY', 'DEADLINE_EXCEEDED', 'budget_exhausted', 'deadline_exceeded',
    'E_DATA_WRITE', 'E_STATE_NO_OBSERVATION', 'stopped', 'recheck_passing', 'LOCAL_NETWORK_UNAVAILABLE',
)
_SEARCH_STOP_REASONS = (
    'complete', 'want_reached', 'want_short_endpoint', 'want_short_ip', 'want_short_exit',
    'want_unreachable_endpoint', 'want_unreachable_ip', 'want_unreachable_exit',
)


class ProgressVersion:
    """Observe commits without sharing a request's transaction across threads."""

    def __init__(self):
        self._lock = threading.Lock()
        self._conn = None
        self._closed = False
        self._pending_reads = {}
        self._counts = {}
        self._result_gaps = {}
        self._intersection_inputs = {}
        self._digest_batch = None
        self._version = None

    def intersection_inputs(self, path, version):
        """Copy only verified (job ID, input digest) pairs from the pinned commit."""
        # Progress has already pinned this request's SQLite snapshot. A
        # commit between the initial sample and BEGIN rules out reuse.
        if version is not None and self.sample(path) == version:
            with self._lock:
                if self._version == version:
                    return self._intersection_inputs.copy()
        return {}

    def remember_intersection(self, version, inputs):
        with self._lock:
            if version is not None and self._version == version:
                self._intersection_inputs = inputs.copy()

    def digest_batch(self, version, reader):
        """Candidates only. Each job needs fresh authorization and a content match."""
        with self._lock:
            batch = self._digest_batch
            if self._version == version and batch is not None and batch[0] == reader:
                return batch[1].copy()
        return {}

    def remember_digests(self, version, reader, entries):
        # A writer can change just one queue. Across commits keep only the
        # last batch of compact, individually fingerprinted measurements.
        with self._lock:
            if self._version == version and version is not None:
                self._digest_batch = reader, entries.copy()

    def queue_progress(self, path, version, store, job):
        """Reuse only queue counters for an already authorized job."""
        from proxy_workbench.proxies.jobs.store import ITEM_STATES

        # The first sample precedes BEGIN. Check again after the job read
        # pinned the snapshot so a racing commit cannot mix old counts
        # with a newer checkpoint, even when last_seq did not change.
        if version is None or self.sample(path) != version:
            return store.queue_progress(job)
        with self._lock:
            saved = self._counts.get(job.id) if self._version == version else None
        if saved is not None:
            return dict(saved, by_state=saved['by_state'].copy())

        progress = store.queue_progress(job)
        # Keep a bounded set of small counters, never arbitrary state
        # names from a legacy database or the rendered job response.
        with self._lock:
            if self._version == version and len(progress['by_state']) == len(ITEM_STATES):
                if len(self._counts) >= 32 and job.id not in self._counts:
                    self._counts.pop(next(iter(self._counts)))
                self._counts[job.id] = dict(progress, by_state=progress['by_state'].copy())
        return progress

    def queues(self, version, ids, collections, pools, read, *, eta=False):
        """Share only an in-flight database read, never the rendered response."""
        if version is None:
            return read()
        # The query returns a mapping, so the order of the requested IDs
        # only matters when building each caller's response and validator.
        key = ('progress', version, frozenset(ids),
               None if collections is None else frozenset(collections),
               None if pools is None else frozenset(pools), eta)
        # A smaller selection can also use an active count covering it.
        # Filter before summarizing so peer-only jobs never affect totals.
        with self._lock:
            peer = next((future for candidate, future in self._pending_reads.items()
                         if candidate[:2] == key[:2] and candidate[3:] == key[3:]
                         and key[2] < candidate[2]), None)
        if peer is not None:
            visible = peer.result()
            if visible is not None:
                return {job: visible[job] for job in ids if job in visible}
        return self._shared_read(key, read)

    def result_window(self, path, version, store, job, after, size, *, full_batch=False):
        """Remember only the index positions of sparse windows in one commit."""
        key = job.id, after
        start = after
        if version is not None:
            with self._lock:
                saved = self._result_gaps.get(key) if self._version == version else None
            # Membership can change without a new job event. Bracket the
            # snapshot with samples before skipping *any* part of a scan.
            if saved is not None and self.sample(path) == version:
                positions, end = saved
                if positions and (size <= len(positions) or end is not None):
                    selected = positions[:size]
                    rows = store._result_rows(job, after, size, selected)
                    if len(rows) == len(selected):
                        return rows, None if len(rows) == size else end
                else:
                    # A larger page may extend beyond the saved positions.
                    # A known empty window can advance straight to its end.
                    start = positions[0] - 1 if positions else end

        # After 32 matches the small-queue probes are unlikely to help.
        # The unrestricted query still checks every row in the new snapshot.
        if full_batch:
            rows = store._result_rows(job, start, size)
        else:
            rows = store.result_events(job, after_seq=start, limit=size)
        end = None if len(rows) == size else store.last_seq(job.id)
        if version is not None:
            # Include gaps between rows and after the last row. Store up
            # to 32 sequence numbers, before any Python validation. Never
            # retain observations, addresses or the caller's response.
            stop = rows[-1][0] if end is None else end
            if stop - after >= 128 and self.sample(path) == version:
                with self._lock:
                    if self._version == version:
                        if len(self._result_gaps) >= 32 and key not in self._result_gaps:
                            self._result_gaps.pop(next(iter(self._result_gaps)))
                        self._result_gaps[key] = tuple(row[0] for row in rows), end
        return rows, end

    def result_hints(self, path, version, store, job, batch, history):
        """Join only a matching in-flight history scan, never the result rows."""
        # The job and live results have already been checked in this
        # snapshot. Within one commit each job sequence identifies one
        # verdict. Keep their order since hints are indexed by position.
        if version is None or self.sample(path) != version:
            return store.recheck_hints(job, history)
        key = ('history', version, job.id, tuple(event['seq'] for event in batch))
        return self._shared_read(key, lambda: store.recheck_hints(job, history))

    def _shared_read(self, key, read):
        with self._lock:
            pending = self._pending_reads.get(key)
            owner = pending is None
            if owner:
                self._pending_reads[key] = pending = Future()
        if not owner:
            rows = pending.result()
            # A failed reader cannot supply a snapshot. Use the normal
            # read path so each caller observes its own error or recovery.
            return rows if rows is not None else read()

        rows = None
        try:
            rows = read()
            return rows
        finally:
            with self._lock:
                del self._pending_reads[key]
            pending.set_result(rows)

    def _reset(self):
        self._counts.clear()
        self._result_gaps.clear()
        self._intersection_inputs.clear()
        self._digest_batch = None
        self._version = None
        if self._conn is not None:
            self._cleanup()
            self._conn = None

    def close(self):
        with self._lock:
            self._closed = True
            self._reset()

    def sample(self, path):
        # data_version is comparable only on the same connection. This
        # observer never writes, so even local jobs and key updates commit
        # on *other* connections. No read transaction survives the PRAGMA.
        with self._lock:
            if self._closed:
                return None
            try:
                info = path.stat()
                if self._conn is None or not os.path.samestat(self._file, info):
                    self._reset()
                    self._conn = sqlite3.connect(path.absolute().as_uri() + '?mode=ro', uri=True,
                                                 check_same_thread=False, timeout=0)
                    self._cleanup = weakref.finalize(self, self._conn.close)
                    self._file = info
                    self._epoch = object()
                row = self._conn.execute('PRAGMA data_version').fetchone()
                if not row or not os.path.samestat(info, path.stat()):
                    self._reset()
                    return None
                version = self._epoch, row[0]
                if self._version != version:
                    self._counts.clear()
                    self._result_gaps.clear()
                    self._intersection_inputs.clear()
                    self._version = version
                return version
            except (OSError, sqlite3.Error):
                # If freshness is uncertain use the ordinary snapshot path.
                self._reset()
                return None


def _job_dict(job):
    """A job as JSON.  ``jobs`` exposes ``to_json()``; nothing else may guess."""
    return job.to_json() if hasattr(job, 'to_json') else dict(job)


def _event_dict(event):
    return event.to_json() if hasattr(event, 'to_json') else dict(event)


def apiv1_stream(job_id):
    return f'job:{job_id}'


def _reused_sources(answer, checkpoint):
    # The saved fingerprints and input URLs are private. The count is
    # part of sources_done, never an additional request or a queue item.
    reused = checkpoint.get('sources_reused')
    done, total = checkpoint.get('sources_done'), checkpoint.get('sources_total')
    if all(type(n) is int for n in (reused, done, total)) and 0 < reused <= done <= total:
        answer['sources_reused'] = reused


def progress_summary(ids, visible):
    totals = dict(total=0, finished=0, unfinished=0)
    items = []
    for job_id in ids:
        row = visible.get(job_id)
        if row is None:
            items.append(dict(id=job_id, status=404, code='E_STATE_NOT_FOUND'))
            continue
        for name in totals:
            totals[name] += row['progress'][name]
        items.append(dict(row, status=200))
    return dict(requested=len(ids), visible=len(visible), totals=totals, items=items)


class _RecoverySnapshot:
    """Scratch space owned by one scoped batch and its read transaction."""

    def __init__(self, visible):
        self.visible = visible
        self.profile = None
        self.delays = {}

    def remember_delay(self, job_id, execution):
        # A later job can postpone many earlier ones, even outside the
        # requested collection. Never retain its checkpoint or render its
        # delay. Each job still applies the time filter and the 100-row cap.
        end = execution.get('next_attempt_at')
        if end is None or type(end) in (int, float):
            self.delays[job_id] = end
        return end


def add_recovery(service, call, store, visible):
    """Read only scoped jobs inside the batch transaction, at one common time."""
    from proxy_workbench.proxies.health import outage_retry

    deadline = time.monotonic() + call.deadline_s if call.deadline_s else None
    snapshot = _RecoverySnapshot(visible)
    at = time.time()
    for key, row in visible.items():
        job = service._read_job(store, call, key)
        row['recovery'] = outage_retry.recovery_summary(service, store, job, at=at, snapshot=snapshot)
        if job.state == 'paused' and (reason := store.pause_reason(job)):
            row['pause_reason'] = reason
        if deadline is not None and time.monotonic() >= deadline:
            raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)


def progress_matches(service, call, ids, collections, pools):
    """One scoped database snapshot for progress and the selected private results."""
    from proxy_workbench.proxies.own.search import api as private_find_api

    if call.principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    for permission in ('jobs.read', 'read.results', 'read.results.detail'):
        apiv1.require_permission(call.principal, permission, service.clock())
    def read(request, previous=None):
        return _progress_matches(service, request, ids, collections, pools, previous)

    # Conditional requests have their own wake-up and lifetime bounds. Only
    # coalesce initial scans, under the same key, grants and exact ID order.
    if type(call) is apiv1._MatchCall and not call.offered:
        page = private_find_api._parallel_read(service, call, read)
    else:
        page = read(call)
    if type(page) is apiv1.MatchRead and page.not_modified:
        return page
    if 'until_unique' in call.query or 'intersection_want' in call.query:
        return _group_page(page, call.query)
    return page


def _group_page(page, query):
    from proxy_workbench.proxies.results.match_union import common_matches

    # An in-flight peer may still need the original per-job selections to
    # validate its own snapshot. Project onto new progress rows for the wire.
    progress = [row.copy() for row in page['items']]
    selections = [dict(row.pop('matches'), job_id=row['id']) for row in progress]
    if 'intersection_want' in query:
        name = 'intersection'
        group = common_matches(selections, query['intersection_want'], query.get('sort'))
    else:
        name = 'union'
        group = _union(selections, query)
    if query.get('stable_only'):
        group['stable_only'] = True
        cutoffs = [entry['history_until'] for entry in selections if 'history_until' in entry]
        if cutoffs:
            group['history_until'] = min(cutoffs)
    result = dict(page, items=progress)
    result[name] = group
    return apiv1.MatchRead(result, page.tag) if type(page) is apiv1.MatchRead else result


def _union(selections, query):
    from proxy_workbench.proxies.results.match_union import unique_matches

    target = query['until_unique']
    minimum = query.get('min_per_job', 0)
    caps = [item['found'] + item['missing'] for item in selections]
    if sum(caps) < target:
        raise apiv1.field_error('until_unique', 'exceeds the combined job limits')
    if min(caps) < minimum:
        raise apiv1.field_error('min_per_job', 'exceeds an individual job limit')
    # Count only the admitted, capped lists after the final expiry pass.
    # A full count can still hide a quota conflict between overlapping jobs.
    addresses = set()
    for item in selections:
        addresses.update(row['proxy'] for row in item['items'])
        if len(addresses) >= target:
            break
    found = min(target, len(addresses))
    union = None
    if found == target and all(item['found'] >= minimum for item in selections):
        union = unique_matches(selections, target, query.get('sort'), minimum)
    if union is None:
        union = dict(type='matches.union', ready=False, as_of=selections[0]['as_of'],
                     found=found, missing=target - found, reused=0, items=[])
    else:
        union['ready'] = True
    return union


def _check_intersection_input(conn, queue, cap, check_deadline):
    """Verify ordinary public inputs in one ordered read of the pinned snapshot."""
    from itertools import repeat
    from proxy_workbench.base.storage import db
    from proxy_workbench.proxies.own.search import advance

    # A normal queue repeats the endpoint ID and two constants on every
    # row. Project one ID only if all three other fields agree. A NULL
    # sentinel keeps even a single exceptional row from being skipped.
    rows = conn.execute("""SELECT CASE WHEN item_id IS endpoint_id COLLATE BINARY
                                 AND access_id IS ? COLLATE BINARY
                                 AND access_revision IS 1 AND typeof(access_revision)='integer'
                                 THEN item_id END
                           FROM job_item WHERE job_id=? ORDER BY rowid LIMIT ?""",
                        (db.PUBLIC_ACCESS_ID, queue.id, cap + 1))
    rows.row_factory = None
    ids = []
    for key, in rows:
        # Keep at most cap + 1 ordinary queue IDs, even on corrupt input.
        if type(key) is not str or len(key) > 256:
            rows.close()
            break
        ids.append(key)
    else:
        # Keep the writer's exact digest, including order and JSON escapes.
        advance._check_input(conn, queue, cap, zip(ids, ids, repeat(db.PUBLIC_ACCESS_ID), repeat(1)))
        check_deadline()
        return

    # An item can legitimately have its own ID. Preserve the general
    # digest check and error ordering for those and malformed queues.
    advance._check_input(conn, queue, cap)
    check_deadline()
    if conn.execute("""SELECT 1 FROM job_item WHERE job_id=?
                       AND (access_id IS NOT ? OR access_revision IS NOT 1) LIMIT 1""",
                    (queue.id, db.PUBLIC_ACCESS_ID)).fetchone():
        raise advance.conflict()


def _intersection_jobs(service, store, call, ids, check_deadline, version):
    """Validate all frozen inputs, including any earlier approved queues."""
    from proxy_workbench.proxies.jobs import store as jobs
    from proxy_workbench.proxies.own.search import advance

    members = {key: service._read_job(store, call, key) for key in ids}
    if len({job.collection_id for job in members.values()}) != 1:
        raise apiv1.field_error('ids', 'intersection requires one private collection')
    inputs = service._progress_version.intersection_inputs(service.db_path, version) if version is not None else {}
    for job in members.values():
        flags = job.scope.filters
        if job.kind not in ('run', 'recheck') or not flags.get('find_request') or flags.get('no_sources') is not True:
            raise apiv1.field_error('matches', 'requires a private_find job')
        marker = advance._marker(store, job.id)
        history = 'previous' in marker
        queues = advance._chain(store, job, marker) if history else (job,)
        try:
            for queue in queues:
                cap = advance._input_cap(queue, call.principal)
                key = queue.id, queue.input_digest
                if key in inputs:
                    check_deadline()
                    continue
                _check_intersection_input(store._conn, queue, cap, check_deadline)
                # Bound even long chains. Store only after both the ordered
                # digest and the public access check pass for this queue.
                if len(inputs) >= 64:
                    inputs.pop(next(iter(inputs)))
                inputs[key] = None
        except (jobs.JobNotFound, jobs.Validation, TypeError, ValueError):
            raise advance.conflict() from None
        want = marker.get('want') if history else flags.get('want')
        if type(want) is not int or not 1 <= want <= apiv1.MATCH_TOTAL_LIMIT:
            raise advance.conflict()
        if want < call.query['intersection_want']:
            raise apiv1.field_error('intersection_want', 'exceeds an individual job limit')
    if version is not None:
        service._progress_version.remember_intersection(version, inputs)
    return members, inputs


def _progress_matches(service, call, ids, collections, pools, previous):
    from proxy_workbench.proxies.sources import collection_find
    from proxy_workbench.proxies.own.search import api as private_find_api

    options = {key: call.query[key] for key in ('sort', 'max_latency_ms', 'min_valid_seconds', 'match_limit')
               if key in call.query}
    if call.query.get('stable_only'):
        options['stable_principal'] = call.principal
    if 'until_unique' in call.query:
        options.setdefault('match_limit', call.query['until_unique'])
    minimum = options.get('min_valid_seconds', 0)
    batch = private_find_api._MatchPoll(service, call) if type(call) is apiv1._MatchCall else None
    deadline = time.monotonic() + call.deadline_s if call.deadline_s else None

    def check_deadline():
        if deadline is not None and time.monotonic() >= deadline:
            raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)

    with service._job_reader(stream=True) as store:
        visible = {} if store is None else store.progress_many(ids, collection_ids=collections, pool_ids=pools)
        intersect = 'intersection_want' in call.query
        if (intersect or 'until_unique' in call.query) and any(job_id not in visible for job_id in ids):
            raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404)
        if intersect:
            version = batch.version if batch is not None else None
            members, inputs = _intersection_jobs(service, store, call, ids, check_deadline, version)
            if call.query.get('stable_only'):
                options['verified_inputs'] = inputs
        result = progress_summary(ids, visible)
        if not visible:
            return result
        selected = []
        keys = []
        unchanged = []
        # Only jobs read inside this transaction can share admissions.
        # Never retain them with the service's opaque validator.
        admissions = {} if len(visible) > 1 else None
        total = 0
        for index, row in enumerate(result['items']):
            if row['status'] != 200:
                keys.append(None)
                continue
            check_deadline()
            job = members[row['id']] if intersect else service._read_job(store, call, row['id'])
            poll = None
            if batch is not None:
                request = replace(call, params={'id': job.id})
                poll = private_find_api._MatchPoll(service, request, batch=(batch.version, index))
                poll.admissions = admissions
            matches = private_find_api.matches(service, store, job, poll=poll, **options)
            keys.append(poll.key if poll is not None and poll.stable else None)
            if matches is None:
                unchanged.append((row, job, poll.recheck_at))
            else:
                total += matches['found']
                if total > 1000:
                    raise apiv1.field_error('match_limit', 'request at most 1000 matches across all jobs')
                row['matches'] = matches
            selected.append((row, job))

        if len(selected) == len(ids):
            # Stable across server restarts and new measurements. Bind only
            # the authorized jobs of this transaction, never a partial group.
            result['match_scope'] = apiv1.digest_of((
                service.data.resolve(), service.db_path.resolve(),
                [(job.id, job.kind, job.created_at, job.input_digest, job.scope.digest())
                 for _, job in selected]))

        # An early member may have reached its deadline while later queues
        # were checked. A partial tag hit is never a partial response.
        if len(unchanged) == len(selected):
            due = min(entry[2] for entry in unchanged)
            if time.monotonic() < due:
                if previous is None:
                    recheck = due if any(not job.terminal for _, job in selected) else 0
                    return apiv1.MatchRead(None, call.offered, recheck_at=recheck)
                # No HTTP validator was supplied by this reader. A successful
                # internal validation needs a complete 200, detached from
                # the first request, with this transaction's progress rows.
                copied = []
                for old in previous['items']:
                    sample = old['matches']
                    copied.append(dict(sample, items=[dict(item) for item in sample['items']]))
                at = service.clock()
                if all(sample['as_of'] <= at < sample.get('history_until', float('inf'))
                       and all(item['valid_until'] > at + minimum for item in sample['items']) for sample in copied):
                    for (row, _), sample in zip(selected, copied, strict=True):
                        sample['as_of'] = at
                        row['matches'] = sample
                    return apiv1.MatchRead(result, previous.tag)
        stable = batch is not None and all(keys) and not unchanged
        at = service.clock()
        for row, job in selected:
            check_deadline()
            saved = row.get('matches')
            if saved is not None:
                if saved['as_of'] > at:
                    raise apiv1.ApiError('E_CONFLICT_REVISION', status=409)
                if (at < saved.get('history_until', float('inf'))
                        and all(entry['valid_until'] > at + minimum for entry in saved['items'])):
                    continue
            stable = False
            row['matches'] = private_find_api.matches(service, store, job, **options)
        check_deadline()
        at = service.clock()
        history_until = until = float('inf')
        total = 0
        for row, _ in selected:
            saved = row['matches']
            if saved['as_of'] > at:
                raise apiv1.ApiError('E_CONFLICT_REVISION', status=409)
            history_until = min(history_until, saved.get('history_until', float('inf')))
            if at >= history_until:
                # A second crossing during refill cannot be repaired by
                # dropping an item. A previously excluded address may win.
                raise apiv1.ApiError('E_SERVICE_UNAVAILABLE', status=503)
            count = saved['found']
            collection_find._current(saved, at, min_valid_seconds=minimum)
            if saved['found'] < count:
                # Crossing the cutoff during the final pass can reveal an
                # unselected replacement. Never validate this short answer.
                stable = False
            total += saved['found']
            for item in saved['items']:
                until = min(until, item['valid_until'])
        if total > 1000:
            raise apiv1.field_error('match_limit', 'request at most 1000 matches across all jobs')
        if stable:
            if call.query.get('stable_only'):
                until = min(history_until, until - minimum)
            return batch.tagged(result, tuple(keys), at, until)
        return result


def detail(service, call, version=None):
    from proxy_workbench.proxies.own.search import api as private_find_api

    if not call.query.get('matches'):
        return _detail(service, call, version, None)
    if call.query.get('stable_only') and call.principal.kind != 'api_key':
        raise apiv1.ApiError('E_AUTH_PERMISSION', status=403)
    for permission in ('read.results', 'read.results.detail'):
        apiv1.require_permission(call.principal, permission, service.clock())
    if type(call) is not apiv1._MatchCall:
        return _detail(service, call, version, None)

    def read(request, previous=None):
        poll = private_find_api._MatchPoll(service, request)
        answer = _detail(service, request, poll.version, poll, previous)
        for permission in ('jobs.read', 'read.results', 'read.results.detail'):
            apiv1.require_permission(request.principal, permission, service.clock())
        return poll.response(answer, nested=True)

    # Even address order can scan the whole queue for reused or eligible
    # results. Join before opening a snapshot. Conditional requests already
    # have a cheap validation path and their own wait budget.
    if not call.offered:
        return private_find_api._parallel_read(service, call, read)
    return read(call)


def _detail(service, call, version, poll, previous=None):
    # HTTP progress polls can borrow the same idle reader as streams.
    # Each poll still starts and releases its own snapshot.
    with service._job_reader(stream=version is not None) as store:
        job = service._read_job(store, call, call.params.get('id'))
        answer = _job_dict(job)
        if call.query.get('recovery'):
            from proxy_workbench.proxies.health import outage_retry
            answer['recovery'] = outage_retry.recovery_summary(service, store, job)
        if call.query.get('matches'):
            from proxy_workbench.proxies.own.search import api as private_find_api
            answer['matches'] = private_find_api.matches(
                service, store, job, poll=poll, sort=call.query.get('sort'),
                max_latency_ms=call.query.get('max_latency_ms'),
                min_valid_seconds=call.query.get('min_valid_seconds', 0),
                stable_principal=call.principal if call.query.get('stable_only') else None)
            if answer['matches'] is None:
                if previous is None:
                    if job.terminal:
                        poll.recheck_at = 0
                    return None
                # Only an internal 304 can reach here. The snapshot, scope,
                # local rules and expiry all match. Share no mutable payload
                # and still build this reader's progress from its own snapshot.
                saved = previous['matches']
                answer['matches'] = dict(saved, as_of=poll.checked_at,
                                         items=[dict(row) for row in saved['items']])
        if call.query.get('eta') and job.kind != 'run':
            raise apiv1.field_error('eta', 'run only')
        progress = None
        if call.query.get('progress'):
            progress = service._progress_version.queue_progress(service.db_path, version, store, job)
        if progress is not None:
            answer['progress'] = progress
            if job.state == 'paused' and (reason := store.pause_reason(job)):
                answer['pause_reason'] = reason
        from proxy_workbench.proxies.jobs import store as jobs_module
        deferred = jobs_module.schedule_deferrals(job)
        if job.state == 'queued':
            answer.update(deferred)
        check = job.kind in ('check', 'recheck', 'quick_test', 'run') or bool(deferred)
        collecting = job.kind in ('collect', 'source')
        checkpoint = None
        if job.kind == 'run':
            from proxy_workbench.proxies.jobs import runner as jobrunner
            saved = (store.checkpoint(job.id, 'collection') or {}).get('state') or {}
            if job.scope.filters.get('no_sources'):
                answer['no_sources'] = True
            answer['phase'] = 'check' if saved.get('queue_ready') or answer.get('no_sources') else 'collect'
            answer['collect'] = jobrunner.collection_summary(saved)
            if progress is not None and job.scope.filters.get('local_inputs'):
                from proxy_workbench.proxies.jobs import run_inputs
                counters = run_inputs.progress(job.scope.filters['local_inputs'],
                                               job.scope.filters.get('staged_candidates'), saved)
                if counters:
                    answer['staged'] = counters
            service._reused_sources(answer, saved)
            if job.scope.filters.get('check_as_collected'):
                answer['check_as_collected'] = True
            if call.query.get('eta'):
                if not job.cli_owned:
                    checkpoint = store.checkpoint(job.id, 'execution') or {}
                answer['eta'] = store._run_eta_snapshot(
                    job, collection=saved, execution=(checkpoint or {}).get('state') or {}, progress=progress)
        tracked = check or collecting
        target = job.scope.filters.get('want') if tracked else None
        searching = type(target) is int and target > 0
        live = tracked and job.state == 'running' and progress is not None
        if live or job.state == 'partial' or (tracked and job.state in ('succeeded', 'paused', 'cancelled')):
            if checkpoint is None:
                checkpoint = store.checkpoint(job.id, 'execution') or {}
            execution = checkpoint.get('state') or {}
            if live:
                # The execution counters and the queue must come
                # from the same commit, including after a restart.
                seq = execution.get('queue_seq')
                if type(seq) is not int or seq != progress['last_seq']:
                    return answer
                stamp = checkpoint.get('at')
                if type(stamp) not in (int, float) or not 0 <= stamp < float('inf'):
                    return answer
                answer['sampled_at'] = stamp
                active = execution.get('active_requests')
                if type(active) is int and active >= 0:
                    answer['active_requests'] = active
            if deferred:
                answer.update(jobs_module.schedule_deferrals(job, execution))
            if tracked:
                # The checkpoint also contains internal details. Expose
                # only scoped counts, never feed URLs or global totals.
                fields = (('added', 'collection_before', 'collection_size', 'raw_rows', 'blocked',
                           'sources_total', 'sources_done') if collecting else
                          ('checked', 'pending', 'passed', 'unique_ips', 'local_denied', 'workers',
                           'rate', 'peak_inflight', 'peak_requests'))
                for field in ('requests', 'bytes', *fields):
                    if type(execution.get(field)) is int and execution[field] >= 0:
                        answer[field] = execution[field]
                if collecting:
                    service._reused_sources(answer, execution)
                minimum = execution.get('min_success')
                if check and type(minimum) in (int, float) and 0 <= minimum <= 1:
                    answer['min_success'] = minimum
                if check:
                    for field in ('time_to_first_pass_s', 'time_to_n_s'):
                        value = execution.get(field)
                        if type(value) in (int, float) and 0 <= value < float('inf'):
                            answer[field] = value
                            # In sequential runs the scan clock begins at
                            # handoff. The overlapping clock already counts
                            # the wait for source batches. Do not add it twice.
                            if job.kind == 'run' and not job.cli_owned:
                                offset = 0 if answer.get('check_as_collected') else saved.get('seconds')
                                if (type(offset) in (int, float) and 0 <= offset < float('inf')
                                        and value + offset < float('inf')):
                                    answer['run_' + field] = value + offset
                remaining = execution.get('budget_remaining')
                if isinstance(remaining, dict):
                    balance = {}
                    units = ('requests', 'bytes', 'seconds', 'items') if collecting else ('requests', 'bytes', 'seconds')
                    for field in units:
                        value = remaining.get(field)
                        if type(value) is int and value >= 0:
                            balance[field] = value
                        elif field == 'seconds' and type(value) is float and 0 <= value < float('inf'):
                            balance[field] = value
                    if balance:
                        answer['budget_remaining'] = balance
            # When a control action won, the previous segment's stop
            # reason and target details do not describe the job state.
            reason = execution.get('stop_reason') if job.state in ('partial', 'succeeded') else None
            if check and (job.state == 'partial' or searching) and reason in _CHECK_STOP_REASONS:
                answer['stop_reason'] = reason
            if collecting:
                if searching and 'collection_size' in answer:
                    answer.update(requested=target, goal_met=answer['collection_size'] >= target)
                if reason in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED', 'want_reached', 'want_short_endpoint'):
                    answer['stop_reason'] = reason
                return answer
            if searching and type(execution.get('found')) is int:
                answer.update(requested=target, count_what=job.scope.filters.get('count_what', 'endpoint'),
                              found=execution['found'], goal_met=execution['found'] >= target)
                if reason in _SEARCH_STOP_REASONS:
                    answer['stop_reason'] = reason
            if reason in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
                answer.update({name: execution.get(name) for name in
                               ('stop_reason', 'target_status', 'target_index', 'next_attempt_at')})
        return answer


def results(service, call):
    """Read a bounded SSE window. Do not retain a SQLite snapshot while waiting."""
    from proxy_workbench.base.storage import db
    from proxy_workbench.proxies.checks import engine as proxytool
    job_id = str(call.params['id'])
    for permission in ('jobs.read', 'read.results'):
        apiv1.require_permission(call.principal, permission, service.clock())
    with service._job_reader(stream=True) as store:
        job = service._read_job(store, call, job_id)
        previous_job = store._last_job
        if job.kind not in ('check', 'recheck', 'quick_test', 'run'):
            raise apiv1.field_error('id', 'expected a check job')
        # After a server restart no in-memory history can reject a bad
        # sequence. Validate it before sending the SSE headers.
        if 'cursor_seq' in call.query and not 0 < call.query['cursor_seq'] < 2**63:
            raise apiv1.field_error('cursor', 'expected a positive result sequence')

    def read():
        nonlocal previous_job
        after = int(call.query.get('cursor_seq', 0))
        remaining = min(int(call.query.get('limit') or 100), apiv1.MAX_PAGE_LIMIT)
        until = time.monotonic() + float(call.query.get('wait_s', 0))
        resume = 'cursor_seq' in call.query
        version = None
        if service._reuse_stream_reader and (resume or call.query.get('history')):
            # One sample precedes every batch. Check it again inside the
            # snapshot before using any shared positions or history.
            version = service._progress_version.sample(service.db_path)
        full_batch = False
        while remaining:
            # Bound payload materialization even for long sample histories.
            size = min(32, remaining)
            with service._job_reader(stream=True) as store:
                # Reuse the frozen input only within this subscription.
                # _read_job still checks access and JobStore compares every
                # column against a fresh row before reusing a decoded scope.
                if store is not None:
                    store._last_job = previous_job
                job = service._read_job(store, call, job_id)
                previous_job = store._last_job
                rows, end = service._progress_version.result_window(
                    service.db_path, version if resume else None, store, job, after, size, full_batch=full_batch)
                full_batch = len(rows) == 32
                batch = []
                history = []
                for seq, at, item, state, address, measured_in, raw in rows:
                    after = seq
                    if not address or proxytool.normalize_custom(address) != address:
                        continue
                    try:
                        row = json.loads(raw)
                    except (ValueError, TypeError, RecursionError):
                        continue
                    # A reused measurement may belong to a prior job. Its
                    # own recorded identity must still match the journal.
                    endpoint = db.endpoint_id(address)
                    if (not isinstance(row, dict) or row.get('collection_id') != job.collection_id
                            or row.get('job_id', measured_in) != measured_in
                            or row.get('proxy', address) != address
                            or row.get('profile_id', job.profile_id) != job.profile_id
                            or row.get('profile_revision', job.profile_revision) != job.profile_revision
                            or row.get('endpoint_id', endpoint) != endpoint):
                        continue
                    data = dict(proxy=address, state=state, reused=measured_in != job_id)
                    if call.query.get('history'):
                        # Do not keep whole sample arrays for the hint pass.
                        history.append((endpoint, {key: row.get(key) for key in (
                            'checked_at', 'valid_until', 'check_passed', 'collection_id',
                            'network_id', 'access_id', 'access_revision')}))
                    if measured_in == job_id and type(row.get('check_passed')) is bool:
                        data['passed'] = row['check_passed']
                    if type(row.get('confirmed')) is bool:
                        data['confirmed'] = row['confirmed']
                    for field in ('checked_at', 'valid_until', 'latency_ms', 'min_target_reliability'):
                        value = row.get(field)
                        if type(value) in (float, int) and 0 <= value < float('inf'):
                            data[field] = value
                    batch.append(dict(seq=seq, at=at, type='check.result', job_id=job_id, item_id=item, data=data))
                del rows
                if history:
                    hints = service._progress_version.result_hints(
                        service.db_path, version, store, job, batch, history)
                    for index, hint in hints.items():
                        batch[index]['data']['history'] = hint.copy()
            # Release the read transaction before yielding to a slow client.
            remaining -= len(batch)
            yield from batch
            if end is None:
                continue
            after = max(after, end)
            delay = until - time.monotonic()
            if delay <= 0 or job.state not in ('queued', 'running'):
                break
            time.sleep(min(.15, delay))

    return 'results:' + job_id, read()


def events(service, call):
    job_id = str(call.params.get('id') or '')
    after = int(call.query.get('cursor_seq') or 0)
    with service._job_reader(stream=True) as store:
        job = service._read_job(store, call, job_id)
        items = store._event_page(job, after, min(int(call.query.get('limit') or 200), 1000))
    return {'items': items, 'stream_id': apiv1_stream(job_id), 'next_seq': None,
            'last_seq': items[-1]['seq'] if items else after}
