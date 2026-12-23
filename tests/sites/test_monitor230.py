"""Opt-in Desktop journal through owner-har and a real loopback-only signed HTTPS group."""
import json
import os
import ssl
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.sites import owner_fetch, owner_fetch_har as har, web_bot_auth
from tests.sites import test_har225 as diagnostics, test_owner_har183 as client, test_web_bot_https as wire


SETTING = 'PROXY_WORKBENCH_FETCH_HAR_MONITOR'


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class Monitor(unittest.TestCase):
    post = diagnostics.Diagnostics.post
    cli = diagnostics.Diagnostics.offline
    check_private = diagnostics.Diagnostics.check_private

    def setUp(self):
        self.enterContext(patch.dict(os.environ, {SETTING: '1'}))
        client.OwnerHarClient.setUp(self)
        self.local = self.args[:5]
        self.append = dict(preset='health', record_har=True, har_diagnostics=True, har_monitor='append')
        self.control = dict(group=self.body['group'], record_har=True, har_monitor='export')

    def export(self, path, expected=0):
        return self.cli(expected, *self.local, '--export-monitor', '--output', path)

    def test_two_periods_from_cli_to_private_files_to_offline_comparison(self):
        self.server.answers = [(200, b'private-body'), (200, b'truncated'), (200, b'new'), (429, b'private')]
        saved = self.home / 'single.har'
        self.assertEqual(self.cli(0, *self.args, '--monitor', '--output', saved)['monitor_entries'], 1)
        second = self.cli(1, *self.args, '--monitor')
        self.assertEqual((second['monitor_entries'], second['status']), (2, 200))
        self.assertEqual(self.export(self.before), dict(monitor_entries=2))
        doc = self.check_private(self.before)
        self.assertEqual(doc['log']['comment'], har.MONITOR_COMMENT)
        self.assertEqual(doc['log']['entries'][0], self.check_private(saved)['log']['entries'][0])
        self.assertEqual(self.cli(0, *self.local, '--clear-monitor'), dict(cleared=2))
        self.export(self.after, 2)
        # Distinct periods must not share the last observation second.
        time.sleep(1.01)
        self.assertEqual(self.cli(0, *self.args, '--monitor')['monitor_entries'], 1)
        paused, err = client.OwnerHarClient.cli(self, 1, self.home / 'paused.har', '--monitor')
        self.assertIn('Retry-After: 60', err)
        self.assertEqual((paused['monitor_entries'], paused['retry_after']), (2, 60))
        self.cli(2, *self.args, '--monitor')
        self.desktop.app.groups().action(dict(action='stop', id=self.body['group']))
        with patch('proxy_workbench.sites.web_bot_keys.load', side_effect=AssertionError):
            self.assertEqual(self.export(self.after), dict(monitor_entries=2))
            self.check_private(self.after)
            self.cli(0, *self.local, '--clear-monitor')
        self.header.unlink()
        with patch('proxy_workbench.sites.owner_fetch_cli._post', side_effect=AssertionError):
            report = self.cli(0, 'owner-har', '--series-before', self.before, '--series-after', self.after,
                              '--max-median-rise-ms', '9999')
            self.assertEqual(report['mode'], 'diagnostics')
            self.assertEqual(report['before']['success_pct'], 50)
            self.assertEqual(report['after']['success_pct'], 50)
            self.assertNotIn(doc['log'][har.SCOPE_FIELD], json.dumps(report))
            review = self.cli(1, 'owner-har', '--review-failures', self.after)
            self.assertEqual(review['failures'], [2])
            self.assertEqual(review['recorded_pause'], 'active')
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (4, 4))
        verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        for _, fields in self.server.requests:
            self.assertTrue(verifier.verify('GET', self.target, list(fields.items())))

    def test_permission_strict_body_and_no_implicit_recording(self):
        data = self.home / 'desktop'
        for setting in (SETTING, 'PROXY_WORKBENCH_FETCH_HAR'):
            with patch.dict(os.environ, {setting: '0'}):
                self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(data)
            self.assertEqual(self.post(**self.append).status_code, 403)
            self.export(self.before, 2)
        self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(data)
        for extra in (dict(har_monitor=True), dict(har_monitor='export'), dict(record_har=False),
                      dict(har_diagnostics=False), dict(har_diagnostics=1), dict(retries=1),
                      dict(include_exit_ip=True), dict(save_session=True), dict(compare_group='a' * 16),
                      dict(fixture_log=[]), dict(route_headers=True)):
            self.assertEqual(self.post(**{**self.append, **extra}).status_code, 400)
        for extra, status in ((dict(group='z' * 16), 403), (dict(record_har=1), 400),
                              (dict(har_monitor='clear', preset='health'), 400), (dict(har_monitor=[]), 400)):
            result = self.desktop.client.post('/api/fetch', json=dict(self.control, **extra))
            self.assertEqual(result.status_code, status)
        self.assertFalse(self.server.tunnels)
        self.server.answers *= 3
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post(preset='health', record_har=True, har_diagnostics=True).status_code, 200)
        self.export(self.before, 2)
        self.assertEqual(self.post(**self.append).json()['monitor_entries'], 1)
        self.desktop.app.owner_fetch = owner_fetch.OwnerFetch.configured(data)
        self.export(self.after, 2)
        self.assertEqual(len(self.server.requests), 3)

    def test_refused_connect_is_distinct_and_scope_and_capacity_fail_before_contact(self):
        with patch.object(gateway.Gateway, '_http_policy_refusal', diagnostics.refuse_connect):
            row, err = client.OwnerHarClient.cli(self, 1, self.home / 'refused.har', '--monitor')
            self.assertIn('Retry-After: 232', err)
        self.assertEqual((row['source'], row['retry_after']), ('proxy', 232))
        self.assertEqual(self.post(**dict(self.append, preset='page')).status_code, 403)
        with patch.object(har, 'MAX_TIMELINE_ENTRIES', 1):
            self.assertEqual(self.post(**self.append).status_code, 403)
        self.assertFalse(self.server.tunnels or self.server.requests)
        self.export(self.before)
        request = self.check_private(self.before)['log']['entries'][0]['request']
        self.assertEqual(request['method'], 'CONNECT')
        with self.desktop.app.owner_fetch._lock:
            self.assertEqual(self.desktop.client.post('/api/fetch', json=self.control).status_code, 409)
        self.assertEqual(self.export(self.after), dict(monitor_entries=1))

    def test_tls_failure_or_changed_binding_adds_no_row(self):
        with patch.object(ssl, 'create_default_context', return_value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)):
            self.cli(2, *self.args, '--monitor')
        self.assertFalse(self.server.requests)
        manager = self.desktop.app.groups()
        verify = manager.verify_listener_binding

        def current(bound):
            return not self.server.requests and verify(bound)

        with patch.object(manager, 'verify_listener_binding', side_effect=current):
            self.cli(2, *self.args, '--monitor')
        self.export(self.before, 2)
        self.assertFalse(self.before.exists())
        self.assertEqual(self.cli(0, *self.local, '--clear-monitor'), dict(cleared=0))
        self.assertEqual(len(self.server.requests), 1)

    def test_mixed_cli_options_and_unsafe_export_do_not_post(self):
        self.before.write_text('keep')
        self.after.symlink_to(self.before)
        with patch('proxy_workbench.sites.owner_fetch_cli._post', side_effect=AssertionError):
            self.export(self.before, 2)
            self.export(self.after, 2)
            self.cli(2, *self.args[:-1], '--monitor')
            for extra in (['--clear-monitor'], ['--export-monitor', '--output', self.before],
                          ['--monitor', '--timeline'], ['--monitor', '--before', self.before]):
                self.cli(2, *self.args, *extra)
            for extra in (['--clear-monitor', '--output', self.before], ['--export-monitor'],
                          ['--export-monitor', '--clear-monitor'], ['--clear-monitor', '--confirm-get']):
                self.cli(2, *self.local, *extra)
        self.assertEqual(self.before.read_text(), 'keep')
        self.assertFalse(self.server.tunnels)

    def test_whole_export_checked_before_publication_and_offline_use(self):
        self.cli(0, *self.args, '--monitor')
        self.export(self.before)
        original = self.check_private(self.before)
        # An export can exceed the single recording response size.
        log = original['log']
        row, = log['entries']
        log['entries'] = [dict(row, _observedAt=1700000000 + n) for n in range(100)]
        with patch.object(self.desktop.app.owner_fetch, '_monitor', log):
            self.assertEqual(self.export(self.after)['monitor_entries'], 100)
            self.assertEqual(self.post(**self.append).status_code, 403)
        self.cli(0, 'owner-har', '--series-before', self.after, '--series-after', self.before)
        self.cli(2, 'owner-har', '--series-before', self.after, self.before, '--series-after', self.before)
        rejected = self.home / 'reject.har'
        for change in (lambda d: d.update(note='secret-marker'),
                       lambda d: d['log'].update(extra='secret-marker'),
                       lambda d: d['log']['entries'][55]['response']['content'].update(text='secret-marker'),
                       lambda d: d['log']['entries'][92].update(_result='secret-marker'),
                       lambda d: d['log']['entries'].reverse(),
                       lambda d: d['log']['entries'].insert(0, row),
                       lambda d: d['log']['entries'].__setitem__(23, d['log']['entries'][22]),
                       lambda d: d['log']['entries'].clear()):
            doc = json.loads(json.dumps(original))
            change(doc)
            data = json.dumps(doc).encode()
            with patch('proxy_workbench.sites.owner_fetch_cli._post', return_value=(data, 0)):
                self.export(rejected, 2)
            self.assertFalse(rejected.exists())
            self.after.write_bytes(data)
            self.cli(2, 'owner-har', '--series-before', self.after, '--series-after', self.before)
            self.cli(2, 'owner-har', '--review-failures', self.after)
        self.assertEqual(len(self.server.requests), 1)
