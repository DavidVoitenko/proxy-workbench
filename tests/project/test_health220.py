"""One interrupted proxy path across saved service-evidence windows."""
import json
import unittest

from tests.proxies.checks import test_proxymeter214 as saved


class PathTransfers(unittest.TestCase):
    cli = saved.ServiceReview.cli
    seed = saved.ServiceReview.seed
    journal = saved.ServiceReview.journal
    series = saved.ServiceReview.series
    add = saved.ServiceReview.add
    insert = saved.ServiceReview.insert
    fill = saved.ServiceReview.fill
    direct = saved.ServiceReview.direct
    batch = saved.ServiceReview.batch
    bodies = saved.ServiceReview.bodies

    def setUp(self):
        saved.ServiceReview.setUp(self)
        self.series()
        self.config['max_bytes'] = 32768
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?',
                          (json.dumps(self.config), self.job['profile_id']))

    def test_reordered_path_and_longer_recovery(self):
        self.bodies(0, [16480, 24576, 25000], cut_path=0)
        self.assertNotIn('sequence', self.batch()['service_review'])
        self.bodies(90, [16384, 25000, 26000], cut_path=0, reverse=True)
        report = self.batch()
        result = report['service_review']
        self.assertEqual((result['finding'], result['failed_item']), ('path_interruption', 3))
        self.assertEqual([w['failed_item'] for w in result['windows']], [1, 3])
        self.assertEqual(result['sequence'], dict(finding='repeated_threshold', jobs=2, control_times=2,
                         start_offset_s=0, target=0, attempts=4, min_bytes=16384, max_bytes=16480,
                         min_completed_bytes=24576, tolerance_bytes=163, limit_bytes=32768))
        self.assertIn('headers only', result['summary'])
        self.assertIn('16384 to 16480 bytes', result['summary'])
        self.assertNotEqual(report['diagnosis']['finding'], 'target')
        self.bodies(180, [16481, 25000, 24576])
        report = self.batch()
        result = report['service_review']
        self.assertEqual((result['event'], result['recovered_from'], result['elapsed_s']),
                         ('recovery', 'path_interruption', 90))
        self.assertEqual(result['windows'][-1]['min_completed_bytes'], 16481)
        self.assertEqual(report['connectivity']['recoveries'], 0)

    def test_matching_position_cannot_identify_a_path(self):
        self.bodies(0, [20480, 24576, 24576], cut_path=0)
        self.bodies(90, [24576, 24576, 20480], cut_path=2, reverse=True)
        review = self.batch()['service_review']
        self.assertEqual([w['failed_item'] for w in review['windows']], [1, 1])
        self.assertEqual(review['sequence']['finding'], 'different_path')
        self.bodies(180, [24576] * 3)
        result = self.batch()['service_review']
        self.assertEqual((result['event'], result['reason']), ('unconfirmed', 'different_path'))

    def test_peer_checks_cover_the_full_range_and_recovery_must_exceed_it(self):
        self.bodies(0, [16384, 16480, 24576], cut_path=0)
        self.bodies(90, [16480, 24576, 24576], cut_path=0)
        self.assertEqual(self.batch()['service_review']['sequence']['finding'], 'peer_progress_unconfirmed')
        self.bodies(240, [16480, 24576, 24576], cut_path=0)
        self.bodies(330, [16384, 24576, 24576], cut_path=0)
        self.bodies(420, [16480, 24576, 24576])
        result = self.batch()['service_review']
        self.assertEqual((result['event'], result['reason']), ('unconfirmed', 'read_progress_unconfirmed'))
        self.assertEqual(result['windows'][-2]['sequence']['jobs'], 2)

    def test_controls_range_and_path_scope_are_independent(self):
        self.bodies(0, [16384, 24576, 24576], cut_path=0, delay=30)
        self.bodies(20, [16384, 24576, 24576], cut_path=0)
        self.assertEqual(self.batch()['service_review']['sequence']['finding'], 'insufficient_control_times')
        self.bodies(100, [20480, 24576, 24576], cut_path=0)
        self.assertEqual(self.batch()['service_review']['sequence']['finding'], 'different_lengths')
        self.bodies(190, [20480] * 3, cut=True)
        self.assertEqual(self.batch()['service_review']['sequence']['jobs'], 1)
        for offset, kwargs, reason in [(280, dict(status=503), 'control_conflict'),
                                       (460, dict(delay=None), 'control_missing'),
                                       (640, dict(delay=61), 'control_unusable')]:
            self.bodies(offset, [20480, 24576, 24576], cut_path=0, **kwargs)
            result = self.batch()['service_review']
            self.assertNotIn('sequence', result)
            self.assertEqual((result['finding'], result['reason']), ('unknown', reason))
            controls = result['windows'][-1]['controls']
            self.assertEqual([c['http_status'] for c in controls], [503] if 'status' in kwargs else [])
            self.bodies(offset + 90, [20480, 24576, 24576], cut_path=0)
            self.assertNotIn('sequence', self.batch()['service_review'])

    def test_controls_and_peers_cannot_substitute_for_one_another(self):
        self.bodies(0, [16384] * 3, cut=True, delay=None)
        self.assertEqual(self.batch()['service_review']['reason'], 'control_missing')
        self.bodies(90, [16384] * 3, cut=True, status=503)
        result = self.batch()['service_review']
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'control_conflict'))
        self.assertEqual(result['windows'][-1]['controls'][0]['http_status'], 503)
        self.bodies(180, [16384, 16384, 24576], cut_path=0)
        result = self.batch()['service_review']
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'peer_progress_unconfirmed'))
        self.assertEqual(result['windows'][-1]['controls'][0]['http_status'], 200)
        self.bodies(270, [16384, 24576, 24576], cut_path=0)
        self.assertEqual(self.batch()['service_review']['finding'], 'path_interruption')
        self.bodies(360, [24576] * 3)
        self.assertEqual(self.batch()['service_review']['recovered_from'], 'path_interruption')
