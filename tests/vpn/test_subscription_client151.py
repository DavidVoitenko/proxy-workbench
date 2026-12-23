"""Desktop edits and conditional HTTPS reads on loopback with an optional real Mihomo."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.vpn import distribution as vpn_distribution
from tests.project import test_phone_country149 as fixture


class SubscriptionClient(unittest.TestCase):
    # Reuse the synthetic certificate, session-only accounts, offline guard
    # and real desktop and recipient HTTP routes.
    start = fixture.PhoneCountry.start
    grant = fixture.PhoneCountry.grant
    post = fixture.PhoneCountry.post
    claim = fixture.PhoneCountry.claim
    record = fixture.PhoneCountry.record
    activate = fixture.PhoneCountry.activate
    compose = fixture.PhoneCountry.compose

    def setUp(self):
        for module in ('network.system_proxy_runtime', 'vpn.lab_runtime'):
            self.enterContext(patch(f'proxy_workbench.{module}.configured', return_value=None))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_NETWORK_WATCH='0'))
        fixture.PhoneCountry.setUp(self)

    def panel(self, key):
        # The headers can reach the recipient before the server finishes
        # journaling the exchange. Wait for that write before the nonblocking panel read.
        self.preview.subscriptions.status()
        response = self.owner.post('/api/grants-panel', json={'action': 'refresh-status'})
        self.assertEqual(response.status_code, 200)
        return next((row for row in response.json()['rows'] if row['id'] == key), None)

    def unchanged(self, url, tag, interval):
        reply = self.remote.get(url, headers={'If-None-Match': tag})
        self.assertEqual((reply.status_code, reply.content), (304, b''))
        self.assertEqual(reply.headers['etag'], tag)
        self.assertEqual(reply.headers['profile-update-interval'], interval)

    def refresh(self):
        key, url = self.activate(destination_policy={'schema': 1, 'rules': [
            {'match': 'shop.invalid', 'action': 'allow'}]})
        first = self.remote.get(url)
        self.assertEqual(first.status_code, 200)
        self.assertCountEqual([p['server'] for p in first.json()['proxies']], fixture.countries.HOSTS[:2])
        self.unchanged(url, first.headers['etag'], '1')

        row = self.panel(key)
        self.assertEqual(row['result'], 'not_modified')
        retained = self.entries[1]['id'][-10:]
        position = row['members'].index(retained) + 1
        saved = self.compose(key, row['revision'], [position], 1)
        self.assertTrue(saved['pending'])

        updated = self.remote.get(url, headers={'If-None-Match': first.headers['etag']})
        self.assertEqual(updated.status_code, 200)
        self.assertNotEqual(updated.headers['etag'], first.headers['etag'])
        self.assertEqual(updated.headers['profile-update-interval'], '4')
        self.assertEqual(updated.headers['announce'], 'Approved exits: 1')
        profile = updated.json()
        self.assertEqual([p['server'] for p in profile['proxies']], [fixture.countries.HOSTS[1]])
        self.assertEqual(profile['rules'], first.json()['rules'])
        self.assertEqual(profile['rules'][-1], 'MATCH,REJECT')
        self.unchanged(url, updated.headers['etag'], '4')
        row = self.panel(key)
        self.assertFalse(row['pending'])
        self.assertEqual(row['last_members'], [retained])
        return key, url, first, updated

    def test_change_and_revoke_with_old_and_current_etags(self):
        # Keep HTTPS listening so a closed socket cannot mask an authorization failure.
        _, other = self.activate()
        key, url, first, updated = self.refresh()
        self.post('revoke', id=key, confirm=True)
        for tag in (first.headers['etag'], updated.headers['etag']):
            reply = self.remote.get(url, headers={'If-None-Match': tag})
            self.assertEqual((reply.status_code, reply.content), (404, b''))
            self.assertNotIn('etag', reply.headers)
            self.assertNotIn('profile-update-interval', reply.headers)
        self.assertIsNone(self.panel(key))
        self.assertEqual(self.remote.get(other).status_code, 200)

    def test_owner_edit_and_revocation_during_a_conditional_read(self):
        self.activate()  # Keep the listener open after revocation.
        key, url = self.activate()
        first = self.remote.get(url)
        self.assertEqual(first.status_code, 200)
        owner = self.preview.subscriptions
        traffic = owner._device_traffic

        def during_read(tag, change):
            # Pause after evaluating the tag, before the final handoff.
            ready, resume = threading.Event(), threading.Event()

            def pause(grant):
                ready.set()
                if not resume.wait(5):
                    raise TimeoutError
                return traffic(grant)

            with patch.object(owner, '_device_traffic', pause), ThreadPoolExecutor(max_workers=1) as pool:
                pending = pool.submit(self.remote.get, url, headers={'If-None-Match': tag})
                try:
                    self.assertTrue(ready.wait(3))
                    change()
                finally:
                    resume.set()
                return pending.result(timeout=5)

        original = first.headers['etag']
        pending = during_read(original, lambda: self.compose(key, 0, [1], 1))
        self.assertEqual((pending.status_code, pending.content), (503, b''))
        self.assertNotIn('etag', pending.headers)
        retry = self.remote.get(url, headers={'If-None-Match': original})
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(len(retry.json()['proxies']), 1)
        revoked = during_read(retry.headers['etag'], lambda: self.post('revoke', id=key, confirm=True))
        self.assertEqual((revoked.status_code, revoked.content), (404, b''))
        self.assertNotIn('etag', revoked.headers)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'),
                         'requires the local archive pinned in vpn-cores.json')
    def test_mihomo_reads_the_exact_https_bodies(self):
        archive = Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'])
        directory = self.home / 'validation'
        vpn_distribution.install(directory, archive=archive)
        binary, digest, version = vpn_distribution.resolve_pinned(directory)
        pin = device_bundle_check.Pin(str(binary), digest)
        _, _, first, updated = self.refresh()
        for phase, response in (('initial', first), ('updated', updated)):
            with self.subTest(phase=phase):
                self.assertNotIn('content-encoding', response.headers)
                report = device_bundle_check.check('clash', None, pin, response.content)
                self.assertEqual(report['status'], 'passed')
                self.assertEqual('v' + report['installed_version'], version)
