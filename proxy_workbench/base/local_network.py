"""Read the local routing choice without hostname DNS or network traffic."""
import ipaddress
import socket
import threading
from http.server import ThreadingHTTPServer
from socketserver import TCPServer


class LocalHTTPServer(ThreadingHTTPServer):
    """Serve the desktop endpoints without reverse DNS on the loopback address."""

    def server_bind(self):
        if self.server_address[0] != '127.0.0.1':
            return super().server_bind()
        # A burst of job polls can fill TCPServer's five pending slots
        # before the accept loop runs. Leave room for two batches of 16.
        # This is the kernel backlog, independent of HTTP concurrency limits.
        self.request_queue_size = max(self.request_queue_size, 32)
        # HTTPServer normally calls getfqdn() after bind. A local UI already
        # knows its numeric address and must not wait on a network resolver.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


class BoundedLocalHTTPServer(LocalHTTPServer):
    """Cap accepted clients, including connections stalled before the first request."""

    max_connections = 16
    #: Seconds that a client may stay silent in the middle of a request, or None for the servers that wait on purpose.
    client_timeout = None

    def __init__(self, *args, **kwargs):
        self._capacity = threading.BoundedSemaphore(self.max_connections)
        super().__init__(*args, **kwargs)

    def get_request(self):
        request, client_address = super().get_request()
        if self.client_timeout is not None:
            request.settimeout(self.client_timeout)
        return request, client_address

    def process_request(self, request, client_address):
        if not self._capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._capacity.release()

    def handle_error(self, request, client_address):
        # Never print request errors, client addresses, or tracebacks to stderr.
        pass


def route_addresses():
    """Return the local source addresses selected for IPv4 and IPv6 routes.

    UDP connect only asks the kernel to choose a route and a source address;
    no packet is transmitted without send/sendto. Numeric documentation
    addresses avoid the hostname resolver, which can stall desktop startup
    for minutes on offline machines and hosted macOS runners.
    """
    found = set()
    for family, target in ((socket.AF_INET, ('192.0.2.1', 9)),
                           (socket.AF_INET6, ('2001:db8::1', 9, 0, 0))):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as connection:
                connection.settimeout(.2)
                connection.connect(target)
                address = connection.getsockname()[0]
                parsed = ipaddress.ip_address(address)
                if not parsed.is_loopback and not parsed.is_unspecified:
                    found.add(address)
        except (OSError, ValueError):
            continue
    return tuple(sorted(found))
