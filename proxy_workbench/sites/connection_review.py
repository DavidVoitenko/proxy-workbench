"""One owner echo and optional individually approved DNS and IPv6 observations."""
from __future__ import annotations

import asyncio
import ipaddress
import re
import secrets
import threading
import time

import httpx

from . import browser_check
from proxy_workbench.proxies.own import exit_country
from proxy_workbench.proxies.checks.geography import exit_regions
from .regions import qa as region_qa
from proxy_workbench.base import tls
from proxy_workbench.vpn import leaks as vpn_leaks, observe as vpn_observe
from proxy_workbench.vpn.policy import policy as vpn_policy
from .connection_review_frame import issue, serve_frame as serve_frame


class _Refusal(Exception):
    pass


def _check(condition, code='invalid'):
    if not condition:
        raise _Refusal(code)


def _personal(app):
    with app.personal.lock:
        listener = app.personal.listener
        if (not app.personal.closed and listener and not listener._closed
                and getattr(listener, '_udp_associate', None) is None
                and listener.listen_host == '127.0.0.1' and not listener.lan
                and listener.thread.is_alive() and listener.server.is_serving()
                and not listener.revoked and not listener.phone_paused):
            return listener
    return None


def _ports(app):
    """No refresh, probing, listener startup or account identifiers."""
    entries = []
    private = _personal(app)
    if private is not None:
        generation = vars(private).setdefault('_connection_review_id', secrets.token_hex(16))
        entries.append(dict(group=None, name=None, port=private.port, binding=generation,
                            counts=private.gateway._traffic.target_counts()))
    groups = app.group_ports
    if groups is not None:
        for row in groups.active_groups():
            bound = groups.get_listener_binding(row['id'])
            if bound:
                entries.append(dict(group=bound.group_id, name=bound.group_name, port=bound.port,
                                    binding=bound.route_binding,
                                    counts=bound.listener.gateway._traffic.target_counts()))
    return entries


def _route(app, group, binding):
    """Resolve a generation, never a caller-provided port. Recheck at socket handoff."""
    _check(type(binding) is str and re.fullmatch('[a-f0-9]{32}', binding))
    if group is None:
        listener = _personal(app)
        _check(listener is not None and getattr(listener, '_connection_review_id', None) == binding, 'changed')

        def current():
            return _personal(app) is listener
    else:
        _check(type(group) is str and re.fullmatch('[a-f0-9]{16}', group))
        groups = app.group_ports
        bound = groups.get_listener_binding(group) if groups is not None else None
        _check(bound and bound.route_binding == binding, 'changed')
        listener = bound.listener

        def current():
            return app.group_ports is groups and groups.verify_listener_binding(bound)

    port = listener.port

    def verify():
        _check(not getattr(app, '_gateway_closing', False) and current() and listener.port == port, 'changed')

    verify()
    return listener, verify


def _target(url, owner):
    try:
        _check(type(url) is str and url.isascii() and len(url) <= 2048 and '?' not in url, 'target')
        _check(type(owner) is str and owner.isascii() and len(owner) <= 253, 'target')
        host, _, _ = region_qa.validate_echo_url(url)
        domain = browser_check.normalize_domain(host)
        target, _ = browser_check.parse_target_url(url, domain)
        browser_check.validate_ownership(domain, owner)
        _check(vpn_policy._domain(domain) and str(httpx.URL(target)) == target, 'target')
        return target
    except (ValueError, httpx.InvalidURL):
        raise _Refusal('target') from None


