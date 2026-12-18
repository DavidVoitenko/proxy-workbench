"""HTTPS health checks on an owned service via a private Workbench port."""
import asyncio
import hashlib
import json
import os
import re
import socket
from contextlib import asynccontextmanager
from http.client import HTTPConnection, HTTPException
from uuid import uuid4

import httpx
from crawlee import ConcurrencySettings
from crawlee.crawlers import BasicCrawler
from crawlee.proxy_configuration import ProxyConfiguration
from crawlee.storage_clients import MemoryStorageClient
from crawlee.storages import RequestQueue

from proxy_workbench.clients import check_gateway


def _validate(owner_host):
    if (type(owner_host) is not str or len(owner_host) > 253
            or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', owner_host)):
        raise ValueError('Specify your test service DNS name')
    if os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'):
        raise ValueError('This monitor requires a passwordless private gateway')


def _post(port, token, path, payload):
    """Only direct loopback requests to Desktop. Never return error text."""
    conn = HTTPConnection('127.0.0.1', port, timeout=3)
    credential = 'X-Workbench-Fetch-Token' if path == '/api/fetch' else 'X-Workbench-Token'
    try:
        conn.set_debuglevel(0)
        conn.request('POST', path, json.dumps(payload), headers={
            'Content-Type': 'application/json', credential: token,
        })
        with conn.getresponse() as response:
            if response.status == 200:
                data = response.read(65537)
                if len(data) <= 65536:
                    result = json.loads(data)
                    if isinstance(result, dict):
                        return result
    except (HTTPException, OSError, ValueError, RecursionError):
        pass
    finally:
        conn.close()
    raise RuntimeError('Desktop API unavailable')


async def report_refusal(*, api_port: int, fetch_token: str, delivery: dict,
                         refused: bool | None = None, body: bytes | None = None,
                         denial_sha256: str | None = None) -> dict | None:
    """Report one saved owner delivery on explicit refusal or an exact body match."""
    if (type(api_port) is not int or not 1 <= api_port <= 65535
            or type(fetch_token) is not str or not re.fullmatch('pwb_fetch_[a-f0-9]{64}', fetch_token)):
        raise ValueError('Specify the Desktop API port and scoped fetch token')
    payload = delivery.copy() if type(delivery) is dict else {}
    if payload.keys() == {'receipt'}:
        key = payload['receipt']
    elif (payload.keys() == {'client_session', 'delivery_id'}
          and type(payload['delivery_id']) is str and re.fullmatch('[a-f0-9]{32}', payload['delivery_id'])):
        key = payload['client_session']
    else:
        raise ValueError('Specify one saved delivery or receipt')
    if type(key) is not str or not re.fullmatch('[a-f0-9]{64}', key):
        raise ValueError('Specify one saved delivery or receipt')

    if (refused is None and type(body) is bytes and body
            and type(denial_sha256) is str and re.fullmatch('[a-f0-9]{64}', denial_sha256)):
        refused = hashlib.sha256(body).hexdigest() == denial_sha256
    elif type(refused) is not bool or body is not None or denial_sha256 is not None:
        raise ValueError('Provide a refusal decision or response bytes and a known denial digest')
    if not refused:
        return None
    payload.update(feedback='refused', pause_upstream=True)
    reply = await asyncio.to_thread(_post, api_port, fetch_token, '/api/fetch', payload)
    if (reply.keys() != {'paused', 'scope', 'retry_after'} or reply['paused'] is not True
            or reply['scope'] != 'endpoint_service' or type(reply['retry_after']) is not int
            or not 0 < reply['retry_after'] <= 2**53 - 1):
        raise RuntimeError('Desktop did not confirm a pause')
    return reply


def _validate_session(owner_host, max_checks):
    if type(max_checks) is not int or not 1 <= max_checks <= 50:
        raise ValueError('Specify 1 to 50 checks')
    _validate(owner_host)


def _desktop_route(api_port, api_token, access_id, owner_host):
    if (type(api_port) is not int or not 1 <= api_port <= 65535
            or type(api_token) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{43}', api_token)
            or type(access_id) is not str or not re.fullmatch(r'acc_[0-9a-f]{24}', access_id)):
        raise ValueError('Specify the Desktop API session and personal access ID')

    def approved_route():
        profile = _post(api_port, api_token, '/api/developer-export',
                        {'tool': 'browser-use', 'gateway': 'personal'})
        port = profile.get('port')
        if (profile.get('tool') != 'browser-use' or profile.get('gateway') != 'personal'
                or profile.get('approved') != [owner_host]
                or type(port) is not int or not 1 <= port <= 65535 or port == api_port):
            raise RuntimeError('Personal route unavailable')
        listener = _post(api_port, api_token, '/api/personal/listener-status', {}).get('listener')
        if (not isinstance(listener, dict) or listener.get('id') != access_id
                or listener.get('url') != f'http://127.0.0.1:{port}'
                or listener.get('device_metered') is not True or listener.get('device_revoked', False) is not False):
            raise RuntimeError('Personal route unavailable')
        limits = {}
        for key in ('device_budget', 'budget', 'provider_budget', 'account_budget'):
            if key not in listener:
                continue
            budget = listener[key]
            if (not isinstance(budget, dict) or budget.get('exhausted') is not False
                    or type(budget.get('remaining_bytes')) is not int or type(budget.get('limit_bytes')) is not int
                    or not 0 < budget['remaining_bytes'] <= budget['limit_bytes']):
                raise RuntimeError('Personal route unavailable')
            limits[key] = budget['limit_bytes']
        return port, limits

    return approved_route


@asynccontextmanager
async def _pinned_session(approved_route, initial, owner_host, max_checks):
    async def verify():
        if await asyncio.to_thread(approved_route) != initial:
            raise RuntimeError('Gateway changed')

    async with _checks(initial[0], owner_host, max_checks, verify) as check:
        yield check


@asynccontextmanager
async def desktop_session(*, api_port: int, api_token: str, access_id: str, owner_host: str, max_checks: int):
    """Yield a sequential check() pinned to a single personal access and Crawlee session."""
    _validate_session(owner_host, max_checks)
    route = _desktop_route(api_port, api_token, access_id, owner_host)
    initial = await asyncio.to_thread(route)
    async with _pinned_session(route, initial, owner_host, max_checks) as check:
        yield check


def _listening(port):
    # No HTTP request, credentials or target name. Only a refused TCP connect can skip a tier.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(2)
        try:
            probe.connect(('127.0.0.1', port))
        except ConnectionRefusedError:
            return False
        except OSError:
            raise RuntimeError('Private gateway unavailable') from None
    return True


async def _approved_tier(*, tiers, owner_host, max_checks, paid_limit_bytes):
    _validate_session(owner_host, max_checks)
    if type(tiers) not in (dict, list, tuple) or not 1 <= len(tiers) <= 3:
        raise ValueError('Specify 1 to 3 approved Desktop tiers')
    if type(tiers) is dict:
        labels = [label for label in ('free', 'owned', 'paid') if label in tiers]
        if len(labels) != len(tiers):
            raise ValueError('Invalid Desktop tier')
        tiers = [tiers[label] for label in labels]
    else:
        labels = list(range(1, len(tiers) + 1))
    if 'paid' in labels:
        if type(paid_limit_bytes) is not int or not 1 <= paid_limit_bytes <= 2**53 - 1:
            raise ValueError('Specify the maximum approved paid device allowance in bytes')
    elif paid_limit_bytes is not None:
        raise ValueError('The paid limit requires a named paid tier')
    routes = []
    ports = set()
    for tier in tiers:
        if type(tier) is not dict or tier.keys() != {'api_port', 'api_token', 'access_id', 'port'}:
            raise ValueError('Invalid Desktop tier')
        api_port, port = tier['api_port'], tier['port']
        route = _desktop_route(api_port, tier['api_token'], tier['access_id'], owner_host)
        if (type(port) is not int or not 1 <= port <= 65535
                or port == api_port or port in ports or api_port in ports):
            raise ValueError('Specify distinct Desktop and listener ports')
        ports.update((port, api_port))
        routes.append((port, route))

    for label, (port, route) in zip(labels, routes):
        initial = await asyncio.to_thread(route)
        if initial[0] != port:
            raise RuntimeError('Gateway changed')
        # A local declaration cannot impose a billing cap. Check the actual
        # Desktop-enforced session limit before opening even the probe.
        if label == 'paid' and ('device_budget' not in initial[1]
                                or initial[1]['device_budget'] > paid_limit_bytes):
            raise RuntimeError('Paid device allowance unavailable or above the approved limit')
        if not await asyncio.to_thread(_listening, port):
            continue
        return route, initial, label
    raise RuntimeError('No approved listener available')


@asynccontextmanager
async def tiered_desktop_session(*, tiers, owner_host: str, max_checks: int, paid_limit_bytes=None):
    """Select one approved listener. Named tiers use free, owned, paid order."""
    route, initial, label = await _approved_tier(
        tiers=tiers, owner_host=owner_host, max_checks=max_checks, paid_limit_bytes=paid_limit_bytes)
    async with _pinned_session(route, initial, owner_host, max_checks) as check:
        yield check, label


@asynccontextmanager
async def desktop_proxy_configuration(*, tiers, owner_host: str, max_routes: int, paid_limit_bytes=None):
    """Provide one bounded SDK proxy configuration. The gateway enforces the approved host."""
    from urllib.parse import urlsplit

    route, initial, label = await _approved_tier(
        tiers=tiers, owner_host=owner_host, max_checks=max_routes, paid_limit_bytes=paid_limit_bytes)
    port = initial[0]
    remaining = max_routes
    open_session, busy = True, False
    first = object()
    pinned = first

    async def resolve(session_id=None, request=None):
        nonlocal open_session, busy, remaining, pinned
        if not open_session or busy or not remaining:
            raise RuntimeError('Session closed or busy')
        busy = True
        try:
            if session_id is not None and type(session_id) is not str:
                raise ValueError('Unexpected session')
            if pinned is first:
                pinned = session_id
            elif session_id != pinned:
                raise RuntimeError('Session changed')
            if request is not None:
                url = urlsplit(str(request.url))
                if (url.scheme != 'https' or url.netloc not in (owner_host, owner_host + ':443')
                        or request.method not in ('HEAD', 'GET')):
                    raise ValueError('Unexpected request')
            if (await asyncio.to_thread(route) != initial
                    or await asyncio.to_thread(check_gateway, port=port) != 1
                    or await asyncio.to_thread(route) != initial or not open_session):
                raise RuntimeError('Gateway changed')
            remaining -= 1
            return f'http://127.0.0.1:{port}'
        except BaseException:
            open_session = False
            raise
        finally:
            busy = False

    try:
        yield ProxyConfiguration(new_url_function=resolve), label
    finally:
        open_session = False


async def monitor_from_desktop(*, api_port: int, api_token: str, access_id: str, owner_host: str) -> int:
    """One HEAD via the currently approved, metered personal listener."""
    async with desktop_session(api_port=api_port, api_token=api_token, access_id=access_id,
                               owner_host=owner_host, max_checks=1) as check:
        return await check()


async def monitor(*, port: int, owner_host: str) -> int:
    """Return one HEAD status. Never follow a redirect or retry a refusal."""
    _validate(owner_host)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Specify a private gateway port')
    async with _checks(port, owner_host, 1) as check:
        return await check()


@asynccontextmanager
async def _checks(port, owner_host, max_checks, verify=None):
    gateway = f'http://127.0.0.1:{port}'
    target = f'https://{owner_host}/health'
    route = ProxyConfiguration(proxy_urls=[gateway])
    pool_options = {}
    if verify:
        from crawlee import Request
        from crawlee.sessions import Session, SessionPool

        # BasicCrawler resets its pool between runs. Return only the original session.
        session = Session()
        pool_options = {'session_pool': SessionPool(max_pool_size=1, create_session_function=lambda: session),
                        'max_session_rotations': 0}

    closed = busy = attempted = False
    count = 0
    status = None

    async def handle(context):
        nonlocal attempted, status
        if closed or attempted or str(context.request.url) != target:
            raise RuntimeError('Unexpected request')
        attempted = True
        if context.proxy_info is None or context.proxy_info.url not in (gateway, gateway + '/'):
            raise RuntimeError('Gateway changed')
        if verify and (context.session is not session or context.proxy_info.session_id != session.id):
            raise RuntimeError('Session changed')
        _validate(owner_host)
        if await asyncio.to_thread(check_gateway, port=port) != 1:
            raise RuntimeError('Expected a single available exit')
        if verify:
            await verify()
        if closed:
            raise RuntimeError('Session closed')
        async with httpx.AsyncClient(proxy=gateway, trust_env=False, follow_redirects=False, timeout=5) as client:
            response = await client.head(target)
            status = response.status_code

    async def check():
        nonlocal busy, closed, attempted, count, status
        if closed or busy:
            raise RuntimeError('Session closed or busy')
        busy = True
        attempted = False
        status = None
        count += 1
        reusable = False
        try:
            if verify and count > 1:
                await verify()
            request = Request.from_url(target, method='HEAD', session_id=session.id,
                                       unique_key=f'health-{count}') if verify else target
            await crawler.run([request])
            if status is None:
                raise RuntimeError('Health check unavailable')
            reusable = count < max_checks and 200 <= status < 300
            return status
        finally:
            busy = False
            if not reusable:
                closed = True

    storage = MemoryStorageClient()
    queue = await RequestQueue.open(name=f'health-{uuid4().hex}', storage_client=storage)
    try:
        crawler = BasicCrawler(
            request_handler=handle, proxy_configuration=route, storage_client=storage, request_manager=queue,
            concurrency_settings=ConcurrencySettings(max_concurrency=1, desired_concurrency=1),
            # Hitting the Python SDK cap calls stop() on this crawler. The handler
            # permits just one HEAD per run, even when the session spans many runs.
            max_requests_per_crawl=max_checks, max_request_retries=0, use_session_pool=bool(verify),
            retry_on_blocked=False, configure_logging=False, **pool_options,
        )
        yield check
    finally:
        closed = True
        await queue.drop()
