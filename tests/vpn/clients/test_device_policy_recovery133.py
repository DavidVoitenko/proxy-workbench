"""Loopback desktop restoration keeps the exact approved destinations and rotates delivery."""
from urllib.parse import urlsplit
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.vpn.clients import policy_review as device_policy_review
from proxy_workbench.desktop.updates import version_notice
from tests.vpn import test_vpn_wake_restore as wake


ALLOW = dict(match='service.invalid', action='allow')
BLOCK = dict(match='blocked-policy.invalid', action='block')
OTHER = dict(match='other-policy.invalid', action='allow')
POLICY = dict(schema=1, rules=[ALLOW, BLOCK])


class PolicyRecovery(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        # Real ServerFixture, private session data, offline socket guard and a
        # DesktopHost observer with OS/network and sleep bookkeeping stubbed.
        wake.LoopbackRestoreTests.setUp(self)

    def post(self, action, *, expected=200, **options):
        reply = self.client.post(wake.URL, json=dict(action=action, **options))
        self.assertEqual(reply.status_code, expected)
        self.assertIn('no-store', reply.headers['cache-control'])
        if action in ('status', 'restore-status') or expected != 200:
            for marker in (ALLOW['match'], BLOCK['match'], OTHER['match'], wake.HOST, wake.USER,
                           wake.SECRET, 'pwg_', 'policy_proof', 'destination_digest', str(self.home)):
                self.assertNotIn(marker, reply.text)
        return reply.json()

    def interrupt(self, kind):
        options = dict(selection=self.selected, format=kind, confirm=True,
                       include_credentials=False, confirm_credentials=False, destination_policy=POLICY)
        exported = self.post('export', **options)['content'].encode()
        self.assertTrue(device_policy_review.verify(exported, kind, POLICY))
        issued = self.post('issue', minutes=15, **options)
        self.assertEqual(urlsplit(issued['url']).hostname, '127.0.0.1')
        self.assertEqual(self.reader.get(issued['url']).content, exported)
        self.assertTrue(issued['grant']['destination_restricted'])
        self.assertTrue(self.post('status')['devices']['listening'])
        self.observer.native_event('sleep')
        self.assertFalse(self.post('status')['devices']['listening'])
        entry, = self.post('restore-status')['entries']
        self.assertTrue(entry['destination_restricted'])
        self.assertFalse(entry['can_resume'])
        with self.assertRaises(httpx.ConnectError):
            self.reader.get(issued['url'])
        self.observer.native_event('wake')
        self.assertFalse(self.post('status')['devices']['listening'])
        return issued, exported

    def review(self):
        report = self.post('restore-status')
        entry, = report['entries']
        self.assertTrue(entry['can_resume'])
        self.assertTrue(entry['destination_restricted'])
        self.assertFalse(entry['old_subscription_revivable'])
        self.assertEqual(entry['resumable_selection'], self.selected)
        return dict(entry_id=entry['entry_id'], restore_revision=entry['restore_revision'],
                    delivery_revision=report['delivery']['revision'], selection=self.selected,
                    format=entry['format'], minutes=15, confirm=True,
                    include_credentials=False, confirm_credentials=False)

    def restore(self, issued, exported):
        reviewed = self.review()
        restored = self.post('restore-issue', destination_policy=POLICY, **reviewed)
        self.assertFalse(restored['reused_token'])
        self.assertFalse(restored['auto_activated'])
        self.assertNotEqual(restored['grant']['id'], issued['grant']['id'])
        self.assertTrue(restored['grant']['destination_restricted'])
        old, fresh = urlsplit(issued['url']), urlsplit(restored['url'])
        self.assertEqual(fresh.hostname, '127.0.0.1')
        self.assertNotEqual(old.path, fresh.path)
        # Reuse the old token on the active port, independently of port recycling.
        stale = self.reader.get(fresh._replace(path=old.path).geturl())
        self.assertEqual((stale.status_code, stale.content), (404, b''))
        profile = self.reader.get(restored['url'])
        self.assertEqual(profile.status_code, 200)
        self.assertEqual(profile.content, exported)
        self.assertTrue(device_policy_review.verify(profile.content, reviewed['format'], POLICY))
        self.assertFalse(self.post('status')['restore']['has_pending'])
        self.assertEqual(self.post('restore-status')['pending_count'], 0)
        self.post('restore-issue', destination_policy=POLICY, expected=400, **reviewed)
        return restored

    def test_sing_box_restores_only_the_original_rules_after_a_fresh_review(self):
        issued, exported = self.interrupt('sing-box')
        for replacement in (None, [OTHER, BLOCK], [ALLOW, BLOCK, OTHER],
                            [ALLOW, dict(BLOCK, action='allow')], [ALLOW], []):
            with self.subTest(replacement=replacement):
                reviewed = self.review()
                supplied = {} if replacement is None else dict(destination_policy=dict(schema=1, rules=replacement))
                denial = self.post('restore-issue', expected=400, **reviewed, **supplied)
                self.assertEqual(denial['code'], 'invalid_policy')
                replay = self.post('restore-issue', destination_policy=POLICY, expected=400, **reviewed)
                self.assertEqual(replay['code'], 'confirmation_stale')
                self.assertFalse(self.post('status')['devices']['listening'])
        self.restore(issued, exported)

    def test_clash_restores_the_same_profile_under_a_new_token(self):
        issued, exported = self.interrupt('clash')
        replacement = self.restore(issued, exported)
        self.observer.native_event('sleep')
        self.observer.native_event('wake')
        self.assertEqual(self.post('restore-issue', expected=400, **self.review())['code'], 'invalid_policy')
        self.restore(replacement, exported)

    def test_formats_without_destination_rules_cannot_silently_drop_them(self):
        for kind in ('links', 'base64'):
            options = dict(selection=self.selected, format=kind, confirm=True,
                           include_credentials=False, confirm_credentials=False, destination_policy=POLICY)
            self.assertEqual(self.post('export', expected=400, **options)['code'], 'invalid_policy')
            self.assertEqual(self.post('issue', minutes=15, expected=400, **options)['code'], 'invalid_policy')
        self.assertFalse(self.post('status')['devices']['listening'])
