"""Read-only comparison of two collection memberships through the loopback GUI."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


ROUTE = '/api/collections/compare'
GROUPS = ('left', 'shared', 'right')
LEFT = {
    'http://192.0.2.1:8080': 1001.25,
    'http://[2001:db8::1]:8080': None,
    'http://edge.example.invalid:1080': 1003,
    'socks5://edge.example.invalid:1080': 1004,
    'socks5://[2001:db8::2]:1080': 0,
}
RIGHT = {
    'https://192.0.2.1:8080': 2001,
    'http://[2001:db8::1]:8080': 2002.5,
    'socks5://edge.example.invalid:1080': 2003,
    'socks4://edge.example.invalid:1080': None,
}
OUTSIDE = 'http://outside.invalid:8080'


def counts(rows):
    return {group: sum(row['group'] == group for row in rows) for group in GROUPS}


def union_rows(left, right):
    rows = []
    for address in sorted(left.keys() | right.keys()):
        group = 'right' if address not in left else 'left' if address not in right else 'shared'
        rows.append(dict(proxy=address, group=group, left_added_at=left.get(address),
                         right_added_at=right.get(address)))
    return rows


class CollectionCompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.home = Path(temp.name)
        cls.path = cls.home / 'proxies.sqlite3'
        cls.large = {'many-a': {}, 'many-b': {}}
        for i in reversed(range(617)):
            address = f'http://node{i:03}.invalid:8080'
            if i % 3 != 2:
                cls.large['many-a'][address] = 3000 + i
            if i % 3 != 0:
                cls.large['many-b'][address] = 4000 + i
        first = next(iter(LEFT))
        shared = 'socks5://edge.example.invalid:1080'
        collections = {'a': LEFT, 'b': RIGHT, 'empty': {}, 'also-empty': {},
                       'third': {first: 7, shared: 8, OUTSIDE: 9}, 'archived': {shared: 10}, **cls.large}
        with closing(proxytool.open_db(cls.path)) as conn, conn:
            for identifier, members in collections.items():
                db.create_collection(conn, 'PRIVATE-' + identifier, collection_id=identifier)
                for address, added in members.items():
                    eid = db.upsert_endpoint(conn, address)
                    db.add_member(conn, identifier, eid, now=added)
                    # A nullable legacy timestamp is not evidence of nonmembership.
                    if added is None:
                        conn.execute('UPDATE membership SET added_at=NULL WHERE collection_id=? AND endpoint_id=?',
                                     (identifier, eid))
            db.archive_collection(conn, 'archived')
            db.add_member(conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id(OUTSIDE), now=99)
            db.add_scope_exclusion(conn, first)
            db.upsert_endpoint(conn, shared, provider='PRIVATE-provider')
            conn.execute('INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision) '
                         'VALUES (?, ?, ?, ?, ?)', ('PRIVATE-access', db.endpoint_id(shared), 'manual', 'PRIVATE-ref', 1))
        cls.server = ws.ServerFixture(cls.home)
        cls.addClassCleanup(cls.server.close)
        cls.client = cls.server.client
        cls.server.app.annotations.write(dict(entries={shared: dict(note='PRIVATE-note', tags=['PRIVATE-tag'])}))

    def compare(self, left='a', right='b', **query):
        response = self.client.get(ROUTE, params=dict(left=left, right=right, **query))
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertNotIn('PRIVATE-', response.text)
        return response.json()

    def test_exact_membership_protocol_timestamps_and_swapped_sides(self):
        for a, b, left, right in [('a', 'b', LEFT, RIGHT), ('b', 'a', RIGHT, LEFT)]:
            with self.subTest(left=a):
                expected = union_rows(left, right)
                data = self.compare(a, b)
                self.assertEqual(data, dict(left=a, right=b, group='all', counts=counts(expected),
                                            filtered=counts(expected), matched=len(expected),
                                            offset=0, limit=50, rows=expected))
                # Neither public membership nor a third list affects this pair.
                self.assertNotIn(OUTSIDE, [row['proxy'] for row in data['rows']])
                for group in (*GROUPS, 'different'):
                    selected = [r for r in expected if (r['group'] != 'shared' if group == 'different'
                                                       else r['group'] == group)]
                    self.assertEqual(self.compare(a, b, group=group),
                                     dict(data, group=group, matched=len(selected), rows=selected))

    def test_search_is_literal_and_precedes_group_filter_and_paging(self):
        expected = union_rows(LEFT, RIGHT)
        for query in ('  eDGe  ', '[2001:DB8::1]', '192.0.2.1:8080', '  ', '%', '_',
                      '*', "' OR 1=1 --", 'outside', 'PRIVATE-', 'x' * 128):
            matches = [r for r in expected if query.strip().lower() in r['proxy']]
            with self.subTest(query=query):
                data = self.compare(q=query, group='different', offset=999, limit=1)
                different = [row for row in matches if row['group'] != 'shared']
                self.assertEqual(data['counts'], dict(left=3, shared=2, right=2))
                self.assertEqual(data['filtered'], counts(matches))
                self.assertEqual(data['matched'], len(different))
                self.assertEqual(data['offset'], max(0, len(different) - 1))
                self.assertEqual(data['rows'], different[-1:])
        self.assertEqual(self.compare(q='[2001:DB8::1]', group='shared')['rows'],
                         [row for row in expected if '[2001:db8::1]' in row['proxy']])

    def test_over_two_hundred_members_per_group_and_last_page_recovery(self):
        expected = union_rows(self.large['many-a'], self.large['many-b'])
        for group in ('all', *GROUPS, 'different'):
            with self.subTest(group=group):
                if group == 'different':
                    selected = [r for r in expected if r['group'] != 'shared']
                else:
                    selected = [r for r in expected if group == 'all' or r['group'] == group]
                self.assertGreater(len(selected), 200)
                rows = []
                for offset in range(0, len(selected), 200):
                    page = self.compare('many-a', 'many-b', group=group, offset=offset, limit=200)
                    self.assertEqual((page['limit'], page['offset'], page['matched']), (200, offset, len(selected)))
                    self.assertEqual(page['counts'], counts(expected))
                    self.assertEqual(page['filtered'], counts(expected))
                    self.assertEqual(page['rows'], selected[offset:offset + 200])
                    rows.extend(page['rows'])
                self.assertEqual(rows, selected)
                self.assertEqual(self.compare('many-a', 'many-b', group=group, limit=200, offset=10**30), page)
        page = self.compare('many-a', 'many-b', offset=17)
        self.assertEqual(page['rows'], expected[17:67])
        narrowed = self.compare('many-a', 'many-b', q='NODE00', limit=5, offset=10)
        self.assertEqual((narrowed['offset'], narrowed['matched'], narrowed['rows']), (5, 10, expected[5:10]))

    def test_empty_lists_are_independent_and_public_base_is_only_explicit(self):
        empty = self.compare('empty', 'also-empty', offset=99)
        self.assertEqual(empty, dict(left='empty', right='also-empty', counts=counts([]), filtered=counts([]),
                                     group='all', matched=0, rows=[], limit=50, offset=0))
        left = self.compare('a', 'empty')
        self.assertEqual(left['rows'], union_rows(LEFT, {}))
        self.assertEqual(self.compare('empty', 'a')['rows'], union_rows({}, LEFT))
        self.assertEqual(self.compare('empty', db.PUBLIC_COLLECTION_ID)['rows'], union_rows({}, {OUTSIDE: 99}))
        shared = self.compare('a', 'empty', group='shared', offset=19)
        self.assertEqual((shared['matched'], shared['rows'], shared['offset']), (0, [], 0))
        self.assertEqual(shared['filtered'], left['counts'])

    def test_bad_parameters_and_unavailable_collections_never_fall_back(self):
        pair = dict(left='a', right='b')
        invalid = [{}, dict(left='a'), dict(right='b'), dict(left='a', right='a'),
                   dict(left='a', right=' a '), dict(pair, unknown='x')]
        for field in ('left', 'right'):
            for value in ('', '  ', 'missing', 'archived'):
                invalid.append(dict(pair, **{field: value}))
        for field, value in dict(pair, group='shared', limit='50', offset='0', q='edge').items():
            invalid.append(dict(pair, **{field: [value, value]}))
        for fields in (dict(limit=0), dict(limit=201), dict(limit=''), dict(limit='1.5'),
                       dict(offset=-1), dict(offset='1_0'), dict(offset=''), dict(group='unique'),
                       dict(group=''), dict(q='x' * 129)):
            invalid.append(dict(pair, **fields))
        for params in invalid:
            with self.subTest(params=params):
                response = self.client.get(ROUTE, params=params)
                self.assertEqual(response.status_code, 400, response.text[:200])
                self.assertNotIn('PRIVATE-', response.text)

    def test_session_and_same_origin_required(self):
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://another.invalid'}):
            response = self.client.get(ROUTE, params=dict(left='a', right='b'), headers=headers)
            self.assertEqual(response.status_code, 403)
            self.assertNotIn('PRIVATE-', response.text)
            self.assertNotIn('rows', response.json())

    def test_comparison_does_not_change_storage_or_initialize_a_missing_database(self):
        def files(folder):
            # SQLite readers use shared memory for their read marks.
            return {p.relative_to(folder): ws.file_snapshot(p)
                    for p in folder.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer:
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = files(self.home)
            self.compare('many-a', 'many-b', group='shared', q='node', limit=200)
            self.compare('a', 'b', group='different')
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(files(self.home), before)
        with tempfile.TemporaryDirectory() as folder, closing(ws.ServerFixture(Path(folder))) as server:
            before = files(Path(folder))
            response = server.client.get(ROUTE, params=dict(left=db.PUBLIC_COLLECTION_ID,
                                                           right=db.LEGACY_COLLECTION_ID))
            self.assertEqual(response.status_code, 400)
            self.assertEqual(files(Path(folder)), before)

    def test_summary_and_window_share_a_single_read_transaction_with_bounded_queries(self):
        app = self.server.app
        connect = app.read_connection
        queries = []

        def track():
            conn = connect()
            self.assertTrue(conn.in_transaction)
            conn.set_trace_callback(queries.append)
            return conn

        for size in (1, 200):
            with self.subTest(size=size), patch.object(app, 'read_connection', side_effect=track) as read, \
                    patch.object(app, 'collection_member_rows', side_effect=AssertionError('full membership')):
                queries.clear()
                page = self.compare('many-a', 'many-b', q='node', group='different', limit=size, offset=10)
                self.assertEqual(len(page['rows']), size)
                read.assert_called_once()
                self.assertLessEqual(len(queries), 3)
                self.assertTrue(any(f'LIMIT {size} OFFSET 10' in sql for sql in queries))
