"""Mihomo -> filtered Trojan/TLS (or WebSocket) -> local HTTPS, never a system proxy."""
import asyncio
from contextlib import closing
import hashlib
from pathlib import Path
import socket
import ssl
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network import pace
from proxy_workbench.unblock.diagnosis import diagnose, stealth
from proxy_workbench.unblock.diagnosis.diagnose_net import DNS, Network, SAMPLE
from proxy_workbench.unblock.nodes.model import Node
from proxy_workbench.unblock.service.service import Service
from proxy_workbench.unblock.service.sites import Through
from proxy_workbench.unblock.ways import tls_hello
from proxy_workbench.unblock.ways.desync import DnsServer, Resolver
from tests.support.offline_guard import offline_network
from tests.unblock.diagnosis import test_unblock_diagnose as lab
from tests.unblock.ways import test_unblock_desync as local
from tests.unblock.ways.test_unblock_telegram import frame, handshake_reply, read_frame


class Fingerprint(local.Censor):
    """Reject the original cipher list even across multiple TLS records."""

    original = None

    def forbidden(self, chunks):
        try:
            message = tls_hello.parse(b''.join(chunks)).message
        except tls_hello.Incomplete:
            return False
        start = 39 + message[38]   # skip session id
        ciphers = message[start + 2:start + 2 + int.from_bytes(message[start:start + 2], 'big')]
        if self.original is None:
            self.original = ciphers
        return ciphers == self.original


class LocalVisit(Through):
    def _context(self, trust):
        return local.client_context()


