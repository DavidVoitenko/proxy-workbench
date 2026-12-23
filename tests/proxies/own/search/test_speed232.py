"""Default-order short-lived private queues, read through loopback HTTP."""
from contextlib import closing
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import matches as private_matches
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_jobrank225 as fixture


TTL = '&min_valid_seconds=120'
CAPPED = TTL + '&max_latency_ms=5'


class ShortLivedQueue(unittest.TestCase):
    now = fixture.RankedJob.now
    setUp = fixture.RankedJob.setUp
    prepare = fixture.RankedJob.prepare
    poll = fixture.RankedJob.poll
    compare = fixture.RankedJob.compare

    def expiring(self, count=512):
        self.prepare(count, reused_from=count - 2, want=3)
        self.conn.execute("""UPDATE results SET valid_until=?,payload=json_set(
                          payload,'$.valid_until',?,'$.latency_ms',5) WHERE proxy<?""",
                          (self.now + 60, self.now + 60, self.addresses[-12]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5) WHERE proxy>=?",
                          (self.addresses[-12],))
        self.conn.commit()

    @unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
    def test_only_survivors_reach_address_paging_in_single_and_batch_reads(self):
        self.expiring(5000)
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5.1) WHERE proxy=?",
                          (a[-2],))
        self.conn.commit()
        read = private_matches._member_rows
        visited = []

        def track(*args):
            for row in read(*args):
                visited.append(row[1])
                yield row

        for suffix, expected, size in ((TTL, a[-2:] + [a[-12]], 12), (CAPPED, [a[-1]] + a[-12:-10], 11)):
            if suffix == CAPPED:
                # This time most results last long enough but exceed the ceiling.
                self.conn.execute("""UPDATE results SET valid_until=?,payload=json_set(
                                  payload,'$.valid_until',?,'$.latency_ms',40) WHERE proxy<?""",
                                  (self.now + 600, self.now + 600, a[-12]))
                self.conn.commit()
            with self.subTest(suffix=suffix), patch.object(private_matches, '_member_rows', track):
                visited.clear()
                answer = self.poll(suffix=suffix)
                self.assertEqual([i['proxy'] for i in answer.json()['matches']['items']], expected)
                self.assertEqual(len(visited), size)
                visited.clear()
                self.poll(answer.headers['etag'], 304, suffix=suffix)
                self.assertFalse(visited)
                path = '/v1/jobs/progress?ids=' + self.job.id + '&matches=true' + suffix
                batch = self.http.get(path, headers={'Authorization': 'Bearer owner'})
                self.assertEqual(batch.status_code, 200)
                self.assertEqual(batch.json()['items'][0]['matches'], answer.json()['matches'])
                self.assertEqual(len(visited), size)

    def test_duplicate_and_escaped_keys_future_checks_and_membership(self):
        self.expiring()
        a = self.addresses
        tails = [
            '"valid_until":' + str(self.now + 121),
            r'"valid_\u0075ntil":' + str(self.now + 121),
            '"valid_until":' + str(self.now + 120),
        ]
        self.conn.executemany("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                              || ',' || ? || '}' WHERE proxy=?""", zip(tails, a))
        self.conn.execute("""UPDATE results SET payload=substr(payload,1,length(payload)-1)
                          || ? WHERE proxy=?""",
                          (r',"latency_ms":99,"latency_\u006ds":5.0000000000000001}', a[-12]))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (a[-11],))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(a[-1]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                          (db.endpoint_id(a[-2]),))
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.checked_at',?,'$.latency_ms',99)
                             WHERE proxy=?""", (self.now + 1, a[-3]))
        self.conn.commit()
        first = self.compare(CAPPED)
        self.assertNotIn('etag', first.headers)
        self.assertEqual([i['proxy'] for i in first.json()['matches']['items']], a[:2] + [a[-12]])
        self.now += 1
        after = self.compare(CAPPED)
        self.assertIn('etag', after.headers)
        self.assertEqual([i['proxy'] for i in after.json()['matches']['items']], [a[-12]] + a[-10:-8])

    def test_expiry_refill_and_replacement_in_one_snapshot_then_permission_revocation(self):
        self.expiring()
        a = self.addresses
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 121, a[-2]))
        self.conn.commit()
        decode = proxytool._decode_measurement
        before = self.now

        def change(*args):
            if self.now == before:
                with closing(self.service.writable_connection()) as writer:
                    writer.execute("UPDATE job_item SET observation_id='new' WHERE endpoint_id=?",
                                   (db.endpoint_id(a[-1]),))
                    writer.commit()
                self.now += 1
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', change):
            first = self.poll(suffix=CAPPED)
        self.assertNotIn('etag', first.headers)
        self.assertEqual([i['proxy'] for i in first.json()['matches']['items']], [a[-1]] + a[-12:-10])
        self.assertEqual([i['proxy'] for i in self.compare(CAPPED).json()['matches']['items']], a[-12:-9])

        def revoke(*args):
            owner = self.keys.principals['owner']
            self.keys.principals['owner'] = replace(owner, permissions=owner.permissions - {'read.results'})
            return decode(*args)

        with patch.object(proxytool, '_decode_measurement', revoke):
            refused = self.poll(code=403, suffix=CAPPED)
        self.assertNotIn('etag', refused.headers)
        self.assertNotIn('192.0.2.', refused.text)

    def test_broad_result_after_unrepresentative_sample_and_legacy_results_key(self):
        self.prepare(700, reused_from=690, want=3)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',5)")
        self.conn.execute("""UPDATE results SET payload=json_set(payload,'$.latency_ms',99)
                          WHERE endpoint_id IN (SELECT endpoint_id FROM job_item ORDER BY item_id LIMIT 16)""")
        self.conn.commit()
        query = private_matches._member_query

        def small_limit(conn, *args):
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 256)
            return query(conn, *args)

        with patch.object(private_matches, '_member_query', small_limit):
            first = self.compare(CAPPED)
        self.assertEqual(first.json()['matches']['reused'], 3)
        winner = first.json()['matches']['items'][0]['proxy']
        self.conn.execute(db.RESULTS_NEW_SQL)
        self.conn.execute('INSERT INTO results_new SELECT * FROM results')
        self.conn.execute("""UPDATE results SET job_id='other', observation_id=NULL,
                          payload=json_set(payload,'$.checked_at',?,'$.job_id','other') WHERE proxy=?""",
                          (self.now - 1, winner))
        self.conn.execute("INSERT INTO results_new SELECT * FROM results WHERE job_id='other'")
        self.conn.execute('ALTER TABLE results RENAME TO original_results')
        self.conn.execute('ALTER TABLE results_new RENAME TO results')
        self.conn.commit()
        with patch.object(private_matches, '_shortlist', side_effect=AssertionError('legacy key')):
            legacy = self.poll(suffix=CAPPED)
        self.assertNotIn('etag', legacy.headers)
        self.assertEqual(legacy.json()['matches']['items'][0]['proxy'], winner)
