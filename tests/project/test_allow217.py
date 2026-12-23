"""Bounded GET recovery in the regular approved home polling command."""
import unittest

import httpx

from tests.project import test_allowlist211 as manual
from tests.project import test_allowlist_poll193 as poll
from tests.proxies.providers import test_provider_ip175 as home


class MaintenanceReadTests(poll.LostRemoval, unittest.TestCase):
    setUp = home.HomeTests.setUp
    invoke = home.HomeTests.invoke

    def maintain(self, checks, *, phrase=poll.APPROVE):
        return self.invoke(poll.VERIFY, '--retry-reads=2', phrase=phrase, checks=checks)

    def test_requires_existing_explicit_verify_mode_and_phrases(self):
        for extra in [('--retry-reads=2',), (poll.VERIFY, '--retry-reads=0'),
                      (poll.VERIFY, '--retry-reads=10'), (poll.VERIFY, '--retry-reads=1', '--retry-reads=1')]:
            self.assertEqual(self.invoke(*extra)[1]['error'], 'invalid_arguments')
        self.assertFalse(self.requests)
        self.assertEqual(self.maintain(5, phrase=home.APPROVE)[1]['error'], 'cancelled')
        self.assertFalse(self.writes)

    def test_two_disconnects_consume_polls_and_only_full_get_sequence_counts(self):
        def disconnect(request):
            if home.REMOVE in self.requests and len(self.requests) == self.requests.index(home.REMOVE) + 5:
                raise httpx.RemoteProtocolError(home.KEY)
            self.lose_reply(request)

        self.before = disconnect
        self.assertEqual(self.maintain(4), (0, dict(state='verified', remaining=1, reconciled=1, read_attempts=2)))
        self.assertEqual(self.requests[self.requests.index(home.REMOVE) + 1:], manual.VERIFY[:4] + manual.VERIFY)
        self.assertEqual(self.sleeps, [60] * 3)
        self.assertEqual(self.state()['ids'], [42, 77])
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_checks_cap_retries_and_restart_needs_fresh_consent_for_next_move(self):
        def disconnect(request):
            if home.REMOVE in self.requests and request.method == 'GET':
                raise httpx.ReadError(home.KEY)
            self.lose_reply(request)

        self.before = disconnect
        self.assertEqual(self.maintain(3), (3, dict(state='removal_unconfirmed', error='unavailable',
                                                   remaining=2, read_attempts=1)))
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual(self.state()['ids'], [42])
        self.requests.clear()
        self.assertEqual(self.maintain(3)[1]['error'], 'cancelled')
        self.assertEqual(self.state()['ids'], [42, 77])
        self.assertEqual(self.requests, manual.VERIFY + manual.READ)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_final_list_mismatch_is_not_hidden_by_unreachable_ip_endpoint(self):
        def drift(request):
            if home.REMOVE not in self.requests:
                return
            if request.url.path == home.AUTH:
                return httpx.Response(200, json=dict(count=1, next=None, previous=None, results=self.rows[1:]))
            if request.url.path.endswith('whatsmyip/'):
                raise httpx.ReadTimeout(home.KEY)

        self.before = drift
        self.assertEqual(self.maintain(8)[1]['error'], 'state_changed')
        self.assertEqual(self.requests[-2:], manual.READ[:2])
        self.assertEqual(self.sleeps, [60])
        self.assertEqual(self.state()['ids'], [42])

    def test_retry_limit_and_revocation_during_wait_block_more_requests(self):
        self.before = self.lose_reply
        self.assertEqual(self.maintain(2)[0], 3)
        self.requests.clear()

        def offline(request):
            raise httpx.ConnectError(home.KEY)

        self.before = offline
        self.assertEqual(self.maintain(9)[1]['read_attempts'], 3)
        self.assertEqual(self.requests, manual.READ[:1] * 3)
        self.after = lambda: self.invoke(mode='--revoke-ip', apply=False)
        self.assertEqual(self.maintain(9)[1]['error'], 'revoked')
        self.assertEqual(self.requests, manual.READ[:1] * 4)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_return_move_requires_two_new_polls_and_has_its_own_verification_budget(self):
        def disconnect(request):
            if request.method == 'DELETE':
                self.rows.pop(1)
                raise httpx.ReadTimeout(home.KEY)
            if request.url.path.endswith(('77/', '78/')) and self.rows[1]['id'] != 42:
                if len(self.sleeps) in (2, 6, 7):
                    raise httpx.ReadError(home.KEY)
                return httpx.Response(200, json=self.rows[1])

        def switch():
            if len(self.sleeps) == 4:
                self.assertEqual(self.state()['ids'], [42, 77])
                self.current = home.OLD
            if len(self.sleeps) == 5:
                self.assertEqual(self.writes, [home.ADD, home.REMOVE])

        self.before = disconnect
        self.after = switch
        self.assertEqual(self.maintain(9), (0, dict(state='verified', remaining=0, reconciled=2, read_attempts=5)))
        self.assertEqual(self.sleeps, [60] * 8)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])
        self.assertEqual(self.state()['ids'], [42, 77, 78])

    def test_rate_limit_on_retry_persists_without_more_reads_or_key_prompts(self):
        def limited(request):
            if len(self.sleeps) == 2:
                raise httpx.ReadError(home.KEY)
            if len(self.sleeps) == 3:
                return httpx.Response(429, headers={'Retry-After': '900'})
            self.lose_reply(request)

        self.before = limited
        self.assertEqual(self.maintain(8)[1]['wait_seconds'], 900)
        self.requests.clear()
        self.now += 60
        self.assertEqual(self.maintain(8)[1]['wait_seconds'], 840)
        self.assertFalse(self.requests)
        self.prompt.assert_called_once()
        self.assertEqual(self.state()['ids'], [42])
