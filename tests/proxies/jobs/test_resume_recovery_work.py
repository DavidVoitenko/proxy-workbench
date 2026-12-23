"""Resumed collection work: finished lists stay finished across restarts.

Synthetic lists and loopback-free fakes only. Each case counts what a
resumed job actually reads and what it charges against the job's budget.
"""
import asyncio
from collections import Counter
from contextlib import asynccontextmanager
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import store_profile


class WorkerStopped(BaseException):
    """A process that dies between two commits."""


def body(index):
    return f'http://item{index}.invalid:8080\n'.encode()


class _Fixture(unittest.TestCase):
    feeds = 2

    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = self.wb.conn, self.wb.jobs()
        self.group = db.create_collection(self.conn, 'Selected')
        self.conn.commit()
        self.plans = [p.SourcePlan(f'feed-{i}', f'https://feed{i}.invalid/list') for i in range(self.feeds)]
        self.urls = {plan.url: index for index, plan in enumerate(self.plans)}
        self.calls, self.delivered = [], []
        self.enterContext(patch.object(p, 'resolve_collect_sources', lambda *a, **k: list(self.plans)))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.stream))

    @asynccontextmanager
    async def stream(self, client, url, *args, **kwargs):
        self.calls.append(url)
        await self.before_read(url)
        content = body(self.urls[url])
        yield httpx.Response(200, content=content, request=httpx.Request('GET', url))
        self.delivered.append(len(content))

    async def before_read(self, url):
        return None

    def members(self):
        return sorted(row[0] for row in p.collection_candidates(self.conn, self.group))

    def digests(self):
        denylist = p.load_local_denylist(self.home)
        return {p._feed_digest(plan, denylist): plan.url for plan in self.plans}


class RepeatedStops(_Fixture):
    """Several worker stops in a long list: never reopen a finished list."""

    feeds = 128

    def setUp(self):
        super().setUp()
        self.runner = None
        self.stop_after = None
        self.segment_reads = 0
        self.writes = Counter()
        put = jobs.JobStore._put_checkpoint

        def counting(store, conn, job_id, name, state, at=None):
            self.writes[name] += 1
            self.writes[name + ':bytes'] += len(jobs._canonical(state))
            return put(store, conn, job_id, name, state, at)

        self.enterContext(patch.object(jobs.JobStore, '_put_checkpoint', counting))

    async def before_read(self, url):
        if self.stop_after is not None and self.segment_reads >= self.stop_after:
            # The application closes: the shared worker stops this segment.
            self.runner._stop.set()
            await asyncio.Future()
        self.segment_reads += 1

    def test_three_stops_never_read_a_committed_list_again_and_charge_every_attempt(self):
        budget = dict(max_requests=500, max_bytes=1 << 20, max_items=500)
        job = self.store.submit('collect', jobs.Scope(self.group, 'unprofiled', 1, budgets=budget))
        names = self.digests()
        segments = []
        for index, stop_after in enumerate((35, 35, 35, None)):
            if index:
                self.store.resume(job.id)
            saved = (self.store.checkpoint(job.id, 'execution') or {}).get('state') or {}
            finished = {names[value] for value in saved.get('completed_feeds', ())}
            first = len(self.calls)
            self.writes.clear()
            self.segment_reads, self.stop_after = 0, stop_after
            self.runner = jobrunner.JobRunner(self.home)
            report, = self.runner.run_pending()
            self.assertEqual(report['state'], 'paused' if stop_after else 'succeeded', report)
            reads = self.calls[first:]
            # The resume cursor is the only proof of a committed list.
            self.assertFalse(finished & set(reads), (index, sorted(finished & set(reads))))
            snapshot = self.store.checkpoint(job.id, 'execution')['state']
            self.assertEqual(snapshot.get('sources_reused', 0), len(finished))
            self.assertEqual(len(finished), (0, 35, 70, 105)[index])
            segments.append((len(finished), len(reads), self.writes['execution']))

        saved = self.store.checkpoint(job.id, 'execution')['state']
        self.assertEqual(sorted(saved['completed_feeds']), sorted(names))
        self.assertEqual(self.members(), sorted(f'http://item{i}.invalid:8080' for i in range(self.feeds)))
        # Every attempt is charged once, including those interrupted mid-flight.
        self.assertEqual((saved['requests'], saved['bytes']), (len(self.calls), sum(self.delivered)))
        self.assertEqual((saved['added'], saved['sources_done'], saved['sources_total']),
                         (self.feeds, self.feeds, self.feeds))
        self.assertEqual(saved['budget_remaining']['requests'], budget['max_requests'] - len(self.calls))
        self.assertEqual(saved['budget_remaining']['items'], budget['max_items'] - self.feeds)
        # Only the lists that were in flight at a stop are read twice.
        repeated = sum(count - 1 for count in Counter(self.calls).values())
        self.assertEqual(repeated, len(self.calls) - self.feeds)
        self.assertLessEqual(repeated, 3 * 8)
        # A segment writes its checkpoint once per committed list, plus a
        # bounded number of control writes; resumed lists cost no commit.
        for done, reads, writes in segments:
            self.assertLessEqual(writes, (reads + 4), segments)
        self.assertEqual(segments[0][0], 0)
        self.assertEqual([done for done, *_ in segments], sorted(done for done, *_ in segments))


