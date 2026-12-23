"""The owner CLI, synthetic nodes and a local HTTPS origin. No external traffic."""
from contextlib import contextmanager, nullcontext
import json
import os
import signal
import ssl
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import branding, local_network
from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_nodes201 as nodes
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _ConnectHandler, _EchoHandler, _leaf_cert


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Resume(unittest.TestCase):
    cli = nodes.Commands.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.real_probe = node_port._probe
        nodes.Commands.setUp(self)
        self.routes = self.enterContext(patch.object(local_network, 'route_addresses',
                                                     return_value=('192.0.2.44',)))

    def run_plan(self, *args, expected=0, plan=None):
        plan = plan or self.cli(*args)
        return self.cli(*args, '--confirm-owner', '--confirm', plan['confirm'], expected=expected)

    def interrupt(self, result=None):
        def stop(*args):
            signal.raise_signal(signal.SIGINT)
            return result or self.probe.return_value
        self.probe.side_effect = stop
        interrupted = self.run_plan('--resumable', expected=2)
        self.probe.side_effect = None
        self.assertEqual(interrupted['state'], 'interrupted')
        return interrupted

    def test_cli_loopback_connect_tls_and_sigint(self):
        root = issue('Temporary node test root')
        leaf = _leaf_cert(root, 'owner.invalid')
        cert, key = self.home/'cert.pem', self.home/'key.pem'
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        server_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_tls.load_cert_chain(cert, key)
        self.enterContext(patch.object(node_port, '_context',
                                       side_effect=lambda: ssl.create_default_context(cadata=pem(root).decode())))
        observed = []

        def head(handler):
            observed.append((handler.server.kind, handler.path, handler.headers['Host']))
            handler.send_response_only(204)
            handler.end_headers()

        @contextmanager
        def start(core, port, config, reservation):
            self.assertEqual(reservation.getsockname()[1], port)
            reservation.close()
            outbound, = json.loads(config.to_bytes())['proxies']
            with local_network.LocalHTTPServer(('127.0.0.1', port), _ConnectHandler) as server:
                server.tls, server.kind = server_tls, outbound['type']
                server.lock, server.tunnels = threading.Lock(), []
                worker = threading.Thread(target=server.handle_request, daemon=True)
                server.timeout = 3
                worker.start()
                try:
                    yield SimpleNamespace(poll=lambda: None)
                finally:
                    worker.join(4)
                self.assertEqual([host for host, _ in server.tunnels], ['owner.invalid:443'])
                if len(observed) == 1:
                    signal.raise_signal(signal.SIGINT)

        self.enterContext(patch.object(_EchoHandler, 'do_HEAD', head, create=True))
        self.start.side_effect = start
        self.probe.side_effect = self.real_probe
        initial = self.cli('--resumable')
        self.assertFalse(list(self.home.glob('.pwb-node-*')))
        stop = self.run_plan('--resumable', plan=initial, expected=2)
        self.assertEqual(stop['code'], 'interrupted')
        self.assertEqual(stop['rows'][0]['http_status'], 204)
        self.assertEqual(self.run_plan('--resumable', plan=initial, expected=2)['code'], 'confirmation_used')
        flags = ['--resume', stop['resume']]
        plan = self.cli(*flags)
        self.assertEqual(plan['expires_at'], initial['expires_at'])
        self.assertEqual(plan['completed'], stop['rows'])
        self.assertEqual([row['row'] for row in plan['rows']], [2, 3])
        self.assertEqual(self.cli(*flags, '--confirm', plan['confirm'], expected=2)['code'], 'confirmation_required')
        self.assertEqual(self.run_plan(*flags, plan=initial, expected=2)['code'], 'review_changed')
        self.assertEqual(len(observed), 1)
        done = self.run_plan(*flags, plan=plan)
        self.assertEqual((done['skipped'], len(done['rows'])), (0, 3))
        self.assertEqual(done['rows'][:1], stop['rows'])
        self.assertEqual(self.cli(*flags, expected=2)['code'], 'confirmation_used')
        self.assertEqual(observed, [(kind, '/', 'owner.invalid') for kind in ('vless', 'vmess', 'trojan')])
        self.assertEqual([p.read_bytes() for p in self.home.glob('.pwb-node-used-*')], [b'', b''])

    def test_refusal_on_resumed_core_exit_retires_all_previews(self):
        stop = self.interrupt()
        flags = ['--resume', stop['resume']]
        other = self.cli(*flags)
        self.probe.return_value = dict(result='target_refused', http_status=429)
        self.start.side_effect = lambda *a: nullcontext(SimpleNamespace(poll=lambda: 1))
        refused = self.run_plan(*flags, expected=2)
        self.assertEqual(refused['rows'][-1]['http_status'], 429)
        self.assertNotIn('resume', refused)
        self.assertEqual(self.run_plan(*flags, plan=other, expected=2)['code'], 'confirmation_used')
        self.assertEqual(self.probe.call_count, 2)

    def test_three_runs_keep_failures_and_original_expiry(self):
        stop = self.interrupt(dict(result='timeout'))
        with patch.object(time, 'time', return_value=stop['expires_at'] - 10):
            self.start.side_effect = lambda *a: nullcontext(SimpleNamespace(poll=lambda: 1))
            self.probe.return_value = dict(result='path_unconfirmed')
            again = self.run_plan('--resume', stop['resume'], expected=2)
            self.assertEqual(again['expires_at'], stop['expires_at'])
            self.start.side_effect = lambda *a: nullcontext(SimpleNamespace(poll=lambda: None))
            self.probe.return_value = dict(result='passed', http_status=204, elapsed_ms=1)
            done = self.run_plan('--resume', again['resume'], expected=1)
        self.assertEqual([r['result'] for r in done['rows']], ['timeout', 'path_unconfirmed', 'passed'])
        self.assertEqual(self.probe.call_count, 3)
        self.assertNotIn('resume', done)

    def test_bound_receipt_and_no_other_modes(self):
        stop = self.interrupt()
        flags = ['--resume', stop['resume']]

        def rejected(*args):
            self.assertFalse(self.cli(*args, expected=2)['ok'])

        rejected('--resume', stop['resume'] + '0')
        rejected('--resume', stop['resume'].replace('.204-8.', '.t.'))
        for opts in (['--serve', '2'], ['--tun', '1'], ['--fetch-sha256', 'a'*64], ['--resumable']):
            rejected(*flags, *opts)
        with patch.object(branding, 'PRODUCT_VERSION', 'other'):
            rejected(*flags)
        with patch.object(node_port.vpn_distribution, 'resolve_pinned',
                          return_value=(self.home/'core', '1'*64, 'other')):
            rejected(*flags)
        with patch.object(time, 'time', return_value=stop['expires_at']):
            rejected(*flags)
        self.routes.return_value = ()
        rejected(*flags)
        self.routes.return_value = ('192.0.2.45',)
        rejected(*flags)
        self.routes.return_value = ('192.0.2.44',)
        self.args[-1] = 'other.invalid'
        rejected(*flags)
        self.args[-1] = 'owner.invalid'
        deny = self.home/'denylist.txt'
        deny.write_text('https://owner.invalid:443\n')
        rejected(*flags)
        deny.unlink()
        self.cli(*flags)
        self.conf.write_bytes(nodes._LIST.replace(nodes._USER.encode(), b'new-password-1234'))
        rejected(*flags)
        self.assertEqual(self.probe.call_count, 1)

    def test_change_during_execution_stops_before_new_request(self):
        stop = self.interrupt()

        def move(*args):
            self.routes.return_value = ('192.0.2.45',)
            return nullcontext(SimpleNamespace(poll=lambda: None))

        self.start.side_effect = move
        result = self.run_plan('--resume', stop['resume'], expected=2)
        self.assertEqual(result['code'], 'network_changed')
        self.assertEqual(self.probe.call_count, 1)
