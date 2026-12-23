"""Latency selection for one authorized private search through HTTP and watch-jobs."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.checks import test_jobmatches212 as polls
from tests.proxies.jobs import test_readwatch213 as watch
from tests.web.api.test_apiv1_service import get
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


RANK = '&progress=true&sort=latency'


def timings(conn, pairs):
    conn.executemany("UPDATE results SET payload=json_set(payload,'$.latency_ms',?) WHERE proxy=?", pairs)
    conn.commit()


class RankedJob(unittest.TestCase):
    now = polls.JobPoll.now
    setUp = polls.JobPoll.setUp
    prepare = polls.JobPoll.prepare
    poll = polls.JobPoll.poll

    def test_fastest_after_full_windows_and_limit_before_want(self):
        self.prepare(300, reused_from=100)
        a = self.addresses
        timings(self.conn, [(5, a[0]), (5, a[101]), (5, a[100]), (0, a[299]), (9, a[103])])
        default = self.poll().json()['matches']
        self.assertEqual([i['proxy'] for i in default['items']], a[100:103])
        self.assertTrue(all('latency_ms' not in i for i in default['items']))
        top = self.poll(suffix=RANK).json()['matches']
        self.assertEqual([i['proxy'] for i in top['items']], [a[299], a[100], a[101]])
        self.assertEqual([i['latency_ms'] for i in top['items']], [0, 5, 5])
        limited = self.poll(suffix='&max_latency_ms=0.001').json()['matches']
        self.assertEqual([i['proxy'] for i in limited['items']], [a[299]])
        self.assertEqual((limited['found'], limited['reused'], limited['missing']), (1, 1, 2))
        timings(self.conn, [(5.5, a[0]), (5.5, a[100]), (5.5, a[101])])
        limited = self.poll(suffix='&max_latency_ms=5.5').json()['matches']
        self.assertEqual([i['proxy'] for i in limited['items']], [a[100], a[101], a[299]])
        self.assertEqual(self.poll().json()['matches'], default)

    def test_unknowns_are_last_and_do_not_pass_a_threshold(self):
        self.prepare(5, reused_from=2)
        a = self.addresses
        timings(self.conn, [('1', a[0]), (-1, a[1]), (None, a[2]), (1.5, a[4])])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',json('true')) WHERE proxy=?",
                          (a[3],))
        self.conn.commit()
        ranked = self.poll(suffix=RANK).json()['matches']
        self.assertEqual([i['proxy'] for i in ranked['items']], [a[4], a[2], a[3]])
        self.assertEqual([i.get('latency_ms') for i in ranked['items']], [1.5, None, None])
        limited = self.poll(suffix=RANK + '&max_latency_ms=1.5').json()['matches']
        self.assertEqual(limited['items'], ranked['items'][:1])

    def test_no_fast_bystanders_or_replaced_results(self):
        self.prepare(8)
        a = self.addresses
        timings(self.conn, enumerate(a))
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?", (db.endpoint_id(a[0]),))
        self.conn.execute("UPDATE job_item SET observation_id='other' WHERE endpoint_id=?", (db.endpoint_id(a[1]),))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[2]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) WHERE proxy=?",
                          (a[3],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.network_id','other') WHERE proxy=?", (a[4],))
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (a[5],))
        self.conn.commit()
        result = self.poll(suffix=RANK + '&max_latency_ms=6').json()['matches']
        self.assertEqual([i['proxy'] for i in result['items']], [a[6]])
        self.assertEqual(result['missing'], 2)
        self.assertEqual(self.poll(suffix=RANK + '&eta=true').json()['matches']['items'][0]['proxy'], a[6])

    def test_tag_binds_selection_and_expires_on_fast_winner(self):
        self.prepare(4)
        a = self.addresses
        timings(self.conn, [(4-i, addr) for i, addr in enumerate(a)])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now+3, a[3]))
        self.conn.commit()
        tag = self.poll(suffix=RANK).headers['etag']
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('rescanned')):
            self.poll(tag, 304, suffix=RANK + '&wait_s=0.01')
        self.assertEqual(self.poll(tag, suffix='&progress=true').json()['matches']['items'][0]['proxy'], a[0])
        self.assertEqual(self.poll(tag, suffix=RANK + '&max_latency_ms=1').json()['matches']['found'], 1)
        self.now += 3
        changed = self.poll(tag, suffix=RANK + '&wait_s=1')
        self.assertEqual([i['proxy'] for i in changed.json()['matches']['items']], [a[2], a[1], a[0]])
        timings(self.conn, [(0.125, a[0])])
        updated = self.poll(changed.headers['etag'], suffix=RANK + '&wait_s=1')
        self.assertEqual(updated.json()['matches']['items'][0]['latency_ms'], 0.125)

    def test_permissions_and_mid_read_revocation(self):
        self.prepare(5)
        tag = self.poll(suffix=RANK).headers['etag']
        for key, status in (('other', 404), ('limited', 403)):
            response = self.poll(tag, status, key=key, suffix=RANK)
            self.assertNotIn('192.0.2.', response.text)
        decode = proxytool._decode_measurement

        def revoke(*args):
            owner = self.keys.principals['owner']
            self.keys.principals['owner'] = replace(owner, permissions=owner.permissions - {'read.results'})
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', revoke):
            self.assertNotIn('192.0.2.', self.poll(code=403, suffix=RANK).text)

    def test_query_validation_and_non_search_job(self):
        self.prepare(4, desktop=True)
        self.poll(code=400, suffix=RANK)
        for query in ('sort=latency', 'matches=false&max_latency_ms=10', 'matches=true&sort=name',
                      'matches=true&max_latency_ms=NaN', 'matches=true&max_latency_ms=600001',
                      'matches=true&max_latency_ms=0', 'matches=true&max_latency_ms=3&max_latency_ms=4'):
            with self.subTest(query=query), patch.object(private_matches, 'accepted', side_effect=AssertionError):
                response = get(self.client, '/v1/jobs/' + self.job.id, key='owner', query=query)
                self.assertEqual(response.status_code, 400)
        spec = apiv1.openapi_document()['paths']['/v1/jobs/{id}']['get']
        filters = next(p for p in spec['parameters'] if p['name'] == 'filter')['schema']['properties']
        self.assertEqual(filters['sort']['enum'], ['latency'])
        self.assertEqual(filters['max_latency_ms']['exclusiveMinimum'], 0)
        schema = spec['responses']['200']['content']['application/json']['schema']['properties']
        item = schema['matches']['properties']['items']['items']
        self.assertIn('latency_ms', item['properties'])
        self.assertNotIn('latency_ms', item['required'])


class ContinuedSearch(unittest.TestCase):
    setUp = polls.ContinuedSearch.setUp
    post = polls.ContinuedSearch.post
    approve = polls.ContinuedSearch.approve
    finish = polls.ContinuedSearch.finish
    first = polls.ContinuedSearch.first
    prepare = polls.ContinuedSearch.prepare

    def test_rank_each_queue_within_its_approved_goal(self):
        self.prepare()
        a = self.addresses
        timings(self.conn, [(80, a[2]), (4, a[8]), (1, a[9])])
        for limit, expected in ((90, [a[9], a[2]]), (10, [a[9]])):
            response = get(self.client, '/v1/jobs/' + self.head, key='owner',
                           query=f'matches=true&sort=latency&max_latency_ms={limit}')
            self.assertEqual(response.status_code, 200)
            self.assertEqual([i['proxy'] for i in response.json()['matches']['items']], expected)


class Watch(unittest.TestCase):
    setUp = watch.PrivateWatch.setUp
    complete = watch.PrivateWatch.complete

    def cli(self, *args, expected=0):
        out, err = StringIO(), StringIO()
        with patch.dict(os.environ, PROXY_WORKBENCH_KEY=OWNER), redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['watch-jobs', '--job', self.job, '--api-port', str(self.server.server_port),
                                  '--max-requests', '4', '--retries', '0', '--wait-s', '1', *args])
        self.assertEqual(code, expected, err.getvalue())
        self.assertNotIn('192.0.2.', err.getvalue())
        self.assertNotIn('private-note', out.getvalue())
        return [json.loads(row) for row in out.getvalue().splitlines()]

    def test_running_job_until_and_unchanged_result_stream(self):
        self.complete(FIRST)
        self.complete(SECOND)
        timings(self.conn, [(80, FIRST), (40.5, SECOND)])
        args = ('--matches', '--sort', 'latency', '--max-latency-ms', '40.5')
        answer, = self.cli(*args, '--until-matches', '1', '--max-requests', '1')
        self.assertEqual(answer['items'][0]['proxy'], SECOND)
        self.assertEqual(answer['items'][0]['latency_ms'], 40.5)
        self.assertEqual(self.store.job(self.job).state, 'running')
        self.store.finish(self.job)
        self.assertEqual(self.cli(*args, '--until-matches', '2', expected=4), [])
        current, first, second = self.cli(*args, '--format', 'jsonl')
        self.assertEqual(current['items'], answer['items'])
        self.assertEqual((first['type'], second['type']), ('check.result', 'check.result'))
        self.assertNotIn('192.0.2.', str([first, second]))

    def test_python_uses_updated_selection_after_304(self):
        self.complete(FIRST)
        timings(self.conn, [(80, FIRST)])
        out, statuses = StringIO(), []
        original = watch_jobs._Reader.get

        async def read(reader, path, params, **options):
            self.assertEqual(params['sort'], 'latency')
            self.assertEqual(params['max_latency_ms'], 60)
            raw, tag = await original(reader, path, params, **options)
            statuses.append(304 if raw is None else 200)
            if len(statuses) == 2:
                self.complete(SECOND)
                timings(self.conn, [(60, SECOND)])
            return raw, tag

        with patch.dict(os.environ, PROXY_WORKBENCH_KEY=OWNER), patch.object(watch_jobs._Reader, 'get', read):
            answer = asyncio.run(watch_jobs.watch_jobs([self.job], api_port=self.server.server_port, matches=True,
                                 sort='latency', max_latency_ms=60, until_matches=1, min_valid_seconds=20,
                                 max_requests=3, wait_s=1, output=out))
        self.assertEqual(statuses, [200, 304, 200])
        self.assertEqual(answer, json.loads(out.getvalue()))
        self.assertEqual(answer['items'][0]['proxy'], SECOND)

    def test_invalid_options_and_untrusted_measurements_never_print(self):
        with patch.object(watch_jobs._Reader, 'get', side_effect=AssertionError):
            for args in (('--sort', 'latency'), ('--max-latency-ms', '50'), ('--matches', '--sort', 'name'),
                         ('--matches', '--max-latency-ms', '0'), ('--matches', '--max-latency-ms', 'nan')):
                self.assertEqual(self.cli(*args, expected=2), [])
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_limit'):
                asyncio.run(watch_jobs.watch_jobs([self.job], matches=True, max_latency_ms=True))
        self.complete(FIRST)
        self.complete(SECOND)
        timings(self.conn, [(10, FIRST), (20, SECOND)])
        original = watch_jobs._Reader.get

        async def corrupt(reader, *args, **kwargs):
            raw, tag = await original(reader, *args, **kwargs)
            data = json.loads(raw)
            data['matches']['items'][-1]['latency_ms'] = bad
            return json.dumps(data).encode(), tag

        with patch.object(watch_jobs._Reader, 'get', corrupt):
            for bad in (0, True, '20', None, -1, 31, float('inf')):
                self.assertEqual(self.cli('--matches', '--until-matches', '1', '--sort', 'latency',
                                          '--max-latency-ms', '30', expected=2), [])

    def test_legacy_cannot_borrow_a_different_observation(self):
        self.complete(FIRST)
        self.complete(SECOND)
        timings(self.conn, [(20, FIRST), (30, SECOND)])
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("""UPDATE results SET job_id='other', observation_id=NULL,
                          payload=json_set(payload,'$.checked_at',?,'$.latency_ms',0,'$.job_id','other')
                          WHERE proxy=?""", (self.now-1, FIRST))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='other'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        answer, = self.cli('--matches', '--sort', 'latency', '--until-matches', '1')
        self.assertEqual(answer['items'][0]['proxy'], SECOND)
