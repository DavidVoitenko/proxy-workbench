"""Ordered personal nodes through node-port. Only disposable loopback listeners receive traffic."""
from contextlib import redirect_stdout
import io
import json
import os
import signal
import socket
import ssl
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_nodes201 as nodes, test_quicnodes217 as quic
from tests.vpn import test_personalclient215 as native


_PASSWORD = 'only-local-223-temporary'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class OrderedSelection(unittest.TestCase):
    cli = nodes.Commands.cli

    def setUp(self):
        nodes.Commands.setUp(self)
        self.connect = self.enterContext(patch.object(socket.socket, 'connect'))
        self.enterContext(patch.object(node_port.wireguard_port, '_password', return_value=_PASSWORD))
        self.flags = ['--serve', '2,1', '--seconds', '30']

    def test_preview_binds_order_port_limits_file_and_every_selected_peer(self):
        plan = self.cli(*self.flags)
        self.assertEqual([r['row'] for r in plan['rows']], [2, 1])
        self.assertEqual((plan['selection'], plan['max_tcp_checks'], plan['requests']),
                         ('first_reachable', 2, 1))
        self.assertEqual(plan['protocols'], ['http-connect', 'socks5'])
        approval = ['--confirm', plan['confirm'], '--confirm-owner']
        self.assertEqual(self.cli(*self.flags, *approval[:-1], expected=2)['code'], 'confirmation_required')
        for flags in (['--serve', '1,2'], ['--serve', '2'], ['--serve', '2,3'], ['--serve', '2,1,3']):
            self.assertEqual(self.cli(*flags, '--seconds', '30', *approval, expected=2)['code'], 'review_changed')
        for flags in (self.flags + ['--port', '32001'], self.flags[:-1] + ['29']):
            self.assertEqual(self.cli(*flags, *approval, expected=2)['code'], 'review_changed')
        self.args[-1] = 'other.invalid'
        self.assertEqual(self.cli(*self.flags, *approval, expected=2)['code'], 'review_changed')
        self.args[-1] = 'owner.invalid'
        self.conf.write_bytes(nodes._LIST + b'\n')
        self.assertEqual(self.cli(*self.flags, *approval, expected=2)['code'], 'review_changed')
        (self.home / 'denylist.txt').write_text(f'https://{nodes._SERVER}:443\n')
        self.assertEqual(self.cli(*self.flags, expected=2)['code'], 'local_policy')
        self.connect.assert_not_called()
        self.start.assert_not_called()

    def test_reject_ambiguous_choices_and_multi_service(self):
        for rows in ('1,1', '1,4', '8,1', '1,0', '1,', ',2', '1,,2', '1, 2', '01,2', '1,2,3,4,5,6,7,8,1'):
            self.assertEqual(self.cli('--serve', rows, expected=2)['code'], 'invalid_row')
        for extra in (['--resumable'], ['--tun', '2'], ['--export-port', '1'], ['--seconds', '86401']):
            self.cli('--serve', '1,2', *extra, expected=2)
        self.args[-1] = 'owner.invalid,other.invalid'
        self.assertEqual(self.cli(*self.flags, expected=2)['code'], 'single_target_required')
        self.args[-1] = 'owner.invalid'
        self.conf.write_bytes(nodes._LIST + b'\n' + quic.HY.encode())
        self.assertEqual(self.cli('--serve', '4,1', expected=2)['code'], 'quic_last_required')
        self.assertEqual(self.cli('--serve', '1,4')['max_tcp_checks'], 1)
        self.connect.assert_not_called()
        self.start.assert_not_called()

    def test_skip_only_definite_unavailability_and_recheck_policy(self):
        flags = self.flags + ['--confirm-owner', '--confirm', self.cli(*self.flags)['confirm']]
        self.connect.side_effect = [TimeoutError(), ConnectionRefusedError()]
        result = self.cli(*flags, expected=1)
        self.assertEqual([r['result'] for r in result['rows']], ['node_unavailable'] * 2)
        self.assertEqual([call.args[0] for call in self.connect.call_args_list],
                         [(nodes._SERVER, 18443), (nodes._SERVER, 443)])
        self.connect.side_effect = PermissionError()
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'local_runtime_error')
        self.assertEqual(self.connect.call_count, 3)

        def changed(*args):
            self.conf.write_bytes(nodes._LIST + b'\n')
            raise ConnectionRefusedError

        self.connect.side_effect = changed
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'profile_changed')
        self.assertEqual(self.connect.call_count, 4)
        self.start.assert_not_called()
        self.probe.assert_not_called()

    def test_busy_application_port_blocks_traffic_before_selection(self):
        with socket.socket() as occupied:
            occupied.bind((native._HOST, 0))
            occupied.listen()
            flags = self.flags + ['--port', str(occupied.getsockname()[1])]
            approval = ['--confirm-owner', '--confirm', self.cli(*flags)['confirm']]
            self.assertEqual(self.cli(*flags, *approval, expected=2)['code'], 'port_unavailable')
        self.connect.assert_not_called()
        self.start.assert_not_called()

    def test_never_retry_an_ambiguous_path_or_sent_request(self):
        flags = self.flags + ['--confirm-owner', '--confirm', self.cli(*self.flags)['confirm']]
        for result in ('timeout', 'path_unconfirmed', 'target_refused'):
            self.probe.return_value = dict(result=result)
            report = self.cli(*flags, expected=1)
            self.assertEqual(report['skipped'], 1)
            self.assertEqual(report['rows'], [dict(row=2, protocol='vmess', result=result)])
            self.assertNotIn(_PASSWORD.encode(), self.start.call_args.args[2].to_bytes())
        self.assertEqual((self.connect.call_count, self.start.call_count, self.probe.call_count), (3, 3, 3))


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class NativePort(unittest.TestCase):
    setUp = native.NativeClients.setUp
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch
    denied = native.NativeClients.denied

    def peer_fixture(self):
        # Reserve the first peer address without listening. Two other nodes really work.
        first = self.peer['inbounds'].pop(0)
        down = self.enterContext(socket.socket())
        down.bind((native._HOST, first['listen_port']))
        self.peer['route']['rules'][0]['domain'].append('wrong.test')
        peer = self.home / 'peer.json'
        peer.write_text(json.dumps(self.peer))
        self.enterContext(self.launch(peer, [row['listen_port'] for row in self.peer['inbounds']]))

    def approve(self, flags):
        plan = self.cli(flags)
        self.enterContext(patch.object(sys, 'stdin', io.StringIO(_PASSWORD + '\n')))
        return flags + ['--confirm-owner', '--confirm', plan['confirm'], '--password-stdin']

    def test_one_checked_mixed_listener_for_both_clients(self):
        import httpx

        self.peer_fixture()
        port = native.free_port()
        flags = self.approve(['--serve', '1,3,2', '--seconds', '30', '--port', str(port)])
        self.assertEqual(self.origin.requests, [])

        def exercise(event):
            self.assertEqual(event['ports'], [port])
            self.assertEqual((event['active_row'], event['skipped']), (3, 1))
            self.assertEqual([row['result'] for row in event['rows']], ['node_unavailable', 'passed'])
            self.assertEqual(self.origin.requests, [('site.test', None)])
            for protocol, status in (('http', 429), ('socks5', 204)):
                self.origin.status = status
                proxy = httpx.Proxy(f'{protocol}://127.0.0.1:{port}', auth=('workbench', _PASSWORD))
                with httpx.Client(proxy=proxy, trust_env=False, timeout=4,
                                  verify=ssl.create_default_context(cafile=self.roots)) as client:
                    self.assertEqual(client.head('https://site.test/').status_code, status)
            self.denied(port, None)
            self.denied(port, _PASSWORD, host='proxy.test')
            self.denied(port, _PASSWORD, destination=444)
            self.assertEqual(self.origin.requests, [('site.test', None)] * 3)
            signal.raise_signal(signal.SIGINT)

        class Output(io.StringIO):
            def write(self, item):
                if item.strip():
                    event = json.loads(item)
                    if event.get('state') == 'listening':
                        exercise(event)
                return super().write(item)

        probe = node_port._probe

        def check(*args):
            self.assertNotEqual(args[1], port)
            self.assertNotEqual(args[2], _PASSWORD)
            with self.assertRaises(OSError):
                socket.create_connection((native._HOST, port), timeout=1).close()
            return probe(*args)

        with redirect_stdout(Output()) as output, patch.object(node_port, '_probe', side_effect=check) as called:
            code = __main__.main(self.args + flags)
        self.assertEqual(code, 0, output.getvalue())
        self.assertEqual(called.call_count, 1)
        self.assertEqual([json.loads(line)['state'] for line in output.getvalue().splitlines()], ['listening', 'closed'])
        for secret in (_PASSWORD, nodes._KEY, nodes._USER, str(self.home), 'proxy.test'):
            self.assertNotIn(secret, output.getvalue())
        with self.assertRaises(OSError):
            socket.create_connection((native._HOST, port), timeout=1).close()

    def test_first_healthy_row_is_only_outbound_and_automatic_port_expires(self):
        self.peer_fixture()
        flags = self.approve(['--serve', '2,3', '--seconds', '1'])
        with redirect_stdout(io.StringIO()) as output, patch.object(
                node_port.vpn_nodes, 'render', wraps=node_port.vpn_nodes.render) as render:
            self.assertEqual(__main__.main(self.args + flags), 0)
        listening, closed = map(json.loads, output.getvalue().splitlines())
        self.assertEqual((listening['active_row'], listening['skipped'], closed['state']), (2, 1, 'closed'))
        self.assertEqual([call.args[0].kind for call in render.call_args_list], ['vmess', 'vmess'])
        self.assertEqual(self.origin.requests, [('site.test', None)])
        with self.assertRaises(OSError):
            socket.create_connection((native._HOST, listening['ports'][0]), timeout=1).close()

    def test_no_switch_on_403_429_or_wrong_target_certificate(self):
        self.peer_fixture()
        flags = ['--serve', '2,3', '--seconds', '1']
        with patch.object(node_port, '_probe', wraps=node_port._probe) as probe:
            for status in (403, 429):
                self.origin.status = status
                report = self.cli(self.approve(flags), expected=1)
                self.assertEqual((report['rows'][0]['http_status'], report['skipped']), (status, 1))
            self.args[-1] = 'wrong.test'
            self.origin.status = 204
            report = self.cli(self.approve(flags), expected=1)
            self.assertEqual((report['rows'][0]['result'], report['skipped']), ('path_unconfirmed', 1))
            self.assertEqual(probe.call_count, 3)
        self.assertEqual(self.origin.requests, [('site.test', None)] * 2)
