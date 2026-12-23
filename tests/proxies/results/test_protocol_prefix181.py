"""Fast selection of an owned protocol must preserve full checkpoint positions."""
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.web.api import test_local_find167 as api
from tests.proxies.jobs import test_quick_pause164 as paused
from tests.support.workbench_support import add_candidates


def populate(conn, group):
    # SOCKS5 and SOCKS5H share a CLI choice. HTTP and HTTPS do not.
    rows = [f'http://192.0.2.3:{n}' for n in range(10000, 10000 + proxytool.CANDIDATE_PAGE + 16)]
    ends = ['https://192.0.2.4:443', 'socks5://192.0.2.7:1080', 'socks5h://192.0.2.5:1080']
    with conn:
        conn.execute('BEGIN')
        add_candidates(conn, rows + ends, collection_id=group, origin='import')
        # Exclude two earlier addresses and an unrelated duplicate membership.
        conn.execute("UPDATE membership SET origin='public' WHERE collection_id=? AND endpoint_id=?",
                     (group, db.endpoint_id(rows[0])))
        conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('old',?,'none',2)",
                     (db.endpoint_id(rows[1]),))
        conn.execute("INSERT INTO membership(collection_id,endpoint_id,added_at,origin) VALUES (?,?,1,'manual')",
                     (db.PUBLIC_COLLECTION_ID, db.endpoint_id(rows[2])))
    return rows, ends


class DirectSearch(unittest.TestCase):
    setUp = api.LocalFindPlanTests.setUp
    post = api.LocalFindPlanTests.post

    def test_api_commits_in_order_after_eligible_prefix_and_reuses_submission(self):
        group = self.body['collection_id']
        rows, ends = populate(self.conn, group)
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')", ((u,) for u in ends))
        self.conn.commit()
        touched = []
        check = quick_find._eligible_member

        def record(endpoint, address, *args):
            touched.append(address)
            return check(endpoint, address, *args)

        with patch.object(quick_find, '_eligible_member', record):
            job = self.post('run', 202, request_id='original')['job_id']
            self.assertEqual(self.post('run', 202, request_id='original')['job_id'], job)
        order = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid', (job,))
        expected = [ends[1], *self.addresses[2:4]]
        self.assertEqual([x for x, in order], [db.endpoint_id(u) for u in expected])
        self.assertEqual(touched, expected)
        # One original HTTP entry, all eligible additions, one HTTPS entry,
        # one SOCKS5 and the first three SOCKS5H (including the DE address).
        state = self.work.jobs().checkpoint(job, 'collection')['state']
        self.assertEqual(state['collection_size'], len(rows) - 2 + 1 + 1 + 1 + 3)
        self.assertEqual(state['collection_before'], state['collection_size'])
        self.assertFalse(state['sources_total'])

    def test_agrees_with_scan_for_all_schemes_aliases_empty_and_invalid_metadata(self):
        group = self.body['collection_id']
        _, ends = populate(self.conn, group)
        self.conn.execute("UPDATE endpoints SET canonical='socks5://other.invalid:1234' WHERE canonical=?", (ends[1],))
        self.conn.commit()
        self.conn.execute('BEGIN')
        for protocol in proxytool.PROTOCOLS:
            for limit in (None, 1, 150):
                for owned in (True, False):
                    with self.subTest(protocol=protocol, limit=limit, owned=owned):
                        args = (self.conn, group, protocol, (), None)
                        expected = {}
                        for fast in (True, False):
                            with patch.object(proxytool, '_prefer_protocol_index', return_value=fast):
                                count, items, selected = quick_find._selection(
                                    *args, owned_only=owned, max_items=limit)
                                expected[fast] = count, items, list(selected.items())
                        self.assertEqual(expected[True], expected[False])
        self.conn.rollback()

    def test_rare_country_prefix_preserves_counters_aliases_and_current_access(self):
        group = self.body['collection_id']
        rows, ends = populate(self.conn, group)
        self.conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                              [(u, 'JP' if i in (0, 1, 2000, 4000) else 'GB') for i, u in enumerate(rows)])
        self.conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                              [(ends[0], ' jp '), (ends[1], 'JP'), (ends[2], 'jp')])
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        self.conn.execute('BEGIN')
        queries = []
        self.conn.set_trace_callback(queries.append)
        try:
            for protocol in ('all', 'https', 'socks5', 'socks4'):
                for limit in (1, 3, 10, None):
                    args = self.conn, group, protocol, ('JP', 'AU'), None
                    with self.subTest(protocol=protocol, limit=limit):
                        chosen = quick_find._selection(*args, owned_only=True, max_items=limit)
                        with patch.object(proxytool, '_prefer_protocol_index', return_value=False):
                            full = quick_find._selection(*args, owned_only=True, max_items=limit)
                        self.assertEqual(full, chosen)
        finally:
            self.conn.set_trace_callback(None)
        self.assertTrue(any('candidate_country_lookup' in sql and 'JOIN membership' in sql for sql in queries))
        before, _, selected = quick_find._selection(self.conn, group, 'all', ['JP'], None, owned_only=True, max_items=1)
        self.assertEqual((before, list(selected)), (2000, [rows[2000]]))
        self.conn.rollback()

    def test_a_geoip_fallback_can_supply_the_country_without_metadata(self):
        group = self.body['collection_id']
        _, ends = populate(self.conn, group)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()
        self.conn.execute('BEGIN')

        class Geo:
            def country_of(self, address):
                return 'SE' if address == ends[2] else None

        with patch.object(quick_find, '_rare_country_range', side_effect=AssertionError):
            _, _, chosen = quick_find._selection(self.conn, group, 'socks5', ['SE'], Geo(), owned_only=True)
        self.assertEqual(chosen, {ends[2]: 'SE'})
        self.conn.rollback()

    def test_no_metadata_table_rows_and_legacy_access_index(self):
        group = self.body['collection_id']
        rows, _ = populate(self.conn, group)
        self.conn.execute('DELETE FROM candidate_meta')
        self.conn.execute('DROP INDEX IF EXISTS accesses_by_endpoint')
        self.conn.commit()
        self.conn.execute('BEGIN')
        size, items, selected = quick_find._selection(
            self.conn, group, 'https', ('NL',), None, owned_only=True, max_items=2)
        self.assertEqual((size, items, selected), (len(rows) - 2 + 513 + 3, [], {}))
        self.conn.rollback()


class ProtectedCLI(unittest.TestCase):
    setUp = paused.ProtectedPlan.setUp
    client = paused.ProtectedPlan.client
    cli = paused.ProtectedPlan.cli
    start = paused.ProtectedPlan.start

    def test_cli_plan_only_keeps_both_socks5_schemes_and_never_opens_a_connection(self):
        rows, ends = populate(self.conn, self.group)
        self.base[self.base.index('--want') + 1] = '2'
        self.start('--protocol', 'socks5', '--max-items', '2', '--plan-only', expected=0)
        self.assertFalse(self.calls)
        items = self.conn.execute('SELECT job_id,endpoint_id FROM job_item ORDER BY rowid')
        (job, first), (_, second) = items
        self.assertEqual((first, second), tuple(map(db.endpoint_id, ends[1:])))
        saved = self.store.checkpoint(job, 'collection')['state']
        self.assertEqual(saved['collection_size'], len(rows) - 2 + len(self.proxies) + 3)
