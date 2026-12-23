"""Run AppRun from the staged sources with the launcher changes under test."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import portable_profile
from proxy_workbench.delivery.portable_verify import MANIFEST, manifest_for
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
PACKAGING = ROOT / 'packaging'


def stage(appdir):
    subprocess.run([sys.executable, '-B', PACKAGING / 'build_linux_appimage.py', '--appdir', appdir],
                   stdout=subprocess.PIPE, check=True, timeout=60)
    # Production builds read HEAD. Test the pending launcher and profile
    # changes too, keeping the real bundled launcher's manifest check on.
    root = appdir / 'usr/share/proxy-workbench'
    manifest = root / MANIFEST
    files = {name: (root / name).read_bytes() for name in json.loads(manifest.read_bytes())}
    for name in ('packaging/linux_portable.py', 'proxy_workbench/desktop/updates/portable_profile.py'):
        files[name] = (ROOT / name).read_bytes().replace(b'BUNDLED = False', b'BUNDLED = True')
        (root / name).write_bytes(files[name])
    manifest.write_bytes(manifest_for(files))


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'Requires ordinary POSIX permissions')
class LinuxPortableTests(unittest.TestCase):
    def test_move_and_refuse_read_only(self):
        with tempfile.TemporaryDirectory() as tmp, offline_network() as attempts:
            appdir = Path(tmp) / 'Test.AppDir'
            stage(appdir)
            env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH'],
                       PYTHONPATH=str(ROOT / 'tests/fixtures/offline'))
            result = subprocess.run([sys.executable, '-B', PACKAGING / 'verify_portable_linux.py',
                                     '--appdir', appdir], capture_output=True, env=env, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)['profile_preserved'])
            self.assertFalse((appdir / 'usr/share/proxy-workbench/portable').exists())
            attempts.collect_children()
            self.assertEqual(attempts, [])

    def test_read_only_sidecars_block_packaged_adoption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            data = root / 'data'
            data.mkdir(mode=0o700)
            for suffix in ('-shm', '-wal', '-journal'):
                path = data / (db.DB_FILENAME + suffix)
                path.write_bytes(b'untouched')
                path.chmod(0o400)
                with self.assertRaises(PermissionError):
                    portable_profile.prepare(root, [portable_profile.ADOPT], linux=True)
                self.assertEqual(list(data.iterdir()), [path])
                self.assertEqual(path.read_bytes(), b'untouched')
                path.unlink()
