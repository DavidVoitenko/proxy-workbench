"""Resuming a local pipeline must not reopen an already consumed input."""
import asyncio
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import pipeline as pl
from tests.proxies.checks import test_cli_resume_collection as cli
from tests.proxies.checks import test_pipeline_support as support
from tests.support.offline_guard import offline_network


class ResumeSourceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.endpoints = pl.synthetic_endpoints(5)
        self.calls = []
        self.reads = []

    def pipeline(self, sources, *, pause=(), **options):
        async def measure(item, *, stage, limit):
            self.calls.append((item.endpoint, item.source_id))
            if len(self.calls) in pause:
                engine.control.pause()
            return pl.StageOutcome(stage, True, requests=1)

        engine = pl.Pipeline(support.config(
            sources, pl.Runners(basic=measure),
            budgets=pl.Budgets(max_inflight=1, max_items=5), **options))
        return engine

    async def test_twice_paused_after_eof_replays_pending_in_source_order(self):
        values = self.endpoints[::-1]
        sources = [support.chunk_source('a', values[:3], calls=self.reads),
                   support.chunk_source('b', values[2:], calls=self.reads)]
        engine = self.pipeline(sources, pause=(1, 3))
        first = await engine.run()
        self.assertTrue(first.feed_complete)
        self.assertEqual(first.state, 'paused')
        reads = self.reads.copy()
        engine.control.resume()
        second = await engine.run()
        self.assertEqual((second.state, second.remaining), ('paused', tuple(sorted(values[3:]))))
        engine.control.resume()
        last = await engine.run()
        self.assertEqual((last.state, last.remaining), ('complete', ()))
        self.assertEqual(self.calls, list(zip(values, 'aaabb')))
        self.assertEqual(self.reads, reads)
        self.assertEqual((last.counters.sources_read, last.counters.source_bytes), (2, sum(reads)))
        self.assertEqual((first.resources.requests, second.resources.requests, last.resources.requests), (1, 2, 2))

    async def test_stream_error_reopens_only_the_incomplete_input_even_with_same_id(self):
        a, b, c = self.endpoints[:3]
        attempts = []

        async def broken():
            attempts.append(1)
            yield (b + '\n').encode()
            if len(attempts) == 1:
                raise OSError()
            yield (c + '\n').encode()

        engine = self.pipeline([support.chunk_source('id', [a], calls=self.reads), pl.SourceSpec('id', broken)])
        self.assertEqual((await engine.run()).state, 'partial')
        self.assertEqual((await engine.run()).state, 'complete')
        self.assertEqual(len(attempts), 2)
        self.assertEqual(len(self.reads), 1)
        self.assertEqual([item for item, _ in self.calls], [a, b, c])

    async def test_document_interrupted_while_enqueuing_after_eof_is_read_again(self):
        engine = self.pipeline([support.chunk_source('doc', self.endpoints, calls=self.reads)],
                               pause=(1,), parse_streaming=False)
        engine.config = replace(engine.config, budgets=pl.Budgets(max_inflight=1, max_queue_items=1))
        first = await engine.run()
        self.assertEqual((first.state, first.feed_complete), ('paused', False))
        reads = self.reads.copy()
        engine.control.resume()
        last = await engine.run()
        self.assertEqual((last.state, last.remaining), ('complete', ()))
        self.assertEqual(self.reads, reads * 2)
        self.assertEqual([item for item, _ in self.calls], list(self.endpoints))

    async def test_parser_error_is_not_a_completed_source(self):
        attempts = []

        def parse(data):
            attempts.append(data)
            if len(attempts) == 1:
                raise ValueError()
            return pl.parse_lines(data)

        engine = self.pipeline([support.chunk_source('doc', self.endpoints)],
                               pause=(1,), parse=parse)
        first = await engine.run()
        self.assertIn(pl.STAGE_PARSE, first.counters.stage_failures)
        engine.control.resume()
        self.assertEqual((await engine.run()).state, 'complete')
        self.assertCountEqual([item for item, _ in self.calls], self.endpoints)

    async def test_changed_plan_rechecks_inputs(self):
        a, b, c = self.endpoints[:3]
        engine = self.pipeline([support.chunk_source('id', [a, b])], pause=(1,))
        self.assertEqual((await engine.run()).state, 'paused')
        engine.config = replace(engine.config, sources=(support.chunk_source('id', [a, b, c]),))
        engine.control.resume()
        self.assertEqual((await engine.run()).state, 'complete')
        self.assertEqual([item for item, _ in self.calls], [a, b, c])

    async def test_cancelled_worker_does_not_strand_its_item(self):
        running = asyncio.Event()
        stopped = asyncio.Event()

        async def measure(item, *, stage, limit):
            running.set()
            await stopped.wait()
            self.calls.append(item.endpoint)
            return True

        engine = pl.Pipeline(support.config(
            [support.chunk_source('data', self.endpoints, calls=self.reads)], pl.Runners(basic=measure),
            budgets=pl.Budgets(max_inflight=1, max_items=5)))
        task = asyncio.create_task(engine.run())
        await asyncio.wait_for(running.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        reads = self.reads.copy()
        stopped.set()
        result = await engine.run()
        self.assertEqual((result.state, result.remaining), ('complete', ()))
        self.assertEqual(self.calls, list(self.endpoints))
        self.assertEqual(self.reads, reads)


class CliQueueTests(unittest.TestCase):
    def test_restart_excludes_original_queue_before_building_items(self):
        case = cli.ResumeCollection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.cli(interrupt=cli.B)
        returned = []
        original = cli.p.collection_queue

        def queue(*args, **kwargs):
            result = original(*args, **kwargs)
            returned.append(len(result))
            return result

        with patch.object(cli.p, 'collection_queue', queue):
            report = case.cli()
        self.assertEqual(case.feeds, [])
        self.assertEqual(case.hits, [cli.B])
        self.assertEqual((report['checked'], report['pending']), (2, 0))
        self.assertEqual(returned, [0])
