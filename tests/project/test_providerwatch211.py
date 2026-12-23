"""Recover a queued, lost Webshare reply through the CLI and a memory vault."""
from datetime import datetime, timezone
import unittest
from unittest.mock import patch

import httpx

from tests.project import test_chargelimit204 as queue_cli
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.providers import test_provider_replacement194 as single
from tests.proxies.own import test_provider_sync as fixture


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat()


class LostReply(unittest.TestCase):
    setUp = queue_cli.Queue.setUp
    cli = queue_cli.Queue.cli
    invoke = queue_cli.Queue.invoke
    event = queue_cli.Queue.event
    series = queue_cli.Queue.series
    select = queue_cli.Queue.select
    prepare = queue_cli.Queue.prepare
    choose = single.Submission.choose
    check_new = single.Submission.check_new
    reconcile = single.Submission.reconcile
    read = single.Submission.read

    def response(self, request):
        if request.method == 'GET' and '/proxy/replace/' in request.url.path:
            self.assertEqual(request.url.path, f"/api/v3/proxy/replace/{self.job['id']}/")
            self.assertEqual(dict(request.url.params), {'plan_id': str(preview.PLAN)})
        return queue_cli.Queue.response(self, request)

    def lose(self):
        self.prepare()
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout(fixture.TOKEN)])
        result = self.invoke(*self.submit, error='submission_unknown')
        self.code = result['code']
        self.recover = ['--webshare-recover', self.code, str(self.job['id'])]
        self.after = dict(self.plan, proxy_replacements_available=self.plan['proxy_replacements_available'] - 1,
                          proxy_replacements_used=self.plan['proxy_replacements_used'] + 1)
        self.detail = dict(self.job, plan_id=preview.PLAN, created_at=stamp(self.now + 1),
                           completed_at=stamp(self.now + 10))
        self.replaced = fixture.page(dict(self.pair, proxy_list_replacement=self.job['id']))
        self.account.desk.close()
        self.account.restart()
        self.calls.clear()
        self.vault.reset_mock()
        self.assertEqual(self.invoke(*self.base)['state'], 'stopped')

    def sync(self, *changed):
        self.now += 60
        rows = [fixture.row(i, host=f'11.22.33.{90 + i if i in changed else i}') for i in range(1, 5)]
        self.account.pages.append(fixture.page(*rows))
        with patch.object(httpx, 'Client', self.original_client):
            self.account.call('refresh')
        self.conn = self.account.desk._db['system']

    def test_last_slot_after_two_changes_and_restart_then_match_once(self):
        queue_cli.Queue.complete(self)
        self.select(2, 1)
        self.lose()
        self.sync(3, 2)
        self.queue.extend([self.after, self.detail, self.replaced])
        saved = self.invoke(*self.recover)
        self.assertEqual((saved['state'], saved['provider_confirmed'], saved['code']), ('completed', True, self.code))
        self.assertEqual(self.invoke('--webshare-status', self.code), saved)
        self.assertEqual(self.invoke(*self.base)['state'], 'completed')
        self.invoke(*self.submit, error='queue_out_of_order')
        self.invoke(*self.recover, error='queue_conflict')
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 3)
        self.assertEqual(self.live, ['11.22.33.3', '11.22.33.2'])
        self.choose({'recorded': saved}, suffix=92)
        self.assertEqual(self.reconcile()['state'], 'checks_required')
        self.check_new()
        report = self.reconcile()
        self.assertTrue(report['provider_confirmed'])
        self.reconcile('--confirm-replacement', '--revision', report['revision'])
        follow = self.cli('--follow-up')
        self.assertEqual((follow['used'], follow['remaining']), (2, 0))
        self.account.redacted(self.account.desk.path.read_bytes())

    def test_refuse_unrelated_flags_missing_stale_or_different_connection_before_get(self):
        self.lose()
        for args in (self.recover + self.recover, self.recover + ['--plan-id', '1'],
                     self.recover + ['--confirm-zero-cost'], self.recover + ['--policy', str(self.file)],
                     self.recover + ['--webshare-status', self.code], self.recover[:2] + ['01']):
            self.invoke(*args, error='invalid_arguments')
        self.invoke(*self.recover, error='sync_required')
        self.sync()
        self.invoke(*self.recover, error='original_present')
        self.sync(3)
        self.now += 901
        self.invoke(*self.recover, error='sync_required')
        self.sync(3)
        self.conn.execute("UPDATE provider_account SET failure='provider_reduced'")
        self.invoke(*self.recover, error='account_unavailable')
        self.conn.execute("UPDATE provider_account SET failure='', ref=?", ('sec_' + '0' * 32,))
        self.invoke(*self.recover, error='account_changed')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_list_change_alone_or_inconsistent_history_never_unlocks_queue(self):
        self.lose()
        self.sync(3)
        self.assertEqual(self.cli('--follow-up')['rows'][0]['state'], 'missing')
        self.choose({'recorded': {'code': self.code}}, suffix=93)
        self.check_new()
        self.reconcile(error='submission_unconfirmed')
        self.queue.append(self.plan)
        self.invoke(*self.recover, error='queue_plan_changed')
        for change in (dict(id=999), dict(plan_id=999), dict(dry_run=True), dict(created_at=None),
                       dict(created_at=stamp(self.now - 100)), dict(completed_at=stamp(self.now + 1))):
            self.queue.extend([self.after, dict(self.detail, **change)])
            self.invoke(*self.recover, error='submission_mismatch')
        for pair in (fixture.page(), fixture.page(self.pair, self.pair),
                     fixture.page(dict(self.pair, proxy_list_replacement=1)),
                     fixture.page(dict(self.pair, replaced_with_port=9999)),
                     fixture.page(dict(self.pair, replaced_with='11.22.33.98'))):
            self.queue.extend([self.after, self.detail, pair])
            self.invoke(*self.recover, error='replacement_unverified')
        self.queue.extend([self.after, self.detail, httpx.ReadTimeout(fixture.TOKEN)])
        self.invoke(*self.recover, error='preview_timeout')
        self.invoke('--webshare-status', self.code, error='submission_unknown')
        self.assertEqual(self.invoke(*self.base)['state'], 'stopped')
        self.assertEqual(self.live, ['11.22.33.3'])
        self.assertEqual({method for method, _ in self.calls}, {'GET'})

    def test_refresh_in_flight_discards_job_id_until_fresh_verification(self):
        self.lose()
        self.sync(3)

        def refreshed():
            self.sync(3)
            return self.replaced

        self.queue.extend([self.after, self.detail, refreshed])
        self.invoke(*self.recover, error='submission_conflict')
        self.invoke('--webshare-status', self.code, error='submission_unknown')
        self.queue.extend([self.after, self.detail, self.replaced])
        self.assertTrue(self.invoke(*self.recover)['provider_confirmed'])
        self.assertEqual(self.cli('--follow-up')['used'], 1)
        self.assertEqual(self.live, ['11.22.33.3'])
        self.assertEqual([method for method, _ in self.calls], ['GET'] * 6)
