"""Private Linux namespaces and real device-bundle CLI exchanges."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, mock_open, patch

from proxy_workbench.vpn.devices import bundle_linux as linux
from proxy_workbench.vpn import distribution as dist
from tests.vpn.devices import test_devicecompat199 as fixture


@unittest.skipUnless(os.name == 'posix', 'POSIX process and socket checks')
class LinuxGuards(unittest.TestCase):
    def test_refuse_privileged_user_before_launch(self):
        with patch.object(os, 'geteuid', return_value=0), patch.object(subprocess, 'Popen', side_effect=AssertionError):
            with self.assertRaises(OSError):
                linux.probe('clash', 'http', '.', '.')

    def test_ownership_requires_the_exact_pid_and_tuple(self):
        record = '0: 0100007F:C001 0100007F:C002 01 0 0 0 %d 0 415 ' % os.geteuid()
        with (patch('builtins.open', mock_open(read_data=record)),
              patch.object(Path, 'iterdir', return_value=['/proc/42/fd/8']),
              patch.object(os, 'readlink', return_value='socket:[415]') as link):
            self.assertTrue(linux._owns(42, 49153, 49154))
            self.assertFalse(linux._owns(42, 49153, 49155))
            self.assertFalse(linux._owns(42, 49153))
            link.return_value = 'socket:[413]'
            self.assertFalse(linux._owns(42, 49153, 49154))

    def test_middle_hop_needs_both_socket_owners(self):
        record = ('0100007F:C001', '0100007F:C002', '01', '415')
        with (patch.object(linux, '_sockets', return_value=[record]) as sockets,
              patch.object(linux, '_owns', side_effect=[True, False]) as owns):
            self.assertFalse(linux.linked(42, 43, 49154))
            self.assertEqual([call.args for call in owns.call_args_list], [(42, 49153, 49154), (43, 49154, 49153)])
            sockets.return_value = [record, record]
            self.assertFalse(linux.linked(42, 43, 49154))

    def test_extra_interface_refuses_pair(self):
        with patch.object(socket, 'if_nameindex', return_value=[(1, 'lo'), (2, 'eth0')]):
            with self.assertRaises(OSError):
                linux.verify(Mock(poll=lambda: None), '.')


@unittest.skipUnless(sys.platform == 'linux' and os.environ.get(fixture._ARCHIVE),
                     'requires local Linux Mihomo archive and user/network namespaces')
class LinuxPair(unittest.TestCase):
    def test_preview_write_and_recheck(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = home / 'source'
        source.write_text(''.join(f'{scheme}://PRIVATE:PRIVATE@private-host.invalid:{port}\n'
                                  for scheme, port in [('http', 8080), ('https', 8443), ('socks5', 1080)]))
        source.chmod(0o600)
        data = home / 'data'
        dist.install(data, archive=Path(os.environ[fixture._ARCHIVE]))
        binary, digest, tag = dist.resolve_pinned(data)
        args = ['--check-client', 'clash', str(binary), digest, '--minimum-client', 'clash', tag[1:],
                '--confirm-client-check', '--server-data', str(data), '--server-minimum', 'mihomo', tag[1:],
                '--confirm-owner', '--confirm-credentials', fixture._FLAG]
        targets = ['--client', 'clash']
        if os.environ.get(fixture._SING):
            target = 'sing-box@' + os.environ[fixture._SING + '_VERSION']
            targets.extend(['--client', target])
            args.extend(['--check-client', target, os.environ[fixture._SING], os.environ[fixture._SING + '_SHA256'],
                         '--minimum-client', target, '1.11.0', '--server-minimum', 'sing-box', '1.11.0'])
        bundle = home / 'bundle'
        export = ['--input', str(source), '--input-format', 'links', '--output', str(bundle),
                  '--include-credentials', '--with-manifest', *targets]

        def cli(*extra):
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'device-bundle', *args, *extra],
                                    capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0, result)
            self.assertNotIn(b'PRIVATE', result.stdout + result.stderr)
            doc = json.loads(result.stdout)
            self.assertEqual(len(doc['clients']), len(targets) // 2, doc)
            for row in doc['clients']:
                self.assertEqual(row['client_check']['loopback_protocols'],
                                 {'http': 'passed', 'https': 'passed', 'socks5': 'passed'}, doc)
            return doc

        plan = cli(*export)
        self.assertFalse(bundle.exists())
        self.assertTrue(cli(*export, '--confirm', plan['confirmation'])['written'])
        cli('--recheck', str(bundle), '--manifest-sha256', plan['manifest_sha256'])
