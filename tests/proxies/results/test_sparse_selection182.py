"""Private queue order, checkpoints and plan identity in a shared address catalogue."""
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_local_find167 as api
from tests.proxies.checks import test_search_advance185 as cli
from tests.support.workbench_support import add_candidates


class SparseQueue(unittest.TestCase):
    setUp = api.LocalFindPlanTests.setUp
    post = api.LocalFindPlanTests.post
    cli = cli.AdvanceSearch.cli

    def populate(self, count):
        group = self.body['collection_id']
        others = db.create_collection(self.conn, 'Other')
        rows = [f'socks5://192.0.2.2:{10000+i}' for i in range(count)]
        with self.conn:
            self.conn.execute('BEGIN')
            add_candidates(self.conn, rows, collection_id=others, origin='import')
            # For a three-item queue the prefix ends at offset 95. Two
            # earlier addresses in this group are no longer permitted.
            for index in (0, 1, 95, 96):
                db.add_member(self.conn, group, db.endpoint_id(rows[index]),
                              origin='public' if index == 0 else 'manual')
            self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('old',?,'none',2)",
                              (db.endpoint_id(rows[1]),))
            self.conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                                  ((rows[i], ' nl ' if i == 95 else 'NL') for i in (0, 1, 95, 96)))
            db.ensure_observation_lookup(self.conn)
        return rows

    def test_api_crosses_the_index_edge_without_walking_the_other_collection(self):
        rows = self.populate(15000)
        expected = [rows[95], rows[96], self.addresses[2]]
        with patch.object(quick_find, '_eligible_member', wraps=quick_find._eligible_member) as checked:
            receipt = self.post('run', 202, request_id='direct')
        self.assertEqual([call.args[1] for call in checked.call_args_list], expected)
        job = receipt['job_id']
        self.assertEqual(self.post('run', 202, request_id='direct')['job_id'], job)
        order = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid', (job,))
        self.assertEqual([x for x, in order], list(map(db.endpoint_id, expected)))
        # Count one HTTP and one DE entry as well as the three selected rows.
        state = self.work.jobs().checkpoint(job, 'collection')['state']
        self.assertEqual((state['collection_size'], state['collection_before'], state['requests']), (5, 5, 0))

        steps = []
        self.conn.execute('BEGIN')
        self.conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
        try:
            size, _, selected = quick_find._selection(self.conn, self.body['collection_id'], 'socks5',
                                                     ['NL'], None, owned_only=True, max_items=3)
        finally:
            self.conn.set_progress_handler(None, 0)
            self.conn.rollback()
        self.assertEqual((size, list(selected)), (5, expected))
        # A second upper bound can make SQLite walk all 15,000 addresses.
        self.assertLess(len(steps), 65)

    def test_plan_only_matches_full_scan_digest_and_legacy_country_access_rules(self):
        rows = self.populate(1500)
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy IN (?,?)", (rows[0], rows[1]))
        self.conn.execute("UPDATE candidate_meta SET country=' de ' WHERE proxy=?", (rows[95],))
        self.conn.commit()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        pointers = []
        for indexed in (True, False):
            if not indexed:
                self.conn.execute('DROP INDEX candidate_country_lookup')
                self.conn.execute('DROP INDEX accesses_by_endpoint')
                self.conn.commit()
            plan = folder / f'{indexed}.plan'
            with patch.object(quick_find, '_rare_country_range', wraps=quick_find._rare_country_range) as rare:
                result = self.cli(0, '--plan-only', '--plan', str(plan), '--collection', self.body['collection_id'],
                                  '--profile', 'local', '--want', '2', '--max-items', '10', '--protocol', 'socks5',
                                  '--country', 'DE', '--max-requests', '12')
            self.assertEqual(rare.called, indexed)
            self.assertEqual((result['eligible'], result['requests'], result['bytes']), (2, 0, 0))
            job = result['job_id']
            state = self.work.jobs().checkpoint(job, 'collection')['state']
            self.assertEqual(state['collection_size'], len(self.addresses) + 2)
            saved = json.loads(plan.read_bytes())
            self.assertEqual(saved.pop('job'), job)
            pointers.append(saved)
            inspected = self.cli(0, '--inspect-plan', str(plan))
            self.assertEqual((inspected['pending'], inspected['budget_remaining']['requests']), (2, 12))
        self.assertEqual(*pointers)

    def test_geoip_aliases_and_small_bind_limit_match_the_ordinary_membership_walk(self):
        rows = self.populate(1500)
        self.conn.execute('DELETE FROM candidate_meta WHERE proxy=?', (rows[96],))
        self.conn.execute("UPDATE candidate_meta SET country='' WHERE proxy=?", (self.addresses[2],))
        self.conn.execute("UPDATE endpoints SET canonical='socks5://bad.invalid:80' WHERE canonical=?", (rows[95],))
        self.conn.commit()

        class Geo:
            def country_of(self, address):
                return 'CH'

        def select(protocol, countries, geo, cap):
            size, items, chosen = quick_find._selection(self.conn, self.body['collection_id'], protocol,
                                                       countries, geo, owned_only=True, max_items=cap)
            return size, items, list(chosen.items())

        for protocol in proxytool.PROTOCOLS:
            for countries, geo in ((['CH'], Geo()), (['NL', 'CH'], None), ([], None)):
                for cap in (1, 3, 100):
                    with self.subTest(protocol=protocol, countries=countries, cap=cap):
                        args = protocol, countries, geo, cap
                        expected = select(*args)  # No transaction, so no multi-query shortcuts.
                        self.conn.execute('BEGIN')
                        with patch.object(quick_find, '_rare_country_range', side_effect=AssertionError):
                            for limit in (3, 4):
                                self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, limit)
                                self.assertEqual(select(*args), expected)
                        self.conn.rollback()
