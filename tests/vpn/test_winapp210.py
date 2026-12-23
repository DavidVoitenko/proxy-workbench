"""One private application export, a synthetic exit and no network outside loopback."""
from contextlib import nullcontext, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop.updates import desktop_install as desktop_updates_install
from proxy_workbench.vpn.clients import app_routes as apps
from proxy_workbench.vpn.windows import app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn import distribution as cores
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.windows.test_port_windows184 import Windows, _PID, _row


class WindowsRoute(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.profile = self.home / 'workbench-apps.yaml'
        upstream = parse_exit('https://user:private@example.invalid:443', source=Source.OWNER_APPROVED)
        self.raw = apps.render([upstream], ['Python.exe'], blocked_apps=['off.exe'],
                               direct_apps=['direct.exe'], confirm_direct=True,
                               include_credentials=True, confirm=True).to_bytes()
        self.profile.write_bytes(self.raw)
        self.expected = hashlib.sha256(self.raw).hexdigest()
        self.enterContext(patch.object(routes, 'sys', SimpleNamespace(
            platform='win32', version_info=(3, 14), executable='python.exe')))
        self.enterContext(patch.object(desktop_updates_install, '_pin', side_effect=lambda path: nullcontext()))

    def cli(self, expected=None):
        output = io.StringIO()
        with redirect_stdout(output):
            code = routes.main(['--profile', str(self.profile), '--data', str(self.home),
                                '--sha256', expected or self.expected.upper()])
        result = json.loads(output.getvalue())
        self.assertEqual(code, 0 if result['ok'] else 2)
        return result

    def test_changed_profile_unsafe_rules_and_blocked_application_never_start_core(self):
        with patch.object(cores, 'resolve_pinned') as resolve:
            self.profile.write_bytes(self.raw + b' ')
            self.assertEqual(self.cli(), dict(ok=False, code='profile_mismatch'))
            for old, new in ((b'PROCESS-NAME', b'PROCESS-PATH'), (b'MATCH,REJECT', b'MATCH,DIRECT'),
                             (b'"mode":', b'"external-controller":"*:9999","mode":'),
                             (b'"mode":', b'"mode":"rule","mode":')):
                raw = self.raw.replace(old, new)
                self.profile.write_bytes(raw)
                self.assertEqual(self.cli(hashlib.sha256(raw).hexdigest()), dict(ok=False, code='invalid_profile'))
            self.profile.write_bytes(self.raw)
            for name in ('off.exe', 'direct.exe', 'unlisted.exe'):
                routes.sys.executable = name
                self.assertEqual(self.cli(), dict(ok=False, code='app_blocked'))
        resolve.assert_not_called()

    def test_changed_binary_is_refused_before_execution(self):
        binary = self.home / 'core'
        binary.write_bytes(b'changed')
        binary.chmod(0o600)
        with (patch.object(cores, 'resolve_pinned', return_value=(binary, '0' * 64, 'test')),
              patch.object(routes, '_probe') as launch):
            self.assertEqual(self.cli(), dict(ok=False, code='binary_mismatch'))
        launch.assert_not_called()

    def test_foreign_socket_owner_gets_no_password(self):
        listener = self.enterContext(socket.socket())
        listener.bind(('127.0.0.1', 0))
        listener.listen(1)
        listener.settimeout(2)
        port = listener.getsockname()[1]
        api = Windows()
        api.rows = [_row(port)]
        accepted = []

        def snapshot(buffer, size, order, family, kind, reserved):
            if family == 2 and api.GetExtendedTcpTable.call_count > 2:
                peer = self.enterContext(listener.accept()[0])
                accepted.append(peer)
                source = peer.getpeername()[1]
                api.rows.extend([_row(port, source, owner=_PID + 1), _row(source, port, owner=os.getpid())])
            return api.table(buffer, size, order, family, kind, reserved)

        api.GetExtendedTcpTable.side_effect = snapshot
        child = Mock(spec=subprocess.Popen, pid=_PID, _handle=2**34)
        child.poll.return_value = None
        ports = routes.vpn_core.Bindings(port, 1024 if port != 1024 else 1025)
        with (patch.object(routes.c, 'WinDLL', api.load, create=True),
              self.assertRaisesRegex(VpnError, 'not_owned')):
            routes._exchange(child, self.home / 'core.exe', ports, listener, listener)
        self.assertEqual(accepted[0].recv(512), b'')

    @unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'),
                         'requires the locally pinned Darwin archive')
    def test_cli_loopback_with_darwin_core_and_explicit_test_identity(self):
        # Darwin cannot see the adjacent process with PROCESS-NAME on this host.
        # Only the test adapter substitutes IN-USER. No native Windows claim.
        pin = next(iter(cores._pins(cores._target()).values()))
        archive = Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'])
        binary = self.home / 'binary'
        with binary.open('xb') as target:
            cores._unpack(cores._local_archive(archive, pin), pin, target)
        binary.chmod(0o500)
        self.enterContext(patch.object(cores, 'resolve_pinned', return_value=(binary, pin.sha256, pin.version)))
        self.enterContext(patch.object(routes.win.vpn_local_routes, '_windows_directory', return_value=self.home))
        encode = routes.vpn_core._encode
        spawn = subprocess.Popen
        config = {}

        def adapt(doc):
            config.update(doc)
            self.assertEqual(doc['find-process-mode'], 'always')
            self.assertEqual(doc['rules'][2], 'PROCESS-NAME,Python.exe,' + doc['proxies'][0]['name'])
            self.assertNotIn('DIRECT', str(doc))
            self.assertNotIn('example.invalid', str(doc))
            self.assertNotIn('private', str(doc))
            self.assertEqual(doc['proxies'][0]['server'], '127.0.0.1')
            return encode({**doc, 'find-process-mode': 'off',
                           'rules': [r.replace('PROCESS-NAME,Python.exe,', 'IN-USER,workbench,')
                                     for r in doc['rules']]})

        def launch(command, **kwargs):
            command[0].chmod(0o500)
            sandbox = mac._SANDBOX.format(inbound=config['port'], exit_port=config['proxies'][0]['port'])
            return spawn(['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(kwargs['cwd']), '-p', sandbox, *command],
                         **kwargs)

        class Owner:
            def __init__(self, child, ports):
                self.child, self.port = child, ports.mixed_port
                self.ports = {self.port, ports.control_port}

            def check(self):
                return mac._owns(self.child.pid, self.port)

            def owns(self, peer, port):
                return (mac._owns(os.getpid(), peer.local_port, port)
                        and mac._owns(self.child.pid, port, peer.local_port))

        with (patch.object(routes.win, '_Owner', Owner),
              patch.object(routes.vpn_core, '_encode', side_effect=adapt),
              patch.object(routes, 'subprocess', SimpleNamespace(Popen=launch, PIPE=subprocess.PIPE,
                           DEVNULL=subprocess.DEVNULL, SubprocessError=subprocess.SubprocessError))):
            self.assertEqual(self.cli(), dict(ok=True, status=200, version=pin.version, verified_owners=True,
                                              direct_requests=0, rule='PROCESS-NAME'))
        self.assertEqual(self.profile.read_bytes(), self.raw)

    @unittest.skipUnless(sys.platform != 'win32', 'host guard outside Windows')
    def test_module_cli_refuses_unsupported_host(self):
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.vpn_app_routes_windows',
                              '--data', str(self.home), '--profile', str(self.profile), '--sha256', self.expected],
                             capture_output=True, timeout=15)
        self.assertEqual((run.returncode, json.loads(run.stdout)), (2, dict(ok=False, code='check_unavailable')))
        self.assertNotIn(b'private', run.stderr)


