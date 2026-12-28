"""One real child, a synthetic Windows owner table, a loopback TLS exit and a direct-connection trap."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import socket
import ssl
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__ as cli
from proxy_workbench.desktop.updates import desktop_install as desktop_updates_install
from proxy_workbench.vpn.clients import app_routes as apps
from proxy_workbench.vpn.clients import app_routes_probe as lab
from proxy_workbench.vpn.windows import app_routes as routes
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.vpn.windows.test_port_windows184 import Windows, _row


PYTHON = PureWindowsPath('C:/Python/python.exe')
HOST = '127.0.0.1'


class Setup(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.ca, self.profile = self.directory / 'test.pem', self.directory / 'workbench-apps.yaml'
        self.profile.touch(mode=0o600)
        root = issue('Temporary test root')
        service = issue(HOST, root, is_ca=False)
        self.ca.write_bytes(pem(root))
        chain = self.directory / 'server.pem'
        chain.write_bytes(pem(service) + private_key(service))
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(chain)
        self.server, self.owner, self.port = self.enterContext(lab._fixture(tls))
        self.uri = f'http://fixture:{self.owner.entry.password}@{HOST}:{self.server.server_port}\n'
        self.save(['Python.exe'], blocked_apps=['other.exe'])

    def save(self, names, **kwargs):
        raw = apps.render([self.owner], names, **kwargs).to_bytes()
        self.profile.write_bytes(raw)
        self.sha = hashlib.sha256(raw).hexdigest()

    def command(self):
        return ['app-routes', 'run-windows', '--profile', str(self.profile), '--data', str(self.directory),
                '--sha256', self.sha.upper(), '--confirm-owner', '--confirm-credentials',
                '--target', HOST, '--port', str(self.port), '--path', '/fixture', '--ca-file', str(self.ca)]

    def expected(self):
        return dict(ok=True, status=200, app='python.exe', bytes=len(self.server.marker),
                    body_sha256=hashlib.sha256(self.server.marker).hexdigest())


class WindowsLaunch(Setup):
    def setUp(self):
        super().setUp()
        platform = SimpleNamespace(platform='win32', version_info=(3, 14))
        self.enterContext(patch.object(routes, 'sys', platform))
        self.enterContext(patch.object(apps, 'sys', platform))
        self.enterContext(patch.object(desktop_updates_install, '_pin', side_effect=lambda path: nullcontext()))
        system = routes.win.vpn_local_routes._windows_directory() if sys.platform == 'win32' else self.directory
        self.enterContext(patch.object(routes.win.vpn_local_routes, '_windows_directory', return_value=system))
        self.enterContext(patch.object(routes, 'Path', side_effect=lambda path:
                                      PYTHON if path == str(PYTHON) else Path(path)))
        if not hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.enterContext(patch.object(socket, 'SO_EXCLUSIVEADDRUSE', socket.SO_KEEPALIVE, create=True))
        self.api = Windows()
        self.api.GetModuleFileNameW = Mock(side_effect=self.module_path)
        self.api.QueryFullProcessImageNameW = Mock(side_effect=self.image)
        self.enterContext(patch.object(routes.c, 'WinDLL', self.api.load, create=True))
        self.images = {}
        self.api.GetProcessId.side_effect = lambda handle: self.images[handle][0]
        self.binary = self.directory / 'binary'
        self.binary.touch(mode=0o600)
        self.binary.write_bytes(b'local simulated core')
        pin = self.binary, hashlib.sha256(self.binary.read_bytes()).hexdigest(), 'test'
        self.enterContext(patch.object(routes.vpn_distribution, 'resolve_pinned', return_value=pin))
        self.core = self.enterContext(patch.object(routes, '_run_core', side_effect=self.fake_core))

    def module_path(self, handle, buffer, size):
        self.assertIsNone(handle)
        buffer.value = str(PYTHON)
        return len(buffer.value)

    def image(self, handle, flags, buffer, length):
        self.assertEqual(flags, 0)
        buffer.value = str(self.images[handle][1])
        length._obj.value = len(buffer.value)
        return 1

    def invoke(self, command=None, error=None):
        output = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(self.uri)), redirect_stdout(output):
            code = cli.main(command or self.command())
        self.assertEqual(json.loads(output.getvalue()), dict(ok=False, code=error) if error else self.expected())
        self.assertEqual(code, 2 if error else 0)

    @contextmanager
    def fake_core(self, binary, payload):
        self.assertEqual(binary.read_bytes(), self.binary.read_bytes())
        config = json.loads(payload)
        proxy, gate = config['proxies']
        self.assertEqual((proxy['server'], proxy['port']), (HOST, self.server.server_port))
        self.assertEqual((gate['name'], gate['server'], gate['type']), (routes.READY, HOST, 'http'))
        self.assertNotIn('username', gate)
        self.assertEqual(config['bind-address'], HOST)
        self.assertEqual(config['find-process-mode'], 'off')
        self.assertNotIn('DIRECT', str(config))
        source = int(re.fullmatch(r'NOT,\(\(SRC-PORT,(\d+)\)\),REJECT', config['rules'][2])[1])
        self.assertEqual(config['rules'], ['NETWORK,UDP,REJECT', f'IN-USER,{routes.READY},{routes.READY}',
                                           config['rules'][2], f'IN-USER,python.exe,{proxy["name"]}', 'MATCH,REJECT'])
        port = config['port']
        core = Mock(pid=os.getpid() + 50000, _handle=2**40)
        core.poll.return_value = None
        self.images[core._handle] = core.pid, binary
        self.api.rows.extend([_row(port, owner=core.pid), _row(port, source, core.pid), _row(source, port, os.getpid())])
        connect = socket.create_connection

        def seen(address, *args, **options):
            sock = connect(address, *args, **options)
            if address == (HOST, port):
                local = sock.getsockname()[1]
                self.api.rows.extend([_row(port, local, core.pid), _row(local, port, os.getpid())])
            return sock

        with (socket.socket() as listener, ThreadPoolExecutor(max_workers=1) as pool,
              patch.object(socket, 'create_connection', side_effect=seen)):
            listener.bind((HOST, port))
            listener.listen(1)
            listener.settimeout(3)
            task = pool.submit(self.bridge, listener, config, proxy, source)
            yield core
            task.result(timeout=5)

    def start(self, listener, config):
        """Like the real core: its port is open before it routes, and the first connection is accepted and closed."""
        name, secret = config['authentication'][1].split(':')
        for routing in (False, True):
            with listener.accept()[0] as inbound:
                inbound.settimeout(3)
                request = inbound.recv(8192)
                self.assertIn(b'Proxy-Authorization: ' + lab._auth(name, secret).encode() + b'\r\n', request)
                self.assertEqual(name, routes.READY)
                inbound.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                if routing:
                    with socket.create_connection((HOST, config['proxies'][1]['port']), timeout=3) as upstream:
                        upstream.sendall(request.partition(b'\r\n')[0] + b'\r\n\r\n')
                        self.assertTrue(upstream.recv(8192).startswith(b'HTTP/1.1 200 '))

    def bridge(self, listener, config, proxy, source):
        self.start(listener, config)
        with listener.accept()[0] as inbound:
            self.assertEqual(inbound.getpeername(), (HOST, source))
            inbound.settimeout(3)
            request = inbound.recv(8192)
            while request and len(request) < 8192 and not request.endswith(b'\r\n\r\n'):
                more = inbound.recv(8192)
                if not more:
                    break
                request += more
            if not request:
                return
            auth = lab._auth(*config['authentication'][0].split(':'))
            self.assertIn(b'Proxy-Authorization: ' + auth.encode() + b'\r\n', request)
            self.assertNotIn(self.owner.entry.password.encode(), request)
            self.assertTrue(request.startswith(f'CONNECT {self.server.target} HTTP/'.encode()))
            with socket.create_connection((proxy['server'], proxy['port']), timeout=3) as upstream:
                credentials = lab._auth(proxy['username'], proxy['password'])
                upstream.sendall(request.replace(auth.encode(), credentials.encode()))
                routes.transport._exchange(inbound, upstream, lambda: None)

    def launch(self, *, unknown=False, wrong_path=False):
        spawn, accept = subprocess.Popen, socket.socket.accept

        def start(command, **options):
            self.assertEqual(command[:5], [PYTHON, '-I', '-S', '-B', '-c'])
            self.assertNotIn(self.owner.entry.password, repr((command, options)))
            self.inbound = int(command[6])
            child = spawn([sys.executable, *command[1:]], **options)
            if sys.platform != 'win32':
                child._handle = 2**38
            self.images[int(child._handle)] = child.pid, PureWindowsPath('C:/Other/python.exe') if wrong_path else PYTHON
            self.child = child
            return child

        def capture(listener):
            client, peer = accept(listener)
            port = listener.getsockname()[1]
            if port == self.inbound:
                self.api.rows.extend([_row(peer[1], port, self.child.pid + int(unknown)),
                                      _row(port, peer[1], os.getpid())])
            return client, peer

        with patch.object(subprocess, 'Popen', side_effect=start), patch.object(socket.socket, 'accept', capture):
            self.invoke(error='unverified_client' if unknown or wrong_path else None)
        self.assertIsNotNone(self.child.poll())

    def test_cli_child_tls_exit_no_direct_connection(self):
        before = self.profile.read_bytes()
        self.launch()
        self.assertEqual(self.server.seen, 1)
        self.assertEqual(self.profile.read_bytes(), before)
        self.assertGreater(self.api.QueryFullProcessImageNameW.call_count, 4)

    def test_first_connection_or_lookalike_does_not_start_core(self):
        self.launch(unknown=True)
        self.api.QueryFullProcessImageNameW.assert_not_called()
        self.launch(wrong_path=True)
        self.core.assert_not_called()

    def test_refusals_before_launch(self):
        with patch.object(subprocess, 'Popen') as spawn:
            for option in ('--confirm-owner', '--confirm-credentials'):
                command = self.command()
                command.remove(option)
                self.invoke(command, 'invalid_arguments' if option == '--confirm-owner' else 'confirmation_required')
            self.invoke(self.command() + ['--app', 'python.exe'], 'invalid_arguments')
            self.invoke(self.command() + ['--exec', 'other'], 'invalid_arguments')
            for flag, value in (('--target', 'other.invalid'), ('--port', '0'), ('--path', '/private?hidden')):
                command = self.command()
                command[command.index(flag)+1] = value
                self.invoke(command, 'invalid_target')
            self.api.GetModuleFileNameW.side_effect = lambda handle, buffer, size: size
            self.invoke(error='unverified_client')
            self.profile.write_bytes(self.profile.read_bytes() + b' ')
            self.invoke(error='profile_mismatch')
            self.save(['python.exe'], direct_apps=['other.exe'], confirm_direct=True)
            self.invoke(error='direct_unsupported')
            self.save(['python.exe'], include_credentials=True, confirm=True)
            self.invoke(error='invalid_profile')
            for blocked in ([], ['python.exe']):
                self.save(['other.exe'], blocked_apps=blocked)
                self.invoke(error='app_blocked')
            spawn.assert_not_called()
        self.core.assert_not_called()

    def test_api_unlisted_or_blocked_owner_cannot_use_another_childs_permission(self):
        client = Mock(family=socket.AF_INET)
        client.getsockopt.return_value = socket.SOCK_STREAM
        client.getsockname.return_value = HOST, 50001
        client.getpeername.return_value = HOST, 50002
        child = Mock(spec=subprocess.Popen, pid=os.getpid() + 10, _handle=2**37)
        other = Mock(spec=subprocess.Popen, pid=os.getpid() + 11, _handle=2**38)
        child.poll.return_value = other.poll.return_value = None
        self.api.rows = [_row(50001, 50002, os.getpid()), _row(50002, 50001, other.pid)]
        self.images[child._handle] = child.pid, PYTHON
        for app in ('other.exe', 'unlisted.exe'):
            path = PYTHON.with_name(app)
            self.images[other._handle] = other.pid, path
            with self.assertRaisesRegex(VpnError, '^app_blocked$'):
                routes.route_export(self.directory, self.owner, client, {child: PYTHON, other: path},
                                    self.profile, HOST, self.port, sha256=self.sha, confirm_credentials=True)
        self.core.assert_not_called()

    def test_api_continuity_before_sending_in_either_direction(self):
        child = Mock(spec=subprocess.Popen, pid=os.getpid() + 25, _handle=2**36)
        child.poll.return_value = None
        client, tunnel = Mock(family=socket.AF_INET), Mock()
        client.getsockopt.return_value = socket.SOCK_STREAM
        client.getsockname.return_value = HOST, 50001
        client.getpeername.return_value = HOST, 50002
        self.api.rows = [_row(50001, 50002, os.getpid()), _row(50002, 50001, child.pid)]
        self.images[child._handle] = child.pid, PYTHON

        @contextmanager
        def core(binary, payload):
            with socket.socket() as listener:
                listener.bind((HOST, json.loads(payload)['port']))
                listener.listen(1)
                yield Mock()

        self.core.side_effect = core

        def changed_path(size):
            self.images[child._handle] = child.pid, PureWindowsPath('C:/Other/python.exe')
            return b'private reply'

        def changed_handle(size):
            child._handle += 1
            self.images[child._handle] = child.pid, PYTHON
            return b'private request'

        for source, change in ((client, changed_handle), (tunnel, changed_path)):
            source.recv.side_effect = change
            with (patch.object(routes, '_wait_owner'), patch.object(routes, '_wait_ready'),
                  patch.object(routes.transport, '_tunnel',
                  return_value=nullcontext(tunnel)), patch.object(routes.select, 'select', return_value=([source], [], [])),
                  self.assertRaisesRegex(VpnError, '^unverified_client$')):
                routes.route_export(self.directory, self.owner, client, {child: PYTHON}, self.profile, HOST,
                                    self.port, sha256=self.sha, confirm_credentials=True)
            source.recv.assert_called_once()
            client.sendall.assert_not_called()
            tunnel.sendall.assert_not_called()

    @unittest.skipIf(sys.platform == 'win32', 'host guard outside Windows')
    def test_module_entry_rejects_non_windows_without_printing_input(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *self.command()],
                                input=self.uri, text=True, capture_output=True, timeout=15)
        self.assertEqual((result.returncode, result.stderr), (2, ''))
        self.assertEqual(json.loads(result.stdout), dict(ok=False, code='windows_required'))


@unittest.skipUnless(sys.platform == 'win32' and os.environ.get('PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA'),
                     'requires Windows with a pinned core in a dedicated test directory')
class NativeWindowsLaunch(Setup):
    def test_run_verified_python_and_refuse_blocked_profile(self):
        for blocked in (True, False):
            if blocked:
                self.save(['other.exe'], blocked_apps=['python.exe'])
            else:
                self.save(['python.exe'])
            args = self.command()
            args[args.index('--data') + 1] = os.environ['PROXY_WORKBENCH_TEST_WINDOWS_CORE_DATA']
            result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', *args], input=self.uri,
                                    text=True, capture_output=True, timeout=45)
            self.assertEqual(result.stderr, '')
            self.assertEqual(json.loads(result.stdout), dict(ok=False, code='app_blocked') if blocked else self.expected())
            self.assertEqual(result.returncode, 2 if blocked else 0)
            self.assertEqual(self.server.seen, int(not blocked))
