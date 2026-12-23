"""Saved response bodies, offline CLI and the same Desktop report."""
import json
import unittest

from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_batch_desktop185 as desktop, test_target_health183 as saved


class InterruptedReads(unittest.TestCase):
    setUp = saved.Batch.setUp
    cli = saved.Batch.cli
    seed = saved.Batch.seed
    journal = saved.Batch.journal
    fill = saved.Batch.fill
    direct = saved.Batch.direct
    window = saved.Batch.window

    def cuts(self, sizes, *, target=0, offsets=None, change=None):
        def replace(i, row):
            if sizes[i] is None:
                return
            at = row['checked_at']
            samples = row['samples']
            for s in samples:
                if s['target'] == target:
                    s.update(ok=False, error='RemoteProtocolError', error_code='HANDSHAKE_ERROR',
                             error_stage='handshake', outcome='transport_error', bytes=sizes[i][s['attempt'] - 1])
            mode, _ = proxytool.probe_plan(self.config)
            result = proxytool.plan_outcome_of(row['proxy'], self.config, mode, samples)
            row.update(proxytool.summarize(row['proxy'], samples, self.config))
            proxytool._stamp_evidence(row, result)
            row.update(check_passed=result.ok, checked_at=at)
            if i == 0 and change:
                change(row)

        self.fill([saved._OK] * len(sizes), offsets=offsets, change=replace)

    def test_native_single_target_and_smaller_target_ceiling(self):
        self.seed('cut', 'cut', 'cut')
        window, = self.cli('--data', self.home, '--batch')['windows']
        self.assertEqual((window['finding'], window['cause'], window['failed_targets']),
                         ('similar_interruptions', 'unknown', [0]))
        self.assertEqual(window['targets'][0]['interruption'], dict(
            attempts=6, min_bytes=101, max_bytes=101, limit_bytes=512,
            tolerance_bytes=1, finding='similar_interruptions'))

    def test_real_client_limit_is_separate(self):
        self.seed('limit', 'limit', 'limit')
        window, = self.cli('--data', self.home, '--batch')['windows']
        self.assertEqual(window['targets'], [dict(target=0, counts=dict(client_limit=3))])
        self.assertEqual(window['finding'], 'unknown')

    def test_full_range_including_variation_within_rows_and_direct_status_only(self):
        self.journal()
        self.cuts([(500, 504), (505, 505), (501, 500)])
        self.direct(200)
        desktop.BatchDesktop.desktop(self)
        window, = desktop.BatchDesktop.report(self)['windows']
        self.assertEqual((window['finding'], window['cause'], window['first_target_pairs']),
                         ('similar_interruptions', 'unknown', {'http_200': 3}))
        self.assertEqual(window['targets'][0]['interruption'], dict(
            attempts=6, min_bytes=500, max_bytes=505, tolerance_bytes=5, limit_bytes=1024,
            finding='similar_interruptions', direct_status=200))
        self.assertNotIn('corroborated_target', window)
        item = self.cli('--data', self.home, '--item', 1)['measurements'][0][0]
        self.assertEqual(item['transfer']['finding'], 'unknown')

    def test_controls_cannot_be_reused_or_establish_body_delivery(self):
        self.journal()
        sizes = [(500, 500)] * 3
        self.direct(503, 61)
        self.cuts(sizes)
        window = self.window()
        self.assertEqual(window['first_target_pairs'], {'unusable': 1, 'http_503': 2})
        self.assertNotIn('direct_status', window['targets'][0]['interruption'])
        self.cuts(sizes, offsets=[1, 2, 3])
        window = self.window()
        self.assertEqual((window['finding'], window['cause'], window['targets'][0]['interruption']['direct_status']),
                         ('similar_interruptions', 'unknown', 503))
        self.cuts(sizes, target=1, offsets=[1, 2, 3])
        window = self.window()
        self.assertEqual(window['failed_targets'], [1])
        self.assertNotIn('direct_status', window['targets'][1]['interruption'])
        self.direct(200, 62)
        self.cuts(sizes, offsets=[2, 3, 4])
        self.assertNotIn('direct_status', self.window()['targets'][0]['interruption'])

    def test_no_chaining_or_cherry_picking_across_rows_hosts_or_time(self):
        self.journal(4)
        sizes = [(500, 500), (504, 504), (505, 505), (506, 506)]
        self.cuts(sizes)
        self.assertEqual(self.window()['finding'], 'different_lengths')
        self.cuts(sizes[:3] + [None])
        window = self.window()
        self.assertEqual(window['finding'], 'unstable')
        self.assertNotIn('interruption', window['targets'][0])
        self.cuts(sizes, offsets=[0, 60, 61, 62])
        self.assertEqual(self.cli(*self.args)['findings'], {'unknown': 2})
        self.cuts([(500, 500)] * 4)
        self.conn.execute('''UPDATE job_item SET endpoint_id=(SELECT endpoint_id FROM observations WHERE id=?),
                             observation_id=? WHERE observation_id IN (?,?)''', (self.ids[1], *self.ids[1:]))
        self.conn.commit()
        self.assertEqual(self.window()['finding'], 'unknown')

    def test_no_inference_from_contradictions_or_limits(self):
        self.journal()
        for change in (lambda row: row.update(aborted=True),
                       lambda row: row['samples'][0].update(budget_limited=True),
                       lambda row: row['samples'][0].update(error='ReadTimeout'),
                       lambda row: row['samples'][0].update(tls_verified=False),
                       lambda row: row['samples'][0].update(proxy_status=407),
                       lambda row: row['samples'][0].update(attempt=2),
                       lambda row: row['probe_targets'][0].update(body_limit=500)):
            self.cuts([(500, 501)] * 3, change=change)
            window = self.window()
            self.assertEqual(window['finding'], 'unknown')
            self.assertNotIn('interruption', window['targets'][0])
        self.cuts([(1024, 1024)] * 3)
        self.assertNotIn('interruption', self.window()['targets'][0])

    def test_absolute_tolerance_even_for_large_limits(self):
        self.journal()
        self.config['max_bytes'] = 300000
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), saved.native.PROFILE))
        self.cuts([(200000, 201025)] * 3)
        read = self.window()['targets'][0]['interruption']
        self.assertEqual((read['finding'], read['tolerance_bytes']), ('different_lengths', 1024))
