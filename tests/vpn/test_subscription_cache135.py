"""Private, grant-local reuse after fresh loopback authorization and resolution."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.sharing import server as sub
from proxy_workbench.vpn.exits import Exit
from tests.vpn.sharing import test_vpn_subscription as fixture


class ProfileReuse(unittest.TestCase):
    setUp = fixture.SubscriptionTests.setUp
    make = fixture.SubscriptionTests.make
    issue = fixture.SubscriptionTests.issue
    request = fixture.SubscriptionTests.request
    record = fixture.SubscriptionTests.record

    def test_exact_repeat_still_resolves_authorizes_and_rechecks_policy(self):
        rules = dict(schema=1, rules=[dict(match='allowed.invalid', action='allow')])
        issued = self.issue(include_credentials=True, confirm_credentials=True, destination_policy=rules)
        served, = self.subs._served.values()
        url = issued['url']
        with patch.object(vpn_core, '_encode', wraps=vpn_core._encode) as render, \
                patch.object(vpn_devices, 'verify_restricted_profile', wraps=vpn_devices.verify_restricted_profile) as verify, \
                patch.object(self.subs._pool, 'resolve', wraps=self.subs._pool.resolve) as resolve:
            first = self.request(url)
            self.assertEqual(first[0], 200)
            self.assertEqual(self.request(url)[2], first[2])
            self.assertEqual((render.call_count, verify.call_count, resolve.call_count), (1, 2, 2))
        self.assertEqual(self.subs.status()['served'][0]['grant']['uses'], 2)
        self.assertTrue(all(type(part) is bytes for part in served.sealed))
        encrypted = b''.join(served.sealed)
        public = json.dumps(self.subs.status()).encode()
        for marker in (first[2], url.rsplit('/', 1)[1].encode(), b'allowed.invalid', fixture.HOST.encode(),
                       *(value.encode() for value in fixture.SECRETS)):
            self.assertNotIn(marker, encrypted)
            self.assertNotIn(marker, public)
        self.subs.renew(issued['grant']['id'], ttl=120, confirm=True)
        self.assertIsNone(served.sealed)
        self.assertEqual(self.request(url)[2], first[2])
        self.subs.revoke(issued['grant']['id'])
        self.assertIsNone(served.sealed)
        self.assertEqual(self.request(url)[0], 404)

    def test_same_exit_id_password_change_replaces_only_the_last_profile(self):
        url = self.issue(include_credentials=True, confirm_credentials=True)['url']
        resolve = self.subs._pool.resolve

        def changed():
            exits = resolve()
            original = exits[0]
            updated = Exit(replace(original.entry, password='updated-only'), original.source)
            self.assertEqual(updated.id, original.id)
            return [updated, *exits[1:]]

        with patch.object(vpn_core, '_encode', wraps=vpn_core._encode) as render:
            first = self.request(url)
            self.assertEqual(first[0], 200)
            with patch.object(self.subs._pool, 'resolve', changed):
                second = self.request(url)
                self.assertEqual(second[0], 200)
                self.assertIn(b'updated-only', second[2])
                self.assertNotIn(b'updated-only', first[2])
                self.assertEqual(self.request(url)[2], second[2])
            self.assertEqual(self.request(url)[2], first[2])
            self.assertEqual(render.call_count, 3)

    def test_corrupted_ciphertext_is_denied_and_unserved(self):
        url = self.issue(kind='links', include_credentials=True, confirm_credentials=True)['url']
        served, = self.subs._served.values()
        self.assertEqual(self.request(url)[0], 200)
        binding, nonce, body = served.sealed
        served.sealed = binding, nonce, bytes([body[0] ^ 1]) + body[1:]
        status, _, reply = self.request(url)
        self.assertEqual((status, reply), (404, b''))
        self.assertIsNone(served.sealed)
        self.assertFalse(self.subs.status()['served'])

    def test_no_replay_after_revocation_while_a_warm_request_is_in_the_vault(self):
        issued = self.issue(kind='clash')
        served, = self.subs._served.values()
        self.assertEqual(self.request(issued['url'])[0], 200)
        self.assertIsNotNone(served.sealed)
        started, resume = threading.Event(), threading.Event()
        resolve = self.subs._pool.resolve

        def wait():
            result = resolve()
            started.set()
            if not resume.wait(4):
                raise AssertionError('test did not release approval')
            return result

        with patch.object(self.subs._pool, 'resolve', wait), ThreadPoolExecutor(max_workers=2) as pool:
            pending = pool.submit(self.request, issued['url'])
            try:
                self.assertTrue(started.wait(2))
                pool.submit(self.subs.revoke, issued['grant']['id']).result(timeout=2)
                self.assertIsNone(served.sealed)
            finally:
                resume.set()
            status, _, body = pending.result(timeout=3)
            self.assertEqual((status, body), (404, b''))
        self.assertIsNone(served.sealed)

    def test_large_profile_is_delivered_without_retention_and_close_clears_slot(self):
        url = self.issue(kind='base64')['url']
        served, = self.subs._served.values()
        with patch.object(sub, '_MAX_SEALED_PROFILE', 1):
            first = self.request(url)
            self.assertEqual(first[0], 200)
            self.assertIsNone(served.sealed)
        self.assertEqual(self.request(url)[2], first[2])
        self.assertIsNotNone(served.sealed)
        self.subs.close()
        self.assertIsNone(served.sealed)
