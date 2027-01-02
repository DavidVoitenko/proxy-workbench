"""Security regression tests for bounded decompression and GeoIP redirects."""
from __future__ import annotations

import asyncio
import contextlib
import gzip
import tempfile
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

import httpx

from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.sources import http as source_http


class _GzipBombResponse:
    """Fake httpx response exposing both raw gzip bytes and unbounded aiter_bytes()."""

    def __init__(self, compressed: bytes, *, chunk_size: int = 65536):
        self._compressed = compressed
        self._chunk_size = chunk_size
        self.headers = {
            'content-encoding': 'gzip',
            'content-length': str(len(compressed)),
        }
        self.raw_chunks_yielded = 0

    async def aiter_raw(self):
        for offset in range(0, len(self._compressed), self._chunk_size):
            self.raw_chunks_yielded += 1
            yield self._compressed[offset:offset + self._chunk_size]

    async def aiter_bytes(self):
        # Mirrors httpx.GZipDecoder calling zlib.decompress without max_length.
        import zlib
        dec = zlib.decompressobj(zlib.MAX_WBITS | 16)
        for offset in range(0, len(self._compressed), self._chunk_size):
            out = dec.decompress(self._compressed[offset:offset + self._chunk_size])
            if out:
                yield out
        tail = dec.flush()
        if tail:
            yield tail


