"""Interleaved owner files and pinned subscriptions through the CLI, entirely offline."""
import io
import json
import os
import signal
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_node221 as clash, test_remote231 as remote


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class MixedLists(unittest.TestCase):
    prepare = remote.PrivateLists.prepare
    cli = remote.PrivateLists.cli
    apply = remote.PrivateLists.apply
    interrupt = remote.PrivateLists.interrupt

    def setUp(self):
        remote.PrivateLists.setUp(self)
        self.conf.write_bytes(self.bodies[0])
        self.paths[2].write_bytes(self.bodies[2])
        self.first = self.options[4:8]
        self.local = ['--add-conf', str(self.paths[2])]
        self.last = self.options[-4:]
        self.options = self.first + self.local + self.last
        self.get = self.enterContext(patch.object(corporate_pac_fetch, 'download', side_effect=self.download))

    def download(self, host, resource, limit):
        i = self.resources.index(resource)
        self.assertIn(i, (1, 3))
        self.assertEqual(host, self.hosts[i])
        self.assertEqual(limit, 16384 - self.conf.stat().st_size - self.paths[2].stat().st_size
                         - (len(self.bodies[1]) if i == 3 else 0))
        return self.bodies[i]

    def test_order_deduplication_resume_and_select_a_remote_row(self):
        first = self.cli()
        self.assertEqual(first['sources'], [
            dict(source=1, kind='file'), dict(source=2, kind='subscription', host=self.hosts[1]),
            dict(source=3, kind='file'), dict(source=4, kind='subscription', host=self.hosts[3])])
        self.assertEqual((first['requests'], first['connections_to_nodes']), (2, 0))
        self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                         'confirmation_required')
        self.get.assert_not_called()
        plan = self.apply(first)
        self.assertEqual(self.apply(first, expected=2)['code'], 'confirmation_used')
        self.assertEqual((plan['direct_gets'], plan['requests']), (2, 3))
        self.assertEqual(plan['rows'], [
            dict(row=1, protocol='vless', source=1, source_row=1, duplicates=[
                dict(source=2, source_row=1), dict(source=3, source_row=1)]),
            dict(row=2, protocol='vmess', source=2, source_row=2),
            dict(row=3, protocol='trojan', source=3, source_row=2, duplicates=[dict(source=4, source_row=1)])])
        self.assertEqual(self.cli('--confirm-credentials', '--confirm', plan['confirm'], expected=2)['code'],
                         'confirmation_required')
        self.start.assert_not_called()
        stop = self.interrupt(plan)
        tail = self.apply(self.cli())
        self.assertEqual(tail['completed'], stop['rows'])
        self.assertEqual(tail['rows'], plan['rows'][1:])
        done = self.apply(tail)
        self.assertEqual(done['expires_at'], first['expires_at'])
        self.assertEqual(done['available_rows'], [1, 2, 3])
        self.assertEqual(self.probe.call_count, 3)
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.mode = ['--from-check', done['checked_receipt'], '--serve', '2', '--seconds', '1']
        select = self.apply(self.cli())
        self.assertEqual(select['selected_check']['source'], 2)
        self.assertEqual(select['rows'], plan['rows'][1:2])
        listening, closed = self.apply(select)
        self.assertEqual((listening['host'], listening['active_row'], closed['state']), ('127.0.0.1', 2, 'closed'))
        self.assertEqual(listening['rows'], done['rows'][1:2])
        self.assertEqual(self.probe.call_count, 4)
        self.assertEqual(self.get.call_count, 12)
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        profile = json.loads(self.start.call_args.args[2].to_bytes())
        self.assertEqual(profile['proxies'], [node_port.vpn_nodes.parse(self.bodies[1])[1].outbound()])
        self.assertEqual(profile['rules'][-1], 'MATCH,REJECT')

    def test_second_get_interruption_preserves_progress_but_requires_new_approval(self):
        stop = self.interrupt()
        tail = self.apply(self.cli())

        def cancel(*args):
            signal.raise_signal(signal.SIGINT)
            return self.download(*args)

        self.get.side_effect = cancel
        self.assertEqual(self.apply(tail, expected=2)['code'], 'interrupted')
        self.assertEqual(self.apply(tail, expected=2)['code'], 'confirmation_used')
        self.get.side_effect = self.download
        again = self.apply(self.cli())
        self.assertEqual(again['completed'], stop['rows'])
        self.assertEqual(self.apply(again)['available_rows'], [1, 2, 3])
        self.assertEqual(self.probe.call_count, 3)

    def test_refusal_blocks_both_resume_and_competing_selection(self):
        stop = self.interrupt()
        tail = self.apply(self.cli())
        self.mode = ['--from-check', stop['checked_receipt'], '--serve', '1']
        select = self.apply(self.cli())
        self.mode = ['--resume', stop['resume']]
        self.probe.return_value = dict(result='target_refused', http_status=429)
        report = self.apply(tail, expected=1)
        self.assertEqual(report['skipped'], 1)
        self.assertNotIn('resume', report)
        self.assertNotIn('checked_receipt', report)
        self.mode = ['--from-check', stop['checked_receipt'], '--serve', '1']
        self.assertEqual(self.apply(select, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 2)

    def test_every_path_order_host_pin_and_body_bound(self):
        first = self.cli()
        original = self.options
        for self.options in (self.local + self.first + self.last, original[:-1] + ['a' * 64], original[:-4]):
            self.assertEqual(self.apply(first, expected=2)['code'], 'review_changed')
        self.options = original
        self.paths[3].write_text('https://' + self.hosts[3] + '/different')
        self.assertEqual(self.apply(first, expected=2)['code'], 'review_changed')
        self.paths[3].write_text('https://' + self.hosts[3] + self.resources[3])
        self.get.assert_not_called()
        plan = self.apply(self.cli())
        self.bodies[3] += b'\n'
        self.assertEqual(self.apply(plan, expected=2)['code'], 'subscription_changed')
        self.start.assert_not_called()
        self.bodies[3] = self.bodies[3].rstrip()
        self.interrupt()
        self.conf.write_bytes(self.conf.read_bytes() + b'\n')
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')

    def test_invalid_mixtures_fail_before_get(self):
        original = self.options
        for self.options in (original[:-2] + ['wrong.invalid', original[-1]], original[:-1] + ['f' * 63],
                             original + self.first, original + self.first * 3,
                             original + ['--add-conf', str(self.paths[1])],
                             original + ['--fetch-sha256', 'a' * 64]):
            self.cli(expected=2)
        self.options = original
        for self.mode in ([], ['--serve', '1'], ['--serve', '2,1'], ['--resumable', '--output', 'out'],
                          ['--export-port', '1', '--client', 'mihomo', '--port', '9988', '--output', 'out']):
            self.cli(expected=2)
        self.mode = ['--resumable']
        self.args[-1] = 'owner.invalid,owner.invalid'
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_target')
        self.args[-1] = 'owner.invalid'
        self.paths[2].chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'private_conf_required')
        self.paths[2].chmod(0o600)
        self.paths[2].write_bytes(b'invalid')
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_node_list')
        self.paths[2].write_bytes(clash.document(clash._ROWS))
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_node_list')
        self.paths[2].write_bytes(self.bodies[2].replace(b'exit.invalid', b'denied.invalid'))
        (self.home / 'denylist.txt').write_text('denied.invalid\n')
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        self.get.assert_not_called()

    def test_one_subscription_budget_includes_the_last_local_file(self):
        self.options = self.first + self.local
        maximum = 16384 - self.conf.stat().st_size - self.paths[2].stat().st_size
        self.bodies[1] = self.bodies[1].ljust(maximum)
        self.options[3] = remote.digest(self.bodies[1])
        self.assertEqual(self.apply(self.cli())['requests'], 3)
        for invalid in (self.bodies[1] + b' ', clash.document(clash._ROWS)):
            self.bodies[1] = invalid
            self.options[3] = remote.digest(invalid)
            self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'invalid_node_list')
        self.start.assert_not_called()

    def test_file_changed_between_downloads_stops_the_round(self):
        def change(*args):
            body = self.download(*args)
            self.paths[2].write_bytes(self.bodies[2] + b'\n')
            return body

        self.get.side_effect = change
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'profile_changed')
        self.assertEqual(self.get.call_count, 1)
        self.start.assert_not_called()

    def test_failed_recheck_cannot_switch_to_another_passed_row(self):
        done = self.apply(self.apply(self.cli()))
        self.mode = ['--from-check', done['checked_receipt'], '--serve', '1']
        select = self.apply(self.cli())
        self.probe.return_value = dict(result='target_refused', http_status=403)
        refused = self.apply(select, expected=1)
        self.assertEqual([row['row'] for row in refused['rows']], [1])
        self.assertEqual(self.start.call_count, 4)
        self.mode[-1] = '2'
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')

    def test_remote_first_failed_row_and_live_local_source_change(self):
        self.args[4] = str(self.paths[1])
        self.options = ['--subscription-host', self.hosts[1], '--fetch-sha256', remote.digest(self.bodies[1]),
                        '--add-conf', str(self.conf), *self.local, *self.last]
        plan = self.apply(self.cli())
        self.assertEqual([r['source'] for r in plan['rows']], [1, 1, 3])
        self.probe.side_effect = [dict(result='timeout'), self.probe.return_value, self.probe.return_value]
        done = self.apply(plan, expected=1)
        self.probe.side_effect = None
        self.assertEqual(done['available_rows'], [2, 3])
        self.mode = ['--from-check', done['checked_receipt'], '--serve', '1']
        self.assertEqual(self.cli(expected=2)['code'], 'row_not_passed')
        self.mode[-1] = '3'
        select = self.apply(self.cli())
        duplicate = self.conf

        class Output(io.StringIO):
            def write(self, value):
                if value.strip() and json.loads(value).get('state') == 'listening':
                    duplicate.write_bytes(duplicate.read_bytes() + b'\n')
                return super().write(value)

        self.output = Output()
        listening, error = self.apply(select, expected=2)
        self.assertEqual(listening['active_row'], 3)
        self.assertEqual(error['code'], 'profile_changed')
        self.assertEqual(self.probe.call_count, 4)
