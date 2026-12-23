"""Recovery of CLI runs under the exclusive workbench lock."""
from __future__ import annotations

from collections import deque
import hashlib
import json
import re
import sqlite3
import time

from proxy_workbench.proxies.jobs import store as jobs


def _run_identities(args):
    """Stable command key first, then an exact legacy match on this installation."""
    from proxy_workbench.proxies.checks.engine import bundled_sources_path

    # Effective feeds are verified separately. Only the location of the
    # built-in list varies with installation. Keep every explicit user path,
    # selection, budget and option in the digest. Nothing raw is persisted.
    selection = {k: v for k, v in vars(args).items() if k not in ('data', 'stop_file', 'progress_file')}

    def digest():
        return hashlib.sha256(json.dumps(selection, sort_keys=True, default=str).encode()).hexdigest()

    # A literal --sources file is distinct from the installation default,
    # even when both refer to the same file. Older versions treated the
    # bundled file and aliases as a catalog selection, so their previous
    # key is not safe to reuse for an explicit flat-file request.
    if selection.get('_sources_explicit'):
        current = digest()
        if selection['sources'].resolve() == bundled_sources_path().resolve():
            return (current,)
        del selection['_sources_explicit']
        return current, digest()

    legacy = digest()
    if selection.get('sources') != bundled_sources_path():
        return (legacy,)
    selection['sources'] = None
    return digest(), legacy


