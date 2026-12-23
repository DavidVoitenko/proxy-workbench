"""One approved status check, a synthetic transport and the ordinary offline CLI."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.health import history
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.jobs import test_history207 as jobs, test_history228 as native, test_service229 as services
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.proxies.health.test_control179 import address, IP, PATH


class SelectedControl(unittest.TestCase):
    cli = native.HttpsComparison.cli
    batch = native.HttpsComparison.batch
    job = native.HttpsComparison.job
    three_services = services.PerService.three_services

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        jobs.SavedDNS.prepare(self)
        self.at = jobs._START
        self.dns = self.enterContext(patch.object(history, '_lookup', return_value=[address()]))
        self.tcp = self.enterContext(patch.object(diagnostics, '_default_control_check', return_value={'ok': True}))
        self.get = self.enterContext(patch.object(httpx.AsyncHTTPTransport, 'handle_async_request',
                                                 return_value=httpx.Response(200)))

    def args(self, key, number=2, name='two', item=1):
        return ('--data', self.home, '--job-id', key, '--item', item, '--service', number,
                '--direct-service', f'https://{name}.invalid/', '--confirm-owner', '--confirm-direct')

    def test_one_request_to_second_service_and_private_history(self):
        at = self.at
        key = self.job([200] * 3, None, sibling='cert')
        with patch('time.time', return_value=at + 4), patch('proxy_workbench.proxies.health.direct.count_response') as count:
            self.assertEqual(self.cli(*self.args(key)), dict(saved=True, service=2, http_status=200))
            self.cli(*self.args(key), error='control_exists')
            self.cli(*self.args(key, 1, 'one'), error='control_exists')
            count.assert_not_called()
            report = self.batch(key)
        first, second = report['https_comparisons']
        self.assertEqual(report['https_comparison'], first['direct_comparison'])
        self.assertEqual(report['https_comparison']['reason'], 'control_missing')
        self.assertEqual(report['windows'][0]['first_target_pairs'], {'missing': 3})
        direct = second['direct_comparison']
        self.assertEqual((direct['target'], direct['stage'], direct['finding'], direct['direct_status']),
                         (1, 'certificate_verification', 'proxy_paths', 200))
        self.assertTrue(direct['latest_window_fresh'])
        self.assertFalse(self.batch(key)['https_comparisons'][1]['direct_comparison']['latest_window_fresh'])
        self.assertEqual([c.args[0] for c in self.dns.call_args_list], ['two.invalid', 'example.com'])
        self.tcp.assert_called_once()
        self.get.assert_awaited_once()
        request, = self.get.await_args.args
        self.assertEqual((request.method, request.url.host, request.headers['host'], request.extensions['sni_hostname']),
                         ('GET', IP, 'two.invalid', 'two.invalid'))
        payload, = self.conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone()
        self.assertEqual(json.loads(payload)['facts']['target'], 1)
        for marker in ('PRIVATE', 'invalid', '://', IP, 'job-', '192.0.2.', 'direct_body'):
            self.assertNotIn(marker, payload)

    def test_selected_third_service_and_unrelated_failures(self):
        key = self.three_services([200] * 3, [200, 'tls', 200])
        third = self.batch(key)['https_comparisons'][2]
        with patch('time.time', return_value=self.at + 1):
            self.cli(*self.args(key, 3, 'three', third['failed_item']))
        rows = self.batch(key)['https_comparisons']
        self.assertEqual([r['direct_comparison']['finding'] for r in rows], ['unknown', 'unknown', 'path'])
        self.assertEqual(rows[2]['direct_comparison']['failed_item'], third['failed_item'])
        self.assertEqual(self.get.await_args.args[0].headers['host'], 'three.invalid')
        at = self.at
        key = self.job(['tls'] * 3, None, sibling='cert')
        with patch('time.time', return_value=at + 2):
            self.cli(*self.args(key))
        self.assertEqual(self.batch(key)['https_comparisons'][1]['direct_comparison']['reason'],
                         'incomplete_or_failed_sibling')

    def test_explicit_first_keeps_legacy_checkpoint_and_alias(self):
        at = self.at
        key = self.job(['tls'] * 3, None)
        with patch('time.time', return_value=at + 2):
            self.cli(*self.args(key, 1, 'one'))
        report = self.batch(key)
        self.assertEqual(report['https_comparison'], report['https_comparisons'][0]['direct_comparison'])
        self.assertEqual(report['https_comparison']['finding'], 'proxy_paths')
        self.assertEqual(report['https_comparisons'][1]['direct_comparison']['reason'], 'first_target_only')
        payload, = self.conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchone()
        self.assertNotIn('target', json.loads(payload)['facts'])

    def test_shared_direct_error_and_conflict(self):
        for proxy, direct, expected in (('tls', 'tls', 'shared'), ('cert', 'cert', 'shared'),
                                        (500, 500, 'shared'), (403, 403, 'shared'),
                                        ('cert', 'tls', 'unknown'), (500, 502, 'unknown')):
            with self.subTest(proxy=proxy, direct=direct):
                at = self.at
                key = self.job([200] * 3, None, sibling=proxy)
                self.get.side_effect = lambda request: httpx.Response(native._reply(direct))
                with patch('time.time', return_value=at + 5):
                    self.cli(*self.args(key))
                report = self.batch(key)
                paired = report['https_comparisons'][1]['direct_comparison']
                self.assertEqual(paired['finding'], expected, paired)
                self.assertNotIn('direct_stage', report['https_comparison'])
                self.assertEqual(report['diagnosis']['finding'], 'unknown')

    def test_exact_consent_and_public_destination_before_device_checks(self):
        at = self.at
        key = self.job([200] * 3, None, sibling=500)
        args = self.args(key)
        with patch('time.time', return_value=at + 5):
            for bad in (args[:-1], args[:-2] + args[-1:], args[:6] + args[8:], args[:8] + args[10:],
                        args + ('--batch',), args + ('--service', 2), args + ('--direct-body', args[9]),
                        self.args(key, 0), self.args(key, 21)):
                self.cli(*bad, error='invalid_arguments')
            self.cli(*self.args(key, 1, 'one'), error='control_first')
            self.cli(*self.args(key, 3), error='control_target')
            self.cli(*self.args(key, 2, 'one'), error='control_target')
            self.cli(*args[:9], args[9] + '?token=PRIVATE', *args[10:], error='control_target')
            self.dns.assert_not_called()
            self.dns.return_value = [address(), address('127.0.0.1')]
            self.cli(*args, error='control_address')
        with patch('time.time', return_value=at + 60):
            self.cli(*args, error='control_expired')
        self.dns.assert_called_once()
        self.tcp.assert_not_called()
        self.get.assert_not_called()

    def test_binding_and_all_row_times(self):
        at = self.at
        key = self.job([200] * 3, None, sibling=500)
        with patch('time.time', return_value=at + 5):
            self.cli(*self.args(key))

        def pair():
            return self.batch(key)['https_comparisons'][1]['direct_comparison']

        self.assertEqual(pair()['finding'], 'proxy_paths')
        self.conn.execute('UPDATE observations SET finished_at=? WHERE rowid=(SELECT min(rowid) FROM observations)',
                          (at + 6,))
        self.conn.commit()
        self.assertEqual(pair()['finding'], 'unknown')
        self.conn.execute('UPDATE observations SET finished_at=?', (at + 6,))
        self.conn.commit()
        self.assertEqual(pair()['reason'], 'control_unusable')
        self.conn.execute('UPDATE observations SET finished_at=?', (at + 5,))
        self.conn.commit()
        self.assertEqual(pair()['finding'], 'proxy_paths')
        self.conn.execute("UPDATE checkpoint SET state_json=json_set(state_json, '$.facts.target', 0) WHERE name=?",
                          (history._CONTROL,))
        self.conn.commit()
        for service in self.batch(key)['https_comparisons']:
            self.assertEqual(service['direct_comparison']['finding'], 'unknown')

    def test_changed_selected_url_and_unsafe_profile_are_rejected(self):
        at = self.at
        key = self.job([200] * 3, None, sibling=500)

        def replace(url):
            self.conn.execute("UPDATE profiles SET config=json_set(config, '$.targets[1].url', ?)", (url,))
            self.conn.execute("UPDATE observations SET verdict=json_set(verdict, '$.probe_targets[1].url', ?)", (url,))
            self.conn.commit()

        args = self.args(key)
        with patch('time.time', return_value=at + 5):
            for url in ('https://one.invalid/', 'https://127.0.0.1/', 'https://host.internal/',
                        'https://two.invalid/a?token=PRIVATE', 'https://two.invalid:8080/'):
                replace(url)
                self.cli(*args[:9], url, *args[10:], error='control_target')
            self.dns.assert_not_called()
            replace(args[9])

            def change_before_get(*_):
                replace('https://three.invalid/')
                return dict(ok=True)

            self.tcp.side_effect = change_before_get
            self.cli(*args, error='control_changed')
        self.get.assert_not_called()

    def test_desktop_token_is_bound_to_service_and_cannot_be_reused(self):
        at = self.at
        key = self.job(['cert'] * 3, None, sibling=500)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        preview = dict(job_id=key, item=1, action='preview', service=2)

        def post(body):
            return server.client.post(PATH, json=body)

        def consent():
            data = post(preview).json()
            self.assertEqual((data['service'], data['target']), (2, 'https://two.invalid/'))
            return dict(preview, action='run', owner=True, confirm=True, preview_token=data['preview_token'])

        with patch('time.time', return_value=at + 5):
            for change in (dict(service=True), dict(service=2.0), dict(action='preview_body'), dict(url='PRIVATE')):
                self.assertEqual(post(dict(preview, **change)).status_code, 400)
            run = consent()
            self.assertEqual(post(dict(run, service=1)).json()['code'], 'control_changed')
            self.assertEqual(post(run).json()['code'], 'control_preview')
            self.dns.assert_not_called()
            run = consent()
            self.assertEqual(post(run).json(), dict(saved=True, service=2, status=200))
            self.assertEqual(post(run).status_code, 409)
        self.get.assert_awaited_once()
        self.assertEqual(self.get.await_args.args[0].headers['host'], 'two.invalid')
