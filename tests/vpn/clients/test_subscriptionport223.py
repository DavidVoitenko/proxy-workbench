"""A pinned subscription can feed a local port without first saving its credentials."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
import signal
import socket
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch
from proxy_workbench.vpn.clients import node_port, node_port_resume
from tests.network.corporate import test_subscriptionhost214 as fixture


@unittest.skipUnless(sys.platform in ('linux', 'darwin') and os.geteuid() != 0, 'unprivileged POSIX')
class SubscriptionPort(unittest.TestCase):
    publisher = fixture.PrivateSubscription.publisher
    cli = fixture.PrivateSubscription.cli
    apply = fixture.PrivateSubscription.apply

    def setUp(self):
        fixture.PrivateSubscription.setUp(self)
        self.mode = ['--serve', '1,2', '--seconds', '700']

    def test_no_contact_before_consent_and_no_fallback_after_response(self):
        with patch.object(corporate_pac_fetch, 'download', return_value=fixture._BODY) as fetch:
            plan = self.cli()
            self.assertEqual(plan['serve_rows'], [1, 2])
            self.assertEqual(plan['seconds'], 700)
            self.cli('--confirm', plan['confirm'], '--confirm-owner', expected=2)
            self.cli('--confirm', plan['confirm'], '--confirm-credentials', expected=2)
            self.cli('--password-stdin', expected=2)
            fetch.assert_not_called()
            check = self.apply(plan)
            self.assertEqual(self.apply(plan, expected=2)['code'], 'confirmation_used')
            self.assertEqual(check['requests'], 1)
            self.assertEqual(check['direct_gets'], 1)
            self.assertEqual(check['max_tcp_checks'], 2)
            self.start.assert_not_called()
            self.probe.return_value = dict(result='target_refused', http_status=429)
            with (patch.object(socket.socket, 'connect') as connect,
                  patch.object(node_port.wireguard_port, '_password', return_value='fixture-local-password')):
                result = self.apply(check, expected=1)
                self.assertEqual(result['skipped'], 1)
                self.assertEqual(result['rows'][0]['http_status'], 429)
                self.assertEqual(self.apply(check, expected=2)['code'], 'confirmation_used')
                self.assertEqual(connect.call_count, 1)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(self.start.call_count, 1)

    def test_port_order_limits_and_network_are_bound_before_the_second_get(self):
        with patch.object(corporate_pac_fetch, 'download', return_value=fixture._BODY) as fetch:
            check = self.apply(self.cli())
            for opts in (['--serve', '2,1', '--seconds', '700'], ['--serve', '1'], self.mode + ['--port', '8999'],
                         ['--serve', '1,2', '--seconds', '701'], ['--resumable']):
                with patch.object(self, 'mode', opts):
                    self.assertEqual(self.apply(check, expected=2)['code'], 'review_changed')
            self.routes.return_value = ('192.0.2.45',)
            self.assertEqual(self.apply(check, expected=2)['code'], 'review_changed')
            self.assertEqual(fetch.call_count, 1)
            self.routes.return_value = ('192.0.2.44',)
            fetch.return_value = fixture._BODY + b'\n'
            self.assertEqual(self.apply(check, expected=2)['code'], 'subscription_changed')
            self.assertEqual(self.apply(check, expected=2)['code'], 'confirmation_used')
            self.start.assert_not_called()

    def test_invalid_combinations_are_rejected_before_fetch(self):
        with patch.object(corporate_pac_fetch, 'download', side_effect=AssertionError('unapproved GET')):
            for extra in (['--port', '0'], ['--output', str(self.home/'other')], ['--resumable'],
                          ['--resume', 'test'], ['--tun', '1'], ['--confirm-route']):
                self.cli(*extra, expected=2)
            self.args[-1] = 'owner.invalid,other.invalid'
            self.assertEqual(self.cli(expected=2)['code'], 'single_target_required')
            self.start.assert_not_called()

    def test_local_tls_feed_twice_then_one_row_and_no_snapshot(self):
        self.mode = ['--serve', '2', '--seconds', '700']
        server = self.publisher()
        before = set(self.home.iterdir())
        plan = self.apply(self.cli())
        self.assertEqual(len(server.requests), 1)
        self.assertEqual(plan['rows'], [dict(row=2, protocol='vmess')])
        events = []

        class Output(StringIO):
            def write(self, value):
                if value.strip():
                    events.append(json.loads(value))
                    if events[-1]['state'] == 'listening':
                        signal.raise_signal(signal.SIGINT)
                return super().write(value)

        argv = [*self.args, *self.options, *self.mode, '--confirm', plan['confirm'], '--confirm-owner',
                '--confirm-credentials', '--password-stdin']
        with patch.object(sys, 'stdin', StringIO('fixture-temporary-credential\n')), redirect_stdout(Output()):
            self.assertEqual(__main__.main(argv), 0)
        self.assertEqual(len(server.requests), 2)
        self.assertEqual([e['state'] for e in events], ['listening', 'closed'])
        self.assertEqual([r['row'] for r in events[0]['rows']], [2])
        self.assertNotIn('fixture-temporary-credential', str(events))
        self.assertNotIn(fixture._PATH, str(events))
        self.assertEqual(self.probe.call_count, 1)
        added = set(self.home.iterdir()) - before
        self.assertEqual(len(added), 2)
        self.assertTrue(all(p.name.startswith('.pwb-node-used-') and p.stat().st_size == 0 for p in added))

    def test_network_change_before_final_bind_blocks_the_port(self):
        with patch.object(corporate_pac_fetch, 'download', return_value=fixture._BODY):
            plan = self.apply(self.cli())
            self.routes.return_value = ('192.0.2.44',)
            reviewed = []
            original = node_port_resume.Continuation.check_network

            def changed(series):
                if self.start.call_count == 2:
                    reviewed.append(True)
                    self.routes.return_value = ('192.0.2.51',)
                return original(series)

            with (patch.object(socket.socket, 'connect'),
                  patch.object(node_port.wireguard_port, '_password', return_value='fixture-local-password'),
                  patch.object(node_port_resume.Continuation, 'check_network', changed)):
                self.assertEqual(self.apply(plan, expected=2)['code'], 'network_changed')
            self.assertEqual(reviewed, [True])
            self.assertEqual(self.start.call_count, 2)

    def test_review_expiry_does_not_shorten_an_active_approved_port(self):
        with patch.object(corporate_pac_fetch, 'download', return_value=fixture._BODY):
            self.mode = ['--serve', '1', '--seconds', '700']
            plan = self.apply(self.cli())
            now = int(plan['confirm'].split('.')[1])
            clock = [now]
            events = []

            def advance(_):
                clock[0] += 305

            def emit(**event):
                events.append(event['state'])

            args = node_port._parser().parse_args(self.args[1:] + self.options + self.mode + [
                '--confirm-owner', '--confirm-credentials', '--confirm', plan['confirm']])
            args.serve = node_port._serve_rows(args.serve)
            with (patch.object(node_port.time, 'time', side_effect=lambda: clock[0]),
                  patch.object(node_port.time, 'monotonic', side_effect=lambda: clock[0]),
                  patch.object(node_port.time, 'sleep', side_effect=advance)):
                result = node_port._execute(args, emit=emit, cancelled=lambda: False,
                                            password='test-temporary-loopback-only')
            self.assertEqual(result, 0)
            self.assertEqual(events, ['listening', 'closed'])
            self.assertEqual(clock[0] - now, 915)
