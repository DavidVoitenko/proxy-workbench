"""Bound the timing-only scan when a large latency tie appears after sampling."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.results import quick_find
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobrank225 as fixture


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class QueueTies(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def test_large_tie_stops_the_timing_scan_at_first_compaction(self):
        self.prepare(3000, reused_from=2970)
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',
                          CASE WHEN rowid<=64 THEN 10+rowid ELSE 5 END)""")
        self.conn.commit()
        suffix = fixture.RANK + '&min_valid_seconds=120&max_latency_ms=5'
        with (patch.object(private_matches, '_member_rows', side_effect=AssertionError('full read')),
              patch.object(quick_find, '_latency_bound', wraps=quick_find._latency_bound) as bounds,
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode):
            reply = self.poll(suffix=suffix)
            self.assertLessEqual(bounds.call_count, 3000 + 64 + 512)
            self.assertEqual(decode.call_count, 20)
            self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']], self.addresses[-30:-10])
            self.poll(reply.headers['etag'], 304, suffix=suffix)

    def test_tied_rows_still_check_network_job_and_future_time_after_sample(self):
        self.prepare(1300, reused_from=1275)
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5)")
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.network_id','other') WHERE proxy=?",
                          (a[-25],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.job_id',?) WHERE proxy=?",
                          (self.job.id, a[-24]))
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.job_id') WHERE proxy=?", (a[90],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?",
                          (self.now + 1, a[-1]))
        self.conn.commit()
        reply = self.compare()
        self.assertNotIn('etag', reply.headers)
        self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']], [a[90]] + a[-23:-4])
        self.now += 1
        self.assertIn('etag', self.compare().headers)
