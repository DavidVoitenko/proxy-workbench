"""Loopback queue snapshots and result cursors while a writer commits observations."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
from io import StringIO
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, job_reads as api_job_reads, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import add_candidate, store_result


class ProgressHTTP(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(self.home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)
        reader = apiv1.Principal('reader', collections=(self.scope.collection_id,),
                                 permissions=frozenset({'jobs.read', 'read.results', 'read.results.detail'}))
        with (patch.object(api, 'LegacyKeyStore', return_value=FakeKeys([reader])),
              patch.object(api, 'key_manager', return_value=None)):
            self.server = api.make_api_server(self.home, port=0)
        self.service = self.server.workbench_service
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def prepare(self, count):
        with self.store._write():
            self.addresses = [f'http://192.0.2.1:{10000+i}' for i in range(count)]
            self.ends = [add_candidate(self.conn, addr) for addr in self.addresses]
            self.conn.executemany("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                                  ((e, e) for e in self.ends))
            self.store.create_job('check', self.scope, map(jobs.QueueItem, self.ends), job_id='main')
            self.store.queue('main')
            self.store.start('main')

    def complete(self, first, last):
        with self.store._write():
            batch = []
            for index in range(first, last):
                end = self.ends[index]
                row = store_result(self.conn, ('fixture', self.addresses[index],
                                               dict(check_passed=True, checked_at=100, valid_until=200)),
                                   job_id='main')
                self.conn.execute("INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,"
                                  "profile_id,profile_revision,started_at,verdict) "
                                  "VALUES (?,'main',?,?,1,'fixture',1,100,?)", (end, end, end, json.dumps(row)))
                batch.append((end, 'done', end, None))
            self.store.finish_scan_batch('main', batch)

    def poll(self, ids='main,missing'):
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)) as client:
            client.request('GET', '/v1/jobs/progress?ids=' + ids, headers={'Authorization': 'Bearer reader'})
            response = client.getresponse()
            raw = response.read()
        self.assertEqual(response.status, 200, raw[:200])
        page = json.loads(raw)
        self.assertEqual([item['id'] for item in page['items']], ids.split(','))
        self.assertEqual(page['visible'], 2 if 'peer' in ids else 1)
        self.assertEqual(page['totals']['total'], sum(row['progress']['total'] for row in page['items']
                                                      if row['status'] == 200))
        return next(item['progress'] for item in page['items'] if item['status'] == 200)

    def test_concurrent_commits_never_mix_counts_and_event_positions(self):
        self.prepare(12)
        seq = self.store.last_seq('main')
        gate = threading.Barrier(5, timeout=5)

        def watch(ids):
            for i in range(12):
                gate.wait()
                counts = self.poll(ids)
                self.assertIn(counts['finished'], (i, i + 1))
                self.assertEqual(counts['last_seq'], seq + 2 * counts['finished'])
                self.assertEqual(counts['unfinished'] + counts['finished'], 12)

        with ThreadPoolExecutor(4) as threads:
            clients = [threads.submit(watch, ids) for ids in ('main,missing', 'missing,main', 'main', 'main')]
            for i in range(12):
                gate.wait()
                self.complete(i, i + 1)
            for future in clients:
                future.result()
        self.assertEqual(self.poll()['finished'], 12)
        self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)

    def test_subset_uses_only_its_own_rows_from_an_active_count(self):
        self.prepare(3)
        self.store.create_job('check', self.scope, [jobs.QueueItem('extra')], job_id='peer')
        ready, joined, release = threading.Event(), threading.Event(), threading.Event()
        read = jobs.JobStore.progress_many

        class WaitingReader(Future):
            def result(self, *args, **kwargs):
                joined.set()
                return super().result(*args, **kwargs)

        def hold(store, ids, **kwargs):
            result = read(store, ids, **kwargs)
            if 'peer' in ids:
                ready.set()
                self.assertTrue(release.wait(5))
            return result

        with (patch.object(api_job_reads, 'Future', WaitingReader),
              patch.object(jobs.JobStore, 'progress_many', hold), ThreadPoolExecutor(2) as pool):
            first = pool.submit(self.poll, 'main,peer,missing')
            try:
                self.assertTrue(ready.wait(5))
                second = pool.submit(self.poll, 'missing,main')
                self.assertTrue(joined.wait(5))
                self.complete(0, 1)
                self.assertEqual(self.poll()['finished'], 1)
            finally:
                release.set()
            self.assertEqual(second.result(), first.result())
            self.assertEqual(second.result()['finished'], 0)

    def test_late_poll_reuses_reader_and_skips_a_large_finished_range(self):
        self.prepare(128)
        self.conn.execute("""WITH RECURSIVE seq(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM seq WHERE i<30000)
            INSERT INTO job_item(job_id,item_id,endpoint_id,state) SELECT 'main',i,i,'done' FROM seq""")
        self.conn.commit()
        self.assertEqual(self.poll()['finished'], 30000)
        reader = self.service._idle_stream_reader[1]
        ticks = []
        reader.set_progress_handler(lambda: ticks.append(1), 100)
        self.addCleanup(reader.set_progress_handler, None, 0)
        with patch.object(self.service, 'connection', side_effect=AssertionError('reopened')):
            for i in range(3):
                self.complete(i, i+1)
                ticks.clear()
                counts = self.poll()
                self.assertEqual((counts['finished'], counts['unfinished']), (30001 + i, 127 - i))
                self.assertLess(len(ticks), 100)
                self.assertFalse(reader.in_transaction)
        # Removal of the midpoint changes only the choice of range to count.
        self.conn.execute('DELETE FROM job_item WHERE rowid IN (15064,15065)')
        self.conn.commit()
        self.assertEqual(self.poll()['finished'], 30001)

    def test_cli_restart_during_pause_and_resume_after_a_full_page(self):
        self.prepare(132)
        self.complete(0, 65)
        self.store.pause('main')
        cursor = self.home / 'progress.cursor'

        def watch(limit, status):
            output, error = StringIO(), StringIO()
            with (patch.dict(os.environ, PROXY_WORKBENCH_KEY='reader'),
                  redirect_stdout(output), redirect_stderr(error)):
                result = __main__.main(['watch-jobs', '--job', 'main', '--api-port', str(self.server.server_port),
                                        '--max-events', str(limit), '--wait-s', '1', '--max-seconds', '5',
                                        '--format', 'jsonl', '--resume', str(cursor)])
            self.assertEqual(result, status, error.getvalue())
            self.assertNotIn('192.0.2.', output.getvalue() + error.getvalue() + cursor.read_text())
            return [json.loads(line)['seq'] for line in output.getvalue().splitlines()]

        before = watch(64, 3)
        self.assertEqual(len(before), 64)
        send = httpx.AsyncClient.send
        renewed = []

        async def resume(client, request, **kwargs):
            if request.url.path == '/v1/jobs/progress' and 'if-none-match' in request.headers:
                self.assertEqual(request.url.params['wait_s'], '1')
                renewed.append(True)
                self.store.resume('main')
                self.store.start('main')
                self.complete(65, 132)
                self.store.finish('main')
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', resume):
            after = watch(100, 0)
        self.assertEqual(renewed, [True])
        self.assertEqual(before + after,
                         [e.seq for e in self.store.events('main', limit=500) if e.type == 'item.verdict'])
        self.assertEqual(watch(100, 0), [])

    def test_summary_sees_a_saved_txt_prefix_without_any_queue_event(self):
        scope = jobs.Scope(self.scope.collection_id, 'fixture', 1, filters={
            'local_inputs': [('private-input', 240, 'a' * 64, False)], 'staged_candidates': [10]})
        job = self.store.start(self.store.submit('run', scope).id)
        send = httpx.AsyncClient.send
        requests = []

        async def advance(client, request, **kwargs):
            self.assertEqual(request.url.path, '/v1/jobs/progress')
            requests.append(request)
            if len(requests) == 2:
                state = dict(bytes=120, raw_rows=5, inputs_total=1, inputs_done=0,
                             input_prefix=dict(index=1, offset=120, rows=5, digest='b' * 64))
                self.store.save_checkpoint(job.id, 'collection', state, emit=False)
            elif len(requests) == 3:
                self.store.cancel(job.id)
            return await send(client, request, **kwargs)

        output, error = StringIO(), StringIO()
        with (patch.dict(os.environ, PROXY_WORKBENCH_KEY='reader'), redirect_stdout(output),
              redirect_stderr(error), patch.object(httpx.AsyncClient, 'send', advance)):
            result = __main__.main(['watch-jobs', '--job', job.id, '--api-port', str(self.server.server_port),
                                    '--max-requests', '3', '--wait-s', '1', '--max-seconds', '5'])
        self.assertEqual(result, 0, error.getvalue())
        first, changed, last = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(first['last_seq'], changed['last_seq'])
        self.assertEqual(first['staged']['bytes_remaining'], 240)
        self.assertEqual(changed['staged']['current']['candidates_remaining'], 5)
        self.assertEqual(last['state'], 'cancelled')
        for field in ('private-input', 'digest', 'a' * 64, 'b' * 64):
            self.assertNotIn(field, output.getvalue())
