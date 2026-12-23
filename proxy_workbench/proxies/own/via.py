"""One scoped connection through a checked private HTTPS access, with no direct fallback."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
import ipaddress
import time
from urllib.parse import urlsplit

import httpx

from proxy_workbench.base import browser_origin, private_dial as personal_dial, secrets as vaults
from proxy_workbench.gateway import server as gateway
from ..checks import engine
from proxy_workbench.vpn import sensitive as vpn_sensitive
from .desk import PersonalError


@dataclass(repr=False)
class PersonalRoute:
    host: str
    exit_id: str
    exit: vaults.Endpoint
    expires: date | None
    stage: str = 'entry'

    def allowed(self, host, port, forward, rules):
        return (not forward and host == self.host and port == 443
                and (not self.expires or self.expires >= date.today())
                and not rules.match(self.exit.canonical) and not rules.match('https://' + self.host + ':443'))

    async def connect(self, first, address, auth):
        # The second proxy is an approved numerical address, never a local
        # DNS lookup or a second TCP dial by Workbench. Only the first
        # HTTPS proxy receives credentials. Both handshakes share a deadline.
        # An entry hostname can change after review or resolve to the exit.
        # Reject the whole pair, including an alternate address, before dialing.
        addresses = address.pair if isinstance(address, personal_dial.Route) else (address,)
        for value in addresses:
            ip = ipaddress.ip_address(value)
            if str(getattr(ip, 'ipv4_mapped', None) or ip) == self.exit.host:
                raise gateway.UpstreamError('NO_PROXIES')
        reader, writer = await gateway.open_tunnel(
            first, self.exit.host, self.exit.port, ssl_context=engine.TLS,
            credentials=auth, connect_address=address)
        try:
            self.stage = 'exit'
            authority = self.host + ':443'
            writer.write(f'CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n\r\n'.encode('ascii'))
            await writer.drain()
            if gateway.http_status(await gateway.read_head(reader)) != 200:
                raise gateway.UpstreamError('CONNECT_REFUSED')
            self.stage = 'service'
            return (reader, writer), None
        except BaseException:
            writer.close()
            raise


def _plan(desk, body):
    fields = {'ids', 'expected_accesses', 'host', 'confirm', 'confirm_owned', 'keep_open'}
    if (set(body) != fields or type(body['ids']) is not list or len(body['ids']) != 2
            or type(body['keep_open']) is not bool):
        raise PersonalError('invalid_request')
    if body['confirm'] is not True or body['confirm_owned'] is not True:
        raise PersonalError('confirmation_required')
    first, second = desk._selected(body)
    if (not first['auth'] or first['status'] != 'passed' or first['over_limit']
            or not first['proxy'].startswith('https://') or not first['checked_at']
            or not 0 <= time.time() - first['checked_at'] < 900
            or first['storage'] != second['storage'] or second['auth'] or second.get('managed')
            or second['status'] in ('expired', 'delete_pending', 'unavailable', 'blocked')
            or second['limit_mb'] or (second.get('history') or {}).get('quarantined')):
        raise PersonalError('via_invalid')
    host = body['host']
    sites = (first.get('history') or {}).get('sites') or []
    if (type(host) is not str or not sites or sites[0]['checked_at'] != first['checked_at'] or sites[0]['status'] != 'passed'
            or sites[0]['origin'] != 'https://' + host
            or len(sites) > 1 and sites[1]['checked_at'] == first['checked_at']):
        raise PersonalError('via_invalid')
    try:
        if (vpn_sensitive._name(host) != host or vpn_sensitive.matches(host)
                or engine._is_blocked_source_hostname(host)):
            raise ValueError
        endpoint = vaults.parse_endpoint(second['proxy'], normalizer=engine.normalize_custom)
        if (endpoint.scheme != 'http' or endpoint.host == urlsplit(first['proxy']).hostname
                or not browser_origin.public_ipv4(endpoint.host)):
            raise ValueError
    except (ValueError, UnicodeError):
        raise PersonalError('via_invalid') from None
    if desk._access(desk._store(second['storage']), second).mode != vaults.MODE_NONE:
        raise PersonalError('via_invalid')
    rules = engine.load_local_denylist(desk.path.parent)
    route = PersonalRoute(host, second['id'], endpoint,
                          date.fromisoformat(second['expires']) if second['expires'] else None)
    if rules.error or not route.allowed(host, 443, False, rules):
        raise PersonalError('blocked')
    return first, route


async def _probe(listener, host):
    proxy = httpx.Proxy(f'http://127.0.0.1:{listener.port}', auth=('workbench', listener.token))
    async with asyncio.timeout(14):
        async with httpx.AsyncClient(proxy=proxy, trust_env=False, verify=engine.TLS,
                                     follow_redirects=False, timeout=10) as client:
            reply = await client.head('https://' + host + '/')
            return reply.status_code


def check(desk, body):
    # The local password is not released until a verified service response.
    # Do not keep the SQLite lock during a potentially slow network operation.
    with desk.lock:
        if desk.closed or desk.listener or desk.running or desk.sync.busy:
            raise PersonalError('busy')
        first, route = _plan(desk, body)
        desk._open_listener([first], {'confirm': True}, protected=True, via=route)
        listener = desk.listener
    keep = False
    try:
        try:
            status = asyncio.run(_probe(listener, route.host))
        except (httpx.HTTPError, OSError):
            return dict(passed=False, stage=route.stage)
        if not 200 <= status <= 299:
            return dict(passed=False, stage='service', http_status=status)
        result = dict(passed=True, http_status=status)
        if body['keep_open']:
            with desk.lock:
                if desk.listener is not listener or not listener.thread.is_alive():
                    raise PersonalError('unavailable')
                result.update(port=listener.port, password=listener.token)
                keep = True
        return result
    finally:
        if not keep:
            with desk.lock:
                if desk.listener is listener:
                    try:
                        desk._close_listener()
                    finally:
                        desk._save_file()
