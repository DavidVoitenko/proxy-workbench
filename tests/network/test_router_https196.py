"""CLI → signed-off personal checks → TLS. Substitute only LAN addresses at the socket boundary."""
from contextlib import closing, contextmanager, redirect_stdout, redirect_stderr
import http.client
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.base import secrets
from proxy_workbench.network import router_profile_https as share
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn.devices import test_router_personal192 as measured
from tests.vpn import test_router182 as base
from tests.vpn.sharing import test_vpn_share_tls135 as tls
from tests.vpn import test_vpn_personal as fixture
from tests.network.test_router_profile137 import RULES
from tests.support.offline_guard import offline_network


ROUTER = '192.168.40.3'


class Guardrails(unittest.TestCase):
    def test_share_needs_personal_approval_explicit_ip_and_duration(self):
        required = ['--serve-https', 'link', '--serve-seconds', '30', '--confirm-router-ip', ROUTER]
        args = ['router-profile', '--input', 'owner', '--output', 'profile', '--confirm-owner']
        live = ['--personal-checks', 'personal.sqlite3']
        with patch.object(share, '_Listener', side_effect=AssertionError('unexpected network')):
            for extra in (required, required[:2] + live, required[2:] + live,
                          required + live + ['--include-credentials', '--confirm-credentials'],
                          required + live + ['--watch', '1'], required + live + ['--serve-seconds', '999999']):
                with redirect_stderr(io.StringIO()):
                    self.assertEqual(__main__.main(args + extra), 2)
            with patch.object(share.vpn_share_tls, 'load_settings', return_value=None), redirect_stderr(io.StringIO()):
                self.assertEqual(__main__.main(args + required + live), 2)


