"""Security regression tests for local GUI, legacy, and v1 HTTP servers."""
from __future__ import annotations

import http.client
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from proxy_workbench.base.local_network import BoundedLocalHTTPServer
from proxy_workbench.web import app as gui_app
from proxy_workbench.web.api import server as api_server
from proxy_workbench.web.api import v1 as apiv1


def _raw_http(port: int, payload: bytes) -> tuple[int, dict[str, str], bytes]:
    with socket.create_connection(('127.0.0.1', port), timeout=5) as sock:
        sock.sendall(payload)
        chunks = []
        while part := sock.recv(4096):
            chunks.append(part)
    head, _, body = b''.join(chunks).partition(b'\r\n\r\n')
    lines = head.decode('latin-1').split('\r\n')
    status = int(lines[0].split()[1]) if lines and len(lines[0].split()) > 1 else 0
    headers = {}
    for line in lines[1:]:
        key, _, val = line.partition(':')
        headers[key.lower()] = val.strip()
    return status, headers, body


class SecurityDeskHttpServersTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.data = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def _start(self, server):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join(timeout=2)))
        return server.server_port

    def test_legacy_api_origin_duplicate_host_ipv6_loopback_and_corp(self):
        server = api_server.make_api_server(self.data, '127.0.0.1', 0)
        port = self._start(server)

        status, headers, _ = _raw_http(
            port,
            f'GET /status HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: https://evil.example\r\nConnection: close\r\n\r\n'.encode(),
        )
        self.assertEqual(status, 403)

        status, _, _ = _raw_http(
            port,
            b'GET /status HTTP/1.1\r\nHost: 127.0.0.1\r\nHost: evil.example\r\nConnection: close\r\n\r\n',
        )
        self.assertEqual(status, 403)

        status, headers, _ = _raw_http(
            port,
            b'GET /status HTTP/1.1\r\nHost: [::1]\r\nConnection: close\r\n\r\n',
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get('cross-origin-resource-policy'), 'same-origin')

    def test_control_api_rejects_duplicate_headers_transfer_encoding_and_bad_length(self):
        legacy_server = api_server.make_api_server(self.data, '127.0.0.1', 0)
        legacy_port = self._start(legacy_server)
        v1_server = apiv1.ApiV1(
            legacy_server.workbench_service,
            api_server.LegacyKeyStore(None, None),
            apiv1.ApiConfig(host='127.0.0.1', port=0, allowed_hosts=('127.0.0.1', 'localhost', '::1')),
        ).make_server()
        v1_port = self._start(v1_server)

        for port in (v1_port, legacy_port):
            for label, req in (
                ('dup_origin', f'GET /v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nOrigin: https://evil.example\r\nOrigin: \r\nConnection: close\r\n\r\n'),
                ('dup_host', f'GET /v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nHost: evil.example\r\nConnection: close\r\n\r\n'),
                ('transfer_encoding', f'POST /v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n0\r\n\r\n'),
                ('neg_length', f'POST /v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Length: -5\r\nConnection: close\r\n\r\n'),
                ('bad_length', f'POST /v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Length: abc\r\nConnection: close\r\n\r\n'),
            ):
                with self.subTest(port=port, case=label):
                    status, _, _ = _raw_http(port, req.encode())
                    self.assertEqual(status, 400)

            status, headers, _ = _raw_http(
                port,
                f'GET /v1/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n'.encode(),
            )
            self.assertEqual(headers.get('cross-origin-resource-policy'), 'same-origin')

    def test_servers_have_timeouts_and_bounded_connections(self):
        gui_srv = gui_app.make_server(self.data, port=0)
        self.addCleanup(lambda: (gui_srv.server_close(), gui_srv.app.close()))
        self.assertIsInstance(gui_srv, BoundedLocalHTTPServer)
        self.assertIsNotNone(gui_srv.RequestHandlerClass.timeout)
        self.assertGreater(gui_srv.RequestHandlerClass.timeout, 0)
        self.assertLessEqual(gui_srv.RequestHandlerClass.timeout, 30)

        legacy_srv = api_server.make_api_server(self.data, '127.0.0.1', 0)
        self.addCleanup(legacy_srv.server_close)
        self.assertIsInstance(legacy_srv, BoundedLocalHTTPServer)
        self.assertIsNotNone(legacy_srv.RequestHandlerClass.timeout)
        self.assertGreater(legacy_srv.RequestHandlerClass.timeout, 0)
        self.assertLessEqual(legacy_srv.RequestHandlerClass.timeout, 30)

        v1_srv = apiv1.ApiV1(
            legacy_srv.workbench_service,
            api_server.LegacyKeyStore(None, None),
            apiv1.ApiConfig(host='127.0.0.1', port=0),
        ).make_server()
        self.addCleanup(v1_srv.server_close)
        self.assertIsInstance(v1_srv, BoundedLocalHTTPServer)
        self.assertIsNotNone(v1_srv.RequestHandlerClass.timeout)
        self.assertGreater(v1_srv.RequestHandlerClass.timeout, 0)
        self.assertLessEqual(v1_srv.RequestHandlerClass.timeout, 30)

        # Verify bounded semaphore drops an excess idle connection immediately when saturated.
        class _TinyControl(apiv1.ControlHTTPServer):
            max_connections = 2

        tiny = _TinyControl(('127.0.0.1', 0), v1_srv.RequestHandlerClass)
        port = self._start(tiny)
        held = [socket.create_connection(('127.0.0.1', port), timeout=2) for _ in range(2)]
        self.addCleanup(lambda: [s.close() for s in held])
        time.sleep(0.05)
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
        with self.assertRaises((http.client.HTTPException, OSError)):
            conn.request('GET', '/v1/health')
            conn.getresponse()
        conn.close()


if __name__ == '__main__':
    unittest.main()
