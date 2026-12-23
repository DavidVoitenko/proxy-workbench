"""Read-only inventory through the CLI with synthetic files and no installation."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as app
from proxy_workbench.vpn import distribution as dist
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_distribution import UNIX, sha


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class Inventory(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected execution')))
        for name in ('_writer', 'install', 'repair', 'rollback', 'HTTPSConnection'):
            self.enterContext(patch.object(dist, name, side_effect=AssertionError(name)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'PRIVATE-data'
        self.root = self.data / 'vpn-core'
        self.state = self.root / 'active.json'
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target', return_value=UNIX))
        self.new = b'PRIVATE-new'
        self.old = b'PRIVATE-old'
        self.current = self.root / f'mihomo-{UNIX}-v2.0.0'
        self.older = self.root / f'mihomo-{UNIX}-v1.0.0'
        self.policy = self.pin('v2.0.0', self.new)
        self.policy['previous'] = self.pin('v1.0.0', self.old)
        self.manifest.write_text(json.dumps(self.policy))

    def pin(self, version, body):
        info = dict(archive=f'mihomo-{UNIX}-{version}.gz', archive_size=1, archive_sha256='0' * 64,
                    member=None, size=len(body), sha256=sha(body))
        return dict(version=version, targets={UNIX: info})

    def fixture(self):
        self.data.mkdir(mode=0o700)
        self.root.mkdir(mode=0o700)
        self.record()
        for path, body in ((self.current, self.new), (self.older, self.old)):
            path.write_bytes(body)
            # Match the installer. On Windows 0500 sets the read-only
            # attribute and prevents simulated removal or replacement.
            if os.name == 'posix':
                path.chmod(0o500)

    def record(self, **overrides):
        state = dict(platform=UNIX, version='v2.0.0', previous='v1.0.0')
        state.update(overrides)
        self.state.write_text(json.dumps(state))
        self.state.chmod(0o600)

    def command(self):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = app.main(['vpn', '--data', str(self.data), '--inventory'])
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        self.assertEqual(set(report), {'ok', 'code', 'platform', 'pinned_version', 'active', 'previous',
                                       'repair_available', 'rollback_available'})
        for slot in ('active', 'previous'):
            self.assertEqual(set(report[slot]), {'code', 'recommendation', 'verified', 'version'})
        for marker in ('PRIVATE', str(self.home), 'mihomo-', sha(self.old), sha(self.new)):
            self.assertNotIn(marker, out.getvalue())
        return report

    def blocked(self, code):
        report = self.command()
        self.assertFalse(report['ok'])
        self.assertEqual(report['code'], code)
        self.assertFalse(report['repair_available'])
        self.assertFalse(report['rollback_available'])
        return report

    def test_absence_does_not_create_storage_or_guess_an_orphan(self):
        report = self.blocked('not_installed')
        self.assertEqual(report['active']['recommendation'], 'install_archive')
        self.assertEqual(report['pinned_version'], 'v2.0.0')
        self.assertFalse(self.data.exists())
        self.fixture()
        self.state.unlink()
        self.assertEqual(self.blocked('not_installed'), report)
        self.assertEqual(set(self.root.iterdir()), {self.current, self.older})

    def test_two_verified_files_report_rollback_without_writing(self):
        self.fixture()
        before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.iterdir()}
        report = self.command()
        self.assertEqual(report, dict(
            ok=True, code='ok', platform=UNIX, pinned_version='v2.0.0',
            active=dict(code='ok', version='v2.0.0', verified=True, recommendation='keep'),
            previous=dict(code='ok', version='v1.0.0', verified=True, recommendation='rollback'),
            repair_available=False, rollback_available=True))
        self.assertEqual(report, dist.inventory(self.data))
        self.assertEqual(before, {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.root.iterdir()})

    def test_selected_previous_pin_is_usable_after_rollback(self):
        self.fixture()
        self.record(version='v1.0.0', previous=None)
        report = self.command()
        self.assertTrue(report['ok'])
        self.assertEqual(report['active']['version'], 'v1.0.0')
        self.assertEqual(report['active']['recommendation'], 'update_optional')
        self.assertEqual(report['previous']['code'], 'no_previous')
        self.assertFalse(report['rollback_available'])
        self.older.unlink()
        report = self.command()
        self.assertEqual(report['active']['version'], 'v1.0.0')
        self.assertEqual(report['code'], 'binary_missing')
        self.assertTrue(report['repair_available'])
        self.assertFalse(report['rollback_available'])

    def test_hash_failure_preserves_repair_target_and_valid_fallback(self):
        self.fixture()
        self.current.chmod(0o600)
        self.current.write_bytes(self.old)
        if os.name == 'posix':
            self.current.chmod(0o500)
        report = self.command()
        self.assertEqual(report['active'], dict(version='v2.0.0', verified=False, code='binary_mismatch',
                                                recommendation='repair_archive'))
        self.assertFalse(report['ok'])
        self.assertTrue(report['repair_available'])
        self.assertTrue(report['rollback_available'])
        self.assertIsNone(dist.status(self.data)['version'])

    def test_bad_missing_and_retired_rollback_files_are_distinct(self):
        self.fixture()
        self.older.chmod(0o600)
        self.older.write_bytes(self.new)
        if os.name == 'posix':
            self.older.chmod(0o500)
        for expected in ('binary_mismatch', 'binary_missing', 'retired_version'):
            if expected == 'binary_missing':
                self.older.unlink()
            if expected == 'retired_version':
                del self.policy['previous']
                self.manifest.write_text(json.dumps(self.policy))
            report = self.command()
            self.assertTrue(report['ok'])
            self.assertFalse(report['rollback_available'])
            self.assertFalse(report['repair_available'])
            self.assertEqual(report['previous']['code'], expected)
            self.assertFalse(report['previous']['verified'])
        self.assertIsNone(report['previous']['version'])

    def test_invalid_selection_rejected_before_inspecting_either_file(self):
        self.fixture()
        with patch.object(dist, '_binary', side_effect=AssertionError('unexpected file read')):
            for fields in (dict(version='PRIVATE'), dict(previous='../PRIVATE'), dict(previous='v2.0.0'),
                           dict(previous='v3.0.0'), dict(previous=0), dict(path='PRIVATE')):
                self.record(**fields)
                report = self.blocked('untrusted_version')
                self.assertIsNone(report['active']['version'])
                self.assertEqual(report['previous']['code'], 'not_checked')
            self.record(platform='PRIVATE')
            self.assertEqual(self.blocked('platform_mismatch')['active']['recommendation'], 'check_platform')
            self.state.write_text('{"version":"PRIVATE","version":"v2.0.0","previous":null,"platform":"linux-amd64"}')
            self.blocked('untrusted_version')

    def test_invalid_policy_and_unsupported_host(self):
        self.fixture()
        self.manifest.write_text('PRIVATE')
        self.assertEqual(self.blocked('invalid_manifest')['active']['recommendation'], 'review_package')
        self.target.side_effect = dist.VpnError('unsupported_platform')
        report = self.blocked('unsupported_platform')
        self.assertIsNone(report['platform'])
        self.assertIsNone(report['pinned_version'])

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_links_and_open_permissions_disable_both_recommendations(self):
        self.fixture()
        lock = self.root / '.lock'
        lock.touch(mode=0o600)
        for path in (self.current, self.older, self.state, lock, self.root, self.data):
            original = path.with_suffix('.safe')
            path.rename(original)
            path.symlink_to(original)
            report = self.blocked('unsafe_path')
            if path == self.older:
                self.assertEqual(report['previous']['code'], 'unsafe_path')
            self.assertTrue(path.is_symlink())
            path.unlink()
            original.rename(path)
        self.current.chmod(0o555)
        self.blocked('unsafe_permissions')

    def test_file_replaced_after_hash_discards_both_verdicts(self):
        self.fixture()
        binary = dist._binary

        def racing(root, pin):
            path = binary(root, pin)
            if path == self.older:
                temp = self.home / 'replacement'
                temp.write_bytes(self.new)
                if os.name == 'posix':
                    temp.chmod(0o500)
                temp.replace(self.current)
            return path

        with patch.object(dist, '_binary', racing):
            report = self.blocked('changed_file')
        self.assertEqual(report['active']['recommendation'], 'retry')
        self.assertFalse(report['previous']['verified'])

    def test_inventory_cannot_be_combined_with_mutation(self):
        for action in (['--download'], ['--archive', 'PRIVATE'], ['--repair', 'PRIVATE'], ['--rollback']):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stopped:
                app.main(['vpn', '--data', str(self.data), '--inventory', *action])
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='invalid_arguments'))
        self.assertFalse(self.data.exists())

    def test_disappearing_selection_does_not_suggest_a_fresh_install(self):
        self.fixture()
        selection = dist._selection

        def racing(*args, **kwargs):
            self.state.unlink()
            return selection(*args, **kwargs)

        with patch.object(dist, '_selection', racing):
            self.assertEqual(self.blocked('changed_file')['active']['recommendation'], 'retry')
