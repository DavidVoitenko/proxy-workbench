"""Real loopback CONNECT, service verification and the encrypted serve handoff."""
import asyncio
import json
import ssl
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from socketserver import StreamRequestHandler, ThreadingTCPServer
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check, tls as personal_tls
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from tests.integrations.proxybroker import test_broker_preflight166 as preflight
from tests.proxies.own import test_broker_serve168 as vault
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_ca_integration import Connect, Target, service_cert
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.own.test_echo203 import _Tunnel


class _LocalSOCKS(StreamRequestHandler):
    """Fixed test fixture. It only terminates TLS locally."""
    def handle(self):
        self.connection.settimeout(4)
        if self.rfile.read(3) != b'\x05\x01\x02':
            return
        self.wfile.write(b'\x05\x02')
        credentials = b'\x01\x04test\x11local-test-secret'
        if self.rfile.read(len(credentials)) != credentials:
            return
        self.wfile.write(b'\x01\x00')
        request = b'\x05\x01\x00\x03\x09site.test\x01\xbb'
        if self.rfile.read(len(request)) != request:
            return
        self.wfile.write(b'\x05\x00\x00\x01' + bytes(6))
        with self.server.tls.wrap_socket(self.connection, server_side=True) as secure:
            Target(secure, self.client_address, self.server)


