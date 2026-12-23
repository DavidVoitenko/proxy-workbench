"""End-to-end moderation and pinned sync in a disposable local clone."""
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.integrations.gallery import repository as gallery_repository
from proxy_workbench.proxies.checks import profiles
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
ENTRY = 'examples/gallery/service-basic.json'


class CommunitySync(unittest.TestCase):
    def test_patch_review_install_update_and_local_edits(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        source, clone = tmp / 'source', tmp / 'local clone'
        gallery_repository.create_repository(source)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='',
                   GIT_AUTHOR_NAME='Test', GIT_COMMITTER_NAME='Test',
                   GIT_AUTHOR_EMAIL='test@example.invalid', GIT_COMMITTER_EMAIL='test@example.invalid')

        def run(*cmd, cwd=clone, data=None, error=None, local_clone=False):
            proc = subprocess.run(cmd, cwd=cwd, input=data, capture_output=True,
                                  env=dict(env, GIT_ALLOW_PROTOCOL='file') if local_clone else env)
            self.assertEqual(proc.returncode, 2 if error else 0, (proc.stdout, proc.stderr))
            if error:
                self.assertIn(error, proc.stderr.decode())
            return proc.stdout.decode().strip()

        # All Git writes target synthetic objects in the temporary directory.
        files = [p.relative_to(source).as_posix() for p in source.rglob('*')
                 if '.git' not in p.relative_to(source).parts and p.is_file()]
        run('git', 'update-index', '--add', '--', *files, cwd=source)
        tree = run('git', 'write-tree', cwd=source)
        base = run('git', 'commit-tree', tree, '-m', 'base', cwd=source)
        run('git', 'update-ref', 'refs/heads/main', base, cwd=source)
        run('git', 'clone', '--local', '--no-hardlinks', '--template=', source, clone, cwd=tmp,
            local_clone=True)

        def sync(commit, *opts, error=None):
            out = run(sys.executable, '-B', '-S', '-m', 'proxy_workbench.profile_gallery',
                      'sync', 'service-basic', '--db', tmp / 'data', '--repository', clone,
                      '--approved-commit', commit, '--json', *opts, cwd=ROOT, error=error)
            return None if error else json.loads(out)

        store = profiles.open_store(tmp / 'data')
        self.addCleanup(store.close)
        plan = sync(base)
        self.assertEqual(plan['action'], 'create')
        self.assertFalse(store.list())
        installed = sync(base, '--confirm-sha256', plan['confirm_sha256'])
        profile_id = installed['result']['profile_id']
        self.assertEqual(installed['result']['profile_revision'], 1)
        store.set_default(profile_id)

        original = (clone / ENTRY).read_text(encoding='utf-8')
        edited = json.loads(original)
        spec = store.head(profile_id).spec.copy_of(attempts=2)
        edited['profile'].update(config=spec.as_dict(), digest=spec.digest)
        proposed = json.dumps(edited, indent=2, ensure_ascii=False) + '\n'
        patch = ''.join(difflib.unified_diff(original.splitlines(True), proposed.splitlines(True),
                                             'a/' + ENTRY, 'b/' + ENTRY))
        run('git', 'apply', '--cached', '-', data=patch.encode())
        head = run('git', 'commit-tree', run('git', 'write-tree'), '-p', base, '-m', 'proposal')
        report = json.loads(run(sys.executable, '-I', '-B', '-S', 'packaging/review_pr.py',
                                base, head, '--json'))
        self.assertTrue(report['passed'])
        self.assertEqual(report['changes'][0]['sha256'], hashlib.sha256(proposed.encode()).hexdigest())
        sync(head, error='E_GALLERY_REPOSITORY')  # passing review alone is insufficient
        run('git', 'update-ref', 'refs/heads/main', head, base)
        sync(base, error='E_GALLERY_REPOSITORY')
        sync('main', error='E_GALLERY_REPOSITORY')
        # A dirty working copy and its checker are never used as the approved source.
        (clone / ENTRY).write_text('{}')
        (clone / 'packaging/check_gallery.py').write_text('raise SystemExit(1)')
        update = ('--update', profile_id + '@1', '--from-commit', base)
        plan = sync(head, *update)
        self.assertEqual(plan['action'], 'update')
        self.assertEqual(plan['entry']['sha256'], report['changes'][0]['sha256'])
        sync(head, *update, '--confirm-sha256', plan['entry']['sha256'], error='E_GALLERY_CONFIRM')
        self.assertEqual(store.head(profile_id).revision, 1)
        done = sync(head, *update, '--confirm-sha256', plan['confirm_sha256'])
        self.assertEqual(done['result']['profile_id'], profile_id)
        self.assertEqual(done['result']['profile_revision'], 2)
        self.assertTrue(store.head(profile_id).is_default)
        self.assertEqual([r.spec.attempts for r in store.history(profile_id)], [1, 2])
        sync(head, *update, error='E_GALLERY_SHADOW')
        current = ('--update', profile_id + '@2', '--from-commit', head)
        same = sync(head, *current)
        self.assertEqual(same['action'], 'reuse')
        local = store.update(profile_id, spec.copy_of(description='Local changes'))
        sync(head, *current, '--confirm-sha256', same['confirm_sha256'], error='E_GALLERY_SHADOW')
        sync(head, '--update', local.row_id, '--from-commit', head, error='E_GALLERY_SHADOW')
        self.assertEqual(store.head(profile_id).spec.description, 'Local changes')

        # One unrelated bad entry blocks the whole catalog even if main was advanced.
        other = 'examples/gallery/demo-status-page.json'
        oid = run('git', 'hash-object', '-w', '--stdin', data=b'{}')
        run('git', 'update-index', '--cacheinfo', '100644', oid, other)
        bad = run('git', 'commit-tree', run('git', 'write-tree'), '-p', head, '-m', 'invalid')
        run('git', 'update-ref', 'refs/heads/main', bad, head)
        sync(bad, error='E_GALLERY_REPOSITORY')
        self.assertEqual(store.head(profile_id).ref, local)
