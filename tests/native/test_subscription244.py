"""Loopback HTTPS contract observed in sing-box for Android 1.14.10.

The native client and timer run separately in the disposable Android lab.
This test requires neither an APK nor an Android device.
"""
import unittest
from urllib.parse import urlsplit

from tests.project import test_mobileclient215 as fixture
from tests.proxies.own.test_country_export_flow134 import HOSTS


class RemoteSingBox(fixture._Subscription, unittest.TestCase):
    def read(self, url, expected, hours, headers=None):
        reply = self.remote.get(url, headers=headers)
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.headers['content-type'], 'application/json')
        self.assertEqual(reply.headers['profile-title'], 'Proxy Workbench')
        self.assertEqual(reply.headers['profile-update-interval'], str(hours))
        self.assertEqual(int(reply.headers['content-length']), len(reply.content))
        self.assertNotIn('content-encoding', reply.headers)
        selector, *exits = reply.json()['outbounds']
        self.assertCountEqual([row['server'] for row in exits], expected)
        self.assertEqual(selector['outbounds'], [row['tag'] for row in exits])
        self.assertIn(selector['default'], selector['outbounds'])
        for row in exits:
            self.assertEqual((row['type'], row['server_port']), ('http', 8080))
            self.assertEqual(row['tls'], dict(enabled=True, insecure=False, server_name=row['server']))
            self.assertFalse({'username', 'password'} & row.keys())
        return reply.content

    def test_page_check_create_update_and_revoked_update(self):
        _, control = self.activate(format='sing-box')
        invitation = self.post('invite', **dict(self.options, format='sing-box'), confirm_share=True)
        key = invitation['grant']['id']
        claim = self.claim(urlsplit(invitation['invitation']).fragment)
        self.assertEqual(claim.status_code, 200)
        url = claim.json()['url']
        checked = self.read(url, HOSTS[:2], 1, {
            'X-PWB-Invite-Check': '1', 'If-Match': claim.json()['snapshot']['profile'],
            'X-PWB-Refresh': 'start ' + 'a' * 32,
        })
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'waiting')
        original = self.read(url, HOSTS[:2], 1)
        self.assertEqual(original, checked)
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'sent')

        self.narrow(key)
        # SFA's Update button sends an unconditional GET even on an unchanged file.
        updated = self.read(url, HOSTS[1:2], 4)
        self.assertFalse(self.panel(key)['pending'])
        self.assertEqual(self.read(url, HOSTS[1:2], 4), updated)
        self.post('revoke', id=key, confirm=True)
        denied = self.remote.get(url)
        self.assertEqual((denied.status_code, denied.content), (404, b''))
        for name in ('etag', 'profile-title', 'profile-update-interval', 'announce'):
            self.assertNotIn(name, denied.headers)
        self.assertEqual(self.read(control, HOSTS[:2], 1), original)

    def test_omitted_exit_still_needs_a_fresh_check(self):
        self.activate()  # Keep HTTPS up so the refusal must come from the listener.
        key, url = self.activate(format='sing-box')
        self.narrow(key)
        self.read(url, HOSTS[1:2], 4)
        # The owner removed exit 0 from the file, but the original approval still includes it.
        self.record(0, 'DE', age=901)
        denied = self.remote.get(url)
        self.assertEqual((denied.status_code, denied.content), (404, b''))
        self.record(0, 'DE', age=1)
        self.assertEqual(self.remote.get(url).status_code, 404)
