"""One-off passed-only output keeps full-run counts and exit semantics."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.checks import engine as p


IPV6 = 'socks5://[2001:db8::a]:1080'
HOST = 'http://edge.invalid:80'
IPV4 = 'http://192.0.2.1:8080'
REJECTED = 'http://192.0.2.2:8080'
BLOCKED = 'http://192.0.2.3:8080'
INCOMPLETE = 'http://192.0.2.4:8080'


class DirectPassedOnly(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.addCleanup(os.umask, os.umask(0o077))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = home / 'unused-data'
        self.rules = home / 'rules.txt'
        self.rules.write_text('192.0.2.3\n', encoding='utf-8')
        self.config = home / 'targets.json'
        targets = [dict(url=f'https://{key}.invalid/health', contains='healthy') for key in ('one', 'two')]
        self.config.write_text(json.dumps({'targets': targets}), encoding='utf-8')
        extra = home / 'more.txt'
        extra.write_text(f'EDGE.invalid.:0080\n{IPV6}\n192.0.2.1:08080\n{HOST}\n{INCOMPLETE}\n', encoding='utf-8')
        self.mixed = ['SOCKS5://[2001:0db8:0:0::a]:01080', REJECTED, BLOCKED, 'not-an-address',
                      '--input', str(extra), '--max-requests', '9']
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            self.calls.append(proxy)
            if proxy == REJECTED and request.url.host == 'two.invalid':
                return httpx.Response(200, content=b'wrong content')
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def cli(self, *args):
        self.calls.clear()
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['test', '--passed-only', *args, '--data', str(self.data),
                                  '--config', str(self.config), '--denylist-file', str(self.rules),
                                  '--allow-private-endpoints', '--workers', '1', '--rate', '0',
                                  '--attempts', '1', '--deadline', '3'])
        self.assertFalse(self.data.exists())
        self.assertNotIn(BLOCKED, self.calls)
        return code, out.getvalue()

    def test_text_is_a_canonical_first_seen_list_without_status_or_partial_matches(self):
        code, out = self.cli(*self.mixed)
        self.assertEqual(code, 1)
        self.assertEqual(out, f'{IPV6}\n{HOST}\n{IPV4}\n')
        self.assertEqual(self.calls, [IPV6, IPV6, REJECTED, REJECTED, HOST, HOST, IPV4, IPV4, INCOMPLETE])

    def test_hostport_preserves_ipv6_brackets_and_success_exit_code(self):
        code, out = self.cli(IPV6, HOST, IPV4, '--format', 'hostport')
        self.assertEqual((code, out), (0, '[2001:db8::a]:1080\nedge.invalid:80\n192.0.2.1:8080\n'))

    def test_json_filters_only_items_and_keeps_complete_measurements_and_counts(self):
        for flags in (('--json',), ('--format', 'json')):
            with self.subTest(flags=flags):
                code, out = self.cli(*self.mixed, *flags)
                result = json.loads(out)
                self.assertEqual(code, 1)
                self.assertIs(result['passed_only'], True)
                self.assertEqual((result['unique'], result['duplicates'], result['invalid']), (6, 2, 1))
                # Blocked addresses are included in the existing failed counter.
                self.assertEqual((result['checked'], result['passed'], result['blocked'],
                                  result['failed'], result['pending']), (5, 3, 1, 2, 1))
                self.assertEqual((result['requests'], len(self.calls)), (9, 9))
                self.assertEqual([row['proxy'] for row in result['items']], [IPV6, HOST, IPV4])
                for row in result['items']:
                    self.assertEqual((row['state'], row['ok'], row['errors']), ('passed', True, []))
                    self.assertEqual((row['requests'], row['successes'], row['bytes']), (2, 2, 14))
                    self.assertEqual(row['min_target_reliability'], 1)
                    self.assertIsNotNone(row['latency_ms'])
                    self.assertEqual([(t['index'], t['status'], t['ok']) for t in row['targets']],
                                     [(0, 200, True), (1, 200, True)])

    def test_no_passes_produce_empty_stdout_and_failure(self):
        for args in ((BLOCKED, REJECTED), (IPV4, '--max-requests', '1')):
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args), (1, ''))

    def test_ip_goal_counts_hosts_but_keeps_all_passing_ports(self):
        other_port = 'http://192.0.2.1:8181'
        goal = ['--want', '2', '--count-what', 'ip']
        code, out = self.cli(IPV4, other_port, *goal)
        self.assertEqual((code, out), (1, f'{IPV4}\n{other_port}\n'))
        code, out = self.cli(BLOCKED, IPV4, other_port, IPV6, INCOMPLETE, *goal, '--json')
        result = json.loads(out)
        self.assertEqual((code, result['found'], result['goal_met'], result['count_what']), (0, 2, True, 'ip'))
        self.assertEqual((result['passed'], result['blocked'], result['pending'], result['requests']), (3, 1, 1, 6))
        self.assertEqual([row['proxy'] for row in result['items']], [IPV4, other_port, IPV6])
        self.assertNotIn(INCOMPLETE, self.calls)
