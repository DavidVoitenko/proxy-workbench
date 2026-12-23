"""Compare short and ordinary country reads through the loopback job API."""
import gzip
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_jobrank225 as fixture


class CountryReads(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll

    def populate(self, *, geo=False):
        self.prepare(1200, reused_from=1195, want=10)
        db.ensure_observation_lookup(self.conn)
        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5)")
        self.conn.commit()
        if geo:
            path = geoip.default_path(self.work.data)
            path.parent.mkdir(exist_ok=True)
            with gzip.open(path, 'wt') as stream:
                stream.write('192.0.2.1,192.0.2.1,NL\n')

    def compare(self, suffix, *, tagged=True):
        statements = []
        original = private_matches._member_query

        def trace(conn, job, geo):
            conn.set_trace_callback(statements.append)
            return original(conn, job, geo)

        with patch.object(private_matches, '_member_query', trace):
            reply = self.poll(suffix=suffix)
        # The HTTP worker can reuse this connection for the reference read.
        statements = statements.copy()
        with patch.object(quick_find, '_rare_country_range', return_value=None):
            ordinary = self.poll(suffix=suffix)
        self.assertEqual(reply.content, ordinary.content)
        self.assertEqual('etag' in reply.headers, tagged)
        self.assertEqual('etag' in ordinary.headers, tagged)
        if tagged:
            # The opaque tokens are random. Both must validate the same
            # snapshot and deadline, including across the two readers.
            tags = [answer.headers['etag'] for answer in (reply, ordinary)]
            self.assertEqual(self.service._match_tags[tags[0]], self.service._match_tags[tags[1]])
            for tag in tags:
                self.poll(tag, 304, suffix=suffix)
        self.assertFalse(any('OFFSET 1023' in sql for sql in statements))
        return [row['proxy'] for row in reply.json()['matches']['items']], statements

    def test_nonempty_point_lookup_only_after_verifying_item_keys(self):
        self.populate()
        a = self.addresses
        self.conn.execute("UPDATE candidate_meta SET country='NL' WHERE proxy>=?", (a[-12],))
        self.conn.commit()
        expected = a[-5:] + a[-12:-7]
        found, statements = self.compare('')
        self.assertEqual(found, expected)
        self.assertTrue(any('candidate_country_lookup' in s and 'j.item_id=e.id' in s for s in statements))
        self.conn.execute("UPDATE job_item SET item_id='legacy' WHERE endpoint_id=?", (db.endpoint_id(a[-1]),))
        self.conn.commit()
        for suffix in ('', fixture.RANK):
            found, statements = self.compare(suffix)
            self.assertEqual(found, expected)
            self.assertTrue(any('candidate_country_lookup' in s and 'j.endpoint_id IN' in s for s in statements))

        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        self.conn.commit()
        found, statements = self.compare(fixture.RANK)
        self.assertEqual(found, [])
        self.assertTrue(any('candidate_country_lookup' in s and 'j.item_id=e.id' in s for s in statements))

    def test_wide_missing_index_and_early_reuse_skip_extra_queue_probe(self):
        self.populate()
        self.conn.execute("UPDATE candidate_meta SET country='NL'")
        self.conn.commit()
        for indexed in (True, False):
            if not indexed:
                self.conn.execute('DROP INDEX candidate_country_lookup')
                self.conn.commit()
            for suffix in ('', fixture.RANK):
                _, statements = self.compare(suffix)
                self.assertFalse(any('candidate_country_lookup' in s and 'job_item' in s for s in statements))
                self.assertEqual(sum('job_item' in s and 'OFFSET 255' in s for s in statements), int(not suffix))
        db.ensure_observation_lookup(self.conn)
        self.conn.execute("UPDATE results SET job_id='old',payload=json_set(payload,'$.job_id','old')")
        self.conn.commit()
        found, statements = self.compare('')
        self.assertEqual(found, self.addresses[:10])
        self.assertFalse(any('candidate_country_lookup' in s for s in statements))

    def test_geoip_gaps_legacy_labels_and_admission(self):
        self.populate(geo=True)
        a = self.addresses
        self.conn.execute("DELETE FROM candidate_meta WHERE proxy>=?", (a[-5],))
        for offset, country in ((6, None), (7, ''), (8, ' nl '), (9, b''), (10, 'ZZ'), (11, 'NL')):
            self.conn.execute('UPDATE candidate_meta SET country=? WHERE proxy=?', (country, a[-offset]))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[-1]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[-2]),))
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?", (db.endpoint_id(a[-3]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 120, a[-4]))
        self.conn.commit()
        for legacy in (False, True):
            if legacy:
                self.conn.execute("UPDATE job_item SET item_id='legacy' WHERE endpoint_id=?", (db.endpoint_id(a[-5]),))
                self.conn.commit()
            for order in ('', fixture.RANK):
                found, statements = self.compare(order + '&min_valid_seconds=120&max_latency_ms=5', tagged=False)
                self.assertEqual(found, [a[-5], a[-11]] + a[-9:-5])
                self.assertTrue(any('e.rowid IN' in s and 'job_item' in s for s in statements))

    def test_geoip_overflow_and_sparse_job_use_ordinary_reader(self):
        self.populate(geo=True)
        self.conn.execute("UPDATE candidate_meta SET country=NULL WHERE proxy>=?", (self.addresses[-257],))
        self.conn.commit()
        for sparse in (False, True):
            if sparse:
                self.conn.execute("UPDATE job_item SET state='pending' WHERE rowid<=850")
                self.conn.commit()
            for suffix in ('', fixture.RANK):
                found, statements = self.compare(suffix, tagged=False)
                self.assertEqual(len(found), 10)
                self.assertFalse(any('e.rowid IN' in s for s in statements))
                self.assertEqual(any('SELECT e.rowid' in s for s in statements), not sparse)
