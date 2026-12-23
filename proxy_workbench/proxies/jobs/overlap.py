"""Coordinate committed collection batches and one check pipeline at a time."""
from __future__ import annotations

import asyncio
import time


#: Lists are read at once and most answer within half a second. A search for a few proxies waits that long after the
#: first one: a check of the first list alone would hold up the addresses that several lists agree on.
GATHER = .5


class CheckBatches:
    """Share check limits across arrivals. CLI jobs are separate, API runs append."""

    def __init__(self, *, max_requests, max_bytes, deadline_s, single_job=False):
        self.single_job = single_job
        self.commit_first_new = False
        self.collect_cost = self.check_cost = None
        self.request_limit = max_requests
        self.byte_limit = max_bytes
        self.deadline_s = deadline_s
        self.deadline = None
        self.ready = asyncio.Event()
        #: Set while no batch is being checked.
        self.idle = asyncio.Event()
        self.idle.set()
        self.readers = []
        self.flush_items = None
        self.limiter = self.hosts = None
        self.ips, self.exits = set(), set()
        self.expensive_requests = 0
        self.summary = {}
        self.batches = 0
        self.stopped = None
        self.draining = False
        self.last_row = None
        self.held = {}
        self.resolved = set()
        self.journals = {}
        self.started_at = time.monotonic()
        self.batch_offset = 0.0

    def hold(self, limiter, store, job_id, prepare, write):
        """Retain only the prepared rows whose temporary refusal is still ambiguous."""
        for group in limiter.pending_failures():
            for _, proxy, row in group:
                if proxy not in self.held:
                    self.held[proxy] = job_id
                    self.journals.setdefault(job_id, {})[proxy] = (write, prepare(proxy, row))
        if job_id in self.journals:
            self.job_store = store

    def settle(self, *, final=False):
        if not self.journals:
            return
        if final:
            self.limiter.settle_failures(lambda proxy, *_: self.resolved.add(proxy))
        store = self.job_store
        for job_id, rows in list(self.journals.items()):
            if any(self.limiter.awaiting_evidence(proxy) for proxy in rows):
                continue
            # Only one job may be running. Reopen this batch after the
            # current one has closed, and settle the journal atomically.
            with store._write() as conn:
                job = store.job(job_id)
                if self.single_job:
                    if job.state != 'running':
                        return
                else:
                    if job.state != 'paused':
                        raise RuntimeError('The deferred check job changed state')
                    store.resume(job_id)
                    job = store.start(job_id)
                count = 0
                for proxy, (write, (endpoint, row)) in rows.items():
                    if proxy not in self.resolved:
                        continue
                    if not conn.execute('SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                                        (job.collection_id, endpoint)).fetchone():
                        continue
                    observation = write(proxy, endpoint, row)
                    store.finish_scan_batch(job_id, [(endpoint, 'done', observation, row.get('error_code'))])
                    count += 1
                reason = self.limiter.backoff.get('stop_reason') if count < len(rows) else None
                if not self.single_job:
                    store.finish(job_id, reason_code=reason)
            self.summary['checked'] += count
            self.summary['pending'] -= count
            for proxy in rows:
                del self.held[proxy]
                self.resolved.discard(proxy)
            del self.journals[job_id]

    def take_queue(self, db, collection_id, protocol):
        from .store import QueueItem
        from ..checks.engine import PUBLIC_ACCESS_ID, collection_queue, proxy_protocol

        # Membership inserts use SQLite rowids. Unlike a timestamp, this
        # cursor also distinguishes arrivals committed in the same tick.
        start = self.last_row
        self.last_row = db.execute('SELECT coalesce(max(rowid),0) FROM membership').fetchone()[0]
        if start is None:
            return collection_queue(db, collection_id, protocol=protocol)
        if start >= self.last_row:
            return []
        rows = db.execute(
            'SELECT m.endpoint_id,e.canonical FROM membership m NOT INDEXED '
            'CROSS JOIN endpoints e ON e.id=m.endpoint_id '
            'WHERE m.rowid>? AND m.rowid<=? AND m.collection_id=? ORDER BY e.canonical',
            (start, self.last_row, collection_id))
        return [QueueItem(key, key, PUBLIC_ACCESS_ID, 1) for key, address in rows
                if protocol == 'all' or proxy_protocol(address) == protocol]

    def before_commit(self):
        # Both coroutines use the same SQLite connection. Never commit a
        # measurement from the collector before its job item is settled.
        if self.flush_items is not None:
            self.flush_items()
        if self.check_cost is not None:
            self.check_cost()

    async def between_checks(self):
        """Wait for a moment when no batch is being checked.

        Writing a long list keeps the event loop busy for many seconds. The
        checks would stand still, and their connections would time out.
        """
        while not self.idle.is_set():
            await self.idle.wait()

    def stop_readers(self, reason):
        self.stopped = reason
        for task in self.readers:
            if not task.done():
                task.cancel()

    def limits(self):
        remaining = {}
        for key, maximum in (('requests', self.request_limit), ('bytes', self.byte_limit)):
            if maximum is not None:
                remaining['max_' + key] = maximum - self.summary.get(key, 0)
        if self.deadline_s is not None:
            now = time.monotonic()
            if self.deadline is None:
                self.deadline = now + self.deadline_s
                remaining['deadline_s'] = self.deadline_s
            else:
                remaining['deadline_s'] = self.deadline - now
        return remaining

    def combined(self, state):
        result = dict(state)
        for key in ('time_to_first_pass_s', 'time_to_n_s'):
            if self.summary.get(key) is not None:
                result[key] = self.summary[key]
            elif state.get(key) is not None:
                result[key] = self.batch_offset + state[key]
        for key in ('scope_candidates', 'checked', 'pending', 'passed', 'endpoints',
                    'local_denied', 'requests', 'bytes', 'unreachable'):
            if key in state or key in self.summary:
                result[key] = self.summary.get(key, 0) + state.get(key, 0)
        for key in ('workers', 'peak_inflight', 'peak_requests', 'peak_fds'):
            result[key] = max(self.summary.get(key, 0), state.get(key, 0))
        if 'candidates' in state:
            result['candidates'] = result['scope_candidates']
        result['check_batches'] = self.batches + 1
        return result

    async def run(self, collect, take_queue, check, want):
        """Check each membership once. Coalesce arrivals during active checks."""
        async def receive():
            try:
                return await collect(self)
            finally:
                self.ready.set()

        # Counting only from the first check lets an empty or stalled
        # first source consume its entire timeout before the run clock starts.
        if self.deadline is None and self.deadline_s is not None:
            self.deadline = self.started_at + self.deadline_s
        if self.deadline is not None and time.monotonic() >= self.deadline:
            self.stop_readers('DEADLINE_EXCEEDED')

        waiting = 0
        async with asyncio.TaskGroup() as group:
            producer = group.create_task(receive())
            # Local inputs are synchronous and can satisfy the first batch.
            await asyncio.sleep(0)
            while True:
                self.ready.clear()
                if producer.done():
                    producer.result()  # Propagate a failed import before opening a check job.
                queue = take_queue(self)
                if queue or (producer.done() and not self.batches):
                    limits = self.limits()
                    exhausted = None
                    if any(value <= 0 for value in limits.values()):
                        exhausted = 'DEADLINE_EXCEEDED' if limits.get('deadline_s', 1) <= 0 else 'E_LIMIT_BUDGET'
                        if isinstance(queue, (list, int)) and self.batches:
                            # A large incremental API batch is already in the
                            # journal. Only the number of waiting rows crosses.
                            waiting = queue if isinstance(queue, int) else len(queue)
                            self.summary.update(state='partial', stop_reason=exhausted)
                            self.stop_readers(exhausted)
                            break
                        # A recovered job may already own finished observations.
                        # Read them without admitting any more probes.
                    self.batch_offset = time.monotonic() - self.started_at
                    self.idle.clear()
                    try:
                        state = await check(queue, limits, exhausted=exhausted)
                    finally:
                        self.idle.set()
                    self.summary = self.combined(state)
                    self.batches += 1
                    self.settle()
                    if exhausted and not self.single_job and not isinstance(queue, list):
                        # Every recorded batch still contributes its finished
                        # observations after a restart. No fresh work is allowed.
                        self.stop_readers(exhausted)
                        self.summary.update(state='partial', stop_reason=exhausted)
                        continue
                    if want and self.summary.get('found', 0) >= want:
                        self.stop_readers('want_reached')
                        break
                    if state.get('state') != 'complete' and state.get('stop_reason') != 'recheck_passing':
                        self.stop_readers(state.get('stop_reason', 'stopped'))
                        break
                    # More lists may have arrived while the checks ran.
                    continue
                if producer.done():
                    break
                try:
                    wait = None if self.deadline is None else self.deadline - time.monotonic()
                    async with asyncio.timeout(wait):
                        await self.ready.wait()
                        if want and not self.batches:
                            await asyncio.wait((producer,), timeout=GATHER)
                except TimeoutError:
                    self.stop_readers('DEADLINE_EXCEEDED')
                    if not self.batches:
                        # Flush any partial list first. Even an empty queue must
                        # finish its job and produce ordinary zero counters.
                        await producer
                        continue
                    self.summary.update(state='partial', stop_reason='DEADLINE_EXCEEDED')
                    break
        report = producer.result()
        self.settle(final=True)
        # A committed list can arrive after the final queue was frozen.
        # Its addresses remain available for the next scan.
        if self.stopped:
            self.draining = True
            tail = take_queue(self)
            waiting += tail if isinstance(tail, int) else len(tail)
            if waiting:
                self.summary['scope_candidates'] += waiting
                self.summary['pending'] += waiting
                self.summary['state'] = 'partial'
        if not self.single_job and self.stopped and sum('source' in r for r in report['sources']) < report['sources_total']:
            report.update(stop_reason=self.stopped, stopped_early=True)
        return report, self.summary
