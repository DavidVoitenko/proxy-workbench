"""Restarted clients, retained child handles and simulated OS replies only."""
from contextlib import nullcontext
import ctypes
import os
from pathlib import PurePosixPath, PureWindowsPath
import socket
import subprocess
import sys
import unittest
from unittest.mock import Mock, call, patch

from proxy_workbench.vpn.clients import app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.windows.test_port_windows184 import Windows, _PID, _row


HOST = '127.0.0.1'
APP = PurePosixPath('/usr/bin/nc')


class RestartedClient(unittest.TestCase):
    def setUp(self):
        self.client = Mock(family=socket.AF_INET)
        self.client.getsockopt.return_value = socket.SOCK_STREAM
        self.client.getsockname.return_value = (HOST, 51339)
        self.client.getpeername.return_value = (HOST, 51982)
        self.old = Mock(spec=subprocess.Popen, pid=_PID + 1)
        self.old.poll.return_value = 0
        self.new = Mock(spec=subprocess.Popen, pid=_PID, _handle=2**34)
        self.new.poll.return_value = None
        self.children = {self.old: APP, self.new: APP}

    def test_mac_only_considers_live_launches_and_keeps_caller_map(self):
        with (patch.object(sys, 'platform', 'darwin'),
              patch.object(mac, '_owns', return_value=True) as owns,
              patch.object(mac, '_process_path', return_value=APP) as image):
            self.assertEqual(routes.verified_child(self.client, self.children), (self.new, 'nc'))
            self.assertEqual(owns.call_args_list, [call(_PID, 51982, 51339, strict=True),
                                                  call(os.getpid(), 51339, 51982)])
            image.assert_called_once_with(_PID)
            self.assertEqual(self.children, {self.old: APP, self.new: APP})
            owns.reset_mock()
            self.new.poll.return_value = -9
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                routes.verified_child(self.client, self.children)
            owns.assert_not_called()

    def test_mac_unrelated_exit_during_startup_does_not_break_the_verified_stream(self):
        self.old.poll.side_effect = [None, 0, 0]
        self.client.recv.side_effect = [b'hello', b'']
        tunnel = Mock()
        with (patch.object(sys, 'platform', 'darwin'),
              patch.object(os, 'geteuid', return_value=501, create=True),
              patch.object(mac, '_owns', side_effect=lambda pid, *a, **kw: pid != self.old.pid),
              patch.object(mac, '_process_path', return_value=APP),
              patch.object(mac, '_bound', return_value=nullcontext((Mock(), Mock(), Mock()))),
              patch.object(mac, '_tunnel', return_value=nullcontext(tunnel)),
              patch.object(mac.select, 'select', return_value=([self.client], [], []))):
            name = mac.route_child(None, None, self.client, self.children, ['nc'], HOST, 19881)
        self.assertEqual(name, 'nc')
        tunnel.sendall.assert_called_once_with(b'hello')

    def test_mac_restart_never_reassigns_an_existing_stream(self):
        self.old.poll.return_value = None
        owner = self.old

        def owns(pid, *args, **kwargs):
            return pid in (os.getpid(), owner.pid)

        def startup(*args, **kwargs):
            nonlocal owner
            self.old.poll.return_value = 0
            owner = self.new
            return nullcontext((Mock(), Mock(), Mock()))

        with (patch.object(sys, 'platform', 'darwin'),
              patch.object(os, 'geteuid', return_value=501, create=True),
              patch.object(mac, '_owns', side_effect=owns),
              patch.object(mac, '_process_path', return_value=APP),
              patch.object(mac, '_bound', side_effect=startup) as core,
              patch.object(mac, '_tunnel') as connect,
              self.assertRaisesRegex(VpnError, '^unverified_client$')):
            mac.route_child(None, None, self.client, self.children, ['nc'], HOST, 19881)
        core.assert_called_once()
        connect.assert_not_called()

    def test_mac_unknown_status_is_not_an_exit(self):
        with patch.object(sys, 'platform', 'darwin'), patch.object(mac, '_identify') as query:
            for result in (False, '0', OSError('private')):
                self.old.poll.side_effect = [result]
                with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                    routes.verified_child(self.client, self.children)
            query.assert_not_called()

    def test_mac_other_connection_requires_complete_lsof_reply(self):
        self.old.poll.return_value = None

        def replies(other):
            return [subprocess.CompletedProcess([], 0, f'p{pid}\nf1\nn{HOST}:{pair}'.encode(), b'')
                    for pid, pair in ((self.old.pid, other), (_PID, f'51982->{HOST}:51339\n'),
                                      (os.getpid(), f'51339->{HOST}:51982\n'))]

        with (patch.object(sys, 'platform', 'darwin'),
              patch.object(mac, '_process_path', return_value=APP),
              patch.object(subprocess, 'run') as query):
            query.side_effect = replies(f'51982->{HOST}:51340\n')
            self.assertEqual(routes.verified_child(self.client, self.children), (self.new, 'nc'))
            for other in ('51982->\n', f'51982->{HOST}:5133', f'51982->{HOST}:051339\n',
                          f'51982->{HOST}:51339\n'):
                query.side_effect = replies(other)
                with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                    routes.verified_child(self.client, self.children)

    def test_windows_reused_pid_still_requires_new_handle_path_and_two_endpoints(self):
        api = Windows()
        path = PureWindowsPath('C:/Selected/app.exe')
        self.old.pid = self.new.pid
        children = {self.old: PureWindowsPath('C:/Old/app.exe'), self.new: path}

        def image(handle, flags, buf, size):
            self.assertEqual(handle, self.new._handle)
            buf.value = str(path)
            size._obj.value = len(buf.value)
            return 1

        api.QueryFullProcessImageNameW = Mock(side_effect=image)
        api.rows = [_row(51982, 51339), _row(51339, 51982, os.getpid())]
        with patch.object(sys, 'platform', 'win32'), patch.object(ctypes, 'WinDLL', api.load, create=True):
            self.assertEqual(routes.verified_child(self.client, children), (self.new, 'app.exe'))
            self.old.poll.return_value = None
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                routes.verified_child(self.client, children)
            self.old.poll.return_value = 1
            api.QueryFullProcessImageNameW.side_effect = ctypes.ArgumentError('private')
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                routes.verified_child(self.client, children)
