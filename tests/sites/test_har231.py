"""The opt-in fixture monitor uses a real Desktop, group, signed GET and loopback TLS origin."""
import hashlib
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch_har as har, web_bot_auth
from tests.sites import test_har178 as presets, test_har225 as diagnostics, test_harprivacy208 as changed
from tests.sites import test_history201 as fixture, test_monitor230 as monitor, test_web_bot_https as wire


SETTING = 'PROXY_WORKBENCH_FETCH_HAR_MONITOR_FIXTURE'


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class FixtureMonitor(unittest.TestCase):
    cli = diagnostics.Diagnostics.offline
    check_private = diagnostics.Diagnostics.check_private
    configure = fixture.TestVerifiedHistory.configure
    post = fixture.TestVerifiedHistory.post

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {SETTING: '1', monitor.SETTING: '1'}))
        fixture.TestVerifiedHistory.setUp(self)
        self.local = self.args[:5]
        self.append = dict(preset='health', record_har=True, har_monitor='append', fixture_sha256=fixture.DIGEST)
        self.control = dict(group=self.body['group'], record_har=True, har_monitor='export',
                            fixture_sha256=fixture.DIGEST)
        self.record = [*self.args, '--monitor', *fixture.FLAGS]

    def export(self, path, code=0, pin=fixture.DIGEST):
        return self.cli(code, *self.local, '--export-monitor', '--fixture-sha256', pin, '--output', path)

    def test_export_repeat_and_compare_offline_across_approved_pin_change(self):
        self.server.answers *= 3
        single = self.home / 'single.har'
        self.assertEqual(self.cli(0, *self.record, '--output', single)['monitor_entries'], 1)
        self.assertEqual(self.cli(0, *self.record)['monitor_entries'], 2)
        self.assertEqual(self.export(self.before), {'monitor_entries': 2})
        rows = self.check_private(self.before)['log']['entries']
        self.assertEqual(len(rows), 2)
        first, = self.check_private(single)['log']['entries']
        for row in rows:
            self.assertEqual(row['request']['url'], har.PLACEHOLDER)
            self.assertEqual(row['response']['content']['text'], fixture.BODY.decode())
            self.assertEqual(row['request']['headers'], first['request']['headers'])
            self.assertEqual(row['response']['headers'], first['response']['headers'])
        repeated = self.home / 'repeat.har'
        report = self.cli(0, *self.args, *fixture.FLAGS, '--repeat-fixture', self.before,
                          '--entry', 2, '--output', repeated)
        self.assertEqual((report['repeat_entry'], report['fixture_entries'], report['changes']), (2, 3, []))
        self.assertEqual(self.check_private(repeated)['log']['entries'][:2], rows)
        self.assertEqual(self.cli(0, *self.local, '--clear-monitor', *fixture.FLAGS), dict(cleared=2))
        self.export(self.after, 2)
        self.configure(changed.PIN)
        self.server.answers = [(200, changed.SECOND, [fixture.CONSENT])]
        self.cli(0, *self.args, '--monitor', '--fixture-sha256', changed.PIN)
        self.desktop.app.groups().action(dict(action='stop', id=self.body['group']))
        with patch('proxy_workbench.sites.web_bot_keys.load', side_effect=AssertionError):
            self.export(self.after, pin=changed.PIN)
        args = ['owner-har', '--fixture-before', self.before, fixture.DIGEST, '--fixture-after']
        with patch.dict(os.environ, {}, clear=True), patch('proxy_workbench.sites.owner_fetch_cli._post',
                                                          side_effect=AssertionError):
            comparison = self.cli(1, *args, self.after, changed.PIN)
            self.assertEqual(comparison['kind'], 'owner_fixture_log_compare')
            self.assertEqual([c['field'] for c in comparison['changes']], ['cache', 'database', 'queue'])
            self.assertEqual((comparison['before']['samples'], comparison['after']['samples']), (2, 1))
            self.assertEqual(comparison['before']['p95_ms'], max(r['time'] for r in rows))
            self.cli(2, *args, self.after, fixture.DIGEST)
            self.cli(2, *args, single, fixture.DIGEST)
            self.cli(2, *args, repeated, fixture.DIGEST)
            self.after.chmod(0o644)
            self.cli(2, *args, self.after, changed.PIN)
        self.assertEqual((len(self.server.requests), len(self.server.tunnels)), (4, 4))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for _, fields in self.server.requests:
            self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))
            for secret in (fixture.DIGEST, changed.PIN, 'probe-a', self.capability,
                           *(value for k, value in fields.items() if k.lower() in wire.SIGNATURE_HEADERS)):
                self.assertNotIn(secret, self.before.read_text() + self.after.read_text() + repr(comparison))

    def test_missing_permissions_mixed_options_and_bad_scope_never_contact_service(self):
        for name in (SETTING, monitor.SETTING, 'PROXY_WORKBENCH_FETCH_HAR'):
            with patch.dict(os.environ, {name: '0'}):
                self.configure(fixture.DIGEST)
            self.assertEqual(self.post(**self.append).status_code, 403)
            self.export(self.before, 2)
        self.configure('')
        self.assertEqual(self.post(**self.append).status_code, 403)
        self.configure(fixture.DIGEST)
        for change in (dict(har_diagnostics=True), dict(record_har=False), dict(fixture_log=[]),
                       dict(repeat_entry=1), dict(include_exit_ip=True), dict(retries=1),
                       dict(save_session=True), dict(text_sha256=fixture.DIGEST), dict(fixture_sha256=None)):
            self.assertEqual(self.post(**dict(self.append, **change)).status_code, 400)
        for change in (dict(url=self.target + '/other'), dict(group='0' * 16), dict(preset='page'),
                       dict(fixture_sha256=changed.PIN)):
            self.assertEqual(self.post(**dict(self.append, **change)).status_code, 403)
        for change, status in ((dict(group='0' * 16), 403), (dict(fixture_sha256=changed.PIN), 403),
                               (dict(fixture_sha256=None), 400), (dict(preset='health'), 400)):
            reply = self.desktop.client.post('/api/fetch', json=dict(self.control, **change))
            self.assertEqual(reply.status_code, status)
        with patch('proxy_workbench.sites.owner_fetch_cli._post', side_effect=AssertionError):
            for flag in ('--fixture-log', '--diagnostics', '--timeline', '--export-monitor', '--clear-monitor'):
                self.cli(2, *self.record, flag)
            self.cli(2, *self.args[:-1], '--monitor', *fixture.FLAGS)
            self.cli(2, *self.local, '--clear-monitor', '--fixture-sha256', 'malformed')
            self.before.write_text('keep')
            self.after.symlink_to(self.before)
            self.export(self.before, 2)
            self.export(self.after, 2)
        self.assertFalse(self.server.tunnels)

    def test_no_implicit_retention_or_cross_journal_export(self):
        self.server.answers *= 4
        self.cli(0, *self.args, *fixture.FLAGS, '--output', self.home / 'one.har')
        self.cli(0, *self.args, '--monitor')
        self.export(self.before, 2)
        self.assertEqual(self.post(**self.append).json()['monitor_entries'], 1)
        self.cli(0, *self.local, '--export-monitor', '--output', self.after)
        diagnostic, = self.check_private(self.after)['log']['entries']
        self.assertNotIn('text', diagnostic['response']['content'])
        self.assertFalse(diagnostic['response']['headers'])
        self.assertEqual(self.cli(0, *self.local, '--clear-monitor'), dict(cleared=1))
        self.export(self.before)
        self.configure(fixture.DIGEST)
        self.export(self.home / 'missing.har', 2)
        self.cli(0, *self.record)
        second = self.home / 'second.har'
        self.export(second)
        comparison = self.cli(0, 'owner-har', '--fixture-before', self.before, fixture.DIGEST,
                              '--fixture-after', second, fixture.DIGEST)
        self.assertFalse(comparison['changes'] or comparison['review_required'] or comparison['bytes_changed'])
        self.assertEqual(len(self.server.requests), 4)

    def test_service_consent_header_allowlist_pin_and_pause_reject_bad_rows(self):
        self.server.answers += [(200, fixture.BODY, []), (200, fixture.BODY, [fixture.CONSENT] * 2),
                                (200, fixture.BODY, [fixture.CONSENT, ('Set-Cookie', 'secret-marker')]),
                                (200, fixture.BODY, [fixture.CONSENT, ('X-Other', 'secret-marker')]),
                                (200, changed.SECOND, [fixture.CONSENT]),
                                (429, fixture.BODY, [('Retry-After', '120')])]
        self.cli(0, *self.record)
        for _ in range(6):
            reply = self.post(**self.append)
            self.assertEqual(reply.status_code, 502)
            self.assertNotIn('secret-marker', reply.text)
        self.assertIn('retry-after', reply.headers)
        self.assertEqual(self.post(**self.append).status_code, 429)
        self.assertEqual(self.export(self.before), dict(monitor_entries=1))
        self.assertEqual(self.cli(0, *self.local, '--clear-monitor', *fixture.FLAGS), dict(cleared=1))
        self.assertEqual(self.post(**self.append).status_code, 429)
        self.assertEqual(len(self.server.requests), 7)

    def test_even_matching_digest_cannot_authorize_non_fixture(self):
        data = b'{"ok":true,"password":"secret-marker"}'
        digest = hashlib.sha256(data).hexdigest()
        self.configure(digest)
        self.server.answers = [(200, data, [fixture.CONSENT])]
        self.assertEqual(self.post(**dict(self.append, fixture_sha256=digest)).status_code, 502)
        self.export(self.before, 2, digest)
        self.assertFalse(self.before.exists())

    def test_full_snapshot_checked_and_replay_seal_checked_before_get(self):
        with patch.dict(os.environ, {presets.SETTING: json.dumps(dict(health=presets.HEALTH, other=presets.HEALTH))}):
            self.configure(fixture.DIGEST)
        self.server.answers *= 2
        self.cli(0, *self.record)
        self.assertEqual(self.post(**dict(self.append, preset='other')).status_code, 403)
        self.cli(0, *self.record)
        with patch.object(har, 'MAX_FIXTURE_ENTRIES', 2):
            self.assertEqual(self.post(**self.append).status_code, 403)
            self.assertEqual(self.export(self.before), dict(monitor_entries=2))
        for change in (lambda row: row['response']['content'].update(text=changed.SECOND.decode()),
                       lambda row: row['response']['headers'].append(dict(name='Cookie', value='secret-marker')),
                       lambda row: row['request']['headers'][1].update(value='uk'),
                       lambda row: row.update({har.SCOPE_FIELD: '0' * 64}),
                       lambda row: row.update(extra='secret-marker')):
            doc = self.check_private(self.before)
            change(doc['log']['entries'][1])
            raw = json.dumps(doc).encode()
            with patch('proxy_workbench.sites.owner_fetch_cli._post', return_value=(raw, 0)):
                self.export(self.after, 2)
            self.assertFalse(self.after.exists())
        doc = self.check_private(self.before)
        doc['log']['entries'][1]['time'] += 1
        self.before.write_text(json.dumps(doc))
        self.cli(2, *self.args, *fixture.FLAGS, '--repeat-fixture', self.before, '--entry', 1, '--output', self.after)
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (2, 2))
        self.assertFalse(self.after.exists())