async def _get(port, target, verify, limit):
    async def trace(event, info):
        if event.endswith(('.connect_tcp.complete', '.send_request_headers.started')):
            verify()

    proxy = f'http://127.0.0.1:{port}'
    headers = {'Accept': 'application/json, text/plain', 'Accept-Encoding': 'identity',
               'Cache-Control': 'no-store, no-cache'}
    async with asyncio.timeout(10), httpx.AsyncClient(
            proxy=proxy, verify=tls.default_context(), timeout=8, trust_env=False,
            follow_redirects=False) as client:
        verify()
        async with client.stream('GET', target, headers=headers, extensions={'trace': trace}) as response:
            _check(response.status_code == 200 and 'content-range' not in response.headers
                   and response.headers.get('content-encoding', 'identity').lower() == 'identity', 'echo')
            body = bytearray()
            async for chunk in response.aiter_raw():
                _check(len(body) + len(chunk) <= limit, 'echo')
                body.extend(chunk)
    verify()
    return bytes(body)


async def _echo(port, target, verify):
    body = await _get(port, target, verify, region_qa.MAX_BODY)
    address = ipaddress.ip_address(region_qa.parse_echo(body))
    _check(vpn_policy._public(address), 'echo')
    return address


async def _port_observation(port, origin, salt, verify):
    # This name is never resolved by the tab or the direct IPv6 collector.
    challenge = secrets.token_hex(16)
    target = f'https://pwb-{challenge}.{origin[8:]}{vpn_observe._REVIEW}/{salt}/{challenge}'
    body = await _get(port, target, verify, vpn_observe._LIMIT)
    doc = vpn_leaks._decode(body)
    _check(type(doc) is dict and doc.keys() == {'challenge', 'family', 'ip', 'dns'}
           and doc['challenge'] == challenge and type(doc['family']) is int
           and doc['family'] in (4, 6), 'echo')
    address = vpn_observe._public(doc['ip'], f"ipv{doc['family']}")
    dns = doc['dns']
    if not (type(dns) is list and len(dns) <= vpn_leaks.MAX_ADDRESSES
            and all(type(value) is str and re.fullmatch('[a-f0-9]{64}', value) for value in dns)):
        dns = []
    return ipaddress.ip_address(address), sorted(set(dns))


def _evidence(files):
    """Independent owner captures. Never reinterpret the gateway's counters as DNS evidence."""
    if files is None:
        return None
    _check(type(files) is dict and files.keys() == {'before', 'after', 'policy'}, 'evidence')
    try:
        raw = {}
        for key, text in files.items():
            _check(type(text) is str and 0 < len(text) <= vpn_leaks.MAX_BYTES, 'evidence')
            raw[key] = text.encode('utf-8')
        policy = vpn_leaks.observation_policy(raw['policy'])
        report = vpn_leaks.evaluate_pair(raw['before'], raw['after'], raw['policy'])
        _check(report.get('address_kind') == 'public_only' and time.time() < policy['valid_until'], 'evidence')
        after = vpn_leaks._decode(raw['after'])['channels']
        addresses = set()
        for family in ('ipv4', 'ipv6'):
            addresses.update(vpn_leaks._sample(after.get(family), 'after', family)[1])
        return policy['valid_until'], addresses, report['checks']
    except (ValueError, TypeError, KeyError, RecursionError):
        raise _Refusal('evidence') from None


def _channels(pair, address):
    result = dict(dns=None, ipv6=None, state='missing')
    if pair is None:
        return result
    until, addresses, checks = pair
    if time.time() >= until or address not in addresses:
        return dict(result, state='unmatched')
    result.update(state='paired', valid_until=until)
    for channel in ('dns', 'ipv6'):
        row = checks[channel]
        if row['after_count']:
            result[channel] = {key: row[key] for key in ('verdict', 'before_count', 'after_count', 'outside_count')}
    return result


def _region(data, address, tab):
    source = exit_country.ExitCountries(data).lookup(str(address))
    country = source.country
    zone = 'unknown'
    # Countries with several zones must not be reduced to the first capital.
    for expected in exit_regions._load().get(country, ())[1:]:
        review = vpn_leaks.evaluate_timezone(dict(tab, consent=True, expected=expected))
        if review['verdict'] not in ('match', 'mismatch'):
            zone = 'unknown'
            break
        zone = review['verdict']
        if zone == 'match':
            break
    return dict(country=country, source=source.status, timezone=zone,
                locale=exit_regions.describe(country)['exit_language'])


