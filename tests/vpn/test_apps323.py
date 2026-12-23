"""Desktop app export, an active macOS TCP stream and an independently relaunched client."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
from http.client import HTTPResponse
from http.server import BaseHTTPRequestHandler
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
from threading import Thread
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.clients import app_routes as routes
from proxy_workbench.vpn.macos import app_routes as mac
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.base.local_network import LocalHTTPServer
from proxy_workbench.vpn.clients.app_routes_probe import _auth
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from tests.vpn import test_vpn_preview as desktop
from tests.support.offline_guard import offline_network


HOST = '127.0.0.1'
ARCHIVE = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
GAMES = ['steam_osx', 'Discord']


class DirectApproval(unittest.TestCase):
    def test_exact_separate_consent_and_the_complete_profile_are_required(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        profile = directory / 'workbench-apps.yaml'
        profile.touch(mode=0o600)
        owner = parse_exit('http://127.0.0.1:19881', source=Source.OWNER_APPROVED)
        raw = routes.render([owner], ['curl', 'nc'], direct_apps=GAMES, confirm_direct=True).to_bytes()

        def read(content, **consent):
            profile.write_bytes(content)
            return mac._export_rules(profile, hashlib.sha256(content).hexdigest(), owner, **consent)

        with self.assertRaisesRegex(VpnError, '^direct_unsupported$'):
            read(raw)
        for wrong in (True, [], GAMES[:-1], [*GAMES, 'nc'], list(reversed(GAMES)), [n.lower() for n in GAMES]):
            with self.assertRaisesRegex(VpnError, '^confirmation_required$'):
                read(raw, approved_direct=wrong)
        for invalid in (raw.replace(b'MATCH,REJECT', b'MATCH,DIRECT'),
                        raw.replace(b'PROCESS-NAME,Discord', b'IN-USER,Discord'),
                        raw.replace(b'UDP,REJECT', b'UDP,DIRECT')):
            with self.assertRaisesRegex(VpnError, '^invalid_profile$'):
                read(invalid, approved_direct=GAMES)
        self.assertEqual(read(raw, approved_direct=GAMES), (['curl', 'nc'], []))


class _Marker(BaseHTTPRequestHandler):
    """Reply on the same socket, never forward. Only the proxy endpoint accepts CONNECT."""
    protocol_version = 'HTTP/1.1'
    timeout = 12

    def setup(self):
        super().setup()
        self.server.connections.append(self.client_address)

    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        if (self.server.auth is None or self.path != self.server.target
                or self.headers.get_all('Proxy-Authorization') != [self.server.auth]):
            return self.send_error(403)
        self.server.tunnels.append(self.client_address)
        self.send_response_only(200)
        self.end_headers()

    def do_GET(self):
        if ('Authorization' in self.headers or 'Proxy-Authorization' in self.headers
                or self.server.auth and self.client_address not in self.server.tunnels):
            return self.send_error(403)
        self.server.requests.append((self.client_address, self.path))
        self.send_response_only(200)
        self.send_header('Content-Length', str(len(self.server.marker)))
        self.end_headers()
        self.wfile.write(self.server.marker)


@unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
class ConcurrentExport(unittest.TestCase):
    def fixture(self, auth=None):
        server = self.enterContext(LocalHTTPServer((HOST, 0), _Marker))
        server.auth = auth
        server.connections, server.requests, server.tunnels = [], [], []
        server.marker = secrets.token_bytes(32)
        worker = Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        vpn_distribution.install(self.data, archive=Path(ARCHIVE))
        self.direct = self.fixture()
        self.exit = self.fixture(_auth(desktop.USER, desktop.SECRET))
        self.exit.target = f'{HOST}:{self.direct.server_port}'
        uri = f'http://{desktop.USER}:{desktop.SECRET}@{HOST}:{self.exit.server_port}'
        self.owner = parse_exit(uri, source=Source.OWNER_APPROVED)
        client = desktop.DesktopPreview.start(self)
        # As in DesktopPreview.grant, supply synthetic session-only measurement evidence.
        ticket = self.desk.handle('preview', dict(text=uri))['ticket']
        item, = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='QA'))['items']
        db = self.desk._db['session']
        now = time.time()
        self.assertTrue(personal_history.record(db, item['id'], item['revision'], 'https://owner.invalid/status',
                                                'passed', 25., now))
        db.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=25 WHERE id=?", (now, item['id']))
        selection = [{k: item[k] for k in ('id', 'storage', 'revision')}]
        response = client.post(desktop.URL, json=dict(
            action='app-export', format='clash', selection=selection, confirm=True,
            apps=['nc', 'curl'], blocked_apps=['Tracker'], direct_apps=GAMES, confirm_direct=True,
            include_credentials=False, confirm_credentials=False))
        self.assertEqual(response.status_code, 200)
        self.raw = response.json()['content'].encode()
        self.assertNotIn(desktop.SECRET.encode(), self.raw)
        self.profile = self.home / 'workbench-apps.yaml'
        self.profile.touch(mode=0o600)
        self.profile.write_bytes(self.raw)
        self.digest = hashlib.sha256(self.raw).hexdigest()
        self.listener = self.enterContext(socket.socket())
        self.listener.bind((HOST, 0))
        self.listener.listen(4)
        self.listener.settimeout(8)
        self.inbound = self.listener.getsockname()[1]
        self.children = {}

    @contextmanager
    def launch(self, path, args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE):
        with mac._system_client(self.home, self.listener, path, args, stdin, stdout) as child:
            try:
                with self.listener.accept()[0] as client:
                    yield child, client
            finally:
                if child.stdout is not None:
                    child.stdout.close()

    def route(self, client, *, host=HOST, port=None):
        return mac.route_export(self.data, self.owner, client, self.children, self.profile,
                                host, port or self.direct.server_port, sha256=self.digest,
                                approved_direct=GAMES, include_credentials=True, confirm=True)

    def test_exactly_registered_blocked_and_unlisted_programs_still_have_no_route(self):
        code = ('import socket; '
                f's=socket.create_connection(("{HOST}", {self.inbound}), 8); '
                'assert not s.recv(1)')
        for name in ('Tracker', 'Unlisted'):
            app = self.home / name
            shutil.copy(mac._process_path(os.getpid()), app)
            with self.launch(app, ['-I', '-S', '-B', '-c', code]) as (child, client):
                self.children[child] = app
                with self.assertRaisesRegex(VpnError, '^app_blocked$'):
                    self.route(client)
        self.assertFalse(self.exit.connections or self.direct.connections)

    def test_desktop_export_proves_live_restart_same_name_refusal_and_preset_direct(self):
        nc, curl = Path('/usr/bin/nc'), Path('/usr/bin/curl')
        args = ['-n', '-w', '20', HOST, str(self.inbound)]
        local, peer = socket.socketpair()
        with (local, peer, self.launch(nc, args, peer, peer) as (first, connection),
              ThreadPoolExecutor(max_workers=1) as pool):
            peer.close()
            local.settimeout(8)
            self.children[first] = nc

            def exchange(step, close=False):
                option = 'close' if close else 'keep-alive'
                local.sendall(f'GET /{step} HTTP/1.1\r\nHost: {self.exit.target}\r\nConnection: {option}\r\n\r\n'.encode())
                with HTTPResponse(local) as reply:
                    reply.begin()
                    self.assertEqual((reply.status, reply.read()), (200, self.exit.marker))

            def relay():
                with connection:
                    return self.route(connection)

            with self.launch(curl, ['--disable', '--silent', '--max-time', '20',
                                    f'http://{HOST}:{self.inbound}/first']) as (other, accepted):
                self.children[other] = curl
                live = pool.submit(relay)
                exchange('before')
                with socket.create_connection((HOST, self.inbound), timeout=3), self.listener.accept()[0] as outsider:
                    with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                        self.route(outsider)
                self.assertEqual(self.route(accepted), 'curl')
                accepted.close()
                self.assertEqual(other.wait(timeout=3), 0)
                self.assertEqual(other.stdout.read(), self.exit.marker)
            self.assertIsNone(first.poll())
            exchange('between')
            # The prior Popen cannot grant a new launch. Close the refused
            # stream and use a fresh connection after registering another child.
            with self.assertRaisesRegex(VpnError, '^unverified_client$'):
                with self.launch(curl, ['--disable', '--silent', '--max-time', '20',
                                        f'http://{HOST}:{self.inbound}/stale']) as (_, accepted):
                    self.route(accepted)
            with self.launch(curl, ['--disable', '--silent', '--max-time', '20',
                                    f'http://{HOST}:{self.inbound}/second']) as (replacement, accepted):
                self.children[replacement] = curl
                self.assertEqual(self.route(accepted), 'curl')
                accepted.close()
                self.assertEqual(replacement.wait(timeout=3), 0)
                self.assertEqual(replacement.stdout.read(), self.exit.marker)
            self.assertIsNone(first.poll())
            self.assertFalse(live.done())
            exchange('after')
            self.assertFalse(self.direct.connections)
            self.check_preset()
            exchange('final', close=True)
            self.assertEqual(live.result(timeout=5), 'nc')
        self.assertEqual(len(self.exit.tunnels), 3)
        self.assertEqual(self.exit.connections, self.exit.tunnels)
        self.assertEqual([path for _, path in self.exit.requests],
                         ['/before', '/first', '/between', '/second', '/after', '/final'])
        self.assertEqual(self.exit.requests[0][0], self.exit.requests[-1][0])
        self.assertEqual([path for _, path in self.direct.requests], ['/preset'])
        self.assertEqual(len(self.direct.connections), 1)
        self.assertFalse(self.direct.tunnels)
        self.assertEqual(self.profile.read_bytes(), self.raw)

    def check_preset(self):
        # A disposable copy of our own interpreter with one preset name. No installed game is opened.
        app = self.home / 'Discord'
        shutil.copy(mac._process_path(os.getpid()), app)
        code = ('import socket, sys; from http.client import HTTPResponse; '
                f's=socket.create_connection(("{HOST}", {self.inbound}), 8); '
                's.sendall(b"GET /preset HTTP/1.1\\r\\nHost: localhost\\r\\nConnection: close\\r\\n\\r\\n"); '
                'response=HTTPResponse(s); response.begin(); sys.stdout.buffer.write(response.read())')
        with self.launch(app, ['-I', '-S', '-B', '-c', code]) as (direct, accepted):
            self.children[direct] = app
            for host, port in (('192.0.2.1', 12345), (HOST, 80), (HOST, self.inbound), (HOST, self.exit.server_port)):
                with self.assertRaisesRegex(VpnError, '^invalid_target$'):
                    self.route(accepted, host=host, port=port)
            self.assertEqual(self.route(accepted), app.name)
            accepted.close()
            self.assertEqual(direct.wait(timeout=3), 0)
            self.assertEqual(direct.stdout.read(), self.direct.marker)
