"""Public exports keep detailed attempts consistent with the ranking pass."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.workbench_support import INSERT_SEEN, add_candidate, store_profile, store_result


class SnapshotReadTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'proxies.sqlite3'
        self.db = proxytool.open_db(self.path)
        self.addCleanup(self.db.close)
        self.addresses = [f'http://192.0.2.1:{10000 + i}' for i in range(64)]
        now = time.time()
        with self.db:
            store_profile(self.db, 'slice', {'targets': []})
            for index, proxy in enumerate(self.addresses):
                add_candidate(self.db, proxy)
                data = dict(proxy=proxy, score=100 - index, checked_at=now, valid_until=now + 600,
                            min_target_reliability=1, successes=24, requests=24,
                            samples=[dict(attempt=n, ok=True, status=200, ms=10 + index) for n in range(24)])
                store_result(self.db, ('slice', proxy, data))

    def export(self, **options):
        report = proxytool.export(self.db, 'slice', self.root / 'exports', **options)
        return json.loads((Path(report['directory']) / 'ranked.json').read_text(encoding='utf-8'))

    def test_only_selected_attempts_are_decoded(self):
        decode = json.loads
        expanded = []

        def observe(raw, *args, **kwargs):
            row = decode(raw, *args, **kwargs)
            if isinstance(row, dict) and 'samples' in row:
                expanded.append(row['proxy'])
            return row

        for opts, expected in ((dict(top=4), self.addresses[:4]),
                               (dict(query=':10061'), self.addresses[61:62]),
                               (dict(allowed_proxies=self.addresses[10:12]), self.addresses[10:12]),
                               (dict(query=':54321'), [])):
            # The isolated fixture uses reserved documentation addresses.
            with self.subTest(**opts), patch.object(proxytool.json, 'loads', observe), \
                    patch.object(proxytool, 'normalize', proxytool.normalize_custom):
                expanded.clear()
                rows = self.export(**opts)
                self.assertCountEqual(expanded, expected)
                self.assertEqual([row['proxy'] for row in rows], expected)
                self.assertTrue(all(len(row['samples']) == 24 for row in rows))

    def test_writer_after_ranking_does_not_replace_a_winners_attempts(self):
        self.assertEqual(self.db.execute('PRAGMA journal_mode=WAL').fetchone()[0].lower(), 'wal')
        choose = proxytool.core.select
        with closing(proxytool.open_db(self.path)) as writer:
            def concurrent(*args, **kwargs):
                selection = choose(*args, **kwargs)
                with writer:
                    writer.execute("UPDATE results SET payload=json_set(payload,'$.score',0,"
                                   "'$.samples[0].ms',999) WHERE proxy=?", (self.addresses[0],))
                return selection

            with patch.object(proxytool.core, 'select', concurrent):
                first = self.export(top=1)[0]
            self.assertEqual((first['proxy'], first['score'], first['samples'][0]['ms']),
                             (self.addresses[0], 100, 10))
            self.assertEqual(self.export(top=1)[0]['proxy'], self.addresses[1])
            current = self.export(query=':10000')[0]
            self.assertEqual((current['score'], current['samples'][0]['ms']), (0, 999))

    def test_small_profile_does_not_materialize_the_shared_source_catalogue(self):
        self.db.execute("UPDATE results SET profile='unrelated' WHERE rowid NOT IN "
                        "(SELECT rowid FROM results ORDER BY proxy LIMIT 3)")
        for index, proxy in enumerate(self.addresses):
            endpoint = add_candidate(self.db, proxy)
            self.db.execute(INSERT_SEEN, (proxy, 'main' if index < 3 else 'other', endpoint))
        sizes = {}

        def capture(func):
            def read(*args, **kwargs):
                result = func(*args, **kwargs)
                sizes[func.__name__] = len(result)
                return result
            return read

        with patch.object(proxytool, 'source_map', capture(proxytool.source_map)), \
                patch.object(proxytool, 'listed_counts', capture(proxytool.listed_counts)):
            report = proxytool.export(self.db, 'slice', self.root / 'exports', top=1, sort='recommended')
        self.assertEqual(report['source_quality'], {'main': {'checked': 3, 'passed': 3}})
        self.assertEqual((report['checked'], report['candidates'], report['exported']), (3, 64, 1))
        self.assertEqual(sizes, {'source_map': 3, 'listed_counts': 3})

    def test_failed_selection_does_not_leave_a_read_lock_or_commit_caller_changes(self):
        for outer in (False, True):
            with self.subTest(outer=outer):
                if outer:
                    self.db.execute('BEGIN')
                    self.db.execute('DELETE FROM results WHERE proxy=?', (self.addresses[-1],))
                with patch.object(proxytool.core, 'select', side_effect=ValueError('interrupted')):
                    with self.assertRaisesRegex(ValueError, 'interrupted'):
                        self.export(top=1)
                self.assertEqual(self.db.in_transaction, outer)
                self.db.rollback()
                self.assertEqual(self.db.execute('SELECT COUNT(*) FROM results').fetchone()[0], 64)
                self.assertFalse((self.root / 'exports' / 'current.json').exists())
