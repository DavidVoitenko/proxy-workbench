"""Approved object roots for signed assets, Mihomo and Desktop releases."""
from __future__ import annotations

from contextlib import closing, contextmanager
from http.client import HTTPConnection
import re
import socket
import ssl
import threading

from . import vpn_distribution as dist
from .pipx_update import _require
from .vpn_exits import VpnError
from .workload_proxy import FORBIDDEN_HOSTS


_CDN = 'cdn.jsdelivr.net'
_TREE = re.compile(r'jsdelivr:([A-Za-z0-9](?:-?[A-Za-z0-9]){0,38})/'
                   r'([A-Za-z0-9][A-Za-z0-9._-]{0,99})@([0-9a-f]{40})')


def _tree_root(source):
    match = _TREE.fullmatch(source)
    _require(match and len(match[1]) <= 39, 'invalid_mirrors')
    return _CDN, f'/gh/{match[1]}/{match[2]}@{match[3]}'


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


def sources(mirrors, *, assets=False):
    """Check the complete approval list offline, before any lookup or request."""
    _require(type(mirrors) in (list, tuple) and 1 <= len(mirrors) <= 3, 'invalid_mirrors')
    # Pin every hop in a CDN plan. Desktop also pins bucket fallbacks
    # whenever an owner-supplied HTTPS server is present.
    roots = ('jsdelivr:',) if assets else ('jsdelivr:', 'https://')
    pin_buckets = any(type(item) is str and item.startswith(roots) for item in mirrors)
    approved = []
    for item in mirrors:
        _require(type(item) is str and item != 'github', 'invalid_mirrors')
        if item.startswith('jsdelivr:'):
            _tree_root(item)
            _require(all(other.lower() != item.lower() for other in approved), 'invalid_mirrors')
        elif item.startswith('https://'):
            host, _ = _owner_root(item)
            _require(host != _CDN, 'invalid_mirrors')
        else:
            dist._sources([item])
            if pin_buckets:
                provider, _, bucket = item.partition(':')
                item = f'https://{dist._BUCKET_HOSTS[provider]}/{bucket}'
                _owner_root(item)
        _require(item not in approved, 'invalid_mirrors')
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
def _https(host, path, deadline, offset, *, if_range=None):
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
        connection.sock = sock = context.wrap_socket(raw, server_hostname=host)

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
                if if_range is not None:
                    headers['If-Range'] = if_range
            connection.request('GET', path, headers=headers)
            with connection.getresponse() as result:
                dist._remaining(deadline)
                yield result
        finally:
            watchdog.cancel()


@contextmanager
def response(source, resource, deadline, *, offset=0, if_range=None):
    options = dict(if_range=if_range) if offset and if_range is not None else {}
    if source.startswith(('https://', 'jsdelivr:')):
        host, prefix = _tree_root(source) if source.startswith('jsdelivr:') else _owner_root(source)
        request = _https(host, prefix + resource, deadline, offset, **options)
    else:
        provider, _, bucket = source.partition(':')
        if offset:
            options['offset'] = offset
        request = dist._response(dist._BUCKET_HOSTS[provider], '/' + bucket + resource, deadline, **options)
    try:
        with request as result:
            yield result
    except ssl.SSLError:
        # Certificate failures on any mirror must not look like retryable socket errors.
        raise VpnError('download_refused') from None
