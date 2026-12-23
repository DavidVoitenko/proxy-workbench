"""A combined API run seals its check queue once after collecting sources."""
import asyncio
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
from tests.web.api.test_apiv1_service import ADMIN, READER, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


FIRST, SECOND = ('https://lists.invalid/private-' + name for name in ('one', 'two'))
A, B, C, OTHER = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
BODY = {FIRST: (A + '\n' + B + '\n').encode(), SECOND: (C + '\n').encode()}


class CombinedRun(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.group = db.create_collection(self.conn, 'Selected')
        add_candidate(self.conn, OTHER)
        config = p.validate_targets([dict(url='https://service.invalid/private-test', contains='healthy')],
                                    SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.other = apiv1.Principal('other', collections=(db.PUBLIC_COLLECTION_ID,), permissions=ADMIN.permissions)
        self.keys = FakeKeys([ADMIN, READER, self.other, apiv1.Principal('peer', permissions=ADMIN.permissions)])
        self.restart_api()
        self.sources = self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[FIRST]))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.reads, self.checks = [], []
        self.pause_on = None

    def restart_api(self):
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), self.keys)
        self.addCleanup(self.api.service._progress_version.close)

    def post(self, path, key, *, principal=ADMIN.key_id, **body):
        return self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': key, 'Authorization': 'Bearer ' + principal}))

    def submit(self, key='one', **options):
        body = dict(collection_id=self.group, profile_id='fixture', workers=1, max_seconds=5)
        response = self.post('/v1/checks/run', key, **(body | options))
        self.assertEqual(response.status_code, 202, response.json())
        self.job_id = response.json()['job_id']
        self.path = '/v1/jobs/' + self.job_id
        return self.job_id

    def details(self):
        response = get(self.api, self.path, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()

    async def interrupt(self):
        self.pause_on = None
        response = self.post(self.path + '/pause', 'pause')
        self.assertEqual(response.status_code, 200, response.json())
        await asyncio.Future()

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.reads.append(url)
        if self.pause_on == url:
            await self.interrupt()
        yield httpx.Response(200, content=BODY[url], request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            self.checks.append(proxy)
            if self.pause_on == 'check':
                await self.interrupt()
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def execute(self, expected):
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (self.job_id, expected), report)
        detail = self.details()
        self.assertEqual(detail['state'], expected)
        events = [event.to_json() for event in self.store.events(self.job_id)]
        metadata = json.dumps([report, detail, events])
        for marker in ('192.0.2.', '.invalid', 'private-', 'completed_feeds'):
            self.assertNotIn(marker, metadata)
        return detail

    def test_scoped_run_reuses_fresh_results_and_keeps_transport_budgets_separate(self):
        add_candidate(self.conn, 'socks5://192.0.2.9:8080', collection_id=self.group)
        self.conn.commit()
        options = dict(protocol='http', want=2, collect_budget=dict(max_items=2, max_requests=1),
                       budget=dict(max_items=2, max_requests=3, max_bytes=32))
        job_id = self.submit(**options)
        digest = self.store.job(job_id).input_digest
        self.assertEqual((self.details()['phase'], self.store.items(job_id), self.reads), ('collect', [], []))
        final = self.execute('succeeded')
        self.assertEqual((final['phase'], final['progress']['finished'], final['goal_met']), ('check', 2, True))
        self.assertCountEqual(self.checks, [A, B])
        self.assertEqual((final['requests'], final['bytes'], final['budget_remaining']['requests']), (2, 14, 1))
        collected = final['collect']
        self.assertEqual((collected['requests'], collected['bytes'], collected['added']), (1, len(BODY[FIRST]), 2))
        self.assertEqual(collected['budget_remaining'], {'items': 0, 'requests': 0})
        self.restart_api()
        self.assertEqual(self.submit(**options), job_id)
        self.assertEqual(self.store.job(job_id).input_digest, digest)
        self.assertEqual(jobrunner.JobRunner(self.home).run_pending(), [])
        self.submit('fresh', **options)
        reused = self.execute('succeeded')
        self.assertEqual((reused['requests'], reused['passed'], reused['progress']['finished']), (0, 2, 2))
        self.assertEqual(self.reads, [FIRST, FIRST])
        self.assertCountEqual(self.checks, [A, B])

    def test_collection_pause_spends_only_remaining_requests_then_seals_queue(self):
        self.sources.return_value = [FIRST, SECOND]
        self.pause_on = SECOND
        self.submit(collect_budget={'max_requests': 3})
        paused = self.execute('paused')
        self.assertEqual((paused['phase'], paused['collect']['requests'], paused['progress']['total']),
                         ('collect', 2, 0))
        self.assertEqual(self.post(self.path + '/retry', 'early').status_code, 409)
        self.assertEqual(self.post(self.path + '/resume', 'resume').status_code, 200)
        final = self.execute('succeeded')
        self.assertEqual(self.reads, [FIRST, SECOND, SECOND])
        self.assertEqual(final['sources_reused'], 1)
        self.assertEqual((final['collect']['requests'], final['collect']['added'], final['checked']), (3, 3, 3))
        self.assertCountEqual(self.checks, [A, B, C])

    def test_check_pause_and_retry_neither_recollect_nor_widen_the_sealed_queue(self):
        self.pause_on = 'check'
        self.submit(budget={'max_requests': 2})
        paused = self.execute('paused')
        self.assertEqual((paused['phase'], paused['requests'], paused['progress']['total']), ('check', 1, 2))
        add_candidate(self.conn, C, collection_id=self.group)
        self.conn.commit()
        self.assertEqual(self.post(self.path + '/resume', 'resume').status_code, 200)
        limited = self.execute('partial')
        self.assertEqual((limited['requests'], limited['pending']), (2, 1))
        retry = self.post(self.path + '/retry', 'retry')
        self.assertEqual(retry.status_code, 202, retry.json())
        self.assertEqual(retry.json()['kind'], 'recheck')
        self.job_id = retry.json()['job_id']
        self.path = '/v1/jobs/' + self.job_id
        self.assertEqual(self.execute('succeeded')['checked'], 1)
        self.assertCountEqual(self.checks[1:], [A, B])
        self.assertEqual(self.reads, [FIRST])

    def test_resume_before_handoff_leaves_the_new_worker_in_charge(self):
        self.submit()
        freeze = jobs.JobStore.freeze_run_queue

        def resume_immediately(store, *args):
            for action in ('pause', 'resume'):
                self.assertEqual(self.post(self.path + '/' + action, action).status_code, 200)
            return freeze(store, *args)

        with patch.object(jobs.JobStore, 'freeze_run_queue', resume_immediately):
            queued = self.execute('queued')
        self.assertEqual((queued['phase'], queued['progress']['total'], self.checks), ('collect', 0, []))
        self.assertEqual(self.execute('succeeded')['checked'], 2)
        self.assertEqual(self.reads, [FIRST])

    def test_failed_collection_without_candidates_does_not_publish_an_empty_list(self):
        @asynccontextmanager
        async def unavailable(client, url, *args, **kwargs):
            yield httpx.Response(429, request=httpx.Request('GET', url))

        self.submit()
        with patch.object(p, '_source_stream', unavailable):
            final = self.execute('partial')
        self.assertEqual((final['collect']['state'], final['checked'], self.checks), ('partial', 0, []))
        self.assertFalse((self.home / 'exports' / 'current.json').exists())

    def test_collection_deadline_stops_before_checking_existing_members(self):
        @asynccontextmanager
        async def stalled(client, url, *args, **kwargs):
            await asyncio.Future()
            yield

        add_candidate(self.conn, A, collection_id=self.group)
        self.conn.commit()
        self.submit(max_seconds=1)
        with patch.object(p, '_source_stream', stalled):
            detail = self.execute('partial')
        self.assertEqual((detail['phase'], detail['stop_reason']), ('collect', 'DEADLINE_EXCEEDED'))
        self.assertEqual((detail['collect']['requests'], detail['requests'], detail['budget_remaining']['seconds']),
                         (1, 0, 0))
        self.assertEqual(self.checks, [])

    def test_profile_revision_is_pinned_before_collection_and_limits_verdict_reuse(self):
        config = self.conn.execute("SELECT config FROM profiles WHERE id='fixture'").fetchone()[0]
        store_profile(self.conn, 'named@1', config, revision=1)
        self.conn.commit()
        self.submit(profile_id='named')
        store_profile(self.conn, 'named@2', config, revision=2)
        self.conn.commit()
        self.assertEqual(self.execute('succeeded')['profile_revision'], 1)
        self.submit('latest', profile_id='named')
        latest = self.execute('succeeded')
        self.assertEqual((latest['profile_revision'], latest['requests']), (2, 2))
        self.assertCountEqual(self.checks, [A, B, A, B])

    def test_results_stream_is_scoped_resumable_and_contains_only_measurements(self):
        self.submit(want=2)
        endpoint = self.path + '/results'
        self.assertEqual(list(get(self.api, endpoint, key=ADMIN.key_id).stream), [])
        detail = self.execute('succeeded')
        self.assertLessEqual(detail['time_to_first_pass_s'], detail['time_to_n_s'])
        self.assertEqual(get(self.api, endpoint, key='other').status_code, 404)
        self.assertEqual(get(self.api, endpoint, key=READER.key_id).status_code, 403)
        page = get(self.api, endpoint, key=ADMIN.key_id, query='limit=1')
        self.assertEqual(page.status_code, 200)
        first, = page.stream
        cursor = first.splitlines()[0].split(' ', 1)[1]
        self.assertEqual(get(self.api, self.path + '/events', key=ADMIN.key_id,
                             query='cursor=' + cursor).status_code, 400)
        second, = get(self.api, endpoint, key=ADMIN.key_id, query='cursor=' + cursor).stream
        records = [json.loads(frame.split('data: ', 1)[1]) for frame in (first, second)]
        self.assertEqual([x['data']['proxy'] for x in records], self.checks)
        self.assertTrue(all(x['data']['passed'] and not x['data']['reused'] for x in records))
        for marker in ('private-', '.invalid', 'samples', 'healthy', 'headers'):
            self.assertNotIn(marker, first + second)
        self.submit('cached', want=2)
        self.assertEqual(self.execute('succeeded')['requests'], 0)
        frames = list(get(self.api, self.path + '/results', key=ADMIN.key_id).stream)
        self.assertEqual(len(frames), 2)
        self.assertTrue(all(json.loads(frame.split('data: ', 1)[1])['data']['reused'] for frame in frames))

    def test_replaying_pause_after_api_restart_does_not_stop_a_resumed_job(self):
        self.submit()
        self.assertEqual(self.post(self.path + '/pause', 'pause-old').status_code, 200)
        self.assertEqual(self.post(self.path + '/resume', 'again').status_code, 200)
        self.restart_api()
        self.assertEqual(self.post(self.path + '/pause', 'pause-old').status_code, 200)
        self.assertEqual(self.details()['state'], 'queued')
        self.execute('succeeded')

    def test_history_hint_requires_three_finished_intervals_and_ignores_other_collections(self):
        self.submit()
        self.execute('succeeded')
        path = self.path + '/results'
        def result():
            return next(data for raw in get(self.api, path, key=ADMIN.key_id, query='history=true').stream
                        if (data := json.loads(raw.split('data: ', 1)[1])['data'])['proxy'] == A)
        current = result()
        self.assertEqual(current['history'], {'completed_intervals': 0})
        endpoint = db.endpoint_id(A)
        at, raw = self.conn.execute('SELECT started_at,verdict FROM observations WHERE endpoint_id=?',
                                    (endpoint,)).fetchone()
        for i, duration in enumerate((20, 40, 60, 120)):
            for ok in (True, False):
                row = dict(json.loads(raw), check_passed=ok)
                if i == 3:
                    row['collection_id'] = db.PUBLIC_COLLECTION_ID
                stamp = at - 1000 + i * 200 + (0 if ok else duration)
                self.conn.execute(
                    'INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,'
                    'profile_revision,started_at,finished_at,verdict) '
                    'SELECT ?,job_id,endpoint_id,access_id,access_revision,profile_id,profile_revision,?,?,? '
                    'FROM observations WHERE endpoint_id=? LIMIT 1',
                    (f'interval-{i}-{ok}', stamp, stamp, json.dumps(row), endpoint))
        self.conn.commit()
        hint = result()['history']
        self.assertEqual((hint['completed_intervals'], hint['median_observed_uptime_s']), (3, 40))
        self.assertEqual(hint['suggested_recheck_at'], at + 20)

    def test_check_can_opt_in_to_scoped_reuse_without_changing_explicit_rechecks(self):
        self.submit()
        self.assertEqual(self.execute('succeeded')['requests'], 2)
        params = dict(collection_id=self.group, profile_id='fixture', workers=1)
        for name, options, expected in [('reuse', dict(reuse_fresh=True), 0), ('refresh', {}, 2)]:
            response = self.post('/v1/checks/check', name, **params, **options)
            self.assertEqual(response.status_code, 202)
            self.job_id = response.json()['job_id']
            self.path = '/v1/jobs/' + self.job_id
            self.assertEqual(self.execute('succeeded')['requests'], expected)
        reply = self.post('/v1/checks/recheck', 'explicit', reuse_fresh=True, **params)
        self.assertEqual(reply.status_code, 400)
        self.assertCountEqual(self.checks, [A, A, B, B])

    def test_scope_validation_and_durable_idempotency(self):
        options = dict(collection_id=self.group, profile_id='fixture')
        for fields, code in ((dict(principal=READER.key_id), 403), (dict(principal='other'), 404),
                             (dict(profile_revision=2), 400), (dict(collect_budget={'max_requests': 0}), 400),
                             (dict(collect_budget={'sources': [FIRST]}), 400)):
            reply = self.post('/v1/checks/run', str(code), **options, **fields)
            self.assertEqual(reply.status_code, code, reply.json())
        self.assertEqual(self.store.jobs(), [])
        first = self.submit()
        self.assertEqual(get(self.api, self.path, key='other').status_code, 404)
        self.restart_api()
        conflict = self.post('/v1/checks/run', 'one', **options, want=99)
        self.assertEqual(conflict.status_code, 409)
        self.assertNotIn(first, json.dumps(conflict.json()))
        self.assertNotEqual(first, self.submit(principal='peer'))
        self.assertEqual((self.reads, self.checks), ([], []))
