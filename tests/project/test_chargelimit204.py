"""Ordered CLI approvals against a synthetic system vault and MockTransport."""
import json
import unittest

import httpx

from tests.proxies.own import test_policy200 as proposals
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.providers import test_provider_replacement194 as single
from tests.proxies.own import test_provider_sync as fixture


class Queue(unittest.TestCase):
    cli = single.Submission.cli
    invoke = single.Submission.invoke
    event = single.Submission.event
    series = single.Submission.series

    def setUp(self):
        single.Submission.setUp(self)
        self.now += 18000
        self.policy.update(proposal_hours=1)
        proposals.ProposalBatch.sustained(self)
        review = self.cli()
        self.assertEqual(review['proposals'], [2, 3])
        self.base = ['--policy', str(self.file), '--plan-id', str(preview.PLAN),
                     '--revision', review['revision'], '--webshare-queue', '3,2']
        self.select(3, 2)

    def select(self, item, balance):
        self.plan = dict(single.PLAN, proxy_replacements_available=balance, proxy_replacements_used=10-balance)
        self.ip = f'11.22.33.{item}'
        self.inventory = fixture.page(dict(fixture.row(item, host=self.ip), valid=False))
        self.args = ['--item', str(item)]
        self.target = dict(preview.BODY['to_replace'], ip_addresses=[self.ip])
        self.estimate = preview.job('validated', id=100+item, to_replace=self.target)
        self.job = single.job(id=200+item, to_replace=self.target)
        self.pair = dict(single.PAIR, proxy=self.ip, replaced_with=f'11.22.33.{90+item}')

    def response(self, request):
        self.assertEqual(request.headers['authorization'], 'Token ' + fixture.TOKEN)
        self.assertEqual(request.url.host, 'proxy.webshare.io')
        self.calls.append((request.method, request.url.path))
        if request.method == 'POST':
            self.assertEqual(request.url.path, '/api/v3/proxy/replace/')
            body = json.loads(request.content)
            self.assertEqual(body, dict(preview.BODY, to_replace=self.target, dry_run=body['dry_run']))
            if not body['dry_run']:
                self.live.append(self.ip)
        else:
            self.assertEqual(request.method, 'GET')
        if request.url.path.endswith('replaced/'):
            self.assertEqual(dict(request.url.params), {'proxy_list_replacement': str(self.job['id'])})
        elif request.url.path.endswith('/proxy/list/'):
            self.assertEqual(request.url.params['proxy_address'], self.ip)
        self.assertTrue(self.queue, 'unexpected request')
        reply = self.queue.pop(0)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(200, json=reply)

    def prepare(self):
        self.queue.extend([self.plan, self.inventory, self.estimate])
        self.invoke(*self.base, *self.args, '--webshare-preview')
        self.queue.extend([self.plan, self.inventory])
        approval = self.invoke(*self.base, *self.args, '--webshare-prepare')
        self.assertEqual(approval['queue_order'], [3, 2])
        self.assertEqual(approval['revision'], self.base[5])
        self.assertEqual(approval['estimated_additional_cost_usd'], 0)
        self.assertFalse(approval['provider_price_quote'])
        self.submit = [*self.base, *self.args, '--webshare-submit', approval['approval'], '--confirm-zero-cost']

    def complete(self):
        self.prepare()
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        result = self.invoke(*self.submit)
        self.assertTrue(result['provider_confirmed'])
        return result

    def test_explicit_order_and_one_approval_per_address(self):
        self.assertEqual(self.invoke(*self.base)['next_item'], 3)
        for order, reason in [('2,2', 'invalid_arguments'), ('3,1', 'not_eligible'), ('', 'invalid_arguments')]:
            self.invoke(*self.base[:-1], order, error=reason)
        self.invoke(*self.base, '--item', '2', '--webshare-preview', error='queue_out_of_order')
        self.assertFalse(self.calls)
        first = self.complete()
        self.invoke(*self.submit, error='queue_out_of_order')
        self.invoke(*self.base[:-1], '2,3', error='revision_conflict')
        self.assertEqual(self.invoke(*self.base)['next_item'], 2)
        self.select(2, 1)
        second = self.complete()
        report = self.invoke(*self.base)
        self.assertEqual(report['state'], 'completed')
        self.assertEqual([x['code'] for x in report['history']], [first['code'], second['code']])
        self.assertEqual(self.live, ['11.22.33.3', '11.22.33.2'])
        self.assertEqual(self.cli()['used'], 2)
        self.account.redacted(self.account.desk.path.read_bytes())

    def test_reject_billing_ambiguity_order_swap_and_midflight_block(self):
        self.queue.extend([single.PLAN, self.inventory])
        self.invoke(*self.base, *self.args, '--webshare-preview', error='provider_limit')
        self.prepare()
        self.invoke(*self.submit[:-1], error='invalid_arguments')
        changed = self.submit.copy()
        changed[7] = '3'
        self.queue.extend([self.plan, self.inventory])
        self.invoke(*changed, error='preview_required')
        for change, error in [({'additional_cost_usd': 1}, 'cost_unconfirmed'),
                              ({'monthly_price': 9}, 'preview_required')]:
            self.queue.extend([dict(self.plan, **change), self.inventory])
            self.invoke(*self.submit, error=error)

        def changed_check():
            self.now += 1
            self.event(2, 0, 'forbidden')
            return self.inventory

        self.queue.extend([self.plan, changed_check])
        self.invoke(*self.submit, error='revision_conflict')
        self.assertEqual(self.cli()['used'], 0)
        self.assertFalse(self.live)

    def test_provider_and_policy_must_still_match_before_second(self):
        self.complete()
        self.select(2, 1)
        for plan in [dict(self.plan, monthly_price=10.01),
                     dict(self.plan, proxy_replacements_available=2, proxy_replacements_used=8)]:
            self.queue.extend([plan, self.inventory])
            self.invoke(*self.base, *self.args, '--webshare-preview', error='queue_plan_changed')
        self.queue.extend([self.plan, self.inventory, dict(self.estimate, replacement_fee=0.25)])
        self.invoke(*self.base, *self.args, '--webshare-preview', error='cost_unconfirmed')
        self.policy.update(proposal_hours=2)
        self.cli()
        self.invoke(*self.base, error='revision_conflict')
        self.assertEqual(len(self.live), 1)

    def test_lost_reply_without_job_id_stops_both_replay_and_advance(self):
        self.prepare()
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout(fixture.TOKEN)])
        result = self.invoke(*self.submit, error='submission_unknown')
        self.assertEqual(self.invoke(*self.base)['state'], 'stopped')
        self.invoke('--webshare-status', result['code'], error='submission_unknown')
        self.invoke(*self.base[:5], self.cli()['revision'], '--webshare-queue', '2', error='queue_pending')
        self.invoke(*self.submit, error='queue_out_of_order')
        self.invoke(*self.base, '--item', '2', '--webshare-preview', error='queue_out_of_order')
        self.assertEqual(len(self.live), 1)

    def test_interrupted_poll_needs_verified_pair_and_only_gets_to_resume(self):
        self.prepare()
        self.queue.extend([self.plan, self.inventory, dict(self.job, state='processing'), httpx.ReadTimeout('lost')])
        self.invoke(*self.submit, error='submission_pending')
        report = self.invoke(*self.base)
        self.assertIsNone(report['next_item'])
        status = ['--webshare-status', report['history'][0]['code']]
        self.calls.clear()
        self.queue.extend([self.job, fixture.page(dict(self.pair, replaced_with=preview.IP))])
        self.invoke(*status, error='replacement_unverified')
        self.assertIsNone(self.invoke(*self.base)['next_item'])
        self.queue.append(fixture.page(self.pair))
        self.invoke(*status)
        self.assertEqual(self.invoke(*self.base)['next_item'], 2)
        self.assertEqual({method for method, _ in self.calls}, {'GET'})
        self.assertEqual(len(self.live), 1)
