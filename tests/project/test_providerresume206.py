"""Approved home networks alternating during a live CLI run. Offline clock and wire."""
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.providers import test_provider_ip175 as home


STABLE = '--stable-polls'
APPROVE = home.APPROVE.rstrip() + ' STABLE 3\n'


class StablePollTests(unittest.TestCase):
    setUp = home.HomeTests.setUp
    respond = home.HomeTests.respond
    write = home.HomeTests.write
    wait = home.HomeTests.wait
    invoke = home.HomeTests.invoke

    def test_only_home_maintenance_and_explicit_count_accepted(self):
        for value in ('0', '2', '11', '3.2'):
            self.assertEqual(self.invoke(STABLE, value)[1]['error'], 'invalid_arguments')
        for mode in ('--watch-ip', '--revoke-ip', '--reconcile-ip', '--recover-add-ip'):
            self.assertEqual(self.invoke(STABLE, '3', mode=mode, apply=False)[1]['error'], 'invalid_arguments')
        self.assertEqual(self.invoke(STABLE, '3', mode='--sync-ip')[1]['error'], 'invalid_arguments')
        self.assertEqual(self.invoke(STABLE, '3', STABLE, '3')[1]['error'], 'invalid_arguments')
        self.prompt.assert_not_called()
        self.assertEqual(self.invoke(STABLE, '10', apply=False), (0, {'state': 'preview'}))
        self.assertEqual(self.invoke(STABLE, '3')[1]['error'], 'cancelled')
        self.assertEqual(self.invoke(STABLE, '4', phrase=APPROVE)[1]['error'], 'cancelled')
        self.assertEqual(self.invoke(phrase=APPROVE)[1]['error'], 'cancelled')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
        self.assertFalse(self.writes)

    def test_flap_then_stable_and_return_each_need_three_fresh_polls(self):
        addresses = [home.NEW, home.NEW, home.OLD, home.NEW, home.NEW, home.NEW,
                     home.OLD, home.OLD, home.OLD]

        def switch():
            n = len(self.sleeps)
            self.assertEqual(self.writes, [] if n < 6 else [home.ADD, home.REMOVE])
            self.current = addresses[n]

        self.after = switch
        self.assertEqual(self.invoke(STABLE, '3', phrase=APPROVE, checks=12),
                         (0, dict(state='verified', remaining=0)))
        self.assertEqual(self.sleeps, [60] * 8)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE, home.ADD, ('DELETE', home.AUTH + '77/')])
        self.assertEqual(self.rows[1]['ip_address'], home.OLD)

    def test_another_approved_destination_restarts_at_one_and_restart_forgets_count(self):
        third = '192.0.2.4'
        ips = {home.OLD: True, home.NEW: True, third: True}
        self.write(exclusive_ips=ips)
        phrase = APPROVE.replace(home.NEW, f'{home.NEW} {third}')
        self.after = lambda: setattr(self, 'current', third)
        with patch.object(home.allow, '_ip', side_effect=lambda ip: ip in ips or ip == home.OTHER):
            self.assertEqual(self.invoke(STABLE, '3', phrase=phrase),
                             (0, dict(state='pending', matches=1, required=3, remaining=2)))
            self.assertEqual(self.invoke(STABLE, '3', phrase=phrase),
                             (0, dict(state='pending', matches=2, required=3, remaining=2)))
            self.assertFalse(self.writes)
            self.assertFalse(list(self.path.parent.glob('*.sync.json')))
            self.assertEqual(self.invoke(STABLE, '3', phrase=phrase, checks=3),
                             (0, dict(state='verified', remaining=1)))
        self.assertEqual(self.rows[1]['ip_address'], third)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])

    def test_only_approved_address_changes_can_reset(self):
        self.after = lambda: setattr(self, 'current', home.OTHER)
        self.assertEqual(self.invoke(STABLE, '3', phrase=APPROVE)[1]['error'], 'ip_changed')
        self.current = home.NEW

        def drift():
            self.rows[1]['last_used_at'] = home.NOW
            self.current = home.OLD

        self.after = drift
        self.assertEqual(self.invoke(STABLE, '3', phrase=APPROVE)[1]['error'], 'state_changed')
        self.assertFalse(self.writes)

    def test_default_still_stops_on_return_and_can_move_after_two_fresh_matches(self):
        self.after = lambda: setattr(self, 'current', home.OLD)
        self.assertEqual(self.invoke(STABLE, '3', phrase=APPROVE), (0, dict(state='monitoring', remaining=2)))
        self.current = home.NEW
        self.assertEqual(self.invoke()[1]['error'], 'state_changed')
        self.assertFalse(self.writes)
        self.after = lambda: None
        self.current = home.NEW
        self.assertEqual(self.invoke(), (0, dict(state='verified', remaining=1)))

    def test_final_recheck_cannot_reset_or_reuse_count(self):
        def switch(request):
            if request.url.path == home.AUTH + '42/':
                self.current = home.OLD

        self.before = switch
        self.assertEqual(self.invoke(STABLE, '3', phrase=APPROVE, checks=6)[1]['error'], 'ip_changed')
        self.assertFalse(self.writes)
        self.assertEqual(self.sleeps, [60, 60])

    def test_lost_removal_verification_never_counts_toward_return(self):
        def lose(request):
            if request.method == 'DELETE':
                self.rows.pop(1)
                raise httpx.ReadTimeout('vendor-secret')

        self.before = lose

        def switch():
            if len(self.sleeps) == 4:
                self.current = home.OLD

        self.after = switch
        self.assertEqual(self.invoke(STABLE, '3', '--verify-on-poll',
                                     phrase=APPROVE.rstrip() + ' VERIFY\n', checks=6),
                         (0, dict(state='pending', matches=2, required=3, remaining=1, reconciled=1)))
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
