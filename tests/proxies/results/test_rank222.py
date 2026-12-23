"""Latency bounds must give the same answer as sorting every admitted measurement."""
import math
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_fast221 as fixture


class RankedMeasurements(unittest.TestCase):
    setUp = fixture.FastSaved.setUp
    member = fixture.FastSaved.member
    add = fixture.FastSaved.add
    read = fixture.FastSaved.read

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_small_request_decodes_only_the_winning_window(self):
        self.conn.execute('BEGIN')
        for i in range(5000):
            self.add(10000 + i, ((i * 997) % 5000) / 10, 600 + i % 50)
        self.conn.commit()
        for filters, count in [({}, 20), (dict(max_latency_ms=30), 20), (dict(max_latency_ms=.2), 3)]:
            with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
                answer = self.read(20, sort='latency', **filters).json()
                self.assertEqual((answer['eligible'], answer['found']), (5000, count))
                self.assertEqual([r['latency_ms'] for r in answer['items']], [i / 10 for i in range(count)])
                self.assertEqual(decode.call_count, count)

    def test_matches_exhaustive_sort_with_ambiguous_json_rejections_and_exact_ties(self):
        self.conn.execute('BEGIN')
        addresses = [self.add(10000 + i, 7 + i % 5, 600 + i % 4) for i in range(450)]
        # SQLite extracts the first spelling, Python admits the last. Add
        # nested names, escapes and non-timings alongside real numeric ties.
        tails = [
            '"latency_ms":999,"latency_ms":0.1',
            '"latency_ms":999,"latency_\\u006ds":0.2',
            '"samples":[{"latency_ms":999}],"latency_ms":0.3',
            '"latency_ms":[0]', '"latency_ms":{"a":1}', '"latency_ms":true',
            '"latency_ms":-1', '"latency_ms":"0.01"', '"latency_ms":null',
            '"latency_ms":0.30000000000000004', '"latency_ms":-0.0',
            '"latency_ms":1e-300', '"latency_ms":1e400',
            f'"latency_ms":0.4,"valid_until":1,"valid_until":{self.now+500}',
            '"latency_ms":0,"check_passed":false', '"latency_ms":0,"network_id":"other"',
            '"latency_ms":0,"endpoint_id":"wrong"', '"latency_ms":0,"samples":["' + 'a'*1500 + '"]',
            '"latency_ms":0.5,"valid_until":0', '"latency_ms":0.6,"valid_until":null',
            '"latency_ms":0.7,"valid_until":' + str(self.now + 60),
        ]
        for address, tail in zip(reversed(addresses), tails):
            self.conn.execute("""UPDATE results SET payload=rtrim(json_remove(payload,'$.latency_ms'),'}')
                                 || ',' || ? || '}' WHERE proxy=?""", (tail, address))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (addresses[0],))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(addresses[1]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(addresses[2]),))
        self.conn.commit()
        self.work.clock = lambda: self.now
        self.args.want = 450
        rows = quick_find.cached(self.work, self.args, (), cap=450, include_latency=True,
                                 min_valid_seconds=60)['items']
        rows.sort(key=lambda row: (row.get('latency_ms', math.inf), -row['valid_until'], row['proxy']))
        for maximum in (None, .3, .5, 7, 11):
            expected = [r for r in rows if maximum is None or r.get('latency_ms', math.inf) <= maximum]
            for want in (1, 20, 170):
                self.args.want = want
                result = quick_find.cached(self.work, self.args, (), cap=450, sort='latency',
                                           max_latency_ms=maximum, min_valid_seconds=60)
                self.assertEqual(result['items'], expected[:want])
                self.assertEqual(result['eligible'], 448)

    def test_exact_numeric_order_across_the_window_and_old_sqlite_fallback(self):
        self.conn.execute('BEGIN')
        for i in range(100):
            self.add(10000+i, 2**53+1, 700)
        winner = self.add(10100, 2**53, 200)
        self.conn.commit()
        for version in (sqlite3.sqlite_version_info, (3, 37, 0)):
            with patch.object(sqlite3, 'sqlite_version_info', version):
                self.assertEqual(self.read(1, sort='latency').json()['items'][0]['proxy'], winner)

    def test_slow_future_observation_outside_latency_filter_still_blocks_validator(self):
        self.conn.execute('BEGIN')
        for i in range(100):
            self.add(10000+i, i)
        future = self.add(10100, 900)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now+1, future))
        self.conn.commit()
        self.assertNotIn('ETag', dict(self.read(1, sort='latency', max_latency_ms=1).headers))
        self.now += 1
        self.assertIn('ETag', dict(self.read(1, sort='latency', max_latency_ms=1).headers))

    def test_resume_after_two_expiries_and_rejected_replacements(self):
        self.conn.execute('BEGIN')
        for i in range(150):
            self.add(10000+i, i, 110 if i < 20 else 120 if i < 84 else 300)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) "
                          "WHERE proxy LIKE '%:1009_'")
        self.conn.commit()
        self.args.want = 20
        times = [self.now, self.now + 10, self.now + 20, self.now + 20]
        with patch.object(self.work, 'clock', side_effect=times):
            result = quick_find.cached(self.work, self.args, (), cap=5000, sort='latency', min_valid_seconds=100)
        self.assertEqual([(r['latency_ms'], r['country']) for r in result['items']],
                         [(i, 'NL') for i in [*range(84, 90), *range(100, 114)]])

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_delivery_rechecks_survivors_even_if_all_replacements_fail(self):
        self.conn.execute('BEGIN')
        for i in range(80):
            self.add(10000 + i, i, 110 if i == 0 else 120)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) "
                          "WHERE proxy >= 'http://192.0.2.1:10020'")
        self.conn.commit()
        self.args.want = 20
        with patch.object(self.work, 'clock', side_effect=[self.now, self.now + 10, self.now + 20]):
            result = quick_find.cached(self.work, self.args, (), cap=5000, sort='latency', min_valid_seconds=100)
        self.assertEqual((result['items'], result['as_of']), ([], self.now + 20))
