"""Owner-confirmed IP destinations for named private HTTPS checks."""
from contextvars import ContextVar
import hmac
import ipaddress
import secrets
import re
import ssl

import httpcore
import httpx

from proxy_workbench.base import local_network
from ..checks import engine


def pin(body):
    """Snapshot the explicit consent. Never accept a hostname override or a list of addresses."""
    return _validate(body, 'ipv6_pin')


def _validate(body, key):
    target = body.get('target')
    value = body.get(key)
    if (type(value) is not dict or set(value) != {'address', 'confirm_owned'}
            or type(value['address']) is not str or len(value['address']) > 45
            or '%' in value['address'] or value['confirm_owned'] != {'target': target, 'address': value['address']}
            or 'reference_pair' in body or body.get('method', 'GET') != 'GET'
            or body.get('headers') or body.get('sha256') is not None):
        raise ValueError('invalid_target')
    domain(target)
    address = public_address(value['address'], 6 if key == 'ipv6_pin' else 4)
    return dict(address=address, confirm_owned=dict(target=target, address=address))


def public_address(raw, version):
    if type(raw) is not str or '%' in raw:
        raise ValueError('invalid_target')
    address = ipaddress.ip_address(raw)
    if address.version != version:
        raise ValueError('invalid_target')
    if address.version == 6:
        if (address.ipv4_mapped or address.sixtofour or address.teredo
                or address not in ipaddress.IPv6Network('2000::/3')):
            raise ValueError('invalid_target')
    if engine._is_blocked_source_ip(address):
        raise ValueError('invalid_target')
    return str(address)


def domain(target):
    """Check the exact HTTPS authority and path before any local lookup."""
    parsed, host, port = engine._parse_source_url(target)
    if (parsed.scheme != 'https' or target != target.strip() or parsed.hostname != host
            or engine._source_ip_literal(host) or engine._is_blocked_source_hostname(host)
            or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{0,62}', host)
            or host.endswith('-')):
        raise ValueError('invalid_target')
    try:
        expected = httpx.URL(target)
    except httpx.InvalidURL:
        raise ValueError('invalid_target') from None
    if (expected.raw_host != host.encode('ascii') or (expected.port or 443) != port
            or expected.raw_path != ((parsed.path or '/') + ('?' + parsed.query if parsed.query else '')).encode()):
        raise ValueError('invalid_target')
    return host, port


def pair_rules(rule, ipv4, ipv6, confirmation):
    """Only paired checks accept the internal IPv4 pin. Validate both before I/O."""
    if confirmation != [rule['url'], ipv4, ipv6]:
        raise ValueError('invalid_confirmation')
    result = []
    for key, address in (('_ipv4_pin', ipv4), ('ipv6_pin', ipv6)):
        consent = dict(address=address, confirm_owned=dict(target=rule['url'], address=address))
        body = dict(rule, target=rule['url'], **{key: consent})
        result.append(dict(rule, _family_pair=True, **{key: _validate(body, key)}))
    return result


PAIR_RESPONSE_BYTES = 128 * 1024

# Exact wire values reserved for the paired HTTPS check. A family token
# conveys no IP and must never be used for geography or IP comparisons.
PEER_FAMILY = {4: b'proxy-workbench/peer-family/1 ipv4\n', 6: b'proxy-workbench/peer-family/1 ipv6\n'}


def peer_family(body):
    return next((version for version, token in PEER_FAMILY.items() if body == token), None)


class _LimitedResponse:
    """Bound even chunk framing and headers before the HTTP reader sees them."""

    def __init__(self, stream):
        self.stream = stream
        self.remaining = PAIR_RESPONSE_BYTES

    def __getattr__(self, key):
        return getattr(self.stream, key)

    async def read(self, max_bytes, timeout=None):
        if not self.remaining:
            raise httpcore.ReadError('response_limit')
        chunk = await self.stream.read(min(max_bytes, self.remaining), timeout=timeout)
        self.remaining -= len(chunk)
        return chunk


class _TLSStream:
    """Preserve outer proxy TLS. Bind inner TLS to the original hostname only."""
    def __init__(self, stream, destination, hostname, proxy_name, paired):
        self.stream, self.destination = stream, destination
        self.hostname, self.proxy_name = hostname, proxy_name
        self.paired = paired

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
            return _TLSStream(stream, self.destination, self.hostname, None, self.paired)
        return _LimitedResponse(stream) if self.paired else stream