def _capture(app, payload):
    keys = {'action', 'group', 'binding', 'consent', 'url', 'owner', 'tab', 'evidence'}
    _check(payload.keys() in (keys, keys | {'dns_consent', 'ipv6_consent'}))
    _check(payload['consent'] is True, 'consent')
    dns, ipv6 = payload.get('dns_consent', False), payload.get('ipv6_consent', False)
    _check(type(dns) is bool and type(ipv6) is bool, 'consent')
    target = _target(payload['url'], payload['owner'])
    if dns or ipv6:
        # A single canonical origin, no caller-selected path or destination port.
        origin = target.removesuffix('/')
        try:
            host, _ = vpn_observe._origin(origin)
        except ValueError:
            raise _Refusal('origin') from None
        _check(origin == 'https://' + host and host == payload['owner'], 'origin')
    tab = payload['tab']
    _check(type(tab) is dict and tab.keys() == {'observed', 'captured_at', 'offset_minutes'})
    _check(type(tab['captured_at']) is int and abs(time.time() - tab['captured_at']) <= 60
           and type(tab['observed']) is str and len(tab['observed']) <= 128
           and type(tab['offset_minutes']) is int and -840 <= tab['offset_minutes'] <= 840)
    pair = _evidence(payload['evidence'])
    listener, verify = _route(app, payload['group'], payload['binding'])
    # The control request itself should not dilute the client's IP literal count.
    counts = listener.gateway._traffic.target_counts()
    salt = secrets.token_hex(16)
    resolvers = []
    try:
        if dns:
            address, resolvers = asyncio.run(_port_observation(listener.port, origin, salt, verify))
        else:
            address = asyncio.run(_echo(listener.port, target, verify))
    except (httpx.HTTPError, OSError, region_qa.EchoFailure, ValueError, RecursionError, _Refusal) as exc:
        if isinstance(exc, _Refusal) and exc.args[0] != 'echo':
            raise
        if not (dns or ipv6):
            raise _Refusal('echo') from None
        # Independent tab or device evidence can still expose a direct path.
        address = None
    verify()
    # ICE candidates never leave this tab. The random prefix limits reuse of
    # comparisons between captures. The digest is still private information.
    result = dict(ok=True, counts=counts, exit=None, region=None)
    if address is not None:
        result['region'] = _region(app.data, address, tab)
        result['exit'] = dict(family=address.version, salt=salt, digest=vpn_observe._digest(salt, address))
    if dns or ipv6:
        direct = vpn_observe.direct_ipv6(origin, verify) if ipv6 else None
        verify()
        result['live'] = dict(dns=resolvers if dns else None, ipv6=ipv6,
                              direct=vpn_observe._digest(salt, direct) if direct else None,
                              frame=issue(app, origin, salt, dns, ipv6, verify))
    result['channels'] = _channels(pair, address)
    verify()
    return result


def handler(app, payload) -> dict:
    """Authenticated local GUI only. Never return the observed IP, owner URL or raw exception."""
    try:
        _check(type(payload) is dict)
        if payload.get('action') in ('risk-page', 'risk-self', 'risk-exit', 'risk-pause', 'risk-pause-page'):
            from proxy_workbench.gateway import exit_screen
            screen = vars(app).setdefault('_exit_screen', exit_screen.for_folder(app.data))
            return screen.check(app, payload)
        if payload == {'action': 'ports'}:
            return dict(ok=True, ports=_ports(app))
        _check(payload.get('action') == 'capture')
        lock = vars(app).setdefault('_connection_review_lock', threading.Lock())
        _check(lock.acquire(blocking=False), 'busy')
        try:
            return _capture(app, payload)
        finally:
            lock.release()
    except _Refusal as exc:
        return dict(ok=False, code=exc.args[0])
    except Exception:
        return dict(ok=False, code='unavailable')
