"""Compare deferred latency ties with complete private job snapshots."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_jobrank225 as fixture


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class DeferredTies(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def test_varied_timings_keep_late_ties_ambiguous_keys_and_future_observations(self):
        self.prepare(1200, reused_from=1190)
        a = self.addresses
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',
                          CASE WHEN proxy>=? THEN 5 ELSE 100+rowid END)""", (a[-50],))
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1) || ?
                          WHERE proxy=?""", (r',"latency_\u006ds":0}', a[60]))
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.checked_at',?) WHERE proxy=?""",
                          (self.now + 1, a[62]))
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?""",
                          (self.now + 120, a[-1]))
        self.conn.commit()
        suffix = fixture.RANK + '&max_latency_ms=5&min_valid_seconds=120'
        with patch.object(quick_find, '_ordered_matches', wraps=quick_find._ordered_matches) as read:
            reply = self.compare(suffix)
            ranked = read.call_args.args[1]
            self.assertTrue(all(hint[1:3] == (False, '') for hint in ranked))
        self.assertNotIn('etag', reply.headers)
        self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']],
                         [a[60]] + a[-10:-1] + a[-50:-40])
        self.now += 1
        self.assertIn('etag', self.compare(suffix).headers)

    def test_unexpected_large_tie_uses_job_and_address_hints_before_admission(self):
        self.prepare(1700, reused_from=1680)
        # Give the sampled rows distinct timings, then tie the remaining
        # candidates across the reserve, including all the reused winners.
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',
                          CASE WHEN rowid<=64 THEN 100+rowid ELSE 5 END)""")
        self.conn.commit()
        with (patch.object(private_matches, '_member_rows', side_effect=AssertionError('full read')),
              patch.object(quick_find, '_ordered_matches', wraps=quick_find._ordered_matches) as read):
            reply = self.poll(suffix=fixture.RANK)
            ranked = read.call_args.args[1]
            self.assertLessEqual(len(ranked), 512)
            self.assertEqual([hint[2] for hint in ranked[:20]], self.addresses[-20:])
        self.assertEqual([i['proxy'] for i in reply.json()['matches']['items']], self.addresses[-20:])
