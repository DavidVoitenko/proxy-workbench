"""One HTTPS health check on an owned service via a private Workbench port."""
import asyncio
import os
import re

import httpx
from crawlee.crawlers import BasicCrawler
from crawlee.proxy_configuration import ProxyConfiguration
from crawlee.storage_clients import MemoryStorageClient

from proxy_workbench.clients import check_gateway


async def monitor(*, port: int, owner_host: str) -> int:
    """Return one HEAD status. Never follow a redirect or retry a refusal."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Specify a private gateway port')
    if (type(owner_host) is not str or len(owner_host) > 253
            or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', owner_host)):
        raise ValueError('Specify your test service DNS name')
    if os.environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN'):
        raise ValueError('This monitor requires a passwordless private gateway')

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
        selected = await route.new_url()
        if selected not in (gateway, gateway + '/'):
            raise RuntimeError('Gateway changed')
        if await asyncio.to_thread(check_gateway, port=port) != 1:
            raise RuntimeError('Expected a single available exit')
        async with httpx.AsyncClient(proxy=gateway, trust_env=False, follow_redirects=False, timeout=5) as client:
            response = await client.head(target)
            status = response.status_code

    crawler = BasicCrawler(request_handler=handle, proxy_configuration=route,
                           storage_client=MemoryStorageClient(), max_requests_per_crawl=1,
                           max_request_retries=0, use_session_pool=False, retry_on_blocked=False)
    await crawler.run([target])
    if status is None:
        raise RuntimeError('Health check unavailable')
    return status
