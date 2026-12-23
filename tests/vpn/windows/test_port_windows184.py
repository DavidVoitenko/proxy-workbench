"""Simulated Windows kernel replies and real loopback sockets. No native core."""
from contextlib import nullcontext, redirect_stdout
import ctypes
import hashlib
from http.server import ThreadingHTTPServer
import io
import json
import os
from pathlib import Path, PureWindowsPath
import socket
from socketserver import BaseRequestHandler, ThreadingTCPServer
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__ as cli
from proxy_workbench.desktop.updates import desktop_install as desktop_updates_install
from proxy_workbench.vpn.windows import port as win
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_controller import Core, FakeCore


_PID = os.getpid() + 100
_ADDR = '127.0.0.1'


def _row(port, other=0, owner=_PID, *, address=_ADDR, state=None, created=123):
    return struct.pack('<I4sI4sIIq16Q', state or (5 if other else 2), socket.inet_aton(address),
                       socket.htons(port), socket.inet_aton(_ADDR) if other else bytes(4),
                       socket.htons(other), owner, created, *range(16))


class Windows:
    def __init__(self):
        self.rows = []
        self.ipv6 = []
        self.error = 0
        self.size = None
        self.GetProcessId = Mock(return_value=_PID)
        self.GetExtendedTcpTable = Mock(side_effect=self.table)

    def load(self, name, *, winmode):
        assert name in ('kernel32.dll', 'iphlpapi.dll') and winmode == 0x800
        return self

    def table(self, buf, size, order, family, kind, reserved):
        assert order == reserved == 0 and (family, kind) in ((2, 8), (23, 3))
        rows = self.rows if family == 2 else self.ipv6
        data = struct.pack('<I4x' if family == 2 else '<I', len(rows)) + b''.join(rows)
        ctypes.memmove(buf, data, len(data))
        size._obj.value = self.size if self.size is not None else len(data)
        return self.error


class Ownership(unittest.TestCase):
    def setUp(self):
        self.api = Windows()
        self.enterContext(patch.object(win.c, 'WinDLL', self.api.load, create=True))
        self.ports = win.vpn_core.Bindings(51339, 45672)
        self.peer = win.Peer(51982, 45672)
        self.child = SimpleNamespace(pid=_PID, _handle=2**34, poll=Mock(return_value=None))
        self.api.rows = [_row(51339), _row(45672), _row(45672, 51982), _row(51982, 45672, os.getpid())]
        self.owner = win._Owner(self.child, self.ports)

    def owned(self):
        return self.owner.owns(self.peer, self.ports.control_port)

    def test_exact_connected_pair_and_live_handle_required(self):
        self.api.rows.append(_row(45672, 61924, _PID + 3))
        self.assertTrue(self.owned())
        self.api.GetProcessId.assert_called_with(2**34)
        for index in range(4):
            row = self.api.rows.pop(index)
            self.assertFalse(self.owned())
            self.api.rows.insert(index, row)
            self.api.rows.append(row)
            self.assertFalse(self.owned())
            self.api.rows.pop()
        self.api.GetProcessId.return_value = _PID + 1
        self.assertFalse(self.owned())
        self.api.GetProcessId.return_value = _PID
        self.child.poll.side_effect = [None, 0]
        self.assertFalse(self.owned())

    def test_untrusted_or_ambiguous_evidence(self):
        for index, row in ((0, _row(51339, owner=_PID + 1)), (1, _row(45672, address='0.0.0.0')),
                           (2, _row(45672, 51982, _PID + 1)), (2, _row(45672, 51982, state=8)),
                           (2, _row(45672, 51982, address='127.0.0.2')), (3, _row(51982, 45672, _PID))):
            original = self.api.rows[index]
            self.api.rows[index] = row
            self.assertFalse(self.owned())
            self.api.rows[index] = original
        self.api.ipv6 = [bytes(20) + struct.pack('!H', 45672) + bytes(34)]
        self.assertFalse(self.owned())
        self.api.ipv6.clear()
        for size in (0, 3, 4, 4 + 24 * 4 - 1, 8 + 160 * 4 - 1, 0xffffffff):
            self.api.size = size
            self.assertFalse(self.owned())
        self.api.size = None
        self.api.error = 122
        self.assertFalse(self.owned())
        self.api.GetExtendedTcpTable.side_effect = OSError('private kernel failure')
        self.assertFalse(self.owned())

    def test_listener_cannot_disappear_or_rebind_while_starting(self):
        self.api.rows = [_row(45672)]
        self.assertFalse(self.owner.check())
        for rows in ([], [_row(45672, created=124), _row(51339)]):
            self.api.rows = rows
            with self.assertRaisesRegex(win.VpnError, 'not_owned'):
                self.owner.check()

    def test_extra_child_listener_and_wrong_service(self):
        self.assertFalse(self.owner.owns(self.peer, self.ports.mixed_port))
        self.api.rows.append(_row(45000))
        self.assertFalse(self.owned())
        self.api.rows[-1] = _row(45000, owner=_PID + 2)
        self.assertTrue(self.owned())
        self.api.ipv6 = [bytes(20) + struct.pack('<I24xII', socket.htons(45000), 2, _PID)]
        self.assertFalse(self.owned())

    def test_replacement_handle_or_pid_is_never_adopted(self):
        self.assertTrue(self.owned())
        self.child._handle += 1
        self.assertFalse(self.owned())
        self.child._handle -= 1
        self.child.pid = self.api.GetProcessId.return_value = _PID + 1
        self.api.rows = [_row(51339, owner=_PID + 1), _row(45672, owner=_PID + 1)]
        with self.assertRaisesRegex(win.VpnError, 'not_owned'):
            self.owner.check()

    def test_require_creation_time_for_every_relevant_socket(self):
        self.assertTrue(self.owned())
        for index, row in enumerate(self.api.rows):
            for created in (0, -1, 124):
                self.api.rows[index] = row[:24] + struct.pack('<q', created) + row[32:]
                self.assertFalse(self.owned())
            self.api.rows[index] = row

    def test_reject_out_of_scope_peer(self):
        for peer in (None, win.Peer(51982, 45673), win.Peer(True, 45672), win.Peer(51339, 45672)):
            self.peer = peer
            self.assertFalse(self.owned())


