"""One opt-in API run, one writer and one growing check queue."""
from __future__ import annotations

import asyncio
import sqlite3

from . import runner as jobrunner, overlap
from proxy_workbench.base.http_outcomes import service_stop


def restore_costs(saved, limits, *, collecting=False):
    """Apply surviving balances after normal costs and profile caps."""
    restored = unknown = False
    balance = saved.get('budget_remaining')
    if not isinstance(balance, dict):
        balance = {}
    for unit in (('requests', 'bytes', 'items') if collecting else ('requests', 'bytes')):
        key = 'added' if unit == 'items' else unit
        cap, left = limits.get('max_' + unit), balance.get(unit)
        if key not in saved and type(cap) is int:
            if type(left) is int and 0 <= left <= cap:
                restored = True
                saved[key] = cap - left
                limits['max_' + unit] = left
            else:
                # Both parts of a finite allowance are gone. Never assume
                # the whole cap is available again or invent a spent count.
                unknown = True
                limits['max_' + unit] = 0
    return restored, unknown


class RunStream:
    """Join committed membership batches to the existing scan engine.

    A rowid cursor only bounds the work of the current event loop. After a
    restart, sweep membership once and let the job journal exclude duplicates.
    """

    def __init__(self, runner, workbench, job, store, limits, started, scanner, config, options, *, finish_only=False):
        self.runner, self.workbench, self.job, self.store = runner, workbench, job, store
        self.conn = workbench.conn
        self.started, self.scanner, self.config, self.options = started, scanner, config, options
        self.batches = overlap.CheckBatches(max_requests=limits.get('max_requests'),
                                            max_bytes=limits.get('max_bytes'),
                                            deadline_s=limits.get('max_seconds'), single_job=True)
        self.batches.started_at = started
        if self.batches.deadline_s is not None:
            self.batches.deadline = started + self.batches.deadline_s
        saved = store.checkpoint(job.id, 'collection')
        self.sources = (saved or {}).get('state') or {}
        self.resuming = saved is not None
        self.batches.commit_first_new = self.resuming and bool(job.scope.filters.get('local_inputs'))
        self.sealed = bool(self.sources.get('queue_ready'))
        self.finish_only = finish_only
        self.replay_goal = None
        self.collect_limits = dict(job.scope.filters.get('collect_budget') or {})
        for unit in ('requests', 'bytes', 'items'):
            field = 'max_' + unit
            if self.collect_limits.get(field) is not None:
                spent = self.sources.get('added' if unit == 'items' else unit, 0)
                self.collect_limits[field] = max(0, self.collect_limits[field] - spent)
        self.restored = self.unknown_cost = False
        if saved is not None:
            self.restored, self.unknown_cost = restore_costs(self.sources, self.collect_limits, collecting=True)
        self.collect_limits['max_seconds'] = limits.get('max_seconds')
        self.latest = {}
        self.failed = None
        self.cursor = None
        self.remaining_items = job.scope.budgets.get('max_items')

    def _save(self, phase, counters):
        # Both coroutines can reach cleanup after a failed write. A subsequent
        # save must not re-commit data already rolled back by SQLite.
        self.latest[phase] = counters
        if self.failed:
            raise self.failed
        try:
            self.store.save_checkpoint(self.job.id, phase, counters, emit=False)
        except BaseException as exc:
            self.failed = exc
            # A shared commit writes the check checkpoint first. If it
            # fails, sample the reader before cleanup detaches its meter.
            # The guard above retains this cost without another SQL write.
            if phase == 'execution' and isinstance(exc, sqlite3.Error) and self.batches.collect_cost:
                self.batches.collect_cost()
            raise

    def save_check(self, counters):
        # A concurrent user pause can win before the terminal report is
        # published. Commit any service stop with the request that caused it.
        backoff = self.batches.limiter.backoff if self.batches.limiter is not None else {}
        counters.update(backoff)
        self._save('execution', counters)
        # One slow in-flight reply may keep the scan open after the goal
        # or a service stop. Close only the list readers at this checkpoint.
        if not self.batches.stopped:
            want = self.options['want']
            if backoff:
                self.batches.stop_readers(backoff['stop_reason'])
            elif want and counters.get('found', 0) >= want:
                self.batches.stop_readers('want_reached')

    def save_collection(self, counters):
        self._save('collection', counters)

    def _feeds_settled(self):
        """Every current feed is already in the saved resume cursor.

        A pause during the last checks can follow a finished collection that
        was not sealed yet. A spent balance then refuses nothing and must not
        be reported as a budget stop. A changed plan or rule needs a new read.
        """
        if self.job.scope.filters.get('local_inputs'):
            from . import run_inputs
            return run_inputs.settled(self.workbench.data, self.job, self.sources)
        feeds = self.sources.get('completed_feeds')
        return isinstance(feeds, list) and self.runner._feeds_settled(feeds)

    async def collect(self, batches):
        if self.sealed or self.finish_only:
            return self.sources
        if self.replay_goal is not None:
            # The scanner rebuilds the goal from live observations before
            # its first await. Sample that count, never the saved total.
            # An expired or removed match must allow collection to proceed.
            await self.replay_goal.wait()
            batches.before_commit()
            if batches.stopped:
                return self.sources
        settled = None
        if jobrunner._budget_spent(self.collect_limits) or self.collect_limits.get('max_items') == 0:
            settled = self._feeds_settled()
            if settled:
                return self.sources
        if self.unknown_cost:
            # No collection segment can start. Accounting a zero-cost segment
            # would turn missing usage into zero and refill the cap next time.
            self.sources.update(state='partial', stop_reason='E_LIMIT_BUDGET')
            self.save_collection(self.sources)
            return self.sources
        self.sources = await self.runner._collect_into(
            self.workbench, self.job, self.store, {}, self.collect_limits, self.sources, self.started,
            name='collection', want=0, batches=batches, save_batch=self.save_collection, settled=settled)
        self.save_collection(self.sources)
        return self.sources

    def take_queue(self, batches):
        if self.failed:
            raise self.failed
        if self.store.job(self.job.id).state != 'running':
            raise asyncio.CancelledError
        if self.replay_goal is not None:
            # Release the producer on the first queue turn, even if the
            # journal is now empty. Never wait for a probe to finish.
            self.replay_goal.set()
        existing = self.cursor is None and self.conn.execute(
            'SELECT 1 FROM job_item WHERE job_id=? LIMIT 1', (self.job.id,)).fetchone() is not None
        if existing:
            if not self.sealed:
                try:
                    batches.last_row, self.remaining_items = self.store.resume_run_queue(self.job.id)
                except sqlite3.Error as exc:
                    self.failed = exc
                    raise
            return self.job
        if self.sealed or self.remaining_items == 0:
            return []
        start = batches.last_row
        end = self.conn.execute('SELECT coalesce(max(rowid),0) FROM membership').fetchone()[0]
        if start == end:
            return []
        try:
            if self.cursor is None and (self.resuming or self.remaining_items is None or self.remaining_items >= 1024):
                # A failed first admission can leave a committed collection
                # but no journal. Its ordered seed also supports short caps.
                count = self.store.seed_run_queue(self.job.id)
                result = self.job if count else []
            elif start is not None and end - start >= 1024:
                count = self.store.append_run_members(self.job.id, rowid_window=(start, end))
                result = count
            else:
                protocol = self.options['protocol']
                if self.remaining_items is None:
                    members = batches.take_queue(self.conn, self.job.collection_id, protocol)
                    end = batches.last_row
                else:
                    from ..checks.engine import collection_queue

                    window = None if start is None else (start, end)
                    members = collection_queue(self.conn, self.job.collection_id, protocol=protocol,
                                               limit=self.remaining_items, rowid_window=window,
                                               exclude_job_id=self.job.id if window is not None else None)
                added = self.store.append_run_batch(self.job.id, members) if members else []
                count = len(added)
                result = self.job if self.cursor is None and added else added
        except sqlite3.Error as exc:
            self.failed = exc
            raise
        batches.last_row = end
        if self.remaining_items is not None:
            self.remaining_items -= count
        return result

    async def check(self, queue, limits, *, exhausted=None):
        state = {}
        after = self.cursor
        self.cursor = self.conn.execute(
            'SELECT coalesce(max(rowid),0) FROM job_item WHERE job_id=?', (self.job.id,)).fetchone()[0]
        options = dict(self.options, run_state=state)
        if self.runner.scan is None:
            options.update(_batches=self.batches, _after_item_rowid=after,
                           _finished_only=bool(exhausted), include_finished=after is None)
            def checkpoint(counters):
                self.options['on_checkpoint'](self.batches.combined(counters))
            options['on_checkpoint'] = checkpoint
        if exhausted:
            options.update(max_requests=None, max_bytes=None, deadline_s=None)
        else:
            options.update(limits)
        await self.scanner(self.conn, self.config, **options)
        if exhausted:
            count = self.store.unfinished(self.job.id)
            state.update(state='partial', stop_reason=exhausted, pending=count,
                         scope_candidates=state.get('scope_candidates', 0) + count)
        return state

    async def run(self):
        want = self.options['want']
        saved = (self.store.checkpoint(self.job.id, 'execution') or {}).get('state') or {}
        stop = service_stop(saved, now=self.workbench.clock(), started=self.job.created_at)
        try:
            if self.restored:
                # A sealed or fully read plan may never checkpoint again.
                # Both the seal and the status API read the durable counters.
                self.save_collection(self.sources)
            if stop:
                # Resume raced a service stop. Seal the committed members as
                # for a normal target stop, without starting either transport.
                self.take_queue(self.batches)
                progress = self.store.queue_progress(self.job)
                summary = {k: saved[k] for k in ('passed', 'found', 'unique_ips', 'exit_ips', 'local_denied', 'rate')
                           if k in saved}
                summary.update(stop, state='partial', checked=progress['finished'], pending=progress['unfinished'],
                               scope_candidates=progress['total'])
            else:
                # A pause or a failed queue seal can leave an already
                # satisfied search with cancelled sibling feeds.
                found = saved.get('found')
                if want and type(found) is int and found >= want and self.runner.scan is None:
                    self.replay_goal = asyncio.Event()
                _, summary = await self.batches.run(self.collect, self.take_queue, self.check, want)
        except asyncio.CancelledError:
            if self.store.job(self.job.id).state != 'running':
                return
            raise
        if self.store.job(self.job.id).state != 'running':
            return
        if not self.sealed:
            try:
                self.store.append_run_batch(self.job.id, (), seal=True)
            except sqlite3.Error as exc:
                self.failed = exc
                raise
        # The last allowed request can be the last required one. Without a
        # search goal, an empty queue alone is insufficient: a list reader
        # may have been cancelled before it could commit the next batch.
        if (summary.get('stop_reason') == 'E_LIMIT_BUDGET' and summary.get('pending') == 0
                and not self.store.unfinished(self.job.id)):
            if want and summary.get('found', 0) >= want:
                summary.update(state='complete', stop_reason='want_reached')
            elif (not want and summary.get('checked') and summary['checked'] == summary.get('scope_candidates')
                  and self.sources.get('state') != 'partial' and self._feeds_settled()):
                summary.update(state='complete', stop_reason='complete')
        self.options['run_state'].update(summary)

    def execute(self):
        try:
            asyncio.run(self.runner._controlled(self.workbench, self.job, self.run()))
        finally:
            if self.failed is not None:
                self.conn.rollback()
                if not isinstance(self.failed, Exception):
                    raise self.failed
                phase = 'execution' if 'execution' in self.latest else 'collection'
                cost = self.latest.pop(phase, self.sources)
                usage = dict(requests=0, bytes=0, seconds=0)
                usage.update(cost)
                failure = jobrunner._LostCheckpoint(phase, usage)
                failure.related = self.latest
                raise failure from self.failed
        return jobrunner.collection_summary(self.latest.get('collection', self.sources))
