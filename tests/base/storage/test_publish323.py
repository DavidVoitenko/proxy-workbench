"""Rehearse the GitHub CLI entirely offline. Mock HTTP, use real local Git for every object and ref."""
import base64
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from tests.proxies.export import test_publish211 as fixture


_WORKFLOW = '.github/workflows/workbench-private.yml'
_FILES = {'README.md', 'proxies.json', 'all.txt', 'http.txt', 'socks5.txt'}


@unittest.skipUnless(os.name == 'posix' and shutil.which('git'), 'private POSIX Git rehearsal')
class PrivatePublish(unittest.TestCase):
    cli = fixture.ScheduledExport.cli

    def setUp(self):
        # Reuse the private SQLite collection, temporary home, fake job environment,
        # socket guard and MockTransport. Its callback is this class's server.
        fixture.ScheduledExport.setUp(self)
        self.args[0] = 'publish'
        self.home = self.data.parent
        self.work = self.home / 'work'
        self.bare = self.home / 'private.git'
        self.changes = []
        self.before_push = None
        self.deny = False

    def git(self, *args, remote=False, raw=b''):
        env = dict(PATH=os.environ['PATH'], GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_TERMINAL_PROMPT='0', GIT_ALLOW_PROTOCOL='file', GIT_ATTR_NOSYSTEM='1',
                   GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL='test@example.invalid',
                   GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL='test@example.invalid')
        return subprocess.run(['git', '-c', 'core.hooksPath=' + os.devnull, '-c', 'gc.auto=0', *args],
                              cwd=self.bare if remote else self.work, env=env, input=raw,
                              timeout=15, check=True, capture_output=True).stdout.decode()

    def setup_workflow(self):
        # Invoke the actual command line in a child with no job token.
        def command(*extra):
            env = {key: os.environ[key] for key in ('PATH', 'PYTHONPATH', 'WORKBENCH_TEST_OFFLINE_LOG')}
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'export-events',
                                     *self.args, *extra], check=True, capture_output=True, timeout=30,
                                    env=dict(env, HOME=str(self.home)))
            return json.loads(result.stdout)

        preview = command()
        self.assertFalse(self.target.exists())
        ready = command('--confirm', preview['confirmation'], '--confirm-owned')
        self.assertEqual(ready['result'], 'github_prepared')
        self.assertEqual(ready['sha256'], preview['sha256'])
        self.assertEqual(ready['branch'], preview['branch'])
        self.assertEqual(ready['workflow'], _WORKFLOW)
        self.assertEqual(ready['snapshot'], 'snapshot')
        self.refname = 'refs/heads/' + ready['branch']
        self.job = ['publish', '--approval', ready['approval']]
        self.initial = {p.name: p.read_bytes() for p in (self.target / 'snapshot').iterdir()}
        self.assertEqual(set(self.initial), _FILES)
        self.assertEqual({k: hashlib.sha256(v).hexdigest() for k, v in self.initial.items()}, ready['sha256'])
        self.assertEqual(json.loads(self.initial['proxies.json']),
                         dict(schema=1, entries=preview['entries'], expires_at=self.now + 1800))
        self.assertEqual(self.initial['all.txt'].decode().splitlines(), self.allowed)
        self.assertEqual(self.initial['http.txt'].decode().splitlines(), self.allowed[:1])
        self.assertEqual(self.initial['socks5.txt'].decode().splitlines(), self.allowed[1:])
        self.assertIn('Сделано с Proxy Workbench', self.initial['README.md'].decode())
        for path in [self.target, *self.target.rglob('*')]:
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700 if path.is_dir() else 0o600)
        template = (self.target / _WORKFLOW).read_text()
        self.assertIn('cron: \'7,22,37,52 * * * *\'', template)
        self.assertIn('workflow_dispatch:', template)
        self.assertIn('contents: write', template)
        self.assertIn('github.event.repository.private == true', template)
        self.assertIn('github.repository_id == \'501\'', template)
        self.assertTrue(template.rstrip().endswith('-IB -m proxy_workbench export-events ' + ' '.join(self.job)))
        self.assertNotIn('192.0.2.', template)
        for private in [self.other, str(self.home), 'owner.invalid', 'test_token_private', 'approval.json']:
            self.assertNotIn(private, template + str(self.initial))
        self.work.mkdir(mode=0o700)
        self.bare.mkdir(mode=0o700)
        self.git('init', '--template=', '--initial-branch=main', '--object-format=sha1')
        self.git('init', '--bare', '--template=', '--initial-branch=main', '--object-format=sha1', remote=True)
        self.assertEqual(stat.S_IMODE(self.bare.stat().st_mode), 0o700)
        (self.work / _WORKFLOW).parent.mkdir(parents=True)
        shutil.copyfile(self.target / _WORKFLOW, self.work / _WORKFLOW)
        self.git('add', '--', _WORKFLOW)
        self.git('commit', '-m', 'Install approved workflow')
        self.git('push', str(self.bare), 'main')
        self.assertEqual(self.git('ls-tree', '-r', '--name-only', 'main', remote=True).strip(), _WORKFLOW)
        self.assertEqual(self.calls, [])

    def tip(self):
        return self.git('for-each-ref', '--format=%(objectname)', self.refname, remote=True).strip()

    def server(self, request):
        self.assertEqual(request.url.host, 'api.github.com')
        self.assertEqual(request.headers['authorization'], 'Bearer test_token_private')
        method = request.method
        path = request.url.path.removeprefix('/repos/owner/private')
        self.calls.append((method, path))
        payload = json.loads(request.content) if request.content else None
        if not path and method == 'GET':
            return httpx.Response(200, json=self.repo)
        if path == '/contents/' + _WORKFLOW and method == 'GET':
            self.assertEqual(request.url.params['ref'], 'main')
            raw = self.git('show', 'main:' + _WORKFLOW, remote=True).encode()
            content = base64.b64encode(raw).decode()
            return httpx.Response(200, json=dict(type='file', encoding='base64', content=content))
        if path == '/git/ref/' + self.refname[5:] and method == 'GET':
            tip = self.tip()
            return httpx.Response(200 if tip else 404, json=dict(ref=self.refname, object=dict(type='commit', sha=tip)))
        if path.startswith('/git/commits/') and method == 'GET':
            sha = path.split('/')[-1]
            tree, message = self.git('log', '-1', '--format=%T%n%B', sha, remote=True).strip().split('\n', 1)
            return httpx.Response(200, json=dict(sha=sha, tree=dict(sha=tree), message=message))
        if path.startswith('/git/trees/') and method == 'GET':
            sha = path.split('/')[-1]
            entries = []
            for line in self.git('ls-tree', sha, remote=True).splitlines():
                mode, kind, oid, name = line.split()
                entries.append(dict(mode=mode, type=kind, sha=oid, path=name))
            return httpx.Response(200, json=dict(sha=sha, truncated=False, tree=entries))
        if self.deny:
            return httpx.Response(403)
        if path == '/git/trees' and method == 'POST':
            self.git('read-tree', payload.get('base_tree', '--empty'))
            self.changes.append({f['path'] for f in payload['tree']})
            for f in payload['tree']:
                self.assertIn(f['path'], _FILES)
                self.assertEqual((f['mode'], f['type']), ('100644', 'blob'))
                blob = self.git('hash-object', '-w', '--stdin', raw=f['content'].encode()).strip()
                self.git('update-index', '--add', '--cacheinfo', '100644', blob, f['path'])
            return httpx.Response(201, json=dict(sha=self.git('write-tree').strip()))
        if path == '/git/commits' and method == 'POST':
            tip = self.tip()
            self.assertEqual(payload['parents'], [tip] if tip else [])
            parents = ['-p', tip] if tip else []
            sha = self.git('commit-tree', payload['tree'], *parents, '-m', payload['message']).strip()
            return httpx.Response(201, json=dict(sha=sha))
        if self.tip():
            self.assertEqual((method, path), ('PATCH', '/git/' + self.refname))
            self.assertIs(payload['force'], False)
        else:
            self.assertEqual((method, path), ('POST', '/git/refs'))
            self.assertEqual(payload['ref'], self.refname)
        if self.before_push:
            self.before_push()
        try:
            self.git('push', str(self.bare), payload['sha'] + ':' + self.refname)
        except subprocess.CalledProcessError:
            return httpx.Response(422)
        self.writes.append(self.tip())
        return httpx.Response(201 if method == 'POST' else 200,
                              json=dict(ref=self.refname, object=dict(type='commit', sha=self.tip())))

    def test_install_commit_repeat_revoke_and_stop(self):
        self.setup_workflow()
        with patch.dict(os.environ, GITHUB_EVENT_NAME='workflow_dispatch'):
            first = self.cli(self.job)
        self.assertEqual(first, dict(result='published', commit=self.tip(), count=2))
        self.assertEqual(self.git('rev-list', '--count', self.refname, remote=True).strip(), '1')
        for name, raw in self.initial.items():
            self.assertEqual(self.git('show', self.refname + ':' + name, remote=True).encode(), raw)
        self.calls.clear()
        self.assertEqual(self.cli(self.job), dict(first, result='unchanged'))
        self.assertTrue(all(method == 'GET' for method, _ in self.calls))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.allowed[0]),))
        self.conn.commit()
        self.deny = True
        self.assertEqual(self.cli(self.job, 2)['reason'], 'github_rejected')
        self.assertEqual(self.tip(), first['commit'])
        self.deny = False
        self.assertEqual(self.cli(self.job)['count'], 1)
        self.assertEqual(self.changes, [_FILES, {'http.txt', 'all.txt', 'proxies.json'}])
        self.assertEqual(self.git('show', self.refname + ':all.txt', remote=True).splitlines(), self.allowed[1:])
        self.assertEqual(self.git('show', self.refname + ':http.txt', remote=True), '')
        self.assertEqual(self.git('rev-parse', self.refname + '^', remote=True).strip(), first['commit'])
        self.assertEqual(self.git('rev-list', '--count', self.refname, remote=True).strip(), '2')
        self.assertEqual(self.git('ls-tree', '-r', '--name-only', 'main', remote=True).strip(), _WORKFLOW)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?)", (self.now + 900,))
        self.conn.commit()
        self.assertEqual(self.cli(self.job)['count'], 1)
        self.assertEqual(self.changes[-1], {'proxies.json'})
        self.assertEqual(json.loads(self.git('show', self.refname + ':proxies.json', remote=True))['expires_at'],
                         self.now + 900)
        self.git('fsck', '--strict', remote=True)
        self.assertEqual(len(self.writes), 3)
        (self.target / 'approval.json').rename(self.target / 'retired.json')
        self.calls.clear()
        self.cli(self.job, 2)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.tip(), self.writes[-1])

    def test_intervening_commit_is_never_replaced(self):
        self.setup_workflow()
        self.cli(self.job)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?)", (self.now - 1,))
        self.conn.commit()

        def advance():
            parent = self.tip()
            self.foreign = self.git('commit-tree', parent + '^{tree}', '-p', parent, '-m', 'Operator').strip()
            self.git('push', str(self.bare), self.foreign + ':' + self.refname)

        self.before_push = advance
        self.assertEqual(self.cli(self.job, 2)['reason'], 'github_rejected')
        self.assertEqual(self.tip(), self.foreign)
        self.calls.clear()
        self.assertEqual(self.cli(self.job, 2)['reason'], 'branch_changed')
        self.assertTrue(all(method == 'GET' for method, _ in self.calls))
        self.assertEqual(len(self.writes), 1)

    def test_changed_installation_or_unsafe_permissions_stop_before_upload(self):
        self.setup_workflow()
        with patch.dict(self.repo, private=False):
            self.assertEqual(self.cli(self.job, 2)['reason'], 'repository_changed')
        (self.work / _WORKFLOW).write_text('changed')
        self.git('commit', '-am', 'Change workflow')
        self.git('push', str(self.bare), 'main')
        self.assertEqual(self.cli(self.job, 2)['reason'], 'workflow_changed')
        self.assertTrue(all(method == 'GET' for method, _ in self.calls))
        self.calls.clear()
        (self.target / 'approval.json').chmod(0o644)
        self.cli(self.job, 2)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.tip(), '')

    def test_preview_requires_private_selection_and_exact_observations(self):
        preview = self.cli(self.args)
        confirm = ['--confirm-owned', '--confirm', preview['confirmation']]
        self.cli(['github-workflow', *self.args[1:], *confirm], 2)
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?)", (self.now + 900,))
        self.conn.commit()
        self.assertEqual(self.cli(self.args + confirm, 2)['reason'], 'review_required')
        self.allow.chmod(0o644)
        self.cli(self.args, 2)
        self.allow.chmod(0o600)
        self.allow.write_text('http://account:test_token_private@192.0.2.4:8333')
        self.cli(self.args, 2)
        self.allow.write_text(self.allowed[0])
        self.conn.execute("UPDATE membership SET origin='source' WHERE collection_id=?", (self.group,))
        self.conn.commit()
        self.assertEqual(self.cli(self.args, 2)['reason'], 'selection_not_fresh')
        self.assertFalse(self.target.exists())
        self.assertEqual(self.calls, [])