@unittest.skipUnless(sys.platform == 'win32' and os.environ.get('PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA'),
                     'requires Windows with a pinned core in a dedicated test directory')
class NativeWindowsRoute(unittest.TestCase):
    def test_published_python_route_and_changed_file(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        profile = directory / 'workbench-apps.yaml'
        synthetic = parse_exit('http://127.0.0.1:19881', source=Source.OWNER_APPROVED)
        raw = apps.render([synthetic], [Path(sys.executable).name]).to_bytes()
        command = [sys.executable, '-B', '-m', 'proxy_workbench.vpn_app_routes_windows',
                   '--data', os.environ['PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA'], '--profile', str(profile),
                   '--sha256', hashlib.sha256(raw).hexdigest()]
        profile.write_bytes(raw)
        run = subprocess.run(command, capture_output=True, timeout=40)
        result = json.loads(run.stdout)
        self.assertEqual(run.returncode, 0, result)
        self.assertEqual(result, dict(ok=True, rule='PROCESS-NAME', verified_owners=True, direct_requests=0,
                                      status=200, version=result['version']))
        profile.write_bytes(raw + b' ')
        run = subprocess.run(command, capture_output=True, timeout=15)
        self.assertEqual((run.returncode, json.loads(run.stdout)), (2, dict(ok=False, code='profile_mismatch')))
