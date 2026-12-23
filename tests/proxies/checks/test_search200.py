"""Cold private lookups keep the eligible prefix and rank the exact saved verdicts."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.results import test_cached_private159 as fixture


class CachedRanking(unittest.TestCase):
    setUp = fixture.CachedPrefix.setUp
    member = fixture.CachedPrefix.member

    def search(self, want, cap):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            code = __main__.main(['quick-find', '--cached-only', '--data', str(self.home),
                                  '--collection', self.group, '--profile', 'personal', '--country', 'NL',
                                  '--protocol', 'socks5', '--max-items', str(cap), '--want', str(want),
                                  '--min-valid-seconds', '120', '--json'])
        self.assertEqual(code, 0, err.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual((data['eligible'], data['requests'], data['reused']), (cap, 0, want))
        return [row['proxy'] for row in data['items']]

    def test_longer_lifetimes_at_end_of_a_full_prefix_and_access_revocation(self):
        self.conn.execute('BEGIN')
        self.member(10000, 'DE', protocol='socks5', ttl=9800)
        self.member(10001, 'NL', protocol='http', ttl=9800)
        addresses = [self.member(11000 + i, 'NL', protocol='socks5', ttl=600 + i) for i in range(5001)]
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        with patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode:
            self.assertEqual(self.search(20, 5000), addresses[4999:4979:-1])
            if sqlite3.sqlite_version_info >= (3, 38):
                self.assertLessEqual(decode.call_count, 64)
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(addresses[4999]),))
        self.conn.commit()
        self.assertEqual(self.search(2, 5000), [addresses[5000], addresses[4998]])
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM job').fetchone()[0], 0)

    def test_uncertain_deadlines_cannot_hide_a_late_winner_or_win_an_earlier_tie(self):
        self.conn.execute('BEGIN')
        rows = [self.member(11000 + i, 'NL', protocol='socks5', ttl=800) for i in range(400)]
        late = self.member(11400, ' nl ', protocol='socks5h', ttl=960)
        # Fill an entire first page with duplicate keys. SQLite sees the first
        # value, Python sees the last. The earlier ordinary ties must still win.
        self.conn.execute("""UPDATE results SET valid_until=?, payload='{'||?||substr(payload,2)
                             WHERE proxy>=?""", (self.now, f'"valid_until":{self.now},', rows[-64]))
        self.conn.execute("UPDATE results SET payload=replace(payload,?,?) WHERE proxy=?",
                          ('"valid_until"', r'"valid_\u0075ntil"', late))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.collection_id','other') WHERE proxy=?",
                          (rows[0],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) WHERE proxy=?",
                          (rows[1],))
        self.conn.execute("UPDATE results SET payload='{' WHERE proxy=?", (rows[2],))
        self.conn.execute("UPDATE results SET valid_until=? WHERE proxy=?", (self.now, rows[3]))
        self.conn.commit()
        self.assertEqual(self.search(3, 401), [late, rows[3], rows[4]])
