"""Local list duplicates cross lookup windows but stay within one write batch."""
import asyncio
from contextlib import closing
from itertools import count
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p


KNOWN = [f'http://item{i:03}.invalid:8080' for i in range(384)]
NEW = 'http://new.invalid:8080'
EXCESS = 'http://excess.invalid:8080'


class DuplicateWindowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                            (socket, 'getaddrinfo'), (p.httpx, 'AsyncClient')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Local')
        self.path = home / 'list.txt'
        self.path.write_text('\n'.join(KNOWN), encoding='utf-8')
        await p.collect(self.conn, [], [self.path], collection_id=self.group, allow_private_endpoints=True,
                        origin='import', now=lambda: 100, quiet=True)
        self.writes = []
        write = p._write_local_candidates

        def observe(conn, batch, *args, **kwargs):
            # The collector clears this dictionary as soon as the writer returns.
            self.writes.append(len(batch))
            return write(conn, batch, *args, **kwargs)

        self.enterContext(patch.object(p, '_write_local_candidates', observe))

    def timestamps(self):
        rows = self.conn.execute("""
            SELECT e.canonical, m.origin, m.added_at, s.origin, s.added_at, s.last_seen_at
            FROM membership m JOIN endpoints e ON e.id=m.endpoint_id
            JOIN membership_source s USING(collection_id,endpoint_id)
            WHERE m.collection_id=? AND s.source_id='local'
        """, (self.group,))
        return {proxy: tuple(fields) for proxy, *fields in rows}

    def check_batch(self, report, prefix, rows):
        self.assertEqual((report['raw_rows'], report['budget']['bytes']), (rows, len(prefix)))
        self.assertEqual((report['budget']['items'], report['unique']), (1, len(KNOWN) + 1))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM endpoints').fetchone()[0], len(KNOWN) + 1)
        self.assertTrue(self.writes)
        self.assertLessEqual(sum(self.writes), len(KNOWN) + 1)

    async def test_want_keeps_last_seen_per_address_and_stops_on_the_new_member(self):
        prefix = ('\r\n'.join(KNOWN * 10 + [NEW]) + ' # конец\r\n').encode('utf-8-sig')
        self.path.write_bytes(prefix + f'{KNOWN[0]}\n{NEW}\n{EXCESS}\n'.encode())
        report = await p.collect_to_size(
            self.conn, self.group, lambda: [], [self.path], want=len(KNOWN) + 1,
            allow_private_endpoints=True, origin='manual', now=count(1000).__next__, quiet=True)
        self.assertEqual((report['goal_met'], report['stop_reason']), (True, 'want_reached'))
        self.assertFalse(report['budget_exhausted'])
        stamps = self.timestamps()
        # The first clock reading names the collection run. Each accepted
        # occurrence then gets one tick, including duplicates.
        final = 1001 + 10 * len(KNOWN)
        self.assertEqual(stamps[NEW], ('manual', final, 'manual', final, final))
        for i, proxy in enumerate(KNOWN):
            self.assertEqual(stamps[proxy], ('import', 100, 'import', 100, final - len(KNOWN) + i))
        self.check_batch(report, prefix, len(KNOWN) * 10 + 1)

    async def test_hard_cap_keeps_repeated_new_member_until_the_first_excess(self):
        # This member was absent from the database at the start of the batch.
        # It appears again in a different spelling in each subsequent round.
        repeated = [NEW] + (KNOWN + ['NEW.invalid:08080']) * 10
        prefix = ('\n'.join(repeated + [EXCESS]) + '\n').encode()
        self.path.write_bytes(prefix + f'{NEW}\n{KNOWN[0]}\n'.encode())
        report = await p.collect(
            self.conn, [], [self.path], collection_id=self.group, max_items=1,
            allow_private_endpoints=True, origin='manual', now=count(1000).__next__, quiet=True)
        self.assertEqual(report['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(report['sources'][0]['error'], 'SOURCE_ITEM_BUDGET')
        stamps = self.timestamps()
        last = 1000 + len(repeated)
        self.assertEqual(stamps[NEW], ('manual', 1001, 'manual', 1001, last))
        for i, proxy in enumerate(KNOWN):
            self.assertEqual(stamps[proxy], ('import', 100, 'import', 100, last - len(KNOWN) + i))
        self.check_batch(report, prefix, len(repeated) + 1)

    async def test_a_second_writer_cannot_invalidate_the_buffered_membership_snapshot(self):
        self.path.write_text('\n'.join(KNOWN * 5), encoding='utf-8')
        other = self.enterContext(closing(sqlite3.connect(
            self.path.parent / db.DB_FILENAME, timeout=0, isolation_level=None)))
        for nested in (False, True):
            with self.subTest(nested=nested):
                if nested:
                    self.conn.execute('BEGIN')
                task = asyncio.create_task(p.collect(
                    self.conn, [], [self.path], collection_id=self.group, max_items=1,
                    allow_private_endpoints=True, now=lambda: 200 + nested, quiet=True))
                await asyncio.sleep(0)
                self.assertFalse(task.done())
                seen = other.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                     (self.group,)).fetchone()[0]
                self.assertEqual(seen, len(KNOWN))
                try:
                    other.execute("UPDATE collections SET name='Concurrent' WHERE id=?", (self.group,))
                except sqlite3.OperationalError as error:
                    self.assertEqual(error.sqlite_errorcode, sqlite3.SQLITE_BUSY)
                report = await task
                self.assertEqual((report['raw_rows'], report['budget']['items']), (len(KNOWN) * 5, 0))
                self.assertFalse(self.conn.in_transaction)
                other.execute("UPDATE collections SET name='Finished' WHERE id=?", (self.group,))
                self.assertEqual({row[-1] for row in self.timestamps().values()}, {200 + nested})

    async def test_failure_flushing_at_a_byte_cutoff_rolls_back_the_batch(self):
        before = self.timestamps()
        prefix = ('\n'.join(KNOWN[:p.LOCAL_ITEM_WINDOW]) + '\n').encode()
        self.path.write_bytes(prefix + b'next.invalid:8000\n')
        self.conn.execute("""CREATE TEMP TRIGGER fail_window BEFORE INSERT ON membership_source
                             BEGIN SELECT RAISE(ABORT, 'fixture write failure'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'fixture write failure'):
            await p.collect(self.conn, [], [self.path], collection_id=self.group,
                            allow_private_endpoints=True, max_items=1, max_bytes=len(prefix), quiet=True)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.timestamps(), before)
