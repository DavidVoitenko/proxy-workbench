"""Bound the shortlist for private latency reads and verify uncertain cutoffs."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_jobrank225 as fixture


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class BoundedRanking(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def test_bounded_dense_and_sparse_rankings_with_untimed_ties_and_duplicates(self):
        self.prepare(4096, reused_from=4000)
        a = self.addresses
        # Corrupt result addresses cannot match the canonical address.
        self.conn.execute("UPDATE results SET proxy=CAST(x'ff' AS TEXT) WHERE proxy=?", (a[-1],))
        self.conn.execute("""INSERT INTO job_item(job_id,item_id,endpoint_id,state,observation_id)
                          SELECT job_id,'legacy-' || item_id,endpoint_id,'partial',observation_id
                          FROM job_item WHERE job_id=?""", (self.job.id,))
        self.conn.commit()
        for sparse in (False, True):
            if sparse:
                self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy<?", (a[2800],))
                self.conn.commit()
            with (self.subTest(sparse=sparse),
                  patch.object(quick_find, '_ordered_matches', wraps=quick_find._ordered_matches) as read,
                  patch.object(private_matches, '_member_rows', side_effect=AssertionError('full read'))):
                reply = self.poll(suffix=fixture.RANK)
                self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']], a[4000:4020])
                members, ranked = read.call_args.args[:2]
                self.assertLessEqual(len(ranked), 512)
                self.assertEqual(len({hint[-1] for hint in ranked}), len(ranked))
                self.assertEqual(members is not None, sparse)
                if sparse:
                    self.assertEqual(len(members), len(ranked))
                self.poll(reply.headers['etag'], 304, suffix=fixture.RANK)
                self.assertEqual(read.call_count, 1)

    def test_rejected_prefix_replenishes_beyond_the_reserve(self):
        self.prepare(1600, reused_from=1600)
        a = self.addresses
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',5,
                          '$.endpoint_id','other') WHERE proxy<?""", (a[900],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5) WHERE proxy>=?",
                          (a[900],))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[900]),))
        self.conn.execute("UPDATE results SET proxy=? WHERE proxy=?", (a[-1], a[901]))
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?",
                          (db.endpoint_id(a[902]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 120, a[903]))
        self.conn.commit()
        suffix = fixture.RANK + '&max_latency_ms=5&min_valid_seconds=120'
        with patch.object(quick_find, '_ordered_matches', wraps=quick_find._ordered_matches) as read:
            reply = self.compare(suffix)
            self.assertTrue(read.called)
        self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']], a[904:924])
        group = self.http.get('/v1/jobs/progress?ids=' + self.job.id + '&matches=true&match_limit=7' + suffix,
                              headers={'Authorization': 'Bearer owner'})
        self.assertEqual(group.status_code, 200)
        self.assertEqual([i['proxy'] for i in group.json()['items'][0]['matches']['items']], a[904:911])

    def test_full_page_of_ambiguous_hints_cannot_hide_a_faster_or_future_result(self):
        self.prepare(1800)
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',2)")
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1) || ?
                          WHERE proxy>=? AND proxy<?""", (r',"latency_\u006ds":9}', a[800], a[1600]))
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                          || ',"latency_ms":0}' WHERE proxy=?""", (a[-2],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?,'$.latency_ms',99) "
                          "WHERE proxy=?", (self.now + 1, a[-1]))
        self.conn.commit()
        suffix = fixture.RANK + '&max_latency_ms=10'
        with patch.object(quick_find, '_ordered_matches', wraps=quick_find._ordered_matches) as read:
            answer = self.compare(suffix)
            self.assertTrue(read.called)
        self.assertNotIn('etag', answer.headers)
        self.assertEqual([i['proxy'] for i in answer.json()['matches']['items']], [a[-2]] + a[:19])
        self.now += 1
        self.assertIn('etag', self.compare(suffix).headers)
