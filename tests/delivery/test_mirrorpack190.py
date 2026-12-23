"""One explicit local CLI approval for a version directory shared by several computers."""
from contextlib import redirect_stderr
import io
import os
import sys
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop as desktop_updates
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.delivery import update_preflight_mirrors as transport
from tests.delivery import test_update_mirrors170 as fixtures

_WINDOWS, _ARM, _INTEL = 'windows-x64', 'macos-arm64', 'macos-x86_64'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorPack(unittest.TestCase):
    def setUp(self):
        self.fx = fixtures.UpdateMirrors()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.received = []
        self.failure = None
        self.fx.transport.side_effect = self.response

    def name(self, target):
        return f'proxy-workbench-{self.fx.version}-{check.FETCH_TARGETS[target]}'

    def response(self, host, path, deadline, *, offset=0, if_range=None):
        self.assertFalse(self.fx.target.exists())
        self.assertEqual(host, 'storage.googleapis.com')
        name = path.split('/')[-1]
        self.assertEqual(path, f'/test-first/proxy-workbench/desktop/v{self.fx.version}/{name}')
        self.received.append((name, offset))
        data = self.fx.catalog if name == 'updates.json' else self.fx.assets[name]
        if self.failure:
            special = self.failure(name, data)
            if special is not None:
                return special
        if offset:
            return fixtures.Reply(data[offset:], status=206,
                                  **{'Content-Range': f'bytes {offset}-{len(data)-1}/{len(data)}'})
        return fixtures.Reply(data)

    def fetch(self, *targets, cache=None):
        return self.fx.cli('--fetch-version', self.fx.version, '--cache', cache or self.fx.cache,
                           '--publisher-key', self.fx.public, '--confirm-sha256', fixtures.digest(self.fx.catalog),
                           '--mirror', 'gcs:test-first',
                           *(part for target in targets for part in ('--fetch-target', target)))

    def test_one_catalog_three_targets_then_ordinary_staging_on_each_host(self):
        targets = (_WINDOWS, _ARM, _INTEL)
        names = list(map(self.name, targets))
        report = self.fetch(*targets)
        self.assertEqual(report['code'], 'updates_fetched')
        self.assertTrue(report['publisher_verified'] and report['package_verified'])
        self.assertNotIn('artifact', report)
        self.assertEqual(report['total_size'], sum(map(len, self.fx.assets.values())))
        self.assertEqual(report['artifacts'], [
            dict(target=target, artifact=name, size=len(self.fx.assets[name]), sha256=fixtures.digest(self.fx.assets[name]))
            for target, name in zip(targets, names, strict=True)])
        self.assertEqual(self.received, [('updates.json', 0), *((n, 0) for n in names)])
        files = {f.name: f.read_bytes() for f in self.fx.target.iterdir()}
        self.assertEqual(files, {'updates.json': self.fx.catalog, **self.fx.assets})
        self.assertEqual(sorted(f.name for f in self.fx.cache.iterdir()), ['.lock', 'v' + self.fx.version])
        self.fx.transport.side_effect = AssertionError('staging must be offline')
        self.assertEqual(self.fetch(_INTEL, _ARM)['code'], 'version_not_newer')
        for target in targets:
            with self.subTest(target=target):
                check.sys.platform = 'win32' if target == _WINDOWS else 'darwin'
                self.fx.machine.return_value = {_WINDOWS: 'AMD64', _ARM: 'arm64', _INTEL: 'x86_64'}[target]
                data = self.fx.home / target
                data.mkdir(mode=0o700)
                (data / desktop_updates.PUBLIC_KEY).write_text(self.fx.public)
                db.migrate(data / db.DB_FILENAME)
                staged = self.fx.cli('--stage-version', self.fx.version, '--cache', self.fx.cache, '--data', data,
                                     '--confirm-sha256', fixtures.digest(self.fx.catalog))
                self.assertEqual(staged['code'], 'update_staged')
                self.assertEqual(staged['sha256'], fixtures.digest(files[self.name(target)]))
                copied = data / desktop_updates.DIRECTORY
                self.assertEqual({name for name in names if (copied / name).exists()}, {self.name(target)})

    def test_missing_target_and_duplicate_fail_before_package_requests(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            self.fetch(_ARM, _INTEL, _ARM)
        self.assertEqual(exc.exception.code, 2)
        self.assertFalse(self.fx.cache.exists())
        private = self.fx.home / '.proxy-workbench-desktop-updates'
        self.assertEqual(self.fetch(_ARM, _WINDOWS, cache=private)['code'], 'separate_cache_required')
        self.assertFalse(private.exists())
        self.assertEqual(self.received, [])
        del self.fx.fields['entries'][self.name(_WINDOWS)]
        self.fx.sign()
        self.assertEqual(self.fetch(_ARM, _WINDOWS)['code'], 'target_not_in_catalog')
        self.assertEqual(self.received, [('updates.json', 0)])
        self.assertFalse(self.fx.target.exists())

    def test_interruption_preserves_complete_first_and_partial_second_then_ranges_only_the_second(self):
        windows = self.name(_WINDOWS)
        def interrupt(name, data):
            if name == windows:
                return fixtures.Reply(data[:9], **{'Content-Length': str(len(data))})
        self.failure = interrupt
        self.assertEqual(self.fetch(_ARM, _WINDOWS)['code'], 'download_failed')
        self.assertFalse(self.fx.target.exists())
        self.assertEqual(self.received, [('updates.json', 0), (self.name(_ARM), 0), (windows, 0)])
        self.received.clear()
        self.failure = None
        self.assertTrue(self.fetch(_ARM, _WINDOWS)['ok'])
        self.assertEqual(self.received, [('updates.json', 0), (windows, 9)])
        self.assertEqual((self.fx.target / windows).read_bytes(), self.fx.assets[windows])
        self.assertFalse(list(self.fx.cache.glob('*.part')))

    def test_last_corrupt_installer_never_publishes_any_and_next_run_reuses_checked_packages(self):
        def corrupt(name, data):
            if name == self.name(_INTEL):
                return fixtures.Reply(data[:-1] + bytes([data[-1] ^ 1]))
        self.failure = corrupt
        self.assertEqual(self.fetch(_WINDOWS, _ARM, _INTEL)['code'], 'artifact_mismatch')
        self.assertFalse(self.fx.target.exists())
        self.received.clear()
        self.failure = None
        self.assertTrue(self.fetch(_WINDOWS, _ARM, _INTEL)['ok'])
        self.assertEqual(self.received, [('updates.json', 0), (self.name(_INTEL), 0)])

    def test_first_file_changed_during_second_transfer_refuses_whole_set(self):
        def replace(name, _):
            if name == self.name(_INTEL):
                folder, = self.fx.cache.glob('.pwb-kit-*')
                target = folder / self.name(_ARM)
                target.write_bytes(b'changed')
        self.failure = replace
        self.assertFalse(self.fetch(_ARM, _INTEL)['ok'])
        self.assertFalse(self.fx.target.exists())

    def test_only_a_single_version_and_no_pin_in_interrupted_multi_target_folders(self):
        folder = self.fx.home / 'scratch'
        folder.mkdir(mode=0o700)
        for name in ['updates.json', *self.fx.assets]:
            (folder / name).touch(mode=0o600)
        self.assertTrue(transport._interrupted_folder(folder))
        (folder / 'updates.json.sha256').touch(mode=0o600)
        self.assertFalse(transport._interrupted_folder(folder))
        (folder / 'updates.json.sha256').unlink()
        (folder / self.name(_INTEL)).rename(folder / self.name(_INTEL).replace(self.fx.version, '9.8.7'))
        self.assertFalse(transport._interrupted_folder(folder))
