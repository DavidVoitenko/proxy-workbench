"""Two offline authors, one moderator, one local profile with personal edits."""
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
FILE = 'examples/gallery/service-basic.json'


class LocalPublication(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.clone = self.tmp / 'local clone'
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL='',
                        GIT_AUTHOR_NAME='Test', GIT_COMMITTER_NAME='Test',
                        GIT_AUTHOR_EMAIL='test@example.invalid', GIT_COMMITTER_EMAIL='test@example.invalid')
        source = self.tmp / 'source'
        gallery_repository.create_repository(source)
        paths = [p.relative_to(source).as_posix() for p in source.rglob('*')
                 if '.git' not in p.relative_to(source).parts and p.is_file()]
        self.command('git', 'update-index', '--add', '--', *paths, cwd=source)
        tree = self.command('git', 'write-tree', cwd=source)
        self.base = self.command('git', 'commit-tree', tree, '-m', 'base', cwd=source)
        self.command('git', 'update-ref', 'refs/heads/main', self.base, cwd=source)
        self.command('git', 'clone', '--local', '--no-hardlinks', '--template=', source,
                     self.clone, cwd=self.tmp, protocol='file')
        self.db = self.tmp / 'data'
        self.store = profiles.open_store(self.db)
        self.addCleanup(self.store.close)

    def command(self, *args, cwd=None, protocol='', error=None):
        result = subprocess.run(args, cwd=cwd or self.clone, capture_output=True,
                                env=dict(self.env, GIT_ALLOW_PROTOCOL=protocol))
        self.assertEqual(result.returncode, 2 if error else 0, (result.stdout, result.stderr))
        if error:
            self.assertIn(error, result.stderr.decode())
            return result.stderr.decode()
        return result.stdout.decode().strip()

    def cli(self, *args, error=None):
        return self.command(sys.executable, '-B', '-S', '-m', 'proxy_workbench.profile_gallery',
                            *args, cwd=ROOT, error=error)

    def sync(self, main, *options, error=None):
        out = self.cli('sync', 'service-basic', '--db', self.db, '--repository', self.clone,
                       '--approved-commit', main, '--json', *options, error=error)
        return out if error else json.loads(out)

    def submit(self, source, main, patch, *options, error=None):
        out = self.cli('propose', source, '--from-commit', self.base, '--approved-commit', main,
                       '--repository', self.clone, '--out', patch, '--json', *options, error=error)
        return out if error else json.loads(out)

    def moderate(self, report):
        patch, base = Path(report['patch']), report['approved_commit']
        self.assertEqual(hashlib.sha256(patch.read_bytes()).hexdigest(), report['patch_sha256'])
        self.command('git', 'apply', '--cached', patch)
        tree = self.command('git', 'write-tree')
        head = self.command('git', 'commit-tree', tree, '-p', base, '-m', 'proposal')
        review = json.loads(self.command(sys.executable, '-I', '-B', '-S', 'packaging/review_pr.py',
                                         base, head, '--json'))
        self.assertTrue(review['passed'])
        self.assertEqual(len(review['changes']), 1)
        self.assertEqual(review['changes'][0]['sha256'], report['sha256'])
        self.assertEqual(review['changes'][0]['action'], report['action'])
        self.command('git', 'update-ref', 'refs/heads/main', head, base)
        return head

    def test_conflicts_review_and_confirmed_update(self):
        plan = self.sync(self.base)
        pid = self.sync(self.base, '--confirm-sha256', plan['confirm_sha256'])['result']['profile_id']
        self.store.set_default(pid)
        original = self.store.head(pid)
        edited = self.store.update(pid, original.spec.copy_of(attempts=2))
        source = self.tmp / 'service-basic.json'
        self.cli('export', '--db', self.db, '--name', original.name, '--id', 'service-basic',
                 '--title', 'Service', '--maintainer', 'Alice', '--summary', 'Two attempts', '--out', source)
        # A dirty working file cannot enter the author's patch or be overwritten.
        (self.clone / FILE).write_bytes(b'local edits')
        patch = self.tmp / 'alice.patch'
        self.submit(source, self.base, patch, error='E_GALLERY_SHADOW')
        self.assertFalse(patch.exists())
        report = self.submit(source, self.base, patch, '--replace')
        self.submit(source, self.base, patch, '--replace', error='E_GALLERY_EXISTS')
        self.assertEqual(self.command('git', 'write-tree'), self.command('git', 'rev-parse', 'main^{tree}'))
        head = self.moderate(report)
        self.assertEqual((self.clone / FILE).read_bytes(), b'local edits')

        # Another author began on the old main. Re-check the stale file and a
        # differently named proposal with the first author's effective settings.
        second = self.tmp / 'bob.patch'
        source.write_bytes(source.read_bytes().replace(b'Alice', b'Bob'))
        self.submit(source, self.base, second, '--replace', error='E_GALLERY_REPOSITORY')
        self.submit(source, head, second, '--replace', error='E_GALLERY_SHADOW')
        independent = self.tmp / 'aa-second.json'
        duplicate = self.store.copy(pid, new_name='Second')
        self.cli('export', '--db', self.db, '--name', 'Second', '--id', 'aa-second',
                 '--title', 'Service', '--maintainer', 'Bob', '--summary', 'Second', '--out', independent)
        error = self.submit(independent, head, second, error='E_GALLERY_SHADOW')
        self.assertIn('service-basic.json', error)
        self.assertIn('aa-second.json', error)
        self.assertFalse(second.exists())
        data = json.loads(independent.read_bytes())
        independent.write_bytes(b'{"summary":"Bearer private_marker"}')
        rejected = self.submit(independent, head, second, error='E_GALLERY_REPOSITORY')
        self.assertNotIn('private_marker', rejected)
        self.assertFalse(second.exists())
        spec = self.store.head(duplicate.profile_id).spec.copy_of(attempts=3)
        data['profile'].update(config=spec.as_dict(), digest=spec.digest)
        independent.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode())
        head = self.moderate(self.submit(independent, head, second))

        local = self.store.update(pid, original.spec.copy_of(description='Personal settings'))
        options = ('--update', local.row_id, '--from-commit', self.base)
        self.sync(head, *options, error='E_GALLERY_SHADOW')
        self.sync(head, *options, '--keep-local-as', 'SECOND', error='E_GALLERY_SHADOW')
        keep = (*options, '--keep-local-as', 'Personal')
        plan = self.sync(head, *keep)
        self.assertEqual(plan['action'], 'copy_and_update')
        self.assertEqual(plan['local_copy']['source'], local.row_id)
        confirm = ('--confirm-sha256', plan['confirm_sha256'])
        self.sync(head, *options, '--keep-local-as', 'Other', *confirm, error='E_GALLERY_CONFIRM')
        # Force failure after the copy was inserted, then retry with the same plan.
        self.store.conn.execute("""CREATE TRIGGER stop_update BEFORE INSERT ON profiles
            WHEN NEW.revision > 1 BEGIN SELECT RAISE(ABORT, 'synthetic write failure'); END""")
        self.sync(head, *keep, *confirm, error='E_GALLERY_IO')
        self.assertIsNone(self.store.find('Personal'))
        self.assertEqual(self.store.head(pid).ref, local)
        self.store.conn.execute('DROP TRIGGER stop_update')
        done = self.sync(head, *keep, *confirm)
        saved = self.store.find('Personal')
        self.assertEqual(saved.ref.as_dict(), done['local_copy']['result'])
        self.assertEqual(saved.parent_id, local.row_id)
        self.assertEqual(saved.spec, self.store.get(pid, local.revision).spec)
        self.assertFalse(saved.is_default)
        self.assertEqual(self.store.head(pid).spec, self.store.get(pid, edited.revision).spec)
        self.assertTrue(self.store.head(pid).is_default)
        self.assertEqual(done['result']['profile_revision'], local.revision + 1)
        self.sync(head, *keep, *confirm, error='E_GALLERY_SHADOW')