class SecurityDeskHttpTests(unittest.IsolatedAsyncioTestCase):
    def _bomb(self, size: int = 10 * 1024 * 1024) -> bytes:
        return gzip.compress(b'A' * size, compresslevel=9)

    async def test_read_bounded_body_refuses_gzip_bomb_without_full_inflate(self):
        bomb = self._bomb()
        self.assertLess(len(bomb), 32 * 1024)
        response = _GzipBombResponse(bomb)
        tracemalloc.start()
        try:
            with self.assertRaises(source_http.SourceFetchError) as ctx:
                await source_http._read_bounded_body(response, {'used': 0}, 1024, keep_prefix=False)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(ctx.exception.code, 'SOURCE_TOO_LARGE')
        self.assertLess(peak, 256 * 1024)

    async def test_read_bounded_lines_refuses_and_truncates_gzip_bomb_bounded(self):
        bomb = self._bomb()
        response = _GzipBombResponse(bomb)
        lines = []
        tracemalloc.start()
        try:
            with self.assertRaises(source_http.SourceFetchError) as ctx:
                await source_http._read_bounded_lines(
                    response, {'used': 0}, 1024, 2048, lines.append, keep_prefix=False,
                )
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertEqual(ctx.exception.code, 'SOURCE_TOO_LARGE')
        self.assertLess(peak, 256 * 1024)

        response2 = _GzipBombResponse(bomb)
        budget = {'used': 0}
        kept = []
        tracemalloc.start()
        try:
            await source_http._read_bounded_lines(
                response2, budget, 1024, 2048, kept.append, keep_prefix=True,
            )
            _, peak2 = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertTrue(budget.get('truncated'))
        self.assertEqual(budget['used'], 1024)
        self.assertLess(peak2, 256 * 1024)

    async def test_download_geoip_blocks_unsafe_redirect_and_https_downgrade(self):
        async def handler(reader, writer):
            try:
                await reader.readuntil(b'\r\n\r\n')
                writer.write(
                    b'HTTP/1.1 302 Found\r\n'
                    b'Location: http://127.0.0.1:9/evil.csv.gz\r\n'
                    b'Content-Length: 0\r\n'
                    b'Connection: close\r\n\r\n'
                )
                await writer.drain()
            finally:
                writer.close()
                with contextlib.suppress(OSError):
                    await writer.wait_closed()

        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        port = server.sockets[0].getsockname()[1]

        # Even if initial request is HTTPS (simulated via mock transport), redirecting to HTTP must fail.
        class _RedirectTransport(httpx.AsyncBaseTransport):
            async def handle_async_request(self, request):
                return httpx.Response(
                    302,
                    headers={'Location': 'http://127.0.0.1:9/evil.csv.gz'},
                    request=request,
                )

        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'geoip' / geoip.DB_NAME
            real_client = httpx.AsyncClient

            def _make_client(*args, **kwargs):
                kwargs['transport'] = _RedirectTransport()
                return real_client(*args, **kwargs)

            with mock.patch.object(p.httpx, 'AsyncClient', side_effect=_make_client):
                with self.assertRaises(ValueError) as ctx:
                    await p.download_geoip(target, timeout=5, url='https://download.example/{month}.csv.gz')
            self.assertEqual(str(ctx.exception), 'GEOIP_UNSAFE_REDIRECT')

        # Redirect from a public HTTPS URL to a private/loopback HTTPS URL must also fail.
        class _PrivateHttpsRedirect(httpx.AsyncBaseTransport):
            async def handle_async_request(self, request):
                return httpx.Response(
                    302,
                    headers={'Location': f'https://127.0.0.1:{port}/evil.csv.gz'},
                    request=request,
                )

        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / 'geoip' / geoip.DB_NAME
            real_client = httpx.AsyncClient

            def _make_client(*args, **kwargs):
                kwargs['transport'] = _PrivateHttpsRedirect()
                return real_client(*args, **kwargs)

            async with server:
                with mock.patch.object(p.httpx, 'AsyncClient', side_effect=_make_client):
                    with self.assertRaises(ValueError) as ctx:
                        await p.download_geoip(target, timeout=5, url='https://download.example/{month}.csv.gz')
            self.assertEqual(str(ctx.exception), 'GEOIP_UNSAFE_REDIRECT')

    async def test_download_geoip_refuses_gzip_bomb_without_full_inflate(self):
        bomb = self._bomb(10 * 1024 * 1024)

        async def handler(reader, writer):
            try:
                await reader.readuntil(b'\r\n\r\n')
                writer.write(
                    b'HTTP/1.1 200 OK\r\n'
                    b'Content-Encoding: gzip\r\n'
                    b'Content-Length: %d\r\n'
                    b'Connection: close\r\n\r\n' % len(bomb)
                    + bomb
                )
                await writer.drain()
            finally:
                writer.close()
                with contextlib.suppress(OSError):
                    await writer.wait_closed()

        server = await asyncio.start_server(handler, '127.0.0.1', 0)
        url = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/{{month}}.csv.gz'
        # Warm up httpx/TLS lazy imports so tracemalloc measures the download itself.
        async with httpx.AsyncClient(trust_env=False, verify=p.TLS):
            pass
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(geoip, 'MAX_DOWNLOAD_BYTES', 4096):
            target = Path(temp) / 'geoip' / geoip.DB_NAME
            async with server:
                tracemalloc.start()
                try:
                    with self.assertRaises(ValueError) as ctx:
                        await p.download_geoip(target, timeout=5, url=url)
                    _, peak = tracemalloc.get_traced_memory()
                finally:
                    tracemalloc.stop()
        self.assertEqual(str(ctx.exception), 'GEOIP_TOO_LARGE')
        self.assertLess(peak, 2 * 1024 * 1024)

    async def test_a_packed_list_that_was_cut_is_refused(self):
        response = _GzipBombResponse(gzip.compress(b'198.51.100.1:8080\n')[:-10], chunk_size=64)
        with self.assertRaises(source_http.SourceFetchError) as caught:
            await source_http._read_bounded_body(response, {'used': 0}, 4096)
        self.assertEqual(caught.exception.code, 'SOURCE_BAD_ENCODING')

    async def test_read_bounded_body_reads_all_members_of_multi_member_gzip(self):
        multi = gzip.compress(b'198.51.100.1:8080\n') + gzip.compress(b'198.51.100.2:8080\n')
        for chunk_size in (64, 7, 1):
            with self.subTest(chunk_size=chunk_size):
                response = _GzipBombResponse(multi, chunk_size=chunk_size)
                body = await source_http._read_bounded_body(response, {'used': 0}, 4096, keep_prefix=False)
                self.assertEqual(body, b'198.51.100.1:8080\n198.51.100.2:8080\n')

        cut_second = gzip.compress(b'198.51.100.1:8080\n') + gzip.compress(b'198.51.100.2:8080\n')[:-8]
        with self.assertRaises(source_http.SourceFetchError) as caught:
            await source_http._read_bounded_body(_GzipBombResponse(cut_second, chunk_size=7), {'used': 0}, 4096)
        self.assertEqual(caught.exception.code, 'SOURCE_BAD_ENCODING')


if __name__ == '__main__':
    unittest.main()
