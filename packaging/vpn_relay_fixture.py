"""Non-forwarding HTTP fixtures for the opt-in macOS core acceptance test."""
import base64
from contextlib import ExitStack, contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import secrets
from threading import Thread

from proxy_workbench.vpn_controller import Peer, UpdateStatus
from proxy_workbench.vpn_exits import Source, VpnError, parse_exit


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
        self.server.seen += 1
        self.send_response(200)
        self.send_header('Content-Length', str(len(self.server.marker)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(self.server.marker)


def _server(stack, marker):
    server = ThreadingHTTPServer((HOST,0), _Reply)
    server.expected = _auth('fixture', 'upstream-fixture')
    server.tunnel = server.invalid = False
    server.seen = 0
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
        return dict(auth_challenge=True, delivered=2, direct_requests=0)


@contextmanager
def local_relays(enabled):
    with ExitStack() as stack:
        yield Fixture(stack) if enabled else None
