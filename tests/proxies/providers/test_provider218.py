"""Standalone Webshare recovery shares the queue's checks, never its position."""
import unittest

import httpx

from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.proxies.providers import test_provider_preview176 as preview, test_provider_replacement194 as single
from tests.proxies.own import test_provider_sync as fixture
from tests.project import test_providerwatch211 as queued


class SingleRecovery(unittest.TestCase):
    setUp = single.Submission.setUp
    cli = single.Submission.cli
    invoke = single.Submission.invoke
    event = single.Submission.event
    series = single.Submission.series
    prepare = single.Submission.prepare
    response = single.Submission.response
    sync = queued.LostReply.sync
    choose = single.Submission.choose
    check_new = single.Submission.check_new
    reconcile = single.Submission.reconcile
    read = single.Submission.read

    def lose(self):
        self.prepare()
        self.queue.extend([single.PLAN, single.ROW, httpx.ReadError('lost reply')])
        self.code = self.invoke(*self.submit, error='submission_unknown')['code']
        self.status = ['--webshare-status', self.code]
        self.recover = ['--webshare-recover', self.code, str(single.ACTUAL)]
        self.plan = dict(single.PLAN, proxy_replacements_used=10, proxy_replacements_available=0)
        self.detail = single.job(plan_id=preview.PLAN, created_at=queued.stamp(self.now + 1),
                                 completed_at=queued.stamp(self.now + 2))
        self.pair = dict(single.PAIR, replaced_with='11.22.33.92', proxy_list_replacement=single.ACTUAL)
        self.account.desk.close()
        self.account.restart()
        self.calls.clear()
        self.vault.reset_mock()

    def test_journal_write_failure_rolls_back_slot_before_post(self):
        self.prepare()
        self.conn.execute(online._QUEUE)
        self.conn.execute("""CREATE TRIGGER deny_insert BEFORE INSERT ON provider_webshare_queue
            BEGIN SELECT RAISE(ABORT, 'recovery metadata write failed'); END""")
        self.queue.extend([single.PLAN, single.ROW])
        self.invoke(*self.submit, error='unavailable')
        self.assertEqual(self.cli(), self.offline)
        self.assertEqual(self.cli('--follow-up')['rows'], [])
        self.assertFalse(self.live)

    def test_last_slot_lost_reply_sync_get_only_restart_and_match(self):
        self.lose()
        self.invoke(*self.submit, error='revision_conflict')
        self.invoke(*self.status, error='submission_unknown')
        self.invoke(*self.recover, error='sync_required')
        self.assertFalse(self.calls)
        self.sync(2)
        self.queue.extend([self.plan, self.detail, fixture.page(self.pair)])
        result = self.invoke(*self.recover)
        self.assertTrue(result['provider_confirmed'])
        self.account.desk.close()
        self.account.restart()
        self.conn = self.account.desk._db['system']
        self.assertEqual(self.invoke(*self.status), result)
        self.invoke(*self.recover, error='queue_conflict')
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 3)
        self.assertEqual(len(self.live), 1)
        self.choose({'recorded': result}, suffix=92)
        self.check_new()
        report = self.reconcile()
        self.assertTrue(report['provider_confirmed'])
        self.reconcile('--confirm-replacement', '--revision', report['revision'])
        follow = self.cli('--follow-up')
        self.assertEqual((follow['used'], follow['remaining']), (1, 1))
        self.account.redacted(self.account.desk.path.read_bytes())

    def test_changed_terms_time_pair_or_owner_cannot_confirm(self):
        self.lose()
        self.sync(2)
        for plan in [single.PLAN, dict(self.plan, monthly_price=10.01)]:
            self.queue.append(plan)
            self.invoke(*self.recover, error='queue_plan_changed')
        self.queue.extend([self.plan, dict(self.detail, created_at=queued.stamp(self.now - 70))])
        self.invoke(*self.recover, error='submission_mismatch')
        for change in (dict(proxy_port=1), dict(replaced_with_port=2), dict(proxy_list_replacement=42),
                       dict(replaced_with='11.22.33.94')):
            self.queue.extend([self.plan, self.detail, fixture.page(dict(self.pair, **change))])
            self.invoke(*self.recover, error='replacement_unverified')

        def reconnect():
            self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0' * 32,))
            return fixture.page(self.pair)

        self.queue.extend([self.plan, self.detail, reconnect])
        self.invoke(*self.recover, error='account_changed')
        self.vault.reset_mock()
        self.invoke(*self.recover, error='account_changed')
        self.invoke(*self.status, error='submission_unknown')
        self.vault.assert_not_called()
        self.assertEqual({method for method, _ in self.calls}, {'GET'})
        self.assertEqual(len(self.live), 1)

    def test_no_bypass_by_new_review_and_no_inference_for_legacy_reservation(self):
        self.lose()
        self.conn = self.account.desk._db['system']
        del self.policy['static'][0]
        current = self.cli()
        self.assertEqual(current['rows'][1]['state'], 'review')
        self.cli('--webshare-prepare', '--item', '2', '--plan-id', str(preview.PLAN),
                 '--revision', current['revision'], error='queue_pending')
        self.conn.execute('DELETE FROM provider_webshare_queue')
        self.sync(2)
        self.invoke(*self.recover, error='queue_conflict')
        self.invoke(*self.status, error='submission_unknown')
        self.assertEqual(self.cli('--follow-up')['used'], 1)
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
