"""Scheduled publishing via the actual CLI and an in-memory GitHub API. Never contacts GitHub."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


class ScheduledExport(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = home / '.proxy-workbench-publish'
        self.data = home / 'data'
        self.data.mkdir(mode=0o700)
        self.conn = self.enterContext(proxytool.Workbench(self.data)).conn
        self.group = db.create_collection(self.conn, 'Private staging', kind='private')
        store_profile(self.conn, 'saved', dict(targets=[dict(url='https://owner.invalid/ping')]))
        self.allowed = ['http://192.0.2.2:8111', 'socks5://192.0.2.3:9222']
        self.other = 'http://192.0.2.4:8333'
        self.now = int(time.time())
        for address in [*self.allowed, self.other]:
            eid = add_candidate(self.conn, address, collection_id=self.group, origin='manual')
            row = dict(endpoint_id=eid, checked_at=self.now - 10, valid_until=self.now + 1800,
                       check_passed=True, min_target_reliability=1)
            store_result(self.conn, ('saved', address, row), collection_id=self.group)
        self.conn.commit()
        self.allow = home / 'own.txt'
        self.allow.write_text('\n'.join(self.allowed))
        self.allow.chmod(0o600)
        self.args = ['github-workflow', '--data', str(self.data), '--archive', str(self.target),
                     '--allow', str(self.allow), '--collection', self.group, '--profile', 'saved',
                     '--profile-revision', '1', '--repository', 'owner/private', '--repository-id', '501',
                     '--until', str(self.now + 3600)]
        self.enterContext(patch.object(Path, 'home', return_value=home))
        self.enterContext(patch.dict(os.environ, GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='schedule',
                                     GITHUB_REPOSITORY='owner/private', GITHUB_REPOSITORY_ID='501',
                                     GITHUB_WORKFLOW_REF='owner/private/.github/workflows/workbench-private.yml@refs/heads/main',
                                     GITHUB_API_URL='https://api.github.com', GITHUB_REF='refs/heads/main',
                                     RUNNER_OS='Linux', PWB_PUBLISH_TOKEN='test_token_private'))
        self.calls, self.writes = [], []
        self.repo = dict(private=True, visibility='private', id=501, full_name='owner/private',
                         default_branch='main', fork=False, archived=False)
        self.ref = None
        self.lose_reply = False
        client = httpx.Client

        def local(**kwargs):
            self.assertFalse(kwargs['trust_env'] or kwargs['follow_redirects'])
            return client(transport=httpx.MockTransport(self.server), **kwargs)

        self.enterContext(patch.object(httpx, 'Client', local))

    def server(self, request):
        self.assertEqual(request.url.host, 'api.github.com')
        self.assertEqual(request.headers['authorization'], 'Bearer test_token_private')
        method = request.method
        path = request.url.path.removeprefix('/repos/owner/private')
        self.calls.append((method, path))
        payload = json.loads(request.content) if request.content else None
        if not path and method == 'GET':
            return httpx.Response(200, json=self.repo)
        if path == '/git/ref/heads/' + self.branch and method == 'GET':
            return httpx.Response(200 if self.ref else 404, json=self.ref or {})
        if path == '/git/trees' and method == 'POST':
            self.files = {f['path']: f['content'] for f in payload['tree']}
            self.tree = hashlib.sha256(request.content).hexdigest()[:40]
            return httpx.Response(201, json=dict(sha=self.tree))
        if path == '/git/commits' and method == 'POST':
            self.assertEqual(payload['tree'], self.tree)
            self.assertEqual(payload['parents'], [] if not self.ref else [self.ref['object']['sha']])
            self.commit = dict(message=payload['message'], tree=dict(sha=self.tree),
                               sha=hashlib.sha256(request.content).hexdigest()[:40])
            return httpx.Response(201, json=self.commit)
        if path == '/git/commits/' + self.commit['sha'] and method == 'GET':
            return httpx.Response(200, json=self.commit)
        if self.ref is None:
            self.assertEqual((method, path), ('POST', '/git/refs'))
            self.assertEqual(payload['ref'], 'refs/heads/' + self.branch)
        else:
            self.assertEqual((method, path), ('PATCH', '/git/refs/heads/' + self.branch))
            self.assertIs(payload['force'], False)
        self.assertEqual(payload['sha'], self.commit['sha'])
        self.ref = dict(ref='refs/heads/' + self.branch, object=dict(type='commit', sha=payload['sha']))
        self.writes.append(self.ref)
        if self.lose_reply:
            raise httpx.ReadTimeout('test_token_private')
        return httpx.Response(201 if method == 'POST' else 200, json=self.ref)

    def cli(self, args, expected=0):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = __main__.main(['export-events', *args])
        self.assertNotIn('test_token_private', out.getvalue())
        self.assertEqual(rc, expected, out.getvalue())
        return json.loads(out.getvalue())

    def prepare(self):
        plan = self.cli(self.args)
        self.assertFalse(self.target.exists())
        self.assertEqual([x['proxy'] for x in plan['entries']], self.allowed)
        self.branch = plan['branch']
        result = self.cli(self.args + ['--confirm', plan['confirmation'], '--confirm-owned'])
        self.assertEqual(result['branch'], self.branch)
        self.assertEqual(self.calls, [])
        workflow = (self.target / 'workbench-private.yml').read_text()
        self.assertIn('${{ github.token }}', workflow)
        self.assertIn('schedule:', workflow)
        self.assertNotIn('192.0.', workflow)
        self.assertNotIn(str(self.data), workflow)
        self.assertNotIn('test_token_private', workflow)
        digest = hashlib.sha256((self.target / 'approval.json').read_bytes()).hexdigest()
        self.assertEqual(result['approval'], digest)
        self.publish = ['publish-github', '--approval', digest]

    def test_schedule_filters_stale_and_restricted_and_does_not_duplicate_a_lost_reply(self):
        self.prepare()
        self.lose_reply = True
        self.assertEqual(self.cli(self.publish, 2)['reason'], 'unconfirmed')
        self.lose_reply = False
        self.assertEqual(self.cli(self.publish)['result'], 'unchanged')
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(set(self.files), {'all.txt', 'http.txt', 'socks5.txt', 'proxies.json', 'README.md'})
        self.assertEqual(self.files['all.txt'].splitlines(), self.allowed)
        self.assertIn('Сделано с Proxy Workbench', self.files['README.md'])
        self.assertNotIn(self.other, str(self.files))
        self.assertNotIn('owner.invalid', str(self.files))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (db.endpoint_id(self.allowed[0]),))
        self.conn.commit()
        self.assertEqual(self.cli(self.publish)['count'], 1)
        self.assertEqual(self.files['http.txt'], '')
        self.assertEqual(self.files['socks5.txt'].splitlines(), self.allowed[1:])
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?)", (self.now - 1,))
        self.conn.commit()
        self.assertEqual(self.cli(self.publish)['count'], 0)
        self.assertEqual(self.files['all.txt'], '')
        self.assertEqual(json.loads(self.files['proxies.json'])['entries'], [])
        self.assertEqual(len(self.writes), 3)

    def test_no_upload_without_exact_repo_approval_and_trusted_runner(self):
        self.prepare()
        for key in ('private', 'id', 'default_branch', 'visibility', 'fork'):
            with self.subTest(key=key), patch.dict(self.repo, {key: not self.repo[key]}):
                self.assertEqual(self.cli(self.publish, 2)['reason'], 'repository_changed')
        self.assertTrue(all(call == ('GET', '') for call in self.calls))
        self.calls.clear()
        with patch.dict(os.environ, GITHUB_EVENT_NAME='pull_request'):
            self.assertEqual(self.cli(self.publish, 2)['reason'], 'unapproved_runner')
        with patch('time.time', return_value=self.now + 3601):
            self.assertEqual(self.cli(self.publish, 2)['reason'], 'expired')
        self.allow.write_text(self.other)
        self.assertEqual(self.cli(self.publish, 2)['reason'], 'selection_changed')
        (self.target / 'approval.json').write_bytes(b'{}')
        self.assertEqual(self.cli(self.publish, 2)['reason'], 'invalid_approval')
        self.assertEqual(self.calls, [])

    def test_foreign_commit_and_changed_selection_stop_the_update(self):
        self.prepare()
        self.cli(self.publish)
        self.commit['message'] = 'another author'
        self.calls.clear()
        self.assertEqual(self.cli(self.publish, 2)['reason'], 'branch_changed')
        self.assertTrue(all(method == 'GET' for method, path in self.calls))
        self.assertEqual(len(self.writes), 1)

    def test_revocation_before_remote_upload_stops_the_run(self):
        self.prepare()
        from proxy_workbench.proxies.export import events_github as delivery
        request = delivery._request
        visits = 0

        def revoke(*args, **kwargs):
            nonlocal visits
            result = request(*args, **kwargs)
            if args[2] == '/repos/owner/private':
                visits += 1
                if visits == 2:
                    self.allow.write_text(self.other)
            return result

        with patch.object(delivery, '_request', side_effect=revoke):
            self.assertEqual(self.cli(self.publish, 2)['reason'], 'selection_changed')
        self.assertEqual(visits, 2)
        self.assertTrue(all(method == 'GET' for method, path in self.calls))
        self.assertEqual(self.writes, [])

    def test_preview_cannot_be_reused_to_publish_a_different_set(self):
        first = self.cli(self.args)
        self.allow.write_text(self.other)
        self.cli(self.args + ['--confirm-owned', '--confirm', first['confirmation']], 2)
        self.assertFalse(self.target.exists())
        self.allow.write_text('http://account:test_token_private@192.0.2.4:8333')
        self.cli(self.args, 2)
        self.assertFalse(self.calls)
