"""Dense hint reads must stay inside the authorized prefix and the current snapshot."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_fast221 as fixture


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class DenseHints(unittest.TestCase):
    setUp = fixture.FastSaved.setUp
    member = fixture.FastSaved.member
    add = fixture.FastSaved.add
    cli = fixture.FastSaved.cli
    read = fixture.FastSaved.read

    def populate(self, size=800):
        self.conn.execute('BEGIN')
        addresses = [self.add(port, 5) for port in range(10000, 10000 + size)]
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        return addresses

    def test_one_hint_query_and_late_winner_among_mostly_valid_rows(self):
        rows = self.populate(5000)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) "
                          "WHERE proxy<?", (rows[500],))
        self.conn.execute("UPDATE results SET valid_until=1,payload=json_set(payload,'$.valid_until',?) "
                          "WHERE proxy=?", (self.now + 800, rows[-1]))
        self.conn.commit()
        with (patch.object(quick_find, '_cached_rows', wraps=quick_find._cached_rows) as read,
              patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode):
            result = self.cli(20)
        self.assertEqual([item['proxy'] for item in result['items']], [rows[-1], *rows[500:519]])
        self.assertEqual((result['eligible'], result['requests'], result['bytes']), (5000, 0, 0))
        self.assertEqual(decode.call_count, 20)
        self.assertEqual(read.call_count, 2)  # One hint cursor, one admission window.

    def test_other_keys_and_corrupt_storage_never_extend_the_prefix(self):
        rows = self.populate(806)
        self.conn.execute("DELETE FROM results WHERE proxy IN (?,?,?)", rows[:3])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy>=?",
                          (self.now + 1000, rows[-3]))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(rows[-3]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(rows[-2]),))
        self.conn.commit()
        for sort in ((), ('--sort', 'latency')):
            result = self.cli(1, '--max-items', '803', *sort)
            self.assertEqual(result['items'][0]['proxy'], rows[3])
            self.assertEqual(result['eligible'], 803)
        self.conn.execute("INSERT INTO endpoints(id,canonical) VALUES (CAST(x'ff' AS TEXT),'damaged')")
        self.conn.execute("UPDATE results SET endpoint_id=CAST(x'ff' AS TEXT) WHERE proxy=?", (rows[-1],))
        self.conn.commit()
        self.assertEqual(self.cli(1)['items'][0]['proxy'], rows[3])

    def test_dense_future_failure_and_delivery_expiry(self):
        rows = self.populate()
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.checked_at',?,'$.check_passed',"
                          "json('false')) WHERE proxy=?", (self.now + 1, rows[-1]))
        self.conn.commit()
        self.assertNotIn('ETag', dict(self.read(1).headers))
        self.now += 1
        self.assertIn('ETag', dict(self.read(1).headers))
        with patch.object(self.work, 'clock', side_effect=[self.now, self.now + 1]):
            result = quick_find.cached(self.work, self.args, (), cap=5000, min_valid_seconds=598)
        self.assertEqual((result['items'], result['as_of']), ([], self.now + 1))
