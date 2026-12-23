"""The latency ceiling must preserve the approved prefix and the poll validator."""
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_fast221
from tests.proxies.checks import test_search210


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class SavedCeiling(unittest.TestCase):
    setUp = test_fast221.FastSaved.setUp
    member = test_fast221.FastSaved.member
    add = test_fast221.FastSaved.add
    cli = test_fast221.FastSaved.cli
    read = test_fast221.FastSaved.read

    def test_only_close_and_possible_winners_need_exact_tokens(self):
        self.conn.execute('BEGIN')
        addresses = [self.add(10000 + i, 250 if i < 4980 else (4999 - i) / 2) for i in range(5000)]
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        options = dict(max_latency_ms=9.5, sort='latency')
        with patch.object(quick_find, '_latency_bound', wraps=quick_find._latency_bound) as exact:
            for fetch in (lambda: self.cli(20, '--max-latency-ms', '9.5', '--sort', 'latency'),
                          lambda: self.read(20, **options).json()):
                exact.reset_mock()
                answer = fetch()
                self.assertEqual((answer['eligible'], answer['requests'], answer['bytes']), (5000, 0, 0))
                self.assertEqual([item['proxy'] for item in answer['items']], list(reversed(addresses[-20:])))
                self.assertLessEqual(exact.call_count, 32 + 20)
        # A matching measurement outside the prefix cannot fill a shortfall.
        self.assertEqual(self.read(20, max_items=4980, **options).json()['found'], 0)
        # A small bind limit can fit the winning window but not the probe.
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32)
        self.args.want = 20
        limited = quick_find.cached(self.work, self.args, (), cap=5000, **options)
        self.assertEqual(limited['items'], answer['items'])


class CeilingPoll(unittest.TestCase):
    setUp = test_search210.DenseSearch.setUp
    member = test_search210.DenseSearch.member
    poll = test_search210.DenseSearch.poll

    def compare(self, **options):
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            baseline = self.poll(**options)
        response = self.poll(**options)
        self.assertEqual(dict(baseline.json(), elapsed_s=0), dict(response.json(), elapsed_s=0))
        self.assertEqual('etag' in baseline.headers, 'etag' in response.headers)
        return response

    def test_exact_cutoff_and_ambiguous_keys_in_a_capped_page(self):
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',250) WHERE proxy<?", (a[470],))
        tails = [
            '"latency_ms":12.500000000000002', '"latency_ms":12.5000000000000001',
            r'"latency_ms":250,"latency_\u006ds":0.25', '"latency_ms":0,"latency_ms":99',
            '"latency_ms":3,"samples":[{"latency_ms":700}]', '"latency_ms":-0.0',
            '"latency_ms":null', '"latency_ms":false', '"latency_ms":120e-3',
        ]
        self.conn.executemany("UPDATE results SET payload=substr(payload,1,length(payload)-1)||','||?||'}' "
                              "WHERE proxy=?", zip(tails, a[470:]))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (a[479],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',0) WHERE proxy=?", (a[480],))
        self.conn.commit()
        connection = self.service.connection

        def limited():
            conn = connection()
            # A full legacy page binds 400 IDs, five scope fields and a deadline.
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 406)
            return conn

        with patch.object(self.service, 'connection', limited):
            for options in ({}, dict(sort='latency')):
                first = self.compare(want=10, max_items=480, max_latency_ms=12.5, **options)
                order = [475, 478, 472, 474, 471] if options else [478, 475, 474, 472, 471]
                self.assertEqual([r['proxy'] for r in first.json()['items']], [a[i] for i in order])

    def test_sample_cannot_hide_a_broad_tail_or_change_ties(self):
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',4,'$.valid_until',?)",
                          (self.now + 600,))
        self.conn.executemany("UPDATE results SET payload=json_set(payload,'$.latency_ms',250) WHERE proxy=?",
                              [(address,) for address in a[::15]])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',0) WHERE proxy=?", (a[-1],))
        self.conn.commit()
        result = self.compare(want=3, sort='latency', max_latency_ms=5)
        self.assertEqual([r['proxy'] for r in result.json()['items']], [a[-1], a[1], a[2]])

    def test_slow_future_and_access_change_after_conditional_read(self):
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',250)")
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5) WHERE proxy>=?", (a[-5],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + .25, a[0]))
        self.conn.execute("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                          (',"checked_at":' + str(self.now + 1) + '}', a[1]))
        self.conn.commit()
        options = dict(sort='latency', max_latency_ms=5, min_valid_seconds=120)
        self.assertNotIn('etag', self.compare(**options).headers)
        self.now += .25
        self.assertNotIn('etag', self.compare(**options).headers)
        self.now += .75
        tag = self.compare(**options).headers['etag']
        self.poll(tag, 304, **options)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[-1]),))
        self.conn.commit()
        fresh = self.poll(tag, **options)
        self.assertEqual([i['proxy'] for i in fresh.json()['items']], [a[-2], a[-3]])
        self.keys.principals['reader'] = replace(self.reader, permissions=self.reader.permissions - {'read.results'})
        refused = self.poll(fresh.headers['etag'], 403, **options)
        self.assertNotIn('etag', refused.headers)
        self.assertNotIn('192.0.2.', refused.text)
