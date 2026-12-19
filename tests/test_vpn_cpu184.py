"""Switch pinned x86-64 builds explicitly, without installing or starting real software."""
import io
import json
import os
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from proxy_workbench import vpn_distribution as dist
from proxy_workbench import wireguard_port_guard as guard
from proxy_workbench.vpn_exits import VpnError
from tests import test_vpn_distribution as base
from tests import test_wireguard_guard171 as staged


@unittest.skipIf(os.name == 'nt' and dist.sys.version_info < (3, 13), 'private folder support')
class BaselineInstall(unittest.TestCase):
    release = base.Distribution.release
    cli = base.Distribution.cli

    def setUp(self):
        base.Distribution.setUp(self)
        self.standard = self.archive.read_bytes()
        self.compatible = self.home / 'baseline.gz'
        self.setup_manifest('v1.0.0', b'baseline1')

    def setup_manifest(self, version, raw, previous=None):
        target = 'linux-amd64-compatible'
        extra = self.release(target=target, version=version, binary=raw)
        self.compatible.write_bytes(self.archive.read_bytes())
        self.first = self.release(version=version, previous=previous)
        self.first['compatible'] = {key: dict(extra['targets'][target], archive=f'mihomo-{key}-{version}.gz')
                                    for key in dist.COMPATIBLE_TARGETS}
        self.manifest.write_text(json.dumps(self.first), encoding='utf-8')

    def test_cli_preserves_selection_repairs_and_switches_explicitly(self):
        self.assertEqual(dist.compatible_targets(), dist.COMPATIBLE_TARGETS)
        self.assertEqual(self.cli('--archive', self.compatible)['code'], 'archive_mismatch')
        self.assertTrue(self.cli('--archive', self.archive)['ok'])
        standard = dist.resolve(self.data)
        self.assertTrue(self.cli('--archive', self.compatible, '--cpu', 'compatible')['ok'])
        compatible, digest, version = dist.resolve_pinned(self.data)
        self.assertEqual(digest, base.sha(b'baseline1'))
        self.assertEqual(version, 'v1.0.0')
        self.assertNotEqual(standard, compatible)
        self.assertTrue(standard.exists())
        self.assertFalse(self.cli('--inventory')['rollback_available'])
        self.assertEqual(self.cli('--status')['cpu'], 'compatible')
        self.assertEqual(self.cli('--archive', self.archive)['code'], 'archive_mismatch')
        self.assertEqual(self.cli('--archive', self.compatible)['cpu'], 'compatible')
        compatible.chmod(0o600)
        compatible.write_bytes(b'wrongbyte')
        self.assertEqual(self.cli('--inventory')['active']['code'], 'binary_mismatch')
        self.assertFalse(self.cli('--repair', self.archive)['ok'])
        self.assertEqual(self.cli('--repair', self.compatible)['cpu'], 'compatible')
        self.assertNotIn('cpu', self.cli('--archive', self.archive, '--cpu', 'standard'))
        self.assertEqual(standard, dist.resolve(self.data))
        self.assertFalse(self.cli('--rollback')['ok'])
        self.assertEqual(compatible.read_bytes(), b'baseline1')

    def test_version_rollback_never_switches_cpu(self):
        self.cli('--archive', self.compatible, '--cpu', 'compatible')
        previous = self.first
        self.setup_manifest('v2.0.0', b'baseline2', previous)
        current = self.cli('--archive', self.compatible)
        self.assertEqual(current['previous'], 'v1.0.0')
        self.assertTrue(self.cli('--inventory')['rollback_available'])
        rolled = self.cli('--rollback')
        self.assertEqual((rolled['cpu'], rolled['version']), ('compatible', 'v1.0.0'))
        self.assertEqual(dist.resolve(self.data).read_bytes(), b'baseline1')

    def test_bad_target_or_legacy_manifest_can_never_substitute_a_binary(self):
        self.target.return_value = 'darwin-arm64'
        self.assertEqual(self.cli('--cpu', 'compatible', '--download')['code'], 'unsupported_platform')
        self.assertFalse(self.data.exists())
        self.target.return_value = 'linux-amd64'
        self.cli('--archive', self.compatible, '--cpu', 'compatible')
        self.first.pop('compatible')
        self.manifest.write_text(json.dumps(self.first))
        self.assertEqual(dist.compatible_targets(), ())
        self.assertFalse(self.cli('--status')['ok'])
        self.assertFalse(self.cli('--archive', self.archive)['ok'])
        with self.assertRaises(VpnError):
            dist.resolve_pinned(self.data)

    def test_concurrent_change_during_verification_or_before_selection_stops_publication(self):
        self.cli('--archive', self.archive)
        before = dist.resolve(self.data)
        marker = self.data / 'vpn-core' / 'active.json'
        old = marker.read_bytes()
        checks = []

        def changed(pin):
            checks.append(pin.target)
            if len(checks) == 2:
                marker.write_bytes(old + b' ')

        with self.assertRaisesRegex(VpnError, 'changed_file'):
            dist.install(self.data, archive=self.compatible, cpu='compatible', guard=changed)
        self.assertEqual(checks, ['linux-amd64-compatible'] * 2)
        self.assertEqual(dist.resolve(self.data), before)
        self.assertEqual(marker.read_bytes(), old + b' ')

    def test_wrong_cpu_names_and_ambiguous_commands_do_not_write(self):
        for args in (('--cpu', 'compatible', '--repair', self.archive), ('--cpu', 'x86', '--download'),
                     ('--cpu', 'standard', '--cpu', 'compatible', '--archive', self.archive)):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.cli(*args)
        self.assertFalse(self.data.exists())

    def test_migration_from_baseline_on_translated_mac_keeps_old_binary(self):
        intel = 'darwin-amd64'
        self.target.return_value = intel
        apple = self.release(target='darwin-arm64', binary=b'ARM64')
        self.target.return_value = intel
        self.first['targets'].update(apple['targets'])
        self.first['targets'][intel] = dict(self.first['targets']['linux-amd64'],
                                           archive='mihomo-darwin-amd64-v1.0.0.gz')
        self.manifest.write_text(json.dumps(self.first))
        self.assertTrue(self.cli('--cpu', 'compatible', '--archive', self.compatible)['ok'])
        old = dist.resolve(self.data)
        self.target.return_value = 'darwin-arm64'
        self.assertEqual(self.cli('--inventory')['code'], 'platform_mismatch')
        self.assertTrue(self.cli('--move-from-intel', self.archive)['ok'])
        self.assertEqual(old.read_bytes(), b'baseline1')
        self.assertEqual(dist.resolve(self.data).read_bytes(), b'ARM64')


