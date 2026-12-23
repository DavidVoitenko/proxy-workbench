"""The installed command must distinguish native lookup from the supervised launcher."""
from contextlib import redirect_stdout
from http.client import HTTPResponse
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import app_routes_cli, app_routes_probe as probe
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


ARCHIVE = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')


class RouteProbe(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def cli(self, *args):
        with patch.object(sys, 'stdin', None), redirect_stdout(io.StringIO()) as output:
            result = app_routes_cli.main(['check-mac', '--data', 'unused', *args])
        return result, json.loads(output.getvalue())

    def test_refuse_arbitrary_inputs_unsupported_hosts_root_and_unpinned_core(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for option in ('--data', '--target', '--app', '--profile', '--sha256', '--ca-file', '--confirm-owner'):
                self.assertEqual(self.cli(option, 'owner-private'), (2, dict(ok=False, code='invalid_arguments')))
            with patch.object(sys, 'platform', 'linux'):
                self.assertEqual(self.cli(), (2, dict(ok=False, code='macos_user_required')))
            with patch.object(sys, 'platform', 'darwin'), patch.object(os, 'geteuid', return_value=0, create=True):
                self.assertEqual(self.cli(), (2, dict(ok=False, code='macos_user_required')))
            self.macos()
            with patch.object(Path, 'exists', return_value=False):
                self.assertEqual(self.cli(), (2, dict(ok=False, code='sandbox_unavailable')))
            with patch.object(probe.vpn_distribution, 'resolve_pinned', side_effect=VpnError('binary_mismatch')):
                self.assertEqual(self.cli(), (2, dict(ok=False, code='binary_mismatch')))

    def macos(self):
        self.enterContext(patch.object(sys, 'platform', 'darwin'))
        self.enterContext(patch.object(os, 'geteuid', return_value=501, create=True))
        self.enterContext(patch.object(Path, 'exists', return_value=True))

    def test_no_native_success_from_partial_match_or_launcher_and_no_recommendation_on_error(self):
        self.macos()
        with (patch.object(probe.vpn_distribution, 'resolve_pinned', return_value=('core', 'pin', 'version')) as pin,
              patch.object(probe, '_native') as native, patch.object(probe, '_launcher') as launcher):
            launcher.return_value = dict(exit_requests=1)
            native.side_effect = [dict(missing=0), dict(missing=1)]
            status, report = self.cli()
            self.assertEqual((status, report['ok'], report['native']['supported'], report['recommended']),
                             (1, False, False, 'run-mac'))
            self.assertEqual(report['code'], 'macos_process_not_found')
            self.assertEqual([call.args[1:] for call in launcher.call_args_list], [('curl', 'nc'), ('nc', 'curl')])
            native.side_effect = None
            native.return_value = dict(missing=0)
            status, report = self.cli()
            self.assertEqual((status, report['ok'], report['native']['supported'], report['recommended']),
                             (0, True, True, 'PROCESS-NAME'))
            launcher.side_effect = VpnError('unverified_client')
            self.assertEqual(self.cli(), (2, dict(ok=False, code='unverified_client')))
            launcher.side_effect = None
            pin.side_effect = [('core', 'pin', 'version'), ('other', 'other', 'changed')]
            self.assertEqual(self.cli(), (2, dict(ok=False, code='changed_file')))
            pin.side_effect = None
            native.side_effect = subprocess.TimeoutExpired(['private'], 1)
            self.assertEqual(self.cli(), (2, dict(ok=False, code='macos_probe_failed')))

    def test_fixture_refuses_any_direct_tcp_connection_or_unexpected_exit_traffic(self):
        for direct in (True, False):
            with (self.assertRaisesRegex(VpnError, '^unexpected_fixture_traffic$'),
                  probe._fixture() as (server, _, port)):
                target = (probe.HOST, port) if direct else server.server_address
                with socket.create_connection(target, timeout=2) as stream:
                    if not direct:
                        stream.sendall(b'GET /fixture HTTP/1.1\r\nConnection: close\r\n\r\n')
                        try:
                            self.assertEqual(stream.recv(16), b'')
                        except ConnectionResetError:
                            pass

    @unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
    def test_the_http_fixture_can_answer_mihomo_even_where_native_lookup_fails(self):
        # A separate transport control. This does not enter the PROCESS-NAME verdict.
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = home / 'data'
        probe.vpn_distribution.install(data, archive=Path(ARCHIVE))
        with probe._fixture() as (server, owner, _):
            with probe.mac._bound(data, owner, probe.mac._app(), True, True) as (sock, ports, _):
                auth = probe._auth('workbench', ports.password)
                sock.sendall((f'GET http://{server.target}/fixture HTTP/1.1\r\nHost: {server.target}\r\n'
                              f'Connection: close\r\nProxy-Authorization: {auth}\r\n\r\n').encode())
                with HTTPResponse(sock) as reply:
                    reply.begin()
                    self.assertEqual((reply.status, reply.read(512)), (200, server.marker))
            self.assertEqual(server.seen, 1)

    @unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
    def test_offline_installed_command_keeps_all_four_verdicts_and_both_https_routes(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = home / 'data'
        probe.vpn_distribution.install(data, archive=Path(ARCHIVE))
        _, _, version = probe.vpn_distribution.resolve_pinned(data)
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'app-routes', 'check-mac', '--data', str(data)]
        result = subprocess.run(cmd, input='private-input', capture_output=True, text=True, timeout=75)
        self.assertEqual(result.stderr, '')
        for private in (str(data), 'private-input', 'fixture', 'Basic ', probe.HOST, 'exit-', 'pid'):
            self.assertNotIn(private, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report['version'], version)
        self.assertEqual(report['run_mac'], dict(supported=True, checks=[
            dict(allowed=app, results={app: 200, other: 'app_blocked'}, exit_requests=1, direct_requests=0)
            for app, other in (('curl', 'nc'), ('nc', 'curl'))]))
        native = report['native']
        self.assertEqual([(row['allowed'], row['blocked']) for row in native['checks']],
                         [('curl', 'nc'), ('nc', 'curl')])
        self.assertIs(report['ok'], native['supported'])
        for row in native['checks']:
            self.assertEqual(row['direct_requests'], 0)
            allowed, blocked = row['allowed'], row['blocked']
            if native['supported']:
                self.assertEqual((row['missing'], row['exit_requests']), (0, 1))
                self.assertEqual(row['results'], {allowed: dict(rule='PROCESS-NAME', status=200),
                                                  blocked: dict(rule='PROCESS-NAME', status=502)})
            else:
                self.assertEqual((row['missing'], row['exit_requests']), (2, 0))
                self.assertEqual(row['results'], {app: dict(rule='MATCH', status=502) for app in ('curl', 'nc')})
        if native['supported']:
            self.assertEqual((result.returncode, report['recommended']), (0, 'PROCESS-NAME'))
        else:
            self.assertEqual((result.returncode, report['code'], report['recommended']),
                             (1, 'macos_process_not_found', 'run-mac'))
