"""Approved object roots for signed assets and their pinned Mihomo archive."""
from __future__ import annotations

from contextlib import closing, contextmanager
from http.client import HTTPConnection
import socket
import ssl
import threading

from . import vpn_distribution as dist
from .pipx_update import _require
from .vpn_exits import VpnError
from .workload_proxy import FORBIDDEN_HOSTS


def _owner_root(source):
    from . import corporate_pac

    try:
        # Use the same canonical public HTTPS syntax as owner-approved PAC files.
        host, prefix = corporate_pac._live_url(source, 'invalid_mirrors')
    except corporate_pac.CorporatePACError:
        raise VpnError('invalid_mirrors') from None
    _require(len(source) <= 512 and not prefix.endswith('/') and not host.endswith('.alt'),
             'invalid_mirrors')
    return host, prefix


def sources(mirrors):
    """Check the complete approval list offline, before any lookup or request."""
    _require(type(mirrors) in (list, tuple) and 1 <= len(mirrors) <= 3, 'invalid_mirrors')
    approved = []
    for item in mirrors:
        _require(type(item) is str and item not in approved and item != 'github', 'invalid_mirrors')
        if item.startswith('https://'):
            _owner_root(item)
        else:
            dist._sources([item])
        approved.append(item)
    return tuple(approved)


def _address(host):
    from .allowlist_from_usage_limits import _public_address

    rows = socket.getaddrinfo(host + '.', 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    _require(rows, 'download_failed')
    _require(all(row[4][0] not in FORBIDDEN_HOSTS for row in rows), 'download_refused')
    try:
        return _public_address(rows)
    except ValueError:
        raise VpnError('download_refused') from None


@contextmanager
def _https(host, path, deadline, offset):
    dist._remaining(deadline)
    address = _address(host)
    context = ssl.create_default_context()
    family = socket.AF_INET6 if ':' in address else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as raw, closing(HTTPConnection(host)) as connection:
        # Only the checked literal reaches connect. Preserve the DNS name for SNI,
        # certificate verification and Host. Never allow a reconnect by name.
        raw.settimeout(min(20, dist._remaining(deadline)))
        raw.connect((address, 443))
        raw.settimeout(min(20, dist._remaining(deadline)))
        connection.auto_open = False
        try:
            connection.sock = sock = context.wrap_socket(raw, server_hostname=host)
        except ssl.SSLCertVerificationError:
            raise VpnError('download_refused') from None

        def expire():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        watchdog = threading.Timer(dist._remaining(deadline), expire)
        watchdog.daemon = True
        watchdog.start()
        try:
            headers = {'Accept-Encoding': 'identity', 'User-Agent': 'ProxyWorkbench'}
            if offset:
                headers['Range'] = f'bytes={offset}-'
            connection.request('GET', path, headers=headers)
            with connection.getresponse() as result:
                dist._remaining(deadline)
                yield result
        finally:
            watchdog.cancel()


def response(source, resource, deadline, *, offset=0):
    if source.startswith('https://'):
        host, prefix = _owner_root(source)
        return _https(host, prefix + resource, deadline, offset)
    provider, _, bucket = source.partition(':')
    options = dict(offset=offset) if offset else {}
    return dist._response(dist._BUCKET_HOSTS[provider], '/' + bucket + resource, deadline, **options)
