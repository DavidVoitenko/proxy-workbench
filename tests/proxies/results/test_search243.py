"""Indexed country lookups in saved private job snapshots, through loopback HTTP."""
import gzip
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_jobrank225 as fixture


class CountrySnapshots(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll

    def populate(self):
        self.prepare(1500, reused_from=1490, want=5)
        db.ensure_observation_lookup(self.conn)
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy<?", (self.addresses[-40],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5)")
        self.conn.commit()

    def indexed(self, suffix, *, expected=True):
        query = private_matches._member_query
        joins = []

        def trace(conn, job, geo):
            def watch(sql):
                if 'candidate_country_lookup' in sql and 'job_item' in sql:
                    joins.append(sql)
            conn.set_trace_callback(watch)
            return query(conn, job, geo)

        with patch.object(private_matches, '_member_query', trace):
            reply = self.poll(suffix=suffix)
        self.assertEqual(bool(joins), expected)
        with patch.object(quick_find, '_rare_country_range', return_value=None):
            ordinary = self.poll(suffix=suffix)
        self.assertEqual(reply.json(), ordinary.json())
        self.assertEqual('etag' in reply.headers, 'etag' in ordinary.headers)
        return reply

    def test_ties_scope_and_observations_on_both_routes(self):
        self.populate()
        a = self.addresses
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[-10]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[-9]),))
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?", (db.endpoint_id(a[-8]),))
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?", (db.endpoint_id(a[-7]),))
        self.conn.execute("DELETE FROM job_item WHERE endpoint_id=?", (db.endpoint_id(a[-6]),))
        self.conn.execute("UPDATE candidate_meta SET country=' nl ' WHERE proxy=?", (a[-5],))
        self.conn.execute("UPDATE job_item SET state='partial' WHERE endpoint_id=?", (db.endpoint_id(a[-5]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 120, a[-4]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',1) WHERE proxy=?", (a[-20],))
        self.conn.commit()
        for order, winners in [('', [a[-5]] + a[-3:] + [a[-40]]), (fixture.RANK, [a[-20], a[-5]] + a[-3:])]:
            suffix = order + '&min_valid_seconds=120&max_latency_ms=5'
            reply = self.indexed(suffix)
            self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']], winners)
            tag = reply.headers['etag']
            self.poll(tag, 304, suffix=suffix)
            for key, status in [('other', 404), ('limited', 403)]:
                self.assertNotIn('192.0.2.', self.poll(tag, status, key=key, suffix=suffix).text)
            path = '/v1/jobs/progress?ids=' + self.job.id + '&matches=true&match_limit=2' + suffix
            batch = self.http.get(path, headers={'Authorization': 'Bearer owner'})
            self.assertEqual(batch.status_code, 200)
            self.assertEqual([i['proxy'] for i in batch.json()['items'][0]['matches']['items']], winners[:2])

    def test_full_reused_prefix_stops_before_the_probe_but_direct_rows_need_the_tail(self):
        self.populate()
        a = self.addresses
        self.conn.execute("UPDATE candidate_meta SET country='NL' WHERE proxy<?", (a[5],))
        self.conn.commit()
        first = self.indexed('')
        self.assertEqual([i['proxy'] for i in first.json()['matches']['items']], a[-10:-5])
        self.conn.execute("UPDATE results SET job_id='old',payload=json_set(payload,'$.job_id','old') "
                          "WHERE proxy<?", (a[5],))
        self.conn.commit()
        with patch.object(quick_find, '_rare_country_range', side_effect=AssertionError('unnecessary probe')):
            updated = self.poll(first.headers['etag'], suffix='')
        self.assertEqual([i['proxy'] for i in updated.json()['matches']['items']], a[:5])

    def test_empty_range_then_future_and_legacy_items(self):
        self.populate()
        a = self.addresses
        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        self.conn.commit()
        empty = self.indexed(fixture.RANK)
        self.assertEqual(empty.json()['matches']['items'], [])
        self.conn.execute("UPDATE candidate_meta SET country='NL' WHERE proxy=?", (a[-1],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, a[-1]))
        self.conn.commit()
        self.assertNotIn('etag', self.poll(empty.headers['etag'], suffix=fixture.RANK).headers)
        self.now += 1
        self.assertEqual(self.indexed(fixture.RANK).json()['matches']['found'], 1)
        self.conn.execute("UPDATE job_item SET item_id='legacy' WHERE endpoint_id=?", (db.endpoint_id(a[-1]),))
        self.conn.execute("""INSERT INTO job_item(job_id,item_id,endpoint_id,state,observation_id)
                          SELECT job_id,endpoint_id,endpoint_id,'partial','changed'
                          FROM job_item WHERE item_id='legacy'""")
        self.conn.execute("""INSERT INTO job_item(job_id,item_id,endpoint_id,state,observation_id)
                          SELECT job_id,'copy',endpoint_id,'partial',observation_id
                          FROM job_item WHERE item_id='legacy'""")
        self.conn.commit()
        for suffix in ('', fixture.RANK):
            matches = self.indexed(suffix).json()['matches']
            self.assertEqual([i['proxy'] for i in matches['items']], [a[-1]])

    def test_wide_range_missing_index_and_geoip_fall_back(self):
        self.populate()
        a = self.addresses
        self.conn.execute("UPDATE candidate_meta SET country='NL' WHERE proxy<?", (a[300],))
        self.conn.commit()
        self.indexed('', expected=False)
        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        self.conn.execute("UPDATE candidate_meta SET country=NULL WHERE proxy=?", (a[-2],))
        self.conn.execute("DELETE FROM candidate_meta WHERE proxy=?", (a[-1],))
        self.conn.execute("DROP INDEX candidate_country_lookup")
        self.conn.commit()
        self.indexed(fixture.RANK, expected=False)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        path = geoip.default_path(self.work.data)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('192.0.2.1,192.0.2.1,NL\n')
        for suffix in ('', fixture.RANK):
            matches = self.indexed(suffix, expected=False).json()['matches']
            self.assertEqual([i['proxy'] for i in matches['items']], a[-2:])
