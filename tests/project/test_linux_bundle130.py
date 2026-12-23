"""Move a real portable copy and check it without installing the project."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / 'packaging/build_linux_portable.py'


@unittest.skipUnless(os.name == 'posix', 'portable source launcher requires POSIX')
class BundleTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.work / 'home'
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), PYTHONDONTWRITEBYTECODE='1',
                        PYTHONPATH=str(ROOT / 'tests/fixtures/offline'))
        self.app = self.work / 'fresh bundle'
        self.receipt = json.loads(self.invoke(BUILDER, '--into', self.app).stdout)
        self.app = self.app.rename(self.work / 'Moved Proxy Workbench')
        self.launcher = self.app / 'packaging/linux_portable.py'
        self.manifest = self.app / 'portable-sha256.json'

    def invoke(self, *args, expected=0):
        result = subprocess.run([sys.executable, *args], env=self.env, cwd=self.work,
                                text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])
        return result

    def test_move_verify_and_launch(self):
        digest = self.receipt['manifest_sha256']
        self.assertEqual(digest, hashlib.sha256(self.manifest.read_bytes()).hexdigest())
        names = set(json.loads(self.manifest.read_bytes()))
        self.assertEqual(names | {self.manifest.name}, {
            f.relative_to(self.app).as_posix() for f in self.app.rglob('*') if f.is_file()})
        self.assertFalse(any(Path(n).is_absolute() or '..' in Path(n).parts or
                             n.endswith(('.db', '.sqlite3', '.pem', '.key', '.pyc')) for n in names))
        self.assertNotIn(str(ROOT), self.manifest.read_text())
        self.assertIn('START.md', names)
        self.assertIn('proxy_workbench/demo/demo.html', names)
        self.assertIn('proxy_workbench/ui/index.html', names)
        receipt = json.loads(self.invoke(self.launcher, '--verify-bundle', digest).stdout)
        self.assertEqual(receipt['files'], len(names))
        self.assertFalse((self.app / 'portable').exists())
        self.invoke(self.launcher, 'profile', 'list')
        self.assertTrue((self.app / 'portable/data/proxies.sqlite3').is_file())
        paths = json.loads(self.invoke(self.launcher, '--print-paths').stdout)
        self.assertEqual(paths['resource_root'], str(self.app / 'proxy_workbench'))
        self.invoke(self.launcher, '--verify-bundle', digest)
        self.invoke(BUILDER, '--into', self.app, expected=2)
        self.assertEqual(hashlib.sha256(self.manifest.read_bytes()).hexdigest(), digest)

    def test_refuse_damage_and_incomplete_copies_before_profile_creation(self):
        def refused(message, *args):
            result = self.invoke(self.launcher, *args, expected=2)
            self.assertIn(message, result.stderr)
            self.assertFalse((self.app / 'portable').exists())

        refused('SHA-256 mismatch', '--verify-bundle', '0' * 64)
        extra = self.app / 'proxy_workbench/extra.py'
        extra.write_text('raise RuntimeError()')
        refused('unexpected bundle file', '--version')
        extra.unlink()
        asset = self.app / 'proxy_workbench/ui/app.js'
        asset.write_text('broken')
        refused('damaged bundle file', 'profile', 'list')
        asset.unlink()
        refused('missing bundle file', '--version')
        asset.symlink_to(self.manifest)
        refused('unsafe bundle entry', '--version')
        self.manifest.unlink()
        refused('missing or unsafe portable-sha256.json', '--version')

    def test_missing_dependency_metadata(self):
        # Simulate another Python environment without altering installed packages.
        requirements = self.app / 'requirements.txt'
        requirements.write_text('missing-bundle-test-package==1.0\n')
        hashes = json.loads(self.manifest.read_bytes())
        hashes['requirements.txt'] = hashlib.sha256(requirements.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps(hashes))
        result = self.invoke(self.launcher, '--verify-bundle', expected=2)
        self.assertIn('missing missing-bundle-test-package==1.0', result.stderr)
        self.assertFalse((self.app / 'portable').exists())
