"""Synthetic local exchanges through the ordinary device-bundle command."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_loopback as loopback
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError
from tests.support import offline_guard
from tests.vpn.devices import test_client_versions149 as fixture


_ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'
_FLAG = '--confirm-loopback-check'


class GuardTests(unittest.TestCase):
    def test_refuse_reflection_or_short_response(self):
        for response in (b'challenge', b'rep'):
            left, right = socket.socketpair()
            with left, right:
                right.sendall(response)
                right.shutdown(socket.SHUT_WR)
                with self.assertRaisesRegex(VpnError, 'loopback_mismatch'):
                    loopback._expect(left, b'reply')

    def proxy(self, *answers):
        """A program that opens its port, says 200 to a CONNECT and then does what `answers` tell for each connection."""
        port = self.enterContext(socket.socket())
        port.bind(('127.0.0.1', 0))
        port.listen(4)
        target, seen = self.enterContext(socket.socket()), []
        target.bind(('127.0.0.1', 0))
        target.settimeout(3)
        target.listen(1)

        def serve():
            for answer in answers:
                try:
                    stream = port.accept()[0]
                except OSError:
                    return
                with stream:
                    asked = b''
                    while b'\r\n\r\n' not in asked:
                        asked += stream.recv(4096)
                    seen.append(answer)
                    stream.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                    if answer == 'pass on':
                        with socket.create_connection(target.getsockname()) as onward:
                            onward.sendall(stream.recv(32))
                            stream.sendall(onward.recv(32))
                            stream.recv(1)
                    elif answer == 'talk':
                        stream.recv(32)         # Bytes sent together with the 200 would belong to its reader.
                        stream.sendall(b'not from the other end')
                        stream.recv(1)
        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(port.close)
        ports = SimpleNamespace(mixed_port=port.getsockname()[1], control_port=1, password='secret')
        for name, stand_in in (('connect', lambda child, sock, number: sock.connect(('127.0.0.1', number))),
                               ('_owns', lambda *_: True), ('linked', lambda *_: True)):
            self.enterContext(patch.object(loopback.linux, name, stand_in))
        self.enterContext(patch.object(loopback.sys, 'platform', 'linux'))
        return seen, lambda: loopback._exchange(SimpleNamespace(pid=1, poll=lambda: None), 1, ports, target)

    def test_a_program_that_closes_while_it_starts_is_asked_again(self):
        seen, exchange = self.proxy('close', 'close', 'pass on')
        exchange()
        self.assertEqual(seen, ['close', 'close', 'pass on'])

    def test_every_name_for_a_closed_connection_means_ask_again(self):
        for error in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            seen, exchange = self.proxy('close', 'pass on')
            with patch.object(loopback, '_reached', side_effect=[error, True]):
                exchange()
            self.assertEqual(seen, ['close', 'pass on'])

    def test_a_program_that_always_closes_or_speaks_itself_does_not_pass(self):
        with patch.object(loopback, '_TIMEOUT', .4):
            self.assertRaises(TimeoutError, self.proxy(*['close'] * 40)[1])
        with self.assertRaisesRegex(VpnError, 'loopback_mismatch'):
            self.proxy('talk')[1]()

    def test_no_fallback_without_isolation(self):
        with patch('subprocess.Popen', side_effect=AssertionError):
            self.assertEqual(loopback.check('clash', None, None), 'loopback_unavailable')
            with (patch.object(loopback.sys, 'platform', 'linux'),
                  patch.object(os, 'geteuid', return_value=1000, create=True)):
                self.assertEqual(loopback.check('clash', None, None), 'loopback_unavailable')


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(_ARCHIVE) and os.environ.get(_SING),
                     'requires local macOS Mihomo archive and pinned sing-box')
class InstalledPairTests(unittest.TestCase):
    cli = fixture.ClientVersions.cli

    def setUp(self):
        attempts = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = self.home / 'PRIVATE-file'
        source.write_text('http://PRIVATE-login:PRIVATE-password@private-host.invalid:8443\n')
        source.chmod(0o600)
        self.output = self.home / 'PRIVATE-bundle'
        self.base = ['device-bundle', '--input', str(source), '--input-format', 'links',
                     '--output', str(self.output), '--confirm-owner', '--include-credentials',
                     '--confirm-credentials', '--with-manifest']
        data = self.home / 'local'
        dist.install(data, archive=Path(os.environ[_ARCHIVE]))
        binary, digest, tag = dist.resolve_pinned(data)
        self.mihomo = ['--check-client', 'clash', str(binary), digest, '--minimum-client', 'clash', tag[1:],
                       '--confirm-client-check', '--server-data', str(data), '--server-minimum', 'mihomo', tag[1:]]
        self.target = 'sing-box@' + os.environ[_SING + '_VERSION']
        self.sing = ['--check-client', self.target, os.environ[_SING], os.environ[_SING + '_SHA256'],
                     '--minimum-client', self.target, '1.11.0', '--server-minimum', 'sing-box', '1.11.0']

    def test_both_real_pairs_write_and_recheck(self):
        options = [*self.mihomo, *self.sing, _FLAG]
        args = ['--client', 'clash', '--client', self.target, *options]
        with patch.object(loopback, '_run', wraps=loopback._run) as launches:
            preview = self.cli(*args)
        self.assertEqual([r['client_check']['loopback_status'] for r in preview['clients']], ['passed'] * 2, preview)
        self.assertEqual(len(launches.call_args_list), 4)
        for call in launches.call_args_list:
            self.assertNotIn('private-host', json.dumps(call.args[-1]))
            self.assertNotIn('PRIVATE', json.dumps(call.args[-1]))
            self.assertFalse(call.args[0].exists())
        self.assertTrue(self.cli(*args, '--confirm', preview['confirmation'])['written'])
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', preview['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        self.assertEqual(self.cli(*options, '--table').count('compatible | passed'), 2)
        with patch.object(loopback, '_expect', side_effect=VpnError('loopback_mismatch')):
            failure = self.cli(*self.mihomo, *self.sing, _FLAG, '--reissue', str(self.home / 'new'), error=True)
        self.assertEqual(failure['code'], 'client_unverified')
        self.assertEqual([r['client_check']['status'] for r in failure['clients']], ['loopback_mismatch'] * 2)
        self.assertFalse((self.home / 'new').exists())

    def test_opt_in_required_and_approval_bound_to_check(self):
        args = ['--client', 'clash', *self.mihomo]
        with patch.object(loopback, '_probe', side_effect=AssertionError('unexpected probe')):
            plan = self.cli(*args)
            self.assertNotIn('loopback_status', plan['clients'][0]['client_check'])
            self.assertEqual(self.cli(*args[:-5], '--server-requirements', 'missing', _FLAG,
                                      error=True)['code'], 'server_probe_required')
            blocked = self.cli(*args[:-1], '2.0.0', _FLAG)
            self.assertEqual(blocked['clients'][0]['client_check']['loopback_status'], 'not_run')
        self.assertEqual(self.cli(*args, _FLAG, '--confirm', plan['confirmation'], error=True)['code'], 'plan_changed')
        with patch.object(loopback, '_expect', side_effect=TimeoutError):
            rejected = self.cli(*args, _FLAG)
        self.assertIsNone(rejected['confirmation'])
        self.assertEqual(rejected['clients'][0]['client_check']['status'], 'loopback_timeout')
        self.assertFalse(self.output.exists())
