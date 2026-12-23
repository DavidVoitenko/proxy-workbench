"""Offline robots patterns for the fixed, stored-only MCP run."""
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.integrations.mcp import robots as mcp_robots
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_mcp_run136 as fixture
from tests.support.workbench_support import add_candidate


ORIGIN = 'https://service.invalid'
RULES = 'User-agent: *\nDisallow: /\nAllow: /releases/*/status.json$\nDisallow: /releases/internal/status.json$\n'


class LocalRules(unittest.TestCase):
    def test_patterns_are_case_sensitive_and_start_at_the_root(self):
        for pattern, matches, misses in (
            ('/health$', ['/health'], ['/health/', '/healthz', '/Health']),
            ('/a*b', ['/ab', '/a/x/b/extra'], ['/b', '/x/ab']),
            ('/a*b*c$', ['/abc', '/abcc', '/a/b/c'], ['/acb', '/ab/c/']),
            ('/ab*bc$', ['/abbc'], ['/abc']),
            ('/*.*$', ['/.', '/v1/a.json'], ['/json']),
            ('/assets/*', ['/assets/', '/assets/js/main.js'], ['/assets']),
            ('/*.json$', ['/index.json', '/a/b.json'], ['/indexXjson', '/index.json/']),
        ):
            with self.subTest(pattern=pattern):
                allow = mcp_robots._rules('User-agent: *\nDisallow: /\nAllow: ' + pattern)
                deny = mcp_robots._rules('User-agent: *\nDisallow: ' + pattern)
                for path in matches + misses:
                    self.assertEqual(mcp_robots._permitted(path, allow), path in matches, path)
                    self.assertEqual(mcp_robots._permitted(path, deny), path in misses, path)

    def test_no_ambiguous_exception_and_no_change_to_literal_ties(self):
        for allow, deny, expected in (
            ('/abc', '/abc', True), ('/abc$', '/abc', False), ('/ab*', '/ab*', False),
            ('/a*c', '/ab*', False), ('/abc', '/a*b*$', False), ('/a*b*$', '/abc', False),
            ('/abc$', '/a*', True), ('/a*', '/abc$', False),
        ):
            lines = ['Allow: ' + allow, 'Disallow: ' + deny]
            for ordered in (lines, lines[::-1]):
                with self.subTest(rules=ordered):
                    rules = mcp_robots._rules('User-agent: *\n' + '\n'.join(ordered))
                    self.assertEqual(mcp_robots._permitted('/abc', rules), expected)
        self.assertFalse(mcp_robots._permitted('/' + 'a' * 4096, [('/' + 'a*' * 500 + 'b$', True),
                                                                    ('/', False)]))

    def test_reject_damaged_rules_even_in_another_group(self):
        for bad in ('*', '/x$y', '/x$$', '/x$*', '/x**', '/x?', '/%2A', '/[x]', '/x #\0', '/x #\u2028'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                mcp_robots._rules(RULES + 'User-agent: Other\nDisallow: ' + bad)

    def test_patterns_are_never_valid_as_target_urls(self):
        rules = mcp_robots._rules(RULES)
        target = dict(method='HEAD', url=ORIGIN + '/releases/stable/status.json', headers={})
        mcp_robots._check_targets(dict(targets=[target]), ORIGIN, rules)
        for part in ('*', 'stable$', 'stable?q=1', '%73table', 'stable/../stable', 'internal'):
            other = dict(target, url=ORIGIN + '/releases/' + part + '/status.json')
            with self.subTest(part=part), self.assertRaises(ValueError):
                mcp_robots._check_targets(dict(targets=[target, other]), ORIGIN, rules)


class PatternRun(unittest.TestCase):
    start = fixture.ApprovedRun.start
    listener = fixture.ApprovedRun.listener
    monitor = fixture.ApprovedRun.monitor

    def test_policy_rechecked_for_submission_dispatch_and_frozen_queue(self):
        fixture.ApprovedRun.setUp(self)
        profile = fixture.SETTINGS['run_profile']
        conn = self.store._conn
        config = json.loads(conn.execute('SELECT config FROM profiles WHERE id=?', (profile,)).fetchone()[0])
        url = ORIGIN + '/releases/stable/status.json'
        config['targets'][0]['url'] = url
        conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(config), profile))
        add_candidate(conn, 'http://192.0.2.7:8080', collection_id=self.group)
        conn.commit()

        def save(text):
            policy = dict(collection_id=self.group, profile_id=profile, profile_revision=1,
                          origin=ORIGIN, robots_txt=text)
            (self.home / 'mcp-robots.json').write_text(json.dumps(policy), encoding='utf-8')

        blocked = 'User-agent: *\nDisallow: /releases/*/status.json$'
        runner = jobrunner.JobRunner(self.home)
        monitor = self.monitor(run_robots=True)
        for text in (blocked, RULES + 'Disallow: /bad$anchor'):
            save(text)
            self.assertEqual(monitor.start_run(), {'error': 'robots_refused'})
            self.assertFalse(self.store.jobs())

        save(RULES)
        self.assertEqual(monitor.start_run()['state'], 'queued')
        save(blocked)
        with patch.object(runner, '_prepare_run') as prepare:
            report, = runner.run_pending()
            prepare.assert_not_called()
        self.assertEqual(report['state'], 'failed')

        save(RULES)
        job = self.monitor(run_robots=True, run_id='pause').start_run()['job_id']
        prepare = runner._prepare_run

        def pause_after_handoff(*args):
            result = prepare(*args)
            self.store.pause(job)
            return result

        with patch.object(runner, '_prepare_run', pause_after_handoff):
            report, = runner.run_pending()
        self.assertEqual(report['state'], 'paused')
        self.assertTrue(self.store.checkpoint(job, 'collection')['state']['queue_ready'])
        save(blocked)
        self.store.resume(job)
        with patch.object(runner, '_prepare_run') as prepare:
            report, = runner.run_pending()
            prepare.assert_not_called()
        self.assertEqual(report['state'], 'failed')

        save(RULES)
        job = self.monitor(run_robots=True, run_id='approved').start_run()['job_id']
        calls = []

        def observe(request):
            calls.append(str(request.url))
            return httpx.Response(200, content=b'ok')

        with patch.object(proxytool, 'proxy_client', lambda *args: httpx.AsyncClient(
                transport=httpx.MockTransport(observe), trust_env=False)):
            report, = runner.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job, 'succeeded'))
        self.assertEqual(calls, [url])
