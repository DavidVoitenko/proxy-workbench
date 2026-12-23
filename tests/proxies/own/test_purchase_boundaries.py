"""Purchase report boundaries across personal stores and credential revisions."""
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network


class PurchaseStores(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        from proxy_workbench.proxies.own import check as personal_check
        from proxy_workbench.desktop.updates import version_notice
        from tests.support.web_support import ServerFixture
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            self.server = ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.start = time.time() - 120
        self.markers = ['Marker-provider', 'secret-marker', 'login-marker', 'note-marker',
                        'invalid:', 'fixture.invalid', 'site.invalid', 'synthetic-only']
        self.phrase = 'synthetic-only-file-passphrase'
        self.label = 'Marker-provider'
        self.post('vault-create', dict(password=self.phrase, confirm=True))
        self.session = self.add('session', self.label)
        self.file = self.add('file', self.label)
        async def fake(store, access, endpoint, config, limiter, rules):
            if access.id == self.session:
                return ('passed', 8, 'DE', 'passed', 37, 4)
            if access.access_revision == 1:
                return ('auth_failed', 4, None, 'auth_failed', 550000, None)
            return ('passed', 5, 'FR', 'passed', 11, 4)
        self.enterContext(patch.object(personal_check, 'check_one', fake))
        self.check([self.session, self.file])
        self.check([self.file])

    def post(self, action, payload, expected=200):
        response = self.server.client.post('/api/personal/' + action, json=payload,
                                           headers={'If-None-Match':'*', 'If-Modified-Since':'Wed, 01 Jan 2042 00:00:00 GMT'})
        self.assertEqual(response.status_code, expected, (action, response.status_code))
        self.assertEqual(response.headers.get('Cache-Control'), 'no-store')
        self.assertNotIn('etag', response.headers)
        if expected != 200 or action == 'purchase-history':
            for marker in self.markers:
                self.assertNotIn(marker, response.text)
        return response.json()

    def add(self, storage, label, port=8001):
        ticket = self.post('preview', {'text': f'fixture.invalid:{port}:login-marker:secret-marker'})['ticket']
        answer = self.post('import', dict(ticket=ticket, storage=storage, provider=label, note='note-marker'))
        key = next(x['id'] for x in answer['items'] if x['storage'] == storage and x['provider'] == label)
        self.markers.append(key)
        return key

    def check(self, keys):
        self.post('check', dict(ids=keys, target='https://site.invalid/check'))
        self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        self.assertEqual(self.desk.progress['checked'], len(keys))

    def report(self, provider=None, expected=200, **extra):
        now = time.time()
        payload = dict(provider=provider or self.label, purchased_from=self.start, purchased_until=now,
                       checks_from=self.start, checks_until=now, refund_until=now + 7200,
                       country='DE', traffic_limit_mb=1)
        payload.update(extra)
        return self.post('purchase-history', payload, expected)

    def test_locked_file_error_paths_reopen_and_new_revision(self):
        opened = self.report()
        self.assertEqual(opened['summary']['items'], 2)
        self.assertEqual(opened['summary']['fault_confirmed'], 1)
        self.assertEqual(opened['traffic']['total_bytes'], 1_100_037)
        self.post('vault-lock', {})
        self.assertEqual(self.report(expected=400, bad='secret-marker')['code'], 'invalid_request')
        self.assertEqual(self.report(provider='https://secret-marker.invalid', expected=400)['code'], 'invalid_provider')
        self.post('vault-unlock', dict(password=self.phrase + '-wrong'), 400)
        locked = self.report()
        self.assertEqual(locked['items'], opened['items'][:1])
        self.assertEqual(locked['traffic']['total_bytes'], 37)
        self.assertEqual(locked['summary']['fault_confirmed'], 0)
        self.post('vault-unlock', dict(password=self.phrase))
        self.assertEqual(self.report()['items'], opened['items'])
        self.post('rotate', dict(ids=[self.file], password='secret-marker-new'))
        rotated = self.report()
        self.assertEqual(rotated['summary']['unchecked'], 1)
        self.assertEqual(rotated['coverage']['rotated_items'], 1)
        self.assertEqual(rotated['summary']['fault_confirmed'], 0)
        self.check([self.file])
        self.post('vault-lock', {})
        self.assertEqual(self.report()['items'], locked['items'])
        self.post('vault-unlock', dict(password=self.phrase))
        fresh = self.report()
        self.assertEqual(fresh['items'][0], locked['items'][0])
        self.assertEqual(fresh['items'][1]['observations'], 1)
        self.assertEqual(fresh['items'][1]['statuses'], {'passed':1})
        self.assertEqual(fresh['summary']['country_mismatch'], 1)
        # Discarded traffic from revision 1 must not make an exceeded refund
        # cap look definitively unspent, even with a later verdict window.
        later = self.report(checks_from=fresh['items'][1]['last_check_at'])
        for name, result in [('after rotate', rotated), ('reopened', fresh), ('later window', later)]:
            with self.subTest(state=name):
                self.assertTrue(result['traffic']['lower_bound'], result['traffic'])
                self.assertIn('traffic_lower_bound', result['notes'])
                self.assertIsNone(result['traffic']['exceeded'])

    def test_exact_purchase_labels_must_be_reachable_in_the_picker(self):
        variant = 'Marker-provider  West'
        exact = 'Marker-provider West'
        self.add('file', variant, 8002)
        self.add('session', exact, 8003)
        self.assertEqual(self.report(variant)['summary']['items'], 1)
        self.assertEqual(self.report(exact)['summary']['items'], 1)
        picker = 'purchase-providers'
        self.assertIn(variant, self.post(picker, {})['providers'])
        self.post('vault-lock', {})
        self.assertNotIn(variant, self.post(picker, {})['providers'])
        self.assertEqual(self.report(variant)['summary']['items'], 0)


if __name__ == '__main__':
    unittest.main()
