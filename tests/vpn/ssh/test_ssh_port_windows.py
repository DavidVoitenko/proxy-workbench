"""Simulate Windows files and replace ssh.exe with a local stdio fixture."""

import asyncio
import base64
import json
import ssl
import subprocess
import sys
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from httpcore._backends.anyio import AnyIOStream

from proxy_workbench import __main__
from proxy_workbench.vpn.ssh import port as ssh_port
from proxy_workbench.vpn.ssh import port_windows as win
from tests.support.offline_guard import offline_network


class WindowsPort(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.password = 'single-use-loopback-test'
        self.key = b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(32))
        self.pin = b'[93.184.216.34]:2222 ' + self.key + b'\r\n'
        self.args = [
            'ssh-port', '--server', '93.184.216.34', '--ssh-port', '2222', '--user', 'test',
            '--identity', r'C:\Key folder\identity', '--server-key', r'C:\Key folder\known_hosts',
            '--allow', 'service.example.test=93.184.216.35:8443', '--seconds', '2', '--check-https',
        ]
        self.session = object.__new__(win._Session)
        self.session.exe = PureWindowsPath(r'C:\Windows\System32\OpenSSH\ssh.exe')
        self.session.kernel = object()
        self.session.current = Mock(return_value=True)
        self.session.read = self.read
        self.enterContext(patch.object(win, 'session', side_effect=lambda: nullcontext(self.session)))
        self.job = self.enterContext(patch.object(win, '_own_children'))
        self.enterContext(patch.object(ssh_port, 'Path', return_value=Path(__file__)))
        self.enterContext(patch.object(ssh_port.wireguard_port, '_password', return_value=self.password))
        self.spawn = asyncio.create_subprocess_exec
        self.start = self.enterContext(patch.object(asyncio, 'create_subprocess_exec'))

    def read(self, path, *, private):
        key = b'-----BEGIN OPENSSH PRIVATE KEY-----\nfixture\n-----END OPENSSH PRIVATE KEY-----'
        return key if private else self.pin, ssh_port.wireguard_nm._stamp(Path(__file__).lstat())

    def call(self, args, expected=0):
        out, err = StringIO(), StringIO()
        platform = SimpleNamespace(platform='win32', stderr=err)
        with patch.object(ssh_port, 'sys', platform), redirect_stderr(err), redirect_stdout(out):
            self.assertEqual(__main__.main(args), expected, err.getvalue())
        for secret in (self.password, 'Key folder', 'PRIVATE KEY', '93.184.216.', 'service.example.test'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        return [json.loads(row) for row in (err if expected else out).getvalue().splitlines()]

    def test_preview_requires_exact_host_and_unchanged_review(self):
        preview, = self.call(self.args)
        self.assertEqual(preview['state'], 'preview')
        approval = ['--confirm', preview['confirm'], '--confirm-owner']
        self.call(self.args[:-1] + approval, 2)
        self.call(self.args + ['--allow', '93.184.216.36:443'] + approval, 2)
        self.call(self.args + ['--allow', '10.0.0.1:443'], 2)
        self.call(self.args + ['--server', 'localhost'], 2)
        self.call(['ssh-port', '--supervise'], 2)
        original = self.pin
        for bad in (self.key, b'* ' + self.key, b'93.184.216.34 ' + self.key, original * 2,
                    original.replace(b'2222', b'2223'), original + b'\x00'):
            self.pin = bad
            self.assertEqual(self.call(self.args, 2), [{'code': 'invalid_host_key'}])
        self.assertEqual(win._Session.host_key(SimpleNamespace(server='93.184.216.34', ssh_port=22),
                                               b'93.184.216.34 ' + self.key), self.key)
        self.job.assert_not_called()
        self.start.assert_not_awaited()

    def test_https_via_cli_uses_only_private_stdio_and_reaps_child(self):
        preview, = self.call(self.args)
        processes, handshakes = [], []

        async def handshake(stream, ssl_context, server_hostname=None, timeout=None):
            handshakes.append((server_hostname, ssl_context.check_hostname, ssl_context.verify_mode))
            return stream

        async def fixture(*command, **kwargs):
            self.job.assert_called_once()
            script = """
import sys
request = sys.stdin.buffer.readline()
headers = []
while (line := sys.stdin.buffer.readline()) not in (b'\\r\\n', b''):
    headers.append(line.lower())
if request == b'GET / HTTP/1.1\\r\\n' and b'host: service.example.test:8443\\r\\n' in headers:
    sys.stdout.buffer.write(b'HTTP/1.1 200 OK\\r\\nContent-Length: 2\\r\\n\\r\\nOK')
    sys.stdout.buffer.flush()
sys.stdin.buffer.read()
"""
            child = await self.spawn(sys.executable, '-c', script, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            processes.append(child)
            return child

        self.start.side_effect = fixture
        with patch.object(AnyIOStream, 'start_tls', handshake):
            events = self.call(self.args + ['--confirm', preview['confirm'], '--confirm-owner'])
        self.assertEqual([e['state'] for e in events], ['listening', 'https', 'closed'])
        self.assertEqual(events[0]['delivery'], 'unverified')
        self.assertEqual(events[1]['check']['result'], 'passed')
        self.assertEqual(handshakes, [('service.example.test', True, ssl.CERT_REQUIRED)])
        self.start.assert_awaited_once()
        command, kwargs = self.start.await_args
        self.assertEqual(command[:3], (str(self.session.exe), '-F', 'none'))
        self.assertEqual(command[-3:], ('-W', '93.184.216.35:8443', '93.184.216.34'))
        for option in ('StrictHostKeyChecking=yes', 'HostKeyAlgorithms=ssh-ed25519', 'IdentityAgent=none',
                       'IdentitiesOnly=yes', 'BatchMode=yes', '-N', '-T', 'UpdateHostKeys=no',
                       'UserKnownHostsFile="C:/Key folder/known_hosts"', 'GlobalKnownHostsFile="C:/Key folder/known_hosts"'):
            self.assertIn(option, command)
        self.assertFalse({'-L', '-R', '-D', '-n'} & set(command))
        self.assertEqual({**kwargs['env'], 'ProgramData': None}, {'SystemRoot': r'C:\Windows', 'ProgramData': None})
        self.assertTrue(kwargs['env']['ProgramData'].endswith('ProgramData'))     # ssh.exe says nothing and ends without it.
        self.assertEqual((kwargs['stdin'], kwargs['stdout'], kwargs['stderr']),
                         (subprocess.PIPE, subprocess.PIPE, subprocess.DEVNULL))
        self.assertNotIn(self.password, str(self.start.await_args))
        self.assertIsNotNone(processes[0].returncode)

    def test_rejected_client_never_starts_ssh(self):
        async def sample():
            stop, out = [], StringIO()
            args = SimpleNamespace(port=0, seconds=4)
            plan = {
                'windows': self.session, 'stamps': (), 'address': '93.184.216.35',
                'service': 443, 'label': 'service.example.test',
            }
            with redirect_stdout(out):
                listener = asyncio.create_task(ssh_port._listen(
                    args, plan, self.password.encode(), None, [], stop, lambda: True))
                try:
                    while not out.getvalue():
                        await asyncio.sleep(.01)
                    port = json.loads(out.getvalue())['port']
                    for password, host, service in (
                        ('wrong', plan['label'], 443),
                        (self.password, 'other.example.test', 443),
                        (self.password, plan['label'], 8443),
                    ):
                        reader, writer = await asyncio.open_connection('127.0.0.1', port)
                        writer.write(b'\x05\x01\x02\x01\x09workbench' + bytes([len(password)]) + password.encode()
                                     + b'\x05\x01\x00\x03' + bytes([len(host)]) + host.encode()
                                     + service.to_bytes(2, 'big'))
                        data = await reader.read()
                        writer.close()
                        await writer.wait_closed()
                        self.assertIn(data, (b'\x05\x02\x01\x01', b'\x05\x02\x01\x00\x05\x02\x00\x01' + bytes(6)))
                finally:
                    stop.append(True)
                    await listener

        asyncio.run(asyncio.wait_for(sample(), 6))
        self.start.assert_not_awaited()

    def test_lost_file_and_job_failure_do_not_launch(self):
        preview, = self.call(self.args)
        approval = [*self.args, '--confirm', preview['confirm'], '--confirm-owner']
        self.session.current.side_effect = [True, False]
        self.assertEqual(self.call(approval, 2), [{'code': 'review_changed'}])
        self.job.assert_not_called()
        self.session.current.side_effect = None
        self.job.side_effect = ssh_port.VpnError('ssh_unavailable')
        self.assertEqual(self.call(approval, 2), [{'code': 'ssh_unavailable'}])
        self.start.assert_not_awaited()

    def test_unconfirmed_cleanup_is_recorded(self):
        process = Mock(returncode=None, communicate=AsyncMock(side_effect=TimeoutError))
        asyncio.run(self.session.finish(process))
        process.kill.assert_called_once()
        self.assertTrue(self.session.failed)

    def test_local_paths_and_explicit_owner_only_dacl(self):
        for name in ('id', r'\\share\key', r'C:\a\..\id', r'C:\a\id:stream', r'C:\a\NUL', r'C:\%s\id'):
            with self.assertRaises(ssh_port.VpnError):
                win._path(name)
        sid = 'S-1-5-21-1-2-3-1234'
        dacl = f'O:{sid}D:P(A;;FA;;;{sid})'
        self.assertTrue(win._private(dacl, sid))
        self.assertTrue(win._private(dacl.replace('P(A;;FA', 'PAI(A;;FR'), sid))
        for bad in (dacl + '(A;;FR;;;WD)', dacl.replace('D:P', 'D:'), dacl.replace(sid, 'SY', 1),
                    dacl.replace('A;;', 'A;ID;'), dacl.replace('FA', 'FW')):
            self.assertFalse(win._private(bad, sid))


class JobOwnership(unittest.TestCase):
    def test_process_group_cannot_start_without_kill_on_close(self):
        for configured, assigned in ((False, False), (True, False), (True, True)):
            kernel = Mock()
            kernel.CreateJobObjectW.return_value = 19
            kernel.SetInformationJobObject.return_value = configured
            kernel.AssignProcessToJobObject.return_value = assigned
            if assigned:
                win._own_children(kernel)
                kernel.CloseHandle.assert_not_called()
            else:
                with self.assertRaises(ssh_port.VpnError):
                    win._own_children(kernel)
                kernel.CloseHandle.assert_called_once()
            self.assertEqual(kernel.AssignProcessToJobObject.called, configured)
            job, kind, limits, _ = kernel.SetInformationJobObject.call_args.args
            self.assertEqual((job.value, kind, limits._obj.flags), (19, 9, 0x2000))
