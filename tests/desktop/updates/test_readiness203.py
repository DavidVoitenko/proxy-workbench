"""Authenticated Desktop control, private cache and two isolated HTTPS buckets."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop.updates import desktop as updates, version_notice
from proxy_workbench.delivery import update_preflight as check
from tests.vpn import test_fallback202 as https
from tests.delivery import test_update_mirrors170 as fixtures
from tests.support.web_support import APP_JS, ServerFixture, node_ok


ROUTE = '/api/version-notice'
REVIEW = dict(action='catalog-mirror-plan')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopDownload(unittest.TestCase):
    def setUp(self):
        self.buckets = https.MirrorResume()
        self.addCleanup(lambda: self.assertTrue(self.buckets.doCleanups()))
        self.buckets.setUp()
        self.fx = fx = self.buckets.fx
        self.enterContext(patch.object(Path, 'home', return_value=fx.home))
        fx.cache = fx.home / '.proxy-workbench-desktop-updates'
        fx.target = fx.cache / ('v' + fx.version)
        self.data = fx.home / 'data'
        self.data.mkdir(mode=0o700)
        self.key = self.data / updates.PUBLIC_KEY
        self.key.write_text(fx.public + '\n')
        self.plan = dict(version=fx.version, catalog_sha256=fixtures.digest(fx.catalog),
                         mirrors=['gcs:test-first', 's3:test-backup'])
        self.file = self.data / 'update-mirrors.json'
        self.file.write_text(json.dumps(self.plan))
        self.server = self.enterContext(closing(ServerFixture(self.data)))
        self.catalog = self.server.app.version_notice.catalog
        self.now = 1800000000
        self.catalog._clock = lambda: self.now
        self.host = SimpleNamespace(app=self.server.app, server=self.server.server, _quitting=False, quit=Mock())
        self.catalog.bind_installer(self.host)
        self.enterContext(patch.object(check, '_database', side_effect=AssertionError('live database')))
        self.enterContext(patch.object(updates, '_verify_native', side_effect=AssertionError('native check')))

    def post(self, payload, expected=200):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, expected, response.text)
        if expected != 200:
            return
        with self.catalog._condition:
            self.assertTrue(self.catalog._condition.wait_for(lambda: not self.catalog.status()['checking'], 8))
        status = self.server.client.get(ROUTE).json()['catalog']
        for secret in (self.fx.public, str(self.fx.home), 'install_token', 'macos_verified', 'windows_verified'):
            self.assertNotIn(secret, json.dumps(status))
        self.assertFalse(status['package_verified'] or status['available'])
        self.assertFalse((self.data / updates.DIRECTORY).exists())
        self.host.quit.assert_not_called()
        return status['mirror']

    def review(self):
        before = self.buckets.requests.copy()
        result = self.post(REVIEW)
        self.assertEqual(self.buckets.requests, before)
        self.assertEqual({key: result[key] for key in self.plan}, self.plan)
        self.assertEqual(result['key_id'], self.fx.fields['key_id'])
        self.assertEqual(result['artifact'], self.fx.name)
        self.assertNotIn('stage_token', result)
        self.assertNotIn('publisher_verified', result)
        return dict(action='catalog-mirror-fetch', confirm=True, fetch_token=result['fetch_token'])

    def test_overload_interrupted_download_review_again_resume_then_verify_cache(self):
        b, fx = self.buckets, self.fx
        b.unavailable_catalog = 'gcs'
        self.enterContext(patch.object(https.Bucket, 'send_error',
                                       lambda handler, code: BaseHTTPRequestHandler.send_error(handler, 503)))
        approved = self.review()
        self.assertFalse(fx.cache.exists())
        b.actions = [12003, 101]
        self.assertEqual(self.post(approved), dict(code='download_failed'))
        self.post(approved, 400)
        self.assertEqual(b.requests, [('gcs', 'updates.json', None), ('s3', 'updates.json', None),
                                      ('gcs', fx.name, None), ('s3', fx.name, 'bytes=12003-')])
        self.assertFalse(fx.target.exists())
        self.assertEqual(b.partial().read_bytes(), b.raw[:12104])
        b.actions = [150, 'ok']
        result = self.post(self.review())
        self.assertEqual(b.requests[4:], [('gcs', 'updates.json', None), ('s3', 'updates.json', None),
                                          ('gcs', fx.name, 'bytes=12104-'), ('s3', fx.name, 'bytes=12254-')])
        self.assertEqual((fx.target / fx.name).read_bytes(), b.raw)
        self.assertEqual((fx.target / 'updates.json.sha256').read_text(), self.plan['catalog_sha256'])
        self.assertTrue(result['stage_token'] and result['publisher_verified'] and result['package_verified'])
        self.assertEqual(result['sha256'], fixtures.digest(b.raw))
        self.assertNotIn('fetch_token', result)
        self.assertFalse(list(fx.cache.glob('*.part')))
        self.assertEqual(self.post(dict(action='catalog-mirror-check'))['sha256'], result['sha256'])
        self.assertEqual(len(b.requests), 8)
        self.assertFalse((self.data / updates.STATE_NAME).exists())

    def test_no_client_sources_keys_or_files_and_only_a_fresh_single_use_confirmation(self):
        approved = self.review()
        for extra in [dict(url='https://invalid.invalid'), dict(command='shell'), dict(mirrors=self.plan['mirrors']),
                      dict(cache='elsewhere'), dict(publisher_key=self.fx.public), self.plan]:
            self.post(dict(REVIEW, **extra), 400)
            self.post(dict(approved, **extra), 400)
        for change in (dict(confirm=False), dict(confirm=1), dict(fetch_token='incorrect')):
            self.post(dict(approved, **change), 400)
        self.post(dict(action='catalog-mirror-stage', confirm=True, stage_token=approved['fetch_token']), 400)
        fresh = self.review()
        self.post(approved, 400)
        self.now += version_notice.DAY
        self.post(fresh, 400)
        fresh = self.review()
        with patch.object(self.catalog, '_schedule'):
            self.server.client.post(ROUTE, json=dict(action='catalog-remote', enabled=True)).raise_for_status()
        self.post(REVIEW, 400)
        self.post(fresh, 400)
        self.assertEqual(self.buckets.requests, [])

    def test_local_trust_and_mirror_order_are_bound_before_any_network(self):
        self.file.unlink()
        self.assertEqual(self.post(REVIEW), dict(code='mirror_plan_required'))
        for mirrors in (['https://invalid.invalid'], ['github'], ['s3:../bad'], ['gcs:one', 'gcs:one'], []):
            self.file.write_text(json.dumps(dict(self.plan, mirrors=mirrors)))
            self.assertEqual(self.post(REVIEW), dict(code='invalid_mirrors'))
        self.file.write_text(json.dumps(dict(self.plan, publisher_key=self.fx.public)))
        self.assertEqual(self.post(REVIEW), dict(code='invalid_mirror_plan'))
        for change in (dict(mirrors=self.plan['mirrors'][::-1]), dict(catalog_sha256='0' * 64)):
            self.file.write_text(json.dumps(self.plan))
            approved = self.review()
            self.file.write_text(json.dumps(dict(self.plan, **change)))
            self.assertEqual(self.post(approved), dict(code='changed_during_check'))
        self.file.write_text(json.dumps(self.plan))
        approved = self.review()
        self.key.write_text('00' * 32)
        self.assertEqual(self.post(approved), dict(code='changed_during_check'))
        self.key.unlink()
        self.assertEqual(self.post(REVIEW), dict(code='trusted_public_key_required'))
        self.assertEqual(self.buckets.requests, [])
        self.assertFalse(self.fx.cache.exists())

    def test_change_during_catalog_request_stops_before_installer(self):
        original = https.Bucket.do_GET

        def changed(handler):
            self.file.write_text(json.dumps(dict(self.plan, mirrors=['s3:new-bucket'])))
            original(handler)

        with patch.object(https.Bucket, 'do_GET', changed):
            self.assertEqual(self.post(self.review()), dict(code='changed_during_check'))
        self.assertEqual(self.buckets.requests, [('gcs', 'updates.json', None)])
        self.assertFalse(self.fx.target.exists())

    def test_setup_in_cache_never_grants_windows_signature_or_installation(self):
        check.sys.platform = 'win32'
        self.fx.machine.return_value = 'AMD64'
        self.fx.prepare()
        self.plan['catalog_sha256'] = fixtures.digest(self.fx.catalog)
        self.file.write_text(json.dumps(self.plan))
        self.buckets.actions = ['ok']
        result = self.post(self.review())
        self.assertTrue(result['artifact'].endswith('-windows-x64-setup.exe'))
        self.assertTrue(result['stage_token'])
        self.assertEqual((self.fx.target / self.fx.name).read_bytes(), self.fx.assets[self.fx.name])

    def test_digest_and_signed_catalog_before_package_and_no_stage_for_corruption(self):
        b = self.buckets
        saved = self.fx.catalog
        self.fx.catalog += b'\n'
        self.assertEqual(self.post(self.review()), dict(code='catalog_mismatch'))
        self.assertEqual(b.requests, [('gcs', 'updates.json', None)])
        self.fx.catalog = saved
        b.actions = [151, 'corrupt']
        self.assertEqual(self.post(self.review()), dict(code='artifact_mismatch'))
        self.assertFalse(self.fx.target.exists())
        self.assertFalse(list(self.fx.cache.glob('*.part')))


class Controls(unittest.TestCase):
    def test_review_and_confirmation_send_only_the_token(self):
        node_ok((APP_JS.parent / 'desktop-updates.js').read_text(encoding='utf-8') + r"""
