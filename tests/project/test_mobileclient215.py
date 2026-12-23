"""Activated Workbench HTTPS subscriptions and opt-in Hiddify Core interoperability."""
import base64
import hashlib
import json
import os
from pathlib import Path
import ssl
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.proxies.own import test_country_export_flow134 as countries
from tests.vpn import test_subscription_client151 as fixture


# Official v6.1.0 hiddify-core-linux-arm64.tar.gz, unpacked executable.
_HIDDIFY = os.environ.get('PROXY_WORKBENCH_TEST_HIDDIFY')
_SHA256 = '00b7227c7c057a6c87c87062380d00797ccf550be320c556f82c44597249544a'
_FORMATS = ('sing-box', 'clash', 'base64')


class _Subscription:
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    record = fixture.SubscriptionClient.record
    setUp = fixture.SubscriptionClient.setUp
    activate = fixture.SubscriptionClient.activate
    compose = fixture.SubscriptionClient.compose
    panel = fixture.SubscriptionClient.panel

    def narrow(self, key):
        row = self.panel(key)
        retained = self.entries[1]['id'][-10:]
        position = row['members'].index(retained) + 1
        self.assertTrue(self.compose(key, row['revision'], [position], 1)['pending'])

    def advance_past_expiry(self, key):
        # Move only the grant store's injected clock. Keep TLS and the OS clock intact.
        expiry = self.panel(key)['expires_at']
        self.enterContext(patch.object(self.preview.subscriptions._store, '_clock', return_value=expiry + 1))


class SubscriptionLifetime(_Subscription, unittest.TestCase):
    def test_expiry_with_latest_validator_keeps_other_device_online(self):
        _, other = self.activate(minutes=90)
        devices = []
        for kind in _FORMATS:
            key, url = self.activate(format=kind, minutes=5)
            first = self.remote.get(url)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.headers['profile-update-interval'], '1')
            self.narrow(key)
            updated = self.remote.get(url, headers={'If-None-Match': first.headers['etag']})
            self.assertEqual(updated.status_code, 200)
            self.assertEqual(updated.headers['profile-update-interval'], '4')
            body = updated.content
            if kind == 'base64':
                body = base64.b64decode(body.removesuffix(b'\n'), validate=True)
            self.assertIn(countries.HOSTS[1].encode(), body)
            self.assertNotIn(countries.HOSTS[0].encode(), body)
            devices.append((key, url, updated.headers['etag']))
        self.advance_past_expiry(devices[-1][0])
        for _, url, tag in devices:
            reply = self.remote.get(url, headers={'If-None-Match': tag})
            self.assertEqual((reply.status_code, reply.content), (404, b''))
            for field in ('etag', 'profile-title', 'profile-update-interval', 'subscription-userinfo', 'announce'):
                self.assertNotIn(field, reply.headers)
        self.assertEqual(self.remote.get(other).status_code, 200)


