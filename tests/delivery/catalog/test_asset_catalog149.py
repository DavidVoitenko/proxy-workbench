"""Offline asset releases. Only temporary keys, synthetic data and fake HTTPS."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as catalog
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.vpn import distribution as dist


class Response(io.BytesIO):
    def __init__(self, body=b'', status=200, **headers):
        super().__init__(body)
        self.status = status
        self.getheader = headers.get


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class AssetCatalogTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cache = self.home / 'cache'
        self.release = self.home / 'release'
        self.key = Ed25519PrivateKey.generate()
        self.public = self.home / 'publisher.pub'
        self.public.write_text(self.key.public_key().public_bytes_raw().hex() + '\n')
        self.geodata = self.home / 'regions.json'
        self.geodata.write_bytes(b'{"tzdb":"2026a","cldr":"49.0","regions":{"DE":["de-DE","Europe/Berlin"]}}')
        self.http = self.enterContext(patch.object(dist, 'HTTPSConnection'))
        self.calls = []

    def cli(self, *args, version=7, seed=None):
        stdout = io.StringIO()
        private = (seed or self.key).private_bytes_raw().hex()
        stdin = io.TextIOWrapper(io.BytesIO(private.encode()))
        with stdin, redirect_stdout(stdout), patch.object(sys, 'stdin', stdin):
            rc = catalog.main([*map(str, args), '--version', str(version), '--public-key-file', str(self.public)])
        result = json.loads(stdout.getvalue())
        for secret in (private, str(self.home), 'PRIVATE', 'bucket-a'):
            self.assertNotIn(secret, stdout.getvalue())
        self.assertEqual(rc, 0 if result['ok'] else 1)
        return result

    def create(self, *extra, **options):
        return self.cli('create', '--output', self.release, '--key-stdin', '--asset', 'geodata', self.geodata,
                        *extra, **options)

    def verify(self, folder=None, version=7):
        return self.cli('verify', '--directory', folder or self.release, version=version)

    def fetch(self, version=7, mirrors=('gcs:bucket-a', 's3:bucket-b')):
        return self.cli('fetch', '--cache', self.cache, *(part for item in mirrors for part in ('--mirror', item)),
                        version=version)

    def serve(self, *responses):
        self.calls = []
        def connection(host, timeout):
            conn = Mock()
            self.calls.append((host, conn))
            reply = responses[len(self.calls) - 1]
            if isinstance(reply, BaseException):
                conn.getresponse.side_effect = reply
            else:
                conn.getresponse.return_value = Response(reply) if isinstance(reply, bytes) else reply
            return conn
        self.http.side_effect = connection

    def release_bytes(self):
        return [(self.release / name).read_bytes() for name in ('catalog.json', 'catalog.sig', 'geodata.json')]

    def test_roundtrip_all_formats_and_exact_mirror_order(self):
        blocklist = self.home / 'compiled.json'
        blocklist.write_bytes(b'{"kind":"proxy-workbench-domain-blocklist","schema":1,'
                              b'"block":["ad.example.invalid"],"exceptions":[]}')
        demo = profile_gallery.DEFAULT_GALLERY / 'demo-public-api.json'
        created = self.create('--asset', 'filter', blocklist, '--asset', 'profile', demo)
        self.assertEqual(created['code'], 'catalog_created')
        self.assertEqual(self.verify()['catalog_sha256'], created['catalog_sha256'])
        self.http.assert_not_called()
        raw, sig, geo = self.release_bytes()
        self.key.public_key().verify(sig, b'proxy-workbench/asset-catalog/v1\0' + raw)
        self.serve(raw, sig, Response(status=503), blocklist.read_bytes(), geo, demo.read_bytes())
        result = self.fetch()
        self.assertEqual(result['code'], 'catalog_fetched')
        self.assertEqual(result['assets'], created['assets'])
        self.assertEqual(result['catalog_sha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(self.verify(self.cache / 'v7')['code'], 'catalog_verified')
        objects = ['catalog.json', 'catalog.sig', 'filter.json', 'filter.json', 'geodata.json', 'profile.json']
        for index, ((host, conn), name) in enumerate(zip(self.calls, objects, strict=True)):
            self.assertEqual(host, 'storage.googleapis.com' if index < 3 else 's3.amazonaws.com')
            bucket = 'bucket-a' if index < 3 else 'bucket-b'
            conn.request.assert_called_once_with('GET', f'/{bucket}/proxy-workbench/assets/v7/{name}',
                                                 headers={'Accept-Encoding': 'identity', 'User-Agent': 'ProxyWorkbench'})
            target = self.cache / 'v7' / name
            self.assertEqual(target.read_bytes(), (self.release / name).read_bytes())
            if os.name == 'posix':
                self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        self.assertEqual(set(self.cache.iterdir()), {self.cache / '.lock', self.cache / 'v7'})

    def test_bad_content_or_redirect_never_advances_to_another_mirror(self):
        self.create()
        raw, sig, geo = self.release_bytes()
        for responses, code in [([raw + b' ', sig], 'invalid_catalog_signature'),
                                ([raw, bytes(64)], 'invalid_catalog_signature'),
                                ([Response(status=302, Location='https://PRIVATE')], 'download_refused'),
                                ([Response(status=206)], 'asset_mismatch'),
                                ([Response(raw, **{'Content-Encoding': 'gzip'})], 'asset_mismatch'),
                                ([Response(raw, **{'Content-Length': '99999999'})], 'asset_mismatch'),
                                ([raw, sig, geo[:-1]], 'asset_mismatch'),
                                ([raw, sig, geo + b'!'], 'asset_mismatch'),
                                ([raw, sig, geo.replace(b'2026', b'2025')], 'asset_mismatch')]:
            with self.subTest(code=code):
                self.serve(*responses)
                self.assertEqual(self.fetch()['code'], code)
                self.assertEqual(len(self.calls), len(responses))
                self.assertEqual(list(self.cache.iterdir()), [self.cache / '.lock'])

    def test_version_key_and_lifetime_checked_before_payload(self):
        with patch.object(catalog.time, 'time', return_value=1800000000):
            self.assertTrue(self.create('--valid-days', '1')['ok'])
        raw, sig, _ = self.release_bytes()
        for now, version, code in [(1800000000 - 1, 7, 'catalog_not_yet_valid'),
                                   (1800000000 + 86400, 7, 'catalog_expired'),
                                   (1800000000, 8, 'version_mismatch')]:
            with self.subTest(code=code), patch.object(catalog.time, 'time', return_value=now):
                self.serve(raw, sig)
                self.assertEqual(self.fetch(version)['code'], code)
        self.public.write_text(Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex())
        self.serve(raw, sig)
        self.assertEqual(self.fetch()['code'], 'invalid_catalog_signature')

    def test_replay_downgrade_and_changed_local_catalog_rejected_before_network(self):
        self.create()
        self.serve(TimeoutError('PRIVATE'), *self.release_bytes())
        self.assertTrue(self.fetch()['ok'])
        self.http.reset_mock()
        for version in (6, 7):
            self.assertEqual(self.fetch(version)['code'], 'version_not_newer')
        folder = self.cache / 'v7'
        (folder / 'geodata.json').write_bytes(b'PRIVATE')
        self.assertEqual(self.verify(folder)['code'], 'asset_mismatch')
        (folder / 'catalog.json').write_bytes(b'{}')
        self.assertEqual(self.fetch(8)['code'], 'invalid_catalog_signature')
        self.http.assert_not_called()

    def test_signed_unknown_fields_paths_types_and_invalid_data_refused(self):
        self.create()
        raw, _, _ = self.release_bytes()
        bad = b'PRIVATE'
        pin = dict(size=len(bad), sha256=hashlib.sha256(bad).hexdigest())
        for change, code in [(dict(url='PRIVATE'), 'invalid_catalog'),
                             (dict(publisher='0' * 64), 'invalid_catalog'),
                             (dict(assets={'../outside': pin}), 'invalid_catalog'),
                             (dict(assets={'filter': dict(pin, size=True)}), 'invalid_catalog'),
                             (dict(assets={'geodata': pin}), 'invalid_asset')]:
            changed = catalog._json(dict(json.loads(raw), **change))
            self.serve(changed, self.key.sign(catalog._DOMAIN + changed), bad)
            self.assertEqual(self.fetch()['code'], code)
            self.assertEqual(len(self.calls), 3 if code == 'invalid_asset' else 2)
            self.assertFalse((self.cache / 'v7').exists())

    def test_invalid_inputs_are_not_published_or_echoed(self):
        self.assertEqual(self.create(seed=Ed25519PrivateKey.generate())['code'], 'private_key_mismatch')
        for kind in ('program', 'geodata', 'filter', 'profile'):
            self.assertFalse(self.create('--asset', kind, self.geodata)['ok'])
        self.geodata.write_bytes(b'{}')
        self.assertEqual(self.create()['code'], 'invalid_asset')
        self.assertFalse(self.release.exists())
        for mirrors in (('github',), ('s3:bucket-a',) * 2, ('https://PRIVATE',), ('gcs:bucket/../../',)):
            self.assertEqual(self.fetch(mirrors=mirrors)['code'], 'invalid_mirrors')
        error = io.StringIO()
        with redirect_stderr(error), self.assertRaises(SystemExit) as caught:
            self.cli('fetch', '--cache', self.cache, '--mirror', 's3:bucket-a', version='PRIVATE')
        self.assertEqual(caught.exception.code, 2)
        self.assertNotIn('PRIVATE', error.getvalue())
        self.assertFalse(self.cache.exists())
        self.http.assert_not_called()

    def test_expiry_during_transfer_and_failure_keep_old_release_intact(self):
        start = 1800000000
        with patch.object(catalog.time, 'time', return_value=start):
            self.create('--valid-days', '1')
            self.serve(*self.release_bytes())
            self.assertTrue(self.fetch()['ok'])
        self.release = self.home / 'next'
        with patch.object(catalog.time, 'time', return_value=start + 86400) as clock:
            self.create('--valid-days', '1', version=8)
            raw, sig, geo = self.release_bytes()
            class Delayed(Response):
                def read(self, size):
                    clock.return_value += 86400
                    return super().read(size)
            self.serve(raw, sig, Delayed(geo))
            self.assertEqual(self.fetch(8)['code'], 'catalog_expired')
            self.assertFalse((self.cache / 'v8').exists())
            self.assertEqual((self.cache / 'v7/geodata.json').read_bytes(), self.geodata.read_bytes())
            clock.return_value = start + 86400
            self.serve(raw, sig, geo)
            self.assertTrue(self.fetch(8)['ok'])
            self.assertEqual(self.verify(self.cache / 'v7')['code'], 'catalog_expired')
            self.assertTrue(self.verify(self.cache / 'v8', version=8)['ok'])

    def test_local_directory_and_external_key_boundaries(self):
        self.create()
        original = self.release_bytes()
        self.assertEqual(self.create()['code'], 'destination_exists')
        self.assertEqual(self.release_bytes(), original)
        stray = self.release / 'other.json'
        stray.write_bytes(b'{}')
        self.assertEqual(self.verify()['code'], 'unexpected_mirror_file')
        self.public = self.public.rename(self.release / 'untrusted.pub')
        self.assertEqual(self.verify()['code'], 'external_file_required')
        self.http.assert_not_called()

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and permissions')
    def test_symlink_and_insecure_cache_rejected(self):
        self.cache.symlink_to(self.home, target_is_directory=True)
        self.assertEqual(self.fetch()['code'], 'unsafe_path')
        self.cache = self.home / 'shared'
        self.cache.mkdir()
        self.cache.chmod(0o755)
        self.assertEqual(self.fetch()['code'], 'unsafe_permissions')
        linked = self.home / 'linked.json'
        linked.symlink_to(self.geodata)
        self.geodata = linked
        self.assertEqual(self.create()['code'], 'unsafe_path')
        self.assertFalse(self.release.exists())
        self.http.assert_not_called()
