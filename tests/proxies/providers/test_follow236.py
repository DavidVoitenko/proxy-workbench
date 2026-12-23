"""Batch follow-up through the owner CLI. Only a synthetic log and GET fixtures."""
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.proxies.providers import test_provider_preview176 as preview, test_provider_replacement194 as single
from tests.proxies.own import test_provider_sync as fixture
from tests.project import test_providerwatch211 as queued


class FollowBatch(unittest.TestCase):
    cli = single.Submission.cli
    invoke = single.Submission.invoke
    event = single.Submission.event
    series = single.Submission.series
    sync = queued.LostReply.sync
    read = single.Submission.read
    choose = single.Submission.choose
    reconcile = single.Submission.reconcile
    check_new = single.Submission.check_new

    def setUp(self):
        single.Submission.setUp(self)
        self.policy['static'].pop(0)
        self.codes, self.jobs, self.pairs = {}, {}, {}
        # Use actual decisions and inventory snapshots, with pending jobs on
        # two distinct plans. No submit or estimate is needed, even in setup.
        report = self.cli()
        for i in (2, 3):
            revision = report['revision']
            report = self.cli('--record', 'submitted', '--item', str(i - 1), '--revision', revision)
            self.codes[i] = report['recorded']['code']
            old = f'11.22.33.{i}'
            target = dict(preview.BODY['to_replace'], ip_addresses=[old])
            self.jobs[i] = single.job(id=200+i, plan_id=300+i, to_replace=target)
            self.pairs[i] = dict(single.PAIR, proxy=old, replaced_with=f'11.22.33.{90+i}',
                                 proxy_list_replacement=200+i)
            self.conn.execute(online._PAUSE)
            self.conn.execute(online._JOBS)
            self.conn.execute(online._QUEUE)
            self.conn.execute("""INSERT INTO provider_webshare_job
                VALUES(?,?,?,?,?,?,?,?,NULL,'processing')""",
                (revision, online._digest(i), 300+i, 100+i, 1, online._digest(dict(single.BODY, to_replace=target)),
                 8500, 200+i))
            self.conn.execute('INSERT INTO provider_webshare_queue VALUES(?,?,?,?,?)',
                              (online._single_key(300+i, revision, i-1), 0, revision, report['revision'],
                               online._digest(['terms', i])))
        self.flag = '--webshare-status-batch'
        self.batch = [self.flag, ','.join(self.codes.values())]

    def response(self, request):
        self.assertEqual((request.method, request.content, request.url.host), ('GET', b'', 'proxy.webshare.io'))
        self.assertEqual(request.headers['authorization'], 'Token ' + fixture.TOKEN)
        path = request.url.path
        if path == '/api/v2/proxy/list/replaced/':
            i = int(request.url.params['proxy_list_replacement']) - 200
            self.assertEqual(dict(request.url.params), {'proxy_list_replacement': str(200+i)})
            self.calls.append(('pair', i))
        else:
            i = int(request.url.params['plan_id']) - 300
            self.assertEqual(dict(request.url.params), {'plan_id': str(300+i)})
            self.assertEqual(path, f'/api/v3/proxy/replace/{200+i}/')
            self.calls.append(('job', i))
        self.assertIn(i, (2, 3))
        self.assertTrue(self.queue, 'unexpected GET')
        reply = self.queue.pop(0)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        return reply if isinstance(reply, httpx.Response) else httpx.Response(200, json=reply)

    def ready(self, i):
        self.queue.extend([self.jobs[i], fixture.page(self.pairs[i])])

    def restart(self):
        self.account.desk.close()
        self.account.restart()
        self.conn = self.account.desk._db['system']
        self.calls.clear()
        self.vault.reset_mock()

    def test_reordered_codes_coalesced_restart_and_explicit_receipts(self):
        self.sync(2, 3)
        self.ready(3)
        self.ready(2)
        args = [self.flag, ','.join(self.codes[i] for i in (3, 2, 3))]
        result = self.invoke(*args)
        self.assertEqual(self.calls, [('job', 3), ('pair', 3), ('job', 2), ('pair', 2)])
        self.sleep.assert_not_called()
        self.assertEqual((result['provider_changes'], result['matched']), (0, 2))
        self.assertEqual([r['code'] for r in result['rows']], [self.codes[3], self.codes[2]])
        for row in result['rows']:
            self.assertEqual(row['synced_entry']['identity'], 'retained')
            self.assertEqual(row['synced_entry']['removed_addresses'], 2)
        self.restart()
        self.assertEqual(self.invoke(*args), result)
        self.vault.assert_not_called()
        follow = self.cli('--follow-up')
        self.assertEqual((follow['used'], follow['remaining']), (2, 0))
        self.assertFalse(any('receipt' in row for row in follow['rows']))
        for i in (2, 3):
            original = {'recorded': {'code': self.codes[i]}}
            self.choose(original, suffix=95-i)
            self.reconcile(error='identity_conflict')
            self.choose(original, suffix=90+i)
            self.check_new()
            report = self.reconcile()
            self.reconcile('--confirm-replacement', '--revision', report['revision'])
        self.assertEqual(self.invoke(*args), result)
        self.assertFalse(self.calls)

    def test_lost_read_persists_first_result_and_resumes_pair_only(self):
        self.sync(2, 3)
        self.ready(2)
        self.queue.extend([self.jobs[3], httpx.ReadTimeout(fixture.TOKEN)])
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual(result['matched'], 1)
        self.assertEqual([r['state'] for r in result['rows']], ['completed', 'verifying'])
        self.restart()
        self.queue.append(fixture.page(self.pairs[3]))
        self.assertEqual(self.invoke(*self.batch)['matched'], 2)
        self.assertEqual(self.calls, [('pair', 3)])

    def test_two_new_provider_row_ids_in_reverse_order_require_the_exact_port(self):
        self.now += 60
        self.account.pages.append(fixture.page(
            fixture.row(1, host='11.22.33.1'), fixture.row(91, host='11.22.33.93'),
            dict(fixture.row(92, host='11.22.33.92'), port=8700), fixture.row(4, host='11.22.33.4')))
        with patch.object(httpx, 'Client', self.original_client):
            self.account.call('refresh')
        self.ready(2)
        self.ready(3)
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual(result['rows'][0]['error'], 'replacement_unverified')
        self.assertEqual(result['rows'][1]['synced_entry']['identity'], 'new')
        self.queue.append(fixture.page(dict(self.pairs[2], replaced_with_port=8700)))
        result = self.invoke(*self.batch)
        self.assertEqual([r['synced_entry']['identity'] for r in result['rows']], ['new', 'new'])

    def test_unknown_id_and_in_progress_never_retry_or_guess_from_inventory(self):
        self.conn.execute("UPDATE provider_webshare_job SET state='unknown',request_id=NULL WHERE request_id=202")
        self.sync(2, 3)
        self.queue.append(dict(self.jobs[3], state='processing'))
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['error'] for r in result['rows']], ['submission_unknown', 'submission_pending'])
        self.assertEqual(self.calls, [('job', 3)])
        self.restart()
        self.ready(3)
        self.assertEqual(self.invoke(*self.batch, error='batch_incomplete')['matched'], 1)
        self.assertEqual(self.calls, [('job', 3), ('pair', 3)])
        self.assertEqual(self.cli('--follow-up')['used'], 2)

    def test_no_sync_yet_then_crossed_or_ambiguous_pairs(self):
        self.queue.extend(self.jobs.values())
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['error'] for r in result['rows']], ['sync_required'] * 2)
        self.sync(2, 3)
        self.calls.clear()
        for pair in (dict(self.pairs[2], replaced_with='11.22.33.93'),
                     dict(self.pairs[2], replaced_with_port=9000),
                     dict(self.pairs[2], proxy_port=9000),
                     dict(self.pairs[2], proxy_list_replacement=203),
                     dict(self.pairs[2], plan_id=303)):
            self.queue.extend([fixture.page(pair), fixture.page(self.pairs[3], self.pairs[3])])
            result = self.invoke(*self.batch, error='batch_incomplete')
            self.assertEqual([r['state'] for r in result['rows']], ['verifying'] * 2)
            self.assertEqual(result['matched'], 0)
        self.queue.extend([fixture.page(self.pairs[2]), fixture.page(dict(self.pairs[3], replaced_with='11.22.33.92'))])
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['error'] for r in result['rows']], ['ambiguous_address'] * 2)
        self.assertEqual(set(self.calls), {('pair', 2), ('pair', 3)})

    def test_bad_code_conflicting_modes_and_unrelated_decision_before_network(self):
        for args in (self.batch + self.batch, self.batch + ['--webshare-submit', 'a'*64],
                     self.batch + ['--plan-id', '302'], self.batch + ['--policy', str(self.file)],
                     self.batch + ['--webshare-queue', '1,2'], [self.flag, ''], [self.flag, 'abc'],
                     [self.flag, ','.join([self.codes[2]] * 11)]):
            self.invoke(*args, error='invalid_arguments')
        self.invoke(self.flag, self.codes[2] + ',000000000000', error='request_not_found')
        self.conn.execute('DELETE FROM provider_webshare_queue WHERE review='
                          '(SELECT review FROM provider_webshare_job WHERE request_id=203)')
        self.conn.execute('DELETE FROM provider_webshare_job WHERE request_id=203')
        self.invoke(*self.batch, error='request_not_found')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_account_or_reservation_changes_in_flight(self):
        self.sync(2, 3)

        def changed():
            self.conn.execute("UPDATE provider_webshare_queue SET terms=? WHERE review="
                              "(SELECT review FROM provider_webshare_job WHERE request_id=202)", ('a'*64,))
            return self.jobs[2]

        def reconnect():
            self.conn.execute('UPDATE provider_account SET ref=?', ('sec_' + '0'*32,))
            return fixture.page(self.pairs[3])

        self.queue.extend([changed, self.jobs[3], reconnect])
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['error'] for r in result['rows']], ['submission_conflict', 'account_changed'])
        self.assertEqual(result['matched'], 0)
        self.restart()
        self.invoke(*self.batch, error='account_changed')
        self.assertFalse(self.calls)
        self.vault.assert_not_called()

    def test_invalid_job_and_rate_pause_survive_restart(self):
        self.sync(2, 3)
        self.queue.extend([dict(self.jobs[2], plan_id=303), httpx.Response(429)])
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['error'] for r in result['rows']], ['submission_mismatch', 'provider_rate'])
        self.restart()
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['error'] for r in result['rows']], ['provider_rate'] * 2)
        self.assertFalse(self.calls)
        self.vault.assert_not_called()

    def test_changed_entry_revision_during_last_read_prevents_both_confirmations(self):
        self.sync(2, 3)
        self.choose({'recorded': {'code': self.codes[2]}}, suffix=92)

        def rotate():
            self.conn.execute('UPDATE personal SET revision=revision+1 WHERE id=?',
                              (self.match['replacement']['id'],))
            return fixture.page(self.pairs[3])

        self.ready(2)
        self.queue.extend([self.jobs[3], rotate])
        self.invoke(*self.batch, error='inventory_conflict')
        self.restart()
        self.assertEqual([row['webshare_state'] for row in self.cli('--follow-up')['rows']], ['verifying'] * 2)
        self.assertFalse(self.calls)

    def test_lost_first_job_read_does_not_prevent_second_and_failure_is_final(self):
        self.sync(2, 3)
        self.queue.append(httpx.ReadError('secret-canary'))
        self.ready(3)
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual([r['state'] for r in result['rows']], ['processing', 'completed'])
        self.restart()
        self.queue.append(dict(self.jobs[2], state='failed', error='secret-canary'))
        result = self.invoke(*self.batch, error='batch_incomplete')
        self.assertEqual(result['rows'][0]['error'], 'submission_failed')
        self.assertEqual(self.invoke(*self.batch, error='batch_incomplete'), result)
        self.assertEqual(self.calls, [('job', 2)])
