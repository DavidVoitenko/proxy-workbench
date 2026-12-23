"""Local package index checks with synthetic wheels and an opt-in pip/pipx install."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.delivery.test_portable_wheels import wheel


SCRIPT = Path(__file__).resolve().parents[2] / 'packaging/offline_index.py'
PREFIX = 'PWB_TEST_PIPX_'
INPUTS = ('wheelhouse', 'lock_sha256', 'wheel', 'sha256')


class OfflineIndexTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        spec = importlib.util.spec_from_file_location('offline_index', SCRIPT)
        self.module = importlib.util.module_from_spec(spec)
        with patch.object(sys, 'path', sys.path.copy()):
            spec.loader.exec_module(self.module)
        self.module.ROOT = self.root
        self.module.__version__ = '2.0b1'
        self.index = self.root / 'index with spaces'
        self.source = self.root / 'wheels'
        self.source.mkdir()
        roots = b'example.name==1.0\n'
        (self.root / 'requirements.txt').write_bytes(roots)
        self.dep = wheel(self.source, 'example_name')
        wheel(self.source, 'unrelated')
        _, report = self.module.wheels._resolve(self.source, roots)
        self.lock = report['lock_sha256']
        self.application(['example.name==1.0'])

    def application(self, deps):
        self.app = wheel(self.root, 'proxy-workbench', version=self.module.__version__, deps=deps)
        self.app = self.app.replace(self.root / self.app.name.replace('proxy-workbench', 'proxy_workbench'))
        self.digest = hashlib.sha256(self.app.read_bytes()).hexdigest()

    def build(self, preview=True):
        return self.module.build(self.index, self.source, self.lock, self.app, self.digest, preview)

    def test_hash_links_normalization_and_reproducibility(self):
        report = self.build()
        self.assertEqual(report['dependency_wheels'], 1)
        self.assertEqual(report['version'], '2.0b1')
        root = (self.index / 'index.html').read_text()
        self.assertNotIn('unrelated', root)
        for project, source in [('example-name', self.dep), ('proxy-workbench', self.app)]:
            self.assertIn(f'href="{project}/"', root)
            local = self.index / project
            self.assertEqual((local / source.name).read_bytes(), source.read_bytes())
            sha = hashlib.sha256(source.read_bytes()).hexdigest()
            self.assertIn(f'href="{source.name}#sha256={sha}"', (local / 'index.html').read_text())
        with self.assertRaises(FileExistsError):
            self.build()
        old = self.index
        self.index = self.root / 'other'
        self.assertEqual(self.build(), report)
        for file in old.rglob('*'):
            if file.is_file():
                self.assertEqual(file.read_bytes(), (self.index / file.relative_to(old)).read_bytes())

    def test_preview_requires_opt_in_and_release_works_without_it(self):
        with self.assertRaisesRegex(ValueError, 'include-preview'):
            self.build(False)
        self.assertFalse(self.index.exists())
        self.module.__version__ = '2.0'
        self.application(['example.name==1.0'])
        self.assertEqual(self.build(False)['version'], '2.0')

    def test_digest_and_changed_dependency_fail_before_writing(self):
        self.digest = '0' * 64
        with self.assertRaisesRegex(ValueError, 'wheel digest mismatch'):
            self.build()
        self.digest = hashlib.sha256(self.app.read_bytes()).hexdigest()
        self.dep.write_bytes(self.dep.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'wheel lock mismatch'):
            self.build()
        self.assertFalse(self.index.exists())

    def test_dependencies_must_match_local_pins_and_have_no_direct_urls(self):
        for deps, error in [([], 'differ'), (['example.name @ https://unused.invalid/dep.whl'], 'URL')]:
            self.application(deps)
            with self.assertRaisesRegex(ValueError, error):
                self.build()
            self.assertFalse(self.index.exists())

    @unittest.skipUnless(os.name == 'posix' and all(os.environ.get(PREFIX + k.upper()) for k in INPUTS),
                         'set PWB_TEST_PIPX_ artifact variables for the isolated integration check')
    def test_real_pip_and_pipx_by_name(self):
        pipx = os.environ.get(PREFIX + 'EXECUTABLE') or shutil.which('pipx')
        self.assertTrue(pipx)
        args = [sys.executable, '-IB', str(SCRIPT), '--index', self.index, '--check-pipx', pipx,
                '--include-preview']
        for field in INPUTS:
            args.extend(['--' + field.replace('_', '-'), os.environ[PREFIX + field.upper()]])
        result = subprocess.run(args, cwd=self.root, capture_output=True, text=True, timeout=300)
        self.assertEqual(result.returncode, 0, result.stderr[-1200:])
        report = json.loads(result.stdout)
        self.assertTrue(report['ok'])
        self.assertEqual(report['wheel_sha256'], os.environ[PREFIX + 'SHA256'].lower())
        self.assertEqual(report['lock_sha256'], os.environ[PREFIX + 'LOCK_SHA256'].lower())
        self.assertTrue(all(report['checks'][k] for k in ('pip', 'pipx', 'cli', 'pip_check')))
        self.assertNotIn(str(self.root), result.stdout)
