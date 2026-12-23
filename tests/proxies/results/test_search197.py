"""The first private queue keeps the same ordered prefix and scan accounting."""
import gzip
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_search_advance185 as fixture
from tests.support.workbench_support import add_candidates


class FirstQueue(unittest.TestCase):
    setUp = fixture.AdvanceSearch.setUp
    client = fixture.AdvanceSearch.client
    cli = fixture.AdvanceSearch.cli
    first = fixture.AdvanceSearch.first
    resume = fixture.AdvanceSearch.resume

    def populate(self, country):
        rows = [f'http://127.0.0.1:{port}' for port in range(11000, 16000)]
        self.conn.execute('BEGIN')
        add_candidates(self.conn, reversed(rows), collection_id=self.group, origin='manual')
        self.conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                              ((a, country) for a in rows))
        self.conn.commit()
        return rows

    def test_short_prefix_avoids_sorting_tail_and_respects_access_revocation(self):
        rows = self.populate('NL')
        db.ensure_observation_lookup(self.conn)
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (db.endpoint_id(rows[0]),))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(rows[1]),))
        self.conn.commit()
        steps = []
        self.conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
        try:
            dense = quick_find._selection(self.conn, self.group, 'all', ('NL',), None, owned_only=True, max_items=2)
        finally:
            self.conn.set_progress_handler(None, 0)
        self.assertLess(len(steps), 100)
        with patch.object(proxytool, 'CANDIDATE_PAGE', 10000):
            sparse = quick_find._selection(self.conn, self.group, 'all', ('NL',), None, owned_only=True, max_items=2)
        self.assertEqual(dense, sparse)
        self.assertEqual(list(dense[2]), rows[2:4])
        self.assertEqual(dense[0], len(self.addresses) + 2)
        plan = self.first('--country', 'NL', '--plan-only', expected=0)
        self.assertEqual((plan['eligible'], plan['requests']), (2, 0))
        self.conn.execute("UPDATE accesses SET endpoint_id=? WHERE id='x'", (db.endpoint_id(rows[2]),))
        self.conn.commit()
        self.assertEqual(self.resume(2)['error'], 'plan_membership_or_access_changed')
        self.assertFalse(self.checked)

    def test_rare_country_counts_exclusions_and_validates_late_candidates(self):
        rows = self.populate('DE')
        self.conn.executemany('UPDATE candidate_meta SET country=? WHERE proxy=?',
                              zip(('NL', ' nl ', 'NL', 'NL'), rows[-4:]))
        changed = 'http://127.0.0.1:10999'
        self.conn.execute('UPDATE endpoints SET canonical=? WHERE id=?', (changed, db.endpoint_id(rows[-4])))
        self.conn.execute('UPDATE candidate_meta SET proxy=? WHERE proxy=?', (changed, rows[-4]))
        self.conn.commit()
        with patch.object(quick_find, '_valid_member', wraps=quick_find._valid_member) as valid:
            plan = self.first('--country', 'NL', '--plan-only', expected=0)
        # Three possible addresses, then a second check of the two frozen rows.
        self.assertEqual(valid.call_count, 5)
        checkpoint = self.work.jobs().checkpoint(plan['job_id'], 'collection')['state']
        self.assertEqual(checkpoint['collection_size'], len(rows) + len(self.addresses) - 1)
        queued = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid',
                                   (plan['job_id'],))
        self.assertEqual([r[0] for r in queued], [db.endpoint_id(a) for a in rows[-3:-1]])

    def test_geoip_fallback_and_protocol_alias_without_a_cap(self):
        addresses = [f'socks5h://127.0.0.1:{port}' for port in range(20000, 20004)]
        add_candidates(self.conn, addresses, collection_id=self.group, origin='import')
        self.conn.executemany('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)',
                              zip(addresses, ('DE', '', None, 'ZZ')))
        self.conn.commit()
        path = geoip.default_path(self.work.data)
        path.parent.mkdir(exist_ok=True)
        with gzip.open(path, 'wt') as stream:
            stream.write('127.0.0.1,127.0.0.1,NL\n')
        plan = self.cli(0, '--plan', self.plan, '--collection', self.group, '--profile', 'personal',
                        '--country', 'NL', '--protocol', 'socks5', '--want', '1', '--plan-only')
        queued = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid',
                                   (plan['job_id'],))
        self.assertEqual([r[0] for r in queued], [db.endpoint_id(a) for a in addresses[1:3]])
        self.assertFalse(self.checked)

    def test_direct_find_obeys_denylist_and_single_request_limit(self):
        rows = self.populate('NL')
        self.good.update(rows[:3])
        (self.work.data / 'denylist.txt').write_text(rows[0] + '\n', encoding='utf-8')
        result = self.cli(1, '--collection', self.group, '--profile', 'personal', '--country', 'NL',
                          '--want', '2', '--max-items', '3', '--max-requests', '1')
        # Scheduling can choose either permitted member of the frozen prefix.
        self.assertEqual(len(self.checked), 1)
        self.assertIn(self.checked[0], rows[1:3])
        self.assertEqual([item['proxy'] for item in result['items']], self.checked)
        queued = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid',
                                   (result['job_id'],))
        self.assertEqual([r[0] for r in queued], [db.endpoint_id(a) for a in rows[:3]])
        self.assertEqual((result['requests'], result['missing']), (1, 1))
