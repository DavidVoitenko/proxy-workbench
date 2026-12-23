"""Default-order matches in a changing private job, over loopback HTTP."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from tests.proxies.checks import test_jobrank225 as fixture


class ChangingJob(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll

    def test_direct_then_late_mixed_and_early_reuse_in_one_running_job(self):
        self.prepare(5000, reused_from=5000)
        self.work.jobs().start(self.job.id)
        a = self.addresses
        read = private_matches._member_rows
        visited = []

        def track(*args):
            for row in read(*args):
                visited.append(row[1])
                yield row

        tag = None
        for start, expected in ((5000, a[:20]), (4991, a[-9:] + a[:11]),
                                (4980, a[-20:]), (0, a[:20])):
            if start < len(a):
                self.conn.execute("""UPDATE results SET job_id='old',payload=json_set(payload,'$.job_id','old')
                                     WHERE proxy>=?""", (a[start],))
                self.conn.commit()
            visited.clear()
            with self.subTest(start=start), patch.object(private_matches, '_member_rows', track):
                response = self.poll(tag)
                result = response.json()['matches']
                self.assertEqual([item['proxy'] for item in result['items']], expected)
                self.assertEqual(result['reused'], min(20, 5000 - start))
                # Count the rows entering Python rather than testing elapsed time.
                self.assertLessEqual(len(visited), 128 + result['reused'] if start else 64)
                tag = response.headers['etag']
                self.poll(tag, 304)
        for key, status in (('other', 404), ('limited', 403)):
            self.assertNotIn('192.0.2.', self.poll(tag, status, key=key).text)

    def test_uncertain_and_ineligible_tail_matches_exhaustive_selection(self):
        self.prepare(600, reused_from=600)
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.job_id','old') WHERE proxy>=?", (a[-11],))
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.job_id') WHERE proxy=?", (a[-12],))
        for i, suffix in enumerate(('"job_id":"previous"', r'"job\u005fid":"previous"', '"job_id":null')):
            self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1)||','||?||'}'
                                 WHERE proxy=?""", (suffix, a[128 + i]))
        self.conn.execute("UPDATE results SET payload=CAST(payload AS BLOB) WHERE proxy=?", (a[128],))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (a[-11],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now, a[-10]))
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE endpoint_id=?", (db.endpoint_id(a[-9]),))
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?", (db.endpoint_id(a[-8]),))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[-7]),))
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (a[-6],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[-5]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) WHERE proxy=?",
                          (a[-4],))
        self.conn.execute("UPDATE job_item SET state='partial' WHERE endpoint_id=?", (db.endpoint_id(a[-3]),))
        self.conn.execute("UPDATE results SET valid_until=? WHERE proxy=?", (self.now - 30, a[-2]))
        self.conn.execute("UPDATE results SET job_id='old' WHERE proxy=?", (a[131],))
        self.conn.commit()
        for legacy in (False, True):
            if legacy:
                self.conn.execute("UPDATE job_item SET item_id='legacy' WHERE endpoint_id=?", (db.endpoint_id(a[129]),))
                self.conn.commit()
            actual = self.poll().json()['matches']
            self.assertEqual(actual, collection_find._results(self.work, self.conn, self.job, now=self.now))
            self.assertEqual([x['proxy'] for x in actual['items'] if x['reused']], a[128:131] + [a[-12]] + a[-3:])
