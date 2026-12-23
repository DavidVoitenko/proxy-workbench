"""One system curl child, including a real opt-in loopback delivery on macOS."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


class MacCurl(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])

    def test_require_exact_executable_and_both_owners(self):
        child = Mock(pid=100)
        child.poll.return_value = None
        client = Mock()
        client.getpeername.return_value = ('127.0.0.1', 17001)
        client.getsockname.return_value = ('127.0.0.1', 17002)
        with (patch.object(mac, '_process_path', return_value=Path('/usr/bin/curl')) as path,
              patch.object(mac, '_owns', return_value=True) as owns):
            mac._verify_client(child, client, 17002)
            self.assertEqual([call.args for call in owns.call_args_list],
                             [(100, 17001, 17002), (os.getpid(), 17002, 17001)])
            path.assert_called_once_with(child.pid)
            path.return_value = Path('/tmp/curl')
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                mac._verify_client(child, client, 17002)
            path.reset_mock()
            for checks in ([False], [True, False]):
                owns.side_effect = checks
                with self.assertRaisesRegex(VpnError, 'unverified_client'):
                    mac._verify_client(child, client, 17002)
            path.assert_not_called()
            child.poll.return_value = 1
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                mac._verify_client(child, client, 17002)

    def test_refuse_before_launch(self):
        owner = parse_exit('http://127.0.0.1:19881', source=Source.OWNER_APPROVED)
        remote = parse_exit('http://exit.invalid:19881', source=Source.OWNER_APPROVED)
        imported = parse_exit('http://127.0.0.1:19881', source=Source.IMPORT)
        with (patch.object(sys, 'platform', 'darwin'), patch.object(os, 'geteuid', return_value=501, create=True),
              patch.object(mac, '_app', return_value='Python'), patch.object(subprocess, 'Popen') as spawn):
            for exit_, host, port, path, options in [
                (owner, 'name.invalid', 80, '/', {}),
                (owner, '127.0.0.1', True, '/', {}),
                (owner, '127.0.0.1', 80, '/"\nurl = "http://127.0.0.1', {}),
                (owner, '127.0.0.1', 80, '/[1-2]', {}),
                (owner, '127.0.0.1', 80, '/', dict(https=0)),
                (owner, '127.0.0.1', 80, '/', dict(include_credentials=True)),
                (remote, '127.0.0.1', 80, '/', {}),
                (imported, '127.0.0.1', 80, '/', {}),
            ]:
                with self.assertRaises(VpnError):
                    mac.curl_get(Path('unused'), exit_, host, port, path, **options)
            spawn.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and sys.platform == 'darwin',
                         'requires the locally pinned macOS Mihomo archive')
    def test_real_curl_and_wrong_first_connection(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            from vpn_relay_fixture import HOST, local_relays

        data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'data'
        mac.vpn_distribution.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        relays = self.enterContext(local_relays(True))
        spawn = subprocess.Popen

        def connect_first(command, **kwargs):
            if mac._CURL in command:
                port = int(command[command.index('--connect-to') + 1].split(':')[-1])
                wrong = self.enterContext(socket.create_connection((HOST, port), timeout=2))
                wrong.sendall(b'GET /fixture HTTP/1.1\r\n\r\n')
            return spawn(command, **kwargs)

        def fetch():
            return mac.curl_get(data, relays.exits[0], HOST, relays.trap.server_port, '/fixture',
                                https=False, include_credentials=True, confirm=True)

        with patch.object(subprocess, 'Popen', side_effect=connect_first):
            with self.assertRaisesRegex(VpnError, 'unverified_client'):
                fetch()
        self.assertFalse(relays.first.seen or relays.first.tunnel)
        self.assertEqual(fetch(), relays.first.marker)
        self.assertTrue(relays.first.tunnel)
        self.assertEqual(relays.first.seen, 1)
        self.assertFalse(relays.first.invalid)
        for server in (relays.trap, relays.second):
            self.assertFalse(server.tunnel or server.seen or server.invalid)
