"""Verify bulk import work and compare it with the observable per-row path."""
from dataclasses import replace
import sqlite3
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.sources import importer
from tests.proxies.sources.test_importer_fixtures import Schema, members, source


NOW = 1_800_000_000
POLICY = importer.EndpointPolicy(public_only=False)


def addresses(count):
    return [f'192.0.2.{1 + i % 240}:{10000 + i // 240}' for i in range(count)]


class BulkImportTests(unittest.TestCase):
    def setUp(self):
        schema = Schema()
        self.addCleanup(schema.close)
        self.conn = schema.conn
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        self.group = importer.create_collection(self.conn, 'Local')

    def preview(self, lines, **options):
        return importer.preview(self.conn, source('\n'.join(lines)), collection_id=self.group,
                                policy=POLICY, now=NOW, **options)

    def test_large_import_batches_memberships_and_replay_changes_nothing(self):
        lines = addresses(12000)
        first = self.preview(lines)
        statements = []

        def trace(sql):
            if sql.startswith('INSERT OR IGNORE INTO membership'):
                statements.append(1)

        self.conn.set_trace_callback(trace)
        try:
            report = importer.commit(self.conn, first, now=NOW)
        finally:
            self.conn.set_trace_callback(None)
        self.assertLess(len(statements), 10)
        self.assertEqual(report.added, tuple('http://' + line for line in lines))
        repeat = self.preview(lines)
        self.assertFalse(repeat.added)
        self.assertEqual(repeat.unchanged, tuple(sorted(report.added)))
        self.assertEqual(repeat.counts['already_member'], len(lines))
        before = self.conn.total_changes
        again = importer.commit(self.conn, repeat, now=NOW + 1)
        self.assertEqual(again, replace(report, replayed=True))
        self.assertEqual(self.conn.total_changes, before)

    def test_bulk_replace_matches_per_row_metadata_diff_and_order(self):
        other = importer.create_collection(self.conn, 'Other')
        first = addresses(4)
        for line in first:
            key = db.upsert_endpoint(self.conn, 'http://' + line, country='DE', country_at=5,
                                     country_source='manual', first_seen_at=1, last_seen_at=5, provider='existing')
            db.add_member(self.conn, other, key, now=1)
        for line in first[:2]:
            db.add_member(self.conn, self.group, db.endpoint_id('http://' + line), now=2)
        lines = ['host,port,country', '192.0.2.1,10000,FR', '192.0.2.3,10000,FR',
                 '192.0.2.4,10000,', '192.0.2.3,10000,NL', 'service.invalid,8080,NL']
        plan = self.preview(lines, mode='replace', fmt='csv')
        self.assertEqual(plan.removed, ('http://' + first[1],))
        self.assertEqual(plan.unchanged, ('http://' + first[0],))
        self.assertEqual(plan.counts['duplicate_in_source'], 1)
        self.assertEqual(plan.rows[3].duplicate_of, plan.rows[1].line)

        def snapshot(conn):
            return [[tuple(r) for r in conn.execute(f'SELECT * FROM {table} ORDER BY 1,2')]
                    for table in ('endpoints', 'membership')]

        reference = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(reference.close)
        self.conn.backup(reference)
        reference.execute('PRAGMA foreign_keys=ON')
        progress = []
        cancel_calls = []
        report = importer.commit(reference, plan, now=NOW, should_cancel=lambda: cancel_calls.append(1),
                                 on_progress=lambda *event: progress.append(event))
        self.assertEqual(progress, [('endpoints', i, 4) for i in (1, 2, 3)] + [('replace', 4, 4)] +
                         [('membership', i, 4) for i in (1, 2, 3)])
        self.assertEqual(len(cancel_calls), 6)
        bulk = importer.commit(self.conn, plan, now=NOW)
        self.assertEqual(bulk, replace(report, duration_s=bulk.duration_s))
        self.assertEqual(snapshot(self.conn), snapshot(reference))
        self.assertEqual(members(self.conn, other), ['http://' + line for line in first])
        metadata = self.conn.execute('SELECT country, country_at, country_source, first_seen_at, last_seen_at, '
                                     'provider FROM endpoints WHERE canonical=?', ('http://' + first[2],)).fetchone()
        self.assertEqual(tuple(metadata), ('FR', NOW, 'import', 1, NOW, 'existing'))

    def test_late_membership_failure_rolls_back_replace_and_can_be_retried(self):
        original = '198.51.100.1:8080'
        importer.commit(self.conn, self.preview([original]))
        plan = self.preview(addresses(8200), mode='replace')
        self.conn.execute(f"""CREATE TEMP TRIGGER fail_last BEFORE INSERT ON membership
                            WHEN NEW.endpoint_id='{plan.rows[-1].endpoint_id}'
                            BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            importer.commit(self.conn, plan)
        self.assertEqual(members(self.conn, self.group), ['http://' + original])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM endpoints').fetchone()[0], 1)
        self.assertEqual(importer.load_report(self.conn, plan.batch_id).state, 'failed')
        self.conn.execute('DROP TRIGGER fail_last')
        self.assertEqual(importer.commit(self.conn, plan).state, 'committed')
        self.assertEqual(len(members(self.conn, self.group)), 8200)
