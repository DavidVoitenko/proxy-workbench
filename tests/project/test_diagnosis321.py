"""Path identity across saved jobs, through the offline service-evidence CLI."""
import json
import unittest

from tests.proxies.health import test_controls201 as intervals
from tests.proxies.jobs import test_health210 as native
from tests.proxies.jobs import test_outages200 as jobs
from tests.base.storage import test_target_health_peers as peers


class PathDiagnosis(unittest.TestCase):
    # Real SQLite journal, synthetic observations, network guard and read-only CLI.
    setUp = jobs.Outages.setUp
    cli = jobs.Outages.cli
    seed = jobs.Outages.seed
    journal = jobs.Outages.journal
    series = jobs.Outages.series
    add = jobs.Outages.add
    insert = jobs.Outages.insert
    fill = jobs.Outages.fill
    direct = jobs.Outages.direct
    batch = jobs.Outages.batch

    def test_one_queue_position_can_refer_to_different_paths(self):
        self.series()
        first = self.add(0, peers._PATH, 200)
        self.add(20, peers._PATH[::-1], 200, reverse=True)
        report = self.batch()
        self.assertEqual(self.batch(first)['diagnosis']['finding'], 'path')
        self.assertEqual(report['windows'][0]['failed_item'], 1)  # Selected queue only.
        for key in ('diagnosis', 'service_review'):
            self.assertEqual((report[key]['finding'], report[key]['reason']), ('unstable', 'different_path'))
            self.assertNotIn('failed_item', report[key])
        for key in ('connectivity', 'service_review'):
            window, = report[key]['windows']
            self.assertEqual((window['finding'], window['reasons']), ('unknown', ['different_path']))
            self.assertEqual(window['failed_items'], [dict(job=1, item=1), dict(job=2, item=1)])
        self.add(100, peers._OK, 200)
        self.assertNotIn('event', self.batch()['service_review'])

    def test_reordered_path_and_recovery_after_independent_checks(self):
        self.series()
        self.add(0, peers._PATH, 200)
        self.add(20, peers._PATH, 200, reverse=True)
        report = self.batch()
        for key in ('diagnosis', 'service_review'):
            result = report[key]
            self.assertEqual((result['finding'], result['failed_item'], result['control_times']), ('path', 3, 2))
        window, = report['connectivity']['windows']
        self.assertEqual(window['failed_items'], [dict(job=1, item=1), dict(job=2, item=3)])
        for row in self.records:
            self.assertNotIn(row['endpoint_id'], json.dumps(report))
        self.add(100, peers._PATH, 200)
        review = self.batch()['service_review']
        self.assertEqual(review['sequence'], dict(finding='repeated_path', jobs=3, start_offset_s=0,
                                                  control_times=3, failure_times=3))
        self.assertIn('3 checks', review['summary'])
        self.add(200, peers._OK, 200, reverse=True)
        review = self.batch()['service_review']
        self.assertEqual((review['event'], review['recovered_from'], review['elapsed_s']), ('recovery', 'path', 100))

    def test_shared_time_does_not_confirm_a_repeat(self):
        self.series()
        self.add(0, peers._PATH, 200, delay=30)
        self.add(20, peers._PATH, 200)
        sequence = self.batch()['service_review']['sequence']
        self.assertEqual((sequence['finding'], sequence['control_times']), ('insufficient_control_times', 1))
        self.add(200, peers._PATH, 200)
        self.add(200, peers._PATH, 200, delay=25)
        sequence = self.batch()['service_review']['sequence']
        self.assertEqual((sequence['finding'], sequence['failure_times']), ('insufficient_failure_times', 1))

    def test_different_paths_across_windows_and_gaps(self):
        self.series()
        self.add(0, peers._PATH, 200)
        self.add(100, peers._PATH[::-1], 200, reverse=True)
        review = self.batch()['service_review']
        self.assertEqual(review['finding'], 'path')
        self.assertEqual(review['sequence']['finding'], 'different_path')
        self.add(200, peers._OK, 200)
        review = self.batch()['service_review']
        self.assertEqual((review['event'], review['reason']), ('unconfirmed', 'different_path'))
        self.add(300, peers._PATH, 200)
        self.add(400, peers._PATH, 200, delay=None)
        self.add(500, peers._PATH, 200)
        self.assertNotIn('sequence', self.batch()['service_review'])
        self.add(621, peers._PATH, 200)
        self.assertNotIn('sequence', self.batch()['service_review'])


class ChangedPeers(unittest.TestCase):
    setUp = native.EndpointFamilies.setUp
    job = native.EndpointFamilies.job
    batch = native.EndpointFamilies.batch
    cli = native.EndpointFamilies.cli

    def test_native_checks_with_a_replaced_peer_cannot_confirm_a_repeat(self):
        broken = native._V4[:1]
        changed = native._BOTH[:-1] + ('http://[2001:db8::3]:8080',)
        first = self.job(broken, advance=20)
        self.job(broken, changed)
        self.assertEqual(self.batch(first)['diagnosis']['finding'], 'path')
        report = self.batch()
        self.assertEqual(report['diagnosis']['finding'], 'unknown')
        self.assertEqual(report['service_review']['reason'], 'paths_not_comparable')
        self.job(broken)
        self.job(broken, changed)
        self.assertEqual(self.batch()['service_review']['sequence']['finding'], 'paths_not_comparable')
        self.job((), changed)
        result = self.batch()['service_review']
        self.assertEqual((result['event'], result['reason']), ('unconfirmed', 'paths_not_comparable'))


class PartialChecks(unittest.TestCase):
    setUp = jobs.Outages.setUp
    cli = jobs.Outages.cli
    seed = jobs.Outages.seed
    journal = intervals.Controls.journal
    series = intervals.Controls.series
    queue = intervals.Controls.queue
    insert = intervals.Controls.insert
    fill = intervals.Controls.fill
    direct = intervals.Controls.direct
    batch = intervals.Controls.batch

    def test_compare_only_covered_paths_with_original_queue_positions(self):
        self.series()
        for i in range(2):
            self.queue([5, 6, 100+i*20, 101+i*20, 102+i*20],
                       peers._OK[:2] + peers._PATH, at=110+i*20, status=200)
        report = self.batch()
        self.assertNotEqual(report['diagnosis']['finding'], 'path')
        scoped = report['control_history']
        self.assertEqual(scoped['diagnosis']['finding'], 'path')
        self.assertEqual(scoped['windows'][0]['failed_items'], [dict(job=1, item=3), dict(job=2, item=3)])
        self.queue([5, 6, 140, 141, 142], peers._OK[:2] + peers._PATH[::-1], at=150, status=200)
        self.assertEqual(self.batch()['control_history']['diagnosis']['reason'], 'different_path')
