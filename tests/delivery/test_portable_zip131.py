"""Portable ZIP publication and offline verification, including the real CLI."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile


ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_linux_portable as bundle


@unittest.skipUnless(os.name == 'posix', 'Linux portable builder needs POSIX file modes')
class ZipTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.work / 'home'
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), PYTHONDONTWRITEBYTECODE='1',
                        PYTHONPATH=str(ROOT / 'tests/fixtures/offline'))
        self.path = self.work / 'portable copy.zip'

    def invoke(self, *args, expected=0, script=ROOT / 'packaging/build_linux_portable.py'):
        result = subprocess.run([sys.executable, '-B', script, *args], env=self.env, cwd=self.work,
                                text=True, capture_output=True, timeout=40)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])
        return json.loads(result.stdout) if not expected else result.stderr

    def test_build_twice_verify_extract_and_run(self):
        first = self.invoke('--zip', self.path)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertEqual(first['zip_sha256'], digest)
        self.assertEqual(first, self.invoke('--verify-zip', self.path, '--sha256', digest))
        # A separately carried verifier needs no checkout, installed app or core.
        verifier = self.work / 'portable_verify.py'
        shutil.copyfile(ROOT / 'proxy_workbench/delivery/portable_verify.py', verifier)
        self.assertEqual(first, self.invoke('--verify-zip', self.path, '--sha256', digest, script=verifier))
        self.invoke('--verify-zip', self.path, script=verifier, expected=2)
        cli = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'offline-kit',
                              'verify-portable', '--app', self.path, '--app-sha256', digest],
                             env=self.env, cwd=ROOT, capture_output=True, text=True, timeout=40)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        self.assertEqual(json.loads(cli.stdout)['portable_zip'], first)
        self.invoke('--verify-zip', self.path, '--sha256', '0' * 64, expected=2)
        app = self.work / 'Proxy Workbench'
        self.assertFalse(app.exists())
        with zipfile.ZipFile(self.path) as archive:
            self.assertEqual(archive.namelist(), sorted(archive.namelist()))
            for member in archive.infolist():
                self.assertTrue(member.filename.startswith('Proxy Workbench/'))
                self.assertNotIn('/portable/', member.filename)
                self.assertFalse(member.filename.endswith(('.db', '.key', '.pem', '.sqlite3')))
                self.assertEqual(member.external_attr >> 16, stat.S_IFREG | 0o600)
                self.assertEqual(member.date_time, (1980, 1, 1, 0, 0, 0))
            archive.extractall(self.work)
        launcher = app / 'packaging/linux_portable.py'
        checked = self.invoke('--verify-bundle', first['manifest_sha256'], script=launcher)
        self.assertEqual(checked['files'], first['files'])
        paths = self.invoke('--print-paths', script=launcher)
        self.assertEqual(paths['layout']['data'], str(app / 'portable/data'))
        second = self.work / 'second.zip'
        self.assertEqual(first, self.invoke('--zip', second))
        self.assertEqual(self.path.read_bytes(), second.read_bytes())

    def test_no_overwrite_or_publication_on_failure(self):
        self.path.write_bytes(b'keep')
        self.invoke('--zip', self.path, expected=2)
        self.assertEqual(self.path.read_bytes(), b'keep')
        symlink = self.work / 'symlink.zip'
        symlink.symlink_to(self.path)
        self.invoke('--verify-zip', symlink, expected=2)
        before = set(self.work.iterdir())
        with patch.object(bundle, 'verify_zip', side_effect=ValueError('bad archive')):
            with self.assertRaisesRegex(ValueError, 'bad archive'):
                bundle.build_zip(self.work / 'failed.zip')
        self.assertEqual(before, set(self.work.iterdir()))

    def test_limits_leave_room_for_new_modules_and_older_archives_stay_valid(self):
        from proxy_workbench.delivery import portable_verify
        from tests.project.test_package_files import package_files

        def inspect(files):
            manifest = {portable_verify.MANIFEST: portable_verify.manifest_for(files)}
            return portable_verify.inspect_zip(portable_verify.archive_bytes({**files, **manifest}))['files']

        names = {path.relative_to(ROOT).as_posix() for path in package_files.files().values()} | portable_verify.STATIC
        files = {portable_verify.bundle_name(name): (ROOT / name).read_bytes() for name in names}
        padding = {f'proxy_workbench/module_with_a_long_name_{index}.py': b'x' * 8_680
                   for index in range(len(files) // 2)}
        self.assertEqual(inspect({**files, **padding}), len(files) + len(padding))
        # 3.3.3 had none of these files. A newer archive cannot lose just one of them.
        for data, module in portable_verify.ADDED.items():
            with self.subTest(data=data):
                self.assertIn(data, portable_verify.REQUIRED)
                if '/tray/' in data:    # No module of its release reads it: see ADDED.
                    self.assertTrue(files[data].startswith(b'\x89PNG' if data.endswith('.png') else b'{'))
                else:                   # A checksum list is found by its name without the version.
                    self.assertIn(re.split(r'\d', Path(data).name)[0], files[module].decode('utf-8'))
                older = {name: content for name, content in files.items() if name not in (data, module)}
                self.assertEqual(inspect(older), len(older))
                with self.assertRaisesRegex(ValueError, 'missing files'):
                    inspect({name: content for name, content in files.items() if name != data})

    def test_untrusted_zip_members_and_limits(self):
        from proxy_workbench.delivery import portable_verify as bundle

        files = {name: b'fixture' for name in bundle.REQUIRED}
        files[bundle.MANIFEST] = bundle.manifest_for(files)
        canonical = bundle.archive_bytes(files)
        for name in ('../outside', '/absolute', 'portable/data/user.sqlite3',
                     'proxy_workbench/key.pem', 'proxy_workbench/__INIT__.py'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                bundle.inspect_zip(bundle.archive_bytes({**files, name: b'x'}))
        for bad in (canonical + b'junk', canonical[:-1],
                    bundle.archive_bytes({**files, bundle.MANIFEST: b'{"../outside":"hash"}'}),
                    bundle.archive_bytes({**files, 'LICENSE': b'changed'}),
                    bundle.archive_bytes({**files, 'LICENSE': b'x' * (bundle.MAX_MEMBER + 1)})):
            with self.assertRaises(ValueError):
                bundle.inspect_zip(bad)
        with patch.object(bundle, 'MAX_ENTRIES', 1), self.assertRaises(ValueError):
            bundle.inspect_zip(canonical)
        with patch.object(bundle, 'MAX_ARCHIVE', 1), self.assertRaises(ValueError):
            bundle.inspect_zip(canonical)
        # Change only a central directory Unix mode to a symlink.
        mutable = bytearray(canonical)
        offset = mutable.index(b'PK\x01\x02') + 38
        mutable[offset:offset+4] = ((stat.S_IFLNK | 0o600) << 16).to_bytes(4, 'little')
        with self.assertRaises(ValueError):
            bundle.inspect_zip(bytes(mutable))
        self.path.write_bytes(canonical.replace(b'fixture', b'corrupt', 1))
        self.invoke('--verify-zip', self.path, expected=2)
        self.assertFalse((self.work / 'Proxy Workbench').exists())