class SpentBudgetAfterLastList(_Fixture):
    """A restart after the final commit must not invent a budget stop."""

    def run_until_crash(self, budget, filters=None):
        job = self.store.submit('collect', jobs.Scope(self.group, 'unprofiled', 1, filters=filters or {},
                                                      budgets=budget))
        record = jobs.JobStore.record_execution
        crashed = []

        def die_once(store, *args, **kwargs):
            if not crashed:
                crashed.append(True)
                raise WorkerStopped
            return record(store, *args, **kwargs)

        with patch.object(jobs.JobStore, 'record_execution', die_once), self.assertRaises(WorkerStopped):
            jobrunner.JobRunner(self.home).run_pending()
        saved = self.store.checkpoint(job.id, 'execution')['state']
        self.assertEqual(len(saved['completed_feeds']), self.feeds)
        beat = self.store.checkpoint(job.id, 'heartbeat')['at']
        self.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        self.assertEqual(self.store.job(job.id).state, 'paused')
        return job, saved

    def check(self, filters=None, expected=('succeeded', None, None), **limits):
        budget = dict(dict(max_requests=50, max_bytes=1 << 20, max_items=50), **limits)
        # The same work without a crash sets the expected outcome.
        control = self.store.submit('collect', jobs.Scope(db.create_collection(self.conn, 'Control'), 'unprofiled', 1,
                                                          filters=filters or {}, budgets=budget))
        self.conn.commit()
        report, = jobrunner.JobRunner(self.home).run_pending()
        result = report['result']
        self.assertEqual(report['job_id'], control.id)
        self.assertEqual((report['state'], result.get('state'), result.get('stop_reason')), expected, result)
        self.calls.clear()
        self.delivered.clear()

        job, saved = self.run_until_crash(budget, filters)
        reads = list(self.calls)
        self.store.resume(job.id)
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(self.calls, reads)
        result = report['result']
        self.assertEqual((report['state'], result.get('state'), result.get('stop_reason')), expected, result)
        final = self.store.checkpoint(job.id, 'execution')['state']
        for key in ('requests', 'bytes', 'added', 'raw_rows', 'sources_done', 'sources_total', 'collection_before'):
            self.assertEqual(final[key], saved[key], key)
        self.assertEqual(final['budget_remaining']['requests'], budget['max_requests'] - len(reads))
        self.assertEqual(final['budget_remaining']['items'], budget['max_items'] - self.feeds)

    def test_exact_request_budget(self):
        self.check(max_requests=self.feeds)

    def test_exact_item_budget(self):
        self.check(max_items=self.feeds)

    def test_exact_byte_budget(self):
        self.check(max_bytes=sum(len(body(i)) for i in range(self.feeds)))

    def test_exact_request_budget_short_of_a_search_goal(self):
        self.check(dict(want=5), ('partial', 'partial', 'want_short_endpoint'), max_requests=self.feeds)

    def test_unfinished_list_still_reports_the_budget_stop(self):
        budget = dict(max_requests=self.feeds, max_bytes=1 << 20, max_items=50)
        job, saved = self.run_until_crash(budget)
        # One more list appears in the plan after the crash: it is unread.
        self.plans.append(p.SourcePlan('feed-late', 'https://late.invalid/list'))
        self.store.resume(job.id)
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(len(self.calls), self.feeds)
        self.assertEqual((report['state'], report['result']['stop_reason']), ('partial', 'E_LIMIT_BUDGET'))


class RunSealAfterSpentBudget(_Fixture):
    """The check phase of a run inherits an honest collection summary."""

    def setUp(self):
        super().setUp()
        config = p.validate_targets([dict(url='https://service.invalid/', contains='ok')],
                                    SimpleNamespace(attempts=1, timeout=2, max_bytes=128))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.checks = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            self.checks.append(proxy)
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def post(self, path, **body):
        response = self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': path.split('/')[-1], 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertIn(response.status_code, (200, 202), response.json())
        return response.json()

    def execute(self, expected):
        report, = jobrunner.JobRunner(self.home).run_pending()
        detail = get(self.api, self.path, key=ADMIN.key_id, query='progress=true').json()
        self.assertEqual((report['state'], detail['state']), (expected, expected), (report, detail))
        self.assertNotIn('completed_feeds', json.dumps([report, detail]))
        return detail

    def test_lost_seal_with_an_exact_request_budget_keeps_the_complete_summary(self):
        data = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture', max_seconds=10,
                         collect_budget=dict(max_items=10, max_requests=self.feeds, max_bytes=1024),
                         budget=dict(max_requests=7), workers=1)
        self.job, self.path = data['job_id'], '/v1/jobs/' + data['job_id']
        self.conn.execute("""
            CREATE TRIGGER lose_queue BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE(ABORT, 'lost queue'); END
        """)
        paused = self.execute('paused')
        summary = paused['collect']
        self.assertEqual((summary['requests'], summary['sources_done'], summary['budget_remaining']['requests']),
                         (self.feeds, self.feeds, 0))
        self.assertNotIn('stop_reason', summary)
        self.conn.execute('DROP TRIGGER lose_queue')
        self.post(self.path + '/resume')
        final = self.execute('succeeded')
        self.assertEqual(final['collect'], summary)
        self.assertEqual(len(self.calls), self.feeds)
        self.assertEqual(sorted(self.checks), self.members())
        self.assertTrue(self.store.checkpoint(self.job, 'collection')['state']['queue_ready'])


if __name__ == '__main__':
    unittest.main()