# Only an explicitly requested echo comparison observes the existing proxy
# sockets. Keep source and peer addresses in memory for the pair only.
_observer = ContextVar('family_network', default=None)
_route_key = secrets.token_bytes(32)


def route_tag(run, routes=None):
    """Run-specific, process-local equality check. Never expose a route or reusable ID."""
    if routes is None:
        routes = local_network.route_addresses()
    return hmac.digest(_route_key, repr((run, routes)).encode(), 'sha256')


class PairNetwork:
    """Compare the real proxy legs even if the machine has no default route."""

    def __init__(self, run):
        self.run = run
        self.tag = route_tag(run)
        self.path = None
        self.changed = False
        self.observed = 0

    def __enter__(self):
        self.token = _observer.set(self)
        return self

    def __exit__(self, *_):
        _observer.reset(self.token)

    def connected(self, stream):
        local = stream.get_extra_info('client_addr')
        peer = stream.get_extra_info('server_addr')
        if local and peer:
            path = local[0], peer[:2]  # ephemeral source ports differ by design
            if self.path is not None and path != self.path:
                self.changed = True
            self.path = path
            self.observed += 1
        self.changed |= self.tag != route_tag(self.run)

    def proof(self, attempts):
        self.changed |= self.tag != route_tag(self.run)
        if self.changed:
            return b''
        return self.tag if attempts and self.observed == attempts else None


class _Backend:
    def __init__(self, base, destination, hostname, proxy_name, paired):
        self.base, self.destination = base, destination
        self.hostname, self.proxy_name = hostname, proxy_name
        self.paired = paired

    async def connect_tcp(self, *args, **kwargs):
        stream = await self.base.connect_tcp(*args, **kwargs)
        if self.paired and (observer := _observer.get()) is not None:
            observer.connected(stream)
            if observer.changed and getattr(observer, 'strict', False):
                await stream.aclose()
                raise httpcore.ConnectError('network_changed')
        return _TLSStream(stream, self.destination, self.hostname, self.proxy_name, self.paired)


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
        if self.paired:
            headers['Accept-Encoding'] = 'identity'
            request.headers = headers.raw
        response = await super().handle_async_request(request)
        if self.paired and response.status == 200:
            headers = httpx.Headers(response.headers)
            if ('content-range' in headers
                    or headers.get('content-encoding', 'identity').strip().lower() != 'identity'):
                await response.aclose()
                raise httpcore.ReadError('unsupported_response')
        return response


class _HTTP(_PinnedRequest, httpcore.AsyncHTTPProxy):
    pass


class _SOCKS(_PinnedRequest, httpcore.AsyncSOCKSProxy):
    pass


def pool(proxy, backend, rule, context):
    expected = httpx.URL(rule['url'])
    ipv4 = '_ipv4_pin' in rule
    if ipv4 and ('ipv6_pin' in rule or rule.get('_family_pair') is not True):
        raise ValueError('invalid_target')
    address = _validate(dict(rule, target=rule['url']), '_ipv4_pin' if ipv4 else 'ipv6_pin')['address']
    # HTTPcore 1.x formats CONNECT as host:port. SOCKS5 encodes the bare
    # address as ATYP 1 or 4. Neither handshake receives the target hostname.
    scheme = proxy.url.scheme
    http = scheme in ('http', 'https')
    if not http and scheme not in ('socks5', 'socks5h'):
        raise ValueError('invalid_target')
    destination = f'[{address}]' if http and not ipv4 else address
    paired = rule.get('_family_pair') is True
    backend = _Backend(backend, destination, expected.raw_host.decode('ascii'),
                       proxy.url.raw_host.decode('ascii') if scheme == 'https' else None, paired)
    options = dict(proxy_ssl_context=proxy.ssl_context) if http else {}
    result = (_HTTP if http else _SOCKS)(
        proxy_url=httpcore.URL(scheme=proxy.url.raw_scheme, host=proxy.url.raw_host, port=proxy.url.port),
        proxy_auth=proxy.raw_auth, network_backend=backend, ssl_context=context, **options)
    result.paired = paired
    result.destination = destination
    result.expected = expected
    return result
