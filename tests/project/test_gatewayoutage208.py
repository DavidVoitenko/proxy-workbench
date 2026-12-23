"""Partial direct coverage in real service-evidence --batch SQLite reports."""
import unittest

from tests.proxies.checks import test_batch_desktop185 as desktop
from tests.proxies.health import test_controls201 as intervals
from tests.proxies.jobs import test_outages200 as jobs
from tests.base.storage import test_target_health_peers as peers


_SECOND = (200, 504, 200)


class GatewayHistory(unittest.TestCase):
    # The fixture creates a temporary public job with the normal writer and
    # a fake HTTP transport. Its CLI guard fails on network access or writes.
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

    def test_exact_status_on_a_later_service_without_direct_confirmation(self):
        self.journal()
        self.direct(200, 10)
        desktop.BatchDesktop.desktop(self)
        for target in (1, 2):
            for status in (502, 503, 504):
                with self.subTest(target=target, status=status):
                    states = [200] * 3
                    states[target] = status
                    self.fill([states] * 3)
                    result = desktop.BatchDesktop.report(self)
                    verdict = result['diagnosis']
                    self.assertEqual((verdict['finding'], verdict['target'], verdict['status']),
                                     ('gateway_response', target, status))
                    self.assertEqual((verdict['reason'], verdict['control_times']), ('target_control_missing', 1))
                    self.assertIn('unknown', verdict['summary'])
                    window, = result['windows']
                    self.assertEqual((window['finding'], window['cause']), ('target', 'unknown'))
                    self.assertNotIn('corroborated_target', window)

    def test_prior_service_and_status_survive_without_counting_a_network_recovery(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(100, peers._NETWORK, 'offline')
        self.add(200, peers._SERVICE, 503)
        self.add(300, [_SECOND] * 3, 200)
        self.add(320, [_SECOND] * 3, 200, reverse=True)
        result = self.batch()
        self.assertEqual(result['diagnosis']['control_times'], 2)
        self.assertEqual(result['diagnosis']['finding'], 'gateway_response')
        timeline = result['connectivity']
        self.assertEqual((timeline['incidents'], timeline['recoveries']), (1, 0))
        confirmed, observed = timeline['windows'][-2:]
        self.assertEqual((confirmed['finding'], confirmed['target'], confirmed['status']), ('target', 0, 503))
        self.assertEqual((observed['finding'], observed['target'], observed['status']), ('gateway_response', 1, 504))
        self.assertEqual(observed['reasons'], ['target_control_missing'])
        self.add(400, peers._PATH, 200)
        self.assertEqual(self.batch()['diagnosis']['finding'], 'path')
        self.add(500, peers._OK, 200)
        self.assertEqual(self.batch()['diagnosis']['event'], 'recovery')

    def test_different_targets_and_statuses_do_not_merge_or_borrow_direct_coverage(self):
        self.series()
        for start, other, control in ((0, (200, 200, 504), 200), (100, (504, 200, 200), 504),
                                      (200, (200, 502, 200), 200), (300, peers._OK[0], 200)):
            self.add(start, [_SECOND] * 3, 200)
            self.add(start+15, [other] * 3, control)
            report = self.batch()
            self.assertEqual(report['diagnosis']['finding'], 'unstable')
            last = report['connectivity']['windows'][-1]
            self.assertEqual((last['finding'], last['reasons']), ('unknown', ['inconsistent_observations']))
            for item in (last, report['diagnosis']):
                self.assertNotIn('target', item)
                self.assertNotIn('status', item)

    def test_incomplete_or_conflicting_history_withholds_the_summary(self):
        self.series()
        for start, status, delay in ((0, 200, None), (100, 200, 61), (200, 504, 10), (300, 'offline', 10)):
            self.add(start, [_SECOND] * 3, status, delay=delay)
            self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')
        self.add(400, [_SECOND] * 3, 200)
        for change in (lambda r: r.update(aborted=True), lambda r: r.update(network_id='PRIVATE'),
                       lambda r: r['samples'][1].update(attempt=2),
                       lambda r: r['probe_targets'][1].update(status=503),
                       lambda r: r['samples'][2].update(tls_verified=False)):
            self.fill([_SECOND] * 3, offsets=[400, 401, 402], change=lambda i, r: change(r) if i == 2 else None)
            self.assertEqual(self.batch()['diagnosis']['finding'], 'unknown')
        # A CONNECT refusal on only one attempt disagrees with the otherwise
        # uniform target responses. This is a mixed series.
        self.fill([_SECOND] * 3, offsets=[400, 401, 402],
                  change=lambda i, r: r['samples'][1].update(proxy_status=504) if i == 2 else None)
        verdict = self.batch()['diagnosis']
        self.assertEqual(verdict['finding'], 'unstable')
        self.assertNotIn('status', verdict)
        self.fill([(200, 504, 503)] * 3, offsets=[400, 401, 402])
        self.assertEqual(self.batch()['diagnosis']['reason'], 'multiple_targets')
        self.fill([_SECOND] * 3, offsets=[400, 401, 402])
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[1],))
        self.conn.commit()
        self.assertEqual(self.batch()['diagnosis']['reason'], 'untimed_items')


class PartialJob(unittest.TestCase):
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

    def test_only_the_controlled_part_gets_a_gateway_finding(self):
        self.series()
        self.queue([5, 6, 100, 101, 102], [_SECOND] * 5, at=110, status=200)
        self.queue([120, 121, 122, 240, 260], [_SECOND] * 5, at=130, status=200)
        result = self.batch()
        self.assertEqual(result['diagnosis']['finding'], 'unknown')
        self.assertNotIn('status', result['diagnosis'])
        self.assertEqual(result['control_window']['diagnosis']['finding'], 'gateway_response')
        history = result['control_history']
        self.assertEqual(history['partial_jobs'], [1, 2])
        verdict = history['diagnosis']
        self.assertEqual((verdict['finding'], verdict['target'], verdict['status'], verdict['control_times']),
                         ('gateway_response', 1, 504, 2))
