"""One CLI run deadline includes the interval before the first feed is ready."""
import asyncio
from contextlib import asynccontextmanager
import json
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import store as jobs, run_stream
from proxy_workbench.proxies.checks import engine
from tests.proxies.checks import test_api_run_overlap as api_case, test_cli_resume_collection as resume


class FirstFeedDeadline(unittest.TestCase):
    setUp = resume.ResumeCollection.setUp
    cli = resume.ResumeCollection.cli
    sources = resume.ResumeCollection.sources
    feed = resume.ResumeCollection.feed
    client = resume.ResumeCollection.client

    def test_slow_initial_sources_cannot_outlive_deadline_and_start_late_probes(self):
        self.check_initial('--check-as-collected')

    def test_sequential_run_uses_the_same_deadline_for_source_and_check_stages(self):
        self.check_initial()

    def check_initial(self, *mode):
        cancelled = []

        @asynccontextmanager
        async def stalled(client, url, *args, **kwargs):
            self.feeds.append(url)
            try:
                await asyncio.sleep(.5)
            except asyncio.CancelledError:
                cancelled.append(url)
                raise
            yield httpx.Response(200, content=(resume.A + '\n').encode(), request=httpx.Request('GET', url))

        with patch.object(engine, '_source_stream', stalled):
            progress = self.cli(*mode, '--deadline', '0.05')
        self.assertEqual(self.hits, [])
        self.assertCountEqual(cancelled, self.feeds)
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')
        self.assertEqual((progress['checked'], progress['pending'], progress['requests'], progress['bytes']),
                         (0, 0, 0, 0))
        report = json.loads((self.home / 'sources-report.json').read_text())
        self.assertEqual(report['budget']['requests'], len(self.feeds))
        self.assertEqual(report['added'], 0)
        self.assertFalse(self.conn.execute('SELECT 1 FROM source_state WHERE consecutive_failures>0').fetchone())
        self.assertFalse(self.conn.execute("SELECT 1 FROM checkpoint WHERE name='cli_resume'").fetchone())

    def test_sequential_timeout_keeps_a_committed_list_but_does_not_probe_it(self):
        @asynccontextmanager
        async def two_lists(client, url, *args, **kwargs):
            self.feeds.append(url)
            if url == resume.SLOW:
                await asyncio.sleep(.5)
            body = (self.rows[url][0] + '\n').encode()
            yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

        with patch.object(engine, '_source_stream', two_lists):
            progress = self.cli('--deadline', '0.08')
        self.assertEqual(self.hits, [])
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')
        self.assertEqual((progress['checked'], progress['pending'], progress['scope_candidates']), (0, 1, 1))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)
        self.assertEqual([r[0] for r in self.conn.execute('SELECT proxy FROM candidates')], [resume.A])

    def expired_deadline_clock(self, step=0.001):
        # Windows Python 3.11/3.12 time.monotonic() ticks at ~15.6 ms, so a 1 ns
        # deadline can appear unexpired until the next tick; advance deterministically.
        base = time.monotonic()
        calls = 0

        def clock():
            nonlocal calls
            calls += 1
            return base + calls * step

        return patch.object(time, 'monotonic', side_effect=clock)

    def test_expired_before_first_dispatch_never_starts_an_external_read(self):
        with self.expired_deadline_clock():
            progress = self.cli('--check-as-collected', '--deadline', '0.000000001')
        self.assertEqual((self.feeds, self.hits), ([], []))
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')
        self.assertEqual((progress['checked'], progress['pending']), (0, 0))

    def _offset_clock(self):
        real = time.monotonic
        offset = [0.0]
        return offset, patch.object(time, 'monotonic', lambda: real() + offset[0])

    def test_interruption_before_first_row_does_not_refund_elapsed_time(self):
        offset, clock = self._offset_clock()

        @asynccontextmanager
        async def hold(client, url, *args, **kwargs):
            self.feeds.append(url)
            offset[0] += .25
            self.stop.touch()
            await asyncio.sleep(2)
            yield httpx.Response(200, content=(resume.A + '\n').encode(), request=httpx.Request('GET', url))

        with clock, patch.object(engine, '_source_stream', hold):
            self.cli('--check-as-collected', '--deadline', '1', interrupt='collect')
        store = jobs.JobStore(self.conn)
        original, = store.jobs()
        saved = store.checkpoint(original.id, 'cli_resume')['state']
        self.assertGreaterEqual(saved['cost']['seconds'], .19)
        saved['cost']['seconds'] = 1.0  # exactly exhausted at the last durable checkpoint
        store.save_checkpoint(original.id, 'cli_resume', saved)
        progress = self.cli('--check-as-collected', '--deadline', '1')
        self.assertEqual(self.hits, [])
        self.assertEqual(self.feeds, [])
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')
        self.assertEqual([job.id for job in store.jobs()], [original.id])

    def test_expired_after_partial_check_keeps_observations_and_the_original_job(self):
        self.cli('--deadline', '5', interrupt=resume.B)
        store = jobs.JobStore(self.conn)
        original, = store.jobs()
        saved = store.checkpoint(original.id, 'cli_resume')['state']
        saved['cost']['seconds'] = 5.0
        store.save_checkpoint(original.id, 'cli_resume', saved)
        progress = self.cli('--deadline', '5')
        self.assertEqual((self.feeds, self.hits), ([], []))
        self.assertEqual([job.id for job in store.jobs()], [original.id])
        self.assertEqual((progress['checked'], progress['passed'], progress['scope_candidates'],
                          progress['pending'], progress['requests']), (1, 1, 2, 1, 2))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')

    def test_expiry_during_synchronous_preparation_does_not_spend_transport(self):
        original = engine.country_resolver
        offset, clock = self._offset_clock()

        def delayed(*args, **kwargs):
            if 'job_id' in kwargs:
                offset[0] += .65
            return original(*args, **kwargs)

        with clock, patch.object(engine, 'country_resolver', delayed):
            progress = self.cli('--deadline', '.5')
        self.assertEqual(self.hits, [])
        self.assertEqual((progress['requests'], progress['checked'], progress['pending']), (0, 0, 2))
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')

    def test_no_judge_or_source_request_after_the_deadline(self):
        with patch.object(engine, 'detect_own_ips', return_value=()) as judge, self.expired_deadline_clock():
            progress = self.cli('--deadline', '0.000000001', '--judge-url', 'https://judge.invalid/')
        judge.assert_not_awaited()
        self.assertEqual((self.feeds, self.hits), ([], []))
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')

    def test_slow_source_setup_does_not_count_unsent_requests_as_failures(self):
        original = engine.record_source_identity
        offset, clock = self._offset_clock()

        def delayed(*args, **kwargs):
            offset[0] += .35
            return original(*args, **kwargs)

        with clock, patch.object(engine, 'record_source_identity', delayed):
            progress = self.cli('--check-as-collected', '--deadline', '.25')
        self.assertEqual((self.feeds, self.hits), ([], []))
        self.assertEqual(progress['stop_reason'], 'DEADLINE_EXCEEDED')
        report = json.loads((self.home / 'sources-report.json').read_text())
        self.assertEqual((report['budget']['requests'], report['budget']['bytes']), (0, 0))
        self.assertFalse(self.conn.execute('SELECT 1 FROM source_state WHERE consecutive_failures>0').fetchone())


