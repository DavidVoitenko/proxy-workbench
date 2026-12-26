"""Daily GitHub catalog checks through the local notification route, with fake transports."""
from contextlib import closing
import hashlib
import json
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.desktop.updates import desktop as updates, self_update, version_notice as notice
from proxy_workbench.delivery import release_provenance as origin, rollout
from tests.desktop.updates import test_desktop_updates as common
from tests.delivery.test_rollout import metadata
from tests.delivery.test_sign_update import VERSION
from tests.vpn.test_vpn_distribution import CDN, Response
from tests.support.web_support import ServerFixture


ROUTE = '/api/version-notice'
ENABLE = dict(action='catalog-remote', enabled=True)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class DailyCatalog(unittest.TestCase):
    issue = common.SignedUpdates.issue
    result = common.SignedUpdates.result

    def setUp(self):
        common.SignedUpdates.setUp(self)
        self.raw = self.path.read_bytes()
        self.path.write_bytes(b'local owner catalog')
        common.SignedUpdates.fake_release(self)
        self.assets[self.other.name] = self.other.read_bytes()
        self.assets[origin.INDEX] = origin.checksum_bytes({k: sha(v) for k, v in self.assets.items()})
        for asset in self.release['assets']:
            asset['digest'] = 'sha256:' + sha(self.assets[asset['name']])
        self.sidecar = dict(name='updates.json', state='uploaded', digest='sha256:' + sha(self.raw),
                            uploader=dict(login='github-actions[bot]'), browser_download_url='https://invalid.test/')
        self.release['assets'].append(self.sidecar)
        self.requests = []
        self.failure = None
        self.redirect = CDN
        self.cache = self.home / updates.STATE_NAME
        self.package_request = self.https.side_effect
        self.https.side_effect = self.asset

    def metadata(self, request):
        self.requests.append(request)
        if self.failure:
            raise self.failure
        return httpx.Response(200, json=self.release)

    def asset(self, host, resource, deadline):
        if host == 'github.com':
            self.assertEqual(resource, f'/{origin.REPOSITORY}/releases/download/v{VERSION}/updates.json')
            return Response(status=302, Location=self.redirect)
        self.assertEqual('https://' + host + resource, CDN)
        return Response(self.raw)

    def service(self):
        service = updates.DesktopUpdates(self.home, clock=lambda: self.now, current_version='1.0.0',
                                         transport=httpx.MockTransport(self.metadata))
        self.addCleanup(service.close)
        service.start()
        return service

    def test_stop_from_another_check_hides_the_daily_cache_even_after_restart(self):
        service = self.service()
        service.action(ENABLE)
        first = self.result(service, code='available')
        saved = self.now
        self.now += 60
        self.release.update(metadata('stop'))
        # A manual metadata lookup is allowed. Rechecking the signed cache is offline.
        with patch.object(self_update.release.Release, '_client',
                          lambda owner, proxy: httpx.Client(transport=httpx.MockTransport(self.metadata))):
            app = rollout._packaged(self_update)(self.home, self.home, place=self_update.install.Installation('other'))
            self.addCleanup(app.close)
            app.look(fetch=False)
        self.assertFalse(service.catalog.status()['available'])
        with self.assertRaises(ValueError):
            service.action(common.SignedUpdates.confirmation(first))
        service.action(dict(action='catalog-check'))
        item = self.result(service, checked_at=saved)
        self.assertFalse(item['available'] or item['publisher_verified'])
        self.assertEqual(item['code'], 'catalog_unpublished')
        service.close()
        service = self.service()
        self.assertFalse(self.result(service, code='catalog_unpublished', checked_at=saved)['available'])
        self.assertEqual(service.catalog._remaining(), notice.DAY - 60)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(json.loads(self.cache.read_text())['highest'], VERSION)
        self.now = saved + notice.DAY
        service.start()
        self.result(service, code='catalog_unpublished')
        self.assertEqual(self.https.call_count, 2)
        self.assertEqual(len(self.requests), 3)
        self.release['body'] = 'Published again'
        self.now += notice.DAY
        service.start()
        self.assertTrue(self.result(service, code='available')['available'])
        self.assertEqual(len(self.requests), 4)

    def test_confirmed_download_observes_a_new_stop_before_fetching_any_bytes(self):
        service = self.service()
        service.action(ENABLE)
        request = common.SignedUpdates.confirmation(self.result(service, code='available'))
        self.release.update(metadata('stop'))
        self.https.side_effect = self.package_request
        service.action(request)
        item = self.result(service)
        self.assertFalse(item['available'] or self.package.exists())
        self.assertEqual(sum('/releases/tags/' in call.args[-1] for call in self.gh.call_args_list), 1)
        self.assertEqual(self.https.call_count, 2)
        self.assertEqual(len(self.requests), 1)
        service.action(dict(action='catalog-check'))
        self.assertFalse(self.result(service)['available'])

    def test_stop_refuses_the_download_even_if_the_profile_becomes_read_only(self):
        service = self.service()
        service.action(ENABLE)
        request = common.SignedUpdates.confirmation(self.result(service, code='available'))
        self.release.update(metadata('stop'))
        self.https.side_effect = self.package_request
        # Both the rollout record and the catalog cache live on the read-only volume.
        with (patch.object(self_update.desktop, '_write_json', side_effect=OSError('full')),
              patch.object(updates.profile, '_write_json', side_effect=OSError('full'))):
            service.action(request)
            item = self.result(service)
        self.assertEqual(item['code'], 'catalog_unpublished')
        self.assertFalse(item['available'] or self.package.exists())
        self.assertEqual(self.https.call_count, 2)

    def test_only_a_well_formed_stop_for_this_version_affects_offline_checks(self):
        service = self.service()
        service.action(ENABLE)
        self.result(service, code='available')
        service.close()
        self.failure = httpx.ConnectError('offline')
        marker = self.home / 'update-rollout.json'
        stopped = json.dumps(dict(restricted='', stopped=[VERSION]))
        for raw in ('{', '[]', json.dumps(VERSION), json.dumps(dict(restricted=VERSION, stopped=['1.0.0'])),
                    json.dumps(dict(restricted='', stopped=[VERSION, 42])),
                    json.dumps(dict(restricted='', stopped=[VERSION, VERSION])),
                    '{"stopped": [],' + stopped[1:], stopped + ' ' * 65536):
            with self.subTest(length=len(raw)):
                marker.write_text(raw)
                service = self.service()
                self.assertTrue(self.result(service, code='available')['available'])
                service.close()
        marker.write_text(stopped)
        service = self.service()
        self.assertFalse(self.result(service, code='catalog_unpublished')['available'])
        marker.write_text('{')
        service.action(dict(action='catalog-check'))
        self.assertTrue(self.result(service, code='available')['available'])
        self.assertEqual(len(self.requests), 1)

    def test_api_opt_in_checks_only_catalog_and_preserves_explicit_installer_confirmation(self):
        server = self.enterContext(closing(ServerFixture(self.home)))
        service = server.app.version_notice
        service.catalog._clock = lambda: self.now
        service.catalog._transport = httpx.MockTransport(self.metadata)

        def post(body, code=200):
            self.assertEqual(server.client.post(ROUTE, json=body).status_code, code)

        self.assertFalse(server.client.get(ROUTE).json()['catalog']['remote'])
        for delta in (dict(enabled=1), dict(url=CDN), dict(key=self.public)):
            post(dict(ENABLE, **delta), 400)
        self.assertFalse(self.requests)
        post(ENABLE)
        result = self.result(service, code='available')
        self.assertTrue(result['available'] and result['remote'] and result['publisher_verified'])
        self.assertFalse(result['package_verified'] or self.package.exists())
        self.gh.assert_not_called()
        self.assertEqual(self.https.call_count, 2)
        self.assertEqual(self.path.read_bytes(), b'local owner catalog')
        self.assertNotIn(self.public, json.dumps(result))
        self.assertNotIn('PRIVATE', self.cache.read_text())
        request, = self.requests
        self.assertEqual((request.method, str(request.url), request.content), ('GET', notice.LATEST_URL, b''))
        self.assertLessEqual(set(request.headers), {'host', 'accept', 'accept-encoding', 'connection', 'user-agent'})
        post(dict(action='catalog-check'))
        self.result(service, code='available')
        self.assertEqual(self.https.call_count, 2)
        action = common.SignedUpdates.confirmation(result)
        post(dict(action, confirm=False), 400)
        self.gh.assert_not_called()
        self.https.side_effect = self.package_request
        self.now += 60
        post(action)
        self.result(service, code='downloaded', checked_at=self.now - 60)
        self.assertEqual(self.attested, [origin.INDEX, self.package.name])
        self.assertEqual(self.package.read_bytes(), self.assets[self.package.name])
        post(dict(ENABLE, enabled=False))
        self.assertIsNone(json.loads(self.cache.read_text())['catalog'])
        post(ENABLE)
        self.assertEqual(service.catalog._remaining(), notice.DAY - 60)
        self.assertFalse(server.client.get(ROUTE).json()['catalog']['available'])
        self.assertEqual(len(self.requests), 1)

    def test_legacy_consent_cache_reauthentication_rollback_and_offline_restart(self):
        self.cache.write_text(json.dumps(dict(enabled=True, checked_at=None, catalog=None)))
        service = self.service()
        self.result(service, code='invalid_manifest')
        self.assertFalse(self.requests)
        service.action(ENABLE)
        self.result(service, code='available')
        service.close()
        saved = self.now
        self.now += 5
        service = self.service()
        self.result(service, code='available', checked_at=saved)
        service.close()
        state = json.loads(self.cache.read_text())
        state['catalog']['entries'][self.other.name]['size'] += 1
        self.cache.write_text(json.dumps(state))
        service = self.service()
        self.result(service, code='invalid_publisher_signature', checked_at=saved)
        self.assertEqual(len(self.requests), 1)
        self.now = saved + notice.DAY
        with patch.dict(self.release, tag_name='v2.0.0'):
            service.start()
            self.result(service, code='catalog_rollback')
        self.assertEqual(self.https.call_count, 2)
        self.now += notice.DAY
        self.failure = httpx.ConnectError('PRIVATE')
        service.start()
        self.result(service, code='github_unavailable')
        service.close()
        self.now -= 1
        service = self.service()
        self.assertEqual(service.catalog.status()['code'], 'expired')
        self.now += notice.DAY
        self.assertEqual(service.catalog._remaining(), 1)
        self.assertFalse(service.catalog.status()['available'])
        self.assertEqual(len(self.requests), 3)
        self.assertNotIn('PRIVATE', self.cache.read_text())

    def test_strict_release_inventory_signature_limits_and_redirect(self):
        service = self.service()
        service.action(ENABLE)
        self.result(service, code='available')

        def refused(code):
            self.now += notice.DAY
            service.start()
            result = self.result(service, code=code)
            self.assertFalse(result['available'] or result['publisher_verified'])

        assets = self.release['assets']
        for change, code in ((dict(prerelease=True), 'github_unavailable'),
                             (dict(published_at=None), 'incomplete'),
                             (dict(assets=assets[:-1]), 'catalog_unpublished'),
                             (dict(assets=assets + [self.sidecar]), 'incomplete'),
                             (dict(assets=assets[1:]), 'incomplete')):
            with patch.dict(self.release, change):
                refused(code)
        with patch.dict(self.sidecar, uploader={'login': 'other'}):
            refused('uploader')
        self.assertEqual(self.https.call_count, 2)
        with patch.object(self, 'redirect', 'https://other.invalid/private'):
            refused('download_refused')
        with patch.object(self, 'raw', b' ' * 65537):
            refused('catalog_mismatch')
        with patch.dict(self.sidecar, digest='sha256:' + '0' * 64):
            refused('catalog_mismatch')
        payload = json.loads(self.raw)
        payload['entries'][self.other.name]['size'] += 1
        for raw, code in ((json.dumps(payload).encode(), 'invalid_publisher_signature'),
                          (b'{"version":"2.0.0"}', 'version_mismatch'),
                          (b'{"entries":{},' + self.raw[1:], 'duplicate_manifest_key')):
            with patch.object(self, 'raw', raw), patch.dict(self.sidecar, digest='sha256:' + sha(raw)):
                refused(code)
        self.gh.assert_not_called()
        self.assertFalse(self.package.exists())

    def test_inflight_reservation_survives_exit_and_disable_stops_redirect(self):
        entered, finish = threading.Event(), threading.Event()

        def wait(request):
            entered.set()
            finish.wait(3)
            return self.metadata(request)

        service = self.service()
        service.catalog._transport = httpx.MockTransport(wait)
        service.action(ENABLE)
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(json.loads(self.cache.read_text())['remote_at'], self.now)
            restarted = self.service()
            self.assertEqual(restarted.catalog._remaining(), notice.DAY)
            restarted.close()
            service.action(dict(ENABLE, enabled=False))
        finally:
            finish.set()
        service.close()
        self.https.assert_not_called()
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.service().catalog.status()['enabled'])
