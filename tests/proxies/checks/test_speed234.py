"""Bound membership checks for latency rankings on private job snapshots."""
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobrank225 as fixture


FILTERS = '&sort=latency&min_valid_seconds=120&max_latency_ms=5'


class FastestQueue(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def batch(self, tag=None, status=200):
        path = '/v1/jobs/progress?ids=' + self.job.id + '&matches=true' + FILTERS
        headers = {'Authorization': 'Bearer owner'}
        if tag:
            headers['If-None-Match'] = tag
        response = self.http.get(path, headers=headers)
        self.assertEqual(response.status_code, status, response.text[:200])
        return response

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_only_sample_and_leading_page_need_membership_checks(self):
        self.prepare(5000, reused_from=4980)
        query = private_matches._member_query
        seen = set()

        def trace(conn, job, geo):
            condition, params = query(conn, job, geo)
            conn.create_function('visit', 1, lambda address: seen.add(address) or 1)
            return condition + ' AND visit(e.canonical)', params

        with patch.object(private_matches, '_member_query', trace):
            for latency in (50, 5):
                # First the ceiling excludes most rows. Then all rows tie
                # and the last twenty win because they are reused.
                self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',
                                  CASE WHEN proxy<? THEN ? ELSE 5 END)""", (self.addresses[-20], latency))
                self.conn.commit()
                seen.clear()
                first = self.poll(suffix=FILTERS)
                found = first.json()['matches']
                self.assertEqual([item['proxy'] for item in found['items']], self.addresses[-20:])
                self.assertTrue(seen.issuperset(self.addresses[-20:]))
                self.assertLessEqual(len(seen), 16 + 20)
                seen.clear()
                batch = self.batch()
                self.assertEqual(batch.json()['items'][0]['matches'], found)
                self.assertTrue(seen.issuperset(self.addresses[-20:]))
                self.assertLessEqual(len(seen), 16 + 20)
                seen.clear()
                self.poll(first.headers['etag'], 304, suffix=FILTERS)
                self.batch(batch.headers['etag'], 304)
                self.assertFalse(seen)

    def test_replenish_after_ineligible_page_future_and_revocation(self):
        self.prepare(512, reused_from=512, want=3)
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5)")
        self.conn.executemany("UPDATE membership SET origin='public' WHERE endpoint_id=?",
                              [(db.endpoint_id(addr),) for addr in a[:16]])
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (a[16],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[17]),))
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?", (db.endpoint_id(a[18]),))
        self.conn.execute("UPDATE results SET proxy=? WHERE proxy=?", (a[20], a[19]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 120, a[21]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?,'$.latency_ms',99) WHERE proxy=?",
                          (self.now + 1, a[-1]))
        self.conn.commit()
        first = self.compare(FILTERS)
        self.assertNotIn('etag', first.headers)
        self.assertEqual([r['proxy'] for r in first.json()['matches']['items']], [a[20], a[22], a[23]])
        self.assertEqual(self.batch().json()['items'][0]['matches'], first.json()['matches'])
        self.now += 1
        self.assertIn('etag', self.compare(FILTERS).headers)

        decode = proxytool._decode_measurement

        def revoke(*args):
            owner = self.keys.principals['owner']
            self.keys.principals['owner'] = replace(owner, permissions=owner.permissions - {'read.results.detail'})
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', revoke):
            denied = self.batch(status=403)
        self.assertNotIn('etag', denied.headers)
        self.assertNotIn('192.0.2.', denied.text)
