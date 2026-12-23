"""Parse mirror responses through the standard HTTP client on a local socket pair."""
from http.client import HTTPResponse
import socket
import time
import unittest

from proxy_workbench.delivery.catalog import releases as asset_catalog
from proxy_workbench.vpn.exits import VpnError


class AssetFraming(unittest.TestCase):
    def read(self, headers, body=b'abc', limit=3):
        sender, receiver = socket.socketpair()
        with sender, receiver:
            receiver.settimeout(2)
            sender.sendall(b'HTTP/1.1 200 OK\r\n' + headers + b'\r\n\r\n' + body)
            sender.shutdown(socket.SHUT_WR)
            with HTTPResponse(receiver) as response:
                response.begin()
                return asset_catalog._read_asset(response, limit, time.monotonic() + 10)

    def test_exact_or_chunked(self):
        self.assertEqual(self.read(b'Content-Length: 3'), b'abc')
        self.assertEqual(self.read(b'Transfer-Encoding: Chunked', b'3\r\nabc\r\n0\r\n\r\n'), b'abc')

    def test_reject_ambiguous_or_unsupported_transfer_even_for_matching_bytes(self):
        for headers, body in (
            (b'Transfer-Encoding: chunked\r\nContent-Length: 3', b'3\r\nabc\r\n0\r\n\r\n'),
            (b'Transfer-Encoding: gzip', b'abc'),
            (b'Transfer-Encoding: gzip\r\nTransfer-Encoding: chunked', b'abc'),
            (b'Content-Length: 3\r\nContent-Length: 3', b'abc'),
            (b'Transfer-Encoding: chunked', b'4\r\nabcd\r\n0\r\n\r\n'),
        ):
            with self.subTest(headers=headers), self.assertRaises(VpnError) as failure:
                self.read(headers, body)
            self.assertEqual(failure.exception.code, 'asset_mismatch')
