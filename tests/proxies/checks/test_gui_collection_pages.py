"""Collection pages, overlap and compact write responses over local fixtures."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


class CollectionPageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.expected = []
        with closing(proxytool.open_db(home / 'proxies.sqlite3')) as conn, conn:
            self.group = db.create_collection(conn, 'Group', collection_id='group')
            self.empty = db.create_collection(conn, 'Empty', collection_id='empty')
            other = db.create_collection(conn, 'Other', collection_id='other')
            third = db.create_collection(conn, 'Third', collection_id='another')
            for i in reversed(range(257)):
                proxy = f'http://item{i:03d}.invalid:8080'
                eid = db.upsert_endpoint(conn, proxy)
                groups = [self.group]
                if i % 2 == 0:
                    groups.append(other)
                if i % 6 == 0:
                    groups.append(third)
                for group in groups:
                    db.add_member(conn, group, eid, now=1000 + i)
                self.expected.append(dict(proxy=proxy, added_at=1000 + i, origin='manual',
                                          collections=sorted(groups)))
            db.add_member(conn, other, db.upsert_endpoint(conn, 'http://outside.invalid:8080'))
        self.expected.reverse()
        self.server = ws.ServerFixture(home)
        self.addCleanup(self.server.close)
        self.client = self.server.client

    def page(self, **params):
        params.setdefault('collection', self.group)
        response = self.client.get('/api/collections/members', params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def post(self, path, **params):
        response = self.client.post(path, json=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_old_shape_and_ordered_pages_with_complete_membership(self):
        self.assertEqual(self.page(), dict(collection=self.group, total=257, members=self.expected))
        first = self.page(limit=200, offset=0)
        self.assertEqual(first, dict(collection=self.group, members=self.expected[:200], total=257,
                                     matched=257, limit=200, offset=0))
        self.assertEqual(self.page(limit=200, offset=200)['members'], self.expected[200:])
        self.assertEqual(self.page(offset=17)['members'], self.expected[17:67])
        self.assertEqual(self.page(collection=self.empty, limit=1, offset=99),
                         dict(collection=self.empty, members=[], total=0, matched=0, offset=0, limit=1))

    def test_search_is_literal_and_overlap_is_applied_before_paging(self):
        for overlap in ('all', 'shared', 'unique'):
            with self.subTest(overlap=overlap):
                expected = [item for item in self.expected if 'item0' in item['proxy']
                            and (overlap == 'all' or (len(item['collections']) > 1) == (overlap == 'shared'))]
                page = self.page(q='  ItEm0  ', overlap=overlap, limit=11, offset=11)
                self.assertEqual(page['total'], 257)
                self.assertEqual(page['matched'], len(expected))
                self.assertEqual(page['members'], expected[11:22])
        for term in ('%', '_', "' OR 1=1 --", 'outside', 'x' * 128):
            self.assertEqual(self.page(q=term, offset=27),
                             dict(collection=self.group, total=257, matched=0, members=[], offset=0, limit=50))
        self.assertEqual(self.page(q='001')['members'], self.expected[1:2])

    def test_deleted_last_page_and_reduced_filter_roll_back_to_last_page_start(self):
        self.assertEqual(self.page(limit=128, offset=256)['members'], self.expected[256:])
        self.post('/api/collections/member-remove', collection=self.group,
                  proxy=self.expected[-1]['proxy'], include_members=False)
        page = self.page(limit=128, offset=256)
        self.assertEqual((page['total'], page['matched'], page['offset']), (256, 256, 128))
        self.assertEqual(page['members'], self.expected[128:256])
        page = self.page(limit=7, offset=10**30, q='item01')
        self.assertEqual((page['matched'], page['offset']), (10, 7))
        self.assertEqual(page['members'], self.expected[17:20])

    def test_bad_parameters_are_refused(self):
        for values in ({'limit': 0}, {'limit': 201}, {'limit': '1.2'}, {'limit': ''},
                       {'offset': '-1'}, {'offset': '1_0'}, {'overlap': 'private'},
                       {'q': 'x' * 129}, {'limit': ['1', '2']}, {'collection': 'missing'}):
            with self.subTest(values=values):
                response = self.client.get('/api/collections/members', params=values)
                self.assertEqual(response.status_code, 400, response.text[:200])

    def test_constant_number_of_queries_and_count_without_loading_members(self):
        app = self.server.app
        connect = app.read_connection
        queries = []

        def traced():
            conn = connect()
            conn.set_trace_callback(queries.append)
            return conn

        with patch.object(app, 'read_connection', side_effect=traced), \
                patch.object(app, 'collection_member_rows', side_effect=AssertionError('full read')):
            items = app.collections()['collections']
            sizes = {item['id']: item['members'] for item in items}
            self.assertEqual((sizes['group'], sizes['empty'], sizes['other']), (257, 0, 130))
            self.assertEqual(len(queries), 1)
            for limit in (1, 200):
                queries.clear()
                page = app.collection_members(dict(collection=self.group, limit=limit, overlap='shared'))
                self.assertEqual(len(page['members']), min(limit, 129))
                self.assertLessEqual(len(queries), 4)
                self.assertTrue(any(f'LIMIT {limit} OFFSET 0' in sql for sql in queries))
            queries.clear()
            self.assertEqual(app.collection_members(dict(collection=self.group))['members'], self.expected)
            self.assertLessEqual(len(queries), 2)

    def test_compact_write_and_import_skip_member_reads_and_legacy_commit_replays(self):
        proxy = 'http://added.invalid:8888'
        plan = self.post('/api/import/preview', collection=self.empty, text='192.0.2.4:8000')
        with patch.object(self.server.app, 'collection_members', side_effect=AssertionError('full read')) as read:
            added = self.post('/api/collections/members', collection=self.group, proxies=proxy, include_members=False)
            self.assertEqual(added['added'], 1)
            removed = self.post('/api/collections/member-remove', collection=self.group,
                                proxy=proxy, include_members=False)
            self.assertEqual(removed['removed'], 1)
            report = self.post('/api/import/commit', batch_id=plan['batch_id'], include_members=False)
            self.assertEqual(report['counts']['added'], 1)
            for result in (added, removed, report):
                self.assertNotIn('members', result)
            read.assert_not_called()
        replay = self.post('/api/import/commit', batch_id=plan['batch_id'])
        self.assertTrue(replay['replayed'])
        self.assertEqual(replay['members'], self.page(collection=self.empty))
        legacy = self.post('/api/collections/members', collection=self.empty, proxies=proxy)
        self.assertEqual(legacy['members']['total'], 2)
        legacy = self.post('/api/collections/member-remove', collection=self.empty, proxy=proxy)
        self.assertEqual(legacy['members']['total'], 1)
