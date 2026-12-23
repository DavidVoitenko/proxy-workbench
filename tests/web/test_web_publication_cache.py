"""One bounded index per immutable generation, independently of HTTP polling."""
from concurrent.futures import ThreadPoolExecutor
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from tests.support import web_support as ws


class PublicationCacheTests(unittest.TestCase):
    now = 1_800_000_000

    def setUp(self):
        self.row = ws.measurement('http://192.0.2.1:8000', now=self.now, age=10, valid_for=910)
        self.row['samples'][0]['body'] = 'SAMPLE-DO-NOT-RETAIN'
        self.home = ws.build_data([self.row], now=self.now)
        self.addCleanup(shutil.rmtree, self.home)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)

    def test_concurrent_reads_share_one_parse_and_return_separate_status_data(self):
        with patch.object(gui, 'read_snapshot', wraps=gui.read_snapshot) as read, \
                patch.object(gui.time, 'time', return_value=self.now):
            with ThreadPoolExecutor(max_workers=6) as pool:
                reports = list(pool.map(lambda _: self.app.export_status(), range(16)))
            reports[0]['scope']['countries'].append('XX')
            reports[0]['freshness']['current'] = 999
            self.assertEqual(self.app.state()['export'], reports[1])
            self.assertIn('proxies.txt', self.app.export_downloads())
            self.assertEqual(self.app.results({})['total'], 1)
            self.assertEqual(self.app.detail(self.row['proxy'])['freshness'], 'fresh')
            self.assertEqual(self.app.export_status(now=self.now + 600)['freshness']['after_5m'], 0)
            read.assert_called_once()
            self.assertNotIn('SAMPLE-DO-NOT-RETAIN', repr(self.app._publication_cache))

    def test_future_measurement_can_become_current_and_then_expire(self):
        now = self.now
        with patch.object(gui, 'read_snapshot', wraps=gui.read_snapshot) as read:
            self.assertEqual(self.app.export_status(now=now - 11)['available'], 0)
            self.assertEqual(self.app.export_status(now=now - 10)['available'], 1)
            self.assertEqual(self.app.export_status(now=now + 899)['available'], 1)
            self.assertEqual(self.app.export_status(now=now + 900)['available'], 0)
            self.assertEqual(read.call_count, 3)

    def test_retained_index_is_limited_by_both_row_count_and_address_size(self):
        for limit in ('MAX_INDEXED_RESULTS', 'MAX_INDEXED_ADDRESS_CHARS'):
            with self.subTest(limit=limit), patch.object(gui, limit, 0), \
                    patch.object(gui, 'read_snapshot', wraps=gui.read_snapshot) as read:
                for _ in range(2):
                    self.assertEqual(self.app.export_status(now=self.now)['available'], 1)
                self.assertEqual(read.call_count, 2)

    def test_explicit_snapshots_do_not_share_or_replace_the_active_generation(self):
        default = self.app.export_status(now=self.now)
        snap = self.app.snapshot()
        snap.rows.clear()
        explicit = self.app.export_status(snap, now=self.now)
        self.assertEqual(explicit['available'], 0)
        self.assertEqual(self.app.export_status(now=self.now), default)

    def test_publication_switch_during_cold_read_does_not_cache_an_old_result_under_a_new_key(self):
        def switch(**kwargs):
            old = gui.read_snapshot(self.home)
            ws.publish_generation(self.home, [], ws.profile_id(), now=self.now, name='.generation-new')
            return old
        with patch.object(self.app, 'snapshot', side_effect=switch):
            first = self.app.export_status(now=self.now)
        self.assertEqual(first['available'], 1)
        second = self.app.export_status(now=self.now)
        self.assertEqual(second['generation'], '.generation-new')
        self.assertEqual(second['available'], 0)

    def test_bad_pointer_without_generation_directory_is_not_a_legacy_installation(self):
        exports = self.home/'exports'
        (exports/'generations').rename(self.home/'saved-only')
        (exports/'ranked.json').write_text('[]')
        (exports/'current.json').write_text('{')
        status = self.app.export_status(now=self.now)
        self.assertEqual(status['reader_state'], 'broken')
        self.assertEqual(self.app.results({'view': ['all']})['rows'], [])
        self.assertEqual(self.app.export_downloads(), [])
