"""Re-publication is a new API view even when its measured data is unchanged."""
from collections import UserDict
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import weakref

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000


class Reissue(unittest.TestCase):
    def setUp(self):
        access = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, access, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reader = api.Exports(self.home)
        self.now = NOW
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))

    def publish(self, *, collection='public-base', **changes):
        rows = [dict(ws.measurement(f'http://item-{i}.invalid:8080', now=NOW, age=10,
                                    valid_for=20+i, country='DE'),
                     source_keys=['alpha'], provider={'name': 'demo'}, **changes) for i in range(10)]
        item = exportsvc.write_snapshot(
            self.home, rows, scope=exportsvc.ExportScope(core.Scope(collection, ws.profile_id(), 1)),
            now=self.now, options=exportsvc.ExportOptions(readonly=False),
            client=exportsvc.resolve_client_target(environ={}))
        exportsvc.publish(item, self.home, confirm=True)
        return item

    def test_exact_bytes_new_metadata_and_no_old_indexes(self):
        first = self.publish()
        before = self.reader._view()
        old_id = self.reader.revision
        before.by_country(before.fresh, ['DE'])
        old = weakref.ref(before)
        self.now += 3
        again = self.publish()
        self.assertNotEqual(first.generation, again.generation)
        self.assertEqual(first.manifest['ranked.json'], again.manifest['ranked.json'])
        with patch.object(exportsvc, '_read_ranked', side_effect=AssertionError('second decode')):
            current = self.reader._view()
            public, status = self.reader.load()
        self.assertEqual(status['generation'], again.generation)
        self.assertEqual(status['published_at'], self.now)
        self.assertEqual(before.status['generation'], first.generation)
        self.assertEqual(self.reader.revision, old_id + 1)
        self.assertIsNone(current._countries)
        self.assertIsNot(before._by_name, current._by_name)
        self.assertEqual(before.stability_candidates, current.stability_candidates)
        del before
        self.assertIsNone(old())
        expected = api.Exports(self.home).load()
        self.assertEqual((public, status), expected)
        public[0]['provider']['name'] = 'edited'
        public[0]['source_keys'].clear()
        self.assertEqual(self.reader.load(), expected)
        self.now = NOW + 10  # The first measurement was taken ten seconds before publication.
        self.assertEqual(self.reader.load(), api.Exports(self.home).load())
        self.assertEqual(len(self.reader.load()[0]), 9)

    def test_tampering_with_same_length_data_or_another_member_is_refused(self):
        for name in ('ranked.json', 'proxies.txt'):
            with self.subTest(name=name):
                self.publish()
                self.assertEqual(len(self.reader.load()[0]), 10)
                current = self.publish()
                path = current.directory / name
                data = path.read_bytes()
                self.assertIn(b'item-0', data)
                path.write_bytes(data.replace(b'item-0', b'swap-0'))
                self.assertEqual(self.reader.load()[0], [])
                self.assertEqual(self.reader.reader_state, 'broken')
                self.assertIsNone(self.reader._verified_ranking)

    def test_rebuild_on_clock_jump_or_different_stability_scope(self):
        self.publish()
        self.reader.load()
        for when, collection in [(NOW-5, 'public-base'), (NOW+22, 'public-base'),
                                 (NOW+23, 'another-private-collection')]:
            self.now = when
            before = self.reader._verified_ranking
            item = self.publish(collection=collection)
            self.assertEqual(before, item.manifest['ranked.json']['sha256'])
            with patch.object(exportsvc, '_read_ranked', wraps=exportsvc._read_ranked) as load:
                got = self.reader.load()
                load.assert_called_once()
            independent = api.Exports(self.home)
            self.assertEqual(got, independent.load())
            self.assertEqual(self.reader._view().stability_candidates, independent._view().stability_candidates)

    def test_explicit_row_generation_is_never_transferred(self):
        self.publish(generation='previous')
        self.reader.load()
        self.assertIsNone(self.reader._verified_ranking)
        self.publish(generation='previous')
        with patch.object(exportsvc, '_read_ranked', wraps=exportsvc._read_ranked) as load:
            self.reader.load()
            load.assert_called_once()
        self.assertEqual(self.reader._view().stability_candidates, bytes(10))

    def test_pointer_alone_never_confirms_identical_rows(self):
        self.publish()
        self.reader.load()
        item = self.publish()
        path = item.directory / 'status.json'
        status = json.loads(path.read_bytes())
        status['manifest']['ranked.json']['sha256'] = '0'*64
        path.write_text(json.dumps(status))
        self.assertEqual(self.reader.load()[0], [])
        self.assertEqual(self.reader.reader_state, 'broken')

    def test_clock_contract_handles_non_dict_rows_and_invalid_numbers(self):
        policy = core.Policy()
        for stamp in (NOW, float(NOW), None, True, 0, float('inf'), -1, 10**400):
            row = dict(checked_at=stamp, valid_until=float(NOW + 100))
            self.assertEqual(core.time_state_of(row, NOW, policy), core.time_state_of(UserDict(row), NOW, policy))
        self.assertEqual(core.time_state_of(None, NOW, policy)['state'], core.TIME_UNKNOWN)
