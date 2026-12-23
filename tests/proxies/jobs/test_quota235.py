"""Disjoint per-job contributions to one authorized group selection on loopback."""
import asyncio
from dataclasses import replace
from io import StringIO
from itertools import combinations, product
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs, watch as watch_jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND
from tests.support.workbench_support import add_candidate


THIRD, FOURTH, FIFTH, SIXTH = (f'http://192.0.2.{n}:800{n}' for n in range(3, 7))


class QuotaWait(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli
    two = ('--snapshot-matches', '--until-unique', '2', '--min-per-job', '1')

    def prepare(self, *groups):
        # Each job after the first observation of an address reuses it.
        self.store.finish(self.job)
        seen = set()
        self.ids = []
        scope = self.store.job(self.job).scope
        for group in groups:
            for addr in group:
                if addr not in seen and addr not in (FIRST, SECOND):
                    add_candidate(self.conn, addr, collection_id=self.group, origin='manual')
            options = replace(scope, filters=dict(scope.filters, want=len(group)))
            queue = [jobs.QueueItem(db.endpoint_id(a), access_id=proxytool.PUBLIC_ACCESS_ID,
                                    access_revision=1) for a in group]
            job = self.store.submit('run', options, queue).id
            self.ids.append(job)
            self.store.start(job)
            for addr in group:
                if addr in seen:
                    endpoint = db.endpoint_id(addr)
                    self.store.claim(job, item_id=endpoint)
                    self.store.finish_item(job, endpoint, 'done', observation_id=endpoint)
                else:
                    with patch.object(self, 'job', job):
                        self.complete(addr)
                    seen.add(addr)
            self.store.finish(job)

    def test_chain_of_reassignments_preserves_the_actual_source_measurement(self):
        self.prepare((FIRST, SECOND), (SECOND, THIRD), (FIRST,))
        result, = self.cli('--snapshot-matches', '--until-unique', '3', '--min-per-job', '1',
                           '--max-requests', '1', '--format', 'jsonl')
        self.assertEqual((result['type'], result['found'], result['missing'], result['reused']),
                         ('matches.union', 3, 0, 1))
        self.assertEqual([(r['job_id'], r['proxy'], r['reused']) for r in result['items']],
                         list(zip(self.ids, (SECOND, THIRD, FIRST), (False, False, True))))

    def test_two_per_job_then_best_remaining_address_in_latency_order(self):
        self.prepare((FIRST, SECOND, THIRD, FOURTH, FIFTH), (FIRST, SIXTH))
        timings(self.conn, list(zip((1, 4, 2, 7, 6, 15), (FIRST, SECOND, THIRD, FOURTH, FIFTH, SIXTH))))
        result, = self.cli('--snapshot-matches', '--until-unique', '5', '--min-per-job', '2',
                           '--sort', 'latency', '--max-latency-ms', '15', '--min-valid-seconds', '60')
        left, right = self.ids
        self.assertEqual([(r['job_id'], r['latency_ms']) for r in result['items']],
                         [(right, 1), (left, 2), (left, 4), (left, 6), (right, 15)])
        self.assertEqual(self.cli('--snapshot-matches', '--until-unique', '5', '--min-per-job', '2',
                                  '--max-latency-ms', '14', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')

    def test_terminal_conflict_despite_enough_distinct_addresses_and_a_live_job(self):
        live = self.ids[-1]
        self.prepare((FIRST,), (FIRST,), (SECOND, THIRD, FOURTH))
        self.ids.append(live)
        args = ('--snapshot-matches', '--until-unique', '4', '--max-requests', '1')
        self.assertEqual(self.cli(*args)[0]['found'], 4)
        self.assertEqual(self.cli(*args, '--min-per-job', '1', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')

    def test_live_deficit_rechecks_the_entire_group_with_one_validator(self):
        self.complete(FIRST)
        self.complete(SECOND)
        self.assertEqual(self.cli(*self.two, '--max-requests', '1', expected=3), [])
        self.assertEqual(self.error, 'request_limit')
        send = httpx.AsyncClient.send
        tags = []

        async def reuse(client, request, **kwargs):
            self.assertEqual(request.url.path, '/v1/jobs/progress')
            self.assertEqual(request.url.params['until_unique'], '2')
            self.assertEqual(request.url.params['min_per_job'], '1')
            self.assertEqual(request.headers.get('if-none-match'), tags[-1] if tags else None)
            reply = await send(client, request, **kwargs)
            tags.append(reply.headers['etag'])
            if len(tags) == 1:
                self.store.finish(self.job)
                job = self.ids[1]
                endpoint = db.endpoint_id(SECOND)
                self.store.start(job)
                self.store.claim(job, item_id=endpoint)
                self.store.finish_item(job, endpoint, 'done', observation_id=endpoint)
                self.store.finish(job)
            return reply

        with patch.object(httpx.AsyncClient, 'send', reuse):
            result, = self.cli(*self.two, '--max-requests', '2')
        self.assertEqual(len(tags), 2)
        self.assertEqual([r['job_id'] for r in result['items']], self.ids)

    def test_reject_invalid_combinations_and_unapproved_minimum(self):
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for args in ((), ('--snapshot-matches',), ('--snapshot-matches', '--until-matches', '1'),
                         ('--batch-matches',), ('--snapshot-matches', '--until-unique', '1')):
                self.assertEqual(self.cli(*args, '--min-per-job', '1', expected=2), [])
            for value in ('0', '-1', '2', '1.5', '1001'):
                self.assertEqual(self.cli(*self.two[:-1], value, expected=2), [])
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_limit'):
                asyncio.run(watch_jobs.watch_jobs(self.ids, snapshot_matches=True, until_unique=2, min_per_job=True))
        self.prepare((FIRST,), (SECOND, THIRD, FOURTH))
        self.assertEqual(self.cli('--snapshot-matches', '--until-unique', '4', '--min-per-job', '2',
                                  expected=2), [])
        self.assertEqual(self.error, 'invalid_limit')

    def pause(self, target):
        self.done(0)
        path = self.home / 'quota.wait'
        output = StringIO()
        with (patch.object(watch_jobs, '_deliver_snapshot', side_effect=asyncio.CancelledError),
              self.assertRaises(asyncio.CancelledError)):
            asyncio.run(watch_jobs.watch_jobs(self.ids, api_port=self.port, snapshot_matches=True,
                                              until_unique=target, min_per_job=1, max_requests=2, max_seconds=60,
                                              wait_s=1, match_checkpoint=path, output=output))
        self.assertEqual(output.getvalue(), '')
        saved = path.read_text()
        for token in (*self.ids, FIRST, SECOND, OWNER, 'W/"'):
            self.assertNotIn(token, saved)
        args = ('--snapshot-matches', '--until-unique', str(target), '--max-requests', '2', '--max-seconds', '60',
                '--resume-matches', str(path))
        return path, args

    def test_checkpoint_binds_minimum_and_rechecks_access(self):
        path, args = self.pause(4)
        saved = path.read_text()
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for extra in ((), ('--min-per-job', '2')):
                self.assertEqual(self.cli(*args, *extra, expected=2), [])
                self.assertEqual(self.error, 'checkpoint_mismatch')
        self.assertEqual(path.read_text(), saved)
        del self.keys.principals[OWNER]
        self.assertEqual(self.cli(*args, '--min-per-job', '1', expected=2), [])
        self.assertEqual(self.error, 'access_denied')
        self.assertEqual(json.loads(path.read_text())['requests'], 0)

    def test_resume_reallocates_current_results_and_closes_checkpoint(self):
        path, args = self.pause(2)
        self.done(1)
        result, = self.cli(*args, '--min-per-job', '1')
        self.assertEqual([r['job_id'] for r in result['items']], self.ids)
        final = json.loads(path.read_text())
        self.assertTrue(final['closed'])
        self.assertEqual(final['requests'], 0)

    def test_expiring_match_cannot_count_towards_a_job_minimum(self):
        self.complete(FIRST, lifetime=45)
        self.store.finish(self.job)
        self.done(1)
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = self.now
            encode = watch_jobs._line

            def expire(record):
                clock.time.return_value = self.now + 15
                return encode(record)

            with patch.object(watch_jobs, '_line', expire):
                self.assertEqual(self.cli(*self.two, '--min-valid-seconds', '30', '--max-requests', '2',
                                          expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')


class Allocation(unittest.TestCase):
    def test_small_graphs_against_exhaustive_assignment(self):
        for n_jobs, size, minimum in ((3, 3, 1), (2, 4, 2)):
            subsets = [s for n in range(size + 1) for s in combinations(range(size), n)]
            for groups in product(subsets, repeat=n_jobs):
                choices = [combinations(group, minimum) for group in groups]
                possible = any(len(set().union(*allocation)) == n_jobs * minimum
                               for allocation in product(*choices))
                batch = [dict(job_id=str(i), as_of=1, items=[dict(proxy=a, reused=False) for a in group])
                         for i, group in enumerate(groups)]
                record = watch_jobs._unique_matches(batch, n_jobs * minimum, None, minimum)
                self.assertEqual(bool(record), possible, groups)
                if record:
                    self.assertEqual(len({r['proxy'] for r in record['items']}), n_jobs * minimum)
                    for i in range(n_jobs):
                        self.assertEqual(sum(r['job_id'] == str(i) for r in record['items']), minimum)
