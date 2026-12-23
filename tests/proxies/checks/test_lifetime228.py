"""The remaining lifetime filter must run before any private queue cap."""
import asyncio
from io import StringIO
import json
import os
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.checks import test_jobmatches212 as polls
from tests.proxies.jobs import test_progress225 as progress
from tests.web.api.test_apiv1_service import get


MIN = '&progress=true&min_valid_seconds=60'


class Lifetime(unittest.TestCase):
    now = polls.JobPoll.now
    setUp = polls.JobPoll.setUp
    prepare = polls.JobPoll.prepare
    poll = polls.JobPoll.poll

    def life(self, *seconds):
        self.conn.executemany("UPDATE results SET valid_until=?,payload=json_set(payload,'$.valid_until',?) "
                              "WHERE proxy=?", [(self.now+t,self.now+t,a) for t,a in zip(seconds,self.addresses)])
        self.conn.commit()

    def test_short_first_page_cannot_mask_live_matches_and_304_expires_early(self):
        self.prepare(512)
        a = self.addresses
        self.life(*([59]*199), 60, 60.5, 61, 62)
        progress.timings(self.conn, enumerate(a))
        for options in ('', '&max_latency_ms=300', '&sort=latency', '&sort=latency&max_latency_ms=300'):
            with self.subTest(filters=options):
                suffix = MIN + options
                first = self.poll(suffix=suffix)
                result = first.json()['matches']
                self.assertEqual([r['proxy'] for r in result['items']], a[200:203])
                self.assertEqual((result['found'],result['reused'],result['missing']), (3,3,0))
                with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
                    self.assertEqual(self.poll(suffix=suffix).json()['matches'], result)
                tag = first.headers['etag']
                with patch.object(private_matches, '_member_query', side_effect=AssertionError('unexpected scan')):
                    self.poll(tag, 304, suffix=suffix)
                self.now += .5
                second = self.poll(tag, suffix=suffix)
                self.assertEqual([r['proxy'] for r in second.json()['matches']['items']], a[201:204])
                self.now -= .5
        self.assertEqual(self.poll(tag).json()['matches']['items'][0]['proxy'], a[0])
        self.assertEqual(self.poll(suffix=MIN+'&max_latency_ms=199').json()['matches']['found'], 0)

    def test_expiry_during_read_refills_once_and_never_caches_a_future_observation(self):
        self.prepare(5)
        self.life(62)
        original = proxytool._decode_measurement
        before = self.now

        def delay(*args):
            self.now = before + 2
            return original(*args)

        with patch.object(proxytool, '_decode_measurement', delay):
            changed = self.poll(suffix=MIN)
        self.assertNotIn('etag', changed.headers)
        self.assertEqual([r['proxy'] for r in changed.json()['matches']['items']], self.addresses[1:4])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now+1, self.addresses[1]))
        self.conn.commit()
        response = self.poll(suffix=MIN)
        self.assertNotIn('etag', response.headers)
        self.assertEqual(response.json()['matches']['items'][0]['proxy'], self.addresses[2])
        self.now += 1
        self.assertEqual(self.poll(suffix=MIN).json()['matches']['items'][0]['proxy'], self.addresses[1])

    def test_continuous_cli_filters_the_snapshot_and_keeps_the_full_event_stream(self):
        from tests.proxies.jobs import test_readwatch213 as watch

        case = watch.PrivateWatch()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.complete(watch.FIRST, lifetime=30)
        case.complete(watch.SECOND)
        case.store.finish(case.job)
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = case.now
            output = case.cli('--matches', '--format', 'jsonl', '--min-valid-seconds', '60')
        self.assertEqual([r['proxy'] for r in output[0]['items']], [watch.SECOND])
        self.assertEqual([r['type'] for r in output[1:]], ['check.result', 'check.result'])

    def test_strict_query_schema_and_scope(self):
        self.prepare(4)
        for query in ('min_valid_seconds=1','matches=false&min_valid_seconds=0',
                      'matches=true&min_valid_seconds=-1','matches=true&min_valid_seconds=60.0',
                      'matches=true&min_valid_seconds=86401','matches=true&min_valid_seconds=1&min_valid_seconds=2'):
            answer = get(self.client, '/v1/jobs/'+self.job.id, key='owner', query=query)
            self.assertEqual(answer.status_code,400,query)
        self.assertEqual(self.poll(suffix='&min_valid_seconds=86400').json()['matches']['found'],0)
        self.poll(code=403, key='limited', suffix=MIN)
        self.poll(code=404, key='other', suffix=MIN)
        spec = apiv1.openapi_document()['paths']['/v1/jobs/{id}']['get']
        params = next(p['schema']['properties'] for p in spec['parameters'] if p['name']=='filter')
        field = params['min_valid_seconds']
        self.assertEqual((field['type'],field['minimum'],field['maximum']),('integer',0,86400))

    def test_one_real_watch_read_skips_expiring_rows_before_want(self):
        self.now = int(time.time()) - 1
        self.prepare(120, reused_from=100)
        self.work.jobs().start(self.job.id)
        self.life(*([60]*100), 59, 60)
        progress.timings(self.conn, enumerate(self.addresses))
        stream = StringIO()
        with patch.dict(os.environ, PROXY_WORKBENCH_KEY='owner'):
            result = asyncio.run(watch_jobs.watch_jobs(
                [self.job.id], matches=True, max_requests=1, api_port=self.http.base_url.port,
                sort='latency', until_matches=3, min_valid_seconds=60, output=stream))
        self.assertEqual(result, json.loads(stream.getvalue()))
        self.assertEqual([r['proxy'] for r in result['items']], self.addresses[102:105])
        self.assertEqual(self.work.jobs().job(self.job.id).state,'running')


class Continued(unittest.TestCase):
    setUp = polls.ContinuedSearch.setUp
    post = polls.ContinuedSearch.post
    approve = polls.ContinuedSearch.approve
    finish = polls.ContinuedSearch.finish
    first = polls.ContinuedSearch.first
    prepare = polls.ContinuedSearch.prepare

    def test_each_queue_keeps_its_original_cap_after_early_expiry(self):
        self.prepare()
        a = self.addresses
        progress.timings(self.conn, [(1, a[8]), (3, a[9])])
        def read():
            response = get(self.client, '/v1/jobs/' + self.head, key='owner',
                           query='matches=true&sort=latency&min_valid_seconds=60')
            self.assertEqual(response.status_code, 200)
            return response.json()['matches']
        result = read()
        self.assertEqual((result['found'], result['missing']), (1, 1))
        self.assertEqual(result['items'][0]['proxy'], a[8])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 60, a[8]))
        self.conn.commit()
        self.assertEqual([item['proxy'] for item in read()['items']], [a[9]])
