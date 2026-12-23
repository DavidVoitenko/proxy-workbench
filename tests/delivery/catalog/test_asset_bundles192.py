"""Select, use and restore owner bundles with the installed command and fake HTTPS."""
from contextlib import asynccontextmanager, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

from proxy_workbench import __main__ as cli
from proxy_workbench.delivery.catalog import releases as catalog, bundles
from proxy_workbench.proxies.results import check_bundle
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.sources import bundle as source_bundle
from tests.delivery.catalog import test_asset_catalog149 as fixtures
from tests.proxies.results import test_check_bundle as checks
from tests.proxies.sources import test_source_bundle as sources


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SignedBundles(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'workbench'
        self.data.mkdir(mode=0o700)
        self.cache = self.data / 'signed-assets'
        self.selection = self.data / 'signed-bundles.json'
        self.key = Ed25519PrivateKey.generate()
        self.public = self.data / 'asset-publisher.pub'
        self.public.write_text(self.key.public_key().public_bytes_raw().hex())
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(self.data)))
        self.http = self.enterContext(patch.object(catalog.dist, '_response', side_effect=self.reply))
        self.pins = {}

    def reply(self, host, path, deadline):
        if host == 'storage.googleapis.com':
            return fixtures.Response(status=503)
        self.assertEqual(host, 's3.amazonaws.com')
        self.assertTrue(path.startswith('/backup-bucket/proxy-workbench/assets/v'))
        return fixtures.Response((self.home / path.split('/')[-2] / path.split('/')[-1]).read_bytes())

    def invoke(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf), redirect_stderr(buf):
            status = cli.main(list(map(str, args)))
        return status, buf.getvalue()

    def asset(self, action, version, *args):
        seed = self.key.private_bytes_raw().hex()
        stdin = io.TextIOWrapper(io.BytesIO(seed.encode()))
        with stdin, patch.object(sys, 'stdin', stdin):
            status, text = self.invoke('asset-catalog', action, '--version', version,
                                       '--public-key-file', self.public, *args)
        for value in (str(self.home), seed, sources.MARKER, 'service.invalid'):
            self.assertNotIn(value, text)
        result = json.loads(text)
        self.assertEqual(status, 0 if result['ok'] else 1)
        return result

    def fetch(self, version, kinds=('source_bundle', 'check_bundle')):
        contents = dict(source_bundle=sources.document(sources.ROW),
                        check_bundle=checks._dump(checks._base_bundle()),
                        geodata=b'{"tzdb":"2026a","cldr":"49","regions":{"DE":["de-DE","Europe/Berlin"]}}')
        assets = []
        for kind in kinds:
            path = self.home / (kind + '.json')
            path.write_bytes(contents[kind])
            assets.extend(['--asset', kind, path])
        created = self.asset('create', version, '--output', self.home / f'v{version}', '--key-stdin', *assets)
        pin = self.pins[version] = created['catalog_sha256']
        result = self.asset('fetch', version, '--cache', self.cache, '--mirror', 'gcs:first-bucket',
                            '--mirror', 's3:backup-bucket', '--confirm-sha256', pin)
        self.assertEqual(result['code'], 'catalog_fetched')
        self.http.reset_mock()

    def choose(self, version, *action):
        return self.asset('verify', version, '--directory', self.cache / f'v{version}', '--bundles', self.data,
                          '--confirm-sha256', self.pins[version], *(action or ['--preview']))

    def select(self, version):
        self.fetch(version)
        plan = self.choose(version)
        self.assertEqual(plan['code'], 'bundle_selection_planned')
        done = self.choose(version, '--select-bundles', plan['select_sha256'])
        self.assertEqual(done['code'], 'bundles_selected')

    def test_public_preview_and_combined_run_with_fake_list_and_health_service(self):
        self.select(7)
        for command in ('source-bundle', 'check-bundle'):
            status, text = self.invoke(command, 'preview', '@signed', '--data', self.data)
            self.assertEqual(status, 0, text)
            self.assertNotIn(sources.MARKER, text)
            self.assertNotIn(str(self.data), text)
        self.assertEqual(self.invoke('check-bundle', 'preview', '@signed', '--data', self.data,
                                     '--allow-host', 'other.service.invalid')[0], 2)
        fetched, checked = [], []

        @asynccontextmanager
        async def respond(client, url, allow_private=False, headers=None):
            fetched.append(url)
            transport = httpx.MockTransport(lambda req: httpx.Response(200, content=b'192.0.2.7:8080\n'))
            async with httpx.AsyncClient(transport=transport, trust_env=False) as mock:
                async with mock.stream('GET', url) as response:
                    yield response

        def evaluate(request):
            checked.append(str(request.url))
            return httpx.Response(200, json={'ok': True})

        with patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(self.home / 'elsewhere')), \
                patch.object(proxytool, 'normalize', proxytool.normalize_custom), \
                patch.object(proxytool, '_source_stream', respond), checks._fake_http(evaluate):
            status, text = self.invoke('run', '--data', self.data, '--source-bundle', '@signed',
                                       '--check-bundle', '@signed', '--attempts', '1', '--workers', '1',
                                       '--prefilter', '0', '--rate', '0', '--check-as-collected')
        self.assertEqual(status, 0, text)
        self.assertEqual(fetched, [sources.ROW['url']])
        self.assertEqual(checked, ['https://api.service.invalid/api/health'])
        self.assertFalse((self.data / 'gui-settings.json').exists())
        self.http.assert_not_called()

    def test_rollback_only_to_previous_exact_release_and_replay_refusal(self):
        self.select(7)
        self.select(8)
        prior = self.choose(7)
        self.assertEqual(prior['code'], 'bundle_restore_planned')
        self.assertEqual(self.choose(7, '--select-bundles', prior['restore_sha256'])['code'], 'install_plan_mismatch')
        result = self.choose(7, '--restore-bundles', prior['restore_sha256'])
        self.assertEqual(result['current']['version'], 7)
        self.assertEqual(result['highest_version'], 8)
        self.assertEqual(self.choose(8)['code'], 'version_not_newer')
        self.assertEqual(self.choose(7)['code'], 'version_not_newer')
        self.assertEqual(self.invoke('source-bundle', 'check', '@signed')[0], 0)
        self.select(9)

    def test_stale_plan_and_inflight_change_are_refused(self):
        self.select(7)
        args = SimpleNamespace(data=self.data, check_bundle='@signed', source_bundle='@signed')
        bundles.pin(args)
        self.assertEqual(check_bundle.load_bundle('@signed', options=args).checks[0].id, 'api_health')
        self.fetch(8)
        self.fetch(9)
        stale = self.choose(9)['select_sha256']
        self.assertTrue(self.choose(8, '--select-bundles', self.choose(8)['select_sha256'])['ok'])
        before = self.selection.read_bytes()
        self.assertEqual(self.choose(9, '--select-bundles', stale)['code'], 'install_plan_mismatch')
        with self.assertRaisesRegex(source_bundle.BundleError, 'bundle_selection_changed'):
            source_bundle.load_bundle('@signed', options=args)
        self.assertEqual(self.selection.read_bytes(), before)

    def test_key_signature_pin_payload_expiry_and_incomplete_selection_fail_closed(self):
        self.select(7)
        args = SimpleNamespace(data=self.data, source_bundle='@signed')
        bundles.pin(args)
        path = self.cache / 'v7'
        for file in (path / 'source_bundle.json', path / 'catalog.sig', path / 'catalog.json', self.public,
                     self.selection):
            with self.subTest(file=file.name):
                saved = file.read_bytes()
                file.write_bytes(saved[:-1] + bytes([saved[-1] ^ 1]))
                self.assertEqual(self.invoke('source-bundle', 'check', '@signed')[0], 2)
                with self.assertRaises(source_bundle.BundleError):
                    source_bundle.load_bundle('@signed', options=args)
                file.write_bytes(saved)
        expires = json.loads((path / 'catalog.json').read_bytes())['expires_at']
        with patch.object(catalog.time, 'time', return_value=expires):
            self.assertEqual(self.invoke('check-bundle', 'check', '@signed')[0], 2)
        self.http.assert_not_called()

    def test_wrong_kind_location_and_unconfirmed_changes_leave_data_alone(self):
        self.fetch(7, ('geodata',))
        self.assertEqual(self.choose(7)['code'], 'bundles_unavailable')
        self.fetch(8, ('source_bundle',))
        other = self.asset('verify', 8, '--directory', self.home / 'v8', '--bundles', self.data,
                           '--confirm-sha256', self.pins[8], '--preview')
        self.assertEqual(other['code'], 'bundle_location_mismatch')
        self.assertEqual(self.choose(8, '--select-bundles', '0' * 64)['code'], 'install_plan_mismatch')
        self.assertFalse(self.selection.exists())
        self.assertTrue(self.choose(8, '--select-bundles', self.choose(8)['select_sha256'])['ok'])
        self.assertEqual(self.invoke('check-bundle', 'check', '@signed')[0], 2)
        with self.assertRaisesRegex(bundles.VpnError, 'check_bundle_unavailable'):
            bundles.pin(SimpleNamespace(data=self.data, check_bundle='@signed'))
        self.http.assert_not_called()

    def test_explicit_folder_and_exact_pin_even_after_resigning(self):
        self.select(7)
        with patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(self.home / 'elsewhere')):
            self.assertEqual(self.invoke('check-bundle', 'check', '@signed')[0], 2)
            self.assertEqual(self.invoke('check-bundle', 'check', '@signed', '--data', self.data)[0], 0)
        path = self.cache / 'v7'
        manifest = path / 'catalog.json'
        doc = json.loads(manifest.read_bytes())
        doc['expires_at'] -= 1
        raw = catalog._json(doc)
        manifest.write_bytes(raw)
        (path / 'catalog.sig').write_bytes(self.key.sign(catalog._DOMAIN + raw))
        self.assertTrue(self.asset('verify', 7, '--directory', path)['ok'])
        status, text = self.invoke('source-bundle', 'preview', '@signed')
        self.assertEqual(status, 2)
        self.assertIn('catalog_mismatch', text)
        self.http.assert_not_called()

    def test_failed_or_expired_restore_keeps_latest_choice(self):
        self.select(7)
        self.select(8)
        prior = self.choose(7)
        current = self.selection.read_bytes()
        manifest = self.cache / 'v7' / 'catalog.json'
        expires = json.loads(manifest.read_bytes())['expires_at']
        with patch.object(catalog.time, 'time', return_value=expires):
            self.assertEqual(self.choose(7, '--restore-bundles', prior['restore_sha256'])['code'],
                             'catalog_expired')
        (self.cache / 'v7' / 'source_bundle.json').write_bytes(b'{}')
        self.assertEqual(self.choose(7, '--restore-bundles', prior['restore_sha256'])['code'],
                         'asset_mismatch')
        self.assertEqual(self.selection.read_bytes(), current)
        self.assertEqual(self.invoke('source-bundle', 'check', '@signed')[0], 0)
        self.http.assert_not_called()

    def test_failed_publication_preserves_choice_and_corrupt_state_never_resets_floor(self):
        self.select(7)
        original = self.selection.read_bytes()
        self.fetch(8)
        plan = self.choose(8)['select_sha256']
        with patch.object(os, 'replace', side_effect=OSError):
            self.assertFalse(self.choose(8, '--select-bundles', plan)['ok'])
        self.assertEqual(self.selection.read_bytes(), original)
        self.selection.write_bytes(b'{}')
        self.assertEqual(self.choose(8)['code'], 'invalid_bundle_selection')
        self.assertEqual(self.selection.read_bytes(), b'{}')

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and permissions')
    def test_private_selection_and_protected_cache(self):
        self.select(7)
        self.assertEqual(self.selection.stat().st_mode & 0o777, 0o600)
        self.cache.chmod(0o755)
        self.assertEqual(self.invoke('source-bundle', 'check', '@signed')[0], 2)
        self.cache.chmod(0o700)
        moved = self.selection.rename(self.home / 'moved')
        self.selection.symlink_to(moved)
        self.assertEqual(self.invoke('source-bundle', 'check', '@signed')[0], 2)
