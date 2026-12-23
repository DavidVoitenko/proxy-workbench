"""Offline regression for fork PRs in a generated community gallery."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.integrations.gallery import repository as gallery_repository


class GalleryPullRequestRefs(unittest.TestCase):
    def test_pinned_pr_and_direct_updates(self):
        repo = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'gallery'
        gallery_repository.create_repository(repo)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='',
                   GIT_AUTHOR_NAME='Test', GIT_COMMITTER_NAME='Test',
                   GIT_AUTHOR_EMAIL='test@example.invalid', GIT_COMMITTER_EMAIL='test@example.invalid')

        def git(*args, data=None):
            return subprocess.check_output(['git', *args], input=data, cwd=repo, env=env).decode().strip()

        path = 'examples/gallery/service-basic.json'
        git('update-index', '--add', '--', path)
        base = git('commit-tree', git('write-tree'), '-m', 'base')
        git('update-ref', 'refs/remotes/origin/main', base)
        original = (repo / path).read_bytes()
        source = json.loads(original)
        ref = 'refs/pull/42/head'

        def push(parent):
            raw = (json.dumps(source, indent=2, ensure_ascii=False) + '\n').encode()
            oid = git('hash-object', '-w', '--stdin', data=raw)
            git('update-index', '--cacheinfo', '100644', oid, path)
            head = git('commit-tree', git('write-tree'), '-p', parent, '-m', 'proposal')
            git('update-ref', ref, head)
            return head

        def review(start, head, status=0, number='42'):
            proc = subprocess.run(
                [sys.executable, '-I', '-B', '-S', 'packaging/review_pr.py', start, head,
                 '--pull-request', number, '--json'], cwd=repo, capture_output=True, env=env)
            self.assertEqual(proc.returncode, status, (proc.stdout, proc.stderr))
            if status == 2:
                self.assertFalse(proc.stdout)
                if number.isdigit():
                    self.assertIn(b'E_GALLERY_PR', proc.stderr)
                return
            return json.loads(proc.stdout)

        source['summary'] = 'Updated description'
        accepted = push(base)
        review(base, accepted, 2)  # validator checkout has no matching HEAD yet
        git('update-ref', 'refs/heads/main', base)
        report = review(base, accepted)
        self.assertTrue(report['passed'])
        self.assertEqual(report['pull_request'], 42)
        review(base, accepted, 2, '43')
        review(base, accepted, 2, '42/head')
        source['profile']['name'] = 'Incompatible rename'
        incompatible = push(base)
        review(base, accepted, 2)  # author pushed again
        rejected = review(base, incompatible, 1)
        self.assertFalse(rejected['passed'])
        self.assertEqual(rejected['changes'][0]['errors'], ['E_GALLERY_IDENTITY'])
        git('update-ref', 'refs/remotes/origin/main', accepted)
        review(base, incompatible, 2)  # base SHA is no longer current
        git('update-ref', 'refs/heads/main', accepted)
        review(accepted, incompatible, 2)  # PR branch needs to include current main
        self.assertEqual((repo / path).read_bytes(), original)
