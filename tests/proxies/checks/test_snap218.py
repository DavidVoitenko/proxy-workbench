"""Offline approval and provider isolation checks for the Gitea Actions CLI."""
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

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.support.workbench_support import add_candidate, store_profile, store_result


class PrivateActions(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(Path, 'home', return_value=home))
        data = home / 'data'
        data.mkdir(mode=0o700)
        conn = self.enterContext(proxytool.Workbench(data)).conn
        group = db.create_collection(conn, 'Private staging', kind='private')
        store_profile(conn, 'saved', dict(targets=[dict(url='https://owner.invalid/ping')]))
        proxy = 'http://192.0.2.2:8111'
        now = int(time.time())
        eid = add_candidate(conn, proxy, collection_id=group, origin='manual')
        row = dict(endpoint_id=eid, checked_at=now - 10, valid_until=now + 1800,
                   check_passed=True, min_target_reliability=1)
        store_result(conn, ('saved', proxy, row), collection_id=group)
        conn.commit()
        self.target = home / '.proxy-workbench-publish'
        allow = home / 'own.txt'
        allow.write_text(proxy)
        self.ca = home / 'ca.pem'
        self.ca.write_bytes(pem(issue('Local test CA')))
        for path in (allow, self.ca):
            path.chmod(0o600)
        self.args = ['gitea-workflow', '--data', str(data), '--archive', str(self.target),
                     '--allow', str(allow), '--collection', group, '--profile', 'saved',
                     '--profile-revision', '1', '--repository', 'owner/private', '--repository-id', '1',
                     '--until', str(now + 3600), '--ca', str(self.ca), '--port', '3080']

    def cli(self, args, expected=0):
        with redirect_stdout(io.StringIO()) as out:
            rc = __main__.main(['export-events', *args])
        self.assertEqual(rc, expected, out.getvalue())
        return json.loads(out.getvalue())

    def test_preview_pins_port_and_ca_and_rejects_private_keys(self):
        plan = self.cli(self.args)
        self.assertEqual(plan['ca_sha256'], hashlib.sha256(self.ca.read_bytes()).hexdigest())
        confirm = ['--confirm', plan['confirmation'], '--confirm-owned']
        self.cli(self.args[:-1] + ['65536'], 2)
        self.cli(self.args[:-1] + ['3081'] + confirm, 2)
        ca = issue('Changed CA')
        self.ca.write_bytes(pem(ca))
        self.cli(self.args + confirm, 2)
        self.ca.write_bytes(pem(ca) + private_key(ca))
        self.cli(self.args, 2)
        self.assertFalse(self.target.exists())

    def test_job_binds_provider_event_and_trust_before_connecting(self):
        plan = self.cli(self.args)
        prepared = self.cli(self.args + ['--confirm', plan['confirmation'], '--confirm-owned'])
        workflow = (self.target / 'workbench-private.yml').read_text()
        self.assertIn("cron: '7,22,37,52 * * * *'", workflow)
        self.assertIn("github.event.repository.id == '1'", workflow)
        self.assertIn("publish-gitea --approval " + prepared['approval'], workflow)
        self.assertNotIn('192.0.2.', workflow)
        self.assertNotIn(str(self.ca), workflow)
        approval = ['--approval', prepared['approval']]
        self.assertEqual(self.cli(['publish-github', *approval], 2)['reason'], 'invalid_approval')
        job = ['publish-gitea', *approval]
        origin = 'https://127.0.0.1:3080'
        with patch.dict(os.environ, GITEA_ACTIONS='true', GITHUB_ACTIONS='true', RUNNER_OS='linux',
                        GITHUB_SERVER_URL=origin, GITHUB_API_URL=origin + '/api/v1',
                        GITHUB_REF='refs/heads/main', GITHUB_EVENT_NAME='pull_request',
                        GITHUB_REPOSITORY='owner/private', PWB_PUBLISH_TOKEN=''):
            self.assertEqual(self.cli(job, 2)['reason'], 'unapproved_runner')
            os.environ['GITHUB_EVENT_NAME'] = 'schedule'
            self.assertEqual(self.cli(job, 2)['reason'], 'missing_workflow_token')
            self.ca.write_bytes(pem(issue('Unapproved CA')))
            self.assertEqual(self.cli(job, 2)['reason'], 'ca_changed')
