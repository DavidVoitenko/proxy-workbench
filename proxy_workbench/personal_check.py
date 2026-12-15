"""One explicit private access per request, isolated from public discovery."""
import asyncio
import ipaddress
import json
import socket
from types import SimpleNamespace

import httpx

from . import proxytool as engine, secrets as vaults


def check_config(target, *, status=None, contains=None):
    if not isinstance(target, str) or not 1 <= len(target) <= 2048:
        raise ValueError('target')
    _, host, _ = engine._parse_source_url(target)
    address = engine._source_ip_literal(host)
    if (target != target.strip() or engine._is_blocked_source_hostname(host)
            or (address is not None and engine._is_blocked_source_ip(address))):
        raise ValueError('target')
    args = SimpleNamespace(attempts=1, timeout=8, connect_timeout=4, max_bytes=262144)
    if status is not None and (type(status) is not int or not 200 <= status <= 399):
        raise ValueError('status')
    if contains is not None and (not isinstance(contains, str) or not contains.strip() or len(contains) > 256):
        raise ValueError('body rule')
    rule = dict(url=target, contains=contains)
    if status is not None:
        rule['statuses'] = [status]
    return engine.validate_targets([rule], args)


async def resolve_address(endpoint):
    """Pin one public address only after validating every resolution."""
    if endpoint.is_hostname:
        if engine._is_blocked_source_hostname(endpoint.host):
            raise ValueError('non-public proxy')
        answers = await asyncio.get_running_loop().getaddrinfo(
            endpoint.host, endpoint.port, type=socket.SOCK_STREAM)
        addresses = [info[4][0] for info in answers]
    else:
        addresses = [endpoint.host]
    if not addresses:
        raise socket.gaierror('empty answer')
    for address in addresses:
        if engine._is_blocked_source_ip(address):
            raise ValueError('non-public proxy')
    return addresses[0]


class _PinnedBackend:
    """Keep the original hostname for HTTPS certificate verification."""

    def __init__(self, base, endpoint, address):
        self.base, self.endpoint, self.address = base, endpoint, address

    async def connect_tcp(self, host, port, **kwargs):
        if host != self.endpoint.host or port != self.endpoint.port:
            raise httpx.ConnectError('unexpected proxy destination')
        return await self.base.connect_tcp(host=self.address, port=port, **kwargs)

    async def sleep(self, seconds):
        return await self.base.sleep(seconds)


def private_client(endpoint, address, auth, config):
    proxy = httpx.Proxy(endpoint.canonical, auth=auth,
                        ssl_context=engine.TLS if endpoint.scheme == 'https' else None)
    transport = httpx.AsyncHTTPTransport(verify=engine.TLS, trust_env=False, proxy=proxy, retries=0)
    # HTTPX does not expose a resolver parameter. A transport version
    # without this hook must fail closed instead of resolving again.
    if endpoint.is_hostname:
        pool = transport._pool
        pool._network_backend = _PinnedBackend(pool._network_backend, endpoint, address)
    return httpx.AsyncClient(transport=transport, timeout=engine.request_timeout(config),
                             trust_env=False, follow_redirects=False)


def echo_facts(body, countries):
    """Only an unambiguous HTTPS echo is evidence. Never persist its IP or body."""
    if len(body) > 4096:
        return None, None
    try:
        text = body.decode('utf-8').strip()
        if text.startswith('{'):
            data = json.loads(text, object_pairs_hook=lambda pairs: pairs)
            addresses = [val for key, val in data if key in ('ip', 'origin')]
            if len(addresses) != 1 or not isinstance(addresses[0], str):
                return None, None
            text = addresses[0]
        if '%' in text:
            return None, None
        ip = ipaddress.ip_address(text)
        if not engine._is_blocked_source_ip(ip):
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
                ip = ip.ipv4_mapped
            return (countries.lookup(str(ip)) if countries else None), ip.version
    except (ValueError, RecursionError, TypeError):
        pass
    return None, None


async def check_one(store, access, endpoint, config, limiter, rules, *, countries=None):
    country = family = None

    def observe(body):
        nonlocal country, family
        country, family = echo_facts(body, countries)

    if rules.match(endpoint.canonical):
        return 'blocked', None, None, 'local_denied', 0, None
    try:
        async with asyncio.timeout(config['connect_timeout']):
            address = await resolve_address(endpoint)
        numeric = f'[{address}]' if ':' in address else address
        if rules.match(f'{endpoint.scheme}://{numeric}:{endpoint.port}'):
            return 'blocked', None, None, 'local_denied', 0, None
    except (socket.gaierror, TimeoutError, OSError):
        return 'dns_error', None, None, 'dns_error', 0, None
    except ValueError:
        return 'blocked', None, None, 'local_denied', 0, None
    try:
        with store.resolve(access.id, access_revision=access.access_revision) as resolved:
            def client(proxy, settings):
                if proxy != endpoint.canonical:
                    raise ValueError('unexpected endpoint')
                auth = resolved.auth if access.mode != vaults.MODE_NONE else None
                return private_client(endpoint, address, auth, settings)

            sample = await engine.request_once(endpoint.canonical, config['targets'][0], config,
                                               limiter, client_factory=client,
                                               body_observer=observe if config.get("exit_lookup") else None)
    except vaults.SecretError:
        return 'vault_locked', None, None, 'vault_locked', 0, None
    except engine.MeasurementDeferred:
        reason = ('network_down' if limiter.backoff.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE'
                  else 'target_unavailable')
        return reason, None, None, reason, 0, None
    if sample['ok']:
        status = 'passed'
    elif sample.get('status') == 407 or sample.get('proxy_status') == 407 or sample.get('outcome') == 'proxy_auth':
        status = 'auth_required' if access.mode == vaults.MODE_NONE else 'auth_failed'
    elif sample.get('status') in (429, 503):
        status = 'target_unavailable'
    elif sample.get('outcome') in ('forbidden', 'verification_required'):
        status = 'blocked'
    elif 'Timeout' in (sample.get('error') or ''):
        status = 'timeout'
    else:
        status = 'failed'
    observation = status
    if sample.get('outcome') == 'verification_required':
        observation = 'verification_required'
    elif status == 'failed' and sample.get('error') == 'CONTENT_MISMATCH':
        observation = 'content_mismatch'
    elif status == 'failed' and sample.get('status') is not None:
        observation = 'service_error'
    elif sample.get('error_stage') == 'tcp' and sample.get('error') in ('ConnectError', 'ConnectTimeout'):
        observation = 'proxy_error' if sample['error'] == 'ConnectError' else 'proxy_timeout'
    return status, sample.get('ms'), country, observation, sample.get('bytes') or 0, family
