"""Private, read-only OCI transport for a fixed set of runner certificates."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from ipaddress import IPv4Address, IPv4Network
import os
import re
from socketserver import TCPServer
import ssl

from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm

from proxy_workbench.network.corporate import ca as corporate_ca
from proxy_workbench.vpn import distribution as files
from proxy_workbench.base.local_network import BoundedLocalHTTPServer
from proxy_workbench.vpn.exits import VpnError


_PRIVATE = tuple(map(IPv4Network, ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')))
_LOCAL = '127.0.0.1'


def _address(host):
    try:
        ip = IPv4Address(host)
    except ValueError:
        raise VpnError('private_ipv4_required') from None
    if str(ip) != host or (host != _LOCAL and not any(ip in net for net in _PRIVATE)):
        raise VpnError('private_ipv4_required')
    return ip


def _clients(host, rules):
    if not 1 <= len(rules) <= 64:
        raise VpnError('invalid_client_binding')
    clients = {}
    seen = set()
    for rule in rules:
        address, _, pin = rule.partition('=sha256:')
        if (not re.fullmatch('[a-f0-9]{64}', pin) or pin in seen
                or (host == _LOCAL) != (address == _LOCAL)):
            raise VpnError('invalid_client_binding')
        _address(address)
        clients.setdefault(address, set()).add(pin)
        seen.add(pin)
    return clients


def _tls(cert, key, ca, *, cache=None, ip=None, server_ca_sha256=None):
    client = server_ca_sha256 is not None
    if os.environ.get('SSLKEYLOGFILE'):
        raise VpnError('tls_key_logging_enabled')
    try:
        cert, key, ca = map(files._local, (cert, key, ca))
        if not client and any(path.is_relative_to(cache) for path in (cert, key, ca)):
            raise ValueError
        report, roots = corporate_ca._inspect(ca)
        if report['count'] != 1:
            raise ValueError
        if client:
            if report['certificates'][0]['sha256'] != server_ca_sha256:
                raise VpnError('server_ca_pin_mismatch')
            # Only trust the inspected root. The HTTPS connection verifies the IP SAN.
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        else:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.num_tickets = 0
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.verify_mode = ssl.CERT_REQUIRED
        context.load_verify_locations(cadata=roots)
        context.options |= ssl.OP_NO_TICKET

        # OpenSSL takes filenames. Keep the checked files open across loading
        # and recheck identity and metadata before any network operation.
        with files._read(cert, private=False) as (stream, info), files._read(key) as (_, key_info):
            if max(info.st_size, key_info.st_size) > corporate_ca.MAX_PEM_BYTES:
                raise ValueError
            leaf = corporate_ca._certificates(stream.read(info.st_size + 1))[0]
            now = datetime.now(timezone.utc)
            if not leaf.not_valid_before_utc <= now < leaf.not_valid_after_utc:
                raise ValueError
            if not client:
                names = leaf.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
                if ip not in names.get_values_for_type(x509.IPAddress):
                    raise ValueError
            # A password callback prevents OpenSSL from prompting in CI.
            context.load_cert_chain(cert, key, password=lambda: b'')
        return context
    except VpnError as exc:
        if exc.code == 'server_ca_pin_mismatch':
            raise
        raise VpnError('invalid_fleet_tls') from None
    except (OSError, ValueError, TypeError, UnsupportedAlgorithm, x509.ExtensionNotFound,
            x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise VpnError('invalid_fleet_tls') from None


def runner_tls(host, cert, key, ca, server_ca_sha256):
    _address(host)
    if not isinstance(server_ca_sha256, str) or not re.fullmatch('[a-f0-9]{64}', server_ca_sha256):
        raise VpnError('invalid_server_ca_pin')
    return _tls(cert, key, ca, server_ca_sha256=server_ca_sha256)


class FleetTLS:
    """Validate the bind address, runner pins and TLS material before opening a cache."""

    def __init__(self, host, cache, cert, key, ca, clients):
        ip = _address(host)
        self.host = host
        self.clients = _clients(host, clients)
        self.context = _tls(cert, key, ca, cache=cache, ip=ip)


class FleetServer(BoundedLocalHTTPServer):
    """Check the socket peer before scheduling TLS, then pin its verified leaf."""

    def __init__(self, fleet, port, handler):
        self.clients = fleet.clients
        self.tls = fleet.context
        super().__init__((fleet.host, port), handler)

    def server_bind(self):
        # HTTPServer would perform a reverse lookup on a non-loopback bind.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def verify_request(self, request, client_address):
        return client_address[0] in self.clients

    def finish_request(self, request, client_address):
        # Handshake inside a bounded worker, never on the accept thread.
        request.settimeout(self.RequestHandlerClass.timeout)
        with self.tls.wrap_socket(request, server_side=True) as conn:
            if conn.session_reused:
                return
            pin = hashlib.sha256(conn.getpeercert(binary_form=True)).hexdigest()
            if pin in self.clients[client_address[0]]:
                super().finish_request(conn, client_address)
