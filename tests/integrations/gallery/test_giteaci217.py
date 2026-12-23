"""Verify the shipped Gitea job's opt-in and fail-closed boundaries without network."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.gallery import repository as gallery_repository


URL = 'https://git.example.test/team/gallery'
BASE, HEAD = 'a' * 40, 'b' * 40


class PublicGallery(unittest.TestCase):
    def setUp(self):
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'review'
        gallery_repository.create_repository(target)
        self.job = runpy.run_path(str(target / 'packaging/gitea_review.py'))['main']
        self.sys = self.job.__globals__
        self.api = self.enterContext(patch.dict(self.sys, request=self.request))
        self.writes = []
        self.pr = dict(number=4, state='open', merged=False, head=dict(sha=HEAD),
                       base=dict(ref='main', sha=BASE, repo=dict(full_name='team/gallery')))
        self.report = dict(base=BASE, head=HEAD, passed=True, pull_request=4)
        self.branch = BASE
        self.secret = 'synthetic-only-credential-for-lab'
        self.review = self.enterContext(patch.object(subprocess, 'run', side_effect=self.validate))
        self.git = self.enterContext(patch.object(subprocess, 'check_output', side_effect=self.local))

    def local(self, args, **kwargs):
        self.assertIs(kwargs['stdin'], subprocess.DEVNULL)
        self.assertNotIn(self.secret, str((args, kwargs['env'])))
        if 'remote' in args:
            return (URL + '.git\n').encode()
        if 'rev-parse' in args:
            return BASE.encode()
        if 'fetch' in args:
            self.assertIn('+refs/pull/4/head:refs/pull/4/head', args)
        return b''

    def validate(self, command, **options):
        self.assertIs(options['stdin'], subprocess.DEVNULL)
        self.assertNotIn(self.secret, str((command, options['env'])))
        self.assertEqual(command[-6:], ['packaging/review_pr.py', BASE, HEAD, '--pull-request', '4', '--json'])
        return SimpleNamespace(returncode=0 if self.report['passed'] else 1, stdout=json.dumps(self.report))

    def request(self, repo, path, *, token=None, body=None):
        self.assertEqual(repo.geturl(), URL)
        if body is not None:
            self.assertEqual(token, self.secret)
            self.assertEqual(path, '/statuses/' + HEAD)
            self.writes.append(body['state'])
            return dict(status=body['state'], context=body['context'], sha=HEAD)
        self.assertIsNone(token)
        if path == '/branches/main':
            return dict(commit=dict(id=self.branch))
        self.assertEqual(path, '/pulls/4')
        return self.pr

    def call(self, status, *, publish=True, url=URL):
        argv = ['gitea_review.py', url, '--pull-request', '4']
        if publish:
            argv.append('--publish-status')
        pipe = io.TextIOWrapper(io.BytesIO((self.secret + '\n').encode()))
        with (patch.object(sys, 'argv', argv), patch.object(sys, 'stdin', pipe), pipe,
              redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out):
            self.assertEqual(self.job(), status, err.getvalue())
            self.assertNotIn(self.secret, err.getvalue() + out.getvalue())
            return json.loads(err.getvalue() if status == 2 else out.getvalue())

    def test_preview_and_signed_in_runner_publish_only_one_decision(self):
        self.assertFalse(self.call(0, publish=False)['status_published'])
        self.assertEqual(self.writes, [])
        self.assertTrue(self.call(0)['status_published'])
        self.report['passed'] = False
        self.assertTrue(self.call(1)['status_published'])
        self.assertEqual(self.writes, ['success', 'failure'])

    def test_refuse_new_main_inconsistent_report_and_untrusted_repository(self):
        for url in ('http://git.example.test/team/gallery', URL + '?v=1', URL + '/extra', URL + '.git',
                    'https://user@git.example.test/team/gallery'):
            self.assertEqual(self.call(2, url=url)['error'], 'invalid_repository')
        self.git.assert_not_called()
        self.branch = 'e' * 40
        self.assertEqual(self.call(2)['error'], 'stale_pull_request')
        self.branch = BASE
        self.report['head'] = 'f' * 40
        self.assertEqual(self.call(2)['error'], 'review_failed')
        self.pr['merged'] = True
        self.assertEqual(self.call(2)['error'], 'wrong_pull_request')
        self.assertEqual(self.writes, [])
