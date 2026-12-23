"""Several private files through the ordinary CLI, offline with simulated core and HTTPS."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_import227 as yaml, test_node221 as clash, test_nodes201 as nodes
from tests.vpn.clients import test_resumeprofile213 as resumed


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class LocalLists(unittest.TestCase):
    run_plan = resumed.Resume.run_plan
    interrupt = resumed.Resume.interrupt

    def setUp(self):
        resumed.Resume.setUp(self)
        self.conf.write_bytes(base64.b64encode(nodes._VLESS.encode()))
        self.second = self.home / 'private-label-json.conf'
        self.third = self.home / 'private-label-yaml.conf'
        self.second.write_bytes(clash.document([clash._VLESS, clash._VMESS]))
        self.third.write_bytes(yaml._BODY)
        for path in (self.second, self.third):
            path.chmod(0o600)
            self.args.extend(['--add-conf', str(path)])
        self.get = self.enterContext(patch.object(corporate_pac_fetch, 'download'))
        self.addCleanup(self.get.assert_not_called)

    def cli(self, *args, expected=0):
        result = nodes.Commands.cli(self, *args, expected=expected)
        for secret in (*clash._PRIVATE, 'Office #1', 'Private, #2', 'private-label', str(self.home)):
            self.assertNotIn(secret, str(result))
        return result

    def test_order_cross_format_duplicates_and_private_core_inputs(self):
        plan = self.cli()
        expected = [
            dict(row=1, protocol='vless', source=1, source_row=1, duplicates=[
                dict(source=2, source_row=1), dict(source=3, source_row=1)]),
            dict(row=2, protocol='vmess', source=2, source_row=2),
            dict(row=3, protocol='trojan', source=3, source_row=2),
        ]
        self.assertEqual(plan['rows'], expected)
        self.assertEqual(plan['requests'], 3)
        self.assertEqual(self.cli('--serve', '3,1')['rows'], [expected[2], expected[0]])
        self.assertEqual(self.cli('--serve', '4', expected=2)['code'], 'invalid_row')
        self.assertEqual(self.cli('--confirm', plan['confirm'], expected=2)['code'], 'confirmation_required')
        self.start.assert_not_called()
        done = self.run_plan(plan=plan)
        self.assertEqual(done['rows'], [row | self.probe.return_value for row in expected])
        self.assertEqual(self.probe.call_count, 3)
        profiles = [json.loads(call.args[2].to_bytes()) for call in self.start.call_args_list]
        self.assertEqual([p['proxies'] for p in profiles],
                         [[n.outbound()] for n in node_port.vpn_nodes.parse(nodes._LIST)])
        self.assertEqual(set(self.home.iterdir()), {self.conf, self.second, self.third})
        del self.args[-4:]
        self.assertEqual(self.cli()['rows'], [dict(row=1, protocol='vless')])

    def test_interrupt_resume_and_serve_exact_global_row_once(self):
        stop = self.interrupt()
        flags = ['--resume', stop['resume']]
        plan = self.cli(*flags)
        self.assertEqual(plan['completed'], stop['rows'])
        self.assertEqual([row['source'] for row in plan['rows']], [2, 3])
        self.assertEqual(plan['requests'], 2)
        report = self.run_plan(*flags, plan=plan)
        self.assertEqual(self.probe.call_count, 3)
        self.assertEqual(report['rows'][:1], stop['rows'])
        self.assertEqual(report['available_rows'], [1, 2, 3])
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'confirmation_used')
        choose = ['--serve', '3', '--seconds', '1', '--from-check', report['checked_receipt']]
        selected = self.cli(*choose)
        self.assertEqual(selected['selected_check']['source'], 3)
        self.assertEqual(selected['rows'][0]['source_row'], 2)
        with patch.object(node_port.wireguard_port, '_password', return_value='fresh-password-for-owner'), \
                redirect_stdout(io.StringIO()) as stream:
            code = __main__.main(self.args + choose + ['--confirm-owner', '--confirm', selected['confirm']])
        self.assertEqual(code, 0)
        listening, closed = map(json.loads, stream.getvalue().splitlines())
        self.assertEqual(listening['rows'], report['rows'][2:])
        self.assertEqual(closed['state'], 'closed')
        self.assertEqual(self.probe.call_count, 4)
        self.assertEqual(self.cli(*choose, expected=2)['code'], 'confirmation_used')
        for secret in (*clash._PRIVATE, 'fresh-password-for-owner', 'private-label'):
            self.assertNotIn(secret, stream.getvalue())

    def test_pin_duplicate_only_file_order_and_completed_source(self):
        self.third.write_text(nodes._VLESS)
        selection = ['--serve', '2']
        plan = self.cli(*selection)
        stop = self.interrupt()
        flags = ['--resume', stop['resume']]
        original = self.args.copy()
        for extra in (original[-2:] + original[-4:-2], original[-4:-2]):
            self.args = original[:-4] + extra
            self.assertEqual(self.run_plan(*selection, plan=plan, expected=2)['code'], 'review_changed')
            self.assertEqual(self.cli(*flags, expected=2)['code'], 'resume_changed')
        self.args = original
        self.third.write_text(nodes._VLESS + '\n')
        self.assertEqual(self.run_plan(*selection, plan=plan, expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'resume_changed')
        second_stop = self.interrupt()
        self.conf.write_text(nodes._VLESS)
        self.assertEqual(self.cli('--resume', second_stop['resume'], expected=2)['code'], 'resume_changed')
        self.assertEqual(self.probe.call_count, 2)

    def test_change_during_run_and_refusal_end_batch(self):
        def change(*args):
            self.third.write_bytes(yaml._BODY + b'# changed\n')
            return self.probe.return_value
        self.probe.side_effect = change
        self.assertEqual(self.run_plan('--resumable', expected=2)['code'], 'profile_changed')
        self.assertEqual(self.start.call_count, 1)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        result = self.run_plan('--resumable', expected=1)
        self.assertEqual(result['rows'][-1]['source'], 2)
        self.assertEqual(result['skipped'], 1)
        self.assertNotIn('resume', result)
        self.assertNotIn('checked_receipt', result)
        self.assertEqual(self.probe.call_count, 3)

    def test_fail_closed_on_invalid_files_policy_and_mixed_actions(self):
        for extra in (['--fetch-sha256', 'f' * 64, '--output', str(self.home / 'snapshot')],
                      ['--subscription-host', 'source.invalid', '--resumable', '--fetch-sha256', 'f' * 64]):
            self.assertEqual(self.cli(*extra, expected=2)['code'], 'invalid_node_sources')
        for extra in (['--tun', '1', '--platform', 'linux', '--route-ip', '93.184.216.35'],
                      ['--export-port', '1', '--client', 'mihomo', '--port', '8899'],
                      ['--android-pool', '3']):
            self.cli(*extra, '--output', 'out', '--resumable', expected=2)
        self.assertEqual(self.cli('--add-conf', str(self.conf), expected=2)['code'], 'duplicate_node_file')
        self.cli('--add-conf', 'https://private-label.invalid/nodes.conf', expected=2)
        self.third.chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'private_conf_required')
        self.third.chmod(0o600)
        for raw in (b'', b'https://private-label.invalid/private', yaml._BODY + b'rules: [MATCH,DIRECT]',
                    yaml._BODY + yaml._INLINE.encode(), b'bad\xff'):
            self.third.write_bytes(raw)
            self.assertEqual(self.cli('--serve', '1', expected=2)['code'], 'invalid_node_list')
        self.third.write_bytes(yaml._BODY.replace(b'exit.invalid', b'denied.invalid'))
        (self.home / 'denylist.txt').write_text('denied.invalid\n')
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        self.third.unlink()
        self.cli(expected=2)
        self.third.symlink_to(self.second)
        self.cli(expected=2)
        self.start.assert_not_called()

    def test_combined_limits_before_deduplication(self):
        self.third.write_bytes(clash.document(clash._ROWS[:5]))
        self.assertEqual(self.cli()['requests'], 5)
        self.third.write_bytes(clash.document(clash._ROWS))
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_node_list')
        size = 16384 - self.conf.stat().st_size - self.second.stat().st_size
        self.third.write_bytes(yaml._BODY.ljust(size, b'#'))
        self.assertEqual(self.cli()['requests'], 3)
        self.third.write_bytes(yaml._BODY.ljust(size + 1, b'#'))
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_node_list')
        self.assertEqual(self.cli(*(['--add-conf', str(self.conf)] * 6), expected=2)['code'],
                         'invalid_node_sources')
        self.start.assert_not_called()
