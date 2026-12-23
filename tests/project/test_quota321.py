"""Recover a lost dry-run reply through the CLI using only a synthetic vault and MockTransport."""
import unittest

import httpx

from tests.project import test_chargelimit204 as queue_cli
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture
from tests.project import test_providerwatch211 as recovery


class LostEstimate(unittest.TestCase):
    setUp = queue_cli.Queue.setUp
    cli = queue_cli.Queue.cli
    invoke = queue_cli.Queue.invoke
    event = queue_cli.Queue.event
    series = queue_cli.Queue.series
    select = queue_cli.Queue.select
    prepare = queue_cli.Queue.prepare

    def response(self, request):
        if request.method == 'GET' and '/proxy/replace/' in request.url.path:
            self.assertEqual(request.url.path, f"/api/v3/proxy/replace/{self.estimate['id']}/")
            self.assertEqual(dict(request.url.params), {'plan_id': str(preview.PLAN)})
        return queue_cli.Queue.response(self, request)

    def lose(self):
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout(fixture.TOKEN)])
        self.invoke(*self.base, *self.args, '--webshare-preview', error='preview_timeout')
        self.recover = [*self.base, *self.args, '--webshare-recover-preview', str(self.estimate['id'])]
        self.detail = dict(self.estimate, plan_id=preview.PLAN, created_at=recovery.stamp(self.now + 1))
        self.now += 2
        self.calls.clear()
        self.vault.reset_mock()

    def test_second_step_after_restart_requires_fresh_manual_approval(self):
        first = queue_cli.Queue.complete(self)
        self.select(2, 1)
        self.lose()
        self.account.desk.close()
        self.account.restart()
        report = self.invoke(*self.base)
        self.assertEqual((report['state'], report['next_item']), ('preview_unknown', None))
        self.assertEqual(report['blocked_item'], 2)
        self.assertEqual(report['history'][0]['code'], first['code'])
        for used_id in ('103', '203'):
            self.invoke(*self.recover[:-1], used_id, error='preview_conflict')
        self.invoke(*self.base, *self.args, '--webshare-preview', error='preview_unknown')
        self.queue.extend([self.plan, self.inventory, self.detail])
        result = self.invoke(*self.recover)
        self.assertEqual((result['state'], result['queue_position'], result['item']), ('validated', 2, 2))
        self.assertEqual((result['dry_run'], result['provider_changes']), (True, 0))
        self.assertNotIn('approval', result)
        self.invoke(*self.recover, error='preview_conflict')
        self.assertEqual(self.invoke(*self.base)['next_item'], 2)
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 3)
        self.assertEqual(self.live, ['11.22.33.3'])
        self.assertEqual(self.cli()['used'], 1)
        self.queue.extend([self.plan, self.inventory])
        approval = self.invoke(*self.base, *self.args, '--webshare-prepare')
        submit = [*self.base, *self.args, '--webshare-submit', approval['approval']]
        self.invoke(*submit, error='invalid_arguments')
        self.assertEqual(self.cli()['remaining'], 1)
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        self.invoke(*submit, '--confirm-zero-cost')
        self.invoke(*submit, '--confirm-zero-cost', error='queue_out_of_order')
        self.assertEqual(self.live, ['11.22.33.3', '11.22.33.2'])
        self.assertEqual(self.cli()['remaining'], 0)
        self.account.redacted(self.account.desk.path.read_bytes())

    def test_wrong_job_changed_plan_and_pending_or_lost_get_keep_marker(self):
        self.lose()
        for change in (dict(id=123), dict(plan_id=123), dict(dry_run=False), dict(to_replace={}),
                       dict(proxies_removed=2), dict(created_at=None), dict(created_at=recovery.stamp(self.now - 3)),
                       dict(created_at=recovery.stamp(self.now + 1))):
            self.queue.extend([self.plan, self.inventory, dict(self.detail, **change)])
            self.invoke(*self.recover, error='preview_mismatch')
        self.now += 60
        self.queue.extend([self.plan, self.inventory, dict(self.detail, created_at=recovery.stamp(self.now - 31))])
        self.invoke(*self.recover, error='preview_mismatch')
        self.queue.extend([dict(self.plan, monthly_price=10.01), self.inventory])
        self.invoke(*self.recover, error='preview_conflict')
        for reply, error in ((dict(self.detail, replacement_fee=1), 'cost_unconfirmed'),
                             (dict(self.detail, state='validating'), 'preview_pending'),
                             (httpx.ReadTimeout('lost'), 'preview_timeout')):
            self.queue.extend([self.plan, self.inventory, reply])
            self.invoke(*self.recover, error=error)
        self.assertEqual(self.invoke(*self.base)['state'], 'preview_unknown')
        self.queue.extend([self.plan, self.inventory, self.detail])
        self.assertEqual(self.invoke(*self.recover)['state'], 'validated')
        self.assertEqual({m for m, _ in self.calls}, {'GET'})
        self.assertEqual(self.cli()['used'], 0)

    def test_missing_or_legacy_marker_wrong_item_and_mixed_actions_never_contact_provider(self):
        self.invoke(*self.base, *self.args, '--webshare-recover-preview', '100', error='preview_conflict')
        self.lose()
        for flags in (['--webshare-recover-preview', '2'], ['--confirm-zero-cost'], ['--webshare-preview'],
                      ['--webshare-submit', '1' * 64], ['--webshare-prepare']):
            self.invoke(*self.recover, *flags, error='invalid_arguments')
        for value in ('0', '01', '-1', '1/2', '', str(2**63)):
            self.invoke(*self.recover[:-1], value, error='invalid_arguments')
        self.invoke(*self.base, '--item', '2', *self.recover[-2:], error='queue_out_of_order')
        self.conn.execute('DROP TABLE provider_webshare_preview_attempt')
        self.invoke(*self.recover, error='preview_conflict')
        self.invoke(*self.base, *self.args, '--webshare-preview', error='preview_unknown')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_local_check_changed_during_get_keeps_unknown(self):
        self.lose()

        def change():
            self.event(2, 0, 'forbidden')
            return self.detail

        self.queue.extend([self.plan, self.inventory, change])
        self.invoke(*self.recover, error='revision_conflict')
        self.assertEqual(tuple(self.conn.execute(
            'SELECT state,request_id FROM provider_webshare_preview').fetchone()), ('unknown', None))
        self.assertEqual(self.cli()['used'], 0)

    def test_racing_reply_cannot_overwrite_the_first_verified_estimate(self):
        self.lose()

        def finish_first():
            self.queue.extend([self.plan, self.inventory, self.detail])
            self.assertEqual(self.invoke(*self.recover)['state'], 'validated')
            return dict(self.detail, state='failed')

        self.queue.extend([self.plan, self.inventory, finish_first])
        self.invoke(*self.recover, error='preview_conflict')
        self.assertEqual(self.invoke(*self.base)['state'], 'ready')
        self.queue.extend([self.plan, self.inventory])
        result = self.invoke(*self.base, *self.args, '--webshare-prepare')
        self.assertEqual(result['state'], 'confirmation_required')
        self.assertEqual([m for m, _ in self.calls], ['GET'] * 8)
        self.assertEqual(self.cli()['used'], 0)

    def test_standalone_failed_estimate_is_terminal_and_cannot_authorize_queue(self):
        queued = self.base
        self.base = queued[:-2]
        self.lose()
        self.queue.extend([self.plan, self.inventory])
        self.invoke(*queued, *self.args, *self.recover[-2:], error='preview_conflict')
        self.queue.extend([self.plan, self.inventory, dict(self.detail, state='failed', error='secret-canary')])
        self.invoke(*self.recover, error='preview_failed')
        again = self.invoke(*self.base, *self.args, '--webshare-preview', error='preview_failed')
        self.assertTrue(again['cached'])
        self.invoke(*self.base, *self.args, '--webshare-prepare', error='preview_required')
        self.assertEqual({m for m, _ in self.calls}, {'GET'})
        self.assertEqual(self.cli()['used'], 0)