@unittest.skipUnless(os.name == 'posix' and os.path.isdir('/dev/fd'), 'local ephemeral TLS material')
class RouterTLS(unittest.TestCase):
    write = base.Passwall2.write
    cli = base.Passwall2.cli
    observe = measured.PersonalRefresh.observe

    def setUp(self):
        offline = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, offline, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.root, system_vault_factory=secrets.MemoryVault)))
        self.links = ['https://first.invalid:9443', 'http://second.invalid:8143']
        rows = fixture.PoolTests.add(self, '\n'.join(self.links), 'system')
        self.rows = {row['proxy']: row for row in rows}
        self.db = self.desk._db['system']
        self.now = time.time()
        self.observe(0, 5)
        self.observe(1, 100)
        self.source = self.root / 'input.txt'
        self.live = ['--personal-checks', str(self.desk.path)]
        self.settings, self.client = tls.make_settings(self.root, clients='192.168.40.0/24')
        self.enterContext(patch.object(share.vpn_share_tls, 'load_settings', return_value=self.settings))
        self.peer = ROUTER
        original_bind = share._Listener.server_bind
        original_accept = share._Listener.get_request

        def bind(server):
            server.server_address = ('127.0.0.1', 0)
            original_bind(server)
            self.local = server.server_address

        def accept(server):
            sock, (_, port) = original_accept(server)
            return sock, (self.peer, port)

        self.enterContext(patch.object(share._Listener, 'server_bind', bind))
        self.enterContext(patch.object(share._Listener, 'get_request', accept))

    def enable(self, target):
        self.out = self.root / (target + '.dat')
        self.state = self.out.with_name('.' + self.out.name + '.refresh.json')
        self.directory = self.root / ('secret-' + target)
        self.args = ['router-profile', '--input', str(self.source), '--output', str(self.out),
                     '--target', target, '--confirm-owner', '--max-exits', '1']
        self.write(self.links)
        if target == 'openclash':
            pool = [parse_exit(link, source=Source.OWNER_APPROVED) for link in self.links]
            self.source.write_bytes(vpn_devices.render_clash(pool, destination_policy=RULES).to_bytes())
        else:
            self.args += ['--input-format', 'links', '--confirm-nodes-only']
        code = self.cli('--preview-refresh', *self.live)['preview_token']
        self.cli('--enable-refresh', '--confirm-preview', code, *self.live)
        self.share_args = [*self.live, '--serve-https', str(self.directory),
                           '--serve-seconds', '60', '--confirm-router-ip', ROUTER]

    @contextmanager
    def serving(self):
        ready = threading.Event()
        begin = share._Session.issue
        handle = share._Listener.handle_request
        output, error = io.StringIO(), io.StringIO()
        result = []

        def start(session, directory):
            begin(session, directory)
            self.session = session

        def listen(server):
            ready.set()
            return handle(server)

        def run():
            result.append(__main__.main(self.args + self.share_args))

        with (patch.object(share._Session, 'issue', start),
              patch.object(share._Listener, 'handle_request', listen),
              redirect_stdout(output), redirect_stderr(error)):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            try:
                self.assertTrue(ready.wait(4), error.getvalue())
                self.link = self.directory / 'subscription.txt'
                url = urlsplit(self.link.read_text().strip())
                self.assertEqual((url.scheme, url.netloc), ('https', self.settings.origin[8:]))
                self.assertEqual(self.link.stat().st_mode & 0o777, 0o600)
                self.path = url.path
                yield
            finally:
                if hasattr(self, 'session'):
                    self.session.stopped.set()
                thread.join(6)
        self.assertFalse(thread.is_alive())
        self.assertIn(result, ([0], [2]))
        self.assertEqual(json.loads(output.getvalue().splitlines()[0])['code'], 'subscription_ready')
        for marker in (self.path, ROUTER, tls.HOST, '.invalid', '://', str(self.root)):
            self.assertNotIn(marker, output.getvalue() + error.getvalue())
        with self.assertRaises(OSError):
            socket.create_connection(self.local, timeout=1).close()

    def fetch(self, *, path=None, method='GET', headers=None):
        with closing(http.client.HTTPSConnection(tls.HOST, 8443, timeout=4, context=self.client)) as conn:
            conn._create_connection = lambda *a, **k: socket.create_connection(self.local, timeout=4)
            conn.request(method, path or self.path, headers=headers or {})
            response = conn.getresponse()
            return response.status, response.read(), response.getheader('ETag')

    def test_all_formats_deliver_exact_bytes_only_to_one_router(self):
        for kind in ('openclash', 'passwall2', 'homeproxy', 'podkop'):
            with self.subTest(kind=kind):
                self.enable(kind)
                with self.serving():
                    self.peer = '192.168.40.9'
                    with self.assertRaises(OSError):
                        self.fetch()
                    self.peer = ROUTER
                    self.assertEqual(self.fetch(path=self.path + '?extra')[0], 404)
                    self.assertEqual(self.fetch(headers={'Origin':'https://other.invalid'})[0], 404)
                    self.assertEqual(self.fetch(headers={'Host':'other.invalid'})[0], 404)
                    self.assertEqual(self.fetch(method='POST')[0], 405)
                    status, payload, etag = self.fetch()
                    self.assertEqual(status, 200)
                    self.assertEqual(payload, self.out.read_bytes())
                    self.assertNotIn(self.path.encode(), payload)
                    self.assertTrue(etag)
                    self.assertEqual(self.fetch()[0], 429)
                self.cli(*self.share_args, error='output_exists')

    def test_fresh_selection_and_revocation_are_rechecked_before_304(self):
        self.enable('openclash')
        with self.serving():
            status, first, old = self.fetch()
            self.assertEqual(status, 200)
            self.session.next_read = 0
            self.assertEqual(self.fetch(headers={'If-None-Match':old}), (304, b'', old))
            self.observe(0, 750, age=1)
            self.session.next_read = 0
            status, second, new = self.fetch(headers={'If-None-Match':old})
            self.assertEqual(status, 200)
            self.assertNotEqual(first, second)
            self.assertNotEqual(new, old)
            self.assertEqual(first, self.out.read_bytes())
            self.assertIn(b'second.invalid', second)
            self.cli('--revoke-refresh')
            self.session.next_read = 0
            self.assertEqual(self.fetch(headers={'If-None-Match':new}), (404, b'', None))
            self.assertTrue(self.session.stopped.wait(1))

    def test_failed_measurement_cannot_publish_stale_bytes(self):
        self.enable('podkop')
        with self.serving():
            self.observe(1, 999, age=1, status='failed')
            self.assertEqual(self.fetch(), (404, b'', None))
            self.assertTrue(self.session.stopped.wait(1))

    def test_changed_link_blocks_delivery(self):
        self.enable('homeproxy')
        with self.serving():
            self.link.write_text('replacement')
            self.assertEqual(self.fetch(), (404, b'', None))
            self.assertTrue(self.session.stopped.wait(1))

    def test_elapsed_limit_ends_idle_listener(self):
        self.enable('passwall2')
        with self.serving():
            self.session.end = time.monotonic() - 1
            self.assertTrue(self.session.stopped.wait(2))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
                         and os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'), 'pinned offline clients required')
    def test_clients_accept_the_delivered_profiles(self):
        from proxy_workbench.vpn.devices import bundle_check as check
        from proxy_workbench.network import router_profile_refresh
        from proxy_workbench.vpn import distribution as vpn_distribution

        self.enable('openclash')
        with self.serving():
            code, payload, _ = self.fetch()
            self.assertEqual(code, 200)
        data = self.root / 'offline-client'
        vpn_distribution.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, release = vpn_distribution.resolve_pinned(data)
        report = check.check('clash', release[1:], check.Pin(str(binary), digest), payload)
        self.assertEqual(report['status'], 'passed', report)
        self.enable('podkop')
        with self.serving():
            code, raw, _ = self.fetch()
            self.assertEqual(code, 200)
        name = 'PROXY_WORKBENCH_TEST_SING_BOX'
        pin = check.Pin(os.environ[name], os.environ[name + '_SHA256'])
        result = router_profile_refresh._validate(raw, os.environ[name + '_VERSION'], pin)
        self.assertEqual(result['status'], 'passed')
