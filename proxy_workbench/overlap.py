"""Coordinate committed collection batches and one check pipeline at a time."""
from __future__ import annotations

import asyncio
import time


class CheckBatches:
    """CLI-only state. Each batch has its own immutable queue and journal."""

    def __init__(self, *, max_requests, max_bytes, deadline_s):
        self.request_limit = max_requests
        self.byte_limit = max_bytes
        self.deadline_s = deadline_s
        self.deadline = None
        self.ready = asyncio.Event()
        self.readers = []
        self.flush_items = None
        self.limiter = self.hosts = None
        self.ips, self.exits = set(), set()
        self.expensive_requests = 0
        self.summary = {}
        self.batches = 0
        self.stopped = None
        self.last_row = None

    def take_queue(self, db, collection_id, protocol):
        from .jobs import QueueItem
        from .proxytool import PUBLIC_ACCESS_ID, collection_queue, proxy_protocol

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
        if self.deadline_s:
            now = time.monotonic()
            if self.deadline is None:
                self.deadline = now + self.deadline_s
                remaining['deadline_s'] = self.deadline_s
            else:
                remaining['deadline_s'] = self.deadline - now
        return remaining

    def combined(self, state):
        result = dict(state)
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

        waiting = 0
        async with asyncio.TaskGroup() as group:
            producer = group.create_task(receive())
            # Local inputs are synchronous and can satisfy the first batch.
            await asyncio.sleep(0)
            while True:
                self.ready.clear()
                if producer.done():
                    producer.result()  # Propagate a failed import before opening a check job.
                queue = take_queue()
                if queue or (producer.done() and not self.batches):
                    limits = self.limits()
                    if any(value <= 0 for value in limits.values()):
                        waiting = len(queue)
                        reason = 'DEADLINE_EXCEEDED' if limits.get('deadline_s', 1) <= 0 else 'E_LIMIT_BUDGET'
                        self.summary.update(state='partial', stop_reason=reason)
                        self.stop_readers(reason)
                        break
                    state = await check(queue, limits)
                    self.summary = self.combined(state)
                    self.batches += 1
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
                    async with asyncio.timeout_at(self.deadline):
                        await self.ready.wait()
                except TimeoutError:
                    self.summary.update(state='partial', stop_reason='DEADLINE_EXCEEDED')
                    self.stop_readers('DEADLINE_EXCEEDED')
                    break
        report = producer.result()
        # A committed list can arrive after the final queue was frozen.
        # Its addresses remain available for the next scan.
        if self.stopped:
            waiting += len(take_queue())
            if waiting:
                self.summary['scope_candidates'] += waiting
                self.summary['pending'] += waiting
                self.summary['state'] = 'partial'
        if self.stopped and sum('source' in r for r in report['sources']) < report['sources_total']:
            report.update(stop_reason=self.stopped, stopped_early=True)
        return report, self.summary
