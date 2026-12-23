"""Manage saved views through the authenticated loopback GUI only."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile
import threading
import unittest

from tests.support import web_support as ws


MANAGE = '/api/views/manage'
QUERY = dict(view='fresh', sort='quality', country='DE', min_success=0.75, max_latency=240,
             mark='tagged', tag='Робота', filter_chip='fast')
COLUMNS = ['proxy', 'country', 'latency']
SECRET = 'user:PRIVATE-value@example.invalid'


def create(name):
    return dict(op='create', name=name, query=QUERY, columns=COLUMNS)


def edit(view, op, **changes):
    return dict(op=op, id=view['id'], revision=view['revision'], **changes)


class ViewManagerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        server = ws.ServerFixture(Path(temp.name))
        self.addCleanup(server.close)
        self.client, self.store = server.client, server.app.views

    def snapshot(self):
        path = self.store.path
        return (path.stat().st_mtime_ns, path.read_bytes()) if path.exists() else None

    def check(self, response, status):
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', 'example.invalid', 'Traceback', str(self.store.path.parent)):
            self.assertNotIn(private, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
        return data

    def listing(self):
        before = self.snapshot()
        result = self.check(self.client.get(MANAGE), 200)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(set(result), {'views'})
        for view in result['views']:
            keys = {'id', 'revision', 'unavailable'} if view.get('unavailable') else {
                'id', 'revision', 'name', 'query', 'columns'}
            self.assertEqual(set(view), keys)
            self.assertTrue(isinstance(view['revision'], str) and view['revision'])
        return result['views']

    def post(self, body):
        result = self.check(self.client.post(MANAGE, json=body), 200)
        self.assertEqual(set(result), {'removed'} if body['op'] == 'delete' else {'view'})
        self.assertTrue(all('revision' not in row for row in self.store.read()['views']))
        return result.get('view', result.get('removed'))

    def refused(self, body, status=400, code=None):
        before = self.snapshot()
        data = self.check(self.client.post(MANAGE, json=body), status)
        self.assertEqual(self.snapshot(), before)
        if code:
            self.assertEqual(data['code'], code)

    def test_create_update_and_existing_import_export_format(self):
        self.assertEqual(self.listing(), [])
        self.assertFalse(self.store.path.exists())
        a = self.post(create('  Київ  '))
        b = self.post(create('Second'))
        self.assertEqual((a['name'], a['query'], a['columns']), ('Київ', QUERY, COLUMNS))
        self.assertNotEqual(a['id'], b['id'])
        self.assertEqual(self.listing(), [a, b])
        updated = self.post(edit(a, 'update', query=dict(view='stale'), columns=['age', 'proxy']))
        self.assertEqual((updated['id'], updated['name']), (a['id'], a['name']))
        self.assertNotEqual(updated['revision'], a['revision'])
        self.assertEqual(self.listing(), [updated, b])
        legacy = self.client.get('/api/views').json()['views']
        self.assertEqual([row['id'] for row in legacy], [a['id'], b['id']])
        exported = self.client.post('/api/views/export', json={}).json()
        expected = [dict(name='Київ', query=dict(view='stale'), columns=['age', 'proxy']),
                    dict(name='Second', query=QUERY, columns=COLUMNS)]
        self.assertEqual(exported, dict(kind='proxy-workbench-saved-views', version=1, views=expected))
        self.assertEqual(self.post(edit(updated, 'delete')), a['id'])
        self.assertEqual(self.post(edit(b, 'delete')), b['id'])
        ticket = self.client.post('/api/views/import-preview', json=dict(document=exported)).json()
        imported = self.client.post('/api/views/import', json=dict(document=exported,
                                                                   preview_token=ticket['preview_token']))
        self.assertEqual(imported.status_code, 200)
        rows = self.listing()
        self.assertEqual([{k: row[k] for k in ('name', 'query', 'columns')} for row in rows], expected)
        self.assertTrue({row['id'] for row in rows}.isdisjoint({a['id'], b['id']}))

    def test_legacy_projection_rename_in_place_and_duplicate_only_safe_fields(self):
        previous = dict(id='legacy-1', name='Old', created_at=123, internal='PRIVATE-metadata',
                        query=dict(country=['DE'], offset=50, api_key='PRIVATE-old', rows=['PRIVATE-address']),
                        columns=['proxy', 'retired', 'age', 'proxy'])
        other = dict(id='legacy-2', name='Other', query={}, columns=['age'])
        self.store.write(dict(version=4, local='PRIVATE-top', views=[previous, other]))
        first, second = self.listing()
        self.assertEqual((first['query'], first['columns']), (dict(country='DE'), ['proxy', 'age']))
        renamed = self.post(edit(first, 'rename', name='  Renamed  '))
        self.assertEqual(renamed['id'], first['id'])
        self.assertNotEqual(renamed['revision'], first['revision'])
        self.assertEqual(self.store.read(), dict(version=4, local='PRIVATE-top',
                                                views=[dict(previous, name='Renamed'), other]))
        duplicate = self.post(edit(renamed, 'duplicate', name='Copy'))
        self.assertNotIn(duplicate['id'], (first['id'], second['id']))
        self.assertEqual((duplicate['query'], duplicate['columns']), (first['query'], first['columns']))
        self.assertEqual(self.listing(), [renamed, second, duplicate])
        disk = self.store.read()
        self.assertEqual((disk['version'], disk['local']), (4, 'PRIVATE-top'))
        self.assertEqual(disk['views'][0], dict(previous, name='Renamed'))
        self.assertNotIn('PRIVATE-', json.dumps(disk['views'][-1]))
        self.assertEqual(disk['views'][-1]['query'], dict(country='DE'))

    def test_versions_follow_each_complete_record_not_the_document(self):
        a = self.post(create('A'))
        b = self.post(create('B'))
        document = self.store.read()
        document.update(local='PRIVATE-new')
        document['views'][0]['internal'] = 'PRIVATE-changed'
        self.store.write(document)
        current, unaffected = self.listing()
        self.assertEqual(unaffected, b)
        self.assertNotEqual(current['revision'], a['revision'])
        self.assertEqual(current, dict(a, revision=current['revision']))
        for body in (edit(a, 'rename', name='New'), edit(a, 'duplicate', name='Copy'),
                     edit(a, 'update', query={}, columns=['age']), edit(a, 'delete'),
                     dict(edit(current, 'delete'), revision=b['revision'])):
            self.refused(body, 409, 'view_changed')
        renamed = self.post(edit(b, 'rename', name='Independent'))
        self.assertEqual(self.listing(), [current, renamed])
        self.assertEqual(self.post(edit(current, 'delete')), a['id'])
        self.refused(edit(current, 'rename', name='Stale'), 409, 'view_changed')
        self.refused(edit(current, 'delete'), 409, 'view_changed')
        self.assertEqual(self.listing(), [renamed])
        self.assertEqual(self.store.read()['local'], 'PRIVATE-new')

    def test_simultaneous_edits_with_one_revision_have_one_winner(self):
        row = self.post(create('Office'))
        barrier = threading.Barrier(2, timeout=5)

        def save(body):
            barrier.wait()
            return self.client.post(MANAGE, json=body)

        attempts = [edit(row, 'rename', name='Renamed'), edit(row, 'update', query={}, columns=['proxy'])]
        with ThreadPoolExecutor(max_workers=2) as workers:
            success, stale = sorted(workers.map(save, attempts), key=lambda r: r.status_code)
        winner = self.check(success, 200)['view']
        self.assertEqual(self.check(stale, 409)['code'], 'view_changed')
        self.assertEqual(self.listing(), [winner])
        self.assertEqual(winner['id'], row['id'])
        self.assertIn((winner['name'], winner['query'], winner['columns']),
                      [('Renamed', QUERY, COLUMNS), ('Office', {}, ['proxy'])])

    def test_unicode_name_collisions_do_not_overwrite_existing_views(self):
        first = self.post(create('Straße'))
        second = self.post(create('Я' * 80))
        for body in (create(' STRASSE '), edit(second, 'rename', name='strasse'),
                     edit(second, 'duplicate', name=' STRAẞE '), create('я' * 80)):
            self.refused(body, 409, 'name_conflict')
        self.assertEqual(self.listing(), [first, second])

    def test_unavailable_records_never_disclose_their_contents_and_allow_only_delete(self):
        visible = dict(id='ok', name='Visible', query={}, columns=['proxy'])
        unsafe = [dict(id=f'old-{i}', name='PRIVATE-hidden', query=query, columns=['proxy'])
                  for i, query in enumerate((dict(q=SECRET), dict(tag=SECRET), dict(note_q='PRIVATE-note'),
                                             dict(view='PRIVATE-invalid')))]
        unsafe.append(dict(id='other', name=SECRET, query={}, columns=['age']))
        self.store.write(dict(views=[visible, *unsafe]))
        first, *blocked = self.listing()
        self.assertEqual(first['name'], visible['name'])
        self.assertEqual([v['id'] for v in blocked], [v['id'] for v in unsafe])
        for row in blocked:
            self.assertIs(row['unavailable'], True)
            self.refused(edit(row, 'rename', name='Rename'), code='unsafe_view')
            self.refused(edit(row, 'duplicate', name='Copy'), code='unsafe_view')
            self.refused(edit(row, 'update', query={}, columns=['proxy']), code='unsafe_view')
            self.assertEqual(self.post(edit(row, 'delete')), row['id'])
        self.assertEqual(self.listing(), [first])
        self.assertEqual(self.store.read(), dict(views=[visible]))

    def test_reject_invalid_fields_and_credentials_without_writes_or_echoes(self):
        good = self.post(create('Valid'))
        for name in ('', '   ', 'x' * 81, 'PRIVATE-\nname', 'PRIVATE-\x00name', SECRET, 42):
            for body in (create(name), edit(good, 'rename', name=name), edit(good, 'duplicate', name=name)):
                self.refused(body)
        for query in ([], dict(view='bad'), dict(mark='bad'), dict(q=SECRET), dict(tag=SECRET),
                      dict(note_q='PRIVATE-note'), dict(note_q=''), dict(offset=50), dict(country=['DE']),
                      dict(min_success=False), dict(max_latency=-1), dict(extra='PRIVATE-unknown')):
            self.refused(dict(create('New'), query=query))
            self.refused(edit(good, 'update', query=query, columns=COLUMNS))
        for columns in (None, [], 'proxy', ['proxy', 'proxy'], ['unknown'], [['proxy']]):
            self.refused(dict(create('New'), columns=columns))
            self.refused(edit(good, 'update', query={}, columns=columns))
        for body in ([], {}, dict(op='replace'), dict(create('New'), id='legacy-1'),
                     dict(op='delete', id=good['id']), dict(edit(good, 'delete'), revision=''),
                     edit(good, 'update', name='Override', query={}, columns=COLUMNS),
                     edit(good, 'rename', name='New', extra='PRIVATE-extra'), edit(good, 'delete', name='New')):
            self.refused(body)
        self.assertEqual(self.listing(), [good])

    def test_ambiguous_ids_or_corrupt_file_never_allow_partial_edits(self):
        safe = dict(id='legacy-1', name='Valid', query={}, columns=['proxy'])
        invalid = [b'{PRIVATE-broken', b'null', b'{"views":{}}']
        for identifier in ('legacy-1', '', 1, '../PRIVATE-invalid', SECRET):
            invalid.append(json.dumps(dict(views=[safe, dict(safe, id=identifier)])).encode())
        for data in invalid:
            self.store.path.write_bytes(data)
            before = self.snapshot()
            self.check(self.client.get(MANAGE), 400)
            self.refused(create('New'))
            self.assertEqual(self.snapshot(), before)

    def test_session_and_same_origin_required(self):
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.check(self.client.get(MANAGE, headers=headers), 403)
            self.check(self.client.post(MANAGE, json=create('New'), headers=headers), 403)
        self.assertIsNone(self.snapshot())
