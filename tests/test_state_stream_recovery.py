"""Authenticated local state streams under reconnection and read pressure."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench import gui_live
from tests.offline_guard import offline_network
from tests.web_support import ServerFixture


STREAM = '/api/state/stream'
STATE = '/api/state'


class StreamRecovery(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.fixture = ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.fixture.close)
        self.app = self.fixture.app
        self.client = self.fixture.client
        self.live = self.app.live_state
        self._slow_lock = threading.Lock()
        self._slow_clients = set()
        serve = self.live.serve

        def bounded_stream(handler):
            # Winsock can buffer an entire 4 MiB event even when the client
            # never reads. Bound the server buffer before sending any bytes,
            # and split slow-client writes into 16 KiB chunks so backpressure
            # stalls instead of completing as one large loopback send.
            handler.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            with self._slow_lock:
                slow = handler.client_address in self._slow_clients
            if not slow:
                return serve(handler)
            write = handler.wfile.write
            flush = handler.wfile.flush

            def chunked_write(data):
                if len(data) <= 16 * 1024:
                    return write(data)
                with memoryview(data) as view:
                    for offset in range(0, len(view), 16 * 1024):
                        write(view[offset:offset + 16 * 1024])
                        flush()
                    return len(view)

            try:
                with patch.object(handler.wfile, 'write', chunked_write):
                    return serve(handler)
            finally:
                with self._slow_lock:
                    self._slow_clients.discard(handler.client_address)

        self.enterContext(patch.object(self.live, 'serve', bounded_stream))

    def stream(self, *, slow=False):
        conn = HTTPConnection('127.0.0.1', self.fixture.server.server_port, timeout=3)
        self.addCleanup(conn.close)
        if slow:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            addr = None
            try:
                sock.settimeout(conn.timeout)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
                sock.bind(('127.0.0.1', 0))
                addr = sock.getsockname()
                with self._slow_lock:
                    self._slow_clients.add(addr)
                sock.connect((conn.host, conn.port))
            except BaseException:
                if addr is not None:
                    with self._slow_lock:
                        self._slow_clients.discard(addr)
                sock.close()
                raise
            conn.sock = sock
        conn.request('GET', STREAM, headers={'X-Workbench-Token': self.app.token})
        reply = conn.getresponse()
        self.addCleanup(reply.close)
        self.assertEqual(reply.status, 200)
        return reply

    def event(self, reply):
        while line := reply.readline():
            if line == b'event: state\n':
                tag = reply.readline().decode().strip().removeprefix('id: ')
                data = json.loads(reply.readline().removeprefix(b'data: '))
                self.assertEqual(reply.readline(), b'\n')
                return '"' + tag + '"', data
        self.fail('unexpected end of stream')

    def wait_readers(self, expected, timeout=2):
        with self.live._changed:
            self.live._changed.wait_for(lambda: self.live._readers == expected, timeout)
            self.assertEqual(self.live._readers, expected)

    def test_disconnect_at_capacity_allows_immediate_reconnect_and_polling(self):
        streams = [self.stream() for _ in range(gui_live.MAX_STREAMS)]
        first = self.client.get(STATE)
        tag = first.headers['etag']
        for response in streams:
            self.assertEqual(self.event(response), (tag, first.json()))
        with self.client.stream('GET', STREAM) as full:
            self.assertEqual(full.status_code, 503)
            self.assertEqual(json.loads(full.read()), {'code': 'stream_unavailable'})
        # Keep three readers on the same connection. Rotate the fourth while
        # conditional fallback reads continue in parallel.
        def poll():
            reply = self.client.get(STATE, headers={'If-None-Match': tag})
            return reply.status_code, reply.content

        with ThreadPoolExecutor(max_workers=4) as pool:
            for _ in range(8):
                requests = [pool.submit(poll) for _ in range(4)]
                streams[-1].close()
                streams[-1] = self.stream()
                self.assertEqual(self.event(streams[-1]), (tag, first.json()))
                self.assertEqual([task.result() for task in requests], [(304, b'')] * 4)
                self.assertEqual(self.live._readers, gui_live.MAX_STREAMS)
        self.app._gateway_notice('fixture', 9000)
        changed = self.client.get(STATE, headers={'If-None-Match': tag})
        self.assertEqual(changed.status_code, 200)
        for response in streams:
            self.assertEqual(self.event(response), (changed.headers['etag'], changed.json()))
            response.close()
        self.wait_readers(0)
        self.assertIsNone(self.live._latest)
        self.assertFalse(self.live._sampling)

    def test_change_during_sampling_cannot_be_lost_until_periodic_refresh(self):
        captured, release = threading.Event(), threading.Event()
        state = self.app.state

        def sample():
            data = state()
            if not captured.is_set():
                captured.set()
                release.wait(3)
            return data

        with patch.object(self.app, 'state', sample), closing(self.stream()) as response:
            try:
                self.assertTrue(captured.wait(2))
                self.app._gateway_notice('fixture', 9000)
            finally:
                release.set()
            current = self.client.get(STATE)
            snapshot = self.event(response)
            if snapshot[0] != current.headers['etag']:
                snapshot = self.event(response)
            self.assertEqual(snapshot, (current.headers['etag'], current.json()))

    def test_sampling_error_ends_sse_without_appending_an_http_error(self):
        with patch.object(self.app, 'state', side_effect=IndexError('bad saved row')):
            with closing(self.stream()) as response:
                self.assertEqual(response.read(), b'')
        self.wait_readers(0)
        poll = self.client.get(STATE)
        self.assertEqual(poll.status_code, 200)
        with closing(self.stream()) as response:
            self.assertEqual(self.event(response), (poll.headers['etag'], poll.json()))

    def test_slow_tabs_time_out_while_the_remaining_tab_and_polls_stay_live(self):
        with patch.object(gui_live, 'WRITE_TIMEOUT', .75):
            with patch.object(self.app, 'state', return_value={'fixture': 'x' * (4 * 1024 * 1024)}):
                slow = [self.stream(slow=True) for _ in range(gui_live.MAX_STREAMS - 1)]
                for response in slow:
                    self.assertEqual(response.readline(), b'event: state\n')
                self.assertEqual(self.live._readers, len(slow))
            self.live.wake()
            with closing(self.stream()) as active:
                poll = self.client.get(STATE)
                self.assertEqual(self.event(active), (poll.headers['etag'], poll.json()))
                self.wait_readers(1)
                self.app._gateway_notice('fixture', 9010)
                changed = self.client.get(STATE, headers={'If-None-Match': poll.headers['etag']})
                self.assertEqual(changed.status_code, 200)
                self.assertEqual(self.event(active), (changed.headers['etag'], changed.json()))
                with closing(self.stream()) as replacement:
                    self.assertEqual(self.event(replacement), (changed.headers['etag'], changed.json()))

    def test_shutdown_releases_a_blocked_writer_before_send_timeout(self):
        # A non-reading peer with a tiny receive window stalls a full frame.
        with patch.object(self.app, 'state', return_value={'fixture': 'x' * (4 * 1024 * 1024)}):
            with closing(self.stream(slow=True)) as stalled:
                self.assertEqual(stalled.readline(), b'event: state\n')
                self.live.close()
                self.wait_readers(0, timeout=1)
                self.assertIsNone(self.live._latest)
        self.assertEqual(self.client.get(STATE).status_code, 200)
