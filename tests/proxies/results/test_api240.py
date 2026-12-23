"""Selective latency rankings through the private job HTTP endpoint."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_jobrank225 as fixture


FILTER = fixture.RANK + '&max_latency_ms=5.5&min_valid_seconds=120'


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class FilteredQueue(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def test_late_ties_check_only_survivors_and_revalidate_winners(self):
        self.prepare(4096, reused_from=4066)
        a = self.addresses
        self.conn.execute("""UPDATE results SET payload=json_set(payload, '$.latency_ms',
                          CASE WHEN rowid<=3096 THEN 25.7 ELSE 5.5 END)""")
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[-30]),))
        self.conn.execute("UPDATE job_item SET observation_id='changed' WHERE endpoint_id=?", (db.endpoint_id(a[-29]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 120, a[-28]))
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                          || ',"job_id":"old"}' WHERE proxy=?""", (a[3096],))
        self.conn.commit()
        with (patch.object(private_matches, '_member_rows', side_effect=AssertionError('full read')),
              patch.object(quick_find, '_latency_bound', wraps=quick_find._latency_bound) as bounds,
              patch.object(quick_find, '_ordered_matches', wraps=quick_find._ordered_matches) as ordered):
            reply = self.poll(suffix=FILTER)
            self.assertLessEqual(bounds.call_count, 1000)
            self.assertLessEqual(len(ordered.call_args.args[1]), 512)
            self.assertEqual([row['proxy'] for row in reply.json()['matches']['items']], [a[3096]] + a[-27:-8])
            tag = reply.headers['etag']
            self.poll(tag, 304, suffix=FILTER)
            for key, status in (('other', 404), ('limited', 403)):
                self.assertNotIn('192.0.2.', self.poll(tag, status, key=key, suffix=FILTER).text)

    def test_short_list_preserves_exact_tokens_and_future_poll_state(self):
        self.prepare(1300)
        a = self.addresses
        self.conn.execute("""UPDATE results SET payload=json_set(payload, '$.latency_ms',
                          CASE WHEN rowid<=1280 THEN 15000 ELSE 5.5 END)""")
        self.conn.commit()
        with patch.object(quick_find, '_latency_bound', wraps=quick_find._latency_bound) as bounds:
            reply = self.poll(suffix=FILTER)
            self.assertEqual([row['proxy'] for row in reply.json()['matches']['items']], a[-20:])
            self.assertEqual(bounds.call_count, 20)
        tails = ['"latency_ms":0.5', r'"latency_\u006ds":1', '"checked_at":' + str(self.now + 1)]
        self.conn.executemany("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                              || ',' || ? || '}' WHERE proxy=?""", zip(tails, a[50:53]))
        self.conn.execute("""UPDATE results SET payload=replace(payload,'"latency_ms":15000','"latency_ms":125e-2')
                          WHERE proxy=?""", (a[53],))
        self.conn.execute("""UPDATE results SET payload=replace(payload,?,?) WHERE proxy=?""",
                          (f'"checked_at":{self.now - 10}', f'"checked_at":{self.now + 2}0e-1', a[54]))
        self.conn.commit()
        reply = self.compare(FILTER)
        self.assertNotIn('etag', reply.headers)
        self.assertEqual([row['proxy'] for row in reply.json()['matches']['items']], a[50:52] + [a[53]] + a[-20:-3])
        self.now += 1
        self.assertNotIn('etag', self.compare(FILTER).headers)
        self.now += 1
        self.assertIn('etag', self.compare(FILTER).headers)
