"""Owner-only release review with a synthetic publisher and loopback Desktop."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as catalog, panel
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from tests.support import web_support
from tests.support.offline_guard import offline_network


ROUTE = '/api/asset-review'


def encode(raw):
    return base64.b64encode(raw).decode('ascii')


def release(**changes):
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw()
    now = int(time.time())
    data = {
        'profile': (profile_gallery.DEFAULT_GALLERY / 'demo-public-api.json').read_bytes(),
        'geodata': b'{"tzdb":"2026a","cldr":"192.0.2.1","regions":{"AA":["aa-AA","Test/Private"]}}',
        'filter': b'{"kind":"proxy-workbench-domain-blocklist","schema":1,"block":["ad.example.invalid"],"exceptions":[]}',
        'source_bundle': b'{"schema_version":1,"sources":[{"kind":"http","url":"https://list.example.invalid/data"}]}',
        'check_bundle': b'{"version":1,"name":"Demo","templates":{"check":{"rules":[{"type":"status","codes":[200]}]}},'
                        b'"checks":[{"id":"ok","template":"check","origin":"https://check.example.invalid","path":"/status"}]}',
    }
    data.update(changes)
    assets = {kind: dict(size=len(value), sha256=hashlib.sha256(value).hexdigest()) for kind, value in data.items()}
    manifest = catalog._json(dict(format='proxy-workbench-assets-v1', publisher=hashlib.sha256(public).hexdigest(),
                                  version=7, issued_at=now - 60, expires_at=now + 3600, assets=assets))
    files = {kind + '.json': encode(value) for kind, value in data.items()}
    files['catalog.json'] = encode(manifest)
    files['catalog.sig'] = encode(key.sign(catalog._DOMAIN + manifest))
    return dict(action='preview', public_key=encode(public.hex().encode() + b'\r\n'), version='7',
                confirm_sha256=hashlib.sha256(manifest).hexdigest(), files=files)


class AssetReview(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.payload = release()

    def test_owner_route_strict_json_and_static_preview(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = web_support.ServerFixture(home)
        self.addCleanup(server.close)
        client = server.client
        self.assertIn('src="/asset-review.js"', client.get('/').text)
        self.assertIn(ROUTE, client.get('/asset-review.js').text)
        self.assertEqual(client.post(ROUTE, json={}, headers={'X-Workbench-Token': 'wrong'}).status_code, 403)
        self.assertEqual(client.post(ROUTE + '?path=PRIVATE', json=self.payload).status_code, 400)
        duplicate = b'{"files":{"catalog.json":"one","catalog.json":"two"}}'
        self.assertEqual(client.post(ROUTE, content=duplicate, headers={'Content-Type': 'application/json'}).status_code, 400)
        with patch.object(catalog, '_fetch', side_effect=AssertionError), \
                patch.object(catalog.offline_delivery, '_read_bounded', side_effect=AssertionError):
            response = client.post(ROUTE, json=self.payload)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertTrue(result['ok'])
        self.assertEqual(result['catalog_sha256'], self.payload['confirm_sha256'])
        self.assertEqual(result['version'], 7)
        self.assertEqual(result['assets'], json.loads(base64.b64decode(self.payload['files']['catalog.json']))['assets'])
        self.assertEqual(set(result['assets']), set(result['preview']))
        self.assertEqual(result['preview']['profile'], dict(entry_class='demo'))
        self.assertEqual(result['preview']['filter'], dict(rules=1, exceptions=0))
        self.assertEqual(result['preview']['geodata'], dict(countries=1))
        self.assertEqual(result['preview']['source_bundle'], dict(unique=1, duplicates=0))
        self.assertEqual(result['preview']['check_bundle'], dict(checks=1, hosts=1, types=1))
        for marker in ('example.invalid', '192.0.2.1', 'Test/Private', 'demo-public-api', self.payload['public_key'],
                       base64.b64decode(self.payload['public_key']).decode().strip(), *self.payload['files'].values()):
            self.assertNotIn(marker, response.text)

    def test_no_paths_actions_or_partial_results(self):
        payload, files = self.payload, self.payload['files']
        for changes, code in [
            (dict(directory='/PRIVATE'), 'invalid_request'),
            (dict(action='install'), 'invalid_request'),
            (dict(action='fetch'), 'invalid_request'),
            (dict(public_key='file:///PRIVATE'), 'invalid_public_key'),
            (dict(public_key=release()['public_key']), 'invalid_catalog_signature'),
            (dict(version='07'), 'invalid_version'),
            (dict(version=True), 'invalid_version'),
            (dict(version='8'), 'version_mismatch'),
            (dict(confirm_sha256=None), 'invalid_digest'),
            (dict(confirm_sha256='0' * 64), 'catalog_mismatch'),
            (dict(files={**files, '../PRIVATE': 'anything'}), 'invalid_files'),
            (dict(files={k: v for k, v in files.items() if k != 'filter.json'}), 'invalid_files'),
            (dict(files={**files, 'catalog.sig': encode(bytes(64))}), 'invalid_catalog_signature'),
            (dict(files={**files, 'geodata.json': encode(base64.b64decode(files['geodata.json']).replace(b'AA', b'BB'))}),
             'asset_mismatch'),
        ]:
            with self.subTest(code=code):
                self.assertEqual(panel.handler(None, dict(payload, **changes)), dict(ok=False, code=code))
        self.assertEqual(panel.handler(None, release(source_bundle=b'{"PRIVATE":true}')), dict(ok=False, code='invalid_asset'))
        with patch.object(panel, '_MAX_RELEASE', 10):
            self.assertEqual(panel.handler(None, payload), dict(ok=False, code='release_too_large'))
        with patch.object(catalog.time, 'time', return_value=int(time.time()) + 5000):
            self.assertEqual(panel.handler(None, payload), dict(ok=False, code='catalog_expired'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class AssetReviewBrowser(unittest.TestCase):
    def test_local_directory_and_invalidated_report(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        payload = release()
        folder = self.home / 'PRIVATE'
        folder.mkdir()
        for name, value in payload['files'].items():
            (folder / name).write_bytes(base64.b64decode(value))
        key = self.home / 'publisher.pub'
        key.write_bytes(base64.b64decode(payload['public_key']))
        area = self.page.locator('#asset-review')
        area.get_by_role('button', name='Review a release').click()
        area.get_by_label('Trusted Ed25519 public key file').set_input_files(key)
        area.get_by_label('Expected release number').fill('7')
        pin = area.get_by_label('Expected SHA-256 of catalog.json')
        pin.fill(payload['confirm_sha256'])
        area.get_by_label('Local release folder').set_input_files(folder)
        verify = area.get_by_role('button', name='Verify and preview')
        with self.page.expect_request('**' + ROUTE) as request:
            verify.click()
        self.assertEqual(request.value.post_data_json, payload)
        expect(area.get_by_role('status')).to_contain_text('Version 7 verified')
        expect(area).to_contain_text('Demo profile')
        expect(area).not_to_contain_text('example.invalid')
        pin.fill('0' * 64)
        expect(area).not_to_contain_text('Demo profile')
        verify.click()
        expect(area.get_by_role('status')).to_contain_text('differs from the expected value')
