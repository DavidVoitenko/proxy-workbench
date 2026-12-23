"""One loopback listener for the launcher and its named macOS children."""
from contextlib import nullcontext, redirect_stdout
import io
import json
import os
from pathlib import Path, PurePosixPath
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.clients import app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[3] / 'packaging'), *sys.path]):
    import verify_app_routes as lab


class MacApplicationRoute(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])

    def test_require_exact_owner_and_repeat_path_check_before_connect_and_each_send(self):
        self.enterContext(patch.object(sys, 'platform', 'darwin'))
        self.enterContext(patch.object(os, 'geteuid', return_value=501, create=True))
        path = PurePosixPath('/app/bin/Python')
        executable = self.enterContext(patch.object(mac, '_process_path', return_value=path))
        owns = self.enterContext(patch.object(mac, '_owns', return_value=True))
        core = self.enterContext(patch.object(mac, '_bound', return_value=nullcontext((Mock(), Mock(), Mock()))))
        tunnel = Mock()
        connect = self.enterContext(patch.object(mac, '_tunnel', return_value=nullcontext(tunnel)))
        client = Mock(family=socket.AF_INET)
        client.getsockopt.return_value = socket.SOCK_STREAM
        client.getsockname.return_value = (lab.HOST, 51339)
        client.getpeername.return_value = (lab.HOST, 51982)
        child = Mock(spec=subprocess.Popen, pid=os.getpid() + 1)
        child.poll.return_value = None

        def route(**options):
            return mac.route_application(None, None, client, ['Python'], lab.HOST, 19881, **options)

        with self.assertRaisesRegex(VpnError, 'unverified_client'):
            routes.verified_child(client, {})
        with self.assertRaisesRegex(VpnError, 'unverified_client'):
            route(children={child: path})  # Shared descriptor, two owners.
        for checks in ([False], [True, False]):
            owns.side_effect = checks
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                route()
        core.assert_not_called()
        owns.side_effect = None
        other = PurePosixPath('/other/bin/Python')
        executable.side_effect = [path, path, path, other]
        with self.assertRaisesRegex(VpnError, 'unverified_client'):
            route()
        connect.assert_not_called()
        for source in (client, tunnel):
            executable.side_effect = [path, path, path, path, other]
            with (patch.object(mac.select, 'select', return_value=([source], [], [])),
                  self.assertRaisesRegex(VpnError, 'unverified_client')):
                route()
        self.assertEqual(connect.call_count, 2)
        client.sendall.assert_not_called()
        tunnel.sendall.assert_not_called()

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'),
                         'requires the locally pinned macOS Mihomo archive')
    def test_real_auto_cli_and_same_password_on_another_socket(self):
        archive = Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'])
        with redirect_stdout(io.StringIO()) as output:
            result = lab.main(['--archive', str(archive), '--macos-auto'])
        receipt = json.loads(output.getvalue())
        self.assertEqual(result, 0, receipt)
        self.assertTrue(receipt['ok'])
        self.assertEqual(receipt['macos_auto'], dict(status=200, verified_owners=True, blocked='nc', direct_requests=0))
        self.assertNotIn('macos_process', receipt)

        directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = directory / 'data'
        mac.vpn_distribution.install(data, archive=archive)
        relays = self.enterContext(lab.local_relays(True))
        app = lab._macos_app()
        with tempfile.TemporaryFile(dir=directory) as log:
            with mac._bound(data, relays.exits[0], app, True, True, routed_app=app, log=log) as session:
                sock, ports, core = session
                with lab._macos_connection(core, ports) as client:
                    client.request('GET', f'http://{relays.target}/fixture', headers={
                        'Host': relays.target, 'Connection': 'close',
                        'Proxy-Authorization': lab._auth(app, ports.password)})
                    with client.getresponse() as response:
                        self.assertEqual(response.status, 502)
                self.assertFalse(relays.first.tunnel or relays.first.seen)
                with mac._tunnel(sock, ports, lab.HOST, relays.trap.server_port, user=app) as stream:
                    stream.sendall(b'GET /fixture HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n')
                    with lab.HTTPResponse(stream) as response:
                        response.begin()
                        self.assertEqual((response.status, response.read(512)), (200, relays.first.marker))
            log.seek(0)
            matches = [line.rstrip() for line in log if b'[TCP]' in line]
            self.assertEqual(len(matches), 2)
            self.assertTrue(matches[0].endswith(b'using REJECT"'))
            self.assertTrue(matches[1].endswith(f'match InUser({app}) using exit-{relays.exits[0].id}"'.encode()))
        self.assertEqual(relays.first.seen, 1)
        self.assertFalse(relays.first.invalid)
        for other in (relays.second, relays.trap):
            self.assertFalse(other.invalid or other.seen or other.tunnel)
