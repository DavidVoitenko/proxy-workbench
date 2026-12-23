"""One caller and one socket, even when native macOS process lookup is unavailable."""
from contextlib import nullcontext
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network


class MacBoundApplication(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.enterContext(patch.object(sys, 'platform', 'darwin'))
        self.enterContext(patch.object(os, 'geteuid', return_value=501, create=True))
        self.enterContext(patch.object(mac, '_app', return_value='Python'))
        self.core = self.enterContext(patch.object(mac.vpn_distribution, 'resolve_pinned',
                                                   return_value=('core', 'pin', 'version')))
        self.spawn = self.enterContext(patch.object(subprocess, 'Popen'))
        self.child = self.spawn.return_value
        self.child.poll.return_value = None
        self.owner = parse_exit('http://fixture:synthetic@127.0.0.1:19881', source=Source.OWNER_APPROVED)

    def test_refuse_before_launch(self):
        imported = parse_exit('http://127.0.0.1:19881', source=Source.IMPORT)
        remote = parse_exit('http://exit.invalid:19881', source=Source.OWNER_APPROVED)
        for exit_, app, target, port, options in [
            (self.owner, 'Other', '127.0.0.1', 1234, {}),
            (self.owner, 'Python', 'host.invalid', 1234, {}),
            (self.owner, 'Python', '127.0.0.1', True, {}),
            (self.owner, 'Python', '127.0.0.1', 1234, dict(include_credentials=True)),
            (imported, 'Python', '127.0.0.1', 1234, {}),
            (remote, 'Python', '127.0.0.1', 1234, {}),
        ]:
            with self.assertRaises(VpnError):
                with mac.open_tunnel(Path('unused'), exit_, app, target, port, **options):
                    self.fail()
        self.core.assert_not_called()
        self.spawn.assert_not_called()

    def test_rule_uses_live_client_port_and_failed_verification_stops_core(self):
        def refuse(child, sock, port, app, pid):
            config = json.loads(child.stdin.write.call_args.args[0])
            self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT',
                                               f'SRC-PORT,{sock.getsockname()[1]},exit-{self.owner.id}',
                                               'MATCH,REJECT'])
            self.assertEqual(config['port'], port)
            self.assertEqual(config['bind-address'], '127.0.0.1')
            self.assertFalse(config['allow-lan'] or config['tun']['enable'] or config['dns']['enable'])
            self.assertTrue(config['authentication'])
            self.assertNotIn('password', config['proxies'][0])
            self.assertEqual((app, pid), ('Python', os.getpid()))
            raise VpnError('unverified_connection')

        with (patch.object(mac, '_connect', side_effect=refuse), patch.object(mac, '_tunnel') as exchange,
              self.assertRaisesRegex(VpnError, 'unverified_connection')):
            with mac.open_tunnel(Path('unused'), self.owner, 'Python', '127.0.0.1', 19882):
                self.fail()
        self.child.terminate.assert_called_once()
        self.child.wait.assert_called_once()
        exchange.assert_not_called()
        command = self.spawn.call_args.args[0]
        self.assertEqual(command[0], '/usr/bin/sandbox-exec')
        self.assertIn('(deny network*)', command[4])
        self.assertIn('(allow network-outbound (remote ip "localhost:19881"))', command[4])

    def test_no_connection_if_either_owner_unverified(self):
        sock = Mock()
        sock.getsockname.return_value = ('127.0.0.1', 50123)
        sock.getpeername.return_value = ('127.0.0.1', 50234)
        for checks in ([True, False], [True, True, False]):
            with patch.object(mac, '_owns', side_effect=checks), self.assertRaisesRegex(VpnError, 'unverified'):
                mac._connect(self.child, sock, 50234, 'Python', os.getpid())
        with (patch.object(mac, '_owns', return_value=True), patch.object(mac, '_app', return_value='Other'),
              self.assertRaisesRegex(VpnError, 'unverified')):
            mac._connect(self.child, sock, 50234, 'Python', os.getpid())

    def test_require_exact_established_socket(self):
        line = b'n127.0.0.1:50123->127.0.0.1:50234\n'
        good = b'p1200\nf4\n' + line
        with patch.object(subprocess, 'run') as check:
            for output, allowed in ((good, True), (good + line, False), (line, False),
                                    (good.replace(b'1200', b'1201'), False),
                                    (good.replace(b'50234', b'50235'), False)):
                check.return_value = subprocess.CompletedProcess([], 0, output, b'')
                self.assertIs(mac._owns(1200, 50123, 50234), allowed)
                self.assertIn('-sTCP:ESTABLISHED', check.call_args.args[0])

    def test_public_tunnel_uses_only_the_verified_connection(self):
        sock = Mock()
        stream = sock.dup.return_value
        ports = mac.vpn_core.Bindings(50123, 50234)
        with patch.object(mac, '_bound', return_value=nullcontext((sock, ports, self.child))):
            for status in (200, 502):
                stream.makefile.return_value = io.BytesIO(f'HTTP/1.1 {status} status\r\n\r\n'.encode())
                with nullcontext() if status == 200 else self.assertRaisesRegex(VpnError, 'tunnel_failed'):
                    with mac.open_tunnel(Path('unused'), self.owner, 'Python', '127.0.0.1', 19882) as tunnel:
                        self.assertIs(tunnel, stream)
                        self.assertEqual(status, 200)
                self.assertTrue(stream.sendall.call_args.args[0].startswith(b'CONNECT 127.0.0.1:19882 '))
                self.assertIn(b'Proxy-Authorization: Basic ', stream.sendall.call_args.args[0])
            self.assertEqual(stream.close.call_count, 2)