@unittest.skipUnless(local.CORE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to the pinned Mihomo test folder')
class Interference(local.Loopback):
    async def asyncSetUp(self):
        # A rejected hello leaves the local TLS listener with a reset during its handshake.
        def on_error(loop, context):
            if (context.get('message') == 'Error on transport creation for incoming connection'
                    and isinstance(context.get('exception'), ConnectionResetError)):
                return
            loop.default_exception_handler(context)

        asyncio.get_running_loop().set_exception_handler(on_error)
        # A watcher from an earlier test may still have the previous gateway cached.
        self.enterContext(patch.object(pace, 'answer_time', return_value=None))
        isolated = pace.Pace()
        isolated._watch = lambda: None
        self.enterContext(patch.object(pace, 'CURRENT', isolated))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.origin = await self.site()
        self.cuts = []
        leaf = local.certificates()[1].split(b'-----END CERTIFICATE-----')[0] + b'-----END CERTIFICATE-----'
        self.pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(leaf.decode())).hexdigest()
        self.service = Service(Path(self.enterContext(tempfile.TemporaryDirectory())).resolve())
        self.addCleanup(self.service.close)
        self.service.sites.network = LocalVisit
        self.enterContext(patch.object(self.service, 'open'))
        self.enterContext(patch.object(self.service, 'network', return_value='loopback'))
        self.enterContext(patch.object(stealth, 'SITES', (local.SITE,)))
        self.resolver = local.Resolve(**{'entry.test': ('127.0.0.1',)})
        self.enterContext(patch.object(stealth.desync, 'Resolver', return_value=self.resolver))
        cores = stealth.controller.Cores
        self.enterContext(patch.object(stealth.controller, 'Cores', lambda _: cores(local.CORE)))

    def node(self, port, kind='trojan', **options):
        return Node.build(dict(type=kind, server='entry.test', port=port, password='sample', sni=local.SITE,
                               fingerprint=self.pin, **options))

    async def server(self, *, ws=False, cut=False, stall=False):
        # The only accepted destination is the test site. Its port is local and never supplied by a client.
        name = local.NAME
        header = (hashlib.sha224(b'sample').hexdigest().encode() + b'\r\n\1\3' + bytes([len(name)])
                  + name + b'\x01\xbb\r\n')

        async def serve(reader, writer):
            if ws:
                upgrade = await reader.readuntil(b'\r\n\r\n')
                writer.write(handshake_reply(upgrade, **{'Sec-WebSocket-Protocol': None}))
                first = b''
                while len(first) < len(header):
                    first += (await read_frame(reader))[1]
            else:
                first = await reader.readexactly(len(header))
            if not first.startswith(header):
                raise ConnectionError
            page, upstream = await asyncio.open_connection('127.0.0.1', self.origin)

            async def upload():
                upstream.write(first[len(header):])
                while data := ((await read_frame(reader))[1] if ws else await reader.read(8192)):
                    upstream.write(data)
                    await upstream.drain()

            task = asyncio.create_task(upload())
            try:
                sent = 0
                while data := await page.read(4096):
                    if cut:
                        data = data[:16384 - sent]
                    writer.write(frame(data) if ws else data)
                    await writer.drain()
                    sent += len(data)
                    if cut and sent == 16384:
                        self.cuts.append(sent)
                        if stall:
                            await task
                        break
                writer.close()
                await writer.wait_closed()
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                upstream.transport.abort()

        return await self.listen(serve, ssl=local.server_context())

    async def compare(self, nodes, suspect, method):
        self.service.save_nodes(nodes)
        started = time.monotonic()
        result = await asyncio.to_thread(self.service.act, dict(action='stealth.find', agree=True))
        elapsed = time.monotonic() - started
        self.assertEqual(result.get('code'), 'found', result)
        self.assertEqual((result['suspect'], result['method']), (suspect, method), result)
        self.assertGreaterEqual(result['trials'][-1]['size'], SAMPLE)
        self.assertTrue(self.served[-1].startswith(b'GET / HTTP/1.1'))
        self.assertEqual(result['direct'], dict(servers=True, encrypted_dns=True))
        self.assertFalse(result['applied'])
        self.assertEqual(self.resolver.asked, [nodes[0].server])
        self.assertTrue(self.resolver.closed)
        self.assertEqual(self.service.connection.view()['phase'], 'stopped')
        self.assertEqual(self.service.passing.stealth(), (result['id'], method))
        if __name__ == '__main__':
            print(f'{suspect} -> {method}, {elapsed:.3f}s including core, {result["ms"]}ms trials')
        return result

    async def test_sni(self):
        async with local.Censor(await self.server(), 'record') as censor:
            await self.compare([self.node(censor.port)], 'sni_blocked', 'records')
            self.assertEqual(censor.blocked, 1)

    async def test_fingerprint(self):
        async with Fingerprint(await self.server()) as censor:
            await self.compare([self.node(censor.port)], 'fingerprint', 'chrome')
            self.assertEqual(censor.blocked, 2)

    async def test_cut(self):
        nodes = [self.node(await self.server(cut=True)), self.node(await self.server(ws=True), network='ws')]
        await self.compare(nodes, 'cut', 'ws')
        self.assertEqual(self.cuts, [16384, 16384])

    async def test_stalled_without_a_reset(self):
        slow = self.node(await self.server(cut=True, stall=True))
        await self.compare([slow, self.node(await self.server(ws=True), network='ws')], 'throttled', 'ws')
        self.assertEqual(self.cuts, [16384, 16384])

    async def test_udp(self):
        with closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as sink:
            sink.bind(('127.0.0.1', 0))
            sink.setblocking(False)
            nodes = [self.node(sink.getsockname()[1], 'hysteria2'), self.node(await self.server())]
            await self.compare(nodes, 'udp_blocked', 'tcp')
            self.assertTrue(sink.recv(65535))

    async def test_closed_port_skips_the_hello_variants(self):
        with closing(socket.socket()) as closed:
            closed.bind(('127.0.0.1', 0))
            nodes = [self.node(closed.getsockname()[1]), self.node(await self.server())]
            result = await self.compare(nodes, 'unknown', 'tcp')
            self.assertEqual([row['code'] for row in result['trials']], ['unreachable', 'ok'])

    async def test_poisoned_dns(self):
        # A local DoH server supplies the real answer. The simulated system resolver returns a sinkhole.
        queries = []
        doh = await self.listen(lab.Sockets.resolver((lab.A,), queries), ssl=local.server_context())
        ports = {'127.0.0.1': doh, lab.A: self.origin}

        class Poisoned(Network):
            def resolvers(self):
                return (('127.0.0.1', local.SITE),)

            def _address(self, ip, port):
                return '127.0.0.1', ports[ip]

            def _context(self, trust):
                return local.client_context()

            async def system_dns(self, host, *, timeout):
                return DNS('ok', ('0.0.0.0',))

            async def quic(self, *args, **kwargs):
                return 'error'

        report = await diagnose.diagnose(local.SITE, network=Poisoned())
        self.assertEqual((report.code, report.confidence), ('dns_poisoned', 'high'))
        self.service.found(report)
        self.served.clear()
        queries.clear()

        class LoopbackResolver(Resolver):
            closed = False

            async def resolve(self, name):
                self.asked = [name]
                return tuple({lab.A: '127.0.0.1'}[ip] for ip in await super().resolve(name))

            async def close(self):
                await super().close()
                self.closed = True

        self.resolver = LoopbackResolver([DnsServer('127.0.0.1', port=doh)], context=local.client_context())
        stealth.desync.Resolver.return_value = self.resolver
        node = self.node(await self.server()).replace(server=local.SITE)
        result = await self.compare([node], 'dns_poisoned', 'encrypted_dns')
        self.assertEqual(len(result['trials']), 1)
        self.assertEqual(len(queries), 2)  # A and AAAA, only for the server.


if __name__ == '__main__':
    unittest.main()