class FirstFeedApiDeadline(unittest.TestCase):
    setUp = api_case.ApiRunOverlapTests.setUp
    post = api_case.ApiRunOverlapTests.post
    client = api_case.ApiRunOverlapTests.client
    execute = api_case.ApiRunOverlapTests.execute

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.reads.append(url)
        await asyncio.sleep(3)
        yield httpx.Response(200, content=(api_case.A + '\n').encode(), request=httpx.Request('GET', url))

    def test_before_first_arrival_both_readers_cancel_without_marking_addresses_bad(self):
        data = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture',
                         workers=1, max_seconds=1, check_as_collected=True, reuse_fresh=False)
        self.job = data['job_id']
        self.path = '/v1/jobs/' + self.job
        report = self.execute('partial')
        self.assertCountEqual(self.reads, [api_case.FAST, api_case.SLOW])
        self.assertEqual(self.checks, [])
        self.assertEqual(report['collect']['requests'], 2)
        self.assertEqual(report['stop_reason'], 'DEADLINE_EXCEEDED')
        self.assertEqual((report['checked'], report['pending'], report['requests']), (0, 0, 0))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)

    def test_api_delayed_start_never_opens_the_first_feed(self):
        data = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture',
                         workers=1, max_seconds=1, check_as_collected=True, reuse_fresh=False)
        self.job = data['job_id']
        self.path = '/v1/jobs/' + self.job
        execute = run_stream.RunStream.execute
        real = time.monotonic
        offset = [0.0]

        def delayed(stream):
            offset[0] += 1.05
            return execute(stream)

        with patch.object(time, 'monotonic', lambda: real() + offset[0]), \
                patch.object(run_stream.RunStream, 'execute', delayed):
            report = self.execute('partial')
        self.assertEqual((self.reads, self.checks), ([], []))
        self.assertEqual(report['collect']['requests'], 0)
        self.assertEqual(report['stop_reason'], 'DEADLINE_EXCEEDED')
