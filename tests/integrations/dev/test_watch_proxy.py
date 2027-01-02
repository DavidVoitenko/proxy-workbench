"""Metadata-only loopback watch proxy tests (no TLS decryption, no content saved)."""
from contextlib import redirect_stderr, redirect_stdout
import io
import os
from pathlib import Path
import select
import socket
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base import i18n
from proxy_workbench.base.local_network import LocalHTTPServer
from proxy_workbench.integrations.dev import tools, watch_proxy
from tests.gateway.test_launch_local import Fixture


class _DummyUpstream:
    """Minimal loopback HTTP/CONNECT proxy that echoes a marker response."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(16)
        self.port = self.sock.getsockname()[1]
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        self.sock.settimeout(0.1)
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn):
        with conn:
            try:
                data = conn.recv(4096)
                if not data:
                    return
                if data.startswith(b'CONNECT '):
                    conn.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                    while True:
                        r, _, _ = select.select((conn,), (), (), 2.0)
                        if not r:
                            break
                        chunk = conn.recv(4096)
                        if not chunk:
                            break
                        conn.sendall(b'ECHO:' + chunk)
                else:
                    body = b'plain-ok'
                    conn.sendall(
                        f'HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n'.encode() + body
                    )
            except OSError:
                pass

    def close(self):
        self._stop.set()
        self.sock.close()
        self.thread.join(timeout=2)


class WatchProxyTests(unittest.TestCase):
    def setUp(self):
        self._old_lang = i18n.LANG
        i18n.LANG = 'en'
        self.addCleanup(setattr, i18n, 'LANG', self._old_lang)
        self.upstream = _DummyUpstream()
        self.addCleanup(self.upstream.close)

    def test_connect_and_plain_http_record_only_host_sizes_and_time(self):
        with watch_proxy.WatchProxy(self.upstream.port) as watcher:
            with socket.create_connection(('127.0.0.1', watcher.port), timeout=3) as sock:
                sock.sendall(
                    b'CONNECT ai.example.test:443 HTTP/1.1\r\n'
                    b'Host: ai.example.test:443\r\n'
                    b'Proxy-Authorization: Basic secret-auth-value\r\n\r\n'
                )
                reply = sock.recv(4096)
                self.assertIn(b'200 Connection Established', reply)
                sock.sendall(b'super-secret-source-code-payload')
                echoed = sock.recv(4096)
                self.assertEqual(echoed, b'ECHO:super-secret-source-code-payload')

            with socket.create_connection(('127.0.0.1', watcher.port), timeout=3) as sock:
                sock.sendall(
                    b'GET http://docs.example.test/private/path?token=leaked-token HTTP/1.1\r\n'
                    b'Host: docs.example.test\r\n'
                    b'Authorization: Bearer leaked-bearer\r\n\r\n'
                )
                resp = sock.recv(4096)
                self.assertIn(b'plain-ok', resp)

            summary = watcher.format_summary()
            rows = {item.host: item for item in watcher.snapshot()}

        self.assertIn('ai.example.test', rows)
        self.assertIn('docs.example.test', rows)
        self.assertGreater(rows['ai.example.test'].bytes_sent, 0)
        self.assertGreater(rows['ai.example.test'].bytes_received, 0)
        self.assertRegex(rows['ai.example.test'].first_seen, r'^\d\d:\d\d:\d\d$')
        for forbidden in ('secret-auth-value', 'super-secret-source-code-payload',
                          '/private/path', 'leaked-token', 'leaked-bearer'):
            self.assertNotIn(forbidden, summary)

        # Port is closed cleanly after exit.
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', watcher.port), timeout=0.5)

    def test_max_hosts_cap_groups_overflow_into_other(self):
        with watch_proxy.WatchProxy(self.upstream.port, max_hosts=2) as watcher:
            for host in ('one.test', 'two.test', 'three.test'):
                with socket.create_connection(('127.0.0.1', watcher.port), timeout=3) as sock:
                    sock.sendall(f'GET http://{host}/ HTTP/1.1\r\nHost: {host}\r\n\r\n'.encode())
                    sock.recv(4096)
            hosts = {item.host for item in watcher.snapshot()}
        self.assertEqual(hosts, {'one.test', 'two.test', watch_proxy.OTHER_HOST})

    def test_oversized_header_is_dropped_without_recording(self):
        with watch_proxy.WatchProxy(self.upstream.port) as watcher:
            with socket.create_connection(('127.0.0.1', watcher.port), timeout=3) as sock:
                sock.sendall(b'GET http://big.test/ HTTP/1.1\r\nX-Pad: ' + b'A' * (watch_proxy.MAX_HEAD_BYTES + 1))
                self.assertTrue(sock.recv(4096).startswith(b'HTTP/1.1 431 '))
            self.assertEqual(watcher.snapshot(), [])

    def test_a_silent_answer_may_take_many_minutes(self):
        waits, wait = [], select.select

        def note(readable, writable, failed, seconds):
            waits.append(seconds)
            return wait(readable, writable, failed, .2)
        with patch.object(watch_proxy.select, 'select', note), watch_proxy.WatchProxy(self.upstream.port) as watcher, \
                socket.create_connection(('127.0.0.1', watcher.port), timeout=3) as sock:
            sock.sendall(b'CONNECT ai.example.test:443 HTTP/1.1\r\n\r\n')
            sock.recv(4096)
        self.assertGreaterEqual(max(waits), 600)

    def test_client_half_close_still_receives_upstream_response(self):
        ready = threading.Event()
        release = threading.Event()
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(('127.0.0.1', 0))
        srv.listen(4)
        port = srv.getsockname()[1]

        def serve_delayed():
            try:
                conn, _ = srv.accept()
                with conn:
                    conn.recv(4096)
                    ready.set()
                    release.wait(2.0)
                    conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 12\r\nConnection: close\r\n\r\nhalfclose-ok')
            except OSError:
                pass
            finally:
                srv.close()

        worker = threading.Thread(target=serve_delayed, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(release.set)

        with watch_proxy.WatchProxy(port) as watcher:
            with socket.create_connection(('127.0.0.1', watcher.port), timeout=3) as sock:
                sock.sendall(b'GET http://half.test/ HTTP/1.1\r\nHost: half.test\r\n\r\n')
                self.assertTrue(ready.wait(2.0))
                sock.shutdown(socket.SHUT_WR)
                release.set()
                chunks = []
                while True:
                    data = sock.recv(4096)
                    if not data:
                        break
                    chunks.append(data)
        self.assertIn(b'halfclose-ok', b''.join(chunks))

    def test_valid_head_under_limit_with_body_in_same_chunk_is_forwarded(self):
        head = b'POST http://body.test/ HTTP/1.1\r\nHost: body.test\r\nX-Pad: ' + b'A' * (watch_proxy.MAX_HEAD_BYTES - 100) + b'\r\n\r\n'
        self.assertLessEqual(len(head), watch_proxy.MAX_HEAD_BYTES)
        body = b'B' * 2048
        chunks = [head[:100], head[100:4196], head[4196:8292], head[8292:12388], head[12388:] + body[:150]]
        self.assertGreater(sum(len(c) for c in chunks), watch_proxy.MAX_HEAD_BYTES)

        class _FakeClient:
            def __init__(self, items):
                self._items = list(items)
            def settimeout(self, timeout):
                pass
            def recv(self, size):
                return self._items.pop(0) if self._items else b''

        watcher = watch_proxy.WatchProxy(self.upstream.port)
        initial = watcher._read_head(_FakeClient(chunks))
        self.assertEqual(initial, b''.join(chunks))

    def test_slow_header_has_a_total_deadline(self):
        watcher = watch_proxy.WatchProxy(self.upstream.port)
        now = [0]

        class SlowClient:
            def settimeout(self, seconds):
                pass

            def recv(self, size):
                now[0] += watch_proxy.HEADER_TIMEOUT / 2
                return b'x' if now[0] <= watch_proxy.HEADER_TIMEOUT * 2 else b''

        with patch.object(watch_proxy.time, 'monotonic', side_effect=lambda: now[0]):
            with self.assertRaises(TimeoutError):
                watcher._read_head(SlowClient())
        self.assertLessEqual(now[0], watch_proxy.HEADER_TIMEOUT)

    def test_accept_thread_start_failure_releases_the_listener(self):
        watcher = watch_proxy.WatchProxy(self.upstream.port)
        with patch.object(watch_proxy.threading.Thread, 'start', side_effect=RuntimeError('no threads')):
            with self.assertRaises(RuntimeError):
                watcher.start()
        try:
            self.assertIsNone(watcher._server)
            self.assertIsNone(watcher._accept_thread)
        finally:
            if watcher._server is not None:
                watcher._server.close()

    def test_worker_start_failure_releases_connection_slot(self):
        with watch_proxy.WatchProxy(self.upstream.port, max_connections=1) as watcher:
            with patch.object(watch_proxy.threading.Thread, 'start', side_effect=RuntimeError('no threads')):
                with socket.create_connection(('127.0.0.1', watcher.port), timeout=2) as sock:
                    self.assertEqual(sock.recv(1024), b'')
            # Slot must be free so a real request succeeds afterwards.
            with socket.create_connection(('127.0.0.1', watcher.port), timeout=2) as sock:
                sock.sendall(b'GET http://after.test/ HTTP/1.1\r\nHost: after.test\r\n\r\n')
                self.assertIn(b'plain-ok', sock.recv(4096))

    def test_cli_run_watch_is_off_by_default_and_prints_summary_when_enabled(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        status_server = LocalHTTPServer(('127.0.0.1', 0), Fixture)
        status_server.calls = []
        status_server.status = 200, b'{"available":1}'
        worker = threading.Thread(target=status_server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(status_server.server_close)
        self.addCleanup(worker.join)
        self.addCleanup(status_server.shutdown)
        env = dict(os.environ, HOME=str(home), PROXY_WORKBENCH_DATA=str(home / 'data'),
                   PROXY_WORKBENCH_GATEWAY_PORT=str(status_server.server_port))
        with patch.dict(os.environ, env, clear=True), patch.object(tools, '_session', return_value={}):
            # Default: --watch is off, WatchProxy is never constructed.
            with patch.object(watch_proxy, 'WatchProxy', side_effect=AssertionError):
                out = io.StringIO()
                err = io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = entry.main(['tools', 'run', '--', sys.executable, '-c', 'print("ok")'])
                self.assertEqual(code, 0, err.getvalue())
                self.assertNotIn('Host summary', err.getvalue())

            # Enabled: real child process talks through watch proxy, summary goes to stderr only.
            marker = home / 'child-marker.txt'
            child_code = (
                'import os, pathlib, socket; '
                'p = int(os.environ["HTTP_PROXY"].rsplit(":", 1)[1]); '
                's = socket.create_connection(("127.0.0.1", p), timeout=3); '
                's.sendall(b"GET http://child.example.test/secret HTTP/1.1\\r\\nHost: child.example.test\\r\\n\\r\\n"); '
                f's.recv(4096); s.close(); pathlib.Path({str(marker)!r}).write_text("child-done", encoding="utf-8")'
            )
            with patch.object(tools, 'endpoint', return_value=('gateway', self.upstream.port)):
                out = io.StringIO()
                err = io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = entry.main(['tools', 'run', '--watch', '--', sys.executable, '-c', child_code])
            self.assertEqual(code, 0, err.getvalue())
            self.assertEqual(marker.read_text(encoding='utf-8'), 'child-done')
            self.assertNotIn('Host summary', out.getvalue())
            self.assertIn('child.example.test', err.getvalue())
            self.assertNotIn('/secret', err.getvalue())


if __name__ == '__main__':
    unittest.main()
