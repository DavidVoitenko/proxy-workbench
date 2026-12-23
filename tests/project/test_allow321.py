"""Offline recovery after the owner has switched to a third approved network."""
import json
import unittest
from unittest.mock import patch

import httpx

from tests.project import test_allowlist211 as manual
from tests.project import test_allowlist_poll193 as poll
from tests.proxies.providers import test_provider_ip175 as home


THIRD = '192.0.2.4'
APPROVE = home.APPROVE.replace(home.NEW, f'{home.NEW} {THIRD}')
VERIFY = f'VERIFY 71 42 77 {THIRD}\n'
SWITCH = '--after-switch'


class SwitchedRecoveryTests(poll.LostRemoval, unittest.TestCase):
    invoke = home.HomeTests.invoke

    def setUp(self):
        home.HomeTests.setUp(self)
        self.enterContext(patch.object(home.allow, '_ip',
                                      side_effect=lambda ip: ip in (home.OLD, home.NEW, home.OTHER, THIRD)))
        self.snapshot['exclusive_ips'][THIRD] = True
        self.write()

    def interrupt(self):
        self.before = self.lose_reply
        self.assertEqual(self.invoke(phrase=APPROVE)[1]['state'], 'removal_unconfirmed')
        self.before = lambda request: None
        self.pending = self.state()
        self.requests.clear()
        self.sleeps.clear()
        self.current = THIRD

    def verify(self, *args, phrase=VERIFY):
        return self.invoke(SWITCH, *args, mode='--reconcile-ip', apply=False, phrase=phrase)

    def test_only_explicit_standalone_verification_of_a_pending_move(self):
        for mode in ('--recover-add-ip', '--maintain-ip', '--watch-ip', '--revoke-ip'):
            self.assertEqual(self.invoke(SWITCH, mode=mode, apply=False)[1]['error'], 'invalid_arguments')
        for extra in ('--apply', '--verify-on-poll', SWITCH, '--checks=2'):
            self.assertEqual(self.verify(extra)[1]['error'], 'invalid_arguments')
        self.assertEqual(self.verify()[1]['error'], 'no_pending_removal')
        self.prompt.assert_not_called()
        self.assertFalse(self.requests)

    def test_restart_counts_once_and_current_network_gets_no_access_or_poll_credit(self):
        self.interrupt()
        self.assertEqual(self.invoke(mode='--reconcile-ip', apply=False)[1]['error'], 'authorization_changed')
        self.assertEqual(self.invoke(poll.VERIFY)[1]['error'], 'authorization_changed')
        self.requests.clear()
        self.assertEqual(self.verify(), (0, dict(state='verified', remaining=1, authorized_here=False)))
        self.assertEqual(self.verify()[1]['error'], 'no_pending_removal')
        self.assertEqual(self.requests, manual.VERIFY)
        self.assertEqual(self.state()['ids'], [42, 77])
        self.assertNotIn(THIRD, json.dumps(self.state()))
        self.assertEqual(self.rows[1]['ip_address'], home.NEW)
        self.assertEqual(self.invoke(phrase=APPROVE)[1]['error'], 'cancelled')
        resume = APPROVE.replace('42 2', '77 1')
        self.assertEqual(self.invoke(phrase=resume, checks=1), (0, dict(state='pending', remaining=1)))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_manual_choice_must_bind_plan_ids_and_a_different_approved_ip(self):
        self.interrupt()
        for phrase in ('', VERIFY.replace('71', '72'), VERIFY.replace('42', '12'), VERIFY.replace('77', '78'),
                       VERIFY.replace(THIRD, home.OTHER), VERIFY.rstrip() + ' extra\n'):
            self.assertEqual(self.verify(phrase=phrase)[1]['error'], 'cancelled')
        self.assertFalse(self.requests)
        self.assertEqual(self.verify(phrase=VERIFY.replace(THIRD, home.NEW))[1]['error'], 'ip_changed')
        for address in (home.OLD, home.OTHER, home.NEW):
            self.current = address
            self.assertEqual(self.verify()[1]['error'], 'authorization_changed')
        self.assertEqual(self.state(), self.pending)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_switch_during_or_between_attempts_preserves_pending_move(self):
        self.interrupt()

        def change(request):
            if len(self.requests) == 4:
                self.current = home.OLD

        self.before = change
        self.assertEqual(self.verify('--retry-reads=2')[1]['error'], 'state_changed')
        self.assertEqual(self.requests, manual.VERIFY)
        self.requests.clear()
        self.current = THIRD

        def disconnect(request):
            if len(self.requests) == 4:
                self.current = home.OLD
                raise httpx.ReadTimeout(home.KEY)

        self.before = disconnect
        self.assertEqual(self.verify('--retry-reads=2')[1]['error'], 'authorization_changed')
        self.assertEqual(self.requests, manual.VERIFY[:4] + manual.READ)
        self.assertEqual(self.sleeps, [300])
        self.assertEqual(self.state(), self.pending)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
        self.assertEqual(self.verify(phrase=VERIFY.replace(THIRD, home.OLD))[0], 0)

    def test_partial_read_and_rate_limit_require_fresh_manual_choice_on_restart(self):
        self.interrupt()

        def drop_then_limit(request):
            if len(self.requests) == 7:
                raise httpx.ReadError(home.KEY)
            if self.sleeps:
                return httpx.Response(429, headers={'Retry-After': '900'})

        self.before = drop_then_limit
        self.assertEqual(self.verify('--retry-reads=2')[1]['wait_seconds'], 900)
        self.assertEqual(self.requests, manual.VERIFY + manual.VERIFY[:1])
        self.assertEqual(self.state()['pending'], self.pending['pending'])
        self.assertNotIn(THIRD, json.dumps(self.state()))
        self.requests.clear()
        self.now += 60
        self.assertEqual(self.verify()[1]['wait_seconds'], 840)
        self.now += 841
        self.assertEqual(self.verify(phrase='')[1]['error'], 'cancelled')
        self.assertFalse(self.requests)
        self.before = lambda request: None
        self.assertEqual(self.verify()[0], 0)
        self.assertEqual(self.requests, manual.VERIFY)

    def test_exact_list_and_claim_still_required(self):
        self.interrupt()
        for change in (dict(id=78), dict(ip_address=THIRD), dict(last_used_at=home.NOW)):
            with patch.dict(self.rows[1], change):
                self.assertEqual(self.verify()[0], 3)
        self.rows.append(home.row(42, home.OLD))
        self.assertEqual(self.verify()[1]['error'], 'state_changed')
        self.rows.pop()
        self.requests.clear()
        claim, = self.path.parent.glob('*.sync.json')
        claim.write_text('{}')
        self.assertEqual(self.verify()[1]['error'], 'invalid_home_state')
        self.assertFalse(self.requests)
        self.assertEqual(self.state(), self.pending)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
