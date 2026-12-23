"""One explicitly selected GET, with a fresh signature on a loopback-only Desktop and TLS origin."""
import copy
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites.regions import har_report_compare
from proxy_workbench.sites import owner_fetch, owner_fetch_cli, owner_fetch_har, web_bot_auth
from tests.sites import test_har178 as presets, test_owner_har183 as client, test_web_bot_https as wire


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class RepeatOwnerGET(unittest.TestCase):
    setUp = client.OwnerHarClient.setUp
    cli = client.OwnerHarClient.cli
    post = presets.SignedComparison.post

    def test_one_fresh_signature_and_comparison(self):
        self.server.answers.append((201, b'new'))
        self.cli(0, self.before)
        original = self.before.read_bytes()
        scope = json.loads(original)['log'][owner_fetch_har.SCOPE_FIELD]
        service = self.desktop.app.owner_fetch
        with patch.object(service, 'submit_http', wraps=service.submit_http) as submit:
            report, err = self.cli(1, self.after, '--repeat', str(self.before))
        self.assertEqual(err, '')
        submit.assert_called_once()
        self.assertEqual(submit.call_args.args[0], dict(self.body, record_har=True, preset='health',
                                                       repeat_scope=scope))
        self.assertEqual(self.before.read_bytes(), original)
        self.assertEqual(self.after.stat().st_mode & 0o777, 0o600)
        self.assertEqual(report, har_report_compare.compare(self.before, self.after, ['owner.invalid']))
        change, = report['changes']
        self.assertEqual((change['before']['status'], change['after']['status']), (200, 201))
        self.assertEqual(change['after']['received_bytes'], 3)
        self.assertNotIn(scope, json.dumps(report))
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (2, 2))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        signatures = set()
        for path, fields in self.server.requests:
            self.assertEqual(path, '/ready')
            self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
            headers = httpx.Headers(fields)
            self.assertEqual(headers['X-Workbench-Marker'], 'probe-a')
            signatures.add(headers['signature'])
            for field in ('cookie', 'authorization', 'proxy-authorization', 'x-workbench-fetch-token'):
                self.assertNotIn(field, headers)
        self.assertEqual(len(signatures), 2)
        for text in (*signatures, self.target, self.capability, 'secret-cookie', 'private-body-171', 'probe-a'):
            self.assertNotIn(text, self.after.read_text() + json.dumps(report))

    def test_choose_one_from_timeline_and_check_all_rows(self):
        self.server.answers.extend([(302, b''), (200, b'first'), (201, b'second')])
        middle = self.home / 'middle.har'
        series = self.home / 'series.har'
        self.cli(0, self.before, '--timeline')
        self.cli(1, middle, '--timeline', '--before', str(self.before))
        self.cli(1, series, '--timeline', '--before', str(middle))
        original = series.read_bytes()
        source = ['--repeat', str(series)]
        with patch.object(owner_fetch_cli, '_post') as post:
            self.cli(2, self.after, *source)
            self.cli(2, self.after, *source, '--entry', '1', '--entry', '2')
            for entry in ('0', '-1', '4', 'all'):
                self.cli(2, self.after, *source, '--entry', entry)
            bad = json.loads(original)
            bad['log']['entries'][0]['response']['cookies'] = [{'name': 'secret-marker'}]
            series.write_text(json.dumps(bad))
            self.cli(2, self.after, *source, '--entry', '2')
            post.assert_not_called()
        series.write_bytes(original)
        report, _ = self.cli(1, self.after, *source, '--entry', '2')
        self.assertEqual(report['repeat_entry'], 2)
        self.assertEqual(report['changes'][0]['before']['status'], 302)
        self.assertEqual(report['changes'][0]['after']['status'], 201)
        self.assertEqual(report['before']['entries'], 1)
        self.assertEqual(series.read_bytes(), original)
        entry, = json.loads(self.after.read_text())['log']['entries']
        self.assertEqual(entry['startedDateTime'], owner_fetch_har.PLACEHOLDER_DATE)
        self.assertEqual(len(self.server.requests), 4)

    def test_no_contact_for_invalid_source_or_missing_consent(self):
        self.cli(0, self.before)
        doc = json.loads(self.before.read_text())
        source = ['--repeat', str(self.before)]
        with patch.object(owner_fetch_cli, '_post') as post:
            self.cli(2, self.after, *source, args=self.args[:-1])
            self.cli(2, self.after, *source, *source)
            self.cli(2, self.after, *source, '--before', str(self.before))
            self.cli(2, self.after, *source, '--timeline')
            self.cli(2, self.after, *source, '--entry', '1')
            self.cli(2, self.after, '--entry', '1')
            self.cli(2, self.before, *source)
            self.before.chmod(0o644)
            self.cli(2, self.after, *source)
            self.before.chmod(0o600)
            for edit in (dict(method='POST'), dict(url=self.target), dict(bodySize=1),
                         dict(headers=[{'name': 'Authorization', 'value': 'secret-marker'}]),
                         dict(cookies=[{'name': 'secret-marker'}]), dict(queryString=[{}])):
                bad = copy.deepcopy(doc)
                bad['log']['entries'][0]['request'].update(edit)
                self.before.write_text(json.dumps(bad))
                self.cli(2, self.after, *source)
            del doc['log'][owner_fetch_har.SCOPE_FIELD]
            self.before.write_text(json.dumps(doc))
            self.cli(2, self.after, *source)
            post.assert_not_called()
        self.assertFalse(self.after.exists())

    def test_desktop_checks_scope_and_permission_before_connect(self):
        self.cli(0, self.before)
        source = ['--repeat', str(self.before)]
        wrong_preset = ['page' if a == 'health' else a for a in self.args]
        self.assertIn('403', self.cli(2, self.after, *source, args=wrong_preset))
        for settings in ({presets.SETTING: json.dumps(dict(health=dict(presets.HEALTH, language='fr')))},
                         {'PROXY_WORKBENCH_FETCH_URL': self.target + '/other'},
                         {'PROXY_WORKBENCH_FETCH_HAR': '0'}):
            with patch.dict(os.environ, settings):
                self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
                self.assertIn('403', self.cli(2, self.after, *source))
        self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(self.home / 'desktop')
        self.assertEqual(self.post(repeat_scope='0' * 64).status_code, 400)
        for value in (None, {}, True, 'X' * 64, 'f' * 63):
            self.assertEqual(self.post(record_har=True, repeat_scope=value).status_code, 400)
        doc = json.loads(self.before.read_text())
        doc['log'][owner_fetch_har.SCOPE_FIELD] = '0' * 64
        self.before.write_text(json.dumps(doc))
        self.assertIn('403', self.cli(2, self.after, *source))
        self.assertFalse(self.after.exists())
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (1, 1))

    def test_repeat_honors_service_pause(self):
        self.server.answers = [(429, b'')]
        self.cli(1, self.before)
        err = self.cli(2, self.after, '--repeat', str(self.before))
        self.assertIn('429', err)
        self.assertIn('Retry-After:', err)
        self.assertEqual(len(self.server.requests), 1)
        self.assertFalse(self.after.exists())
