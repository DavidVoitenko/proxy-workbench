"""Private reference checks through request_once and a synthetic HTTPX stream."""
import gzip
import hashlib
import unittest
import zlib

import httpx

from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.sites.test_integrity_append import Stream


BODY = b'static fixture\n' * 8
CHANGED = BODY.replace(b'static', b'STATIC')
REFERENCE = {'bytes': len(BODY), 'sha256': hashlib.sha256(BODY).hexdigest()}


class ReferenceDeflateTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    async def check(self, data, expected, *, coding='deflate', headers=None, cap=1024, tail=()):
        fields = [('Content-Encoding', coding)]
        fields.extend([('Content-Length', str(len(data)))] if headers is None else headers)
        reply = httpx.Response(200, headers=fields, stream=Stream(data[:1], data[1:-1], data[-1:], *tail))
        calls = []

        def respond(request):
            calls.append(request.method)
            return reply

        def client(*args):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

        target = dict(method='GET', url='https://fixture.invalid/data', statuses=[200],
                      headers={}, contains=None, sha256=None)
        result = await proxytool.request_once(
            None, target, dict(timeout=2, max_bytes=cap), proxytool.Rate(0),
            client_factory=client, content_reference=REFERENCE,
        )
        self.assertEqual(calls, ['GET'])
        self.assertTrue(reply.is_closed)
        self.assertEqual(result['reference_status'], expected, result)
        self.assertNotIn(REFERENCE['sha256'], str(result))
        self.assertNotIn('static fixture', str(result).lower())
        return result

    async def test_complete_stream_compares_decoded_bytes(self):
        for body, verdict in ((BODY, 'matched'), (CHANGED, 'changed'), (BODY[:-1], 'changed')):
            with self.subTest(state=verdict, size=len(body)):
                result = await self.check(zlib.compress(body), verdict, coding=' DeFLaTe\t')
                self.assertTrue(result['ok'])
                self.assertEqual(result['bytes'], len(body))
        await self.check(zlib.compress(BODY), 'matched', headers=[('Transfer-Encoding', 'chunked')])

    async def test_incomplete_corrupt_raw_or_concatenated_streams_are_inconclusive(self):
        wire = zlib.compress(CHANGED)
        for data in (wire[:-1], wire[:-4], wire[2:-4], gzip.compress(CHANGED),
                     wire[:-1] + bytes([wire[-1] ^ 1]), wire + zlib.compress(BODY), wire + b'junk'):
            with self.subTest(length=len(data)):
                await self.check(data, 'unverified')
        for extra in (zlib.compress(BODY), b'junk', httpx.ReadError('cut')):
            await self.check(wire, 'unverified', headers=[('Transfer-Encoding', 'chunked')], tail=(extra,))

    async def test_ambiguous_headers_or_uncorroborated_length_omit_comparison(self):
        wire = zlib.compress(CHANGED)
        length = ('Content-Length', str(len(wire)))
        for headers in ([], [length, length], [('Content-Length', str(len(CHANGED)))],
                        [length, ('Transfer-Encoding', 'chunked')], [length, ('Content-Range', 'bytes 1-3/7')],
                        [length, ('Content-Encoding', 'identity')]):
            with self.subTest(headers=headers):
                await self.check(wire, 'unverified', headers=headers)
        await self.check(wire, 'unverified', coding='deflate, identity')

    async def test_wire_and_decoded_caps_are_independent(self):
        for coding, encode in (('deflate', zlib.compress), ('gzip', gzip.compress)):
            result = await self.check(encode(BODY) + b'!', 'unverified', coding=coding, cap=256,
                                      headers=[('Transfer-Encoding', 'chunked')], tail=(b'!' * 256,))
            self.assertEqual(result['error'], 'BODY_TOO_LARGE')
        for body in (b'a' * 128, b'a' * 65536, bytes(range(125))):
            with self.subTest(length=len(body)):
                result = await self.check(zlib.compress(body), 'unverified', cap=128)
                self.assertEqual(result['error'], 'BODY_TOO_LARGE')
                self.assertLessEqual(result['bytes'], 128)

    async def test_gzip_and_identity_still_require_a_complete_body(self):
        for coding, encode in (('identity', bytes), ('gzip', gzip.compress)):
            with self.subTest(coding=coding):
                await self.check(encode(BODY), 'matched', coding=coding)
                await self.check(encode(CHANGED), 'changed', coding=coding)
                await self.check(encode(CHANGED), 'unverified', coding=coding, headers=[])
        wire = gzip.compress(CHANGED)
        await self.check(wire + gzip.compress(BODY), 'unverified', coding='gzip')
        await self.check(wire[:-1], 'unverified', coding='gzip')
