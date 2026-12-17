"""One HTTPS health check on an owned service via a private Workbench port."""
import asyncio
from http.client import HTTPConnection, HTTPException
import json
import os
import re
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
    try:
        conn.request('POST', path, json.dumps(payload), headers={
            'Content-Type': 'application/json', 'X-Workbench-Token': token,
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


async def monitor_from_desktop(*, api_port: int, api_token: str, access_id: str, owner_host: str) -> int:
    """One HEAD via the currently approved, metered personal listener."""
    _validate(owner_host)
    if (type(api_port) is not int or not 1 <= api_port <= 65535
            or type(api_token) is not str or not re.fullmatch(r'[A-Za-z0-9_-]{43}', api_token)
            or type(access_id) is not str or not re.fullmatch(r'acc_[0-9a-f]{24}', access_id)):
        raise ValueError('Specify the Desktop API session and personal access ID')

    def approved_port():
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
        return port

    port = await asyncio.to_thread(approved_port)
    return await _run(port, owner_host, approved_port)


async def monitor(*, port: int, owner_host: str) -> int:
    """Return one HEAD status. Never follow a redirect or retry a refusal."""
    _validate(owner_host)
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Specify a private gateway port')
    return await _run(port, owner_host)


async def _run(port, owner_host, approved_port=None):
    gateway = f'http://127.0.0.1:{port}'
    target = f'https://{owner_host}/health'
    route = ProxyConfiguration(proxy_urls=[gateway])
    attempted = False
    status = None

    async def handle(context):
        nonlocal attempted, status
        if attempted or str(context.request.url) != target:
            raise RuntimeError('Unexpected request')
        attempted = True
        if context.proxy_info is None or context.proxy_info.url not in (gateway, gateway + '/'):
            raise RuntimeError('Gateway changed')
        if await asyncio.to_thread(check_gateway, port=port) != 1:
            raise RuntimeError('Expected a single available exit')
        if approved_port and await asyncio.to_thread(approved_port) != port:
            raise RuntimeError('Gateway changed')
        async with httpx.AsyncClient(proxy=gateway, trust_env=False, follow_redirects=False, timeout=5) as client:
            response = await client.head(target)
            status = response.status_code

    # Crawlee caches the default queue across clients, deduplicating later checks.
    storage = MemoryStorageClient()
    queue = await RequestQueue.open(name=f'health-{uuid4().hex}', storage_client=storage)
    try:
        crawler = BasicCrawler(
            request_handler=handle, proxy_configuration=route, storage_client=storage, request_manager=queue,
            concurrency_settings=ConcurrencySettings(max_concurrency=1, desired_concurrency=1),
            max_requests_per_crawl=1, max_request_retries=0, use_session_pool=False,
            retry_on_blocked=False, configure_logging=False,
        )
        await crawler.run([target])
    finally:
        await queue.drop()
    if status is None:
        raise RuntimeError('Health check unavailable')
    return status
