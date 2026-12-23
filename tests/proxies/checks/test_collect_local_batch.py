"""Local collection accounting and membership provenance on synthetic files only."""
import asyncio
from itertools import count
from pathlib import Path
import socket
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support import workbench_support as fixture


A = 'http://192.0.2.1:8080'
B = 'http://edge.invalid:80'
C = 'socks5://[2001:db8::1]:1080'
D = 'http://192.0.2.4:8080'
BLOCKED = 'http://192.0.2.99:8080'


def report(index, rows, *, invalid=0, blocked=0, error=None):
    return dict(input=f'local-input-{index}', rows=rows, invalid=invalid, blocked=blocked,
                complete=error is None, error=error)


class LocalBatchTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = p.open_db(self.home / 'collect.sqlite3')
        self.addCleanup(self.conn.close)
        self.group = db.create_collection(self.conn, 'Local')
        self.now = 100
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))

    async def collect(self, *files, private=True, origin='import', now=None, **options):
        inputs = []
        for i, body in enumerate(files):
            path = self.home / f'input-{i}.txt'
            path.write_bytes(body.encode('utf-8'))
            inputs.append(path)
        result = await p.collect(self.conn, urls=[], inputs=inputs, quiet=True, now=now or (lambda: self.now),
                                 collection_id=self.group, origin=origin, allow_private_endpoints=private,
                                 denylist=p.Denylist(proxies=[BLOCKED]), **options)
        self.assertEqual((result['sources_total'], result['budget']['requests']), (0, 0))
        self.assertEqual(result['raw_rows'], sum(source['rows'] for source in result['sources']))
        return result

    def members(self, collection=None):
        return [r[0] for r in p.collection_candidates(self.conn, collection or self.group)]

    def snapshot(self):
        tables = ('endpoints', 'candidates', 'membership', 'candidate_seen', 'membership_source', 'candidate_meta')
        return [sorted(tuple(row) for row in self.conn.execute(f'SELECT * FROM {name}')) for name in tables]

    async def test_repeated_values_reuse_only_valid_parses_and_keep_row_accounting(self):
        body = f'{A} # first\n{B}\n{C}\n{BLOCKED}\ninvalid\n' * 200
        with patch.object(p, 'normalize_custom', wraps=p.normalize_custom) as parse:
            data = await self.collect(body, body)
        # Rejected strings are never retained in the local parse cache.
        self.assertEqual(parse.call_count, 4 + 400)
        self.assertEqual(data['sources'], [report(i, 1000, invalid=200, blocked=200) for i in (1, 2)])
        self.assertEqual(self.members(), sorted([A, B, C]))
        self.assertEqual((data['budget']['bytes'], data['budget']['items']), (len(body.encode()) * 2, 3))
        denied = await self.collect(A, private=False)
        self.assertEqual(denied['sources'], [report(1, 1, invalid=1)])

    async def test_large_local_input_yields_and_cancellation_rolls_back_the_open_batch(self):
        await self.collect(B)
        path = self.home / 'stop.txt'
        path.write_text((A + '\n') * 9000, encoding='utf-8')
        before = self.snapshot()
        self.conn.execute('BEGIN')
        self.conn.execute("UPDATE collections SET name='Outside local savepoint' WHERE id=?", (self.group,))
        task = asyncio.create_task(p.collect(self.conn, [], [path], collection_id=self.group, quiet=True,
                                             max_items=1, allow_private_endpoints=True))
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(db.get_collection(self.conn, self.group)['name'], 'Outside local savepoint')
        self.conn.rollback()

    async def test_unterminated_line_reads_are_bounded_before_decoding(self):
        path = self.home / 'huge.txt'
        prefix = (A + '\r\n').encode()
        path.write_bytes(prefix + b'x' * 2_000_000)
        calls = []
        with path.open(encoding='utf-8', newline='') as handle:
            original = handle.readline

            def read(size=-1):
                self.assertTrue(0 < size <= 65)
                calls.append(size)
                return original(size)

            with patch.object(Path, 'open', return_value=handle), patch.object(handle, 'readline', read):
                data = await p.collect(self.conn, [], [path], collection_id=self.group, quiet=True,
                                       allow_private_endpoints=True, max_bytes=64)
        self.assertEqual(calls, [65, 65 - len(prefix)])
        self.assertEqual(data['budget']['bytes'], 64)
        self.assertEqual(data['sources'], [report(1, 1, error='SOURCE_BYTE_BUDGET')])
        self.assertEqual(self.members(), [A])
        with self.assertRaisesRegex(p.SourceFetchError, 'SOURCE_LINE_TOO_LARGE'):
            await p.collect(self.conn, [], [path], quiet=True, max_source_line_bytes=64,
                            allow_private_endpoints=True)

    async def test_normalized_duplicates_preserve_first_source_and_membership_on_repeat(self):
        fixture.mark_seen(self.conn, (A, 'previous'))
        fixture.add_candidate(self.conn, D)
        p.record_candidate_meta(self.conn, A, country='DE')
        first = f'# list\n192.0.2.1:08080\n {A}/ \nEDGE.invalid.:0080\nwrong\n{BLOCKED}\n'
        second = f'{B}\n{A}\nsocks5://[2001:0db8::1]:1080\n{C}\n{BLOCKED}\n'
        with patch.object(p, 'COLLECT_WRITE_BATCH', 3):
            result = await self.collect(first, second)
        self.assertEqual(result['sources'], [report(1, 5, invalid=1, blocked=1), report(2, 5, blocked=1)])
        self.assertEqual((result['unique'], result['blocked'], result['budget']['items']), (4, 2, 3))
        self.assertEqual(self.members(), sorted([A, B, C]))
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [A, D])
        self.assertEqual(tuple(self.conn.execute(
            'SELECT country,source FROM candidate_meta WHERE proxy=?', (A,)).fetchone()), ('DE', 'previous'))
        self.now = 200
        again = await self.collect(f'{A}\n{A}\n', origin='manual', max_items=0)
        self.assertEqual(again['budget']['items'], 0)
        self.assertFalse(again['budget_exhausted'])
        links = self.conn.execute("""
            SELECT e.canonical,m.origin,m.added_at,s.origin,s.added_at,s.last_seen_at
            FROM membership m JOIN endpoints e ON m.endpoint_id=e.id
            JOIN membership_source s USING(collection_id,endpoint_id)
            WHERE m.collection_id=? AND s.source_id='local'
        """, (self.group,))
        self.assertCountEqual([tuple(r) for r in links],
                              [(addr, 'import', 100, 'import', 100, 200 if addr == A else 100)
                               for addr in (A, B, C)])
        self.assertCountEqual([r[0] for r in self.conn.execute("SELECT proxy FROM candidate_seen WHERE source='local'")],
                              [A, B, C])

    async def test_item_cap_counts_only_new_members_and_stops_at_first_excess_address(self):
        fixture.add_candidate(self.conn, A, collection_id=self.group, origin='manual')
        fixture.add_candidate(self.conn, B)  # Known globally, new to this collection.
        first = f'{A}\n{B}\nEDGE.invalid:080\n'
        prefix = f'{B}\n{C}\n{C}\n{A}\nbad\n{BLOCKED}\n{D}\n'
        data = await self.collect(first, prefix + 'not read\n', 'also not read\n', max_items=2)
        self.assertEqual(data['sources'], [
            report(1, 3), report(2, 7, invalid=1, blocked=1, error='SOURCE_ITEM_BUDGET')])
        self.assertEqual(data['budget']['items'], 2)
        self.assertEqual(data['budget']['bytes'], len((first + prefix).encode()))
        self.assertEqual(data['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(self.members(), sorted([A, B, C]))
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [B])
        self.assertIsNone(self.conn.execute('SELECT id FROM endpoints WHERE canonical=?', (D,)).fetchone())

    async def test_protocol_detection_honors_cap_inside_a_single_line(self):
        body = 'socks5://192.0.2.1:8080\n192.0.2.1:8080\n'
        limited = await self.collect(body + 'bad\n', detect_protocols=True, max_items=2)
        self.assertEqual(limited['sources'], [report(1, 2, error='SOURCE_ITEM_BUDGET')])
        self.assertEqual(limited['budget']['items'], 2)
        self.assertEqual(self.members(), [A, 'socks5://192.0.2.1:8080'])
        refill = await self.collect(body, detect_protocols=True, max_items=1)
        self.assertEqual(refill['sources'], [report(1, 2)])
        self.assertEqual(refill['budget']['items'], 1)
        self.assertEqual(self.members(), [A, 'socks4://192.0.2.1:8080', 'socks5://192.0.2.1:8080'])

    async def test_repeated_addresses_keep_first_and_last_times_across_sqlite_chunks(self):
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32)
        addresses = [f'http://item{i:02}.invalid:8000' for i in range(20)]
        body = '\n'.join(addresses + addresses)
        result = await self.collect(body, max_items=25, now=count(100).__next__)
        self.assertEqual(result['budget']['items'], 20)
        self.assertEqual(self.members(), addresses)
        times = self.conn.execute("""
            SELECT m.added_at, s.added_at, s.last_seen_at
            FROM membership m JOIN membership_source s USING(collection_id,endpoint_id)
            WHERE m.collection_id=? AND s.source_id='local'
        """, (self.group,)).fetchall()
        self.assertEqual(len(times), 20)
        for added, first, last in times:
            self.assertEqual(added, first)
            self.assertLess(first, last)

    async def test_byte_budget_includes_comments_and_blank_lines_and_preview_is_isolated(self):
        first, prefix = f'# список\n{A}\n', f'\n{B}\n'
        denied = await self.collect(first, prefix, private=False)
        self.assertEqual(denied['sources'], [report(1, 1, invalid=1), report(2, 1, invalid=1)])
        self.assertEqual(self.members(), [])
        fixture.add_candidate(self.conn, D)
        maximum = len((first + prefix).encode()) + 1
        before = self.conn.total_changes
        preview = await self.collect(first, prefix + C, preview=True, max_bytes=maximum)
        self.assertTrue(preview['preview'])
        self.assertEqual(preview['sample'], [A, B])
        self.assertEqual(self.conn.total_changes, before)
        self.assertEqual(self.members(), [])
        self.assertEqual(self.members(db.PUBLIC_COLLECTION_ID), [D])
        actual = await self.collect(first, prefix + C, max_bytes=maximum)
        self.assertEqual(actual['sources'], [report(1, 1), report(2, 1, error='SOURCE_BYTE_BUDGET')])
        self.assertEqual(actual['budget'], preview['budget'])
        self.assertEqual(actual['budget']['bytes'], maximum)
        self.assertTrue(actual['budget_exhausted'])
        self.assertEqual(self.members(), [A, B])

    async def test_crlf_uses_actual_file_bytes_at_the_boundary(self):
        body = '192.0.2.1:8080\r\n192.0.2.2:8080\r\n'
        self.assertEqual(len(body.encode()), 32)
        limited = await self.collect(body, max_bytes=31)
        self.assertEqual(limited['sources'], [report(1, 1, error='SOURCE_BYTE_BUDGET')])
        self.assertEqual(limited['budget']['bytes'], 31)
        self.assertEqual(self.members(), [A])
        exact = await self.collect(body, max_bytes=32)
        self.assertEqual(exact['sources'], [report(1, 2)])
        self.assertEqual(exact['budget']['bytes'], 32)
        self.assertEqual(self.members(), [A, 'http://192.0.2.2:8080'])

    async def test_batch_is_atomic_across_tables_and_preserves_surrounding_writes(self):
        await self.collect(A)
        self.conn.execute("""CREATE TRIGGER reject_source BEFORE INSERT ON membership_source
                             WHEN NEW.source_id='local'
                             BEGIN SELECT RAISE(ABORT,'local source write failed'); END""")
        self.conn.execute('BEGIN')
        other = db.create_collection(self.conn, 'Unrelated')
        before = self.snapshot()
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'local source write failed'):
            await self.collect(f'{B}\n{C}\n')
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(db.get_collection(self.conn, other))
        self.conn.execute('DROP TRIGGER reject_source')
        self.conn.commit()
        self.assertEqual((await self.collect(f'{B}\n{C}\n'))['budget']['items'], 2)

    async def test_one_slot_refill_reads_membership_in_batches_and_stops_before_later_duplicates(self):
        known = [f'http://192.0.2.1:{10000 + i}' for i in range(1000)]
        await self.collect('\n'.join(known + [B]))
        prefix = '\r\n'.join(known + [A, '192.0.2.1:08080', 'bad', BLOCKED, D]) + '\r\n'
        tail = f'{B}\r\n{known[0]}\r\nnot counted\r\n'
        reads = []

        def trace(sql):
            if sql.lstrip().upper().startswith(('SELECT', 'WITH')) and 'membership' in sql.lower():
                reads.append(sql[:80])

        self.conn.set_trace_callback(trace)
        try:
            data = await self.collect(prefix + tail, max_items=1, max_bytes=len((prefix + tail).encode()) - 1,
                                      now=count(200).__next__)
        finally:
            self.conn.set_trace_callback(None)
        self.assertEqual(data['sources'], [report(1, 1005, invalid=1, blocked=1, error='SOURCE_ITEM_BUDGET')])
        self.assertEqual(data['budget']['items'], 1)
        self.assertEqual(data['budget']['bytes'], len(prefix.encode()))
        self.assertEqual(data['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(self.members(), sorted(known + [A, B]))
        seen = dict(self.conn.execute("SELECT endpoint_id,last_seen_at FROM membership_source WHERE source_id='local'"))
        self.assertEqual(seen[db.endpoint_id(B)], 100)
        self.assertLess(seen[db.endpoint_id(known[0])], seen[db.endpoint_id(known[-1])])
        self.assertLess(len(reads), 32)

    async def test_byte_limit_precedes_expansion_of_the_line_that_would_exceed_the_item_cap(self):
        await self.collect(B)
        prefix = f'{B}\r\n192.0.2.1:8080\r\n'
        size = len(prefix.encode())
        too_short = await self.collect(prefix, detect_protocols=True, max_items=1, max_bytes=size - 1)
        self.assertEqual(too_short['sources'], [report(1, 1, error='SOURCE_BYTE_BUDGET')])
        self.assertEqual(too_short['budget']['exhausted'], ['SOURCE_BYTE_BUDGET'])
        self.assertEqual(self.members(), [B])
        fits = await self.collect(prefix + 'bad\r\n', detect_protocols=True, max_items=1, max_bytes=size)
        self.assertEqual(fits['sources'], [report(1, 2, error='SOURCE_ITEM_BUDGET')])
        self.assertEqual(fits['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(fits['budget']['bytes'], size)
        self.assertEqual(self.members(), [A, B])

    async def test_late_sql_failure_rolls_back_earlier_windows_in_the_same_local_batch(self):
        known = [f'http://192.0.2.1:{10000 + i}' for i in range(700)]
        await self.collect('\n'.join(known))
        before = self.snapshot()
        self.now = 200
        self.conn.execute("""
            CREATE TEMP TRIGGER reject_late BEFORE INSERT ON membership_source
            WHEN (SELECT count(*) FROM membership_source WHERE last_seen_at=200) >= 600
            BEGIN SELECT RAISE(ABORT, 'late local write failed'); END
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'late local write failed'):
            await self.collect('\n'.join([A] + known), max_items=1)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.snapshot(), before)

    async def test_sql_writes_are_batched_and_a_local_file_needs_no_client(self):
        rows = [f'192.0.2.1:{2000+i}' for i in range(600)]
        data = '\n'.join(item for row in rows for item in (row, 'http://' + row, row + '/'))
        writes = []
        self.conn.set_trace_callback(lambda sql: writes.append(sql[:30]) if sql.startswith('INSERT') else None)
        try:
            with patch.object(p.httpx, 'AsyncClient', side_effect=AssertionError('unexpected transport')):
                result = await self.collect(data, max_items=600)
                self.assertEqual(result['raw_rows'], 1800)
                self.assertEqual(result['budget']['items'], 600)
                again = await self.collect(data, max_items=1)
                self.assertEqual(again['budget']['items'], 0)
                self.assertFalse(again['budget_exhausted'])
        finally:
            self.conn.set_trace_callback(None)
        self.assertLess(len(writes), 100)
        self.assertEqual(self.members(), ['http://' + r for r in rows])

    def test_exact_address_rules_skip_url_parsing_without_disabling_ip_or_cidr_rules(self):
        with patch('proxy_workbench.proxies.checks.reputation.urlsplit', side_effect=AssertionError('unneeded URL parse')):
            self.assertIsNone(p.Denylist.empty().match(A))
            exact = p.Denylist(proxies=[A])
            self.assertEqual(exact.match(A), 'proxy')
            self.assertIsNone(exact.match(B))
        self.assertEqual(p.Denylist.from_text('192.0.2.1').match(A), 'ip')
        self.assertEqual(p.Denylist.from_text('2001:db8::/32').match(C), 'cidr')

    async def test_unreadable_tail_cannot_override_an_earlier_item_limit(self):
        path = self.home / 'tail.txt'
        prefix = b'192.0.2.1:8080\n192.0.2.2:8080\n'
        for padding in (b'', b'# comment\n' * 2000):
            path.write_bytes(prefix + padding + b'\xff')
            cap = 0 if self.members() else 1
            result = await p.collect(self.conn, [], [path], max_items=cap, collection_id=self.group,
                                     allow_private_endpoints=True, quiet=True)
            self.assertEqual(result['sources'], [report(1, 2, error='SOURCE_ITEM_BUDGET')])
            self.assertEqual(result['budget']['bytes'], len(prefix))
            self.assertEqual(self.members(), [A])
        path.write_bytes(b'\xff\n' + prefix)
        with self.assertRaises(UnicodeDecodeError):
            await p.collect(self.conn, [], [path], max_items=1, collection_id=self.group,
                            allow_private_endpoints=True, quiet=True)
        self.assertEqual(self.members(), [A])

    async def test_byte_budget_stops_before_an_unreadable_line(self):
        body = b'192.0.2.1:8080\r\n'
        path = self.home / 'bad-tail.txt'
        path.write_bytes(body + b'\xff\r\n')
        data = await p.collect(self.conn, [], [path], max_bytes=len(body), max_items=2,
                               collection_id=self.group, allow_private_endpoints=True, quiet=True)
        self.assertEqual(data['sources'], [report(1, 1, error='SOURCE_BYTE_BUDGET')])
        self.assertEqual(data['budget']['bytes'], len(body))
        self.assertEqual(self.members(), [A])
