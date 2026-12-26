"""Reproducible, aligned release inputs without an SDK or signing material."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
import warnings
import zipfile


ROOT = Path(__file__).resolve().parents[2]
repro = runpy.run_path(str(ROOT / 'packaging/android_repro.py'))
release = repro['RELEASE']


class Reproducible(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.a, self.b = self.home / 'build.abc12345', self.home / 'build.XYZ56789'
        for build, name in ((self.a, 'first-build-path'), (self.b, 'release-build-path')):
            build.mkdir()
            (self.home / name).write_text(str(build) + '\n', encoding='utf-8', newline='\n')

    def make(self, build, changed=None):
        for kind in release['ABIS']:
            suffix = '' if kind == 'arm64' else '-' + kind
            with zipfile.ZipFile(build / f'release-input{suffix}.apk', 'w') as archive:
                archive.comment = str(build).encode()
                for name in sorted(release['contents'](kind), reverse=build == self.b):
                    date = (2026 if build == self.a else 2025, 1, 2, 0, 0, 0)
                    info = zipfile.ZipInfo(name, date)
                    info.external_attr = (0o644 if build == self.a else 0o600) << 16
                    if name != 'resources.arsc':
                        info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, b'changed' if kind == changed and name == 'classes.dex' else name.encode())

    def test_all_architectures_have_identical_bytes_and_aligned_table(self):
        self.make(self.a)
        self.make(self.b)
        first, second = map(release['inputs'], (self.a, self.b))
        for kind in first:
            self.assertNotEqual(first[kind].read_bytes(), second[kind].read_bytes())
        with redirect_stdout(io.StringIO()):
            repro['compare'](self.home)
        for kind in first:
            self.assertEqual(first[kind].read_bytes(), second[kind].read_bytes())
            with zipfile.ZipFile(second[kind]) as archive:
                self.assertEqual(archive.namelist(), sorted(release['contents'](kind)))
                for item in archive.infolist():
                    self.assertEqual(item.date_time, repro['EPOCH'])
                    self.assertEqual(archive.read(item), item.filename.encode())
                table = archive.getinfo('resources.arsc')
                self.assertEqual(table.compress_type, zipfile.ZIP_STORED)
                archive.fp.seek(table.header_offset + 26)
                lengths = struct.unpack('<HH', archive.fp.read(4))
                self.assertEqual((archive.fp.tell() + sum(lengths)) % 4, 0)

    def test_duplicate_entry_rejected_without_touching_original(self):
        self.make(self.a)
        apk = release['inputs'](self.a)['arm64']
        with zipfile.ZipFile(apk, 'a') as archive, warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            archive.writestr('classes.dex', b'other')
        before = apk.read_bytes()
        with self.assertRaises(ValueError):
            repro['normalize'](apk, release['contents']('arm64'))
        self.assertEqual(apk.read_bytes(), before)

    def test_cannot_compare_a_build_to_itself_or_hide_a_payload_change(self):
        self.make(self.a)
        self.make(self.b, changed='x86_64')
        with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'differ for x86_64'):
            repro['compare'](self.home)
        (self.home / 'first-build-path').write_bytes((self.home / 'release-build-path').read_bytes())
        with self.assertRaisesRegex(ValueError, 'separate builds'):
            repro['compare'](self.home)

    def test_missing_abi_and_path_outside_build_root_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'missing Android'):
            repro['compare'](self.home)
        (self.home / 'first-build-path').write_bytes(b'../build.abcd1234\n')
        with self.assertRaisesRegex(ValueError, 'OUT_DIR'):
            repro['compare'](self.home)

    def test_comparison_precedes_inspection_and_signing(self):
        for workflow, later in [('android-apk', 'Inspect prepared release packages'), ('release', 'release.py sign')]:
            text = (ROOT / f'.github/workflows/{workflow}.yml').read_text('utf-8')
            step = text.split('Build and compare two unsigned Android inputs', 1)[1]
            before, after = step.split('python3 -I -B packaging/android_repro.py', 1)
            self.assertEqual(before.count('build.sh --prepare-release "$TAG"'), 2)
            self.assertIn(later, after)
