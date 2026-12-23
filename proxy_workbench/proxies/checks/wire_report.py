"""Small protocol observations for a single Workbench HTTP check.

The client owns all I/O. No extra reads, extra writes, packet copies, global
hooks or changes to the admission verdict. Only fresh, single-use clients
created for a check can participate.
"""
from __future__ import annotations

import hashlib
import ssl

from . import probes


_GREETINGS = ((5, 1, 0), (5, 1, 2), (5, 2, 0, 2), (5, 2, 2, 0))
_VERSIONS = {b'HTTP/1.0': 'HTTP/1.0', b'HTTP/1.1': 'HTTP/1.1'}


def _octets(value, choices):
    return (type(value) is list and len(value) <= 4 and all(type(n) is int for n in value)
            and tuple(value) in choices)


def clean(value, scheme, target_scheme):
    """Rebuild a closed, ordered prefix even when reading an untrusted JSON file."""
    if type(value) is not dict:
        return {}
    if scheme in ('http', 'https') and target_scheme == 'https' and value.get('connect') is True:
        result = {'connect': True}
        status = value.get('status')
        if type(status) is int and 200 <= status <= 599:
            result['status'] = status
            if value.get('version') in ('HTTP/1.0', 'HTTP/1.1'):
                result['version'] = value['version']
        return result
    hello = value.get('hello')
    if scheme not in ('socks5', 'socks5h') or not _octets(hello, _GREETINGS):
        return {}
    result = {'hello': hello.copy()}
    selection = value.get('selection')
    if not _octets(selection, ((5, 0), (5, 2), (5, 255))):
        return result
    result['selection'] = selection.copy()
    if selection[1] not in hello[2:] or not _octets(value.get('command'), ((5, 1),)):
        return result
    result['command'] = [5, 1]
    reply = value.get('reply')
    if _octets(reply, ((5, n) for n in range(9))):
        result['reply'] = reply.copy()
    return result


class _SocksStream:
    """Observe only the fixed fields of HTTPcore's SOCKS5 setup.

    An unexpected boundary stops observation. In particular, never try to
    resynchronize on application bytes, inspect an authentication exchange,
    retain the address suffix or measure the size of a credential.
    """

    def __init__(self, base, result):
        self.base = base
        self.result = result
        self.phase = 'hello'

    def __getattr__(self, name):
        return getattr(self.base, name)

    async def write(self, buffer, timeout=None):
        await self.base.write(buffer, timeout=timeout)
        phase, self.phase = self.phase, None
        if phase == 'hello' and len(buffer) in (3, 4) and tuple(buffer) in _GREETINGS:
            self.result['wire'] = {'hello': list(buffer)}
            self.phase = 'selection'
        elif phase == 'skip_write':
            self.phase = 'skip_read'
        elif phase == 'command' and len(buffer) >= 4 and buffer[0] == 5 and buffer[1] == 1:
            self.result['wire']['command'] = [buffer[0], buffer[1]]
            self.phase = 'reply'

    async def read(self, max_bytes, timeout=None):
        data = await self.base.read(max_bytes, timeout=timeout)
        phase, self.phase = self.phase, None
        if phase == 'selection' and len(data) == 2 and data[0] == 5 and data[1] in (0, 2, 255):
            wire = self.result['wire']
            wire['selection'] = [data[0], data[1]]
            if data[1] in wire['hello'][2:]:
                self.phase = 'skip_write' if data[1] == 2 else 'command'
        elif phase == 'skip_read':
            self.phase = 'command'
        elif (phase == 'reply' and len(data) >= 4 and data[0] == 5 and data[1] <= 8
              and data[2] == 0 and data[3] in (1, 3, 4)):
            self.result['wire']['reply'] = [data[0], data[1]]
        return data


class _SocksBackend:
    def __init__(self, base, result):
        self.base, self.result = base, result

    def __getattr__(self, name):
        return getattr(self.base, name)

    async def connect_tcp(self, *args, **kwargs):
        stream = await self.base.connect_tcp(*args, **kwargs)
        return _SocksStream(stream, self.result)


def tls_binding(proxy, url):
    """Tie an internal observation to its exact route, without a second copy of the URL."""
    return hashlib.sha256(f'{proxy}\0{url}'.encode()).hexdigest()


def post_tls_binding(proxy, url):
    # A certificate observed on a GET through the same endpoint cannot
    # stand in for the service that answered a separately authorized POST.
    return tls_binding('POST\0' + proxy, url)


