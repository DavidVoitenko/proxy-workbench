"""Loopback-only check of the HTTPS origin restriction used by regional QA."""
from contextlib import closing
import socket
import threading
import time
import unittest

from proxy_workbench.base.browser_origin import confirmed_origin
from tests.support.offline_guard import offline_network


class OriginRestriction(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.server = self.enterContext(closing(socket.socket()))
        self.server.bind(('127.0.0.1', 0))
        self.server.listen()
        self.server.settimeout(2)
        self.port = self.server.getsockname()[1]

    def connect(self, port):
        return socket.create_connection(('127.0.0.1', port), timeout=2)

    def test_browser_background_request_is_refused_before_group_connect(self):
        with confirmed_origin(self.port, 'owner.invalid', 443, time.monotonic()+10) as local:
            for head in (b'GET http://other.invalid/check HTTP/1.1',
                         b'CONNECT other.invalid:443 HTTP/1.1', b'CONNECT owner.invalid:444 HTTP/1.1',
                         b'CONNECT owner.invalid@other.invalid:443 HTTP/1.1'):
                with self.connect(local) as client:
                    client.sendall(head + b'\r\nHost: owner.invalid\r\n\r\n')
                    self.assertIn(b'403 Forbidden', client.recv(1024))
            self.server.settimeout(.1)
            with self.assertRaises(socket.timeout):
                self.server.accept()
        with self.assertRaises(OSError):
            self.connect(local)

    def test_bound_authority_only_and_cleanup_with_active_client(self):
        with confirmed_origin(self.port, 'owner.invalid', 8443, time.monotonic()+10) as local:
            client = self.enterContext(closing(self.connect(local)))
            client.sendall(b'CONNECT owner.invalid:8443 HTTP/1.1\r\nX-Untrusted: PRIVATE\r\n\r\n')
            remote = self.enterContext(closing(self.server.accept()[0]))
            remote.settimeout(2)
            self.assertEqual(remote.recv(1024), b'CONNECT owner.invalid:8443 HTTP/1.1\r\nHost: owner.invalid:8443\r\n\r\n')
            remote.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
            self.assertIn(b' 200 ', client.recv(1024))
            client.sendall(b'marker')
            self.assertEqual(remote.recv(6), b'marker')
            remote.sendall(b'response')
            self.assertEqual(client.recv(8), b'response')
        self.assertEqual(client.recv(1), b'')
        self.assertEqual(remote.recv(1), b'')
        self.assertNotIn('pwb-page-origin', [t.name for t in threading.enumerate()])

    def test_no_client_bytes_after_a_tunnel_refusal(self):
        with confirmed_origin(self.port, 'owner.invalid', 443, time.monotonic()+10) as local:
            with self.connect(local) as client:
                client.sendall(b'CONNECT owner.invalid:443 HTTP/1.1\r\n\r\nPRIVATE')
                with self.server.accept()[0] as remote:
                    remote.settimeout(2)
                    self.assertNotIn(b'PRIVATE', remote.recv(1024))
                    remote.sendall(b'HTTP/1.1 407 Proxy Authentication Required\r\n\r\n')
                    self.assertIn(b' 403 ', client.recv(1024))
                    self.assertEqual(remote.recv(1), b'')
