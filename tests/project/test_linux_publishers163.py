"""Private Linux builds, from the Git snapshot to the portable CLI."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / 'packaging'
PORTABLE = TOOLS / 'build_linux_portable.py'
IMAGE = TOOLS / 'build_linux_appimage.py'
with patch.object(sys, 'path', [str(TOOLS), *sys.path]):
    import build_linux_appimage as image
    import build_linux_portable as source


@unittest.skipUnless(os.name == 'posix', 'portable build requires POSIX file modes')
class LinuxPublishers(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = dict(os.environ, HOME=str(self.base), PYTHONPATH=str(ROOT / 'tests/fixtures/offline'),
                        APPIMAGE='', PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH'])
        self.pins = {}
        for role in ('assets', 'desktop'):
            raw = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
            (self.base / (role + '.pub')).write_text(raw.hex() + '\n')
            self.pins[role] = hashlib.sha256(raw).hexdigest()
        self.options = ['--public-key-file', 'assets.pub', '--publisher-sha256', self.pins['assets'],
                        '--desktop-key-file', 'desktop.pub', '--desktop-key-sha256', self.pins['desktop']]
        self.expect = ['asset-catalog', 'publishers', '--expect-assets', self.pins['assets'],
                       '--expect-desktop', self.pins['desktop']]

    def invoke(self, *args, status=0):
        result = subprocess.run(args, cwd=self.base, capture_output=True, text=True, timeout=60, env=self.env)
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        self.assertNotIn('Traceback', result.stderr)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def test_folder_zip_and_appdir_share_the_verified_manifest(self):
        folder = self.base / 'source'
        path = self.base / 'workbench.zip'
        app = self.base / 'Private.AppDir'
        receipt = self.invoke(sys.executable, '-B', PORTABLE, '--into', folder, *self.options)
        zipped = self.invoke(sys.executable, '-B', PORTABLE, '--zip', path, *self.options)
        staged = self.invoke(sys.executable, '-B', IMAGE, '--appdir', app, *self.options)
        self.assertEqual(receipt['manifest_sha256'], zipped['manifest_sha256'])
        self.assertEqual(receipt['manifest_sha256'], staged['manifest_sha256'])
        second = self.base / 'second.zip'
        self.assertEqual(self.invoke(sys.executable, '-B', PORTABLE, '--zip', second, *self.options), zipped)
        self.assertEqual(path.read_bytes(), second.read_bytes())
        self.assertEqual(self.invoke(sys.executable, '-B', PORTABLE, '--verify-zip', path,
                                     '--sha256', zipped['zip_sha256']), zipped)
        with ZipFile(path) as archive:
            self.assertFalse(any(name.endswith('.pub') for name in archive.namelist()))
            archive.extractall(self.base)
        launch = [sys.executable, '-B', self.base / 'Proxy Workbench/packaging/linux_portable.py']
        self.assertEqual(self.invoke(*launch, *self.expect)['publishers'], self.pins)
        self.assertEqual(self.invoke(app / 'AppRun', *self.expect)['publishers'], self.pins)
        self.assertEqual(self.invoke(*launch, *self.expect[:-1], self.pins['assets'], status=1)['code'],
                         'publisher_changed')
        # A supplied file cannot replace the built-in asset publisher.
        (self.base / 'release').mkdir(mode=0o700)
        self.assertEqual(self.invoke(*launch, 'asset-catalog', 'verify', '--version', '3',
                                     '--directory', self.base / 'release', '--public-key-file',
                                     self.base / 'desktop.pub', status=1)['code'], 'publisher_changed')
        original = source.sources()
        self.assertEqual(set(json.loads((folder / source.MANIFEST).read_bytes())), set(original))
        self.assertEqual({name for name, content in original.items() if (folder / name).read_bytes() != content},
                         {source.keys.MODULE, source.keys.DESKTOP_MODULE})
        (folder / source.keys.MODULE).write_bytes(original[source.keys.MODULE])
        error = self.invoke(sys.executable, '-B', folder / 'packaging/linux_portable.py', *self.expect, status=2)
        self.assertIn('damaged bundle file', error)
        self.assertFalse((folder / 'portable').exists())

    def test_invalid_key_options_never_publish_or_change_verification(self):
        output = self.base / 'absent'
        opts = self.options
        for builder, mode, invalid in (
                (PORTABLE, '--into', opts[:4]), (PORTABLE, '--zip', opts[4:]),
                (IMAGE, '--appdir', opts + opts[:2]),
                (IMAGE, '--appdir', [*opts[:-1], self.pins['assets']]),
                (PORTABLE, '--zip', [*opts[:4], opts[4], 'assets.pub', opts[6], self.pins['assets']]),
                (PORTABLE, '--verify-zip', opts), (IMAGE, '--check', opts)):
            with self.subTest(mode=mode, options=invalid):
                error = self.invoke(sys.executable, '-B', builder, mode, *([] if mode == '--check' else [output]),
                                    *invalid, status=2)
                self.assertIn('publisher' if mode in ('--verify-zip', '--check') else 'error:', error)
                self.assertFalse(output.exists())

    def test_direct_build_refuses_unusable_pairs_and_incompatible_snapshot(self):
        target = self.base / 'folder'
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            for bad in (None, bytes(32), bytes(31)):
                with self.assertRaises(ValueError):
                    source.build(target, publishers=(bytes(32), bad))
        with patch.object(source.keys, 'MARKER', b'not a publisher marker'):
            with self.assertRaisesRegex(ValueError, 'unconfigured publisher'):
                source.build(target, publishers=(bytes(32), b'a' * 32))
        self.assertFalse(target.exists())

    def test_freezer_receives_both_keys_from_the_checked_source_tree(self):
        original = subprocess.run

        def capture(command, **kwargs):
            if 'PyInstaller' not in command:
                return original(command, **kwargs)
            payload = kwargs['cwd']
            self.assertEqual(str(payload), command[command.index('--paths') + 1])
            for role, name in (('assets', source.keys.MODULE), ('desktop', source.keys.DESKTOP_MODULE)):
                self.assertIn((self.base / (role + '.pub')).read_text().strip(), (payload / name).read_text())
            raise InterruptedError('captured PyInstaller input')

        destination = self.base / 'Private.AppImage'
        keys = tuple(bytes.fromhex((self.base / (role + '.pub')).read_text()) for role in self.pins)
        with (patch.object(image, 'runtime_bytes', return_value=(b'runtime', 'aarch64')),
              patch.object(image, 'tools', return_value={'mksquashfs': 'present'}),
              patch.object(image, 'missing_build_tools', return_value=[]),
              patch.object(image, 'freezer_available', return_value=True),
              patch.object(subprocess, 'run', side_effect=capture),
              self.assertRaisesRegex(InterruptedError, 'captured PyInstaller input')):
            image.build_image(destination, None, None, publishers=keys)
        self.assertFalse(destination.exists())
