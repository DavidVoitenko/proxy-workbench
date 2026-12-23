"""Private search and preview share ownership checks on old and indexed workspaces."""
import hashlib
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import plan as private_find_plan
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.support.workbench_support import add_candidate


class SelectionTests(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(proxytool.Workbench(home))
        self.conn = self.workbench.conn
        self.group = db.create_collection(self.conn, 'Local', kind='private')
        self.rows = [f'http://192.0.2.1:{port}' for port in range(8441, 8448)]
        self.conn.execute('BEGIN')
        ids = [add_candidate(self.conn, address, collection_id=self.group, origin=origin)
               for address, origin in zip(self.rows, ['manual', 'import', 'public'] + ['manual'] * 4)]
        self.other = add_candidate(self.conn, 'http://192.0.2.2:8212')
        self.conn.executemany('INSERT INTO accesses(id,endpoint_id,mode,secret_ref,access_revision) '
                              'VALUES (?,?,?,?,?)', [
            ('plain', ids[0], 'none', None, 1),
            ('rotated', ids[3], 'none', None, 2),
            ('ref', ids[4], 'none', 'test-reference', 1),
            ('protected', ids[5], 'basic', None, 1),
            ('also-plain', ids[5], 'none', None, 1),
        ])
        self.conn.commit()

    def select(self):
        args = SimpleNamespace(collection=self.group, protocol='all', countries=())
        digest = hashlib.sha256()
        total, skipped, _, preview = private_find_plan._members(
            self.workbench, args, 2, None, digest, time.monotonic() + 10)
        self.assertEqual(total, 7)
        self.assertEqual((skipped['origin'], skipped['restricted_access'], skipped['max_items']), (1, 3, 1))
        _, _, selected = quick_find._selection(self.conn, self.group, 'all', (), None,
                                              owned_only=True, max_items=2)
        self.assertEqual(list(preview), self.rows[:2])
        self.assertEqual(selected, preview)
        _, _, all_rows = quick_find._selection(self.conn, self.group, 'all', (), None, owned_only=True)
        self.assertEqual(list(all_rows), self.rows[:2] + self.rows[-1:])
        return digest.digest()

    def test_preview_binding_and_eligibility_do_not_depend_on_the_index(self):
        self.conn.execute('DROP INDEX IF EXISTS accesses_by_endpoint')
        before = self.select()
        db.ensure_observation_lookup(self.conn)
        self.assertEqual(before, self.select())

    def test_unrelated_access_history_does_not_add_a_catalog_scan(self):
        db.ensure_observation_lookup(self.conn)
        before = self.select()
        self.conn.execute('BEGIN')
        self.conn.executemany("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'basic',1)",
                              ((f'other-{i}', self.other) for i in range(6000)))
        self.conn.commit()
        self.conn.execute('PRAGMA query_only=ON')
        steps = []
        self.conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
        try:
            self.assertEqual(before, self.select())
        finally:
            self.conn.set_progress_handler(None, 0)
            self.conn.execute('PRAGMA query_only=OFF')
        self.assertLess(len(steps), 10)