class CollectionRun:
    """The first batch owns the collection checkpoint, even between batches.

    A running CLI has the writer lock. Its next invocation may recover this
    marker after a process exit, but a normal finish retires it. The input of
    the first job is the command, not the membership that collection changes.
    """

    def __init__(self, workbench, args, profile, filters, budgets):
        self.db = workbench.conn
        self.store = store = workbench.jobs()
        collect_budget = dict(max_requests=args.collect_max_requests, max_items=args.collect_max_items,
                              max_bytes=args.collect_max_bytes)
        options = dict(filters, check_as_collected=args.check_as_collected, collect_budget=collect_budget)
        scopes = {}
        for identity in _run_identities(args):
            scope = jobs.Scope(args.collection, profile, 1, profile, dict(options, cli_run=identity), budgets)
            scopes[scope.to_json()] = scope
        self.scope = next(iter(scopes.values()))
        self.batches = None
        self.root = None
        self.ids = []
        self.cost = {}
        self.failed_cost = None
        self.collection_done = False
        saved = {}
        with store._write():
            for stale in store.jobs(state='running'):
                if stale.kind == 'check' or (stale.kind == 'run' and stale.scope.filters.get('cli_run')):
                    store.pause(stale.id, reason_code=jobs.CODE_INTERRUPTED)
                else:
                    raise jobs.Busy('another job is running')
            placeholders = ','.join('?' for _ in scopes)
            row = self.db.execute(
                "SELECT j.id, j.scope_json FROM job j JOIN checkpoint c ON c.job_id=j.id AND c.name='cli_resume' "
                f"WHERE j.kind='run' AND j.scope_json IN ({placeholders}) AND j.state IN ('paused','succeeded','partial') "
                "ORDER BY j.created_at DESC, j.rowid DESC LIMIT 1", tuple(scopes)).fetchone()
            if row:
                self.root = row[0]
                # All existing and future children must use their original
                # root's identity, including a previous installation-local key.
                self.scope = scopes[row[1]]
                identity = self.scope.filters['cli_run']
                marker = store.checkpoint(self.root, 'cli_resume')['state']
                self.ids, self.cost = marker['batches'], marker['cost']
                for index, job_id in enumerate(self.ids):
                    batch = store.job(job_id)
                    if ((index == 0 and job_id != self.root) or
                            (index and batch.scope.filters.get('batch_of') != self.root) or
                            batch.scope.filters.get('cli_run') != identity or
                            batch.collection_id != args.collection or batch.profile_id != profile):
                        raise jobs.Conflict('inconsistent CLI recovery queue')
                saved = (store.checkpoint(self.root, 'collection') or {}).get('state', {})
                if marker.get('failed_cost'):
                    for key in ('requests', 'bytes'):
                        saved[key] = max(saved.get(key, 0), marker['failed_cost'][key])
                if not self.ids:
                    self.start(self.root)
        self.recovered = tuple(self.ids)
        self.pending = deque(self.recovered)
        self.previous = saved
        from proxy_workbench.base.feed_cursor import CompletedFeeds
        saved_feeds = saved.get('completed_feeds')
        self.completed = CompletedFeeds(saved_feeds if isinstance(saved_feeds, list) else ())

        # A partial file is distinct from a completed input. It can only be
        # reused after re-reading the prefix on the newly opened descriptor.
        from proxy_workbench.proxies.jobs.run_inputs import saved_prefix
        self.input_prefix = saved_prefix(saved, len(args.input))

        self.completed_inputs = {}
        records = saved.get('completed_inputs')
        if isinstance(records, dict):
            for index in range(1, len(args.input) + 1):
                entry = records.get(str(index))
                if (isinstance(entry, list) and len(entry) == 2 and type(entry[0]) is int and entry[0] >= 0
                        and isinstance(entry[1], str) and re.fullmatch('[a-f0-9]{64}', entry[1])):
                    self.completed_inputs[str(index)] = entry

    def ensure_root(self):
        # Wait until input validation has succeeded. An unreadable input
        # must not leave an empty job behind for the background worker.
        if self.root is None:
            with self.store._write():
                self.root = self.store.submit('run', self.scope).id
                self.store.start(self.root)
                self.save_batches()
                self._save_progress('running')

    def save_batches(self):
        if self.batches is not None and self.batches.deadline is not None:
            self.cost['seconds'] = self.scope.budgets['deadline_s'] - (self.batches.deadline - time.monotonic())
        marker = dict(batches=self.ids, cost=self.cost)
        if self.failed_cost is not None:
            marker['failed_cost'] = self.failed_cost
        self.store.save_checkpoint(self.root, 'cli_resume', marker, emit=False)

    def start(self, job_id):
        if self.store.job(job_id).state == 'paused':
            self.store.resume(job_id)
        self.store.start(job_id)

    def remaining(self, key, limit):
        return None if limit is None else max(0, limit - self.previous.get(key, 0))

    def checkpoint(self, counters):
        # Called inside the collector's transaction, after flushing members.
        for key in ('requests', 'bytes', 'added', 'raw_rows', 'blocked'):
            counters[key] += self.previous.get(key, 0)
        counters['collection_before'] = self.previous.get('collection_before', counters['collection_before'])
        counters['completed_feeds'] = self.completed.checkpoint()
        if self.completed_inputs:
            counters['completed_inputs'] = self.completed_inputs
        if self.input_prefix:
            counters['input_prefix'] = self.input_prefix.copy()
        counters['queue_ready'] = bool(self.ids)
        try:
            if self.failed_cost is not None:
                # The collector flushes again on cancellation. Its buffers
                # were drained before SQLite rejected the original write.
                raise sqlite3.DatabaseError('E_DATA_WRITE')
            self.ensure_root()
            self.store.save_checkpoint(self.root, 'collection', counters, emit=False)
            if self.batches is not None and self.batches.deadline is not None:
                # A crash while waiting for the first list must not refund
                # elapsed time already recorded by the collector.
                self.save_batches()
        except BaseException:
            self.failed_cost = {key: counters[key] for key in ('requests', 'bytes')}
            # ABORT only undoes the failed statement. Do not let a sibling
            # checker commit the uncheckpointed members during cancellation.
            self.db.rollback()
            raise

    def recover_collection(self):
        self.db.rollback()
        # The first collection batch can also own the initial job insert.
        if self.root and not self.db.execute('SELECT 1 FROM job WHERE id=?', (self.root,)).fetchone():
            self.root = None
        self.ensure_root()
        saved = (self.store.checkpoint(self.root, 'collection') or {}).get('state', {})
        saved.update(self.failed_cost, active_requests=0)
        try:
            self.store.save_checkpoint(self.root, 'collection', saved, emit=False)
        except sqlite3.Error:
            # Even a persistent refusal of collection checkpoints must not
            # refund spent transport or promote uncommitted feed digests.
            self.save_batches()

    def restore_checks(self, batches):
        self.batches = batches
        self.prior_seconds = 0.0
        if self.root is not None:
            previous = (self.store.checkpoint(self.root, 'cli_progress') or {}).get('state', {})
            # Old journals only timed work with a deadline. An untimed
            # previous segment must not be presented as zero seconds.
            recorded = (previous.get('seconds'), self.cost.get('seconds'))
            self.prior_seconds = max((value for value in recorded
                                      if type(value) in (float, int) and 0 <= value < 2**63), default=None)
            self._save_progress('running')
        for key in ('requests', 'bytes'):
            batches.summary[key] = self.cost.get(key, 0)
        batches.expensive_requests = self.cost.get('expensive', 0)
        if batches.deadline_s:
            batches.deadline_s -= self.cost.get('seconds', 0)
            batches.deadline = batches.started_at + batches.deadline_s

    async def replay_goal(self, config, *, geo, recheck, **selection):
        """Check the saved queues before reopening any input or contacting a judge."""
        from proxy_workbench.proxies.jobs.overlap import CheckBatches
        from proxy_workbench.proxies.checks.engine import country_resolver, scan

        want = self.scope.filters['want']
        # A saved progress counter can lag a committed observation or include
        # evidence which has since expired. Use the queue only as an upper bound.
        done = sum(self.db.execute(
            "SELECT count(*) FROM job_item WHERE job_id=? AND state='done'", (job_id,)
        ).fetchone()[0] for job_id in self.recovered)
        if done < want:
            return None

        # The scanner owns freshness, current membership and selection rules.
        # Keep its distinct IP sets separate until the whole goal is proven.
        replay = CheckBatches(max_requests=None, max_bytes=None, deadline_s=None)
        replay.summary.update(self.batches.summary)
        for job_id in self.recovered:
            state = {}
            country_of = country_resolver(self.db, geo, job_id=job_id if selection['country_basis'] == 'endpoint'
                                          else None)
            await scan(self.db, config, job_store=self.store, job_id=job_id, country_of=country_of,
                       run_state=state, progress=False, include_finished=True, _finished_only=True,
                       _batches=replay, want=want, recheck=recheck, **selection)
            replay.summary = replay.combined(state)
            replay.batches += 1
        summary = replay.summary
        if summary.get('found', 0) < want:
            return None

        # The final source commit may have outlived the last frozen batch.
        replay.draining = True
        waiting = len(self.take_queue(replay))
        summary.update(state='partial' if waiting else 'complete', stop_reason='want_reached',
                       pending=waiting, scope_candidates=summary['checked'] + waiting)
        return summary

    def _save_progress(self, state, summary=None):
        # Recovery replays each immutable batch to rebuild the distinct
        # result sets. Retain the previous snapshot until replay catches up.
        if summary is None or (self.pending and state == 'running'):
            summary = (self.store.checkpoint(self.root, 'cli_progress') or {}).get('state', {})
        snapshot = {k: summary[k] for k in ('checked', 'pending', 'found', 'requests', 'bytes') if k in summary}
        if self.prior_seconds is not None:
            snapshot['seconds'] = self.prior_seconds + max(0, time.monotonic() - self.batches.started_at)
        snapshot.update(state=state, collection_done=self.collection_done and not self.pending)
        self.store.save_checkpoint(self.root, 'cli_progress', snapshot, emit=False)

    def save_checks(self, counters):
        batches = self.batches
        self._save_progress('running', batches.combined(counters))
        for key in ('requests', 'bytes'):
            self.cost[key] = batches.summary.get(key, 0) + counters.get(key, 0)
        self.cost['expensive'] = batches.expensive_requests + counters.get('expensive', 0)
        self.save_batches()

    def take_queue(self, batches):
        if self.pending and not batches.draining:
            return self.store.job(self.pending.popleft())
        protocol = self.scope.filters['protocol']
        if batches.last_row is not None or not self.recovered:
            return batches.take_queue(self.db, self.scope.collection_id, protocol)

        # A rowid cursor alone can miss a commit made during the last check.
        # Exclude the root queue in SQLite before sorting or building objects.
        from proxy_workbench.proxies.checks.engine import collection_queue
        batches.last_row = self.db.execute('SELECT coalesce(max(rowid),0) FROM membership').fetchone()[0]
        queue = collection_queue(self.db, self.scope.collection_id, protocol=protocol,
                                 exclude_job_id=self.root)
        if not queue or len(self.recovered) == 1:
            return queue
        frozen = {row[0] for job_id in self.recovered[1:] for row in self.db.execute(
            'SELECT endpoint_id FROM job_item WHERE job_id=?', (job_id,))}
        return [item for item in queue if item.endpoint_id not in frozen]

    def open(self, queue, limits):
        with self.store._write():
            if isinstance(queue, jobs.Job):
                # The queue is immutable. A completed batch only seeds the
                # live success counts, a paused one continues its own tail.
                if not queue.terminal:
                    self.start(queue.id)
                return queue.id
            if not self.ids:
                self.ensure_root()
                saved = (self.store.checkpoint(self.root, 'collection') or {}).get('state', {})
                self.store.freeze_run_queue(self.root, saved, lambda: queue)
                job_id = self.root
            else:
                scope = jobs.Scope(self.scope.collection_id, self.scope.profile_id, 1,
                                   self.scope.profile_digest, dict(self.scope.filters, batch_of=self.root), limits)
                job_id = self.store.submit('check', scope, queue).id
                self.store.start(job_id)
            self.ids.append(job_id)
            self.save_batches()
            return job_id

    def finish(self, summary, *, replayed=False):
        with self.store._write():
            # A limit or a goal may stop a recovered run before it visits
            # every paused queue. Do not strand an orphaned CLI job.
            for job_id in self.pending:
                paused = self.store.job(job_id).state == 'paused'
                if paused:
                    self.start(job_id)
                    self.store.finish(job_id, state=None if replayed else 'partial',
                                      reason_code=summary.get('stop_reason'))
                if paused or replayed:
                    count = self.store.unfinished(job_id)
                    summary['pending'] += count
                    summary['scope_candidates'] += count
            if replayed:
                if summary['pending']:
                    summary['state'] = 'partial'
                self.pending.clear()
                if self.previous.get('active_requests'):
                    self.store.save_checkpoint(self.root, 'collection',
                                               dict(self.previous, active_requests=0), emit=False)
            self._save_progress('succeeded' if summary.get('state') == 'complete' else 'partial', summary)
            self.store.drop_checkpoint(self.root, 'cli_resume')

    def interrupt(self):
        if self.failed_cost is not None:
            self.recover_collection()
        if self.root is None:
            return
        if self.batches is not None and self.batches.deadline is not None:
            # Waiting for the next feed after the previous check also counts.
            self.save_batches()
        for job_id in self.ids or [self.root]:
            if self.store.job(job_id).state == 'running':
                self.store.pause(job_id, reason_code='E_DATA_WRITE' if self.failed_cost else jobs.CODE_INTERRUPTED)
        self._save_progress('paused')
