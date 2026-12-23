"""One-time in-memory device invitations. No subscriptions or live credentials."""

import base64
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple, replace
import pickle
import threading
import unittest

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from proxy_workbench.vpn.sharing import invites as vpn_invites
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


A, B, C = ('grt_' + char * 24 for char in 'abc')
TOKEN = 'pwg_' + 't' * 43


class InvitationTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.wall, self.mono = 1_800_000_000, 30
        self.book = vpn_invites.Invitations(clock=lambda: self.wall, monotonic=lambda: self.mono)

    def issue(self, grant=A, token=TOKEN, **overrides):
        options = dict(kind='sing-box', expires_at=self.wall + 3600)
        return self.book.create(grant, token, **{**options, **overrides})

    def denied(self, ticket):
        with self.assertRaises(VpnError) as error:
            self.book.claim(ticket)
        self.assertEqual(error.exception.code, 'denied')
        self.assertEqual(str(error.exception), 'denied')
        self.assertIsNone(error.exception.__context__)

    def test_only_ciphertext_stored_and_ticket_lookup_cannot_decrypt_it(self):
        ticket = self.issue()
        self.assertRegex(ticket, r'^inv_[a-zA-Z0-9_-]{43}$')
        self.assertEqual(len(base64.urlsafe_b64decode(ticket[4:] + '=')), 32)
        (digest, row), = self.book._pending.items()
        self.assertFalse(self.book.is_active(A))
        self.assertEqual(len(row.nonce), 12)
        self.assertEqual(len(row.ciphertext), len(TOKEN) + 16)
        for obj in (self.book, row):
            with self.assertRaises(TypeError):
                pickle.dumps(obj)
        stored = repr((self.book, vars(self.book), astuple(row), digest))
        for value in (TOKEN, TOKEN[4:], ticket, ticket[4:]):
            self.assertNotIn(value, stored)
        with self.assertRaises(InvalidTag):
            AESGCM(digest).decrypt(row.nonce, row.ciphertext,
                                   vpn_invites._aad(row.grant_id, row.kind, row.deadline))
        self.assertEqual(self.book.claim(ticket), (A, TOKEN, 'sing-box'))
        self.assertFalse(self.book._pending)
        self.assertTrue(self.book.is_active(A))
        self.denied(ticket)
        self.assertNotIn(TOKEN, repr(vars(self.book)))

    def test_concurrent_claim_has_exactly_one_winner(self):
        ticket = self.issue()
        barrier = threading.Barrier(12, timeout=5)

        def claim(_):
            barrier.wait()
            try:
                return self.book.claim(ticket)
            except VpnError as error:
                return error.code

        with ThreadPoolExecutor(max_workers=12) as workers:
            results = list(workers.map(claim, range(12)))
        self.assertEqual(results.count((A, TOKEN, 'sing-box')), 1)
        self.assertEqual(results.count('denied'), 11)
        self.assertTrue(self.book.is_active(A))
        self.book.revoke(A)
        self.assertFalse(self.book.is_active(A))
        self.denied(ticket)

    def test_malformed_tickets_and_corrupt_metadata_never_activate(self):
        ticket = self.issue()
        for bad in (None, '', 1, [], TOKEN, ticket.encode(), ticket + '\n', ticket[:-1], 'inv_' + 'a' * 43):
            self.denied(bad)
        (digest, row), = self.book._pending.items()
        for change in (dict(kind='clash'), dict(grant_id=B), dict(deadline=row.deadline + 1),
                       dict(ciphertext=row.ciphertext[:-1] + bytes([row.ciphertext[-1] ^ 1]))):
            self.book._pending[digest] = replace(row, **change)
            self.denied(ticket)
            self.assertFalse(self.book.is_active(A))
            self.assertFalse(self.book.is_active(B))

    def test_sweep_only_returns_pending_grants_once_and_never_extends_on_rollback(self):
        first = self.issue(expires_at=self.wall + 30)
        second = self.issue(B)
        third = self.issue(C, minutes=1)
        self.assertEqual(self.book.claim(third), (C, TOKEN, 'sing-box'))
        self.mono += 30
        self.wall -= 3600
        self.denied(first)
        self.assertEqual(self.book.sweep(), (A,))
        self.mono += 569
        self.assertEqual(self.book.sweep(), ())
        self.mono += 1
        self.denied(second)
        self.assertEqual(self.book.sweep(), (B,))
        self.assertEqual(self.book.sweep(), ())
        self.assertTrue(self.book.is_active(C))

    def test_observed_wall_expiry_cannot_be_undone(self):
        ticket = self.issue(minutes=1)
        self.wall += 60
        self.denied(ticket)
        self.wall -= 60
        self.denied(ticket)
        self.assertEqual(self.book.sweep(), (A,))

    def test_bad_requests_revocation_and_clear_do_not_release_secrets(self):
        for options in (dict(minutes=0), dict(minutes=True), dict(minutes=11), dict(minutes=1.5),
                        dict(expires_at=self.wall), dict(expires_at=float('nan')),
                        dict(kind='invalid'), dict(grant=TOKEN), dict(token='invalid')):
            with self.assertRaises(VpnError) as error:
                self.issue(**options)
            self.assertNotIn(TOKEN, str(error.exception))
        a, b = self.issue(), self.issue(B)
        with self.assertRaises(VpnError):
            self.issue()
        self.book.revoke(A)
        self.denied(a)
        self.book.claim(b)
        with self.assertRaises(VpnError):
            self.issue(B)
        c = self.issue(C)
        self.book.clear()
        self.denied(c)
        self.assertFalse(self.book.is_active(B))
        self.assertEqual(self.book.sweep(), ())
