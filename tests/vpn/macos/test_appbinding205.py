"""One fixed loopback destination, chosen by the launcher, never by client bytes."""
from contextlib import nullcontext
import os
from pathlib import Path, PurePosixPath
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


HOST = '127.0.0.1'


class ChildBinding(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'),
                         'requires the locally pinned macOS Mihomo archive')
    def test_one_port_two_live_children_only_the_selected_executable_reaches_the_exit(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[3] / 'packaging'), *sys.path]):
            from vpn_relay_fixture import local_relays

        directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = directory / 'data'
        mac.vpn_distribution.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        relays = self.enterContext(local_relays(True))
        listener = self.enterContext(socket.socket())
        listener.bind((HOST, 0))
        listener.listen(3)
        listener.settimeout(8)
        port = listener.getsockname()[1]
        children = {}

        def start(executable, *args):
            child = subprocess.Popen(['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(directory),
                                      '-p', mac._CLIENT_SANDBOX.format(port=port), executable, *args],
                                     cwd=directory, env={'HOME': str(directory), 'TMPDIR': str(directory)},
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            self.addCleanup(child.stdout.close)
            self.addCleanup(child.stdin.close)
            self.addCleanup(child.wait, timeout=3)
            self.addCleanup(child.kill)
            children[child] = executable
            return child, self.enterContext(listener.accept()[0])

        def route(client, approved, **kwargs):
            return mac.route_child(data, relays.exits[0], client, approved, ['nc'], HOST, relays.trap.server_port,
                                   include_credentials=True, confirm=True, **kwargs)

        nc, accepted = start(Path('/usr/bin/nc'), '-n', '-w', '20', HOST, str(port))
        nc.stdin.write(b'GET /fixture HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
        nc.stdin.flush()
        curl, blocked = start(Path('/usr/bin/curl'), '--disable', '--silent', '--max-time', '20',
                              f'http://{HOST}:{port}/fixture')
        self.enterContext(socket.create_connection((HOST, port), timeout=3))
        foreign = self.enterContext(listener.accept()[0])
        with patch.object(mac, '_bound', side_effect=AssertionError('unexpected core')):
            for options in ({}, {'blocked_apps': ['curl']}):
                with self.assertRaisesRegex(VpnError, '^app_blocked$'):
                    route(blocked, children, **options)
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                route(accepted, {nc: Path('/tmp/nc'), curl: children[curl]})
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                route(foreign, children)

        self.assertEqual(route(accepted, children, blocked_apps=['curl']), 'nc')
        accepted.close()
        self.assertEqual(nc.wait(timeout=3), 0)
        self.assertEqual(nc.stdout.read(4096).partition(b'\r\n\r\n')[2], relays.first.marker)
        self.assertTrue(relays.first.tunnel)
        self.assertEqual(relays.first.seen, 1)
        self.assertFalse(relays.first.invalid)
        for other in (relays.second, relays.trap):
            self.assertFalse(other.tunnel or other.seen or other.invalid)

    def test_lsof_failure_or_duplicate_descriptor_is_not_a_negative_match(self):
        row = b'f4\nn127.0.0.1:50123->127.0.0.1:50234\n'
        one = b'p1200\n' + row
        with patch.object(subprocess, 'run') as check:
            check.return_value = subprocess.CompletedProcess([], 1, b'', b'')
            self.assertFalse(mac._owns(1200, 50123, 50234, strict=True))
            for status, output, error in ((1, b'', b'error'), (0, one, b'warning'), (0, b'', b''),
                                          (0, one + b'p1201\n' + row, b''), (0, one + row, b'')):
                check.return_value = subprocess.CompletedProcess([], status, output, error)
                with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                    mac._owns(1200, 50123, 50234, strict=True)

    def test_unknown_owner_during_startup_and_before_each_send(self):
        self.enterContext(patch.object(sys, 'platform', 'darwin'))
        self.enterContext(patch.object(os, 'geteuid', return_value=501, create=True))
        self.enterContext(patch.object(mac, '_app', return_value='Python'))
        child = Mock(spec=subprocess.Popen, pid=54321)
        child.poll.return_value = None
        client = Mock(family=socket.AF_INET)
        client.getsockopt.return_value = socket.SOCK_STREAM
        client.getsockname.return_value = (HOST, 50100)
        client.getpeername.return_value = (HOST, 50101)
        client.recv.return_value = b'private request'
        tunnel = Mock()
        tunnel.recv.return_value = b'private reply'
        children = {child: PurePosixPath('/usr/bin/nc')}

        def route():
            mac.route_child(None, None, client, children, ['nc'], HOST, 19881)

        with (patch.object(mac, '_bound', return_value=nullcontext((Mock(), Mock(), Mock()))) as core,
              patch.object(mac, '_tunnel', return_value=nullcontext(tunnel)) as connect,
              patch.object(mac, '_owns', return_value=True) as owns,
              patch.object(mac, '_process_path', return_value=children[child]) as path):
            duplicate = Mock(spec=subprocess.Popen, pid=child.pid)
            with patch.dict(children, {duplicate: children[child]}), self.assertRaisesRegex(VpnError, 'unverified'):
                route()
            owns.assert_not_called()
            other = Mock(spec=subprocess.Popen, pid=54322)
            other.poll.return_value = None
            owns.side_effect = [True, VpnError('unverified_client')]
            with patch.dict(children, {other: PurePosixPath('/usr/bin/curl')}), self.assertRaisesRegex(VpnError, 'unverified'):
                route()
            core.assert_not_called()
            owns.side_effect = None
            path.side_effect = [children[child], PurePosixPath('/tmp/nc')]
            with self.assertRaisesRegex(VpnError, 'unverified'):
                route()
            connect.assert_not_called()
            path.side_effect = None
            for source in (client, tunnel):
                owns.side_effect = [True, True, True, True, False]
                with (patch.object(mac.select, 'select', return_value=([source], [], [])),
                      self.assertRaisesRegex(VpnError, 'unverified')):
                    route()
            self.assertEqual(connect.call_count, 2)
            client.sendall.assert_not_called()
            tunnel.sendall.assert_not_called()
