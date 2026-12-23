"""Native Mihomo decisions, independent of the Workbench child relay."""
from contextlib import redirect_stdout
import ctypes
import io
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import sys
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
    import verify_app_routes as lab


class MacNativeApplications(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])

    def test_listener_keeps_original_rules_and_process_lookup(self):
        raw = lab._profile(credentials=True)[0]
        ports = lab.vpn_core.Bindings(50123, 50124)
        self.assertEqual(lab._native_runtime(raw, ports), {
            **json.loads(raw), 'port': ports.mixed_port, 'bind-address': lab.HOST,
            'log-level': 'debug', 'authentication': ['workbench:' + ports.password],
            'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
        })

    def test_require_both_names_ports_decisions_and_unique_delivery(self):
        relays = self.enterContext(lab.local_relays(True))
        relays.first.seen = 1
        tag = 'exit-' + relays.exits[0].id
        good = (f'[TCP] 127.0.0.1:51312(curl) --> {relays.target} match ProcessName(curl) using {tag}"\n'
                f'[TCP] 127.0.0.1:51313(nc) --> {relays.target} match ProcessName(nc) using REJECT"').encode()
        requests = {'curl': (51312, b'HTTP/1.1 200 OK\r\n\r\n' + relays.first.marker),
                    'nc': (51313, b'HTTP/1.1 502 Bad Gateway\r\n\r\n')}

        def read(log=good, replies=requests):
            return lab._native_verdict(log, relays, 'curl', 'nc', replies)

        self.assertEqual(read()['results'], {'curl': dict(rule='PROCESS-NAME', status=200),
                                             'nc': dict(rule='PROCESS-NAME', status=502)})
        for bad in (good + b'\n' + good, good.replace(b'51312', b'51315'), good.replace(b'(curl)', b'(nc)'),
                    good.replace(b'ProcessName', b'InUser'), good.replace(b'exit-', b'fake-'),
                    good.replace(b':51313(nc)', b':51313').replace(b'ProcessName(nc)', b'Match')):
            with self.assertRaises(lab.VpnError):
                read(bad)
        for app in requests:
            with self.assertRaises(lab.VpnError):
                read(replies={**requests, app: (requests[app][0], b'HTTP/1.1 200 OK\r\n\r\nwrong')})
        relays.trap.seen = 1
        with self.assertRaisesRegex(lab.VpnError, 'unexpected_fixture_traffic'):
            read()

    def _confirm_hidden_client(self):
        # A failed lookup is an environmental limitation only if a separate
        # observer also cannot see a verified peer on the same connection.
        with tempfile.TemporaryDirectory() as name, socket.socket() as listener:
            listener.bind((lab.HOST, 0))
            listener.listen(1)
            listener.settimeout(4)
            port = listener.getsockname()[1]
            sandbox = lab.vpn_app_routes_macos._CLIENT_SANDBOX.format(port=port)
            child = subprocess.Popen(['/usr/bin/sandbox-exec', '-D', 'LAB=' + name, '-p', sandbox,
                                      '/usr/bin/nc', '-n', '-w', '6', lab.HOST, str(port)],
                                     env={'HOME': name, 'TMPDIR': name}, cwd=name,
                                     stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with listener.accept()[0] as client:
                    source = client.getpeername()[1]
                    self.assertTrue(lab.vpn_app_routes_macos._owns(child.pid, source, port))
                    # v1.19.35 component/process/process_darwin.go on Darwin >= 22.
                    # Only inspect the two lab endpoints. Never log the table.
                    query = ctypes.CDLL(None).sysctlbyname
                    key = b'net.inet.tcp.pcblist_n'
                    size = ctypes.c_size_t()
                    self.assertEqual(query(key, None, ctypes.byref(size), None, 0), 0)
                    size.value += 65536
                    self.assertLess(size.value, 64 * 1024 * 1024)
                    buf = ctypes.create_string_buffer(size.value)
                    self.assertEqual(query(key, buf, ctypes.byref(size), None, 0), 0)

                    def visible(local, remote, pid):
                        ports = struct.pack('!HH', remote, local)
                        return any(buf[i + 16:i + 20] == ports and buf[i + 76:i + 80] == socket.inet_aton(lab.HOST)
                                   and struct.unpack_from('<I', buf, i + 172)[0] == pid
                                   for i in range(24, size.value - 615, 616))

                    self.assertTrue(visible(port, source, os.getpid()))
                    self.assertFalse(visible(source, port, child.pid))
                    self.assertTrue(lab.vpn_app_routes_macos._owns(child.pid, source, port))
            finally:
                lab._stop(child)
                child.stdin.close()

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'),
                         'requires the locally pinned macOS Mihomo archive')
    def test_real_native_cli_requires_selection_and_explicit_rejection(self):
        archive = os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']
        with redirect_stdout(io.StringIO()) as output:
            status = lab.main(['--archive', archive, '--macos-native'])
        report = json.loads(output.getvalue())
        self.assertEqual(report.get('macos_profiles_checked'), 8, report)
        checks = report['macos_native']
        self.assertEqual([(r['allowed'], r['blocked']) for r in checks], [('curl', 'nc'), ('nc', 'curl')])
        self.assertTrue(all(r['direct_requests'] == 0 for r in checks))
        if not report['ok']:
            self.assertEqual((status, report['code']), (1, 'macos_process_not_found'))
            for row in checks:
                self.assertEqual((row['missing'], row['exit_requests']), (2, 0), report)
                self.assertEqual(row['results'], {app: dict(status=502, rule='MATCH') for app in ('curl', 'nc')})
            self._confirm_hidden_client()
            self.skipTest('Mihomo could not identify either client. Four MATCH rejections, no exit requests.')
        self.assertEqual(status, 0)
        for row in checks:
            self.assertEqual((row['missing'], row['exit_requests']), (0, 1))
            self.assertEqual(row['results'], {row['allowed']: dict(status=200, rule='PROCESS-NAME'),
                                              row['blocked']: dict(status=502, rule='PROCESS-NAME')})
