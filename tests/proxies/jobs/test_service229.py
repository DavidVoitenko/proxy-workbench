"""Compare saved HTTPS services through the CLI and the ordinary offline job writer."""
import json
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.jobs import test_history228 as native
from tests.support.workbench_support import store_profile


class PerService(unittest.TestCase):
    setUp = native.HttpsComparison.setUp
    job = native.HttpsComparison.job
    batch = native.HttpsComparison.batch
    cli = native.HttpsComparison.cli
    edit = native.HttpsComparison.edit

    def services(self, key):
        report = self.batch(key)
        services = report['https_comparisons']
        self.assertEqual(services[0]['direct_comparison'], report['https_comparison'])
        self.assertNotIn('ConnectError', json.dumps(services))
        self.assertNotIn(self.config['request_profile_digest'], json.dumps(services))
        for i, service in enumerate(services):
            self.assertEqual(service['target'], i)
            if i:
                direct = service['direct_comparison']
                self.assertEqual((direct['target'], direct['finding'], direct['stage'], direct['reason']),
                                 (i, 'unknown', 'unknown', 'first_target_only'))
                self.assertNotIn('direct_status', direct)
        return services

    def three_services(self, second, third):
        config = proxytool.validate_targets(
            [dict(url=f'https://{host}.invalid/') for host in ('one', 'two', 'three')],
            SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        profile = store_profile(self.conn, 'PRIVATE-three', config)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers': 1})
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        paths = {f'http://192.0.2.{i}:8080': {'one.invalid': 200, 'two.invalid': a, 'three.invalid': b}
                 for i, (a, b) in enumerate(zip(second, third, strict=True), 1)}

        def client(proxy, config):
            def reply(request):
                return httpx.Response(native._reply(paths[proxy][request.url.host]), content=b'PRIVATE')
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        with (patch('time.time', return_value=self.at), patch.object(jobs.JobStore, '_now', return_value=self.at),
              patch.object(proxytool, 'proxy_client', client)):
            job = self.workbench.jobs().submit('check', scope, items)
            result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)
        return job.id

    def test_independent_services_on_the_same_paths_without_a_direct_check(self):
        key = self.three_services([200, 'cert', 200], [403, 403, 200])
        with patch('time.time', return_value=self.at + 60):
            first, second, third = self.services(key)
        self.assertEqual(first['finding'], 'passed')
        self.assertEqual(first['direct_comparison']['reason'], 'control_missing')
        self.assertEqual((second['finding'], second['stage'], second['http_status']),
                         ('one_path', 'certificate_verification', None))
        self.assertEqual((second['failed_paths'], second['passed_paths']), (1, 2))
        endpoint, = self.conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=? ORDER BY rowid '
                                      'LIMIT 1 OFFSET ?', (key, second['failed_item'] - 1)).fetchone()
        self.assertEqual(endpoint, db.endpoint_id('http://192.0.2.2:8080'))
        self.assertIn('Keep verification enabled', second['recommendation'])
        self.assertEqual((third['finding'], third['stage'], third['http_status']), ('some_paths', 'http', 403))
        self.assertEqual((third['failed_paths'], third['passed_paths']), (2, 1))
        self.assertNotIn('failed_item', third)
        self.assertTrue(third['latest_window_fresh'])
        with patch('time.time', return_value=self.at + 61):
            self.assertFalse(self.services(key)[2]['latest_window_fresh'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_desktop_keeps_services_separate_and_does_not_infer_an_outage(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.three_services([200, 'cert', 200], [403, 403, 200])
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail')
        expect(detail.locator('[data-proxy-service="1"]')).to_contain_text('Passed 3')
        one = detail.locator('[data-proxy-service="2"]')
        expect(one).to_be_visible()
        expect(one).to_contain_text('Passed 2 · failed 1')
        expect(one).to_contain_text('Certificate verification failed')
        expect(one).to_contain_text('Failed at queue position')
        two = detail.locator('[data-proxy-service="3"]')
        expect(two).to_contain_text('Passed 1 · failed 2')
        expect(two).to_contain_text('HTTP 403')
        expect(two).not_to_contain_text('Certificate verification failed')
        expect(two).not_to_contain_text('workspace.')
        expect(detail.locator('[data-https-comparison]')).to_have_count(0)

    def test_never_apply_first_control_to_another_service(self):
        for value, stage, status in (('tls', 'tls_negotiation', None),
                                     ('cert', 'certificate_verification', None), (500, 'http', 500)):
            with self.subTest(value=value):
                first, second = self.services(self.job(['tls'] * 3, value, sibling=value))
                self.assertEqual(first['stage'], 'tls_negotiation')
                self.assertEqual(first['direct_comparison']['finding'], 'unknown')
                self.assertEqual((second['finding'], second['stage'], second['http_status']),
                                 ('all_paths', stage, status))
        first, second = self.services(self.job(['tls'] * 3, 'tls'))
        self.assertEqual(first['direct_comparison']['finding'], 'shared')
        self.assertEqual(second['finding'], 'passed')

    def test_different_failures_cannot_supply_one_stage_or_status(self):
        key = self.three_services(['tls', 'cert', 200], [403, 500, 200])
        first, second, third = self.services(key)
        self.assertEqual(first['finding'], 'passed')
        for service in (second, third):
            self.assertEqual((service['finding'], service['stage']), ('unknown', 'unknown'))
            self.assertNotIn('failed_item', service)
            self.assertNotIn('http_status', service)

    def test_malformed_second_service_and_missing_attempts(self):
        for change in (lambda row: row['samples'][1].update(error_code='TLS_ERROR'),
                       lambda row: row['samples'][1].update(wire=dict(connect=True, status=503)),
                       lambda row: row['samples'][3].update(headers_sent=True),
                       lambda row: row['probe_targets'][1].update(code='TLS_ERROR'),
                       lambda row: row.update(code='TLS_ERROR'),
                       lambda row: row['samples'].pop()):
            key = self.job([200] * 3, None, sibling='cert')
            self.edit(key, change)
            second = self.services(key)[1]
            self.assertEqual((second['finding'], second['stage']), ('unknown', 'unknown'))
            self.assertIn('reason', second)

    def test_queue_completion_and_validity_bound_proxy_comparison(self):
        at = self.at
        key = self.job([200] * 3, None, sibling='tls')
        self.conn.execute('UPDATE observations SET finished_at=? WHERE job_id=?', (at + 61, key))
        self.conn.commit()
        self.assertEqual(self.services(key)[1]['reason'], 'inconsistent_times')
        self.conn.execute('UPDATE observations SET finished_at=? WHERE job_id=?', (at + 60, key))
        self.conn.commit()
        self.assertEqual(self.services(key)[1]['stage'], 'tls_negotiation')
        self.edit(key, lambda row: row.update(valid_until=at + 60))
        self.assertEqual(self.services(key)[1]['reason'], 'inconsistent_times')
