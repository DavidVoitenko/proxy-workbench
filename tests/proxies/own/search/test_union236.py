"""One complete union of private matches from the loopback HTTP API."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.own.search import api as private_find_api, matches as private_matches
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class UnionRead(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli
    read = prior.Snapshot.read
    prepare = quota.QuotaWait.prepare
    one = '&matches=true&until_unique=1'
    two = '&matches=true&until_unique=2&min_per_job=1'

    def test_reallocation_matches_cli_but_only_returns_the_winners(self):
        self.prepare((FIRST, SECOND), (SECOND, quota.THIRD), (FIRST,))
        option = '&matches=true&until_unique=3&min_per_job=1'
        page = self.read(option).json()
        self.assertEqual([row['id'] for row in page['items']], self.ids)
        self.assertFalse(any('matches' in row for row in page['items']))
        cli, = self.cli('--snapshot-matches', '--until-unique', '3', '--min-per-job', '1')
        self.assertEqual(page['union'], dict(cli, ready=True))
        raw = self.read(self.one)
        self.assertNotIn(SECOND, raw.text)
        self.assertNotIn(quota.THIRD, raw.text)
        self.assertEqual(raw.json()['union']['items'][0]['proxy'], FIRST)
        ordinary = self.read('&matches=true').json()
        self.assertNotIn('union', ordinary)
        self.assertEqual(page['match_scope'], ordinary['match_scope'])
        self.assertTrue(all('matches' in row for row in ordinary['items']))

    def test_quota_before_global_ranking_and_filtered_shortfall(self):
        self.prepare((FIRST, SECOND, quota.THIRD, quota.FOURTH, quota.FIFTH), (FIRST, quota.SIXTH))
        timings(self.conn, list(zip((1, 4, 2, 7, 6, 15),
                                    (FIRST, SECOND, quota.THIRD, quota.FOURTH, quota.FIFTH, quota.SIXTH))))
        option = '&matches=true&until_unique=5&min_per_job=2&sort=latency&min_valid_seconds=60'
        reply = self.read(option + '&max_latency_ms=15')
        self.assertNotIn(quota.FOURTH, reply.text)
        left, right = self.ids
        self.assertEqual([(r['job_id'], r['latency_ms']) for r in reply.json()['union']['items']],
                         [(right, 1), (left, 2), (left, 4), (left, 6), (right, 15)])
        short = self.read(option + '&max_latency_ms=14', tag=reply.headers['etag'])
        self.assertNotIn('192.0.2.', short.text)
        self.assertEqual(short.json()['union'], dict(type='matches.union', as_of=self.now, ready=False,
                                                    found=5, missing=0, reused=0, items=[]))

    def test_same_observation_repeated_inside_one_job_counts_once(self):
        self.done(0)
        self.done(1)
        original = private_find_api.matches

        def repeat(service, store, job, **kwargs):
            answer = original(service, store, job, **kwargs)
            if job.id == self.ids[0]:
                answer['items'].append(answer['items'][0].copy())
                answer.update(found=2, missing=0)
            return answer

        with patch.object(private_find_api, 'matches', repeat):
            union = self.read(self.two).json()['union']
        self.assertEqual([row['proxy'] for row in union['items']], [FIRST, SECOND])

    def test_disjoint_minima_can_fail_with_enough_distinct_results(self):
        self.prepare((FIRST,), (FIRST,), (SECOND, quota.THIRD))
        option = '&matches=true&until_unique=3'
        ok = self.read(option)
        self.assertTrue(ok.json()['union']['ready'])
        short = self.read(option + '&min_per_job=1', tag=ok.headers['etag'])
        self.assertFalse(short.json()['union']['ready'])
        self.assertNotIn('192.0.2.', short.text)
        self.read(option + '&min_per_job=1', tag=short.headers['etag'], status=304)

    def test_validate_parameters_and_approved_goals(self):
        self.prepare((FIRST,), (SECOND, quota.THIRD, quota.FOURTH))
        for option in ('&until_unique=1', '&min_per_job=1', '&matches=false&until_unique=2',
                       '&matches=true&min_per_job=1', self.one + '&min_per_job=1',
                       self.two + '&until_unique=2', self.two + '&min_per_job=1',
                       '&matches=true&until_unique=3&match_limit=1',
                       '&matches=true&until_unique=5', '&matches=true&until_unique=4&min_per_job=2'):
            with self.subTest(option=option):
                self.assertNotIn('192.0.2.', self.read(option, status=400).text)
        for value in ('0', '-1', 'true', '1.5', '', '1001'):
            self.read('&matches=true&until_unique=' + value, status=400)
            self.read(self.one + '&min_per_job=' + value, status=400)
        self.assertTrue(self.read(self.two + '&match_limit=1').json()['union']['ready'])

    def test_missing_hidden_or_ineligible_member_never_releases_a_partial_answer(self):
        self.done(0)
        self.done(1)
        tag = self.read(self.one).headers['etag']
        scope = self.store.job(self.job).scope
        other = db.create_collection(self.conn, 'Other')
        hidden = self.store.submit('run', replace(scope, collection_id=other), [jobs.QueueItem('hidden')])
        wrong = self.store.submit('check', scope, [jobs.QueueItem('wrong')])
        with patch.object(private_find_api, 'matches', side_effect=AssertionError('read before visibility')):
            for member in ('missing', hidden.id):
                reply = self.read(self.one, ids=[self.job, member], tag=tag, status=404)
                self.assertNotIn('192.0.2.', reply.text)
                self.assertNotIn('etag', reply.headers)
            self.read(self.one, key='foreign', tag=tag, status=404)
        self.read(self.one, key='limited', tag=tag, status=403)
        self.assertNotIn('192.0.2.', self.read(self.one, ids=[self.job, wrong.id], status=400).text)

    def test_no_leak_if_key_is_restricted_while_assembling_the_group(self):
        self.done(0)
        self.done(1)
        original = private_find_api.matches
        owner = self.keys.principals[OWNER]

        def restrict(*args, **kwargs):
            answer = original(*args, **kwargs)
            self.keys.principals[OWNER] = replace(owner, permissions=frozenset({'jobs.read'}))
            return answer

        with patch.object(private_find_api, 'matches', restrict):
            self.assertNotIn('192.0.2.', self.read(self.two, status=403).text)

    def test_one_validator_for_shortfall_wait_progress_and_expiry(self):
        self.complete(FIRST, lifetime=80)
        self.store.finish(self.job)
        option = self.two + '&min_valid_seconds=60'
        first = self.read(option)
        self.assertNotIn('192.0.2.', first.text)
        self.assertEqual(first.json()['union'], dict(type='matches.union', as_of=self.now, ready=False,
                                                    found=1, missing=1, reused=0, items=[]))
        tag = first.headers['etag']
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('unexpected scan')):
            self.assertEqual(self.read(option + '&wait_s=.02', tag=tag, status=304).content, b'')
        self.done(1)
        both = self.read(option + '&wait_s=.02', tag=tag)
        self.assertTrue(both.json()['union']['ready'])
        tag = both.headers['etag']
        self.read(option, tag=tag, status=304)
        self.read(option, ids=list(reversed(self.ids)), tag=tag)
        self.read(self.one, tag=tag)
        self.read('&matches=true&match_limit=2&min_valid_seconds=60', tag=tag)
        self.now += 20
        aged = self.read(option, tag=tag)
        self.assertNotIn('192.0.2.', aged.text)
        self.assertEqual(aged.json()['union']['missing'], 1)

    def test_final_validity_pass_covers_early_jobs(self):
        self.complete(FIRST, lifetime=100)
        self.complete(SECOND, lifetime=200)
        original = private_find_api.matches

        def tick(service, store, job, **kwargs):
            if job.id == self.ids[1]:
                self.now += 20
            return original(service, store, job, **kwargs)

        with patch.object(private_find_api, 'matches', tick):
            reply = self.read(self.one + '&min_valid_seconds=80')
        self.assertNotIn(FIRST, reply.text)
        self.assertEqual(reply.json()['union']['as_of'], self.now)
        self.assertEqual(reply.json()['union']['items'][0]['proxy'], SECOND)
        self.assertNotIn('etag', reply.headers)

    def test_concurrent_initial_readers_each_get_a_complete_union(self):
        self.done(0)
        self.done(1)
        joined = threading.Event()
        original = private_find_api.matches

        class Pending(private_find_api.Future):
            def result(self, **kwargs):
                joined.set()
                return super().result(**kwargs)

        def scan(*args, **kwargs):
            self.assertTrue(joined.wait(3))
            return original(*args, **kwargs)

        with (patch.object(private_find_api, 'Future', Pending), patch.object(private_find_api, 'matches', scan),
              ThreadPoolExecutor(max_workers=2) as workers):
            first, other = workers.map(self.read, [self.two, self.two])
        self.assertEqual(first.headers['etag'], other.headers['etag'])
        self.assertTrue(first.json()['union']['ready'])
        self.assertEqual(first.json(), other.json())

    def test_openapi_documents_group_fields(self):
        schema = apiv1.openapi_document()['paths']['/v1/jobs/progress']['get']
        self.assertEqual(schema, json.loads(apiv1.openapi_path().read_text())['paths']['/v1/jobs/progress']['get'])
        params = {p['name']: p['schema'] for p in schema['parameters']}
        for field in ('until_unique', 'min_per_job'):
            self.assertEqual((params[field]['minimum'], params[field]['maximum']), (1, 1000))
        props = schema['responses']['200']['content']['application/json']['schema']['properties']
        self.assertIn('ready', props['union']['required'])
        self.assertIn('job_id', props['union']['properties']['items']['items']['required'])
