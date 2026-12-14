"""Read the local routing choice without hostname DNS or network traffic."""
import ipaddress
import socket
from http.server import ThreadingHTTPServer
from socketserver import TCPServer


class LocalHTTPServer(ThreadingHTTPServer):
    """Serve the desktop endpoints without reverse DNS on the loopback address."""

    def server_bind(self):
        if self.server_address[0] != '127.0.0.1':
            return super().server_bind()
        # HTTPServer normally calls getfqdn() after bind. A local UI already
        # knows its numeric address and must not wait on a network resolver.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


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
