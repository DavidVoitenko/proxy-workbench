"""Multiple owner-hosted lists through node-port. Loopback HTTPS or simulated downloads only."""
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import signal
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_import227 as yaml, test_node221 as clash, test_nodes201 as nodes
from tests.vpn.clients import test_resumeprofile213 as resume
from tests.network.corporate import test_subscriptionhost214 as feed


def digest(body):
    return hashlib.sha256(body).hexdigest()


_SECRET = 'temporary-private-secret-231'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class PrivateLists(unittest.TestCase):
    apply = feed.PrivateSubscription.apply
    interrupt = feed.PrivateSubscription.interrupt

    def setUp(self):
        resume.Resume.setUp(self)
        self.bodies = [base64.b64encode(nodes._VLESS.encode()),
                       clash.document([clash._VLESS, clash._VMESS]), yaml._BODY, nodes._TROJAN.encode()]
        self.hosts = [feed._HOST, 'second.invalid', 'third.invalid', 'fourth.invalid']
        self.paths = [self.conf] + [self.home / f'hidden-url-{i}.conf' for i in range(2, 5)]
        self.resources = [f'/private-resource/{i}' for i in range(1, 5)]
        self.mode = ['--resumable']
        self.prepare()
        self.enterContext(patch.object(node_port.wireguard_port, '_password', return_value=_SECRET))

    def prepare(self):
        self.options = ['--subscription-host', self.hosts[0], '--fetch-sha256', digest(self.bodies[0])]
        for i, body in enumerate(self.bodies):
            path = self.paths[i]
            path.write_text('https://' + self.hosts[i] + self.resources[i] + '\n')
            path.chmod(0o600)
            if i:
                self.options.extend(['--add-subscription', str(path), self.hosts[i], digest(body)])

    def mock_get(self):
        def download(host, resource, limit):
            i = self.resources.index(resource)
            self.assertEqual(host, self.hosts[i])
            self.assertEqual(limit, 16384 - sum(map(len, self.bodies[:i])))
            return self.bodies[i]
        return self.enterContext(patch.object(corporate_pac_fetch, 'download', side_effect=download))

    def cli(self, *args, expected=0):
        with redirect_stdout(getattr(self, 'output', io.StringIO())) as output:
            code = __main__.main(self.args + self.options + self.mode + list(args))
        text = output.getvalue()
        self.assertEqual(code, expected, text)
        for secret in (*clash._PRIVATE, *map(digest, self.bodies), str(self.home), 'private-resource',
                       'hidden-url', 'Office #1', 'Private, #2', _SECRET):
            self.assertNotIn(secret, text)
        reports = list(map(json.loads, text.splitlines()))
        return reports[0] if len(reports) == 1 else reports

    def test_loopback_exact_urls_two_approvals_and_no_snapshot(self):
        self.bodies = self.bodies[:2]
        self.hosts[1] = feed._HOST
        self.prepare()
        server = feed.PrivateSubscription.publisher(self)
        server.answers = [(200, body) for body in self.bodies] * 2
        files = set(self.home.iterdir())
        first = self.cli()
        self.assertEqual(first['subscription_hosts'], self.hosts[:2])
        self.assertEqual((first['requests'], first['connections_to_nodes']), (2, 0))
        self.assertEqual(self.cli('--confirm-owner', '--confirm', first['confirm'], expected=2)['code'],
                         'confirmation_required')
        self.assertFalse(server.requests)
        plan = self.apply(first)
        self.assertEqual(self.apply(first, expected=2)['code'], 'confirmation_used')
        self.assertEqual(len(server.requests), 2)
        self.assertEqual(self.cli('--confirm-credentials', '--confirm', plan['confirm'], expected=2)['code'],
                         'confirmation_required')
        self.start.assert_not_called()
        result = self.apply(plan)
        self.assertEqual(self.apply(plan, expected=2)['code'], 'confirmation_used')
        self.assertEqual([(path, headers['Host']) for path, headers in server.requests],
                         [(path, feed._HOST) for path in self.resources[:2]] * 2)
        self.assertEqual(result['available_rows'], [1, 2])
        self.assertEqual([file.read_bytes() for file in set(self.home.iterdir()) - files], [b'', b''])

    def test_four_lists_resume_and_use_one_passed_combined_row(self):
        get = self.mock_get()
        first = self.cli()
        self.assertEqual(first['subscription_hosts'], self.hosts)
        get.assert_not_called()
        preview = self.apply(first)
        self.assertEqual((preview['direct_gets'], preview['requests']), (4, 3))
        self.assertEqual(preview['rows'], [
            dict(row=1, protocol='vless', source=1, source_row=1, duplicates=[
                dict(source=2, source_row=1), dict(source=3, source_row=1)]),
            dict(row=2, protocol='vmess', source=2, source_row=2),
            dict(row=3, protocol='trojan', source=3, source_row=2, duplicates=[dict(source=4, source_row=1)])])
        self.start.assert_not_called()
        stop = self.interrupt(preview)
        plan = self.apply(self.cli())
        self.assertEqual(plan['completed'], stop['rows'])
        self.assertEqual(plan['rows'], preview['rows'][1:])
        done = self.apply(plan)
        self.assertEqual(done['expires_at'], first['expires_at'])
        self.assertEqual(done['available_rows'], [1, 2, 3])
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 3)
        self.mode = ['--from-check', done['checked_receipt'], '--serve', '3', '--seconds', '1']
        self.assertEqual(self.cli()['selected_check']['row'], 3)
        selection = self.apply(self.cli())
        self.assertEqual(selection['rows'], preview['rows'][2:])
        self.assertEqual(selection['selected_check']['source'], 3)
        listening, closed = self.apply(selection)
        self.assertEqual((listening['host'], listening['active_row'], closed['state']), ('127.0.0.1', 3, 'closed'))
        self.assertEqual(listening['rows'], done['rows'][2:])
        self.assertEqual(self.probe.call_count, 4)
        self.assertEqual(get.call_count, 24)
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        profile = json.loads(self.start.call_args.args[2].to_bytes())
        self.assertEqual(profile['proxies'], [node_port.vpn_nodes.parse(self.bodies[-1])[0].outbound()])
        self.assertEqual(profile['authentication'], ['workbench:' + _SECRET])
        self.assertEqual(profile['rules'][-1], 'MATCH,REJECT')

    def test_duplicate_only_source_bound_to_approvals_and_receipts(self):
        get = self.mock_get()
        self.interrupt()
        plan = self.apply(self.cli())
        original = self.options
        for self.options in (original[:-4], original[:-8] + original[-4:] + original[-8:-4],
                             original[:-1] + ['a' * 64]):
            self.assertEqual(self.apply(plan, expected=2)['code'], 'resume_changed')
        self.options = original
        self.paths[-1].write_bytes(self.paths[-1].read_bytes().rstrip())
        self.assertEqual(self.cli(expected=2)['code'], 'resume_changed')
        self.mode = ['--resumable']
        first = self.cli()
        self.options[-1] = 'f' * 64
        self.assertEqual(self.apply(first, expected=2)['code'], 'review_changed')
        self.assertEqual(get.call_count, 12)
        self.assertEqual(self.probe.call_count, 1)

    def test_last_bytes_change_retire_receipt_before_any_more_probes(self):
        get = self.mock_get()
        self.interrupt()
        plan = self.apply(self.cli())
        self.bodies[-1] += b'\n'
        self.assertEqual(self.apply(plan, expected=2)['code'], 'subscription_changed')
        self.assertEqual(self.cli(expected=2)['code'], 'confirmation_used')
        self.assertEqual(get.call_count, 16)
        self.assertEqual(self.probe.call_count, 1)

    def test_refusal_ends_multi_service_series_and_retires_competing_selection(self):
        get = self.mock_get()
        self.args[-1] = 'owner.invalid,status.invalid'

        def finish_row(*args):
            if self.probe.call_count == 2:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = finish_row
        stop = self.apply(self.apply(self.cli()), expected=2)
        self.mode = ['--resume', stop['resume']]
        self.assertEqual(stop['available_rows'], [1])
        tail = self.apply(self.cli())
        self.assertEqual(tail['requests'], 4)
        self.mode = ['--from-check', stop['checked_receipt'], '--serve', '1']
        alternative = self.apply(self.cli())
        self.mode = ['--resume', stop['resume']]
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        report = self.apply(tail, expected=1)
        self.assertEqual(report['skipped'], 1)
        self.assertNotIn('resume', report)
        self.assertNotIn('checked_receipt', report)
        self.mode = ['--from-check', stop['checked_receipt'], '--serve', '1']
        self.assertEqual(self.apply(alternative, expected=2)['code'], 'confirmation_used')
        self.assertEqual(get.call_count, 20)

    def test_bad_inputs_rejected_before_any_get(self):
        get = self.mock_get()
        original = self.options
        for self.options in (original[4:], original[:2] + original[4:], original[2:], original + original[-4:],
                             original[:-3] + [str(self.conf), *original[-2:]],
                             original[:-3] + ['https://fourth.invalid/private-resource', *original[-2:]],
                             original[:-2] + ['wrong.invalid', original[-1]], original[:-1] + ['a' * 63],
                             original + ['--add-conf', str(self.paths[-1])]):
            self.cli(expected=2)
        self.options = original
        for flags in ([], ['--resumable', '--output', str(self.home / 'snapshot')], ['--serve', '1', '--resumable'],
                      ['--serve', '1', '--seconds', '86401'], ['--serve', '2', '--port', '80'],
                      ['--serve', '2', '--password-stdin'], ['--export-port', '1', '--client', 'sing-box',
                                                             '--port', '8899', '--output', 'out']):
            self.mode = flags
            self.cli(expected=2)
        self.mode = ['--resumable']
        self.paths[-1].chmod(0o644)
        self.assertEqual(self.cli(expected=2)['code'], 'private_conf_required')
        self.paths[-1].chmod(0o600)
        for url in ('https://fourth.invalid.attacker.invalid/x', 'https://fourth.invalid/a?b',
                    'https://fourth.invalid:443/a', 'http://fourth.invalid/x', 'https://fourth.invalid/../x'):
            self.paths[-1].write_text(url)
            self.assertEqual(self.cli(expected=2)['code'], 'invalid_subscription')
        self.paths[-1].write_bytes(self.conf.read_bytes().rstrip())
        self.options[-2] = self.hosts[0]
        self.assertEqual(self.cli(expected=2)['code'], 'invalid_subscription')
        get.assert_not_called()

    def test_changed_network_expiry_policy_and_files_stop_next_get(self):
        get = self.mock_get()
        for change, error in (('network', 'network_changed'), ('file', 'profile_changed'),
                              ('policy', 'local_policy'), ('deadline', 'review_expired')):
            self.routes.return_value = ('192.0.2.44',)
            self.prepare()
            deny = self.home / 'denylist.txt'
            deny.write_text('')
            first = self.cli()
            def changed(*args):
                if change == 'network':
                    self.routes.return_value = ('192.0.2.45',)
                elif change == 'file':
                    self.paths[-1].write_bytes(self.paths[-1].read_bytes().rstrip())
                elif change == 'policy':
                    deny.write_text('https://' + self.hosts[-1] + ':443\n')
                else:
                    clock.return_value = first['expires_at']
                return self.bodies[0]

            get.reset_mock()
            get.side_effect = changed
            with patch.object(time, 'time', return_value=first['expires_at'] - 1) as clock:
                self.assertEqual(self.apply(first, expected=2)['code'], error)
            self.assertEqual(get.call_count, 1)
        self.start.assert_not_called()

    def test_live_port_monitors_duplicate_only_url_file(self):
        get = self.mock_get()
        self.mode = ['--serve', '2', '--seconds', '2']
        plan = self.apply(self.cli())
        self.assertEqual(plan['rows'][0]['source'], 2)
        last = self.paths[-1]

        class Output(io.StringIO):
            def write(self, value):
                if value.strip() and json.loads(value).get('state') == 'listening':
                    last.write_text('https://fourth.invalid/changed')
                return super().write(value)

        self.output = Output()
        listening, error = self.apply(plan, expected=2)
        self.assertEqual(listening['state'], 'listening')
        self.assertEqual(error['code'], 'profile_changed')
        self.assertEqual(get.call_count, 8)
        self.assertEqual(self.probe.call_count, 1)

    def test_whole_list_policy_and_aggregate_limits_before_deduplication(self):
        get = self.mock_get()
        self.mode = ['--serve', '1']
        deny = self.home / 'denylist.txt'
        deny.write_text('https://' + self.hosts[-1] + ':443\n')
        self.assertEqual(self.cli(expected=2)['code'], 'local_policy')
        get.assert_not_called()
        self.bodies[-1] = self.bodies[-1].replace(b'exit.invalid', b'denied.invalid')
        deny.write_text('https://denied.invalid:443\n')
        self.prepare()
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'local_policy')
        deny.write_text('')
        size = 16384 - sum(map(len, self.bodies[:-1]))
        self.bodies[-1] = self.bodies[-1].ljust(size)
        self.prepare()
        self.assertEqual(self.apply(self.cli())['requests'], 1)
        for last in (self.bodies[-1] + b' ', clash.document(clash._ROWS[:4]), b'not a list',
                     (nodes._TROJAN + '\n' + nodes._TROJAN).encode()):
            self.bodies[-1] = last
            self.prepare()
            self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'invalid_node_list')
        self.bodies[0] = b'invalid'
        self.prepare()
        get.reset_mock()
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'invalid_node_list')
        self.assertEqual(get.call_count, 1)
        get.side_effect = corporate_pac_fetch.DownloadError('private-resource')
        self.assertEqual(self.apply(self.cli(), expected=2)['code'], 'subscription_failed')
        self.start.assert_not_called()
