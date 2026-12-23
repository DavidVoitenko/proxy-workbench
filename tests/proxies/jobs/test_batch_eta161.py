"""One scoped, conditional progress read for a group of live run forecasts."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
import os
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs, run_inputs, watch as watch_jobs
from tests.proxies.jobs import test_progress_etag168 as loopback


class BatchForecast(unittest.TestCase):
    setUp = loopback.ProgressValidators.setUp
    poll = loopback.ProgressValidators.poll

    def staged(self):
        self.store.pause(self.job)
        scope = jobs.Scope('mine', 'fixture', 1, filters=dict(
            local_inputs=[('private-input', 240, 'a' * 64, False)], staged_candidates=[10],
            check_as_collected=True, reuse_fresh=False, collect_budget=dict(max_bytes=300)))
        key = self.store.start(self.store.submit('run', scope).id).id
        self.sample = dict(seconds=4, bytes=180, raw_rows=9, sources_total=0, sources_done=0,
                           budget_remaining=dict(bytes=120),
                           input_prefix=dict(index=1, rows=5, offset=120, digest='b' * 64))
        self.store.save_checkpoint(key, 'collection', self.sample, emit=False)
        return key

    def check(self):
        self.store.finish_scan_batch(self.job, [(str(i), 'done', f'obs-{i}', None) for i in range(3)])
        with self.store._write():
            self.store._put_checkpoint(self.conn, self.job, 'run_counts', dict(new_checks=2, reused_checks=1))
        self.execution = dict(checked=3, found=1, pending=1997, seconds=4, queue_seq=self.store.last_seq(self.job))
        self.store.save_checkpoint(self.job, 'execution', self.execution, emit=False)

    def test_scoped_mixed_selection_and_unchanged_default(self):
        self.check()
        staged = self.staged()
        other = self.store.submit('check', jobs.Scope('mine', 'fixture', 1)).id
        hidden = self.store.submit('run', jobs.Scope('mine', 'fixture', 1, filters={'pool_id': 'two'})).id
        foreign = self.store.submit('run', jobs.Scope('other', 'fixture', 1)).id
        ids = [staged, other, self.job, hidden, 'missing', foreign]
        query = '/v1/jobs/progress?ids=' + ','.join(ids)
        with patch.object(jobs.JobStore, 'eta_progress', side_effect=AssertionError('unexpected forecast')):
            plain = self.poll(query)
            self.assertEqual(self.poll(query + '&eta=false').content, plain.content)
        with patch.object(run_inputs, '_read', side_effect=AssertionError('unexpected file read')):
            response = self.poll(query + '&eta=true', plain.headers['etag'])
        page = response.json()
        self.assertEqual([row['id'] for row in page['items']], ids)
        self.assertEqual(page['visible'], 3)
        txt, check, run, *unavailable = page['items']
        self.assertNotIn('eta', check)
        for row in unavailable:
            self.assertEqual(row, dict(id=row['id'], status=404, code='E_STATE_NOT_FOUND'))
        for marker in ('private-input', 'a' * 64, 'b' * 64, 'input_prefix', 'obs-'):
            self.assertNotIn(marker, response.text)
        self.assertEqual(txt['eta']['staged']['eta_read_s'], 4)
        self.assertEqual(txt['eta']['eta_queue_reason'], 'collecting')
        self.assertEqual(run['eta']['eta_goal_reason'], 'paused')
        self.assertEqual(run['eta']['checks_per_s'], .5)
        for item in (txt, run):
            single = self.poll('/v1/jobs/' + item['id'] + '?eta=true')
            self.assertEqual(item.pop('eta'), single.json()['eta'])
        self.assertEqual(page, plain.json())
        self.keys.principals['reader'] = replace(self.reader, collections=('none',))
        denied = self.poll(query + '&eta=true', response.headers['etag']).json()
        self.assertEqual(denied['visible'], 0)
        self.assertTrue(all(row['status'] == 404 for row in denied['items']))

    def test_no_per_job_queries_or_second_queue_walk(self):
        self.check()
        ids = [self.job] + [self.store.submit('run', jobs.Scope('mine', 'fixture', 1)).id for _ in range(49)]
        self.conn.execute("""WITH RECURSIVE seq(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM seq WHERE i<40000)
            INSERT INTO job_item(job_id,item_id,endpoint_id,state) SELECT ?,i+2000,i+2000,'pending' FROM seq""",
                          (self.job,))
        self.conn.commit()
        statements, ticks = [], []
        connect = self.service.connection

        def reader(**kwargs):
            conn = connect(**kwargs)
            conn.set_trace_callback(lambda s: statements.append(s.upper()))
            conn.set_progress_handler(lambda: ticks.append(1), 100)
            return conn

        path = '/v1/jobs/progress?ids=' + ','.join(ids) + '&eta=true'
        with patch.object(self.service, 'connection', reader):
            page = self.poll(path)
        self.assertEqual(page.json()['totals']['total'], 42000)
        self.assertEqual(len([s for s in statements if 'JOB_ITEM' in s]), 2)  # index_info + counts
        self.assertEqual(len([s for s in statements if 'CHECKPOINT' in s]), 1)
        self.assertFalse(any('OBSERVATIONS' in s for s in statements))
        self.assertLess(len(ticks), 350)
        with patch.object(self.service, '_job_reader', side_effect=AssertionError('unexpected recount')):
            self.poll(path + '&wait_s=.01', page.headers['etag'], 304)

    def test_pause_between_count_and_forecast_is_visible_only_on_next_read(self):
        self.check()
        path = self.batch + '&eta=true'
        read = jobs.JobStore.progress_many

        def race(store, ids, **scopes):
            result = read(store, ids, **scopes)
            with closing(self.service.writable_connection()) as writer:
                jobs.JobStore(writer).pause(self.job)
            return result

        with patch.object(jobs.JobStore, 'progress_many', race):
            first = self.poll(path)
        running = first.json()['items'][0]
        self.assertEqual((running['state'], running['eta']['eta_goal_s']), ('running', 42))
        paused = self.poll(path, first.headers['etag']).json()['items'][0]
        self.assertEqual((paused['state'], paused['eta']['eta_queue_reason']), ('paused', 'paused'))
        self.store.resume(self.job)
        self.store.start(self.job)
        stale = self.poll(path).json()['items'][0]['eta']
        self.assertIsNone(stale['eta_goal_s'])
        self.assertEqual(stale['eta_queue_reason'], 'awaiting_checkpoint')

    def test_grants_removed_during_a_forecast(self):
        supplement = jobs.JobStore.eta_progress

        def restrict(store, rows):
            supplement(store, rows)
            self.keys.principals['reader'] = replace(self.reader, pools=('other',))

        with patch.object(jobs.JobStore, 'eta_progress', restrict):
            refused = self.poll(self.batch + '&eta=true', status=403)
        self.assertNotIn('eta_goal_s', refused.text)

    def test_query_errors_and_contract(self):
        for suffix in ('&eta=invalid', '&eta=true&eta=false', '&eta=true&matches=true'):
            self.poll(self.batch + suffix, status=400)
        spec = apiv1.openapi_document()['paths']['/v1/jobs/progress']['get']
        self.assertEqual(spec, json.loads(apiv1.openapi_path().read_text())['paths']['/v1/jobs/progress']['get'])
        self.assertTrue(any(p['name'] == 'eta' and p['schema']['type'] == 'boolean' for p in spec['parameters']))
        schema = spec['responses']['200']['content']['application/json']['schema']
        self.assertIn('eta', schema['properties']['items']['items']['properties'])

    def test_cli_watches_only_one_batch_with_jobs_read_and_no_results_grants(self):
        self.check()
        staged = self.staged()
        output, error = StringIO(), StringIO()
        send = httpx.AsyncClient.send
        replies = []

        async def watch(client, request, **kwargs):
            self.assertEqual(request.url.path, '/v1/jobs/progress')
            self.assertEqual(request.url.params['ids'], self.job + ',' + staged)
            self.assertEqual(request.url.params['eta'], 'true')
            self.assertEqual(request.url.params['wait_s'], '1' if replies else '0')
            if replies:
                self.assertEqual(request.headers['if-none-match'], replies[-1].headers['etag'])
            reply = await send(client, request, **kwargs)
            replies.append(reply)
            if len(replies) == 2:
                self.store.save_checkpoint(staged, 'collection', dict(self.sample, seconds=5), emit=False)
            if len(replies) == 3:
                self.store.cancel(self.job)
                self.store.cancel(staged)
            return reply

        with (patch.dict(os.environ, PROXY_WORKBENCH_KEY='reader'), redirect_stdout(output),
              redirect_stderr(error), patch.object(httpx.AsyncClient, 'send', watch)):
            result = __main__.main(['watch-jobs', '--job', self.job, '--job', staged, '--eta',
                                    '--api-port', str(self.client.base_url.port), '--wait-s', '1',
                                    '--max-requests', '4', '--max-seconds', '10'])
        self.assertEqual(result, 0, error.getvalue())
        self.assertEqual([r.status_code for r in replies], [200, 304, 200, 200])
        run, first, changed, *final = map(json.loads, output.getvalue().splitlines())
        self.assertEqual(run['eta']['eta_goal_reason'], 'paused')
        self.assertEqual(first['last_seq'], changed['last_seq'])
        self.assertEqual([r['eta']['staged']['eta_read_s'] for r in (first, changed)], [4, 5])
        self.assertEqual([r['state'] for r in final], ['cancelled', 'cancelled'])
        self.assertNotIn('private-input', output.getvalue())

    def test_concurrent_plain_subset_does_not_inherit_the_forecast(self):
        started, release = threading.Event(), threading.Event()
        supplement = jobs.JobStore.eta_progress

        def hold(store, rows):
            supplement(store, rows)
            started.set()
            self.assertTrue(release.wait(5))

        with patch.object(jobs.JobStore, 'eta_progress', hold), ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.poll, self.batch + '&eta=true')
            try:
                self.assertTrue(started.wait(5))
                plain = self.poll('/v1/jobs/progress?ids=' + self.job)
                self.assertNotIn('eta', plain.json()['items'][0])
            finally:
                release.set()
            self.assertIn('eta', future.result().json()['items'][0])

    def test_watch_tracks_later_cli_batches_and_rejects_mixed_modes(self):
        self.store.pause(self.job)
        scope = jobs.Scope('mine', 'fixture', 1, filters=dict(cli_run='private-marker', reuse_fresh=False))
        root = self.store.start(self.store.submit('run', scope).id).id
        self.store.finish(root)
        cli = dict(state='paused', checked=3, pending=20, seconds=4, collection_done=True)
        self.store.save_checkpoint(root, 'cli_progress', cli, emit=False)
        out = StringIO()
        send = httpx.AsyncClient.send

        async def resume(client, request, **kwargs):
            if 'if-none-match' in request.headers:
                final = dict(cli, state='succeeded', checked=23, pending=0)
                self.store.save_checkpoint(root, 'cli_progress', final, emit=False)
            return await send(client, request, **kwargs)

        with patch.dict(os.environ, PROXY_WORKBENCH_KEY='reader'), patch.object(httpx.AsyncClient, 'send', resume):
            asyncio.run(watch_jobs.watch_jobs([root], api_port=self.client.base_url.port, eta=True,
                                              max_requests=2, output=out))
        first, last = map(json.loads, out.getvalue().splitlines())
        self.assertEqual((first['state'], first['eta']['state']), ('succeeded', 'paused'))
        self.assertEqual(last['eta'], self.store.run_eta(root))
        self.assertNotIn('private-marker', out.getvalue())
        for conflict in (dict(matches=True), dict(resume='cursor'), dict(format='jsonl')):
            with self.assertRaisesRegex(watch_jobs.WatchError, '^invalid_arguments$'):
                asyncio.run(watch_jobs.watch_jobs([root], eta=True, **conflict))

    def test_cli_projection_rejects_bad_values_and_never_echoes_unknown_fields(self):
        staged = self.staged()
        row = self.poll('/v1/jobs/progress?ids=' + staged + '&eta=true').json()['items'][0]
        data = row['eta']
        data.update(extra='private-marker')
        data['staged']['current']['path'] = 'private-marker'
        self.assertNotIn('private-marker', json.dumps(watch_jobs._forecast(data, row['staged'])))
        for bad in (dict(eta_queue_reason='private-marker'), dict(active_s=True), dict(checked=-1),
                    dict(staged=dict(data['staged'], eta_read_s=float('inf'))), dict(staged={})):
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_response'):
                watch_jobs._forecast(dict(data, **bad), row['staged'])
