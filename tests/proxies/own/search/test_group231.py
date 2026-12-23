"""Single-snapshot group waits and isolated concurrent readers through the public HTTP handler."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import api as private_find_api, matches as private_matches
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class GroupRead(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    read = prior.Snapshot.read
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli
    options = ('--snapshot-matches', '--until-matches', '1')

    @contextmanager
    def parallel(self, count=1, expected=200):
        started, receiving, release = threading.Event(), threading.Event(), threading.Event()
        scans, joined = [], []
        query = private_matches._member_query

        def observed(*args):
            scans.append(1)
            if len(scans) == 1:
                started.set()
                self.assertTrue(release.wait(8))
            return query(*args)

        class Join(Future):
            def result(self, timeout=None):
                joined.append(timeout)
                if len(joined) == count:
                    receiving.set()
                return super().result(timeout=timeout)

        def poll():
            return self.read('&matches=true&match_limit=1', status=expected)

        with (patch.object(private_find_api, 'Future', Join),
              patch.object(private_matches, '_member_query', observed),
              ThreadPoolExecutor(max_workers=count+1) as pool):
            first = pool.submit(poll)
            try:
                self.assertTrue(started.wait(5))
                more = [pool.submit(poll) for _ in range(count)]
                self.assertTrue(receiving.wait(5))
                yield release, [first, *more], scans
            finally:
                release.set()

    def test_four_simultaneous_snapshots_and_isolated_credentials(self):
        self.done(0)
        self.done(1)
        with self.parallel(3) as (release, readers, scans):
            self.read('&matches=true&match_limit=1', key='limited', status=403)
            hidden = self.read('&matches=true&match_limit=1', key='foreign')
            self.assertNotIn(FIRST, hidden.text)
            release.set()
            responses = [r.result(5) for r in readers]
        self.assertEqual(len(scans), 2)
        self.assertEqual(len({r.headers['etag'] for r in responses}), 1)
        for response in responses:
            self.assertEqual([r['matches']['items'][0]['proxy'] for r in response.json()['items']],
                             [FIRST, SECOND])
        self.read('&matches=true&match_limit=1', tag=responses[0].headers['etag'], status=304)

    def test_new_membership_snapshot_is_checked_before_reusing_any_part(self):
        self.done(0)
        self.done(1)
        with self.parallel() as (release, readers, scans):
            self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(SECOND),))
            self.conn.commit()
            release.set()
            a, b = (r.result(5) for r in readers)
        self.assertIn(SECOND, a.text)
        self.assertNotIn(SECOND, b.text)
        self.assertIn(FIRST, b.text)
        self.assertEqual(len(scans), 4)

    def test_revocation_rejects_leader_and_joiner(self):
        self.done(0)
        self.done(1)
        with self.parallel(expected=403) as (release, readers, _):
            key = self.keys.principals[OWNER]
            self.keys.principals[OWNER] = replace(key, permissions=frozenset({'jobs.read'}))
            release.set()
            for task in readers:
                result = task.result(5)
                self.assertNotIn('192.0.2.', result.text)
                self.assertNotIn('etag', result.headers)

    def run_wait(self, *, lose_first=False):
        self.done(0)
        send = httpx.AsyncClient.send
        requests = []

        async def update(client, request, **kw):
            result = await send(client, request, **kw)
            self.assertEqual(request.url.path, '/v1/jobs/progress')
            self.assertEqual(request.url.params['match_limit'], '1')
            self.assertEqual(request.url.params['min_valid_seconds'], '60')
            if not requests:
                self.assertNotIn('if-none-match', request.headers)
                self.done(1)
                if lose_first:
                    self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
                    self.conn.commit()
            else:
                self.assertEqual(request.headers['if-none-match'], requests[0])
                self.assertIn('wait_s', request.url.params)
            requests.append(result.headers.get('etag'))
            return result

        with patch.object(httpx.AsyncClient, 'send', update):
            output = self.cli(*self.options, '--max-requests', '2', '--min-valid-seconds', '60',
                              expected=4 if lose_first else 0)
        self.assertEqual(len(requests), 2)
        return output

    def test_wait_for_all_jobs_in_same_snapshot(self):
        result, = self.run_wait()
        self.assertEqual([j['items'][0]['proxy'] for j in result['jobs']], [FIRST, SECOND])
        self.assertEqual({j['as_of'] for j in result['jobs']}, {result['as_of']})

    def test_no_union_of_answers_from_different_polls(self):
        self.assertEqual(self.run_wait(lose_first=True), [])
        self.assertEqual(self.error, 'match_shortfall')

    def test_no_output_on_request_limit_and_bad_limits(self):
        self.assertEqual(self.cli(*self.options, '--max-requests', '1', expected=3), [])
        self.assertEqual(self.error, 'request_limit')
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            self.assertEqual(self.cli(*self.options, '--match-limit', '2', expected=2), [])
            self.assertEqual(self.cli('--snapshot-matches', '--until-matches', '501', expected=2), [])
            self.assertEqual(self.cli('--snapshot-matches', '--match-checkpoint', str(self.home / 'cp'), expected=2), [])
        self.assertFalse((self.home / 'cp').exists())

    def test_terminal_row_aged_in_transit_gets_only_one_unconditional_refill(self):
        from types import SimpleNamespace
        from proxy_workbench.proxies.jobs import watch as watch_jobs

        self.complete(FIRST, lifetime=65)
        self.store.finish(self.job)
        self.done(1)
        send = httpx.AsyncClient.send
        reads = []

        async def age(client, request, **kw):
            self.assertNotIn('if-none-match', request.headers)
            result = await send(client, request, **kw)
            reads.append(request.url.path)
            # Let the response cross its margin while in transit. The second
            # read must ask for both jobs again, even when one stays valid.
            self.now += 64
            return result

        with (patch.object(httpx.AsyncClient, 'send', age),
              patch.object(watch_jobs, 'time', SimpleNamespace(time=lambda: self.now))):
            self.assertEqual(self.cli(*self.options, '--min-valid-seconds', '2', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')
        self.assertEqual(reads, ['/v1/jobs/progress'] * 2)
