"""Distinct private results from a single authorized group snapshot on loopback."""
import asyncio
from io import StringIO
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import job_reads as api_job_reads
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class UniqueWait(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    read = prior.Snapshot.read
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli
    one = ('--snapshot-matches', '--until-unique', '1')
    two = ('--snapshot-matches', '--until-unique', '2')

    def test_first_n_and_global_ranking(self):
        self.done(0)
        self.done(1)
        timings(self.conn, [(11, FIRST), (5, SECOND)])
        first, = self.cli(*self.one, '--max-requests', '1')
        self.assertEqual(first['type'], 'matches.union')
        self.assertEqual((first['found'], first['missing'], first['reused']), (1, 0, 0))
        self.assertEqual(first['as_of'], self.now)
        self.assertEqual([(r['proxy'], r['job_id']) for r in first['items']], [(FIRST, self.ids[0])])
        self.assertNotIn(SECOND, json.dumps(first))
        both, = self.cli(*self.two, '--match-limit', '1', '--sort', 'latency', '--format', 'jsonl',
                         '--max-latency-ms', '11', '--min-valid-seconds', '60', '--max-requests', '1')
        self.assertEqual([(r['proxy'], r['latency_ms']) for r in both['items']], [(SECOND, 5), (FIRST, 11)])
        self.assertEqual(self.cli(*self.two, '--max-latency-ms', '10', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')

    def test_terminal_job_can_contribute_nothing(self):
        self.store.cancel(self.ids[1])
        self.complete(FIRST)
        self.complete(SECOND)
        result, = self.cli(*self.two, '--max-requests', '1')
        self.assertEqual([r['job_id'] for r in result['items']], [self.job, self.job])

    def test_duplicate_is_one_measurement_and_best_eligible_copy_wins(self):
        self.done(0)
        self.done(1)
        timings(self.conn, [(11, FIRST), (5, SECOND)])
        page = self.read('&matches=true&match_limit=1&sort=latency').json()
        second = page['items'][1]['matches']
        second['items'][0].update(proxy=FIRST, country='GB', reused=True, note='private-note')
        second['reused'] = 1
        with patch.object(api_job_reads, 'progress_matches', return_value=page):
            self.assertEqual(self.cli(*self.two, '--max-requests', '1', expected=4), [])
            self.assertEqual(self.error, 'match_shortfall')
            first, = self.cli(*self.one, '--max-requests', '1')
            self.assertEqual(first['items'][0]['job_id'], self.ids[0])
            best, = self.cli(*self.one, '--sort', 'latency', '--max-requests', '1')
            self.assertEqual(best['reused'], 1)
            row, = best['items']
            self.assertEqual((row['proxy'], row['job_id'], row['latency_ms'], row['country']),
                             (FIRST, self.ids[1], 5, 'GB'))

    def test_one_group_tag_and_no_accumulation_from_prior_polls(self):
        self.done(0)
        send = httpx.AsyncClient.send
        tags = []

        async def change(client, request, **kwargs):
            self.assertEqual((request.method, request.url.path), ('GET', '/v1/jobs/progress'))
            self.assertEqual(request.url.params['match_limit'], '2')
            self.assertEqual(request.headers.get('if-none-match'), tags[-1] if tags else None)
            result = await send(client, request, **kwargs)
            tags.append(result.headers['etag'])
            if len(tags) == 1:
                self.done(1)
                self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (db.endpoint_id(FIRST),))
                self.conn.commit()
            return result

        with patch.object(httpx.AsyncClient, 'send', change):
            self.assertEqual(self.cli(*self.two, '--max-requests', '2', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')
        self.assertEqual(len(tags), 2)

    def test_every_job_is_required_even_when_first_can_satisfy_goal(self):
        self.done(0)
        self.done(1)
        with patch.object(self, 'ids', [self.job, 'missing']):
            self.assertEqual(self.cli(*self.one, expected=2), [])
            self.assertEqual(self.error, 'job_unavailable')
        for key in ('foreign', 'limited'):
            self.assertEqual(self.cli(*self.one, key=key, expected=2), [])
        page = self.read('&matches=true&match_limit=1').json()
        last = page['items'][1]['matches']
        for obj, updates in ((page, dict(visible=1)), (last, dict(as_of=self.now-1)),
                             (last['items'][0], dict(proxy='http://secret@192.0.2.2:8002'))):
            with patch.dict(obj, updates), patch.object(api_job_reads, 'progress_matches', return_value=page):
                self.assertEqual(self.cli(*self.one, '--max-requests', '1', expected=2), [])

    def test_reject_bad_options_before_network(self):
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for args in (('--until-unique', '1'), ('--batch-matches', '--until-unique', '1'),
                         (*self.one, '--until-matches', '1'), (*self.one, '--resume', 'forbidden'),
                         ('--snapshot-matches', '--until-unique', '3', '--match-limit', '1'),
                         ('--snapshot-matches', '--until-unique', '0'),
                         ('--snapshot-matches', '--until-unique', '1001')):
                self.assertEqual(self.cli(*args, expected=2), [])
            with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_limit'):
                asyncio.run(watch_jobs.watch_jobs(self.ids, snapshot_matches=True, until_unique=True))

    def test_reselect_on_expiry_and_check_after_flush(self):
        self.complete(FIRST, lifetime=45)
        self.store.finish(self.job)
        self.done(1)
        emit = watch_jobs._line
        with patch.object(watch_jobs, 'time') as clock:
            clock.time.return_value = self.now

            def age(row):
                clock.time.return_value = self.now + 15
                return emit(row)

            with patch.object(watch_jobs, '_line', age):
                result, = self.cli(*self.one, '--min-valid-seconds', '30', '--max-requests', '1')
            self.assertEqual([r['proxy'] for r in result['items']], [SECOND])
            out = StringIO()
            out.flush = lambda: setattr(clock.time, 'return_value', self.now + 600)
            with self.assertRaisesRegex(watch_jobs.WatchError, 'matches_expired'):
                asyncio.run(watch_jobs.watch_jobs(self.ids, api_port=self.port, snapshot_matches=True,
                                                  until_unique=1, output=out))

    def pause(self):
        self.done(0)
        path = self.home / 'union.wait'
        out = StringIO()
        deliver = watch_jobs._deliver_snapshot

        def interrupt(*args, **kwargs):
            self.assertFalse(deliver(*args, **kwargs)[0])
            raise asyncio.CancelledError

        with patch.object(watch_jobs, '_deliver_snapshot', interrupt), self.assertRaises(asyncio.CancelledError):
            asyncio.run(watch_jobs.watch_jobs(self.ids, api_port=self.port, snapshot_matches=True, until_unique=2,
                                              min_valid_seconds=30, wait_s=1, max_seconds=60, max_requests=2,
                                              match_checkpoint=path, output=out))
        self.assertEqual(out.getvalue(), '')
        for token in (*self.ids, FIRST, SECOND, OWNER, 'private-note', 'W/"', 'matches.union'):
            self.assertNotIn(token, path.read_text())
        self.path = path
        self.resume = ('--min-valid-seconds', '30', '--max-seconds', '60', '--max-requests', '2',
                       '--resume-matches', str(path))
        return json.loads(path.read_text())

    def test_restart_binds_mode_goal_cap_and_budget_and_fetches_again(self):
        saved = self.pause()
        self.assertEqual(saved['requests'], 1)
        self.done(1)
        send = httpx.AsyncClient.send

        async def fresh(client, request, **kwargs):
            self.assertNotIn('if-none-match', request.headers)
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for args in (('--snapshot-matches', '--until-matches', '2'), self.one,
                         (*self.two, '--match-limit', '1'), (*self.two, '--sort', 'latency')):
                self.assertEqual(self.cli(*args, *self.resume, expected=2), [])
                self.assertEqual(self.error, 'checkpoint_mismatch')
        with patch.object(httpx.AsyncClient, 'send', fresh):
            result, = self.cli(*self.two, *self.resume)
        self.assertEqual([r['proxy'] for r in result['items']], [FIRST, SECOND])
        final = json.loads(self.path.read_text())
        self.assertEqual(final['deadline'], saved['deadline'])
        self.assertEqual(final['requests'], 0)
        self.assertLess(final['budget'], saved['budget'])
        self.assertTrue(final['closed'])
        self.assertEqual(self.cli(*self.two, *self.resume, expected=2), [])
        self.assertEqual(self.error, 'checkpoint_closed')

    def test_resume_does_not_restore_revoked_access_or_request_limit(self):
        self.pause()
        self.done(1)
        del self.keys.principals[OWNER]
        self.assertEqual(self.cli(*self.two, *self.resume, expected=2), [])
        self.assertEqual(self.error, 'access_denied')
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            self.assertEqual(self.cli(*self.two, *self.resume, expected=3), [])
            self.assertEqual(self.error, 'request_limit')

    def test_time_away_is_charged_before_access(self):
        saved = self.pause()
        with (patch.object(watch_jobs, 'time') as clock,
              patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError)):
            clock.time.return_value = saved['deadline']
            self.assertEqual(self.cli(*self.two, *self.resume, expected=3), [])
            self.assertEqual(self.error, 'time_limit')

    def test_terminal_age_out_has_only_one_refill(self):
        self.complete(FIRST, lifetime=45)
        self.store.finish(self.job)
        self.done(1)
        send = httpx.AsyncClient.send
        reads = []

        async def fresh(client, request, **kwargs):
            self.assertNotIn('if-none-match', request.headers)
            reads.append(request.url.path)
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', fresh):
            self.assertEqual(self.cli(*self.two, '--max-requests', '2', '--min-valid-seconds', '30', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')
        self.assertEqual(reads, ['/v1/jobs/progress'] * 2)

    def test_unchanged_group_then_a_new_match_completes_the_union(self):
        self.done(0)
        send = httpx.AsyncClient.send
        replies = []

        async def update(client, request, **kwargs):
            self.assertEqual(request.url.params['ids'], ','.join(self.ids))
            self.assertEqual(request.url.params['min_valid_seconds'], '60')
            if replies:
                self.assertEqual(request.headers['if-none-match'], replies[0].headers['etag'])
                self.assertEqual(request.url.params['wait_s'], '1')
            reply = await send(client, request, **kwargs)
            replies.append(reply)
            if len(replies) == 2:
                self.done(1)
            return reply

        with patch.object(httpx.AsyncClient, 'send', update):
            result, = self.cli(*self.two, '--max-requests', '3', '--min-valid-seconds', '60')
        self.assertEqual([reply.status_code for reply in replies], [200, 304, 200])
        self.assertEqual([r['proxy'] for r in result['items']], [FIRST, SECOND])
