"""One opt-in API run, one writer and one growing check queue."""
from __future__ import annotations

import asyncio
import sqlite3
from types import SimpleNamespace

from . import jobrunner, overlap


def restore_costs(saved, limits, *, collecting=False):
    """Apply surviving balances after normal costs and profile caps."""
    balance = saved.get('budget_remaining')
    if not isinstance(balance, dict):
        balance = {}
    for unit in (('requests', 'bytes', 'items') if collecting else ('requests', 'bytes')):
        key = 'added' if unit == 'items' else unit
        cap, left = limits.get('max_' + unit), balance.get(unit)
        if key not in saved and type(cap) is int:
            if type(left) is int and 0 <= left <= cap:
                saved[key] = cap - left
                limits['max_' + unit] = left
            else:
                # Both parts of a finite allowance are gone. Never assume
                # the whole cap is available again or invent a spent count.
                limits['max_' + unit] = 0


def service_stop(saved, *, now=None, started=0):
    """Keep only safe stop metadata, even if a checkpoint lost a field."""
    status = saved.get('target_status')
    reason = saved.get('stop_reason')
    if reason not in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
        if status == 429:
            reason = 'RATE_LIMITED'
        elif status == 503 or saved.get('next_attempt_at') is not None:
            reason = 'TARGET_UNAVAILABLE'
        else:
            return {}
    until = saved.get('next_attempt_at')
    if type(until) not in (int, float) or not started < until <= 253402300799:
        until = None
    elif now is not None and until <= now:
        return {}
    result = dict(stop_reason=reason, next_attempt_at=until)
    if type(status) is int and status in (429, 503):
        result['target_status'] = status
    index = saved.get('target_index')
    if type(index) is int and index >= 0:
        result['target_index'] = index
    return result


class RunStream:
    """Join committed membership batches to the existing scan engine.

    A rowid cursor only bounds the work of the current event loop. After a
    restart, sweep membership once and let the job journal exclude duplicates.
    """

    def __init__(self, runner, workbench, job, store, limits, started, scanner, config, options):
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
        self.sealed = bool(self.sources.get('queue_ready'))
        self.collect_limits = dict(job.scope.filters.get('collect_budget') or {})
        for unit in ('requests', 'bytes', 'items'):
            field = 'max_' + unit
            if self.collect_limits.get(field) is not None:
                spent = self.sources.get('added' if unit == 'items' else unit, 0)
                self.collect_limits[field] = max(0, self.collect_limits[field] - spent)
        if saved is not None:
            restore_costs(self.sources, self.collect_limits, collecting=True)
        self.collect_limits['max_seconds'] = limits.get('max_seconds')
        self.latest = {}
        self.failed = None
        self.cursor = None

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
            raise

    def save_check(self, counters):
        # A concurrent user pause can win before the terminal report is
        # published. Commit any service stop with the request that caused it.
        if self.batches.limiter is not None:
            counters.update(self.batches.limiter.backoff)
        self._save('execution', counters)

    def save_collection(self, counters):
        self._save('collection', counters)

    def _feeds_settled(self):
        """Every current feed is already in the saved resume cursor.

        A pause during the last checks can follow a finished collection that
        was not sealed yet. A spent balance then refuses nothing and must not
        be reported as a budget stop. A changed plan or rule needs a new read.
        """
        from . import proxytool
        feeds = self.sources.get('completed_feeds')
        if self.runner.collect is not None or not isinstance(feeds, list) or not feeds:
            return False
        try:
            plans = proxytool.resolve_collect_sources(SimpleNamespace(data=self.runner.data, sources=None,
                                                                      no_sources=False))
            denylist = proxytool.load_local_denylist(self.runner.data)
            if getattr(denylist, 'error', None):
                return False
            digests = {proxytool._feed_digest(plan, denylist)
                       for _, _, plan in proxytool._collection_specs(plans, None)}
        except Exception:  # noqa: BLE001 - the normal path reports the problem
            return False
        return bool(digests) and digests <= {v for v in feeds if isinstance(v, str)}

    async def collect(self, batches):
        if self.sealed:
            return self.sources
        if ((jobrunner._budget_spent(self.collect_limits) or self.collect_limits.get('max_items') == 0)
                and self._feeds_settled()):
            return self.sources
        self.sources = await self.runner._collect_into(
            self.workbench, self.job, self.store, {}, self.collect_limits, self.sources, self.started,
            name='collection', want=0, batches=batches, save_batch=self.save_collection)
        self.save_collection(self.sources)
        return self.sources

    def take_queue(self, batches):
        if self.failed:
            raise self.failed
        if self.store.job(self.job.id).state != 'running':
            raise asyncio.CancelledError
        added = []
        if not self.sealed:
            members = batches.take_queue(self.conn, self.job.collection_id, self.options['protocol'])
            if members:
                try:
                    added = self.store.append_run_batch(self.job.id, members)
                except sqlite3.Error as exc:
                    self.failed = exc
                    raise
        if self.cursor is None:
            # Even with no new members a recovered job may need to finish a
            # pending queue and recompute its count of distinct matches.
            if self.conn.execute('SELECT 1 FROM job_item WHERE job_id=? LIMIT 1', (self.job.id,)).fetchone():
                return self.job
        return added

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
