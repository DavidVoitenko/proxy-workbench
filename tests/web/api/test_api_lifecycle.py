"""Server-owned database handles are closed before data can be removed."""
from contextlib import ExitStack
from pathlib import Path
import sqlite3
import socket
import tempfile
import threading
import unittest
from unittest import mock

from proxy_workbench.web.api import server as api
from proxy_workbench.web import app as gui


class ApiLifecycleTests(unittest.TestCase):
    def test_loopback_listener_can_queue_a_full_concurrent_batch(self):
        # Connect while the accept loop is busy. All clients should reach
        # the HTTP layer, where normal request quotas can be applied.
        with tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
            server = stack.enter_context(api.make_api_server(Path(folder), port=0))
            for _ in range(16):
                stack.enter_context(socket.create_connection(server.server_address, timeout=2))
            server.socket.settimeout(2)
            for _ in range(16):
                client, _ = server.get_request()
                client.close()

    def test_loopback_servers_start_without_reverse_dns(self):
        for factory in (gui.make_server, api.make_api_server, api.make_control_api):
            with self.subTest(factory=factory.__name__), tempfile.TemporaryDirectory() as folder:
                with mock.patch.object(socket, 'getfqdn', side_effect=AssertionError('unexpected DNS')):
                    server = factory(Path(folder), port=0)
                try:
                    self.assertEqual(server.server_address, ('127.0.0.1', server.server_port))
                    self.assertGreater(server.server_port, 0)
                    self.assertEqual(server.server_name, '127.0.0.1')
                finally:
                    if hasattr(server, 'app'):
                        server.app.close()
                    server.server_close()

    def test_legacy_refusal_drains_a_fragmented_body_before_closing(self):
        with tempfile.TemporaryDirectory() as folder:
            server = api.make_api_server(Path(folder), port=0)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with socket.create_connection(server.server_address, timeout=5) as client:
                    body = b'{"set":"quick"}'
                    client.sendall(b'POST /sources/set HTTP/1.1\r\nHost: 127.0.0.1\r\n'
                                   b'Content-Length: %d\r\n\r\n' % len(body) + body[:1])
                    client.settimeout(.1)
                    with self.assertRaises(socket.timeout):
                        client.recv(1)
                    client.sendall(body[1:])
                    client.settimeout(5)
                    response = b''
                    while chunk := client.recv(4096):
                        response += chunk
                    self.assertIn(b' 405 ', response.split(b'\r\n', 1)[0])
                    self.assertIn(b'read-only endpoint', response)
            finally:
                server.shutdown()
                server.server_close()
                thread.join(5)

    def test_both_servers_close_their_key_database_exactly_once(self):
        for factory in (api.make_api_server, api.make_control_api):
            with self.subTest(factory=factory.__name__), tempfile.TemporaryDirectory() as folder:
                home = Path(folder)
                manager = api.key_manager(home)
                self.assertIsNotNone(manager)
                with mock.patch.object(api, 'key_manager', return_value=manager):
                    server = factory(home, port=0)
                self.assertEqual(manager.conn.execute('SELECT 1').fetchone()[0], 1)
                server.server_close()
                server.server_close()
                with self.assertRaises(sqlite3.ProgrammingError):
                    manager.conn.execute('SELECT 1')
                (home / 'proxies.sqlite3').unlink()

    def test_bind_failure_does_not_leave_the_key_database_open(self):
        for factory in (api.make_api_server, api.make_control_api):
            with self.subTest(factory=factory.__name__), tempfile.TemporaryDirectory() as folder:
                home = Path(folder)
                manager = api.key_manager(home)
                with mock.patch.object(api, 'key_manager', return_value=manager), \
                        mock.patch.object(api.LocalHTTPServer, 'server_bind', side_effect=OSError('busy')):
                    with self.assertRaises(OSError):
                        factory(home, port=0)
                with self.assertRaises(sqlite3.ProgrammingError):
                    manager.conn.execute('SELECT 1')
