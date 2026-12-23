"""API recovery across a lost SQLite batch or a partially read list."""
import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import sqlite3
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


FIRST, SECOND = ('https://lists.invalid/private-' + name for name in ('one', 'two'))
A, B, C = [f'http://item{i}.invalid:8080' for i in range(3)]
BODY = {FIRST: (A + '\n').encode(), SECOND: (B + '\n' + C + '\n').encode()}
LIMITS = dict(max_items=3, max_requests=3, max_bytes=1024)


class WorkerStopped(BaseException):
    pass


class CheckpointRecovery(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.group = db.create_collection(self.conn, 'Selected')
        config = p.validate_targets([dict(url='https://service.invalid/', contains='ok')],
                                    SimpleNamespace(attempts=1, timeout=2, max_bytes=128))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.reads, self.checks = [], []
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[FIRST, SECOND]))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.reads.append(url)
        yield httpx.Response(200, content=BODY[url], request=httpx.Request('GET', url))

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

    def submit(self, kind='run', *, collect_budget=LIMITS):
        opts = (dict(collect_budget=collect_budget, budget=dict(max_requests=7), workers=1)
                if kind == 'run' else dict(budget=LIMITS))
        data = self.post('/v1/checks/' + kind, collection_id=self.group, profile_id='fixture', max_seconds=10, **opts)
        self.job = data['job_id']
        self.path = '/v1/jobs/' + self.job

    def execute(self, expected):
        report, = jobrunner.JobRunner(self.home).run_pending()
        detail = get(self.api, self.path, key=ADMIN.key_id, query='progress=true').json()
        self.assertEqual((report['state'], detail['state']), (expected, expected), (report, detail))
        for marker in ('completed_feeds', 'private-', '.invalid'):
            self.assertNotIn(marker, json.dumps([report, detail]))
        return detail

    def members(self):
        return [row[0] for row in p.collection_candidates(self.conn, self.group)]

    def assert_queue_recovery(self, action):
        # Leave room to download a list again so a lost cursor is observable.
        self.submit(collect_budget=dict(LIMITS, max_items=5))
        self.conn.execute(f"""
            CREATE TRIGGER lose_queue BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.queue_ready')=1
            BEGIN SELECT RAISE({action}, 'lost queue'); END
        """)
        paused = self.execute('paused')
        self.assertEqual(self.store.events(self.job, types=('job.state',))[-1].code, 'E_DATA_WRITE')
        self.assertEqual((paused['phase'], paused['progress']['total'], self.checks), ('collect', 0, []))
        self.assertCountEqual(self.members(), [A, B, C])
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertFalse(saved.get('queue_ready'))
        self.assertEqual(len(saved['completed_feeds']), 2)
        self.assertAlmostEqual(saved['seconds'] + saved['budget_remaining']['seconds'], 10)
        cost = sum(map(len, BODY.values()))
        summary = paused['collect']
        self.assertEqual((summary['requests'], summary['bytes'], summary['added']), (2, cost, 3))
        self.assertEqual(summary['budget_remaining'], dict(requests=1, bytes=1024 - cost, items=2))

        self.conn.execute('DROP TRIGGER lose_queue')
        self.post(self.path + '/resume')
        final = self.execute('succeeded')
        self.assertEqual((final['id'], final['phase'], final['collect']), (self.job, 'check', summary))
        self.assertEqual(final.get('sources_reused'), 2)
        sealed = self.store.checkpoint(self.job, 'collection')['state']
        self.assertTrue(sealed['queue_ready'])
        self.assertGreaterEqual(sealed['seconds'], saved['seconds'])
        self.assertEqual((final['progress']['total'], final['progress']['finished']), (3, 3))
        self.assertCountEqual(self.reads, [FIRST, SECOND])
        self.assertCountEqual(self.checks, [A, B, C])

    def test_abort_while_sealing_queue_keeps_collection_resumable(self):
        self.assert_queue_recovery('ABORT')

    def test_rollback_while_sealing_queue_keeps_collection_resumable(self):
        self.assert_queue_recovery('ROLLBACK')

    def test_worker_stop_after_rollback_does_not_mark_lost_feed_complete(self):
        self.submit()
        save = jobs.JobStore.save_checkpoint
        stopped = False

        def interrupt(store, job, name, state, **kwargs):
            nonlocal stopped
            if name == 'collection' and state['added'] == 3 and not stopped:
                stopped = True
                store._conn.rollback()
                raise WorkerStopped
            return save(store, job, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', interrupt), self.assertRaises(WorkerStopped):
            jobrunner.JobRunner(self.home).run_pending()
        self.assertTrue(stopped)
        self.assertEqual(self.members(), [A])
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual((saved['added'], len(saved['completed_feeds'])), (1, 1))
        self.assertFalse(saved.get('queue_ready'))
        beat = self.store.checkpoint(self.job, 'heartbeat')['at']
        self.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        self.post(self.path + '/resume')
        final = self.execute('succeeded')
        self.assertEqual(self.reads, [FIRST, SECOND, SECOND])
        self.assertCountEqual(self.members(), [A, B, C])
        self.assertCountEqual(self.checks, [A, B, C])
        self.assertEqual((final['collect']['added'], final['progress']['finished']), (3, 3))

    def test_sqlite_rollback_pauses_standalone_collection_and_retains_transport_cost(self):
        self.submit('collect')
        self.conn.execute("""
            CREATE TRIGGER lose_batch BEFORE INSERT ON checkpoint
            WHEN NEW.name='execution' AND (SELECT count(*) FROM membership)=3
            BEGIN SELECT RAISE(ROLLBACK, 'lost collection batch'); END
        """)
        paused = self.execute('paused')
        self.assertEqual(self.members(), [A])
        self.assertEqual((paused['added'], paused['requests'], paused['budget_remaining']['items']), (1, 2, 2))
        self.conn.execute('DROP TRIGGER lose_batch')
        self.post(self.path + '/resume')
        final = self.execute('succeeded')
        self.assertEqual(self.reads, [FIRST, SECOND, SECOND])
        self.assertCountEqual(self.members(), [A, B, C])
        self.assertEqual((final['added'], final['requests'], final['bytes']),
                         (3, 3, len(BODY[FIRST]) + 2 * len(BODY[SECOND])))

    def test_lost_check_batch_skips_the_committed_item_and_never_reopens_collection(self):
        self.submit()

        def wait_for_first_commit(proxy, config):
            async def answer(request):
                self.checks.append(proxy)
                if len(self.checks) == 2:
                    async with asyncio.timeout(2):
                        while not self.store.progress(self.job).finished:
                            await asyncio.sleep(.01)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        self.conn.execute("""
            CREATE TRIGGER lose_batch BEFORE INSERT ON checkpoint
            WHEN NEW.name='execution' AND (SELECT count(*) FROM observations)>1
            BEGIN SELECT RAISE(ROLLBACK, 'lost check batch'); END
        """)
        with patch.object(p, 'proxy_client', wait_for_first_commit):
            paused = self.execute('paused')
        self.assertEqual((paused['phase'], paused['progress']['finished'], paused['checked']), ('check', 1, 1))
        self.assertEqual(paused['requests'], len(self.checks))
        first = self.checks[0]
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        self.conn.execute('DROP TRIGGER lose_batch')
        self.post(self.path + '/resume')
        before = len(self.checks)
        final = self.execute('succeeded')
        self.assertEqual(self.reads, [FIRST, SECOND])
        self.assertCountEqual([first, *self.checks[before:]], [A, B, C])
        self.assertEqual((final['requests'], final['checked']), (len(self.checks), 3))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 3)

    def test_interruption_mid_response_charges_prefix_and_retries_only_unfinished_list(self):
        self.submit()
        prefix = BODY[SECOND].splitlines(keepends=True)[0] + b'http://item'

        async def chunks():
            yield prefix
            self.post(self.path + '/pause')
            await asyncio.Future()

        @asynccontextmanager
        async def interrupted(client, url, *args, **kwargs):
            if url == SECOND:
                self.reads.append(url)
                yield httpx.Response(200, content=chunks(), request=httpx.Request('GET', url))
            else:
                async with self.feed(client, url) as response:
                    yield response

        with patch.object(p, '_source_stream', interrupted):
            paused = self.execute('paused')
        self.assertEqual((self.members(), self.checks), ([A], []))
        cost = len(BODY[FIRST]) + len(prefix)
        self.assertEqual((paused['collect']['requests'], paused['collect']['bytes']), (2, cost))
        self.post(self.path + '/resume')
        final = self.execute('succeeded')
        self.assertEqual(self.reads, [FIRST, SECOND, SECOND])
        self.assertCountEqual(self.members(), [A, B, C])
        self.assertCountEqual(self.checks, [A, B, C])
        self.assertEqual((final['collect']['requests'], final['collect']['bytes']), (3, cost + len(BODY[SECOND])))

    def test_partial_content_does_not_close_source(self):
        self.submit()
        prefix = BODY[SECOND].splitlines(keepends=True)[0]

        @asynccontextmanager
        async def partial(client, url, *args, **kwargs):
            if url == SECOND:
                self.reads.append(url)
                self.post(self.path + '/pause')
                yield httpx.Response(206, content=prefix, headers={'ETag': '"prefix"'},
                                     request=httpx.Request('GET', url))
            else:
                async with self.feed(client, url) as response:
                    yield response

        with patch.object(p, '_source_stream', partial):
            self.execute('paused')
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual(len(saved['completed_feeds']), 1)
        self.post(self.path + '/resume')

        @asynccontextmanager
        async def conditional(client, url, *args, **kwargs):
            if (kwargs.get('headers') or {}).get('If-None-Match') == '"prefix"':
                self.reads.append(url)
                yield httpx.Response(304, request=httpx.Request('GET', url))
            else:
                async with self.feed(client, url) as response:
                    yield response

        with patch.object(p, '_source_stream', conditional):
            final = self.execute('succeeded')
        self.assertEqual(self.reads, [FIRST, SECOND, SECOND])
        self.assertCountEqual(self.members(), [A, B, C])
        self.assertCountEqual(self.checks, [A, B, C])
        self.assertEqual(final['collect']['added'], 3)

    def test_persistent_write_error_leaves_no_uncheckpointed_members_on_close(self):
        self.submit()
        self.conn.execute("""
            CREATE TRIGGER always_fail BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection'
            BEGIN SELECT RAISE(ABORT, 'no checkpoint writes'); END
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(self.members(), [])
        self.assertIsNone(self.store.checkpoint(self.job, 'collection'))
        self.assertEqual(self.store.job(self.job).state, 'running')
        self.assertEqual(self.checks, [])

    def test_range_cannot_replace_good_generation_or_validate_a_legacy_range(self):
        plan = p.SourcePlan('fixture-list', SECOND)
        requests = []

        def fetch(status, tag):
            @asynccontextmanager
            async def stream(client, url, *args, **kwargs):
                requests.append(kwargs.get('headers') or {})
                body = BODY[url] if status == 200 else BODY[url].splitlines(keepends=True)[0]
                yield httpx.Response(status, content=body, headers={'ETag': tag}, request=httpx.Request('GET', url))

            with patch.object(p, '_source_stream', stream):
                return asyncio.run(p.collect(self.conn, [plan], [], quiet=True))['sources'][0]

        first = fetch(200, '"full"')
        partial = fetch(206, '"prefix"')
        self.assertEqual((partial['outcome'], partial['generation_id']), ('partial', None))
        self.assertEqual(p.stored_generation(self.conn, plan.source_id)['generation_id'], first['generation_id'])
        self.assertEqual(p._source_state_row(self.conn, plan.source_id)['etag'], '"full"')
        # Simulate a generation marked good by an older worker after HTTP 206.
        self.conn.execute('UPDATE source_observation SET status=206 WHERE id=?', (first['observation_id'],))
        self.conn.commit()
        self.assertIsNone(p.stored_generation(self.conn, plan.source_id))
        fetch(200, '"fresh"')
        self.assertEqual(requests, [{}, {'If-None-Match': '"full"'}, {}])
