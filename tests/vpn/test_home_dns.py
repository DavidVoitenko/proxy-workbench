"""DNS on a closed LAN and the bytes passed on, with no outside service."""
import asyncio
import ipaddress
import ssl
import struct
import unittest
from unittest import mock

from proxy_workbench.network.dns import lab
from proxy_workbench.unblock.ways import tls_hello
from proxy_workbench.vpn import home_dns as dns


HOST, TV, ROUTER = '192.168.3.8', '192.168.3.60', '192.168.3.1'
SITE = 'video.example'


def query(name=SITE, kind=1):
    return struct.pack('!6H', 5678, 0x100, 1, 0, 0, 0) + lab.encode_name(name) + struct.pack('!HH', kind, 1)


def flight(name=SITE):
    outgoing = ssl.MemoryBIO()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client = context.wrap_bio(ssl.MemoryBIO(), outgoing, server_hostname=name)
    with unittest.TestCase().assertRaises(ssl.SSLWantReadError):
        client.do_handshake()
    return outgoing.read()


class Questions(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 0.0
        self.dns = dns.Questions(HOST, [TV], sites=[SITE], router=ROUTER, clock=lambda: self.now)
        self.router = self.enterContext(mock.patch.object(dns, '_router', autospec=True))

    async def test_only_named_devices_get_a_ticket_and_no_second_route(self):
        for other in ['192.168.3.61', '203.0.113.1', HOST]:
            self.assertIsNone(await self.dns.answer(other, query()))
            self.assertIsNone(await self.dns.answer(other, query('other.example')))
        for name in (SITE, 'cdn.Video.EXAMPLE'):
            request = bytearray(query(name))
            request[11] = 1
            request.extend(b'\0\0)\x04\xd0' + bytes(6))
            result = lab.parse_message(await self.dns.answer(TV, bytes(request)))
            self.assertEqual(result.id, 5678)
            self.assertEqual(result.answers, ((name.lower(), 1, 1, ipaddress.ip_address(HOST).packed),))
        for kind in (28, 64, 65):
            result = lab.parse_message(await self.dns.answer(TV, query(kind=kind)))
            self.assertEqual((result.answers, result.flags & 15), ((), 0))
        self.assertTrue(self.dns.permits(TV, SITE))
        self.assertFalse(self.dns.permits('192.168.3.61', SITE))
        self.assertFalse(self.dns.permits(TV, 'other.example'))
        self.now = 120
        self.assertFalse(self.dns.permits(TV, SITE))
        self.assertEqual(self.dns.tickets, {})
        self.router.assert_not_called()

    async def test_ordinary_queries_go_to_router_without_client_options_or_chosen_names(self):
        async def answer(address, request, tcp):
            self.assertEqual(address, ROUTER)
            self.assertEqual(request[:2], b'\x00\x09')
            self.assertEqual(request[2:], original[2:])
            return request[:2] + b'\x81\x80' + request[4:]
        self.router.side_effect = answer
        with mock.patch.object(dns.secrets, 'randbits', return_value=9):
            for tcp, name in ((True, 'notvideo.example'), (False, 'video.example.test')):
                original = query(name)
                with_opt = original[:11] + b'\1' + original[12:] + b'\0\0)\x04\xd0' + bytes(6)
                reply = await self.dns.answer(TV, with_opt, tcp=tcp)
                self.assertEqual(reply, original[:2] + b'\x81\x80' + original[4:])
                self.assertFalse(self.dns.permits(TV, name))
                self.assertEqual(self.router.call_args.args[-1], tcp)

    async def test_unsolicited_wrong_and_oversized_answers_fail_closed(self):
        original = query('other.example')
        with mock.patch.object(dns.secrets, 'randbits', return_value=5678):
            right = original[:2] + b'\x81\x80' + original[4:]
            alias = right[:7] + b'\1' + right[8:] + lab.encode_name(SITE) + struct.pack('!HHIH4s', 1, 1, 1, 4, bytes(4))
            for invalid in [b'', original, b'xx' + right[2:], right[:12] + query()[12:], alias, right + bytes(4096)]:
                self.router.return_value = invalid
                self.assertEqual(lab.parse_message(await self.dns.answer(TV, original)).flags & 15, 2)
            self.router.return_value = right + bytes(600)
            self.assertTrue(lab.parse_message(await self.dns.answer(TV, original)).flags & 0x200)
            self.router.side_effect = TimeoutError
            self.assertEqual(lab.parse_message(await self.dns.answer(TV, original)).flags & 15, 2)

    async def test_invalid_queries_and_local_or_numeric_names_never_reach_a_resolver(self):
        valid = query()
        for bad in (b'', valid[:-1], valid + b'junk', valid + bytes(1300), valid[:2] + b'\x81' + valid[3:],
                    valid[:5] + b'\2' + valid[6:], valid[:12] + b'\xc0\x0c' + valid[-4:],
                    valid[:12] + b'\rvideo.example\0' + valid[-4:], query(kind=255), query(kind=41),
                    query('127.1'), query('1.1.1.1'), query('printer.local'), query('tv.home.arpa'),
                    query('router.lan'), query('bad\nname.example'), query('0x7f.0x1')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                await self.dns.answer(TV, bad)
        self.router.assert_not_called()
        for sites, router in ((['*.example'], ROUTER), (['10.1.1.1'], ROUTER), ([], ROUTER),
                              ([SITE] * 65, ROUTER), ([SITE], None)):
            with self.assertRaises(ValueError):
                dns.Questions(HOST, [TV], sites=sites, router=router)

    async def test_gateway_never_asks_router_and_forgets_the_oldest_name(self):
        names = dns.Questions(HOST, [TV])
        for number in range(dns.MAX_NAMES + 1):
            await names.answer(TV, query(f's{number}.example'))
        self.assertEqual(len(names.tickets), dns.MAX_NAMES)
        self.assertFalse(names.permits(TV, 's0.example'))
        self.assertTrue(names.permits(TV, 's1.example'))
        self.router.assert_not_called()

    async def test_read_frame_rejects_short_and_oversized_messages(self):
        for size in (11, 513):
            reader = asyncio.StreamReader()
            reader.feed_data(size.to_bytes(2, 'big') + b'x' * size)
            reader.feed_eof()
            with self.assertRaises(ValueError):
                await dns.read_frame(reader, 512)


class Hello(unittest.IsolatedAsyncioTestCase):
    async def read(self, raw):
        reader = asyncio.StreamReader()
        reader.feed_data(raw)
        reader.feed_eof()
        return await dns.hello(reader)

    async def test_fragmented_hello_forwarded_byte_for_byte(self):
        raw = tls_hello.fragment(flight(), (3, 37, 65))
        self.assertEqual(await self.read(raw + b'after'), (SITE, raw))

    async def test_mixed_case_sni_lowercased_without_modifying_bytes(self):
        raw = flight('Video.EXAMPLE')
        self.assertEqual(await self.read(raw), (SITE, raw))

    async def test_missing_ambiguous_encrypted_and_oversized_hellos(self):
        raw = flight()
        for bad in (flight('127.0.0.1'), flight('router.local'), b'GET /', b'\x16\x03\x01\xff\xff',
                    raw[:-1], raw.replace(b'video.example', b'video\x00example'),
                    tls_hello.fragment(raw, tuple(range(1, 20)))):
            with self.assertRaises((ValueError, EOFError)):
                await self.read(bad)
        raw = tls_hello.parse(raw).message
        fields = tls_hello._Reader(raw, 38, len(raw))
        for size in (1, 2, 1):
            fields.block(size)
        old = raw[fields.pos + 2:]
        for extension in (b'\xfe\x0d\0\0', b'\0\0' + dns.frame(dns.frame(b'\0' + dns.frame(SITE.encode())))):
            body = raw[4:fields.pos] + dns.frame(old + extension)
            hello = b'\1' + len(body).to_bytes(3, 'big') + body
            with self.assertRaises(ValueError):
                await self.read(b'\x16\x03\x01' + dns.frame(hello))
