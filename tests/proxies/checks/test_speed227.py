"""Default-order latency limits during a private search, over loopback HTTP."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobmatches212 as fixture
from tests.proxies.jobs.test_progress225 import timings


LIMIT = '&progress=true&max_latency_ms=12.5'


class LatencyLimit(unittest.TestCase):
    now = fixture.JobPoll.now
    setUp = fixture.JobPoll.setUp
    prepare = fixture.JobPoll.prepare
    poll = fixture.JobPoll.poll

    def compare(self, tag=None):
        # The old SQLite branch performs full admission before testing latency.
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            baseline = self.poll(suffix=LIMIT)
        answer = self.poll(tag, suffix=LIMIT)
        self.assertEqual('etag' in baseline.headers, 'etag' in answer.headers)
        self.assertEqual(baseline.json()['matches'], answer.json()['matches'])
        return answer

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_late_winners_in_a_running_queue_and_next_commit(self):
        self.prepare(5000, reused_from=2500)
        self.work.jobs().start(self.job.id)
        a = self.addresses
        self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id=?", (db.endpoint_id(a[-1]),))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',320.27)")
        timings(self.conn, [(1, a[1]), (12.5, a[-3]), (0, a[-1])])
        with patch.object(sqlite3, 'sqlite_version_info', (3, 37, 0)):
            baseline = self.poll(suffix=LIMIT)
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            first = self.poll(suffix=LIMIT)
            self.assertEqual(decode.call_count, 2)
            self.assertEqual(first.json()['matches'], baseline.json()['matches'])
            self.assertEqual([i['proxy'] for i in first.json()['matches']['items']], [a[-3], a[1]])
            self.conn.execute("UPDATE job_item SET state='partial' WHERE endpoint_id=?", (db.endpoint_id(a[-1]),))
            self.conn.commit()
            decode.reset_mock()
            second = self.poll(first.headers['etag'], suffix=LIMIT)
            self.assertEqual(decode.call_count, 3)
            self.assertEqual([i['proxy'] for i in second.json()['matches']['items']], [a[-3], a[-1], a[1]])
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('rescanned')):
            self.poll(second.headers['etag'], 304, suffix=LIMIT)
        self.conn.execute("UPDATE job_item SET observation_id='replaced' WHERE endpoint_id=?", (db.endpoint_id(a[-3]),))
        self.conn.commit()
        third = self.compare(second.headers['etag'])
        self.assertEqual([i['proxy'] for i in third.json()['matches']['items']], [a[-1], a[1]])

    def test_ambiguous_and_exact_tokens_and_future_above_limit(self):
        self.prepare(257)
        a = self.addresses
        tails = [
            '"latency_ms":false', '"latency_ms":"1"', '"latency_ms":1e400',
            '"latency_ms":0,"latency_ms":70', '"latency_ms":12.500000000000002',
            '"latency_ms":999,"latency_ms":12.5000000000000001',
            r'"latency_ms":999,"latency_\u006ds":0.25',
            '"latency_ms":-0.0,"samples":[{"latency_ms":99}]',
        ]
        self.conn.executemany("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                              || ',' || ? || '}' WHERE proxy=?""", zip(tails, a))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (a[8],))
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.checked_at',?,'$.latency_ms',99)
                             WHERE proxy=?""", (self.now + 1, a[15]))
        self.conn.commit()
        first = self.compare()
        self.assertNotIn('etag', first.headers)
        self.assertEqual([i['proxy'] for i in first.json()['matches']['items']], a[5:8])
        self.now += 1
        self.assertIn('etag', self.compare().headers)

    def test_older_fast_observation_cannot_replace_a_newer_slow_one(self):
        self.prepare(200)
        a = self.addresses
        timings(self.conn, [(1, a[0]), (2, a[1])])
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("""UPDATE results SET job_id='other', payload=json_set(payload,
                          '$.job_id','other','$.checked_at',?,'$.latency_ms',100) WHERE proxy=?""",
                          (self.now-1, a[0]))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='other'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        answer = self.poll(suffix=LIMIT)
        self.assertNotIn('etag', answer.headers)
        self.assertEqual([i['proxy'] for i in answer.json()['matches']['items']], [a[1]])
