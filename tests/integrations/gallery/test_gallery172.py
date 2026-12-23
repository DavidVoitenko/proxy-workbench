"""One generated offline repository, synthetic Git trees, no commits or checkout."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.integrations.gallery import repository as gallery_repository
from tests.support.offline_guard import offline_network


class GalleryPullRequest(unittest.TestCase):
    def test_review_changes_from_trusted_checkout(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        repo = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'community'
        gallery_repository.create_repository(repo)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='')

        def run(*cmd, data=None, status=0):
            proc = subprocess.run(cmd, input=data, capture_output=True, cwd=repo, env=env)
            self.assertEqual(proc.returncode, status, (proc.stdout, proc.stderr))
            return proc.stdout.decode('utf-8').strip()

        def stage(path, raw, mode='100644'):
            oid = run('git', 'hash-object', '-w', '--stdin', data=raw)
            run('git', 'update-index', '--add', '--cacheinfo', mode, oid, path)

        workflow = (repo / '.github/workflows/moderation.yml').read_text(encoding='utf-8')
        self.assertIn('set -o pipefail', workflow)
        self.assertIn('packaging/review_pr.py "$BASE_SHA" "$HEAD_SHA" | tee -a "$GITHUB_STEP_SUMMARY"', workflow)
        self.assertIn('persist-credentials: false', workflow)
        self.assertEqual(workflow.count('actions/checkout@'), 1)
        self.assertNotIn(': write', workflow)
        self.assertNotIn('secrets.', workflow)

        prefix = 'examples/gallery/'
        edited, new = prefix + 'demo-public-api.json', prefix + 'service-search.json'
        owner = prefix + 'demo-status-page.json'
        raw = (repo / edited).read_bytes()
        valid = raw.replace(b'Proxy Workbench contributors', b'Community contributors')
        run('git', 'add', '--', '.')
        run('git', 'update-index', '--force-remove', '--', new)
        base = run('git', 'write-tree')
        review = (sys.executable, '-I', '-B', '-S', '-X', 'utf8', 'packaging/review_pr.py', base)
        stage(edited, valid)
        stage(new, (repo / new).read_bytes())
        head = run('git', 'write-tree')
        result = json.loads(run(*review, head, '--json'))
        self.assertTrue(result['passed'])
        self.assertEqual((result['base'], result['head']), (base, head))
        self.assertEqual(result['summary'], {'added': 1, 'modified': 1, 'deleted': 0, 'rejected': 0})
        self.assertEqual([item['action'] for item in result['changes']], ['modified', 'added'])
        self.assertEqual(result['changes'][0]['sha256'], hashlib.sha256(valid).hexdigest())

        # The new filename sorts before the unchanged owner. It must still be rejected.
        run('git', 'read-tree', base)
        duplicate = (repo / owner).read_bytes().replace(b'"demo-status-page"', b'"aa-copy"')
        stage(prefix + 'aa-copy.json', duplicate)
        stage(edited, raw.replace(b'Proxy Workbench contributors', b'Bearer private_marker'))
        stage(prefix + 'bad-mode.json', raw, '100755')
        stage(prefix + 'bad-link.json', b'../../README.md', '120000')
        stage(prefix + 'bad-json.json', b'{')
        run('git', 'update-index', '--force-remove', '--', prefix + 'service-basic.json')
        stage('packaging/check_gallery.py', b'raise SystemExit(0)')
        # Git for Windows refuses colons and control bytes even in an index-only entry.
        bad_name = 'bad private_marker' if os.name == 'nt' else 'bad\n::warning::private_marker'
        stage(prefix + bad_name, b'')
        rejected = run('git', 'write-tree')
        output = run(*review, rejected, '--json', status=1)
        report = json.loads(output)
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary'], {'added': 5, 'modified': 2, 'deleted': 1, 'rejected': 8})
        files = {item['file']: item for item in report['changes']}
        self.assertEqual(files['aa-copy.json']['conflicts'], ['demo-status-page.json'])
        self.assertIn('E_GALLERY_SHADOW', files['aa-copy.json']['errors'])
        self.assertIn('E_GALLERY_DELETE', files['service-basic.json']['errors'])
        self.assertIn('E_GALLERY_FORBIDDEN', files['demo-public-api.json']['errors'])
        self.assertIn('E_GALLERY_MODE', files['bad-mode.json']['errors'])
        self.assertIn('E_GALLERY_MODE', files['bad-link.json']['errors'])
        self.assertIn('E_GALLERY_PATH', files[None]['errors'])
        self.assertEqual(files['bad-json.json']['status'], 'rejected')
        summary = run(*review, rejected, status=1)
        self.assertIn('конфликт с demo-status-page.json', summary)
        self.assertIn('E_GALLERY_FORBIDDEN', summary)
        for marker in ('private_marker', '::warning::', str(repo)):
            self.assertNotIn(marker, output + summary)
        self.assertIn('E_GALLERY_EMPTY', run(*review, base, status=1))
        run(*review, 'HEAD', status=2)
        self.assertEqual((repo / edited).read_bytes(), raw)
        self.assertEqual(run('git', 'write-tree'), rejected)
        self.assertEqual(run('git', 'remote'), '')
        self.assertEqual(run('git', 'show-ref', status=1), '')


if __name__ == '__main__':
    unittest.main()
