"""Private collection and queue reads through the offline loopback API."""
import asyncio
from dataclasses import replace
import sqlite3
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.own.search import test_coalesce223
from tests.proxies.checks import test_jobrank225, test_search210
from tests.support.workbench_support import add_candidates, store_profile


class SavedFilters(unittest.TestCase):
    member = test_search210.DenseSearch.member
    poll = test_search210.DenseSearch.poll
    pending = test_coalesce223.SharedSelection.pending

    def setUp(self):
        test_search210.DenseSearch.setUp(self)
        self.options = dict(want=3, countries='DE,NL', protocol='http', max_items=480,
                            min_valid_seconds=30, max_latency_ms=25.5)
        # Half the approved prefix expires early. Most of the rest is too
        # slow. The last twenty addresses are fast but outside the cap.
        self.conn.execute("""UPDATE results SET payload=json_set(payload,
                             '$.valid_until',CASE WHEN proxy<? THEN ? ELSE ? END,
                             '$.latency_ms',CASE WHEN proxy>=? AND proxy<? THEN 300 ELSE 25.5 END)""",
                          (self.addresses[240], self.now + 15, self.now + 600,
                           self.addresses[240], self.addresses[470]))
        self.conn.commit()

    def test_initial_reads_share_selection_only_for_the_same_filters(self):
        for maximum in (25.5, None):
            if maximum is None:
                self.options.pop('max_latency_ms')
            with self.pending(3) as (pool, leader, blocked, release, scans, joined):
                others = [pool.submit(self.poll, **self.options) for _ in range(3)]
                self.assertTrue(blocked.wait(5))
                other = self.poll(**dict(self.options, countries='DE'))
                self.assertEqual(other.json()['eligible'], 250)
                release.set()
                results = [request.result(5) for request in [leader, *others]]
                self.assertEqual((len(scans), len(joined)), (2, 3))
            start = 470 if maximum else 240
            for reply in results:
                body = reply.json()
                self.assertEqual([r['proxy'] for r in body['items']], self.addresses[start:start + 3])
                self.assertEqual((body['eligible'], body['requests'], body['bytes']), (480, 0, 0))
                self.assertEqual(reply.headers['etag'], results[0].headers['etag'])
            self.poll(results[0].headers['etag'], 304, **self.options)

    def test_waiter_rechecks_access_and_lifetime(self):
        with self.pending() as (pool, leader, blocked, release, scans, _):
            later = pool.submit(self.poll, **self.options)
            self.assertTrue(blocked.wait(5))
            self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                              (db.endpoint_id(self.addresses[470]),))
            self.conn.commit()
            release.set()
            before, after = leader.result(5), later.result(5)
            self.assertEqual(len(scans), 2)
        self.assertEqual(before.json()['items'][0]['proxy'], self.addresses[470])
        self.assertEqual(after.json()['items'][0]['proxy'], self.addresses[471])
        self.now += 570
        self.assertEqual(self.poll(after.headers['etag'], **self.options).json()['items'], [])

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_mixed_exclusions_preserve_ambiguous_and_future_observations(self):
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, self.addresses[250]))
        self.conn.execute("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                          (r',"latency_\u006ds":1}', self.addresses[260]))
        self.conn.commit()
        connect = self.service.connection

        def limited():
            conn = connect()
            # A 400-address page must leave room for both pairs of bounds.
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 406)
            return conn

        for sort in ({}, dict(sort='latency')):
            query = dict(self.options, **sort)
            with (patch.object(self.service, 'connection', limited),
                  patch.object(quick_find, '_latency_bound', wraps=quick_find._latency_bound) as exact):
                first = self.poll(**query)
                self.assertLessEqual(exact.call_count, 12)
            self.assertNotIn('etag', first.headers)
            self.assertEqual([i['proxy'] for i in first.json()['items']],
                             [self.addresses[260], *self.addresses[470:472]])
            with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
                exhaustive = self.poll(**query)
            self.assertEqual(first.json()['items'], exhaustive.json()['items'])
        self.now += 1
        self.assertIn('etag', self.poll(**self.options).headers)


