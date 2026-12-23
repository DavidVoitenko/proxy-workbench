"""Reusing verified membership must still refresh the local source records."""
from contextlib import closing
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import mark_seen


class KnownMemberTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                            (socket, 'getaddrinfo'), (p.httpx, 'AsyncClient')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Local')
        self.path = home / 'input.txt'

    def add_manual(self, addresses):
        # These members have never been offered by a list. No candidates,
        # source links or candidate metadata exist for them yet.
        with self.conn:
            self.conn.execute('BEGIN')
            for proxy in addresses:
                endpoint = db.upsert_endpoint(self.conn, proxy, country='PL')
                db.add_member(self.conn, self.group, endpoint, origin='manual', now=120)

    async def refill(self, addresses, want):
        self.path.write_text('\n'.join(addresses), encoding='utf-8')
        # BEFORE INSERT sees even the rows that INSERT OR IGNORE would discard.
        self.conn.executescript("""
            CREATE TEMP TABLE attempts(collection_id TEXT, endpoint_id TEXT);
            CREATE TEMP TRIGGER record_attempt BEFORE INSERT ON main.membership
            BEGIN INSERT INTO attempts VALUES (NEW.collection_id, NEW.endpoint_id); END;
        """)
        return await p.collect_to_size(self.conn, self.group, lambda: [], [self.path], want=want,
                                       origin='import', allow_private_endpoints=True, quiet=True, now=lambda: 300)

    def local_records(self):
        rows = self.conn.execute("""
            SELECT e.canonical, m.origin, m.added_at, s.origin, s.added_at, s.last_seen_at,
                   e.country, meta.country, meta.source
            FROM membership m JOIN endpoints e ON e.id=m.endpoint_id
            JOIN membership_source s USING (collection_id,endpoint_id)
            JOIN candidates c ON c.proxy=e.canonical AND c.endpoint_id=e.id
            JOIN candidate_seen cs ON cs.proxy=c.proxy AND cs.endpoint_id=e.id AND cs.source='local'
            JOIN candidate_meta meta ON meta.proxy=c.proxy
            WHERE m.collection_id=? AND s.source_id='local'
        """, (self.group,))
        return {proxy: tuple(fields) for proxy, *fields in rows}

    async def test_only_the_member_new_to_this_collection_needs_an_insert(self):
        imported = [f'http://old{i}.invalid:8000' for i in range(p.LOCAL_ITEM_WINDOW)]
        manual = [f'http://manual{i}.invalid:8000' for i in range(p.LOCAL_ITEM_WINDOW)]
        self.path.write_text('\n'.join(imported), encoding='utf-8')
        await p.collect(self.conn, [], [self.path], collection_id=self.group, allow_private_endpoints=True,
                        origin='public', quiet=True, now=lambda: 100)
        self.add_manual(manual)
        p.record_candidate_meta(self.conn, imported[0], country='NL')
        other = 'http://other.invalid:8800'
        endpoint = mark_seen(self.conn, (other, 'previous'))
        p.record_candidate_meta(self.conn, other, country='DE')
        self.conn.commit()
        addresses = imported + manual + [other]
        result = await self.refill(addresses, len(addresses))
        self.assertEqual((result['goal_met'], result['added'], result['budget']['items']), (True, 1, 1))
        self.assertEqual(result['collection_size'], len(addresses))
        self.assertEqual([r[0] for r in p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)], [other])
        records = self.local_records()
        self.assertCountEqual(records, addresses)
        for proxy in imported:
            country = 'NL' if proxy == imported[0] else None
            self.assertEqual(records[proxy], ('public', 100, 'public', 100, 300, None, country, 'local'))
        for proxy in manual:
            self.assertEqual(records[proxy], ('manual', 120, 'import', 300, 300, 'PL', None, 'local'))
        self.assertEqual(records[other], ('import', 300, 'import', 300, 300, None, 'DE', 'previous'))
        attempts = list(self.conn.execute('SELECT collection_id,endpoint_id FROM attempts'))
        self.assertEqual(len(attempts), 1)
        self.assertEqual(tuple(attempts[0]), (self.group, endpoint))

    async def test_one_known_address_in_the_final_window_cannot_fill_the_last_slot(self):
        addresses = [f'http://known{i}.invalid:8080' for i in range(p.LOCAL_ITEM_WINDOW + 1)]
        self.add_manual(addresses)
        result = await self.refill(addresses, len(addresses) + 1)
        self.assertEqual((result['goal_met'], result['added'], result['budget']['items']), (False, 0, 0))
        self.assertEqual(result['collection_size'], len(addresses))
        self.assertCountEqual(self.local_records(), addresses)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM attempts').fetchone()[0], 0)
