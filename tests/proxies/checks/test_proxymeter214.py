"""One offline service review over the CLI's actual SQLite reader."""
import json
import unittest

from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.jobs import test_outages200 as jobs, test_history207 as dns
from tests.base.storage import test_target_health_peers as peers


class ServiceReview(unittest.TestCase):
    # The fixture runs the public command with a network guard and checks
    # SQLite contents before and after each CLI invocation.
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

    def bodies(self, offset, sizes, *, cut=False, cut_path=None, status=200, delay=10, reverse=False):
        def change(i, row):
            at = row['checked_at']
            for sample in row['samples']:
                if sample['target'] == 0:
                    sample['bytes'] = sizes[i]
                    if cut or i == cut_path:
                        sample.update(ok=False, error='RemoteProtocolError', error_code='HANDSHAKE_ERROR',
                                      error_stage='handshake', outcome='transport_error')
            mode, _ = proxytool.probe_plan(self.config)
            result = proxytool.plan_outcome_of(row['proxy'], self.config, mode, row['samples'])
            row.update(proxytool.summarize(row['proxy'], row['samples'], self.config))
            proxytool._stamp_evidence(row, result)
            row.update(check_passed=result.ok, checked_at=at)

        return self.add(offset, peers._OK, status, delay=delay, reverse=reverse, change=change)

    def test_interruption_full_control_span_and_recovery(self):
        self.series()
        self.bodies(0, [500, 501, 500], cut=True)
        key = self.bodies(25, [503, 505, 504], cut=True)
        self.bodies(100, [506, 800, 900], reverse=True)
        selected = self.batch(key)
        self.assertEqual(selected['diagnosis']['finding'], 'unknown')
        review = selected['service_review']
        self.assertEqual((review['finding'], review['control_times']), ('interrupted_transfer', 2))
        self.assertIn('headers only', review['summary'])
        window, = review['windows']
        self.assertEqual((window['min_bytes'], window['max_bytes'], window['attempts']), (500, 505, 12))
        self.assertEqual((window['start_offset_s'], window['end_offset_s']), (0, 27))
        self.assertEqual(window['controls'], [dict(job=i, offset_s=t, dns_passed=True,
                                                   tcp_passed=True, http_status=200)
                                             for i, t in enumerate((10, 35), 1)])
        report = self.batch()
        review = report['service_review']
        self.assertEqual((review['finding'], review['event'], review['recovered_from'], review['elapsed_s']),
                         ('passed', 'recovery', 'interrupted_transfer', 100))
        self.assertEqual(review['windows'][-1]['min_completed_bytes'], 506)
        self.assertFalse(review['latest_window_fresh'])
        self.assertNotIn(self.config['request_profile_digest'], json.dumps(report))
        self.assertEqual(report['connectivity']['recoveries'], 0)

    def test_unknown_range_short_read_conflict_and_missing_pair(self):
        self.series()
        self.bodies(0, [500] * 3, cut=True)
        self.bodies(10, [506] * 3, cut=True)
        window, = self.batch()['service_review']['windows']
        self.assertEqual((window['finding'], window['reasons']), ('unknown', ['different_lengths']))
        self.bodies(100, [500] * 3, cut=True)
        self.bodies(200, [600, 500, 700])
        review = self.batch()['service_review']
        self.assertEqual((review['event'], review['reason']), ('unconfirmed', 'read_progress_unconfirmed'))
        for offset, kwargs in [(300, dict(status=503)), (500, dict(delay=None)), (700, dict(delay=61))]:
            self.bodies(offset, [500] * 3, cut=True, **kwargs)
            self.assertEqual(self.batch()['service_review']['finding'], 'unknown')
            self.bodies(offset + 100, [700] * 3)
            self.assertNotIn('event', self.batch()['service_review'])

    def test_no_recovery_within_one_window_or_across_a_gap(self):
        self.series()
        self.bodies(0, [500] * 3, cut=True)
        self.bodies(15, [800] * 3)
        review = self.batch()['service_review']
        self.assertEqual((review['finding'], review['reason']), ('unstable', 'inconsistent_observations'))
        self.assertNotIn('event', review)
        self.bodies(100, [500] * 3, cut=True)
        self.bodies(155, [500] * 3, cut=True)
        self.assertEqual(self.batch()['service_review']['windows'][-1]['reasons'], ['extended_window'])
        self.add(300, peers._NETWORK, 'offline')
        self.add(400, peers._NETWORK, 'offline')
        self.add(500, peers._OK, 200, delay=None)
        self.add(600, peers._OK, 200)
        report = self.batch()
        self.assertEqual(report['diagnosis']['event'], 'recovery')
        self.assertNotIn('event', report['service_review'])

    def test_device_site_and_indirect_response_keep_their_own_scope(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(100, peers._NETWORK, 'offline')
        self.add(200, peers._OK, 200)
        self.add(300, peers._SERVICE, 503)
        self.add(400, peers._OK, 200)
        self.add(500, [(200, 504, 200)] * 3, 200)
        self.add(600, peers._OK, 200)
        windows = self.batch()['service_review']['windows']
        self.assertEqual([w.get('recovered_from') for w in windows if w.get('event') == 'recovery'],
                         ['internet_connection', 'target', 'gateway_response'])
        self.assertEqual(windows[0]['controls'][0]['tcp_passed'], False)
        self.assertEqual(windows[3]['controls'][0]['http_status'], 503)
        self.assertEqual(windows[5]['controls'][0]['http_status'], 200)
        self.assertEqual((windows[5]['target'], windows[5]['status']), (1, 504))

    def test_real_writer_dns_failure_has_independent_tcp_success(self):
        dns.SavedDNS.prepare(self)
        dns.SavedDNS.job(self, 0)
        dns.SavedDNS.job(self, 25)
        review = self.batch()['service_review']
        self.assertEqual(review['finding'], 'dns_failure')
        window, = review['windows']
        self.assertEqual([c['offset_s'] for c in window['controls']], [5, 30])
        self.assertTrue(all(c['tcp_passed'] and not c['dns_passed'] for c in window['controls']))

    def test_partial_device_failure_keeps_dns_and_tcp_distinct(self):
        self.series()
        self.add(0, peers._NETWORK, None)
        review = self.batch()['service_review']
        self.assertEqual((review['finding'], review['reason']), ('unknown', 'partial_device_failure'))
        check, = review['windows'][0]['controls']
        self.assertTrue(check['dns_passed'])
        self.assertFalse(check['tcp_passed'])
        self.assertIsNone(check['http_status'])

    def test_incomplete_coverage_cannot_supply_a_whole_job_control(self):
        self.series()
        self.bodies(0, [500] * 3, cut=True)
        self.conn.execute('UPDATE observations SET verdict=? WHERE id=?', ('{}', self.ids[0]))
        self.conn.commit()
        review = self.batch()['service_review']
        self.assertEqual(review['finding'], 'unknown')
        self.assertEqual(review['windows'][0]['controls'], [])
