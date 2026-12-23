"""Receipt diagnostics via the authenticated Desktop POST and loopback TLS."""
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_pause
from tests.sites import test_owner_fetch_pause131 as pause
from tests.sites.test_owner_fetch_gui import ROUTE


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class ListenerFeedback(unittest.TestCase):
    post = pause.OwnerFetchPause.post
    assert_visits = pause.OwnerFetchPause.assert_visits

    def setUp(self):
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1',
                                    PROXY_WORKBENCH_FETCH_HAR='1', PROXY_WORKBENCH_FETCH_MAX_RETRIES='2'))
        pause.OwnerFetchPause.setUp(self)
        self.owner = self.desktop.app.owner_fetch
        self.groups = self.desktop.app.groups()
        self.group = self.body['group']

    def receipt(self, status=200):
        self.server.status = status
        result = self.post(request_receipt=True)
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()['receipt']

    def report(self, receipt, *, signal='incomplete', wait=300):
        report = dict(feedback=signal, receipt=receipt, diagnostics=True)
        response = self.desktop.client.post(ROUTE, json=report)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(response.headers.get_list('Retry-After'), [str(wait)])
        self.assertEqual(response.json()['retry_after'], wait)
        self.assertEqual(self.desktop.client.post(ROUTE, json=report).status_code, 403)
        return response.json()['diagnostics']

    def paused(self, wait):
        result = self.post()
        self.assertEqual(result.status_code, 429, result.text)
        self.assertEqual(result.headers.get_list('Retry-After'), [str(wait)])
        self.assertEqual(result.json(), {'code': 'service_pause'})

    def restart_group(self):
        for action in ('stop', 'start'):
            self.groups.action(dict(action=action, id=self.group))

    def test_exact_response_and_read_failures_are_distinct_and_private(self):
        self.server.truncated = True
        for sampled in (False, True):
            failure = self.post(request_receipt=sampled)
            self.assertEqual(failure.status_code, 502)
            self.assertNotIn('receipt', failure.json())
        self.server.truncated = False
        first = self.receipt(403)
        another = self.receipt()
        for extra in ({'diagnostics': 1}, {'diagnostics': None}, {'status': 200},
                      {'route': 'f' * 32}, {'group': self.group}, {'retry_after': 1}):
            invalid = dict(feedback='refused', receipt=first, **extra)
            self.assertEqual(self.desktop.client.post(ROUTE, json=invalid).status_code, 400)
        self.assertEqual(self.post(diagnostics=True).status_code, 400)
        live = repr(self.owner._receipts)
        summary = self.report(first, signal='refused')
        self.assertEqual(summary, dict(scope='group_listener', status=403, feedback='refused',
                                       window_seconds=1800, listener_retry_after=0, interrupted_reads=1,
                                       reports=dict(incomplete=0, refused=1, unavailable=0)))
        state = repr((summary, self.owner._reports, self.owner._interruptions, self.owner._listener_pauses))
        for marker in (first, another, self.group, self.groups.route_binding(self.group), self.target,
                       self.capability, 'echo.example.test', '127.0.0.1', 'private-fragment', '/ready'):
            self.assertNotIn(marker, live + state)
        self.assertFalse(self.owner._receipts)
        self.assert_visits(4)

    def test_extra_wait_is_enforced_on_unsampled_requests_and_expires(self):
        for index, wait in enumerate((300, 300, 900), start=1):
            summary = self.report(self.receipt(), wait=wait)
            self.assertEqual(summary['reports']['incomplete'], index)
            self.assertEqual(summary['listener_retry_after'], 900 if index == 3 else 0)
            self.paused(wait)
            self.clock.now += 300
        self.paused(600)
        for options in (dict(record_har=True), dict(retries=2)):
            attempt = self.post(**options)
            self.assertEqual(attempt.status_code, 429)
            self.assertEqual(attempt.headers['Retry-After'], '600')
        self.clock.now += 599.75
        self.paused(1)
        self.assert_visits(3)
        self.clock.now += .25
        self.assertEqual(self.post().status_code, 200)
        self.assert_visits(4)
        self.clock.now += 1800
        self.assertEqual(self.report(self.receipt())['reports']['incomplete'], 1)

    def test_scoped_script_cannot_use_receipt_as_authentication(self):
        auth = {'X-Workbench-Fetch-Token': self.capability}
        with httpx.Client(base_url=self.desktop.client.base_url, trust_env=False) as client:
            request = dict(self.body, request_receipt=True)
            receipt = client.post(ROUTE, json=request, headers=auth).json()['receipt']
            report = dict(feedback='incomplete', receipt=receipt, diagnostics=True)
            self.assertEqual(client.post(ROUTE, json=report).status_code, 403)
            accepted = client.post(ROUTE, json=report, headers=auth)
            self.assertEqual(accepted.json()['diagnostics']['reports']['incomplete'], 1)
            self.assertNotIn(receipt, accepted.text)
            self.assertNotIn(self.capability, accepted.text)
        self.assert_visits(1)

    def test_late_feedback_does_not_blame_a_replacement_listener(self):
        for _ in range(2):
            self.report(self.receipt())
            self.clock.now += 300
        receipt = self.receipt()
        self.restart_group()
        summary = self.report(receipt, wait=900)
        self.assertEqual(summary['reports']['incomplete'], 3)
        self.paused(300)
        self.assert_visits(3)
        self.clock.now += 300
        summary = self.report(self.receipt(), signal='unavailable')
        self.assertEqual(summary['reports'], dict(unavailable=1, incomplete=0, refused=0))
        self.assert_visits(4)

    def test_longer_origin_deadline_wins_across_listener_change(self):
        for _ in range(2):
            self.report(self.receipt())
            self.clock.now += 300
        receipt = self.receipt()
        self.server.status, self.server.delays = 503, ['1180']
        self.assertEqual(self.post().headers['Retry-After'], '1180')
        summary = self.report(receipt, wait=1180)
        self.assertEqual(summary['listener_retry_after'], 900)
        self.paused(1180)
        self.restart_group()
        self.paused(1180)
        self.assert_visits(4)

    def test_failed_publication_keeps_both_waits_in_memory(self):
        for _ in range(2):
            self.report(self.receipt())
            self.clock.now += 300
        receipt = self.receipt()
        with patch.object(owner_fetch_pause, '_publish', side_effect=OSError('private-marker')):
            result = self.desktop.client.post(ROUTE, json=dict(feedback='incomplete', receipt=receipt))
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.headers['Retry-After'], '900')
        self.assertEqual(result.json(), {'code': 'pause_unavailable'})
        self.paused(900)
        self.restart_group()
        self.paused(300)
        self.assert_visits(3)
