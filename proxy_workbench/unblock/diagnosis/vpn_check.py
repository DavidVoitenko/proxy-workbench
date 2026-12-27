"""A single consent covers one observation on the current route. Never obtain a direct baseline."""
from __future__ import annotations

import asyncio
import ipaddress
import json
from pathlib import Path
import ssl
import stat
from types import SimpleNamespace
from urllib.parse import urlsplit
from urllib.request import getproxies

import httpx

from proxy_workbench.base import local_files, maintenance
from proxy_workbench.base.route_policy import unique_fields
from proxy_workbench.network import line_check
from proxy_workbench.network.corporate.pac import _read_local_bytes
from proxy_workbench.proxies.checks.probe_http import _read_probe_body
from ..nodes.model import UnblockError
from . import trust
from .diagnose_net import _context, _tls_outcome

# Two trace services, one fallback, a DNS test with six names and at most two trust checks.
_REQUESTS = 13
_BODY = 8192
_TOTAL_BYTES = 1_000_000
_CHANNELS = ('ipv4', 'ipv6', 'dns')


def _public(value, channel):
    if type(value) is not str or len(value) > 45 or '%' in value:
        return None
    ip = line_check.public(value)
    if not ip or channel != 'dns' and ipaddress.ip_address(ip).version != int(channel[-1]):
        return None
    return ip


def baseline(data):
    if type(data) is not dict or data.keys() - set(_CHANNELS):
        raise UnblockError('invalid_request')
    result = {}
    for channel in _CHANNELS:
        values = data.get(channel, [])
        if type(values) is not list or len(values) > 32:
            raise UnblockError('invalid_request')
        result[channel] = {_public(value, channel) for value in values}
        if None in result[channel]:
            raise UnblockError('invalid_request')
    return result


def read_json(path, limit):
    raw = _read_local_bytes(Path(path).absolute(), 'diagnosis', limit=limit)
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_fields)


