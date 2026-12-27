"""How long the next page takes after the way to the server in use has broken, with the times and the core of everyday use.

Three servers stand behind lines that can fall silent, refuse or cut. A program keeps opening pages through the port of the
session, some of them on connections that live on, as a browser does. Needs PROXY_WORKBENCH_TEST_CORE_DATA. Only 127.0.0.1.
"""
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import http.client
import os
from pathlib import Path
import select
import socket
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from proxy_workbench.unblock.connection import controller, runtime  # noqa: E402
from proxy_workbench.unblock.nodes import profile  # noqa: E402
from tests.unblock.connection import test_unblock_runtime as live  # noqa: E402

PASSING, MUTE, CLOSED, GONE, DEAF = 'passing', 'mute', 'closed', 'gone', 'deaf'
PAGE = 60_000


class Line:
    """The way to one server. `mode` says what the network does with it."""

    def __init__(self, port):
        self.mode, self.target, self.count = PASSING, port, 0
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port, self.waiting = self.server.getsockname()[1], []
        threading.Thread(target=self.serve, daemon=True).start()

    def turn(self, mode):
        """GONE: nobody listens any more, so the system refuses. DEAF: a new connection gets no answer at all."""
        self.mode = CLOSED if mode == GONE else MUTE if mode == DEAF else mode
        if mode in (GONE, DEAF):
            with suppress(OSError):         # Linux ends the wait of the other thread only this way.
                self.server.shutdown(socket.SHUT_RDWR)
            self.server.close()
        if mode == DEAF:                    # A full queue: the system leaves every further one without an answer.
            self.server = socket.create_server(('127.0.0.1', self.port), backlog=0)
            for _ in range(8):
                self.waiting.append(sock := socket.socket())
                sock.setblocking(False)
                sock.connect_ex(('127.0.0.1', self.port))

    def close(self):
        for sock in (self.server, *self.waiting):
            sock.close()

    def serve(self):
        while True:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            self.count += 1
            threading.Thread(target=self.carry, args=(client,), daemon=True).start()

    def carry(self, client):
        with client, suppress(OSError):
            if self.mode == CLOSED:
                client.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, b'\1\0\0\0\0\0\0\0')
                return
            with socket.create_connection(('127.0.0.1', self.target)) as server:
                other = {client: server, server: client}
                while True:
                    ready, _, _ = select.select([client, server], [], [], .1)
                    if self.mode == CLOSED:
                        return
                    if self.mode == MUTE:
                        time.sleep(.05)
                        continue
                    for sock in ready:
                        if not (data := sock.recv(65536)):
                            return
                        other[sock].sendall(data)


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b'' if self.path == '/generate_204' else b'x' * PAGE
        self.send_response(204 if self.path == '/generate_204' else 200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_HEAD = do_GET


@unittest.skipUnless(live.LIVE, 'set PROXY_WORKBENCH_TEST_CORE_DATA to a data folder with the pinned core')
class Recovery(unittest.TestCase):
    def broken(self, limit, *which, mode, back=None):
        web = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        web.daemon_threads = True
        self.addCleanup(web.server_close)
        self.addCleanup(web.shutdown)
        threading.Thread(target=web.serve_forever, args=(.01,), daemon=True).start()
        cores = self.enterContext(controller.Cores(live.LIVE))
        far = controller.Core(cores)
        self.addCleanup(far.close)
        ports = [controller._free_port() for _ in range(3)]
        far.controller.load(live.json.dumps(dict(
            controller._idle(far.controller.port, far.secret), rules=['MATCH,DIRECT'], hosts={'web.test': '127.0.0.1'},
            listeners=[dict(type='shadowsocks', cipher='aes-128-gcm', password='pw', name=f'in{at}', port=port, listen='127.0.0.1')
                       for at, port in enumerate(ports)])).encode())
        lines = [Line(port) for port in ports]
        for line in lines:
            self.addCleanup(line.close)
        nodes = [live.LiveTests.ss(f'node {at}', line.port, 'pw') for at, line in enumerate(lines)]
        session = runtime.Session(live.LIVE)
        self.addCleanup(session.stop)
        state = session.start(nodes, profile.Options(test_url=f'http://web.test:{web.server_port}/generate_204'))
        self.assertEqual(state['state'], 'on')
        good, stop = [0.0], threading.Event()
        self.addCleanup(stop.set)

        def program(keep):
            kept = None
            while not stop.wait(.3):
                try:
                    began, page = time.monotonic(), kept or http.client.HTTPConnection('127.0.0.1', state['port'], timeout=15)
                    kept = None
                    page.request('GET', f'http://web.test:{web.server_port}/page')
                    if len(page.getresponse().read()) == PAGE:
                        good[0] = max(good[0], began)
                        done[0] = time.monotonic()
                        kept = page if keep else None
                    if not kept:
                        page.close()
                except (OSError, http.client.HTTPException):
                    pass

        done = [0.0]
        for number in range(6):
            threading.Thread(target=program, args=(number % 2 == 0,), daemon=True).start()
        time.sleep(4)
        self.assertGreater(done[0], 0, 'no page opens at all')
        used = max(range(3), key=lambda at: lines[at].count)
        self.assertGreater(lines[used].count, 8, 'the pages do not go through a server')
        order = [used, *(at for at in range(3) if at != used)]
        for at, kind in zip(which, mode if type(mode) is tuple else (mode,) * len(which)):
            lines[order[at]].turn(kind)
        at = time.monotonic()
        if back:
            threading.Timer(back, lambda: [setattr(line, 'mode', PASSING) for line in lines]).start()
        while good[0] <= at + .05:          # a page that was asked for after the break
            self.assertLess(time.monotonic() - at, 60, 'never')
            time.sleep(.05)
        took = done[0] - at
        print(f'\nRECOVERY {self.id().rpartition(".")[2]} {took:.1f} s', flush=True)
        self.assertLess(took, limit)

    def test_refused(self):
        self.broken(8, 0, mode=CLOSED)

    def test_nobody_listens(self):
        self.broken(8, 0, mode=GONE)

    def test_nobody_listens_and_the_next_one_is_silent(self):
        """The core tests all of its servers before it changes by itself, and the silent one costs eight seconds."""
        self.broken(8, 0, 1, mode=(GONE, MUTE))

    @unittest.skipIf(os.name == 'nt', 'Windows refuses what does not fit into the queue')
    def test_no_answer_to_a_new_connection(self):
        self.broken(12, 0, mode=DEAF)

    def test_silent(self):
        self.broken(10, 0, mode=MUTE)

    def test_two_silent(self):
        self.broken(10, 0, 1, mode=MUTE)

    def test_the_network_is_gone_for_eight_seconds(self):
        self.broken(15, 0, 1, 2, mode=MUTE, back=8)


if __name__ == '__main__':
    unittest.main()
