"""Desktop export to the installed CLI and two sandboxed macOS clients, loopback only."""
import base64
import hashlib
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.clients import app_routes as vpn_app_routes
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn import test_vpn_preview as desktop
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.providers.test_exit_sample_tls import _ConnectHandler


HOST = '127.0.0.1'
ARCHIVE = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')


class AppMac(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.profile = self.home / 'workbench-apps.yaml'
        self.profile.touch(mode=0o600)
        self.ca = self.home / 'ca.pem'
        self.trap = self.enterContext(socket.socket())
        self.trap.bind((HOST, 0))
        self.trap.listen()
        self.trap.setblocking(False)
        self.port = self.trap.getsockname()[1]
        self.uri = 'http://fixture:password-fixture@127.0.0.1:19881'

    def cli(self, app, *extra, code=None, credentials=True, **opts):
        flags = dict(profile=self.profile, data=self.data, sha256=self.digest, app=app,
                     target=HOST, port=self.port, path='/fixture', **{'ca-file': self.ca})
        flags.update(opts)
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'app-routes', 'run-mac', '--confirm-owner']
        if credentials:
            cmd.append('--confirm-credentials')
        for key, value in flags.items():
            cmd.extend(['--' + key, str(value)])
        result = subprocess.run(cmd + list(extra), input=self.uri + '\n', capture_output=True, text=True, timeout=40)
        self.assertEqual(result.stderr, '')
        self.assertNotIn('password-fixture', result.stdout)
        self.assertNotIn(HOST, result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(result.returncode, 2 if code else 0, report)
        if code:
            self.assertIn(report, [dict(ok=False, code=c) for c in (code if isinstance(code, tuple) else (code,))])
        return report

    def save(self, raw):
        self.profile.write_bytes(raw)
        self.digest = hashlib.sha256(raw).hexdigest()

    def test_refuse_arbitrary_arguments_without_echoing_input(self):
        self.digest = '0' * 64
        self.cli('/usr/bin/nc', code='invalid_arguments')
        self.cli('curl', '--app', 'nc', code='invalid_arguments')
        self.cli('nc', '--exec', 'password-fixture', code='invalid_arguments')

    @unittest.skipUnless(sys.platform == 'darwin', 'requires ordinary macOS user')
    def test_refuse_before_launch_without_core_or_ca(self):
        owner = parse_exit(self.uri, source=Source.OWNER_APPROVED)
        self.save(vpn_app_routes.render([owner], ['curl']).to_bytes())
        self.cli('curl', credentials=False, code='confirmation_required')
        self.cli('curl', sha256='0'*64, code='profile_mismatch')
        self.cli('curl', path='/"\nurl = "http://127.0.0.1', code='invalid_target')
        self.cli('curl', target='owner.invalid', code='invalid_target')
        link = self.home / 'link'
        link.symlink_to(self.profile)
        self.cli('curl', profile=link, code='unsafe_path')
        self.save(vpn_app_routes.render([owner], ['curl'], direct_apps=['nc'], confirm_direct=True).to_bytes())
        self.cli('curl', code='direct_unsupported')
        self.save(vpn_app_routes.render([owner], ['curl'], include_credentials=True, confirm=True).to_bytes())
        self.cli('curl', code='invalid_profile')

    def desktop_exit(self):
        root = issue('Temporary service root')
        leaf = issue(HOST, root, is_ca=False)
        self.ca.write_bytes(pem(root))
        chain = self.home / 'server.pem'
        chain.write_bytes(pem(leaf) + private_key(leaf))
        exit_server = self.enterContext(ThreadingHTTPServer((HOST, 0), _ConnectHandler))
        exit_server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        exit_server.tls.load_cert_chain(chain)
        exit_server.lock = threading.Lock()
        exit_server.requests, exit_server.tunnels, exit_server.answers = [], [], []
        thread = threading.Thread(target=exit_server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(exit_server.shutdown)
        self.uri = f'http://fixture:password-fixture@{HOST}:{exit_server.server_port}'
        vpn_distribution.install(self.data, archive=Path(ARCHIVE))
        client = desktop.DesktopPreview.start(self)
        ticket = self.desk.handle('preview', dict(text=self.uri))
        item, = self.desk.handle('import', dict(ticket=ticket['ticket'], storage='session', provider='QA'))['items']
        conn = self.desk._db['session']
        now = time.time()
        self.assertTrue(personal_history.record(conn, item['id'], item['revision'], 'https://owner.invalid/status',
                                                'passed', 25., now))
        conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=25 WHERE id=?", (now, item['id']))
        selection = [{key: item[key] for key in ('id', 'storage', 'revision')}]
        return exit_server, client, selection

    @unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
    def test_desktop_profiles_cli_curl_and_nc_get_verified_https_only_through_the_exit(self):
        exit_server, client, selection = self.desktop_exit()
        unrelated = self.home / 'wrong-ca.pem'
        unrelated.write_bytes(pem(issue('Unrelated root')))
        for app, other, blocked in [('curl', 'nc', ['nc']), ('nc', 'curl', [])]:
            with self.subTest(app=app):
                response = client.post(desktop.URL, json=dict(
                    action='app-export', format='clash', selection=selection, confirm=True, apps=[app],
                    blocked_apps=blocked, direct_apps=[], confirm_direct=False, include_credentials=False,
                    confirm_credentials=False))
                self.assertEqual(response.status_code, 200)
                raw = response.json()['content'].encode()
                self.save(raw)
                self.cli(other, code='app_blocked')
                self.assertEqual(len(exit_server.tunnels), 0)
                marker = secrets.token_bytes(64)
                exit_server.answers.append((200, marker))
                self.assertEqual(self.cli(app), dict(ok=True, app=app, status=200, bytes=len(marker),
                                                     body_sha256=hashlib.sha256(marker).hexdigest()))
                self.assertEqual(self.profile.read_bytes(), raw)
                (authority, headers), = exit_server.tunnels
                self.assertEqual(authority, f'{HOST}:{self.port}')
                self.assertEqual(headers['Proxy-Authorization'],
                                 'Basic ' + base64.b64encode(b'fixture:password-fixture').decode())
                (path, headers), = exit_server.requests
                self.assertEqual((path, headers['Host']), ('/fixture', authority))
                self.assertNotIn('Proxy-Authorization', headers)
                exit_server.tunnels.clear()
                exit_server.requests.clear()
                # An aborting client can exit before the relay verifies its final TLS alert.
                self.cli(app, code=('client_failed', 'unverified_client'), **{'ca-file': unrelated})
                self.assertEqual(len(exit_server.tunnels), 1)
                self.assertEqual(exit_server.requests, [])
                exit_server.tunnels.clear()
                with self.assertRaises(BlockingIOError):
                    self.trap.accept()

        # A bound port without a listener cannot be taken by another server.
        closed = self.enterContext(socket.socket())
        closed.bind((HOST, 0))
        self.uri = f'http://{HOST}:{closed.getsockname()[1]}'
        owner = parse_exit(self.uri, source=Source.OWNER_APPROVED)
        self.save(vpn_app_routes.render([owner], ['curl', 'nc']).to_bytes())
        for app in ('curl', 'nc'):
            self.cli(app, credentials=False, code=('tunnel_failed', 'client_failed', 'unverified_client'))
            with self.assertRaises(BlockingIOError):
                self.trap.accept()

    @unittest.skipUnless(sys.platform == 'darwin' and ARCHIVE, 'requires pinned local macOS Mihomo archive')
    def test_plan_selects_exact_clients_paths_and_ports_and_stops_after_first_failure(self):
        server, client, selection = self.desktop_exit()
        response = client.post(desktop.URL, json=dict(
            action='app-export', format='clash', selection=selection, confirm=True, apps=['curl', 'nc'],
            blocked_apps=[], direct_apps=[], confirm_direct=False, include_credentials=False,
            confirm_credentials=False))
        self.assertEqual(response.status_code, 200)
        self.save(response.json()['content'].encode())
        second = self.enterContext(socket.socket())
        second.bind((HOST, 0))
        second.listen()
        second.setblocking(False)
        other = second.getsockname()[1]
        plan = self.home / 'requests.json'
        plan.touch(mode=0o600)
        raw = json.dumps(dict(
            profile_sha256=self.digest, ca_sha256=hashlib.sha256(self.ca.read_bytes()).hexdigest(),
            requests=dict(
                unused=dict(app='curl', target=HOST, port=self.port, path='/unselected'),
                ready=dict(app='nc', target=HOST, port=other, path='/ready'),
                health=dict(app='curl', target=HOST, port=self.port, path='/health')))).encode()
        plan.write_bytes(raw)
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'app-routes', 'run-mac-plan',
               '--profile', str(self.profile), '--sha256', self.digest, '--data', str(self.data),
               '--plan', str(plan), '--plan-sha256', hashlib.sha256(raw).hexdigest(),
               '--ca-file', str(self.ca), '--confirm-owner', '--confirm-credentials',
               '--select', 'health', '--select', 'ready']
        first, last = secrets.token_bytes(32), secrets.token_bytes(16)
        for fail in (False, True):
            server.answers[:] = [(200, first), (302 if fail else 201, last)]
            extra = ['--select', 'unused'] if fail else []
            result = subprocess.run(cmd + extra, input=self.uri + '\n', capture_output=True, text=True, timeout=60)
            self.assertEqual(result.stderr, '')
            self.assertEqual(result.returncode, 2 if fail else 0, result.stdout)
            expected = [dict(app='curl', status=200, bytes=len(first), body_sha256=hashlib.sha256(first).hexdigest())]
            if fail:
                report = json.loads(result.stdout)
                self.assertIn(report['code'], ('client_failed', 'unverified_client'))
                self.assertEqual(report, dict(ok=False, code=report['code'], failed_index=2, results=expected))
            else:
                expected.append(dict(app='nc', status=201, bytes=len(last), body_sha256=hashlib.sha256(last).hexdigest()))
                self.assertEqual(json.loads(result.stdout), dict(ok=True, results=expected))
            self.assertEqual([name for name, _ in server.tunnels], [f'{HOST}:{self.port}', f'{HOST}:{other}'])
            self.assertEqual([(path, headers['Host']) for path, headers in server.requests],
                             [('/health', f'{HOST}:{self.port}'), ('/ready', f'{HOST}:{other}')])
            self.assertTrue(all('Proxy-Authorization' not in headers for _, headers in server.requests))
            for trap in (self.trap, second):
                with self.assertRaises(BlockingIOError):
                    trap.accept()
            self.assertEqual(plan.read_bytes(), raw)
            server.tunnels.clear()
            server.requests.clear()
