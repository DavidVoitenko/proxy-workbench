"""One reviewed download for Desktop, a pinned core and the four-part data set."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.delivery import update_preflight, update_preflight_mirrors
from tests.delivery.catalog import test_catalog230 as sets
from tests.vpn import test_signedmirror212 as core
from tests.delivery import test_update_mirrors170 as desktop
from tests.delivery.catalog.test_asset_catalog149 import Response


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class Preparation(unittest.TestCase):
    def setUp(self):
        self.fx = core.SignedCore()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.app = app = self.fx.app
        self.home = app.home
        self.data = app.data
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.object(update_preflight, 'sys', SimpleNamespace(platform='darwin')))
        self.enterContext(patch.object(update_preflight.platform, 'machine', return_value='arm64'))
        self.desktop = desktop.UpdateMirrors()
        self.addCleanup(self.desktop.doCleanups)
        self.desktop.home = self.home
        self.desktop.cache = update_preflight_mirrors._desktop_cache()
        self.desktop.key = Ed25519PrivateKey.generate()
        self.desktop.public = self.desktop.key.public_key().public_bytes_raw().hex()
        self.desktop.prepare()
        (self.data / desktop_updates.PUBLIC_KEY).write_text(self.desktop.public)
        self.software = dict(version=self.desktop.version, catalog_sha256=desktop.digest(self.desktop.catalog),
                             mirrors=['gcs:test-first'])
        self.software_path = self.data / 'update-mirrors.json'
        self.software_path.write_text(json.dumps(self.software))
        self.assets_path = self.data / 'asset-mirrors.json'
        self.make_release()
        self.app.http.side_effect = self.reply
        self.flags = ['--desktop', '--core', '--data-set', '--with-filter']

    def make_release(self):
        source = self.home / 'filter.txt'
        source.write_text('ads.example.test\n')
        compiled = self.home / 'filter.json'
        self.assertEqual(self.app.invoke('domain-blocklist', 'compile', source, '--strict', '--output', compiled)[0], 0)
        args = ['--asset', 'filter', compiled]
        for kind, raw in [('source_bundle', sets.sources.document(sets.sources.ROW)),
                          ('check_bundle', sets.checks._dump(sets.checks._base_bundle())),
                          ('geoip', sets.countries.country('DE')),
                          ('mihomo', json.dumps(self.fx.config).encode())]:
            path = self.home / kind
            path.write_bytes(raw)
            args.extend(['--asset', kind, path])
        result = self.app.asset('create', 7, '--output', self.home / 'v7', '--key-stdin', *args)
        self.assets = dict(version=7, catalog_sha256=result['catalog_sha256'], mirrors=['gcs:first-bucket'])
        self.assets_path.write_text(json.dumps(self.assets))

    def reply(self, host, path, deadline, **options):
        if '/desktop/' in path:
            return self.desktop.reply(host, path, deadline)
        return self.fx.reply(host, path, deadline, **options)

    def cli(self, *options, error=False):
        rc, text = self.app.invoke('asset-catalog', 'prepare', '--data', self.data, *self.flags, *options)
        for marker in (str(self.home), self.desktop.public, self.app.public.read_text(), 'PRIVATE', '.invalid'):
            self.assertNotIn(marker, text)
        doc = json.loads(text)
        self.assertEqual(rc, 1 if error else 0, doc)
        self.assertIs(doc['ok'], not error)
        self.assertFalse(doc['applied'])
        if error:
            self.assertNotIn('verified', doc)
        return doc

    def approve(self):
        before = set(self.data.iterdir())
        doc = self.cli()
        self.assertEqual(doc['code'], 'preparation_planned')
        self.assertEqual(set(self.data.iterdir()), before)
        self.app.http.assert_not_called()
        return ('--download', doc['download_sha256'])

    def test_review_download_reuse_and_apply_data_and_core_offline(self):
        approval = self.approve()
        ready = self.cli(*approval)
        self.assertEqual(ready['code'], 'updates_cached')
        downloads = [call.args[1].split('/')[-1] for call in self.app.http.call_args_list]
        self.assertEqual(len(downloads), 10, downloads)
        self.assertEqual(downloads.count('catalog.json'), 1)
        self.assertEqual(downloads.count(self.desktop.name), 1)
        self.assertFalse(self.app.selection.exists())
        self.assertFalse(self.fx.live.exists())
        self.assertFalse((self.data / desktop_updates.DIRECTORY).exists())
        self.app.http.reset_mock()
        self.assertEqual(self.cli('--verify-cache'), ready)
        self.assertEqual(self.cli(*approval), ready)
        self.app.http.assert_not_called()
        checked = ready['verified']
        self.assertTrue(checked['desktop']['package_verified'])
        self.assertEqual(checked['desktop']['catalog_sha256'], self.software['catalog_sha256'])
        self.assertEqual(len(checked['data_set']['assets']), 4)
        base = ['--data', self.data, '--version', 7, '--confirm-sha256', self.assets['catalog_sha256']]
        rc, result = self.app.invoke('asset-catalog', 'update-set', *base, '--with-filter', '--apply-set',
                                     checked['data_set']['set_sha256'])
        self.assertEqual(rc, 0, result)
        self.assertEqual(geoip.CountryDB.from_file(geoip.default_path(self.data)).lookup('192.0.2.1'), 'DE')
        rc, result = self.app.invoke('asset-catalog', 'update-core', *base, '--install-core',
                                     checked['core']['install_sha256'])
        self.assertEqual(rc, 0, result)
        self.assertTrue(self.fx.live.is_dir())
        self.app.http.assert_not_called()

    def test_interrupted_core_preserves_signed_data_and_does_not_request_installer(self):
        approval = self.approve()
        def cut(host, path, deadline, **options):
            if '/mihomo/' in path:
                raw = self.fx.archive.read_bytes()
                return Response(raw[:13], **{'Content-Length': str(len(raw))})
            return self.reply(host, path, deadline, **options)
        self.app.http.side_effect = cut
        failure = self.cli(*approval, error=True)
        self.assertEqual((failure['component'], failure['code']), ('core', 'download_failed'))
        self.assertFalse(self.desktop.target.exists())
        self.app.http.reset_mock()
        self.app.http.side_effect = self.reply
        self.cli(*approval)
        calls = self.app.http.call_args_list
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0].kwargs['offset'], 13)

    def test_mirror_or_components_changed_before_any_request(self):
        approval = self.approve()
        self.flags.remove('--with-filter')
        self.assertEqual(self.cli(*approval, error=True)['code'], 'download_plan_mismatch')
        self.flags.append('--with-filter')
        self.software_path.write_text(json.dumps(dict(self.software, mirrors=['s3:test-backup'])))
        self.assertEqual(self.cli(*approval, error=True)['code'], 'download_plan_mismatch')
        self.app.http.assert_not_called()

    def test_revalidate_core_after_the_desktop_transfer(self):
        approval = self.approve()
        def change(host, path, deadline, **options):
            if path.endswith(self.desktop.name):
                archive, = self.fx.cache.glob('*.archive')
                raw = archive.read_bytes()
                archive.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            return self.reply(host, path, deadline, **options)
        self.app.http.side_effect = change
        failed = self.cli(*approval, error=True)
        self.assertEqual((failed['phase'], failed['component']), ('verify', 'core'))
        self.assertFalse(self.fx.live.exists())
        self.assertFalse(self.app.selection.exists())

    def test_offline_and_unselected_plans(self):
        self.assertEqual(self.cli('--verify-cache', error=True)['phase'], 'verify')
        self.software_path.unlink()
        self.flags = ['--core', '--data-set']
        plan = self.approve()
        self.assertEqual(set(self.cli(*plan)['verified']), {'core', 'data_set'})
        self.flags = ['--core', '--with-filter']
        self.assertEqual(self.cli(error=True)['code'], 'data_set_required')
        self.flags = []
        self.assertEqual(self.cli(error=True)['code'], 'component_required')

    def test_reject_partial_cache_and_plan_drift_between_requests(self):
        approval = self.approve()
        def change(host, path, deadline, **options):
            self.software_path.write_text(json.dumps(dict(self.software, mirrors=['s3:test-backup'])))
            return self.reply(host, path, deadline, **options)
        self.app.http.side_effect = change
        self.assertEqual(self.cli(*approval, error=True)['code'], 'download_plan_mismatch')
        self.assertEqual(self.app.http.call_count, 1)
        self.assertFalse(self.desktop.target.exists())
        self.assertFalse(self.fx.live.exists())
        self.assertFalse(self.app.selection.exists())
