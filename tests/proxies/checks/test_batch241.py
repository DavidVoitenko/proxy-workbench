"""Short private snapshots through the authenticated loopback handler."""
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.results import match_union
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobrank225 as ranked
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, SECOND


class ShortUnion(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    another = prior.Snapshot.another
    read = prior.Snapshot.read
    complete = prior.Snapshot.complete
    prepare = quota.QuotaWait.prepare

    def test_count_capped_candidates_before_group_ranking(self):
        self.prepare((FIRST, SECOND, quota.THIRD, quota.FOURTH), (FIRST, quota.FIFTH))
        timings(self.conn, enumerate((FIRST, SECOND, quota.THIRD, quota.FOURTH, quota.FIFTH), 1))
        options = '&matches=true&sort=latency&max_latency_ms=4'
        # Five admitted measurements, four distinct addresses, one in job two.
        with patch.object(match_union, 'unique_matches', side_effect=AssertionError('unnecessary ranking')):
            for target, extra in ((6, ''), (5, ''), (4, '&min_per_job=2')):
                path = options + f'&until_unique={target}' + extra
                first = self.read(path)
                self.assertNotIn('192.0.2.', first.text)
                self.assertEqual(first.json()['union'], dict(type='matches.union', ready=False,
                                 as_of=self.now, found=4, missing=target - 4, reused=0, items=[]))
                self.read(path, tag=first.headers['etag'], status=304)
            self.read(options + '&until_unique=7', status=400)
            self.read(options + '&until_unique=6&min_per_job=3', status=400)
        timings(self.conn, [(1, quota.FIFTH)])
        result = self.read(options + '&until_unique=4&min_per_job=2', tag=first.headers['etag']).json()['union']
        self.assertTrue(result['ready'])
        self.assertEqual([item['proxy'] for item in result['items'] if item['job_id'] == self.ids[1]],
                         [FIRST, quota.FIFTH])


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class ShortProbe(unittest.TestCase):
    now = ranked.RankedJob.now
    setUp = ranked.RankedJob.setUp
    prepare = ranked.RankedJob.prepare
    poll = ranked.RankedJob.poll
    compare = ranked.RankedJob.compare

    def test_exhausted_probe_is_not_repeated_and_keeps_exact_ties(self):
        self.prepare(512, reused_from=510, want=20)
        a = self.addresses
        query = private_matches._member_query
        scans = []

        def trace(conn, job, geo):
            def count(sql):
                if 'r.observation_id IS j.observation_id' in sql:
                    scans.append(1)
            conn.set_trace_callback(count)
            return query(conn, job, geo)

        options = f'/v1/jobs/progress?ids={self.job.id}&matches=true&sort=latency&min_valid_seconds=120'
        headers = {'Authorization': 'Bearer owner'}
        for count in (0, 12, 31, 32, 70):
            boundary = a[-count] if count else 'z'
            self.conn.execute("""UPDATE results SET valid_until=CASE WHEN proxy<? THEN ? ELSE ? END""",
                              (boundary, self.now + 60, self.now + 600))
            self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.valid_until',valid_until,
                                      '$.latency_ms',5)""")
            self.conn.commit()
            for extra in ('', '&until_unique=20'):
                scans.clear()
                with patch.object(private_matches, '_member_query', trace):
                    response = self.http.get(options + extra, headers=headers)
                self.assertEqual(response.status_code, 200)
                if count < 32:
                    self.assertEqual(len(scans), 1)
                page = response.json()
                matches = page['union'] if extra else page['items'][0]['matches']
                self.assertEqual(matches['found'], min(count, 20))
                expected = [] if not count or (extra and count < 20) else a[-2:] + a[-count:-2][:18]
                self.assertEqual([r['proxy'] for r in matches['items']], expected)

    def test_future_slow_and_restricted_results_in_the_short_probe(self):
        self.prepare(100)
        a = self.addresses
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'))
                             WHERE proxy<?""", (a[-6],))
        timings(self.conn, enumerate(a[-6:]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, a[-1]))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[-2]),))
        self.conn.commit()
        suffix = '&sort=latency&max_latency_ms=4'
        first = self.compare(suffix)
        self.assertNotIn('etag', first.headers)
        self.assertEqual([r['proxy'] for r in first.json()['matches']['items']], a[-6:-2])
        self.now += 1
        self.assertIn('etag', self.compare(suffix).headers)
        decode = proxytool._decode_measurement

        def revoke(*args):
            owner = self.keys.principals['owner']
            self.keys.principals['owner'] = replace(owner, permissions=owner.permissions - {'read.results.detail'})
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', revoke):
            denied = self.http.get(f'/v1/jobs/progress?ids={self.job.id}&matches=true&until_unique=20' + suffix,
                                   headers={'Authorization': 'Bearer owner'})
        self.assertEqual(denied.status_code, 403)
        self.assertNotIn('etag', denied.headers)
        self.assertNotIn('192.0.2.', denied.text)
