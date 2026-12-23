"""Exercise the data release CLI with synthetic files and a memory-only mirror."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery.catalog import releases as catalog
from proxy_workbench.proxies.results import check_bundle


class Reply(io.BytesIO):
    status = 200

    def getheader(self, name, default=None):
        return default


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DataMirrorTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
        self.public = self.home / 'publisher.pub'
        self.public.write_text(self.key.public_key().public_bytes_raw().hex())
        self.release = self.home / 'release'
        self.cache = self.home / 'cache'
        self.payload = {
            'filter': dict(kind='proxy-workbench-domain-blocklist', schema=1,
                           block=['*.example.invalid'], exceptions=['allow.example.invalid']),
            'geodata': dict(tzdb='2026a', cldr='49', regions={'AA': ['aa-AA', 'Test/A', 'Test/B']}),
            'source_bundle': dict(schema_version=1, sources=[
                dict(kind='http', url='https://list.example.invalid/source')] * 2),
            'check_bundle': dict(version=1, name='Demo', templates={
                'check': dict(rules=[dict(type='status', codes=[200])])},
                checks=[dict(id='ok', template='check', origin='https://check.example.invalid', path='/status')]),
        }
        self.mirror = {}
        self.transport = self.enterContext(patch.object(catalog.dist, '_response', side_effect=self.reply))
        for call in ('socket.getaddrinfo', 'socket.socket.connect', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError(call)))

    def reply(self, host, path, deadline):
        self.assertEqual(host, 'storage.googleapis.com')
        self.assertTrue(path.startswith('/test-bucket/proxy-workbench/assets/v7/'))
        return Reply(self.mirror[path.rsplit('/', 1)[1]])

    def cli(self, *args):
        buf = io.StringIO()
        seed = self.key.private_bytes_raw().hex()
        stdin = io.TextIOWrapper(io.BytesIO(seed.encode()))
        with redirect_stdout(buf), stdin, patch.object(sys, 'stdin', stdin):
            code = entry.main(['asset-catalog', *map(str, args), '--version', '7', '--public-key-file', str(self.public)])
        for marker in (str(self.home), seed, 'example.invalid', '/status', 'PRIVATE'):
            self.assertNotIn(marker, buf.getvalue())
        report = json.loads(buf.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        return report

    def create(self):
        args = []
        for kind, value in self.payload.items():
            path = self.home / (kind + '.json')
            path.write_bytes(json.dumps(value).encode())
            args.extend(['--asset', kind, path])
        report = self.cli('create', '--output', self.release, '--key-stdin', *args)
        if report['ok']:
            self.mirror = {p.name: p.read_bytes() for p in self.release.iterdir()}
        return report

    def fetch(self, *args):
        return self.cli('fetch', '--cache', self.cache, '--mirror', 'gcs:test-bucket', *args)

    def test_signed_download_and_offline_preview(self):
        created = self.create()
        self.assertEqual(created['code'], 'catalog_created')
        pin = ['--confirm-sha256', created['catalog_sha256']]
        self.transport.assert_not_called()
        self.assertEqual(self.fetch(*pin)['assets'], created['assets'])
        self.assertEqual(self.transport.call_count, len(self.mirror))
        self.transport.reset_mock()
        folder = self.cache / 'v7'
        args = ['verify', '--directory', folder, *pin]
        self.assertNotIn('preview', self.cli(*args))
        for name, blocked, reason in [('allow', False, 'user_exception'), ('ads', True, 'listed')]:
            report = self.cli(*args, '--preview', '--country', 'aa', '--target', name + '.example.invalid')
            self.assertEqual(report['code'], 'catalog_verified')
            preview = report['preview']
            self.assertEqual(preview['filter'], dict(rules=1, exceptions=1, blocked=blocked, reason=reason))
            self.assertEqual(preview['geodata'], dict(tzdb='2026a', cldr='49', countries=1,
                                                      country='AA', language='aa-AA', zones=['Test/A', 'Test/B']))
            self.assertEqual(preview['source_bundle'], dict(unique=1, duplicates=1))
            bundle = check_bundle.parse_bundle(self.mirror['check_bundle.json'])
            self.assertEqual(preview['check_bundle'], dict(checks=1, hosts=1, rule_types=['status'],
                                                          config_sha256=bundle.config_sha256))
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, self.mirror)
        self.transport.assert_not_called()

    def test_pin_stops_second_signed_release_with_same_number_before_data(self):
        pin = self.create()['catalog_sha256']
        self.release = self.home / 'second'
        self.payload['geodata']['tzdb'] = '2026b'
        self.assertNotEqual(self.create()['catalog_sha256'], pin)
        self.assertEqual(self.fetch('--confirm-sha256', 'PRIVATE')['code'], 'invalid_digest')
        self.transport.assert_not_called()
        self.assertEqual(self.fetch('--confirm-sha256', pin)['code'], 'catalog_mismatch')
        self.assertEqual(self.transport.call_count, 2)
        report = self.cli('verify', '--directory', self.release, '--preview', '--confirm-sha256', pin)
        self.assertEqual(report, dict(ok=False, code='catalog_mismatch'))
        self.assertFalse((self.cache / 'v7').exists())

    def test_mixed_files_and_signed_invalid_payloads_never_published(self):
        self.create()
        original = self.mirror.copy()
        for kind, raw in [('filter', b'{}'), ('geodata', b'{"regions":{}}'),
                          ('source_bundle', b'{"schema_version":1,"sources":[{"kind":"http",'
                                            b'"url":"https://list.example.invalid/?PRIVATE"}]}'),
                          ('check_bundle', b'{"version":1,"exec":"PRIVATE"}')]:
            with self.subTest(kind=kind):
                self.mirror = original.copy()
                name = kind + '.json'
                self.mirror[name] = self.mirror[name].replace(b'example.invalid', b'example.example').replace(
                    b'2026a', b'2026b')
                self.assertEqual(self.fetch()['code'], 'asset_mismatch')
                doc = json.loads(self.mirror['catalog.json'])
                doc['assets'][kind] = dict(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                self.mirror[name] = raw
                self.mirror['catalog.json'] = catalog._json(doc)
                self.mirror['catalog.sig'] = self.key.sign(catalog._DOMAIN + self.mirror['catalog.json'])
                self.assertEqual(self.fetch()['code'], 'invalid_asset')
                self.assertFalse((self.cache / 'v7').exists())

    def test_preview_fails_closed_for_wrong_selection_or_late_file_change(self):
        self.create()
        args = ['verify', '--directory', self.release]
        self.assertEqual(self.cli(*args, '--country', 'AA')['code'], 'preview_required')
        self.assertEqual(self.cli(*args, '--preview', '--country', 'ZZ')['code'], 'country_unavailable')
        self.assertEqual(self.cli(*args, '--preview', '--target', 'PRIVATE@')['code'], 'invalid_target')
        original = catalog._preview

        def change(kind, data, options):
            if kind == 'source_bundle':
                (self.release / 'filter.json').write_bytes(b'{}')
            return original(kind, data, options)

        with patch.object(catalog, '_preview', side_effect=change):
            self.assertEqual(self.cli(*args, '--preview'), dict(ok=False, code='changed_file'))
        self.transport.assert_not_called()

    def test_source_and_check_formats_cannot_be_interchanged(self):
        for kind, wrong in [('check_bundle', 'source_bundle'), ('source_bundle', 'check_bundle')]:
            with self.subTest(kind=kind), patch.object(self, 'payload', {kind: self.payload[wrong]}):
                self.assertEqual(self.create()['code'], 'invalid_asset')
                self.assertFalse(self.release.exists())
        self.transport.assert_not_called()
