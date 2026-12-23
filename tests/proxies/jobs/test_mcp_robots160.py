"""Approved MCP run against a local API and a synthetic HTTPS service."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import branding
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.integrations.mcp import status as mcp_status
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_mcp_run136 as fixture
from tests.support.workbench_support import add_candidate


class RobotsRun(unittest.TestCase):
    start = fixture.ApprovedRun.start
    listener = fixture.ApprovedRun.listener

    def test_operator_policy_at_submission_and_dispatch(self):
        fixture.ApprovedRun.setUp(self)
        with self.assertRaises(ValueError):
            mcp_status.Monitor(run_robots=True)
        settings = fixture.SETTINGS
        profile = settings['run_profile']
        client = fixture.ApprovedRun.monitor(self, run_robots=True, per_minute=100)
        path = self.home / 'mcp-robots.json'
        policy = dict(collection_id=self.group, profile_id=profile, profile_revision=1,
                      origin='https://service.invalid', robots_txt='User-agent: *\nAllow: /')
        conn = self.store._conn
        config = json.loads(conn.execute('SELECT config FROM profiles WHERE id=?', (profile,)).fetchone()[0])
        target, = config['targets']
        add_candidate(conn, 'http://192.0.2.7:8080', collection_id=self.group)
        conn.commit()

        def save(**fields):
            path.write_text(json.dumps(dict(policy, **fields)), encoding='utf-8')

        def update(**fields):
            conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(dict(config, **fields)), profile))
            conn.commit()

        def refused():
            self.assertEqual(client.start_run(), {'error': 'robots_refused'})
            self.assertFalse(self.store.jobs())

        refused()  # No file.
        save()
        os.utime(path, (1, 1))
        refused()
        for change in (dict(profile_revision=2), dict(profile_id='other'), dict(collection_id='other'),
                       dict(origin='https://other.invalid'), dict(robots_txt='User-agent: *\nCrawl-delay: 5'),
                       dict(robots_txt='User-agent: *\nDisallow: /fi*'),
                       dict(robots_txt='User-agent: Other\nAllow: /'),
                       dict(robots_txt='User-agent: *\nAllow: /\nUser-agent: ProxyWorkbench\nDisallow: /fixture')):
            with self.subTest(change=change):
                save(**change)
                refused()
        save()
        for change in (dict(targets=[target, dict(target, url='https://other.invalid/')]),
                       dict(targets=[dict(target, headers={'user-agent': 'Other'})]),
                       dict(targets=[dict(target, url='https://service.invalid/%66ixture-only')]),
                       dict(speedtest={'url': 'https://other.invalid/'})):
            with self.subTest(fields=change.keys()):
                update(**change)
                refused()
        update()
        queued = client.start_run()
        self.assertEqual(queued['state'], 'queued')
        job, = self.store.jobs()
        self.assertTrue(job.scope.filters['require_robots'])
        self.assertEqual(job.scope.profile_digest, jobrunner._sample_profile_digest(config))
        save(robots_txt='User-agent: *\nDisallow: /')
        runner = jobrunner.JobRunner(self.home)
        with patch.object(runner, '_prepare_run', side_effect=AssertionError) as prepare:
            report, = runner.run_pending()
            prepare.assert_not_called()
        self.assertEqual(report['state'], 'failed')

        save(robots_txt='User-agent: *\nDisallow: /\nUser-agent: ProxyWorkbench\nDisallow: /fi\n'
                        'User-agent: proxyworkbench\nAllow: /fixture-only # approved')
        approved = fixture.ApprovedRun.monitor(self, run_robots=True, run_id='new').start_run()
        requests = []

        def observe(request):
            requests.append((str(request.url), request.headers['user-agent']))
            return httpx.Response(200, content=b'ok')

        with patch.object(proxytool, 'proxy_client', lambda *args: httpx.AsyncClient(
                transport=httpx.MockTransport(observe), trust_env=False)):
            result, = runner.run_pending()
        self.assertEqual((result['job_id'], result['state']), (approved['job_id'], 'succeeded'))
        self.assertEqual(requests, [(target['url'], f'{branding.PRODUCT_ID}/{branding.PRODUCT_VERSION}')])
        for marker in ('service.invalid', 'fixture-only', 'ProxyWorkbench', self.group, profile, self.identity.key_id):
            self.assertNotIn(marker, json.dumps([queued, approved, client.job(job.id)]))
