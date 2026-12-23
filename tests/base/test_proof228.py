"""Exercise offline filter approval and the real signed blocklist consumers."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as cli
from proxy_workbench.base import route_policy
from tests.support.offline_guard import offline_network


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SignedFilter(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cache = self.data / 'signed-assets'
        self.cache.mkdir(mode=0o700)
        self.selection = self.data / 'signed-filter.json'
        self.public = self.data / 'asset-publisher.pub'
        self.key = Ed25519PrivateKey.generate()
        self.public.write_text(self.key.public_key().public_bytes_raw().hex())
        self.pins = {}

    def tearDown(self):
        self.assertEqual(self.guard, [])

    def run_cli(self, *args, status=0):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = cli.main(list(map(str, args)))
        self.assertNotIn(self.key.private_bytes_raw().hex(), out.getvalue())
        self.assertNotIn(str(self.data), out.getvalue())
        self.assertEqual(rc, status, out.getvalue())
        return json.loads(out.getvalue())

    def prepare(self, version, rules='ads.example.test', *options):
        regions = self.data / 'regions.json'
        regions.write_bytes(b'{"tzdb":"2026a","cldr":"49","regions":{"DE":["de-DE","Europe/Berlin"]}}')
        assets = ['--asset', 'geodata', regions]
        if rules is not None:
            source = self.data / 'list.txt'
            source.write_text(rules + '\n')
            compiled = self.data / f'compiled-{version}.json'
            self.run_cli('domain-blocklist', 'compile', source, '--strict', '--output', compiled, *options)
            assets.extend(['--asset', 'filter', compiled])
        stdin = io.TextIOWrapper(io.BytesIO(self.key.private_bytes_raw().hex().encode()))
        with stdin, patch.object(sys, 'stdin', stdin):
            result = self.run_cli('asset-catalog', 'create', '--version', version, '--public-key-file', self.public,
                                  '--output', self.cache / f'v{version}', '--key-stdin', *assets)
        self.pins[version] = result['catalog_sha256']
        return result

    def select(self, version, *args, status=0, pin=None):
        return self.run_cli('asset-catalog', 'verify', '--version', version, '--public-key-file', self.public,
                            '--directory', self.cache / f'v{version}', '--filter', self.data,
                            '--confirm-sha256', pin or self.pins[version], *(args or ['--preview']), status=status)

    def approve(self, version):
        plan = self.select(version)
        self.assertEqual(plan['code'], 'filter_selection_planned')
        result = self.select(version, '--select-filter', plan['select_sha256'])
        self.assertTrue(result['applied'])
        self.assertEqual(result['code'], 'filter_selected')
        return plan['select_sha256']

    def consume(self, *args, status=0):
        return self.run_cli('domain-blocklist', *args, '--signed-filter', self.data, status=status)

    def test_review_selection_policy_and_export_are_explicit(self):
        created = self.prepare(7)
        plan = self.select(7, '--preview', '--target', 'ads.example.test')
        self.assertEqual(plan['preview']['filter'], dict(rules=1, exceptions=0, blocked=True, reason='listed'))
        self.assertFalse(self.selection.exists())
        self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'filter_unselected')
        self.approve(7)
        self.assertEqual(self.select(7)['code'], 'filter_current')
        self.assertTrue(self.consume('check', 'ads.example.test')['blocked'])
        base, output = self.data / 'base.json', self.data / 'copy.json'
        rules = dict(schema=1, rules=[dict(match='*.example.test', action='allow')])
        base.write_text(json.dumps(rules))
        merged = self.consume('policy', '--base', base, '--output', output)
        self.assertEqual(merged['emitted_blocks'], 1)
        self.assertEqual(json.loads(base.read_text()), rules)
        policy = route_policy.Policy(output.read_text())
        self.assertEqual(route_policy.dry_run(policy, 'ads.example.test')['action'], 'block')
        self.assertEqual(route_policy.dry_run(policy, 'other.example.test')['action'], 'allow')
        export = self.data / 'dns.txt'
        args = ('dns-export', '--output', export, '--confirm-sha256')
        self.assertEqual(self.consume(*args, '0' * 64, status=2)['error'], 'preview_changed')
        self.assertFalse(export.exists())
        self.consume(*args, created['assets']['filter']['sha256'])
        self.assertIn('ads.example.test', export.read_text().splitlines())

    def test_replay_older_cache_and_rollback_after_cache_loss_rejected(self):
        self.prepare(7)
        approval = self.approve(7)
        self.assertEqual(self.select(7, '--select-filter', approval, status=1)['code'], 'version_not_newer')
        self.prepare(8, '||metrics.example.test^', '--except-name', 'ok.metrics.example.test')
        self.assertTrue(self.consume('check', 'ads.example.test')['blocked'])
        self.assertEqual(self.select(7, status=1)['code'], 'version_not_newer')
        self.assertEqual(self.select(8, '--select-filter', approval, status=1)['code'], 'install_plan_mismatch')
        self.approve(8)
        self.assertEqual(self.consume('check', 'ok.metrics.example.test')['reason'], 'user_exception')
        self.assertTrue(self.consume('check', 'ad.metrics.example.test')['blocked'])
        self.assertFalse(self.consume('check', 'ads.example.test')['blocked'])
        (self.cache / 'v8').rename(self.data / 'away')
        self.assertEqual(self.select(7, status=1)['code'], 'version_not_newer')
        self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'file_unavailable')

    def test_recheck_whole_release_at_commit_and_consumption(self):
        created = self.prepare(7)
        self.assertEqual(self.select(7, pin='0' * 64, status=1)['code'], 'catalog_mismatch')
        approval = self.select(7)['select_sha256']
        root = self.cache / 'v7'
        source = root / 'filter.json'
        original = source.read_bytes()
        source.write_bytes(original.replace(b'ads', b'xyz'))
        self.assertEqual(self.select(7, '--select-filter', approval, status=1)['code'], 'asset_mismatch')
        self.assertFalse(self.selection.exists())
        source.write_bytes(original)
        self.approve(7)
        for name, code in (('catalog.sig', 'invalid_catalog_signature'), ('filter.json', 'asset_mismatch'),
                           ('geodata.json', 'asset_mismatch')):
            path = root / name
            raw = path.read_bytes()
            path.write_bytes(bytes(len(raw)))
            self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], code)
            path.write_bytes(raw)
        with patch('time.time', return_value=created['expires_at']):
            self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'catalog_expired')
        self.public.write_text('0' * 64)
        self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'publisher_changed')

    def test_missing_asset_and_corrupt_selection_fail_closed(self):
        self.prepare(7, None)
        self.assertEqual(self.select(7, status=1)['code'], 'filter_unavailable')
        self.prepare(8)
        self.approve(8)
        self.selection.write_bytes(b'{}')
        self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'invalid_filter_selection')
        self.prepare(9)
        self.assertEqual(self.select(9, status=1)['code'], 'invalid_filter_selection')
        self.assertEqual(self.selection.read_bytes(), b'{}')

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions and links')
    def test_link_or_private_storage_violation_blocks_read(self):
        self.prepare(7)
        self.approve(7)
        self.selection.chmod(0o644)
        self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'unsafe_permissions')
        self.selection.chmod(0o600)
        original = self.selection.rename(self.data / 'original')
        self.selection.symlink_to(original)
        self.assertEqual(self.consume('check', 'ads.example.test', status=2)['error'], 'unsafe_path')
