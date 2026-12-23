"""One fixed MCP run, several owner-supplied policies, no external traffic."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_mcp_run136 as fixture
from tests.support.workbench_support import add_candidate


MAIN = 'https://service.invalid'
ALT = 'https://service.invalid:8443'
STATUS = 'https://status.invalid'
SITES = {
    MAIN: 'User-agent: *\nDisallow: /\nAllow: /fixture-only$\nAllow: /extra$',
    ALT: 'User-agent: *\nDisallow: /\nAllow: /ready$',
    STATUS: 'User-agent: ProxyWorkbench\nAllow: /public/*/status$',
}


class ApprovedSites(unittest.TestCase):
    start = fixture.ApprovedRun.start
    listener = fixture.ApprovedRun.listener
    monitor = fixture.ApprovedRun.monitor

    def setUp(self):
        fixture.ApprovedRun.setUp(self)
        self.path = self.home / 'mcp-robots.json'
        self.profile = fixture.SETTINGS['run_profile']
        conn = self.store._conn
        self.config = json.loads(conn.execute('SELECT config FROM profiles WHERE id=?', (self.profile,)).fetchone()[0])
        target, = self.config['targets']
        self.config['targets'].extend([
            dict(target, url=ALT + '/ready'),
            dict(target, url=STATUS + '/public/v1/status'),
            dict(target, url=MAIN + '/extra'),
        ])
        add_candidate(conn, 'http://192.0.2.7:8080', collection_id=self.group)
        self.save_profile()
        self.save_policy()
        self.runner = jobrunner.JobRunner(self.home)

    def save_profile(self):
        conn = self.store._conn
        conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), self.profile))
        conn.commit()

    def save_policy(self, sites=SITES, **fields):
        policy = dict(collection_id=self.group, profile_id=self.profile, profile_revision=1, origins=sites)
        self.path.write_text(json.dumps(dict(policy, **fields)), encoding='utf-8')

    def test_require_exact_coverage_and_explicit_allow_per_target(self):
        monitor = self.monitor(run_robots=True, per_minute=150)

        def refused():
            self.assertEqual(monitor.start_run(), {'error': 'robots_refused'})
            self.assertFalse(self.store.jobs())

        for sites in (None, [], {}, {MAIN: SITES[MAIN], STATUS: SITES[STATUS]},
                      {**SITES, 'https://unused.invalid': SITES[MAIN]},
                      {MAIN + '/': SITES[MAIN], ALT: SITES[ALT], STATUS: SITES[STATUS]},
                      {**SITES, MAIN: 'User-agent: *\nAllow: /fixture-only$'},
                      {**SITES, ALT: SITES[MAIN]}, {**SITES, ALT: None},
                      {**SITES, ALT: 'User-agent: *\nDisallow: /unrelated'},
                      {**SITES, ALT: 'User-agent: *\nAllow: /\nUser-agent: ProxyWorkbench\nDisallow: /ready'},
                      {**SITES, STATUS: SITES[STATUS] + '\nCrawl-delay: 5'}):
            with self.subTest(sites=sites):
                self.save_policy(sites)
                refused()
        self.save_policy(origin=MAIN, robots_txt=SITES[MAIN])
        refused()
        self.save_policy()
        raw = self.path.read_text(encoding='utf-8')
        self.path.write_text(raw.replace('"origins": {', '"origins": {"' + ALT + '": "duplicate", '),
                             encoding='utf-8')
        refused()
        self.save_policy()
        for url in ('http://status.invalid', 'https://sub.status.invalid', 'https://status.invalid:8443',
                    'https://status.invalid@other.invalid', 'https://status.invalid.suffix.invalid',
                    'https://status.invalid:443'):
            with self.subTest(url=url):
                self.config['targets'][2]['url'] = url + '/public/v1/status'
                self.save_profile()
                refused()
        self.config['targets'][2].update(url=STATUS + '/public/v1/status', headers={'Host': 'other.invalid'})
        self.save_profile()
        refused()

    def test_dispatch_and_resume_require_the_original_approval(self):
        for reason in ('policy', 'profile', 'resume', 'stale'):
            with self.subTest(reason=reason):
                self.save_policy()
                self.config['targets'][2]['url'] = STATUS + '/public/v1/status'
                self.save_profile()
                job = self.monitor(run_robots=True, run_id=reason).start_run()['job_id']
                if reason == 'resume':
                    self.pause_at_handoff(job)
                if reason == 'stale':
                    os.utime(self.path, (1, 1))
                elif reason == 'profile':
                    self.config['targets'][2]['url'] = STATUS + '/public/v2/status'
                    self.save_profile()
                else:
                    # Still permits all four paths. A different approval needs a new job.
                    self.save_policy({**SITES, ALT: 'User-agent: *\nAllow: /'})
                if reason == 'resume':
                    self.store.resume(job)
                with patch.object(self.runner, '_prepare_run') as prepare:
                    report, = self.runner.run_pending()
                    prepare.assert_not_called()
                self.assertEqual((report['job_id'], report['state']), (job, 'failed'))

    def pause_at_handoff(self, job):
        prepare = self.runner._prepare_run

        def pause(*args):
            result = prepare(*args)
            self.store.pause(job)
            return result

        with patch.object(self.runner, '_prepare_run', pause):
            report, = self.runner.run_pending()
        self.assertEqual(report['state'], 'paused')
        self.assertTrue(self.store.checkpoint(job, 'collection')['state']['queue_ready'])

    def test_one_run_reuses_the_frozen_queue_and_keeps_origins_private(self):
        monitor = self.monitor(run_robots=True)
        queued = monitor.start_run()
        job, = self.store.jobs()
        digest = hashlib.sha256(self.path.read_bytes()).hexdigest()
        self.assertEqual(job.scope.filters['robots_digest'], digest)
        self.assertEqual(queued['job_id'], job.id)
        self.pause_at_handoff(job.id)
        replay = self.monitor(api_port=self.listener().server_port, run_robots=True).start_run()
        self.assertEqual((replay['job_id'], replay['state']), (job.id, 'paused'))
        self.store.resume(job.id)
        calls = []

        def observe(request):
            calls.append(str(request.url))
            return httpx.Response(200, content=b'ok')

        with patch.object(proxytool, 'proxy_client', lambda *args: httpx.AsyncClient(
                transport=httpx.MockTransport(observe), trust_env=False)):
            report, = self.runner.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job.id, 'succeeded'))
        self.assertCountEqual(calls, [target['url'] for target in self.config['targets']])
        for marker in ('service.invalid', 'status.invalid', 'fixture-only', '/ready', '/public/', 'User-agent',
                       digest, self.group, self.profile, self.identity.key_id):
            self.assertNotIn(marker, json.dumps([queued, replay, monitor.job(job.id)]))

    def test_without_flag_policy_is_ignored(self):
        self.save_policy({})
        self.assertEqual(self.monitor().start_run()['state'], 'queued')
        job, = self.store.jobs()
        self.assertNotIn('require_robots', job.scope.filters)
        self.assertNotIn('robots_digest', job.scope.filters)
