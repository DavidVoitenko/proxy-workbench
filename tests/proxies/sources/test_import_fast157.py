"""Small merges should do work proportional to the input, even on commit."""
import sqlite3
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.sources import importer as imp
from tests.proxies.sources.test_importer_fixtures import Schema, members, source


def address(i):
    return f'192.0.2.1:{10000 + i}'


class MergePreviewTests(unittest.TestCase):
    def setUp(self):
        schema = Schema()
        self.addCleanup(schema.close)
        self.conn = schema.conn
        self.group = imp.create_collection(self.conn, 'Local')
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 12)

    def plan(self, text, **kwargs):
        return imp.preview(self.conn, source(text), collection_id=self.group,
                           policy=imp.EndpointPolicy(public_only=False), **kwargs)

    def seed(self, size):
        imp.commit(self.conn, self.plan('\n'.join(map(address, range(size)))))

    def test_merge_bounds_both_reads_and_preserves_input_order(self):
        self.seed(5000)
        changes = self.conn.total_changes
        ticks = []
        # Count VM work rather than elapsed time. Even one scan of all
        # memberships exceeds this allowance, including a SELECT count(*).
        self.conn.set_progress_handler(lambda: ticks.append(1), 100)
        try:
            plan = self.plan('\n'.join(['# header', '', address(4999), address(6001),
                                        address(0), address(4999), address(5000), address(6001)]))
            self.assertEqual(self.conn.total_changes, changes)
            self.assertFalse(self.conn.in_transaction)
            report = imp.commit(self.conn, plan)
        finally:
            self.conn.set_progress_handler(None, 0)
        self.assertLess(len(ticks), 50)
        self.assertEqual(report.counts, dict(
            total=6, valid=2, duplicates=4, duplicate_in_source=2, already_member=2,
            rejected=0, skipped=2, added=2, unchanged=2, removed=0))
        self.assertEqual(report.added, tuple('http://' + address(i) for i in [6001, 5000]))
        self.assertEqual(plan.unchanged, tuple('http://' + address(i) for i in [0, 4999]))
        self.assertEqual([r.duplicate_of for r in plan.rows], [None, None, None, 3, None, 4])
        self.assertEqual([r.line for r in plan.keep], [3, 4, 5, 7])

    def test_large_merge_and_replace_with_few_sql_variables(self):
        self.seed(9000)
        # One more member than candidates forces a lookup beyond the
        # first membership chunk. Include an address in another group.
        other = imp.create_collection(self.conn, 'Other')
        outside = 'http://' + address(9000)
        db.add_member(self.conn, other, db.upsert_endpoint(self.conn, outside))
        self.conn.commit()
        plan = self.plan('host,port\n' + '\n'.join(address(i).replace(':', ',') for i in range(2, 9001)))
        self.assertEqual(plan.counts['already_member'], 8998)
        self.assertEqual(imp.commit(self.conn, plan).added, (outside,))
        replace = self.plan(address(0) + '\n' + address(9000), mode='replace')
        self.assertEqual(replace.removed, tuple('http://' + address(i) for i in range(1, 9000)))
        self.assertEqual(imp.commit(self.conn, replace).removed, replace.removed)
        self.assertEqual(members(self.conn, self.group), ['http://' + address(0), outside])
        self.assertEqual(members(self.conn, other), [outside])

    def test_commit_rechecks_membership_after_manual_edits(self):
        self.seed(2)
        plan = self.plan(address(0) + '\n' + address(2))
        db.remove_member(self.conn, self.group, plan.rows[0].endpoint_id)
        self.conn.commit()
        with self.assertRaises(imp.ImportRevisionConflict):
            imp.commit(self.conn, plan)
        db.add_member(self.conn, self.group, plan.rows[0].endpoint_id)
        db.add_member(self.conn, self.group, db.upsert_endpoint(self.conn, plan.rows[1].canonical))
        self.conn.commit()
        with self.assertRaises(imp.ImportRevisionConflict):
            imp.commit(self.conn, plan)
        db.remove_member(self.conn, self.group, plan.rows[1].endpoint_id)
        db.remove_member(self.conn, self.group, db.endpoint_id('http://' + address(1)))
        self.conn.commit()
        # A manual edit unrelated to this merge still doesn't invalidate it.
        self.assertEqual(imp.commit(self.conn, plan).added, ('http://' + address(2),))

    def test_archival_invalidates_merge_even_when_no_addresses_match(self):
        plan = self.plan(address(1))
        self.conn.execute('UPDATE collections SET archived_at = 1 WHERE id = ?', (self.group,))
        self.conn.commit()
        with self.assertRaises(imp.ImportRevisionConflict):
            imp.commit(self.conn, plan)
        self.assertEqual(members(self.conn, self.group), [])

    def test_corrected_csv_addresses_and_redaction(self):
        self.seed(1)
        plan = self.plan('host,port,scheme\ninvalid,,\n192.0.2.1,10000,http\n'
                         'alice:canary@192.0.2.1,8000,http\n'
                         '192.0.2.1,8001:canary,http\n'
                         'host.invalid,8080,SOCKS5\n',
                         corrections=[dict(line=2, replacement=address(0))])
        self.assertEqual(plan.rows[0].reason, imp.ROW_ALREADY_MEMBER)
        self.assertEqual(plan.rows[1].duplicate_of, 2)
        self.assertEqual(plan.rows[1].sample, '192.0.2.1 10000 ***')
        self.assertEqual(plan.rows[2].reason, imp.ROW_CREDENTIALS)
        self.assertEqual(plan.rows[3].state, imp.REJECTED)
        self.assertEqual(plan.added, ('socks5://host.invalid:8080',))
        self.assertNotIn('canary', str(plan.to_dict()))
        self.assertNotIn('canary', imp.commit(self.conn, plan, allow_partial=True).to_json())