@unittest.skipUnless(_HIDDIFY, 'requires pinned Hiddify Core in a disposable loopback-only Linux guest')
class HiddifySubscriptions(_Subscription, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if (sys.platform != 'linux' or os.geteuid() == 0 or os.listdir('/sys/class/net') != ['lo']
                or not Path(_HIDDIFY).is_absolute() or Path(_HIDDIFY).is_symlink()):
            raise RuntimeError('Run as an ordinary user in an isolated Linux guest with only loopback')
        with open(_HIDDIFY, 'rb') as binary:
            if hashlib.file_digest(binary, 'sha256').hexdigest() != _SHA256:
                raise RuntimeError('Hiddify Core executable digest mismatch')

    def setUp(self):
        super().setUp()
        root, = self.tls.client.get_ca_certs(binary_form=True)
        self.ca = self.home / 'client-ca.pem'
        self.ca.write_text(ssl.DER_cert_to_PEM_cert(root), encoding='ascii')

    def client(self, folder, *args):
        # The profile command echoes the synthetic URL. Keep both streams private,
        # including on assertion failures. Never pass a real device link here.
        try:
            return subprocess.run([_HIDDIFY, *args], cwd=folder, capture_output=True, timeout=15,
                                  env=dict(HOME=str(folder), TMPDIR=str(folder), SSL_CERT_FILE=str(self.ca)),
                                  umask=0o077)
        except subprocess.TimeoutExpired:
            self.fail('Hiddify Core timed out')

    def parse(self, path, expected):
        result = self.client(path.parent, 'parse', path)
        self.assertEqual(result.returncode, 0)
        # Conversion notices can precede the JSON.
        config = json.loads(result.stdout[result.stdout.index(b'{'):])
        rows = [r for r in config['outbounds'] if 'server' in r]
        self.assertCountEqual([row['server'] for row in rows], expected)
        for row in rows:
            self.assertEqual((row['type'], row['server_port']), ('http', 8080))
            self.assertIs(row['tls']['enabled'], True)
            self.assertFalse(row['tls'].get('insecure'))

    def import_profile(self, folder, url, hours):
        result = self.client(folder, 'profile', url)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(b'name:"Proxy Workbench"' in result.stdout)
        self.assertTrue(f'update_interval:{hours * 3600000}'.encode() in result.stdout)
        files = list((folder / 'data/profiles').glob('*.info'))
        self.assertEqual(len(files), 1)
        return files[0]

    def test_profile_import_and_fresh_import_after_owner_update(self):
        self.activate()  # Keep the listener up after revoking the last tested device.
        for kind in _FORMATS:
            with self.subTest(kind=kind):
                key, url = self.activate(format=kind, minutes=300)
                original = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.home)))
                saved = self.import_profile(original, url, 1)
                self.parse(saved, countries.HOSTS[:2])
                row = self.panel(key)
                self.assertEqual(row['attempt']['http'], 200)
                self.narrow(key)

                # In v6.1.0 this returns the existing database entry without a GET.
                self.assertEqual(self.import_profile(original, url, 1), saved)
                self.assertEqual(self.panel(key)['attempt'], row['attempt'])
                self.assertTrue(self.panel(key)['pending'])
                fresh = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.home)))
                self.parse(self.import_profile(fresh, url, 4), countries.HOSTS[1:2])
                self.assertFalse(self.panel(key)['pending'])
                self.post('revoke', id=key, confirm=True)
                denied = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.home)))
                # This command can exit zero even when fetching a rejected URL.
                result = self.client(denied, 'profile', url)
                self.assertTrue(b'res=<nil>' in result.stdout)
                self.assertFalse(list(denied.rglob('*.info')))
                self.parse(saved, countries.HOSTS[:2])

    def test_same_linked_subscription_reloads_and_rejects_revocation_and_expiry(self):
        _, other = self.activate(minutes=90)
        for reason in ('revoked', 'expired'):
            with self.subTest(reason=reason):
                key, url = self.activate(format='base64', minutes=5)
                folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=self.home)))
                linked = folder / 'linked.txt'
                linked.write_text(url + '\n', encoding='ascii')
                # Hiddify expands the saved URL itself on each parse.
                self.parse(linked, countries.HOSTS[:2])
                before = self.panel(key)['attempt']
                self.narrow(key)
                self.parse(linked, countries.HOSTS[1:2])
                after = self.panel(key)['attempt']
                self.assertEqual((after['number'], after['http']), (before['number'] + 1, 200))
                self.assertFalse(self.panel(key)['pending'])
                if reason == 'revoked':
                    self.post('revoke', id=key, confirm=True)
                else:
                    self.advance_past_expiry(key)
                self.assertNotEqual(self.client(folder, 'parse', linked).returncode, 0)
                self.assertEqual(self.remote.get(url).status_code, 404)
                self.assertEqual(self.remote.get(other).status_code, 200)