class _Socks(BaseRequestHandler):
    def handle(self):
        with self.request.makefile('rb') as stream:
            self.request.settimeout(2)
            if stream.read(4) != b'\x05\x02\x00\x02':
                return
            self.server.on_greeting()
            self.request.sendall(self.server.method)
            if self.server.method != b'\x05\x02':
                return
            if stream.read(11) != b'\x01\x09workbench':
                return
            size = stream.read(1)[0]
            accepted = stream.read(size) == self.server.password
            self.server.results.append(accepted)
            self.request.sendall(b'\x01' + bytes([0 if accepted or self.server.allow_all else 1]))


class Probe(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.api = Windows()
        self.enterContext(patch.object(win.c, 'WinDLL', self.api.load, create=True))
        self.enterContext(patch.object(win, 'sys', SimpleNamespace(platform='win32', version_info=(3, 13))))
        self.enterContext(patch.object(win.vpn_local_routes, '_windows_directory',
                                       return_value=PureWindowsPath('C:/Windows/System32')))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        binary = self.folder / 'fixture.exe'
        binary.write_bytes(b'fixture')
        binary.chmod(0o600)
        self.pin = (binary, hashlib.sha256(b'fixture').hexdigest(), 'v1.19.35')
        self.enterContext(patch.object(win.vpn_distribution, 'resolve_pinned', return_value=self.pin))
        self.enterContext(patch.object(desktop_updates_install, '_pin', side_effect=lambda path: nullcontext()))
        self.start = self.enterContext(patch.object(win.subprocess, 'Popen', side_effect=self.launch))
        self.connect = socket.create_connection
        self.enterContext(patch.object(socket, 'create_connection', side_effect=self.track))
        self.connections = 0
        self.refuse = 0
        self.allow_all = False
        self.method = b'\x05\x02'
        self.on_greeting = lambda: None
        self.on_launch = lambda child: None

    def track(self, endpoint, *args, **kwargs):
        sock = self.connect(endpoint, *args, **kwargs)
        self.connections += 1
        source, target = sock.getsockname()[1], endpoint[1]
        owner = _PID + (self.connections == self.refuse)
        self.api.rows = self.listeners + [_row(target, source, owner), _row(source, target, os.getpid())]
        return sock

    def launch(self, argv, **kwargs):
        self.assertEqual(argv[1:], ['-d', str(kwargs['cwd']), '-f', '-'])
        self.exe = Path(argv[0])
        self.assertEqual(self.exe.read_bytes(), b'fixture')
        self.assertEqual(kwargs['stdin'], win.subprocess.PIPE)
        self.assertNotIn('PATH', kwargs['env'])
        self.child = Mock(pid=_PID, _handle=56, poll=Mock(return_value=None), returncode=None)
        self.child.stdin = Mock()
        self.child.stdin.__enter__ = Mock(return_value=self.child.stdin)
        self.child.stdin.__exit__ = Mock(return_value=None)
        self.child.stdin.write.side_effect = lambda content: self.start_servers(json.loads(content))
        self.on_launch(self.child)
        return self.child

    def start_servers(self, config):
        self.assertEqual(config['rules'], ['MATCH,REJECT'])
        self.assertFalse(config['allow-lan'] or config['tun']['enable'] or config['dns']['enable'])
        self.assertNotIn('proxies', config)
        port = int(config['external-controller'].split(':')[1])
        controller = ThreadingHTTPServer((_ADDR, port), FakeCore)
        self.addCleanup(controller.server_close)
        self.core = controller.core = Core(self.folder, config['secret'])
        self.mixed_port = config['mixed-port']
        mixed = ThreadingTCPServer((_ADDR, self.mixed_port), _Socks)
        self.addCleanup(mixed.server_close)
        self.results = mixed.results = []
        mixed.allow_all = self.allow_all
        mixed.method = self.method
        mixed.on_greeting = self.on_greeting
        mixed.password = config['authentication'][0].split(':')[1].encode()
        self.listeners = [_row(port), _row(config['mixed-port'])]
        self.api.rows = self.listeners
        for server in (controller, mixed):
            thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
            thread.start()
            self.addCleanup(thread.join, 2)
            self.addCleanup(server.shutdown)

    def invoke(self, expected, *, exited=False):
        with redirect_stdout(io.StringIO()) as output:
            result = cli.main(['vpn-port-windows', '--data', str(self.folder)])
        self.assertEqual(json.loads(output.getvalue()), expected)
        self.assertEqual(result, 0 if expected['ok'] else 2)
        if exited:
            self.child.kill.assert_not_called()
        else:
            self.child.kill.assert_called_once()
        self.child.wait.assert_called_once_with(timeout=5)
        self.assertFalse(self.exe.exists())

    def test_cli_loopback_only(self):
        self.invoke(dict(ok=True, version='v1.19.35', child_stopped=True, socks5=True, controller=True))
        self.assertEqual([request[2] for request in self.core.requests], [False, True])
        self.assertEqual(self.results, [False, True])

    def test_refuse_before_bearer(self):
        self.refuse = 2
        self.invoke(dict(ok=False, code='not_owned'))
        self.assertEqual([request[2] for request in self.core.requests], [False])
        self.assertEqual(self.results, [])

    def test_refuse_before_password(self):
        self.refuse = 4
        self.invoke(dict(ok=False, code='not_owned'))
        self.assertEqual(self.results, [False])

    def test_rebind_after_greeting_stops_before_password(self):
        def replace():
            if self.connections == 4:
                self.api.rows[1] = _row(self.mixed_port, created=124)

        self.on_greeting = replace
        self.invoke(dict(ok=False, code='not_owned'))
        self.assertEqual(self.results, [False])

    def test_api_error_after_greeting_stops_before_password(self):
        def fail():
            if self.connections == 4:
                self.api.GetExtendedTcpTable.side_effect = OSError('private kernel failure')

        self.on_greeting = fail
        self.invoke(dict(ok=False, code='not_owned'))
        self.assertEqual(self.results, [False])

    def test_child_exit_after_greeting_stops_before_password(self):
        def stop():
            if self.connections == 4:
                self.child.returncode = self.child.poll.return_value = 0

        self.on_greeting = stop
        self.invoke(dict(ok=False, code='not_owned'), exited=True)
        self.assertEqual(self.results, [False])

    def test_exit_after_authentication_does_not_report_success(self):
        authenticate = win._authenticate

        def exit_early(child, *args):
            authenticate(child, *args)
            child.returncode = child.poll.return_value = 0

        with patch.object(win, '_authenticate', exit_early):
            self.invoke(dict(ok=False, code='not_owned'), exited=True)
        self.assertEqual(self.results, [False, True])

    def test_exit_during_termination_is_not_success(self):
        def stop(child):
            child.kill.side_effect = lambda: setattr(child, 'returncode', 0)

        self.on_launch = stop
        self.invoke(dict(ok=False, code='not_owned'))

    def test_failed_poll_still_attempts_cleanup(self):
        def fail(child):
            child.poll.side_effect = OSError('private kernel failure')

        self.on_launch = fail
        self.invoke(dict(ok=False, code='check_unavailable'))

    def test_cleanup_timeout_is_redacted_and_fails(self):
        def fail(child):
            child.wait.side_effect = win.subprocess.TimeoutExpired('private command', 5)

        self.on_launch = fail
        self.invoke(dict(ok=False, code='check_unavailable'))

    def test_no_password_sent_if_anonymous_method_accepted(self):
        self.method = b'\x05\x00'
        self.invoke(dict(ok=False, code='auth_not_enforced'))
        self.assertEqual(self.results, [])

    def test_truncated_greeting(self):
        self.method = b'\x05'
        self.invoke(dict(ok=False, code='auth_unconfirmed'))
        self.assertEqual(self.results, [])

    def test_wrong_password_must_fail(self):
        self.allow_all = True
        self.invoke(dict(ok=False, code='auth_unconfirmed'))
        self.assertEqual(self.results, [False])

    def test_no_launch_on_changed_binary(self):
        self.pin[0].write_bytes(b'changed')
        with self.assertRaisesRegex(win.VpnError, 'binary_mismatch'):
            win.check(self.folder)
        self.start.assert_not_called()
