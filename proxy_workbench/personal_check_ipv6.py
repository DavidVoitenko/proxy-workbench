"""One owner-confirmed IPv6 destination for a named private HTTPS check."""
import ipaddress
import re
import ssl

import httpcore
import httpx

from . import proxytool as engine


def pin(body):
    """Snapshot the explicit consent. Never accept a hostname override or a list of addresses."""
    target = body.get('target')
    value = body.get('ipv6_pin')
    if (type(value) is not dict or set(value) != {'address', 'confirm_owned'}
            or type(value['address']) is not str or len(value['address']) > 45
            or '%' in value['address'] or value['confirm_owned'] != {'target': target, 'address': value['address']}
            or 'reference_pair' in body or body.get('method', 'GET') != 'GET'
            or body.get('headers') or body.get('sha256') is not None):
        raise ValueError('invalid_target')
    parsed, host, port = engine._parse_source_url(target)
    address = ipaddress.IPv6Address(value['address'])
    if (parsed.scheme != 'https' or target != target.strip() or parsed.hostname != host
            or engine._source_ip_literal(host) or engine._is_blocked_source_hostname(host)
            or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}', host)
            or host.endswith('-') or engine._is_blocked_source_ip(address)
            or address.ipv4_mapped or address.sixtofour or address.teredo
            or address not in ipaddress.IPv6Network('2000::/3')):
        raise ValueError('invalid_target')
    try:
        expected = httpx.URL(target)
    except httpx.InvalidURL:
        raise ValueError('invalid_target') from None
    if (expected.raw_host != host.encode('ascii') or (expected.port or 443) != port
            or expected.raw_path != ((parsed.path or '/') + ('?' + parsed.query if parsed.query else '')).encode()):
        raise ValueError('invalid_target')
    return dict(address=str(address), confirm_owned=dict(target=target, address=str(address)))


class _TLSStream:
    """Preserve outer proxy TLS. Bind inner TLS to the original hostname only."""
    def __init__(self, stream, destination, hostname, proxy_name):
        self.stream, self.destination = stream, destination
        self.hostname, self.proxy_name = hostname, proxy_name

    def __getattr__(self, key):
        return getattr(self.stream, key)

    async def start_tls(self, ssl_context, server_hostname=None, timeout=None):
        expected = self.proxy_name or self.destination
        if (server_hostname != expected or not ssl_context.check_hostname
                or ssl_context.verify_mode != ssl.CERT_REQUIRED):
            await self.stream.aclose()
            raise httpcore.ConnectError('invalid_target_tls')
        stream = await self.stream.start_tls(ssl_context=ssl_context, timeout=timeout,
                                             server_hostname=self.proxy_name or self.hostname)
        if self.proxy_name:
            return _TLSStream(stream, self.destination, self.hostname, None)
        return stream


class _Backend:
    def __init__(self, base, destination, hostname, proxy_name):
        self.base, self.destination = base, destination
        self.hostname, self.proxy_name = hostname, proxy_name

    async def connect_tcp(self, *args, **kwargs):
        stream = await self.base.connect_tcp(*args, **kwargs)
        return _TLSStream(stream, self.destination, self.hostname, self.proxy_name)


class _PinnedRequest:
    """Rewrite only the tunnel destination after HTTPX has prepared the original Host."""
    async def handle_async_request(self, request):
        expected = self.expected
        url = request.url
        headers = httpx.Headers(request.headers)
        if (request.method != b'GET' or url.scheme != b'https' or url.host != expected.raw_host
                or url.port != expected.port or url.target != expected.raw_path
                or headers.get_list('host') != [expected.netloc.decode('ascii')]
                or any(name in headers for name in ('authorization', 'proxy-authorization', 'cookie'))
                or 'target' in request.extensions or 'sni_hostname' in request.extensions):
            raise ValueError('unexpected_target')
        request.url = httpcore.URL(scheme=b'https', host=self.destination, port=url.port, target=url.target)
        return await super().handle_async_request(request)


class _HTTP(_PinnedRequest, httpcore.AsyncHTTPProxy):
    pass


class _SOCKS(_PinnedRequest, httpcore.AsyncSOCKSProxy):
    pass


def pool(proxy, backend, rule, context):
    expected = httpx.URL(rule['url'])
    address = pin(dict(rule, target=rule['url']))['address']
    # HTTPcore 1.x formats CONNECT as host:port. SOCKS5 encodes the bare
    # address as ATYP 4. Neither handshake receives the target hostname.
    scheme = proxy.url.scheme
    http = scheme in ('http', 'https')
    if not http and scheme not in ('socks5', 'socks5h'):
        raise ValueError('invalid_target')
    destination = f'[{address}]' if http else address
    backend = _Backend(backend, destination, expected.raw_host.decode('ascii'),
                       proxy.url.raw_host.decode('ascii') if scheme == 'https' else None)
    options = dict(proxy_ssl_context=proxy.ssl_context) if http else {}
    result = (_HTTP if http else _SOCKS)(
        proxy_url=httpcore.URL(scheme=proxy.url.raw_scheme, host=proxy.url.raw_host, port=proxy.url.port),
        proxy_auth=proxy.raw_auth, network_backend=backend, ssl_context=context, **options)
    result.destination = destination
    result.expected = expected
    return result
