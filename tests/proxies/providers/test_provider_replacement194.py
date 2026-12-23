"""One included replacement through the real CLI, memory vault and MockTransport."""
import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture
from tests.proxies.own import test_replacement_receipt184 as receipt

ACTUAL = preview.JOB + 1
BODY = dict(preview.BODY, dry_run=False)
PLAN = preview.plan(proxy_replacements_total=10, proxy_replacements_used=9,
                    monthly_price=9.99, proxy_type='shared')
ROW = preview.inventory(valid=False)
PAIR = {'reason': 'proxy_replaced', 'proxy': preview.IP, 'proxy_port': 8500,
        'replaced_with': '11.22.33.90', 'replaced_with_port': 8500}


def job(state='completed', **changes):
    result = dict(BODY, id=ACTUAL, state=state, reason='proxy_replaced', proxies_removed=1, proxies_added=1)
    result.update(changes)
    return result


class Submission(unittest.TestCase):
    cli = preview.PreviewTests.cli
    series = preview.PreviewTests.series
    event = preview.PreviewTests.event
    read = receipt.ReplacementReceipt.read
    reconcile = receipt.ReplacementReceipt.reconcile
    choose = receipt.ReplacementReceipt.choose
    check_new = receipt.ReplacementReceipt.check_new

    def setUp(self):
        self.original_client = httpx.Client
        preview.PreviewTests.setUp(self)
        self.selection = self.approve[1:]
        self.live = []

    def response(self, request):
        path = request.url.path
        if request.method == 'POST' and json.loads(request.content)['dry_run'] is False:
            self.assertEqual(path, '/api/v3/proxy/replace/')
            self.assertEqual(json.loads(request.content), BODY)
            self.live.append(request)
        elif path not in (f'/api/v3/proxy/replace/{ACTUAL}/', '/api/v2/proxy/list/replaced/'):
            return preview.PreviewTests.response(self, request)
        else:
            self.assertEqual(request.method, 'GET')
        self.assertEqual(request.url.host, 'proxy.webshare.io')
        self.assertEqual(request.url.scheme, 'https')
        self.assertEqual(request.headers['authorization'], 'Token ' + fixture.TOKEN)
        expected = ({'proxy_list_replacement': str(ACTUAL)} if path.endswith('replaced/')
                    else {'plan_id': str(preview.PLAN)})
        self.assertEqual(dict(request.url.params), expected)
        self.calls.append((request.method, path))
        self.assertTrue(self.queue, 'unexpected request')
        reply = self.queue.pop(0)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

    def invoke(self, *args, error=None):
        output = StringIO()
        with redirect_stdout(output):
            rc = __main__.main(['provider-replacement', '--data', str(self.home), *args])
        value = output.getvalue()
        self.account.redacted(value)
        for marker in ('acc_', 'sec_', '11.22.', 'owned.invalid', 'entry-2', 'secret-canary', str(self.home)):
            self.assertNotIn(marker, value)
        result = json.loads(value)
        self.assertEqual(rc, 2 if error else 0, result)
        self.assertEqual(result.get('error'), error, result)
        self.assertFalse(self.queue)
        return result

    def prepare(self):
        self.queue.extend([PLAN, ROW, preview.job('validated')])
        self.cli(*self.approve)
        self.queue.extend([PLAN, ROW])
        result = self.cli('--webshare-prepare', *self.selection)
        self.assertIs(result['provider_price_quote'], False)
        self.assertEqual(result['cost_basis'], 'included_plan_balance')
        self.assertEqual((result['estimated_additional_cost_usd'], result['included_available'], result['included_required']),
                         (0, 1, 1))
        self.assertEqual(self.cli(), self.offline)
        self.submit = ['--policy', str(self.file), '--webshare-submit', result['approval'], *self.selection]

    def test_exact_approval_one_post_then_sync_pass_and_receipt(self):
        self.prepare()

        def during_post():
            self.cli(*self.submit[2:], error='revision_conflict')
            self.assertEqual(self.cli()['used'], 1)
            return job('validating', proxies_removed=None, proxies_added=None, reason='')

        self.queue.extend([PLAN, ROW, during_post, job('processing'), job(), fixture.page(PAIR)])
        submitted = self.invoke(*self.submit)
        self.assertTrue(submitted['provider_confirmed'])
        self.assertEqual(submitted['provider_changes'], 1)
        self.invoke(*self.submit, error='revision_conflict')
        self.assertEqual(self.invoke('--webshare-status', submitted['code']), submitted)
        self.assertEqual(len(self.live), 1)
        self.now += 60
        rows = [fixture.row(i, host=f'11.22.33.{90 if i == 2 else i}') for i in range(1, 5)]
        self.account.pages.append(fixture.page(*rows))
        with patch.object(httpx, 'Client', self.original_client):
            self.account.call('refresh')
        self.choose({'recorded': submitted})
        self.check_new()
        report = self.reconcile()
        self.assertTrue(report['provider_confirmed'])
        result = self.reconcile('--confirm-replacement', '--revision', report['revision'])
        self.assertEqual(result['state'], 'operator_matched')
        history = self.cli('--follow-up')
        self.assertTrue(history['rows'][0]['receipt']['provider_confirmed'])
        self.assertEqual(history['used'], 1)
        self.account.redacted(self.account.desk.path.read_bytes())

    def test_no_dry_run_no_valid_approval_or_duplicate_flags(self):
        self.cli('--webshare-prepare', *self.selection, error='preview_required')
        self.cli('--webshare-submit', '1' * 64, *self.selection, error='preview_required')
        for args in (['--webshare-prepare', '--webshare-prepare'], ['--webshare-submit', ''],
                     ['--webshare-submit', '1' * 64, '--dry-run'], ['--webshare-status', 'abcd'],
                     ['--webshare-submit', '1' * 64, '--webshare-prepare']):
            self.cli(*args, *self.selection, error='invalid_arguments')
        self.assertFalse(self.calls)
        self.prepare()
        self.queue.extend([PLAN, ROW])
        self.cli('--webshare-submit', self.offline['revision'], *self.selection, error='approval_conflict')
        self.assertFalse(self.live)

    def test_reject_paid_extras_bad_balances_plan_changes_and_healthy_ip(self):
        self.prepare()
        for change in ({'proxy_type': 'free'}, {'monthly_price': None}, {'monthly_price': True},
                       {'proxy_replacements_total': 11, 'proxy_replacements_used': 10},
                       {'proxy_replacements_used': True}, {'proxy_replacements_used': 8}):
            self.queue.extend([dict(PLAN, **change), ROW])
            self.invoke(*self.submit, error='included_quota_unverified')
        self.queue.extend([dict(PLAN, proxy_replacements_available=2, proxy_replacements_used=8), ROW])
        self.invoke(*self.submit, error='approval_conflict')
        self.queue.extend([PLAN, preview.inventory()])
        self.invoke(*self.submit, error='provider_failure_unconfirmed')
        self.assertEqual(self.cli(), self.offline)
        self.assertFalse(self.live)

    def test_preview_changed_in_flight_rolls_back_the_reservation(self):
        self.prepare()

        def changed():
            self.conn.execute('UPDATE provider_webshare_preview SET request_id=request_id+1')
            return ROW

        self.queue.extend([PLAN, changed])
        self.invoke(*self.submit, error='preview_required')
        self.assertEqual(self.cli(), self.offline)
        self.assertFalse(self.live)

    def test_provider_pause_and_denial_prevent_submission(self):
        self.prepare()
        self.queue.append(httpx.Response(403))
        self.invoke(*self.submit, error='provider_denied')
        self.queue.extend([PLAN, httpx.Response(429)])
        self.invoke(*self.submit, error='provider_rate')
        self.invoke(*self.submit, error='provider_rate')
        self.assertFalse(self.live)

    def test_wrong_job_in_post_reply_leaves_unknown_marker(self):
        self.prepare()
        self.queue.extend([PLAN, ROW, job(dry_run=True, id=preview.JOB)])
        result = self.invoke(*self.submit, error='submission_unknown')
        self.invoke('--webshare-status', result['code'], error='submission_unknown')
        self.assertEqual(len(self.live), 1)

    def test_service_block_during_recheck_cancels_the_approval(self):
        self.prepare()

        def blocked():
            self.now += 1
            self.event(1, 0, 'verification_required')
            return ROW

        self.queue.extend([PLAN, blocked])
        self.invoke(*self.submit, error='revision_conflict')
        self.assertEqual(self.cli()['used'], 0)
        self.assertFalse(self.live)

    def test_lost_post_reply_is_unknown_and_never_resent(self):
        self.prepare()
        self.queue.extend([PLAN, ROW, httpx.ReadTimeout(fixture.TOKEN)])
        result = self.invoke(*self.submit, error='submission_unknown')
        self.assertIsNone(result['provider_changes'])
        self.invoke(*self.submit, error='revision_conflict')
        self.assertEqual(self.invoke('--webshare-status', result['code'], error='submission_unknown'), result)
        self.assertEqual(self.cli()['rows'][1]['state'], 'already_submitted')
        self.assertEqual(self.cli('--follow-up')['rows'][0]['webshare_state'], 'unknown')
        self.assertEqual(len(self.live), 1)

    def test_known_id_recovery_verifies_pair_with_get_only(self):
        self.prepare()
        self.queue.extend([PLAN, ROW, job('processing'), httpx.ReadError(fixture.PASSWORD)])
        result = self.invoke(*self.submit, error='submission_pending')
        status = ['--webshare-status', result['code']]
        for reply in (job(id=ACTUAL+1), job(dry_run=True), job(proxies_removed=True),
                      job(reason='auto_invalidated'), job(to_replace={})):
            self.queue.append(reply)
            self.invoke(*status, error='submission_mismatch')
        self.queue.extend([job(), fixture.page(dict(PAIR, proxy_port=8501))])
        self.invoke(*status, error='replacement_unverified')
        self.queue.append(fixture.page(PAIR))
        self.assertEqual(self.invoke(*status)['state'], 'completed')
        self.assertEqual(len(self.live), 1)

    def test_completed_job_cannot_authorize_an_unrelated_synced_endpoint(self):
        self.prepare()
        self.queue.extend([PLAN, ROW, job(), fixture.page(dict(PAIR, replaced_with_port=9999))])
        result = self.invoke(*self.submit)
        self.now += 60
        rows = [fixture.row(i, host=f'11.22.33.{90 if i == 2 else i}') for i in range(1, 5)]
        self.account.pages.append(fixture.page(*rows))
        with patch.object(httpx, 'Client', self.original_client):
            self.account.call('refresh')
        self.choose({'recorded': result})
        self.check_new()
        self.reconcile(error='identity_conflict')

    def test_failure_after_poll_limit_does_not_restore_slot(self):
        self.prepare()
        self.queue.extend([PLAN, ROW] + [job('processing')] * (online._POLLS + 1))
        result = self.invoke(*self.submit, error='submission_pending')
        self.queue.append(job('failed', error='secret-canary', error_code='not_enough_replacements_in_subscription'))
        self.invoke('--webshare-status', result['code'], error='submission_failed')
        self.invoke('--webshare-status', result['code'], error='submission_failed')
        self.assertEqual(self.cli()['used'], 1)
        self.assertEqual(len(self.live), 1)
