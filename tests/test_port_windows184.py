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

from proxy_workbench import desktop_updates_install, vpn_port_windows as win
from tests.offline_guard import offline_network
from tests.test_vpn_controller import Core, FakeCore


_PID = os.getpid() + 100
_ADDR = '127.0.0.1'


def _row(port, other=0, owner=_PID, *, address=_ADDR, state=None):
    return struct.pack('<I4sI4sII', state or (5 if other else 2), socket.inet_aton(address),
                       socket.htons(port), socket.inet_aton(_ADDR) if other else bytes(4),
                       socket.htons(other), owner)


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
        assert order == reserved == 0 and (family, kind) in ((2, 5), (23, 3))
        rows = self.rows if family == 2 else self.ipv6
        data = struct.pack('<I', len(rows)) + b''.join(rows)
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

    def owned(self):
        return win._owned(self.child, self.ports, self.peer)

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
        for size in (0, 3, 4, 4 + 24 * 4 - 1, 0xffffffff):
            self.api.size = size
            self.assertFalse(self.owned())
        self.api.size = None
        self.api.error = 122
        self.assertFalse(self.owned())
        self.api.GetExtendedTcpTable.side_effect = OSError('private kernel failure')
        self.assertFalse(self.owned())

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
            self.request.sendall(b'\x05\x02')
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
        self.child = Mock(pid=_PID, _handle=56, poll=Mock(return_value=None))
        self.child.stdin = Mock()
        self.child.stdin.__enter__ = Mock(return_value=self.child.stdin)
        self.child.stdin.__exit__ = Mock(return_value=None)
        self.child.stdin.write.side_effect = lambda content: self.start_servers(json.loads(content))
        return nullcontext(self.child)

    def start_servers(self, config):
        self.assertEqual(config['rules'], ['MATCH,REJECT'])
        self.assertFalse(config['allow-lan'] or config['tun']['enable'] or config['dns']['enable'])
        self.assertNotIn('proxies', config)
        port = int(config['external-controller'].split(':')[1])
        controller = ThreadingHTTPServer((_ADDR, port), FakeCore)
        self.addCleanup(controller.server_close)
        self.core = controller.core = Core(self.folder, config['secret'])
        mixed = ThreadingTCPServer((_ADDR, config['mixed-port']), _Socks)
        self.addCleanup(mixed.server_close)
        self.results = mixed.results = []
        mixed.allow_all = self.allow_all
        mixed.password = config['authentication'][0].split(':')[1].encode()
        self.listeners = [_row(port), _row(config['mixed-port'])]
        self.api.rows = self.listeners
        for server in (controller, mixed):
            thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
            thread.start()
            self.addCleanup(thread.join, 2)
            self.addCleanup(server.shutdown)

    def invoke(self, expected):
        with redirect_stdout(io.StringIO()) as output:
            result = win.main(['--data', str(self.folder)])
        self.assertEqual(json.loads(output.getvalue()), expected)
        self.assertEqual(result, 0 if expected['ok'] else 2)
        self.child.kill.assert_called_once()
        self.child.wait.assert_called_once()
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

    def test_wrong_password_must_fail(self):
        self.allow_all = True
        self.invoke(dict(ok=False, code='auth_unconfirmed'))
        self.assertEqual(self.results, [False])

    def test_no_launch_on_changed_binary(self):
        self.pin[0].write_bytes(b'changed')
        with self.assertRaisesRegex(win.VpnError, 'binary_mismatch'):
            win.check(self.folder)
        self.start.assert_not_called()
