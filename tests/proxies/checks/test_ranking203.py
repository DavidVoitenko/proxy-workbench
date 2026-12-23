"""Rank private matches on full HTTP reads without losing validator safety."""
from dataclasses import replace
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_match_poll170 as fixture
from tests.support.workbench_support import add_candidate, store_result


class RankedPoll(unittest.TestCase):
    setUp = fixture.MatchPolling.setUp
    member = fixture.MatchPolling.member
    poll = fixture.MatchPolling.poll

    def batch(self, count):
        self.conn.execute('BEGIN')
        addresses = []
        for i in range(count):
            address = f'http://192.0.2.2:{10000 + i}'
            eid = add_candidate(self.conn, address, collection_id=self.group, origin='import')
            row = dict(endpoint_id=eid, checked_at=self.now - 10, valid_until=self.now + 600 + i,
                       check_passed=True, min_target_reliability=1)
            store_result(self.conn, ('saved', address, row), collection_id=self.group)
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (address, 'NL'))
            addresses.append(address)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        return addresses

    def test_initial_and_changed_200_rank_the_same_prefix_and_304_skips_decoding(self):
        addresses = self.batch(5001)
        options = dict(countries='NL', want=20, min_valid_seconds=120)
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            initial = self.poll(**options)
            self.assertEqual(initial.json()['eligible'], 5000)
            self.assertEqual([x['proxy'] for x in initial.json()['items']], addresses[4999:4979:-1])
            if sqlite3.sqlite_version_info >= (3, 38):
                self.assertLessEqual(decode.call_count, 64)
            tag = initial.headers['etag']
            decode.reset_mock()
            self.poll(tag, 304, **options)
            decode.assert_not_called()
            self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                              (db.endpoint_id(addresses[4999]),))
            self.conn.commit()
            refresh = self.poll(tag, **options)
            self.assertEqual([x['proxy'] for x in refresh.json()['items']], [addresses[5000], *addresses[4998:4979:-1]])
            if sqlite3.sqlite_version_info >= (3, 38):
                self.assertLessEqual(decode.call_count, 64)
        tag = refresh.headers['etag']
        (self.home / 'denylist.txt').write_text(addresses[5000], encoding='utf-8')
        denied = self.poll(tag, **options)
        self.assertNotIn('etag', denied.headers)
        self.assertEqual(denied.json()['items'][0]['proxy'], addresses[4998])
        self.keys.principals['reader'] = replace(self.reader, permissions=frozenset({'collections.read'}))
        self.poll(tag, 403, **options)

    def test_losing_future_rows_require_scope_and_unambiguous_observation_times(self):
        addresses = self.batch(400)
        losing = addresses[0]
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?,"
                          "'$.network_id','other') WHERE proxy=?", (self.now + 1, losing))
        self.conn.commit()
        tag = self.poll(want=1).headers['etag']
        # The column still says the check happened in the past. SQLite also
        # sees a past time in the first key, while the actual check is future.
        self.conn.execute("""UPDATE results SET payload='{'||?||substr(json_set(payload,
                             '$.network_id','default'),2) WHERE proxy=?""",
                          (f'"checked_at":{self.now - 1},', losing))
        self.conn.commit()
        initial = self.poll(tag, want=1)
        self.assertNotIn('etag', initial.headers)
        self.assertEqual(initial.json()['items'][0]['proxy'], addresses[-1])
        self.now += 1
        current = self.poll(tag, want=1)
        self.poll(current.headers['etag'], 304, want=1)

    def test_escaped_future_winner_sparse_results_and_strict_delivery_threshold(self):
        addresses = self.batch(400)
        late = addresses[-1]
        self.conn.execute('DELETE FROM results WHERE proxy NOT IN (?,?)', (addresses[0], late))
        self.conn.execute("""UPDATE results SET valid_until=?, payload=replace(
                             json_set(payload,'$.checked_at',?),'"checked_at"',?) WHERE proxy=?""",
                          (self.now - 5, self.now + 1, r'"checked_\u0061t"', late))
        self.conn.commit()
        options = dict(countries='NL', min_valid_seconds=599)
        initial = self.poll(**options)
        self.assertNotIn('etag', initial.headers)
        self.assertEqual([x['proxy'] for x in initial.json()['items']], addresses[:1])
        self.now += 1
        current = self.poll(**options)
        self.assertEqual([x['proxy'] for x in current.json()['items']], [late])
        self.assertEqual(current.json()['missing'], 1)
        self.now += 399
        self.assertEqual(self.poll(current.headers['etag'], **options).json()['found'], 0)
