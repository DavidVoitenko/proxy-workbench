"""Fresh multi-service checks for one explicitly chosen private CLI port."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import signal
import socket
import ssl
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.base import local_network
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_nodes201 as nodes
from tests.vpn import test_personalclient215 as native
from tests.vpn.clients import test_resumeprofile213 as resumed
from tests.network.corporate import test_subscriptionhost214 as feed


_TARGETS = 'owner.invalid,status.invalid'
_SECRET = 'private-test-credential-226'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Selection(unittest.TestCase):
    cli = nodes.Commands.cli
    run_plan = resumed.Resume.run_plan

    def setUp(self):
        resumed.Resume.setUp(self)
        self.args[-1] = _TARGETS
        self.enterContext(patch.object(node_port.wireguard_port, '_password', return_value=_SECRET))

    def partial(self):
        def interrupt(*args):
            if self.probe.call_count == 2:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        self.probe.side_effect = interrupt
        report = self.run_plan('--resumable', expected=2)
        self.probe.side_effect = None
        self.assertEqual(report['available_rows'], [1])
        self.assertEqual(report['resume'], report['checked_receipt'])
        return report

    def test_interruption_select_or_resume_once_and_never_switch_on_refusal(self):
        stop = self.partial()
        token = stop['checked_receipt']
        flags = ['--from-check', token, '--serve', '1']
        plan = self.cli(*flags)
        self.assertEqual(plan['selected_check']['checks'], stop['rows'][0]['checks'])
        self.assertEqual(plan['requests'], 2)
        self.assertEqual(self.cli(*flags[:-1], '2', expected=2)['code'], 'row_not_passed')
        for extra in ([], ['--serve', '1,2'], ['--serve', '1', '--resume', token],
                      ['--serve', '1', '--resumable'], ['--tun', '1']):
            self.cli(*flags[:2], *extra, expected=2)
        self.assertEqual(self.probe.call_count, 2)
        tail = self.cli('--resume', token)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        outcome = self.run_plan(*flags, plan=plan, expected=1)
        self.assertEqual(outcome['rows'][0]['http_status'], 429)
        self.assertNotIn('checked_receipt', outcome)
        self.assertEqual(self.run_plan('--resume', token, plan=tail, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.start.call_count, 2)
        self.assertNotIn(_SECRET.encode(), self.start.call_args.args[2].to_bytes())

    def test_resumed_checks_retain_original_deadline_and_exclude_partial_success(self):
        stop = self.partial()
        ok = self.probe.return_value
        self.probe.side_effect = [ok, dict(result='timeout'), ok, ok]
        with patch.object(time, 'time', return_value=stop['expires_at'] - 5):
            report = self.run_plan('--resume', stop['resume'], expected=1)
            self.assertEqual(report['available_rows'], [1, 3])
            self.assertEqual(report['expires_at'], stop['expires_at'])
            self.assertEqual(self.cli('--from-check', stop['resume'], '--serve', '1', expected=2)['code'],
                             'confirmation_used')
            flags = ['--from-check', report['checked_receipt'], '--serve']
            self.assertEqual(self.cli(*flags, '2', expected=2)['code'], 'row_not_passed')
            plan = self.cli(*flags, '1')
            self.assertEqual(plan['expires_at'], stop['expires_at'])
            self.assertEqual(self.run_plan(*flags, '3', plan=plan, expected=2)['code'], 'review_changed')
            self.cli('--resume', report['checked_receipt'], expected=2)
        with patch.object(time, 'time', return_value=stop['expires_at']):
            self.assertEqual(self.run_plan(*flags, '1', plan=plan, expected=2)['code'], 'review_expired')
        self.assertEqual(self.probe.call_count, 6)

    def test_changed_scope_and_tampered_result_fail_before_start(self):
        token = self.run_plan('--resumable')['checked_receipt']
        flags = ['--from-check', token, '--serve', '2']
        plan = self.cli(*flags)
        self.cli('--from-check', token.replace('204-8', '200-7'), '--serve', '2', expected=2)
        for extra in (['--port', '8899'], ['--seconds', '45']):
            self.assertEqual(self.run_plan(*flags, *extra, plan=plan, expected=2)['code'], 'review_changed')
        self.args[-1] = 'status.invalid,owner.invalid'
        self.cli(*flags, expected=2)
        self.args[-1] = _TARGETS
        with patch.object(local_network, 'route_addresses', return_value=('192.0.2.45',)):
            self.cli(*flags, expected=2)
        with patch.object(node_port.vpn_distribution, 'resolve_pinned', return_value=(self.home/'core', '2'*64, 'v')):
            self.cli(*flags, expected=2)
        self.conf.write_bytes(nodes._LIST + b'\n')
        self.cli(*flags, expected=2)
        self.assertEqual(self.start.call_count, 3)

    def test_refusal_blocks_all_choices_and_retires_a_reviewed_prefix(self):
        first = self.partial()
        flags = ['--from-check', first['checked_receipt'], '--serve', '1']
        plan = self.cli(*flags)
        self.probe.return_value = dict(result='target_refused', http_status=403)
        refused = self.run_plan('--resume', first['resume'], expected=1)
        self.assertNotIn('checked_receipt', refused)
        self.assertEqual(self.run_plan(*flags, plan=plan, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 3)

    def test_pinned_list_changed_results_order_and_replay(self):
        self.conf.write_text('https://' + feed._HOST + feed._PATH)
        self.args.extend(['--subscription-host', feed._HOST, '--fetch-sha256', feed._PIN])
        with patch.object(corporate_pac_fetch, 'download', return_value=feed._BODY) as get:
            mode = ['--resumable', '--confirm-credentials']
            check = self.run_plan(*mode)
            report = self.run_plan(*mode, plan=check)
            token = report['checked_receipt']
            flags = ['--from-check', token, '--serve', '3']
            first = self.cli(*flags)
            self.assertEqual(first['selected_check']['row'], 3)
            self.assertEqual(self.run_plan(*flags, plan=first, expected=2)['code'], 'confirmation_required')
            self.cli('--from-check', token + 'x', '--serve', '3', expected=2)
            self.args[-1] = 'a'*64
            self.cli(*flags, expected=2)
            self.args[-1] = feed._PIN
            self.assertEqual(get.call_count, 2)
            plan = self.run_plan(*flags, '--confirm-credentials', plan=first)
            self.assertEqual(plan['rows'], [dict(row=3, protocol='trojan')])
            self.assertEqual(plan['requests'], 2)
            for changed in (flags[:-1] + ['1'], flags + ['--port', '8899'], flags + ['--seconds', '50']):
                self.run_plan(*changed, '--confirm-credentials', plan=plan, expected=2)
            self.assertEqual(get.call_count, 3)
            get.return_value += b'\n'
            self.assertEqual(self.run_plan(*flags, '--confirm-credentials', plan=plan, expected=2)['code'],
                             'subscription_changed')
            self.assertEqual(self.cli(*flags, expected=2)['code'], 'confirmation_used')
            self.assertEqual((get.call_count, self.probe.call_count), (4, 6))


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class NativeSelection(unittest.TestCase):
    setUp = native.NativeClients.setUp
    launch = native.NativeClients.launch
    cli = native.NativeClients.cli
    publisher = feed.PrivateSubscription.publisher

    def test_private_https_list_through_mihomo_and_authenticated_clients(self):
        import httpx

        self.enterContext(patch.object(local_network, 'route_addresses', return_value=('192.0.2.44',)))
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        self.enterContext(self.launch(peer, [row['listen_port'] for row in self.peer['inbounds']]))
        body = self.conf.read_bytes()
        publisher = self.publisher()
        publisher.answers = [(200, body)] * 4
        self.conf.write_text('https://' + feed._HOST + feed._PATH)
        self.args[-1] = 'site.test,proxy.test'
        self.args.extend(['--subscription-host', feed._HOST, '--fetch-sha256', hashlib.sha256(body).hexdigest()])

        def approve(flags):
            first = self.cli(flags)
            common = flags + ['--confirm-owner', '--confirm-credentials', '--confirm']
            plan = self.cli(common + [first['confirm']])
            return common + [plan['confirm']]

        report = self.cli(approve(['--resumable']))
        self.assertEqual(report['available_rows'], [1, 2, 3])
        flags = approve(['--from-check', report['checked_receipt'], '--serve', '2', '--seconds', '10'])
        targets = [('site.test', None), ('proxy.test', None)]
        self.assertEqual(self.origin.requests, targets * 3)
        self.assertEqual(len(publisher.requests), 3)

        def exercise(event):
            self.assertEqual(event['active_row'], 2)
            self.assertEqual([r['protocol'] for r in event['rows']], ['vmess'])
            self.assertEqual(self.origin.requests, targets * 4)
            self.assertEqual(len(publisher.requests), 4)
            port, = event['ports']
            for protocol, name in [('http', 'site.test'), ('socks5', 'proxy.test')]:
                proxy = httpx.Proxy(f'{protocol}://127.0.0.1:{port}', auth=('workbench', _SECRET))
                with httpx.Client(proxy=proxy, trust_env=False, timeout=4,
                                  verify=ssl.create_default_context(cafile=self.roots)) as client:
                    self.assertEqual(client.head(f'https://{name}/').status_code, 204)
            signal.raise_signal(signal.SIGINT)

        class Output(io.StringIO):
            def write(self, item):
                if item.strip():
                    event = json.loads(item)
                    if event.get('state') == 'listening':
                        exercise(event)
                return super().write(item)

        with redirect_stdout(Output()) as stream, patch.object(sys, 'stdin', io.StringIO(_SECRET + '\n')):
            code = __main__.main(self.args + flags + ['--password-stdin'])
        self.assertEqual(code, 0, stream.getvalue())
        listening, closed = map(json.loads, stream.getvalue().splitlines())
        self.assertEqual(closed['state'], 'closed')
        self.assertEqual(self.origin.requests, targets * 5)
        for private in (_SECRET, feed._PATH, nodes._USER, nodes._KEY):
            self.assertNotIn(private, stream.getvalue())
        with self.assertRaises(OSError):
            socket.create_connection((native._HOST, listening['ports'][0]), timeout=1).close()
