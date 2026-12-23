"""Replay the FlClash Android subscription requests on loopback, without an APK."""
import unittest
from urllib.parse import urlsplit

from tests.project import test_mobileclient215 as fixture
from tests.proxies.own.test_country_export_flow134 import HOSTS


class FlClashSubscription(fixture._Subscription, unittest.TestCase):
    def read_profile(self, url, expected, hours):
        response = self.remote.get(url, headers={'Accept-Encoding': 'gzip'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['content-type'], 'application/yaml')
        self.assertEqual(response.headers['profile-update-interval'], str(hours))
        self.assertIn('no-store', response.headers['cache-control'])
        self.assertNotIn('content-encoding', response.headers)
        self.assertEqual(int(response.headers['content-length']), len(response.content))
        profile = response.json()
        exits = profile['proxies']
        self.assertCountEqual([row['server'] for row in exits], expected)
        self.assertNotIn('proxy-providers', profile)
        self.assertNotIn('pwg_', response.text)
        self.assertEqual(profile['proxy-groups'], [
            {'type': 'select', 'name': 'Personal', 'proxies': [row['name'] for row in exits]},
        ])
        self.assertEqual(profile['rules'], ['NETWORK,UDP,REJECT', 'MATCH,Personal'])
        self.assertIs(profile['allow-lan'], False)
        for row in exits:
            self.assertEqual((row['type'], row['port']), ('http', 8080))
            self.assertIs(row['tls'], True)
            self.assertIs(row['skip-cert-verify'], False)
            self.assertFalse({'username', 'password'} & row.keys())
        return response.content

    def test_remote_profile_on_one_url_until_revocation(self):
        _, other = self.activate()  # Keep the HTTPS listener running after revocation.
        issued = self.post('invite', **self.options, confirm_share=True)
        key = issued['grant']['id']
        claimed = self.claim(urlsplit(issued['invitation']).fragment).json()
        self.assertEqual(claimed['kind'], 'clash')
        url = claimed['url']
        page_headers = {
            'X-PWB-Invite-Check': '1', 'If-Match': claimed['snapshot']['profile'],
            'X-PWB-Refresh': 'start ' + 'a' * 32,
        }
        checked = self.remote.get(url, headers=page_headers)
        self.assertEqual(checked.status_code, 200)
        self.assertEqual(checked.headers['etag'], claimed['snapshot']['profile'])
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'waiting')
        self.assertEqual(self.read_profile(url, HOSTS[:2], 1), checked.content)
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'sent')
        self.narrow(key)
        # The original page still requires the activation copy. A native Update
        # requests the current file independently, without the page validator.
        page_headers['X-PWB-Refresh'] = 'start ' + 'b' * 32
        stale = self.remote.get(url, headers=page_headers)
        self.assertEqual((stale.status_code, stale.content), (404, b''))
        self.assertTrue(self.panel(key)['pending'])
        updated = self.read_profile(url, HOSTS[1:2], 4)
        self.assertFalse(self.panel(key)['pending'])
        self.assertEqual(self.read_profile(url, HOSTS[1:2], 4), updated)
        self.post('revoke', id=key, confirm=True)
        denied = self.remote.get(url)
        self.assertEqual((denied.status_code, denied.content), (404, b''))
        for name in ('etag', 'profile-title', 'profile-update-interval', 'announce', 'subscription-userinfo'):
            self.assertNotIn(name, denied.headers)
        self.assertEqual(self.read_profile(other, HOSTS[:2], 1), checked.content)
