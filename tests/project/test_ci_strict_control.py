"""Private gateway control failures without a subprocess or a real socket."""
import stat
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from proxy_workbench.gateway import allowlist_from_usage_linux as linux
from proxy_workbench.gateway.group_plan import PlanError


class StrictControl(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(linux, 'sys', SimpleNamespace(platform='linux', executable='python')))
        system = self.enterContext(patch.object(linux, 'os'))
        system.geteuid.return_value = 1000
        self.stream = system.fstat.return_value
        self.stream.st_mode = stat.S_IFIFO
        self.net = self.enterContext(patch.object(linux, 'socket'))
        self.parent, self.child = MagicMock(), MagicMock()
        self.net.socketpair.return_value = self.parent, self.child
        self.net.recv_fds.return_value = b'bound', [5], 0, None
        sock = self.net.socket.return_value.__enter__.return_value
        sock.type = self.net.SOCK_STREAM
        sock.getsockname.return_value = ('127.0.0.1', 8171)
        self.spawn = self.enterContext(patch.object(linux.subprocess, 'Popen'))
        self.proc = self.spawn.return_value.__enter__.return_value
        self.proc.poll.return_value = None

    def test_refuse_socket_stdio_before_helper_start(self):
        self.stream.st_mode = stat.S_IFSOCK
        with self.assertRaisesRegex(PlanError, '^isolation_unavailable$'):
            with linux.isolated(['job'], 8171, {}):
                self.fail('unexpected gateway')
        self.spawn.assert_not_called()

    def test_failed_setup_never_signals_exec(self):
        self.net.recv_fds.return_value = b'', [], 0, None
        with self.assertRaisesRegex(PlanError, '^isolation_unavailable$'):
            with linux.isolated(['job'], 8171, {}):
                self.fail('unexpected gateway')
        self.parent.sendall.assert_not_called()
        self.proc.kill.assert_called_once()

    def test_timeout_stops_supervisor(self):
        self.proc.wait.side_effect = subprocess.TimeoutExpired('job', 2)
        with linux.isolated(['job'], 8171, {}) as (_, start):
            self.parent.sendall.assert_not_called()
            self.assertEqual(start(2), 124)
        self.parent.sendall.assert_called_once_with(b'run')
        self.proc.wait.assert_called_once_with(2)
        self.proc.kill.assert_called_once()

    def test_missing_exec_acknowledgement_is_an_error(self):
        self.proc.wait.return_value = 0
        self.parent.recv.return_value = b''
        with linux.isolated(['job'], 8171, {}) as (_, start):
            with self.assertRaisesRegex(PlanError, '^launch_failed$'):
                start(2)
