"""Offline gallery export, import and moderation against synthetic Git trees."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.gallery import repository
from proxy_workbench.proxies.checks import profiles
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
GALLERY = Path('examples/gallery')
DEMO = GALLERY / 'demo-status-page.json'


class CommunityGallery(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.tmp / 'community gallery'

    def command(self, *args, cwd=None, status=0, input_bytes=None):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, PYTHONUTF8='1')
        run = subprocess.run(args, cwd=cwd or self.repo, env=env, input=input_bytes, capture_output=True)
        self.assertEqual(run.returncode, status, (run.stdout, run.stderr))
        return run.stdout.decode('utf-8')

    def test_create_move_validate_and_import(self):
        self.command(sys.executable, '-B', '-m', 'proxy_workbench.gallery_repository', self.repo, cwd=ROOT)
        self.repo = self.repo.rename(self.tmp / 'moved')
        self.assertEqual(self.command('git', 'remote'), '')
        self.assertEqual(self.command('git', 'symbolic-ref', 'HEAD').strip(), 'refs/heads/main')
        self.assertEqual(self.command('git', 'show-ref', status=1), '')
        for path in self.repo.rglob('*'):
            self.assertFalse(path.is_symlink())
            if path.is_file():
                self.assertNotIn(os.fsencode(ROOT), path.read_bytes())
        for name in ('README.md', '.github/PULL_REQUEST_TEMPLATE.md', 'LICENSE'):
            self.assertTrue((self.repo / name).is_file())
        result = self.command(sys.executable, '-I', '-B', '-S', '-X', 'utf8',
                              'packaging/check_gallery.py', GALLERY, '--canonical', '--json')
        report = json.loads(result)
        self.assertTrue(report['passed'])
        self.assertTrue(report['bundle_check']['passed'])
        self.assertEqual({i['file'] for i in report['items']}, {p.name for p in (ROOT / GALLERY).iterdir()})
        data = self.tmp / 'data'
        profiles.open_store(data).close()
        install = (sys.executable, '-B', '-S', '-m', 'proxy_workbench.profile_gallery',
                   'install', DEMO, '--db', data, '--json')
        plan = json.loads(self.command(*install))
        self.assertFalse(plan['applied'])
        done = json.loads(self.command(*install, '--confirm-sha256', plan['entry']['sha256']))
        self.assertTrue(done['applied'])
        self.assertEqual(done['result']['digest'], plan['profile']['digest'])

    def test_refuse_existing_paths_and_bad_input_before_output(self):
        self.repo.mkdir()
        (self.repo / 'keep').write_bytes(b'unchanged')
        with self.assertRaises(ValueError):
            repository.create_repository(self.repo)
        self.assertEqual((self.repo / 'keep').read_bytes(), b'unchanged')
        with self.assertRaises(ValueError):
            repository.create_repository('https://example.invalid/gallery')
        with patch.object(repository, '_ROOT', self.tmp):
            gallery = self.tmp / GALLERY
            gallery.mkdir(parents=True)
            (gallery / 'bad.py').write_bytes(b'')
            target = self.tmp / 'new'
            with self.assertRaises(ValueError):
                repository.create_repository(target)
            self.assertFalse(target.exists())

    def test_ci_reads_only_regular_proposal_blobs_using_trusted_checker(self):
        repository.create_repository(self.repo)
        workflow = (self.repo / '.github/workflows/moderation.yml').read_text(encoding='utf-8')
        for required in ('contents: read', 'persist-credentials: false', 'github.event.pull_request.base.sha',
                         'github.event.pull_request.head.sha', 'python3 -I -B -S packaging/review_pr.py'):
            self.assertIn(required, workflow)
        self.assertEqual(workflow.count('actions/checkout@'), 1)
        self.assertNotIn('secrets.', workflow)

        # Only the temporary index changes. No commit, checkout, or remote.
        self.command('git', 'add', '--', '.')
        base = self.command('git', 'write-tree').strip()
        checker = (sys.executable, '-I', '-B', '-S', '-X', 'utf8', 'packaging/review_pr.py', base)

        def propose(filename, content, status, mode='100644'):
            self.command('git', 'read-tree', base)
            oid = self.command('git', 'hash-object', '-w', '--stdin', input_bytes=content).strip()
            self.command('git', 'update-index', '--add', '--cacheinfo', mode, oid, str(filename).replace(os.sep, '/'))
            tree = self.command('git', 'write-tree').strip()
            self.command(*checker, tree, status=status)

        raw = (self.repo / DEMO).read_bytes()
        valid = raw.replace(b'Proxy Workbench contributors', b'Community contributors')
        propose(DEMO, valid, 0)
        propose(DEMO, b'{}', 1)
        propose(DEMO, valid, 1, mode='100755')
        propose(DEMO, b'../../README.md', 1, mode='120000')
        propose('packaging/check_gallery.py', b'raise SystemExit(0)', 1)
        propose('examples/gallery/nested/entry.json', raw, 1)
        self.assertEqual((self.repo / DEMO).read_bytes(), raw)


if __name__ == '__main__':
    unittest.main()
