"""Built-in Desktop update keys with synthetic catalogs and inert installers."""
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.desktop.updates import desktop
from proxy_workbench.delivery import update_preflight as checks
from tests.desktop.updates import test_installer171 as installation
from tests.delivery import test_mirror_update185 as mirror
from tests.delivery import test_update_mirrors170 as source


def public_key():
    return Ed25519PrivateKey.generate().public_key().public_bytes_raw()


class Build(unittest.TestCase):
    def test_split_trust_and_rejected_reuse(self):
        tools = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'packaging/build_asset_wheel.py'))
        stage = Path(self.enterContext(tempfile.TemporaryDirectory()))
        assets, updates = public_key(), public_key()
        with self.assertRaises(ValueError):
            tools['stage'](stage, assets, desktop=assets)
        with self.assertRaises(ValueError):
            tools['stage'](stage, assets, desktop=updates[:-1])
        tools['stage'](stage, assets, desktop=updates)
        for name, key, other in [('MODULE', assets, updates), ('DESKTOP_MODULE', updates, assets)]:
            code = (stage / tools[name]).read_bytes()
            self.assertNotIn(tools['MARKER'], code)
            self.assertIn(key.hex().encode(), code)
            self.assertNotIn(other.hex().encode(), code)
        self.assertIsNone(checks._BUILTIN_PUBLISHER)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class Provisioned(unittest.TestCase):
    stage = mirror.MirrorHandoff.stage
    verify_desktop = mirror.MirrorHandoff.verify_desktop

    def setUp(self):
        mirror.MirrorHandoff.setUp(self)
        self.key.rename(self.key.with_suffix('.saved'))
        self.pin = bytes.fromhex(self.fx.public)
        self.enterContext(patch.object(checks, '_BUILTIN_PUBLISHER', self.pin))
        self.fetch_args = ['--fetch-version', self.fx.version, '--cache', self.fx.cache,
                           '--mirror', 'gcs:test-first', '--confirm-sha256', source.digest(self.fx.catalog)]

    def test_fetch_stage_and_preview_with_no_workspace_key(self):
        self.assertEqual(self.fx.cli(*self.fetch_args)['code'], 'update_fetched')
        self.assertEqual(self.stage()['code'], 'update_staged')
        self.verify_desktop()
        result = self.fx.cli('--catalog', self.catalog, '--release-dir', self.folder, '--data', self.data)
        self.assertEqual(result['code'], 'preview_only')
        self.assertFalse(self.key.exists())
        self.assertEqual(self.fx.transport.call_count, 2)

    def test_wrong_key_cannot_request_or_enable_a_different_signer(self):
        other = public_key().hex()
        self.assertEqual(self.fx.cli(*self.fetch_args, '--publisher-key', other)['code'],
                         'publisher_key_mismatch')
        self.fx.transport.assert_not_called()
        self.key.write_text(other)
        with self.assertRaisesRegex(checks.Refusal, 'publisher_key_mismatch'):
            desktop._read_key(self.key)
        self.key.write_text(self.fx.public.upper())
        self.assertEqual(desktop._read_key(self.key)[1].lower(), self.fx.public)
        with patch.object(checks, '_BUILTIN_PUBLISHER', b'x'):
            self.assertEqual(self.fx.cli(*self.fetch_args)['code'], 'trusted_public_key_required')
            self.fx.transport.assert_not_called()
        with patch.object(checks, '_BUILTIN_PUBLISHER', bytes.fromhex(other)):
            with self.assertRaisesRegex(checks.Refusal, 'publisher_key_mismatch'):
                checks._verify_catalog(self.fx.sign(), self.fx.public, require_newer=True)

    def test_disallow_late_local_key_even_if_same(self):
        stamp, key = desktop._read_key(self.key)
        self.assertEqual((stamp, key), (None, self.fx.public))
        self.key.write_text(key)
        with self.assertRaisesRegex(checks.Refusal, 'changed_during_check'):
            desktop._require_key(self.key, stamp)
        self.key.write_text('bad')
        with self.assertRaisesRegex(checks.Refusal, 'trusted_public_key_required'):
            desktop._read_key(self.key)

    def test_cache_is_not_staged_on_conflicting_key(self):
        self.assertEqual(self.fx.cli(*self.fetch_args)['code'], 'update_fetched')
        self.key.write_text(public_key().hex())
        self.assertEqual(self.stage()['code'], 'publisher_key_mismatch')
        self.assertFalse(self.folder.exists())


class Handoff(unittest.TestCase):
    def test_windows_handoff_without_external_key(self):
        case = installation.Installer()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.anchor.rename(case.anchor.with_suffix('.saved'))
        self.enterContext(patch.object(checks, '_BUILTIN_PUBLISHER', bytes.fromhex(case.public)))
        finish = case.shutdown()
        self.assertEqual(finish(), 0)
        case.launch.assert_called_once()
        self.assertFalse(case.anchor.exists())

    def test_no_launch_if_key_appears_during_shutdown(self):
        case = installation.Installer()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.anchor.rename(case.anchor.with_suffix('.saved'))
        self.enterContext(patch.object(checks, '_BUILTIN_PUBLISHER', bytes.fromhex(case.public)))
        finish = case.shutdown()
        case.anchor.write_text(case.public)
        self.assertNotEqual(finish(), 0)
        case.launch.assert_not_called()