@unittest.skipUnless(os.name == 'posix', 'Unix staged core only')
class GuardHost(unittest.TestCase):
    setUp = staged.Staged.setUp

    def test_mac_guard_agrees_with_the_translation_check_and_exact_platform(self):
        with patch.object(guard.platform, 'machine', return_value='x86_64'):
            with patch.object(guard, 'mac_translation', return_value=True):
                self.assertEqual(guard._staged_core(self.folder), self.core)
            with patch.object(guard, 'mac_translation', return_value=None), self.assertRaises(ValueError):
                guard._staged_core(self.folder)
            with patch.object(guard, 'mac_translation', return_value=False):
                with self.assertRaises(ValueError):
                    guard._staged_core(self.folder)
                pin = {'size': self.core.stat().st_size, 'sha256': base.sha(self.core.read_bytes())}
                manifest = {'targets': {'darwin-amd64': dict(pin, sha256='0'*64)},
                            'compatible': {'darwin-amd64-compatible': pin}}
                Path(guard.__file__).with_name('vpn-cores.json').write_text(json.dumps(manifest))
                self.assertEqual(guard._staged_core(self.folder), self.core)
                self.core.chmod(0o700)
                self.core.write_bytes(b'not executablE')
                self.core.chmod(0o500)
                with self.assertRaises(ValueError):
                    guard._staged_core(self.folder)
