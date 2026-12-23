"""Real owner CLI with a memory vault and a Webshare MockTransport only."""
from contextlib import redirect_stderr
from io import StringIO
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.proxies.providers import test_provider_replacement170 as review
from tests.proxies.own import test_provider_sync as fixture


PLAN = 876543
JOB = 987654
IP = '11.22.33.2'
BODY = dict(to_replace=dict(type='ip_address', ip_addresses=[IP], count=1),
            replace_with=[dict(type='any', count=1)], dry_run=True)


def plan(**change):
    return dict(dict(id=PLAN, status='active', proxy_subtype='isp', proxy_replacements_available=1,
                     automatic_refresh_frequency=0), **change)


def inventory(**change):
    return fixture.page(dict(fixture.row(2, host=IP), **change))


def job(state='validating', **change):
    result = dict(BODY, id=JOB, state=state, proxies_removed=None, proxies_added=None)
    if state == 'validated':
        result.update(proxies_removed=1, proxies_added=1)
    result.update(change)
    return result


class PreviewTests(unittest.TestCase):
    cli = review.ProviderReplacementTests.cli
    decide = review.ProviderReplacementTests.decide
    series = review.ProviderReplacementTests.series
    event = review.ProviderReplacementTests.event

    def setUp(self):
        review.ProviderReplacementTests.setUp(self)
        self.series()
        self.offline = self.cli()
        self.approve = ['--webshare-preview', '--plan-id', str(PLAN), '--item', '2',
                        '--revision', self.offline['revision']]
        vault = self.account.vault
        self.enterContext(patch.object(vault, 'get', type(vault).get.__get__(vault)))
        self.vault = self.enterContext(patch.object(personal, '_system_vault', return_value=vault))
        self.calls = []
        self.queue = []
        client = httpx.Client

        def mock(**kwargs):
            self.assertFalse(kwargs['trust_env'])
            self.assertFalse(kwargs['follow_redirects'])
            return client(transport=httpx.MockTransport(self.response), **kwargs)

        self.enterContext(patch.object(httpx, 'Client', side_effect=mock))
        self.sleep = self.enterContext(patch.object(online.time, 'sleep'))

    def response(self, request):
        self.assertEqual(request.url.host, 'proxy.webshare.io')
        self.assertEqual(request.url.scheme, 'https')
        self.assertEqual(request.headers.get('authorization'), 'Token ' + fixture.TOKEN)
        self.assertNotIn(fixture.TOKEN, str(request.url))
        self.assertLessEqual(request.extensions['timeout']['read'], 6)
        self.calls.append((request.method, request.url.path))
        if request.method == 'POST':
            self.assertEqual(json.loads(request.content), BODY)
            self.assertIs(json.loads(request.content)['dry_run'], True)
            self.assertEqual(request.url.path, '/api/v3/proxy/replace/')
        else:
            self.assertEqual(request.method, 'GET')
            self.assertFalse(request.content)
        expected = {
            f'/api/v2/subscription/plan/{PLAN}/': {},
            '/api/v2/proxy/list/': dict(plan_id=str(PLAN), mode='direct', proxy_address=IP),
            '/api/v3/proxy/replace/': dict(plan_id=str(PLAN)),
            f'/api/v3/proxy/replace/{JOB}/': dict(plan_id=str(PLAN)),
        }
        self.assertEqual(dict(request.url.params), expected[request.url.path])
        self.assertTrue(self.queue, 'unexpected request')
        reply = self.queue.pop(0)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

    def invoke(self, *replies, error=None):
        self.queue.extend(replies)
        err = StringIO()
        with redirect_stderr(err):
            result = self.cli(*self.approve, error=error)
        self.assertEqual(err.getvalue(), '')
        for marker in (str(PLAN), str(JOB), 'entry-2', 'secret-canary'):
            self.assertNotIn(marker, str(result))
        self.assertFalse(self.queue)
        return result

    def test_explicit_approval_validates_one_no_decision_and_cached_replay(self):
        result = self.invoke(plan(), inventory(), httpx.Response(201, json=job()), job(), job('validated'))
        self.assertEqual(result, dict(schema='provider-webshare-preview/1', dry_run=True, provider_changes=0,
                                      item=2, proxies_added=1, proxies_removed=1, state='validated', cached=False))
        self.assertEqual([x[0] for x in self.calls], ['GET', 'GET', 'POST', 'GET', 'GET'])
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(self.invoke(), dict(result, cached=True))
        self.assertEqual(self.cli(), self.offline)
        self.assertEqual(self.cli('--follow-up')['rows'], [])
        self.account.redacted(self.account.desk.path.read_bytes())
        self.assertEqual(self.decide(self.offline, 'kept', number=2)['used'], 0)
        self.invoke(error='revision_conflict')

    def test_missing_approval_bad_plan_duplicate_modes_and_no_key_in_argv(self):
        for args in (self.approve[1:], self.approve[:3], self.approve[:1] + self.approve[3:],
                     ['--plan-id', '1'], self.approve + ['--plan-id', '1'],
                     self.approve + ['--webshare-preview'], self.approve + ['--dry-run'],
                     self.approve + ['--follow-up'], self.approve + ['--record', 'submitted'],
                     self.approve + ['--key', fixture.TOKEN]):
            self.cli(*args, error='invalid_arguments')
        for bad in ('0', '-1', '+1', '123/?redirect', '1_2', '9' * 20):
            self.approve[2] = bad
            self.invoke(error='invalid_arguments')
        self.policy.update(source='proxycheap')
        self.approve[2] = str(PLAN)
        self.invoke(error='unsupported_provider')
        self.vault.assert_not_called()

    def test_timeout_limit_and_site_or_proxy_denials_cannot_trigger_requests(self):
        self.approve[4] = '1'
        self.invoke(error='refusal_required')
        self.approve[4] = '3'
        self.invoke(error='not_eligible')
        self.approve[4] = '2'
        for status in ('blocked', 'forbidden', 'rate_limited', 'verification_required', 'target_unavailable',
                       'auth_failed', 'unknown', 'network_down'):
            self.now += 1
            self.event(1, 0, status)
            self.approve[-1] = self.cli()['revision']
            self.invoke(error='not_eligible')
        self.conn.execute("UPDATE provider_account SET failure='provider_rate', next_sync=?", (self.now + 600,))
        self.invoke(error='account_unavailable')
        self.vault.assert_not_called()

    def test_saved_service_backoff_without_a_new_check_prevents_post(self):
        salt = b'7' * 16
        tag = online.personal_recovery._digest(salt, 'site', 'https://owned.invalid')
        self.conn.execute('CREATE TABLE private_check_delay(salt BLOB,site BLOB,retry_at REAL)')
        self.conn.execute('INSERT INTO private_check_delay VALUES(?,?,?)', (salt, tag, self.now + 90))
        self.invoke(error='check_cooldown')
        self.vault.assert_not_called()
        self.now += 90
        self.invoke(plan(), inventory(), job('validated'))

    def test_missing_vault_never_contacts_webshare(self):
        self.vault.return_value = None
        self.invoke(error='vault_unavailable')
        self.assertFalse(self.calls)

    def test_plan_and_current_access_verified_before_post(self):
        for change in (dict(id=PLAN+1), dict(status='cancelled'), dict(proxy_subtype='residential'),
                       dict(pool_filter='residential'), dict(automatic_refresh_frequency=60)):
            self.invoke(plan(**change), error='plan_conflict')
        for value in (0, True, None, '1'):
            self.invoke(plan(proxy_replacements_available=value), error='provider_limit')
        for change in (dict(proxy_address='11.22.33.9'), dict(port=1), dict(username='other'),
                       dict(password='other'), dict(id='entry-9')):
            self.invoke(plan(), inventory(**change), error='inventory_conflict')
        self.invoke(plan(), dict(inventory(), count=2), error='inventory_conflict')
        self.invoke(plan(), dict(inventory(), next='https://invalid.invalid'), error='inventory_conflict')
        self.assertTrue(all(call[0] == 'GET' for call in self.calls))

    def test_changed_local_checks_during_inventory_block_post(self):
        def changed():
            self.now += 1
            self.event(1, 0, 'blocked')
            return inventory()
        self.invoke(plan(), changed, error='revision_conflict')
        self.assertEqual(len(self.calls), 2)

    def test_another_invocation_during_create_sees_durable_marker(self):
        def in_flight():
            self.cli(*self.approve, error='preview_unknown')
            return job('validated')
        self.invoke(plan(), inventory(), in_flight)
        self.assertEqual(len(self.calls), 3)

    def test_lost_create_reply_never_reposts_even_with_changed_revision(self):
        self.invoke(plan(), inventory(), httpx.ReadTimeout(fixture.TOKEN), error='preview_timeout')
        self.invoke(error='preview_unknown')
        self.policy['limit'] += 1
        self.approve[-1] = self.cli()['revision']
        self.invoke(error='preview_unknown')
        self.assertEqual(len(self.calls), 3)

    def test_bounded_wait_then_resume_via_get_only_and_failed_is_terminal(self):
        self.invoke(plan(), inventory(), *([job()] * (online._POLLS + 1)), error='preview_timeout')
        self.invoke(plan(), inventory(), httpx.ReadError(fixture.PASSWORD), error='provider_unavailable')
        result = self.invoke(plan(), inventory(), job('failed', error='secret-canary'), error='preview_failed')
        self.assertEqual(result['state'], 'failed')
        self.assertTrue(self.invoke(error='preview_failed')['cached'])
        self.assertEqual(sum(m == 'POST' for m, _ in self.calls), 1)
        self.assertEqual(self.cli(), self.offline)

    def test_resume_after_new_review_keeps_validated_result_for_that_approval(self):
        self.invoke(plan(), inventory(), job(), httpx.ReadTimeout(fixture.TOKEN), error='preview_timeout')
        self.policy['limit'] += 1
        self.approve[-1] = self.cli()['revision']
        self.invoke(plan(), inventory(), job('validated'))
        self.assertTrue(self.invoke()['cached'])
        self.assertEqual(sum(m == 'POST' for m, _ in self.calls), 1)

    def test_reject_actual_or_unrelated_job_and_wrong_counts(self):
        self.invoke(plan(), inventory(), job(), job('completed'), error='preview_mismatch')
        for change in (dict(dry_run=False), dict(dry_run=1), dict(id=JOB+1), dict(plan_id=PLAN+1),
                       dict(error_code='secret-canary'), dict(proxies_removed=True), dict(proxies_added=2),
                       dict(replace_with=[]), dict(to_replace={}), dict(state='processing')):
            self.invoke(plan(), inventory(), dict(job('validated'), **change), error='preview_mismatch')
        self.assertEqual(sum(m == 'POST' for m, _ in self.calls), 1)

    def test_retry_after_survives_invocations_and_denied_redirects_are_never_followed(self):
        for status in (401, 403):
            self.invoke(httpx.Response(status, text=fixture.PASSWORD), error='provider_denied')
        self.invoke(httpx.Response(307, headers={'location':'https://invalid.invalid/'}), error='provider_unavailable')
        self.invoke(httpx.Response(503, headers={'retry-after':'90'}), error='provider_rate')
        self.now += 89
        self.invoke(error='provider_rate')
        self.now += 1
        self.invoke(plan(), inventory(), job(), httpx.Response(429), error='provider_rate')
        self.now += 300
        self.invoke(error='provider_rate')
        self.assertEqual(sum(m == 'POST' for m, _ in self.calls), 1)
