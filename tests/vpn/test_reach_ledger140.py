"""One-time bidirectional receipt tests. No network or personal data."""
from concurrent.futures import ThreadPoolExecutor
import json
import pickle
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import reach
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


class ReachTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.wall = 1_800_000_000.0
        self.mono = 0.0
        self.ledger = reach.Reach(clock=lambda: self.wall, monotonic=lambda: self.mono)

    def denied(self, operation, *args):
        with self.assertRaisesRegex(VpnError, '^denied$') as error:
            operation(*args)
        self.assertEqual(error.exception.code, 'denied')

    def test_round_trip_public_shape_elapsed_and_one_time_delivery(self):
        ledger = self.ledger
        idle = dict(id=None, state='idle', seconds=0, rtt_ms=None)
        self.assertEqual(ledger.status(), idle)
        issued = ledger.issue()
        ticket = issued.pop('ticket')
        self.assertRegex(ticket, r'^[A-Za-z0-9_-]{43}$')
        self.assertRegex(issued['id'], r'^[a-f0-9]{32}$')
        self.assertEqual(issued, dict(id=issued['id'], state='pending', seconds=300, rtt_ms=None))
        self.assertEqual(ledger.status(), issued)
        self.denied(ledger.finish, ticket)
        self.mono = 37
        challenge = ledger.begin(ticket)
        self.assertRegex(challenge, r'^[A-Za-z0-9_-]{43}$')
        self.assertNotEqual(ticket, challenge)
        self.assertEqual(ledger.status(), dict(issued, seconds=20))
        self.denied(ledger.begin, ticket)
        self.denied(ledger.finish, ticket)
        self.mono += .125
        self.assertIsNone(ledger.finish(challenge))
        self.assertEqual(ledger.status(), dict(issued, state='confirmed', rtt_ms=125, seconds=0))
        self.denied(ledger.finish, challenge)
        self.denied(ledger.begin, ticket)
        self.assertEqual(ledger.revoke(issued['id']), dict(issued, state='revoked', seconds=0))
        self.assertEqual(ledger.revoke(issued['id']), ledger.status())
        self.assertIsNone(ledger.clear())
        self.assertEqual(ledger.status(), idle)

    def test_invalid_inputs_cannot_consume_either_step_or_leak_data(self):
        class Text(str):
            pass

        ledger = self.ledger
        issued = ledger.issue()
        invalid = [None, b'a' * 43, 3, True, [], {}, 'b' * 42, '*' * 43, 'я' * 43, 'a' * 44,
                   'a' * 43 + '\n', 'a' * 43, Text(issued['ticket'])]
        for value in invalid:
            self.denied(ledger.begin, value)
            self.denied(ledger.revoke, value)
        self.denied(ledger.revoke, Text(issued['id']))
        self.assertNotIn(issued['ticket'], repr(vars(ledger)) + repr(ledger))
        challenge = ledger.begin(issued['ticket'])
        for value in [*invalid, Text(challenge)]:
            self.denied(ledger.finish, value)
        self.assertNotIn(challenge, repr(vars(ledger)) + json.dumps(ledger.status()))
        with self.assertRaises(TypeError):
            pickle.dumps(ledger)
        ledger.finish(challenge)
        self.assertEqual(ledger.status()['rtt_ms'], 0)

    def test_exact_deadlines_cannot_be_extended_by_begin_or_time_correction(self):
        ledger = self.ledger
        first = ledger.issue()
        self.mono += 300
        self.wall -= 800
        self.denied(ledger.begin, first['ticket'])
        self.assertEqual(ledger.status()['state'], 'expired')

        second = ledger.issue()
        self.wall += 299
        challenge = ledger.begin(second['ticket'])
        self.assertEqual(ledger.status()['seconds'], 1)
        self.wall -= 299
        self.mono += 1
        self.denied(ledger.finish, challenge)
        self.assertEqual(ledger.status()['state'], 'expired')

        challenge = ledger.begin(ledger.issue()['ticket'])
        self.mono += 20
        self.denied(ledger.finish, challenge)
        self.assertEqual(ledger.status()['state'], 'expired')

        challenge = ledger.begin(ledger.issue()['ticket'])
        self.wall += 10
        self.mono += .25
        ledger.finish(challenge)
        self.assertEqual(ledger.status()['rtt_ms'], 250)

    def test_frequent_polling_with_frozen_wall_time_never_extends_a_deadline(self):
        ticket = self.ledger.issue()['ticket']
        for step in range(1, 3001):
            self.mono = step / 10
            self.ledger.status()
        self.denied(self.ledger.begin, ticket)
        challenge = self.ledger.begin(self.ledger.issue()['ticket'])
        for step in range(1, 201):
            self.mono = 300 + step / 10
            self.ledger.status()
        self.denied(self.ledger.finish, challenge)

    def test_bad_clock_fails_closed_and_old_challenge_cannot_resume(self):
        ledger = self.ledger
        for bad in (float('nan'), float('inf'), True, None, '0', 10**500):
            challenge = ledger.begin(ledger.issue()['ticket'])
            old = self.wall
            self.wall = bad
            self.denied(ledger.finish, challenge)
            self.wall = old
            self.denied(ledger.finish, challenge)
            self.assertEqual(ledger.status()['state'], 'expired')
        self.mono = 1
        challenge = ledger.begin(ledger.issue()['ticket'])
        self.mono = 0
        self.denied(ledger.finish, challenge)
        self.assertEqual(ledger.status()['state'], 'expired')
        active = ledger.issue()
        with patch.object(ledger, '_clock', side_effect=ValueError('private message')):
            self.denied(ledger.status)
            self.assertEqual(ledger.revoke(active['id'])['state'], 'revoked')
            ledger.clear()

    def test_new_issue_invalidates_pending_tickets_and_old_revokes(self):
        old = self.ledger.issue()
        new = self.ledger.issue()
        self.denied(self.ledger.begin, old['ticket'])
        self.denied(self.ledger.revoke, old['id'])
        self.assertEqual(self.ledger.status()['id'], new['id'])
        self.ledger.finish(self.ledger.begin(new['ticket']))
        self.assertEqual(self.ledger.status()['state'], 'confirmed')

    def test_concurrent_requests_have_one_successful_begin_and_finish(self):
        def race(operation, value):
            barrier = threading.Barrier(6)

            def worker():
                barrier.wait(timeout=5)
                try:
                    return True, operation(value)
                except VpnError as exc:
                    self.assertEqual(exc.code, 'denied')
                    return False, None

            with ThreadPoolExecutor(max_workers=6) as pool:
                results = [pool.submit(worker) for _ in range(6)]
                winners = [v for won, v in (r.result(timeout=5) for r in results) if won]
            self.assertEqual(len(winners), 1)
            return winners[0]

        challenge = race(self.ledger.begin, self.ledger.issue()['ticket'])
        self.assertIsNone(race(self.ledger.finish, challenge))
        self.assertEqual(self.ledger.status()['state'], 'confirmed')

    def test_inflight_finish_loses_to_revoke_clear_or_reissue(self):
        ledger = self.ledger
        original = reach._digest
        for action in ('revoke', 'clear', 'issue'):
            issued = ledger.issue()
            challenge = ledger.begin(issued['ticket'])
            ready, resume = threading.Event(), threading.Event()

            def delayed(role, value):
                digest = original(role, value)
                if value == challenge:
                    ready.set()
                    self.assertTrue(resume.wait(5))
                return digest

            with patch.object(reach, '_digest', delayed), ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(ledger.finish, challenge)
                self.assertTrue(ready.wait(5))
                if action == 'revoke':
                    ledger.revoke(issued['id'])
                else:
                    getattr(ledger, action)()
                state = ledger.status()
                resume.set()
                self.denied(future.result, 5)
                self.assertEqual(ledger.status(), state)
                self.assertIsNone(state['rtt_ms'])
