"""ProxyBroker 0.3.2 TLS selection over real private collection checks."""
import asyncio
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from socketserver import StreamRequestHandler
import ssl
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from tests.project import test_brokercli210 as commands
from tests.proxies.jobs import test_health218 as transfers
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.proxies.own.test_echo203 import _Tunnel
from tests.proxies.providers.test_exit_sample_tls import _leaf_cert
from tests.support.workbench_support import add_candidate, store_profile


class _LocalSocks(StreamRequestHandler):
    """Only the fixed local origin. Never connect to a client-supplied address."""

    def handle(self):
        self.connection.settimeout(4)
        if self.rfile.read(3) != b'\x05\x01\x00':
            return
        self.wfile.write(b'\x05\x00')
        connect = b'\x05\x01\x00\x03\x09localhost' + self.server.port.to_bytes(2, 'big')
        if self.rfile.read(len(connect)) != connect:
            return
        self.wfile.write(b'\x05\x00\x00\x01' + bytes(6))
        with self.server.tls.wrap_socket(self.connection, server_side=True) as secure:
            transfers._Service(secure, self.client_address, self.server)


class Certificates(unittest.TestCase):
    serve = transfers.LiveTransfers.serve
    cli = commands.QueuePrefix.cli

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(proxytool.Workbench(self.home))
        self.conn = self.workbench.conn
        self.group = db.create_collection(self.conn, 'Local', collection_id='col-owner')
        self.source = proxybroker.PrivateCollection(self.home, self.group, 1, 'owned', 1)
        self.options = ['--data', str(self.home), '--collection', self.group, '--collection-revision', '1',
                        '--profile', 'owned', '--profile-revision', '1', '--confirm-owner']
        self.root = issue('Temporary TLS CA')
        self.enterContext(patch.object(proxytool, 'TLS', ssl.create_default_context(cadata=pem(self.root).decode())))
        self.service = self.origin(_leaf_cert(self.root, 'localhost'))
        address = f'localhost:{self.service.server_port}'
        self.config = proxytool.validate_targets([dict(url=f'https://{address}/PRIVATE')],
                                                 SimpleNamespace(attempts=1, timeout=4, max_bytes=32768))
        store_profile(self.conn, 'owned', self.config)
        self.relays = []
        for country in ('DE', 'NL'):
            relay = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _Tunnel))
            relay.routes = {address: '127.0.0.1'}
            relay.port = self.service.server_port
            self.serve(relay)
            self.relays.append(relay)
            uri = f'http://127.0.0.1:{relay.server_port}'
            add_candidate(self.conn, uri, collection_id=self.group, origin='manual')
            self.conn.execute('INSERT INTO candidate_meta(proxy,country) VALUES (?,?)', (uri, country))
        self.conn.commit()

    def origin(self, leaf):
        cert = self.home / 'origin.pem'
        cert.write_bytes(private_key(leaf) + pem(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert)
        service = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), transfers._Service))
        service.requests = []
        service.socket = context.wrap_socket(service.socket, server_side=True)
        self.serve(service)
        return service

    def measure(self):
        scope = jobs.Scope(self.group, 'owned', 1, budgets={'workers': 1})
        self.workbench.jobs().submit('check', scope, jobrunner.queue_items(self.workbench, self.group))
        result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)
        return [json.loads(payload) for payload, in self.conn.execute('SELECT payload FROM results')]

    def test_trust_and_name_are_required_in_the_service_session(self):
        strangers = [self.origin(_leaf_cert(issue('Foreign CA'), 'localhost')),
                     self.origin(_leaf_cert(self.root, 'wrong.invalid'))]
        for relay, service in zip(self.relays, strangers):
            relay.port = service.server_port
        rows = self.measure()
        self.assertEqual(len(rows), 2)
        for row in rows:
            sample, = row['samples']
            self.assertEqual(sample['wire']['status'], 200)
            self.assertEqual(sample['error_code'], 'TLS_CERT_INVALID')
            self.assertIs(sample['ok'], False)
            self.assertNotIn('headers_sent', sample)
            self.assertNotIn('tls_verified', sample)
        self.assertFalse(any(service.requests for service in strangers))
        self.assertEqual(self.cli('-ssl', 'find', *self.options), ('', ''))

    def test_socks_selection_requires_the_same_verified_service(self):
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), _LocalSocks))
        server.port, server.tls = self.service.server_port, self.service.socket.context
        server.requests = []
        self.serve(server)
        uri = f'socks5://127.0.0.1:{server.server_port}'
        add_candidate(self.conn, uri, collection_id=self.group, origin='manual')
        self.conn.commit()
        self.measure()
        self.assertEqual(self.cli('find', '-ssl', *self.options, '-p', 'SOCKS5'), (uri + '\n', ''))
        self.assertEqual(len(server.requests), 1)

    def test_get_over_unchecked_hostname_cannot_claim_verification(self):
        # Isolated negative control. Even a readable 200 from a trusted
        # certificate cannot qualify if the client omitted the name check.
        context = ssl.create_default_context(cadata=pem(self.root).decode())
        context.check_hostname = False
        with patch.object(proxytool, 'TLS', context):
            rows = self.measure()
        self.assertEqual(len(self.service.requests), 2)
        for row in rows:
            sample, = row['samples']
            self.assertIs(sample['ok'], True)
            self.assertNotIn('tls_verified', sample)
        self.assertEqual(self.cli('find', '-ssl', *self.options, '--types', 'HTTPS'), ('', ''))

    def test_legacy_script_pages_and_filters(self):
        rows = self.measure()
        for row in rows:
            self.assertIs(row['samples'][0].get('tls_verified'), True, row)
        self.assertEqual(len(self.service.requests), 2)
        args = [*self.options, '--types', 'HTTPS', '--page-size', '1']
        first = json.loads(self.cli('--verify-ssl', 'find', *args)[0])
        self.assertEqual(first['items'][0]['types'], {'HTTPS': None})
        rest = [*args, '--cursor', first['next_cursor']]
        last = json.loads(self.cli('grab', '-ssl', *rest)[0])
        self.assertIsNone(last['next_cursor'])
        self.assertNotEqual(first['items'][0]['port'], last['items'][0]['port'])
        for flags in (['--verified-types'], ['-ssl', '--strict'], ['-ssl', '-c', 'DE'], ['-ssl', '--sort', 'speed']):
            self.cli('find', *flags, *rest, error='invalid_cursor')
        port = self.relays[0].server_port
        provider = self.home / 'saved.txt'
        provider.write_text(f'127.0.0.1:{port}\n')
        self.assertEqual(self.cli('-ssl', '--provider', provider, 'grab', *self.options, '-p', 'HTTPS',
                                  '-s', '-c', 'DE', '--sort', 'speed', '--max-latency', '30000'),
                         (f'http://127.0.0.1:{port}\n', ''))
        script = self.home / 'old.py'
        script.write_text("""import asyncio
from proxybroker import Broker
async def run():
    q = asyncio.Queue()
    b = Broker(q, verify_ssl=True)
    await b.find(types=['HTTPS'], countries=['DE'])
    p = await q.get()
    assert p.types == {'HTTPS': None} and await q.get() is None
    print(p.port)
asyncio.run(run())
""")
        self.assertEqual(self.cli('run', *self.options, script), (f'{port}\n', ''))
        self.assertEqual(len(self.service.requests), 2)
        self.conn.execute("UPDATE results SET payload=json_remove(payload,'$.samples[0].tls_verified')")
        self.cli('grab', '-ssl', *rest, error='invalid_cursor')
        self.assertEqual(self.cli('-ssl', 'run', *self.options, self.empty_script()), ('', ''))
        self.assertEqual(self.cli('find', *self.options, '-ssl'), ('', ''))
        self.assertEqual(len(self.cli('grab', *self.options, '-s', '-p', 'HTTPS')[0].splitlines()), 2)

    def empty_script(self):
        script = self.home / 'no_tls.py'
        script.write_text("""import asyncio
from proxybroker.api import Broker
async def run():
    q = asyncio.Queue()
    await Broker(q, verify_ssl=False).grab()
    assert q.get_nowait() is None and q.empty()
asyncio.run(run())
""")
        return script

    def test_saved_routes_cannot_be_reassigned_or_combined(self):
        rows = self.measure()
        first, second = rows
        options = dict(source=self.source, confirm_owner=True)
        q = asyncio.Queue()
        broker = proxybroker.Broker(q, verify_ssl=True, **options)
        port = self.relays[0].server_port

        async def run():
            await broker.find(types=['HTTPS'], data=[('127.0.0.1', port, ['HTTPS'])])
            self.assertEqual(q.get_nowait().port, port)
            self.assertIsNone(q.get_nowait())
            await broker.grab(data=[('127.0.0.1', port, ['HTTP'])])
            self.assertIsNone(q.get_nowait())
            cursor = await broker.find(page_size=1)
            q.get_nowait()
            self.assertIsNone(q.get_nowait())
            with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_cursor'):
                await proxybroker.Broker(q, **options).find(page_size=1, cursor=cursor)
            self.assertIsNone(q.get_nowait())
            with proxybroker.local_proxybroker(**options) as module:
                legacy = module.Broker(q, verify_ssl=True)
                for field, value in (('tls_binding', second['samples'][0]['tls_binding']),
                                     ('tls_verified', 1), ('tls_verified', False), ('insecure', True),
                                     ('headers_sent', False), ('target', 1), ('error_code', 'TLS_ERROR')):
                    row = dict(first, samples=[dict(first['samples'][0], **{field: value})])
                    self.conn.execute('UPDATE results SET payload=? WHERE proxy=?', (json.dumps(row), first['proxy']))
                    for producer in (legacy, broker):
                        await producer.find(types=['HTTPS'], data=[first['proxy']])
                        self.assertIsNone(q.get_nowait(), field)
                        self.assertTrue(q.empty())
        asyncio.run(run())
        self.assertEqual(len(self.service.requests), 2)
