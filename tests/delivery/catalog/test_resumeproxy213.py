"""Owner Desktop, local Ed25519 publisher, fake mirror responses and inert core bytes."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as catalog, panel
from proxy_workbench.vpn import distribution as dist
from tests.support import web_support
from tests.vpn import test_vpn_distribution as core
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_catalog149 import Response
from tests.delivery.catalog.test_asset_ui169 import ROUTE


class Fixture:
    release = core.Distribution.release

    def prepare(self):
        self.home = self.home.resolve()
        self.archive = self.home / 'archive'
        self.manifest = self.home / 'package.json'
        self.live = self.home / 'vpn-core'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target'))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        raw = catalog._json(self.release())
        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes_raw()
        (self.home / 'asset-publisher.pub').write_text(public.hex())
        now = int(time.time())
        doc = catalog._json(dict(format='proxy-workbench-assets-v1', publisher=catalog._sha(public),
                                 version=7, issued_at=now - 60, expires_at=now + 3600,
                                 assets=dict(mihomo=dict(size=len(raw), sha256=catalog._sha(raw)))))
        self.files = {'catalog.json': doc, 'catalog.sig': key.sign(catalog._DOMAIN + doc), 'mihomo.json': raw}
        self.plan = dict(version=7, catalog_sha256=catalog._sha(doc), mirrors=['gcs:first-bucket'])
        self.source = self.home / 'asset-mirrors.json'
        self.source.write_text(json.dumps(self.plan))
        self.http = self.enterContext(patch.object(dist, '_response', side_effect=self.reply))
        self.interrupt = False

    def reply(self, host, path, deadline, *, offset=0):
        self.assertEqual(host, 'storage.googleapis.com')
        if '/mihomo/' not in path:
            self.assertTrue(path.startswith('/first-bucket/proxy-workbench/assets/v7/'))
            return Response(self.files[path.split('/')[-1]])
        self.assertEqual(path, '/first-bucket/mihomo/v1.0.0/mihomo-linux-amd64-v1.0.0.gz')
        body = self.archive.read_bytes()
        if self.interrupt:
            return Response(body[:13], **{'Content-Length': str(len(body))})
        if offset:
            return Response(body[offset:], 206, **{'Content-Range': f'bytes {offset}-{len(body)-1}/{len(body)}'})
        return Response(body)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopCore(Fixture, unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.prepare()

    def post(self, payload, expected):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 200)
        for marker in ('install_sha256', str(self.home), 'PRIVATE', 'public_key'):
            self.assertNotIn(marker, response.text)
        result = response.json()
        self.assertEqual(result['code'], expected)
        if not result['ok']:
            self.assertEqual(set(result), {'ok', 'code'})
        return result

    def download(self):
        plan = self.post(dict(action='core-plan'), 'core_mirrors')
        self.assertEqual(plan['mirrors'], self.plan['mirrors'])
        return dict(action='core-download', confirm=True, ticket=plan['ticket'])

    def install(self, payload=None):
        data = self.post(payload or dict(action='core-cache'), 'core_planned')
        self.assertFalse(data['applied'])
        return dict(action='core-install', confirm=True, ticket=data['ticket'])

    def test_owner_fixed_source_and_single_use_distinct_confirmations(self):
        client = self.server.client
        self.assertEqual(client.post(ROUTE, json={'action':'core-plan'},
                                     headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        for key in ('version', 'confirm_sha256', 'data', 'mirror', 'path', 'install_core', 'public_key'):
            self.post({'action':'core-plan', key:'other'}, 'invalid_request')
        for mirrors in (None, [], ['github'], ['https://example.invalid'], ['gcs:a-b', 'gcs:a-b']):
            self.source.write_text(json.dumps(dict(self.plan, mirrors=mirrors)))
            self.post(dict(action='core-plan'), 'invalid_mirrors')
        self.source.write_text(json.dumps(self.plan))
        old = self.download()
        request = self.download()
        self.post(old, 'install_plan_mismatch')
        self.post(dict(request, confirm=1), 'invalid_request')
        self.post(dict(request, action='core-install'), 'install_plan_mismatch')
        self.post(request, 'install_plan_mismatch')
        request = self.download()
        self.source.write_text(json.dumps(dict(self.plan, mirrors=['s3:another-bucket'])))
        self.post(request, 'install_plan_mismatch')
        self.source.write_text(json.dumps(self.plan))
        request = self.download()
        self.server.app._asset_core_review.wall -= panel._TTL
        self.post(request, 'install_plan_mismatch')
        self.http.assert_not_called()
        self.assertFalse(self.live.exists())

    def test_reverify_selection_and_cached_bytes_before_install(self):
        request = self.install(self.download())
        self.http.reset_mock()
        self.server.app._asset_core_review.mono -= panel._TTL
        self.post(request, 'install_plan_mismatch')
        request = self.install()
        with patch.object(self.server.app, 'running', return_value=True):
            self.post(request, 'core_busy')
        self.post(request, 'install_plan_mismatch')
        archive, = (self.home / 'signed-core').glob('*.archive')
        signature = self.home / 'signed-assets/v7/catalog.sig'
        for path, code in ((signature, 'invalid_catalog_signature'), (archive, 'archive_mismatch')):
            request = self.install()
            before = path.read_bytes()
            path.write_bytes(bytes(len(before)))
            self.post(request, code)
            path.write_bytes(before)
            self.post(request, 'install_plan_mismatch')
        self.assertFalse(self.live.exists())
        request = self.install()
        dist.install(self.home, archive=self.archive)
        self.post(request, 'install_plan_mismatch')
        request = self.install()
        done = self.post(request, 'core_installed')
        self.assertEqual(done['current'], dist.status(self.home))
        self.post(request, 'install_plan_mismatch')
        self.http.assert_not_called()

    def test_changed_mirrors_during_download_and_invalid_signature(self):
        def replace(*args):
            self.source.write_text(json.dumps(dict(self.plan, mirrors=['s3:another-bucket'])))
            return self.reply(*args)

        self.http.side_effect = replace
        self.post(self.download(), 'changed_file')
        self.assertEqual(self.http.call_count, 1)
        self.source.write_text(json.dumps(self.plan))
        self.http.side_effect = self.reply
        self.files['catalog.sig'] = bytes(64)
        self.post(self.download(), 'invalid_catalog_signature')
        self.assertFalse((self.home / 'signed-core').exists())
        self.assertFalse(self.live.exists())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class CoreBrowser(Fixture, unittest.TestCase):
    def test_cancel_resume_and_install_offline(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.prepare()
        area = self.page.locator('#asset-review')
        status = area.get_by_role('status')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        button('Signed Mihomo core').click()
        plan = button('Review approved mirrors')
        download = button('Download or resume and verify')
        install = button('Install verified Mihomo core')
        plan.click()
        expect(area).to_contain_text('gcs:first-bucket')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        download.click()
        self.http.assert_not_called()
        self.interrupt = True
        self.page.once('dialog', lambda dialog: dialog.accept())
        download.click()
        expect(status).to_contain_text('Download interrupted')
        self.http.reset_mock()
        self.interrupt = False
        plan.click()
        self.page.once('dialog', lambda dialog: dialog.accept())
        download.click()
        expect(status).to_contain_text('· 13')
        self.assertEqual(self.http.call_count, 1)
        self.assertEqual(self.http.call_args.kwargs, {'offset':13})
        expect(area).to_contain_text(core.sha(core.BODY))
        self.http.reset_mock()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        install.click()
        self.assertFalse(self.live.exists())
        button('Verify cached core offline').click()
        expect(status).to_contain_text('· 0')
        self.page.once('dialog', lambda dialog: dialog.accept())
        install.click()
        expect(status).to_contain_text('Mihomo v1.0.0 installed and selected')
        self.assertEqual(dist.resolve(self.home).read_bytes(), core.BODY)
        self.http.assert_not_called()
