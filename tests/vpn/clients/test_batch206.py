"""Owner CLI and Desktop batches with synthetic core exits and no network traffic."""
from contextlib import nullcontext
import os
import signal
import ssl
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_node_results202 as results, test_nodes201 as nodes


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Batch(unittest.TestCase):
    cli = nodes.Commands.cli
    attach = nodes.Commands.attach
    launch = results.Results.launch
    request = results.Results.request
    begin = results.Results.begin

    def setUp(self):
        self.actual_probe = node_port._probe
        nodes.Commands.setUp(self)
        self.conf.write_text('\n'.join(nodes._TROJAN.replace(':443?', f':{8441+i}?') for i in range(8)))

    def stop_after_six(self):
        def start(*args):
            index = self.start.call_count
            return nullcontext(SimpleNamespace(poll=lambda: 1 if index == 6 else None))
        self.start.side_effect = start

    def run_review(self, review):
        self.assertEqual(self.begin(review)['state'], 'checking')
        if (worker := self.panel.job):
            worker.join(5)
            self.assertFalse(worker.is_alive())
        return self.request('results')['results']

    def test_desktop_core_exit_after_response_only_checks_remaining_rows(self):
        self.launch()
        self.stop_after_six()
        batch = self.run_review(self.request('preview', **self.spec))
        self.assertTrue(batch['resume'])
        self.assertEqual([r['row'] for r in batch['rows']], [1, 2, 3, 4, 5, 6])
        review = self.request('resume', batch=batch['batch'], **self.spec)
        self.assertEqual([r['row'] for r in review['rows']], [7, 8])
        self.assertEqual(self.probe.call_count, 6)
        done = self.run_review(review)
        self.assertFalse(done['resume'])
        self.assertEqual([r['row'] for r in done['rows']], list(range(1, 9)))
        self.assertEqual(self.probe.call_count, 8)

    def test_desktop_refusal_survives_core_exit(self):
        self.launch()
        self.stop_after_six()
        self.probe.side_effect = [self.probe.return_value] * 5 + [dict(result='target_refused', http_status=429)]
        batch = self.run_review(self.request('preview', **self.spec))
        self.assertEqual(batch['rows'][-1]['http_status'], 429)
        self.assertFalse(batch['resume'])
        self.assertFalse(self.request('resume', batch=batch['batch'], **self.spec)['ok'])
        self.assertEqual(self.probe.call_count, 6)

    def test_cli_partial_report_after_interrupt_or_exit(self):
        def interrupt(*args):
            if self.probe.call_count == 6:
                signal.raise_signal(signal.SIGINT)
            return self.probe.return_value

        for code in ('interrupted', 'core_stopped'):
            with self.subTest(code=code):
                self.start.reset_mock()
                self.probe.reset_mock()
                self.probe.side_effect = interrupt if code == 'interrupted' else None
                if code == 'core_stopped':
                    self.stop_after_six()
                token = self.cli()['confirm']
                report = self.cli('--confirm-owner', '--confirm', token, expected=2)
                self.assertEqual((report['ok'], report['state'], report['code']), (False, 'interrupted', code))
                self.assertEqual([r['row'] for r in report['rows']], [1, 2, 3, 4, 5, 6])
                self.assertEqual(self.start.call_count, 6)

    def test_cli_loads_trust_once_per_run_with_separate_handshakes(self):
        self.probe.side_effect = self.actual_probe
        connections = []

        def connect(host, port, timeout):
            self.assertEqual(host, '127.0.0.1')
            conn = Mock()
            conn.getresponse.return_value = nullcontext(SimpleNamespace(status=204))
            connections.append(conn)
            return conn

        contexts = []

        def handshake(ctx, sock, server_hostname):
            self.assertEqual(server_hostname, 'owner.invalid')
            self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
            contexts.append(ctx)
            return Mock()

        with patch.object(node_port, '_ProbeConnection', side_effect=connect), \
                patch.object(ssl.SSLContext, 'wrap_socket', handshake), \
                patch.object(node_port, '_context', wraps=node_port._context) as roots:
            for run in (1, 2):
                token = self.cli()['confirm']
                self.assertEqual(roots.call_count, run - 1)
                self.assertTrue(self.cli('--confirm-owner', '--confirm', token)['ok'])
                self.assertEqual(roots.call_count, run)
                self.assertEqual(len(contexts), 8 * run)
                self.assertEqual(len(set(contexts[-8:])), 1)
        self.assertIsNot(contexts[0], contexts[-1])
        self.assertEqual(len(connections), 16)
        for conn in connections:
            conn.connect.assert_called_once_with()
            conn.request.assert_called_once()
            self.assertEqual(conn.request.call_args.args, ('HEAD', '/'))
            conn.close.assert_called_once_with()
