"""One read-only grant lookup per listener check, including restricted v2 stores."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import listener_usage
from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.sharing import test_vpn_grants as fixture


class ListenerSnapshot(unittest.TestCase):
    setUp = fixture.GrantTests.setUp
    key = tuple(fixture.A[k] for k in ('id', 'revision', 'storage'))

    def issue(self, policy=None, selection=(fixture.A,)):
        grant = self.store.issue(list(selection), available=fixture.LIVE, ttl=60,
                                 destination_policy=policy, confirm=True)
        return grant.grant['id']

    def read(self, device, key=None):
        return listener_usage._grant_snapshot(self.data, (device, key or self.key), clock=self.clock)

    def test_one_open_for_plain_and_restricted_and_no_stale_decisions(self):
        old = self.issue()
        restricted = dict(schema=1, rules=[])
        self.assertEqual(self.store.listener_snapshot(old, self.key), (self.clock() + 60, None))
        self.assertEqual(self.read(old), (self.clock() + 60, None, (0, None)))
        for device, policy in ((self.issue(restricted), restricted), (old, None)):
            with self.subTest(policy=policy):
                with patch.object(sqlite3, 'connect', wraps=sqlite3.connect) as connect:
                    self.assertEqual(self.read(device), (self.clock() + 60, policy, (0, None)))
                connect.assert_called_once()
                self.assertTrue(connect.call_args.args[0].endswith('?mode=ro'))
        with self.assertRaises(VpnError):
            self.read(old, self.key + ('different-binding',))
        with self.assertRaises(VpnError):
            self.read(self.issue(selection=(fixture.A, fixture.B)))
        self.store.revoke(old)
        with self.assertRaises(VpnError):
            self.read(old)
        current = self.issue(restricted)
        self.clock.advance(-vpn_grants.CLOCK_SKEW - 1)
        with self.assertRaises(VpnError):
            self.read(current)
        self.clock.set(fixture.T0 + 60)
        with self.assertRaises(VpnError):
            self.read(current)

    def test_malformed_verifier_or_policy_never_grants_unrestricted_access(self):
        for policy, value in ((None, b'x' * 31), (dict(schema=1, rules=[]), b'x' * 33),
                              (dict(schema=1, rules=[]), b'x' * 32)):
            device = self.issue(policy)
            with self.store._transaction() as conn:
                conn.execute('UPDATE grants SET verifier=? WHERE id=?', (value, device))
            with self.assertRaises(VpnError):
                self.read(device)
        device = self.issue(dict(schema=1, rules=[]))
        with self.store._transaction() as conn:
            conn.execute('UPDATE grants SET destination_digest=NULL WHERE id=?', (device,))
        with self.assertRaises(VpnError):
            self.read(device)
