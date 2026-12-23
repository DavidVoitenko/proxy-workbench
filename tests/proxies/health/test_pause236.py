"""A saved execution stop is a queue fact, never a direct HTTP control."""
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.health import local_failures, batch as target_health_batch
from proxy_workbench.proxies.results import quality
from tests.proxies.jobs import test_outages200 as saved
from tests.proxies.health import test_service_result_acceptance as native


class PausedBatch(unittest.TestCase):
    setUp = native.ServiceResults.setUp
    client = native.ServiceResults.client
    run_job = native.ServiceResults.run_job
    cli = saved.Outages.cli
    batch = saved.Outages.batch

    def test_repeated_errors_preserve_pending_queue_without_diagnosing_paths(self):
        for status in (502, 503, 504):
            with self.subTest(status=status):
                job = self.run_job(*([status] * 4))['job_id']
                count = len(self.calls)
                report = self.batch(job)
                pause = report['service_pause']
                self.assertEqual((pause['target'], pause['http_status'], pause['pending'], pause['delay']),
                                 (0, status, 4, 'unspecified'))
                self.assertNotIn('remaining_s', pause)
                self.assertIn('repeated', pause['summary'])
                self.assertEqual(report['windows'], [])
                self.assertEqual(report['unavailable'], 4)
                for section in ('diagnosis', 'service_review', 'https_comparison'):
                    self.assertEqual(report[section]['finding'], 'unknown')
                page = local_failures.build(self.conn, dict(job_id=job))
                self.assertEqual((page['counts']['unavailable'], page['counts']['http_5xx']), (4, 0))
                self.assertEqual(len(self.calls), count)

    def test_second_service_and_already_completed_rows(self):
        self.config['attempts'] = 2
        self.config['targets'].append(dict(self.config['targets'][0], url='https://two.invalid/'))
        self.conn.execute('UPDATE profiles SET config=?', (json.dumps(self.config),))
        self.conn.commit()

        def client(proxy, config):
            def answer(request):
                self.calls.append(proxy)
                if proxy != self.calls[0] and request.url.host == 'two.invalid':
                    return httpx.Response(429, headers={'Retry-After': '75'})
                return httpx.Response(200)
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(native.proxytool, 'proxy_client', client):
            job = self.run_job(200, 200, 200)
        until = job['result']['next_attempt_at']
        for delta, remaining, delay in ((-1.01, 2, 'active'), (0, 0, 'expired'), (10, 0, 'expired')):
            with patch('time.time', return_value=until + delta):
                report = self.batch()
            pause = report['service_pause']
            self.assertEqual((pause['target'], pause['http_status'], pause['pending']), (1, 429, 2))
            self.assertEqual((pause['delay'], pause['remaining_s']), (delay, remaining))
            self.assertNotIn(str(int(until)), json.dumps(report))
            self.assertEqual(report['diagnosis']['finding'], 'unknown')
            self.assertEqual(report['windows'][0]['first_target_pairs'], {'missing': 1})
            self.assertEqual(report['windows'][0]['targets'][1]['counts'], {'passed': 1})
        self.assertEqual(len(self.calls), 6)

    def test_no_inferred_delay_or_borrowed_checkpoint(self):
        limited = self.run_job(429)['job_id']
        self.assertEqual(self.batch(limited)['service_pause']['delay'], 'unspecified')
        stopped = self.run_job(httpx.Response(503, headers={'Retry-After': '120'}))['job_id']
        self.assertEqual(self.batch(stopped)['service_pause']['delay'], 'active')
        completed = self.run_job(503)['job_id']
        self.assertNotIn('service_pause', self.batch(completed))
        self.assertEqual(self.batch(limited)['service_pause']['http_status'], 429)
        self.conn.execute("UPDATE checkpoint SET name='collection' WHERE job_id=? AND name='execution'", (limited,))
        self.conn.commit()
        self.assertNotIn('service_pause', self.batch(limited))

    def test_inconsistent_checkpoint_or_queue_never_supplies_a_stop(self):
        key = self.run_job(429)['job_id']
        original = self.workbench.jobs().checkpoint(key, 'execution')['state']
        for change in (dict(profile='PRIVATE'), dict(state='complete'), dict(stop_reason='TARGET_UNAVAILABLE'),
                       dict(target_status=503), dict(target_status=429.0), dict(target_index=True),
                       dict(target_index=1), dict(checked=1), dict(pending=True), dict(pending=2), dict(next_attempt_at=True),
                       dict(next_attempt_at=1), '{"target_index":0,' + json.dumps(original)[1:],
                       'x' * (quality.VERDICT_LIMIT + 1)):
            raw = change if isinstance(change, str) else json.dumps(dict(original, **change))
            self.conn.execute("UPDATE checkpoint SET state_json=? WHERE name='execution'", (raw,))
            self.conn.commit()
            self.assertNotIn('service_pause', self.batch(key))
        self.conn.execute("UPDATE checkpoint SET state_json=? WHERE name='execution'", (json.dumps(original),))
        self.conn.commit()
        for sql in ("UPDATE job_item SET observation_id='PRIVATE'", "UPDATE job_item SET state='done'",
                    "UPDATE job SET scope_json=json_set(scope_json,'$.profile_revision',2)",
                    "UPDATE checkpoint SET at=1", "UPDATE job SET state='succeeded'",
                    "UPDATE job_event SET code='TARGET_UNAVAILABLE' WHERE type='job.state'",
                    "UPDATE profiles SET config=json_set(config,'$.targets[0].statuses',json('[200,429]'))"):
            with self.subTest(sql=sql):
                self.conn.execute('SAVEPOINT change')
                self.conn.execute(sql)
                self.assertNotIn('service_pause', target_health_batch.desktop(self.conn, dict(job_id=key, batch=True)))
                self.conn.execute('ROLLBACK TO change')
                self.conn.execute('RELEASE change')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_shows_pending_separately(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.run_job(503, 503, 503)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail')
        message = detail.locator('[data-service-pause="unspecified"]')
        expect(message).to_contain_text('repeated HTTP 503')
        expect(message).to_contain_text('Pending checks (3) have no verdict')
        follow = detail.locator('[data-follow-up="confirm_before_retry"]')
        expect(follow).to_contain_text('Rows needing review · 3')
        expect(follow).to_contain_text('No verdict after the pause')
        expect(follow).to_contain_text('Service 1 × 3')
        expect(follow).to_contain_text('confirm before retrying')
        expect(detail).not_to_contain_text('workspace.batchHealth.')
        expect(detail.locator('[data-diagnosis="unknown"]')).to_be_visible()
        self.assertEqual(len(self.calls), 3)
