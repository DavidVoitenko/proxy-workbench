"""The private HTTPS journal separates queue progress and service recovery."""
import json
import os
import time
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.health import outage_retry
from tests.web.api import test_outage323 as worker


class ServiceHistory(unittest.TestCase):
    setUp = worker.Recovery.setUp
    client = worker.Recovery.client
    start = worker.Recovery.start
    segment = worker.Recovery.segment
    review = worker.Recovery.review

    def resume(self, answer, expected='paused'):
        time.sleep(.025)
        self.store.resume(self.job, expected_seq=self.review()['resume_seq'])
        return self.segment(answer, expected)

    def test_simultaneous_refusals_recovery_and_recurrence_by_target(self):
        self.start()
        self.segment(lambda i, s: 502 if s == 1 else 504, 'paused')
        self.resume(lambda i, s: 200 if s == 1 else 504)
        self.resume(lambda i, s: 503 if s == 1 else 200)
        saved = self.resume(lambda i, s: 200, 'succeeded')
        self.assertEqual(saved['requests'], 30)
        before = list(self.conn.iterdump())
        with patch.object(worker.proxytool, 'proxy_client', side_effect=AssertionError):
            report = self.review()
        self.assertEqual(before, list(self.conn.iterdump()))
        first, second = report['service_history']
        self.assertEqual((first['incidents'], first['recoveries']), (2, 2))
        self.assertEqual((second['incidents'], second['recoveries']), (1, 1))
        self.assertEqual([w['event'] for w in first['windows']], ['incident', 'recovery', 'recurrence', 'recovery'])
        self.assertEqual([w['event'] for w in second['windows']], ['incident', 'repeated', 'recovery', None])
        self.assertEqual([w['finding'] for w in first['windows']], ['http_502', 'passed', 'http_503', 'passed'])
        self.assertEqual(report['windows'][0]['refusals'], [{'502': 3}, {'504': 3}])
        for private in ('192.0.2.', 'owner1.', 'owner2.', '://', 'digest'):
            self.assertNotIn(private, json.dumps(report))

    def test_mixed_codes_and_a_resumed_subset_never_identify_a_proxy(self):
        self.start()
        self.segment(lambda i, s: (503 if i else 502) if s == 1 else 200, 'paused')
        self.assertEqual(self.review()['windows'][0]['refusals'], [{'502': 1, '503': 3}, {}])
        self.resume(lambda i, s: 200 if i != 3 else httpx.ProxyError('407 fixture'), 'succeeded')
        report = self.review()
        self.assertNotIn('failed_item', report['windows'][1])
        first, second = report['service_history']
        self.assertEqual([w['finding'] for w in first['windows']], ['unstable', 'unstable'])
        self.assertEqual([w['finding'] for w in second['windows']], ['passed', 'unstable'])
        self.assertEqual((first['recoveries'], second['recoveries']), (0, 0))

    def test_shared_silence_then_refusal_on_only_one_service(self):
        self.start()
        self.segment(lambda i, s: 200, 'succeeded')
        self.start()
        self.segment(lambda i, s: httpx.ConnectTimeout('private'), 'paused')
        self.resume(lambda i, s: 200 if s == 1 else 503)
        report = self.review()
        first, second = report['service_history']
        self.assertEqual(first['windows'], [dict(finding='connection', event='incident'),
                                           dict(finding='passed', event='recovery')])
        self.assertEqual(second['windows'], [dict(finding='connection', event='incident'),
                                            dict(finding='http_503', event='repeated')])
        self.assertEqual(report['finished'], 0)
        self.assertNotIn('failed_item', json.dumps(report))

    def test_only_the_service_reached_before_exhaustion_can_recover_and_429_stays_final(self):
        self.start(cap=7)
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 200, 'partial')
        report = self.review()
        self.assertEqual(report['reason'], 'spent')
        self.assertEqual(report['finished'], 0)
        first, second = report['service_history']
        self.assertEqual(first['windows'][-1], dict(finding='passed', event='recovery'))
        self.assertEqual(second['windows'][-1], dict(finding='pending', event=None))
        self.start()
        self.segment(lambda i, s: 429, 'partial')
        report = self.review()
        self.assertEqual(report['reason'], 'rate')
        self.assertNotIn('resume_seq', report)
        first, second = report['service_history']
        self.assertEqual(first['windows'], [dict(finding='rate_limit', event=None)])
        self.assertEqual(second['windows'], [dict(finding='pending', event=None)])
        self.assertEqual(self.calls, [(0, 1)])
        saved = self.store.checkpoint(self.job, 'execution')['state']
        saved['interruption']['limited'] = False
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        with self.assertRaises(outage_retry.RetryError):
            self.review()

    def test_legacy_record_can_resume_without_supplying_an_incident(self):
        self.start()
        saved = self.segment(lambda i, s: 503 if s == 1 else 200, 'paused')
        del saved['interruption']['windows'][0]['refusals']
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        self.resume(lambda i, s: 200, 'succeeded')
        first, second = self.review()['service_history']
        for target in (first, second):
            self.assertEqual(target['windows'], [dict(finding='unknown', event=None),
                                                dict(finding='passed', event=None)])

    def test_malformed_refusal_and_unordered_time_are_not_evidence(self):
        self.start()
        self.segment(lambda i, s: 503, 'paused')
        saved = self.resume(lambda i, s: 200, 'succeeded')
        first, last = saved['interruption']['windows']
        first['offset'] = last['offset'] + 1
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        for series in self.review()['service_history']:
            self.assertEqual(series['windows'], [dict(finding='unknown', event=None)] * 2)
        first['offset'] = 0
        for invalid in ({'503': True}, {'503': 1}, {'502': 3}, {'private.invalid': 3}):
            first['refusals'][0] = invalid
            self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
            with self.assertRaises(outage_retry.RetryError):
                self.review()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_shows_independent_events_without_dispatch(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        create = gui.make_server

        def local(*args, **kwargs):
            server = create(*args, **kwargs)
            server.app._job_runner = Mock()
            return server

        self.enterContext(patch.object(gui, 'make_server', local))
        page = chrome(self, 'results')
        self.start()
        self.segment(lambda i, s: 502 if s == 1 else 504, 'paused')
        self.resume(lambda i, s: 200 if s == 1 else 504)
        self.calls.clear()
        page.locator('#open-outage-retry').click()
        dialog = page.locator('#outage-retry-dialog')
        runs = dialog.locator('details')
        expect(runs).to_have_count(2)
        expect(runs.first.locator('li').first).to_contain_text('Service 1 · Successful check after a failure')
        expect(runs.first.locator('li').last).to_contain_text('Service 2 · Failure repeated · HTTP 504 × 3')
        runs.last.locator('summary').click()
        expect(runs.last.locator('li').first).to_contain_text('HTTP 502 × 3')
        expect(runs.last.locator('li').last).to_contain_text('HTTP 504 × 3')
        expect(dialog).not_to_contain_text('workspace.')
        expect(dialog).not_to_contain_text('192.0.2.')
        self.assertFalse(self.calls)
        self.assertEqual(self.store.job(self.job).state, 'paused')
