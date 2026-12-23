"""Completed checks must be visible while the next response is still outstanding."""
import asyncio
from contextlib import closing
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, tracked_job
from tests.support.workbench_support import add_candidate


class IdleCommitTests(unittest.IsolatedAsyncioTestCase):
    async def test_idle_scan_commits_result_and_journal_together_before_cancellation(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / db.DB_FILENAME
        writer = self.enterContext(closing(p.open_db(path)))
        proxies = ['http://first.invalid:8080', 'http://second.invalid:8080']
        for proxy in proxies:
            add_candidate(writer, proxy)
        writer.commit()
        job = tracked_job(writer, proxies)
        store, job_id = job['job_store'], job['job_id']
        reader = self.enterContext(closing(db.connect(path, read_only=True)))
        journal = jobs.JobStore(reader)
        waiting = asyncio.Event()
        calls = []

        async def probe(proxy, config, limiter):
            calls.append(proxy)
            if len(calls) == 2:
                waiting.set()
                await asyncio.Future()  # only cancellation can end this request
            sample = dict(target=0, attempt=1, ok=True, status=200, ms=5, bytes=2)
            return p.summarize(proxy, [sample], config)

        async def scan():
            config = {'targets': [{'url': 'https://service.invalid/'}], 'attempts': 1}
            await p.scan(writer, config, profile_id=PROFILE, probe=probe, workers=1, rate=0,
                         progress=False, recheck=True, **job)

        async def first_visible_snapshot():
            while True:
                # Start a new snapshot each time. If any part becomes visible,
                # require the rest immediately in that same read transaction.
                reader.execute('BEGIN')
                try:
                    results = reader.execute('SELECT proxy,observation_id FROM results WHERE job_id=?',
                                             (job_id,)).fetchall()
                    observations = reader.execute('SELECT endpoint_id,id FROM observations WHERE job_id=?',
                                                  (job_id,)).fetchall()
                    verdicts = journal.events(job_id, types=('item.verdict',))
                    items = {item.endpoint_id: item for item in journal.items(job_id)}
                    first, second = [items[db.endpoint_id(proxy)] for proxy in calls]
                    if results or observations or verdicts or first.state == 'done':
                        self.assertEqual((first.state, second.state), ('done', 'pending'))
                        self.assertIsNotNone(first.observation_id)
                        self.assertEqual(list(map(tuple, results)), [(calls[0], first.observation_id)])
                        self.assertEqual(list(map(tuple, observations)), [(first.endpoint_id, first.observation_id)])
                        verdict, = verdicts
                        self.assertEqual((verdict.item_id, verdict.data['observation_id'], verdict.data['state']),
                                         (first.item_id, first.observation_id, 'done'))
                        return first
                finally:
                    reader.rollback()
                await asyncio.sleep(.01)

        task = asyncio.create_task(scan())
        try:
            await asyncio.wait_for(waiting.wait(), timeout=2)
            self.assertCountEqual(calls, proxies)
            finished = await asyncio.wait_for(first_visible_snapshot(), timeout=2)
            self.assertFalse(task.done())
            self.assertFalse(writer.in_transaction)
            # A separate writer, such as a pause request, need not wait for
            # the blocked probe. Do not retry or change the job here.
            with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as other:
                other.execute('BEGIN IMMEDIATE')
                other.rollback()
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=2)

        pending = journal.item(job_id, db.endpoint_id(calls[1]))
        self.assertEqual((pending.state, pending.observation_id, pending.error_code), ('pending', None, None))
        store.pause(job_id)
        store.resume(job_id)
        store.start(job_id)
        await asyncio.wait_for(scan(), timeout=2)
        self.assertEqual(calls[2:], [calls[1]])
        self.assertEqual(journal.item(job_id, finished.item_id), finished)
        self.assertEqual(journal.progress(job_id).finished, 2)
        self.assertEqual(len(journal.events(job_id, types=('item.verdict',))), 2)