def watch(client, proxy, target, result):
    """Install on the current check only, preserving pacing, pinning and CA hooks."""
    import httpcore
    import httpx

    if not isinstance(client, httpx.AsyncClient):
        return
    scheme = proxy.partition('://')[0].lower()
    tunnel = scheme in ('http', 'https') and target['url'].lower().startswith('https://')

    async def observe_tls(response):
        # The response stream is the inner connection to the service. In
        # particular, a successful CONNECT is not a response on this stream.
        result.pop('tls_verified', None)
        result.pop('tls_binding', None)
        try:
            url = response.request.url
            method = response.request.method
            if (response.status_code != 200 or url.scheme != 'https' or method not in ('GET', 'POST')
                    or result.get('headers_sent') is not True or url != httpx.URL(target['url'])):
                return
            if method == 'POST':
                headers = response.request.headers
                if (target.get('method') != method or target.get('own') is not True or target.get('scope') != 'trusted'
                        or 'body' in target or 'auth' in target or target.get('body_bytes', 0) != 0
                        or target.get('auth_configured', False) is not False
                        or headers.get_list('content-length') != ['0']
                        or any(name in headers for name in ('transfer-encoding', 'authorization',
                                                            'proxy-authorization', 'cookie'))):
                    return
            peer = response.extensions['network_stream'].get_extra_info('ssl_object')
            if (isinstance(peer, (ssl.SSLObject, ssl.SSLSocket))
                    and peer.context.verify_mode == ssl.CERT_REQUIRED and peer.context.check_hostname
                    and peer.server_hostname == url.raw_host.decode('ascii') and peer.getpeercert()):
                binding = post_tls_binding if method == 'POST' else tls_binding
                result.update(tls_verified=True, tls_binding=binding(proxy, target['url']))
        except (AttributeError, KeyError, TypeError, ValueError, OSError, NotImplementedError):
            # An unsupported transport provides no proof. Do not change its verdict.
            return

    async def prepare(request):
        if scheme in ('socks5', 'socks5h'):
            # HTTPX has no SOCKS field event. Wrap only its SOCKS backend,
            # leaving a direct, injected or unsupported transport unchanged.
            select = getattr(client, '_transport_for_url', None)
            pool = getattr(select(request.url), '_pool', None) if callable(select) else None
            if (isinstance(pool, getattr(httpcore, 'AsyncSOCKSProxy', ()))
                    and getattr(pool, '_network_backend', None) is not None):
                pool._network_backend = _SocksBackend(pool._network_backend, result)
        previous = request.extensions.get('trace')
        pending = None
        awaiting_connect = False
        negotiating = None

        async def trace(event, info):
            nonlocal pending, awaiting_connect, negotiating
            # Until SOCKS setup succeeds, HTTPcore has no HTTP connection
            # for the pool to close. Release this request's own stream on
            # refusal, timeout or cancellation, retaining the original error.
            if event.endswith('.setup_socks5_connection.started'):
                stream = info.get('stream')
                negotiating = stream if isinstance(stream, _SocksStream) else None
            elif event.endswith('.setup_socks5_connection.complete'):
                negotiating = None
            elif negotiating is not None and event.endswith('.setup_socks5_connection.failed'):
                stream, negotiating = negotiating, None
                try:
                    await stream.aclose()
                except Exception:
                    pass
            if previous is not None:
                await previous(event, info)
            if event == 'http11.send_request_headers.started':
                pending = getattr(info.get('request'), 'method', None)
            elif event == 'http11.send_request_headers.complete':
                awaiting_connect = tunnel and pending == b'CONNECT'
                if awaiting_connect:
                    result['wire'] = {'connect': True}
                elif request.method in probes.METHODS and pending == request.method.encode('ascii'):
                    result['method'] = request.method
                    result['headers_sent'] = True
                pending = None
            elif awaiting_connect and event == 'http11.receive_response_headers.complete':
                awaiting_connect = False
                reply = info.get('return_value')
                if (type(reply) is tuple and len(reply) >= 2 and type(reply[1]) is int
                        and 200 <= reply[1] <= 599):
                    result['wire']['status'] = reply[1]
                    if type(reply[0]) is bytes and reply[0] in _VERSIONS:
                        result['wire']['version'] = _VERSIONS[reply[0]]

        request.extensions['trace'] = trace

    client.event_hooks['request'].append(prepare)
    if scheme in ('http', 'https', 'socks5') and '@' not in proxy and target['url'].lower().startswith('https://'):
        client.event_hooks['response'].append(observe_tls)


def judge_fields(response, usage, baseline):
    """No echo body, URL, address, reason phrase or header names."""
    fields = {'baseline': bool(baseline)}
    status = getattr(response, 'status_code', None)
    if type(status) is int and 100 <= status <= 599:
        fields['status'] = status
        if type(usage.get('bytes')) is int and 0 <= usage['bytes'] <= 262144:
            fields['bytes'] = usage['bytes']
    return fields


def private_sample(sample, scheme, target_scheme):
    """Same code allowlist as direct CLI attempts. Never serialize the raw sample."""
    from proxy_workbench.base import http_outcomes

    if type(sample) is not dict or type(sample.get('ok')) is not bool:
        return None
    item, = http_outcomes.direct_attempt_details([dict(sample, target=0, attempt=1)])
    # The direct CLI only needs a single refusal. Keep separate CONNECT
    # evidence here so re-reading a lesson cannot erase a contradiction.
    status = sample.get('proxy_status')
    if type(status) is int and 200 <= status <= 599:
        item['proxy_status'] = status
    if sample.get('method') in ('GET', 'HEAD', 'POST'):
        item['method'] = sample['method']
        if sample.get('headers_sent') is True:
            item['headers_sent'] = True
    if sample.get('reference_status') in ('matched', 'changed', 'unverified'):
        item['reference_status'] = sample['reference_status']
    if sample.get('budget_limited') is True:
        item['budget_limited'] = True
    if wire := clean(sample.get('wire'), scheme, target_scheme):
        item['wire'] = wire
    return item
