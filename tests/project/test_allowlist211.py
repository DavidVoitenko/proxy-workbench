"""Restart interrupted Webshare removal checks over an offline wire and clock."""
import json
import unittest
from unittest.mock import patch

import httpx

from tests.project import test_allowlist_reconcile183 as prior
from tests.proxies.providers import test_provider_ip175 as home


RETRY = '--retry-reads'
READ = [('GET', path) for path in (home.fixture.PLAN, home.AUTH, home.AUTH + 'whatsmyip/')]
VERIFY = READ + [('GET', home.AUTH + '77/')] + READ


class RetryReadTests(unittest.TestCase):
    setUp = home.HomeTests.setUp
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait
    invoke = home.HomeTests.invoke
    reconcile = prior.ReconcileTests.reconcile

    def interrupt(self):
        prior.ReconcileTests.interrupt(self)
        self.requests.clear()
        self.sleeps.clear()

    def test_explicit_and_bounded_only_for_read_only_reconciliation(self):
        for extra in (('0',), ('10',), ('1', RETRY, '1'), ('1', '--apply'), ('1', '--checks=2'),
                      ('1', '--interval=59'), ('1', '--interval=86401'), ('1', '--verify-on-poll')):
            self.assertEqual(self.reconcile(RETRY, *extra)[1]['error'], 'invalid_arguments')
        for mode in ('--recover-add-ip', '--maintain-ip', '--watch-ip', '--revoke-ip'):
            self.assertEqual(self.invoke(RETRY, '2', mode=mode, apply=False)[1]['error'], 'invalid_arguments')
        self.assertEqual(self.reconcile(RETRY, '9')[1]['error'], 'no_pending_removal')
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)

    def test_partial_checks_discarded_then_full_verification_commits_once(self):
        self.interrupt()

        def drop(request):
            if len(self.requests) == 7:
                raise httpx.ReadTimeout(home.KEY)
            if len(self.requests) == 11:
                raise httpx.ReadError('vendor-secret')

        self.before = drop
        self.after = lambda: self.assertEqual(self.state.read_bytes(), self.pending)
        self.assertEqual(self.reconcile(RETRY, '2', '--interval=60'),
                         (0, dict(state='verified', remaining=1, read_attempts=3)))
        self.assertEqual(self.requests, VERIFY + VERIFY[:4] + VERIFY)
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual(json.loads(self.state.read_bytes())['ids'], [42, 77])
        self.assertEqual(self.reconcile(RETRY, '2')[1]['error'], 'no_pending_removal')
        self.assertEqual(self.prompt.call_count, 2)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_exhaustion_preserves_checkpoint_for_restart_and_default_is_one_check(self):
        self.interrupt()

        def offline(request):
            raise httpx.ConnectError(home.KEY)

        self.before = offline
        self.assertEqual(self.reconcile()[0], 3)
        self.assertFalse(self.sleeps)
        self.assertEqual(self.reconcile(RETRY, '1'),
                         (3, dict(state='removal_unconfirmed', error='unavailable', remaining=2, read_attempts=2)))
        self.assertEqual(self.sleeps, [300])
        self.assertEqual(self.requests, VERIFY[:1] * 3)
        self.assertEqual(self.state.read_bytes(), self.pending)
        self.before = lambda request: None
        self.assertEqual(self.reconcile(), (0, dict(state='verified', remaining=1)))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_second_list_drift_stops_before_a_further_connection_loss(self):
        self.interrupt()

        def drift(request):
            if len(self.requests) == 6:
                self.rows[0]['last_used_at'] = home.NOW
            if len(self.requests) == 7:
                raise httpx.ReadError(home.KEY)

        self.before = drift
        self.assertEqual(self.reconcile(RETRY, '2')[1]['error'], 'state_changed')
        self.assertEqual(self.requests, VERIFY[:6])
        self.assertFalse(self.sleeps)
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_rate_limit_during_retry_stops_and_persists(self):
        self.interrupt()

        def limited(request):
            if not self.sleeps:
                raise httpx.ReadError(home.KEY)
            return httpx.Response(429, headers={'Retry-After': '900'})

        self.before = limited
        self.assertEqual(self.reconcile(RETRY, '3')[1]['wait_seconds'], 900)
        self.now += 60
        self.assertEqual(self.reconcile(RETRY, '3')[1]['wait_seconds'], 840)
        self.assertEqual(self.requests, VERIFY[:1] * 2)
        self.assertEqual(self.sleeps, [300])
        self.assertEqual(json.loads(self.state.read_bytes())['pending'], json.loads(self.pending)['pending'])

    def test_no_retry_past_expiry_or_after_revocation_while_waiting(self):
        self.interrupt()

        def offline(request):
            raise httpx.ReadTimeout(home.KEY)

        self.before = offline
        self.now = home.allow._time(home.UNTIL) - 120
        self.assertEqual(self.reconcile(RETRY, '1')[1]['error'], 'stale_snapshot')
        self.assertFalse(self.sleeps)
        self.after = lambda: self.invoke(mode='--revoke-ip', apply=False)
        self.assertEqual(self.reconcile(RETRY, '1', '--interval=60')[1]['error'], 'revoked')
        self.assertEqual(self.requests, VERIFY[:1] * 2)
        self.assertEqual(self.sleeps, [60])
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_local_commit_failure_never_retries_and_can_be_rechecked_on_restart(self):
        self.interrupt()
        with patch.object(home.allow.os, 'replace', side_effect=OSError('vendor-secret')):
            self.assertEqual(self.reconcile(RETRY, '3')[0], 3)
        self.assertEqual(self.state.read_bytes(), self.pending)
        self.assertEqual(self.requests, VERIFY)
        self.assertFalse(self.sleeps)
        self.assertEqual(self.reconcile(RETRY, '1'), (0, dict(state='verified', remaining=1, read_attempts=1)))
        self.assertEqual(self.requests, VERIFY * 2)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