@unittest.skipUnless(file_vault.supported(), 'encrypted file support required')
class VerifiedPersonalTLS(unittest.TestCase):
    command = vault.Serve.command
    options = preflight.Owner.options

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        ca = issue('Temporary test CA')
        leaf = service_cert(ca)
        cert = self.data / 'server.pem'
        cert.write_bytes(pem(leaf) + private_key(leaf))
        service = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Connect))
        service.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        service.tls.load_cert_chain(cert)
        service.requests, service.tunnels = [], []
        self.start(service)
        self.service = service
        self.enterContext(patch.object(proxytool, 'TLS', ssl.create_default_context(cadata=pem(ca).decode())))
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.desk = personal.PersonalDesk(self.data, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)
        self.desk.handle('vault-create', {'password': vault.PASSWORD, 'confirm': True})
        address = f'http://test:local-test-secret@proxy.test:{service.server_port}'
        preview = self.desk.handle('preview', {'text': address})
        item, = self.desk.handle('import', {'ticket': preview['ticket'], 'storage': 'file', 'provider': 'Local'})['items']
        self.access = item['id']
        self.select = ['--account', self.access, '--revision', str(item['revision']), '--confirm-owner']
        self.args = ['proxybroker', '--verify-ssl', 'serve', *self.options(), '--types', 'HTTP', '--json']
        self.check('https://site.test/path?NO_PERSONAL_URL')

    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)

    def check(self, target):
        self.desk.handle('check', {'ids': [self.access], 'target': target})
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        item, = self.desk._items(access_ids=(self.access,))
        return item

    def test_authenticated_socks_and_nested_tls(self):
        for scheme in ('socks5', 'https'):
            with self.subTest(scheme=scheme):
                if scheme == 'socks5':
                    server = self.enterContext(ThreadingTCPServer(('127.0.0.1', 0), _LocalSOCKS))
                    server.tls = self.service.tls
                    origin = server
                else:
                    origin = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Target))
                    origin.socket = self.service.tls.wrap_socket(origin.socket, server_side=True)
                    self.start(origin)
                    server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Tunnel))
                    server.socket = self.service.tls.wrap_socket(server.socket, server_side=True)
                    server.routes = {'site.test:443': '127.0.0.1'}
                    server.port = origin.server_port
                origin.requests = []
                self.start(server)
                uri = f'{scheme}://test:local-test-secret@proxy.test:{server.server_address[1]}'
                ticket = self.desk.handle('preview', {'text': uri})['ticket']
                result = self.desk.handle('import', {'ticket': ticket, 'storage': 'file', 'provider': 'Local'})
                self.access, = [i['id'] for i in result['items'] if i['proxy'].startswith(scheme + '://')]
                item = self.check('https://site.test/tls')
                self.assertEqual(item['status'], 'passed')
                self.assertTrue(personal_tls.matches(self.desk, item))
                self.assertEqual(len(origin.requests), 1)
                self.assertNotIn('Proxy-Authorization', origin.requests[0][1])

    def test_verify_pinned_cli_without_rechecking(self):
        self.assertEqual(len(self.service.requests), 1)
        self.assertNotIn('Proxy-Authorization', self.service.requests[0][1])
        self.assertIn('Proxy-Authorization', self.service.tunnels[0][1])
        recorded, = self.desk._db['file'].execute('SELECT sample FROM personal_lessons').fetchone()
        self.assertNotIn('NO_PERSONAL_URL', recorded)
        self.assertNotIn('local-test-secret', recorded)
        self.assertIn('service_tls', json.loads(recorded))
        self.desk.close()
        args = ['-ssl', 'serve', '--types', 'HTTP']
        self.assertEqual(preflight.checks(proxybroker.preflight(args))['--verify-ssl'], 'pending')
        report = preflight.invoke(self, *self.options(), '--', *args, stdin=vault.PASSWORD + '\n')
        self.assertEqual(preflight.checks(report)['--verify-ssl'], 'matched')
        digest = report['preflight_sha256']
        result = self.command('--confirm-preflight', digest, '--seconds', '1')
        self.assertTrue(result['address'].startswith('http://127.0.0.1:'))
        self.assertEqual(len(self.service.requests), 1)
        self.args.remove('--verify-ssl')
        self.command('--confirm-preflight', digest, error='invalid_arguments')

    def test_latest_check_is_specific_to_account_target_and_method(self):
        item, = self.desk._items(access_ids=(self.access,))
        self.assertTrue(personal_tls.matches(self.desk, item))
        for change in ({'revision': 2}, {'checked_at': item['checked_at'] - 1}, {'storage': 'system'},
                       {'proxy': 'http://elsewhere.test:1234'}, {'auth': False}):
            self.assertFalse(personal_tls.matches(self.desk, dict(item, **change)))
        conn = self.desk._db['file']
        raw, = conn.execute('SELECT sample FROM personal_lessons').fetchone()
        for change in ({'status': 204}, {'method': 'HEAD'}, {'wire': {}}, {'service_tls': 'x' * 64},
                       {'error_code': 'failed'}, {'insecure': True}, {'headers_sent': False}):
            conn.execute('UPDATE personal_lessons SET sample=?', (json.dumps(dict(json.loads(raw), **change)),))
            self.assertFalse(personal_tls.matches(self.desk, item))
        conn.rollback()
        failed = self.check('https://wrong.test/new')
        self.assertEqual(failed['status'], 'failed')
        self.assertFalse(personal_tls.matches(self.desk, item))
        self.assertFalse(personal_tls.matches(self.desk, failed))

    def test_old_check_without_verified_response_is_ineligible(self):
        with patch.object(personal_check, 'check_one', return_value=vault.PASSED):
            self.check('https://site.test/legacy')
        self.desk.close()
        args = ['--verify-ssl', 'serve', '--types', 'HTTP']
        report = preflight.invoke(self, *self.options(), '--', *args, stdin=vault.PASSWORD + '\n', status=1)
        self.assertEqual(preflight.checks(report)['--verify-ssl'], 'blocked')
        self.command('--seconds', '1', error='account_filter_mismatch')

    def test_live_lease_and_host_requirement(self):
        self.desk.handle('connect', {'ids': [self.access], 'confirm': True})
        app = SimpleNamespace(personal=self.desk)
        port = self.desk.listener.port

        async def use(broker, valid):
            serving = asyncio.create_task(broker.serve(port=port, types=['HTTP'], seconds=10))
            lease = await asyncio.wait_for(broker.queue.get(), 4)
            broker.queue.task_done()
            if valid:
                self.assertEqual(lease.port, port)
                broker.stop()
                self.assertEqual(await serving, 'stopped')
                self.assertIsNone(broker.queue.get_nowait())
            else:
                self.assertIsNone(lease)
                with self.assertRaisesRegex(proxybroker.BrokerError, 'account_filter_mismatch'):
                    await serving

        async def run():
            await use(proxybroker.Broker(asyncio.Queue(), app=app, verify_ssl=True), True)
            with proxybroker.local_proxybroker(app=app, port=port, confirm_owner=True, verify_ssl=True) as mod:
                await use(mod.Broker(asyncio.Queue(), verify_ssl=False), True)
                with self.desk.lock:
                    self.desk._db['file'].execute('DELETE FROM personal_lessons')
                await use(mod.Broker(asyncio.Queue(), verify_ssl=False), False)

        asyncio.run(run())
        self.desk.handle('disconnect', {})
        self.assertEqual(len(self.service.requests), 1)