def _saved(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return {}
    value = read_json(path, 1024 * 1024)
    if type(value) is not dict:
        raise ValueError
    return value


def check_system(data, *, before, show):
    """Keep the CLI on an idle profile. Opening the service could start network recovery."""
    from ..service.promise import Promise, WISHES

    try:
        folder = Path(data).absolute() / 'unblock'
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock = local_files.local_path(folder / 'service.lock')
        try:
            if not stat.S_ISREG(lock.lstat().st_mode):
                raise ValueError
        except FileNotFoundError:
            pass
        with maintenance.exclusive_lock(lock):
            saved = _saved(folder / 'service.json')
            options = saved.get('options', {})
            if type(options) is not dict or any(type(options.get(k, v)) is not type(v) for k, v in WISHES.items()):
                raise ValueError
            promise = Promise(SimpleNamespace(private=saved))
            if promise.closed_wish():
                raise UnblockError('address_visible')
            if not promise.disconnected or saved.get('resume') or _saved(folder / 'running.json').get('system_proxy'):
                raise UnblockError('busy')
            return asyncio.run(check(agree=True, before=before, show=show))
    except (maintenance.DataBusy, OSError, ValueError, RecursionError):
        raise UnblockError('busy') from None


def _verification(error):
    seen = set()
    for _ in range(16):
        if error is None or id(error) in seen:
            return None
        seen.add(id(error))
        if isinstance(error, ssl.SSLCertVerificationError):
            return _tls_outcome(error)
        error = error.__cause__ if error.__cause__ is not None else error.__context__
    return None


class _Questions:
    """Bound the existing line checks, including their fallback and DNS requests."""

    def __init__(self, client, guard):
        self.client, self.guard = client, guard
        self.left = _REQUESTS
        self.bytes = 0
        self.aborted = None
        self.tls = {}
        self.retry = {}

    def _guard(self):
        if self.aborted is not None:
            raise self.aborted
        try:
            self.guard()
        except UnblockError as exc:
            self.aborted = exc
            raise

    async def get(self, url, *, system=None):
        self._guard()
        if self.left <= 0 or self.bytes >= _TOTAL_BYTES:
            raise ValueError
        self.left -= 1
        host = urlsplit(url).hostname or ''
        # The random names exist only to trigger DNS. Their certificates are expected to fail.
        lookup = host.endswith('.' + line_check.NAMES)
        method = 'HEAD' if lookup or system is not None else 'GET'
        try:
            async with (system or self.client).stream(method, url) as response:
                if not lookup and system is None:
                    self.tls.setdefault(host, 'ok')
                if method == 'HEAD':
                    return
                if response.status_code != 200 or response.headers.get('content-encoding', 'identity') != 'identity':
                    raise ValueError
                allowance = min(_BODY, _TOTAL_BYTES - self.bytes)
                if allowance <= 0:
                    raise ValueError
                body = await _read_probe_body(response, dict(max_bytes=allowance), chunks=response.aiter_raw())
                self.bytes += len(body)
                # The ID response can trigger system DNS without another call to get().
                self._guard()
                return SimpleNamespace(status_code=200, text=body.decode('utf-8'))
        except httpx.ConnectError as error:
            if not lookup and system is None and (issue := _verification(error)):
                self.tls[host] = issue
                if issue == 'untrusted':
                    # Group by independent destination so retries match certificate_issue().
                    group = 'names' if host == line_check.NAMES else 'cloud'
                    self.retry.setdefault(group, (host, url))
            raise

    async def certificate(self, proxy):
        local = set()
        if self.retry:
            async with _client(proxy, 'system') as system:
                for group, (_, url) in list(self.retry.items()):
                    try:
                        await self.get(url, system=system)
                    except UnblockError:
                        raise
                    except (httpx.HTTPError, OSError, ValueError):
                        continue
                    local.add(group)
        # The two Cloudflare addresses are a single control for a bad clock or a foreign root.
        outcomes = [self.tls.get(line_check.NAMES)]
        cloud = [value for host, value in self.tls.items() if host != line_check.NAMES]
        outcomes.extend([next(word for word in ('mismatch', 'untrusted', 'expired', 'ok') if word in cloud)] if cloud else [])
        issue = trust.certificate_issue(outcomes, local=bool(local) and local == set(self.retry))
        if issue:
            return dict(state=issue, advice=trust.certificate_advice(issue))
        return dict(state='verified' if len(outcomes) == 2 and all(outcomes) else 'unknown')


def _client(proxy, trust_store):
    # Keep HTTPX's proxy discovery on a system VPN. A Workbench route is pinned to its local port.
    return httpx.AsyncClient(proxy=proxy, verify=_context(trust_store), timeout=4, follow_redirects=False,
                             headers={'Accept-Encoding': 'identity'}, limits=httpx.Limits(max_connections=6))


async def check(*, agree=False, before=None, show=False, proxy=None, guard=lambda: None):
    if agree is not True:
        raise UnblockError('consent_required')
    prior = baseline({} if before is None else before)
    guard()
    try:
        async with asyncio.timeout(20), _client(proxy, 'public') as client:
            way = _Questions(client, guard)
            way.vpn_dns = line_check.guard_check.for_proxy(proxy)
            system = not proxy and not {'https', 'all'} & getproxies().keys()
            four, six, rows = await asyncio.gather(
                line_check.seen(way), line_check.seen(way, line_check.TRACE6),
                line_check.lookups(way, system, guard=way._guard))
            if way.aborted is not None:
                raise way.aborted
            guard()
            certificate = await way.certificate(proxy)
            if way.aborted is not None:
                raise way.aborted
    except UnblockError:
        raise
    except (httpx.HTTPError, TimeoutError, OSError, ValueError, ImportError):
        raise UnblockError('check_failed') from None
    guard()
    found = dict(ipv4=[], ipv6=[], dns=[])
    for channel, (address, _) in zip(_CHANNELS, (four, six)):
        if address and not address.warp and (ip := _public(str(address), channel)):
            found[channel].append(ip)
    found['dns'] = sorted({ip for row in (rows or []) if (ip := _public(row['address'], 'dns'))})
    report = dict(certificate=certificate, route='workbench' if proxy else 'system')
    for channel, values in found.items():
        report[channel] = ('unknown' if not values else 'observed' if not prior[channel] else
                           'same' if prior[channel].intersection(values) else 'different')
    if show:
        found['dns'] = found['dns'][:32]
        report['observed'] = found
    return report
