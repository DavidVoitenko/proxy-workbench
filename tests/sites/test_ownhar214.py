"""One private HAR across explicitly authorized fixture GETs on a live loopback group."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch_har as har, web_bot_auth
from tests.sites import test_har178 as presets, test_harprivacy208 as changed, test_history201 as fixture
from tests.sites import test_web_bot_https as wire


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class TestFixtureLog(unittest.TestCase):
    cli = fixture.TestVerifiedHistory.cli
    configure = fixture.TestVerifiedHistory.configure
    post = fixture.TestVerifiedHistory.post

    def setUp(self):
        fixture.TestVerifiedHistory.setUp(self)
        self.presets = dict(health=presets.HEALTH, localized=dict(language='uk', accept='application/json'))
        self.enterContext(patch.dict(os.environ, {presets.SETTING: json.dumps(self.presets)}))
        self.configure(fixture.DIGEST)
        self.uk = ['localized' if arg == 'health' else arg for arg in self.args]
        self.start = [*fixture.FLAGS, '--fixture-log']
        self.extend = [*fixture.FLAGS, '--append-fixture', str(self.before)]
        self.repeat = ['--repeat-fixture', str(self.after), '--entry', '1']
        self.third = self.home / 'repeated.har'

    def first_two(self):
        self.server.answers *= 2
        report, _ = self.cli(0, self.before, *self.start)
        self.assertEqual(report['fixture_entries'], 1)
        report, _ = self.cli(0, self.after, *self.extend, args=self.uk)
        self.assertEqual(report['fixture_entries'], 2)

    def test_select_one_preset_repeat_with_a_new_pin_and_compare(self):
        self.first_two()
        snapshot = self.after.read_bytes()
        self.assertIn('403', self.cli(2, self.third, *fixture.FLAGS, *self.repeat, args=self.uk))
        self.assertFalse(self.third.exists())
        self.assertEqual(len(self.server.tunnels), 2)
        self.configure(changed.PIN)
        self.server.answers = [(200, changed.SECOND, [fixture.CONSENT])]
        report, err = self.cli(1, self.third, '--fixture-sha256', changed.PIN, *self.repeat)
        self.assertEqual((report['repeat_entry'], report['fixture_entries'], err), (1, 3, ''))
        self.assertEqual([row['field'] for row in report['changes']], ['cache', 'database', 'queue'])
        self.assertEqual(self.after.read_bytes(), snapshot)
        self.assertEqual(self.third.stat().st_mode & 0o777, 0o600)
        raw = self.third.read_text()
        rows = json.loads(raw)['log']['entries']
        self.assertEqual(rows[:2], json.loads(snapshot)['log']['entries'])
        self.assertEqual([r['response']['content']['text'].encode() for r in rows],
                         [fixture.BODY, fixture.BODY, changed.SECOND])
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (3, 3))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for (path, headers), lang, row in zip(self.server.requests, ('en', 'uk', 'en'), rows, strict=True):
            self.assertEqual(path, '/ready')
            self.assertTrue(verifier.verify('GET', self.target, list(headers.items())))
            self.assertEqual(headers['Accept-Language'], lang)
            self.assertEqual(row['request']['headers'][1]['value'], lang)
            self.assertEqual(row['request']['url'], har.PLACEHOLDER)
            for secret in (self.target, self.capability, self.body['group'], 'probe-a', 'localized',
                           'private-reason', changed.PIN, fixture.DIGEST,
                           *(v for k, v in headers.items() if k.lower() in wire.SIGNATURE_HEADERS)):
                self.assertNotIn(secret, raw + repr(report))

    def test_modified_history_or_service_cannot_reach_the_wire(self):
        self.first_two()
        original = self.after.read_bytes()
        for change in ('reorder', 'body', 'timing', 'scope', 'cookie', 'duplicate'):
            doc = json.loads(original)
            rows = doc['log']['entries']
            if change == 'reorder':
                rows.reverse()
            elif change == 'body':
                rows[1]['response']['content']['text'] = changed.SECOND.decode()
            elif change == 'timing':
                rows[1]['time'] += 1
            elif change == 'scope':
                rows[1][har.FIXTURE_SCOPE_FIELD] = rows[0][har.FIXTURE_SCOPE_FIELD]
            elif change == 'cookie':
                rows[1]['response']['cookies'].append(dict(name='secret-marker'))
            else:
                rows.append(rows[1])
            self.after.write_text(json.dumps(doc))
            self.cli(2, self.third, *fixture.FLAGS, *self.repeat)
        self.after.write_bytes(original)
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_URL=self.target + '/other'):
            self.configure(fixture.DIGEST)
            self.assertIn('403', self.cli(2, self.third, *self.extend))
        with patch.dict(os.environ, {presets.SETTING: json.dumps(
                dict(health=dict(presets.HEALTH, user_agent='ProxyWorkbench-Diagnostic/2.0')))}):
            self.configure(fixture.DIGEST)
            self.assertIn('403', self.cli(2, self.third, *fixture.FLAGS, *self.repeat))
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (2, 2))
        self.assertFalse(self.third.exists())

    def test_bad_arguments_private_files_and_explicit_confirmation(self):
        self.first_two()
        self.cli(2, self.third, *self.extend, args=self.args[:-1])
        self.cli(2, self.third, *self.repeat)
        self.cli(2, self.third, *fixture.FLAGS, *self.repeat[:-2])
        self.cli(2, self.third, *fixture.FLAGS, *self.repeat[:-1], '3')
        self.cli(2, self.third, *self.extend, '--entry', '1')
        self.cli(2, self.third, *self.extend, '--fixture-log')
        self.cli(2, self.third, *self.start, '--timeline')
        self.cli(2, self.after, *self.start)
        self.cli(2, self.third, '--repeat', str(self.after), '--entry', '1')
        self.after.chmod(0o644)
        self.cli(2, self.third, *fixture.FLAGS, *self.repeat)
        for opts in (dict(fixture_log=None), dict(fixture_log=[['0' * 64]]),
                     dict(fixture_log=[], repeat_entry=True), dict(repeat_entry=1),
                     dict(fixture_log=[['0' * 64] * 3] * har.MAX_FIXTURE_ENTRIES)):
            reply = self.post(record_har=True, preset='health', fixture_sha256=fixture.DIGEST, **opts)
            self.assertEqual(reply.status_code, 400)
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (2, 2))
        self.assertFalse(self.third.exists())

    def test_missing_site_consent_and_pause_stop_without_writing(self):
        self.first_two()
        self.server.answers = [(200, fixture.BODY, []), (429, b'blocked', [('Retry-After', '300')])]
        self.assertIn('502', self.cli(2, self.third, *self.extend))
        self.assertIn('Retry-After:', self.cli(2, self.third, *fixture.FLAGS, *self.repeat))
        self.assertIn('429', self.cli(2, self.third, *fixture.FLAGS, *self.repeat))
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (4, 4))
        self.assertFalse(self.third.exists())
