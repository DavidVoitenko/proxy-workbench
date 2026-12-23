"""A paused collection job owns one budget across all of its segments."""
from contextlib import asynccontextmanager
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


A, B, C, D, EXCESS, MANUAL = [f'http://item{i}.invalid:8080' for i in range(6)]
FIRST = f'{A}\n{B}\n{B}\n{C}\n'.encode()
SECOND = f'{B}\n{C}\n{D}\n{EXCESS}\n'.encode()


class WorkerCollectResumeLimits(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(p.Workbench(home))
        self.store = self.wb.jobs()
        self.group = db.create_collection(self.wb.conn, 'Local')
        add_candidate(self.wb.conn, A, collection_id=self.group)
        self.wb.conn.commit()
        self.limits = []
        self.bodies = []
        source = p.SourcePlan('fixture', 'https://source.invalid/list')
        self.resolve = self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[source]))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.stream))
        self.worker = jobrunner.JobRunner(home, collect=self.collect_segment)

    @asynccontextmanager
    async def stream(self, client, url, *args, **kwargs):
        body = SECOND if self.bodies else FIRST
        self.bodies.append(body)
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    async def collect_segment(self, conn, urls, inputs, **options):
        self.limits.append((options['max_items'], options['max_requests'], options['max_bytes']))
        report = await p.collect(conn, urls, inputs, **options)
        if len(self.limits) == 1:
            # Pause after the first response has been stored, before the
            # worker finishes the job and writes the execution checkpoint.
            jobs.JobStore(conn).pause(self.job.id)
        return report

    def pause_after_first(self, *, items=3, requests=4, size=1024):
        self.budget = dict(max_items=items, max_requests=requests, max_bytes=size)
        scope = jobs.Scope(self.group, 'unprofiled', 1, budgets=self.budget)
        self.job = self.store.submit('collect', scope)
        report, = self.worker.run_pending()
        self.assertEqual((report['job_id'], report['state']), (self.job.id, 'paused'), report)
        self.assertEqual(self.limits, [(items, requests, size)])
        self.assertEqual(self.bodies, [FIRST])
        self.first = first = self.store.checkpoint(self.job.id, 'execution')['state']
        self.assertEqual((first['added'], first['requests'], first['bytes']), (2, 1, len(FIRST)))
        self.assertEqual((first['collection_before'], first['collection_size']), (1, 3))

    def resume(self):
        self.store.resume(self.job.id)
        report, = self.worker.run_pending()
        self.assertEqual(report['job_id'], self.job.id)
        return report

    def assert_totals(self, report, *, added, members):
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.wb.conn, self.group)], members)
        requests, size = len(self.bodies), sum(map(len, self.bodies))
        saved = self.store.checkpoint(self.job.id, 'execution')['state']
        for state in (report['result'], saved):
            self.assertEqual((state.get('added'), state['requests'], state['bytes']), (added, requests, size))
            self.assertEqual((state['collection_before'], state['collection_size']), (1, len(members)))
            remaining = state['budget_remaining']
            self.assertEqual((remaining['items'], remaining['requests'], remaining['bytes']),
                             (self.budget['max_items'] - added, self.budget['max_requests'] - requests,
                              self.budget['max_bytes'] - size))
        self.assertEqual(self.first['budget_remaining']['items'], self.budget['max_items'] - 2)

    def test_resume_only_spends_the_remaining_membership_and_transport_allowances(self):
        self.pause_after_first()
        # A concurrent manual addition changes the live size, not this job's cost.
        add_candidate(self.wb.conn, MANUAL, collection_id=self.group)
        self.wb.conn.commit()
        report = self.resume()
        self.assertEqual(self.limits, [(3, 4, 1024), (1, 3, 1024 - len(FIRST))])
        self.assertEqual(self.bodies, [FIRST, SECOND])
        self.assert_totals(report, added=3, members=[A, B, C, D, MANUAL])

    def check_exhausted(self, **limits):
        self.pause_after_first(**limits)
        self.resolve.reset_mock()
        report = self.resume()
        self.resolve.assert_not_called()
        self.assertEqual(len(self.limits), 1)
        self.assertEqual(self.bodies, [FIRST])
        self.assertEqual(report['state'], 'partial')
        self.assert_totals(report, added=2, members=[A, B, C])

    def test_spent_item_budget_prevents_reopening_sources(self):
        self.check_exhausted(items=2)

    def test_spent_request_budget_preserves_membership_progress(self):
        self.check_exhausted(requests=1)

    def test_spent_byte_budget_preserves_membership_progress(self):
        self.check_exhausted(size=len(FIRST))