const assert = require('node:assert/strict');
const uiLabel = k => k, controls = {}, requests = [], dialogs = [];
let allow = false;
const window = {confirm(text) {dialogs.push(text); return allow;}};
const node = () => ({style:{}, append(){}, setAttribute(){}, addEventListener(){}});
const button = (key, click) => (controls[key] = {click});
const data = {mirror_supported:true, mirror:{artifact:'app.dmg', version:'3.0.0', catalog_sha256:'digest',
  key_id:'publisher-id', mirrors:['gcs:first','s3:second'], fetch_token:'once'}};
pwbDesktopUpdates({data, settings:node(), header:node(), node, button, update:v=>requests.push(v)});
controls['signedUpdate.mirrorPlan'].click();
controls['signedUpdate.mirrorFetch'].click();
assert.deepEqual(requests,[{action:'catalog-mirror-plan'}]);
assert.equal(controls['signedUpdate.mirrorStage'], undefined);
for (const value of ['app.dmg','digest','publisher-id','3.0.0','gcs:first\ns3:second']) {
  assert.ok(dialogs[0].includes(value));
}
allow = true;
controls['signedUpdate.mirrorFetch'].click();
assert.deepEqual(requests[1], {action:'catalog-mirror-fetch',confirm:true,fetch_token:'once'});
""")
