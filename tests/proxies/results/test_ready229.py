"""Offline CLI regression checks. For A/B, run this file from each checkout
with PYTHONPATH=. and the same Python executable (no timing assertions).
"""
import sqlite3
from statistics import median
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.results import test_cached_private159
from tests.web.api import test_fast221 as fixture


class SavedPrefix(unittest.TestCase):
    setUp = test_cached_private159.CachedPrefix.setUp
    member = fixture.FastSaved.member
    cli = fixture.FastSaved.cli
    add = fixture.FastSaved.add

    def scenarios(self):
        self.conn.execute('BEGIN')
        addresses = [self.add(10000 + i, 12.5) for i in range(5000)]
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        yield 'all valid', (), addresses[:20]
        last = addresses[-20:]
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',13) WHERE proxy<?", (last[0],))
        yield 'slow prefix', ('--max-latency-ms', '12.5'), last
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) WHERE proxy<?",
                          (last[0],))
        yield 'failed prefix', (), last
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'))")
        yield 'all failed', (), []
        self.conn.execute("DELETE FROM results WHERE proxy<?", (last[0],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('true'))")
        yield 'sparse', (), last
        yield 'outside cap', ('--max-items', '4980'), []
        self.conn.execute('DELETE FROM results')
        yield 'empty', (), []

    def check_cli(self, flags, expected):
        answer = self.cli(20, *flags, status=0 if expected else 1)
        self.assertEqual([row['proxy'] for row in answer['items']], expected)
        self.assertEqual(answer['eligible'], 4980 if '--max-items' in flags else 5000)
        self.assertEqual((answer['requests'], answer['bytes'], answer['missing']), (0, 0, 20 - len(expected)))

    def test_full_prefix_bounded_measurement_reads(self):
        for name, flags, expected in self.scenarios():
            with (self.subTest(name=name),
                  patch.object(proxytool, '_decode_measurement', wraps=proxytool._decode_measurement) as decode,
                  patch.object(core, 'admit', wraps=core.admit) as admit,
                  patch.object(quick_find, '_cached_rows', wraps=quick_find._cached_rows) as read):
                self.check_cli(flags, expected)
                if sqlite3.sqlite_version_info >= (3, 38):
                    self.assertEqual(admit.call_count, len(expected))
                    self.assertEqual(decode.call_count, len(expected))
                    if name in ('sparse', 'empty', 'outside cap'):
                        self.assertLessEqual(read.call_count, 2 if expected else 0)

    def test_sparse_access_changes_escaped_verdicts_and_exact_cutoff(self):
        self.conn.execute('BEGIN')
        for port in range(10000, 11000):
            self.member(port)
        rows = [self.add(11000 + i, 12.5) for i in range(6)]
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false')) "
                          "WHERE proxy IN (?,?)", rows[:2])
        for address, key in zip(rows[:2], ('check_passed', r'check_\u0070assed')):
            self.conn.execute("UPDATE results SET payload=substr(payload,1,length(payload)-1)||? WHERE proxy=?",
                              (',"' + key + '":true}', address))
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(rows[2]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(rows[3]),))
        self.conn.execute("UPDATE results SET profile='other' WHERE proxy=?", (rows[4],))
        self.conn.execute("UPDATE results SET payload=replace(payload, '12.5', '12.500000000000002') "
                          "WHERE proxy=?", (rows[5],))
        unrelated = self.add(11006, 1)
        self.conn.execute("INSERT INTO endpoints(id,canonical) VALUES (CAST(x'ff' AS TEXT),'corrupt')")
        self.conn.execute("UPDATE results SET endpoint_id=CAST(x'ff' AS TEXT) WHERE proxy=?", (unrelated,))
        self.conn.execute("DELETE FROM membership WHERE endpoint_id=?", (db.endpoint_id(unrelated),))
        self.conn.commit()
        for sort in ((), ('--sort', 'latency')):
            for version in (sqlite3.sqlite_version_info, (3, 37, 0)):
                with patch.object(sqlite3, 'sqlite_version_info', version):
                    answer = self.cli(3, *sort, '--max-latency-ms', '12.5', status=1)
                    self.assertEqual(answer['eligible'], 1004)
                    self.assertEqual([r['proxy'] for r in answer['items']], rows[:2])

    def test_failed_future_observation_still_blocks_conditional_reads(self):
        self.conn.execute('BEGIN')
        for port in range(10000, 11000):
            self.member(port)
        self.add(11000, 100)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'),"
                          "'$.checked_at',?)", (self.now + 1,))
        self.conn.commit()
        self.work.clock = lambda: self.now
        poll = SimpleNamespace(stable=True, unchanged=lambda *args: False)
        result = quick_find.cached(self.work, self.args, (), cap=5000, poll=poll, max_latency_ms=10)
        self.assertEqual(result['items'], [])
        self.assertFalse(poll.stable)


if __name__ == '__main__':
    case = SavedPrefix()
    try:
        case.setUp()
        for name, flags, expected in case.scenarios():
            case.check_cli(flags, expected)
            samples = []
            for _ in range(11):
                started = time.perf_counter()
                case.check_cli(flags, expected)
                samples.append((time.perf_counter() - started) * 1000)
            print(f'{name:16} {median(samples):7.2f} ms')
    finally:
        case.doCleanups()
