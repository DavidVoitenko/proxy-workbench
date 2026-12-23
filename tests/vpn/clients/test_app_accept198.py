"""Authenticated app selection with explicit children, no host network changes."""
import ctypes
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import socket
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.clients import app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.vpn.windows.test_port_windows184 import Windows, _PID, _row

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[3] / 'packaging'), *sys.path]):
    import verify_app_routes as lab


class ChildRoutes(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and sys.platform == 'darwin',
                         'requires the locally pinned macOS Mihomo archive')
    def test_real_children_switch_actions_and_unlisted_gets_no_exit(self):
        result = lab.run(Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']), macos_children=True)
        self.assertTrue(result['ok'])
        self.assertEqual(result['macos_children'], dict(
            rule='IN-USER', verified_owners=True, direct_requests=0,
            checks=[dict(curl=200, nc=502, rejected_by='IN-USER'), dict(curl=502, nc=200, rejected_by='MATCH')]))

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS child sandbox')
    def test_foreign_first_socket_stops_before_core_connection(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        directory = Path(self.enterContext(lab.tempfile.TemporaryDirectory())).resolve()
        spawn = subprocess.Popen

        def connect_first(command, **kwargs):
            if Path('/usr/bin/nc') in command:
                client = self.enterContext(socket.create_connection((lab.HOST, int(command[-1])), timeout=2))
                client.sendall(b'GET /fixture HTTP/1.1\r\n\r\n')
            return spawn(command, **kwargs)

        with (patch.object(subprocess, 'Popen', side_effect=connect_first),
              patch.object(lab, '_macos_connection') as core, patch.object(mac, '_process_path') as path,
              self.assertRaisesRegex(VpnError, 'unverified_client')):
            lab._child_requests(directory, None, None, '127.0.0.1:19882')
        core.assert_not_called()
        path.assert_not_called()


class IdentifyClient(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.client = Mock(family=socket.AF_INET)
        self.client.getsockopt.return_value = socket.SOCK_STREAM
        self.client.getsockname.return_value = (lab.HOST, 51339)
        self.client.getpeername.return_value = (lab.HOST, 51982)
        self.child = Mock(spec=subprocess.Popen, pid=_PID, _handle=2**34)
        self.child.poll.return_value = None

    def test_mac_requires_one_live_child_and_exact_executable(self):
        other = Mock(spec=subprocess.Popen, pid=_PID + 1)
        other.poll.return_value = None
        children = {self.child: PurePosixPath('/usr/bin/curl'), other: PurePosixPath('/usr/bin/nc')}
        with (patch.object(sys, 'platform', 'darwin'), patch.object(mac, '_owns') as owns,
              patch.object(mac, '_process_path', return_value=children[other]) as path):
            owns.side_effect = [False, True, True]
            self.assertEqual(routes.verified_child(self.client, children), (other, 'nc'))
            path.assert_called_once_with(other.pid)
            for checks in ([True, True], [False, False], [False, True, False], [True, False, True]):
                owns.side_effect = checks
                with self.assertRaisesRegex(VpnError, 'unverified_client'):
                    routes.verified_child(self.client, children)
            owns.side_effect = [False, True, True]
            other.poll.side_effect = [None, None, 1]
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                routes.verified_child(self.client, children)

    def test_windows_only_queries_the_retained_handle_of_the_matched_child(self):
        api = Windows()
        exe = PureWindowsPath('C:/Selected/app.exe')

        def image(handle, flags, buf, size):
            self.assertEqual((handle, flags), (self.child._handle, 0))
            buf.value = str(exe)
            size._obj.value = len(buf.value)
            return 1

        api.QueryFullProcessImageNameW = Mock(side_effect=image)
        client = _row(51982, 51339)
        server = _row(51339, 51982, os.getpid())
        api.rows = [client, server, _row(51983, 51339, _PID + 1)]
        with patch.object(sys, 'platform', 'win32'), patch.object(ctypes, 'WinDLL', api.load, create=True):
            self.assertEqual(routes.verified_child(self.client, {self.child: exe}), (self.child, 'app.exe'))
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                routes.verified_child(self.client, {self.child: PureWindowsPath('C:/Other/app.exe')})
            api.QueryFullProcessImageNameW.reset_mock()
            for rows in ([client], [server], [client, client, server], [client, server, server],
                         [client, _row(51339, 51982, _PID + 1)], [_row(51982, 51339, _PID + 1), server],
                         [_row(51982, 51339, created=0), server], [_row(51982, 51339, state=8), server]):
                api.rows = rows
                with self.assertRaisesRegex(VpnError, 'unverified_client'):
                    routes.verified_child(self.client, {self.child: exe})
            api.rows = [client, server]
            api.GetProcessId.return_value = _PID + 1
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                routes.verified_child(self.client, {self.child: exe})
            api.QueryFullProcessImageNameW.assert_not_called()
            api.GetProcessId.return_value = _PID
            api.GetExtendedTcpTable.side_effect = OSError('private kernel failure')
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                routes.verified_child(self.client, {self.child: exe})

    @unittest.skipUnless(sys.platform == 'win32', 'requires native Windows process handles')
    def test_windows_native_owned_python(self):
        executable = Path(sys._base_executable).resolve()
        with socket.socket() as listener:
            listener.bind((lab.HOST, 0))
            listener.listen(1)
            listener.settimeout(8)
            script = ("import socket, sys; s = socket.create_connection(('127.0.0.1', int(sys.argv[1])), 8); "
                      "s.recv(1); s.close()")
            child = subprocess.Popen([executable, '-I', '-S', '-B', '-c', script, str(listener.getsockname()[1])],
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with listener.accept()[0] as client:
                    self.assertEqual(routes.verified_child(client, {child: executable}), (child, executable.name))
                    with self.assertRaisesRegex(VpnError, 'unverified_client'):
                        routes.verified_child(client, {child: executable.with_name('other.exe')})
                    client.sendall(b'x')
                self.assertEqual(child.wait(timeout=3), 0)
            finally:
                lab._stop(child)
