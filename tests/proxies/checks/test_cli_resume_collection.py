"""Offline restarts of both CLI collection / check pipelines."""
import asyncio
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.offline_guard import offline_network


A, B, C = [f'http://192.0.2.{i}:8080' for i in range(1, 4)]
FAST, SLOW, REPLACED = [f'https://{name}.invalid/private-list' for name in ('fast', 'slow', 'changed')]


class ResumeCollection(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        offline = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, offline, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.stop = self.home / 'stop'
        self.progress = self.home / 'progress.json'
        self.feeds, self.hits = [], []
        self.first = FAST
        self.rows = {FAST: [A], SLOW: [B], REPLACED: [C]}
        self.wait_for = self.interrupt = None
        self.inflight = asyncio.Event()
        self.enterContext(patch.object(p, 'resolve_collect_sources', self.sources))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def sources(self, *args, **kwargs):
        return [p.SourcePlan('fast-list', self.first), p.SourcePlan('slow-list', SLOW)]

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.feeds.append(url)
        if url == SLOW:
            if self.wait_for:
                await asyncio.wait_for(self.inflight.wait(), 3)
            if self.interrupt == 'collect':
                self.stop.touch()
                await asyncio.wait_for(asyncio.Future(), 3)
        if url == REPLACED:
            self.assertNotIn('If-None-Match', kwargs.get('headers') or {})
        body = ('\n'.join(self.rows[url]) + '\n').encode()
        yield httpx.Response(200, content=body, headers={'ETag': '"one"'}, request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            self.hits.append(proxy)
            if self.wait_for == proxy:
                self.inflight.set()
            if self.interrupt == proxy:
                self.stop.touch()
                await asyncio.wait_for(asyncio.Future(), 3)
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def cli(self, *options, interrupt=None, wait_for=None, expected=0):
        self.stop.unlink(missing_ok=True)
        self.feeds.clear()
        self.hits.clear()
        self.interrupt, self.wait_for = interrupt, wait_for
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main([
                'run', '--data', str(self.home), '--url', 'https://service.invalid/health',
                '--attempts', '1', '--workers', '1', '--prefilter', '0', '--rate', '0', '--recheck',
                '--stop-file', str(self.stop), '--progress-file', str(self.progress), *options])
        self.assertEqual(code, 130 if interrupt else expected, output.getvalue())
        if expected == 2:
            self.assertIn('E_DATA_WRITE', output.getvalue())
        states = dict(self.conn.execute('SELECT id,state FROM job'))
        self.assertFalse(set(states.values()) & {'created', 'queued', 'running'}, states)
        if not code:
            self.assertNotIn('paused', states.values())
        for table in ('checkpoint', 'job', 'job_event'):
            saved = str(list(map(tuple, self.conn.execute('SELECT * FROM ' + table))))
            for private in ('.invalid', 'private-list', 'fast-list', '192.0.2.'):
                self.assertNotIn(private, saved)
        return json.loads(self.progress.read_bytes())

    def test_collection_stop_then_fresh_run(self):
        options = ('--collect-max-requests', '3')
        self.cli(*options, interrupt='collect')
        self.assertCountEqual(self.feeds, [FAST, SLOW])
        self.cli(*options)
        self.assertEqual(self.feeds, [SLOW])
        self.assertCountEqual(self.hits, [A, B])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)
        self.rows[FAST] = [C]
        self.cli(*options)
        self.assertCountEqual(self.feeds, [FAST, SLOW])
        self.assertCountEqual(self.hits, [A, B, C])

    def test_changed_plan_is_not_skipped(self):
        self.cli(interrupt='collect')
        self.first = REPLACED
        self.cli()
        self.assertCountEqual(self.feeds, [REPLACED, SLOW])
        self.assertCountEqual(self.hits, [A, B, C])

    def test_stop_in_sequential_check_reuses_queue(self):
        self.cli(interrupt=B)
        job, = self.conn.execute('SELECT id FROM job').fetchone()
        report = self.cli()
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.hits, [B])
        self.assertEqual((report['checked'], report['pending']), (2, 0))
        self.assertEqual(list(map(tuple, self.conn.execute('SELECT id,state FROM job'))), [(job, 'succeeded')])

    def test_arrival_after_queue_freeze_is_a_separate_batch(self):
        self.cli('--check-as-collected', wait_for=A, interrupt=A)
        job, = self.conn.execute('SELECT id FROM job').fetchone()
        self.assertEqual(self.conn.execute("SELECT count(*) FROM membership").fetchone()[0], 2)
        report = self.cli('--check-as-collected')
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.hits, [A, B])
        self.assertEqual((report['checked'], report['pending']), (2, 0))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 2)
        self.assertEqual(self.conn.execute('SELECT state FROM job WHERE id=?', (job,)).fetchone()[0], 'succeeded')

    def test_pause_between_batches_keeps_prior_success(self):
        options = ('--check-as-collected', '--want', '2')
        self.cli(*options, wait_for=A, interrupt='collect')
        self.assertEqual(self.hits, [A])
        report = self.cli(*options)
        self.assertEqual(self.feeds, [SLOW])
        self.assertEqual(self.hits, [B])
        self.assertEqual((report['checked'], report['found'], report['pending']), (2, 2, 0))

    def test_partial_feed_remains_retryable_after_interrupt(self):
        self.rows[FAST] = [A, C]
        options = ('--source-max-candidates', '1')
        self.cli(*options, interrupt='collect')
        self.rows[FAST] = [C]
        self.cli(*options)
        self.assertCountEqual(self.feeds, [FAST, SLOW])
        self.assertIn(C, self.hits)

    def test_spent_collection_budget_still_allows_checking(self):
        options = ('--collect-max-requests', '2')
        self.cli(*options, interrupt='collect')
        self.cli(*options)
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.hits, [A])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)

    def test_second_interrupt_during_later_batch(self):
        options = ('--check-as-collected', '--count-what', 'ip', '--want', '2')
        self.cli(*options, wait_for=A, interrupt=A)
        self.cli(*options, interrupt=B)
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.hits, [A, B])
        report = self.cli(*options)
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.hits, [B])
        self.assertEqual((report['checked'], report['found'], report['pending']), (2, 2, 0))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 2)

    def test_interrupted_request_counts_towards_remaining_check_limit(self):
        options = ('--max-requests', '2')
        self.cli(*options, interrupt=B)
        report = self.cli(*options)
        self.assertEqual(self.hits, [])
        self.assertEqual(self.feeds, [])
        self.assertEqual((report['checked'], report['pending'], report['requests']), (1, 1, 2))
        self.assertEqual(report['stop_reason'], 'E_LIMIT_BUDGET')

    def test_stale_running_queue_recovers_after_a_process_exit(self):
        self.cli('--check-as-collected', wait_for=A, interrupt=A)
        job, = self.conn.execute('SELECT id FROM job').fetchone()
        with p.Workbench(self.home, conn=self.conn) as workbench:
            store = workbench.jobs()
            store.resume(job)
            store.start(job)
        self.cli('--check-as-collected')
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.hits, [A, B])
        self.assertEqual(self.conn.execute('SELECT state FROM job WHERE id=?', (job,)).fetchone()[0], 'succeeded')

    def test_missing_input_does_not_create_an_empty_job(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main(['run', '--data', str(self.home), '--input', str(self.home / 'absent.txt'),
                                  '--url', 'https://service.invalid/health'])
        self.assertEqual(code, 2, output.getvalue())
        self.assertEqual(self.feeds, [])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)

    def lost_collection_batch(self, *extra, failure='ROLLBACK'):
        options = ('--collect-max-items', '2', '--collect-max-requests', '3', *extra)
        self.conn.execute(f"""
            CREATE TRIGGER lose_second_feed BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND (SELECT count(*) FROM membership)=2
            BEGIN SELECT RAISE({failure}, 'lost second feed'); END
        """)
        self.cli(*options, expected=2, wait_for=A if extra else None)
        self.assertEqual(self.feeds, [FAST, SLOW])
        self.assertEqual([row[0] for row in p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)], [A])

        def checkpoint():
            return json.loads(self.conn.execute(
                "SELECT state_json FROM checkpoint WHERE name='collection'").fetchone()[0])

        paused = checkpoint()
        size = len(A) + len(B) + 2
        self.assertEqual((paused['requests'], paused['bytes']), (2, size))
        self.assertEqual((paused['added'], len(paused['completed_feeds'])), (1, 1))
        self.conn.execute('DROP TRIGGER lose_second_feed')
        report = self.cli(*options)
        self.assertEqual(self.feeds, [SLOW])
        self.assertEqual((report['checked'], report['pending']), (2, 0))
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)], [A, B])
        self.assertCountEqual([row[0] for row in self.conn.execute('SELECT proxy FROM results')], [A, B])
        final = checkpoint()
        self.assertEqual((final['added'], final['requests'], final['bytes']), (2, 3, size + len(B) + 1))

    def test_collection_rollback_charges_transport_but_retries_lost_feed(self):
        self.lost_collection_batch()

    def test_overlapping_rollback_retries_lost_feed(self):
        self.lost_collection_batch('--check-as-collected')

    def test_statement_abort_does_not_commit_uncheckpointed_members(self):
        self.lost_collection_batch(failure='ABORT')

    def test_first_batch_rollback_preserves_cost_even_if_checkpoint_is_still_unwritable(self):
        options = ('--collect-max-items', '1', '--collect-max-requests', '2')
        self.conn.execute("""
            CREATE TRIGGER lose_first_feed BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection'
            BEGIN SELECT RAISE(ROLLBACK, 'collection writes unavailable'); END
        """)
        with patch.object(p, 'resolve_collect_sources', return_value=self.sources()[:1]):
            self.cli(*options, expected=2)
            self.assertEqual(self.feeds, [FAST])
            self.assertEqual(list(p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)), [])
            self.assertEqual([row[0] for row in self.conn.execute('SELECT state FROM job')], ['paused'])
            self.conn.execute('DROP TRIGGER lose_first_feed')
            self.cli(*options)
        self.assertEqual(self.feeds, [FAST])
        self.assertEqual(self.hits, [A])
        saved = json.loads(self.conn.execute(
            "SELECT state_json FROM checkpoint WHERE name='collection'").fetchone()[0])
        self.assertEqual((saved['added'], saved['requests'], saved['bytes']), (1, 2, 2 * (len(A) + 1)))
