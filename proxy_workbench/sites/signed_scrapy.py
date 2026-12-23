"""One explicit signed fetch from an async Scrapy spider (Scrapy 2.15+).

Use `await fetch(self.crawler, url, signer=signer)` instead of yielding a
Request. No downloader middleware, default headers, redirects or retries are
involved. Only use this for individually approved URLs on your own service.
The caller remains responsible for service quotas and scheduling.
"""
from __future__ import annotations

import math
from urllib.parse import urlsplit

import httpx

from proxy_workbench.gateway import client_adapters as clients
from . import web_bot_auth


def _download(method, url, *, port, signer, user_agent, timeout, limit):
    """Run the entire synchronous client lifetime in a worker, including /status."""
    from scrapy.exceptions import IgnoreRequest

    # A separate client for robots prevents cookies or auth from migrating
    # to the signed request. Do not copy any spider Request or its metadata.
    headers = {'User-Agent': user_agent, 'Accept-Encoding': 'identity'}
    try:
        with clients.httpx_client(port=port, signer=signer) as client:
            with client.stream(method, url, headers=headers, timeout=timeout, follow_redirects=False) as response:
                if response.headers.get('content-encoding', 'identity').lower() != 'identity':
                    raise IgnoreRequest('Unsupported response encoding')
                body = bytearray()
                for chunk in response.iter_raw():
                    if len(body) + len(chunk) > limit:
                        raise IgnoreRequest('Response exceeds size limit')
                    body.extend(chunk)
                # Only expose response metadata relevant to parsing and service policy.
                fields = [(name, value) for name, value in response.headers.raw if name.lower() in (
                    b'content-type', b'content-language', b'location', b'retry-after', b'ratelimit',
                    b'ratelimit-policy', b'cache-control', b'last-modified', b'etag',
                )]
                return response.status_code, fields, bytes(body)
    except httpx.HTTPError:
        # HTTPX exceptions may retain the signed wire request.
        raise IgnoreRequest('HTTPS gateway request failed') from None


async def fetch(crawler, url: str, *, signer: web_bot_auth.Signer, port=None, method='GET'):
    """Return a Scrapy Response without a schedulable request, including for 3xx/4xx/5xx.

    Always check robots.txt using the configured parser, even when automatic
    robots processing is disabled. A failed or redirected check stops the fetch.
    """
    from scrapy.exceptions import IgnoreRequest
    from scrapy.http import Headers
    from scrapy.responsetypes import responsetypes
    from scrapy.utils.asyncio import run_in_thread, sleep
    from scrapy.utils.misc import build_from_crawler, load_object

    if not isinstance(signer, web_bot_auth.Signer):
        raise web_bot_auth.AuthError('invalid_signer')
    web_bot_auth._target(method, url, signer._origin)
    parts = urlsplit(url)
    # Reject normalization that could change the path seen by the policy parser.
    try:
        prepared = str(httpx.URL(url))
    except httpx.InvalidURL:
        raise web_bot_auth.AuthError('invalid_target_uri') from None
    if parts.path == '/robots.txt' or prepared != url:
        raise web_bot_auth.AuthError('invalid_target_uri')

    spider, settings = crawler.spider, crawler.settings
    if spider is None:
        raise IgnoreRequest('An active Scrapy spider is required')
    domains = getattr(spider, 'allowed_domains', None)
    if isinstance(domains, str) or (domains and not any(
            isinstance(d, str) and d and (parts.hostname == d or parts.hostname.endswith('.' + d))
            for d in domains)):
        raise IgnoreRequest('Outside allowed_domains')
    agent = getattr(spider, 'user_agent', None) or settings.get('USER_AGENT')
    policy_agent = settings.get('ROBOTSTXT_USER_AGENT') or agent
    for value in (agent, policy_agent):
        if (type(value) is not str or not value or value != value.strip()
                or not value.isascii() or not value.isprintable()):
            raise IgnoreRequest('Invalid user agent')
    parser_cls = load_object(settings['ROBOTSTXT_PARSER'])
    timeout = settings.getfloat('DOWNLOAD_TIMEOUT')
    delay = max(settings.getfloat('DOWNLOAD_DELAY'), float(getattr(spider, 'download_delay', 0) or 0))
    maximum = settings.getint('DOWNLOAD_MAXSIZE')
    if not math.isfinite(timeout) or timeout <= 0 or not math.isfinite(delay) or delay < 0 or maximum < 0:
        raise IgnoreRequest('Invalid download settings')
    limit = min(maximum or 16 * 1024**2, 16 * 1024**2)
    options = dict(port=port, user_agent=agent, timeout=timeout)

    status, policy_fields, text = await run_in_thread(
        _download, 'GET', signer._origin + '/robots.txt', signer=None, limit=min(limit, 1024**2), **options)
    if status not in (200, 404, 410):
        raise IgnoreRequest('Cannot establish robots.txt policy')
    if status == 200:
        # A login page or malformed policy must not be interpreted as an empty allow-list.
        content_type = Headers(policy_fields).get('Content-Type', b'text/plain').split(b';', 1)[0].strip()
        if content_type.lower() != b'text/plain':
            raise IgnoreRequest('Unexpected robots.txt response type')
        try:
            text.decode('utf-8-sig')
        except UnicodeDecodeError:
            raise IgnoreRequest('Invalid robots.txt encoding') from None
    parser = build_from_crawler(parser_cls, crawler, text)
    for identity in {policy_agent, agent}:
        if not parser.allowed(url, identity):
            raise IgnoreRequest('Forbidden by robots.txt')
        crawl_delay = getattr(parser, 'crawl_delay', None)
        if crawl_delay:
            seconds = crawl_delay(identity) or 0
            if not math.isfinite(seconds) or seconds < 0:
                raise IgnoreRequest('Invalid crawl delay')
            delay = max(delay, seconds)
    if delay:
        await sleep(delay)

    status, fields, body = await run_in_thread(
        _download, method, url, signer=signer, limit=limit, **options)
    headers = Headers(fields)
    response_cls = responsetypes.from_args(headers=headers, url=url, body=body)
    return response_cls(url=url, status=status, headers=headers, body=body)
