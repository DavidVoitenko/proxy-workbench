"""Non-forwarding HTTP fixtures for the opt-in macOS core acceptance test."""
import base64
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
from threading import Event, Thread
import time

from proxy_workbench.vpn.controller import Peer, UpdateStatus
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit


HOST = '127.0.0.1'


def _auth(user, password):
    return 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode('ascii')


class _Reply(BaseHTTPRequestHandler):
    """Serve the fixed test marker. Nothing in this handler opens a socket."""
    protocol_version = 'HTTP/1.1'
    timeout = 4

    def log_message(self, *args):
        pass

    def do_CONNECT(self):
        if self.path != self.server.target or self.headers.get('Proxy-Authorization') != self.server.expected:
            self.server.invalid = True
            return self.send_error(403)
        self.server.tunnel = True
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        auth = self.headers.get('Proxy-Authorization')
        if self.server.tunnel:
            allowed = self.path == '/fixture' and auth is None
        else:
            allowed = self.path == 'http://' + self.server.target + '/fixture' and auth == self.server.expected
        if not allowed or self.headers.get('Authorization') is not None:
            self.server.invalid = True
            return self.send_error(403)
        hold = self.server.hold
        if not hold:
            self.server.seen += 1
        self.send_response(200)
        self.send_header('Content-Length', str(len(self.server.marker)))
        self.send_header('Connection', 'close')
        self.end_headers()
        if hold:
            self.wfile.write(self.server.marker[:1])
            self.wfile.flush()
            if not self.server.release.wait(24):
                self.server.invalid = True
                return
            try:
                self.wfile.write(self.server.marker[1:])
            except OSError:
                pass  # The controller closed the selected stream.
        else:
            self.wfile.write(self.server.marker)


def _server(stack, marker):
    server = ThreadingHTTPServer((HOST,0), _Reply)
    server.expected = _auth('fixture', 'upstream-fixture')
    server.tunnel = server.invalid = False
    server.seen = 0
    server.hold = False
    server.release = Event()
    server.marker = marker
    server.target = None
    thread = Thread(target=server.serve_forever,args=(.01,),daemon=True)
    thread.start()
    stack.callback(server.server_close)
    stack.callback(thread.join,2)
    stack.callback(server.shutdown)
    return server


class Fixture:
    def __init__(self, stack):
        self.trap, self.first, self.second = [_server(stack,secrets.token_bytes(32)) for _ in range(3)]
        self.target = f'{HOST}:{self.trap.server_port}'
        self.first.target = self.second.target = self.target
        self.exits = [parse_exit(f'http://fixture:upstream-fixture@{HOST}:{server.server_port}',
                                 source=Source.OWNER_APPROVED) for server in (self.first,self.second)]

    def sandbox_additions(self):
        # The third listener detects an accidental direct fallback. It also
        # only answers synthetic requests and never forwards any bytes.
        return ''.join(f'(allow network-outbound (remote ip "localhost:{server.server_port}"))\n'
                       for server in (self.first,self.second,self.trap))

    def exercise(self, controller, ports, owned):
        def read(auth):
            conn = HTTPConnection(HOST,ports.mixed_port,timeout=5)
            try:
                conn.connect()
                if not owned(Peer(conn.sock.getsockname()[1],ports.mixed_port)):
                    raise VpnError('unverified_inbound')
                headers = {'Connection':'close','Host':self.target}
                if auth:
                    headers.update({'Proxy-Authorization':_auth('workbench',ports.password)})
                conn.request('GET',f'http://{self.target}/fixture',headers=headers)
                with conn.getresponse() as response:
                    return response.status,response.read(512)
            finally:
                conn.close()

        if read(False)[0] != 407 or self.first.seen or self.second.seen:
            raise VpnError('unauthorized_local_access')
        if read(True) != (200,self.first.marker):
            raise VpnError('first_delivery_failed')
        if controller.replace(self.exits[1:]) != UpdateStatus.APPLIED:
            raise VpnError('fixture_refresh_failed')
        if read(True) != (200,self.second.marker):
            raise VpnError('second_delivery_failed')
        if self.trap.invalid or self.trap.seen or self.trap.tunnel:
            raise VpnError('direct_route_detected')
        if any(server.invalid or server.seen != 1 for server in (self.first,self.second)):
            raise VpnError('unexpected_fixture_traffic')
        self._verify_selective_close(controller, ports, owned)
        if self.trap.invalid or self.trap.seen or self.trap.tunnel or self.second.invalid:
            raise VpnError('unexpected_fixture_traffic')
        return dict(auth_challenge=True, delivered=2, direct_requests=0,
                    live_count=2, closed=1, continued=1)

    def _verify_selective_close(self, controller, ports, owned):
        # This private core and both clients belong to this disposable lab.
        server = self.second
        server.hold = True
        with ExitStack() as stack:
            stack.callback(server.release.set)
            readers = []
            for _ in range(2):
                conn = HTTPConnection(HOST, ports.mixed_port, timeout=10)
                stack.callback(conn.close)
                conn.connect()
                if not owned(Peer(conn.sock.getsockname()[1], ports.mixed_port)):
                    raise VpnError('unverified_inbound')
                conn.request('GET', f'http://{self.target}/fixture',
                             headers={'Host': self.target, 'Connection': 'close',
                                      'Proxy-Authorization': _auth('workbench', ports.password)})
                response = stack.enter_context(conn.getresponse())
                if response.status != 200 or response.read(1) != server.marker[:1]:
                    raise VpnError('missing_live_response')
                readers.append(response)
            rows = controller.connections()
            if len(rows) != 2 or any(row.network != 'tcp' for row in rows):
                raise VpnError('unexpected_live_count')
            controller.close_connection(rows[0], confirm=True)
            server.release.set()
            bodies = []
            for reader in readers:
                try:
                    bodies.append(reader.read(512))
                except ConnectionResetError:
                    bodies.append(b'')
            if sorted(bodies) != [b'', server.marker[1:]]:
                raise VpnError('selective_close_failed')
            until = time.monotonic() + 4
            while controller.counters().connections:
                if time.monotonic() >= until:
                    raise VpnError('unsettled_connections')
                time.sleep(.05)


@contextmanager
def local_relays(enabled):
    with ExitStack() as stack:
        yield Fixture(stack) if enabled else None
