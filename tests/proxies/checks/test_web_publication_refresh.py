"""Refresh publication state and downloads through the loopback GUI at a fixed clock."""
import json
import os
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


class PublicationRefreshTests(unittest.TestCase):
    now = 1_800_000_000

    def row(self, number, ttl, **options):
        return ws.measurement(f'http://192.0.2.{number}:8080', now=self.now,
                              age=20, valid_for=20 + ttl, **options)

    def start(self, rows, *, published=None, legacy=False, extra=None):
        self.home = ws.build_data(rows, now=self.now, publish=False)
        self.addCleanup(shutil.rmtree, self.home)
        self.exports = self.home / 'exports'
        self.pointer = self.exports / 'current.json'
        selected = rows if published is None else published
        if legacy:
            self.generation = self.exports
            self.exports.mkdir()
            status = dict(profile=ws.profile_id(), collection_id='public-base',
                          generated_at=self.now, exported=len(selected), state='complete')
            (self.exports / 'status.json').write_text(json.dumps(status), encoding='utf-8')
            (self.exports / 'ranked.json').write_text(json.dumps(selected), encoding='utf-8')
            (self.exports / 'proxies.txt').write_text(
                ''.join(row['proxy'] + '\n' for row in selected), encoding='utf-8')
        else:
            self.generation = ws.publish_generation(self.home, selected, ws.profile_id(), now=self.now,
                                                    name='.generation-refresh1', extra=extra)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client = server.client
        clock = patch.object(gui.time, 'time', return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def get(self, path, *, status=200, **kwargs):
        response = self.client.get(path, **kwargs)
        self.assertEqual(response.status_code, status, response.text[:300])
        return response

    def state(self):
        return self.get('/api/state').json()

    def results(self):
        return self.get('/api/results', params={'view': 'all'}).json()

    def assert_visible(self, row):
        table = self.results()
        self.assertEqual([r['proxy'] for r in table['rows']], [row['proxy']])
        self.assertEqual(table['total'], 1)

    def replace_preserving_stamp(self, path, content):
        before = path.stat()
        self.assertEqual(len(content), before.st_size)
        temp = path.with_suffix('.next')
        temp.write_bytes(content)
        os.utime(temp, ns=(before.st_atime_ns, before.st_mtime_ns))
        proxytool.retry_file_access(lambda: os.replace(temp, path))
        self.assertEqual(path.stat().st_mtime_ns, before.st_mtime_ns)

    def test_expiry_edges_refresh_state_results_and_downloads_within_seconds(self):
        rows = [self.row(1, 1), self.row(2, 2)]
        self.start(rows)
        first = self.get('/api/state')
        self.assertEqual(first.json()['export']['available'], 2)
        self.assertIn('proxies.txt', first.json()['downloads'])
        self.get('/api/download/proxies.txt')
        self.clock.return_value = self.now + 1
        partial = self.get('/api/state', headers={'If-None-Match': first.headers['etag']}).json()
        export = partial['export']
        self.assertEqual((export['state'], export['available'], export['rows_total']), ('partial', 1, 2))
        self.assertFalse(export['stale'])
        self.assertEqual(export['expired_count'], 1)
        self.assertIn('proxies.txt', partial['downloads'])
        self.assertEqual(self.results()['counts']['fresh'], 1)
        self.get('/api/download/proxies.txt')

        self.clock.return_value = self.now + 2
        self.get('/api/download/proxies.txt', status=410)
        expired = self.state()
        self.assertEqual(expired['export']['state'], 'stale')
        self.assertTrue(expired['export']['stale'])
        self.assertEqual(expired['export']['available'], 0)
        self.assertEqual(expired['downloads'], [])
        self.assertEqual(self.results()['counts']['stale'], 2)
        self.assertEqual(expired['export']['freshness'],
                         dict(current=0, after_5m=0, after_15m=0, after_60m=0,
                              next_expiry=None, last_expiry=None))

        self.clock.return_value = self.now + 0.5
        restored = self.state()
        self.assertEqual(restored['export']['available'], 2)
        self.assertFalse(restored['export']['stale'])
        self.assertIn('proxies.txt', restored['downloads'])
        self.get('/api/download/proxies.txt')

    def test_already_expired_publication_is_unavailable_even_on_first_read(self):
        self.start([self.row(1, -1)])
        state = self.state()
        self.assertEqual(state['export']['state'], 'stale')
        self.assertTrue(state['export']['stale'])
        self.assertEqual(state['downloads'], [])
        self.get('/api/download/proxies.txt', status=410)

    def test_empty_at_publication_is_not_stale(self):
        self.start([self.row(1, 100)], published=[])
        state = self.state()['export']
        self.assertEqual((state['state'], state['available']), ('empty', 0))
        self.assertFalse(state['stale'])
        self.assertEqual(self.results()['rows'], [])
        self.assertEqual(self.get('/api/download/proxies.txt').content, b'')
        self.assertEqual(state['freshness'], dict(current=0, after_5m=0, after_15m=0, after_60m=0,
                                                  next_expiry=None, last_expiry=None))

    def test_horizons_move_without_an_expiry_and_only_count_admitted_rows(self):
        rows = [self.row(i, ttl) for i, ttl in enumerate((300, 301, 900, 901, 3600, 3601), 1)]
        rows += [self.row(7, 0), self.row(8, 25, reliability=0.1), self.row(9, 9999, error='UNREACHABLE')]
        self.start(rows)
        first = self.get('/api/state')
        expected = dict(current=6, after_5m=5, after_15m=3, after_60m=1,
                        next_expiry=self.now + 300, last_expiry=self.now + 3601)
        self.assertEqual(first.json()['export']['freshness'], expected)
        filtered = self.get('/api/results', params={'q': 'no-match', 'view': 'all'}).json()
        self.assertEqual(filtered['total'], 0)
        self.assertEqual(self.state()['export']['freshness'], expected)
        self.clock.return_value = self.now + 1
        later = self.get('/api/state', headers={'If-None-Match': first.headers['etag']}).json()['export']
        self.assertEqual(later['freshness'], dict(expected, after_5m=4, after_15m=2, after_60m=0))
        self.clock.return_value = self.now
        self.assertEqual(self.state()['export']['freshness'], expected)

    def test_switch_generation_even_with_same_size_and_mtime_pointer(self):
        a, b = self.row(1, 100), self.row(2, 200)
        self.start([a, b], published=[a])
        first_pointer = self.pointer.read_bytes()
        new = ws.publish_generation(self.home, [b], ws.profile_id(), now=self.now, name='.generation-refresh2')
        next_pointer = self.pointer.read_bytes()
        self.pointer.write_bytes(first_pointer)
        before = self.get('/api/state')
        self.assertEqual(before.json()['export']['generation'], self.generation.name)
        self.assert_visible(a)
        self.assertEqual(self.get('/api/download/proxies.txt').text.strip(), a['proxy'])

        self.replace_preserving_stamp(self.pointer, next_pointer)
        after = self.get('/api/state', headers={'If-None-Match': before.headers['etag']}).json()
        self.assertEqual(after['export']['generation'], new.name)
        self.assert_visible(b)
        self.assertEqual(self.get('/api/download/proxies.txt').text.strip(), b['proxy'])

    def assert_ranked_replacement(self, *, legacy):
        a, b = self.row(1, 100), self.row(2, -1)
        self.start([a, b], published=[a], legacy=legacy)
        self.assertEqual(self.state()['export']['available'], 1)
        self.assert_visible(a)
        self.get('/api/download/ranked.json')
        self.replace_preserving_stamp(self.generation / 'ranked.json', json.dumps([b]).encode())
        self.assert_visible(b)
        self.assertEqual(self.state()['export']['available'], 0)
        self.get('/api/download/proxies.txt', status=410)

    def test_atomic_ranked_replacement_refreshes_current_generation(self):
        self.assert_ranked_replacement(legacy=False)

    def test_atomic_ranked_replacement_refreshes_legacy_publication(self):
        self.assert_ranked_replacement(legacy=True)

    def test_atomic_status_replacement_changes_admission_without_changing_rows(self):
        row = self.row(1, 100, reliability=0.7)
        self.start([row], extra={'min_success': 0.6})
        self.assertEqual(self.state()['export']['available'], 1)
        path = self.generation / 'status.json'
        status = json.loads(path.read_bytes())
        status['min_success'] = 0.9
        self.replace_preserving_stamp(path, json.dumps(status).encode())
        export = self.state()['export']
        self.assertEqual(export['available'], 0)
        self.assertEqual(export['min_success'], 0.9)
        self.assert_visible(row)

    def test_broken_or_removed_files_never_serve_a_previous_generation(self):
        a, b = self.row(1, 100), self.row(2, 100)
        self.start([a, b], published=[a])
        for path in (self.pointer, self.generation / 'ranked.json', self.generation / 'status.json'):
            original = path.read_bytes()
            faults = ['invalid', 'removed']
            if path.name == 'status.json':
                faults.extend(['empty', 'empty_object'])
            for fault in faults:
                with self.subTest(file=path.name, fault=fault):
                    self.assert_visible(a)
                    self.assertEqual(self.state()['export']['available'], 1)
                    self.get('/api/download/proxies.txt')
                    if fault == 'removed':
                        path.unlink()
                    elif fault == 'empty':
                        path.write_bytes(b'')
                    elif fault == 'empty_object':
                        path.write_bytes(b'{}')
                    else:
                        self.replace_preserving_stamp(path, b'!' * len(original))
                    try:
                        state = self.state()
                        self.assertEqual(state['export']['state'], 'error')
                        self.assertEqual(state['downloads'], [])
                        self.assertEqual(self.results()['rows'], [])
                        self.get('/api/download/proxies.txt', status=409)
                    finally:
                        path.write_bytes(original)
        self.assert_visible(a)
