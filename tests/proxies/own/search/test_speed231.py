"""Exercise both join orders for ranked job matches through loopback HTTP."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from tests.proxies.checks import test_jobrank225 as fixture
from tests.proxies.jobs.test_progress225 import timings


FILTERS = '&min_valid_seconds=120&max_latency_ms=10&sort=latency'


class ExpiringQueue(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def expiring(self):
        self.prepare(512, reused_from=510, want=3)
        for i, address in enumerate(self.addresses):
            until = self.now + (-2 if i < 250 else 60 if i < 500 else 600)
            self.conn.execute("""UPDATE results SET valid_until=?, payload=json_set(
                              payload,'$.valid_until',?,'$.latency_ms',?) WHERE proxy=?""",
                              (until, until, i % 10, address))
        self.conn.commit()

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires ranked SQLite reader')
    def test_address_lookups_limited_to_sample_and_survivors_on_both_routes(self):
        self.expiring()
        member_query = private_matches._member_query
        seen = set()

        def visit(address):
            seen.add(address)
            return True

        def trace(conn, job, geo):
            condition, params = member_query(conn, job, geo)
            conn.create_function('visit', 1, visit)
            return condition + ' AND visit(e.canonical)', params

        with patch.object(private_matches, '_member_query', trace):
            first = self.poll(suffix=FILTERS)
            self.assertTrue(seen.issuperset(self.addresses[500:]))
            self.assertLessEqual(len(seen), 16 + 12)
            seen.clear()
            path = '/v1/jobs/progress?ids=' + self.job.id + '&matches=true' + FILTERS
            headers = {'Authorization': 'Bearer owner'}
            batch = self.http.get(path, headers=headers)
            self.assertEqual(batch.status_code, 200)
            self.assertEqual(batch.json()['items'][0]['matches'], first.json()['matches'])
            self.assertTrue(seen.issuperset(self.addresses[500:]))
            self.assertLessEqual(len(seen), 16 + 12)
            seen.clear()
            self.poll(first.headers['etag'], 304, suffix=FILTERS)
            headers['If-None-Match'] = batch.headers['etag']
            self.assertEqual(self.http.get(path, headers=headers).status_code, 304)
            self.assertFalse(seen)

    def test_sparse_country_filter_still_visits_members_beyond_the_sample(self):
        self.expiring()
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy<?", (self.addresses[-3],))
        self.conn.commit()
        first = self.compare(FILTERS)
        expected = [self.addresses[i] for i in (510, 511, 509)]
        self.assertEqual([r['proxy'] for r in first.json()['matches']['items']], expected)
        self.conn.execute("UPDATE candidate_meta SET country='NL'")
        self.conn.commit()
        updated = self.poll(first.headers['etag'], suffix=FILTERS)
        expected = [self.addresses[i] for i in (510, 500, 511)]
        self.assertEqual([r['proxy'] for r in updated.json()['matches']['items']], expected)

    def test_column_disagreement_escaped_keys_and_revoked_membership(self):
        self.expiring()
        a = self.addresses
        # The deadline column alone cannot exclude a measurement. Python
        # sees the last spelling of a key, which can also be escaped.
        until = self.now + 121
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (until, a[0]))
        for address, name in ((a[1], 'valid_until'), (a[2], r'valid_\u0075ntil')):
            self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1) || ?
                                 WHERE proxy=?""", (f',"{name}":{until}}}', address))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[510]),))
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?", (db.endpoint_id(a[511]),))
        timings(self.conn, ((0, address) for address in a[:3]))
        first = self.compare(FILTERS)
        self.assertEqual([r['proxy'] for r in first.json()['matches']['items']], a[:3])
        self.now += 1
        updated = self.poll(first.headers['etag'], suffix=FILTERS)
        self.assertEqual([r['proxy'] for r in updated.json()['matches']['items']], a[500:503])
