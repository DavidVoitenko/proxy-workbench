"""Saved collection reads with many failed observations through loopback HTTP."""
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_search210 as fixture


class SavedObservations(unittest.TestCase):
    member = fixture.DenseSearch.member
    poll = fixture.DenseSearch.poll

    def setUp(self):
        fixture.DenseSearch.setUp(self)
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'),
                             '$.valid_until',?,'$.latency_ms',5)""", (self.now + 600,))
        self.conn.commit()

    def compare(self, **options):
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            ordinary = self.poll(**options)
        current = self.poll(**options)
        self.assertEqual(dict(current.json(), elapsed_s=0), dict(ordinary.json(), elapsed_s=0))
        self.assertEqual('etag' in current.headers, 'etag' in ordinary.headers)
        return current

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_only_the_passing_tail_needs_full_admission(self):
        a = self.addresses
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            for count in (0, 20):
                if count:
                    self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('true')) "
                                      "WHERE proxy>=?", (a[-count],))
                    self.conn.commit()
                for options in ({}, dict(sort='latency', max_latency_ms=5)):
                    query = dict(want=20, min_valid_seconds=120, **options)
                    decode.reset_mock()
                    reply = self.poll(**query)
                    body = reply.json()
                    self.assertEqual((body['eligible'], body['missing'], body['requests'], body['bytes']),
                                     (500, 20 - count, 0, 0))
                    self.assertEqual([r['proxy'] for r in body['items']], a[500 - count:])
                    self.poll(reply.headers['etag'], 304, **query)
                    self.assertEqual(decode.call_count, count)
        self.assertEqual(self.poll(max_items=480, min_valid_seconds=120).json()['items'], [])

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_short_lifetimes_keep_exact_boundaries_and_future_checks(self):
        a = self.addresses
        # Deliberately leave the SQL column later than the payload.
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.check_passed',json('true'),
                             '$.valid_until',?)""", (self.now + 60,))
        self.conn.executemany("UPDATE results SET payload=replace(payload,'1800000060',?) WHERE proxy=?",
                              zip(['1800000120', '1800000120.0000002', '1.800000121e9'], a))
        self.conn.execute("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                          (r',"valid_\u0075ntil":1800000122}', a[3]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + .5, a[4]))
        self.conn.commit()
        for options in ({}, dict(sort='latency', max_latency_ms=5)):
            query = dict(min_valid_seconds=120, want=5, **options)
            with patch.object(quick_find, '_time_hint', wraps=quick_find._time_hint) as exact:
                reply = self.poll(**query)
                self.assertLessEqual(exact.call_count, 2 * 5)
            self.assertNotIn('etag', reply.headers)
            self.assertEqual([r['proxy'] for r in reply.json()['items']], [a[3], a[2], a[1]])
            self.compare(**query)
        self.now += .5
        current = self.compare(min_valid_seconds=120)
        self.assertIn('etag', current.headers)
        self.assertEqual([r['proxy'] for r in current.json()['items']], [a[3], a[2]])

    def test_ambiguous_verdicts_and_exact_deadline(self):
        a = self.addresses
        self.conn.executemany("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                              [(tail, addr) for tail, addr in zip([
                                  ',"check_passed":true}',
                                  r',"check_\u0070assed":true}',
                                  ',"samples":[{"check_passed":true}]}',
                                  ',"check_passed":true,"valid_until":1800000120}',
                                  ',"check_passed":true,"valid_until":1800000120.0000002}',
                              ], a)])
        self.conn.execute("UPDATE results SET payload=CAST(payload AS BLOB) WHERE proxy=?", (a[1],))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (a[5],))
        self.conn.commit()
        for options in ({}, dict(sort='latency', max_latency_ms=5)):
            result = self.compare(want=5, min_valid_seconds=120, **options)
            self.assertEqual([r['proxy'] for r in result.json()['items']], [a[0], a[1], a[4]])

    def test_future_failures_then_revocation_policy_and_expiry(self):
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('true')) "
                          "WHERE proxy>=?", (a[-4],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + .25, a[0]))
        self.conn.execute("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                          (',"checked_at":1800000000.5}', a[1]))
        self.conn.execute("UPDATE results SET payload=replace(payload,'1799999990','1.800000001e9') WHERE proxy=?",
                          (a[2],))
        self.conn.commit()
        options = dict(min_valid_seconds=120)
        for step in (.25, .25, .5):
            self.assertNotIn('etag', self.compare(**options).headers)
            self.now += step
        current = self.compare(**options)
        tag = current.headers['etag']
        self.poll(tag, 304, **options)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[-4]),))
        self.conn.commit()
        (self.home / 'denylist.txt').write_text(a[-3], encoding='utf-8')
        self.assertEqual([r['proxy'] for r in self.poll(tag, **options).json()['items']], a[-2:])
        self.now += 479
        self.assertEqual(self.poll(tag, **options).json()['found'], 0)
        self.keys.principals['reader'] = replace(self.reader, permissions=self.reader.permissions - {'read.results'})
        self.assertNotIn('192.0.2.', self.poll(tag, 403, **options).text)
