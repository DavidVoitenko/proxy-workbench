"""Simulate the connection below HTTPcore. No network, SSH process or keys."""

import asyncio
import base64
import json
import os
import ssl
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import AsyncMock, patch

import httpcore
from httpcore._backends.auto import AutoBackend

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import port as ssh_port, port_check as ssh_port_check
from tests.support.offline_guard import offline_network


class PrivateHttps(TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.plan = {
            'address': '93.184.216.35',
            'label': 'files.example.test',
            'service': 8443,
        }
        self.password = b'synthetic-loopback-password'

    @skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX CLI')
    def test_cli_review_binds_request_and_does_not_send_it_at_preview(self):
        args = [
            'ssh-port',
            '--server',
            '93.184.216.34',
            '--user',
            'test',
            '--identity',
            '/fixture/id',
            '--server-key',
            '/fixture/host',
            '--allow',
            'files.example.test=93.184.216.35:8443',
        ]
        fake = (
            b'-----BEGIN OPENSSH PRIVATE KEY-----\nfixture\n-----END OPENSSH PRIVATE KEY-----',
            b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(32)),
        )

        def call(options, expected=0):
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(__main__.main(options), expected)
            value = err.getvalue() if expected else out.getvalue()
            for item in (
                'files.example.test',
                '93.184.216.',
                '/fixture',
                'PRIVATE KEY',
            ):
                self.assertNotIn(item, value)
            return json.loads(value or '{}')

        self.enterContext(patch.object(os, 'access', return_value=True))
        self.enterContext(patch.object(os, 'getuid', return_value=1000))
        self.enterContext(patch.object(os, 'geteuid', return_value=1000))
        self.enterContext(
            patch.object(
                ssh_port,
                '_input',
                side_effect=lambda path, private: (fake[not private], (1,)),
            )
        )
        start = self.enterContext(patch.object(ssh_port, '_start'))
        options = [*args, '--check-https']
        plain, checking = call(args), call(options)
        self.assertNotIn('check_https', plain)
        self.assertEqual(checking['check_https'], 'GET / HTTPS 200')
        for launch, review in ((options, plain), (args, checking)):
            row = call([*launch, '--confirm-owner', '--confirm', review['confirm']], 2)
            self.assertEqual(row['code'], 'review_changed')
        start.assert_not_called()
        call([*options, '--confirm-owner', '--confirm', checking['confirm']])
        start.assert_called_once()
        self.assertIs(start.call_args.args[0].check_https, True)

    def test_listener_reports_once_only_while_owned(self):
        for lose_owner in (False, True):
            out, stop = StringIO(), []
            args = SimpleNamespace(port=0, seconds=2, check_https=True)
            plan = dict(self.plan, stamps=())
            supervisor = SimpleNamespace(poll=lambda: None)

            async def measured(_plan, port, password, current, lose_owner=lose_owner, out=out, stop=stop):
                self.assertTrue(current())
                self.assertEqual(port, json.loads(out.getvalue())['port'])
                self.assertEqual(password, self.password)
                if lose_owner:
                    stop.append(True)
                return {'result': 'passed'}

            def alive(out=out):
                return '"state": "https"' not in out.getvalue()

            with patch.object(ssh_port_check, 'measure', side_effect=measured) as check, redirect_stdout(out):
                asyncio.run(ssh_port._listen(args, plan, self.password, supervisor, {}, stop, alive))
            check.assert_awaited_once()
            states = [json.loads(line)['state'] for line in out.getvalue().splitlines()]
            self.assertEqual(states, ['listening'] if lose_owner else ['listening', 'https'])

    def measure(self, response=None, *, failure=None):
        stream = AsyncMock(spec=httpcore.AsyncNetworkStream)
        stream.get_extra_info.return_value = None
        stream.read.side_effect = [
            b'\x05\x02',
            b'\x01\x00',
            b'\x05\x00\x00\x01' + bytes(6),
            response,
            b'',
        ]
        stream.start_tls.return_value = stream
        stream.start_tls.side_effect = failure
        with patch.object(AutoBackend, 'connect_tcp', return_value=stream) as dial:
            result = asyncio.run(ssh_port_check.measure(self.plan, 12345, self.password, lambda: True))
        dial.assert_awaited_once()
        self.assertEqual(
            (dial.await_args.kwargs['host'], dial.await_args.kwargs['port']),
            ('127.0.0.1', 12345),
        )
        stream.start_tls.assert_awaited_once()
        tls = stream.start_tls.await_args.kwargs
        self.assertEqual(tls['server_hostname'], self.plan['label'] or self.plan['address'])
        self.assertTrue(tls['ssl_context'].check_hostname)
        self.assertEqual(tls['ssl_context'].verify_mode, ssl.CERT_REQUIRED)
        self.tls_seconds = tls['timeout']
        sent = [call.args[0] for call in stream.write.await_args_list]
        self.assertIn(self.password, sent[1])
        self.assertNotIn(self.password, b''.join(sent[2:]))
        self.assertTrue(ssh_port_check.valid(result))
        for value in (
            self.password.decode(),
            'files.example.test',
            '93.184.216.',
            'private',
        ):
            self.assertNotIn(value, json.dumps(result))
        return result, sent

    def test_numeric_and_named_target_use_the_same_verified_path(self):
        for label, destination in (
            ('', b'\x01\x5d\xb8\xd8\x23'),
            ('files.example.test', b'\x03\x12files.example.test'),
        ):
            self.plan['label'] = label
            result, sent = self.measure(b'HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\nprivate')
            self.assertEqual(
                (result['result'], result['status'], result['bytes']),
                ('passed', 200, 7),
            )
            self.assertEqual(sent[2], b'\x05\x01\x00' + destination + (8443).to_bytes(2, 'big'))
            self.assertIn(
                b'GET / HTTP/1.1\r\nHost: ' + (label or self.plan['address']).encode() + b':8443\r\n',
                sent[3],
            )

    def test_windows_gives_the_login_of_its_own_ssh_client_ten_more_seconds(self):
        # There the port answers at once, and the TLS greeting waits behind a whole SSH login.
        answer = b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n'
        self.measure(answer)
        usual = self.tls_seconds
        self.plan['windows'] = object()
        self.assertEqual(self.measure(answer)[0]['result'], 'passed')
        self.assertEqual(self.tls_seconds - usual, 10)

    def test_failures_do_not_follow_redirects_retry_or_publish_partial_success(self):
        for response, expected in (
            (b'302 Found\r\nLocation: https://other.example.test/', 'failed'),
            (b'503 Unavailable', 'target_unavailable'),
            (b'200 OK\r\nContent-Length: 100', 'failed'),
            (
                b'200 OK\r\nContent-Type: text/html\r\ncf-mitigated: challenge',
                'blocked',
            ),
        ):
            result, _ = self.measure(b'HTTP/1.1 ' + response + b'\r\n\r\n')
            self.assertEqual(result['result'], expected)
        result, sent = self.measure(failure=ssl.SSLCertVerificationError('private'))
        self.assertEqual(result['result'], 'tls')
        self.assertEqual(len(sent), 3)
        with patch.object(AutoBackend, 'connect_tcp') as dial:
            result = asyncio.run(ssh_port_check.measure(self.plan, 12345, self.password, lambda: False))
        dial.assert_not_awaited()
        self.assertEqual(result['result'], 'failed')

    def test_closed_pipe_schema(self):
        row = {
            'result': 'passed',
            'status': 200,
            'ms': 50,
            'bytes': 7,
            'checked_at': 1800000000,
        }
        self.assertTrue(ssh_port_check.valid(row))
        for fields in (
            {'result': 'private'},
            {'password': 'private'},
            {'status': 302},
            {'ms': True},
            {'bytes': 262145},
            {'checked_at': -1},
        ):
            self.assertFalse(ssh_port_check.valid(dict(row, **fields)))