class QueueFilters(unittest.TestCase):
    now = test_jobrank225.RankedJob.now
    setUp = test_jobrank225.RankedJob.setUp
    prepare = test_jobrank225.RankedJob.prepare
    poll = test_jobrank225.RankedJob.poll

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_expired_or_slow_prefix_without_lifetime_margin(self):
        self.prepare(5000, reused_from=4998, want=3)
        a = self.addresses
        read = private_matches._member_rows
        visited = []

        def track(*args):
            for row in read(*args):
                visited.append(row[1])
                yield row

        for expired in (True, False):
            until = self.now - 5 if expired else self.now + 600
            self.conn.execute("""UPDATE results SET valid_until=?,payload=json_set(payload,
                              '$.valid_until',?,'$.latency_ms',300) WHERE proxy<?""", (until, until, a[-8]))
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',25.5) WHERE proxy>=?",
                              (a[-8],))
            self.conn.commit()
            suffix = '&progress=true' + ('' if expired else '&max_latency_ms=25.5')
            with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
                expected = self.poll(suffix=suffix)
            visited.clear()
            with (patch.object(private_matches, '_member_rows', track),
                  patch.object(quick_find, '_latency_bound', wraps=quick_find._latency_bound) as exact):
                reply = self.poll(suffix=suffix)
                self.assertEqual(reply.json(), expected.json())
                self.assertEqual([r['proxy'] for r in reply.json()['matches']['items']], a[-2:] + [a[-8]])
                self.poll(reply.headers['etag'], 304, suffix=suffix)
                self.assertEqual(visited, a[-8:])
                self.assertLessEqual(exact.call_count, 16 + 2 * 8)

    def test_latency_read_refills_once_at_expiry_in_the_original_snapshot(self):
        self.prepare(512, want=3)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',2)")
        decode = proxytool._decode_measurement
        for suffix in ('&max_latency_ms=2', '&sort=latency'):
            before = self.now
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                              (before + 1, self.addresses[0]))
            self.conn.commit()

            def advance(*args):
                self.now = before + 1
                return decode(*args)

            with (patch.object(proxytool, '_decode_measurement', advance),
                  patch.object(private_matches, 'accepted', wraps=private_matches.accepted) as reads):
                reply = self.poll(suffix=suffix)
                self.assertEqual(reads.call_count, 2)
                self.assertIs(reads.call_args_list[0].args[0].conn, reads.call_args_list[1].args[0].conn)
            self.assertNotIn('etag', reply.headers)
            current = reply.json()['matches']
            self.assertEqual(current['as_of'], self.now)
            self.assertEqual([row['proxy'] for row in current['items']], self.addresses[1:4])

    def test_pause_resume_and_approved_successor_keep_one_budget(self):
        # Exercise the actual worker. Only the proxy transport is simulated.
        self.now = time.time() + 30
        owner = self.keys.principals['owner']
        self.keys.principals['owner'] = replace(owner, permissions=owner.permissions | {'jobs.submit', 'jobs.control'})
        config = proxytool.validate_targets([dict(url='https://service.invalid/ready', contains='healthy')],
                                            SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        store_profile(self.conn, 'local', config)
        addresses = [f'http://192.0.2.{i}:8080' for i in range(1, 9)]
        add_candidates(self.conn, addresses, collection_id=self.group, origin='manual')
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,?)",
                              [(a, 'NL' if i else 'DE') for i, a in enumerate(addresses)])
        self.conn.commit()
        body = dict(collection_id=self.group, profile_id='local', profile_revision=1, private_find=True,
                    no_sources=True, countries='NL', protocol='http', want=2, workers=1, rate=80,
                    budget=dict(max_items=3, max_requests=7, max_seconds=30, max_bytes=1024))
        calls = []

        def post(path, data, key=None, status=200):
            headers = {'Authorization': 'Bearer owner'}
            if key:
                headers['Idempotency-Key'] = key
            response = self.http.post('/v1/' + path, json=data, headers=headers)
            self.assertEqual(response.status_code, status, response.text[:200])
            return response.json()

        def run(job, state):
            result, = jobrunner.JobRunner(self.work.data).run_pending()
            self.assertEqual((result['job_id'], result['state']), (job, state), result)
            self.job = self.work.jobs().job(job)
            return self.poll(suffix='&progress=true&max_latency_ms=1000')

        def client(proxy, config):
            async def answer(request):
                calls.append(proxy)
                if len(calls) == 2:
                    # Let the worker flush the first observation while the API pauses it.
                    await asyncio.to_thread(post, 'jobs/' + root + '/pause', {}, 'pause')
                    await asyncio.Future()
                return httpx.Response(200, content=b'healthy' if len(calls) in (1, 5) else b'refused')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        plan = post('checks/plan', body)
        self.assertEqual((plan['selected'], plan['excluded']['country']), (3, 1))
        approve = dict(body, confirm_plan=True, plan_id=plan['plan_id'])
        root = post('checks/run', approve, 'root', 202)['job_id']
        with patch.object(proxytool, 'proxy_client', client):
            paused = run(root, 'paused')
            self.assertEqual((paused.json()['requests'], paused.json()['progress']['finished']), (2, 1))
            self.assertEqual(paused.json()['matches']['items'][0]['proxy'], calls[0])
            self.poll(paused.headers['etag'], 304, suffix='&progress=true&max_latency_ms=1000')
            self.poll(key='limited', code=403)
            self.poll(key='other', code=404)
            self.assertEqual(post('jobs/' + root + '/resume', {}, 'resume')['state'], 'queued')
            completed = run(root, 'succeeded').json()
            self.assertEqual((completed['requests'], completed['bytes'], completed['matches']['missing']), (4, 21, 1))
            self.assertCountEqual(calls, addresses[1:4] + [calls[1]])
            next_body = dict(body, advance_from=root)
            next_plan = post('checks/plan', next_body)
            self.assertEqual((next_plan['carried'], next_plan['queue_want']), (1, 1))
            # The worker deducts preparation and execution separately.
            # The preview deducts their sum, with one different rounding.
            remaining = next_plan['budget_remaining']
            for key in ('requests', 'bytes'):
                self.assertEqual(remaining[key], completed['budget_remaining'][key])
            self.assertAlmostEqual(remaining['seconds'], completed['budget_remaining']['seconds'],
                                   delta=time.get_clock_info('monotonic').resolution)
            approved = dict(next_body, confirm_plan=True, plan_id=next_plan['plan_id'])
            child = post('checks/run', approved, 'next', 202)['job_id']
            self.assertEqual(post('checks/run', approved, 'next', 202)['job_id'], child)
            final = run(child, 'partial')
        self.assertEqual(len(calls), 5)
        self.assertIn(calls[-1], addresses[4:7])
        self.assertEqual((final.json()['requests'], final.json()['budget_remaining']['requests']), (5, 2))
        self.assertEqual(final.json()['stop_reason'], 'want_reached')
        rows = final.json()['matches']['items']
        self.assertEqual([row['proxy'] for row in rows], sorted((calls[0], calls[-1])))
        self.now = rows[0]['valid_until']
        changed = self.poll(final.headers['etag'], suffix='&progress=true&max_latency_ms=1000')
        self.assertEqual(changed.json()['matches']['items'], rows[1:])
