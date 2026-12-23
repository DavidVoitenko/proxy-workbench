"""Loopback policy subscriptions must not survive a failed delivery-journal write."""

import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.grants import GrantStore
from tests.vpn import test_vpn_wake_restore as wake


class PolicyIssueFailureTests(unittest.TestCase):
    setUp = wake.LoopbackRestoreTests.setUp
    post = wake.LoopbackRestoreTests.post

    def request(self):
        return dict(action='issue', confirm=True, selection=self.selected, format='sing-box', minutes=15,
                    include_credentials=False, confirm_credentials=False,
                    destination_policy=dict(schema=1, rules=[dict(match='private-site.invalid', action='allow')]))

    def failed_issue(self, body):
        # Capture the actual internal URL before the journal write fails. The
        # HTTP client must never receive it, and even a holder cannot use it.
        preview = self.app.vpn_preview
        issue = preview.subscriptions.issue
        created = []

        def capture(*args, **kwargs):
            result = issue(*args, **kwargs)
            created.append(result)
            return result

        with (patch.object(preview.subscriptions, 'issue', side_effect=capture),
                patch.object(preview.restore, 'track_issued', side_effect=VpnError('selection_changed')) as write):
            reply = self.client.post(wake.URL, json=body)
        self.assertIn(reply.status_code, (400, 409))
        self.assertIn('no-store', reply.headers['cache-control'])
        write.assert_called_once()
        self.assertEqual(len(created), 1)
        self.assertIs(created[0]['grant']['destination_restricted'], True)
        for marker in ('pwg_', 'private-site.invalid', wake.USER, wake.SECRET, wake.HOST):
            self.assertNotIn(marker, reply.text)
        return created[0]

    def assert_revoked(self, issued):
        try:
            response = self.reader.get(issued['url'])
        except httpx.ConnectError:
            pass  # The last listener may have closed.
        else:
            self.assertEqual(response.status_code, 404)
        key = issued['grant']['id']
        status = GrantStore(self.home, read_only=True).status()
        row, = [item for item in status['grants'] if item['id'] == key]
        self.assertEqual(row['state'], 'revoked')
        served = self.post(dict(action='status')).json()['devices']['served']
        self.assertNotIn(key, [item['grant']['id'] for item in served])

    def test_failed_track_issued_revokes_only_the_unpublished_subscription(self):
        active = self.post(self.request()).json()
        failed = self.failed_issue(self.request())
        self.assert_revoked(failed)
        self.assertEqual(self.reader.get(active['url']).status_code, 200)
        self.assertEqual(GrantStore(self.home, read_only=True).status()['active'], 1)

    def test_failed_complete_issue_leaves_both_old_and_replacement_tokens_revoked(self):
        old = self.post(self.request()).json()
        self.assertEqual(self.reader.get(old['url']).status_code, 200)
        self.observer.native_event('sleep')
        self.observer.native_event('wake')
        report = self.post(dict(action='restore-status')).json()
        entry, = report['entries']
        self.assertTrue(entry['can_resume'])
        restore = dict(self.request(), action='restore-issue', entry_id=entry['entry_id'],
                       restore_revision=entry['restore_revision'], delivery_revision=report['delivery']['revision'])
        failed = self.failed_issue(restore)
        self.assertNotEqual(old['grant']['id'], failed['grant']['id'])
        self.assert_revoked(old)
        self.assert_revoked(failed)
        self.assertEqual(GrantStore(self.home, read_only=True).status()['active'], 0)
        self.assertIn(self.client.post(wake.URL, json=restore).status_code, (400, 409))
        reviewed = self.post(dict(action='restore-status')).json()
        renewed, = reviewed['entries']
        self.assertTrue(renewed['destination_restricted'] and renewed['can_resume'])
        self.assertNotEqual(renewed['restore_revision'], entry['restore_revision'])
        replacement = self.post(dict(restore, restore_revision=renewed['restore_revision'])).json()
        self.assertEqual(self.reader.get(replacement['url']).status_code, 200)
        self.assert_revoked(failed)
        self.assertEqual(GrantStore(self.home, read_only=True).status()['active'], 1)
