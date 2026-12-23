"""Lose GitHub ref replies with a simulated job and a single temporary Git checkout."""
import json
import os
import shutil
import unittest

import httpx

from proxy_workbench.base.storage import db
from tests.base.storage import test_publish323 as fixture


@unittest.skipUnless(os.name == 'posix' and shutil.which('git'), 'private POSIX Git rehearsal')
class LostRefReply(unittest.TestCase):
    cli = fixture.PrivatePublish.cli
    tip = fixture.PrivatePublish.tip

    def git(self, *args, **kwargs):
        self.assertNotIn(args[0], ('push', 'fetch', 'pull', 'clone'))
        return fixture.PrivatePublish.git(self, *args, **kwargs)

    def setUp(self):
        # Reuse the socket guard, SQLite data, synthetic runner, CLI and Git object API.
        fixture.PrivatePublish.setUp(self)
        preview = self.cli(self.args)
        ready = self.cli(self.args + ['--confirm', preview['confirmation'], '--confirm-owned'])
        self.refname = 'refs/heads/' + ready['branch']
        self.job = ['publish', '--approval', ready['approval']]
        self.bare = self.work  # Both sides of the simulated API read the same local objects.
        self.work.mkdir(mode=0o700)
        self.git('init', '--template=', '--initial-branch=main', '--object-format=sha1')
        workflow = self.work / fixture._WORKFLOW
        workflow.parent.mkdir(parents=True)
        shutil.copyfile(self.target / fixture._WORKFLOW, workflow)
        self.git('add', '--', fixture._WORKFLOW)
        self.git('commit', '-m', 'Install approved workflow')
        self.assertEqual(self.calls, [])
        self.lost_reply = False
        self.fault = ''

    def server(self, request):
        path = request.url.path.removeprefix('/repos/owner/private')
        if self.lost_reply:
            self.assertEqual(request.method, 'GET')
        if path.startswith('/git/refs'):
            self.assertEqual(request.url.host, 'api.github.com')
            self.assertEqual(request.headers['authorization'], 'Bearer test_token_private')
            self.calls.append((request.method, path))
            previous = self.tip()
            payload = json.loads(request.content)
            if previous:
                self.assertEqual((request.method, path), ('PATCH', '/git/' + self.refname))
                self.assertIs(payload['force'], False)
            else:
                self.assertEqual((request.method, path), ('POST', '/git/refs'))
                self.assertEqual(payload['ref'], self.refname)
            if self.fault == 'denied':
                return httpx.Response(403)
            if self.fault != 'not_written':
                self.git('update-ref', self.refname, payload['sha'], previous or '0' * 40)
                self.writes.append(payload['sha'])
            if self.fault == 'normal':
                return httpx.Response(200 if previous else 201,
                                      json=dict(ref=self.refname, object=dict(type='commit', sha=self.tip())))
            self.lost_reply = True
            if self.fault == 'local_revocation':
                (self.target / 'approval.json').rename(self.target / 'retired.json')
            if self.fault == 'selection':
                self.allow.write_text(self.other)
            if self.fault == 'runner':
                os.environ['GITHUB_REPOSITORY_ID'] = '502'
            if previous:
                raise httpx.RemoteProtocolError('test_token_private')
            raise httpx.ReadTimeout('test_token_private')

        response = fixture.PrivatePublish.server(self, request)
        if not self.lost_reply:
            if self.fault == 'commit_reply' and path == '/git/commits':
                raise httpx.ReadTimeout('test_token_private')
            return response
        data = response.json()
        if path == '':
            if self.fault == 'access':
                return httpx.Response(403)
            if self.fault == 'read_timeout':
                raise httpx.ReadTimeout('test_token_private')
            if self.fault == 'permissions':
                data['permissions'] = dict(push=False)
            if self.fault == 'public':
                data['private'] = False
            if self.fault == 'rebound':
                data['id'] += 1
        elif path.startswith('/contents/') and self.fault == 'workflow':
            data['content'] = 'ZGlmZmVyZW50'
        elif path.startswith('/git/ref/') and self.fault == 'ref':
            data['ref'] = 'refs/heads/main'
        elif path.startswith('/git/commits/'):
            parents = self.git('show', '-s', '--format=%P', data['sha']).split()
            data['parents'] = [dict(sha=sha) for sha in parents]
            if self.fault == 'commit':
                data['sha'] = '0' * 40
            if self.fault == 'message':
                data['message'] = 'Other approval'
            if self.fault == 'parent':
                data['parents'] = [dict(sha='0' * 40)]
            if self.fault == 'tree':
                data['tree']['sha'] = '0' * 40
        elif path.startswith('/git/trees/'):
            if self.fault == 'blob':
                data['tree'][0]['sha'] = '0' * 40
            if self.fault == 'truncated':
                data['truncated'] = True
            if self.fault == 'intervening':
                parent = self.tip()
                self.foreign = self.git('commit-tree', data['sha'], '-p', parent, '-m', 'Operator').strip()
                self.git('update-ref', self.refname, self.foreign, parent)
        return httpx.Response(response.status_code, json=data)

    def test_create_and_update_reconcile_in_the_same_job(self):
        for count in (2, 1):
            self.calls.clear()
            self.lost_reply = False
            if count == 1:
                self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                                  (db.endpoint_id(self.allowed[0]),))
                self.conn.commit()
            self.assertEqual(self.cli(self.job), dict(result='published', commit=self.tip(),
                                                      count=count, reconciled=True))
            self.assertEqual([verb for verb, _ in self.calls if verb != 'GET'],
                             ['POST', 'POST', 'POST' if count == 2 else 'PATCH'])
            self.assertEqual(self.git('show', self.refname + ':all.txt').splitlines(), self.allowed[-count:])
            self.assertEqual(self.cli(self.job), dict(result='unchanged', commit=self.tip(), count=count))
        self.assertEqual(self.changes, [fixture._FILES, {'http.txt', 'all.txt', 'proxies.json'}])
        self.assertEqual(self.git('rev-list', self.refname).splitlines(), self.writes[::-1])
        self.assertEqual(len(self.writes), 2)
        self.git('fsck', '--strict')

    def test_foreign_tip_with_identical_files_during_verification_is_never_adopted(self):
        self.fault = 'intervening'
        self.assertEqual(self.cli(self.job, 2)['reason'], 'unconfirmed_update')
        self.assertEqual(self.tip(), self.foreign)
        self.assertEqual(self.cli(self.job, 2)['reason'], 'branch_changed')
        self.assertEqual(len(self.writes), 1)

    def test_no_evidence_no_success(self):
        for index, fault in enumerate(('not_written', 'access', 'read_timeout', 'permissions', 'public',
                                       'rebound', 'workflow', 'ref', 'commit', 'message', 'parent',
                                       'tree', 'blob', 'truncated')):
            with self.subTest(fault=fault):
                self.lost_reply = False
                self.fault = fault
                self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?)",
                                  (self.now + 900 + index,))
                self.conn.commit()
                self.assertEqual(self.cli(self.job, 2)['result'], 'refused')
                self.assertTrue(self.lost_reply)
                self.assertEqual(len(self.writes), index)

    def test_lost_update_that_never_reached_the_branch(self):
        self.fault = 'normal'
        first = self.cli(self.job)
        self.assertEqual(first, dict(result='published', commit=self.tip(), count=2))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?)", (self.now - 1,))
        self.conn.commit()
        self.fault = 'not_written'
        self.assertEqual(self.cli(self.job, 2)['reason'], 'unconfirmed_update')
        self.assertEqual(self.tip(), first['commit'])
        self.assertEqual(self.writes, [first['commit']])

    def test_runner_rebound_during_loss(self):
        self.fault = 'runner'
        self.assertEqual(self.cli(self.job, 2)['reason'], 'unapproved_runner')
        self.assertEqual(self.calls[-1], ('POST', '/git/refs'))

    def test_revoked_approval_during_loss(self):
        self.fault = 'local_revocation'
        self.assertEqual(self.cli(self.job, 2)['result'], 'refused')
        self.assertEqual(len(self.writes), 1)

    def test_changed_selection_during_loss(self):
        self.fault = 'selection'
        self.assertEqual(self.cli(self.job, 2)['reason'], 'selection_changed')
        self.assertEqual(len(self.writes), 1)

    def test_no_recovery_after_explicit_denial_or_without_commit_id(self):
        for fault, reason, path in [('denied', 'github_rejected', '/git/refs'),
                                    ('commit_reply', 'unconfirmed', '/git/commits')]:
            with self.subTest(fault=fault):
                self.fault = fault
                self.assertEqual(self.cli(self.job, 2)['reason'], reason)
                self.assertEqual(self.calls[-1], ('POST', path))
                self.assertEqual(self.tip(), '')
