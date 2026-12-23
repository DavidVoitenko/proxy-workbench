"""Two explicit CLI invocations through different live groups to a loopback-only TLS origin."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites.regions import har_report_compare
from proxy_workbench.sites import owner_fetch, owner_fetch_cli, owner_fetch_har, web_bot_auth
from tests.sites import test_owner_har183 as client, test_web_bot_https as wire
from tests.gateway.test_group_ports import free_port
from tests.sites import test_owner_fetch_integrated as integrated


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class CompareGroups(unittest.TestCase):
    cli = client.OwnerHarClient.cli
    post = integrated.LiveGroupFetch.post

    def setUp(self):
        client.OwnerHarClient.setUp(self)
        self.manager = self.desktop.app.groups()
        self.port = free_port()
        self.manager.action(dict(action='stop', id=self.body['group']))
        groups = self.manager.action(dict(action='save', name='Second', country='DE', port=self.port))['groups']
        self.other, = (g['id'] for g in groups if g['port'] == self.port)
        self.manager.action(dict(action='start', id=self.other))
        self.manager.action(dict(action='start', id=self.body['group']))
        self.primary = self.manager.fetch_binding(self.body['group'])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_FETCH_COMPARE_GROUP=self.other))
        self.service = self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
        self.pair = ['--compare-group', self.other]
        self.repeat = [*self.pair, '--repeat', str(self.before)]

    def test_signed_comparison_through_two_pinned_listeners(self):
        self.server.answers.append((201, b'other-secret'))
        with patch.object(owner_fetch, 'fetch', wraps=owner_fetch.fetch) as send:
            first, err = self.cli(0, self.before, *self.pair)
            self.assertTrue(first['comparison_ready'])
            self.assertEqual(err, '')
            self.assertEqual(len(self.server.requests), 1)
            original = self.before.read_bytes()
            report, err = self.cli(1, self.after, *self.repeat)
            self.assertEqual([call.kwargs['port'] for call in send.call_args_list], [self.primary.port, self.port])
        self.assertEqual(err, '')
        self.assertEqual(self.before.read_bytes(), original)
        pair = report.pop('group_comparison')
        self.assertEqual(report, har_report_compare.compare(self.before, self.after, ['owner.invalid']))
        left, right = pair['primary'], pair['comparison']
        self.assertEqual((left['status'], right['status'], right['received_bytes']), (200, 201, 12))
        self.assertEqual(pair['delta_ms'], round(right['time_ms'] - left['time_ms'], 3))
        self.assertEqual(pair['wait_delta_ms'], round(right['wait_ms'] - left['wait_ms'], 3))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        signatures = set()
        for path, fields in self.server.requests:
            self.assertEqual(path, '/ready')
            self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
            headers = httpx.Headers(fields)
            self.assertEqual(headers['X-Workbench-Marker'], 'probe-a')
            signatures.add(headers['signature'])
        self.assertEqual(len(signatures), 2)
        for path in (self.before, self.after):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            for secret in (self.other, self.body['group'], self.capability, self.target, 'secret-cookie',
                           'other-secret', 'private-body-171', 'probe-a', *signatures):
                self.assertNotIn(secret, path.read_text() + repr(pair))
        self.assertIn('403', self.cli(2, self.home / 'third.har', *self.repeat))
        self.assertEqual(len(self.server.requests), 2)

    def test_exact_page_and_unmodified_first_sample_required(self):
        self.cli(0, self.before, *self.pair)
        original = self.before.read_bytes()
        doc = json.loads(original)
        row = doc['log']['entries'][0]
        row['time'] += 1
        self.before.write_text(json.dumps(doc))
        self.assertIn('403', self.cli(2, self.after, *self.repeat))
        row['request']['headers'] = [{'name': 'Cookie', 'value': 'secret-marker'}]
        self.before.write_text(json.dumps(doc))
        with patch.object(owner_fetch_cli, '_post') as post:
            self.cli(2, self.after, *self.repeat)
            post.assert_not_called()
        self.before.write_bytes(original)
        other_page = self.target + '/other'
        with patch.object(self.service, '_url', other_page), patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=other_page):
            self.assertIn('403', self.cli(2, self.after, *self.repeat))
        self.assertIn('403', self.cli(2, self.after, *self.repeat,
                                      args=['page' if a == 'health' else a for a in self.args]))
        self.assertIn('403', self.cli(2, self.after, '--repeat', str(self.before)))
        self.manager.action(dict(action='stop', id=self.other))
        self.assertIn('409', self.cli(2, self.after, *self.repeat))
        self.manager.action(dict(action='start', id=self.other))
        self.assertIn('403', self.cli(2, self.after, *self.repeat))
        self.assertFalse(self.after.exists())
        self.assertEqual(len(self.server.tunnels), 1)

    def test_off_by_default_no_general_access_no_ambiguous_input(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_COMPARE_GROUP=''):
            self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
            self.assertIn('403', self.cli(2, self.before, *self.pair))
        self.desktop.app.owner_fetch = self.service
        self.assertEqual(self.post(group=self.other).status_code, 403)
        options = dict(preset='health', record_har=True, compare_group=self.other)
        for change in (dict(retries=1), dict(record_har=False), dict(include_exit_ip=True),
                       dict(repeat_scope='0' * 64), dict(repeat_digest='0' * 64), dict(compare_group=None)):
            self.assertEqual(self.post(**{**options, **change}).status_code, 400)
        for flags in (['--timeline'], ['--before', str(self.before)], self.pair):
            self.cli(2, self.after, *self.pair, *flags)
        self.cli(2, self.after, '--compare-group', self.body['group'])
        self.assertFalse(self.server.tunnels)

    def test_refused_or_incomplete_first_never_enables_second(self):
        self.server.answers = [(403, b''), (200, b'truncated'), (429, b'')]
        for index in range(3):
            path = self.home / f'first-{index}.har'
            report, err = self.cli(1, path, *self.pair)
            self.assertFalse(report['comparison_ready'])
            with patch.object(owner_fetch_cli, '_post') as post:
                self.cli(2, self.after, *self.pair, '--repeat', str(path))
                post.assert_not_called()
            doc = json.loads(path.read_text())
            result = self.post(preset='health', record_har=True, compare_group=self.other,
                               repeat_scope=doc['log'][owner_fetch_har.SCOPE_FIELD],
                               repeat_digest=owner_fetch_har.recording_digest(doc))
            self.assertEqual(result.status_code, 429 if index == 2 else 403)
        self.assertIn('Retry-After:', err)
        self.assertEqual(len(self.server.requests), 3)

    def test_second_limit_blocks_both_groups(self):
        self.server.answers.append((429, b''))
        self.cli(0, self.before, *self.pair)
        report, err = self.cli(1, self.after, *self.repeat)
        self.assertEqual(report['group_comparison']['comparison']['status'], 429)
        self.assertIn('Retry-After:', err)
        for flags in ([], self.pair, self.repeat):
            self.assertIn('429', self.cli(2, self.home / 'third.har', *flags))
        self.assertEqual(len(self.server.requests), 2)
